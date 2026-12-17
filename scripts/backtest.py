"""Print a walk-forward backtest report from the command line.

Examples
--------
    python scripts/backtest.py                 # gold and silver, 1/5/10/20-day horizons
    python scripts/backtest.py gold --horizons 5 20
    python scripts/backtest.py nifty gold_inr   # Indian assets: nifty, sensex, banknifty, usdinr,
                                                #   gold_inr, silver_inr
    python scripts/backtest.py AAPL RELIANCE.NS # any Yahoo Finance ticker
"""

import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from forecasting import ASSETS, INDIA_ASSETS, equity_spec, load_asset, run_forecast  # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("assets", nargs="*", default=["gold", "silver"],
                    help="gold, silver, nifty, sensex, banknifty, usdinr, gold_inr, silver_inr, or Yahoo tickers")
    ap.add_argument("--horizons", nargs="+", type=int, default=[1, 5, 10, 20])
    args = ap.parse_args()

    header = (f"{'asset':10} {'h':>3} {'source':9} {'edge':5} {'MAE skill':>9} {'DM p':>6} {'earlier':>8} "
              f"{'hit':>6} {'up-rate':>7} {'cov80':>6} {'cov90':>6} {'P(up)':>6} {'last':>10} {'median':>10} "
              f"{'80% range':>23}")
    print(header)
    print("-" * len(header))
    for name in args.assets:
        spec = ASSETS.get(name.lower()) or INDIA_ASSETS.get(name.lower()) or equity_spec(name)
        panel = load_asset(spec)
        for h in args.horizons:
            r = run_forecast(spec, h, panel=panel)
            m, q = r.metrics, r.price_quantiles
            print(f"{spec.name[:10]:10} {h:>3} {r.source:9} {'YES' if r.has_edge else 'no':5} {m['mae_skill']:>+9.2%} "
                  f"{m['dm_p']:>6.3f} {m['stability_skill']:>+8.2%} {m['hit_model']:>6.1%} {m['up_rate']:>7.1%} "
                  f"{m['cov80_' + r.source]:>6.1%} {m['cov90_' + r.source]:>6.1%} {r.p_up:>6.1%} "
                  f"{r.last_price:>10.2f} {q[0.5]:>10.2f} {q[0.1]:>11.2f}-{q[0.9]:<11.2f}")
        print(f"  test window: {m['eval_start']:%Y-%m-%d} to {m['eval_end']:%Y-%m-%d}; earlier window: "
              f"{m['stability_start']:%Y-%m-%d} to {m['stability_end']:%Y-%m-%d}")


if __name__ == "__main__":
    main()
