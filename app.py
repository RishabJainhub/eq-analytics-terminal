import streamlit as st
import plotly.graph_objects as go
import json, logging, os, re, time
import pandas as pd
import numpy as np
import sqlite3
from pydantic import BaseModel, field_validator, Field
from typing import Dict, List, Optional
from fpdf import FPDF

from forecasting import ASSETS, INDIA_ASSETS, DataUnavailable, equity_spec, fetch_history, load_asset, run_forecast
from html import escape as _html_escape
from forecasting.outlook import build_outlook
from forecasting.plots import backtest_chart, fan_chart, outlook_chart, ratio_chart
import llm
import fundamentals as fund
import market_metrics
from formatting import _indian_group, cur_sym, fmt_money_m, fmt_price
from pilot import ui as pilot_ui

logging.basicConfig(level=logging.INFO, format='%(asctime)s %(levelname)s %(name)s: %(message)s')
log = logging.getLogger('nexus.app')

# Polyfill for st.html in older Streamlit versions
# Strips ALL leading whitespace per line to prevent markdown code-block rendering
def _st_html_polyfill(html_str):
    cleaned = "\n".join(line.lstrip() for line in html_str.split("\n"))
    st.markdown(cleaned, unsafe_allow_html=True)

if not hasattr(st, "html"):
    st.html = _st_html_polyfill

# ─────────────────────────────────────────────
# PAGE CONFIG & ULTRA-PREMIUM STYLING
# ─────────────────────────────────────────────
st.set_page_config(page_title='Nexus Equity Terminal | Capstone', page_icon='⚡', layout='wide', initial_sidebar_state='collapsed')
st.html('''<style>
/* ─────────────────────────────────────────────
 * ULTRA-PREMIUM CONSUMER UI V5 (CRED / SUI INSPIRED)
 * ───────────────────────────────────────────── */

/* Core Typography & Base */
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@300;400;500;600;700;800&family=JetBrains+Mono:wght@400;700&display=swap');

.stApp {
    background: #030303; 
    color: #e4e4e7; /* zinc-200 */
    font-family: "Inter", -apple-system, sans-serif;
    background-image: radial-gradient(circle at 50% 0%, rgba(59, 130, 246, 0.08) 0%, rgba(3, 3, 3, 1) 40%);
    background-attachment: fixed;
}
header {visibility: hidden;}
.st-emotion-cache-16txtl3 {padding-top: 0rem;}
.st-emotion-cache-1jicfl2 {padding: 1rem 1rem;}

/* Top Nav (Minimalist Premium) */
.terminal-nav {
    display: flex; justify-content: space-between; align-items: center; 
    padding: 16px 32px; margin-bottom: 24px;
    background: rgba(10, 10, 10, 0.4);
    backdrop-filter: blur(12px); -webkit-backdrop-filter: blur(12px);
    border-bottom: 1px solid rgba(255, 255, 255, 0.04);
    position: sticky; top: 0; z-index: 999;
}
.nav-brand {
    font-family: "Inter", sans-serif; font-size: 15px; font-weight: 800; 
    color: #ffffff; letter-spacing: 1.5px; text-transform: uppercase;
    background: linear-gradient(90deg, #ffffff, #a1a1aa);
    -webkit-background-clip: text; -webkit-text-fill-color: transparent;
}
.nav-status {
    font-size: 11px; color: #10b981; font-weight: 600; font-family: "Inter", sans-serif; 
    display: flex; align-items: center; letter-spacing: 1px; text-transform: uppercase;
    background: rgba(16, 185, 129, 0.1); padding: 4px 12px; border-radius: 20px;
    border: 1px solid rgba(16, 185, 129, 0.2);
}
.nav-status::before {
    content: ''; display: inline-block; width: 6px; height: 6px; 
    background-color: #10b981; border-radius: 50%; margin-right: 8px; box-shadow: 0 0 8px #10b981;
}

/* Custom Tabs (Pill Segments) */
div[data-testid="stTabs"] {background: transparent;}
div[data-testid="stTabs"] button {
    background-color: transparent !important; color: #71717a !important; 
    border: none !important; border-radius: 100px !important; padding: 10px 20px !important; 
    font-family: "Inter", sans-serif; font-size: 13px !important; font-weight: 600 !important; 
    transition: all 0.3s ease; margin-right: 8px;
}
div[data-testid="stTabs"] button[aria-selected="true"] {
    background-color: rgba(255, 255, 255, 0.08) !important; color: #ffffff !important; 
    box-shadow: 0 4px 12px rgba(0,0,0,0.2) !important;
}

/* Glassmorphic Panels */
.t-panel {
    background: rgba(15, 15, 15, 0.6); 
    border: 1px solid rgba(255, 255, 255, 0.05); 
    border-radius: 24px; padding: 28px; 
    box-shadow: 0 8px 32px rgba(0, 0, 0, 0.3);
    margin-bottom: 24px;
    backdrop-filter: blur(16px); -webkit-backdrop-filter: blur(16px);
}
/* st.container(key="panel_...") gets the same look, so panels can hold widgets */
div[class*="st-key-panel_"] {
    background: rgba(15, 15, 15, 0.6);
    border: 1px solid rgba(255, 255, 255, 0.05);
    border-radius: 24px; padding: 28px;
    box-shadow: 0 8px 32px rgba(0, 0, 0, 0.3);
    margin-bottom: 24px;
}
div.st-key-panel_search { max-width: 800px; margin: 0 auto 24px auto; border-radius: 32px;
    background: rgba(16, 185, 129, 0.03); border-color: rgba(16, 185, 129, 0.1); }
.live-strip { display: grid; grid-template-columns: repeat(6, 1fr); gap: 16px; margin-bottom: 24px; }
@media (max-width: 1100px) { .live-strip { grid-template-columns: repeat(3, 1fr); } }
@media (max-width: 560px) { .live-strip { grid-template-columns: repeat(2, 1fr); } }
.t-panel:hover {
    border-color: rgba(255, 255, 255, 0.08);
}
.t-panel-header {
    font-size: 11px; color: #a1a1aa; text-transform: uppercase; letter-spacing: 2.5px; 
    margin-bottom: 20px; font-weight: 700; font-family: "Inter", sans-serif;
    border-bottom: 1px solid rgba(255, 255, 255, 0.04); padding-bottom: 12px;
}

/* UI Typography Classes */
@keyframes shimmer {
    0% { background-position: -200% center; }
    100% { background-position: 200% center; }
}
@keyframes float {
    0% { transform: translateY(0px); }
    50% { transform: translateY(-10px); }
    100% { transform: translateY(0px); }
}
@keyframes fadeUp {
    0% { opacity: 0; transform: translateY(20px); }
    100% { opacity: 1; transform: translateY(0); }
}

.hero-title {
    font-size: clamp(2.5rem, 6vw, 4.5rem); font-weight: 800;
    line-height: 1.1; letter-spacing: -2px; margin-bottom: 24px;
    background: linear-gradient(90deg, #ffffff 0%, #a1a1aa 20%, #10b981 50%, #a1a1aa 80%, #ffffff 100%);
    background-size: 200% auto;
    color: transparent; -webkit-background-clip: text; background-clip: text;
    animation: shimmer 8s linear infinite, fadeUp 1s ease-out forwards;
}
.hero-subtitle {
    font-size: 18px; color: #a1a1aa; line-height: 1.6; font-weight: 400; max-width: 850px; margin-bottom: 40px;
    animation: fadeUp 1s ease-out 0.2s forwards; opacity: 0;
}

/* Peak Interactive Feature Cards */
.feature-card {
    background: rgba(15, 15, 15, 0.4);
    border: 1px solid rgba(255, 255, 255, 0.05);
    border-radius: 24px; padding: 32px 24px;
    backdrop-filter: blur(12px); -webkit-backdrop-filter: blur(12px);
    transition: all 0.4s cubic-bezier(0.175, 0.885, 0.32, 1.275);
    animation: fadeUp 1s ease-out 0.4s forwards, float 6s ease-in-out infinite;
    opacity: 0; cursor: pointer;
    box-shadow: 0 4px 20px rgba(0, 0, 0, 0.2);
}
.feature-card:nth-child(2) { animation-delay: 0.5s, 0.5s; }
.feature-card:nth-child(3) { animation-delay: 0.6s, 1s; }

.feature-card:hover {
    transform: translateY(-12px) scale(1.02);
    border-color: rgba(16, 185, 129, 0.4);
    box-shadow: 0 20px 40px rgba(16, 185, 129, 0.15), 0 0 20px inset rgba(16, 185, 129, 0.05);
}
.f-icon { font-size: 40px; margin-bottom: 16px; transition: transform 0.3s ease; }
.feature-card:hover .f-icon { transform: scale(1.2) rotate(5deg); }
.f-title { font-size: 14px; font-weight: 700; color: #ffffff; letter-spacing: 2px; margin-bottom: 12px; }
.f-desc { font-size: 13px; color: #a1a1aa; line-height: 1.5; font-weight: 400; }

/* Glass Metric Cards */
.metric-grid {display: grid; grid-template-columns: repeat(auto-fit, minmax(170px, 1fr)); gap: 16px; margin-bottom: 24px;}
.m-card {
    background: linear-gradient(180deg, rgba(255,255,255,0.03) 0%, rgba(255,255,255,0.01) 100%);
    border: 1px solid rgba(255, 255, 255, 0.05); border-radius: 16px; padding: 20px;
    transition: transform 0.2s ease, box-shadow 0.2s ease;
}
.m-card:hover { transform: translateY(-2px); box-shadow: 0 8px 24px rgba(0,0,0,0.4); border-color: rgba(255,255,255,0.1); }
.m-title {font-size: 11px; color: #71717a; text-transform: uppercase; letter-spacing: 1.5px; font-weight: 600; margin-bottom: 8px;}
.m-val {font-size: 32px; font-weight: 800; color: #ffffff; font-family: "Inter", sans-serif; letter-spacing: -1px; line-height: 1;}
.m-sub {font-size: 12px; color: #10b981; display: flex; align-items: center; margin-top: 12px; font-weight: 500;}
.m-sub.warn {color: #fbbf24;}
.m-sub.danger {color: #ef4444;}
.m-card.bull {border-top: 2px solid #10b981;}
.m-card.bear {border-top: 2px solid #ef4444;}

/* Premium Insight Pills & Verdicts */
.verdict-box {
    background: linear-gradient(135deg, rgba(59, 130, 246, 0.1), rgba(139, 92, 246, 0.05)); 
    border: 1px solid rgba(59, 130, 246, 0.2); 
    padding: 24px; border-radius: 16px; margin-bottom: 24px;
    box-shadow: inset 0 0 20px rgba(59, 130, 246, 0.05);
}
.verdict-text {font-size: 18px; color: #ffffff; line-height: 1.6; font-weight: 500; font-family: "Inter", sans-serif;}

.insight-list {list-style: none; padding: 0; margin: 0;}
.insight-item {
    font-size: 14px; color: #d4d4d8; padding: 12px 16px; margin-bottom: 12px; 
    background: rgba(255,255,255,0.02); border: 1px solid rgba(255,255,255,0.04); border-radius: 12px;
    display: flex; align-items: flex-start;
}
.insight-item::before {
    content: '✦'; color: #3b82f6; margin-right: 12px; font-size: 14px; margin-top: 2px;
}

/* Streamlit Widget Overrides (Buttons & Inputs) */
.stButton>button {
    background: #ffffff !important; color: #000000 !important; border: none !important; 
    border-radius: 100px !important; font-weight: 700 !important; font-family: "Inter", sans-serif !important; 
    letter-spacing: 0.5px; width: 100%; padding: 12px 24px !important; transition: all 0.3s ease;
    box-shadow: 0 4px 12px rgba(255,255,255,0.1); text-transform: none !important; font-size: 14px !important;
}
.stButton>button:hover {background: #f4f4f5 !important; box-shadow: 0 8px 24px rgba(255,255,255,0.2) !important; transform: translateY(-1px);}

div[data-baseweb="input"] {
    background: rgba(15, 15, 15, 0.6) !important;
    border: 1px solid rgba(255, 255, 255, 0.1) !important;
    border-radius: 16px !important;
    transition: all 0.3s ease !important;
}
div[data-baseweb="input"]:focus-within {
    border-color: #10b981 !important;
    box-shadow: 0 0 0 2px rgba(16, 185, 129, 0.2), 0 0 20px rgba(16, 185, 129, 0.1) !important;
}
div[data-baseweb="input"] input {
    color: #10b981 !important;
    font-size: 20px !important;
    font-family: "JetBrains Mono", monospace !important;
    font-weight: 700 !important;
    letter-spacing: 1px !important;
    padding: 14px !important;
}
div[data-baseweb="input"] input::placeholder {
    color: rgba(16, 185, 129, 0.3) !important;
    font-weight: 400 !important;
}

.stTextInput>div>div>input, .stSelectbox>div>div>div {
    background: rgba(0,0,0,0.5) !important; color: #ffffff !important; 
    border: 1px solid rgba(255,255,255,0.1) !important; border-radius: 12px !important;
    padding: 12px 16px !important; font-size: 15px !important; font-family: "Inter", sans-serif !important;
    min-height: 48px !important;
}
.stTextInput>div>div>input:focus, .stSelectbox>div>div>div:focus {
    border-color: #3b82f6 !important; box-shadow: 0 0 0 2px rgba(59,130,246,0.2) !important;
}

/* Selectbox & Dropdown Full Override */
div[data-baseweb="select"] { background: rgba(0,0,0,0.5) !important; border-radius: 12px !important; min-height: 48px !important;}
div[data-baseweb="select"] > div { background: transparent !important; color: #ffffff !important; border: 1px solid rgba(255,255,255,0.1) !important; border-radius: 12px !important; min-height: 48px !important;}
div[data-baseweb="select"] span { color: #ffffff !important; padding: 0 !important; font-size: 15px !important; }
div[data-baseweb="select"] svg { fill: #ffffff !important; }
ul[role="listbox"] { background: #0a0a0a !important; border: 1px solid rgba(255,255,255,0.1) !important; border-radius: 12px !important; }
li[role="option"] { color: #ffffff !important; background: transparent !important; padding: 12px 16px !important; }
li[role="option"]:hover { background: rgba(255,255,255,0.08) !important; }
li[role="option"][aria-selected="true"] { background: rgba(16,185,129,0.15) !important; }
</style>''')

st.html('''
<div class="terminal-nav">
    <div class="nav-brand">NEXUS // EQ.ANALYTICS.TERMINAL [V4]</div>
    <div class="nav-status">SYSTEM ONLINE</div>
</div>
'''  )

# Private pilot: require a personal access code when [access] secrets are configured.
PILOT_USER = pilot_ui.require_access()
pilot_ui.render_user_bar(PILOT_USER)

# ─────────────────────────────────────────────
# ENVIRONMENT & STATE
# ─────────────────────────────────────────────
DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'nexus_v2.db')

def init_db():
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute('''CREATE TABLE IF NOT EXISTS companies (
        ticker TEXT PRIMARY KEY,
        sector TEXT,
        analyst_verdict TEXT,
        business_model TEXT,
        management_tone TEXT,
        management_tone_score REAL,
        innovation REAL,
        market_position REAL,
        financial_health REAL,
        risk_profile REAL,
        wacc REAL,
        growth_rate REAL,
        fcf_base REAL,
        bull_case TEXT,
        bear_case TEXT,
        financial_highlights TEXT,
        risk_factors TEXT,
        full_json TEXT,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )''')
    conn.commit()
    conn.close()

