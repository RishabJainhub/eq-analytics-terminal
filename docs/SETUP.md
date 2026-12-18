# ⚙️ Setup & Deployment Guide

This guide covers running the Nexus Equity Terminal locally for development, and options for cloud deployment.

## Prerequisites
- Python 3.11 or higher
- A HuggingFace access token (only needed for LLM briefs; the gold & silver desk, forecasts and demo mode work without it).

## 1. Local Development Setup

Clone the repository and navigate into it:
```bash
git clone https://github.com/RishabJainhub/eq-analytics-terminal.git
cd eq-analytics-terminal
```

Create and activate a virtual environment (recommended):
```bash
python3 -m venv venv
source venv/bin/activate  # On Windows use `venv\Scripts\activate`
```

Install dependencies (`requirements-dev.txt` adds pytest and flake8):
```bash
pip install -r requirements-dev.txt
```

Set your HuggingFace environment variable. The app calls `meta-llama/Llama-3.1-8B-Instruct` with provider `auto` (the Hugging Face router picks a provider that serves it) and falls back to other open models if it is unavailable. Set `NEXUS_LLM_MODELS="org/model,org/model"` to choose the models and their order.
```bash
export HF_TOKEN="your_huggingface_token_here"
```

Run the Streamlit server:
```bash
streamlit run app.py
```
The terminal will be accessible at `http://localhost:8501`.

Run the tests and a backtest report:
```bash
pytest -q
python scripts/backtest.py
```

If your network intercepts TLS and Python cannot verify Yahoo Finance's certificate, point `SSL_CERT_FILE` at your organisation's CA bundle, or as a last resort set `NEXUS_INSECURE_SSL=1`.

## 2. Cloud Deployment (Streamlit Community Cloud)

**The recommended deployment path is Streamlit Community Cloud:**

1. Commit and push this repository to your GitHub account.
2. Log into [Streamlit Share](https://share.streamlit.io).
3. Click "New App" and select this repository and the `app.py` file.
4. Open the "Advanced Settings" menu during setup and choose Python 3.11 or newer.
5. In the secrets manager, add your HuggingFace token:
   ```toml
   HF_TOKEN = "your_token_here"
   ```
6. Deploy. Dependencies install in a couple of minutes (no PyTorch is needed).
