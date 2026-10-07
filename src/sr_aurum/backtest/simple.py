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
demas: ledger, sizing, CostModel por venue, funding, fills duales.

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
- Costo por lado (M4): `c = cost.per_side` (fee + slippage) sobre el nocional
  de cada lado, sin mover el precio de fill. La lista de trades no depende del
  costo; el costo solo entra al equity y a las stats.
- Exposicion (M5): fraccion `exposure` del equity en cada trade, en
  (0, MAX_EXPOSURE]; el resto queda en caja a 0%. No hay apalancamiento.
- Una posicion abierta en la ultima vela se cierra a su cierre con
  `reason="end"` (M2): entra al equity, no a las metricas por trade.
- Equity por vela (M2): es el `equity_curve` de `position.py` sobre las velas
  desde `trade_start`; aca no hay otra formula de equity. `max_drawdown_pct` es
  el de esa curva: mark-to-market por vela, contra el capital inicial 1.0.
- Equity en cero (M2, seccion 5): si un trade deja el equity en cero o menos,
  la corrida termina ahi. Ese trade se registra entero, el loop no abre otro,
  y `ruined_at` es la vela donde el equity llego a cero.

Campos de cada trade: exactamente los de la seccion 2.1 (`side`,
`entry_time` y `exit_time` como etiqueta de la vela donde cae el fill,
`entry_price`, `exit_price`, `gross_pct`, `funding_pct`, `reason` y `path`, el
camino vela a vela); cada uno pasa `validate_trade` al cerrarse. El neto no se
guarda: depende del costo, y sale de `trade_net`.

Limitaciones vigentes, explicitas:
- direction='long', entry='single', sin leverage. Otra cosa levanta NotImplementedError.
- Sin funding: `funding_pct` y la columna `funding` del camino valen 0.0.
- Costo plano por lado: no distingue maker de taker ni venue.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from sr_aurum.backtest.position import (
    LONG,
    MAX_EXPOSURE,
    CostSpec,
    Side,
    equity_curve,
    trade_net,
    validate_trade,
)
from sr_aurum.config.loader import ResolvedStrategy
from sr_aurum.pipeline.indicators import populate_indicators
from sr_aurum.rules.rule_classes import evaluate_tree

# Costo por defecto de la firma (seccion 2): 0,1% de fee por lado, sin slippage.
DEFAULT_COST = CostSpec(0.001, 0.0)


def _empty_equity() -> pd.Series:
    return pd.Series([], index=pd.DatetimeIndex([]), name="equity", dtype=np.float64)


@dataclass(slots=True)
class BacktestResult:
    """
    Lo que devuelve una corrida (seccion 2.1).

    trades     : los trades en orden, con los campos de la seccion 2.1; todos
                 pasan `validate_trade`. Incluye el `end` si quedo una posicion
                 abierta al final.
    equity     : `equity_curve` de la corrida, sobre las velas desde `trade_start`.
    stats      : resumen para los tests del motor. Las metricas por trade no
                 cuentan los `end`; el retorno y el drawdown salen de `equity`.
    *_signal   : condiciones evaluadas por vela. Las del corto son None en
                 "solo largo" (el corto entra en el paso 8).
    conflicts  : entradas simultaneas de los dos lados (M7); 0 con un solo lado.
    ruined_at  : vela donde un trade dejo el equity en cero o menos y la corrida
                 termino, o None.
    """

    strategy_id: str
    trades: list[dict] = field(default_factory=list)
    equity: pd.Series = field(default_factory=_empty_equity)
    stats: dict = field(default_factory=dict)
    buy_signal: pd.Series | None = None
    sell_signal: pd.Series | None = None
    short_entry_signal: pd.Series | None = None
    short_exit_signal: pd.Series | None = None
    conflicts: int = 0
    ruined_at: pd.Timestamp | None = None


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
    """La posicion abierta: su lado, el fill de entrada y la posicion de esa vela."""

    leg: _Leg
    entry_price: float
    entry_at: int


