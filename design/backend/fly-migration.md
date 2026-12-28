# Moving the backend from Render to Fly.io

Planned for January 2027. Today the backend runs on Render's Starter instance in
Ohio for $7/month. Fly.io's equivalent in Ashburn, Virginia costs about
$3.70/month and sits in the same region as the database and the S3 bucket
(us-east-1), which removes 10–15 ms from every query and S3 call. See "Hosting" in
`improving-performance.md`.

Prices were checked in December 2026; confirm them at fly.io/docs/about/pricing
before starting.

## What it costs

| | Fly.io (`iad`) | Render (today) |
| --- | --- | --- |
| Machine | shared-cpu-1x, 512 MB: ~$3.69/month | 0.5 CPU, 512 MB: $7/month |
| Traffic out | $0.02/GB in North America | Included up to the plan limit |
| Sleeps when idle | Only if allowed to (turned off below) | No |
| Deploys on push | Through a GitHub Action (below) | Built in |

Avoid two extras that are easy to pick up by accident: a **second machine**
(`fly launch` creates two by default, which doubles the cost and the database
connections) and a **dedicated IPv4 address** ($2/month; the shared one is free
and enough).

## Before starting

1. **`backend/.dockerignore`** (done). Fly builds from the files in `backend/`, and
   without this a local `.env` (every secret) and the `venv` folder end up in the
   image. This also closes the `.dockerignore` item in `backend/TODO.md`.

   ```
   .env
   venv/
   __pycache__/
   .pytest_cache/
   tests/
   ```

2. **Change how rate limiting finds the caller's IP** (`client_ip` in
   `services/rate_limit.py`). On Render, Cloudflare overwrites `True-Client-IP`
   and `CF-Connecting-IP`, so they can be trusted. Fly has no Cloudflare in front,
   so a visitor could set those headers to any value and get a fresh rate limit on
   every request. Fly's proxy sets `Fly-Client-IP` itself. Fly also sets
   `FLY_APP_NAME` inside every machine, so the code can tell where it runs:

   ```python
   if os.getenv('FLY_APP_NAME'):
       ip = request.headers.get('fly-client-ip')
       return ip.strip() if ip else (request.client.host if request.client else 'unknown')
   ```

   Keep the Render branch until Render is shut down. Add a test for each branch.

3. **Copy the production environment values from Render** (Dashboard → the API
   service → Environment), not from a local `.env`. The backend reads:
   `DATABASE_URL`, `JWT_SECRET`, `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`,
   `AWS_REGION`, `AWS_BUCKET_NAME`, `PUBLIC_API_URL`, `PUBLIC_FRONTEND_URL`.

   **`JWT_SECRET` must be exactly the same.** It signs every login token and
   every photo token. A different value signs everyone out and changes every
   photo URL.

## Steps

### 1. Create the app (nothing is deployed yet)

Install `flyctl` (`brew install flyctl`), then `fly auth signup` or
`fly auth login`. A card is required.

From `backend/`:

```
fly launch --no-deploy --name cardinal-wishlist-api --region iad
```

It finds the Dockerfile. If it offers to set up Postgres, Redis or other
services, say no: the database stays on Supabase. Replace the `fly.toml` it
writes with:

```toml
app = "cardinal-wishlist-api"
primary_region = "iad"

[env]
  # The Dockerfile starts uvicorn on $PORT
  PORT = "8080"

[http_service]
  internal_port = 8080
  force_https = true
  # Always on: never stop the machine when idle
  auto_stop_machines = "off"
  auto_start_machines = true
  min_machines_running = 1

  [[http_service.checks]]
    method = "GET"
    path = "/"
    interval = "30s"
    timeout = "5s"
    grace_period = "15s"

[[vm]]
  size = "shared-cpu-1x"
  memory = "512mb"
```

Commit `fly.toml`; it holds no secrets.

### 2. Set the secrets

```
fly secrets set DATABASE_URL='…' JWT_SECRET='…' AWS_ACCESS_KEY_ID='…' \
  AWS_SECRET_ACCESS_KEY='…' AWS_REGION=us-east-1 AWS_BUCKET_NAME='…' \
  PUBLIC_API_URL=https://cardinal-wishlist-api.fly.dev \
  PUBLIC_FRONTEND_URL=https://cardinalwishlist.vercel.app
```

