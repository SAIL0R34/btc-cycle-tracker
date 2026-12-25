"""Data module for BTC Swing Cycle Tracker.

Handles BTC OHLCV ingestion, normalization, source abstraction, and loading historical data.
"""

from .adapters import DataAdapter
from .fetchers import BaseFetcher, BinanceFetcher, CoinbaseFetcher, KrakenFetcher
from .loaders import DataLoader
from .normalization import normalize_ohlcv

__all__ = [
    "BaseFetcher",
    "CoinbaseFetcher",
    "BinanceFetcher",
    "KrakenFetcher",
    "DataLoader",
    "DataAdapter",
    "normalize_ohlcv",
]
