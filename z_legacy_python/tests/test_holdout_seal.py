"""
Sello del holdout (EXPLORATORIO_DISENO.md, seccion 3): tests (1) a (6).

(1) Un rango que toca el corte levanta `HoldoutViolation` sin delegar, en
    velas, externas y funding; `end == cutoff` pasa.
(2) Lo devuelto cierra en el corte o antes (cada timeframe, cada barra
    externa, cada evento de funding), y la verificacion posterior atrapa a un
    cargador que se pase.
(3) `holdout.yaml` ausente, mal formado o sin UTC explicita es error.
(4) El archivo versionado carga y su corte es 2023-10-01T00:00:00Z.
(5) Estatico: nada fuera de `research/holdout.py` nombra los cargadores de
    `data`, `sqlite3` ni los fixtures.
(6) `known_exposure` coincide con los recortes posteriores al corte que listan
    `sources.json` y `warmup_sources.json`.
(7) Los cargadores exactos (FASE_2_DISENO.md, paso 7): el OHLCV entero del
    cache y las velas diarias exactas de una serie externa respetan el corte,
    y la verificacion posterior los cubre.

Bases sinteticas en `tmp_path`: ningun dato real.
"""

from __future__ import annotations

import json
import re
import sqlite3
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

import pandas as pd
import pytest

import sr_aurum.research.holdout as holdout_mod
from sr_aurum.data.candles import SCALE, Candle, insert_candles
from sr_aurum.data.external import DailyBar, insert_daily
from sr_aurum.data.funding import FundingEvent, insert_funding
from sr_aurum.data.manifest import ExternalSeries
from sr_aurum.data.schema import open_external_db, open_market_db
from sr_aurum.data.timeframes import DAY_MS, timeframe_ms
from sr_aurum.domain.series import ExactBars
from sr_aurum.research.holdout import (
    HOLDOUT_PATH,
    HoldoutViolation,
    SealedDB,
    load_frames_sealed,
    load_holdout,
    open_sealed,
    read_daily_exact_sealed,
    read_daily_sealed,
    read_funding_sealed,
)

REPO = Path(__file__).resolve().parents[1]
BINANCE_FIXTURES = REPO / "tests" / "fixtures" / "binance"

CUTOFF_TEXT = "2023-10-01T00:00:00Z"
CUTOFF = 1_696_118_400_000  # 2023-10-01T00:00:00Z en ms
MIN_MS = 60_000
HOUR_MS = 3_600_000
VENUE, SYMBOL = "usdm_perp", "BTCUSDT"
MARKET_START = CUTOFF - 3 * DAY_MS  # 2023-09-28
MARKET_END = CUTOFF + 2 * DAY_MS  # 2023-10-03, exclusivo
DAILY_FIRST = date(2023, 9, 1)
DAILY_LAST = date(2023, 10, 31)
DAILY_START = CUTOFF - 30 * DAY_MS


def _ms(d: date) -> int:
    return int(datetime(d.year, d.month, d.day, tzinfo=UTC).timestamp() * 1000)


_VALID_YAML = """\
cutoff: {cutoff}
applies_to: all
known_exposure:
  - path: a.csv
    listed_in: sources.json
    keys: [X-1h-2024-01.zip]
    first: 2024-01-01
    last: 2024-01-31
    reason: "recorte de prueba"
known_exposure_docs:
  - path: docs/x.md
    reason: "documento de prueba"
"""


# ---------------------------------------------------------------------------
# Bases sinteticas: velas y funding que cruzan el corte, y tres series externas
# ---------------------------------------------------------------------------


def _build_market(path: Path) -> None:
    px = 100 * SCALE
    candles = [
        Candle(ts, px, px + SCALE, px - SCALE, px, SCALE, 100 * SCALE, 1, 0, 0)
        for ts in range(MARKET_START, MARKET_END, MIN_MS)
    ]
    events = [FundingEvent(t, 10_000, None) for t in range(MARKET_START, MARKET_END, 8 * HOUR_MS)]
    conn = open_market_db(path)
    try:
        insert_candles(conn, VENUE, SYMBOL, candles)
        insert_funding(conn, VENUE, SYMBOL, events)
    finally:
        conn.close()


