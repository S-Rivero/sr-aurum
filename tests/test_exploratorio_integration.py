"""
Test de integracion entre frentes del exploratorio (EXPLORATORIO_DISENO.md,
6.1, fila "Test de integracion"; paso 10).

Es el primer punto donde el pre-registro (G), el schema (C), la SMA (D), el
motor (A), las metricas (E1) y la meseta y la decision (E2) se prueban juntos,
sobre velas sinteticas (nunca `data/`):

1. Cada celda del pre-registro resuelve y corre en el motor real, en las dos
   variantes: los perpetuos con una serie de funding sintetica; el oro (y PAXG
   spot, y todo lo de `no_funding`) con funding vacio.
2. Los trades de una celda de cada familia y variante no cambian al truncar
   las velas (el guard de M1, con los arboles del pre-registro).
3. Lo que devuelve el motor pasa por `validate_trade`, `metrics.py`,
   `plateau.py` y `decision.py` sin adaptar nada, y componer `trade_net` da el
   final del equity.
4. La regla trivial (`sma_above(1d, 200)` / `sma_cross_down(1d, 200)`) corre
   con la SMA.

Las velas son cortas pero cubren el warmup de la peor celda de cada familia:
`trade_start` es la primera vela mas `Preregistro.worst_warmup`, la misma regla
que fija el inicio evaluable de 1.3.
"""

from __future__ import annotations

import math
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from sr_aurum.backtest import metrics
from sr_aurum.backtest.position import trade_net, validate_trade
from sr_aurum.backtest.simple import run_backtest
from sr_aurum.config.loader import resolve
from sr_aurum.config.schema import StrategySpec
from sr_aurum.research import decision, plateau
from sr_aurum.research.benchmarks import buy_and_hold
from sr_aurum.research.preregistro import Preregistro, Run, load_preregistro
from tests.helpers_backtest import synthetic_ohlcv

REPO = Path(__file__).resolve().parents[1]
YAML_PATH = REPO / "config" / "research" / "exploratorio.yaml"

# Velas evaluables despues del warmup de la peor celda, por familia (en velas de la base).
EVALUABLE = {"H1": 1500, "H2": 700, "H3": 700, "H4": 3000, "H5": 1500, "H6": 3000, "H7": 1500}
FREQ = {"1h": "1h", "4h": "4h", "1d": "1D"}
VOL = {"1h": 0.006, "4h": 0.012, "1d": 0.02}


@pytest.fixture(scope="module")
def prereg() -> Preregistro:
    return load_preregistro(YAML_PATH)


