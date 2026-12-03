import { useEffect, useState } from 'react';
import { tryOnService } from '../../../services/tryOnService.js';

const UNAVAILABLE = { available: false, regions: [] };

// Asked once per visit and shared by every product page; a failed check is retried on the next page.
let cached = null;

function load() {
  if (!cached) {
    cached = tryOnService.capabilities().catch(() => {
      cached = null;
      return UNAVAILABLE;
    });
  }
  return cached;
}

/**
 * Whether "See it on me" can be offered for a body region (a product's tryOnRegion: 'UPPER' / 'LOWER').
 * False while loading and whenever the try-on service is down, so the button simply doesn't show.
 */
export function useTryOnSupported(region) {
  const [caps, setCaps] = useState(UNAVAILABLE);

  useEffect(() => {
    let cancelled = false;
    load().then((c) => !cancelled && setCaps(c ?? UNAVAILABLE));
    return () => {
      cancelled = true;
    };
  }, []);

  return Boolean(caps.available && region && caps.regions?.includes(region));
}
