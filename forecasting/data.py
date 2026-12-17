"""Market data download and cleaning.

Uses Yahoo Finance's public v8 chart endpoint (no cookie/crumb needed) and
falls back to the ``yfinance`` library. TLS certificates are verified.
"""

import time
from typing import Dict, Iterable, Optional

import numpy as np
import pandas as pd
import requests

from .assets import DRIVERS

_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
)
_CHART_URL = "https://query2.finance.yahoo.com/v8/finance/chart/{symbol}"


class DataUnavailable(RuntimeError):
    """Raised when no usable price history can be obtained."""


def _from_chart_api(symbol: str, timeout: float = 15.0) -> pd.Series:
    params = {"period1": 0, "period2": int(time.time()), "interval": "1d", "events": "div,split"}
    last_exc: Optional[Exception] = None
    for attempt in range(3):
        try:
            r = requests.get(_CHART_URL.format(symbol=symbol), params=params,
                             headers={"User-Agent": _UA}, timeout=timeout)
            if r.status_code == 429:
                raise DataUnavailable("Yahoo Finance rate limit (HTTP 429)")
            r.raise_for_status()
            result = (r.json().get("chart") or {}).get("result") or []
            if not result:
                raise DataUnavailable(f"No chart data returned for {symbol}")
            res = result[0]
            ts = res.get("timestamp") or []
            ind = res.get("indicators") or {}
            closes = None
            adj = ind.get("adjclose") or []
            if adj and adj[0].get("adjclose"):
                closes = adj[0]["adjclose"]
            if closes is None:
                closes = (ind.get("quote") or [{}])[0].get("close") or []
            if not ts or not closes:
                raise DataUnavailable(f"Empty price series for {symbol}")
            tz = (res.get("meta") or {}).get("exchangeTimezoneName") or "UTC"
            idx = pd.to_datetime(ts, unit="s", utc=True).tz_convert(tz).tz_localize(None).normalize()
            return pd.Series(closes, index=idx, dtype="float64", name=symbol)
        except Exception as exc:  # network errors, JSON errors, 5xx
            last_exc = exc
            time.sleep(1.5 * (attempt + 1))
    raise DataUnavailable(f"Chart API failed for {symbol}: {last_exc}")


def _from_yfinance(symbol: str) -> pd.Series:
    import yfinance as yf

    hist = yf.Ticker(symbol).history(period="max", interval="1d", auto_adjust=True)
    if hist is None or hist.empty:
        raise DataUnavailable(f"yfinance returned no data for {symbol}")
    idx = hist.index
    if getattr(idx, "tz", None) is not None:
        idx = idx.tz_localize(None)
    return pd.Series(hist["Close"].values, index=idx.normalize(), dtype="float64", name=symbol)


def clean_series(s: pd.Series) -> pd.Series:
    """Drop missing / non-positive prints, duplicate days and obvious bad ticks."""
    s = s.astype("float64")
    s = s[np.isfinite(s) & (s > 0)]
    s = s[~s.index.duplicated(keep="last")].sort_index()
    if len(s) < 3:
        return s
    # Remove single-day spikes that fully reverse (bad ticks): |r_t| and |r_t+1| both
    # > 25% with opposite signs.
    lr = np.log(s).diff()
    nxt = lr.shift(-1)
    bad = (lr.abs() > 0.25) & (nxt.abs() > 0.25) & (np.sign(lr) != np.sign(nxt))
    return s[~bad]


def fetch_history(symbol: str) -> pd.Series:
    """Full daily close history for ``symbol`` (adjusted where available)."""
    errors = []
    for fn in (_from_chart_api, _from_yfinance):
        try:
            s = clean_series(fn(symbol))
            if len(s) >= 30:
                return s
            errors.append(f"{fn.__name__}: only {len(s)} rows")
        except Exception as exc:
            errors.append(f"{fn.__name__}: {exc}")
    raise DataUnavailable(f"Could not load history for {symbol} ({'; '.join(errors)})")


def _align(s: pd.Series, index: pd.DatetimeIndex, lag: bool = False) -> pd.Series:
    """Align ``s`` to ``index`` using only values dated on or before each day.

    With ``lag=True`` only values dated strictly *before* each day are used, for
    drivers whose market closes after the target's (e.g. US data for an Indian
    target: the S&P 500 close of day t is not known when NSE closes on day t).
    Gaps are forward-filled at most 5 rows (holiday mismatches).
    """
    if lag:
        s = s.copy()
        s.index = s.index + pd.Timedelta(days=1)
    union = index.union(s.index)
    return s.reindex(union).sort_index().ffill(limit=5).reindex(index)


def load_panel(
    symbol: str,
    driver_keys: Iterable[str] = (),
    fetch=fetch_history,
    fx_symbol: str = "",
    unit_factor: float = 1.0,
    session: str = "us",
) -> Dict[str, object]:
    """Load the target series plus driver series aligned to the target's trading days.

    Returns ``{"target": Series, "drivers": DataFrame, "missing": [driver keys]}``.
    If ``fx_symbol`` is given the target is converted: price * fx * unit_factor
    (e.g. COMEX gold in USD/oz to INR per 10 g). Drivers that fail to download
    are skipped rather than failing the forecast.
    """
    target = fetch(symbol)
    if fx_symbol:
        fx = _align(fetch(fx_symbol), target.index)
        target = (target * fx * unit_factor).dropna()
        target.name = f"{symbol}*{fx_symbol}"
    elif unit_factor != 1.0:
        target = target * unit_factor
    cols, missing = {}, []
    for key in driver_keys:
        drv = DRIVERS[key]
        if drv.symbol == symbol and not fx_symbol:
            continue
        try:
            lag = session == "india" and drv.session != "india"
            cols[key] = _align(fetch(drv.symbol), target.index, lag=lag)
        except DataUnavailable:
            missing.append(key)
    drivers = pd.DataFrame(cols, index=target.index)
    return {"target": target, "drivers": drivers, "missing": missing}


def load_asset(spec, fetch=fetch_history) -> Dict[str, object]:
    """``load_panel`` for an :class:`~forecasting.assets.AssetSpec`."""
    return load_panel(spec.symbol, spec.drivers, fetch=fetch, fx_symbol=spec.fx_symbol,
                      unit_factor=spec.unit_factor, session=spec.session)
