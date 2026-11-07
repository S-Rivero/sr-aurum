"""
Interfaz definitiva del venue (FASE_2_DISENO.md, seccion 3, `venue/base.py`; F2.1, F2.2 en la
firma, F2.4, F2.7, D17, D18 regla 4, D26, D29, D33, restriccion 3).

`SimulatedVenue` la implementa entera; `BinanceSpot` y `BinanceUsdm` (Fase 4)
la van a implementar sin que el loop cambie.

**Regla para toda implementacion (D33): un venue no decide.** Una operacion
que no termina bien sale como un ack o un `VenueOrderUpdate` con su motivo.
Ningun venue reintenta, recoloca ni cierra una posicion por su cuenta.
(Cancelar los `linked_entries` no es decidir: ejecuta lo que la lista nombro
al mandarla, D29.)

Lo que la interfaz NO lleva, porque es vocabulario del simulador o del motor y
un adaptador real tendria que inventarlo (D29): las fases de D7; el `OrderTag`
(lo guarda el `OrderManager` por `client_order_id`); el precio de referencia
del modelo, la marca de hueco de un fill y el maximo seguido por un trailing
(tablas laterales del `SimulatedVenue`); la duracion de la serie de
resolucion; el apalancamiento por orden (es del simbolo: `set_leverage`); y
las transferencias entre billeteras.

Sobre el orden de los eventos: el orden total es `seq`, y su hora (`at`) es no
decreciente. `poll` nunca devuelve dos veces el mismo evento ni saltea uno.

Lo que vive aca y en ningun otro lado:

- `would_trigger_immediately`: "un stop dispararia ya" (D18, regla 4). Lo usan
  el catalogo de salidas, `validate_order_list` y el venue simulado.
- `attached_level`: el nivel de una pata adjunta contra el precio del fill.
- `build_client_order_id` y `build_list_id`: los identificadores (D17).
"""

from __future__ import annotations

import hashlib
import json
from abc import ABC, abstractmethod
from collections.abc import Mapping
from dataclasses import dataclass
from decimal import Decimal
from enum import Enum
from types import MappingProxyType
from typing import Final, Literal

from sr_aurum.domain import money
from sr_aurum.domain.account import AccountSnapshot, PositionFoot, WalletTotal
from sr_aurum.domain.money import Amount, MoneyError, Rule
from sr_aurum.domain.types import Instant, InstrumentId, Market
from sr_aurum.venue.cost import Liquidity
from sr_aurum.venue.instruments import (
    MARKET_RULES,
    InstrumentSpec,
    OrderRejected,
    RejectReason,
    SpecBook,
    quantize_price,
    validate_trailing,
)

# ---------------------------------------------------------------------------
# Enumeraciones
# ---------------------------------------------------------------------------


class OrderType(Enum):
    MARKET = "MARKET"
    LIMIT = "LIMIT"
    STOP_MARKET = "STOP_MARKET"
    TRAILING_STOP = "TRAILING_STOP"


class TimeInForce(Enum):
    GTC = "GTC"
    IOC = "IOC"


class OrderStatus(Enum):
    NEW = "NEW"
    PARTIALLY_FILLED = "PARTIALLY_FILLED"
    FILLED = "FILLED"
    CANCELED = "CANCELED"
    EXPIRED = "EXPIRED"
    REJECTED = "REJECTED"


class ReplaceOutcome(Enum):
    """Los tres resultados de reemplazar una lista (D33)."""

    REPLACED = "replaced"  # la nueva esta en reposo y la vieja no
    REJECTED_OLD_INTACT = "rejected_old_intact"  # la nueva no entro; la vieja sigue en reposo
    REJECTED_OLD_LOST = "rejected_old_lost"  # la nueva no entro y la vieja ya no esta: sin proteccion


# ---------------------------------------------------------------------------
# Validaciones de forma (privadas)
# ---------------------------------------------------------------------------


def _amount(owner: str, name: str, value: object) -> Decimal:
    if type(value) is not Decimal:
        raise MoneyError(f"{owner}.{name} tiene que ser Decimal, llego {type(value).__name__}: {value!r}")
    if not value.is_finite():
        raise MoneyError(f"{owner}.{name} no es finito: {value!r}")
    return value


def _optional_amount(owner: str, name: str, value: object) -> Decimal | None:
    return None if value is None else _amount(owner, name, value)


def _positive(owner: str, name: str, value: object) -> Decimal:
    _amount(owner, name, value)
    if value <= 0:
        raise MoneyError(f"{owner}.{name} tiene que ser positivo, llego {value}")
    return value


def _non_negative(owner: str, name: str, value: object) -> Decimal:
    _amount(owner, name, value)
    if value < 0:
        raise MoneyError(f"{owner}.{name} no puede ser negativo, llego {value}")
    return value


def _int(owner: str, name: str, value: object) -> int:
    # `type(...) is int` rechaza bool y numpy.int64.
    if type(value) is not int:
        raise TypeError(f"{owner}.{name} tiene que ser int, llego {type(value).__name__}: {value!r}")
    return value


def _side(owner: str, value: object) -> int:
    if type(value) is not int or value not in (1, -1):
        raise ValueError(f"{owner}.side_sign tiene que ser +1 o -1, llego {value!r}")
    return value


def _text(owner: str, name: str, value: object) -> str:
    if type(value) is not str or not value:
        raise ValueError(f"{owner}.{name} tiene que ser texto no vacio, llego {value!r}")
    return value


def _bool(owner: str, name: str, value: object) -> bool:
    if type(value) is not bool:
        raise TypeError(f"{owner}.{name} tiene que ser bool, llego {value!r}")
    return value


