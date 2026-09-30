"""
ATR (Average True Range).

Todavia no hay reglas de senal basadas en ATR. Los consumidores previstos son
el piso de movimiento del sleeve agresivo (min_expected_move = 10 x round trip)
y el sizing por volatilidad, ambos de fases posteriores. Se expone el calculo
para que esas piezas lo declaren cuando existan.
"""

from __future__ import annotations

import pandas as pd

from sr_aurum.rules._helpers import _apply_ewm, _calculate_true_range
from sr_aurum.rules.rule_classes import INDICATOR_CALC_CATALOG


def _calc_atr(df: pd.DataFrame, spec: dict) -> dict[str, pd.Series]:
    """ATR de Wilder: suavizado del True Range."""
    period = int(spec["period"])
    return {"atr": _apply_ewm(_calculate_true_range(df), period, wilder=True)}


INDICATOR_CALC_CATALOG["atr"] = _calc_atr


def _pipeline_atr(cfg: dict) -> list[dict]:
    p = cfg["atr_period"]
    return [{"kind": "atr", "timeframe": cfg["timeframe"], "period": p, "cols": {"atr": f"atr_{p}"}}]


def _warmup_atr(cfg: dict) -> int:
    """
    ATR — Wilder, 1 nivel: period * 15.

    Fijado por tests/test_warmup_sufficiency.py (rtol=1e-4): el peor inicio
    medido pide ~11n; 15n deja margen. Era 7n (paso 11).
    """
    return int(cfg["atr_period"]) * 15
