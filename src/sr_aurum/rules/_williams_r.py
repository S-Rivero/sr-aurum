"""
Williams %R + las reglas que lo usan.
Oscila entre -100 (sobreventa) y 0 (sobrecompra).
"""

from __future__ import annotations

import pandas as pd

from sr_aurum.rules._helpers import turn_down, turn_up
from sr_aurum.rules.rule_classes import INDICATOR_CALC_CATALOG, IndicatorRule, RuleCategory


def _calc_williams_r(df: pd.DataFrame, spec: dict) -> dict[str, pd.Series]:
    """Posicion del cierre respecto al rango high-low de los ultimos N periodos."""
    period = int(spec["period"])
    highest_high = df["high"].rolling(period).max()
    lowest_low = df["low"].rolling(period).min()
    return {"willr": -100 * (highest_high - df["close"]) / (highest_high - lowest_low)}


INDICATOR_CALC_CATALOG["williams_r"] = _calc_williams_r


def _pipeline_williams_r(cfg: dict) -> list[dict]:
    p = cfg["williams_r_period"]
    return [
        {
            "kind": "williams_r",
            "timeframe": cfg["timeframe"],
            "period": p,
            "cols": {"willr": f"willr_{p}"},
        }
    ]


def _warmup_williams_r(cfg: dict) -> int:
    """Williams %R — rolling window: period + 1."""
    return int(cfg["williams_r_period"]) + 1


def _eval_williams_r_oversold(df: pd.DataFrame, cfg: dict) -> pd.Series:
    """%R en sobreventa (< umbral, ej. -80) y girando al alza (reversion)."""
    return turn_up(df[cfg["_cols"]["willr"]], cfg["williams_r_os"])


williams_r_oversold = IndicatorRule(
    name="williams_r_oversold",
    category=RuleCategory.OSCILLATOR,
    eval_func=_eval_williams_r_oversold,
    pipeline_indicators_func=_pipeline_williams_r,
    warmup_func=_warmup_williams_r,
    param_keys=["timeframe", "williams_r_period", "williams_r_os"],
)


def _eval_williams_r_overbought(df: pd.DataFrame, cfg: dict) -> pd.Series:
    """%R en sobrecompra (> umbral, ej. -20) y girando a la baja (reversion bajista)."""
    return turn_down(df[cfg["_cols"]["willr"]], cfg["williams_r_ob"])


williams_r_overbought = IndicatorRule(
    name="williams_r_overbought",
    category=RuleCategory.OSCILLATOR,
    eval_func=_eval_williams_r_overbought,
    pipeline_indicators_func=_pipeline_williams_r,
    warmup_func=_warmup_williams_r,
    param_keys=["timeframe", "williams_r_period", "williams_r_ob"],
)