def persist_to_db(ticker, data_dict):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    scores = data_dict.get('competitive_scores', {})
    if not isinstance(scores, dict):
        scores = scores if isinstance(scores, dict) else {}
    c.execute('''INSERT OR REPLACE INTO companies 
        (ticker, sector, analyst_verdict, business_model, management_tone, management_tone_score,
         innovation, market_position, financial_health, risk_profile,
         wacc, growth_rate, fcf_base, bull_case, bear_case, financial_highlights, risk_factors, full_json)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)''',
        (ticker, data_dict.get('sector', 'Unknown'),
         data_dict.get('analyst_verdict', ''), data_dict.get('business_model', ''),
         data_dict.get('management_tone', ''), data_dict.get('management_tone_score', 5),
         scores.get('innovation', 5), scores.get('market_position', 5),
         scores.get('financial_health', 5), scores.get('risk_profile', 5),
         data_dict.get('wacc', 0.08), data_dict.get('growth_rate', 0.03),
         data_dict.get('fcf_base', 1000),
         data_dict.get('bull_case', ''), data_dict.get('bear_case', ''),
         json.dumps(data_dict.get('financial_highlights', [])),
         json.dumps([r if isinstance(r, str) else r for r in data_dict.get('risk_factors', [])]),
         json.dumps(data_dict, default=str)))
    conn.commit()
    conn.close()

def load_from_db():
    if not os.path.exists(DB_PATH):
        return {}
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    try:
        c.execute('SELECT ticker, full_json FROM companies')
        rows = c.fetchall()
        db = {}
        for ticker, full_json in rows:
            try:
                db[ticker] = json.loads(full_json)
            except:
                pass
        return db
    except:
        return {}
    finally:
        conn.close()

init_db()

if 'briefs' not in st.session_state: st.session_state.briefs={}
if 'contexts' not in st.session_state: st.session_state.contexts={}
if 'macro_db' not in st.session_state: st.session_state.macro_db={}

# Load from SQLite on first run (structured data pipeline)
if not st.session_state.macro_db:
    db_data = load_from_db()
    if db_data:
        st.session_state.macro_db.update(db_data)

# ─────────────────────────────────────────────
# PYDANTIC MODELS
# ─────────────────────────────────────────────
class Risk(BaseModel):
    risk: str
    description: str
    severity: str
    likelihood: int
    impact: int
    @field_validator('severity')
    def sv(cls,v): return v if v in ['High','Medium','Low'] else 'Medium'

class StrategicPriority(BaseModel):
    priority: str
    detail: str
    time_horizon: str

class CompetitiveScore(BaseModel):
    innovation: int
    market_position: int
    financial_health: int
    risk_profile: int

class AnalystBrief(BaseModel):
    company_name: str
    fiscal_year: str
    sector: str
    business_model: str
    key_segments: List[str]
    financial_highlights: List[str]
    top_risks: List[Risk]
    strategic_priorities: List[StrategicPriority]
    competitive_scores: CompetitiveScore
    management_tone: str
    management_tone_score: float = Field(description="Score from 1 to 10 evaluating tone (1 = highly pessimistic, 10 = highly confident).")
    bull_case: str = Field(description="2-3 sentence optimistic scenario.")
    bear_case: str
    analyst_verdict: str
    wacc: float = Field(description="Weighted Average Cost of Capital (WACC) as a decimal (e.g. 0.08). MUST be unique to this company based on risk profile.")
    growth_rate: float = Field(description="Terminal growth rate as a decimal (e.g. 0.025). MUST be unique based on company maturity.")
    fcf_base: float = Field(description="Base Free Cash Flow in MILLIONS of the company's reporting currency. MUST extract or estimate exactly for this specific company. Do NOT default to 5000.")
    # Set from market data after generation (not by the LLM). Amounts (fcf_base, DCF) are in this currency.
    currency: str = "USD"
    # From reported fundamentals (fundamentals.py), when available.
    near_growth: Optional[float] = None
    net_debt_m: Optional[float] = None
    shares_m: Optional[float] = None
    dcf_note: Optional[str] = None
    # Which inputs each computed score used, e.g. {"financial_health": ["ROE 34%", ...]}.
    score_basis: Dict[str, List[str]] = Field(default_factory=dict)
    # The AI's one-line reason for each score it estimated.
    score_notes: Dict[str, str] = Field(default_factory=dict)

# ─────────────────────────────────────────────
# BACKEND: INGESTION & LLM
# ─────────────────────────────────────────────

import urllib.request
import urllib.error
import urllib.parse
import ssl

# TLS certificates are verified. Set NEXUS_INSECURE_SSL=1 only on a machine whose
# network intercepts TLS and whose CA bundle Python cannot find.
_YF_SSL_CTX = ssl.create_default_context()
if os.environ.get('NEXUS_INSECURE_SSL') == '1':
    _YF_SSL_CTX.check_hostname = False
    _YF_SSL_CTX.verify_mode = ssl.CERT_NONE
_YF_UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"


def _crumb_attempt(host):
    """One cookie + crumb fetch. Raises on any failure (429, no cookie, bad body)."""
    cookie = ""
    req1 = urllib.request.Request("https://fc.yahoo.com", headers={'User-Agent': _YF_UA})
    try:
        with urllib.request.urlopen(req1, context=_YF_SSL_CTX, timeout=5) as r:
            sc = r.headers.get('Set-Cookie', '')
            if sc: cookie = sc.split(';')[0]
    except urllib.error.HTTPError as e:  # fc.yahoo.com answers 404 but still sets the cookie
        sc = e.headers.get('Set-Cookie', '')
        if sc: cookie = sc.split(';')[0]
    if not cookie:
        raise RuntimeError("no Yahoo cookie")
    req2 = urllib.request.Request(
        f"https://{host}.finance.yahoo.com/v1/test/getcrumb",
        headers={'User-Agent': _YF_UA, 'Cookie': cookie}
    )
    with urllib.request.urlopen(req2, context=_YF_SSL_CTX, timeout=5) as r:
        crumb = r.read().decode().strip()
    # A rate-limited reply can come back as text; a real crumb is one short token.
    if not crumb or len(crumb) > 32 or ' ' in crumb or '<' in crumb:
        raise RuntimeError(f"bad crumb reply: {crumb[:40]!r}")
    return cookie, crumb


@st.cache_data(ttl=3600, show_spinner=False)
def _cached_yahoo_crumb():
    """Cookie + crumb, cached for an hour. Raises when every attempt fails, so a
    failure (often a passing HTTP 429) is never cached for all users."""
    last = None
    for i, host in enumerate(("query1", "query2", "query1")):
        try:
            return _crumb_attempt(host)
        except Exception as e:
            last = e
            time.sleep(0.4 * (i + 1))
    raise RuntimeError(f"Yahoo crumb unavailable: {last}")


_CRUMB_RETRY_AFTER = [0.0]  # after a failure, skip crumb attempts for a minute


def _get_yahoo_crumb():
    """Fetch a valid Yahoo Finance cookie + crumb pair for API auth, or (None, None)."""
    if time.time() < _CRUMB_RETRY_AFTER[0]:
        return None, None
    try:
        return _cached_yahoo_crumb()
    except Exception as e:
        log.warning("%s", e)
        _CRUMB_RETRY_AFTER[0] = time.time() + 60
        return None, None


def _yahoo_crumb_get(url_fmt):
    """GET a crumb-authenticated Yahoo URL ('{crumb}' in url_fmt). On 401/403 the
    cached crumb has gone stale: drop it and retry once with a fresh one."""
    for attempt in range(2):
        cookie, crumb = _get_yahoo_crumb()
        if not cookie or not crumb:
            return {}
        url = url_fmt.format(crumb=urllib.parse.quote(crumb, safe=''))
        req = urllib.request.Request(url, headers={'User-Agent': _YF_UA, 'Cookie': cookie})
        try:
            with urllib.request.urlopen(req, context=_YF_SSL_CTX, timeout=10) as resp:
                return json.loads(resp.read().decode())
        except urllib.error.HTTPError as e:
            if e.code in (401, 403) and attempt == 0:
                _cached_yahoo_crumb.clear()
                continue
            raise
    return {}

def yahoo_api_request(url):
    """Make an authenticated request to any Yahoo Finance API endpoint."""
    req = urllib.request.Request(url, headers={'User-Agent': _YF_UA, 'Accept': '*/*'})
    cookie, crumb = _get_yahoo_crumb()
    if cookie:
        req.add_header('Cookie', cookie)
    with urllib.request.urlopen(req, context=_YF_SSL_CTX, timeout=10) as resp:
        return json.loads(resp.read().decode())

def yahoo_get_json(url):
    """GET a Yahoo endpoint that needs no crumb (chart, fundamentals-timeseries)."""
    req = urllib.request.Request(url, headers={'User-Agent': _YF_UA, 'Accept': '*/*'})
    with urllib.request.urlopen(req, context=_YF_SSL_CTX, timeout=10) as resp:
        return json.loads(resp.read().decode())

def yahoo_quote(ticker):
    """Fetch full quote data for a ticker via v7/finance/quote with crumb auth."""
    t = urllib.parse.quote(ticker)
    data = _yahoo_crumb_get(f"https://query2.finance.yahoo.com/v7/finance/quote?symbols={t}&crumb={{crumb}}")
    results = data.get('quoteResponse', {}).get('result', [])
    return results[0] if results else {}

def yahoo_chart(ticker, range_str='1y', interval='1d'):
    """Fetch historical chart data for a ticker."""
    url = f"https://query2.finance.yahoo.com/v8/finance/chart/{ticker}?interval={interval}&range={range_str}"
    req = urllib.request.Request(url, headers={'User-Agent': _YF_UA, 'Accept': '*/*'})
    with urllib.request.urlopen(req, context=_YF_SSL_CTX, timeout=10) as resp:
        return json.loads(resp.read().decode())

def yahoo_modules(ticker, modules="defaultKeyStatistics"):
    """Fetch specialized module data (like Beta, EV/EBITDA) from v10 API."""
    t = urllib.parse.quote(ticker)
    try:
        data = _yahoo_crumb_get(
            f"https://query2.finance.yahoo.com/v10/finance/quoteSummary/{t}?modules={modules}&crumb={{crumb}}")
        result = data.get('quoteSummary', {}).get('result', [])
        return result[0] if result else {}
    except Exception:
        return {}

def yahoo_search(query):
    """Search for a ticker by company name."""
    encoded = urllib.parse.quote(query)
    url = f"https://query2.finance.yahoo.com/v1/finance/search?q={encoded}&quotesCount=5&newsCount=0"
    req = urllib.request.Request(url, headers={'User-Agent': _YF_UA, 'Accept': '*/*'})
    with urllib.request.urlopen(req, context=_YF_SSL_CTX, timeout=10) as resp:
        data = json.loads(resp.read().decode())
    return data.get('quotes', [])

@st.cache_data(ttl=86400, show_spinner=False)
def resolve_ticker(query):
    """Resolve a company name or ticker to a valid ticker symbol."""
    query = query.strip()
    if not query:
        return None, None
    
    # First, try as a direct ticker via quote API
    try:
        info = yahoo_quote(query.upper())
        if info and (info.get('regularMarketPrice') or info.get('marketCap')):
            return query.upper(), info.get('longName') or info.get('shortName') or query.upper()
    except Exception:
        pass
    
    # Search by name
    try:
        results = yahoo_search(query)
        if results:
            # 1. Exact symbol match first
            for q in results:
                if q.get('symbol', '').upper() == query.upper():
                    return q['symbol'], q.get('longname') or q.get('shortname') or q['symbol']
            
            # 2. Major global exchanges (US + International)
            major_exchanges = ('NMS', 'NYQ', 'NGM', 'PCX', 'BTS', 'NAS', 'LSE', 'NSI', 'BSE', 'JPX', 'HKG', 'TOR', 'FRA', 'ASX', 'EBS', 'PAR', 'AMS')
            # Prefer NSE listings over BSE (Yahoo's BSE histories are often sparse).
            for q in sorted(results, key=lambda r: r.get('exchange') == 'BSE'):
                if q.get('exchange', '') in major_exchanges and q.get('quoteType') == 'EQUITY':
                    symbol = q.get('symbol', '')
                    name = q.get('longname') or q.get('shortname') or symbol
                    return symbol, name
                    
            # 3. Any Equity
            for q in results:
                if q.get('quoteType') == 'EQUITY':
                    symbol = q.get('symbol', '')
                    name = q.get('longname') or q.get('shortname') or symbol
                    return symbol, name
            
            # 4. Fallback to first result
            first = results[0]
            return first.get('symbol', query.upper()), first.get('longname') or first.get('shortname') or query.upper()
    except Exception:
        pass
    
    return None, None

@st.cache_data(ttl=900, show_spinner=False)
def fetch_company_context(ticker):
    """Pull comprehensive financial data from Yahoo Finance APIs and format as context string."""
    try:
        # Primary: Use our crumb-authenticated v7 quote API
        info = yahoo_quote(ticker)
        
        # If rate limited (HTTP 429) or empty, fallback to the robust v8 chart API
        if not info or not (info.get('regularMarketPrice') or info.get('marketCap')):
            try:
                chart = yahoo_chart(ticker, range_str='1d')
                meta = chart.get('chart', {}).get('result', [{}])[0].get('meta', {})
                if meta and (meta.get('regularMarketPrice') or meta.get('marketCap')):
                    info = {
                        'regularMarketPrice': meta.get('regularMarketPrice'),
                        'longName': meta.get('longName') or meta.get('shortName') or ticker,
                        # Chart metadata has no shares outstanding, so market cap is unknown here.
                        'marketCap': None,
                        'currency': meta.get('currency'),
                    }
                    # Grab sector/industry from search API since chart meta lacks it
                    s_res = yahoo_search(ticker)
                    for q in s_res:
                        if q.get('symbol', '').upper() == ticker.upper():
                            if 'sector' in q: info['sector'] = q['sector']
                            if 'industry' in q: info['industry'] = q['industry']
                            break
            except Exception:
                pass
                
        if not info or not info.get('regularMarketPrice'):
            return None, None, None, None
        cur = (info.get('currency') or 'USD').upper()
        
        # Basic info
        name = info.get('longName') or info.get('shortName') or ticker
        sector = info.get('sector', 'Unknown')
        industry = info.get('industry', 'Unknown')
        summary = info.get('longBusinessSummary', 'Financial data retrieved from market feeds.')[:800]
        employees = info.get('fullTimeEmployees', 'N/A')
        country = info.get('country', 'N/A') if 'country' in info else 'N/A'
        
        ctx = f"COMPANY: {name} ({ticker})\n"
        ctx += f"SECTOR: {sector} | INDUSTRY: {industry}\n"
        ctx += f"COUNTRY: {country} | EMPLOYEES: {employees}\n"
        ctx += f"REPORTING CURRENCY: {cur} (all amounts below are in {cur})\n\n"
        ctx += f"BUSINESS DESCRIPTION:\n{summary}\n\n"
        
        # Key metrics from quote data
        ctx += "KEY METRICS:\n"
        metrics = {
            'Market Cap': info.get('marketCap'),
            'Revenue (TTM)': info.get('revenue'),
            'P/E Ratio': info.get('trailingPE'),
            'Forward P/E': info.get('forwardPE'),
            'EPS (TTM)': info.get('epsTrailingTwelveMonths'),
            'Price/Book': info.get('priceToBook'),
            'Profit Margin': info.get('profitMargins'),
            'Dividend Yield': info.get('dividendYield'),
            'Beta': info.get('beta'),
            '52-Week High': info.get('fiftyTwoWeekHigh'),
            '52-Week Low': info.get('fiftyTwoWeekLow'),
            'Avg Volume': info.get('averageDailyVolume3Month'),
            '50-Day MA': info.get('fiftyDayAverage'),
            '200-Day MA': info.get('twoHundredDayAverage'),
            'Shares Outstanding': info.get('sharesOutstanding'),
            'Book Value': info.get('bookValue'),
        }
        for k, v in metrics.items():
            if v is not None:
                if isinstance(v, float) and 0 < abs(v) < 1:
                    ctx += f"  {k}: {v:.2%}\n"
                elif isinstance(v, (int, float)) and abs(v) > 1e6:
                    ctx += f"  {k}: {cur} {v/1e9:.2f}B\n" if abs(v) >= 1e9 else f"  {k}: {cur} {v/1e6:.1f}M\n"
                else:
                    ctx += f"  {k}: {v}\n"
        
        # Analyst targets from quote data
        targets = {
            'Target Mean': info.get('targetMeanPrice'),
            'Target High': info.get('targetHighPrice'),
            'Target Low': info.get('targetLowPrice'),
            'Recommendation': info.get('recommendationKey'),
            'Number of Analysts': info.get('numberOfAnalystOpinions'),
        }
        has_targets = any(v is not None for v in targets.values())
        if has_targets:
            ctx += "\nANALYST CONSENSUS:\n"
            for k, v in targets.items():
                if v is not None:
                    ctx += f"  {k}: {v}\n"
        
        # Supplement with historical price performance from chart API
        try:
            chart = yahoo_chart(ticker, range_str='1y')
            result = chart.get('chart', {}).get('result', [])
            if result:
                closes_raw = result[0].get('indicators', {}).get('quote', [{}])[0].get('close', [])
                valid = [c for c in closes_raw if c is not None]
                if len(valid) > 20:
                    ctx += "\nPRICE PERFORMANCE:\n"
                    ctx += f"  Current: {cur} {valid[-1]:.2f}\n"
                    ctx += f"  1-Year Ago: {cur} {valid[0]:.2f}\n"
                    ctx += f"  1-Year Return: {((valid[-1] - valid[0]) / valid[0] * 100):.1f}%\n"
                    ctx += f"  1-Year High: {cur} {max(valid):.2f}\n"
                    ctx += f"  1-Year Low: {cur} {min(valid):.2f}\n"
        except Exception:
            pass
        
        return name, sector, ctx, cur
    except Exception:
        return None, None, None, None

