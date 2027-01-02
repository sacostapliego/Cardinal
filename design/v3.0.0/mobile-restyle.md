# Mobile restyle: Home, Lists, Friends and Profile

December 2026. The wishlist page sets the look for phones. These four pages now follow it. Claimed,
Settings and the item page are still in `desktop/src/TODO.md`.

Layout changes apply below the `md` breakpoint only. Colours, type sizes, corners and states follow
[design.md](../design.md); its phone colours are `PHONE` in `desktop/src/styles/common.ts`.

## Bottom bar
- Four tabs: Home, Lists, Friends, You. The + button and its menu are gone.
- A new list starts from "New List" in the Lists header (Mine only). A new item starts from the + in
  your own wishlist's header.
- Home with no lists, and your own list with no items, show a button to add the first one.

## Home
- Up Next comes first when a friend's list is due within 60 days, drawn on the page with no coloured
  card. Several lists on one date become rows.
- Items Claimed shows up to three gifts as rows. When nothing is due soon it moves below the lists.
- Your Lists and Friends' Lists are rows of covers that start in line with their heading. The owner
  has a line of their own, so a date never cuts the name off.
- The phone view is `components/home/MobileHome.tsx`; desktop keeps its own sections.

## Lists
- Active lists start right under the Mine / Friends' switch. The rest sit under "Inactive".
- Covers show the item count, date and owner.
- A search field and three sort buttons (Soonest, Newest, A–Z), the same on Mine and Friends'. The
  matching and ordering are in `utils/listSearch.ts`.
- The title and switch stay in place while a page loads, so switching only changes the covers.

## Friends
- One list instead of tabs. Requests show above friends, only while there are any, and are the only
  thing on a card because they need an answer. Accept is white; both buttons are 44px tall.
- Friends are ruled rows (`components/common/PlainRow.tsx`).
- Add Friend is white text. On phones red is kept for alerts.
- Accepting a request updates the list in place, without a loading screen.

## Profile
- A larger photo on the plain background. The header scrolls away with the page.
- Size cards are about half as tall, two to a row, with labels no longer in capitals.
- A friend's lists are a two-column grid of covers (`components/common/WishlistPreviewCard.tsx`),
  shared with Home and Lists. Dates over 60 days away read "Jun 2029", not "in 885 days".
- Removed on every screen size: the "⋮" button and "Show all" on a friend's profile. Neither did
  anything.

All four pages load with placeholders in the shape of the page, and stop animating under Reduce Motion.

## Fixes that apply everywhere
- **Dark mode is forced** (`components/ui/provider.tsx`). The app followed the device setting, so
  light-mode phones got white tabs and unreadable buttons on black.
- **Solid buttons dim on hover.** Chakra's default turns them white in dark mode, which hid the white
  text on red buttons.
- **List colour shows behind see-through covers** on Home, as it already did on Lists.
- **Lists with no date** follow one rule on every page. See [active-lists.md](../wishlist/active-lists.md).
- **No profile photo shows initials** on the profile page, instead of a broken image.
