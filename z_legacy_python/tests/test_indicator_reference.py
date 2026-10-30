"""
Verificacion de los indicadores contra una referencia externa: TA-Lib (F1.10, D1).

QUE PRUEBA ESTO
---------------
Que la matematica de cada `_calc_*` coincide con TA-Lib, con `rtol=1e-9,
atol=1e-9`, desde el primer indice valido de la referencia (`first_valid` en
`fixtures/reference/meta.json`) y solo donde la referencia es finita. Se
compara sobre el OHLCV sintetico y sobre 2.000 velas reales de BTCUSDT 1h.

A diferencia de los fixtures de paridad (`test_indicator_parity.py`), aca SI
hay una fuente de verdad externa. Regla de precedencia (`CLAUDE.md` seccion 4):
cuando discrepan, gana la referencia y el que se corrige es el `_calc_*`.

Los CSV de referencia los escribe `fixtures/reference/generate.py`, corrido
una vez en una maquina con TA-Lib. Este modulo NO importa `talib`: el CI no lo
tiene y no tiene por que (D1).

LAS DISCREPANCIAS CONOCIDAS SON XFAIL ESTRICTOS
-----------------------------------------------
Cada `(kind, rol, dataset)` que hoy no coincide lleva
`xfail(strict=True, reason="F1.10: <deuda>")`. Estricto a proposito: cuando la
correccion llegue, el test pasa, el xfail se reporta como XPASS y la suite
FALLA hasta que alguien saque el marcador (seccion 10, punto 15). Asi la deuda
queda escrita como tests y no se puede cerrar sin que se note. Al cierre de
la Fase 1 `XFAIL` esta vacia: las cuatro discrepancias (siembra de los EWM,
ADX, desviacion de Bollinger y flip del PSAR) se corrigieron en los pasos 12
a 15.

Los tres casos que no encajan en el molde general (D1):
- PSAR: exacto desde el primer flip comun (la inicializacion no importa
  despues del primer flip).
- VWAP rolling: sin referencia externa; contra un loop naive escrito aca.
- OBV: salvo offset (TA-Lib arranca en volume[0], sr-aurum en 0).
"""

from __future__ import annotations

import hashlib
import json
import re
from functools import cache

import numpy as np
import pandas as pd
import pytest

import sr_aurum.rules  # noqa: F401  -- auto-registro
from sr_aurum.rules._helpers import _apply_ewm, _apply_wilder_sum
from sr_aurum.rules.rule_classes import INDICATOR_CALC_CATALOG

from .conftest import INDICATOR_SPECS, REFERENCE_FIXTURES, load_btc_1h_reference, load_ohlcv

META = json.loads((REFERENCE_FIXTURES / "meta.json").read_text(encoding="utf-8"))
DATASETS = {"synthetic": load_ohlcv, "btcusdt_1h": load_btc_1h_reference}
RTOL = ATOL = 1e-9
MIN_COMPARED = 50

# Roles con criterio propio (D1); el resto va por test_matches_external_reference.
SPECIAL_ROLES = {("psar", "psar"), ("psar", "trend"), ("volume", "obv"), ("volume", "vwap")}

# (kind, rol, dataset) -> razon. Todo lo que no esta aca tiene que coincidir.
XFAIL: dict[tuple[str, str, str], str] = {}
# ema, rsi, srsi, macd y atr salieron en el paso 12 (siembra SMA de _apply_ewm y TR sin la primera vela);
# adx en el paso 13 (siembra de Wilder por suma y empate de DM; empate: test_adx_dm_tie_cancels_both);
# bb en el paso 14 (desviacion poblacional, ddof=0; guard: test_bb_uses_population_std);
# psar en el paso 15 (SAR acotado en la vela del flip; flip al tocar: test_psar_flips_on_touch).


def _reference_roles(kind: str) -> list[str]:
    return sorted(META["kinds"][kind]["calls"])


def _params(kinds_roles):
    """pytest.param por (kind, rol, dataset), con el xfail estricto si corresponde."""
    out = []
    for kind, rol in kinds_roles:
        for ds in DATASETS:
            reason = XFAIL.get((kind, rol, ds))
            marks = [pytest.mark.xfail(strict=True, reason=reason)] if reason else []
            out.append(pytest.param(kind, rol, ds, marks=marks, id=f"{kind}-{rol}-{ds}"))
    return out


GENERIC = [(k, r) for k in sorted(META["kinds"]) for r in _reference_roles(k) if (k, r) not in SPECIAL_ROLES]


@cache
def _data(ds: str) -> pd.DataFrame:
    return DATASETS[ds]()


@cache
def _ours(kind: str, ds: str) -> dict[str, np.ndarray]:
    spec = {**INDICATOR_SPECS[kind], "kind": kind, "timeframe": "1h"}
    result = INDICATOR_CALC_CATALOG[kind](_data(ds).copy(), spec)
    return {rol: np.asarray(series, dtype=float) for rol, series in result.items()}


@cache
def _reference(kind: str, ds: str) -> pd.DataFrame:
    return pd.read_csv(
        REFERENCE_FIXTURES / ds / f"{kind}.csv", index_col="timestamp", float_precision="round_trip"
    )


