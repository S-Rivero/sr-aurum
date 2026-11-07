"""
Generador de eventos del libro para los property tests (FASE_2_DISENO.md, F3.12; seccion 6.1,
`test_invariants_hold_after_every_event`).

Es la especificacion de que secuencias tiene que aguantar el libro. Un modelo
propio de la cuenta (`VenueModel`, un venue en miniatura con su propia
aritmetica, que NO usa el libro) propone eventos validos como los informaria un
venue, con los montos calculados una sola vez y redondeados como dice DM1:

- aportes y retiros repartidos por sleeve, con sus cuotas; transferencias
  entre billeteras dentro de un sleeve;
- fills spot y USD-M de apertura, aumento, parcial, parcial de parcial, cierre
  con y sin residuo (polvo que se funde con la compra siguiente) y `flip` en
  dos fills;
- comisiones en quote, en el activo base, en un tercer activo (BNB, con su
  tenencia, su deposito valuado y su compra a nombre de la cuenta), de monto
  cero y mayores que el resultado;
- funding de los dos signos contra el margen y con excedente contra la caja
  (y la liquidacion cuando la caja tampoco alcanza, D8);
- liquidaciones con PnL negativo y positivo;
- reloj desordenado (`at` no monotono);
- reinicios (replay en un punto y seguir);
- un porcentaje de eventos invalidos que el libro tiene que rechazar con
  `LedgerError` sin moverse (cantidad cero, rol incoherente, cruce de cero,
  comision sin fill, de otro sleeve, de otra estrategia o repetida,
  `Adjustment`, funding con el signo invertido o repetido, `quote_qty` fuera
  de la cota b en un fill o en una liquidacion, liquidacion mal repartida,
  deposito de un activo que no es de la cuenta, retiro de una tenencia, dueño
  ajeno, base equivocada, PnL en spot), solos o al final de un lote valido.

Cada paso lleva la vista del modelo despues del paso (`Step.expect`, con
`model_view`): caja por sleeve y billetera, posicion por estrategia, tenencias
y cuotas. Los property tests la comparan contra `book_view` del libro.

Al final, `flatten` deja todo USD-M plano, para el oraculo de caja.
"""

from __future__ import annotations

import copy
from dataclasses import dataclass, field, replace
from decimal import Decimal
from fractions import Fraction

from hypothesis import strategies as st

from sr_aurum.domain import money
from sr_aurum.domain.account import ACCOUNT_SLEEVE, AssetBook, AssetSpec
from sr_aurum.domain.money import Rule, money_context
from sr_aurum.domain.types import InstrumentId
from sr_aurum.ledger.book import ForbidAdjustments, Ledger
from sr_aurum.ledger.events import (
    Adjustment,
    Commission,
    Deposit,
    EventHeader,
    Fill,
    FillRole,
    FundingPayment,
    LedgerEvent,
    Liquidation,
    Transfer,
    Withdrawal,
)
from sr_aurum.ledger.journal import MemoryJournal

D = Decimal
QUOTE = "USDT"
U = D("0.00000001")  # precision de todos los activos del generador
ASSETS = AssetBook([AssetSpec(a, U) for a in (QUOTE, "BTC", "ETH", "BNB")])
CUENTA = ACCOUNT_SLEEVE
SPOT, USDM = "spot", "usdm_perp"
SLEEVES = ("conservador", "agresivo")
BNB_PRICE = D("600")
UNITS_STEP = D("1E-18")


@dataclass(frozen=True)
class StrategyDef:
    name: str
    instrument: InstrumentId
    base: str
    sleeve: str
    price: Decimal  # precio de referencia


STRATEGIES = (
    StrategyDef("sb", InstrumentId(SPOT, "BTCUSDT"), "BTC", "conservador", D("60000")),
    StrategyDef("se", InstrumentId(SPOT, "ETHUSDT"), "ETH", "agresivo", D("3000")),
    StrategyDef("pb", InstrumentId(USDM, "BTCUSDT"), "BTC", "agresivo", D("60000")),
    StrategyDef("pe", InstrumentId(USDM, "ETHUSDT"), "ETH", "conservador", D("3000")),
)
BY_NAME = {s.name: s for s in STRATEGIES}
BNB_SPOT = InstrumentId(SPOT, "BNBUSDT")


# ---------------------------------------------------------------------------
# Construccion de eventos y del libro
# ---------------------------------------------------------------------------


def header(sleeve: str, strategy: str | None, at: int, source: str = "src") -> EventHeader:
    return EventHeader(seq=0, at=at, account="acc", sleeve=sleeve, strategy_id=strategy, source=source)


def make_ledger(journal: MemoryJournal | None = None) -> Ledger:
    return Ledger(
        journal if journal is not None else MemoryJournal(),
        ASSETS,
        account_quote=QUOTE,
        adjustments=ForbidAdjustments(),
    )


def replay(journal: MemoryJournal) -> Ledger:
    return Ledger.replay(journal, ASSETS, account_quote=QUOTE, adjustments=ForbidAdjustments())


def book_state(book) -> tuple:
    """Todo el estado publico del libro, comparable con ==."""
    positions = tuple(book.positions())
    return (
        tuple(sorted(book.wallets().items())),
        tuple(sorted(book.sleeve_wallets().items())),
        positions,
        tuple(book.holdings()),
        tuple((s, book.totals(s)) for s in book.sleeves()),
        book.units(),
        tuple((p.instrument, book.fill_totals(p.instrument), book.trip(p.instrument)) for p in positions),
    )


