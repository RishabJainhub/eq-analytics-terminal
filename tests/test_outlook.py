"""Offline tests for the week-ahead outlook (synthetic data, no network)."""

import os
import sys

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from forecasting import AssetSpec, run_forecast  # noqa: E402
from forecasting.outlook import build_outlook, key_levels, signal_frame  # noqa: E402

SPEC = AssetSpec(key="gold", symbol="SYN", name="Synthetic", unit="USD")


def _prices(n=2600, seed=1):
    rng = np.random.default_rng(seed)
    idx = pd.bdate_range("2014-01-01", periods=n)
    return pd.Series(1500 * np.exp(np.cumsum(rng.normal(0.0002, 0.01, n))), index=idx)


def _drivers(idx, seed=2):
    rng = np.random.default_rng(seed)
    return pd.DataFrame({
        "dxy": 100 * np.exp(np.cumsum(rng.normal(0, 0.004, len(idx)))),
        "us10y": 3 + np.cumsum(rng.normal(0, 0.03, len(idx))),
        "vix": 18 * np.exp(np.cumsum(rng.normal(0, 0.05, len(idx)))).clip(0.5, 5),
    }, index=idx)


def test_signals_are_causal():
    p = _prices()
    d = _drivers(p.index)
    base = signal_frame(p, d, "gold")
    p2 = p.copy()
    p2.iloc[-50:] *= 1.3
    d2 = d.copy()
    d2.iloc[-50:] *= 0.7
    moved = signal_frame(p2, d2, "gold")
    cols = [c for c in base.columns if c.startswith("L_")] + ["score"]
    pd.testing.assert_frame_equal(base[cols].iloc[:-50], moved[cols].iloc[:-50])


def test_driver_leans_point_the_right_way():
    idx = pd.bdate_range("2020-01-01", periods=400)
    p = pd.Series(np.linspace(1500, 1600, 400), index=idx)
    d = pd.DataFrame({"dxy": np.r_[np.full(390, 100.0), np.linspace(100, 104, 10)],
                      "us10y": np.r_[np.full(390, 4.0), np.linspace(4.0, 3.5, 10)],
                      "vix": np.r_[np.full(390, 15.0), np.linspace(15, 25, 10)]}, index=idx)
    # Add tiny noise so the dead-band has a typical move to compare against.
    d = d + np.random.default_rng(0).normal(0, 1e-3, d.shape)
    last = signal_frame(p, d, "gold").iloc[-1]
    assert last["L_dxy"] == -1      # stronger dollar weighs on gold
    assert last["L_us10y"] == 1     # falling yields support gold
    assert last["L_vix"] == 1       # rising stress supports gold
    assert last["L_trend200"] == 1 and last["L_mom20"] == 1


def test_levels_and_outlook():
    p = _prices()
    d = _drivers(p.index)
    res = run_forecast(SPEC, 5, panel={"target": p, "drivers": d, "missing": []})
    ol = build_outlook(p, d, "gold", res)
    assert all(v < ol.last_price for _, v in ol.supports)
    assert all(v > ol.last_price for _, v in ol.resistances)
    assert len(ol.daily) == 5
    # Day 5 of the path is the 5-day forecast itself.
    assert ol.daily["Low (80%)"].iloc[-1] == pytest.approx(ol.week_lo80)
    assert ol.daily["High (80%)"].iloc[-1] == pytest.approx(ol.week_hi80)
    assert (ol.daily["High (80%)"].diff().dropna() > 0).all()
    assert -ol.max_score <= ol.score <= ol.max_score
    # On a random walk the bias score should not look like a reliable predictor.
    assert ol.score_hit_rate < 0.6
    assert "context, not a prediction" in ol.summary


def test_key_levels_pivots():
    idx = pd.bdate_range("2024-01-01", periods=260)
    p = pd.Series(np.r_[np.full(255, 100.0), [98.0, 102.0, 99.0, 101.0, 100.0]], index=idx)
    lv = key_levels(p)
    assert lv["Weekly pivot"] == pytest.approx((102 + 98 + 100) / 3)
    assert lv["R1 (pivot)"] > lv["Weekly pivot"] > lv["S1 (pivot)"]
