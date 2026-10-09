"""
Tests de `research/preregistro.py` y de `config/research/exploratorio.yaml`
(EXPLORATORIO_DISENO.md, paso 10; contratos de la seccion 2.1 y su extension
para la tanda 2).

Los numeros del pre-registro (familias, arboles, grillas, ventanas de 1.3,
costos y umbrales de la seccion 5) estan escritos aca como literales: mover uno
en el YAML rompe un test y se ve en el diff. Los rechazos se prueban sobre
copias del YAML versionado en `tmp_path`.
"""

from __future__ import annotations

import copy
import dataclasses
import itertools
from collections.abc import Mapping
from pathlib import Path

import pandas as pd
import pytest
import yaml

from sr_aurum.backtest.position import CostSpec
from sr_aurum.config.loader import resolve
from sr_aurum.config.schema import StrategySpec
from sr_aurum.research.decision import Thresholds
from sr_aurum.research.plateau import neighbors
from sr_aurum.research.preregistro import Preregistro, Run, load_preregistro

REPO = Path(__file__).resolve().parents[1]
YAML_PATH = REPO / "config" / "research" / "exploratorio.yaml"
CUTOFF = pd.Timestamp("2023-10-01T00:00:00Z")


def _ts(s: str) -> pd.Timestamp:
    return pd.Timestamp(s, tz="UTC")


@pytest.fixture(scope="module")
def prereg() -> Preregistro:
    return load_preregistro(YAML_PATH)


@pytest.fixture(scope="module")
def discovery(prereg) -> list[Run]:
    return prereg.runs("descubrimiento")


# ---------------------------------------------------------------------------
# Seccion 1.2 (y 0.1, la enmienda: H6 y H7): familias, arboles y grillas, como literales
# ---------------------------------------------------------------------------

GRIDS = {
    "H1": {"F": (1, 10, 20), "S": (50, 100, 150, 200)},
    "H2": {"N": (30, 60, 120), "T": (20, 25, 30), "S": (0.05, 0.08, 0.12)},
    "H3": {"fsg": ((8, 17, 9), (12, 26, 9), (24, 52, 18)), "P": (20, 50, 100)},
    "H4": {"R": (7, 10, 14), "O": (25, 30, 35), "S": (0.03, 0.05, 0.08)},
    "H5": {"B": (20, 40, 80), "K": (2.0, 2.5, 3.0), "S": (0.03, 0.05, 0.08)},
    "H6": {"R": (200, 300, 450), "L": (700, 1000, 1500)},
    "H7": {"F": (1, 10, 20), "S": (50, 100, 150)},
}
SEARCH = {
    "H1": ("XAUUSD",),
    "H2": ("BTCUSDT", "ETHUSDT", "PAXGUSDT"),
    "H3": ("BTCUSDT", "ETHUSDT"),
    "H4": ("BTCUSDT", "ETHUSDT"),
    "H5": ("BTCUSDT", "ETHUSDT"),
    "H6": ("BTCUSDT", "ETHUSDT"),
    "H7": ("BTCUSDT", "ETHUSDT"),
}


def _leaf(rule: str, **params) -> dict:
    return {"rule": rule, "params": params}


def _and(*children: dict) -> dict:
    return {"rule": "and", "children": list(children)}


