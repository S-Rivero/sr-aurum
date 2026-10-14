"""
Store de velas de 1 minuto.

Precios y volumenes viven como enteros en unidades de 1e-8 (D6). Hay dos
bordes de salida y ninguno mas:

- `read_candles`: DataFrame `float64` para indicadores. Es el UNICO lugar del
  paquete donde un precio se vuelve float.
- `iter_candles`: enteros. Es el camino para quien necesite `Decimal` vela por
  vela.

`load_frames` (resample.py) lee una sola vez con `_read_array` y arma de ese
mismo arreglo el frame `float` (`_float_frame`, el de `read_candles`) y el
OHLCV entero (`_exact_frame`) del que sale el precio exacto del venue
simulado (FASE_2_DISENO.md, D5).

Rangos: `start_ms` inclusivo, `end_ms` exclusivo, siempre.
"""

from __future__ import annotations

import re
import sqlite3
from collections.abc import Iterator, Sequence
from dataclasses import astuple, dataclass, fields
from datetime import date
from decimal import ROUND_HALF_EVEN, Context, Decimal, Inexact, InvalidOperation
from typing import Final

import numpy as np
import pandas as pd

from sr_aurum.data.timeframes import BASE_STEP_MS, BASE_TF

SCALE: Final = 10**8
# Dominio de un simbolo de Binance: el CHECK de candles (mayusculas, 5 a 20) y
# ademas ASCII alfanumerico. `str.isalnum` acepta letras Unicode (ancho completo):
# el simbolo arma rutas (dump_path) y URLs, asi que se valida con un regex ASCII.
SYMBOL_RE: Final = re.compile(r"[A-Z0-9]{5,20}")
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


class CandleValueInvalid(CandleInvalid):
    """
    Una vela con estructura valida (en la grilla, en rango, numeros enteros)
    cuyos VALORES son imposibles: OHLC incoherente, un volumen o conteo
    negativo, `taker_buy_volume > volume`. Es lo unico que `parse_klines` pone
    en cuarentena; cualquier otro `CandleInvalid` falla el archivo entero.
    """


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
    """
    Grilla de 1m, rango de fechas, OHLC coherente y no negativos. Lo mismo que los CHECK.

    Primero la estructura (tipos, grilla, rango: `CandleInvalid`), despues los
    valores (`CandleValueInvalid`). El orden importa: una fila fuera de grilla
    con OHLC incoherente es un archivo roto, no una vela en cuarentena.
    """
    for name in CANDLE_FIELDS:
        v = getattr(c, name)
        if type(v) is not int:
            raise CandleInvalid(f"{name}: {v!r} no es int (ts_ms={c.ts_ms})")
    if c.ts_ms % BASE_STEP_MS != 0:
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
        raise CandleValueInvalid(
            f"OHLC incoherente en ts_ms={c.ts_ms}: o={c.open} h={c.high} l={c.low} c={c.close}"
        )
    for name in ("volume", "quote_volume", "trades", "taker_buy_volume", "taker_buy_quote_volume"):
        if getattr(c, name) < 0:
            raise CandleValueInvalid(f"{name}: {getattr(c, name)} negativo en ts_ms={c.ts_ms}")
    if c.taker_buy_volume > c.volume:
        raise CandleValueInvalid(
            f"taker_buy_volume {c.taker_buy_volume} > volume {c.volume} en ts_ms={c.ts_ms}"
        )


_INSERT_SQL: Final = (
    f"INSERT INTO candles (venue, symbol, timeframe, {', '.join(CANDLE_FIELDS)}) "
    f"VALUES (?, ?, '{BASE_TF}', {', '.join('?' for _ in CANDLE_FIELDS)}) "
    "ON CONFLICT DO NOTHING"
)
_SELECT_SQL: Final = (
    f"SELECT {', '.join(CANDLE_FIELDS)} FROM candles "
    f"WHERE venue = ? AND symbol = ? AND timeframe = '{BASE_TF}' AND ts_ms >= ? AND ts_ms < ? "
    "ORDER BY ts_ms"
)


@dataclass(frozen=True, slots=True)
class RowConflict:
    """Primera fila del lote cuya clave ya estaba guardada con otro contenido."""

    key: int
    stored: tuple | None
    new: tuple


