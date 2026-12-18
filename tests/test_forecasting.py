"""Offline tests for the forecasting engine (synthetic data, no network)."""

import os
import sys

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from forecasting import AssetSpec, run_forecast  # noqa: E402
from forecasting.data import clean_series  # noqa: E402
from forecasting.engine import diebold_mariano  # noqa: E402
from forecasting.features import build_features  # noqa: E402

N_DAYS = 3200
SPEC = AssetSpec(key="synth", symbol="SYN", name="Synthetic", unit="USD")


def _series(returns, start=100.0):
    idx = pd.bdate_range("2010-01-01", periods=len(returns))
    return pd.Series(start * np.exp(np.cumsum(returns)), index=idx)


def _panel(prices, drivers=None):
    return {"target": prices, "drivers": drivers if drivers is not None else pd.DataFrame(index=prices.index),
            "missing": []}


def _random_walk(seed=0, n=N_DAYS):
    rng = np.random.default_rng(seed)
    # GARCH-ish volatility clustering so conformal scaling is exercised.
    vol = np.empty(n)
    vol[0] = 0.01
    eps = rng.standard_normal(n)
    r = np.empty(n)
    for t in range(n):
        if t:
            vol[t] = np.sqrt(1e-6 + 0.08 * r[t - 1] ** 2 + 0.9 * vol[t - 1] ** 2)
        r[t] = vol[t] * eps[t]
    return _series(r)


def test_features_are_causal():
    prices = _random_walk(1)
    drivers = pd.DataFrame({"dxy": _random_walk(2).values, "us10y": 3 + np.cumsum(
        np.random.default_rng(3).normal(0, 0.03, N_DAYS))}, index=prices.index)
    kinds = {"us10y": "yield"}
    base = build_features(prices, drivers, kinds, ratio_peer="dxy")
    cut = 2000
    p2, d2 = prices.copy(), drivers.copy()
    p2.iloc[cut + 1:] *= 3.0                      # rewrite the future
    d2.iloc[cut + 1:] *= 0.5
    pert = build_features(p2, d2, kinds, ratio_peer="dxy")
    pd.testing.assert_frame_equal(base.iloc[: cut + 1], pert.iloc[: cut + 1])


def test_no_edge_on_random_walk_and_intervals_calibrated():
    res = run_forecast(SPEC, horizon=1, panel=_panel(_random_walk(7)))
    m = res.metrics
    assert not res.has_edge, res.verdict
    assert res.source in ("zero", "drift")
    # 80% interval should cover ~80% (sampling error over 756 days ~ +/-1.5%).
    assert 0.74 <= m[f"cov80_{res.source}"] <= 0.86
    assert 0.85 <= m[f"cov90_{res.source}"] <= 0.95
    q = [res.price_quantiles[k] for k in sorted(res.price_quantiles)]
    assert q == sorted(q)


def test_detects_genuine_signal():
    # Tomorrow's return is partly predictable from today's: AR(1) with phi = 0.35.
    rng = np.random.default_rng(11)
    r = np.zeros(N_DAYS)
    for t in range(1, N_DAYS):
        r[t] = 0.35 * r[t - 1] + 0.01 * rng.standard_normal()
    res = run_forecast(SPEC, horizon=1, panel=_panel(_series(r)))
    assert res.has_edge, res.verdict
    assert res.source == "model"
    assert res.metrics["mae_skill"] > 0.03
    assert res.metrics["hit_model"] > 0.55


def test_no_lookahead_in_walk_forward():
    # If the engine ever trained on targets not yet observed, a series whose future is
    # encoded only in *future* prices would look predictable. With purging it must not.
    rng = np.random.default_rng(5)
    r = 0.01 * rng.standard_normal(N_DAYS)
    res = run_forecast(SPEC, horizon=5, panel=_panel(_series(r)))
    assert not res.has_edge
    assert res.metrics["mae_skill"] < 0.02


def test_diebold_mariano():
    rng = np.random.default_rng(0)
    # Two equally good forecasts: the test should not reject (allowing for chance).
    pvals = [diebold_mariano(rng.random(500), rng.random(500), 1)["p_value"] for _ in range(200)]
    assert 0.02 <= np.mean(np.array(pvals) < 0.05) <= 0.10
    better = rng.random(500)
    assert diebold_mariano(better * 0.5, better, 1)["p_value"] < 0.01
    assert diebold_mariano(better, better * 0.5, 5)["p_value"] > 0.99


def test_clean_series_removes_bad_ticks():
    s = pd.Series([100, 101, 0, 102, 103, 500, 104, np.nan, 105.0],
                  index=pd.bdate_range("2020-01-01", periods=9))
    out = clean_series(s)
    assert (out > 0).all() and out.notna().all()
    assert 500 not in out.values


def test_short_history_raises():
    with pytest.raises(ValueError):
        run_forecast(SPEC, horizon=1, panel=_panel(_random_walk(3, n=900)))


# ── India support ────────────────────────────────────────────────────────────
def test_lagged_driver_uses_only_prior_days():
    from forecasting.data import _align

    idx = pd.bdate_range("2024-01-01", periods=6)
    us = pd.Series([10.0, 11, 12, 13, 14, 15], index=idx)
    same = _align(us, idx)
    lagged = _align(us, idx, lag=True)
    assert same.iloc[3] == 13
    assert lagged.iloc[3] == 12          # value from the previous day only
    assert np.isnan(lagged.iloc[0])


def test_inr_conversion_and_india_lag():
    from forecasting.assets import INDIA_ASSETS
    from forecasting.data import load_asset

    idx = pd.bdate_range("2024-01-01", periods=40)
    fake = {
        "GC=F": pd.Series(2000.0, index=idx), "INR=X": pd.Series(80.0, index=idx),
        "SI=F": pd.Series(25.0, index=idx), "DX-Y.NYB": pd.Series(100.0, index=idx),
        "^TNX": pd.Series(4.0, index=idx), "^VIX": pd.Series(15.0, index=idx),
        "^GSPC": pd.Series(np.arange(40.0) + 4000, index=idx), "^NSEI": pd.Series(np.arange(40.0) + 20000, index=idx),
        "^INDIAVIX": pd.Series(14.0, index=idx),
    }
    panel = load_asset(INDIA_ASSETS["gold_inr"], fetch=lambda sym: fake[sym])
    assert panel["target"].iloc[-1] == pytest.approx(2000 * 80 * 10 / 31.1034768)
    nifty = load_asset(INDIA_ASSETS["nifty"], fetch=lambda sym: fake[sym])
    # S&P 500 closes after NSE: day t must see the previous US close.
    assert nifty["drivers"]["spx"].iloc[5] == fake["^GSPC"].iloc[4]
    assert nifty["drivers"]["indiavix"].iloc[5] == 14.0


def test_equity_spec_detects_indian_listings():
    from forecasting import equity_spec

    assert equity_spec("RELIANCE.NS").currency == "INR"
    assert equity_spec("RELIANCE.NS").session == "india"
    assert "nifty" in equity_spec("TCS.BO").drivers
    assert equity_spec("AAPL").currency == "USD"


def test_currency_formatting():
    from formatting import fmt_money_m, fmt_price

    assert fmt_price(110160.52, "INR") == "₹1,10,161"
    assert fmt_price(92.28, "INR") == "₹92.28"
    assert fmt_price(3714.2, "USD") == "$3,714"
    assert fmt_money_m(123456, "INR") == "₹12,346 Cr"
    assert fmt_money_m(123456, "INR", plain=True) == "INR 12,346 Cr"
    assert fmt_money_m(5000, "USD") == "$5,000M"
