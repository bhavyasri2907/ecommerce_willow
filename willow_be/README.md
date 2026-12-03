# Willow Backend

Spring Boot 3 REST API for the Willow storefront (`willow_fe`) and seller panel (`willow_dashboard`).

## Run

First give the app your database password. Copy `.env.example` to `.env` (git ignores `.env`) and set
`DB_PASSWORD`. On a server, set `DB_PASSWORD` (and `DB_URL`, `DB_USERNAME` if needed) as environment
variables instead. Passwords are never kept in `application.properties`.

```bash
mvn spring-boot:run
```

Or run `com.willow.WillowApplication` from your IDE. The API starts on http://localhost:8080.

Data lives in the PostgreSQL database set by `DB_URL` (`willow_local` locally by default; Neon in the cloud).

### Database schema (Flyway)

You never run SQL by hand. On startup **Flyway** applies the migrations in
`src/main/resources/db/migration` (`V1__storefront.sql` ... `V16__fit_reviews.sql`) that the database
hasn't had yet, and records them in `flyway_schema_history`. A new, empty database (e.g. a fresh Neon
project) gets every table, sequence, constraint and the starting catalogue configuration on first start.
Hibernate runs with `ddl-auto=validate`: it only checks the tables match the entities and never changes them.

- **Change the schema:** add the next file, e.g. `V17__wishlist_notes.sql`. Never edit a migration that has
  already run anywhere (Flyway refuses to start if one changes).
- **An older database built by hand** from the previous `db/*.sql` scripts (all 16 applied) has no
  `flyway_schema_history`: start the backend once with `FLYWAY_BASELINE_ON_MIGRATE=true` so Flyway marks it
  as version 16, then remove the setting.
- **Neon:** keep `?sslmode=require` on `DB_URL`. Startup can take a while when Neon wakes from idle.

## Deploying to Render (Docker)

`willow_be/Dockerfile` builds the app with Maven and Java 21 and runs it on a Java 21 runtime. On Render:
**New > Web Service** from the GitHub repo, **Language: Docker**, **Root Directory: `willow_be`**,
**Health Check Path: `/api/catalog/config`**. Then set these environment variables (never commit them):

| Variable | Value |
|---|---|
| `DB_URL` | `jdbc:postgresql://<neon-host>/<database>?sslmode=require` |
| `DB_USERNAME`, `DB_PASSWORD` | Neon user and password |
| `CLOUDINARY_CLOUD_NAME`, `CLOUDINARY_API_KEY`, `CLOUDINARY_API_SECRET` | from the Cloudinary console |
| `CORS_ALLOWED_ORIGINS` | the Vercel storefront and seller dashboard, comma separated, e.g. `https://willow.vercel.app,https://willow-seller.vercel.app` (patterns like `https://*.vercel.app` work too) |
| `STOREFRONT_URLS` | the Vercel storefront address (for Curated Fit product links) |
| `WILLOW_AI_URL` | the willow_ai address, once it is deployed (try-on stays hidden until then) |

Render sets `PORT` itself; the app listens on it. Optional: `DB_POOL_SIZE` (default 5), `SHOW_SQL=true`,
`JAVA_OPTS` (memory flags). Flyway brings the Neon schema up to date on every start.

## Marketplace model

Willow is a marketplace. A seller signs up and gets their own **store**; products, stock, orders,
settings and analytics all belong to a store, and a seller can only reach their own. The storefront
lists live products from every store, each labelled with the store that sells it. A shopper's bag
with items from several stores becomes one order per store, each priced with that store's shipping rules.

**Curated Fit**: for any of their products a seller can pick other Willow products to suggest with it,
from their own store or anyone else's, usually by pasting the product's link from the website.
Shoppers see the fit on the product page.

**Virtual try-on**: a signed-in shopper uploads a photo of themselves and picks a product; the separate
`willow_ai` service (Python, IDM-VTON) generates an image of them wearing it. This backend checks the
request, records it in `virtual_tryons`, polls the AI job and copies the finished image into
`uploads/tryon/` so it stays in the shopper's history until they delete it. The uploaded photo itself is
never stored. If `willow_ai` is not running, `/api/tryon/capabilities` reports `available: false` and the
rest of the API is unaffected. See `../willow_ai/README.md` to run it.

## Catalogue configuration (database-driven)

Nothing about the catalogue is hard-coded in the apps. These tables hold it (created and seeded by
`db/migration/V13__catalog_config.sql` and `V14__product_styles.sql`) and `GET /api/catalog/config` serves them:

| Table | What it controls |
|---|---|
| `product_groups` | Coarse groups (Tops, Dresses & sets, Bottoms, ...): SKU prefix, size presets on the product form, icon, default try-on region |
| `catalog_categories` / `catalog_subcategories` | The category tree per gender (Women, Men; Unisex = both merged). Each subcategory sets its group and try-on: `UPPER` with a default hem length, `LOWER`, or `NONE` |
| `garment_lengths` | Hem lengths for try-on: label, where the hem sits on the body, flare, name keywords, garment-photo shape |
| `storefront_collections` | The storefront's collection pages (`/men`, `/sale`, ...): which products, which filters, position in the main menu |
| `product_styles` | The "Style" choices on the product form |

The backend re-reads them every minute (`willow.catalog.refresh-seconds`), so a change shows up in the
seller panel, the storefront and try-on without a restart or deploy. Icons are names (`top`, `dress`,
`bottom`, `shoe`, `bag`, `accessory`, `all`, `men`, `women`) of drawings the frontends ship.

## Structure

