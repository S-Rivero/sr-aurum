"""
El reloj del loop (FASE_2_DISENO.md, seccion 3, `engine/clock.py`; F4.1, D6, D14, D20).

El reloj marca **velas base**: un tick por cada instante en que cierra la vela
base de algun instrumento, con los instrumentos que cierran en ese instante.
Las velas de 1 minuto son asunto del venue simulado, no del loop (restriccion
4 del bloque F5: nada de reaccionar intra-minuto para decidir).

Recibe las barras, no el feed: no importa nada de `engine`. `WallClock` es de
la Fase 6 y nunca emite `is_last` (D14).
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Iterator, Mapping
from dataclasses import dataclass

import numpy as np

from sr_aurum.domain.series import ExactBars
from sr_aurum.domain.types import Instant, InstrumentId


@dataclass(frozen=True, slots=True)
class Tick:
    at: Instant  # cierre de una o mas velas base
    # Que instrumentos cierran vela base en `at`: el loop llama a `decide` solo para las estrategias con
    # alguno de ellos (D6)
    closing: tuple[InstrumentId, ...]
    is_last: bool  # ultimo tick de la corrida (D14). WallClock nunca lo emite


class Clock(ABC):
    @abstractmethod
    def ticks(self) -> Iterator[Tick]: ...


def _require_instant(name: str, value: object) -> int:
    if type(value) is not int:
        raise TypeError(f"HistoricalClock: {name} tiene que ser int (ms UTC), llego {value!r}")
    return value


def _instrument_key(instrument: InstrumentId) -> tuple[str, str]:
    return instrument.market, instrument.symbol


class HistoricalClock(Clock):
    """
    Union ordenada de los cierres de vela base de todos los instrumentos,
    desde la primera vela con etiqueta >= `trade_start` (M6) hasta la ultima
    que cierra a mas tardar en `end`: una vela que termina despues de `end` no
    es de la ventana. Salta las velas base que no existen (D20): el reloj no
    rellena nada.
    """

    def __init__(self, bars: Mapping[InstrumentId, ExactBars], *, trade_start: Instant, end: Instant) -> None:
        _require_instant("trade_start", trade_start)
        _require_instant("end", end)
        if not trade_start < end:
            raise ValueError(f"HistoricalClock: trade_start {trade_start} no es anterior a end {end}")
        if not bars:
            raise ValueError("HistoricalClock sin instrumentos")
        closes_by_instrument: dict[InstrumentId, np.ndarray] = {}
        for instrument, series in bars.items():
            if type(instrument) is not InstrumentId:
                raise TypeError(f"HistoricalClock: clave {instrument!r} no es un InstrumentId")
            if type(series) is not ExactBars:
                raise TypeError(
                    f"HistoricalClock: {instrument} no trae ExactBars, llego {type(series).__name__}"
                )
            closes = series.labels + series.duration_ms
            inside = (series.labels >= trade_start) & (closes <= end)
            closes_by_instrument[instrument] = closes[inside]
        everything = [c for c in closes_by_instrument.values() if c.size]
        if not everything:
            raise ValueError(
                f"HistoricalClock: ninguna vela base cierra en la ventana [{trade_start}, {end}]"
            )
        union = np.unique(np.concatenate(everything))
        union.flags.writeable = False
        self._closes = union
        # Los instrumentos de cada tick en un orden fijo (mercado, simbolo): el mismo tick da la misma tupla.
        self._order = tuple(sorted(closes_by_instrument, key=_instrument_key))
        self._closes_here = np.stack([np.isin(union, closes_by_instrument[i]) for i in self._order], axis=1)

    def ticks(self) -> Iterator[Tick]:
        last = self._closes.size - 1
        for k, at in enumerate(self._closes.tolist()):
            here = self._closes_here[k].tolist()
            closing = tuple(i for i, flag in zip(self._order, here, strict=True) if flag)
            yield Tick(at=at, closing=closing, is_last=k == last)

    def closes(self) -> np.ndarray:
        """Los instantes de todos los ticks (int64 ms, solo lectura); los usa el calendario de aportes."""
        return self._closes