def insert_new_rows(
    conn: sqlite3.Connection,
    insert_sql: str,
    select_sql: str,
    scope: tuple,
    rows: Sequence[tuple],
) -> tuple[int, RowConflict | None]:
    """
    "Insertar sin pisar y verificar conflicto": la unica copia del algoritmo,
    que usan velas, funding y series externas.

    Corre DENTRO de la transaccion de quien llama (cada modulo conserva su
    BEGIN/commit/rollback y su excepcion). `insert_sql` es un INSERT ... ON
    CONFLICT DO NOTHING con parametros `scope + fila`; `select_sql` relee el
    rango con parametros `scope + (desde, hasta)` y devuelve filas con la
    misma forma que `rows`, cuya primera columna es la clave. Devuelve
    (filas nuevas, primer conflicto o None). Nunca REPLACE.
    """
    if not conn.in_transaction:
        raise RuntimeError("insert_new_rows corre dentro de la transaccion de quien llama")
    before = conn.total_changes
    conn.executemany(insert_sql, [(*scope, *r) for r in rows])
    n_new = conn.total_changes - before
    if n_new < len(rows):
        lo = min(r[0] for r in rows)
        hi = max(r[0] for r in rows) + 1
        stored = {s[0]: tuple(s) for s in conn.execute(select_sql, (*scope, lo, hi))}
        for r in rows:
            if stored.get(r[0]) != r:
                return n_new, RowConflict(key=r[0], stored=stored.get(r[0]), new=r)
    return n_new, None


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
        try:
            conn.execute("BEGIN")
            n_new, conflict = insert_new_rows(
                conn, _INSERT_SQL, _SELECT_SQL, (venue, symbol), [astuple(c) for c in batch]
            )
            if conflict is not None:
                raise CandleConflict(
                    f"{venue} {symbol} ts_ms={conflict.key}: "
                    f"almacenado={conflict.stored} nuevo={conflict.new}"
                )
            conn.commit()
        except BaseException:
            conn.rollback()
            raise
        inserted += n_new
        skipped += len(batch) - n_new
    return InsertReport(inserted=inserted, skipped_identical=skipped)


# ---------------------------------------------------------------------------
# Cuarentena (migracion 2; 2026-10-02, decision de Santi)
# ---------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class QuarantinedRow:
    """
    Una fila de un dump con estructura valida y valores imposibles. No entra a
    `candles`; queda en `candle_quarantine` tal como vino. No se corrige nada.
    """

    filename: str
    row: int  # fila de datos, 1 = primera despues de la cabecera (la de los mensajes)
    ts_ms: int  # open_time, ya en ms
    reason: str
    raw: str  # la fila del CSV unida por comas: la linea original (los dumps no llevan comillas)


_QUARANTINE_COLS: Final = (
    "venue, symbol, timeframe, ts_ms, dataset, filename, row_num, reason, raw_row, quarantined_at_ms"
)


def insert_quarantine(
    conn: sqlite3.Connection,
    venue: str,
    symbol: str,
    dataset: str,
    rows: Sequence[QuarantinedRow],
    *,
    now_ms: int,
) -> None:
    """
    Registra filas en cuarentena DENTRO de la transaccion de quien llama: va
    junto con la fila de `ingest_log` del archivo, asi un archivo tiene su
    cuarentena registrada si y solo si figura como ingerido. Sin ON CONFLICT:
    con esa atomicidad un duplicado es un bug, y tiene que hacer ruido.
    """
    if not conn.in_transaction:
        raise RuntimeError("insert_quarantine corre dentro de la transaccion de quien llama")
    conn.executemany(
        f"INSERT INTO candle_quarantine ({_QUARANTINE_COLS}) VALUES (?, ?, '{BASE_TF}', ?, ?, ?, ?, ?, ?, ?)",
        [(venue, symbol, q.ts_ms, dataset, q.filename, q.row, q.reason, q.raw, now_ms) for q in rows],
    )


def read_quarantine(conn: sqlite3.Connection, venue: str, symbol: str) -> list[QuarantinedRow]:
    """Las filas en cuarentena de una serie, de todas las corridas, por minuto y archivo."""
    rows = conn.execute(
        "SELECT filename, row_num, ts_ms, reason, raw_row FROM candle_quarantine"
        " WHERE venue = ? AND symbol = ? AND timeframe = ? ORDER BY ts_ms, filename, row_num",
        (venue, symbol, BASE_TF),
    )
    return [QuarantinedRow(*r) for r in rows]


def count_quarantined(conn: sqlite3.Connection) -> int:
    """Filas en `candle_quarantine`, de todas las series y corridas."""
    return conn.execute("SELECT count(*) FROM candle_quarantine").fetchone()[0]


def iter_candles(
    conn: sqlite3.Connection, venue: str, symbol: str, start_ms: int, end_ms: int
) -> Iterator[Candle]:
    """Velas de `[start_ms, end_ms)` como enteros exactos. Sin float en el camino."""
    for row in conn.execute(_SELECT_SQL, (venue, symbol, start_ms, end_ms)):
        yield Candle(*row)


