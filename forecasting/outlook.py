"""Week-ahead outlook: a chart read, the macro drivers, key levels and the
calibrated 5-day range, combined into one daily briefing.

Everything is computed from daily closes available on the as-of day. The
technical and driver signals are summed into a simple score, and that score is
scored itself: :func:`build_outlook` reports how often its sign matched the
next 5 trading days over the last ~3 years, next to the plain up-move base
rate, so the bias call is never presented as more reliable than it has been.
"""

import math
from dataclasses import dataclass, field
from typing import Dict, List, Optional

import numpy as np
import pandas as pd

from .engine import ForecastResult

WEEK = 5
SCORE_LOOKBACK = 756   # ~3 years of daily scores used to grade the bias call

# How each driver's 5-day move tends to lean for precious metals:
# a stronger dollar and higher yields weigh on gold; equity stress (VIX up) supports it.
METAL_DRIVER_LEANS = {"dxy": -1, "us10y": -1, "vix": +1}
METAL_KEYS = {"gold", "silver", "gold_inr", "silver_inr"}


@dataclass
class Signal:
    group: str          # "Technical" or "Driver"
    name: str
    reading: str        # human-readable value
    lean: int           # +1 bullish, -1 bearish, 0 neutral
    why: str


@dataclass
class WeeklyOutlook:
    as_of: pd.Timestamp
    last_price: float
    signals: List[Signal]
    score: int
    max_score: int
    bias: str
    supports: List[tuple]          # (label, price), nearest first
    resistances: List[tuple]
    daily: pd.DataFrame            # day-by-day median and 80% range for the coming week
    score_hit_rate: float          # share of past non-zero scores whose sign matched the next 5 days
    score_n: int
    up_rate: float                 # share of past 5-day windows that rose
    week_lo80: float
    week_hi80: float
    p_up: float
    has_edge: bool
    summary: str
    notes: List[str] = field(default_factory=list)


# ─────────────────────────────────────────────────────────────────────────────
# Indicators (causal: row t uses closes up to t)
# ─────────────────────────────────────────────────────────────────────────────
def rsi(prices: pd.Series, n: int = 14) -> pd.Series:
    d = prices.diff()
    up = d.clip(lower=0).ewm(alpha=1 / n, adjust=False, min_periods=n).mean()
    dn = (-d.clip(upper=0)).ewm(alpha=1 / n, adjust=False, min_periods=n).mean()
    return 100 - 100 / (1 + up / dn.replace(0, np.nan))


def macd_hist(prices: pd.Series) -> pd.Series:
    macd = prices.ewm(span=12, adjust=False).mean() - prices.ewm(span=26, adjust=False).mean()
    return macd - macd.ewm(span=9, adjust=False).mean()


def signal_frame(target: pd.Series, drivers: Optional[pd.DataFrame], key: str) -> pd.DataFrame:
    """Daily lean (+1/0/-1) of every signal, plus the raw values behind them."""
    p = target.astype(float)
    f = pd.DataFrame(index=p.index)
    f["close"] = p
    f["sma20"], f["sma50"], f["sma200"] = (p.rolling(n).mean() for n in (20, 50, 200))
    f["rsi"] = rsi(p)
    f["macd_h"] = macd_hist(p)
    f["ret20"] = p / p.shift(20) - 1

    f["L_trend200"] = np.sign(p - f["sma200"])
    f["L_trend50"] = np.sign(p - f["sma50"])
    f["L_cross"] = np.sign(f["sma50"] - f["sma200"])
    f["L_mom20"] = np.sign(f["ret20"])
    f["L_macd"] = np.sign(f["macd_h"])
    # RSI only leans at extremes, and then against the move (stretched markets tend to pause).
    f["L_rsi"] = np.where(f["rsi"] >= 70, -1, np.where(f["rsi"] <= 30, 1, 0))

    if key in METAL_KEYS and drivers is not None:
        for col, sign in METAL_DRIVER_LEANS.items():
            if col not in drivers.columns or drivers[col].isna().all():
                continue
            s = drivers[col].astype(float).ffill()
            chg = (s - s.shift(WEEK)) if col == "us10y" else (s / s.shift(WEEK) - 1)
            f[f"chg_{col}"] = chg
            # Ignore tiny moves: dead-band of 0.25 x the series' typical 5-day move.
            band = 0.25 * chg.abs().rolling(252, min_periods=60).median()
            f[f"L_{col}"] = sign * np.where(chg > band, 1, np.where(chg < -band, -1, 0))
    leans = [c for c in f.columns if c.startswith("L_")]
    f[leans] = f[leans].fillna(0).astype(int)
    f["score"] = f[leans].sum(axis=1)
    return f


