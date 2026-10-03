"""
Huecos: enumeracion pura, clasificacion por contencion y reporte.
"""

from __future__ import annotations

import importlib
import inspect
import pkgutil
from datetime import date

import numpy as np
import pytest
from hypothesis import given
from hypothesis import strategies as st

import sr_aurum.data
from sr_aurum.data.candles import SCALE, Candle, insert_candles
from sr_aurum.data.gaps import (
    Gap,
    GapError,
    KnownGap,
    classify,
    find_gaps,
    gaps_for_series,
    render_gap_report,
    summarize_gaps,
)
from sr_aurum.data.manifest import UniverseEntry
from sr_aurum.data.schema import open_market_db

_STEP = 60_000
_T0 = 1_710_460_800_000  # 2024-03-15 00:00 UTC
_DAY = 86_400_000


# ---------------------------------------------------------------------------
# find_gaps
# ---------------------------------------------------------------------------


@pytest.mark.slow
@given(
    data=st.data(),
    n=st.integers(1, 200),
    step=st.sampled_from([60_000, 3_600_000]),
    base_k=st.integers(25_000_000, 26_000_000),
)
def test_find_gaps_partition(data, n, step, base_k):
    """
    presentes ∪ huecos == grilla del rango; huecos disjuntos, ordenados,
    maximales y con `missing` correcto. Rango con bordes dentro o fuera de la
    grilla, y presentes en cualquier patron (al inicio, al final, adyacentes).
    """
    start = base_k * step - data.draw(st.integers(0, step - 1), label="start_offset")
    end = (base_k + n) * step + data.draw(st.integers(-(step - 1), step - 1), label="end_offset")
    grid = [t for t in range(base_k * step - step, (base_k + n + 1) * step, step) if start <= t < end]
    mask = data.draw(st.lists(st.booleans(), min_size=len(grid), max_size=len(grid)), label="present")
    present = [t for t, keep in zip(grid, mask, strict=True) if keep]

    gaps = find_gaps(np.array(present, dtype=np.int64), step, start_ms=start, end_ms=end)

    missing_points = [t for g in gaps for t in range(g.start_ms, g.end_ms, step)]
    assert sorted(present + missing_points) == grid
    assert len(set(missing_points)) == len(missing_points)
    for g in gaps:
        assert g.missing == (g.end_ms - g.start_ms) // step > 0
    for a, b in zip(gaps, gaps[1:], strict=False):
        assert a.end_ms < b.start_ms  # ordenados y maximales: entre dos huecos hay al menos una vela


def test_head_and_tail_gaps_are_reported():
    ts = np.array([_T0 + 2 * _STEP, _T0 + 3 * _STEP])
    gaps = find_gaps(ts, _STEP, start_ms=_T0, end_ms=_T0 + 6 * _STEP)
    assert gaps == [Gap(_T0, _T0 + 2 * _STEP, 2), Gap(_T0 + 4 * _STEP, _T0 + 6 * _STEP, 2)]


def test_no_range_checks_only_between_first_and_last():
    ts = np.array([_T0, _T0 + _STEP, _T0 + 4 * _STEP])
    assert find_gaps(ts, _STEP) == [Gap(_T0 + 2 * _STEP, _T0 + 4 * _STEP, 2)]


def test_empty_series_with_range_is_one_gap():
    assert find_gaps(np.array([], dtype=np.int64), _STEP, start_ms=_T0, end_ms=_T0 + 3 * _STEP) == [
        Gap(_T0, _T0 + 3 * _STEP, 3)
    ]
    assert find_gaps(np.array([], dtype=np.int64), _STEP) == []


@pytest.mark.parametrize(
    "ts,kw,match",
    [
        ([_T0, _T0], {}, "duplicados"),
        ([_T0 + _STEP, _T0], {}, "desordenados"),
        ([_T0, _T0 + 1], {}, "grilla"),
        ([_T0], {"start_ms": _T0 + _STEP}, "anterior al rango"),
        ([_T0], {"end_ms": _T0}, "posterior al rango"),
    ],
)
def test_find_gaps_duplicate_or_off_grid_raises(ts, kw, match):
    """Corrupcion no es hueco: un duplicado no puede contarse como 'sin hueco'."""
    with pytest.raises(ValueError, match=match):
        find_gaps(np.array(ts, dtype=np.int64), _STEP, **kw)


