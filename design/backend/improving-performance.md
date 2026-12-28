# Improving performance by caching photos longer, shrinking them, and cutting requests

December 2026. This follows `performance.md`, which fixed the database connection
errors and listed what was still slow. This round covers most of that list. It is
also the groundwork for the **back / next arrows on the item page** (see
`desktop/src/TODO.md`): stepping to the next item should only ever wait on a
photo, and that photo should be small, preloaded, or already in the browser.

## What changed

| Change | Where | Effect |
| --- | --- | --- |
| Photos cached for a year, `immutable` | `serve_image` in `services/s3_service.py` | A photo seen once is never downloaded again by that browser, and not even re-checked |
| A small copy of every new item photo | `upload_file_to_s3(..., small_copy=True)`, `GET /wishlist/{id}/image?size=small` | Rows, grids and cards load a 512px WebP instead of the full photo |
| Small copies for older photos, list thumbnails and profile pictures | `serve_image` in `services/s3_service.py` | Made and stored the first time one is asked for. `backend/scripts/make_small_photos.py` can make the item photos ahead of time |
| The item page in one request | `GET /wishlist/{item_id}/view`, `hooks/useItemDetail.ts` | One round trip instead of two to five in a row |
| The list page's two requests sent together | `hooks/useWislistDetail.ts` | The list and its items load side by side instead of one after the other |
| One grouped count for many lists | `services/item_counts.py` | Your lists, a friend's lists and saved lists: one query, not one per list |

### Photos cached for a year

Before, a photo was cached for one day, so a friend opening your list every few
days downloaded every photo again each time.

A photo's URL can only ever show one photo. A new upload is stored under a new
random key, and the `?t=` token is derived from that key. Replacing a photo
therefore changes its URL, and the old URL is simply never asked for again. That
makes it safe to tell the browser to keep it for a year and never re-check it
(`Cache-Control: private, max-age=31536000, immutable`).

`private` is unchanged: the photo may be kept by the viewer's own browser, never
by a shared cache or CDN. URLs without a token (profile pictures) are
re-checked every time, because their URL does not change when the picture does. An
unchanged one is answered with a 304: no image is sent and S3 is not asked.

### Small copies

Item photos are stored up to 1200px but shown at 40–250px in rows, grids and
claimed cards. Sending the full photo for a tile wasted most of the bytes, and
on a phone that is most of the list page's load time.

- **On upload** (new item, or a new photo on an existing item), the API also
  stores a WebP no larger than 512px on its longest side, beside the original at
  `small/<original key>.webp`. 512px keeps the largest tile sharp on a 2x screen.
  Transparency is kept, and older photos that relied on EXIF to stand upright are
  turned the right way.
- **The key is derived, not stored.** Nothing new goes in the database, so no
  migration is needed. Copying an item copies its small copy; deleting an image
  deletes its small copy.
- **Serving:** `?size=small` on the existing image route. Same access rule and
  token as the full photo. If there is no small copy yet, the API makes and
  stores one, then sends it. Animated images are sent as they are.
- **Failure is harmless.** If making the small copy fails, the upload still
  succeeds, and it is tried again when first asked for.
- **Where it is used:** `itemSmallImageUrl` in `utils/imageUrls.ts`, for list
  rows, the grid, and claimed cards (home and `/items/claimed`). List thumbnails and
  profile pictures ask for `size=small` too. The item page and
  the edit form keep the full photo.

Every route is also a plain `def` now, so it runs on a worker thread. Uploads ran on
the event loop before, so every upload briefly paused every other request.

### The item page in one request

`useItemDetail` used to piece the page together from up to five requests, one
after another: your own lists (to tell owner from visitor), then for a friend's
item the saved lists, the public list, sometimes the owner's profile, and finally
every item on the list, to find the one item.

`GET /wishlist/{item_id}/view?wishlist_id=` returns the item, its list's title
and colour, the owner's name and `is_owner` together. It is open to the list's
owner, and to anyone when the list is shared, the same rule as the list routes.
An expired login gets a 401, so the site can sign the viewer out rather than claim
their own item is missing.
Anything else, including an item asked for under the wrong list, is a 404, so a
probe cannot tell a private list from a missing item. The page's message covers
both: "This item was not found, or its list is private."

The item cache (`utils/itemCache.ts`) still draws an item at once when arriving
from its list. This change matters for everything the cache cannot cover: a
shared link, a refresh, and an item opened from somewhere other than its list.

### Grouped item counts

`GET /wishlists/`, `GET /wishlists/user/{id}` and `GET /friends/wishlists` each
counted every list's items with its own query. Ten lists meant ten trips to the
database, each one a full round trip to Supabase. One `GROUP BY wishlist_id` query
now answers for all of them.

## Deploying

A push to `main` deploys both sides at once: Vercel rebuilds the frontend and
Render the backend. Vercel usually finishes first, and the new frontend calls
`/wishlist/{id}/view`, which the old backend does not have, so every item page
would say "not found" until Render caught up. (The reverse order is harmless:
the old frontend never asks for `/view` or `size=small`.)

So the change is split into two commits, pushed one at a time:

1. **Backend commit first.** Push only it:
   `git push origin <backend commit>:main`. Vercel also rebuilds, but its code
   has not changed. Wait until the Render deploy shows **Live**.
2. **Then the frontend commit:** `git push origin main`.
3. **Then the small copies for older photos.** From `backend/` on your own
   machine (its `.env` points at the production database and bucket):

   ```
   venv/bin/python scripts/make_small_photos.py --dry-run
   venv/bin/python scripts/make_small_photos.py
   ```

   The first only counts; the second makes them. It skips photos that already
   have one, so running it again is safe. Run it after step 1, so the backend
   that deletes photos also deletes their small copies.

### Check by hand

- Add an item with a photo: `small/wishlist_images/<key>.webp` appears in the bucket
- A list page's network tab: photos load with `size=small`, each a few tens of KB
- Reload a list page: photos come from the browser cache (no new requests)
- Open an item from a shared link in a private window, and as a signed-in friend:
  one `/view` request; owner name and list title shown
- Open an item on someone else's private list: "not found, or its list is private"

## Hosting

The backend runs on Render's $7 Starter instance (0.5 CPU, 512 MB) in **Ohio**.
Paid Render instances do not sleep, so cold starts are not the problem; only the
free plan spins down when idle.

The database (Supabase pooler) and the S3 bucket are both in **us-east-1,
Northern Virginia**. Ohio to Virginia adds roughly 10–15 ms to every database
query and S3 call, and one page makes several. That is noticeable but not severe.
Running the backend in Virginia removes it.

Moving to Fly.io in Ashburn (Virginia) does both at once: about half the price
(~$3.70/month), and next to the database. The plan is in `fly-migration.md`.

## Later: serving photos without the API

Every photo still passes through the API. The two ways to change that, and why
plain S3 signed URLs would break the browser caching above, are written up in
`serving-photos-directly.md`. Not planned yet.
