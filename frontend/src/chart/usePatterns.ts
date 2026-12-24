import { useEffect, useState } from "react";
import { api, type SymbolPatterns } from "../api";

export const SAVED_RETRY_MS = 30_000;
const NONE: SymbolPatterns = { patterns: {}, saved_until: {} };

/** Named patterns of one symbol; null while loading. Asked again until they no longer rest on saved prices. */
export function usePatterns(symbol: string, options: { enabled?: boolean; all?: boolean; reload?: unknown } = {}): SymbolPatterns | null {
  const { enabled = true, all = false, reload } = options;
  const [data, setData] = useState<SymbolPatterns | null>(null);
  useEffect(() => {
    let cancelled = false;
    let timer = 0;
    setData(null);
    if (!enabled) return;
    const load = () =>
      api
        .patterns(symbol, all)
        .then((d) => {
          if (cancelled) return;
          setData(d);
          if (Object.keys(d.saved_until).length) timer = window.setTimeout(load, SAVED_RETRY_MS);
        })
        .catch(() => !cancelled && setData(NONE)); // the page works without them
    load();
    return () => {
      cancelled = true;
      window.clearTimeout(timer);
    };
  }, [symbol, enabled, all, reload]);
  return data;
}