def _build_external(path: Path) -> None:
    days = [DAILY_FIRST + timedelta(days=i) for i in range((DAILY_LAST - DAILY_FIRST).days + 1)]
    px = 1900 * SCALE
    ohlc = [DailyBar(_ms(d), px, px, px, px) for d in days]
    close_only = [DailyBar(_ms(d), None, None, None, px) for d in days]
    # El esquema pide los tres nulos o ninguno: un dia de Stooq con solo cierre.
    one_close_only = [
        DailyBar(_ms(d), None, None, None, px) if i == 3 else DailyBar(_ms(d), px, px, px, px)
        for i, d in enumerate(days)
    ]
    metas = [
        (
            ExternalSeries(source="stooq", symbol="XAGUSD", name="plata", kind="price", role="crossval"),
            one_close_only,
        ),
        (
            ExternalSeries(source="stooq", symbol="^VIX", name="vix", kind="level", role="crossval"),
            ohlc,
        ),
        (
            ExternalSeries(source="stooq", symbol="XAUUSD", name="oro", kind="price", role="gold_validation"),
            ohlc,
        ),
        (
            ExternalSeries(
                source="fred",
                symbol="DEXUSEU",
                name="eur",
                kind="price",
                role="crossval",
                publication_lag_days=14,
            ),
            close_only,
        ),
    ]
    conn = open_external_db(path)
    try:
        for meta, bars in metas:
            insert_daily(conn, bars, meta=meta, file_sha256=None, fetched_at_ms=0, rows_discarded=0)
    finally:
        conn.close()


@pytest.fixture(scope="module")
def dbs(tmp_path_factory):
    root = tmp_path_factory.mktemp("sealed")
    (root / "holdout.yaml").write_text(_VALID_YAML.format(cutoff=CUTOFF_TEXT), encoding="utf-8")
    _build_market(root / "market.db")
    _build_external(root / "external.db")
    holdout = load_holdout(root / "holdout.yaml")
    market = open_sealed(root / "market.db", kind="market", holdout=holdout)
    external = open_sealed(root / "external.db", kind="external", holdout=holdout)
    yield SimpleNamespace(market=market, external=external, holdout=holdout, root=root)
    market.close()
    external.close()


# Cargador sellado -> (nombre del cargador de `data` que envuelve, llamada).
LOADERS = {
    "velas": ("load_frames", lambda d, s, e: load_frames_sealed(d.market, VENUE, SYMBOL, ["1m", "1h"], s, e)),
    "externas": ("read_daily", lambda d, s, e: read_daily_sealed(d.external, "stooq", "XAUUSD", s, e)),
    "externas_exactas": (
        "read_daily",
        lambda d, s, e: read_daily_exact_sealed(d.external, "stooq", "XAUUSD", s, e),
    ),
    "funding": ("read_funding", lambda d, s, e: read_funding_sealed(d.market, VENUE, SYMBOL, s, e)),
}


def _not_called(*args, **kwargs):
    raise AssertionError("el cargador sellado delego un rango que toca el holdout")


# ---------------------------------------------------------------------------
# (1) Rangos que tocan el corte
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("loader", list(LOADERS))
@pytest.mark.parametrize(
    "start, end",
    [
        (CUTOFF - DAY_MS, CUTOFF + 1),  # cruza por un milisegundo
        (CUTOFF - DAY_MS, CUTOFF + DAY_MS),  # cruza
        (CUTOFF, CUTOFF + DAY_MS),  # entero posterior, desde el corte
        (CUTOFF + DAY_MS, CUTOFF + 2 * DAY_MS),  # entero posterior
    ],
)
def test_range_touching_the_cutoff_is_rejected_before_delegating(dbs, monkeypatch, loader, start, end):
    delegate, call = LOADERS[loader]
    monkeypatch.setattr(holdout_mod, delegate, _not_called)
    with pytest.raises(HoldoutViolation):
        call(dbs, start, end)


@pytest.mark.parametrize("loader", list(LOADERS))
def test_range_ending_at_the_cutoff_passes(dbs, loader):
    _, call = LOADERS[loader]
    start = DAILY_START if loader.startswith("externas") else MARKET_START
    out = call(dbs, start, CUTOFF)
    frame = out.get("1m") if loader == "velas" else out
    assert len(frame) > 0


