"""Market cap, P/E, EV/EBITDA and beta without Yahoo's crumb-protected APIs.

Yahoo's quote and quoteSummary endpoints need a cookie + crumb, and the crumb
endpoint answers HTTP 429 when a shared cloud IP (Streamlit Community Cloud)
has made too many requests. Then the dashboard showed N/A for every company.

The two endpoints used here need no crumb:

* ``ws/fundamentals-timeseries``: reported shares, debt, cash, trailing net
  income and quarterly EBITDA, from which market cap, P/E and EV/EBITDA follow.
* ``v8/finance/chart``: five years of monthly closes for the stock and its
  benchmark index, from which beta follows (the same 5y monthly method Yahoo uses).

Everything except ``fetch_metrics`` is pure and unit-tested.
"""

from __future__ import annotations

import logging
import math
import time
import urllib.parse

log = logging.getLogger(__name__)

TIMESERIES_URL = ("https://query2.finance.yahoo.com/ws/fundamentals-timeseries/v1/finance/"
                  "timeseries/{t}?type={types}&period1={p1}&period2={p2}")
CHART_URL = "https://query2.finance.yahoo.com/v8/finance/chart/{t}?interval=1mo&range=5y"
TYPES = (
    "quarterlyOrdinarySharesNumber", "annualOrdinarySharesNumber",
    "quarterlyTotalDebt", "annualTotalDebt",
    "quarterlyCashCashEquivalentsAndShortTermInvestments",
    "annualCashCashEquivalentsAndShortTermInvestments",
    "quarterlyCashAndCashEquivalents",
    "trailingNetIncome",
    "quarterlyNormalizedEBITDA", "quarterlyEBITDA", "trailingEBITDA",
)
MIN_BETA_MONTHS = 24


def benchmark_for(ticker: str) -> str:
    """Index that beta is measured against."""
    t = ticker.upper()
    if t.endswith(".NS") or t.endswith(".BO"):
        return "^NSEI"
    return "^GSPC"


def parse_timeseries(data: dict) -> dict:
    """{type: [(asOfDate, value, currency), ...] oldest first} from a timeseries reply."""
    out = {}
    for res in (data or {}).get("timeseries", {}).get("result", []) or []:
        types = (res.get("meta") or {}).get("type") or []
        if not types:
            continue
        typ = types[0]
        rows = []
        for v in res.get(typ) or []:
            if not v:
                continue
            raw = (v.get("reportedValue") or {}).get("raw")
            if isinstance(raw, (int, float)) and math.isfinite(raw):
                rows.append((v.get("asOfDate") or "", float(raw), v.get("currencyCode")))
        rows.sort(key=lambda r: r[0])
        if rows:
            out[typ] = rows
    return out


def _latest(ts: dict, *names):
    """(value, currency) of the newest point among the first type that has data."""
    for name in names:
        rows = ts.get(name)
        if rows:
            return rows[-1][1], rows[-1][2]
    return None, None


def _ttm_ebitda(ts: dict):
    for name in ("quarterlyNormalizedEBITDA", "quarterlyEBITDA"):
        rows = ts.get(name) or []
        if len(rows) >= 4:
            return sum(r[1] for r in rows[-4:]), rows[-1][2]
    return _latest(ts, "trailingEBITDA")


