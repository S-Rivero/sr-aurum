"""
Store de velas 1m: enteros exactos, lotes transaccionales, conflictos y bordes.
"""

from __future__ import annotations

import math
import sqlite3
from dataclasses import replace
from datetime import date
from decimal import Decimal

import numpy as np
import pandas as pd
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from sr_aurum.data.candles import (
    _DAY_PROBE_SQL,
    SCALE,
    Candle,
    CandleConflict,
    CandleInvalid,
    RowConflict,
    days_with_candles,
    insert_candles,
    insert_new_rows,
    iter_candles,
    read_candles,
    series_bounds,
    to_scaled,
    validate_candle,
)
from sr_aurum.data.schema import open_market_db

_T0 = 1_710_460_800_000  # 2024-03-15 00:00 UTC
_MIN = 60_000


def _candle(i: int = 0, **over) -> Candle:
    base = {
        "ts_ms": _T0 + i * _MIN,
        "open": 100 * SCALE + i,
        "high": 110 * SCALE + i,
        "low": 90 * SCALE + i,
        "close": 105 * SCALE + i,
        "volume": 10 * SCALE,
        "quote_volume": 1000 * SCALE,
        "trades": 3,
        "taker_buy_volume": 4 * SCALE,
        "taker_buy_quote_volume": 400 * SCALE,
    }
    base.update(over)
    return Candle(**base)


def _series(n: int) -> list[Candle]:
    return [_candle(i) for i in range(n)]


def count_candles(conn, venue: str, symbol: str, start_ms: int, end_ms: int) -> int:
    """Helper de tests (antes en src sin llamadores: hallazgo 11 del design-reviewer)."""
    return conn.execute(
        "SELECT count(*) FROM candles WHERE venue = ? AND symbol = ? AND ts_ms >= ? AND ts_ms < ?",
        (venue, symbol, start_ms, end_ms),
    ).fetchone()[0]


@pytest.fixture
def conn(tmp_path):
    c = open_market_db(tmp_path / "market.db")
    yield c
    c.close()


def _count(conn) -> int:
    return count_candles(conn, "spot", "BTCUSDT", 0, 2**62)


# ---------------------------------------------------------------------------
# Escalado exacto (D6)
# ---------------------------------------------------------------------------


def _decimal_text(sign: bool, int_part: int, frac: str) -> str:
    text = str(int_part) + (f".{frac}" if frac else "")
    return f"-{text}" if sign else text


_frac = st.text(alphabet="0123456789", min_size=0, max_size=8)


@pytest.mark.slow
@given(sign=st.booleans(), int_part=st.integers(0, 10**12), frac=_frac)
def test_scaled_roundtrip_is_exact(sign, int_part, frac):
    """
    (a) Camino exacto: `Decimal(to_scaled(text)) / SCALE` reproduce el texto
    digito a digito. Es el camino de `iter_candles`, el que usa la Fase 4.
    """
    text = _decimal_text(sign, int_part, frac)
    n = to_scaled(text, field="x")
    back = Decimal(n).scaleb(-8)
    expected = Decimal(text)
    if expected == 0:
        expected = abs(expected)  # "-0": un entero no tiene cero con signo
    assert back == expected
    assert f"{back:.8f}" == f"{expected:.8f}"


@pytest.mark.slow
@settings(max_examples=150, deadline=None)
@given(int_part=st.integers(0, 9 * 10**10), frac=_frac)
def test_float_border_is_correctly_rounded(tmp_path_factory, int_part, frac):
    """
    (b) Borde a pandas: el float de `read_candles` es `float(Decimal(text))`,
    el float correctamente redondeado, mientras el entero escalado sea <= 2^53.
    Por encima, int64 -> float64 redondea antes de dividir: cota de 1 ulp.
    (El rango esta acotado por int64: 9e10 con 8 decimales ~ 9e18.)
    """
    text = _decimal_text(False, int_part, frac)
    n = to_scaled(text, field="x")
    if n == 0:
        n, text = 1, "0.00000001"
    conn = open_market_db(tmp_path_factory.mktemp("f") / "m.db")
    try:
        c = _candle(open=n, high=n, low=n, close=n, volume=n, quote_volume=n, taker_buy_volume=0)
        insert_candles(conn, "spot", "BTCUSDT", [c])
        got = read_candles(conn, "spot", "BTCUSDT", _T0, _T0 + _MIN)
    finally:
        conn.close()
    expected = float(Decimal(text))
    for col in ("open", "high", "low", "close", "volume", "quote_volume"):
        value = got[col].iloc[0]
        if n <= 2**53:
            assert value == expected, (col, text)
        else:
            assert abs(value - expected) <= math.ulp(expected), (col, text)