# ---------------------------------------------------------------------------
# (2) Lo devuelto cierra en el corte o antes
# ---------------------------------------------------------------------------


def _last_ms(index: pd.DatetimeIndex) -> int:
    return int(index.as_unit("ms").asi8[-1])


@pytest.mark.parametrize("tf", ["1m", "5m", "15m", "1h", "4h", "1d"])
def test_last_candle_of_each_timeframe_closes_at_or_before_the_cutoff(dbs, tf):
    cache = load_frames_sealed(
        dbs.market, VENUE, SYMBOL, ["1m", "5m", "15m", "1h", "4h", "1d"], MARKET_START, CUTOFF
    )
    frame = cache.get(tf)
    # Hay velas despues del corte en la base: la ultima entregada cierra justo en el corte.
    assert _last_ms(frame.index) + timeframe_ms(tf) == CUTOFF
    if tf == "1d":
        assert frame.index[-1] == pd.Timestamp("2023-09-30", tz="UTC")


def test_daily_bars_are_available_and_closed_by_the_cutoff(dbs):
    for source, symbol, lag in (("stooq", "XAUUSD", 1), ("fred", "DEXUSEU", 14)):
        df = read_daily_sealed(dbs.external, source, symbol, DAILY_START, CUTOFF)
        assert _last_ms(df.index) <= CUTOFF
        assert _last_ms(pd.DatetimeIndex(df["date"])) + DAY_MS <= CUTOFF
        # Criterio: el rango es sobre la disponibilidad. La barra fechada el
        # 2023-09-30 con lag 1 esta disponible justo en el corte y queda afuera
        # (fin exclusivo); con lag 14, la ultima es la del 2023-09-16.
        assert df["date"].iloc[-1] == pd.Timestamp(CUTOFF - (lag + 1) * DAY_MS, unit="ms", tz="UTC")


def test_funding_events_are_before_the_cutoff(dbs):
    df = read_funding_sealed(dbs.market, VENUE, SYMBOL, MARKET_START, CUTOFF)
    assert _last_ms(df.index) == CUTOFF - 8 * HOUR_MS


_DELEGATES = {name: getattr(holdout_mod, name) for name in ("load_frames", "read_daily", "read_funding")}


def _leaky(monkeypatch, name: str, extra_ms: int) -> None:
    """Reemplaza el cargador de `data` por uno que lee `extra_ms` pasado el `end_ms` pedido."""
    real = _DELEGATES[name]

    def leaky(*args, **kw):
        *head, start, end = args
        return real(*head, start, end + extra_ms, **kw)

    monkeypatch.setattr(holdout_mod, name, leaky)


@pytest.mark.parametrize("tf", ["1m", "1h", "1d"])
def test_post_check_catches_candles_closing_after_the_cutoff(dbs, monkeypatch, tf):
    # Con un minuto de mas ya entra la vela 1m que abre en el corte.
    _leaky(monkeypatch, "load_frames", MIN_MS if tf == "1m" else DAY_MS)
    with pytest.raises(HoldoutViolation):
        load_frames_sealed(dbs.market, VENUE, SYMBOL, [tf], MARKET_START, CUTOFF)


def test_post_check_looks_at_the_1m_base_even_when_only_1d_is_requested(dbs, monkeypatch):
    # Todo timeframe que se le pida despues al cache sale de la base de 1m: un minuto
    # posterior al corte tiene que frenarse aunque el pedido sea solo ["1d"], cuyas
    # barras (con un minuto de mas) no cambian.
    _leaky(monkeypatch, "load_frames", MIN_MS)
    with pytest.raises(HoldoutViolation, match="1m"):
        load_frames_sealed(dbs.market, VENUE, SYMBOL, ["1d"], MARKET_START, CUTOFF)


def test_post_check_catches_daily_bars_after_the_cutoff(dbs, monkeypatch):
    # Disponible justo en el corte (la del 2023-09-30 con lag 1): vale.
    _leaky(monkeypatch, "read_daily", 1)
    df = read_daily_sealed(dbs.external, "stooq", "XAUUSD", DAILY_START, CUTOFF)
    assert _last_ms(df.index) == CUTOFF
    # Con lag 14, dos dias de mas traen barras disponibles pasado el corte
    # (hasta el 2023-10-02) cuya fecha de fuente (hasta el 2023-09-18) es
    # anterior: solo las frena la disponibilidad.
    _leaky(monkeypatch, "read_daily", 2 * DAY_MS)
    with pytest.raises(HoldoutViolation):
        read_daily_sealed(dbs.external, "fred", "DEXUSEU", DAILY_START, CUTOFF)


