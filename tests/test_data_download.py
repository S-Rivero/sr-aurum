"""
Descarga desde Data Vision con checksum y parseo de dumps. Sin red: todo pasa
por un Fetcher falso, y `urlopen_fetcher` se prueba con `urlopen` reemplazado.
"""

from __future__ import annotations

import calendar
import hashlib
import io
import urllib.error
import zipfile
import zlib
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import pytest

import sr_aurum.data.download as dl
from sr_aurum.data.candles import SCALE, CandleConflict, days_with_candles
from sr_aurum.data.download import (
    ChecksumMismatch,
    DumpFormatError,
    DumpRef,
    FetchError,
    dump_path,
    fetch_agg_trades,
    fetch_dump,
    parse_agg_trades,
    parse_klines,
    plan_agg_trades,
    plan_dumps,
    sync_symbol,
    sync_universe,
    urlopen_fetcher,
    utc_today,
)
from sr_aurum.data.manifest import UniverseEntry
from sr_aurum.data.schema import open_market_db

_T0 = 1_710_374_400_000  # 2024-03-14 00:00 UTC
_KLINE_HEADER = (
    "open_time,open,high,low,close,volume,close_time,quote_volume,count,"
    "taker_buy_volume,taker_buy_quote_volume,ignore"
)


def _kline_row(i: int, *, us: bool = False, span_ms: int = 59_999) -> str:
    open_t = _T0 + i * 60_000
    if us:
        o, c = open_t * 1000, open_t * 1000 + span_ms * 1000 + 999
    else:
        o, c = open_t, open_t + span_ms
    return (
        f"{o},73072.40000000,73072.41000000,73032.76000000,73039.79000000,42.31188000,{c},"
        f"3090917.75517840,2458,10.36788000,757302.47345850,0"
    )


# Fecha fija de las entradas de los zips de prueba. `writestr(nombre, ...)` guarda
# la hora local del momento, con resolucion de 2 s: el mismo contenido generado
# dos veces daba bytes (y sha256) distintos si el reloj cruzaba un limite de 2 s,
# y un test que regenera un zip y compara su sha fallaba al azar (H0, v0.7).
_ZIP_DATE_TIME = (2024, 1, 1, 0, 0, 0)


def _zip(name: str, lines: list[str]) -> bytes:
    """Zip de prueba con un CSV. Determinista: mismo nombre y lineas, mismos bytes."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        info = zipfile.ZipInfo(name.removesuffix(".zip") + ".csv", date_time=_ZIP_DATE_TIME)
        zf.writestr(info, "\n".join(lines) + "\n")
    return buf.getvalue()


def test_test_zips_do_not_carry_the_wall_clock():
    """H0: la unica parte de un zip de prueba que dependia del reloj es la hora de la entrada."""
    data = _zip(_REF.filename, [_kline_row(0)])
    (info,) = zipfile.ZipFile(io.BytesIO(data)).infolist()
    assert info.date_time == _ZIP_DATE_TIME
    assert _zip(_REF.filename, [_kline_row(0)]) == data


def _checksum(data: bytes, name: str) -> bytes:
    return f"{hashlib.sha256(data).hexdigest()}  {name}\n".encode()


class FakeHttp:
    """Sirve bytes por URL; None = 404; una excepcion se lanza. Cuenta llamadas."""

    def __init__(self, routes: dict[str, bytes | None | BaseException]) -> None:
        self.routes = routes
        self.calls: list[str] = []

    def __call__(self, url: str) -> bytes | None:
        self.calls.append(url)
        value = self.routes.get(url)
        if isinstance(value, BaseException):
            raise value
        return value


_REF = DumpRef("spot", "BTCUSDT", "klines", "1m", "2024-03-14", "daily")


def _served(ref: DumpRef = _REF, n: int = 3) -> tuple[bytes, dict]:
    data = _zip(ref.filename, [_kline_row(i) for i in range(n)])
    return data, {ref.url: data, ref.checksum_url: _checksum(data, ref.filename)}


def _leftovers(tmp_path: Path) -> list[Path]:
    return [p for p in tmp_path.rglob("*") if p.is_file()]


# ---------------------------------------------------------------------------
# URLs y plan
# ---------------------------------------------------------------------------


def test_dump_url_layout():
    base = "https://data.binance.vision/data"
    assert DumpRef("spot", "BTCUSDT", "klines", "1m", "2024-03", "monthly").url == (
        f"{base}/spot/monthly/klines/BTCUSDT/1m/BTCUSDT-1m-2024-03.zip"
    )
    assert DumpRef("usdm_perp", "ETHUSDT", "klines", "1m", "2024-03-15", "daily").url == (
        f"{base}/futures/um/daily/klines/ETHUSDT/1m/ETHUSDT-1m-2024-03-15.zip"
    )
    agg = DumpRef("spot", "PAXGUSDT", "aggTrades", None, "2024-03", "monthly")
    assert agg.url == f"{base}/spot/monthly/aggTrades/PAXGUSDT/PAXGUSDT-aggTrades-2024-03.zip"
    assert agg.checksum_url == agg.url + ".CHECKSUM"
    assert DumpRef("usdm_perp", "BTCUSDT", "aggTrades", None, "2024-03-15", "daily").url == (
        f"{base}/futures/um/daily/aggTrades/BTCUSDT/BTCUSDT-aggTrades-2024-03-15.zip"
    )


@pytest.mark.parametrize(
    "args",
    [
        ("coinm", "BTCUSDT", "klines", "1m", "2024-03", "monthly"),
        ("spot", "BTCUSDT", "klines", None, "2024-03", "monthly"),
        ("spot", "BTCUSDT", "klines", "1h", "2024-03", "monthly"),  # solo 1m: 1h no se puede ingerir
        ("spot", "BTCUSDT", "aggTrades", "1m", "2024-03", "monthly"),
        ("spot", "BTCUSDT", "klines", "1m", "2024-03-01", "monthly"),
        ("spot", "BTCUSDT", "klines", "1m", "2024-03", "daily"),
    ],
)
def test_dump_ref_rejects_inconsistent_fields(args):
    with pytest.raises(ValueError):
        DumpRef(*args)


@pytest.mark.parametrize(
    "symbol",
    ["../../x", "../../../BTCUSDT", "BTC/USDT", "btcusdt", "ＢＴＣＵＳＤＴ", "BTCUSDT/../../x", "BTCUSDT\n"],
)
def test_dump_ref_rejects_symbols_that_could_escape_raw_dir(symbol):
    """
    A4: el simbolo arma dump_path y la URL; DumpRef lo valida aunque el caller no
    lo haga. Los dos ultimos empiezan con un simbolo valido: fijan `fullmatch`
    (con `match` pasarian y el primero escaparia de raw_dir, A17).
    """
    with pytest.raises(ValueError, match="simbolo invalido"):
        DumpRef("spot", symbol, "klines", "1m", "2024-01", "monthly")


def test_plan_covers_complete_months_and_daily_tail():
    """Hasta ayer: el diario de hoy y el mensual del mes en curso no se piden."""
    refs = plan_dumps("spot", "BTCUSDT", date(2024, 1, 1), date(2024, 3, 4))
    assert [(r.kind, r.period) for r in refs] == [
        ("monthly", "2024-01"),
        ("monthly", "2024-02"),
        ("daily", "2024-03-01"),
        ("daily", "2024-03-02"),
        ("daily", "2024-03-03"),
    ]


def test_plan_partial_first_month_is_daily():
    refs = plan_dumps("spot", "BTCUSDT", date(2024, 1, 30), date(2024, 3, 1))
    assert [(r.kind, r.period) for r in refs] == [
        ("daily", "2024-01-30"),
        ("daily", "2024-01-31"),
        ("monthly", "2024-02"),
    ]


def test_plan_edges():
    assert plan_dumps("spot", "BTCUSDT", date(2024, 3, 1), date(2024, 3, 1)) == []
    assert [r.period for r in plan_dumps("spot", "X1234", date(2023, 12, 1), date(2024, 1, 1))] == ["2023-12"]
    with pytest.raises(ValueError):
        plan_dumps("spot", "BTCUSDT", date(2024, 3, 2), date(2024, 3, 1))


# ---------------------------------------------------------------------------
# fetch_dump
# ---------------------------------------------------------------------------


def test_fetch_verifies_and_stores_zip_and_checksum(tmp_path):
    data, routes = _served()
    got = fetch_dump(_REF, tmp_path, http=FakeHttp(routes))
    assert got is not None and got.checksum_verified
    assert got.path == dump_path(_REF, tmp_path)
    assert got.path.read_bytes() == data
    assert got.sha256 == hashlib.sha256(data).hexdigest()
    assert sorted(p.name for p in _leftovers(tmp_path)) == [_REF.filename, _REF.filename + ".CHECKSUM"]


def test_checksum_mismatch_deletes_file_and_raises(tmp_path):
    """F1.3: un zip cortado por la red no queda en disco para la corrida siguiente."""
    data, routes = _served()
    routes[_REF.url] = data[:-10]
    with pytest.raises(ChecksumMismatch):
        fetch_dump(_REF, tmp_path, http=FakeHttp(routes))
    assert _leftovers(tmp_path) == []
    # la segunda corrida no encuentra nada que usar sin verificar
    routes[_REF.url] = data
    assert fetch_dump(_REF, tmp_path, http=FakeHttp(routes)).checksum_verified


def test_checksum_naming_another_file_is_rejected(tmp_path):
    data, routes = _served()
    routes[_REF.checksum_url] = _checksum(data, "BTCUSDT-1m-2024-03-13.zip")
    with pytest.raises(ChecksumMismatch, match="otro archivo"):
        fetch_dump(_REF, tmp_path, http=FakeHttp(routes))
    assert _leftovers(tmp_path) == []


def test_network_error_on_checksum_never_degrades(tmp_path):
    """Solo un 404 del .CHECKSUM habilita no verificado. Un error de red falla."""
    data, routes = _served()
    routes[_REF.checksum_url] = FetchError("red caida")
    http = FakeHttp(routes)
    with pytest.raises(FetchError):
        fetch_dump(_REF, tmp_path, http=http)
    assert _leftovers(tmp_path) == []
    assert _REF.url not in http.calls


def test_missing_checksum_ingests_marked_unverified(tmp_path):
    data, routes = _served()
    routes[_REF.checksum_url] = None
    got = fetch_dump(_REF, tmp_path, http=FakeHttp(routes))
    assert got is not None and not got.checksum_verified
    assert [p.name for p in _leftovers(tmp_path)] == [_REF.filename]


def test_cached_zip_without_checksum_asks_again(tmp_path):
    """Un zip en disco sin .CHECKSUM al lado no cuenta como verificado."""
    data, routes = _served()
    routes[_REF.checksum_url] = None
    fetch_dump(_REF, tmp_path, http=FakeHttp(routes))
    # sigue sin publicarse: se usa el zip en disco, sin bajarlo de nuevo, marcado
    http = FakeHttp(routes)
    got = fetch_dump(_REF, tmp_path, http=http)
    assert http.calls == [_REF.checksum_url]
    assert not got.checksum_verified
    # ahora se publica: se verifica el zip en disco
    routes[_REF.checksum_url] = _checksum(data, _REF.filename)
    http = FakeHttp(routes)
    got = fetch_dump(_REF, tmp_path, http=http)
    assert http.calls == [_REF.checksum_url]
    assert got.checksum_verified


def test_sync_never_calls_network_for_cached_valid_zip(tmp_path):
    _, routes = _served()
    fetch_dump(_REF, tmp_path, http=FakeHttp(routes))
    http = FakeHttp({})
    got = fetch_dump(_REF, tmp_path, http=http)
    assert http.calls == []
    assert got.checksum_verified


def test_corrupt_cached_zip_is_downloaded_again(tmp_path):
    data, routes = _served()
    fetch_dump(_REF, tmp_path, http=FakeHttp(routes))
    dump_path(_REF, tmp_path).write_bytes(b"basura")
    http = FakeHttp(routes)
    got = fetch_dump(_REF, tmp_path, http=http)
    assert http.calls == [_REF.url]
    assert got.path.read_bytes() == data


def test_cached_zip_without_local_checksum_is_compared_with_the_published_one(tmp_path):
    """
    F7: en disco hay un zip VALIDO pero distinto del publicado, sin `.CHECKSUM`
    al lado (quedo de una corrida en la que Binance no lo publicaba, o de un
    corte entre escribir el zip y su `.CHECKSUM`). Cuando el `.CHECKSUM` aparece
    no se lo da por verificado: se compara, se descarta y se vuelve a bajar.
    """
    data, routes = _served()
    stale = _zip(_REF.filename, [_kline_row(i) for i in range(5)])
    assert stale != data
    zip_path = dump_path(_REF, tmp_path)
    zip_path.parent.mkdir(parents=True)
    zip_path.write_bytes(stale)
    http = FakeHttp(routes)
    got = fetch_dump(_REF, tmp_path, http=http)
    assert http.calls == [_REF.checksum_url, _REF.url]  # el zip se vuelve a pedir
    assert got is not None and got.checksum_verified
    assert zip_path.read_bytes() == data  # en disco queda el publicado
    assert got.sha256 == hashlib.sha256(zip_path.read_bytes()).hexdigest()  # y el sha es el del disco
    assert sorted(p.name for p in _leftovers(tmp_path)) == [_REF.filename, _REF.filename + ".CHECKSUM"]


def test_cached_zip_that_differs_from_the_published_one_is_not_kept_on_404(tmp_path):
    """F7: si el zip publicado ya no esta (404), el zip viejo que no coincide tampoco queda en disco."""
    data, routes = _served()
    del routes[_REF.url]
    zip_path = dump_path(_REF, tmp_path)
    zip_path.parent.mkdir(parents=True)
    zip_path.write_bytes(_zip(_REF.filename, [_kline_row(i) for i in range(5)]))
    assert fetch_dump(_REF, tmp_path, http=FakeHttp(routes)) is None
    assert _leftovers(tmp_path) == []


def test_zip_404_returns_none(tmp_path):
    http = FakeHttp({})
    assert fetch_dump(_REF, tmp_path, http=http) is None
    assert _leftovers(tmp_path) == []


def test_atomic_write_replaces_existing_file(tmp_path):
    dest = tmp_path / "a" / "x.zip"
    dl._atomic_write(dest, b"uno")
    dl._atomic_write(dest, b"dos")
    assert dest.read_bytes() == b"dos"
    assert [p.name for p in dest.parent.iterdir()] == ["x.zip"]


def test_atomic_write_leaves_no_temporary_file_when_it_fails(tmp_path, monkeypatch):
    """F8: si el `os.replace` falla (disco lleno, destino bloqueado) no queda un `.part` en la carpeta."""
    dest = tmp_path / "a" / "x.zip"
    dl._atomic_write(dest, b"uno")

    def no_space(src, dst):
        raise OSError("disco lleno")

    monkeypatch.setattr(dl.os, "replace", no_space)
    with pytest.raises(OSError, match="disco lleno"):
        dl._atomic_write(dest, b"dos")
    assert [p.name for p in dest.parent.iterdir()] == ["x.zip"]
    assert dest.read_bytes() == b"uno"  # el destino anterior queda intacto


def test_local_checksum_state(tmp_path):
    """
    F9: "ok" es el `.CHECKSUM` con el sha256 del zip Y con su nombre. El sha
    correcto que nombra otro archivo es "no coincide", igual que otro sha u
    otro formato.
    """
    zip_path = tmp_path / _REF.filename
    data = _zip(_REF.filename, [_kline_row(0)])
    zip_path.write_bytes(data)
    chk = tmp_path / (_REF.filename + ".CHECKSUM")
    assert dl.local_checksum_state(zip_path) == "sin .CHECKSUM"
    chk.write_bytes(_checksum(data, _REF.filename))
    assert dl.local_checksum_state(zip_path) == "ok"
    chk.write_bytes(_checksum(data, "BTCUSDT-1m-2024-03-13.zip"))  # el sha del zip, otro nombre
    assert dl.local_checksum_state(zip_path) == "no coincide"
    chk.write_bytes(_checksum(data + b"x", _REF.filename))  # el nombre del zip, otro sha
    assert dl.local_checksum_state(zip_path) == "no coincide"
    chk.write_bytes(hashlib.sha256(data).hexdigest().encode())  # sin nombre
    assert dl.local_checksum_state(zip_path) == "no coincide"


# ---------------------------------------------------------------------------
# parse_klines
# ---------------------------------------------------------------------------


def _write_zip(tmp_path, lines, name="BTCUSDT-1m-2024-03-14.zip") -> Path:
    p = tmp_path / name
    p.write_bytes(_zip(name, lines))
    return p


@pytest.mark.parametrize("header", [False, True])
def test_parse_with_and_without_header(tmp_path, header):
    lines = ([_KLINE_HEADER] if header else []) + [_kline_row(i) for i in range(3)]
    candles = parse_klines(_write_zip(tmp_path, lines)).candles
    assert [c.ts_ms for c in candles] == [_T0, _T0 + 60_000, _T0 + 120_000]
    c = candles[0]
    assert (c.open, c.close, c.trades) == (7_307_240_000_000, 7_303_979_000_000, 2458)
    assert c.quote_volume == 309_091_775_517_840


def test_parse_microseconds_spot_2025(tmp_path):
    """Spot desde 2025: timestamps en µs. Deteccion por magnitud y division exacta."""
    candles = parse_klines(_write_zip(tmp_path, [_kline_row(i, us=True) for i in range(2)])).candles
    assert [c.ts_ms for c in candles] == [_T0, _T0 + 60_000]


def test_parse_rejects_non_multiple_of_1000_microseconds(tmp_path):
    row = _kline_row(0, us=True).split(",")
    row[0] = str(int(row[0]) + 1)
    with pytest.raises(DumpFormatError, match="multiplo de 1000"):
        parse_klines(_write_zip(tmp_path, [",".join(row)]))


@pytest.mark.parametrize("us", [False, True], ids=["ms", "us"])
@pytest.mark.parametrize(
    ("minutes", "n_rows"),
    [(60, 24), (240, 1), (240, 6), (1_440, 1), (10_080, 1), (3, 2)],
    ids=["1h-x24", "4h-x1", "4h-x6", "1d-x1", "1w-x1", "3m-x2"],
)
def test_parse_rejects_other_interval(tmp_path, us, minutes, n_rows):
    """
    Un dump de otro intervalo tiene timestamps en la grilla de 1m: lo ve
    close_time, no la grilla. Un span de exactamente k minutos menos un tick
    (k > 1) es estructura, no valor: el archivo falla entero desde la primera
    fila, aunque tenga una sola (un diario de 1d), y nunca queda ingerido como
    "todo en cuarentena" con 0 velas (A1).
    """
    rows = [_kline_row(minutes * h, us=us, span_ms=minutes * 60_000 - 1) for h in range(n_rows)]
    expected = rf"fila 1: .*vela de {minutes} minutos: dump de otro intervalo"
    with pytest.raises(DumpFormatError, match=expected):
        parse_klines(_write_zip(tmp_path, rows))


def test_a_file_with_only_quarantined_rows_fails(tmp_path):
    """A1: 0 velas validas y al menos una en cuarentena no es velas sueltas rotas."""
    bad = _kline_row(0).split(",")
    bad[6] = str(int(bad[6]) - 46_000)  # span de 13,999 s: valor imposible, no otro intervalo
    with pytest.raises(DumpFormatError, match=r"0 velas validas y 1 en cuarentena.*fila 1:"):
        parse_klines(_write_zip(tmp_path, [",".join(bad)]))
    parsed = parse_klines(_write_zip(tmp_path, [",".join(bad), _kline_row(1)]))
    assert (len(parsed.candles), len(parsed.quarantined)) == (1, 1)


@pytest.mark.parametrize("us", [False, True], ids=["ms", "us"])
def test_close_time_span_of_1m_is_exact(tmp_path, us):
    """
    ms: close - open == 59_999. µs: == 59_999_999. Un tick de mas o de menos
    no es una vela de 1m: va a cuarentena (D5 punto 6), nunca a las velas.
    La segunda fila, valida, evita que el archivo falle por no tener ninguna.
    """
    row = _kline_row(0, us=us).split(",")
    good = _kline_row(1, us=us)
    span = int(row[6]) - int(row[0])
    assert span == (59_999_999 if us else 59_999)
    assert len(parse_klines(_write_zip(tmp_path, [",".join(row)])).candles) == 1
    for delta in (-1, 1):
        bad = row.copy()
        bad[6] = str(int(row[6]) + delta)
        parsed = parse_klines(_write_zip(tmp_path, [",".join(bad), good]))
        assert [c.ts_ms for c in parsed.candles] == [_T0 + 60_000]
        (q,) = parsed.quarantined
        assert "vela de 1m" in q.reason and q.ts_ms == _T0


def test_parse_error_names_file_row_and_column(tmp_path):
    bad = _kline_row(1).replace("73039.79000000", "73039.790000001", 1)
    with pytest.raises(DumpFormatError, match=r"BTCUSDT-1m-2024-03-14\.zip fila 2: close"):
        parse_klines(_write_zip(tmp_path, [_kline_row(0), bad]))


def test_parse_rejects_wrong_column_count_and_quarantines_ohlc(tmp_path):
    with pytest.raises(DumpFormatError, match="columnas"):
        parse_klines(_write_zip(tmp_path, [_kline_row(0) + ",extra"]))
    incoherent = _kline_row(0).replace("73072.41000000", "1.00000000", 1)  # high < open
    (q,) = parse_klines(_write_zip(tmp_path, [incoherent, _kline_row(1)])).quarantined
    assert "OHLC" in q.reason


def _row_with(open_t: int, *, taker: str = "10.36788000") -> str:
    return (
        f"{open_t},73072.40000000,73072.41000000,73032.76000000,73039.79000000,42.31188000,{open_t + 59_999},"
        f"3090917.75517840,2458,{taker},757302.47345850,0"
    )


@pytest.mark.parametrize(
    "row",
    [
        _row_with(_T0 + 1_000),  # fuera de la grilla de 1m (M6)
        _row_with(_T0 + 30_000),
        _row_with(4_102_444_800_000),  # 2100-01-01, fuera de rango (M7)
    ],
    ids=["grid+1s", "grid+30s", "max"],
)
def test_invalid_row_is_a_dump_format_error_not_an_integrity_error(tmp_path, row):
    """
    Si la validacion en Python se relaja, el CHECK del store lo ataja como
    sqlite3.IntegrityError, que no es error de serie: sync_universe abortaria
    el universo entero en vez de anotar la falla de esta serie. Grilla y rango
    son estructura: nunca cuarentena.
    """
    with pytest.raises(DumpFormatError):
        parse_klines(_write_zip(tmp_path, [row]))


def test_taker_over_volume_by_one_unit_never_reaches_candles(tmp_path):
    """M11: taker > volume por 1e-8 es un valor imposible: cuarentena, no vela."""
    parsed = parse_klines(_write_zip(tmp_path, [_row_with(_T0, taker="42.31188001"), _kline_row(1)]))
    assert [c.ts_ms for c in parsed.candles] == [_T0 + 60_000]
    assert "taker_buy_volume" in parsed.quarantined[0].reason


def test_parse_rejects_zip_with_several_files(tmp_path):
    p = tmp_path / "x.zip"
    with zipfile.ZipFile(p, "w") as zf:
        zf.writestr("a.csv", _kline_row(0))
        zf.writestr("b.csv", _kline_row(1))
    with pytest.raises(DumpFormatError, match="un solo CSV"):
        parse_klines(p)


_FSX = "fsx-data/collector_data/data/spot/monthly/aggTrades/PAXGUSDT/"


def _multi_zip(entries: list[tuple[str, str, int]]) -> bytes:
    """Zip con varias entradas (nombre, contenido, metodo), en ese orden."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        for arcname, text, method in entries:
            zf.writestr(arcname, text, compress_type=method)
    return buf.getvalue()


