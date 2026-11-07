"""
Config de una corrida del motor (`RunSpec`; FM.5, D7, D9, D10, D13, D15, D24, D36, D4.1, D4.2).

La unidad reproducible: la cuenta y sus aportes, los sleeves con sus
billeteras, el venue simulado, el riesgo de la corrida, el tamaño por defecto,
la ventana y las estrategias. El research la arma en codigo desde su
pre-registro; el YAML (`load_run`) es para corridas sueltas, y ahi las
estrategias se nombran por archivo.

Valida **solo lo que sale de la config**: una moneda de cuenta (D13), una
moneda en una billetera tiene un solo dueño (D9), los sleeves y sus
billeteras (D10), y la forma de la resolucion, el tope de participacion y
los perpetuos sin funding. Lo que depende de las specs del instrumento, de
los costos o de los datos lo validan `engine.validate.validate_run` y
`validate_data` antes del primer tick (`config` no importa `venue`).

Los instrumentos que la corrida nombra (`resolution.base_bar`,
`participation.no_volume`, `no_funding`) se escriben `"<mercado>:<simbolo>"`
y tienen que ser de alguna estrategia de la corrida: un nombre que no opera
nadie es una fila muerta.
"""

from __future__ import annotations

import re
from collections.abc import Iterator
from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Annotated, Final, Literal, get_args

import yaml
from pydantic import (
    AwareDatetime,
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    field_validator,
    model_validator,
)

from sr_aurum.config.loader import StrategyConfig, load_strategy_config
from sr_aurum.config.portfolio import PortfolioSpec
from sr_aurum.config.schema import ConfigDecimal, PositiveDecimal, SizingSpec, StrategySpec
from sr_aurum.domain.account import ACCOUNT_SLEEVE
from sr_aurum.domain.types import InstrumentId, Market

# Raiz del repo: las rutas relativas de `strategies` en un YAML de corrida se leen desde aca.
REPO_ROOT: Final = Path(__file__).resolve().parents[3]

# Orden de las billeteras dentro de un sleeve (D10): la primera recibe el resto del reparto.
WALLETS: Final[tuple[str, ...]] = get_args(Market)

_EPOCH: Final = datetime(1970, 1, 1, tzinfo=UTC)
_ONE_MS: Final = timedelta(milliseconds=1)
_HH_MM: Final = re.compile(r"([01][0-9]|2[0-3]):([0-5][0-9])")


def _parse_instrument(value: object) -> object:
    """`"spot:XAUUSD"` -> `InstrumentId("spot", "XAUUSD")`. Un mercado fuera del motor no carga."""
    if isinstance(value, InstrumentId):
        return value
    if not isinstance(value, str):
        raise ValueError(f"un instrumento se escribe '<mercado>:<simbolo>', llego {value!r}")
    market, sep, symbol = value.partition(":")
    if not sep or not symbol or ":" in symbol:
        raise ValueError(f"un instrumento se escribe '<mercado>:<simbolo>', llego {value!r}")
    if market not in WALLETS:
        raise ValueError(f"{value!r}: mercado {market!r} desconocido; validos: {list(WALLETS)}")
    return InstrumentId(market=market, symbol=symbol)  # type: ignore[arg-type]


NamedInstrument = Annotated[InstrumentId, BeforeValidator(_parse_instrument)]


def _no_repeats(where: str, items: list[InstrumentId]) -> list[InstrumentId]:
    repeated = sorted({f"{i.market}:{i.symbol}" for i in items if items.count(i) > 1})
    if repeated:
        raise ValueError(f"{where}: instrumentos repetidos {repeated}")
    return items


def _to_ms(dt: datetime) -> int:
    """Milisegundos UTC exactos (sin pasar por float). Una hora con fraccion de milisegundo no carga."""
    delta = dt - _EPOCH
    ms = delta // _ONE_MS
    if ms * _ONE_MS != delta:
        raise ValueError(f"{dt.isoformat()} tiene fracciones de milisegundo")
    return ms


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


# ---------------------------------------------------------------------------
# La cuenta (D13, D15)
# ---------------------------------------------------------------------------


