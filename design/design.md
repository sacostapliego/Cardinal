# Design System & UI Redesign Brief

## Project
Cardinal Wishlist app

## Objective

Bring the phone layout of the website up to the standard of the wishlist page: **Home**, **Lists**, **Friends** and **Profile**. The target direction is **Apple-inspired modern minimalism with a restrained playful personality**.

It should feel at home on an iPhone, but it runs in a browser. The code is in `desktop/`, below the `md` breakpoint. The desktop layout and the separate `mobile/` app are out of scope.

The interface should feel intentional, warm and contemporary without becoming busy, and stay easy to read for all ages. The palette is neutral; color comes from people's own lists and pictures.

This is a refinement of the existing product, not a complete redesign. Preserve the current information architecture and core functionality unless a change is described below.

**Status:** all four pages are built (see [mobile-restyle.md](v3.0.0/mobile-restyle.md)).

---

## 1. Design direction

### The intended balance

- **Apple-inspired:** Clear hierarchy, excellent spacing, native-feeling controls, readable typography, intuitive gestures, and smooth transitions.
- **Modern:** Layered surfaces, subtle depth, consistent image treatments, and thoughtful use of color.
- **Playful:** Personality through imagery, people's own list colors, micro-interactions, and occasional expressive moments—not through novelty UI or decorative clutter.
- **Minimal:** Keep the interface calm and content-led. Every visual element should have a purpose.

### Liquid Glass guidance

Use Liquid Glass sparingly, if at all.

Appropriate:
- A subtle translucent treatment for a floating control when it improves legibility.
- Native-feeling blur/material behind overlays or navigation elements when appropriate to the platform.
- Small depth cues and restrained translucency.

Avoid:
- Glass cards everywhere.
- Multiple stacked translucent layers.
- Heavy blur behind ordinary content.
- Bright glowing borders or exaggerated reflections.
- Making every button, tile, and section look like a floating glass object.

**Default surface treatment should be solid, subtly differentiated dark surfaces—not glass.**

### Personality without emojis

Do not use emojis as UI decoration, section icons, status indicators, or substitutes for designed iconography.

Use:
- The project's existing icon library.
- Simple, consistent line icons.
- Carefully selected image thumbnails and cover art.
- Typography, spacing, color, and motion to create personality.

Do not add icons to every heading or card simply to fill space.

---

## 2. Preserve the existing product

The **wishlist page** (`/wishlist/[id]`) is the strongest existing screen and is the visual reference for the others.

Preserve its:
- Dark visual foundation.
- Fade from the list's own color into the page. The owner picks that color; it is not an app color.
- Clear product rows with thumbnail, title, and price.
- Simple sorting controls.
- Overall restrained presentation.

Do not redesign the wishlist page as part of this work unless a small shared component needs to be standardized.

### Existing navigation

The bottom navigation is four places:
- Home
- Lists
- Friends
- You

The bar holds places, not actions. Each action sits on the page it belongs to:
- **New list:** "New List", a white text button at the right of the Lists header, on Mine only.
- **New item:** the + icon in the header of your own wishlist. It stays an icon, with no label.
- With no lists, or no items on a list, the empty message has a button for it.

The bar stays docked to the bottom edge, solid, and full width. It does not float. Do not add extra tabs.

### Existing content model

Each tile represents a wishlist. A wishlist can have:
- A cover image
- A title
- An item count
- An owner (where relevant)
- An optional due date

Do not treat wishlist tiles as individual products. The product rows belong inside the wishlist detail screen.

---

## 3. Visual foundations

Use the current dark appearance as the default. The app should feel rich and comfortable in dark mode, not like a flat black webpage.

### Color tokens

Colors in use are in `desktop/src/styles/common.ts` as `COLORS` and `PHONE`. Add the others there when a screen first needs them, rather than writing values into components.

| Token | Value | Usage |
|---|---|---|
| Background | `#141414` | Every page and the bottom bar |
| Surface | `#1C1C1E` | Cards and grouped content |
| Surface Elevated | `#262629` | Selected controls |
| Surface Pressed | `#343438` | Pressed state, secondary buttons |
| Primary Text | `#FFFFFF` | Titles, important content, text buttons |
| Secondary Text | `#A1A1AA` | Supporting labels, metadata, and "Show all" links |
| Divider | `#303035` | Lines between rows |
| Main button | `#FFFFFF` with `#141414` text | The one main action, like "Create wishlist" on an empty page |
| Theme red | `rgb(196, 30, 58)` | Alert dots |
| Error red | `#EF4444` | Buttons that delete |
| Red text | `#F2758A` | Urgent dates. The theme red is too dark for small text on this background |
| Success | `#75B895` | Positive status only |

