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

FLOAT, DECLARADO
----------------
Todo es `float` porque aca no hay dinero ni ledger: son fracciones de un
equity normalizado. Esta excepcion a la invariante 2 NO se hereda a la Fase 3.

SEMANTICA (research exploratorio, `docs/research/EXPLORATORIO_DISENO.md`, seccion 2)
-----------------------------------------------------------------------------------
- Senales sobre velas CERRADAS. Lo que decide la vela `i` llena en la apertura
  de `i+1` (M1): la entrada y la salida por senal. En la ultima vela no se
  decide nada, porque no hay apertura siguiente.
- Se entra solo en el FLANCO: la condicion de entrada prendida en `i` y apagada
  en `i-1`. Una condicion ya prendida en la primera vela no entra; despues de un
  stop (o de una salida por senal) no hay reentrada hasta que la condicion se
  apague y se vuelva a prender (A8). Un flanco en la misma vela del stop si
  entra: la posicion ya esta cerrada a ese cierre y es una senal nueva. Un
  flanco con la posicion abierta se ignora.
- SL y TP son ordenes en reposo desde la propia vela de entrada (el fill es su
  apertura: toda la vela ocurre despues). Si los dos caen en la misma vela gana
  el SL (criterio conservador, F4.7).
- SL (M3): nivel `fill x (1 - s x sl)`, tocado por el extremo adverso de la
  vela; si la vela abre en el nivel o pasado el nivel (gap), llena en la
  apertura. TP: nivel `fill x (1 + s x tp)`, llena siempre en el nivel (orden
  limite: pesimista con gap).
- `trade_start` (M6): indicadores y senales se calculan con todo el frame,
  warmup incluido, pero solo una senal de una vela con etiqueta `>= trade_start`
  abre posicion.
- Los lados son un catalogo (`Side` de `position.py`): la aritmetica se escribe
  una vez sobre el signo `s` y las columnas adversa y favorable; el loop no
  pregunta por el lado.

Campos de cada trade: los de la seccion 2.1 salvo `path` (`side`,
`entry_time` y `exit_time` como etiqueta de la vela donde cae el fill,
`entry_price`, `exit_price`, `gross_pct`, `funding_pct`, `reason`), mas
`pnl_pct` (`trade_net` con el fee de la corrida), del que salen las stats.

Limitaciones vigentes, explicitas:
- direction='long', entry='single', sin leverage. Otra cosa levanta NotImplementedError.
- Sin funding: `funding_pct` vale 0.0 en todo trade.
- `fee_pct` plano por lado, sin slippage. No distingue maker de taker ni venue.
- Una posicion abierta al final de los datos no se registra.
- El drawdown de `stats` es sobre trades cerrados, no mark-to-market.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from sr_aurum.backtest.position import LONG, CostSpec, Side, trade_net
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


@dataclass(frozen=True, slots=True)
class _Leg:
    """
    Un lado activo de la estrategia.

    entry : flanco de entrada por vela, ya restringido a `trade_start`.
    exit  : condicion de salida por vela.
    """

    side: Side
    entry: np.ndarray
    exit: np.ndarray


@dataclass(slots=True)
class _Open:
    """La posicion abierta: su lado, el fill de entrada y la etiqueta de esa vela."""

    leg: _Leg
    entry_price: float
    entry_time: pd.Timestamp


