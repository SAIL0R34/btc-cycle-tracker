"""Deterministic synthetic-market scenario fixtures for analytics edge cases.

Every generator is a pure function of its arguments: a fixed anchor timestamp
(no wall-clock reads) and a seeded ``numpy.random.Generator`` where randomness
is used at all. Same arguments in → byte-identical candles out. That
determinism is the contract: a fixture that changes between runs is worse
than no fixture.

All generators return ``list[OHLCV]`` with regular timestamps (the ``bars``
argument × the timeframe's spacing) and valid OHLC structure
(``high >= open, close >= low``), which is enforced by construction in
``_finish``.

Scenarios provided (the canonical regimes):

- ``uptrend`` / ``downtrend``   — clean directional trends
- ``choppy``                    — sideways / mean-reverting market
- ``volatility_expansion``      — quiet tape escalating into wild bars
- ``flash_crash``               — sharp discontiguous drop with partial recovery
- ``v_reversal``                — decline, bottom, sharp recovery (V shape)
- ``flat``                      — nearly flat market below any sane min_move_pct

Scenario shape helpers (``efficiency_ratio``, ``net_change_pct``,
``realized_vol_pct``, ``max_drawdown_pct``) are available so tests can assert
that each generator actually exhibits its regime.
"""

from __future__ import annotations

import math
from datetime import datetime, timedelta, timezone

import numpy as np

from btc_cycle_tracker.models import OHLCV

# Fixed anchor so no generator ever reads the wall clock.
ANCHOR = datetime(2024, 1, 1, tzinfo=timezone.utc)

TIMEFRAME_MINUTES = {
    "1m": 1,
    "3m": 3,
    "5m": 5,
    "15m": 15,
    "30m": 30,
    "1h": 60,
    "4h": 240,
    "1d": 1440,
    "1w": 10080,
}


def _timeline(bars: int, timeframe: str = "5m") -> list[datetime]:
    step = timedelta(minutes=TIMEFRAME_MINUTES.get(timeframe, 5))
    return [ANCHOR + i * step for i in range(bars)]


def _finish(
    ts: list[datetime],
    opens: list[float],
    closes: list[float],
    wick: float,
    volume: float | list[float],
) -> list[OHLCV]:
    """Assemble OHLCV from open/close paths, guaranteeing valid structure."""
    out: list[OHLCV] = []
    for i, (t, o, c) in enumerate(zip(ts, opens, closes)):
        high = max(o, c) + wick
        low = min(o, c) - wick
        vol = volume[i] if isinstance(volume, list) else volume
        out.append(
            OHLCV(
                timestamp=t,
                open=round(o, 6),
                high=round(high, 6),
                low=round(max(low, 0.000001), 6),
                close=round(c, 6),
                volume=float(vol),
            )
        )
    return out


# ── Shape metrics (compute from candles, mirror analytics conventions) ────


def net_change_pct(candles: list[OHLCV]) -> float:
    """Percent move from first open to last close."""
    if len(candles) < 2:
        return 0.0
    first = candles[0].open
    return (candles[-1].close - first) / first * 100


def efficiency_ratio(candles: list[OHLCV]) -> float:
    """Kaufman efficiency ratio of closes: |net move| / Σ|bar moves|."""
    if len(candles) < 2:
        return 0.0
    path = sum(
        abs(candles[i].close - candles[i - 1].close) for i in range(1, len(candles))
    )
    if path == 0:
        return 0.0
    return abs(candles[-1].close - candles[0].close) / path


def realized_vol_pct(candles: list[OHLCV], window: int = 20) -> float:
    """Std-dev of per-bar log returns (percent), over the trailing ``window``."""
    closes = [c.close for c in candles]
    if len(closes) < 3:
        return 0.0
    rets = [
        math.log(closes[i] / closes[i - 1]) for i in range(1, len(closes))
    ]
    sample = rets[-window:]
    return float(np.std(sample)) * 100


def max_drawdown_pct(candles: list[OHLCV]) -> float:
    """Maximum peak-to-trough drawdown on closes, as a positive percent."""
    peak = -math.inf
    worst = 0.0
    for c in candles:
        peak = max(peak, c.close)
        if peak > 0:
            worst = min(worst, (c.close - peak) / peak * 100)
    return -worst


# ── Generators ─────────────────────────────────────────────────────────────


def uptrend(bars: int = 200, timeframe: str = "5m", start_price: float = 100.0,
            drift_pct: float = 0.15, wiggle: float = 0.05, seed: int = 7) -> list[OHLCV]:
    """Clean uptrend: strong positive drift with tiny seeded wiggle.

    High efficiency ratio, positive net change, pivots (if any) sit at
    constructed turning points rather than noise.
    """
    rng = np.random.default_rng(seed)
    ts = _timeline(bars, timeframe)
    price = start_price
    opens: list[float] = []
    closes: list[float] = []
    for i in range(bars):
        opens.append(price)
        noise = rng.normal(0.0, wiggle)
        price = price * (1 + drift_pct / 100) * (1 + noise / 100)
        closes.append(price)
    return _finish(ts, opens, closes, wick=start_price * 0.001, volume=100.0)


