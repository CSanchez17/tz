import type {
  IChartApi,
  IPrimitivePaneView,
  ISeriesApi,
  ISeriesPrimitive,
  ISeriesPrimitiveAxisView,
  Logical,
  PrimitiveHoveredItem,
  SeriesAttachedParameter,
  SeriesType,
  Time,
} from "lightweight-charts";
import type { CanvasRenderingTarget2D } from "fancy-canvas";
import type { DrawPoint, Drawing } from "../api";

export const DRAW_COLORS = ["#38bdf8", "#facc15", "#f472b6", "#4ade80", "#f87171", "#e2e8f0"];

/** Maps UTC bar times to fractional bar indexes and back; extrapolates with the average spacing outside the data. */
export class TimeIndex {
  constructor(private readonly times: number[]) {}

  get empty() {
    return this.times.length === 0;
  }

  private spacing(fromEnd: boolean) {
    const t = this.times;
    const n = Math.min(50, t.length - 1);
    if (n < 1) return 86400;
    return fromEnd ? (t[t.length - 1] - t[t.length - 1 - n]) / n : (t[n] - t[0]) / n;
  }

  toLogical(time: number): number {
    const t = this.times;
    const last = t.length - 1;
    if (time >= t[last]) return last + (time - t[last]) / this.spacing(true);
    if (time <= t[0]) return (time - t[0]) / this.spacing(false);
    let lo = 0;
    let hi = last;
    while (hi - lo > 1) {
      const mid = (lo + hi) >> 1;
      if (t[mid] <= time) lo = mid;
      else hi = mid;
    }
    return lo + (time - t[lo]) / (t[hi] - t[lo]);
  }

  /** Time of a bar index; whole indexes outside the data land on the extrapolated grid. */
  toTime(logical: number): number {
    const t = this.times;
    const last = t.length - 1;
    if (logical >= last) return Math.round(t[last] + (logical - last) * this.spacing(true));
    if (logical <= 0) return Math.round(t[0] + logical * this.spacing(false));
    const i = Math.floor(logical);
    return Math.round(t[i] + (logical - i) * (t[i + 1] - t[i]));
  }
}

export interface Hit {
  id: number;
  handle: number | null; // index of the anchor point under the pointer, null for the line body
}

interface State {
  drawings: Drawing[];
  draft: Drawing | null; // being placed, not saved yet
  selected: number | null;
  fx: number; // native -> shown currency
  index: TimeIndex;
}

type Seg = { x1: number; y1: number; x2: number; y2: number };

const distToSeg = (px: number, py: number, s: Seg) => {
  const dx = s.x2 - s.x1;
  const dy = s.y2 - s.y1;
  const len = dx * dx + dy * dy;
  const k = len === 0 ? 0 : Math.max(0, Math.min(1, ((px - s.x1) * dx + (py - s.y1) * dy) / len));
  return Math.hypot(px - (s.x1 + k * dx), py - (s.y1 + k * dy));
};

/** Draws the user's lines on the price pane and labels horizontal levels on the price axis. */
export class DrawingsPrimitive implements ISeriesPrimitive<Time> {
  private chart: IChartApi | null = null;
  private series: ISeriesApi<SeriesType> | null = null;
  private requestUpdate: (() => void) | null = null;
  private state: State = { drawings: [], draft: null, selected: null, fx: 1, index: new TimeIndex([]) };
  private axisViews: ISeriesPrimitiveAxisView[] = [];
  private readonly views: IPrimitivePaneView[] = [
    { zOrder: () => "top", renderer: () => ({ draw: (target: CanvasRenderingTarget2D) => this.draw(target) }) },
  ];

  attached(p: SeriesAttachedParameter<Time>) {
    this.chart = p.chart as IChartApi;
    this.series = p.series;
    this.requestUpdate = p.requestUpdate;
  }

  detached() {
    this.chart = this.series = this.requestUpdate = null;
  }

  set(next: Partial<State>) {
    this.state = { ...this.state, ...next };
    this.updateAllViews();
    this.requestUpdate?.();
  }

  paneViews() {
    return this.views;
  }

  priceAxisViews() {
    return this.axisViews;
  }

  updateAllViews() {
    const fmt = this.series?.priceFormatter();
    this.axisViews = this.all()
      .filter((d) => d.kind === "hline" || d.kind === "ray")
      .map((d) => {
        const price = d.points[0].price * this.state.fx;
        return {
          coordinate: () => this.y(price) ?? -100,
          text: () => fmt?.format(price) ?? price.toFixed(2),
          textColor: () => "#0b111c",
          backColor: () => d.color,
        };
      });
  }

  private all() {
    return this.state.draft ? [...this.state.drawings, this.state.draft] : this.state.drawings;
  }

  // Coordinates in CSS pixels inside the price pane.
  x(time: number): number | null {
    if (!this.chart || this.state.index.empty) return null;
    return this.chart.timeScale().logicalToCoordinate(this.state.index.toLogical(time) as Logical);
  }

  y(shownPrice: number): number | null {
    return this.series?.priceToCoordinate(shownPrice) ?? null;
  }

