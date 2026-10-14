"""
Lo que el loop registra y que no es dinero (FASE_2_DISENO.md, seccion 3, `engine/records.py`; D18, D28, D32).

Tipos planos que comparten varios modulos de `engine`: el `OrderTag` que el
`OrderManager` guarda por `client_order_id` (lo que el motor sabe de una orden
y el exchange no), el registro de decisiones, las notas que unen cada fill con
su orden, la serie de valor cuota y el `LoopOutcome`, todo lo que el loop
entrega y con lo que se arma el resultado.

El motivo de cierre de un round trip sale del `OrderTag` de la orden que lo
cerro (por `FillNote`), no del `Fill` del libro.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from decimal import Decimal
from types import MappingProxyType
from typing import Final, Literal

from sr_aurum.domain.money import Amount, MoneyError
from sr_aurum.domain.types import Instant, InstrumentId
from sr_aurum.ledger.events import EVENT_TYPES, LedgerEvent

# Motivos de cierre de un round trip (D18): los del motor semilla mas los del catalogo de salidas y D33.
REASONS: Final[frozenset[str]] = frozenset(
    {
        "sl",
        "tp",
        "signal",
        "flip",
        "liq",
        "end",
        "floor",
        "floor_miss",
        "tp_miss",
        "trail",
        "ratchet",
        "unprotected",
    }
)

# Lo que una orden es, para el registro. Descriptivo: nadie despacha por este texto, pero un texto que no
# esta aca es un error de tipeo y se rechaza.
ORDER_INTENTS: Final[frozenset[str]] = frozenset(
    {
        "entry",
        "rung",
        "exit",
        "stop",
        "take_profit",
        "trailing",
        "complement",
        "rebalance_sell",
        "rebalance_buy",
        "close_all",
    }
)

Complement = Literal["none", "capped", "until_flat"]
# Que hace el OrderManager con un remanente (D4.2).
COMPLEMENTS: Final[frozenset[str]] = frozenset({"none", "capped", "until_flat"})


def _text(owner: str, name: str, value: object) -> str:
    if type(value) is not str or not value:
        raise ValueError(f"{owner}.{name} tiene que ser texto no vacio, llego {value!r}")
    return value


def _instant(owner: str, name: str, value: object) -> int:
    # `type(...) is int` rechaza bool y numpy.int64.
    if type(value) is not int:
        raise TypeError(f"{owner}.{name} tiene que ser int (ms UTC), llego {type(value).__name__}: {value!r}")
    return value


def _amount(owner: str, name: str, value: object) -> Decimal:
    if type(value) is not Decimal:
        raise MoneyError(f"{owner}.{name} tiene que ser Decimal, llego {type(value).__name__}: {value!r}")
    if not value.is_finite():
        raise MoneyError(f"{owner}.{name} no es finito: {value!r}")
    return value


def _member(owner: str, name: str, value: object, catalog: frozenset[str]) -> str:
    if value not in catalog:
        raise ValueError(f"{owner}.{name} desconocido: {value!r}. Validos: {sorted(catalog)}")
    return value  # type: ignore[return-value]


def _tuple_of(owner: str, name: str, value: object, kind: type) -> None:
    if type(value) is not tuple or any(type(item) is not kind for item in value):
        raise TypeError(f"{owner}.{name} tiene que ser una tupla de {kind.__name__}")


@dataclass(frozen=True, slots=True)
class OrderTag:
    """Lo que el motor sabe de una orden y el exchange no. Lo guarda el OrderManager por client_order_id."""

    strategy_id: str
    sleeve: str
    intent: str  # descriptivo, para el registro (ORDER_INTENTS). Nadie despacha por este texto
    # Que hace el OrderManager con un remanente (D4.2). Lo pone risk.plan: entrada "capped", salida
    # "until_flat", cartera y patas en reposo "none"
    complement: Complement
    reason: str | None  # motivo con el que cierra el round trip si esta orden lo cierra (REASONS)
    decided_at: Instant

    def __post_init__(self) -> None:
        owner = "OrderTag"
        _text(owner, "strategy_id", self.strategy_id)
        _text(owner, "sleeve", self.sleeve)
        _member(owner, "intent", self.intent, ORDER_INTENTS)
        _member(owner, "complement", self.complement, COMPLEMENTS)
        if self.reason is not None:
            _member(owner, "reason", self.reason, REASONS)
        _instant(owner, "decided_at", self.decided_at)


@dataclass(frozen=True, slots=True)
class LevelReport:
    """Un nivel de una entrada, en las dos unidades (D28)."""

    name: str  # "stop", "take_profit", "trail_activation", "rung_3"...
    price: Amount  # el nivel ya cuantizado
    on_margin: Amount  # fraccion de lo puesto que ese nivel gana o pierde, REALIZADA con el nivel cuantizado
    on_price: Amount  # fraccion del precio de referencia

    def __post_init__(self) -> None:
        owner = "LevelReport"
        _text(owner, "name", self.name)
        _amount(owner, "price", self.price)
        if self.price <= 0:
            raise MoneyError(f"LevelReport {self.name}: nivel no positivo {self.price}")
        _amount(owner, "on_margin", self.on_margin)
        _amount(owner, "on_price", self.on_price)


@dataclass(frozen=True, slots=True)
class DecisionRecord:
    at: Instant
    strategy_id: str
    instrument: InstrumentId | None
    # "entry", "skip", "reduce", "conflict", "superseded_by_exit", "move_stop", "move_favorable",
    # "floor_miss", "stop_move_rejected", "unprotected", "rebalance", "rebalance_incomplete"...
    kind: str
    levels: tuple[
        LevelReport, ...
    ]  # en una entrada: cada nivel en las dos unidades (D28); vacio si no aplica
    risk_of_capital: Amount | None  # en una entrada: margen x stop / capital de la estrategia (DM4)
    detail: tuple[tuple[str, str], ...]  # lo demas, en texto, para lectura humana: nadie lo parsea

    def __post_init__(self) -> None:
        owner = "DecisionRecord"
        _instant(owner, "at", self.at)
        _text(owner, "strategy_id", self.strategy_id)
        if self.instrument is not None and type(self.instrument) is not InstrumentId:
            raise TypeError(
                f"{owner}.instrument tiene que ser InstrumentId o None, llego {self.instrument!r}"
            )
        _text(owner, "kind", self.kind)
        _tuple_of(owner, "levels", self.levels, LevelReport)
        if self.risk_of_capital is not None:
            _amount(owner, "risk_of_capital", self.risk_of_capital)
        if type(self.detail) is not tuple:
            raise TypeError(f"{owner}.detail tiene que ser una tupla de pares de texto")
        for pair in self.detail:
            if type(pair) is not tuple or len(pair) != 2 or any(type(x) is not str for x in pair):
                raise TypeError(f"{owner}.detail: cada elemento es un par (texto, texto), llego {pair!r}")


@dataclass(frozen=True, slots=True)
class FillNote:
    """Une cada fill del diario con lo que el motor sabia de su orden."""

    trade_id: str
    client_order_id: str
    tag: OrderTag

    def __post_init__(self) -> None:
        _text("FillNote", "trade_id", self.trade_id)
        _text("FillNote", "client_order_id", self.client_order_id)
        if type(self.tag) is not OrderTag:
            raise TypeError(f"FillNote.tag tiene que ser OrderTag, llego {self.tag!r}")


@dataclass(frozen=True, slots=True)
class NavRow:
    """Una por tick."""

    label: Instant  # `tick.at` menos la duracion de la vela base mas chica de la corrida
    equity: Amount
    units: Amount

    def __post_init__(self) -> None:
        _instant("NavRow", "label", self.label)
        _amount("NavRow", "equity", self.equity)
        _amount("NavRow", "units", self.units)
        if self.units < 0:
            raise MoneyError(f"NavRow {self.label}: cuotas negativas {self.units}")


@dataclass(frozen=True)
class LoopOutcome:
    """Todo lo que el loop entrega; con esto y nada mas se arma el RunResult."""

    journal: tuple[LedgerEvent, ...]
    decisions: tuple[DecisionRecord, ...]
    fill_notes: tuple[FillNote, ...]
    nav: tuple[NavRow, ...]
    # Del motor: salteadas, reducidas, conflictos, anuladas por una salida, complementos, unprotected,
    # protection_crossed_at_fill (D33), rebalanceos incompletos, reintentos de compra de un rebalanceo
    counters: Mapping[str, int]
    ruined_at: Instant | None  # D32
    last_tick: Instant

    def __post_init__(self) -> None:
        owner = "LoopOutcome"
        if type(self.journal) is not tuple or any(type(e) not in EVENT_TYPES for e in self.journal):
            raise TypeError(f"{owner}.journal tiene que ser una tupla de eventos del libro")
        _tuple_of(owner, "decisions", self.decisions, DecisionRecord)
        _tuple_of(owner, "fill_notes", self.fill_notes, FillNote)
        _tuple_of(owner, "nav", self.nav, NavRow)
        counters = dict(self.counters)
        for key, value in counters.items():
            _text(owner, "counters", key)
            if type(value) is not int or value < 0:
                raise ValueError(
                    f"{owner}.counters[{key!r}] tiene que ser un int no negativo, llego {value!r}"
                )
        object.__setattr__(self, "counters", MappingProxyType(counters))
        if self.ruined_at is not None:
            _instant(owner, "ruined_at", self.ruined_at)
        _instant(owner, "last_tick", self.last_tick)