def run_backtest(
    strategy: ResolvedStrategy,
    dfs: dict[str, pd.DataFrame],
    cost: CostSpec = DEFAULT_COST,
    *,
    exposure: float = 1.0,
    trade_start: pd.Timestamp | None = None,
) -> BacktestResult:
    """
    Corre un backtest sobre velas ya cargadas.

    strategy    : ResolvedStrategy — salida de config.load_strategy().
    dfs         : { timeframe: DataFrame OHLCV con DatetimeIndex } — debe incluir
                  todos los TFs del arbol, ya con su warmup por delante.
    cost        : costo por lado, fee + slippage (M4). No mueve los fills.
    exposure    : fraccion del equity que entra en cada trade, en
                  (0, MAX_EXPOSURE] (M5). Fuera de rango, ValueError.
    trade_start : etiqueta de la primera vela base cuya senal puede abrir
                  posicion, y primera vela del equity. None = desde la primera vela.
    """
    if not (0.0 < exposure <= MAX_EXPOSURE):
        raise ValueError(f"exposure={exposure!r} fuera de (0, {MAX_EXPOSURE}]")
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
    trades, ruined_at = _simulate(df, legs, spec.risk.sl_pct, spec.risk.tp_pct, cost, exposure)
    equity = equity_curve(df.index[window], trades, cost, exposure)

    return BacktestResult(
        strategy_id=spec.strategy_id,
        trades=trades,
        equity=equity,
        stats=_compute_stats(trades, equity, cost),
        buy_signal=buy_signal,
        sell_signal=sell_signal,
        ruined_at=ruined_at,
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
    """Velas cuya senal puede abrir posicion, y las del equity: etiqueta `>= trade_start` (M6)."""
    if trade_start is None:
        return np.ones(len(index), dtype=bool)
    return np.asarray(index >= pd.Timestamp(trade_start), dtype=bool)


def _simulate(
    df: pd.DataFrame,
    legs: tuple[_Leg, ...],
    sl_pct: float | None,
    tp_pct: float | None,
    cost: CostSpec,
    exposure: float,
) -> tuple[list[dict], pd.Timestamp | None]:
    """
    Recorre las velas en orden y devuelve (trades, ruined_at). En cada vela `j`:

    1. Apertura: ejecuta lo que decidio el cierre de `j-1` (salida por senal o
       entrada), al precio `open[j]`.
    2. Durante la vela: SL y TP en reposo de la posicion abierta, incluida la
       que entro en esta apertura.
    3. Cierre: decide sobre el estado a ese cierre. Con posicion, si la senal de
       salida pide cerrar; sin posicion, si algun lado tiene flanco de entrada.
       En la ultima vela no decide nada: no hay apertura siguiente, y una
       posicion abierta se cierra a su cierre (`end`).

    Si un trade cerrado deja el equity en cero o menos, la corrida termina ahi.
    """
    index = df.index
    n = len(df)
    bars = {col: df[col].to_numpy(dtype=np.float64) for col in ("open", "high", "low", "close")}
    opens = bars["open"]

    trades: list[dict] = []
    position: _Open | None = None
    exit_next = False  # el cierre anterior pidio salir por senal
    enter_next: _Leg | None = None  # el cierre anterior pidio entrar de este lado

    def close(at: int, price: float, reason: str) -> pd.Timestamp | None:
        trade = _trade(position, bars, index, at, price, reason)
        trades.append(trade)
        return _ruin(trade, cost, exposure)

    for j in range(n):
        # 1. Apertura.
        if exit_next:
            ruined_at = close(j, float(opens[j]), "signal")
            position = None
            if ruined_at is not None:
                return trades, ruined_at
        if enter_next is not None:
            position = _Open(leg=enter_next, entry_price=float(opens[j]), entry_at=j)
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
                ruined_at = close(j, hit[0], hit[1])
                position = None
                if ruined_at is not None:
                    return trades, ruined_at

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

    # Posicion abierta al final: se cierra al ultimo cierre (M2).
    if position is not None:
        return trades, close(n - 1, float(bars["close"][n - 1]), "end")
    return trades, None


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


# Columnas de la ultima fila del camino que guardan el extremo de la vela, por
# motivo de salida (seccion 2.1). En el resto de los casos llevan `exit_price`:
# el fill ocurre adentro de la vela y no se sabe que paso despues.
_LAST_ROW_KEEPS_EXTREME = {"adverse": ("tp", "end"), "favorable": ("end",)}


def _trade(
    position: _Open,
    bars: dict[str, np.ndarray],
    index: pd.Index,
    exit_at: int,
    exit_price: float,
    reason: str,
) -> dict:
    """
    Un trade cerrado, con los campos de la seccion 2.1 y su camino vela a vela.

    El camino va de la vela de entrada a la de salida inclusive: el cierre de
    cada vela (en la ultima, `exit_price`), los extremos adverso y favorable del
    lado (en la ultima, segun el motivo) y el funding acumulado (0 en este paso).
    """
    side = position.leg.side
    rows = slice(position.entry_at, exit_at + 1)
    columns = {
        "close": bars["close"][rows].copy(),
        "adverse": bars[side.adverse][rows].copy(),
        "favorable": bars[side.favorable][rows].copy(),
    }
    columns["close"][-1] = exit_price
    for column, keeps in _LAST_ROW_KEEPS_EXTREME.items():
        if reason not in keeps:
            columns[column][-1] = exit_price
    columns["funding"] = np.zeros(exit_at + 1 - position.entry_at, dtype=np.float64)
    path = pd.DataFrame(columns, index=index[rows], dtype=np.float64)

    trade = {
        "side": side.name,
        "entry_time": index[position.entry_at],
        "exit_time": index[exit_at],
        "entry_price": position.entry_price,
        "exit_price": exit_price,
        "gross_pct": float(side.sign * (exit_price / position.entry_price - 1.0)),
        "funding_pct": float(side.sign * columns["funding"][-1]),
        "reason": reason,
        "path": path,
    }
    validate_trade(trade)
    return trade


def _ruin(trade: dict, cost: CostSpec, exposure: float) -> pd.Timestamp | None:
    """
    Vela donde el trade deja el equity en cero o menos, o None.

    El equity del trade escala con el equity al entrar, que es positivo: si
    llega a cero no depende de lo que paso antes. Se mira con `equity_curve`
    sobre el camino del trade solo, para no escribir otra formula de equity.
    """
    marks = equity_curve(trade["path"].index, [trade], cost, exposure)
    ruined = np.flatnonzero(marks.to_numpy() <= 0.0)
    return marks.index[ruined[0]] if ruined.size else None


def _compute_stats(trades: list[dict], equity: pd.Series, cost: CostSpec) -> dict:
    """
    Resumen de la corrida.

    `total_return_pct` y `max_drawdown_pct` salen de `equity`: mark-to-market
    por vela, con la posicion abierta al final incluida y el capital inicial 1.0
    como primer maximo. El drawdown es negativo o cero. El resto son metricas
    por trade, sin los `end`, con el neto de `trade_net` a exposicion 1.
    """
    values = equity.to_numpy(dtype=np.float64)
    if values.size:
        running_max = np.maximum.accumulate(np.concatenate(([1.0], values)))[1:]
        total_return = float(values[-1] - 1.0)
        max_drawdown = float((values / running_max - 1.0).min())
    else:
        total_return = max_drawdown = 0.0

    nets = np.array([trade_net(t, cost) for t in trades if t["reason"] != "end"])
    stats = {
        "n_trades": len(nets),
        "win_rate": float((nets > 0).mean()) if nets.size else 0.0,
        "total_return_pct": total_return,
        "max_drawdown_pct": max_drawdown,
    }
    if nets.size:
        stats["avg_pnl_pct"] = float(nets.mean())
        stats["best_pnl_pct"] = float(nets.max())
        stats["worst_pnl_pct"] = float(nets.min())
    return stats
