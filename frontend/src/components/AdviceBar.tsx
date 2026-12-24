import { useEffect, useState, type RefObject } from "react";
import type { Verdict } from "../api";
import { VERDICT_MEANING, VerdictBadge, verdictClass } from "./VerdictBox";

interface Props {
  symbol: string;
  verdict: Verdict;
  saved?: boolean;
  estimated?: boolean;
  /** Wrapper of the full "What to do now" box. */
  box: RefObject<HTMLDivElement | null>;
}

/** "What to do now" in one line at the bottom of the screen while the heading of the full box is out of view. */
export default function AdviceBar({ symbol, verdict: v, saved, estimated, box }: Props) {
  const [boxVisible, setBoxVisible] = useState(true);

  useEffect(() => {
    const heading = box.current?.querySelector(".verdict-head");
    if (!heading) return;
    // The margins leave out what the page header covers and the strip where this bar sits.
    const observer = new IntersectionObserver((entries) => setBoxVisible(entries[entries.length - 1].isIntersecting), {
      rootMargin: "-60px 0px -90px 0px",
    });
    observer.observe(heading);
    return () => observer.disconnect();
  }, [box]);

  if (boxVisible) return null;
  const label = saved ? "From saved prices, not current" : `What to do now${estimated ? ", estimated price" : ""}`;
  return (
    <button
      className={`advice-bar ${verdictClass(v.action)}`}
      data-testid="advice-bar"
      title="Show the full advice"
      onClick={() => box.current?.scrollIntoView({ block: "center" })}
    >
      <small>
        {label} · {symbol}
      </small>
      <VerdictBadge action={v.action} />
      <b>{VERDICT_MEANING[v.action]}</b>
      <span className="advice-headline">{v.headline}</span>
    </button>
  );
}
