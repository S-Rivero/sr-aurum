"""
Backtest semilla: entradas, salidas, SL/TP y rechazo de ejes no soportados.

Semantica del research exploratorio (`docs/research/EXPLORATORIO_DISENO.md`,
seccion 2): la senal de la vela cerrada `i` llena en la apertura de `i+1`, se
entra solo en el flanco, SL y TP en reposo desde la vela de entrada, SL con gap
en la apertura, y `trade_start` (M1, M3 y M6). Velas sinteticas de
`tests/helpers_backtest.py`.
"""

from __future__ import annotations

from collections.abc import Iterable
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from sr_aurum.backtest import run_backtest
from sr_aurum.config import StrategySpec, load_strategy
from sr_aurum.config.loader import ResolvedStrategy, resolve

from .helpers_backtest import synthetic_ohlcv
from .test_rules_tree import flag_rule, prepare

REPO_ROOT = Path(__file__).resolve().parents[1]
SMOKE_YAML = REPO_ROOT / "config" / "strategies" / "dev_smoke.yaml"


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


def _on(n: int, at: Iterable[int]) -> list[bool]:
    """Condicion prendida solo en las velas `at`."""
    at = set(at)
    return [i in at for i in range(n)]


def _flagged(df: pd.DataFrame, buy: Iterable[int] = (), sell: Iterable[int] = ()) -> pd.DataFrame:
    """Las velas con la condicion de entrada (`buy`) y de salida (`sell`) prendidas donde se pide."""
    df = df.copy()
    df["flag__t_buy"] = _on(len(df), buy)
    df["flag__t_sell"] = _on(len(df), sell)
    return df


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

    result = run_backtest(_bt_strategy(risk={}), {"1h": df}, fee_pct=0.0)

    assert result.stats["n_trades"] == 1
    trade = result.trades[0]
    assert trade["side"] == "long"
    assert (trade["entry_time"], trade["exit_time"]) == (idx[3], idx[6])
    assert trade["entry_price"] == 105
    assert trade["exit_price"] == 112
    assert trade["reason"] == "signal"
    assert trade["gross_pct"] == pytest.approx(112 / 105 - 1)
    assert trade["pnl_pct"] == pytest.approx(112 / 105 - 1)


def test_fees_are_charged_on_both_sides():
    df = _flagged(_flat(4), buy=[1], sell=[2])

    result = run_backtest(_bt_strategy(risk={}), {"1h": df}, fee_pct=0.001)

    # Round trip plano: se pierde exactamente el fee de entrada y el de salida.
    assert result.trades[0]["pnl_pct"] == pytest.approx(0.999**2 - 1.0)


def test_sl_beats_tp_in_the_same_candle():
    """Si SL y TP caen en la misma vela gana el SL (criterio conservador)."""
    # Entra en la apertura de la vela 2 (100). Vela 3: el low toca el SL (95) y
    # el high toca el TP (110) a la vez.
    df = _flagged(_with_candle(_flat(5), 3, low=90.0, high=115.0), buy=[1])

    result = run_backtest(_bt_strategy(risk={"sl_pct": 0.05, "tp_pct": 0.10}), {"1h": df}, fee_pct=0.0)

    assert result.stats["n_trades"] == 1
    assert result.trades[0]["reason"] == "sl"
    assert result.trades[0]["pnl_pct"] == pytest.approx(-0.05)


def test_take_profit_fires():
    df = _flagged(_with_candle(_flat(5), 3, high=115.0), buy=[1])

    result = run_backtest(_bt_strategy(risk={"sl_pct": 0.05, "tp_pct": 0.10}), {"1h": df}, fee_pct=0.0)

    assert result.trades[0]["reason"] == "tp"
    assert result.trades[0]["pnl_pct"] == pytest.approx(0.10)


def test_no_signal_means_no_trades():
    idx = pd.date_range("2024-01-01", periods=5, freq="1h")
    df = _flat_ohlcv(idx)
    df["flag__t_buy"] = False
    df["flag__t_sell"] = False

    result = run_backtest(_bt_strategy(risk={}), {"1h": df}, fee_pct=0.0)
    assert result.stats["n_trades"] == 0
    assert result.stats["total_return_pct"] == 0.0


# ---------------------------------------------------------------------------
# 2. Apertura siguiente y entrada en el flanco (M1)
# ---------------------------------------------------------------------------


def test_entry_fills_at_next_open():
    """La senal de la vela cerrada 2 llena en la apertura de la 3, no en el cierre de la 2."""
    closes = [100.0, 100.0, 104.0, 106.0, 106.0, 106.0]
    opens = [100.0, 100.0, 100.0, 103.0, 106.0, 106.0]  # la 3 abre con gap: 103, no 104
    df = _flagged(synthetic_ohlcv(closes, opens=opens), buy=[2], sell=[4])

    result = run_backtest(_bt_strategy(risk={}), {"1h": df}, fee_pct=0.0)

    assert len(result.trades) == 1
    trade = result.trades[0]
    assert trade["entry_time"] == df.index[3]
    assert trade["entry_price"] == 103.0


