-- ============================================================================
-- Willow - catalogue configuration in the database
-- Database: willow_local (PostgreSQL)
--
-- New tables: product_groups, garment_lengths, catalog_categories,
--             catalog_subcategories, storefront_collections
-- Changed:    products.type and products.try_on_length now reference those tables
--             instead of fixed CHECK lists.
-- Run after 12_categories.sql.
--
-- Everything the apps used to hard-code about the catalogue lives here: groups (SKU
-- prefix, size presets, icon), garment lengths (try-on geometry and keywords), the
-- category tree per gender, and the storefront's collection pages and menu. The
-- backend serves it at GET /api/catalog/config and re-reads it every minute, so a
-- change here shows up in the seller panel, the storefront and try-on without a
-- deploy. Icons are names of drawings the frontends ship (top, dress, bottom, shoe,
-- bag, accessory, all, men, women).
--
-- The rows below are the starting configuration; edit them freely.
-- ============================================================================

BEGIN;

-- Coarse product groups: SKU prefix, stock, analytics, the seller panel's sidebar.
CREATE TABLE product_groups (
    code               VARCHAR(20)  PRIMARY KEY,
    label              VARCHAR(60)  NOT NULL,
    sku_prefix         VARCHAR(4)   NOT NULL UNIQUE,
    -- Comma separated sizes the product form offers, e.g. 'XS,S,M,L'.
    size_presets       VARCHAR(300),
    icon               VARCHAR(30)  NOT NULL,
    -- Try-on for products of this group that have no subcategory (older products).
    default_try_on     VARCHAR(5)   NOT NULL DEFAULT 'NONE' CHECK (default_try_on IN ('UPPER', 'LOWER', 'NONE')),
    sort_order         INT          NOT NULL DEFAULT 0,
    active             BOOLEAN      NOT NULL DEFAULT TRUE
);

-- Where an upper-body garment's hem falls, and how try-on draws it.
CREATE TABLE garment_lengths (
    code          VARCHAR(10)  PRIMARY KEY,
    label         VARCHAR(40)  NOT NULL,
    hint          VARCHAR(80),
    -- TRUE: the try-on model's own mask fits (it stops at the waistband).
    auto_mask     BOOLEAN      NOT NULL DEFAULT FALSE,
    -- Hem position: `fraction` of the way from body point `body_from` to `body_to`.
    body_from     VARCHAR(10)  CHECK (body_from IN ('hip', 'knee', 'ankle')),
    body_to       VARCHAR(10)  CHECK (body_to IN ('hip', 'knee', 'ankle')),
    fraction      NUMERIC(4, 3),
    -- How much wider than the hips the garment is at the hem (frocks flare).
    flare         NUMERIC(4, 2),
    -- A garment-only photo at least this tall/wide suggests this length (NULL = never).
    min_aspect    NUMERIC(4, 2),
    -- Words in a product's name/description meaning this length ('|' separated);
    -- lengths are checked in match_order, first hit wins.
    keywords      TEXT,
    match_order   INT          NOT NULL DEFAULT 0,
    sort_order    INT          NOT NULL DEFAULT 0,
    CHECK (auto_mask OR (body_from IS NOT NULL AND body_to IS NOT NULL AND fraction IS NOT NULL AND flare IS NOT NULL))
);

-- Main categories per gender. Unisex products use both lists merged.
CREATE TABLE catalog_categories (
    id          SERIAL       PRIMARY KEY,
    gender      VARCHAR(10)  NOT NULL CHECK (gender IN ('WOMEN', 'MEN')),
    key         VARCHAR(30)  NOT NULL,
    label       VARCHAR(60)  NOT NULL,
    group_code  VARCHAR(20)  NOT NULL REFERENCES product_groups (code),
    icon        VARCHAR(30)  NOT NULL,
    sort_order  INT          NOT NULL DEFAULT 0,
    active      BOOLEAN      NOT NULL DEFAULT TRUE,
    UNIQUE (gender, key)
);

