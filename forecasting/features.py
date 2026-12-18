"""Causal feature engineering.

Every feature on row ``t`` is computed only from prices up to and including day
``t``. ``tests/test_forecasting.py`` checks this by perturbing future prices and
asserting that past features do not change.

Return/momentum features are scaled by current volatility so the model sees
comparable inputs across calm and turbulent eras.
"""

from typing import Dict, Optional

import numpy as np
import pandas as pd

EWMA_LAMBDA = 0.94
TRADING_DAYS = 252


def ewma_vol(log_returns: pd.Series, lam: float = EWMA_LAMBDA, min_periods: int = 20) -> pd.Series:
    """RiskMetrics-style EWMA daily volatility (causal)."""
    var = (log_returns ** 2).ewm(alpha=1 - lam, adjust=False, min_periods=min_periods).mean()
    return np.sqrt(var)


def _rsi(prices: pd.Series, n: int = 14) -> pd.Series:
    d = prices.diff()
    up = d.clip(lower=0).ewm(alpha=1 / n, adjust=False, min_periods=n).mean()
    dn = (-d.clip(upper=0)).ewm(alpha=1 / n, adjust=False, min_periods=n).mean()
    rs = up / dn.replace(0, np.nan)
    return 100 - 100 / (1 + rs)


def build_features(
    target: pd.Series,
    drivers: Optional[pd.DataFrame] = None,
    driver_kinds: Optional[Dict[str, str]] = None,
    ratio_peer: str = "",
) -> pd.DataFrame:
    """Return a feature frame indexed like ``target``.

    Column ``vol`` (EWMA daily volatility) is included; the engine uses it to
    standardise targets and to scale prediction intervals. Rows lacking the core
    own-price features are NaN in those columns; driver columns may be NaN where
    driver history is shorter (the gradient-boosting model handles NaN natively).
    """
    p = target.astype("float64")
    lp = np.log(p)
    r = lp.diff()
    vol = ewma_vol(r)
    f = pd.DataFrame(index=p.index)
    f["vol"] = vol
    safe_vol = vol.replace(0, np.nan)

    # Short-term return lags, scaled by volatility
    f["r0"] = r / safe_vol
    f["r1"] = r.shift(1) / safe_vol
    f["r2"] = r.shift(2) / safe_vol
    f["r3_5"] = (lp.shift(2) - lp.shift(5)) / (safe_vol * np.sqrt(3))

    # Momentum at several look-backs
    for k in (5, 20, 60, 120, 250):
        f[f"mom{k}"] = (lp - lp.shift(k)) / (safe_vol * np.sqrt(k))

    # Volatility regime
    vol20 = r.rolling(20).std()
    vol250 = r.rolling(TRADING_DAYS).std()
    f["vol_ann"] = vol * np.sqrt(TRADING_DAYS)
    f["vol_ratio"] = vol20 / vol250

    # Trend / mean-reversion
    f["dist_ma50"] = (lp - np.log(p.rolling(50).mean())) / safe_vol
    f["dist_ma200"] = (lp - np.log(p.rolling(200).mean())) / safe_vol
    f["rsi14"] = _rsi(p)
    f["drawdown"] = lp - np.log(p.rolling(TRADING_DAYS).max())
    f["range_pos"] = (p - p.rolling(TRADING_DAYS).min()) / (
        p.rolling(TRADING_DAYS).max() - p.rolling(TRADING_DAYS).min()
    )

    # Calendar (month-of-year seasonality is documented for gold)
    f["month"] = p.index.month

    # Drivers
    if drivers is not None and not drivers.empty:
        kinds = driver_kinds or {}
        for col in drivers.columns:
            s = drivers[col].astype("float64")
            if kinds.get(col) == "yield":
                f[f"{col}_lvl"] = s
                f[f"{col}_chg5"] = s - s.shift(5)
                f[f"{col}_chg20"] = s - s.shift(20)
            else:
                ls = np.log(s.where(s > 0))
                f[f"{col}_chg5"] = ls - ls.shift(5)
                f[f"{col}_chg20"] = ls - ls.shift(20)
                if kinds.get(col) == "vol":
                    f[f"{col}_lvl"] = ls
        if ratio_peer and ratio_peer in drivers.columns:
            peer = drivers[ratio_peer].where(drivers[ratio_peer] > 0)
            lr = lp - np.log(peer)
            f["ratio_z"] = (lr - lr.rolling(TRADING_DAYS).mean()) / lr.rolling(TRADING_DAYS).std()
            f["ratio_chg20"] = lr - lr.shift(20)

    return f.replace([np.inf, -np.inf], np.nan)


CORE_COLUMNS = ("vol", "r0", "mom60", "dist_ma200")


def forward_log_return(target: pd.Series, horizon: int) -> pd.Series:
    """y_t = log(P_{t+h} / P_t). NaN for the last ``horizon`` rows."""
    lp = np.log(target.astype("float64"))
    return lp.shift(-horizon) - lp
