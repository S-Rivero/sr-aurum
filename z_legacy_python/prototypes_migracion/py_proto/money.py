"""Dinero en Decimal con traps (DM1) y en entero escalado (para comparar paridad de diseno)."""

from __future__ import annotations

from contextlib import AbstractContextManager
from decimal import (
    ROUND_CEILING,
    ROUND_FLOOR,
    ROUND_HALF_EVEN,
    Context,
    Decimal,
    DivisionByZero,
    FloatOperation,
    Inexact,
    InvalidOperation,
    Overflow,
    localcontext,
)
from enum import Enum
from typing import Final

SCALE: Final[int] = 100_000_000
Amount = Decimal

MONEY_CONTEXT: Final[Context] = Context(
    prec=40,
    rounding=ROUND_HALF_EVEN,
    traps=[InvalidOperation, DivisionByZero, Overflow, FloatOperation, Inexact],
)


class MoneyError(Exception):
    """Error de dinero."""


class Rule(Enum):
    QUOTE_CENT = (Decimal("0.01"), ROUND_HALF_EVEN)
    SATOSHI = (Decimal("1e-8"), ROUND_HALF_EVEN)
    FEE_UP = (Decimal("1e-8"), ROUND_CEILING)
    QTY_DOWN = (Decimal("1e-8"), ROUND_FLOOR)


def money_context() -> AbstractContextManager[Context]:
    return localcontext(MONEY_CONTEXT)


def from_scaled(v: int) -> Amount:
    return Decimal(f"{v}E-8")


def ratio(num: Amount, factor: Amount, den: Amount, rule: Rule) -> Amount:
    if den == 0:
        raise MoneyError("division por cero")
    step, mode = rule.value
    n1, d1 = (num * factor).as_integer_ratio()
    n2, d2 = (den * step).as_integer_ratio()
    q, r = divmod(n1 * d2, d1 * n2)
    if r != 0:
        if mode == ROUND_CEILING:
            q += 1
        elif mode == ROUND_HALF_EVEN:
            twice = 2 * r
            denom = d1 * n2
            if twice > denom or (twice == denom and (q & 1)):
                q += 1
    return Decimal(q) * step
