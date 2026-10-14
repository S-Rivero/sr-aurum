"""
Comparacion del libro contra el venue (FASE_2_DISENO.md, seccion 3, `ledger/reconcile.py`;
D26 cambio b; enganche de F3.8 y F3.9).

`diff` es pura: compara la union de claves de los dos lados (saldos por
mercado y activo; cantidad con signo, margen y nocional de entrada por
posicion de USD-M). Una clave que falta de un lado con valor distinto de cero
del otro ES una divergencia.

`Reconciler` es la pieza que el loop recibe inyectada. En backtest es
`ExactReconciler`, con tolerancia cero. La Fase 5 agrega aca el conciliador
con tolerancia por activo y el halt, sin tocar el loop.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Iterable
from dataclasses import dataclass
from decimal import Decimal
from typing import TYPE_CHECKING, Final, Literal

from sr_aurum.domain.account import AccountSnapshot
from sr_aurum.domain.money import Amount

if TYPE_CHECKING:
    from sr_aurum.ledger.book import Book

ZERO: Final[Decimal] = Decimal(0)

DivergenceKind = Literal["wallet", "position_qty", "position_margin", "position_entry_notional", "pocket"]


class ReconciliationError(Exception):
    """El libro y el venue no coinciden. No hereda de ValueError."""

    def __init__(self, divergences: tuple[Divergence, ...]) -> None:
        self.divergences = divergences
        lines = "\n".join(f"  {d.kind} {d.key}: libro {d.book}, venue {d.external}" for d in divergences)
        super().__init__(f"{len(divergences)} diferencia(s) entre el libro y el venue:\n{lines}")


@dataclass(frozen=True, slots=True)
class Divergence:
    kind: DivergenceKind
    key: tuple[str, ...]  # (market, asset), (market, symbol) o, en "pocket", (sleeve, market, asset)
    book: Amount | None  # None: el libro no tiene esa clave
    external: Amount | None  # None: el venue no la tiene


def _compare(
    kind: DivergenceKind, ours: dict[tuple[str, ...], Amount], theirs: dict[tuple[str, ...], Amount]
) -> list[Divergence]:
    out = []
    for key in sorted(set(ours) | set(theirs)):
        a = ours.get(key)
        b = theirs.get(key)
        if (a if a is not None else ZERO) != (b if b is not None else ZERO):
            out.append(Divergence(kind, key, a, b))
    return out


def _unique(
    pairs: Iterable[tuple[tuple[str, ...], Amount]], kind: DivergenceKind, what: str
) -> dict[tuple[str, ...], Amount]:
    out: dict[tuple[str, ...], Amount] = {}
    for key, value in pairs:
        if key in out:
            raise ReconciliationError((Divergence(kind, key, None, value),)) from ValueError(
                f"clave repetida en la foto del venue ({what}): {key}"
            )
        out[key] = value
    return out


def diff(book: Book, external: AccountSnapshot) -> tuple[Divergence, ...]:
    """Pura. Compara la union de claves de los dos lados."""
    wallets_book = {(m, a): v for (m, a), v in book.wallets().items()}
    wallets_ext = _unique((((w.market, w.asset), w.total) for w in external.wallets), "wallet", "saldos")
    # Las posiciones del venue son las de USD-M: en spot la posicion es el saldo.
    perp = [p for p in book.positions() if p.instrument.market == "usdm_perp"]
    feet = list(external.positions)
    qty_ext = _unique(
        (((f.instrument.market, f.instrument.symbol), f.qty) for f in feet), "position_qty", "posiciones"
    )
    margin_ext = {(f.instrument.market, f.instrument.symbol): f.margin for f in feet}
    notional_ext = {(f.instrument.market, f.instrument.symbol): f.entry_notional for f in feet}
    qty_book = {(p.instrument.market, p.instrument.symbol): p.side_sign * p.qty for p in perp}
    margin_book = {(p.instrument.market, p.instrument.symbol): p.margin for p in perp}
    notional_book = {(p.instrument.market, p.instrument.symbol): p.entry_notional for p in perp}
    found = (
        _compare("wallet", wallets_book, wallets_ext)
        + _compare("position_qty", qty_book, qty_ext)
        + _compare("position_margin", margin_book, margin_ext)
        + _compare("position_entry_notional", notional_book, notional_ext)
    )
    return tuple(found)


class Reconciler(ABC):
    """La pieza que el loop recibe inyectada."""

    @abstractmethod
    def check(self, book: Book, external: AccountSnapshot) -> None: ...


class ExactReconciler(Reconciler):
    """Tolerancia cero: cualquier Divergence levanta ReconciliationError con la lista completa. Backtest."""

    def check(self, book: Book, external: AccountSnapshot) -> None:
        found = diff(book, external)
        if found:
            raise ReconciliationError(found)
