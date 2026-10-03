"""
ADX (Average Directional Index) + las reglas que lo usan.

Indicador multi-columna: roles ('adx', 'di_plus', 'di_minus').
"""

from __future__ import annotations

import pandas as pd

from sr_aurum.rules._helpers import _apply_ewm, _apply_wilder_sum, _calculate_true_range, is_above
from sr_aurum.rules.rule_classes import INDICATOR_CALC_CATALOG, IndicatorRule, RuleCategory


def _calc_adx(df: pd.DataFrame, spec: dict) -> dict[str, pd.Series]:
    """
    ADX de Wilder con DI+ y DI-, con las convenciones de TA-Lib (ADX, PLUS_DI, MINUS_DI).

    - DM: `up = high - high_prev`, `down = low_prev - low`. Cuenta solo el
      movimiento dominante y positivo: DM+ = up si up > down y up > 0; DM- =
      down si down > up y down > 0. En un empate exacto (up == down) los dos
      son 0. Las dos mascaras se calculan sobre los movimientos crudos, asi
      que no hay dependencia del orden.
    - DM y TR se suavizan con Wilder sembrado por la SUMA de las primeras
      `period - 1` velas (`_apply_wilder_sum`); DI = 100 * DM_s / TR_s,
      primer valor en la vela `period`.
    - ADX: Wilder sobre DX sembrado con la media de los primeros `period` DX
      (`_apply_ewm`), primer valor en la vela `2 * period - 1`.
    - Velas planas: con TR suavizado 0, DI = 0 (no 0/0); con DI+ + DI- = 0,
      DX = 0. Es lo que devuelve TA-Lib 0.8.1, y un NaN ahi correria la siembra
      del ADX (tests/test_indicator_reference.py, test_adx_flat_*). Solo el
      cero exacto: TA-Lib no usa un epsilon (un TR que decae sin llegar a 0
      sigue dando el cociente).
    """
    period = int(spec["period"])
    high, low = df["high"], df["low"]

    up = high - high.shift(1)
    down = low.shift(1) - low
    # NaN en la primera vela (sin vela previa), como el TR.
    dm_plus = up.where((up > down) & (up > 0), 0.0).where(up.notna())
    dm_minus = down.where((down > up) & (down > 0), 0.0).where(down.notna())

    tr_s = _apply_wilder_sum(_calculate_true_range(df), period)

    # `where(x != 0, 0.0)` reemplaza solo el cero exacto; un NaN (antes de la
    # siembra) da True en `!= 0` y queda NaN.
    di_plus = (100 * _apply_wilder_sum(dm_plus, period) / tr_s).where(tr_s != 0, 0.0)
    di_minus = (100 * _apply_wilder_sum(dm_minus, period) / tr_s).where(tr_s != 0, 0.0)

    di_sum = di_plus + di_minus
    dx = (100 * (di_plus - di_minus).abs() / di_sum).where(di_sum != 0, 0.0)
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
    ADX — Wilder, 2 niveles encadenados (DI y luego ADX): period * 23.

    Fijado por tests/test_warmup_sufficiency.py (rtol=1e-4). Medido con el
    store real (paso 17, 10 series, 1h/4h/1d, todos los inicios): el peor
    inicio pide 210 velas con n=14 (15n, PAXGUSDT spot 1h, 2025-10-17).
    Margen minimo 1,5x, multiplicador redondeado para arriba (decision de
    Santi, 2026-10-02): 1,5 x 15 = 22,5 -> 23n = 322, deja 1,53x. Era 14n
    hasta el paso 11 y 20n con margen 1,2x
    (docs/research/REFERENCIA_INDICADORES.md).
    """
    return int(cfg["adx_period"]) * 23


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
