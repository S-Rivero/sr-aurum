"""
Modelos de config/data/*.yaml: rechazos en el borde.
"""

from __future__ import annotations

from datetime import date
from pathlib import Path

import pytest
from pydantic import ValidationError

from sr_aurum.data.candles import SCALE
from sr_aurum.data.external import DailyBar, ExternalFrequencyError, select_daily
from sr_aurum.data.manifest import (
    ExternalSeries,
    KnownGapEntry,
    UniverseEntry,
    load_external,
    load_known_gaps,
    load_universe,
)
from sr_aurum.data.timeframes import day_ms

_CONFIG = Path(__file__).resolve().parent.parent / "config" / "data"


def _write(tmp_path, text: str) -> Path:
    p = tmp_path / "known_gaps.yaml"
    p.write_text(text, encoding="utf-8")
    return p


# ---------------------------------------------------------------------------
# KnownGapEntry
# ---------------------------------------------------------------------------


def test_known_gap_loads_and_converts_to_ms(tmp_path):
    p = _write(
        tmp_path,
        "gaps:\n"
        "  - {venue: spot, symbol: BTCUSDT, start: 2024-03-15T00:00:00Z,"
        " end: 2024-03-15T01:30:00Z, reason: mantenimiento}\n"
        "  - {venue: null, symbol: null, start: 2024-03-16T00:00:00Z,"
        " end: 2024-03-16T00:01:00Z, reason: comodin}\n",
    )
    entries = load_known_gaps(p)
    k = entries[0].to_known_gap()
    assert (k.venue, k.symbol, k.start_ms, k.end_ms) == (
        "spot",
        "BTCUSDT",
        1_710_460_800_000,
        1_710_466_200_000,
    )
    assert entries[1].to_known_gap().venue is None


def test_naive_datetime_is_rejected(tmp_path):
    """Sin zona, PyYAML devuelve un datetime naive: interpretarlo local corre el rango."""
    p = _write(
        tmp_path,
        "gaps:\n  - {venue: spot, symbol: BTCUSDT, start: 2024-03-15 00:00:00,"
        " end: 2024-03-15 01:00:00, reason: x}\n",
    )
    with pytest.raises(ValidationError, match="UTC explicita"):
        load_known_gaps(p)


def test_non_utc_offset_is_rejected():
    with pytest.raises(ValidationError, match="UTC explicita"):
        KnownGapEntry(
            venue="spot",
            symbol="BTCUSDT",
            start="2024-03-15T00:00:00-03:00",
            end="2024-03-16T00:00:00Z",
            reason="x",
        )


def test_inverted_range_is_rejected():
    with pytest.raises(ValidationError, match="start"):
        KnownGapEntry(
            venue="spot",
            symbol="BTCUSDT",
            start="2024-03-15T01:00:00Z",
            end="2024-03-15T01:00:00Z",
            reason="x",
        )


def test_empty_reason_is_rejected():
    with pytest.raises(ValidationError, match="motivo"):
        KnownGapEntry(
            venue="spot",
            symbol="BTCUSDT",
            start="2024-03-15T00:00:00Z",
            end="2024-03-15T01:00:00Z",
            reason=" ",
        )


def test_unknown_venue_and_extra_keys_are_rejected(tmp_path):
    with pytest.raises(ValidationError):
        KnownGapEntry(
            venue="coinm", symbol=None, start="2024-03-15T00:00:00Z", end="2024-03-15T01:00:00Z", reason="x"
        )
    p = _write(
        tmp_path,
        "gaps:\n  - {venue: spot, symbol: BTCUSDT, start: 2024-03-15T00:00:00Z,"
        " end: 2024-03-15T01:00:00Z, reason: x, motivo: typo}\n",
    )
    with pytest.raises(ValidationError):
        load_known_gaps(p)


def test_duplicate_known_gap_is_rejected(tmp_path):
    line = (
        "  - {venue: spot, symbol: BTCUSDT, start: 2024-03-15T00:00:00Z,"
        " end: 2024-03-15T01:00:00Z, reason: x}\n"
    )
    with pytest.raises(ValueError, match="duplicado"):
        load_known_gaps(_write(tmp_path, "gaps:\n" + line + line))


def test_comments_only_file_is_empty(tmp_path):
    assert load_known_gaps(_write(tmp_path, "# nada todavia\n")) == []