**Red means something needs attention:** an alert, an urgent date, or deleting. Do not use it for ordinary buttons, links, or selected states.

There is no app-wide accent color. Do not make blue one.

### Gradient usage

The fade belongs to the wishlist page only. There it means something: it is that list's own color. Repeated elsewhere it becomes decoration and makes the wishlist page less distinct. We tried a grey one on Profile and removed it.

Every other page is plain `#141414` from the status bar down. Covers and photos bring the color.

Avoid:
- A full-screen saturated gradient.
- Gradients on cards in a row or grid.
- Bright colored borders.
- Gradients that reduce text contrast.

### Dates

- Up to 60 days away: "today", "tomorrow", "in 6 days".
- Further away: "Jun 2029".
- Undated or past: show nothing.

### Typography

Use the existing system font, which is SF Pro on an iPhone.

Suggested hierarchy:
- Screen title: 28–34 pt, semibold or bold.
- Section title: 20–24 pt, semibold.
- Wishlist title: 16–18 pt, medium or semibold.
- Body/supporting text: 14–16 pt, regular.
- Metadata: 12–14 pt, regular or medium.

Size text in `rem` so it scales. Avoid excessive font weights and all-caps labels.

### Shape and spacing

- Covers, photos and buttons on Home and Lists use the wishlist page's small corners: `md`, 6 px. Do not round them further.
- Something nested inside a rounded control goes one step smaller (`sm`).
- Pills: fully rounded only when the control is genuinely pill-shaped.
- Use a consistent spacing scale (for example 4, 8, 12, 16, 20, 24, 32).
- Prefer generous, deliberate spacing over decorative dividers.
- **People and items are ruled rows. Wishlists are covers.** Rows use one hairline between them (`PlainRow`); covers sit in a grid or carousel with no lines (`WishlistPreviewCard`).
- Respect safe areas and the bottom navigation.

Do not wrap every section in a card. Use grouping and spacing first; use a surface only when it adds meaningful structure.

---

## 4. Home screen (built)

### Section order

1. Greeting and notification bell
2. **Up Next**, when a friend's list is due within 60 days
3. Items Claimed, when something is due soon
4. Your Lists
5. Friends' Lists
6. Items Claimed, when nothing is due soon

### Sections

#### Greeting / header

Keep the personal greeting as the main screen heading, with no subtitle. Keep the notification bell in the upper-right. The profile is already in the bottom bar's You tab.

#### Up Next

Keep this section and its rules, described in [homepage.md](v3.0.0/homepage.md). It is the only section that asks the user to act, so it leads when it exists.

- No fade and no colored card. The cover brings the color.
- One list: cover on the left with title, owner and date beside it, then claim progress and a full-width "View list" button. A large centered cover pushed Your Lists off the screen.
- Several lists on one date: the date as the heading and a row for each list.
- Nothing within 60 days: leave it out. The page must look finished without it.

#### Items Claimed

An empty message should not take the best spot on the page, so this moves below the lists when nothing is due soon.

Recommended treatment:
- A compact section heading with a clear “Show all” action.
- A concise status sentence when there are no items due soon.
- If useful data is available, show a small summary of claimed items and their upcoming dates.
- Use one restrained surface or compact metric treatment only if it improves hierarchy.

Example empty/quiet state:
“Nothing due soon”
“2 items claimed for later dates.”

Do not invent statistics or display placeholder numbers. Use real app data only.

#### Your Lists

This is the main visual focus of Home whenever Up Next is not showing.

Keep the horizontal scrolling collection layout.

Improve each wishlist preview with:
- A consistent image container.
- A clear title.
- Item count.
- Optional concise metadata only when it helps.
- A subtle surface or image treatment that makes the card feel intentional.

Use consistent card widths and image aspect ratios. Keep enough horizontal spacing that the row feels curated rather than cramped.

Line the first cover up with the section heading.

