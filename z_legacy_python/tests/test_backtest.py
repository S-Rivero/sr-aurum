"""
Backtest semilla: entradas, salidas, SL/TP, costo, exposicion, camino de cada
trade, equity por vela, corto, funding y rechazo de ejes no soportados.

Semantica del research exploratorio (`docs/research/EXPLORATORIO_DISENO.md`,
seccion 2): la senal de la vela cerrada `i` llena en la apertura de `i+1`, se
entra solo en el flanco, SL y TP en reposo desde la vela de entrada, SL con gap
en la apertura, y `trade_start` (M1, M3 y M6); costo por lado sin mover los
fills, exposicion, el camino vela a vela de cada trade, el cierre `end` y el
equity mark-to-market por vela con su corte en cero (M4, M5 y M2); los lados
como catalogo, con el corto, el flip, los conflictos y la liquidacion, y el
funding con la hora de cada fill (M7 y M8). Los tests de `equity_curve` y
`funding_path` solos estan en `test_backtest_position.py`; aca se prueba que el
motor los usa. Velas sinteticas de `tests/helpers_backtest.py`.

Los tests "por lado" corren el corto sobre el espejo de las velas alrededor de
100 (`200 - precio`, con `high` y `low` intercambiados) y con las condiciones
del largo movidas a las del corto: con el fill en 100 los niveles del corto son
los espejos de los del largo y el retorno bruto es el mismo.
"""

from __future__ import annotations

import math
from collections.abc import Iterable
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from sr_aurum.backtest import CostSpec, equity_curve, metrics, run_backtest, trade_net, validate_trade
from sr_aurum.config import StrategySpec, load_strategy
from sr_aurum.config.loader import ResolvedStrategy, resolve

from .helpers_backtest import funding_events, make_trade, synthetic_ohlcv
from .test_rules_tree import flag_rule, prepare

REPO_ROOT = Path(__file__).resolve().parents[1]
SMOKE_YAML = REPO_ROOT / "config" / "strategies" / "dev_smoke.yaml"
ZERO = CostSpec(0.0, 0.0)
NO_FUNDING = funding_events({})
SIDES = ("long", "short")


def _flat_ohlcv(idx, price=100.0) -> pd.DataFrame:
    return pd.DataFrame(
        {"open": price, "high": price, "low": price, "close": price, "volume": 1000.0},
        index=idx,
    )


def _bt_strategy(risk: dict, **spec_overrides) -> ResolvedStrategy:
    """ResolvedStrategy con reglas flag, sin pasar por el catalogo de indicadores."""
    flag_rule("_t_buy")
    flag_rule("_t_sell")
    buy_tree = {"rule": "_t_buy", "params": {"timeframe": "1h"}}
    sell_tree = {"rule": "_t_sell", "params": {"timeframe": "1h"}}

    spec = StrategySpec(
        strategy_id="str_bt",
        asset="BTC",
        risk=risk,
        buy=buy_tree,
        sell=sell_tree,
        **spec_overrides,
    )
    return ResolvedStrategy(
        spec=spec,
        base_tf="1h",
        buy=prepare(buy_tree),
        sell=prepare(sell_tree),
        pipeline_reqs={},  # las columnas flag ya vienen pre-cargadas en dfs
        warmup_reqs={"1h": 1},
    )


def _bt_both(risk: dict, **spec_overrides) -> ResolvedStrategy:
    """
    Como `_bt_strategy`, con los dos lados (`direction: both`, en el perpetuo):
    el largo lee `_t_buy` y `_t_sell`, el corto `_t_short` y `_t_cover`.
    """
    for name in ("_t_buy", "_t_sell", "_t_short", "_t_cover"):
        flag_rule(name)
    trees = {
        side: {"rule": rule, "params": {"timeframe": "1h"}}
        for side, rule in (
            ("buy", "_t_buy"),
            ("sell", "_t_sell"),
            ("short_entry", "_t_short"),
            ("short_exit", "_t_cover"),
        )
    }
    axes = {"market": "usdm_perp", "direction": "both", **spec_overrides}
    spec = StrategySpec(strategy_id="str_bt_both", asset="BTC", risk=risk, **trees, **axes)
    return ResolvedStrategy(
        spec=spec,
        base_tf="1h",
        buy=prepare(trees["buy"]),
        sell=prepare(trees["sell"]),
        pipeline_reqs={},
        warmup_reqs={"1h": 1},
        short_entry=prepare(trees["short_entry"]),
        short_exit=prepare(trees["short_exit"]),
    )


def _on(n: int, at: Iterable[int]) -> list[bool]:
    """Condicion prendida solo en las velas `at`."""
    at = set(at)
    return [i in at for i in range(n)]


def _flagged(
    df: pd.DataFrame,
    buy: Iterable[int] = (),
    sell: Iterable[int] = (),
    short: Iterable[int] = (),
    cover: Iterable[int] = (),
) -> pd.DataFrame:
    """
    Las velas con las condiciones prendidas donde se pide: entrada (`buy`) y
    salida (`sell`) del largo, y entrada (`short`) y salida (`cover`) del corto.
    """
    df = df.copy()
    df["flag__t_buy"] = _on(len(df), buy)
    df["flag__t_sell"] = _on(len(df), sell)
    df["flag__t_short"] = _on(len(df), short)
    df["flag__t_cover"] = _on(len(df), cover)
    return df


def _mirror(df: pd.DataFrame) -> pd.DataFrame:
    """
    El espejo de las velas alrededor de 100, con las condiciones del largo
    movidas al corto: lo que el largo hacia sobre `df` lo hace el corto aca.
    """
    out = df.copy()
    out["open"], out["close"] = 200.0 - df["open"], 200.0 - df["close"]
    out["high"], out["low"] = 200.0 - df["low"], 200.0 - df["high"]
    out["flag__t_short"], out["flag__t_cover"] = df["flag__t_buy"], df["flag__t_sell"]
    out["flag__t_buy"] = out["flag__t_sell"] = False
    return out


def _run_side(side: str, df: pd.DataFrame, risk: dict, cost: CostSpec = ZERO, **kwargs):
    """
    Corre `df` (escrito para el largo) del lado pedido: el largo en "solo largo";
    el corto en una estrategia `both`, sobre el espejo de las velas.
    """
    if side == "long":
        return run_backtest(_bt_strategy(risk=risk), {"1h": df}, cost, **kwargs)
    return run_backtest(_bt_both(risk), {"1h": _mirror(df)}, cost, funding=NO_FUNDING, **kwargs)


def _px(side: str, price: float) -> float:
    """El precio del largo, o su espejo en el corto."""
    return price if side == "long" else 200.0 - price


def _level(side: str, pct: float) -> float:
    """Nivel de un stop a `pct` del fill en 100: `100 x (1 - s x pct)`."""
    return 100.0 * (1.0 - pct) if side == "long" else 100.0 * (1.0 + pct)


def _flat(n: int, price: float = 100.0) -> pd.DataFrame:
    return synthetic_ohlcv([price] * n)


def _with_candle(df: pd.DataFrame, i: int, **ohlc: float) -> pd.DataFrame:
    """Cambia columnas de la vela `i` (open, high, low, close)."""
    df = df.copy()
    for column, value in ohlc.items():
        df.iloc[i, df.columns.get_loc(column)] = value
    return df


def _spans(trades: list[dict], index: pd.Index) -> list[tuple[int, int, str]]:
    """(vela de entrada, vela de salida, motivo) de cada trade, por posicion."""
    return [(index.get_loc(t["entry_time"]), index.get_loc(t["exit_time"]), t["reason"]) for t in trades]


# ---------------------------------------------------------------------------
# 1. Ciclo de vida de un trade
# ---------------------------------------------------------------------------


def test_signal_roundtrip():
    """La senal de la vela 2 compra en la apertura de la 3; la de la 5 vende en la apertura de la 6."""
    idx = pd.date_range("2024-01-01", periods=8, freq="1h")
    df = _flat_ohlcv(idx)
    prices = [100, 100, 100, 105, 108, 110, 112, 112]
    for col in ("open", "high", "low", "close"):
        df[col] = prices
    df["flag__t_buy"] = [False, False, True, False, False, False, False, False]
    df["flag__t_sell"] = [False, False, False, False, False, True, False, False]

    result = run_backtest(_bt_strategy(risk={}), {"1h": df}, cost=ZERO)

    assert result.stats["n_trades"] == 1
    trade = result.trades[0]
    assert trade["side"] == "long"
    assert (trade["entry_time"], trade["exit_time"]) == (idx[3], idx[6])
    assert trade["entry_price"] == 105
    assert trade["exit_price"] == 112
    assert trade["reason"] == "signal"
    assert trade["gross_pct"] == pytest.approx(112 / 105 - 1)
    assert trade_net(trade, ZERO) == pytest.approx(112 / 105 - 1)
    assert result.equity.iloc[-1] == pytest.approx(112 / 105)


