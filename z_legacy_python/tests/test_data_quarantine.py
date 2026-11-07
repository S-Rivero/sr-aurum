"""
Cuarentena de velas con valores imposibles (D5 punto 6; 2026-10-02, decision de Santi).

El `sync` real del paso 17 se corto en 6 series porque Binance publica
algunas velas imposibles, y una sola fila invalida fallaba el archivo entero.
Ahora la fila va a `candle_quarantine` (sin corregir nada), el resto del
archivo entra y la serie sigue. Los limites: solo filas con estructura valida,
y a lo sumo `MAX_QUARANTINE_PER_FILE` por archivo.

Las anomalias reales se reproducen en la misma fila del mismo archivo que en
la corrida real, con los valores que nombraba el error; el resto de los campos
de esa fila y las filas vecinas son sinteticos (no se abre `data/`).
"""

from __future__ import annotations

import hashlib
import io
import sqlite3
from dataclasses import dataclass
from datetime import date

import pytest

import sr_aurum.data.download as dl
from sr_aurum.data.candles import QuarantinedRow, insert_quarantine, read_quarantine
from sr_aurum.data.cli import main
from sr_aurum.data.download import (
    MAX_QUARANTINE_PER_FILE,
    DumpFormatError,
    DumpRef,
    dump_path,
    parse_klines,
    sync_symbol,
    sync_universe,
)
from sr_aurum.data.gaps import render_gap_report, summarize_gaps
from sr_aurum.data.manifest import UniverseEntry
from sr_aurum.data.schema import open_market_db

from .test_data_download import _KLINE_HEADER, FakeHttp, _checksum, _row_at, _zip

_MIN = 60_000
_TODAY = date(2026, 10, 2)


@pytest.fixture
def market(tmp_path):
    c = open_market_db(tmp_path / "market.db")
    yield c
    c.close()


def _month_start_ms(period: str) -> int:
    return (date.fromisoformat(period + "-01") - date(1970, 1, 1)).days * 86_400_000


def _fields(line: str, **over: str) -> str:
    """Reemplaza campos de una fila de klines por nombre."""
    names = ("open_time", "open", "high", "low", "close", "volume", "close_time",
             "quote_volume", "count", "taker_buy_volume", "taker_buy_quote_volume", "ignore")  # fmt: skip
    cols = line.split(",")
    for k, v in over.items():
        cols[names.index(k)] = v
    return ",".join(cols)


@dataclass(frozen=True)
class Anomaly:
    venue: str
    symbol: str
    period: str  # mensual
    row: int  # fila de datos en el archivo real (la del mensaje de la corrida real)
    ts_ms: int
    over: dict  # campos de la fila real que nombraba el error
    reason: str  # fragmento del motivo esperado

    @property
    def ref(self) -> DumpRef:
        return DumpRef(self.venue, self.symbol, "klines", "1m", self.period, "monthly")

    def lines(self, after: int = 2) -> list[str]:
        """Filas 1..row+after; la `row` es la anomala. El minuto de la fila i es t0 + (i-1) min."""
        t0 = _month_start_ms(self.period)
        assert t0 + (self.row - 1) * _MIN == self.ts_ms  # la fila real cae en su minuto
        out = [_row_at(t0 + i * _MIN) for i in range(self.row + after)]
        out[self.row - 1] = _fields(out[self.row - 1], **self.over)
        return out