def journal_of(events: list[LedgerEvent]) -> MemoryJournal:
    journal = MemoryJournal()
    journal.append_batch(events)
    return journal


# ---------------------------------------------------------------------------
# El modelo: un venue en miniatura con aritmetica propia
# ---------------------------------------------------------------------------


@dataclass
class MPos:
    side: int = 1
    qty: Decimal = D(0)
    cost: Decimal = D(0)  # spot
    en: Decimal = D(0)  # USD-M
    margin: Decimal = D(0)
    is_open: bool = False
    leverage: int = 1


@dataclass
class VenueModel:
    cash: dict[tuple[str, str], Decimal] = field(default_factory=dict)  # (sleeve, market) -> quote
    pos: dict[str, MPos] = field(default_factory=lambda: {s.name: MPos() for s in STRATEGIES})
    hold: dict[str, list[Decimal]] = field(default_factory=lambda: {SPOT: [D(0), D(0)], USDM: [D(0), D(0)]})
    trades: int = 0
    units: Decimal = D(0)  # cuotas en circulacion (D15)
    fundings: int = 0  # cobros de funding emitidos: da el instante de cada uno (`source` unico)

    def c(self, sleeve: str, market: str) -> Decimal:
        return self.cash.get((sleeve, market), D(0))

    def add_cash(self, sleeve: str, market: str, delta: Decimal) -> None:
        self.cash[(sleeve, market)] = self.c(sleeve, market) + delta

    def margins(self, sleeve: str) -> Decimal:
        return sum(
            (
                self.pos[s.name].margin
                for s in STRATEGIES
                if s.sleeve == sleeve and s.instrument.market == USDM
            ),
            D(0),
        )

    def free(self, sleeve: str, market: str) -> Decimal:
        if market == USDM:
            return self.c(sleeve, USDM) - self.margins(sleeve)
        return self.c(sleeve, SPOT)

    def trade_id(self) -> str:
        self.trades += 1
        return f"t{self.trades}"

    def funding_ms(self) -> int:
        """Instante del proximo cobro de funding, cada 8 h: el `source` de cada uno es unico."""
        self.fundings += 1
        return self.fundings * 28_800_000


# ---------------------------------------------------------------------------
# Vista comparable del modelo y del libro (atribucion por sleeve y por estrategia)
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class ModelView:
    cash: tuple[tuple[str, str, Decimal], ...]  # (sleeve, mercado, caja en quote)
    positions: tuple[tuple[str, Decimal, Decimal, Decimal, Decimal, bool, int], ...]
    # (estrategia, qty, cost_basis, entry_notional, margin, is_open, lado si tiene cantidad)
    holdings: tuple[tuple[str, Decimal, Decimal], ...]  # (mercado, qty, costo) del BNB de la cuenta
    units: Decimal


_POCKETS = tuple((s, mkt) for s in (*SLEEVES, CUENTA) for mkt in (SPOT, USDM))


def model_view(m: VenueModel) -> ModelView:
    positions = []
    for sd in STRATEGIES:
        p = m.pos[sd.name]
        spot = sd.instrument.market == SPOT
        positions.append(
            (
                sd.name,
                p.qty,
                p.cost if spot else D(0),
                D(0) if spot else p.en,
                D(0) if spot else p.margin,
                p.is_open,
                p.side if p.qty > 0 else 0,
            )
        )
    return ModelView(
        cash=tuple((s, mkt, m.c(s, mkt)) for s, mkt in _POCKETS),
        positions=tuple(positions),
        holdings=tuple((mkt, m.hold[mkt][0], m.hold[mkt][1]) for mkt in (SPOT, USDM)),
        units=m.units,
    )


def book_view(book) -> ModelView:
    positions = []
    for sd in STRATEGIES:
        p = book.position(sd.instrument)
        if p is None:
            positions.append((sd.name, D(0), D(0), D(0), D(0), False, 0))
            continue
        assert p.strategy_id == sd.name and p.sleeve == sd.sleeve, p
        positions.append(
            (
                sd.name,
                p.qty,
                p.cost_basis,
                p.entry_notional,
                p.margin,
                p.is_open,
                p.side_sign if p.qty > 0 else 0,
            )
        )
    holdings = []
    for mkt in (SPOT, USDM):
        h = book.holding(mkt, "BNB")
        holdings.append((mkt, D(0), D(0)) if h is None else (mkt, h.qty, h.cost_basis))
    return ModelView(
        cash=tuple((s, mkt, book.sleeve_balance(s, mkt, QUOTE)) for s, mkt in _POCKETS),
        positions=tuple(positions),
        holdings=tuple(holdings),
        units=book.units(),
    )


@dataclass(frozen=True)
class Step:
    kind: str  # "valid", "invalid", "restart"
    events: tuple[LedgerEvent, ...] = ()
    batch: bool = False
    note: str = ""
    expect: ModelView | None = None  # el modelo despues del paso


class _Skip(Exception):
    """La accion no es factible en este estado: se sortea otra."""


def _price(draw, base: Decimal) -> Decimal:
    k = draw(st.integers(500_000, 1_500_000))
    tick = draw(st.sampled_from([D("0.01"), U]))
    return money.ratio(base * k, D(1_000_000), tick, Rule.CREDIT) or tick


def _quote_qty(qty: Decimal, price: Decimal, side: int) -> Decimal:
    """DM1 fila 3: una compra hacia arriba y una venta hacia abajo."""
    return money.quantize(qty * price, U, Rule.CHARGE if side > 0 else Rule.CREDIT)