def test_sl_beats_tp_in_the_same_candle():
    """Si SL y TP caen en la misma vela gana el SL (criterio conservador)."""
    # Entra en la apertura de la vela 2 (100). Vela 3: el low toca el SL (95) y
    # el high toca el TP (110) a la vez.
    df = _flagged(_with_candle(_flat(5), 3, low=90.0, high=115.0), buy=[1])

    result = run_backtest(_bt_strategy(risk={"sl_pct": 0.05, "tp_pct": 0.10}), {"1h": df}, cost=ZERO)

    assert result.stats["n_trades"] == 1
    assert result.trades[0]["reason"] == "sl"
    assert trade_net(result.trades[0], ZERO) == pytest.approx(-0.05)


def test_take_profit_fires():
    df = _flagged(_with_candle(_flat(5), 3, high=115.0), buy=[1])

    result = run_backtest(_bt_strategy(risk={"sl_pct": 0.05, "tp_pct": 0.10}), {"1h": df}, cost=ZERO)

    assert result.trades[0]["reason"] == "tp"
    assert trade_net(result.trades[0], ZERO) == pytest.approx(0.10)


def test_no_signal_means_no_trades():
    idx = pd.date_range("2024-01-01", periods=5, freq="1h")
    df = _flat_ohlcv(idx)
    df["flag__t_buy"] = False
    df["flag__t_sell"] = False

    result = run_backtest(_bt_strategy(risk={}), {"1h": df}, cost=ZERO)
    assert result.stats["n_trades"] == 0
    assert result.stats["total_return_pct"] == 0.0
    assert result.stats["max_drawdown_pct"] == 0.0
    assert result.trades == []
    assert result.ruined_at is None
    pd.testing.assert_series_equal(result.equity, pd.Series(1.0, index=idx, name="equity"))


def test_stats_follow_the_convention_of_metrics():
    """
    Mejora b del paso 9e: `stats` sale de `metrics.py`. El drawdown es una
    fraccion positiva (`max_drawdown` del equity), el acierto y la expectativa
    son los de `trade_stats` (sin los `end`), y sin trades el acierto es `nan`,
    no un 0 inventado.
    """
    df = _flagged(synthetic_ohlcv([100.0, 100.0, 95.0, 80.0, 100.0, 90.0, 85.0, 120.0]), buy=[1, 5], sell=[3])
    cost = CostSpec(0.001, 0.0)
    result = run_backtest(_bt_strategy(risk={}), {"1h": df}, cost)
    assert [t["reason"] for t in result.trades] == ["signal", "end"]
    per_trade = metrics.trade_stats(result.trades, cost)
    assert result.stats["max_drawdown_pct"] == metrics.max_drawdown(result.equity) > 0.0
    assert result.stats["n_trades"] == per_trade["n"] == 1
    assert result.stats["win_rate"] == per_trade["win_rate"] == 0.0  # el unico cerrado pierde
    assert result.stats["avg_pnl_pct"] == per_trade["expectancy"]

    idle = run_backtest(_bt_strategy(risk={}), {"1h": _flagged(synthetic_ohlcv([100.0] * 5))}, cost)
    assert idle.stats["n_trades"] == 0
    assert math.isnan(idle.stats["win_rate"])
    assert idle.stats["max_drawdown_pct"] == 0.0


# ---------------------------------------------------------------------------
# 2. Apertura siguiente y entrada en el flanco (M1)
# ---------------------------------------------------------------------------


def test_entry_fills_at_next_open():
    """La senal de la vela cerrada 2 llena en la apertura de la 3, no en el cierre de la 2."""
    closes = [100.0, 100.0, 104.0, 106.0, 106.0, 106.0]
    opens = [100.0, 100.0, 100.0, 103.0, 106.0, 106.0]  # la 3 abre con gap: 103, no 104
    df = _flagged(synthetic_ohlcv(closes, opens=opens), buy=[2], sell=[4])

    result = run_backtest(_bt_strategy(risk={}), {"1h": df}, cost=ZERO)

    assert len(result.trades) == 1
    trade = result.trades[0]
    assert trade["entry_time"] == df.index[3]
    assert trade["entry_price"] == 103.0


def test_signal_on_last_candle_does_not_enter():
    """
    Un flanco en la ultima vela no tiene apertura siguiente: no entra. La ultima
    vela cae muy por debajo de cualquier SL, asi que una entrada adentro de ella
    (en su apertura o su cierre) se veria como un trade `sl`; sin SL, como un
    trade `end` que entra en la ultima vela.
    """
    raw = _with_candle(_flat(6), 5, low=50.0)
    df = _flagged(raw, buy=[1, 5], sell=[3])

    for risk in ({"sl_pct": 0.05}, {}):
        result = run_backtest(_bt_strategy(risk=risk), {"1h": df}, cost=ZERO)

        spans = _spans(result.trades, df.index)
        assert [s for s in spans if s[0] == 5] == [], f"entro adentro de la ultima vela ({risk})"
        assert spans == [(2, 4, "signal")]

    # Control: el flanco de la anteultima vela si entra en la apertura de la
    # ultima, y sin SL queda abierto al final: un `end` de una sola vela.
    control = _flagged(raw, buy=[1, 4], sell=[3])
    result = run_backtest(_bt_strategy(risk={}), {"1h": control}, cost=ZERO)
    assert _spans(result.trades, df.index) == [(2, 4, "signal"), (5, 5, "end")]


def test_signal_exit_fills_at_next_open():
    """La senal de salida de la vela 4 llena en la apertura de la 5."""
    closes = [100.0, 100.0, 100.0, 100.0, 110.0, 120.0, 120.0]
    opens = [100.0, 100.0, 100.0, 100.0, 100.0, 115.0, 120.0]  # la 5 abre en 115, no en 110
    df = _flagged(synthetic_ohlcv(closes, opens=opens), buy=[1], sell=[4])

    result = run_backtest(_bt_strategy(risk={}), {"1h": df}, cost=ZERO)

    assert len(result.trades) == 1
    trade = result.trades[0]
    assert trade["reason"] == "signal"
    assert trade["exit_time"] == df.index[5]
    assert trade["exit_price"] == 115.0


def test_sl_can_fire_on_the_entry_candle():
    """
    El fill es la apertura de la vela de entrada y toda la vela ocurre despues:
    el SL esta en reposo desde ahi y puede llenar en esa misma vela.
    """
    df = _flagged(_with_candle(_flat(4), 2, low=90.0), buy=[1])

    result = run_backtest(_bt_strategy(risk={"sl_pct": 0.05}), {"1h": df}, cost=ZERO)

    assert len(result.trades) == 1
    trade = result.trades[0]
    assert trade["reason"] == "sl"
    assert trade["entry_time"] == trade["exit_time"] == df.index[2]
    assert trade["entry_price"] == 100.0
    assert trade["exit_price"] == 100.0 * (1.0 - 0.05)


@pytest.mark.parametrize("side", SIDES)
def test_no_reentry_after_stop_until_new_signal(side):
    """
    Despues de un stop, la condicion de entrada todavia prendida no vuelve a
    entrar: hace falta que se apague y se vuelva a prender (A8). Un flanco en la
    misma vela del stop si entra: es una senal nueva. En los dos lados.
    """
    # Flancos de entrada en 1, 7 y 10. Stops en las velas 3 y 10.
    df = _with_candle(_with_candle(_flat(15), 3, low=90.0), 10, low=90.0)
    df = _flagged(df, buy=[1, 2, 3, 4, 5, 7, 10], sell=[12])

    result = _run_side(side, df, {"sl_pct": 0.05})

    assert {t["side"] for t in result.trades} == {side}
    assert _spans(result.trades, df.index) == [
        (2, 3, "sl"),  # la condicion sigue prendida en 3, 4 y 5: no reentra
        (8, 10, "sl"),  # se apago en 6 y se prendio en 7
        (11, 13, "signal"),  # se apago en 9 y se prendio en 10, la vela del stop
    ]


def test_state_already_on_at_start_does_not_enter():
    """Una condicion prendida desde la primera vela no entra; si, cuando se apaga y se prende."""
    df = _flagged(_flat(9), buy=[0, 1, 2, 3, 5], sell=[7])

    result = run_backtest(_bt_strategy(risk={}), {"1h": df}, cost=ZERO)

    assert _spans(result.trades, df.index) == [(6, 8, "signal")]


