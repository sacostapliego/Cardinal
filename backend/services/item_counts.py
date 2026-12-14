import uuid
from typing import Dict, Iterable

from sqlalchemy import func
from sqlalchemy.orm import Session

from models.item import WishListItem

def item_counts(db: Session, wishlist_ids: Iterable[uuid.UUID]) -> Dict[uuid.UUID, int]:
    """
    How many items each list has, in one grouped query however many lists there
    are. Counting in a loop cost one round trip to the database per list. A list
    with no items is missing from the result, so read it with .get(id, 0).
    """
    ids = list(wishlist_ids)
    if not ids:
        return {}

    rows = db.query(
        WishListItem.wishlist_id, func.count(WishListItem.id)
    ).filter(
        WishListItem.wishlist_id.in_(ids)
    ).group_by(WishListItem.wishlist_id).all()

    return {wishlist_id: count for wishlist_id, count in rows}
