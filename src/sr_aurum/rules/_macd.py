"""
MACD + las reglas que lo usan.

Indicador multi-columna: _calc_macd retorna los roles ('line', 'signal', 'hist')
que el pipeline mapea a nombres de columna via el dict 'cols' del spec.
"""

from __future__ import annotations

import pandas as pd

from sr_aurum.rules._helpers import _apply_ewm, cross_above, cross_below
from sr_aurum.rules.rule_classes import INDICATOR_CALC_CATALOG, IndicatorRule, RuleCategory

# ---------------------------------------------------------------------------
# 1. Matematica del indicador
# ---------------------------------------------------------------------------


def _calc_macd(df: pd.DataFrame, spec: dict) -> dict[str, pd.Series]:
    """MACD estandar: EMA(fast) - EMA(slow), senal = EMA(macd, signal)."""
    fast, slow, signal = int(spec["fast"]), int(spec["slow"]), int(spec["signal"])
    macd_line = _apply_ewm(df["close"], fast) - _apply_ewm(df["close"], slow)
    signal_line = _apply_ewm(macd_line, signal)
    return {
        "line": macd_line,
        "signal": signal_line,
        "hist": macd_line - signal_line,
    }


INDICATOR_CALC_CATALOG["macd"] = _calc_macd


# ---------------------------------------------------------------------------
# 2. Pipeline indicators func
# ---------------------------------------------------------------------------


def _pipeline_macd(cfg: dict) -> list[dict]:
    f, s, sig = cfg["macd_fast"], cfg["macd_slow"], cfg["macd_signal"]
    base = f"macd_{f}_{s}_{sig}"
    return [
        {
            "kind": "macd",
            "timeframe": cfg["timeframe"],
            "fast": f,
            "slow": s,
            "signal": sig,
            "cols": {
                "line": f"{base}_line",
                "signal": f"{base}_signal",
                "hist": f"{base}_hist",
            },
        }
    ]


# ---------------------------------------------------------------------------
# 3. Warmup func
#    Dos niveles de EMA estandar encadenados (slow y luego signal). El
#    multiplicador lo fija tests/test_warmup_sufficiency.py. Re-medido con el
#    store real (paso 17, 10 series, 1h/4h/1d, todos los inicios): el peor
#    inicio pide 195 velas con (26 + 9) (~5,6x, XRPUSDT spot 1h, 2025-02-02).
#    Margen minimo 1,5x, multiplicador redondeado para arriba (decision de
#    Santi, 2026-10-02): 1,5 x 5,57 = 8,36 -> 9x = 315, deja 1,62x. Era 4x
#    hasta el paso 11, 6x hasta el 17 y 7x con margen 1,2x
#    (docs/research/REFERENCIA_INDICADORES.md).
# ---------------------------------------------------------------------------


def _warmup_macd(cfg: dict) -> int:
    """MACD — EMA estandar, 2 niveles: (slow + signal) * 9."""
    return (int(cfg["macd_slow"]) + int(cfg["macd_signal"])) * 9


# ---------------------------------------------------------------------------
# 4. Reglas
# ---------------------------------------------------------------------------


def _eval_macd_cross_up(df: pd.DataFrame, cfg: dict) -> pd.Series:
    """MACD cruza por encima de su linea de senal (momentum alcista, evento)."""
    return cross_above(df[cfg["_cols"]["line"]], df[cfg["_cols"]["signal"]])


macd_cross_up = IndicatorRule(
    name="macd_cross_up",
    category=RuleCategory.TREND,
    eval_func=_eval_macd_cross_up,
    pipeline_indicators_func=_pipeline_macd,
    warmup_func=_warmup_macd,
    param_keys=["timeframe", "macd_fast", "macd_slow", "macd_signal"],
)


def _eval_macd_cross_down(df: pd.DataFrame, cfg: dict) -> pd.Series:
    """MACD cruza por debajo de su linea de senal (momentum bajista, evento)."""
    return cross_below(df[cfg["_cols"]["line"]], df[cfg["_cols"]["signal"]])


macd_cross_down = IndicatorRule(
    name="macd_cross_down",
    category=RuleCategory.TREND,
    eval_func=_eval_macd_cross_down,
    pipeline_indicators_func=_pipeline_macd,
    warmup_func=_warmup_macd,
    param_keys=["timeframe", "macd_fast", "macd_slow", "macd_signal"],
)
