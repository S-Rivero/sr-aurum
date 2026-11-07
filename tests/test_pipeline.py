"""
populate_indicators: calculo y colocacion de columnas de indicadores.

El dispatch kind -> calculo va por INDICATOR_CALC_CATALOG; aca se registran
kinds falsos para probar la maquinaria sin depender de ningun indicador real.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

import sr_aurum.rules  # noqa: F401  -- auto-registro
from sr_aurum.pipeline import populate_indicators
from sr_aurum.rules.rule_classes import INDICATOR_CALC_CATALOG


def _fake_calc_single(df: pd.DataFrame, spec: dict) -> dict[str, pd.Series]:
    return {"value": df["close"] * spec["factor"]}


def _fake_calc_multi(df: pd.DataFrame, spec: dict) -> dict[str, pd.Series]:
    return {"up": df["close"] + 1, "down": df["close"] - 1}


@pytest.fixture(autouse=True)
def _fake_kinds():
    INDICATOR_CALC_CATALOG["_fake_single"] = _fake_calc_single
    INDICATOR_CALC_CATALOG["_fake_multi"] = _fake_calc_multi
    yield
    INDICATOR_CALC_CATALOG.pop("_fake_single", None)
    INDICATOR_CALC_CATALOG.pop("_fake_multi", None)


@pytest.fixture
def dfs():
    n = 50
    idx = pd.date_range("2024-01-01", periods=n, freq="1h")
    return {"1h": pd.DataFrame({"close": np.linspace(100, 150, n)}, index=idx)}


def test_columns_generated(dfs):
    populate_indicators(
        dfs,
        {
            "1h": {
                "_fake_single": [{"factor": 2, "cols": {"value": "single_2"}}],
                "_fake_multi": [{"cols": {"up": "m_up", "down": "m_down"}}],
            }
        },
    )
    df = dfs["1h"]
    assert (df["single_2"] == df["close"] * 2).all()
    assert (df["m_up"] == df["close"] + 1).all()
    assert (df["m_down"] == df["close"] - 1).all()


def test_single_output_honors_requested_rol(dfs):
    """El rol de una salida unica lo elige la regla (ej. ema_fast sobre kind ema)."""
    populate_indicators(dfs, {"1h": {"_fake_single": [{"factor": 3, "cols": {"custom_rol": "col_x"}}]}})
    assert (dfs["1h"]["col_x"] == dfs["1h"]["close"] * 3).all()


def test_existing_columns_not_recomputed(dfs):
    acc = {"1h": {"_fake_single": [{"factor": 2, "cols": {"value": "single_2"}}]}}
    populate_indicators(dfs, acc)
    dfs["1h"]["single_2"] = -1.0  # marca: si recalcula, esto se pisa
    populate_indicators(dfs, acc)
    assert (dfs["1h"]["single_2"] == -1.0).all()


def test_empty_pipeline_is_a_noop(dfs):
    before = dfs["1h"].columns.tolist()
    populate_indicators(dfs, {})
    assert dfs["1h"].columns.tolist() == before


def test_unknown_timeframe_raises(dfs):
    with pytest.raises(KeyError, match="5m"):
        populate_indicators(dfs, {"5m": {"_fake_single": [{"factor": 2, "cols": {"value": "x"}}]}})


def test_unknown_kind_raises(dfs):
    with pytest.raises(KeyError, match="no registrado"):
        populate_indicators(dfs, {"1h": {"_no_such_kind": [{"cols": {"value": "x"}}]}})


def test_missing_rol_in_multi_output_raises(dfs):
    with pytest.raises(KeyError, match="sideways"):
        populate_indicators(dfs, {"1h": {"_fake_multi": [{"cols": {"up": "m_up", "sideways": "m_side"}}]}})