# ---------------------------------------------------------------------------
# 3. Fill del SL y del TP (M3)
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("side", SIDES)
def test_sl_gap_fills_at_open(side):
    """
    La vela abre pasado el nivel del SL (95 en el largo, 105 en el corto): llena
    en la apertura, peor que el nivel.
    """
    df = _flagged(_with_candle(_flat(5), 3, open=90.0, low=88.0, close=92.0, high=92.0), buy=[1])

    result = _run_side(side, df, {"sl_pct": 0.05})

    assert len(result.trades) == 1
    trade = result.trades[0]
    assert (trade["side"], trade["reason"]) == (side, "sl")
    assert trade["exit_time"] == df.index[3]
    assert trade["exit_price"] == _px(side, 90.0)


@pytest.mark.parametrize("side", SIDES)
def test_sl_inside_candle_fills_at_level(side):
    """La vela abre antes del nivel y el extremo adverso lo atraviesa: llena en el nivel."""
    df = _flagged(_with_candle(_flat(5), 3, open=99.0, low=90.0, close=98.0, high=99.0), buy=[1])

    result = _run_side(side, df, {"sl_pct": 0.05})

    assert len(result.trades) == 1
    trade = result.trades[0]
    assert (trade["side"], trade["reason"]) == (side, "sl")
    assert trade["exit_price"] == _level(side, 0.05)


@pytest.mark.parametrize("side", SIDES)
def test_tp_gap_fills_at_level(side):
    """
    La vela abre pasado el nivel del TP (110 en el largo, 90 en el corto): una
    orden limite llena en el nivel, no mejor.
    """
    df = _flagged(_with_candle(_flat(5), 3, open=115.0, high=120.0, close=118.0, low=115.0), buy=[1])

    result = _run_side(side, df, {"tp_pct": 0.10})

    assert len(result.trades) == 1
    trade = result.trades[0]
    assert (trade["side"], trade["reason"]) == (side, "tp")
    assert trade["exit_time"] == df.index[3]
    assert trade["exit_price"] == _level(side, -0.10)


# ---------------------------------------------------------------------------
# 4. trade_start (M6)
# ---------------------------------------------------------------------------


def test_no_entry_before_trade_start():
    """
    Ninguna senal de una vela anterior a `trade_start` abre posicion, tampoco
    una condicion que se prendio antes y sigue prendida. La senal de la vela
    `trade_start` si.
    """
    strategy = _bt_strategy(risk={})
    # Flancos en 1 y 3 (antes del corte, en 5); la condicion sigue prendida en
    # 5 y 6. Flanco nuevo en 8.
    df = _flagged(_flat(12), buy=[1, 3, 4, 5, 6, 8], sell=[2, 10])
    trade_start = df.index[5]

    without = run_backtest(strategy, {"1h": df.copy()}, cost=ZERO)
    assert _spans(without.trades, df.index) == [(2, 3, "signal"), (4, 11, "signal")]

    result = run_backtest(strategy, {"1h": df.copy()}, cost=ZERO, trade_start=trade_start)
    assert _spans(result.trades, df.index) == [(9, 11, "signal")]

    # Borde: el flanco de la vela anterior al corte no entra; el de la vela del corte, si.
    before = _flagged(_flat(9), buy=[4], sell=[6])
    at = _flagged(_flat(9), buy=[5], sell=[6])
    assert run_backtest(strategy, {"1h": before}, cost=ZERO, trade_start=trade_start).trades == []
    assert _spans(
        run_backtest(strategy, {"1h": at}, cost=ZERO, trade_start=trade_start).trades, at.index
    ) == [(6, 7, "signal")]


def _random_walk(n: int, *, seed: int, freq: str = "1h", start: str = "2024-01-01", vol: float = 0.01):
    """Velas de una caminata geometrica, con gaps chicos en la apertura y mechas."""
    rng = np.random.default_rng(seed)
    close = 100.0 * np.exp(np.cumsum(rng.normal(0.0, vol, n)))
    opens = np.concatenate(([100.0], close[:-1])) * np.exp(rng.normal(0.0, vol / 4, n))
    body_hi = np.maximum(opens, close)
    body_lo = np.minimum(opens, close)
    highs = body_hi * (1.0 + rng.uniform(0.0, vol, n))
    lows = body_lo * (1.0 - rng.uniform(0.0, vol, n))
    return synthetic_ohlcv(close, opens=opens, highs=highs, lows=lows, freq=freq, start=start)


def _resolved(buy: dict, sell: dict, risk: dict | None = None) -> ResolvedStrategy:
    return resolve(StrategySpec(strategy_id="str_bt_rules", asset="BTC", risk=risk or {}, buy=buy, sell=sell))


def _ema_cross(timeframe: str, fast: int, slow: int) -> tuple[dict, dict]:
    params = {"timeframe": timeframe, "ema_fast": fast, "ema_slow": slow}
    return {"rule": "ema_cross_up", "params": params}, {"rule": "ema_cross_down", "params": params}


def test_indicators_see_candles_before_trade_start():
    """
    Los indicadores se calculan con el warmup que esta antes de `trade_start`:
    la senal es la misma que sin `trade_start`, y la primera entrada sale del
    primer flanco de esa senal desde el corte. Recortar las velas en el corte
    daria otra (el control de abajo lo exige, para que el test pueda fallar).
    """
    strategy = _resolved(*_ema_cross("1h", 1, 50))
    df = _random_walk(400, seed=11)
    cut = 200
    trade_start = df.index[cut]

    reference = run_backtest(strategy, {"1h": df.copy()}, cost=ZERO).buy_signal
    result = run_backtest(strategy, {"1h": df.copy()}, cost=ZERO, trade_start=trade_start)

    pd.testing.assert_series_equal(result.buy_signal, reference)
    signal = reference.to_numpy()
    first_edge = next(i for i in range(cut, len(df)) if signal[i] and not signal[i - 1])
    assert result.trades, "la caminata tiene que dar al menos un flanco despues del corte"
    assert result.trades[0]["entry_time"] == df.index[first_edge + 1]

    sliced = run_backtest(strategy, {"1h": df.iloc[cut:].copy()}, cost=ZERO)
    first_sliced = sliced.trades[0]["entry_time"] if sliced.trades else None
    assert first_sliced != result.trades[0]["entry_time"]


# ---------------------------------------------------------------------------
# 5. Guard de look-ahead del motor: los trades no cambian al truncar (M1)
# ---------------------------------------------------------------------------


def _daily_from_hourly(df_1h: pd.DataFrame) -> pd.DataFrame:
    """1d desde el 1h. El bucket del ultimo dia puede quedar incompleto: la alineacion MTF no lo ve."""
    agg = {"open": "first", "high": "max", "low": "min", "close": "last", "volume": "sum"}
    return df_1h.resample("1D").agg(agg).dropna()


def _h1_case():
    buy, sell = _ema_cross("1d", 1, 20)
    df = _random_walk(400, seed=3, freq="1D", start="2020-01-01", vol=0.02)
    return _resolved(buy, sell), "1d", df


def _h2_long_case(risk: dict | None = None):
    n = 30
    buy = {
        "rule": "and",
        "children": [
            {"rule": "ema_trend", "params": {"timeframe": "4h", "ema_period": n}},
            {
                "rule": "adx_strong_trend",
                "params": {"timeframe": "4h", "adx_period": 14, "adx_trend_threshold": 20},
            },
        ],
    }
    sell = {"rule": "ema_cross_down", "params": {"timeframe": "4h", "ema_fast": 1, "ema_slow": n}}
    df = _random_walk(700, seed=5, freq="4h", start="2021-01-01", vol=0.015)
    return _resolved(buy, sell, risk or {"sl_pct": 0.03}), "4h", df


def _mtf_case():
    buy = {
        "rule": "and",
        "children": [
            {"rule": "rsi_oversold_reversal", "params": {"timeframe": "1h", "rsi_period": 14, "rsi_os": 35}},
            {"rule": "ema_trend", "params": {"timeframe": "1d", "ema_period": 5}},
        ],
    }
    sell = {"rule": "rsi_overbought", "params": {"timeframe": "1h", "rsi_period": 14, "rsi_ob": 60}}
    df = _random_walk(1500, seed=5, freq="1h", start="2022-01-01", vol=0.006)
    return _resolved(buy, sell, {"sl_pct": 0.02}), "1h", df


def _h1_perp_case(direction: str, risk: dict | None = None):
    """
    H1 en el perpetuo. En `both` el corto es el espejo: entra con
    `ema_cross_down` y sale con `ema_cross_up`; `long` es la otra variante.
    """
    buy, sell = _ema_cross("1d", 1, 20)
    shorts = {"short_entry": sell, "short_exit": buy} if direction == "both" else {}
    df = _random_walk(400, seed=3, freq="1D", start="2020-01-01", vol=0.02)
    spec = StrategySpec(
        strategy_id=f"str_bt_h1_{direction}",
        asset="BTC",
        market="usdm_perp",
        direction=direction,
        risk=risk or {},
        buy=buy,
        sell=sell,
        **shorts,
    )
    return resolve(spec), "1d", df


def _h1_both_case():
    return _h1_perp_case("both")