_DEFL, _STOR = zipfile.ZIP_DEFLATED, zipfile.ZIP_STORED


@pytest.mark.parametrize("second", [_DEFL, _STOR], ids=["deflate", "stored"])
def test_identical_duplicate_entries_are_read_once(tmp_path, second):
    """
    Caso real: PAXGUSDT-aggTrades-2021-12.zip trae el mismo CSV dos veces, el
    segundo bajo una carpeta `fsx-data/...` (empaquetado de Binance; el zip
    pasa su .CHECKSUM). Mismo nombre base, tamaño y CRC: se lee una sola copia.
    """
    agg_name = "PAXGUSDT-aggTrades-2021-12.zip"
    agg_csv = "\n".join(f"{i},1800.5,2,{i},{i},{_T0 + i},true" for i in range(1, 4)) + "\n"
    agg = _multi_zip(
        [
            ("PAXGUSDT-aggTrades-2021-12.csv", agg_csv, _DEFL),
            (_FSX + "PAXGUSDT-aggTrades-2021-12.csv", agg_csv, second),
        ]
    )
    p = tmp_path / agg_name
    p.write_bytes(agg)
    assert parse_agg_trades(p)["agg_trade_id"].tolist() == [1, 2, 3]
    agg_ref = DumpRef("spot", "PAXGUSDT", "aggTrades", None, "2021-12", "monthly")
    assert agg_ref.filename == agg_name
    dl._check_zip_integrity(agg, agg_ref)  # testzip sobre las dos entradas

    kl_csv = "\n".join(_kline_row(i) for i in range(3)) + "\n"
    kl = _multi_zip(
        [(_FSX + "BTCUSDT-1m-2024-03-14.csv", kl_csv, second), ("BTCUSDT-1m-2024-03-14.csv", kl_csv, _DEFL)]
    )
    p = tmp_path / _REF.filename
    p.write_bytes(kl)
    assert len(parse_klines(p).candles) == 3
    dl._check_zip_integrity(kl, _REF)


_ROW0, _ROW1 = _kline_row(0) + "\n", _kline_row(1) + "\n"


@pytest.mark.parametrize(
    ("entries", "match"),
    [
        # nombre base distinto del CSV esperado, aunque el contenido sea igual
        ([("BTCUSDT-1m-2024-03-14.csv", _ROW0, _DEFL), (_FSX + "OTRO.csv", _ROW0, _DEFL)], "un solo CSV"),
        ([("x.csv", _ROW0, _DEFL), (_FSX + "x.csv", _ROW0, _DEFL)], "un solo CSV"),
        # mismo nombre, contenido distinto: tamaño igual y CRC distinto
        (
            [("BTCUSDT-1m-2024-03-14.csv", _ROW0, _DEFL), (_FSX + "BTCUSDT-1m-2024-03-14.csv", _ROW1, _DEFL)],
            "un solo CSV",
        ),
        # mismo nombre, tamaño distinto
        (
            [
                ("BTCUSDT-1m-2024-03-14.csv", _ROW0, _DEFL),
                (_FSX + "BTCUSDT-1m-2024-03-14.csv", _ROW0 + _ROW1, _DEFL),
            ],
            "un solo CSV",
        ),
        # el CSV mas un archivo ajeno
        ([("BTCUSDT-1m-2024-03-14.csv", _ROW0, _DEFL), ("LEEME.txt", "hola", _DEFL)], "un solo CSV"),
        # una entrada de directorio ya no se ignora
        ([("fsx-data/", "", _STOR), ("BTCUSDT-1m-2024-03-14.csv", _ROW0, _DEFL)], "un solo CSV"),
        # copia identica, pero con bzip2: el metodo se mira en TODAS las entradas
        (
            [
                ("BTCUSDT-1m-2024-03-14.csv", _ROW0, _DEFL),
                (_FSX + "BTCUSDT-1m-2024-03-14.csv", _ROW0, zipfile.ZIP_BZIP2),
            ],
            "deflate o stored",
        ),
        # entrada de directorio con lzma (A23)
        (
            [("fsx-data/", "", zipfile.ZIP_LZMA), ("BTCUSDT-1m-2024-03-14.csv", _ROW0, _DEFL)],
            "deflate o stored",
        ),
    ],
    ids=[
        "otro-nombre",
        "no-es-el-esperado",
        "otro-crc",
        "otro-tamano",
        "archivo-ajeno",
        "directorio",
        "bzip2",
        "dir-lzma",
    ],
)
def test_entries_that_are_not_identical_copies_are_rejected(tmp_path, entries, match):
    data = _multi_zip(entries)
    p = tmp_path / _REF.filename
    p.write_bytes(data)
    with pytest.raises(DumpFormatError, match=match):
        parse_klines(p)
    with pytest.raises(DumpFormatError, match=match):
        dl._check_zip_integrity(data, _REF)


def _set_encrypted_flag(data: bytes, index: int) -> bytes:
    """Prende el bit de cifrado de la entrada `index` en el central directory."""
    out = bytearray(data)
    pos = -1
    for _ in range(index + 1):
        pos = out.find(b"PK\x01\x02", pos + 1)
    assert pos >= 0
    out[pos + 8] |= 0x1
    return bytes(out)


@pytest.mark.parametrize("index", [0, 1], ids=["la-que-se-lee", "la-copia"])
def test_an_encrypted_entry_is_a_dump_format_error(tmp_path, index):
    """A24: zipfile rechaza una entrada cifrada con RuntimeError, que no es error de serie."""
    data = _set_encrypted_flag(
        _multi_zip(
            [("BTCUSDT-1m-2024-03-14.csv", _ROW0, _DEFL), (_FSX + "BTCUSDT-1m-2024-03-14.csv", _ROW0, _DEFL)]
        ),
        index,
    )
    p = tmp_path / _REF.filename
    p.write_bytes(data)
    with pytest.raises(DumpFormatError, match="cifrada"):
        parse_klines(p)
    with pytest.raises(DumpFormatError, match="cifrada"):
        dl._check_zip_integrity(data, _REF)


