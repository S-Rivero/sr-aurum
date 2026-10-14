"""
Resampleo desde 1m y FrameCache.

El resampleo es donde esta fase puede introducir look-ahead sin que ningun
test de la Fase 0 lo vea: el guard de truncamiento cubre los indicadores
sobre un frame dado, no la construccion del frame. Por eso aca estan la
propiedad de prefijo, el descarte de la cola y la cabeza, y el guard de
`evaluate_tree` sobre frames resampleados de una historia truncada.
"""

from __future__ import annotations

import copy
import csv
import warnings
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
import yaml
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

import sr_aurum.data.resample as resample_mod
from sr_aurum.config.loader import resolve
from sr_aurum.config.schema import StrategySpec
from sr_aurum.data.candles import (
    SCALE,
    Candle,
    _candle_index,
    _exact_frame,
    _float_frame,
    insert_candles,
    read_candles,
    to_scaled,
)
from sr_aurum.data.gaps import GapError, find_gaps
from sr_aurum.data.resample import FrameCache, UnsupportedTimeframe, load_frames, resample
from sr_aurum.data.schema import open_market_db
from sr_aurum.data.timeframes import TIMEFRAMES, timeframe_ms
from sr_aurum.domain.series import ExactBars
from sr_aurum.pipeline.indicators import populate_indicators
from sr_aurum.rules.rule_classes import evaluate_tree

from .conftest import BINANCE_FIXTURES

