import { useCallback, useEffect, useState } from "react";
import { api, type Practice } from "./api";
import { price } from "./format";

export const signed = (n: number) => `${n > 0 ? "+" : ""}${price(n)}`;
export const tone = (n: number | null) => (!n ? "" : n > 0 ? "up" : "down");

/** The account with pretend money, on the Game page and in the Simulation tab. */
export function usePractice() {
  const [data, setData] = useState<Practice | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const load = useCallback(() => {
    api.practice().then(setData).catch((e: Error) => setError(e.message));
  }, []);
  useEffect(() => {
    load();
    const timer = setInterval(load, 120_000);
    return () => clearInterval(timer);
  }, [load]);

  const change = async (answer: Promise<Practice>) => {
    setBusy(true);
    try {
      setData(await answer);
      setError(null);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  };
  return {
    data, error, busy,
    send: (t: Parameters<typeof api.practiceTrade>[0]) => change(api.practiceTrade(t)),
    setAuto: (on: boolean) => change(api.practiceAuto(on)),
  };
}
