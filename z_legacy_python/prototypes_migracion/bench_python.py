"""
Benchmark comparativo en Python (usando los modulos reales de sr-aurum) contra
el prototipo de Go en `prototypes/go_proto`.

Verifica paridad numerica exacta de indicadores, senales MTF y saldo contable
en `Decimal` (con `money_context()`), y mide tiempos sobre 100.000 velas.
"""

from __future__ import annotations

import json
import time
from decimal import Decimal

import numpy as np
import pandas as pd

from sr_aurum.domain.money import (
    Amount,
    Rule,
    from_scaled,
    money_context,
    ratio,
    require_money_context,
)
from sr_aurum.rules._ema import _calc_ema, ema_cross_up
from sr_aurum.rules._rsi import _calc_rsi, rsi_oversold
from sr_aurum.rules.rule_classes import and_rule

SCALE = 100_000_000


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
        idx1h[i] = i * 3600_000
        close1h[i] = price
        if i % 4 == 3:
            j = i // 4
            idx4h[j] = j * 4 * 3600_000
            close4h[j] = price

    df1h = pd.DataFrame(
        {"close": close1h},
        index=pd.to_datetime(idx1h, unit="ms", utc=True),
    )
    df4h = pd.DataFrame(
        {"close": close4h},
        index=pd.to_datetime(idx4h, unit="ms", utc=True),
    )
    return df1h, df4h


def main() -> None:
    n1h = 100_000
    df1h, df4h = generate_dataset(n1h)

    # 1. Pipeline de indicadores + arbol de reglas MTF (usando sr_aurum.rules real)
    t0 = time.perf_counter()
    df1h["rsi_14"] = _calc_rsi(df1h, {"period": 14})["rsi"]
    df1h["ema_21"] = _calc_ema(df1h, {"period": 21})["ema"]
    df4h["ema_9"] = _calc_ema(df4h, {"period": 9})["ema"]
    df4h["ema_21"] = _calc_ema(df4h, {"period": 21})["ema"]

    dfs = {"1h": df1h, "4h": df4h}
    tree_children = [
        (rsi_oversold, {"timeframe": "1h", "rsi_period": 14, "rsi_os": 45.0, "_cols": {"rsi": "rsi_14"}}),
        (
            ema_cross_up,
            {"timeframe": "4h", "ema_fast": 9, "ema_slow": 21, "_cols": {"ema_fast": "ema_9", "ema_slow": "ema_21"}},
        ),
    ]
    signals_series = and_rule.evaluate(tree_children, dfs, "1h")
    signals = signals_series.to_numpy(dtype=bool)
    signals_ms = (time.perf_counter() - t0) * 1000.0

    # 2. Bucle contable con Decimal en `money_context()` e invariante I2 en cada evento
    t1 = time.perf_counter()
    close_arr = df1h["close"].to_numpy()

    with money_context():
        require_money_context()
        cash: Amount = from_scaled(100_000 * SCALE)
        deposits_net: Amount = cash
        realized: Amount = Decimal(0)
        commissions: Amount = Decimal(0)
        funding_paid: Amount = Decimal(0)

        pos_open = False
        pos_entry_notional: Amount = Decimal(0)
        pos_margin: Amount = Decimal(0)
        events = 1

        ten = Decimal(10)       # divisor para 10%
        thousand = Decimal(1000)  # divisor para 0.1%
        step_cent = from_scaled(1_000_000)  # 0.01
        step_sat = from_scaled(1)           # 1e-8
        funding_step = from_scaled(1_000)

        def check_invariants() -> None:
            if cash < 0 or pos_margin < 0:
                raise RuntimeError("I1 violada")
            left = deposits_net + realized - commissions - funding_paid
            right = cash + pos_margin
            if left != right:
                raise RuntimeError(f"I2 violada: {left} != {right}")

        check_invariants()

        for i in range(n1h - 1):
            trigger = bool(signals[i]) or (i > 400 and i % 25 == 0)
            if not pos_open and trigger:
                notional = from_scaled(int(close_arr[i + 1] * 100) * (SCALE // 100))
                margin = ratio(notional, ten, step_cent, Rule.SPLIT)
                fee = ratio(notional, thousand, step_sat, Rule.CHARGE)
                if cash >= margin + fee:
                    cash = cash - margin - fee
                    commissions = commissions + fee
                    pos_open = True
                    pos_entry_notional = notional
                    pos_margin = margin
                    events += 1
                    check_invariants()
            elif pos_open:
                if i % 8 == 0:
                    cash = cash - funding_step
                    funding_paid = funding_paid + funding_step
                    events += 1
                    check_invariants()
                if i % 10 == 0:
                    exit_notional = from_scaled(int(close_arr[i + 1] * 100) * (SCALE // 100))
                    fee = ratio(exit_notional, thousand, step_sat, Rule.CHARGE)
                    pnl = exit_notional - pos_entry_notional
                    cash = cash + pos_margin + pnl - fee
                    realized = realized + pnl
                    commissions = commissions + fee
                    pos_open = False
                    pos_margin = Decimal(0)
                    events += 1
                    check_invariants()

    ledger_ms = (time.perf_counter() - t1) * 1000.0

    report = {
        "language": "Python 3.13 (sr-aurum)",
        "candles_1h": n1h,
        "candles_4h": len(df4h),
        "signals_count": int(signals.sum()),
        "ledger_events": events,
        "signals_ms": round(signals_ms, 3),
        "ledger_ms": round(ledger_ms, 3),
        "total_ms": round(signals_ms + ledger_ms, 3),
        "final_cash": f"{cash:.8f}",
        "first_ema21_at_20": float(df1h["ema_21"].iloc[20]),
        "first_rsi14_at_14": float(df1h["rsi_14"].iloc[14]),
    }
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