CREATE TABLE catalog_subcategories (
    id           SERIAL       PRIMARY KEY,
    category_id  INT          NOT NULL REFERENCES catalog_categories (id) ON DELETE CASCADE,
    key          VARCHAR(40)  NOT NULL,
    label        VARCHAR(60)  NOT NULL,
    group_code   VARCHAR(20)  NOT NULL REFERENCES product_groups (code),
    -- UPPER = upper-body try-on (length below), LOWER = lower body, NONE = can't be tried on.
    try_on       VARCHAR(5)   NOT NULL DEFAULT 'NONE' CHECK (try_on IN ('UPPER', 'LOWER', 'NONE')),
    length_code  VARCHAR(10)  REFERENCES garment_lengths (code),
    sort_order   INT          NOT NULL DEFAULT 0,
    active       BOOLEAN      NOT NULL DEFAULT TRUE,
    UNIQUE (category_id, key),
    CHECK (try_on = 'UPPER' OR length_code IS NULL)
);

-- Storefront collection pages (/men, /bags, /sale, ...) and the main menu.
CREATE TABLE storefront_collections (
    slug        VARCHAR(40)  PRIMARY KEY CHECK (slug ~ '^[a-z0-9-]+$'),
    title       VARCHAR(60)  NOT NULL,
    -- Which products: ALL, GENDER (rule_value = WOMEN/MEN), GROUP (rule_value = group code),
    -- NEW_IN (rule_value = how many), SALE (compare-at price set).
    rule        VARCHAR(10)  NOT NULL CHECK (rule IN ('ALL', 'GENDER', 'GROUP', 'NEW_IN', 'SALE')),
    rule_value  VARCHAR(20),
    -- Filters on the page: the gender's CATEGORIES, product GROUPS, GENDERS, or NONE.
    filter_by   VARCHAR(12)  NOT NULL DEFAULT 'NONE' CHECK (filter_by IN ('CATEGORIES', 'GROUPS', 'GENDERS', 'NONE')),
    -- Position in the main menu; NULL = page exists but isn't in the menu.
    nav_order   INT,
    highlight   BOOLEAN      NOT NULL DEFAULT FALSE,
    sort_order  INT          NOT NULL DEFAULT 0,
    active      BOOLEAN      NOT NULL DEFAULT TRUE
);

INSERT INTO product_groups (code, label, sku_prefix, size_presets, icon, default_try_on, sort_order) VALUES
    ('TOP', 'Tops', 'TP', 'XS,S,M,L,XL,XXL', 'top', 'UPPER', 1),
    ('DRESS', 'Dresses & sets', 'DR', 'XS,S,M,L,XL,XXL', 'dress', 'UPPER', 2),
    ('PANTS', 'Bottoms', 'BT', '26,28,30,32,34,36', 'bottom', 'LOWER', 3),
    ('SHOES', 'Footwear', 'FW', 'UK4,UK5,UK6,UK7,UK8,UK9,UK10', 'shoe', 'NONE', 4),
    ('BAG', 'Bags', 'BG', 'One Size', 'bag', 'NONE', 5),
    ('ACCESSORY', 'Accessories', 'AC', 'One Size,S,M,L', 'accessory', 'NONE', 6);

INSERT INTO garment_lengths (code, label, hint, auto_mask, body_from, body_to, fraction, flare, min_aspect, match_order, keywords, sort_order) VALUES
    ('WAIST', 'Waist', 'regular or cropped top', TRUE, NULL, NULL, NULL, NULL, NULL, 1, 'crop|cropped|crop top|bralette|bustier', 1),
    ('HIP', 'Hip', NULL, FALSE, 'hip', 'knee', 0.18, 1.15, 1.45, 6, 'hip length|hip-length|peplum', 2),
    ('THIGH', 'Mid-thigh', 'tunic, mini dress', FALSE, 'hip', 'knee', 0.55, 1.3, 1.7, 4, 'mini dress|mini frock|short dress|short frock|short kurti|side cut|side slit|side-slit|tunic|longline|thigh length|thigh-length', 3),
    ('KNEE', 'Knee', 'kurti, frock', FALSE, 'knee', 'ankle', 0.08, 1.6, 2.1, 5, 'frock|dress|kurta|kurti|knee length|knee-length|shirt dress', 4),
    ('CALF', 'Mid-calf', 'midi', FALSE, 'knee', 'ankle', 0.55, 1.8, NULL, 3, 'midi|calf length|calf-length|tea length', 5),
    ('ANKLE', 'Ankle', 'maxi, gown, anarkali', FALSE, 'knee', 'ankle', 0.97, 2.0, 2.6, 2, 'maxi|floor length|floor-length|gown|anarkali|ankle length|ankle-length|long frock|long dress|long kurta|long kurti', 6);

