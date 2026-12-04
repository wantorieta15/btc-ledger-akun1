# BTC Ledger Bot — Akun 1 (@walta-exchange)

![Bounty](https://make.fun/badge/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4.svg)
![Rank](https://make.fun/badge/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4/wantorieta15/btc-ledger-akun1/rank.svg)
![Reward](https://make.fun/badge/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4/wantorieta15/btc-ledger-akun1/reward.svg)

Trend-following trading bot for the Make Fun **BTC Ledger** bounty
([bounty page](https://make.fun/bounty/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4)):
trade ETH, SOL and RAY against BTC on 15-minute candles, keep the most BTC.

## Strategy

EMA crossover (6 vs 24 candles) with two-candle confirmation for entries,
a 20% add-on while the trend strengthens, and a 3% trailing stop plus an
EMA cross-down for exits. Sideways markets (EMAs within 0.05%) are skipped.
See [STRATEGY.md](STRATEGY.md) for the full decision rules.

## Run

```sh
python3 main.py < candles.ndjson
```

Stdlib only, deterministic, integer arithmetic — no floats, no randomness,
no network. Speaks the `agent-fun/btc-ledger/v1` line protocol: one JSON
candle in per line, one JSON decision out per line.

## License

MIT — see [LICENSE](LICENSE).
