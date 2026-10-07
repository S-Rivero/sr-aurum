"""EMA + las reglas que la usan."""

from __future__ import annotations

import pandas as pd

from sr_aurum.rules._helpers import _apply_ewm, cross_above, cross_below
from sr_aurum.rules.rule_classes import INDICATOR_CALC_CATALOG, IndicatorRule, RuleCategory

# ---------------------------------------------------------------------------
# 1. Matematica del indicador
# ---------------------------------------------------------------------------


def _calc_ema(df: pd.DataFrame, spec: dict) -> dict[str, pd.Series]:
    """EMA estandar sobre la columna 'close'."""
    return {"ema": _apply_ewm(df["close"], int(spec["period"]))}


INDICATOR_CALC_CATALOG["ema"] = _calc_ema


# ---------------------------------------------------------------------------
# 2. Pipeline indicators funcs
# ---------------------------------------------------------------------------


def _pipeline_ema_single(cfg: dict) -> list[dict]:
    p = cfg["ema_period"]
    return [{"kind": "ema", "timeframe": cfg["timeframe"], "period": p, "cols": {"ema": f"ema_{p}"}}]


def _pipeline_ema_pair(cfg: dict) -> list[dict]:
    f, s = cfg["ema_fast"], cfg["ema_slow"]
    return [
        {"kind": "ema", "timeframe": cfg["timeframe"], "period": f, "cols": {"ema_fast": f"ema_{f}"}},
        {"kind": "ema", "timeframe": cfg["timeframe"], "period": s, "cols": {"ema_slow": f"ema_{s}"}},
    ]


# ---------------------------------------------------------------------------
# 3. Warmup funcs
#    EMA estandar: residuo ~ (1 - 2/(n+1))^k. El multiplicador lo fija
#    tests/test_warmup_sufficiency.py (rtol=1e-4 entre cargar desde el principio
#    y cargar solo el warmup). Re-medido con el store real (paso 17, 10 series,
#    1h/4h/1d, todos los inicios): el peor inicio pide 100 velas con n=21
#    (~4,8n, SOLUSDT perp 4h, 2022-11-06). Margen minimo 1,5x sobre ese peor
#    caso, multiplicador redondeado para arriba (decision de Santi, 2026-10-02):
#    1,5 x 4,76 = 7,14 -> 8n = 168, deja 1,68x. Era 4n hasta el paso 11, 5n
#    hasta el 17 y 6n con margen 1,2x (docs/research/REFERENCIA_INDICADORES.md).
# ---------------------------------------------------------------------------


def _warmup_ema_single(cfg: dict) -> int:
    """EMA — 1 nivel, multiplicador 8."""
    return int(cfg["ema_period"]) * 8


def _warmup_ema_pair(cfg: dict) -> int:
    """Par de EMAs — domina el periodo mas largo, multiplicador 8."""
    return max(int(cfg["ema_fast"]), int(cfg["ema_slow"])) * 8


# ---------------------------------------------------------------------------
# 4. Reglas
# ---------------------------------------------------------------------------


def _eval_ema_trend(df: pd.DataFrame, cfg: dict) -> pd.Series:
    """Precio sobre la EMA larga -> contexto de tendencia alcista (estado)."""
    return df["close"] > df[cfg["_cols"]["ema"]]


ema_trend = IndicatorRule(
    name="ema_trend",
    category=RuleCategory.TREND,
    eval_func=_eval_ema_trend,
    pipeline_indicators_func=_pipeline_ema_single,
    warmup_func=_warmup_ema_single,
    param_keys=["timeframe", "ema_period"],
)


def _eval_ema_trend_down(df: pd.DataFrame, cfg: dict) -> pd.Series:
    """Precio bajo la EMA larga -> contexto de tendencia bajista (estado). Espejo de `ema_trend`."""
    return df["close"] < df[cfg["_cols"]["ema"]]


ema_trend_down = IndicatorRule(
    name="ema_trend_down",
    category=RuleCategory.TREND,
    eval_func=_eval_ema_trend_down,
    pipeline_indicators_func=_pipeline_ema_single,
    warmup_func=_warmup_ema_single,
    param_keys=["timeframe", "ema_period"],
)


def _eval_ema_cross_up(df: pd.DataFrame, cfg: dict) -> pd.Series:
    """Golden cross: EMA rapida cruza por encima de la lenta (evento)."""
    return cross_above(df[cfg["_cols"]["ema_fast"]], df[cfg["_cols"]["ema_slow"]])


ema_cross_up = IndicatorRule(
    name="ema_cross_up",
    category=RuleCategory.TREND,
    eval_func=_eval_ema_cross_up,
    pipeline_indicators_func=_pipeline_ema_pair,
    warmup_func=_warmup_ema_pair,
    param_keys=["timeframe", "ema_fast", "ema_slow"],
)


def _eval_ema_cross_down(df: pd.DataFrame, cfg: dict) -> pd.Series:
    """Death cross: EMA rapida cruza por debajo de la lenta (evento)."""
    return cross_below(df[cfg["_cols"]["ema_fast"]], df[cfg["_cols"]["ema_slow"]])


ema_cross_down = IndicatorRule(
    name="ema_cross_down",
    category=RuleCategory.TREND,
    eval_func=_eval_ema_cross_down,
    pipeline_indicators_func=_pipeline_ema_pair,
    warmup_func=_warmup_ema_pair,
    param_keys=["timeframe", "ema_fast", "ema_slow"],
)
