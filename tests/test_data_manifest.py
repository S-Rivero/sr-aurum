"""
Modelos de config/data/*.yaml: rechazos en el borde.
"""

from __future__ import annotations

from datetime import date
from pathlib import Path

import pytest
from pydantic import ValidationError

from sr_aurum.data.manifest import KnownGapEntry, UniverseEntry, load_known_gaps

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


# ---------------------------------------------------------------------------
# YAML versionados
# ---------------------------------------------------------------------------


def test_shipped_yamls_load():
    """Un commit que deja un YAML de config/data roto no pasa."""
    load_known_gaps(_CONFIG / "known_gaps.yaml")