def test_a_csv_that_is_not_utf8_is_a_dump_format_error(tmp_path):
    """UnicodeDecodeError no es error de serie: cortaba el sync entero con un traceback."""
    p = tmp_path / _REF.filename
    with zipfile.ZipFile(p, "w") as zf:
        zf.writestr("BTCUSDT-1m-2024-03-14.csv", _kline_row(0).encode() + b"\xff\n")
    with pytest.raises(DumpFormatError, match="no es UTF-8"):
        parse_klines(p)
    agg = tmp_path / "X-aggTrades-2024-03.zip"
    with zipfile.ZipFile(agg, "w") as zf:
        zf.writestr("X-aggTrades-2024-03.csv", f"1,100.5,2,1,1,{_T0},true\xff\n".encode("latin-1"))
    with pytest.raises(DumpFormatError, match="no es UTF-8"):
        parse_agg_trades(agg)


def test_a_checksum_that_is_not_utf8_is_a_dump_format_error(tmp_path):
    """Publicado o en disco, un .CHECKSUM que no es UTF-8 falla la serie, no el sync."""
    http = FakeHttp({_REF.url: _zip(_REF.filename, [_kline_row(0)]), _REF.checksum_url: b"\xff\xfe"})
    with pytest.raises(DumpFormatError, match="CHECKSUM: no es UTF-8"):
        fetch_dump(_REF, tmp_path, http=http)
    chk = dump_path(_REF, tmp_path).with_name(_REF.filename + ".CHECKSUM")
    chk.parent.mkdir(parents=True, exist_ok=True)
    chk.write_bytes(b"\xff\xfe")
    with pytest.raises(DumpFormatError, match="CHECKSUM: no es UTF-8"):
        fetch_dump(_REF, tmp_path, http=FakeHttp({}))


def test_parse_rejects_a_csv_over_the_uncompressed_cap(tmp_path, monkeypatch):
    """A5: el tope se mira en ZipInfo.file_size, antes de descomprimir."""
    p = _write_zip(tmp_path, [_kline_row(i) for i in range(3)])
    size = zipfile.ZipFile(p).infolist()[0].file_size
    monkeypatch.setattr(dl, "MAX_CSV_BYTES", {"klines": size - 1, "aggTrades": 2 << 30})
    with pytest.raises(DumpFormatError, match="tope"):
        parse_klines(p)
    monkeypatch.setattr(dl, "MAX_CSV_BYTES", {"klines": size, "aggTrades": 2 << 30})
    assert len(parse_klines(p).candles) == 3  # justo en el tope, pasa


def _lie_about_file_size(data: bytes, file_size: int) -> bytes:
    """Reescribe el tamaño descomprimido en el header local y en el central directory."""
    out = bytearray(data)
    local, central = out.find(b"PK\x03\x04"), out.find(b"PK\x01\x02")
    assert local >= 0 and central > local
    out[local + 22 : local + 26] = file_size.to_bytes(4, "little")
    out[central + 24 : central + 28] = file_size.to_bytes(4, "little")
    return bytes(out)


def test_a_lying_file_size_does_not_decompress_past_the_cap(tmp_path, monkeypatch):
    """
    B2: un zip (verificado contra su .CHECKSUM, que viene del mismo host) que
    declara un file_size chico pasa el rechazo temprano. La lectura tiene que
    quedar acotada igual: `ZipFile.read` descomprimia TODO antes de recortar.
    """
    cap = 64 << 10
    monkeypatch.setattr(dl, "MAX_CSV_BYTES", {"klines": cap, "aggTrades": 2 << 30})
    csv_text = "\n".join(_kline_row(i) for i in range(45_000)) + "\n"  # ~6,8 MB, mas de 100 veces el tope
    assert len(csv_text) > 100 * cap
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("BTCUSDT-1m-2024-03-14.csv", csv_text)
    p = tmp_path / "BTCUSDT-1m-2024-03-14.zip"
    p.write_bytes(_lie_about_file_size(buf.getvalue(), 100))
    assert zipfile.ZipFile(p).infolist()[0].file_size == 100

    produced: list[int] = []
    real_decompressobj = zlib.decompressobj

    class _Spy:
        def __init__(self, inner):
            self._inner = inner

        def decompress(self, data, max_length=0):
            out = self._inner.decompress(data, max_length)
            produced.append(len(out))
            return out

        def flush(self, *args):
            out = self._inner.flush(*args)
            produced.append(len(out))
            return out

        def __getattr__(self, name):
            return getattr(self._inner, name)

    monkeypatch.setattr(zlib, "decompressobj", lambda *a, **k: _Spy(real_decompressobj(*a, **k)))
    with pytest.raises(DumpFormatError):
        parse_klines(p)
    assert produced, "el espia no vio la descompresion"
    assert sum(produced) <= cap + 1


def test_the_bounded_read_rejects_a_csv_over_the_cap_whatever_file_size_says(tmp_path, monkeypatch):
    """B2: la lectura acotada rechaza por si sola, sin depender del rechazo temprano."""
    p = _write_zip(tmp_path, [_kline_row(i) for i in range(3)])
    size = zipfile.ZipFile(p).infolist()[0].file_size
    monkeypatch.setattr(dl, "MAX_CSV_BYTES", {"klines": size - 1, "aggTrades": 2 << 30})
    monkeypatch.setattr(dl, "_csv_member", lambda zf, name, dataset: zf.infolist()[0].filename)
    with pytest.raises(DumpFormatError, match="tope"):
        parse_klines(p)


@pytest.mark.parametrize("method", [zipfile.ZIP_BZIP2, zipfile.ZIP_LZMA], ids=["bzip2", "lzma"])
def test_only_deflate_or_stored_members_are_opened(tmp_path, monkeypatch, method):
    """
    B3: solo deflate respeta el `n` de `read(n)`; bzip2 y lzma descomprimen el
    bloque entero antes de recortar. Se rechazan sin abrir el miembro, tanto al
    parsear como en el chequeo de integridad de un zip sin .CHECKSUM.
    """
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=method) as zf:
        zf.writestr("BTCUSDT-1m-2024-03-14.csv", "\n".join(_kline_row(i) for i in range(3)) + "\n")
    data = buf.getvalue()
    p = tmp_path / "BTCUSDT-1m-2024-03-14.zip"
    p.write_bytes(data)

    opened: list[int] = []
    real_get_decompressor = zipfile._get_decompressor

    def spy(compress_type):
        opened.append(compress_type)
        return real_get_decompressor(compress_type)

    monkeypatch.setattr(zipfile, "_get_decompressor", spy)
    with pytest.raises(DumpFormatError, match="deflate o stored"):
        parse_klines(p)
    with pytest.raises(DumpFormatError, match="deflate o stored"):
        dl._check_zip_integrity(data, _REF)
    assert opened == []