# ---------------------------------------------------------------------------
# UniverseEntry (el loader llega en el paso 7)
# ---------------------------------------------------------------------------


def test_universe_entry_rejects_inverted_range():
    with pytest.raises(ValidationError, match="since"):
        UniverseEntry(venue="spot", symbol="BTCUSDT", since=date(2024, 1, 1), until=date(2024, 1, 1))


def test_universe_entry_rejects_extra_keys():
    with pytest.raises(ValidationError):
        UniverseEntry(venue="spot", symbol="BTCUSDT", since=date(2024, 1, 1), desde=date(2024, 1, 1))


def _universe_file(tmp_path, *lines: str) -> Path:
    p = tmp_path / "universe.yaml"
    p.write_text("\n".join(["series:", *lines]) + "\n", encoding="utf-8")
    return p


def test_universe_rejects_duplicates_and_inverted_ranges(tmp_path):
    p = _universe_file(
        tmp_path,
        "  - {venue: spot, symbol: BTCUSDT, since: 2020-01-01}",
        "  - {venue: spot, symbol: BTCUSDT, since: 2021-01-01}",
    )
    with pytest.raises(ValueError, match="duplicada"):
        load_universe(p)
    p = _universe_file(tmp_path, "  - {venue: spot, symbol: BTCUSDT, since: 2021-01-01, until: 2020-01-01}")
    with pytest.raises(ValidationError, match="since"):
        load_universe(p)


def test_same_symbol_in_two_venues_is_not_a_duplicate(tmp_path):
    p = _universe_file(
        tmp_path,
        "  - {venue: spot, symbol: BTCUSDT, since: 2020-01-01}",
        "  - {venue: usdm_perp, symbol: BTCUSDT, since: 2020-01-01}",
    )
    assert len(load_universe(p)) == 2


@pytest.mark.parametrize("symbol", ["btcusdt", "BTC", "BTC-USDT", "A" * 21])
def test_universe_symbol_domain_matches_the_schema(symbol):
    """El mismo dominio que el CHECK de candles: falla en la config, no en SQL."""
    with pytest.raises(ValidationError, match="simbolo"):
        UniverseEntry(venue="spot", symbol=symbol, since=date(2024, 1, 1))


# A4: isalnum aceptaba alfanumericos Unicode: "BTCUSDT" en ancho completo, una E
# con tilde, un digito arabe-indico. Todos pasaban el validador anterior.
_UNICODE_SYMBOLS = ["ＢＴＣＵＳＤＴ", "BTCUSDÉ", "BTC١USDT"]


@pytest.mark.parametrize("symbol", ["../../x", "../../BTCUSDT", "BTCUSDT\n", *_UNICODE_SYMBOLS])
def test_universe_symbol_is_ascii_without_path_characters(symbol):
    with pytest.raises(ValidationError, match="simbolo"):
        UniverseEntry(venue="spot", symbol=symbol, since=date(2024, 1, 1))


@pytest.mark.parametrize("length,valid", [(4, False), (5, True), (20, True), (21, False)])
def test_universe_symbol_length_edges(length, valid):
    """Los bordes del BETWEEN 5 AND 20 del CHECK de candles."""
    symbol = "A" * length
    if valid:
        UniverseEntry(venue="spot", symbol=symbol, since=date(2024, 1, 1))
    else:
        with pytest.raises(ValidationError, match="simbolo"):
            UniverseEntry(venue="spot", symbol=symbol, since=date(2024, 1, 1))


# ---------------------------------------------------------------------------
# YAML versionados
# ---------------------------------------------------------------------------


def test_shipped_yamls_load():
    """Un commit que deja un YAML de config/data roto no pasa."""
    load_known_gaps(_CONFIG / "known_gaps.yaml")
    universe = load_universe(_CONFIG / "universe.yaml")
    assert ("spot", "PAXGUSDT") in {(e.venue, e.symbol) for e in universe}
    external = {(e.source, e.symbol): e for e in load_external(_CONFIG / "external.yaml")}
    gold = external[("stooq", "XAUUSD")]
    assert (gold.role, gold.daily_since) == ("gold_validation", date(1969, 6, 2))


