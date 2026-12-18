"""Forecast ledger: record forecasts before the outcome, score them after.

This is the live track record. A backtest can be fooled (however carefully it is
built); forecasts written down in advance and scored later cannot.

Files in the store:
  ledger/YYYY-MM.jsonl   one record per (asset, horizon, as-of date)
  track_record.json      summary written by ``scripts/daily_run.py``
"""

import datetime as dt
from collections import defaultdict
from typing import Dict, Iterable, List

import numpy as np
import pandas as pd

from .store import append_jsonl, read_jsonl

LEDGER_DIR = "ledger"
TRACK_RECORD = "track_record.json"
QKEYS = ("q05", "q10", "q25", "q50", "q75", "q90", "q95")


def record_id(asset_key: str, horizon: int, as_of: str) -> str:
    return f"{asset_key}|{horizon}|{as_of}"


def forecast_record(res, created_at: dt.datetime = None) -> dict:
    """Compact, JSON-serialisable record of a ForecastResult."""
    as_of = pd.Timestamp(res.as_of).strftime("%Y-%m-%d")
    q = res.price_quantiles
    rec = {
        "id": record_id(res.asset.key, res.horizon, as_of),
        "asset": res.asset.key, "symbol": res.asset.symbol, "name": res.asset.name,
        "currency": res.asset.currency, "horizon": int(res.horizon), "as_of": as_of,
        "created_at": (created_at or dt.datetime.now(dt.timezone.utc)).isoformat(timespec="seconds"),
        "last_price": round(float(res.last_price), 6), "p_up": round(float(res.p_up), 4),
        "source": res.source, "has_edge": bool(res.has_edge),
    }
    for k, level in zip(QKEYS, (0.05, 0.10, 0.25, 0.50, 0.75, 0.90, 0.95)):
        rec[k] = round(float(q[level]), 6)
    return rec


def load_ledger(store) -> List[dict]:
    out = []
    for name in store.list_dir(LEDGER_DIR):
        if name.endswith(".jsonl"):
            out.extend(read_jsonl(store, f"{LEDGER_DIR}/{name}"))
    # Keep the first record per id (the one written before the outcome).
    seen, unique = set(), []
    for r in sorted(out, key=lambda r: r.get("created_at", "")):
        if r.get("id") not in seen:
            seen.add(r.get("id"))
            unique.append(r)
    return unique


def record_forecasts(store, records: Iterable[dict], existing: List[dict] = None) -> int:
    """Append records whose id is not yet in the ledger. Returns the number added."""
    have = {r["id"] for r in (existing if existing is not None else load_ledger(store))}
    by_month: Dict[str, List[dict]] = defaultdict(list)
    for r in records:
        if r["id"] not in have:
            have.add(r["id"])
            by_month[r["as_of"][:7]].append(r)
    for month, recs in by_month.items():
        append_jsonl(store, f"{LEDGER_DIR}/{month}.jsonl", recs,
                     message=f"ledger: {len(recs)} forecasts for {month}")
    return sum(len(v) for v in by_month.values())


def score(records: List[dict], histories: Dict[str, pd.Series]) -> pd.DataFrame:
    """Attach the realised price ``horizon`` trading days after ``as_of``."""
    rows = []
    for r in records:
        hist = histories.get(r["asset"])
        if hist is None or hist.empty:
            continue
        pos = hist.index.searchsorted(pd.Timestamp(r["as_of"]), side="right") - 1
        if pos < 0:
            continue
        tgt = pos + int(r["horizon"])
        row = dict(r, realised=None, realised_date=None)
        if tgt < len(hist):
            row["realised"] = float(hist.iloc[tgt])
            row["realised_date"] = hist.index[tgt].strftime("%Y-%m-%d")
        rows.append(row)
    df = pd.DataFrame(rows)
    if not df.empty:
        df["realised"] = pd.to_numeric(df["realised"], errors="coerce")
    return df


def summarize(scored: pd.DataFrame) -> List[dict]:
    """Per (asset, horizon) live metrics over matured forecasts."""
    if scored.empty or "realised" not in scored:
        return []
    done = scored[scored["realised"].notna()]
    out = []
    for (asset, h), g in done.groupby(["asset", "horizon"]):
        real, last = g["realised"].to_numpy(), g["last_price"].to_numpy()
        up = (real > last).astype(float)
        decided = g["p_up"].to_numpy() != 0.5
        out.append({
            "asset": asset, "name": g["name"].iloc[0], "horizon": int(h), "n": int(len(g)),
            "first": g["as_of"].min(), "last": g["as_of"].max(),
            "cov50": float(np.mean((real >= g["q25"]) & (real <= g["q75"]))),
            "cov80": float(np.mean((real >= g["q10"]) & (real <= g["q90"]))),
            "cov90": float(np.mean((real >= g["q05"]) & (real <= g["q95"]))),
            "hit": float(np.mean((g["p_up"].to_numpy()[decided] > 0.5) == (up[decided] > 0))) if decided.any() else None,
            "brier": float(np.mean((g["p_up"].to_numpy() - up) ** 2)),
            "mape_median": float(np.mean(np.abs(g["q50"].to_numpy() / real - 1))),
        })
    return out


def pending_count(scored: pd.DataFrame) -> int:
    if scored.empty:
        return 0
    return int(scored["realised"].isna().sum()) if "realised" in scored else len(scored)
