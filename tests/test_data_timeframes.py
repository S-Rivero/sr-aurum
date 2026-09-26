"""
Catalogo de timeframes y el `.gitignore` que tiene que dejar entrar al paquete.
"""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest

from sr_aurum.data.timeframes import BASE_TF, TIMEFRAME_ORDER, TIMEFRAMES, timeframe_ms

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
    assert {tf for tf, t in TIMEFRAMES.items() if not t.resample_ok} == {"3d", "1w", "1M"}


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
