import asyncio
import hmac
import logging
import threading
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager, nullcontext
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Literal

from fastapi import Depends, FastAPI, HTTPException, Query, Request, WebSocket, WebSocketDisconnect
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from sqlalchemy import desc, func, select
from sqlalchemy.orm import Session

from app import auth, scanner
from app.agents import news_tone
from app.agents.forensic_auditor import spent_this_month
from app.config import AssetClass, settings, symbol_info
from app.core import brief, buy_plan, chart_commentary, chart_read, combined, dip, extreme_fear, holding, paper, pattern_library, strategies
from app.core.holding import Holding
from app.core.indicators import CHART_INDICATORS, add_features, chart_indicators
from app.core.outcome import metrics
from app.core.playbook import checklist
from app.db.models import Drawing, NewsMark, Position, SignalRecord, SmartAlert, StrategyAlert, TargetWeight
from app.db.session import get_db, init_db
from app import account, admin, legal, mcp_server, plans, web
from app.auth import current_plan, current_user_id
from app.realtime import broadcaster
from app.schemas.drawing import POINTS, DrawingIn, DrawingUpdate
from app.services import analysis, auto_trade, background, chart_news, economy, regime, broker, events, fx, market_scan, model_portfolios, mood, news_provider, news_scores, news_sources, patterns, positions, practice, quality, simulation, source
from app.services import watchlist as wl_service
from app.services.market_provider import all_history, estimated, get_bars, saved_until, source_of
from app.services.quotes import quotes

logging.basicConfig(level=logging.INFO)
log = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    broadcaster.loop = asyncio.get_running_loop()
    broadcaster.follows = lambda user_id, symbol: symbol in wl_service.current(user_id)
    sched = scanner.start_scheduler() if settings.scheduler_enabled else None
    if settings.data_mode == "demo":
        market_scan.run()
        model_portfolios.run()
        simulation.run()
    if settings.data_mode == "live":
        threading.Thread(target=analysis.warm_up, args=(wl_service.all_symbols,), daemon=True).start()
        threading.Thread(target=mood.market_mood, daemon=True).start()
        threading.Thread(target=economy.background, daemon=True).start()
    async with mcp_server.endpoint.run(app) if settings.auth_mode == "off" else nullcontext():
        yield
    if sched:
        sched.shutdown(wait=False)


app = FastAPI(title="Traderz", lifespan=lifespan)
app.include_router(auth.router)
app.include_router(admin.router)
app.include_router(account.router)
app.include_router(legal.router)
if settings.auth_mode == "off":
    app.router.routes.append(mcp_server.route)


@app.exception_handler(source.SourceDown)
def source_down(_: Request, __: source.SourceDown) -> JSONResponse:
    return JSONResponse({"detail": "No connection to the price source, and nothing is saved for this yet."}, status_code=503)


# Reachable without signing in when AUTH_MODE=on. The TradingView webhook checks its own secret.
PUBLIC_API = ("/api/health", "/api/auth/", "/api/track-record", "/api/webhook/", "/api/legal/")
SAFE_METHODS = ("GET", "HEAD", "OPTIONS")


@app.middleware("http")
async def require_sign_in(request, call_next):
    """AUTH_MODE=on: every API route except PUBLIC_API needs a session; browser writes must come from this site."""
    path = request.url.path
    if settings.auth_mode == "on" and path.startswith("/api/"):
        if request.method not in SAFE_METHODS and not path.startswith("/api/webhook/") and not auth.same_origin(request):
            return JSONResponse({"detail": "Cross-site request refused"}, status_code=403)
        if not path.startswith(PUBLIC_API):
            user = await run_in_threadpool(auth.user_for_token, request.cookies.get(auth.COOKIE))
            if user is None:
                return JSONResponse({"detail": "Sign in to continue"}, status_code=401)
            request.state.user = user
    return await call_next(request)


@app.middleware("http")
async def no_cache_html(request, call_next):
    """index.html must be revalidated so a redeploy is picked up on a normal reload; hashed assets stay cacheable."""
    response = await call_next(request)
    if response.headers.get("content-type", "").startswith("text/html"):
        response.headers["Cache-Control"] = "no-cache"
    return response


class PositionIn(BaseModel):
    symbol: str
    quantity: float = Field(gt=0)
    entry_price: float = Field(gt=0)
    opened_at: date | None = None
    note: str = Field("", max_length=200)


class PracticeTradeIn(BaseModel):
    symbol: str
    side: Literal["BUY", "SELL"]
    amount: float | None = Field(None, gt=0)  # BUY: base currency to spend
    share: float | None = Field(None, gt=0, le=1)  # SELL: part of the holding, default all of it


class AutoTradeIn(BaseModel):
    on: bool


class ScanRequest(BaseModel):
    symbols: list[str] | None = None


class TradingViewAlert(BaseModel):
    symbol: str
    secret: str


