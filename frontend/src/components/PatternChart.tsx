import type { PatternExample } from "../api";
import { lean, PATTERN_COLOR } from "../chart/patterns";

const W = 320;
const H = 170;
const PAD = 8;

/** Small candle chart of one pattern, with the lines the app found in these bars. */
export default function PatternChart({ example: { bars, pattern: p }, label }: { example: PatternExample; label: string }) {
  const index = new Map(bars.map((b, i) => [b.time, i]));
  const points = [...p.outline, ...p.lines.flat()];
  const prices = [...bars.flatMap((b) => [b.high, b.low]), ...points.map((q) => q.price)];
  const min = Math.min(...prices);
  const span = Math.max(...prices) - min || 1;
  const step = (W - 2 * PAD) / bars.length;
  const x = (i: number) => PAD + (i + 0.5) * step;
  const y = (v: number) => H - PAD - ((v - min) / span) * (H - 2 * PAD);
  const path = (qs: { time: string; price: number }[]) =>
    qs.map((q) => `${x(index.get(q.time) ?? 0).toFixed(1)},${y(q.price).toFixed(1)}`).join(" ");
  const color = PATTERN_COLOR[lean(p)];
  const from = index.get(p.start) ?? 0;
  const to = index.get(p.end) ?? 0;
  const decided = p.decided ? index.get(p.decided) : undefined;
  return (
    <svg className="pattern-chart" viewBox={`0 0 ${W} ${H}`} role="img" aria-label={label}>
      {p.candle && <rect x={x(from) - step * 0.8} y={PAD / 2} width={(to - from + 1.6) * step} height={H - PAD} fill={color} opacity="0.15" />}
      {bars.map((b, i) => {
        const c = b.close >= b.open ? "#22c55e" : "#ef4444";
        const top = y(Math.max(b.open, b.close));
        return (
          <g key={b.time} stroke={c} fill={c}>
            <line x1={x(i)} x2={x(i)} y1={y(b.high)} y2={y(b.low)} strokeWidth="1" />
            <rect x={x(i) - step * 0.32} y={top} width={step * 0.64} height={Math.max(0.8, y(Math.min(b.open, b.close)) - top)} stroke="none" />
          </g>
        );
      })}
      {p.outline.length > 0 && <polyline points={path(p.outline)} fill="none" stroke={color} strokeWidth="2" strokeLinejoin="round" />}
      {p.lines.map((l, i) => (
        <polyline key={i} points={path(l)} fill="none" stroke="#e2e8f0" strokeWidth="1.8" strokeDasharray="5 3" />
      ))}
      {decided !== undefined && (
        <circle cx={x(decided)} cy={y(bars[decided].close)} r="4.5" fill="none" stroke="#60a5fa" strokeWidth="2" />
      )}
    </svg>
  );
}