_MIN = 60_000
_T0 = pd.Timestamp("2024-03-15 00:00", tz="UTC")
_COLS = [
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


def _synthetic(
    n: int, *, start: pd.Timestamp = _T0, seed: int = 0, drop: list[int] | None = None
) -> pd.DataFrame:
    """1m en enteros escalados (sumas exactas), random walk. `drop`: posiciones ausentes."""
    rng = np.random.default_rng(seed)
    close = (100 * SCALE + np.cumsum(rng.integers(-SCALE, SCALE, n))).astype(np.int64)
    open_ = np.concatenate([[close[0]], close[:-1]])
    spread = rng.integers(0, SCALE // 2, n)
    df = pd.DataFrame(
        {
            "open": open_,
            "high": np.maximum(open_, close) + spread,
            "low": np.minimum(open_, close) - spread,
            "close": close,
            "volume": rng.integers(1, 10 * SCALE, n),
            "quote_volume": rng.integers(1, 1000 * SCALE, n),
            "trades": rng.integers(1, 500, n),
            "taker_buy_volume": 0,  # se completa abajo: nunca mayor que volume
            "taker_buy_quote_volume": rng.integers(0, 100 * SCALE, n),
        },
        index=pd.date_range(start, periods=n, freq="1min", tz="UTC", name="ts"),
    )
    df["taker_buy_volume"] = df["volume"] // rng.integers(1, 5, n)
    if drop:
        df = df.drop(df.index[drop])
    return df


# ---------------------------------------------------------------------------
# F1.5: contra Binance
# ---------------------------------------------------------------------------


def _read_binance(tf: str) -> pd.DataFrame:
    path: Path = BINANCE_FIXTURES / f"BTCUSDT-{tf}-slice.csv"
    with path.open(encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    data = {c: [int(r[c]) if c == "trades" else to_scaled(r[c], field=c) for r in rows] for c in _COLS}
    index = pd.to_datetime([int(r["open_time"]) for r in rows], unit="ms", utc=True)
    return pd.DataFrame(data, index=pd.DatetimeIndex(index, name="ts")).astype(np.int64)


def test_binance_1m_fixture_is_complete():
    base = _read_binance("1m")
    assert len(base) == 2880
    assert base.index[0] == pd.Timestamp("2024-03-14 01:00", tz="UTC")
    assert find_gaps(base.index.as_unit("ms").asi8, _MIN) == []


@pytest.mark.parametrize(
    "tf,expected_labels,n_base",
    [
        ("1h", pd.date_range("2024-03-14 01:00", "2024-03-16 00:00", freq="1h", tz="UTC"), 60),
        # el bucket de 00:00 del 14 empieza a las 01:00 en el fixture: parcial, fuera.
        # el de 00:00 del 16 termina a las 00:59: en formacion, fuera.
        ("4h", pd.date_range("2024-03-14 04:00", "2024-03-15 20:00", freq="4h", tz="UTC"), 240),
        # el 14 arranca a las 01:00 y el 16 esta en formacion: solo se compara el 15.
        ("1d", pd.DatetimeIndex(["2024-03-15"], tz="UTC"), 1440),
    ],
)
def test_resample_matches_binance_1h_4h_1d(tf, expected_labels, n_base):
    """
    F1.5: igualdad EXACTA en enteros de todas las columnas contra las velas
    que publica Binance. Atrapa closed/label invertidos, ancla de origen mal y
    sumas de volumen hechas en float.
    """
    got = resample(_read_binance("1m"), tf)
    assert list(got.index) == list(expected_labels)
    assert (got["n_base"] == n_base).all()
    ref = _read_binance(tf).loc[got.index]
    pd.testing.assert_frame_equal(got[_COLS], ref[_COLS], check_names=False, check_freq=False)


# ---------------------------------------------------------------------------
# Propiedades: prefijo, cola, cabeza
# ---------------------------------------------------------------------------

_BASE = _synthetic(3 * 1440, drop=[5, 6, 7, 700, 1439, 1440, 2000])


@pytest.mark.slow
@settings(max_examples=60, deadline=None)
@given(t=st.integers(1, len(_BASE)), tf=st.sampled_from(["5m", "1h", "4h", "1d"]))
def test_resample_is_prefix_invariant(t, tf):
    """
    Invariante 1 aplicada al resampleo: `resample(base[:t])` es prefijo de
    `resample(base)`. Property porque el look-ahead depende de donde cae t
    dentro del bucket (y de los huecos).
    """
    full = resample(_BASE, tf)
    part = resample(_BASE.iloc[:t], tf)
    pd.testing.assert_frame_equal(part, full.iloc[: len(part)], check_freq=False)


def test_open_tail_bucket_is_dropped():
    """
    00:00 a 01:29: el bucket de las 01:00 esta en formacion y no existe en la
    salida. Con los 30 minutos que le faltan, aparece entero.
    """
    base = _synthetic(120)
    assert list(resample(base.iloc[:90], "1h").index) == [_T0]
    full = resample(base, "1h")
    assert list(full.index) == [_T0, _T0 + pd.Timedelta("1h")]
    assert full["n_base"].tolist() == [60, 60]


def test_open_tail_cannot_be_requested():
    """No hay parametro para pedir la vela en formacion (antes, drop_open_tail=False)."""
    with pytest.raises(TypeError):
        resample(_synthetic(90), "1h", drop_open_tail=False)


def test_partial_head_bucket_is_dropped():
    base = _synthetic(150, start=_T0 + pd.Timedelta("30min"))  # 00:30 .. 02:59
    assert list(resample(base, "1h").index) == [_T0 + pd.Timedelta("1h"), _T0 + pd.Timedelta("2h")]


def test_edges_are_decided_by_timestamp_not_n_base():
    """
    Un bucket con huecos pero con su primer y ultimo minuto esta cerrado; uno
    sin su ultimo minuto no, aunque tenga muchas velas.
    """
    base = _synthetic(180, drop=[10, 11, 12, 59 + 60 * 2])  # 3 buckets; el ultimo sin el minuto 59
    out = resample(base, "1h")
    assert list(out.index) == [_T0, _T0 + pd.Timedelta("1h")]
    assert out["n_base"].tolist() == [57, 60]


def test_partial_bucket_after_gap_has_n_base_lt_expected():
    base = _synthetic(120, drop=list(range(70, 118)))
    out = resample(base, "1h")
    assert out["n_base"].tolist() == [60, 12]


def test_empty_bucket_does_not_exist():
    """No NaN: un bucket sin velas no es una fila que un ffill convierta en precio."""
    base = _synthetic(240, drop=list(range(60, 120)))
    out = resample(base, "1h")
    assert list(out.index) == [_T0, _T0 + pd.Timedelta("2h"), _T0 + pd.Timedelta("3h")]
    assert not out.isna().any().any()


def test_aggregation_is_exact_on_integers():
    base = _synthetic(60)
    row = resample(base, "1h").iloc[0]
    assert row["open"] == base["open"].iloc[0]
    assert row["close"] == base["close"].iloc[-1]
    assert row["high"] == base["high"].max() and row["low"] == base["low"].min()
    for c in ("volume", "quote_volume", "trades", "taker_buy_volume", "taker_buy_quote_volume"):
        assert row[c] == base[c].sum()


@pytest.mark.parametrize("tf", ["1h", "4h", "1d"])
def test_resample_emits_no_warning(tf):
    """
    pandas avisa (RuntimeWarning) cuando `origin` no aplica, como con "1D"
    (dia calendario). Si alguien vuelve a "1D", este test falla.
    """
    base = _synthetic(3 * 1440)
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        resample(base, tf)


def test_base_timeframe_is_a_copy_with_n_base():
    base = _synthetic(10)
    out = resample(base, "1m")
    assert (out["n_base"] == 1).all()
    assert "n_base" not in base.columns


@pytest.mark.parametrize("tf", ["3d", "1w", "1M"])
def test_calendar_timeframes_are_rejected(tf):
    with pytest.raises(UnsupportedTimeframe):
        resample(_synthetic(10), tf)


def test_unknown_timeframe_and_bad_base_are_rejected():
    with pytest.raises(KeyError):
        resample(_synthetic(10), "1H")
    with pytest.raises(ValueError, match="UTC"):
        resample(_synthetic(10).tz_localize(None), "1h")
    with pytest.raises(ValueError, match="agregacion"):
        resample(_synthetic(10).assign(rsi=1.0), "1h")


@pytest.mark.parametrize("tf", ["1m", "5m", "1h"])
def test_off_grid_base_is_rejected(tf):
    """
    Una base corrida 30 s mete en la vela de 5m de las 00:05 (cierra 00:10) la
    vela de 1m de las 00:09:30, que cierra 00:10:30: look-ahead. resample y
    FrameCache son API publica y no pasan por el CHECK del store.
    """
    base = _synthetic(20, start=_T0 + pd.Timedelta("30s"))
    with pytest.raises(ValueError, match="grilla"):
        resample(base, tf)


def test_duplicate_minute_is_rejected():
    """Un minuto repetido sumaria su volumen dos veces. La PK del store lo impide; la API publica no."""
    base = _synthetic(10)
    dup = pd.concat([base.iloc[:5], base.iloc[4:]])
    with pytest.raises(ValueError, match="duplicados"):
        resample(dup, "5m")
    with pytest.raises(ValueError, match="duplicados"):
        FrameCache(dup)


def test_off_grid_base_is_rejected_by_frame_cache():
    with pytest.raises(ValueError, match="grilla"):
        FrameCache(_synthetic(20, start=_T0 + pd.Timedelta("30s")))


# ---------------------------------------------------------------------------
# FrameCache
# ---------------------------------------------------------------------------


def test_frame_cache_returns_independent_frames():
    cache = FrameCache(_synthetic(600))
    a = cache.get("1h")
    a["ema_21"] = 1.0
    assert "ema_21" not in cache.get("1h").columns


def test_frame_cache_resamples_once_per_tf(monkeypatch):
    calls: list[str] = []
    real = resample_mod.resample

    def counting(df, tf, **kw):
        calls.append(tf)
        return real(df, tf, **kw)

    monkeypatch.setattr(resample_mod, "resample", counting)
    cache = FrameCache(_synthetic(600))
    for _ in range(3):
        cache.frames(["1h", "4h"])
    assert sorted(calls) == ["1h", "4h"]


def test_frame_cache_base_range():
    assert FrameCache(_synthetic(10)).base_range == (
        int(_T0.value // 1_000_000),
        int(_T0.value // 1_000_000) + 10 * _MIN,
    )


# ---------------------------------------------------------------------------
# load_frames
# ---------------------------------------------------------------------------


def _store(conn, df: pd.DataFrame) -> None:
    candles = [Candle(int(ts.value // 1_000_000), *(int(row[c]) for c in _COLS)) for ts, row in df.iterrows()]
    insert_candles(conn, "spot", "BTCUSDT", candles)


@pytest.fixture
def conn(tmp_path):
    c = open_market_db(tmp_path / "market.db")
    yield c
    c.close()


_S = int(_T0.value // 1_000_000)


def test_load_frames_raises_on_gap_by_default(conn):
    _store(conn, _synthetic(120, drop=[30, 31]))
    with pytest.raises(GapError) as exc:
        load_frames(conn, "spot", "BTCUSDT", ["1h"], _S, _S + 120 * _MIN)
    assert [(g.start_ms, g.missing) for g in exc.value.gaps] == [(_S + 30 * _MIN, 2)]


def test_allow_returns_gaps(conn):
    _store(conn, _synthetic(120, drop=[30, 31]))
    cache = load_frames(conn, "spot", "BTCUSDT", ["1h"], _S, _S + 120 * _MIN, on_gap="allow")
    assert [g.missing for g in cache.gaps] == [2]
    assert cache.get("1h")["n_base"].tolist() == [58, 60]


@pytest.mark.parametrize("on_gap", ["Raise", "strict", "error", ""])
def test_load_frames_rejects_invalid_on_gap_on_a_range_with_gaps(conn, on_gap):
    """
    Un `on_gap` mal escrito no apaga el guard en silencio (LF6). Tiene que ser
    sobre un rango CON huecos: sin huecos, aceptar cualquier valor devolveria
    lo mismo y el test no distinguiria nada.
    """
    _store(conn, _synthetic(120, drop=[50]))
    with pytest.raises(ValueError, match="on_gap invalido") as exc:
        load_frames(conn, "spot", "BTCUSDT", ["1h"], _S, _S + 120 * _MIN, on_gap=on_gap)
    assert not isinstance(exc.value, GapError)


def test_range_wider_than_store_is_a_gap_at_head_and_tail(conn):
    """
    El store tiene los minutos 10 a 19 y se piden 0 a 29: faltan la cabeza y
    la cola. Sin el rango, find_gaps no los ve y se devuelve un frame mas
    corto sin error, aunque on_gap="raise" sea el default.
    """
    _store(conn, _synthetic(20).iloc[10:20])
    expected = [(_S, _S + 10 * _MIN, 10), (_S + 20 * _MIN, _S + 30 * _MIN, 10)]
    with pytest.raises(GapError) as exc:
        load_frames(conn, "spot", "BTCUSDT", ["5m"], _S, _S + 30 * _MIN)
    assert [(g.start_ms, g.end_ms, g.missing) for g in exc.value.gaps] == expected
    cache = load_frames(conn, "spot", "BTCUSDT", ["5m"], _S, _S + 30 * _MIN, on_gap="allow")
    assert [(g.start_ms, g.end_ms, g.missing) for g in cache.gaps] == expected


def test_load_frames_aligns_start_down_to_the_coarsest_bucket(conn):
    """
    Pedir desde las 05:17 con 1h y 4h carga desde las 04:00: el primer bucket
    de 4h entra entero en vez de descartarse por parcial (hallazgo 2).
    """
    _store(conn, _synthetic(12 * 60))  # 00:00 a 11:59
    cache = load_frames(
        conn, "spot", "BTCUSDT", ["1h", "4h"], _S + 5 * 60 * _MIN + 17 * _MIN, _S + 12 * 60 * _MIN
    )
    assert cache.base_range[0] == _S + 4 * 60 * _MIN
    assert list(cache.get("4h").index) == [_T0 + pd.Timedelta("4h"), _T0 + pd.Timedelta("8h")]
    assert cache.get("1h").index[0] == _T0 + pd.Timedelta("4h")


def test_load_frames_checks_gaps_over_the_aligned_range(conn):
    """El hueco entre el inicio alineado (04:00) y el pedido (05:17) cuenta: es lo que se lee."""
    _store(conn, _synthetic(12 * 60).iloc[5 * 60 :])  # desde las 05:00
    with pytest.raises(GapError) as exc:
        load_frames(conn, "spot", "BTCUSDT", ["4h"], _S + 5 * 60 * _MIN + 17 * _MIN, _S + 12 * 60 * _MIN)
    assert [(g.start_ms, g.missing) for g in exc.value.gaps] == [(_S + 4 * 60 * _MIN, 60)]


def test_load_frames_reads_float_and_validates_timeframes(conn):
    _store(conn, _synthetic(120))
    cache = load_frames(conn, "spot", "BTCUSDT", ["1h"], _S, _S + 120 * _MIN)
    assert cache.get("1h")["close"].dtype == np.float64
    with pytest.raises(UnsupportedTimeframe):
        load_frames(conn, "spot", "BTCUSDT", ["1w"], _S, _S + 120 * _MIN)


# ---------------------------------------------------------------------------
# OHLCV entero (FASE_2_DISENO.md, D5; paso 7)
# ---------------------------------------------------------------------------

_RESAMPLEABLE = [name for name, tf in TIMEFRAMES.items() if tf.pandas_freq is not None]
_EXACT = ["open", "high", "low", "close", "volume"]
_OHLC = ["open", "high", "low", "close"]


def _values(df: pd.DataFrame) -> np.ndarray:
    """La matriz que devuelve `_read_array`: columnas en el orden del store."""
    return df[_COLS].to_numpy(dtype=np.int64)


def _cache_from_ints(df: pd.DataFrame) -> FrameCache:
    """Lo que arma `load_frames` con una lectura, sin pasar por la base."""
    index = _candle_index(df.index.as_unit("ms").asi8)
    values = _values(df)
    return FrameCache(_float_frame(index, values), exact_base=_exact_frame(index, values))


def _random_ints(seed: int, n: int, start_min: int, drop: list[int], magnitude: int) -> pd.DataFrame:
    """1m al azar en enteros de 1e-8, de 1e-8 a ~10^magnitude, con huecos."""
    rng = np.random.default_rng(seed)
    scale = 10**magnitude
    close = rng.integers(1, scale, n, dtype=np.int64)
    open_ = rng.integers(1, scale, n, dtype=np.int64)
    high = np.maximum(open_, close) + rng.integers(0, scale, n, dtype=np.int64)
    low = np.maximum(np.minimum(open_, close) - rng.integers(0, scale, n, dtype=np.int64), 1)
    volume = rng.integers(0, 10**15, n, dtype=np.int64)
    df = pd.DataFrame(
        {
            "open": open_,
            "high": high,
            "low": low,
            "close": close,
            "volume": volume,
            "quote_volume": rng.integers(0, 10**15, n, dtype=np.int64),
            "trades": rng.integers(0, 500, n, dtype=np.int64),
            "taker_buy_volume": volume // 2,
            "taker_buy_quote_volume": rng.integers(0, 10**15, n, dtype=np.int64),
        },
        index=pd.date_range(
            _T0 + pd.Timedelta(minutes=start_min), periods=n, freq="1min", tz="UTC", name="ts"
        ),
    )
    keep = np.ones(n, dtype=bool)
    keep[[d for d in drop if d < n]] = False
    return df[keep]


_random_bases = st.builds(
    _random_ints,
    seed=st.integers(0, 2**32 - 1),
    n=st.integers(0, 3 * 1440),
    start_min=st.integers(0, 1440),
    drop=st.lists(st.integers(0, 3 * 1440), max_size=40),
    magnitude=st.integers(1, 15),
)


@pytest.mark.slow
@settings(max_examples=40, deadline=None, suppress_health_check=[HealthCheck.too_slow])
@given(df=_random_bases)
def test_exact_bars_match_float_frames_bitwise(df):
    """
    D5: para cada timeframe, `exact(tf)` tiene las mismas velas que `get(tf)` y
    su OHLC dividido por SCALE es BIT A BIT el del frame `float` de
    indicadores. Si alguno de los dos cambia, la reproduccion se desalinea.
    """
    cache = _cache_from_ints(df)
    for tf in _RESAMPLEABLE:
        exact, floats = cache.exact(tf), cache.get(tf)
        assert list(exact.columns) == _EXACT
        assert (exact.dtypes == np.int64).all()
        assert exact.index.equals(floats.index)
        assert exact.index.name == "ts"
        for c in _OHLC:
            got = (exact[c].to_numpy() / SCALE).view(np.uint64)
            assert np.array_equal(got, floats[c].to_numpy().view(np.uint64)), (tf, c)


@pytest.mark.slow
@settings(max_examples=40, deadline=None, suppress_health_check=[HealthCheck.too_slow])
@given(df=_random_bases)
def test_base_bar_is_the_aggregate_of_its_minutes(df):
    """
    D5, D7: cada vela de `exact(tf)` es el agregado de las velas de
    `exact("1m")` con etiqueta en `[L, L + dur)`, calculado aparte con enteros
    de Python. El venue baja de la vela base a sus minutos y se apoya en esto.
    """
    cache = _cache_from_ints(df)
    minutes = cache.exact("1m")
    assert minutes.equals(df[_EXACT])
    m_ms = minutes.index.as_unit("ms").asi8
    rows = [tuple(int(v) for v in r) for r in minutes[_EXACT].itertuples(index=False)]
    for tf in _RESAMPLEABLE:
        dur = timeframe_ms(tf)
        exact = cache.exact(tf)
        for label, bar in zip(exact.index.as_unit("ms").asi8, exact.itertuples(index=False), strict=True):
            inside = [rows[k] for k in np.flatnonzero((m_ms >= label) & (m_ms < label + dur))]
            assert inside, (tf, label)
            expected = (
                inside[0][0],
                max(r[1] for r in inside),
                min(r[2] for r in inside),
                inside[-1][3],
                sum(r[4] for r in inside),
            )
            assert tuple(int(v) for v in bar) == expected, (tf, label)


def test_exact_volume_overflow_raises():
    """
    D5: un volumen diario que no entra en `int64` levanta `OverflowError`, no
    da la vuelta. Justo debajo del limite, la suma es exacta.
    """
    near = 2**63 - 2**44  # por debajo de la cota del chequeo
    df = _synthetic(1440)
    df["taker_buy_volume"] = 0
    per_minute, rest = divmod(near, 1440)
    df["volume"] = np.int64(per_minute)
    df.iloc[0, df.columns.get_loc("volume")] = per_minute + rest
    cache = _cache_from_ints(df)
    assert int(cache.exact("1d")["volume"].iloc[0]) == near
    assert int(cache.exact("1h")["volume"].iloc[0]) == 60 * per_minute + rest

    wraps = df.copy()
    wraps.iloc[1, wraps.columns.get_loc("volume")] = per_minute + 2**44  # la suma exacta es 2**63
    cache = _cache_from_ints(wraps)
    cache.exact("1h")  # una hora entra
    with pytest.raises(OverflowError, match="1d"):
        cache.exact("1d")


def _read_candles_before_step_7(conn, venue, symbol, start_ms, end_ms) -> pd.DataFrame:
    """`read_candles` tal como estaba antes de extraer la lectura (paso 7), copiada literal."""
    from sr_aurum.data.candles import _SELECT_SQL, _VALUE_FIELDS, CANDLE_FIELDS

    rows = conn.execute(_SELECT_SQL, (venue, symbol, start_ms, end_ms)).fetchall()
    arr = np.array([tuple(r) for r in rows], dtype=np.int64).reshape(len(rows), len(CANDLE_FIELDS))
    index = pd.DatetimeIndex(pd.to_datetime(arr[:, 0], unit="ms", utc=True), name="ts")
    data: dict[str, np.ndarray] = {}
    for j, name in enumerate(_VALUE_FIELDS, start=1):
        col = arr[:, j]
        data[name] = col if name == "trades" else col / SCALE
    return pd.DataFrame(data, index=index)


def _assert_identical(got: pd.DataFrame, ref: pd.DataFrame) -> None:
    pd.testing.assert_frame_equal(got, ref, check_exact=True, check_freq=False)
    assert list(got.dtypes) == list(ref.dtypes)
    assert got.index.dtype == ref.index.dtype and got.index.name == ref.index.name
    for c in ref.columns:
        assert np.array_equal(got[c].to_numpy().view(np.uint64), ref[c].to_numpy().view(np.uint64)), c


def test_read_candles_output_unchanged(conn):
    """
    D5: la extraccion de la lectura no cambia ni un bit de `read_candles` ni de
    la base de 1m de `load_frames`: mismos valores, dtypes e indice.
    """
    df = _synthetic(300, drop=[3, 4, 200])
    df.iloc[7, df.columns.get_loc("high")] = 9_000_000 * SCALE + 12_345_678  # precio grande, ocho decimales
    _store(conn, df)
    for start, end in ((_S, _S + 300 * _MIN), (_S + 10 * _MIN, _S + 11 * _MIN), (_S, _S)):
        ref = _read_candles_before_step_7(conn, "spot", "BTCUSDT", start, end)
        _assert_identical(read_candles(conn, "spot", "BTCUSDT", start, end), ref)
    cache = load_frames(conn, "spot", "BTCUSDT", ["1m"], _S, _S + 300 * _MIN, on_gap="allow")
    ref = _read_candles_before_step_7(conn, "spot", "BTCUSDT", _S, _S + 300 * _MIN)
    _assert_identical(cache.get("1m").drop(columns="n_base"), ref)


@pytest.mark.parametrize("tf", ["1m", "1h", "4h"])
def test_exact_frames_feed_exact_bars(conn, tf):
    """
    Contrato con el paso 13: lo que devuelve `exact(tf)` de un cache de
    `load_frames` entra tal cual en `ExactBars.from_scaled_frame`, con el mismo
    entero que guardo el store.
    """
    df = _synthetic(8 * 60, drop=[100])
    _store(conn, df)
    cache = load_frames(conn, "spot", "BTCUSDT", [tf], _S, _S + 8 * 60 * _MIN, on_gap="allow")
    bars = ExactBars.from_scaled_frame(cache.exact(tf), timeframe_ms(tf))
    assert len(bars) == len(cache.get(tf)) > 0
    assert bars.duration_ms == timeframe_ms(tf)
    assert bars.volume is not None
    assert bars.labels[0] == _S
    first_minutes = df.loc[df.index < _T0 + pd.Timedelta(milliseconds=timeframe_ms(tf))]
    assert bars.ohlc(0) == (
        int(first_minutes["open"].iloc[0]),
        int(first_minutes["high"].max()),
        int(first_minutes["low"].min()),
        int(first_minutes["close"].iloc[-1]),
    )
    assert bars.volume_sum(0, 1) == int(first_minutes["volume"].sum())


def test_exact_needs_the_integer_base_and_matches_its_index():
    df = _synthetic(120)
    with pytest.raises(ValueError, match="OHLCV entero"):
        FrameCache(df.astype("float64") / SCALE).exact("1h")
    index = _candle_index(df.index.as_unit("ms").asi8)
    floats = _float_frame(index, _values(df))
    exact = _exact_frame(index, _values(df))
    with pytest.raises(TypeError, match="int64"):
        FrameCache(floats, exact_base=exact.astype({"close": "float64"}))
    with pytest.raises(ValueError, match="columnas"):
        FrameCache(floats, exact_base=exact[["open", "high", "low", "close"]])
    with pytest.raises(ValueError, match="indice"):
        FrameCache(floats, exact_base=exact.iloc[1:])
    with pytest.raises(UnsupportedTimeframe):
        FrameCache(floats, exact_base=exact).exact("1w")


def test_exact_returns_independent_frames():
    cache = _cache_from_ints(_synthetic(120))
    a = cache.exact("1h")
    a["extra"] = 1
    assert "extra" not in cache.exact("1h").columns


def test_load_frames_reads_the_store_once(conn, monkeypatch):
    """D5: el frame float y el OHLCV entero salen de una sola lectura."""
    _store(conn, _synthetic(120))
    calls = []
    real = resample_mod._read_array

    def counting(*args, **kw):
        calls.append(args[1:])
        return real(*args, **kw)

    monkeypatch.setattr(resample_mod, "_read_array", counting)
    cache = load_frames(conn, "spot", "BTCUSDT", ["1h"], _S, _S + 120 * _MIN)
    assert len(calls) == 1
    assert len(cache.exact("1h")) == len(cache.get("1h")) == 2


# ---------------------------------------------------------------------------
# Guard: backtest y live ven lo mismo (invariante 6)
# ---------------------------------------------------------------------------

_SMOKE = Path(__file__).resolve().parent.parent / "config" / "strategies" / "dev_smoke.yaml"


def _strategies():
    """dev_smoke (1h + 4h) y una variante con base 15m. Maquinaria, no estrategias."""
    raw = yaml.safe_load(_SMOKE.read_text(encoding="utf-8"))
    variant = copy.deepcopy(raw)
    variant["buy"]["children"][0]["children"][0]["params"]["timeframe"] = "15m"
    return [resolve(StrategySpec(**raw)), resolve(StrategySpec(**variant))]


_STRATS = _strategies()
_LIVE_BASE = (_synthetic(12 * 1440, seed=7).astype("float64") / SCALE).assign(
    trades=_synthetic(12 * 1440, seed=7)["trades"]
)
_LIVE_START = 9 * 1440  # despues del warmup de 4h


def _signals(strategy, base: pd.DataFrame) -> tuple[pd.Series, pd.Series]:
    timeframes = sorted({strategy.base_tf, *strategy.pipeline_reqs})
    dfs = FrameCache(base).frames(timeframes)
    populate_indicators(dfs, strategy.pipeline_reqs)
    return (
        evaluate_tree(strategy.buy, dfs, strategy.base_tf),
        evaluate_tree(strategy.sell, dfs, strategy.base_tf),
    )


_FULL = [_signals(s, _LIVE_BASE) for s in _STRATS]


@pytest.mark.slow
@settings(max_examples=25, deadline=None, suppress_health_check=[HealthCheck.too_slow])
@given(t=st.integers(_LIVE_START, len(_LIVE_BASE) - 1), which=st.sampled_from([0, 1]))
def test_evaluate_tree_on_truncated_frames_matches_full(t, which):
    """
    Evaluar sobre frames resampleados de `base[:t+1]` (lo que ve live en t) da
    lo mismo que sobre los frames de la historia completa (lo que ve el
    backtest), en todo el prefijo. Con la alineacion por `shift(1)` y el
    descarte de la cola, la ultima vela no coincidia.
    """
    buy_part, sell_part = _signals(_STRATS[which], _LIVE_BASE.iloc[: t + 1])
    buy_full, sell_full = _FULL[which]
    pd.testing.assert_series_equal(buy_part, buy_full.iloc[: len(buy_part)], check_freq=False)
    pd.testing.assert_series_equal(sell_part, sell_full.iloc[: len(sell_part)], check_freq=False)


def test_live_guard_is_not_vacuous():
    """Las senales del guard cambian de valor: el test compara algo."""
    since = _LIVE_BASE.index[_LIVE_START]
    for _buy, sell in _FULL:
        assert sell[sell.index >= since].nunique() == 2
