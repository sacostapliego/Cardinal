# Wishlist

## Hosting

- **API:** `backend/` (FastAPI) runs on Render's $7/month paid plan, so it does not go to sleep between visits. Slow first loads are not cold starts.
- **Site:** `desktop/` (Next.js) runs on Vercel at `cardinalwishlist.vercel.app`.
- **Database:** Postgres on Supabase. The API connects to it directly. Migrations in `backend/supabase/` are run by hand in Supabase.
- **Images:** AWS S3, always served through the API.
