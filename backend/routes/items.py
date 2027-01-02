import uuid
import io
import base64
from datetime import datetime, timedelta, timezone
from fastapi import APIRouter, Depends, Header, HTTPException, Form, Query, Request, Response, UploadFile, File
from sqlalchemy.orm import Session
from sqlalchemy.sql import func
from sqlalchemy.orm import joinedload, selectinload
from typing import List, Optional
from urllib.parse import urlsplit
from PIL import Image, ImageChops, ImageDraw, ImageOps


from models import limits
from models.wishlist import Wishlist
from models.base import get_db
from models.item import (
    WishListItem, WishListItemCreate, WishListItemUpdate, WishListItemResponse, ScrapeRequest,
    CopyItemsRequest, ItemViewResponse
)
from middleware.auth import get_current_user, get_current_user_optional
from services.guest_session import get_guest_token, resolve_guest_session
from services.list_activity import last_activity
from services.item_serializer import serialize_item, serialize_items
from services.rate_limit import rate_limit
from services.s3_service import (
    ImageSize, copy_file_in_s3, delete_file_from_s3, image_token, image_token_matches,
    read_image_upload, serve_image, upload_file_to_s3
)
from services.scraper import scrape_url

# Longest side the background remover works on. The flood fill is the slow part
# and its cost grows with area, so this is what keeps a request bounded. Matches
# what the item form compresses to.
MAX_BACKGROUND_REMOVAL_SIDE = 1200

router = APIRouter(prefix='/wishlist', tags=['wishlist'])

''' Scrap item details from a URL '''
@router.post('/scrape-url', tags=['scraper'])
def scrape_item_from_url(
    scrape_request: ScrapeRequest,
    current_user: dict = Depends(get_current_user),
    db: Session = Depends(get_db),
    _: None = Depends(rate_limit('scrape', limit=10, window_seconds=60))
):
    # Checking the login was the last use of the database. Give the connection
    # back now rather than holding one of a few while a shop's page loads.
    db.close()

    # A plain def, so FastAPI runs it on a worker thread: the scraper's request
    # would otherwise hold up every other request.
    scraped_data = scrape_url(str(scrape_request.url))
    if "error" in scraped_data:
        raise HTTPException(status_code=400, detail=scraped_data["error"])
    return scraped_data

@router.post('/process-image/remove-background', tags=['image-processing'])
def process_image_remove_background(
    image: UploadFile = File(...),
    current_user: dict = Depends(get_current_user),
    _: None = Depends(rate_limit('remove-background', limit=10, window_seconds=60))
):
    """
    Receives an image, removes the white background, and returns the new image as a base64 string.
    """
    try:
        image_data, _format = read_image_upload(image)

        processed_image_data = _remove_white_background(image_data)

        # Encode the result as a base64 data URL to send back to the client
        base64_encoded_image = base64.b64encode(processed_image_data).decode('utf-8')
        data_url = f"data:image/png;base64,{base64_encoded_image}"
        
        return {"image_data_url": data_url}
    except HTTPException:
        raise
    except Exception as e:
        print(f"Failed to process image: {str(e)}")
        raise HTTPException(status_code=500, detail="Failed to process image")

""" Helper function to remove white background """
def _remove_white_background(image_data: bytes) -> bytes:
    """
    Makes the white background transparent. Only near-white pixels reachable from
    the image edges count as background, so white parts of the product itself (a
    white shoe sole, a label) survive as long as the product outline encloses them.
    """
    img = Image.open(io.BytesIO(image_data))
    img.thumbnail((MAX_BACKGROUND_REMOVAL_SIDE, MAX_BACKGROUND_REMOVAL_SIDE))
    img = img.convert("RGBA")
    # Tolerance for "off-white" colors
    tolerance = 20

    # Near-white is 255, everything else 0: a pixel is near-white when its darkest
    # channel is.
    r, g, b, alpha = img.split()
    darkest = ImageChops.darker(ImageChops.darker(r, g), b)
    near_white = darkest.point(lambda v: 255 if v > 255 - tolerance else 0)

    # A 1px near-white frame joins every edge, so one fill from a corner reaches
    # all the background touching any side.
    framed = ImageOps.expand(near_white, border=1, fill=255)
    ImageDraw.floodfill(framed, (0, 0), 128)
    background = framed.crop((1, 1, framed.width - 1, framed.height - 1)).point(
        lambda v: 255 if v == 128 else 0
    )

    # Keep any transparency the upload already had
    img.putalpha(ImageChops.subtract(alpha, background))
    buffer = io.BytesIO()
    img.save(buffer, "PNG")
    buffer.seek(0)
    return buffer.getvalue()