def _expected(familia: str, p: dict) -> tuple[dict, dict]:
    """(arboles por lado, riesgo) de la tabla de 1.2 (H6 y H7: la de 0.1), para los parametros `p`."""
    if familia in ("H1", "H7"):
        # H7 es H1 llevada a cripto en velas de 4h (0.1): los mismos arboles, otro timeframe.
        tf = {"H1": "1d", "H7": "4h"}[familia]
        up = _leaf("ema_cross_up", timeframe=tf, ema_fast=p["F"], ema_slow=p["S"])
        down = _leaf("ema_cross_down", timeframe=tf, ema_fast=p["F"], ema_slow=p["S"])
        return {"buy": up, "sell": down, "short_entry": down, "short_exit": up}, {}
    if familia == "H2":
        adx = _leaf("adx_strong_trend", timeframe="4h", adx_period=14, adx_trend_threshold=p["T"])
        return {
            "buy": _and(_leaf("ema_trend", timeframe="4h", ema_period=p["N"]), adx),
            "sell": _leaf("ema_cross_down", timeframe="4h", ema_fast=1, ema_slow=p["N"]),
            "short_entry": _and(_leaf("ema_trend_down", timeframe="4h", ema_period=p["N"]), adx),
            "short_exit": _leaf("ema_cross_up", timeframe="4h", ema_fast=1, ema_slow=p["N"]),
        }, {"sl_pct": p["S"]}
    if familia == "H3":
        f, s, g = p["fsg"]
        macd = {"timeframe": "4h", "macd_fast": f, "macd_slow": s, "macd_signal": g}
        return {
            "buy": _and(
                _leaf("macd_cross_up", **macd), _leaf("sma_above", timeframe="1d", sma_period=p["P"])
            ),
            "sell": _leaf("macd_cross_down", **macd),
            "short_entry": _and(
                _leaf("macd_cross_down", **macd), _leaf("sma_below", timeframe="1d", sma_period=p["P"])
            ),
            "short_exit": _leaf("macd_cross_up", **macd),
        }, {}
    if familia == "H4":
        r, o = p["R"], p["O"]
        return {
            "buy": _and(
                _leaf("rsi_oversold_reversal", timeframe="1h", rsi_period=r, rsi_os=o),
                _leaf("sma_above", timeframe="1d", sma_period=50),
            ),
            "sell": _leaf("rsi_overbought", timeframe="1h", rsi_period=r, rsi_ob=60),
            "short_entry": _and(
                _leaf("rsi_overbought_reversal", timeframe="1h", rsi_period=r, rsi_ob=100 - o),
                _leaf("sma_below", timeframe="1d", sma_period=50),
            ),
            "short_exit": _leaf("rsi_oversold", timeframe="1h", rsi_period=r, rsi_os=40),
        }, {"sl_pct": p["S"]}
    if familia == "H6":
        # La entrada pide las dos SMA y ademas la EMA de R, que es la de la salida (0.1).
        ema_up = _leaf("ema_trend", timeframe="1h", ema_period=p["R"])
        ema_down = _leaf("ema_trend_down", timeframe="1h", ema_period=p["R"])
        return {
            "buy": _and(
                _leaf("sma_above", timeframe="1h", sma_period=p["R"]),
                _leaf("sma_above", timeframe="1h", sma_period=p["L"]),
                ema_up,
            ),
            "sell": ema_down,
            "short_entry": _and(
                _leaf("sma_below", timeframe="1h", sma_period=p["R"]),
                _leaf("sma_below", timeframe="1h", sma_period=p["L"]),
                ema_down,
            ),
            "short_exit": ema_up,
        }, {}
    assert familia == "H5"
    bb = {"timeframe": "1h", "bb_period": p["B"], "bb_std": p["K"]}
    return {
        "buy": _leaf("bb_lower", **bb),
        "sell": _leaf("sma_cross_up", timeframe="1h", sma_period=p["B"]),
        "short_entry": _leaf("bb_upper", **bb),
        "short_exit": _leaf("sma_cross_down", timeframe="1h", sma_period=p["B"]),
    }, {"sl_pct": p["S"]}


def test_versioned_yaml_loads(prereg):
    assert prereg.families == ("H1", "H2", "H3", "H4", "H5", "H6", "H7")
    for familia, grid in GRIDS.items():
        assert prereg.grid(familia) == grid
        assert list(prereg.grid(familia)) == list(grid)  # el orden de los ejes es el de 1.2
        assert prereg.search_instruments(familia) == SEARCH[familia]


def test_cell_counts_and_discovery_runs_match_section_1_2(prereg, discovery):
    cells = {f: len(prereg.cells(f)) for f in prereg.families}
    assert cells == {"H1": 12, "H2": 27, "H3": 9, "H4": 27, "H5": 27, "H6": 9, "H7": 9}
    # Por variante; el N cuenta las dos: 240 celdas y 510 corridas (0.1; eran 204 y 438 con cinco).
    assert sum(cells.values()) == 120
    per_variant = {v: sum(r.variante == v for r in discovery) for v in ("long", "both")}
    assert per_variant == {"long": 255, "both": 255}
    assert len(discovery) == 510
    per_family = {f: sum(r.familia == f for r in discovery) for f in prereg.families}
    assert per_family == {"H1": 24, "H2": 162, "H3": 36, "H4": 108, "H5": 108, "H6": 36, "H7": 36}
    unique_cells = {(r.familia, r.variante, r.cell) for r in discovery}
    assert len(unique_cells) == 240


def test_every_cell_resolves_its_trees_in_both_variants(discovery):
    """Cada celda resuelve: dos arboles en "solo largo", cuatro en "largo y corto", los de 1.2."""
    seen = set()
    for run in discovery:
        key = (run.familia, run.variante, run.cell)
        if key in seen:
            continue
        seen.add(key)
        resolved = resolve(run.spec)
        trees = [resolved.buy, resolved.sell, resolved.short_entry, resolved.short_exit]
        present = sum(t is not None for t in trees)
        assert present == (2 if run.variante == "long" else 4), key
        expected_trees, risk = _expected(run.familia, run.params)
        sides = ("buy", "sell") if run.variante == "long" else tuple(expected_trees)
        for side in ("buy", "sell", "short_entry", "short_exit"):
            if side in sides:
                assert run.spec.rule_tree(side) == expected_trees[side], (key, side)
            else:
                assert getattr(run.spec, side) is None, (key, side)
        assert run.spec.risk.model_dump(exclude_none=True) == risk, key
        assert run.spec.direction == run.variante
        base_tf = {"H1": "1d", "H2": "4h", "H3": "4h", "H4": "1h", "H5": "1h", "H6": "1h", "H7": "4h"}
        assert run.base_tf == base_tf[run.familia]
    assert len(seen) == 240