def _kind(owner: str, name: str, value: object, kind: type) -> None:
    if type(value) is not kind:
        raise TypeError(f"{owner}.{name} tiene que ser {kind.__name__}, llego {value!r}")


def _optional_kind(owner: str, name: str, value: object, kind: type) -> None:
    if value is not None:
        _kind(owner, name, value, kind)


def _market(owner: str, value: object) -> None:
    if value not in MARKET_RULES:
        raise ValueError(f"{owner}: mercado desconocido {value!r}. Validos: {sorted(MARKET_RULES)}")


def _texts(owner: str, name: str, value: object) -> tuple[str, ...]:
    if type(value) is not tuple:
        raise TypeError(f"{owner}.{name} tiene que ser una tupla, llego {value!r}")
    for item in value:
        _text(owner, name, item)
    return value


# Que campos de precio lleva cada tipo de orden: un catalogo, no una rama por nombre.
# "required": tiene que venir; "optional": puede venir; "forbidden": no puede venir.
_Presence = Literal["required", "optional", "forbidden"]


@dataclass(frozen=True, slots=True)
class _TypeShape:
    price: _Presence  # precio limite
    trigger_price: _Presence  # STOP_MARKET: disparo; TRAILING_STOP: activacion (None: activa en reposo)
    trail_distance: _Presence
    post_only: bool  # admite post_only
    protection_leg: bool  # puede ser pata de proteccion (close_position, OrderList, AttachedLeg)
    # Lado de una pata de proteccion respecto del precio, desde la posicion (D29): "adverse" o "favorable".
    protection_side: Literal["adverse", "favorable"] | None
    level_rule: Rule | None  # la regla de redondeo de su nivel (DM1)


ORDER_TYPE_SHAPES: Final[Mapping[OrderType, _TypeShape]] = MappingProxyType(
    {
        OrderType.MARKET: _TypeShape("forbidden", "forbidden", "forbidden", False, False, None, None),
        OrderType.LIMIT: _TypeShape(
            "required", "forbidden", "forbidden", True, True, "favorable", Rule.LEVEL_FAVORABLE
        ),
        OrderType.STOP_MARKET: _TypeShape(
            "forbidden", "required", "forbidden", False, True, "adverse", Rule.LEVEL_ADVERSE
        ),
        OrderType.TRAILING_STOP: _TypeShape(
            "forbidden", "optional", "required", False, True, "favorable", Rule.LEVEL_FAVORABLE
        ),
    }
)

# En que mercados se puede comprar por monto en quote (D19).
QUOTE_AMOUNT_MARKETS: Final[frozenset[str]] = frozenset({"spot"})


def _shape(order_type: OrderType) -> _TypeShape:
    try:
        return ORDER_TYPE_SHAPES[order_type]
    except KeyError:
        raise KeyError(
            f"tipo de orden desconocido: {order_type!r}. Validos: {[t.name for t in ORDER_TYPE_SHAPES]}"
        ) from None


def _presence(owner: str, name: str, value: object, presence: _Presence, order_type: OrderType) -> None:
    if presence == "required" and value is None:
        raise ValueError(f"{owner}: una orden {order_type.name} exige {name}")
    if presence == "forbidden" and value is not None:
        raise ValueError(f"{owner}: una orden {order_type.name} no lleva {name} (llego {value})")
    if value is not None:
        _positive(owner, name, value)


# ---------------------------------------------------------------------------
# Ordenes y listas
# ---------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class AttachedLeg:
    """Pata de la proteccion que nace con el fill de la entrada (D29)."""

    type: OrderType  # STOP_MARKET, LIMIT o TRAILING_STOP
    # offset: fraccion del precio del fill, contra el fill (stop) o a favor (limite, activacion)
    offset: Amount | None
    level: Amount | None  # nivel absoluto (el stop de una escalera, D37). Exactamente uno de offset y level.
    # Ya cruzado contra el fill: la proteccion se rechaza, WOULD_TRIGGER_IMMEDIATELY (D33)
    trail_distance: Amount | None
    rule: Rule  # LEVEL_ADVERSE o LEVEL_FAVORABLE
    client_order_id: str
    post_only: bool

    def __post_init__(self) -> None:
        owner = "AttachedLeg"
        _kind(owner, "type", self.type, OrderType)
        shape = _shape(self.type)
        if not shape.protection_leg:
            raise ValueError(f"{owner}: {self.type.name} no puede ser pata de proteccion")
        if (self.offset is None) == (self.level is None):
            raise ValueError(
                f"{owner}: exactamente uno de offset y level (llego {self.offset}, {self.level})"
            )
        if self.offset is not None:
            _positive(owner, "offset", self.offset)
            if shape.protection_side == "adverse" and self.offset >= 1:
                raise MoneyError(f"{owner}: offset de un stop tiene que ser menor que 1, llego {self.offset}")
        if self.level is not None:
            _positive(owner, "level", self.level)
        _presence(owner, "trail_distance", self.trail_distance, shape.trail_distance, self.type)
        _kind(owner, "rule", self.rule, Rule)
        if self.rule is not shape.level_rule:
            raise ValueError(
                f"{owner}: una pata {self.type.name} redondea con {shape.level_rule.name}, "
                f"llego {self.rule.name}"
            )
        _text(owner, "client_order_id", self.client_order_id)
        _bool(owner, "post_only", self.post_only)
        if self.post_only and not shape.post_only:
            raise ValueError(f"{owner}: una pata {self.type.name} no admite post_only")