# Las seis fallas de la corrida real del paso 17 (mensajes del sync de Santi).
# SOL y XRP: el error mostraba close_time 16796615869xx; los dos ultimos digitos
# son inventados (cualquier valor da el mismo resultado: no es open + 59.999).
REAL = [
    Anomaly("spot", "BTCUSDT", "2019-06", 9914, 1_559_941_980_000,
            {"close_time": "1559941993524"}, "open/close 1559941980000/1559941993524 no es una vela de 1m"),
    Anomaly("spot", "ETHUSDT", "2020-12", 29649, 1_608_559_680_000,
            {"close_time": "1608558440528"}, "open/close 1608559680000/1608558440528 no es una vela de 1m"),
    Anomaly("spot", "PAXGUSDT", "2020-12", 29649, 1_608_559_680_000,
            {"close_time": "1608558440528"}, "open/close 1608559680000/1608558440528 no es una vela de 1m"),
    Anomaly("spot", "SOLUSDT", "2023-03", 33880, 1_679_661_540_000,
            {"close_time": "1679661586953"}, "open/close 1679661540000/1679661586953 no es una vela de 1m"),
    Anomaly("spot", "XRPUSDT", "2023-03", 33880, 1_679_661_540_000,
            {"close_time": "1679661586953"}, "open/close 1679661540000/1679661586953 no es una vela de 1m"),
    Anomaly("usdm_perp", "XRPUSDT", "2023-11", 42516, 1_701_347_700_000,
            {"volume": "91695.70000000", "taker_buy_volume": "132462.50000000"},
            "taker_buy_volume 13246250000000 > volume 9169570000000 en ts_ms=1701347700000"),
]  # fmt: skip
_IDS = [f"{a.venue}-{a.symbol}-{a.period}" for a in REAL]


def _publish(routes: dict, ref: DumpRef, lines: list[str]) -> bytes:
    data = _zip(ref.filename, lines)
    routes[ref.url], routes[ref.checksum_url] = data, _checksum(data, ref.filename)
    return data


def _next_month(period: str) -> date:
    y, m = map(int, period.split("-"))
    return date(y + (m == 12), m % 12 + 1, 1)


def _sync_month(conn, raw, http, a: Anomaly, *, since: str | None = None, until: date | None = None):
    return sync_symbol(
        conn,
        venue=a.venue,
        symbol=a.symbol,
        since=date.fromisoformat((since or a.period) + "-01"),
        until=until or _next_month(a.period),
        raw_dir=raw,
        http=http,
        today=_TODAY,
    )


def _count(conn, table: str) -> int:
    return conn.execute(f"SELECT count(*) FROM {table}").fetchone()[0]


# ---------------------------------------------------------------------------
# Las anomalias reales
# ---------------------------------------------------------------------------


@pytest.mark.slow
@pytest.mark.parametrize("a", REAL, ids=_IDS)
def test_real_anomaly_is_quarantined_and_the_rest_of_the_file_is_ingested(market, tmp_path, a):
    routes: dict = {}
    lines = a.lines()
    data = _publish(routes, a.ref, lines)
    rep = _sync_month(market, tmp_path / "raw", FakeHttp(routes), a)

    # la fila no entra a candles; las demas si
    assert rep.inserted == len(lines) - 1
    assert market.execute("SELECT count(*) FROM candles WHERE ts_ms = ?", (a.ts_ms,)).fetchone()[0] == 0
    assert _count(market, "candles") == len(lines) - 1
    # queda en cuarentena con archivo, fila, motivo y la fila cruda tal como vino
    (q,) = rep.quarantined
    assert (q.filename, q.row, q.ts_ms, q.raw) == (a.ref.filename, a.row, a.ts_ms, lines[a.row - 1])
    assert a.reason in q.reason
    stored = market.execute(
        "SELECT venue, symbol, timeframe, ts_ms, dataset, filename, row_num, reason, raw_row"
        " FROM candle_quarantine"
    ).fetchall()
    assert [tuple(r) for r in stored] == [
        (a.venue, a.symbol, "1m", a.ts_ms, "klines-1m", a.ref.filename, a.row, q.reason, lines[a.row - 1])
    ]
    # el archivo queda ingerido, con su checksum y las velas validas
    log = market.execute("SELECT filename, sha256, checksum_verified, rows FROM ingest_log").fetchall()
    assert [tuple(r) for r in log] == [(a.ref.filename, hashlib.sha256(data).hexdigest(), 1, len(lines) - 1)]
    # la serie sigue despues del minuto roto: el hueco es de una vela
    assert rep.last_ts_ms == a.ts_ms + 2 * _MIN


