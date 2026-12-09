# BTC/ETH strict2 risk engine

This phase adds a deterministic risk gate shared by the primary and lite AI
contracts. The model proposes prices; application code alone decides whether
a plan passes.

## Hard rules

- Only `BTCUSDT` and `ETHUSDT` plans are accepted by this risk profile.
- TP1 net reward-to-risk must be at least `2.0:1`.
- The gate never widens or relocates the structural stop-loss.
- Missing TP1 is not invented or extended locally.
- An AI-provided `estimated_win_rate` is display-only and is not treated as a
  calibrated probability or a trade-approval input.
- Primary and lite model responses use the same gate.
- Missing or invalid fee, slippage, or funding assumptions reject the plan.

## Cost assumptions

Add the following block to the local `config/settings.json` only after
confirming the values from the Binance account fee tier and the paper execution
assumptions:

```json
{
  "risk": {
    "min_net_rr": 2.0,
    "fee_rate_per_side": null,
    "slippage_rate_per_side": null,
    "funding_rate_buffer": null
  }
}
```

Rates are decimal fractions, not percentages: `0.0005` means `0.05%`.

- `fee_rate_per_side`: taker/maker fee assumption applicable to the planned
  entry and exit. Until order type is simulated, use the conservative fee tier.
- `slippage_rate_per_side`: adverse slippage reserve per side.
- `funding_rate_buffer`: aggregate funding reserve over the expected holding
  horizon, not a single funding interval unless that is the intended horizon.

Null values intentionally fail closed. Do not set them to zero just to enable
trade approvals.

## Calculation

For one unit of the linear USDT contract, the engine calculates:

- gross risk = absolute entry-to-stop distance
- gross reward = absolute entry-to-TP1 distance
- entry and exit costs = notional × (fee rate + slippage rate) on both sides
- funding reserve = average entry/exit notional × funding buffer
- net risk = gross risk + entry cost + stop-exit cost + risk-side funding reserve
- net reward = gross reward - entry cost - TP-exit cost - reward-side funding reserve
- net RR = net reward / net risk

The gate rejects invalid geometry, non-positive net reward, unsupported
symbols, missing cost assumptions, and net RR below 2.0.

## Position sizing

`calculate_position_size()` is provided as the deterministic sizing primitive.
It sizes quantity from account equity, risk fraction, entry/stop distance, and
the same cost model. Account equity and per-trade risk fraction have not been
assumed or hard-coded; they must be supplied by the paper-account phase before
simulated order creation is enabled.
