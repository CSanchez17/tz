"""Named chart patterns on OHLCV bars: found by fixed rules, never from a picture.

How it works
- Turning points: a high (low) counts once the price has moved SCALES x ATR away from it. Several scales, so that a
  pattern of three weeks and one of a year are both seen.
- Each rule looks at the last few turning points and compares heights and slopes relative to the size of the pattern.
  Bearish patterns are the bullish rules on mirrored prices (highs and lows swapped, sign changed).
- A pattern is known only from the bar that confirmed its last turning point; nothing uses later prices.
- Every pattern has two lines, `up` and `down`. The first daily close beyond one of them decides it: confirmed,
  failed, or, if it takes too long, expired.

Names, explanations and the drawn examples are in pattern_library.py. A test feeds every example to `find`.
Information only: nothing here changes the advice.
"""

from collections.abc import Callable
from dataclasses import dataclass, field, replace

import numpy as np
import pandas as pd

from app.core.indicators import atr

SCALES = (1.0, 1.5, 3.0, 5.0, 8.0)  # a turning point stands out by this many ATR
MIN_BARS = 30
POLE_BARS = 15  # a flag or pennant follows a move of at most this many bars
POLE_PATTERNS = ("bull_flag", "bear_flag", "bull_pennant", "bear_pennant")
CANDLE_WAIT = 5  # bars a candle pattern has to be confirmed
RESULT_BARS = 60  # bars a confirmed pattern has to reach its target
RECENT = 10  # a decided pattern stays "current" for this many bars
MAX_CURRENT = 3
MAX_CURRENT_CANDLES = 2

# Bullish rule -> name of the same shape upside down.
MIRROR = {
    "double_bottom": "double_top", "triple_bottom": "triple_top", "inverse_head_shoulders": "head_shoulders",
    "rounding_bottom": "rounding_top", "cup_handle": "inverse_cup_handle", "diamond_bottom": "diamond_top",
    "island_bottom": "island_top", "bull_flag": "bear_flag", "bull_pennant": "bear_pennant",
    "bullish_gartley": "bearish_gartley", "bullish_bat": "bearish_bat", "bullish_butterfly": "bearish_butterfly",
    "bullish_crab": "bearish_crab", "hammer": "shooting_star", "inverted_hammer": "hanging_man",
    "bullish_engulfing": "bearish_engulfing", "piercing_line": "dark_cloud_cover", "morning_star": "evening_star",
    "bullish_harami": "bearish_harami", "tweezer_bottom": "tweezer_top", "three_white_soldiers": "three_black_crows",
}
# Harmonic: AB as a share of XA, and AD as a share of XA (Fibonacci ratios), with the tolerance of each.
HARMONIC = {
    "bullish_gartley": ((0.568, 0.668), (0.736, 0.836)),
    "bullish_bat": ((0.342, 0.55), (0.846, 0.926)),
    "bullish_butterfly": ((0.736, 0.836), (1.20, 1.40)),
    "bullish_crab": ((0.342, 0.668), (1.55, 1.70)),
}


@dataclass(frozen=True)
class Line:
    i: int
    price: float
    slope: float = 0.0

    def at(self, t: int) -> float:
        return self.price + self.slope * (t - self.i)

    def flipped(self) -> "Line":
        return Line(self.i, -self.price, -self.slope)


Point = tuple[int, float]


@dataclass(frozen=True)
class Pivot:
    i: int
    price: float
    high: bool
    known: int  # bar that confirmed it


@dataclass(frozen=True)
class Find:
    id: str
    points: list[Point]  # outline, in time order
    up: Line
    down: Line
    bias: int  # 1 bullish, -1 bearish, 0 either way
    height: float | None  # added to the broken line = textbook target; None: no target
    known: int
    expires: int
    lines: list[tuple[Point, Point]] = field(default_factory=list)  # trend lines to draw
    # filled in by _decide
    status: str = "forming"  # forming | confirmed | failed | expired
    direction: int = 0  # of the close that decided it
    decided: int | None = None
    target: float | None = None
    result: str | None = None  # after a confirmation: target | stopped | open | none (time ran out)

    @property
    def start(self) -> int:
        return self.points[0][0]

    @property
    def end(self) -> int:
        return self.points[-1][0]


