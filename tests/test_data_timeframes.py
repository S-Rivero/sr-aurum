"""
Catalogo de timeframes y el `.gitignore` que tiene que dejar entrar al paquete.
"""

from __future__ import annotations

import re
import shutil
import subprocess
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import pandas as pd
import pytest
from pandas.tseries.frequencies import to_offset

from sr_aurum.data import timeframes as timeframes_mod
from sr_aurum.data.timeframes import (
    BASE_TF,
    DAY_MS,
    TIMEFRAME_ORDER,
    TIMEFRAMES,
    day_ms,
    floor_to_bucket,
    fmt_ms,
    ms_date,
    timeframe_ms,
)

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


@pytest.mark.slow
def test_root_data_dir_is_still_gitignored():
    """Anclar la regla no puede dejar entrar los zips crudos ni las bases."""
    assert _git_check_ignore("data/raw/binance/spot/BTCUSDT/klines/x.zip")
    assert _git_check_ignore("data/external/raw/stooq/xauusd_d.csv")
    assert _git_check_ignore("data/market.db")


@pytest.mark.parametrize(
    "path",
    [
        "raw_local/binance/spot/BTCUSDT/klines/BTCUSDT-1m-2024-01.zip",  # un --raw fuera de /data/
        "raw_local/BTCUSDT-1m-2024-01.zip.CHECKSUM",
        "otra/market.db-journal",
        "otra/market.db-wal",
        "otra/market.db-shm",
        ".env.local",
    ],
)
def test_raw_dumps_and_sqlite_side_files_are_ignored_anywhere(path):
    """A12 del security-reviewer v0.1: no solo bajo /data/."""
    assert _git_check_ignore(path)


def test_env_example_is_not_ignored():
    assert not _git_check_ignore(".env.example")


def _ci_sensitive_patterns() -> tuple[re.Pattern, re.Pattern]:
    """Los dos `grep` del paso de CI que busca archivos sensibles: excluir y detectar."""
    text = (_REPO / ".github" / "workflows" / "tests.yml").read_text(encoding="utf-8")
    line = next(ln for ln in text.splitlines() if "git ls-files | grep" in ln)
    exclude = re.search(r"grep -Ev '([^']+)'", line)
    detect = re.search(r"grep -E '([^']+)'", line)
    assert exclude and detect, line
    return re.compile(exclude.group(1)), re.compile(detect.group(1))


@pytest.mark.parametrize(
    "path,flagged",
    [
        (".env", True),
        (".env.local", True),
        (".env.prod", True),
        ("config/.env.staging", True),
        (".env.example", False),
        ("data/market.db", True),
        ("market.db-wal", True),
        ("market.db-shm", True),
        ("market.db-journal", True),
        ("x.sqlite3", True),
        ("secrets/api.key", True),
        ("src/sr_aurum/data/download.py", False),
        ("docs/.envoy.md", False),
    ],
)
def test_ci_check_flags_env_variants_and_sqlite_side_files(path, flagged):
    """A12: el chequeo de CI (ERE de grep, compatible con re para estos patrones)."""
    exclude, detect = _ci_sensitive_patterns()
    assert (not exclude.search(path) and detect.search(path) is not None) == flagged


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
    # FL4: con un t no alineado ni a la hora, el default de la lista vacia es 1m, no 1d.
    t_031705 = t + 3 * 3_600_000 + 17 * 60_000 + 5_000  # 2024-03-15 03:17:05
    assert floor_to_bucket(t_031705, []) == t + 3 * 3_600_000 + 17 * 60_000  # 03:17:00


def test_floor_to_bucket_rejects_timeframes_without_fixed_duration():
    with pytest.raises(ValueError, match="duracion fija"):
        floor_to_bucket(0, ["1M"])


def test_day_ms_and_ms_date():
    """TF1: `day_ms` es la medianoche UTC en ms; `ms_date` es su inversa por dia."""
    assert day_ms(date(1970, 1, 1)) == 0
    assert day_ms(date(1970, 1, 2)) == DAY_MS
    assert day_ms(date(2024, 3, 15)) == 1_710_460_800_000
    assert day_ms(date(1969, 12, 31)) == -DAY_MS
    for d in (date(1970, 1, 1), date(2000, 2, 29), date(2024, 3, 15)):
        assert ms_date(day_ms(d)) == d
    # Media jornada y el ultimo ms del dia siguen siendo el mismo dia calendario.
    assert ms_date(1_710_460_800_000 + DAY_MS // 2) == date(2024, 3, 15)
    assert ms_date(1_710_460_800_000 + DAY_MS - 1) == date(2024, 3, 15)


def test_fmt_ms_none_is_a_dash():
    """TF4: una serie vacia se muestra como `-`, no como `None`."""
    assert fmt_ms(None) == "-"


class _LocalIsUTCMinus3(datetime):
    """
    `datetime` cuya "hora local" es UTC-3 sin importar la maquina: con `tz=None`,
    `fromtimestamp` devuelve la hora de pared en UTC-3 (como el original en una
    maquina en UTC-3); con `tz` explicita se comporta igual que el original.
    """

    @classmethod
    def fromtimestamp(cls, t, tz=None):
        if tz is None:
            return datetime.fromtimestamp(t, tz=timezone(timedelta(hours=-3))).replace(tzinfo=None)
        return datetime.fromtimestamp(t, tz=tz)


def test_fmt_ms_is_utc_regardless_of_local_zone(monkeypatch):
    """
    TF3: `fmt_ms` formatea en UTC aunque la zona local no lo sea.

    La zona local se fija reemplazando el `datetime` del modulo y no con `TZ` +
    `time.tzset()`, que no existe en Windows. Asi el test es identico en el CI
    (Linux en UTC) y en una maquina fuera de UTC: si `fmt_ms` dependiera de la
    hora local, veria UTC-3 en las dos.
    """
    t = 1_710_460_800_000  # 2024-03-15 00:00 UTC; en UTC-3 seria 2024-03-14 21:00
    assert fmt_ms(t) == "2024-03-15 00:00"
    monkeypatch.setattr(timeframes_mod, "datetime", _LocalIsUTCMinus3)
    assert fmt_ms(t) == "2024-03-15 00:00"
    assert fmt_ms(t + 3 * 3_600_000 + 17 * 60_000) == "2024-03-15 03:17"
