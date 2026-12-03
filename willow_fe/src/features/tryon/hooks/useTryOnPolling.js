import { useEffect, useRef, useState } from 'react';
import { tryOnService } from '../../../services/tryOnService.js';

const POLL_MS = 4000;

/**
 * Keeps a try-on up to date: while it isn't finished, asks willow_be for it every few seconds.
 * Network hiccups are ignored (the next poll tries again). `onChange` gets every new version.
 */
export function useTryOnPolling(initial, onChange) {
  const [tryOn, setTryOn] = useState(initial);
  const onChangeRef = useRef(onChange);
  onChangeRef.current = onChange;

  useEffect(() => {
    setTryOn(initial);
  }, [initial]);

  const id = tryOn?.id;
  const finished = tryOn?.finished ?? true;

  useEffect(() => {
    if (!id || finished) return undefined;
    let cancelled = false;
    let timer;

    const tick = () => {
      tryOnService
        .get(id)
        .then((next) => {
          if (cancelled) return;
          setTryOn(next);
          onChangeRef.current?.(next);
          if (!next.finished) timer = setTimeout(tick, POLL_MS);
        })
        .catch(() => {
          if (!cancelled) timer = setTimeout(tick, POLL_MS);
        });
    };
    timer = setTimeout(tick, POLL_MS);

    return () => {
      cancelled = true;
      clearTimeout(timer);
    };
  }, [id, finished]);

  return tryOn;
}
