"""
Parabolic SAR (Wilder) + las reglas que lo usan.

Indicador multi-columna: roles ('psar', 'trend').
Es el unico calculo del paquete que no esta vectorizado: el SAR es recursivo
vela a vela. Es el hot spot esperable de cualquier sweep que lo incluya.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from sr_aurum.rules.rule_classes import INDICATOR_CALC_CATALOG, IndicatorRule, RuleCategory


def _calc_psar(df: pd.DataFrame, spec: dict) -> dict[str, pd.Series]:
    """
    Parabolic SAR (Wilder). Implementacion por loop de velas.
    Retorna 'psar' (valor del SAR) y 'trend' (+1 alcista, -1 bajista).
    """
    af_start = float(spec["af_start"])
    af_step = float(spec["af_step"])
    af_max = float(spec["af_max"])

    high = df["high"].to_numpy()
    low = df["low"].to_numpy()
    n = len(high)

    psar = np.zeros(n)
    trend = np.zeros(n, dtype=int)
    ep = np.zeros(n)  # Extreme Point
    af = np.zeros(n)  # Acceleration Factor

    if n == 0:
        return {"psar": pd.Series(psar, index=df.index), "trend": pd.Series(trend, index=df.index)}

    # Inicializacion: se asume tendencia alcista en la primera vela.
    trend[0] = 1
    psar[0] = low[0]
    ep[0] = high[0]
    af[0] = af_start

    for i in range(1, n):
        prev_trend = trend[i - 1]
        prev_psar = psar[i - 1]
        prev_ep = ep[i - 1]
        prev_af = af[i - 1]

        if prev_trend == 1:  # tendencia alcista
            new_psar = prev_psar + prev_af * (prev_ep - prev_psar)
            new_psar = min(new_psar, low[i - 1], low[max(0, i - 2)])
            if low[i] < new_psar:  # flip bajista
                trend[i] = -1
                psar[i] = prev_ep
                ep[i] = low[i]
                af[i] = af_start
            else:
                trend[i] = 1
                psar[i] = new_psar
                if high[i] > prev_ep:
                    ep[i] = high[i]
                    af[i] = min(prev_af + af_step, af_max)
                else:
                    ep[i] = prev_ep
                    af[i] = prev_af
        else:  # tendencia bajista
            new_psar = prev_psar + prev_af * (prev_ep - prev_psar)
            new_psar = max(new_psar, high[i - 1], high[max(0, i - 2)])
            if high[i] > new_psar:  # flip alcista
                trend[i] = 1
                psar[i] = prev_ep
                ep[i] = high[i]
                af[i] = af_start
            else:
                trend[i] = -1
                psar[i] = new_psar
                if low[i] < prev_ep:
                    ep[i] = low[i]
                    af[i] = min(prev_af + af_step, af_max)
                else:
                    ep[i] = prev_ep
                    af[i] = prev_af

    return {
        "psar": pd.Series(psar, index=df.index),
        "trend": pd.Series(trend, index=df.index),
    }


INDICATOR_CALC_CATALOG["psar"] = _calc_psar


def _pipeline_psar(cfg: dict) -> list[dict]:
    a, st, m = cfg["psar_af_start"], cfg["psar_af_step"], cfg["psar_af_max"]
    base = f"psar_{a}_{st}_{m}"
    return [
        {
            "kind": "psar",
            "timeframe": cfg["timeframe"],
            "af_start": a,
            "af_step": st,
            "af_max": m,
            "cols": {"psar": base, "trend": f"{base}_trend"},
        }
    ]


def _warmup_psar(cfg: dict) -> int:
    """
    PSAR — heuristica fija de 300 velas.

    El SAR es recursivo desde t0 pero se reinicia en cada flip de tendencia, asi
    que el efecto de la inicializacion desaparece tras unos pocos flips. 300 es
    una heuristica, no un numero derivado: Aurum la fijo sin justificacion
    escrita (su propio boceto decia 30). Pendiente de medir en Fase 1 — ver
    CLAUDE.md.
    """
    return 300


_PSAR_PARAM_KEYS = ["timeframe", "psar_af_start", "psar_af_step", "psar_af_max"]


def _eval_psar_bullish(df: pd.DataFrame, cfg: dict) -> pd.Series:
    """SAR por debajo del precio: tendencia alcista activa (estado)."""
    return df[cfg["_cols"]["trend"]] == 1


psar_bullish = IndicatorRule(
    name="psar_bullish",
    category=RuleCategory.TREND,
    eval_func=_eval_psar_bullish,
    pipeline_indicators_func=_pipeline_psar,
    warmup_func=_warmup_psar,
    param_keys=_PSAR_PARAM_KEYS,
)


def _eval_psar_flip_bullish(df: pd.DataFrame, cfg: dict) -> pd.Series:
    """Flip alcista: el SAR cambia de bajista a alcista en esta vela (evento)."""
    trend = df[cfg["_cols"]["trend"]]
    return (trend == 1) & (trend.shift(1) == -1)


psar_flip_bullish = IndicatorRule(
    name="psar_flip_bullish",
    category=RuleCategory.TREND,
    eval_func=_eval_psar_flip_bullish,
    pipeline_indicators_func=_pipeline_psar,
    warmup_func=_warmup_psar,
    param_keys=_PSAR_PARAM_KEYS,
)


def _eval_psar_flip_bearish(df: pd.DataFrame, cfg: dict) -> pd.Series:
    """Flip bajista: el SAR cambia de alcista a bajista en esta vela (evento)."""
    trend = df[cfg["_cols"]["trend"]]
    return (trend == -1) & (trend.shift(1) == 1)


psar_flip_bearish = IndicatorRule(
    name="psar_flip_bearish",
    category=RuleCategory.TREND,
    eval_func=_eval_psar_flip_bearish,
    pipeline_indicators_func=_pipeline_psar,
    warmup_func=_warmup_psar,
    param_keys=_PSAR_PARAM_KEYS,
)
