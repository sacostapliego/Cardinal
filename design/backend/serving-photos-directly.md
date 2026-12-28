# Serving photos without the API

Not planned yet; listed in `design/future-ideas.md`. Written in December 2026,
after `improving-performance.md` added small photo copies and year-long browser
caching.

## Where things stand

Every photo still travels through the API. When the browser asks for one, the
backend looks the item up in the database, checks the token, downloads the photo
from S3, and sends it on. With small copies and year-long caching this happens far
less often, but each first view of a photo still uses a database connection, CPU
and bandwidth on a small server, and adds a hop.

There are two ways to remove that, in order of effort.

## Option 1: take the database out of the image route (same stack)

Today the route needs the database to turn an item id into an S3 key and to check
the token. If the URL carried the key itself, signed with the same HMAC as today
(`/images/<key>?t=<hmac of key>`), the route could check the signature and fetch
from S3 without the database.

- **Access is unchanged.** Today's token is already derived from the stored URL,
  and only someone who was sent the item has it.
- **Caching keeps working.** Every URL stays stable.
- **What it saves:** a list page no longer uses a database connection per photo.
  The photo itself still passes through the backend.

A small change: a new route, and the serializer sending the new URL.

## Option 2: let the browser fetch from AWS directly

The API would hand out URLs that point at S3, or at CloudFront in front of it,
and the backend would not touch photos at all.

- **Plain S3 signed URLs** are the obvious choice, but each signature includes the
  moment it was made, so **the URL is different every time the API returns the
  item**. The browser sees a new URL on every page load and downloads the photo
  again, so the year-long cache would stop working. Avoiding that means signing as
  of a fixed time (say, the start of the day), which boto3 does not offer
  directly. S3 also charges about $0.09/GB for downloads.
- **CloudFront signed URLs** fit better. A "canned policy" signature contains only
  an expiry time, so rounding the expiry (to the end of next week, say) keeps a
  photo's URL the same for a week, and the browser cache keeps working. CloudFront
  serves from locations near the viewer, and its free tier (1 TB a month) easily
  covers this app. Setup:
  - a CloudFront distribution in front of the bucket, with Origin Access Control
    so only CloudFront can read it
  - a signing key pair, with the private key as a backend environment variable
  - signing in `services/item_serializer.py`, where `image_token` is set today
- **Privacy stays the same or improves.** Today's tokened URLs never expire, so a
  leaked one works forever. A CloudFront URL stops working at its expiry.
- **Caution:** a private photo must never be cached under a URL someone else could
  guess. With signed URLs the signature is part of the URL, so only people who
  hold the URL ever reach the cached copy. That is the same guarantee as today's
  token.

## When to do it

Not yet. Option 1 is worth doing if the image route shows up as slow, or the
database connection limit is hit again. Option 2 is worth doing when traffic grows
enough that photo bandwidth or CPU on the backend becomes the limit.
