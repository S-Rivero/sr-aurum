"""
Descarga desde Data Vision con checksum y parseo de dumps. Sin red: todo pasa
por un Fetcher falso, y `urlopen_fetcher` se prueba con `urlopen` reemplazado.
"""

from __future__ import annotations

import hashlib
import io
import urllib.error
import zipfile
from datetime import date
from pathlib import Path

import pytest

import sr_aurum.data.download as dl
from sr_aurum.data.candles import SCALE
from sr_aurum.data.download import (
    ChecksumMismatch,
    DumpFormatError,
    DumpRef,
    FetchError,
    dump_path,
    fetch_dump,
    parse_agg_trades,
    parse_klines,
    plan_dumps,
    urlopen_fetcher,
)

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


def _zip(name: str, lines: list[str]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr(name.removesuffix(".zip") + ".csv", "\n".join(lines) + "\n")
    return buf.getvalue()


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
        ("spot", "BTCUSDT", "aggTrades", "1m", "2024-03", "monthly"),
        ("spot", "BTCUSDT", "klines", "1m", "2024-03-01", "monthly"),
        ("spot", "BTCUSDT", "klines", "1m", "2024-03", "daily"),
    ],
)
def test_dump_ref_rejects_inconsistent_fields(args):
    with pytest.raises(ValueError):
        DumpRef(*args)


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
    candles = parse_klines(_write_zip(tmp_path, lines))
    assert [c.ts_ms for c in candles] == [_T0, _T0 + 60_000, _T0 + 120_000]
    c = candles[0]
    assert (c.open, c.close, c.trades) == (7_307_240_000_000, 7_303_979_000_000, 2458)
    assert c.quote_volume == 309_091_775_517_840


def test_parse_microseconds_spot_2025(tmp_path):
    """Spot desde 2025: timestamps en µs. Deteccion por magnitud y division exacta."""
    candles = parse_klines(_write_zip(tmp_path, [_kline_row(i, us=True) for i in range(2)]))
    assert [c.ts_ms for c in candles] == [_T0, _T0 + 60_000]


def test_parse_rejects_non_multiple_of_1000_microseconds(tmp_path):
    row = _kline_row(0, us=True).split(",")
    row[0] = str(int(row[0]) + 1)
    with pytest.raises(DumpFormatError, match="multiplo de 1000"):
        parse_klines(_write_zip(tmp_path, [",".join(row)]))


def test_parse_rejects_other_interval(tmp_path):
    """Un dump de 1h tiene timestamps en la grilla de 1m: lo ve close_time, no la grilla."""
    with pytest.raises(DumpFormatError, match="vela de 1m"):
        parse_klines(_write_zip(tmp_path, [_kline_row(0, span_ms=3_599_999)]))


def test_parse_error_names_file_row_and_column(tmp_path):
    bad = _kline_row(1).replace("73039.79000000", "73039.790000001", 1)
    with pytest.raises(DumpFormatError, match=r"BTCUSDT-1m-2024-03-14\.zip fila 2: close"):
        parse_klines(_write_zip(tmp_path, [_kline_row(0), bad]))


def test_parse_rejects_wrong_column_count_and_ohlc(tmp_path):
    with pytest.raises(DumpFormatError, match="columnas"):
        parse_klines(_write_zip(tmp_path, [_kline_row(0) + ",extra"]))
    incoherent = _kline_row(0).replace("73072.41000000", "1.00000000", 1)  # high < open
    with pytest.raises(DumpFormatError, match="OHLC"):
        parse_klines(_write_zip(tmp_path, [incoherent]))


def test_parse_rejects_zip_with_several_files(tmp_path):
    p = tmp_path / "x.zip"
    with zipfile.ZipFile(p, "w") as zf:
        zf.writestr("a.csv", _kline_row(0))
        zf.writestr("b.csv", _kline_row(1))
    with pytest.raises(DumpFormatError, match="un solo CSV"):
        parse_klines(p)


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
    assert df["ts_ms"].tolist() == [_T0, _T0 + 5]
    assert df["price"].tolist() == [215_010_000_000, 215_020_000_000]
    assert df["qty"].tolist() == [SCALE // 2, SCALE // 4]
    assert df["is_buyer_maker"].tolist() == [True, False]
    fut = _write_zip(tmp_path, [f"1,100.5,2,1,1,{_T0},false"], name="BTCUSDT-aggTrades-2024-03.zip")
    assert parse_agg_trades(fut)["is_buyer_maker"].tolist() == [False]


def test_parse_agg_trades_rejects_bad_boolean(tmp_path):
    p = _write_zip(tmp_path, [f"1,100.5,2,1,1,{_T0},maybe"], name="X-aggTrades-2024-03.zip")
    with pytest.raises(DumpFormatError, match="booleano"):
        parse_agg_trades(p)


# ---------------------------------------------------------------------------
# urlopen_fetcher, con urlopen y sleep reemplazados
# ---------------------------------------------------------------------------


class _Resp:
    def __init__(self, body: bytes, final_url: str) -> None:
        self.body, self.final_url = body, final_url

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def geturl(self):
        return self.final_url

    def read(self):
        return self.body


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
    with pytest.raises(FetchError, match="no https"):
        urlopen_fetcher(_URL)
    assert scripted["waits"] == []
