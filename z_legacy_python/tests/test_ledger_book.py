"""
El libro, caso por caso (FASE_2_DISENO.md, seccion 4.2 y seccion 6.1, "ledger").

Los ejemplos calculados de 4.2 (compra spot con comision en base, specs
neutrales, funding contra el margen y con excedente, comision en BNB), las
cuatro cotas sobre lo que informa el venue, los rechazos de `apply`, la
atomicidad del lote y la politica de ajustes. Los property tests estan en
`test_ledger_properties.py`.
"""

from __future__ import annotations

import inspect
import itertools
from dataclasses import replace
from decimal import Decimal, localcontext

import pytest

from sr_aurum.domain import money
from sr_aurum.domain.money import MoneyError, Rule, money_context
from sr_aurum.domain.types import InstrumentId
from sr_aurum.ledger import invariants
from sr_aurum.ledger.book import (
    Book,
    BookSnapshot,
    ForbidAdjustments,
    Ledger,
    LedgerError,
    Valuation,
)
from sr_aurum.ledger.events import (
    Adjustment,
    Commission,
    Deposit,
    Fill,
    FillRole,
    FundingPayment,
    Liquidation,
    Transfer,
    Withdrawal,
)
from sr_aurum.ledger.invariants import (
    InvariantViolation,
    Tally,
    check_conservation,
    check_unit_cost_step,
    flows,
)
from sr_aurum.ledger.journal import MemoryJournal

from . import helpers_ledger as H

D = Decimal
U = H.U
SPOT_BTC = InstrumentId("spot", "BTCUSDT")
PERP_BTC = InstrumentId("usdm_perp", "BTCUSDT")
PERP_ETH = InstrumentId("usdm_perp", "ETHUSDT")
OPEN, INCREASE, REDUCE, CLOSE = FillRole.OPEN, FillRole.INCREASE, FillRole.REDUCE, FillRole.CLOSE


@pytest.fixture(autouse=True)
def _money():
    with money_context():
        yield


# -- constructores ----------------------------------------------------------------


def hd(sleeve="default", strategy="s1", at=1):
    return H.header(sleeve, strategy, at)


def dep(amount, *, sleeve="default", market="spot", asset="USDT", valued=None, units=None):
    amount = D(amount)
    return Deposit(
        hd(sleeve, None),
        market,
        asset,
        amount,
        amount if valued is None else D(valued),
        amount if units is None else D(units),
    )


def wd(amount, *, sleeve="default", market="spot", asset="USDT", units="0"):
    amount = D(amount)
    return Withdrawal(hd(sleeve, None), market, asset, amount, amount, D(units))


def spot(
    tid,
    side,
    qty,
    price,
    quote_qty=None,
    *,
    role=None,
    sleeve="default",
    strat="s1",
    inst=SPOT_BTC,
    base="BTC",
) -> Fill:
    qty, price = D(qty), D(price)
    if quote_qty is None:
        quote_qty = money.quantize(qty * price, U, Rule.CHARGE if side > 0 else Rule.CREDIT)
    role = role or (OPEN if side > 0 else CLOSE)
    return Fill(
        hd(sleeve, strat),
        inst,
        base,
        "USDT",
        side,
        qty,
        price,
        D(quote_qty),
        D(0),
        D(0),
        role,
        "taker",
        tid,
        qty,
        None,
        True,
    )


def perp(
    tid,
    side,
    qty,
    price,
    *,
    role,
    rp="0",
    md="0",
    quote_qty=None,
    sleeve="default",
    strat="p1",
    inst=PERP_BTC,
    base="BTC",
) -> Fill:
    qty, price = D(qty), D(price)
    if quote_qty is None:
        quote_qty = money.quantize(qty * price, U, Rule.CHARGE if side > 0 else Rule.CREDIT)
    return Fill(
        hd(sleeve, strat),
        inst,
        base,
        "USDT",
        side,
        qty,
        price,
        D(quote_qty),
        D(rp),
        D(md),
        role,
        "taker",
        tid,
        qty,
        None,
        True,
    )


def fee(tid, amount, asset="USDT", *, market="spot", sleeve="default", strat="s1") -> Commission:
    return Commission(hd(sleeve, strat), tid, market, asset, D(amount))


# Cada funding tiene su `source` ("funding:<symbol>:<ms>"): el libro rechaza uno repetido (V4).
_FUNDING_MS = itertools.count(1)


def funding(
    rate, wallet_flow, margin_delta, *, inst=PERP_BTC, sleeve="default", strat="p1", ref="60000", source=None
):
    if source is None:
        source = f"funding:{inst.symbol}:{next(_FUNDING_MS) * 28_800_000}"
    header = H.header(sleeve, strat, 1, source=source)
    return FundingPayment(header, inst, D(rate), D(ref), D(wallet_flow), D(margin_delta), "USDT")


def liq(
    qty,
    price,
    quote_qty,
    rp,
    fee_,
    md,
    *,
    inst=PERP_BTC,
    sleeve="default",
    strat="p1",
    quote="USDT",
    tid="liq-1",
):
    return Liquidation(
        hd(sleeve, strat), inst, quote, D(qty), D(price), D(quote_qty), D(rp), D(fee_), D(md), tid
    )


def ledger_with(*events) -> Ledger:
    led = H.make_ledger()
    for e in events:
        led.append(e)
    return led


def perp_long(cash="3000", qty="0.149", price="60000", margin="2980", fee_amount="8.94", **kw) -> Ledger:
    """El ejemplo de 4.2: 3.000 USDT, 3x, 0,149 BTC a 60.000, margen 2.980, comision 8,94."""
    return ledger_with(
        dep(cash, market="usdm_perp", **kw),
        perp("o1", 1, qty, price, role=OPEN, md=margin),
        fee("o1", fee_amount, market="usdm_perp", strat="p1"),
    )


# ---------------------------------------------------------------------------
# Ejemplos calculados de 4.2
# ---------------------------------------------------------------------------


def test_spot_qty_is_the_net_balance():
    led = ledger_with(dep("1000"), spot("t1", 1, "0.01234", "60000"), fee("t1", "0.00001234", "BTC"))
    book = led.book
    pos = book.position(SPOT_BTC)
    assert book.balance("spot", "USDT") == D("259.60")
    assert pos.qty == D("0.01232766") == book.balance("spot", "BTC")
    assert pos.cost_basis == D("739.6596")
    assert book.totals("default").commissions == D("0.7404")
    assert book.capital("default") == D("1000") - D("0.7404") == D("259.60") + D("739.6596")
    # Venta "total" al paso: queda residuo, el viaje cierra igual.
    led.append(spot("t2", -1, "0.01232", "61000", role=CLOSE))
    led.append(fee("t2", "0"))
    pos = led.book.position(SPOT_BTC)
    assert led.book.totals("default").realized == D("12.32")
    assert pos.qty == D("0.00000766") == led.book.balance("spot", "BTC")
    assert pos.cost_basis == D("0.4596")  # 60.000 por BTC: el costo unitario no cambio (I6c)
    assert pos.is_open is False
    assert pos.entry_cost == pos.cost_basis


def test_dust_merges_into_the_next_position():
    led = ledger_with(
        dep("1000"),
        spot("t1", 1, "0.01234", "60000"),
        fee("t1", "0.00001234", "BTC"),
        spot("t2", -1, "0.01232", "61000", role=CLOSE),
        fee("t2", "0"),
    )
    led.append(spot("t3", 1, "0.001", "50000", role=OPEN))
    led.append(fee("t3", "0"))
    pos = led.book.position(SPOT_BTC)
    assert pos.qty == D("0.00100766")
    assert pos.cost_basis == D("0.4596") + D("50")
    assert pos.is_open is True
    assert pos.round_trip == 2
    # Con el viaje cerrado y polvo, otra estrategia no puede tomar el BTC (D9).
    led2 = ledger_with(
        dep("1000"),
        spot("t1", 1, "0.01234", "60000"),
        fee("t1", "0.00001234", "BTC"),
        spot("t2", -1, "0.01232", "61000", role=CLOSE),
        fee("t2", "0"),
    )
    with pytest.raises(LedgerError, match="dueño"):
        led2.append(spot("t3", 1, "0.001", "50000", strat="otra"))


def test_neutral_specs_buy_closes_exactly():
    q, p = D("0.01234567"), D("61234.56789012")
    assert q * p == D("755.9817677640177804")
    led = ledger_with(dep("1000"), spot("t1", 1, q, p, "755.98176777"), fee("t1", "0"))
    assert led.book.balance("spot", "USDT") == D("1000") - D("755.98176777")
    assert led.book.position(SPOT_BTC).cost_basis == D("755.98176777")