def _ref(kind: str, rol: str, ds: str) -> np.ndarray:
    return _reference(kind, ds)[rol].to_numpy(dtype=float)


def _first_common_flip(ours_trend: np.ndarray, ref_trend: np.ndarray) -> int:
    """Primer indice donde las dos series de tendencia cambian de signo en la misma vela y al mismo lado."""
    valid = np.isfinite(ref_trend)
    for i in range(1, len(ref_trend)):
        if not (valid[i] and valid[i - 1]):
            continue
        both_flip = ours_trend[i] != ours_trend[i - 1] and ref_trend[i] != ref_trend[i - 1]
        if both_flip and ours_trend[i] == ref_trend[i]:
            return i
    raise AssertionError("no hay ningun flip comun entre sr-aurum y TA-Lib")


def _compared(kind: str, rol: str, ds: str) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """(indices, sr-aurum, referencia) de los puntos que entran a la comparacion."""
    got, ref = _ours(kind, ds)[rol], _ref(kind, rol, ds)
    if kind == "psar":
        start = _first_common_flip(_ours("psar", ds)["trend"], _ref("psar", "trend", ds))
    else:
        start = META["kinds"][kind]["first_valid"][rol]
    if (kind, rol) == ("volume", "obv"):
        got, ref = got - got[start], ref - ref[start]
    idx = np.arange(len(ref))
    mask = (idx >= start) & np.isfinite(ref)
    return idx[mask], got[mask], ref[mask]


def _assert_matches(kind: str, rol: str, ds: str) -> None:
    idx, got, ref = _compared(kind, rol, ds)
    assert np.isfinite(got).all(), f"{kind}.{rol} [{ds}]: sr-aurum da no finito donde TA-Lib da un numero"
    close = np.isclose(got, ref, rtol=RTOL, atol=ATOL)
    if not close.all():
        bad = np.flatnonzero(~close)
        diff = np.abs(got - ref)
        raise AssertionError(
            f"{kind}.{rol} [{ds}]: {bad.size} de {idx.size} puntos fuera de rtol={RTOL}, atol={ATOL}. "
            f"Primero en i={idx[bad[0]]} (sr-aurum={got[bad[0]]!r}, TA-Lib={ref[bad[0]]!r}); "
            f"max abs diff={diff.max():.6g} en i={idx[diff.argmax()]}."
        )


# ---------------------------------------------------------------------------
# Cobertura y reproducibilidad del fixture
# ---------------------------------------------------------------------------


def test_every_registered_kind_has_a_reference_fixture():
    """Un indicador nuevo sin referencia no pasa silenciosamente, y cada rol esta cubierto."""
    registered = set(INDICATOR_CALC_CATALOG)
    covered = set(META["kinds"])
    assert registered == covered, (
        f"Sin referencia: {sorted(registered - covered)}. "
        f"Referencia sin indicador: {sorted(covered - registered)}."
    )
    for kind in sorted(registered):
        declared = set(META["kinds"][kind]["calls"]) | set(META["kinds"][kind]["no_reference"])
        assert declared == set(_ours(kind, "synthetic")), (
            f"{kind}: los roles de meta.json no son los del calculo"
        )
        for ds in DATASETS:
            path = REFERENCE_FIXTURES / ds / f"{kind}.csv"
            assert path.exists(), f"falta {path}"
            assert sorted(_reference(kind, ds).columns) == _reference_roles(kind), f"{kind} [{ds}]: columnas"
            assert len(_reference(kind, ds)) == len(_data(ds)), f"{kind} [{ds}]: largo distinto al dataset"


def test_reference_meta_pins_talib_version_and_call():
    """La version de TA-Lib, la llamada exacta por rol, el spec y las entradas quedan fijadas."""
    assert re.fullmatch(r"\d+\.\d+\.\d+", META["talib_version"]), META["talib_version"]
    for kind, entry in META["kinds"].items():
        # El spec con el que se llamo a TA-Lib es el canonico: si cambia uno, se regenera.
        assert entry["spec"] == INDICATOR_SPECS[kind], f"{kind}: spec de la referencia distinto al canonico"
        for rol, call in entry["calls"].items():
            assert "talib." in call, f"{kind}.{rol}: la llamada no nombra la funcion de TA-Lib: {call!r}"
            fv = entry["first_valid"][rol]
            assert isinstance(fv, int) and fv >= 0, f"{kind}.{rol}: first_valid invalido {fv!r}"
            for ds in DATASETS:
                ref = _ref(kind, rol, ds)
                # first_valid es el medido sobre la salida, no uno ajustado a mano (seccion 10, punto 3).
                assert np.isfinite(ref[fv]) and not np.isfinite(ref[:fv]).any(), (
                    f"{kind}.{rol} [{ds}]: first_valid"
                )
    for ds, info in META["datasets"].items():
        path = REFERENCE_FIXTURES.parents[2] / info["source"]
        # CRLF normalizado a LF, como en generate.py: el hash es del contenido, no del checkout.
        content = path.read_bytes().replace(b"\r\n", b"\n")
        assert hashlib.sha256(content).hexdigest() == info["sha256"], f"{ds}: la entrada cambio"
        assert info["rows"] == len(_data(ds))
    assert set(META["datasets"]) == set(DATASETS)