UserId = Depends(current_user_id)
Plan = Depends(current_plan)


def _known(symbol: str, uid: int) -> str:
    if symbol not in wl_service.current(uid):
        raise HTTPException(404, f"{symbol} is not on the watchlist")
    return symbol


def _visible_symbols(uid: int) -> list[str] | None:
    """Signal and alert lists: with AUTH_MODE=on a user sees only symbols on their own list (what others follow
    stays private). The single-user install keeps the history of removed symbols visible."""
    return list(wl_service.current(uid)) if settings.auth_mode == "on" else None


@app.get("/api/health")
def health() -> dict:
    return {"status": "ok", "data_mode": settings.data_mode}


@app.get("/api/config")
def public_config(uid: int = UserId) -> dict:
    return {
        "data_mode": settings.data_mode,
        "paper_trading": bool(settings.alpaca_api_key and settings.alpaca_secret_key),
        "watchlist": wl_service.current(uid),
        "setups": market_scan.enabled(),
        "today": (settings.demo_now or datetime.now(timezone.utc)).date().isoformat(),
    }


@app.get("/api/watchlist")
def watchlist(db: Session = Depends(get_db), uid: int = UserId, plan: str | None = Plan) -> list[dict]:
    out = []
    wl = wl_service.current(uid)
    names = wl_service.names(uid)
    holdings = wl_service.holdings(uid)
    active = plans.active(wl, plan) if plan else set(wl)
    prices = quotes(wl)
    for symbol, asset_class in wl.items():
        last = db.scalar(select(SignalRecord).where(SignalRecord.symbol == symbol).order_by(desc(SignalRecord.bar_ts)).limit(1))
        info = symbol_info(symbol, asset_class)
        out.append(
            {
                "symbol": symbol,
                "asset_class": asset_class,
                "name": names.get(symbol, info["name"]),
                "exchange": info["exchange"],
                "currency": info["currency"],
                "quote": prices[symbol],
                "last": last.to_dict() if last else None,
                "holding": holdings[symbol],
                "paused": symbol not in active,  # over the plan's limit: kept, not scanned
            }
        )
    return out


@app.get("/api/data-status")
def data_status(uid: int = UserId) -> dict:
    """Which price sources answer. `saved_until`: how far the saved prices of a source that is down reach."""
    wl = wl_service.current(uid)
    out = {}
    for name in sorted({source_of(ac) for ac in wl.values()}):
        # An idle page asks for no prices: read a few here, so a lost or restored connection is noticed.
        for symbol in [s for s, ac in wl.items() if source_of(ac) == name][:2]:
            try:
                get_bars(symbol, wl[symbol], "1h", 1)
            except (source.SourceDown, source.NoData):
                pass
        down = source.is_down(name)
        until = saved_until(wl, name) if down else None
        out[name] = {"ok": not down, "saved_until": until.isoformat() if until else None}
    return out


class WatchlistAdd(BaseModel):
    symbol: str
    asset_class: AssetClass | None = None
    name: str | None = None


@app.post("/api/watchlist", status_code=201)
def watchlist_add(req: WatchlistAdd, uid: int = UserId, plan: str | None = Plan) -> dict:
    try:
        item = wl_service.add(uid, req.symbol, req.asset_class, req.name, plan)
    except wl_service.WatchlistError as e:
        raise HTTPException(e.status, str(e)) from e
    broadcaster.publish({"type": "watchlist"}, user_id=uid)
    return {"symbol": item.symbol, "asset_class": item.asset_class, "name": item.name}


@app.delete("/api/watchlist/{symbol:path}")
def watchlist_remove(symbol: str, uid: int = UserId) -> dict:
    """Removes the symbol from the list only; its signals and alerts stay in the database."""
    try:
        wl_service.remove(uid, symbol)
    except wl_service.WatchlistError as e:
        raise HTTPException(e.status, str(e)) from e
    broadcaster.publish({"type": "watchlist"}, user_id=uid)
    return {"removed": symbol}


@app.get("/api/signals")
def list_signals(
    status: list[str] | None = Query(None), symbol: str | None = None, limit: int = Query(50, le=500),
    db: Session = Depends(get_db), uid: int = UserId,
) -> list[dict]:
    q = select(SignalRecord).order_by(desc(SignalRecord.bar_ts), desc(SignalRecord.id)).limit(limit)
    if (visible := _visible_symbols(uid)) is not None:
        q = q.where(SignalRecord.symbol.in_(visible))
    if status:
        q = q.where(SignalRecord.status.in_(status))
    if symbol:
        q = q.where(SignalRecord.symbol == symbol)
    return [r.to_dict() for r in db.scalars(q)]


@app.get("/api/signals/{signal_id}")
def get_signal(signal_id: int, db: Session = Depends(get_db), uid: int = UserId) -> dict:
    rec = db.get(SignalRecord, signal_id)
    visible = _visible_symbols(uid)
    if not rec or (visible is not None and rec.symbol not in visible):
        raise HTTPException(404, "signal not found")
    return rec.to_dict()


