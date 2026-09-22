"""
Paridad del port: el codigo portado se comporta igual que el original de Aurum.

QUE PRUEBA ESTO Y QUE NO
------------------------
Estos fixtures son un guard de REGRESION DEL PORT. Prueban que mover el codigo
de Aurum a sr-aurum no cambio ningun numero. NO prueban que los numeros esten
bien: la cadena de evidencia es

    motor viejo de Aurum -> plugins de Aurum -> estos CSV -> sr-aurum

y en ningun eslabon hay una referencia externa. Nadie comparo esto contra
TradingView, talib ni pandas_ta.

REGLA DE PRECEDENCIA (Fase 1): cuando se agregue la verificacion contra
referencia externa y discrepe con estos fixtures, GANA LA REFERENCIA EXTERNA.
El fixture se regenera y se anota el cambio. Un fixture nunca le gana a una
fuente de verdad; solo sirve para que un cambio no pase desapercibido.

Sospechas concretas ya identificadas, a resolver en Fase 1:
  - _apply_ewm arranca la recursion en el primer valor; TradingView y talib
    siembran con una SMA del periodo. Afecta a EMA, MACD, RSI, ATR, ADX, SRSI.
  - _calc_adx resuelve el empate exacto de DM a favor de dm_plus; Wilder anula
    los dos.
  - El warmup del PSAR es un 300 sin justificacion escrita.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

import sr_aurum.rules  # noqa: F401  -- auto-registro
from sr_aurum.rules.rule_classes import INDICATOR_CALC_CATALOG

from .conftest import FIXTURES, INDICATOR_SPECS

KINDS = sorted(INDICATOR_SPECS)


def test_every_registered_kind_has_a_fixture():
    """Un indicador nuevo sin fixture de paridad no pasa silenciosamente."""
    registered = set(INDICATOR_CALC_CATALOG)
    covered = set(INDICATOR_SPECS)
    assert registered == covered, (
        f"Sin fixture: {sorted(registered - covered)}. Fixture sin indicador: {sorted(covered - registered)}."
    )


@pytest.mark.parametrize("kind", KINDS)
def test_matches_frozen_fixture(kind, ohlcv):
    """Cada _calc_ reproduce exactamente la salida congelada de Aurum."""
    expected = pd.read_csv(FIXTURES / f"{kind}.csv", index_col="timestamp", parse_dates=True)

    spec = {**INDICATOR_SPECS[kind], "kind": kind, "timeframe": "1h"}
    result = INDICATOR_CALC_CATALOG[kind](ohlcv.copy(), spec)

    assert sorted(result) == sorted(expected.columns), f"{kind}: cambiaron los roles de salida"

    for rol in expected.columns:
        got = np.asarray(result[rol], dtype=float)
        exp = expected[rol].to_numpy(dtype=float)
        assert np.array_equal(np.isnan(got), np.isnan(exp)), f"{kind}.{rol}: cambio el patron de NaN"
        mask = ~np.isnan(exp)
        np.testing.assert_allclose(got[mask], exp[mask], rtol=1e-12, atol=0.0, err_msg=f"{kind}.{rol}")


@pytest.mark.parametrize("kind", KINDS)
def test_fixture_is_not_vacuous(kind, ohlcv):
    """
    El fixture tiene valores finitos de verdad.

    Sin esto, un indicador que devolviera NaN en toda la serie pasaria la
    comparacion de arriba sin comparar nada.
    """
    spec = {**INDICATOR_SPECS[kind], "kind": kind, "timeframe": "1h"}
    result = INDICATOR_CALC_CATALOG[kind](ohlcv.copy(), spec)
    for rol, series in result.items():
        finite = np.isfinite(np.asarray(series, dtype=float)).sum()
        assert finite > 50, f"{kind}.{rol}: solo {finite} valores finitos en {len(ohlcv)} velas"