def _h1_both_sl_case():
    return _h1_perp_case("both", {"sl_pct": 0.04})


def _random_funding(index: pd.Index, *, seed: int) -> pd.Series:
    """Eventos cada 8 h sobre el rango de las velas, con tasas de los dos signos."""
    times = pd.date_range(index[0], index[-1] + pd.Timedelta("1D"), freq="8h")
    rates = np.random.default_rng(seed).normal(0.0001, 0.0005, len(times))
    return pd.Series(rates, index=times, dtype=np.float64, name="rate")


def _frames(base_tf: str, base: pd.DataFrame, strategy: ResolvedStrategy) -> dict[str, pd.DataFrame]:
    """Los marcos del arbol desde las velas base (copias: el pipeline agrega columnas)."""
    dfs = {base_tf: base.copy()}
    if "1d" in strategy.warmup_reqs and base_tf != "1d":
        dfs["1d"] = _daily_from_hourly(base)
    return dfs


def _keys(trades: list[dict]) -> list[tuple]:
    """
    Lo que identifica un trade (los campos de `trades_hash`), mas su funding.
    Los `end` dependen de donde se corta.
    """
    keys = ("side", "entry_time", "exit_time", "entry_price", "exit_price", "reason", "funding_pct")
    return [tuple(t[k] for k in keys) for t in trades if t["reason"] != "end"]