```
src/main/java/com/willow/
  WillowApplication.java
  controller/    REST endpoints (storefront: Product, StorefrontStore, Order, Auth;
                 seller panel: SellerProduct, SellerOrder, Inventory, Analytics, Curation, Store, LiveEvents)
  service/       Business logic and transactions
  repository/    Spring Data JPA repositories
  entity/        JPA entities and their enums
  dto/
    request/     Request bodies (validated)
    response/    Response bodies
  mapper/        Entity -> DTO mapping
  config/        CORS
  exception/     NotFoundException, GlobalExceptionHandler
  event/         Live events pushed to the seller panel over Server-Sent Events
  security/      Password hashing, session tokens, and the guard on /api/seller endpoints
  util/          Helpers
src/main/resources/
  application.properties
```

## API

| Area | Endpoints |
|------|-----------|
| Storefront | `GET /api/products?type=&storeId=`, `GET /api/products/{id}` (live products only), `GET /api/stores/{id}` (name, tagline, description, logo), `GET /api/stores/policies?ids=` (shipping and returns per store), `GET /api/products/{id}/curated-fit` (the seller's suggested pieces), `GET /api/products/{id}/reviews?sort=NEWEST|HIGHEST|LOWEST&page=&size=` (rating summary, star breakdown and a page of reviews). Product responses carry `rating` and `reviewCount` |
| Shopper: orders | `POST /api/orders` (checkout, Cash on Delivery only; body `{ checkoutRef, addressId, items }`; returns one order per store; resending the same `checkoutRef` returns the same orders), `GET /api/orders?page=&size=`, `GET /api/orders/{orderNumber}`, `POST /api/orders/{orderNumber}/cancel` (`{ reason }`, until the order is packed) |
| Shopper: reviews | `GET /api/account/reviews` (mine), `GET .../pending` (delivered, not yet reviewed), `GET .../product/{productId}` (`{ canReview, review }`), `PUT .../product/{productId}` (`{ rating, title, comment }`; needs a delivered order for the product; replaces an earlier review), `DELETE .../product/{productId}` |
| Shopper: profile | `PUT /api/account/profile` (`{ fullName, email, phone, currentPassword }`; the password is needed only to change the email), `PUT /api/account/password` (`{ currentPassword, newPassword }`; signs out other devices) |
| Shopper: try-on | `GET /api/tryon/capabilities` (public; `{ available, productTypes }`, currently `["TOP"]`), `POST /api/account/tryon` (multipart `photo` + `productId`; answers 202), `GET /api/account/tryon/{id}` (poll every few seconds until `finished`; then `resultUrl` or `error`), `GET /api/account/tryon` (mine, newest first), `DELETE /api/account/tryon/{id}`. One try-on in progress per shopper; 503 when the AI service is down |
| Shopper: addresses | `GET/POST /api/account/addresses`, `PUT/DELETE /api/account/addresses/{id}`, `PATCH .../{id}/default` |
| Accounts | `POST /api/auth/register`, `POST /api/auth/login`, `GET /api/auth/me`, `POST /api/auth/logout` (send `Authorization: Bearer <token>`) |
| Seller: sign-in | `POST /api/seller/auth/register` (opens a new store), `POST /api/seller/auth/login`, `GET /api/seller/auth/me`, `POST /api/seller/auth/logout` |
| Seller: curated fit | `GET /api/seller/curations`, `GET .../resolve?link=`, `GET/POST .../{productId}/picks` (by `link` or `pickId`), `DELETE .../{productId}/picks/{pickId}` |
| Seller: products | `GET/POST /api/seller/products`, `GET/PUT/DELETE /api/seller/products/{id}`, `PATCH .../{id}/status`, `POST .../bulk`, `GET .../summary` |
| Seller: photos | `POST /api/seller/uploads` (multipart `file`; JPG, PNG or WebP up to 5 MB) returns `{ url }`; files are served at `/uploads/<file>` |
| Seller: orders | `GET /api/seller/orders`, `GET .../counts`, `GET .../{id}`, `PATCH .../{id}/status` (`{ status, note }`; delivering a COD order marks it paid) |
| Seller: inventory | `GET /api/seller/inventory`, `GET .../summary`, `POST .../{productId}/adjust`, `GET .../movements` |
| Seller: other | `GET /api/seller/analytics?range=`, `GET/PUT /api/seller/store`, `GET/PUT /api/seller/settings`, `GET /api/seller/events` (SSE) |

Every other `/api/seller/...` endpoint needs a signed-in seller: send `Authorization: Bearer <token>`
(the events stream also accepts `?token=`). Without one the API answers 401. The store a request works
on always comes from that seller's session, never from the request, so another store's product or
order simply answers 404.

Errors are returned as `{ "error": "...", "fields": { "name": "message" } }`.

## Configuration

| Property | Purpose |
|----------|---------|
| `willow.cors.allowed-origins` | Origins allowed to call the API (storefront 5173, seller panel 5174) |
| `willow.storefront.urls` | Addresses of the Willow website; Curated Fit only accepts product links from these |
| `willow.uploads.dir` | Folder where uploaded product photos are stored (default `uploads/`, not committed) |
| `willow.timezone` | Time zone used to group analytics by day |
| `willow.ai.base-url` | Where the `willow_ai` try-on service runs (env `WILLOW_AI_URL`, default `http://localhost:8000`) |
| `willow.ai.connect-timeout`, `willow.ai.read-timeout` | Timeouts for calls to `willow_ai` |
| `willow.ai.max-in-progress-per-customer` | Unfinished try-ons one shopper may have at once (default 1) |
