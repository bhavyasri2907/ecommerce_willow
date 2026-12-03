import { request } from './api.js';

/**
 * The catalogue configuration (willow_be: GET /api/catalog/config), shared with the storefront:
 * product groups, garment lengths, genders, styles, the category tree and collections.
 */
export const catalogService = {
  getConfig: (signal) => request('/catalog/config', { signal }),
};