''' Create a new item '''
""" Guards shared by item create and update """
def _validate_item_url(url: Optional[str]) -> None:
    """
    Item links are opened by other people, so only web links are stored. A missing
    scheme is allowed because people type 'amazon.com/thing' by hand; what this
    refuses is the likes of javascript: and data:.
    """
    if url and urlsplit(url).scheme.lower() not in ('', 'http', 'https'):
        raise HTTPException(status_code=400, detail='Item link must be a web address')

def _own_wishlist_id(
    db: Session,
    wishlist_id: Optional[str],
    current_user: dict
) -> Optional[uuid.UUID]:
    """
    Parse a wishlist id from the form and confirm it belongs to the caller, so
    nobody can place items on someone else's list. A list the caller does not own
    is a 404, the same answer as one that does not exist.
    """
    if not wishlist_id:
        return None

    try:
        wishlist_uuid = uuid.UUID(wishlist_id)
    except ValueError:
        raise HTTPException(status_code=400, detail='Invalid wishlist ID format')

    db_wishlist = db.query(Wishlist).filter(
        Wishlist.id == wishlist_uuid,
        Wishlist.user_id == current_user["user_id"]
    ).first()

    if not db_wishlist:
        raise HTTPException(status_code=404, detail='Wishlist not found')

    return wishlist_uuid

IMAGE_FITS = ('contain', 'cover')

def _validate_image_fit(image_fit: Optional[str]) -> None:
    if image_fit is not None and image_fit not in IMAGE_FITS:
        raise HTTPException(status_code=400, detail='Image fit must be contain or cover')

def _validate_contribution_fields(
    is_contribution: bool,
    owner_seed_amount: Optional[float]
) -> None:
    """
    The owner's seed amount only means something on a contribution item, and a
    negative one means nothing anywhere. Rejected rather than quietly dropped, so
    a client sending the wrong shape hears about it.
    """
    if owner_seed_amount is not None:
        if owner_seed_amount < 0:
            raise HTTPException(
                status_code=400,
                detail='A contribution amount cannot be negative'
            )
        if not is_contribution:
            raise HTTPException(
                status_code=400,
                detail='Only a contribution item can have a contribution amount'
            )

