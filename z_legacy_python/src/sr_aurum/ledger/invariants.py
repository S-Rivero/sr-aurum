"""
Invariantes del libro, I1 a I6 (FASE_2_DISENO.md, seccion 3, `ledger/invariants.py`;
seccion 4.2; F3.4, F3.5, D26 cambio c).

`flows` es una funcion PURA del evento: no lee el libro. `Tally` suma esos
flujos aparte de `Book.apply`; I1 compara las dos cuentas, asi que un asiento
que mueve mal un saldo no puede cerrar contra si mismo.

Una violacion es `InvariantViolation`, que no hereda de ValueError ni de
AssertionError: `python -O` no la borra y nadie la atrapa por accidente. Nada
se fuerza a cero. Los chequeos de I6c son en aritmetica exacta (`Fraction`),
sin dividir en `Decimal` ni redondear.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from decimal import Decimal
from fractions import Fraction
from typing import TYPE_CHECKING, Final

from sr_aurum.domain import money
from sr_aurum.domain.account import AssetBook
from sr_aurum.domain.money import Amount
from sr_aurum.domain.types import Market
from sr_aurum.ledger.events import (
    Adjustment,
    Commission,
    Deposit,
    Fill,
    FillRole,
    FundingPayment,
    LedgerEvent,
    Liquidation,
    Transfer,
    Withdrawal,
)

if TYPE_CHECKING:
    from sr_aurum.ledger.book import Book, PositionView

ZERO: Final[Decimal] = Decimal(0)


class InvariantViolation(Exception):  # noqa: N818 - el nombre es el del contrato (seccion 3)
    """El libro no cierra. No hereda de ValueError ni de AssertionError (`-O` no la borra)."""


# ---------------------------------------------------------------------------
# flows: funcion pura del evento
# ---------------------------------------------------------------------------

Flow = tuple[Market, str, Amount]


def _flows_deposit(e: Deposit) -> tuple[Flow, ...]:
    return ((e.market, e.asset, e.amount),)


def _flows_withdrawal(e: Withdrawal) -> tuple[Flow, ...]:
    return ((e.market, e.asset, -e.amount),)


def _flows_transfer(e: Transfer) -> tuple[Flow, ...]:
    return ((e.from_market, e.asset, -e.amount), (e.to_market, e.asset, e.amount))


def _flows_fill_spot(e: Fill) -> tuple[Flow, ...]:
    return (("spot", e.quote, -e.side_sign * e.quote_qty), ("spot", e.base, e.side_sign * e.qty))


def _flows_fill_usdm(e: Fill) -> tuple[Flow, ...]:
    return (("usdm_perp", e.quote, e.realized_pnl),)


_FILL_FLOWS: Final[Mapping[str, Callable[[Fill], tuple[Flow, ...]]]] = {
    "spot": _flows_fill_spot,
    "usdm_perp": _flows_fill_usdm,
}


def _flows_fill(e: Fill) -> tuple[Flow, ...]:
    try:
        by_market = _FILL_FLOWS[e.instrument.market]
    except KeyError:
        raise InvariantViolation(
            f"flows: mercado sin flujos {e.instrument.market!r}. Validos: {sorted(_FILL_FLOWS)}"
        ) from None
    return by_market(e)


def _flows_commission(e: Commission) -> tuple[Flow, ...]:
    return ((e.market, e.asset, -e.amount),)


def _flows_funding(e: FundingPayment) -> tuple[Flow, ...]:
    return (("usdm_perp", e.asset, e.wallet_flow),)


def _flows_liquidation(e: Liquidation) -> tuple[Flow, ...]:
    return (("usdm_perp", e.quote, e.realized_pnl - e.liquidation_fee),)


def _flows_adjustment(e: Adjustment) -> tuple[Flow, ...]:
    return ((e.market, e.asset, e.amount),)


_FLOWS: Final[Mapping[type, Callable[..., tuple[Flow, ...]]]] = {
    Deposit: _flows_deposit,
    Withdrawal: _flows_withdrawal,
    Transfer: _flows_transfer,
    Fill: _flows_fill,
    Commission: _flows_commission,
    FundingPayment: _flows_funding,
    Liquidation: _flows_liquidation,
    Adjustment: _flows_adjustment,
}


def flows(event: LedgerEvent) -> tuple[Flow, ...]:
    """Los movimientos de saldo de un evento. Funcion PURA del evento: no lee el libro (D26, cambio a)."""
    try:
        by_type = _FLOWS[type(event)]
    except KeyError:
        raise InvariantViolation(
            f"flows: evento desconocido {type(event).__name__}. Validos: {sorted(t.__name__ for t in _FLOWS)}"
        ) from None
    return by_type(event)


class Tally:
    """El acumulado independiente de I1: la suma de `flows` por (mercado, activo). Lo lleva el Ledger."""

    __slots__ = ("_balances",)

    def __init__(self) -> None:
        self._balances: dict[tuple[str, str], Amount] = {}

    def add(self, event: LedgerEvent) -> None:
        for market, asset, delta in flows(event):
            self._balances[(market, asset)] = self._balances.get((market, asset), ZERO) + delta

    def balance(self, market: Market, asset: str) -> Amount:
        return self._balances.get((market, asset), ZERO)

    def keys(self) -> frozenset[tuple[str, str]]:
        return frozenset(self._balances)


# ---------------------------------------------------------------------------
# I1 a I6
# ---------------------------------------------------------------------------


def check_conservation(book: Book, tally: Tally) -> None:
    """I1: cada saldo del libro es la suma de los flujos de todo el diario, exacta."""
    wallets = book.wallets()
    for key in sorted(set(wallets) | tally.keys()):
        in_book = wallets.get(key, ZERO)
        in_tally = tally.balance(*key)  # type: ignore[arg-type]
        if in_book != in_tally:
            raise InvariantViolation(
                f"I1 (conservacion) {key}: el libro dice {in_book}, la suma de los flujos {in_tally}"
            )


def check_pnl_identity(book: Book) -> None:
    """
    I2, por sleeve y total, en la moneda de la cuenta:
    aportes_netos + realizado - comisiones - cargos - funding_pagado + ajustes == capital_libro.
    """
    for sleeve in book.sleeves():
        left = book.totals(sleeve).left_side()
        right = book.capital(sleeve)
        if left != right:
            raise InvariantViolation(
                f"I2 (identidad de PnL) sleeve {sleeve!r}: {book.totals(sleeve)} da {left}, "
                f"el capital a valor de libro es {right}"
            )
    left = book.totals().left_side()
    right = book.capital()
    if left != right:
        raise InvariantViolation(f"I2 (identidad de PnL) total: {left} contra capital {right}")


def check_no_negative(book: Book) -> None:
    """
    I3: ningun saldo ni parte de sleeve negativos; ninguna posicion ni tenencia
    con qty, cost_basis, entry_notional o margin negativos; las cuotas en
    circulacion no negativas (D15); y por sleeve, en la billetera USD-M, la caja
    es >= la suma de los margenes de sus posiciones.
    """
    if book.units() < 0:
        raise InvariantViolation(f"I3 cuotas negativas: {book.units()} (se rescataron mas de las emitidas)")
    for key, value in sorted(book.wallets().items()):
        if value < 0:
            raise InvariantViolation(f"I3 saldo negativo {key}: {value}")
    for key, value in sorted(book.sleeve_wallets().items()):
        if value < 0:
            raise InvariantViolation(
                f"I3 parte de sleeve negativa {key}: {value} (un sleeve no le presta a otro)"
            )
    margins: dict[str, Amount] = {}
    for p in book.positions():
        for name in ("qty", "cost_basis", "entry_notional", "margin"):
            value = getattr(p, name)
            if value < 0:
                raise InvariantViolation(f"I3 {p.instrument}: {name} negativo {value}")
        margins[p.sleeve] = margins.get(p.sleeve, ZERO) + p.margin
    for h in book.holdings():
        if h.qty < 0 or h.cost_basis < 0:
            raise InvariantViolation(
                f"I3 tenencia {h.market}/{h.asset} negativa: {h.qty}, costo {h.cost_basis}"
            )
    quote = book.account_quote
    for sleeve, total in sorted(margins.items()):
        cash = book.sleeve_balance(sleeve, "usdm_perp", quote)
        if cash < total:
            raise InvariantViolation(
                f"I3 sleeve {sleeve!r}: caja USD-M {cash} por debajo de la suma de sus margenes {total}"
            )


def check_positions(book: Book) -> None:
    """
    I4: en spot, el saldo de cada activo que no es la moneda de la cuenta es la
    cantidad de su posicion (o de la tenencia), exacta. En USD-M, side_sign x
    qty es la suma con signo de sus fills y margin la suma de sus margin_delta.
    Las tenencias de la cuenta en cualquier billetera, igual que en spot.
    """
    quote = book.account_quote
    expected: dict[tuple[str, str], Amount] = {}
    for p in book.positions():
        if p.instrument.market == "spot":
            key = ("spot", p.base)
            expected[key] = expected.get(key, ZERO) + p.qty
        else:
            totals = book.fill_totals(p.instrument)
            signed = totals.signed_qty if totals is not None else ZERO
            margin = totals.margin if totals is not None else ZERO
            if p.side_sign * p.qty != signed:
                raise InvariantViolation(
                    f"I4 {p.instrument}: lado x cantidad {p.side_sign * p.qty}, suma de sus fills {signed}"
                )
            if p.margin != margin:
                raise InvariantViolation(
                    f"I4 {p.instrument}: margen {p.margin}, suma de sus margin_delta {margin}"
                )
    for h in book.holdings():
        key = (h.market, h.asset)
        expected[key] = expected.get(key, ZERO) + h.qty
    wallets = book.wallets()
    for key in sorted(set(expected) | {k for k in wallets if k[1] != quote}):
        if wallets.get(key, ZERO) != expected.get(key, ZERO):
            raise InvariantViolation(
                f"I4 {key}: saldo {wallets.get(key, ZERO)}, cantidad de posiciones y tenencias "
                f"{expected.get(key, ZERO)}"
            )


def check_sleeves(book: Book) -> None:
    """I5: para cada (mercado, activo), la suma de las partes de los sleeves es el saldo."""
    sums: dict[tuple[str, str], Amount] = {}
    for (_sleeve, market, asset), value in book.sleeve_wallets().items():
        sums[(market, asset)] = sums.get((market, asset), ZERO) + value
    wallets = book.wallets()
    for key in sorted(set(sums) | set(wallets)):
        if sums.get(key, ZERO) != wallets.get(key, ZERO):
            raise InvariantViolation(
                f"I5 {key}: suma de los sleeves {sums.get(key, ZERO)}, saldo {wallets.get(key, ZERO)}"
            )


def _require_multiple(what: str, value: Amount, step: Amount) -> None:
    if not money.is_multiple(value, step):
        raise InvariantViolation(f"I6d {what}: {value} no es multiplo de la precision {step} (F3.5)")


def check_content(book: Book, assets: AssetBook) -> None:
    """
    I6 a, b y d: plana sin costo ni margen, y cerrada; en USD-M abierta si y solo
    si tiene cantidad; viaje USD-M cerrado; todo multiplo de su precision.
    """
    quote = book.account_quote
    unit = assets.precision(quote)
    for p in book.positions():
        # a. Posicion plana: costo, nocional y margen en cero, y el viaje cerrado.
        if p.qty == 0 and (p.cost_basis != 0 or p.entry_notional != 0 or p.margin != 0):
            raise InvariantViolation(
                f"I6a {p.instrument} plana con costo {p.cost_basis}, nocional "
                f"{p.entry_notional}, margen {p.margin}"
            )
        if p.qty == 0 and p.is_open:
            raise InvariantViolation(f"I6a {p.instrument} plana con el viaje abierto")
        # En USD-M no hay polvo: un viaje cerrado no deja cantidad.
        if p.instrument.market == "usdm_perp" and p.is_open != (p.qty > 0):
            raise InvariantViolation(
                f"I6a {p.instrument} de USD-M con cantidad {p.qty} y is_open {p.is_open}"
            )
        # b. Viaje de USD-M cerrado: su realizado es la suma con signo de los quote_qty de sus fills.
        trip = book.trip(p.instrument)
        if p.instrument.market == "usdm_perp" and trip is not None and trip.closed:
            expected = trip.side_sign * (trip.reduce_quote - trip.open_quote)
            if trip.realized != expected:
                raise InvariantViolation(
                    f"I6b {p.instrument}: realizado del viaje {trip.realized}, lado x (reducen - "
                    f"abren) {expected}"
                )
        # d. Multiplos de la precision de su activo.
        _require_multiple(f"{p.instrument} qty", p.qty, assets.precision(p.base))
        for name in ("cost_basis", "entry_notional", "margin"):
            _require_multiple(f"{p.instrument} {name}", getattr(p, name), assets.precision(p.quote))
    for h in book.holdings():
        if h.qty == 0 and h.cost_basis != 0:
            raise InvariantViolation(f"I6a tenencia {h.market}/{h.asset} en cero con costo {h.cost_basis}")
        _require_multiple(f"tenencia {h.market}/{h.asset} qty", h.qty, assets.precision(h.asset))
        _require_multiple(f"tenencia {h.market}/{h.asset} costo", h.cost_basis, unit)
    for (market, asset), value in sorted(book.wallets().items()):
        _require_multiple(f"saldo {market}/{asset}", value, assets.precision(asset))
    for (sleeve, market, asset), value in sorted(book.sleeve_wallets().items()):
        _require_multiple(f"parte {sleeve}/{market}/{asset}", value, assets.precision(asset))


# ---------------------------------------------------------------------------
# I6c: el costo unitario se mueve solo como cada asiento permite
# ---------------------------------------------------------------------------


def _fail_unit_cost(instrument: object, event: LedgerEvent, why: str) -> InvariantViolation:
    return InvariantViolation(f"I6c {instrument} con {type(event).__name__}: {why}")


def _check_fill_argument(event: LedgerEvent, fill: Fill | None) -> None:
    if type(event) is Fill:
        if fill is not event:
            raise InvariantViolation("I6c: con un Fill, `fill` tiene que ser el propio evento")
    elif type(event) is Commission:
        if fill is None or fill.trade_id != event.fill_trade_id:
            raise InvariantViolation(
                f"I6c: con una Commission, `fill` tiene que ser su Fill ({event.fill_trade_id}), llego "
                f"{None if fill is None else fill.trade_id}"
            )
    elif fill is not None:
        raise InvariantViolation(f"I6c: con un {type(event).__name__}, `fill` tiene que ser None")


def _unchanged(before: PositionView | None, after: PositionView | None) -> bool:
    qb = before.qty if before is not None else ZERO
    qa = after.qty if after is not None else ZERO
    cb = before.entry_cost if before is not None else ZERO
    ca = after.entry_cost if after is not None else ZERO
    return qb == qa and cb == ca


def check_unit_cost_step(
    before: PositionView | None,
    event: LedgerEvent,
    after: PositionView | None,
    assets: AssetBook,
    *,
    fill: Fill | None,
) -> None:
    """
    I6c: el costo unitario de la posicion se movio como ese asiento permite.
    `fill` es obligatorio y da el precio del fill: el propio evento si es un
    `Fill`; el `Fill` de la comision si es una `Commission`; `None` en los
    demas. Un `fill` que no corresponde al evento es InvariantViolation.
    Aritmetica exacta: Fraction, desigualdades sin redondeo.
    """
    _check_fill_argument(event, fill)
    ref = after if after is not None else before
    if ref is None:
        return
    instrument = ref.instrument
    concerns_fill = fill is not None and fill.instrument == instrument and fill.header.sleeve == ref.sleeve
    u = Fraction(assets.precision(ref.quote))
    qb = Fraction(before.qty) if before is not None else Fraction(0)
    cb = Fraction(before.entry_cost) if before is not None else Fraction(0)
    qa = Fraction(after.qty) if after is not None else Fraction(0)
    ca = Fraction(after.entry_cost) if after is not None else Fraction(0)

    if type(event) is Fill and concerns_fill:
        p = Fraction(event.price)
        if event.role in (FillRole.OPEN, FillRole.INCREASE):
            unit_before = cb / qb if qb > 0 else p
            low = min(unit_before, p) * qa - u
            high = max(unit_before, p) * qa + u
            if not (low <= ca <= high):
                raise _fail_unit_cost(
                    instrument,
                    event,
                    f"costo {ca} fuera de [{low}, {high}] "
                    f"(entre el costo unitario anterior y el precio del fill, una unidad)",
                )
            return
        if qa == 0:
            if ca != 0:
                raise _fail_unit_cost(instrument, event, f"cierre total con costo {ca}")
            return
        if abs(ca * qb - cb * qa) > u * qb:
            raise _fail_unit_cost(
                instrument,
                event,
                f"una reduccion movio el costo unitario: antes {cb}/{qb}, despues {ca}/{qa}",
            )
        return
    if type(event) is Commission and concerns_fill and event.asset == ref.base and fill is not None:
        a = Fraction(event.amount)
        p = Fraction(fill.price)
        if qa != qb - a:
            raise _fail_unit_cost(
                instrument, event, f"la cantidad no bajo en la comision: {qb} -> {qa}, monto {a}"
            )
        if abs(ca - (cb - a * p)) > u:
            raise _fail_unit_cost(
                instrument, event, f"el costo bajo {cb - ca}, la comision vale {a * p} (mas de una unidad)"
            )
        return
    if type(event) is Liquidation and event.instrument == instrument:
        if qa != 0 or ca != 0:
            raise _fail_unit_cost(instrument, event, f"liquidacion que deja cantidad {qa} o costo {ca}")
        return
    if not _unchanged(before, after):
        raise _fail_unit_cost(instrument, event, "un asiento que no es de esta posicion la cambio")


def check_all(book: Book, tally: Tally, assets: AssetBook) -> None:
    """I1 a I6 salvo I6c, que necesita el antes."""
    check_conservation(book, tally)
    check_pnl_identity(book)
    check_no_negative(book)
    check_positions(book)
    check_sleeves(book)
    check_content(book, assets)
