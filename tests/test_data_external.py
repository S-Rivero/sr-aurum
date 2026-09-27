"""
Series externas: parseo de Stooq y FRED, recorte a la parte diaria, store y
sincronizacion. Sin red: FRED se sirve con un Fetcher falso (respuestas con
la forma de fredgraph.csv y valores sinteticos). El CSV de Stooq es un
recorte de 30 filas del archivo real (ver make_stooq_fixture.py).
"""

from __future__ import annotations

import sqlite3
from datetime import date

import pytest

from sr_aurum.data.candles import SCALE
from sr_aurum.data.download import DumpFormatError, FetchError
from sr_aurum.data.external import (
    DailyBar,
    ExternalConflict,
    ExternalFrequencyError,
    fetch_fred,
    fred_url,
    insert_daily,
    local_path,
    parse_fred_csv,
    parse_stooq_csv,
    read_daily,
    select_daily,
    sync_external,
)
from sr_aurum.data.manifest import ExternalSeries
from sr_aurum.data.schema import open_external_db

from .conftest import EXTERNAL_FIXTURES

_DAY = 86_400_000
_GOLD_SINCE = date(1969, 6, 2)
_GOLD_SINCE_MS = (_GOLD_SINCE - date(1970, 1, 1)).days * _DAY


def _day_ms(d: date) -> int:
    return (d - date(1970, 1, 1)).days * _DAY


def _gold_text() -> str:
    return (EXTERNAL_FIXTURES / "stooq_xauusd_sample.csv").read_text(encoding="utf-8")


def _gold_meta(**over) -> ExternalSeries:
    base = dict(
        source="stooq",
        symbol="XAUUSD",
        name="Oro",
        kind="price",
        role="gold_validation",
        daily_since=_GOLD_SINCE,
    )
    base.update(over)
    return ExternalSeries(**base)


def _fred_meta(symbol: str = "DGS10", kind: str = "yield") -> ExternalSeries:
    return ExternalSeries(source="fred", symbol=symbol, name=symbol, kind=kind, role="crossval")


@pytest.fixture
def conn(tmp_path):
    c = open_external_db(tmp_path / "external.db")
    yield c
    c.close()


# ---------------------------------------------------------------------------
# Stooq
# ---------------------------------------------------------------------------


def test_stooq_parse_fixture():
    bars = parse_stooq_csv(_gold_text())
    assert len(bars) == 30
    first_daily = next(b for b in bars if b.date_ms == _GOLD_SINCE_MS)
    assert first_daily == DailyBar(
        _GOLD_SINCE_MS, 4290 * SCALE // 100, 4290 * SCALE // 100, 4290 * SCALE // 100, 4290 * SCALE // 100
    )


