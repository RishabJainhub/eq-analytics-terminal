"""Company fundamentals, transparent scores and DCF inputs.

The AI brief used to make up every number in the scorecard and the DCF. This
module replaces the parts that can be measured with values computed from
reported financials (Yahoo Finance via yfinance), so the same company always
gets the same score and every score can be explained:

* ``financial_health`` and ``risk_profile`` (1-10) are rule-based scores from
  leverage, liquidity, cash generation, profitability and beta.
* The DCF starts from the latest reported annual free cash flow, a CAPM-based
  WACC and the company's own revenue growth, and is converted to a value per
  share that can be compared with the market price.
* ``neutral_take`` removes buy/sell ratings and price targets from AI text, since
  the app is a learning tool and its backtests show no forecasting edge.

Everything except ``fetch_fundamentals`` is pure and unit-tested.
"""

from __future__ import annotations

import logging
import math
import re

log = logging.getLogger(__name__)

# Long-run risk-free rates and terminal growth by reporting currency (approximate,
# Dec 2026). Terminal growth stays below the risk-free rate.
RISK_FREE = {"USD": 0.0425, "INR": 0.066, "EUR": 0.027, "GBP": 0.045, "JPY": 0.015,
             "CNY": 0.018, "HKD": 0.04, "CAD": 0.033, "AUD": 0.043, "TWD": 0.016}
TERMINAL_GROWTH = {"INR": 0.045, "JPY": 0.01, "CNY": 0.02, "TWD": 0.015}
EQUITY_RISK_PREMIUM = 0.05
CREDIT_SPREAD = 0.015
TAX_RATE = 0.21
WACC_BOUNDS = (0.06, 0.15)
NEAR_GROWTH_BOUNDS = (-0.05, 0.20)
DCF_YEARS = 10
# Banks and insurers fund themselves through their balance sheet, so free cash
# flow and net debt do not mean what they mean elsewhere.
FINANCIAL_SECTORS = {"Financial Services", "Financials"}


# ─────────────────────────────────────────────
# Data
# ─────────────────────────────────────────────

def _num(v):
    """Float or None (Yahoo mixes None, NaN, strings and 'Infinity')."""
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return f if math.isfinite(f) else None


def _latest_row(frame, *names):
    """Latest non-missing value of the first matching row of a yfinance statement."""
    if frame is None or getattr(frame, "empty", True):
        return None
    for name in names:
        if name in frame.index:
            for v in frame.loc[name].tolist():  # columns are newest first
                f = _num(v)
                if f is not None:
                    return f
    return None


def fetch_fundamentals(ticker: str) -> dict:
    """Fundamentals for one ticker from yfinance, or {} when unavailable."""
    try:
        import yfinance as yf
        tk = yf.Ticker(ticker)
        info = tk.info or {}
    except Exception as e:  # network, rate limit, unknown ticker
        log.warning("fundamentals unavailable for %s: %s", ticker, e)
        return {}
    if not info:
        return {}

    fcf = rd = None
    try:
        cf = tk.cashflow
        fcf = _latest_row(cf, "Free Cash Flow")
        if fcf is None:
            ocf = _latest_row(cf, "Operating Cash Flow")
            capex = _latest_row(cf, "Capital Expenditure")
            if ocf is not None and capex is not None:
                fcf = ocf + capex  # capex is reported as a negative number
    except Exception as e:
        log.info("no cash flow statement for %s: %s", ticker, e)
    try:
        rd = _latest_row(tk.income_stmt, "Research And Development")
    except Exception:
        pass

    d2e = _num(info.get("debtToEquity"))
    currency = (info.get("currency") or "USD").upper()
    return {
        "ticker": ticker,
        "name": info.get("longName") or info.get("shortName") or ticker,
        "sector": info.get("sector"),
        "industry": info.get("industry"),
        "currency": currency,
        "financial_currency": (info.get("financialCurrency") or currency).upper(),
        "price": _num(info.get("currentPrice") or info.get("regularMarketPrice")),
        "market_cap": _num(info.get("marketCap")),
        "shares": _num(info.get("sharesOutstanding")),
        "revenue": _num(info.get("totalRevenue")),
        "revenue_growth": _num(info.get("revenueGrowth")),
        "gross_margin": _num(info.get("grossMargins")),
        "operating_margin": _num(info.get("operatingMargins")),
        "profit_margin": _num(info.get("profitMargins")),
        "roe": _num(info.get("returnOnEquity")),
        "fcf": fcf,
        "ebitda": _num(info.get("ebitda")),
        "total_debt": _num(info.get("totalDebt")),
        "total_cash": _num(info.get("totalCash")),
        # Yahoo reports debt/equity in percent (28.5 means 0.285).
        "debt_to_equity": d2e / 100 if d2e is not None else None,
        "current_ratio": _num(info.get("currentRatio")),
        "book_value": _num(info.get("bookValue")),  # per share; negative means negative equity
        "beta": _num(info.get("beta")),
        "trailing_pe": _num(info.get("trailingPE")),
        "rd_expense": rd,
    }


