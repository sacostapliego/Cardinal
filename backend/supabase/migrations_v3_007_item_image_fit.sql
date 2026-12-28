-- =============================================================================
-- v3 migration 007: how an item's photo fills its square
-- =============================================================================
-- Run after migrations_v3_006_saved_wishlists_cascade.sql.
--
-- 'contain' is how every item has always been shown: the whole photo, padded
-- inside the tile on the list's colour. 'cover' fills the square edge to edge,
-- for screenshots and photos that would otherwise show a border inside the
-- list's own border.
--
-- Every existing row becomes 'contain', so nothing on screen changes.
-- =============================================================================

BEGIN;

ALTER TABLE public.wishlist_items
    ADD COLUMN IF NOT EXISTS image_fit character varying(10) NOT NULL DEFAULT 'contain';

ALTER TABLE public.wishlist_items
    DROP CONSTRAINT IF EXISTS wishlist_items_image_fit_check,
    ADD CONSTRAINT wishlist_items_image_fit_check CHECK (image_fit IN ('contain', 'cover'));

COMMIT;
