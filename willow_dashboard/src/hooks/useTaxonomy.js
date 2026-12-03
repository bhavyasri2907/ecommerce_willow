import { useCallback, useEffect, useState } from 'react';
import { catalogService } from '../services/catalogService.js';

// Loaded once per session and shared by every component that needs it.
let cached = null;
let value = null;

function load() {
  if (!cached) {
    cached = catalogService
      .getConfig()
      .then((d) => (value = d))
      .catch((err) => {
        cached = null;
        throw err;
      });
  }
  return cached;
}

/**
 * The catalogue configuration from willow_be (all of it lives in the database):
 * - categoriesFor(gender): main categories with `subcategories` ({ key, label, group, tryOn, length })
 * - group(code): { code, label, skuPrefix, sizePresets, icon, defaultTryOn }
 * - lengths: [{ code, label, hint, ... }], genders: [{ value, label }], styles: [name]
 */
export function useTaxonomy() {
  const [data, setData] = useState(value);
  const [error, setError] = useState(null);

  useEffect(() => {
    if (value) return undefined;
    let cancelled = false;
    load()
      .then((d) => !cancelled && setData(d))
      .catch((err) => !cancelled && setError(err));
    return () => {
      cancelled = true;
    };
  }, []);

  const categoriesFor = useCallback((gender) => data?.byGender?.[gender] ?? [], [data]);
  const find = useCallback(
    (gender, categoryKey, subKey) => {
      const category = categoriesFor(gender).find((c) => c.key === categoryKey) ?? null;
      const subcategory = category?.subcategories.find((s) => s.key === subKey) ?? null;
      return { category, subcategory };
    },
    [categoriesFor]
  );
  const group = useCallback((code) => data?.groups?.find((g) => g.code === code) ?? null, [data]);
  const length = useCallback((code) => data?.lengths?.find((l) => l.code === code) ?? null, [data]);

  return {
    ready: Boolean(data),
    error,
    categoriesFor,
    find,
    group,
    length,
    lengths: data?.lengths ?? [],
    genders: data?.genders ?? [],
    styles: data?.styles ?? [],
  };
}