def test_unit_cost_step_accepts_the_neutral_specs_example():
    # Spot: compra hacia arriba con specs neutrales.
    q, p = D("0.01234567"), D("61234.56789012")
    led = ledger_with(dep("1000"), spot("t1", 1, q, p, "755.98176777"), fee("t1", "0"))
    assert led.book.position(SPOT_BTC).qty == q
    # USD-M en corto: venta hacia abajo al abrir, compra hacia arriba al cerrar.
    open_q = money.quantize(q * p, U, Rule.CREDIT)
    led = ledger_with(dep("1000", market="usdm_perp"))
    led.append(perp("s1", -1, q, p, role=OPEN, md=money.ratio(open_q, D(3), U, Rule.CHARGE)))
    led.append(fee("s1", "0", market="usdm_perp", strat="p1"))
    half = D("0.00617283")
    p2 = D("60000.12345678")
    q2 = money.quantize(half * p2, U, Rule.CHARGE)
    pos = led.book.position(PERP_BTC)
    assigned = money.split(pos.entry_notional, half, pos.qty, U)
    md = -money.split(pos.margin, half, pos.qty, U)
    led.append(perp("s2", 1, half, p2, role=REDUCE, quote_qty=q2, rp=-(q2 - assigned), md=md))
    pos = led.book.position(PERP_BTC)
    assert pos.side_sign == -1 and pos.qty == q - half


def test_funding_against_the_margin_then_liquidation():
    led = perp_long()
    for _ in range(13):
        led.append(funding("0.0001", "-0.894", "-0.894"))
    book = led.book
    pos = book.position(PERP_BTC)
    assert book.balance("usdm_perp", "USDT") == D("2979.438")
    assert pos.margin == D("2968.378")
    assert book.balance("usdm_perp", "USDT") - pos.margin == D("11.06")
    assert book.totals("default").funding_paid == D("11.622")
    # Liquidacion a 40.239,0: el cargo es el resto del margen (23,9890).
    q = D("0.149") * D("40239.0")
    rp = q - D("8940")
    led.append(liq("0.149", "40239.0", q, rp, D("2968.378") + rp, "-2968.378"))
    assert rp - (D("2968.378") + rp) == D("-2968.378")
    assert D("2968.378") + rp == D("23.989")
    assert led.book.balance("usdm_perp", "USDT") == D("11.06")
    assert led.book.totals("default").liquidation_fees == D("23.989")
    assert led.book.position(PERP_BTC).is_open is False


def test_funding_over_the_margin_entry():
    def setup():
        return ledger_with(
            dep("10", market="usdm_perp"),
            perp("o1", 1, "0.001", "60000", role=OPEN, md="1.20"),
            fee("o1", "0", market="usdm_perp", strat="p1"),
        )

    led = setup()
    led.append(funding("0.03", "-1.80", "-1.20"))
    assert led.book.position(PERP_BTC).margin == 0
    assert led.book.balance("usdm_perp", "USDT") == D("8.20")
    # La caja libre bajo 0,60: 8,80 -> 8,20 con el margen en cero.
    assert led.book.balance("usdm_perp", "USDT") - led.book.position(PERP_BTC).margin == D("8.20")
    # margin_delta menor que wallet_flow: rechazado.
    led = setup()
    with pytest.raises(LedgerError, match="wallet_flow <= margin_delta"):
        led.append(funding("0.03", "-1.80", "-1.90"))
    # Excedente con margen que no queda en cero: rechazado.
    with pytest.raises(LedgerError, match="excedente"):
        led.append(funding("0.03", "-1.80", "-1.00"))
    # Cobrado que mueve el margen: rechazado.
    with pytest.raises(LedgerError, match="cobrado"):
        led.append(funding("-0.03", "1.80", "-1.00"))


def test_third_asset_commission_entry():
    led = ledger_with(
        dep("100"),
        dep("0.04", sleeve="cuenta", asset="BNB", valued="24", units="24"),
        spot("t1", 1, "0.001", "60000"),
        fee("t1", "0.0001", "BNB"),
    )
    book = led.book
    holding = book.holding("spot", "BNB")
    assert book.balance("spot", "BNB") == D("0.0399") == holding.qty
    assert holding.cost_basis == D("23.94")
    assert book.sleeve_balance("default", "spot", "USDT") == D("100") - D("60") - D("0.06")
    assert book.sleeve_balance("cuenta", "spot", "USDT") == D("0.06")
    assert book.balance("spot", "USDT") == D("40")  # la billetera no cambio por la comision
    assert book.totals("default").commissions == D("0.06")
    assert book.totals("cuenta").deposits_net == D("24") == D("0.06") + D("23.94")
    invariants.check_pnl_identity(book)
    # Dos depositos y reparto con redondeo.
    led = ledger_with(
        dep("1000"),
        dep("0.03", sleeve="cuenta", asset="BNB", valued="10"),
        dep("0.01", sleeve="cuenta", asset="BNB", valued="3.33333333"),
        spot("t1", 1, "0.001", "60000"),
        fee("t1", "0.00000007", "BNB"),
    )
    holding = led.book.holding("spot", "BNB")
    assigned = money.split(D("13.33333333"), D("0.00000007"), D("0.04"), U)
    assert assigned == D("0.00002333")
    assert holding.cost_basis == D("13.33333333") - assigned
    # Consumo total: se lleva todo el costo.
    led.append(spot("t2", 1, "0.001", "60000", role=INCREASE))
    led.append(fee("t2", holding.qty, "BNB"))
    holding = led.book.holding("spot", "BNB")
    assert holding.qty == 0 and holding.cost_basis == 0
    # Tenencia en cero o insuficiente: LedgerError, no una division por cero.
    led.append(spot("t3", 1, "0.001", "60000", role=INCREASE))
    with pytest.raises(LedgerError, match="tenencia de la cuenta en cero"):
        led.append(fee("t3", "0.0001", "BNB"))
    led.append(dep("0.001", sleeve="cuenta", asset="BNB", valued="0.6"))
    with pytest.raises(LedgerError, match="mayor que la tenencia"):
        led.append(fee("t3", "0.01", "BNB"))
    # Comision con otro sleeve que su fill: rechazada.
    with pytest.raises(LedgerError, match="sleeve"):
        led.append(fee("t3", "0.0001", "BNB", sleeve="agresivo"))


def test_account_purchase_goes_to_holdings():
    led = ledger_with(dep("100", sleeve="cuenta"))
    led.append(spot("b1", 1, "0.1", "600", sleeve="cuenta", strat=None, inst=H.BNB_SPOT, base="BNB"))
    led.append(fee("b1", "0.0001", "BNB", sleeve="cuenta", strat=None))
    book = led.book
    assert book.positions() == []
    holding = book.holding("spot", "BNB")
    assert holding.qty == D("0.0999") == book.balance("spot", "BNB")
    assert holding.cost_basis == D("60") - D("0.06")
    assert book.totals("cuenta").commissions == D("0.06")
    # Vender o retirar una tenencia: LedgerError.
    with pytest.raises(LedgerError, match="solo compras"):
        led.append(spot("b2", -1, "0.01", "600", sleeve="cuenta", strat=None, inst=H.BNB_SPOT, base="BNB"))
    # M30: una venta con rol OPEN tambien es "solo compras" (si no, la frena I1 como InvariantViolation).
    with pytest.raises(LedgerError, match="solo compras"):
        led.append(
            spot("b2", -1, "0.01", "600", role=OPEN, sleeve="cuenta", strat=None, inst=H.BNB_SPOT, base="BNB")
        )
    with pytest.raises(LedgerError, match="tenencia"):
        led.append(wd("0.01", sleeve="cuenta", asset="BNB"))
    # Una estrategia no puede operar el BNB de la cuenta (D9).
    led.append(dep("100"))
    with pytest.raises(LedgerError, match="dueño"):
        led.append(spot("b3", 1, "0.01", "600", inst=H.BNB_SPOT, base="BNB"))


def test_deposit_in_non_quote_asset_needs_value_and_account_owner():
    led = ledger_with(dep("100"))
    with pytest.raises(LedgerError, match="tenencia de la cuenta"):
        led.append(dep("0.1", asset="BTC", valued="6000"))
    with pytest.raises(LedgerError, match="sin valor"):
        led.append(dep("0.1", sleeve="cuenta", asset="BNB", valued="0"))
    with pytest.raises(LedgerError, match="valued_quote"):
        led.append(dep("100", valued="99"))
    led.append(dep("0.1", sleeve="cuenta", asset="BNB", valued="60"))
    assert led.book.totals("cuenta").deposits_net == D("60")
    # El BTC de una estrategia no puede entrar como tenencia de la cuenta (D9).
    led.append(spot("t1", 1, "0.001", "60000"))
    with pytest.raises(LedgerError, match="dueño"):
        led.append(dep("0.1", sleeve="cuenta", asset="BTC", valued="6000"))


