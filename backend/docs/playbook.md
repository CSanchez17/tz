# Playbook

Human-readable version of `app/core/playbook.py`. Thresholds live in `app/config.py`.

1. **Daily bias:** LONG only if 1D close > EMA200 and structure HH/HL; SHORT inverse (not for crypto spot).
2. **Entry location:** 1H/15m pullback into EMA20, EMA50, VWAP or swing S/R.
3. **Volume:** pullback RVOL < 1.0, trigger candle RVOL >= 1.5.
4. **Anti-FOMO:** skip if |close - EMA20| > 2.0 x ATR14.
5. **Events:** no entries if earnings < 48h (stocks) or CPI/FOMC/NFP < 4h.
6. **Narrative gate:** veto LONG if manipulation_risk >= 7 or EUPHORIA_NO_VOLUME.
7. **Asymmetry:** R:R to TP1 >= 2.5, stop >= 0.5 x ATR14, levels on real structure.
8. **Sizing:** max 1% account risk.
