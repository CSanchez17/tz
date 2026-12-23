"""The pattern library: one entry per pattern that patterns.py finds, with a drawn example.

The examples are price bars, not pictures. The screen draws them with the lines that `patterns.find` returns for them,
so what the user sees is what the app looks for. test_patterns.py checks that every example is recognised.
"""

from dataclasses import dataclass
from functools import cache

import numpy as np
import pandas as pd

from app.core.patterns import MIRROR, Find, find
from app.core.pattern_stats import STATS

GROUPS = {
    "reversal": "Reversal: the trend may turn",
    "continuation": "Continuation: a pause in a trend",
    "range": "Between two lines: triangles, wedges, channels",
    "harmonic": "Harmonic: turning points at Fibonacci ratios",
    "candle": "Candles: one to three bars",
}


@dataclass(frozen=True)
class Entry:
    id: str
    name: str
    group: str
    bias: int  # 1 bullish, -1 bearish, 0 either way
    looks: str
    confirm: str
    cancel: str
    also: str = ""


ENTRIES = [
    # reversal
    Entry("double_bottom", "W (double bottom)", "reversal", 1,
          "After a fall, two lows at about the same price with a rebound between them.",
          "Close above the high in the middle.", "Close below the lower of the two lows."),
    Entry("double_top", "M (double top)", "reversal", -1,
          "After a rise, two highs at about the same price with a dip between them.",
          "Close below the low in the middle.", "Close above the higher of the two highs."),
    Entry("triple_bottom", "Triple bottom", "reversal", 1,
          "After a fall, three lows at about the same price.",
          "Close above the highs between them.", "Close below the lowest low."),
    Entry("triple_top", "Triple top", "reversal", -1,
          "After a rise, three highs at about the same price.",
          "Close below the lows between them.", "Close above the highest high."),
    Entry("head_shoulders", "Head and shoulders", "reversal", -1,
          "Three highs after a rise: the middle one (head) is the highest, the outer two (shoulders) are similar.",
          "Close below the line through the two lows (neckline).", "Close above the right shoulder."),
    Entry("inverse_head_shoulders", "Inverse head and shoulders", "reversal", 1,
          "Three lows after a fall: the middle one (head) is the lowest, the outer two (shoulders) are similar.",
          "Close above the line through the two highs (neckline).", "Close below the right shoulder."),
    Entry("rounding_bottom", "Rounding bottom", "reversal", 1,
          "After a fall, the price turns slowly, like a bowl.",
          "Close above the rim of the bowl.", "Close below the middle of the bowl.", "saucer"),
    Entry("rounding_top", "Rounding top", "reversal", -1,
          "After a rise, the price turns slowly, like a dome.",
          "Close below the edge of the dome.", "Close above the middle of the dome."),
    Entry("diamond_bottom", "Diamond bottom", "reversal", 1,
          "After a fall, the swings first get wider, then narrower.",
          "Close above the falling line on the right.", "Close below the rising line on the right."),
    Entry("diamond_top", "Diamond top", "reversal", -1,
          "After a rise, the swings first get wider, then narrower.",
          "Close below the rising line on the right.", "Close above the falling line on the right."),
    Entry("island_bottom", "Island bottom", "reversal", 1,
          "After a fall, a gap down and later a gap up leave a few candles alone. Not possible in crypto, which has no gaps.",
          "Close above the candle after the second gap.", "Close back inside the island."),
    Entry("island_top", "Island top", "reversal", -1,
          "After a rise, a gap up and later a gap down leave a few candles alone. Not possible in crypto, which has no gaps.",
          "Close below the candle after the second gap.", "Close back inside the island."),
    # continuation
    Entry("bull_flag", "Bull flag", "continuation", 1,
          "A steep rise (the pole), then a short, small channel sideways or down.",
          "Close above the upper line.", "Close below the lower line."),
    Entry("bear_flag", "Bear flag", "continuation", -1,
          "A steep fall (the pole), then a short, small channel sideways or up.",
          "Close below the lower line.", "Close above the upper line."),
    Entry("bull_pennant", "Bull pennant", "continuation", 1,
          "A steep rise (the pole), then a short, small triangle.",
          "Close above the upper line.", "Close below the lower line."),
    Entry("bear_pennant", "Bear pennant", "continuation", -1,
          "A steep fall (the pole), then a short, small triangle.",
          "Close below the lower line.", "Close above the upper line."),
    Entry("cup_handle", "Cup with handle", "continuation", 1,
          "In a rise, a round low (the cup), then a small dip at its right edge (the handle).",
          "Close above the rim of the cup.", "The handle falls below the middle of the cup."),
    Entry("inverse_cup_handle", "Inverse cup with handle", "continuation", -1,
          "In a fall, a round high (the cup), then a small rebound at its right edge (the handle).",
          "Close below the rim of the cup.", "The handle rises above the middle of the cup."),
    # two lines
    Entry("ascending_triangle", "Ascending triangle", "range", 1,
          "Highs at the same price, rising lows.", "Close above the flat upper line.", "Close below the rising line."),
    Entry("descending_triangle", "Descending triangle", "range", -1,
          "Lows at the same price, falling highs.", "Close below the flat lower line.", "Close above the falling line."),
    Entry("symmetrical_triangle", "Symmetrical triangle", "range", 0,
          "Falling highs and rising lows: the price gets squeezed.",
          "The first close outside the lines gives the direction.", "No close outside before the lines meet."),
    Entry("rising_wedge", "Rising wedge", "range", -1,
          "Both lines rise, but they come closer together: the rise is losing strength.",
          "Close below the lower line.", "Close above the upper line."),
    Entry("falling_wedge", "Falling wedge", "range", 1,
          "Both lines fall, but they come closer together: the fall is losing strength.",
          "Close above the upper line.", "Close below the lower line."),
    Entry("rectangle", "Rectangle", "range", 0,
          "The price moves sideways between two flat lines.",
          "The first close outside the lines gives the direction.", "No close outside for a long time.", "trading range"),
    Entry("channel_up", "Rising channel", "range", 0,
          "The price rises between two parallel lines.",
          "Close above the upper line: faster rise. Close below the lower line: the rise is broken.",
          "No close outside for a long time."),
    Entry("channel_down", "Falling channel", "range", 0,
          "The price falls between two parallel lines.",
          "Close above the upper line: the fall is broken. Close below the lower line: faster fall.",
          "No close outside for a long time."),
    Entry("broadening", "Broadening formation", "range", 0,
          "Higher highs and lower lows: the swings get wider.",
          "The first close outside the lines gives the direction.", "No close outside for a long time.", "megaphone"),
    # harmonic
    *(Entry(f"{side}_{id}", f"{side.capitalize()} {id.capitalize()}", "harmonic", bias,
            f"Five turning points X, A, B, C, D. B takes back {ab} of the move from X to A, and D {ad} of it.",
            f"Close {'above' if bias > 0 else 'below'} point B.", f"Close {'below' if bias > 0 else 'above'} point D.")
      for id, ab, ad in (("gartley", "about 62%", "about 79%"), ("bat", "38 to 50%", "about 89%"),
                         ("butterfly", "about 79%", "127 to 141%"), ("crab", "38 to 62%", "about 162%"))
      for side, bias in (("bullish", 1), ("bearish", -1))),
    # candles
    *(Entry(id, name, "candle", bias, looks,
            f"Close {'above the high' if bias > 0 else 'below the low'} of the pattern within 5 candles.",
            f"Close {'below the low' if bias > 0 else 'above the high'} of the pattern.", also)
      for id, name, bias, looks, also in (
          ("hammer", "Hammer", 1, "After a fall, a small body at the top and a long lower wick.", ""),
          ("shooting_star", "Shooting star", -1, "After a rise, a small body at the bottom and a long upper wick.", ""),
          ("inverted_hammer", "Inverted hammer", 1, "After a fall, a small body at the bottom and a long upper wick.", ""),
          ("hanging_man", "Hanging man", -1, "After a rise, a small body at the top and a long lower wick.", ""),
          ("bullish_engulfing", "Bullish engulfing", 1,
           "After a fall, a big green body covers the red body before it.", ""),
          ("bearish_engulfing", "Bearish engulfing", -1,
           "After a rise, a big red body covers the green body before it.", ""),
          ("piercing_line", "Piercing line", 1,
           "After a fall, a green candle closes in the upper half of the big red one before it.", ""),
          ("dark_cloud_cover", "Dark cloud cover", -1,
           "After a rise, a red candle closes in the lower half of the big green one before it.", ""),
          ("bullish_harami", "Bullish harami", 1, "After a fall, a small green body inside the big red one before it.", ""),
          ("bearish_harami", "Bearish harami", -1, "After a rise, a small red body inside the big green one before it.", ""),
          ("morning_star", "Morning star", 1, "After a fall: a big red candle, a small one, a big green one.", ""),
          ("evening_star", "Evening star", -1, "After a rise: a big green candle, a small one, a big red one.", ""),
          ("tweezer_bottom", "Tweezer bottom", 1, "After a fall, a red and a green candle with the same low.", ""),
          ("tweezer_top", "Tweezer top", -1, "After a rise, a green and a red candle with the same high.", ""),
          ("three_white_soldiers", "Three white soldiers", 1,
           "After a fall, three green candles in a row, each closing higher.", ""),
          ("three_black_crows", "Three black crows", -1,
           "After a rise, three red candles in a row, each closing lower.", ""),
      )),
    Entry("doji", "Doji", "candle", 0, "Open and close at almost the same price: buyers and sellers are equally strong.",
          "The first close beyond the high or low of the candle gives the direction.", "No such close within 5 candles."),
]
BY_ID = {e.id: e for e in ENTRIES}

