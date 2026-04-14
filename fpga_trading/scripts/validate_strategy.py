#!/usr/bin/env python3
"""
validate_strategy.py – Software model of the FPGA mean-reversion trading engine.

Mirrors the RTL pipeline exactly:
  price_window    → deque of length HORIZON
  trend_detector  → delta thresholding
  position_manager → FLAT / LONG FSM

Usage
-----
  # Run built-in unit tests + synthetic backtest
  python3 validate_strategy.py

  # Backtest against a CSV file (one price per row, column header "price")
  # Prices should be in smallest currency unit (cents) or decimals are
  # multiplied by 100 automatically.
  python3 validate_strategy.py --csv prices.csv --horizon 64 \\
          --buy-threshold 100 --sell-threshold 100
"""

import argparse
import csv
import random
import sys
from collections import deque
from dataclasses import dataclass, field
from typing import List, Optional


# ---------------------------------------------------------------------------
# Data structures
# ---------------------------------------------------------------------------

@dataclass
class TradingConfig:
    horizon:        int = 64   # look-back window depth (ticks)
    buy_threshold:  int = 100  # price drop  (cents) that triggers BUY
    sell_threshold: int = 100  # price rise  (cents) that triggers SELL


@dataclass
class TradeRecord:
    tick:   int
    action: str              # 'BUY' or 'SELL'
    price:  int              # execution price in cents
    pnl:    Optional[int] = None   # realised P&L in cents (SELL trades only)


# ---------------------------------------------------------------------------
# FPGA model
# ---------------------------------------------------------------------------

class FPGATradingModel:
    """
    Cycle-accurate software model of trading_top.sv.

    Call feed(price) once per clock cycle where price_valid=1.
    Returns the order action ('BUY', 'SELL', or None) for that tick.
    """

    def __init__(self, cfg: TradingConfig):
        self.cfg          = cfg
        self._window      = deque(maxlen=cfg.horizon)
        self._position    = 'FLAT'   # 'FLAT' | 'LONG'
        self._entry_price = 0
        self.tick         = 0
        self.trades: List[TradeRecord] = []

    # -- Public properties ---------------------------------------------------

    @property
    def window_full(self) -> bool:
        return len(self._window) == self.cfg.horizon

    @property
    def position(self) -> str:
        return self._position

    @property
    def price_now(self) -> Optional[int]:
        return self._window[-1] if self._window else None

    @property
    def price_horizon(self) -> Optional[int]:
        return self._window[0] if self.window_full else None

    # -- Core tick -----------------------------------------------------------

    def feed(self, price: int) -> Optional[str]:
        """Advance the model by one price tick.  Returns order or None."""
        self._window.append(price)
        self.tick += 1

        if not self.window_full:
            return None

        delta = self._window[-1] - self._window[0]   # price_now − price_horizon

        # trend_detector logic
        buy_signal  = delta <= -self.cfg.buy_threshold
        sell_signal = delta >=  self.cfg.sell_threshold

        # position_manager FSM
        action = None
        if self._position == 'FLAT' and buy_signal and not sell_signal:
            self._position    = 'LONG'
            self._entry_price = price
            action = 'BUY'
            self.trades.append(TradeRecord(self.tick, 'BUY', price))

        elif self._position == 'LONG' and sell_signal:
            pnl = price - self._entry_price
            self._position = 'FLAT'
            action = 'SELL'
            self.trades.append(TradeRecord(self.tick, 'SELL', price, pnl))

        return action

    # -- Batch run -----------------------------------------------------------

    def run(self, prices: List[int]) -> List[TradeRecord]:
        for p in prices:
            self.feed(p)
        return self.trades

    # -- Summary stats -------------------------------------------------------

    def summary(self) -> dict:
        buys  = [t for t in self.trades if t.action == 'BUY']
        sells = [t for t in self.trades if t.action == 'SELL']
        pnls  = [t.pnl for t in sells if t.pnl is not None]
        return {
            'total_trades': len(self.trades),
            'buys':         len(buys),
            'sells':        len(sells),
            'total_pnl_c':  sum(pnls),
            'avg_pnl_c':    sum(pnls) / len(pnls) if pnls else 0.0,
            'win_rate':     sum(1 for p in pnls if p > 0) / len(pnls) if pnls else 0.0,
            'max_win_c':    max(pnls, default=0),
            'max_loss_c':   min(pnls, default=0),
        }


