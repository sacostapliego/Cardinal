# TODO

Loading speed, before any animation work:

- [ ] Measure the live site first (server, images or the page's own code), so the slowest part gets fixed first
- [ ] `src/hooks/useWislistDetail.ts:18` — a list's items are asked for as private first, and as public only once that fails. Guests can skip straight to the public request
- [ ] `src/views/WishlistPage.tsx:141` — opening one list signed in first loads all of your lists and all of your saved ones, then the list itself. Guests wait for the list, then for a second request to get the owner's name
- [ ] `public/landing/` — the demo pictures and screenshots are 0.6 to 2.9 MB PNGs (`cat.png` is the largest). Resized WebP copies would be a small fraction of that
- [ ] `src/views/WishlistPage.tsx:255` — pages sit on "Loading..." text. Show placeholders shaped like the page instead

Then:

- [ ] Animation polish
- [ ] `src/app/wishlist/[id]/[itemId]/page.tsx:23` — the link preview image is built by joining the API address to a full S3 address, so it is never a working link. Use the item image route