@pytest.mark.slow
def test_quarantine_is_idempotent_across_runs(market, tmp_path):
    a = REAL[1]
    routes: dict = {}
    _publish(routes, a.ref, a.lines())
    _sync_month(market, tmp_path / "raw", FakeHttp(routes), a)
    http = FakeHttp(routes)
    rep = _sync_month(market, tmp_path / "raw", http, a)
    assert http.calls == []  # en ingest_log: ni disco ni red
    assert (rep.fetched, rep.skipped_cached, rep.inserted, rep.quarantined) == (0, 1, 0, [])
    assert _count(market, "candle_quarantine") == 1


@pytest.mark.slow
def test_crash_between_candles_and_log_does_not_duplicate_the_quarantine(market, tmp_path, monkeypatch):
    """
    La cuarentena va en la transaccion de ingest_log. Si el proceso cae antes,
    no queda ni una ni la otra; la corrida siguiente escribe las dos una vez.
    """
    a = REAL[0]
    routes: dict = {}
    lines = a.lines()
    _publish(routes, a.ref, lines)
    real = dl._log_ingest

    def crash(*args, **kwargs):
        raise RuntimeError("caida simulada")

    monkeypatch.setattr(dl, "_log_ingest", crash)
    with pytest.raises(RuntimeError, match="caida simulada"):
        _sync_month(market, tmp_path / "raw", FakeHttp(routes), a)
    assert (_count(market, "ingest_log"), _count(market, "candle_quarantine")) == (0, 0)
    assert _count(market, "candles") == len(lines) - 1

    monkeypatch.setattr(dl, "_log_ingest", real)
    rep = _sync_month(market, tmp_path / "raw", FakeHttp(routes), a)
    assert (rep.inserted, rep.skipped_identical) == (0, len(lines) - 1)
    assert (_count(market, "ingest_log"), _count(market, "candle_quarantine")) == (1, 1)


@pytest.mark.slow
def test_a_failed_quarantine_write_rolls_back_the_ingest_log_row(market, tmp_path, monkeypatch):
    """Atomicidad: si la cuarentena no se pudo escribir, el archivo no figura como ingerido."""
    a = REAL[0]
    routes: dict = {}
    _publish(routes, a.ref, a.lines())

    def boom(*args, **kwargs):
        raise RuntimeError("escritura fallida")

    monkeypatch.setattr(dl, "insert_quarantine", boom)
    with pytest.raises(RuntimeError, match="escritura fallida"):
        _sync_month(market, tmp_path / "raw", FakeHttp(routes), a)
    assert (_count(market, "ingest_log"), _count(market, "candle_quarantine")) == (0, 0)


def test_insert_quarantine_requires_the_callers_transaction(market):
    q = QuarantinedRow("BTCUSDT-1m-2019-06.zip", 1, 1_559_347_200_000, "x", "a,b")
    with pytest.raises(RuntimeError, match="transaccion"):
        insert_quarantine(market, "spot", "BTCUSDT", "klines-1m", [q], now_ms=0)


def test_insert_quarantine_duplicate_is_loud_and_keeps_the_first_row(market):
    """
    CA7b, CA7c: registrar dos veces la misma (venue, symbol, dataset, archivo,
    fila) es un bug y hace ruido. No se silencia (`OR IGNORE`) ni pisa el motivo
    y la fila cruda ya guardados (`OR REPLACE`).
    """
    name, ts = "BTCUSDT-1m-2019-06.zip", 1_559_347_200_000
    first = QuarantinedRow(name, 7, ts, "motivo original", "fila,original")
    again = QuarantinedRow(name, 7, ts + _MIN, "OTRO motivo", "OTRA,fila")
    market.execute("BEGIN")
    insert_quarantine(market, "spot", "BTCUSDT", "klines-1m", [first], now_ms=1)
    with pytest.raises(sqlite3.IntegrityError, match="UNIQUE"):
        insert_quarantine(market, "spot", "BTCUSDT", "klines-1m", [again], now_ms=2)
    market.commit()
    assert read_quarantine(market, "spot", "BTCUSDT") == [first]
    stamps = market.execute("SELECT quarantined_at_ms FROM candle_quarantine").fetchall()
    assert [r[0] for r in stamps] == [1]


