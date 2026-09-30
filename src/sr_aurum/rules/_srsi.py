"""
Stochastic RSI + las reglas que lo usan.

Indicador multi-columna: roles ('k', 'd').
"""

from __future__ import annotations

import pandas as pd

from sr_aurum.rules._helpers import turn_up
from sr_aurum.rules._rsi import _calc_rsi
from sr_aurum.rules.rule_classes import INDICATOR_CALC_CATALOG, IndicatorRule, RuleCategory


def _calc_srsi(df: pd.DataFrame, spec: dict) -> dict[str, pd.Series]:
    """Stochastic RSI: estocastico aplicado sobre el RSI, con suavizado K y D."""
    rsi_p = int(spec["rsi_period"])
    stoch_p = int(spec["stoch_period"])
    k_p = int(spec["k"])
    d_p = int(spec["d"])

    rsi = _calc_rsi(df, {"period": rsi_p})["rsi"]
    rsi_min = rsi.rolling(stoch_p).min()
    rsi_max = rsi.rolling(stoch_p).max()

    stoch = 100 * (rsi - rsi_min) / (rsi_max - rsi_min)
    k = stoch.rolling(k_p).mean()
    d = k.rolling(d_p).mean()

    return {"k": k, "d": d}


INDICATOR_CALC_CATALOG["srsi"] = _calc_srsi


def _pipeline_srsi(cfg: dict) -> list[dict]:
    rp, sp = cfg["srsi_rsi_period"], cfg["srsi_stoch_period"]
    kp, dp = cfg["srsi_smooth_k"], cfg["srsi_smooth_d"]
    base = f"srsi_{rp}_{sp}_{kp}_{dp}"
    return [
        {
            "kind": "srsi",
            "timeframe": cfg["timeframe"],
            "rsi_period": rp,
            "stoch_period": sp,
            "k": kp,
            "d": dp,
            "cols": {"k": f"{base}_k", "d": f"{base}_d"},
        }
    ]


def _warmup_srsi(cfg: dict) -> int:
    """
    SRSI — warmup del RSI base (Wilder x20) mas las ventanas encadenadas.

    El RSI base pide mas que el RSI solo (x15): el estocastico divide por el
    rango max-min del RSI en la ventana, que puede ser chico, y amplifica el
    residuo. Fijado por tests/test_warmup_sufficiency.py (rtol=1e-4): el peor
    inicio medido pide ~14n + ventanas; 20n deja margen. Era 7n (paso 11).
    """
    return (
        int(cfg["srsi_rsi_period"]) * 20
        + int(cfg["srsi_stoch_period"])
        + int(cfg["srsi_smooth_k"])
        + int(cfg["srsi_smooth_d"])
    )


def _eval_srsi_oversold(df: pd.DataFrame, cfg: dict) -> pd.Series:
    """SRSI K en sobreventa y girando al alza (reversion)."""
    return turn_up(df[cfg["_cols"]["k"]], cfg["srsi_os"])


srsi_oversold = IndicatorRule(
    name="srsi_oversold",
    category=RuleCategory.OSCILLATOR,
    eval_func=_eval_srsi_oversold,
    pipeline_indicators_func=_pipeline_srsi,
    warmup_func=_warmup_srsi,
    param_keys=[
        "timeframe",
        "srsi_rsi_period",
        "srsi_stoch_period",
        "srsi_smooth_k",
        "srsi_smooth_d",
        "srsi_os",
    ],
)
