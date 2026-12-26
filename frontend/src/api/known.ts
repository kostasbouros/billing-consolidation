import { useCallback, useEffect, useMemo, useRef, useState } from "react";

/** Waits before asking again for a list that did not load. */
const RETRY_MS = [2_000, 4_000, 8_000, 16_000, 32_000];

export type Known<T> = { known: T[]; reload: () => void };

/** A short list of names that every screen needs, read once; `on` for those who may read it. The
 * screens work without it, so nothing is shown for a failure: it keeps the names there are, and one
 * that may pass is tried again. `read` must not change between renders. */
export function useKnown<T>(on: boolean, read: () => Promise<{ data?: T[]; response: Response }>): Known<T> {
  const [known, setKnown] = useState<T[]>([]);
  const asking = useRef<{ live: boolean; wait?: ReturnType<typeof setTimeout> }>({ live: false });
  const stop = useCallback(() => {
    asking.current.live = false;
    clearTimeout(asking.current.wait);
  }, []);
  const reload = useCallback(() => {
    stop();
    if (!on) return;
    const mine: typeof asking.current = { live: true };
    asking.current = mine;
    const ask = (tries: number) => {
      const failed = () => {
        if (mine.live && tries < RETRY_MS.length) mine.wait = setTimeout(() => ask(tries + 1), RETRY_MS[tries]);
      };
      read().then(({ data, response }) => {
        if (!mine.live) return;
        if (Array.isArray(data)) setKnown(data);
        else if (response.status >= 500) failed();
      }, failed);
    };
    ask(0);
  }, [on, stop, read]);
  useEffect(() => { reload(); return stop; }, [reload, stop]);
  return useMemo(() => ({ known, reload }), [known, reload]);
}