@pytest.mark.slow
def test_rerun_after_the_real_cut_resumes_from_the_failed_file(market, tmp_path, monkeypatch):
    """
    Exactamente el estado que dejo el sync real: los meses anteriores
    ingeridos, el archivo con la vela imposible NO en ingest_log (fallo antes
    de registrarse) pero su zip verificado en data/raw, y nada despues. Con el
    codigo nuevo, la corrida siguiente lo toma del disco, pone la vela en
    cuarentena y sigue con el resto de la serie.
    """
    a = REAL[1]  # ETHUSDT-1m-2020-12.zip fila 29649
    before = DumpRef(a.venue, a.symbol, "klines", "1m", "2020-11", "monthly")
    after = DumpRef(a.venue, a.symbol, "klines", "1m", "2021-01", "monthly")
    routes: dict = {}
    _publish(routes, before, [_row_at(_month_start_ms("2020-11") + i * _MIN) for i in range(3)])
    _publish(routes, a.ref, a.lines())
    _publish(routes, after, [_row_at(_month_start_ms("2021-01") + i * _MIN) for i in range(3)])
    raw = tmp_path / "raw"
    universe = [
        UniverseEntry(venue=a.venue, symbol=a.symbol, since=date(2020, 11, 1), until=date(2021, 2, 1))
    ]

    # Corrida 1, codigo viejo: cualquier fila imposible fallaba el archivo entero.
    real_parse = dl.parse_klines

    def old_parse(path):
        parsed = real_parse(path)
        if parsed.quarantined:
            q = parsed.quarantined[0]
            raise DumpFormatError(f"{q.filename} fila {q.row}: {q.reason}")
        return parsed

    monkeypatch.setattr(dl, "parse_klines", old_parse)
    first = sync_universe(market, universe, raw_dir=raw, http=FakeHttp(routes), today=_TODAY)
    (f,) = first.failures
    assert (f.error_type, f.message) == (
        "DumpFormatError",
        "ETHUSDT-1m-2020-12.zip fila 29649: open/close 1608559680000/1608558440528 no es una vela de 1m",
    )
    assert [r[0] for r in market.execute("SELECT filename FROM ingest_log")] == [before.filename]
    assert dump_path(a.ref, raw).exists()  # verificado y conservado (D10), sin registrar
    assert _count(market, "candle_quarantine") == 0

    # Corrida 2, codigo nuevo.
    monkeypatch.setattr(dl, "parse_klines", real_parse)
    http = FakeHttp(routes)
    second = sync_universe(market, universe, raw_dir=raw, http=http, today=_TODAY)
    assert second.failures == []
    (rep,) = second.reports
    assert (rep.skipped_cached, rep.fetched) == (1, 2)
    assert a.ref.url not in http.calls and before.url not in http.calls  # el zip roto sale del disco
    assert [(q.filename, q.row) for q in rep.quarantined] == [(a.ref.filename, a.row)]
    logged = [r[0] for r in market.execute("SELECT filename FROM ingest_log ORDER BY id")]
    assert logged == [before.filename, a.ref.filename, after.filename]
    assert rep.last_ts_ms == _month_start_ms("2021-01") + 2 * _MIN  # la serie continua


# ---------------------------------------------------------------------------
# Limites: la cuarentena no esconde un archivo roto
# ---------------------------------------------------------------------------


