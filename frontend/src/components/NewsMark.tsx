import type { NewsItem, NewsSignal, NewsTone } from "../api";
import { time } from "../format";
import Thumb from "./Thumb";

const MARKS = {
  good: { symbol: <Thumb up />, label: "Good" },
  bad: { symbol: <Thumb up={false} />, label: "Bad" },
  neutral: { symbol: "●", label: "Neutral" },
};

/** Symbol, word and color, so that the mark can also be read without seeing red and green. */
export function ToneBadge({ tone }: { tone: NewsTone }) {
  const m = MARKS[tone.mark];
  return (
    <span className={`badge news-${tone.mark}`}>
      {m.symbol} {m.label}
      {tone.tag && ` · ${tone.tag}`}
    </span>
  );
}

/** Lets the user correct the mark of the app, and go back to it. */
export function MarkButtons({ tone, onMark }: { tone: NewsTone; onMark: (mark: NewsTone["mark"] | null) => void }) {
  return (
    <span className="mark-buttons" role="group" aria-label="Set your own mark">
      {(["good", "bad", "neutral"] as const).map((mark) => (
        <button
          key={mark}
          className={`mark-${mark}`}
          title={`Mark as ${mark}`}
          aria-label={`Mark as ${mark}`}
          aria-pressed={tone.mark === mark}
          onClick={() => onMark(mark)}
        >
          {MARKS[mark].symbol}
        </button>
      ))}
      {tone.manual && (
        <button title="Back to the mark of the app" onClick={() => onMark(null)}>
          Undo
        </button>
      )}
    </span>
  );
}

export function Headline({ item }: { item: NewsItem }) {
  return item.url ? (
    <a href={item.url} target="_blank" rel="noreferrer">
      {item.headline}
    </a>
  ) : (
    <span>{item.headline}</span>
  );
}

const SIGNALS = {
  GOOD: { className: "news-good", symbol: <Thumb up />, text: "Good" },
  BAD: { className: "news-bad", symbol: <Thumb up={false} />, text: "Bad" },
  MIXED: { className: "news-mixed", symbol: "◆", text: "Mixed" },
  NONE: { className: "news-neutral", symbol: "●", text: "None" },
};

/** `signal`: undefined while loading, null when no news source answered. */
export function SignalBadge({ signal }: { signal: NewsSignal | null | undefined }) {
  if (!signal) return <span className="muted">{signal === null ? "–" : "…"}</span>;
  const s = SIGNALS[signal.signal];
  return (
    <span className={`badge ${s.className}`}>
      {s.symbol} {s.text}
    </span>
  );
}

/** The news signal with the headlines behind it. */
export function NewsSignalBox({ signal }: { signal: NewsSignal | null | undefined }) {
  return (
    <div className="news-signal" data-testid="news-signal">
      <b>News signal</b> <SignalBadge signal={signal} />{" "}
      {signal === null && <span className="muted small">No news source answered.</span>}
      {signal && (
        <>
          <span className="muted small">
            {signal.signal === "NONE"
              ? `No clearly good or bad news in the last ${signal.days} days.`
              : `${signal.good} good, ${signal.bad} bad in the last ${signal.days} days.`}{" "}
            Extra information: it does not change the advice.
          </span>
          {signal.headlines.length > 0 && (
            <ul className="news">
              {signal.headlines.map((n, i) => (
                <li key={i}>
                  <Headline item={n} />{" "}
                  <ToneBadge tone={n.tone} />
                  <small className="muted">{[n.source, n.datetime && time(n.datetime)].filter(Boolean).join(" · ")}</small>
                </li>
              ))}
            </ul>
          )}
        </>
      )}
    </div>
  );
}
