/*
 * Form limits and UI palette for the product form. Catalogue data (groups and their size
 * presets, genders, styles, categories, lengths) comes from willow_be: GET /api/catalog/config.
 */

/** Photo upload limits; the API enforces the same ones. */
export const MAX_PHOTOS = 8;
export const MAX_PHOTO_BYTES = 5 * 1024 * 1024;
export const PHOTO_TYPES = ['image/jpeg', 'image/png', 'image/webp'];

/** Limits on a product's sizes; the API enforces the same ones. */
export const MAX_SIZES = 12;
export const MAX_SIZE_LENGTH = 10;

export const SWATCHES = ['#2B2730', '#EDEAE3', '#C9BBA0', '#5C7AA6', '#9DB3C8', '#7C8B6F', '#B4636F', '#8C2D42', '#C9A24B', '#4A2E1B'];