class _Bars:
    """Price arrays, optionally mirrored."""

    def __init__(self, df: pd.DataFrame):
        self.open, self.high, self.low, self.close = (df[c].to_numpy(float) for c in ("open", "high", "low", "close"))
        self.atr = atr(df).to_numpy(float)
        self.n = len(df)

    def mirrored(self) -> "_Bars":
        m = object.__new__(_Bars)
        m.open, m.high, m.low, m.close = -self.open, -self.low, -self.high, -self.close
        m.atr, m.n = self.atr, self.n
        return m

    def highest_before(self, i: int, bars: int) -> float:
        w = self.high[max(0, i - bars): i]
        return float(w.max()) if len(w) else -np.inf

    def lowest_before(self, i: int, bars: int) -> float:
        w = self.low[max(0, i - bars): i]
        return float(w.min()) if len(w) else np.inf


def pivots(b: _Bars, k: float) -> list[Pivot]:
    """Alternating highs and lows, each confirmed by a move of k ATR away from it."""
    out: list[Pivot] = []
    hi = lo = 0
    seek = 0  # 1: looking for a high, -1: for a low, 0: not known yet
    for i in range(1, b.n):
        gap = max(k * b.atr[i], 1e-9 * abs(b.close[i]))  # never 0, also without any trading
        if b.high[i] > b.high[hi]:
            hi = i
        if b.low[i] < b.low[lo]:
            lo = i
        if seek >= 0 and hi < i and b.high[hi] - b.low[i] >= gap:
            if hi:  # where the data starts is not a turning point
                out.append(Pivot(hi, float(b.high[hi]), True, i))
            seek, lo = -1, i
        elif seek <= 0 and lo < i and b.high[i] - b.low[lo] >= gap:
            if lo:
                out.append(Pivot(lo, float(b.low[lo]), False, i))
            seek, hi = 1, i
        elif seek == 1:
            lo = i
        elif seek == -1:
            hi = i
    return out


# --- bullish rules on turning points; `ps` ends with the newest one -----------------------------------------------