# ─────────────────────────────────────────────
# Scores
# ─────────────────────────────────────────────

def _scale(x, lo, hi):
    """Map x linearly from [lo, hi] to [0, 1], clipped. lo may exceed hi (reversed)."""
    t = (x - lo) / (hi - lo)
    return min(1.0, max(0.0, t))


def _ratio(a, b):
    a, b = _num(a), _num(b)
    return a / b if a is not None and b not in (None, 0) else None


def _to_score(parts):
    return int(round(1 + 9 * sum(parts) / len(parts)))


def is_financial(f: dict) -> bool:
    return (f.get("sector") or "") in FINANCIAL_SECTORS


def financial_health_score(f: dict):
    """1-10, higher is healthier, with one line per input used. None if under 3 inputs.

    For banks and insurers only ROE, net margin and leverage count."""
    parts, why = [], []
    if is_financial(f):
        f = {k: v for k, v in f.items() if k not in ("ebitda", "current_ratio", "fcf")}
    ebitda, debt, cash = _num(f.get("ebitda")), _num(f.get("total_debt")), _num(f.get("total_cash"))
    if ebitda is not None and debt is not None:
        net_debt = debt - (cash or 0)
        if ebitda > 0:
            lev = net_debt / ebitda
            parts.append(_scale(lev, 4.0, 0.0))
            why.append(f"net debt / EBITDA {lev:.1f}x")
        else:
            parts.append(0.0 if net_debt > 0 else 0.5)
            why.append("negative EBITDA")
    cr = _num(f.get("current_ratio"))
    if cr is not None:
        parts.append(_scale(cr, 0.8, 2.0))
        why.append(f"current ratio {cr:.2f}")
    fcf_margin = _ratio(f.get("fcf"), f.get("revenue"))
    if fcf_margin is not None:
        parts.append(_scale(fcf_margin, 0.0, 0.25))
        why.append(f"FCF margin {fcf_margin:.0%}")
    roe = _num(f.get("roe"))
    if roe is not None:
        parts.append(_scale(roe, 0.0, 0.25))
        why.append(f"ROE {roe:.0%}")
    pm = _num(f.get("profit_margin"))
    if pm is not None:
        parts.append(_scale(pm, 0.0, 0.25))
        why.append(f"net margin {pm:.0%}")
    if len(parts) < (2 if is_financial(f) else 3):
        return None, []
    return _to_score(parts), why


def risk_score(f: dict):
    """1-10, higher is riskier, with one line per input used. None if under 2 inputs."""
    parts, why = [], []
    if is_financial(f):
        # Deposits make every bank look highly levered; use beta and earnings only.
        f = {k: v for k, v in f.items() if k not in ("fcf", "debt_to_equity", "ebitda", "book_value")}
    beta = _num(f.get("beta"))
    if beta is not None:
        parts.append(_scale(beta, 0.6, 2.0))
        why.append(f"beta {beta:.2f}")
    d2e, bv = _num(f.get("debt_to_equity")), _num(f.get("book_value"))
    if (d2e is not None and d2e < 0) or (d2e is None and bv is not None and bv < 0):
        parts.append(1.0)
        why.append("negative equity")
    elif d2e is not None:
        parts.append(_scale(d2e, 0.3, 2.5))
        why.append(f"debt / equity {d2e:.2f}")
    ebitda, debt = _num(f.get("ebitda")), _num(f.get("total_debt"))
    if ebitda and ebitda > 0 and debt is not None:
        lev = (debt - (_num(f.get("total_cash")) or 0)) / ebitda
        parts.append(_scale(lev, 0.0, 4.0))
        why.append(f"net debt / EBITDA {lev:.1f}x")
    pm = _num(f.get("profit_margin"))
    if pm is not None:
        parts.append(_scale(pm, 0.15, -0.05))
        why.append(f"net margin {pm:.0%}")
    fcf_margin = _ratio(f.get("fcf"), f.get("revenue"))
    if fcf_margin is not None:
        parts.append(_scale(fcf_margin, 0.15, -0.05))
        why.append(f"FCF margin {fcf_margin:.0%}")
    if len(parts) < 2:
        return None, []
    return _to_score(parts), why