@app.get("/api/candles")
def candles(
    symbol: str, timeframe: str = "1h", limit: int = Query(300, le=5000), currency: str | None = None,
    uid: int = UserId,
) -> list[dict]:
    if timeframe not in ("1h", "1d", "1w"):
        raise HTTPException(400, "timeframe must be 1h, 1d or 1w")
    asset_class = wl_service.current(uid)[_known(symbol, uid)]
    native = symbol_info(symbol, asset_class)["currency"]
    target = (currency or native).upper()
    # Extra history so the indicators are warmed up on the first returned bar.
    if timeframe == "1w":
        df = all_history(symbol, asset_class, limit + 200)
    else:
        df = get_bars(symbol, asset_class, timeframe, limit + 200)  # type: ignore[arg-type]
    estimates = set(estimated(symbol, df)) if timeframe == "1d" else set()
    try:
        fx_factor = fx.factors(df.index, native, target)
    except ValueError as e:
        raise HTTPException(400, str(e)) from e
    df = df.copy()
    for col in ("open", "high", "low", "close"):
        df[col] = df[col] * fx_factor
    df = chart_indicators(add_features(df)).tail(limit)
    fx_factor = fx_factor.reindex(df.index)

    def num(x: float) -> float | None:
        return None if x != x else round(float(x), 6)  # NaN -> None

    return [
        {
            "time": int(ts.timestamp()),
            "open": r.open,
            "high": r.high,
            "low": r.low,
            "close": r.close,
            "volume": r.volume,
            "fx": round(float(fx_factor[ts]), 6),
            "estimated": ts in estimates,  # daily bar built from hourly prices
            **{k: num(getattr(r, k)) for k in CHART_INDICATORS},
        }
        for ts, r in df.iterrows()
    ]


@app.get("/api/checks")
def checks(symbol: str, uid: int = UserId) -> dict:
    """Playbook gates on the latest closed bars: shows what is missing before a setup can trigger."""
    asset_class = wl_service.current(uid)[_known(symbol, uid)]
    daily, intraday = get_bars(symbol, asset_class, "1d", 300), get_bars(symbol, asset_class, "1h", 300)
    if daily.empty or intraday.empty:  # the data source returned nothing (e.g. Yahoo refusing requests for a while)
        raise HTTPException(503, "No price data right now. Try again in a few minutes.")
    daily, intraday = add_features(daily), add_features(intraday)
    context = events.playbook_context(symbol, asset_class)
    return {"bar_ts": intraday.index[-1].isoformat(), "checks": checklist(asset_class, daily, intraday, context)}


class HoldingIn(BaseModel):
    symbol: str
    holding: Holding | None  # None: not chosen, the asset is in the daily round


@app.put("/api/holding-time")
def set_holding_time(body: HoldingIn, uid: int = UserId) -> dict:
    try:
        wl_service.set_holding(uid, body.symbol, body.holding)
    except wl_service.WatchlistError as e:
        raise HTTPException(e.status, str(e)) from e
    broadcaster.publish({"type": "watchlist"}, user_id=uid)
    return {"symbol": body.symbol, "holding": body.holding}


@app.get("/api/strategies")
def strategy_states(symbol: str, uid: int = UserId) -> dict:
    """Current state of each technical-analysis strategy on closed daily bars, with what to do now."""
    return analysis.strategy_states(_known(symbol, uid), wl_service.current(uid)[symbol])  # type: ignore[arg-type]


@app.get("/api/positions")
def list_positions(db: Session = Depends(get_db), uid: int = UserId) -> dict:
    rows = db.scalars(select(Position).where(Position.user_id == uid).order_by(Position.symbol, Position.id)).all()
    targets = {t.symbol: t.weight_pct for t in db.scalars(select(TargetWeight).where(TargetWeight.user_id == uid))}
    out = positions.enrich(list(rows), wl_service.current(uid), targets, wl_service.holdings(uid))
    names = wl_service.names(uid)
    for p in out["positions"]:
        p["name"] = names.get(p["symbol"], p["name"])
    return out


class TargetIn(BaseModel):
    symbol: str
    weight_pct: float | None = Field(None, ge=0, le=100)  # None or 0 removes the target


@app.put("/api/targets")
def set_target(body: TargetIn, db: Session = Depends(get_db), uid: int = UserId) -> dict:
    symbol = _known(body.symbol.strip().upper(), uid)
    row = db.get(TargetWeight, (uid, symbol))
    if not body.weight_pct:
        if row:
            db.delete(row)
    elif row:
        row.weight_pct = body.weight_pct
    else:
        db.add(TargetWeight(user_id=uid, symbol=symbol, weight_pct=body.weight_pct))
    db.commit()
    return {"symbol": symbol, "weight_pct": body.weight_pct or None}


