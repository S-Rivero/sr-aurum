"""
Property tests del libro con el generador de F3.12 (FASE_2_DISENO.md, seccion 6.1, "ledger";
seccion 6.2: la secuencia es el espacio de busqueda).

Cada test corre secuencias de `helpers_ledger.scenarios()` contra un `Ledger`:
los eventos validos entran, los invalidos se rechazan con `LedgerError` sin
mover el diario ni el libro, y los reinicios reconstruyen el libro desde el
diario y siguen.
"""

from __future__ import annotations

from collections.abc import Callable
from fractions import Fraction

import pytest
from hypothesis import HealthCheck, given, settings

from sr_aurum.domain.money import assert_clean_flags, money_context
from sr_aurum.ledger.book import Ledger, LedgerError
from sr_aurum.ledger.events import Commission, Fill, LedgerEvent
from sr_aurum.ledger.invariants import Tally, check_all, check_content, check_unit_cost_step

from . import helpers_ledger as H

PROPERTY = settings(max_examples=100, deadline=None, suppress_health_check=[HealthCheck.too_slow])

pytestmark = pytest.mark.slow


def _tally(ledger: Ledger) -> Tally:
    tally = Tally()
    for event in ledger.journal:
        tally.add(event)
    return tally


def run_scenario(
    scenario: H.Scenario,
    after_event: Callable[[Ledger, object, LedgerEvent, object], None] | None = None,
    *,
    against_model: bool = False,
) -> Ledger:
    """
    Corre el escenario. `after_event(ledger, antes, evento, despues)` corre despues de
    cada evento valido, con las posiciones antes y despues (dicts por instrumento).
    Con `against_model`, despues de cada paso el libro se compara contra el modelo
    independiente del generador (`Step.expect`).
    """
    ledger = H.make_ledger()
    for step in scenario.steps:
        if step.kind == "restart":
            state = H.book_state(ledger.book)
            ledger = H.replay(ledger.journal)
            assert H.book_state(ledger.book) == state
        elif step.kind == "invalid":
            n = len(ledger.journal)
            state = H.book_state(ledger.book)
            with pytest.raises(LedgerError):
                if step.batch:
                    ledger.append_batch(step.events)
                else:
                    for event in step.events:
                        ledger.append(event)
            assert len(ledger.journal) == n, step.note
            assert H.book_state(ledger.book) == state, step.note
        elif step.batch and after_event is None:
            ledger.append_batch(step.events)
        else:
            for event in step.events:
                before = {p.instrument: p for p in ledger.book.positions()}
                ledger.append(event)
                if after_event is not None:
                    after = {p.instrument: p for p in ledger.book.positions()}
                    after_event(ledger, before, event, after)
        if against_model:
            assert step.expect is not None, step.note
            assert H.book_view(ledger.book) == step.expect, step.note
    return ledger


@PROPERTY
@given(H.scenarios())
def test_invariants_hold_after_every_event(scenario):
    def check(ledger, before, event, after):
        # El Ledger ya asierta; aca se repite con un Tally armado aparte, desde el diario.
        check_all(ledger.book, _tally(ledger), H.ASSETS)

    with money_context():
        ledger = run_scenario(scenario, after_event=check)
        check_all(ledger.book, _tally(ledger), H.ASSETS)
        assert_clean_flags()


@PROPERTY
@given(H.scenarios())
def test_book_matches_the_independent_model_after_every_step(scenario):
    """
    Atribucion: despues de cada paso (valido, rechazado o reinicio), la caja de
    cada sleeve en cada billetera, la posicion de cada estrategia (cantidad,
    costo, nocional, margen, abierta, lado), las tenencias de la cuenta y las
    cuotas son las del modelo del generador, que no usa el libro.
    """
    with money_context():
        run_scenario(scenario, against_model=True)


@PROPERTY
@given(H.scenarios())
def test_replay_equals_incremental(scenario):
    with money_context():
        ledger = run_scenario(scenario)
        events = list(ledger.journal)
        assert H.book_state(H.replay(H.journal_of(events)).book) == H.book_state(ledger.book)
        # Reinicio a mitad: replay de un prefijo y seguir con el resto.
        cut = len(events) // 2
        half = H.replay(H.journal_of(events[:cut]))
        for event in events[cut:]:
            half.append(event)
        assert H.book_state(half.book) == H.book_state(ledger.book)
        assert half.book.units() == ledger.book.units()


@PROPERTY
@given(H.scenarios())
def test_cash_oracle_from_events(scenario):
    with money_context():
        ledger = run_scenario(scenario)
        book = ledger.book
        assert all(p.qty == 0 for p in book.positions() if p.instrument.market == H.USDM)
        cash = sum((Fraction(v) for (m, a), v in book.wallets().items() if a == H.QUOTE), Fraction(0))
        assert cash == H.cash_oracle(list(ledger.journal))
        # capital_libro - caja == costo de residuos y tenencias, segun el modelo (que no usa el libro).
        model = scenario.model
        residue = sum((model.pos[s.name].cost for s in H.STRATEGIES), H.D(0))
        held = model.hold[H.SPOT][1] + model.hold[H.USDM][1]
        assert Fraction(book.capital()) - cash == Fraction(residue + held)


@PROPERTY
@given(H.scenarios())
def test_flat_implies_zero_cost_and_margin(scenario):
    def check(ledger, before, event, after):
        for p in after.values():
            if p.qty == 0:
                assert (p.cost_basis, p.entry_notional, p.margin) == (0, 0, 0), p
                assert not p.is_open, p

    with money_context():
        run_scenario(scenario, after_event=check)


@PROPERTY
@given(H.scenarios())
def test_unit_cost_moves_only_as_each_entry_allows(scenario):
    def check(ledger, before, event, after):
        fill = event if type(event) is Fill else None
        if type(event) is Commission:
            fill = ledger.book._fill_of(event.fill_trade_id)
        for instrument in set(before) | set(after):
            check_unit_cost_step(before.get(instrument), event, after.get(instrument), H.ASSETS, fill=fill)

    with money_context():
        run_scenario(scenario, after_event=check)


@PROPERTY
@given(H.scenarios())
def test_every_amount_is_a_multiple_of_its_precision(scenario):
    def check(ledger, before, event, after):
        check_content(ledger.book, H.ASSETS)

    with money_context():
        run_scenario(scenario, after_event=check)


@PROPERTY
@given(H.scenarios())
def test_fiscal_fields_present_on_every_fill(scenario):
    """F3.11: fecha, par, cantidad, precio, comision y su activo, unidos por trade_id."""
    with money_context():
        ledger = run_scenario(scenario)
    events = list(ledger.journal)
    fees = {e.fill_trade_id: e for e in events if type(e) is Commission}
    for e in events:
        if type(e) is not Fill:
            continue
        assert type(e.header.at) is int
        assert e.instrument.symbol and e.base and e.quote
        assert e.qty > 0 and e.price > 0
        fee = fees[e.trade_id]
        assert fee.asset and fee.amount >= 0
