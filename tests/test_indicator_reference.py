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
queda escrita como tests y no se puede cerrar sin que se note.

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
from sr_aurum.rules.rule_classes import INDICATOR_CALC_CATALOG

from .conftest import INDICATOR_SPECS, REFERENCE_FIXTURES, load_btc_1h_reference, load_ohlcv

META = json.loads((REFERENCE_FIXTURES / "meta.json").read_text(encoding="utf-8"))
DATASETS = {"synthetic": load_ohlcv, "btcusdt_1h": load_btc_1h_reference}
RTOL = ATOL = 1e-9
MIN_COMPARED = 50

# Roles con criterio propio (D1); el resto va por test_matches_external_reference.
SPECIAL_ROLES = {("psar", "psar"), ("psar", "trend"), ("volume", "obv"), ("volume", "vwap")}

_SEED = "F1.10: siembra de EWM (TA-Lib siembra con la SMA del periodo; _apply_ewm arranca en el primer valor)"
_SEED_TR = f"{_SEED}; ademas TR en la primera vela (TA-Lib no tiene TR sin cierre previo)"
_SEED_MACD = f"{_SEED}. Referencia con EMA separadas, no talib.MACD (decisiones del paso 11)"
# Paso 13. El empate exacto de DM no aparece en ninguno de los dos datasets: lo cubre un test dedicado alla.
_SEED_ADX = "F1.10: siembra de Wilder por suma y TR de la primera vela (paso 13)"
_DDOF = "F1.10: ddof de BB (TA-Lib usa desviacion poblacional, ddof=0; _calc_bb usa la muestral de pandas)"
# TA-Lib acota el SAR del flip con los extremos de esa vela y la anterior; _calc_psar deja el ep.
_PSAR_FLIP = "F1.10: SAR acotado en la vela del flip (paso 15)"

# (kind, rol, dataset) -> razon. Todo lo que no esta aca tiene que coincidir.
XFAIL: dict[tuple[str, str, str], str] = {}
for _ds in DATASETS:
    XFAIL[("ema", "ema", _ds)] = _SEED
    XFAIL[("rsi", "rsi", _ds)] = _SEED
    for _rol in ("k", "d"):
        XFAIL[("srsi", _rol, _ds)] = f"{_SEED} (en el RSI base)"
    for _rol in ("line", "signal", "hist"):
        XFAIL[("macd", _rol, _ds)] = _SEED_MACD
    XFAIL[("atr", "atr", _ds)] = _SEED_TR
    for _rol in ("adx", "di_plus", "di_minus"):
        XFAIL[("adx", _rol, _ds)] = _SEED_ADX
    for _rol in ("upper", "lower", "width", "pctb"):
        XFAIL[("bb", _rol, _ds)] = _DDOF
XFAIL[("psar", "psar", "btcusdt_1h")] = _PSAR_FLIP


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
        assert hashlib.sha256(path.read_bytes()).hexdigest() == info["sha256"], f"{ds}: la entrada cambio"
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
