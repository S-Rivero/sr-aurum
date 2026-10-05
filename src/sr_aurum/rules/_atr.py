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
    ATR — Wilder, 1 nivel: period * 18.

    Fijado por tests/test_warmup_sufficiency.py (rtol=1e-4). Medido con el
    store real (paso 17, 10 series, 1h/4h/1d, todos los inicios): el peor
    inicio pide 165 velas con n=14 (~11,8n, PAXGUSDT spot 1h, 2024-04-13).
    Margen minimo 1,5x, multiplicador redondeado para arriba (decision de
    Santi, 2026-10-02): 1,5 x 11,8 = 17,7 -> 18n = 252, deja 1,53x. Era 7n
    hasta el paso 11 y 15n con margen 1,2x
    (docs/research/REFERENCIA_INDICADORES.md).
    """
    return int(cfg["atr_period"]) * 18