# ---------------------------------------------------------------------------
# Cotas sobre lo que informa el venue
# ---------------------------------------------------------------------------


def test_book_bounds_on_what_the_venue_reports():
    # a. Funding con el signo al reves para ese lado y esa tasa.
    led = perp_long()
    with pytest.raises(LedgerError, match="cota a"):
        led.append(funding("0.0001", "0.894", "0"))  # largo con tasa positiva cobrando
    with pytest.raises(LedgerError, match="cota a"):
        led.append(funding("-0.0001", "-0.894", "-0.894"))  # largo con tasa negativa pagando
    # b. quote_qty a mas de una unidad, y a menos de una unidad pero del lado que crea dinero.
    led = ledger_with(dep("1000"))
    with pytest.raises(LedgerError, match="cota b"):
        led.append(spot("t1", 1, "0.01", "60000", "600.00000001"))  # exacto es 600: la compra cobra de mas
    with pytest.raises(LedgerError, match="cota b"):
        led.append(spot("t1", 1, "0.01234567", "61234.56789012", "755.98176776"))  # compra hacia abajo
    led.append(spot("t1", 1, "0.01234567", "61234.56789012", "755.98176777"))
    with pytest.raises(LedgerError, match="cota b"):
        led.append(spot("t2", -1, "0.01234567", "61234.56789012", "755.98176777"))  # venta hacia arriba
    with pytest.raises(LedgerError, match="cota b"):
        led.append(spot("t2", -1, "0.01234567", "61234.56789012", "755.98176775"))  # a mas de una unidad
    led.append(spot("t2", -1, "0.01234567", "61234.56789012", "755.98176776"))
    # c. Liquidacion con el PnL y el cargo repartidos distinto (la suma da igual).
    led = perp_long()
    q = D("0.149") * D("40239.0")
    rp = q - D("8940")
    with pytest.raises(LedgerError, match="cota c"):
        led.append(liq("0.149", "40239.0", q, rp + 1, D("2980") + rp + 1, "-2980"))
    # c sobre un quote_qty inventado: realizado y cargo se mueven juntos y la c sola cierra (V1).
    # Monto real 5.995,611; el venue informa 13.940 y un PnL de +5.000 con la cuenta sin margen.
    with pytest.raises(LedgerError, match="Liquidation liq-1: quote_qty .*cota b"):
        led.append(liq("0.149", "40239", "13940", "5000", "7980", "-2980"))
    # Un centavo de mas en la liquidacion de un largo (una venta): crea dinero.
    with pytest.raises(LedgerError, match="cota b"):
        led.append(liq("0.149", "40239", q + U, rp + U, D("2980") + rp + U, "-2980"))
    led.append(liq("0.149", "40239", q, rp, D("2980") + rp, "-2980"))
    assert led.book.totals("default").realized == rp
    # d. Un fill que reduce y pierde mas que el margen que libera.
    led = perp_long()
    qty = D("0.0745")
    price = D("38000")
    quote_qty = qty * price
    assigned = D("4470")
    with pytest.raises(LedgerError, match="cota d"):
        led.append(perp("r1", -1, qty, price, role=REDUCE, rp=quote_qty - assigned, md="-1490"))


def test_usdm_close_must_take_the_whole_quantity():
    """V2: un CLOSE parcial cuyo nocional asignado redondea al total no deja una posicion trabada."""
    led = ledger_with(dep("100", market="usdm_perp"))
    led.append(perp("o1", 1, "100", "0.1", role=OPEN, md="10", inst=PERP_ETH, base="ETH", strat="p2"))
    led.append(fee("o1", "0", market="usdm_perp", strat="p2"))
    pos = led.book.position(PERP_ETH)
    qty = D("99.99999999")
    assert money.split(pos.entry_notional, qty, pos.qty, U) == pos.entry_notional  # 9,999999999 -> 10
    quote_qty = money.quantize(qty * D("0.1"), U, Rule.CREDIT)
    close = perp(
        "c1",
        -1,
        qty,
        "0.1",
        role=CLOSE,
        rp=quote_qty - D("10"),
        md="-10",
        inst=PERP_ETH,
        base="ETH",
        strat="p2",
    )
    n, state = len(led.journal), H.book_state(led.book)
    with pytest.raises(LedgerError, match="CLOSE de USD-M que no deja plano"):
        led.append(close)
    assert (len(led.journal), H.book_state(led.book)) == (n, state)
    # El mismo fill como REDUCE pasa: el viaje sigue abierto con 1e-8, margen y nocional en cero.
    led.append(replace(close, role=REDUCE))
    pos = led.book.position(PERP_ETH)
    assert (pos.qty, pos.is_open) == (U, True)


def test_usdm_realized_must_match_the_notional():
    led = perp_long()
    qty, price = D("0.0745"), D("61000")
    quote_qty = qty * price
    good = quote_qty - D("4470")
    with pytest.raises(LedgerError, match="I6b"):
        led.append(perp("r1", -1, qty, price, role=REDUCE, rp=good + U, md="-1490"))
    led.append(perp("r1", -1, qty, price, role=REDUCE, rp=good, md="-1490"))
    assert led.book.totals("default").realized == good
    # El CLOSE tiene que dejar margen y nocional en cero.
    with pytest.raises(LedgerError, match="CLOSE que deja"):
        led.append(perp("r2", -1, qty, price, role=CLOSE, rp=good, md="-1489"))


def test_reduce_loss_bound_d_at_its_edge():
    """M09: la perdida de un reduce puede pasar el margen liberado por una unidad, no por dos."""
    qty = D("0.0745")  # la mitad de 0,149: libera 1.490 de margen y 4.470 de nocional
    ok = perp_long()
    # Precio 39.999,99999999: quote_qty = 2.979,99999999 (hacia abajo), perdida = 1.490 + 1 unidad.
    price = D("39999.99999999")
    reduce_ok = perp("r1", -1, qty, price, role=REDUCE, md="-1490", rp=D("2979.99999999") - D("4470"))
    assert -reduce_ok.realized_pnl == D("1490") + U
    ok.append(reduce_ok)
    assert ok.book.position(PERP_BTC).margin == D("1490")
    # Precio 39.999,9999998: perdida = 1.490 + 2 unidades.
    led = perp_long()
    n, state = len(led.journal), H.book_state(led.book)
    price = D("39999.9999998")
    reduce_bad = perp("r1", -1, qty, price, role=REDUCE, md="-1490", rp=D("2979.99999998") - D("4470"))
    assert -reduce_bad.realized_pnl == D("1490") + 2 * U
    with pytest.raises(LedgerError, match="cota d"):
        led.append(reduce_bad)
    assert (len(led.journal), H.book_state(led.book)) == (n, state)


def test_reduce_that_raises_the_margin_is_rejected():
    """M14: un reduce con ganancia no puede sumar margen (margin_delta > 0)."""
    led = perp_long()
    qty, price = D("0.0745"), D("61000")
    good = qty * price - D("4470")  # 74,5 de ganancia
    n, state = len(led.journal), H.book_state(led.book)
    with pytest.raises(LedgerError, match="reduce con margin_delta 10 positivo"):
        led.append(perp("r1", -1, qty, price, role=REDUCE, rp=good, md="10"))
    assert (len(led.journal), H.book_state(led.book)) == (n, state)
    assert led.book.position(PERP_BTC).margin == D("2980")


def test_liquidation_of_a_short_uses_the_side_sign():
    """M03: la cota c de un corto es -(quote_qty - nocional); la liquidacion de un corto es una compra."""

    def short():
        return ledger_with(
            dep("3000", market="usdm_perp"),
            perp("o1", -1, "0.149", "60000", role=OPEN, md="2980"),
            fee("o1", "8.94", market="usdm_perp", strat="p1"),
        )

    led = short()
    assert led.book.position(PERP_BTC).entry_notional == D("8940")
    # A 79.000 compra 0,149 por 11.771: pierde 2.831 y el cargo es lo que queda del margen (149).
    led.append(liq("0.149", "79000", "11771", "-2831", "149", "-2980"))
    book = led.book
    assert book.totals("default").realized == D("-2831")
    assert book.totals("default").liquidation_fees == D("149")
    assert book.balance("usdm_perp", "USDT") == D("3000") - D("8.94") - D("2980")
    assert book.position(PERP_BTC).is_open is False
    # El signo del lado al reves (como si fuera un largo) es la cota c, no otra.
    led = short()
    with pytest.raises(LedgerError, match="cota c"):
        led.append(liq("0.149", "79000", "11771", "2831", "5811", "-2980"))