# ---------------------------------------------------------------------------
# Comparacion
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(("kind", "rol", "ds"), _params(GENERIC))
def test_matches_external_reference(kind, rol, ds):
    """El rol coincide con TA-Lib desde first_valid, donde la referencia es finita."""
    _assert_matches(kind, rol, ds)


@pytest.mark.parametrize(("kind", "rol", "ds"), _params([("psar", "psar"), ("psar", "trend")]))
def test_psar_matches_after_first_flip(kind, rol, ds):
    """PSAR exacto desde el primer flip comun (D1): antes, cada uno inicializa como quiere."""
    _assert_matches(kind, rol, ds)


@pytest.mark.parametrize(("kind", "rol", "ds"), _params([("volume", "obv")]))
def test_obv_matches_up_to_offset(kind, rol, ds):
    """OBV salvo una constante: se compara obv - obv[first_valid] de los dos lados (D1)."""
    _assert_matches(kind, rol, ds)


@pytest.mark.parametrize("ds", sorted(DATASETS))
def test_vwap_matches_naive_loop(ds):
    """
    VWAP rolling contra un calculo naive independiente: SIN referencia externa (D1).

    Suma de tp*vol sobre suma de vol con un loop explicito, no con `rolling`.
    """
    period = INDICATOR_SPECS["volume"]["period"]
    df = _data(ds)
    high, low, close, vol = (df[c].to_numpy(dtype=float) for c in ("high", "low", "close", "volume"))
    expected = np.full(len(df), np.nan)
    for t in range(period - 1, len(df)):
        num = den = 0.0
        for j in range(t - period + 1, t + 1):
            tp = (high[j] + low[j] + close[j]) / 3
            num += tp * vol[j]
            den += vol[j]
        expected[t] = num / den
    got = _ours("volume", ds)["vwap"]
    assert np.array_equal(np.isnan(got), np.isnan(expected)), "vwap: patron de NaN distinto al del loop"
    mask = np.isfinite(expected)
    assert mask.sum() > MIN_COMPARED
    np.testing.assert_allclose(got[mask], expected[mask], rtol=RTOL, atol=ATOL, err_msg=f"vwap [{ds}]")


@pytest.mark.parametrize(
    ("kind", "rol", "ds"),
    [
        pytest.param(k, r, ds, id=f"{k}-{r}-{ds}")
        for k in sorted(META["kinds"])
        for r in _reference_roles(k)
        for ds in DATASETS
    ],
)
def test_reference_is_not_vacuous(kind, rol, ds):
    """Cada comparacion mira mas de 50 puntos: un first_valid mal puesto no deja un test verde vacio."""
    idx, _, _ = _compared(kind, rol, ds)
    assert idx.size > MIN_COMPARED, f"{kind}.{rol} [{ds}]: solo {idx.size} puntos comparados"


def test_xfail_table_names_real_cases():
    """Cada entrada de XFAIL corresponde a un caso parametrizado: un marcador huerfano no queda escondido."""
    cases = {(k, r, ds) for k in META["kinds"] for r in _reference_roles(k) for ds in DATASETS}
    assert set(XFAIL) <= cases, sorted(set(XFAIL) - cases)
    assert all(reason.startswith("F1.10: ") for reason in XFAIL.values())


# ---------------------------------------------------------------------------
# ADX: empate exacto de DM (paso 13)
# ---------------------------------------------------------------------------


def _ints(text: str) -> list[int]:
    return [int(x) for x in text.split()]


# 40 velas con precios enteros (aritmetica exacta en float). Velas normales:
# high = close + 2, low = close - 2. En las velas 8 y 20 la vela se abre 3 de
# cada lado respecto de la anterior: up_move == down_move == 3 > 0, el empate
# exacto que ninguno de los dos datasets de referencia tiene. La 8 cae en la
# siembra del suavizado, la 20 despues del primer DI.
_TIE_CLOSE = _ints(
    "100 102 101 104 103 106 105 103 107 108 106 109 111 110 112 111 113 112 114 116"
    " 115 117 116 118 117 119 121 120 122 121 123 125 124 126 125 127 126 128 130 129"
)
_TIE_HIGH = _ints(
    "102 104 103 106 105 108 107 105 108 110 108 111 113 112 114 113 115 114 116 118"
    " 121 119 118 120 119 121 123 122 124 123 125 127 126 128 127 129 128 130 132 131"
)
_TIE_LOW = _ints(
    "98 100 99 102 101 104 103 101 98 106 104 107 109 108 110 109 111 110 112 114"
    " 111 115 114 116 115 117 119 118 120 119 121 123 122 124 123 125 124 126 128 127"
)
_TIES = (8, 20)

