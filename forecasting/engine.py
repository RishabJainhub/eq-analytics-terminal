"""Walk-forward backtest + live forecast.

Design choices that make the output trustworthy
------------------------------------------------
* **No look-ahead.** Features are causal; a training row ``i`` is used for a
  block starting at ``s`` only if its target is fully observed by then
  (``i + h <= s``), i.e. overlapping targets are purged.
* **Honest baselines.** The model is compared out-of-sample with a no-change
  random walk and a random walk with historical drift. For price forecasting
  these are hard to beat; most models that look good in-sample do not.
* **Significance gate.** The model is only credited with an edge if it lowers
  out-of-sample absolute error versus the best baseline *and* a Diebold-Mariano
  test (HAC variance for overlapping horizons, Harvey-Leybourne-Newbold
  correction) rejects equal accuracy at the 5% level. Otherwise the live
  forecast falls back to the best baseline and says so.
* **Calibrated ranges.** Prediction intervals are split-conformal, built from
  the model's own past out-of-sample errors scaled by a horizon-specific
  volatility forecast (a HAR-style regression of realised h-day variance on
  short-, medium- and long-run variance, refit causally). Plain EWMA vol x
  sqrt(h) overreacts to recent moves: it left ranges too narrow in calm spells
  (~73% coverage for a nominal 80%) and too wide after shocks (~86%). The HAR
  scale lets volatility mean-revert, so coverage holds across regimes. Realised
  coverage over the backtest is reported.
"""

import math
from dataclasses import dataclass, field
from typing import Dict, List, Optional

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor

from .assets import DRIVERS, AssetSpec
from .data import load_asset
from .features import CORE_COLUMNS, build_features, forward_log_return

QUANTILES = (0.05, 0.10, 0.25, 0.50, 0.75, 0.90, 0.95)
SIGNIFICANCE = 0.05
DRIFT_WINDOW = 10 * 252   # drift baseline = mean h-day return over the last ~10 years
CALIB_WINDOW = 1500        # past out-of-sample residuals used for conformal intervals (~6 years)


@dataclass
class ForecastResult:
    asset: AssetSpec
    horizon: int
    as_of: pd.Timestamp
    last_price: float
    history: pd.Series
    source: str                       # "model", "drift" or "no-change"
    has_edge: bool
    verdict: str
    expected_return: float            # median log-return over the horizon
    p_up: float                       # probability price is higher after `horizon` days
    price_quantiles: Dict[float, float]
    daily_vol: float
    metrics: Dict[str, float]
    backtest: pd.DataFrame            # out-of-sample rows used for evaluation
    notes: List[str] = field(default_factory=list)


# ─────────────────────────────────────────────────────────────────────────────
# Statistics helpers
# ─────────────────────────────────────────────────────────────────────────────
def _norm_cdf(x: float) -> float:
    return 0.5 * (1.0 + math.erf(x / math.sqrt(2.0)))


def diebold_mariano(loss_a: np.ndarray, loss_b: np.ndarray, horizon: int) -> Dict[str, float]:
    """One-sided DM test that model A has lower expected loss than model B.

    Uses a Newey-West (Bartlett) long-run variance with ``horizon - 1`` lags
    (forecast errors of overlapping h-step targets are MA(h-1)) and the
    Harvey-Leybourne-Newbold small-sample correction. Returns the statistic and
    the one-sided p-value (small = A significantly better).
    """
    d = np.asarray(loss_a, float) - np.asarray(loss_b, float)
    d = d[np.isfinite(d)]
    n = len(d)
    if n < 30:
        return {"dm_stat": float("nan"), "p_value": float("nan")}
    dbar = d.mean()
    dc = d - dbar
    lags = max(horizon - 1, 0)
    lrv = dc @ dc / n
    for k in range(1, lags + 1):
        w = 1.0 - k / (lags + 1)
        lrv += 2 * w * (dc[k:] @ dc[:-k]) / n
    if lrv <= 0:
        return {"dm_stat": float("nan"), "p_value": float("nan")}
    stat = dbar / math.sqrt(lrv / n)
    hln = math.sqrt((n + 1 - 2 * horizon + horizon * (horizon - 1) / n) / n)
    stat *= hln
    # Negative stat => A has lower loss. One-sided p-value for H1: E[d] < 0.
    return {"dm_stat": float(stat), "p_value": float(_norm_cdf(stat))}


