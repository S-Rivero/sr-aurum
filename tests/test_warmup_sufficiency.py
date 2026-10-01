"""
Guard generico de suficiencia de warmup: la contracara de la invariancia por truncamiento.

LA PROPIEDAD
------------
`test_truncation_invariance.py` corta el FINAL de la serie: el valor en `t` no
depende de velas posteriores. Este test corta el PRINCIPIO: el valor en `t` no
depende de cuanta historia se cargo antes, siempre que se hayan cargado al
menos `warmup(spec)` velas. Para todo inicio `s` y todo `t >= s + warmup`:

    calc(data[s:])[t] ~= calc(data)[t]     (rtol=1e-4)

POR QUE IMPORTA
---------------
Es lo que hace que `calculate_candles` signifique algo. Backtest y live cargan
historias distintas (el backtest arranca en el principio del store; live carga
`warmup` velas). Si el warmup es corto, el mismo codigo de decision da valores
distintos en los dos y dispara distinto: rompe la invariante 6 sin que ningun
otro test lo vea.

hypothesis explora `s`: la convergencia depende de donde arranca la serie
respecto de los flips y las rachas, no de un punto fijo.

El warmup de cada kind es el de su plugin (`_warmup_*`), traducido del spec
del indicador a los nombres de parametro de la regla en `WARMUP_OF_KIND`.

POR REGLA, NO SOLO POR KIND
---------------------------
`WARMUP_OF_KIND` usa un `_warmup_*` representativo por indicador, pero lo que
carga live es el warmup de la REGLA (`calculate_candles` toma el maximo de los
`_warmup_func` de las reglas del arbol). Varias reglas tienen su propio warmup
(`_warmup_ema_pair`, `_warmup_bb_squeeze`, `_warmup_obv_rising`), y un warmup
de regla corto pasaba el guard por kind (WU8 del mutation testing v0.6: el par
de EMAs con `min` en vez de `max`). `test_rule_warmup_is_sufficient` itera las
`IndicatorRule` registradas con su `_warmup_func(PARAM_POOL)` sobre cada
indicador de su pipeline, con el spec que arma la regla: una regla nueva queda
cubierta sola.

OBV: es una suma acumulada, su valor absoluto depende de donde arranca la
serie (docstring de `_volume.py`). Se compara salvo offset, como en la
referencia (D1): `obv - obv[s + warmup]` de los dos lados.

MACD: sus tres roles son osciladores con signo que cruzan el cero. Cerca del
cero una tolerancia relativa no significa nada (un error de 1e-6 sobre un
valor de 1e-7 es 10 relativo). Para esos roles se suma un `atol` a la escala
del propio oscilador: `RTOL * mediana(|valor|)` del rol sobre la serie
completa. Es la misma exigencia relativa, medida contra el tamaño tipico del
oscilador en vez de contra el punto. En el resto de los roles, `atol=0`.

LOS MULTIPLICADORES SALEN DE ACA
--------------------------------
Los `_warmup_*` de los EWM (ema, macd, rsi, atr, srsi, adx) se agrandaron en
el paso 11 hasta que este test pasa con margen (decisiones del paso 11, D1).
`KNOWN_WORST_STARTS` fija los peores inicios medidos con un barrido exhaustivo
de `s` sobre los dos datasets: hypothesis explora, pero la regresion en esos
puntos no depende de que la encuentre.
"""

from __future__ import annotations

from functools import cache

import numpy as np
import pandas as pd
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

import sr_aurum.rules  # noqa: F401  -- auto-registro
from sr_aurum.rules import _adx, _atr, _bb, _ema, _macd, _psar, _rsi, _srsi, _volume, _williams_r
from sr_aurum.rules.rule_classes import INDICATOR_CALC_CATALOG, RULES_SINGLETONS, IndicatorRule

from .conftest import INDICATOR_SPECS, load_btc_1h_reference, load_ohlcv, params_for

RTOL = 1e-4
# Roles con signo que cruzan el cero: atol a la escala del oscilador (ver docstring).
SIGNED_ROLES = {("macd", "line"), ("macd", "signal"), ("macd", "hist")}
DATASETS = {"synthetic": load_ohlcv, "btcusdt_1h": load_btc_1h_reference}

