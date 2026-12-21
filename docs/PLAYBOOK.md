# Playbook

Human-readable version of `backend/app/core/playbook.py`. Thresholds live in `backend/app/config.py`.

1. **Daily bias:** LONG if 1D close > EMA200 with rising 10-day highs and lows (HH/HL); SHORT inverse.
   Crypto spot is LONG-only. Daily data is used up to the previous close only.
2. **Events:** no entries if earnings are today or within the next 2 days (stocks), or a macro release
   (`MACRO_EVENTS`) is within 4h.
3. **Volume:** the 3 pullback bars have RVOL < 1.0, the trigger bar RVOL >= 1.5.
4. **Anti-FOMO:** skip if |close - EMA20| > 2.0 x ATR14.
5. **Value area:** the pullback extreme must come within 0.5 x ATR14 of EMA20, EMA50, VWAP or a 1h swing level.
6. **Levels:** entry zone = value level to trigger close; stop = beyond pullback extreme and value level + 0.25 x ATR14;
   TP1/TP2 = next daily swing levels (fallback 2x / 4x daily ATR at new highs/lows).
   Exit: sell half at TP1 and move the stop on the rest to the entry; the rest ends at TP2 or the entry.
7. **Risk engine:** R:R to TP1 >= 2.5, stop >= 0.5 x ATR14, max 1% account risk, whole shares for equities.
8. **Narrative gate:** veto LONG if manipulation_risk >= 7, EUPHORIA_NO_VOLUME or VETO_NARRATIVE_RISK.