# Drawn examples: (bar, price) turning points of the bullish or neutral patterns; bearish ones are turned upside down.
_SHAPES: dict[str, list[tuple[float, float]]] = {
    "double_bottom": [(0, 122), (6, 130), (31, 100), (44, 114), (58, 100.5), (76, 122)],
    "triple_bottom": [(0, 122), (6, 130), (31, 100), (42, 113), (54, 100.5), (66, 113.5), (78, 100.2), (96, 122)],
    "inverse_head_shoulders": [(0, 127), (6, 135), (28, 107), (38, 118), (52, 97), (66, 118.5), (76, 107.5), (94, 128)],
    "rounding_bottom": [(0, 150), (9, 116), (15, 122)] + [(15 + 5 * i, 100 + 22 * (i / 6 - 1) ** 2) for i in range(1, 13)]
                       + [(81, 116), (92, 130)],
    "diamond_bottom": [(0, 150), (20, 112), (27, 120), (36, 105), (47, 127), (58, 100), (68, 119), (77, 107), (90, 128)],
    "bull_flag": [(0, 80), (20, 82), (30, 112), (36, 104), (42, 110), (48, 102), (60, 124)],
    "bull_pennant": [(0, 80), (20, 82), (30, 112), (36, 101), (42, 109.5), (48, 103), (60, 124)],
    "cup_handle": [(0, 80), (30, 120)] + [(30 + 5 * i, 98 + 22 * (i / 6 - 1) ** 2) for i in range(1, 13)]
                  + [(98, 113), (110, 130)],
    "ascending_triangle": [(0, 88), (22, 110), (34, 97), (46, 110), (57, 101), (67, 110), (76, 104.5), (88, 119)],
    "symmetrical_triangle": [(0, 90), (35, 115), (47, 95), (59, 111), (70, 99), (80, 107.5), (85, 102.5), (97, 118)],
    "falling_wedge": [(0, 128), (10, 122), (22, 104), (34, 114), (46, 98), (56, 105), (66, 93.5), (82, 112)],
    "rectangle": [(0, 90), (40, 110), (52, 98), (64, 110), (76, 98), (88, 110), (98, 98.5), (114, 120)],
    "channel_up": [(0, 90), (10, 86), (22, 101), (34, 93), (46, 108), (58, 100), (70, 115), (84, 92)],
    "broadening": [(0, 98), (12, 104), (24, 97), (36, 108), (48, 93), (60, 112), (72, 89), (98, 124)],
    "bullish_gartley": [(0, 96), (8, 90), (30, 120), (46, 101.4), (58, 113), (74, 96.4), (90, 112)],
    "bullish_bat": [(0, 96), (8, 90), (30, 120), (42, 107), (52, 116), (72, 93.4), (92, 114)],
    "bullish_butterfly": [(0, 96), (8, 90), (30, 120), (46, 96.4), (58, 111), (78, 81.5), (98, 108)],
    "bullish_crab": [(0, 96), (8, 90), (30, 120), (44, 105), (54, 114), (82, 71.5), (108, 110)],
}
# Example that is not simply the mirror of another: the rule sees both directions at once.
_FLIPPED = {"descending_triangle": "ascending_triangle", "rising_wedge": "falling_wedge", "channel_down": "channel_up",
            **{bear: bull for bull, bear in MIRROR.items()}}