def test_post_check_catches_a_source_date_after_the_cutoff(dbs, monkeypatch):
    # Un cargador que corre la fecha de la fuente: todo disponible antes del
    # corte, pero la ultima barra queda fechada 2023-10-01 y su dia cierra
    # pasado el corte. El esquema prohibe lag 0, asi que se simula sobre lo
    # que devuelve el cargador.
    real = holdout_mod.read_daily

    def shifted(*args, **kw):
        df = real(*args, **kw)
        df["date"] = df["date"] + pd.Timedelta(days=2)
        return df

    monkeypatch.setattr(holdout_mod, "read_daily", shifted)
    with pytest.raises(HoldoutViolation):
        read_daily_sealed(dbs.external, "stooq", "XAUUSD", DAILY_START, CUTOFF)


def test_post_check_catches_a_funding_event_at_the_cutoff(dbs, monkeypatch):
    _leaky(monkeypatch, "read_funding", 1)  # trae el evento de 2023-10-01T00:00Z
    with pytest.raises(HoldoutViolation):
        read_funding_sealed(dbs.market, VENUE, SYMBOL, MARKET_START, CUTOFF)


# ---------------------------------------------------------------------------
# (7) Cargadores exactos
# ---------------------------------------------------------------------------


class _ExactLeaks:
    """Un cache cuyos frames float respetan el corte y cuyo OHLCV entero no."""

    def __init__(self, ok, leaky) -> None:
        self._ok, self._leaky = ok, leaky

    def get(self, tf: str) -> pd.DataFrame:
        return self._ok.get(tf)

    def exact(self, tf: str) -> pd.DataFrame:
        return self._leaky.exact(tf)


def test_sealed_exact_loaders_respect_the_cutoff(dbs, monkeypatch):
    # El OHLCV entero del cache cierra en el corte, en 1m y en cada timeframe.
    cache = load_frames_sealed(dbs.market, VENUE, SYMBOL, ["1h", "1d"], MARKET_START, CUTOFF)
    for tf in ("1m", "1h", "1d"):
        exact = cache.exact(tf)
        assert _last_ms(exact.index) + timeframe_ms(tf) == CUTOFF
        assert ExactBars.from_scaled_frame(exact, timeframe_ms(tf)).close[-1] == 100 * SCALE

    # Velas diarias exactas: etiquetadas por la fecha de la fuente, cierran en el
    # corte o antes. Con lag 1 la del 2023-09-30 esta disponible justo en el corte
    # (afuera, fin exclusivo): la ultima es la del 2023-09-29.
    daily = read_daily_exact_sealed(dbs.external, "stooq", "XAUUSD", DAILY_START, CUTOFF)
    assert daily.index[-1] == pd.Timestamp("2023-09-29", tz="UTC")
    assert daily.index.name == "ts" and list(daily.columns) == ["open", "high", "low", "close"]
    bars = ExactBars.from_scaled_frame(daily, DAY_MS)
    assert bars.volume is None
    assert bars.ohlc(len(bars) - 1) == (1900 * SCALE,) * 4
    assert int(bars.labels[-1]) + DAY_MS <= CUTOFF

    # La verificacion posterior mira el OHLCV entero aunque los frames float esten bien.
    real = _DELEGATES["load_frames"]

    def leaky_exact(conn, venue, symbol, timeframes, start, end, **kw):
        ok = real(conn, venue, symbol, timeframes, start, end, **kw)
        return _ExactLeaks(ok, real(conn, venue, symbol, timeframes, start, end + MIN_MS, **kw))

    monkeypatch.setattr(holdout_mod, "load_frames", leaky_exact)
    with pytest.raises(HoldoutViolation, match="OHLCV entero"):
        load_frames_sealed(dbs.market, VENUE, SYMBOL, ["1h"], MARKET_START, CUTOFF)

    # Y una vela diaria exacta que cierra pasado el corte, aunque el cargador
    # que envuelve la deje pasar.
    real_daily = holdout_mod.read_daily_sealed

    def shifted(*args, **kw):
        df = real_daily(*args, **kw)
        df["date"] = df["date"] + pd.Timedelta(days=2)
        return df

    monkeypatch.setattr(holdout_mod, "read_daily_sealed", shifted)
    with pytest.raises(HoldoutViolation, match="exacta"):
        read_daily_exact_sealed(dbs.external, "stooq", "XAUUSD", DAILY_START, CUTOFF)