def _har_design(feats: pd.DataFrame, horizon: int):
    """Regressors and target for the range-volatility model.

    X: [1, log EWMA var, log 60-day var, log 1-year var] (all scaled to h days).
    T: log realised variance over the next ``horizon`` days (NaN where unknown).
    Daily returns are recovered from the vol-scaled feature ``r0``.
    """
    v = feats["vol"].astype(float)
    r2 = (feats["r0"].astype(float) * v) ** 2
    X = np.column_stack([
        np.ones(len(feats)),
        np.log(v.to_numpy() ** 2 * horizon),
        np.log(r2.rolling(60, min_periods=40).mean().to_numpy() * horizon),
        np.log(r2.rolling(252, min_periods=150).mean().to_numpy() * horizon),
    ])
    fwd = r2[::-1].rolling(horizon, min_periods=horizon).sum()[::-1].shift(-1).to_numpy()
    floor = 0.01 * horizon * float(np.nanmedian(r2.to_numpy()) or 1e-12)
    T = np.log(np.maximum(fwd, floor))
    return np.where(np.isfinite(X), X, np.nan), T


def range_sigma(feats: pd.DataFrame, horizon: int, fit_until=None, rows=None) -> np.ndarray:
    """Horizon-h volatility used to scale prediction ranges.

    Fits the HAR regression on rows ``i`` with ``i + horizon <= fit_until``
    (purged, no look-ahead) and predicts for ``rows``. Falls back to
    EWMA vol x sqrt(h) where regressors or training data are missing.
    """
    n = len(feats)
    fit_until = n if fit_until is None else fit_until
    rows = np.arange(n) if rows is None else np.asarray(rows)
    fallback = feats["vol"].to_numpy(dtype=float)[rows] * math.sqrt(horizon)
    X, T = _har_design(feats, horizon)
    tr = np.arange(0, max(fit_until - horizon + 1, 0))
    tr = tr[np.isfinite(X[tr]).all(axis=1) & np.isfinite(T[tr])]
    if len(tr) < 500:
        return fallback
    beta = np.linalg.lstsq(X[tr], T[tr], rcond=None)[0]
    pred = np.sqrt(np.exp(X[rows] @ beta))
    return np.where(np.isfinite(pred) & (pred > 0), pred, fallback)


def _new_model() -> HistGradientBoostingRegressor:
    # Heavily regularised: daily return signals are weak and noisy.
    return HistGradientBoostingRegressor(
        loss="absolute_error", learning_rate=0.04, max_iter=150, max_depth=3,
        min_samples_leaf=100, l2_regularization=1.0, early_stopping=False, random_state=0,
    )


# ─────────────────────────────────────────────────────────────────────────────
# Core
# ─────────────────────────────────────────────────────────────────────────────
def prepare_dataset(target: pd.Series, drivers: Optional[pd.DataFrame], asset: AssetSpec, horizon: int):
    kinds = {k: DRIVERS[k].kind for k in DRIVERS}
    feats = build_features(target, drivers, kinds, asset.ratio_peer)
    y = forward_log_return(target, horizon)
    valid = feats[list(CORE_COLUMNS)].notna().all(axis=1) & (feats["vol"] > 0)
    feats, y = feats[valid], y[valid]
    prices = target.reindex(feats.index)
    return feats, y, prices