def _check_legs_shape(
    owner: str, sides: list[tuple[str, Literal["adverse", "favorable"] | None]]
) -> str | None:
    """Uno o dos, a lo sumo uno adverso y uno favorable (D29). Devuelve el motivo si no."""
    if not 1 <= len(sides) <= 2:
        return f"{owner}: una lista tiene una o dos patas, llego {len(sides)}"
    for cid, side in sides:
        if side is None:
            return f"{owner}: la pata {cid} no es de un tipo de proteccion"
    kinds = [side for _cid, side in sides]
    if len(kinds) != len(set(kinds)):
        return f"{owner}: dos patas del mismo lado del precio ({kinds[0]})"
    return None


@dataclass(frozen=True, slots=True)
class AttachedProtection:
    list_id: str
    legs: tuple[AttachedLeg, ...]  # mismas reglas que OrderList; todas con close_position
    # La misma regla que OrderList.linked_entries, y ademas: se cancelan si la entrada que lleva esta
    # proteccion termina sin haber llenado nada (vencida, rechazada o cancelada) o si esta proteccion
    # se rechaza al llenar la entrada (D29, D33).
    linked_entries: tuple[str, ...]

    def __post_init__(self) -> None:
        owner = f"AttachedProtection {self.list_id!r}"
        _text("AttachedProtection", "list_id", self.list_id)
        if type(self.legs) is not tuple or any(type(leg) is not AttachedLeg for leg in self.legs):
            raise TypeError(f"{owner}: legs tiene que ser una tupla de AttachedLeg")
        problem = _check_legs_shape(
            owner, [(leg.client_order_id, _shape(leg.type).protection_side) for leg in self.legs]
        )
        if problem is not None:
            raise ValueError(problem)
        ids = [leg.client_order_id for leg in self.legs]
        if len(ids) != len(set(ids)):
            raise ValueError(f"{owner}: client_order_id repetido entre las patas: {ids}")
        _texts(owner, "linked_entries", self.linked_entries)
        if len(set(self.linked_entries)) != len(self.linked_entries) or set(self.linked_entries) & set(ids):
            raise ValueError(
                f"{owner}: linked_entries repetidos o que nombran una pata: {self.linked_entries}"
            )


@dataclass(frozen=True, slots=True)
class OrderRequest:
    client_order_id: str
    instrument: InstrumentId
    side_sign: int  # +1 compra, -1 venta
    type: OrderType
    qty: Amount | None  # exactamente uno de qty, quote_amount y close_position
    quote_amount: Amount | None  # solo MARKET de compra en spot (D19)
    close_position: bool  # la cantidad es la posicion entera al disparar; solo en patas de proteccion (D29)
    price: Amount | None  # LIMIT
    trigger_price: Amount | None  # STOP_MARKET: disparo. TRAILING_STOP: activacion (None: activa en reposo)
    trail_distance: Amount | None  # TRAILING_STOP: fraccion del precio (0.01 = 1%)
    time_in_force: TimeInForce
    reduce_only: bool
    post_only: bool  # take profit maker
    attached: AttachedProtection | None  # proteccion que nace con el fill de esta entrada (D29)
    # Sin `leverage` (es del simbolo: set_leverage) y sin `tag` (no viaja al exchange: lo guarda el
    # OrderManager)

    def __post_init__(self) -> None:
        owner = f"OrderRequest {self.client_order_id!r}"
        _text("OrderRequest", "client_order_id", self.client_order_id)
        _kind(owner, "instrument", self.instrument, InstrumentId)
        _side(owner, self.side_sign)
        _kind(owner, "type", self.type, OrderType)
        shape = _shape(self.type)
        _bool(owner, "close_position", self.close_position)
        given = [
            name
            for name, present in (
                ("qty", self.qty is not None),
                ("quote_amount", self.quote_amount is not None),
                ("close_position", self.close_position),
            )
            if present
        ]
        if len(given) != 1:
            raise ValueError(
                f"{owner}: exactamente uno de qty, quote_amount y close_position, llego {given or 'ninguno'}"
            )
        if self.qty is not None:
            _positive(owner, "qty", self.qty)
        if self.quote_amount is not None:
            _positive(owner, "quote_amount", self.quote_amount)
            if (
                self.type is not OrderType.MARKET
                or self.side_sign != 1
                or self.instrument.market not in QUOTE_AMOUNT_MARKETS
            ):
                raise ValueError(
                    f"{owner}: quote_amount solo en una compra MARKET en {sorted(QUOTE_AMOUNT_MARKETS)} (D19)"
                )
        _presence(owner, "price", self.price, shape.price, self.type)
        _presence(owner, "trigger_price", self.trigger_price, shape.trigger_price, self.type)
        _presence(owner, "trail_distance", self.trail_distance, shape.trail_distance, self.type)
        _kind(owner, "time_in_force", self.time_in_force, TimeInForce)
        _bool(owner, "reduce_only", self.reduce_only)
        _bool(owner, "post_only", self.post_only)
        if self.post_only and not shape.post_only:
            raise ValueError(f"{owner}: una orden {self.type.name} no admite post_only")
        if self.close_position and not (shape.protection_leg and self.reduce_only):
            raise ValueError(f"{owner}: close_position solo en una pata de proteccion reduce_only (D29)")
        _optional_kind(owner, "attached", self.attached, AttachedProtection)
        if self.attached is not None and self.reduce_only:
            raise ValueError(f"{owner}: la proteccion adjunta va en una entrada, no en una orden reduce_only")


