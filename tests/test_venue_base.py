"""
Interfaz definitiva del venue (FASE_2_DISENO.md, `venue/base.py`; D17, D18 regla 4, D26, D29, D33; 6.1).

Todo corre adentro de `money_context()`, como el motor: un float o un
redondeo sin `Rule` levanta.
"""

from __future__ import annotations

import dataclasses
import inspect
import re
import typing
from decimal import Decimal

import pytest

from sr_aurum.domain.account import AccountSnapshot, PositionFoot, WalletTotal
from sr_aurum.domain.money import MoneyError, Rule, money_context
from sr_aurum.domain.types import InstrumentId
from sr_aurum.venue import base
from sr_aurum.venue.base import (
    CLIENT_ORDER_ID_PREFIX,
    LIST_ID_PREFIX,
    AttachedLeg,
    AttachedProtection,
    LeverageAck,
    OrderAck,
    OrderList,
    OrderListAck,
    OrderRequest,
    OrderState,
    OrderStatus,
    OrderType,
    ReplaceAck,
    ReplaceOutcome,
    TimeInForce,
    Venue,
    VenueBalance,
    VenueCashMovement,
    VenueFill,
    VenueFunding,
    VenueLiquidation,
    VenueOrderUpdate,
    VenuePosition,
    account_snapshot,
    attached_level,
    build_client_order_id,
    build_list_id,
    validate_order_list,
    would_trigger_immediately,
)
from sr_aurum.venue.instruments import (
    InstrumentSpec,
    OrderRejected,
    RejectReason,
    TrailingLimits,
    neutral_spec_book,
)

D = Decimal
BTC_SPOT = InstrumentId("spot", "BTCUSDT")
BTC_PERP = InstrumentId("usdm_perp", "BTCUSDT")
ETH_SPOT = InstrumentId("spot", "ETHUSDT")
T0 = 1704067200000  # 2024-01-01T00:00:00Z
BINANCE_ID = re.compile(r"^[\.A-Z\:/a-z0-9_-]{1,36}$")


@pytest.fixture(autouse=True)
def _money():
    with money_context():
        yield


def _spec(instrument: InstrumentId = BTC_SPOT, *, trailing: TrailingLimits | None = None) -> InstrumentSpec:
    return InstrumentSpec(
        id=instrument,
        base="BTC",
        quote="USDT",
        tick_size=D("0.01"),
        step_size=D("0.00001"),
        min_qty=D("0.00001"),
        max_qty=None,
        min_notional=D("5"),
        group="crypto",
        brackets=(),
        trailing=trailing,
        valid_from_ms=0,
        valid_to_ms=None,
        source="manual:test 2026-10-14",
    )


TRAIL = TrailingLimits(step=D("0.001"), minimum=D("0.001"), maximum=D("0.1"))


def _order(**over) -> OrderRequest:
    fields = dict(
        client_order_id="sao-entry",
        instrument=BTC_SPOT,
        side_sign=1,
        type=OrderType.MARKET,
        qty=D("0.01"),
        quote_amount=None,
        close_position=False,
        price=None,
        trigger_price=None,
        trail_distance=None,
        time_in_force=TimeInForce.GTC,
        reduce_only=False,
        post_only=False,
        attached=None,
    )
    fields.update(over)
    return OrderRequest(**fields)


def _stop(cid: str = "sao-stop", *, trigger: str = "90", side: int = -1, **over) -> OrderRequest:
    fields = dict(
        client_order_id=cid,
        side_sign=side,
        type=OrderType.STOP_MARKET,
        qty=None,
        close_position=True,
        trigger_price=D(trigger),
        reduce_only=True,
    )
    fields.update(over)
    return _order(**fields)


def _limit(cid: str = "sao-tp", *, price: str = "110", side: int = -1, **over) -> OrderRequest:
    fields = dict(
        client_order_id=cid,
        side_sign=side,
        type=OrderType.LIMIT,
        qty=None,
        close_position=True,
        price=D(price),
        reduce_only=True,
        post_only=True,
    )
    fields.update(over)
    return _order(**fields)