def walk_forward(
    feats: pd.DataFrame,
    y: pd.Series,
    horizon: int,
    test_days: int = 756,
    calib_days: int = 504,
    refit_every: int = 63,
    calib_window: int = CALIB_WINDOW,
    min_train: int = 750,
) -> pd.DataFrame:
    """Out-of-sample predictions with purged, expanding-window refits.

    Returns one row per out-of-sample day with model and baseline predictions,
    their conformal intervals (where enough past residuals exist) and P(up).
    """
    n = len(feats)
    sigma = (feats["vol"] * math.sqrt(horizon)).to_numpy()
    X = feats.drop(columns=["vol"]).to_numpy(dtype=float)
    yv = y.to_numpy(dtype=float)

    oos_start = n - test_days - calib_days
    if oos_start - horizon < min_train:
        # Shrink the evaluation window rather than fail when history is short.
        oos_start = min_train + horizon
        if n - oos_start < 300:
            raise ValueError(
                f"Not enough history for a validated forecast ({n} usable days; "
                f"need roughly {min_train + horizon + 300}+)."
            )

    rsig = np.full(n, np.nan)
    pred = np.full(n, np.nan)
    drift = np.full(n, np.nan)
    clim_up = np.full(n, np.nan)

    for s in range(oos_start, n, refit_every):
        e = min(s + refit_every, n)
        train_idx = np.arange(0, s - horizon + 1)          # i + h <= s  (purged)
        train_idx = train_idx[np.isfinite(yv[train_idx])]
        z = np.clip(yv[train_idx] / sigma[train_idx], -6, 6)
        model = _new_model().fit(X[train_idx], z)
        pred[s:e] = model.predict(X[s:e]) * sigma[s:e]
        drift[s:e] = yv[train_idx][-DRIFT_WINDOW:].mean()
        clim_up[s:e] = (yv[train_idx] > 0).mean()
        rsig[s:e] = range_sigma(feats, horizon, fit_until=s, rows=np.arange(s, e))

    out = pd.DataFrame(index=feats.index[oos_start:])
    out["actual"] = yv[oos_start:]
    out["sigma"] = rsig[oos_start:]          # range scale (HAR vol); model targets use EWMA
    out["model"] = pred[oos_start:]
    out["drift"] = drift[oos_start:]
    out["zero"] = 0.0
    out["clim_up"] = clim_up[oos_start:]

    # Split-conformal intervals per row, using only residuals already observed.
    for name in ("model", "drift", "zero"):
        scores = (out["actual"] - out[name]) / out["sigma"]
        sc = scores.to_numpy()
        m = len(out)
        lo80, hi80, lo90, hi90, pup = (np.full(m, np.nan) for _ in range(5))
        for j in range(m):
            last_known = j - horizon                     # residual k observable at k + h <= j
            if last_known < 0:
                continue
            past = sc[max(0, last_known - calib_window + 1): last_known + 1]
            past = past[np.isfinite(past)]
            if len(past) < 250:
                continue
            q = np.quantile(past, [0.05, 0.10, 0.90, 0.95])
            c, sg = out[name].iat[j], out["sigma"].iat[j]
            lo90[j], lo80[j], hi80[j], hi90[j] = c + q * sg
            pup[j] = np.mean(c + past * sg > 0)
        out[f"{name}_lo80"], out[f"{name}_hi80"] = lo80, hi80
        out[f"{name}_lo90"], out[f"{name}_hi90"] = lo90, hi90
        out[f"{name}_pup"] = pup
    out.attrs["oos_start"] = oos_start
    out.attrs["calib_days"] = calib_days
    return out


def evaluate(bt: pd.DataFrame, horizon: int, eval_days: Optional[int] = None, skip_last: int = 0) -> Dict[str, float]:
    """Score out-of-sample rows. ``skip_last`` drops the most recent scored rows
    (used to evaluate an earlier, non-overlapping window for a stability check)."""
    ev = bt[bt["actual"].notna() & bt["model_lo80"].notna() & bt["zero_lo80"].notna() & bt["drift_lo80"].notna()]
    if skip_last:
        ev = ev.iloc[:-skip_last]
    if eval_days:
        ev = ev.iloc[-eval_days:]
    a = ev["actual"].to_numpy()
    res = {"n_eval": int(len(ev)), "eval_start": ev.index[0] if len(ev) else None,
           "eval_end": ev.index[-1] if len(ev) else None}
    if len(ev) < 60:
        return res
    for name in ("model", "drift", "zero"):
        p = ev[name].to_numpy()
        res[f"mae_{name}"] = float(np.mean(np.abs(a - p)))
        res[f"hit_{name}"] = float(np.mean(np.sign(p) == np.sign(a))) if name != "zero" else float("nan")
        res[f"cov80_{name}"] = float(np.mean((a >= ev[f"{name}_lo80"]) & (a <= ev[f"{name}_hi80"])))
        res[f"cov90_{name}"] = float(np.mean((a >= ev[f"{name}_lo90"]) & (a <= ev[f"{name}_hi90"])))
        res[f"width80_{name}"] = float(np.mean(ev[f"{name}_hi80"] - ev[f"{name}_lo80"]))
        up = (a > 0).astype(float)
        res[f"brier_{name}"] = float(np.mean((ev[f"{name}_pup"].to_numpy() - up) ** 2))
    up = (a > 0).astype(float)
    res["brier_clim"] = float(np.mean((ev["clim_up"].to_numpy() - up) ** 2))
    res["up_rate"] = float(up.mean())
    best = "drift" if res["mae_drift"] < res["mae_zero"] else "zero"
    res["best_baseline"] = best
    res["mae_skill"] = 1.0 - res["mae_model"] / res[f"mae_{best}"]
    res["brier_skill"] = 1.0 - res["brier_model"] / res["brier_clim"]
    dm = diebold_mariano(np.abs(a - ev["model"].to_numpy()), np.abs(a - ev[best].to_numpy()), horizon)
    res["dm_stat"], res["dm_p"] = dm["dm_stat"], dm["p_value"]
    return res