def test_signal_on_last_candle_does_not_enter():
    """
    Un flanco en la ultima vela no tiene apertura siguiente: no entra. La ultima
    vela cae muy por debajo de cualquier SL, asi que una entrada adentro de ella
    (en su apertura o su cierre) se veria como un trade `sl`.
    """
    df = _with_candle(_flat(6), 5, low=50.0)
    df = _flagged(df, buy=[1, 5], sell=[3])

    result = run_backtest(_bt_strategy(risk={"sl_pct": 0.05}), {"1h": df}, fee_pct=0.0)

    spans = _spans(result.trades, df.index)
    assert [s for s in spans if s[0] == 5] == [], "entro adentro de la ultima vela"
    assert spans == [(2, 4, "signal")]


def test_signal_exit_fills_at_next_open():
    """La senal de salida de la vela 4 llena en la apertura de la 5."""
    closes = [100.0, 100.0, 100.0, 100.0, 110.0, 120.0, 120.0]
    opens = [100.0, 100.0, 100.0, 100.0, 100.0, 115.0, 120.0]  # la 5 abre en 115, no en 110
    df = _flagged(synthetic_ohlcv(closes, opens=opens), buy=[1], sell=[4])

    result = run_backtest(_bt_strategy(risk={}), {"1h": df}, fee_pct=0.0)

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

    result = run_backtest(_bt_strategy(risk={"sl_pct": 0.05}), {"1h": df}, fee_pct=0.0)

    assert len(result.trades) == 1
    trade = result.trades[0]
    assert trade["reason"] == "sl"
    assert trade["entry_time"] == trade["exit_time"] == df.index[2]
    assert trade["entry_price"] == 100.0
    assert trade["exit_price"] == 100.0 * (1.0 - 0.05)


def test_no_reentry_after_stop_until_new_signal():
    """
    Despues de un stop, la condicion de entrada todavia prendida no vuelve a
    entrar: hace falta que se apague y se vuelva a prender (A8). Un flanco en la
    misma vela del stop si entra: es una senal nueva.
    """
    # Flancos de entrada en 1, 7 y 10. Stops en las velas 3 y 10.
    df = _with_candle(_with_candle(_flat(15), 3, low=90.0), 10, low=90.0)
    df = _flagged(df, buy=[1, 2, 3, 4, 5, 7, 10], sell=[12])

    result = run_backtest(_bt_strategy(risk={"sl_pct": 0.05}), {"1h": df}, fee_pct=0.0)

    assert _spans(result.trades, df.index) == [
        (2, 3, "sl"),  # la condicion sigue prendida en 3, 4 y 5: no reentra
        (8, 10, "sl"),  # se apago en 6 y se prendio en 7
        (11, 13, "signal"),  # se apago en 9 y se prendio en 10, la vela del stop
    ]


def test_state_already_on_at_start_does_not_enter():
    """Una condicion prendida desde la primera vela no entra; si, cuando se apaga y se prende."""
    df = _flagged(_flat(9), buy=[0, 1, 2, 3, 5], sell=[7])

    result = run_backtest(_bt_strategy(risk={}), {"1h": df}, fee_pct=0.0)

    assert _spans(result.trades, df.index) == [(6, 8, "signal")]


# ---------------------------------------------------------------------------
# 3. Fill del SL y del TP (M3)
# ---------------------------------------------------------------------------


def test_sl_gap_fills_at_open():
    """La vela abre debajo del nivel del SL (95): llena en la apertura, peor que el nivel."""
    df = _flagged(_with_candle(_flat(5), 3, open=90.0, low=88.0, close=92.0, high=92.0), buy=[1])

    result = run_backtest(_bt_strategy(risk={"sl_pct": 0.05}), {"1h": df}, fee_pct=0.0)

    assert len(result.trades) == 1
    trade = result.trades[0]
    assert trade["reason"] == "sl"
    assert trade["exit_time"] == df.index[3]
    assert trade["exit_price"] == 90.0


def test_sl_inside_candle_fills_at_level():
    """La vela abre sobre el nivel y el low lo atraviesa: llena en el nivel."""
    df = _flagged(_with_candle(_flat(5), 3, open=99.0, low=90.0, close=98.0, high=99.0), buy=[1])

    result = run_backtest(_bt_strategy(risk={"sl_pct": 0.05}), {"1h": df}, fee_pct=0.0)

    assert len(result.trades) == 1
    trade = result.trades[0]
    assert trade["reason"] == "sl"
    assert trade["exit_price"] == 100.0 * (1.0 - 0.05)


