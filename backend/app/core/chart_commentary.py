"""Written chart commentary in Spanish, generated only from the facts that chart_read computed.

Rule-based ("simulated" provider): every sentence maps to a number in the reading, so nothing is invented.
"""

STRUCTURE = {
    "uptrend": "La estructura es alcista: máximos y mínimos crecientes.",
    "downtrend": "La estructura es bajista: máximos y mínimos decrecientes.",
    "range": "La estructura es lateral: los últimos máximos y mínimos no marcan una dirección clara.",
    "unclear": "Todavía no hay suficientes giros para leer la estructura.",
}

EVENT = {
    "breakout": "rompió al alza la resistencia de {level} y cerró por encima ({price})",
    "breakdown": "perdió el soporte de {level} con un cierre en {price}",
    "false_breakout": "hizo una ruptura falsa: superó {level} y volvió a cerrar por debajo en pocos días (trampa alcista)",
    "false_breakdown": "hizo una ruptura falsa a la baja: perdió {level} y lo recuperó en pocos días (trampa bajista)",
    "sweep_high": "barrió la liquidez sobre el máximo de {level}: llegó a {price} pero cerró por debajo",
    "sweep_low": "barrió la liquidez bajo el mínimo de {level}: tocó {price} pero cerró por encima",
    "bearish_divergence": "marcó un máximo más alto ({price}) con el RSI más bajo ({rsi0} → {rsi1}): divergencia bajista, el impulso se agota",
    "bullish_divergence": "marcó un mínimo más bajo ({price}) con el RSI más alto ({rsi0} → {rsi1}): divergencia alcista, la presión vendedora se agota",
}

MONTHS = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"]


def _p(x: float) -> str:
    """Price with a sensible number of decimals, Spanish style (1.234,56)."""
    s = f"{x:,.2f}" if x >= 1 else f"{x:,.4f}"
    return s.replace(",", "_").replace(".", ",").replace("_", ".")


def _n(x: float) -> str:
    return f"{x:+.1f}".replace(".", ",")


def _d(iso: str) -> str:
    y, m, d = iso[:10].split("-")
    return f"{int(d)} {MONTHS[int(m) - 1]}"


def _level(l: dict) -> str:
    t = "toque" if l["touches"] == 1 else "toques"
    return f"{_p(l['price'])} ({l['touches']} {t}, {_n(l['distance_pct'])} %)"


def commentary(symbol: str, r: dict) -> list[str]:
    out = [f"{symbol} cierra en {_p(r['close'])}. {STRUCTURE[r['structure']]}"]
    if r.get("short_history"):
        out.append(f"Historial corto ({r['sessions']} sesiones, p. ej. una salida a bolsa reciente): los niveles "
                   f"incluyen el máximo y el mínimo del primer día y valen menos que en un valor con años de datos.")

    res, sup = r["resistances"], r["supports"]
    if res:
        out.append("Resistencias encima: " + "; ".join(_level(l) for l in res) + ".")
    else:
        out.append(f"No hay resistencias encima en las últimas {r.get('sessions', 250)} sesiones: el precio está en máximos.")
    if sup:
        out.append("Soportes debajo: " + "; ".join(_level(l) for l in sup) + ".")
    else:
        out.append(f"No hay soportes debajo en las últimas {r.get('sessions', 250)} sesiones: el precio está en mínimos.")
    if r["range"]:
        pos = r["range"]["position_pct"]
        where = "en la parte alta" if pos >= 66 else "en la parte baja" if pos <= 33 else "en mitad"
        out.append(f"Se mueve {where} del rango {_p(r['range']['low'])} – {_p(r['range']['high'])} ({round(pos)} %).")

    for e in r["events"][-4:]:
        rsi = e.get("rsi") or [None, None]
        text = EVENT[e["kind"]].format(level=_p(e.get("level", 0)), price=_p(e["price"]),
                                       rsi0=str(rsi[0]).replace(".", ","), rsi1=str(rsi[1]).replace(".", ","))
        out.append(f"El {_d(e['time'])} {text}.")

    if any(e["kind"] in ("sweep_high", "sweep_low", "false_breakout", "false_breakdown") for e in r["events"][-4:]):
        out.append("Ojo: los barridos y las rupturas falsas son una idea de la comunidad de trading sin validación "
                   "académica; tómalos como hipótesis, no como señal.")

    rsi = r["rsi14"]
    if rsi >= 70:
        out.append(f"RSI(14) en {str(rsi).replace('.', ',')}: sobrecompra, mejor no perseguir el precio.")
    elif rsi <= 30:
        out.append(f"RSI(14) en {str(rsi).replace('.', ',')}: sobreventa, puede rebotar pero la tendencia manda.")

    # What to watch next: the nearest level on each side.
    watch = []
    if res:
        watch.append(f"un cierre por encima de {_p(res[0]['price'])} abre camino hacia "
                     + (_p(res[1]["price"]) if len(res) > 1 else "nuevos máximos"))
    if sup:
        watch.append(f"un cierre por debajo de {_p(sup[0]['price'])} apunta a "
                     + (_p(sup[1]["price"]) if len(sup) > 1 else "nuevos mínimos"))
    if watch:
        out.append("Qué vigilar: " + "; ".join(watch) + ".")
    return out
