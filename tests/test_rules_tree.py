"""
Arbol de reglas: resolucion, evaluacion, alineacion multi-timeframe y validacion.
"""

from __future__ import annotations

import copy

import numpy as np
import pandas as pd
import pytest

import sr_aurum.rules  # noqa: F401  -- auto-registro
from sr_aurum.pipeline.indicators import populate_indicators
from sr_aurum.rules.rule_classes import (
    INDICATOR_CALC_CATALOG,
    RULES_SINGLETONS,
    IndicatorRule,
    RuleCategory,
    _align_to_base,
    evaluate_tree,
)

from .conftest import params_for

# ---------------------------------------------------------------------------
# Reglas de test: leen una columna booleana pre-cargada, sin matematica de por
# medio. Permiten testear la maquinaria del arbol sin depender de indicadores.
# ---------------------------------------------------------------------------


def flag_rule(name: str) -> IndicatorRule:
    if name in RULES_SINGLETONS:
        return RULES_SINGLETONS[name]
    col = f"flag_{name}"
    return IndicatorRule(
        name=name,
        category=RuleCategory.TREND,
        eval_func=lambda df, cfg: df[cfg["_cols"]["flag"]],
        pipeline_indicators_func=lambda cfg, c=col: [
            {"kind": "noop", "timeframe": cfg["timeframe"], "cols": {"flag": c}}
        ],
        warmup_func=lambda cfg: 1,
        param_keys=["timeframe"],
    )


def prepare(tree: dict) -> tuple:
    pipeline_acc, warmup_acc, seen = {}, {}, set()
    return RULES_SINGLETONS[tree["rule"]].prepare_rule_cache(tree, pipeline_acc, warmup_acc, seen)


# ---------------------------------------------------------------------------
# 1. Alineacion multi-timeframe
# ---------------------------------------------------------------------------


def test_mtf_alignment_no_lookahead():
    """Una senal en la vela 4h de las 00:00 recien es visible desde las 04:00."""
    flag_rule("_t_base")
    flag_rule("_t_high")

    idx_1h = pd.date_range("2024-01-01 00:00", periods=8, freq="1h")
    idx_4h = pd.date_range("2024-01-01 00:00", periods=2, freq="4h")
    dfs = {
        "1h": pd.DataFrame({"flag__t_base": [True] * 8}, index=idx_1h),
        "4h": pd.DataFrame({"flag__t_high": [True, False]}, index=idx_4h),
    }

    tree = {
        "rule": "and",
        "children": [
            {"rule": "_t_base", "params": {"timeframe": "1h"}},
            {"rule": "_t_high", "params": {"timeframe": "4h"}},
        ],
    }
    result = evaluate_tree(prepare(tree), dfs, "1h")

    # Velas 00-03: la vela 4h de las 00:00 todavia no cerro -> False.
    # Velas 04-07: aplica la vela 4h CERRADA anterior (True de las 00:00) -> True.
    assert result.tolist() == [False] * 4 + [True] * 4


def _align_by_row_shift(series: pd.Series, base_index: pd.Index) -> pd.Series:
    """Semantica anterior de _align_to_base (Fase 0): shift(1) por fila + ffill."""
    return series.shift(1).reindex(base_index, method="ffill").fillna(False).astype(bool)


def test_alignment_ignores_the_forming_bucket():
    """
    El mismo frame superior con y sin su ultimo bucket da la misma serie
    alineada. Es la situacion de live: la vela evaluada cae en un bucket de 4h
    en formacion, que el resampleo descarta; el backtest, con la historia
    completa, si lo tiene. Con shift(1) por fila, live veia una vela mas atras.
    """
    base_index = pd.date_range("2024-01-01 00:00", "2024-01-01 09:00", freq="1h", tz="UTC")
    htf_index = pd.date_range("2024-01-01 00:00", periods=3, freq="4h", tz="UTC")  # 00, 04, 08
    htf = pd.Series([True, False, True], index=htf_index)

    with_tail = _align_to_base(htf, base_index, "4h")
    without_tail = _align_to_base(htf.iloc[:-1], base_index, "4h")
    pd.testing.assert_series_equal(with_tail, without_tail)
    # 00-03: nada cerrado; 04-07: la de las 00 (True); 08-09: la de las 04 (False).
    assert with_tail.tolist() == [False] * 4 + [True] * 4 + [False] * 2
    # La semantica anterior no cumplia la propiedad.
    assert not _align_by_row_shift(htf, base_index).equals(_align_by_row_shift(htf.iloc[:-1], base_index))