def _reversals(b: _Bars, ps: list[Pivot]) -> list[Find]:
    """Double and triple bottom, inverse head and shoulders, diamond bottom: they end with a low after a fall."""
    out: list[Find] = []
    last = ps[-1]
    if last.high:
        return out

    def add(id: str, used: list[Pivot], up: Line, down: float, height: float, lines=()) -> None:
        span = last.i - used[0].i
        out.append(Find(id, [(p.i, p.price) for p in used], up, Line(last.i, down), 1, height, last.known,
                        last.i + max(20, span), list(lines)))

    if len(ps) >= 4:
        h0, l1, h1, l2 = ps[-4:]
        h = h1.price - min(l1.price, l2.price)
        if h0.price > h1.price and abs(l1.price - l2.price) <= 0.15 * h and l2.i - l1.i >= 8:
            add("double_bottom", [h0, l1, h1, l2], Line(h1.i, h1.price), min(l1.price, l2.price), h,
                [((h1.i, h1.price), (l2.i, h1.price))])
    if len(ps) >= 6:
        h0, l1, h1, l2, h2, l3 = ps[-6:]
        top, bottom = max(h1.price, h2.price), min(l1.price, l2.price, l3.price)
        h = top - bottom
        lows = [l1.price, l2.price, l3.price]
        even = min(l2.i - l1.i, l3.i - l2.i) >= 0.25 * (l3.i - l1.i)
        if h0.price > top and even and max(lows) - bottom <= 0.2 * h and abs(h1.price - h2.price) <= 0.3 * h:
            add("triple_bottom", [h0, l1, h1, l2, h2, l3], Line(h1.i, top), bottom, h, [((h1.i, top), (l3.i, top))])

        neck = Line(h1.i, h1.price, (h2.price - h1.price) / (h2.i - h1.i))
        h = neck.at(l2.i) - l2.price
        left, right = l2.i - l1.i, l3.i - l2.i
        if (h0.price > h1.price and min(l1.price, l3.price) - l2.price >= 0.25 * h
                and abs(l1.price - l3.price) <= 0.3 * h and abs(h1.price - h2.price) <= 0.3 * h
                and neck.at(l1.i) - l1.price >= 0.25 * h and neck.at(l3.i) - l3.price >= 0.25 * h
                and 0.4 <= left / right <= 2.5):
            add("inverse_head_shoulders", [h0, l1, h1, l2, h2, l3], neck, l3.price, h,
                [((h1.i, h1.price), (l3.i, neck.at(l3.i)))])

        # Diamond: swings grow, then shrink. h0..l3 are its six corners.
        h = h1.price - l2.price
        if (h1.price - max(h0.price, h2.price) >= 0.15 * h and min(l1.price, l3.price) - l2.price >= 0.15 * h
                and b.highest_before(h0.i, last.i - h0.i) >= h1.price + 0.3 * h):
            up = Line(h1.i, h1.price, (h2.price - h1.price) / (h2.i - h1.i))
            down = Line(l2.i, l2.price, (l3.price - l2.price) / (l3.i - l2.i))
            cross = l3.i + (up.at(l3.i) - down.at(l3.i)) / (down.slope - up.slope)
            out.append(Find("diamond_bottom", [(p.i, p.price) for p in (h0, l1, h1, l2, h2, l3)], up, down, 1, h,
                            last.known, int(min(cross, last.i + last.i - h0.i)),
                            [((h1.i, h1.price), (l3.i, up.at(l3.i))), ((l2.i, l2.price), (l3.i, l3.price))]))
    return out


def _bowls(b: _Bars, ps: list[Pivot]) -> list[Find]:
    """Rounding bottom, and cup with handle: a round low between two highs at the same level."""
    if len(ps) < 3 or not ps[-1].high:
        return []
    h1, l, h2 = ps[-3:]
    span, h = h2.i - h1.i, min(h1.price, h2.price) - l.price
    rim = max(h1.price, h2.price)
    if span < 30 or h <= 0 or rim - min(h1.price, h2.price) > 0.2 * h:
        return []
    y = b.close[h1.i: h2.i + 1]
    x = np.linspace(-1, 1, len(y))
    a, m, c = np.polyfit(x, y, 2)
    fit = a * x * x + m * x + c
    if a <= 0 or abs(m / (2 * a)) > 0.35 or 1 - ((y - fit) ** 2).sum() / ((y - y.mean()) ** 2).sum() < 0.8:
        return []
    if b.highest_before(h1.i, span) >= h1.price + 0.3 * h:
        id = "rounding_bottom"
    elif b.lowest_before(h1.i, span) <= h1.price - h:
        id = "cup_handle"
    else:
        return []
    curve = [(h1.i + round((u + 1) / 2 * span), float(a * u * u + m * u + c)) for u in np.linspace(-1, 1, 13)[1:-1]]
    points = [(h1.i, h1.price), *curve, (h2.i, h2.price)]
    return [Find(id, points, Line(h1.i, rim), Line(h2.i, h2.price - 0.5 * h), 1, h, h2.known, h2.i + max(20, span),
                 [((h1.i, rim), (h2.i, rim))])]


def _harmonics(ps: list[Pivot]) -> list[Find]:
    if len(ps) < 5 or ps[-1].high:
        return []
    x, a, p, c, d = ps[-5:]
    xa, ab = a.price - x.price, a.price - p.price
    if xa <= 0 or ab <= 0 or c.price > a.price or not 0.332 <= (c.price - p.price) / ab <= 0.936:
        return []
    for id, ((ab_lo, ab_hi), (ad_lo, ad_hi)) in HARMONIC.items():
        if ab_lo <= ab / xa <= ab_hi and ad_lo <= (a.price - d.price) / xa <= ad_hi:
            return [Find(id, [(q.i, q.price) for q in (x, a, p, c, d)], Line(p.i, p.price), Line(d.i, d.price), 1,
                         c.price - p.price, d.known, d.i + max(20, d.i - x.i))]
    return []


