"""
Series diarias externas: la serie larga de oro (F1.8) y el set de validacion
cruzada (F1.9). Van en `external.db`, separada de las velas de Binance (D3).

Fuentes:
- `stooq`: archivo bajado a mano (la web tiene CAPTCHA) en
  `raw_dir/stooq/<symbol en minusculas>_d.csv`.
- `fred`: `fredgraph.csv` por red, via el `Fetcher` inyectado.
- `csv`: cualquier archivo con `date,open,high,low,close`, en
  `raw_dir/csv/<symbol en minusculas>_d.csv` (cruce de control del oro).

Una serie guarda UNA frecuencia: diaria. Lo anterior a `daily_since` (el oro
de Stooq trae puntos trimestrales desde 1793 y mensuales hasta 1969) se
descarta y se cuenta; desde ahi, un salto de mas de `max_gap_days` dias
corridos es error. Un dia sin dato no existe en la salida: no hay NaN.

Sin volumen: `external_daily` no lo guarda. Si el archivo trae `Volume`, se
ignora.
"""

from __future__ import annotations

import csv
import hashlib
import io
import sqlite3
from collections.abc import Sequence
from dataclasses import astuple, dataclass
from datetime import date
from pathlib import Path
from typing import TYPE_CHECKING, Final

import numpy as np
import pandas as pd

from sr_aurum.data.candles import CandleInvalid, InsertReport, to_scaled
from sr_aurum.data.download import DumpFormatError, Fetcher, FetchError

if TYPE_CHECKING:
    from sr_aurum.data.manifest import ExternalSeries

FRED_CSV_URL: Final = "https://fred.stlouisfed.org/graph/fredgraph.csv"
DEFAULT_MAX_GAP_DAYS: Final = 10
_DAY_MS: Final = 86_400_000
_EPOCH: Final = date(1970, 1, 1)


@dataclass(frozen=True, slots=True)
class DailyBar:
    date_ms: int  # medianoche UTC del dia calendario que dice la fuente
    open: int | None  # unidades 1e-8; None si la fuente solo da cierre (FRED)
    high: int | None
    low: int | None
    close: int  # puede ser negativo: WTI, 20-abr-2020


@dataclass(frozen=True, slots=True)
class DailySelection:
    bars: list[DailyBar]
    rows_discarded: int  # filas previas a daily_since


class ExternalFrequencyError(ValueError):
    """Filas que no son diarias dentro de la serie: un salto mayor al permitido."""


class ExternalConflict(RuntimeError):
    """Mismo dia con distinto valor (por ejemplo, una revision de FRED). Nunca se pisa."""


def _date_ms(text: str, *, where: str) -> int:
    """Medianoche UTC del dia calendario del texto, sin conversion de zona."""
    try:
        d = date.fromisoformat(text.strip())
    except ValueError:
        raise DumpFormatError(f"{where}: fecha invalida {text!r}") from None
    return (d - _EPOCH).days * _DAY_MS