# Valores de TA-Lib 0.8.1 para estas velas, copiados a mano (este modulo no importa talib):
#   H, L, C = (np.array(x, dtype=float) for x in (_TIE_HIGH, _TIE_LOW, _TIE_CLOSE))
#   talib.PLUS_DI(H, L, C, 14)[i], talib.MINUS_DI(H, L, C, 14)[i], talib.ADX(H, L, C, 14)[i]
# (indice -> (di_plus, di_minus, adx); adx es NaN antes de la vela 27).
_TIE_TALIB = {
    14: (26.266195524146053, 12.249705535924617, np.nan),
    19: (27.79302135684607, 11.374178995789658, np.nan),
    20: (23.51561254115077, 9.623667135879801, np.nan),
    21: (22.05354295326899, 9.025321206398067, np.nan),
    27: (23.0895793774687, 10.128653206797807, 37.94404841659587),
    28: (24.855309222104257, 9.46406064973341, 38.437124871416174),
    39: (26.09874274795643, 10.509661689261893, 41.48060556121071),
}


def _tie_adx() -> dict[str, np.ndarray]:
    close, high, low = (np.array(x, dtype=float) for x in (_TIE_CLOSE, _TIE_HIGH, _TIE_LOW))
    df = pd.DataFrame(
        {"open": close, "high": high, "low": low, "close": close, "volume": 1.0},
        index=pd.date_range("2024-01-01", periods=len(close), freq="h"),
    )
    result = INDICATOR_CALC_CATALOG["adx"](df, {"period": 14, "kind": "adx", "timeframe": "1h"})
    return {rol: np.asarray(series, dtype=float) for rol, series in result.items()}


def test_adx_dm_tie_cancels_both():
    """
    Empate exacto de DM (up_move == down_move > 0): Wilder y TA-Lib anulan los dos.

    En la vela del empate ningun DM suma, asi que los dos DM suavizados decaen
    por el mismo factor y DI+ y DI- caen en la misma proporcion. Si sobreviviera
    uno (el codigo de Aurum dejaba dm_plus), ese DI caeria menos. Ademas, los
    tres roles coinciden con TA-Lib en las velas de `_TIE_TALIB`.
    """
    high, low = np.array(_TIE_HIGH), np.array(_TIE_LOW)
    for t in _TIES:
        assert high[t] - high[t - 1] == low[t - 1] - low[t] > 0, f"vela {t}: no es un empate"

    got = _tie_adx()
    t = _TIES[1]
    plus_ratio = got["di_plus"][t] / got["di_plus"][t - 1]
    minus_ratio = got["di_minus"][t] / got["di_minus"][t - 1]
    assert np.isclose(plus_ratio, minus_ratio, rtol=1e-12, atol=0), (
        f"vela {t}: DI+ cae x{plus_ratio!r} y DI- x{minus_ratio!r}; con el empate anulado caen igual"
    )

    for i, expected in _TIE_TALIB.items():
        for rol, exp in zip(("di_plus", "di_minus", "adx"), expected, strict=True):
            if np.isnan(exp):
                assert np.isnan(got[rol][i]), f"{rol}[{i}]: TA-Lib da NaN, sr-aurum {got[rol][i]!r}"
            else:
                assert np.isclose(got[rol][i], exp, rtol=RTOL, atol=ATOL), (
                    f"{rol}[{i}]: sr-aurum={got[rol][i]!r}, TA-Lib={exp!r}"
                )


# ---------------------------------------------------------------------------
# ADX: velas planas, 0/0 (paso 18)
# ---------------------------------------------------------------------------


def _adx_of(high: list[float], low: list[float], close: list[float]) -> dict[str, np.ndarray]:
    h, lo, c = (np.array(x, dtype=float) for x in (high, low, close))
    df = pd.DataFrame(
        {"open": c, "high": h, "low": lo, "close": c, "volume": 1.0},
        index=pd.date_range("2024-01-01", periods=len(c), freq="h"),
    )
    result = INDICATOR_CALC_CATALOG["adx"](df, {"period": 14, "kind": "adx", "timeframe": "1h"})
    return {rol: np.asarray(series, dtype=float) for rol, series in result.items()}


def _assert_matches_talib(got: dict[str, np.ndarray], expected: dict[int, tuple]) -> None:
    for i, exp in expected.items():
        for rol, e in zip(("di_plus", "di_minus", "adx"), exp, strict=True):
            if np.isnan(e):
                assert np.isnan(got[rol][i]), f"{rol}[{i}]: TA-Lib da NaN, sr-aurum {got[rol][i]!r}"
            else:
                assert np.isclose(got[rol][i], e, rtol=RTOL, atol=ATOL), (
                    f"{rol}[{i}]: sr-aurum={got[rol][i]!r}, TA-Lib={e!r}"
                )