@app.get("/api/regime")
def market_regime() -> dict:
    """Is the broad market a tailwind or headwind for new buys (S&P 500 trend, momentum, breadth, VIX, EUR/USD)."""
    return regime.market_regime()


@app.get("/api/chart-read")
def get_chart_read(symbol: str, uid: int = UserId) -> dict:
    """Chart reading from daily OHLCV: levels, range, breakouts, sweeps, divergences and a written commentary."""
    ac = wl_service.current(uid)[_known(symbol, uid)]
    r = chart_read.read(get_bars(symbol, ac, "1d", 1500))
    return {"symbol": symbol, "reading": r, "lang": "en",
            "commentary": chart_commentary.commentary(symbol, r) if r else []}


@app.get("/api/patterns")
def get_patterns(symbol: str, period: Literal["All"] | None = None, uid: int = UserId) -> dict:
    """Named chart patterns that are open or were just decided, per chart view. All needs the weekly history, so it is
    only sent when asked for. Information only, not part of the advice."""
    ac = wl_service.current(uid)[_known(symbol, uid)]
    return patterns.for_symbol(symbol, ac, (period,) if period else patterns.PERIODS)


@app.get("/api/patterns/watchlist")
def get_watchlist_patterns(uid: int = UserId) -> list[dict]:
    return patterns.for_watchlist(wl_service.current(uid))


@app.get("/api/patterns/background")
def get_pattern_background(_: int = UserId) -> dict:
    """US recession and Fed check beside the patterns. Information only."""
    return economy.background()


@app.get("/api/patterns/library")
def get_pattern_library(_: int = UserId) -> dict:
    return patterns.catalog()


@app.get("/api/patterns/library/{pattern_id}/examples")
def get_pattern_examples(pattern_id: str, uid: int = UserId) -> list[dict]:
    """Real past cases on the watched symbols."""
    if pattern_id not in pattern_library.BY_ID:
        raise HTTPException(404, "Unknown pattern")
    return patterns.real_examples(pattern_id, wl_service.current(uid))


def _headwind() -> bool:
    try:
        return regime.market_regime()["regime"] == "HEADWIND"
    except Exception:
        log.warning("market regime unavailable", exc_info=True)
        return False


@app.get("/api/buy-plan")
def get_buy_plan(symbol: str, uid: int = UserId) -> dict:
    """Staged buy plan for one symbol: three tranches, breakout level, structural stop, size and currency risk."""
    ac = wl_service.current(uid)[_known(symbol, uid)]
    p = buy_plan.plan(get_bars(symbol, ac, "1d", 1500), settings.plan_risk_pct, _headwind())
    info = symbol_info(symbol, ac)
    out = {"symbol": symbol, "currency": info["currency"], "index_only": ac == "INDEX", "plan": p, "currency_risk": None,
           "results": None}
    if ac == "STOCK":
        out["results"] = background.next_results(symbol, (settings.demo_now or datetime.now(timezone.utc)).date())
    base = settings.base_currency
    if info["currency"] != base and {info["currency"], base} == set(fx.SUPPORTED):
        try:
            r = regime.market_regime().get("eurusd") or {}
            if r:
                out["currency_risk"] = {
                    "pair": "EUR/USD", "rate": r["rate"], "change_1y_pct": r["change_1y_pct"], "base": base,
                    "text": (f"You pay in {base} for an asset priced in {info['currency']}. If the "
                             f"{info['currency']} falls 5% against the {base}, this position loses about 5% in "
                             f"{base} on top of the price move (and gains if it rises). EUR/USD {r['rate']:.4f}, "
                             f"{r['change_1y_pct']:+.1f}% in a year. An {base}-hedged or {base}-listed fund removes "
                             f"most of this risk."),
                }
        except Exception:
            log.warning("currency risk failed for %s", symbol, exc_info=True)
    return out


@app.get("/api/brief")
def get_brief(symbol: str, db: Session = Depends(get_db), uid: int = UserId) -> dict:
    """Short summary to read aloud: what to do now, why, what would change it, what is coming up. `week` and `month`
    are the background from the last finished week and month (none while only saved prices are available)."""
    ac = wl_service.current(uid)[_known(symbol, uid)]
    state = analysis.strategy_states(symbol, ac)
    now = settings.demo_now or datetime.now(timezone.utc)
    today = now.date()
    info = symbol_info(symbol, ac)
    event = pnl_pct = week = month = None
    headwind = False
    if not state["stale"]:
        daily = get_bars(symbol, ac, "1d", analysis.DAILY_BARS)
        week = brief.week_part(daily, ac, info["currency"], today)
        month = brief.month_part(daily, state["verdict"]["action"], today)
        upcoming = events.calendar({symbol: ac}, today, today + timedelta(days=3))
        event = brief.next_event(upcoming, symbol, ac, now)
        if state["verdict"]["action"] == "BUY / HOLD":
            headwind = _headwind()
        if settings.personal_advice:
            rows = db.scalars(select(Position).where(Position.user_id == uid, Position.symbol == symbol)).all()
            if cost := sum(p.quantity * p.entry_price for p in rows):
                quote = quotes({symbol: ac})[symbol]
                last = quote["last"] if quote else state["close"]
                pnl_pct = (sum(p.quantity for p in rows) * last / cost - 1) * 100
    name = brief.spoken_name(wl_service.names(uid).get(symbol, info["name"]))
    day = brief.brief(name, ac, info["currency"], state, today, event, pnl_pct, headwind, settings.personal_advice,
                      wl_service.holdings(uid)[symbol] or "daily")
    if month and day["key"].startswith(("monthly", "long")):  # its conflict is with the daily advice
        month["conflict"] = None
    return {"symbol": symbol, "name": name, "day": day, "week": week, "month": month}