def test_base_commission_rounds_up_into_commissions_and_cost():
    """M26: amount x price que no es multiplo de la unidad se redondea CHARGE (hacia arriba), no CREDIT."""
    led = ledger_with(
        dep("1000"),
        spot("t1", 1, "0.01", "60000.12345678"),
        fee("t1", "0.00000007", "BTC"),
    )
    book = led.book
    # 0,00000007 x 60.000,12345678 = 0,0042000086...: CHARGE da 0,00420001; CREDIT daria 0,0042.
    assert book.totals("default").commissions == D("0.00420001")
    pos = book.position(SPOT_BTC)
    assert pos.qty == D("0.00999993") == book.balance("spot", "BTC")
    assert pos.cost_basis == D("600.00123457") - D("0.00420001")
    assert book.capital("default") == D("1000") - D("0.00420001")
    assert book.balance("spot", "USDT") + pos.cost_basis == book.capital("default")


def test_spot_partial_reduce_assigns_the_cost_with_split():
    """M27: el costo asignado a un reduce parcial es money.split a la unidad de la quote."""
    led = ledger_with(dep("5000"), spot("t1", 1, "0.07", "60000.12345678"), fee("t1", "0"))
    pos = led.book.position(SPOT_BTC)
    assert pos.cost_basis == D("4200.00864198")
    assigned = money.split(pos.cost_basis, D("0.03"), pos.qty, U)
    assert assigned == D("1800.00370371")  # 4200,00864198 x 3 / 7 = 1800,0037037057...
    sell = spot("t2", -1, "0.03", "61000", role=REDUCE)
    led.append(sell)
    led.append(fee("t2", "0"))
    after = led.book.position(SPOT_BTC)
    assert after.cost_basis == pos.cost_basis - assigned == D("2400.00493827")
    assert led.book.totals("default").realized == sell.quote_qty - assigned


# ---------------------------------------------------------------------------
# Rechazos de apply
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "bad, match",
    [
        pytest.param(lambda: spot("t9", 1, "0", "60000", "0"), "cantidad no positiva", id="cantidad_cero"),
        pytest.param(
            lambda: spot("t9", 1, "0.01", "60000", role=OPEN),
            "OPEN sobre una posicion abierta",
            id="open_sobre_abierta",
        ),
        pytest.param(
            lambda: spot("t9", 1, "0.01", "60000", role=REDUCE), "no reduce", id="reduce_que_compra"
        ),
        pytest.param(lambda: spot("t9", -1, "0.1", "60000", role=REDUCE), "cruza cero", id="cruza_cero"),
        pytest.param(
            lambda: spot("t9", -1, "0.01", "60000", role=REDUCE),
            "deja la cantidad en cero",
            id="reduce_que_deja_cero",
        ),
        pytest.param(
            lambda: fee("nadie", "1"), "Commission de un fill que no existe", id="comision_sin_fill"
        ),
        pytest.param(lambda: fee("t1", "-1"), "Commission negativa", id="comision_negativa"),
        pytest.param(
            lambda: spot("t9", 1, "0.01", "60000", role=INCREASE, base="ETH"),
            "no coinciden con la posicion",
            id="base_ajena",
        ),
        pytest.param(
            lambda: spot("t1", 1, "0.01", "60000", role=INCREASE), "trade_id repetido", id="trade_id_repetido"
        ),
        pytest.param(
            lambda: replace(spot("t9", 1, "0.01", "60000", role=INCREASE), realized_pnl=D("1")),
            r"Fill spot t9 con realized_pnl 1 o margin_delta",
            id="pnl_en_spot",
        ),
        pytest.param(
            lambda: funding("0.0001", "-1", "0", inst=SPOT_BTC), "solo existe en USD-M", id="funding_en_spot"
        ),
        pytest.param(
            lambda: wd("1", asset="BTC"), "solo se retira la moneda de la cuenta", id="retiro_de_otro_activo"
        ),
        pytest.param(
            lambda: Transfer(hd(), "USDT", D("1"), "spot", "spot"),
            "misma billetera",
            id="transfer_misma_billetera",
        ),
        pytest.param(lambda: dep("0"), "monto no positivo", id="deposito_cero"),
        pytest.param(lambda: dep("1", units="-1"), "Deposit con cuotas negativas", id="cuotas_negativas"),
        pytest.param(
            lambda: wd("1", units="-1"), "Withdrawal con cuotas negativas", id="retiro_cuotas_negativas"
        ),
        # V3: la comision es de otra estrategia del mismo sleeve.
        pytest.param(
            lambda: [spot("t9", 1, "0.001", "60000", role=INCREASE), fee("t9", "0.06", strat="OTRA")],
            "Commission de la estrategia 'OTRA'",
            id="comision_de_otra_estrategia",
        ),
        # V4: eventos repetidos.
        pytest.param(lambda: fee("t1", "0.6"), "Commission repetida", id="comision_repetida"),
        # M19: la comision de un fill spot asentada en otra billetera.
        pytest.param(
            lambda: [
                dep("10", market="usdm_perp"),
                spot("t9", 1, "0.001", "60000", role=INCREASE),
                fee("t9", "0.06", market="usdm_perp"),
            ],
            "Commission en usdm_perp de un fill en spot",
            id="comision_en_otra_billetera_que_su_fill",
        ),
        # V7: rechazos que ningun test ejercitaba.
        pytest.param(
            lambda: [spot("t9", -1, "0.005", "60000", role=REDUCE), fee("t9", "0.000005", "BTC")],
            "activo base BTC de una venta",
            id="comision_en_base_de_una_venta",
        ),
        pytest.param(
            lambda: [
                dep("100", sleeve="cuenta"),
                spot("b9", 1, "0.01", "600", sleeve="cuenta", strat="s1", inst=H.BNB_SPOT, base="BNB"),
            ],
            "a nombre de la cuenta con estrategia",
            id="fill_de_la_cuenta_con_estrategia",
        ),
        pytest.param(
            lambda: [
                dep("100", sleeve="cuenta"),
                replace(
                    spot("b9", 1, "0.01", "600", sleeve="cuenta", strat=None, inst=H.BNB_SPOT, base="BNB"),
                    realized_pnl=D("1"),
                ),
            ],
            "con realized_pnl o margin_delta",
            id="fill_de_la_cuenta_con_realizado",
        ),
        pytest.param(
            lambda: [
                dep("100", sleeve="cuenta"),
                replace(
                    spot("b9", 1, "0.01", "600", sleeve="cuenta", strat=None, inst=H.BNB_SPOT, base="BNB"),
                    margin_delta=D("1"),
                ),
            ],
            "con realized_pnl o margin_delta",
            id="fill_de_la_cuenta_con_margen",
        ),
        # V8: lo que no corresponde al estado es LedgerError, no InvariantViolation.
        pytest.param(
            lambda: Transfer(hd(), "BTC", D("0.01"), "spot", "usdm_perp"),
            "solo se transfiere la moneda de la cuenta",
            id="transfer_de_otro_activo",
        ),
        pytest.param(
            lambda: [
                spot("t8", 1, "0.001", "60000", role=INCREASE),
                spot("t9", -1, "0.011", "60000", role=CLOSE),
                fee("t9", "0"),
                fee("t8", "0.00001", "BTC"),
            ],
            "mayor que la posicion",
            id="comision_en_base_despues_del_cierre",
        ),
        pytest.param(
            lambda: [
                dep("100", sleeve="cuenta"),
                spot("b9", 1, "0.01", "600", sleeve="cuenta", strat=None, inst=H.BNB_SPOT, base="BNB"),
                fee("b9", "0.02", "BNB", sleeve="cuenta", strat=None),
            ],
            "mayor que la tenencia de la cuenta",
            id="comision_en_base_mayor_que_la_tenencia",
        ),
    ],
)
def test_rejected_event_leaves_journal_and_book_unchanged(bad, match):
    """`bad()` es el evento rechazado, o una lista de eventos validos que termina en el rechazado."""
    led = ledger_with(dep("1000"), spot("t1", 1, "0.01", "60000"), fee("t1", "0"))
    events = bad()
    *prefix, last = events if isinstance(events, list) else [events]
    for event in prefix:
        led.append(event)
    n, state = len(led.journal), H.book_state(led.book)
    with pytest.raises(LedgerError, match=match):
        led.append(last)
    assert len(led.journal) == n
    assert H.book_state(led.book) == state


