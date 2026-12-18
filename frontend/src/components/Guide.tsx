interface Props {
  onStartTour: () => void;
}

export default function Guide({ onStartTour }: Props) {
  return (
    <main className="guide" aria-label="Guide">
      <article className="card">
        <div className="card-title">
          <h2>Guide</h2>
          <button className="primary" onClick={onStartTour}>
            Start the tour
          </button>
        </div>

        <h1>What Traderz does</h1>
        <p>
          Traderz watches a list of US stocks, ETFs and crypto pairs. On every closed bar it checks fixed, written rules
          and tells you one of three things: there is a trade setup (with entry, stop and targets), there is nothing to
          do, or a setup was blocked. The rules are code, not opinions: the same data always gives the same answer, and
          every rule can be backtested. An AI model is used only to audit news around a setup; it never decides a
          trade.
        </p>
        <p className="notice">
          Research tool, not investment advice. Signals are not personalised to you. Check every trade yourself and
          never risk money you cannot afford to lose.
        </p>

        <h2>How a decision is made</h2>
        <ol>
          <li>
            <b>Data.</b> Closed bars only: hourly bars for entries, daily bars for the trend. Stocks and ETFs come from
            Alpaca (if keys are set) or Yahoo Finance (development only, can lag); crypto from Kraken.
          </li>
          <li>
            <b>Playbook (hourly).</b> Trade only with the daily trend, buy pullbacks to a value area on quiet volume,
            enter on a high-volume trigger bar. The <i>Playbook checks</i> list shows each gate with its value.
          </li>
          <li>
            <b>Event filter.</b> No new trades into earnings or big macro releases (CPI, FOMC, payrolls).
          </li>
          <li>
            <b>Narrative audit.</b> For unusual setups (filings, earnings, volume spikes, price vs. news divergence) the
            news is checked for hype or manipulation. A high risk score vetoes the trade. Without an API key this runs
            as a simulated rule-based audit.
          </li>
          <li>
            <b>Risk engine.</b> Rejects setups with too little reward for the risk, and sizes the position so one stop
            loss costs a fixed share of the account (default 1% of 10,000 USD, set in the settings).
          </li>
          <li>
            <b>Output.</b> The result is stored, pushed to this page live and, if configured, sent to Telegram.
          </li>
        </ol>

        <h2>The screen</h2>
        <dl className="glossary">
          <dt>Watchlist</dt>
          <dd>
            Every symbol with its last price, change since the previous daily close and its latest status. Click{" "}
            <b>Edit</b> to add a ticker (for example TSLA, VWCE.DE for Xetra, SOL/USD for crypto, ^NDX for an index;
            choose Stock or ETF for plain tickers) or remove one with ×. A new ticker is only added if price data is
            found for it. Removing a symbol keeps its past signals and alerts.
          </dd>
          <dt>Chart</dt>
          <dd>
            Candles with volume, EMA 20 (orange) and EMA 200 (purple). Switch 1h/1d at the top. When there is a setup,
            the entry band, stop loss and both take-profit levels are drawn as lines. Times follow your computer's
            time zone.
          </dd>
          <dt>Decision</dt>
          <dd>
            The status of the selected symbol, the reasons, and for a setup the trade ticket: what to do, where to
            enter, stop, targets, reward-to-risk, confidence, size and the three ways the trade could fail.
          </dd>
          <dt>Playbook checks</dt>
          <dd>Each entry gate of the hourly playbook, passed or failed, with the measured value and threshold.</dd>
          <dt>Technical analysis (daily)</dt>
          <dd>
            Below the chart: four classic strategies with what to do now for the selected symbol: BUY (just turned on),
            SELL (just turned off), HOLD (stay in) or WAIT (stay out), with the exact price that would change the state.
            N/A means the symbol does not have enough history yet (for example a recent IPO).
          </dd>
          <dt>What to do now</dt>
          <dd>
            The box on top of the technical analysis sums up the four rules in one action: <b>BUY / HOLD</b> (3-4 rules
            long, trend up: holding or buying with a stop fits the rules), <b>HOLD</b> (2 long: keep what you own, don't
            add), <b>WAIT</b> (1 long: don't buy yet), <b>STAY OUT</b> (none long). It also names the exact daily close
            that would trigger the next sell or buy signal. It is based on the last closed day and changes at most once
            a day.
          </dd>
          <dt>Market days banner and calendar</dt>
          <dd>
            Above the chart: high-impact days in the next three days (quad witching and index rebalances, Fed rate
            decisions, earnings of your stocks), each with what it means and what to do. The Analysis tab lists the next
            30 days, including monthly option expiries, US and Xetra holidays and short days. Fed dates come from the
            Fed's published schedule; earnings dates from Yahoo Finance (or Finnhub with a key).
          </dd>
          <dt>News</dt>
          <dd>The latest headlines for the selected symbol, under the decision panel (Yahoo Finance, or Finnhub with a key).</dd>
          <dt>Market regime</dt>
          <dd>
            On the Analysis tab: is the broad market a tailwind or a headwind for new buys? Four checks on daily closes:
            S&P 500 above or below its 200-day average (trend), RSI(14) (momentum; above 70 don't chase, below 30
            rebounds are likely but fragile), equal-weight vs cap-weight S&P 500 (breadth: does the average stock keep up
            or only the giants?) and the VIX (above 20: smaller tranches). Plus EUR/USD for buying in euros.
          </dd>
          <dt>Buy plan</dt>
          <dd>
            Under the chart, for the selected symbol: buy in thirds instead of all at once. 1/3 now (only while the price is
            above its 200-day average and the market regime is not a headwind), 1/3 and 1/3 as limit orders at the next support zones (55-day low, 200-day average,
            52-week low). Add on a daily close above the 55-day high. The idea is wrong on a weekly close below the 52-week
            low minus 2 ATR. The size line says how much of your capital fits in the position if you risk 1% of it, and for
            USD assets bought in EUR how the exchange rate adds risk. All levels are recalculated from prices every day.
          </dd>
          <dt>Chart reading</dt>
          <dd>
            Under the chart: what an analyst would say looking at the daily chart, computed from the prices, no picture
            needed. Support and resistance come from past turning points (a swing high or low that stands out by at
            least 1 ATR); nearby turning points are grouped and counted as touches. It names the structure (higher
            highs and lows = uptrend), the range the price sits in, and the last events: a <b>breakout</b> or{" "}
            <b>breakdown</b> (a close beyond a level), a <b>false breakout</b> (back inside within three days), a{" "}
            <b>sweep</b> (the high or low pierces a level but the close comes back) and RSI <b>divergences</b>. The
            commentary is written in Spanish from those numbers only. Pick <b>Chart reading</b> under the chart to draw
            the levels and marks.
          </dd>
          <dt>Exit plan</dt>
          <dd>
            For each position: a starting stop 2 ATR below the buy price, target 1 at 2x that risk (sell part, move the
            stop to the buy price) and target 2 at 3x, and a trailing stop 3 ATR below the highest close since you bought
            that only moves up. It says SELL, TAKE PROFIT or HOLD on the last daily close.
          </dd>
          <dt>Alerts</dt>
          <dd>
            After each scan: stop hit, target reached, "What to do now" changed, earnings within two days for something
            you own, a gap of 3% or more, big market days today or tomorrow, and a holding that drifted more than 5 percentage
            points from its target weight. Each fires once, in the app, as a desktop
            notification if switched on, and on Telegram if configured. Strategy BUY/SELL signals are listed below them.
          </dd>
          <dt>Chart tools</dt>
          <dd>
            <b>Measure</b>: click a start and an end point on the chart to see the change in percent and price, and
            the number of bars and days between them (Esc to stop). <b>Indicators</b>: switch EMA 20/50/200, SMA 50/200,
            Bollinger Bands, volume, and RSI or MACD in their own panels; the choice is remembered. <b>USD / EUR</b>:
            shows the chart in the other currency, converted with each day's EUR/USD rate.
          </dd>
          <dt>What the next daily close can change</dt>
          <dd>
            A preview inside the same box: if the next day closes above the buy level, below the sell level, or in
            between, which rule turns and what the verdict becomes. Nothing else can change the verdict that day.
          </dd>
          <dt>Chart signals</dt>
          <dd>
            The chart opens on daily bars, the same bars the rules use. Green ▲ Buy and red ▼ Sell arrows mark where a
            rule turned on or off at the day's close; pick the rule under the chart (Trend, Momentum, Breakout, RSI2).
            Dashed lines show the closes that would trigger the next signal ("Buy signal above", "Sell signal below").
            For an hourly setup the entry zone, stop loss and targets are drawn too. The 1h view shows the lines but no
            arrows.
          </dd>
          <dt>Analysis tab</dt>
          <dd>
            The same four strategies for every symbol in one table, with the consensus (how many are long). Click a row
            for the guidance and price levels, or "Chart" to open the symbol on the dashboard. A tag such as{" "}
            <b>SELL today · RSI(2) pullback</b> next to the verdict means one rule changed state on the last close
            while the overall verdict (which follows the majority of the rules) stayed the same.
          </dd>
          <dt>Portfolio tab</dt>
          <dd>
            Enter what you own (symbol, quantity, buy price, date). Each position shows its value, profit or loss and
            what the daily rules say: keep it, don't add, or consider selling, with the close that would turn the rules
            negative. Totals are per currency. The dashboard shows the same line under the chart for a symbol you own.
            Positions are stored only in your own database.
          </dd>
          <dt>Signal feed</dt>
          <dd>Playbook setups (LONG, SHORT, VETOED) and how they ended: TP1, stop loss or not filled.</dd>
          <dt>Strategy alerts</dt>
          <dd>
            Every BUY or SELL from the daily strategies, newest first. Also sent to Telegram if configured. Click{" "}
            <b>Alerts: off</b> in the header to get a desktop notification for each new alert in this browser (the tab
            must stay open; your browser asks for permission once).
          </dd>
          <dt>Scan now</dt>
          <dd>
            Runs the whole pipeline immediately. Otherwise it runs every 15 minutes: stocks, ETFs and indices while
            their exchange is open (US symbols on NYSE hours, .DE symbols on Xetra hours), crypto around the clock.
          </dd>
          <dt>Performance</dt>
          <dd>
            Backtest of each daily strategy per symbol against buy and hold, plus the live track record of the
            playbook signals in R (multiples of the risk taken).
          </dd>
        </dl>

        <h2>Statuses</h2>
        <dl className="glossary">
          <dt>LONG / SHORT SIGNAL</dt>
          <dd>All rules passed. Follow the ticket: enter inside the band, place the stop, take profit at TP1/TP2.</dd>
          <dt>NO TRADE</dt>
          <dd>At least one rule failed. The reasons say which one. Doing nothing is the normal state.</dd>
          <dt>BLOCKED: EVENT</dt>
          <dd>A setup existed, but earnings or a macro release are too close.</dd>
          <dt>VETOED: NARRATIVE</dt>
          <dd>The news audit found a high manipulation or hype risk. Tracked as if taken to measure the veto.</dd>
          <dt>REJECTED: RISK</dt>
          <dd>Reward-to-risk too low or position size not allowed.</dd>
          <dt>NOT SCANNED</dt>
          <dd>The symbol has not been evaluated since the app started. Press Scan now.</dd>
        </dl>

        <h2>The daily strategies</h2>
        <table className="table">
          <thead>
            <tr>
              <th>Strategy</th>
              <th>Buy when</th>
              <th>Sell when</th>
            </tr>
          </thead>
          <tbody>
            <tr>
              <td>Trend filter (200-day SMA)</td>
              <td>Daily close above the 200-day average</td>
              <td>Daily close below it</td>
            </tr>
            <tr>
              <td>Time-series momentum</td>
              <td>Month end: 12-month return positive</td>
              <td>Month end: 12-month return negative</td>
            </tr>
            <tr>
              <td>Donchian breakout (55/20)</td>
              <td>Close above the prior 55-day high</td>
              <td>Close below the prior 20-day low or 2x ATR stop</td>
            </tr>
            <tr>
              <td>RSI(2) pullback</td>
              <td>Above the 200-day average and 2-day RSI at 5 or lower</td>
              <td>First close above the 5-day average</td>
            </tr>
          </tbody>
        </table>
        <p>
          What the research says: studies that correct for testing thousands of rules find that simple indicator rules
          lost most of their edge on stock indices after trading costs. Trend filters mainly reduce deep drawdowns
          rather than beat the market. That is why each strategy shows its own backtest per symbol and why several
          strategies agreeing (e.g. 3/4 long) is more useful than any single one. A BUY means the rule's conditions are
          met, not that it will beat buy and hold: in rising markets these rules usually earn less than holding, in
          exchange for smaller drawdowns. Check the Performance tab for the symbol before acting.
        </p>

        <h2>How to use it</h2>
        <ol>
          <li>Open the Analysis tab for the overview of every symbol, and check the alert feed.</li>
          <li>Enter what you own in the Portfolio tab to see what to do with each position.</li>
          <li>Click a symbol. Read the decision, then the playbook checks and the daily strategies.</li>
          <li>Only act on a LONG/SHORT ticket or a strategy BUY you have checked in the backtest.</li>
          <li>Put the stop in immediately. Risk a small, fixed share of the account per trade.</li>
          <li>Review Performance weekly. Stop using a rule that does not hold up.</li>
        </ol>

        <h2>Settings</h2>
        <p>
          Configured in <code>backend/.env</code> (copy <code>.env.example</code>), then run <code>redeploy.bat</code>:
          the starting watchlist (<code>WATCHLIST_STOCKS</code>, <code>WATCHLIST_ETFS</code>, <code>WATCHLIST_INDICES</code>, <code>WATCHLIST_CRYPTO</code>; Xetra tickers end in .DE and are quoted in EUR; only used while the saved watchlist is empty, afterwards edit it on the dashboard), account size and risk per trade, <code>BASE_CURRENCY</code> (EUR), <code>REBALANCE_BAND_PP</code> (5) and <code>PLAN_RISK_PCT</code> (1), Alpaca keys (better data and paper trading), Finnhub (news, earnings), Telegram bot, audit provider
          and monthly AI budget.
        </p>
      </article>
    </main>
  );
}