# 30 velas totalmente planas (OHLC = 100: TR, DM+ y DM- son 0, el TR suavizado
# es 0) y despues 10 velas que suben 2 por vela con rango 2.
_FLAT_HIGH = [100.0] * 30 + [100.0 + 2 * k for k in range(1, 11)]
_FLAT_LOW = [100.0] * 30 + [98.0 + 2 * k for k in range(1, 11)]
_FLAT_CLOSE = [100.0] * 30 + [99.0 + 2 * k for k in range(1, 11)]
# Valores de TA-Lib 0.8.1, copiados a mano (este modulo no importa talib):
#   H, L, C = (np.array(x, dtype=float) for x in (_FLAT_HIGH, _FLAT_LOW, _FLAT_CLOSE))
#   talib.PLUS_DI(H, L, C, 14)[i], talib.MINUS_DI(H, L, C, 14)[i], talib.ADX(H, L, C, 14)[i]
# Con TR suavizado 0, TA-Lib da DI = 0 (no 0/0); con DI+ + DI- = 0, DX = 0. Por
# eso el ADX arranca en la vela 27 como siempre, con 0, y no se corre hasta que
# haya 14 DX "validos".
_FLAT_TALIB = {
    13: (np.nan, np.nan, np.nan),
    14: (0.0, 0.0, np.nan),
    26: (0.0, 0.0, np.nan),
    27: (0.0, 0.0, 0.0),
    29: (0.0, 0.0, 0.0),
    30: (100.0, 0.0, 7.142857142857143),
    31: (79.41176470588235, 0.0, 13.775510204081632),
    39: (68.26042712870208, 0.0, 52.340095663996),
}


def test_adx_flat_candles_give_zero_like_talib_not_nan():
    """
    Velas totalmente planas: el TR suavizado es 0 y DI = DM_s / TR_s es 0/0.
    TA-Lib devuelve DI = 0 y DX = 0; un NaN ahi correria la siembra del ADX
    hasta 14 velas despues del fin del tramo plano.
    """
    _assert_matches_talib(_adx_of(_FLAT_HIGH, _FLAT_LOW, _FLAT_CLOSE), _FLAT_TALIB)


def test_adx_box_without_directional_movement_gives_zero_dx():
    """
    High y low fijos (102/98) y el cierre oscilando adentro: TR > 0 pero DM+ =
    DM- = 0, asi que DI+ = DI- = 0 y DX es 0/0. TA-Lib 0.8.1 (mismo comando que
    `_FLAT_TALIB`, con estas velas) da DI 0 desde la vela 14 y ADX 0 desde la 27.
    """
    n = 40
    got = _adx_of([102.0] * n, [98.0] * n, [100.0 + (i % 2) for i in range(n)])
    _assert_matches_talib(got, {13: (np.nan,) * 3, 14: (0.0, 0.0, np.nan), 27: (0.0,) * 3, 39: (0.0,) * 3})


# "Solo el cero exacto": 20 velas con movimiento y despues un tramo largo sin
# movimiento. El suavizado de Wilder decae (x 13/14 por vela) sin llegar nunca
# a 0, asi que el cociente sigue valiendo: TA-Lib no usa un epsilon.
_MOVE_CLOSE = [100.0 + (k * 7 % 5) + 0.5 * k for k in range(20)]
_MOVE_HIGH = [c + 1.0 + 0.5 * (k % 3) for k, c in enumerate(_MOVE_CLOSE)]
_MOVE_LOW = [c - 1.0 - 0.5 * (k % 2) for k, c in enumerate(_MOVE_CLOSE)]
# Valores de TA-Lib 0.8.1, copiados a mano (este modulo no importa talib), con
# el mismo comando que `_FLAT_TALIB` sobre las velas de cada test.
#
# 400 velas totalmente planas (OHLC = ultimo cierre) despues del movimiento:
# TR, DM+ y DM- suavizados decaen juntos, y DI = DM_s / TR_s queda constante.
_DECAY_FLAT_TALIB = {
    19: (42.73890505342802, 23.531115231475855, np.nan),
    20: (42.73890505342802, 23.531115231475855, np.nan),
    27: (42.738905053428034, 23.53111523147586, 27.106848908173763),
    100: (42.73890505342807, 23.531115231475887, 28.97573597302873),
    300: (42.73890505342812, 23.53111523147586, 28.98413149315625),
    419: (42.738905053428184, 23.531115231475887, 28.98413149622564),
}
# 600 velas con el high y el low de la ultima vela con movimiento: el TR no
# decae y los DI si, hasta ~1e-18, pero DX = |DI+ - DI-| / (DI+ + DI-) no cambia.
_DECAY_BOX_TALIB = {
    19: (42.73890505342802, 23.531115231475855, np.nan),
    20: (40.2739478013063, 22.17396316902062, np.nan),
    27: (25.99975744627564, 14.3149031940317, 27.106848908173763),
    100: (0.13269662547019012, 0.0730598872587773, 28.97573597302873),
    419: (7.181604784836839e-12, 3.95403601303443e-12, 28.98413149622564),
    619: (2.6259401726884123e-18, 1.4457857710029577e-18, 28.984131496225995),
}


def test_adx_smoothed_tr_that_decays_without_reaching_zero_keeps_the_quotient():
    """
    AX5: despues del movimiento, 400 velas planas. El TR suavizado baja de 1e-9
    a unas 330 velas de empezar el tramo pero nunca es 0: DI sigue siendo DM_s / TR_s,
    como en TA-Lib. Con un epsilon en lugar del cero exacto DI caeria a 0 y el
    ADX se iria a ~100.
    """
    n = 400
    last = _MOVE_CLOSE[-1]
    got = _adx_of(_MOVE_HIGH + [last] * n, _MOVE_LOW + [last] * n, _MOVE_CLOSE + [last] * n)
    _assert_matches_talib(got, _DECAY_FLAT_TALIB)
    for rol in ("di_plus", "di_minus"):
        tail = got[rol][20:]
        assert np.allclose(tail, tail[0], rtol=RTOL, atol=0.0), f"{rol} no queda constante en el tramo plano"


