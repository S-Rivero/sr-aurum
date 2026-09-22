"""
Backtest semilla: entradas, salidas, SL/TP y rechazo de ejes no soportados.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from sr_aurum.backtest import run_backtest
from sr_aurum.config import StrategySpec, load_strategy
from sr_aurum.config.loader import ResolvedStrategy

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


# ---------------------------------------------------------------------------
# 1. Ciclo de vida de un trade
# ---------------------------------------------------------------------------


def test_signal_roundtrip():
    """Compra en la vela 2 y vende por senal en la vela 5 con 10% de suba."""
    idx = pd.date_range("2024-01-01", periods=8, freq="1h")
    df = _flat_ohlcv(idx)
    prices = [100, 100, 100, 105, 108, 110, 110, 110]
    for col in ("open", "high", "low", "close"):
        df[col] = prices
    df["flag__t_buy"] = [False, False, True, False, False, False, False, False]
    df["flag__t_sell"] = [False, False, False, False, False, True, False, False]

    result = run_backtest(_bt_strategy(risk={}), {"1h": df}, fee_pct=0.0)

    assert result.stats["n_trades"] == 1
    trade = result.trades[0]
    assert trade["entry_price"] == 100
    assert trade["exit_price"] == 110
    assert trade["reason"] == "signal"
    assert trade["pnl_pct"] == pytest.approx(0.10)


def test_fees_are_charged_on_both_sides():
    idx = pd.date_range("2024-01-01", periods=4, freq="1h")
    df = _flat_ohlcv(idx)
    for col in ("open", "high", "low", "close"):
        df[col] = [100, 100, 100, 100]
    df["flag__t_buy"] = [True, False, False, False]
    df["flag__t_sell"] = [False, False, True, False]

    result = run_backtest(_bt_strategy(risk={}), {"1h": df}, fee_pct=0.001)

    # Round trip plano: se pierde exactamente el fee de entrada y el de salida.
    assert result.trades[0]["pnl_pct"] == pytest.approx(0.999**2 - 1.0)


def test_sl_beats_tp_in_the_same_candle():
    """Si SL y TP caen en la misma vela gana el SL (criterio conservador)."""
    idx = pd.date_range("2024-01-01", periods=4, freq="1h")
    df = _flat_ohlcv(idx)
    # Vela 2: el low toca el SL (95) y el high toca el TP (110) a la vez.
    df.loc[idx[2], "low"] = 90.0
    df.loc[idx[2], "high"] = 115.0
    df["flag__t_buy"] = [True, False, False, False]
    df["flag__t_sell"] = [False, False, False, False]

    result = run_backtest(_bt_strategy(risk={"sl_pct": 0.05, "tp_pct": 0.10}), {"1h": df}, fee_pct=0.0)

    assert result.stats["n_trades"] == 1
    assert result.trades[0]["reason"] == "sl"
    assert result.trades[0]["pnl_pct"] == pytest.approx(-0.05)


def test_take_profit_fires():
    idx = pd.date_range("2024-01-01", periods=4, freq="1h")
    df = _flat_ohlcv(idx)
    df.loc[idx[2], "high"] = 115.0
    df["flag__t_buy"] = [True, False, False, False]
    df["flag__t_sell"] = [False, False, False, False]

    result = run_backtest(_bt_strategy(risk={"sl_pct": 0.05, "tp_pct": 0.10}), {"1h": df}, fee_pct=0.0)

    assert result.trades[0]["reason"] == "tp"
    assert result.trades[0]["pnl_pct"] == pytest.approx(0.10)


def test_sl_and_tp_are_not_checked_on_the_entry_candle():
    """
    En la vela de entrada no se sabe si el high o el low ocurrieron antes o
    despues del fill, asi que no se evalua.
    """
    idx = pd.date_range("2024-01-01", periods=3, freq="1h")
    df = _flat_ohlcv(idx)
    df.loc[idx[0], "low"] = 50.0  # atravesaria el SL en la misma vela de entrada
    df["flag__t_buy"] = [True, False, False]
    df["flag__t_sell"] = [False, False, False]

    result = run_backtest(_bt_strategy(risk={"sl_pct": 0.05}), {"1h": df}, fee_pct=0.0)
    assert result.stats["n_trades"] == 0


def test_no_signal_means_no_trades():
    idx = pd.date_range("2024-01-01", periods=5, freq="1h")
    df = _flat_ohlcv(idx)
    df["flag__t_buy"] = False
    df["flag__t_sell"] = False

    result = run_backtest(_bt_strategy(risk={}), {"1h": df}, fee_pct=0.0)
    assert result.stats["n_trades"] == 0
    assert result.stats["total_return_pct"] == 0.0


# ---------------------------------------------------------------------------
# 2. Ejes no soportados: falla ruidoso, nunca silencioso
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
# 3. Integracion de punta a punta desde el YAML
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