def test_gap_error_carries_the_gaps():
    gaps = [Gap(_T0, _T0 + _STEP, 1)]
    err = GapError(gaps)
    assert err.gaps == gaps
    assert "1 velas faltantes" in str(err)


def test_no_fill_function_exists():
    """F1.6: ninguna funcion publica del paquete rellena huecos."""
    forbidden = ("fill", "interpolate", "ffill")
    offenders = []
    for mod_info in pkgutil.walk_packages(sr_aurum.data.__path__, "sr_aurum.data."):
        if mod_info.name.endswith("__main__"):
            continue
        mod = importlib.import_module(mod_info.name)
        for name, obj in inspect.getmembers(mod):
            if name.startswith("_") or not callable(obj):
                continue
            if any(word in name.lower() for word in forbidden):
                offenders.append(f"{mod_info.name}.{name}")
    assert offenders == []


# ---------------------------------------------------------------------------
# classify
# ---------------------------------------------------------------------------


def _kg(start, end, venue="spot", symbol="BTCUSDT", reason="mantenimiento"):
    return KnownGap(venue=venue, symbol=symbol, start_ms=start, end_ms=end, reason=reason)


def test_classify_requires_containment():
    """Un hueco de tres dias no lo explica un mantenimiento de dos horas."""
    big = Gap(_T0, _T0 + 3 * _DAY, 3 * 1440)
    small = Gap(_T0 + 60 * _STEP, _T0 + 90 * _STEP, 30)
    known = [_kg(_T0, _T0 + 120 * _STEP)]
    explained, unexplained = classify([big, small], known, venue="spot", symbol="BTCUSDT")
    assert [g for g, _ in explained] == [small]
    assert unexplained == [big]


def test_classify_edges_are_inclusive_containment():
    g = Gap(_T0, _T0 + 10 * _STEP, 10)
    explained, _ = classify([g], [_kg(_T0, _T0 + 10 * _STEP)], venue="spot", symbol="BTCUSDT")
    assert len(explained) == 1
    _, unexplained = classify([g], [_kg(_T0 + _STEP, _T0 + 10 * _STEP)], venue="spot", symbol="BTCUSDT")
    assert unexplained == [g]


def test_classify_applies_only_to_its_series_and_wildcards():
    g = Gap(_T0, _T0 + _STEP, 1)
    other_symbol = [_kg(_T0, _T0 + _DAY, symbol="ETHUSDT")]
    other_venue = [_kg(_T0, _T0 + _DAY, venue="usdm_perp")]
    wildcard = [_kg(_T0, _T0 + _DAY, symbol=None)]
    assert classify([g], other_symbol, venue="spot", symbol="BTCUSDT")[1] == [g]
    assert classify([g], other_venue, venue="spot", symbol="BTCUSDT")[1] == [g]
    assert classify([g], wildcard, venue="spot", symbol="BTCUSDT")[1] == []
    assert classify([g], wildcard, venue="usdm_perp", symbol="BTCUSDT")[1] == [g]


# ---------------------------------------------------------------------------
# Serie almacenada y reporte
# ---------------------------------------------------------------------------


def _candle(ts: int) -> Candle:
    return Candle(ts, 100 * SCALE, 110 * SCALE, 90 * SCALE, 105 * SCALE, SCALE, 100 * SCALE, 1, 0, 0)


@pytest.fixture
def conn(tmp_path):
    c = open_market_db(tmp_path / "market.db")
    yield c
    c.close()


def _store(conn, venue, symbol, minutes):
    insert_candles(conn, venue, symbol, [_candle(_T0 + m * _STEP) for m in minutes])


def test_gaps_for_series(conn):
    _store(conn, "spot", "BTCUSDT", [0, 1, 5])
    assert gaps_for_series(conn, "spot", "BTCUSDT", _T0, _T0 + 7 * _STEP) == [
        Gap(_T0 + 2 * _STEP, _T0 + 5 * _STEP, 3),
        Gap(_T0 + 6 * _STEP, _T0 + 7 * _STEP, 1),
    ]