def prompt_live(cn, sector, ctx, cur='USD'):
    """Build the LLM prompt from live market data and reported fundamentals.

    The schema uses placeholders, not example numbers: with example values in the
    prompt, models copied them (every company scored 8/9/8/5)."""
    p = 'You are a careful equity research analyst writing for students learning to read companies.\n'
    p += f'Analyze {cn} using the data provided. Return ONLY valid JSON with exactly these keys:\n'
    p += '{\n'
    p += f'  "company_name": "{cn}", "fiscal_year": "TTM", "sector": "{sector}",\n'
    p += '  "business_model": "<3 sentences on how the company makes money>",\n'
    p += '  "key_segments": ["<segment>", "..."],\n'
    p += '  "financial_highlights": ["<insight that quotes a number from the data>", "...3 items"],\n'
    p += '  "top_risks": [{"risk": "<name>", "description": "<1-2 sentences>", "severity": "<High|Medium|Low>", "likelihood": <1-5>, "impact": <1-5>}],\n'
    p += '  "strategic_priorities": [{"priority": "<name>", "detail": "<detail>", "time_horizon": "<Short-term|Medium-term|Long-term>"}],\n'
    p += '  "competitive_scores": {"innovation": <1-10>, "market_position": <1-10>, "financial_health": <1-10>, "risk_profile": <1-10>},\n'
    p += '  "score_notes": {"innovation": "<one-line reason>", "market_position": "<one-line reason>"},\n'
    p += '  "management_tone": "<Optimistic|Cautious|Neutral|Defensive>", "management_tone_score": <1-10>,\n'
    p += '  "bull_case": "<2 sentences with specific catalysts>", "bear_case": "<2 sentences with specific risks>",\n'
    p += '  "analyst_verdict": "<1 balanced sentence on the single factor that matters most>",\n'
    p += '  "wacc": <decimal>, "growth_rate": <decimal>, "fcf_base": <number>\n'
    p += '}\n'
    p += 'SCORING RUBRIC (integers, use the full 1-10 range and compare against sector peers):\n'
    p += '  innovation: 1-3 laggard or commodity products, 4-6 keeps pace with peers, 7-8 leads in some areas, 9-10 defines its industry.\n'
    p += '  market_position: 1-3 small or losing share, 4-6 mid-tier, 7-8 top-3 player, 9-10 dominant with pricing power.\n'
    p += '  financial_health and risk_profile (10 = riskiest) are recomputed from reported data, so give your best estimate.\n'
    p += '  management_tone_score: how confident the company\'s recent messaging is, 1 = very defensive, 10 = very confident.\n'
    p += 'RULES:\n'
    p += '  - analyst_verdict must NOT contain a buy, sell or hold rating, a price target or an upside percentage.\n'
    p += f'  - fcf_base is free cash flow in MILLIONS of {cur}. Use the reported figure in the data when present.\n'
    p += '  - Quote real numbers from the data in financial_highlights. Do not invent figures.\n'
    p += '  - If the data is incomplete, fill gaps from your own knowledge of the company. Never return an error object.\n'
    p += f'=== LIVE FINANCIAL DATA ===\n{ctx[:7000]}\n'
    return p

def run_llm_live(ticker, prog):
    """End-to-end pipeline: yfinance → LLM → AnalystBrief. No PDF needed."""
    prog(0.1, f'Fetching live financial data for {ticker}...')
    result = fetch_company_context(ticker)
    if result is None or result[0] is None:
        st.error(f"Could not fetch data for ticker '{ticker}'. Please check the ticker symbol.")
        return None, None
    
    name, sector, ctx, cur = result
    prog(0.2, f'Loading reported fundamentals for {name}...')
    f = cached_fundamentals(ticker)
    ctx += fund.context_block(f)
    if f.get('financial_currency'):
        cur = f['financial_currency']
    prog(0.3, f'Retrieved {len(ctx)} chars of financial context for {name}...')
    prompt = prompt_live(name, sector, ctx, cur)
    try:
        b, provider, model = llm.generate(prompt, parse_brief, progress=lambda t: prog(0.5, t))
    except llm.LLMUnavailable as e:
        st.error(str(e))
        return None, None
    b = AnalystBrief(**fund.apply_to_brief(b.model_dump(), f))
    b.currency = cur
    prog(0.9, f"Validated Schema ✓ ({model.split('/')[-1]} via {llm.PROVIDER_NAMES[provider]})")
    return b, sector


@st.cache_data(ttl=6 * 3600, show_spinner=False)
def _cached_fundamentals(ticker):
    f = fund.fetch_fundamentals(ticker)
    if not f:
        # Raise so an empty result (often a passing rate limit) is not cached for 6 hours.
        raise RuntimeError(f"fundamentals unavailable for {ticker}")
    return f


def cached_fundamentals(ticker):
    try:
        return _cached_fundamentals(ticker)
    except Exception:
        return {}


def parse_brief(raw):
    """Extract the JSON object from an LLM reply and validate it as an AnalystBrief."""
    return AnalystBrief(**json.loads(llm.strip_reply(raw)))

simulate_dcf = fund.simulate_dcf

def build_sensitivity_table(fcf, wacc_base, g_base, years=5, g1=None):
    wacc_steps = [round(wacc_base + delta, 4) for delta in [-0.02, -0.01, 0.0, 0.01, 0.02]]
    g_steps = [round(g_base + delta, 4) for delta in [-0.01, -0.005, 0.0, 0.005, 0.01]]
    rows = []
    for w in wacc_steps:
        row = {}
        for g in g_steps:
            if w > g and w > 0:
                val, _ = simulate_dcf(fcf, w, g, years, g1)
                row[f"g={g:.1%}"] = val
            else:
                row[f"g={g:.1%}"] = None
        rows.append(row)
    df = pd.DataFrame(rows, index=[f"WACC={w:.1%}" for w in wacc_steps])
    return df

@st.cache_data(ttl=900, show_spinner=False)
def _cached_market_metrics(ticker, price, currency, want):
    m = market_metrics.fetch_metrics(ticker, price, currency, yahoo_get_json, want=want)
    if not m:
        raise RuntimeError(f"no crumb-free metrics for {ticker}")  # don't cache a miss
    return m


def cached_market_metrics(ticker, price, currency, want):
    try:
        return _cached_market_metrics(ticker, price, currency, want)
    except Exception:
        return {}


def fetch_live_data(ticker):
    """Fetch live market data for the dashboard metrics panel."""
    try:
        info = yahoo_quote(ticker)
        
        # If rate limited (HTTP 429), use the robust v8 chart API fallback for the live price strip
        if not info or not info.get('regularMarketPrice'):
            try:
                chart = yahoo_chart(ticker, range_str='1d')
                meta = chart.get('chart', {}).get('result', [{}])[0].get('meta', {})
                if meta and meta.get('regularMarketPrice'):
                    info = {
                        'regularMarketPrice': meta.get('regularMarketPrice'),
                        # Chart meta doesn't have shares outstanding. Never calculate Price * Volume.
                        'marketCap': 'N/A',
                        'fiftyTwoWeekHigh': meta.get('fiftyTwoWeekHigh', 'N/A'),
                        'fiftyTwoWeekLow': meta.get('fiftyTwoWeekLow', 'N/A'),
                        'currency': meta.get('currency'),
                    }
            except Exception:
                pass

        if not info or not info.get('regularMarketPrice'):
            return None
            
        beta = 'N/A'
        ev_ebitda = 'N/A'
        try:
            stats = yahoo_modules(ticker, "defaultKeyStatistics")
            ks = stats.get('defaultKeyStatistics', {})
            beta = ks.get('beta', {}).get('raw', 'N/A')
            ev_ebitda = ks.get('enterpriseToEbitda', {}).get('raw', 'N/A')
        except Exception:
            pass
            
        market_cap = info.get('marketCap')
        pe_ratio = info.get('trailingPE')
        
        def _missing(v):
            return v is None or v == '' or str(v) == 'N/A'

        def _gaps():
            return [k for k, v in (('market_cap', market_cap), ('pe_ratio', pe_ratio),
                                   ('ev_ebitda', ev_ebitda), ('beta', beta)) if _missing(v)]

        # Fallback 1: compute from reported financials and price history. These
        # Yahoo endpoints need no crumb, so they still work when the crumb
        # endpoint is rate-limited (HTTP 429) on a shared cloud IP.
        if _gaps():
            m = cached_market_metrics(ticker, info.get('regularMarketPrice'),
                                      info.get('currency'), tuple(_gaps()))
            if _missing(market_cap): market_cap = m.get('market_cap', market_cap)
            if _missing(pe_ratio): pe_ratio = m.get('pe_ratio', pe_ratio)
            if _missing(ev_ebitda): ev_ebitda = m.get('ev_ebitda', ev_ebitda)
            if _missing(beta): beta = m.get('beta', beta)

        # Fallback 2: yfinance (its own Yahoo session), shared with the scorecard
        # and cached, so it costs no extra request when the scores already ran.
        if _gaps():
            f = cached_fundamentals(ticker)
            if f:
                if _missing(market_cap) and f.get('market_cap'): market_cap = f['market_cap']
                if _missing(beta) and f.get('beta') is not None: beta = f['beta']
                if _missing(ev_ebitda) and f.get('ebitda') and f.get('market_cap') and f['ebitda'] > 0:
                    ev = f['market_cap'] + (f.get('total_debt') or 0) - (f.get('total_cash') or 0)
                    if ev > 0: ev_ebitda = round(ev / f['ebitda'], 2)
                if _missing(pe_ratio) and f.get('trailing_pe'): pe_ratio = f['trailing_pe']

        return {
            'price': info.get('regularMarketPrice', 'N/A'),
            'market_cap': market_cap or 'N/A',
            'pe_ratio': pe_ratio or 'N/A',
            'ev_ebitda': 'N/A' if _missing(ev_ebitda) else ev_ebitda,
            'week52_high': info.get('fiftyTwoWeekHigh', 'N/A'),
            'week52_low': info.get('fiftyTwoWeekLow', 'N/A'),
            'dividend_yield': info.get('dividendYield', 'N/A'),
            'beta': 'N/A' if _missing(beta) else beta,
            'currency': (info.get('currency') or 'USD').upper(),
        }
    except Exception:
        return None

# ─────────────────────────────────────────────
# VALIDATED FORECAST ENGINE (see forecasting/ package)
# ─────────────────────────────────────────────
FORECAST_HORIZONS = {"1 day": 1, "1 week": 5, "2 weeks": 10, "1 month": 20}


@st.cache_data(ttl=3600, show_spinner=False)
def cached_history(symbol):
    return fetch_history(symbol)


@st.cache_data(ttl=3600, show_spinner=False)
def cached_panel(spec):
    return load_asset(spec, fetch=cached_history)


@st.cache_data(ttl=3600, show_spinner=False)
def cached_forecast(spec, horizon):
    return run_forecast(spec, horizon, panel=cached_panel(spec))


def _stat_cards(cards):
    """cards: list of (label, value, sub, color)."""
    cells = ''.join(
        f'<div style="flex:1; min-width:150px; background:rgba(255,255,255,0.02); border:1px solid rgba(255,255,255,0.06); '
        f'border-radius:16px; padding:18px; text-align:center;">'
        f'<div style="font-size:11px; color:#71717a; font-weight:600; letter-spacing:1px; margin-bottom:8px;">{label}</div>'
        f'<div style="font-size:20px; color:{color}; font-weight:800; letter-spacing:-0.5px;">{value}</div>'
        f'<div style="font-size:11px; color:#71717a; margin-top:6px;">{sub}</div></div>'
        for label, value, sub, color in cards
    )
    st.html(f'<div style="display:flex; gap:14px; flex-wrap:wrap; margin-bottom:18px;">{cells}</div>')