@app.post("/api/positions", status_code=201)
def add_position(body: PositionIn, db: Session = Depends(get_db), uid: int = UserId) -> dict:
    row = Position(**body.model_dump() | {"symbol": _known(body.symbol.strip().upper(), uid), "user_id": uid})
    db.add(row)
    db.commit()
    return row.to_dict()


@app.delete("/api/positions/{position_id}", status_code=204)
def delete_position(position_id: int, db: Session = Depends(get_db), uid: int = UserId) -> None:
    row = db.get(Position, position_id)
    if row is None or row.user_id != uid:
        raise HTTPException(404, "position not found")
    db.delete(row)
    db.commit()


@app.get("/api/practice")
def practice_account(db: Session = Depends(get_db), uid: int = UserId) -> dict:
    """The user's own pretend trades with 12,000 of pretend money."""
    return practice.overview(db, uid)


@app.post("/api/practice/trades", status_code=201)
def practice_trade(body: PracticeTradeIn, db: Session = Depends(get_db), uid: int = UserId) -> dict:
    if auto_trade.is_on(db, uid):
        raise HTTPException(409, "Auto mode is on. Turn it off on the Game page to trade yourself.")
    symbol = body.symbol.strip().upper()
    asset_class = practice.held_class(db, uid, symbol) if body.side == "SELL" else None  # also off the watchlist
    asset_class = asset_class or wl_service.current(uid)[_known(symbol, uid)]
    try:
        practice.trade(db, uid, symbol, asset_class, body.side, body.amount, body.share)
    except practice.PracticeError as e:
        raise HTTPException(e.status, str(e)) from e
    return practice.overview(db, uid)


@app.put("/api/practice/auto")
def set_auto_trade(body: AutoTradeIn, db: Session = Depends(get_db), uid: int = UserId) -> dict:
    """Auto mode: the app trades the pretend money by the moves the user follows, right away and then every 15 minutes."""
    auto_trade.switch(db, uid, body.on)
    return practice.overview(db, uid)


@app.get("/api/drawings")
def list_drawings(symbol: str, timeframe: str, db: Session = Depends(get_db), uid: int = UserId) -> list[dict]:
    """Lines drawn on this chart, plus horizontal lines, which show on every timeframe."""
    rows = db.scalars(
        select(Drawing)
        .where(Drawing.user_id == uid, Drawing.symbol == symbol,
               (Drawing.timeframe == timeframe) | Drawing.timeframe.is_(None))
        .order_by(Drawing.id)
    )
    return [r.to_dict() for r in rows]


@app.post("/api/drawings", status_code=201)
def add_drawing(body: DrawingIn, db: Session = Depends(get_db), uid: int = UserId) -> dict:
    row = Drawing(
        user_id=uid,
        symbol=_known(body.symbol.strip().upper(), uid),
        timeframe=None if body.kind == "hline" else body.timeframe,
        kind=body.kind,
        points=[p.model_dump() for p in body.points],
        color=body.color,
    )
    db.add(row)
    db.commit()
    return row.to_dict()


@app.put("/api/drawings/{drawing_id}")
def update_drawing(drawing_id: int, body: DrawingUpdate, db: Session = Depends(get_db), uid: int = UserId) -> dict:
    row = db.get(Drawing, drawing_id)
    if row is None or row.user_id != uid:
        raise HTTPException(404, "drawing not found")
    if body.points is not None:
        if len(body.points) != POINTS[row.kind]:
            raise HTTPException(422, f"{row.kind} needs {POINTS[row.kind]} point(s)")
        row.points = [p.model_dump() for p in body.points]
    if body.color is not None:
        row.color = body.color
    db.commit()
    return row.to_dict()


@app.delete("/api/drawings/{drawing_id}", status_code=204)
def delete_drawing(drawing_id: int, db: Session = Depends(get_db), uid: int = UserId) -> None:
    row = db.get(Drawing, drawing_id)
    if row is None or row.user_id != uid:
        raise HTTPException(404, "drawing not found")
    db.delete(row)
    db.commit()