@pytest.mark.parametrize(
    "text,scaled",
    [
        ("-0.00000001", -1),
        ("-0.5", -50_000_000),
        ("-0.0001", -10_000),  # tasa de funding negativa tipica
        ("-12.3456789", -1_234_567_890),
        ("-0", 0),
        ("-0.00000000", 0),
    ],
)
def test_negative_values_keep_their_sign(text, scaled):
    """
    El signo es del numero entero, no de la parte entera: -0.5 no es 0.5.
    Solo el cero exacto pierde el signo, y -0 == 0.
    """
    n = to_scaled(text, field="rate")
    assert n == scaled
    assert Decimal(n).scaleb(-8) == Decimal(text)


def test_more_than_eight_decimals_is_rejected():
    with pytest.raises(CandleInvalid, match="mas de 8 decimales"):
        to_scaled("1.123456789", field="close")
    # ceros de mas no son decimales significativos
    assert to_scaled("1.1234567800", field="close") == 112_345_678


def test_rounding_is_opt_in_and_half_even():
    assert to_scaled("0.000000005", field="quote_volume", allow_rounding=True) == 0
    assert to_scaled("0.000000015", field="quote_volume", allow_rounding=True) == 2
    assert to_scaled("0.000000025", field="quote_volume", allow_rounding=True) == 2


@pytest.mark.parametrize("text", ["", "abc", "1,5", "NaN", "Infinity", "-inf"])
def test_non_numeric_text_is_rejected(text):
    with pytest.raises(CandleInvalid, match="close"):
        to_scaled(text, field="close")


# ---------------------------------------------------------------------------
# validate_candle
# ---------------------------------------------------------------------------


def test_valid_candle_passes():
    validate_candle(_candle())


def test_microsecond_timestamp_is_rejected_by_validate_and_by_check(conn):
    """El cambio a microsegundos de spot 2025 mal parseado falla en Python y en SQL."""
    bad = _candle(ts_ms=_T0 * 1000)
    with pytest.raises(CandleInvalid, match="microsegundos"):
        validate_candle(bad)
    with pytest.raises(sqlite3.IntegrityError, match="CHECK"):
        conn.execute(
            "INSERT INTO candles VALUES ('spot', 'BTCUSDT', '1m', ?, 1, 1, 1, 1, 0, 0, 0, 0, 0)", (bad.ts_ms,)
        )


def test_off_grid_timestamp_is_rejected():
    with pytest.raises(CandleInvalid, match="grilla"):
        validate_candle(_candle(ts_ms=_T0 + 1))


@pytest.mark.parametrize(
    "over",
    [{"high": 100 * SCALE}, {"low": 101 * SCALE}, {"low": 0, "open": 1, "close": 1}],
    ids=["high<close", "low>open", "low<=0"],
)
def test_ohlc_incoherent_is_rejected(over):
    with pytest.raises(CandleInvalid, match="OHLC"):
        validate_candle(_candle(**over))


@pytest.mark.parametrize(
    "over",
    [{"volume": -1, "taker_buy_volume": -2}, {"trades": -1}, {"taker_buy_volume": 11 * SCALE}],
)
def test_negative_or_inconsistent_volume_is_rejected(over):
    with pytest.raises(CandleInvalid):
        validate_candle(_candle(**over))


def test_float_field_is_rejected():
    """Un float colado en una vela es exactamente lo que D6 prohibe."""
    with pytest.raises(CandleInvalid, match="no es int"):
        validate_candle(_candle(close=105.0))


