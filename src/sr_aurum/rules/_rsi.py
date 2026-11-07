"""
RSI de Wilder + las reglas que lo usan.

Estructura de un plugin de indicador
------------------------------------
1. _calc_*     : matematica del indicador sobre un DataFrame (pura).
2. _pipeline_* : declara que calcular y con que params (lo consume el pipeline).
3. _warmup_*   : velas de calentamiento necesarias.
4. Reglas      : cada una junta su _eval_* con una instancia de IndicatorRule
                 que se auto-registra en RULES_SINGLETONS.

NO PORTADO: `rsi_bullish_divergence` de Aurum tenia look-ahead real
(`rolling(2*window+1, center=True)` leia 5 velas al futuro). Si se quiere la
divergencia hay que escribirla causal, con el pivote confirmado `window` velas
despues. Ver CLAUDE.md.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from sr_aurum.rules._helpers import _apply_ewm, is_above, is_below, turn_down, turn_up
from sr_aurum.rules.rule_classes import INDICATOR_CALC_CATALOG, IndicatorRule, RuleCategory

# ---------------------------------------------------------------------------
# 1. Matematica del indicador
# ---------------------------------------------------------------------------


def _calc_rsi(df: pd.DataFrame, spec: dict) -> dict[str, pd.Series]:
    """RSI de Wilder sobre la columna 'close'."""
    period = int(spec["period"])
    delta = df["close"].diff()
    gain = delta.clip(lower=0)
    loss = -delta.clip(upper=0)

    avg_gain = _apply_ewm(gain, period, wilder=True).to_numpy()
    avg_loss = _apply_ewm(loss, period, wilder=True).to_numpy()

    rsi = np.full(len(df), np.nan)

    # 1. Caso normal: hay perdidas en el periodo (evita division por cero).
    mask_normal = avg_loss > 0
    rs = avg_gain[mask_normal] / avg_loss[mask_normal]
    rsi[mask_normal] = 100.0 - (100.0 / (1.0 + rs))

    # 2. Subida pura (avg_loss == 0 y hubo ganancias): RSI es exactamente 100.
    mask_only_gains = (avg_loss == 0) & (avg_gain > 0)
    rsi[mask_only_gains] = 100.0

    # 3. Serie plana (avg_gain y avg_loss en 0): queda NaN a proposito.

    return {"rsi": pd.Series(rsi, index=df.index)}


INDICATOR_CALC_CATALOG["rsi"] = _calc_rsi


# ---------------------------------------------------------------------------
# 2. Pipeline indicators func
# ---------------------------------------------------------------------------


def _pipeline_rsi(cfg: dict) -> list[dict]:
    return [
        {
            "kind": "rsi",
            "timeframe": cfg["timeframe"],
            "period": cfg["rsi_period"],
            "cols": {"rsi": f"rsi_{cfg['rsi_period']}"},
        }
    ]


# ---------------------------------------------------------------------------
# 3. Warmup func
#    Wilder (alpha = 1/n): residuo ~ e^(-k/n). Con 7n (e^-7 ~ 0.09%) el RSI
#    difiere hasta 1e-2 relativo segun donde arranque la carga. El
#    multiplicador lo fija tests/test_warmup_sufficiency.py (rtol=1e-4). Medido
#    con el store real (paso 17, 10 series, 1h/4h/1d, todos los inicios): el
#    peor inicio pide 171 velas con n=14 (~12,2n, BTCUSDT spot 4h, 2019-10-25).
#    Margen minimo 1,5x, multiplicador redondeado para arriba (decision de
#    Santi, 2026-10-02): 1,5 x 12,2 = 18,3 -> 19n = 266, deja 1,56x. Era 7n
#    hasta el paso 11 y 15n con margen 1,2x
#    (docs/research/REFERENCIA_INDICADORES.md).
# ---------------------------------------------------------------------------


def _warmup_rsi(cfg: dict) -> int:
    """RSI — Wilder, 1 nivel: period * 19."""
    return int(cfg["rsi_period"]) * 19


# ---------------------------------------------------------------------------
# 4. Reglas
# ---------------------------------------------------------------------------


def _eval_rsi_oversold(df: pd.DataFrame, cfg: dict) -> pd.Series:
    """RSI por debajo del umbral de sobreventa (estado)."""
    return is_below(df[cfg["_cols"]["rsi"]], cfg["rsi_os"])


rsi_oversold = IndicatorRule(
    name="rsi_oversold",
    category=RuleCategory.OSCILLATOR,
    eval_func=_eval_rsi_oversold,
    pipeline_indicators_func=_pipeline_rsi,
    warmup_func=_warmup_rsi,
    param_keys=["timeframe", "rsi_period", "rsi_os"],
)


def _eval_rsi_overbought(df: pd.DataFrame, cfg: dict) -> pd.Series:
    """RSI por encima del umbral de sobrecompra (estado)."""
    return is_above(df[cfg["_cols"]["rsi"]], cfg["rsi_ob"])


rsi_overbought = IndicatorRule(
    name="rsi_overbought",
    category=RuleCategory.OSCILLATOR,
    eval_func=_eval_rsi_overbought,
    pipeline_indicators_func=_pipeline_rsi,
    warmup_func=_warmup_rsi,
    param_keys=["timeframe", "rsi_period", "rsi_ob"],
)


def _eval_rsi_oversold_reversal(df: pd.DataFrame, cfg: dict) -> pd.Series:
    """RSI en sobreventa y empezando a girar al alza (reversion)."""
    return turn_up(df[cfg["_cols"]["rsi"]], cfg["rsi_os"])


rsi_oversold_reversal = IndicatorRule(
    name="rsi_oversold_reversal",
    category=RuleCategory.OSCILLATOR,
    eval_func=_eval_rsi_oversold_reversal,
    pipeline_indicators_func=_pipeline_rsi,
    warmup_func=_warmup_rsi,
    param_keys=["timeframe", "rsi_period", "rsi_os"],
)


def _eval_rsi_overbought_reversal(df: pd.DataFrame, cfg: dict) -> pd.Series:
    """RSI en sobrecompra y girando a la baja (reversion bajista)."""
    return turn_down(df[cfg["_cols"]["rsi"]], cfg["rsi_ob"])


rsi_overbought_reversal = IndicatorRule(
    name="rsi_overbought_reversal",
    category=RuleCategory.OSCILLATOR,
    eval_func=_eval_rsi_overbought_reversal,
    pipeline_indicators_func=_pipeline_rsi,
    warmup_func=_warmup_rsi,
    param_keys=["timeframe", "rsi_period", "rsi_ob"],
)
