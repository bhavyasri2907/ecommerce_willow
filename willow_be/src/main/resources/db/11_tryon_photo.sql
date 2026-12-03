-- ============================================================================
-- Willow - try-on photo for products
-- Database: willow_local (PostgreSQL)
--
-- New columns: products.try_on_image_url, products.try_on_length
-- Run after 10_virtual_tryon.sql.
--
-- Optional photo the seller adds only for virtual try-on: the garment alone,
-- front view, on a plain background. It isn't shown in the product gallery.
-- When it is empty, try-on uses the product's cover photo.
-- ============================================================================

BEGIN;

ALTER TABLE products ADD COLUMN IF NOT EXISTS try_on_image_url VARCHAR(500);

-- Where the hem falls (WAIST, HIP, THIGH, KNEE, CALF, ANKLE). Empty = worked out from the
-- product name and photo. Long tops and frocks need it so try-on doesn't tuck them in.
ALTER TABLE products ADD COLUMN IF NOT EXISTS try_on_length VARCHAR(10)
    CHECK (try_on_length IN ('WAIST', 'HIP', 'THIGH', 'KNEE', 'CALF', 'ANKLE'));

COMMIT;