def test_shipped_universe_has_the_longer_history_of_sol_and_xrp():
    """A3 (EXPLORATORIO_DISENO.md, seccion 1.3): mas historia, en spot y en perpetuo."""
    since = {(e.venue, e.symbol): e.since for e in load_universe(_CONFIG / "universe.yaml")}
    assert {k: v for k, v in since.items() if k[1] in {"SOLUSDT", "XRPUSDT"}} == {
        ("spot", "SOLUSDT"): date(2021, 3, 1),
        ("usdm_perp", "SOLUSDT"): date(2021, 3, 1),
        ("spot", "XRPUSDT"): date(2020, 9, 1),
        ("usdm_perp", "XRPUSDT"): date(2020, 9, 1),
    }


# ---------------------------------------------------------------------------
# ExternalSeries
# ---------------------------------------------------------------------------


def _external_file(tmp_path, n_crossval: int, *extra: str) -> Path:
    lines = ["series:"]
    lines += [
        f"  - {{source: fred, symbol: S{i}, name: s, kind: price, role: crossval}}" for i in range(n_crossval)
    ]
    lines += list(extra)
    p = tmp_path / "external.yaml"
    p.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return p


def test_external_requires_at_least_15_crossval(tmp_path):
    """F1.9: el manifiesto lo asegura, no el codigo que lo consume."""
    assert len(load_external(_external_file(tmp_path, 15))) == 15
    with pytest.raises(ValueError, match="14 series crossval"):
        load_external(_external_file(tmp_path, 14))


def test_external_rejects_duplicates(tmp_path):
    p = _external_file(tmp_path, 15, "  - {source: fred, symbol: S0, name: otra, kind: price, role: control}")
    with pytest.raises(ValueError, match="duplicada"):
        load_external(p)


def test_unknown_source_rejected_by_manifest():
    with pytest.raises(ValidationError):
        ExternalSeries(source="stoq", symbol="XAUUSD", name="x", kind="price", role="crossval")


@pytest.mark.parametrize("symbol", ["../etc", "a/b", "a\\b", "", "X" * 33, "a..b"])
def test_external_symbol_cannot_escape_the_raw_dir(symbol):
    """El simbolo se usa en un nombre de archivo y en una URL."""
    with pytest.raises(ValidationError, match="simbolo externo"):
        ExternalSeries(source="stooq", symbol=symbol, name="x", kind="price", role="crossval")


@pytest.mark.parametrize("symbol", ["^SPX", "HG.F", "XAUUSD", "DGS10", "GC_F"])
def test_external_symbol_accepts_real_tickers(symbol):
    ExternalSeries(source="stooq", symbol=symbol, name="x", kind="price", role="crossval")


def test_external_max_gap_days_is_positive_and_defaults_to_10():
    assert (
        ExternalSeries(source="fred", symbol="X1", name="x", kind="price", role="crossval").max_gap_days == 10
    )
    with pytest.raises(ValidationError, match="positivo"):
        ExternalSeries(source="fred", symbol="X1", name="x", kind="price", role="crossval", max_gap_days=0)


def test_external_rejects_unknown_keys_in_a_series_and_at_the_root(tmp_path):
    """Una clave mal escrita (max_gap_dias) no se ignora dejando el default (CLI-X1, CLI-X2)."""
    p = _external_file(
        tmp_path, 15, "  - {source: fred, symbol: Z1, name: z, kind: price, role: control, max_gap_dias: 30}"
    )
    with pytest.raises(ValidationError, match="max_gap_dias"):
        load_external(p)
    p = _external_file(tmp_path, 15)
    p.write_text(p.read_text(encoding="utf-8") + "extra: 1\n", encoding="utf-8")
    with pytest.raises(ValidationError, match="extra"):
        load_external(p)


@pytest.mark.parametrize("field,value", [("kind", "ratio"), ("role", "trading")])
def test_external_kind_and_role_are_validated_on_load(field, value):
    """Fallan en la carga, no en el CHECK de SQLite en medio del sync (CLI-X3, CLI-X4)."""
    kw = dict(source="fred", symbol="X1", name="x", kind="price", role="crossval")
    kw[field] = value
    with pytest.raises(ValidationError, match=field):
        ExternalSeries(**kw)


def test_external_minimum_counts_only_crossval(tmp_path):
    """14 crossval mas otras series no llegan al minimo de 15 crossval (CLI-X10)."""
    others = [f"  - {{source: fred, symbol: C{i}, name: c, kind: price, role: control}}" for i in range(3)]
    with pytest.raises(ValueError, match="14 series crossval"):
        load_external(_external_file(tmp_path, 14, *others))