# --- patterns between two trend lines; these see both directions at once -------------------------------------------


def _edge(ps: list[Pivot], side: int, tol: float, span: int) -> tuple[Line, list[Pivot]] | None:
    """The line along the highs (side 1) or lows (side -1) that most of them touch and none clearly crosses."""
    best: tuple[Line, list[Pivot]] | None = None
    for n, a in enumerate(ps):
        for z in ps[n + 1:]:
            if z.i - a.i < 0.4 * span:
                continue
            line = Line(a.i, a.price, (z.price - a.price) / (z.i - a.i))
            gaps = [side * (p.price - line.at(p.i)) for p in ps]
            if max(gaps) > tol / 3:
                continue
            touches = [p for p, g in zip(ps, gaps, strict=True) if g >= -tol]
            if best is None or len(touches) > len(best[1]):
                best = line, touches
    return best


def _between_lines(b: _Bars, ps: list[Pivot], count: int) -> list[Find]:
    """Triangles, wedges, channels, rectangle, broadening; flags and pennants if they follow a steep move."""
    if len(ps) < count:
        return []
    used = ps[-count:]
    first, last = used[0], used[-1]
    span = last.i - first.i
    if span < 8:
        return []
    highs, lows = [p for p in used if p.high], [p for p in used if not p.high]
    tol = 0.12 * (max(p.price for p in highs) - min(p.price for p in lows))
    upper, lower = _edge(highs, 1, tol, span), _edge(lows, -1, tol, span)
    if not upper or not lower:
        return []
    (up, tops), (down, bottoms) = upper, lower
    touches = len(tops) + len(bottoms)
    if first not in tops + bottoms or last not in tops + bottoms:
        return []
    w0, w1 = up.at(first.i) - down.at(first.i), up.at(last.i) - down.at(last.i)
    if w0 <= 0 or w1 <= 0:
        return []
    wide = max(w0, w1)
    t = np.arange(first.i, last.i + 1)
    c = b.close[first.i: last.i + 1]
    if (c > up.at(0) + up.slope * t + 0.1 * wide).any() or (c < down.at(0) + down.slope * t - 0.1 * wide).any():
        return []

    su, sd = up.slope * span / wide, down.slope * span / wide  # rise of each line over the pattern, in its widths
    narrow, widen = w1 <= 0.7 * w0, w1 >= 1.4 * w0
    expires = last.i + max(10, span)
    if narrow:  # the lines meet: no pattern is left shortly before that
        expires = min(expires, int(last.i + 0.85 * w1 / (down.slope - up.slope)))
    lines = [((first.i, up.at(first.i)), (last.i, up.at(last.i))), ((first.i, down.at(first.i)), (last.i, down.at(last.i)))]

    def found(id: str, bias: int, height: float) -> list[Find]:
        return [Find(id, [(p.i, p.price) for p in used], up, down, bias, height, last.known, expires, lines)]

    if span <= 35 and not widen:
        s = 1 if first.high else -1  # a pole up ends in a high, a pole down in a low
        before = b.lowest_before(first.i, POLE_BARS) if s > 0 else b.highest_before(first.i, POLE_BARS)
        pole = s * (first.price - before)
        calm = b.atr[max(0, first.i - POLE_BARS)]
        if np.isfinite(pole) and pole >= 5 * calm and w0 <= 0.6 * pole:
            if narrow:
                return found("bull_pennant" if s > 0 else "bear_pennant", s, pole)
            if s * su <= 0.3 and s * sd <= 0.3:  # sideways or against the pole
                return found("bull_flag" if s > 0 else "bear_flag", s, pole)
    if touches < 5:
        return []  # two highs and two lows are too few without a pole
    flat = 0.2
    if narrow:
        if abs(su) <= flat and sd > flat:
            return found("ascending_triangle", 1, w0)
        if abs(sd) <= flat and su < -flat:
            return found("descending_triangle", -1, w0)
        if su < -flat and sd > flat:
            return found("symmetrical_triangle", 0, w0)
        if su > flat and sd > flat:
            return found("rising_wedge", -1, w0)
        if su < -flat and sd < -flat:
            return found("falling_wedge", 1, w0)
        return []
    if widen:
        return found("broadening", 0, w1) if su > 0 > sd else []
    if abs(su) <= flat and abs(sd) <= flat:
        return found("rectangle", 0, (w0 + w1) / 2)
    if su > flat and sd > flat:
        return found("channel_up", 0, (w0 + w1) / 2)
    if su < -flat and sd < -flat:
        return found("channel_down", 0, (w0 + w1) / 2)
    return []