def _trailing(cid: str = "sao-trail", *, distance: str = "0.01", side: int = -1, **over) -> OrderRequest:
    fields = dict(
        client_order_id=cid,
        side_sign=side,
        type=OrderType.TRAILING_STOP,
        qty=None,
        close_position=True,
        trail_distance=D(distance),
        reduce_only=True,
    )
    fields.update(over)
    return _order(**fields)


def _list(*legs: OrderRequest, linked: tuple[str, ...] = (), instrument=BTC_SPOT) -> OrderList:
    return OrderList(list_id="sal-x", instrument=instrument, legs=legs, linked_entries=linked)


def _reason(fn) -> RejectReason:
    with pytest.raises(OrderRejected) as info:
        fn()
    return info.value.reason


# ---------------------------------------------------------------------------
# Forma de una lista (D29)
# ---------------------------------------------------------------------------


def test_order_list_shape_is_validated():
    last = D("100")
    spec = _spec(trailing=TRAIL)
    # Las validas: un stop, un limite, un stop y un limite, un stop y un trailing; largo y corto.
    validate_order_list(_list(_stop()), last, spec)
    validate_order_list(_list(_limit()), last, spec)
    validate_order_list(_list(_stop(), _limit()), last, spec)
    validate_order_list(_list(_stop(), _trailing()), last, spec)
    validate_order_list(_list(_stop(trigger="110", side=1), _limit(price="90", side=1)), last, spec)

    invalid = RejectReason.INVALID_ORDER_LIST
    # Mas de dos patas, y ninguna.
    assert _reason(lambda: validate_order_list(_list(_stop(), _limit(), _limit("c")), last, spec)) is invalid
    assert _reason(lambda: validate_order_list(_list(), last, spec)) is invalid
    # Dos del mismo lado del precio: dos stops, dos favorables, y un limite del lado adverso.
    assert (
        _reason(lambda: validate_order_list(_list(_stop(), _stop("b", trigger="80")), last, spec)) is invalid
    )
    assert _reason(lambda: validate_order_list(_list(_limit(), _trailing()), last, spec)) is invalid
    assert _reason(lambda: validate_order_list(_list(_stop(), _limit(price="95")), last, spec)) is invalid
    assert _reason(lambda: validate_order_list(_list(_limit(price="100")), last, spec)) is invalid
    # Patas de lados distintos.
    mixed = _list(_stop(), _limit(side=1, price="90"))
    assert _reason(lambda: validate_order_list(mixed, last, spec)) is invalid
    mixed_trailing = _list(_stop(), _trailing(side=1))  # sin precio: solo el lado la invalida
    assert _reason(lambda: validate_order_list(mixed_trailing, last, spec)) is invalid
    # Sin reduce_only (una pata por cantidad: close_position exige reduce_only).
    loose = _stop(qty=D("0.01"), close_position=False, reduce_only=False)
    assert _reason(lambda: validate_order_list(_list(loose, _limit()), last, spec)) is invalid
    # Pata de otro instrumento, identificador repetido, linked_entries que nombra una pata.
    other = _limit(instrument=ETH_SPOT)
    assert _reason(lambda: validate_order_list(_list(_stop(), other), last, spec)) is invalid
    same_id = _list(_stop("dup"), _limit("dup"))
    assert _reason(lambda: validate_order_list(same_id, last, spec)) is invalid
    linked_leg = _list(_stop(), linked=("sao-stop",))
    assert _reason(lambda: validate_order_list(linked_leg, last, spec)) is invalid
    # Una orden de mercado no es pata de proteccion.
    market = _order(side_sign=-1, reduce_only=True)
    assert (
        _reason(lambda: validate_order_list(_list(market), last, spec)) is RejectReason.UNSUPPORTED_ORDER_TYPE
    )


