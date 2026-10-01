"""
Guard generico contra look-ahead: invariancia por truncamiento.

LA PROPIEDAD
------------
Un indicador o una regla que solo mira el pasado cumple, para todo t y para
todo i <= t:

    f(data[:t+1])[i] == f(data_completa)[i]

Si algun valor del prefijo cambia cuando se agregan velas POSTERIORES a t,
entonces la funcion esta leyendo el futuro. Da igual como este escrita: un
rolling centrado, un shift con el signo invertido, un fillna hacia atras, una
normalizacion sobre el maximo de toda la serie. Todos caen en este test.

Se compara el PREFIJO ENTERO, no solo el punto t. Es gratis y mucho mas fuerte:
un rolling centrado de radio w rompe la invariancia en los ultimos w indices
del prefijo, asi que comparar solo t deja pasar casos que comparar [0..t]
detecta siempre.

POR QUE IMPORTA
---------------
Es el unico test que escala. Revisar cada indicador a ojo no escala y ya fallo
una vez: la divergencia RSI de Aurum usaba un rolling con center=True, leia 5
velas al futuro, y sobrevivio a un port entero sin que nadie la viera. Ese modo
de falla no lanza una excepcion: produce un backtest que se ve bien y un live
que no se le parece.

hypothesis explora t; los datos son el OHLCV congelado. El rango de t arranca
despues del warmup mas largo para que se comparen numeros reales y no NaN
contra NaN.
"""

from __future__ import annotations

import numpy as np
import pytest
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

import sr_aurum.rules  # noqa: F401  -- auto-registro
from sr_aurum.pipeline.indicators import populate_indicators
from sr_aurum.rules.rule_classes import (
    INDICATOR_CALC_CATALOG,
    RULES_SINGLETONS,
    ExplicitRule,
    IndicatorRule,
    RuleCategory,
)

from .conftest import INDICATOR_SPECS, PARAM_POOL, params_for

KINDS = sorted(INDICATOR_SPECS)
INDICATOR_RULES = sorted(name for name, rule in RULES_SINGLETONS.items() if isinstance(rule, IndicatorRule))

# Arranca despues del warmup mas largo del pool: el PSAR medido, 2 x 153 = 306
# (paso 15; SRSI pide 14 * 20 + 20 = 300). Subio de 250 con los multiplicadores
# del paso 11 y de 300 con el PSAR medido.
_T_MIN = 306
_T_MAX = 498  # len(ohlcv) - 2

_SETTINGS = settings(
    max_examples=40,
    deadline=None,
    suppress_health_check=[HealthCheck.function_scoped_fixture],
)


def _same(got, exp) -> bool:
    """Igualdad tolerante a NaN e inf."""
    if isinstance(got, (bool, np.bool_)) or isinstance(exp, (bool, np.bool_)):
        return bool(got) == bool(exp)
    got, exp = float(got), float(exp)
    if np.isnan(got) or np.isnan(exp):
        return np.isnan(got) and np.isnan(exp)
    return got == exp or bool(np.isclose(got, exp, rtol=1e-12, atol=0.0))


def assert_prefix_invariant(full, truncated, t: int, what: str) -> None:
    """
    Todo el prefijo [0..t] de la serie truncada coincide con la serie completa.

    Lanza AssertionError nombrando el primer indice que difiere. El mensaje
    apunta al diagnostico real (la funcion lee el futuro), no al sintoma.
    """
    full = np.asarray(full)[: t + 1]
    truncated = np.asarray(truncated)[: t + 1]

    assert len(full) == len(truncated) == t + 1, f"{what}: longitud de prefijo inesperada"

    for i in range(t, -1, -1):  # de atras para adelante: ahi aparece el look-ahead
        if not _same(full[i], truncated[i]):
            raise AssertionError(
                f"LOOK-AHEAD en {what}: truncando en t={t}, el valor del indice "
                f"i={i} cambia (serie completa={full[i]!r} vs truncada="
                f"{truncated[i]!r}). El valor en i depende de velas posteriores a i."
            )


def test_every_rule_param_is_covered():
    """
    Toda regla registrada tiene sus parametros en el pool canonico.

    Si falla es porque se agrego una regla con un parametro nuevo: hay que
    sumarlo a PARAM_POOL para que entre a los guards genericos.
    """
    for name, rule in sorted(RULES_SINGLETONS.items()):
        if not isinstance(rule, ExplicitRule):
            continue
        missing = sorted(set(rule.required_for_validation()) - set(PARAM_POOL))
        assert not missing, f"Regla {name}: parametros fuera de PARAM_POOL: {missing}"


def test_rule_inventory_is_not_empty():
    """Si el auto-registro se rompe, los tests parametrizados quedarian vacios."""
    assert len(INDICATOR_RULES) >= 20
    assert len(KINDS) >= 10


# ---------------------------------------------------------------------------
# Nivel calculo
# ---------------------------------------------------------------------------


def _calc_series(kind: str, df):
    spec = {**INDICATOR_SPECS[kind], "kind": kind, "timeframe": "1h"}
    return INDICATOR_CALC_CATALOG[kind](df.copy(), spec)