@pytest.mark.parametrize(
    "source, symbol, match",
    [
        ("fred", "DEXUSEU", "publication_lag_days 14"),  # lag 14: la vela cerraria antes de conocerse
        ("stooq", "XAGUSD", "faltan valores en \\['open', 'high', 'low'\\]"),  # no se inventan
        ("stooq", "^VIX", "kind 'level'"),  # un nivel no es un precio
    ],
)
def test_daily_exact_rejects_what_is_not_an_exact_price_bar(dbs, source, symbol, match):
    with pytest.raises(ValueError, match=match):
        read_daily_exact_sealed(dbs.external, source, symbol, DAILY_START, CUTOFF)


def test_sealed_loaders_only_take_their_own_sealed_db(dbs):
    with pytest.raises(sqlite3.OperationalError):
        dbs.market._conn.execute("DELETE FROM candles")  # solo lectura
    with pytest.raises(ValueError):
        load_frames_sealed(dbs.external, VENUE, SYMBOL, ["1h"], MARKET_START, CUTOFF)
    with pytest.raises(ValueError):
        read_daily_sealed(dbs.market, "stooq", "XAUUSD", DAILY_START, CUTOFF)
    with pytest.raises(ValueError):
        read_daily_exact_sealed(dbs.market, "stooq", "XAUUSD", DAILY_START, CUTOFF)
    with pytest.raises(ValueError):
        read_funding_sealed(dbs.external, VENUE, SYMBOL, MARKET_START, CUTOFF)
    with pytest.raises(TypeError):
        read_funding_sealed(dbs.market._conn, VENUE, SYMBOL, MARKET_START, CUTOFF)
    with pytest.raises(ValueError):
        open_sealed(dbs.root / "market.db", kind="ledger", holdout=dbs.holdout)
    assert isinstance(dbs.market, SealedDB)


# ---------------------------------------------------------------------------
# (3) holdout.yaml ausente, mal formado o sin UTC explicita
# ---------------------------------------------------------------------------


def test_missing_holdout_file_is_an_error(tmp_path):
    with pytest.raises(FileNotFoundError):
        load_holdout(tmp_path / "holdout.yaml")


@pytest.mark.parametrize(
    "cutoff", ["2023-10-01T00:00:00Z", '"2023-10-01T00:00:00Z"', "2023-10-01 00:00:00+00:00"]
)
def test_explicit_utc_cutoff_loads(tmp_path, cutoff):
    p = tmp_path / "holdout.yaml"
    p.write_text(_VALID_YAML.format(cutoff=cutoff), encoding="utf-8")
    h = load_holdout(p)
    assert h.cutoff == datetime(2023, 10, 1, tzinfo=UTC)
    assert h.cutoff_ms == CUTOFF


_VALID = _VALID_YAML.format(cutoff=CUTOFF_TEXT)


