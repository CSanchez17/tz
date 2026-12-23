import type { IChartApi, UTCTimestamp } from "lightweight-charts";
import { useEffect, useMemo, useState, type RefObject } from "react";
import type { Candle, MarketEvent, NewsItem } from "../api";
import { Headline, ToneBadge } from "../components/NewsMark";
import Thumb from "../components/Thumb";
import { toLocalChartTime } from "../format";

const GAP = 18; // px: dots closer than this become one
const STEP = 20; // px between the dots of coming events

interface Props {
  chart: RefObject<IChartApi | null>;
  container: RefObject<HTMLDivElement | null>;
  data: Candle[];
  news: NewsItem[]; // oldest first
  events: MarketEvent[]; // coming ones, nearest first
  layout: unknown; // changes when panes are added or removed
}

interface Dot {
  x: number;
  items: NewsItem[];
}

/** The coming events in the order of their dots: one per day, and the last dot holds the rest. */
export function eventDots(events: MarketEvent[], width: number): MarketEvent[][] {
  const max = width < 500 ? 2 : 4;
  const days: MarketEvent[][] = [];
  for (const e of events) {
    if (days.at(-1)?.[0].date === e.date) days.at(-1)!.push(e);
    else days.push([e]);
  }
  return days.length > max ? [...days.slice(0, max - 1), days.slice(max - 1).flat()] : days;
}

/** Room for those dots after the last candle, in px. */
export const eventRoom = (events: MarketEvent[], width: number) => {
  const n = eventDots(events, width).length;
  return n ? n * STEP + 4 : 0;
};

const eventDay = (e: MarketEvent) =>
  new Date(`${e.date}T12:00:00Z`).toLocaleDateString(undefined, { weekday: "short", month: "short", day: "numeric", timeZone: "UTC" });
const eventTime = (e: MarketEvent) =>
  e.time ? ` · ${new Date(e.time).toLocaleTimeString(undefined, { hour: "2-digit", minute: "2-digit" })}` : "";

const when = (n: NewsItem) => Date.parse(n.datetime!) / 1000;
const date = (n: NewsItem) => new Date(n.datetime!).toLocaleDateString(undefined, { month: "short", day: "numeric", year: "numeric" });

function colorOf(items: NewsItem[]): "good" | "bad" | "mixed" | "neutral" {
  const good = items.some((n) => n.tone.mark === "good");
  const bad = items.some((n) => n.tone.mark === "bad");
  return good && bad ? "mixed" : good ? "good" : bad ? "bad" : "neutral";
}

/** Dots along the bottom of the price pane: one per candle with news, and after the last candle the coming events in
 * their order (not to scale). A click lists the headlines or explains the events. */
export default function NewsDots({ chart, container, data, news, events, layout }: Props) {
  const [dots, setDots] = useState<Dot[]>([]);
  const [row, setRow] = useState({ y: 0, width: 0 });
  const [ahead, setAhead] = useState<{ x: number; events: MarketEvent[] }[]>([]);
  const [open, setOpen] = useState<NewsItem[] | null>(null);
  const [openEvents, setOpenEvents] = useState<MarketEvent[] | null>(null);
  const close = () => {
    setOpen(null);
    setOpenEvents(null);
  };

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

  useEffect(close, [data, news, events]);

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
      const end = data.length ? c.timeScale().timeToCoordinate(toLocalChartTime(data.at(-1)!.time) as UTCTimestamp) : null;
      setAhead(
        end === null
          ? []
          : eventDots(events, width)
              .map((e, i) => ({ x: end + (i + 1) * STEP, events: e }))
              .filter((d) => d.x > 0 && d.x <= width),
      );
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
  }, [chart, container, data, byCandle, events, layout]);

  useEffect(() => {
    if (!open && !openEvents) return;
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && close();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open, openEvents]);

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
            onClick={() => {
              setOpenEvents(null);
              setOpen(d.items);
            }}
          >
            {d.items.length > 1 ? d.items.length : color === "good" || color === "bad" ? <Thumb up={color === "good"} /> : ""}
          </button>
        );
      })}
      {ahead.map(({ x, events: list }) => {
        const names = list.map((e) => e.title).join(", ");
        const several = list.at(-1)!.date !== list[0].date;
        return (
          <button
            key={`${list[0].date}${list[0].title}`}
            className="news-dot ahead"
            data-testid="event-dot"
            style={{ left: x, top: row.y }}
            aria-label={`Coming ${several ? "from " : ""}${eventDay(list[0])}: ${names}`}
            title={`${eventDay(list[0])}${several ? " and later" : ""}: ${names}`}
            onClick={() => {
              setOpen(null);
              setOpenEvents(list);
            }}
          >
            {list.length > 1 ? list.length : ""}
          </button>
        );
      })}
      {openEvents && (
        <div className="news-pop" role="dialog" aria-label="Coming events" style={{ bottom: `calc(100% - ${row.y - 14}px)`, maxHeight: Math.max(120, row.y - 30) }}>
          <button className="news-pop-close" aria-label="Close" onClick={close}>
            ✕
          </button>
          <ul className="news">
            {openEvents.map((e) => (
              <li key={`${e.date}${e.title}`}>
                <b>{e.title}</b>{" "}
                <span className={`badge ${e.confirmed ? "news-neutral" : "news-mixed"}`}>{e.confirmed ? "Date set" : "Estimated date"}</span>
                <small className="muted">
                  {eventDay(e)}
                  {eventTime(e)}
                </small>
                <p>{e.what}</p>
                <p>
                  <b>What to do:</b> {e.todo}
                </p>
              </li>
            ))}
          </ul>
        </div>
      )}
      {open && (
        <div className="news-pop" role="dialog" aria-label="News of this candle" style={{ bottom: `calc(100% - ${row.y - 14}px)`, maxHeight: Math.max(120, row.y - 30) }}>
          <button className="news-pop-close" aria-label="Close" onClick={close}>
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
                {n.reaction && <small className="muted">{n.reaction}</small>}
              </li>
            ))}
          </ul>
        </div>
      )}
    </>
  );
}