-- Women
INSERT INTO catalog_categories (gender, key, label, group_code, icon, sort_order) VALUES
    ('WOMEN', 'DRESSES', 'Dresses', 'DRESS', 'dress', 1),
    ('WOMEN', 'TOPS', 'Tops', 'TOP', 'top', 2),
    ('WOMEN', 'SHIRTS', 'Shirts', 'TOP', 'top', 3),
    ('WOMEN', 'BOTTOMWEAR', 'Bottomwear', 'PANTS', 'bottom', 4),
    ('WOMEN', 'SKIRTS', 'Skirts', 'PANTS', 'bottom', 5),
    ('WOMEN', 'ETHNIC_WEAR', 'Ethnic Wear', 'DRESS', 'dress', 6),
    ('WOMEN', 'OUTERWEAR', 'Outerwear', 'TOP', 'top', 7),
    ('WOMEN', 'INNERWEAR', 'Innerwear', 'TOP', 'top', 8),
    ('WOMEN', 'SLEEPWEAR', 'Sleepwear', 'DRESS', 'dress', 9),
    ('WOMEN', 'ACTIVEWEAR', 'Activewear', 'TOP', 'top', 10),
    ('WOMEN', 'FOOTWEAR', 'Footwear', 'SHOES', 'shoe', 11),
    ('WOMEN', 'BAGS', 'Bags', 'BAG', 'bag', 12),
    ('WOMEN', 'ACCESSORIES', 'Accessories', 'ACCESSORY', 'accessory', 13);

