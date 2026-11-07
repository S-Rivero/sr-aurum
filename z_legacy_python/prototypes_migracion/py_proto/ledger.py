"""Libro contable con invariantes I1 e I2 asertadas tras cada evento."""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal

from money import Amount

ZERO = Decimal(0)


class LedgerError(Exception):
    """Violacion de estado o de invariante contable."""


@dataclass(slots=True)
class PnlTotals:
    deposits_net: Amount = ZERO
    realized: Amount = ZERO
    commissions: Amount = ZERO
    liquidation_fees: Amount = ZERO
    funding_paid: Amount = ZERO

    @property
    def left_side(self) -> Amount:
        return self.deposits_net + self.realized - self.commissions - self.liquidation_fees - self.funding_paid


@dataclass(slots=True)
class Position:
    is_open: bool = False
    side_sign: int = 1
    qty: Amount = ZERO
    entry_notional: Amount = ZERO
    margin: Amount = ZERO
    round_trip: int = 0


@dataclass(slots=True)
class Ledger:
    cash: Amount = ZERO
    pos: Position = field(default_factory=Position)
    totals: PnlTotals = field(default_factory=PnlTotals)
    events: int = 0

    def check_invariants(self) -> None:
        if self.cash < ZERO or self.pos.margin < ZERO:
            raise LedgerError(f"I1 violada: cash={self.cash}, margin={self.pos.margin}")
        if self.totals.left_side != self.cash + self.pos.margin:
            raise LedgerError(f"I2 violada: {self.totals.left_side} != {self.cash + self.pos.margin}")

    def apply_deposit(self, amount: Amount) -> None:
        if amount <= ZERO:
            raise LedgerError("deposito no positivo")
        self.cash += amount
        self.totals.deposits_net += amount
        self.events += 1
        self.check_invariants()

    def apply_open(self, side_sign: int, qty: Amount, notional: Amount, margin: Amount, fee: Amount) -> None:
        if self.pos.is_open or self.cash < margin + fee:
            raise LedgerError("apertura invalida")
        self.cash = self.cash - margin - fee
        self.totals.commissions += fee
        self.pos = Position(True, side_sign, qty, notional, margin, self.pos.round_trip + 1)
        self.events += 1
        self.check_invariants()

    def apply_funding(self, funding_paid: Amount) -> None:
        if not self.pos.is_open:
            raise LedgerError("funding sin posicion")
        self.cash -= funding_paid
        self.totals.funding_paid += funding_paid
        self.events += 1
        self.check_invariants()

    def apply_close(self, exit_notional: Amount, fee: Amount) -> None:
        if not self.pos.is_open:
            raise LedgerError("cierre sin posicion")
        pnl = (
            exit_notional - self.pos.entry_notional
            if self.pos.side_sign > 0
            else self.pos.entry_notional - exit_notional
        )
        self.cash = self.cash + self.pos.margin + pnl - fee
        self.totals.realized += pnl
        self.totals.commissions += fee
        self.pos = Position(False, round_trip=self.pos.round_trip)
        self.events += 1
        self.check_invariants()