def _write(tmp_path, lines, name="BTCUSDT-1m-2024-03-14.zip"):
    p = tmp_path / name
    p.write_bytes(_zip(name, lines))
    return p


_D0 = 1_710_374_400_000  # 2024-03-14 00:00 UTC


def _day(n: int) -> list[str]:
    return [_row_at(_D0 + i * _MIN) for i in range(n)]


def _sync_day(conn, tmp_path, routes: dict):
    return sync_symbol(
        conn,
        venue="spot",
        symbol="BTCUSDT",
        since=date(2024, 3, 14),
        until=date(2024, 3, 15),
        raw_dir=tmp_path / "raw",
        http=FakeHttp(routes),
        today=_TODAY,
    )


def _broken_close(line: str) -> str:
    return _fields(line, close_time=str(int(line.split(",")[0]) + 13_524))


def test_up_to_the_cap_is_quarantine_and_one_more_fails_the_whole_file(tmp_path):
    assert MAX_QUARANTINE_PER_FILE == 10
    lines = _day(30)
    for i in range(MAX_QUARANTINE_PER_FILE):
        lines[2 * i] = _broken_close(lines[2 * i])
    parsed = parse_klines(_write(tmp_path, lines))
    assert (len(parsed.candles), len(parsed.quarantined)) == (20, 10)
    lines[25] = _broken_close(lines[25])
    with pytest.raises(
        DumpFormatError, match=r"11 filas con valores imposibles, tope 10 por archivo.*fila 1:"
    ):
        parse_klines(_write(tmp_path, lines))


def test_a_file_over_the_cap_is_a_series_failure_and_writes_nothing(market, tmp_path):
    ref = DumpRef("spot", "BTCUSDT", "klines", "1m", "2024-03-14", "daily")
    lines = [_broken_close(x) if i % 2 == 0 else x for i, x in enumerate(_day(30))]  # 15 rotas
    routes: dict = {}
    _publish(routes, ref, lines)
    universe = [
        UniverseEntry(venue="spot", symbol="BTCUSDT", since=date(2024, 3, 14), until=date(2024, 3, 15))
    ]
    result = sync_universe(market, universe, raw_dir=tmp_path / "raw", http=FakeHttp(routes), today=_TODAY)
    assert [(f.error_type, "tope 10" in f.message) for f in result.failures] == [("DumpFormatError", True)]
    assert (_count(market, "candles"), _count(market, "candle_quarantine"), _count(market, "ingest_log")) == (
        0,
        0,
        0,
    )


_GOOD = _row_at(_D0 + _MIN)


@pytest.mark.parametrize(
    "bad",
    [
        _GOOD + ",extra",  # columnas
        _fields(_GOOD, high="abc"),  # no parsea
        _fields(_GOOD, volume="1.000000001"),  # mas de 8 decimales
        _fields(_GOOD, count="1.5"),  # conteo no entero
        _fields(_GOOD, close_time="x"),
        _fields(
            _GOOD, open_time=str(_D0 + _MIN + 1_000), close_time=str(_D0 + _MIN + 1_000 + 59_999)
        ),  # grilla
        _fields(_GOOD, open_time=str((_D0 + _MIN) * 1000 + 1)),  # µs no multiplo de 1000
        _fields(_GOOD, close_time=str((_D0 + _MIN) * 1000 + 59_999_999)),  # open ms, close µs
        _fields(_GOOD, open_time=str((_D0 + _MIN) * 1000)),  # open µs, close ms (K7)
        _fields(_GOOD, open_time="4102444800000", close_time="4102444859999"),  # 2100: fuera de rango
        _fields(_GOOD, open_time="1499999940000", close_time="1499999999999"),  # antes de Binance
    ],
    ids=[
        "cols",
        "nan",
        "decimals",
        "count",
        "close_txt",
        "grid",
        "us1000",
        "units",
        "units_us_ms",
        "max",
        "min",
    ],
)
def test_a_structural_error_still_fails_the_whole_file(market, tmp_path, bad):
    """
    Una fila con estructura invalida no es una vela imposible: es un archivo
    roto. Aunque el archivo tenga ademas una vela en cuarentena, falla entero
    y no se escribe nada.
    """
    lines = _day(5)
    lines[1] = bad
    lines[3] = _broken_close(lines[3])
    with pytest.raises(DumpFormatError):
        parse_klines(_write(tmp_path, lines))
    ref = DumpRef("spot", "BTCUSDT", "klines", "1m", "2024-03-14", "daily")
    routes: dict = {}
    _publish(routes, ref, lines)
    with pytest.raises(DumpFormatError):
        _sync_day(market, tmp_path, routes)
    assert (_count(market, "candles"), _count(market, "candle_quarantine"), _count(market, "ingest_log")) == (
        0,
        0,
        0,
    )


