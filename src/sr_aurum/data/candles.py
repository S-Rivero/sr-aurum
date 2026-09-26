"""
Store de velas de 1 minuto.

Precios y volumenes viven como enteros en unidades de 1e-8 (D6). Hay dos
bordes de salida y ninguno mas:

- `read_candles`: DataFrame `float64` para indicadores. Es el UNICO lugar del
  paquete donde un precio se vuelve float.
- `iter_candles`: enteros. Es el camino para quien necesite `Decimal` (el
  SimulatedVenue de la Fase 4 llena a precios de vela: tiene que usar este).

Rangos: `start_ms` inclusivo, `end_ms` exclusivo, siempre.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator, Sequence
from dataclasses import astuple, dataclass, fields
from decimal import ROUND_HALF_EVEN, Context, Decimal, Inexact, InvalidOperation
from typing import Final

import numpy as np
import pandas as pd

SCALE: Final = 10**8
BASE_TIMEFRAME: Final = "1m"
_STEP_MS: Final = 60_000
# Mismos limites que el CHECK de ts_ms en el esquema.
_MIN_TS_MS: Final = 1_500_000_000_000  # 2017-07-14
_MAX_TS_MS: Final = 4_102_444_800_000  # 2100-01-01, exclusivo

# Precision holgada y Inexact atrapado: ninguna operacion de escalado puede
# redondear en silencio.
_EXACT = Context(prec=60, traps=[Inexact, InvalidOperation])
_EIGHT_DECIMALS: Final = Decimal("1e-8")


@dataclass(frozen=True, slots=True)
class Candle:
    ts_ms: int
    open: int  # unidades 1e-8
    high: int
    low: int
    close: int
    volume: int
    quote_volume: int
    trades: int  # conteo, sin escalar
    taker_buy_volume: int
    taker_buy_quote_volume: int


CANDLE_FIELDS: Final = tuple(f.name for f in fields(Candle))
_VALUE_FIELDS: Final = CANDLE_FIELDS[1:]
# Columnas que read_candles divide por SCALE. `trades` es un conteo y no.
_SCALED_FIELDS: Final = tuple(f for f in _VALUE_FIELDS if f != "trades")


class CandleInvalid(ValueError):
    """Un valor que no puede ser una vela de 1m valida. El mensaje nombra campo y valor."""


class CandleConflict(RuntimeError):
    """Misma clave, distinto contenido. Nunca se pisa: los dumps son inmutables."""


@dataclass(frozen=True, slots=True)
class InsertReport:
    inserted: int
    skipped_identical: int


def to_scaled(text: str, *, field: str, allow_rounding: bool = False) -> int:
    """
    Texto decimal -> entero en unidades de 1e-8, sin pasar por float.

    Si el valor tiene mas de 8 decimales significativos se rechaza, salvo
    `allow_rounding=True` (solo para los campos quote informativos, D6), que
    redondea con ROUND_HALF_EVEN.
    """
    try:
        d = Decimal(text)
    except (InvalidOperation, TypeError, ValueError):
        raise CandleInvalid(f"{field}: {text!r} no es un numero decimal") from None
    if not d.is_finite():
        raise CandleInvalid(f"{field}: {text!r} no es finito")
    if allow_rounding:
        d = d.quantize(_EIGHT_DECIMALS, rounding=ROUND_HALF_EVEN, context=Context(prec=60))
    try:
        scaled = _EXACT.multiply(d, SCALE)
        integral = _EXACT.to_integral_exact(scaled)
    except Inexact:
        raise CandleInvalid(f"{field}: {text!r} tiene mas de 8 decimales") from None
    return int(integral)


def validate_candle(c: Candle) -> None:
    """Grilla de 1m, rango de fechas, OHLC coherente y no negativos. Lo mismo que los CHECK."""
    for name in CANDLE_FIELDS:
        v = getattr(c, name)
        if type(v) is not int:
            raise CandleInvalid(f"{name}: {v!r} no es int (ts_ms={c.ts_ms})")
    if c.ts_ms % _STEP_MS != 0:
        raise CandleInvalid(f"ts_ms: {c.ts_ms} fuera de la grilla de 1m")
    if not _MIN_TS_MS <= c.ts_ms < _MAX_TS_MS:
        raise CandleInvalid(f"ts_ms: {c.ts_ms} fuera de rango (¿microsegundos?)")
    if not (
        c.low > 0
        and c.high >= c.low
        and c.high >= c.open
        and c.high >= c.close
        and c.low <= c.open
        and c.low <= c.close
    ):
        raise CandleInvalid(
            f"OHLC incoherente en ts_ms={c.ts_ms}: o={c.open} h={c.high} l={c.low} c={c.close}"
        )
    for name in ("volume", "quote_volume", "trades", "taker_buy_volume", "taker_buy_quote_volume"):
        if getattr(c, name) < 0:
            raise CandleInvalid(f"{name}: {getattr(c, name)} negativo en ts_ms={c.ts_ms}")
    if c.taker_buy_volume > c.volume:
        raise CandleInvalid(f"taker_buy_volume {c.taker_buy_volume} > volume {c.volume} en ts_ms={c.ts_ms}")


_INSERT_SQL: Final = (
    f"INSERT INTO candles (venue, symbol, timeframe, {', '.join(CANDLE_FIELDS)}) "
    f"VALUES (?, ?, '{BASE_TIMEFRAME}', {', '.join('?' for _ in CANDLE_FIELDS)}) "
    "ON CONFLICT DO NOTHING"
)
_SELECT_SQL: Final = (
    f"SELECT {', '.join(CANDLE_FIELDS)} FROM candles "
    f"WHERE venue = ? AND symbol = ? AND timeframe = '{BASE_TIMEFRAME}' AND ts_ms >= ? AND ts_ms < ? "
    "ORDER BY ts_ms"
)


def _first_conflict(conn: sqlite3.Connection, venue: str, symbol: str, batch: Sequence[Candle]) -> str | None:
    """Compara cada vela del lote con lo almacenado; describe la primera que difiere."""
    lo = min(c.ts_ms for c in batch)
    hi = max(c.ts_ms for c in batch) + 1
    stored = {row[0]: tuple(row) for row in conn.execute(_SELECT_SQL, (venue, symbol, lo, hi))}
    for c in batch:
        if stored.get(c.ts_ms) != astuple(c):
            return f"{venue} {symbol} ts_ms={c.ts_ms}: almacenado={stored.get(c.ts_ms)} nuevo={astuple(c)}"
    return None


def insert_candles(
    conn: sqlite3.Connection,
    venue: str,
    symbol: str,
    candles: Sequence[Candle],
    *,
    batch_size: int = 50_000,
) -> InsertReport:
    """
    Alta de velas, una transaccion por lote (F1.2).

    `INSERT ... ON CONFLICT DO NOTHING`, nunca REPLACE. Si el lote tuvo claves
    ya presentes, se comparan contra lo almacenado: identicas se cuentan como
    `skipped_identical`; distintas lanzan `CandleConflict` y el lote entero
    hace rollback. Los lotes previos quedan: son validos por si mismos, y la
    re-ingesta es idempotente.
    """
    if batch_size <= 0:
        raise ValueError(f"batch_size debe ser positivo: {batch_size}")
    if conn.in_transaction:
        raise RuntimeError("insert_candles maneja sus propias transacciones; hay una abierta")
    inserted = skipped = 0
    for i in range(0, len(candles), batch_size):
        batch = candles[i : i + batch_size]
        for c in batch:
            validate_candle(c)
        before = conn.total_changes
        try:
            conn.execute("BEGIN")
            conn.executemany(_INSERT_SQL, [(venue, symbol, *astuple(c)) for c in batch])
            n_new = conn.total_changes - before
            if n_new < len(batch):
                conflict = _first_conflict(conn, venue, symbol, batch)
                if conflict is not None:
                    raise CandleConflict(conflict)
            conn.commit()
        except BaseException:
            conn.rollback()
            raise
        inserted += n_new
        skipped += len(batch) - n_new
    return InsertReport(inserted=inserted, skipped_identical=skipped)


def iter_candles(
    conn: sqlite3.Connection, venue: str, symbol: str, start_ms: int, end_ms: int
) -> Iterator[Candle]:
    """Velas de `[start_ms, end_ms)` como enteros exactos. Sin float en el camino."""
    for row in conn.execute(_SELECT_SQL, (venue, symbol, start_ms, end_ms)):
        yield Candle(*row)


def read_candles(
    conn: sqlite3.Connection, venue: str, symbol: str, start_ms: int, end_ms: int
) -> pd.DataFrame:
    """
    Velas de `[start_ms, end_ms)` como DataFrame para indicadores.

    Indice `DatetimeIndex` UTC etiquetado por apertura. Precios y volumenes en
    `float64` (division por SCALE); `trades` en `int64`, sin dividir.
    """
    rows = conn.execute(_SELECT_SQL, (venue, symbol, start_ms, end_ms)).fetchall()
    arr = np.array([tuple(r) for r in rows], dtype=np.int64).reshape(len(rows), len(CANDLE_FIELDS))
    index = pd.DatetimeIndex(pd.to_datetime(arr[:, 0], unit="ms", utc=True), name="ts")
    data: dict[str, np.ndarray] = {}
    for j, name in enumerate(_VALUE_FIELDS, start=1):
        col = arr[:, j]
        data[name] = col if name == "trades" else col / SCALE
    return pd.DataFrame(data, index=index)


def series_bounds(conn: sqlite3.Connection, venue: str, symbol: str) -> tuple[int, int] | None:
    """(primer, ultimo) `ts_ms` almacenado, ambos inclusivos; None si la serie esta vacia."""
    row = conn.execute(
        "SELECT min(ts_ms), max(ts_ms) FROM candles WHERE venue = ? AND symbol = ? AND timeframe = ?",
        (venue, symbol, BASE_TIMEFRAME),
    ).fetchone()
    return None if row[0] is None else (row[0], row[1])


def count_candles(conn: sqlite3.Connection, venue: str, symbol: str, start_ms: int, end_ms: int) -> int:
    return conn.execute(
        "SELECT count(*) FROM candles"
        " WHERE venue = ? AND symbol = ? AND timeframe = ? AND ts_ms >= ? AND ts_ms < ?",
        (venue, symbol, BASE_TIMEFRAME, start_ms, end_ms),
    ).fetchone()[0]


def delete_series(conn: sqlite3.Connection, venue: str, symbol: str) -> int:
    """Borra una serie entera. Devuelve cuantas velas borro."""
    with conn:
        cur = conn.execute(
            "DELETE FROM candles WHERE venue = ? AND symbol = ? AND timeframe = ?",
            (venue, symbol, BASE_TIMEFRAME),
        )
    return cur.rowcount