def key_levels(p: pd.Series) -> Dict[str, float]:
    """Closing-price levels: last week's pivots, 20-day range, moving averages."""
    wk = p.iloc[-WEEK:]
    hi, lo, cl = wk.max(), wk.min(), wk.iloc[-1]
    piv = (hi + lo + cl) / 3
    lv = {
        "Weekly pivot": piv,
        "R1 (pivot)": 2 * piv - lo, "S1 (pivot)": 2 * piv - hi,
        "R2 (pivot)": piv + (hi - lo), "S2 (pivot)": piv - (hi - lo),
        "20-day high": p.iloc[-20:].max(), "20-day low": p.iloc[-20:].min(),
        "50-day average": p.iloc[-50:].mean(), "200-day average": p.iloc[-200:].mean(),
    }
    if len(p) >= 252:
        lv["52-week high"] = p.iloc[-252:].max()
    return lv


def _grade_score(f: pd.DataFrame, lookback: int = SCORE_LOOKBACK):
    """Hit rate of sign(score) vs the next 5-day move, over fully observed days."""
    fwd = f["close"].shift(-WEEK) / f["close"] - 1
    ok = fwd.notna() & f["sma200"].notna()
    g = f.loc[ok, ["score"]].assign(fwd=fwd[ok]).iloc[-lookback:]
    up_rate = float((g["fwd"] > 0).mean()) if len(g) else float("nan")
    called = g[g["score"] != 0]
    if len(called) < 60:
        return float("nan"), int(len(called)), up_rate
    hit = float((np.sign(called["score"]) == np.sign(called["fwd"])).mean())
    return hit, int(len(called)), up_rate


def _daily_path(res: ForecastResult, days: int = WEEK) -> pd.DataFrame:
    """Day-by-day median and 80% range, interpolating the h-day forecast with sqrt(time)."""
    h, last = res.horizon, res.last_price
    rq = {q: math.log(v / last) for q, v in res.price_quantiles.items()}
    c = rq[0.5]
    dates = pd.bdate_range(res.as_of + pd.Timedelta(days=1), periods=days)
    rows = []
    for d, dt in enumerate(dates, start=1):
        t = d / h
        rows.append({
            "Day": dt.strftime("%a %d %b"),
            "Low (80%)": last * math.exp(c * t + (rq[0.1] - c) * math.sqrt(t)),
            "Median": last * math.exp(c * t),
            "High (80%)": last * math.exp(c * t + (rq[0.9] - c) * math.sqrt(t)),
        })
    return pd.DataFrame(rows).set_index("Day")


_SIGNAL_TEXT = {
    "L_trend200": ("Long-term trend", "price vs 200-day average"),
    "L_trend50": ("Medium-term trend", "price vs 50-day average"),
    "L_cross": ("50/200-day cross", "50-day average vs 200-day"),
    "L_mom20": ("1-month momentum", "change over 20 sessions"),
    "L_macd": ("MACD", "histogram above or below zero"),
    "L_rsi": ("RSI (14)", "leans only when above 70 or below 30"),
    "L_dxy": ("US dollar (DXY)", "a stronger dollar weighs on metals"),
    "L_us10y": ("US 10-year yield", "higher yields raise the cost of holding metals"),
    "L_vix": ("VIX (equity stress)", "rising stress tends to support metals"),
}


