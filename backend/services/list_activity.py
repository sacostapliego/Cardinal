import uuid
from datetime import datetime
from typing import Dict, Iterable, Optional

from sqlalchemy import func
from sqlalchemy.orm import Session

from models.item import WishListItem
from models.wishlist import Wishlist

def last_activity(
    db: Session,
    wishlists: Iterable[Wishlist],
    viewer_user_id: Optional[uuid.UUID] = None
) -> Dict[uuid.UUID, datetime]:
    """
    When each list was last active, in one grouped query. The client calls a list
    with no date inactive once this is three months old.

    Activity is the owner making or editing the list or its items. Claims count
    as well, but only for a signed-in viewer who is not the list's owner: a quiet
    list turning active would tell an owner that somebody had claimed something.
    With no viewer given, claims are left out. Pass the viewer even where only
    friends' lists are expected, since people can save a list of their own.
    """
    lists = {wishlist.id: wishlist for wishlist in wishlists}
    if not lists:
        return {}

    rows = db.query(
        WishListItem.wishlist_id,
        func.max(WishListItem.created_at),
        func.max(WishListItem.updated_at),
        func.max(WishListItem.claimed_at)
    ).filter(
        WishListItem.wishlist_id.in_(list(lists))
    ).group_by(WishListItem.wishlist_id).all()
    by_list = {wishlist_id: (added, edited, claimed) for wishlist_id, added, edited, claimed in rows}

    result = {}
    for wishlist_id, wishlist in lists.items():
        added, edited, claimed = by_list.get(wishlist_id, (None, None, None))
        times = [wishlist.created_at, wishlist.updated_at, added, edited]
        if viewer_user_id is not None and wishlist.user_id != viewer_user_id:
            times.append(claimed)
        known = [time for time in times if time is not None]
        if known:
            result[wishlist_id] = max(known)
    return result
