import type { Advice, Holding, HoldingTime, Verdict } from "../api";
import { days, price } from "../format";

export const verdictClass = (a: Advice) =>
  `verdict-${a.toLowerCase().replace(/[^a-z]+/g, "")}`;

export function VerdictBadge({ action }: { action: Advice }) {
  return <span className={`badge verdict ${verdictClass(action)}`}>{action}</span>;
}

/** The advice word in plain words, shown as a title beside it. */
export const VERDICT_MEANING: Record<Advice, string> = {
  "BUY / HOLD": "Buy or keep it",
  HOLD: "Keep it, don't buy more",
  WAIT: "Don't buy more, keep what you own",
  "KEEP HALF": "Keep only half, don't buy more",
  "STAY OUT": "Sell and stay out",
  "N/A": "Not enough price history yet",
};

interface Props {
  verdict: Verdict;
  holdingTimes?: HoldingTime[];
  /** The user's choice. Held for longer, the line of that holding time counts instead of the daily advice. */
  holding?: Holding | null;
  currency?: string;
  asOf?: string;
  saved?: boolean; // from saved prices, the source does not answer
  estimated?: string[]; // days whose price is built from hourly prices
}

export default function VerdictBox({ verdict: v, holdingTimes = [], holding, currency, asOf, saved, estimated = [] }: Props) {
  const cur = currency && currency !== "USD" ? ` ${currency}` : "";
  const followed = holdingTimes.find((h) => h.period === (holding === "monthly" ? "Months" : holding === "long" ? "Long term" : null));
  const label = followed ? "Daily advice" : "What to do now";
  return (
    <div className={`verdict-box ${verdictClass(v.action)}`} aria-label={saved ? "What the saved prices said" : label}>
      <div className="verdict-head">
        <h3 className="verdict-title">
          <VerdictBadge action={v.action} /> {VERDICT_MEANING[v.action]}
        </h3>
        <small>{saved ? "From saved prices, not current" : label}{asOf ? ` · ${asOf}` : ""}</small>
      </div>
      {followed && (
        <p className="verdict-followed" data-testid="followed">
          You hold this for {holding === "monthly" ? "months" : "years"}: follow the line "{followed.period}" below, not this daily advice.
        </p>
      )}
      <strong>{v.headline}.</strong> {v.detail}
      {estimated.length > 0 && (
        <p className="verdict-today" data-testid="estimated-days">
          Estimated from hourly prices: {days(estimated)}. The daily price has not arrived yet and can change this advice.
        </p>
      )}
      {v.today.length > 0 && <p className="verdict-today">Signal today: {v.today.join(", ")}.</p>}
      {holdingTimes.length > 0 && (
        <div className="scenarios">
          <small>Advice by holding time. Follow one line only</small>
          <ul aria-label="Advice by holding time" className="holding-times">
            {holdingTimes.map((h) => (
              <li key={h.period} className={h === followed ? "followed" : ""}>
                <b>{h.period}</b>
                <span>
                  {h.action === "BUY" || h.action === "SELL" ? (
                    <span className={`badge action-${h.action.toLowerCase()}`}>{h.action}</span>
                  ) : (
                    <VerdictBadge action={h.action} />
                  )}
                </span>
                <span>{h.text}</span>
              </li>
            ))}
          </ul>
        </div>
      )}
      {v.scenarios.length > 1 && (
        <div className="scenarios">
          <small>What the next daily close can change</small>
          <ul aria-label="What the next close can change" className="num">
            {v.scenarios.map((sc) => (
              <li key={sc.case} className={`scenario scenario-${sc.case}`} data-testid={`scenario-${sc.case}`}>
                <span className="scenario-when">
                  {sc.case === "above" && <span className="up">▲ Close above </span>}
                  {sc.case === "below" && <span className="down">▼ Close below </span>}
                  {sc.price !== null ? (
                    <>
                      <b>
                        {price(sc.price)}
                        {cur}
                      </b>{" "}
                      <span className="muted">({sc.change})</span>
                    </>
                  ) : (
                    <span className="muted">■ {sc.case === "between" ? "In between" : "Any other close"}</span>
                  )}
                </span>
                <VerdictBadge action={sc.action_after} />
                <span className="scenario-text" title={sc.text}>
                  {sc.case === "above" && `${sc.rule} turns to buy`}
                  {sc.case === "below" && `${sc.rule} turns to sell`}
                  {sc.price === null && "Nothing changes"}
                </span>
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}
