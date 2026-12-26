import type { Status } from "../api";

const LABELS: Record<Status | "WAITING", string> = {
  LONG: "LONG SIGNAL",
  SHORT: "SHORT SIGNAL",
  NO_TRADE: "NO TRADE",
  WAITING: "NOT SCANNED",
  BLOCKED: "BLOCKED: EVENT",
  VETOED: "VETOED: NARRATIVE",
  REJECTED: "REJECTED: RISK",
};

export default function StatusBadge({ status }: { status: Status | null }) {
  const s = status ?? "WAITING";
  return <span className={`badge status-${s.toLowerCase()}`}>{LABELS[s]}</span>;
}

/** The 1-hour setups lost money in the test, so every place that shows them carries this mark. */
export function ExperimentalBadge() {
  return <span className="badge saved">EXPERIMENTAL</span>;
}
