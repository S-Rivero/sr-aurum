"""
Eventos del libro y diario append-only (FASE_2_DISENO.md, seccion 3: `ledger/events.py` y
`ledger/journal.py`; F3.1, F3.2, F3.11; seccion 6.1, `test_journal_has_no_mutation_api`).
"""

from __future__ import annotations

import dataclasses
import inspect
from decimal import Decimal

import numpy as np
import pytest

from sr_aurum.domain.money import MoneyError
from sr_aurum.domain.types import InstrumentId
from sr_aurum.ledger import events as ev
from sr_aurum.ledger.events import (
    EVENT_TYPES,
    VALUATION_RULES_VERSION,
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
from sr_aurum.ledger.journal import Journal, MemoryJournal

D = Decimal
BTC_SPOT = InstrumentId("spot", "BTCUSDT")
BTC_PERP = InstrumentId("usdm_perp", "BTCUSDT")


def header(
    seq: int = 0, at: int = 1_000, sleeve: str = "default", strategy: str | None = "s1"
) -> EventHeader:
    return EventHeader(seq=seq, at=at, account="acc", sleeve=sleeve, strategy_id=strategy, source="src")


def one_of_each() -> list[LedgerEvent]:
    h = header()
    return [
        Deposit(header(strategy=None), "spot", "USDT", D("1000"), D("1000"), D("1000")),
        Withdrawal(header(strategy=None), "spot", "USDT", D("10"), D("10"), D("10")),
        Transfer(header(strategy=None), "USDT", D("5"), "spot", "usdm_perp"),
        Fill(
            h,
            BTC_SPOT,
            "BTC",
            "USDT",
            1,
            D("0.01"),
            D("60000"),
            D("600"),
            D("0"),
            D("0"),
            FillRole.OPEN,
            "taker",
            "t1",
            D("0.01"),
            None,
            True,
        ),
        Commission(h, "t1", "spot", "BTC", D("0.00001")),
        FundingPayment(h, BTC_PERP, D("0.0001"), D("60000"), D("-0.6"), D("-0.6"), "USDT"),
        Liquidation(
            h, BTC_PERP, "USDT", D("0.01"), D("40000"), D("400"), D("-200"), D("10"), D("-210"), "t2"
        ),
        Adjustment(header(strategy=None), "spot", "USDT", D("1"), D("1"), "r", "f1"),
    ]


# ---------------------------------------------------------------------------
# Eventos
# ---------------------------------------------------------------------------


def test_valuation_rules_version_is_part_of_the_format():
    assert VALUATION_RULES_VERSION == 1
    assert type(VALUATION_RULES_VERSION) is int


def test_every_event_type_is_built_and_listed():
    built = one_of_each()
    assert {type(e) for e in built} == set(EVENT_TYPES)
    for e in built:
        assert isinstance(e, LedgerEvent)


def test_events_carry_the_assets_they_move():
    """`flows` es pura: el fill trae base y quote; la liquidacion, su quote; los demas, su activo."""
    names = {t.__name__: {f.name for f in dataclasses.fields(t)} for t in EVENT_TYPES}
    assert {"base", "quote", "quote_qty", "realized_pnl", "margin_delta"} <= names["Fill"]
    assert {"quote", "quote_qty", "realized_pnl", "liquidation_fee", "margin_delta"} <= names["Liquidation"]
    assert {"wallet_flow", "margin_delta", "asset"} <= names["FundingPayment"]
    assert {"market", "asset", "amount", "fill_trade_id"} <= names["Commission"]
    assert {"units", "valued_quote"} <= names["Deposit"]
    assert {"units", "valued_quote"} <= names["Withdrawal"]
    # Ningun campo llamado `funding` o `fee` a secas (D12).
    for fields in names.values():
        assert "funding" not in fields


def test_fill_roles_are_the_four_of_f32():
    assert [r.name for r in FillRole] == ["OPEN", "INCREASE", "REDUCE", "CLOSE"]


@pytest.mark.parametrize(
    "bad",
    [1.0, np.float64(1.0), 1, Decimal("NaN"), Decimal("Infinity")],
    ids=["float", "numpy_float", "int", "nan", "inf"],
)
def test_money_fields_only_take_finite_decimals(bad):
    with pytest.raises(MoneyError):
        Deposit(header(), "spot", "USDT", bad, D("1"), D("1"))
    with pytest.raises(MoneyError):
        FundingPayment(header(), BTC_PERP, D("0.0001"), D("1"), bad, D("0"), "USDT")
    with pytest.raises(MoneyError):
        Fill(
            header(),
            BTC_SPOT,
            "BTC",
            "USDT",
            1,
            D("1"),
            D("1"),
            D("1"),
            D("0"),
            D("0"),
            FillRole.OPEN,
            "taker",
            "t",
            bad,
            None,
            True,
        )


def test_event_types_are_checked_not_values():
    # Un valor invalido (cantidad cero, comision negativa) se construye: lo rechaza el libro.
    Fill(
        header(),
        BTC_SPOT,
        "BTC",
        "USDT",
        1,
        D("0"),
        D("1"),
        D("1"),
        D("0"),
        D("0"),
        FillRole.OPEN,
        "taker",
        "t",
        None,
        None,
        True,
    )
    Commission(header(), "t", "spot", "USDT", D("-1"))
    # Los tipos si se validan.
    with pytest.raises(TypeError):
        Fill(
            header(),
            BTC_SPOT,
            "BTC",
            "USDT",
            True,
            D("1"),
            D("1"),
            D("1"),
            D("0"),
            D("0"),
            FillRole.OPEN,
            "taker",
            "t",
            None,
            None,
            True,
        )
    with pytest.raises(TypeError):
        Fill(
            header(),
            BTC_SPOT,
            "BTC",
            "USDT",
            1,
            D("1"),
            D("1"),
            D("1"),
            D("0"),
            D("0"),
            "open",
            "taker",
            "t",
            None,
            None,
            True,
        )
    with pytest.raises(TypeError):
        Deposit(header(), "tradfi_perp", "USDT", D("1"), D("1"), D("1"))
    with pytest.raises(TypeError):
        Transfer(header(), "", D("1"), "spot", "usdm_perp")
    with pytest.raises(TypeError):
        EventHeader(seq=0, at=np.int64(5), account="a", sleeve="s", strategy_id=None, source="x")
    # E03: `strategy_id` es texto no vacio o None; ni "" ni un numero entran al diario.
    for bad_strategy in ("", 1):
        with pytest.raises(TypeError, match="EventHeader.strategy_id"):
            EventHeader(seq=0, at=5, account="a", sleeve="s", strategy_id=bad_strategy, source="x")
    with pytest.raises(TypeError):
        Liquidation(
            header(), ("usdm_perp", "BTCUSDT"), "USDT", D("1"), D("1"), D("1"), D("0"), D("0"), D("0"), "t"
        )


def test_events_are_frozen():
    for e in one_of_each():
        params = type(e).__dataclass_params__
        assert params.frozen, type(e).__name__
        with pytest.raises(dataclasses.FrozenInstanceError):
            e.header = header()  # type: ignore[misc]
    with pytest.raises(dataclasses.FrozenInstanceError):
        header().seq = 3  # type: ignore[misc]


def test_events_hold_only_plain_types():
    """Cada evento se mapea a una fila sin perder nada (4.1): campos de tipos simples."""
    allowed = (int, str, bool, Decimal, FillRole, InstrumentId, EventHeader, type(None))
    for e in one_of_each():
        for f in dataclasses.fields(e):
            assert isinstance(getattr(e, f.name), allowed), (type(e).__name__, f.name)


# ---------------------------------------------------------------------------
# Diario
# ---------------------------------------------------------------------------


def test_journal_has_no_mutation_api():
    public = {name for name, _ in inspect.getmembers(MemoryJournal) if not name.startswith("_")}
    assert public == {"append", "append_batch", "since"}
    dunders = {name for name in vars(MemoryJournal) if name.startswith("__") and name.endswith("__")}
    for forbidden in ("__setitem__", "__delitem__", "__getitem__", "__iadd__"):
        assert not hasattr(MemoryJournal, forbidden), forbidden
    assert {"__iter__", "__len__"} <= dunders
    journal = MemoryJournal()
    journal.append(one_of_each()[0])
    with pytest.raises(TypeError):
        journal[0] = one_of_each()[1]  # type: ignore[index]
    with pytest.raises(AttributeError):
        journal.extra = 1  # type: ignore[attr-defined]


def test_memory_journal_is_a_journal():
    assert Journal in MemoryJournal.__mro__


def test_seq_starts_at_one_and_is_dense():
    journal = MemoryJournal()
    out = [journal.append(e) for e in one_of_each()[:3]]
    assert [e.header.seq for e in out] == [1, 2, 3]
    batch = journal.append_batch(one_of_each()[3:6])
    assert [e.header.seq for e in batch] == [4, 5, 6]
    assert [e.header.seq for e in journal] == [1, 2, 3, 4, 5, 6]
    assert len(journal) == 6


def test_journal_assigns_seq_over_what_the_event_brought():
    journal = MemoryJournal()
    e = one_of_each()[0]
    e = dataclasses.replace(e, header=dataclasses.replace(e.header, seq=99))
    stored = journal.append(e)
    assert stored.header.seq == 1
    # El resto del evento no cambia.
    assert dataclasses.replace(stored, header=e.header) == e


def test_append_batch_is_all_or_nothing():
    journal = MemoryJournal()
    journal.append(one_of_each()[0])
    good = one_of_each()[1:3]
    with pytest.raises(TypeError):
        journal.append_batch([good[0], object(), good[1]])  # type: ignore[list-item]
    assert len(journal) == 1
    assert journal.append_batch([]) == ()
    assert len(journal) == 1
    out = journal.append_batch(good)
    assert [e.header.seq for e in out] == [2, 3]


def test_append_rejects_what_is_not_a_ledger_event():
    journal = MemoryJournal()
    with pytest.raises(TypeError):
        journal.append(header())  # type: ignore[arg-type]
    assert len(journal) == 0


def test_since_returns_what_came_after():
    journal = MemoryJournal()
    journal.append_batch(one_of_each())
    assert [e.header.seq for e in journal.since(0)] == list(range(1, 9))
    assert [e.header.seq for e in journal.since(5)] == [6, 7, 8]
    assert list(journal.since(8)) == []
    with pytest.raises(ValueError):
        journal.since(-1)


def test_iteration_is_a_snapshot():
    journal = MemoryJournal()
    journal.append(one_of_each()[0])
    it = iter(journal)
    journal.append(one_of_each()[1])
    assert len(list(it)) == 1
    assert len(list(journal)) == 2


def test_events_module_has_no_project_imports_beyond_domain():
    source = inspect.getsource(ev)
    assert "sr_aurum.venue" not in source
    assert "sr_aurum.engine" not in source
