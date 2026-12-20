<div align="center">

<img src="https://capsule-render.vercel.app/api?type=waving&color=0:0d1218,50:1b2b50,100:3b83f6&height=220&section=header&text=Nexus%20Equity%20Terminal&fontSize=42&fontColor=ffffff&animation=twinkling&fontAlignY=35&desc=AI%20Equity%20Research%20%7C%20LLaMA%203.1%20%7C%20Validated%20Gold%20%26%20Silver%20Forecasts&descSize=16&descAlignY=55&descColor=cccccc" alt="Nexus Equity Terminal Banner" width="100%">

**Quantitative equity research terminal: LLaMA 3.1 analyst briefs, DCF valuation, and walk-forward-validated probabilistic price forecasts for stocks, gold and silver.**

<p align="center">
  <a href="https://eq-analytics-terminal-9fzcnlsq5nbp4pf8ukgc98.streamlit.app/"><img src="https://img.shields.io/badge/Live_Demo-Streamlit_Cloud-FF4B4B?style=for-the-badge&logo=streamlit&logoColor=white" alt="Live Demo"></a>
  <a href="https://github.com/RishabJainhub/eq-analytics-terminal"><img src="https://img.shields.io/badge/Python-3.11+-3776AB?style=for-the-badge&logo=python&logoColor=white" alt="Python"></a>
  <a href="https://github.com/RishabJainhub/eq-analytics-terminal"><img src="https://img.shields.io/badge/scikit--learn-F7931E?style=for-the-badge&logo=scikitlearn&logoColor=white" alt="scikit-learn"></a>
  <a href="https://github.com/RishabJainhub/eq-analytics-terminal"><img src="https://img.shields.io/badge/Meta_LLaMA-3.1--8B-047ED6?style=for-the-badge&logo=meta&logoColor=white" alt="Meta LLaMA 3.1"></a>
  <a href="https://huggingface.co/"><img src="https://img.shields.io/badge/Hugging_Face-Inference-FFD21E?style=for-the-badge&logo=huggingface&logoColor=black" alt="Hugging Face"></a>
  <a href="https://github.com/RishabJainhub/eq-analytics-terminal"><img src="https://img.shields.io/badge/License-MIT-green?style=for-the-badge" alt="License"></a>
</p>

<p align="center">
  <a href="https://eq-analytics-terminal-9fzcnlsq5nbp4pf8ukgc98.streamlit.app/">
    <img src="demo.gif" alt="Nexus Terminal Demo Walkthrough" width="90%" style="border-radius: 12px; border: 1px solid #3b82f6; box-shadow: 0 0 24px rgba(59, 130, 246, 0.45);">
  </a>
</p>

</div>

---

## ⚡ Executive Summary

The **Nexus Equity Terminal** combines LLM-generated equity research, deterministic valuation, and statistically validated price forecasting in one Streamlit app:

- 🧠 **AI analyst briefs:** live Yahoo Finance fundamentals are turned into a structured research brief (business model, risks, bull/bear case, competitive scores, DCF seeds) by an open LLM (Groq, with Hugging Face as fallback), validated against a strict Pydantic schema. Financial health and risk scores and the DCF inputs are computed from reported financials, not guessed by the model, and every computed score shows its inputs.
- 🇮🇳 **India markets desk:** NIFTY 50, SENSEX, NIFTY Bank, USD/INR, and gold (₹/10 g) and silver (₹/kg) forecasts. NSE/BSE stocks get Indian drivers (NIFTY, India VIX, USD/INR), ₹ pricing with lakh/crore formatting, and INR-denominated DCFs.
- 🥇 **Gold & silver forecasting desk:** probabilistic 1-day to 1-month forecasts for COMEX gold and silver with calibrated 50/80/90% ranges and P(higher), using the US dollar index, 10Y yield, VIX, S&P 500 and the gold/silver ratio as drivers.
- 📈 **Backtest-gated forecasts for any ticker:** every forecast comes with a walk-forward backtest against random-walk baselines. The model is only used when it beats them with statistical significance in two separate test windows; otherwise the terminal says so and shows a calibrated baseline range.
- 💵 **DCF modeller:** two-stage projections seeded from reported free cash flow and a CAPM cost of capital, a value per share compared with the market price, terminal value, a 1,000-trial Monte Carlo over WACC and growth, and a WACC × growth sensitivity matrix.
- 🧪 **Private pilot mode:** personal access codes, a live forecast track record (recorded before the outcome, scored after), in-app feedback and a system-status panel. Data goes to a private repository. See the [Pilot Guide](docs/PILOT.md).
- ⏱️ **Fast research loop:** a full company brief with valuation seeds is generated in under a minute; a 50-company demo dataset loads instantly without an API key.