INSERT INTO catalog_subcategories (category_id, key, label, group_code, try_on, length_code, sort_order)
SELECT c.id, v.key, v.label, v.group_code, v.try_on, v.length_code, v.sort_order
FROM (VALUES
    ('DRESSES', 'FROCKS', 'Frocks', 'DRESS', 'UPPER', 'KNEE', 1),
    ('DRESSES', 'MAXI_DRESSES', 'Maxi Dresses', 'DRESS', 'UPPER', 'ANKLE', 2),
    ('DRESSES', 'MIDI_DRESSES', 'Midi Dresses', 'DRESS', 'UPPER', 'CALF', 3),
    ('DRESSES', 'MINI_DRESSES', 'Mini Dresses', 'DRESS', 'UPPER', 'THIGH', 4),
    ('DRESSES', 'BODYCON_DRESSES', 'Bodycon Dresses', 'DRESS', 'UPPER', 'KNEE', 5),
    ('DRESSES', 'A_LINE_DRESSES', 'A-Line Dresses', 'DRESS', 'UPPER', 'KNEE', 6),
    ('DRESSES', 'GOWNS', 'Gowns', 'DRESS', 'UPPER', 'ANKLE', 7),
    ('DRESSES', 'JUMPSUITS', 'Jumpsuits', 'DRESS', 'UPPER', 'ANKLE', 8),
    ('DRESSES', 'ROMPERS', 'Rompers', 'DRESS', 'UPPER', 'THIGH', 9),
    ('TOPS', 'T_SHIRTS', 'T-shirts', 'TOP', 'UPPER', 'WAIST', 1),
    ('TOPS', 'CROP_TOPS', 'Crop Tops', 'TOP', 'UPPER', 'WAIST', 2),
    ('TOPS', 'BLOUSES', 'Blouses', 'TOP', 'UPPER', 'WAIST', 3),
    ('TOPS', 'SHIRTS', 'Shirts', 'TOP', 'UPPER', 'WAIST', 4),
    ('TOPS', 'TANK_TOPS', 'Tank Tops', 'TOP', 'UPPER', 'WAIST', 5),
    ('TOPS', 'OFF_SHOULDER_TOPS', 'Off-Shoulder Tops', 'TOP', 'UPPER', 'WAIST', 6),
    ('TOPS', 'PEPLUM_TOPS', 'Peplum Tops', 'TOP', 'UPPER', 'HIP', 7),
    ('TOPS', 'TUNICS', 'Tunics', 'TOP', 'UPPER', 'THIGH', 8),
    ('SHIRTS', 'CASUAL_SHIRTS', 'Casual Shirts', 'TOP', 'UPPER', 'WAIST', 1),
    ('SHIRTS', 'FORMAL_SHIRTS', 'Formal Shirts', 'TOP', 'UPPER', 'WAIST', 2),
    ('SHIRTS', 'OVERSIZED_SHIRTS', 'Oversized Shirts', 'TOP', 'UPPER', 'HIP', 3),
    ('SHIRTS', 'DENIM_SHIRTS', 'Denim Shirts', 'TOP', 'UPPER', 'WAIST', 4),
    ('BOTTOMWEAR', 'JEANS', 'Jeans', 'PANTS', 'LOWER', NULL, 1),
    ('BOTTOMWEAR', 'TROUSERS', 'Trousers', 'PANTS', 'LOWER', NULL, 2),
    ('BOTTOMWEAR', 'LEGGINGS', 'Leggings', 'PANTS', 'LOWER', NULL, 3),
    ('BOTTOMWEAR', 'JEGGINGS', 'Jeggings', 'PANTS', 'LOWER', NULL, 4),
    ('BOTTOMWEAR', 'PALAZZOS', 'Palazzos', 'PANTS', 'LOWER', NULL, 5),
    ('BOTTOMWEAR', 'SHORTS', 'Shorts', 'PANTS', 'LOWER', NULL, 6),
    ('BOTTOMWEAR', 'CULOTTES', 'Culottes', 'PANTS', 'LOWER', NULL, 7),
    ('SKIRTS', 'MINI_SKIRTS', 'Mini Skirts', 'PANTS', 'LOWER', NULL, 1),
    ('SKIRTS', 'MIDI_SKIRTS', 'Midi Skirts', 'PANTS', 'LOWER', NULL, 2),
    ('SKIRTS', 'MAXI_SKIRTS', 'Maxi Skirts', 'PANTS', 'LOWER', NULL, 3),
    ('SKIRTS', 'PLEATED_SKIRTS', 'Pleated Skirts', 'PANTS', 'LOWER', NULL, 4),
    ('SKIRTS', 'DENIM_SKIRTS', 'Denim Skirts', 'PANTS', 'LOWER', NULL, 5),
    ('ETHNIC_WEAR', 'SAREES', 'Sarees', 'DRESS', 'NONE', NULL, 1),
    ('ETHNIC_WEAR', 'KURTIS', 'Kurtis', 'TOP', 'UPPER', 'KNEE', 2),
    ('ETHNIC_WEAR', 'KURTAS', 'Kurtas', 'TOP', 'UPPER', 'KNEE', 3),
    ('ETHNIC_WEAR', 'SALWAR_SUITS', 'Salwar Suits', 'DRESS', 'UPPER', 'KNEE', 4),
    ('ETHNIC_WEAR', 'ANARKALIS', 'Anarkalis', 'DRESS', 'UPPER', 'ANKLE', 5),
    ('ETHNIC_WEAR', 'LEHENGAS', 'Lehengas', 'DRESS', 'UPPER', 'ANKLE', 6),
    ('ETHNIC_WEAR', 'CHURIDARS', 'Churidars', 'PANTS', 'LOWER', NULL, 7),
    ('OUTERWEAR', 'JACKETS', 'Jackets', 'TOP', 'UPPER', 'WAIST', 1),
    ('OUTERWEAR', 'BLAZERS', 'Blazers', 'TOP', 'UPPER', 'HIP', 2),
    ('OUTERWEAR', 'COATS', 'Coats', 'TOP', 'UPPER', 'KNEE', 3),
    ('OUTERWEAR', 'SHRUGS', 'Shrugs', 'TOP', 'UPPER', 'WAIST', 4),
    ('OUTERWEAR', 'CARDIGANS', 'Cardigans', 'TOP', 'UPPER', 'HIP', 5),
    ('INNERWEAR', 'BRAS', 'Bras', 'TOP', 'NONE', NULL, 1),
    ('INNERWEAR', 'PANTIES', 'Panties', 'PANTS', 'NONE', NULL, 2),
    ('INNERWEAR', 'CAMISOLES', 'Camisoles', 'TOP', 'NONE', NULL, 3),
    ('INNERWEAR', 'SHAPEWEAR', 'Shapewear', 'DRESS', 'NONE', NULL, 4),
    ('SLEEPWEAR', 'NIGHTWEAR', 'Nightwear', 'DRESS', 'NONE', NULL, 1),
    ('SLEEPWEAR', 'NIGHT_DRESSES', 'Night Dresses', 'DRESS', 'UPPER', 'KNEE', 2),
    ('SLEEPWEAR', 'PAJAMAS', 'Pajamas', 'PANTS', 'LOWER', NULL, 3),
    ('SLEEPWEAR', 'ROBES', 'Robes', 'TOP', 'UPPER', 'KNEE', 4),
    ('ACTIVEWEAR', 'SPORTS_BRAS', 'Sports Bras', 'TOP', 'NONE', NULL, 1),
    ('ACTIVEWEAR', 'YOGA_PANTS', 'Yoga Pants', 'PANTS', 'LOWER', NULL, 2),
    ('ACTIVEWEAR', 'GYM_LEGGINGS', 'Gym Leggings', 'PANTS', 'LOWER', NULL, 3),
    ('ACTIVEWEAR', 'SPORTS_TOPS', 'Sports Tops', 'TOP', 'UPPER', 'WAIST', 4)
) AS v (category_key, key, label, group_code, try_on, length_code, sort_order)
JOIN catalog_categories c ON c.gender = 'WOMEN' AND c.key = v.category_key;