def render_forecast_panel(spec, key, color='#fbbf24'):
    """Validated probabilistic forecast: horizon picker, cone, verdict, backtest scorecard."""
    label = st.radio("Forecast horizon", list(FORECAST_HORIZONS), index=1, horizontal=True, key=f"h_{key}")
    horizon = FORECAST_HORIZONS[label]
    try:
        with st.spinner(f"Backtesting and forecasting {spec.name} ({label})..."):
            res = cached_forecast(spec, horizon)
    except (DataUnavailable, ValueError) as exc:
        st.warning(f"Forecast unavailable for {spec.name}: {exc}")
        return None

    m = res.metrics
    q = res.price_quantiles

    def fp(v):
        return f"{v:,.2f}" if spec.unit == "index points" else fmt_price(v, spec.currency)

    med_chg = q[0.5] / res.last_price - 1
    edge_color = '#10b981' if res.has_edge else '#fbbf24'
    src_name = {"model": "ML model", "drift": "Trend baseline", "zero": "No-change baseline"}[res.source]
    _stat_cards([
        ("LAST CLOSE", fp(res.last_price), res.as_of.strftime('%d %b %Y'), '#ffffff'),
        (f"MEDIAN IN {label.upper()}", fp(q[0.5]), f"{med_chg:+.2%}", color),
        ("80% RANGE", f"{fp(q[0.1])} – {fp(q[0.9])}",
         f"{q[0.1] / res.last_price - 1:+.1%} / {q[0.9] / res.last_price - 1:+.1%}", '#e5e7eb'),
        ("P(HIGHER)", f"{res.p_up:.0%}", f"after {label}", '#10b981' if res.p_up >= 0.5 else '#ef4444'),
        ("VOLATILITY (ANN.)", f"{res.daily_vol * np.sqrt(252):.1%}", "EWMA, λ = 0.94", '#a78bfa'),
    ])
    st.html(
        f'<div style="border-left:3px solid {edge_color}; background:{edge_color}10; border-radius:10px; '
        f'padding:14px 18px; margin-bottom:16px; color:#d4d4d8; font-size:14px; line-height:1.6;">'
        f'<b style="color:{edge_color};">{"PREDICTIVE EDGE CONFIRMED" if res.has_edge else "NO PROVEN EDGE: RANGE FORECAST"}</b>'
        f' · source: {src_name}<br>{res.verdict}</div>'
    )
    st.plotly_chart(fan_chart(res, color=color), width="stretch", key=f"fan_{key}_{horizon}")
    age_days = (pd.Timestamp.now().normalize() - res.as_of.normalize()).days
    if age_days > 4:
        st.warning(f"Latest price data is from {res.as_of:%d %b %Y} ({age_days} days old). Yahoo Finance may be "
                   "delayed or blocking requests; treat this forecast as stale.")
    for note in res.notes:
        st.caption(note)
    tr_note = pilot_ui.track_record_caption(spec.key, horizon)
    if tr_note:
        st.caption(tr_note)

    with st.expander("📊 Backtest scorecard (out-of-sample)", expanded=False):
        if m.get("n_eval", 0) < 60:
            st.info("Not enough out-of-sample data to score this horizon.")
        else:
            rows = {
                "Mean abs. error of return": [f"{m['mae_model']:.2%}", f"{m['mae_drift']:.2%}", f"{m['mae_zero']:.2%}"],
                "Direction hit rate": [f"{m['hit_model']:.1%}", f"{m['hit_drift']:.1%}", "—"],
                "80% range coverage": [f"{m['cov80_model']:.1%}", f"{m['cov80_drift']:.1%}", f"{m['cov80_zero']:.1%}"],
                "90% range coverage": [f"{m['cov90_model']:.1%}", f"{m['cov90_drift']:.1%}", f"{m['cov90_zero']:.1%}"],
                "Avg. 80% range width": [f"{m['width80_model']:.2%}", f"{m['width80_drift']:.2%}", f"{m['width80_zero']:.2%}"],
                "Brier score, P(up) (lower is better)": [f"{m['brier_model']:.4f}", f"{m['brier_drift']:.4f}", f"{m['brier_zero']:.4f}"],
            }
            st.dataframe(pd.DataFrame(rows, index=["ML model", "Trend baseline", "No-change"]).T, width="stretch")
            st.caption(
                f"Test window {m['eval_start']:%d %b %Y} – {m['eval_end']:%d %b %Y} ({m['n_eval']} forecasts, "
                f"≈{m['n_eval'] // horizon} non-overlapping). Model vs best baseline: MAE skill {m['mae_skill']:+.2%}, "
                f"Diebold-Mariano p = {m['dm_p']:.3f}. Earlier window skill: {m['stability_skill']:+.2%}. "
                f"Up-move base rate {m['up_rate']:.1%}."
            )
            st.plotly_chart(backtest_chart(res, color=color), width="stretch", key=f"bt_{key}_{horizon}")
            st.caption("Each band is the 80% range forecast made "
                       f"{label} earlier; red points are outcomes that fell outside it.")

    with st.expander("ℹ️ How this forecast works"):
        st.markdown(
            "- **Model:** gradient-boosted trees (scikit-learn) on volatility-scaled momentum, trend, mean-reversion, "
            "volatility-regime and macro-driver features (US dollar index, 10Y yield, VIX, S&P 500; the other metal and "
            "the gold/silver ratio for metals; NIFTY 50, India VIX and USD/INR for Indian assets). Every feature uses only data available on the forecast day.\n"
            "- **Walk-forward backtest:** the model is refit every quarter on all prior data (purged so no training "
            "target overlaps the test period) and scored on the last ~3 years it never saw, plus an earlier ~3-year "
            "window as a stability check.\n"
            "- **Baselines:** a no-change random walk and a random walk with the 10-year average drift. The model's "
            "forecast is only used if it beats the best baseline significantly (Diebold-Mariano, 5%) **and** in the "
            "earlier window. Otherwise the baseline is shown. For liquid markets this is the usual outcome.\n"
            "- **Ranges and P(higher):** split-conformal, from the past ~6 years of out-of-sample errors scaled by "
            "current volatility. The scorecard shows how often past ranges actually contained the outcome.\n"
            "- Metals use continuous front-month futures (COMEX `GC=F`, `SI=F`), which can jump at contract rolls. "
            "INR metal prices are COMEX × USD/INR (international parity, excluding import duty and GST).\n"
            "- For Indian assets, US-market drivers are lagged one day, because US markets close after India.\n\n"
            "*Statistical forecasts, not investment advice.*"
        )
    return res


def _sanitize_text(text):
    """Replace Unicode chars that fpdf/latin-1 can't encode."""
    replacements = {
        '\u2014': '--', '\u2013': '-', '\u2018': "'", '\u2019': "'",
        '\u201c': '"', '\u201d': '"', '\u2022': '*', '\u2026': '...',
        '\u00a0': ' ', '\u00e9': 'e', '\u00e8': 'e',
    }
    for old, new in replacements.items():
        text = text.replace(old, new)
    # Fallback: strip any remaining non-latin-1 chars
    return text.encode('latin-1', errors='replace').decode('latin-1')

def generate_report_pdf(brief, ticker, pv=None):
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font('Helvetica', 'B', 20)
    pdf.cell(0, 12, _sanitize_text(f'NEXUS EQUITY TERMINAL - {ticker}'), new_x="LMARGIN", new_y="NEXT")
    pdf.set_font('Helvetica', '', 10)
    pdf.cell(0, 8, _sanitize_text(f'Sector: {brief.sector} | Fiscal Year: {brief.fiscal_year}'), new_x="LMARGIN", new_y="NEXT")
    pdf.ln(4)
    
    pdf.set_font('Helvetica', 'B', 13)
    pdf.cell(0, 8, 'ANALYST TAKE (NO RATING)', new_x="LMARGIN", new_y="NEXT")
    pdf.set_font('Helvetica', '', 10)
    pdf.multi_cell(0, 6, _sanitize_text(fund.neutral_take(brief.analyst_verdict)))
    pdf.ln(3)
    
    pdf.set_font('Helvetica', 'B', 13)
    pdf.cell(0, 8, 'BUSINESS MODEL', new_x="LMARGIN", new_y="NEXT")
    pdf.set_font('Helvetica', '', 10)
    pdf.multi_cell(0, 6, _sanitize_text(brief.business_model))
    pdf.ln(3)
    
    pdf.set_font('Helvetica', 'B', 13)
    pdf.cell(0, 8, 'COMPETITIVE SCORES', new_x="LMARGIN", new_y="NEXT")
    pdf.set_font('Helvetica', '', 10)
    pdf.cell(0, 6, f'Innovation: {brief.competitive_scores.innovation}/10  |  Market Position: {brief.competitive_scores.market_position}/10  |  Financial Health: {brief.competitive_scores.financial_health}/10  |  Risk: {brief.competitive_scores.risk_profile}/10', new_x="LMARGIN", new_y="NEXT")
    pdf.ln(3)
    
    pdf.set_font('Helvetica', 'B', 13)
    pdf.cell(0, 8, 'BULL CASE', new_x="LMARGIN", new_y="NEXT")
    pdf.set_font('Helvetica', '', 10)
    pdf.multi_cell(0, 6, _sanitize_text(brief.bull_case))
    pdf.ln(2)
    
    pdf.set_font('Helvetica', 'B', 13)
    pdf.cell(0, 8, 'BEAR CASE', new_x="LMARGIN", new_y="NEXT")
    pdf.set_font('Helvetica', '', 10)
    pdf.multi_cell(0, 6, _sanitize_text(brief.bear_case))
    pdf.ln(3)
    
    if pv:
        pdf.set_font('Helvetica', 'B', 13)
        pdf.cell(0, 8, 'DCF VALUATION', new_x="LMARGIN", new_y="NEXT")
        pdf.set_font('Helvetica', '', 10)
        cur = getattr(brief, 'currency', 'USD')
        g1 = brief.near_growth if brief.near_growth is not None else brief.growth_rate
        pdf.cell(0, 6, f'WACC: {brief.wacc:.1%}  |  Growth: {g1:.1%} fading to {brief.growth_rate:.1%}  |  Base FCF: {fmt_money_m(brief.fcf_base, cur, plain=True)}', new_x="LMARGIN", new_y="NEXT")
        pdf.cell(0, 6, f'Enterprise value ({fund.DCF_YEARS}-year DCF): {fmt_money_m(pv, cur, plain=True)}', new_x="LMARGIN", new_y="NEXT")
        ps = fund.per_share_value(pv, brief.net_debt_m, brief.shares_m)
        if ps is not None:
            pdf.cell(0, 6, _sanitize_text(f'Equity value per share: {cur} {ps:,.2f}'), new_x="LMARGIN", new_y="NEXT")
    
    pdf.ln(6)
    pdf.set_font('Helvetica', 'I', 8)
    pdf.multi_cell(0, 5, 'Disclaimer: This report was generated by an AI system (open LLMs via Groq or Hugging Face) from live market data. Outputs are probabilistic and must be independently verified. Not investment advice.')
    
    out = pdf.output()
    # fpdf2 returns bytes/bytearray; legacy PyFPDF 1.7 returned a latin-1 str.
    return out.encode('latin-1') if isinstance(out, str) else bytes(out)

# ─────────────────────────────────────────────
# PLOTTING FUNCTIONS
# ─────────────────────────────────────────────
BASE_CHART = dict(paper_bgcolor='rgba(0,0,0,0)', plot_bgcolor='rgba(0,0,0,0)', font=dict(color='#9ca3af', family='"JetBrains Mono", monospace'))

def scorecard_html(b):
    """Four score cards. Computed scores list their inputs; AI estimates are labelled."""
    cs = b.competitive_scores
    basis, notes = b.score_basis or {}, b.score_notes or {}

    def card(title, val, key, cls='', ai_default=''):
        if basis.get(key):
            sub = 'Computed · ' + ' · '.join(basis[key][:3])
        else:
            sub = 'AI estimate' + (f' · {notes[key]}' if notes.get(key) else ai_default)
        return (f'<div class="m-card {cls}"><div class="m-title">{title}</div>'
                f'<div class="m-val">{val}<span style="font-size:16px;color:#71717a">/10</span></div>'
                f'<div class="m-sub" title="{_html_escape(sub)}">{_html_escape(sub)}</div></div>')

    tone = f' · {b.management_tone}' if b.management_tone else ''
    return ('<div class="metric-grid">'
            + card('FINANCIAL HEALTH', cs.financial_health, 'financial_health', 'bull')
            + card('RISK (10 = RISKIEST)', cs.risk_profile, 'risk_profile', 'bear')
            + card('INNOVATION', cs.innovation, 'innovation')
            + card('MARKET POSITION', cs.market_position, 'market_position')
            + card('OUTLOOK TONE', f'{b.management_tone_score:g}', 'management_tone', ai_default=tone)
            + '</div>')


def c_dcf_sim(vals, tv, pv, years, currency='USD'):
    fig = go.Figure()
    fig.add_trace(go.Bar(x=[f'Year {i}' for i in range(1, years+1)], y=vals, name='Cash flow (present value)', marker_color='#3b82f6', text=[fmt_money_m(v, currency) for v in vals], textposition='outside', textfont=dict(color='#9ca3af', size=10)))
    fig.add_trace(go.Bar(x=['Terminal Value'], y=[tv], name='Terminal Value (Present)', marker_color='#8b5cf6', text=[fmt_money_m(tv, currency)], textposition='outside', textfont=dict(color='#9ca3af', size=10)))
    fig.update_layout(**BASE_CHART, title=dict(text=f"ENTERPRISE VALUE: {fmt_money_m(pv, currency)}", font=dict(color='#fbbf24', size=16)), height=400,
                      margin=dict(l=0, r=0, t=50, b=0), yaxis=dict(gridcolor='#1f2937', zerolinecolor='#374151', title=f'{currency} millions, present value'), xaxis=dict(gridcolor='#1f2937'),
                      barmode='group')
    return fig

def c_radar_chart(company_name, scores_dict):
    categories = ['Innovation', 'Market Position', 'Financial Health', 'Risk Profile', 'Mgmt Tone']
    vals = [scores_dict.get('innovation', 5), scores_dict.get('market_position', 5), scores_dict.get('financial_health', 5), scores_dict.get('risk_profile', 5), scores_dict.get('management_tone_score', 5)]
    vals += vals[:1]  # close the polygon
    cats = categories + categories[:1]
    
    fig = go.Figure()
    fig.add_trace(go.Scatterpolar(r=vals, theta=cats, fill='toself', name=company_name,
                                   fillcolor='rgba(59, 130, 246, 0.2)', line=dict(color='#3b82f6', width=2)))
    fig.update_layout(**BASE_CHART, polar=dict(radialaxis=dict(visible=True, range=[0, 10], gridcolor='#1f2937', tickfont=dict(size=10, color='#6b7280')),
                                                angularaxis=dict(gridcolor='#1f2937', tickfont=dict(size=11, color='#d1d5db'))),
                      title=dict(text=f"{company_name}: COMPETITIVE PROFILE", font=dict(color='#e5e7eb', size=14)),
                      height=420, margin=dict(l=40, r=40, t=60, b=40), showlegend=False)
    return fig

def c_comparison_bars(db):
    companies = list(db.keys())
    metrics = ['Innovation', 'Financial Health', 'Risk Profile', 'Market Position']
    colors = ['#3b82f6', '#10b981', '#ef4444', '#8b5cf6']
    
    fig = go.Figure()
    for i, metric in enumerate(metrics):
        metric_key = metric.lower().replace(' ', '_')
        vals = []
        for co in companies:
            v = db[co]
            scores = v.get('competitive_scores', {}) if isinstance(v, dict) else {}
            if isinstance(scores, dict):
                vals.append(scores.get(metric_key, 5))
            else:
                vals.append(getattr(scores, metric_key, 5))
        fig.add_trace(go.Bar(name=metric, x=companies, y=vals, marker_color=colors[i]))
        
    fig.update_layout(**BASE_CHART, barmode='group', title=dict(text="HEAD-TO-HEAD: COMPANY COMPARISON", font=dict(color='#e5e7eb', size=14)),
                      height=400, margin=dict(l=0, r=0, t=50, b=0), yaxis=dict(gridcolor='#1f2937', range=[0, 10], title='Score (out of 10)'),
                      xaxis=dict(gridcolor='#1f2937'), legend=dict(bgcolor='rgba(0,0,0,0)', font=dict(size=11)))
    return fig



# ─────────────────────────────────────────────
# FRONTEND LAYOUT
# ─────────────────────────────────────────────
tabs = st.tabs(["🔍 Search & Analyze", "📊 AI Analysis", "🌍 Market Comparison", "💰 Valuation Model", "🏆 Industry Ranking", "🥇 Gold & Silver", "📅 Weekly Outlook", "🇮🇳 India Markets"])

