# Backend performance: database connections and image loading

Why photos were failing to load in December 2026, what was changed, and what is
still slow. The second half is the groundwork for the **back / next arrows on
the item page** (see the December 2026 section of `desktop/src/TODO.md`): those
only feel right if stepping to the next item is near-instant, and today it is not.

## The problem

Opening a list with many photos produced `500`s on
`GET /wishlist/{id}/image`, with:

```
(EMAXCONNSESSION) max clients reached in session mode - max clients are limited to pool_size: 15
```

Three things added up:

1. **Supabase's session pooler allows 15 connections in total.** That is shared
   by every running backend: Render, plus anyone running the backend locally
   against the same database.
2. **SQLAlchemy's default pool is up to 15 per process** (5 + 10 overflow), so
   one backend could take every connection on its own.
3. **The image routes held their connection for the whole S3 download.** The
   session from `get_db` is only closed when the response finishes, so a page
   loading 20 photos at once asked for 20 connections, each held for as long as
   S3 took to answer.

Separately, `GET /users/{id}/profile-image` was `async def` but did blocking work
(a sync database query and a sync S3 download). An `async` route runs on the
event loop itself, so every profile picture froze the whole server until it
finished.

## What was changed

| Change | Where | Effect |
| --- | --- | --- |
| Connection cap: `pool_size=5, max_overflow=2`, `pool_pre_ping=True` | `models/base.py` | At most 7 connections per backend, so two backends stay under 15. A request over the cap waits (up to 30 s) instead of failing |
| `db.close()` after the lookup, before the S3 download | item image, list thumbnail and profile image routes | A connection is held for milliseconds, not for the download |
| `Cache-Control: private` on every image | `image_response` in `services/s3_service.py` | 1 day for URLs carrying `?t=` (the token is derived from the stored file, so it changes when the image does); 5 minutes for profile pictures, whose URL stays the same across uploads |
| Profile image route made a plain `def` | `routes/users.py` | Runs in the threadpool; no longer blocks the event loop |

`private` matters: a private list's photo must never be stored by a shared
cache or CDN, only by the viewer's own browser.

**Deploy note:** the connection cap only helps once *both* backends run it. Until
Render is deployed, a local backend can still be squeezed out.

## Rejected for now

- **Transaction pooler (port 6543).** Allows far more clients, because a
  connection is only held per transaction. psycopg 3 uses prepared statements,
  which the transaction pooler does not support, so it needs
  `prepare_threshold=None` in the connect args, and every query path should be
  retested. The cap above was enough. Revisit if requests start queueing.
- **Making images public.** Making the bucket or image routes public would
  remove the database lookup entirely, but
  private lists' photos must stay private. See the token rules in
  `services/s3_service.py`.

## Areas for improvement (toward the back / next arrows)

The arrows need the next item, and its photo, to appear immediately. The
frontend side has started: `desktop/src/utils/itemCache.ts` draws an item
from the list's already-loaded data and refreshes in the background. What is
still slow is mostly here, roughly in order of payoff:

1. **The item page's request chain.** `useItemDetail` makes 2–4 requests one
   after another: the viewer's lists (to tell owner from visitor), then the item
   and list, and for a friend, also the friends' lists, the public list and the
   whole public item list. One endpoint returning the item, its list's colour
   and title, the owner's name and whether the viewer owns it would make this a
   single round trip. That matters for any item opened from a shared link, since
   the cache only helps when arriving from the list.
2. **Photos travel through the API.** Every image is a database lookup, then an
   S3 download into the backend, then a response to the browser. Signed S3 (or
   CloudFront) URLs, issued alongside the item and valid for a while, would let
   the browser fetch straight from S3. Access control stays the same (only
   someone who was sent the item gets the URL), and the database drops out of
   image loading entirely.
3. **Full-size photos are used for small tiles.** Item photos are up to 1200px
   and are shown at 40–200px in rows and grids. Storing a small version
   (~300px) at upload time would cut list-page bytes many times over, and the
   full version would only load on the item page. Preloading the next and
   previous photos for the arrows is also cheap when they are small.
4. **One count query per list.** `GET /friends/wishlists` and the saved-lists
   route count each list's items in a loop (`routes/relationships.py`). A single
   grouped count (`GROUP BY wishlist_id`) does it in one query however many
   lists there are.
5. **Cold starts.** If the Render plan spins the service down when idle, the
   first request after a quiet period takes many seconds, and no amount of
   caching hides that. Worth checking the plan before optimising anything else.

With 1 and 2 done, plus the existing item cache, stepping through items with
the arrows should only ever wait on a photo, and with 3 that photo is small
and likely already preloaded.