def test_bool_field_is_rejected():
    """bool es subclase de int: True se guardaria como 1e-8 (o como 1 trade)."""
    with pytest.raises(CandleInvalid, match="no es int"):
        validate_candle(_candle(trades=True))


@pytest.mark.parametrize("offset", [1_000, 30_000])
def test_timestamp_off_the_minute_grid_is_rejected(offset):
    """
    Si la validacion en Python se relaja, el CHECK lo ataja como IntegrityError,
    que no es error de serie y aborta sync_universe entero.
    """
    with pytest.raises(CandleInvalid, match="grilla"):
        validate_candle(_candle(ts_ms=_T0 + offset))


# Limites del CHECK de ts_ms: [2017-07-14, 2100-01-01).
_TS_MIN = 1_500_000_000_000
_TS_MAX = 4_102_444_800_000


@pytest.mark.parametrize(
    "ts,valid",
    [(_TS_MIN, True), (_TS_MIN - _MIN, False), (_TS_MAX - _MIN, True), (_TS_MAX, False)],
    ids=["min", "min-1m", "max-1m", "max"],
)
def test_timestamp_range_edges(ts, valid):
    if valid:
        validate_candle(_candle(ts_ms=ts))
    else:
        with pytest.raises(CandleInvalid, match="fuera de rango"):
            validate_candle(_candle(ts_ms=ts))


def test_taker_volume_edge():
    validate_candle(_candle(volume=10 * SCALE, taker_buy_volume=10 * SCALE))
    with pytest.raises(CandleInvalid, match="taker_buy_volume"):
        validate_candle(_candle(volume=10 * SCALE, taker_buy_volume=10 * SCALE + 1))


# ---------------------------------------------------------------------------
# insert_candles
# ---------------------------------------------------------------------------


def test_insert_and_count(conn):
    rep = insert_candles(conn, "spot", "BTCUSDT", _series(10), batch_size=3)
    assert (rep.inserted, rep.skipped_identical) == (10, 0)
    assert _count(conn) == 10


def test_insert_is_batched_in_one_transaction_per_batch(conn):
    """
    F1.2: una vela invalida en la posicion k de un lote deja cero filas de ese
    lote; los lotes previos si quedan.
    """
    candles = _series(7)
    candles[4] = replace(candles[4], high=1)  # lote 2 (indices 3..5), posicion 1
    with pytest.raises(CandleInvalid):
        insert_candles(conn, "spot", "BTCUSDT", candles, batch_size=3)
    assert _count(conn) == 3
    assert not conn.in_transaction


def test_conflict_rolls_back_the_whole_batch(conn):
    """
    La falla dentro del executemany: las filas nuevas previas al conflicto en
    el mismo lote tampoco quedan.
    """
    insert_candles(conn, "spot", "BTCUSDT", [_candle(5)])
    candles = _series(7)
    candles[5] = replace(candles[5], close=candles[5].close + 1)
    with pytest.raises(CandleConflict):
        insert_candles(conn, "spot", "BTCUSDT", candles, batch_size=3)
    stored = [c.ts_ms for c in iter_candles(conn, "spot", "BTCUSDT", 0, 2**62)]
    assert stored == [_T0 + i * _MIN for i in (0, 1, 2, 5)]
    assert not conn.in_transaction


def test_reinsert_identical_is_skipped(conn):
    candles = _series(10)
    insert_candles(conn, "spot", "BTCUSDT", candles, batch_size=4)
    rep = insert_candles(conn, "spot", "BTCUSDT", candles, batch_size=4)
    assert (rep.inserted, rep.skipped_identical) == (0, 10)
    assert _count(conn) == 10