@dataclass(frozen=True, slots=True)
class OrderList:
    """
    El grupo de proteccion de una posicion. En spot bloquea el saldo una sola
    vez. La forma (una o dos patas, reduce_only, mismo lado, una adversa y una
    favorable) la valida `validate_order_list`, con los motivos del exchange:
    un venue recibe una lista mal formada y la rechaza con su ack.
    """

    list_id: str  # deterministico (D17)
    instrument: InstrumentId
    legs: tuple[OrderRequest, ...]  # 1 o 2, reduce_only, mismo side_sign; a lo sumo una del lado adverso
    # (STOP_MARKET) y una del favorable (LIMIT o TRAILING_STOP)
    # client_order_id de ordenes de ENTRADA en reposo (escalones). El venue las cancela cuando la posicion
    # del instrumento queda plana (flat_after_fill), por cualquier causa: una pata, una salida a mercado,
    # una liquidacion por precio o por funding. Cada una sale como VenueOrderUpdate CANCELED,
    # POSITION_GONE (D29)
    linked_entries: tuple[str, ...]

    def __post_init__(self) -> None:
        owner = f"OrderList {self.list_id!r}"
        _text("OrderList", "list_id", self.list_id)
        _kind(owner, "instrument", self.instrument, InstrumentId)
        if type(self.legs) is not tuple or any(type(leg) is not OrderRequest for leg in self.legs):
            raise TypeError(f"{owner}: legs tiene que ser una tupla de OrderRequest")
        _texts(owner, "linked_entries", self.linked_entries)


# ---------------------------------------------------------------------------
# Acks y estado de una orden
# ---------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class OrderAck:
    client_order_id: str
    status: OrderStatus
    reject_reason: RejectReason | None
    at: Instant

    def __post_init__(self) -> None:
        owner = f"OrderAck {self.client_order_id!r}"
        _text("OrderAck", "client_order_id", self.client_order_id)
        _kind(owner, "status", self.status, OrderStatus)
        _optional_kind(owner, "reject_reason", self.reject_reason, RejectReason)
        if self.status is OrderStatus.REJECTED and self.reject_reason is None:
            raise ValueError(f"{owner}: un rechazo lleva su motivo")
        _int(owner, "at", self.at)


@dataclass(frozen=True, slots=True)
class OrderListAck:
    list_id: str
    legs: tuple[OrderAck, ...]  # una lista entra entera o no entra

    def __post_init__(self) -> None:
        _text("OrderListAck", "list_id", self.list_id)
        if type(self.legs) is not tuple or any(type(a) is not OrderAck for a in self.legs):
            raise TypeError(f"OrderListAck {self.list_id!r}: legs tiene que ser una tupla de OrderAck")


@dataclass(frozen=True, slots=True)
class ReplaceAck:
    old_list_id: str
    outcome: ReplaceOutcome
    new: OrderListAck | None  # None si la nueva no entro
    reason: RejectReason | None
    at: Instant

    def __post_init__(self) -> None:
        owner = f"ReplaceAck {self.old_list_id!r}"
        _text("ReplaceAck", "old_list_id", self.old_list_id)
        _kind(owner, "outcome", self.outcome, ReplaceOutcome)
        _optional_kind(owner, "new", self.new, OrderListAck)
        _optional_kind(owner, "reason", self.reason, RejectReason)
        replaced = self.outcome is ReplaceOutcome.REPLACED
        if replaced != (self.new is not None):
            raise ValueError(f"{owner}: `new` va si y solo si la nueva entro ({self.outcome.name})")
        if replaced != (self.reason is None):
            raise ValueError(
                f"{owner}: un reemplazo rechazado lleva su motivo, uno hecho no ({self.outcome.name})"
            )
        _int(owner, "at", self.at)


@dataclass(frozen=True, slots=True)
class LeverageAck:
    instrument: InstrumentId
    leverage: int  # el vigente despues de la llamada
    accepted: bool
    reason: RejectReason | None
    at: Instant

    def __post_init__(self) -> None:
        owner = f"LeverageAck {self.instrument}"
        _kind(owner, "instrument", self.instrument, InstrumentId)
        if _int(owner, "leverage", self.leverage) < 1:
            raise ValueError(f"{owner}: leverage >= 1, llego {self.leverage}")
        _bool(owner, "accepted", self.accepted)
        _optional_kind(owner, "reason", self.reason, RejectReason)
        if self.accepted != (self.reason is None):
            raise ValueError(f"{owner}: un rechazo lleva su motivo, una aceptacion no")
        _int(owner, "at", self.at)


@dataclass(frozen=True, slots=True)
class OrderState:
    """Campos planos: lo que un exchange puede devolver de una orden. No contiene el pedido original."""

    client_order_id: str
    list_id: str | None
    instrument: InstrumentId
    side_sign: int
    type: OrderType
    status: OrderStatus
    qty: Amount | None  # None en una orden por monto o con close_position
    filled_qty: Amount
    avg_price: Amount | None
    price: Amount | None
    trigger_price: Amount | None
    trail_distance: Amount | None
    reduce_only: bool
    close_position: bool
    trailing_active: bool  # lo lee TakeProfitTrailing. Si Binance lo informa [VERIFICAR] (seccion 11)
    updated_at: Instant

    def __post_init__(self) -> None:
        owner = f"OrderState {self.client_order_id!r}"
        _text("OrderState", "client_order_id", self.client_order_id)
        if self.list_id is not None:
            _text(owner, "list_id", self.list_id)
        _kind(owner, "instrument", self.instrument, InstrumentId)
        _side(owner, self.side_sign)
        _kind(owner, "type", self.type, OrderType)
        _kind(owner, "status", self.status, OrderStatus)
        for name in ("qty", "avg_price", "price", "trigger_price", "trail_distance"):
            _optional_amount(owner, name, getattr(self, name))
        _non_negative(owner, "filled_qty", self.filled_qty)
        for name in ("reduce_only", "close_position", "trailing_active"):
            _bool(owner, name, getattr(self, name))
        _int(owner, "updated_at", self.updated_at)