-- Men
INSERT INTO catalog_categories (gender, key, label, group_code, icon, sort_order) VALUES
    ('MEN', 'T_SHIRTS', 'T-shirts', 'TOP', 'top', 1),
    ('MEN', 'SHIRTS', 'Shirts', 'TOP', 'top', 2),
    ('MEN', 'BOTTOMWEAR', 'Bottomwear', 'PANTS', 'bottom', 3),
    ('MEN', 'SHORTS', 'Shorts', 'PANTS', 'bottom', 4),
    ('MEN', 'ETHNIC_WEAR', 'Ethnic Wear', 'TOP', 'dress', 5),
    ('MEN', 'OUTERWEAR', 'Outerwear', 'TOP', 'top', 6),
    ('MEN', 'ACTIVEWEAR', 'Activewear', 'TOP', 'top', 7),
    ('MEN', 'INNERWEAR', 'Innerwear', 'PANTS', 'bottom', 8),
    ('MEN', 'SLEEPWEAR', 'Sleepwear', 'DRESS', 'dress', 9),
    ('MEN', 'FOOTWEAR', 'Footwear', 'SHOES', 'shoe', 10),
    ('MEN', 'BAGS', 'Bags', 'BAG', 'bag', 11),
    ('MEN', 'ACCESSORIES', 'Accessories', 'ACCESSORY', 'accessory', 12);

