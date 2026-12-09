"""Tests for the independent deterministic BTC/ETH risk engine."""
from __future__ import annotations

import copy

import pytest

from pa_agent.util.risk_engine import (
    MIN_NET_RISK_REWARD,
    RiskCostModel,
    calculate_net_risk_reward,
    calculate_position_size,
    evaluate_trade_plan,
)


COSTS = RiskCostModel(
    fee_rate_per_side=0.0005,
    slippage_rate_per_side=0.0002,
    funding_rate_buffer=0.0001,
)


def _plan(direction="做多", entry=100.0, stop=98.0, target=106.0):
    return {
        "order_type": "限价单",
        "order_direction": direction,
        "entry_price": entry,
        "stop_loss_price": stop,
        "take_profit_price": target,
    }


def test_strict2_is_the_default_floor():
    assert MIN_NET_RISK_REWARD == 2.0


def test_net_rr_accounts_for_both_sides_costs_and_funding():
    metrics = calculate_net_risk_reward(
        entry=100, stop_loss=98, take_profit=106, direction="做多", costs=COSTS
    )
    assert metrics is not None
    assert metrics["net_risk"] > metrics["gross_risk"]
    assert metrics["net_reward"] < metrics["gross_reward"]
    assert metrics["net_ratio"] < metrics["gross_reward"] / metrics["gross_risk"]


def test_missing_cost_assumptions_fail_closed():
    result = evaluate_trade_plan(
        _plan(), symbol="BTCUSDT", costs=RiskCostModel()
    )
    assert result["approved"] is False
    assert result["metrics"] is None
    assert any("missing fee_rate_per_side" in item for item in result["errors"])


def test_caller_cannot_lower_floor_below_two_r():
    result = evaluate_trade_plan(
        _plan(target=110.0), symbol="BTCUSDT", costs=COSTS, min_net_rr=1.0
    )
    assert result["approved"] is False
    assert any("cannot be lower" in item for item in result["errors"])


def test_only_btc_and_eth_usdt_are_supported():
    result = evaluate_trade_plan(
        _plan(), symbol="SOLUSDT", costs=COSTS
    )
    assert result["approved"] is False
    assert any("only supports BTCUSDT and ETHUSDT" in item for item in result["errors"])


@pytest.mark.parametrize("symbol", ["BTCUSDT", "BTC/USDT", "BINANCE:BTCUSDT.P", "BINANCE:BTC/USDT:USDT"])
def test_binance_perpetual_symbol_aliases_are_normalized(symbol):
    result = evaluate_trade_plan(
        _plan(target=108.0), symbol=symbol, costs=COSTS
    )
    assert result["approved"] is True


def test_net_rr_below_two_is_rejected():
    result = evaluate_trade_plan(
        _plan(target=102.1), symbol="BTCUSDT", costs=COSTS
    )
    assert result["approved"] is False
    assert result["metrics"] is not None
    assert result["metrics"]["net_ratio"] < 2.0


def test_net_rr_at_or_above_two_can_pass():
    result = evaluate_trade_plan(
        _plan(target=108.0), symbol="ETHUSDT", costs=COSTS
    )
    assert result["approved"] is True
    assert result["metrics"]["net_ratio"] >= 2.0


def test_invalid_geometry_is_rejected_for_long_and_short():
    assert calculate_net_risk_reward(
        entry=100, stop_loss=101, take_profit=110, direction="做多", costs=COSTS
    ) is None
    assert calculate_net_risk_reward(
        entry=100, stop_loss=99, take_profit=90, direction="做空", costs=COSTS
    ) is None


def test_uncalibrated_model_win_rate_is_not_a_risk_gate():
    plan = _plan(target=108.0)
    plan["estimated_win_rate"] = 1
    result = evaluate_trade_plan(plan, symbol="BTCUSDT", costs=COSTS)
    assert result["approved"] is True


def test_short_plan_uses_correct_net_geometry():
    result = evaluate_trade_plan(
        _plan(direction="做空", entry=100.0, stop=102.0, target=92.0),
        symbol="ETHUSDT",
        costs=COSTS,
    )
    assert result["approved"] is True
    assert result["metrics"]["net_ratio"] >= 2.0


def test_model_decision_is_never_mutated():
    plan = _plan()
    before = copy.deepcopy(plan)
    evaluate_trade_plan(plan, symbol="BTCUSDT", costs=COSTS)
    assert plan == before


def test_position_size_is_bounded_by_risk_budget():
    sized = calculate_position_size(
        account_equity=1000,
        risk_fraction=0.01,
        entry=100,
        stop_loss=98,
        costs=COSTS,
    )
    assert sized is not None
    assert sized["estimated_loss_at_stop"] == pytest.approx(10.0)
    assert sized["quantity"] > 0