Avoid truncating every title too aggressively. Allow two lines when necessary, or use a layout that handles long names gracefully.

The “Show all” action should navigate to Lists.

#### Friends' Lists

Keep the social discovery section, but make ownership and context clearer.

Each preview should communicate:
- Wishlist cover
- Wishlist title
- Friend/owner name
- Relevant date, if available, on its own line so it never cuts off the owner's name

Use a consistent card layout with Your Lists, but distinguish friend-owned content through metadata—not a completely different visual language.

Do not use emojis or decorative social badges.

### Home screen success criteria

- The greeting is clear but does not dominate the screen.
- The user can quickly understand claimed-item status.
- Up Next leads when it exists; otherwise their own wishlists do.
- Friends' lists feel like a useful social feature.
- The page has more visual rhythm without becoming cluttered.
- The screen remains easy to scan while scrolling.

---

## 5. Lists screen (built)

### A. Header and ownership switcher

Keep “Wishlists” as the screen title. On Mine, "New List" sits at its right as a white text button, like "Add Friend" on Friends.

Keep the Mine / Friends' distinction. Refine the segmented control so it feels like a native iOS control:
- Subtle track surface.
- Clear selected state.
- Good contrast between selected and unselected labels.
- Smooth, restrained selection animation.
- Comfortable touch target.

Do not make the segmented control overly tall or glossy.

### B. Active and inactive lists

- Active lists come first with no heading, straight under the Mine / Friends' switch.
- The rest go under one heading, "Inactive". Leave it out when there are none.
- The same rule decides it on every page. See [active-lists.md](wishlist/active-lists.md).
- Do not add an All / Active / Inactive filter. It hides lists behind a control.

### C. Wishlist grid cards

This is the most important Lists screen change.

Each tile should feel like a designed collection card, not an image placed above a label.

Recommended card structure:
1. Consistent image/cover container.
2. Wishlist title.
3. Item count.
4. Date, if there is one.

#### Image treatment

Covers vary a lot: photographs, logos, transparent artwork, and white backgrounds. The app cannot tell these apart, and people already crop covers to a square when they upload them. So treat every cover the same way:

- A square container, filled edge to edge.
- The list's own color behind it, so transparent artwork has a backing. Use Surface if the list has no color.

The image should be the visual anchor of the card.

#### Card surface

No surface around the card: a cover with its text beneath, corners `md` (6 px), as on the wishlist page. No shadow, outline, or blur.

### D. Empty states

Design intentional empty states for:
- No wishlists of your own.
- No friend wishlists.

Use concise copy and a clear next action where appropriate. Avoid oversized illustrations or emoji.

### E. Search and sort

The same on Mine and Friends'.

- A search field under the switch. It matches list names, and owners' names on Friends'.
- Sort buttons under it: Soonest, Newest, A–Z. Always visible, as on the wishlist page; tapping the chosen one again clears it.
- Both apply to active and inactive lists, which stay in their own sections.
- Hide them when there are no lists at all.
- No "recently updated" sort: the updated date on a list is not a reliable sign of new items.

### Lists screen success criteria

- The grid looks cohesive even when cover images vary.
- Titles and item counts are easy to scan.
- Mine / Friends' is clear.
- Current lists start right under the switch.
- The page feels visually related to Home and the detail screen.
- The cards do not compete with the actual wishlist content.

---

## 6. Friends screen (built)

- Title "Friends" with the number of friends beneath, and "Add Friend" as a white text button.
- One list, no tabs. Requests appear above friends, only while there are any.
- Each request is a card, because it needs an answer: a white "Accept" and a grey "Decline", always as words.
- Friends are ruled rows: photo, name, @username, chevron. Keep the username, since names repeat.
- No friends yet: a short message and an "Add Friend" button.

---

## 7. Profile screen (built)

- Centered photo, name and @username on the plain background, with no fade. The header scrolls away with the page.
- Initials when there is no photo.
- Sizes as compact cards, two to a row, with their line icons. "Edit" is a white text button.
- A friend's lists as a two-column grid of wishlist covers.

---

## 8. Shared components and interaction

Create or refine reusable components rather than styling each screen independently.

Already built, in `desktop/src/components/common/`:
- `PlainRow`: ruled row for people and items.
- `WishlistPreviewCard`: wishlist cover with its details, and `WishlistPreviewGrid` for two to a row.
- `SectionHeader`: section title with an optional "Show all".
- `EmptyState`: title, message and one button.