def test_reingest_after_crash_is_idempotent(conn):
    """
    La atomicidad archivo/log sale de aca: si el proceso cae despues de los
    lotes y antes del log, la proxima corrida re-ingiere todo el archivo y no
    escribe nada nuevo. (El test con ingest_log va con sync_symbol, paso 7.)
    """
    candles = _series(10)
    insert_candles(conn, "spot", "BTCUSDT", candles[:6], batch_size=3)  # cae a mitad de archivo
    rep = insert_candles(conn, "spot", "BTCUSDT", candles, batch_size=3)
    assert (rep.inserted, rep.skipped_identical) == (4, 6)
    rep = insert_candles(conn, "spot", "BTCUSDT", candles, batch_size=3)  # cae despues de todos los lotes
    assert (rep.inserted, rep.skipped_identical) == (0, 10)


def test_reinsert_different_raises_conflict(conn):
    """Nunca REPLACE: un archivo corrupto no pisa datos buenos."""
    insert_candles(conn, "spot", "BTCUSDT", [_candle(0)])
    with pytest.raises(CandleConflict, match=f"ts_ms={_T0}"):
        insert_candles(conn, "spot", "BTCUSDT", [_candle(0, volume=11 * SCALE)])
    assert next(iter_candles(conn, "spot", "BTCUSDT", _T0, _T0 + _MIN)) == _candle(0)


def test_duplicate_key_inside_batch_with_different_content_conflicts(conn):
    with pytest.raises(CandleConflict):
        insert_candles(conn, "spot", "BTCUSDT", [_candle(0), _candle(0, trades=4)])
    assert _count(conn) == 0


def test_series_are_independent(conn):
    insert_candles(conn, "spot", "BTCUSDT", [_candle(0)])
    rep = insert_candles(conn, "usdm_perp", "BTCUSDT", [_candle(0, close=100 * SCALE)])
    assert rep.inserted == 1


def test_insert_refuses_an_open_transaction(conn):
    conn.execute("BEGIN")
    with pytest.raises(RuntimeError, match="transaccion"):
        insert_candles(conn, "spot", "BTCUSDT", [_candle(0)])
    conn.rollback()


# ---------------------------------------------------------------------------
# Lectura
# ---------------------------------------------------------------------------


def test_read_range_is_half_open(conn):
    insert_candles(conn, "spot", "BTCUSDT", _series(10))
    a = read_candles(conn, "spot", "BTCUSDT", _T0, _T0 + 5 * _MIN)
    b = read_candles(conn, "spot", "BTCUSDT", _T0 + 5 * _MIN, _T0 + 10 * _MIN)
    assert len(a) == len(b) == 5
    assert len(pd.concat([a, b]).index.unique()) == 10
    assert count_candles(conn, "spot", "BTCUSDT", _T0, _T0 + 5 * _MIN) == 5
    assert len(list(iter_candles(conn, "spot", "BTCUSDT", _T0, _T0 + 5 * _MIN))) == 5


def test_read_returns_float_utc_open_labeled_index(conn):
    insert_candles(conn, "spot", "BTCUSDT", _series(3))
    df = read_candles(conn, "spot", "BTCUSDT", _T0, _T0 + 3 * _MIN)
    assert isinstance(df.index, pd.DatetimeIndex)
    assert str(df.index.tz) == "UTC"
    assert df.index[0] == pd.Timestamp("2024-03-15 00:00", tz="UTC")  # apertura, no cierre
    assert list(df.columns) == [
        "open",
        "high",
        "low",
        "close",
        "volume",
        "quote_volume",
        "trades",
        "taker_buy_volume",
        "taker_buy_quote_volume",
    ]
    assert df["trades"].dtype == np.int64
    assert all(df[c].dtype == np.float64 for c in df.columns if c != "trades")
    assert df["close"].iloc[1] == 105.00000001
    assert df["trades"].iloc[0] == 3


def test_read_empty_range_has_columns(conn):
    df = read_candles(conn, "spot", "BTCUSDT", _T0, _T0 + _MIN)
    assert df.empty
    assert "close" in df.columns
    assert str(df.index.tz) == "UTC"


def test_iter_candles_returns_ints(conn):
    candles = _series(3)
    insert_candles(conn, "spot", "BTCUSDT", candles)
    got = list(iter_candles(conn, "spot", "BTCUSDT", _T0, _T0 + 3 * _MIN))
    assert got == candles
    assert all(type(getattr(c, f)) is int for c in got for f in ("open", "close", "volume"))