def test_order_list_stop_that_would_trigger_is_rejected():
    spec = _spec()
    for trigger in ("100", "100.01"):  # en el ultimo precio y del otro lado
        bad = _list(_stop(trigger=trigger))
        assert _reason(lambda bad=bad: validate_order_list(bad, D("100"), spec)) is (
            RejectReason.WOULD_TRIGGER_IMMEDIATELY
        )
    short = _list(_stop(trigger="100", side=1))
    assert (
        _reason(lambda: validate_order_list(short, D("100"), spec)) is RejectReason.WOULD_TRIGGER_IMMEDIATELY
    )
    validate_order_list(_list(_stop(trigger="99.99")), D("100"), spec)


def test_order_list_trailing_uses_the_exchange_limits():
    with_trailing = _spec(trailing=TRAIL)
    out_of_grid = _list(_stop(), _trailing(distance="0.0015"))
    assert _reason(lambda: validate_order_list(out_of_grid, D("100"), with_trailing)) is (
        RejectReason.TRAILING_OUT_OF_RANGE
    )
    without = _spec(trailing=None)
    ok_shape = _list(_stop(), _trailing())
    assert (
        _reason(lambda: validate_order_list(ok_shape, D("100"), without))
        is RejectReason.UNSUPPORTED_ORDER_TYPE
    )


def test_attached_protection_shape():
    stop = AttachedLeg(OrderType.STOP_MARKET, D("0.02"), None, None, Rule.LEVEL_ADVERSE, "sao-s", False)
    tp = AttachedLeg(OrderType.LIMIT, D("0.05"), None, None, Rule.LEVEL_FAVORABLE, "sao-t", True)
    AttachedProtection("sal-a", (stop, tp), ("sao-rung1",))
    with pytest.raises(ValueError, match="mismo lado"):
        AttachedProtection("sal-a", (stop, dataclasses.replace(stop, client_order_id="sao-s2")), ())
    with pytest.raises(ValueError, match="una o dos"):
        AttachedProtection("sal-a", (), ())
    with pytest.raises(ValueError, match="nombran una pata"):
        AttachedProtection("sal-a", (stop,), ("sao-s",))
    # Exactamente uno de offset y level; la regla de redondeo es la del lado de la pata.
    with pytest.raises(ValueError, match="exactamente uno"):
        AttachedLeg(OrderType.STOP_MARKET, D("0.02"), D("90"), None, Rule.LEVEL_ADVERSE, "x", False)
    with pytest.raises(ValueError, match="exactamente uno"):
        AttachedLeg(OrderType.STOP_MARKET, None, None, None, Rule.LEVEL_ADVERSE, "x", False)
    with pytest.raises(ValueError, match="redondea con"):
        AttachedLeg(OrderType.STOP_MARKET, D("0.02"), None, None, Rule.LEVEL_FAVORABLE, "x", False)
    with pytest.raises(ValueError, match="trail_distance"):
        AttachedLeg(OrderType.TRAILING_STOP, D("0.02"), None, None, Rule.LEVEL_FAVORABLE, "x", False)
    with pytest.raises(ValueError, match="no puede ser pata"):
        AttachedLeg(OrderType.MARKET, D("0.02"), None, None, Rule.LEVEL_ADVERSE, "x", False)
    # La proteccion adjunta va en una entrada.
    protection = AttachedProtection("sal-a", (stop,), ())
    _order(attached=protection)
    with pytest.raises(ValueError, match="entrada"):
        _order(side_sign=-1, reduce_only=True, attached=protection)


# ---------------------------------------------------------------------------
# Forma de una orden (D29, D19)
# ---------------------------------------------------------------------------


def test_exactly_one_of_qty_quote_amount_close_position():
    _order()  # qty
    _order(qty=None, quote_amount=D("100"))  # monto: compra de mercado en spot
    _stop()  # close_position
    with pytest.raises(ValueError, match="exactamente uno"):
        _stop(qty=D("0.01"))  # cantidad y close_position a la vez
    with pytest.raises(ValueError, match="exactamente uno"):
        _order(quote_amount=D("100"))  # cantidad y monto
    with pytest.raises(ValueError, match="exactamente uno"):
        _stop(close_position=True, qty=None, quote_amount=D("100"))
    with pytest.raises(ValueError, match="exactamente uno"):
        _order(qty=None)  # ninguno