def _reading(col: str, row: pd.Series, fmt) -> str:
    if col == "L_trend200":
        return f"{row['close'] / row['sma200'] - 1:+.1%} vs {fmt(row['sma200'])}"
    if col == "L_trend50":
        return f"{row['close'] / row['sma50'] - 1:+.1%} vs {fmt(row['sma50'])}"
    if col == "L_cross":
        return "50-day above 200-day" if row["sma50"] > row["sma200"] else "50-day below 200-day"
    if col == "L_mom20":
        return f"{row['ret20']:+.1%}"
    if col == "L_macd":
        return f"histogram {row['macd_h']:+.2f}"
    if col == "L_rsi":
        return f"{row['rsi']:.0f}"
    if col == "L_us10y":
        return f"{row['chg_us10y'] * 100:+.0f} bp this week"
    name = col[2:]
    return f"{row[f'chg_{name}']:+.1%} this week"


def build_outlook(target: pd.Series, drivers: Optional[pd.DataFrame], key: str,
                  week_forecast: ForecastResult, fmt=lambda v: f"{v:,.2f}") -> WeeklyOutlook:
    """Assemble the week-ahead outlook from prices, drivers and a 5-day forecast."""
    f = signal_frame(target, drivers, key)
    row = f.iloc[-1]
    leans = [c for c in f.columns if c.startswith("L_")]
    signals = []
    for c in leans:
        name, why = _SIGNAL_TEXT[c]
        if c in ("L_dxy", "L_us10y", "L_vix") and not np.isfinite(row.get(f"chg_{c[2:]}", np.nan)):
            continue
        signals.append(Signal("Driver" if c in ("L_dxy", "L_us10y", "L_vix") else "Technical",
                              name, _reading(c, row, fmt), int(row[c]), why))
    score, max_score = int(row["score"]), len(signals)

    hit, n_called, up_rate = _grade_score(f)
    if score >= 3:
        bias = "Bullish lean"
    elif score <= -3:
        bias = "Bearish lean"
    else:
        bias = "Neutral / mixed"

    last = float(target.iloc[-1])
    lv = key_levels(target.astype(float))
    supports = sorted([(k, v) for k, v in lv.items() if v < last], key=lambda kv: -kv[1])[:3]
    resistances = sorted([(k, v) for k, v in lv.items() if v > last], key=lambda kv: kv[1])[:3]

    daily = _daily_path(week_forecast)
    q = week_forecast.price_quantiles
    lo80, hi80 = q[0.1], q[0.9]

    reliable = np.isfinite(hit) and hit > max(up_rate, 1 - up_rate) + 0.03
    bulls = [s.name for s in signals if s.lean > 0]
    bears = [s.name for s in signals if s.lean < 0]
    parts = [
        f"{bias} ({score:+d} of {max_score} signals).",
        f"Supportive: {', '.join(bulls) or 'none'}. Weighing: {', '.join(bears) or 'none'}.",
        f"The calibrated 80% range for the week is {fmt(lo80)} to {fmt(hi80)} "
        f"({lo80 / last - 1:+.1%} / {hi80 / last - 1:+.1%}), with a {week_forecast.p_up:.0%} chance of finishing higher.",
    ]
    if supports:
        parts.append(f"Nearest support: {fmt(supports[0][1])} ({supports[0][0]}).")
    if resistances:
        parts.append(f"Nearest resistance: {fmt(resistances[0][1])} ({resistances[0][0]}).")
    if np.isfinite(hit):
        if reliable:
            parts.append(f"Over the last 3 years this signal score called the 5-day direction right "
                         f"{hit:.0%} of the time, above the {max(up_rate, 1 - up_rate):.0%} you would get by always "
                         f"betting on the more common outcome.")
        else:
            parts.append(f"Treat the lean as context, not a prediction: over the last 3 years it called the 5-day "
                         f"direction right {hit:.0%} of the time, versus {max(up_rate, 1 - up_rate):.0%} from always "
                         f"betting on the more common outcome.")

    return WeeklyOutlook(
        as_of=target.index[-1], last_price=last, signals=signals, score=score, max_score=max_score, bias=bias,
        supports=supports, resistances=resistances, daily=daily, score_hit_rate=hit, score_n=n_called,
        up_rate=up_rate, week_lo80=lo80, week_hi80=hi80, p_up=week_forecast.p_up,
        has_edge=week_forecast.has_edge, summary=" ".join(parts),
    )