class ContributionsSpec(_Strict):
    """Aportes programados: solo depositos (D15). `from` y `to` son fechas nominales, inclusivas."""

    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    amount: PositiveDecimal
    every: Literal["month"]
    day: int = Field(ge=1, le=28)
    at_utc: time
    from_: date = Field(alias="from")
    to: date

    @field_validator("at_utc", mode="before")
    @classmethod
    def _hh_mm(cls, raw: object) -> object:
        """`"HH:MM"` como texto: sin comillas, YAML 1.1 lee `12:30` como el entero 750."""
        if isinstance(raw, time):
            return raw
        if not isinstance(raw, str) or _HH_MM.fullmatch(raw) is None:
            raise ValueError(f'at_utc se escribe "HH:MM" entre comillas, llego {raw!r}')
        hours, minutes = raw.split(":")
        return time(int(hours), int(minutes))

    @model_validator(mode="after")
    def _ordered(self) -> ContributionsSpec:
        if self.from_ > self.to:
            raise ValueError(f"contributions: 'from' {self.from_} es posterior a 'to' {self.to}")
        return self


class AccountSpec(_Strict):
    """La moneda de la cuenta (una sola por corrida, D13), el capital inicial y los aportes."""

    quote: str
    initial: PositiveDecimal
    contributions: ContributionsSpec | None = None


# ---------------------------------------------------------------------------
# Sleeves (D10)
# ---------------------------------------------------------------------------


class SleeveSpec(_Strict):
    """Un sleeve: su parte de cada deposito y a que billeteras va (D10). Las partes suman 1."""

    weight: PositiveDecimal
    wallets: dict[Market, PositiveDecimal]

    @model_validator(mode="after")
    def _wallets_sum_1(self) -> SleeveSpec:
        if not self.wallets:
            raise ValueError("un sleeve tiene que decir a que billeteras va su plata ('wallets')")
        total = sum(self.wallets.values(), Decimal(0))
        if total != 1:
            raise ValueError(f"las partes de 'wallets' suman {total}, no 1")
        return self


# ---------------------------------------------------------------------------
# El venue simulado (D4.1, D4.2, D7, D12, D24)
# ---------------------------------------------------------------------------


class OptimisticFillSpec(_Strict):
    kind: Literal["optimistic"]


class PessimisticFillSpec(_Strict):
    kind: Literal["pessimistic"]
    penetration_bps: Annotated[ConfigDecimal, Field(ge=0)] = Decimal("5")
    stop_slippage_bps: Annotated[ConfigDecimal, Field(ge=0)] = Decimal("10")


FillModelSpec = Annotated[OptimisticFillSpec | PessimisticFillSpec, Field(discriminator="kind")]


class ResolutionSpec(_Strict):
    """
    Con que serie se resuelven las ordenes en reposo (D7): `default` para
    todos, salvo los que `base_bar` nombra, que van por vela base. Se escribe,
    no se infiere.
    """

    default: Literal["one_minute", "base_bar"]
    base_bar: list[NamedInstrument] = Field(default_factory=list)

    @model_validator(mode="after")
    def _check(self) -> ResolutionSpec:
        _no_repeats("resolution.base_bar", self.base_bar)
        if self.default == "base_bar" and self.base_bar:
            raise ValueError(
                "resolution: con default 'base_bar' todo se resuelve por vela base; 'base_bar' sobra"
            )
        return self


class ParticipationSpec(_Strict):
    """Tope de participacion (D4.2): `fraction` del volumen de los `window_minutes` anteriores."""

    fraction: PositiveDecimal = Decimal("0.10")
    window_minutes: int = Field(default=60, ge=1)
    no_volume: list[NamedInstrument] = Field(default_factory=list)

    @model_validator(mode="after")
    def _check(self) -> ParticipationSpec:
        if self.fraction > 1:
            raise ValueError(f"participation.fraction {self.fraction} pasa de 1")
        _no_repeats("participation.no_volume", self.no_volume)
        return self


