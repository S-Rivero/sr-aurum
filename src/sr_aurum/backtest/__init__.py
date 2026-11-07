"""
Backtest. Ver simple.py: es la semilla del SimulatedVenue, no el motor final.

position.py es la aritmetica pura de una posicion (costos, lados, funding,
equity) que comparten el loop y las metricas: no es otro motor.
"""

from sr_aurum.backtest.position import (
    LONG,
    MAX_EXPOSURE,
    SHORT,
    SIDES,
    CostSpec,
    Side,
    equity_curve,
    funding_path,
    trade_net,
    validate_trade,
)
from sr_aurum.backtest.simple import BacktestResult, run_backtest

__all__ = [
    "LONG",
    "MAX_EXPOSURE",
    "SHORT",
    "SIDES",
    "BacktestResult",
    "CostSpec",
    "Side",
    "equity_curve",
    "funding_path",
    "run_backtest",
    "trade_net",
    "validate_trade",
]
