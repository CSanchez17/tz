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