def test_runs_carry_params_and_cell_in_grid_order(prereg, discovery):
    for run in discovery:
        grid = prereg.grid(run.familia)
        assert tuple(run.params) == tuple(grid)
        assert tuple(run.params.values()) == run.cell
    first = [
        r.cell for r in discovery if r.familia == "H2" and r.variante == "long" and r.instrumento == "BTCUSDT"
    ]
    assert first == list(itertools.product(*GRIDS["H2"].values()))


def test_strategy_id_is_deterministic_and_readable(prereg, discovery):
    ids = [r.spec.strategy_id for r in discovery]
    assert len(set(ids)) == len(ids)
    assert ids == [r.spec.strategy_id for r in prereg.runs("descubrimiento")]
    by_key = {(r.familia, r.variante, r.cell, r.instrumento): r.spec.strategy_id for r in discovery}
    assert by_key[("H2", "both", (60, 25, 0.08), "BTCUSDT")] == "H2_both_N60_T25_S0.08_BTCUSDT"
    assert by_key[("H3", "long", ((12, 26, 9), 50), "ETHUSDT")] == "H3_long_fsg12-26-9_P50_ETHUSDT"
    assert by_key[("H1", "both", (1, 200), "XAUUSD")] == "H1_both_F1_S200_XAUUSD"
    assert by_key[("H6", "long", (300, 1000), "ETHUSDT")] == "H6_long_R300_L1000_ETHUSDT"
    assert by_key[("H7", "both", (1, 150), "BTCUSDT")] == "H7_both_F1_S150_BTCUSDT"


# ---------------------------------------------------------------------------
# Instrumentos, mercado y funding (seccion 2, fila Schema; 1.5)
# ---------------------------------------------------------------------------

CROSSVAL = (
    "DCOILBRENTEU",
    "DHHNGSP",
    "DEXUSEU",
    "DEXJPUS",
    "DEXUSUK",
    "DTWEXBGS",
    "DEXCAUS",
    "DEXSZUS",
    "NIKKEI225",
    "NASDAQCOM",
    "^DAX",
    "^FTM",
    "XAGUSD",
)
CURRENCIES = {"DEXUSEU", "DEXJPUS", "DEXUSUK", "DTWEXBGS", "DEXCAUS", "DEXSZUS"}


def test_no_funding_crossval_and_currencies(prereg):
    assert prereg.no_funding == frozenset({"XAUUSD", "PAXGUSDT", *CROSSVAL})
    assert prereg.crossval_series == CROSSVAL
    assert prereg.currencies == CURRENCIES
    assert prereg.crossval_min_trades == 20


def test_market_and_series_per_variant(discovery):
    series = {
        "XAUUSD": ("stooq:XAUUSD", None, "allow"),
        "BTCUSDT": ("usdm_perp:BTCUSDT", "usdm_perp:BTCUSDT", "raise"),
        "ETHUSDT": ("usdm_perp:ETHUSDT", "usdm_perp:ETHUSDT", "raise"),
        "PAXGUSDT": ("spot:PAXGUSDT", None, "allow"),
    }
    for run in discovery:
        assert (run.serie_precio, run.serie_funding, run.on_gap) == series[run.instrumento]
        gold = run.instrumento in ("XAUUSD", "PAXGUSDT")
        # El oro: spot en "solo largo" (PAXG spot), perpetuo con funding vacio en "largo y corto".
        expected = "spot" if gold and run.variante == "long" else "usdm_perp"
        assert run.spec.market == expected, run.spec.strategy_id


def test_costs_are_15_and_30_bps(prereg):
    assert isinstance(prereg.cost, CostSpec) and isinstance(prereg.cost_sensitivity, CostSpec)
    assert prereg.cost == CostSpec(0.0010, 0.0005)
    assert prereg.cost.per_side == pytest.approx(0.0015, abs=1e-15)
    assert prereg.cost_sensitivity.per_side == pytest.approx(0.0030, abs=1e-15)


def test_thresholds_match_section_5(prereg):
    th = prereg.thresholds
    assert isinstance(th, Thresholds)
    as_dict = {
        f.name: dict(v) if isinstance(v := getattr(th, f.name), Mapping) else v
        for f in dataclasses.fields(th)
    }
    assert as_dict == {
        "plateau_fraction": 0.25,
        "min_trades": {"H1": 30, "H2": 30, "H3": 60, "H4": 60, "H5": 60, "H6": 30, "H7": 30},
        "min_trades_verification": {"H1": 10, "H2": 10, "H3": 20, "H4": 20, "H5": 20, "H6": 10, "H7": 10},
        "min_side_trades": 10,
        "min_instruments": 2,
        "min_breakeven_cost": 0.003,
        "crossval_series_fraction": 0.6,
        "crossval_min_series": 8,
        "crossval_votes_fraction": 0.6,
        "crossval_min_votes": 5,
        "min_trades_small": {"H1": 20, "H2": 20, "H3": 30, "H4": 30, "H5": 30, "H6": 20, "H7": 20},
    }


# ---------------------------------------------------------------------------
# Seccion 1.3 (H6 y H7: la tabla de ventanas de 0.1): ventanas y corte interno comun
# ---------------------------------------------------------------------------