# ---------------------------------------------------------------------------
# Synthetic price generators
# ---------------------------------------------------------------------------

def gen_flat(n: int, price: int) -> List[int]:
    return [price] * n


def gen_step_down(n: int, high: int, low: int, horizon: int) -> List[int]:
    """HORIZON ticks high, then HORIZON ticks low, repeated."""
    prices = []
    while len(prices) < n:
        prices += [high] * horizon + [low] * horizon
    return prices[:n]


def gen_mean_reverting(n: int, mean: int, vol: float, seed: int = 42) -> List[int]:
    """Discrete Ornstein-Uhlenbeck (mean-reverting) price series."""
    rng = random.Random(seed)
    theta = 0.08   # reversion speed
    prices = [mean]
    for _ in range(n - 1):
        drift  = int(theta * (mean - prices[-1]))
        noise  = int(rng.gauss(0, vol))
        prices.append(max(1, prices[-1] + drift + noise))
    return prices


def gen_trending(n: int, start: int, trend: float, vol: float, seed: int = 0) -> List[int]:
    """Trending price with noise (should generate few trades for mean-reversion)."""
    rng = random.Random(seed)
    prices = [start]
    for _ in range(n - 1):
        prices.append(max(1, int(prices[-1] + trend + rng.gauss(0, vol))))
    return prices


# ---------------------------------------------------------------------------
# Unit tests (match RTL testbench scenarios)
# ---------------------------------------------------------------------------

def run_unit_tests():
    cfg = TradingConfig(horizon=8, buy_threshold=100, sell_threshold=100)
    passed = 0

    print("=" * 60)
    print("FPGA Trading Strategy – Unit Tests")
    print(f"  HORIZON={cfg.horizon}  BUY_THR={cfg.buy_threshold}c  "
          f"SELL_THR={cfg.sell_threshold}c")
    print("=" * 60)

    # ------------------------------------------------------------------ T1
    print("\nT1: Flat price → no signals")
    m = FPGATradingModel(cfg)
    for _ in range(cfg.horizon + 2):
        sig = m.feed(10000)
        assert sig is None, f"FAIL: unexpected signal '{sig}' on flat price"
    print("  PASS")
    passed += 1

    # ------------------------------------------------------------------ T2
    print("\nT2: Price drops 200c (> 100c threshold) → BUY")
    m = FPGATradingModel(cfg)
    for _ in range(cfg.horizon):
        m.feed(10200)   # fill window with high baseline
    sig = None
    for i in range(cfg.horizon):
        sig = m.feed(10000)
        if sig:
            break
    assert sig == 'BUY', f"FAIL: expected BUY, got {sig}"
    assert m.position == 'LONG', "FAIL: should be LONG after buy"
    print(f"  PASS – BUY at tick {m.tick}")
    passed += 1

    # ------------------------------------------------------------------ T3
    print("\nT3: Price rises 200c after BUY → SELL")
    for _ in range(cfg.horizon):
        m.feed(10000)   # reinforce low baseline
    sig = None
    for _ in range(cfg.horizon):
        sig = m.feed(10200)
        if sig:
            break
    assert sig == 'SELL', f"FAIL: expected SELL, got {sig}"
    assert m.position == 'FLAT', "FAIL: should be FLAT after sell"
    pnl = m.trades[-1].pnl
    print(f"  PASS – SELL at tick {m.tick}, P&L = {pnl:+d}c (${pnl/100:+.2f})")
    passed += 1

    # ------------------------------------------------------------------ T4
    print("\nT4: Move of 50c (< 100c threshold) → no new trade")
    trades_before = len(m.trades)
    for _ in range(cfg.horizon):
        m.feed(10200)   # new baseline
    for _ in range(cfg.horizon):
        m.feed(10150)   # only 50c drop – below threshold
    assert len(m.trades) == trades_before, \
        f"FAIL: unexpected trades triggered  (new={len(m.trades) - trades_before})"
    print("  PASS – threshold correctly suppressed small move")
    passed += 1

    # ------------------------------------------------------------------ T5
    print("\nT5: Alternating buy/sell over 3 cycles – buys == sells")
    m2 = FPGATradingModel(cfg)
    for _ in range(3):
        for _ in range(cfg.horizon):
            m2.feed(10200)
        for _ in range(cfg.horizon):
            m2.feed(10000)
        for _ in range(cfg.horizon):
            m2.feed(10000)
        for _ in range(cfg.horizon):
            m2.feed(10200)
    buys  = sum(1 for t in m2.trades if t.action == 'BUY')
    sells = sum(1 for t in m2.trades if t.action == 'SELL')
    assert buys == sells, f"FAIL: buys({buys}) != sells({sells})"
    assert buys >= 3,     f"FAIL: expected ≥3 cycles, got {buys}"
    print(f"  PASS – {buys} buy/sell cycles completed")
    passed += 1

    print(f"\n{'=' * 60}")
    print(f"  All {passed} unit tests PASSED")
    print(f"{'=' * 60}")


