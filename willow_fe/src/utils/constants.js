/**
 * Base URL of the willow_be API, set with VITE_API_URL (baked in at build time).
 * Without it: local willow_be under `npm run dev`, the deployed Render backend in a build.
 */
const DEFAULT_API_URL = import.meta.env.DEV
  ? 'http://localhost:8080/api'
  : 'https://willow-backend-92ts.onrender.com/api';
export const API_BASE_URL = (import.meta.env.VITE_API_URL || DEFAULT_API_URL).replace(/\/+$/, '');

/** Where sellers sign up and manage their store (willow_dashboard). Override with VITE_SELLER_URL in .env. */
export const SELLER_PANEL_URL = import.meta.env.VITE_SELLER_URL || 'http://localhost:5174';

// Collection pages (/men, /sale, ...) and the main menu come from willow_be:
// GET /api/catalog/config -> collections (storefront_collections in the database).