# --- gaps and candles ----------------------------------------------------------------------------------------------


def _islands(b: _Bars) -> list[Find]:
    """Gap down, a few bars alone, gap up."""
    out = []
    gap = 0.3 * b.atr
    downs = np.flatnonzero(b.low[:-1] - b.high[1:] > gap[1:]) + 1
    ups = np.flatnonzero(b.low[1:] - b.high[:-1] > gap[1:]) + 1
    for j in ups:
        starts = downs[(downs < j) & (downs >= j - 15)]
        if not len(starts):
            continue
        i = int(starts[-1])
        top, bottom = b.high[i:j].max(), b.low[i:j].min()
        if b.low[j] > top and b.highest_before(i, 20) - bottom >= 4 * b.atr[i]:
            out.append(Find("island_bottom", [(i - 1, float(b.low[i - 1])), (i, float(b.high[i])),
                                              (i + int(b.low[i:j].argmin()), float(bottom)),
                                              (int(j) - 1, float(b.high[j - 1])), (int(j), float(b.low[j]))],
                            Line(int(j), float(b.high[j])), Line(int(j), float(top)), 1, float(b.high[j] - bottom),
                            int(j), int(j) + 20))
    return out


def _candles(b: _Bars, neutral: bool) -> list[Find]:
    """Patterns of one to three candles. All but the doji need a move into them that they could turn."""
    o, h, l, c = b.open, b.high, b.low, b.close
    body, size = np.abs(c - o), np.maximum(h - l, 1e-12)
    upper, lower = h - np.maximum(o, c), np.minimum(o, c) - l
    usual = pd.Series(body).rolling(14, min_periods=5).mean().shift().to_numpy()
    green, red = c > o, c < o
    long = body > 1.2 * usual
    small = body < 0.6 * usual

    def back(x: np.ndarray, k: int) -> np.ndarray:
        """x, k bars earlier."""
        r = np.full(len(x), False if x.dtype == bool else np.nan, dtype=x.dtype if x.dtype == bool else float)
        r[k:] = x[: len(x) - k]
        return r

    def fell(k: int) -> np.ndarray:
        """The close before a pattern of k candles is at least 1.5 ATR below the close five bars earlier."""
        return back(c, k + 5) - back(c, k) >= 1.5 * b.atr

    tall = size >= 0.7 * b.atr
    if neutral:
        return [_candle("doji", b, int(i), 1, 0) for i in np.flatnonzero((body <= 0.07 * size) & (size >= 0.9 * b.atr))]
    o1, c1, h1, l1, b1 = back(o, 1), back(c, 1), back(h, 1), back(l, 1), back(body, 1)
    o2, c2, b2 = back(o, 2), back(c, 2), back(body, 2)
    rules: dict[str, tuple[int, np.ndarray]] = {
        "hammer": (1, fell(1) & tall & (lower >= 2 * body) & (lower >= 0.6 * size) & (upper <= 0.12 * size)
                   & (body > 0.07 * size)),
        "inverted_hammer": (1, fell(1) & tall & (upper >= 2 * body) & (upper >= 0.6 * size) & (lower <= 0.12 * size)
                            & (body > 0.07 * size)),
        "bullish_engulfing": (2, fell(1) & back(red, 1) & green & long & (o <= c1) & (c > o1) & (body > 1.1 * b1)
                              & (b1 > 0.2 * back(usual, 1))),
        "piercing_line": (2, fell(1) & back(red & long, 1) & green & (o <= c1) & (c > (o1 + c1) / 2) & (c < o1)),
        "bullish_harami": (2, fell(1) & back(red & long, 1) & green & (o >= c1) & (c <= o1) & (body <= 0.5 * b1)
                           & (body > 0.07 * size)),
        "tweezer_bottom": (2, fell(1) & back(red, 1) & green & tall & (np.abs(l - l1) <= 0.05 * b.atr)
                           & (body > 0.5 * usual) & (b1 > 0.5 * usual)),
        "morning_star": (3, fell(2) & back(red & long, 2) & back(small, 1) & green & long
                         & (np.maximum(o1, c1) <= c2 + 0.3 * b2) & (c > (o2 + c2) / 2)),
        "three_white_soldiers": (3, fell(3) & green & back(green, 1) & back(green, 2) & (c > c1) & (c1 > c2)
                                 & (body > 0.8 * usual) & back(body > 0.8 * usual, 1) & back(body > 0.8 * usual, 2)
                                 & (upper <= 0.4 * body) & back(upper <= 0.4 * body, 1)),
    }
    return [_candle(id, b, int(i), bars, 1) for id, (bars, hit) in rules.items() for i in np.flatnonzero(hit)]