@router.post('/', response_model=WishListItemResponse)
def create_wishlist_item(
    # item
    name: str = Form(..., max_length=limits.ITEM_NAME),
    description: Optional[str] = Form(None, max_length=limits.DESCRIPTION),
    price: Optional[float] = Form(None, allow_inf_nan=False),
    url: Optional[str] = Form(None, max_length=limits.URL),
    is_purchased: bool = Form(False),
    priority: int = Form(0),
    wishlist_id: Optional[str] = Form(None),
    image: Optional[UploadFile] = File(None),
    # contribution mode. `price` doubles as the goal, so an item with no price
    # shows a running total instead of a progress bar.
    is_contribution: bool = Form(False),
    owner_seed_amount: Optional[float] = Form(None, allow_inf_nan=False),
    image_fit: str = Form('contain'),
    # current_user/database session
    current_user: dict = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    try:
        _validate_contribution_fields(is_contribution, owner_seed_amount)
        _validate_item_url(url)
        _validate_image_fit(image_fit)

        # process wishlist id
        wishlist_id = _own_wishlist_id(db, wishlist_id, current_user)

        # handle image upload if provided
        image_url = None
        if image:
            image_url = upload_file_to_s3(image, folder="wishlist_images", small_copy=True)

        # create item
        item_data = {
            "name": name,
            "description": description,
            "price": price,
            "url": url,
            "is_purchased": is_purchased,
            "priority": priority,
            "wishlist_id": wishlist_id,
            "image": image_url,
            "is_contribution": is_contribution,
            "owner_seed_amount": owner_seed_amount,
            "image_fit": image_fit
        }
        
        db_item = WishListItem(
            user_id=current_user["user_id"],
            **{k: v for k, v in item_data.items() if v is not None}
        )
        db.add(db_item)
        db.commit()
        db.refresh(db_item)
    
        return serialize_item(db_item, viewer_user_id=uuid.UUID(current_user["user_id"]))
    except HTTPException:
        # a deliberate 4xx from validation above - do not rewrite it as a 500
        if 'image_url' in locals() and image_url:
            delete_file_from_s3(image_url)
        raise
    except Exception as e:
        if 'image_url' in locals() and image_url:
            delete_file_from_s3(image_url)
        # The text can include SQL and column values, so it stays in the log
        print(f"Error creating item: {str(e)}")
        raise HTTPException(status_code=500, detail="Error creating item")

''' Get all items '''
@router.get('/', response_model=List[WishListItemResponse])
def read_wishlist_items(
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=100),
    current_user: dict = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    items = db.query(WishListItem).options(
        joinedload(WishListItem.claimed_by_user),
        joinedload(WishListItem.claimed_by_guest_session),
        # the serializer needs the list's visibility_mode to enforce blind mode
        joinedload(WishListItem.wishlist),
        # and the pledges to total up contribution items, in one query for the
        # whole page rather than one per item
        selectinload(WishListItem.contributions)
    ).filter(
        WishListItem.user_id == current_user["user_id"]
    # A fixed order: without one Postgres can move a row once it is claimed, and
    # the owner of a blind list would see the item change place.
    ).order_by(WishListItem.created_at, WishListItem.id).offset(skip).limit(limit).all()
    
    return serialize_items(items, viewer_user_id=uuid.UUID(current_user["user_id"]))

''' Get items by wishlist '''
@router.get('/items/{wishlist_id}', response_model=List[WishListItemResponse])
def get_items_by_wishlist(
    wishlist_id: uuid.UUID,
    current_user: dict = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Get all items in a specific wishlist owned by the current user"""
    # Verify the wishlist belongs to the current user
    db_wishlist = db.query(Wishlist).filter(
        Wishlist.id == wishlist_id,
        Wishlist.user_id == current_user["user_id"]
    ).first()
    
    if not db_wishlist:
        raise HTTPException(status_code=404, detail="Wishlist not found")
    
    items = db.query(WishListItem).options(
        joinedload(WishListItem.claimed_by_user),
        joinedload(WishListItem.claimed_by_guest_session),
        # the serializer needs the list's visibility_mode to enforce blind mode
        joinedload(WishListItem.wishlist),
        # and the pledges to total up contribution items, in one query for the
        # whole page rather than one per item
        selectinload(WishListItem.contributions)
    ).filter(
        WishListItem.wishlist_id == wishlist_id
    # Fixed order, for the same reason as in read_wishlist_items
    ).order_by(WishListItem.created_at, WishListItem.id).all()
    
    return serialize_items(items, viewer_user_id=uuid.UUID(current_user["user_id"]))

""" Everything the item page needs, in one request """
@router.get('/{item_id}/view', response_model=ItemViewResponse)
def read_item_view(
    item_id: uuid.UUID,
    wishlist_id: Optional[uuid.UUID] = Query(None),
    authorization: Optional[str] = Header(None),
    current_user: Optional[dict] = Depends(get_current_user_optional),
    guest_token: Optional[str] = Depends(get_guest_token),
    db: Session = Depends(get_db)
):
    """
    The item, its list's title and colour, the owner's name and whether the
    viewer is the owner. The item page used to piece this together from two to
    five requests made one after another; see
    design/backend/improving-performance.md.

    Open to the list's owner, and to anyone when the list is shared - the same
    rule as the list's own routes. Everything else is a 404, as is an item that
    is not on `wishlist_id` when one is given, so a probe learns nothing.
    """
    # This may be the page's only request. Treating an expired login as a guest
    # would tell owners their own item is missing; a 401 lets the site sign them out.
    if authorization and not current_user:
        raise HTTPException(status_code=401, detail='Invalid token')

    item = db.query(WishListItem).options(
        joinedload(WishListItem.claimed_by_user),
        joinedload(WishListItem.claimed_by_guest_session),
        # the serializer needs the list's visibility_mode, and the page needs
        # its title, colour and owner
        joinedload(WishListItem.wishlist).joinedload(Wishlist.user),
        selectinload(WishListItem.contributions)
    ).filter(WishListItem.id == item_id).first()

    wishlist = item.wishlist if item else None
    viewer_user_id = uuid.UUID(current_user["user_id"]) if current_user else None
    is_owner = bool(wishlist and viewer_user_id and wishlist.user_id == viewer_user_id)

    if (
        not wishlist
        or (wishlist_id and wishlist.id != wishlist_id)
        or not (is_owner or wishlist.is_public)
    ):
        raise HTTPException(status_code=404, detail="Item not found")

    guest_session = None if is_owner else resolve_guest_session(db, guest_token, wishlist.id)
    owner = wishlist.user

    return ItemViewResponse(
        item=serialize_item(
            item,
            viewer_user_id=viewer_user_id,
            viewer_guest_session_id=guest_session.id if guest_session else None
        ),
        wishlist_id=wishlist.id,
        wishlist_title=wishlist.title,
        wishlist_color=wishlist.color,
        owner_name=(owner.name or owner.username) if owner else None,
        is_owner=is_owner,
    )

""" Get a single item """
@router.get('/{item_id}', response_model=WishListItemResponse)
def read_wishlist_item(
    item_id: uuid.UUID,
    current_user: dict = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    db_item = db.query(WishListItem).options(
        joinedload(WishListItem.claimed_by_user),
        joinedload(WishListItem.claimed_by_guest_session),
        # the serializer needs the list's visibility_mode to enforce blind mode
        joinedload(WishListItem.wishlist),
        # and the pledges to total up contribution items, in one query for the
        # whole page rather than one per item
        selectinload(WishListItem.contributions)
    ).filter(
        WishListItem.id == item_id, 
        WishListItem.user_id == current_user["user_id"]
    ).first()
    
    if not db_item:
        raise HTTPException(status_code=404, detail='Item not found')
    
    return serialize_item(db_item, viewer_user_id=uuid.UUID(current_user["user_id"]))

''' Update an item '''
@router.put('/{item_id}', response_model=WishListItemResponse)
def update_wishlist_item(
    item_id: uuid.UUID,
    name: Optional[str] = Form(None, max_length=limits.ITEM_NAME),
    description: Optional[str] = Form(None, max_length=limits.DESCRIPTION),
    price: Optional[float] = Form(None, allow_inf_nan=False),
    url: Optional[str] = Form(None, max_length=limits.URL),
    is_purchased: Optional[bool] = Form(None),
    priority: Optional[int] = Form(None),
    wishlist_id: Optional[str] = Form(None),
    image: Optional[UploadFile] = File(None),
    is_contribution: Optional[bool] = Form(None),
    owner_seed_amount: Optional[float] = Form(None, allow_inf_nan=False),
    image_fit: Optional[str] = Form(None),
    current_user: dict = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    db_item = db.query(WishListItem).filter(
        WishListItem.id == item_id,
        WishListItem.user_id == current_user["user_id"]
    ).first()
    
    if not db_item:
        raise HTTPException(status_code=404, detail='Item not found')
    
    _validate_item_url(url)
    _validate_image_fit(image_fit)

    # Process wishlist_id
    wishlist_uuid = _own_wishlist_id(db, wishlist_id, current_user)

    # Update other fields if provided
    if name is not None:
        db_item.name = name
    if description is not None:
        db_item.description = description
    if price is not None:
        db_item.price = price
    if url is not None:
        db_item.url = url
    if is_purchased is not None:
        db_item.is_purchased = is_purchased
    if priority is not None:
        db_item.priority = priority
    if wishlist_uuid is not None:
        db_item.wishlist_id = wishlist_uuid
    if image_fit is not None:
        db_item.image_fit = image_fit

    # Contribution mode, after the simple fields because switching it has
    # conditions the others do not.
    effective_is_contribution = (
        is_contribution if is_contribution is not None else bool(db_item.is_contribution)
    )
    _validate_contribution_fields(effective_is_contribution, owner_seed_amount)

    # Contribution mode is fixed once the item exists. Switching it would have to
    # be refused while the item is claimed (on) or has pledges (off), and on a
    # blind list that refusal is the owner learning what the list hides from them.
    # Any answer that depends on that state leaks it, so the answer does not
    # depend on it: the switch is always refused.
    if is_contribution is not None and bool(db_item.is_contribution) != is_contribution:
        raise HTTPException(
            status_code=400,
            detail='Contributions are chosen when an item is added. Add a new item to change this'
        )

    if owner_seed_amount is not None:
        db_item.owner_seed_amount = owner_seed_amount

    # Handle image update if provided. Last, and upload before delete, so a request
    # rejected anywhere above or a rejected file keeps the old image. The old one
    # goes only after the commit, so a failed commit keeps it too.
    replaced_image = None
    if image:
        new_image_url = upload_file_to_s3(image, small_copy=True)
        replaced_image = db_item.image
        db_item.image = new_image_url

    db.commit()
    if replaced_image:
        delete_file_from_s3(replaced_image)

    db.refresh(db_item)
    return serialize_item(db_item, viewer_user_id=uuid.UUID(current_user["user_id"]))

''' Copy items onto another list '''
@router.post('/copy', response_model=List[WishListItemResponse])
def copy_items_to_wishlist(
    request: CopyItemsRequest,
    current_user: dict = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Copy some of the caller's items onto another of their lists, e.g. carrying
    last year's birthday list into this Christmas.

    A copy, not a move: the original list keeps its history. Only what the owner
    wrote comes across - name, notes, price, link, priority, photo and the
    contribution setting. Claims and pledges belong to the original item and
    stay with it, so the copy always starts unclaimed with nothing chipped in.
    Leaving them out also means a copy can never tell a blind owner anything.
    """
    target_id = _own_wishlist_id(db, str(request.wishlist_id), current_user)

    # Only the caller's own items. Anything else is skipped exactly like an id
    # that does not exist, so this cannot be used to probe other people's items.
    item_ids = list(dict.fromkeys(request.item_ids))
    sources = db.query(WishListItem).filter(
        WishListItem.id.in_(item_ids),
        WishListItem.user_id == current_user["user_id"]
    ).all()

    if not sources:
        raise HTTPException(status_code=404, detail='No items to copy')

    # Keep the order the client sent, which is the order the owner sees
    position = {item_id: i for i, item_id in enumerate(item_ids)}
    sources.sort(key=lambda item: position[item.id])

    copied_images = []
    copies = []
    # Lists are read back by created_at, and the database gives every row of one
    # commit the same time. A microsecond apart keeps the order above.
    copied_at = datetime.now(timezone.utc)
    try:
        for i, source in enumerate(sources):
            image_url = None
            if source.image:
                try:
                    image_url = copy_file_in_s3(source.image, folder="wishlist_images")
                    copied_images.append(image_url)
                except Exception as e:
                    # An old image that cannot be copied should not stop the
                    # rest; the copy just arrives without a photo.
                    print(f"Could not copy image for item {source.id}: {str(e)}")

            copy = WishListItem(
                user_id=source.user_id,
                wishlist_id=target_id,
                name=source.name,
                description=source.description,
                price=source.price,
                url=source.url,
                image=image_url,
                image_fit=source.image_fit or 'contain',
                priority=source.priority or 0,
                is_purchased=False,
                is_contribution=bool(source.is_contribution),
                owner_seed_amount=source.owner_seed_amount if source.is_contribution else None,
                created_at=copied_at + timedelta(microseconds=i),
            )
            db.add(copy)
            copies.append(copy)

        db.commit()
    except Exception as e:
        db.rollback()
        for url in copied_images:
            delete_file_from_s3(url)
        print(f"Error copying items: {str(e)}")
        raise HTTPException(status_code=500, detail="Error copying items")

    for copy in copies:
        db.refresh(copy)
    return serialize_items(copies, viewer_user_id=uuid.UUID(current_user["user_id"]))

''' Delete an item '''
@router.delete('/{item_id}', response_model=dict)
def delete_wishlist_item(
    item_id: uuid.UUID,
    current_user: dict = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    db_item = db.query(WishListItem).filter(
        WishListItem.id == item_id,
        WishListItem.user_id == current_user["user_id"]
    ).first()
    
    if not db_item:
        raise HTTPException(status_code=404, detail='Item not found')
    
    image_url = db_item.image
    db.delete(db_item)
    db.commit()

    # After the commit, so a failed delete keeps the item's image
    if image_url:
        delete_file_from_s3(image_url)
    return {'detail': 'Item deleted successfully'}

""" Get another user's wishlist """
@router.get('/user/{user_id}', response_model=List[WishListItemResponse])
def read_user_wishlist(
    user_id: uuid.UUID,
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=100),
    current_user: Optional[dict] = Depends(get_current_user_optional),
    guest_token: Optional[str] = Depends(get_guest_token),
    db: Session = Depends(get_db)
):
    viewer_user_id = uuid.UUID(current_user["user_id"]) if current_user else None
    guest_session = resolve_guest_session(db, guest_token)
    viewer_guest_session_id = guest_session.id if guest_session else None

    items = db.query(WishListItem).options(
        joinedload(WishListItem.claimed_by_user),
        joinedload(WishListItem.claimed_by_guest_session),
        # the serializer needs the list's visibility_mode to enforce blind mode
        joinedload(WishListItem.wishlist),
        # and the pledges to total up contribution items, in one query for the
        # whole page rather than one per item
        selectinload(WishListItem.contributions)
    ).filter(
        WishListItem.user_id == user_id,
        # Only what the user has shared. Open to anyone, so a private list or an
        # item on no list must never appear here.
        WishListItem.wishlist.has(Wishlist.is_public == True)
    ).offset(skip).limit(limit).all()

    return serialize_items(
        items,
        viewer_user_id=viewer_user_id,
        viewer_guest_session_id=viewer_guest_session_id
    )

"""Get an item's image directly from S3"""
@router.get('/{item_id}/image', response_class=Response)
def get_item_image(
    request: Request,
    item_id: uuid.UUID,
    t: Optional[str] = Query(None),
    size: Optional[ImageSize] = Query(None),
    db: Session = Depends(get_db)
):
    """
    Get an item's image directly from S3. An item on a shared list is open to
    anyone, as the list is; any other needs the image_token sent with the item.

    size=small serves the small copy, for rows and grids. It is made at upload,
    or here the first time an older photo is asked for.
    """
    item = db.query(WishListItem).options(
        joinedload(WishListItem.wishlist)
    ).filter(WishListItem.id == item_id).first()

    on_shared_list = bool(item and item.wishlist and item.wishlist.is_public)
    if (
        not item
        or not item.image
        or not (on_shared_list or image_token_matches(item.image, t))
    ):
        # The same answer as a missing item, so a probe learns nothing
        raise HTTPException(status_code=404, detail="Item image not found")

    image_url = item.image
    # Hand the connection back before the download. A list page loads every
    # photo at once, and holding a connection per photo for the whole S3 fetch
    # used up the database pooler's 15 connections.
    db.close()
    return serve_image(request, image_url, size, t)

""" Get items from a public wishlist without authentication """
@router.get('/public/{wishlist_id}', response_model=List[WishListItemResponse])
def read_public_wishlist_items(
    wishlist_id: uuid.UUID,
    current_user: Optional[dict] = Depends(get_current_user_optional),
    guest_token: Optional[str] = Depends(get_guest_token),
    db: Session = Depends(get_db)
):
    """Get items from a public wishlist without authentication"""
    # First verify this is a public wishlist
    db_wishlist = db.query(Wishlist).filter(
        Wishlist.id == wishlist_id,
        Wishlist.is_public == True
    ).first()
    
    if not db_wishlist:
        raise HTTPException(status_code=404, detail="Wishlist not found or not public")
    
    viewer_user_id = uuid.UUID(current_user["user_id"]) if current_user else None
    guest_session = resolve_guest_session(db, guest_token, wishlist_id)
    viewer_guest_session_id = guest_session.id if guest_session else None
    
    # Get items for this wishlist with user information
    items = db.query(WishListItem).options(
        joinedload(WishListItem.claimed_by_user),
        joinedload(WishListItem.claimed_by_guest_session),
        # the serializer needs the list's visibility_mode to enforce blind mode
        joinedload(WishListItem.wishlist),
        # and the pledges to total up contribution items, in one query for the
        # whole page rather than one per item
        selectinload(WishListItem.contributions)
    ).filter(
        WishListItem.wishlist_id == wishlist_id
    ).all()
    
    return serialize_items(
        items,
        viewer_user_id=viewer_user_id,
        viewer_guest_session_id=viewer_guest_session_id
    )

# updated_at means 'the owner edited this'. The owner of a blind list can see it, so
# a claim must not move it. Setting the column to itself is what stops the model's
# onupdate; migration 007 does the same for the database trigger.
KEEP_UPDATED_AT = {'updated_at': WishListItem.updated_at}

""" Claim an item for purchase """
@router.post('/{item_id}/claim')
def claim_item(
    item_id: uuid.UUID,
    current_user: Optional[dict] = Depends(get_current_user_optional),
    guest_token: Optional[str] = Depends(get_guest_token),
    db: Session = Depends(get_db)
):
    """
    Identity comes from the JWT or the X-Guest-Token header, never from the
    request body - a caller cannot claim on someone else's behalf.
    """
    item = db.query(WishListItem).filter(WishListItem.id == item_id).first()
    if not item:
        raise HTTPException(status_code=404, detail="Item not found")

    # Only items on a shared wishlist can be claimed; knowing an item id is not
    # permission to touch it.
    wishlist = db.query(Wishlist).filter(
        Wishlist.id == item.wishlist_id,
        Wishlist.is_public == True
    ).first()
    if not wishlist:
        raise HTTPException(status_code=404, detail="Item is not on a shared wishlist")

    # Claiming and contributing are mutually exclusive, or an item ends up both
    # 60% funded and claimed by one person. The contribution routes refuse the
    # mirror case, and a database constraint refuses the combination outright.
    if item.is_contribution:
        raise HTTPException(
            status_code=400,
            detail="This item takes contributions rather than being claimed"
        )

    # Asked before the claim state is looked at: the owner of a blind list would
    # otherwise learn from "already claimed" what the list hides from them.
    if current_user and item.user_id == uuid.UUID(current_user["user_id"]):
        raise HTTPException(status_code=400, detail="You cannot claim an item on your own list")

    if item.claimed_by_user_id or item.claimed_by_guest_session_id or item.claimed_by_name:
        raise HTTPException(status_code=400, detail="Item is already claimed")

    claimer_user_id = None
    claimer_guest_session_id = None
    if current_user:
        claimer_user_id = uuid.UUID(current_user["user_id"])
    else:
        guest_session = resolve_guest_session(db, guest_token, item.wishlist_id)
        if not guest_session:
            raise HTTPException(
                status_code=401,
                detail="Sign in or start a guest session to claim this item"
            )
        claimer_guest_session_id = guest_session.id

    # Taken only if it is still free at this moment. Two people can both get past
    # the check above; the database lets one of them through here.
    claimed = db.query(WishListItem).filter(
        WishListItem.id == item_id,
        WishListItem.claimed_by_user_id.is_(None),
        WishListItem.claimed_by_guest_session_id.is_(None),
        WishListItem.claimed_by_name.is_(None)
    ).update({
        'claimed_by_user_id': claimer_user_id,
        'claimed_by_guest_session_id': claimer_guest_session_id,
        'claimed_at': func.now(),
        # Pinned now, not read later: if the owner opens the list afterwards, this
        # claim stays hidden from them. See design/wishlist/visibility-modes.md.
        'claimed_under_mode': wishlist.visibility_mode,
        **KEEP_UPDATED_AT
    }, synchronize_session=False)
    db.commit()

    if not claimed:
        raise HTTPException(status_code=400, detail="Item is already claimed")

    return {"message": "Item claimed successfully"}

""" Unclaim an item """
@router.delete('/{item_id}/claim')
def unclaim_item(
    item_id: uuid.UUID,
    current_user: Optional[dict] = Depends(get_current_user_optional),
    guest_token: Optional[str] = Depends(get_guest_token),
    db: Session = Depends(get_db)
):
    """Only the person who claimed the item can release it."""
    item = db.query(WishListItem).filter(WishListItem.id == item_id).first()
    if not item:
        raise HTTPException(status_code=404, detail="Item not found")

    my_claim = None
    if current_user and item.claimed_by_user_id:
        if item.claimed_by_user_id == uuid.UUID(current_user["user_id"]):
            my_claim = WishListItem.claimed_by_user_id == item.claimed_by_user_id
    elif item.claimed_by_guest_session_id:
        guest_session = resolve_guest_session(db, guest_token, item.wishlist_id)
        if guest_session and guest_session.id == item.claimed_by_guest_session_id:
            my_claim = WishListItem.claimed_by_guest_session_id == guest_session.id

    # Legacy claims stored only a name, which proves nothing, so they are not
    # releasable by a guest.
    if my_claim is None:
        raise HTTPException(status_code=403, detail="You cannot unclaim this item")

    # Only while it is still this claim, so releasing twice in a row cannot wipe
    # the claim of someone who took the item in between.
    db.query(WishListItem).filter(WishListItem.id == item_id, my_claim).update({
        'claimed_by_user_id': None,
        'claimed_by_guest_session_id': None,
        'claimed_by_name': None,
        'claimed_at': None,
        'claimed_under_mode': None,
        **KEEP_UPDATED_AT
    }, synchronize_session=False)
    db.commit()

    return {"message": "Item unclaimed successfully"}

""" Get claimed items for the current user """
@router.get('/claimed/my-items', response_model=List[dict])
def get_my_claimed_items(
    current_user: dict = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Get all items claimed by the current authenticated user"""
    items = db.query(WishListItem).options(
        joinedload(WishListItem.user),
        joinedload(WishListItem.wishlist)
    ).filter(
        WishListItem.claimed_by_user_id == uuid.UUID(current_user["user_id"])
    ).all()

    activity = last_activity(
        db, (item.wishlist for item in items if item.wishlist), uuid.UUID(current_user["user_id"])
    )

    response_items = []
    for item in items:
        owner = item.user
        wishlist = item.wishlist
        
        # Items inherit due date from their parent wishlist
        wishlist_due_date = None
        if wishlist and wishlist.due_date:
            wishlist_due_date = wishlist.due_date.isoformat() if hasattr(wishlist.due_date, 'isoformat') else str(wishlist.due_date)
        
        response_items.append({
            "id": str(item.id),
            "name": item.name,
            "description": item.description,
            "price": item.price,
            "image": item.image,
            "image_token": image_token(item.image),
            "image_fit": item.image_fit or 'contain',
            "owner_id": str(item.user_id),
            "owner_name": owner.name if owner and owner.name else owner.username if owner else "Unknown",
            "wishlist_id": str(item.wishlist_id) if item.wishlist_id else None,
            "wishlist_color": wishlist.color if wishlist else None,
            "wishlist_due_date": wishlist_due_date,
            "wishlist_last_activity_at": (
                activity[item.wishlist_id].isoformat() if item.wishlist_id in activity else None
            ),
            "claimed_at": item.claimed_at.isoformat() if item.claimed_at else None
        })
    
    return response_items