# Candles after a fall to 100: open, high, low, close.
_CANDLES: dict[str, list[tuple[float, float, float, float]]] = {
    "hammer": [(100, 100.8, 95.5, 100.6)],
    "inverted_hammer": [(99.6, 104.5, 99.4, 100.3)],
    "bullish_engulfing": [(100, 100.3, 98.4, 98.8), (98.5, 102.4, 98.2, 102)],
    "piercing_line": [(100, 100.3, 96.6, 97), (96.6, 99.6, 96.2, 99.2)],
    "bullish_harami": [(100, 100.3, 95.6, 96), (97, 98.6, 96.7, 98.2)],
    "morning_star": [(100, 100.3, 96.2, 96.6), (96.3, 96.9, 95.6, 96.5), (96.8, 100.2, 96.6, 99.8)],
    "tweezer_bottom": [(100, 100.3, 97, 98.2), (98.4, 99.8, 97, 99.4)],
    "three_white_soldiers": [(99.5, 101.4, 99.2, 101.2), (101, 103, 100.8, 102.8), (102.6, 104.6, 102.4, 104.4)],
    "doji": [(100, 101.8, 98.2, 100.02)],
}


def _frame(rows: list[tuple[float, float, float, float]]) -> pd.DataFrame:
    df = pd.DataFrame(rows, columns=["open", "high", "low", "close"])
    df.index = pd.date_range("2025-01-01", periods=len(df), freq="D", tz="UTC")
    return df