# ---------------------------------------------------------------------------
# Eventos: lo que el venue reporta
# ---------------------------------------------------------------------------
# Todo Decimal, todo con hora real, todo con el flujo de dinero (D26, cambio a).
# Ningun evento lleva la fase del simulador ni datos que solo existen en el: el orden es `seq`.

_LIQUIDITIES: Final[frozenset[str]] = frozenset({"maker", "taker"})
_CASH_KINDS: Final[frozenset[str]] = frozenset({"deposit", "withdrawal"})


def _header(owner: str, seq: object, at: object) -> None:
    if _int(owner, "seq", seq) < 0:
        raise ValueError(f"{owner}: seq no negativo, llego {seq}")
    _int(owner, "at", at)


@dataclass(frozen=True, slots=True)
class VenueFill:
    seq: int  # orden de emision, estrictamente creciente por venue
    trade_id: str
    client_order_id: str
    instrument: InstrumentId
    side_sign: int
    qty: Amount
    price: Amount
    quote_qty: Amount  # monto en quote del fill, ya redondeado (DM1). Binance: quoteQty
    realized_pnl: Amount  # USD-M: PnL realizado de este fill, con signo; 0 si abre o aumenta. Spot: 0
    margin_delta: Amount  # USD-M: variacion del margen aislado (+ al abrir, - al reducir). Spot: 0.
    # Binance no lo trae por fill: el adaptador lo deriva [VERIFICAR] (seccion 11)
    commission: Amount  # >= 0
    commission_asset: str
    liquidity: Liquidity
    order_qty: Amount | None  # None en una orden por monto o con close_position
    order_quote_amount: Amount | None
    order_filled: bool  # con este fill la orden quedo FILLED
    at: Instant

    def __post_init__(self) -> None:
        owner = f"VenueFill {self.trade_id!r}"
        _header(owner, self.seq, self.at)
        _text("VenueFill", "trade_id", self.trade_id)
        _text(owner, "client_order_id", self.client_order_id)
        _kind(owner, "instrument", self.instrument, InstrumentId)
        _side(owner, self.side_sign)
        _positive(owner, "qty", self.qty)
        _positive(owner, "price", self.price)
        _positive(owner, "quote_qty", self.quote_qty)
        _amount(owner, "realized_pnl", self.realized_pnl)
        _amount(owner, "margin_delta", self.margin_delta)
        _non_negative(owner, "commission", self.commission)
        _text(owner, "commission_asset", self.commission_asset)
        if self.liquidity not in _LIQUIDITIES:
            raise ValueError(f"{owner}: liquidity {self.liquidity!r}. Validas: {sorted(_LIQUIDITIES)}")
        _optional_amount(owner, "order_qty", self.order_qty)
        _optional_amount(owner, "order_quote_amount", self.order_quote_amount)
        _bool(owner, "order_filled", self.order_filled)


@dataclass(frozen=True, slots=True)
class VenueFunding:
    seq: int
    instrument: InstrumentId
    rate: Amount
    reference_price: Amount  # el precio del cobro de funding (mark o apertura, D12), no un precio del modelo
    wallet_flow: Amount  # flujo de la billetera CON SIGNO: negativo = se pago (D12)
    # Lo que salio del margen aislado. Si se pago: wallet_flow <= margin_delta <= 0 (el excedente salio de
    # la caja libre, D8). Si se cobro: 0
    margin_delta: Amount
    asset: str
    at: Instant

    def __post_init__(self) -> None:
        owner = f"VenueFunding {self.instrument} {self.at}"
        _header(owner, self.seq, self.at)
        _kind(owner, "instrument", self.instrument, InstrumentId)
        _amount(owner, "rate", self.rate)
        _positive(owner, "reference_price", self.reference_price)
        _amount(owner, "wallet_flow", self.wallet_flow)
        _amount(owner, "margin_delta", self.margin_delta)
        if self.wallet_flow < 0:
            if not self.wallet_flow <= self.margin_delta <= 0:
                raise MoneyError(
                    f"{owner}: pagado, exige wallet_flow <= margin_delta <= 0, "
                    f"llego {self.wallet_flow} y {self.margin_delta}"
                )
        elif self.margin_delta != 0:
            raise MoneyError(
                f"{owner}: cobrado o nulo, margin_delta tiene que ser 0, llego {self.margin_delta}"
            )
        _text(owner, "asset", self.asset)


@dataclass(frozen=True, slots=True)
class VenueLiquidation:
    seq: int
    trade_id: str
    instrument: InstrumentId
    qty: Amount
    price: Amount
    quote_qty: Amount
    quote: str  # activo del flujo de la liquidacion (el quote del instrumento)
    # realized_pnl: con signo. Casi siempre negativo; positivo si el funding ya se comio el margen (D8)
    realized_pnl: Amount
    liquidation_fee: Amount  # >= 0: el resto del margen (D8)
    margin_delta: Amount  # - todo el margen que quedaba
    at: Instant

    def __post_init__(self) -> None:
        owner = f"VenueLiquidation {self.trade_id!r}"
        _header(owner, self.seq, self.at)
        _text("VenueLiquidation", "trade_id", self.trade_id)
        _kind(owner, "instrument", self.instrument, InstrumentId)
        _positive(owner, "qty", self.qty)
        _positive(owner, "price", self.price)
        _positive(owner, "quote_qty", self.quote_qty)
        _text(owner, "quote", self.quote)
        _amount(owner, "realized_pnl", self.realized_pnl)
        _non_negative(owner, "liquidation_fee", self.liquidation_fee)
        _amount(owner, "margin_delta", self.margin_delta)
        if self.margin_delta > 0:
            raise MoneyError(
                f"{owner}: margin_delta de una liquidacion no puede ser positivo: {self.margin_delta}"
            )