def test_rejected_perp_events_leave_journal_and_book_unchanged():
    """Cada caso viola una sola regla: el `match` es el chequeo que lo rechaza (y no uno anterior)."""
    # Liquidacion del largo de 4.2 a 39.800: el realizado es -3.009,8 y el cargo -29,8 (suman -2.980).
    # El `quote_qty` es exacto (0,149 x 39.800 = 5.930,2): la cota b no lo frena, solo el cargo negativo.
    cases = [
        (perp("x", 1, "0.01", "60000", role=OPEN, md="200"), "OPEN sobre una posicion abierta"),
        (perp("x", -1, "0.2", "60000", role=REDUCE, md="-2980"), "cruza cero"),
        (perp("x", -1, "0.149", "60000", role=REDUCE, md="-2980"), "deja la cantidad en cero"),
        (perp("x", 1, "0.01", "60000", role=INCREASE, md="0"), r"margin_delta 0 \(tiene que ser > 0\)"),
        (perp("x", 1, "0.01", "60000", role=INCREASE, md="200", rp="1"), "abre o aumenta con realized_pnl"),
        (perp("x", -1, "0.01", "60000", role=INCREASE, md="200"), "INCREASE del lado contrario"),
        (perp("x", 1, "0.01", "60000", role=INCREASE, md="200", base="ETH"), "no coinciden con la posicion"),
        (
            [
                dep("1000", market="usdm_perp"),
                perp("x", 1, "0.01", "60000", role=INCREASE, md="200"),
                fee("x", "0.001", "BTC", market="usdm_perp", strat="p1"),
            ],
            "Commission en el activo base",
        ),
        (
            liq(
                "0.149",
                "40239",
                D("0.149") * D("40239"),
                D("0.149") * D("40239") - 8940,
                D("2980") + D("0.149") * D("40239") - 8940,
                "-2980",
                quote="ETH",
            ),
            "Liquidation en ETH sobre una posicion en USDT",
        ),
        (liq("0.1", "100000", "10000", "1060", "4040", "-2980"), r"Liquidation de 0\.1 sobre una posicion"),
        (liq("0.149", "39800", "5930.2", "-3009.8", "-29.8", "-2980"), "Liquidation con cargo negativo"),
        (funding("0.0001", "-1", "-1", strat="otra"), r"sobre una posicion de .* \(D9\)"),
        (funding("0.0001", "-1", "-1", inst=PERP_ETH), "sin posicion abierta"),
    ]
    for bad, match in cases:
        led = perp_long()
        *prefix, last = bad if isinstance(bad, list) else [bad]
        for event in prefix:
            led.append(event)
        n, state = len(led.journal), H.book_state(led.book)
        with pytest.raises(LedgerError, match=match):
            led.append(last)
        assert len(led.journal) == n, last
        assert H.book_state(led.book) == state, last


def test_repeated_events_are_rejected():
    """V4 (D26): un trade_id, una comision por fill y un funding por `source`; nada se asienta dos veces."""
    led = perp_long()
    paid = funding("0.0001", "-0.894", "-0.894", source="funding:BTCUSDT:28800000")
    led.append(paid)
    n, state = len(led.journal), H.book_state(led.book)
    with pytest.raises(LedgerError, match="FundingPayment repetido"):
        led.append(paid)
    with pytest.raises(LedgerError, match="Commission repetida"):
        led.append(fee("o1", "8.94", market="usdm_perp", strat="p1"))
    with pytest.raises(LedgerError, match="trade_id repetido"):
        led.append(liq("0.149", "40239", D("0.149") * D("40239"), "0", "0", "-2979.106", tid="o1"))
    assert (len(led.journal), H.book_state(led.book)) == (n, state)
    # La liquidacion registra su trade_id: un fill despues no lo puede reusar.
    q = D("0.149") * D("40239")
    rp = q - D("8940")
    led.append(liq("0.149", "40239", q, rp, D("2979.106") + rp, "-2979.106", tid="LQ"))
    n, state = len(led.journal), H.book_state(led.book)
    with pytest.raises(LedgerError, match="trade_id repetido"):
        led.append(perp("LQ", 1, "0.01", "60000", role=OPEN, md="20"))
    assert (len(led.journal), H.book_state(led.book)) == (n, state)
    # Lo rechazado no queda registrado: el replay acepta el mismo diario.
    assert H.book_state(H.replay(led.journal).book) == state


def test_account_fill_on_usdm_is_rejected():
    led = ledger_with(dep("100", sleeve="cuenta", market="usdm_perp"))
    with pytest.raises(LedgerError, match="solo se compra una tenencia en spot"):
        led.append(perp("b1", 1, "0.1", "600", role=OPEN, md="60", sleeve="cuenta", strat=None, base="BNB"))


def test_fill_in_another_quote_or_without_strategy_is_rejected():
    led = ledger_with(dep("1000"))
    bad = spot("t1", 1, "0.01", "60000")
    with pytest.raises(LedgerError, match="moneda de la cuenta"):
        led.append(replace(bad, quote="USDC"))
    with pytest.raises(LedgerError, match="sin estrategia"):
        led.append(spot("t1", 1, "0.01", "60000", strat=None))


def test_negative_balance_raises_never_clamps():
    led = ledger_with(dep("100"))
    with pytest.raises(InvariantViolation, match="I3"):
        led.append(wd("100.01"))
    assert led.book.balance("spot", "USDT") == D("100")
    with pytest.raises(InvariantViolation, match="I3"):
        led.append(spot("t1", 1, "0.01", "60000"))  # 600 con 100 de caja
    assert led.book.balance("spot", "USDT") == D("100")
    assert led.book.position(SPOT_BTC) is None
    assert len(led.journal) == 1


def test_book_rejects_cash_below_margins():
    # Dos posiciones del mismo sleeve: el funding de una deja la caja por debajo de los margenes.
    led = ledger_with(
        dep("100", market="usdm_perp"),
        perp("a", 1, "0.001", "50000", role=OPEN, md="50"),
        fee("a", "0", market="usdm_perp", strat="p1"),
        perp("b", 1, "0.01", "4000", role=OPEN, md="40", inst=PERP_ETH, base="ETH", strat="p2"),
        fee("b", "0", market="usdm_perp", strat="p2"),
    )
    with pytest.raises(InvariantViolation, match="por debajo de la suma de sus margenes"):
        led.append(funding("0.5", "-65", "-50"))
    # Margen negativo: el funding se lleva mas que el margen sin excedente declarado.
    with pytest.raises(InvariantViolation, match="margin negativo"):
        led.append(funding("0.5", "-55", "-55"))
    assert led.book.position(PERP_BTC).margin == D("50")


def test_funding_sign_convention():
    # Largo con tasa positiva paga: wallet_flow < 0, funding_paid sube.
    led = perp_long()
    led.append(funding("0.0001", "-0.894", "-0.894"))
    assert led.book.totals("default").funding_paid == D("0.894")
    # Largo con tasa negativa cobra.
    led.append(funding("-0.0001", "0.894", "0"))
    assert led.book.totals("default").funding_paid == 0
    # Corto con tasa positiva cobra; con tasa negativa paga.
    led = ledger_with(
        dep("3000", market="usdm_perp"),
        perp("o1", -1, "0.149", "60000", role=OPEN, md="2980"),
    )
    led.append(funding("0.0001", "0.894", "0"))
    assert led.book.totals("default").funding_paid == D("-0.894")
    assert led.book.balance("usdm_perp", "USDT") == D("3000.894")
    with pytest.raises(LedgerError, match="cota a"):
        led.append(funding("0.0001", "-0.894", "-0.894"))
    led.append(funding("-0.0001", "-0.894", "-0.894"))
    assert led.book.totals("default").funding_paid == 0
    assert led.book.position(PERP_BTC).margin == D("2979.106")


# ---------------------------------------------------------------------------
# Sleeves, posiciones, cuotas
# ---------------------------------------------------------------------------


def test_sleeves_partition_every_balance():
    led = ledger_with(
        dep("700", sleeve="conservador", market="usdm_perp"),
        dep("300", sleeve="agresivo", market="usdm_perp"),
        dep("50", sleeve="agresivo"),
        Transfer(hd("agresivo", None), "USDT", D("20"), "spot", "usdm_perp"),
    )
    book = led.book
    for (market, asset), total in book.wallets().items():
        parts = sum(v for (s, m, a), v in book.sleeve_wallets().items() if (m, a) == (market, asset))
        assert parts == total
    assert book.sleeve_balance("agresivo", "usdm_perp", "USDT") == D("320")
    assert book.sleeve_balance("agresivo", "spot", "USDT") == D("30")
    invariants.check_sleeves(book)