Follow the project's existing naming and only add a component when two screens need it.

### WishlistPreviewCard

The Home and Lists screens should share the same visual language for wishlist previews.

The card may have different sizes/layouts depending on context:
- Home: compact horizontal carousel card.
- Lists: two-column grid card.

Keep image treatment, typography, corner radius, metadata styling, and interaction states consistent.

### Interaction states

Implement polished but restrained states:
- Press: subtle scale or surface-color change.
- Selected: a lighter neutral surface and white text.
- Loading: skeletons that match the final layout.
- Empty: concise message and useful next action.
- Disabled: accessible contrast without looking active.

Avoid excessive bounce, spring, or parallax effects. Motion should communicate state and make the app feel responsive—not become the main attraction.

### Accessibility

- Maintain readable contrast.
- Use accessible labels for icon-only buttons.
- Keep touch targets comfortably sized (ideally around 44 × 44 pt or larger).
- Do not rely on color alone to communicate status.
- Respect Reduce Motion.
- Ensure long wishlist names and large text do not break layouts.

---

## 9. Explicitly avoid

- Emojis in the interface.
- Excessive Liquid Glass or glassmorphism.
- Blur behind every card or section.
- Gradients outside the wishlist page.
- Neon glows and glowing borders.
- Decorative icons beside every heading.
- Excessive pills, badges, and status chips.
- Heavy shadows on dark surfaces.
- A generic admin-dashboard appearance.
- Overly dense statistics.
- Replacing useful content with oversized hero artwork.
- Changing the existing bottom navigation without a strong reason.
- Redesigning the wishlist page unnecessarily.
- Red on ordinary buttons, or a blue accent.
- Inventing or hardcoding data that should come from the app.

---

## 10. Implementation guidance for the agent

Before changing code:

1. Inspect the current project structure, framework, styling system, and existing reusable components.
2. Identify the source of truth for wishlist data, status, item counts, ownership, and timestamps.
3. Inspect the existing wishlist page to understand its colors, gradient, typography, and shared navigation.
4. Reuse existing data and functionality. Do not introduce mock data into production UI.
5. Identify the smallest set of shared components/tokens that can make the screens consistent.

Then implement:

1. Reuse the shared design tokens.
2. Extend the shared wishlist preview card for Home and Lists.
3. Redesign the Lists grid, with inactive lists under one heading.
4. Redesign the Home screen hierarchy and collection sections.
5. Polish transitions, loading states, and empty states.
6. Verify the result at iPhone size (393 px wide), at 320 px, and on desktop to confirm nothing moved there.

### Technical constraints

- Follow the project's existing framework and architecture.
- Do not migrate frameworks or introduce a new UI library just for this redesign.
- Preserve existing routes, data flows, and actions.
- Avoid unnecessary dependencies.
- Keep components responsive to different iPhone sizes and safe areas.
- Do not break the existing wishlist detail page or bottom navigation.
- If a proposed feature requires data that does not exist, leave it out or clearly report the missing data requirement rather than fabricating it.

---

## 11. Definition of done

The redesign is complete when:

- [ ] Home, Lists, Friends and Profile look like parts of the same product as the wishlist page.
- [ ] The visual direction feels modern, Apple-inspired, and subtly playful.
- [ ] No emojis are used as UI decoration.
- [ ] Liquid Glass is not used as the default surface style.
- [ ] Wishlist images have consistent, intentional containers without damaging their original composition.
- [ ] Home has a clear hierarchy and useful content density.
- [ ] Lists has a polished, cohesive two-column grid.
- [ ] Mine / Friends' and active / inactive lists are easy to understand.
- [ ] Existing functionality, data, routes, and navigation still work.
- [ ] The interface remains accessible and responsive.
- [ ] The wishlist page and the desktop layout remain visually intact.

## Final design principle

**Make it feel like an app Apple could have designed, but give it a personality Apple wouldn't have needed to add.**

Keep the interface calm and intuitive. Let the wishlist imagery, neutral tonal palette, thoughtful typography, and small moments of interaction provide the character. Red is kept for things that need attention. The result should feel premium and playful—not glassy, flashy, or overdesigned.
