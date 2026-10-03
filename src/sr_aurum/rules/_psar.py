"""
Parabolic SAR (Wilder) + las reglas que lo usan.

Indicador multi-columna: roles ('psar', 'trend').
Es el unico calculo del paquete que no esta vectorizado: el SAR es recursivo
vela a vela. Es el hot spot esperable de cualquier sweep que lo incluya.
"""

from __future__ import annotations

import math
from fractions import Fraction

import numpy as np
import pandas as pd

from sr_aurum.rules.rule_classes import INDICATOR_CALC_CATALOG, IndicatorRule, RuleCategory


def _calc_psar(df: pd.DataFrame, spec: dict) -> dict[str, pd.Series]:
    """
    Parabolic SAR (Wilder). Implementacion por loop de velas.
    Retorna 'psar' (valor del SAR) y 'trend' (+1 alcista, -1 bajista).

    Coincide con TA-Lib (`SAREXT`/`SAR`) desde el primer flip (D1, paso 15):

    - El flip se dispara cuando el precio TOCA el SAR (`low <= sar` en
      tendencia alcista, `high >= sar` en bajista), no solo cuando lo cruza.
      Pasa en datos reales: el SAR acotado vale exactamente un minimo o maximo
      previo, y la vela siguiente puede repetirlo.
    - En la vela del flip, el SAR nuevo (el `ep` de la racha que termina) se
      acota con los extremos de esa vela y la anterior: al pasar a corto,
      `max(ep, high[i-1], high[i])`; al pasar a largo, `min(ep, low[i-1], low[i])`.
      Usa solo las velas i-1 e i: es causal.

    La inicializacion (alcista en la primera vela) NO es la de TA-Lib, que
    decide la direccion con las dos primeras velas. No importa despues del
    primer flip (criterio de D1), asi que no se cambio.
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
            if low[i] <= new_psar:  # flip bajista: el minimo toca o cruza el SAR
                trend[i] = -1
                psar[i] = max(prev_ep, high[i - 1], high[i])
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
            if high[i] >= new_psar:  # flip alcista: el maximo toca o cruza el SAR
                trend[i] = 1
                psar[i] = min(prev_ep, low[i - 1], low[i])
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


# Medido con el store real (paso 17): docs/research/REFERENCIA_INDICADORES.md,
# seccion "Warmup medido con el store real (paso 17)". Peor caso de convergencia
# sobre todos los inicios de 10 series spot/perp en 1h, 4h y 1d: 275 velas,
# ETHUSDT perp 1h, inicio 2022-06-14 01:00. Margen 1,5x (decision de Santi,
# 2026-10-02), redondeado para arriba. Era 2 x 153 = 306 (paso 15, medido sobre
# las 2.000 velas de BTCUSDT-1h-reference.csv) y ceil(1,2 x 275) = 330 (paso 17,
# margen 1,2x).
_PSAR_MEASURED_CONVERGENCE = 275
_PSAR_WARMUP_MARGIN = Fraction(3, 2)


def _warmup_psar(cfg: dict) -> int:
    """
    PSAR — ceil(1,5 x 275) = 413 velas, medido (docs/research/REFERENCIA_INDICADORES.md).

    El SAR es recursivo desde t0: una serie cargada desde `s` arranca con un
    estado inventado (alcista, SAR = low[s]) y tiene que reengancharse con la
    serie completa. Un flip no alcanza: en el flip el SAR nuevo es el extremo
    de la racha que termina, y si esa racha empezo antes de `s` el extremo
    puede diferir, y con el SAR distinto el flip siguiente puede caer en otra
    vela. Lo que se midio es lo que importa: para cada inicio `s`, cuantas
    velas tarda `calc(data[s:])` en coincidir exactamente con `calc(data)`.

    Con el store real (paso 17; BTC, ETH, SOL, XRP spot y perp, PAXG spot,
    DOGE perp; 1h, 4h y 1d; todos los inicios): maximo 275 en 1h (ETHUSDT
    perp, 2022-06-14), 251 en 4h, 157 en 1d. El tramo de 2.000 velas del paso
    15 daba 153 y quedaba corto en 1h. 413 deja 1,5x sobre 1h y 2,6x sobre 1d.

    Medido con los parametros canonicos (0.02, 0.02, 0.2). Con aceleraciones
    lentas (0.01, 0.01, 0.1) la convergencia llega a 605 velas en 1h (SOLUSDT
    spot), 419 en 4h y 348 en 1d: 413 NO alcanza en 1h ni en 4h. El warmup no
    escala con `af`; es una limitacion documentada, no cubierta.
    """
    return math.ceil(_PSAR_WARMUP_MARGIN * _PSAR_MEASURED_CONVERGENCE)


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
