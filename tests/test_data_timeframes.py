"""
Catalogo de timeframes y el `.gitignore` que tiene que dejar entrar al paquete.
"""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pandas as pd
import pytest
from pandas.tseries.frequencies import to_offset

from sr_aurum.data.timeframes import BASE_TF, TIMEFRAME_ORDER, TIMEFRAMES, floor_to_bucket, timeframe_ms

_REPO = Path(__file__).resolve().parent.parent


def _git_check_ignore(path: str) -> bool:
    """True si git ignora `path`. Se salta si no hay git o no hay repo."""
    if shutil.which("git") is None:
        pytest.skip("git no disponible")
    inside = subprocess.run(
        ["git", "rev-parse", "--is-inside-work-tree"], cwd=_REPO, capture_output=True, text=True
    )
    if inside.returncode != 0:
        pytest.skip("no es un repositorio git")
    # --no-index: evalua las reglas aunque el archivo ya este (o no) en el indice.
    res = subprocess.run(["git", "check-ignore", "-q", "--no-index", path], cwd=_REPO)
    if res.returncode not in (0, 1):
        pytest.fail(f"git check-ignore fallo con codigo {res.returncode}")
    return res.returncode == 0


def test_data_package_is_not_gitignored():
    """
    D11: una regla `data/` sin anclar ignora `src/sr_aurum/data/`.

    Localmente todo funciona porque el paquete esta en disco; el CI falla
    recien en el pull request con ModuleNotFoundError.
    """
    assert not _git_check_ignore("src/sr_aurum/data/__init__.py")
    assert not _git_check_ignore("src/sr_aurum/data/timeframes.py")


def test_root_data_dir_is_still_gitignored():
    """Anclar la regla no puede dejar entrar los zips crudos ni las bases."""
    assert _git_check_ignore("data/raw/binance/spot/BTCUSDT/klines/x.zip")
    assert _git_check_ignore("data/external/raw/stooq/xauusd_d.csv")
    assert _git_check_ignore("data/market.db")


def test_order_is_by_granularity():
    assert TIMEFRAME_ORDER[0] == BASE_TF == "1m"
    assert TIMEFRAME_ORDER.index("1m") < TIMEFRAME_ORDER.index("1M")
    fixed = [TIMEFRAMES[tf].ms for tf in TIMEFRAME_ORDER if TIMEFRAMES[tf].ms is not None]
    assert fixed == sorted(fixed)


def test_calendar_timeframes_are_not_resampleable_yet():
    """D12: 3d, 1w y 1M quedan en el catalogo pero sin verificar contra Binance."""
    assert {tf for tf, t in TIMEFRAMES.items() if t.pandas_freq is None} == {"3d", "1w", "1M"}


def test_timeframe_ms():
    assert timeframe_ms("1m") == 60_000
    assert timeframe_ms("4h") == 4 * 3_600_000
    assert timeframe_ms("1d") == 86_400_000


def test_timeframe_ms_unknown_lists_valid():
    with pytest.raises(KeyError, match="Validos"):
        timeframe_ms("1H")


def test_timeframe_ms_month_has_no_fixed_duration():
    with pytest.raises(ValueError, match="duracion fija"):
        timeframe_ms("1M")


_UNIT_MS = {"m": 60_000, "h": 3_600_000, "d": 86_400_000, "w": 604_800_000}


@pytest.mark.parametrize("tf", [t for t in TIMEFRAME_ORDER if TIMEFRAMES[t].ms is not None])
def test_ms_matches_the_duration_in_the_name(tf):
    """Un typo en ms (15m con 5 min) adelanta la alineacion MTF: look-ahead."""
    n, unit = int(tf[:-1]), tf[-1]
    assert TIMEFRAMES[tf].ms == n * _UNIT_MS[unit]


@pytest.mark.parametrize("tf", [t for t in TIMEFRAME_ORDER if TIMEFRAMES[t].pandas_freq is not None])
def test_pandas_freq_matches_ms(tf):
    """
    ms y pandas_freq no pueden desincronizarse: el resampleo agrupa con la
    frecuencia y decide el bucket abierto con ms. Tambien atrapa alias que
    pandas 3 ya no acepta ("12H"). Solo los que tienen frecuencia: los demas
    (3d, 1w, 1M) no se resamplean.
    """
    spec = TIMEFRAMES[tf]
    assert pd.Timedelta(to_offset(spec.pandas_freq)) == pd.Timedelta(milliseconds=spec.ms)


def test_floor_to_bucket_uses_the_coarsest_timeframe():
    t = 1_710_460_800_000  # 2024-03-15 00:00 UTC
    assert floor_to_bucket(t + 5 * 3_600_000 + 17 * 60_000, ["1h", "4h", "15m"]) == t + 4 * 3_600_000
    assert floor_to_bucket(t + 5 * 3_600_000 + 17 * 60_000, ["1d"]) == t
    assert floor_to_bucket(t + 4 * 3_600_000, ["4h"]) == t + 4 * 3_600_000  # ya alineado, no cambia


def test_floor_to_bucket_is_at_least_one_minute():
    t = 1_710_460_800_000
    assert floor_to_bucket(t + 59_999, []) == t
    assert floor_to_bucket(t + 59_999, ["1m"]) == t


def test_floor_to_bucket_rejects_timeframes_without_fixed_duration():
    with pytest.raises(ValueError, match="duracion fija"):
        floor_to_bucket(0, ["1M"])