def _units(draw, amount: Decimal) -> Decimal:
    k = draw(st.integers(0, 2000))
    return money.ratio(amount * k, D(1000), UNITS_STEP, Rule.CREDIT)


def _commission(draw, m: VenueModel, *, market: str, quote_qty: Decimal, qty: Decimal, base: str, buy: bool):
    """(activo, monto, costo en quote para el sleeve, efecto) de una comision factible."""
    kinds = ["quote", "zero"]
    if buy and market == SPOT:
        kinds.append("base")
    if m.hold[market][0] > 0:
        kinds.append("bnb")
    kind = draw(st.sampled_from(kinds))
    rate = draw(st.sampled_from([D("0.001"), D("0.00075"), D("0.0005"), D("0.05")]))
    if kind == "zero":
        return (QUOTE, D(0), D(0), kind)
    if kind == "quote":
        a = money.quantize(quote_qty * rate, U, Rule.CHARGE)
        return (QUOTE, a, a, kind)
    if kind == "base":
        a = money.quantize(qty * rate, U, Rule.CHARGE)
        return (base, a, D(0), kind)
    a = money.ratio(quote_qty * rate, BNB_PRICE, U, Rule.CHARGE)
    held, cost = m.hold[market]
    if a > held or a == 0:
        a = held
    b = money.split(cost, a, held, U)
    return ("BNB", a, b, kind)


def _apply_commission_to_model(
    m: VenueModel,
    sleeve: str,
    market: str,
    asset: str,
    a: Decimal,
    b: Decimal,
    kind: str,
    pos: MPos | None,
    price: Decimal,
) -> None:
    if kind == "quote":
        m.add_cash(sleeve, market, -a)
    elif kind == "base":
        v = money.quantize(a * price, U, Rule.CHARGE)
        if pos is None:  # compra de la cuenta
            m.hold[market][0] -= a
            m.hold[market][1] -= v
        else:
            pos.qty -= a
            pos.cost -= v
    elif kind == "bnb":
        m.hold[market][0] -= a
        m.hold[market][1] -= b
        m.add_cash(sleeve, market, -b)
        m.add_cash(CUENTA, market, b)


def _fill(
    sd: StrategyDef | None,
    *,
    sleeve: str,
    strategy: str | None,
    instrument: InstrumentId,
    base: str,
    side: int,
    qty: Decimal,
    price: Decimal,
    quote_qty: Decimal,
    rp: Decimal,
    md: Decimal,
    role: FillRole,
    trade_id: str,
    at: int,
    filled: bool,
) -> Fill:
    return Fill(
        header(sleeve, strategy, at, source=f"coid-{trade_id}"),
        instrument,
        base,
        QUOTE,
        side,
        qty,
        price,
        quote_qty,
        rp,
        md,
        role,
        "taker",
        trade_id,
        qty,
        None,
        filled,
    )


def _commission_event(
    sleeve: str, strategy: str | None, market: str, trade_id: str, asset: str, amount: Decimal, at: int
) -> Commission:
    return Commission(header(sleeve, strategy, at, source=trade_id), trade_id, market, asset, amount)


# -- acciones validas: cada una muta el modelo y devuelve eventos -----------------


def act_deposit(draw, m: VenueModel, at: int) -> list[LedgerEvent]:
    sleeve = draw(st.sampled_from((*SLEEVES, CUENTA)))
    market = draw(st.sampled_from((SPOT, USDM)))
    cents = draw(st.integers(1_000, 500_000))
    extra = draw(st.integers(0, 99_999_999))
    amount = D(cents) / 100 + D(extra) * U
    units = _units(draw, amount)
    m.add_cash(sleeve, market, amount)
    m.units += units
    return [Deposit(header(sleeve, None, at, "schedule"), market, QUOTE, amount, amount, units)]


def act_deposit_bnb(draw, m: VenueModel, at: int) -> list[LedgerEvent]:
    market = draw(st.sampled_from((SPOT, USDM)))
    amount = D(draw(st.integers(1, 100_000_000))) * U
    valued = money.quantize(amount * BNB_PRICE, U, Rule.CHARGE)
    if valued == 0:
        raise _Skip
    m.hold[market][0] += amount
    m.hold[market][1] += valued
    units = _units(draw, valued)
    m.units += units
    return [Deposit(header(CUENTA, None, at, "bnb"), market, "BNB", amount, valued, units)]


def act_withdrawal(draw, m: VenueModel, at: int) -> list[LedgerEvent]:
    sleeve = draw(st.sampled_from((*SLEEVES, CUENTA)))
    market = draw(st.sampled_from((SPOT, USDM)))
    free = m.free(sleeve, market)
    frac = draw(st.integers(1, 1000))
    amount = money.ratio(free * frac, D(1000), U, Rule.QTY) if free > 0 else D(0)
    if amount <= 0:
        raise _Skip
    m.add_cash(sleeve, market, -amount)
    # Se rescatan a lo sumo las cuotas en circulacion (I3).
    units = money.ratio(m.units * draw(st.integers(0, 1000)), D(1000), UNITS_STEP, Rule.CREDIT)
    m.units -= units
    return [Withdrawal(header(sleeve, None, at, "out"), market, QUOTE, amount, amount, units)]


def act_transfer(draw, m: VenueModel, at: int) -> list[LedgerEvent]:
    sleeve = draw(st.sampled_from((*SLEEVES, CUENTA)))
    src = draw(st.sampled_from((SPOT, USDM)))
    dst = USDM if src == SPOT else SPOT
    free = m.free(sleeve, src)
    amount = money.ratio(free * draw(st.integers(1, 1000)), D(1000), U, Rule.QTY) if free > 0 else D(0)
    if amount <= 0:
        raise _Skip
    m.add_cash(sleeve, src, -amount)
    m.add_cash(sleeve, dst, amount)
    return [Transfer(header(sleeve, None, at, "move"), QUOTE, amount, src, dst)]


