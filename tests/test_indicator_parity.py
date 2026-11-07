"""
Paridad: cada `_calc_*` reproduce exactamente su fixture congelado.

QUE PRUEBA ESTO Y QUE NO
------------------------
Estos fixtures son un guard de REGRESION. Prueban que un cambio no movio
ningun numero sin que se note. NO prueban que los numeros esten bien: eso lo
prueba `test_indicator_reference.py` contra TA-Lib.

Origen: en la Fase 0 eran la salida del motor de Aurum (motor viejo -> plugins
de Aurum -> estos CSV -> sr-aurum, sin referencia externa en ningun eslabon).
En la Fase 1, cuando la referencia externa discrepo, gano la referencia: se
corrigio el `_calc_*` y despues se regenero el fixture con
`fixtures/indicators/generate.py` (EMA, MACD, RSI, ATR y SRSI en el paso 12,
ADX en el 13, BB en el 14; el commit de cada paso anota cuanto cambio).

REGLA DE PRECEDENCIA: cuando un fixture discrepe con una fuente de verdad
externa, GANA LA REFERENCIA EXTERNA. El fixture se regenera, solo despues de
que el `_calc_*` pase la referencia, y se anota el cambio. Un fixture nunca le
gana a una fuente de verdad; solo sirve para que un cambio no pase
desapercibido.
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
