"""
Arbol de reglas: resolucion, evaluacion, alineacion multi-timeframe y validacion.
"""

from __future__ import annotations

import copy

import numpy as np
import pandas as pd
import pytest

import sr_aurum.rules  # noqa: F401  -- auto-registro
from sr_aurum.rules.rule_classes import (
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
    assert warmup_acc["1h"] == max(14 * 15, 200 * 6)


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
