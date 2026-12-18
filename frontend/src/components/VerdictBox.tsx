import type { Verdict } from "../api";
import { price } from "../format";

export const verdictClass = (a: Verdict["action"]) =>
  `verdict-${a.toLowerCase().replace(/[^a-z]+/g, "")}`;

export function VerdictBadge({ verdict }: { verdict: Verdict }) {
  return <span className={`badge verdict ${verdictClass(verdict.action)}`}>{verdict.action}</span>;
}

interface Props {
  verdict: Verdict;
  currency?: string;
  asOf?: string;
}

export default function VerdictBox({ verdict: v, currency, asOf }: Props) {
  const cur = currency && currency !== "USD" ? ` ${currency}` : "";
  return (
    <div className={`verdict-box ${verdictClass(v.action)}`} aria-label="What to do now">
      <div className="verdict-head">
        <small>What to do now{asOf ? ` · ${asOf}` : ""}</small>
        <VerdictBadge verdict={v} />
      </div>
      <strong>{v.headline}.</strong> {v.detail}
      {v.today.length > 0 && <p className="verdict-today">Signal today: {v.today.join(", ")}.</p>}
      {(v.next_buy || v.next_sell) && (
        <ul className="verdict-levels num">
          {v.next_sell && (
            <li>
              <span className="down">Sell signal</span> if a day closes below{" "}
              <b>
                {price(v.next_sell.price)}
                {cur}
              </b>{" "}
              ({v.next_sell.change}, {v.next_sell.rule})
            </li>
          )}
          {v.next_buy && (
            <li>
              <span className="up">Buy signal</span> if a day closes above{" "}
              <b>
                {price(v.next_buy.price)}
                {cur}
              </b>{" "}
              ({v.next_buy.change}, {v.next_buy.rule})
            </li>
          )}
        </ul>
      )}
    </div>
  );
}
