"""
Eventos del libro: hechos inmutables con el flujo de dinero que informo el venue
(FASE_2_DISENO.md, seccion 3, `ledger/events.py`; F3.1, F3.2, F3.6, F3.7, F3.11, D26).

Son hechos, no estado: el libro los interpreta. Cada evento trae los montos que
informo el venue (`quote_qty`, `realized_pnl`, `margin_delta`, `wallet_flow`...)
y los activos que mueve (`base` y `quote` en `Fill`, `quote` en `Liquidation`,
`asset` en los demas), para que `invariants.flows` sea una funcion pura del
evento y el libro no vuelva a multiplicar cantidad por precio para mover un
saldo.

Aca solo se validan los TIPOS (un `float` no entra en un campo de dinero). Los
valores (cantidad cero, signo del funding, rol incoherente...) los juzga
`Book.apply` contra el estado: un evento invalido se puede construir, y el
libro lo rechaza sin que entre al diario.

Son dataclasses planas de tipos simples (`int`, `str`, `Decimal`, enums), sin
referencias a objetos vivos: cada una se mapea a una fila sin perder nada
(seccion 4.1).
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, fields
from decimal import Decimal
from enum import Enum
from typing import Final

from sr_aurum.domain.money import Amount, MoneyError
from sr_aurum.domain.types import Instant, InstrumentId, Market

# La regla con la que el libro valua una comision (en la moneda de la cuenta:
# el monto; en el activo base: monto x precio del fill, CHARGE; en un tercer
# activo: a costo de la tenencia) es parte del formato del diario (D11). La
# Fase 5 la guarda con cada diario: el replay de un diario viejo no puede
# cambiar de totales si la regla cambia.
VALUATION_RULES_VERSION: Final[int] = 1


class FillRole(Enum):
    """F3.2: que le hace el fill a la posicion. "Parcial" no es un rol: es `order_filled = False`."""

    OPEN = "open"
    INCREASE = "increase"
    REDUCE = "reduce"
    CLOSE = "close"


# ---------------------------------------------------------------------------
# Validacion de tipos (no de valores)
# ---------------------------------------------------------------------------


def _check_amount(owner: str, name: str, value: object) -> None:
    if type(value) is not Decimal:
        raise MoneyError(f"{owner}.{name} tiene que ser Decimal, llego {type(value).__name__}: {value!r}")
    if not value.is_finite():
        raise MoneyError(f"{owner}.{name} no es finito: {value!r}")


def _check_optional_amount(owner: str, name: str, value: object) -> None:
    if value is not None:
        _check_amount(owner, name, value)


def _check_int(owner: str, name: str, value: object) -> None:
    # `type(...) is int` rechaza bool y numpy.int64.
    if type(value) is not int:
        raise TypeError(f"{owner}.{name} tiene que ser int, llego {type(value).__name__}: {value!r}")


def _check_str(owner: str, name: str, value: object) -> None:
    if type(value) is not str or not value:
        raise TypeError(f"{owner}.{name} tiene que ser texto no vacio, llego {value!r}")


def _check_type(kind: type) -> Callable[[str, str, object], None]:
    def check(owner: str, name: str, value: object) -> None:
        if type(value) is not kind:
            raise TypeError(
                f"{owner}.{name} tiene que ser {kind.__name__}, llego {type(value).__name__}: {value!r}"
            )

    return check


_MARKETS: Final = ("spot", "usdm_perp")


def _check_market(owner: str, name: str, value: object) -> None:
    if type(value) is not str or value not in _MARKETS:
        raise TypeError(f"{owner}.{name}: mercado desconocido {value!r}. Validos: {list(_MARKETS)}")


# ---------------------------------------------------------------------------
# Eventos
# ---------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class EventHeader:
    seq: int  # lo asigna el diario; orden de la verdad (no el timestamp)
    at: Instant  # hora real del hecho; puede venir desordenada (F3.12)
    account: str
    sleeve: str  # domain.account.ACCOUNT_SLEEVE para lo que es de la cuenta y no de una estrategia (D11)
    strategy_id: str | None
    source: str  # client_order_id, trade_id, "funding:<symbol>:<ms>", "schedule:<n>:<market>"...

    def __post_init__(self) -> None:
        _check_int("EventHeader", "seq", self.seq)
        _check_int("EventHeader", "at", self.at)
        _check_str("EventHeader", "account", self.account)
        _check_str("EventHeader", "sleeve", self.sleeve)
        if self.strategy_id is not None:
            _check_str("EventHeader", "strategy_id", self.strategy_id)
        _check_str("EventHeader", "source", self.source)


# Que chequeo tiene cada campo, por nombre. Un campo nuevo sin entrada levanta
# KeyError al construir el evento: ningun campo queda sin validar.
_FIELD_CHECKS: Final[dict[str, Callable[[str, str, object], None]]] = {
    "header": _check_type(EventHeader),
    "instrument": _check_type(InstrumentId),
    "role": _check_type(FillRole),
    "market": _check_market,
    "from_market": _check_market,
    "to_market": _check_market,
    "asset": _check_str,
    "base": _check_str,
    "quote": _check_str,
    "amount": _check_amount,
    "valued_quote": _check_amount,
    "units": _check_amount,
    "side_sign": _check_int,
    "qty": _check_amount,
    "price": _check_amount,
    "quote_qty": _check_amount,
    "realized_pnl": _check_amount,
    "margin_delta": _check_amount,
    "liquidity": _check_str,
    "trade_id": _check_str,
    "order_qty": _check_optional_amount,
    "order_quote_amount": _check_optional_amount,
    "order_filled": _check_type(bool),
    "fill_trade_id": _check_str,
    "rate": _check_amount,
    "reference_price": _check_amount,
    "wallet_flow": _check_amount,
    "liquidation_fee": _check_amount,
    "reason": _check_str,
    "finding_id": _check_str,
}


def _check_fields(event: object) -> None:
    owner = type(event).__name__
    for f in fields(event):  # type: ignore[arg-type]
        _FIELD_CHECKS[f.name](owner, f.name, getattr(event, f.name))


@dataclass(frozen=True, slots=True)
class Deposit:
    header: EventHeader
    market: Market
    asset: str
    amount: Amount
    valued_quote: Amount  # valor en la moneda de la cuenta: == amount si el activo es esa moneda
    units: Amount  # cuotas emitidas, >= 0 (D15)

    def __post_init__(self) -> None:
        _check_fields(self)


@dataclass(frozen=True, slots=True)
class Withdrawal:
    header: EventHeader
    market: Market
    asset: str
    amount: Amount
    valued_quote: Amount
    units: Amount  # cuotas rescatadas, >= 0 (D15)

    def __post_init__(self) -> None:
        _check_fields(self)


@dataclass(frozen=True, slots=True)
class Transfer:
    header: EventHeader
    asset: str
    amount: Amount
    from_market: Market
    to_market: Market

    def __post_init__(self) -> None:
        _check_fields(self)


@dataclass(frozen=True, slots=True)
class Fill:
    header: EventHeader
    instrument: InstrumentId
    base: str
    quote: str
    side_sign: int  # +1 compra, -1 venta
    qty: Amount
    price: Amount
    quote_qty: Amount  # monto en quote del fill, del venue (DM1 fila 3)
    realized_pnl: Amount  # USD-M, con signo, del venue; 0 en spot y al abrir
    margin_delta: Amount  # USD-M, del venue; 0 en spot
    role: FillRole
    liquidity: str
    trade_id: str
    order_qty: Amount | None
    order_quote_amount: Amount | None
    order_filled: bool  # con este fill la orden quedo llena

    def __post_init__(self) -> None:
        _check_fields(self)


@dataclass(frozen=True, slots=True)
class Commission:
    header: EventHeader
    fill_trade_id: str
    market: Market
    asset: str
    amount: Amount  # >= 0; cero es valido (F3.11)

    def __post_init__(self) -> None:
        _check_fields(self)


@dataclass(frozen=True, slots=True)
class FundingPayment:
    header: EventHeader
    instrument: InstrumentId
    rate: Amount
    reference_price: Amount
    wallet_flow: Amount  # CON SIGNO: negativo = se pago (D12)
    margin_delta: Amount  # si se pago: wallet_flow <= margin_delta <= 0 (D8)
    asset: str

    def __post_init__(self) -> None:
        _check_fields(self)


@dataclass(frozen=True, slots=True)
class Liquidation:
    header: EventHeader
    instrument: InstrumentId
    quote: str  # activo del flujo de la liquidacion (el quote del instrumento)
    qty: Amount
    price: Amount
    quote_qty: Amount
    realized_pnl: Amount  # al precio de liquidacion; puede ser positivo (D8)
    liquidation_fee: Amount  # el resto del margen: realized_pnl - liquidation_fee == margin_delta
    margin_delta: Amount  # - todo el margen que quedaba
    trade_id: str

    def __post_init__(self) -> None:
        _check_fields(self)


@dataclass(frozen=True, slots=True)
class Adjustment:
    header: EventHeader
    market: Market
    asset: str
    amount: Amount
    valued_quote: Amount
    reason: str
    finding_id: str  # hallazgo de conciliacion que lo justifica (Fase 5)

    def __post_init__(self) -> None:
        _check_fields(self)


# Union simple (no `type X =`): sirve para isinstance.
LedgerEvent = Deposit | Withdrawal | Transfer | Fill | Commission | FundingPayment | Liquidation | Adjustment

# Los tipos de evento, en un solo lugar: el diario y el libro rechazan lo que no este aca.
EVENT_TYPES: Final[tuple[type, ...]] = (
    Deposit,
    Withdrawal,
    Transfer,
    Fill,
    Commission,
    FundingPayment,
    Liquidation,
    Adjustment,
)