### Current backtest results (gold & silver)

Out-of-sample, test window Nov 2023 – Nov 2026, reproduced with `python scripts/backtest.py`:

| Asset | Horizon | Model MAE skill vs best baseline | Diebold-Mariano p | Edge confirmed? | 80% range coverage | 90% range coverage |
|:--|:--|--:|--:|:--:|--:|--:|
| Gold | 1 day | +1.1% | 0.02 | No (failed earlier window) | 79.4% | 90.1% |
| Gold | 1 week | +0.6% | 0.36 | No | 79.0% | 89.8% |
| Gold | 1 month | −1.2% | 0.61 | No | 78.2% | 88.4% |
| Silver | 1 day | −0.4% | 0.74 | No | 78.3% | 88.9% |
| Silver | 1 week | −2.4% | 0.90 | No | 81.0% | 91.1% |
| Silver | 1 month | −9.9% | 0.98 | No | 73.1% | 83.7% |

Indian markets (same method, test window Oct/Nov 2023 – Nov 2026):

| Asset | 1-day MAE skill (p) | 1-week MAE skill (p) | 1-month MAE skill (p) | 80% coverage 1d / 1w / 1m |
|:--|--:|--:|--:|--:|
| NIFTY 50 | −0.7% (0.89) | −1.5% (0.82) | −2.1% (0.68) | 78.8% / 78.2% / 78.6% |
| SENSEX | −0.6% (0.85) | +0.3% (0.40) | −1.2% (0.68) | 79.0% / 79.4% / 78.2% |
| NIFTY Bank | −0.6% (0.87) | −1.6% (0.86) | −0.4% (0.54) | 78.6% / 81.0% / 79.9% |
| USD / INR | +1.2% (0.12) | −0.7% (0.75) | −2.0% (0.70) | 81.2% / 79.6% / 82.4% |
| Gold (₹/10 g) | +0.7% (0.20) | −0.2% (0.54) | −4.7% (0.84) | 79.2% / 77.4% / 75.3% |
| Silver (₹/kg) | −0.8% (0.84) | −1.4% (0.80) | −8.5% (0.96) | 78.2% / 79.5% / 71.4% |

**How to read this:** no model has yet shown a *reliable* directional edge over a random walk for gold, silver or the Indian indices, which is consistent with the academic evidence on liquid markets. What the terminal does deliver reliably is **calibrated uncertainty**: its 80% ranges contained the realised price about 80% of the time. Treat the forecasts as risk ranges, not trading signals. The scorecard in the app re-runs this backtest on the latest data every time.

---

## 🏛️ System Architecture