@pytest.mark.parametrize(
    "text",
    [
        pytest.param(_VALID_YAML.format(cutoff="2023-10-01T00:00:00"), id="sin-zona"),
        pytest.param(_VALID_YAML.format(cutoff='"2023-10-01T00:00:00"'), id="sin-zona-entre-comillas"),
        pytest.param(_VALID_YAML.format(cutoff="2023-10-01"), id="solo-fecha"),
        pytest.param(_VALID_YAML.format(cutoff="2023-10-01T00:00:00-03:00"), id="otra-zona"),
        pytest.param(_VALID_YAML.format(cutoff=str(CUTOFF)), id="epoch"),
        pytest.param(_VALID_YAML.format(cutoff='"ayer"'), id="texto"),
        pytest.param("", id="vacio"),
        pytest.param("- cutoff: 2023-10-01T00:00:00Z\n", id="lista"),
        pytest.param("cutoff: [2023-10-01T00:00:00Z\n", id="yaml-roto"),
        pytest.param(_VALID.replace("cutoff: 2023-10-01T00:00:00Z\n", ""), id="sin-cutoff"),
        pytest.param(_VALID.replace("applies_to: all", "applies_to: btc"), id="applies-to"),
        pytest.param(_VALID.replace("applies_to: all\n", ""), id="sin-applies-to"),
        pytest.param(_VALID + "plan_b: true\n", id="clave-extra"),
        pytest.param(_VALID.split("known_exposure_docs:")[0], id="sin-docs"),
        pytest.param(_VALID.replace('reason: "recorte de prueba"', 'reason: "  "'), id="sin-motivo"),
        pytest.param(_VALID.replace("keys: [X-1h-2024-01.zip]", "keys: []"), id="sin-claves"),
        pytest.param(_VALID.replace("listed_in: sources.json", "listed_in: otro.json"), id="procedencia"),
        pytest.param(_VALID.replace("first: 2024-01-01", "first: 2024-02-01"), id="rango-invertido"),
        pytest.param(
            _VALID.replace("keys: [X-1h-2024-01.zip]", "keys: [X-1h-2024-01.zip, X-1h-2024-01.zip]"),
            id="clave-repetida",
        ),
        pytest.param(_VALID.replace("path: docs/x.md", "path: a.csv"), id="ruta-repetida"),
    ],
)
def test_malformed_holdout_is_an_error(tmp_path, text):
    p = tmp_path / "holdout.yaml"
    p.write_text(text, encoding="utf-8")
    with pytest.raises(ValueError):
        load_holdout(p)


# ---------------------------------------------------------------------------
# (4) El archivo versionado
# ---------------------------------------------------------------------------


def test_versioned_holdout_cutoff_is_2023_10_01_utc():
    assert HOLDOUT_PATH == REPO / "config" / "research" / "holdout.yaml"
    h = load_holdout(HOLDOUT_PATH)
    assert h.cutoff == datetime(2023, 10, 1, tzinfo=UTC)
    assert h.cutoff_ms == CUTOFF
    assert h.applies_to == "all"


# ---------------------------------------------------------------------------
# (5) Estatico: nombres prohibidos fuera de research/holdout.py
# ---------------------------------------------------------------------------

SCAN_DIRS = (
    "scripts/exploratorio",
    "src/sr_aurum/research",
    "src/sr_aurum/backtest",
    "src/sr_aurum/domain",
    "src/sr_aurum/venue",
    "src/sr_aurum/ledger",
    "src/sr_aurum/engine",
)
SCAN_EXCLUDED = "src/sr_aurum/research/holdout.py"
FORBIDDEN_NAMES = (
    "load_frames",
    "read_candles",
    "iter_candles",
    "read_daily",
    "read_funding",
    "open_market_db",
    "open_external_db",
    "sqlite3",
)
# `\b` deja pasar las versiones selladas (`load_frames_sealed`): el `_` es parte de la palabra.
FORBIDDEN_RE = re.compile(r"\b(?:" + "|".join(FORBIDDEN_NAMES) + r")\b|tests[/\\]fixtures")


def _scanned_files(root: Path) -> list[Path]:
    """Todo archivo bajo `SCAN_DIRS` (recursivo), salvo `holdout.py` y el bytecode."""
    files = []
    for rel in SCAN_DIRS:
        base = root / rel
        if not base.exists():  # scripts/exploratorio todavia no existe (paso 11)
            continue
        for p in sorted(base.rglob("*")):
            if (
                p.is_file()
                and "__pycache__" not in p.parts
                and p.suffix != ".pyc"
                and p != root / SCAN_EXCLUDED
            ):
                files.append(p)
    return files


def _forbidden_hits(root: Path) -> list[str]:
    hits = []
    for p in _scanned_files(root):
        text = p.read_text(encoding="utf-8")  # un binario aca es una sorpresa: que falle
        for n, line in enumerate(text.splitlines(), start=1):
            for m in FORBIDDEN_RE.finditer(line):
                hits.append(f"{p.relative_to(root).as_posix()}:{n}: {m.group(0)}")
    return hits