def run_backtest(
    strategy: ResolvedStrategy,
    dfs: dict[str, pd.DataFrame],
    fee_pct: float = 0.001,
    *,
    trade_start: pd.Timestamp | None = None,
) -> BacktestResult:
    """
    Corre un backtest sobre velas ya cargadas.

    strategy    : ResolvedStrategy — salida de config.load_strategy().
    dfs         : { timeframe: DataFrame OHLCV con DatetimeIndex } — debe incluir
                  todos los TFs del arbol, ya con su warmup por delante.
    fee_pct     : fee por lado (0.001 = 0.1%).
    trade_start : etiqueta de la primera vela base cuya senal puede abrir
                  posicion. None = desde la primera vela.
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
    window = _entry_window(df.index, trade_start)
    legs = (
        _Leg(
            side=LONG,
            entry=_rising_edge(buy_signal.to_numpy(dtype=bool)) & window,
            exit=sell_signal.to_numpy(dtype=bool),
        ),
    )
    trades = _simulate(df, legs, spec.risk.sl_pct, spec.risk.tp_pct, CostSpec(fee_pct, 0.0))

    return BacktestResult(
        strategy_id=spec.strategy_id,
        trades=trades,
        stats=_compute_stats(trades),
        buy_signal=buy_signal,
        sell_signal=sell_signal,
    )


def _rising_edge(condition: np.ndarray) -> np.ndarray:
    """
    True en `i` si la condicion esta prendida en `i` y apagada en `i-1`.

    En la primera vela es False: no se sabe si la condicion se acaba de prender
    o ya venia prendida, y una condicion prendida al empezar no entra (M1).
    """
    edge = np.zeros(len(condition), dtype=bool)
    edge[1:] = condition[1:] & ~condition[:-1]
    return edge


def _entry_window(index: pd.Index, trade_start: pd.Timestamp | None) -> np.ndarray:
    """Velas cuya senal puede abrir posicion: etiqueta `>= trade_start` (M6)."""
    if trade_start is None:
        return np.ones(len(index), dtype=bool)
    return np.asarray(index >= pd.Timestamp(trade_start), dtype=bool)


def _simulate(
    df: pd.DataFrame,
    legs: tuple[_Leg, ...],
    sl_pct: float | None,
    tp_pct: float | None,
    cost: CostSpec,
) -> list[dict]:
    """
    Recorre las velas en orden. En cada vela `j`:

    1. Apertura: ejecuta lo que decidio el cierre de `j-1` (salida por senal o
       entrada), al precio `open[j]`.
    2. Durante la vela: SL y TP en reposo de la posicion abierta, incluida la
       que entro en esta apertura.
    3. Cierre: decide sobre el estado a ese cierre. Con posicion, si la senal de
       salida pide cerrar; sin posicion, si algun lado tiene flanco de entrada.
       En la ultima vela no decide nada: no hay apertura siguiente.
    """
    index = df.index
    n = len(df)
    bars = {col: df[col].to_numpy(dtype=np.float64) for col in ("open", "high", "low", "close")}
    opens = bars["open"]

    trades: list[dict] = []
    position: _Open | None = None
    exit_next = False  # el cierre anterior pidio salir por senal
    enter_next: _Leg | None = None  # el cierre anterior pidio entrar de este lado

    for j in range(n):
        # 1. Apertura.
        if exit_next:
            trades.append(_trade(position, index[j], float(opens[j]), "signal", cost))
            position = None
        if enter_next is not None:
            position = _Open(leg=enter_next, entry_price=float(opens[j]), entry_time=index[j])
        exit_next, enter_next = False, None

        # 2. Ordenes en reposo.
        if position is not None:
            side = position.leg.side
            hit = _resting_exit(
                side.sign,
                position.entry_price,
                sl_pct,
                tp_pct,
                float(opens[j]),
                float(bars[side.adverse][j]),
                float(bars[side.favorable][j]),
            )
            if hit is not None:
                trades.append(_trade(position, index[j], hit[0], hit[1], cost))
                position = None

        # 3. Cierre: decisiones para la apertura de j+1.
        if j + 1 >= n:
            break
        if position is not None:
            exit_next = bool(position.leg.exit[j])
        else:
            entering = [leg for leg in legs if leg.entry[j]]
            # Mas de un lado a la vez es el conflicto de M7 (paso 8): no entra ninguno.
            if len(entering) == 1:
                enter_next = entering[0]

    return trades


def _resting_exit(
    sign: int,
    entry_price: float,
    sl_pct: float | None,
    tp_pct: float | None,
    open_: float,
    adverse: float,
    favorable: float,
) -> tuple[float, str] | None:
    """
    (precio de fill, motivo) si el SL o el TP en reposo llenan en esta vela.

    El SL va primero: si los dos se tocan en la misma vela, gana el SL. Se toca
    cuando el extremo adverso llega al nivel; si la apertura ya esta en el nivel
    o pasado el nivel (gap), llena en la apertura, que es peor (M3). El TP llena
    en su nivel aunque la vela abra pasado el nivel: limite, pesimista.
    """
    if sl_pct is not None:
        level = entry_price * (1.0 - sign * sl_pct)
        if sign * (adverse - level) <= 0.0:
            return (open_ if sign * (open_ - level) <= 0.0 else level), "sl"
    if tp_pct is not None:
        level = entry_price * (1.0 + sign * tp_pct)
        if sign * (favorable - level) >= 0.0:
            return level, "tp"
    return None


def _trade(position: _Open, exit_time: pd.Timestamp, exit_price: float, reason: str, cost: CostSpec) -> dict:
    """Un trade cerrado, con los campos de la seccion 2.1 menos `path`, y `pnl_pct`."""
    side = position.leg.side
    trade = {
        "side": side.name,
        "entry_time": position.entry_time,
        "exit_time": exit_time,
        "entry_price": position.entry_price,
        "exit_price": exit_price,
        "gross_pct": float(side.sign * (exit_price / position.entry_price - 1.0)),
        "funding_pct": 0.0,
        "reason": reason,
    }
    trade["pnl_pct"] = trade_net(trade, cost)
    return trade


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