class VenueRunSpec(_Strict):
    """
    El venue simulado de la corrida. `participation` se escribe siempre:
    `null` lo apaga. `no_funding` nombra los perpetuos que corren sin funding.
    """

    spec_book: Literal["real", "neutral"]
    cost_scenario: str
    fill_model: FillModelSpec
    resolution: ResolutionSpec
    participation: ParticipationSpec | None
    funding_pricing: Literal["candle_open", "mark_price"] = "candle_open"
    no_funding: list[NamedInstrument] = Field(default_factory=list)

    @model_validator(mode="after")
    def _check(self) -> VenueRunSpec:
        _no_repeats("venue.no_funding", self.no_funding)
        not_perp = sorted(f"{i.market}:{i.symbol}" for i in self.no_funding if i.market != "usdm_perp")
        if not_perp:
            raise ValueError(f"venue.no_funding nombra perpetuos; no lo son {not_perp}")
        return self


# ---------------------------------------------------------------------------
# Riesgo de la corrida (D19, D4.2, F4.6)
# ---------------------------------------------------------------------------


class ExposureCapSpec(_Strict):
    group: str
    max_fraction: PositiveDecimal


class RunRiskSpec(_Strict):
    """El colchon de entrada de USD-M (D19), los complementos de una entrada (D4.2) y los topes (F4.6)."""

    entry_buffer_bps: Annotated[ConfigDecimal, Field(ge=0)] = Decimal("50")
    max_complements: int = Field(ge=0)
    exposure_caps: list[ExposureCapSpec]

    @model_validator(mode="after")
    def _groups_once(self) -> RunRiskSpec:
        groups = [c.group for c in self.exposure_caps]
        repeated = sorted({g for g in groups if groups.count(g) > 1})
        if repeated:
            raise ValueError(f"risk.exposure_caps: grupos repetidos {repeated}")
        return self


class WindowSpec(_Strict):
    """La ventana operable: desde `trade_start` hasta `end` (exclusivo), en UTC."""

    trade_start: AwareDatetime
    end: AwareDatetime

    @model_validator(mode="after")
    def _ordered(self) -> WindowSpec:
        if not self.trade_start < self.end:
            raise ValueError(f"window: trade_start {self.trade_start} no es anterior a end {self.end}")
        _to_ms(self.trade_start)
        _to_ms(self.end)
        return self

    @property
    def trade_start_ms(self) -> int:
        return _to_ms(self.trade_start)

    @property
    def end_ms(self) -> int:
        return _to_ms(self.end)


# ---------------------------------------------------------------------------
# La corrida
# ---------------------------------------------------------------------------


def _owned(config: StrategySpec | PortfolioSpec) -> Iterator[tuple[str, str, str]]:
    """(mercado, simbolo, activo base) de cada instrumento que la estrategia opera."""
    if isinstance(config, PortfolioSpec):
        symbols = list(config.weights)
        if config.reserve is not None:
            symbols += [t.symbol for t in config.reserve.tranches]
        for symbol in dict.fromkeys(symbols):
            yield config.market, symbol, config.base_asset(symbol)
        return
    symbol = config.instrument_symbol if config.instrument_symbol is not None else config.asset + config.quote
    yield config.market, symbol, config.asset


