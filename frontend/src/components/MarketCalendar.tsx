import { useEffect, useState } from "react";
import { api, type MarketEvent } from "../api";

const fmt = (d: string) =>
  new Date(`${d}T12:00:00Z`).toLocaleDateString("en-US", { weekday: "short", month: "short", day: "numeric" });

/** Next 30 days of market events: what each one means and what to do. */
export default function MarketCalendar({ refreshKey }: { refreshKey: number }) {
  const [events, setEvents] = useState<MarketEvent[] | null>(null);
  const [all, setAll] = useState(false);
  useEffect(() => {
    api
      .events(30)
      .then(setEvents)
      .catch(() => setEvents([]));
  }, [refreshKey]);
  const shown = (events ?? []).filter((e) => all || e.impact !== "low");
  return (
    <div className="card wide-card">
      <div className="card-title">
        <h2>Market calendar · next 30 days</h2>
        <label className="small muted">
          <input type="checkbox" checked={all} onChange={(e) => setAll(e.target.checked)} /> Show minor events
        </label>
      </div>
      {events === null && <p className="muted">Loading…</p>}
      {events && shown.length === 0 && <p className="empty">No major events in the next 30 days.</p>}
      {shown.length > 0 && (
        <table className="table calendar-table" aria-label="Market calendar">
          <tbody>
            {shown.map((e) => (
              <tr key={`${e.date}${e.title}`} className={`impact-${e.impact}`}>
                <td className="num">
                  {fmt(e.date)}
                  {!e.confirmed && <div className="small muted">estimated</div>}
                </td>
                <td>
                  <span className={`badge impact-${e.impact}`}>{e.impact}</span>
                </td>
                <td>
                  <b>{e.title}</b>
                  <div className="small muted">{e.what}</div>
                </td>
                <td className="small">{e.todo}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  );
}