@dataclass(frozen=True, slots=True)
class VenueCashMovement:
    seq: int
    kind: Literal["deposit", "withdrawal"]
    market: Market
    asset: str
    amount: Amount
    # La interfaz no sabe de sleeves. En el simulado es el `ref` del calendario de aportes (o de una pata
    # de un movimiento entre sleeves, D39), con el que el loop busca las partes por sleeve (y el simulado
    # reparte sus bolsillos, D35); en vivo, la referencia del movimiento en Binance (Fase 4)
    ref: str
    at: Instant

    def __post_init__(self) -> None:
        owner = f"VenueCashMovement {self.ref!r}"
        _header(owner, self.seq, self.at)
        if self.kind not in _CASH_KINDS:
            raise ValueError(f"{owner}: kind {self.kind!r}. Validos: {sorted(_CASH_KINDS)}")
        _market(owner, self.market)
        _text(owner, "asset", self.asset)
        _positive(owner, "amount", self.amount)
        _text("VenueCashMovement", "ref", self.ref)


@dataclass(frozen=True, slots=True)
class VenueOrderUpdate:
    """Todo cambio de estado de una orden que no es un fill: rechazo, cancelacion, vencimiento."""

    seq: int
    client_order_id: str
    list_id: str | None
    status: OrderStatus
    reason: RejectReason | None
    at: Instant

    def __post_init__(self) -> None:
        owner = f"VenueOrderUpdate {self.client_order_id!r}"
        _header(owner, self.seq, self.at)
        _text("VenueOrderUpdate", "client_order_id", self.client_order_id)
        if self.list_id is not None:
            _text(owner, "list_id", self.list_id)
        _kind(owner, "status", self.status, OrderStatus)
        _optional_kind(owner, "reason", self.reason, RejectReason)
        if self.status is OrderStatus.REJECTED and self.reason is None:
            raise ValueError(f"{owner}: un rechazo lleva su motivo")


VenueEvent = VenueFill | VenueFunding | VenueLiquidation | VenueCashMovement | VenueOrderUpdate


@dataclass(frozen=True, slots=True)
class VenueBalance:
    market: Market
    asset: str
    free: Amount
    locked: Amount  # bloqueado por ordenes en reposo o margen (USD-M)

    def __post_init__(self) -> None:
        owner = f"VenueBalance {self.market}:{self.asset}"
        _market(owner, self.market)
        _text(owner, "asset", self.asset)
        _amount(owner, "free", self.free)
        _amount(owner, "locked", self.locked)


@dataclass(frozen=True, slots=True)
class VenuePosition:
    instrument: InstrumentId
    qty: Amount  # con signo
    entry_notional: Amount
    margin: Amount
    liquidation_price: Amount | None
    leverage: int

    def __post_init__(self) -> None:
        owner = f"VenuePosition {self.instrument}"
        _kind(owner, "instrument", self.instrument, InstrumentId)
        _amount(owner, "qty", self.qty)
        _non_negative(owner, "entry_notional", self.entry_notional)
        _non_negative(owner, "margin", self.margin)
        _optional_amount(owner, "liquidation_price", self.liquidation_price)
        if _int(owner, "leverage", self.leverage) < 1:
            raise ValueError(f"{owner}: leverage >= 1, llego {self.leverage}")


# ---------------------------------------------------------------------------
# La interfaz
# ---------------------------------------------------------------------------


class Venue(ABC):
    """
    La interfaz que comparten backtest y vivo (invariante 6). Un venue no
    decide (D33): una operacion que no termina bien sale como un ack o un
    `VenueOrderUpdate` con su motivo; ningun venue reintenta, recoloca ni
    cierra una posicion por su cuenta.
    """

    # F2.1, las siete de FASES.md:
    @abstractmethod
    def place_order(self, request: OrderRequest) -> OrderAck: ...

    @abstractmethod
    def cancel_order(self, instrument: InstrumentId, client_order_id: str) -> OrderAck: ...

    @abstractmethod
    def get_order(self, instrument: InstrumentId, client_order_id: str) -> OrderState: ...

    @abstractmethod
    def open_orders(self, instrument: InstrumentId | None = None) -> list[OrderState]: ...

    @abstractmethod
    def positions(self) -> list[VenuePosition]: ...

    @abstractmethod
    def balances(self) -> list[VenueBalance]: ...

    @abstractmethod
    def my_trades(self, since: Instant) -> list[VenueFill]: ...

    # Listas de proteccion (D29):
    @abstractmethod
    def place_order_list(self, order_list: OrderList) -> OrderListAck: ...

    @abstractmethod
    def cancel_order_list(self, instrument: InstrumentId, list_id: str) -> OrderListAck: ...

    @abstractmethod
    def replace_order_list(self, instrument: InstrumentId, list_id: str, new: OrderList) -> ReplaceAck:
        """
        Mover una pata de una lista: saca `list_id` y coloca `new`. Dice cual
        de los tres resultados ocurrio. El simulado es atomico (nunca
        REJECTED_OLD_LOST). En Binance son dos llamadas (Fase 4).
        """

    # Lo que el loop necesita ademas:
    @abstractmethod
    def poll(self, now: Instant) -> list[VenueEvent]:
        """
        Todo lo que le paso a la cuenta y todavia no se informo, hasta `now`,
        en orden de `seq`, una sola vez. El loop lo llama una vez por tick, al
        empezar, y una vez mas al cerrar la corrida (D7, D14).
        """

    @abstractmethod
    def set_leverage(self, instrument: InstrumentId, leverage: int) -> LeverageAck:
        """
        El apalancamiento es del simbolo (D29). El loop lo llama una vez por
        instrumento de USD-M, antes del primer tick. Rige para los fills que
        abren o aumentan despues de la llamada.
        """

    @property
    @abstractmethod
    def specs(self) -> SpecBook: ...