def test_sleeve_cannot_go_negative():
    led = ledger_with(
        dep("1000", sleeve="conservador", market="usdm_perp"),
        dep("100", sleeve="agresivo", market="usdm_perp"),
        perp("a", 1, "0.01", "60000", role=OPEN, md="60", sleeve="agresivo", strat="pa"),
    )
    # El funding del agresivo supera su caja libre (40): no lo paga el conservador.
    with pytest.raises(InvariantViolation, match="I3"):
        led.append(funding("1", "-110", "-60", sleeve="agresivo", strat="pa"))
    assert led.book.balance("usdm_perp", "USDT") == D("1100")
    led.append(funding("0.5", "-90", "-60", sleeve="agresivo", strat="pa"))
    assert led.book.sleeve_balance("agresivo", "usdm_perp", "USDT") == D("10")
    assert led.book.sleeve_balance("conservador", "usdm_perp", "USDT") == D("1000")


def test_pnl_identity_per_sleeve_and_total():
    led = ledger_with(
        dep("600", sleeve="conservador"),
        dep("400", sleeve="agresivo", market="usdm_perp"),
        spot("t1", 1, "0.005", "60000", sleeve="conservador", strat="sc"),
        fee("t1", "0.3", sleeve="conservador", strat="sc"),
        perp("p1", -1, "0.01", "60000", role=OPEN, md="200", sleeve="agresivo", strat="pa"),
        fee("p1", "0.6", market="usdm_perp", sleeve="agresivo", strat="pa"),
        perp("p2", 1, "0.01", "59000", role=CLOSE, md="-200", rp="10", sleeve="agresivo", strat="pa"),
        fee("p2", "0.59", market="usdm_perp", sleeve="agresivo", strat="pa"),
    )
    book = led.book
    assert book.totals("conservador").left_side() == book.capital("conservador") == D("599.7")
    assert book.totals("agresivo").left_side() == book.capital("agresivo") == D("408.81")
    assert book.totals().left_side() == book.capital() == D("1008.51")
    invariants.check_pnl_identity(book)
    with pytest.raises(KeyError, match="Conocidos"):
        book.totals("defualt")


def test_position_qty_is_unsigned_and_matches_the_fills():
    led = ledger_with(
        dep("10000", market="usdm_perp"),
        perp("s1", -1, "0.1", "60000", role=OPEN, md="2000"),
        perp("s2", -1, "0.05", "60000", role=INCREASE, md="1000"),
    )
    pos = led.book.position(PERP_BTC)
    assert pos.qty == D("0.15") and pos.side_sign == -1
    assert led.book.fill_totals(PERP_BTC).signed_qty == D("-0.15") == pos.side_sign * pos.qty
    assert led.book.fill_totals(PERP_BTC).margin == pos.margin == D("3000")
    led.append(perp("s3", 1, "0.15", "60000", role=CLOSE, md="-3000"))
    led.append(perp("l1", 1, "0.2", "60000", role=OPEN, md="4000"))
    pos = led.book.position(PERP_BTC)
    assert (pos.side_sign, pos.qty, pos.round_trip) == (1, D("0.2"), 2)
    assert led.book.fill_totals(PERP_BTC).signed_qty == D("0.2")
    invariants.check_positions(led.book)


def test_units_live_in_the_journal():
    led = ledger_with(
        dep("1000", units="1000"),
        dep("100", units="95.238095238095238095"),
        wd("50", units="47.619047619047619048"),
    )
    expected = D("1000") + D("95.238095238095238095") - D("47.619047619047619048")
    assert led.book.units() == expected
    assert H.replay(led.journal).book.units() == expected


def test_units_cannot_go_negative():
    """V9: no se rescatan mas cuotas que las emitidas (I3)."""
    led = ledger_with(dep("100", units="10"))
    with pytest.raises(InvariantViolation, match="I3 cuotas negativas"):
        led.append(wd("50", units="50"))
    assert led.book.units() == D("10")
    assert len(led.journal) == 1
    led.append(wd("50", units="10"))
    assert led.book.units() == 0


def test_adjustment_is_an_error_in_backtest():
    led = ledger_with(dep("100"))
    adj = Adjustment(hd(strategy=None), "spot", "USDT", D("-1.788"), D("-1.788"), "arreglo", "f-1")
    with pytest.raises(LedgerError, match="ajuste"):
        led.append(adj)
    assert len(led.journal) == 1
    # La politica es obligatoria: no hay valor por defecto.
    params = inspect.signature(Ledger.__init__).parameters
    assert params["adjustments"].default is inspect.Parameter.empty
    with pytest.raises(TypeError):
        Ledger(MemoryJournal(), H.ASSETS, account_quote="USDT")  # type: ignore[call-arg]
    with pytest.raises(TypeError):
        Book(H.ASSETS, account_quote="USDT", adjustments=None)  # type: ignore[arg-type]


def test_append_batch_is_atomic():
    led = ledger_with(dep("1000"))
    good = spot("t1", 1, "0.01", "60000")
    batch = [good, fee("otro", "1"), dep("5")]
    with pytest.raises(LedgerError):
        led.append_batch(batch)
    assert len(led.journal) == 1
    assert led.book.position(SPOT_BTC) is None
    assert led.book.balance("spot", "USDT") == D("1000")
    # El evento siguiente cierra I1: el Tally no quedo con medio lote.
    led.append(dep("5"))
    assert led.book.balance("spot", "USDT") == D("1005")
    out = led.append_batch([good, fee("t1", "0.6")])
    assert [e.header.seq for e in out] == [3, 4]


def test_ledger_requires_the_money_context():
    led = H.make_ledger()
    with localcontext() as ctx:  # precision 28, la de Python: no es el contexto del motor
        ctx.prec = 28
        with pytest.raises(MoneyError):
            led.append(dep("1"))
        with pytest.raises(MoneyError):
            led.append_batch([dep("1")])
    assert len(led.journal) == 0


def test_replay_requires_the_money_context():
    """V5: la reconstruccion (F3.3) corre en el contexto del motor, igual que el alta."""
    led = ledger_with(dep("1000", units="1000"), spot("t1", 1, "0.01", "60000"), fee("t1", "0.6"))
    with localcontext() as ctx:
        ctx.prec = 28
        with pytest.raises(MoneyError):
            H.replay(led.journal)
        with pytest.raises(MoneyError):
            Ledger(led.journal, H.ASSETS, account_quote="USDT", adjustments=ForbidAdjustments())
        # Con el diario vacio no hay nada que reconstruir.
        H.make_ledger()
    assert H.book_state(H.replay(led.journal).book) == H.book_state(led.book)


def test_conservation_uses_an_independent_tally():
    class BrokenBook(Book):
        __slots__ = ()

        def apply(self, event):
            super().apply(event)
            if type(event) is Deposit:  # un asiento que mueve una punta de mas
                key = (event.market, event.asset)
                self._state.balances[key] += D("0.01")

    book = BrokenBook(H.ASSETS, account_quote="USDT", adjustments=ForbidAdjustments())
    tally = Tally()
    event = dep("100")
    book.apply(event)
    tally.add(event)
    with pytest.raises(InvariantViolation, match="I1"):
        check_conservation(book, tally)


def test_flows_is_a_pure_function_of_the_event():
    assert list(inspect.signature(flows).parameters) == ["event"]
    fill = spot("t1", 1, "0.01", "60000", inst=InstrumentId("spot", "ETHBTC"), base="ETH")
    fill = replace(fill, quote="BTC", quote_qty=D("600"))
    assert flows(fill) == (("spot", "BTC", D("-600")), ("spot", "ETH", D("0.01")))
    sell = spot("t2", -1, "0.01", "60000")
    assert flows(sell) == (("spot", "USDT", D("600")), ("spot", "BTC", D("-0.01")))
    assert flows(perp("p", -1, "0.01", "60000", role=CLOSE, rp="-5", md="-200")) == (
        ("usdm_perp", "USDT", D("-5")),
    )
    assert flows(liq("0.1", "40000", "4000", "-2000", "980", "-2980", quote="USDC")) == (
        ("usdm_perp", "USDC", D("-2980")),
    )
    assert flows(funding("0.0001", "-0.894", "-0.894")) == (("usdm_perp", "USDT", D("-0.894")),)
    assert flows(Transfer(hd(), "USDT", D("5"), "spot", "usdm_perp")) == (
        ("spot", "USDT", D("-5")),
        ("usdm_perp", "USDT", D("5")),
    )
    assert flows(fee("t1", "0.1", "BNB")) == (("spot", "BNB", D("-0.1")),)