class RunSpec(_Strict):
    """Una corrida del motor. `strategies` son las configs ya cargadas (`load_run` las lee por archivo)."""

    run_id: str
    account: AccountSpec
    sleeves: dict[str, SleeveSpec]
    venue: VenueRunSpec
    risk: RunRiskSpec
    default_sizing: SizingSpec | None = None
    window: WindowSpec
    liquidate_at_end: bool | None = None
    on_gap: Literal["raise", "allow"] = "raise"
    strategies: list[StrategyConfig]

    @model_validator(mode="after")
    def _check(self) -> RunSpec:
        problems: list[str] = []
        problems += self._check_strategies()
        problems += self._check_sleeves()
        problems += self._check_named_instruments()
        if problems:
            raise ValueError("RunSpec invalido:\n  - " + "\n  - ".join(problems))
        return self

    def _check_strategies(self) -> list[str]:
        problems = []
        if not self.strategies:
            return ["'strategies' no puede estar vacio"]
        ids = [s.strategy_id for s in self.strategies]
        repeated = sorted({i for i in ids if ids.count(i) > 1})
        if repeated:
            problems.append(f"strategy_id repetido {repeated}")
        # D13: una sola moneda de cuenta.
        for s in self.strategies:
            if s.quote != self.account.quote:
                problems.append(
                    f"'{s.strategy_id}' opera en {s.quote!r} y la moneda de la cuenta es "
                    f"{self.account.quote!r} (una sola por corrida, D13)"
                )
        # D9: cada (mercado, simbolo) y cada (mercado, activo base) tiene un solo dueño.
        by_symbol: dict[tuple[str, str], str] = {}
        by_base: dict[tuple[str, str], str] = {}
        for s in self.strategies:
            for market, symbol, base in _owned(s):
                for key, owners, what in (
                    ((market, symbol), by_symbol, f"el simbolo {symbol}"),
                    ((market, base), by_base, f"la moneda {base}"),
                ):
                    if key in owners and owners[key] != s.strategy_id:
                        problems.append(
                            f"{what} en {market} lo operan '{owners[key]}' y '{s.strategy_id}': "
                            f"una moneda en una billetera tiene un solo dueño (D9)"
                        )
                    owners.setdefault(key, s.strategy_id)
        return problems

    def _check_sleeves(self) -> list[str]:
        problems = []
        if not self.sleeves:
            return ["'sleeves' no puede estar vacio: sin sleeves propios, uno 'default' con sus billeteras"]
        if ACCOUNT_SLEEVE in self.sleeves:
            problems.append(f"el sleeve {ACCOUNT_SLEEVE!r} esta reservado para la cuenta (D10, D11)")
        total = sum((s.weight for s in self.sleeves.values()), Decimal(0))
        if total != 1:
            problems.append(f"los pesos de los sleeves suman {total}, no 1")
        operated: dict[str, set[str]] = {name: set() for name in self.sleeves}
        for s in self.strategies:
            if s.sleeve not in self.sleeves:
                problems.append(
                    f"'{s.strategy_id}' esta en el sleeve {s.sleeve!r}, que no existe; "
                    f"sleeves: {sorted(self.sleeves)}"
                )
                continue
            operated[s.sleeve].add(s.market)
        for name, sleeve in self.sleeves.items():
            funded = set(sleeve.wallets)
            idle = sorted(funded - operated[name])
            unfunded = sorted(operated[name] - funded)
            if idle:
                problems.append(
                    f"el sleeve {name!r} recibe caja en {idle}, donde no opera ninguna estrategia suya (D10)"
                )
            if unfunded:
                problems.append(
                    f"el sleeve {name!r} tiene estrategias en {unfunded} y no manda plata ahi (D10)"
                )
        return problems

    def _check_named_instruments(self) -> list[str]:
        operated = {
            InstrumentId(market=market, symbol=symbol)  # type: ignore[arg-type]
            for s in self.strategies
            for market, symbol, _ in _owned(s)
        }
        named = {
            "resolution.base_bar": self.venue.resolution.base_bar,
            "venue.no_funding": self.venue.no_funding,
        }
        if self.venue.participation is not None:
            named["participation.no_volume"] = self.venue.participation.no_volume
        problems = []
        for where, items in named.items():
            dead = sorted(f"{i.market}:{i.symbol}" for i in items if i not in operated)
            if dead:
                problems.append(f"{where} nombra instrumentos que ninguna estrategia opera: {dead}")
        return problems


def load_run(path: str | Path) -> RunSpec:
    """
    Carga un YAML de corrida. `strategies` es una lista de rutas a YAML de
    estrategia (relativas a la raiz del repo, o absolutas), cada una cargada
    con `load_strategy_config`.
    """
    raw = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise ValueError(f"{path}: se esperaba un mapping YAML en la raiz.")
    if "strategies" not in raw:
        raise ValueError(f"{path}: falta 'strategies', la lista de rutas a YAML de estrategia")
    paths = raw["strategies"]
    if not isinstance(paths, list) or not all(isinstance(p, str) for p in paths):
        raise ValueError(f"{path}: 'strategies' es una lista de rutas a YAML de estrategia, llego {paths!r}")
    raw["strategies"] = [load_strategy_config(REPO_ROOT / p) for p in paths]
    return RunSpec.model_validate(raw)