# ---------------------------------------------------------------------------
# Identificadores (D17)
# ---------------------------------------------------------------------------

# Prefijo + 32 caracteres hexadecimales de un sha256: 36 caracteres, dentro del
# alfabeto de Binance (`^[\.A-Z\:/a-z0-9_-]{1,36}$`). El prefijo distingue una
# orden de una lista: un identificador de orden nunca es igual a uno de lista.
CLIENT_ORDER_ID_PREFIX: Final[str] = "sao-"
LIST_ID_PREFIX: Final[str] = "sal-"
_DIGEST_CHARS: Final[int] = 32


def _digest(kind: str, fields: list[object]) -> str:
    # json de una lista: la codificacion no es ambigua (un campo con un separador adentro no choca con otro).
    payload = json.dumps([kind, *fields], separators=(",", ":"), ensure_ascii=True)
    return hashlib.sha256(payload.encode("ascii")).hexdigest()[:_DIGEST_CHARS]


def _id_fields(
    owner: str, account: str, strategy_id: str, instrument: InstrumentId, decision_at: Instant, leg: int
) -> list[object]:
    _text(owner, "account", account)
    _text(owner, "strategy_id", strategy_id)
    _kind(owner, "instrument", instrument, InstrumentId)
    _int(owner, "decision_at", decision_at)
    if _int(owner, "leg", leg) < 0:
        raise ValueError(f"{owner}: leg no negativo, llego {leg}")
    return [account, strategy_id, instrument.market, instrument.symbol, decision_at, leg]


def build_client_order_id(
    account: str,
    strategy_id: str,
    instrument: InstrumentId,
    decision_at: Instant,
    intent: str,
    leg: int = 0,
    complement: int = 0,
) -> str:
    """
    D17: la misma decision da el mismo identificador; dos decisiones
    distintas, distintos. Las ordenes de una misma decision se distinguen por
    `leg` (y un complemento por `complement`).
    """
    owner = "build_client_order_id"
    fields = _id_fields(owner, account, strategy_id, instrument, decision_at, leg)
    _text(owner, "intent", intent)
    if _int(owner, "complement", complement) < 0:
        raise ValueError(f"{owner}: complement no negativo, llego {complement}")
    return CLIENT_ORDER_ID_PREFIX + _digest("order", [*fields, intent, complement])


def build_list_id(
    account: str, strategy_id: str, instrument: InstrumentId, decision_at: Instant, leg: int = 0
) -> str:
    """D17: el identificador de una lista de ordenes (D29), armado igual que el de una orden."""
    fields = _id_fields("build_list_id", account, strategy_id, instrument, decision_at, leg)
    return LIST_ID_PREFIX + _digest("list", fields)


# ---------------------------------------------------------------------------
# Niveles y validacion de una lista
# ---------------------------------------------------------------------------

# Direccion del offset de una pata adjunta, desde la posicion: el stop va contra el fill, el limite y la
# activacion a favor (D29). Un catalogo por lado de la pata, no una rama por tipo.
_OFFSET_DIRECTION: Final[Mapping[str, int]] = MappingProxyType({"adverse": -1, "favorable": 1})


def attached_level(fill_price: Amount, leg: AttachedLeg, sign: int, spec: InstrumentSpec) -> Amount:
    """
    Nivel de una pata relativa: fill x (1 - sign x offset) para el stop, fill
    x (1 + sign x offset) para el limite y la activacion, cuantizado al tick
    con la regla de la pata. Una pata con `level` devuelve ese nivel al tick
    con la misma regla. Una sola copia: la usan el venue simulado y el
    adaptador de Binance (Fase 4).
    """
    owner = "attached_level"
    _positive(owner, "fill_price", fill_price)
    _kind(owner, "leg", leg, AttachedLeg)
    _side(owner, sign)
    _kind(owner, "spec", spec, InstrumentSpec)
    if leg.level is not None:
        raw = leg.level
    else:
        direction = _OFFSET_DIRECTION[_shape(leg.type).protection_side]
        # Contexto del motor: un producto que no entra levanta (Inexact atrapado), no se redondea callado.
        with money.money_context():
            raw = fill_price * (1 + direction * sign * leg.offset)
    level = quantize_price(spec, raw, leg.rule, sign)
    if level <= 0:
        raise MoneyError(f"{owner}: nivel no positivo {level} (fill {fill_price}, offset {leg.offset})")
    return level