# --- TAB 1: SEARCH & ANALYZE ---
with tabs[0]:
    st.html('''
<style>
@keyframes orbFloat1 { 0%,100% { transform: translate(0,0) scale(1); } 33% { transform: translate(80px,-60px) scale(1.1); } 66% { transform: translate(-40px,40px) scale(0.9); } }
@keyframes orbFloat2 { 0%,100% { transform: translate(0,0) scale(1); } 33% { transform: translate(-100px,50px) scale(1.2); } 66% { transform: translate(60px,-80px) scale(0.85); } }
@keyframes orbFloat3 { 0%,100% { transform: translate(0,0) scale(1); } 50% { transform: translate(50px,70px) scale(1.15); } }
@keyframes gridPulse { 0%,100% { opacity: 0.03; } 50% { opacity: 0.08; } }
@keyframes particleDrift { 0% { transform: translateY(0) translateX(0); opacity: 0; } 20% { opacity: 1; } 80% { opacity: 1; } 100% { transform: translateY(-300px) translateX(50px); opacity: 0; } }
@keyframes heroPulse { 0%,100% { opacity: 0.6; } 50% { opacity: 1; } }
</style>
<div style="position: relative; border-radius: 32px; overflow: hidden; margin-bottom: 40px; min-height: 520px; background: #030303;">
<!-- Animated Gradient Orbs -->
<div style="position:absolute; width:400px; height:400px; border-radius:50%; background: radial-gradient(circle, rgba(16,185,129,0.15) 0%, transparent 70%); top:10%; left:15%; animation: orbFloat1 12s ease-in-out infinite; filter: blur(60px);"></div>
<div style="position:absolute; width:350px; height:350px; border-radius:50%; background: radial-gradient(circle, rgba(59,130,246,0.12) 0%, transparent 70%); top:30%; right:10%; animation: orbFloat2 15s ease-in-out infinite; filter: blur(80px);"></div>
<div style="position:absolute; width:300px; height:300px; border-radius:50%; background: radial-gradient(circle, rgba(139,92,246,0.1) 0%, transparent 70%); bottom:10%; left:40%; animation: orbFloat3 18s ease-in-out infinite; filter: blur(70px);"></div>
<!-- Animated Grid -->
<div style="position:absolute; inset:0; background-image: linear-gradient(rgba(255,255,255,0.03) 1px, transparent 1px), linear-gradient(90deg, rgba(255,255,255,0.03) 1px, transparent 1px); background-size: 60px 60px; animation: gridPulse 8s ease-in-out infinite;"></div>
<!-- Floating Particles -->
<div style="position:absolute; width:3px; height:3px; border-radius:50%; background:#10b981; top:70%; left:20%; animation: particleDrift 6s linear infinite; box-shadow: 0 0 6px #10b981;"></div>
<div style="position:absolute; width:2px; height:2px; border-radius:50%; background:#3b82f6; top:80%; left:50%; animation: particleDrift 8s linear 2s infinite; box-shadow: 0 0 6px #3b82f6;"></div>
<div style="position:absolute; width:3px; height:3px; border-radius:50%; background:#8b5cf6; top:75%; left:75%; animation: particleDrift 7s linear 4s infinite; box-shadow: 0 0 6px #8b5cf6;"></div>
<div style="position:absolute; width:2px; height:2px; border-radius:50%; background:#10b981; top:85%; left:35%; animation: particleDrift 9s linear 1s infinite; box-shadow: 0 0 4px #10b981;"></div>
<div style="position:absolute; width:2px; height:2px; border-radius:50%; background:#fbbf24; top:90%; left:60%; animation: particleDrift 7.5s linear 3s infinite; box-shadow: 0 0 4px #fbbf24;"></div>
<!-- Dark fade overlay -->
<div style="position:absolute; inset:0; background: linear-gradient(180deg, transparent 0%, rgba(3,3,3,0.4) 70%, rgba(3,3,3,0.95) 100%);"></div>
<!-- Content -->
<div style="position: relative; z-index: 2; padding: 80px 20px 60px 20px; text-align: center;">
<div style="font-size: 11px; color: #10b981; font-weight: 700; letter-spacing: 4px; text-transform: uppercase; margin-bottom: 24px; animation: heroPulse 3s ease-in-out infinite;">● LIVE SYSTEM</div>
<div class="hero-title">Nexus AI Terminal</div>
<div class="hero-subtitle" style="margin: 0 auto 48px auto;">
Professional-grade equity research powered by live market data and open LLMs (GPT-OSS, Llama 3).<br>
Enter any public ticker to generate an instant, comprehensive institutional analysis.
</div>
<div style="display: grid; grid-template-columns: repeat(auto-fit, minmax(250px, 1fr)); gap: 24px; max-width: 1000px; margin: 0 auto;">
<div class="feature-card">
<div class="f-icon">🔍</div>
<div class="f-title">SEARCH</div>
<div class="f-desc">Enter any major ticker (AAPL, NVDA, GOOGL)</div>
</div>
<div class="feature-card">
<div class="f-icon">⚡</div>
<div class="f-title">ANALYZE</div>
<div class="f-desc">Live financial data is instantly processed via LLM</div>
</div>
<div class="feature-card">
<div class="f-icon">📈</div>
<div class="f-title">FORECAST</div>
<div class="f-desc">DCF valuations and backtested price forecasts</div>
</div>
</div>
</div>
</div>
    ''')

    # DEMO MODE — One-Click Preloaded Data
    demo_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'demo_profiles.json')
    if os.path.exists(demo_path):
        st.html('''
        <div style="max-width: 600px; margin: 0 auto 40px auto; background: rgba(59,130,246,0.05); border: 1px solid rgba(59,130,246,0.2); border-radius: 100px; padding: 16px 24px; display: flex; align-items: center; justify-content: space-between;">
            <div style="font-size: 14px; color: #e5e7eb; font-weight: 500;">
                <span style="color:#3b82f6; margin-right:8px;">🎯</span> 
                <b>Want robust data instantly?</b> Load the pre-analyzed demo dataset.
            </div>
        </div>
        ''')
        
        col_z, col_b, col_z2 = st.columns([1, 2, 1])
        with col_b:
            if st.button("Load Demo (50 Companies · All Sectors)", width="stretch"):
                with open(demo_path, 'r') as f:
                    demo_data = json.load(f)
                for ticker, data in demo_data.items():
                    brief = AnalystBrief(**{k: v for k, v in data.items() if k != 'sensitivity'})
                    st.session_state.briefs[ticker] = brief
                    st.session_state.macro_db[ticker] = data
                st.success("✅ Demo loaded! View Tabs 2–5.")
                time.sleep(1)
                st.rerun()

    # ── LIVE SEARCH BAR ──
    with st.container(key="panel_search"):
        st.html('''
        <div style="font-size: 13px; font-weight: 700; color: #10b981; text-transform: uppercase; letter-spacing: 2px; margin-bottom: 4px; text-align: center;">
            Initiate Live Analysis
        </div>
        ''')
        search_col1, search_col2 = st.columns([3, 1])
        with search_col1:
            search_ticker = st.text_input(
                "TICKER",
                placeholder="Search by name or ticker (e.g. Apple, NVDA, Tesla, JPM)...",
                label_visibility="collapsed",
                key="search_ticker_input"
            )
        with search_col2:
            analyze_btn = st.button("Analyze", width="stretch", type="primary", key="analyze_live_btn")
    st.html('''
    <div style="text-align: center; font-size: 12px; color: #71717a; margin: -8px 0 24px 0;">
        Search by company name or ticker symbol · Supports all major global exchanges
    </div>
    ''')

    # Process live search
    if analyze_btn and search_ticker:
        # Resolve company name to ticker
        with st.spinner("🔍 Resolving ticker..."):
            resolved_ticker, resolved_name = resolve_ticker(search_ticker)
        
        if not resolved_ticker:
            st.error("❌ Could not resolve that company. Please try a different name or ticker.")
        else:
            ticker_clean = resolved_ticker.upper().strip()
            if resolved_name and resolved_name.upper() != ticker_clean:
                st.html(f'''
<div style="max-width:600px; margin:0 auto 20px auto; background: rgba(16,185,129,0.05); border:1px solid rgba(16,185,129,0.15); border-radius:100px; padding:12px 24px; text-align:center;">
<span style="font-size:13px; color:#a1a1aa;">Resolved:</span>
<span style="font-size:14px; color:#10b981; font-weight:700; margin-left:8px;">{resolved_name}</span>
<span style="font-size:13px; color:#71717a; margin-left:4px;">({ticker_clean})</span>
</div>
                ''')
        
            with st.container(key="panel_pipeline"):
                st.html(f'<div class="t-panel-header">PIPELINE EXECUTION LOG — {ticker_clean}</div>')
                
                pb = st.progress(0)
                st_txt = st.empty()
                
                def upd_live(v, m):
                    pb.progress(min(v, 1.0))
                    st_txt.markdown(f"<span style='color:#10b981; font-family:monospace;'>[{v*100:02.0f}%] <b>[{ticker_clean}]</b> {m}</span>", unsafe_allow_html=True)
                
                result = run_llm_live(ticker_clean, upd_live)
                
                if result and result[0] is not None:
                    b, sector = result
                    st.session_state.briefs[ticker_clean] = b
                    b_dict = b.model_dump()
                    st.session_state.macro_db[ticker_clean] = b_dict
                    persist_to_db(ticker_clean, st.session_state.macro_db[ticker_clean])
                    
                    upd_live(1.0, "PROFILE GENERATED & PERSISTED ✓")
                    st.success(f"✅ **{b.company_name}** analyzed successfully! Navigate to **Tab 2 (AI Analysis)** to view the full report.")
                    time.sleep(2)
                    pb.empty()
                    st_txt.empty()
    
    # Show currently loaded companies
    if st.session_state.briefs:
        chips = ''.join(
            f'''<div style="background:#0a0a0a; border:1px solid #1f2937; border-radius:6px; padding:10px; text-align:center;">
                <div style="font-size:16px; font-weight:bold; color:#e5e7eb; font-family:'JetBrains Mono',monospace;">{_html_escape(tk)}</div>
                <div style="font-size:11px; color:#6b7280;">{_html_escape(st.session_state.briefs[tk].sector)}</div>
            </div>''' for tk in st.session_state.briefs)
        st.html(f'''
        <div class="t-panel" style="border-left: 3px solid #fbbf24;">
            <div class="t-panel-header" style="color: #fbbf24;">LOADED COMPANIES ({len(st.session_state.briefs)})</div>
            <div style="display:grid; grid-template-columns:repeat(auto-fill, minmax(130px, 1fr)); gap:8px;">{chips}</div>
        </div>
        ''')
    


    # Wipes the shared company database for every user, so admins only in pilot mode.
    if pilot_ui.is_admin(PILOT_USER) and st.button("🗑️ Clear Database & Reset Workflow"):
        with sqlite3.connect(DB_PATH) as conn:
            conn.cursor().execute("DELETE FROM companies")
            conn.commit()
        st.session_state.clear()
        st.session_state.pilot_user = PILOT_USER    # stay signed in
        st.cache_data.clear()
        st.rerun()