# (carga = primera vela, desde = inicio evaluable) y el corte interno de la familia.
WINDOWS = {
    ("H1", "XAUUSD"): ("1969-06-02", "1975-10-07"),
    ("H2", "BTCUSDT"): ("2020-01-01", "2020-06-09"),
    ("H2", "ETHUSDT"): ("2020-09-01", "2021-02-08"),
    ("H2", "PAXGUSDT"): ("2020-08-28 12:00", "2021-02-04 12:00"),
    ("H3", "BTCUSDT"): ("2020-01-01", "2020-04-15"),
    ("H3", "ETHUSDT"): ("2020-09-01", "2020-12-15"),
    ("H4", "BTCUSDT"): ("2020-01-01", "2020-02-21"),
    ("H4", "ETHUSDT"): ("2020-09-01", "2020-10-22"),
    ("H5", "BTCUSDT"): ("2020-01-01", "2020-01-04 09:00"),
    ("H5", "ETHUSDT"): ("2020-09-01", "2020-09-04 09:00"),
    ("H6", "BTCUSDT"): ("2020-01-01", "2020-05-30"),
    ("H6", "ETHUSDT"): ("2020-09-01", "2021-01-29"),
    ("H7", "BTCUSDT"): ("2020-01-01", "2020-07-19"),
    ("H7", "ETHUSDT"): ("2020-09-01", "2021-03-20"),
}
INNER_CUTS = {
    "H1": "2007-12-04",
    "H2": "2022-08-24",
    "H3": "2022-08-05 16:00",
    "H4": "2022-07-18 16:00",
    "H5": "2022-07-02 19:00",
    "H6": "2022-08-20 16:00",
    "H7": "2022-09-06 08:00",
}
# Tabla 1.3 en velas de la base (los perpetuos y PAXG, cuyos huecos no borran ninguna vela de 4h):
# pre-corte, warmup de la peor celda, evaluables, descubrimiento, verificacion.
TABLE_1_3 = {
    ("H2", "BTCUSDT"): (8214, 960, 7254, 4836, 2418),
    ("H2", "ETHUSDT"): (6750, 960, 5790, 3372, 2418),
    ("H2", "PAXGUSDT"): (6771, 960, 5811, 3393, 2418),
    ("H3", "BTCUSDT"): (8214, 630, 7584, 5056, 2528),
    ("H3", "ETHUSDT"): (6750, 630, 6120, 3592, 2528),
    ("H4", "BTCUSDT"): (32856, 1224, 31632, 21088, 10544),
    ("H4", "ETHUSDT"): (27000, 1224, 25776, 15232, 10544),
    ("H5", "BTCUSDT"): (32856, 81, 32775, 21850, 10925),
    ("H5", "ETHUSDT"): (27000, 81, 26919, 15994, 10925),
    # 0.1: la peor celda de H6 pide 8 x 450, la EMA de la salida (la SMA de 1.500 pide 1.501).
    ("H6", "BTCUSDT"): (32856, 3600, 29256, 19504, 9752),
    ("H6", "ETHUSDT"): (27000, 3600, 23400, 13648, 9752),
    # 0.1: la peor celda de H7 pide 8 x 150 velas de 4h.
    ("H7", "BTCUSDT"): (8214, 1200, 7014, 4676, 2338),
    ("H7", "ETHUSDT"): (6750, 1200, 5550, 3212, 2338),
}
BASE_HOURS = {"H2": 4, "H3": 4, "H4": 1, "H5": 1, "H6": 1, "H7": 4}


def test_windows_match_table_1_3(prereg, discovery):
    seen = set()
    for run in discovery:
        carga, desde = WINDOWS[(run.familia, run.instrumento)]
        assert run.ventana == (_ts(carga), _ts(INNER_CUTS[run.familia]))
        assert run.trade_start == _ts(desde)
        seen.add((run.familia, run.instrumento))
    assert seen == set(WINDOWS)
    for familia, cut in INNER_CUTS.items():
        assert prereg.inner_cut(familia) == _ts(cut)


@pytest.mark.parametrize("key", sorted(TABLE_1_3))
def test_candle_counts_match_table_1_3(prereg, key):
    familia, inst = key
    carga, desde = (_ts(s) for s in WINDOWS[key])
    candle = pd.Timedelta(hours=BASE_HOURS[familia])
    cut = prereg.inner_cut(familia)

    def count(a, b):
        n = (b - a) / candle
        assert n == int(n)
        return int(n)

    assert (
        count(carga, CUTOFF),
        count(carga, desde),
        count(desde, CUTOFF),
        count(desde, cut),
        count(cut, CUTOFF),
    ) == TABLE_1_3[key]
    assert prereg.worst_warmup(familia) == TABLE_1_3[key][1] * candle


def test_gold_warmup_fits_between_load_and_start(prereg):
    # XAUUSD: barras de dias habiles; en calendario la peor celda (1.600 barras) tiene que entrar.
    assert prereg.worst_warmup("H1") == pd.Timedelta(days=1600)
    assert _ts("1975-10-07") - _ts("1969-06-02") >= pd.Timedelta(days=1600)


