"""Tests for market_metrics.py: crumb-free market cap, P/E, EV/EBITDA and beta (offline)."""

import calendar
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import market_metrics as mm  # noqa: E402


def _series(typ, points, cur="USD"):
    return {"meta": {"type": [typ]},
            typ: [{"asOfDate": d, "currencyCode": cur, "reportedValue": {"raw": v}} for d, v in points]}


def _reply(cur="USD", net_income=200e9):
    return {"timeseries": {"result": [
        _series("quarterlyOrdinarySharesNumber", [("2026-06-30", 12.4e9), ("2026-09-30", 12.0e9)], cur),
        _series("trailingNetIncome", [("2026-09-30", net_income)], cur),
        _series("quarterlyTotalDebt", [("2026-09-30", 100e9)], cur),
        _series("quarterlyCashCashEquivalentsAndShortTermInvestments", [("2026-09-30", 300e9)], cur),
        _series("quarterlyNormalizedEBITDA",
                [("2025-12-31", 40e9), ("2026-03-31", 45e9), ("2026-06-30", 50e9), ("2026-09-30", 55e9)], cur),
        {"meta": {"type": ["trailingEBITDA"]}},  # type with no data
    ]}}


def test_metrics_from_reported_financials():
    m = mm.compute_metrics(250.0, "USD", mm.parse_timeseries(_reply()))
    assert m["market_cap"] == 250.0 * 12.0e9          # newest share count
    assert m["pe_ratio"] == round(3e12 / 200e9, 2)
    assert m["ev_ebitda"] == round((3e12 + 100e9 - 300e9) / 190e9, 2)


def test_loss_makers_get_no_pe():
    m = mm.compute_metrics(250.0, "USD", mm.parse_timeseries(_reply(net_income=-5e9)))
    assert "pe_ratio" not in m and "market_cap" in m


def test_foreign_currency_statements_compute_nothing():
    # An ADR priced in USD with statements in TWD: price x shares would be wrong.
    assert mm.compute_metrics(350.0, "USD", mm.parse_timeseries(_reply(cur="TWD"))) == {}


def test_missing_inputs():
    assert mm.compute_metrics(None, "USD", mm.parse_timeseries(_reply())) == {}
    assert mm.compute_metrics(100.0, "USD", {}) == {}
    assert mm.parse_timeseries({}) == {}


def _chart(closes, start_year=2022):
    ts = []
    for i in range(len(closes)):
        y, mth = start_year + i // 12, i % 12 + 1
        ts.append(calendar.timegm((y, mth, 1, 0, 0, 0)))
    return {"chart": {"result": [{"timestamp": ts,
                                  "indicators": {"quote": [{"close": closes}],
                                                 "adjclose": [{"adjclose": closes}]}}]}}


def test_beta_of_a_leveraged_copy_is_its_leverage():
    bench, stock = [100.0], [100.0]
    rets = [0.03, -0.02, 0.01, 0.04, -0.03, 0.02] * 8
    for r in rets:
        bench.append(bench[-1] * (1 + r))
        stock.append(stock[-1] * (1 + 2 * r))
    assert mm.compute_beta(_chart(stock), _chart(bench)) == 2.0


def test_beta_needs_enough_history():
    short = [100.0 + i for i in range(10)]
    assert mm.compute_beta(_chart(short), _chart(short)) is None
    assert mm.compute_beta({}, _chart(short)) is None


def test_benchmark_for_indian_listings():
    assert mm.benchmark_for("RELIANCE.NS") == "^NSEI"
    assert mm.benchmark_for("tcs.bo") == "^NSEI"
    assert mm.benchmark_for("GOOG") == "^GSPC"


def test_fetch_metrics_never_raises():
    def boom(url):
        raise OSError("429")
    assert mm.fetch_metrics("GOOG", 100.0, "USD", boom) == {}