@app.get("/api/analysis")
def analysis_overview(uid: int = UserId) -> list[dict]:
    """Every watchlist symbol with the current action of each daily strategy."""
    names = wl_service.names(uid)
    return [r | {"name": names.get(r["symbol"], r["name"])} for r in analysis.overview(wl_service.current(uid))]


@app.get("/api/strategies/backtest")
def strategy_backtest(symbol: str, bars: int = Query(1500, ge=300, le=5000), uid: int = UserId) -> dict:
    daily = get_bars(_known(symbol, uid), wl_service.current(uid)[symbol], "1d", bars)  # type: ignore[arg-type]
    out = {"symbol": symbol, "cost_bps_per_side": settings.fee_bps + settings.slippage_bps, "results": [], "note": None}
    try:
        out["results"] = [strategies.backtest(daily, s.id) for s in strategies.STRATEGIES]
    except strategies.InsufficientHistory as e:
        out["note"] = f"Not enough history to backtest {symbol}: {e}."
    return out


@app.get("/api/events")
def market_events(days: int = Query(30, ge=1, le=120), db: Session = Depends(get_db), uid: int = UserId) -> list[dict]:
    """Market calendar for the next `days` days: expiries, rebalances, holidays, Fed decisions, earnings."""
    today = (settings.demo_now or datetime.now(timezone.utc)).date()
    held = set(db.scalars(select(Position.symbol).where(Position.user_id == uid)))
    return events.calendar(wl_service.current(uid), today, today + timedelta(days=days), held)


@app.get("/api/chart-events")
def chart_events(symbol: str, days: int = Query(60, ge=1, le=120), db: Session = Depends(get_db), uid: int = UserId) -> list[dict]:
    """Coming events that matter for one symbol, nearest first, for the dots after the last candle."""
    ac = wl_service.current(uid)[_known(symbol, uid)]
    now = settings.demo_now or datetime.now(timezone.utc)
    held = db.scalar(select(Position.id).where(Position.user_id == uid, Position.symbol == symbol).limit(1)) is not None
    ahead = events.for_symbol(symbol, ac, now.date(), now.date() + timedelta(days=days), held)
    return [e for e in ahead if not e["time"] or datetime.fromisoformat(e["time"]) > now]


def _own_marks(db: Session, uid: int) -> dict[str, dict[str, str]]:
    """symbol -> headline -> mark the user set by hand."""
    out: dict[str, dict[str, str]] = defaultdict(dict)
    for m in db.scalars(select(NewsMark).where(NewsMark.user_id == uid)):
        out[m.symbol][m.headline] = m.mark
    return out


class NewsMarkIn(BaseModel):
    symbol: str
    headline: str = Field(min_length=1, max_length=500)
    mark: Literal["good", "bad", "neutral"] | None  # None: back to the mark of the app


@app.put("/api/news-marks")
def set_news_mark(body: NewsMarkIn, db: Session = Depends(get_db), uid: int = UserId) -> dict:
    symbol = _known(body.symbol.strip().upper(), uid)
    row = db.get(NewsMark, (uid, symbol, body.headline))
    if body.mark is None:
        if row:
            db.delete(row)
    elif row:
        row.mark = body.mark
    else:
        db.add(NewsMark(user_id=uid, symbol=symbol, headline=body.headline, mark=body.mark))
    db.commit()
    return {"symbol": symbol, "headline": body.headline, "mark": body.mark}


@app.get("/api/news")
def news(symbol: str, db: Session = Depends(get_db), uid: int = UserId) -> list[dict]:
    try:
        name = wl_service.names(uid).get(_known(symbol, uid))
        return news_sources.marked(symbol, wl_service.current(uid)[symbol], name, _own_marks(db, uid).get(symbol))
    except HTTPException:
        raise
    except Exception as e:  # the news source is optional; the page keeps working without it
        log.warning("news failed for %s: %s", symbol, e)
        return []


@app.get("/api/chart-news")
def news_on_chart(symbol: str, db: Session = Depends(get_db), uid: int = UserId) -> list[dict]:
    """Important news of one asset over time, for the dots on the chart. Not part of the advice."""
    asset_class = wl_service.current(uid)[_known(symbol, uid)]
    return chart_news.history(db, symbol, asset_class, wl_service.names(uid).get(symbol), _own_marks(db, uid).get(symbol))


