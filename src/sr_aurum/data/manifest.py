"""
Modelos de los YAML de `config/data/`.

Config versionada, no estado: que series se mantienen, que huecos estan
explicados y que series externas se ingieren. Todo con `extra="forbid"`: una
clave mal escrita falla en la carga, no se ignora.
"""

from __future__ import annotations

import re
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Final, Literal

import yaml
from pydantic import BaseModel, ConfigDict, field_validator, model_validator

from sr_aurum.data.candles import SYMBOL_RE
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
        if not SYMBOL_RE.fullmatch(v):
            raise ValueError(f"simbolo invalido: {v!r} (mayusculas y digitos ASCII, 5 a 20)")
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


MIN_CROSSVAL: Final = 15  # F1.9: el manifiesto lo asegura, no el codigo que lo consume
DEFAULT_MAX_GAP_DAYS: Final = 10
DEFAULT_PUBLICATION_LAG_DAYS: Final = 1


class ExternalSeries(_Strict):
    """
    Una serie diaria externa. `daily_since` es desde cuando la serie es diaria
    (lo anterior se descarta y se cuenta); `max_gap_days`, el salto maximo en
    dias corridos dentro de la parte diaria; `publication_lag_days`, a los
    cuantos dias corridos esta disponible el dato fechado `d` (en `d + lag`,
    a las 00:00 UTC). Nunca 0: el cierre de `d` no se conoce al empezar `d`.
    """

    source: Literal["stooq", "fred", "csv"]
    symbol: str
    name: str
    kind: Literal["price", "yield", "level"]
    role: Literal["gold_validation", "crossval", "control"]
    daily_since: date | None = None
    max_gap_days: int = DEFAULT_MAX_GAP_DAYS
    publication_lag_days: int = DEFAULT_PUBLICATION_LAG_DAYS
    note: str = ""

    @field_validator("symbol")
    @classmethod
    def _symbol(cls, v: str) -> str:
        # Se usa en una URL (FRED) y en un nombre de archivo (Stooq): nada de
        # separadores de ruta ni "..".
        if not re.fullmatch(r"[A-Za-z0-9^._-]{1,32}", v) or ".." in v:
            raise ValueError(f"simbolo externo invalido: {v!r}")
        return v

    @field_validator("max_gap_days")
    @classmethod
    def _gap(cls, v: int) -> int:
        if v <= 0:
            raise ValueError(f"max_gap_days debe ser positivo: {v}")
        return v

    @field_validator("publication_lag_days")
    @classmethod
    def _lag(cls, v: int) -> int:
        if v < 1:
            raise ValueError(f"publication_lag_days tiene que ser al menos 1 (con 0 hay look-ahead): {v}")
        return v


class _ExternalFile(_Strict):
    series: list[ExternalSeries]


def load_external(path: str | Path) -> list[ExternalSeries]:
    """Carga `external.yaml`. Sin duplicados y con al menos 15 series `crossval` (F1.9)."""
    entries = _ExternalFile.model_validate(_read_yaml(path)).series
    seen: set[tuple[str, str]] = set()
    for e in entries:
        key = (e.source, e.symbol)
        if key in seen:
            raise ValueError(f"{path}: serie externa duplicada {key}")
        seen.add(key)
    n_crossval = sum(e.role == "crossval" for e in entries)
    if n_crossval < MIN_CROSSVAL:
        raise ValueError(f"{path}: {n_crossval} series crossval, F1.9 pide al menos {MIN_CROSSVAL}")
    return entries
