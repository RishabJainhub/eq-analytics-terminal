"""Daily pilot job: record today's forecasts, then score matured ones.

Run by .github/workflows/daily-forecasts.yml after the US close on weekdays, or
by hand. Writes to the pilot store (see pilot/store.py):

    NEXUS_DATA_REPO=owner/private-repo NEXUS_DATA_TOKEN=... python scripts/daily_run.py

Without those variables it writes to data/pilot/ locally. It prints only counts,
never forecasts, because GitHub Actions logs of a public repository are public.
Exits non-zero if most assets fail, so GitHub emails the repository owner.
"""

import argparse
import datetime as dt
import json
import logging
import os
import sys
from zoneinfo import ZoneInfo

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from forecasting import ASSETS, INDIA_ASSETS, load_asset, run_forecast  # noqa: E402
from pilot.ledger import (  # noqa: E402
    TRACK_RECORD, forecast_record, load_ledger, pending_count, record_forecasts, score, summarize,
)
from pilot.store import make_store  # noqa: E402

PILOT_ASSETS = {**{k: ASSETS[k] for k in ("gold", "silver")}, **INDIA_ASSETS}
HORIZONS = (1, 5, 10, 20)

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("nexus.daily")


def in_close_window(now: dt.datetime) -> bool:
    """True during the CME metals daily break (17:00-18:00 New York, Mon-Fri).

    Gold and silver futures trade ~23h a day; recording during the break means
    the day's bar is final. NSE has long closed by then (03:30-04:30 IST).
    """
    ny = now.astimezone(ZoneInfo("America/New_York"))
    return ny.weekday() < 5 and ny.hour == 17


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--force", action="store_true", help="run outside the 17:00-18:00 New York window")
    args = ap.parse_args()
    if not args.force and not in_close_window(dt.datetime.now(dt.timezone.utc)):
        log.info("outside the 17:00-18:00 New York window; nothing to do (use --force to override)")
        return 0
    store = make_store()
    log.info("store: %s", "private GitHub repo" if store.kind == "github" else "local files")
    now = dt.datetime.now(dt.timezone.utc)
    records, histories, errors = [], {}, []
    for key, spec in PILOT_ASSETS.items():
        try:
            panel = load_asset(spec)
            histories[key] = panel["target"]
            for h in HORIZONS:
                records.append(forecast_record(run_forecast(spec, h, panel=panel), created_at=now))
            log.info("%s: %d forecasts", key, len(HORIZONS))
        except Exception as exc:  # keep going; report at the end
            errors.append({"asset": key, "error": f"{type(exc).__name__}: {exc}"[:300]})
            log.error("%s failed: %s", key, exc)

    existing = load_ledger(store)
    added = record_forecasts(store, records, existing=existing)
    ledger = existing + [r for r in records if r["id"] not in {e["id"] for e in existing}]
    scored = score(ledger, histories)
    summary = summarize(scored)
    store.write_text(TRACK_RECORD, json.dumps({
        "updated_at": now.isoformat(timespec="seconds"),
        "ledger_size": len(ledger), "added_today": added, "pending": pending_count(scored),
        "summary": summary, "errors": errors,
    }, indent=2, default=str), message=f"track record {now:%Y-%m-%d}")
    log.info("added %d new forecasts; ledger %d; matured %d; errors %d",
             added, len(ledger), len(ledger) - pending_count(scored), len(errors))
    return 1 if len(errors) > len(PILOT_ASSETS) // 2 else 0


if __name__ == "__main__":
    sys.exit(main())