@app.get("/api/news-signals")
def news_signals(symbol: str | None = None, db: Session = Depends(get_db), uid: int = UserId) -> dict[str, dict | None]:
    """What the marked headlines of the last days say per symbol: GOOD, BAD, MIXED or NONE; null when no source
    answered. Information only: the advice, the alerts and the playbook do not use it."""
    watched, names = wl_service.current(uid), wl_service.names(uid)
    now, own = settings.demo_now or datetime.now(timezone.utc), _own_marks(db, uid)

    def one(s: str) -> dict | None:
        try:
            return news_tone.signal(news_sources.marked(s, watched[s], names.get(s), own.get(s)), now)
        except Exception as e:
            log.warning("news signal failed for %s: %s", s, e)
            return None

    symbols = [_known(symbol, uid)] if symbol else list(watched)
    with ThreadPoolExecutor(max_workers=4) as pool:
        return dict(zip(symbols, pool.map(one, symbols)))


@app.get("/api/background")
def asset_background(symbol: str, uid: int = UserId) -> dict:
    """Next results with the usual move, and what is known about a large recent move. Not part of the advice."""
    asset_class = wl_service.current(uid)[_known(symbol, uid)]
    return background.background(symbol, asset_class, wl_service.names(uid).get(symbol))


@app.get("/api/quality")
def company_quality(symbol: str, uid: int = UserId) -> dict:
    """Company health from its SEC filings. Not part of the advice. `company` is None for anything but US companies."""
    asset_class = wl_service.current(uid)[_known(symbol, uid)]
    return {"company": quality.check(symbol) if asset_class == "STOCK" else None}


@app.get("/api/mood")
def market_mood(db: Session = Depends(get_db)) -> dict:
    """News tone, fear, policy uncertainty and war risk against their last three years. Not part of the advice."""
    return mood.market_mood() | {"news_score": news_scores.progress(db)}


@app.get("/api/setups")
def list_setups(db: Session = Depends(get_db)) -> dict:
    """Breakouts and episodic pivots of the daily US stock scan with their pretend trades. On trial, not part of the advice."""
    if not market_scan.enabled():
        raise HTTPException(404, "The market scan is off")
    return market_scan.overview(db)


@app.get("/api/model-portfolios")
def list_model_portfolios(db: Session = Depends(get_db)) -> dict:
    """Well-known fund portfolios with pretend money next to the S&P 500. On trial, not part of the advice."""
    if not model_portfolios.enabled():
        raise HTTPException(404, "The model portfolios are off")
    return model_portfolios.overview(db)


@app.get("/api/simulation")
def simulated_accounts(db: Session = Depends(get_db)) -> dict:
    """1,000 of pretend money per watched asset and holding time, traded by the Day, Month and Year moves, next to holding."""
    if not simulation.enabled():
        raise HTTPException(404, "The simulation is off")
    return simulation.overview(db)


@app.get("/api/smart-alerts")
def list_smart_alerts(limit: int = Query(50, le=500), db: Session = Depends(get_db), uid: int = UserId) -> list[dict]:
    """This user's holding alerts plus shared alerts (calendar, and verdict changes of symbols they can see)."""
    shared = SmartAlert.user_id.is_(None)
    if (visible := _visible_symbols(uid)) is not None:
        shared = shared & (SmartAlert.symbol.is_(None) | SmartAlert.symbol.in_(visible))
    q = select(SmartAlert).where((SmartAlert.user_id == uid) | shared)
    rows = db.scalars(q.order_by(desc(SmartAlert.created_at), desc(SmartAlert.id)).limit(limit))
    return [r.to_dict() for r in rows]


# paper record only
ON_TRIAL = {strategies.DEEP_FALL.id: strategies.DEEP_FALL.name, combined.ID: combined.NAME, extreme_fear.ID: extreme_fear.NAME,
            **dip.NAMES, **holding.NAMES}


@app.get("/api/alerts")
def list_alerts(limit: int = Query(50, le=500), db: Session = Depends(get_db), uid: int = UserId) -> list[dict]:
    q = select(StrategyAlert).where(StrategyAlert.strategy.not_in(ON_TRIAL))
    q = q.order_by(desc(StrategyAlert.bar_ts), desc(StrategyAlert.id)).limit(limit)
    if (visible := _visible_symbols(uid)) is not None:
        q = q.where(StrategyAlert.symbol.in_(visible))
    return [a.to_dict() for a in db.scalars(q)]


@app.post("/api/scan")
def scan(req: ScanRequest | None = None, uid: int = UserId) -> list[dict]:
    symbols = [_known(s, uid) for s in req.symbols] if req and req.symbols else list(wl_service.current(uid))
    results = scanner.scan(symbols)
    if not results and any(source.is_down(name) for name in ("stock", "crypto")):
        raise HTTPException(503, "Not scanned: no connection to the price sources.")
    return results


@app.post("/api/webhook/tradingview")
def tradingview(alert: TradingViewAlert) -> list[dict]:
    if not settings.webhook_secret or not hmac.compare_digest(alert.secret, settings.webhook_secret):
        raise HTTPException(401, "invalid secret")
    if alert.symbol not in wl_service.all_symbols():  # no user follows it
        raise HTTPException(404, f"{alert.symbol} is not on any watchlist")
    return scanner.scan([alert.symbol])