def test_adx_di_sum_that_decays_without_reaching_zero_keeps_the_dx():
    """
    AX9: despues del movimiento, 600 velas con el mismo high y low. DI+ + DI-
    decae hasta ~4e-18 sin ser 0: DX sigue siendo el cociente y el ADX queda en
    ~28,98, como en TA-Lib. Con un epsilon DX caeria a 0 y el ADX con el.
    """
    n = 600
    got = _adx_of(
        _MOVE_HIGH + [_MOVE_HIGH[-1]] * n,
        _MOVE_LOW + [_MOVE_LOW[-1]] * n,
        _MOVE_CLOSE + [_MOVE_CLOSE[-1]] * n,
    )
    _assert_matches_talib(got, _DECAY_BOX_TALIB)
    # Los DI de la cola son menores que ATOL: lo que se afirma de ellos es que
    # no son 0 (el caso es "decae sin llegar a 0"), y del ADX que no se mueve.
    assert 0.0 < got["di_plus"][-1] + got["di_minus"][-1] < 1e-17
    assert np.allclose(got["adx"][300:], got["adx"][300], rtol=1e-6, atol=0.0)


# ---------------------------------------------------------------------------
# BB: desviacion poblacional (paso 14)
# ---------------------------------------------------------------------------


def test_bb_uses_population_std():
    """
    Las bandas usan la desviacion POBLACIONAL (ddof=0), como TA-Lib y TradingView.

    Ventana de 8 cierres 2 4 4 4 5 5 7 9: media 5, suma de cuadrados de los
    desvios 32. Poblacional: sqrt(32 / 8) = 2 exacto. Muestral: sqrt(32 / 7) =
    2.138... Con std=2: upper = 5 + 2*2 = 9, lower = 5 - 2*2 = 1, width =
    (9 - 1) / 5 = 1.6, y el ultimo cierre (9) cae justo en la banda: pctb = 1.
    Si alguien vuelve al default de pandas (ddof=1), upper da 9.277... y falla.
    """
    close = np.array([2, 4, 4, 4, 5, 5, 7, 9], dtype=float)
    df = pd.DataFrame(
        {"open": close, "high": close, "low": close, "close": close, "volume": 1.0},
        index=pd.date_range("2024-01-01", periods=len(close), freq="h"),
    )
    got = INDICATOR_CALC_CATALOG["bb"](df, {"period": 8, "std": 2.0, "kind": "bb", "timeframe": "1h"})
    last = {rol: float(series.iloc[-1]) for rol, series in got.items()}
    expected = {"middle": 5.0, "upper": 9.0, "lower": 1.0, "width": 1.6, "pctb": 1.0}
    for rol, exp in expected.items():
        assert np.isclose(last[rol], exp, rtol=1e-12, atol=1e-12), (
            f"bb.{rol}: sr-aurum={last[rol]!r}, poblacional={exp!r} (con ddof=1 no coincide)"
        )


# ---------------------------------------------------------------------------
# PSAR: flip al tocar el SAR (paso 15)
# ---------------------------------------------------------------------------

# 16 velas con precios enteros. En la vela 12 el SAR bajista queda acotado al
# maximo de la vela 11 (49); en la vela 13 el maximo vuelve a ser 49: toca el
# SAR sin cruzarlo. Ninguno de los dos datasets de referencia tiene ese caso.
_TOUCH_HIGH = _ints("50 49 52 51 50 48 46 43 45 44 46 49 48 49 51 49")
_TOUCH_LOW = _ints("48 46 50 49 47 45 43 41 42 41 44 46 45 46 48 45")
_TOUCH = 13

# talib.SAREXT(H, L, 0, 0, 0.02, 0.02, 0.2, 0.02, 0.02, 0.2) de TA-Lib 0.8.1 para
# estas velas, copiado a mano (con signo: negativo es tendencia bajista). Desde
# la vela 2, el primer flip comun; antes cada uno inicializa como quiere (D1).
_TOUCH_TALIB = [
    46.0,
    46.0,
    46.12,
    -52.0,
    -51.86,
    -51.5056,
    -50.875264,
    -50.282748160000004,
    -49.7257832704,
    -49.202236274176,
    -49.0,
    41.0,
    41.16,
    41.553599999999996,
]