def test_series_bounds(conn):
    assert series_bounds(conn, "spot", "BTCUSDT") is None
    insert_candles(conn, "spot", "BTCUSDT", _series(4))
    assert series_bounds(conn, "spot", "BTCUSDT") == (_T0, _T0 + 3 * _MIN)
    assert series_bounds(conn, "usdm_perp", "BTCUSDT") is None


# ---------------------------------------------------------------------------
# days_with_candles: que dias UTC tienen alguna vela (paso 2c)
# ---------------------------------------------------------------------------

_DAY = 86_400_000
_JAN1 = 1_704_067_200_000  # 2024-01-01 00:00 UTC


def _at(day: int, minute_of_day: int) -> Candle:
    """Una vela del dia `day` de enero de 2024 (1 = 1 de enero), en el minuto dado del dia UTC."""
    return _candle(0, ts_ms=_JAN1 + (day - 1) * _DAY + minute_of_day * _MIN)


def test_days_with_candles_lists_only_days_that_have_one(conn):
    insert_candles(conn, "spot", "BTCUSDT", [_at(1, 0), _at(1, 1), _at(3, 700), _at(5, 0)])
    got = days_with_candles(conn, "spot", "BTCUSDT", date(2024, 1, 1), date(2024, 2, 1))
    assert got == {date(2024, 1, 1), date(2024, 1, 3), date(2024, 1, 5)}


def test_days_with_candles_day_edges_belong_to_their_own_utc_day(conn):
    """00:00 abre el dia y 23:59 lo cierra; el 23:59 del dia anterior no cuenta para el siguiente."""
    insert_candles(conn, "spot", "BTCUSDT", [_at(2, 1439), _at(3, 0), _at(5, 1439), _at(6, 0)])
    got = days_with_candles(conn, "spot", "BTCUSDT", date(2024, 1, 1), date(2024, 1, 10))
    assert got == {date(2024, 1, 2), date(2024, 1, 3), date(2024, 1, 5), date(2024, 1, 6)}
    # una sola vela, a las 23:59, alcanza para que el dia no sea un dia entero sin velas
    assert days_with_candles(conn, "spot", "BTCUSDT", date(2024, 1, 2), date(2024, 1, 3)) == {
        date(2024, 1, 2)
    }
    # y la de las 23:59 de ayer no entra al rango que empieza hoy
    assert days_with_candles(conn, "spot", "BTCUSDT", date(2024, 1, 3), date(2024, 1, 4)) == {
        date(2024, 1, 3)
    }
    assert days_with_candles(conn, "spot", "BTCUSDT", date(2024, 1, 4), date(2024, 1, 5)) == set()


def test_days_with_candles_range_is_half_open(conn):
    insert_candles(conn, "spot", "BTCUSDT", [_at(1, 0), _at(2, 0), _at(3, 0)])
    got = days_with_candles(conn, "spot", "BTCUSDT", date(2024, 1, 2), date(2024, 1, 3))
    assert got == {date(2024, 1, 2)}
    assert days_with_candles(conn, "spot", "BTCUSDT", date(2024, 1, 2), date(2024, 1, 2)) == set()


def test_days_with_candles_does_not_mix_series(conn):
    insert_candles(conn, "spot", "BTCUSDT", [_at(1, 0)])
    insert_candles(conn, "usdm_perp", "BTCUSDT", [_at(2, 0)])
    insert_candles(conn, "spot", "ETHUSDT", [_at(3, 0)])
    args = (date(2024, 1, 1), date(2024, 1, 10))
    assert days_with_candles(conn, "spot", "BTCUSDT", *args) == {date(2024, 1, 1)}
    assert days_with_candles(conn, "usdm_perp", "BTCUSDT", *args) == {date(2024, 1, 2)}
    assert days_with_candles(conn, "spot", "ETHUSDT", *args) == {date(2024, 1, 3)}
    assert days_with_candles(conn, "usdm_perp", "ETHUSDT", *args) == set()