@app.post("/api/signals/{signal_id}/paper-order")
def paper_order(signal_id: int, db: Session = Depends(get_db)) -> dict:
    rec = db.get(SignalRecord, signal_id)
    if not rec or rec.status not in ("LONG", "SHORT"):
        raise HTTPException(404, "no actionable signal with this id")
    if rec.broker_order_id:
        raise HTTPException(409, "order already submitted")
    try:
        order = broker.submit_bracket_order(rec.signal, rec.risk["quantity"])
    except broker.BrokerError as e:
        raise HTTPException(400, str(e)) from e
    rec.broker_order_id = order.get("id")
    db.commit()
    return {"order_id": rec.broker_order_id, "status": order.get("status")}


@app.get("/api/performance")
def performance(db: Session = Depends(get_db)) -> dict:
    def closed(statuses: tuple[str, ...]) -> list[float]:
        q = select(SignalRecord.outcome_r).where(SignalRecord.status.in_(statuses), SignalRecord.outcome_r.is_not(None))
        return [float(x) for x in db.scalars(q)]

    counts = dict(db.execute(select(SignalRecord.status, func.count()).group_by(SignalRecord.status)).all())
    return {
        "signals": metrics(closed(("LONG", "SHORT"))),
        "vetoed_hypothetical": metrics(closed(("VETOED",))),
        "status_counts": counts,
        "cloud_spend_month_usd": round(spent_this_month(db), 2),
        "cloud_budget_usd": settings.monthly_cloud_budget_usd,
    }


def _paper(db: Session, with_test: bool = False) -> dict:
    q = select(StrategyAlert).order_by(StrategyAlert.bar_ts, StrategyAlert.id)
    if not with_test:
        q = q.where(StrategyAlert.strategy.not_in(ON_TRIAL))
    alerts = [a.to_dict() for a in db.scalars(q)]
    for a in alerts:
        a["bar_ts"], a["created_at"] = a["bar_ts"].isoformat(), a["created_at"].isoformat()
    held = {a["symbol"]: a["asset_class"] for a in alerts}
    last: dict[str, float | None] = {}
    for symbol, asset_class in held.items():
        try:
            bars = get_bars(symbol, asset_class, "1d", 5)
            last[symbol] = float(bars["close"].iloc[-1]) if not bars.empty else None
        except Exception:
            log.warning("no last price for %s", symbol, exc_info=True)
            last[symbol] = None
    return paper.record(alerts, last, {s.id: s.name for s in strategies.STRATEGIES} | ON_TRIAL)


@app.get("/api/paper")
def paper_record(db: Session = Depends(get_db)) -> dict:
    """Every live strategy BUY/SELL alert replayed as a pretend trade, to see whether following them makes money.
    Includes the rules on trial; the public track record does not."""
    return _paper(db, with_test=True)


@app.get("/api/track-record")
def track_record(db: Session = Depends(get_db)) -> dict:
    """Public, read-only record: every alert and playbook signal with the time it was given and how it ended.
    Nothing personal (no positions, targets or advice), losses included."""
    rec = _paper(db)
    q = select(SignalRecord).where(SignalRecord.status.in_(("LONG", "SHORT"))).order_by(desc(SignalRecord.bar_ts))
    signals = []
    for r in db.scalars(q):
        d, s = r.to_dict(), r.signal or {}
        signals.append({"symbol": r.symbol, "action": r.status, "bar_ts": d["bar_ts"].isoformat(),
                        "given_at": d["created_at"].isoformat(),
                        "entry_zone": s.get("entry_zone"), "stop_loss": s.get("stop_loss"),
                        "take_profit_1": s.get("take_profit_1"), "take_profit_2": s.get("take_profit_2"),
                        "outcome": r.outcome, "r": r.outcome_r})
    given = [t["entry_given_at"] for t in rec["trades"] if t["entry_given_at"]] + [s["given_at"] for s in signals]
    return {"since": min(given) if given else None, "strategies": rec["summary"], "trades": rec["trades"],
            "playbook": metrics([s["r"] for s in signals if s["r"] is not None]), "signals": signals}


app.state.track_record = track_record  # also shown as plain HTML on the public page (web.py)


@app.websocket("/api/ws")
async def ws(websocket: WebSocket) -> None:
    if settings.auth_mode == "on":
        user = await run_in_threadpool(auth.user_for_token, websocket.cookies.get(auth.COOKIE))
        if user is None:
            await websocket.close(code=1008)
            return
        uid = user.id
    else:
        uid = await run_in_threadpool(auth.owner_id)
    await broadcaster.connect(websocket, uid)
    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        broadcaster.disconnect(websocket)


_dist = Path(settings.frontend_dist)
if _dist.is_dir():
    app.include_router(web.router)
    app.mount("/", StaticFiles(directory=_dist, html=True), name="frontend")