  /** Point under a pane coordinate, snapped to the nearest bar, price in the native currency. */
  pointAt(x: number, y: number): DrawPoint | null {
    if (!this.chart || !this.series || this.state.index.empty) return null;
    const logical = this.chart.timeScale().coordinateToLogical(x);
    const price = this.series.coordinateToPrice(y);
    if (logical === null || price === null) return null;
    return { time: this.state.index.toTime(Math.round(logical)), price: price / this.state.fx };
  }

  /** Moves points by whole bars and a price step (native currency). */
  shift(points: DrawPoint[], bars: number, dPrice: number): DrawPoint[] {
    const idx = this.state.index;
    return points.map((p) => ({
      time: bars ? idx.toTime(Math.round(idx.toLogical(p.time)) + bars) : p.time,
      price: Math.max(1e-9, p.price + dPrice),
    }));
  }

  barsBetween(x1: number, x2: number): number {
    const ts = this.chart?.timeScale();
    const a = ts?.coordinateToLogical(x1);
    const b = ts?.coordinateToLogical(x2);
    return a == null || b == null ? 0 : Math.round(b) - Math.round(a);
  }

  private geometry(d: Drawing, width: number, height: number): { seg: Seg; handles: [number, number][] } | null {
    const fx = this.state.fx;
    const [p, q] = d.points;
    const px = this.x(p.time);
    const py = this.y(p.price * fx);
    switch (d.kind) {
      case "hline":
        if (py === null) return null;
        return { seg: { x1: 0, y1: py, x2: width, y2: py }, handles: [[Math.min(Math.max(px ?? width / 2, 16), width - 16), py]] };
      case "ray":
        if (px === null || py === null) return null;
        return { seg: { x1: px, y1: py, x2: Math.max(px, width), y2: py }, handles: [[px, py]] };
      case "vline":
        if (px === null) return null;
        return { seg: { x1: px, y1: 0, x2: px, y2: height }, handles: [[px, Math.min(Math.max(py ?? height / 2, 16), height - 16)]] };
      case "trend": {
        const qx = this.x(q.time);
        const qy = this.y(q.price * fx);
        if (px === null || py === null || qx === null || qy === null) return null;
        return { seg: { x1: px, y1: py, x2: qx, y2: qy }, handles: [[px, py], [qx, qy]] };
      }
    }
  }

  private size() {
    const width = this.chart?.timeScale().width() ?? 0;
    const height = this.chart?.panes()[0]?.getHeight() ?? 0;
    return { width, height };
  }

  /** Topmost drawing within `tol` pixels; anchor points of the selected drawing win over line bodies. */
  find(x: number, y: number, tol: number): Hit | null {
    const { width, height } = this.size();
    const list = this.state.drawings;
    const sel = list.find((d) => d.id === this.state.selected);
    if (sel) {
      const g = this.geometry(sel, width, height);
      const h = g?.handles.findIndex(([hx, hy]) => Math.hypot(x - hx, y - hy) <= tol + 4) ?? -1;
      if (h >= 0) return { id: sel.id, handle: sel.kind === "trend" ? h : null };
    }
    for (let i = list.length - 1; i >= 0; i--) {
      const g = this.geometry(list[i], width, height);
      if (g && distToSeg(x, y, g.seg) <= tol) return { id: list[i].id, handle: null };
    }
    return null;
  }

  /** Lets the chart show a move cursor over lines (mouse only). */
  hitTest(x: number, y: number): PrimitiveHoveredItem | null {
    const hit = this.find(x, y, 6);
    if (!hit) return null;
    return { externalId: `drawing-${hit.id}`, zOrder: "top", cursorStyle: hit.handle === null ? "move" : "grab" };
  }

  /** Pane coordinates of a drawing's anchor points (used by tests and the touch toolbar). */
  handles(id: number): [number, number][] {
    const d = this.all().find((x) => x.id === id);
    const { width, height } = this.size();
    return d ? (this.geometry(d, width, height)?.handles ?? []) : [];
  }

  private draw(target: CanvasRenderingTarget2D) {
    target.useMediaCoordinateSpace(({ context: ctx, mediaSize }) => {
      for (const d of this.all()) {
        const g = this.geometry(d, mediaSize.width, mediaSize.height);
        if (!g) continue;
        const selected = d.id === this.state.selected || d === this.state.draft;
        ctx.strokeStyle = d.color;
        ctx.lineWidth = selected ? 2.5 : 1.5;
        ctx.setLineDash(d === this.state.draft ? [6, 4] : []);
        ctx.beginPath();
        ctx.moveTo(g.seg.x1, g.seg.y1);
        ctx.lineTo(g.seg.x2, g.seg.y2);
        ctx.stroke();
        if (!selected) continue;
        ctx.setLineDash([]);
        for (const [hx, hy] of g.handles) {
          ctx.beginPath();
          ctx.arc(hx, hy, 5, 0, Math.PI * 2);
          ctx.fillStyle = "#0f1623";
          ctx.fill();
          ctx.lineWidth = 2;
          ctx.stroke();
        }
      }
      ctx.setLineDash([]);
    });
  }
}