```mermaid
flowchart TD
    subgraph INGESTION ["📥 Market Data"]
        A["Yahoo Finance v8 chart / v7 quote API<br/>(yfinance fallback)"] --> B["Prices, fundamentals"]
        A --> C["Gold & silver futures, DXY, 10Y, VIX, S&P 500"]
    end

    subgraph LLM ["🧠 Research Brief"]
        B -->|Context prompt| G["Meta LLaMA 3.1 8B Instruct"]
        G -->|Pydantic schema validation| H["AnalystBrief"]
    end

    subgraph QUANT ["📊 Forecasting & Valuation"]
        C --> F["Causal feature builder"]
        B --> F
        F --> W["Walk-forward backtest<br/>gradient boosting vs. random walks"]
        W -->|Diebold-Mariano + stability gate| S["Forecast source selection"]
        W -->|Split-conformal residuals| I["Calibrated ranges & P(higher)"]
        H -->|FCF, WACC, g seeds| J["DCF + Monte Carlo + sensitivity"]
    end

    subgraph UI ["🖥️ Streamlit Terminal"]
        H --> L["AI Analysis · Comparison · Ranking"]
        S --> L
        I --> L
        J --> L
        L --> M["Plotly charts & PDF export"]
    end

    style INGESTION fill:#0d1218,stroke:#1e3a5f,color:#fff
    style LLM fill:#0d1218,stroke:#3b82f6,color:#fff
    style QUANT fill:#0d1218,stroke:#7c3aed,color:#fff
    style UI fill:#0d1218,stroke:#10b981,color:#fff
```

---

## 🚀 Key Technical Capabilities

### 1. Validated probabilistic forecasting (`forecasting/`)
- **Causal features only:** volatility-scaled momentum (5–250 days), moving-average distance, RSI, drawdown, volatility regime, month, and driver changes. A unit test rewrites the future and checks that past features are unchanged.
- **Model:** heavily regularised `HistGradientBoostingRegressor` (absolute-error loss) on volatility-standardised forward returns.
- **Walk-forward backtest:** quarterly refits on an expanding window, with training targets purged so none overlaps the test period; scored on the most recent ~3 years plus an earlier ~3-year stability window.
- **Edge gate:** the model is used only if it lowers mean absolute error versus the best baseline (no-change or 10-year drift), the Diebold-Mariano test (Newey-West variance, Harvey-Leybourne-Newbold correction) gives p < 0.05, **and** it also wins in the earlier window.
- **Calibrated ranges:** split-conformal intervals from ~6 years of past out-of-sample errors scaled by current EWMA volatility; realised coverage is reported next to every forecast.

### 2. LLaMA 3.1 research briefs
- Live quote, fundamentals and 1-year price performance plus reported fundamentals are assembled into a prompt for an open LLM (Groq first, Hugging Face Inference as fallback; see `llm.py`).
- Output is parsed and validated against an `AnalystBrief` Pydantic model with retries; results persist to SQLite.

### 3. DCF valuation & Monte Carlo
- Editable WACC, near-term and terminal growth, base FCF and projection length (3–15 years), seeded from reported financials.
- Converts enterprise value to a value per share and shows how far it sits from the market price.
- 1,000-trial Monte Carlo over WACC and growth, plus a 5×5 WACC × growth sensitivity table.

### 4. Cross-company comparison
- Radar profiles, head-to-head scores, a correlation matrix of brief metrics, and sector rankings across analysed or demo companies.

---

## 🛠️ Technology Stack

| Layer | Technologies |
| :--- | :--- |
| **Frontend & UI** | Streamlit, custom dark terminal CSS, Plotly |
| **Forecasting** | scikit-learn (gradient boosting), NumPy, pandas; conformal prediction, Diebold-Mariano testing |
| **LLM** | Meta LLaMA 3.1 8B Instruct via `huggingface_hub.InferenceClient` |
| **Market Data** | Yahoo Finance endpoints (`v8/chart`, `v7/quote`, `v10/quoteSummary`), `yfinance` fallback |
| **Validation & Storage** | Pydantic v2, SQLite |
| **Quality** | pytest (offline synthetic-data tests), flake8, GitHub Actions on Python 3.11 & 3.13 |

---

## 📂 Repository Layout