# kind -> warmup del spec, con la funcion del plugin. Explicito a proposito: un
# kind nuevo sin entrada hace fallar test_every_registered_kind_has_a_warmup.
WARMUP_OF_KIND = {
    "rsi": lambda s: _rsi._warmup_rsi({"rsi_period": s["period"]}),
    "ema": lambda s: _ema._warmup_ema_single({"ema_period": s["period"]}),
    "macd": lambda s: _macd._warmup_macd(
        {"macd_fast": s["fast"], "macd_slow": s["slow"], "macd_signal": s["signal"]}
    ),
    "bb": lambda s: _bb._warmup_bb({"bb_period": s["period"]}),
    "atr": lambda s: _atr._warmup_atr({"atr_period": s["period"]}),
    "adx": lambda s: _adx._warmup_adx({"adx_period": s["period"]}),
    "psar": lambda s: _psar._warmup_psar(
        {"psar_af_start": s["af_start"], "psar_af_step": s["af_step"], "psar_af_max": s["af_max"]}
    ),
    "srsi": lambda s: _srsi._warmup_srsi(
        {
            "srsi_rsi_period": s["rsi_period"],
            "srsi_stoch_period": s["stoch_period"],
            "srsi_smooth_k": s["k"],
            "srsi_smooth_d": s["d"],
        }
    ),
    "volume": lambda s: _volume._warmup_volume({"volume_period": s["period"]}),
    "williams_r": lambda s: _williams_r._warmup_williams_r({"williams_r_period": s["period"]}),
}

KINDS = sorted(INDICATOR_SPECS)


def _spec(kind: str, params: tuple = ()) -> dict:
    """Spec de calculo: el canonico del kind, o los `params` que arma una regla."""
    return {**(dict(params) or INDICATOR_SPECS[kind]), "kind": kind, "timeframe": "1h"}


@cache
def _data(ds: str) -> pd.DataFrame:
    return DATASETS[ds]()


@cache
def _full(kind: str, ds: str, params: tuple = ()) -> dict[str, np.ndarray]:
    result = INDICATOR_CALC_CATALOG[kind](_data(ds).copy(), _spec(kind, params))
    return {rol: np.asarray(v, dtype=float) for rol, v in result.items()}


def _atol(kind: str, rol: str, full: np.ndarray) -> float:
    if (kind, rol) not in SIGNED_ROLES:
        return 0.0
    return RTOL * float(np.nanmedian(np.abs(full)))


def assert_warmup_sufficient(
    kind: str, ds: str, s: int, warmup: int | None = None, params: tuple = (), what: str = ""
) -> None:
    """
    `calc(data[s:])` coincide con `calc(data)` desde `s + warmup`.

    `params` (pares ordenados) reemplaza al spec canonico del kind: es el spec
    que arma una regla. `what` nombra a la regla en el mensaje.
    """
    if warmup is None:
        warmup = WARMUP_OF_KIND[kind](INDICATOR_SPECS[kind])
    df = _data(ds)
    truncated = INDICATOR_CALC_CATALOG[kind](df.iloc[s:].copy(), _spec(kind, params))
    for rol, full in _full(kind, ds, params).items():
        exp = full[s + warmup :]
        got = np.asarray(truncated[rol], dtype=float)[warmup:]
        if rol == "obv":
            exp, got = exp - exp[0], got - got[0]
        ok = np.isclose(got, exp, rtol=RTOL, atol=_atol(kind, rol, full), equal_nan=True)
        if not ok.all():
            i = int(np.flatnonzero(~ok)[0])
            t = s + warmup + i
            raise AssertionError(
                f"WARMUP INSUFICIENTE en {kind}.{rol}{what} [{ds}]: "
                f"cargando desde s={s} con warmup={warmup}, "
                f"en t={t} (t - s = {warmup + i}) el valor es {got[i]!r} y con toda la historia {exp[i]!r} "
                f"(rel={abs(got[i] - exp[i]) / abs(exp[i]):.3g}, rtol={RTOL}). "
                f"{int((~ok).sum())} puntos fuera."
            )