@pytest.mark.parametrize(
    "base_freq,htf,htf_freq",
    [("1min", "5m", "5min"), ("5min", "1h", "1h"), ("1h", "4h", "4h"), ("15min", "1d", "1D")],
)
@pytest.mark.parametrize("seed", [0, 1, 2])
def test_alignment_equals_previous_semantics_without_gaps(base_freq, htf, htf_freq, seed):
    """
    Sobre frames sin huecos, alinear por hora de cierre da lo mismo que el
    shift(1) por fila de la Fase 0: los resultados del backtest no cambian.
    """
    rng = np.random.default_rng(seed)
    htf_index = pd.date_range("2024-01-01", periods=40, freq=htf_freq, tz="UTC")
    series = pd.Series(rng.random(40) < 0.5, index=htf_index)
    base_index = pd.date_range(htf_index[0], htf_index[-1] + pd.Timedelta(htf_freq), freq=base_freq, tz="UTC")
    base_index = base_index[:-1]
    pd.testing.assert_series_equal(
        _align_to_base(series, base_index, htf), _align_by_row_shift(series, base_index)
    )


def test_alignment_with_missing_bucket_uses_the_last_closed_one():
    """
    Con un bucket superior faltante, shift(1) por fila tomaba la fila previa
    existente y veia una vela de mas atras. Por hora de cierre, la base de las
    08:00 ve la vela de 4h de las 04:00 aunque la de las 08:00 no exista.
    """
    htf = pd.Series(
        [False, True, False],
        index=pd.DatetimeIndex(["2024-01-01 00:00", "2024-01-01 04:00", "2024-01-01 12:00"], tz="UTC"),
    )
    base_index = pd.date_range("2024-01-01 08:00", periods=4, freq="1h", tz="UTC")
    assert _align_to_base(htf, base_index, "4h").tolist() == [True] * 4
    assert _align_by_row_shift(htf, base_index).tolist() == [False] * 4


def test_alignment_rejects_month_timeframe():
    htf = pd.Series([True], index=pd.DatetimeIndex(["2024-01-01"], tz="UTC"))
    with pytest.raises(ValueError, match="no tiene duracion fija"):
        _align_to_base(htf, htf.index, "1M")


# ---------------------------------------------------------------------------
# 2. Operadores
# ---------------------------------------------------------------------------


def test_or_operator():
    flag_rule("_t_a")
    flag_rule("_t_b")
    idx = pd.date_range("2024-01-01", periods=4, freq="1h")
    dfs = {
        "1h": pd.DataFrame(
            {
                "flag__t_a": [True, False, False, True],
                "flag__t_b": [False, True, False, True],
            },
            index=idx,
        )
    }
    tree = {
        "rule": "or",
        "children": [
            {"rule": "_t_a", "params": {"timeframe": "1h"}},
            {"rule": "_t_b", "params": {"timeframe": "1h"}},
        ],
    }
    assert evaluate_tree(prepare(tree), dfs, "1h").tolist() == [True, True, False, True]


def test_and_operator():
    flag_rule("_t_a")
    flag_rule("_t_b")
    idx = pd.date_range("2024-01-01", periods=4, freq="1h")
    dfs = {
        "1h": pd.DataFrame(
            {
                "flag__t_a": [True, False, False, True],
                "flag__t_b": [False, True, False, True],
            },
            index=idx,
        )
    }
    tree = {
        "rule": "and",
        "children": [
            {"rule": "_t_a", "params": {"timeframe": "1h"}},
            {"rule": "_t_b", "params": {"timeframe": "1h"}},
        ],
    }
    assert evaluate_tree(prepare(tree), dfs, "1h").tolist() == [False, False, False, True]


def test_new_operator_is_pluggable():
    """Un operador nuevo se integra con su subclase, sin tocar el evaluador."""
    from functools import reduce
    from operator import xor

    from sr_aurum.rules.rule_classes import OperatorRule

    class XorRule(OperatorRule):
        __slots__ = ()

        def _combine(self, results):
            return reduce(xor, results)

    if "_t_xor" not in RULES_SINGLETONS:
        XorRule("_t_xor")

    flag_rule("_t_a")
    flag_rule("_t_b")
    idx = pd.date_range("2024-01-01", periods=4, freq="1h")
    dfs = {
        "1h": pd.DataFrame(
            {
                "flag__t_a": [True, False, False, True],
                "flag__t_b": [False, True, False, True],
            },
            index=idx,
        )
    }
    tree = {
        "rule": "_t_xor",
        "children": [
            {"rule": "_t_a", "params": {"timeframe": "1h"}},
            {"rule": "_t_b", "params": {"timeframe": "1h"}},
        ],
    }
    assert evaluate_tree(prepare(tree), dfs, "1h").tolist() == [True, True, False, False]


