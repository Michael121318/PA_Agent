"""Lite output must never synthesize or extend a target to meet an RR floor."""
import copy
import json

from pa_agent.ai.decision_display import ensure_min_rr
from pa_agent.ai.json_validator import JsonValidator, Ok
from pa_agent.ai.stage2_normalizer import normalize_stage2
from tests.integration.conftest import make_frame
from tests.unit.test_lite_contract import payload


def _plan(direction="做多", entry=4048.7, stop=4045.4, tp=4050.0, tp2=None):
    return {"order_type": "限价单", "order_direction": direction,
            "entry_price": entry, "stop_loss_price": stop,
            "take_profit_price": tp, "take_profit_price_2": tp2,
            "reasoning": "模型原文"}


def test_compatibility_display_helper_never_changes_target():
    d = _plan()
    before = copy.deepcopy(d)
    assert ensure_min_rr(d) is False
    assert d == before


def test_lite_sub_two_r_plan_is_rejected_not_rewritten():
    p = payload()
    p["decision"].update(order_type="限价单", order_direction="做多", entry_price=4048.7,
        stop_loss_price=4045.4, take_profit_price=4050.0, take_profit_price_2=4055.0)
    before = copy.deepcopy(p["decision"])
    result = JsonValidator().validate("stage2", json.dumps(p), lite_contract=True,
        kline_frame=make_frame())
    assert isinstance(result, Ok), result
    assert result.obj["decision"]["order_type"] == "不下单"
    assert result.obj["model_decision"]["take_profit_price"] == before["take_profit_price"]


def test_primary_sub_two_r_plan_is_rejected():
    p = payload()
    p["decision"].update(order_type="限价单", order_direction="做多", entry_price=4048.7,
        stop_loss_price=4045.4, take_profit_price=4050.0, take_profit_price_2=4055.0)
    out = normalize_stage2(copy.deepcopy(p), kline_frame=make_frame())
    assert out["decision"]["order_type"] == "不下单"


def test_no_order_is_not_rewritten():
    d = {"order_type": "不下单", "entry_price": None, "stop_loss_price": None,
         "take_profit_price": None}
    assert ensure_min_rr(d) is False
