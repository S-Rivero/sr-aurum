"""
Libro contable: proyeccion del diario, con sus cotas y sus invariantes
(FASE_2_DISENO.md, seccion 3, `ledger/book.py`; seccion 4.2; F3.3, F3.4, F3.5,
D8, D9, D10, D11, D12, D15, D26).

`Book` solo cambia por `apply`, y se puede recomputar desde cero con el diario.
Copia los montos que informa el venue (D26): no vuelve a multiplicar cantidad
por precio para mover un saldo. Lo que si hace es ACOTAR lo que informa el
venue (las cuatro cotas de 4.2) y rechazar con `LedgerError` todo evento que no
corresponde al estado. `apply` valida todo antes de mover nada: un evento
rechazado no deja el libro a medio aplicar.

`Ledger` es diario + libro + invariantes: aplica al libro, asierta I1 a I6
despues de cada evento (I6c contra el estado anterior) y recien entonces agrega
al diario. Si algo falla, el evento no entra, y el libro y el `Tally` se
reproyectan desde el diario. Las invariantes no tienen interruptor.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, replace
from decimal import Decimal
from fractions import Fraction
from typing import Final

from sr_aurum.domain import money
from sr_aurum.domain.account import ACCOUNT_SLEEVE, AssetBook
from sr_aurum.domain.money import Amount, Rule, require_money_context
from sr_aurum.domain.types import Instant, InstrumentId, Market
from sr_aurum.ledger import invariants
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
from sr_aurum.ledger.journal import Journal

ZERO: Final[Decimal] = Decimal(0)
SPOT: Final[str] = "spot"
USDM: Final[str] = "usdm_perp"


class LedgerError(Exception):
    """Evento rechazado por el libro: no corresponde al estado. No hereda de ValueError."""


# ---------------------------------------------------------------------------
# Vistas inmutables
# ---------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class PositionView:
    instrument: InstrumentId
    base: str
    quote: str
    strategy_id: str  # el dueño (D9)
    sleeve: str
    side_sign: int
    qty: Amount  # SIN signo. Spot: saldo neto del activo base. USD-M: cantidad
    cost_basis: Amount  # spot: lo pagado por lo que se tiene. USD-M: 0
    entry_notional: Amount  # USD-M: nocional de entrada de lo que queda abierto. Spot: 0
    margin: Amount  # USD-M: margen aislado, suma de los margin_delta. Spot: 0
    is_open: bool  # False: viaje cerrado (con residuo en spot: polvo). Lo fija el CLOSE
    round_trip: int  # numero del viaje: 1 en la primera apertura
    opened_at: Instant

    @property
    def entry_cost(self) -> Amount:
        """cost_basis en spot, entry_notional en USD-M (el otro es siempre cero)."""
        return self.cost_basis + self.entry_notional


@dataclass(frozen=True, slots=True)
class HoldingView:
    market: Market
    asset: str
    qty: Amount
    cost_basis: Amount  # en la moneda de la cuenta (D11)


@dataclass(frozen=True, slots=True)
class PnlTotals:
    deposits_net: Amount
    realized: Amount
    commissions: Amount
    liquidation_fees: Amount
    funding_paid: Amount  # positivo = se pago
    adjustments: Amount

    def left_side(self) -> Amount:
        """Lado izquierdo de I2: aportes netos + realizado - comisiones - cargos - funding + ajustes."""
        return (
            self.deposits_net
            + self.realized
            - self.commissions
            - self.liquidation_fees
            - self.funding_paid
            + self.adjustments
        )


_ZERO_TOTALS: Final = PnlTotals(ZERO, ZERO, ZERO, ZERO, ZERO, ZERO)


@dataclass(frozen=True, slots=True)
class FillTotals:
    """Acumulado independiente de los campos de la posicion (I4 en USD-M)."""

    signed_qty: Amount  # suma de side_sign x qty de sus fills (la liquidacion resta la posicion)
    margin: Amount  # suma de sus margin_delta (fills, funding, liquidacion)


@dataclass(frozen=True, slots=True)
class TripView:
    """El viaje actual o el ultimo de un instrumento (I6b): sumas de sus fills, sin reparto."""

    side_sign: int
    realized: Amount  # suma de realized_pnl (fills que reducen y liquidacion)
    reduce_quote: Amount  # suma de quote_qty de los fills que reducen (y de la liquidacion)
    open_quote: Amount  # suma de quote_qty de los fills que abren o aumentan
    closed: bool


@dataclass(frozen=True, slots=True)
class Valuation:
    equity: Amount  # equity MTM total
    sleeves: Mapping[str, Amount]  # equity MTM por sleeve


# ---------------------------------------------------------------------------
# Estado y lectura (compartidos por Book y BookSnapshot)
# ---------------------------------------------------------------------------


class _State:
    """Todo el estado del libro. Los valores son inmutables: una foto es una copia de los dicts."""

    __slots__ = (
        "balances",
        "sleeve_balances",
        "positions",
        "holdings",
        "totals",
        "units",
        "fills",
        "fill_totals",
        "trips",
        "trade_ids",
        "commissioned",
        "funding_sources",
    )

    def __init__(self) -> None:
        self.balances: dict[tuple[str, str], Amount] = {}
        self.sleeve_balances: dict[tuple[str, str, str], Amount] = {}
        self.positions: dict[InstrumentId, PositionView] = {}
        self.holdings: dict[tuple[str, str], HoldingView] = {}
        self.totals: dict[str, PnlTotals] = {}
        self.units: Amount = ZERO
        self.fills: dict[str, Fill] = {}
        self.fill_totals: dict[InstrumentId, FillTotals] = {}
        self.trips: dict[InstrumentId, TripView] = {}
        # Registros de lo ya asentado (D26: no se repite un evento). Los trade_id de fills y de
        # liquidaciones comparten espacio; a lo sumo una comision por fill; un funding por `source`.
        self.trade_ids: set[str] = set()
        self.commissioned: set[str] = set()
        self.funding_sources: set[str] = set()

    def copy(self) -> _State:
        other = _State()
        other.balances = dict(self.balances)
        other.sleeve_balances = dict(self.sleeve_balances)
        other.positions = dict(self.positions)
        other.holdings = dict(self.holdings)
        other.totals = dict(self.totals)
        other.units = self.units
        # `fills` y los registros de ids no se copian: crecen con la corrida, no tienen lector en
        # la foto y la foto se toma en cada tick.
        other.fill_totals = dict(self.fill_totals)
        other.trips = dict(self.trips)
        return other


def _instrument_order(instrument: InstrumentId) -> tuple[str, str]:
    return (instrument.market, instrument.symbol)


class _Reader:
    """Los metodos de lectura. Book y BookSnapshot los comparten sobre su `_state`."""

    __slots__ = ()
    _state: _State
    _account_quote: str

    @property
    def account_quote(self) -> str:
        return self._account_quote

    def balance(self, market: Market, asset: str) -> Amount:
        """Saldo total de la billetera (libre + bloqueado). Una clave sin movimientos vale cero."""
        return self._state.balances.get((market, asset), ZERO)

    def sleeve_balance(self, sleeve: str, market: Market, asset: str) -> Amount:
        return self._state.sleeve_balances.get((sleeve, market, asset), ZERO)

    def wallets(self) -> Mapping[tuple[str, str], Amount]:
        """Todos los saldos por (mercado, activo) que alguna vez se movieron."""
        return dict(self._state.balances)

    def sleeve_wallets(self) -> Mapping[tuple[str, str, str], Amount]:
        """Todas las partes por (sleeve, mercado, activo) que alguna vez se movieron."""
        return dict(self._state.sleeve_balances)

    def position(self, instrument: InstrumentId) -> PositionView | None:
        return self._state.positions.get(instrument)

    def positions(self) -> list[PositionView]:
        return [self._state.positions[k] for k in sorted(self._state.positions, key=_instrument_order)]

    def holding(self, market: Market, asset: str) -> HoldingView | None:
        return self._state.holdings.get((market, asset))

    def holdings(self) -> list[HoldingView]:
        return [self._state.holdings[k] for k in sorted(self._state.holdings)]

    def sleeves(self) -> tuple[str, ...]:
        """Los sleeves que aparecieron en algun evento, en orden alfabetico."""
        return tuple(sorted(self._state.totals))

    def _require_sleeve(self, sleeve: str) -> None:
        if sleeve not in self._state.totals:
            raise KeyError(f"sleeve sin eventos en el libro: {sleeve!r}. Conocidos: {self.sleeves()}")

    def totals(self, sleeve: str | None = None) -> PnlTotals:
        if sleeve is not None:
            self._require_sleeve(sleeve)
            return self._state.totals[sleeve]
        out = _ZERO_TOTALS
        for t in self._state.totals.values():
            out = PnlTotals(
                out.deposits_net + t.deposits_net,
                out.realized + t.realized,
                out.commissions + t.commissions,
                out.liquidation_fees + t.liquidation_fees,
                out.funding_paid + t.funding_paid,
                out.adjustments + t.adjustments,
            )
        return out

    def capital(self, sleeve: str | None = None) -> Amount:
        """
        Capital a valor de libro, el lado derecho de I2: caja del sleeve en la
        moneda de la cuenta en todas las billeteras, mas el costo base de las
        posiciones spot de sus estrategias (polvo incluido), mas el costo base de
        las tenencias de la cuenta (solo el sleeve `cuenta`).
        """
        if sleeve is None:
            return sum((self.capital(s) for s in self.sleeves()), ZERO)
        self._require_sleeve(sleeve)
        quote = self._account_quote
        cash = sum(
            (v for (s, _m, a), v in self._state.sleeve_balances.items() if s == sleeve and a == quote),
            ZERO,
        )
        # cost_basis es cero en USD-M: el margen ya esta en la caja.
        cost = sum((p.cost_basis for p in self._state.positions.values() if p.sleeve == sleeve), ZERO)
        held = ZERO
        if sleeve == ACCOUNT_SLEEVE:
            held = sum((h.cost_basis for h in self._state.holdings.values()), ZERO)
        return cash + cost + held

    def units(self) -> Amount:
        """Cuotas emitidas menos rescatadas (D15)."""
        return self._state.units

    def fill_totals(self, instrument: InstrumentId) -> FillTotals | None:
        """Suma con signo de los fills y de los margin_delta del instrumento (I4)."""
        return self._state.fill_totals.get(instrument)

    def trip(self, instrument: InstrumentId) -> TripView | None:
        """El viaje actual o el ultimo del instrumento (I6b)."""
        return self._state.trips.get(instrument)

    def mark(self, prices: Mapping[InstrumentId, Amount]) -> Valuation:
        """
        Equity MTM, total y por sleeve: capital a valor de libro mas el PnL no
        realizado de cada posicion con cantidad. Las tenencias de la cuenta valen
        a su costo base (D11). Una posicion con cantidad sin precio es KeyError.
        """
        unrealized: dict[str, Amount] = {}
        for p in self._state.positions.values():
            if p.qty == 0:
                continue
            if p.instrument not in prices:
                raise KeyError(
                    f"falta el precio de {p.instrument} para valuar el libro. "
                    f"Con precio: {sorted(prices, key=_instrument_order)}"
                )
            price = prices[p.instrument]
            pnl = p.side_sign * (p.qty * price - p.entry_cost)
            unrealized[p.sleeve] = unrealized.get(p.sleeve, ZERO) + pnl
        sleeves = {s: self.capital(s) + unrealized.get(s, ZERO) for s in self.sleeves()}
        return Valuation(equity=sum(sleeves.values(), ZERO), sleeves=sleeves)


@dataclass(frozen=True, slots=True)
class BookSnapshot(_Reader):
    """
    Foto inmutable del libro en un instante. Mismos metodos de lectura que Book,
    sin `apply`. La reciben risk.plan, el OrderManager y DecisionContext: nada
    que decide puede mutar el libro.
    """

    _state: _State
    _account_quote: str


# ---------------------------------------------------------------------------
# Politica de ajustes (D26, cambio e)
# ---------------------------------------------------------------------------


class AdjustmentPolicy(ABC):
    @abstractmethod
    def admit(self, adjustment: Adjustment, book: Book) -> None:
        """Levanta si el ajuste no corresponde."""


class ForbidAdjustments(AdjustmentPolicy):
    """Backtest: todo Adjustment es LedgerError. No existe exchange del que divergir."""

    def admit(self, adjustment: Adjustment, book: Book) -> None:
        raise LedgerError(
            f"ajuste rechazado: en backtest no hay ajustes (D26, cambio e). "
            f"{adjustment.market}/{adjustment.asset} {adjustment.amount}, motivo {adjustment.reason!r}"
        )


# ---------------------------------------------------------------------------
# Aritmetica exacta de las cotas
# ---------------------------------------------------------------------------


def _sign(x: Amount) -> int:
    return (x > 0) - (x < 0)


def _frac(x: Amount) -> Fraction:
    return Fraction(x)


def _side_sign_ok(side: int) -> bool:
    return type(side) is int and side in (1, -1)


# ---------------------------------------------------------------------------
# El libro
# ---------------------------------------------------------------------------


class _Pending:
    """Los cambios de un evento, juntados despues de validar y aplicados de una vez."""

    __slots__ = (
        "moves",
        "positions",
        "holdings",
        "totals",
        "units",
        "fills",
        "fill_totals",
        "trips",
        "trade_id",
        "commission_of",
        "funding_source",
    )

    def __init__(self) -> None:
        self.moves: list[tuple[str, str, str, Amount]] = []  # (sleeve, market, asset, delta)
        self.positions: dict[InstrumentId, PositionView] = {}
        self.holdings: dict[tuple[str, str], HoldingView] = {}
        self.totals: list[tuple[str, str, Amount]] = []  # (sleeve, campo, delta)
        self.units: Amount = ZERO
        self.fills: dict[str, Fill] = {}
        self.fill_totals: dict[InstrumentId, FillTotals] = {}
        self.trips: dict[InstrumentId, TripView] = {}
        self.trade_id: str | None = None  # trade_id de un Fill o de una Liquidation
        self.commission_of: str | None = None  # fill_trade_id de una Commission
        self.funding_source: str | None = None  # source de un FundingPayment


class Book(_Reader):
    """Proyeccion del diario. Solo cambia por `apply`. Recomputable desde cero (F3.3)."""

    __slots__ = ("_state", "_assets", "_account_quote", "_adjustments")

    def __init__(self, assets: AssetBook, *, account_quote: str, adjustments: AdjustmentPolicy) -> None:
        if type(assets) is not AssetBook:
            raise TypeError(f"Book recibe un AssetBook, llego {type(assets).__name__}")
        if not isinstance(adjustments, AdjustmentPolicy):
            raise TypeError(f"Book recibe una AdjustmentPolicy, llego {type(adjustments).__name__}")
        assets.precision(account_quote)  # KeyError si la moneda de la cuenta no tiene precision
        self._state = _State()
        self._assets = assets
        self._account_quote = account_quote
        self._adjustments = adjustments

    @property
    def assets(self) -> AssetBook:
        return self._assets

    def snapshot(self) -> BookSnapshot:
        return BookSnapshot(self._state.copy(), self._account_quote)

    def _fill_of(self, trade_id: str) -> Fill | None:
        """El Fill registrado con ese trade_id (el que valua su comision). Lo usa el Ledger para I6c."""
        return self._state.fills.get(trade_id)

    # -- apply ---------------------------------------------------------------

    def apply(self, event: LedgerEvent) -> None:
        """Valida el evento contra el estado y lo asienta. LedgerError si no corresponde; nada cambia."""
        try:
            handler = _HANDLERS[type(event)]
        except KeyError:
            raise LedgerError(
                f"evento desconocido para el libro: {type(event).__name__}. "
                f"Validos: {sorted(t.__name__ for t in _HANDLERS)}"
            ) from None
        pending = _Pending()
        handler(self, event, pending)
        self._commit(event.header.sleeve, pending)

    def _commit(self, sleeve: str, p: _Pending) -> None:
        s = self._state
        if sleeve not in s.totals:
            s.totals[sleeve] = _ZERO_TOTALS
        for sl, market, asset, delta in p.moves:
            if sl not in s.totals:
                s.totals[sl] = _ZERO_TOTALS
            s.balances[(market, asset)] = s.balances.get((market, asset), ZERO) + delta
            key = (sl, market, asset)
            s.sleeve_balances[key] = s.sleeve_balances.get(key, ZERO) + delta
        for sl, name, delta in p.totals:
            current = s.totals.get(sl, _ZERO_TOTALS)
            s.totals[sl] = replace(current, **{name: getattr(current, name) + delta})
        s.positions.update(p.positions)
        s.holdings.update(p.holdings)
        s.units = s.units + p.units
        s.fills.update(p.fills)
        s.fill_totals.update(p.fill_totals)
        s.trips.update(p.trips)
        if p.trade_id is not None:
            s.trade_ids.add(p.trade_id)
        if p.commission_of is not None:
            s.commissioned.add(p.commission_of)
        if p.funding_source is not None:
            s.funding_sources.add(p.funding_source)

    # -- chequeos comunes ----------------------------------------------------

    def _require_asset(self, asset: str, event: object) -> Amount:
        if asset not in self._assets.assets():
            raise LedgerError(
                f"{type(event).__name__}: activo sin precision {asset!r}. Conocidos: "
                f"{sorted(self._assets.assets())}"
            )
        return self._assets.precision(asset)

    def _quote_unit(self) -> Amount:
        return self._assets.precision(self._account_quote)

    def _owner_of(self, market: str, asset: str) -> tuple[str, str | None] | None:
        """(sleeve, estrategia) dueña de la moneda en esa billetera (D9), o None si nadie tiene cantidad."""
        for p in self._state.positions.values():
            if p.instrument.market == market and p.base == asset and p.qty > 0:
                return (p.sleeve, p.strategy_id)
        holding = self._state.holdings.get((market, asset))
        if holding is not None and holding.qty > 0:
            return (ACCOUNT_SLEEVE, None)
        return None

    def _require_owner(
        self, market: str, asset: str, sleeve: str, strategy: str | None, event: object
    ) -> None:
        owner = self._owner_of(market, asset)
        if owner is not None and owner != (sleeve, strategy):
            raise LedgerError(
                f"{type(event).__name__}: {asset} en {market} tiene otro dueño (D9): {owner}, "
                f"el evento es de {(sleeve, strategy)}"
            )

    def _open_perp_position(self, event: FundingPayment | Liquidation) -> PositionView:
        instrument = event.instrument
        rules = _market_rules(instrument.market)
        if not rules.has_margin:
            raise LedgerError(f"{type(event).__name__} en {instrument.market}: solo existe en USD-M (FM.6)")
        pos = self._state.positions.get(instrument)
        if pos is None or pos.qty == 0 or not pos.is_open:
            raise LedgerError(f"{type(event).__name__} sin posicion abierta en {instrument}")
        if (event.header.sleeve, event.header.strategy_id) != (pos.sleeve, pos.strategy_id):
            raise LedgerError(
                f"{type(event).__name__} de {(event.header.sleeve, event.header.strategy_id)} "
                "sobre una posicion de "
                f"{(pos.sleeve, pos.strategy_id)} (D9)"
            )
        return pos


# ---------------------------------------------------------------------------
# Asientos (tabla de 4.2)
# ---------------------------------------------------------------------------


def _apply_deposit(book: Book, e: Deposit, p: _Pending) -> None:
    book._require_asset(e.asset, e)
    if e.amount <= 0:
        raise LedgerError(f"Deposit con monto no positivo: {e.amount}")
    if e.units < 0:
        raise LedgerError(f"Deposit con cuotas negativas: {e.units}")
    sleeve = e.header.sleeve
    if e.asset == book.account_quote:
        if e.valued_quote != e.amount:
            raise LedgerError(
                f"Deposit en la moneda de la cuenta con valued_quote {e.valued_quote} distinto "
                f"del monto {e.amount}"
            )
        p.totals.append((sleeve, "deposits_net", e.amount))
    else:
        # El unico deposito en otro activo es el de una tenencia de la cuenta (D11).
        if sleeve != ACCOUNT_SLEEVE:
            raise LedgerError(
                f"Deposit de {e.asset} (no es {book.account_quote}) a nombre de {sleeve!r}: solo se acepta "
                f"como tenencia de la cuenta (sleeve {ACCOUNT_SLEEVE!r}, D11)"
            )
        if e.valued_quote <= 0:
            raise LedgerError(
                f"Deposit de una tenencia sin valor en la moneda de la cuenta: {e.valued_quote}"
            )
        book._require_owner(e.market, e.asset, sleeve, e.header.strategy_id, e)
        current = book._state.holdings.get((e.market, e.asset), HoldingView(e.market, e.asset, ZERO, ZERO))
        p.holdings[(e.market, e.asset)] = replace(
            current, qty=current.qty + e.amount, cost_basis=current.cost_basis + e.valued_quote
        )
        p.totals.append((sleeve, "deposits_net", e.valued_quote))
    p.moves.append((sleeve, e.market, e.asset, e.amount))
    p.units = e.units


def _apply_withdrawal(book: Book, e: Withdrawal, p: _Pending) -> None:
    book._require_asset(e.asset, e)
    if e.amount <= 0:
        raise LedgerError(f"Withdrawal con monto no positivo: {e.amount}")
    if e.units < 0:
        raise LedgerError(f"Withdrawal con cuotas negativas: {e.units}")
    if e.asset != book.account_quote:
        raise LedgerError(
            f"Withdrawal de {e.asset}: solo se retira la moneda de la cuenta; retirar una tenencia "
            f"no tiene asiento en esta fase (D11)"
        )
    if e.valued_quote != e.amount:
        raise LedgerError(f"Withdrawal con valued_quote {e.valued_quote} distinto del monto {e.amount}")
    sleeve = e.header.sleeve
    p.moves.append((sleeve, e.market, e.asset, -e.amount))
    p.totals.append((sleeve, "deposits_net", -e.amount))
    p.units = -e.units


def _apply_transfer(book: Book, e: Transfer, p: _Pending) -> None:
    book._require_asset(e.asset, e)
    if e.amount <= 0:
        raise LedgerError(f"Transfer con monto no positivo: {e.amount}")
    if e.from_market == e.to_market:
        raise LedgerError(f"Transfer dentro de la misma billetera: {e.from_market}")
    if e.asset != book.account_quote:
        raise LedgerError(
            f"Transfer de {e.asset}: solo se transfiere la moneda de la cuenta ({book.account_quote}); "
            "mover una posicion o una tenencia entre billeteras no tiene asiento"
        )
    sleeve = e.header.sleeve
    p.moves.append((sleeve, e.from_market, e.asset, -e.amount))
    p.moves.append((sleeve, e.to_market, e.asset, e.amount))


def _check_quote_bound(
    book: Book, what: str, qty: Amount, price: Amount, quote_qty: Amount, side: int
) -> None:
    """
    Cota b: `quote_qty` a menos de una unidad de `qty x price`, del lado que no
    crea dinero (en una compra, `side = +1`, por encima; en una venta, por
    debajo). La usan el Fill y la Liquidation (que es una venta del lado de la
    posicion: `side = -lado`).
    """
    unit = _frac(book._quote_unit())
    exact = _frac(qty) * _frac(price)
    gap = (_frac(quote_qty) - exact) * side
    if not (0 <= gap < unit):
        raise LedgerError(
            f"{what}: quote_qty {quote_qty} no sale de {qty} x {price} "
            f"(cota b: en una {'compra' if side > 0 else 'venta'} tiene que quedar en [0, {unit}) "
            f"{'por encima' if side > 0 else 'por debajo'})"
        )


def _check_fill_common(book: Book, e: Fill) -> None:
    if not _side_sign_ok(e.side_sign):
        raise LedgerError(f"Fill {e.trade_id}: side_sign {e.side_sign!r}, validos +1 y -1")
    if e.qty <= 0:
        raise LedgerError(f"Fill {e.trade_id}: cantidad no positiva {e.qty}")
    if e.price <= 0:
        raise LedgerError(f"Fill {e.trade_id}: precio no positivo {e.price}")
    if e.quote_qty <= 0:
        raise LedgerError(f"Fill {e.trade_id}: quote_qty no positivo {e.quote_qty}")
    if e.trade_id in book._state.trade_ids:
        raise LedgerError(f"Fill con trade_id repetido (de un fill o de una liquidacion): {e.trade_id}")
    if e.quote != book.account_quote:
        raise LedgerError(
            f"Fill {e.trade_id}: quote {e.quote} no es la moneda de la cuenta {book.account_quote} (D13)"
        )
    if e.base == e.quote:
        raise LedgerError(f"Fill {e.trade_id}: base y quote iguales ({e.base})")
    book._require_asset(e.base, e)
    _check_quote_bound(book, f"Fill {e.trade_id}", e.qty, e.price, e.quote_qty, e.side_sign)
    pos = book._state.positions.get(e.instrument)
    if pos is not None and (pos.base, pos.quote) != (e.base, e.quote):
        raise LedgerError(
            f"Fill {e.trade_id}: base/quote {(e.base, e.quote)} no coinciden con la posicion de "
            f"{e.instrument}: {(pos.base, pos.quote)}"
        )


def _apply_fill(book: Book, e: Fill, p: _Pending) -> None:
    _check_fill_common(book, e)
    if e.header.sleeve == ACCOUNT_SLEEVE:
        _apply_account_purchase(book, e, p)
    else:
        strategy = e.header.strategy_id
        if strategy is None:
            raise LedgerError(f"Fill {e.trade_id} del sleeve {e.header.sleeve!r} sin estrategia (D9)")
        book._require_owner(e.instrument.market, e.base, e.header.sleeve, strategy, e)
        _market_rules(e.instrument.market).apply_fill(book, e, p, strategy)
    p.fills[e.trade_id] = e
    p.trade_id = e.trade_id


def _apply_account_purchase(book: Book, e: Fill, p: _Pending) -> None:
    """Compra a nombre de la cuenta (D11): va a la tenencia, no a una posicion."""
    market = e.instrument.market
    if not _market_rules(market).holds_assets:
        raise LedgerError(
            f"Fill {e.trade_id} a nombre de la cuenta en {market}: solo se compra una tenencia en spot"
        )
    if e.header.strategy_id is not None:
        raise LedgerError(f"Fill {e.trade_id} a nombre de la cuenta con estrategia {e.header.strategy_id!r}")
    if e.side_sign != 1 or e.role not in (FillRole.OPEN, FillRole.INCREASE):
        raise LedgerError(
            f"Fill {e.trade_id} a nombre de la cuenta: solo compras; vender una tenencia no tiene asiento "
            f"en esta fase (D11)"
        )
    if e.realized_pnl != 0 or e.margin_delta != 0:
        raise LedgerError(f"Fill {e.trade_id} a nombre de la cuenta con realized_pnl o margin_delta")
    book._require_owner(market, e.base, ACCOUNT_SLEEVE, None, e)
    current = book._state.holdings.get((market, e.base), HoldingView(market, e.base, ZERO, ZERO))
    p.holdings[(market, e.base)] = replace(
        current, qty=current.qty + e.qty, cost_basis=current.cost_basis + e.quote_qty
    )
    p.moves.append((ACCOUNT_SLEEVE, market, e.quote, -e.quote_qty))
    p.moves.append((ACCOUNT_SLEEVE, market, e.base, e.qty))


def _role_error(e: Fill, why: str) -> LedgerError:
    return LedgerError(f"Fill {e.trade_id} ({e.role.name}, lado {e.side_sign:+d}, {e.qty}): {why}")


def _new_trip(side: int) -> TripView:
    return TripView(side_sign=side, realized=ZERO, reduce_quote=ZERO, open_quote=ZERO, closed=False)


def _fill_totals_after(book: Book, instrument: InstrumentId, qty: Amount, margin: Amount) -> FillTotals:
    current = book._state.fill_totals.get(instrument, FillTotals(ZERO, ZERO))
    return FillTotals(signed_qty=current.signed_qty + qty, margin=current.margin + margin)


def _split_reduce(book: Book, e: Fill, pos: PositionView) -> None:
    """Chequeos comunes de REDUCE y CLOSE."""
    if not pos.is_open:
        raise _role_error(e, "no hay viaje abierto que reducir")
    if e.side_sign != -pos.side_sign:
        raise _role_error(e, f"del mismo lado que la posicion ({pos.side_sign:+d}): no reduce")
    if e.qty > pos.qty:
        raise _role_error(e, f"cruza cero: la posicion tiene {pos.qty}. Dar vuelta son dos fills")


class _SpotRules:
    """Spot: la cantidad es el saldo neto del activo base; solo largo (4.2)."""

    has_margin: Final = False
    holds_assets: Final = True
    base_commission: Final = True

    def apply_fill(self, book: Book, e: Fill, p: _Pending, strategy: str) -> None:
        if e.realized_pnl != 0 or e.margin_delta != 0:
            raise LedgerError(
                f"Fill spot {e.trade_id} con realized_pnl {e.realized_pnl} o margin_delta {e.margin_delta}"
            )
        pos = book._state.positions.get(e.instrument)
        role = e.role
        sleeve = e.header.sleeve
        if role in (FillRole.OPEN, FillRole.INCREASE):
            if e.side_sign != 1:
                raise _role_error(e, "en spot abrir o aumentar es comprar")
            if role is FillRole.OPEN:
                if pos is not None and pos.is_open:
                    raise _role_error(e, "OPEN sobre una posicion abierta")
                # El polvo se funde con la posicion siguiente del mismo dueño (4.2).
                qty = pos.qty if pos is not None else ZERO
                cost = pos.cost_basis if pos is not None else ZERO
                trip = (pos.round_trip if pos is not None else 0) + 1
                new = PositionView(
                    instrument=e.instrument,
                    base=e.base,
                    quote=e.quote,
                    strategy_id=strategy,
                    sleeve=sleeve,
                    side_sign=1,
                    qty=qty + e.qty,
                    cost_basis=cost + e.quote_qty,
                    entry_notional=ZERO,
                    margin=ZERO,
                    is_open=True,
                    round_trip=trip,
                    opened_at=e.header.at,
                )
                p.trips[e.instrument] = replace(_new_trip(1), open_quote=e.quote_qty)
            else:
                if pos is None or not pos.is_open:
                    raise _role_error(e, "INCREASE sin posicion abierta")
                new = replace(pos, qty=pos.qty + e.qty, cost_basis=pos.cost_basis + e.quote_qty)
                trip_view = book._state.trips[e.instrument]
                p.trips[e.instrument] = replace(trip_view, open_quote=trip_view.open_quote + e.quote_qty)
        else:
            if pos is None:
                raise _role_error(e, "no hay posicion")
            _split_reduce(book, e, pos)
            if role is FillRole.REDUCE and e.qty == pos.qty:
                raise _role_error(e, "deja la cantidad en cero: es un CLOSE")
            assigned = money.split(pos.cost_basis, e.qty, pos.qty, book._quote_unit())
            realized = e.quote_qty - assigned
            new = replace(
                pos,
                qty=pos.qty - e.qty,
                cost_basis=pos.cost_basis - assigned,
                is_open=role is not FillRole.CLOSE,
            )
            p.totals.append((sleeve, "realized", realized))
            trip_view = book._state.trips[e.instrument]
            p.trips[e.instrument] = replace(
                trip_view,
                realized=trip_view.realized + realized,
                reduce_quote=trip_view.reduce_quote + e.quote_qty,
                closed=role is FillRole.CLOSE,
            )
        p.positions[e.instrument] = new
        p.fill_totals[e.instrument] = _fill_totals_after(book, e.instrument, e.side_sign * e.qty, ZERO)
        p.moves.append((sleeve, SPOT, e.quote, -e.side_sign * e.quote_qty))
        p.moves.append((sleeve, SPOT, e.base, e.side_sign * e.qty))


class _PerpRules:
    """USD-M: cantidad sin signo, entry_notional y margen aislado; el saldo solo se mueve con el realizado."""

    has_margin: Final = True
    holds_assets: Final = False
    base_commission: Final = False

    def apply_fill(self, book: Book, e: Fill, p: _Pending, strategy: str) -> None:
        pos = book._state.positions.get(e.instrument)
        role = e.role
        sleeve = e.header.sleeve
        unit = book._quote_unit()
        if role in (FillRole.OPEN, FillRole.INCREASE):
            if e.realized_pnl != 0:
                raise _role_error(e, f"abre o aumenta con realized_pnl {e.realized_pnl}")
            if e.margin_delta <= 0:
                raise _role_error(e, f"abre o aumenta con margin_delta {e.margin_delta} (tiene que ser > 0)")
            if role is FillRole.OPEN:
                if pos is not None and pos.qty != 0:
                    raise _role_error(e, "OPEN sobre una posicion abierta")
                trip = (pos.round_trip if pos is not None else 0) + 1
                new = PositionView(
                    instrument=e.instrument,
                    base=e.base,
                    quote=e.quote,
                    strategy_id=strategy,
                    sleeve=sleeve,
                    side_sign=e.side_sign,
                    qty=e.qty,
                    cost_basis=ZERO,
                    entry_notional=e.quote_qty,
                    margin=e.margin_delta,
                    is_open=True,
                    round_trip=trip,
                    opened_at=e.header.at,
                )
                p.trips[e.instrument] = replace(_new_trip(e.side_sign), open_quote=e.quote_qty)
            else:
                if pos is None or not pos.is_open:
                    raise _role_error(e, "INCREASE sin posicion abierta")
                if e.side_sign != pos.side_sign:
                    raise _role_error(e, "INCREASE del lado contrario a la posicion")
                new = replace(
                    pos,
                    qty=pos.qty + e.qty,
                    entry_notional=pos.entry_notional + e.quote_qty,
                    margin=pos.margin + e.margin_delta,
                )
                trip_view = book._state.trips[e.instrument]
                p.trips[e.instrument] = replace(trip_view, open_quote=trip_view.open_quote + e.quote_qty)
        else:
            if pos is None:
                raise _role_error(e, "no hay posicion")
            _split_reduce(book, e, pos)
            if role is FillRole.REDUCE and e.qty == pos.qty:
                raise _role_error(e, "deja la cantidad en cero: es un CLOSE")
            if role is FillRole.CLOSE and e.qty != pos.qty:
                raise _role_error(e, f"CLOSE de USD-M que no deja plano: la posicion tiene {pos.qty}")
            if e.margin_delta > 0:
                raise _role_error(e, f"reduce con margin_delta {e.margin_delta} positivo")
            assigned = money.split(pos.entry_notional, e.qty, pos.qty, unit)
            expected = pos.side_sign * (e.quote_qty - assigned)
            if e.realized_pnl != expected:
                raise _role_error(
                    e,
                    f"realized_pnl {e.realized_pnl} no es lado x (quote_qty - nocional asignado) "
                    f"= {expected} (I6b)",
                )
            # Cota d: la perdida no supera el margen liberado (mas una unidad).
            if -e.realized_pnl > -e.margin_delta + unit:
                raise _role_error(
                    e,
                    f"pierde {-e.realized_pnl} y libera {-e.margin_delta} de margen: un fill mas alla de la "
                    f"liquidacion (cota d, D8)",
                )
            margin = pos.margin + e.margin_delta
            notional = pos.entry_notional - assigned
            if role is FillRole.CLOSE and (margin != 0 or notional != 0):
                raise _role_error(e, f"CLOSE que deja margen {margin} o nocional {notional}")
            new = replace(
                pos,
                qty=pos.qty - e.qty,
                entry_notional=notional,
                margin=margin,
                is_open=role is not FillRole.CLOSE,
            )
            p.totals.append((sleeve, "realized", e.realized_pnl))
            p.moves.append((sleeve, USDM, e.quote, e.realized_pnl))
            trip_view = book._state.trips[e.instrument]
            p.trips[e.instrument] = replace(
                trip_view,
                realized=trip_view.realized + e.realized_pnl,
                reduce_quote=trip_view.reduce_quote + e.quote_qty,
                closed=role is FillRole.CLOSE,
            )
        p.positions[e.instrument] = new
        p.fill_totals[e.instrument] = _fill_totals_after(
            book, e.instrument, e.side_sign * e.qty, e.margin_delta
        )


_MARKET_RULES: Final[Mapping[str, _SpotRules | _PerpRules]] = {SPOT: _SpotRules(), USDM: _PerpRules()}


def _market_rules(market: str) -> _SpotRules | _PerpRules:
    try:
        return _MARKET_RULES[market]
    except KeyError:
        raise LedgerError(f"mercado sin asientos: {market!r}. Validos: {sorted(_MARKET_RULES)}") from None


def _apply_commission(book: Book, e: Commission, p: _Pending) -> None:
    if e.amount < 0:
        raise LedgerError(f"Commission negativa: {e.amount}")
    book._require_asset(e.asset, e)
    fill = book._state.fills.get(e.fill_trade_id)
    if fill is None:
        raise LedgerError(f"Commission de un fill que no existe: {e.fill_trade_id}")
    sleeve = e.header.sleeve
    if sleeve != fill.header.sleeve:
        raise LedgerError(
            f"Commission del sleeve {sleeve!r} sobre un fill del sleeve {fill.header.sleeve!r} "
            f"({e.fill_trade_id})"
        )
    if e.header.strategy_id != fill.header.strategy_id:
        raise LedgerError(
            f"Commission de la estrategia {e.header.strategy_id!r} sobre un fill de "
            f"{fill.header.strategy_id!r} ({e.fill_trade_id})"
        )
    if e.fill_trade_id in book._state.commissioned:
        raise LedgerError(f"Commission repetida: el fill {e.fill_trade_id} ya tiene su comision")
    p.commission_of = e.fill_trade_id
    if e.market != fill.instrument.market:
        raise LedgerError(f"Commission en {e.market} de un fill en {fill.instrument.market}")
    quote = book.account_quote
    if e.asset == quote:
        p.moves.append((sleeve, e.market, quote, -e.amount))
        p.totals.append((sleeve, "commissions", e.amount))
    elif e.asset == fill.base:
        _apply_base_commission(book, e, fill, p)
    else:
        _apply_third_asset_commission(book, e, p)


def _apply_base_commission(book: Book, e: Commission, fill: Fill, p: _Pending) -> None:
    """Comision en el activo base de una compra spot (D11): baja la cantidad y el costo base."""
    if not _market_rules(e.market).base_commission:
        raise LedgerError(
            f"Commission en el activo base {e.asset} de un instrumento de {e.market}: no existe"
        )
    if fill.side_sign != 1:
        raise LedgerError(f"Commission en el activo base {e.asset} de una venta ({e.fill_trade_id})")
    sleeve = e.header.sleeve
    value = money.quantize(e.amount * fill.price, book._quote_unit(), Rule.CHARGE)
    if sleeve == ACCOUNT_SLEEVE:
        key = (e.market, e.asset)
        holding = book._state.holdings.get(key)
        if holding is None:
            raise LedgerError(f"Commission en {e.asset} sin tenencia de la cuenta")
        if holding.qty < e.amount:
            raise LedgerError(
                f"Commission de {e.amount} {e.asset} mayor que la tenencia de la cuenta ({holding.qty})"
            )
        p.holdings[key] = replace(holding, qty=holding.qty - e.amount, cost_basis=holding.cost_basis - value)
    else:
        pos = book._state.positions.get(fill.instrument)
        if pos is None:
            raise LedgerError(f"Commission en {e.asset} sin posicion en {fill.instrument}")
        if pos.qty < e.amount:
            raise LedgerError(
                f"Commission de {e.amount} {e.asset} mayor que la posicion en {fill.instrument} ({pos.qty})"
            )
        p.positions[fill.instrument] = replace(pos, qty=pos.qty - e.amount, cost_basis=pos.cost_basis - value)
    p.moves.append((sleeve, e.market, e.asset, -e.amount))
    p.totals.append((sleeve, "commissions", value))


def _apply_third_asset_commission(book: Book, e: Commission, p: _Pending) -> None:
    """Comision en un tercer activo (D11): sale de la tenencia de la cuenta, a costo."""
    key = (e.market, e.asset)
    holding = book._state.holdings.get(key)
    if holding is None or holding.qty == 0:
        raise LedgerError(f"Commission en {e.asset} con la tenencia de la cuenta en cero ({e.market})")
    if e.amount > holding.qty:
        raise LedgerError(
            f"Commission de {e.amount} {e.asset} mayor que la tenencia de la cuenta "
            f"({holding.qty}) en {e.market}"
        )
    assigned = money.split(holding.cost_basis, e.amount, holding.qty, book._quote_unit())
    p.holdings[key] = replace(holding, qty=holding.qty - e.amount, cost_basis=holding.cost_basis - assigned)
    sleeve = e.header.sleeve
    quote = book.account_quote
    p.moves.append((ACCOUNT_SLEEVE, e.market, e.asset, -e.amount))
    # La estrategia le paga a la cuenta el costo de lo que uso: la billetera no cambia.
    p.moves.append((sleeve, e.market, quote, -assigned))
    p.moves.append((ACCOUNT_SLEEVE, e.market, quote, assigned))
    p.totals.append((sleeve, "commissions", assigned))


def _apply_funding(book: Book, e: FundingPayment, p: _Pending) -> None:
    if e.header.source in book._state.funding_sources:
        raise LedgerError(f"FundingPayment repetido: source {e.header.source!r} ya asentado")
    pos = book._open_perp_position(e)
    if e.asset != pos.quote:
        raise LedgerError(f"FundingPayment en {e.asset} sobre una posicion en {pos.quote}")
    # Cota a: el signo del flujo es el de -lado x tasa (o cero).
    if e.wallet_flow != 0 and _sign(e.wallet_flow) != -pos.side_sign * _sign(e.rate):
        raise LedgerError(
            f"FundingPayment con signo invertido (cota a): lado {pos.side_sign:+d}, tasa {e.rate}, "
            f"wallet_flow {e.wallet_flow}"
        )
    margin = pos.margin + e.margin_delta
    if e.wallet_flow < 0:
        if not (e.wallet_flow <= e.margin_delta <= 0):
            raise LedgerError(
                f"FundingPayment pagado: hace falta wallet_flow <= margin_delta <= 0, llego "
                f"{e.wallet_flow} y {e.margin_delta} (D8)"
            )
        if e.margin_delta > e.wallet_flow and margin != 0:
            raise LedgerError(
                f"FundingPayment con excedente ({e.wallet_flow - e.margin_delta}) que no deja el "
                "margen en cero "
                f"(queda {margin}, D8)"
            )
    elif e.margin_delta != 0:
        raise LedgerError(f"FundingPayment cobrado o nulo que mueve el margen: {e.margin_delta}")
    sleeve = e.header.sleeve
    p.moves.append((sleeve, USDM, e.asset, e.wallet_flow))
    p.totals.append((sleeve, "funding_paid", -e.wallet_flow))
    p.positions[e.instrument] = replace(pos, margin=margin)
    p.fill_totals[e.instrument] = _fill_totals_after(book, e.instrument, ZERO, e.margin_delta)
    p.funding_source = e.header.source


def _apply_liquidation(book: Book, e: Liquidation, p: _Pending) -> None:
    pos = book._open_perp_position(e)
    if e.quote != pos.quote:
        raise LedgerError(f"Liquidation en {e.quote} sobre una posicion en {pos.quote}")
    if e.trade_id in book._state.trade_ids:
        raise LedgerError(
            f"Liquidation con trade_id repetido (de un fill o de una liquidacion): {e.trade_id}"
        )
    if e.qty != pos.qty:
        raise LedgerError(f"Liquidation de {e.qty} sobre una posicion de {pos.qty}")
    if e.price <= 0 or e.quote_qty <= 0:
        raise LedgerError(f"Liquidation con precio {e.price} o quote_qty {e.quote_qty} no positivos")
    if e.liquidation_fee < 0:
        raise LedgerError(f"Liquidation con cargo negativo: {e.liquidation_fee}")
    if e.margin_delta != -pos.margin:
        raise LedgerError(f"Liquidation con margin_delta {e.margin_delta}: tiene que ser -{pos.margin}")
    if e.realized_pnl - e.liquidation_fee != e.margin_delta:
        raise LedgerError(
            f"Liquidation: realized_pnl - liquidation_fee = {e.realized_pnl - e.liquidation_fee}, "
            f"tiene que ser {e.margin_delta} (se pierde todo el margen, D8)"
        )
    # Sin esta cota, la c es circular: un quote_qty inventado mueve realizado y cargo por el mismo monto.
    _check_quote_bound(book, f"Liquidation {e.trade_id}", e.qty, e.price, e.quote_qty, -pos.side_sign)
    expected = pos.side_sign * (e.quote_qty - pos.entry_notional)
    if e.realized_pnl != expected:
        raise LedgerError(
            f"Liquidation: realized_pnl {e.realized_pnl} no es lado x (quote_qty - "
            f"entry_notional) = {expected} "
            f"(cota c)"
        )
    sleeve = e.header.sleeve
    p.moves.append((sleeve, USDM, e.quote, e.realized_pnl - e.liquidation_fee))
    p.totals.append((sleeve, "realized", e.realized_pnl))
    p.totals.append((sleeve, "liquidation_fees", e.liquidation_fee))
    p.positions[e.instrument] = replace(pos, qty=ZERO, entry_notional=ZERO, margin=ZERO, is_open=False)
    p.fill_totals[e.instrument] = _fill_totals_after(
        book, e.instrument, -pos.side_sign * pos.qty, e.margin_delta
    )
    trip_view = book._state.trips[e.instrument]
    p.trips[e.instrument] = replace(
        trip_view,
        realized=trip_view.realized + e.realized_pnl,
        reduce_quote=trip_view.reduce_quote + e.quote_qty,
        closed=True,
    )
    p.trade_id = e.trade_id


def _apply_adjustment(book: Book, e: Adjustment, p: _Pending) -> None:
    book._adjustments.admit(e, book)
    raise LedgerError(
        "ajuste admitido por la politica, pero el asiento de un ajuste admitido es de la Fase 5 (seccion 9)"
    )


_HANDLERS: Final[Mapping[type, Callable[[Book, LedgerEvent, _Pending], None]]] = {
    Deposit: _apply_deposit,  # type: ignore[dict-item]
    Withdrawal: _apply_withdrawal,  # type: ignore[dict-item]
    Transfer: _apply_transfer,  # type: ignore[dict-item]
    Fill: _apply_fill,  # type: ignore[dict-item]
    Commission: _apply_commission,  # type: ignore[dict-item]
    FundingPayment: _apply_funding,  # type: ignore[dict-item]
    Liquidation: _apply_liquidation,  # type: ignore[dict-item]
    Adjustment: _apply_adjustment,  # type: ignore[dict-item]
}


# ---------------------------------------------------------------------------
# Ledger: diario + libro + invariantes
# ---------------------------------------------------------------------------


class Ledger:
    """Diario + libro + invariantes. Es lo que recibe el loop (F4.1)."""

    __slots__ = ("_journal", "_assets", "_account_quote", "_adjustments", "_book", "_tally")

    def __init__(
        self, journal: Journal, assets: AssetBook, *, account_quote: str, adjustments: AdjustmentPolicy
    ) -> None:
        """
        Las invariantes se asertan siempre: no hay forma de apagarlas. Si el
        diario trae eventos, se proyectan.
        """
        self._journal = journal
        self._assets = assets
        self._account_quote = account_quote
        self._adjustments = adjustments
        self._book = Book(assets, account_quote=account_quote, adjustments=adjustments)
        self._tally = invariants.Tally()
        if len(journal):
            self._reproject()

    @classmethod
    def replay(
        cls, journal: Journal, assets: AssetBook, *, account_quote: str, adjustments: AdjustmentPolicy
    ) -> Ledger:
        """Reconstruccion desde el diario (F3.3, base de F3.10), asertando despues de cada evento."""
        return cls(journal, assets, account_quote=account_quote, adjustments=adjustments)

    @property
    def book(self) -> Book:
        return self._book

    @property
    def journal(self) -> Journal:
        return self._journal

    def _fill_for_unit_cost(self, event: LedgerEvent) -> Fill | None:
        if type(event) is Fill:
            return event
        if type(event) is Commission:
            return self._book._fill_of(event.fill_trade_id)
        return None

    def _apply_checked(self, event: LedgerEvent) -> None:
        """Aplica, suma al Tally y asierta I1 a I6 (I6c contra el estado anterior)."""
        before = dict(self._book._state.positions)
        self._book.apply(event)
        self._tally.add(event)
        invariants.check_all(self._book, self._tally, self._assets)
        after = self._book._state.positions
        fill = self._fill_for_unit_cost(event)
        for instrument in sorted(set(before) | set(after), key=_instrument_order):
            invariants.check_unit_cost_step(
                before.get(instrument), event, after.get(instrument), self._assets, fill=fill
            )

    def _reproject(self) -> None:
        """Libro y Tally desde cero, desde el diario. Con diario no vacio, exige el contexto de dinero."""
        if len(self._journal):
            require_money_context()
        self._book = Book(self._assets, account_quote=self._account_quote, adjustments=self._adjustments)
        self._tally = invariants.Tally()
        for event in self._journal:
            self._apply_checked(event)

    def append(self, event: LedgerEvent) -> LedgerEvent:
        """require_money_context(); aplica al libro; asierta I1 a I6; y recien ahi agrega al diario."""
        require_money_context()
        try:
            self._apply_checked(event)
            return self._journal.append(event)
        except BaseException:
            self._reproject()
            raise

    def append_batch(self, events: Sequence[LedgerEvent]) -> tuple[LedgerEvent, ...]:
        """
        Aplica todos, asierta despues de cada uno, y agrega al diario con
        Journal.append_batch. Si uno falla, no entra ninguno, y el libro y el
        Tally se reproyectan desde el diario.
        """
        require_money_context()
        try:
            for event in events:
                self._apply_checked(event)
            return self._journal.append_batch(events)
        except BaseException:
            self._reproject()
            raise