# ---------------------------------------------------------------------------
# 3. Resolucion: dedup, warmup, no mutacion
# ---------------------------------------------------------------------------


def test_prepare_rule_cache_does_not_mutate_input():
    """
    La config cruda es la fuente de verdad (YAML en git) y no se toca.

    En Aurum, prepare_rule_cache escribia la clave derivada _cols dentro del
    nodo de entrada. Con la config viviendo en un archivo versionado, eso
    significaria re-serializar algo distinto de lo que se leyo.
    """
    tree = {
        "rule": "and",
        "children": [
            {"rule": "rsi_oversold", "params": {"timeframe": "1h", "rsi_period": 14, "rsi_os": 35}},
            {"rule": "ema_trend", "params": {"timeframe": "4h", "ema_period": 21}},
        ],
    }
    original = copy.deepcopy(tree)
    prepare(tree)
    assert tree == original


def test_shared_indicator_is_deduplicated():
    """Dos reglas con el mismo indicador y params lo calculan una sola vez."""
    tree = {
        "rule": "or",
        "children": [
            {"rule": "rsi_oversold", "params": {"timeframe": "1h", "rsi_period": 14, "rsi_os": 30}},
            {"rule": "rsi_overbought", "params": {"timeframe": "1h", "rsi_period": 14, "rsi_ob": 70}},
        ],
    }
    pipeline_acc, warmup_acc, seen = {}, {}, set()
    RULES_SINGLETONS["or"].prepare_rule_cache(tree, pipeline_acc, warmup_acc, seen)
    assert len(pipeline_acc["1h"]["rsi"]) == 1


def test_warmup_takes_the_max_per_timeframe():
    tree = {
        "rule": "and",
        "children": [
            {"rule": "rsi_oversold", "params": {"timeframe": "1h", "rsi_period": 14, "rsi_os": 30}},
            {"rule": "ema_trend", "params": {"timeframe": "1h", "ema_period": 200}},
        ],
    }
    pipeline_acc, warmup_acc, seen = {}, {}, set()
    RULES_SINGLETONS["and"].prepare_rule_cache(tree, pipeline_acc, warmup_acc, seen)
    assert warmup_acc["1h"] == max(14 * 19, 200 * 8)


# ---------------------------------------------------------------------------
# 4. Validacion: los errores son explicitos, no KeyError a 4 niveles de hondo
# ---------------------------------------------------------------------------


def test_operator_without_children_is_rejected():
    with pytest.raises(ValueError, match="no tiene hijos"):
        prepare({"rule": "and", "children": []})


def test_unknown_rule_is_rejected():
    with pytest.raises(KeyError, match="Regla desconocida"):
        prepare({"rule": "and", "children": [{"rule": "no_existe", "params": {}}]})


def test_leaf_without_params_is_rejected():
    with pytest.raises(ValueError, match="necesita un bloque"):
        prepare({"rule": "and", "children": [{"rule": "rsi_oversold"}]})


def test_leaf_with_missing_params_is_rejected():
    with pytest.raises(ValueError, match="requiere los parametros"):
        prepare(
            {
                "rule": "and",
                "children": [{"rule": "rsi_oversold", "params": {"timeframe": "1h"}}],
            }
        )


def test_every_rule_resolves_with_the_canonical_pool():
    """Toda regla registrada resuelve con los params del pool sin explotar."""
    for name, rule in sorted(RULES_SINGLETONS.items()):
        if not isinstance(rule, IndicatorRule):
            continue
        resolved_rule, cfg = prepare({"rule": name, "params": params_for(rule)})
        assert resolved_rule is rule
        assert "_cols" in cfg


# ---------------------------------------------------------------------------
# 5. SMA y ema_trend_down (paso 4 del exploratorio): igualdad, cruces, warmup
# ---------------------------------------------------------------------------


def _frame_of(closes: list[float]) -> pd.DataFrame:
    """Un OHLCV 1h cuyas cuatro columnas de precio son el cierre (la SMA y la EMA solo leen el cierre)."""
    idx = pd.date_range("2024-01-01", periods=len(closes), freq="1h", name="timestamp")
    c = pd.Series(closes, index=idx, dtype=float)
    return pd.DataFrame({"open": c, "high": c, "low": c, "close": c, "volume": 1.0})


def _signal(rule_name: str, params: dict, df: pd.DataFrame) -> list[bool]:
    """La regla evaluada en su propio TF, sin alineacion MTF, como lista de bool."""
    rule = RULES_SINGLETONS[rule_name]
    pipeline_acc, warmup_acc, seen = {}, {}, set()
    node = {"rule": rule_name, "params": params}
    resolved, cfg = rule.prepare_rule_cache(node, pipeline_acc, warmup_acc, seen)
    dfs = {"1h": df.copy()}
    populate_indicators(dfs, pipeline_acc)
    return [bool(v) for v in resolved.is_approved(dfs, cfg).to_numpy()]


