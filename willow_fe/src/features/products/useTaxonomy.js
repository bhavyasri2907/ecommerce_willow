import { useEffect, useState } from 'react';
import { catalogService } from '../../services/catalogService.js';

// Loaded once per visit and shared by the router, navbar, collection pages and product drawings.
let cached = null;
let value = null;

function load() {
  if (!cached) {
    cached = catalogService
      .getConfig()
      .then((d) => (value = d))
      .catch(() => {
        cached = null; // try again on the next page
        return null;
      });
  }
  return cached;
}

/**
 * The storefront's catalogue configuration, all of it from the database via willow_be:
 * - collections: pages like /men or /sale ({ slug, title, rule, ruleValue, filterBy, navOrder, highlight })
 * - categoriesFor(gender): main categories with their `subcategories`
 * - group(code): product group ({ code, label, icon, ... }); groups: all of them
 * - genders: [{ value, label }]
 * `ready` is false until it has loaded; `failed` when the API couldn't be reached.
 */
export function useTaxonomy() {
  const [data, setData] = useState(value);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    if (value) return undefined;
    let cancelled = false;
    load().then((d) => {
      if (cancelled) return;
      if (d) setData(d);
      else setFailed(true);
    });
    return () => {
      cancelled = true;
    };
  }, []);

  return {
    ready: Boolean(data),
    failed,
    collections: data?.collections ?? [],
    collection: (slug) => data?.collections?.find((c) => c.slug === slug) ?? null,
    categoriesFor: (gender) => data?.byGender?.[gender] ?? [],
    groups: data?.groups ?? [],
    group: (code) => data?.groups?.find((g) => g.code === code) ?? null,
    genders: data?.genders ?? [],
  };
}