def test_inner_cut_is_common_and_set_by_the_first_search_instrument(prereg, discovery):
    for familia in prereg.families:
        runs = [r for r in discovery if r.familia == familia]
        assert {r.ventana[1] for r in runs} == {prereg.inner_cut(familia)}
        first = prereg.search_instruments(familia)[0]
        if familia == "H1":
            continue  # barras de dias habiles: la cuenta de 2/3 esta en 1.3 y se fija por fecha
        _, _, evaluable, disc, _ = TABLE_1_3[(familia, first)]
        assert 3 * disc == 2 * evaluable  # 2/3 justos del tramo evaluable del primero


def test_verification_windows(prereg):
    center = (60, 25, 0.08)
    grid = prereg.grid("H2")
    chosen = [center, *neighbors(grid, center)]
    cells = {
        ("H2", "both"): chosen,
        ("H1", "long"): [(10, 100)],
        ("H7", "both"): [(10, 100)],
        ("H6", "long"): [(300, 1000)],
    }
    runs = prereg.runs("verificacion", cells)
    assert len(runs) == len(chosen) * 3 + 1 + 2 + 2
    # Orden de las familias y variantes del pre-registro, no el del dict.
    assert runs[0].familia == "H1"
    for run in runs:
        carga, _ = WINDOWS[(run.familia, run.instrumento)]
        assert run.etapa == "verificacion"
        assert run.ventana == (_ts(carga), CUTOFF)
        assert run.trade_start == prereg.inner_cut(run.familia)
    assert [r.cell for r in runs if r.familia == "H2" and r.instrumento == "BTCUSDT"] == chosen
    assert [(r.familia, r.variante, r.instrumento, r.cell) for r in runs[-4:]] == [
        ("H6", "long", "BTCUSDT", (300, 1000)),
        ("H6", "long", "ETHUSDT", (300, 1000)),
        ("H7", "both", "BTCUSDT", (10, 100)),
        ("H7", "both", "ETHUSDT", (10, 100)),
    ]


# ---------------------------------------------------------------------------
# runs: con y sin celdas segun la etapa
# ---------------------------------------------------------------------------


def test_discovery_takes_no_cells(prereg):
    with pytest.raises(ValueError, match="cells"):
        prereg.runs("descubrimiento", {("H2", "long"): [(60, 25, 0.08)]})


@pytest.mark.parametrize("etapa", ["verificacion", "chicas", "crossval"])
def test_stages_after_discovery_need_cells(prereg, etapa):
    with pytest.raises(ValueError, match="cells"):
        prereg.runs(etapa)


@pytest.mark.parametrize(
    "cells",
    [
        {("H2", "long"): [(61, 25, 0.08)]},  # no es de la grilla
        {("H2", "short"): [(60, 25, 0.08)]},  # variante desconocida
        {("H9", "long"): [(60, 25, 0.08)]},  # familia desconocida
        {("H2", "long"): []},  # sin celdas
        {("H2", "long"): [(60, 25, 0.08), (60, 25, 0.08)]},  # repetida
        {"H2": [(60, 25, 0.08)]},  # clave que no es (familia, variante)
        {},
    ],
)
def test_bad_cells_are_rejected(prereg, cells):
    with pytest.raises(ValueError):
        prereg.runs("verificacion", cells)


def test_cells_from_json_lists_are_accepted(prereg):
    runs = prereg.runs("verificacion", {("H3", "both"): [[[12, 26, 9], 50]]})
    assert [r.cell for r in runs] == [((12, 26, 9), 50)] * 2


def test_unknown_stage_is_rejected(prereg):
    with pytest.raises(ValueError, match="etapa"):
        prereg.runs("holdout")


def test_small_caps_fail_while_their_windows_are_missing(tmp_path, raw):
    data = copy.deepcopy(raw)
    data["chicas"]["inicio"] = {"SOLUSDT": None, "XRPUSDT": None}
    prereg = load_preregistro(_write(tmp_path, data))
    with pytest.raises(ValueError, match="chicas"):
        prereg.runs("chicas", {("H5", "long"): [(40, 2.5, 0.05)]})


def test_versioned_small_caps_windows_follow_rule_1_3(prereg):
    # max(since, primera vela, primer evento de funding), con lo bajado el 2026-10-08 (paso 3).
    runs = prereg.runs("chicas", {("H5", "long"): [(40, 2.5, 0.05)]})
    assert {r.instrumento: r.ventana for r in runs} == {
        "SOLUSDT": (_ts("2021-03-01"), CUTOFF),
        "XRPUSDT": (_ts("2020-09-01"), CUTOFF),
    }


# Paso 15b: una chica tiene ventana operable si `inicio + warmup del centro < fin` (queda al menos
# una vela que puede abrir). `small_windows` lo dice por chica; `runs("chicas")` no cambia.


def test_small_windows_of_the_h1_center_are_not_operable(prereg):
    # H1 con S=200 pide 1.600 velas de 1d: desde 2021-03-01 (SOL) y 2020-09-01 (XRP) cae en 2025.
    windows = prereg.small_windows("H1", "long", (10, 200))
    assert windows == {"SOLUSDT": False, "XRPUSDT": False}
    assert list(windows) == ["SOLUSDT", "XRPUSDT"]  # el orden de chicas.instrumentos
    # El runner no decide nada: el pre-registro se sigue negando a armar esa corrida.
    with pytest.raises(ValueError, match="trade_start"):
        prereg.runs("chicas", {("H1", "long"): [(10, 200)]})