def test_no_module_outside_the_seal_names_the_data_loaders():
    scanned = {p.relative_to(REPO).as_posix() for p in _scanned_files(REPO)}
    # Que el test no se vacie en silencio: la exclusion existe, y research y backtest se leen.
    assert (REPO / SCAN_EXCLUDED).is_file()
    assert SCAN_EXCLUDED not in scanned
    assert "src/sr_aurum/research/__init__.py" in scanned
    assert "src/sr_aurum/backtest/simple.py" in scanned
    assert any(s.startswith("src/sr_aurum/backtest/") and s.endswith(".py") for s in scanned)
    assert _forbidden_hits(REPO) == []


def test_static_scan_reads_comments_docstrings_and_future_scripts(tmp_path):
    files = {
        "scripts/exploratorio/calibrate.py": '"""Arma la base sintetica; nunca lee tests/fixtures."""\n',
        "scripts/exploratorio/sub/run.py": "import sqlite3\n",
        "src/sr_aurum/research/plateau.py": "x = 1  # antes usaba read_daily\n",
        "src/sr_aurum/backtest/position.py": "from sr_aurum.data.resample import load_frames\n",
        "src/sr_aurum/backtest/ok.py": "f = load_frames_sealed; g = read_funding_sealed  # sellados\n",
        "src/sr_aurum/research/holdout.py": "import sqlite3\nfrom x import open_market_db\n",
        "src/sr_aurum/research/__pycache__/x.cpython-313.pyc": "read_candles\n",
    }
    for rel, text in files.items():
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / rel).write_text(text, encoding="utf-8")
    assert _forbidden_hits(tmp_path) == [
        "scripts/exploratorio/calibrate.py:1: tests/fixtures",
        "scripts/exploratorio/sub/run.py:1: sqlite3",
        "src/sr_aurum/research/plateau.py:1: read_daily",
        "src/sr_aurum/backtest/position.py:1: load_frames",
    ]


# ---------------------------------------------------------------------------
# (6) known_exposure contra los JSON de procedencia
# ---------------------------------------------------------------------------

_ZIP_RE = re.compile(r"[A-Z0-9]+-(?P<tf>\w+)-(?P<y>\d{4})-(?P<m>\d{2})(?:-(?P<d>\d{2}))?\.zip")


def _zip_end(name: str) -> datetime:
    """Fin (exclusivo) del periodo de un dump de Data Vision, diario o mensual, por su nombre."""
    m = _ZIP_RE.fullmatch(name)
    assert m is not None, f"no se puede fechar {name!r} en sources.json"
    y, mo = int(m["y"]), int(m["m"])
    if m["d"] is not None:
        return datetime(y, mo, int(m["d"]), tzinfo=UTC) + timedelta(days=1)
    return datetime(y + mo // 12, mo % 12 + 1, 1, tzinfo=UTC)


def _open_time(text: str) -> datetime:
    return datetime.strptime(text, "%Y-%m-%d %H:%M").replace(tzinfo=UTC)


def test_known_exposure_matches_the_post_cutoff_fixtures():
    h = load_holdout(HOLDOUT_PATH)
    sources = json.loads((BINANCE_FIXTURES / "sources.json").read_text(encoding="utf-8"))
    warmup = json.loads((BINANCE_FIXTURES / "warmup_sources.json").read_text(encoding="utf-8"))

    expected = {("sources.json", k) for k in sources if _zip_end(k) > h.cutoff}
    for name, meta in warmup.items():
        last_close = _open_time(meta["last_open_time"]) + timedelta(
            milliseconds=timeframe_ms(meta["timeframe"])
        )
        if last_close > h.cutoff:
            expected.add(("warmup_sources.json", name))
    declared = {(e.listed_in, k) for e in h.known_exposure for k in e.keys}
    assert expected, "los JSON de procedencia no listan nada posterior al corte: revisar el test"
    assert declared == expected

    for e in h.known_exposure:
        assert (REPO / e.path).is_file(), e.path
        if e.listed_in == "warmup_sources.json":
            (key,) = e.keys
            assert Path(e.path).name == key
            assert e.first == _open_time(warmup[key]["first_open_time"]).date()
            assert e.last == _open_time(warmup[key]["last_open_time"]).date()
    for doc in h.known_exposure_docs:
        assert (REPO / doc.path).exists(), doc.path