def test_tp_gap_fills_at_level():
    """La vela abre sobre el nivel del TP (110): una orden limite llena en el nivel, no mejor."""
    df = _flagged(_with_candle(_flat(5), 3, open=115.0, high=120.0, close=118.0, low=115.0), buy=[1])

    result = run_backtest(_bt_strategy(risk={"tp_pct": 0.10}), {"1h": df}, fee_pct=0.0)

    assert len(result.trades) == 1
    trade = result.trades[0]
    assert trade["reason"] == "tp"
    assert trade["exit_time"] == df.index[3]
    assert trade["exit_price"] == 100.0 * (1.0 + 0.10)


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

    without = run_backtest(strategy, {"1h": df.copy()}, fee_pct=0.0)
    assert _spans(without.trades, df.index) == [(2, 3, "signal"), (4, 11, "signal")]

    result = run_backtest(strategy, {"1h": df.copy()}, fee_pct=0.0, trade_start=trade_start)
    assert _spans(result.trades, df.index) == [(9, 11, "signal")]

    # Borde: el flanco de la vela anterior al corte no entra; el de la vela del corte, si.
    before = _flagged(_flat(9), buy=[4], sell=[6])
    at = _flagged(_flat(9), buy=[5], sell=[6])
    assert run_backtest(strategy, {"1h": before}, fee_pct=0.0, trade_start=trade_start).trades == []
    assert _spans(
        run_backtest(strategy, {"1h": at}, fee_pct=0.0, trade_start=trade_start).trades, at.index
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

    reference = run_backtest(strategy, {"1h": df.copy()}, fee_pct=0.0).buy_signal
    result = run_backtest(strategy, {"1h": df.copy()}, fee_pct=0.0, trade_start=trade_start)

    pd.testing.assert_series_equal(result.buy_signal, reference)
    signal = reference.to_numpy()
    first_edge = next(i for i in range(cut, len(df)) if signal[i] and not signal[i - 1])
    assert result.trades, "la caminata tiene que dar al menos un flanco despues del corte"
    assert result.trades[0]["entry_time"] == df.index[first_edge + 1]

    sliced = run_backtest(strategy, {"1h": df.iloc[cut:].copy()}, fee_pct=0.0)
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


def _h2_long_case():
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
    return _resolved(buy, sell, {"sl_pct": 0.03}), "4h", df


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


def _frames(base_tf: str, base: pd.DataFrame, strategy: ResolvedStrategy) -> dict[str, pd.DataFrame]:
    """Los marcos del arbol desde las velas base (copias: el pipeline agrega columnas)."""
    dfs = {base_tf: base.copy()}
    if "1d" in strategy.warmup_reqs and base_tf != "1d":
        dfs["1d"] = _daily_from_hourly(base)
    return dfs


def _keys(trades: list[dict]) -> list[tuple]:
    """Lo que identifica un trade (los campos de `trades_hash`). Los `end` dependen de donde se corta."""
    keys = ("side", "entry_time", "exit_time", "entry_price", "exit_price", "reason")
    return [tuple(t[k] for k in keys) for t in trades if t["reason"] != "end"]


@pytest.mark.slow
@pytest.mark.parametrize("case", [_h1_case, _h2_long_case, _mtf_case], ids=["h1", "h2_long", "mtf"])
def test_trades_are_truncation_invariant(case):
    """
    Cortar las velas en `t` no cambia ningun trade que termina hasta `t`, y no
    aparece ninguno que no este en la corrida completa. Se corta en cada vela
    donde pasa algo (la de cada senal, entrada y salida, y sus vecinas) y en
    una grilla pareja.
    """
    strategy, base_tf, base = case()
    full = run_backtest(strategy, _frames(base_tf, base, strategy), fee_pct=0.0)
    full_keys = _keys(full.trades)
    assert len(full_keys) >= 5, f"pocos trades para que el guard pruebe algo: {len(full_keys)}"
    if strategy.spec.risk.sl_pct is not None:
        assert any(k[-1] == "sl" for k in full_keys), "el caso tiene que ejercitar el SL"

    index = base.index
    exits = [index.get_loc(k[2]) for k in full_keys]
    cuts = set(range(0, len(base), max(1, len(base) // 15)))
    for k in full_keys:
        for at in (index.get_loc(k[1]), index.get_loc(k[2])):
            cuts.update(range(at - 2, at + 2))
    cuts = sorted(t for t in cuts if 0 <= t < len(base) - 1)

    for t in cuts:
        truncated = run_backtest(strategy, _frames(base_tf, base.iloc[: t + 1], strategy), fee_pct=0.0)
        expected = [k for k, stop in zip(full_keys, exits, strict=True) if stop <= t]
        assert _keys(truncated.trades) == expected, f"LOOK-AHEAD en el motor: truncando en t={t}"


# ---------------------------------------------------------------------------
# 6. Ejes no soportados: falla ruidoso, nunca silencioso
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "overrides",
    [
        {"market": "usdm_perp", "direction": "short"},
        {"entry": "dca"},
        {"market": "usdm_perp", "leverage": 3},
    ],
)
def test_unsupported_axes_are_rejected(overrides):
    strategy = _bt_strategy(risk={}, **overrides)
    idx = pd.date_range("2024-01-01", periods=2, freq="1h")
    df = _flat_ohlcv(idx)
    df["flag__t_buy"] = False
    df["flag__t_sell"] = False
    with pytest.raises(NotImplementedError):
        run_backtest(strategy, {"1h": df})


# ---------------------------------------------------------------------------
# 7. Integracion de punta a punta desde el YAML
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
    assert result.stats["n_trades"] == len(result.trades)
    assert result.strategy_id == "dev_smoke"