def _ms_date(ms: int) -> date:
    return date.fromordinal(_EPOCH.toordinal() + ms // _DAY_MS)


def _scaled(text: str, *, field: str, where: str) -> int:
    try:
        return to_scaled(text, field=field)
    except CandleInvalid as e:
        raise DumpFormatError(f"{where}: {e}") from None


# ---------------------------------------------------------------------------
# Parseo
# ---------------------------------------------------------------------------

_OHLC: Final = ("open", "high", "low", "close")


def parse_stooq_csv(text: str, *, name: str = "stooq") -> list[DailyBar]:
    """
    `Date,Open,High,Low,Close[,Volume]` (tambien en minusculas, para `csv`).

    `Volume` se acepta y se ignora. Una fila sin ningun valor es un dia sin
    dato: no existe en la salida. Una fila con cierre pero sin apertura,
    maximo y minimo queda con esos tres en None; con solo algunos, es error.
    Devuelve todas las filas: el recorte a la parte diaria es `select_daily`.
    """
    rows = [r for r in csv.reader(io.StringIO(text)) if r]
    if not rows:
        raise DumpFormatError(f"{name}: archivo vacio")
    header = [h.strip().lower() for h in rows[0]]
    expected = ["date", *_OHLC]
    if header[:5] != expected or header[5:] not in ([], ["volume"]):
        raise DumpFormatError(
            f"{name}: cabecera {rows[0]!r}; se espera Date,Open,High,Low,Close y opcionalmente Volume"
        )
    bars: list[DailyBar] = []
    for i, r in enumerate(rows[1:], start=2):
        where = f"{name} fila {i}"
        if len(r) != len(header):
            raise DumpFormatError(f"{where}: {len(r)} columnas, se esperan {len(header)}")
        values = {k: v.strip() for k, v in zip(_OHLC, r[1:5], strict=True)}
        if not any(values.values()):
            continue  # dia sin dato
        if not values["close"]:
            raise DumpFormatError(f"{where}: sin cierre")
        present = [values[k] != "" for k in ("open", "high", "low")]
        if any(present) and not all(present):
            raise DumpFormatError(f"{where}: OHLC parcial {values}")
        o, h, lo = (
            (_scaled(values[k], field=k, where=where) for k in ("open", "high", "low"))
            if all(present)
            else (None, None, None)
        )
        c = _scaled(values["close"], field="close", where=where)
        if o is not None and not (h >= lo and h >= o and h >= c and lo <= o and lo <= c):
            raise DumpFormatError(f"{where}: OHLC incoherente {values}")
        bars.append(DailyBar(_date_ms(r[0], where=where), o, h, lo, c))
    _check_increasing(bars, name)
    return bars


def parse_fred_csv(text: str, *, series_id: str) -> list[DailyBar]:
    """
    `observation_date,<ID>` (o `DATE,<ID>` en archivos viejos). `.` o vacio
    es un dia sin dato: la fila no existe en la salida.
    """
    rows = [r for r in csv.reader(io.StringIO(text)) if r]
    if not rows:
        raise DumpFormatError(f"fred {series_id}: archivo vacio")
    header = [h.strip() for h in rows[0]]
    if len(header) != 2 or header[0].lower() not in ("observation_date", "date") or header[1] != series_id:
        raise DumpFormatError(
            f"fred {series_id}: cabecera {rows[0]!r}; se espera observation_date,{series_id}"
        )
    bars: list[DailyBar] = []
    for i, r in enumerate(rows[1:], start=2):
        where = f"fred {series_id} fila {i}"
        if len(r) != 2:
            raise DumpFormatError(f"{where}: {len(r)} columnas, se esperan 2")
        value = r[1].strip()
        if value in ("", "."):
            continue
        bars.append(
            DailyBar(
                _date_ms(r[0], where=where), None, None, None, _scaled(value, field=series_id, where=where)
            )
        )
    _check_increasing(bars, f"fred {series_id}")
    return bars


def _check_increasing(bars: Sequence[DailyBar], name: str) -> None:
    for a, b in zip(bars, bars[1:], strict=False):
        if b.date_ms <= a.date_ms:
            raise DumpFormatError(
                f"{name}: fechas duplicadas o desordenadas: {_ms_date(a.date_ms)}, {_ms_date(b.date_ms)}"
            )


def select_daily(
    bars: Sequence[DailyBar],
    *,
    series: str,
    daily_since: date | None,
    max_gap_days: int = DEFAULT_MAX_GAP_DAYS,
) -> DailySelection:
    """
    La parte diaria de la serie. Descarta (y cuenta) lo anterior a
    `daily_since`; desde ahi, un salto de mas de `max_gap_days` dias corridos
    es `ExternalFrequencyError` con la serie y las dos fechas. Sin
    `daily_since`, la serie entera tiene que ser diaria.
    """
    if max_gap_days <= 0:
        raise ValueError(f"max_gap_days debe ser positivo: {max_gap_days}")
    cut = None if daily_since is None else (daily_since - _EPOCH).days * _DAY_MS
    kept = list(bars) if cut is None else [b for b in bars if b.date_ms >= cut]
    for a, b in zip(kept, kept[1:], strict=False):
        gap = (b.date_ms - a.date_ms) // _DAY_MS
        if gap > max_gap_days:
            raise ExternalFrequencyError(
                f"{series}: salto de {gap} dias entre {_ms_date(a.date_ms)} y {_ms_date(b.date_ms)} "
                f"(maximo {max_gap_days}); si antes no es diaria, declarar daily_since"
            )
    return DailySelection(bars=kept, rows_discarded=len(bars) - len(kept))


# ---------------------------------------------------------------------------
# Red
# ---------------------------------------------------------------------------


def fred_url(series_id: str) -> str:
    return f"{FRED_CSV_URL}?id={series_id}"


def fetch_fred(series_id: str, *, http: Fetcher) -> tuple[list[DailyBar], str]:
    """(barras, sha256 de la respuesta). Un 404 es error: la serie no existe."""
    payload = http(fred_url(series_id))
    if payload is None:
        raise FetchError(f"fred {series_id}: 404")
    return parse_fred_csv(payload.decode("utf-8"), series_id=series_id), hashlib.sha256(payload).hexdigest()


# ---------------------------------------------------------------------------
# Store
# ---------------------------------------------------------------------------

_INSERT_SQL: Final = (
    "INSERT INTO external_daily (source, symbol, date_ms, open, high, low, close)"
    " VALUES (?, ?, ?, ?, ?, ?, ?) ON CONFLICT DO NOTHING"
)
_SELECT_SQL: Final = (
    "SELECT date_ms, open, high, low, close FROM external_daily"
    " WHERE source = ? AND symbol = ? AND date_ms >= ? AND date_ms < ? ORDER BY date_ms"
)
_META_SQL: Final = (
    "INSERT INTO external_meta (source, symbol, name, kind, role, file_sha256, fetched_at_ms,"
    " daily_since, rows_discarded, publication_lag_days) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)"
    " ON CONFLICT (source, symbol) DO UPDATE SET name = excluded.name, kind = excluded.kind,"
    " role = excluded.role, file_sha256 = excluded.file_sha256, fetched_at_ms = excluded.fetched_at_ms,"
    " daily_since = excluded.daily_since, rows_discarded = excluded.rows_discarded,"
    " publication_lag_days = excluded.publication_lag_days"
)


def insert_daily(
    conn: sqlite3.Connection,
    bars: Sequence[DailyBar],
    *,
    meta: ExternalSeries,
    file_sha256: str | None,
    fetched_at_ms: int,
    rows_discarded: int,
) -> InsertReport:
    """
    Alta de barras y metadatos en una transaccion. ON CONFLICT DO NOTHING; un
    dia ya guardado con otro valor lanza `ExternalConflict` (rollback). El
    reemplazo explicito de revisiones queda para cuando aparezca una real
    (seccion 8 del diseño).
    """
    if conn.in_transaction:
        raise RuntimeError("insert_daily maneja su propia transaccion; hay una abierta")
    series = f"{meta.source}:{meta.symbol}"
    before = conn.total_changes
    try:
        conn.execute("BEGIN")
        conn.executemany(_INSERT_SQL, [(meta.source, meta.symbol, *astuple(b)) for b in bars])
        n_new = conn.total_changes - before
        if n_new < len(bars):
            lo = min(b.date_ms for b in bars)
            hi = max(b.date_ms for b in bars) + 1
            stored = {r[0]: tuple(r) for r in conn.execute(_SELECT_SQL, (meta.source, meta.symbol, lo, hi))}
            for b in bars:
                if stored.get(b.date_ms) != astuple(b):
                    raise ExternalConflict(
                        f"{series} {_ms_date(b.date_ms)}: guardado={stored.get(b.date_ms)} nuevo={astuple(b)}"
                    )
        conn.execute(
            _META_SQL,
            (
                meta.source,
                meta.symbol,
                meta.name,
                meta.kind,
                meta.role,
                file_sha256,
                fetched_at_ms,
                None if meta.daily_since is None else meta.daily_since.isoformat(),
                rows_discarded,
                meta.publication_lag_days,
            ),
        )
        conn.commit()
    except BaseException:
        conn.rollback()
        raise
    return InsertReport(inserted=n_new, skipped_identical=len(bars) - n_new)


def read_daily(
    conn: sqlite3.Connection, source: str, symbol: str, start_ms: int, end_ms: int
) -> pd.DataFrame:
    """
    Barras DISPONIBLES en `[start_ms, end_ms)`, indexadas por disponibilidad.

    El dato fechado `d` esta disponible recien en `d + publication_lag_days`
    (00:00 UTC): ese es el indice (`available_at`), y el rango se aplica sobre
    el. Siempre, sin opcion de apagarlo: leer por fecha de la fuente seria
    look-ahead. La fecha de la fuente queda en la columna `date`, para auditar.

    Enteros escalados (1e-8): open/high/low Int64 nullable, close int64.
    `attrs` lleva `kind` (un rendimiento o un nivel no se trata como precio sin
    decirlo) y `publication_lag_days`.
    """
    meta = conn.execute(
        "SELECT kind, publication_lag_days FROM external_meta WHERE source = ? AND symbol = ?",
        (source, symbol),
    ).fetchone()
    if meta is None:
        raise KeyError(f"serie externa desconocida: {source}:{symbol}")
    kind, lag_days = meta[0], meta[1]
    lag_ms = lag_days * _DAY_MS
    rows = conn.execute(_SELECT_SQL, (source, symbol, start_ms - lag_ms, end_ms - lag_ms)).fetchall()
    # Array int64 y no lista: con una lista vacia, to_datetime ignora unit y da segundos.
    dates = np.array([r[0] for r in rows], dtype=np.int64)
    df = pd.DataFrame(
        {
            "date": pd.to_datetime(dates, unit="ms", utc=True),
            "open": pd.array([r[1] for r in rows], dtype="Int64"),
            "high": pd.array([r[2] for r in rows], dtype="Int64"),
            "low": pd.array([r[3] for r in rows], dtype="Int64"),
            "close": pd.array([r[4] for r in rows], dtype="int64"),
        },
        index=pd.DatetimeIndex(pd.to_datetime(dates + lag_ms, unit="ms", utc=True), name="available_at"),
    )
    df.attrs["kind"] = kind
    df.attrs["publication_lag_days"] = lag_days
    return df


def available_bars(bars: Sequence[DailyBar], *, lag_days: int, now_ms: int) -> tuple[list[DailyBar], int]:
    """
    (barras disponibles en `now_ms`, cuantas se descartaron). Una barra fechada
    `d` no esta disponible si `d + lag_days > now`: por ejemplo, la sesion en
    curso de un CSV de Stooq bajado con el mercado abierto. No entra al store:
    su valor todavia no es el cierre.
    """
    lag_ms = lag_days * _DAY_MS
    kept = [b for b in bars if b.date_ms + lag_ms <= now_ms]
    return kept, len(bars) - len(kept)


# ---------------------------------------------------------------------------
# Sincronizacion
# ---------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class ExternalReport:
    source: str
    symbol: str
    inserted: int
    skipped_identical: int
    rows_discarded: int  # previas a daily_since
    rows_not_yet_available: int  # fecha + publication_lag_days > now
    first_date: date | None
    last_date: date | None


@dataclass(frozen=True, slots=True)
class ExternalFailure:
    source: str
    symbol: str
    error_type: str
    message: str


@dataclass(frozen=True, slots=True)
class ExternalSyncResult:
    reports: list[ExternalReport]
    pending: list[str]  # archivos manuales que todavia no estan en raw_dir [SANTI]
    failures: list[ExternalFailure]


# Errores de datos o de red de UNA serie; cualquier otro corta la corrida
# (mismo criterio que sync_universe).
_SERIES_ERRORS: Final = (DumpFormatError, ExternalFrequencyError, ExternalConflict, FetchError)


def local_path(meta: ExternalSeries, raw_dir: Path) -> Path:
    """`raw_dir/<source>/<symbol en minusculas>_d.csv`, el nombre con que baja Stooq."""
    return Path(raw_dir) / meta.source / f"{meta.symbol.lower()}_d.csv"


def sync_external(
    conn: sqlite3.Connection,
    manifest: Sequence[ExternalSeries],
    *,
    raw_dir: Path,
    http: Fetcher,
    now_ms: int,
) -> ExternalSyncResult:
    reports: list[ExternalReport] = []
    pending: list[str] = []
    failures: list[ExternalFailure] = []
    for meta in manifest:
        series = f"{meta.source}:{meta.symbol}"
        try:
            if meta.source == "fred":
                bars, sha = fetch_fred(meta.symbol, http=http)
            else:
                path = local_path(meta, raw_dir)
                if not path.exists():
                    pending.append(f"{series}: falta {path} (descarga manual)")
                    continue
                data = path.read_bytes()
                sha = hashlib.sha256(data).hexdigest()
                bars = parse_stooq_csv(data.decode("utf-8"), name=series)
            sel = select_daily(
                bars, series=series, daily_since=meta.daily_since, max_gap_days=meta.max_gap_days
            )
            kept, not_yet = available_bars(sel.bars, lag_days=meta.publication_lag_days, now_ms=now_ms)
            rep = insert_daily(
                conn,
                kept,
                meta=meta,
                file_sha256=sha,
                fetched_at_ms=now_ms,
                rows_discarded=sel.rows_discarded,
            )
        except _SERIES_ERRORS as exc:
            failures.append(ExternalFailure(meta.source, meta.symbol, type(exc).__name__, str(exc)))
            continue
        reports.append(
            ExternalReport(
                source=meta.source,
                symbol=meta.symbol,
                inserted=rep.inserted,
                skipped_identical=rep.skipped_identical,
                rows_discarded=sel.rows_discarded,
                rows_not_yet_available=not_yet,
                first_date=_ms_date(kept[0].date_ms) if kept else None,
                last_date=_ms_date(kept[-1].date_ms) if kept else None,
            )
        )
    return ExternalSyncResult(reports=reports, pending=pending, failures=failures)
