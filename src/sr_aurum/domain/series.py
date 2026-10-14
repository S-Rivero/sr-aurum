"""
Series de mercado exactas (FASE_2_DISENO.md, seccion 3; F2.4, F1.7, FM.5, D5, D12).

Estructuras de datos, sin logica de decision. Las usan el venue simulado (que
no puede importar `engine`) y el feed. Precios y volumenes en enteros de 1e-8,
como los guarda el store.

La frontera de los arreglos a la aritmetica son los accesores de `ExactBars`
(`ohlc`, `volume_sum`): devuelven `int` de Python, nunca `numpy.int64`, que
desborda callado en un producto (1e13 x 1e8). Hacia dinero se sigue por
`money.from_scaled`.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Final, Protocol

import numpy as np
import pandas as pd

from sr_aurum.domain.money import Amount, MoneyError, money_context
from sr_aurum.domain.types import Instant, InstrumentId, Market

NO_MARK_PRICE: Final = -1  # FundingSeries.mark_price donde la API no lo trajo (nunca un 0)

_OHLC: Final = ("open", "high", "low", "close")


def _require_int64(owner: str, name: str, arr: object) -> np.ndarray:
    if not isinstance(arr, np.ndarray) or arr.ndim != 1 or arr.dtype != np.int64:
        is_array = isinstance(arr, np.ndarray)
        detail = f"{arr.dtype} de {arr.ndim} dimensiones" if is_array else type(arr).__name__
        raise TypeError(f"{owner}.{name} tiene que ser un arreglo int64 de una dimension, llego {detail}")
    return arr


def _require_strictly_increasing(owner: str, name: str, arr: np.ndarray) -> None:
    if arr.size > 1 and not bool(np.all(arr[1:] > arr[:-1])):
        raise ValueError(f"{owner}.{name} tiene que ser estrictamente creciente")


def _require_python_int(name: str, value: object) -> int:
    if type(value) is not int:
        raise TypeError(f"{name} tiene que ser int de Python, llego {type(value).__name__}: {value!r}")
    return value


def _frame_column(frame: pd.DataFrame, name: str) -> np.ndarray:
    """Columna entera del frame como arreglo int64 propio: `int64` de numpy, o `Int64` de pandas sin nulos."""
    col = frame[name]
    if col.dtype == np.int64:
        values = col.to_numpy(copy=True)
    elif isinstance(col.dtype, pd.Int64Dtype):
        if bool(col.isna().any()):
            raise ValueError(f"la columna {name!r} tiene nulos: una vela exacta no tiene huecos en su OHLC")
        values = col.to_numpy(dtype=np.int64, copy=True)
    else:
        raise TypeError(
            f"la columna {name!r} es {col.dtype}: se espera el OHLC entero en 1e-8 (int64), "
            "no el frame float de indicadores"
        )
    values.flags.writeable = False
    return values


def _frame_labels(frame: pd.DataFrame) -> np.ndarray:
    """Etiquetas en ms desde un DatetimeIndex UTC, sin perder precision, o desde un indice int64 en ms."""
    idx = frame.index
    if isinstance(idx, pd.DatetimeIndex):
        if idx.tz is None or str(idx.tz) != "UTC":
            raise ValueError("el indice del frame exacto tiene que ser UTC")
        in_ms = idx.as_unit("ms")
        if not in_ms.as_unit(idx.unit).equals(idx):
            raise ValueError("el indice del frame exacto tiene fracciones de milisegundo")
        labels = np.array(in_ms.asi8, dtype=np.int64, copy=True)
    elif idx.dtype == np.int64:
        labels = idx.to_numpy(copy=True)
    else:
        raise TypeError(f"indice del frame exacto {idx.dtype}: se espera DatetimeIndex UTC o int64 en ms")
    labels.flags.writeable = False
    return labels


# eq=False en las dos series de arreglos: la igualdad de dataclass compararia arreglos de numpy
# elemento a elemento y levantaria al pedir su verdad; y el hash de un arreglo no existe.
@dataclass(frozen=True, slots=True, eq=False)
class ExactBars:
    labels: np.ndarray  # int64 ms, apertura
    open: np.ndarray  # int64, 1e-8
    high: np.ndarray
    low: np.ndarray
    close: np.ndarray
    volume: np.ndarray | None  # int64, 1e-8 del activo base (participacion, D4.2); None en series externas
    duration_ms: int

    def __post_init__(self) -> None:
        n = _require_int64("ExactBars", "labels", self.labels).size
        for name in _OHLC:
            if _require_int64("ExactBars", name, getattr(self, name)).size != n:
                raise ValueError(f"ExactBars.{name} no tiene el largo de labels ({n})")
        if self.volume is not None and _require_int64("ExactBars", "volume", self.volume).size != n:
            raise ValueError(f"ExactBars.volume no tiene el largo de labels ({n})")
        _require_strictly_increasing("ExactBars", "labels", self.labels)
        if _require_python_int("duration_ms", self.duration_ms) <= 0:
            raise ValueError(f"ExactBars.duration_ms tiene que ser positiva, llego {self.duration_ms}")

    @classmethod
    def from_scaled_frame(cls, frame: pd.DataFrame, duration_ms: int) -> ExactBars:
        """
        Desde el frame entero de `FrameCache.exact(tf)` o de las series externas
        exactas. Recibe la duracion, no el nombre del timeframe: `domain` no
        importa `data.timeframes`. Sin columna `volume`, `volume` es None. Los
        arreglos son copias de solo lectura.
        """
        missing = [c for c in _OHLC if c not in frame.columns]
        if missing:
            raise ValueError(f"al frame exacto le faltan columnas: {missing}")
        volume = _frame_column(frame, "volume") if "volume" in frame.columns else None
        return cls(
            labels=_frame_labels(frame),
            open=_frame_column(frame, "open"),
            high=_frame_column(frame, "high"),
            low=_frame_column(frame, "low"),
            close=_frame_column(frame, "close"),
            volume=volume,
            duration_ms=duration_ms,
        )

    def __len__(self) -> int:
        return self.labels.size

    def span(self, start: Instant, end: Instant) -> tuple[int, int]:
        """
        Indices [i, j) de las velas con etiqueta en [start, end). Para bajar de
        una vela base a sus minutos.
        """
        _require_python_int("start", start)
        _require_python_int("end", end)
        if start > end:
            raise ValueError(f"span: start {start} posterior a end {end}")
        i = np.searchsorted(self.labels, start, side="left").item()
        j = np.searchsorted(self.labels, end, side="left").item()
        return i, j

    def _require_index(self, i: object) -> int:
        _require_python_int("i", i)
        if not 0 <= i < self.labels.size:  # sin indices negativos: -1 seria la ultima vela
            raise IndexError(f"vela {i} fuera de [0, {self.labels.size})")
        return i

    def ohlc(self, i: int) -> tuple[int, int, int, int]:
        """(open, high, low, close) de la vela `i`, en `int` de Python."""
        self._require_index(i)
        return (self.open[i].item(), self.high[i].item(), self.low[i].item(), self.close[i].item())

    def volume_sum(self, i: int, j: int) -> int:
        """Volumen de las velas [i, j), en `int` de Python: la suma no desborda."""
        if self.volume is None:
            raise ValueError("esta serie no tiene volumen (serie externa)")
        _require_python_int("i", i)
        _require_python_int("j", j)
        if not 0 <= i <= j <= self.labels.size:
            raise IndexError(f"volume_sum: [{i}, {j}) fuera de [0, {self.labels.size}]")
        return sum(self.volume[i:j].tolist())


@dataclass(frozen=True, slots=True, eq=False)
class FundingSeries:  # eventos reales (F1.7)
    at: np.ndarray  # int64 ms
    rate: np.ndarray  # int64, 1e-8
    mark_price: np.ndarray  # int64, 1e-8; NO_MARK_PRICE (-1) donde no hay (nunca un default 0)

    def __post_init__(self) -> None:
        n = _require_int64("FundingSeries", "at", self.at).size
        for name in ("rate", "mark_price"):
            if _require_int64("FundingSeries", name, getattr(self, name)).size != n:
                raise ValueError(f"FundingSeries.{name} no tiene el largo de at ({n})")
        _require_strictly_increasing("FundingSeries", "at", self.at)
        if not bool(np.all((self.mark_price > 0) | (self.mark_price == NO_MARK_PRICE))):
            raise ValueError("FundingSeries.mark_price: positivo o NO_MARK_PRICE (-1); un 0 no es un precio")


def _require_amount(owner: str, value: object) -> None:
    if type(value) is not Amount:
        raise MoneyError(f"{owner} tiene que ser Decimal, llego {type(value).__name__}: {value!r}")
    if not value.is_finite():
        raise MoneyError(f"{owner} no es finito: {value!r}")


@dataclass(frozen=True, slots=True)
class CashPart:
    sleeve: str
    amount: Amount

    def __post_init__(self) -> None:
        if not self.sleeve:
            raise ValueError("CashPart sin sleeve")
        _require_amount("CashPart.amount", self.amount)
        if self.amount < 0:
            raise MoneyError(f"CashPart {self.sleeve}: parte negativa {self.amount}")


@dataclass(frozen=True, slots=True)
class ScheduledCash:
    ref: str  # "schedule:<n>:<market>"; el venue lo copia en su evento y el loop busca las partes con el
    at: Instant  # siempre un cierre de vela base; el capital inicial, la apertura de la primera vela
    nominal_at: Instant  # la fecha programada, para el registro
    market: Market  # siempre un deposito: el RunSpec de esta fase no programa retiros (D15)
    asset: str
    amount: Amount  # total de esa billetera
    # Por sleeve; suman `amount` exacto (D10). Las calcula engine/cash.py, una sola vez.
    parts: tuple[CashPart, ...]

    def __post_init__(self) -> None:
        if not self.ref:
            raise ValueError("ScheduledCash sin ref")
        _require_python_int("ScheduledCash.at", self.at)
        _require_python_int("ScheduledCash.nominal_at", self.nominal_at)
        if self.at < self.nominal_at:
            raise ValueError(f"{self.ref}: at {self.at} anterior a la fecha programada {self.nominal_at}")
        _require_amount("ScheduledCash.amount", self.amount)
        if self.amount <= 0:
            raise MoneyError(f"{self.ref}: un aporte es positivo, llego {self.amount}")
        if type(self.parts) is not tuple or not self.parts:
            raise ValueError(f"{self.ref}: parts tiene que ser una tupla no vacia de CashPart")
        sleeves = [p.sleeve for p in self.parts]
        if len(set(sleeves)) != len(sleeves):
            raise ValueError(f"{self.ref}: sleeve repetido en las partes: {sleeves}")
        with money_context():  # suma exacta o Inexact: nunca una igualdad por redondeo
            total = sum((p.amount for p in self.parts), Amount(0))
        if total != self.amount:
            raise MoneyError(f"{self.ref}: las partes suman {total} y el aporte es {self.amount}")


@dataclass(frozen=True, slots=True)
class CashSchedule:  # FM.5
    movements: tuple[ScheduledCash, ...]  # ordenados por `at`; los de un mismo aporte comparten `at`
    _by_ref: dict[str, ScheduledCash] = field(init=False, repr=False, compare=False)

    def __post_init__(self) -> None:
        if type(self.movements) is not tuple:
            raise TypeError("CashSchedule.movements tiene que ser una tupla")
        index: dict[str, ScheduledCash] = {}
        previous_at: int | None = None
        for m in self.movements:
            if previous_at is not None and m.at < previous_at:
                raise ValueError(f"CashSchedule desordenado: {m.ref} en {m.at} despues de {previous_at}")
            if m.ref in index:
                raise ValueError(f"CashSchedule: ref repetida {m.ref!r}")
            index[m.ref] = m
            previous_at = m.at
        object.__setattr__(self, "_by_ref", index)

    def by_ref(self, ref: str) -> ScheduledCash:
        """KeyError si no esta."""
        try:
            return self._by_ref[ref]
        except KeyError:
            raise KeyError(f"movimiento desconocido: {ref!r}. Conocidos: {list(self._by_ref)}") from None


class MarketTape(Protocol):  # lo que el venue simulado necesita del mercado
    def bars(self, instrument: InstrumentId) -> ExactBars:
        """Vela base de la estrategia."""
        ...

    def resolution(self, instrument: InstrumentId) -> ExactBars:
        """La serie con la que se resuelven sus ordenes en reposo (D7)."""
        ...

    def funding(self, instrument: InstrumentId) -> FundingSeries | None:
        """None: spot, o un perpetuo que la corrida nombra en `venue.no_funding` (D24)."""
        ...