def _live(feats: pd.DataFrame, y: pd.Series, bt: pd.DataFrame, horizon: int, source: str, calib_window: int = CALIB_WINDOW):
    """Fit on every fully observed row and forecast from the last day."""
    sigma_all = feats["vol"].to_numpy() * math.sqrt(horizon)
    X = feats.drop(columns=["vol"]).to_numpy(dtype=float)
    yv = y.to_numpy(dtype=float)
    known = np.isfinite(yv)
    sig_now = float(range_sigma(feats, horizon, rows=[len(feats) - 1])[0])
    if source == "model":
        z = np.clip(yv[known] / sigma_all[known], -6, 6)
        center = float(_new_model().fit(X[known], z).predict(X[-1:])[0] * sigma_all[-1])
    elif source == "drift":
        center = float(yv[known][-DRIFT_WINDOW:].mean())
    else:
        center = 0.0
    done = bt[bt["actual"].notna()]
    scores = ((done["actual"] - done[source]) / done["sigma"]).to_numpy()[-calib_window:]
    scores = scores[np.isfinite(scores)]
    qs = np.quantile(scores, QUANTILES)
    ret_q = {q: center + v * sig_now for q, v in zip(QUANTILES, qs)}
    p_up = float(np.mean(center + scores * sig_now > 0))
    return ret_q, p_up, sig_now


def run_forecast(
    asset: AssetSpec,
    horizon: int = 5,
    panel: Optional[dict] = None,
    test_days: int = 756,
    refit_every: int = 63,
) -> ForecastResult:
    """End-to-end: load data, backtest, decide source, produce live forecast."""
    if panel is None:
        panel = load_asset(asset)
    target, drivers = panel["target"], panel["drivers"]
    feats, y, prices = prepare_dataset(target, drivers, asset, horizon)
    # Backtest two consecutive windows: the recent one is the headline; the earlier one
    # checks the edge is stable rather than a lucky streak.
    total = min(2 * test_days, max(test_days, len(feats) - 750 - horizon - 504))
    bt = walk_forward(feats, y, horizon, test_days=total, refit_every=refit_every)
    m = evaluate(bt, horizon, eval_days=test_days)
    earlier = evaluate(bt, horizon, eval_days=test_days, skip_last=test_days + horizon)
    m["stability_skill"] = earlier.get("mae_skill", float("nan"))
    m["stability_n"] = earlier.get("n_eval", 0)
    m["stability_start"], m["stability_end"] = earlier.get("eval_start"), earlier.get("eval_end")

    notes = []
    if panel.get("missing"):
        notes.append("Drivers unavailable this run: " + ", ".join(DRIVERS[k].label for k in panel["missing"]))

    best = m.get("best_baseline", "zero")
    significant = bool(
        m.get("mae_skill", -1) > 0 and np.isfinite(m.get("dm_p", np.nan)) and m["dm_p"] < SIGNIFICANCE
    )
    stable = m["stability_n"] >= 250 and m["stability_skill"] > 0
    has_edge = significant and stable
    if has_edge:
        source = "model"
        verdict = (
            f"The model beat the best baseline ({_label(best)}) out-of-sample by "
            f"{m['mae_skill']:.1%} in mean absolute error (Diebold-Mariano p = {m['dm_p']:.3f}), "
            f"and also beat it in the earlier test window ({m['stability_skill']:+.1%})."
        )
    else:
        source = best
        if m.get("mae_skill", -1) <= 0:
            why = f"it did not beat a {_label(best)} forecast"
        elif not significant:
            why = (f"its {m['mae_skill']:.1%} improvement is not statistically significant "
                   f"(p = {m['dm_p']:.2f})")
        elif m["stability_n"] < 250:
            why = "there is not enough earlier history to confirm the edge is stable"
        else:
            why = (f"its {m['mae_skill']:.1%} recent improvement did not hold in the earlier test "
                   f"window ({m['stability_skill']:+.1%})")
        verdict = (
            f"No reliable predictive edge at this horizon: over the backtest {why}. "
            f"Showing the {_label(best)} forecast with a calibrated range instead."
        )

    ret_q, p_up, sig_now = _live(feats, y, bt, horizon, source)
    last = float(prices.iloc[-1])
    return ForecastResult(
        asset=asset, horizon=horizon, as_of=prices.index[-1], last_price=last, history=target,
        source=source, has_edge=has_edge, verdict=verdict, expected_return=ret_q[0.5], p_up=p_up,
        price_quantiles={q: last * math.exp(v) for q, v in ret_q.items()}, daily_vol=float(feats["vol"].iloc[-1]),
        metrics=m, backtest=bt, notes=notes,
    )


def _label(name: str) -> str:
    return {"model": "gradient-boosting model", "drift": "random-walk-with-drift",
            "zero": "no-change (random walk)"}[name]
