"""
Media movil simple (SMA) + las reglas que la usan.

Indicador de un solo rol: 'sma'. Cuatro reglas, dos de estado (`sma_above`,
`sma_below`) y dos de evento (`sma_cross_up`, `sma_cross_down`), cada una con su
espejo. Entran para los filtros de tendencia y la regla trivial del
exploratorio (docs/research/EXPLORATORIO_DISENO.md, A5).
"""

from __future__ import annotations

import pandas as pd

from sr_aurum.rules._helpers import cross_above, cross_below
from sr_aurum.rules.rule_classes import INDICATOR_CALC_CATALOG, IndicatorRule, RuleCategory

# ---------------------------------------------------------------------------
# 1. Matematica del indicador
# ---------------------------------------------------------------------------


def _calc_sma(df: pd.DataFrame, spec: dict) -> dict[str, pd.Series]:
    """SMA del cierre sobre `period` velas. NaN hasta que la ventana se llena."""
    return {"sma": df["close"].rolling(window=int(spec["period"])).mean()}


INDICATOR_CALC_CATALOG["sma"] = _calc_sma


# ---------------------------------------------------------------------------
# 2. Pipeline indicators func
# ---------------------------------------------------------------------------


def _pipeline_sma(cfg: dict) -> list[dict]:
    p = cfg["sma_period"]
    return [{"kind": "sma", "timeframe": cfg["timeframe"], "period": p, "cols": {"sma": f"sma_{p}"}}]


# ---------------------------------------------------------------------------
# 3. Warmup func — rolling pura: period + 1 (no recuerda nada anterior a la
#    ventana; la vela de mas deja un valor previo para los cruces).
# ---------------------------------------------------------------------------


def _warmup_sma(cfg: dict) -> int:
    """SMA — rolling window: period + 1."""
    return int(cfg["sma_period"]) + 1


# ---------------------------------------------------------------------------
# 4. Reglas
#    Igualdad: los estados son estrictos (cierre == media no es ni arriba ni
#    abajo), como `ema_trend`. Los cruces usan `cross_above`/`cross_below`:
#    el cierre estaba en la media o del otro lado y pasa al lado de la regla.
#    Con la media en NaN (warmup) toda comparacion da falso.
# ---------------------------------------------------------------------------


def _eval_sma_above(df: pd.DataFrame, cfg: dict) -> pd.Series:
    """Cierre por encima de la SMA (estado)."""
    return df["close"] > df[cfg["_cols"]["sma"]]


sma_above = IndicatorRule(
    name="sma_above",
    category=RuleCategory.TREND,
    eval_func=_eval_sma_above,
    pipeline_indicators_func=_pipeline_sma,
    warmup_func=_warmup_sma,
    param_keys=["timeframe", "sma_period"],
)


def _eval_sma_below(df: pd.DataFrame, cfg: dict) -> pd.Series:
    """Cierre por debajo de la SMA (estado)."""
    return df["close"] < df[cfg["_cols"]["sma"]]


sma_below = IndicatorRule(
    name="sma_below",
    category=RuleCategory.TREND,
    eval_func=_eval_sma_below,
    pipeline_indicators_func=_pipeline_sma,
    warmup_func=_warmup_sma,
    param_keys=["timeframe", "sma_period"],
)


def _eval_sma_cross_up(df: pd.DataFrame, cfg: dict) -> pd.Series:
    """El cierre cruza la SMA hacia arriba (evento)."""
    return cross_above(df["close"], df[cfg["_cols"]["sma"]])


sma_cross_up = IndicatorRule(
    name="sma_cross_up",
    category=RuleCategory.TREND,
    eval_func=_eval_sma_cross_up,
    pipeline_indicators_func=_pipeline_sma,
    warmup_func=_warmup_sma,
    param_keys=["timeframe", "sma_period"],
)


def _eval_sma_cross_down(df: pd.DataFrame, cfg: dict) -> pd.Series:
    """El cierre cruza la SMA hacia abajo (evento)."""
    return cross_below(df["close"], df[cfg["_cols"]["sma"]])


sma_cross_down = IndicatorRule(
    name="sma_cross_down",
    category=RuleCategory.TREND,
    eval_func=_eval_sma_cross_down,
    pipeline_indicators_func=_pipeline_sma,
    warmup_func=_warmup_sma,
    param_keys=["timeframe", "sma_period"],
)
