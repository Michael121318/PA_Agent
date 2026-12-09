"""Primary and lite AI contracts must share the strict deterministic risk gate."""
import json

from pa_agent.ai.json_validator import JsonValidator, Ok
from tests.integration.conftest import make_frame
from tests.unit.test_lite_contract import payload


def _trade_plan(*, target=4050.0, stop=4039.795, tp2=None):
    p = payload()
    p["decision"].update(
        order_type="限价单", order_direction="做多", entry_price=4043.17,
        stop_loss_price=stop, take_profit_price=target, take_profit_price_2=tp2,
        estimated_win_rate=None,
        reasoning="K1收盘价处于近期高位，等待回撤做多，结构止损，目标位由模型提出。",
    )
    return p


def test_lite_route_cannot_bypass_unconfigured_cost_model():
    result = JsonValidator().validate(
        "stage2", json.dumps(_trade_plan(tp2=4055.0)), lite_contract=True,
        kline_frame=make_frame(),
    )
    assert isinstance(result, Ok), result
    decision = result.obj["decision"]
    assert decision["order_type"] == "不下单"
    assert result.obj["decision_adjustments"][0]["check"] == "strict2_risk_engine"
    assert "missing fee_rate_per_side" in result.obj["decision_adjustments"][0]["reason"]


def test_primary_route_uses_the_same_fail_closed_gate():
    result = JsonValidator().validate(
        "stage2", json.dumps(_trade_plan(tp2=4055.0)),
        kline_frame=make_frame(),
    )
    assert isinstance(result, Ok), result
    assert result.obj["decision"]["order_type"] == "不下单"
    assert result.obj["decision_adjustments"][0]["check"] == "strict2_risk_engine"


def test_lite_missing_tp1_is_not_synthesized():
    p = _trade_plan(tp2=None)
    p["decision"]["take_profit_price"] = None
    result = JsonValidator().validate(
        "stage2", json.dumps(p), lite_contract=True, kline_frame=make_frame(),
    )
    assert isinstance(result, Ok), result
    assert result.obj["decision"]["order_type"] == "不下单"
    assert result.obj["decision"]["take_profit_price"] is None


def test_invalid_stop_geometry_is_rejected():
    p = _trade_plan(tp2=4055.0, stop=4044.0)
    result = JsonValidator().validate(
        "stage2", json.dumps(p), lite_contract=True, kline_frame=make_frame(),
    )
    assert isinstance(result, Ok), result
    assert result.obj["decision"]["order_type"] == "不下单"
