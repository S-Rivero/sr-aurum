"""
Comparacion del libro contra el venue (FASE_2_DISENO.md, seccion 3, `ledger/reconcile.py`;
D26 cambio b; seccion 6.1, `test_exact_reconciler_reports_every_divergence`).
"""

from __future__ import annotations

import inspect
from decimal import Decimal

import pytest

from sr_aurum.domain.account import AccountSnapshot, PositionFoot, WalletTotal
from sr_aurum.domain.money import money_context
from sr_aurum.domain.types import InstrumentId
from sr_aurum.ledger.book import Ledger
from sr_aurum.ledger.events import Deposit, Fill, FillRole
from sr_aurum.ledger.reconcile import (
    Divergence,
    ExactReconciler,
    Reconciler,
    ReconciliationError,
    diff,
)

from . import helpers_ledger as H

D = Decimal
PERP = InstrumentId("usdm_perp", "BTCUSDT")
SPOT = InstrumentId("spot", "BTCUSDT")


@pytest.fixture(autouse=True)
def _money():
    with money_context():
        yield


def _book():
    led: Ledger = H.make_ledger()
    led.append(Deposit(H.header("default", None, 1), "spot", "USDT", D("1000"), D("1000"), D("1000")))
    led.append(Deposit(H.header("default", None, 1), "usdm_perp", "USDT", D("500"), D("500"), D("500")))
    led.append(
        Fill(
            H.header("default", "s1", 2),
            SPOT,
            "BTC",
            "USDT",
            1,
            D("0.01"),
            D("60000"),
            D("600"),
            D(0),
            D(0),
            FillRole.OPEN,
            "taker",
            "t1",
            D("0.01"),
            None,
            True,
        )
    )
    led.append(
        Fill(
            H.header("default", "p1", 3),
            PERP,
            "BTC",
            "USDT",
            -1,
            D("0.02"),
            D("60000"),
            D("1200"),
            D(0),
            D("400"),
            FillRole.OPEN,
            "taker",
            "t2",
            D("0.02"),
            None,
            True,
        )
    )
    return led.book


def _venue(**override):
    wallets = {
        ("spot", "USDT"): D("400"),
        ("spot", "BTC"): D("0.01"),
        ("usdm_perp", "USDT"): D("500"),
    }
    wallets.update(override.pop("wallets", {}))
    foot = dict(qty=D("-0.02"), margin=D("400"), entry_notional=D("1200"))
    foot.update(override.pop("foot", {}))
    positions = () if override.pop("no_position", False) else (PositionFoot(PERP, **foot),)
    return AccountSnapshot(
        at=4,
        wallets=tuple(WalletTotal(m, a, v) for (m, a), v in wallets.items() if v is not None),
        positions=positions,
    )


def test_matching_book_and_venue_have_no_divergence():
    book = _book()
    assert diff(book, _venue()) == ()
    ExactReconciler().check(book, _venue())


def test_exact_reconciler_reports_every_divergence():
    book = _book()
    venue = _venue(
        wallets={("spot", "USDT"): D("400.00000001"), ("usdm_perp", "USDT"): None, ("spot", "ETH"): D("1")},
        foot={"qty": D("-0.03"), "margin": D("399"), "entry_notional": D("1201")},
    )
    found = diff(book, venue)
    kinds = {(d.kind, d.key): (d.book, d.external) for d in found}
    assert kinds == {
        ("wallet", ("spot", "USDT")): (D("400"), D("400.00000001")),  # saldo distinto
        ("wallet", ("usdm_perp", "USDT")): (D("500"), None),  # el venue no tiene la clave
        ("wallet", ("spot", "ETH")): (None, D("1")),  # el libro no tiene la clave
        ("position_qty", ("usdm_perp", "BTCUSDT")): (D("-0.02"), D("-0.03")),
        ("position_margin", ("usdm_perp", "BTCUSDT")): (D("400"), D("399")),
        ("position_entry_notional", ("usdm_perp", "BTCUSDT")): (D("1200"), D("1201")),
    }
    with pytest.raises(ReconciliationError) as err:
        ExactReconciler().check(book, venue)
    assert err.value.divergences == found
    assert "6 diferencia" in str(err.value)
    assert not issubclass(ReconciliationError, ValueError)


