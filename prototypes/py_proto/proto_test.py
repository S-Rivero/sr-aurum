"""Guard de truncamiento + Property test con Hypothesis."""

from __future__ import annotations

import numpy as np
import pandas as pd
from hypothesis import given, settings, strategies as st

from ledger import Ledger
from money import SCALE, Rule, from_scaled, money_context, ratio
from rules import calc_ema, calc_rsi


def test_truncation_invariance() -> None:
    rng = np.random.default_rng(42)
    close = pd.Series(2000.0 + np.cumsum(rng.normal(0, 15, 300)))
    full_ema = calc_ema(close, 21)
    full_rsi = calc_rsi(close, 14)

    for cut in (25, 50, 120, 210, 299):
        pd.testing.assert_series_equal(calc_ema(close.iloc[: cut + 1], 21), full_ema.iloc[: cut + 1])
        pd.testing.assert_series_equal(calc_rsi(close.iloc[: cut + 1], 14), full_rsi.iloc[: cut + 1])


@settings(max_examples=100, deadline=None)
@given(st.lists(st.integers(min_value=0, max_value=65535), max_size=40))
def test_ledger_property_hypothesis(steps: list[int]) -> None:
    with money_context():
        l = Ledger()
        l.apply_deposit(from_scaled(10_000 * SCALE))
        fee_rate = from_scaled(100_000)
        one = from_scaled(SCALE)
        for s in steps:
            notional = from_scaled((100 + (s % 500)) * SCALE)
            margin = from_scaled((20 + (s % 100)) * SCALE)
            fee = ratio(notional, fee_rate, one, Rule.FEE_UP)
            if not l.pos.is_open:
                if l.cash >= margin + fee:
                    l.apply_open(1, one, notional, margin, fee)
            else:
                funding = from_scaled((s % 1000) - 500)
                if l.cash > funding:
                    l.apply_funding(funding)
                exit_notional = notional + from_scaled((s % 2000) - 1000)
                l.apply_close(exit_notional, fee)
        l.check_invariants()