def test_order_request_fields_follow_the_type():
    # quote_amount: solo compra MARKET en spot (D19).
    for over in (
        dict(side_sign=-1),
        dict(instrument=BTC_PERP),
        dict(type=OrderType.LIMIT, price=D("100")),
    ):
        with pytest.raises(ValueError, match="quote_amount"):
            _order(qty=None, quote_amount=D("100"), **over)
    with pytest.raises(ValueError, match="exige price"):
        _order(type=OrderType.LIMIT)
    with pytest.raises(ValueError, match="no lleva price"):
        _order(price=D("100"))
    with pytest.raises(ValueError, match="exige trigger_price"):
        _stop(trigger_price=None)
    with pytest.raises(ValueError, match="exige trail_distance"):
        _trailing(trail_distance=None)
    _trailing(trigger_price=D("110"))  # activacion opcional
    with pytest.raises(ValueError, match="post_only"):
        _stop(post_only=True)
    with pytest.raises(ValueError, match="close_position"):
        _order(qty=None, close_position=True, side_sign=-1, reduce_only=True)  # mercado
    with pytest.raises(ValueError, match="close_position"):
        _stop(reduce_only=False)
    with pytest.raises(MoneyError):
        _order(qty=0.01)  # float
    with pytest.raises(MoneyError):
        _order(qty=D("0"))
    with pytest.raises(ValueError, match="side_sign"):
        _order(side_sign=0)
    with pytest.raises(TypeError):
        _order(reduce_only=1)


# ---------------------------------------------------------------------------
# Identificadores (D17)
# ---------------------------------------------------------------------------


def test_client_and_list_ids_are_deterministic_and_distinct():
    args = ("acc", "trend", BTC_SPOT, T0, "stop")
    first = build_client_order_id(*args)
    assert first == build_client_order_id(*args)
    assert BINANCE_ID.fullmatch(first) and len(first) == 36 and first.startswith(CLIENT_ORDER_ID_PREFIX)
    variants = {
        first,
        build_client_order_id("acc2", "trend", BTC_SPOT, T0, "stop"),
        build_client_order_id("acc", "trend2", BTC_SPOT, T0, "stop"),
        build_client_order_id("acc", "trend", BTC_PERP, T0, "stop"),
        build_client_order_id("acc", "trend", ETH_SPOT, T0, "stop"),
        build_client_order_id("acc", "trend", BTC_SPOT, T0 + 60_000, "stop"),  # un stop movido
        build_client_order_id("acc", "trend", BTC_SPOT, T0, "take_profit"),
        build_client_order_id("acc", "trend", BTC_SPOT, T0, "stop", leg=1),
        build_client_order_id("acc", "trend", BTC_SPOT, T0, "stop", complement=1),
        # Un separador adentro de un campo no choca con otra combinacion.
        build_client_order_id("acc,trend", "x", BTC_SPOT, T0, "stop"),
        build_client_order_id("acc", "trend,x", BTC_SPOT, T0, "stop"),
    }
    assert len(variants) == 11
    lid = build_list_id("acc", "trend", BTC_SPOT, T0)
    assert lid == build_list_id("acc", "trend", BTC_SPOT, T0)
    assert BINANCE_ID.fullmatch(lid) and len(lid) == 36 and lid.startswith(LIST_ID_PREFIX)
    assert lid not in variants
    lists = {
        lid,
        build_list_id("acc", "trend", BTC_SPOT, T0, leg=1),
        build_list_id("acc", "trend", BTC_SPOT, T0 + 60_000),
        build_list_id("acc", "other", BTC_SPOT, T0),
    }
    assert len(lists) == 4
    assert not lists & variants
    for bad in (dict(leg=-1), dict(complement=-1), dict(leg=True)):
        with pytest.raises((ValueError, TypeError)):
            build_client_order_id(*args, **bad)
    with pytest.raises(TypeError):
        build_client_order_id("acc", "trend", BTC_SPOT, float(T0), "stop")
    with pytest.raises(ValueError):
        build_client_order_id("acc", "trend", BTC_SPOT, T0, "")


