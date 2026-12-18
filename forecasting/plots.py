"""Plotly figures for forecast results (no Streamlit dependency)."""

import math

import numpy as np
import pandas as pd
import plotly.graph_objects as go

from .engine import ForecastResult

_BASE = dict(paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
             font=dict(color="#9ca3af", family='"JetBrains Mono", monospace'))
_GRID = "#1f2937"


def _rgba(hex_color: str, alpha: float) -> str:
    h = hex_color.lstrip("#")
    return f"rgba({int(h[0:2], 16)},{int(h[2:4], 16)},{int(h[4:6], 16)},{alpha})"


def fan_chart(res: ForecastResult, color: str = "#fbbf24", lookback_days: int = 120) -> go.Figure:
    """Recent history plus the forecast cone (50/80/90% bands, median path)."""
    hist = res.history.iloc[-lookback_days:]
    h = res.horizon
    last = res.last_price
    future = pd.bdate_range(res.as_of + pd.Timedelta(days=1), periods=h)
    dates = [res.as_of] + list(future)
    ret_q = {q: math.log(p / last) for q, p in res.price_quantiles.items()}
    c = ret_q[0.5]

    def path(q):
        # Median drifts linearly; spread around it grows with sqrt(time).
        return [last * math.exp(c * d / h + (ret_q[q] - c) * math.sqrt(d / h)) for d in range(0, h + 1)]

    fig = go.Figure()
    fig.add_trace(go.Scatter(x=hist.index, y=hist.values, mode="lines", name="Price",
                             line=dict(color="#e5e7eb", width=1.6)))
    for lo, hi, alpha, label in ((0.05, 0.95, 0.10, "90% range"), (0.10, 0.90, 0.16, "80% range"),
                                 (0.25, 0.75, 0.30, "50% range")):
        fig.add_trace(go.Scatter(x=dates + dates[::-1], y=path(hi) + path(lo)[::-1], fill="toself", mode="lines",
                                 fillcolor=_rgba(color, alpha), line=dict(width=0), name=label,
                                 hoverinfo="skip"))
    fig.add_trace(go.Scatter(x=dates, y=path(0.5), mode="lines", name="Median forecast",
                             line=dict(color=color, width=2, dash="dot")))
    fig.add_vline(x=res.as_of, line_dash="dash", line_color="#374151", line_width=1)
    fig.update_layout(**_BASE, height=380, margin=dict(l=0, r=0, t=30, b=0), hovermode="x unified",
                      yaxis=dict(gridcolor=_GRID, title=dict(text=res.asset.unit, font=dict(size=11))),
                      xaxis=dict(gridcolor=_GRID),
                      legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1,
                                  bgcolor="rgba(0,0,0,0)", font=dict(size=10)))
    return fig


def backtest_chart(res: ForecastResult, color: str = "#fbbf24") -> go.Figure:
    """Past out-of-sample 80% ranges vs. the price that actually printed h days later."""
    bt = res.backtest
    src = res.source
    ev = bt[bt["actual"].notna() & bt[f"{src}_lo80"].notna()].iloc[-res.metrics.get("n_eval", len(bt)):]
    base = res.history.reindex(ev.index)
    # Date on which each forecast resolves (h trading rows later in the history index).
    pos = res.history.index.get_indexer(ev.index) + res.horizon
    ok = pos < len(res.history)
    ev, base, pos = ev[ok], base[ok], pos[ok]
    when = res.history.index[pos]
    lo = base.values * np.exp(ev[f"{src}_lo80"].values)
    hi = base.values * np.exp(ev[f"{src}_hi80"].values)
    actual = base.values * np.exp(ev["actual"].values)
    inside = (actual >= lo) & (actual <= hi)

    fig = go.Figure()
    fig.add_trace(go.Scatter(x=list(when) + list(when[::-1]), y=list(hi) + list(lo[::-1]), fill="toself", mode="lines",
                             fillcolor=_rgba(color, 0.18), line=dict(width=0), name="Forecast 80% range",
                             hoverinfo="skip"))
    fig.add_trace(go.Scatter(x=when, y=actual, mode="lines", name="Actual", line=dict(color="#e5e7eb", width=1.2)))
    fig.add_trace(go.Scatter(x=when[~inside], y=actual[~inside], mode="markers", name="Outside range",
                             marker=dict(color="#ef4444", size=4)))
    fig.update_layout(**_BASE, height=320, margin=dict(l=0, r=0, t=30, b=0), hovermode="x unified",
                      yaxis=dict(gridcolor=_GRID), xaxis=dict(gridcolor=_GRID),
                      legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1,
                                  bgcolor="rgba(0,0,0,0)", font=dict(size=10)))
    return fig


def ratio_chart(gold: pd.Series, silver: pd.Series, years: int = 5) -> go.Figure:
    df = pd.concat({"g": gold, "s": silver}, axis=1).dropna()
    df = df[df.index >= df.index[-1] - pd.DateOffset(years=years)]
    ratio = df["g"] / df["s"]
    mean = ratio.mean()
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=ratio.index, y=ratio.values, mode="lines", name="Gold / Silver",
                             line=dict(color="#a78bfa", width=1.6)))
    fig.add_hline(y=mean, line_dash="dot", line_color="#6b7280",
                  annotation_text=f"{years}y avg {mean:.1f}", annotation_font_color="#9ca3af")
    fig.update_layout(**_BASE, height=260, margin=dict(l=0, r=0, t=20, b=0), showlegend=False,
                      yaxis=dict(gridcolor=_GRID, title=dict(text="oz silver per oz gold", font=dict(size=11))),
                      xaxis=dict(gridcolor=_GRID))
    return fig


def outlook_chart(res: ForecastResult, supports, resistances, color: str = "#fbbf24",
                  lookback_days: int = 120) -> go.Figure:
    """Week-ahead cone plus 50/200-day averages and the nearest support/resistance levels."""
    fig = fan_chart(res, color=color, lookback_days=lookback_days)
    px = res.history.astype(float)
    for n, dash in ((50, "dash"), (200, "dot")):
        ma = px.rolling(n).mean().iloc[-lookback_days:]
        fig.add_trace(go.Scatter(x=ma.index, y=ma.values, mode="lines", name=f"{n}-day average",
                                 line=dict(color="#60a5fa" if n == 50 else "#a78bfa", width=1, dash=dash)))
    labelled = []
    for (label, level), col in [(s, "#10b981") for s in supports] + [(r, "#ef4444") for r in resistances]:
        # Skip the text (keep the line) when a level sits within 0.6% of one already labelled.
        crowded = any(abs(level / other - 1) < 0.006 for other in labelled)
        fig.add_hline(y=level, line_dash="dot", line_color=col, line_width=1, opacity=0.7,
                      annotation_text="" if crowded else f"{label} {level:,.0f}", annotation_position="top left",
                      annotation_font=dict(size=10, color=col))
        if not crowded:
            labelled.append(level)
    fig.update_layout(height=440)
    return fig