def test_publication_lag_defaults_to_one_and_zero_is_look_ahead():
    assert (
        ExternalSeries(
            source="fred", symbol="X1", name="x", kind="price", role="crossval"
        ).publication_lag_days
        == 1
    )
    with pytest.raises(ValidationError, match="look-ahead"):
        ExternalSeries(
            source="fred", symbol="X1", name="x", kind="price", role="crossval", publication_lag_days=0
        )


def test_shipped_weekly_series_have_lag_14_and_market_close_series_lag_1():
    """
    Lags conservadores, sin medir (seccion 11): 14 para las publicaciones
    semanales (H.10 de la Fed y EIA), 45 para el IPC mensual y 1 para los
    cierres de mercado.
    """
    lags = {e.symbol: e.publication_lag_days for e in load_external(_CONFIG / "external.yaml")}
    weekly = {
        "DEXUSEU",
        "DEXJPUS",
        "DEXUSUK",
        "DTWEXBGS",
        "DEXCAUS",
        "DEXSZUS",
        "DCOILWTICO",
        "DCOILBRENTEU",
        "DHHNGSP",
    }
    assert {s for s, lag in lags.items() if lag == 14} == weekly
    assert lags["CPIAUCSL"] == 45
    assert all(lag == 1 for s, lag in lags.items() if s not in weekly | {"CPIAUCSL"})
    assert "^SPX" not in lags  # renombrado por Stooq, ver external.yaml


def test_shipped_control_series_of_the_exploratorio():
    """
    S13 (EXPLORATORIO_DISENO.md, seccion 4): benchmarks de FRED como
    `control`, sin tocar el codigo. Ninguna cuenta como crossval.
    """
    external = {(e.source, e.symbol): e for e in load_external(_CONFIG / "external.yaml")}
    got = {
        s: (e.kind, e.role, e.daily_since, e.max_gap_days, e.publication_lag_days)
        for (src, s), e in external.items()
        if src == "fred" and s in {"SP500", "DTB3", "CPIAUCSL"}
    }
    assert got == {
        "SP500": ("price", "control", None, 10, 1),
        "DTB3": ("yield", "control", None, 10, 1),
        "CPIAUCSL": ("level", "control", None, 62, 45),
    }


def test_shipped_monthly_cpi_passes_the_frequency_check():
    """
    CPIAUCSL es mensual y va fechada el dia 1: el salto mas largo es de 31
    dias (enero a febrero, julio a agosto, diciembre a enero), dentro de su
    `max_gap_days`. Un mes faltante (59 a 62 dias) pasa: FRED no publico el
    de octubre de 2025. Dos seguidos (89 a 92 dias) no.
    """
    (cpi,) = [e for e in load_external(_CONFIG / "external.yaml") if e.symbol == "CPIAUCSL"]
    months = [date(y, m, 1) for y in range(1947, 2027) for m in range(1, 13)]
    bars = [DailyBar(day_ms(d), None, None, None, 100 * SCALE) for d in months]
    sel = select_daily(
        bars, series="fred:CPIAUCSL", daily_since=cpi.daily_since, max_gap_days=cpi.max_gap_days
    )
    assert (len(sel.bars), sel.rows_discarded) == (len(months), 0)
    one = [b for b in bars if b.date_ms != day_ms(date(2025, 10, 1))]
    sel = select_daily(one, series="fred:CPIAUCSL", daily_since=None, max_gap_days=cpi.max_gap_days)
    assert (len(sel.bars), sel.rows_discarded) == (len(months) - 1, 0)
    # El hueco mas largo de un solo mes es de 62 dias (julio y agosto): tambien pasa.
    july = [b for b in bars if b.date_ms != day_ms(date(2000, 8, 1))]
    assert len(select_daily(july, series="s", daily_since=None, max_gap_days=cpi.max_gap_days).bars) == len(
        july
    )
    two = [b for b in bars if b.date_ms not in (day_ms(date(2000, 6, 1)), day_ms(date(2000, 7, 1)))]
    with pytest.raises(ExternalFrequencyError, match="92 dias entre 2000-05-01 y 2000-08-01"):
        select_daily(two, series="fred:CPIAUCSL", daily_since=None, max_gap_days=cpi.max_gap_days)
