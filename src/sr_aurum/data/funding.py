"""
Historico de funding de los perpetuos, con los timestamps reales (F1.7).

Origen: la API publica de futuros USD-M, sin firma (D7):
- `GET /fapi/v1/fundingRate`: eventos pasados, paginados de a 1000.
- `GET /fapi/v1/fundingInfo`: intervalo, cap y floor vigentes, SOLO para los
  simbolos con ajustes. Un simbolo ausente no es error.

El intervalo historico no se asume ni se guarda como constante: se deriva de
la diferencia entre `fundingTime` consecutivos (`intervals`). El primer evento
de una serie no tiene intervalo previo.

Regla adelantada de F2.7: un campo obligatorio faltante o no parseable falla.
Nunca un `.get(..., 0)` sobre `fundingRate`: un cero contable inventado es
peor que un error.
"""

from __future__ import annotations

import json
import sqlite3
import urllib.parse
from collections.abc import Collection, Sequence
from dataclasses import astuple, dataclass
from typing import TYPE_CHECKING, Any, Final

import numpy as np
import pandas as pd

from sr_aurum.data.candles import CandleInvalid, InsertReport, insert_new_rows, to_scaled
from sr_aurum.data.download import Fetcher, FetchError, SeriesFailure
from sr_aurum.data.timeframes import day_ms

if TYPE_CHECKING:
    from sr_aurum.data.manifest import UniverseEntry

FAPI_BASE: Final = "https://fapi.binance.com"
PAGE_LIMIT: Final = 1000
FUNDING_VENUE: Final = "usdm_perp"  # spot no paga funding (el esquema lo fuerza)
_HOUR_MS: Final = 3_600_000
_ALLOWED_INTERVALS: Final = (1, 2, 4, 8)  # mismo dominio que el CHECK de funding_info


@dataclass(frozen=True, slots=True)
class FundingEvent:
    funding_time_ms: int
    rate: int  # unidades 1e-8 (0.0001 -> 10_000), con signo
    mark_price: int | None  # unidades 1e-8; None si la API no lo trae


@dataclass(frozen=True, slots=True)
class FundingInfo:
    symbol: str
    interval_hours: int
    rate_cap: int | None  # unidades 1e-8
    rate_floor: int | None


class FundingResponseError(ValueError):
    """Campo faltante, tipo raro, simbolo ajeno, timestamps no crecientes o fuera de rango.

    Nada se inserta.
    """


class FundingConflict(RuntimeError):
    """Mismo evento (simbolo, fundingTime) con distinto contenido. Nunca se pisa."""


# ---------------------------------------------------------------------------
# Parseo
# ---------------------------------------------------------------------------


class _JsonNumber(str):
    """Un numero decimal JSON, conservado como su texto: nunca pasa por float."""


def _load_json(payload: bytes | None, what: str) -> Any:
    if payload is None:
        raise FundingResponseError(f"{what}: 404")
    try:
        return json.loads(payload, parse_float=_JsonNumber)
    except (ValueError, UnicodeDecodeError) as e:
        raise FundingResponseError(f"{what}: JSON invalido: {e}") from None


def _scaled_text(value: Any, *, field: str, where: str) -> int:
    # Binance manda los decimales como texto. Un numero JSON (o cualquier otro
    # tipo) es un cambio de formato de la API: falla, no se acepta en silencio.
    if not isinstance(value, str) or isinstance(value, _JsonNumber) or not value.strip():
        raise FundingResponseError(f"{where}: {field} vacio o de tipo {type(value).__name__}: {value!r}")
    try:
        return to_scaled(value, field=field)
    except CandleInvalid as e:
        raise FundingResponseError(f"{where}: {e}") from None


def _int_field(obj: dict, field: str, *, where: str) -> int:
    value = obj.get(field)
    if type(value) is not int:
        raise FundingResponseError(f"{where}: {field} ausente o no entero: {value!r}")
    return value


