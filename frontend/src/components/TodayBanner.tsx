import { useEffect, useState } from "react";
import { api, type MarketEvent } from "../api";

interface Props {
  refreshKey: number;
  today: string; // YYYY-MM-DD of the market clock
}

const label = (d: string, today: string) => {
  const diff = Math.round((Date.parse(d) - Date.parse(today)) / 86_400_000);
  if (diff === 0) return "Today";
  if (diff === 1) return "Tomorrow";
  return new Date(`${d}T12:00:00Z`).toLocaleDateString("en-US", { weekday: "short", month: "short", day: "numeric" });
};

/** High-impact market days in the next three days (expiries, Fed, earnings of held stocks), with what to do. */
export default function TodayBanner({ refreshKey, today }: Props) {
  const [events, setEvents] = useState<MarketEvent[]>([]);
  useEffect(() => {
    api
      .events(3)
      .then((e) => setEvents(e.filter((x) => x.impact === "high")))
      .catch(() => setEvents([]));
  }, [refreshKey]);
  if (events.length === 0) return null;
  return (
    <section className="today-banner" aria-label="Market events">
      {events.map((e) => (
        <details key={`${e.date}${e.title}`} className={`today-event ${e.date === today ? "now" : ""}`}>
          <summary>
            <b>{label(e.date, today)}</b> · {e.title}
            {e.time && (
              <span className="muted">
                {" "}
                · {new Date(e.time).toLocaleTimeString(undefined, { hour: "2-digit", minute: "2-digit" })}
              </span>
            )}
          </summary>
          <p>{e.what}</p>
          <p>
            <b>What to do:</b> {e.todo}
          </p>
        </details>
      ))}
    </section>
  );
}
