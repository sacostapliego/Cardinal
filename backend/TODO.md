# TODO

Fix the two lint warnings in `desktop/` (they don't fail the build, but a
future plugin version could promote them to errors the way
`react-hooks/set-state-in-effect` just was):

- [ ] `src/components/layout/SideBar.tsx:93` — unused `eslint-disable` directive
- [ ] `src/components/profile/ProfileImageCropper.tsx:144` — raw `<img>` instead of `next/image`

Fix soon, from the backend security review:

- [ ] `routes/auth.py:76` — register still says "Email already registered"; hiding it needs email verification (send a link instead of answering)
- [ ] `routes/users.py:85` — the new email is still not verified; needs an email provider
- [ ] `src/services/api.ts:14` (desktop) — no global 401 handling, so an open tab fails quietly once the 90-day token expires
- [ ] `src/views/SettingsPage.tsx:211` (desktop) — Reset Password is a stub, and changing a password is the only way to revoke a stolen 90-day token
- [ ] `src/utils/storage.ts:23` (desktop) — Safari can clear localStorage and script-set cookies after 7 days, so iPhone users may sign in more often than 90 days

Password reset ("Forgot password?" on the login page; also unblocks the two email-verification items above):

- [ ] Pick an email provider and verify the sending domain (SPF, DKIM, DMARC records in DNS). Resend is free up to 3,000 emails a month; AWS SES costs about $0.10 per 1,000 and sits next to the S3 setup
- [ ] Migration: `password_reset_tokens` table (`user_id`, `token_hash`, `expires_at`, `used_at`), plus `users.password_changed_at`
- [ ] `POST /auth/forgot-password` — rate limited; always answers "if that account exists, we sent a link" so it never reveals whether an email is registered; stores only a SHA-256 hash of a `secrets.token_urlsafe(32)` token, valid 30–60 minutes
- [ ] `POST /auth/reset-password` — checks the hash, expiry and that it is unused, applies the 8-character minimum and bcrypt, marks the token used and sets `password_changed_at`
- [ ] `middleware/auth.py` — reject JWTs issued before `password_changed_at`, so a reset signs out every other device
- [ ] Desktop: "Forgot password?" link on the login page, a request page and a `/auth/reset?token=` page; replace the stub in `SettingsPage.tsx`

Low priority:

- [ ] `requirements.txt:2` — versions are unpinned, so a deploy can pull a breaking release
- [ ] `requirements.txt:20` — remove unused `python-jose` and `passlib`, and declare `PyJWT` and `bcrypt` directly
- [ ] `Dockerfile:1` — container runs as root
- [ ] `Dockerfile:10` — add a `.dockerignore`, a local build copies `.env` into the image
- [ ] `routes/relationships.py:125` — compares a UUID to a string, so a user can friend themselves
- [ ] `models/item_contribution.py:75` — pledge amount accepts infinity
- [ ] `services/scraper.py:93` — the address check and the fetch resolve DNS separately, so a rebinding domain could still reach a private address; pin the checked IP if this matters
- [ ] `routes/items.py:222` — `limit` has no maximum (same at `routes/items.py:422`, `routes/wishlists.py:110` and `routes/wishlists.py:269`)
- [ ] `main.py:32` — localhost origins are still allowed in production
- [ ] `routes/auth.py:47` — `datetime.utcnow()` is deprecated

Link scraper:

- [ ] Share to app (once there is a phone app) — many big shops (Abercrombie, Zara, H&M, Sephora, Lululemon, Home Depot, Costco, eBay) block the server with bot protection, so `services/scraper.py` only gets "This store blocks automatic lookups". Reading the page on the user's own phone avoids that and costs the server nothing:
  - iOS: a Safari share extension can run a script on the open page (`NSExtensionJavaScriptPreprocessingFile`) and pass back the product tags
  - Android: the share sheet only passes the link, so load it in a hidden in-app WebView and read the tags there
  - Either way, reuse the parsing order from `scrape_generic` (schema.org JSON-LD, then microdata, then Open Graph) on the device and fall back to the server scraper, then the manual form
- [ ] Uniqlo and Target return name and picture but no price; they add the price with JavaScript after load, which the scraper never runs. Share to app would cover these too

Background removal:

- [ ] `desktop/src/components/items/ItemForm.tsx:154` — use Cloudflare Images `segment=foreground` for regular photos, test on a free account first (free for 5,000 unique images a month, then fails with no charge)