def test_every_registered_kind_has_a_warmup():
    """Un indicador nuevo sin warmup en la tabla no se saltea el guard."""
    assert set(WARMUP_OF_KIND) == set(INDICATOR_CALC_CATALOG) == set(INDICATOR_SPECS)


@pytest.mark.parametrize("ds", sorted(DATASETS))
@pytest.mark.parametrize("kind", KINDS)
@settings(max_examples=40, deadline=None)
@given(data=st.data())
def test_warmup_is_sufficient(kind, ds, data):
    """El valor en t no depende de cuanta historia se cargo antes de las `warmup` velas."""
    warmup = WARMUP_OF_KIND[kind](INDICATOR_SPECS[kind])
    n = len(_data(ds))
    assert n - warmup > 50, f"{kind} [{ds}]: el dataset es corto para su warmup ({warmup})"
    s = data.draw(st.integers(min_value=1, max_value=n - warmup - 2), label="s")
    assert_warmup_sufficient(kind, ds, s)


# Peores inicios `s` medidos con un barrido exhaustivo (todo s en [1, n - 400)),
# con los multiplicadores viejos y con la siembra SMA del paso 12 simulada. El
# (adx, btcusdt_1h, 1554) es el contraejemplo del reporte original del paso 11.
# Los que siguen a cada kind son los peores inicios re-medidos con la siembra
# SMA ya implementada en _apply_ewm (paso 12).
KNOWN_WORST_STARTS = [
    ("ema", "synthetic", 98),
    ("ema", "btcusdt_1h", 1555),
    ("ema", "synthetic", 17),
    ("ema", "btcusdt_1h", 1552),
    ("rsi", "synthetic", 6),
    ("rsi", "btcusdt_1h", 254),
    ("rsi", "synthetic", 5),
    ("atr", "synthetic", 2),
    ("atr", "btcusdt_1h", 213),
    ("atr", "synthetic", 13),
    ("atr", "btcusdt_1h", 1549),
    ("macd", "synthetic", 98),
    ("macd", "btcusdt_1h", 1408),
    ("macd", "synthetic", 94),
    ("macd", "btcusdt_1h", 1555),
    ("srsi", "synthetic", 35),
    ("srsi", "btcusdt_1h", 185),
    ("srsi", "synthetic", 2),
    ("srsi", "btcusdt_1h", 211),
    ("adx", "synthetic", 6),
    ("adx", "btcusdt_1h", 253),
    ("adx", "btcusdt_1h", 1554),
    ("adx", "synthetic", 98),
    ("adx", "btcusdt_1h", 1555),
    # PSAR (paso 15): peores inicios de un barrido exhaustivo de s con el flip acotado.
    ("psar", "btcusdt_1h", 861),
    ("psar", "synthetic", 105),
]


@pytest.mark.parametrize(("kind", "ds", "s"), KNOWN_WORST_STARTS)
def test_warmup_is_sufficient_at_known_worst_starts(kind, ds, s):
    """Los peores inicios conocidos, fijos: la estabilidad no depende de la suerte de hypothesis."""
    assert_warmup_sufficient(kind, ds, s)


def _starts_of(kind: str) -> list[tuple[str, int]]:
    """Inicios fijos por kind: los peores medidos, o s=1 en cada dataset si el kind no tiene."""
    known = [(ds, s) for k, ds, s in KNOWN_WORST_STARTS if k == kind]
    return known or [(ds, 1) for ds in sorted(DATASETS)]


INDICATOR_RULES = sorted(name for name, rule in RULES_SINGLETONS.items() if isinstance(rule, IndicatorRule))


def _rule_cases() -> list:
    """(regla, kind, params del indicador, warmup de la regla, ds, s) por indicador del pipeline."""
    cases = []
    for name in INDICATOR_RULES:
        rule = RULES_SINGLETONS[name]
        cfg = params_for(rule)
        warmup = int(rule._warmup_func(cfg))
        for entry in rule._pipeline_indicators_func(cfg):
            kind = entry["kind"]
            params = tuple(sorted((k, v) for k, v in entry.items() if k not in ("kind", "timeframe", "cols")))
            label = ",".join(f"{k}={v}" for k, v in params)
            for ds, s in _starts_of(kind):
                cases.append(
                    pytest.param(name, kind, params, warmup, ds, s, id=f"{name}-{kind}({label})-{ds}-{s}")
                )
    return cases