def _entry(symbol, since, until=None, venue="spot"):
    return UniverseEntry(venue=venue, symbol=symbol, since=since, until=until)


_FULL_DAY = range(1440)
_D = date(2024, 3, 15)  # dia de _T0
_NEXT = date(2024, 3, 16)


def _two_gaps(conn):
    """Un dia con un hueco explicado de 10 velas (01:40) y uno sin explicar de 3 (08:20)."""
    minutes = [m for m in _FULL_DAY if not (100 <= m < 110 or 500 <= m < 503)]
    _store(conn, "spot", "BTCUSDT", minutes)
    return [_kg(_T0 + 100 * _STEP, _T0 + 110 * _STEP, reason="mantenimiento X")]


def test_summarize_separates_explained_and_unexplained(conn):
    known = _two_gaps(conn)
    (s,) = summarize_gaps(conn, [_entry("BTCUSDT", _D)], known, today=_NEXT)
    assert (s.first_ms, s.end_ms) == (_T0, _T0 + 1440 * _STEP)
    assert [(g.start_ms, g.missing) for g, _ in s.explained] == [(_T0 + 100 * _STEP, 10)]
    assert s.explained[0][1].reason == "mantenimiento X"
    assert [(g.start_ms, g.missing) for g in s.unexplained] == [(_T0 + 500 * _STEP, 3)]


def test_series_counts_explained_and_unexplained_gaps(conn):
    """La serie cuenta todos los huecos: 10 explicadas + 3 sin explicar = 13 (M32)."""
    (s,) = summarize_gaps(conn, [_entry("BTCUSDT", _D)], _two_gaps(conn), today=_NEXT)
    assert (s.n_gaps, s.n_missing) == (2, 13)


def test_series_without_data_has_no_first_candle(conn):
    (s,) = summarize_gaps(conn, [_entry("PAXGUSDC", date(2019, 1, 1))], [], today=_NEXT)
    assert s.first_ms is None
    assert (s.explained, s.unexplained, s.n_missing) == ([], [], 0)


def test_since_before_first_candle_is_not_a_gap(conn):
    """Los meses previos al listado no son hueco: el rango arranca en la primera vela."""
    _store(conn, "spot", "PAXGUSDT", _FULL_DAY)
    (s,) = summarize_gaps(conn, [_entry("PAXGUSDT", date(2019, 1, 1))], [], today=_NEXT)
    assert s.first_ms == _T0
    assert s.n_gaps == 0


def test_missing_tail_until_today_is_a_normal_gap(conn):
    """El diario de ayer no publicado es un hueco como cualquiera, sin tolerancia."""
    _store(conn, "spot", "BTCUSDT", _FULL_DAY)
    (s,) = summarize_gaps(conn, [_entry("BTCUSDT", _D)], [], today=date(2024, 3, 17))
    assert [(g.start_ms, g.end_ms, g.missing) for g in s.unexplained] == [(_T0 + _DAY, _T0 + 2 * _DAY, 1440)]


def test_until_bounds_the_checked_range(conn):
    _store(conn, "spot", "BTCUSDT", _FULL_DAY)
    (s,) = summarize_gaps(conn, [_entry("BTCUSDT", _D, until=_NEXT)], [], today=date(2024, 6, 1))
    assert (s.end_ms, s.n_gaps) == (_T0 + _DAY, 0)