def downtrend(bars: int = 200, timeframe: str = "5m", start_price: float = 100.0,
              drift_pct: float = 0.15, wiggle: float = 0.05, seed: int = 11) -> list[OHLCV]:
    """Clean downtrend: mirror of ``uptrend``."""
    rng = np.random.default_rng(seed)
    ts = _timeline(bars, timeframe)
    price = start_price
    opens: list[float] = []
    closes: list[float] = []
    for i in range(bars):
        opens.append(price)
        noise = rng.normal(0.0, wiggle)
        price = price * (1 - drift_pct / 100) * (1 + noise / 100)
        closes.append(price)
    return _finish(ts, opens, closes, wick=start_price * 0.001, volume=100.0)


def choppy(bars: int = 200, timeframe: str = "5m", start_price: float = 100.0,
           amplitude_pct: float = 1.2, period: float = 24.0, seed: int = 3) -> list[OHLCV]:
    """Sideways / choppy market: bounded oscillation with no net direction.

    Low efficiency ratio relative to its path length.
    """
    rng = np.random.default_rng(seed)
    ts = _timeline(bars, timeframe)
    opens: list[float] = []
    closes: list[float] = []
    price = start_price
    for i in range(bars):
        opens.append(price)
        wave = math.sin(i / period * 2 * math.pi) * amplitude_pct / 100
        noise = rng.normal(0.0, amplitude_pct / 4 / 100)
        price = start_price * (1 + wave + noise)
        closes.append(price)
    return _finish(ts, opens, closes, wick=start_price * 0.002, volume=100.0)


def volatility_expansion(bars: int = 200, timeframe: str = "5m", start_price: float = 100.0,
                         quiet_vol: float = 0.05, wild_vol: float = 2.0, seed: int = 5) -> list[OHLCV]:
    """Quiet tape escalating into wild bars (volatility clusters open wide).

    Trailing realized volatility clearly exceeds leading realized volatility.
    """
    rng = np.random.default_rng(seed)
    ts = _timeline(bars, timeframe)
    opens: list[float] = []
    closes: list[float] = []
    price = start_price
    for i in range(bars):
        opens.append(price)
        frac = i / max(bars - 1, 1)
        vol = quiet_vol + (wild_vol - quiet_vol) * frac ** 2
        price = price * (1 + rng.normal(0.0, vol / 100))
        closes.append(price)
    return _finish(ts, opens, closes, wick=start_price * 0.001, volume=100.0)


def flash_crash(bars: int = 200, timeframe: str = "5m", start_price: float = 100.0,
                crash_bars: int = 4, crash_depth_pct: float = 30.0,
                recovery_frac: float = 0.5, seed: int = 13) -> list[OHLCV]:
    """Sharp discontiguous drop partway through, then a partial recovery.

    The crash is gapped: each crash bar opens well below the previous close
    (no continuous path), and the whole move is far larger than any sane
    min_move_pct.
    """
    rng = np.random.default_rng(seed)
    ts = _timeline(bars, timeframe)
    crash_at = bars // 3
    opens: list[float] = []
    closes: list[float] = []
    price = start_price
    for i in range(bars):
        opens.append(price)
        if crash_at <= i < crash_at + crash_bars:
            step = 1 - (crash_depth_pct / 100) / crash_bars
            price = price * step * (1 + rng.normal(0.0, 0.3 / 100))
        elif i >= crash_at + crash_bars:
            # Partial recovery toward the pre-crash level, with noise.
            target = start_price * (1 - crash_depth_pct / 100 * (1 - recovery_frac))
            price = price * 0.997 + target * 0.003
            price = price * (1 + rng.normal(0.0, 0.1 / 100))
        else:
            price = price * (1 + rng.normal(0.0, 0.05 / 100))
        closes.append(price)
    return _finish(ts, opens, closes, wick=start_price * 0.004, volume=100.0)


def v_reversal(bars: int = 120, timeframe: str = "5m", start_price: float = 100.0,
               leg_frac: float = 0.5, leg_depth_pct: float = 15.0, seed: int = 17) -> list[OHLCV]:
    """V-shaped reversal: steady decline to a bottom, then an equally sharp rise."""
    rng = np.random.default_rng(seed)
    ts = _timeline(bars, timeframe)
    bottom_at = int(bars * leg_frac)
    depth = start_price * (1 - leg_depth_pct / 100)
    opens: list[float] = []
    closes: list[float] = []
    for i in range(bars):
        if i <= bottom_at:
            price = start_price + (depth - start_price) * (i / bottom_at)
        else:
            price = depth + (start_price - depth) * ((i - bottom_at) / (bars - 1 - bottom_at))
        opens.append(price)
        closes.append(price * (1 + rng.normal(0.0, 0.03 / 100)))
    return _finish(ts, opens, closes, wick=start_price * 0.002, volume=100.0)


def flat(bars: int = 200, timeframe: str = "5m", start_price: float = 100.0,
         wiggle_pct: float = 0.02, seed: int = 19) -> list[OHLCV]:
    """Nearly flat market: moves far below any sane ``min_move_pct``.

    Produces no pivots under standard thresholds.
    """
    rng = np.random.default_rng(seed)
    ts = _timeline(bars, timeframe)
    opens: list[float] = []
    closes: list[float] = []
    for i in range(bars):
        opens.append(start_price)
        closes.append(start_price * (1 + rng.normal(0.0, wiggle_pct / 100)))
    return _finish(ts, opens, closes, wick=start_price * 0.0005, volume=100.0)


# Registry used by parametrized invariant tests — every generator must appear.
ALL_SCENARIOS = {
    "uptrend": uptrend,
    "downtrend": downtrend,
    "choppy": choppy,
    "volatility_expansion": volatility_expansion,
    "flash_crash": flash_crash,
    "v_reversal": v_reversal,
    "flat": flat,
}