# ─────────────────────────────────────────────
# DCF
# ─────────────────────────────────────────────

def dcf_inputs(f: dict) -> dict:
    """Base FCF (millions), WACC, near-term growth and terminal growth from fundamentals.

    Keys are missing when the data cannot support them (e.g. negative FCF)."""
    out = {}
    cur = f.get("financial_currency") or f.get("currency") or "USD"
    rf = RISK_FREE.get(cur, RISK_FREE["USD"])
    fcf = _num(f.get("fcf"))
    if is_financial(f):
        out["dcf_note"] = "A free-cash-flow DCF does not suit banks and insurers; treat this valuation as illustrative."
    elif fcf is not None and fcf > 0:
        out["fcf_base"] = fcf / 1e6
    elif fcf is not None:
        out["dcf_note"] = "Free cash flow was negative last fiscal year, so the DCF needs your own estimate of normal cash flow."

    beta = _num(f.get("beta"))
    beta = 1.0 if beta is None else min(2.0, max(0.5, beta))
    cost_equity = rf + beta * EQUITY_RISK_PREMIUM
    cost_debt = (rf + CREDIT_SPREAD) * (1 - TAX_RATE)
    e, d = _num(f.get("market_cap")), _num(f.get("total_debt")) or 0.0
    # Market cap is in the trading currency; the weights only need a ratio, so a
    # currency mismatch (ADRs) is ignored rather than converted.
    w_e = e / (e + d) if e else 1.0
    wacc = w_e * cost_equity + (1 - w_e) * cost_debt
    out["wacc"] = round(min(WACC_BOUNDS[1], max(WACC_BOUNDS[0], wacc)), 4)

    g_term = TERMINAL_GROWTH.get(cur, 0.025)
    out["growth_rate"] = round(min(g_term, out["wacc"] - 0.03), 4)
    rg = _num(f.get("revenue_growth"))
    if rg is not None:
        out["near_growth"] = round(min(NEAR_GROWTH_BOUNDS[1], max(NEAR_GROWTH_BOUNDS[0], rg)), 4)

    debt, cash = _num(f.get("total_debt")), _num(f.get("total_cash"))
    if (debt is not None or cash is not None) and not is_financial(f):
        out["net_debt_m"] = ((debt or 0) - (cash or 0)) / 1e6
    shares = _num(f.get("shares"))
    if shares and f.get("financial_currency", cur) == f.get("currency", cur):
        out["shares_m"] = shares / 1e6
    return out


def simulate_dcf(fcf, wacc, g, years=5, g1=None):
    """Two-stage DCF. Returns (enterprise value, present values of years 1..n).

    Growth starts at ``g1`` in year 1 and fades linearly to the terminal rate ``g``
    by the last year, after which cash flow grows at ``g`` forever. Without
    ``g1`` growth is ``g`` throughout. Units follow ``fcf`` (millions in the app)."""
    g1 = g if g1 is None else g1
    vals, pv, cf = [], 0.0, fcf
    for i in range(1, years + 1):
        gi = g1 + (g - g1) * (i - 1) / (years - 1) if years > 1 else g1
        cf = cf * (1 + gi)
        d = cf / ((1 + wacc) ** i)
        vals.append(d)
        pv += d
    tv = cf * (1 + g) / (wacc - g) if wacc > g else 0.0
    return pv + tv / ((1 + wacc) ** years), vals


def per_share_value(enterprise_value_m, net_debt_m, shares_m):
    """Equity value per share from an enterprise value, or None if inputs are missing."""
    if enterprise_value_m is None or not shares_m:
        return None
    return (enterprise_value_m - (net_debt_m or 0.0)) / shares_m


# ─────────────────────────────────────────────
# Prompt context and AI text clean-up
# ─────────────────────────────────────────────