def test_psar_flips_on_touch():
    """
    TA-Lib da vuelta el SAR cuando el precio lo TOCA (`high >= sar`), no solo cuando lo cruza.

    Con `high > sar` la vela 13 seguiria bajista y el flip llegaria una vela
    tarde, con otro SAR. Ademas, desde el primer flip comun, psar y trend
    coinciden con TA-Lib en todas las velas.
    """
    high, low = np.array(_TOUCH_HIGH, dtype=float), np.array(_TOUCH_LOW, dtype=float)
    df = pd.DataFrame(
        {"open": high, "high": high, "low": low, "close": low, "volume": 1.0},
        index=pd.date_range("2024-01-01", periods=len(high), freq="h"),
    )
    spec = {**INDICATOR_SPECS["psar"], "kind": "psar", "timeframe": "1h"}
    got = {rol: np.asarray(s, dtype=float) for rol, s in INDICATOR_CALC_CATALOG["psar"](df, spec).items()}

    assert got["psar"][_TOUCH - 1] == high[_TOUCH] == 49.0, "el caso ya no es un toque exacto"
    assert got["trend"][_TOUCH - 1] == -1 and got["trend"][_TOUCH] == 1, "no da vuelta al tocar el SAR"

    expected = np.array(_TOUCH_TALIB)
    start = len(high) - len(expected)
    np.testing.assert_array_equal(got["trend"][start:], np.sign(expected))
    np.testing.assert_allclose(got["psar"][start:], np.abs(expected), rtol=RTOL, atol=ATOL)


def _psar_of(high_text: str, low_text: str) -> tuple[np.ndarray, np.ndarray, dict[str, np.ndarray]]:
    """PSAR canonico de sr-aurum sobre velas enteras (open = high, close = low: el SAR no los usa)."""
    high, low = np.array(_ints(high_text), dtype=float), np.array(_ints(low_text), dtype=float)
    df = pd.DataFrame(
        {"open": high, "high": high, "low": low, "close": low, "volume": 1.0},
        index=pd.date_range("2024-01-01", periods=len(high), freq="h"),
    )
    spec = {**INDICATOR_SPECS["psar"], "kind": "psar", "timeframe": "1h"}
    got = {rol: np.asarray(s, dtype=float) for rol, s in INDICATOR_CALC_CATALOG["psar"](df, spec).items()}
    return high, low, got


def _assert_psar_matches_talib(got: dict[str, np.ndarray], talib_signed: list[float]) -> None:
    """Las ultimas velas coinciden con el SAREXT con signo de TA-Lib (negativo = bajista)."""
    expected = np.array(talib_signed)
    start = len(got["psar"]) - len(expected)
    np.testing.assert_array_equal(got["trend"][start:], np.sign(expected))
    np.testing.assert_allclose(got["psar"][start:], np.abs(expected), rtol=RTOL, atol=ATOL)


# Espejo de _TOUCH_*: en la vela 11 el SAR alcista queda acotado al minimo de la
# vela 10 (52); en la vela 12 el minimo vuelve a ser 52: toca el SAR sin cruzarlo.
# Velas buscadas con un paseo aleatorio de enteros, en scratch, hasta que
# `low <= sar` y `low < sar` dieran series distintas despues del primer flip comun.
_TOUCH_BEAR_HIGH = "51 54 55 53 54 53 57 58 58 56 55 56 54 57 57 59"
_TOUCH_BEAR_LOW = "51 53 52 52 51 53 54 57 54 54 52 53 52 53 56 58"
_TOUCH_BEAR = 12

# talib.SAREXT(H, L, 0, 0, 0.02, 0.02, 0.2, 0.02, 0.02, 0.2) de TA-Lib 0.8.1 para
# estas velas, desde la vela 4 (primer flip comun), copiado a mano con repr.
_TOUCH_BEAR_TALIB = [
    -55.0,
    -54.92,
    51.0,
    51.12,
    51.395199999999996,
    51.659392,
    51.91301632,
    52.0,
    -58.0,
    -57.88,
    -57.7624,
    52.0,
]


def test_psar_flips_bearish_on_touch():
    """
    Espejo de test_psar_flips_on_touch: el flip BAJISTA se dispara cuando el
    minimo TOCA el SAR (`low <= sar`), no solo cuando lo cruza.

    Con `low < sar` (PS1 del mutation testing v0.6) la vela 12 seguiria
    alcista y el flip llegaria tarde, con otro SAR. Desde el primer flip
    comun, psar y trend coinciden con TA-Lib en todas las velas.
    """
    _, low, got = _psar_of(_TOUCH_BEAR_HIGH, _TOUCH_BEAR_LOW)

    assert got["psar"][_TOUCH_BEAR - 1] == low[_TOUCH_BEAR] == 52.0, "el caso ya no es un toque exacto"
    assert got["trend"][_TOUCH_BEAR - 1] == 1 and got["trend"][_TOUCH_BEAR] == -1, (
        "no da vuelta al tocar el SAR"
    )
    _assert_psar_matches_talib(got, _TOUCH_BEAR_TALIB)


