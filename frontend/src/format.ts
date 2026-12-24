export const price = (n: number) =>
  n.toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: Math.abs(n) >= 1 ? 2 : 6 });

export const money = (n: number) => n.toLocaleString("en-US", { maximumFractionDigits: 2 });

export const compact = (n: number) => n.toLocaleString("en-US", { notation: "compact", maximumSignificantDigits: 3 });

// Daily bars are stamped 00:00 UTC; show the UTC calendar day, not a local clock time.
export const day = (iso: string) =>
  new Date(iso).toLocaleDateString(undefined, { month: "short", day: "numeric", timeZone: "UTC" });

export const fullDay = (iso: string) =>
  new Date(iso).toLocaleDateString(undefined, { year: "numeric", month: "short", day: "numeric", timeZone: "UTC" });

export const time = (iso: string) =>
  new Date(iso).toLocaleString(undefined, { month: "short", day: "numeric", hour: "2-digit", minute: "2-digit" });

// Lightweight Charts renders timestamps as UTC. Shift each bar by the browser's offset at that instant
// (DST-aware) so the time axis matches the viewer's clock.
export const toLocalChartTime = (utcSeconds: number) =>
  utcSeconds - new Date(utcSeconds * 1000).getTimezoneOffset() * 60;

/** Trading days ("2026-12-22") as "Dec 18, Dec 21". */
export const days = (list: string[]) =>
  list.map((d) => new Date(d).toLocaleDateString("en-US", { month: "short", day: "numeric", timeZone: "UTC" })).join(", ");