def test_gold_daily_series_starts_at_daily_since_without_frequency_jumps():
    """
    La serie diaria no tiene filas previas a 1969-06-02 ni saltos de frecuencia:
    los 3 trimestrales y los 4 mensuales del fixture se descartan y se cuentan.
    """
    sel = select_daily(parse_stooq_csv(_gold_text()), series="stooq:XAUUSD", daily_since=_GOLD_SINCE)
    assert sel.rows_discarded == 7
    assert len(sel.bars) == 23
    assert min(b.date_ms for b in sel.bars) == _GOLD_SINCE_MS
    gaps = [(b.date_ms - a.date_ms) // _DAY for a, b in zip(sel.bars, sel.bars[1:], strict=False)]
    assert max(gaps) <= 4  # fines de semana y feriados, nada trimestral ni mensual


def test_without_daily_since_the_quarterly_points_fail_loud():
    with pytest.raises(ExternalFrequencyError, match=r"stooq:XAUUSD.*1793-03-01.*1793-06-01"):
        select_daily(parse_stooq_csv(_gold_text()), series="stooq:XAUUSD", daily_since=None)


def test_gap_larger_than_max_names_series_and_both_dates():
    bars = [
        DailyBar(_day_ms(date(2020, 1, 1)), None, None, None, 1),
        DailyBar(_day_ms(date(2020, 1, 13)), None, None, None, 1),
    ]
    with pytest.raises(
        ExternalFrequencyError, match=r"fred:DGS10: salto de 12 dias entre 2020-01-01 y 2020-01-13"
    ):
        select_daily(bars, series="fred:DGS10", daily_since=None)
    # el maximo es configurable por serie
    assert len(select_daily(bars, series="fred:DGS10", daily_since=None, max_gap_days=12).bars) == 2
    # y el borde es inclusivo: un salto de exactamente max_gap_days pasa
    with pytest.raises(ExternalFrequencyError):
        select_daily(bars, series="fred:DGS10", daily_since=None, max_gap_days=11)


def test_volume_column_is_accepted_and_ignored():
    text = "Date,Open,High,Low,Close,Volume\n2024-03-14,10,12,9,11,123456\n2024-03-15,11,13,10,12,\n"
    bars = parse_stooq_csv(text)
    assert [b.close for b in bars] == [11 * SCALE, 12 * SCALE]
    assert not hasattr(bars[0], "volume")


def test_lowercase_header_is_the_csv_source():
    bars = parse_stooq_csv("date,open,high,low,close\n2024-03-14,10,12,9,11\n")
    assert bars[0].close == 11 * SCALE


@pytest.mark.parametrize(
    "text,match",
    [
        ("Data;Otwarcie;Najwyzszy;Najnizszy;Zamkniecie\n2024-03-14;1;1;1;1\n", "cabecera"),
        ("Fecha,Apertura,Maximo,Minimo,Cierre\n2024-03-14,1,1,1,1\n", "cabecera"),
        ("Date,Open,High,Low,Close,Volume,OpenInt\n", "cabecera"),
        ("Date,Open,High,Low,Close\n2024-03-14,10,,9,11\n", "OHLC parcial"),
        ("Date,Open,High,Low,Close\n2024-03-14,10,12,9,\n", "sin cierre"),
        ("Date,Open,High,Low,Close\n2024-03-14,10,8,9,11\n", "OHLC incoherente"),
        ("Date,Open,High,Low,Close\n14/03/2024,10,12,9,11\n", "fecha invalida"),
        ("Date,Open,High,Low,Close\n2024-03-15,1,1,1,1\n2024-03-14,1,1,1,1\n", "desordenadas"),
    ],
    ids=[
        "polaco-punto-y-coma",
        "castellano",
        "columna-extra",
        "ohlc-parcial",
        "sin-cierre",
        "incoherente",
        "fecha",
        "orden",
    ],
)
def test_stooq_format_errors_name_the_problem(text, match):
    with pytest.raises(DumpFormatError, match=match):
        parse_stooq_csv(text)


def test_empty_row_is_an_absent_day_not_nan():
    bars = parse_stooq_csv(
        "Date,Open,High,Low,Close\n2024-03-14,1,1,1,1\n2024-03-15,,,,\n2024-03-18,2,2,2,2\n"
    )
    assert [b.date_ms for b in bars] == [_day_ms(date(2024, 3, 14)), _day_ms(date(2024, 3, 18))]


def test_date_is_utc_midnight_without_zone_conversion():
    (bar,) = parse_stooq_csv("Date,Open,High,Low,Close\n2024-03-15,1,1,1,1\n")
    assert bar.date_ms == 1_710_460_800_000  # 2024-03-15 00:00 UTC
    assert bar.date_ms % _DAY == 0


# ---------------------------------------------------------------------------
# FRED
# ---------------------------------------------------------------------------

_FRED_DGS10 = (
    "observation_date,DGS10\n2024-03-13,4.19\n2024-03-14,.\n2024-03-15,4.30\n2024-03-18,\n2024-03-19,4.29\n"
)


def test_fred_parse_dot_means_absent():
    bars = parse_fred_csv(_FRED_DGS10, series_id="DGS10")
    assert [b.date_ms for b in bars] == [_day_ms(date(2024, 3, d)) for d in (13, 15, 19)]
    assert [b.close for b in bars] == [419_000_000, 430_000_000, 429_000_000]
    assert all(b.open is None and b.high is None and b.low is None for b in bars)


def test_fred_old_header_is_accepted():
    assert len(parse_fred_csv("DATE,VIXCLS\n2024-03-15,14.41\n", series_id="VIXCLS")) == 1


def test_fred_header_of_another_series_is_rejected():
    with pytest.raises(DumpFormatError, match="cabecera"):
        parse_fred_csv("observation_date,DGS2\n2024-03-15,4.6\n", series_id="DGS10")


def test_negative_close_is_allowed(conn):
    """WTI cerro en -37,63 el 20 de abril de 2020."""
    bars = parse_fred_csv(
        "observation_date,DCOILWTICO\n2020-04-17,18.31\n2020-04-20,-36.98\n", series_id="DCOILWTICO"
    )
    assert bars[1].close == -3_698_000_000
    insert_daily(
        conn,
        bars,
        meta=_fred_meta("DCOILWTICO", "price"),
        file_sha256=None,
        fetched_at_ms=0,
        rows_discarded=0,
    )


def test_fetch_fred_uses_the_csv_url_and_hashes_the_payload():
    calls: list[str] = []

    def http(url):
        calls.append(url)
        return _FRED_DGS10.encode()

    bars, sha = fetch_fred("DGS10", http=http)
    assert calls == [fred_url("DGS10")] == ["https://fred.stlouisfed.org/graph/fredgraph.csv?id=DGS10"]
    assert len(bars) == 3 and len(sha) == 64


def test_fetch_fred_404_is_an_error():
    with pytest.raises(FetchError, match="404"):
        fetch_fred("NOEXISTE", http=lambda url: None)


# ---------------------------------------------------------------------------
# Store
# ---------------------------------------------------------------------------


def _gold_selection():
    return select_daily(parse_stooq_csv(_gold_text()), series="stooq:XAUUSD", daily_since=_GOLD_SINCE)


def test_discarded_rows_and_daily_since_are_in_external_meta(conn):
    sel = _gold_selection()
    insert_daily(
        conn,
        sel.bars,
        meta=_gold_meta(),
        file_sha256="ab" * 32,
        fetched_at_ms=7,
        rows_discarded=sel.rows_discarded,
    )
    row = conn.execute(
        "SELECT daily_since, rows_discarded, file_sha256, kind, role FROM external_meta"
    ).fetchone()
    assert tuple(row) == ("1969-06-02", 7, "ab" * 32, "price", "gold_validation")
    assert conn.execute("SELECT min(date_ms) FROM external_daily").fetchone()[0] == _GOLD_SINCE_MS


def test_reinsert_is_idempotent(conn):
    sel = _gold_selection()
    kw = dict(meta=_gold_meta(), file_sha256=None, fetched_at_ms=0, rows_discarded=7)
    assert insert_daily(conn, sel.bars, **kw).inserted == 23
    rep = insert_daily(conn, sel.bars, **kw)
    assert (rep.inserted, rep.skipped_identical) == (0, 23)


def test_revised_value_raises_conflict_naming_series_date_and_values(conn):
    """Una revision de FRED no pisa lo guardado: el reemplazo explicito queda para despues."""
    meta = _fred_meta()
    insert_daily(
        conn,
        parse_fred_csv(_FRED_DGS10, series_id="DGS10"),
        meta=meta,
        file_sha256=None,
        fetched_at_ms=0,
        rows_discarded=0,
    )
    revised = parse_fred_csv(_FRED_DGS10.replace("4.30", "4.31"), series_id="DGS10")
    with pytest.raises(
        ExternalConflict, match=r"fred:DGS10 2024-03-15: guardado=.*430000000.*nuevo=.*431000000"
    ):
        insert_daily(conn, revised, meta=meta, file_sha256=None, fetched_at_ms=1, rows_discarded=0)
    assert (
        conn.execute(
            "SELECT close FROM external_daily WHERE date_ms = ?", (_day_ms(date(2024, 3, 15)),)
        ).fetchone()[0]
        == 430_000_000
    )
    assert (
        conn.execute("SELECT fetched_at_ms FROM external_meta").fetchone()[0] == 0
    )  # rollback de la meta tambien


def test_kind_is_persisted(conn):
    """Research no puede hacer log-retornos sobre DGS10 sin enterarse de que es un rendimiento."""
    insert_daily(
        conn,
        parse_fred_csv(_FRED_DGS10, series_id="DGS10"),
        meta=_fred_meta(),
        file_sha256=None,
        fetched_at_ms=0,
        rows_discarded=0,
    )
    df = read_daily(conn, "fred", "DGS10", 0, 2**62)
    assert df.attrs["kind"] == "yield"
    assert df["close"].tolist() == [419_000_000, 430_000_000, 429_000_000]
    assert df["open"].isna().all()
    assert str(df.index.tz) == "UTC"


def test_read_daily_unknown_series_is_an_error(conn):
    with pytest.raises(KeyError):
        read_daily(conn, "fred", "DGS10", 0, 2**62)


def test_rows_discarded_is_checked_by_schema(conn):
    with pytest.raises(sqlite3.IntegrityError, match="CHECK"):
        conn.execute(
            "INSERT INTO external_meta (source, symbol, name, kind, role, fetched_at_ms, rows_discarded)"
            " VALUES ('fred', 'X', 'x', 'price', 'crossval', 0, -1)"
        )


# ---------------------------------------------------------------------------
# sync_external
# ---------------------------------------------------------------------------


def test_sync_external_ingests_stooq_and_fred_and_reports_pending(conn, tmp_path):
    raw = tmp_path / "raw"
    gold = _gold_meta()
    path = local_path(gold, raw)
    path.parent.mkdir(parents=True)
    path.write_text(_gold_text(), encoding="utf-8")
    manifest = [
        gold,
        _fred_meta(),
        ExternalSeries(source="stooq", symbol="^SPX", name="SPX", kind="price", role="crossval"),
    ]
    result = sync_external(conn, manifest, raw_dir=raw, http=lambda url: _FRED_DGS10.encode(), now_ms=5)
    assert [(r.symbol, r.inserted, r.rows_discarded) for r in result.reports] == [
        ("XAUUSD", 23, 7),
        ("DGS10", 3, 0),
    ]
    assert result.reports[0].first_date == _GOLD_SINCE
    assert len(result.pending) == 1 and "^spx_d.csv" in result.pending[0]
    assert result.failures == []
    assert path.name == "xauusd_d.csv"  # el nombre con que baja Stooq


def test_sync_external_isolates_series_failures(conn, tmp_path):
    """Una serie mal formada o sin daily_since falla sola; el resto se ingiere."""
    raw = tmp_path / "raw"
    gold_no_since = _gold_meta(daily_since=None)
    path = local_path(gold_no_since, raw)
    path.parent.mkdir(parents=True)
    path.write_text(_gold_text(), encoding="utf-8")
    result = sync_external(
        conn, [gold_no_since, _fred_meta()], raw_dir=raw, http=lambda url: _FRED_DGS10.encode(), now_ms=5
    )
    assert [r.symbol for r in result.reports] == ["DGS10"]
    (f,) = result.failures
    assert (f.source, f.symbol, f.error_type) == ("stooq", "XAUUSD", "ExternalFrequencyError")


def test_sync_external_unexpected_error_propagates(conn, tmp_path):
    def broken(url):
        raise TypeError("bug simulado")

    with pytest.raises(TypeError, match="bug simulado"):
        sync_external(conn, [_fred_meta()], raw_dir=tmp_path, http=broken, now_ms=0)