# ---------------------------------------------------------------------------
# Foto de la cuenta (D26)
# ---------------------------------------------------------------------------


class _StubVenue(Venue):
    def __init__(self, balances, positions):
        self._balances = balances
        self._positions = positions

    def place_order(self, request):
        raise NotImplementedError

    def cancel_order(self, instrument, client_order_id):
        raise NotImplementedError

    def get_order(self, instrument, client_order_id):
        raise NotImplementedError

    def open_orders(self, instrument=None):
        raise NotImplementedError

    def positions(self):
        return list(self._positions)

    def balances(self):
        return list(self._balances)

    def my_trades(self, since):
        raise NotImplementedError

    def place_order_list(self, order_list):
        raise NotImplementedError

    def cancel_order_list(self, instrument, list_id):
        raise NotImplementedError

    def replace_order_list(self, instrument, list_id, new):
        raise NotImplementedError

    def poll(self, now):
        raise NotImplementedError

    def set_leverage(self, instrument, leverage):
        raise NotImplementedError

    @property
    def specs(self):
        return neutral_spec_book([(BTC_SPOT, "BTC", "USDT", "crypto")])


def test_account_snapshot_adds_free_and_locked():
    venue = _StubVenue(
        balances=[
            VenueBalance("spot", "USDT", D("100.5"), D("20.25")),
            VenueBalance("spot", "BTC", D("0"), D("0.01")),  # todo bloqueado por una lista
            VenueBalance("usdm_perp", "USDT", D("40"), D("60")),  # margen bloqueado
            VenueBalance("spot", "ETH", D("0"), D("0")),  # vacio: no entra
        ],
        positions=[
            VenuePosition(BTC_PERP, D("-0.002"), D("130.10"), D("60"), D("95000.5"), 2),
        ],
    )
    snap = account_snapshot(venue, T0)
    assert snap == AccountSnapshot(
        at=T0,
        wallets=(
            WalletTotal("spot", "USDT", D("120.75")),
            WalletTotal("spot", "BTC", D("0.01")),
            WalletTotal("usdm_perp", "USDT", D("100")),
        ),
        positions=(PositionFoot(BTC_PERP, D("-0.002"), D("60"), D("130.10")),),
    )
    with pytest.raises(TypeError):
        account_snapshot(object(), T0)


# ---------------------------------------------------------------------------
# Stop que dispararia al instante (D18 regla 4)
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("sign", "stop", "last", "fires"),
    [
        (1, "99.99", "100", False),  # largo: estrictamente por debajo, protege
        (1, "100", "100", True),  # justo en el nivel dispara
        (1, "100.01", "100", True),
        (-1, "100.01", "100", False),  # corto: estrictamente por encima, protege
        (-1, "100", "100", True),
        (-1, "99.99", "100", True),
    ],
)
def test_would_trigger_immediately_is_strict_and_mirrored(sign, stop, last, fires):
    assert would_trigger_immediately(sign, D(stop), D(last)) is fires
    # Espejo: el corto en el reflejo del precio responde lo mismo que el largo.
    assert would_trigger_immediately(-sign, D(2) * D(last) - D(stop), D(last)) is fires


def test_would_trigger_immediately_rejects_bad_inputs():
    with pytest.raises(ValueError):
        would_trigger_immediately(0, D("1"), D("1"))
    with pytest.raises(MoneyError):
        would_trigger_immediately(1, 1.0, D("1"))


# ---------------------------------------------------------------------------
# Nivel de una pata adjunta
# ---------------------------------------------------------------------------


