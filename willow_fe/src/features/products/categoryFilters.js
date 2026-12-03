import { iconFor } from '../../assets/icons/iconRegistry.js';

/**
 * Which products a collection page shows, and the filters on it. Both come from the page's row
 * in the database (storefront_collections, served by GET /api/catalog/config):
 *
 * - rule: ALL | GENDER (ruleValue WOMEN/MEN) | GROUP (ruleValue = group code) | NEW_IN (ruleValue = how many) | SALE
 * - filterBy: CATEGORIES (that gender's category tree) | GROUPS | GENDERS | NONE
 *
 * Product fields used: `category` / `subcategory`, `type` (group code), `gender`,
 * the compare-at price (sale) and the date it was added (new in).
 */

/** Unisex products belong on both the Men and Women pages. */
const forGender = (gender) => (p) => p.gender === gender || p.gender === 'UNISEX';
const newestFirst = (a, b) => new Date(b.createdAt) - new Date(a.createdAt);

const ALL = { id: 'all', label: 'All', icon: iconFor('all'), match: () => true };

/** The live products a collection page shows, newest first. */
export function itemsForCollection(collection, products) {
  const newest = [...products].sort(newestFirst);
  switch (collection?.rule) {
    case 'GENDER':
      return newest.filter(forGender(collection.ruleValue));
    case 'GROUP':
      return newest.filter((p) => p.type === collection.ruleValue);
    case 'NEW_IN':
      return newest.slice(0, Number(collection.ruleValue) || newest.length);
    case 'SALE':
      // On sale = the seller set a compare-at price above the selling price.
      return newest.filter((p) => p.discountPercent);
    default:
      return newest;
  }
}

/**
 * Filters for a collection page. Each has id, label, icon and match(product); category
 * filters also carry their `subcategories` for the second row of chips.
 */
export function filtersForCollection(collection, config) {
  switch (collection?.filterBy) {
    case 'CATEGORIES':
      return [
        ALL,
        ...config.categoriesFor(collection.ruleValue).map((c) => ({
          id: c.key,
          label: c.label,
          icon: iconFor(c.icon),
          match: (p) => p.category === c.key,
          subcategories: c.subcategories,
        })),
      ];
    case 'GROUPS':
      return [
        ALL,
        ...config.groups.map((g) => ({
          id: g.code.toLowerCase(),
          label: g.label,
          icon: iconFor(g.icon),
          match: (p) => p.type === g.code,
        })),
      ];
    case 'GENDERS':
      return [
        ALL,
        ...config.genders
          .filter((g) => g.value !== 'UNISEX') // unisex products already appear under both
          .map((g) => ({
            id: g.value.toLowerCase(),
            label: g.label,
            icon: iconFor(g.value.toLowerCase()),
            match: forGender(g.value),
          })),
      ];
    default:
      return [];
  }
}