@pytest.mark.slow
@pytest.mark.parametrize(
    "case",
    [_h1_case, _h2_long_case, _mtf_case, _h1_both_case, _h1_both_sl_case],
    ids=["h1", "h2_long", "mtf", "h1_both", "h1_both_sl"],
)
def test_trades_are_truncation_invariant(case):
    """
    Cortar las velas en `t` no cambia ningun trade que termina hasta `t`
    (tampoco su funding), y no aparece ninguno que no este en la corrida
    completa. Se corta en cada vela donde pasa algo (la de cada senal, entrada y
    salida, y sus vecinas) y en una grilla pareja. Los casos en el perpetuo
    llevan funding con eventos cada 8 h.
    """
    strategy, base_tf, base = case()
    perp = strategy.spec.market == "usdm_perp"
    funding = _random_funding(base.index, seed=4) if perp else None
    full = run_backtest(strategy, _frames(base_tf, base, strategy), cost=ZERO, funding=funding)
    full_keys = _keys(full.trades)
    assert len(full_keys) >= 5, f"pocos trades para que el guard pruebe algo: {len(full_keys)}"
    if strategy.spec.risk.sl_pct is not None:
        assert any(k[5] == "sl" for k in full_keys), "el caso tiene que ejercitar el SL"
    if strategy.spec.direction == "both":
        assert {"long", "short"} <= {k[0] for k in full_keys}, "el caso tiene que ejercitar los dos lados"
        assert any(k[5] == "flip" for k in full_keys), "el caso tiene que ejercitar el flip"
    if perp:
        assert any(k[6] != 0.0 for k in full_keys), "el caso tiene que cobrar funding"

    index = base.index
    exits = [index.get_loc(k[2]) for k in full_keys]
    cuts = set(range(0, len(base), max(1, len(base) // 15)))
    for k in full_keys:
        for at in (index.get_loc(k[1]), index.get_loc(k[2])):
            cuts.update(range(at - 2, at + 2))
    cuts = sorted(t for t in cuts if 0 <= t < len(base) - 1)

    for t in cuts:
        truncated = run_backtest(
            strategy, _frames(base_tf, base.iloc[: t + 1], strategy), cost=ZERO, funding=funding
        )
        expected = [k for k, stop in zip(full_keys, exits, strict=True) if stop <= t]
        assert _keys(truncated.trades) == expected, f"LOOK-AHEAD en el motor: truncando en t={t}"


# ---------------------------------------------------------------------------
# 6. Costo y exposicion (M4, M5)
# ---------------------------------------------------------------------------


def _roundtrip() -> pd.DataFrame:
    """
    Entra en la apertura de la vela 2 (100) y sale por senal en la apertura de
    la 4 (120). El cierre de la vela 2 es 110.
    """
    return _flagged(synthetic_ohlcv([100.0, 100.0, 110.0, 120.0, 120.0, 120.0]), buy=[1], sell=[3])


def _units_end(c: float, f: float, fill: float, price: float, exiting: bool) -> float:
    """
    Equity en unidades, sin la formula de M2: entra `f` del equity 1.0, paga `c`
    sobre ese nocional y compra `q`; al salir paga `c` sobre el nocional `q x price`.
    """
    q = f * (1.0 - c) / fill
    value = (1.0 - f) + q * price
    return value - c * q * price if exiting else value


def test_costs_are_charged_on_both_sides():
    """El costo entra sobre el nocional de entrada y sobre el de salida, no sobre el precio."""
    c = 0.002
    df = _roundtrip()

    result = run_backtest(_bt_strategy(risk={}), {"1h": df}, CostSpec(c, 0.0))

    assert _spans(result.trades, df.index) == [(2, 4, "signal")]
    trade = result.trades[0]
    assert (trade["entry_price"], trade["exit_price"]) == (100.0, 120.0)
    equity = result.equity
    assert (equity.iloc[:2] == 1.0).all()
    # Al cierre de la vela de entrada solo se pago la entrada.
    assert equity.iloc[2] == pytest.approx(_units_end(c, 1.0, 100.0, 110.0, exiting=False))
    final = _units_end(c, 1.0, 100.0, 120.0, exiting=True)
    assert equity.iloc[4:].to_numpy() == pytest.approx([final, final])
    assert final == pytest.approx((1.0 - c) ** 2 * 1.2)
    assert result.stats["total_return_pct"] == pytest.approx(final - 1.0)
    assert result.stats["avg_pnl_pct"] == pytest.approx(final - 1.0)


def test_slippage_adds_to_fee():
    """El slippage se suma al fee por lado: fee 0,1% + slippage 0,15% es lo mismo que un fee de 0,25%."""
    df = _roundtrip()
    strategy = _bt_strategy(risk={})

    split = run_backtest(strategy, {"1h": df.copy()}, CostSpec(0.001, 0.0015))
    merged = run_backtest(strategy, {"1h": df.copy()}, CostSpec(0.0025, 0.0))
    fee_only = run_backtest(strategy, {"1h": df.copy()}, CostSpec(0.001, 0.0))

    np.testing.assert_allclose(split.equity.to_numpy(), merged.equity.to_numpy(), rtol=1e-12)
    assert split.stats["avg_pnl_pct"] == pytest.approx(merged.stats["avg_pnl_pct"], rel=1e-12)
    assert split.equity.iloc[-1] < fee_only.equity.iloc[-1]
    assert split.equity.iloc[-1] == pytest.approx(_units_end(0.0025, 1.0, 100.0, 120.0, exiting=True))


def _assert_same_trades(a: list[dict], b: list[dict]) -> None:
    assert len(a) == len(b)
    for x, y in zip(a, b, strict=True):
        assert {k: v for k, v in x.items() if k != "path"} == {k: v for k, v in y.items() if k != "path"}
        pd.testing.assert_frame_equal(x["path"], y["path"])


def test_trades_do_not_depend_on_cost():
    """
    El costo no mueve ningun fill (M4): con cualquier costo salen los mismos
    trades, con los mismos caminos. Las entradas llenan en la apertura de la vela.
    """
    strategy, base_tf, base = _h2_long_case()

    runs = [
        run_backtest(strategy, _frames(base_tf, base, strategy), cost)
        for cost in (ZERO, CostSpec(0.001, 0.0), CostSpec(0.01, 0.005))
    ]

    trades = runs[0].trades
    assert len(trades) >= 5
    assert {t["reason"] for t in trades} >= {"signal", "sl"}
    for trade in trades:
        assert trade["entry_price"] == base["open"].loc[trade["entry_time"]]
        if trade["reason"] == "signal":
            assert trade["exit_price"] == base["open"].loc[trade["exit_time"]]
    for other in runs[1:]:
        _assert_same_trades(other.trades, trades)
    assert runs[0].equity.iloc[-1] > runs[1].equity.iloc[-1] > runs[2].equity.iloc[-1]


def test_exposure_scales_the_trade():
    """
    Con exposicion `f` entra esa fraccion del equity y el resto queda en caja a
    0% (M5): mismos trades, otro equity.
    """
    c = 0.002
    df = _roundtrip()
    strategy = _bt_strategy(risk={})
    full = run_backtest(strategy, {"1h": df.copy()}, CostSpec(c, 0.0))

    for f in (0.5, 0.25):
        result = run_backtest(strategy, {"1h": df.copy()}, CostSpec(c, 0.0), exposure=f)

        _assert_same_trades(result.trades, full.trades)
        assert result.equity.iloc[2] == pytest.approx(_units_end(c, f, 100.0, 110.0, exiting=False))
        final = _units_end(c, f, 100.0, 120.0, exiting=True)
        assert result.equity.iloc[-1] == pytest.approx(final)
        assert final - 1.0 == pytest.approx(f * (full.equity.iloc[-1] - 1.0))


@pytest.mark.parametrize("exposure", [0.0, -0.5, 1.0 + 1e-9, 2.0, float("nan")])
def test_exposure_out_of_range_is_rejected(exposure):
    """`exposure` fuera de (0, 1] es ValueError en `run_backtest` (el de `equity_curve` esta en position)."""
    with pytest.raises(ValueError, match="exposure"):
        run_backtest(_bt_strategy(risk={}), {"1h": _roundtrip()}, ZERO, exposure=exposure)


# ---------------------------------------------------------------------------
# 7. Camino de cada trade, equity por vela y ruina (M2)
# ---------------------------------------------------------------------------


def _wicks() -> pd.DataFrame:
    """
    Velas con extremos distintos del cierre. Con el flanco en 1 se entra en la
    apertura de la vela 2 (100). La vela 3 baja a 97 y la 4 sube a 107.
    """
    return _flagged(
        synthetic_ohlcv(
            [100.0, 100.0, 103.0, 101.0, 106.0, 108.0, 108.0],
            opens=[100.0, 100.0, 100.0, 103.0, 101.0, 106.0, 108.0],
            highs=[100.0, 100.0, 105.0, 104.0, 107.0, 110.0, 108.0],
            lows=[100.0, 100.0, 99.5, 97.0, 100.0, 105.0, 108.0],
        ),
        buy=[1],
        sell=[4],
    )


@pytest.mark.parametrize("side", SIDES)
@pytest.mark.parametrize(
    ("risk", "exit_at", "reason"),
    [
        ({}, 5, "signal"),  # sin stop: sale en la apertura de la 5
        ({"sl_pct": 0.02}, 3, "sl"),  # el low de la 3 toca 98 (el high del espejo, 102)
        ({"tp_pct": 0.065}, 4, "tp"),  # el high de la 4 toca 106,5 (el low del espejo, 93,5)
    ],
    ids=["signal", "sl", "tp"],
)
def test_trade_path_records_both_extremes(risk, exit_at, reason, side):
    """
    El camino guarda, por vela, el cierre, el extremo adverso (el `low` en el
    largo, el `high` en el corto), el favorable (al reves) y el funding (0 sin
    funding). En la ultima fila los tres valen el fill de salida, salvo el
    adverso con `tp`, que guarda el extremo de la vela.
    """
    df = _wicks()
    adverse, favorable = ("low", "high") if side == "long" else ("high", "low")

    result = _run_side(side, df, risk)

    assert _spans(result.trades, df.index) == [(2, exit_at, reason)]
    trade = result.trades[0]
    assert trade["side"] == side
    exit_price = trade["exit_price"]
    rows = (df if side == "long" else _mirror(df)).iloc[2 : exit_at + 1]
    expected = pd.DataFrame(
        {
            "close": [*rows["close"].iloc[:-1], exit_price],
            "adverse": [*rows[adverse].iloc[:-1], rows[adverse].iloc[-1] if reason == "tp" else exit_price],
            "favorable": [*rows[favorable].iloc[:-1], exit_price],
            "funding": 0.0,
        },
        index=rows.index,
        dtype=np.float64,
    )
    pd.testing.assert_frame_equal(trade["path"], expected, check_freq=False)
    assert trade["funding_pct"] == 0.0
    level = {"signal": _px(side, df["open"].iloc[5]), "sl": _level(side, 0.02), "tp": _level(side, -0.065)}
    assert exit_price == pytest.approx(level[reason])


def test_open_position_at_end_is_marked():
    """
    Una posicion abierta al final se cierra al ultimo cierre con `reason="end"`:
    paga la salida y entra al equity, pero no a las metricas por trade. Su
    ultima fila guarda los dos extremos de la vela.
    """
    c = 0.002
    df = _flagged(
        synthetic_ohlcv(
            [100.0, 100.0, 100.0, 90.0, 115.0, 120.0],
            highs=[100.0, 100.0, 101.0, 100.0, 116.0, 123.0],
            lows=[100.0, 100.0, 99.0, 88.0, 90.0, 114.0],
        ),
        buy=[1],
    )

    result = run_backtest(_bt_strategy(risk={}), {"1h": df}, CostSpec(c, 0.0))

    assert _spans(result.trades, df.index) == [(2, 5, "end")]
    trade = result.trades[0]
    assert trade["exit_price"] == 120.0
    assert trade["gross_pct"] == pytest.approx(0.2)
    last = trade["path"].iloc[-1]
    assert (last["close"], last["adverse"], last["favorable"]) == (120.0, 114.0, 123.0)

    final = _units_end(c, 1.0, 100.0, 120.0, exiting=True)
    assert result.equity.iloc[-1] == pytest.approx(final)
    assert result.equity.iloc[-2] == pytest.approx(_units_end(c, 1.0, 100.0, 115.0, exiting=False))
    assert result.stats["total_return_pct"] == pytest.approx(final - 1.0)
    assert result.stats["n_trades"] == 0
    assert "avg_pnl_pct" not in result.stats
    assert result.ruined_at is None


@pytest.mark.parametrize("side", SIDES)
def test_mtm_drawdown_sees_open_excursion(side):
    """
    El drawdown es mark-to-market por vela: un unico trade ganador que en el
    medio fue 20% en contra tiene un drawdown de 20%, no de cero como sobre
    trades cerrados. En el corto, sobre el espejo: el precio sube a 120 y
    termina en 70; con el fill en 100 el equity marcado es el mismo del largo.
    """
    c = 0.001
    df = _flagged(synthetic_ohlcv([100.0, 100.0, 95.0, 80.0, 100.0, 130.0, 130.0]), buy=[1], sell=[5])

    result = _run_side(side, df, {}, CostSpec(c, 0.0))

    assert _spans(result.trades, df.index) == [(2, 6, "signal")]
    assert result.trades[0]["side"] == side
    assert trade_net(result.trades[0], CostSpec(c, 0.0)) > 0.0
    trough = _units_end(c, 1.0, 100.0, 80.0, exiting=False)
    assert result.equity.min() == pytest.approx(trough)
    assert result.stats["max_drawdown_pct"] == pytest.approx(1.0 - trough)
    assert result.stats["max_drawdown_pct"] > 0.19


def test_run_ends_when_a_trade_wipes_the_equity():
    """
    Si un trade deja el equity en cero o menos, la corrida termina: ese trade
    queda registrado, no se abre ningun otro, el equity vale 0 desde la vela
    donde llego a cero y `ruined_at` la dice. En el largo sin funding el equity
    solo llega a cero con un costo de 100% por lado (fee 50% + slippage 50%),
    que lo deja en cero exacto al entrar. Con exposicion 0,5 el mismo costo no
    lo deja en cero, y la corrida sigue. El caso natural esta en
    `test_run_ends_when_a_short_is_liquidated_through_a_gap`.
    """
    df = _flagged(_flat(10), buy=[1, 5], sell=[3, 7])
    strategy = _bt_strategy(risk={})
    wipe = CostSpec(0.5, 0.5)

    control = run_backtest(strategy, {"1h": df.copy()}, ZERO)
    assert _spans(control.trades, df.index) == [(2, 4, "signal"), (6, 8, "signal")]
    assert control.ruined_at is None

    result = run_backtest(strategy, {"1h": df.copy()}, wipe)
    assert _spans(result.trades, df.index) == [(2, 4, "signal")]
    assert result.ruined_at == df.index[2]
    assert (result.equity.iloc[:2] == 1.0).all()
    assert (result.equity.iloc[2:] == 0.0).all()
    assert result.stats["total_return_pct"] == -1.0
    assert result.stats["max_drawdown_pct"] == 1.0

    half = run_backtest(strategy, {"1h": df.copy()}, wipe, exposure=0.5)
    assert _spans(half.trades, df.index) == _spans(control.trades, df.index)
    assert half.ruined_at is None
    assert half.equity.iloc[-1] == pytest.approx(0.25)


def test_run_ends_when_a_short_is_liquidated_through_a_gap():
    """
    El caso natural de la ruina: un corto a 1x cuya liquidacion (+90%, 190)
    llena con gap en la apertura de 210 pierde 110% y deja el equity debajo de
    cero. La corrida termina en esa vela aunque despues haya flancos; con
    exposicion 0,5 el mismo trade no la termina. Lo mismo si el que sale por el
    gap es un `flip`: no se abre el otro lado.
    """
    raw = _with_candle(_flat(10), 4, open=210.0, high=215.0, low=205.0, close=210.0)
    df = _flagged(raw, short=[1, 6], cover=[8])
    strategy = _bt_both({})

    result = run_backtest(strategy, {"1h": df.copy()}, ZERO, funding=NO_FUNDING)

    assert _spans(result.trades, df.index) == [(2, 4, "liq")]
    assert result.trades[0]["exit_price"] == 210.0
    assert result.trades[0]["gross_pct"] == pytest.approx(-1.1)
    assert result.ruined_at == df.index[4]
    assert (result.equity.iloc[:4] > 0.0).all()
    assert (result.equity.iloc[4:] == 0.0).all()
    assert result.stats["total_return_pct"] == -1.0

    half = run_backtest(strategy, {"1h": df.copy()}, ZERO, exposure=0.5, funding=NO_FUNDING)
    assert _spans(half.trades, df.index) == [(2, 4, "liq"), (7, 9, "signal")]
    assert half.ruined_at is None
    assert half.equity.iloc[4] == pytest.approx(1.0 - 0.5 * 1.1)

    # Si el gap llega en la apertura de un flip, el corto sale ahi (`flip`, antes
    # de que la vela toque la liquidacion) y la corrida termina sin abrir el largo.
    flip = _flagged(raw, short=[1], buy=[3])
    result = run_backtest(strategy, {"1h": flip}, ZERO, funding=NO_FUNDING)
    assert [(t["side"], t["reason"], t["exit_price"]) for t in result.trades] == [("short", "flip", 210.0)]
    assert result.ruined_at == df.index[4]
    assert (result.equity.iloc[4:] == 0.0).all()


def test_every_trade_passes_validate_trade():
    """
    Todo trade del motor cumple el contrato de la seccion 2.1, con todos los
    motivos de salida del largo, y el equity de la corrida es `equity_curve`
    sobre las velas desde `trade_start`, con el costo y la exposicion pedidos.
    """
    strategy, base_tf, base = _h2_long_case({"sl_pct": 0.03, "tp_pct": 0.06})
    cost, exposure = CostSpec(0.001, 0.0005), 0.7
    trade_start = base.index[100]

    full = run_backtest(
        strategy, _frames(base_tf, base, strategy), cost, exposure=exposure, trade_start=trade_start
    )
    # Una posicion abierta al final: se corta en la vela siguiente a la entrada
    # de un trade que dura al menos tres velas.
    held = next(t for t in full.trades if len(t["path"]) >= 3)
    cut = base.index.get_loc(held["entry_time"]) + 1
    truncated = run_backtest(
        strategy,
        _frames(base_tf, base.iloc[: cut + 1], strategy),
        cost,
        exposure=exposure,
        trade_start=trade_start,
    )
    assert truncated.trades[-1]["reason"] == "end"

    trades = full.trades + truncated.trades
    assert {t["reason"] for t in trades} == {"signal", "sl", "tp", "end"}
    for trade in trades:
        validate_trade(trade)
    for result, frame in ((full, base), (truncated, base.iloc[: cut + 1])):
        window = frame.index[frame.index >= trade_start]
        pd.testing.assert_series_equal(result.equity, equity_curve(window, result.trades, cost, exposure))

    # Los dos lados, con funding: el equity sigue siendo el `equity_curve` de
    # los trades, con el funding de sus caminos.
    strategy, base_tf, base = _h1_both_sl_case()
    trade_start = base.index[50]
    both = run_backtest(
        strategy,
        {base_tf: base.copy()},
        cost,
        exposure=exposure,
        trade_start=trade_start,
        funding=_random_funding(base.index, seed=2),
    )
    assert {t["side"] for t in both.trades} == {"long", "short"}
    assert {"flip", "sl"} <= {t["reason"] for t in both.trades}
    for trade in both.trades:
        validate_trade(trade)
    window = base.index[base.index >= trade_start]
    pd.testing.assert_series_equal(both.equity, equity_curve(window, both.trades, cost, exposure))
    assert not both.equity.equals(equity_curve(window, both.trades, cost, exposure, with_funding=False))


# ---------------------------------------------------------------------------
# 8. Lados como catalogo: corto, flip, conflictos y liquidacion (M7)
# ---------------------------------------------------------------------------


def _short_units_end(c: float, f: float, fill: float, price: float, exiting: bool) -> float:
    """
    Equity de un corto en unidades, sin la formula de M2: entra `f` del equity
    1.0, paga `c` sobre ese nocional y vende `q`; gana `q x (fill - price)` y al
    salir paga `c` sobre el nocional `q x price`.
    """
    q = f * (1.0 - c) / fill
    value = (1.0 - f) + q * fill + q * (fill - price)
    return value - c * q * price if exiting else value


def test_short_roundtrip():
    """
    El corto entra en la apertura siguiente a su flanco y sale en la apertura
    siguiente a su condicion de salida; gana cuando el precio baja, y el equity
    paga el costo de los dos lados.
    """
    c = 0.002
    df = _flagged(synthetic_ohlcv([100.0, 100.0, 96.0, 92.0, 90.0, 90.0, 90.0]), short=[1], cover=[4])

    result = run_backtest(_bt_both({}), {"1h": df}, CostSpec(c, 0.0), funding=NO_FUNDING)

    assert _spans(result.trades, df.index) == [(2, 5, "signal")]
    trade = result.trades[0]
    assert trade["side"] == "short"
    assert (trade["entry_price"], trade["exit_price"]) == (100.0, 90.0)
    assert trade["gross_pct"] == pytest.approx(0.10)
    assert trade["path"]["adverse"].iloc[0] == df["high"].iloc[2]
    assert result.equity.iloc[3] == pytest.approx(_short_units_end(c, 1.0, 100.0, 92.0, exiting=False))
    final = _short_units_end(c, 1.0, 100.0, 90.0, exiting=True)
    assert result.equity.iloc[-1] == pytest.approx(final)
    assert trade_net(trade, CostSpec(c, 0.0)) == pytest.approx(final - 1.0)
    assert result.short_entry_signal.tolist() == df["flag__t_short"].tolist()
    assert result.short_exit_signal.tolist() == df["flag__t_cover"].tolist()
    assert result.conflicts == 0


def test_flip_closes_and_opens_at_the_same_open():
    """
    Con un largo abierto, el flanco del corto en la vela 4 cierra el largo y
    abre el corto en la misma apertura de la 5 (`flip`): dos trades que
    comparten la vela y el precio, y dos costos sobre el equity de esa vela.
    """
    c = 0.002
    df = _flagged(
        synthetic_ohlcv([100.0, 100.0, 104.0, 108.0, 110.0, 110.0, 104.0, 100.0, 100.0]),
        buy=[1],
        short=[4],
        cover=[7],
    )

    result = run_backtest(_bt_both({}), {"1h": df}, CostSpec(c, 0.0), funding=NO_FUNDING)

    assert _spans(result.trades, df.index) == [(2, 5, "flip"), (5, 8, "signal")]
    long, short = result.trades
    assert (long["side"], short["side"]) == ("long", "short")
    assert long["exit_price"] == short["entry_price"] == df["open"].iloc[5] == 110.0
    # Al cierre de la 5 (110, la apertura): el largo cerro pagando su salida y el
    # corto entro pagando su entrada.
    after_long = (1.0 - c) * 1.1 * (1.0 - c)
    assert result.equity.iloc[5] == pytest.approx(after_long * (1.0 - c))
    assert result.equity.iloc[-1] == pytest.approx(
        after_long * _short_units_end(c, 1.0, 110.0, 100.0, exiting=True)
    )
    pd.testing.assert_series_equal(
        result.equity, equity_curve(df.index, result.trades, CostSpec(c, 0.0), 1.0)
    )


@pytest.mark.parametrize(
    ("first", "flags", "second"),
    [
        ("long", {"buy": [1], "short": [4]}, "short"),
        ("short", {"short": [1], "buy": [4]}, "long"),
    ],
    ids=["long_then_short", "short_then_long"],
)
def test_opposite_entry_closes_the_position(first, flags, second):
    """
    La entrada del lado contrario cierra la posicion abierta aunque su propia
    salida nunca se prenda, y deja abierta la del otro lado. En los dos sentidos.
    """
    df = _flagged(_flat(8), **flags)

    result = run_backtest(_bt_both({}), {"1h": df}, ZERO, funding=NO_FUNDING)

    assert [
        (t["side"], *span) for t, span in zip(result.trades, _spans(result.trades, df.index), strict=True)
    ] == [
        (first, 2, 5, "flip"),
        (second, 5, 7, "end"),
    ]


def test_conflicting_entries_do_not_enter():
    """
    Si los dos lados tienen flanco de entrada en la misma vela no entra ninguno,
    tampoco dando vuelta una posicion abierta, y la vela se cuenta en
    `conflicts`. La condicion que sigue prendida no es un flanco nuevo.
    """
    strategy = _bt_both({})
    flat = _flagged(_flat(8), buy=[2, 3], short=[2, 3])
    result = run_backtest(strategy, {"1h": flat}, ZERO, funding=NO_FUNDING)
    assert result.trades == []
    assert result.conflicts == 1

    # Con un largo abierto (flanco en 1): los dos flancos en 3 no lo dan vuelta.
    held = _flagged(_flat(9), buy=[1, 3], short=[3], sell=[6])
    result = run_backtest(strategy, {"1h": held}, ZERO, funding=NO_FUNDING)
    assert _spans(result.trades, held.index) == [(2, 7, "signal")]
    assert result.trades[0]["side"] == "long"
    assert result.conflicts == 1

    # Control: sin el flanco del largo en 3, el corto da vuelta la posicion.
    control = _flagged(_flat(9), buy=[1], short=[3], sell=[6])
    result = run_backtest(strategy, {"1h": control}, ZERO, funding=NO_FUNDING)
    assert _spans(result.trades, control.index) == [(2, 4, "flip"), (4, 8, "end")]
    assert result.conflicts == 0


@pytest.mark.parametrize(
    ("risk", "candle", "exit_price", "reason"),
    [
        ({}, {"high": 195.0, "close": 150.0}, 190.0, "liq"),  # toca +90% adentro de la vela
        ({}, {"open": 194.0, "high": 196.0, "close": 150.0}, 194.0, "liq"),  # gap: llena en la apertura
        ({"sl_pct": 0.5}, {"high": 195.0, "close": 150.0}, 150.0, "sl"),  # el SL esta mas cerca
        ({"sl_pct": 0.95}, {"high": 199.0, "close": 150.0}, 190.0, "liq"),  # la liquidacion esta mas cerca
        ({"sl_pct": 0.9}, {"high": 195.0, "close": 150.0}, 190.0, "sl"),  # empate: el SL
    ],
    ids=["inside", "gap", "sl_closer", "liq_closer", "tie"],
)
def test_short_liquidation_stop(risk, candle, exit_price, reason):
    """
    El corto a 1x lleva un stop implicito de liquidacion en +90% (M7), por el
    mismo camino que el SL: en reposo, tocado por el `high`, y con gap llena en
    la apertura. Con SL manda el nivel mas cercano al fill; al mismo nivel, el
    SL. El largo no tiene liquidacion.
    """
    raw = _with_candle(_flat(6), 3, **candle)

    result = run_backtest(_bt_both(risk), {"1h": _flagged(raw, short=[1])}, ZERO, funding=NO_FUNDING)

    assert _spans(result.trades, raw.index) == [(2, 3, reason)]
    trade = result.trades[0]
    assert trade["side"] == "short"
    assert trade["exit_price"] == pytest.approx(exit_price)
    assert result.ruined_at is None

    # Un largo sin SL que pierde 95% adentro de una vela no se liquida: sigue abierto.
    crash = _flagged(_with_candle(_flat(6), 3, low=5.0, close=50.0), buy=[1])
    long = run_backtest(_bt_strategy(risk={}, market="usdm_perp"), {"1h": crash}, ZERO, funding=NO_FUNDING)
    assert _spans(long.trades, crash.index) == [(2, 5, "end")]


def test_direction_long_never_opens_a_short():
    """
    Con `direction: long` el corto no existe: aunque sus columnas esten
    prendidas no abre, no cierra el largo ni cuenta conflictos, y sus senales
    son None. El control con `both` sobre las mismas velas si abre cortos.
    """
    df = _flagged(_flat(12), buy=[1, 7], sell=[4, 9], short=[3, 7], cover=[5, 10])

    long_only = run_backtest(_bt_strategy(risk={}, market="usdm_perp"), {"1h": df}, ZERO, funding=NO_FUNDING)
    assert {t["side"] for t in long_only.trades} == {"long"}
    assert _spans(long_only.trades, df.index) == [(2, 5, "signal"), (8, 10, "signal")]
    assert long_only.short_entry_signal is None
    assert long_only.short_exit_signal is None
    assert long_only.conflicts == 0

    both = run_backtest(_bt_both({}), {"1h": df}, ZERO, funding=NO_FUNDING)
    assert "short" in {t["side"] for t in both.trades}
    assert both.conflicts == 1


def test_long_leg_of_a_mirrored_strategy_matches_long_only():
    """
    En H1 la salida del largo es la entrada del corto: los largos de `both` son
    los de "solo largo" (mismas velas, precios, camino y funding); solo cambia
    el motivo de la salida, que en `both` es `flip`.
    """
    strategy, base_tf, base = _h1_both_case()
    long_only, _, _ = _h1_perp_case("long")
    funding = _random_funding(base.index, seed=1)

    both = run_backtest(strategy, {base_tf: base.copy()}, ZERO, funding=funding)
    alone = run_backtest(long_only, {base_tf: base.copy()}, ZERO, funding=funding)

    longs = [t for t in both.trades if t["side"] == "long"]
    assert len(longs) >= 5
    assert len(longs) < len(both.trades), "el caso tiene que abrir cortos"
    assert {t["reason"] for t in alone.trades} <= {"signal", "end"}
    assert any(t["reason"] == "flip" for t in longs)
    relabeled = [{**t, "reason": "signal" if t["reason"] == "flip" else t["reason"]} for t in longs]
    _assert_same_trades(relabeled, alone.trades)
    assert any(t["funding_pct"] != 0.0 for t in alone.trades)


# ---------------------------------------------------------------------------
# 9. Funding (M8)
# ---------------------------------------------------------------------------


def _funding_frame() -> pd.DataFrame:
    """
    Aperturas distintas del fill (100) y de los cierres, para que se vea sobre
    que precio se valua cada evento. Las condiciones van aparte.
    """
    opens = [100.0, 100.0, 100.0, 104.0, 110.0, 108.0, 106.0, 106.0]
    closes = [100.0, 100.0, 103.0, 109.0, 107.0, 105.0, 106.0, 106.0]
    return synthetic_ohlcv(closes, opens=opens)


def _rates(df: pd.DataFrame, sign: float) -> pd.Series:
    """Un evento adentro de la vela 3 y otro justo en la etiqueta de la 4."""
    idx = df.index
    return funding_events({idx[3] + pd.Timedelta("30min"): sign * 0.001, idx[4]: sign * 0.002})


# F con los eventos de `_rates(+1)`: cada tasa por la apertura de su vela sobre el fill.
_F3 = 0.001 * 104.0 / 100.0
_F = _F3 + 0.002 * 110.0 / 100.0


def _funding_runs(sign: float) -> dict[str, dict]:
    """El trade de la vela 2 a la 6 del largo (`direction: long` y `both`) y del corto."""
    df = _funding_frame()
    funding = _rates(df, sign)
    long_flags = _flagged(df, buy=[1], sell=[5])
    short_flags = _flagged(df, short=[1], cover=[5])
    runs = {
        "long_only": run_backtest(
            _bt_strategy(risk={}, market="usdm_perp"), {"1h": long_flags}, ZERO, funding=funding
        ),
        "long_both": run_backtest(_bt_both({}), {"1h": long_flags}, ZERO, funding=funding),
        "short": run_backtest(_bt_both({}), {"1h": short_flags}, ZERO, funding=funding),
    }
    for name, result in runs.items():
        assert _spans(result.trades, df.index) == [(2, 6, "signal")]
        # El mismo trade que arma el helper del contrato con `funding_path`.
        side = "short" if name == "short" else "long"
        _assert_same_trades(result.trades, [make_trade(side, df, 2, 6, funding=funding)])
    return {name: result.trades[0] for name, result in runs.items()}


def test_funding_long_pays_short_receives():
    """
    Con tasa positiva el largo paga y el corto cobra, sobre el nocional valuado
    a la apertura de la vela de cada evento (no al fill ni al cierre). El largo,
    con `direction: long` y con `both`. `F` del camino no lleva signo de lado.
    """
    trades = _funding_runs(+1.0)
    expected_path = [0.0, _F3, _F, _F, _F]

    for name in ("long_only", "long_both"):
        trade = trades[name]
        assert trade["side"] == "long"
        assert trade["funding_pct"] == pytest.approx(_F, rel=1e-12)
        assert trade["path"]["funding"].tolist() == pytest.approx(expected_path, rel=1e-12)
        assert trade_net(trade, ZERO) == pytest.approx(trade["gross_pct"] - _F)
    short = trades["short"]
    assert short["side"] == "short"
    assert short["funding_pct"] == pytest.approx(-_F, rel=1e-12)
    assert short["path"]["funding"].tolist() == pytest.approx(expected_path, rel=1e-12)
    assert trade_net(short, ZERO) == pytest.approx(short["gross_pct"] + _F)


def test_negative_funding_flips_the_sign():
    """Con tasa negativa es al reves: el largo cobra y el corto paga, el mismo monto."""
    positive, negative = _funding_runs(+1.0), _funding_runs(-1.0)

    assert negative["long_only"]["funding_pct"] == pytest.approx(-_F, rel=1e-12)
    assert negative["long_both"]["funding_pct"] == pytest.approx(-_F, rel=1e-12)
    assert negative["short"]["funding_pct"] == pytest.approx(_F, rel=1e-12)
    for name in positive:
        assert negative[name]["funding_pct"] == pytest.approx(-positive[name]["funding_pct"], rel=1e-12)
    for name in ("long_only", "long_both"):
        assert trade_net(negative[name], ZERO) > trade_net(positive[name], ZERO)
    assert trade_net(negative["short"], ZERO) < trade_net(positive["short"], ZERO)


def test_perp_without_funding_is_rejected():
    """
    En el perpetuo el funding es obligatorio: `funding=None` es ValueError, en
    "solo largo" y en `both`. Una serie vacia (el oro) vale, y en spot no hace
    falta. Una serie sin timestamps o con otra zona horaria que las velas, tampoco.
    """
    df = _flagged(_flat(6), buy=[1], sell=[3])
    for strategy in (_bt_strategy(risk={}, market="usdm_perp"), _bt_both({})):
        with pytest.raises(ValueError, match="funding"):
            run_backtest(strategy, {"1h": df.copy()}, ZERO)
        assert len(run_backtest(strategy, {"1h": df.copy()}, ZERO, funding=NO_FUNDING).trades) == 1
    assert len(run_backtest(_bt_strategy(risk={}), {"1h": df.copy()}, ZERO).trades) == 1

    perp = _bt_strategy(risk={}, market="usdm_perp")
    no_timestamps = pd.Series([0.001], dtype=np.float64)
    naive = funding_events({"2024-01-01 03:00": 0.001}, tz=None)
    for bad in (no_timestamps, naive):
        with pytest.raises(ValueError, match="funding"):
            run_backtest(perp, {"1h": df.copy()}, ZERO, funding=bad)


def test_funding_enters_the_equity_at_its_candle():
    """
    Un evento entra al equity al cierre de la vela que lo contiene, ni antes ni
    despues: hasta la vela anterior el equity es el de la corrida sin funding, y
    desde esa vela la diferencia es `E0 x f x (1 - c) x tasa x apertura / fill`.
    """
    c, f = 0.001, 0.5
    df = _flagged(_funding_frame(), buy=[1], sell=[5])
    idx = df.index
    strategy = _bt_strategy(risk={}, market="usdm_perp")
    rate = 0.01

    base = run_backtest(strategy, {"1h": df.copy()}, CostSpec(c, 0.0), exposure=f, funding=NO_FUNDING)
    charged = run_backtest(
        strategy,
        {"1h": df.copy()},
        CostSpec(c, 0.0),
        exposure=f,
        funding=funding_events({idx[4] + pd.Timedelta("20min"): rate}),
    )

    np.testing.assert_array_equal(charged.equity.iloc[:4].to_numpy(), base.equity.iloc[:4].to_numpy())
    drop = f * (1.0 - c) * rate * df["open"].iloc[4] / 100.0
    assert charged.equity.iloc[4] == pytest.approx(base.equity.iloc[4] - drop, rel=1e-12)
    assert charged.equity.iloc[5] == pytest.approx(base.equity.iloc[5] - drop, rel=1e-12)
    assert charged.equity.iloc[-1] < base.equity.iloc[-1]


@pytest.mark.parametrize(
    ("flags", "risk", "candle", "event", "charged"),
    [
        # La entrada es en la apertura de la 2: un evento justo en su etiqueta se cobra.
        ({"buy": [1], "sell": [4]}, {}, None, (2, "0min"), True),
        # Salida por senal en la apertura de la 5: el evento en su etiqueta ya no.
        ({"buy": [1], "sell": [4]}, {}, None, (5, "0min"), False),
        ({"buy": [1], "sell": [4]}, {}, None, (4, "59min"), True),
        # SL adentro de la 4: el fill es al cierre de la vela; lo que cae adentro se cobra.
        ({"buy": [1]}, {"sl_pct": 0.05}, {"low": 90.0}, (4, "30min"), True),
        ({"buy": [1]}, {"sl_pct": 0.05}, {"low": 90.0}, (5, "0min"), False),
        # `end` en la ultima vela (7): al cierre, tambien.
        ({"buy": [1]}, {}, None, (7, "30min"), True),
    ],
    ids=["entry_label", "signal_exit_label", "before_signal_exit", "inside_sl", "after_sl", "inside_end"],
)
def test_funding_window_follows_the_fill_hour(flags, risk, candle, event, charged):
    """
    Se cobra todo evento con `fill de entrada <= evento < fill de salida`, con la
    hora de cada fill de la seccion 2.1: en la apertura (entrada, `signal`), la
    etiqueta de la vela; adentro (`sl`) y en `end`, su cierre.
    """
    raw = _flat(8) if candle is None else _with_candle(_flat(8), 4, **candle)
    df = _flagged(raw, **flags)
    at, offset = event
    funding = funding_events({df.index[at] + pd.Timedelta(offset): 0.001})

    result = run_backtest(_bt_strategy(risk=risk, market="usdm_perp"), {"1h": df}, ZERO, funding=funding)

    assert len(result.trades) == 1
    assert result.trades[0]["funding_pct"] == (pytest.approx(0.001) if charged else 0.0)


def test_flip_hands_the_event_at_its_open_to_the_new_position():
    """
    En un `flip` el fill es la apertura: un evento justo en esa etiqueta ya no
    lo paga el largo que sale; lo cobra el corto que entra.
    """
    df = _flagged(_flat(8), buy=[1], short=[4])
    funding = funding_events({df.index[5]: 0.001})

    result = run_backtest(_bt_both({}), {"1h": df}, ZERO, funding=funding)

    assert [(t["side"], t["reason"], t["funding_pct"]) for t in result.trades] == [
        ("long", "flip", 0.0),
        ("short", "end", pytest.approx(-0.001)),
    ]


# ---------------------------------------------------------------------------
# 10. Ejes no soportados: falla ruidoso, nunca silencioso
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "overrides",
    [
        {"market": "usdm_perp", "direction": "short"},
        {
            "entry": {
                "kind": "ladder",
                "step_pct": "0.02",
                "step_multiplier": "1.5",
                "max_rungs": 5,
                "initial_order": "10",
                "rung_order": "10",
                "size_multiplier": "1.5",
                "stop_pct": "0.30",
            }
        },
        {"market": "usdm_perp", "leverage": 3},
    ],
)
def test_unsupported_axes_are_rejected(overrides):
    """
    `direction: short` solo (no es una variante del exploratorio), DCA y
    apalancamiento siguen en NotImplementedError, aunque se pase funding.
    `both` ya corre (el control).
    """
    strategy = _bt_strategy(risk={}, **overrides)
    df = _flagged(_flat(2))
    with pytest.raises(NotImplementedError):
        run_backtest(strategy, {"1h": df}, funding=NO_FUNDING)
    with pytest.raises(NotImplementedError):
        run_backtest(_bt_both({}, **overrides), {"1h": df}, funding=NO_FUNDING)


def test_both_is_supported():
    """El control de los ejes: `direction: both` en el perpetuo corre sin trades sobre velas sin flancos."""
    result = run_backtest(_bt_both({}), {"1h": _flagged(_flat(4))}, funding=NO_FUNDING)
    assert result.trades == []
    assert result.conflicts == 0


# ---------------------------------------------------------------------------
# 11. Integracion de punta a punta desde el YAML
# ---------------------------------------------------------------------------


def test_full_stack_from_yaml():
    """YAML -> validacion -> arbol -> indicadores -> senales -> backtest."""
    strategy = load_strategy(SMOKE_YAML)

    rng = np.random.default_rng(7)
    n = 2000
    idx = pd.date_range("2024-01-01", periods=n, freq="1h")
    close = 100 + np.cumsum(rng.normal(0, 0.5, n))
    df_1h = pd.DataFrame(
        {
            "open": close,
            "high": close + rng.uniform(0, 1, n),
            "low": close - rng.uniform(0, 1, n),
            "close": close,
            "volume": rng.uniform(100, 1000, n),
        },
        index=idx,
    )
    df_4h = df_1h.resample("4h").agg(
        {"open": "first", "high": "max", "low": "min", "close": "last", "volume": "sum"}
    )

    result = run_backtest(strategy, {"1h": df_1h, "4h": df_4h})

    # No se exigen trades (depende del random walk), si coherencia estructural.
    assert isinstance(result.buy_signal, pd.Series)
    assert result.buy_signal.dtype == bool
    assert len(result.buy_signal) == n
    assert result.stats["n_trades"] == sum(t["reason"] != "end" for t in result.trades)
    assert result.strategy_id == "dev_smoke"
