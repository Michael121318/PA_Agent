"""Unit tests for trade metric compatibility helpers under strict2."""
from __future__ import annotations

from pa_agent.util.trade_metrics import (
    adjust_decision_stop_for_tp1_rr_cap,
    compute_risk_reward,
    format_estimated_win_rate,
    format_estimated_win_rate_reasoning,
    is_long_direction,
    max_risk_reward_ratio,
    min_risk_reward_ratio,
    validate_order_trade_metrics,
    widen_stop_for_tp1_rr_cap,
)


def test_is_long_direction():
    assert is_long_direction("做多") is True
    assert is_long_direction("做空") is False


def test_compute_risk_reward_short():
    rr = compute_risk_reward(4541, 4510, 4553, "做空")
    assert rr is not None
    assert rr["risk"] == 12
    assert rr["reward"] == 31


def test_rr_floor_is_two_and_there_is_no_upper_cap():
    for stance in ("conservative", "balanced", "aggressive", "extreme_aggressive", None):
        assert min_risk_reward_ratio(stance) == 2.0
    assert max_risk_reward_ratio() is None


def test_legacy_stop_widening_helpers_never_change_structural_stop():
    decision = {
        "order_type": "限价单",
        "order_direction": "做多",
        "entry_price": 100.0,
        "take_profit_price": 110.0,
        "stop_loss_price": 99.0,
    }
    assert widen_stop_for_tp1_rr_cap(100, 110, 99, "做多", tick=0.01) is None
    assert adjust_decision_stop_for_tp1_rr_cap(decision, tick=0.01) is False
    assert decision["stop_loss_price"] == 99.0


def test_legacy_metrics_do_not_require_ai_estimated_win_rate():
    plan = {
        "order_type": "限价单",
        "order_direction": "做多",
        "entry_price": 100,
        "stop_loss_price": 98,
        "take_profit_price": 105,
        "take_profit_price_2": 106,
        "estimated_win_rate": None,
    }
    assert validate_order_trade_metrics(plan) == []


def test_legacy_metrics_reject_gross_rr_below_two():
    plan = {
        "order_type": "限价单",
        "order_direction": "做多",
        "entry_price": 100,
        "stop_loss_price": 98,
        "take_profit_price": 103,
        "take_profit_price_2": 104,
    }
    errors = validate_order_trade_metrics(plan)
    assert errors
    assert "below" in errors[0]


def test_format_estimated_win_rate_is_display_only():
    decision = {
        "estimated_win_rate": 47,
        "estimated_win_rate_reasoning": "宽通道顺势，模型估算47%",
    }
    assert format_estimated_win_rate(decision) == "47%"
    assert "47" in format_estimated_win_rate_reasoning(decision)