def test_attached_level_relative_and_absolute():
    spec = _spec()
    stop = AttachedLeg(OrderType.STOP_MARKET, D("0.015"), None, None, Rule.LEVEL_ADVERSE, "s", False)
    tp = AttachedLeg(OrderType.LIMIT, D("0.015"), None, None, Rule.LEVEL_FAVORABLE, "t", False)
    fill = D("100.33")
    # Largo: stop por debajo hacia abajo, limite por encima hacia arriba.
    assert attached_level(fill, stop, 1, spec) == D("98.82")  # 98.82505 -> abajo
    assert attached_level(fill, tp, 1, spec) == D("101.84")  # 101.83495 -> arriba
    # Corto: espejado, con el redondeo hacia el lado adverso y el favorable.
    assert attached_level(fill, stop, -1, spec) == D("101.84")  # 101.83495 -> arriba
    assert attached_level(fill, tp, -1, spec) == D("98.82")  # 98.82505 -> abajo
    # Con level: el nivel al tick con la regla de la pata.
    fixed = AttachedLeg(OrderType.STOP_MARKET, None, D("91.06"), None, Rule.LEVEL_ADVERSE, "s", False)
    assert attached_level(fill, fixed, 1, spec) == D("91.06")
    off_tick = dataclasses.replace(fixed, level=D("91.065"))
    assert attached_level(fill, off_tick, 1, spec) == D("91.06")
    assert attached_level(fill, off_tick, -1, spec) == D("91.07")


# ---------------------------------------------------------------------------
# Acks y eventos
# ---------------------------------------------------------------------------


def test_acks_carry_their_reason():
    with pytest.raises(ValueError):
        OrderAck("c", OrderStatus.REJECTED, None, T0)
    OrderAck("c", OrderStatus.REJECTED, RejectReason.INSUFFICIENT_BALANCE, T0)
    new = OrderListAck("sal-n", (OrderAck("c", OrderStatus.NEW, None, T0),))
    ReplaceAck("sal-o", ReplaceOutcome.REPLACED, new, None, T0)
    ReplaceAck("sal-o", ReplaceOutcome.REJECTED_OLD_INTACT, None, RejectReason.WOULD_TRIGGER_IMMEDIATELY, T0)
    ReplaceAck("sal-o", ReplaceOutcome.REJECTED_OLD_LOST, None, RejectReason.WOULD_TRIGGER_IMMEDIATELY, T0)
    with pytest.raises(ValueError):
        ReplaceAck("sal-o", ReplaceOutcome.REPLACED, None, None, T0)
    with pytest.raises(ValueError):
        ReplaceAck("sal-o", ReplaceOutcome.REJECTED_OLD_LOST, new, RejectReason.INVALID_ORDER_LIST, T0)
    with pytest.raises(ValueError):
        ReplaceAck("sal-o", ReplaceOutcome.REJECTED_OLD_INTACT, None, None, T0)
    LeverageAck(BTC_PERP, 3, True, None, T0)
    LeverageAck(BTC_PERP, 1, False, RejectReason.LEVERAGE_NOT_ALLOWED, T0)
    with pytest.raises(ValueError):
        LeverageAck(BTC_PERP, 3, False, None, T0)
    with pytest.raises(ValueError):
        VenueOrderUpdate(1, "c", None, OrderStatus.REJECTED, None, T0)


def _fill(**over) -> VenueFill:
    fields = dict(
        seq=1,
        trade_id="t1",
        client_order_id="c",
        instrument=BTC_SPOT,
        side_sign=1,
        qty=D("0.01"),
        price=D("100"),
        quote_qty=D("1"),
        realized_pnl=D("0"),
        margin_delta=D("0"),
        commission=D("0.001"),
        commission_asset="USDT",
        liquidity="taker",
        order_qty=D("0.01"),
        order_quote_amount=None,
        order_filled=True,
        at=T0,
    )
    fields.update(over)
    return VenueFill(**fields)


