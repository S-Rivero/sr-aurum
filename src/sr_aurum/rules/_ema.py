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
#    y cargar solo el warmup): hacen falta ~3,4n en el peor inicio medido
#    (OHLCV sintetico y BTCUSDT 1h real); 5n deja margen. Era 4n (paso 11).
# ---------------------------------------------------------------------------


def _warmup_ema_single(cfg: dict) -> int:
    """EMA — 1 nivel, multiplicador 5."""
    return int(cfg["ema_period"]) * 5


def _warmup_ema_pair(cfg: dict) -> int:
    """Par de EMAs — domina el periodo mas largo, multiplicador 5."""
    return max(int(cfg["ema_fast"]), int(cfg["ema_slow"])) * 5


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