@pytest.mark.parametrize(
    ("open_time", "close_time"),
    [
        # open en µs, close en ms
        (str((_D0 + _MIN) * 1000), str(_D0 + _MIN + 59_999)),
        # open en ms, close en µs. El close "natural" ((open + 59.999 ms) en µs)
        # da un span multiplo de un minuto y cae por "otro intervalo"; un tick
        # menos lo saca de ahi y deja solo el chequeo de unidades.
        (str(_D0 + _MIN), str((_D0 + _MIN) * 1000 + 59_999_998)),
    ],
    ids=["open-us-close-ms", "open-ms-close-us"],
)
def test_mixed_units_between_open_and_close_fail_the_file_and_are_never_quarantine(
    market, tmp_path, open_time, close_time
):
    """
    K7: `open_time` y `close_time` en unidades distintas es estructura (un
    archivo roto), no un valor imposible. Entre filas validas, el archivo falla
    entero nombrando la fila y el motivo; sin el chequeo esa fila caeria en "no
    es una vela de 1m" e iria a cuarentena, con el archivo ingerido para siempre.
    """
    lines = _day(5)
    lines[2] = _fields(lines[2], open_time=open_time, close_time=close_time)
    with pytest.raises(DumpFormatError, match=r"fila 3: open/close .* en unidades distintas"):
        parse_klines(_write(tmp_path, lines))
    ref = DumpRef("spot", "BTCUSDT", "klines", "1m", "2024-03-14", "daily")
    routes: dict = {}
    _publish(routes, ref, lines)
    with pytest.raises(DumpFormatError, match="en unidades distintas"):
        _sync_day(market, tmp_path, routes)
    assert (_count(market, "candles"), _count(market, "candle_quarantine"), _count(market, "ingest_log")) == (
        0,
        0,
        0,
    )


@pytest.mark.parametrize(
    "over",
    [
        {"high": "50.00000000"},  # high < open: OHLC
        {"low": "0.00000000"},  # low = 0: OHLC
        {"volume": "-1.00000000", "taker_buy_volume": "-2.00000000"},  # negativo
        {"count": "-3"},  # conteo negativo
        {"taker_buy_quote_volume": "-0.00000001"},
    ],
    ids=["high<open", "low0", "vol<0", "trades<0", "tbq<0"],
)
def test_impossible_values_are_quarantined(tmp_path, over):
    lines = _day(3)
    lines[1] = _fields(lines[1], **over)
    parsed = parse_klines(_write(tmp_path, lines))
    assert [c.ts_ms for c in parsed.candles] == [_D0, _D0 + 2 * _MIN]
    (q,) = parsed.quarantined
    assert (q.row, q.ts_ms, q.raw) == (2, _D0 + _MIN, lines[1])


