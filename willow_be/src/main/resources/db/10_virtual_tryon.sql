-- ============================================================================
-- Willow - virtual try-on
-- Database: willow_local (PostgreSQL)
--
-- New table: virtual_tryons
-- Run after 09_reviews.sql.
--
-- A shopper uploads a photo of themselves and picks a product; the willow_ai
-- service (IDM-VTON) generates an image of them wearing it. Each row tracks one
-- request from queued to finished. The uploaded photo is never stored; only the
-- generated image is kept (in the uploads folder) so it stays in the shopper's
-- history until they delete it.
-- ============================================================================

BEGIN;

CREATE TABLE virtual_tryons (
    id            BIGSERIAL    PRIMARY KEY,
    customer_id   BIGINT       NOT NULL REFERENCES customers (id) ON DELETE CASCADE,
    product_id    BIGINT       NOT NULL REFERENCES products (id) ON DELETE CASCADE,
    -- Job id in the willow_ai service, used to poll for the result.
    ai_job_id     VARCHAR(64)  NOT NULL UNIQUE,
    status        VARCHAR(20)  NOT NULL DEFAULT 'QUEUED'
                  CHECK (status IN ('QUEUED', 'RUNNING', 'SUCCEEDED', 'FAILED')),
    -- File name of the generated image inside the uploads folder (served at /uploads/<file>).
    result_file   VARCHAR(255),
    error_message VARCHAR(500),
    created_at    TIMESTAMPTZ  NOT NULL DEFAULT now(),
    completed_at  TIMESTAMPTZ
);

-- My try-ons, newest first.
CREATE INDEX idx_virtual_tryons_customer ON virtual_tryons (customer_id, created_at DESC);

COMMIT;
