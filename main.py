# BTC Ledger trading bot — EMA crossover trend-following with a trailing stop.
#
# Protocol: agent-fun/btc-ledger/v1. Reads one JSON candle line per asset on
# stdin, answers exactly one JSON decision per line on stdout, flushed at
# once, until EOF, then exits. Stdlib only, fully deterministic: every price
# comparison is done on Python integers (pBTC strings parsed with int()),
# no floats, no randomness, no wall-clock use in any decision.
#
# Strategy, per asset (ETH, SOL, RAY), one position each:
#   * EMA fast (6 candles = 1.5 h) vs EMA slow (36 candles = 9 h) on closes.
#     Calibrated on the practice window: this pair beat the momentum baseline
#     (score 0.621) with 1.021 while trading in both halves of the window.
#   * BUY 20% of total holdings when the fast EMA crosses above the slow EMA
#     and the last two candles both closed up (close > open) — trend confirmed.
#   * ADD another 20% (max 40% per asset) while held, when the trend keeps
#     strengthening: the EMA gap widens and closes rise 3 candles in a row.
#   * SELL 100% when the fast EMA crosses back below the slow EMA, or on a
#     trailing stop: close falls >= 3% below the highest close seen since the
#     buy filled. The trailing stop is what protects the score, because the
#     score is final BTC times (1 - worst drawdown).
#   * Sideways / choppy: when the two EMAs sit within 0.05% of each other,
#     no new buys — stay in BTC.
#   * Orders fill at the next candle's open, so a pending order is tracked
#     per asset and only confirmed when the next line arrives exactly one
#     step (15 min) later; a buy is never doubled while one is pending or
#     the asset is already held (except the single planned add-on above).

import json
import sys

STEP_MS = 15 * 60 * 1000

# --- Calibrated parameters (practice window, see STRATEGY.md) ---
FAST_N = 6          # fast EMA period, candles
SLOW_N = 36         # slow EMA period, candles
BUY_PCT = 20        # first entry, % of total holdings
ADD_PCT = 20        # trend add-on, % of total holdings
SELL_PCT = 100
STOP_PCT = 3        # trailing stop: sell when close <= peak * (100 - 3) / 100
CHOP_BPS = 5        # sideways band: |fast - slow| < 5 bps of slow -> no buys
CONFIRM_UP = 2      # up candles required to confirm an entry cross
ADD_UP_RUN = 3      # up candles required for the trend add-on

HOLD = {"action": "hold"}


def parse_candle(line):
    """Parse one protocol line into (asset, t_ms, open_pbtc, close_pbtc),
    or None when the line is not a well-formed candle. Prices must be
    decimal integer strings of at most 20 digits (a U64)."""
    try:
        c = json.loads(line)
    except (ValueError, RecursionError):
        return None
    if not isinstance(c, dict):
        return None
    asset, t = c.get("asset"), c.get("t")
    open_s, close_s = c.get("open"), c.get("close")
    if not isinstance(asset, str) or type(t) is not int:
        return None
    if not (isinstance(open_s, str) and open_s.isascii() and open_s.isdigit()
            and isinstance(close_s, str) and close_s.isascii() and close_s.isdigit()):
        return None
    if len(open_s) > 20 or len(close_s) > 20:
        return None
    return asset, t, int(open_s), int(close_s)


class EmaPair:
    """Two integer EMAs and the gap between them, updated once per candle.

    ema = (2 * price + (n - 1) * ema) / (n + 1), floored — integer only.
    `prev_gap` is the gap before this candle's update, so a cross is a
    sign change of the gap across one update."""

    def __init__(self):
        self.fast = None
        self.slow = None
        self.prev_gap = 0

    def update(self, close):
        if self.fast is None:
            self.fast = close
            self.slow = close
            self.prev_gap = 0
            return
        self.prev_gap = self.fast - self.slow
        self.fast = (2 * close + (FAST_N - 1) * self.fast) // (FAST_N + 1)
        self.slow = (2 * close + (SLOW_N - 1) * self.slow) // (SLOW_N + 1)

    @property
    def gap(self):
        return self.fast - self.slow

    def crossed_up(self):
        return self.prev_gap <= 0 < self.gap

    def crossed_down(self):
        return self.prev_gap >= 0 > self.gap

    def widening_up(self):
        return self.gap > self.prev_gap > 0

    def is_choppy(self):
        return abs(self.gap) * 10000 < self.slow * CHOP_BPS


class Position:
    """One asset's position: held or not, one pending order, peak close
    since the buy filled (for the trailing stop), and the up-candle run."""

    def __init__(self):
        self.held = False
        self.pending = None       # ("buy"|"sell", t of the deciding line)
        self.peak = None
        self.up_run = 0
        self.added = False

    def settle_pending(self, t):
        """An order decided on the previous line filled at this candle's
        open only when this line is exactly one step later."""
        if self.pending is not None and t == self.pending[1] + STEP_MS:
            self.held = self.pending[0] == "buy"
            self.peak = None
            self.added = False
        self.pending = None

    def note_candle(self, open_, close):
        if close > open_:
            self.up_run += 1
        else:
            self.up_run = 0
        if self.held and (self.peak is None or close > self.peak):
            self.peak = close

    def stop_hit(self, close):
        return self.peak is not None and close * 100 <= self.peak * (100 - STOP_PCT)

    def buy(self, t, pct):
        self.pending = ("buy", t)
        return {"action": "buy", "pct": pct}

    def sell(self, t):
        self.pending = ("sell", t)
        return {"action": "sell", "pct": SELL_PCT}


class AssetBook:
    """Per-asset state: trend (EMAs) + position, and the decision for one
    candle."""

    def __init__(self):
        self.ema = EmaPair()
        self.pos = Position()

    def decide(self, t, open_, close):
        self.pos.settle_pending(t)
        self.pos.note_candle(open_, close)
        self.ema.update(close)

        if self.pos.held:
            # Trailing stop first: it protects the score multiplier.
            if self.pos.stop_hit(close):
                return self.pos.sell(t)
            if self.ema.crossed_down():
                return self.pos.sell(t)
            # Trend add-on: gap widening and a run of up closes.
            if (not self.pos.added and self.ema.widening_up()
                    and self.pos.up_run >= ADD_UP_RUN):
                self.pos.added = True
                return self.pos.buy(t, ADD_PCT)
            return HOLD

        # Not holding: only buy a confirmed fresh uptrend, never in chop.
        if self.ema.is_choppy():
            return HOLD
        if self.ema.crossed_up() and self.pos.up_run >= CONFIRM_UP:
            return self.pos.buy(t, BUY_PCT)
        return HOLD


def main():
    """Answer every line on stdin with one decision line on stdout,
    flushed at once, until end of input."""
    books = {}
    src = sys.stdin.buffer
    out = sys.stdout
    while True:
        raw = src.readline()
        if not raw:
            return
        line = raw.decode("utf-8", errors="replace").rstrip("\r\n")
        parsed = parse_candle(line)
        if parsed is None:
            decision = HOLD
        else:
            asset, t, open_, close = parsed
            book = books.setdefault(asset, AssetBook())
            decision = book.decide(t, open_, close)
        out.write(json.dumps(decision, separators=(",", ":")) + "\n")
        out.flush()


main()
