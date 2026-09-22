"""
Senales de volumen (MA, ratio, OBV, VWAP rolling) + las reglas que las usan.

Indicador multi-columna: roles ('ma', 'ratio', 'obv', 'vwap').

Dos advertencias sobre la semantica, heredadas de Aurum:

1. El rol 'vwap' es un VWAP ROLLING sobre `period` velas, no el VWAP anclado a
   la sesion que muestra TradingView. Las reglas se llaman vwap_above /
   vwap_cross_up por continuidad, pero no son el indicador estandar. Si hace
   falta el anclado a sesion es otro `kind`, no un parche a este.

2. El OBV es una suma acumulada, asi que su valor absoluto depende de donde
   arranca la serie. Las reglas solo comparan diferencias dentro de una ventana
   corta, asi que alcanza con el warmup de la ventana.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from sr_aurum.rules.rule_classes import INDICATOR_CALC_CATALOG, IndicatorRule, RuleCategory


def _calc_volume(df: pd.DataFrame, spec: dict) -> dict[str, pd.Series]:
    """Volume MA, ratio contra la MA, OBV acumulado y VWAP rolling."""
    period = int(spec["period"])

    v_ma = df["volume"].rolling(window=period).mean()
    typical_price = (df["high"] + df["low"] + df["close"]) / 3

    tp_vol = (typical_price * df["volume"]).rolling(period).sum()
    v_sum = df["volume"].rolling(period).sum()
    vwap = tp_vol / v_sum

    obv = (df["volume"] * np.sign(df["close"].diff().fillna(0))).cumsum()

    return {"ma": v_ma, "ratio": df["volume"] / v_ma, "obv": obv, "vwap": vwap}


INDICATOR_CALC_CATALOG["volume"] = _calc_volume


def _pipeline_volume(cfg: dict) -> list[dict]:
    p = cfg["volume_period"]
    base = f"vol_{p}"
    return [
        {
            "kind": "volume",
            "timeframe": cfg["timeframe"],
            "period": p,
            "cols": {
                "ma": f"{base}_ma",
                "ratio": f"{base}_ratio",
                "obv": f"{base}_obv",
                "vwap": f"{base}_vwap",
            },
        }
    ]


def _warmup_volume(cfg: dict) -> int:
    """Volume — rolling window: period + 1."""
    return int(cfg["volume_period"]) + 1


def _warmup_obv_rising(cfg: dict) -> int:
    """OBV rising — rolling base mas la ventana de comparacion del OBV."""
    return int(cfg["volume_period"]) + int(cfg["obv_rising_window"]) + 1


def _eval_obv_rising(df: pd.DataFrame, cfg: dict) -> pd.Series:
    """OBV subiendo respecto a N velas atras: presion compradora sostenida."""
    obv = df[cfg["_cols"]["obv"]]
    return obv > obv.shift(cfg["obv_rising_window"])


obv_rising = IndicatorRule(
    name="obv_rising",
    category=RuleCategory.VOLUME,
    eval_func=_eval_obv_rising,
    pipeline_indicators_func=_pipeline_volume,
    warmup_func=_warmup_obv_rising,
    param_keys=["timeframe", "volume_period", "obv_rising_window"],
)


def _eval_vwap_above(df: pd.DataFrame, cfg: dict) -> pd.Series:
    """Precio sobre el VWAP rolling (estado)."""
    return df["close"] > df[cfg["_cols"]["vwap"]]


vwap_above = IndicatorRule(
    name="vwap_above",
    category=RuleCategory.VOLUME,
    eval_func=_eval_vwap_above,
    pipeline_indicators_func=_pipeline_volume,
    warmup_func=_warmup_volume,
    param_keys=["timeframe", "volume_period"],
)


def _eval_vwap_cross_up(df: pd.DataFrame, cfg: dict) -> pd.Series:
    """Precio cruza por encima del VWAP rolling (evento)."""
    vwap = df[cfg["_cols"]["vwap"]]
    return (df["close"] > vwap) & (df["close"].shift(1) <= vwap.shift(1))


vwap_cross_up = IndicatorRule(
    name="vwap_cross_up",
    category=RuleCategory.VOLUME,
    eval_func=_eval_vwap_cross_up,
    pipeline_indicators_func=_pipeline_volume,
    warmup_func=_warmup_volume,
    param_keys=["timeframe", "volume_period"],
)


def _eval_vwap_cross_down(df: pd.DataFrame, cfg: dict) -> pd.Series:
    """Precio cruza por debajo del VWAP rolling (evento)."""
    vwap = df[cfg["_cols"]["vwap"]]
    return (df["close"] < vwap) & (df["close"].shift(1) >= vwap.shift(1))


vwap_cross_down = IndicatorRule(
    name="vwap_cross_down",
    category=RuleCategory.VOLUME,
    eval_func=_eval_vwap_cross_down,
    pipeline_indicators_func=_pipeline_volume,
    warmup_func=_warmup_volume,
    param_keys=["timeframe", "volume_period"],
)


def _eval_vsa_climax(df: pd.DataFrame, cfg: dict) -> pd.Series:
    """Vela de capitulacion: volumen extremo + mecha inferior larga + cierre bajista."""
    ratio = df[cfg["_cols"]["ratio"]]

    pmin = np.minimum(df["open"], df["close"])
    range_val = df["high"] - df["low"]
    lower_wick = pmin - df["low"]

    high_vol = ratio > cfg["volume_high_ratio"]
    is_climax = lower_wick > (range_val * cfg["vsa_wick_ratio"])
    is_down = df["close"] < df["close"].shift(1)
    return high_vol & is_climax & is_down


vsa_climax = IndicatorRule(
    name="vsa_climax",
    category=RuleCategory.VOLUME,
    eval_func=_eval_vsa_climax,
    pipeline_indicators_func=_pipeline_volume,
    warmup_func=_warmup_volume,
    param_keys=["timeframe", "volume_period", "volume_high_ratio", "vsa_wick_ratio"],
)
