import type { IChartApi, ISeriesApi } from "lightweight-charts";
import { type RefObject, useCallback, useEffect, useRef, useState } from "react";
import { api, type Candle, type DrawPoint, type Drawing, type DrawingKind, type Timeframe } from "../api";
import { DRAW_COLORS, DrawingsPrimitive, type Hit, TimeIndex } from "./drawings";

interface Options {
  chart: RefObject<IChartApi | null>;
  series: RefObject<ISeriesApi<"Candlestick"> | null>;
  container: RefObject<HTMLDivElement | null>;
  symbol: string;
  timeframe: Timeframe;
  data: Candle[];
  fx: number;
  tool: DrawingKind | null;
  setTool: (t: DrawingKind | null) => void;
}

interface Drag {
  id: number;
  handle: number | null;
  x: number;
  y: number;
  points: DrawPoint[];
  latest: DrawPoint[];
  moved: boolean;
}

const DRAG_PX = 8; // a press that moves less than this is a tap

/**
 * Chart drawings: place horizontal lines, rays, vertical lines and trend lines, then select, drag, recolor or delete them.
 * Works with mouse and touch (tap to place, tap-tap or press-and-drag for a trend line). Saved per symbol in the backend.
 */
export function useDrawings({ chart, series, container, symbol, timeframe, data, fx, tool, setTool }: Options) {
  const prim = useRef<DrawingsPrimitive | null>(null);
  const [drawings, setDrawings] = useState<Drawing[]>([]);
  const [selected, setSelected] = useState<number | null>(null);
  const [draft, setDraft] = useState<Drawing | null>(null);
  const [error, setError] = useState<string | null>(null);
  const live = useRef({ drawings, selected, draft, tool, symbol, timeframe });
  live.current = { drawings, selected, draft, tool, symbol, timeframe };

  useEffect(() => {
    const s = series.current;
    if (!s) return;
    const p = new DrawingsPrimitive();
    s.attachPrimitive(p);
    prim.current = p;
    return () => {
      // Detaching after the chart was removed makes it draw once more, on a canvas that is gone.
      if (series.current === s) s.detachPrimitive(p);
      prim.current = null;
    };
  }, [series]);

  useEffect(() => {
    let cancelled = false;
    setDrawings([]);
    setSelected(null);
    setDraft(null);
    setError(null);
    api
      .drawings(symbol, timeframe)
      .then((rows) => !cancelled && setDrawings(rows))
      .catch((e: Error) => !cancelled && setError(`Could not load drawings: ${e.message}`));
    return () => {
      cancelled = true;
    };
  }, [symbol, timeframe]);

  useEffect(() => {
    prim.current?.set({ index: new TimeIndex(data.map((d) => d.time)) });
  }, [data]);
  useEffect(() => {
    prim.current?.set({ drawings, selected, draft, fx });
  }, [drawings, selected, draft, fx]);

  const putDraft = useCallback((d: Drawing | null) => {
    live.current.draft = d; // read again by the next pointer event, before React renders
    setDraft(d);
  }, []);

  const save = useCallback((d: Drawing) => {
    const { symbol: sym, timeframe: tf } = live.current;
    putDraft(null);
    setDrawings((cur) => [...cur, d]);
    setSelected(d.id);
    api
      .addDrawing({ symbol: sym, timeframe: tf, kind: d.kind, points: d.points, color: d.color })
      .then((row) => {
        // Keep edits made while the request was in flight, and send them.
        const now = live.current.drawings.find((x) => x.id === d.id);
        const merged = now ? { ...row, points: now.points, color: now.color } : row;
        if (now && (now.color !== row.color || JSON.stringify(now.points) !== JSON.stringify(row.points))) {
          api.updateDrawing(row.id, { points: now.points, color: now.color }).catch(() => undefined);
        }
        setDrawings((cur) => cur.map((x) => (x.id === d.id ? merged : x)));
        setSelected((s) => (s === d.id ? row.id : s));
        setError(null);
      })
      .catch((e: Error) => {
        setDrawings((cur) => cur.filter((x) => x.id !== d.id));
        setError(`Could not save the drawing: ${e.message}`);
      });
  }, [putDraft]);

  const update = useCallback((id: number, patch: Partial<Pick<Drawing, "points" | "color">>) => {
    setDrawings((cur) => cur.map((x) => (x.id === id ? { ...x, ...patch } : x)));
    if (id < 0) return; // still being created: sent once the drawing has its id
    api.updateDrawing(id, patch).then(
      () => setError(null),
      (e: Error) => setError(`Could not save the change: ${e.message}`),
    );
  }, []);

  const remove = useCallback((id: number) => {
    setDrawings((cur) => cur.filter((x) => x.id !== id));
    setSelected((s) => (s === id ? null : s));
    if (id > 0) api.deleteDrawing(id).catch((e: Error) => setError(`Could not delete the drawing: ${e.message}`));
  }, []);

  // Pointer handling. Capture-phase listeners run before the chart's own, so a press on a line drags the line
  // instead of panning the chart. Presses elsewhere fall through to the chart.
  useEffect(() => {
    const el = container.current;
    const c = chart.current;
    if (!el || !c) return;
    let drag: Drag | null = null;
    let placing: { x: number; y: number; moved: boolean; second: boolean } | null = null;
    let swallow = false;
    let tempId = -1;

    const local = (e: PointerEvent) => {
      const r = el.getBoundingClientRect();
      const x = e.clientX - r.left;
      const y = e.clientY - r.top;
      const inPane = x >= 0 && y >= 0 && x <= c.timeScale().width() && y <= (c.panes()[0]?.getHeight() ?? 0);
      return { x, y, inPane };
    };
    const tol = (e: PointerEvent) => (e.pointerType === "mouse" ? 6 : 16);
    const stop = (e: Event) => {
      e.stopPropagation();
      if (e.cancelable) e.preventDefault();
    };

    const onDown = (e: PointerEvent) => {
      const p = prim.current;
      const { x, y, inPane } = local(e);
      swallow = false;
      if (!p || !inPane || e.button > 0) return;
      const { tool: t, draft: dr, drawings: list } = live.current;
      if (t) {
        const pt = p.pointAt(x, y);
        if (!pt) return;
        swallow = true;
        stop(e);
        if (t === "trend" && dr && placing?.second) {
          putDraft({ ...dr, points: [dr.points[0], pt] });
          placing = { ...placing, moved: true };
          return;
        }
        const color = DRAW_COLORS[list.length % DRAW_COLORS.length];
        putDraft({ id: tempId--, symbol: "", timeframe: null, kind: t, points: t === "trend" ? [pt, pt] : [pt], color });
        setSelected(null);
        placing = { x, y, moved: false, second: false };
        return;
      }
      const hit: Hit | null = p.find(x, y, tol(e));
      if (!hit) {
        setSelected(null);
        return;
      }
      swallow = true;
      stop(e);
      setSelected(hit.id);
      const d = list.find((x) => x.id === hit.id)!;
      drag = { id: hit.id, handle: hit.handle, x, y, points: d.points, latest: d.points, moved: false };
    };

    const onMove = (e: PointerEvent) => {
      const p = prim.current;
      if (!p) return;
      const { x, y } = local(e);
      const { draft: dr } = live.current;
      if (dr && placing) {
        const pt = p.pointAt(x, y);
        if (!pt) return;
        if (Math.hypot(x - placing.x, y - placing.y) > DRAG_PX) placing.moved = true;
        if (dr.kind === "trend") {
          // Preview follows the pointer: while pressed (drag-draw) or, with a mouse, while hovering for the second click.
          if (e.buttons || placing.second) putDraft({ ...dr, points: [dr.points[0], pt] });
        } else if (e.buttons) {
          putDraft({ ...dr, points: [pt] });
        }
        return;
      }
      if (!drag || !e.buttons) return;
      stop(e);
      if (!drag.moved && Math.hypot(x - drag.x, y - drag.y) < 3) return;
      drag.moved = true;
      const start = p.pointAt(drag.x, drag.y);
      const now = p.pointAt(x, y);
      if (!start || !now) return;
      let points: DrawPoint[];
      if (drag.handle !== null) {
        points = drag.points.map((q, i) => (i === drag!.handle ? now : q));
      } else {
        points = p.shift(drag.points, p.barsBetween(drag.x, x), now.price - start.price);
      }
      drag.latest = points;
      const id = drag.id;
      setDrawings((cur) => cur.map((d) => (d.id === id ? { ...d, points } : d)));
    };

    const onUp = (e: PointerEvent) => {
      const { draft: dr } = live.current;
      if (dr && placing) {
        stop(e);
        if (dr.kind === "trend" && !placing.moved && !placing.second) {
          placing.second = true; // tap-tap: wait for the end point
          return;
        }
        const [a, b] = dr.points;
        if (dr.kind === "trend" && a.time === b.time && a.price === b.price) {
          placing.second = true;
          return;
        }
        placing = null;
        setTool(null);
        save(dr);
        return;
      }
      if (drag) {
        stop(e);
        if (drag.moved) update(drag.id, { points: drag.latest });
        drag = null;
      }
    };

    // The chart listens to mouse and touch events; keep them away while a drawing owns the gesture.
    const guard = (e: Event) => {
      if (swallow) stop(e);
    };
    const opts = { capture: true, passive: false } as const;
    el.addEventListener("pointerdown", onDown, opts);
    ["mousedown", "touchstart", "touchmove", "click", "dblclick"].forEach((t) => el.addEventListener(t, guard, opts));
    window.addEventListener("pointermove", onMove, opts);
    window.addEventListener("pointerup", onUp, opts);
    window.addEventListener("pointercancel", onUp, opts);
    return () => {
      el.removeEventListener("pointerdown", onDown, opts);
      ["mousedown", "touchstart", "touchmove", "click", "dblclick"].forEach((t) => el.removeEventListener(t, guard, opts));
      window.removeEventListener("pointermove", onMove, opts);
      window.removeEventListener("pointerup", onUp, opts);
      window.removeEventListener("pointercancel", onUp, opts);
    };
  }, [chart, container, save, update, setTool, putDraft]);

  // A new tool, symbol or timeframe drops the line being placed.
  useEffect(() => putDraft(null), [tool, symbol, timeframe, putDraft]);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.target instanceof HTMLInputElement || e.target instanceof HTMLTextAreaElement) return;
      const { selected: sel } = live.current;
      if (e.key === "Escape") {
        setTool(null);
        putDraft(null);
        setSelected(null);
      } else if ((e.key === "Delete" || e.key === "Backspace") && sel !== null) {
        e.preventDefault();
        remove(sel);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [remove, setTool, putDraft]);

  const handles = useCallback((id: number) => prim.current?.handles(id) ?? [], []);
  return {
    drawings,
    selected: drawings.find((d) => d.id === selected) ?? null,
    placing: draft,
    error,
    remove,
    recolor: (id: number, color: string) => update(id, { color }),
    deselect: () => setSelected(null),
    handles,
  };
}