def parse_funding_page(payload: bytes | None, *, symbol: str) -> list[FundingEvent]:
    """
    Una pagina de `/fapi/v1/fundingRate`.

    `symbol`, `fundingTime` y `fundingRate` son obligatorios; un `symbol`
    distinto del pedido es error. `markPrice` puede faltar o venir como ""
    en datos viejos: solo en ese campo eso es NULL. Timestamps estrictamente
    crecientes dentro de la pagina.
    """
    data = _load_json(payload, f"fundingRate {symbol}")
    if not isinstance(data, list):
        raise FundingResponseError(f"fundingRate {symbol}: se espera una lista, no {type(data).__name__}")
    events: list[FundingEvent] = []
    for i, obj in enumerate(data):
        where = f"fundingRate {symbol} item {i}"
        if not isinstance(obj, dict):
            raise FundingResponseError(f"{where}: no es un objeto")
        if obj.get("symbol") != symbol:
            raise FundingResponseError(f"{where}: symbol {obj.get('symbol')!r}, se pidio {symbol!r}")
        t = _int_field(obj, "fundingTime", where=where)
        if "fundingRate" not in obj:
            raise FundingResponseError(f"{where}: falta fundingRate")
        rate = _scaled_text(obj["fundingRate"], field="fundingRate", where=where)
        mark_raw = obj.get("markPrice")
        mark = (
            None
            if mark_raw is None or mark_raw == ""
            else _scaled_text(mark_raw, field="markPrice", where=where)
        )
        if events and t <= events[-1].funding_time_ms:
            raise FundingResponseError(f"{where}: fundingTime {t} no creciente")
        events.append(FundingEvent(t, rate, mark))
    return events


def parse_funding_info(payload: bytes | None) -> list[FundingInfo]:
    """`/fapi/v1/fundingInfo`: solo trae los simbolos con ajustes."""
    data = _load_json(payload, "fundingInfo")
    if not isinstance(data, list):
        raise FundingResponseError(f"fundingInfo: se espera una lista, no {type(data).__name__}")
    out: list[FundingInfo] = []
    for i, obj in enumerate(data):
        where = f"fundingInfo item {i}"
        if not isinstance(obj, dict) or not isinstance(obj.get("symbol"), str):
            raise FundingResponseError(f"{where}: sin symbol")
        hours = _int_field(obj, "fundingIntervalHours", where=where)
        if hours not in _ALLOWED_INTERVALS:
            raise FundingResponseError(f"{where}: intervalo {hours}h fuera de {_ALLOWED_INTERVALS}")
        cap = obj.get("adjustedFundingRateCap")
        floor = obj.get("adjustedFundingRateFloor")
        out.append(
            FundingInfo(
                symbol=obj["symbol"],
                interval_hours=hours,
                rate_cap=None
                if cap is None
                else _scaled_text(cap, field="adjustedFundingRateCap", where=where),
                rate_floor=None
                if floor is None
                else _scaled_text(floor, field="adjustedFundingRateFloor", where=where),
            )
        )
    return out


# ---------------------------------------------------------------------------
# Red
# ---------------------------------------------------------------------------


def funding_rate_url(symbol: str, start_ms: int, end_ms: int) -> str:
    query = urllib.parse.urlencode(
        {"symbol": symbol, "startTime": start_ms, "endTime": end_ms, "limit": PAGE_LIMIT}
    )
    return f"{FAPI_BASE}/fapi/v1/fundingRate?{query}"


def fetch_funding_history(symbol: str, start_ms: int, end_ms: int, *, http: Fetcher) -> list[FundingEvent]:
    """
    Eventos de `[start_ms, end_ms]` (la API trata `endTime` como inclusivo).

    Pagina avanzando `startTime` al ultimo `fundingTime + 1`, nunca al mismo
    valor: repetirlo pediria de nuevo el ultimo evento. Se detiene con una
    pagina de menos de 1000 o al pasar `end_ms`. Timestamps no crecientes
    entre paginas, o un evento fuera de `[start_ms, end_ms]` (la API ignoro el
    rango): `FundingResponseError`. Un evento fuera de rango no se descarta en
    silencio: entraria al store y moveria el borde desde el que se rellena.
    """
    events: list[FundingEvent] = []
    start = start_ms
    while start <= end_ms:
        page = parse_funding_page(http(funding_rate_url(symbol, start, end_ms)), symbol=symbol)
        if page and events and page[0].funding_time_ms <= events[-1].funding_time_ms:
            raise FundingResponseError(
                f"fundingRate {symbol}: pagina que empieza en {page[0].funding_time_ms}, "
                f"no posterior al ultimo evento {events[-1].funding_time_ms}"
            )
        for ev in page:
            if not start_ms <= ev.funding_time_ms <= end_ms:
                raise FundingResponseError(
                    f"fundingRate {symbol}: evento con fundingTime {ev.funding_time_ms} fuera del "
                    f"rango pedido [{start_ms}, {end_ms}]"
                )
        events.extend(page)
        if len(page) < PAGE_LIMIT:
            break
        start = page[-1].funding_time_ms + 1
    return events


