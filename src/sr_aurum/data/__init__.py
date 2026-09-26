"""Datos de mercado: store de velas 1m, resampleo, huecos, funding y series externas."""

from sr_aurum.data.candles import Candle, insert_candles, iter_candles, read_candles
from sr_aurum.data.gaps import Gap, GapError, find_gaps
from sr_aurum.data.resample import FrameCache, load_frames, resample
from sr_aurum.data.schema import open_external_db, open_market_db
from sr_aurum.data.timeframes import TIMEFRAMES

__all__ = [
    "TIMEFRAMES",
    "Candle",
    "FrameCache",
    "Gap",
    "GapError",
    "find_gaps",
    "insert_candles",
    "iter_candles",
    "load_frames",
    "open_external_db",
    "open_market_db",
    "read_candles",
    "resample",
]