# Con period=3 la SMA es [., ., 2, 2, 3, 3, 7/3, 4/3, 4/3, 2]. En la vela 2 el
# cierre es igual a la media (ni arriba ni abajo); en la 3 sale de la igualdad
# hacia arriba (cruce), en la 5 baja (cruce), en la 8 vuelve a subir.
_SMA_CLOSES = [3, 1, 2, 3, 4, 2, 1, 1, 2, 3]
_SMA_PARAMS = {"timeframe": "1h", "sma_period": 3}
_SMA_EXPECTED = {
    "sma_above": [3, 4, 8, 9],
    "sma_below": [5, 6, 7],
    "sma_cross_up": [3, 8],
    "sma_cross_down": [5],
}


@pytest.mark.parametrize("rule_name", sorted(_SMA_EXPECTED))
def test_sma_rules_on_a_hand_computed_series(rule_name):
    """
    Estado estricto (cierre == media no es ni arriba ni abajo), cruce desde la
    igualdad, y falso mientras la media no tiene valor (velas 0 y 1).
    """
    got = _signal(rule_name, _SMA_PARAMS, _frame_of(_SMA_CLOSES))
    expected = [i in _SMA_EXPECTED[rule_name] for i in range(len(_SMA_CLOSES))]
    assert got == expected, rule_name


def test_sma_calc_matches_a_naive_loop(ohlcv):
    """La SMA es la media de las ultimas `period` cierres, NaN hasta que la ventana se llena."""
    close = ohlcv["close"].to_numpy(dtype=float)
    for period in (1, 5, 20):
        got = INDICATOR_CALC_CATALOG["sma"](ohlcv.copy(), {"period": period})["sma"].to_numpy()
        expected = np.full(len(close), np.nan)
        for i in range(period - 1, len(close)):
            expected[i] = sum(close[i - period + 1 : i + 1]) / period
        assert np.array_equal(np.isnan(got), np.isnan(expected)), period
        np.testing.assert_allclose(got, expected, rtol=1e-12, atol=0, equal_nan=True, err_msg=f"{period=}")


def test_sma_pipeline_names_the_column_by_period_and_warmup_is_period_plus_one():
    """Dos periodos no se pisan en el frame, y el warmup es el de una ventana exacta."""
    (entry,) = RULES_SINGLETONS["sma_above"]._pipeline_indicators_func({"timeframe": "4h", "sma_period": 50})
    assert entry == {"kind": "sma", "timeframe": "4h", "period": 50, "cols": {"sma": "sma_50"}}
    for name in ("sma_above", "sma_below", "sma_cross_up", "sma_cross_down"):
        assert RULES_SINGLETONS[name]._warmup_func({"timeframe": "1h", "sma_period": 50}) == 51, name


def test_sma_rules_with_the_same_period_share_one_indicator():
    """sma_above y sma_cross_down del mismo periodo calculan la SMA una vez; con otro periodo, dos."""

    def leaf(name: str, p: int) -> dict:
        return {"rule": name, "params": {"timeframe": "1d", "sma_period": p}}

    same = {"rule": "and", "children": [leaf("sma_above", 50), leaf("sma_cross_down", 50)]}
    other = {"rule": "and", "children": [leaf("sma_above", 50), leaf("sma_cross_down", 200)]}
    for tree, n in ((same, 1), (other, 2)):
        pipeline_acc, warmup_acc, seen = {}, {}, set()
        RULES_SINGLETONS["and"].prepare_rule_cache(tree, pipeline_acc, warmup_acc, seen)
        assert len(pipeline_acc["1d"]["sma"]) == n
    assert warmup_acc["1d"] == 201


def test_ema_trend_down_mirrors_ema_trend():
    """
    Espejo de ema_trend: cierre bajo la EMA. En la igualdad (velas 2 a 4, la
    EMA sembrada vale lo mismo que el cierre) ninguna de las dos da verdadero, y
    antes de la semilla (velas 0 y 1) tampoco.
    """
    df = _frame_of([10] * 5 + [5] * 3 + [10] * 3)
    params = {"timeframe": "1h", "ema_period": 3}
    down = _signal("ema_trend_down", params, df)
    up = _signal("ema_trend", params, df)
    assert [i for i, v in enumerate(down) if v] == [5, 6, 7]
    assert [i for i, v in enumerate(up) if v] == [8, 9, 10]