@pytest.mark.parametrize("kind", KINDS)
@_SETTINGS
@given(t=st.integers(min_value=_T_MIN, max_value=_T_MAX))
def test_calc_is_truncation_invariant(kind, ohlcv, t):
    """Los valores de un indicador no cambian al agregar velas posteriores."""
    full = _calc_series(kind, ohlcv)
    truncated = _calc_series(kind, ohlcv.iloc[: t + 1])

    assert sorted(full) == sorted(truncated), f"{kind}: cambiaron los roles al truncar"
    for rol in full:
        assert_prefix_invariant(full[rol], truncated[rol], t, f"el calculo de {kind}, rol {rol}")


# ---------------------------------------------------------------------------
# Nivel regla
# ---------------------------------------------------------------------------


def _rule_signal(rule, df):
    """Evalua una regla en su propio TF, sin alineacion MTF."""
    node = {"rule": rule.name, "params": params_for(rule)}
    pipeline_acc, warmup_acc, seen = {}, {}, set()
    resolved_rule, cfg = rule.prepare_rule_cache(node, pipeline_acc, warmup_acc, seen)
    dfs = {"1h": df.copy()}
    populate_indicators(dfs, pipeline_acc)
    return resolved_rule.is_approved(dfs, cfg).to_numpy()


def assert_rule_truncation_invariant(rule, ohlcv, t: int) -> None:
    assert_prefix_invariant(
        _rule_signal(rule, ohlcv),
        _rule_signal(rule, ohlcv.iloc[: t + 1]),
        t,
        f"la regla {rule.name}",
    )


@pytest.mark.parametrize("rule_name", INDICATOR_RULES)
@_SETTINGS
@given(t=st.integers(min_value=_T_MIN, max_value=_T_MAX))
def test_rule_is_truncation_invariant(rule_name, ohlcv, t):
    """
    La senal de una regla no cambia al agregar velas posteriores.

    Cubre la capa de evaluacion, no solo la matematica del indicador: el
    look-ahead de la divergencia RSI de Aurum vivia en la funcion de
    evaluacion, no en la del calculo, asi que un test solo sobre los calculos
    no lo habria encontrado.
    """
    assert_rule_truncation_invariant(RULES_SINGLETONS[rule_name], ohlcv, t)


# ---------------------------------------------------------------------------
# Meta-test: el guard detecta look-ahead de verdad
# ---------------------------------------------------------------------------


def _eval_centered_local_min(df, cfg):
    """
    Reproduce el patron de look-ahead de la divergencia RSI de Aurum.

    `center=True` hace que el valor en t dependa de las w velas siguientes.
    """
    window = 5
    rsi = df[cfg["_cols"]["rsi"]]
    return rsi == rsi.rolling(2 * window + 1, center=True).min()


def test_the_guard_catches_a_centered_rule(ohlcv):
    """
    Se registra a proposito una regla con look-ahead y el guard tiene que verla.

    Sin este meta-test, si assert_prefix_invariant dejara de comparar de verdad
    (un bug en el helper, una tolerancia demasiado laxa) todos los tests de
    arriba seguirian en verde sin probar nada.
    """
    name = "_t_lookahead_probe"
    probe = IndicatorRule(
        name=name,
        category=RuleCategory.OSCILLATOR,
        eval_func=_eval_centered_local_min,
        pipeline_indicators_func=lambda cfg: [
            {
                "kind": "rsi",
                "timeframe": cfg["timeframe"],
                "period": cfg["rsi_period"],
                "cols": {"rsi": f"rsi_{cfg['rsi_period']}"},
            }
        ],
        warmup_func=lambda cfg: int(cfg["rsi_period"]) * 7,
        param_keys=["timeframe", "rsi_period"],
    )
    try:
        with pytest.raises(AssertionError, match="LOOK-AHEAD"):
            assert_rule_truncation_invariant(probe, ohlcv, t=300)
    finally:
        RULES_SINGLETONS.pop(name, None)


def test_the_guard_catches_a_centered_calc(ohlcv):
    """
    Mismo meta-test a nivel calculo: el prefijo delata la ventana centrada.

    A nivel NUMERICO la deteccion es determinista. Un rolling centrado de radio
    w no tiene suficientes datos en los ultimos w indices del prefijo, asi que
    da NaN donde la serie completa da un numero, y eso difiere siempre.

    A nivel BOOLEANO es probabilistico: ese NaN colapsa a False al comparar, y
    solo se nota si la serie completa daba True en alguno de esos w indices.
    Por eso el guard se corre sobre los calculos Y sobre las reglas, y con 40
    valores de t por regla: cada t aporta w indices nuevos donde puede saltar.
    """
    close = ohlcv["close"]
    t = 300

    full = close.rolling(11, center=True).min().to_numpy()
    truncated = close.iloc[: t + 1].rolling(11, center=True).min().to_numpy()

    with pytest.raises(AssertionError, match="LOOK-AHEAD"):
        assert_prefix_invariant(full, truncated, t, "un minimo local centrado")