```
eq-analytics-terminal/
├── app.py                          # Streamlit application (7 tabs)
├── formatting.py                   # Currency formatting (₹ lakh/crore grouping)
├── fundamentals.py                 # Reported fundamentals, computed scores, DCF maths
├── forecasting/                    # Validated forecasting engine (no Streamlit dependency)
│   ├── assets.py                   #   Gold/silver, Indian and equity specs, macro drivers
│   ├── data.py                     #   Yahoo Finance download & cleaning
│   ├── features.py                 #   Causal feature engineering
│   ├── engine.py                   #   Walk-forward backtest, edge gate, conformal ranges
│   └── plots.py                    #   Plotly fan, backtest and ratio charts
├── pilot/                          # Private pilot: access codes, store, forecast ledger, UI
├── scripts/backtest.py             # Command-line backtest report
├── scripts/daily_run.py            # Daily job: record forecasts, score matured ones
├── scripts/make_access_code.py     # Generate pilot access codes
├── tests/                          # Offline tests (forecasting, India, pilot)
├── demo_profiles.json              # 50 pre-computed company briefs for demo mode
├── requirements.txt                # Runtime dependencies (bounded versions)
├── requirements-dev.txt            # + pytest, flake8
├── config/env.example              # Environment variable template
└── docs/                           # Setup, architecture and methodology guides
```

---

## 📚 Technical Documentation

| Guide | Description |
| :--- | :--- |
| [🧪 Pilot Guide](docs/PILOT.md) | Running a private pilot: access codes, track record, feedback |
| [📖 Setup Guide](docs/SETUP.md) | Local installation, tests and Streamlit Cloud deployment |
| [🏗️ Architecture](docs/ARCHITECTURE.md) | Data flow, LLM pipeline and forecasting engine |
| [🔬 Methodology](docs/METHODOLOGY.md) | Forecast validation, conformal ranges, DCF and Monte Carlo |
| [🤝 Contributing Guidelines](CONTRIBUTING.md) | Branching guidelines, PR standards, and testing |

---

## 🚀 Quick Start & Local Setup

### Prerequisites
- Python 3.11+
- HuggingFace API token for LLM briefs ([huggingface.co/settings/tokens](https://huggingface.co/settings/tokens)). Not needed for the gold & silver desk, forecasts or demo mode.

### 1. Clone the Repository
```bash
git clone https://github.com/RishabJainhub/eq-analytics-terminal.git
cd eq-analytics-terminal
```

### 2. Set Up Virtual Environment & Dependencies
```bash
python3 -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate
pip install -r requirements-dev.txt
```

### 3. Configure API Credentials
```bash
export HF_TOKEN="your_huggingface_token_here"
```

### 4. Launch the Terminal
```bash
streamlit run app.py
```

### 5. Test & Backtest
```bash
pytest -q                                   # offline tests
python scripts/backtest.py                  # gold & silver report
python scripts/backtest.py nifty gold_inr   # Indian assets
python scripts/backtest.py RELIANCE.NS AAPL --horizons 5 20
```

---

## 📝 Academic Citation

If you use the Nexus Equity Terminal, its forecasting validation methodology, or its LLM research pipeline in academic research or professional publications, please cite:

```bibtex
@software{jain_nexus_terminal_2026,
  author       = {Jain, Rishab Prakash},
  title        = {Nexus Equity Terminal: LLM Equity Research and Validated Probabilistic Forecasting},
  year         = {2026},
  publisher    = {GitHub},
  url          = {https://github.com/RishabJainhub/eq-analytics-terminal}
}
```

---

<div align="center">

### 👨‍💻 Author & Systems Architect

**Rishab P Jain**  
*AI Generalist & Quantitative Systems Architect*  

🎓 **MSc in Business with Consulting** — Warwick Business School (WBS), University of Warwick  
🎓 **BBA in Strategy & Business Analytics** (First Class with Distinction, CGPA 9.04/10) — Christ University  
💼 **Ex-HPE Business Operations** · Published Author (*IGI Global, 2026*)  

[![LinkedIn](https://img.shields.io/badge/LinkedIn-0077B5?style=for-the-badge&logo=linkedin&logoColor=white)](https://www.linkedin.com/in/rishab-p-jain/)
[![GitHub](https://img.shields.io/badge/GitHub-181717?style=for-the-badge&logo=github&logoColor=white)](https://github.com/RishabJainhub)

---

⭐ **Star this repository if you find it valuable for quantitative finance or AI research.**

</div>
