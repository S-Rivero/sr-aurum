"""
Arbol de reglas: resolucion, evaluacion, alineacion multi-timeframe y validacion.
"""

from __future__ import annotations

import copy

import pandas as pd
import pytest

import sr_aurum.rules  # noqa: F401  -- auto-registro
from sr_aurum.rules.rule_classes import (
    RULES_SINGLETONS,
    IndicatorRule,
    RuleCategory,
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
    assert warmup_acc["1h"] == max(14 * 7, 200 * 4)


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
