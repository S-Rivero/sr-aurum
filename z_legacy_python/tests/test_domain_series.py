"""
Series de mercado exactas (FASE_2_DISENO.md, seccion 3 `domain/series.py`; D5, D12, D15; seccion 10, punto 4).

Velas sinteticas en enteros de 1e-8: ningun dato real.
"""

from __future__ import annotations

from decimal import Decimal

import numpy as np
import pandas as pd
import pytest

from sr_aurum.domain.money import MoneyError
from sr_aurum.domain.series import (
    NO_MARK_PRICE,
    CashPart,
    CashSchedule,
    ExactBars,
    FundingSeries,
    ScheduledCash,
)

D = Decimal
MIN_MS = 60_000
HOUR_MS = 3_600_000
T0 = 1_700_000_000_000 - (1_700_000_000_000 % HOUR_MS)  # una hora en punto
INT64_MAX = np.iinfo(np.int64).max


def _bars(labels, *, volume=True, duration_ms=MIN_MS, price=100 * 10**8) -> ExactBars:
    labels = np.asarray(labels, dtype=np.int64)
    n = labels.size
    base = np.full(n, price, dtype=np.int64) + np.arange(n, dtype=np.int64)
    return ExactBars(
        labels=labels,
        open=base,
        high=base + 10,
        low=base - 10,
        close=base + 1,
        volume=np.full(n, 10**8, dtype=np.int64) if volume else None,
        duration_ms=duration_ms,
    )


def _frame(labels_ms, **cols) -> pd.DataFrame:
    index = pd.DatetimeIndex(pd.to_datetime(np.asarray(labels_ms, dtype=np.int64), unit="ms", utc=True))
    return pd.DataFrame(cols, index=index)


# ---------------------------------------------------------------------------
# ExactBars
# ---------------------------------------------------------------------------