def test_events_are_decimal_and_signed():
    _fill()
    _fill(commission=D("0"))  # comision cero es valida
    with pytest.raises(MoneyError):
        _fill(commission=D("-0.001"))
    with pytest.raises(MoneyError):
        _fill(price=100.0)
    with pytest.raises(ValueError):
        _fill(liquidity="other")
    with pytest.raises(TypeError):
        _fill(seq=1.0)
    # Funding pagado: wallet_flow <= margin_delta <= 0; cobrado: margin_delta 0.
    VenueFunding(2, BTC_PERP, D("0.0001"), D("100"), D("-0.5"), D("-0.3"), "USDT", T0)
    VenueFunding(2, BTC_PERP, D("-0.0001"), D("100"), D("0.5"), D("0"), "USDT", T0)
    for flow, margin in (("-0.5", "-0.6"), ("-0.5", "0.1"), ("0.5", "-0.1")):
        with pytest.raises(MoneyError):
            VenueFunding(2, BTC_PERP, D("0.0001"), D("100"), D(flow), D(margin), "USDT", T0)
    VenueLiquidation(
        3, "liq1", BTC_PERP, D("0.01"), D("90"), D("0.9"), "USDT", D("-0.1"), D("0.05"), D("-0.15"), T0
    )
    with pytest.raises(MoneyError):
        VenueLiquidation(
            3, "liq1", BTC_PERP, D("0.01"), D("90"), D("0.9"), "USDT", D("-0.1"), D("-0.05"), D("-0.05"), T0
        )
    VenueCashMovement(4, "deposit", "spot", "USDT", D("1000"), "schedule:0:spot", T0)
    with pytest.raises(ValueError):
        VenueCashMovement(4, "transfer", "spot", "USDT", D("1000"), "r", T0)
    with pytest.raises(ValueError):
        VenueCashMovement(4, "deposit", "margin", "USDT", D("1000"), "r", T0)


# ---------------------------------------------------------------------------
# Vocabulario: lo que la interfaz no lleva (D29, restriccion 3)
# ---------------------------------------------------------------------------

EVENTS = (VenueFill, VenueFunding, VenueLiquidation, VenueCashMovement, VenueOrderUpdate)


def _field_names(cls) -> set[str]:
    return {f.name for f in dataclasses.fields(cls)}


def test_interface_carries_no_simulator_vocabulary():
    assert set(typing.get_args(base.VenueEvent)) == set(EVENTS)
    for event in EVENTS:
        names = _field_names(event)
        assert "phase" not in names, event
        assert "after_gap" not in names, event
        assert "seq" in names and "at" in names, event
        # El unico precio de referencia es el del cobro de funding (D12), no uno del modelo.
        if event is not VenueFunding:
            assert "reference_price" not in names, event
    assert {"tag", "leverage"}.isdisjoint(_field_names(OrderRequest))
    venue_members = {name for name, _ in inspect.getmembers(Venue)}
    assert not {n for n in venue_members if "transfer" in n.lower()}
    hints = typing.get_type_hints(OrderState)
    for name, hint in hints.items():
        assert OrderRequest not in (hint, *typing.get_args(hint)), name
    # Nada del simulador en el modulo.
    source = inspect.getsource(base)
    assert "Phase" not in source and "SimFillDetail" not in source
    # Las siete de F2.1, las tres de listas y las del loop son abstractas.
    assert Venue.__abstractmethods__ == {
        "place_order",
        "cancel_order",
        "get_order",
        "open_orders",
        "positions",
        "balances",
        "my_trades",
        "place_order_list",
        "cancel_order_list",
        "replace_order_list",
        "poll",
        "set_leverage",
        "specs",
    }


def test_order_state_is_flat():
    state = OrderState(
        client_order_id="c",
        list_id="sal-x",
        instrument=BTC_SPOT,
        side_sign=-1,
        type=OrderType.TRAILING_STOP,
        status=OrderStatus.NEW,
        qty=None,
        filled_qty=D("0"),
        avg_price=None,
        price=None,
        trigger_price=D("110"),
        trail_distance=D("0.01"),
        reduce_only=True,
        close_position=True,
        trailing_active=False,
        updated_at=T0,
    )
    assert all(
        not dataclasses.is_dataclass(getattr(state, f)) or f == "instrument" for f in _field_names(OrderState)
    )
