-- ============================================================================
-- Willow - virtual try-on for bottoms (pants, shorts, skirts)
-- Database: willow_local (PostgreSQL)
--
-- Changed: catalog_subcategories (new column lower_shape; LOWER subcategories may
--          have a hem length), product_groups (default length and shape).
-- Run after 14_product_styles.sql.
--
-- Bottoms are tried on with a mask drawn from body keypoints, from the waistband
-- down to the hem. A subcategory says where the hem falls (length_code, from
-- garment_lengths) and its shape: LEGS (jeans, trousers, shorts: each leg) or
-- SKIRT (one panel that flares). Products without a subcategory use their group's
-- defaults.
-- ============================================================================

BEGIN;

-- LOWER subcategories may now carry a hem length too.
ALTER TABLE catalog_subcategories DROP CONSTRAINT IF EXISTS catalog_subcategories_check;
ALTER TABLE catalog_subcategories ADD CONSTRAINT ck_subcategories_length
    CHECK (try_on <> 'NONE' OR length_code IS NULL);

ALTER TABLE catalog_subcategories ADD COLUMN lower_shape VARCHAR(5)
    CHECK (lower_shape IN ('LEGS', 'SKIRT'));
ALTER TABLE catalog_subcategories ADD CONSTRAINT ck_subcategories_lower_shape
    CHECK (try_on = 'LOWER' OR lower_shape IS NULL);

ALTER TABLE product_groups ADD COLUMN default_length VARCHAR(10) REFERENCES garment_lengths (code);
ALTER TABLE product_groups ADD COLUMN default_lower_shape VARCHAR(5)
    CHECK (default_lower_shape IN ('LEGS', 'SKIRT'));

-- Starting values: full-length legs for every bottom, then the exceptions.
UPDATE catalog_subcategories SET length_code = 'ANKLE', lower_shape = 'LEGS' WHERE try_on = 'LOWER';
UPDATE catalog_subcategories SET length_code = 'THIGH'
    WHERE try_on = 'LOWER' AND key IN ('SHORTS', 'CASUAL_SHORTS', 'DENIM_SHORTS', 'SPORTS_SHORTS');
UPDATE catalog_subcategories SET length_code = 'CALF' WHERE try_on = 'LOWER' AND key = 'CULOTTES';
UPDATE catalog_subcategories s SET lower_shape = 'SKIRT',
       length_code = CASE s.key WHEN 'MINI_SKIRTS' THEN 'THIGH'
                                WHEN 'MIDI_SKIRTS' THEN 'CALF'
                                WHEN 'MAXI_SKIRTS' THEN 'ANKLE'
                                ELSE 'KNEE' END
    FROM catalog_categories c
    WHERE s.category_id = c.id AND c.key = 'SKIRTS';

UPDATE product_groups SET default_length = 'ANKLE', default_lower_shape = 'LEGS' WHERE code = 'PANTS';

COMMIT;