def act_spot_buy(draw, m: VenueModel, at: int) -> list[LedgerEvent]:
    sd = BY_NAME[draw(st.sampled_from(("sb", "se")))]
    pos = m.pos[sd.name]
    price = _price(draw, sd.price)
    step = draw(st.sampled_from([D("0.00001"), U]))
    free = m.free(sd.sleeve, SPOT)
    budget = money.ratio(free * draw(st.integers(1, 900)), D(1000), U, Rule.QTY)
    total = money.ratio(budget, price, step, Rule.QTY)
    if total <= 0:
        raise _Skip
    parts = draw(st.integers(1, 3))
    events: list[LedgerEvent] = []
    left = total
    for i in range(parts):
        qty = (
            left if i == parts - 1 else money.quantize(left * D(draw(st.integers(1, 9))) / 10, step, Rule.QTY)
        )
        if qty <= 0:
            continue
        left -= qty
        quote_qty = _quote_qty(qty, price, 1)
        role = FillRole.INCREASE if pos.is_open else FillRole.OPEN
        tid = m.trade_id()
        asset, a, b, kind = _commission(
            draw, m, market=SPOT, quote_qty=quote_qty, qty=qty, base=sd.base, buy=True
        )
        need = quote_qty + (a if kind == "quote" else b)
        if need > m.free(sd.sleeve, SPOT):
            break
        m.add_cash(sd.sleeve, SPOT, -quote_qty)
        pos.qty += qty
        pos.cost += quote_qty
        pos.is_open = True
        _apply_commission_to_model(m, sd.sleeve, SPOT, asset, a, b, kind, pos, price)
        events.append(
            _fill(
                sd,
                sleeve=sd.sleeve,
                strategy=sd.name,
                instrument=sd.instrument,
                base=sd.base,
                side=1,
                qty=qty,
                price=price,
                quote_qty=quote_qty,
                rp=D(0),
                md=D(0),
                role=role,
                trade_id=tid,
                at=at,
                filled=i == parts - 1,
            )
        )
        events.append(_commission_event(sd.sleeve, sd.name, SPOT, tid, asset, a, at))
    if not events:
        raise _Skip
    return events


def act_spot_sell(draw, m: VenueModel, at: int) -> list[LedgerEvent]:
    sd = BY_NAME[draw(st.sampled_from(("sb", "se")))]
    pos = m.pos[sd.name]
    if not pos.is_open or pos.qty <= 0:
        raise _Skip
    price = _price(draw, sd.price)
    close = draw(st.booleans())
    step = draw(st.sampled_from([D("0.00001"), U]))
    if close:
        qty = money.quantize(pos.qty, step, Rule.QTY)
        role = FillRole.CLOSE
    else:
        qty = money.quantize(pos.qty * D(draw(st.integers(1, 9))) / 10, step, Rule.QTY)
        role = FillRole.REDUCE
        if qty >= pos.qty:
            raise _Skip
    if qty <= 0:
        raise _Skip
    quote_qty = _quote_qty(qty, price, -1)
    if quote_qty <= 0:
        raise _Skip
    tid = m.trade_id()
    asset, a, b, kind = _commission(
        draw, m, market=SPOT, quote_qty=quote_qty, qty=qty, base=sd.base, buy=False
    )
    if m.free(sd.sleeve, SPOT) + quote_qty < (a if kind == "quote" else b):
        raise _Skip
    assigned = money.split(pos.cost, qty, pos.qty, U)
    pos.cost -= assigned
    pos.qty -= qty
    pos.is_open = role is not FillRole.CLOSE
    m.add_cash(sd.sleeve, SPOT, quote_qty)
    _apply_commission_to_model(m, sd.sleeve, SPOT, asset, a, b, kind, pos, price)
    return [
        _fill(
            sd,
            sleeve=sd.sleeve,
            strategy=sd.name,
            instrument=sd.instrument,
            base=sd.base,
            side=-1,
            qty=qty,
            price=price,
            quote_qty=quote_qty,
            rp=D(0),
            md=D(0),
            role=role,
            trade_id=tid,
            at=at,
            filled=draw(st.booleans()),
        ),
        _commission_event(sd.sleeve, sd.name, SPOT, tid, asset, a, at),
    ]


def act_account_purchase(draw, m: VenueModel, at: int) -> list[LedgerEvent]:
    price = _price(draw, BNB_PRICE)
    free = m.free(CUENTA, SPOT)
    budget = money.ratio(free * draw(st.integers(1, 900)), D(1000), U, Rule.QTY)
    qty = money.ratio(budget, price, U, Rule.QTY)
    if qty <= 0:
        raise _Skip
    quote_qty = _quote_qty(qty, price, 1)
    tid = m.trade_id()
    asset, a, b, kind = _commission(draw, m, market=SPOT, quote_qty=quote_qty, qty=qty, base="BNB", buy=True)
    if kind == "bnb":
        kind, asset = "base", "BNB"  # en una compra de BNB, el BNB es el activo base
    if quote_qty + (a if kind == "quote" else 0) > free:
        raise _Skip
    role = FillRole.INCREASE if m.hold[SPOT][0] > 0 else FillRole.OPEN
    m.add_cash(CUENTA, SPOT, -quote_qty)
    m.hold[SPOT][0] += qty
    m.hold[SPOT][1] += quote_qty
    _apply_commission_to_model(m, CUENTA, SPOT, asset, a, b, kind, None, price)
    return [
        _fill(
            None,
            sleeve=CUENTA,
            strategy=None,
            instrument=BNB_SPOT,
            base="BNB",
            side=1,
            qty=qty,
            price=price,
            quote_qty=quote_qty,
            rp=D(0),
            md=D(0),
            role=role,
            trade_id=tid,
            at=at,
            filled=True,
        ),
        _commission_event(CUENTA, None, SPOT, tid, asset, a, at),
    ]


