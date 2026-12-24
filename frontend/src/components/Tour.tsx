import { useCallback, useEffect, useLayoutEffect, useState, type CSSProperties } from "react";

export const TOUR_DONE_KEY = "traderz.tourDone";

interface Step {
  target: string | null; // data-tour value; null = centred intro/outro
  title: string;
  body: string;
}

const STEPS: Step[] = [
  {
    target: null,
    title: "Welcome to Traderz",
    body: "Traderz checks fixed trading rules on every closed bar and tells you when there is a setup, and why not when there isn't. This short tour shows where everything is.",
  },
  {
    target: "round",
    title: "What to do now",
    body: "One card per asset with one clear move: buy, keep, wait or sell. Each light is a rule that says buy. Press 'Got it' for the next asset. When all are checked, you are done until the next close. Choose how long you want to hold an asset: for months or years it moves to a round of its own, checked once a month.",
  },
  {
    target: "watchlist",
    title: "Watchlist",
    body: "Every symbol with its last price, day change and the daily advice. Click one to load it everywhere else.",
  },
  {
    target: "chart",
    title: "Chart",
    body: "Candles with EMA 20 and EMA 200. Switch hourly/daily at the top. Entry, stop and targets are drawn when there is a setup.",
  },
  {
    target: "decision",
    title: "Decision",
    body: "The status of the selected symbol. For a setup: the full ticket with entry band, stop, targets, size and three ways it could fail.",
  },
  {
    target: "checks",
    title: "Playbook checks",
    body: "Each gate of the hourly playbook with its value. A NO TRADE always shows which gate failed.",
  },
  {
    target: "ta",
    title: "Technical analysis",
    body: "Below the chart: four classic daily strategies telling you to BUY, SELL, HOLD or WAIT, with the price that would change their mind. Open 'Rules and evidence' for the research behind each.",
  },
  {
    target: "alerts",
    title: "Alerts",
    body: "Stops and targets of what you own, changes of 'What to do', earnings and big market days, plus every strategy BUY or SELL (also on Telegram if configured).",
  },
  {
    target: "signals",
    title: "Signal feed",
    body: "Playbook setups and how they ended: stop loss, TP1, TP2 or not filled.",
  },
  {
    target: "scan",
    title: "Scan now",
    body: "Runs everything immediately. Otherwise scans run every 15 minutes on their own.",
  },
  {
    target: "tabs",
    title: "Analysis, Portfolio, Simulation, Performance and Guide",
    body: "Analysis shows the strategies for every symbol in one table. Portfolio tracks what you own and says whether to keep or sell it. Simulation lets you trade with pretend money. Performance backtests the strategies per symbol against buy and hold. The Guide explains every feature; you can restart this tour there.",
  },
];

const POP_W = 320;
const POP_H = 200;

/** Right of the element if it fits, else below, else above; always kept inside the viewport. */
function place(box: { top: number; left: number; width: number; height: number }): CSSProperties {
  const vw = window.innerWidth;
  const vh = window.innerHeight;
  const clampLeft = (x: number) => Math.max(8, Math.min(x, vw - POP_W - 8));
  const clampTop = (y: number) => Math.max(8, Math.min(y, vh - POP_H - 8));
  if (box.left + box.width + 12 + POP_W < vw) return { top: clampTop(box.top), left: box.left + box.width + 12 };
  if (box.top + box.height + 12 + POP_H < vh) return { top: box.top + box.height + 12, left: clampLeft(box.left) };
  return { top: clampTop(box.top - POP_H - 12), left: clampLeft(box.left) };
}

interface Props {
  open: boolean;
  onClose: () => void;
}

export default function Tour({ open, onClose }: Props) {
  const [i, setI] = useState(0);
  const [rect, setRect] = useState<DOMRect | null>(null);
  const step = STEPS[i];

  const measure = useCallback(() => {
    const el = step.target ? document.querySelector(`[data-tour="${step.target}"]`) : null;
    if (el) el.scrollIntoView({ block: "nearest" });
    setRect(el ? el.getBoundingClientRect() : null);
  }, [step.target]);

  useLayoutEffect(() => {
    if (open) measure();
  }, [open, measure]);

  useEffect(() => {
    if (!open) return;
    window.addEventListener("resize", measure);
    return () => window.removeEventListener("resize", measure);
  }, [open, measure]);

  useEffect(() => {
    if (open) setI(0);
  }, [open]);

  if (!open) return null;

  const finish = () => {
    localStorage.setItem(TOUR_DONE_KEY, "1");
    onClose();
  };
  const last = i === STEPS.length - 1;
  const pad = 6;
  const box = rect && {
    top: rect.top - pad,
    left: rect.left - pad,
    width: rect.width + pad * 2,
    height: rect.height + pad * 2,
  };
  const popover = box ? place(box) : { top: "50%", left: "50%", transform: "translate(-50%, -50%)" };

  return (
    <div className="tour" role="dialog" aria-modal="true" aria-label="Tour">
      {box ? <div className="tour-hole" style={box} /> : <div className="tour-backdrop" />}
      <div className="tour-pop" style={popover}>
        <small className="muted num">
          {i + 1} / {STEPS.length}
        </small>
        <h3>{step.title}</h3>
        <p>{step.body}</p>
        <div className="tour-actions">
          <button onClick={finish}>Skip</button>
          <span className="spacer" />
          {i > 0 && <button onClick={() => setI(i - 1)}>Back</button>}
          <button className="primary" onClick={() => (last ? finish() : setI(i + 1))}>
            {last ? "Done" : "Next"}
          </button>
        </div>
      </div>
    </div>
  );
}
