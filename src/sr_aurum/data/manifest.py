"""
Modelos de los YAML de `config/data/`.

Config versionada, no estado: que series se mantienen, que huecos estan
explicados y que series externas se ingieren. Todo con `extra="forbid"`: una
clave mal escrita falla en la carga, no se ignora.
"""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, ConfigDict, field_validator, model_validator

from sr_aurum.data.gaps import KnownGap

# Los mismos literales que config/schema.py usa en Market, declarados de nuevo
# a proposito: el paquete data no importa config (restriccion dura 2).
Venue = Literal["spot", "usdm_perp"]

_EPOCH = datetime(1970, 1, 1, tzinfo=UTC)
_MS = timedelta(milliseconds=1)


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class UniverseEntry(_Strict):
    venue: Venue
    symbol: str
    since: date
    until: date | None = None  # exclusivo
    note: str = ""

    @field_validator("symbol")
    @classmethod
    def _symbol(cls, v: str) -> str:
        # Mismo dominio que el CHECK de candles: que falle en la config, no en SQL.
        if v != v.upper() or not 5 <= len(v) <= 20 or not v.isalnum():
            raise ValueError(f"simbolo invalido: {v!r} (mayusculas, alfanumerico, 5 a 20)")
        return v

    @model_validator(mode="after")
    def _range(self) -> UniverseEntry:
        if self.until is not None and self.since >= self.until:
            raise ValueError(f"{self.venue} {self.symbol}: since {self.since} >= until {self.until}")
        return self


class KnownGapEntry(_Strict):
    """
    Un hueco conocido y su motivo. `end` es exclusivo, como en `Gap`.

    Las fechas tienen que llevar zona UTC explicita (`2024-03-15T00:00:00Z`).
    PyYAML lee `2024-03-15 00:00:00` como fecha sin zona; interpretarla como
    hora local de la maquina corre el rango tres horas en Buenos Aires.
    """

    venue: Venue | None
    symbol: str | None
    start: datetime
    end: datetime
    reason: str

    @field_validator("start", "end")
    @classmethod
    def _utc(cls, v: datetime) -> datetime:
        if v.tzinfo is None or v.utcoffset() != timedelta(0):
            raise ValueError(f"{v!r}: la fecha tiene que ser UTC explicita (sufijo Z)")
        return v

    @field_validator("reason")
    @classmethod
    def _reason(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("un hueco conocido necesita motivo")
        return v

    @model_validator(mode="after")
    def _range(self) -> KnownGapEntry:
        if self.start >= self.end:
            raise ValueError(f"start {self.start} >= end {self.end}")
        return self

    def to_known_gap(self) -> KnownGap:
        return KnownGap(
            venue=self.venue,
            symbol=self.symbol,
            start_ms=(self.start - _EPOCH) // _MS,
            end_ms=(self.end - _EPOCH) // _MS,
            reason=self.reason,
        )


class _UniverseFile(_Strict):
    series: list[UniverseEntry]


def load_universe(path: str | Path) -> list[UniverseEntry]:
    """Carga `universe.yaml`. Una serie (venue, symbol) aparece una sola vez."""
    entries = _UniverseFile.model_validate(_read_yaml(path)).series
    seen: set[tuple[str, str]] = set()
    for e in entries:
        key = (e.venue, e.symbol)
        if key in seen:
            raise ValueError(f"{path}: serie duplicada {key}")
        seen.add(key)
    return entries


class _KnownGapsFile(_Strict):
    gaps: list[KnownGapEntry] = []


def _read_yaml(path: str | Path) -> dict:
    raw = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    if raw is None:
        return {}
    if not isinstance(raw, dict):
        raise ValueError(f"{path}: se espera un mapeo en la raiz, no {type(raw).__name__}")
    return raw


def load_known_gaps(path: str | Path) -> list[KnownGapEntry]:
    """Carga `known_gaps.yaml`. Un archivo vacio (solo comentarios) es una lista vacia."""
    entries = _KnownGapsFile.model_validate(_read_yaml(path)).gaps
    seen: set[tuple] = set()
    for e in entries:
        key = (e.venue, e.symbol, e.start, e.end)
        if key in seen:
            raise ValueError(f"{path}: hueco conocido duplicado {key}")
        seen.add(key)
    return entries