def fetch_funding_info(*, http: Fetcher) -> list[FundingInfo]:
    return parse_funding_info(http(f"{FAPI_BASE}/fapi/v1/fundingInfo"))


# ---------------------------------------------------------------------------
# Store
# ---------------------------------------------------------------------------

_INSERT_SQL: Final = (
    "INSERT INTO funding (venue, symbol, funding_time_ms, rate, mark_price) VALUES (?, ?, ?, ?, ?)"
    " ON CONFLICT DO NOTHING"
)
_SELECT_SQL: Final = (
    "SELECT funding_time_ms, rate, mark_price FROM funding"
    " WHERE venue = ? AND symbol = ? AND funding_time_ms >= ? AND funding_time_ms < ?"
    " ORDER BY funding_time_ms"
)


def insert_funding(
    conn: sqlite3.Connection, venue: str, symbol: str, events: Sequence[FundingEvent]
) -> InsertReport:
    """
    Alta de eventos en una transaccion, mismo patron que las velas: ON
    CONFLICT DO NOTHING, y un evento repetido con distinto contenido lanza
    `FundingConflict` (rollback). Nunca REPLACE.
    """
    if conn.in_transaction:
        raise RuntimeError("insert_funding maneja su propia transaccion; hay una abierta")
    if not events:
        return InsertReport(inserted=0, skipped_identical=0)
    try:
        conn.execute("BEGIN")
        n_new, conflict = insert_new_rows(
            conn, _INSERT_SQL, _SELECT_SQL, (venue, symbol), [astuple(e) for e in events]
        )
        if conflict is not None:
            raise FundingConflict(
                f"{venue} {symbol} fundingTime={conflict.key}: "
                f"almacenado={conflict.stored} nuevo={conflict.new}"
            )
        conn.commit()
    except BaseException:
        conn.rollback()
        raise
    return InsertReport(inserted=n_new, skipped_identical=len(events) - n_new)


def insert_funding_info(
    conn: sqlite3.Connection, venue: str, infos: Sequence[FundingInfo], fetched_at_ms: int
) -> int:
    """Una fila por simbolo con ajustes, fechada. Los ausentes no se inventan."""
    with conn:
        conn.executemany(
            "INSERT INTO funding_info (venue, symbol, fetched_at_ms, interval_hours, rate_cap, rate_floor)"
            " VALUES (?, ?, ?, ?, ?, ?)",
            [(venue, i.symbol, fetched_at_ms, i.interval_hours, i.rate_cap, i.rate_floor) for i in infos],
        )
    return len(infos)


def read_funding(
    conn: sqlite3.Connection, venue: str, symbol: str, start_ms: int, end_ms: int
) -> pd.DataFrame:
    """
    Eventos de `[start_ms, end_ms)`. Indice UTC por `fundingTime` real.

    `rate` y `mark_price` quedan en enteros escalados (1e-8): el funding es
    dinero, y la Fase 4 lo aplica con Decimal. `mark_price` es Int64 nullable.
    """
    rows = conn.execute(_SELECT_SQL, (venue, symbol, start_ms, end_ms)).fetchall()
    times = [r[0] for r in rows]
    return pd.DataFrame(
        {
            "rate": pd.array([r[1] for r in rows], dtype="int64"),
            "mark_price": pd.array([r[2] for r in rows], dtype="Int64"),
        },
        index=pd.DatetimeIndex(pd.to_datetime(times, unit="ms", utc=True), name="funding_time"),
    )