def _perp_open(
    draw, m: VenueModel, sd: StrategyDef, side: int, at: int, *, role: FillRole
) -> list[LedgerEvent]:
    pos = m.pos[sd.name]
    if role is FillRole.OPEN:
        leverage = draw(st.sampled_from([1, 2, 3, 5, 10]))
    else:
        leverage = pos.leverage
    price = _price(draw, sd.price)
    step = draw(st.sampled_from([D("0.001"), U]))
    free = m.free(sd.sleeve, USDM)
    budget = money.ratio(free * draw(st.integers(1, 900)), D(1000), U, Rule.QTY)
    qty = money.ratio(budget * leverage, price * D("1.06"), step, Rule.QTY)
    if qty <= 0:
        raise _Skip
    quote_qty = _quote_qty(qty, price, side)
    md = money.ratio(quote_qty, D(leverage), U, Rule.CHARGE)
    tid = m.trade_id()
    asset, a, b, kind = _commission(
        draw, m, market=USDM, quote_qty=quote_qty, qty=qty, base=sd.base, buy=side > 0
    )
    if md + (a if kind == "quote" else b) > free or md <= 0:
        raise _Skip
    pos.side = side
    pos.qty += qty
    pos.en += quote_qty
    pos.margin += md
    pos.is_open = True
    pos.leverage = leverage
    _apply_commission_to_model(m, sd.sleeve, USDM, asset, a, b, kind, pos, price)
    return [
        _fill(
            sd,
            sleeve=sd.sleeve,
            strategy=sd.name,
            instrument=sd.instrument,
            base=sd.base,
            side=side,
            qty=qty,
            price=price,
            quote_qty=quote_qty,
            rp=D(0),
            md=md,
            role=role,
            trade_id=tid,
            at=at,
            filled=draw(st.booleans()),
        ),
        _commission_event(sd.sleeve, sd.name, USDM, tid, asset, a, at),
    ]


def act_perp_open(draw, m: VenueModel, at: int) -> list[LedgerEvent]:
    sd = BY_NAME[draw(st.sampled_from(("pb", "pe")))]
    pos = m.pos[sd.name]
    if pos.is_open:
        return _perp_open(draw, m, sd, pos.side, at, role=FillRole.INCREASE)
    return _perp_open(draw, m, sd, draw(st.sampled_from([1, -1])), at, role=FillRole.OPEN)


def _avg_price(pos: MPos) -> Decimal:
    return money.ratio(pos.en, pos.qty, U, Rule.CREDIT)


def _liquidation(draw, m: VenueModel, sd: StrategyDef, at: int) -> list[LedgerEvent]:
    pos = m.pos[sd.name]
    avg = _avg_price(pos)
    side = pos.side
    rp = None
    if draw(st.booleans()):  # adversa: pierde a lo sumo el margen
        f = draw(st.integers(1, 900))
        price = money.ratio(
            avg * (1000 * pos.leverage - side * f), D(1000 * pos.leverage), D("0.01"), Rule.CREDIT
        )
        quote_qty = _quote_qty(pos.qty, price, -side)
        rp = side * (quote_qty - pos.en)
        if rp < -pos.margin or price <= 0 or quote_qty <= 0:
            rp = None
    if rp is None:  # favorable: el funding ya se comio el margen, PnL positivo
        g = draw(st.integers(1, 100))
        price = money.ratio(avg * (1000 + side * g), D(1000), D("0.01"), Rule.CREDIT)
        quote_qty = _quote_qty(pos.qty, price, -side)
        rp = side * (quote_qty - pos.en)
        if rp < -pos.margin or price <= 0:
            raise _Skip
    fee = pos.margin + rp
    md = -pos.margin
    tid = m.trade_id()
    event = Liquidation(
        header(sd.sleeve, sd.name, at, f"liq-{tid}"),
        sd.instrument,
        QUOTE,
        pos.qty,
        price,
        quote_qty,
        rp,
        fee,
        md,
        tid,
    )
    m.add_cash(sd.sleeve, USDM, rp - fee)
    m.pos[sd.name] = MPos(leverage=pos.leverage)
    return [event]


