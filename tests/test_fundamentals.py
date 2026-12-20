"""Tests for fundamentals.py: scores, DCF maths and verdict clean-up (offline)."""

import json
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import fundamentals as fund  # noqa: E402

STRONG = dict(sector="Technology", currency="USD", financial_currency="USD", price=100.0,
              market_cap=1e12, shares=1e10, revenue=2e11, revenue_growth=0.12, profit_margin=0.30,
              roe=0.35, fcf=6e10, ebitda=9e10, total_debt=5e10, total_cash=6e10,
              debt_to_equity=0.3, current_ratio=2.1, beta=0.9)
WEAK = dict(sector="Industrials", currency="USD", financial_currency="USD", price=50.0,
            market_cap=5e10, shares=1e9, revenue=6e10, revenue_growth=-0.03, profit_margin=-0.08,
            roe=-0.1, fcf=-4e9, ebitda=2e9, total_debt=5e10, total_cash=5e9,
            debt_to_equity=3.5, current_ratio=0.9, beta=1.6)


def test_scores_separate_strong_and_weak_companies():
    hs, hw = fund.financial_health_score(STRONG)[0], fund.financial_health_score(WEAK)[0]
    rs, rw = fund.risk_score(STRONG)[0], fund.risk_score(WEAK)[0]
    assert hs >= 8 and hw <= 3
    assert rs <= 3 and rw >= 8
    for s in (hs, hw, rs, rw):
        assert 1 <= s <= 10


def test_scores_explain_their_inputs_and_need_enough_data():
    score, why = fund.financial_health_score(STRONG)
    assert any("ROE" in w for w in why) and any("EBITDA" in w for w in why)
    assert fund.financial_health_score({"roe": 0.2}) == (None, [])
    assert fund.risk_score({"beta": 1.0}) == (None, [])


def test_negative_equity_counts_as_risk():
    f = dict(STRONG, debt_to_equity=None, book_value=-5.0)
    _, why = fund.risk_score(f)
    assert "negative equity" in why


def test_banks_skip_cash_flow_measures():
    bank = dict(STRONG, sector="Financial Services", fcf=-9e10, current_ratio=None, ebitda=None)
    score, why = fund.financial_health_score(bank)
    assert score is not None and not any("FCF" in w for w in why)
    d = fund.dcf_inputs(bank)
    assert "fcf_base" not in d and "banks" in d["dcf_note"]


def test_dcf_inputs_from_fundamentals():
    d = fund.dcf_inputs(STRONG)
    assert d["fcf_base"] == pytest.approx(60_000)  # millions
    assert fund.WACC_BOUNDS[0] <= d["wacc"] <= fund.WACC_BOUNDS[1]
    assert d["growth_rate"] < d["wacc"] - 0.02
    assert d["near_growth"] == pytest.approx(0.12)
    assert d["net_debt_m"] == pytest.approx(-10_000)
    assert d["shares_m"] == pytest.approx(10_000)
    neg = fund.dcf_inputs(WEAK)
    assert "fcf_base" not in neg and "negative" in neg["dcf_note"]


def test_no_per_share_value_when_currencies_differ():
    adr = dict(STRONG, financial_currency="TWD")
    assert "shares_m" not in fund.dcf_inputs(adr)


def test_simulate_dcf_matches_single_stage_formula():
    fcf, w, g, n = 1000.0, 0.09, 0.03, 5
    pv, vals = fund.simulate_dcf(fcf, w, g, n)
    expected = sum(fcf * (1 + g) ** i / (1 + w) ** i for i in range(1, n + 1))
    expected += fcf * (1 + g) ** n * (1 + g) / (w - g) / (1 + w) ** n
    assert pv == pytest.approx(expected)
    assert len(vals) == n


def test_simulate_dcf_growth_fades_to_terminal():
    _, flat = fund.simulate_dcf(1000.0, 0.09, 0.03, 10)
    _, fast = fund.simulate_dcf(1000.0, 0.09, 0.03, 10, g1=0.15)
    assert fast[0] > flat[0] and sum(fast) > sum(flat)
    assert fund.simulate_dcf(1000.0, 0.03, 0.05, 5)[0] == pytest.approx(sum(fund.simulate_dcf(1000.0, 0.03, 0.05, 5)[1]))


def test_per_share_value():
    assert fund.per_share_value(10_000, 2_000, 100) == pytest.approx(80)
    assert fund.per_share_value(10_000, None, 100) == pytest.approx(100)
    assert fund.per_share_value(10_000, 0, None) is None


@pytest.mark.parametrize("text", [
    "Buy – target price $520, reflecting a 15% upside driven by AI cloud growth.",
    "STRONG BUY — Microsoft leads enterprise AI with expanding margins and a broad product suite.",
    "Hold: valuation fair. We set a price target of $120 with 10% upside.",
    "SELL — Intel's turnaround needs flawless execution and cash burn leaves no margin of safety.",
    "Rating: Outperform. Shares could reach our fair value of $90 as margins recover over two years.",
])
def test_neutral_take_removes_ratings_and_targets(text):
    out = fund.neutral_take(text)
    low = out.lower()
    for banned in ("buy", "sell", "price target", "target price", "upside", "outperform", "$"):
        assert banned not in low, (banned, out)
    assert out[0].isupper()


def test_neutral_take_keeps_neutral_text():
    text = "Cloud growth must keep outpacing the rise in AI capital spending for margins to hold."
    assert fund.neutral_take(text) == text


def test_apply_to_brief_overrides_measurable_fields():
    brief = {"analyst_verdict": "BUY — great company with a long runway for growth ahead of it.",
             "competitive_scores": {"innovation": 8, "market_position": 9, "financial_health": 8, "risk_profile": 5},
             "fcf_base": 5000, "wacc": 0.08, "growth_rate": 0.03}
    out = fund.apply_to_brief(brief, WEAK)
    assert out["competitive_scores"]["innovation"] == 8  # AI estimate kept
    assert out["competitive_scores"]["financial_health"] <= 3
    assert out["competitive_scores"]["risk_profile"] >= 8
    assert out["score_basis"]["risk_profile"]
    assert out["fcf_base"] == 5000 and out["dcf_note"]  # negative FCF: AI value kept, flagged
    assert not out["analyst_verdict"].lower().startswith("buy")
    assert fund.apply_to_brief(brief, {})["competitive_scores"] == brief["competitive_scores"]


def test_context_block_lists_reported_numbers():
    block = fund.context_block(STRONG)
    assert "Free cash flow" in block and "USD 60.00B" in block and "35.0%" in block
    assert fund.context_block({}) == ""


def test_demo_dataset_has_no_ratings_and_varied_scores():
    with open(os.path.join(ROOT, "demo_profiles.json")) as fh:
        demo = json.load(fh)
    combos = set()
    for ticker, b in demo.items():
        assert fund.neutral_take(b["analyst_verdict"]) == b["analyst_verdict"], ticker
        s = b["competitive_scores"]
        combos.add((s["financial_health"], s["risk_profile"]))
    assert len(combos) >= 15
