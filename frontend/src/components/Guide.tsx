import Thumb from "./Thumb";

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
            A daily price that is missing is estimated from the hourly prices and marked, until the real one arrives.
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
            Every symbol with its last price, change since the previous daily close and the daily advice ("What to do now"). While there is an hourly setup, it says so too. Click{" "}
            <b>Edit</b> to add a ticker (for example TSLA, VWCE.DE for Xetra, SOL/USD for crypto, ^NDX for an index;
            choose Stock or ETF for plain tickers) or remove one with ×. A new ticker is only added if price data is
            found for it. Removing a symbol keeps its past signals and alerts.
          </dd>
          <dt>Chart</dt>
          <dd>
            Candles with volume, EMA 20 (orange) and EMA 200 (purple). Switch 1h/1d at the top.
            Each volume bar is split into buying (green) and selling (red). <b>The split is an estimate</b>: the price
            sources only send the total, so it is taken from where the candle closed between its low and its high. Point
            at or tap a candle to read its numbers at the top of the chart. The split is not used by any signal.
            <b> 1M</b> and <b>1Y</b> show the last month or year in daily candles, <b>All</b> the whole history in weekly candles
            (loaded the first time you open it). When there is a setup,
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
            A rule shows WAIT with "not enough history" until the symbol has the bars it needs.
          </dd>
          <dt>What to do now</dt>
          <dd>
            The line below the menu is the move for the open asset: <b>Sell</b>, <b>You can buy</b>, <b>Keep it</b> or{" "}
            <b>Wait</b>. It depends on the advice and on whether the asset is in your Portfolio. If your exit plan says the stop is
            reached, the move is Sell as well. Day, Month and Year beside it show the move for each holding time; the outlined one
            is the one you follow. <b>Details</b> opens the full box, <b>Play</b> opens the Game page.
            <br />
            The box on top of the technical analysis sums up the four rules in one action: <b>BUY / HOLD</b> (3-4 rules
            long, trend up: holding or buying with a stop fits the rules), <b>HOLD</b> (2 long: keep what you own, don't
            add), <b>WAIT</b> (1 long: don't buy more, keep what you own), <b>STAY OUT</b> (none long: sell). A sell signal
            of a single rule is not yet a reason to sell. It also names the exact daily close
            that would trigger the next sell or buy signal. It is based on the last closed day and changes at most once
            a day. Three lines below it give advice for one holding time each: <b>Days</b> (the pullback rule, only for broad
            index funds, where it was reliable), <b>Months</b> and <b>Long term</b>{" "}
            (the Month and Year moves of the Game page). Weeks are missing because no rule was reliable there. Pick one line per trade and follow
            it until that line says SELL or STAY OUT.
          </dd>
          <dt>Game</dt>
          <dd>
            Every asset with its move for <b>Day</b>, <b>Month</b> and <b>Year</b>, one open card and its chart. Click a move to
            see its card. Each green light is a rule that says buy. For Day, the closing prices beside the lights switch the next
            one on or off. <b>Got it</b> checks the card and opens the next one: sales first, then assets whose advice changed since
            you last checked them, then the rest. When all are checked, the page lists what there is to do, and you are done until
            the next close. This browser remembers what you checked. Keys: → next card, ↑ and ↓ another asset, D, M and Y the
            holding time.
            <br />
            <b>Sell below:</b> the closing price where the move turns to sell, for Day, Month and Year. It is a level of the rules, not
            a forecast of the best price. Some lights change only at a month end, so the price can have a date, and it moves a little
            until then. Without a price the card says why: broad index funds are always kept for Year, and the pullback light goes off
            when the price rises, not when it falls. For an asset in your Portfolio, Day also shows the stop and targets of your exit
            plan; a close below that stop already means sell.
            <br />
            <b>Credits and auto mode:</b> play with 12,000 of pretend money. Buy and sell on each card, or turn on Auto mode: the app then
            trades your credits by the move you follow for each asset, with 1,000 for each, while its exchange is open. While it is
            on, you cannot trade yourself; what you bought before is sold by the same moves. "Trades" lists every trade, who made it and
            why. No order goes to a broker.
            <br />
            <b>Follow Day, Month or Year:</b> choose once per asset how long you want to hold it. Without a choice you follow Day.
            The Month and Year cards open after the last trading day of the month; prices in between change nothing. Month
            has three lights: higher than 12 months ago, above the 10-month average, and higher 6 months ago than 12 months ago. Two
            mean buy, none means sell. For Year, broad index funds are always kept. Of a stock or cryptocurrency you keep only half
            while the first two lights are off. The three moves can differ: act only on the one you follow. A new asset needs a
            year of prices for Month and Year. In tests since 2000 simply holding index funds earned the most, with losses of up to
            60% on the way. The monthly rule is not proven yet, so the Performance tab records both with pretend money. Alerts and
            the exit plan always follow the daily rules.
          </dd>
          <dt>Market days banner and calendar</dt>
          <dd>
            Above the chart: high-impact days in the next three days (quad witching and index rebalances, Fed rate
            decisions, US inflation and jobs reports, earnings of your stocks), each with what it means and what to do. The Analysis tab lists the next
            30 days, including monthly option expiries, US and Xetra holidays and short days. Fed dates come from the
            Fed's published schedule; earnings dates from Yahoo Finance (or Finnhub with a key), marked "estimated" until the
            company has announced them. For SpaceX and Anthropic the list also has the days when shareholders from before the
            IPO may sell more shares, from the IPO prospectus, and with a cryptocurrency in the watchlist the monthly options
            expiry.
          </dd>
          <dt>News</dt>
          <dd>
            The latest headlines that name the selected symbol, under the decision panel: from Yahoo Finance (or Finnhub with a
            key), MarketWatch, Fox Business, The New York Times, BBC, TechCrunch and CryptoSlate, plus the company's own
            filings with the US authority SEC. NVIDIA, SpaceX, Anthropic, Microsoft, Ethereum and Bitcoin Core also have their
            own channel, marked "official"; companies praise themselves there, so read it as advertising too. If one source is down, the others still show.
            Within 14 days of a US company's results, a line above them shows the date and how much the stock usually moves on
            such days. After an unusually large daily move, another line says whether the company reported or the whole market
            moved, or shows the headlines of that day.
            <br />
            Each headline is marked <b><Thumb up /> Good</b>, <b><Thumb up={false} /> Bad</b> or <b>● Neutral</b> for the selected symbol, with the reason
            (for example "Weak results"). The marks come from word rules, not AI. Neutral means that no rule was sure:
            questions, opinions, comparisons and headlines about other companies. Important news whose direction nobody can tell from
            the headline, such as a new product, a new CEO or a merger, is neutral with its reason. The buttons <Thumb up /> <Thumb up={false} /> ● set your own mark, which
            replaces the app's and counts in the news signal; "Undo" goes back.
          </dd>
          <dt>News dots on the chart</dt>
          <dd>
            Dots along the bottom of the chart mark candles with important news: green thumb up good, red thumb down bad, yellow both, grey
            unclear. A number means several headlines; click the dot to read them. US companies also have their past results
            days, colored by the price move on the first close after them, and their SEC filings of the last four years. New
            products, CEO changes and mergers get the color of the first close after them if the price moved more than on a
            normal day, otherwise grey; other news of that day may be the real reason. Other headlines are saved from December 23, 2026 on, because the news sources only give the last days, so those dots grow
            with time. Switch them off under Indicators. They are information, not a signal.
          </dd>
          <dt>Coming events on the chart</dt>
          <dd>
            Hollow grey dots after the last candle are the next events that matter for the symbol, up to 60 days ahead: Fed,
            inflation, jobs, company results, share releases, expiries and holidays. They stand in their order, not to scale;
            the last dot can hold several. Click one for the date, whether it is set or estimated, the usual move and what to
            do. In our test from 2000 to 2026 no such date told the direction of the price, only that the move can be larger.
          </dd>
          <dt>Size before results</dt>
          <dd>
            Within 14 days of a US company's results, the news panel and the buy plan show the largest share of your capital to
            hold over them: a gap of twice the usual results move then costs about 1% of your capital. In our test about 85 of 100
            results days stayed within twice the usual move, so a larger loss stays possible. It needs at least four past
            results days.
          </dd>
          <dt>News signal</dt>
          <dd>
            Under the advice in the technical analysis and in the News column of the Analysis tab: <b>Good</b> or <b>Bad</b> when
            the marked headlines of the last three days all point one way, <b>Mixed</b> when they disagree, <b>None</b> when there
            are none. The headlines behind it are listed. Headlines that only report a price move don't count, because the
            price rules already see the move. It does not change the advice or the alerts: in tests since 2000, news did not
            help to time buys or sells.
          </dd>
          <dt>Company check</dt>
          <dd>
            Under the news, for US companies: profit on the money invested in it, debt, price against a year of profit, and nine
            yes-or-no checks of its health (Piotroski score), from its own filings with the US authority SEC. It is background,
            not a signal. The checks don't fit banks and insurers, so they get none.
          </dd>
          <dt>Market mood</dt>
          <dd>
            On the Analysis tab: is the news tone, fear (VIX), policy uncertainty and war risk low, normal or high compared
            with the last three years? It is background, not a signal: in tests since 2000 the news, policy and war levels did not
            help to time buys or sells.
          </dd>
          <dt>Market regime</dt>
          <dd>
            On the Analysis tab: is the broad market a tailwind or a headwind for new buys? Four checks on daily closes:
            S&P 500 above or below its 200-day average (trend), RSI(14) (momentum; above 70 don't chase, below 30
            rebounds are likely but fragile), equal-weight vs cap-weight S&P 500 (breadth: does the average stock keep up
            or only the giants?) and the VIX (above 20: smaller tranches). Plus EUR/USD for buying in euros. The{" "}
            <b>10/20-day light</b> below them is only for breakout trades and changes nothing else.
          </dd>
          <dt>Setups tab (on trial)</dt>
          <dd>
            Once a day, after the US close, the app searches about 3,700 US stocks for two setups of the trader
            Qullamaggie: breakouts and episodic pivots. Each one becomes a pretend trade, next to random stocks bought on
            the same days. As fixed rules both lost money in a test since 2005, so they give no alert and are not part of
            the advice. His third setup, selling vertical rises short, is left out: a loss can be larger than the
            position. Instead, a stock on your list that rises 50% or more in five days gets a <b>Vertical rise</b> warning.
          </dd>
          <dt>Buy plan</dt>
          <dd>
            Under the chart, for the selected symbol: buy in thirds instead of all at once. 1/3 now (only while the price is
            above its 200-day average and the market regime is not a headwind), 1/3 and 1/3 as limit orders at the next support zones (55-day low, 200-day average,
            52-week low). Add on a daily close above the 55-day high. The idea is wrong on a weekly close below the 52-week
            low minus 2 ATR. The size line says how much of your capital fits in the position if you risk 1% of it, and for
            USD assets bought in EUR how the exchange rate adds risk. All levels are recalculated from prices every day.
          </dd>
          <dt>New listings (recent IPOs)</dt>
          <dd>
            The daily rules need 56 to 253 sessions. Before that, a stock such as ANT or SPCX gets a new-listing reading:
            the first day's range, the range since the listing, the 10 and 20-day averages once they exist, and whether
            the close is at a new high since listing, stretched (more than 2 ATR above the 20-day average) or below the
            first day's low. The buy plan uses two halves (on a close above the high since listing, and at the 20-day
            average or the first day's high) with a stop below the low since listing. The card lists the date each rule
            gets enough history. Averages longer than the history (for example the EMA 200) are not drawn. These checks
            have no backtest behind them: keep positions small.
          </dd>
          <dt>Chart reading</dt>
          <dd>
            Under the chart: what an analyst would say looking at the daily chart, computed from the prices, no picture
            needed. Support and resistance come from past turning points (a swing high or low that stands out by at
            least 1 ATR); nearby turning points are grouped and counted as touches. It names the structure (higher
            highs and lows = uptrend), the range the price sits in, and the last events: a <b>breakout</b> or{" "}
            <b>breakdown</b> (a close beyond a level), a <b>false breakout</b> (back inside within three days), a{" "}
            <b>sweep</b> (the high or low pierces a level but the close comes back; a trader-community hypothesis, not
            a validated signal) and RSI <b>divergences</b>. The
            commentary is written from those numbers only. Open <b>Rule details</b> under the chart and pick{" "}
            <b>Chart reading</b> to draw the levels and marks.
          </dd>
          <dt>Chart patterns</dt>
          <dd>
            The app looks for 52 named patterns, such as W, head and shoulders, flag, pennant, triangle and hammer. Their names stand at
            the top of the chart, with the closes that decide them: <b>1h</b> uses hourly candles, <b>1d</b>, <b>1M</b> and{" "}
            <b>1Y</b> daily ones (1M what started in the last 30 days, 1Y the large patterns of the last 12 months) and{" "}
            <b>All</b> weekly ones. The button <b>Chart patterns</b> under the chart hides them. The <b>Patterns</b> tab lists what is open on your watchlist and
            has the library: a drawn example of each pattern, what confirms and cancels it, how it did in our test, and real
            cases from your symbols. On 116 markets since 2000, confirmed patterns reached their target about as often as
            random days did, so they are information and never change the advice.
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
            Bollinger Bands, volume (split into buying and selling), and RSI or MACD in their own panels; the choice is remembered. <b>USD / EUR</b>:
            shows the chart in the other currency, converted with each day's EUR/USD rate.
            <b>H-line, Ray, Trend, V-line</b>: pick a tool, then click or tap the chart (a trend line takes two clicks, or
            press and drag). Click or tap a line to select it: drag it or its end points to move it, pick a color, or
            press Delete. Lines are saved for each symbol; horizontal lines show in every view, the others on the
            candles (hourly, daily or weekly) they were drawn on.
          </dd>
          <dt>What the next daily close can change</dt>
          <dd>
            A preview inside the same box: if the next day closes above the buy level, below the sell level, or in
            between, which rule turns and what the verdict becomes. Nothing else can change the verdict that day.
          </dd>
          <dt>Chart signals</dt>
          <dd>
            The chart shows the same move as the Game page, for the holding time you follow. The line under it says what to
            do now. Green ▲ Buy and red ▼ Sell arrows mark the closes where that move turned to buy or sell; auto mode
            follows the same moves. The dashed lines <b>Buy above</b> and <b>Sell below</b> are the closes that turn it next. No line means that no
            price decides it, or that the price is past it already and only the day of the decision is missing; the text then names that day. A short pullback in an uptrend can also turn the Day move to buy, without a fixed price.
            If you own the asset, only the sell line shows. Arrows show on daily candles only.
          </dd>
          <dt>Rule details</dt>
          <dd>
            The button under the chart shows the arrows of one rule at a time (Trend, Momentum, Breakout, RSI2), the closes
            that switch the next rule on or off, and the entry zone, stop loss and targets of an hourly setup. One rule alone is not
            the advice.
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
            Positions are stored only in your own database. <b>You against the S&amp;P 500</b> shows what the same money would be
            worth in an S&amp;P 500 fund bought on the same days; it needs the buy date.
          </dd>
          <dt>Simulation</dt>
          <dd>
            Its own tab, only pretend money. "Your trades": the credits of the Game page as a table. "The app trades": 1,000 for each
            asset on your watchlist and each holding time, traded by the Day, Month and Year moves of the Game page, next to
            buying once and holding.
          </dd>
          <dt>Model portfolios (test)</dt>
          <dd>
            On the Performance tab: four portfolios of well-known investors with pretend money, what each owns now and how it does
            against the S&amp;P 500. Not advice.
          </dd>
          <dt>Signal feed</dt>
          <dd>Experimental 1-hour playbook setups (LONG, SHORT, VETOED): they lost money in the test on stocks and funds. The list shows how they ended: stop loss, TP1 (half sold there, rest back at entry), TP2 or not filled.</dd>
          <dt>Strategy alerts</dt>
          <dd>
            Every BUY or SELL from the daily strategies, newest first. Also sent to Telegram if configured. Click{" "}
            <b>Alerts: off</b> in the header to get a desktop notification for each new alert in this browser (the tab
            must stay open; your browser asks for permission once).
          </dd>
          <dt>Read aloud</dt>
          <dd>
            Tick <b>Read aloud</b> in the Technical analysis card and each asset you open is summed up by voice: what to
            do now, why, which price would change it and what is coming up. In full once a day or when the verdict
            changes, otherwise in one line. <b>Day</b>, <b>Week</b> and <b>Month</b> choose the parts: month is the long-term trend (last
            finished month against its 10-month average), week is last week's change, high and low. Both are background,
            only the day part says what to do, and each speaks by itself once per week or month. <b>Play summary</b>{" "}
            reads every ticked part at any time. The voice belongs to your browser or
            device; it repeats what the rules say and is not a forecast.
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
          <dd>All rules passed. Follow the ticket: enter inside the band, place the stop, sell half at TP1, move the stop to the entry, sell the rest at TP2.</dd>
          <dt>NO TRADE</dt>
          <dd>At least one rule failed. The reasons say which one. Doing nothing is the normal state.</dd>
          <dt>BLOCKED: EVENT</dt>
          <dd>A setup existed, but earnings (today or in the next 2 days) or a macro release (within 4 hours) are too close.</dd>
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
        <h2>Indicators: what they measure</h2>
        <dl className="glossary" aria-label="Indicator definitions">
          <dt>RSI (14)</dt>
          <dd>
            RSI = 100 − 100 / (1 + RS), where RS = average gain / average loss over 14 days, smoothed the Wilder way
            (each new day counts 1/14). Above 70 = overbought, below 30 = oversold. A high RSI alone is no reason to
            sell short: in strong trends it stays high for weeks.
          </dd>
          <dt>MACD (12, 26, 9)</dt>
          <dd>MACD = EMA 12 − EMA 26 of the close; signal line = EMA 9 of the MACD; histogram = MACD − signal.</dd>
          <dt>ATR (14 or 20)</dt>
          <dd>
            Average of the true range: the largest of high − low, |high − previous close| and |low − previous close|.
            Unlike the plain high-low range it counts overnight gaps. Used here for stops, zones and sizing.
          </dd>
          <dt>VIX</dt>
          <dd>
            The market's expected S&P 500 volatility over the next 30 days, derived from SPX option prices and stated
            as an annual percentage, not a daily move (VIX 20 ≈ 20% a year ≈ 1.3% a day). The European equivalent is
            the VSTOXX.
          </dd>
          <dt>Breadth</dt>
          <dd>
            Whether the average stock keeps up with the index (here: equal-weight RSP vs cap-weight SPY). It describes
            an index, so it does not apply to a single stock. Its weakness: a breadth divergence can last for months
            without the index falling.
          </dd>
          <dt>EUR/USD (and why no DXY)</dt>
          <dd>
            The dollar index DXY is 57.6% euro (yen 13.6%, pound 11.9%, Canadian dollar 9.1%, Swedish krona 4.2%, Swiss
            franc 3.6%) and its basket was changed only once, in 1999, so it leaves out China and Mexico. Buying from
            EUR, EUR/USD says almost the same thing and is the rate you actually pay, so the app shows only EUR/USD.
          </dd>
          <dt>Not in the app, on purpose</dt>
          <dd>
            <b>Yield curve</b>: reflects rate expectations and the business cycle, not credit risk. Macro context, not a
            timer: the 10-year minus 3-month curve was inverted from 25 Oct 2022 to 12 Dec 2024 (534 trading days, the
            longest run in that series) and no recession followed. <b>High-yield spreads</b> are the credit-risk
            gauge. <b>Gamma / dealer positioning</b> is an estimate, not an observation: open interest does not show who
            is long, so providers assume dealers are long calls and short puts and get different numbers. Monthly
            expiries also matter less now that same-day (0DTE) options were 59% of SPX volume in 2025. <b>Forward
            P/E</b> rests on analyst estimates, which lean optimistic; compare it with trailing P/E.
          </dd>
          <dt>Liquidity sweeps and "traps"</dt>
          <dd>
            A trader-community idea with no academic validation found. The chart reading shows them as a hypothesis to
            check, never as a signal on their own.
          </dd>
        </dl>

        <h2>Evidence and limits</h2>
        <ul aria-label="Evidence">
          <li>
            <b>Moving-average trend filters are the best-supported rule, mainly for risk.</b> Faber's 10-month average
            (close to the 200-day) on a 5-asset portfolio, 1973–2011: 11.12% a year at 7.00% volatility and −9.56% max
            drawdown, against 9.92%, 10.14% and −46% for buy and hold. On the S&P 500 alone the gain is smaller:
            10.18% vs 9.57% a year, with volatility 11.79% vs 15.80%. In sideways markets it whipsaws (false entries
            and exits).
          </li>
          <li>
            <b>Technical analysis in general: mixed.</b> Park & Irwin (2007) reviewed 95 modern studies: 56 positive,
            20 negative, 19 mixed, most with problems such as data snooping or rules picked after the fact. In 12 US
            futures markets, the large profits of 1978–1984 were no longer there in 1985–2003.
          </li>
          <li>
            <b>How this app tests a rule:</b> parameters fixed before testing (the published defaults, never tuned to a
            symbol), the last 30% of the history reported as out of sample, fees and slippage on every trade (taxes not
            included), and always compared with buy and hold on drawdown and Sharpe, not return alone. Changing a
            parameter (say RSI 13 instead of 14) until a backtest "works" is overfitting.
          </li>
          <li>
            In rising markets these rules usually earn less than holding, in exchange for smaller drawdowns. Several
            rules agreeing (3 of 4 long) is more useful than any single one. Check the Performance tab for the symbol
            before acting.
          </li>
        </ul>
        <p className="muted small">
          Sources:{" "}
          <a href="https://www.juniata.edu/offices/juniata-voices/media/andrew-and-castro.pdf" target="_blank" rel="noreferrer">
            Faber's results updated to 2011 (Juniata Voices)
          </a>
          ,{" "}
          <a href="https://ideas.repec.org/a/bla/jecsur/v21y2007i4p786-826.html" target="_blank" rel="noreferrer">
            Park & Irwin 2007
          </a>
          ,{" "}
          <a href="https://ageconsearch.umn.edu/record/14771" target="_blank" rel="noreferrer">
            Park & Irwin, US futures 1978–2003
          </a>
          ,{" "}
          <a href="https://www.ice.com/publicdocs/ICE_USDX_Brochure.pdf" target="_blank" rel="noreferrer">
            ICE U.S. Dollar Index
          </a>
          ,{" "}
          <a href="https://eco3min.fr/en/t10y3m-2022-2024-longest-inversion-since-1980/" target="_blank" rel="noreferrer">
            10y−3m inversion 2022–2024
          </a>
          ,{" "}
          <a
            href="https://ir.cboe.com/news/news-details/2026/Cboe-Global-Markets-Reports-Trading-Volume-for-December-and-Full-Year-2025/default.aspx"
            target="_blank"
            rel="noreferrer"
          >
            Cboe 2025 volume (0DTE 59%)
          </a>
          . Education, not personal financial advice.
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