def _candles(n: int, base_tf: str, *, seed: int, trend: float = 0.15) -> pd.DataFrame:
    """
    Caminata geometrica con tramos de 150 velas de alza y de baja (deriva de
    `trend` desvios por vela: tendencias, reversiones y trades de los dos lados),
    gaps chicos en la apertura y mechas. Arranca a medianoche UTC: el 1d que
    sale de la base tiene dias completos.
    """
    rng = np.random.default_rng(seed)
    vol = VOL[base_tf]
    regime = np.repeat(rng.choice([-1.0, 1.0], size=n // 150 + 1), 150)[:n]
    returns = rng.normal(0.0, vol, n) + regime * vol * trend
    close = 100.0 * np.exp(np.cumsum(returns))
    opens = np.concatenate(([100.0], close[:-1])) * np.exp(rng.normal(0.0, vol / 4, n))
    highs = np.maximum(opens, close) * (1.0 + rng.uniform(0.0, vol, n))
    lows = np.minimum(opens, close) * (1.0 - rng.uniform(0.0, vol, n))
    return synthetic_ohlcv(close, opens=opens, highs=highs, lows=lows, freq=FREQ[base_tf], start="2020-01-01")


def _daily(base: pd.DataFrame) -> pd.DataFrame:
    """1d desde la base, como lo resamplea el store. El ultimo dia puede quedar incompleto."""
    agg = {"open": "first", "high": "max", "low": "min", "close": "last", "volume": "sum"}
    return base.resample("1D").agg(agg).dropna()


def _frames(run: Run, base: pd.DataFrame) -> dict[str, pd.DataFrame]:
    """Los marcos que el runner le pasa al motor (copias: el pipeline agrega columnas)."""
    dfs = {run.base_tf: base.copy()}
    if run.base_tf != "1d" and "1d" in resolve(run.spec).warmup_reqs:
        dfs["1d"] = _daily(base)
    return dfs


def _funding(run: Run, prereg: Preregistro, base: pd.DataFrame, *, seed: int) -> pd.Series:
    """Eventos cada 8 h (perpetuo) o una serie vacia (instrumento en `no_funding`), como en el runner."""
    if run.instrumento in prereg.no_funding:
        assert run.serie_funding is None
        return pd.Series([], index=pd.DatetimeIndex([], tz="UTC"), dtype=np.float64, name="rate")
    assert run.serie_funding is not None
    times = pd.date_range(base.index[0], base.index[-1] + pd.Timedelta("1D"), freq="8h")
    rates = np.random.default_rng(seed).normal(0.0001, 0.0005, len(times))
    return pd.Series(rates, index=times, dtype=np.float64, name="rate")


class _Market:
    """Velas sinteticas de una familia, con el `trade_start` de su peor celda."""

    def __init__(
        self,
        prereg: Preregistro,
        familia: str,
        *,
        seed: int,
        evaluable: int | None = None,
        trend: float = 0.15,
    ) -> None:
        base_tf = prereg.runs("verificacion", {(familia, "long"): [prereg.cells(familia)[0]]})[0].base_tf
        candle = pd.Timedelta(FREQ[base_tf])
        warmup = prereg.worst_warmup(familia)
        self.warmup_candles = int(warmup / candle)
        self.evaluable = EVALUABLE[familia] if evaluable is None else evaluable
        self.base = _candles(self.warmup_candles + self.evaluable, base_tf, seed=seed, trend=trend)
        self.trade_start = self.base.index[0] + warmup
        assert self.base.index[self.warmup_candles] == self.trade_start


def _one_per_cell(prereg: Preregistro) -> list[Run]:
    """
    Una corrida de descubrimiento por (familia, variante, celda) y por "con o
    sin funding": los perpetuos de busqueda dan la misma estrategia, y el oro y
    PAXG spot son el caso sin funding (mercado spot en "solo largo").
    """
    out, seen = [], set()
    for run in prereg.runs("descubrimiento"):
        key = (run.familia, run.variante, run.cell, run.instrumento in prereg.no_funding)
        if key not in seen:
            seen.add(key)
            out.append(run)
    return out


# ---------------------------------------------------------------------------
# 1. Cada celda resuelve y corre en el motor, en las dos variantes
# ---------------------------------------------------------------------------


@pytest.mark.slow
def test_every_cell_runs_in_the_engine_in_both_variants(prereg):
    runs = _one_per_cell(prereg)
    # 240 celdas (las 204 de H1 a H5 y las 18 de H6 y de H7), mas las 54 de H2 sin funding (PAXG spot).
    assert len(runs) == 240 + 54
    markets = {f: _Market(prereg, f, seed=10 + i) for i, f in enumerate(prereg.families)}
    summary: dict[tuple[str, str, bool], dict] = {}
    for i, run in enumerate(runs):
        market = markets[run.familia]
        funding = _funding(run, prereg, market.base, seed=i)
        result = run_backtest(
            resolve(run.spec),
            _frames(run, market.base),
            prereg.cost,
            trade_start=market.trade_start,
            funding=funding,
        )
        assert result.strategy_id == run.spec.strategy_id
        assert result.conflicts == 0, f"{run.spec.strategy_id}: las condiciones de los dos lados se excluyen"
        assert result.equity.index[0] == market.trade_start
        for trade in result.trades:
            validate_trade(trade)
            assert trade["entry_time"] > market.trade_start
        if run.variante == "long":
            assert result.short_entry_signal is None
            assert all(t["side"] == "long" for t in result.trades)
        s = summary.setdefault(
            (run.familia, run.variante, run.instrumento in prereg.no_funding),
            {"cells": 0, "with_trades": 0, "sides": set(), "funding": set()},
        )
        s["cells"] += 1
        s["with_trades"] += bool(result.trades)
        s["sides"] |= {t["side"] for t in result.trades}
        s["funding"] |= {t["funding_pct"] != 0.0 for t in result.trades}

    for (familia, variante, no_funding), s in summary.items():
        where = (familia, variante, "sin funding" if no_funding else "con funding")
        assert s["with_trades"] >= s["cells"] // 2, (
            f"{where}: pocas celdas con trades, el test no prueba nada"
        )
        assert s["sides"] == ({"long"} if variante == "long" else {"long", "short"}), where
        # El perpetuo cobra funding (no todo trade cruza un evento); el oro y PAXG spot, nada.
        if no_funding:
            assert s["funding"] == {False}, where
        else:
            assert True in s["funding"], where
    assert {k[:2] for k in summary} == {(f, v) for f in prereg.families for v in ("long", "both")}


# ---------------------------------------------------------------------------
# 2. Guard de look-ahead (M1) con una celda de cada familia y variante
# ---------------------------------------------------------------------------


def _middle_cell(prereg: Preregistro, familia: str) -> tuple:
    return tuple(values[len(values) // 2] for values in prereg.grid(familia).values())


def _keys(trades: list[dict]) -> list[tuple]:
    keys = ("side", "entry_time", "exit_time", "entry_price", "exit_price", "reason", "funding_pct")
    return [tuple(t[k] for k in keys) for t in trades if t["reason"] != "end"]


CASES = [(f, v) for f in ("H1", "H2", "H3", "H4", "H5", "H6", "H7") for v in ("long", "both")]


@pytest.mark.slow
@pytest.mark.parametrize("familia,variante", CASES, ids=[f"{f}-{v}" for f, v in CASES])
def test_trades_are_truncation_invariant_for_every_family(prereg, familia, variante):
    """
    Cortar las velas en `t` no cambia ningun trade que termina hasta `t` (ni
    su funding), no aparece ninguno nuevo, y las entradas hasta `t` son las
    mismas (la de un trade que en la corrida cortada queda abierto, `end`,
    incluida): una entrada en `t` la decidio el cierre de `t - 1`. H1 corre en
    el oro (funding vacio); las demas, en el primer perpetuo de busqueda, con
    funding cada 8 h.
    """
    cell = _middle_cell(prereg, familia)
    run = next(
        r
        for r in prereg.runs("verificacion", {(familia, variante): [cell]})
        if r.instrumento == prereg.search_instruments(familia)[0]
    )
    market = _Market(prereg, familia, seed=100 + CASES.index((familia, variante)))
    base = market.base
    index = base.index
    funding = _funding(run, prereg, base, seed=7)
    strategy = resolve(run.spec)

    def until(t: int) -> list[dict]:
        frames = _frames(run, base.iloc[: t + 1])
        return run_backtest(
            strategy, frames, prereg.cost, trade_start=market.trade_start, funding=funding
        ).trades

    def entries(trades: list[dict], t: int) -> list[tuple]:
        return [
            (x["side"], x["entry_time"], x["entry_price"])
            for x in trades
            if index.get_loc(x["entry_time"]) <= t
        ]

    full_trades = until(len(base) - 1)
    full = _keys(full_trades)
    assert len(full) >= 3, f"pocos trades para que el guard pruebe algo: {len(full)}"
    if variante == "both":
        assert {k[0] for k in full} == {"long", "short"}
    if run.instrumento not in prereg.no_funding:
        assert any(k[6] != 0.0 for k in full)

    exits = [index.get_loc(k[2]) for k in full]
    start = market.warmup_candles
    cuts = set(range(start, len(base) - 1, max(1, (len(base) - start) // 8)))
    for k in full[:10]:
        for at in (index.get_loc(k[1]), index.get_loc(k[2])):
            cuts.update(range(at - 2, at + 2))
    for t in sorted(c for c in cuts if start <= c < len(base) - 1):
        truncated = until(t)
        expected = [k for k, stop in zip(full, exits, strict=True) if stop <= t]
        where = f"LOOK-AHEAD: {run.spec.strategy_id} truncando en t={t}"
        assert _keys(truncated) == expected, where
        assert entries(truncated, t) == entries(full_trades, t), where


# ---------------------------------------------------------------------------
# 3. Motor -> metricas -> meseta -> decision, sin adaptar nada
# ---------------------------------------------------------------------------


def _metrics(result, base: pd.DataFrame, events: pd.Series, cost, candle_hours: float) -> dict:
    """El set de la seccion 4 sobre una corrida, con las funciones de `metrics.py` tal cual."""
    equity = result.equity
    index = equity.index
    window = base.loc[index]
    opens, closes = window["open"].to_numpy(), window["close"].to_numpy()
    trades = result.trades
    m = {
        "cagr": metrics.cagr(equity),
        "max_dd": metrics.max_drawdown(equity),
        "calmar": metrics.calmar(equity),
        "sharpe": metrics.sharpe(equity),
        "longest_flat_days": metrics.longest_flat_days(equity),
        "adverse_dd": metrics.adverse_drawdown(index, trades, cost),
        # La MISMA serie de eventos que se le paso a run_backtest.
        "timing_excess": metrics.timing_excess(index, trades, cost, opens, closes, events),
        "timing_long": metrics.timing_excess(index, trades, cost, opens, closes, events, side="long"),
        "timing_short": metrics.timing_excess(index, trades, cost, opens, closes, events, side="short"),
        "timing_sin_funding": metrics.timing_excess(
            index, trades, cost, opens, closes, events, with_funding=False
        ),
        "sides": metrics.side_fractions(index, trades),
        "stats": metrics.trade_stats(trades, cost),
        "stats_long_sin_funding": metrics.trade_stats(trades, cost, side="long", with_funding=False),
        "profile": metrics.trade_profile(trades, candle_hours),
        "dd20": metrics.cagr_at_target_dd(index, trades, cost, 0.20),
        "dd33": metrics.cagr_at_target_dd(index, trades, cost, 0.33),
        "breakeven": metrics.breakeven_cost(trades),
        "breakeven_log": metrics.breakeven_cost(trades, log=True),
        "hash": metrics.trades_hash(trades),
    }
    return m


def _neighborhood(grid, values: dict, center: tuple, inert: set[str]) -> list[float]:
    """Valores de las vecinas que cuentan: sin las de un eje inerte (seccion 5)."""
    names = list(grid)
    out = []
    for n in plateau.neighbors(grid, center):
        (axis,) = [names[i] for i in range(len(names)) if n[i] != center[i]]
        if axis not in inert:
            out.append(values[n])
    return out


def _light(result, cost, opens, closes, events) -> dict:
    """Lo que la meseta y la decision leen de cada celda."""
    index = result.equity.index
    return {
        "calmar": metrics.calmar(result.equity),
        "sharpe": metrics.sharpe(result.equity),
        "timing_excess": metrics.timing_excess(index, result.trades, cost, opens, closes, events),
        "n": metrics.trade_stats(result.trades, cost)["n"],
        "hash": metrics.trades_hash(result.trades),
        "breakeven": metrics.breakeven_cost(result.trades),
    }


@pytest.mark.slow
def test_engine_output_feeds_metrics_plateau_and_decision(prereg):
    """
    H5 "largo y corto" sobre dos instrumentos sinteticos de busqueda (sin
    deriva: la reversion da muestra para el criterio 4), con funding: toda la
    grilla en descubrimiento y en verificacion, el set completo de metricas en
    el centro, y el tablero de la seccion 5.
    """
    familia, variante = "H5", "both"
    grid = prereg.grid(familia)
    cells = prereg.cells(familia)
    cost = prereg.cost
    th = prereg.thresholds
    instruments = {"A": 41, "B": 42}

    runs = [
        r
        for r in prereg.runs("descubrimiento")
        if r.familia == familia and r.variante == variante and r.instrumento == "BTCUSDT"
    ]
    assert [r.cell for r in runs] == cells
    discovery: dict[str, dict] = {}
    verification: dict[str, dict] = {}
    gate: dict[str, dict] = {}
    full: dict[str, dict] = {}
    events_by: dict[str, pd.Series] = {}
    for name, seed in instruments.items():
        market = _Market(prereg, familia, seed=seed, evaluable=4500, trend=0.0)
        base = market.base
        inner = base.index[market.warmup_candles + 2 * market.evaluable // 3]
        # Una serie de eventos por instrumento: la MISMA va a run_backtest y a timing_excess.
        events = events_by[name] = _funding(runs[0], prereg, base, seed=seed)
        stages = {
            "disc": (base.loc[: inner - pd.Timedelta("1ns")], market.trade_start),
            "ver": (base, inner),
        }
        discovery[name], verification[name], full[name] = {}, {}, {}
        for run in runs:
            strategy = resolve(run.spec)
            for stage, (frame, start) in stages.items():
                result = run_backtest(strategy, _frames(run, frame), cost, trade_start=start, funding=events)
                assert result.ruined_at is None
                for t in result.trades:
                    validate_trade(t)
                # Componer trade_net da el final del equity (exposicion 1, caja a 0%).
                composed = math.prod(1.0 + trade_net(t, cost) for t in result.trades)
                assert result.equity.iloc[-1] == pytest.approx(composed, rel=1e-9)
                window = frame.loc[result.equity.index]
                opens, closes = window["open"].to_numpy(), window["close"].to_numpy()
                (discovery if stage == "disc" else verification)[name][run.cell] = _light(
                    result, cost, opens, closes, events
                )
                full[name][(stage, run.cell)] = (result, frame)
        window = base.loc[market.trade_start : inner - pd.Timedelta("1ns")]
        bench = buy_and_hold(float(window["open"].iloc[0]), window["close"], cost)
        gate[name] = {"sharpe": metrics.sharpe(bench), "calmar": metrics.calmar(bench)}

    # Meseta: ejes inertes, centro y medianas, con las firmas de 2.1.
    inert = {
        n: plateau.inert_axes(grid, {c: m["hash"] for c, m in discovery[n].items()}) for n in instruments
    }
    calmar = {n: {c: m["calmar"] for c, m in discovery[n].items()} for n in instruments}
    n_trades = {n: {c: m["n"] for c, m in discovery[n].items()} for n in instruments}
    center = plateau.choose_center(grid, calmar, n_trades, th.min_trades[familia], inert=inert)
    assert center is not None, "las velas sinteticas tienen que dejar alguna celda elegible"
    assert not plateau.is_corner(grid, center)

    def median(n: str, values: dict) -> float:
        return plateau.neighborhood_median(grid, values, center, inert=inert[n])

    inputs = {"familia": familia, "variante": variante, "instrumentos": {}}
    for n in instruments:
        disc, ver = discovery[n], verification[n]
        inputs["instrumentos"][n] = {
            "gate": gate[n],
            "median": {
                "sharpe": median(n, {c: m["sharpe"] for c, m in disc.items()}),
                "calmar": median(n, calmar[n]),
                "timing": median(n, {c: m["timing_excess"] for c, m in disc.items()}),
            },
            "center_calmar": calmar[n][center],
            "neighbor_calmars": _neighborhood(grid, calmar[n], center, inert[n]),
            "n_trades": disc[center]["n"],
            "verification": {
                "timing_center": ver[center]["timing_excess"],
                # Aca la verificacion corre la grilla entera: neighborhood_median pide todas las celdas.
                "timing_median": median(n, {c: m["timing_excess"] for c, m in ver.items()}),
                "n_trades": ver[center]["n"],
            },
            "breakeven": disc[center]["breakeven"],
        }
    # El set completo de la seccion 4 en el centro, en las dos etapas y los dos instrumentos.
    for n in instruments:
        for stage in ("disc", "ver"):
            result, frame = full[n][(stage, center)]
            m = _metrics(result, frame, events_by[n], cost, candle_hours=1.0)
            light = (discovery if stage == "disc" else verification)[n][center]
            assert m["timing_excess"] == light["timing_excess"]
            assert m["timing_long"] + m["timing_short"] == pytest.approx(m["timing_excess"], abs=1e-9)
            assert m["stats"]["n"] == sum(t["reason"] != "end" for t in result.trades) == light["n"]
            assert m["stats_long_sin_funding"]["n"] == sum(
                t["reason"] != "end" and t["side"] == "long" for t in result.trades
            )
            assert sum(m["sides"]) <= 1.0
            for dd in ("dd20", "dd33"):
                assert set(m[dd]) == {"exposure", "cagr", "max_dd", "reached"}

    board = decision.evaluate_variant(inputs, th)
    assert {r.criterio for r in board} == {1, 2, 3, 4, 5, 6}
    assert all(r.estado in decision.ESTADOS for r in board)
    assert {r.instrumento for r in board if r.criterio != 5} == set(instruments)
    passed = decision.variant_passes(board)
    assert isinstance(passed, bool)
    assert decision.conclusion({familia: [variante] if passed else []}) in (
        decision.GO_COMPLETO,
        decision.NO_GO,
    )

    # La segunda cuenta de H1 con las monedas del pre-registro.
    signs = {s: i % 2 == 0 for i, s in enumerate(prereg.crossval_series)}
    votes = decision.h1_crossval_votes(signs, prereg.currencies)
    assert votes["series"] == 13
    assert votes["votos"] == 13 - len(prereg.currencies) + 1


# ---------------------------------------------------------------------------
# 4. La regla trivial corre con la SMA
# ---------------------------------------------------------------------------


def test_trivial_rule_runs_with_the_sma(prereg):
    spec = StrategySpec(
        strategy_id="regla_trivial",
        asset="BTC",
        market="spot",
        direction="long",
        buy={"rule": "sma_above", "params": {"timeframe": "1d", "sma_period": 200}},
        sell={"rule": "sma_cross_down", "params": {"timeframe": "1d", "sma_period": 200}},
    )
    strategy = resolve(spec)
    assert strategy.warmup_reqs == {"1d": 201}
    base = _candles(201 + 900, "1d", seed=5)
    dfs = {"1d": base.copy()}
    # Desde la primera vela con la SMA y su vela previa (warmup 201): asi arranca afuera (M1).
    result = run_backtest(strategy, dfs, prereg.cost, trade_start=base.index[201])
    assert "sma_200" in dfs["1d"].columns
    assert dfs["1d"]["sma_200"].iloc[:199].isna().all() and dfs["1d"]["sma_200"].iloc[199:].notna().all()
    assert len(result.trades) >= 2
    for t in result.trades:
        validate_trade(t)
        assert t["side"] == "long" and t["reason"] in ("signal", "end")
    # Arranca afuera: la primera entrada sale de un flanco de `sma_above`, despues del warmup.
    first = base.index.get_loc(result.trades[0]["entry_time"])
    assert first > 200
    assert result.buy_signal.iloc[first - 1] and not result.buy_signal.iloc[first - 2]