# --- TAB 2: TERMINAL ---
with tabs[1]:
    if not st.session_state.briefs:
        st.html('''
        <div style="text-align:center; padding: 100px 40px; margin-top: 40px; border-radius: 32px; background: rgba(255,255,255,0.02); border: 1px dashed rgba(255,255,255,0.1);">
            <div style="font-size: 48px; margin-bottom: 24px; opacity: 0.8;">📊</div>
            <div style="font-size: 20px; color: #ffffff; font-weight: 700; margin-bottom: 16px; letter-spacing: -0.5px;">Awaiting AI Analysis</div>
            <div style="font-size: 15px; color: #a1a1aa; line-height: 1.6; max-width: 500px; margin: 0 auto;">
                Return to the <b>Search</b> tab and enter a ticker symbol. The engine will automatically pull live data and generate a comprehensive institutional-grade brief here.
            </div>
        </div>
        ''')
    else:
        _t2_tickers = list(st.session_state.briefs.keys())
        _t2_labels = [f"{st.session_state.briefs[t].company_name} ({t})" for t in _t2_tickers]
        _t2_sel = st.selectbox("ACTIVE ASSET", _t2_labels, key="t2_target", label_visibility="collapsed")
        target = _t2_tickers[_t2_labels.index(_t2_sel)] if _t2_sel in _t2_labels else _t2_tickers[0]
        b = st.session_state.briefs[target]
        
        # LIVE MARKET DATA (yfinance)
        live = fetch_live_data(target)
        if live:
            cs = cur_sym(live.get('currency'))
            mcap_txt = (f"₹{_indian_group(float(live['market_cap']) / 1e7)} Cr"
                        if live.get('currency') == 'INR' and isinstance(live['market_cap'], (int, float))
                        else None)

            def fmt_num(v, prefix='', suffix='', decimals=2):
                if v == 'N/A' or v is None: return 'N/A'
                try:
                    v = float(v)
                    if abs(v) >= 1e12: return f'{prefix}{v/1e12:.{decimals}f}T{suffix}'
                    if abs(v) >= 1e9: return f'{prefix}{v/1e9:.{decimals}f}B{suffix}'
                    if abs(v) >= 1e6: return f'{prefix}{v/1e6:.{decimals}f}M{suffix}'
                    return f'{prefix}{v:,.{decimals}f}{suffix}'
                except (ValueError, TypeError):
                    return str(v)
            
            st.html(f'''
            <div class="live-strip">
                <div style="flex:1; min-width:140px; background:rgba(255,255,255,0.02); border:1px solid rgba(255,255,255,0.05); border-radius:16px; padding:20px; text-align:center; box-shadow: 0 4px 20px rgba(0,0,0,0.2);">
                    <div style="font-size:11px; color:#71717a; font-weight:600; letter-spacing:1px; margin-bottom:8px;">LIVE PRICE</div>
                    <div style="font-size:20px; color:#10b981; font-family:'Inter',sans-serif; font-weight:800; letter-spacing:-0.5px;">{cs}{fmt_num(live['price'], decimals=2)}</div>
                </div>
                <div style="flex:1; min-width:140px; background:rgba(255,255,255,0.02); border:1px solid rgba(255,255,255,0.05); border-radius:16px; padding:20px; text-align:center; box-shadow: 0 4px 20px rgba(0,0,0,0.2);">
                    <div style="font-size:11px; color:#71717a; font-weight:600; letter-spacing:1px; margin-bottom:8px;">MARKET CAP</div>
                    <div style="font-size:20px; color:#ffffff; font-family:'Inter',sans-serif; font-weight:800; letter-spacing:-0.5px;">{mcap_txt or fmt_num(live['market_cap'], prefix=cs)}</div>
                </div>
                <div style="flex:1; min-width:140px; background:rgba(255,255,255,0.02); border:1px solid rgba(255,255,255,0.05); border-radius:16px; padding:20px; text-align:center; box-shadow: 0 4px 20px rgba(0,0,0,0.2);">
                    <div style="font-size:11px; color:#71717a; font-weight:600; letter-spacing:1px; margin-bottom:8px;">P/E RATIO</div>
                    <div style="font-size:20px; color:#ffffff; font-family:'Inter',sans-serif; font-weight:800; letter-spacing:-0.5px;">{fmt_num(live['pe_ratio'], suffix='x', decimals=1)}</div>
                </div>
                <div style="flex:1; min-width:140px; background:rgba(255,255,255,0.02); border:1px solid rgba(255,255,255,0.05); border-radius:16px; padding:20px; text-align:center; box-shadow: 0 4px 20px rgba(0,0,0,0.2);">
                    <div style="font-size:11px; color:#71717a; font-weight:600; letter-spacing:1px; margin-bottom:8px;">EV/EBITDA</div>
                    <div style="font-size:20px; color:#ffffff; font-family:'Inter',sans-serif; font-weight:800; letter-spacing:-0.5px;">{fmt_num(live['ev_ebitda'], suffix='x', decimals=1)}</div>
                </div>
                <div style="flex:1; min-width:140px; background:rgba(255,255,255,0.02); border:1px solid rgba(255,255,255,0.05); border-radius:16px; padding:20px; text-align:center; box-shadow: 0 4px 20px rgba(0,0,0,0.2);">
                    <div style="font-size:11px; color:#71717a; font-weight:600; letter-spacing:1px; margin-bottom:12px;">52W RANGE</div>
                    <div style="font-size:14px; color:#a1a1aa; font-family:'Inter',sans-serif; font-weight:500;">{cs}{fmt_num(live['week52_low'], decimals=0)} — {cs}{fmt_num(live['week52_high'], decimals=0)}</div>
                </div>
                <div style="flex:1; min-width:140px; background:rgba(255,255,255,0.02); border:1px solid rgba(255,255,255,0.05); border-radius:16px; padding:20px; text-align:center; box-shadow: 0 4px 20px rgba(0,0,0,0.2);">
                    <div style="font-size:11px; color:#71717a; font-weight:600; letter-spacing:1px; margin-bottom:8px;">BETA</div>
                    <div style="font-size:20px; color:#fbbf24; font-family:'Inter',sans-serif; font-weight:800; letter-spacing:-0.5px;">{fmt_num(live['beta'], decimals=2) if live['beta'] != 'N/A' else 'N/A'}</div>
                </div>
            </div>
            ''')
        
        # ── VALIDATED PRICE FORECAST ──
        st.html('<div class="t-panel-header" style="margin-top:8px;">PRICE FORECAST // WALK-FORWARD VALIDATED</div>')
        render_forecast_panel(equity_spec(target, b.company_name, getattr(b, 'currency', 'USD')), key=f"eq_{target}", color='#3b82f6')
        
        # Scorecard: computed scores say which inputs they used; AI scores say so.
        st.html(scorecard_html(b))

        c_left, c_right = st.columns([2, 1])
        with c_left:
            hls = ''.join([f'<li class="insight-item">{_html_escape(h)}</li>' for h in b.financial_highlights])
            st.html(f'''
            <div class="t-panel">
                <div class="t-panel-header">ANALYST TAKE // NO RATING</div>
                <div class="verdict-box"><div class="verdict-text">{_html_escape(fund.neutral_take(b.analyst_verdict))}</div></div>
                <div class="t-panel-header" style="margin-top:32px;">CORE BUSINESS MODEL</div>
                <div style="color:#d4d4d8; font-size:15px; line-height:1.7; margin-bottom: 32px; font-weight: 300;">{_html_escape(b.business_model)}</div>
                <div class="t-panel-header">FINANCIAL HIGHLIGHTS</div>
                <ul class="insight-list">{hls}</ul>
            </div>
            ''')
        
        with c_right:
            st.html(f'''
            <div class="t-panel" style="border-top: 4px solid #10b981; background: linear-gradient(180deg, rgba(16,185,129,0.05) 0%, rgba(15,15,15,0.6) 100%);">
                <div class="t-panel-header" style="color: #10b981; border-bottom:none;">BULL CASE SCENARIO</div>
                <div style="font-size:14px; color:#d4d4d8; line-height:1.6; font-weight:300;">{_html_escape(b.bull_case)}</div>
            </div>
            
            <div class="t-panel" style="border-top: 4px solid #ef4444; background: linear-gradient(180deg, rgba(239,68,68,0.05) 0%, rgba(15,15,15,0.6) 100%);">
                <div class="t-panel-header" style="color: #ef4444; border-bottom:none;">BEAR CASE SCENARIO</div>
                <div style="font-size:14px; color:#d4d4d8; line-height:1.6; font-weight:300;">{_html_escape(b.bear_case)}</div>
            </div>
            ''')
        

        
        # PDF Export
        try:
            dcf_pv, _ = simulate_dcf(float(b.fcf_base), float(b.wacc), float(b.growth_rate), fund.DCF_YEARS, b.near_growth)
            pdf_bytes = generate_report_pdf(b, target, pv=dcf_pv)
            st.download_button(
                label="📥 Export Analysis Report (PDF)",
                data=pdf_bytes,
                file_name=f"nexus_report_{target}.pdf",
                mime="application/pdf",
                key=f"pdf_{target}"
            )
        except Exception as e:
            st.warning(f"PDF export temporarily unavailable: {str(e)[:60]}")

# --- TAB 3: MACRO UNIVERSE ---
with tabs[2]:
    if not st.session_state.macro_db:
        st.html('''
        <div class="t-panel" style="text-align:center; padding: 60px 40px; color: #6b7280;">
            <div style="font-size: 40px; margin-bottom: 16px;">🌍</div>
            <div style="font-size: 16px; color: #9ca3af; font-weight: 600; margin-bottom: 12px;">Market Stress Test Simulator</div>
            <div style="font-size: 13px; line-height: 1.6; max-width: 500px; margin: 0 auto;">
                This tab lets you simulate how real-world economic events (like interest rate hikes or inflation spikes) would impact the companies you've analyzed.<br><br>
                • A scatter plot will map all companies by <b>Innovation vs. Risk</b><br>
                • Interactive sliders let you model "what if" macro scenarios<br>
                • The estimated <b>Market Cap Variance</b> updates live<br><br>
                <span style="color: #fbbf24;">→ Upload at least one report in Tab 1 to activate this module.</span>
            </div>
        </div>
        ''')
    else:
        st.html('<div class="t-panel-header" style="margin-bottom: 16px;">MARKET COMPARISON MODULE</div>')
        
        t3_tabs = st.tabs(["🎯 Individual Profile", "⚖️ Head-to-Head Comparison", "🔗 Correlation Matrix"])
        
        with t3_tabs[0]:
            st.info("Select a company to see its strengths and weaknesses visualized as a radar chart.")
            _t3_tickers = list(st.session_state.macro_db.keys())
            _t3_labels = [f"{st.session_state.briefs[t].company_name} ({t})" if t in st.session_state.briefs else t for t in _t3_tickers]
            _t3_sel = st.selectbox("Select Target Company", _t3_labels, key="t3_target_single")
            target_t3 = _t3_tickers[_t3_labels.index(_t3_sel)] if _t3_sel in _t3_labels else _t3_tickers[0]
            
            # Build scores dict for the selected company
            v_data = st.session_state.macro_db[target_t3]
            scores = v_data.get('competitive_scores', {}) if isinstance(v_data, dict) else {}
            mgmt = v_data.get('management_tone_score', 5) if isinstance(v_data, dict) else 5
            
            if isinstance(scores, dict):
                scores_flat = {**scores, 'management_tone_score': mgmt}
            else:
                scores_flat = {'innovation': 5, 'market_position': 5, 'financial_health': 5, 'risk_profile': 5, 'management_tone_score': mgmt}
            
            rc1, rc2 = st.columns([1, 1])
            with rc1:
                st.plotly_chart(c_radar_chart(target_t3, scores_flat), width="stretch")
            with rc2:
                # Interpretation
                inn_v = scores_flat.get('innovation', 5)
                fin_v = scores_flat.get('financial_health', 5)
                risk_v = scores_flat.get('risk_profile', 5)
                mkt_v = scores_flat.get('market_position', 5)
                
                def interpret(val): return '🟢 Strong' if val >= 7 else ('🟡 Average' if val >= 4 else '🔴 Weak')
                def risk_interpret(val): return '🟢 Low Risk' if val <= 3 else ('🟡 Moderate' if val <= 6 else '🔴 High Risk')
                
                st.html(f'''
                <div class="t-panel" style="margin-top: 10px; background: #0a0a0a;">
                    <div class="t-panel-header">WHAT THIS MEANS</div>
                    <div style="font-size: 13px; color: #d1d5db; line-height: 2;">
                        <b>Innovation ({inn_v}/10):</b> {interpret(inn_v)} — R&D and product pipeline strength<br>
                        <b>Market Position ({mkt_v}/10):</b> {interpret(mkt_v)} — competitive market dominance<br>
                        <b>Financial Health ({fin_v}/10):</b> {interpret(fin_v)} — balance sheet and cash reserves<br>
                        <b>Risk Profile ({risk_v}/10):</b> {risk_interpret(risk_v)} — exposure to external threats<br>
                        <b>Mgmt Tone ({mgmt}/10):</b> {interpret(mgmt)} — how confident is the leadership team<br>
                    </div>
                </div>
                ''')
                
        with t3_tabs[1]:
            st.info("Select two or more companies to compare them head-to-head across key competitive dimensions.")
            if len(st.session_state.macro_db) >= 2:
                # Default to first two companies in DB
                default_targets = list(st.session_state.macro_db.keys())[:2]
                compare_targets = st.multiselect("Select Assets to Compare", list(st.session_state.macro_db.keys()), default=default_targets, key="t3_compare_multi")
                
                if len(compare_targets) >= 2:
                    filtered_db = {k: st.session_state.macro_db[k] for k in compare_targets}
                    st.plotly_chart(c_comparison_bars(filtered_db), width="stretch")
                else:
                    st.warning("⚠️ Please select at least 2 companies from the dropdown above to generate the comparison chart.")
            else:
                st.warning("⚠️ You need to upload and ingest at least 2 companies in Tab 1 to unlock Head-to-Head Comparison.")
                
        with t3_tabs[2]:
            st.info("CLASSICAL ANALYTICS: This is a statistical correlation heatmap (not AI-generated). It uses the Pearson coefficient to measure linear relationships between metrics across all analyzed companies.")
            if len(st.session_state.macro_db) >= 2:
                corr_data = []
                for k, v in st.session_state.macro_db.items():
                    scores = v.get('competitive_scores', {}) if isinstance(v, dict) else {}
                    if isinstance(scores, dict):
                        corr_data.append({
                            'Innovation': scores.get('innovation', 5),
                            'Market Position': scores.get('market_position', 5),
                            'Financial Health': scores.get('financial_health', 5),
                            'Risk Profile': scores.get('risk_profile', 5),
                            'Mgmt Tone': v.get('management_tone_score', 5) if isinstance(v, dict) else 5
                        })
                
                if len(corr_data) >= 2:
                    corr_df = pd.DataFrame(corr_data)
                    corr_matrix = corr_df.corr().fillna(0) # Fix NaN when variance is 0
                    
                    fig_corr = go.Figure(data=go.Heatmap(
                        z=corr_matrix.values,
                        x=corr_matrix.columns.tolist(),
                        y=corr_matrix.columns.tolist(),
                        colorscale=[[0, '#ef4444'], [0.5, '#111827'], [1, '#10b981']],
                        zmin=-1, zmax=1,
                        text=np.round(corr_matrix.values, 2),
                        texttemplate='%{text}',
                        textfont=dict(size=14, color='#e5e7eb'),
                        hovertemplate='%{x} vs %{y}: %{z:.2f}<extra></extra>'
                    ))
                    fig_corr.update_layout(**BASE_CHART, height=400, margin=dict(l=0, r=0, t=20, b=0),
                                            xaxis=dict(side='bottom'), yaxis=dict(autorange='reversed'))
                    st.plotly_chart(fig_corr, width="stretch")
                    
                    # Interpretation
                    st.html('''
                    <div style="font-size: 12px; color: #9ca3af; line-height: 1.6; padding: 12px; background: #0a0a0a; border: 1px solid #1f2937; border-radius: 4px; margin-top: 10px;">
                        <b style="color: #fbbf24;">How to read this:</b> Each cell shows the Pearson correlation coefficient (-1 to +1) between two metrics.
                        <b style="color: #10b981;">Green = positively correlated</b> (when one goes up, the other tends to go up).
                        <b style="color: #ef4444;">Red = negatively correlated</b> (when one goes up, the other tends to go down).
                        This is a classical statistical method computed across your entire custom cohort, not an AI generation.
                    </div>
                    ''')
            else:
                st.warning("⚠️ You need to upload and ingest at least 2 companies in Tab 1 to generate the Correlation Matrix.")
                
