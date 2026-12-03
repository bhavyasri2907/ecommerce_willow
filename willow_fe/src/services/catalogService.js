import { request } from './api.js';

/**
 * The catalogue configuration (willow_be: GET /api/catalog/config), shared with the seller panel:
 * collections (pages + menu), product groups, genders and the category tree.
 */
export const catalogService = {
  getConfig: () => request('/catalog/config'),
};