def _perp_close(draw, m: VenueModel, sd: StrategyDef, at: int, *, close: bool) -> list[LedgerEvent]:
    pos = m.pos[sd.name]
    if not pos.is_open:
        raise _Skip
    step = draw(st.sampled_from([D("0.001"), U]))
    if close:
        qty, role = pos.qty, FillRole.CLOSE
    else:
        qty = money.quantize(pos.qty * D(draw(st.integers(1, 9))) / 10, step, Rule.QTY)
        role = FillRole.REDUCE
        if qty <= 0 or qty >= pos.qty:
            raise _Skip
    avg = _avg_price(pos)
    f = draw(st.integers(-800, 500))
    price = money.ratio(
        avg * (1000 * pos.leverage + pos.side * f), D(1000 * pos.leverage), D("0.01"), Rule.CREDIT
    )
    if price <= 0:
        raise _Skip
    side = -pos.side
    quote_qty = _quote_qty(qty, price, side)
    if quote_qty <= 0:
        raise _Skip
    assigned = money.split(pos.en, qty, pos.qty, U)
    rp = pos.side * (quote_qty - assigned)
    md = -money.split(pos.margin, qty, pos.qty, U)
    tid = m.trade_id()
    asset, a, b, kind = _commission(
        draw, m, market=USDM, quote_qty=quote_qty, qty=qty, base=sd.base, buy=side > 0
    )
    free = m.free(sd.sleeve, USDM)
    if -rp > -md + U or free + rp - md - (a if kind == "quote" else b) < 0:
        raise _Skip
    pos.qty -= qty
    pos.en -= assigned
    pos.margin += md
    pos.is_open = not close
    m.add_cash(sd.sleeve, USDM, rp)
    _apply_commission_to_model(m, sd.sleeve, USDM, asset, a, b, kind, pos, price)
    return [
        _fill(
            sd,
            sleeve=sd.sleeve,
            strategy=sd.name,
            instrument=sd.instrument,
            base=sd.base,
            side=side,
            qty=qty,
            price=price,
            quote_qty=quote_qty,
            rp=rp,
            md=md,
            role=role,
            trade_id=tid,
            at=at,
            filled=True,
        ),
        _commission_event(sd.sleeve, sd.name, USDM, tid, asset, a, at),
    ]


def act_perp_reduce(draw, m: VenueModel, at: int) -> list[LedgerEvent]:
    sd = BY_NAME[draw(st.sampled_from(("pb", "pe")))]
    return _perp_close(draw, m, sd, at, close=draw(st.booleans()))


def act_perp_flip(draw, m: VenueModel, at: int) -> list[LedgerEvent]:
    """Dar vuelta son dos fills: CLOSE y OPEN del otro lado."""
    sd = BY_NAME[draw(st.sampled_from(("pb", "pe")))]
    side = m.pos[sd.name].side
    events = _perp_close(draw, m, sd, at, close=True)
    try:
        events += _perp_open(draw, m, sd, -side, at, role=FillRole.OPEN)
    except _Skip:
        pass
    return events


def act_funding(draw, m: VenueModel, at: int) -> list[LedgerEvent]:
    sd = BY_NAME[draw(st.sampled_from(("pb", "pe")))]
    pos = m.pos[sd.name]
    if not pos.is_open:
        raise _Skip
    rate = draw(
        st.sampled_from(
            [
                D(0),
                D("0.0001"),
                D("-0.0001"),
                D("0.0005"),
                D("-0.0005"),
                D("0.01"),
                D("-0.01"),
                D("0.06"),
                D("-0.06"),
                D("0.12"),
                D("-0.12"),
                D("0.2"),
                D("-0.2"),
            ]
        )
    )
    ref = _price(draw, sd.price)
    magnitude = pos.qty * ref * abs(rate)
    if pos.side * rate > 0:
        wallet_flow = -money.quantize(magnitude, U, Rule.CHARGE)
    else:
        wallet_flow = money.quantize(magnitude, U, Rule.CREDIT)
    if wallet_flow < 0:
        md = -min(-wallet_flow, pos.margin)
        excess = md - wallet_flow
        if m.free(sd.sleeve, USDM) < excess:
            # D8, regla 3: la caja libre del sleeve tampoco alcanza: se liquida.
            return _liquidation(draw, m, sd, at)
    else:
        md = D(0)
    m.add_cash(sd.sleeve, USDM, wallet_flow)
    pos.margin += md
    return [
        FundingPayment(
            header(sd.sleeve, sd.name, at, f"funding:{sd.instrument.symbol}:{m.funding_ms()}"),
            sd.instrument,
            rate,
            ref,
            wallet_flow,
            md,
            QUOTE,
        )
    ]


def act_liquidation(draw, m: VenueModel, at: int) -> list[LedgerEvent]:
    sd = BY_NAME[draw(st.sampled_from(("pb", "pe")))]
    if not m.pos[sd.name].is_open:
        raise _Skip
    return _liquidation(draw, m, sd, at)


VALID_ACTIONS = (
    (act_deposit, 4),
    (act_deposit_bnb, 1),
    (act_withdrawal, 1),
    (act_transfer, 1),
    (act_account_purchase, 1),
    (act_spot_buy, 4),
    (act_spot_sell, 3),
    (act_perp_open, 4),
    (act_perp_reduce, 3),
    (act_perp_flip, 1),
    (act_funding, 3),
    (act_liquidation, 1),
)
_WEIGHTED = tuple(a for a, w in VALID_ACTIONS for _ in range(w))


# -- eventos invalidos: el libro los rechaza con LedgerError y no se mueve ------------


def _first_fill(events: list[LedgerEvent]) -> Fill | None:
    return next((e for e in events if type(e) is Fill), None)