def test_small_windows_of_an_h5_cell_are_operable(prereg):
    assert prereg.small_windows("H5", "long", (40, 3.0, 0.03)) == {"SOLUSDT": True, "XRPUSDT": True}
    # Una celda que llega de JSON (listas) vale igual, como en `runs`.
    assert prereg.small_windows("H5", "both", [40, 3.0, 0.03]) == {"SOLUSDT": True, "XRPUSDT": True}
    # Con S=100, H1 pide 800 dias y entra en las dos chicas: depende de la celda, no de la familia.
    assert prereg.small_windows("H1", "long", (10, 100)) == {"SOLUSDT": True, "XRPUSDT": True}
    assert len(prereg.runs("chicas", {("H5", "long"): [(40, 3.0, 0.03)]})) == 2


@pytest.mark.parametrize(
    ("familia", "variante", "cell"),
    [
        ("H1", "long", (10, 250)),  # no es de la grilla
        ("H5", "long", (40, 3.0)),  # le falta un parametro
        ("H5", "long", 40),  # no es una celda
        ("H1", "short", (10, 200)),  # variante desconocida
        ("H9", "long", (10, 200)),  # familia desconocida
    ],
)
def test_small_windows_reject_what_runs_rejects(prereg, familia, variante, cell):
    with pytest.raises(ValueError):
        prereg.small_windows(familia, variante, cell)
    with pytest.raises(ValueError):
        prereg.runs("chicas", {(familia, variante): [cell]})


def test_small_windows_fail_while_the_windows_are_missing(tmp_path, raw):
    data = copy.deepcopy(raw)
    data["chicas"]["inicio"] = {"SOLUSDT": None, "XRPUSDT": None}
    prereg = load_preregistro(_write(tmp_path, data))
    with pytest.raises(ValueError, match="chicas"):
        prereg.small_windows("H5", "long", (40, 3.0, 0.03))


def test_small_windows_border_is_strict(tmp_path, raw):
    """H5 con B=40 pide 41 velas de 1h. Si el warmup termina justo en `fin` no queda ninguna vela."""
    data = copy.deepcopy(raw)
    data["chicas"]["inicio"] = {
        "SOLUSDT": (CUTOFF - pd.Timedelta(hours=41)).to_pydatetime(),  # inicio + warmup == fin
        "XRPUSDT": (CUTOFF - pd.Timedelta(hours=42)).to_pydatetime(),  # queda la ultima vela
    }
    prereg = load_preregistro(_write(tmp_path, data))
    assert prereg.small_windows("H5", "long", (40, 3.0, 0.03)) == {"SOLUSDT": False, "XRPUSDT": True}
    # Caso mixto: `runs("chicas")` se niega igual (arma la etapa entera o nada).
    with pytest.raises(ValueError, match="trade_start"):
        prereg.runs("chicas", {("H5", "long"): [(40, 3.0, 0.03)]})


def test_crossval_is_only_for_its_family(prereg):
    assert prereg.crossval_family == "H1"
    assert prereg.crossval_currencies == CURRENCIES
    with pytest.raises(ValueError, match="familia"):
        prereg.runs("crossval", {("H2", "long"): [(60, 25, 0.08)]})


# Validacion cruzada (paso 10b, opcion A): la regla, no la fecha. Se carga la serie entera hasta el
# corte y se opera desde la vela `warmup_bars` de lo cargado; H1 pide 8 x S velas de 1d.
CROSSVAL_LOAD = _ts("1900-01-01")


def test_crossval_runs_load_the_whole_series_and_carry_the_center_warmup_in_bars(prereg):
    centers = {("H1", "long"): [(10, 50)], ("H1", "both"): [(20, 200)]}
    runs = prereg.runs("crossval", centers)
    assert len(runs) == 2 * len(CROSSVAL)
    assert [(r.variante, r.instrumento) for r in runs] == [
        *(("long", s) for s in CROSSVAL),
        *(("both", s) for s in CROSSVAL),
    ]
    for run in runs:
        assert run.etapa == "crossval"
        assert run.familia == "H1"
        assert run.cell == centers[("H1", run.variante)][0]
        assert run.ventana == (CROSSVAL_LOAD, CUTOFF)
        assert run.trade_start is None
        assert run.warmup_bars == {50: 400, 200: 1600}[run.params["S"]]
        assert run.warmup_bars == resolve(run.spec).warmup_reqs["1d"]
        assert run.base_tf == "1d"
        assert run.serie_funding is None
        assert run.serie_precio.split(":")[0] in ("fred", "stooq")
        assert run.spec.market == {"long": "spot", "both": "usdm_perp"}[run.variante]
        assert run.on_gap == "allow"
    with pytest.raises(ValueError, match="solo el centro"):
        prereg.runs("crossval", {("H1", "long"): [(10, 50), (10, 100)]})