def would_trigger_immediately(sign: int, stop_level: Amount, last_price: Amount) -> bool:
    """
    ¿Un stop en `stop_level` para una posicion de lado `sign` dispararia ya
    contra `last_price`? No queda estrictamente del lado protector: para un
    largo, estrictamente por debajo; para un corto, estrictamente por encima.
    Justo en el nivel dispara. UNA sola copia: la usan exits.combine,
    validate_order_list y el venue simulado con una pata adjunta con `level`,
    contra el precio del fill (D18 regla 4; D33, punto 6).
    """
    _side("would_trigger_immediately", sign)
    _amount("would_trigger_immediately", "stop_level", stop_level)
    _amount("would_trigger_immediately", "last_price", last_price)
    return sign * (last_price - stop_level) <= 0


def _reject(reason: RejectReason, order_list: OrderList, detail: str) -> OrderRejected:
    return OrderRejected(reason, f"lista {order_list.list_id!r} en {order_list.instrument}: {detail}")


def validate_order_list(order_list: OrderList, last_price: Amount, spec: InstrumentSpec) -> None:
    """
    INVALID_ORDER_LIST / WOULD_TRIGGER_IMMEDIATELY / TRAILING_OUT_OF_RANGE /
    UNSUPPORTED_ORDER_TYPE, antes de mandar (F2.6). Levanta OrderRejected.
    Solo reglas del exchange: la exigencia de 1 minuto para el trailing es del
    simulador (D7).

    Forma (D29): una o dos patas, todas `reduce_only`, del instrumento de la
    lista y con el mismo `side_sign`; a lo sumo una del lado adverso
    (STOP_MARKET) y una del favorable (LIMIT o TRAILING_STOP). El stop queda
    estrictamente del lado protector de `last_price`
    (`would_trigger_immediately`) y el limite estrictamente del favorable.
    """
    _kind("validate_order_list", "order_list", order_list, OrderList)
    _positive("validate_order_list", "last_price", last_price)
    _kind("validate_order_list", "spec", spec, InstrumentSpec)
    if spec.id != order_list.instrument:
        raise ValueError(f"validate_order_list: spec de {spec.id} para una lista de {order_list.instrument}")
    invalid = RejectReason.INVALID_ORDER_LIST
    legs = order_list.legs
    for leg in legs:
        if not _shape(leg.type).protection_leg:
            raise _reject(
                RejectReason.UNSUPPORTED_ORDER_TYPE,
                order_list,
                f"{leg.type.name} no es una pata de proteccion",
            )
    problem = _check_legs_shape(
        "validate_order_list", [(leg.client_order_id, _shape(leg.type).protection_side) for leg in legs]
    )
    if problem is not None:
        raise _reject(invalid, order_list, problem)
    if any(not leg.reduce_only for leg in legs):
        raise _reject(invalid, order_list, "toda pata de proteccion es reduce_only")
    if any(leg.instrument != order_list.instrument for leg in legs):
        raise _reject(invalid, order_list, "una pata de otro instrumento")
    if len({leg.side_sign for leg in legs}) != 1:
        raise _reject(invalid, order_list, "patas de lados distintos")
    if any(leg.attached is not None for leg in legs):
        raise _reject(invalid, order_list, "una pata no lleva proteccion adjunta")
    ids = [leg.client_order_id for leg in legs]
    if len(set(ids)) != len(ids):
        raise _reject(invalid, order_list, f"client_order_id repetido entre las patas: {ids}")
    linked = order_list.linked_entries
    if len(set(linked)) != len(linked) or set(linked) & set(ids):
        raise _reject(invalid, order_list, f"linked_entries repetidos o que nombran una pata: {linked}")

    position_sign = -legs[0].side_sign  # las patas cierran: venden un largo, compran un corto
    for leg in legs:
        if leg.type is OrderType.TRAILING_STOP:
            validate_trailing(spec, leg.trail_distance)
    for leg in legs:
        side = _shape(leg.type).protection_side
        if side == "adverse" and would_trigger_immediately(position_sign, leg.trigger_price, last_price):
            raise _reject(
                RejectReason.WOULD_TRIGGER_IMMEDIATELY,
                order_list,
                f"stop {leg.trigger_price} no queda del lado protector de {last_price}",
            )
        if leg.price is not None and position_sign * (leg.price - last_price) <= 0:
            raise _reject(
                invalid, order_list, f"limite {leg.price} no queda del lado favorable de {last_price}"
            )


# ---------------------------------------------------------------------------
# Foto de la cuenta (D26)
# ---------------------------------------------------------------------------


def account_snapshot(venue: Venue, at: Instant) -> AccountSnapshot:
    """
    balances() y positions() en tipos de `domain`: total = free + locked. Lo
    usa el loop para el Reconciler (D26). Los saldos con total cero no entran;
    cada posicion lleva su cantidad con signo, su margen y su nocional de
    entrada.
    """
    if not isinstance(venue, Venue):
        raise TypeError(f"account_snapshot recibe un Venue, llego {type(venue).__name__}")
    _int("account_snapshot", "at", at)
    wallets = []
    for balance in venue.balances():
        _kind("account_snapshot", "balance", balance, VenueBalance)
        with money.money_context():  # una suma que no entra levanta, no se redondea callada
            total = balance.free + balance.locked
        if total != 0:
            wallets.append(WalletTotal(market=balance.market, asset=balance.asset, total=total))
    positions = []
    for position in venue.positions():
        _kind("account_snapshot", "position", position, VenuePosition)
        positions.append(
            PositionFoot(
                instrument=position.instrument,
                qty=position.qty,
                margin=position.margin,
                entry_notional=position.entry_notional,
            )
        )
    return AccountSnapshot(at=at, wallets=tuple(wallets), positions=tuple(positions))