# --- TAB 4: DCF SIMULATOR ---
with tabs[3]:
    if not st.session_state.briefs:
        st.html('''
        <div class="t-panel" style="text-align:center; padding: 60px 40px; color: #6b7280;">
            <div style="font-size: 40px; margin-bottom: 16px;">💰</div>
            <div style="font-size: 16px; color: #9ca3af; font-weight: 600; margin-bottom: 12px;">Intrinsic Value Calculator (DCF Model)</div>
            <div style="font-size: 13px; line-height: 1.6; max-width: 500px; margin: 0 auto;">
                This tab calculates how much a company is truly worth using a <b>Discounted Cash Flow</b> model — one of the most popular methods used by Wall Street analysts.<br><br>
                • The AI auto-extracts financial inputs (cash flow, growth rate, cost of capital) from the report<br>
                • You can override any number and watch the <b>intrinsic value chart update in real-time</b><br>
                • A bar chart visualizes future cash flows and the terminal value<br><br>
                <div style="margin-top: 20px; padding: 12px; border: 1px solid #fbbf24; background: rgba(251, 191, 36, 0.1); border-radius: 6px; display: inline-block;">
                    <b style="color: #fbbf24;">Action Required:</b> Go to the <b>🔍 Search &amp; Analyze</b> tab and analyse a company (or load the demo).
                </div>
            </div>
        </div>
        ''')
    else:
        _t4_tickers = list(st.session_state.briefs.keys())
        _t4_labels = [f"{st.session_state.briefs[t].company_name} ({t})" for t in _t4_tickers]
        _t4_sel = st.selectbox("ACTIVE ASSET", _t4_labels, key="t4_target", label_visibility="collapsed")
        target_dcf = _t4_tickers[_t4_labels.index(_t4_sel)] if _t4_sel in _t4_labels else _t4_tickers[0]
        b = st.session_state.briefs[target_dcf]
        _cur = getattr(b, 'currency', 'USD') or 'USD'
        
        if b.dcf_note:
            st.warning(b.dcf_note)
        dc1, dc2 = st.columns([1, 2])
        with dc1, st.container(key=f"panel_dcf_inputs_{target_dcf}"):
            st.html('<div class="t-panel-header">DCF VARIABLES</div>')
            if b.score_basis or b.near_growth is not None:
                st.info("Starting values come from reported financials: last fiscal year's free cash flow, "
                        "a CAPM cost of capital from beta, and recent revenue growth. Override any of them.")
            else:
                st.info("Starting values were estimated by the AI. Override them with your own assumptions.")

            st.html('<div style="font-size: 10px; color: #6b7280; margin-bottom: 4px; margin-top: 12px;">DISCOUNT RATE (WACC)</div>')
            wacc = st.number_input("WACC", min_value=0.01, max_value=0.30, value=float(b.wacc), step=0.005, format="%.3f", label_visibility="collapsed", key=f"wacc_{target_dcf}", help="Weighted Average Cost of Capital. Determines the discount applied to future cash flows.")

            st.html('<div style="font-size: 10px; color: #6b7280; margin: 16px 0 4px 0;">NEAR-TERM FCF GROWTH (YEAR 1)</div>')
            _g1_default = float(b.near_growth) if b.near_growth is not None else float(b.growth_rate)
            g1 = st.number_input("Near-term growth", min_value=-0.20, max_value=0.40, value=_g1_default, step=0.01, format="%.3f", label_visibility="collapsed", key=f"g1_{target_dcf}", help="Growth in year 1. It fades in a straight line to the terminal rate by the final year.")

            st.html('<div style="font-size: 10px; color: #6b7280; margin: 16px 0 4px 0;">TERMINAL GROWTH RATE</div>')
            g = st.number_input("Growth", min_value=-0.05, max_value=0.10, value=float(b.growth_rate), step=0.005, format="%.3f", label_visibility="collapsed", key=f"g_{target_dcf}", help="The expected perpetual growth rate after the projection horizon. Keep it below long-run GDP growth.")

            st.html(f'<div style="font-size: 10px; color: #6b7280; margin: 16px 0 4px 0;">BASE FCF ({_cur} MILLIONS)</div>')
            fcf = st.number_input("FCF", value=float(b.fcf_base), step=100.0, label_visibility="collapsed", key=f"fcf_{target_dcf}", help="Free cash flow of the last fiscal year, the starting point of the projection.")

            st.html('<div style="font-size: 10px; color: #6b7280; margin: 16px 0 4px 0;">PROJECTION HORIZON (YRS)</div>')
            years = st.slider("Years", 3, 15, fund.DCF_YEARS, label_visibility="collapsed", key=f"yrs_{target_dcf}")

        with dc2, st.container(key=f"panel_dcf_value_{target_dcf}"):
            st.html('<div class="t-panel-header">INTRINSIC VALUE MODELER</div>')
            pv, vals = simulate_dcf(fcf, wacc, g, years, g1)
            tv = pv - sum(vals)
            st.plotly_chart(c_dcf_sim(vals, tv, pv, years, _cur), width="stretch")

            per_share = fund.per_share_value(pv, b.net_debt_m, b.shares_m)
            live_px = (fetch_live_data(target_dcf) or {}).get('price')
            try:
                live_px = float(live_px)
            except (TypeError, ValueError):
                live_px = None
            if per_share is not None:
                gap_txt = ''
                if live_px:
                    gap = per_share / live_px - 1
                    color = '#10b981' if gap >= 0 else '#ef4444'
                    gap_txt = (f' The market price is <b>{fmt_price(live_px, _cur)}</b>, so this model puts fair value '
                               f'<b style="color:{color};">{abs(gap):.0%} {"above" if gap >= 0 else "below"}</b> it. '
                               + ('A large gap below usually means the market expects faster or longer growth than these inputs; '
                                  'try raising near-term growth or the horizon to see what the price implies.' if gap < -0.15 else ''))
                value_txt = (f'Subtracting net debt of {fmt_money_m(b.net_debt_m or 0, _cur)} and dividing by '
                             f'{b.shares_m:,.0f}M shares gives an equity value of <b style="color:#10b981;">'
                             f'{fmt_price(per_share, _cur)} per share</b>.{gap_txt}')
            else:
                value_txt = 'Net debt or share count is unavailable for this company, so no per-share value is shown.'
            st.html(f'''
            <div style="font-size: 13px; color: #d1d5db; line-height: 1.8; padding: 12px; background: #0a0a0a; border: 1px solid #1f2937; border-radius: 4px; margin-top: 8px;">
                <b style="color: #fbbf24;">What this means:</b> Projecting {years} years of free cash flow (blue bars, shown at today's value) and the value of everything after (purple bar) gives <b>{target_dcf}</b> an enterprise value of about <b style="color: #10b981;">{fmt_money_m(pv, _cur)}</b>. {value_txt}
            </div>
            ''')

        # CLASSICAL ANALYTICS: Monte Carlo Simulation
        with st.container(key=f"panel_mc_{target_dcf}"):
            st.html('<div class="t-panel-header">CLASSICAL ANALYTICS: MONTE CARLO SIMULATION (1,000 TRIALS)</div>')
            st.info("This is a classical statistical method, not AI. It runs 1,000 randomized versions of the DCF above, drawing WACC and terminal growth around your current inputs (about ±15% and ±20%). The resulting distribution shows the range of possible valuations and the probability of each outcome.")
        
            np.random.seed(42)
            n_sims = 1000
            wacc_range = np.random.normal(wacc, wacc * 0.15, n_sims)
            wacc_range = np.clip(wacc_range, 0.01, 0.30)
            g_range = np.random.normal(g, abs(g) * 0.20 + 0.005, n_sims)
            g_range = np.clip(g_range, -0.05, 0.10)
        
            mc_results = []
            for w_i, g_i in zip(wacc_range, g_range):
                if w_i > g_i:
                    pv_i, _ = simulate_dcf(fcf, w_i, g_i, years, g1)
                    mc_results.append(pv_i)
        
            mc_results = np.array(mc_results)
            mc_results = mc_results[mc_results > 0]  # filter invalid
        
            if len(mc_results) > 10:
                p5 = np.percentile(mc_results, 5)
                p50 = np.percentile(mc_results, 50)
                p95 = np.percentile(mc_results, 95)
            
                fig_mc = go.Figure()
                fig_mc.add_trace(go.Histogram(x=mc_results, nbinsx=50, marker_color='#3b82f6', opacity=0.7, name='Simulated Valuations'))
                fig_mc.add_vline(x=p50, line_dash='dash', line_color='#fbbf24', annotation_text=f'Median: {fmt_money_m(p50, _cur)}', annotation_font_color='#fbbf24')
                fig_mc.add_vline(x=p5, line_dash='dot', line_color='#ef4444', annotation_text=f'5th %: {fmt_money_m(p5, _cur)}', annotation_font_color='#ef4444')
                fig_mc.add_vline(x=p95, line_dash='dot', line_color='#10b981', annotation_text=f'95th %: {fmt_money_m(p95, _cur)}', annotation_font_color='#10b981')
                fig_mc.update_layout(**BASE_CHART, height=350, margin=dict(l=10, r=10, t=30, b=10),
                                    xaxis=dict(title=f'Estimated valuation ({_cur} millions)', gridcolor='#1f2937'),
                                    yaxis=dict(title='Frequency', gridcolor='#1f2937'),
                                    showlegend=False)
            
                mc1, mc2 = st.columns([2, 1])
                with mc1:
                    st.plotly_chart(fig_mc, width="stretch")
                with mc2:
                    st.html(f'''
                    <div style="display: flex; flex-direction: column; gap: 16px; margin-top: 10px;">
                        <div style="background: #0a0a0a; border: 1px solid #7f1d1d; border-radius: 6px; padding: 16px; text-align: center;">
                            <div style="font-size: 11px; color: #ef4444; font-weight: bold; letter-spacing: 0.5px;">BEARISH SKEW (5th %ile)</div>
                            <div style="font-size: 26px; color: #ef4444; font-family: 'JetBrains Mono', monospace; font-weight: bold;">{fmt_money_m(p5, _cur)}</div>
                        </div>
                        <div style="background: #0a0a0a; border: 1px solid #92400e; border-radius: 6px; padding: 16px; text-align: center;">
                            <div style="font-size: 11px; color: #fbbf24; font-weight: bold; letter-spacing: 0.5px;">MEDIAN EXPECTATION</div>
                            <div style="font-size: 26px; color: #fbbf24; font-family: 'JetBrains Mono', monospace; font-weight: bold;">{fmt_money_m(p50, _cur)}</div>
                        </div>
                        <div style="background: #0a0a0a; border: 1px solid #064e3b; border-radius: 6px; padding: 16px; text-align: center;">
                            <div style="font-size: 11px; color: #10b981; font-weight: bold; letter-spacing: 0.5px;">BULLISH SKEW (95th %ile)</div>
                            <div style="font-size: 26px; color: #10b981; font-family: 'JetBrains Mono', monospace; font-weight: bold;">{fmt_money_m(p95, _cur)}</div>
                        </div>
                    </div>
                    ''')
                
                st.html(f'''
                <div style="font-size: 12px; color: #9ca3af; margin-top: 16px; padding: 12px; background: #0a0a0a; border: 1px solid #1f2937; border-radius: 4px;">
                    <b style="color: #fbbf24;">What this means:</b> Out of 1,000 randomized scenarios, {target_dcf}'s valuation falls between 
                    <b style="color: #ef4444;">{fmt_money_m(p5, _cur)}</b> (pessimistic) and <b style="color: #10b981;">{fmt_money_m(p95, _cur)}</b> (optimistic) in 90% of scenarios.
                    The median estimate is <b style="color: #fbbf24;">{fmt_money_m(p50, _cur)}</b>. The spread shows how much the answer depends on two inputs nobody knows precisely.
                </div>
                ''')
        
        
        # SENSITIVITY ANALYSIS: WACC × Growth Rate Matrix
        st.html('<div class="t-panel-header" style="margin-top: 20px; margin-bottom: 12px;">SENSITIVITY ANALYSIS: WACC × GROWTH RATE MATRIX</div>')
        st.info("This classic equity research tool shows how the intrinsic value changes across different combinations of WACC (discount rate) and terminal growth rate. The highlighted cell is your current base case. Green = above base case; Red = below base case.")
        
        sens_df = build_sensitivity_table(fcf, wacc, g, years, g1)
        base_val = pv
        
        # Format for display
        styled_data = []
        for idx, row in sens_df.iterrows():
            styled_row = {}
            for col in sens_df.columns:
                val = row[col]
                if val is not None and not pd.isna(val):
                    styled_row[col] = f"{fmt_money_m(val, _cur)}"
                else:
                    styled_row[col] = "N/A"
            styled_data.append(styled_row)
        display_df = pd.DataFrame(styled_data, index=sens_df.index)
        
        # Build HTML table with conditional formatting
        table_html = '<table style="width:100%; border-collapse:collapse; font-family:\'JetBrains Mono\',monospace; font-size:12px;">'
        table_html += '<tr style="background:#0a0a0a;"><th style="padding:10px; border:1px solid #1f2937; color:#6b7280;">WACC \\ Growth</th>'
        for col in display_df.columns:
            table_html += f'<th style="padding:10px; border:1px solid #1f2937; color:#fbbf24; text-align:center;">{col}</th>'
        table_html += '</tr>'
        
        for i, (idx, row) in enumerate(display_df.iterrows()):
            table_html += f'<tr><td style="padding:10px; border:1px solid #1f2937; color:#3b82f6; font-weight:bold; background:#0a0a0a;">{idx}</td>'
            for j, col in enumerate(display_df.columns):
                raw_val = sens_df.iloc[i, j]
                cell_val = row[col]
                if raw_val is not None and not pd.isna(raw_val):
                    if raw_val > base_val * 1.05:
                        bg = 'rgba(16, 185, 129, 0.15)'; clr = '#10b981'
                    elif raw_val < base_val * 0.95:
                        bg = 'rgba(239, 68, 68, 0.15)'; clr = '#ef4444'
                    else:
                        bg = 'rgba(251, 191, 36, 0.15)'; clr = '#fbbf24'
                else:
                    bg = '#111'; clr = '#6b7280'
                table_html += f'<td style="padding:10px; border:1px solid #1f2937; text-align:center; background:{bg}; color:{clr};">{cell_val}</td>'
            table_html += '</tr>'
        table_html += '</table>'
        
        st.html(table_html)
        st.html('''
        <div style="font-size: 11px; color: #6b7280; margin-top: 8px; text-align: center;">
            <b style="color:#10b981;">■</b> Above base case &nbsp;&nbsp; <b style="color:#fbbf24;">■</b> Near base case (±5%) &nbsp;&nbsp; <b style="color:#ef4444;">■</b> Below base case
        </div>
        ''')

# --- TAB 5: INDUSTRY BENCHMARK ---
with tabs[4]:
    if not st.session_state.macro_db:
        st.html('''
        <div class="t-panel" style="text-align:center; padding: 60px 40px; color: #6b7280;">
            <div style="font-size: 40px; margin-bottom: 16px;">🏆</div>
            <div style="font-size: 16px; color: #9ca3af; font-weight: 600; margin-bottom: 12px;">Cross-Industry Benchmark Rankings</div>
            <div style="font-size: 13px; line-height: 1.6; max-width: 500px; margin: 0 auto;">
                This tab compares companies within the same industry to find out which ones are <b>outperforming their peers</b>.<br><br>
                • Select an industry (e.g., Technology) to see all analyzed companies in that sector<br>
                • The system automatically computes sector-wide averages for key metrics<br>
                • The <b>Quantitative Sector Matrix</b> visually highlights relative strength using gradient heatmaps<br><br>
                <span style="color: #fbbf24;">→ Upload reports for 2+ companies in Tab 1 to see meaningful comparisons.</span>
            </div>
        </div>
        ''')
    else:
        st.html('<div class="t-panel-header" style="margin-bottom: 16px;">INDUSTRY BENCHMARK SUMMARY</div>')
        st.info("Select an industry to algorithmically benchmark all ingested companies against their sector averages. The Quantitative Sector Matrix uses color gradients to highlight outperformance (darker green) versus underperformance.")
        
        # Get unique sectors
        sectors = set()
        for v in st.session_state.macro_db.values():
            sect = v.get('sector', 'Unknown') if isinstance(v, dict) else getattr(v, 'sector', 'Unknown')
            sectors.add(sect)
            
        c1, c2 = st.columns([1, 4])
        with c1:
            st.html('<div style="font-size: 10px; color: #6b7280; margin-bottom: 8px; margin-top: 12px;">TARGET INDUSTRY</div>')
            target_sector = st.selectbox("Sector", sorted(list(sectors)), label_visibility="collapsed", key="t5_sector")
            
        # Filter DB by sector
        sector_db = {k: v for k, v in st.session_state.macro_db.items() if (v.get('sector', 'Unknown') if isinstance(v, dict) else getattr(v, 'sector', 'Unknown')) == target_sector}
        
        if sector_db:
            # Calculate Averages safely
            def get_s(comp_data, metric_name):
                scores = comp_data.get('competitive_scores', {})
                metric_key = metric_name.lower().replace(' ', '_')
                if hasattr(scores, 'model_dump'):
                    return getattr(scores, metric_key, 0)
                elif isinstance(scores, dict):
                    return scores.get(metric_key, 0)
                return 0
            def get_m(comp_data):
                m = comp_data.get('management_tone_score', 0) if isinstance(comp_data, dict) else getattr(comp_data, 'management_tone_score', 0)
                return m

            avg_inn = sum([get_s(v, 'innovation') for v in sector_db.values()]) / len(sector_db)
            avg_risk = sum([get_s(v, 'risk_profile') for v in sector_db.values()]) / len(sector_db)
            avg_fin = sum([get_s(v, 'financial_health') for v in sector_db.values()]) / len(sector_db)
            avg_mgmt = sum([get_m(v) for v in sector_db.values()]) / len(sector_db)
            
            with c2:
                html = f'''<div class="metric-grid">
                <div class="m-card bull">
                    <div class="m-title">IND: INNO AVG</div>
                    <div class="m-val">{avg_inn:.1f}<span style="font-size:14px;color:#6b7280">/10</span></div>
                </div>
                <div class="m-card">
                    <div class="m-title">IND: FIN HEALTH AVG</div>
                    <div class="m-val">{avg_fin:.1f}<span style="font-size:14px;color:#6b7280">/10</span></div>
                </div>
                <div class="m-card bear">
                    <div class="m-title">IND: RISK AVG</div>
                    <div class="m-val">{avg_risk:.1f}<span style="font-size:14px;color:#6b7280">/10</span></div>
                </div>
                <div class="m-card">
                    <div class="m-title">IND: MGMT TONE AVG</div>
                    <div class="m-val">{avg_mgmt:.1f}<span style="font-size:14px;color:#6b7280">/10</span></div>
                </div>
                '''
                st.html(html + '</div>')
                
            st.html("<hr style='border-color: #1f2937; margin: 20px 0;'>")
            
            # Build DataFrame
            df_data = []
            for k, v in sector_db.items():
                inn = get_s(v, 'innovation')
                fin = get_s(v, 'financial_health')
                risk = get_s(v, 'risk_profile')
                mgmt = get_m(v)
                
                df_data.append({
                    "Asset Ticker": k,
                    "Innovation": inn,
                    "Financial Health": fin,
                    "Risk Profile": risk,
                    "Mgmt Tone": mgmt
                })
            
            df = pd.DataFrame(df_data).set_index("Asset Ticker")
            
            st.html('<div style="font-size: 11px; color: #9ca3af; margin-bottom: 8px;">QUANTITATIVE SECTOR MATRIX</div>')
            
            # Professional Screener Aesthetic using Native Streamlit Configurations (zero matplotlib dependency)
            st.dataframe(
                df,
                column_config={
                    "Innovation": st.column_config.ProgressColumn("Innovation", help="R&D Pipeline Score", format="%d", min_value=0, max_value=10),
                    "Financial Health": st.column_config.ProgressColumn("Financial Health", help="Balance Sheet Strength", format="%d", min_value=0, max_value=10),
                    "Risk Profile": st.column_config.ProgressColumn("Risk Profile", help="Lower is better", format="%d", min_value=0, max_value=10),
                    "Mgmt Tone": st.column_config.ProgressColumn("Mgmt Tone", help="Leadership confidence", format="%d", min_value=0, max_value=10),
                },
                width="stretch"
            )
            
        else:
            st.warning("No companies found in this sector yet.")


