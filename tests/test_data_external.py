"""
Series externas: una bateria por funcion, con el contrato completo.

Sin red: FRED se sirve con un Fetcher falso (respuestas con la forma de
fredgraph.csv y valores sinteticos). El CSV de Stooq es un recorte de 30 filas
del archivo real (ver fixtures/external/make_stooq_fixture.py).
"""

from __future__ import annotations

import hashlib
import urllib.parse
from datetime import date

import numpy as np
import pandas as pd
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from sr_aurum.data.candles import SCALE
from sr_aurum.data.download import DumpFormatError, FetchError
from sr_aurum.data.external import (
    DailyBar,
    ExternalConflict,
    ExternalFrequencyError,
    available_bars,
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


def _ms(d: date) -> int:
    return (d - date(1970, 1, 1)).days * _DAY


_GOLD_SINCE_MS = _ms(_GOLD_SINCE)
_D14, _D15, _D18 = _ms(date(2024, 3, 14)), _ms(date(2024, 3, 15)), _ms(date(2024, 3, 18))

_WIDE = "12345678901.12345678"  # 19 digitos significativos: float64 no los representa
_WIDE_SCALED = 1_234_567_890_112_345_678
_NOW = _ms(date(2030, 1, 1)) + 123  # "ahora" de los tests de sync: todo lo del fixture ya esta disponible


def _gold_text() -> str:
    return (EXTERNAL_FIXTURES / "stooq_xauusd_sample.csv").read_text(encoding="utf-8")


def _stooq(*rows: str, header: str = "Date,Open,High,Low,Close") -> str:
    return "\n".join([header, *rows]) + "\n"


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


def _fred_meta(symbol: str = "DGS10", kind: str = "yield", **over) -> ExternalSeries:
    return ExternalSeries(source="fred", symbol=symbol, name=symbol, kind=kind, role="crossval", **over)


def _scale(v: int | None) -> int | None:
    return None if v is None else v * SCALE


def _bar(d: int, o=10, h=12, lo=9, c=11) -> DailyBar:
    return DailyBar(d, _scale(o), _scale(h), _scale(lo), c * SCALE)


def _rows(conn, sql: str) -> list[tuple]:
    return [tuple(r) for r in conn.execute(sql)]


def _insert(conn, bars, meta=None, **over):
    kw = dict(meta=meta or _gold_meta(daily_since=None), file_sha256=None, fetched_at_ms=0, rows_discarded=0)
    kw.update(over)
    return insert_daily(conn, bars, **kw)


@pytest.fixture
def conn(tmp_path):
    c = open_external_db(tmp_path / "external.db")
    yield c
    c.close()


# ---------------------------------------------------------------------------
# parse_stooq_csv
# ---------------------------------------------------------------------------


def test_stooq_parse_fixture():
    bars = parse_stooq_csv(_gold_text())
    assert len(bars) == 30
    first_daily = next(b for b in bars if b.date_ms == _GOLD_SINCE_MS)
    assert first_daily == DailyBar(_GOLD_SINCE_MS, 4_290_000_000, 4_290_000_000, 4_290_000_000, 4_290_000_000)


def test_stooq_values_are_exact_never_through_float():
    """Invariante 2: cada campo desde el texto. `float` pierde digitos en silencio (EXT-M6)."""
    (bar,) = parse_stooq_csv(_stooq(f"2024-03-15,{_WIDE},{_WIDE},{_WIDE},{_WIDE}"))
    assert (bar.open, bar.high, bar.low, bar.close) == (_WIDE_SCALED,) * 4
    (bar,) = parse_stooq_csv(_stooq("2024-03-15,42.9,42.9,42.9,42.9"))
    assert bar.close == 4_290_000_000  # 42.9 * 1e8 en float da 4289999999


def test_stooq_more_than_eight_decimals_is_rejected():
    with pytest.raises(DumpFormatError, match="mas de 8 decimales"):
        parse_stooq_csv(_stooq("2024-03-15,1,1,1,1.123456789"))


def test_stooq_close_only_row_has_null_ohl():
    (bar,) = parse_stooq_csv(_stooq("2024-03-14,,,,11"))
    assert (bar.open, bar.high, bar.low, bar.close) == (None, None, None, 11 * SCALE)


def test_volume_column_is_accepted_and_ignored():
    text = _stooq(
        "2024-03-14,10,12,9,11,123456", "2024-03-15,11,13,10,12,", header="Date,Open,High,Low,Close,Volume"
    )
    bars = parse_stooq_csv(text)
    assert [b.close for b in bars] == [11 * SCALE, 12 * SCALE]
    assert not hasattr(bars[0], "volume")


def test_lowercase_header_is_the_csv_source():
    assert (
        parse_stooq_csv(_stooq("2024-03-14,10,12,9,11", header="date,open,high,low,close"))[0].close
        == 11 * SCALE
    )


def test_empty_row_is_an_absent_day_not_nan():
    bars = parse_stooq_csv(_stooq("2024-03-14,1,1,1,1", "2024-03-15,,,,", "2024-03-18,2,2,2,2"))
    assert [b.date_ms for b in bars] == [_D14, _D18]


def test_date_is_utc_midnight_without_zone_conversion():
    (bar,) = parse_stooq_csv(_stooq("2024-03-15,1,1,1,1"))
    assert bar.date_ms == 1_710_460_800_000  # 2024-03-15 00:00 UTC


@pytest.mark.parametrize(
    "o,h,lo,c",
    [(10, 12, 9, 13), (8, 12, 9, 11), (13, 12, 9, 11), (10, 12, 9, 8)],
    ids=["high<close", "low>open", "high<open", "low>close"],
)
def test_stooq_each_ohlc_inequality_is_checked(o, h, lo, c):
    """
    Cada desigualdad por separado. Si una se relaja, el CHECK de SQLite frena la
    fila con IntegrityError, que no es error de serie: sync_external abortaria
    todas las series en vez de aislar la mala (EXT-M7, EXT-M8).
    """
    with pytest.raises(DumpFormatError, match="OHLC incoherente"):
        parse_stooq_csv(_stooq(f"2024-03-14,{o},{h},{lo},{c}"))


@pytest.mark.parametrize(
    "text,match",
    [
        ("Data;Otwarcie;Najwyzszy;Najnizszy;Zamkniecie\n2024-03-14;1;1;1;1\n", "cabecera"),
        ("Fecha,Apertura,Maximo,Minimo,Cierre\n2024-03-14,1,1,1,1\n", "cabecera"),
        ("Date,Open,High,Low,Close,Volume,OpenInt\n", "cabecera"),
        ("", "archivo vacio"),
        (_stooq("2024-03-14,10,12,9,11,5"), "6 columnas, se esperan 5"),
        (_stooq("2024-03-14,10,12,9"), "4 columnas, se esperan 5"),
        (_stooq("2024-03-14,10,,9,11"), "OHLC parcial"),
        (_stooq("2024-03-14,10,12,9,"), "sin cierre"),
        (_stooq("14/03/2024,10,12,9,11"), "fecha invalida"),
        (_stooq("2024-03-15,1,1,1,1", "2024-03-14,1,1,1,1"), "duplicadas o desordenadas"),
        (_stooq("2024-03-14,1,1,1,1", "2024-03-14,1,1,1,1"), "duplicadas o desordenadas"),
        (_stooq("2024-03-14,1,1,1,abc"), "no es un numero"),
    ],
    ids=[
        "polaco",
        "castellano",
        "columna-extra-en-cabecera",
        "vacio",
        "fila-con-columna-de-mas",
        "fila-con-columna-de-menos",
        "ohlc-parcial",
        "sin-cierre",
        "fecha",
        "desordenadas",
        "fecha-repetida",
        "no-numerico",
    ],
)
def test_stooq_format_errors_name_the_problem(text, match):
    with pytest.raises(DumpFormatError, match=match):
        parse_stooq_csv(text)


def test_stooq_rows_without_volume_under_a_volume_header_are_read():
    """
    Stooq dejo de publicar el volumen del FTSE 250 (^FTM) en 2016-08: desde ahi
    las filas traen 5 columnas bajo una cabecera con Volume. Se leen; el
    volumen no se usa. Una fila de 4 o de 7 columnas sigue siendo error.
    """
    header = "Date,Open,High,Low,Close,Volume"
    bars = parse_stooq_csv(_stooq("2016-08-10,10,12,9,11,293887680", "2016-08-11,11,13,10,12", header=header))
    assert [b.close for b in bars] == [11 * 10**8, 12 * 10**8]
    with pytest.raises(DumpFormatError, match="4 columnas, se esperan 6"):
        parse_stooq_csv(_stooq("2016-08-11,11,13,10", header=header))
    with pytest.raises(DumpFormatError, match="7 columnas, se esperan 6"):
        parse_stooq_csv(_stooq("2016-08-11,11,13,10,12,5,1", header=header))


def test_stooq_error_names_the_series_and_row():
    with pytest.raises(DumpFormatError, match=r"stooq:XAGUSD fila 3"):
        parse_stooq_csv(_stooq("2024-03-14,1,1,1,1", "2024-03-15,1,1,1,x"), name="stooq:XAGUSD")


# ---------------------------------------------------------------------------
# parse_fred_csv
# ---------------------------------------------------------------------------

_FRED_DGS10 = (
    "observation_date,DGS10\n2024-03-13,4.19\n2024-03-14,.\n2024-03-15,4.30\n2024-03-18,\n2024-03-19,4.29\n"
)


def _fred(series_id: str, *rows: str) -> str:
    return "\n".join([f"observation_date,{series_id}", *rows]) + "\n"


def test_fred_parse_dot_or_empty_means_absent():
    bars = parse_fred_csv(_FRED_DGS10, series_id="DGS10")
    assert [b.date_ms for b in bars] == [_ms(date(2024, 3, d)) for d in (13, 15, 19)]
    assert [b.close for b in bars] == [419_000_000, 430_000_000, 429_000_000]
    assert all(b.open is None and b.high is None and b.low is None for b in bars)


def test_fred_values_are_exact_never_through_float():
    """Invariante 2 (EXT-M9): 9 decimales es error, y un valor grande con 8 es exacto."""
    (bar,) = parse_fred_csv(_fred("X", "2024-03-15,123456789.12345679"), series_id="X")
    assert bar.close == 12_345_678_912_345_679
    with pytest.raises(DumpFormatError, match="mas de 8 decimales"):
        parse_fred_csv(_fred("X", "2024-03-15,0.123456789"), series_id="X")


def test_fred_old_header_is_accepted():
    assert len(parse_fred_csv("DATE,VIXCLS\n2024-03-15,14.41\n", series_id="VIXCLS")) == 1


@pytest.mark.parametrize(
    "text,match",
    [
        ("observation_date,DGS2\n2024-03-15,4.6\n", "cabecera"),
        ("fecha,DGS10\n2024-03-15,4.6\n", "cabecera"),
        ("observation_date,DGS10,extra\n", "cabecera"),
        ("", "archivo vacio"),
        (_fred("DGS10", "2024-03-15,4.6,1"), "3 columnas, se esperan 2"),
        (_fred("DGS10", "2024-03-15,abc"), "no es un numero"),
        (_fred("DGS10", "15/03/2024,4.6"), "fecha invalida"),
        (_fred("DGS10", "2024-03-15,4.6", "2024-03-14,4.5"), "duplicadas o desordenadas"),
        (_fred("DGS10", "2024-03-15,4.6", "2024-03-15,4.6"), "duplicadas o desordenadas"),
    ],
    ids=[
        "otra-serie",
        "cabecera-rara",
        "tres-columnas",
        "vacio",
        "fila-3-columnas",
        "no-numerico",
        "fecha",
        "desordenadas",
        "duplicadas",
    ],
)
def test_fred_format_errors_name_the_problem(text, match):
    with pytest.raises(DumpFormatError, match=match):
        parse_fred_csv(text, series_id="DGS10")


def test_negative_close_is_allowed(conn):
    """WTI cerro en -36,98 el 20 de abril de 2020 (FRED)."""
    bars = parse_fred_csv(
        _fred("DCOILWTICO", "2020-04-17,18.31", "2020-04-20,-36.98"), series_id="DCOILWTICO"
    )
    assert bars[1].close == -3_698_000_000
    assert _insert(conn, bars, meta=_fred_meta("DCOILWTICO", "price")).inserted == 2


# ---------------------------------------------------------------------------
# select_daily
# ---------------------------------------------------------------------------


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


def test_daily_since_itself_is_kept():
    bars = [_bar(_D14), _bar(_D15)]
    sel = select_daily(bars, series="s", daily_since=date(2024, 3, 15))
    assert ([b.date_ms for b in sel.bars], sel.rows_discarded) == ([_D15], 1)


def test_without_daily_since_the_quarterly_points_fail_loud():
    with pytest.raises(ExternalFrequencyError, match=r"stooq:XAUUSD.*1793-03-01.*1793-06-01"):
        select_daily(parse_stooq_csv(_gold_text()), series="stooq:XAUUSD", daily_since=None)


def test_gap_larger_than_max_names_series_and_both_dates():
    bars = [_bar(_ms(date(2020, 1, 1)), None, None, None), _bar(_ms(date(2020, 1, 13)), None, None, None)]
    with pytest.raises(
        ExternalFrequencyError, match=r"fred:DGS10: salto de 12 dias entre 2020-01-01 y 2020-01-13"
    ):
        select_daily(bars, series="fred:DGS10", daily_since=None)
    assert len(select_daily(bars, series="fred:DGS10", daily_since=None, max_gap_days=12).bars) == 2
    with pytest.raises(ExternalFrequencyError):
        select_daily(bars, series="fred:DGS10", daily_since=None, max_gap_days=11)


def test_max_gap_days_must_be_positive():
    with pytest.raises(ValueError, match="positivo"):
        select_daily([], series="s", daily_since=None, max_gap_days=0)


# ---------------------------------------------------------------------------
# fetch_fred
# ---------------------------------------------------------------------------


def test_fetch_fred_uses_the_csv_url_and_hashes_the_exact_payload():
    """La procedencia se audita por el sha del contenido recibido (EXT-M17)."""
    calls: list[str] = []
    payload = _FRED_DGS10.encode()

    def http(url):
        calls.append(url)
        return payload

    bars, sha = fetch_fred("DGS10", http=http)
    assert calls == [fred_url("DGS10")] == ["https://fred.stlouisfed.org/graph/fredgraph.csv?id=DGS10"]
    assert len(bars) == 3
    assert sha == hashlib.sha256(payload).hexdigest()
    _, sha2 = fetch_fred("DGS10", http=lambda url: payload.replace(b"4.29", b"4.28"))
    assert sha2 != sha


def test_fetch_fred_404_is_an_error():
    with pytest.raises(FetchError, match="404"):
        fetch_fred("NOEXISTE", http=lambda url: None)


# ---------------------------------------------------------------------------
# insert_daily
# ---------------------------------------------------------------------------


def test_insert_persists_bars_and_meta(conn):
    sel = select_daily(parse_stooq_csv(_gold_text()), series="stooq:XAUUSD", daily_since=_GOLD_SINCE)
    rep = insert_daily(
        conn,
        sel.bars,
        meta=_gold_meta(),
        file_sha256="ab" * 32,
        fetched_at_ms=7,
        rows_discarded=sel.rows_discarded,
    )
    assert (rep.inserted, rep.skipped_identical) == (23, 0)
    row = conn.execute(
        "SELECT source, symbol, name, kind, role, file_sha256, fetched_at_ms, daily_since, rows_discarded"
        " FROM external_meta"
    ).fetchone()
    assert tuple(row) == ("stooq", "XAUUSD", "Oro", "price", "gold_validation", "ab" * 32, 7, "1969-06-02", 7)
    assert tuple(conn.execute("SELECT min(date_ms), count(*) FROM external_daily").fetchone()) == (
        _GOLD_SINCE_MS,
        23,
    )


def test_reinsert_is_idempotent_and_updates_meta(conn):
    bars = [_bar(_D14), _bar(_D15)]
    _insert(conn, bars, fetched_at_ms=1)
    rep = _insert(conn, bars, fetched_at_ms=2)
    assert (rep.inserted, rep.skipped_identical) == (0, 2)
    assert conn.execute("SELECT fetched_at_ms FROM external_meta").fetchone()[0] == 2


def test_new_days_are_appended(conn):
    _insert(conn, [_bar(_D14)])
    rep = _insert(conn, [_bar(_D14), _bar(_D15)])
    assert (rep.inserted, rep.skipped_identical) == (1, 1)


@pytest.mark.parametrize("field", ["open", "high", "low", "close"])
def test_revision_of_any_field_raises_conflict(conn, field):
    """Una revision de open, high o low no se declara identica y se descarta (EXT-M21)."""
    _insert(conn, [_bar(_D15)])
    revised = {"o": 10, "h": 12, "lo": 9, "c": 11}
    revised[{"open": "o", "high": "h", "low": "lo", "close": "c"}[field]] += 1 if field != "low" else -1
    with pytest.raises(ExternalConflict, match=r"stooq:XAUUSD 2024-03-15: guardado=.* nuevo="):
        _insert(conn, [_bar(_D15, **revised)])


def test_conflict_names_series_date_stored_and_new_values(conn):
    meta = _fred_meta()
    _insert(conn, parse_fred_csv(_FRED_DGS10, series_id="DGS10"), meta=meta)
    revised = parse_fred_csv(_FRED_DGS10.replace("4.30", "4.31"), series_id="DGS10")
    with pytest.raises(
        ExternalConflict, match=r"fred:DGS10 2024-03-15: guardado=.*430000000.*nuevo=.*431000000"
    ):
        _insert(conn, revised, meta=meta, fetched_at_ms=1)


def test_conflict_rolls_back_new_days_and_meta(conn):
    """
    Un lote con un dia revisado y uno nuevo: no queda nada del lote, ni la
    meta, y la conexion no queda con una transaccion abierta (EXT-M22).
    """
    _insert(conn, [_bar(_D14)], fetched_at_ms=1)
    with pytest.raises(ExternalConflict):
        _insert(conn, [_bar(_D14, c=12, h=13), _bar(_D15)], fetched_at_ms=2)
    assert not conn.in_transaction
    assert _rows(conn, "SELECT date_ms FROM external_daily") == [(_D14,)]
    assert conn.execute("SELECT fetched_at_ms FROM external_meta").fetchone()[0] == 1
    assert _insert(conn, [_bar(_D15)]).inserted == 1  # la conexion sigue usable


def test_insert_refuses_an_open_transaction_and_keeps_the_callers_work(conn):
    """Sin la guarda, el rollback de insert_daily desharia el trabajo de quien llama (EXT-M19)."""
    conn.execute("BEGIN")
    conn.execute(
        "INSERT INTO external_meta (source, symbol, name, kind, role, fetched_at_ms, rows_discarded,"
        " publication_lag_days) VALUES ('fred', 'OTRA', 'o', 'price', 'crossval', 0, 0, 1)"
    )
    with pytest.raises(RuntimeError, match="transaccion"):
        _insert(conn, [_bar(_D14)])
    assert conn.in_transaction
    assert _rows(conn, "SELECT symbol FROM external_meta") == [("OTRA",)]
    conn.rollback()


# ---------------------------------------------------------------------------
# read_daily
# ---------------------------------------------------------------------------


def _stored(conn, bars, meta=None):
    _insert(conn, bars, meta=meta)
    m = meta or _gold_meta(daily_since=None)
    return m.source, m.symbol


def _ms_index(df) -> list[int]:
    return [int(t.value // 1_000_000) for t in df.index]


def test_read_is_half_open_on_availability(conn):
    """
    [start, end) sobre la disponibilidad (EXT-M18). Con el lag por defecto (1),
    la barra del 14 esta disponible el 15: quien pide hasta el 15 no la ve.
    """
    src, sym = _stored(conn, [_bar(_D14), _bar(_D15)])
    assert read_daily(conn, src, sym, _D14, _D15).empty
    assert _ms_index(read_daily(conn, src, sym, _D15, _D15 + _DAY)) == [_D15]  # start inclusivo
    assert _ms_index(read_daily(conn, src, sym, _D15, _D15 + 2 * _DAY)) == [_D15, _D15 + _DAY]


def test_read_index_is_availability_and_date_is_the_source_date(conn):
    """El indice es fecha + lag (EXT-M24); la fecha de la fuente queda en `date`, para auditar."""
    src, sym = _stored(conn, [_bar(_D14), _bar(_D15)])
    df = read_daily(conn, src, sym, 0, 2**62)
    assert df.index.name == "available_at"
    assert list(df.index) == [pd.Timestamp("2024-03-15", tz="UTC"), pd.Timestamp("2024-03-16", tz="UTC")]
    assert list(df["date"]) == [pd.Timestamp("2024-03-14", tz="UTC"), pd.Timestamp("2024-03-15", tz="UTC")]
    assert df.attrs["publication_lag_days"] == 1


def test_bar_is_invisible_until_date_plus_lag(conn):
    """Una serie semanal con lag 14: el dato del 14 no existe para nadie antes del 28."""
    meta = _gold_meta(daily_since=None, publication_lag_days=14)
    src, sym = _stored(conn, [_bar(_D14)], meta=meta)
    available = _D14 + 14 * _DAY
    before = read_daily(conn, src, sym, 0, available)
    assert before.empty
    df = read_daily(conn, src, sym, 0, available + 1)
    assert _ms_index(df) == [available]
    # RD6: `attrs` expone el lag real de la serie, no el default. Con lag 1 no se distingue.
    assert df.attrs["publication_lag_days"] == 14
    assert before.attrs["publication_lag_days"] == 14


@pytest.mark.slow
@settings(max_examples=60, deadline=None)
@given(
    days=st.lists(st.integers(0, 60), min_size=1, max_size=25, unique=True),
    lag=st.integers(1, 20),
    t_day=st.integers(0, 90),
    t_offset=st.integers(0, _DAY - 1),
)
def test_read_is_truncation_invariant(tmp_path_factory, days, lag, t_day, t_offset):
    """
    Invariante 1 sobre las series externas: lo que se lee hasta t es prefijo
    de la lectura completa, y ninguna fila esta disponible en t o despues. El
    lag no se puede apagar: una barra fechada d nunca aparece antes de d + lag.
    """
    conn = open_external_db(tmp_path_factory.mktemp("trunc") / "e.db")
    try:
        bars = [_bar(_D14 + d * _DAY) for d in sorted(days)]
        meta = _gold_meta(daily_since=None, publication_lag_days=lag)
        _insert(conn, bars, meta=meta)
        t = _D14 + t_day * _DAY + t_offset
        part = read_daily(conn, meta.source, meta.symbol, 0, t)
        full = read_daily(conn, meta.source, meta.symbol, 0, 2**62)
    finally:
        conn.close()
    pd.testing.assert_frame_equal(part, full[full.index < pd.Timestamp(t, unit="ms", tz="UTC")])
    assert all(ts < pd.Timestamp(t, unit="ms", tz="UTC") for ts in part.index)
    assert all(full.index == full["date"] + pd.Timedelta(days=lag))


def test_read_keeps_integers_above_2_pow_53(conn):
    """close int64 y o/h/l Int64: un float64 pierde el ultimo digito (EXT-M23)."""
    big = 9_007_199_254_740_993  # 2**53 + 1: 90071992.54740993 en unidades 1e-8
    src, sym = _stored(conn, [DailyBar(_D14, big, big, big, big), DailyBar(_D15, None, None, None, big)])
    df = read_daily(conn, src, sym, 0, 2**62)
    assert df["close"].dtype == np.int64
    assert all(str(df[c].dtype) == "Int64" for c in ("open", "high", "low"))
    assert int(df["close"].iloc[0]) == big and int(df["open"].iloc[0]) == big
    assert df["open"].isna().tolist() == [False, True]


def test_kind_travels_with_the_frame(conn):
    """Research no puede hacer log-retornos sobre DGS10 sin enterarse de que es un rendimiento."""
    src, sym = _stored(conn, parse_fred_csv(_FRED_DGS10, series_id="DGS10"), meta=_fred_meta())
    df = read_daily(conn, src, sym, 0, 2**62)
    assert df.attrs["kind"] == "yield"
    assert df["close"].tolist() == [419_000_000, 430_000_000, 429_000_000]


def test_read_empty_range_and_unknown_series(conn):
    src, sym = _stored(conn, [_bar(_D14)])  # disponible el 15
    assert read_daily(conn, src, sym, _D15 + _DAY, _D18).empty
    with pytest.raises(KeyError, match="fred:DGS10"):
        read_daily(conn, "fred", "DGS10", 0, 2**62)


# ---------------------------------------------------------------------------
# sync_external
# ---------------------------------------------------------------------------


def _write_local(meta: ExternalSeries, raw, text: str):
    path = local_path(meta, raw)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")
    return path


def _fred_http(routes: dict[str, bytes | None | BaseException]):
    def http(url):
        value = routes[urllib.parse.parse_qs(urllib.parse.urlsplit(url).query)["id"][0]]
        if isinstance(value, BaseException):
            raise value
        return value

    return http


def test_sync_external_ingests_and_records_provenance(conn, tmp_path):
    """sha del contenido, fetched_at_ms inyectado, primera y ultima fecha (EXT-M28, M30, M31)."""
    raw = tmp_path / "raw"
    gold = _gold_meta()
    path = _write_local(gold, raw, _gold_text())
    fred_payload = _FRED_DGS10.encode()
    result = sync_external(
        conn,
        [gold, _fred_meta()],
        raw_dir=raw,
        http=_fred_http({"DGS10": fred_payload}),
        now_ms=_NOW,
    )
    assert result.failures == [] and result.pending == []
    gold_rep, fred_rep = result.reports
    assert (gold_rep.inserted, gold_rep.rows_discarded) == (23, 7)
    assert (gold_rep.first_date, gold_rep.last_date) == (_GOLD_SINCE, date(1969, 7, 2))
    assert (fred_rep.first_date, fred_rep.last_date) == (date(2024, 3, 13), date(2024, 3, 19))
    meta = dict(conn.execute("SELECT symbol, file_sha256 FROM external_meta").fetchall())
    assert meta["XAUUSD"] == hashlib.sha256(path.read_bytes()).hexdigest()
    assert meta["DGS10"] == hashlib.sha256(fred_payload).hexdigest()
    assert {r[0] for r in conn.execute("SELECT fetched_at_ms FROM external_meta")} == {_NOW}


def test_sync_external_lists_missing_manual_files_as_pending(conn, tmp_path):
    spx = ExternalSeries(source="stooq", symbol="^SPX", name="SPX", kind="price", role="crossval")
    result = sync_external(conn, [spx], raw_dir=tmp_path, http=_fred_http({}), now_ms=_NOW)
    assert result.reports == [] and result.failures == []
    assert len(result.pending) == 1 and "^spx_d.csv" in result.pending[0]
    assert local_path(spx, tmp_path).name == "^spx_d.csv"  # el nombre con que baja Stooq


@pytest.mark.parametrize("max_gap,ok", [(3, False), (4, True)])
def test_sync_external_honors_max_gap_days_from_the_manifest(conn, tmp_path, max_gap, ok):
    """Viernes 15 a martes 19: salto de 4 dias. Con max 3 falla, con max 4 entra (EXT-M29)."""
    payload = _fred("DGS10", "2024-03-15,4.3", "2024-03-19,4.2").encode()
    meta = _fred_meta(max_gap_days=max_gap)
    result = sync_external(conn, [meta], raw_dir=tmp_path, http=_fred_http({"DGS10": payload}), now_ms=_NOW)
    assert (len(result.reports), len(result.failures)) == ((1, 0) if ok else (0, 1))
    if not ok:
        assert result.failures[0].error_type == "ExternalFrequencyError"


def _conflicting_payload(conn):
    _insert(conn, parse_fred_csv(_FRED_DGS10, series_id="DGS10"), meta=_fred_meta())
    return _FRED_DGS10.replace("4.30", "4.31").encode()


@pytest.mark.parametrize(
    "case,error_type",
    [
        ("frecuencia", "ExternalFrequencyError"),
        ("formato", "DumpFormatError"),
        ("no-utf8", "DumpFormatError"),
        ("404", "FetchError"),
        ("red", "FetchError"),
        ("conflicto", "ExternalConflict"),
    ],
)
def test_sync_external_isolates_each_series_error(conn, tmp_path, case, error_type):
    """Un error de datos o de red en una serie no corta las demas (EXT-M25, EXT-M26)."""
    raw = tmp_path / "raw"
    ok_payload = _fred("VIXCLS", "2024-03-15,14.4").encode()
    routes: dict = {"VIXCLS": ok_payload, "DGS10": _FRED_DGS10.encode()}
    manifest = [_fred_meta(), _fred_meta("VIXCLS", "level")]
    if case == "frecuencia":
        routes["DGS10"] = _fred("DGS10", "2024-01-01,4.1", "2024-03-15,4.3").encode()
    elif case == "formato":
        routes["DGS10"] = b"observation_date,OTRA\n2024-03-15,1\n"
    elif case == "no-utf8":
        routes["DGS10"] = b"observation_date,DGS10\n2024-03-15,4.3\xff\n"
    elif case == "404":
        routes["DGS10"] = None
    elif case == "red":
        routes["DGS10"] = FetchError("503 despues de los reintentos")
    else:
        routes["DGS10"] = _conflicting_payload(conn)
    result = sync_external(conn, manifest, raw_dir=raw, http=_fred_http(routes), now_ms=_NOW)
    assert [r.symbol for r in result.reports] == ["VIXCLS"]
    (f,) = result.failures
    assert (f.where, f.symbol, f.error_type) == ("fred", "DGS10", error_type)
    assert f.message


def test_sync_external_stooq_file_not_utf8_is_a_series_failure(conn, tmp_path):
    """Un CSV de Stooq que no es UTF-8 falla esa serie; antes cortaba todo con UnicodeDecodeError."""
    gold = _gold_meta()
    path = local_path(gold, tmp_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"Date,Open,High,Low,Close\n1968-04-01,37.7,37.7,37.7,37.7\xff\n")
    result = sync_external(conn, [gold], raw_dir=tmp_path, http=_fred_http({}), now_ms=_NOW)
    assert result.reports == []
    (f,) = result.failures
    assert f.error_type == "DumpFormatError" and "no es UTF-8" in f.message


def test_sync_external_unexpected_error_propagates(conn, tmp_path):
    with pytest.raises(TypeError, match="bug simulado"):
        sync_external(
            conn,
            [_fred_meta()],
            raw_dir=tmp_path,
            http=_fred_http({"DGS10": TypeError("bug simulado")}),
            now_ms=_NOW,
        )


def test_sync_external_reads_stooq_without_network(conn, tmp_path):
    calls: list[str] = []
    gold = _gold_meta()
    _write_local(gold, tmp_path, _gold_text())
    sync_external(conn, [gold], raw_dir=tmp_path, http=lambda url: calls.append(url), now_ms=_NOW)
    assert calls == []


# ---------------------------------------------------------------------------
# Disponibilidad al ingerir
# ---------------------------------------------------------------------------


def test_available_bars_boundary():
    """Una barra fechada d entra si d + lag <= now: en el instante d + lag ya esta disponible."""
    bars = [_bar(_D14), _bar(_D15)]
    kept, dropped = available_bars(bars, lag_days=1, now_ms=_D15)
    assert ([b.date_ms for b in kept], dropped) == ([_D14], 1)
    kept, dropped = available_bars(bars, lag_days=1, now_ms=_D15 - 1)
    assert (kept, dropped) == ([], 2)


def test_session_in_progress_is_not_ingested_and_is_counted(conn, tmp_path):
    """
    Un CSV de Stooq bajado con el mercado abierto trae la sesion de hoy a
    medias: no entra al store (su valor no es el cierre) y el reporte lo
    cuenta. Lo ya cerrado si entra.
    """
    gold = _gold_meta(daily_since=None)
    text = _stooq("2024-03-13,1,1,1,1", "2024-03-14,1,1,1,1", "2024-03-15,1,2,1,2")
    _write_local(gold, tmp_path, text)
    now = _D15 + 10 * 3_600_000  # viernes 15 a las 10:00 UTC, con la sesion del 15 abierta
    (rep,) = sync_external(conn, [gold], raw_dir=tmp_path, http=_fred_http({}), now_ms=now).reports
    assert (rep.inserted, rep.rows_not_yet_available, rep.last_date) == (2, 1, date(2024, 3, 14))
    assert _rows(conn, "SELECT max(date_ms) FROM external_daily") == [(_D14,)]
    # al dia siguiente, la sesion del 15 ya cerro y entra sin conflicto
    (rep,) = sync_external(conn, [gold], raw_dir=tmp_path, http=_fred_http({}), now_ms=_D15 + _DAY).reports
    assert (rep.inserted, rep.skipped_identical, rep.rows_not_yet_available) == (1, 2, 0)


def test_weekly_series_with_lag_14_keeps_the_last_two_weeks_out(conn, tmp_path):
    payload = _fred("DEXUSEU", "2024-03-01,1.08", "2024-03-04,1.09", "2024-03-05,1.10").encode()
    meta = ExternalSeries(
        source="fred",
        symbol="DEXUSEU",
        name="usd/eur",
        kind="price",
        role="crossval",
        publication_lag_days=14,
    )
    now = _ms(date(2024, 3, 18))
    (rep,) = sync_external(
        conn, [meta], raw_dir=tmp_path, http=_fred_http({"DEXUSEU": payload}), now_ms=now
    ).reports
    assert (rep.inserted, rep.rows_not_yet_available) == (2, 1)  # el 04 esta disponible justo el 18
    assert _rows(conn, "SELECT publication_lag_days FROM external_meta") == [(14,)]
