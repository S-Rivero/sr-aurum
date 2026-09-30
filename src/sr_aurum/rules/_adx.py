"""
ADX (Average Directional Index) + las reglas que lo usan.

Indicador multi-columna: roles ('adx', 'di_plus', 'di_minus').
"""

from __future__ import annotations

import pandas as pd

from sr_aurum.rules._helpers import _apply_ewm, _calculate_true_range, is_above
from sr_aurum.rules.rule_classes import INDICATOR_CALC_CATALOG, IndicatorRule, RuleCategory


def _calc_adx(df: pd.DataFrame, spec: dict) -> dict[str, pd.Series]:
    """ADX de Wilder con DI+ y DI-."""
    period = int(spec["period"])
    high, low = df["high"], df["low"]

    dm_plus = (high - high.shift(1)).clip(lower=0)
    dm_minus = (low.shift(1) - low).clip(lower=0)

    # Solo cuenta el movimiento direccional dominante de cada vela.
    # OJO: el orden importa — la segunda linea lee el dm_plus ya modificado.
    # En un empate exacto (dm_plus == dm_minus) Wilder anula los dos; aca
    # sobrevive dm_plus. Se mantiene el comportamiento de Aurum a proposito
    # (el fixture de paridad lo congela); revisar contra referencia externa
    # en Fase 1 — ver CLAUDE.md.
    dm_plus[dm_plus < dm_minus] = 0
    dm_minus[dm_minus <= dm_plus] = 0

    atr = _apply_ewm(_calculate_true_range(df), period, wilder=True)

    di_plus = 100 * _apply_ewm(dm_plus, period, wilder=True) / atr
    di_minus = 100 * _apply_ewm(dm_minus, period, wilder=True) / atr

    dx = 100 * (di_plus - di_minus).abs() / (di_plus + di_minus)
    adx = _apply_ewm(dx, period, wilder=True)

    return {"adx": adx, "di_plus": di_plus, "di_minus": di_minus}


INDICATOR_CALC_CATALOG["adx"] = _calc_adx


def _pipeline_adx(cfg: dict) -> list[dict]:
    p = cfg["adx_period"]
    return [
        {
            "kind": "adx",
            "timeframe": cfg["timeframe"],
            "period": p,
            "cols": {"adx": f"adx_{p}", "di_plus": f"di_plus_{p}", "di_minus": f"di_minus_{p}"},
        }
    ]


def _warmup_adx(cfg: dict) -> int:
    """
    ADX — Wilder, 2 niveles encadenados (DI y luego ADX): period * 20.

    Fijado por tests/test_warmup_sufficiency.py (rtol=1e-4): el peor inicio
    medido (BTCUSDT 1h real) pide ~16n; 20n deja margen. Era 14n (paso 11).
    """
    return int(cfg["adx_period"]) * 20


def _eval_adx_strong_trend(df: pd.DataFrame, cfg: dict) -> pd.Series:
    """ADX por encima del umbral -> tendencia fuerte confirmada (estado)."""
    return is_above(df[cfg["_cols"]["adx"]], cfg["adx_trend_threshold"])


adx_strong_trend = IndicatorRule(
    name="adx_strong_trend",
    category=RuleCategory.TREND,
    eval_func=_eval_adx_strong_trend,
    pipeline_indicators_func=_pipeline_adx,
    warmup_func=_warmup_adx,
    param_keys=["timeframe", "adx_period", "adx_trend_threshold"],
)
