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

## Areas for improvement

The item page's request chain, full-size photos in tiles, the per-list count
queries and the cold-start question were dealt with in
`improving-performance.md`. What remains:

1. **Photos travel through the API.** Every image is a database lookup, then an
   S3 download into the backend, then a response to the browser. See
   `serving-photos-directly.md` for the two ways out, and why plain S3 signed
   URLs would break browser caching.
