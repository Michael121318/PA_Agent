"""Deterministic risk engine for BTC/ETH paper trading.

The engine is intentionally independent of any LLM/provider. It evaluates a
proposed plan and never edits entry, stop, or target prices. A missing cost
assumption is a hard rejection: gross RR must not be mislabeled as net RR.
"""
from __future__ import annotations

from dataclasses import dataclass
import math
from typing import Any


MIN_NET_RISK_REWARD = 2.0
SUPPORTED_SYMBOLS = frozenset({"BTCUSDT", "ETHUSDT"})


@dataclass(frozen=True)
class RiskCostModel:
    """Per-side fractional costs, plus a round-trip funding reserve.

    Rates are decimal fractions (0.0005 = 0.05%). Values must come from the
    configured Binance account tier / execution assumptions. None means the
    cost model is not configured and the plan must not pass strict risk.
    """

    fee_rate_per_side: float | None = None
    slippage_rate_per_side: float | None = None
    funding_rate_buffer: float | None = None

    def validate(self) -> list[str]:
        errors: list[str] = []
        for name, value in (
            ("fee_rate_per_side", self.fee_rate_per_side),
            ("slippage_rate_per_side", self.slippage_rate_per_side),
            ("funding_rate_buffer", self.funding_rate_buffer),
        ):
            if value is None:
                errors.append(f"risk cost model is missing {name}; net RR cannot be verified")
                continue
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                errors.append(f"risk cost model {name} must be a finite non-negative number")
                continue
            if not math.isfinite(float(value)) or float(value) < 0 or float(value) >= 0.05:
                errors.append(f"risk cost model {name} must be in [0, 0.05)")
        return errors


def _positive_finite(value: Any) -> float | None:
    if isinstance(value, bool):
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) and number > 0 else None


def _direction_is_long(direction: Any) -> bool | None:
    value = str(direction or "").strip().lower()
    if value in {"做多", "多头", "long", "buy", "bull", "bullish"}:
        return True
    if value in {"做空", "空头", "short", "sell", "bear", "bearish"}:
        return False
    return None


def calculate_net_risk_reward(
    *,
    entry: Any,
    stop_loss: Any,
    take_profit: Any,
    direction: Any,
    costs: RiskCostModel,
) -> dict[str, float] | None:
    """Return net reward/risk after entry+exit fees, slippage and funding reserve.

    Costs are calculated on both entry and exit notionals. Funding reserve is
    applied to the average entry/exit notional for each outcome. This is a
    conservative planning estimate, not a prediction of actual funding.
    """
    if costs.validate():
        return None
    e = _positive_finite(entry)
    sl = _positive_finite(stop_loss)
    tp = _positive_finite(take_profit)
    is_long = _direction_is_long(direction)
    if e is None or sl is None or tp is None or is_long is None:
        return None

    if is_long:
        gross_risk, gross_reward = e - sl, tp - e
    else:
        gross_risk, gross_reward = sl - e, e - tp
    if gross_risk <= 0 or gross_reward <= 0:
        return None

    per_side = float(costs.fee_rate_per_side) + float(costs.slippage_rate_per_side)
    funding = float(costs.funding_rate_buffer)
    entry_cost = e * per_side
    stop_exit_cost = sl * per_side
    target_exit_cost = tp * per_side
    risk_funding = ((e + sl) / 2.0) * funding
    reward_funding = ((e + tp) / 2.0) * funding
    net_risk = gross_risk + entry_cost + stop_exit_cost + risk_funding
    net_reward = gross_reward - entry_cost - target_exit_cost - reward_funding
    if net_risk <= 0 or net_reward <= 0:
        return None
    return {
        "gross_risk": gross_risk,
        "gross_reward": gross_reward,
        "entry_cost": entry_cost,
        "stop_exit_cost": stop_exit_cost,
        "target_exit_cost": target_exit_cost,
        "risk_funding_reserve": risk_funding,
        "reward_funding_reserve": reward_funding,
        "net_risk": net_risk,
        "net_reward": net_reward,
        "net_ratio": net_reward / net_risk,
    }


