# 🔬 Methodology

## 1. Forecast validation

Short-horizon prices of liquid assets are close to a random walk, so a forecast is only useful if it is **checked against that random walk out of sample**. Every forecast in the terminal is produced by the following procedure (`forecasting/engine.py`).

### 1.1 Target and features
- Target: the forward log return over *h* trading days, `y_t = log(P_{t+h} / P_t)`, standardised by `σ_t·√h`, where `σ_t` is RiskMetrics EWMA daily volatility (λ = 0.94).
- Features on day *t* use data up to *t* only: volatility-scaled recent returns and 5/20/60/120/250-day momentum, distance from the 50/200-day averages, RSI(14), 1-year drawdown and range position, volatility regime, month, and 5/20-day changes in the drivers. For metals the drivers are the US dollar index, the 10Y Treasury yield (level and change), VIX, the S&P 500 and the other metal, plus the gold/silver ratio's 1-year z-score.

### 1.1a Indian markets
- **Session timing:** NSE closes about 10 hours before US markets. For Indian targets, every driver from a later-closing market (S&P 500, VIX, US yields, dollar index, USD/INR) is lagged so day *t* only sees values dated before *t*. Same-session drivers (NIFTY 50, India VIX) are used as of day *t*. A unit test checks this.
- **Rupee gold and silver:** MCX futures are not available from Yahoo Finance, so gold is COMEX `GC=F` × USD/INR × 10/31.1035 (₹ per 10 g) and silver `SI=F` × USD/INR × 1000/31.1035 (₹ per kg). This is international parity: domestic and MCX prices are higher by customs duty and 3% GST, and the duty rate has changed over time, so compare percentage moves rather than levels.
- **Indian stocks:** NSE (`.NS`) and BSE (`.BO`) tickers use NIFTY 50, India VIX, USD/INR, S&P 500 and VIX as drivers. Ticker search prefers NSE listings, because Yahoo's BSE histories are often incomplete.

### 1.2 Walk-forward backtest
- The model (`HistGradientBoostingRegressor`, absolute-error loss, depth 3, ≥100 samples per leaf) is refit every 63 trading days on all earlier data.
- **Purging:** a training row *i* is used for a block starting on day *s* only if `i + h ≤ s`, so no training target overlaps the test period.
- The most recent 756 days (~3 years) are the headline test window; the 756 days before them form a **stability window**.

### 1.3 Baselines
- **No-change:** the price stays where it is.
- **Drift:** the average *h*-day return of the past ~10 years.

### 1.4 Edge gate
The model's forecast is shown only if, against the better baseline:
1. its mean absolute error is lower in the test window,
2. a one-sided Diebold-Mariano test rejects equal accuracy at 5% (Newey-West variance with *h−1* lags for overlapping targets, Harvey-Leybourne-Newbold small-sample correction), and
3. it also beats the baseline in the stability window.

Otherwise the best baseline's forecast is shown with the message "no proven edge". Requiring two windows guards against picking a lucky horizon when many assets and horizons are tested.

### 1.5 Calibrated ranges and P(higher)
Split-conformal prediction: for each forecast, the standardised out-of-sample errors `(y − ŷ)/σ` of the previous ~1,500 days (only those whose outcome was already known) give the empirical quantiles, which are rescaled by today's volatility. The same residuals give P(higher) as the share of `ŷ + e·σ_now > 0`. The scorecard reports realised 80% and 90% coverage, so calibration can be checked directly.

### 1.6 Limitations
- Silver BeES and other Indian ETFs have too little history for this backtest and are not used.
- Front-month futures series (`GC=F`, `SI=F`) jump at contract rolls; these jumps enter returns.
- Coverage over a 3-year window has sampling error of a few percentage points, more at long horizons (fewer independent outcomes).
- Regime changes (for example a sharp volatility rise) can make ranges too narrow until the volatility estimate catches up.
- Forecasts are statistical estimates, not investment advice.

## 2. LLM research briefs
The LLM receives live quote data plus reported fundamentals (`fundamentals.py`: revenue, margins, free cash flow, debt, cash, ROE, beta, R&D) and must return JSON matching the `AnalystBrief` schema. Pydantic validation rejects malformed output, and the call is retried. The prompt gives placeholders and a scoring rubric rather than example numbers, because models copied example values (every company came back 8/9/8/5).

After the reply, `fundamentals.apply_to_brief` replaces everything that can be measured:
- **Financial health (1–10)** averages net debt / EBITDA, current ratio, FCF margin, ROE and net margin, each mapped linearly onto 0–1 between a weak and a strong threshold.
- **Risk (1–10, 10 = riskiest)** averages beta, debt / equity (negative equity counts as maximum), net debt / EBITDA, net margin and FCF margin.
- Banks and insurers skip cash-flow and leverage measures, which deposits distort.
- Each computed score lists its inputs in the app. Innovation, market position and outlook tone stay AI estimates and are labelled as such, with the model's one-line reason.
- The verdict is stripped of buy/sell/hold ratings, price targets and upside percentages (`neutral_take`), since the backtests show no forecasting edge.

## 3. DCF, Monte Carlo and sensitivity
- Inputs come from reported data where possible: base FCF is the last fiscal year's free cash flow, WACC is CAPM (risk-free rate by currency + beta × 5% equity premium, clamped to 0.5–2.0) blended with an after-tax cost of debt at market-value weights and bounded to 6–15%, near-term growth is recent revenue growth (bounded to −5%…20%), and terminal growth is 2.5% (4.5% for INR), kept at least 3 points below WACC.
- `simulate_dcf` projects *n* years (default 10) with growth fading linearly from the near-term rate to the terminal rate, discounts at WACC and adds a Gordon-growth terminal value (only when WACC > g).
- Enterprise value minus net debt, divided by shares outstanding, gives a value per share that the app compares with the market price. It is skipped when the statements and the share price use different currencies (ADRs), and flagged when FCF was negative or the company is a bank.
- Monte Carlo: 1,000 draws of WACC ~ N(WACC, 0.15·WACC) and g ~ N(g, 0.2·|g| + 0.005), reporting the distribution of values.
- Sensitivity: a 5×5 grid of WACC ± 2% and g ± 1%.
