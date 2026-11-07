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
oscilador en vez de contra el punto.

SRSI: el mismo `atol` (paso 17). `k` y `d` son `rolling().mean()` de un
estocastico que se clava en 0 (o en 100) en las rachas; la suma movil de pandas
acumula residuo de float y donde la serie completa da `k = 0` la cargada desde
`s` da `k ~ 1e-13` (o al reves). Con `atol=0` eso nunca coincide (rtol sobre 0
es 0): con el criterio literal, sobre el store real la "necesidad" llega al
largo de la serie, y no es convergencia sino ruido de float. Con
`RTOL * mediana(|rol|)` (~5e-3 sobre una escala 0-100) el peor inicio pide 196
velas. En el resto de los roles, `atol=0`.

LOS MULTIPLICADORES SALEN DE ACA
--------------------------------
Los `_warmup_*` de los EWM (ema, macd, rsi, atr, srsi, adx) se agrandaron en
el paso 11 hasta que este test pasa con margen (decisiones del paso 11, D1).
`KNOWN_WORST_STARTS` fija los peores inicios medidos con un barrido exhaustivo
de `s` sobre los dos datasets: hypothesis explora, pero la regresion en esos
puntos no depende de que la encuentre.

En el paso 17 se re-midio con el store real (10 series spot/perp, 1h/4h/1d,
todos los `s`; docs/research/REFERENCIA_INDICADORES.md, "Warmup medido con el
store real"). Los peores casos reales estan en `REAL_DATASETS`: recortes
versionados en `tests/fixtures/binance/warmup-*.csv` (procedencia en
`warmup_sources.json`), con historia suficiente antes del peor `s` para que la
necesidad medida sobre el recorte sea la de la serie completa. Los tests no
leen `data/`. EMA paso de 5n a 6n, MACD de 6x a 7x y PSAR de 306 a 330 con
margen 1,2x. Con el margen subido a 1,5x (Santi, 2026-10-02) y la misma
medicion: EMA 8n, MACD 9x, RSI 19n, ATR 18n, ADX 23n, PSAR 413; SRSI sin
cambio (300).

EL MARGEN ES UN DATO, NO UN COMENTARIO
--------------------------------------
"Alcanza" especifica el piso, no el valor: cualquier warmup entre la necesidad
medida y el actual pasa el guard de suficiencia, y el margen que justifican los
docstrings se podia comer en un refactor (REDISEÑO DE TESTS del mutation
testing v0.6). Por eso, ademas:

- Kinds recursivos (`MEASURED_NEED`): la necesidad medida en su peor `s` es
  exacta (con `need` alcanza, con `need - 1` falla) y el warmup del plugin es
  `>= MARGEN_MINIMO * need`. `MARGEN_MINIMO` es un literal de aca, no sale de
  ninguna constante del plugin. Si el calculo cambia y mueve la necesidad, la
  medicion falla y hay que volver a medir. Si el peor caso real es mayor que
  el que se reproduce en un recorte (MACD: 195 contra 177), el margen se
  afirma tambien sobre ese dato literal (`UNPINNED_WORST_NEED`).
- Ventanas rolling (`WINDOW_KINDS`): la necesidad es exacta por construccion,
  `period - 1`, y no hay convergencia que proteger con un margen
  multiplicativo. Se afirma `need == period - 1` (con `need` alcanza, con
  `need - 1` falla) y `warmup >= need + 1`.

Lo mismo por regla, para los indicadores de su pipeline con el spec canonico.

Toda comparacion cubre al menos `MIN_COMPARED` puntos: un inicio con
`s + warmup` cerca o despues del final del dataset no compara nada y pasaria
igual.
"""

from __future__ import annotations

import hashlib
import json
from functools import cache

import numpy as np
import pandas as pd
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

import sr_aurum.rules  # noqa: F401  -- auto-registro
from sr_aurum.rules import _adx, _atr, _bb, _ema, _macd, _psar, _rsi, _sma, _srsi, _volume, _williams_r
from sr_aurum.rules.rule_classes import INDICATOR_CALC_CATALOG, RULES_SINGLETONS, IndicatorRule

from .conftest import (
    BINANCE_FIXTURES,
    INDICATOR_SPECS,
    load_binance_ohlcv,
    load_btc_1h_reference,
    load_ohlcv,
    params_for,
)

RTOL = 1e-4
# Puntos que cada comparacion tiene que cubrir como minimo (valores finitos de
# la serie completa desde `s + warmup`). Si `s + warmup` pasa el final del
# dataset la comparacion queda vacia y el guard pasa sin probar nada: con PSAR
# 413 le paso al inicio fijo (psar, synthetic, 105), 518 > 500 filas. 20 y no
# 1: el error de convergencia es maximo en el primer punto comparado, asi que
# uno alcanza para atrapar un warmup corto en ese `s`, pero un caso con 1 o 2
# puntos esta pegado al final del dataset y queda vacio con cualquier cambio
# chico de warmup o de datos; 20 deja holgura y es ~1/4 del caso fijo mas
# chico (80 puntos, adx synthetic 98), asi que no obliga a sacar ninguno sano.
MIN_COMPARED = 20
# Roles con atol a la escala del propio rol (ver docstring): osciladores con
# signo que cruzan el cero (MACD) y medias moviles que se clavan en 0 (SRSI).
SCALED_ATOL_ROLES = {("macd", "line"), ("macd", "signal"), ("macd", "hist"), ("srsi", "k"), ("srsi", "d")}
DATASETS = {"synthetic": load_ohlcv, "btcusdt_1h": load_btc_1h_reference}

# Recortes del store real con los peores inicios medidos en el paso 17 (ver
# docstring y `warmup_sources.json`). No entran al barrido de hypothesis: fijan
# puntos, no exploran.
REAL_DATASETS = {
    "solusdt_perp_4h": "warmup-usdm_perp-SOLUSDT-4h-2022-11-06.csv",
    "xrpusdt_spot_1d": "warmup-spot-XRPUSDT-1d-2025-01-12.csv",
    "btcusdt_spot_4h": "warmup-spot-BTCUSDT-4h-2019-10-25.csv",
    "paxgusdt_spot_1h_2024": "warmup-spot-PAXGUSDT-1h-2024-04-13.csv",
    "paxgusdt_spot_1h_2025": "warmup-spot-PAXGUSDT-1h-2025-10-17.csv",
    "ethusdt_perp_1h": "warmup-usdm_perp-ETHUSDT-1h-2022-06-14.csv",
}
WARMUP_SOURCES = BINANCE_FIXTURES / "warmup_sources.json"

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
    "sma": lambda s: _sma._warmup_sma({"sma_period": s["period"]}),
}

KINDS = sorted(INDICATOR_SPECS)


def _spec(kind: str, params: tuple = ()) -> dict:
    """Spec de calculo: el canonico del kind, o los `params` que arma una regla."""
    return {**(dict(params) or INDICATOR_SPECS[kind]), "kind": kind, "timeframe": "1h"}


@cache
def _data(ds: str) -> pd.DataFrame:
    if ds in REAL_DATASETS:
        return load_binance_ohlcv(BINANCE_FIXTURES / REAL_DATASETS[ds])
    return DATASETS[ds]()


@cache
def _full(kind: str, ds: str, params: tuple = ()) -> dict[str, np.ndarray]:
    result = INDICATOR_CALC_CATALOG[kind](_data(ds).copy(), _spec(kind, params))
    return {rol: np.asarray(v, dtype=float) for rol, v in result.items()}


def _atol(kind: str, rol: str, full: np.ndarray) -> float:
    if (kind, rol) not in SCALED_ATOL_ROLES:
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
    fulls = _full(kind, ds, params)
    compared = min(int(np.isfinite(full[s + warmup :]).sum()) for full in fulls.values())
    if compared < MIN_COMPARED:
        raise AssertionError(
            f"COMPARACION VACIA en {kind}{what} [{ds}]: cargando desde s={s} con warmup={warmup} "
            f"quedan {compared} puntos finitos que comparar (dataset de {len(df)} filas), "
            f"minimo {MIN_COMPARED}. El caso no prueba nada: moverlo o sacarlo."
        )
    truncated = INDICATOR_CALC_CATALOG[kind](df.iloc[s:].copy(), _spec(kind, params))
    for rol, full in fulls.items():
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


@pytest.mark.slow
@pytest.mark.parametrize("ds", sorted(DATASETS))
@pytest.mark.parametrize("kind", KINDS)
@settings(max_examples=40, deadline=None)
@given(data=st.data())
def test_warmup_is_sufficient(kind, ds, data):
    """El valor en t no depende de cuanta historia se cargo antes de las `warmup` velas."""
    warmup = WARMUP_OF_KIND[kind](INDICATOR_SPECS[kind])
    n = len(_data(ds))
    assert n - warmup > 50, f"{kind} [{ds}]: el dataset es corto para su warmup ({warmup})"
    s = data.draw(st.integers(min_value=1, max_value=n - warmup - MIN_COMPARED), label="s")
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
    # El peor del paso 15 en el sintetico era s=105 (necesidad 69), pero con PSAR
    # 413 (margen 1,5x) s + warmup = 518 supera las 500 filas y no comparaba
    # nada. Lo reemplaza el peor de los inicios que dejan MIN_COMPARED puntos
    # (barrido de s en [1, 67]): s=8, necesidad 33.
    ("psar", "synthetic", 8),
    # Paso 17: peores inicios reales del store (s es la fila en el recorte; la
    # fecha y la procedencia estan en warmup_sources.json).
    ("ema", "solusdt_perp_4h", 398),
    ("macd", "xrpusdt_spot_1d", 600),
    ("rsi", "btcusdt_spot_4h", 600),
    ("atr", "paxgusdt_spot_1h_2024", 600),
    ("srsi", "paxgusdt_spot_1h_2024", 601),
    ("adx", "paxgusdt_spot_1h_2025", 600),
    ("psar", "ethusdt_perp_1h", 600),
]


@pytest.mark.parametrize(("kind", "ds", "s"), KNOWN_WORST_STARTS)
def test_warmup_is_sufficient_at_known_worst_starts(kind, ds, s):
    """Los peores inicios conocidos, fijos: la estabilidad no depende de la suerte de hypothesis."""
    assert_warmup_sufficient(kind, ds, s)


# Margen minimo del warmup sobre la necesidad medida de un kind recursivo.
# Decision del usuario (arreglo del mutation testing v0.6): 1,2 en el paso 17,
# 1,5 desde el 2026-10-02 (Santi). Literal a proposito: no se deriva de ningun
# multiplicador de los plugins.
MARGEN_MINIMO = 1.5

# kind recursivo -> (dataset, peor s, velas que hacen falta desde ese s). Peor
# caso real del paso 17: barrido de todos los s sobre 10 series del store en
# 1h/4h/1d, fijado en un recorte que reproduce la necesidad de la serie
# completa (con `need` alcanza y con `need - 1` falla, en el recorte y en la
# serie completa). Hasta el paso 17 eran los peores de BTCUSDT-1h-reference
# (ema 72, macd 173, rsi 146, atr 137, srsi 190, adx 198, psar 153).
#
# MACD: el maximo del store es 195 (XRPUSDT spot 1h, 2025-02-02) con el `atol`
# escalado a la mediana de TODA la serie (2022-2026). En un recorte de 2025 la
# mediana del oscilador es mayor y la necesidad cae a 171: no se reproduce
# fuera de la serie completa. Se fija el peor caso que si se reproduce, 177
# (XRPUSDT spot 1d). Con margen 1,5x exige 8x: 7x = 245 < 1,5 x 177 = 265,5.
# El 9x del plugin sale del 195 (1,5 x 195 = 292,5 > 8x = 280): eso lo fija
# `UNPINNED_WORST_NEED`.
MEASURED_NEED = {
    "ema": ("solusdt_perp_4h", 398, 100),  # 2022-11-06 08:00
    "macd": ("xrpusdt_spot_1d", 600, 177),  # 2025-01-12
    "rsi": ("btcusdt_spot_4h", 600, 171),  # 2019-10-25 00:00
    "atr": ("paxgusdt_spot_1h_2024", 600, 165),  # 2024-04-13 19:00
    "srsi": ("paxgusdt_spot_1h_2024", 601, 196),  # 2024-04-13 20:00
    "adx": ("paxgusdt_spot_1h_2025", 600, 210),  # 2025-10-17 08:00
    "psar": ("ethusdt_perp_1h", 600, 275),  # 2022-06-14 01:00
}

# Peor caso real medido en el paso 17 que es MAYOR que la necesidad fijada en
# el recorte y no se puede reproducir en uno: dato literal, sin medicion en el
# test. Fuente: docs/research/REFERENCIA_INDICADORES.md, tabla del paso 17
# (macd 1h, XRPUSDT spot, inicio 2025-02-02 20:00) y "MACD 195 no esta fijado,
# 177 si": depende del `atol` escalado a la mediana de TODA la serie
# (2022-2026), y en cualquier recorte la necesidad cae a 171. El margen se
# afirma tambien sobre este numero: con 177, 8x (280 >= 265,5) pasaba aunque
# sobre 195 deja 1,44x. En los demas kinds el peor caso real de la tabla es el
# fijado en `MEASURED_NEED`.
UNPINNED_WORST_NEED = {"macd": 195}


def _margin_need(kind: str) -> int:
    """Necesidad sobre la que se exige el margen: el peor caso real, fijado o literal."""
    return max(MEASURED_NEED[kind][2], UNPINNED_WORST_NEED.get(kind, 0))


def test_real_worst_cases_match_their_sources():
    """
    Cada caso real fijado aca es el que dice `warmup_sources.json`: mismo
    archivo, misma fila, misma fecha del peor inicio y misma necesidad, y el
    CSV versionado es el que se genero (sha256).
    """
    sources = json.loads(WARMUP_SOURCES.read_text(encoding="utf-8"))
    assert set(sources) == set(REAL_DATASETS.values())
    ds_of = {f: ds for ds, f in REAL_DATASETS.items()}
    listed = {}
    for name, meta in sources.items():
        data = _data(ds_of[name])
        assert hashlib.sha256((BINANCE_FIXTURES / name).read_bytes()).hexdigest() == meta["sha256"], name
        assert len(data) == meta["rows"], name
        assert str(data.index[0])[:16] == meta["first_open_time"], name
        assert str(data.index[-1])[:16] == meta["last_open_time"], name
        for w in meta["worst_starts"]:
            assert str(data.index[w["s"]])[:16] == w["open_time"], (name, w)
            listed[w["kind"]] = (ds_of[name], w["s"], w["need"])
    assert listed == MEASURED_NEED
    real = {(k, ds, s) for k, ds, s in KNOWN_WORST_STARTS if ds in REAL_DATASETS}
    assert real == {(k, ds, s) for k, (ds, s, _) in MEASURED_NEED.items()}


# Ventanas rolling: la necesidad es exacta, period - 1 velas antes del primer valor.
WINDOW_KINDS = {"bb", "volume", "williams_r", "sma"}
_WINDOW_STARTS = (1, 7, 100, 333)


def _window_need(spec: dict) -> int:
    return int(spec["period"]) - 1


def test_every_kind_is_recursive_or_window():
    """Un kind nuevo tiene que declarar como se mide su warmup: necesidad + margen, o ventana exacta."""
    assert set(MEASURED_NEED) | WINDOW_KINDS == set(KINDS)
    assert not set(MEASURED_NEED) & WINDOW_KINDS


@pytest.mark.parametrize("kind", sorted(MEASURED_NEED))
def test_recursive_warmup_need_is_measured(kind):
    """La necesidad fijada es exacta en su peor s: con `need` alcanza, con `need - 1` no."""
    ds, s, need = MEASURED_NEED[kind]
    assert_warmup_sufficient(kind, ds, s, warmup=need)
    with pytest.raises(AssertionError, match="WARMUP INSUFICIENTE"):
        assert_warmup_sufficient(kind, ds, s, warmup=need - 1)


@pytest.mark.parametrize("kind", sorted(MEASURED_NEED))
def test_recursive_warmup_keeps_the_minimum_margin(kind):
    """
    El warmup del plugin deja al menos MARGEN_MINIMO x la necesidad medida (la
    del recorte, o la de `UNPINNED_WORST_NEED` si el peor caso real es mayor).
    """
    need = _margin_need(kind)
    warmup = WARMUP_OF_KIND[kind](INDICATOR_SPECS[kind])
    assert warmup >= MARGEN_MINIMO * need, (
        f"{kind}: warmup {warmup} < MARGEN_MINIMO ({MARGEN_MINIMO}) x necesidad medida ({need}) "
        f"= {MARGEN_MINIMO * need:g}"
    )


@pytest.mark.parametrize("s", _WINDOW_STARTS)
@pytest.mark.parametrize("ds", sorted(DATASETS))
@pytest.mark.parametrize("kind", sorted(WINDOW_KINDS))
def test_window_warmup_need_is_exact(kind, ds, s):
    """
    Ventana rolling: hacen falta exactamente period - 1 velas (con eso alcanza,
    con una menos no), y el warmup del plugin es al menos need + 1.
    """
    need = _window_need(INDICATOR_SPECS[kind])
    assert_warmup_sufficient(kind, ds, s, warmup=need)
    with pytest.raises(AssertionError, match="WARMUP INSUFICIENTE"):
        assert_warmup_sufficient(kind, ds, s, warmup=need - 1)
    warmup = WARMUP_OF_KIND[kind](INDICATOR_SPECS[kind])
    assert warmup >= need + 1, f"{kind}: warmup {warmup} < necesidad exacta {need} + 1"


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


def _rule_margin_cases() -> list:
    """(regla, kind, warmup) por indicador del pipeline que usa el spec canonico del kind."""
    cases = []
    for name in INDICATOR_RULES:
        rule = RULES_SINGLETONS[name]
        cfg = params_for(rule)
        warmup = int(rule._warmup_func(cfg))
        for entry in rule._pipeline_indicators_func(cfg):
            kind = entry["kind"]
            params = {k: v for k, v in entry.items() if k not in ("kind", "timeframe", "cols")}
            if params == INDICATOR_SPECS[kind]:
                cases.append(pytest.param(name, kind, warmup, id=f"{name}-{kind}"))
    return cases


RULE_MARGIN_CASES = _rule_margin_cases()


def test_every_indicator_rule_is_in_the_rule_margin():
    """Con PARAM_POOL, toda IndicatorRule tiene al menos un indicador con el spec canonico."""
    assert {p.values[0] for p in RULE_MARGIN_CASES} == set(INDICATOR_RULES)


@pytest.mark.parametrize(("rule_name", "kind", "warmup"), RULE_MARGIN_CASES)
def test_rule_warmup_keeps_the_minimum_margin(rule_name, kind, warmup):
    """
    El warmup de la REGLA respeta el mismo margen que el del kind: MARGEN_MINIMO
    x la necesidad medida (recursivos) o necesidad exacta + 1 (ventanas).
    """
    if kind in WINDOW_KINDS:
        need = _window_need(INDICATOR_SPECS[kind])
        assert warmup >= need + 1, (
            f"regla {rule_name}: warmup {warmup} < necesidad exacta de {kind} ({need}) + 1"
        )
    else:
        need = _margin_need(kind)
        assert warmup >= MARGEN_MINIMO * need, (
            f"regla {rule_name}: warmup {warmup} < MARGEN_MINIMO ({MARGEN_MINIMO}) x necesidad "
            f"medida de {kind} ({need}) = {MARGEN_MINIMO * need:g}"
        )


@pytest.mark.parametrize(
    ("kind", "ds", "s", "old_warmup"),
    [
        ("rsi", "synthetic", 6, 14 * 7),
        # Con la siembra SMA (paso 12), s=1554 ya pasa con 14n; el peor inicio re-medido
        # (s=1555) pide 198 velas y 14n = 196 sigue sin alcanzar.
        ("adx", "btcusdt_1h", 1555, 14 * 14),
        ("macd", "btcusdt_1h", 1408, 35 * 4),
        # Paso 17, sobre los peores casos reales: los multiplicadores de antes del
        # paso 11 (EMA 4n, MACD 4x, Wilder 7n), el ADX 14n y un PSAR por rachas
        # (2 x la racha maxima del recorte, 46) fallan.
        ("ema", "solusdt_perp_4h", 398, 21 * 4),
        ("macd", "xrpusdt_spot_1d", 600, 35 * 4),
        ("rsi", "btcusdt_spot_4h", 600, 14 * 7),
        ("adx", "paxgusdt_spot_1h_2025", 600, 14 * 14),
        ("psar", "ethusdt_perp_1h", 600, 2 * 46),
    ],
)
def test_the_guard_catches_a_short_warmup(kind, ds, s, old_warmup):
    """
    Meta-test: con warmups viejos o cortos (Wilder 7n, ADX 14n, MACD 4x, EMA 4n,
    PSAR por rachas) el guard falla, tambien sobre los recortes reales.

    Sin esto, un guard que dejara de comparar (tolerancia de mas, rol salteado)
    seguiria verde sin probar nada. Los multiplicadores del paso 11 (EMA 5n,
    MACD 6x), los del margen 1,2x del paso 17 (EMA 6n, MACD 7x, RSI y ATR
    15n, ADX 20n) y los PSAR 306 y 330 no estan aca: alcanzan para la
    necesidad pero no dejan el margen, y los atrapan
    `test_recursive_warmup_keeps_the_minimum_margin` y
    `test_psar_warmup_is_measured`.
    """
    with pytest.raises(AssertionError, match="WARMUP INSUFICIENTE"):
        assert_warmup_sufficient(kind, ds, s, warmup=old_warmup)


def test_the_guard_rejects_an_empty_comparison():
    """
    Meta-test: un caso que deja menos de MIN_COMPARED puntos falla en vez de
    pasar sin comparar nada. (psar, synthetic, 105) con PSAR 413 no deja
    ninguno (518 > 500 filas); con MIN_COMPARED puntos justos pasa y con uno
    menos no.
    """
    with pytest.raises(AssertionError, match="COMPARACION VACIA"):
        assert_warmup_sufficient("psar", "synthetic", 105)
    warmup = WARMUP_OF_KIND["psar"](INDICATOR_SPECS["psar"])
    s = len(_data("synthetic")) - warmup - MIN_COMPARED
    assert_warmup_sufficient("psar", "synthetic", s)
    with pytest.raises(AssertionError, match="COMPARACION VACIA"):
        assert_warmup_sufficient("psar", "synthetic", s + 1)


# Peor inicio real del PSAR (paso 17): ETHUSDT perp 1h, 2022-06-14 01:00, fila
# 600 del recorte. Desde ahi hacen falta exactamente 275 velas para reengancharse.
_PSAR_WORST = ("ethusdt_perp_1h", 600)


def test_psar_warmup_is_measured():
    """
    El warmup del PSAR sale de la medicion sobre el store real, no de una heuristica (F1.10, deuda 3).

    1. El maximo de velas entre flips consecutivos del recorte real es menor que
       `_warmup_psar` (seccion 6 del diseño): dentro del warmup siempre hay un flip.
    2. Las rachas solas no alcanzan: desde el peor inicio medido, un warmup del
       doble de la racha maxima todavia falla, y hacen falta exactamente las
       velas de convergencia documentadas (275). Si el calculo cambia y la
       medicion deja de valer, esto falla y hay que volver a medir.
    3. La constante del plugin es la medicion (`MEASURED_NEED`, escrita aca) y el
       warmup deja al menos `MARGEN_MINIMO` sobre ella: 413 >= 1,5 x 275. El
       330 del paso 17 (1,2 x 275) y el 306 del paso 15 (2 x 153) fallan. No
       se compara contra `_PSAR_WARMUP_MARGIN * medido`: eso es tautologico
       ante un cambio del margen del plugin (PS14 del mutation testing v0.6).
    """
    warmup = WARMUP_OF_KIND["psar"](INDICATOR_SPECS["psar"])
    ds, worst_start = _PSAR_WORST
    trend = _full("psar", ds)["trend"]
    flips = np.flatnonzero(trend[1:] != trend[:-1]) + 1
    longest_run = int(np.diff(flips).max())
    assert flips.size > 100, f"solo {flips.size} flips en el recorte real"
    assert longest_run < warmup, f"racha de {longest_run} velas entre flips, warmup {warmup}"

    assert MEASURED_NEED["psar"][:2] == _PSAR_WORST
    measured = MEASURED_NEED["psar"][2]
    assert _psar._PSAR_MEASURED_CONVERGENCE == measured, "la constante del plugin no es la medicion"
    assert warmup >= MARGEN_MINIMO * measured, (
        f"psar: warmup {warmup} < MARGEN_MINIMO ({MARGEN_MINIMO}) x {measured}"
    )
    assert_warmup_sufficient("psar", ds, worst_start, warmup=measured)
    for short in (measured - 1, 2 * longest_run):
        with pytest.raises(AssertionError, match="WARMUP INSUFICIENTE"):
            assert_warmup_sufficient("psar", ds, worst_start, warmup=short)