def context_block(f: dict) -> str:
    """Reported fundamentals as prompt context (amounts in the reporting currency)."""
    if not f:
        return ""
    cur = f.get("financial_currency") or "USD"
    rows = [
        ("Revenue (latest)", f.get("revenue"), "money"), ("Revenue growth (yoy)", f.get("revenue_growth"), "pct"),
        ("Gross margin", f.get("gross_margin"), "pct"), ("Operating margin", f.get("operating_margin"), "pct"),
        ("Net margin", f.get("profit_margin"), "pct"), ("Return on equity", f.get("roe"), "pct"),
        ("Free cash flow (latest fiscal year)", f.get("fcf"), "money"), ("EBITDA", f.get("ebitda"), "money"),
        ("Total debt", f.get("total_debt"), "money"), ("Cash", f.get("total_cash"), "money"),
        ("Debt / equity", f.get("debt_to_equity"), "x"), ("Current ratio", f.get("current_ratio"), "x"),
        ("Beta", f.get("beta"), "x"), ("R&D expense", f.get("rd_expense"), "money"),
    ]
    rd_int = _ratio(f.get("rd_expense"), f.get("revenue"))
    if rd_int is not None:
        rows.append(("R&D / revenue", rd_int, "pct"))
    lines = [f"\nREPORTED FUNDAMENTALS ({cur}):"]
    for label, v, kind in rows:
        v = _num(v)
        if v is None:
            continue
        if kind == "pct":
            lines.append(f"  {label}: {v:.1%}")
        elif kind == "money":
            lines.append(f"  {label}: {cur} {v / 1e9:,.2f}B")
        else:
            lines.append(f"  {label}: {v:.2f}")
    return "\n".join(lines) + "\n" if len(lines) > 1 else ""


_RATING = r"(?:strong\s+)?(?:buy|sell|hold|outperform|underperform|overweight|underweight|accumulate|reduce|neutral)"
_LEAD_RATING = re.compile(rf"^\s*(?:rating\s*:\s*)?{_RATING}\b\s*(?:rating)?\s*[—–\-:,.;|]*\s*", re.I)
_TARGET = re.compile(
    r"(price[\s-]+target|target[\s-]+price|\bPT\b|fair[\s-]+value\s+(?:of|at)|\d+\s*%\s*(?:upside|downside)"
    r"|(?:upside|downside)\s+(?:of|to)\b|\btarget\s+of\b|\b(?:strong\s+)?(?:buy|sell)\b)", re.I)
NO_RATING_FALLBACK = "No rating is given: weigh the bull and bear cases below against the backtested forecast."


def neutral_take(text: str) -> str:
    """Remove buy/sell/hold ratings and price targets from an AI verdict."""
    text = (text or "").strip()
    text = _LEAD_RATING.sub("", text, count=1).strip()
    sentences = re.split(r"(?<=[.!?])\s+", text)
    kept = []
    for s in sentences:
        m = _TARGET.search(s)
        if not m:
            kept.append(s)
            continue
        # Keep the part before the rating or target if it is a useful clause.
        head = s[:m.start()].rstrip(" ,;:—–-(")
        head = re.sub(r"\b(?:with|and|for|implying|reflecting|on|a|an|the)$", "", head, flags=re.I).rstrip(" ,;:—–-")
        if len(head.split()) >= 6:
            kept.append(head + ".")
    out = " ".join(kept).strip()
    if len(out) < 25:
        return NO_RATING_FALLBACK
    return out[0].upper() + out[1:]


def apply_to_brief(brief: dict, f: dict) -> dict:
    """Overwrite the measurable parts of an AI brief with values from fundamentals.

    Scores the data supports replace the AI's guesses, DCF inputs come from
    reported cash flow, and the verdict loses any rating or price target."""
    out = dict(brief)
    out["analyst_verdict"] = neutral_take(out.get("analyst_verdict", ""))
    if not f:
        return out
    scores = dict(out.get("competitive_scores") or {})
    basis = dict(out.get("score_basis") or {})
    fh, fh_why = financial_health_score(f)
    if fh is not None:
        scores["financial_health"], basis["financial_health"] = fh, fh_why
    rk, rk_why = risk_score(f)
    if rk is not None:
        scores["risk_profile"], basis["risk_profile"] = rk, rk_why
    out["competitive_scores"], out["score_basis"] = scores, basis

    d = dcf_inputs(f)
    for key in ("fcf_base", "wacc", "growth_rate", "near_growth", "net_debt_m", "shares_m", "dcf_note"):
        if key in d:
            out[key] = d[key]
    return out