def test_only_crossval_resolves_trade_start_at_run_time(prereg, discovery):
    others = [
        *discovery,
        *prereg.runs("verificacion", {("H1", "long"): [(10, 100)], ("H2", "both"): [(60, 25, 0.08)]}),
    ]
    for run in others:
        assert run.warmup_bars is None
        assert isinstance(run.trade_start, pd.Timestamp)


def test_an_incoherent_run_is_rejected(prereg, discovery):
    run = prereg.runs("crossval", {("H1", "long"): [(10, 50)]})[0]
    with pytest.raises(ValueError, match="warmup_bars"):
        dataclasses.replace(run, warmup_bars=None)  # sin fecha ni barras
    with pytest.raises(ValueError, match="warmup_bars"):
        dataclasses.replace(discovery[0], warmup_bars=400)  # fecha y barras
    with pytest.raises(ValueError, match="warmup_bars"):
        dataclasses.replace(run, warmup_bars=0)
    # Desde el pre-registro: crossval sin barras, u otra etapa sin fecha.
    args = ("H1", "long", (10, 50), "XAUUSD", (CROSSVAL_LOAD, CUTOFF))
    with pytest.raises(ValueError, match="coherentes"):
        prereg._run("crossval", *args, None, None)
    with pytest.raises(ValueError, match="coherentes"):
        prereg._run("verificacion", *args, None, 400)
    with pytest.raises(ValueError, match="coherentes"):
        prereg._run("crossval", *args, _ts("1990-01-01"), None)


def test_run_is_frozen(discovery):
    with pytest.raises(dataclasses.FrozenInstanceError):
        discovery[0].etapa = "verificacion"


# ---------------------------------------------------------------------------
# YAML mal formado (copias en tmp_path)
# ---------------------------------------------------------------------------


@pytest.fixture(scope="module")
def raw() -> dict:
    return yaml.safe_load(YAML_PATH.read_text(encoding="utf-8"))


def _write(tmp_path: Path, data: dict) -> Path:
    p = tmp_path / "exploratorio.yaml"
    p.write_text(yaml.safe_dump(data, sort_keys=False, allow_unicode=True), encoding="utf-8")
    return p


def test_a_copy_of_the_versioned_yaml_loads(tmp_path, raw):
    copied = load_preregistro(_write(tmp_path, copy.deepcopy(raw)))
    assert len(copied.runs("descubrimiento")) == 510


def _set(path: tuple, value):
    def mutate(d: dict) -> None:
        node = d
        for k in path[:-1]:
            node = node[k]
        node[path[-1]] = value

    return mutate


def _drop(path: tuple):
    def mutate(d: dict) -> None:
        node = d
        for k in path[:-1]:
            node = node[k]
        del node[path[-1]]

    return mutate


MALFORMED = {
    "campo de mas en la raiz": _set(("extra",), 1),
    "campo de mas en una familia": _set(("familias", "H2", "tf"), "4h"),
    "campo de mas en un instrumento": _set(("instrumentos", "BTCUSDT", "venue"), "x"),
    "falta un umbral": _drop(("umbrales", "min_breakeven_cost")),
    "umbral de mas": _set(("umbrales", "min_calmar"), 0.0),
    "umbral fuera de rango": _set(("umbrales", "plateau_fraction"), 1.5),
    "minimo de trades sin una familia": _set(("umbrales", "min_trades"), {"H1": 30, "H2": 30}),
    "falta el costo": _drop(("costos", "sensibilidad")),
    "fin pasado el corte": _set(("fin",), pd.Timestamp("2023-10-02T00:00:00Z").to_pydatetime()),
    "fin sin zona": _set(("fin",), "2023-10-01T00:00:00"),
    "fecha sola": _set(("familias", "H2", "corte_interno"), "2022-08-24"),
    "corte interno pasado el fin": _set(
        ("familias", "H5", "corte_interno"), pd.Timestamp("2023-10-01T00:00:00Z").to_pydatetime()
    ),
    "desde antes de la carga": _set(
        ("familias", "H3", "ventanas", "BTCUSDT", "desde"),
        pd.Timestamp("2019-12-31T00:00:00Z").to_pydatetime(),
    ),
    "el warmup de la peor celda no entra": _set(
        ("familias", "H5", "ventanas", "BTCUSDT", "desde"),
        pd.Timestamp("2020-01-04T00:00:00Z").to_pydatetime(),
    ),
    "falta la ventana de un instrumento de busqueda": _drop(("familias", "H2", "ventanas", "PAXGUSDT")),
    "instrumento de busqueda desconocido": _set(("familias", "H3", "busqueda"), ["BTCUSDT", "SOLANA"]),
    "falta una familia": _drop(("familias", "H5")),
    "plantilla invalida": _set(("familias", "H5", "riesgo"), {"sl_pct": "$S*2"}),
    "plantilla con un parametro que no existe": _set(("familias", "H5", "riesgo"), {"sl_pct": "$X"}),
    "parametro sin uso": _set(("familias", "H5", "riesgo"), {}),
    "regla desconocida": _set(("familias", "H1", "largo", "abre", "rule"), "ema_cross_upp"),
    "valores repetidos en la grilla": _set(("familias", "H1", "grilla", 0, "valores"), [1, 10, 10]),
    "no_funding sin el oro": _set(("no_funding",), ["PAXGUSDT", *CROSSVAL]),
    "funding en un instrumento sin perpetuo": _set(
        ("instrumentos", "XAUUSD", "serie_funding"), "spot:XAUUSD"
    ),
    "largo y corto en spot": _set(("instrumentos", "PAXGUSDT", "market", "both"), "spot"),
    "serie de una fuente desconocida": _set(("instrumentos", "XAUUSD", "serie_precio"), "csv:XAUUSD"),
    "moneda que no es serie": _set(("validacion_cruzada", "monedas"), ["DEXUSEU", "EURUSDT"]),
    "falta la carga de la validacion cruzada": _drop(("validacion_cruzada", "carga")),
    "carga de la validacion cruzada sin zona": _set(("validacion_cruzada", "carga"), "1900-01-01T00:00:00"),
    "carga de la validacion cruzada pasado el fin": _set(
        ("validacion_cruzada", "carga"), pd.Timestamp("2023-10-01T00:00:00Z").to_pydatetime()
    ),
    "falta una chica": _drop(("chicas", "inicio", "XRPUSDT")),
    "chica pasada el fin": _set(
        ("chicas", "inicio", "SOLUSDT"), pd.Timestamp("2023-10-01T00:00:00Z").to_pydatetime()
    ),
}


