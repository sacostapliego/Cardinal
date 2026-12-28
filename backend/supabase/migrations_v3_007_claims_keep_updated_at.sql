-- =============================================================================
-- v3 migration 007: claims do not move updated_at
-- =============================================================================
-- Run after migrations_v3_006_saved_wishlists_cascade.sql.
--
-- The owner of a blind list can see each item's updated_at, so an item whose
-- date moved without an edit was an item somebody had just claimed. The API no
-- longer changes it on a claim, but a timestamp trigger on the table would still
-- do so. This puts the old value back whenever claimed_at changes, which only
-- claiming and unclaiming do.
-- =============================================================================

BEGIN;

-- 1. Hide claims that already moved the date. A claim set both columns to the
-- same NOW(), so equal values mean the date came from the claim, not an edit.
-- Those rows go back to 'never edited'; an earlier edit date was already lost.
-- User triggers are off for this one statement, or it would set the date again.
ALTER TABLE public.wishlist_items DISABLE TRIGGER USER;

UPDATE public.wishlist_items
   SET updated_at = NULL
 WHERE claimed_at IS NOT NULL
   AND updated_at = claimed_at;

ALTER TABLE public.wishlist_items ENABLE TRIGGER USER;

-- 2. Keep it from happening again.
CREATE OR REPLACE FUNCTION public.keep_updated_at_on_claim()
RETURNS trigger
LANGUAGE plpgsql
SET search_path = ''
AS $$
BEGIN
  NEW.updated_at = OLD.updated_at;
  RETURN NEW;
END;
$$;

-- Triggers run in name order. The zz_ puts this one after the timestamp trigger.
DROP TRIGGER IF EXISTS zz_keep_updated_at_on_claim ON public.wishlist_items;

CREATE TRIGGER zz_keep_updated_at_on_claim
  BEFORE UPDATE ON public.wishlist_items
  FOR EACH ROW
  WHEN (OLD.claimed_at IS DISTINCT FROM NEW.claimed_at)
  EXECUTE FUNCTION public.keep_updated_at_on_claim();

COMMIT;
