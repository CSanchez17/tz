import type { AnalysisRow } from "../api";
import { VERDICT_MEANING, VerdictBadge, verdictClass } from "./VerdictBox";

interface Props {
  symbol: string;
  row?: AnalysisRow;
  loading: boolean;
  onOpen: () => void;
}

/** "What to do now" for the open symbol in one line, first on every page. */
export default function AdviceBar({ symbol, row, loading, onOpen }: Props) {
  const v = row?.verdict;
  const label = row?.stale
    ? "From saved prices, not current"
    : `What to do now${row?.estimated_days?.length ? ", estimated price" : ""}`;
  return (
    <button className={`advice-bar ${v ? verdictClass(v.action) : ""}`} data-testid="advice-bar" title="Show the full advice" onClick={onOpen}>
      <small>
        {label} · {symbol}
      </small>
      {v ? (
        <>
          <VerdictBadge action={v.action} />
          <b>{VERDICT_MEANING[v.action]}</b>
          <span className="advice-headline">{v.headline}</span>
          <span className="advice-more">Details</span>
        </>
      ) : (
        <span className="muted">{loading ? "Loading…" : "No advice for this symbol yet"}</span>
      )}
    </button>
  );
}
