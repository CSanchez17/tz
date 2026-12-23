import type { IChartApi, UTCTimestamp } from "lightweight-charts";
import { useEffect, useMemo, useState, type RefObject } from "react";
import type { Candle, NewsItem } from "../api";
import { Headline, ToneBadge } from "../components/NewsMark";
import { toLocalChartTime } from "../format";

const GAP = 18; // px: dots closer than this become one

interface Props {
  chart: RefObject<IChartApi | null>;
  container: RefObject<HTMLDivElement | null>;
  data: Candle[];
  news: NewsItem[]; // oldest first
  layout: unknown; // changes when panes are added or removed
}

interface Dot {
  x: number;
  items: NewsItem[];
}

const when = (n: NewsItem) => Date.parse(n.datetime!) / 1000;
const date = (n: NewsItem) => new Date(n.datetime!).toLocaleDateString(undefined, { month: "short", day: "numeric", year: "numeric" });

function colorOf(items: NewsItem[]): "good" | "bad" | "mixed" | "neutral" {
  const good = items.some((n) => n.tone.mark === "good");
  const bad = items.some((n) => n.tone.mark === "bad");
  return good && bad ? "mixed" : good ? "good" : bad ? "bad" : "neutral";
}

/** One dot per candle with news, along the bottom of the price pane; a click lists its headlines. */
export default function NewsDots({ chart, container, data, news, layout }: Props) {
  const [dots, setDots] = useState<Dot[]>([]);
  const [row, setRow] = useState({ y: 0, width: 0 });
  const [open, setOpen] = useState<NewsItem[] | null>(null);

  // Each headline belongs to the last candle that had started when it was published.
  const byCandle = useMemo(() => {
    const out: { time: number; items: NewsItem[] }[] = [];
    let i = 0;
    for (const n of news) {
      if (!data.length || when(n) < data[0].time) continue;
      while (i + 1 < data.length && data[i + 1].time <= when(n)) i++;
      const time = toLocalChartTime(data[i].time);
      if (out.at(-1)?.time === time) out.at(-1)!.items.push(n);
      else out.push({ time, items: [n] });
    }
    return out;
  }, [data, news]);

  useEffect(() => setOpen(null), [data, news]);

  useEffect(() => {
    const c = chart.current;
    const el = container.current;
    if (!c || !el) return;
    let frame = 0;
    const place = () => {
      const width = c.timeScale().width();
      const next: Dot[] = [];
      for (const { time, items } of byCandle) {
        const x = c.timeScale().timeToCoordinate(time as UTCTimestamp);
        if (x === null || x < 0 || x > width) continue;
        const last = next.at(-1);
        if (last && x - last.x < GAP) last.items = [...last.items, ...items];
        else next.push({ x, items });
      }
      setDots(next);
      setRow({ y: c.panes()[0].getHeight() - 12, width });
    };
    const later = () => {
      cancelAnimationFrame(frame);
      frame = requestAnimationFrame(place);
    };
    later();
    const sized = new ResizeObserver(later);
    sized.observe(el);
    c.timeScale().subscribeVisibleLogicalRangeChange(later);
    el.addEventListener("pointerup", later); // a pane border was dragged
    return () => {
      cancelAnimationFrame(frame);
      sized.disconnect();
      c.timeScale().unsubscribeVisibleLogicalRangeChange(later);
      el.removeEventListener("pointerup", later);
    };
  }, [chart, container, byCandle, layout]);

  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && setOpen(null);
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open]);

  return (
    <>
      {dots.map((d) => {
        const color = colorOf(d.items);
        const first = date(d.items[0]);
        const last = date(d.items.at(-1)!);
        return (
          <button
            key={`${d.items[0].datetime}${d.items[0].headline}`}
            className={`news-dot ${color}`}
            data-testid="news-dot"
            style={{ left: d.x, top: row.y }}
            aria-label={`${first === last ? first : `${first} to ${last}`}: ${d.items.length} news, ${color}`}
            title={d.items.length === 1 ? d.items[0].headline : `${d.items.length} news`}
            onClick={() => setOpen(d.items)}
          >
            {d.items.length > 1 ? d.items.length : ""}
          </button>
        );
      })}
      {open && (
        <div className="news-pop" role="dialog" aria-label="News of this candle" style={{ bottom: `calc(100% - ${row.y - 14}px)`, maxHeight: Math.max(120, row.y - 30) }}>
          <button className="news-pop-close" aria-label="Close" onClick={() => setOpen(null)}>
            ✕
          </button>
          <ul className="news">
            {[...open].reverse().map((n, i) => (
              <li key={i}>
                <Headline item={n} /> <ToneBadge tone={n.tone} />
                <small className="muted">
                  {date(n)}
                  {n.source && ` · ${n.source}`}
                </small>
              </li>
            ))}
          </ul>
        </div>
      )}
    </>
  );
}
