# 🏗️ Technical Architecture

The Nexus Equity Terminal is a Streamlit application (`app.py`) backed by a standalone forecasting package (`forecasting/`). The forecasting package has no Streamlit dependency, so it is unit-tested and runnable from the command line (`scripts/backtest.py`).

## 1. Layers

1. **Presentation (`app.py`):** custom HTML/CSS dark terminal, Plotly charts, seven tabs: Search & Analyze, AI Analysis, Market Comparison, Valuation Model, Industry Ranking, Gold & Silver, India Markets. `formatting.py` handles currency display (₹ with lakh/crore grouping).
2. **Market data:**
   - `app.py` fetches quotes and fundamentals for LLM context from Yahoo Finance (`v7/quote` with cookie/crumb, `v8/chart` fallback, `v10/quoteSummary`, Finviz and `yfinance` as last resorts).
   - `forecasting/data.py` fetches full daily history from the `v8/chart` endpoint (no crumb needed), falling back to `yfinance`, and cleans it (non-positive prints, duplicate days, single-day bad ticks).
   - `load_asset` converts COMEX metals to INR where an asset defines `fx_symbol`, and lags drivers from markets that close after the target's (US data for Indian assets).
   - Briefs record the company's reporting currency from Yahoo, and DCF figures are shown in it (INR in crore).
   - TLS certificates are verified. `NEXUS_INSECURE_SSL=1` disables verification for networks that intercept TLS.
3. **LLM brief:** `llm.generate` tries Groq first (`DEFAULT_GROQ_MODELS`, override with `NEXUS_GROQ_MODELS`), then Hugging Face Inference Providers with provider `auto` (`DEFAULT_HF_MODELS`, override with `NEXUS_LLM_MODELS`), moving to the next model when one is unavailable. The JSON reply is validated into the `AnalystBrief` Pydantic model and persisted in SQLite (`nexus_v2.db`).
4. **Forecasting (`forecasting/`):** see below.
5. **Pilot (`pilot/`):** access-code gate (`auth.py`), a store that writes to a private GitHub repository or local files (`store.py`), and the forecast ledger and its scoring (`ledger.py`). `scripts/daily_run.py` runs from GitHub Actions on weekdays. See [PILOT.md](PILOT.md).
6. **Valuation:** DCF maths in `fundamentals.py`; the Monte Carlo and sensitivity table in `app.py`. Seeded from reported FCF, a CAPM WACC and revenue growth (`fundamentals.dcf_inputs`).

## 2. LLM pipeline

```mermaid
graph TD
    A[Ticker or company name] -->|Yahoo search| B[Resolved ticker]
    B --> C[Quote, fundamentals, 1y performance]
    C -->|Prompt with JSON schema| D[Llama-3.1-8B-Instruct]
    D -->|Regex JSON extraction| E[Pydantic AnalystBrief]
    E --> F[(SQLite)]
    E --> G[Terminal tabs and PDF export]
```

## 3. Forecasting engine

```mermaid
graph TD
    A[Target daily history] --> C[features.build_features]
    B[Drivers: DXY, 10Y, VIX, S&P 500, other metal] -->|aligned, ffill <= 5 days| C
    C --> D[engine.walk_forward]
    D -->|quarterly purged refits| E[Out-of-sample predictions: model, drift, no-change]
    E --> F[engine.evaluate: MAE, hit rate, Brier, coverage, Diebold-Mariano]
    F --> G{Edge gate}
    G -->|significant and stable| H[Model forecast]
    G -->|otherwise| I[Best baseline forecast]
    E -->|conformal residuals| J[Quantiles and P-higher]
    H --> K[ForecastResult]
    I --> K
    J --> K
```

| Module | Responsibility |
| :-- | :-- |
| `assets.py` | Asset specs (`GC=F`, `SI=F`, Indian indices, USD/INR, INR metals, any equity) and driver definitions with market sessions |
| `data.py` | Download, clean and align histories (`load_panel`) |
| `features.py` | Causal features, EWMA volatility, forward-return targets |
| `engine.py` | Walk-forward backtest, evaluation, significance test, conformal intervals, live forecast |
| `plots.py` | Fan chart, backtest chart, gold/silver ratio chart |

In the app, `cached_panel` and `cached_forecast` cache downloads and backtests for one hour. A first forecast takes about 5–10 seconds per asset and horizon.
