# TODO

Fix soon, from the backend security review:

- [ ] `routes/auth.py:96` — register still says "Email already registered"; hiding it needs email verification (send a link instead of answering)
- [ ] `routes/users.py:74` — the new email is still not verified; needs an email provider
- [ ] `src/views/SettingsPage.tsx:211` (desktop) — Reset Password is a stub, and changing a password is the only way to revoke a stolen 90-day token
- [ ] `src/utils/storage.ts:23` (desktop) — Safari can clear localStorage and script-set cookies after 7 days, so iPhone users may sign in more often than 90 days

Password reset and email verification ("Forgot password?" on the login page; needs a domain to send from, and unblocks the email and password items above):

- [ ] Buy the domain on Vercel, where the site already is. The site can stay on `vercel.app`; the domain can be used for email only
- [ ] SES console, same region as the S3 bucket: create an identity for the domain with Easy DKIM on. It lists three CNAME records
- [ ] Vercel > Domains > the domain > DNS records: add those three CNAMEs. Leave the domain itself off the end of each name, Vercel adds it. Add a TXT record named `_dmarc` with the value `v=DMARC1; p=none;`
- [ ] Wait for SES to show the domain as verified, then request production access. Until AWS approves it, SES only sends to addresses verified by hand
- [ ] IAM: allow `ses:SendEmail` for the AWS user the API already uses, limited to this domain
- [ ] Render: add a `SES_FROM_EMAIL` variable, such as `noreply@<domain>`
- [ ] Code: send through the SES API with `boto3`, not SMTP, because free Render services block the SMTP ports. Then build password reset first (below), then verifying a new email, then the register change
- [ ] Migration: `password_reset_tokens` table (`user_id`, `token_hash`, `expires_at`, `used_at`)
- [ ] `POST /auth/forgot-password` — rate limited; always answers "if that account exists, we sent a link" so it never reveals whether an email is registered; stores only a SHA-256 hash of a `secrets.token_urlsafe(32)` token, valid 30–60 minutes
- [ ] `POST /auth/reset-password` — checks the hash, expiry and that it is unused, applies the 8-character minimum and bcrypt, and marks the token used. Changing the password already signs out every device (`session_stamp` in `middleware/auth.py`)
- [ ] Desktop: "Forgot password?" link on the login page, a request page and a `/auth/reset?token=` page; replace the stub in `SettingsPage.tsx`
- [ ] Optional, to move the site to the domain too: add it to the Vercel project, then update `allow_origins` in `main.py`, `PUBLIC_FRONTEND_URL` on Render, `NEXT_PUBLIC_APP_URL` on Vercel, and the hardcoded `cardinalwishlist.vercel.app` in `routes/wishlists.py`

Link scraper:

- [ ] Share to app (once there is a phone app) — many big shops (Abercrombie, Zara, H&M, Sephora, Lululemon, Home Depot, Costco, eBay) block the server with bot protection, so `services/scraper.py` only gets "This store blocks automatic lookups". Reading the page on the user's own phone avoids that and costs the server nothing:
  - iOS: a Safari share extension can run a script on the open page (`NSExtensionJavaScriptPreprocessingFile`) and pass back the product tags
  - Android: the share sheet only passes the link, so load it in a hidden in-app WebView and read the tags there
  - Either way, reuse the parsing order from `scrape_generic` (schema.org JSON-LD, then microdata, then Open Graph) on the device and fall back to the server scraper, then the manual form
- [ ] Uniqlo and Target return name and picture but no price; they add the price with JavaScript after load, which the scraper never runs. Share to app would cover these too

Background removal:

- [ ] `desktop/src/components/items/ItemForm.tsx:154` — use Cloudflare Images `segment=foreground` for regular photos, test on a free account first (free for 5,000 unique images a month, then fails with no charge)

AWS services worth using (S3 is already connected):

- [ ] CloudFront — serve S3 images directly instead of sending every one through the API. Free up to 1 TB and 10 million requests a month. Images on private lists would need signed links, to keep what `image_token` does now
- [ ] SES — send the verification and password reset emails the security items above are waiting on. Roughly $0.10–0.16 per 1,000 emails, depending on the plan. Not needed if login moves to Supabase Auth, which covers both
- [ ] Lambda — run background removal (`_remove_white_background` in `routes/items.py`) off the API server; a 1200px image took 1.9 seconds on a PC. Free up to 1 million requests and 400,000 GB-seconds a month. Moving that code into the browser would be simpler and also free, and Cloudflare Images (above) is the other option