# Columnas del OHLCV entero (`_exact_frame`), en 1e-8: lo que necesita el venue simulado.
EXACT_FIELDS: Final = ("open", "high", "low", "close", "volume")


def _read_array(
    conn: sqlite3.Connection, venue: str, symbol: str, start_ms: int, end_ms: int
) -> tuple[np.ndarray, np.ndarray]:
    """
    Velas de `[start_ms, end_ms)` como enteros: `(ts_ms, valores)`.

    `ts_ms` es `int64` de forma `(n,)`; `valores`, `int64` de forma
    `(n, len(_VALUE_FIELDS))` en el orden de `_VALUE_FIELDS`, sin escalar ni
    redondear: lo que guarda el store.
    """
    rows = conn.execute(_SELECT_SQL, (venue, symbol, start_ms, end_ms)).fetchall()
    arr = np.array([tuple(r) for r in rows], dtype=np.int64).reshape(len(rows), len(CANDLE_FIELDS))
    return arr[:, 0], arr[:, 1:]


def _candle_index(ts: np.ndarray) -> pd.DatetimeIndex:
    return pd.DatetimeIndex(pd.to_datetime(ts, unit="ms", utc=True), name="ts")


def _float_frame(index: pd.DatetimeIndex, values: np.ndarray) -> pd.DataFrame:
    """El frame de `read_candles` desde el arreglo de `_read_array`."""
    data: dict[str, np.ndarray] = {}
    for j, name in enumerate(_VALUE_FIELDS):
        col = values[:, j]
        data[name] = col if name == "trades" else col / SCALE
    return pd.DataFrame(data, index=index)


def _exact_frame(index: pd.DatetimeIndex, values: np.ndarray) -> pd.DataFrame:
    """OHLCV `int64` en 1e-8 desde el arreglo de `_read_array`, sin pasar por float."""
    data = {name: np.ascontiguousarray(values[:, _VALUE_FIELDS.index(name)]) for name in EXACT_FIELDS}
    return pd.DataFrame(data, index=index)


def read_candles(
    conn: sqlite3.Connection, venue: str, symbol: str, start_ms: int, end_ms: int
) -> pd.DataFrame:
    """
    Velas de `[start_ms, end_ms)` como DataFrame para indicadores.

    Indice `DatetimeIndex` UTC etiquetado por apertura. Precios y volumenes en
    `float64` (division por SCALE); `trades` en `int64`, sin dividir.
    """
    ts, values = _read_array(conn, venue, symbol, start_ms, end_ms)
    return _float_frame(_candle_index(ts), values)


def series_bounds(conn: sqlite3.Connection, venue: str, symbol: str) -> tuple[int, int] | None:
    """(primer, ultimo) `ts_ms` almacenado, ambos inclusivos; None si la serie esta vacia."""
    row = conn.execute(
        "SELECT min(ts_ms), max(ts_ms) FROM candles WHERE venue = ? AND symbol = ? AND timeframe = ?",
        (venue, symbol, BASE_TF),
    ).fetchone()
    return None if row[0] is None else (row[0], row[1])


_EPOCH: Final = date(1970, 1, 1)
_DAY_MS: Final = 86_400_000
_DAY_PROBE_SQL: Final = (
    f"SELECT 1 FROM candles WHERE venue = ? AND symbol = ? AND timeframe = '{BASE_TF}' "
    "AND ts_ms >= ? AND ts_ms < ? LIMIT 1"
)


def days_with_candles(
    conn: sqlite3.Connection, venue: str, symbol: str, start_day: date, end_day: date
) -> set[date]:
    """
    Los dias UTC de `[start_day, end_day)` en que la serie tiene AL MENOS una vela.

    Un dia por consulta, con `LIMIT 1` sobre la clave (venue, symbol, timeframe,
    ts_ms): cada una es una busqueda en el indice, no un recorrido de las 1440
    velas del dia. Un mes cuesta ~30 busquedas aunque la tabla tenga decenas de
    millones de filas. Esta pensada para rangos de un mes; un rango de anios
    hace una consulta por dia.
    """
    if start_day > end_day:
        raise ValueError(f"start_day {start_day} posterior a end_day {end_day}")
    found: set[date] = set()
    n_days = (end_day - start_day).days
    for offset in range(n_days):
        day = date.fromordinal(start_day.toordinal() + offset)
        lo = (day - _EPOCH).days * _DAY_MS
        if conn.execute(_DAY_PROBE_SQL, (venue, symbol, lo, lo + _DAY_MS)).fetchone() is not None:
            found.add(day)
    return found