def test_render_orders_sections_and_shows_since_next_to_first_candle(conn):
    """
    Un solo test del formato: sin datos, sin explicar, explicados y la tabla de
    series, en ese orden. La primera vela aparece al lado del since declarado:
    si los primeros meses reales se perdieron, tiene que verse.
    """
    known = _two_gaps(conn)
    universe = [_entry("BTCUSDT", date(2019, 1, 1)), _entry("PAXGUSDC", date(2019, 1, 1))]
    report = render_gap_report(summarize_gaps(conn, universe, known, today=_NEXT))
    i_nodata = report.index("## Series sin datos (1)")
    i_unexp = report.index("## Huecos sin explicar (1)")
    i_exp = report.index("## Huecos explicados (1)")
    i_series = report.index("## Series\n")
    assert i_nodata < i_unexp < i_exp < i_series
    assert "spot PAXGUSDC" in report[i_nodata:i_unexp]
    assert "2024-03-15 08:20" in report[i_unexp:i_exp] and "| 3 |" in report[i_unexp:i_exp]
    assert "mantenimiento X" in report[i_exp:i_series]
    btc = next(line for line in report.splitlines() if line.startswith("| spot | BTCUSDT | 2019-01-01 |"))
    assert "2024-03-15 00:00" in btc and btc.rstrip().endswith("| 2 | 13 |")
    paxg = next(line for line in report.splitlines() if line.startswith("| spot | PAXGUSDC |"))
    assert "sin datos" in paxg


def _three_gaps(conn):
    """Un dia con dos huecos sin explicar (01:40, 2 velas; 11:40, 1 vela) y uno explicado (05:00, 4 velas)."""
    minutes = [m for m in _FULL_DAY if not (100 <= m < 102 or 300 <= m < 304 or 700 <= m < 701)]
    _store(conn, "spot", "BTCUSDT", minutes)
    return [_kg(_T0 + 300 * _STEP, _T0 + 304 * _STEP, reason="mantenimiento Y")]


def test_summarize_keeps_every_unexplained_gap_of_a_series(conn):
    (s,) = summarize_gaps(conn, [_entry("BTCUSDT", _D)], _three_gaps(conn), today=_NEXT)
    assert [(g.start_ms, g.missing) for g in s.unexplained] == [
        (_T0 + 100 * _STEP, 2),
        (_T0 + 700 * _STEP, 1),
    ]
    assert [(g.start_ms, g.missing) for g, _ in s.explained] == [(_T0 + 300 * _STEP, 4)]


def _section_rows(report: str, header: str) -> list[str]:
    """Filas de datos de la tabla bajo `header`, sin encabezado ni separador."""
    lines = report.splitlines()
    i = lines.index(header)
    rows = []
    for line in lines[i + 1 :]:
        if line.startswith("## "):
            break
        if line.startswith("| ") and not line.startswith("| venue "):
            rows.append(line)
    return rows


def test_render_lists_every_unexplained_gap_one_row_each(conn):
    """El reporte no esconde huecos: una fila por hueco sin explicar, con sus fechas (GP8)."""
    summary = summarize_gaps(conn, [_entry("BTCUSDT", _D)], _three_gaps(conn), today=_NEXT)
    report = render_gap_report(summary)
    rows = _section_rows(report, "## Huecos sin explicar (2)")
    assert len(rows) == sum(len(s.unexplained) for s in summary) == 2
    assert rows == [
        "| spot | BTCUSDT | 2024-03-15 01:40 | 2024-03-15 01:42 | 2 |",
        "| spot | BTCUSDT | 2024-03-15 11:40 | 2024-03-15 11:41 | 1 |",
    ]


def test_render_headers_count_their_own_section(conn):
    """
    Con conteos distintos (2 sin explicar, 1 explicado) cada encabezado cuenta
    lo suyo (GP6). El fixture de un hueco de cada tipo no lo distingue.
    """
    report = render_gap_report(summarize_gaps(conn, [_entry("BTCUSDT", _D)], _three_gaps(conn), today=_NEXT))
    assert "## Huecos sin explicar (2)" in report
    assert "## Huecos explicados (1)" in report
    assert len(_section_rows(report, "## Huecos explicados (1)")) == 1


def test_render_header_with_unexplained_only(conn):
    """Dos sin explicar y ningun explicado: el encabezado dice 2, no 0 (GP6)."""
    _store(conn, "spot", "BTCUSDT", [m for m in _FULL_DAY if not (100 <= m < 102 or 700 <= m < 701)])
    report = render_gap_report(summarize_gaps(conn, [_entry("BTCUSDT", _D)], [], today=_NEXT))
    assert "## Huecos sin explicar (2)" in report
    assert "## Huecos explicados (0)" in report


def test_render_of_an_empty_summary():
    report = render_gap_report([])
    assert "## Series sin datos (0)" in report and "## Huecos sin explicar (0)" in report