def intervals(conn: sqlite3.Connection, venue: str, symbol: str) -> pd.DataFrame:
    """
    Por evento: horas desde el evento anterior. El primer evento de la serie
    no tiene anterior y queda en NaN: no se asumen 8 horas.
    """
    times = np.array(
        [
            r[0]
            for r in conn.execute(
                "SELECT funding_time_ms FROM funding WHERE venue = ? AND symbol = ? ORDER BY funding_time_ms",
                (venue, symbol),
            )
        ],  # fmt: skip
        dtype=np.int64,
    )
    hours = np.full(len(times), np.nan)
    if len(times) > 1:
        hours[1:] = np.diff(times) / _HOUR_MS
    return pd.DataFrame(
        {"funding_time_ms": times, "hours": hours},
        index=pd.DatetimeIndex(pd.to_datetime(times, unit="ms", utc=True), name="funding_time"),
    )


def interval_changes(conn: sqlite3.Connection, venue: str, symbol: str) -> pd.DataFrame:
    """
    Tramos de intervalo constante: (desde, hasta, horas). `desde` es el evento
    que abre el primer intervalo del tramo y `hasta` el ultimo evento del
    tramo. Las horas se redondean a la hora entera: los `fundingTime` reales
    traen milisegundos de mas.
    """
    iv = intervals(conn, venue, symbol)
    rows: list[tuple[int, int, int]] = []
    times = iv["funding_time_ms"].to_numpy()
    hours = iv["hours"].to_numpy()
    for i in range(1, len(times)):
        h = int(round(hours[i]))
        if rows and rows[-1][2] == h:
            rows[-1] = (rows[-1][0], int(times[i]), h)
        else:
            rows.append((int(times[i - 1]), int(times[i]), h))
    return pd.DataFrame(rows, columns=["from_ms", "to_ms", "hours"])


def _funding_bounds(conn: sqlite3.Connection, venue: str, symbol: str) -> tuple[int | None, int | None]:
    """(primer, ultimo) `funding_time_ms` almacenado; (None, None) sin eventos."""
    first, last = conn.execute(
        "SELECT min(funding_time_ms), max(funding_time_ms) FROM funding WHERE venue = ? AND symbol = ?",
        (venue, symbol),
    ).fetchone()
    return first, last


def _sync_ranges(
    first_ms: int | None, last_ms: int | None, *, since_ms: int, now_ms: int
) -> list[tuple[int, int]]:
    """
    Rangos `[desde, hasta]` a pedir (inclusivos, como `endTime` de la API):
    sin eventos, `[since, now]`; con eventos, hacia atras
    `[since, primero - 1]` y hacia adelante `[ultimo + 1, now]`. Un rango
    con `desde > hasta` no se pide.
    """
    if first_ms is None or last_ms is None:
        candidates = [(since_ms, now_ms)]
    else:
        candidates = [(since_ms, min(first_ms - 1, now_ms)), (last_ms + 1, now_ms)]
    return [(a, b) for a, b in candidates if a <= b]


def sync_funding(
    conn: sqlite3.Connection, symbol: str, *, since_ms: int, http: Fetcher, now_ms: int
) -> InsertReport:
    """
    Trae lo que falta de `[since_ms, now_ms]` por los dos bordes de lo
    almacenado: hacia atras, de `since_ms` al primer evento (lo que falta
    cuando el `since` del universo se adelanto despues de una sincronizacion),
    y hacia adelante, del ultimo evento a `now_ms`. Con la base vacia, un solo
    rango `[since_ms, now_ms]`. Si `since_ms` es igual o posterior al primer
    evento, no hay tramo hacia atras (lo guardado antes de `since_ms` no se
    borra). Un hueco ENTRE el primer y el ultimo evento no se busca: el store
    se llena siempre por los bordes.

    Los dos rangos se insertan en una sola transaccion (`insert_funding`, con
    su `FundingConflict`): si uno falla, no queda el otro a medias.
    `FundingConflict` quedo como defensa en profundidad: desde que
    `fetch_funding_history` rechaza los eventos fuera del rango pedido (arreglo
    V1 del security-reviewer), los rangos de aca no pisan lo almacenado y esta
    funcion no llega a dispararlo.
    Idempotente: una segunda corrida no inserta nada.

    Tramo vacio hacia atras, decidido a proposito: si la API no tiene nada
    antes del primer evento (el perpetuo se listo despues del `since`, como
    BTCUSDT con `since` 2019-09-08 y primer funding el 2019-09-10), cada
    corrida vuelve a pedir `[since_ms, primero - 1]` y recibe una lista vacia.
    Cuesta un GET publico de una pagina por simbolo y corrida. No se guarda
    una marca de "ya se pidio": el store no afirma que algo no existe, eso lo
    responde la API cada vez (invariante 4). Donde arranca de verdad cada
    serie lo muestra el CLI: el primer tramo de `interval_changes`.
    """
    first, last = _funding_bounds(conn, FUNDING_VENUE, symbol)
    events: list[FundingEvent] = []
    for start, end in _sync_ranges(first, last, since_ms=since_ms, now_ms=now_ms):
        events.extend(fetch_funding_history(symbol, start, end, http=http))
    return insert_funding(conn, FUNDING_VENUE, symbol, events)