def compute_metrics(price, currency: str, ts: dict) -> dict:
    """Market cap, P/E and EV/EBITDA from a price and parsed timeseries.

    Nothing is computed when the statements are in a different currency from the
    price (ADRs, some foreign listings). A value is left out when its inputs are
    missing or when it would be meaningless (P/E with a loss, EV/EBITDA with negative EBITDA).
    """
    out = {}
    if not price or price <= 0:
        return out
    cur = (currency or "").upper()

    # ADRs and some foreign listings report in another currency, and their share
    # count is of ordinary shares, not of the traded receipts: price x shares
    # would be wrong, so compute nothing.
    stmt_cur = {r[-1][2].upper() for r in ts.values() if r and r[-1][2]}
    if cur and stmt_cur and stmt_cur != {cur}:
        return out

    shares, _ = _latest(ts, "quarterlyOrdinarySharesNumber", "annualOrdinarySharesNumber")
    if not shares or shares <= 0:
        return out
    mcap = price * shares
    out["market_cap"] = mcap

    ni, _ = _latest(ts, "trailingNetIncome")
    if ni and ni > 0:
        out["pe_ratio"] = round(mcap / ni, 2)

    debt, _ = _latest(ts, "quarterlyTotalDebt", "annualTotalDebt")
    cash, _ = _latest(ts, "quarterlyCashCashEquivalentsAndShortTermInvestments",
                    "annualCashCashEquivalentsAndShortTermInvestments",
                    "quarterlyCashAndCashEquivalents")
    ebitda, _ = _ttm_ebitda(ts)
    if ebitda and ebitda > 0:
        ev = mcap + (debt or 0.0) - (cash or 0.0)
        if ev > 0:
            out["ev_ebitda"] = round(ev / ebitda, 2)
    return out


def _monthly_closes(chart: dict) -> dict:
    """{(year, month): close} from a v8 chart reply."""
    try:
        res = chart["chart"]["result"][0]
        ts = res["timestamp"]
        closes = (res.get("indicators", {}).get("adjclose") or [{}])[0].get("adjclose") \
            or res["indicators"]["quote"][0]["close"]
    except (KeyError, IndexError, TypeError):
        return {}
    out = {}
    for t, c in zip(ts, closes):
        if c is not None and c > 0:
            g = time.gmtime(t)
            out[(g.tm_year, g.tm_mon)] = float(c)
    return out


def compute_beta(stock_chart: dict, bench_chart: dict):
    """Beta of monthly returns against the benchmark, or None with too little history."""
    s, b = _monthly_closes(stock_chart), _monthly_closes(bench_chart)
    months = sorted(set(s) & set(b))
    rs, rb = [], []
    for prev, cur in zip(months, months[1:]):
        # Only consecutive calendar months, so a gap never becomes one big return.
        if (cur[0] * 12 + cur[1]) - (prev[0] * 12 + prev[1]) != 1:
            continue
        rs.append(s[cur] / s[prev] - 1)
        rb.append(b[cur] / b[prev] - 1)
    if len(rs) < MIN_BETA_MONTHS:
        return None
    n = len(rs)
    ms, mb = sum(rs) / n, sum(rb) / n
    var_b = sum((x - mb) ** 2 for x in rb) / (n - 1)
    if var_b <= 0:
        return None
    cov = sum((x - ms) * (y - mb) for x, y in zip(rs, rb)) / (n - 1)
    return round(cov / var_b, 2)


def fetch_metrics(ticker: str, price, currency: str, get_json, want=("market_cap", "pe_ratio", "ev_ebitda", "beta")) -> dict:
    """Crumb-free market cap / P/E / EV/EBITDA / beta. ``get_json(url) -> dict``.

    Returns only the values it could compute; never raises.
    """
    out = {}
    t = urllib.parse.quote(ticker)
    if {"market_cap", "pe_ratio", "ev_ebitda"} & set(want):
        try:
            now = int(time.time())
            url = TIMESERIES_URL.format(t=t, types=",".join(TYPES), p1=now - 86400 * 800, p2=now + 86400)
            out.update(compute_metrics(price, currency, parse_timeseries(get_json(url))))
        except Exception as e:
            log.warning("timeseries metrics failed for %s: %s", ticker, e)
    if "beta" in want:
        try:
            bench = benchmark_for(ticker)
            beta = compute_beta(get_json(CHART_URL.format(t=t)),
                                get_json(CHART_URL.format(t=urllib.parse.quote(bench))))
            if beta is not None:
                out["beta"] = beta
        except Exception as e:
            log.warning("beta computation failed for %s: %s", ticker, e)
    return out