def test_invariant_violation_is_not_a_value_or_assertion_error():
    assert not issubclass(InvariantViolation, (ValueError, AssertionError))
    assert not issubclass(LedgerError, (ValueError, AssertionError))


# ---------------------------------------------------------------------------
# I6c con un costo inyectado
# ---------------------------------------------------------------------------


def _close_with_residue():
    led = ledger_with(dep("1000"), spot("t1", 1, "0.01234", "60000"), fee("t1", "0.00001234", "BTC"))
    before = led.book.position(SPOT_BTC)
    close = spot("t2", -1, "0.01232", "61000", role=CLOSE)
    led.append(close)
    return before, close, led.book.position(SPOT_BTC)


@pytest.mark.parametrize("factor", ["0.6", "1.3", "2"])
def test_unit_cost_step_sees_an_injected_residue_cost(factor):
    before, close, after = _close_with_residue()
    check_unit_cost_step(before, close, after, H.ASSETS, fill=close)
    bad = replace(after, cost_basis=money.quantize(after.cost_basis * D(factor), U, Rule.CREDIT))
    with pytest.raises(InvariantViolation, match="I6c"):
        check_unit_cost_step(before, close, bad, H.ASSETS, fill=close)


def test_unit_cost_step_sees_the_bad_dust_reading():
    before, close, after = _close_with_residue()
    bad = replace(after, cost_basis=money.quantize(D("0.00000766") * D("156501"), U, Rule.CREDIT))
    with pytest.raises(InvariantViolation, match="I6c"):
        check_unit_cost_step(before, close, bad, H.ASSETS, fill=close)


def test_unit_cost_step_checks_the_base_commission_with_its_fill():
    led = ledger_with(dep("1000"))
    buy = spot("t1", 1, "0.01234", "60000")
    led.append(buy)
    before = led.book.position(SPOT_BTC)
    commission = fee("t1", "0.00001234", "BTC")
    led.append(commission)
    after = led.book.position(SPOT_BTC)
    check_unit_cost_step(before, commission, after, H.ASSETS, fill=buy)
    with pytest.raises(InvariantViolation, match="I6c"):
        check_unit_cost_step(
            before, commission, replace(after, cost_basis=before.cost_basis), H.ASSETS, fill=buy
        )
    with pytest.raises(InvariantViolation, match="I6c"):
        check_unit_cost_step(before, commission, replace(after, qty=before.qty), H.ASSETS, fill=buy)
    # Un `fill` que no corresponde al evento.
    with pytest.raises(InvariantViolation, match="su Fill"):
        check_unit_cost_step(before, commission, after, H.ASSETS, fill=None)
    with pytest.raises(InvariantViolation, match="propio evento"):
        check_unit_cost_step(None, buy, before, H.ASSETS, fill=spot("t9", 1, "0.01234", "60000"))
    with pytest.raises(InvariantViolation, match="None"):
        check_unit_cost_step(before, dep("1"), before, H.ASSETS, fill=buy)
    # `fill` es obligatorio y de solo palabra clave.
    param = inspect.signature(check_unit_cost_step).parameters["fill"]
    assert param.kind is inspect.Parameter.KEYWORD_ONLY and param.default is inspect.Parameter.empty


def test_unit_cost_step_on_an_open_or_increase():
    led = ledger_with(dep("2000"), spot("t1", 1, "0.01", "60000"))
    before = led.book.position(SPOT_BTC)
    add = spot("t2", 1, "0.01", "62000", role=INCREASE)
    led.append(add)
    after = led.book.position(SPOT_BTC)
    check_unit_cost_step(before, add, after, H.ASSETS, fill=add)
    for cost in ("1199.99", "1240.01"):  # por debajo del menor y por encima del mayor
        with pytest.raises(InvariantViolation, match="I6c"):
            check_unit_cost_step(before, add, replace(after, cost_basis=D(cost)), H.ASSETS, fill=add)
    # Otro evento no puede cambiar la posicion.
    with pytest.raises(InvariantViolation, match="no es de esta posicion"):
        check_unit_cost_step(after, dep("1"), replace(after, qty=D("0.03")), H.ASSETS, fill=None)


def test_unit_cost_step_open_or_increase_edges():
    """M43: el limite de `[low, high]` es exacto: una unidad adentro pasa, una unidad afuera no."""
    led = ledger_with(dep("2000"), spot("t1", 1, "0.01", "60000"))
    before = led.book.position(SPOT_BTC)
    add = spot("t2", 1, "0.01", "62000", role=INCREASE)
    led.append(add)
    after = led.book.position(SPOT_BTC)
    low, high = D("1200") - U, D("1240") + U
    for cost in (low, high):
        check_unit_cost_step(before, add, replace(after, cost_basis=cost), H.ASSETS, fill=add)
    for cost in (low - U, high + U):
        with pytest.raises(InvariantViolation, match="I6c"):
            check_unit_cost_step(before, add, replace(after, cost_basis=cost), H.ASSETS, fill=add)


def test_unit_cost_step_reduce_edges():
    """M42: una reduccion mueve el costo unitario a lo sumo una unidad de la quote."""
    led = ledger_with(dep("1000"), spot("t1", 1, "0.01", "60000"))
    before = led.book.position(SPOT_BTC)
    sell = spot("t2", -1, "0.005", "61000", role=REDUCE)
    led.append(sell)
    after = led.book.position(SPOT_BTC)
    assert after.cost_basis == D("300")
    for cost in (D("300") - U, D("300") + U):
        check_unit_cost_step(before, sell, replace(after, cost_basis=cost), H.ASSETS, fill=sell)
    for cost in (D("300") - 2 * U, D("300") + 2 * U):
        with pytest.raises(InvariantViolation, match="I6c"):
            check_unit_cost_step(before, sell, replace(after, cost_basis=cost), H.ASSETS, fill=sell)


def test_unit_cost_step_base_commission_edges():
    """M44: el costo baja lo que vale la comision, con una unidad de tolerancia y no mas."""
    led = ledger_with(dep("1000"))
    buy = spot("t1", 1, "0.01234", "60000")
    led.append(buy)
    before = led.book.position(SPOT_BTC)
    commission = fee("t1", "0.00001234", "BTC")
    led.append(commission)
    after = led.book.position(SPOT_BTC)
    assert after.cost_basis == before.cost_basis - D("0.7404")
    for cost in (after.cost_basis - U, after.cost_basis + U):
        check_unit_cost_step(before, commission, replace(after, cost_basis=cost), H.ASSETS, fill=buy)
    for cost in (after.cost_basis - 2 * U, after.cost_basis + 2 * U):
        with pytest.raises(InvariantViolation, match="I6c"):
            check_unit_cost_step(before, commission, replace(after, cost_basis=cost), H.ASSETS, fill=buy)


# ---------------------------------------------------------------------------
# Lectura: foto, valuacion, reproyeccion
# ---------------------------------------------------------------------------


def test_snapshot_is_frozen_and_detached():
    led = ledger_with(dep("1000"), spot("t1", 1, "0.01", "60000"))
    snap = led.book.snapshot()
    assert isinstance(snap, BookSnapshot)
    assert not hasattr(snap, "apply")
    led.append(dep("5"))
    assert snap.balance("spot", "USDT") == D("400")
    assert led.book.balance("spot", "USDT") == D("405")
    with pytest.raises(AttributeError):
        snap._state = None  # type: ignore[misc]
    for name in (
        "balance",
        "sleeve_balance",
        "position",
        "positions",
        "holding",
        "totals",
        "capital",
        "units",
    ):
        assert callable(getattr(snap, name))
    assert snap.capital() == D("1000")


def test_mark_values_positions_and_holdings_at_cost():
    led = ledger_with(
        dep("1000"),
        dep("1000", market="usdm_perp"),
        dep("0.1", sleeve="cuenta", asset="BNB", valued="60"),
        spot("t1", 1, "0.01", "60000"),
        perp("p1", -1, "0.01", "60000", role=OPEN, md="200", strat="p1"),
    )
    value = led.book.mark({SPOT_BTC: D("61000"), PERP_BTC: D("59000")})
    assert isinstance(value, Valuation)
    # capital 2000 + 10 (spot) + 10 (corto), y la tenencia a costo.
    assert value.sleeves["default"] == D("2020")
    assert value.sleeves["cuenta"] == D("60")
    assert value.equity == D("2080")
    with pytest.raises(KeyError, match="falta el precio"):
        led.book.mark({SPOT_BTC: D("61000")})


