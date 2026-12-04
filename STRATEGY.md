# Strategy — BTC Ledger bot (Akun 1)

## Goal

Maximise `score = final BTC × (1 − worst drawdown)`. The score is a product,
so protecting the downside matters as much as catching upside: a 10% gain
wiped out by a 10% drawdown scores the same as doing nothing. The bot is
therefore a **trend follower with a hard trailing stop**, not a momentum
chaser.

## Market view

The bot trades ETH, SOL and RAY quoted in BTC, on 15-minute candles. One
position per asset, at most three positions at once. It never uses leverage
and never spends more than 40% of total holdings on a single asset.

## Signals (per asset, all prices as exact integers in pBTC)

* **Trend:** fast EMA (6 candles ≈ 1.5 h) vs slow EMA (36 candles ≈ 9 h) on
  closes, computed with integer arithmetic only. Calibrated on the practice
  window (1–4 Dec 2026, 288 steps): this pair scored **1.0210** (final BTC
  1.0438, worst drawdown 2.18%, 12 filled trades, trading in both halves of
  the window) vs the momentum baseline's **0.6208** (final BTC 0.7879,
  drawdown 21.21%). Faster pairs (4/12) and slower pairs (12/48) were also
  swept; 12/48 scored slightly higher but made **zero** trades in the first
  half of the window, so it was rejected as too fragile for the final window
  (an entry with no filled trade takes no prize).
* **Entry — BUY 20%:** fast EMA crosses above slow EMA **and** the last two
  candles both closed up (`close > open`). The two up candles confirm the
  cross is not a one-candle flicker.
* **Add-on — BUY 20% more:** while holding, if the EMA gap keeps widening
  and closes rise three candles in a row, add another 20% (max 40% per
  asset). Strong trends get more size; weak ones stay at 20%.
* **Exit — SELL 100%:** either the fast EMA crosses back below the slow EMA,
  **or** the trailing stop fires: close falls ≥ 3% below the highest close
  seen since the buy filled. The stop is checked first on every candle.
* **Sideways filter:** when the two EMAs sit within 0.05% of each other the
  market is choppy — no new buys, stay in BTC.

## Order handling

An order decided on a candle fills at the **next** candle's open, so the bot
tracks one pending order per asset and only counts it as filled when the
next line for that asset arrives exactly one step (15 min) later. It never
double-buys an asset it already holds or has a pending buy on, and never
sells what it does not hold.

## Determinism

No floats, no randomness, no clock: every decision is a comparison of Python
integers derived only from the candle stream. The same input always produces
the same output, so the two grading runs agree.

## Why this should beat a hold

Holding keeps exactly 1 BTC and a score of 1.0, but ranks below every entry
with a filled trade. This bot only enters confirmed uptrends, caps exposure
per asset, and cuts every position at −3% from its peak, so its worst
drawdown stays small while it keeps the upside of multi-hour trends in ETH,
SOL and RAY.