def test_a_row_with_two_impossible_values_keeps_both_reasons(tmp_path):
    """
    K10: una fila con el `close_time` roto y `taker_buy_volume > volume` guarda
    los dos motivos, en ese orden, no solo el primero: la cuarentena es lo unico
    que queda de la fila para quien audite.
    """
    lines = _day(3)
    lines[1] = _fields(_broken_close(lines[1]), taker_buy_volume="5.00000000")  # volume = 1
    (q,) = parse_klines(_write(tmp_path, lines)).quarantined
    t = _D0 + _MIN
    assert q.reason == (
        f"open/close {t}/{t + 13_524} no es una vela de 1m; "
        f"taker_buy_volume 500000000 > volume 100000000 en ts_ms={t}"
    )


def test_row_numbers_count_from_the_first_row_after_the_header(tmp_path):
    lines = _day(3)
    lines[2] = _broken_close(lines[2])
    (q,) = parse_klines(_write(tmp_path, [_KLINE_HEADER, *lines])).quarantined
    assert q.row == 3


@pytest.mark.parametrize("bad_first", [True, False], ids=["roto-primero", "valido-primero"])
def test_same_minute_valid_and_quarantined_in_one_file(market, tmp_path, bad_first):
    """
    Decision: la valida entra y la otra queda en cuarentena. El minuto no es
    hueco (Binance publico una vela valida para el) y la fila rota queda
    registrada para auditoria, sin tapar ni ser tapada.
    """
    lines = _day(3)
    bad = _broken_close(lines[1])
    lines[1:2] = [bad, lines[1]] if bad_first else [lines[1], bad]
    ref = DumpRef("spot", "BTCUSDT", "klines", "1m", "2024-03-14", "daily")
    routes: dict = {}
    _publish(routes, ref, lines)
    rep = _sync_day(market, tmp_path, routes)
    assert rep.inserted == 3
    assert market.execute("SELECT close FROM candles WHERE ts_ms = ?", (_D0 + _MIN,)).fetchone()[0] > 0
    (q,) = rep.quarantined
    assert (q.ts_ms, q.row, q.raw) == (_D0 + _MIN, 2 if bad_first else 3, bad)
    entry = UniverseEntry(venue="spot", symbol="BTCUSDT", since=date(2024, 3, 14), until=date(2024, 3, 15))
    (s,) = summarize_gaps(market, [entry], [], today=_TODAY)
    assert len(s.quarantined) == 1
    (tail,) = s.unexplained  # solo la cola del dia: el minuto de la fila rota no es hueco
    assert tail.start_ms == _D0 + 3 * _MIN and s.explained == []


# ---------------------------------------------------------------------------
# Reporte de huecos y CLI
# ---------------------------------------------------------------------------


def _ingest_day_with_broken(market, tmp_path, broken: list[int], n: int = 6):
    lines = _day(n)
    for i in broken:
        lines[i] = _broken_close(lines[i])
    ref = DumpRef("spot", "BTCUSDT", "klines", "1m", "2024-03-14", "daily")
    routes: dict = {}
    _publish(routes, ref, lines)
    _sync_day(market, tmp_path, routes)
    return UniverseEntry(venue="spot", symbol="BTCUSDT", since=date(2024, 3, 14))


def test_a_gap_made_only_of_quarantined_minutes_is_explained_without_yaml(market, tmp_path):
    entry = _ingest_day_with_broken(market, tmp_path, [2, 3])
    (s,) = summarize_gaps(market, [entry], [], today=date(2024, 3, 15))
    # la cola del dia (el resto del 14) es un hueco normal, sin explicar
    quarantine_gaps = [(g, k) for g, k in s.explained if g.start_ms == _D0 + 2 * _MIN]
    ((g, k),) = quarantine_gaps
    assert (g.end_ms, g.missing) == (_D0 + 4 * _MIN, 2)
    assert k.reason == "en cuarentena: BTCUSDT-1m-2024-03-14.zip fila 3; BTCUSDT-1m-2024-03-14.zip fila 4"
    assert [q.row for q in s.quarantined] == [3, 4]
    assert all(g.start_ms != _D0 + 2 * _MIN for g in s.unexplained)