@pytest.mark.parametrize(
    ("override", "kind", "key", "book_value", "venue_value"),
    [
        pytest.param(
            {"wallets": {("spot", "USDT"): D("400.01")}},
            "wallet",
            ("spot", "USDT"),
            D("400"),
            D("400.01"),
            id="wallet",
        ),
        pytest.param(
            {"foot": {"qty": D("-0.03")}},
            "position_qty",
            ("usdm_perp", "BTCUSDT"),
            D("-0.02"),
            D("-0.03"),
            id="position_qty",
        ),
        pytest.param(
            {"foot": {"margin": D("399")}},
            "position_margin",
            ("usdm_perp", "BTCUSDT"),
            D("400"),
            D("399"),
            id="position_margin",
        ),
        pytest.param(
            {"foot": {"entry_notional": D("1201")}},
            "position_entry_notional",
            ("usdm_perp", "BTCUSDT"),
            D("1200"),
            D("1201"),
            id="position_entry_notional",
        ),
    ],
)
def test_exact_reconciler_halts_on_a_single_divergence(override, kind, key, book_value, venue_value):
    """Una sola clave distinta (el caso comun: una comision mal asentada) tambien es HALT (M51)."""
    book = _book()
    venue = _venue(**override)
    found = diff(book, venue)
    assert [(d.kind, d.key, d.book, d.external) for d in found] == [(kind, key, book_value, venue_value)]
    with pytest.raises(ReconciliationError, match=r"1 diferencia\(s\)") as err:
        ExactReconciler().check(book, venue)
    assert err.value.divergences == found


def test_a_missing_position_on_either_side_is_a_divergence():
    book = _book()
    found = diff(book, _venue(no_position=True))
    assert {d.kind for d in found} == {"position_qty", "position_margin", "position_entry_notional"}
    assert all(d.external is None for d in found)
    # Una posicion que el venue tiene y el libro no.
    other = InstrumentId("usdm_perp", "ETHUSDT")
    venue = _venue()
    venue = AccountSnapshot(
        venue.at, venue.wallets, venue.positions + (PositionFoot(other, D("1"), D("1"), D("1")),)
    )
    found = diff(book, venue)
    assert {(d.kind, d.book) for d in found} == {
        ("position_qty", None),
        ("position_margin", None),
        ("position_entry_notional", None),
    }


def test_zero_on_one_side_and_missing_on_the_other_is_not_a_divergence():
    book = _book()
    venue = _venue(wallets={("spot", "ETH"): D("0")})
    assert diff(book, venue) == ()


def test_repeated_key_in_the_venue_snapshot_names_its_kind():
    """V7: una clave repetida en la foto del venue levanta con el `kind` de esa clave."""
    book = _book()
    venue = _venue()
    twice = AccountSnapshot(venue.at, venue.wallets, venue.positions + venue.positions)
    with pytest.raises(ReconciliationError) as err:
        diff(book, twice)
    assert [(d.kind, d.key) for d in err.value.divergences] == [("position_qty", ("usdm_perp", "BTCUSDT"))]
    twice = AccountSnapshot(venue.at, venue.wallets + venue.wallets[:1], venue.positions)
    with pytest.raises(ReconciliationError) as err:
        diff(book, twice)
    assert [(d.kind, d.key) for d in err.value.divergences] == [("wallet", ("spot", "USDT"))]


def test_reconciler_is_an_injectable_piece():
    assert issubclass(ExactReconciler, Reconciler)
    assert inspect.isabstract(Reconciler)
    assert list(inspect.signature(diff).parameters) == ["book", "external"]
    assert Divergence.__dataclass_params__.frozen  # type: ignore[attr-defined]
