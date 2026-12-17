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
The LLM receives live quote and fundamentals data and must return JSON matching the `AnalystBrief` schema (scores 1–10, risks, bull/bear case, FCF, WACC, growth). Pydantic validation rejects malformed output, and the call is retried up to 3 times. Figures in the brief come from the model and should be verified against filings.

## 3. DCF, Monte Carlo and sensitivity
- `simulate_dcf` discounts *n* years of FCF growing at *g* at rate WACC, plus a Gordon-growth terminal value (only when WACC > g).
- Monte Carlo: 1,000 draws of WACC ~ N(WACC, 0.15·WACC) and g ~ N(g, 0.2·|g| + 0.005), reporting the distribution of values.
- Sensitivity: a 5×5 grid of WACC ± 2% and g ± 1%.
