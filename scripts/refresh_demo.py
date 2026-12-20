"""Refresh the demo dataset's measurable fields from reported fundamentals.

Recomputes financial health and risk scores, DCF inputs (free cash flow, WACC,
growth, net debt, shares) and strips ratings and price targets from verdicts,
leaving the AI-written text and the innovation / market-position scores as they are.

    python scripts/refresh_demo.py            # rewrites demo_profiles.json
"""

import json
import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import fundamentals as fund  # noqa: E402

PATH = os.path.join(ROOT, "demo_profiles.json")


def main() -> None:
    with open(PATH) as fh:
        demo = json.load(fh)
    missing = []
    for i, (ticker, brief) in enumerate(demo.items(), 1):
        f = fund.fetch_fundamentals(ticker)
        if not f:
            missing.append(ticker)
        new = fund.apply_to_brief(brief, f)
        if f.get("financial_currency") and "fcf_base" in fund.dcf_inputs(f):
            new["currency"] = f["financial_currency"]
        demo[ticker] = new
        s = new["competitive_scores"]
        print(f"{i:>2} {ticker:12} health {s['financial_health']:>2} risk {s['risk_profile']:>2} "
              f"fcf {new['fcf_base']:>12,.0f} wacc {new['wacc']:.3f}")
        time.sleep(0.5)  # be gentle with Yahoo
    with open(PATH, "w") as fh:
        json.dump(demo, fh, indent=2, ensure_ascii=False)
        fh.write("\n")
    if missing:
        print("No fundamentals for:", ", ".join(missing))


if __name__ == "__main__":
    main()
