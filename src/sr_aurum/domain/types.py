"""
Tipos base que comparten el libro, el venue y el motor (FASE_2_DISENO.md, seccion 3).

`InstrumentId` es solo mercado y simbolo. El activo base y el quote, que el
libro necesita para mover saldos, viajan como campos de cada evento.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

Market = Literal["spot", "usdm_perp"]  # los mercados que el motor opera
Instant = int  # milisegundos UTC (alias, no un tipo nuevo)


@dataclass(frozen=True, slots=True)
class InstrumentId:
    market: Market
    symbol: str  # "BTCUSDT"