# Flips sobre una vela envolvente: la vela que da vuelta el SAR tambien marca
# un extremo nuevo, mas alla del `ep` de la racha que termina. El SAR nuevo es
# ese extremo de la propia vela (la cota con `high[i]` / `low[i]`), no el `ep`.
# Velas buscadas en scratch como _TOUCH_BEAR_*, hasta que sacar `high[i]` (o
# `low[i]`) de la cota diera otra serie. Valores de TA-Lib: la misma llamada
# SAREXT de 0.8.1, desde el primer flip comun, copiados con repr.
_ENGULF_CASES = {
    # Racha alcista desde la vela 8 con ep = 49; la vela 9 toca el SAR y hace maximo 50.
    "bearish": (
        "50 50 49 48 47 48 49 49 49 50 51 52 50 52 49 50",
        "48 48 47 46 46 47 49 47 46 46 49 48 49 49 48 48",
        9,
        [
            -50.0,
            -50.0,
            -50.0,
            -49.76,
            -49.5344,
            -49.322336,
            -49.12299584,
            46.0,
            -50.0,
            46.0,
            46.0,
            46.24,
            46.470400000000005,
            46.691584000000006,
            46.90392064,
        ],
    ),
    # Racha bajista desde la vela 6 con ep = 45; la vela 8 toca el SAR y hace minimo 44.
    "bullish": (
        "48 47 46 46 48 48 45 47 48 44 44 44 43 40 40 39",
        "48 46 45 45 46 46 45 45 44 44 41 42 39 38 38 39",
        8,
        [
            45.0,
            45.0,
            -48.0,
            -48.0,
            44.0,
            -48.0,
            -48.0,
            -47.72,
            -47.4512,
            -46.944128,
            -46.22859776,
            -45.5703099392,
        ],
    ),
}


@pytest.mark.parametrize("side", sorted(_ENGULF_CASES))
def test_psar_flip_on_engulfing_candle_is_bounded_by_it(side):
    """
    En el flip sobre una vela envolvente, el SAR nuevo es el extremo de esa vela:
    `psar[i] == high[i]` al pasar a bajista, `psar[i] == low[i]` al pasar a alcista.

    Sin `high[i]` en la cota (PS4) o sin cota (PS5), el flip bajista toma el
    `ep` de la racha; sin `low[i]` (PS8) o sin cota (PS9), el alcista. Ninguno
    de los dos datasets de referencia tiene el flip alcista envolvente, y el
    bajista aparece una sola vez en BTCUSDT 1h.
    """
    high_text, low_text, i, talib_signed = _ENGULF_CASES[side]
    high, low, got = _psar_of(high_text, low_text)

    if side == "bearish":
        assert got["trend"][i - 1] == 1 and got["trend"][i] == -1, f"la vela {i} no es un flip bajista"
        assert high[i] > high[i - 1], f"la vela {i} no es envolvente"
        assert got["psar"][i] == high[i] == 50.0, "el SAR del flip no es el maximo de la vela"
    else:
        assert got["trend"][i - 1] == -1 and got["trend"][i] == 1, f"la vela {i} no es un flip alcista"
        assert low[i] < low[i - 1], f"la vela {i} no es envolvente"
        assert got["psar"][i] == low[i] == 44.0, "el SAR del flip no es el minimo de la vela"
    _assert_psar_matches_talib(got, talib_signed)


# ---------------------------------------------------------------------------
# Siembra con exactamente `period` valores validos (EW6 del mutation testing v0.6)
# ---------------------------------------------------------------------------


def _seed_expected(func: str, values: np.ndarray, period: int) -> float:
    """El valor de la siembra, escrito desde la definicion (no desde el codigo)."""
    if func == "wilder_sum":
        # TA-Lib: suma de los primeros period - 1, y en el siguiente S = S - S/n + x; escala de promedio.
        prior_sum = values[: period - 1].sum()
        return (prior_sum - prior_sum / period + values[period - 1]) / period
    return values[:period].mean()  # SMA de los primeros `period` valores


@pytest.mark.parametrize("lead_nan", [0, 3], ids=["sin_nan", "con_nan_iniciales"])
@pytest.mark.parametrize("func", ["ewm", "ewm_wilder", "wilder_sum"])
@pytest.mark.parametrize("period", [14, 21])
def test_seed_with_exactly_period_valid_values(func, period, lead_nan):
    """
    Con exactamente `period` valores validos, la siembra existe: el ultimo
    indice tiene valor (la SMA en `_apply_ewm`, la siembra por suma en
    `_apply_wilder_sum`) y todo lo anterior es NaN. Con uno menos, todo NaN.

    Es la carga minima: una regla evaluada en la primera vela posible tiene que
    ver su valor, no NaN (EW6: `valid.size > period` en vez de `>=`). Las
    series de la referencia son largas y no ven el borde.
    """
    apply = {
        "ewm": lambda s, p: _apply_ewm(s, p),
        "ewm_wilder": lambda s, p: _apply_ewm(s, p, wilder=True),
        "wilder_sum": _apply_wilder_sum,
    }[func]
    values = np.arange(1, period + 1, dtype=float) ** 1.5  # no lineal: la SMA no es el valor del medio
    series = pd.Series(np.concatenate([np.full(lead_nan, np.nan), values]))

    got = apply(series, period).to_numpy()
    assert np.isnan(got[:-1]).all(), f"{func}: valor antes de la siembra"
    assert np.isclose(got[-1], _seed_expected(func, values, period), rtol=1e-12, atol=0), (
        f"{func}: con exactamente {period} valores validos el ultimo indice da {got[-1]!r}"
    )

    short = apply(series.iloc[:-1], period).to_numpy()
    assert np.isnan(short).all(), f"{func}: con {period - 1} valores validos no hay siembra"