def evaluate_trade_plan(
    decision: dict[str, Any],
    *,
    symbol: str,
    costs: RiskCostModel,
    min_net_rr: float = MIN_NET_RISK_REWARD,
) -> dict[str, Any]:
    """Evaluate a proposed BTC/ETH trade. Does not mutate the model decision."""
    errors = costs.validate()
    raw_symbol = str(symbol or "").upper().strip().replace(":USDT", "").replace(":USD", "")
    if ":" in raw_symbol:
        raw_symbol = raw_symbol.rsplit(":", 1)[-1]
    normalized_symbol = raw_symbol.replace("/", "").replace(" ", "")
    if normalized_symbol.endswith(".P"):
        normalized_symbol = normalized_symbol[:-2]
    if normalized_symbol not in SUPPORTED_SYMBOLS:
        errors.append("strict BTC/ETH risk engine only supports BTCUSDT and ETHUSDT")
    if (isinstance(min_net_rr, bool) or not isinstance(min_net_rr, (int, float))
            or not math.isfinite(float(min_net_rr))
            or float(min_net_rr) < MIN_NET_RISK_REWARD):
        errors.append(f"min_net_rr cannot be lower than the strict {MIN_NET_RISK_REWARD:.2f}:1 floor")
    if decision.get("order_type") not in {"限价单", "突破单", "市价单"}:
        return {"approved": False, "errors": errors, "metrics": None}
    if errors:
        return {"approved": False, "errors": errors, "metrics": None}

    metrics = calculate_net_risk_reward(
        entry=decision.get("entry_price"),
        stop_loss=decision.get("stop_loss_price"),
        take_profit=decision.get("take_profit_price"),
        direction=decision.get("order_direction"),
        costs=costs,
    )
    if metrics is None:
        return {
            "approved": False,
            "errors": ["entry/stop/TP geometry invalid or net reward is not positive"],
            "metrics": None,
        }
    if metrics["net_ratio"] + 1e-12 < float(min_net_rr):
        return {
            "approved": False,
            "errors": [
                f"net risk/reward {metrics['net_ratio']:.4f}:1 is below "
                f"the required {float(min_net_rr):.2f}:1"
            ],
            "metrics": metrics,
        }
    return {"approved": True, "errors": [], "metrics": metrics}


def calculate_position_size(
    *,
    account_equity: Any,
    risk_fraction: Any,
    entry: Any,
    stop_loss: Any,
    costs: RiskCostModel,
    contract_multiplier: Any = 1.0,
) -> dict[str, float] | None:
    """Size quantity from equity risk budget and stop distance incl. estimated costs."""
    if costs.validate():
        return None
    equity = _positive_finite(account_equity)
    fraction = _positive_finite(risk_fraction)
    e = _positive_finite(entry)
    sl = _positive_finite(stop_loss)
    multiplier = _positive_finite(contract_multiplier)
    if None in (equity, fraction, e, sl, multiplier) or fraction >= 1:
        return None
    distance = abs(e - sl)
    if distance <= 0:
        return None
    per_side = float(costs.fee_rate_per_side) + float(costs.slippage_rate_per_side)
    funding = float(costs.funding_rate_buffer)
    unit_risk = (
        distance
        + (e + sl) * per_side
        + ((e + sl) / 2.0) * funding
    ) * multiplier
    if unit_risk <= 0:
        return None
    risk_budget = equity * fraction
    quantity = risk_budget / unit_risk
    return {
        "risk_budget": risk_budget,
        "unit_risk": unit_risk,
        "quantity": quantity,
        "estimated_loss_at_stop": quantity * unit_risk,
    }


def cost_model_from_settings(settings: Any) -> RiskCostModel:
    """Build the strict cost model from Settings.risk; absent values fail closed."""
    cfg = getattr(settings, "risk", None)
    return RiskCostModel(
        fee_rate_per_side=getattr(cfg, "fee_rate_per_side", None),
        slippage_rate_per_side=getattr(cfg, "slippage_rate_per_side", None),
        funding_rate_buffer=getattr(cfg, "funding_rate_buffer", None),
    )