def _candle(id: str, b: _Bars, i: int, bars: int, bias: int) -> Find:
    a = i - bars + 1
    top, bottom = float(b.high[a: i + 1].max()), float(b.low[a: i + 1].min())
    return Find(id, [(a, bottom), (i, bottom)], Line(i, top), Line(i, bottom), bias, None, i, i + CANDLE_WAIT)


# --- putting it together -------------------------------------------------------------------------------------------


def _mirror(f: Find) -> Find:
    return replace(f, id=MIRROR.get(f.id, f.id), points=[(i, -p) for i, p in f.points], up=f.down.flipped(),
                   down=f.up.flipped(), bias=-f.bias, lines=[((a, -p), (c, -q)) for (a, p), (c, q) in f.lines])


def _decide(b: _Bars, f: Find) -> Find | None:
    """Follow the closes after the last turning point. None: it was already over before anybody could know it."""
    stop = min(f.expires, b.n - 1)
    for t in range(f.end + 1, stop + 1):
        d = 1 if b.close[t] > f.up.at(t) else -1 if b.close[t] < f.down.at(t) else 0
        if not d:
            continue
        if t < f.known:  # decided before the last turning point was certain
            if f.bias and d != f.bias:
                return None
            t = f.known
            if t >= b.n or (b.close[t] - (f.up if d > 0 else f.down).at(t)) * d <= 0:
                return None
        if f.bias and d != f.bias:
            return replace(f, status="failed", direction=d, decided=t)
        broken, other = (f.up, f.down) if d > 0 else (f.down, f.up)
        target = None if f.height is None else broken.at(t) + d * f.height
        result = _result(b, t, d, target, other.at(t))
        return replace(f, status="confirmed", direction=d, decided=t, target=target, result=result)
    return replace(f, status="forming" if f.expires >= b.n - 1 else "expired")


def _result(b: _Bars, t: int, d: int, target: float | None, cancel: float) -> str | None:
    if target is None:
        return None
    for i in range(t + 1, min(t + RESULT_BARS, b.n - 1) + 1):
        if (b.high[i] >= target) if d > 0 else (b.low[i] <= target):
            return "target"
        if (b.close[i] - cancel) * d < 0:
            return "stopped"
    return "open" if t + RESULT_BARS >= b.n else "none"