def test_a_gap_wider_than_the_quarantine_stays_unexplained(market, tmp_path):
    """Una caida con un minuto roto al borde: la cuarentena no explica el resto."""
    entry = _ingest_day_with_broken(
        market, tmp_path, [5], n=6
    )  # el minuto 5 roto, despues nada hasta el dia 15
    (s,) = summarize_gaps(market, [entry], [], today=date(2024, 3, 15))
    (g,) = s.unexplained
    assert g.start_ms == _D0 + 5 * _MIN
    assert s.explained == []


def test_yaml_explanation_takes_precedence_over_quarantine(market, tmp_path):
    from sr_aurum.data.gaps import KnownGap

    entry = _ingest_day_with_broken(market, tmp_path, [2])
    yaml_gap = KnownGap("spot", "BTCUSDT", _D0, _D0 + 86_400_000, "mantenimiento")
    (s,) = summarize_gaps(market, [entry], [yaml_gap], today=date(2024, 3, 15))
    assert {k.reason for _, k in s.explained} == {"mantenimiento"}


def test_gap_report_lists_quarantined_candles(market, tmp_path):
    entry = _ingest_day_with_broken(market, tmp_path, [2])
    report = render_gap_report(summarize_gaps(market, [entry], [], today=date(2024, 3, 15)))
    assert "## Velas en cuarentena (1)" in report
    assert (
        "| spot | BTCUSDT | 2024-03-14 00:02 | BTCUSDT-1m-2024-03-14.zip | 3 "
        "| open/close 1710374520000/1710374533524 no es una vela de 1m |"
    ) in report
    assert "en cuarentena: BTCUSDT-1m-2024-03-14.zip fila 3" in report  # explicado, en la tabla de explicados
    assert read_quarantine(market, "spot", "BTCUSDT")[0].raw.startswith("1710374520000,")


@pytest.mark.slow
def test_cli_sync_prints_the_quarantine(tmp_path):
    a = REAL[0]  # BTCUSDT-1m-2019-06.zip fila 9914
    universe = tmp_path / "universe.yaml"
    universe.write_text(
        "series:\n  - {venue: spot, symbol: BTCUSDT, since: 2019-06-01, until: 2019-07-01}\n",
        encoding="utf-8",
    )
    known = tmp_path / "known_gaps.yaml"
    known.write_text("gaps: []\n", encoding="utf-8")
    routes: dict = {}
    _publish(routes, a.ref, a.lines())
    args = ["sync", "--universe", str(universe), "--known", str(known), "--db", str(tmp_path / "m.db"),
            "--raw", str(tmp_path / "raw")]  # fmt: skip
    from datetime import UTC, datetime

    clock = lambda: datetime(2026, 10, 2, 12, 0, tzinfo=UTC)  # noqa: E731
    out = io.StringIO()
    assert main(args, http=FakeHttp(routes), clock=clock, out=out) == 0
    text = out.getvalue()
    assert "spot BTCUSDT: 1 archivos nuevos" in text and "1 velas en cuarentena;" in text
    assert (
        "    en cuarentena: BTCUSDT-1m-2019-06.zip fila 9914 (2019-06-07 21:13): "
        "open/close 1559941980000/1559941993524 no es una vela de 1m"
    ) in text
    assert "candle_quarantine: 1 velas en cuarentena" in text
    assert "## Velas en cuarentena (1)" in text
    # Segunda corrida: nada nuevo en la linea de la serie, el total y el reporte lo siguen mostrando.
    out = io.StringIO()
    assert main(args, http=FakeHttp(routes), clock=clock, out=out) == 0
    text = out.getvalue()
    assert "0 velas en cuarentena;" in text and "candle_quarantine: 1 velas en cuarentena" in text
    assert "## Velas en cuarentena (1)" in text
