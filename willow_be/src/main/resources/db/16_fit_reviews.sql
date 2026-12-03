-- ============================================================================
-- Willow - reviews of a seller's Curated Fit
-- Database: willow_local (PostgreSQL)
--
-- New table: fit_reviews
-- Run after 15_bottoms_tryon.sql.
--
-- A Curated Fit is a product plus the pieces its seller suggests wearing with it.
-- Shoppers who have received every piece of a fit can review the whole look
-- (stars, headline, text and an optional photo of how they styled it). These are
-- separate from product reviews and are shown only in the Curated Fit section.
-- One review per shopper per fit; they can edit or delete it.
-- ============================================================================

BEGIN;

CREATE TABLE fit_reviews (
    id           BIGSERIAL     PRIMARY KEY,
    -- The product whose Curated Fit is reviewed.
    product_id   BIGINT        NOT NULL REFERENCES products (id) ON DELETE CASCADE,
    customer_id  BIGINT        NOT NULL REFERENCES customers (id) ON DELETE CASCADE,
    rating       SMALLINT      NOT NULL CHECK (rating BETWEEN 1 AND 5),
    title        VARCHAR(120),
    comment      VARCHAR(1000),
    -- Optional photo of the shopper wearing the fit (served from /uploads).
    photo_url    VARCHAR(500),
    created_at   TIMESTAMPTZ   NOT NULL DEFAULT now(),
    updated_at   TIMESTAMPTZ   NOT NULL DEFAULT now(),
    UNIQUE (product_id, customer_id)
);

CREATE INDEX idx_fit_reviews_product ON fit_reviews (product_id, created_at DESC);

COMMIT;
