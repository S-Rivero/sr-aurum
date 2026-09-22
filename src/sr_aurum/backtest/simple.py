"""
Backtest minimo sobre velas ya cargadas.

ALCANCE Y DESTINO
-----------------
Esto NO es el motor de backtest del proyecto. Es la semilla del SimulatedVenue.

El diseno objetivo es que backtest y live sean el MISMO TradingLoop(clock, venue):
    backtest = HistoricalClock + SimulatedVenue(CostModel)
    live     = WallClock      + BinanceVenue
con el mismo ledger, el mismo riesgo y la misma logica de decision. Si el
backtest y el live corren codigo distinto, el gate de tracking error no puede
existir: no hay con que comparar.

Lo que hay aca hoy es la parte de "que hace el precio contra una posicion
abierta", que es lo que despues vive adentro del SimulatedVenue. Falta todo lo
demas: ledger, sizing, fees por venue, funding, slippage, fills duales.

Limitaciones vigentes, explicitas:
- direction='long', entry='single', sin leverage. Otra cosa levanta NotImplementedError.
- Senales sobre velas cerradas: entra y sale al close de la vela que dispara.
- SL/TP del bloque risk, chequeados intra-vela contra low/high. Si los dos caen
  en la misma vela gana el SL (criterio conservador, testeado).
- El fill de SL/TP es al precio exacto del nivel. Es OPTIMISTA: un gap que
  atraviesa el nivel en la realidad llena peor. El fill pesimista llega con
  los fills duales del sleeve agresivo.
- fee_pct plano por lado. No distingue maker de taker ni venue.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from sr_aurum.config.loader import ResolvedStrategy
from sr_aurum.pipeline.indicators import populate_indicators
from sr_aurum.rules.rule_classes import evaluate_tree


@dataclass(slots=True)
class BacktestResult:
    strategy_id: str
    trades: list[dict] = field(default_factory=list)
    stats: dict = field(default_factory=dict)
    buy_signal: pd.Series | None = None
    sell_signal: pd.Series | None = None


def run_backtest(
    strategy: ResolvedStrategy,
    dfs: dict[str, pd.DataFrame],
    fee_pct: float = 0.001,
) -> BacktestResult:
    """
    Corre un backtest sobre velas ya cargadas.

    strategy : ResolvedStrategy — salida de config.load_strategy().
    dfs      : { timeframe: DataFrame OHLCV con DatetimeIndex } — debe incluir
               todos los TFs del arbol, ya con su warmup por delante.
    fee_pct  : fee por lado (0.001 = 0.1%).
    """
    spec = strategy.spec
    if spec.direction != "long" or spec.entry != "single" or spec.leverage != 1:
        raise NotImplementedError(
            f"El backtest semilla soporta long/single/leverage=1; recibido "
            f"direction={spec.direction!r}, entry={spec.entry!r}, leverage={spec.leverage!r}."
        )

    base_tf = strategy.base_tf
    populate_indicators(dfs, strategy.pipeline_reqs)

    buy_signal = evaluate_tree(strategy.buy, dfs, base_tf)
    sell_signal = evaluate_tree(strategy.sell, dfs, base_tf)

    df = dfs[base_tf]
    close = df["close"].to_numpy()
    high = df["high"].to_numpy()
    low = df["low"].to_numpy()
    index = df.index
    buy = buy_signal.to_numpy()
    sell = sell_signal.to_numpy()

    sl_pct = spec.risk.sl_pct
    tp_pct = spec.risk.tp_pct

    trades: list[dict] = []
    in_position = False
    entry_price = 0.0
    entry_i = -1

    def _close_trade(i: int, exit_price: float, reason: str) -> None:
        nonlocal in_position
        gross = exit_price / entry_price - 1.0
        net = (1.0 + gross) * (1.0 - fee_pct) ** 2 - 1.0
        trades.append(
            {
                "entry_time": index[entry_i],
                "exit_time": index[i],
                "entry_price": entry_price,
                "exit_price": exit_price,
                "pnl_pct": net,
                "reason": reason,
            }
        )
        in_position = False

    for i in range(len(df)):
        if not in_position:
            if buy[i]:
                in_position = True
                entry_price = close[i]
                entry_i = i
            continue

        # SL/TP intra-vela, solo a partir de la vela siguiente a la entrada.
        if i > entry_i:
            if sl_pct is not None and low[i] <= entry_price * (1.0 - sl_pct):
                _close_trade(i, entry_price * (1.0 - sl_pct), "sl")
                continue
            if tp_pct is not None and high[i] >= entry_price * (1.0 + tp_pct):
                _close_trade(i, entry_price * (1.0 + tp_pct), "tp")
                continue
        if sell[i]:
            _close_trade(i, close[i], "signal")

    return BacktestResult(
        strategy_id=spec.strategy_id,
        trades=trades,
        stats=_compute_stats(trades),
        buy_signal=buy_signal,
        sell_signal=sell_signal,
    )


def _compute_stats(trades: list[dict]) -> dict:
    """
    Estadisticas sobre la secuencia de trades cerrados.

    OJO: el drawdown es sobre la curva de trades CERRADOS, no mark-to-market.
    Subestima el drawdown real porque no ve la excursion adversa mientras la
    posicion sigue abierta. El DD que decide el gate del brief tiene que
    calcularse sobre equity por vela, no aca.
    """
    if not trades:
        return {"n_trades": 0, "win_rate": 0.0, "total_return_pct": 0.0, "max_drawdown_pct": 0.0}

    pnls = np.array([t["pnl_pct"] for t in trades])
    equity = np.cumprod(1.0 + pnls)
    running_max = np.maximum.accumulate(equity)
    drawdown = equity / running_max - 1.0

    return {
        "n_trades": len(trades),
        "win_rate": float((pnls > 0).mean()),
        "total_return_pct": float(equity[-1] - 1.0),
        "max_drawdown_pct": float(drawdown.min()),
        "avg_pnl_pct": float(pnls.mean()),
        "best_pnl_pct": float(pnls.max()),
        "worst_pnl_pct": float(pnls.min()),
    }
