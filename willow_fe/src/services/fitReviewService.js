import { request } from './api.js';

/** Reviews of a seller's Curated Fit (separate from product reviews). */
export const fitReviewService = {
  /** { average, count, reviews: { content, page, totalPages, ... } } - public. */
  forProduct: (productId, { page = 0, size = 4 } = {}) =>
    request(`/products/${productId}/fit-reviews?page=${page}&size=${size}`),
  /** { canReview, missing: [piece names not received yet], review } for the signed-in shopper. */
  status: (productId) => request(`/account/fit-reviews/product/${productId}`),
  /** Writes or replaces the shopper's fit review: { rating, title, comment, photoUrl }. */
  save: (productId, review) =>
    request(`/account/fit-reviews/product/${productId}`, { method: 'PUT', body: JSON.stringify(review) }),
  remove: (productId) => request(`/account/fit-reviews/product/${productId}`, { method: 'DELETE' }),
  /** Uploads a photo of the styled fit; resolves to { url }. */
  uploadPhoto: (file) => {
    const body = new FormData();
    body.append('file', file);
    return request('/account/uploads', { method: 'POST', body });
  },
};