@pytest.mark.parametrize("body", [b"<html>502 Bad Gateway</html>", None], ids=["html", "truncado"])
def test_unreadable_zip_is_a_dump_format_error(tmp_path, body):
    """A6: zipfile.BadZipFile no es error de serie; DumpFormatError si."""
    good = _zip("x.zip", [_kline_row(0)])
    p = tmp_path / "x.zip"
    p.write_bytes(good[: len(good) // 2] if body is None else body)
    with pytest.raises(DumpFormatError, match="zip ilegible"):
        parse_klines(p)
    with pytest.raises(DumpFormatError, match="zip ilegible"):
        parse_agg_trades(p)


def _deflated_zip(name: str, lines: list[str]) -> tuple[bytes, int]:
    """(zip con el CSV comprimido con deflate, posicion del primer byte del flujo comprimido)."""
    csv_name = name.removesuffix(".zip") + ".csv"
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        info = zipfile.ZipInfo(csv_name, date_time=_ZIP_DATE_TIME)
        info.compress_type = zipfile.ZIP_DEFLATED
        zf.writestr(info, "\n".join(lines) + "\n")
    data = buf.getvalue()
    assert data[26:30] == len(csv_name).to_bytes(2, "little") + b"\x00\x00"  # largo del nombre, sin extra
    return data, 30 + len(csv_name)


def test_a_corrupt_deflate_stream_is_a_dump_format_error(tmp_path):
    """
    Z15: un zip con el flujo deflate roto no da `BadZipFile` sino `zlib.error`,
    que no es error de serie: saldria crudo y cortaria el sync entero. El
    primer byte del flujo en 0x00 declara un bloque "stored" con largos invalidos.
    """
    data, stream = _deflated_zip(_REF.filename, [_kline_row(i) for i in range(400)])
    broken = bytearray(data)
    broken[stream] = 0x00
    p = tmp_path / _REF.filename
    p.write_bytes(bytes(broken))
    with pytest.raises(zlib.error):  # lo que lanza zipfile: el caso es el de zlib, no otro
        zipfile.ZipFile(p).read(_REF.filename.removesuffix(".zip") + ".csv")
    with pytest.raises(DumpFormatError, match="zip ilegible"):
        parse_klines(p)
    with pytest.raises(DumpFormatError, match="zip ilegible"):
        dl._check_zip_integrity(bytes(broken), _REF)
    agg = tmp_path / "PAXGUSDT-aggTrades-2024-03.zip"
    data, stream = _deflated_zip(agg.name, [f"{i},100.5,2,{i},{i},{_T0 + i},true" for i in range(400)])
    agg.write_bytes(data[:stream] + b"\x00" + data[stream + 1 :])
    with pytest.raises(DumpFormatError, match="zip ilegible"):
        parse_agg_trades(agg)
    # y como error de serie de un zip sin .CHECKSUM: no se escribe nada
    http = FakeHttp({_REF.url: bytes(broken), _REF.checksum_url: None})
    with pytest.raises(DumpFormatError, match="zip ilegible"):
        fetch_dump(_REF, tmp_path / "raw", http=http)
    assert _leftovers(tmp_path / "raw") == []


def _zip_whose_member_claims_more_bytes_than_the_file_has(name: str, lines: list[str]) -> bytes:
    """
    Dos entradas del directorio central apuntan al MISMO header local (copias
    "identicas": mismo nombre base, tamaño y CRC) y declaran mas bytes de los
    que el archivo tiene. zipfile solo avisa ("Overlapped entries") para la
    primera, y al leerla el archivo se termina antes: `EOFError`.
    """
    base = _zip(name, lines)
    cd, eocd = base.find(b"PK\x01\x02"), base.find(b"PK\x05\x06")
    assert 0 < cd < eocd and base.count(b"PK\x01\x02") == 1
    claimed = (4 * len(base)).to_bytes(4, "little")
    first = bytearray(base[cd:eocd])
    first[20:24] = first[24:28] = claimed  # tamaño comprimido y descomprimido
    csv_name = bytes(first[46:])
    copy_name = b"fsx-data/" + csv_name
    copy = first[:46] + copy_name
    copy[28:30] = len(copy_name).to_bytes(2, "little")
    directory = bytes(first) + bytes(copy)
    tail = bytearray(base[eocd:])
    tail[8:10] = tail[10:12] = (2).to_bytes(2, "little")  # dos entradas
    tail[12:16] = len(directory).to_bytes(4, "little")
    return base[:cd] + directory + bytes(tail)


def test_a_member_that_ends_before_its_declared_size_is_a_dump_format_error(tmp_path):
    """
    Z14: `EOFError` de zipfile (el miembro declara mas bytes de los que quedan
    en el archivo) tampoco es error de serie. El mutation-tester v0.7 no logro
    provocarlo; se llega con dos entradas que comparten header local.
    """
    data = _zip_whose_member_claims_more_bytes_than_the_file_has(
        _REF.filename, [_kline_row(i) for i in range(3)]
    )
    p = tmp_path / _REF.filename
    p.write_bytes(data)
    with pytest.warns(UserWarning, match="Overlapped entries"), pytest.raises(EOFError):
        zipfile.ZipFile(p).read(_REF.filename.removesuffix(".zip") + ".csv")
    with pytest.warns(UserWarning, match="Overlapped entries"):
        with pytest.raises(DumpFormatError, match="zip ilegible"):
            parse_klines(p)
        with pytest.raises(DumpFormatError, match="zip ilegible"):
            dl._check_zip_integrity(data, _REF)


def test_a_single_member_that_is_not_a_csv_is_rejected(tmp_path):
    """Z9: un zip con un solo miembro que no es `.csv` no se lee como CSV, aunque su contenido lo sea."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr(zipfile.ZipInfo("leeme.txt", date_time=_ZIP_DATE_TIME), _ROW0)
    p = tmp_path / _REF.filename
    p.write_bytes(buf.getvalue())
    with pytest.raises(DumpFormatError, match="un solo CSV"):
        parse_klines(p)
    with pytest.raises(DumpFormatError, match="un solo CSV"):
        dl._check_zip_integrity(buf.getvalue(), _REF)


def test_copies_with_the_same_crc_and_another_declared_size_are_rejected(tmp_path):
    """
    Z7: "copias identicas" es mismo tamaño Y mismo CRC. Dos entradas con el
    mismo CRC y distinto `file_size` declarado no lo son (el caso `otro-tamano`
    de arriba cambia el contenido, y con el el CRC: no distingue).
    """
    data = bytearray(
        _multi_zip(
            [("BTCUSDT-1m-2024-03-14.csv", _ROW0, _DEFL), (_FSX + "BTCUSDT-1m-2024-03-14.csv", _ROW0, _DEFL)]
        )
    )
    second = data.find(b"PK\x01\x02", data.find(b"PK\x01\x02") + 1)
    assert second > 0
    data[second + 24 : second + 28] = (len(_ROW0) + 1).to_bytes(4, "little")  # file_size de la copia
    first, copy = zipfile.ZipFile(io.BytesIO(bytes(data))).infolist()
    assert first.CRC == copy.CRC and (first.file_size, copy.file_size) == (len(_ROW0), len(_ROW0) + 1)
    p = tmp_path / _REF.filename
    p.write_bytes(bytes(data))
    with pytest.raises(DumpFormatError, match="un solo CSV"):
        parse_klines(p)
    with pytest.raises(DumpFormatError, match="un solo CSV"):
        dl._check_zip_integrity(bytes(data), _REF)


@pytest.mark.parametrize(
    "ref",
    [_REF, DumpRef("spot", "PAXGUSDT", "aggTrades", None, "2024-03", "monthly")],
    ids=["klines", "aggTrades"],
)
def test_unverified_zip_with_a_csv_over_the_cap_is_not_written(tmp_path, monkeypatch, ref):
    """
    Z4: sin `.CHECKSUM`, lo unico que frena un zip con un CSV mas grande que el
    tope es el rechazo por el `file_size` declarado: no se escribe ni queda
    como cache. Importa para aggTrades, que al bajarse no pasan por el parseo.
    """
    data = _zip(ref.filename, [_kline_row(i) for i in range(3)])
    size = zipfile.ZipFile(io.BytesIO(data)).infolist()[0].file_size
    caps = {"klines": 2 << 30, "aggTrades": 2 << 30}
    monkeypatch.setattr(dl, "MAX_CSV_BYTES", caps | {ref.dataset: size - 1})
    http = FakeHttp({ref.url: data, ref.checksum_url: None})
    with pytest.raises(DumpFormatError, match=rf"mide {size} bytes, tope {size - 1} para {ref.dataset}"):
        fetch_dump(ref, tmp_path, http=http)
    assert _leftovers(tmp_path) == []
    # justo en el tope se acepta, sin verificar
    monkeypatch.setattr(dl, "MAX_CSV_BYTES", caps | {ref.dataset: size})
    got = fetch_dump(ref, tmp_path, http=http)
    assert got is not None and not got.checksum_verified
    assert [p.name for p in _leftovers(tmp_path)] == [ref.filename]


def test_unverified_zip_with_bad_crc_is_not_written(tmp_path):
    """A6: sin .CHECKSUM, un zip con el CRC roto no se guarda (ni queda como cache)."""
    data = bytearray(_zip(_REF.filename, [_kline_row(i) for i in range(50)]))
    data[60] ^= 0xFF  # un byte del contenido comprimido
    http = FakeHttp({_REF.url: bytes(data), _REF.checksum_url: None})
    with pytest.raises(DumpFormatError):
        fetch_dump(_REF, tmp_path, http=http)
    assert _leftovers(tmp_path) == []


def test_broken_unverified_zip_on_disk_is_downloaded_again(tmp_path):
    good, routes = _served()
    routes[_REF.checksum_url] = None
    zip_path = dump_path(_REF, tmp_path)
    zip_path.parent.mkdir(parents=True)
    zip_path.write_bytes(b"<html>no es un zip</html>")
    http = FakeHttp(routes)
    got = fetch_dump(_REF, tmp_path, http=http)
    assert got is not None and not got.checksum_verified
    assert _REF.url in http.calls
    assert zip_path.read_bytes() == good


# ---------------------------------------------------------------------------
# parse_agg_trades
# ---------------------------------------------------------------------------


def test_parse_agg_trades_spot_and_futures(tmp_path):
    spot = _write_zip(
        tmp_path,
        [
            "agg_trade_id,price,quantity,first_trade_id,last_trade_id,transact_time,is_buyer_maker,is_best_match",
            f"1,2150.10000000,0.50000000,10,11,{_T0 * 1000},True,True",
            f"2,2150.20000000,0.25000000,12,12,{_T0 * 1000 + 5000},False,True",
        ],
        name="PAXGUSDT-aggTrades-2025-01.zip",
    )
    df = parse_agg_trades(spot)
    assert df["ts_us"].tolist() == [_T0 * 1000, _T0 * 1000 + 5000]
    assert df["price"].tolist() == [215_010_000_000, 215_020_000_000]
    assert df["qty"].tolist() == [SCALE // 2, SCALE // 4]
    assert df["is_buyer_maker"].tolist() == [True, False]
    fut = _write_zip(tmp_path, [f"1,100.5,2,1,1,{_T0},false"], name="BTCUSDT-aggTrades-2024-03.zip")
    assert parse_agg_trades(fut)["is_buyer_maker"].tolist() == [False]


def test_parse_agg_trades_keeps_sub_millisecond_microseconds(tmp_path):
    """
    Spot desde 2025-01: `transact_time` en µs con precision sub-milisegundo
    (forma de la fila 1 real de PAXGUSDT-aggTrades-2025-01). Se conserva
    exacto en `ts_us`; un dump en ms sale multiplicado por 1000.
    """
    us = _write_zip(
        tmp_path,
        [
            "11026526,2633.00000000,0.00190000,15391330,15391330,1735689603378830,True,True",
            "11026527,2634.00000000,0.03960000,15391331,15391331,1735689607401281,False,True",
        ],
        name="PAXGUSDT-aggTrades-2025-01.zip",
    )
    df = parse_agg_trades(us)
    assert df["ts_us"].tolist() == [1735689603378830, 1735689607401281]
    assert df["agg_trade_id"].tolist() == [11026526, 11026527]
    ms = _write_zip(
        tmp_path,
        ["10675067,2637.00000000,0.00880000,14781931,14781931,1733011221899,True,True"],
        name="PAXGUSDT-aggTrades-2024-12.zip",
    )
    assert parse_agg_trades(ms)["ts_us"].tolist() == [1733011221899000]


@pytest.mark.parametrize("first,second", [(_T0, _T0 * 1000 + 1), (_T0 * 1000, _T0 + 1)])
def test_parse_agg_trades_rejects_mixed_units_in_one_file(tmp_path, first, second):
    p = _write_zip(
        tmp_path,
        [f"1,100.5,2,1,1,{first},true,true", f"2,100.5,2,2,2,{second},false,true"],
        name="X-aggTrades-2024-03.zip",
    )
    with pytest.raises(DumpFormatError, match="fila 2 transact_time.*unidades mezcladas"):
        parse_agg_trades(p)


@pytest.mark.parametrize("ts", [_T0 // 1000, 4_102_444_800_000_000])  # segundos; 2100 en µs
def test_parse_agg_trades_rejects_time_out_of_range(tmp_path, ts):
    p = _write_zip(tmp_path, [f"1,100.5,2,1,1,{ts},true,true"], name="X-aggTrades-2024-03.zip")
    with pytest.raises(DumpFormatError, match="fuera de rango"):
        parse_agg_trades(p)


@pytest.mark.parametrize("ts", [1_500_000_000_000_000, 1_500_000_000_000], ids=["us", "ms"])
def test_parse_agg_trades_time_range_includes_its_lower_edge(tmp_path, ts):
    """
    A4c: el rango de `transact_time` es [2017-07-14 02:40 UTC, 2100-01-01), con
    el borde inferior ADENTRO, igual que el de las velas. Un tick antes, afuera.
    """
    p = _write_zip(tmp_path, [f"1,100.5,2,1,1,{ts},true,true"], name="X-aggTrades-2024-03.zip")
    assert parse_agg_trades(p)["ts_us"].tolist() == [1_500_000_000_000_000]
    p = _write_zip(tmp_path, [f"1,100.5,2,1,1,{ts - 1},true,true"], name="X-aggTrades-2024-03.zip")
    with pytest.raises(DumpFormatError, match="fuera de rango"):
        parse_agg_trades(p)


@pytest.mark.parametrize("second_id", [1, 0])
def test_parse_agg_trades_rejects_ids_that_do_not_increase(tmp_path, second_id):
    p = _write_zip(
        tmp_path,
        [f"1,100.5,2,1,1,{_T0},true,true", f"{second_id},100.5,2,2,2,{_T0 + 1},false,true"],
        name="X-aggTrades-2024-03.zip",
    )
    with pytest.raises(DumpFormatError, match="fila 2: agg_trade_id"):
        parse_agg_trades(p)


_WIDE = "12345678901.12345678"  # 19 digitos significativos: float64 no los representa
_WIDE_SCALED = 1_234_567_890_112_345_678


def test_parse_klines_never_goes_through_float(tmp_path):
    """
    Invariante 2: cada campo de precio y volumen se parsea desde el texto.
    Un `float(...)` en cualquiera de ellos pierde digitos en silencio.
    """
    open_t = _T0
    row = f"{open_t},{_WIDE},{_WIDE},{_WIDE},{_WIDE},{_WIDE},{open_t + 59_999},{_WIDE},7,{_WIDE},{_WIDE},0"
    (c,) = parse_klines(_write_zip(tmp_path, [row])).candles
    for field in (
        "open",
        "high",
        "low",
        "close",
        "volume",
        "quote_volume",
        "taker_buy_volume",
        "taker_buy_quote_volume",
    ):
        assert getattr(c, field) == _WIDE_SCALED, field


def test_parse_agg_trades_never_goes_through_float(tmp_path):
    p = _write_zip(tmp_path, [f"1,{_WIDE},{_WIDE},1,1,{_T0},false"], name="X-aggTrades-2024-03.zip")
    df = parse_agg_trades(p)
    assert df["price"].tolist() == [_WIDE_SCALED]
    assert df["qty"].tolist() == [_WIDE_SCALED]


def test_parse_agg_trades_rejects_bad_boolean(tmp_path):
    p = _write_zip(tmp_path, [f"1,100.5,2,1,1,{_T0},maybe"], name="X-aggTrades-2024-03.zip")
    with pytest.raises(DumpFormatError, match="booleano"):
        parse_agg_trades(p)


# ---------------------------------------------------------------------------
# urlopen_fetcher, con urlopen y sleep reemplazados
# ---------------------------------------------------------------------------


class _Resp:
    """Respuesta falsa. Consume el cuerpo y registra el tamaño pedido en cada lectura."""

    def __init__(self, body: bytes, final_url: str, headers: dict | None = None) -> None:
        self.body, self.final_url = body, final_url
        self.headers = {} if headers is None else headers
        self.pos = 0
        self.requested: list[int] = []

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def geturl(self):
        return self.final_url

    def read(self, n: int = -1):
        self.requested.append(n)
        end = len(self.body) if n < 0 else self.pos + n
        out, self.pos = self.body[self.pos : end], min(end, len(self.body))
        return out

    def read1(self, n: int = -1):
        return self.read(n)


def _http_error(code: int) -> urllib.error.HTTPError:
    return urllib.error.HTTPError("https://x", code, "err", {}, None)


@pytest.fixture
def scripted(monkeypatch):
    """Guion de respuestas de urlopen, en orden. Registra las esperas."""
    state = {"script": [], "waits": [], "calls": 0}

    def fake_urlopen(request, timeout):
        state["calls"] += 1
        item = state["script"].pop(0)
        if isinstance(item, BaseException):
            raise item
        return item

    monkeypatch.setattr(dl, "_urlopen", fake_urlopen)
    monkeypatch.setattr(dl, "_sleep", lambda s: state["waits"].append(s))
    return state


_URL = "https://data.binance.vision/data/x.zip"


def test_fetcher_retries_only_on_network_errors(scripted):
    scripted["script"] = [urllib.error.URLError("dns"), _http_error(503), _Resp(b"ok", _URL)]
    assert urlopen_fetcher(_URL) == b"ok"
    assert scripted["waits"] == [2, 4]


def test_fetcher_fails_fast_on_4xx_and_returns_none_on_404(scripted):
    scripted["script"] = [_http_error(403)]
    with pytest.raises(FetchError, match="403"):
        urlopen_fetcher(_URL)
    assert scripted["waits"] == []
    scripted["script"] = [_http_error(404)]
    assert urlopen_fetcher(_URL) is None


def test_fetcher_gives_up_after_four_retries(scripted):
    scripted["script"] = [TimeoutError()] * 5
    with pytest.raises(FetchError, match="reintentos"):
        urlopen_fetcher(_URL)
    assert scripted["waits"] == [2, 4, 8, 16]
    assert scripted["calls"] == 5


def test_fetcher_requires_https_also_after_redirects(scripted):
    with pytest.raises(ValueError, match="https"):
        urlopen_fetcher("http://data.binance.vision/data/x.zip")
    scripted["script"] = [_Resp(b"ok", "http://mirror.example/x.zip")]
    with pytest.raises(FetchError, match="otra URL"):
        urlopen_fetcher(_URL)
    assert scripted["waits"] == []


@pytest.mark.parametrize(
    "url",
    [
        "https://example.com/data/x.zip",
        "https://data.binance.vision.example.com/x.zip",
        "https://user@data.binance.vision/x.zip",
        "https://data.binance.vision:8443/x.zip",
        "https://api.binance.com/api/v3/order",
    ],
)
def test_fetcher_rejects_hosts_outside_the_allowlist_before_any_request(scripted, url):
    """A1: solo Data Vision, la API de futuros y FRED; se chequea antes de abrir nada."""
    with pytest.raises(ValueError, match="fuera de la lista"):
        urlopen_fetcher(url)
    assert scripted["calls"] == 0


def test_allowlist_covers_every_url_the_phase_builds():
    from sr_aurum.data.external import fred_url
    from sr_aurum.data.funding import FAPI_BASE, funding_rate_url

    urls = [_REF.url, _REF.checksum_url, funding_rate_url("BTCUSDT", 0, 1), FAPI_BASE + "/x", fred_url("X")]
    for url in urls:
        dl._check_url(url)


@pytest.mark.parametrize("code", [300, 301, 302, 307, 399])
def test_fetcher_turns_a_redirect_into_fetch_error_without_retry(scripted, code):
    """D24: toda la clase 3xx, desde el 300, sale con el mensaje de redireccion."""
    scripted["script"] = [_http_error(code)]
    with pytest.raises(FetchError, match=rf"redireccion rechazada \(HTTP {code}\)"):
        urlopen_fetcher(_URL)
    assert (scripted["calls"], scripted["waits"]) == (1, [])


def test_fetcher_does_not_call_a_4xx_a_redirect(scripted):
    scripted["script"] = [_http_error(400)]
    with pytest.raises(FetchError) as exc:
        urlopen_fetcher(_URL)
    assert str(exc.value).endswith(": HTTP 400") and "redireccion" not in str(exc.value)


def test_fetcher_rejects_a_response_from_another_host(scripted):
    scripted["script"] = [_Resp(b"ok", "https://mirror.example/x.zip")]
    with pytest.raises(FetchError, match="otra URL"):
        urlopen_fetcher(_URL)


@pytest.mark.slow
def test_real_opener_does_not_follow_redirects(monkeypatch):
    """
    A1: el opener del modulo no sigue una 3xx (urllib reenviaria los headers al
    host nuevo). Servidor en loopback, sin red real: /a redirige a /b y /b no se pide.
    Sin proxy del entorno de por medio (A18).
    """
    import http.server
    import threading

    _bypass_proxies(monkeypatch)

    hits: list[str] = []

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            hits.append(self.path)
            if self.path == "/a":
                self.send_response(302)
                self.send_header("Location", "/b")
                self.end_headers()
            else:
                self.send_response(200)
                self.end_headers()
                self.wfile.write(b"b")

        def log_message(self, *args):
            pass

    server = http.server.HTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        with pytest.raises(urllib.error.HTTPError) as exc:
            dl._urlopen(f"http://127.0.0.1:{server.server_port}/a", timeout=5)
        assert exc.value.code == 302
        exc.value.close()
    finally:
        server.shutdown()
        server.server_close()
    assert hits == ["/a"]


def test_fetcher_rejects_a_declared_content_length_over_the_cap(scripted):
    """A5: no se lee el cuerpo si el Content-Length ya pasa el tope; sin reintento."""
    scripted["script"] = [_Resp(b"ok", _URL, {"Content-Length": str(dl.MAX_RESPONSE_BYTES + 1)})]
    with pytest.raises(FetchError, match="Content-Length"):
        urlopen_fetcher(_URL)
    assert (scripted["calls"], scripted["waits"]) == (1, [])


def test_fetcher_accepts_a_declared_content_length_of_exactly_the_cap(scripted, monkeypatch):
    """D11: el tope es inclusivo. Exactamente `MAX_RESPONSE_BYTES` se acepta; un byte mas, no."""
    monkeypatch.setattr(dl, "MAX_RESPONSE_BYTES", 4)
    scripted["script"] = [_Resp(b"abcd", _URL, {"Content-Length": "4"})]
    assert urlopen_fetcher(_URL) == b"abcd"
    scripted["script"] = [_Resp(b"abcde", _URL, {"Content-Length": "5"})]
    with pytest.raises(FetchError, match="Content-Length 5 > tope 4 bytes"):
        urlopen_fetcher(_URL)


def test_fetcher_caps_the_bytes_read_without_content_length(scripted, monkeypatch):
    monkeypatch.setattr(dl, "MAX_RESPONSE_BYTES", 10)
    scripted["script"] = [_Resp(b"x" * 10, _URL)]
    assert urlopen_fetcher(_URL) == b"x" * 10
    scripted["script"] = [_Resp(b"x" * 11, _URL)]
    with pytest.raises(FetchError, match="tope"):
        urlopen_fetcher(_URL)


def test_fetcher_reads_in_bounded_blocks_without_content_length(scripted):
    """
    A14: sin Content-Length, `read(MAX + 1)` reservaba 1 GiB de entrada aunque
    el cuerpo fuera de 15 bytes. Ninguna lectura pide mas de un bloque de 1 MiB.
    """
    small, big = _Resp(b"funding de 15 b", _URL), _Resp(b"x" * (3 * dl._READ_CHUNK_BYTES + 7), _URL)
    scripted["script"] = [small, big]
    assert urlopen_fetcher(_URL) == b"funding de 15 b"
    assert len(urlopen_fetcher(_URL)) == 3 * dl._READ_CHUNK_BYTES + 7
    for resp in (small, big):
        assert resp.requested and all(0 < n <= dl._READ_CHUNK_BYTES for n in resp.requested)


_PROXY_VARS = ("HTTP_PROXY", "HTTPS_PROXY", "http_proxy", "https_proxy", "ALL_PROXY", "all_proxy")


def _bypass_proxies(monkeypatch) -> None:
    """
    Un request a loopback no puede salir por un proxy del entorno (A18). El
    opener del modulo copio los proxies al importarse, asi que lo que decide es
    NO_PROXY, que urllib mira en cada request; sacar las variables cubre al resto.
    """
    for var in _PROXY_VARS:
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setenv("NO_PROXY", "127.0.0.1,localhost")
    monkeypatch.setenv("no_proxy", "127.0.0.1,localhost")


@pytest.mark.slow
def test_real_response_without_content_length_is_read_in_blocks(monkeypatch):
    """
    A14 con http.client de verdad: HTTP/1.0 sin Content-Length, servidor en
    loopback. `resp.read(MAX + 1)` reservaba 1 GiB; la lectura por bloques, no.
    """
    import http.server
    import threading
    import tracemalloc

    _bypass_proxies(monkeypatch)
    body = b"funding de 15 b"

    class Handler(http.server.BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.0"

        def do_GET(self):
            self.send_response(200)
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):
            pass

    server = http.server.HTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        with dl._urlopen(f"http://127.0.0.1:{server.server_port}/f", timeout=5) as resp:
            assert resp.headers.get("Content-Length") is None
            tracemalloc.start()
            try:
                got = dl._read_capped(resp, "loopback", float("inf"))
                peak = tracemalloc.get_traced_memory()[1]
            finally:
                tracemalloc.stop()
    finally:
        server.shutdown()
        server.server_close()
    assert got == body
    assert peak < 4 * dl._READ_CHUNK_BYTES


class _Drip(_Resp):
    """Gotea un byte por lectura, 10.000 lecturas: con 59 s cada una, mucho mas que el deadline."""

    def read(self, n: int = -1):
        self.requested.append(n)
        return b"x" if len(self.requested) <= 10_000 else b""


def test_fetcher_gives_up_on_a_download_past_the_deadline_without_retry(scripted, monkeypatch):
    """
    A16: el timeout de urlopen es por operacion de socket; un servidor que gotea
    mantiene la descarga viva sin limite. Reloj falso: cada lectura "tarda" 59 s.
    """
    clock = {"t": 1000.0}

    def fake_monotonic():
        clock["t"] += 59.0
        return clock["t"]

    monkeypatch.setattr(dl, "_monotonic", fake_monotonic)
    drip = _Drip(b"", _URL)
    scripted["script"] = [drip]
    with pytest.raises(FetchError, match="tope de 3600 s"):
        urlopen_fetcher(_URL)
    assert (scripted["calls"], scripted["waits"]) == (1, [])
    assert 0 < len(drip.requested) <= dl.MAX_DOWNLOAD_SECONDS / 59 + 1


def test_download_deadline_is_the_documented_number():
    """Cambiar el tope es a proposito: el porque esta junto a la constante."""
    assert dl.MAX_DOWNLOAD_SECONDS == 3600.0


class _TinyChunks:
    """Entrega el cuerpo de a 2 bytes por lectura, sin registrar nada (no ensucia la medicion)."""

    headers: dict = {}

    def __init__(self, body: bytes) -> None:
        self.body, self.pos = body, 0

    def read1(self, n: int = -1):
        out = self.body[self.pos : self.pos + min(n, 2)]
        self.pos += len(out)
        return out


@pytest.mark.slow
def test_small_chunks_do_not_multiply_the_memory():
    """
    A19: con una lista de bloques y `b"".join`, cada bloque de 2 bytes cuesta
    ~35 bytes de objeto: 16 MiB de cuerpo daban ~1 GiB de pico. Con un
    bytearray el pico queda en unas pocas veces el cuerpo.
    """
    import tracemalloc

    body = b"x" * (256 << 10)
    resp = _TinyChunks(body)
    tracemalloc.start()
    try:
        got = dl._read_capped(resp, "chunks", float("inf"))
        peak = tracemalloc.get_traced_memory()[1]
    finally:
        tracemalloc.stop()
    assert got == body
    assert peak < 4 * len(body)


class _Clock:
    """Reloj falso: solo avanza cuando el test lo dice (o cuando `_sleep` espera)."""

    def __init__(self, t: float = 1000.0) -> None:
        self.t = t

    def __call__(self) -> float:
        return self.t


def test_fetcher_does_not_wait_for_a_retry_past_the_deadline(scripted, monkeypatch):
    """
    A20: un primer intento que falla cerca del tope no espera el reintento ni
    vuelve a abrir: la espera lo pasaria. FetchError sin reintento.
    """
    clock = _Clock()
    monkeypatch.setattr(dl, "_monotonic", clock)

    def late_timeout(request, timeout):
        scripted["calls"] += 1
        clock.t += dl.MAX_DOWNLOAD_SECONDS - 1
        raise TimeoutError("lento")

    monkeypatch.setattr(dl, "_urlopen", late_timeout)
    with pytest.raises(FetchError, match="tope de 3600 s"):
        urlopen_fetcher(_URL)
    assert (scripted["calls"], scripted["waits"]) == (1, [])


def test_fetcher_does_not_open_again_past_the_deadline(scripted, monkeypatch):
    """A20: si al volver de la espera el deadline ya paso, no se abre otra conexion."""
    clock = _Clock()
    monkeypatch.setattr(dl, "_monotonic", clock)

    def slow_sleep(seconds):
        scripted["waits"].append(seconds)
        clock.t += dl.MAX_DOWNLOAD_SECONDS + 1  # la espera "tardo" mas de lo pedido

    monkeypatch.setattr(dl, "_sleep", slow_sleep)
    scripted["script"] = [TimeoutError("lento"), _Resp(b"ok", _URL)]
    with pytest.raises(FetchError, match="tope de 3600 s"):
        urlopen_fetcher(_URL)
    assert (scripted["calls"], scripted["waits"]) == (1, [2])


class _SlowResp(_Resp):
    """Cada lectura "tarda" `step` segundos en el reloj falso."""

    def __init__(self, body: bytes, final_url: str, clock: _Clock, step: float) -> None:
        super().__init__(body, final_url)
        self.clock, self.step = clock, step

    def read(self, n: int = -1):
        self.clock.t += self.step
        return super().read(min(n, 1))


def test_the_deadline_counts_from_the_call_not_from_each_attempt(scripted, monkeypatch):
    """
    A21: el deadline es uno por llamada. Un primer intento que falla cerca del
    tope deja poco margen; el segundo intento corta por deadline aunque por si
    solo durara mucho menos que una hora. Con un deadline por intento, pasaba.
    """
    clock = _Clock()
    monkeypatch.setattr(dl, "_monotonic", clock)
    first_wait = dl._RETRY_WAITS_S[0]

    def sleep(seconds):
        scripted["waits"].append(seconds)
        clock.t += seconds

    monkeypatch.setattr(dl, "_sleep", sleep)

    def script(request, timeout):
        scripted["calls"] += 1
        if scripted["calls"] == 1:
            clock.t += dl.MAX_DOWNLOAD_SECONDS - first_wait - 30
            raise TimeoutError("lento")
        return _SlowResp(b"x" * 20, _URL, clock, step=5.0)  # 100 s en total

    monkeypatch.setattr(dl, "_urlopen", script)
    with pytest.raises(FetchError, match="tope de 3600 s"):
        urlopen_fetcher(_URL)
    assert (scripted["calls"], scripted["waits"]) == (2, [first_wait])


@pytest.mark.parametrize(
    "url",
    [
        "HTTPS://fapi.binance.com/fapi/v1/order?symbol=BTCUSDT&signature=deadbeef",
        "Https://data.binance.vision/data/x.zip?signature=deadbeef",
        "https://fapi.binance.com/fapi/v1/order?a=b c&signature=deadbeef",
        "https://fapi.binance.com/fapi/v1/order?a=b\tc&signature=deadbeef",
        "https://fapi.binance.com/fapi/v1/order?a=b\x7fc&signature=deadbeef",
        "https://fapi.binance.com/fapi/v1/order?a=\u00f1&signature=deadbeef",
    ],
    ids=["mayusculas", "mixto", "espacio", "tab", "del", "no-ascii"],
)
def test_fetcher_rejects_urls_that_escape_redaction_before_any_request(scripted, url):
    """
    A13: urlsplit pasa el esquema a minusculas y _QUERY_RE no veia "HTTPS://"; un
    espacio cortaba la redaccion y http.client imprimia el selector con la firma.
    """
    with pytest.raises(ValueError) as exc:
        urlopen_fetcher(url)
    assert scripted["calls"] == 0
    assert "signature" not in str(exc.value) and "deadbeef" not in str(exc.value)


def test_redaction_ignores_the_case_of_the_scheme():
    assert dl.redact_urls("fallo HTTPS://data.binance.vision/x?signature=dead") == (
        "fallo HTTPS://data.binance.vision/x?<redactado>"
    )


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        # el fragmento solo
        (
            "fallo GET https://fapi.binance.com/x#signature=SECRETO",
            "fallo GET https://fapi.binance.com/x?<redactado>",
        ),
        # el fragmento seguido de un query
        (
            "fallo GET https://fapi.binance.com/x#frag?signature=SECRETO",
            "fallo GET https://fapi.binance.com/x?<redactado>",
        ),
        # el query seguido de un fragmento
        (
            "fallo GET https://fapi.binance.com/x?signature=SECRETO#frag y sigue",
            "fallo GET https://fapi.binance.com/x?<redactado> y sigue",
        ),
        # ya redactada: no se vuelve a tocar
        (
            "fallo GET https://fapi.binance.com/x?<redactado>",
            "fallo GET https://fapi.binance.com/x?<redactado>",
        ),
    ],
    ids=["fragmento", "fragmento-y-query", "query-y-fragmento", "ya-redactada"],
)
def test_redaction_also_removes_the_fragment(text, expected):
    """D7: `redact_urls` saca el query string y tambien el fragmento (`#...`)."""
    assert dl.redact_urls(text) == expected


def test_invalid_url_from_http_client_is_not_retried_and_not_echoed(scripted):
    """A13: InvalidURL es determinista (no se reintenta) y su mensaje trae el selector con la firma."""
    import http.client

    error = http.client.InvalidURL("URL can't contain control characters. '/x?a=b c&signature=dead'")
    scripted["script"] = [error]
    with pytest.raises(FetchError) as exc:
        urlopen_fetcher(_SIGNED)
    assert (scripted["calls"], scripted["waits"]) == (1, [])
    assert "signature" not in str(exc.value) and "dead" not in str(exc.value)
    assert exc.value.__cause__ is None
    # A21: `__cause__ is None` vale igual sin `from None`; lo que importa es que el
    # traceback no imprima el InvalidURL como contexto ("During handling...").
    assert exc.value.__suppress_context__ is True
    import traceback

    printed = "".join(traceback.format_exception(exc.value))
    assert "signature" not in printed and "InvalidURL" not in printed


def test_size_caps_are_the_documented_numbers():
    """Cambiar un tope es a proposito: el porque esta escrito junto a la constante."""
    assert dl.MAX_RESPONSE_BYTES == 1 << 30
    assert dl.MAX_CSV_BYTES == {"klines": 64 << 20, "aggTrades": 2 << 30}


_SIGNED = "https://fapi.binance.com/fapi/v1/order?symbol=BTCUSDT&timestamp=1&signature=deadbeef"


@pytest.mark.parametrize("error", [_http_error(403), urllib.error.URLError(f"fallo en {_SIGNED}")])
def test_fetch_errors_never_carry_the_query_string(scripted, error):
    """A3: en la Fase 2 el query de un endpoint firmado lleva la firma."""
    scripted["script"] = [error] * 5
    with pytest.raises(FetchError) as exc:
        urlopen_fetcher(_SIGNED)
    assert "deadbeef" not in str(exc.value) and "timestamp" not in str(exc.value)
    assert "https://fapi.binance.com/fapi/v1/order?<redactado>" in str(exc.value)


def test_fetch_error_past_the_deadline_never_carries_the_query_string(scripted, monkeypatch):
    """
    D19: la rama del deadline arma su propio detalle con el ultimo error, igual
    que la del fallo final. Tampoco lleva el query (la firma) de una URL.
    """
    clock = _Clock()
    monkeypatch.setattr(dl, "_monotonic", clock)

    def late_error(request, timeout):
        scripted["calls"] += 1
        clock.t += dl.MAX_DOWNLOAD_SECONDS - 1  # el reintento ya no entra en el tope
        raise urllib.error.URLError(f"fallo contra {_SIGNED}")

    monkeypatch.setattr(dl, "_urlopen", late_error)
    with pytest.raises(FetchError, match="tope de 3600 s") as exc:
        urlopen_fetcher(_SIGNED)
    assert (scripted["calls"], scripted["waits"]) == (1, [])
    msg = str(exc.value)
    assert "deadbeef" not in msg and "signature" not in msg and "timestamp" not in msg
    # el detalle del ultimo error esta, redactado
    assert "URLError" in msg
    assert msg.count("https://fapi.binance.com/fapi/v1/order?<redactado>") == 2


def test_response_from_another_url_is_reported_without_its_query(scripted):
    """D21: la URL final de una respuesta que vino de otro lado se imprime sin query."""
    scripted["script"] = [_Resp(b"ok", "https://mirror.example/y?signature=deadbeef&timestamp=1")]
    with pytest.raises(FetchError, match="otra URL") as exc:
        urlopen_fetcher(_URL)
    msg = str(exc.value)
    assert "deadbeef" not in msg and "signature" not in msg
    assert "'https://mirror.example/y?<redactado>'" in msg


@pytest.mark.parametrize(
    "url",
    [
        "https://evil.example/x?signature=deadbeef",
        "https://evil.example/x#signature=deadbeef",  # D9: tambien el fragmento
        "https://evil.example/x#frag?signature=deadbeef",
        "http://fapi.binance.com/x#signature=deadbeef",  # el otro rechazo (no es https)
    ],
    ids=["query", "fragmento", "fragmento-y-query", "http-con-fragmento"],
)
def test_url_outside_the_allowlist_is_reported_without_query(scripted, url):
    with pytest.raises(ValueError) as exc:
        urlopen_fetcher(url)
    assert scripted["calls"] == 0
    assert "deadbeef" not in str(exc.value) and "signature" not in str(exc.value)
    assert "/x'" in str(exc.value)  # la URL se muestra cortada en el path


@pytest.mark.parametrize(
    "url",
    [
        "https://key:secret@fapi.binance.com/x",
        "https://key:secret@fapi.binance.com/x?signature=deadbeef",
        "http://key:secret@fapi.binance.com/x",
        "https://key:secret@fapi.binance.com/x y",
    ],
    ids=["allowlist", "con-query", "http", "espacio"],
)
def test_url_rejection_does_not_echo_the_userinfo(scripted, url):
    """A22: el mensaje de rechazo muestra `scheme://host/...` sin `user:pass@`."""
    with pytest.raises(ValueError) as exc:
        urlopen_fetcher(url)
    assert scripted["calls"] == 0
    assert "secret" not in str(exc.value) and "key:" not in str(exc.value)
    assert "://fapi.binance.com/x" in str(exc.value)


# ---------------------------------------------------------------------------
# sync_symbol
# ---------------------------------------------------------------------------


def _row_at(ts_ms: int) -> str:
    """Contenido deterministico por timestamp: dos archivos que cubren el mismo minuto coinciden."""
    k = (ts_ms // 60_000) % 1000
    price = f"{100 + k}.00000000"
    ohlc = ",".join([price] * 4)
    return f"{ts_ms},{ohlc},1.00000000,{ts_ms + 59_999},{price},1,0.50000000,1.00000000,0"


def _serve(routes: dict, ref: DumpRef, minutes: int = 3, *, checksum: bool = True) -> None:
    """Publica `ref` con sus primeros `minutes` minutos."""
    start = date.fromisoformat(ref.period if ref.kind == "daily" else ref.period + "-01")
    t = (start - date(1970, 1, 1)).days * 86_400_000
    data = _zip(ref.filename, [_row_at(t + i * 60_000) for i in range(minutes)])
    routes[ref.url] = data
    routes[ref.checksum_url] = _checksum(data, ref.filename) if checksum else None


def _m(period: str) -> DumpRef:
    return DumpRef("spot", "PAXGUSDT", "klines", "1m", period, "monthly")


def _d(period: str) -> DumpRef:
    return DumpRef("spot", "PAXGUSDT", "klines", "1m", period, "daily")


@pytest.fixture
def market(tmp_path):
    c = open_market_db(tmp_path / "market.db")
    yield c
    c.close()


def _sync(conn, raw, http, *, since=date(2024, 1, 1), until=None, today=date(2024, 3, 3)):
    return sync_symbol(
        conn, venue="spot", symbol="PAXGUSDT", since=since, until=until, raw_dir=raw, http=http, today=today
    )


def _standard_routes() -> dict:
    routes: dict = {}
    for ref in (_m("2024-01"), _m("2024-02"), _d("2024-03-01"), _d("2024-03-02")):
        _serve(routes, ref)
    return routes


def test_sync_ingests_plan_and_logs_each_file(market, tmp_path):
    rep = _sync(market, tmp_path / "raw", FakeHttp(_standard_routes()))
    assert (rep.fetched, rep.skipped_cached, rep.missing_404) == (4, 0, [])
    assert (rep.inserted, rep.skipped_identical) == (12, 0)
    logged = market.execute("SELECT filename, rows, checksum_verified FROM ingest_log ORDER BY id").fetchall()
    assert [tuple(r) for r in logged] == [
        ("PAXGUSDT-1m-2024-01.zip", 3, 1),
        ("PAXGUSDT-1m-2024-02.zip", 3, 1),
        ("PAXGUSDT-1m-2024-03-01.zip", 3, 1),
        ("PAXGUSDT-1m-2024-03-02.zip", 3, 1),
    ]
    assert rep.first_ts_ms == 1_704_067_200_000  # 2024-01-01 00:00


def test_ingest_log_records_row_count_and_edges(market, tmp_path):
    """Auditoria: cuantas velas trajo el archivo y cuales son la primera y la ultima."""
    routes: dict = {}
    _serve(routes, _d("2024-03-01"), minutes=5)
    _sync(market, tmp_path / "raw", FakeHttp(routes), since=date(2024, 3, 1), today=date(2024, 3, 2))
    row = market.execute("SELECT rows, first_ts_ms, last_ts_ms FROM ingest_log").fetchone()
    t = 1_709_251_200_000  # 2024-03-01 00:00
    assert tuple(row) == (5, t, t + 4 * 60_000)


def test_sync_is_idempotent_via_ingest_log(market, tmp_path):
    routes = _standard_routes()
    _sync(market, tmp_path / "raw", FakeHttp(routes))
    http = FakeHttp(routes)
    rep = _sync(market, tmp_path / "raw", http)
    assert http.calls == []
    assert (rep.fetched, rep.skipped_cached, rep.inserted) == (0, 4, 0)


def test_ingested_file_is_skipped_without_disk_or_network(market, tmp_path):
    """Los dumps son inmutables: borrar data/raw no obliga a re-descargar lo ingerido."""
    raw = tmp_path / "raw"
    _sync(market, raw, FakeHttp(_standard_routes()))
    for p in list(raw.rglob("*")):
        if p.is_file():
            p.unlink()
    http = FakeHttp({})
    rep = _sync(market, raw, http)
    assert http.calls == []
    assert rep.skipped_cached == 4


def test_404_before_listing_is_tolerated_and_after_is_reported(market, tmp_path):
    routes: dict = {}
    _serve(routes, _m("2024-02"))  # listado en febrero; enero es 404 normal
    _serve(routes, _d("2024-04-01"))  # marzo no existe ni en mensual ni en diarios
    http = FakeHttp(routes)
    rep = _sync(market, tmp_path / "raw", http, today=date(2024, 4, 2))
    assert rep.missing_404 == ["PAXGUSDT-1m-2024-03.zip"]
    assert not any("2024-01-" in url for url in http.calls)  # sin fallback a diarios antes del listado
    assert sum("2024-03-" in url and url.endswith(".zip.CHECKSUM") for url in http.calls) == 31


@pytest.mark.slow
def test_monthly_404_falls_back_to_daily(market, tmp_path):
    """Un mes que Data Vision solo tiene en diarios no queda como hueco."""
    routes: dict = {}
    _serve(routes, _m("2024-01"))
    for day in range(1, 30):  # febrero 2024 tiene 29 dias; falta el 15
        if day != 15:
            _serve(routes, _d(f"2024-02-{day:02d}"))
    rep = _sync(market, tmp_path / "raw", FakeHttp(routes), today=date(2024, 3, 1))
    assert rep.missing_404 == ["PAXGUSDT-1m-2024-02-15.zip"]
    assert rep.fetched == 1 + 28


def test_daily_404_after_listing_is_reported(market, tmp_path):
    routes = _standard_routes()
    del routes[_d("2024-03-01").url]
    del routes[_d("2024-03-01").checksum_url]
    rep = _sync(market, tmp_path / "raw", FakeHttp(routes))
    assert rep.missing_404 == ["PAXGUSDT-1m-2024-03-01.zip"]


def test_sync_reports_progress_one_line_per_file(market, tmp_path):
    """
    Una linea por archivo procesado, en orden, con su numero dentro del plan de
    la serie (los diarios de un mes llevan el del mes) y que paso con el.
    """
    routes: dict = {}
    _serve(routes, _m("2024-01"))  # diciembre: 404 antes del listado
    _serve(routes, _d("2024-02-01"))  # febrero solo en diarios, y solo el 1
    _serve(routes, _d("2024-03-01"), checksum=False)  # el 2 de marzo, 404 despues del listado
    lines: list[str] = []

    def run() -> None:
        lines.clear()
        sync_symbol(
            market,
            venue="spot",
            symbol="PAXGUSDT",
            since=date(2023, 12, 1),
            until=None,
            raw_dir=tmp_path / "raw",
            http=FakeHttp(routes),
            today=date(2024, 3, 3),
            progress=lines.append,
        )

    run()
    head = "  spot PAXGUSDT"
    new = "nuevo, 3 velas insertadas, 0 identicas"
    feb_missing = [f"{head} [3/5] PAXGUSDT-1m-2024-02-{d:02d}.zip: faltante (404)" for d in range(2, 30)]
    assert lines == [
        f"{head} [1/5] PAXGUSDT-1m-2023-12.zip: no listado todavia (404)",
        f"{head} [2/5] PAXGUSDT-1m-2024-01.zip: {new}",
        f"{head} [3/5] PAXGUSDT-1m-2024-02.zip: faltante (404), se prueban los diarios del mes",
        f"{head} [3/5] PAXGUSDT-1m-2024-02-01.zip: {new}",
        *feb_missing,
        f"{head} [4/5] PAXGUSDT-1m-2024-03-01.zip: {new}, sin .CHECKSUM publicado",
        f"{head} [5/5] PAXGUSDT-1m-2024-03-02.zip: faltante (404)",
    ]
    run()  # segunda corrida: nada nuevo, y el .CHECKSUM que falta se sigue pidiendo
    assert lines[1] == f"{head} [2/5] PAXGUSDT-1m-2024-01.zip: ya ingerido"
    assert lines[-2] == f"{head} [4/5] PAXGUSDT-1m-2024-03-01.zip: ya ingerido, sigue sin .CHECKSUM publicado"
    # El .CHECKSUM se calcula sobre el zip YA publicado, no sobre uno regenerado (H0).
    published = _d("2024-03-01")
    routes[published.checksum_url] = _checksum(routes[published.url], published.filename)
    run()
    assert (
        lines[-2] == f"{head} [4/5] PAXGUSDT-1m-2024-03-01.zip: ya ingerido, .CHECKSUM publicado y coincide"
    )


def test_sync_progress_counts_quarantined_rows(market, tmp_path):
    ref = _d("2024-03-01")
    t = (date(2024, 3, 1) - date(1970, 1, 1)).days * 86_400_000
    bad = _row_at(t + 60_000).split(",")
    bad[2] = "0"  # high = 0: imposible, a cuarentena
    data = _zip(ref.filename, [_row_at(t), ",".join(bad), _row_at(t + 120_000)])
    routes = {ref.url: data, ref.checksum_url: _checksum(data, ref.filename)}
    lines: list[str] = []
    sync_symbol(
        market,
        venue="spot",
        symbol="PAXGUSDT",
        since=date(2024, 3, 1),
        until=None,
        raw_dir=tmp_path / "raw",
        http=FakeHttp(routes),
        today=date(2024, 3, 2),
        progress=lines.append,
    )
    status = "nuevo, 2 velas insertadas, 0 identicas, 1 en cuarentena"
    assert lines == [f"  spot PAXGUSDT [1/1] PAXGUSDT-1m-2024-03-01.zip: {status}"]


def test_daily_then_monthly_same_month_is_consistent(market, tmp_path):
    """El mensual que reemplaza a los diarios coincide con ellos: nada de conflictos."""
    routes: dict = {}
    for day in (1, 2, 3):
        _serve(routes, _d(f"2024-03-{day:02d}"), minutes=3)
    _sync(market, tmp_path / "raw", FakeHttp(routes), since=date(2024, 3, 1), today=date(2024, 3, 4))
    # un mes despues, el mensual de marzo cubre los primeros minutos del 1 (ya ingeridos)
    _serve(routes, _m("2024-03"), minutes=5)
    rep = _sync(market, tmp_path / "raw", FakeHttp(routes), since=date(2024, 3, 1), today=date(2024, 4, 1))
    assert (rep.fetched, rep.inserted, rep.skipped_identical) == (1, 2, 3)


def test_crash_between_batches_and_log_recovers(market, tmp_path, monkeypatch):
    """
    Una fila en ingest_log significa "archivo completo". Si el proceso cae
    despues de los lotes y antes del log, la corrida siguiente re-ingiere el
    archivo sin escribir nada nuevo y escribe el log.
    """
    routes: dict = {}
    _serve(routes, _d("2024-03-01"), minutes=5)
    real = dl._log_ingest

    def crash(*args, **kwargs):
        raise RuntimeError("caida simulada")

    monkeypatch.setattr(dl, "_log_ingest", crash)
    with pytest.raises(RuntimeError, match="caida simulada"):
        _sync(market, tmp_path / "raw", FakeHttp(routes), since=date(2024, 3, 1), today=date(2024, 3, 2))
    assert market.execute("SELECT count(*) FROM ingest_log").fetchone()[0] == 0
    assert market.execute("SELECT count(*) FROM candles").fetchone()[0] == 5

    monkeypatch.setattr(dl, "_log_ingest", real)
    rep = _sync(market, tmp_path / "raw", FakeHttp(routes), since=date(2024, 3, 1), today=date(2024, 3, 2))
    assert (rep.inserted, rep.skipped_identical) == (0, 5)
    assert market.execute("SELECT count(*) FROM ingest_log").fetchone()[0] == 1


def test_unverified_file_is_logged_as_such(market, tmp_path):
    routes: dict = {}
    _serve(routes, _d("2024-03-01"), checksum=False)
    _sync(market, tmp_path / "raw", FakeHttp(routes), since=date(2024, 3, 1), today=date(2024, 3, 2))
    assert market.execute("SELECT checksum_verified FROM ingest_log").fetchone()[0] == 0


def test_unverified_file_is_reported_in_every_run_until_checksum_appears(market, tmp_path):
    """B1: un archivo sin .CHECKSUM publicado no se saltea en silencio en la corrida siguiente."""
    ref = _d("2024-03-01")
    routes: dict = {}
    _serve(routes, ref, checksum=False)
    kw = {"since": date(2024, 3, 1), "today": date(2024, 3, 2)}
    rep = _sync(market, tmp_path / "raw", FakeHttp(routes), **kw)
    assert (rep.unverified, rep.reverified) == ([ref.filename], [])
    http = FakeHttp(routes)
    rep = _sync(market, tmp_path / "raw", http, **kw)
    assert (rep.unverified, rep.reverified) == ([ref.filename], [])
    assert http.calls == [ref.checksum_url]  # solo el .CHECKSUM: el zip ya esta ingerido
    assert dl.count_unverified(market) == 1


def test_checksum_published_later_reverifies_against_the_kept_zip(market, tmp_path):
    """B1: aparece el .CHECKSUM; se verifica el zip en disco y se actualiza ingest_log, sin re-ingerir."""
    ref = _d("2024-03-01")
    raw = tmp_path / "raw"
    routes: dict = {}
    _serve(routes, ref, checksum=False)
    kw = {"since": date(2024, 3, 1), "today": date(2024, 3, 2)}
    _sync(market, raw, FakeHttp(routes), **kw)
    routes[ref.checksum_url] = _checksum(routes[ref.url], ref.filename)
    http = FakeHttp(routes)
    rep = _sync(market, raw, http, **kw)
    assert (rep.unverified, rep.reverified) == ([], [ref.filename])
    assert (rep.fetched, rep.inserted, rep.skipped_identical) == (0, 0, 0)  # no re-ingiere
    assert http.calls == [ref.checksum_url]
    assert market.execute("SELECT checksum_verified FROM ingest_log").fetchone()[0] == 1
    assert dl.count_unverified(market) == 0
    chk = dump_path(ref, raw).with_name(ref.filename + ".CHECKSUM")
    assert chk.read_bytes() == routes[ref.checksum_url]
    http = FakeHttp(routes)
    assert _sync(market, raw, http, **kw).reverified == []
    assert http.calls == []  # verificado: ni disco ni red


def test_reverification_marks_only_the_file_whose_checksum_appeared(market, tmp_path):
    """
    R7: dos diarios de una serie ingeridos sin `.CHECKSUM`; se publica el de uno
    solo. El otro sigue sin verificar (nadie comparo nada) y se sigue listando.
    La misma serie en el perpetuo tiene los mismos nombres de archivo y los
    mismos bytes (mismo sha256): tampoco se marca, el `WHERE` lleva la venue.
    """
    raw = tmp_path / "raw"
    days = ("2024-03-01", "2024-03-02")
    spot = [_d(day) for day in days]
    perp = [DumpRef("usdm_perp", "PAXGUSDT", "klines", "1m", day, "daily") for day in days]
    assert [r.filename for r in spot] == [r.filename for r in perp]
    routes: dict = {}
    for ref in (*spot, *perp):
        _serve(routes, ref, checksum=False)
    assert routes[spot[0].url] == routes[perp[0].url]

    def sync(venue: str, http: FakeHttp):
        return sync_symbol(
            market,
            venue=venue,
            symbol="PAXGUSDT",
            since=date(2024, 3, 1),
            until=None,
            raw_dir=raw,
            http=http,
            today=date(2024, 3, 3),
        )

    def marks() -> list[tuple]:
        rows = market.execute(
            "SELECT venue, filename, checksum_verified FROM ingest_log ORDER BY venue, filename"
        )
        return [tuple(r) for r in rows]

    names = [r.filename for r in spot]
    for venue in ("spot", "usdm_perp"):
        assert sync(venue, FakeHttp(routes)).unverified == names
    assert dl.count_unverified(market) == 4

    routes[spot[0].checksum_url] = _checksum(routes[spot[0].url], spot[0].filename)
    rep = sync("spot", FakeHttp(routes))
    assert (rep.reverified, rep.unverified) == ([names[0]], [names[1]])
    assert marks() == [
        ("spot", names[0], 1),
        ("spot", names[1], 0),
        ("usdm_perp", names[0], 0),
        ("usdm_perp", names[1], 0),
    ]
    assert dl.count_unverified(market) == 3

    # La corrida siguiente sigue pidiendo el .CHECKSUM del otro, y solo ese.
    http = FakeHttp(routes)
    rep = sync("spot", http)
    assert (rep.reverified, rep.unverified) == ([], [names[1]])
    assert http.calls == [spot[1].checksum_url]
    http = FakeHttp(routes)
    assert sync("usdm_perp", http).unverified == names
    assert http.calls == [perp[0].checksum_url, perp[1].checksum_url]
    assert dl.count_unverified(market) == 3


def test_reverification_mismatch_fails_loud_and_keeps_the_mark(market, tmp_path):
    ref = _d("2024-03-01")
    routes: dict = {}
    _serve(routes, ref, checksum=False)
    kw = {"since": date(2024, 3, 1), "today": date(2024, 3, 2)}
    _sync(market, tmp_path / "raw", FakeHttp(routes), **kw)
    routes[ref.checksum_url] = _checksum(routes[ref.url] + b"x", ref.filename)
    with pytest.raises(ChecksumMismatch, match="no son las publicadas"):
        _sync(market, tmp_path / "raw", FakeHttp(routes), **kw)
    assert market.execute("SELECT checksum_verified FROM ingest_log").fetchone()[0] == 0


def test_reverification_rejects_a_zip_on_disk_that_changed(market, tmp_path):
    ref = _d("2024-03-01")
    raw = tmp_path / "raw"
    routes: dict = {}
    _serve(routes, ref, checksum=False)
    kw = {"since": date(2024, 3, 1), "today": date(2024, 3, 2)}
    _sync(market, raw, FakeHttp(routes), **kw)
    dump_path(ref, raw).write_bytes(b"otro contenido")
    routes[ref.checksum_url] = _checksum(routes[ref.url], ref.filename)
    with pytest.raises(ChecksumMismatch, match="en disco"):
        _sync(market, raw, FakeHttp(routes), **kw)
    assert market.execute("SELECT checksum_verified FROM ingest_log").fetchone()[0] == 0


def test_until_is_capped_at_today(market, tmp_path):
    routes = _standard_routes()
    http = FakeHttp(routes)
    _sync(market, tmp_path / "raw", http, until=date(2030, 1, 1))
    assert not any("2024-03-03" in url for url in http.calls)
    http = FakeHttp(routes)
    rep = _sync(market, tmp_path / "raw2", http, until=date(2024, 2, 1))
    assert rep.skipped_cached == 1  # solo enero, ya ingerido
    assert http.calls == []


# ---------------------------------------------------------------------------
# today en UTC
# ---------------------------------------------------------------------------


def test_today_is_utc_even_late_at_night_in_buenos_aires():
    """23:30 en UTC-3 ya es el dia siguiente en UTC: el diario de 'hoy local' cerro."""

    def clock():
        return datetime(2024, 3, 14, 23, 30, tzinfo=timezone(timedelta(hours=-3)))

    today = utc_today(clock)
    assert today == date(2024, 3, 15)
    refs = plan_dumps("spot", "BTCUSDT", date(2024, 3, 1), today)
    assert refs[-1].period == "2024-03-14"


def test_utc_today_rejects_naive_clock():
    with pytest.raises(ValueError, match="zona"):
        utc_today(lambda: datetime(2024, 3, 14, 23, 30))


# ---------------------------------------------------------------------------
# sync_universe
# ---------------------------------------------------------------------------


def _day_ref(symbol: str, day: str) -> DumpRef:
    return DumpRef("spot", symbol, "klines", "1m", day, "daily")


def _universe(*symbols: str) -> list[UniverseEntry]:
    return [UniverseEntry(venue="spot", symbol=s, since=date(2024, 3, 1)) for s in symbols]


def _sync_universe(conn, raw, http, symbols, today=date(2024, 3, 3)):
    return sync_universe(conn, _universe(*symbols), raw_dir=raw, http=http, today=today)


def _corrupt(routes: dict, ref: DumpRef) -> None:
    routes[ref.url] = routes[ref.url][:-10]


def test_series_failure_does_not_stop_the_universe(market, tmp_path):
    routes: dict = {}
    for sym in ("BTCUSDT", "ETHUSDT"):
        for day in ("2024-03-01", "2024-03-02"):
            _serve(routes, _day_ref(sym, day))
    _corrupt(routes, _day_ref("BTCUSDT", "2024-03-01"))
    result = _sync_universe(market, tmp_path / "raw", FakeHttp(routes), ["BTCUSDT", "ETHUSDT"])
    assert [r.symbol for r in result.reports] == ["ETHUSDT"]
    assert len(result.failures) == 1
    f = result.failures[0]
    assert (f.where, f.symbol, f.error_type) == ("spot", "BTCUSDT", "ChecksumMismatch")
    assert "BTCUSDT-1m-2024-03-01.zip" in f.message


def test_unverified_html_instead_of_zip_isolates_the_series_and_is_not_cached(market, tmp_path):
    """
    A6: .CHECKSUM en 404 y una pagina HTML con 200 en lugar del zip. Antes:
    BadZipFile cortaba todo el sync y el archivo quedaba en disco para siempre.
    """
    routes: dict = {}
    for sym in ("BTCUSDT", "ETHUSDT"):
        for day in ("2024-03-01", "2024-03-02"):
            _serve(routes, _day_ref(sym, day))
    bad = _day_ref("BTCUSDT", "2024-03-01")
    routes[bad.checksum_url] = None
    routes[bad.url] = b"<html>502 Bad Gateway</html>"
    raw = tmp_path / "raw"
    result = _sync_universe(market, raw, FakeHttp(routes), ["BTCUSDT", "ETHUSDT"])
    assert [r.symbol for r in result.reports] == ["ETHUSDT"]
    assert [(f.symbol, f.error_type) for f in result.failures] == [("BTCUSDT", "DumpFormatError")]
    assert not dump_path(bad, raw).exists()
    _serve(routes, bad, checksum=False)  # en la corrida siguiente llega bien
    http = FakeHttp(routes)
    result = _sync_universe(market, raw, http, ["BTCUSDT", "ETHUSDT"])
    assert result.failures == [] and bad.url in http.calls


def test_unverified_zip_that_does_not_parse_is_removed(market, tmp_path):
    """A6: zip integro pero con un CSV que no parsea: sin .CHECKSUM no queda en disco."""
    ref = _d("2024-03-01")
    routes: dict = {}
    data = _zip(ref.filename, ["1709251200000,1,2"])  # 3 columnas
    routes[ref.url], routes[ref.checksum_url] = data, None
    raw = tmp_path / "raw"
    with pytest.raises(DumpFormatError):
        _sync(market, raw, FakeHttp(routes), since=date(2024, 3, 1), today=date(2024, 3, 2))
    assert not dump_path(ref, raw).exists()


def test_conflict_is_a_series_failure_naming_the_file(market, tmp_path):
    routes: dict = {}
    ref = _day_ref("BTCUSDT", "2024-03-01")
    _serve(routes, ref)
    _sync_universe(market, tmp_path / "raw", FakeHttp(routes), ["BTCUSDT"], today=date(2024, 3, 2))
    # otro archivo (el mensual) con el mismo minuto y distinto contenido
    monthly = DumpRef("spot", "BTCUSDT", "klines", "1m", "2024-03", "monthly")
    data = _zip(monthly.filename, [_row_at(1_709_251_200_000).replace("1.00000000", "2.00000000", 1)])
    routes[monthly.url], routes[monthly.checksum_url] = data, _checksum(data, monthly.filename)
    result = _sync_universe(market, tmp_path / "raw", FakeHttp(routes), ["BTCUSDT"], today=date(2024, 4, 1))
    (f,) = result.failures
    assert f.error_type == "CandleConflict"
    assert f.message.startswith("BTCUSDT-1m-2024-03.zip:")


def test_unexpected_error_propagates_and_stops_the_run(market, tmp_path, monkeypatch):
    """Solo los errores de datos o de red de una serie se aislan; un bug corta todo."""
    routes: dict = {}
    for sym in ("BTCUSDT", "ETHUSDT", "SOLUSDT"):
        _serve(routes, _day_ref(sym, "2024-03-01"))
    real = dl.parse_klines

    def buggy(path):
        if "ETHUSDT" in path.name:
            raise TypeError("bug simulado")
        return real(path)

    monkeypatch.setattr(dl, "parse_klines", buggy)
    http = FakeHttp(routes)
    with pytest.raises(TypeError, match="bug simulado"):
        _sync_universe(
            market, tmp_path / "raw", http, ["BTCUSDT", "ETHUSDT", "SOLUSDT"], today=date(2024, 3, 2)
        )
    assert not any("SOLUSDT" in url for url in http.calls)


def test_cut_mid_symbol_keeps_what_was_ingested(market, tmp_path):
    """
    Si falla el segundo archivo, el primero queda en candles y en ingest_log,
    y la corrida siguiente con un fetcher sano solo pide el segundo.
    """
    routes: dict = {}
    first, second = _day_ref("BTCUSDT", "2024-03-01"), _day_ref("BTCUSDT", "2024-03-02")
    _serve(routes, first)
    _serve(routes, second)
    good_second = routes[second.url]
    _corrupt(routes, second)
    result = _sync_universe(market, tmp_path / "raw", FakeHttp(routes), ["BTCUSDT"])
    assert [f.error_type for f in result.failures] == ["ChecksumMismatch"]
    assert market.execute("SELECT filename FROM ingest_log").fetchall()[0][0] == first.filename
    assert market.execute("SELECT count(*) FROM candles").fetchone()[0] == 3

    routes[second.url] = good_second
    http = FakeHttp(routes)
    result = _sync_universe(market, tmp_path / "raw", http, ["BTCUSDT"])
    assert result.failures == []
    assert http.calls == [second.checksum_url, second.url]
    assert market.execute("SELECT count(*) FROM candles").fetchone()[0] == 6


# ---------------------------------------------------------------------------
# aggTrades de PAXG: solo mensuales, solo a disco
# ---------------------------------------------------------------------------


def _agg(period: str) -> DumpRef:
    return DumpRef("spot", "PAXGUSDT", "aggTrades", None, period, "monthly")


def _serve_agg(routes: dict, period: str, *, checksum: bool = True) -> None:
    ref = _agg(period)
    t = (date.fromisoformat(period + "-01") - date(1970, 1, 1)).days * 86_400_000
    data = _zip(ref.filename, [f"{i},2010.5,1.0,{i},{i},{t + i * 1000},false,true" for i in range(3)])
    routes[ref.url] = data
    routes[ref.checksum_url] = _checksum(data, ref.filename) if checksum else None


def _fetch_agg(raw, http, *, since=date(2024, 1, 1), until=None, today=date(2024, 5, 10)):
    return fetch_agg_trades(
        venue="spot", symbol="PAXGUSDT", since=since, until=until, raw_dir=raw, http=http, today=today
    )


def test_agg_trades_plan_is_complete_months_only():
    """Ni diarios ni meses parciales: un diario y el mensual del mismo mes se superponen."""
    plan = plan_agg_trades("spot", "PAXGUSDT", date(2024, 1, 15), date(2024, 4, 10))
    assert plan == [_agg("2024-02"), _agg("2024-03")]
    assert plan_agg_trades("spot", "PAXGUSDT", date(2024, 1, 1), date(2024, 3, 1)) == [
        _agg("2024-01"),
        _agg("2024-02"),
    ]
    assert plan_agg_trades("spot", "PAXGUSDT", date(2024, 3, 1), date(2024, 3, 31)) == []
    with pytest.raises(ValueError):
        plan_agg_trades("spot", "PAXGUSDT", date(2024, 3, 2), date(2024, 3, 1))


def test_agg_trades_never_requests_the_month_in_progress(tmp_path):
    """Con hoy = 10 de mayo, mayo no se pide (ni su mensual ni sus diarios)."""
    routes: dict = {}
    for p in ("2024-01", "2024-02", "2024-03", "2024-04"):
        _serve_agg(routes, p)
    http = FakeHttp(routes)
    rep = _fetch_agg(tmp_path / "raw", http)
    assert rep.downloaded == [_agg(p).filename for p in ("2024-01", "2024-02", "2024-03", "2024-04")]
    assert not any("2024-05" in url or "/daily/" in url for url in http.calls)
    # until exclusivo y anterior a hoy: corta antes.
    http = FakeHttp(routes)
    rep = _fetch_agg(tmp_path / "raw2", http, until=date(2024, 3, 1))
    assert rep.downloaded == [_agg("2024-01").filename, _agg("2024-02").filename]


def test_agg_trades_verified_on_disk_and_idempotent(tmp_path):
    routes: dict = {}
    _serve_agg(routes, "2024-01")
    _serve_agg(routes, "2024-02")
    raw = tmp_path / "raw"
    rep = _fetch_agg(raw, FakeHttp(routes), today=date(2024, 3, 1))
    assert rep.downloaded == [_agg("2024-01").filename, _agg("2024-02").filename]
    assert (rep.cached, rep.unverified, rep.missing_404, rep.not_listed) == (0, [], [], 0)
    for p in ("2024-01", "2024-02"):
        path = dump_path(_agg(p), raw)
        assert path.read_bytes() == routes[_agg(p).url]
        assert path.with_name(path.name + ".CHECKSUM").read_bytes() == routes[_agg(p).checksum_url]
        assert len(parse_agg_trades(path)) == 3

    http = FakeHttp(routes)
    rep = _fetch_agg(raw, http, today=date(2024, 3, 1))
    assert http.calls == []
    assert (rep.downloaded, rep.cached) == ([], 2)


def test_agg_trades_404_before_listing_is_normal_and_after_is_missing(tmp_path):
    routes: dict = {}
    _serve_agg(routes, "2024-02")
    _serve_agg(routes, "2024-04")
    rep = _fetch_agg(tmp_path / "raw", FakeHttp(routes))  # enero y marzo en 404
    assert rep.not_listed == 1
    assert rep.missing_404 == [_agg("2024-03").filename]
    assert rep.downloaded == [_agg("2024-02").filename, _agg("2024-04").filename]
    assert not dump_path(_agg("2024-03"), tmp_path / "raw").exists()


def test_agg_trades_bad_checksum_raises_and_leaves_no_zip(tmp_path):
    """Los meses anteriores quedan; el malo no se escribe; la corrida siguiente pide solo ese."""
    routes: dict = {}
    _serve_agg(routes, "2024-01")
    _serve_agg(routes, "2024-02")
    good = routes[_agg("2024-02").url]
    routes[_agg("2024-02").url] = good + b"x"
    raw = tmp_path / "raw"
    with pytest.raises(ChecksumMismatch):
        _fetch_agg(raw, FakeHttp(routes), today=date(2024, 3, 1))
    assert dump_path(_agg("2024-01"), raw).exists()
    assert not dump_path(_agg("2024-02"), raw).exists()
    assert sorted(p.name for p in dump_path(_agg("2024-02"), raw).parent.iterdir()) == [
        _agg("2024-01").filename,
        _agg("2024-01").filename + ".CHECKSUM",
    ]

    routes[_agg("2024-02").url] = good
    http = FakeHttp(routes)
    rep = _fetch_agg(raw, http, today=date(2024, 3, 1))
    assert http.calls == [_agg("2024-02").checksum_url, _agg("2024-02").url]
    assert (rep.downloaded, rep.cached) == ([_agg("2024-02").filename], 1)


def test_agg_trades_network_error_propagates_and_never_degrades(tmp_path):
    """Un error de red al pedir el .CHECKSUM no es un 404: no se baja el zip sin verificar."""
    routes: dict = {}
    _serve_agg(routes, "2024-01")
    routes[_agg("2024-01").checksum_url] = FetchError("red caida")
    http = FakeHttp(routes)
    with pytest.raises(FetchError, match="red caida"):
        _fetch_agg(tmp_path / "raw", http, today=date(2024, 2, 1))
    assert http.calls == [_agg("2024-01").checksum_url]
    assert _leftovers(tmp_path) == []


def test_agg_trades_without_published_checksum_is_listed_unverified(tmp_path):
    routes: dict = {}
    _serve_agg(routes, "2024-01", checksum=False)
    raw = tmp_path / "raw"
    rep = _fetch_agg(raw, FakeHttp(routes), today=date(2024, 2, 1))
    assert rep.unverified == [_agg("2024-01").filename]
    assert rep.downloaded == [_agg("2024-01").filename]
    # En disco y sin .CHECKSUM: se vuelve a preguntar por el .CHECKSUM, no por el zip.
    http = FakeHttp(routes)
    rep = _fetch_agg(raw, http, today=date(2024, 2, 1))
    assert http.calls == [_agg("2024-01").checksum_url]
    assert (rep.downloaded, rep.cached, rep.unverified) == ([], 1, [_agg("2024-01").filename])


# ---------------------------------------------------------------------------
# Paso 2c: `complete_months` completa un mensual incompleto con los diarios
# ---------------------------------------------------------------------------

_JAN = date(2024, 1, 1)
_PER_DAY = 2  # velas por dia "presente" en el mensual realista


def _day_start_ms(day: date) -> int:
    return (day - date(1970, 1, 1)).days * 86_400_000


def _serve_month(
    routes: dict, period: str = "2024-01", *, absent: tuple[int, ...] = (), at_close: tuple[int, ...] = ()
) -> DumpRef:
    """
    Mensual realista: `_PER_DAY` velas a medianoche en cada dia del mes, SALVO
    los de `absent`, que no traen ninguna (el dump incompleto de Data Vision), y
    los de `at_close`, que traen solo la vela de las 23:59 (un hueco parcial, no
    un dia entero). El `_serve` de siempre da 3 velas del dia 1 y nada mas.
    """
    ref = _m(period)
    first = date.fromisoformat(period + "-01")
    lines: list[str] = []
    for n in range(1, calendar.monthrange(first.year, first.month)[1] + 1):
        t = _day_start_ms(first.replace(day=n))
        if n in absent:
            continue
        if n in at_close:
            lines.append(_row_at(t + 1439 * 60_000))
        else:
            lines.extend(_row_at(t + i * 60_000) for i in range(_PER_DAY))
    data = _zip(ref.filename, lines)
    routes[ref.url], routes[ref.checksum_url] = data, _checksum(data, ref.filename)
    return ref


def _sync_c(conn, raw, http, *, complete_months=True, today=date(2024, 2, 1), progress=None):
    """Enero de 2024 (un solo mensual en el plan), con la reparacion encendida salvo que se apague."""
    return sync_symbol(
        conn,
        venue="spot",
        symbol="PAXGUSDT",
        since=_JAN,
        until=None,
        raw_dir=raw,
        http=http,
        today=today,
        progress=progress,
        complete_months=complete_months,
    )


def _january_days(conn) -> set[date]:
    return days_with_candles(conn, "spot", "PAXGUSDT", _JAN, date(2024, 2, 1))


def _gap_routes(absent: tuple[int, ...] = (5, 6, 7), served: tuple[int, ...] | None = None) -> dict:
    """Enero sin los dias `absent` y, de ellos, los diarios `served` publicados (todos por defecto)."""
    routes: dict = {}
    _serve_month(routes, absent=absent)
    for n in absent if served is None else served:
        _serve(routes, _d(f"2024-01-{n:02d}"))
    return routes


def test_complete_months_fills_the_whole_days_a_monthly_lacks(market, tmp_path):
    lines: list[str] = []
    rep = _sync_c(market, tmp_path / "raw", FakeHttp(_gap_routes()), progress=lines.append)
    names = [f"PAXGUSDT-1m-2024-01-0{n}.zip" for n in (5, 6, 7)]
    assert rep.completed_days == names
    assert rep.missing_404 == []
    assert (rep.fetched, rep.skipped_cached) == (4, 0)
    assert rep.inserted == 28 * _PER_DAY + 3 * 3  # el mensual con 28 dias, mas 3 velas por diario
    assert _january_days(market) == {_JAN.replace(day=n) for n in range(1, 32)}
    logged = [r[0] for r in market.execute("SELECT filename FROM ingest_log ORDER BY id")]
    assert logged == ["PAXGUSDT-1m-2024-01.zip", *names]
    # los diarios de completado llevan el numero del mes en el progreso y el estado de siempre
    head = "  spot PAXGUSDT [1/1]"
    assert lines[1] == f"{head} {names[0]}: nuevo, 3 velas insertadas, 0 identicas"


def test_complete_months_second_run_asks_for_nothing_and_names_nothing(market, tmp_path):
    routes = _gap_routes()
    _sync_c(market, tmp_path / "raw", FakeHttp(routes))
    http = FakeHttp(routes)
    rep = _sync_c(market, tmp_path / "raw", http)
    assert http.calls == []
    assert (rep.completed_days, rep.missing_404) == ([], [])
    assert (rep.fetched, rep.inserted, rep.skipped_cached) == (0, 0, 1)


def test_complete_months_a_daily_in_404_stays_missing_and_is_asked_again(market, tmp_path):
    routes = _gap_routes(served=(5, 7))  # el 6 no existe como diario
    rep = _sync_c(market, tmp_path / "raw", FakeHttp(routes))
    assert rep.missing_404 == ["PAXGUSDT-1m-2024-01-06.zip"]
    assert rep.completed_days == ["PAXGUSDT-1m-2024-01-05.zip", "PAXGUSDT-1m-2024-01-07.zip"]
    assert date(2024, 1, 6) not in _january_days(market)
    assert {date(2024, 1, 5), date(2024, 1, 7)} <= _january_days(market)
    # corrida siguiente: solo se vuelve a intentar el que dio 404
    http = FakeHttp(routes)
    rep = _sync_c(market, tmp_path / "raw", http)
    six = _d("2024-01-06")
    assert http.calls == [six.checksum_url, six.url]
    assert (rep.missing_404, rep.completed_days) == (["PAXGUSDT-1m-2024-01-06.zip"], [])
    # ... y cuando aparece, se completa
    _serve(routes, six)
    rep = _sync_c(market, tmp_path / "raw", FakeHttp(routes))
    assert (rep.missing_404, rep.completed_days) == ([], ["PAXGUSDT-1m-2024-01-06.zip"])
    assert date(2024, 1, 6) in _january_days(market)


def test_complete_months_an_ingested_daily_is_not_asked_nor_named_again_even_if_its_day_stays_empty(
    market, tmp_path
):
    """Un diario vacio queda en ingest_log: su dia sigue sin velas, pero no es nuevo ni se vuelve a pedir."""
    routes = _gap_routes(absent=(5,), served=())
    ref = _d("2024-01-05")
    data = _zip(ref.filename, [])
    routes[ref.url], routes[ref.checksum_url] = data, _checksum(data, ref.filename)
    rep = _sync_c(market, tmp_path / "raw", FakeHttp(routes))
    assert (rep.completed_days, rep.missing_404) == ([ref.filename], [])
    assert date(2024, 1, 5) not in _january_days(market)
    http = FakeHttp(routes)
    rep = _sync_c(market, tmp_path / "raw", http)
    assert http.calls == []
    assert (rep.completed_days, rep.missing_404, rep.fetched) == ([], [], 0)


def test_complete_months_never_asks_for_a_day_that_has_some_candle(market, tmp_path):
    """Un hueco parcial (las paradas del spot) no pide nada: el diario traeria el mismo hueco."""
    routes: dict = {}
    _serve_month(routes, at_close=(5,))  # el 5 solo con la vela de las 23:59; el resto, con la de medianoche
    for n in (5, 6):  # si se pidieran, estarian disponibles
        _serve(routes, _d(f"2024-01-{n:02d}"))
    http = FakeHttp(routes)
    rep = _sync_c(market, tmp_path / "raw", http)
    assert http.calls == [_m("2024-01").checksum_url, _m("2024-01").url]
    assert (rep.completed_days, rep.missing_404, rep.fetched) == ([], [], 1)


def test_complete_months_off_by_default_leaves_the_gap_and_asks_for_nothing_extra(market, tmp_path):
    routes = _gap_routes()  # los tres diarios existen
    http = FakeHttp(routes)
    rep = _sync(market, tmp_path / "raw", http, since=_JAN, today=date(2024, 2, 1))  # sin complete_months
    assert http.calls == [_m("2024-01").checksum_url, _m("2024-01").url]
    assert (rep.completed_days, rep.missing_404, rep.fetched) == ([], [], 1)
    assert {date(2024, 1, n) for n in (5, 6, 7)}.isdisjoint(_january_days(market))


def test_complete_months_bad_checksum_on_a_daily_is_the_usual_error_and_is_not_ingested(market, tmp_path):
    routes = _gap_routes()
    bad = _d("2024-01-06")
    _corrupt(routes, bad)
    raw = tmp_path / "raw"
    with pytest.raises(ChecksumMismatch, match="2024-01-06"):
        _sync_c(market, raw, FakeHttp(routes))
    assert not dump_path(bad, raw).exists()
    logged = {r[0] for r in market.execute("SELECT filename FROM ingest_log")}
    assert bad.filename not in logged
    assert date(2024, 1, 6) not in _january_days(market)
    assert "PAXGUSDT-1m-2024-01-05.zip" in logged  # lo anterior queda, como en cualquier corte a mitad


def test_complete_months_a_daily_that_clashes_with_a_stored_candle_is_a_conflict(market, tmp_path):
    routes = _gap_routes(absent=(5,))
    ref = _d("2024-01-05")
    t5, t6 = _day_start_ms(date(2024, 1, 5)), _day_start_ms(date(2024, 1, 6))
    clash = _row_at(t6).replace("1.00000000", "2.00000000", 1)  # la vela del 6 que el mensual ya trajo
    data = _zip(ref.filename, [_row_at(t5), clash])
    routes[ref.url], routes[ref.checksum_url] = data, _checksum(data, ref.filename)
    with pytest.raises(CandleConflict, match="PAXGUSDT-1m-2024-01-05.zip"):
        _sync_c(market, tmp_path / "raw", FakeHttp(routes))
    assert [r[0] for r in market.execute("SELECT filename FROM ingest_log")] == ["PAXGUSDT-1m-2024-01.zip"]
    assert market.execute("SELECT count(*) FROM candles").fetchone()[0] == 30 * _PER_DAY  # solo el mensual


@pytest.mark.parametrize("complete", [True, False])
def test_sync_universe_passes_complete_months_down(market, tmp_path, complete):
    result = sync_universe(
        market,
        [UniverseEntry(venue="spot", symbol="PAXGUSDT", since=_JAN)],
        raw_dir=tmp_path / "raw",
        http=FakeHttp(_gap_routes()),
        today=date(2024, 2, 1),
        complete_months=complete,
    )
    (rep,) = result.reports
    assert len(rep.completed_days) == (3 if complete else 0)


def test_sync_universe_does_not_complete_by_default(market, tmp_path):
    result = sync_universe(
        market,
        [UniverseEntry(venue="spot", symbol="PAXGUSDT", since=_JAN)],
        raw_dir=tmp_path / "raw",
        http=FakeHttp(_gap_routes()),
        today=date(2024, 2, 1),
    )
    assert result.reports[0].completed_days == []
    assert date(2024, 1, 5) not in _january_days(market)
