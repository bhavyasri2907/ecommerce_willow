import { request } from './api.js';

/**
 * Virtual try-on (willow_be, which runs the willow_ai / IDM-VTON service behind it).
 * `capabilities` is public; everything else needs a signed-in shopper.
 *
 * A try-on is { id, status: QUEUED|RUNNING|SUCCEEDED|FAILED, finished, product: { id, name, type, imageUrl },
 *               resultUrl, error, createdAt, completedAt }.
 */
export const tryOnService = {
  /** { available, regions: ['UPPER', ...] }: whether to offer "See it on me", and for which body regions. */
  capabilities: () => request('/tryon/capabilities'),

  /** Starts a try-on of a product with the shopper's photo (a File or Blob). Answers right away; then poll `get`. */
  start: (productId, photo) => {
    const form = new FormData();
    form.append('productId', String(productId));
    form.append('photo', photo, photo.name || 'photo.jpg');
    return request('/account/tryon', { method: 'POST', body: form });
  },

  /** The try-on, refreshed from the AI service while it is still running. */
  get: (id) => request(`/account/tryon/${id}`),
  /** The shopper's try-ons, newest first. */
  mine: () => request('/account/tryon'),
  remove: (id) => request(`/account/tryon/${id}`, { method: 'DELETE' }),
};