def invalid_events(draw, m: VenueModel, at: int) -> tuple[list[LedgerEvent], str]:
    """Un evento invalido (o un lote valido que termina en uno). Se arma sobre una copia del modelo."""
    clone = copy.deepcopy(m)
    kind = draw(
        st.sampled_from(
            [
                "zero_qty",
                "open_on_open",
                "cross_zero",
                "orphan_commission",
                "adjustment",
                "inverted_funding",
                "quote_qty_off",
                "money_side",
                "liquidation_split",
                "deposit_btc",
                "commission_other_sleeve",
                "commission_other_strategy",
                "commission_twice",
                "funding_twice",
                "liquidation_quote_qty",
                "wrong_base",
                "withdraw_bnb",
                "intruder",
                "spot_realized",
            ]
        )
    )
    h = header("conservador", None, at, "bad")
    if kind == "adjustment":
        return [Adjustment(h, SPOT, QUOTE, D("1.788"), D("1.788"), "arreglo", "f-1")], kind
    if kind == "deposit_btc":
        return [Deposit(h, SPOT, "BTC", D("0.1"), D("6000"), D(0))], kind
    if kind == "withdraw_bnb":
        return [Withdrawal(header(CUENTA, None, at), SPOT, "BNB", D("0.01"), D("6"), D(0))], kind
    if kind == "orphan_commission":
        return [_commission_event("conservador", "sb", SPOT, "no-existe", QUOTE, D("1"), at)], kind
    if kind in (
        "zero_qty",
        "quote_qty_off",
        "money_side",
        "spot_realized",
        "commission_other_sleeve",
        "commission_other_strategy",
        "commission_twice",
    ):
        events = act_spot_buy(draw, clone, at) if kind != "zero_qty" else act_perp_open(draw, clone, at)
        fill = _first_fill(events)
        assert fill is not None
        if kind == "zero_qty":
            bad = replace(fill, qty=D(0))
        elif kind == "quote_qty_off":
            bad = replace(fill, quote_qty=fill.quote_qty + 2 * U)
        elif kind == "money_side":
            if fill.quote_qty == fill.qty * fill.price:  # exacto: una unidad abajo crea dinero
                bad = replace(fill, quote_qty=fill.quote_qty - U)
            else:
                bad = replace(fill, quote_qty=money.quantize(fill.qty * fill.price, U, Rule.CREDIT))
            if bad.quote_qty <= 0:
                bad = replace(fill, quote_qty=fill.quote_qty + U + U)
        elif kind == "spot_realized":
            bad = replace(fill, realized_pnl=D("1"))
        else:
            fee = events[events.index(fill) + 1]
            if kind == "commission_twice":
                return [fill, fee, fee], kind
            if kind == "commission_other_strategy":
                return [fill, replace(fee, header=replace(fee.header, strategy_id="otra"))], kind
            other = "agresivo" if fee.header.sleeve != "agresivo" else "conservador"
            return [fill, replace(fee, header=replace(fee.header, sleeve=other))], kind
        return [bad], kind
    if kind == "open_on_open":
        open_ = [s for s in ("sb", "se") if clone.pos[s].is_open]
        if not open_:
            raise _Skip
        sd = BY_NAME[open_[0]]
        events = act_spot_buy(draw, clone, at)
        fill = _first_fill(events)
        if fill is None or fill.instrument != sd.instrument:
            raise _Skip
        return [replace(fill, role=FillRole.OPEN)], kind
    if kind == "cross_zero":
        open_ = [s for s in ("pb", "pe") if clone.pos[s].is_open]
        if not open_:
            raise _Skip
        sd = BY_NAME[open_[0]]
        pos = clone.pos[sd.name]
        qty = pos.qty + U
        price = _avg_price(pos)
        quote_qty = _quote_qty(qty, price, -pos.side)
        tid = clone.trade_id()
        return [
            _fill(
                sd,
                sleeve=sd.sleeve,
                strategy=sd.name,
                instrument=sd.instrument,
                base=sd.base,
                side=-pos.side,
                qty=qty,
                price=price,
                quote_qty=quote_qty,
                rp=D(0),
                md=-pos.margin,
                role=FillRole.REDUCE,
                trade_id=tid,
                at=at,
                filled=True,
            )
        ], kind
    if kind == "inverted_funding":
        events = act_funding(draw, clone, at)
        f = events[0]
        if type(f) is not FundingPayment or f.wallet_flow == 0:
            raise _Skip
        return [replace(f, wallet_flow=-f.wallet_flow, margin_delta=D(0))], kind
    if kind == "funding_twice":
        events = act_funding(draw, clone, at)
        if type(events[0]) is not FundingPayment:
            raise _Skip
        return [events[0], events[0]], kind
    if kind == "liquidation_quote_qty":
        # Un quote_qty corrido dos unidades hacia el lado que crea dinero, con el PnL y el cargo
        # movidos juntos: la suma y la cota c cierran, solo la cota b lo ve.
        events = act_liquidation(draw, clone, at)
        liq = events[0]
        side = next(m.pos[s.name].side for s in STRATEGIES if s.instrument == liq.instrument)
        return [
            replace(
                liq,
                quote_qty=liq.quote_qty + side * 2 * U,
                realized_pnl=liq.realized_pnl + 2 * U,
                liquidation_fee=liq.liquidation_fee + 2 * U,
            )
        ], kind
    if kind == "liquidation_split":
        events = act_liquidation(draw, clone, at)
        liq = events[0]
        return [
            replace(liq, realized_pnl=liq.realized_pnl + U, liquidation_fee=liq.liquidation_fee + U)
        ], kind
    if kind == "wrong_base":
        if clone.pos["sb"].qty == 0:
            raise _Skip
        events = act_spot_buy(draw, clone, at)
        fill = _first_fill(events)
        if fill is None or fill.instrument != BY_NAME["sb"].instrument:
            raise _Skip
        return [replace(fill, base="ETH")], kind
    if kind == "intruder":
        if clone.pos["sb"].qty == 0:
            raise _Skip
        price = D("60000")
        qty = D("0.001")
        tid = clone.trade_id()
        return [
            _fill(
                None,
                sleeve="conservador",
                strategy="intruso",
                instrument=InstrumentId(SPOT, "BTCUSDT"),
                base="BTC",
                side=1,
                qty=qty,
                price=price,
                quote_qty=_quote_qty(qty, price, 1),
                rp=D(0),
                md=D(0),
                role=FillRole.OPEN,
                trade_id=tid,
                at=at,
                filled=True,
            )
        ], kind
    raise AssertionError(kind)  # pragma: no cover


