"""
Bandas de Bollinger + las reglas que las usan.

Indicador multi-columna: roles ('upper', 'middle', 'lower', 'width', 'pctb').
"""

from __future__ import annotations

import pandas as pd

from sr_aurum.rules._helpers import is_above, is_below
from sr_aurum.rules.rule_classes import INDICATOR_CALC_CATALOG, IndicatorRule, RuleCategory

# ---------------------------------------------------------------------------
# 1. Matematica del indicador
# ---------------------------------------------------------------------------


def _calc_bb(df: pd.DataFrame, spec: dict) -> dict[str, pd.Series]:
    """Bandas de Bollinger: SMA +/- std_dev desviaciones estandar."""
    period = int(spec["period"])
    std_dev = float(spec["std"])

    middle = df["close"].rolling(window=period).mean()
    # Desviacion POBLACIONAL (ddof=0), como TA-Lib y TradingView (F1.10, D1).
    # El default de pandas es la muestral (ddof=1): no volver al default.
    # Guard: test_bb_uses_population_std.
    std = df["close"].rolling(window=period).std(ddof=0)

    upper = middle + (std * std_dev)
    lower = middle - (std * std_dev)

    # NOTA: sobre una ventana perfectamente plana std == 0, entonces
    # upper == lower y 'width'/'pctb' dan 0/0 -> NaN, o x/0 -> inf.
    # Se deja asi a proposito: las reglas comparan con umbrales y NaN/inf
    # propagan a False. Un guard silencioso escondería la ventana degenerada.
    return {
        "upper": upper,
        "middle": middle,
        "lower": lower,
        "width": (upper - lower) / middle,
        "pctb": (df["close"] - lower) / (upper - lower),
    }


INDICATOR_CALC_CATALOG["bb"] = _calc_bb


# ---------------------------------------------------------------------------
# 2. Pipeline indicators func
# ---------------------------------------------------------------------------


def _pipeline_bb(cfg: dict) -> list[dict]:
    p, std = cfg["bb_period"], cfg["bb_std"]
    base = f"bb_{p}_{std}"
    return [
        {
            "kind": "bb",
            "timeframe": cfg["timeframe"],
            "period": p,
            "std": std,
            "cols": {
                "upper": f"{base}_upper",
                "middle": f"{base}_middle",
                "lower": f"{base}_lower",
                "width": f"{base}_width",
                "pctb": f"{base}_pctb",
            },
        }
    ]


# ---------------------------------------------------------------------------
# 3. Warmup funcs — rolling pura: period + 1. El squeeze suma su ventana.
# ---------------------------------------------------------------------------


def _warmup_bb(cfg: dict) -> int:
    """BB — rolling window: period + 1."""
    return int(cfg["bb_period"]) + 1


def _warmup_bb_squeeze(cfg: dict) -> int:
    """BB squeeze — rolling de width sobre rolling de precio: period + window + 1."""
    return int(cfg["bb_period"]) + int(cfg["bb_squeeze_window"]) + 1


# ---------------------------------------------------------------------------
# 4. Reglas
# ---------------------------------------------------------------------------


def _eval_bb_lower(df: pd.DataFrame, cfg: dict) -> pd.Series:
    """Precio cae por debajo de la banda inferior (estado)."""
    return df["close"] < df[cfg["_cols"]["lower"]]


bb_lower = IndicatorRule(
    name="bb_lower",
    category=RuleCategory.VOLATILITY,
    eval_func=_eval_bb_lower,
    pipeline_indicators_func=_pipeline_bb,
    warmup_func=_warmup_bb,
    param_keys=["timeframe", "bb_period", "bb_std"],
)


def _eval_bb_upper(df: pd.DataFrame, cfg: dict) -> pd.Series:
    """Precio alcanza o supera la banda superior (estado)."""
    return df["close"] >= df[cfg["_cols"]["upper"]]


bb_upper = IndicatorRule(
    name="bb_upper",
    category=RuleCategory.VOLATILITY,
    eval_func=_eval_bb_upper,
    pipeline_indicators_func=_pipeline_bb,
    warmup_func=_warmup_bb,
    param_keys=["timeframe", "bb_period", "bb_std"],
)


def _eval_bb_squeeze(df: pd.DataFrame, cfg: dict) -> pd.Series:
    """
    Squeeze: la anchura de banda cae por debajo de su propio minimo de los
    ultimos N periodos. Compresion de volatilidad (breakout inminente).
    """
    width = df[cfg["_cols"]["width"]]
    width_min = width.rolling(cfg["bb_squeeze_window"]).min().shift(1)
    return width < width_min


bb_squeeze = IndicatorRule(
    name="bb_squeeze",
    category=RuleCategory.VOLATILITY,
    eval_func=_eval_bb_squeeze,
    pipeline_indicators_func=_pipeline_bb,
    warmup_func=_warmup_bb_squeeze,
    param_keys=["timeframe", "bb_period", "bb_std", "bb_squeeze_window"],
)


def _eval_bb_pctb_oversold(df: pd.DataFrame, cfg: dict) -> pd.Series:
    """%B < 0: precio por debajo de la banda inferior (mas extremo que bb_lower)."""
    return is_below(df[cfg["_cols"]["pctb"]], 0)


bb_pctb_oversold = IndicatorRule(
    name="bb_pctb_oversold",
    category=RuleCategory.VOLATILITY,
    eval_func=_eval_bb_pctb_oversold,
    pipeline_indicators_func=_pipeline_bb,
    warmup_func=_warmup_bb,
    param_keys=["timeframe", "bb_period", "bb_std"],
)


def _eval_bb_pctb_overbought(df: pd.DataFrame, cfg: dict) -> pd.Series:
    """%B > 1: precio por encima de la banda superior (mas extremo que bb_upper)."""
    return is_above(df[cfg["_cols"]["pctb"]], 1)


bb_pctb_overbought = IndicatorRule(
    name="bb_pctb_overbought",
    category=RuleCategory.VOLATILITY,
    eval_func=_eval_bb_pctb_overbought,
    pipeline_indicators_func=_pipeline_bb,
    warmup_func=_warmup_bb,
    param_keys=["timeframe", "bb_period", "bb_std"],
)