# ---------------------------------------------------------------------------
# Sincronizacion de los perpetuos del universo
# ---------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class FundingSyncReport:
    symbol: str
    inserted: int
    skipped_identical: int


@dataclass(frozen=True, slots=True)
class FundingSyncResult:
    reports: list[FundingSyncReport]
    infos_stored: int  # filas de funding_info guardadas (solo simbolos del universo con ajustes)
    failures: list[SeriesFailure]


# Errores de datos o de red de UN simbolo; cualquier otro corta la corrida
# (mismo criterio que sync_universe).
_SYMBOL_ERRORS: Final = (FundingResponseError, FundingConflict, FetchError)


def select_perps(
    universe: Sequence[UniverseEntry], symbols: Collection[str] | None = None
) -> list[UniverseEntry]:
    """
    Las entradas del universo que pagan funding (los perpetuos), filtradas por
    `symbols` si se pasa. Un simbolo que no es un perpetuo del universo es
    ValueError. Es la unica copia de la regla: el CLI la usa para validar
    `--symbols` antes de abrir la base.
    """
    perps = [e for e in universe if e.venue == FUNDING_VENUE]
    if symbols is None:
        return perps
    wanted = set(symbols)
    unknown = sorted(wanted - {e.symbol for e in perps})
    if unknown:
        raise ValueError(f"simbolos que no son perpetuos del universo: {unknown}")
    return [e for e in perps if e.symbol in wanted]


def sync_funding_universe(
    conn: sqlite3.Connection,
    perps: Sequence[UniverseEntry],
    *,
    http: Fetcher,
    now_ms: int,
) -> FundingSyncResult:
    """
    Funding de `perps` (la salida de `select_perps`), desde el `since` de cada
    entrada. Despues guarda `fundingInfo` de los simbolos sincronizados que la
    API lista (los ausentes no tienen ajustes y no se inventa su fila).
    """
    spot = [e.symbol for e in perps if e.venue != FUNDING_VENUE]
    if spot:
        raise ValueError(f"entradas que no son perpetuos (usar select_perps): {spot}")
    reports: list[FundingSyncReport] = []
    failures: list[SeriesFailure] = []
    for e in perps:
        try:
            rep = sync_funding(conn, e.symbol, since_ms=day_ms(e.since), http=http, now_ms=now_ms)
        except _SYMBOL_ERRORS as exc:
            failures.append(SeriesFailure(FUNDING_VENUE, e.symbol, type(exc).__name__, str(exc)))
            continue
        reports.append(FundingSyncReport(e.symbol, rep.inserted, rep.skipped_identical))
    stored = 0
    if reports:
        wanted = {r.symbol for r in reports}
        try:
            infos = [i for i in fetch_funding_info(http=http) if i.symbol in wanted]
        except _SYMBOL_ERRORS as exc:
            failures.append(SeriesFailure(FUNDING_VENUE, "fundingInfo", type(exc).__name__, str(exc)))
        else:
            stored = insert_funding_info(conn, FUNDING_VENUE, infos, now_ms)
    return FundingSyncResult(reports=reports, infos_stored=stored, failures=failures)