Type them in the terminal, never into a file in the repo.

### 3. Deploy one machine

```
fly deploy --ha=false
fly scale count 1
fly ips list
```

`--ha=false` and `scale count 1` make sure only one machine runs. If
`fly ips list` shows a dedicated v4 address, release it with
`fly ips release <address>`; the shared v4 address stays.

**Database connections:** each backend may hold up to 7 (`models/base.py`), and
Supabase's session pooler allows 15 in total. Render plus one Fly machine is 14,
so don't run a local backend against production during the switch.

### 4. Check it

- `curl https://cardinal-wishlist-api.fly.dev/` answers `{"Wish":"List"}`
- `fly logs` shows no errors; `fly status` shows one machine, `started`
- Run the frontend locally against it:
  `NEXT_PUBLIC_API_URL=https://cardinal-wishlist-api.fly.dev/ npm run dev`
  (keep the trailing slash; the frontend appends paths straight onto it). Sign in,
  open a list, open an item, add an item with a photo, claim as a guest in a
  private window.

### 5. Switch the frontend

In Vercel → Project → Settings → Environment Variables, set `NEXT_PUBLIC_API_URL`
to `https://cardinal-wishlist-api.fly.dev/` and **redeploy**. `NEXT_PUBLIC_`
values are fixed into the build, so changing the variable alone does nothing.

Links people have already shared are not affected: they point at the Vercel site,
not the API. Signed-in users stay signed in, because `JWT_SECRET` is unchanged.

### 6. Deploy on push

Render deploys on every push to `main`; Fly needs a GitHub Action. Create a
deploy token with `fly tokens create deploy`, save it in GitHub → repository
Settings → Secrets → Actions as `FLY_API_TOKEN`, and add
`.github/workflows/deploy-backend.yml`:

```yaml
name: Deploy backend to Fly

on:
  push:
    branches: [main]
    paths: ['backend/**']

concurrency: deploy-backend

jobs:
  deploy:
    runs-on: ubuntu-latest
    defaults:
      run:
        working-directory: backend
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: '3.13'
      - run: pip install -r requirements.txt
      - run: python -m pytest -q
      - uses: superfly/flyctl-actions/setup-flyctl@master
      - run: flyctl deploy --remote-only --ha=false
        env:
          FLY_API_TOKEN: ${{ secrets.FLY_API_TOKEN }}
```

It runs the tests first, so a failing test stops the deploy. Unlike Render, a
push that only touches the frontend no longer redeploys the backend.

The ordering rule from `improving-performance.md` still applies: when a
frontend change needs a new backend route, push the backend commit first and
wait for the Action to finish.

### 7. Turn off Render

Leave Render running for a few days as the way back. If anything goes wrong,
point `NEXT_PUBLIC_API_URL` back at `https://cardinal-wishlist-api.onrender.com/`
and redeploy Vercel.

Once Fly has been fine for a few days, suspend the Render service (and delete it
later), so it stops billing and stops holding database connections.

### 8. Clean up

- `services/rate_limit.py`: remove the Render/Cloudflare branch
- `routes/wishlists.py`: the `PUBLIC_API_URL` fallback still names the Render URL
- `main.py`: the Render API origin in the CORS list can go (the frontend
  origins stay)
- `models/base.py` and `performance.md`: comments that say "Render"
- The mobile app, if it is ever built against production, needs the new API URL
- Remove the Fly item from `desktop/src/TODO.md`

## Checklist

- [x] `.dockerignore` added
- [ ] `client_ip` reads `Fly-Client-IP` on Fly, with a test
- [ ] App created in `iad`, `fly.toml` committed
- [ ] Secrets set, `JWT_SECRET` copied exactly
- [ ] One machine, no dedicated IPv4
- [ ] Checked with a local frontend against the Fly URL
- [ ] Vercel `NEXT_PUBLIC_API_URL` switched and redeployed
- [ ] GitHub Action deploying on push
- [ ] Render suspended after a few quiet days
- [ ] Clean-up done
