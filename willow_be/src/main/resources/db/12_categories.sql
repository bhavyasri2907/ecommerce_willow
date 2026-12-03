-- ============================================================================
-- Willow - categories and subcategories
-- Database: willow_local (PostgreSQL)
--
-- New columns: products.category, products.subcategory
-- Changed: products.type also allows DRESS
-- Run after 11_tryon_photo.sql.
--
-- The category tree (per gender) lives in the backend (CatalogTaxonomy.java) and
-- is served at GET /api/catalog/categories. `type` stays as the coarse group used
-- for SKUs, stock and analytics; the backend sets it from the subcategory.
-- Existing products get their type's default category; sellers can refine it.
-- ============================================================================

BEGIN;

ALTER TABLE products DROP CONSTRAINT IF EXISTS ck_products_type;
ALTER TABLE products ADD CONSTRAINT ck_products_type
    CHECK (type IN ('TOP', 'PANTS', 'DRESS', 'SHOES', 'BAG', 'ACCESSORY'));

ALTER TABLE products ADD COLUMN IF NOT EXISTS category    VARCHAR(30);
ALTER TABLE products ADD COLUMN IF NOT EXISTS subcategory VARCHAR(40);

UPDATE products SET category = CASE type
        WHEN 'TOP'       THEN CASE WHEN gender = 'MEN' THEN 'T_SHIRTS' ELSE 'TOPS' END
        WHEN 'PANTS'     THEN 'BOTTOMWEAR'
        WHEN 'DRESS'     THEN CASE WHEN gender = 'MEN' THEN 'ETHNIC_WEAR' ELSE 'DRESSES' END
        WHEN 'SHOES'     THEN 'FOOTWEAR'
        WHEN 'BAG'       THEN 'BAGS'
        WHEN 'ACCESSORY' THEN 'ACCESSORIES'
    END
WHERE category IS NULL;

CREATE INDEX IF NOT EXISTS idx_products_category ON products (category, subcategory);

COMMIT;