def test_days_with_candles_on_an_empty_store_and_a_reversed_range(conn):
    assert days_with_candles(conn, "spot", "BTCUSDT", date(2024, 1, 1), date(2024, 2, 1)) == set()
    with pytest.raises(ValueError, match="posterior"):
        days_with_candles(conn, "spot", "BTCUSDT", date(2024, 2, 1), date(2024, 1, 1))


def test_days_with_candles_probes_the_primary_key_index(conn):
    """Una busqueda por dia en el indice de la clave, no un recorrido de la serie."""
    plan = " ".join(
        r[3] for r in conn.execute("EXPLAIN QUERY PLAN " + _DAY_PROBE_SQL, ("spot", "BTCUSDT", 0, 1))
    )
    assert "PRIMARY KEY" in plan and "ts_ms>?" in plan and "ts_ms<?" in plan
    assert "SCAN" not in plan


# ---------------------------------------------------------------------------
# insert_new_rows: la unica copia de "insertar sin pisar y verificar conflicto"
# ---------------------------------------------------------------------------

_ROWS_DDL = "CREATE TABLE t (scope TEXT, k INTEGER, v INTEGER, PRIMARY KEY (scope, k))"
_ROWS_INSERT = "INSERT INTO t (scope, k, v) VALUES (?, ?, ?) ON CONFLICT DO NOTHING"
_ROWS_SELECT = "SELECT k, v FROM t WHERE scope = ? AND k >= ? AND k < ? ORDER BY k"


@pytest.fixture
def rows_conn(tmp_path):
    c = sqlite3.connect(tmp_path / "rows.db")
    c.execute(_ROWS_DDL)
    c.commit()
    yield c
    c.close()


def _insert_rows(conn, rows, scope=("a",)):
    conn.execute("BEGIN")
    try:
        return insert_new_rows(conn, _ROWS_INSERT, _ROWS_SELECT, scope, rows)
    finally:
        conn.commit()


def test_insert_new_rows_counts_new_and_identical(rows_conn):
    assert _insert_rows(rows_conn, [(1, 10), (2, 20)]) == (2, None)
    assert _insert_rows(rows_conn, [(1, 10), (2, 20), (3, 30)]) == (1, None)
    assert _insert_rows(rows_conn, []) == (0, None)


def test_insert_new_rows_reports_the_first_differing_row(rows_conn):
    _insert_rows(rows_conn, [(1, 10), (2, 20), (3, 30)])
    n_new, conflict = _insert_rows(rows_conn, [(1, 10), (2, 21), (3, 31), (4, 40)])
    assert n_new == 1
    assert conflict == RowConflict(key=2, stored=(2, 20), new=(2, 21))


def test_insert_new_rows_edges_of_the_reread_range(rows_conn):
    """El rango releido es [min, max + 1): la ultima clave del lote tambien se compara."""
    _insert_rows(rows_conn, [(1, 10), (5, 50)])
    _, conflict = _insert_rows(rows_conn, [(1, 10), (5, 51)])
    assert conflict == RowConflict(key=5, stored=(5, 50), new=(5, 51))
    _, conflict = _insert_rows(rows_conn, [(1, 11), (5, 50)])
    assert conflict == RowConflict(key=1, stored=(1, 10), new=(1, 11))


def test_insert_new_rows_duplicate_key_inside_the_batch(rows_conn):
    """Dos filas con la misma clave y distinto contenido en un mismo lote: conflicto."""
    _, conflict = _insert_rows(rows_conn, [(7, 70), (7, 71)])
    assert conflict == RowConflict(key=7, stored=(7, 70), new=(7, 71))


def test_insert_new_rows_is_scoped(rows_conn):
    _insert_rows(rows_conn, [(1, 10)], scope=("a",))
    assert _insert_rows(rows_conn, [(1, 99)], scope=("b",)) == (1, None)


def test_insert_new_rows_requires_the_callers_transaction(rows_conn):
    with pytest.raises(RuntimeError, match="transaccion"):
        insert_new_rows(rows_conn, _ROWS_INSERT, _ROWS_SELECT, ("a",), [(1, 10)])
    assert rows_conn.execute("SELECT count(*) FROM t").fetchone()[0] == 0