# ---------------------------------------------------------------------------
# Backtest helpers
# ---------------------------------------------------------------------------

def print_backtest(label: str, cfg: TradingConfig, prices: List[int]):
    m = FPGATradingModel(cfg)
    m.run(prices)
    s = m.summary()
    print(f"\n{label}")
    print(f"  Ticks       : {len(prices):,}")
    print(f"  Trades      : {s['total_trades']}  ({s['buys']} buys / {s['sells']} sells)")
    print(f"  Total P&L   : {s['total_pnl_c']:+,}c  (${s['total_pnl_c']/100:+.2f})")
    print(f"  Avg P&L     : {s['avg_pnl_c']:+.1f}c per trade")
    print(f"  Win rate    : {s['win_rate']:.1%}")
    print(f"  Best trade  : {s['max_win_c']:+d}c    Worst: {s['max_loss_c']:+d}c")


def run_backtests():
    print("\n" + "=" * 60)
    print("Backtests on synthetic price series")
    print("=" * 60)

    cfg = TradingConfig(horizon=64, buy_threshold=50, sell_threshold=50)

    print_backtest(
        "Mean-reverting (10 000 ticks, vol=30c, mean=10000c)",
        cfg,
        gen_mean_reverting(10_000, mean=10_000, vol=30),
    )

    print_backtest(
        "Trending up (10 000 ticks, trend=+2c/tick, vol=15c) – expect few trades",
        cfg,
        gen_trending(10_000, start=10_000, trend=2.0, vol=15),
    )

    print_backtest(
        "Step down/up (5 000 ticks, high=10200, low=10000, horizon=64)",
        cfg,
        gen_step_down(5_000, high=10200, low=10000, horizon=64),
    )


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser(description="FPGA Trading Strategy Validator")
    parser.add_argument("--csv",            help="CSV file with 'price' column")
    parser.add_argument("--horizon",        type=int, default=64)
    parser.add_argument("--buy-threshold",  type=int, default=100,
                        dest="buy_threshold")
    parser.add_argument("--sell-threshold", type=int, default=100,
                        dest="sell_threshold")
    parser.add_argument("--no-tests",       action="store_true",
                        help="Skip unit tests")
    args = parser.parse_args()

    if not args.no_tests:
        run_unit_tests()
        run_backtests()

    if args.csv:
        print(f"\nRunning on '{args.csv}' ...")
        cfg = TradingConfig(args.horizon, args.buy_threshold, args.sell_threshold)
        prices = []
        with open(args.csv, newline="") as fh:
            reader = csv.DictReader(fh)
            for row in reader:
                raw = float(row["price"])
                # Store as integer cents; if already integer, pass through
                prices.append(int(raw * 100) if raw < 10_000 else int(raw))
        print_backtest(f"CSV: {args.csv}", cfg, prices)


if __name__ == "__main__":
    main()
