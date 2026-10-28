"""Runner del prototipo autocontenido en Python."""

from __future__ import annotations

import json
import time

import numpy as np
import pandas as pd

from ledger import Ledger
from money import SCALE, Rule, from_scaled, money_context, ratio
from rules import AndRule, EmaCrossUpRule, RsiOversoldRule, calc_ema, calc_rsi


def generate_dataset(n1h: int) -> tuple[pd.DataFrame, pd.DataFrame]:
    idx1h = np.empty(n1h, dtype=np.int64)
    close1h = np.empty(n1h, dtype=np.float64)
    n4h = n1h // 4
    idx4h = np.empty(n4h, dtype=np.int64)
    close4h = np.empty(n4h, dtype=np.float64)

    price = 30000.0
    for i in range(n1h):
        step_int = (i * 1103515245 + 12345) & 0x7FFFFFFF
        step = (step_int / float(0x7FFFFFFF)) - 0.4995
        price = price * (1.0 + step * 0.004)
        idx1h[i] = i * 3_600_000
        close1h[i] = price
        if i % 4 == 3:
            j = i // 4
            idx4h[j] = j * 4 * 3_600_000
            close4h[j] = price

    return (
        pd.DataFrame({"close": close1h}, index=pd.to_datetime(idx1h, unit="ms", utc=True)),
        pd.DataFrame({"close": close4h}, index=pd.to_datetime(idx4h, unit="ms", utc=True)),
    )


def main() -> None:
    n1h = 100_000
    df1h, df4h = generate_dataset(n1h)

    t0 = time.perf_counter()
    df1h["rsi_14"] = calc_rsi(df1h["close"], 14)
    df1h["ema_21"] = calc_ema(df1h["close"], 21)
    df4h["ema_9"] = calc_ema(df4h["close"], 9)
    df4h["ema_21"] = calc_ema(df4h["close"], 21)

    tree = AndRule([
        RsiOversoldRule("1h", "rsi_14", 45.0),
        EmaCrossUpRule("4h", "ema_9", "ema_21"),
    ])
    signals = tree.evaluate({"1h": df1h, "4h": df4h}, "1h").to_numpy(dtype=bool)
    signals_ms = (time.perf_counter() - t0) * 1000.0

    t1 = time.perf_counter()
    close_arr = df1h["close"].to_numpy()
    with money_context():
        ledger = Ledger()
        ledger.apply_deposit(from_scaled(100_000 * SCALE))
        fee_rate = from_scaled(100_000)
        ten_pct = from_scaled(10_000_000)
        one = from_scaled(SCALE)
        funding_step = from_scaled(1_000)

        for i in range(n1h - 1):
            trigger = bool(signals[i]) or (i > 400 and i % 25 == 0)
            if not ledger.pos.is_open and trigger:
                notional = from_scaled(int(close_arr[i + 1] * 100) * (SCALE // 100))
                margin = ratio(notional, ten_pct, one, Rule.QUOTE_CENT)
                fee = ratio(notional, fee_rate, one, Rule.FEE_UP)
                if ledger.cash >= margin + fee:
                    ledger.apply_open(1, one, notional, margin, fee)
            elif ledger.pos.is_open:
                if i % 8 == 0:
                    ledger.apply_funding(funding_step)
                if i % 10 == 0:
                    exit_notional = from_scaled(int(close_arr[i + 1] * 100) * (SCALE // 100))
                    fee = ratio(exit_notional, fee_rate, one, Rule.FEE_UP)
                    ledger.apply_close(exit_notional, fee)
    ledger_ms = (time.perf_counter() - t1) * 1000.0

    print(
        json.dumps(
            {
                "language": "Python 3.13 (py_proto)",
                "candles_1h": n1h,
                "candles_4h": len(df4h),
                "signals_count": int(signals.sum()),
                "ledger_events": ledger.events,
                "signals_ms": round(signals_ms, 3),
                "ledger_ms": round(ledger_ms, 3),
                "total_ms": round(signals_ms + ledger_ms, 3),
                "final_cash": f"{ledger.cash:.8f}",
                "first_ema21_at_20": float(df1h["ema_21"].iloc[20]),
                "first_rsi14_at_14": float(df1h["rsi_14"].iloc[14]),
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
