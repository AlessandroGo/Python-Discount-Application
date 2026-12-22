"""Tests for the bundled market research and the cost-of-waiting helpers."""

from __future__ import annotations

from dataclasses import replace
from datetime import timedelta

import pytest

from pc_loan_discount.calculator import (
    analyze_pc_loan,
    buy_now_advantage,
    is_close_call,
    waiting_cost_curve,
)
from pc_loan_discount.models import (
    DEFAULT_COMPONENTS,
    MARKET_OUTLOOK_DATE,
    MARKET_OUTLOOK_STALE_DAYS,
    MARKET_PRESETS,
    MARKET_SIGNALS,
    AnalysisInputs,
    ComponentItem,
    ImportTaxConfig,
    market_outlook_is_stale,
)

_INPUTS = AnalysisInputs(
    components=DEFAULT_COMPONENTS,
    loan_annual_rate_pct=15.5,
    term_months=12,
    discount_rate_pct=8.5,
)


def test_current_outlook_uses_the_sourced_estimates() -> None:
    estimates = sorted(signal.estimate_pct for signal in MARKET_SIGNALS)
    assert sorted(item.annual_trend_pct for item in MARKET_PRESETS[0].components) == estimates
    assert all(signal.source_url.startswith("https://") for signal in MARKET_SIGNALS)


def test_market_outlook_goes_stale_after_the_limit() -> None:
    limit = MARKET_OUTLOOK_DATE + timedelta(days=MARKET_OUTLOOK_STALE_DAYS)
    assert not market_outlook_is_stale(limit)
    assert market_outlook_is_stale(limit + timedelta(days=1))


def test_waiting_curve_matches_the_verdict() -> None:
    inputs = replace(_INPUTS, wait_months=9, monthly_early_use_value=300.0)
    result = analyze_pc_loan(inputs)
    curve = waiting_cost_curve(inputs, 24)

    assert len(curve) == 25
    assert curve[0] == pytest.approx(result.pc_price_today)
    assert curve[9] - result.pv_loan_option == pytest.approx(result.net_total_advantage)


def test_part_advantages_add_up_to_the_build_without_shipping() -> None:
    inputs = replace(_INPUTS, import_tax=ImportTaxConfig(shipping_and_clearance_fee=0.0))
    result = analyze_pc_loan(inputs)
    parts = [buy_now_advantage(result, proj) for proj in result.component_projections]
    assert sum(parts) == pytest.approx(result.net_financial_advantage)


def test_falling_part_is_cheaper_later_even_when_the_build_is_not() -> None:
    inputs = replace(
        _INPUTS,
        components=(ComponentItem("GPU", 20000.0, 30.0), ComponentItem("SSD", 5000.0, -12.0)),
    )
    result = analyze_pc_loan(inputs)
    gpu, ssd = (buy_now_advantage(result, proj) for proj in result.component_projections)
    assert result.worth_it
    assert gpu > 0.0 > ssd


def test_close_call_only_covers_small_gaps() -> None:
    result = analyze_pc_loan(_INPUTS)
    price = result.pc_price_today
    assert is_close_call(replace(result, net_total_advantage=-0.009 * price))
    assert not is_close_call(replace(result, net_total_advantage=0.011 * price))