@pytest.mark.slow
@pytest.mark.parametrize("case", sorted(MALFORMED))
def test_malformed_yaml_is_rejected(tmp_path, raw, case):
    data = copy.deepcopy(raw)
    MALFORMED[case](data)
    with pytest.raises(ValueError):
        load_preregistro(_write(tmp_path, data))


def test_missing_file_and_non_mapping_root(tmp_path):
    with pytest.raises(FileNotFoundError):
        load_preregistro(tmp_path / "no_esta.yaml")
    p = tmp_path / "lista.yaml"
    p.write_text("- 1\n- 2\n", encoding="utf-8")
    with pytest.raises(ValueError):
        load_preregistro(p)


# ---------------------------------------------------------------------------
# Chicas, con las ventanas completadas en una copia (como lo hara la PC)
# ---------------------------------------------------------------------------


def test_small_caps_windows_once_filled(tmp_path, raw):
    data = copy.deepcopy(raw)
    data["chicas"]["inicio"] = {
        "SOLUSDT": pd.Timestamp("2021-03-01T00:00:00Z").to_pydatetime(),
        "XRPUSDT": pd.Timestamp("2020-09-01T00:00:00Z").to_pydatetime(),
    }
    prereg = load_preregistro(_write(tmp_path, data))
    centers = {
        ("H5", "long"): [(40, 2.5, 0.05)],
        ("H4", "both"): [(10, 30, 0.05)],
        ("H6", "both"): [(300, 1000)],
        ("H7", "long"): [(10, 100)],
    }
    runs = prereg.runs("chicas", centers)
    assert [(r.familia, r.instrumento) for r in runs] == [
        ("H4", "SOLUSDT"),
        ("H4", "XRPUSDT"),
        ("H5", "SOLUSDT"),
        ("H5", "XRPUSDT"),
        ("H6", "SOLUSDT"),
        ("H6", "XRPUSDT"),
        ("H7", "SOLUSDT"),
        ("H7", "XRPUSDT"),
    ]
    for run in runs:
        start = _ts({"SOLUSDT": "2021-03-01", "XRPUSDT": "2020-09-01"}[run.instrumento])
        assert run.ventana == (start, CUTOFF)
        # Inicio mas el warmup del centro (no de la peor celda): H5 con B=40 pide 41 velas de 1h;
        # H4 pide 51 dias del filtro diario; H6 con R=300, 8 x 300 velas de 1h (la SMA de 1.000
        # pide 1.001); H7 con S=100, 8 x 100 velas de 4h.
        warmup = {
            "H5": pd.Timedelta(hours=41),
            "H4": pd.Timedelta(days=51),
            "H6": pd.Timedelta(hours=2400),
            "H7": pd.Timedelta(hours=3200),
        }[run.familia]
        assert run.trade_start == start + warmup
        assert run.serie_funding == f"usdm_perp:{run.instrumento}"
        assert run.spec.market == "usdm_perp"
        assert run.on_gap == "allow"
    with pytest.raises(ValueError, match="solo el centro"):
        prereg.runs("chicas", {("H5", "long"): [(40, 2.5, 0.05), (40, 2.5, 0.03)]})
    # H1 con S=200 pide 1.600 dias: en las chicas no queda ninguna vela evaluable.
    with pytest.raises(ValueError, match="trade_start"):
        prereg.runs("chicas", {("H1", "long"): [(10, 200)]})


def test_run_spec_is_a_valid_strategy_spec(discovery):
    for run in discovery[::37]:
        assert StrategySpec.model_validate(run.spec.model_dump()) == run.spec
