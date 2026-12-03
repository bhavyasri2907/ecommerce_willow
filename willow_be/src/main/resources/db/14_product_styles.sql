-- ============================================================================
-- Willow - product styles in the database
-- Database: willow_local (PostgreSQL)
--
-- New table: product_styles
-- Run after 13_catalog_config.sql.
--
-- The "Style" choices on the seller panel's product form (served with the rest of
-- the catalogue configuration at GET /api/catalog/config). Products keep the style
-- as text, so renaming or retiring a style never breaks existing products.
-- ============================================================================

BEGIN;

CREATE TABLE product_styles (
    name        VARCHAR(40)  PRIMARY KEY,
    sort_order  INT          NOT NULL DEFAULT 0,
    active      BOOLEAN      NOT NULL DEFAULT TRUE
);

INSERT INTO product_styles (name, sort_order) VALUES
    ('Casual', 1),
    ('Smart Casual', 2),
    ('Smart', 3),
    ('Formal', 4),
    ('Athleisure', 5),
    ('Evening', 6);

COMMIT;