# ---------------------------------------------------------------------------
# La estrategia de hypothesis
# ---------------------------------------------------------------------------


def flatten(draw, m: VenueModel, at: int) -> list[Step]:
    """Deja todo USD-M plano: cierra o liquida cada posicion abierta."""
    steps = []
    for name in ("pb", "pe"):
        if not m.pos[name].is_open:
            continue
        sd = BY_NAME[name]
        try:
            events = _perp_close(draw, m, sd, at, close=True)
        except _Skip:
            events = _liquidation(draw, m, sd, at)
        steps.append(Step("valid", tuple(events), batch=True, note="flatten", expect=model_view(m)))
    return steps


@dataclass(frozen=True)
class Scenario:
    steps: tuple[Step, ...]
    model: VenueModel  # el estado final del modelo (costo de residuos y tenencias, independiente del libro)


@st.composite
def scenarios(draw, max_steps: int = 40, flat_at_end: bool = True) -> Scenario:
    with money_context():
        m = VenueModel()
        steps: list[Step] = []
        # Siempre arranca con caja en los dos sleeves y las dos billeteras.
        for sleeve in SLEEVES:
            for market in (SPOT, USDM):
                amount = D(draw(st.integers(100_000, 1_000_000))) / 100
                m.add_cash(sleeve, market, amount)
                m.units += amount
                steps.append(
                    Step(
                        "valid",
                        (Deposit(header(sleeve, None, 0, "inicial"), market, QUOTE, amount, amount, amount),),
                        expect=model_view(m),
                    )
                )
        if draw(st.booleans()):  # caja de la cuenta, para comprar BNB a su nombre
            amount = D(draw(st.integers(1_000, 100_000))) / 100
            m.add_cash(CUENTA, SPOT, amount)
            steps.append(
                Step(
                    "valid",
                    (Deposit(header(CUENTA, None, 0, "cuenta"), SPOT, QUOTE, amount, amount, D(0)),),
                    expect=model_view(m),
                )
            )
        n = draw(st.integers(1, max_steps))
        for _ in range(n):
            at = draw(st.integers(0, 10**12))  # reloj desordenado: `at` no es monotono
            roll = draw(st.integers(0, 99))
            if roll < 5:
                steps.append(Step("restart", expect=model_view(m)))
                continue
            if roll < 15:
                try:
                    events, note = invalid_events(draw, m, at)
                except _Skip:
                    continue
                steps.append(
                    Step(
                        "invalid",
                        tuple(events),
                        batch=len(events) > 1 or draw(st.booleans()),
                        note=note,
                        expect=model_view(m),
                    )
                )
                continue
            action = draw(st.sampled_from(_WEIGHTED))
            try:
                events = action(draw, m, at)
            except _Skip:
                continue
            steps.append(
                Step(
                    "valid",
                    tuple(events),
                    batch=draw(st.booleans()),
                    note=action.__name__,
                    expect=model_view(m),
                )
            )
        if flat_at_end:
            steps.extend(flatten(draw, m, draw(st.integers(0, 10**12))))
        return Scenario(tuple(steps), m)


# ---------------------------------------------------------------------------
# Oraculo de caja: desde los eventos, sin flows ni libro
# ---------------------------------------------------------------------------


def cash_oracle(events: list[LedgerEvent]) -> Fraction:
    """
    Caja en la moneda de la cuenta, desde los eventos: aportes en quote + ventas
    spot - compras spot - comisiones cobradas en quote - cargos de liquidacion -
    funding pagado + PnL de USD-M por viaje desde los quote_qty (lado x
    (lo que entro por los fills que reducen - lo que costaron los que abren)).
    Exige USD-M plano al final.
    """
    total = Fraction(0)
    trips: dict[InstrumentId, list] = {}  # instrumento -> [lado, sum reduce, sum open]
    for e in events:
        t = type(e)
        if t is Deposit and e.asset == QUOTE:
            total += Fraction(e.amount)
        elif t is Withdrawal and e.asset == QUOTE:
            total -= Fraction(e.amount)
        elif t is Fill and e.instrument.market == SPOT:
            total -= e.side_sign * Fraction(e.quote_qty)
        elif t is Fill:
            trip = trips.setdefault(e.instrument, [0, Fraction(0), Fraction(0)])
            if e.role in (FillRole.OPEN, FillRole.INCREASE):
                if e.role is FillRole.OPEN:
                    trip[:] = [e.side_sign, Fraction(0), Fraction(0)]
                trip[2] += Fraction(e.quote_qty)
            else:
                trip[1] += Fraction(e.quote_qty)
                if e.role is FillRole.CLOSE:
                    total += trip[0] * (trip[1] - trip[2])
        elif t is Commission and e.asset == QUOTE:
            total -= Fraction(e.amount)
        elif t is FundingPayment:
            total += Fraction(e.wallet_flow)
        elif t is Liquidation:
            trip = trips[e.instrument]
            trip[1] += Fraction(e.quote_qty)
            total += trip[0] * (trip[1] - trip[2])
            total -= Fraction(e.liquidation_fee)
    return total