INSERT INTO catalog_subcategories (category_id, key, label, group_code, try_on, length_code, sort_order)
SELECT c.id, v.key, v.label, v.group_code, v.try_on, v.length_code, v.sort_order
FROM (VALUES
    ('T_SHIRTS', 'ROUND_NECK', 'Round Neck', 'TOP', 'UPPER', 'WAIST', 1),
    ('T_SHIRTS', 'V_NECK', 'V-Neck', 'TOP', 'UPPER', 'WAIST', 2),
    ('T_SHIRTS', 'POLO', 'Polo', 'TOP', 'UPPER', 'WAIST', 3),
    ('T_SHIRTS', 'OVERSIZED', 'Oversized', 'TOP', 'UPPER', 'HIP', 4),
    ('T_SHIRTS', 'GRAPHIC', 'Graphic', 'TOP', 'UPPER', 'WAIST', 5),
    ('SHIRTS', 'CASUAL_SHIRTS', 'Casual', 'TOP', 'UPPER', 'WAIST', 1),
    ('SHIRTS', 'FORMAL_SHIRTS', 'Formal', 'TOP', 'UPPER', 'WAIST', 2),
    ('SHIRTS', 'DENIM_SHIRTS', 'Denim', 'TOP', 'UPPER', 'WAIST', 3),
    ('SHIRTS', 'LINEN_SHIRTS', 'Linen', 'TOP', 'UPPER', 'WAIST', 4),
    ('SHIRTS', 'PRINTED_SHIRTS', 'Printed', 'TOP', 'UPPER', 'WAIST', 5),
    ('BOTTOMWEAR', 'JEANS', 'Jeans', 'PANTS', 'LOWER', NULL, 1),
    ('BOTTOMWEAR', 'CHINOS', 'Chinos', 'PANTS', 'LOWER', NULL, 2),
    ('BOTTOMWEAR', 'FORMAL_TROUSERS', 'Formal Trousers', 'PANTS', 'LOWER', NULL, 3),
    ('BOTTOMWEAR', 'CARGO_PANTS', 'Cargo Pants', 'PANTS', 'LOWER', NULL, 4),
    ('SHORTS', 'CASUAL_SHORTS', 'Casual Shorts', 'PANTS', 'LOWER', NULL, 1),
    ('SHORTS', 'DENIM_SHORTS', 'Denim Shorts', 'PANTS', 'LOWER', NULL, 2),
    ('SHORTS', 'SPORTS_SHORTS', 'Sports Shorts', 'PANTS', 'LOWER', NULL, 3),
    ('ETHNIC_WEAR', 'KURTAS', 'Kurtas', 'TOP', 'UPPER', 'KNEE', 1),
    ('ETHNIC_WEAR', 'SHERWANIS', 'Sherwanis', 'TOP', 'UPPER', 'KNEE', 2),
    ('ETHNIC_WEAR', 'DHOTI_SETS', 'Dhoti Sets', 'DRESS', 'NONE', NULL, 3),
    ('ETHNIC_WEAR', 'ETHNIC_JACKETS', 'Ethnic Jackets', 'TOP', 'UPPER', 'WAIST', 4),
    ('OUTERWEAR', 'JACKETS', 'Jackets', 'TOP', 'UPPER', 'WAIST', 1),
    ('OUTERWEAR', 'BLAZERS', 'Blazers', 'TOP', 'UPPER', 'HIP', 2),
    ('OUTERWEAR', 'COATS', 'Coats', 'TOP', 'UPPER', 'KNEE', 3),
    ('OUTERWEAR', 'HOODIES', 'Hoodies', 'TOP', 'UPPER', 'WAIST', 4),
    ('OUTERWEAR', 'SWEATSHIRTS', 'Sweatshirts', 'TOP', 'UPPER', 'WAIST', 5),
    ('ACTIVEWEAR', 'TRACK_PANTS', 'Track Pants', 'PANTS', 'LOWER', NULL, 1),
    ('ACTIVEWEAR', 'GYM_T_SHIRTS', 'Gym T-shirts', 'TOP', 'UPPER', 'WAIST', 2),
    ('ACTIVEWEAR', 'JOGGERS', 'Joggers', 'PANTS', 'LOWER', NULL, 3),
    ('INNERWEAR', 'BOXERS', 'Boxers', 'PANTS', 'NONE', NULL, 1),
    ('INNERWEAR', 'BRIEFS', 'Briefs', 'PANTS', 'NONE', NULL, 2),
    ('INNERWEAR', 'VESTS', 'Vests', 'TOP', 'NONE', NULL, 3),
    ('SLEEPWEAR', 'NIGHT_SUITS', 'Night Suits', 'DRESS', 'NONE', NULL, 1),
    ('SLEEPWEAR', 'PAJAMAS', 'Pajamas', 'PANTS', 'LOWER', NULL, 2)
) AS v (category_key, key, label, group_code, try_on, length_code, sort_order)
JOIN catalog_categories c ON c.gender = 'MEN' AND c.key = v.category_key;

INSERT INTO storefront_collections (slug, title, rule, rule_value, filter_by, nav_order, highlight, sort_order) VALUES
    ('new-in', 'New In', 'NEW_IN', '12', 'GROUPS', NULL, FALSE, 1),
    ('men', 'Men', 'GENDER', 'MEN', 'CATEGORIES', 1, FALSE, 2),
    ('all', 'All Products', 'ALL', NULL, 'GROUPS', 2, FALSE, 3),
    ('women', 'Women', 'GENDER', 'WOMEN', 'CATEGORIES', 3, FALSE, 4),
    ('bags', 'Bags', 'GROUP', 'BAG', 'GENDERS', 4, FALSE, 5),
    ('shoes', 'Shoes', 'GROUP', 'SHOES', 'GENDERS', 5, FALSE, 6),
    ('accessories', 'Accessories', 'GROUP', 'ACCESSORY', 'GENDERS', 6, FALSE, 7),
    ('sale', 'Sale', 'SALE', NULL, 'GROUPS', 7, TRUE, 8);

-- products.type / try_on_length: reference the tables instead of fixed lists.
ALTER TABLE products DROP CONSTRAINT IF EXISTS ck_products_type;
ALTER TABLE products ADD CONSTRAINT fk_products_group
    FOREIGN KEY (type) REFERENCES product_groups (code);

ALTER TABLE products DROP CONSTRAINT IF EXISTS products_try_on_length_check;
ALTER TABLE products ADD CONSTRAINT fk_products_try_on_length
    FOREIGN KEY (try_on_length) REFERENCES garment_lengths (code);

COMMIT;