def _overlap(a: Find, c: Find) -> float:
    """Shared bars as a share of the shorter one."""
    shared = min(a.end, c.end) - max(a.start, c.start)
    return shared / max(1, min(a.end - a.start, c.end - c.start))


def _unique(finds: list[Find]) -> list[Find]:
    """The same pattern seen at two scales, or again at its next turning point, counts once: the first one.
    Exceptions: while it is open, its newest outline replaces the older one, and after a failure a new one can form."""
    out: list[Find] = []
    for f in sorted(finds, key=lambda f: (f.known, f.start)):
        same = [g for g in out[-60:] if g.id == f.id and _overlap(f, g) > 0.5]
        if f.status == "forming" and any(g.status == "forming" for g in same):
            out = [g for g in out if g not in same or g.status != "forming"]
            same = [g for g in same if g.status != "forming"]
        if all(g.status == "failed" and g.decided is not None and g.decided < f.known for g in same):
            out.append(f)
    return out


def find(df: pd.DataFrame, candles: bool = True) -> list[Find]:
    """Every pattern in the bars, oldest first, with what became of it."""
    if len(df) < MIN_BARS:
        return []
    b = _Bars(df)
    m = b.mirrored()
    shapes: list[Find] = []

    def both(rule: Callable[[_Bars, list[Pivot]], list[Find]], ps: list[Pivot], mps: list[Pivot]) -> None:
        shapes.extend(rule(b, ps))
        shapes.extend(_mirror(f) for f in rule(m, mps))

    for k in SCALES:
        ps = pivots(b, k)
        mps = [Pivot(p.i, -p.price, not p.high, p.known) for p in ps]
        for j in range(3, len(ps) + 1):
            w, mw = ps[max(0, j - 7): j], mps[max(0, j - 7): j]
            both(_reversals, w, mw)
            both(_bowls, w, mw)
            both(lambda _, x: _harmonics(x), w, mw)
            # the longest window wins, but a flag or pennant inside it says more
            lined = [f for count in (7, 6, 5, 4) for f in _between_lines(b, w, count)]
            shapes.extend(sorted(lined, key=lambda f: f.id not in POLE_PATTERNS)[:1])
    shapes += _islands(b) + [_mirror(f) for f in _islands(m)]
    out = _unique([d for f in shapes if (d := _decide(b, f))])
    if candles:
        small = _candles(b, False) + [_mirror(f) for f in _candles(m, False)] + _candles(b, True)
        seen: dict[str, int] = {}  # id -> last bar; four green candles are one pattern, not two
        for f in sorted(small, key=lambda f: f.end):
            if f.start > seen.get(f.id, -1) and (d := _decide(b, f)):
                out.append(d)
                seen[f.id] = f.end
    return sorted(out, key=lambda f: f.known)


def is_candle(f: Find) -> bool:
    return f.height is None


def current(finds: list[Find], n: int, shortest: int = 0, longest: int | None = None) -> list[Find]:
    """What matters on the last bar: patterns still open or decided in the last bars, the newest first.
    Of two that cover the same bars, the one that is still open and more specific stays. `shortest` and `longest`
    limit the length in bars; with `longest` the pattern must also have started within that many bars."""
    live = [f for f in finds if (f.status == "forming" or (f.decided is not None and n - 1 - f.decided <= RECENT))
            and f.end - f.start >= shortest and (longest is None or n - 1 - f.start <= longest)]
    out: list[Find] = []
    for f in sorted((f for f in live if not is_candle(f)), key=lambda f: (f.status != "forming", f.id not in POLE_PATTERNS, -len(f.points), -f.known)):
        if len(out) < MAX_CURRENT and not any(_overlap(f, g) > 0.7 for g in out):
            out.append(f)
    small = [f for f in live if is_candle(f) and n - 1 - f.end <= CANDLE_WAIT]
    return sorted(out, key=lambda f: -f.known) + sorted(small, key=lambda f: -f.known)[:MAX_CURRENT_CANDLES]