def test_exact_bars_accessors_return_python_ints():
    n = 4
    big = np.full(n, INT64_MAX // 2, dtype=np.int64)  # dos de estos ya no entran en int64
    price = np.full(n, 10**13, dtype=np.int64)  # 1e5 USDT en 1e-8
    bars = ExactBars(
        labels=np.arange(n, dtype=np.int64) * MIN_MS,
        open=price,
        high=price,
        low=price,
        close=price,
        volume=big,
        duration_ms=MIN_MS,
    )
    o, h, l, c = bars.ohlc(0)
    assert all(type(x) is int for x in (o, h, l, c))
    assert o * 10**8 == 10**21  # con numpy.int64 daria la vuelta callado
    total = bars.volume_sum(0, n)
    assert type(total) is int
    assert total == n * (INT64_MAX // 2) > INT64_MAX
    assert bars.volume_sum(1, 1) == 0


def test_span_selects_the_minutes_of_a_base_bar():
    # Tres horas de minutos, con un hueco de 5 minutos en la segunda.
    minutes = [
        t
        for t in range(T0, T0 + 3 * HOUR_MS, MIN_MS)
        if not T0 + HOUR_MS + 10 * MIN_MS <= t < T0 + HOUR_MS + 15 * MIN_MS
    ]
    fine = _bars(minutes)
    assert fine.span(T0, T0 + HOUR_MS) == (0, 60)
    i, j = fine.span(T0 + HOUR_MS, T0 + 2 * HOUR_MS)
    assert (i, j) == (60, 115)
    assert fine.labels[i] == T0 + HOUR_MS and fine.labels[j - 1] == T0 + 2 * HOUR_MS - MIN_MS
    assert fine.span(T0 + 2 * HOUR_MS, T0 + 3 * HOUR_MS) == (115, 175)
    # El extremo derecho es exclusivo y el izquierdo inclusivo, aunque caigan en medio de una vela.
    assert fine.span(T0 + 30_000, T0 + 2 * MIN_MS) == (1, 2)
    # Fuera de la serie y en el hueco: vacio, sin error.
    assert fine.span(T0 - HOUR_MS, T0) == (0, 0)
    assert fine.span(T0 + HOUR_MS + 10 * MIN_MS, T0 + HOUR_MS + 15 * MIN_MS) == (70, 70)
    assert fine.span(T0 + 5 * HOUR_MS, T0 + 6 * HOUR_MS) == (175, 175)
    assert all(type(x) is int for x in fine.span(T0, T0 + HOUR_MS))
    with pytest.raises(ValueError):
        fine.span(T0 + HOUR_MS, T0)
    with pytest.raises(TypeError):
        fine.span(np.int64(T0), T0 + HOUR_MS)


def test_ohlc_rejects_out_of_range_and_negative_indices():
    bars = _bars([T0, T0 + MIN_MS])
    assert bars.ohlc(1) == (100 * 10**8 + 1, 100 * 10**8 + 11, 100 * 10**8 - 9, 100 * 10**8 + 2)
    for bad in (-1, 2):
        with pytest.raises(IndexError):
            bars.ohlc(bad)
    with pytest.raises(TypeError):
        bars.ohlc(np.int64(0))
    with pytest.raises(IndexError):
        bars.volume_sum(1, 3)
    with pytest.raises(IndexError):
        bars.volume_sum(-1, 1)
    with pytest.raises(ValueError, match="volumen"):
        _bars([T0], volume=False).volume_sum(0, 1)


def test_exact_bars_validate_their_arrays():
    ok = _bars([T0, T0 + MIN_MS])
    assert len(ok) == 2
    with pytest.raises(ValueError, match="creciente"):
        _bars([T0 + MIN_MS, T0])
    with pytest.raises(ValueError, match="creciente"):
        _bars([T0, T0])
    with pytest.raises(TypeError):
        ExactBars(ok.labels, ok.open.astype(np.float64), ok.high, ok.low, ok.close, None, MIN_MS)
    with pytest.raises(ValueError, match="largo"):
        ExactBars(ok.labels, ok.open[:1], ok.high, ok.low, ok.close, None, MIN_MS)
    with pytest.raises(ValueError, match="largo"):
        ExactBars(ok.labels, ok.open, ok.high, ok.low, ok.close, ok.volume[:1], MIN_MS)
    for bad in (0, -MIN_MS):
        with pytest.raises(ValueError):
            ExactBars(ok.labels, ok.open, ok.high, ok.low, ok.close, None, bad)
    with pytest.raises(TypeError):
        ExactBars(ok.labels, ok.open, ok.high, ok.low, ok.close, None, float(MIN_MS))


def test_from_scaled_frame():
    labels = [T0, T0 + HOUR_MS]
    px = np.array([100 * 10**8, 101 * 10**8], dtype=np.int64)
    frame = _frame(
        labels, open=px, high=px + 5, low=px - 5, close=px + 1, volume=np.array([7, 9], dtype=np.int64)
    )
    bars = ExactBars.from_scaled_frame(frame, HOUR_MS)
    assert bars.labels.tolist() == labels
    assert bars.ohlc(1) == (101 * 10**8, 101 * 10**8 + 5, 101 * 10**8 - 5, 101 * 10**8 + 1)
    assert bars.volume_sum(0, 2) == 16
    assert bars.duration_ms == HOUR_MS
    # Copias de solo lectura: el frame puede cambiar despues sin tocar las velas.
    frame.iloc[0, 0] = 1
    assert bars.open[0] == 100 * 10**8
    with pytest.raises(ValueError):
        bars.open[0] = 1


def test_from_scaled_frame_without_volume_and_with_nullable_ints():
    labels = [T0, T0 + HOUR_MS]
    px = pd.array([100 * 10**8, 101 * 10**8], dtype="Int64")
    frame = _frame(labels, open=px, high=px, low=px, close=px.astype("int64"))
    bars = ExactBars.from_scaled_frame(frame, HOUR_MS)
    assert bars.volume is None
    assert bars.ohlc(0) == (100 * 10**8,) * 4
    with_na = _frame(labels, open=pd.array([None, 1], dtype="Int64"), high=px, low=px, close=px)
    with pytest.raises(ValueError, match="nulos"):
        ExactBars.from_scaled_frame(with_na, HOUR_MS)


def test_from_scaled_frame_rejects_the_float_frame():
    labels = [T0, T0 + HOUR_MS]
    px = np.array([100.0, 101.0])
    frame = _frame(labels, open=px, high=px, low=px, close=px, volume=px)
    with pytest.raises(TypeError, match="float"):
        ExactBars.from_scaled_frame(frame, HOUR_MS)
    ints = np.array([1, 2], dtype=np.int64)
    with pytest.raises(ValueError, match="faltan"):
        ExactBars.from_scaled_frame(_frame(labels, open=ints, high=ints, low=ints), HOUR_MS)


def test_from_scaled_frame_index():
    ints = np.array([1, 2], dtype=np.int64)
    by_ms = pd.DataFrame(
        {"open": ints, "high": ints, "low": ints, "close": ints}, index=pd.Index([T0, T0 + MIN_MS])
    )
    assert ExactBars.from_scaled_frame(by_ms, MIN_MS).labels.tolist() == [T0, T0 + MIN_MS]
    naive = pd.DataFrame(
        {"open": ints, "high": ints, "low": ints, "close": ints},
        index=pd.DatetimeIndex(pd.to_datetime([T0, T0 + MIN_MS], unit="ms")),
    )
    with pytest.raises(ValueError, match="UTC"):
        ExactBars.from_scaled_frame(naive, MIN_MS)
    sub_ms = pd.DataFrame(
        {"open": ints, "high": ints, "low": ints, "close": ints},
        index=pd.DatetimeIndex(pd.to_datetime(np.array([T0 * 10**6, T0 * 10**6 + 1]), unit="ns", utc=True)),
    )
    with pytest.raises(ValueError, match="milisegundo"):
        ExactBars.from_scaled_frame(sub_ms, MIN_MS)


# ---------------------------------------------------------------------------
# FundingSeries
# ---------------------------------------------------------------------------


def test_funding_series_marks_a_missing_mark_price_with_minus_one():
    at = np.array([T0, T0 + 8 * HOUR_MS], dtype=np.int64)
    rate = np.array([10_000, -5_000], dtype=np.int64)
    ok = FundingSeries(at, rate, np.array([NO_MARK_PRICE, 30_000 * 10**8], dtype=np.int64))
    assert ok.mark_price[0] == -1
    with pytest.raises(ValueError, match="0"):
        FundingSeries(at, rate, np.array([0, 30_000 * 10**8], dtype=np.int64))
    with pytest.raises(ValueError, match="creciente"):
        FundingSeries(at[::-1].copy(), rate, ok.mark_price)
    with pytest.raises(ValueError, match="largo"):
        FundingSeries(at, rate[:1], ok.mark_price)
    with pytest.raises(TypeError):
        FundingSeries(at, rate.astype(np.float64), ok.mark_price)


# ---------------------------------------------------------------------------
# Calendario de aportes
# ---------------------------------------------------------------------------


def _cash(ref, at, amount, parts, *, nominal_at=None) -> ScheduledCash:
    return ScheduledCash(
        ref=ref,
        at=at,
        nominal_at=at if nominal_at is None else nominal_at,
        market="spot",
        asset="USDT",
        amount=D(amount),
        parts=tuple(CashPart(s, D(a)) for s, a in parts),
    )


def test_scheduled_cash_parts_sum_exactly():
    m = _cash("schedule:1:spot", T0, "100", [("conservador", "75"), ("agresivo", "25")])
    assert sum(p.amount for p in m.parts) == m.amount
    with pytest.raises(MoneyError, match="suman"):
        _cash("schedule:1:spot", T0, "100", [("conservador", "75"), ("agresivo", "24.99999999")])
    with pytest.raises(ValueError, match="repetido"):
        _cash("schedule:1:spot", T0, "100", [("conservador", "50"), ("conservador", "50")])
    with pytest.raises(ValueError):
        _cash("schedule:1:spot", T0, "100", [])
    with pytest.raises(MoneyError):
        _cash("schedule:1:spot", T0, "0", [("conservador", "0")])
    with pytest.raises(MoneyError):
        CashPart("conservador", 75.0)  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="programada"):
        _cash("schedule:1:spot", T0, "100", [("conservador", "100")], nominal_at=T0 + 1)


def test_cash_schedule_by_ref():
    first = _cash("schedule:0:spot", T0, "1000", [("conservador", "1000")])
    a = _cash("schedule:1:spot", T0 + HOUR_MS, "100", [("conservador", "100")], nominal_at=T0 + 10)
    b = _cash("schedule:1:usdm_perp", T0 + HOUR_MS, "50", [("agresivo", "50")])
    schedule = CashSchedule((first, a, b))
    assert schedule.by_ref("schedule:1:spot") is a
    assert schedule.by_ref("schedule:1:usdm_perp") is b
    with pytest.raises(KeyError, match="schedule:0:spot"):  # el mensaje lista las conocidas
        schedule.by_ref("schedule:2:spot")
    assert not hasattr(schedule, "get")
    with pytest.raises(ValueError, match="desordenado"):
        CashSchedule((a, first))
    with pytest.raises(ValueError, match="repetida"):
        CashSchedule((first, first))
    assert CashSchedule(()).movements == ()