RULE_CASES = _rule_cases()


def test_every_indicator_rule_is_in_the_rule_guard():
    """Toda IndicatorRule registrada entra a test_rule_warmup_is_sufficient, con cada indicador."""
    covered = {p.values[0] for p in RULE_CASES}
    assert covered == set(INDICATOR_RULES)
    assert len(INDICATOR_RULES) >= 20


@pytest.mark.parametrize(("rule_name", "kind", "params", "warmup", "ds", "s"), RULE_CASES)
def test_rule_warmup_is_sufficient(rule_name, kind, params, warmup, ds, s):
    """
    El warmup de la REGLA alcanza para cada indicador de su pipeline, con el spec
    que arma la regla (p. ej. la EMA de `ema_slow` para `ema_cross_*`), en los
    peores inicios conocidos del kind.
    """
    assert_warmup_sufficient(kind, ds, s, warmup=warmup, params=params, what=f" (regla {rule_name})")


@pytest.mark.parametrize(
    ("kind", "ds", "s", "old_warmup"),
    [
        ("rsi", "synthetic", 6, 14 * 7),
        # Con la siembra SMA (paso 12), s=1554 ya pasa con 14n; el peor inicio re-medido
        # (s=1555) pide 198 velas y 14n = 196 sigue sin alcanzar.
        ("adx", "btcusdt_1h", 1555, 14 * 14),
        ("macd", "btcusdt_1h", 1408, 35 * 4),
    ],
)
def test_the_guard_catches_a_short_warmup(kind, ds, s, old_warmup):
    """
    Meta-test: con los multiplicadores viejos (Wilder 7n, ADX 14n, MACD 4x) el guard falla.

    Sin esto, un guard que dejara de comparar (tolerancia de mas, rol salteado)
    seguiria verde sin probar nada.
    """
    with pytest.raises(AssertionError, match="WARMUP INSUFICIENTE"):
        assert_warmup_sufficient(kind, ds, s, warmup=old_warmup)


# Peor inicio del barrido exhaustivo sobre el tramo real (docs/research/REFERENCIA_INDICADORES.md,
# seccion PSAR): desde s=861 hacen falta exactamente 153 velas para reengancharse.
_PSAR_WORST_START = 861


def test_psar_warmup_is_measured():
    """
    El warmup del PSAR sale de la medicion sobre BTCUSDT real, no de una heuristica (F1.10, deuda 3).

    1. El maximo de velas entre flips consecutivos del tramo real es menor que
       `_warmup_psar` (seccion 6 del diseño): dentro del warmup siempre hay un flip.
    2. Las rachas solas no alcanzan: desde el peor inicio medido, un warmup del
       doble de la racha maxima todavia falla, y hacen falta exactamente las
       velas de convergencia documentadas (153). Si el calculo cambia y la
       medicion deja de valer, esto falla y hay que volver a medir.
    """
    warmup = WARMUP_OF_KIND["psar"](INDICATOR_SPECS["psar"])
    trend = _full("psar", "btcusdt_1h")["trend"]
    flips = np.flatnonzero(trend[1:] != trend[:-1]) + 1
    longest_run = int(np.diff(flips).max())
    assert flips.size > 100, f"solo {flips.size} flips en el tramo real"
    assert longest_run < warmup, f"racha de {longest_run} velas entre flips, warmup {warmup}"

    measured = _psar._PSAR_MEASURED_CONVERGENCE
    assert warmup == _psar._PSAR_WARMUP_MARGIN * measured
    assert_warmup_sufficient("psar", "btcusdt_1h", _PSAR_WORST_START, warmup=measured)
    for short in (measured - 1, 2 * longest_run):
        with pytest.raises(AssertionError, match="WARMUP INSUFICIENTE"):
            assert_warmup_sufficient("psar", "btcusdt_1h", _PSAR_WORST_START, warmup=short)