# --- TAB 6: PRECIOUS METALS ---
with tabs[5]:
    st.html('''
    <div style="margin: 8px 0 20px 0;">
        <div style="font-size:11px; color:#fbbf24; font-weight:700; letter-spacing:3px;">PRECIOUS METALS DESK</div>
        <div style="font-size:26px; color:#ffffff; font-weight:800; letter-spacing:-0.5px;">Gold &amp; Silver Forecasts</div>
        <div style="font-size:14px; color:#a1a1aa; max-width:820px; line-height:1.6; margin-top:6px;">
            Probabilistic price forecasts with calibrated ranges, validated by a walk-forward backtest against
            random-walk baselines. Needs no AI key; data is COMEX front-month futures from Yahoo Finance.
        </div>
    </div>
    ''')
    try:
        _g = cached_panel(ASSETS["gold"])
        _s = cached_panel(ASSETS["silver"])
        g_px, s_px = _g["target"], _s["target"]
        _ratio = (g_px / s_px.reindex(g_px.index)).dropna()
        _r1y = _ratio.iloc[-252:]
        _z = (_ratio.iloc[-1] - _r1y.mean()) / _r1y.std()

        def _chg(px, days):
            return px.iloc[-1] / px.iloc[-1 - days] - 1

        _stat_cards([
            ("GOLD", fmt_price(g_px.iloc[-1]), f"1D {_chg(g_px, 1):+.2%} · 1Y {_chg(g_px, 252):+.1%}", '#fbbf24'),
            ("SILVER", fmt_price(s_px.iloc[-1]), f"1D {_chg(s_px, 1):+.2%} · 1Y {_chg(s_px, 252):+.1%}", '#cbd5e1'),
            ("GOLD / SILVER RATIO", f"{_ratio.iloc[-1]:.1f}", f"{_z:+.1f}σ vs 1-year average", '#a78bfa'),
            ("AS OF", g_px.index[-1].strftime('%d %b %Y'), "daily close", '#e5e7eb'),
        ])
        metals_ok = True
    except DataUnavailable as exc:
        st.error(f"Could not load metals data from Yahoo Finance: {exc}")
        metals_ok = False

    if metals_ok:
        metal = st.radio("Metal", ["Gold", "Silver"], horizontal=True, key="metal_pick")
        spec = ASSETS[metal.lower()]
        render_forecast_panel(spec, key=f"metal_{spec.key}", color='#fbbf24' if metal == "Gold" else '#cbd5e1')
        pilot_ui.render_track_record({"gold", "silver"})
        with st.expander("Gold / silver ratio (5 years)"):
            st.plotly_chart(ratio_chart(g_px, s_px), width="stretch", key="gs_ratio")
            st.caption("Ounces of silver needed to buy one ounce of gold. Its 1-year z-score is one of the model's features.")


# --- TAB 7: WEEKLY OUTLOOK ---
with tabs[6]:
    st.html("""
    <div style="margin: 8px 0 20px 0;">
        <div style="font-size:11px; color:#fbbf24; font-weight:700; letter-spacing:3px;">WEEK-AHEAD DESK</div>
        <div style="font-size:26px; color:#ffffff; font-weight:800; letter-spacing:-0.5px;">Weekly Outlook</div>
        <div style="font-size:14px; color:#a1a1aa; max-width:860px; line-height:1.6; margin-top:6px;">
            A daily briefing for the next five sessions: the chart read (trend, momentum, RSI, MACD), the macro drivers
            (US dollar, 10-year yield, VIX), key levels, and the backtested 80% range day by day. The bias call is graded
            against its own 3-year record, so you can see how much weight it deserves. Updates with each new close.
        </div>
    </div>
    """)
    _wk_choices = {"Gold": (ASSETS["gold"], '#fbbf24'), "Silver": (ASSETS["silver"], '#cbd5e1'),
                   "Gold (₹/10 g)": (INDIA_ASSETS["gold_inr"], '#fbbf24'),
                   "Silver (₹/kg)": (INDIA_ASSETS["silver_inr"], '#cbd5e1')}
    _wk_pick = st.radio("Asset", list(_wk_choices), horizontal=True, key="wk_pick")
    _wk_spec, _wk_col = _wk_choices[_wk_pick]
    try:
        with st.spinner(f"Building the week-ahead outlook for {_wk_spec.name}..."):
            _wk_panel = cached_panel(_wk_spec)
            _wk_res = cached_forecast(_wk_spec, 5)
        _wk_fmt = lambda v: fmt_price(v, _wk_spec.currency)  # noqa: E731
        ol = build_outlook(_wk_panel["target"], _wk_panel["drivers"], _wk_spec.key, _wk_res, fmt=_wk_fmt)
    except (DataUnavailable, ValueError) as exc:
        st.warning(f"Weekly outlook unavailable for {_wk_spec.name}: {exc}")
        ol = None

    if ol is not None:
        _bias_col = '#10b981' if ol.score >= 3 else '#ef4444' if ol.score <= -3 else '#fbbf24'
        _better = max(ol.up_rate, 1 - ol.up_rate)
        _stat_cards([
            ("LAST CLOSE", _wk_fmt(ol.last_price), ol.as_of.strftime('%a %d %b %Y'), '#ffffff'),
            ("BIAS", ol.bias.upper(), f"score {ol.score:+d} of {ol.max_score}", _bias_col),
            ("WEEK 80% RANGE", f"{_wk_fmt(ol.week_lo80)} – {_wk_fmt(ol.week_hi80)}",
             f"{ol.week_lo80 / ol.last_price - 1:+.1%} / {ol.week_hi80 / ol.last_price - 1:+.1%}", '#e5e7eb'),
            ("P(HIGHER IN 5 DAYS)", f"{ol.p_up:.0%}", "calibrated on backtest", '#10b981' if ol.p_up >= 0.5 else '#ef4444'),
            ("BIAS TRACK RECORD", f"{ol.score_hit_rate:.0%}" if np.isfinite(ol.score_hit_rate) else "—",
             f"vs {_better:.0%} naive, last 3 years", '#a78bfa'),
        ])
        st.html(f'<div style="border-left:3px solid {_bias_col}; background:{_bias_col}10; border-radius:10px; '
                f'padding:14px 18px; margin-bottom:16px; color:#d4d4d8; font-size:14px; line-height:1.7;">'
                f'<b style="color:{_bias_col};">THIS WEEK</b> · {_html_escape(ol.summary)}</div>')
        st.plotly_chart(outlook_chart(_wk_res, ol.supports, ol.resistances, color=_wk_col), width="stretch",
                        key=f"wk_chart_{_wk_spec.key}")
        age_days = (pd.Timestamp.now().normalize() - ol.as_of.normalize()).days
        if age_days > 4:
            st.warning(f"Latest close is from {ol.as_of:%d %b %Y} ({age_days} days old); treat this outlook as stale.")

        _c1, _c2 = st.columns([3, 2])
        with _c1:
            st.markdown("**Signals**")
            _arrow = {1: "▲ supportive", -1: "▼ weighing", 0: "• neutral"}
            st.dataframe(pd.DataFrame(
                [{"Type": s.group, "Signal": s.name, "Reading": s.reading, "Lean": _arrow[s.lean], "Why it matters": s.why}
                 for s in ol.signals]).set_index("Signal"), width="stretch")
        with _c2:
            st.markdown("**Key levels (closing prices)**")
            _lv = ([{"Level": k, "Price": _wk_fmt(v), "Side": "Resistance"} for k, v in reversed(ol.resistances)]
                   + [{"Level": "Last close", "Price": _wk_fmt(ol.last_price), "Side": "—"}]
                   + [{"Level": k, "Price": _wk_fmt(v), "Side": "Support"} for k, v in ol.supports])
            st.dataframe(pd.DataFrame(_lv).set_index("Level"), width="stretch")
        st.markdown("**Day by day**")
        st.dataframe(ol.daily.map(_wk_fmt), width="stretch")
        st.caption("Each day's range is the 5-day calibrated forecast interpolated with the square root of time, so "
                   "about 1 day in 5 should close outside its band. Holidays are not skipped.")
        with st.expander("ℹ️ How the weekly outlook works"):
            st.markdown(
                "- **Technicals** (from daily closes): price vs the 50- and 200-day averages, the 50/200 cross, 20-session "
                "momentum, MACD histogram, and RSI(14), which leans only at extremes and then against the move.\n"
                "- **Drivers**: the 5-day change in the US dollar index, the US 10-year yield and the VIX. Moves smaller "
                "than a quarter of their typical weekly move count as neutral.\n"
                "- **Bias**: each signal adds +1 or −1; a total of +3 or more is a bullish lean, −3 or less bearish. "
                "Its track record compares the sign of the score with the actual 5-day move on every day of the last "
                "~3 years, against simply betting on the more common outcome.\n"
                "- **Levels**: last week's floor-trader pivots (from closes), the 20-day high/low, moving averages and "
                "the 52-week high; the three nearest on each side are shown.\n"
                "- **Range and P(higher)**: the validated 5-day forecast from the Gold & Silver desk.\n\n"
                "*A statistical briefing, not investment advice.*"
            )


# --- TAB 8: INDIA MARKETS ---
with tabs[7]:
    st.html('''
    <div style="margin: 8px 0 20px 0;">
        <div style="font-size:11px; color:#f97316; font-weight:700; letter-spacing:3px;">INDIA MARKETS DESK</div>
        <div style="font-size:26px; color:#ffffff; font-weight:800; letter-spacing:-0.5px;">NIFTY, SENSEX, Rupee, Gold &amp; Silver in ₹</div>
        <div style="font-size:14px; color:#a1a1aa; max-width:860px; line-height:1.6; margin-top:6px;">
            Backtested probabilistic forecasts for Indian indices, USD/INR, and gold and silver in rupees. Drivers include
            India VIX, USD/INR and global markets (US data lagged a day, since US markets close after India).
            For individual NSE stocks, search them in <b>🔍 Search &amp; Analyze</b> (e.g. Reliance, TCS, HDFC Bank).
        </div>
    </div>
    ''')

    def _chg_txt(px):
        one_d = px.iloc[-1] / px.iloc[-2] - 1
        one_y = px.iloc[-1] / px.iloc[-253] - 1 if len(px) > 253 else float("nan")
        return f"1D {one_d:+.2%} · 1Y {one_y:+.1%}"

    india_ok = True
    try:
        with st.spinner("Loading Indian market data..."):
            _in = {k: cached_panel(INDIA_ASSETS[k]) for k in ("nifty", "sensex", "banknifty", "usdinr", "gold_inr", "silver_inr")}
        _ivix = _in["nifty"]["drivers"].get("indiavix")
        _cards = [
            ("NIFTY 50", f"{_in['nifty']['target'].iloc[-1]:,.2f}", _chg_txt(_in["nifty"]["target"]), '#ffffff'),
            ("SENSEX", f"{_in['sensex']['target'].iloc[-1]:,.2f}", _chg_txt(_in["sensex"]["target"]), '#ffffff'),
            ("NIFTY BANK", f"{_in['banknifty']['target'].iloc[-1]:,.2f}", _chg_txt(_in["banknifty"]["target"]), '#ffffff'),
        ]
        if _ivix is not None and _ivix.notna().any():
            _cards.append(("INDIA VIX", f"{_ivix.dropna().iloc[-1]:.2f}", "expected 30-day NIFTY volatility, %", '#a78bfa'))
        _stat_cards(_cards)
        _stat_cards([
            ("USD / INR", fmt_price(_in["usdinr"]["target"].iloc[-1], "INR"), _chg_txt(_in["usdinr"]["target"]), '#38bdf8'),
            ("GOLD (₹ / 10 g)", fmt_price(_in["gold_inr"]["target"].iloc[-1], "INR"), _chg_txt(_in["gold_inr"]["target"]), '#fbbf24'),
            ("SILVER (₹ / kg)", fmt_price(_in["silver_inr"]["target"].iloc[-1], "INR"), _chg_txt(_in["silver_inr"]["target"]), '#cbd5e1'),
            ("AS OF", _in["nifty"]["target"].index[-1].strftime('%d %b %Y'), "last NSE close", '#e5e7eb'),
        ])
    except DataUnavailable as exc:
        st.error(f"Could not load Indian market data from Yahoo Finance: {exc}")
        india_ok = False

    if india_ok:
        _india_choices = {
            "NIFTY 50": ("nifty", '#f97316'), "SENSEX": ("sensex", '#f97316'), "NIFTY Bank": ("banknifty", '#f97316'),
            "USD / INR": ("usdinr", '#38bdf8'), "Gold (₹/10 g)": ("gold_inr", '#fbbf24'), "Silver (₹/kg)": ("silver_inr", '#cbd5e1'),
        }
        _pick = st.radio("Asset", list(_india_choices), horizontal=True, key="india_pick")
        _k, _col = _india_choices[_pick]
        render_forecast_panel(INDIA_ASSETS[_k], key=f"in_{_k}", color=_col)
        pilot_ui.render_track_record(set(INDIA_ASSETS))
        if _k in ("gold_inr", "silver_inr"):
            st.caption(
                "Rupee metal prices are COMEX futures converted at USD/INR (international parity). Indian retail and MCX "
                "prices are higher by import duty and 3% GST, so compare percentage moves rather than levels."
            )


# --- FOOTER: pilot feedback and system status ---
st.divider()
if pilot_ui.pilot_mode():
    pilot_ui.render_feedback(PILOT_USER)
pilot_ui.render_status()