def test_ledger_built_on_a_journal_projects_it():
    led = ledger_with(dep("1000"), spot("t1", 1, "0.01", "60000"), fee("t1", "0.6"))
    again = Ledger(led.journal, H.ASSETS, account_quote="USDT", adjustments=ForbidAdjustments())
    assert H.book_state(again.book) == H.book_state(led.book)


@pytest.mark.parametrize(
    "name",
    [
        "check_conservation",
        "check_pnl_identity",
        "check_no_negative",
        "check_positions",
        "check_sleeves",
        "check_content",
        "check_unit_cost_step",
    ],
)
def test_ledger_asserts_every_invariant_after_each_event(name, monkeypatch):
    """Ninguna invariante tiene interruptor: el Ledger las corre todas en cada alta; lo que salta no entra."""
    led = ledger_with(dep("1000"))

    def boom(*args, **kwargs):
        raise InvariantViolation(f"{name} corrio")

    monkeypatch.setattr(invariants, name, boom)
    with pytest.raises(InvariantViolation, match=f"{name} corrio"):
        led.append(spot("t1", 1, "0.01", "60000"))
    with pytest.raises(InvariantViolation, match=f"{name} corrio"):
        led.append_batch([dep("1"), spot("t1", 1, "0.01", "60000")])
    monkeypatch.undo()
    assert len(led.journal) == 1
    assert led.book.balance("spot", "USDT") == D("1000")


@pytest.mark.parametrize("side", [1, -1], ids=["largo", "corto"])
def test_closed_usdm_trip_realized_is_the_signed_quote_sum(side):
    """I6b: tres entradas, tres fundings y tres salidas; no depende de como se repartio el nocional."""
    led = ledger_with(dep("10000", market="usdm_perp"))
    entries = [("0.01", "60000.01"), ("0.013", "59000.37"), ("0.007", "61234.56789012")]
    for i, (qty, price) in enumerate(entries):
        qty, price = D(qty), D(price)
        quote_qty = money.quantize(qty * price, U, Rule.CHARGE if side > 0 else Rule.CREDIT)
        md = money.ratio(quote_qty, D(5), U, Rule.CHARGE)
        role = OPEN if i == 0 else INCREASE
        led.append(perp(f"e{i}", side, qty, price, role=role, md=md, quote_qty=quote_qty))
        led.append(funding("0.0001" if side > 0 else "-0.0001", "-0.1", "-0.1"))
    exits = [("0.009", "62000.5"), ("0.011", "58000.25"), ("0.01", "63000.12345678")]
    opened = sum(e.quote_qty for e in led.journal if type(e) is Fill)
    reduced = D(0)
    for i, (qty, price) in enumerate(exits):
        pos = led.book.position(PERP_BTC)
        qty, price = D(qty), D(price)
        quote_qty = money.quantize(qty * price, U, Rule.CHARGE if -side > 0 else Rule.CREDIT)
        assigned = money.split(pos.entry_notional, qty, pos.qty, U)
        md = -money.split(pos.margin, qty, pos.qty, U)
        role = CLOSE if i == len(exits) - 1 else REDUCE
        led.append(
            perp(
                f"x{i}",
                -side,
                qty,
                price,
                role=role,
                md=md,
                rp=side * (quote_qty - assigned),
                quote_qty=quote_qty,
            )
        )
        reduced += quote_qty
    book = led.book
    trip = book.trip(PERP_BTC)
    assert trip.closed
    assert book.totals("default").realized == trip.realized == side * (reduced - opened)
    invariants.check_content(book, H.ASSETS)
    # Un realizado del viaje que no es la suma con signo: salta I6b.
    book._state.trips[PERP_BTC] = replace(trip, realized=trip.realized + U)
    with pytest.raises(InvariantViolation, match="I6b"):
        invariants.check_content(book, H.ASSETS)


def _tampered_books():
    """Un libro valido (spot, USD-M, dos sleeves, una tenencia) y una forma de romper cada invariante."""
    led = ledger_with(
        dep("1000", sleeve="conservador"),
        dep("1000", sleeve="agresivo", market="usdm_perp"),
        dep("0.1", sleeve="cuenta", asset="BNB", valued="60"),
        spot("t1", 1, "0.01", "60000", sleeve="conservador", strat="sc"),
        spot("t2", -1, "0.01", "61000", role=CLOSE, sleeve="conservador", strat="sc"),
        perp("p1", 1, "0.01", "60000", role=OPEN, md="200", sleeve="agresivo", strat="pa"),
    )
    return led.book


def _tamper_i2_sleeve(book):
    # Caja de un sleeve a otro: el total cierra, el sleeve no.
    s = book._state.sleeve_balances
    s[("conservador", "spot", "USDT")] += D("1")
    s[("agresivo", "spot", "USDT")] = s.get(("agresivo", "spot", "USDT"), D(0)) - D("1")


def _tamper_i2_total(book):
    book._state.totals["conservador"] = replace(book._state.totals["conservador"], commissions=D("0.01"))


def _tamper_i4_spot(book):
    pos = book._state.positions[SPOT_BTC]
    book._state.positions[SPOT_BTC] = replace(pos, qty=D("0.00000001"))


def _tamper_i4_perp_qty(book):
    t = book._state.fill_totals[PERP_BTC]
    book._state.fill_totals[PERP_BTC] = replace(t, signed_qty=t.signed_qty + U)


def _tamper_i4_perp_margin(book):
    t = book._state.fill_totals[PERP_BTC]
    book._state.fill_totals[PERP_BTC] = replace(t, margin=t.margin - U)


def _tamper_i5(book):
    book._state.sleeve_balances[("conservador", "spot", "USDT")] += U


def _tamper_i6a(book):
    pos = book._state.positions[SPOT_BTC]
    book._state.positions[SPOT_BTC] = replace(pos, cost_basis=D("0"), entry_notional=D("1"))


def _tamper_i6a_holding(book):
    h = book._state.holdings[("spot", "BNB")]
    book._state.holdings[("spot", "BNB")] = replace(h, qty=D(0))


def _tamper_i6d(book):
    pos = book._state.positions[PERP_BTC]
    book._state.positions[PERP_BTC] = replace(pos, margin=pos.margin + D("0.000000001"))


def _tamper_i6a_flat_but_open(book):
    pos = book._state.positions[SPOT_BTC]
    book._state.positions[SPOT_BTC] = replace(pos, is_open=True)


def _tamper_i6a_perp_closed_with_qty(book):
    pos = book._state.positions[PERP_BTC]
    book._state.positions[PERP_BTC] = replace(pos, is_open=False)


def _tamper_i3_units(book):
    book._state.units = -U


def _tamper_i3_holding(book):
    h = book._state.holdings[("spot", "BNB")]
    book._state.holdings[("spot", "BNB")] = replace(h, cost_basis=D("-1"))


@pytest.mark.parametrize(
    "tamper, check, match",
    [
        (_tamper_i2_sleeve, invariants.check_pnl_identity, "I2 .* sleeve"),
        (_tamper_i2_total, invariants.check_pnl_identity, "I2"),
        (_tamper_i4_spot, invariants.check_positions, "I4"),
        (_tamper_i4_perp_qty, invariants.check_positions, "I4 .*suma de sus fills"),
        (_tamper_i4_perp_margin, invariants.check_positions, "I4 .*margin_delta"),
        (_tamper_i5, invariants.check_sleeves, "I5"),
        (_tamper_i6a, lambda b: invariants.check_content(b, H.ASSETS), "I6a"),
        (_tamper_i6a_holding, lambda b: invariants.check_content(b, H.ASSETS), "I6a tenencia"),
        (_tamper_i6a_flat_but_open, lambda b: invariants.check_content(b, H.ASSETS), "I6a .*viaje abierto"),
        (
            _tamper_i6a_perp_closed_with_qty,
            lambda b: invariants.check_content(b, H.ASSETS),
            "I6a .*USD-M con cantidad",
        ),
        (_tamper_i3_units, invariants.check_no_negative, "I3 cuotas"),
        (_tamper_i6d, lambda b: invariants.check_content(b, H.ASSETS), "I6d"),
        (_tamper_i3_holding, invariants.check_no_negative, "I3 tenencia"),
    ],
    ids=lambda x: getattr(x, "__name__", None),
)
def test_invariants_see_a_tampered_book(tamper, check, match):
    """Cada invariante tiene contenido propio: ve el estado roto aunque el libro nunca lo produzca."""
    book = _tampered_books()
    check(book)
    tamper(book)
    with pytest.raises(InvariantViolation, match=match):
        check(book)