def _walk(points: list[tuple[float, float]], wick: float = 0.4) -> list[tuple[float, float, float, float]]:
    x, y = zip(*points, strict=True)
    close = np.interp(np.arange(x[-1] + 1), x, y)
    opens = np.r_[close[0], close[:-1]]
    return [(o, max(o, c) + wick, min(o, c) - wick, c) for o, c in zip(opens, close, strict=True)]


@cache
def example(id: str) -> tuple[pd.DataFrame, Find]:
    """Bars of the drawn example and what the app finds in them."""
    base = _FLIPPED.get(id, id)
    if base in _SHAPES:
        rows = _walk(_SHAPES[base])
    elif base == "island_bottom":
        fall = _walk([(0, 125), (25, 105)])
        island = [(100, 101, 98.5, 99.5), (99.5, 100.4, 97.6, 98.4), (98.4, 100, 97.8, 99.6)]
        rows = fall + island + [(103, 105, 102.6, 104.6), (104.6, 106.6, 104.2, 106.2), (106.2, 108.6, 106, 108.2)]
    else:
        pattern = _CANDLES[base]
        end = pattern[-1][3]
        rows = _walk([(0, 118), (24, 100)]) + pattern + _walk([(0, end + 1.5), (7, end + 9)])[1:]
    if base != id:
        rows = [(200 - o, 200 - l, 200 - h, 200 - c) for o, h, l, c in rows]
    df = _frame(rows)
    drawn = [f for f in find(df) if f.id == id]
    return df, drawn[-1] if base in _CANDLES else drawn[0]


def stats(id: str) -> dict | None:
    return STATS.get(id)
