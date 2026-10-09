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
demas: ledger, sizing, CostModel por venue, fills duales.

FLOAT, DECLARADO
----------------
Todo es `float` porque aca no hay dinero ni ledger: son fracciones de un
equity normalizado. Vale tambien para el funding, que la Fase 4 aplica con
`Decimal`. Esta excepcion a la invariante 2 NO se hereda a la Fase 3.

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
- El stop (SL o liquidacion, abajo) y el TP son ordenes en reposo desde la
  propia vela de entrada (el fill es su apertura: toda la vela ocurre
  despues). Si los dos caen en la misma vela gana el stop (criterio
  conservador, F4.7).
- Stop (M3): nivel `fill x (1 - s x pct)`, tocado por el extremo adverso de la
  vela; si la vela abre en el nivel o pasado el nivel (gap), llena en la
  apertura. TP: nivel `fill x (1 + s x tp)`, llena siempre en el nivel (orden
  limite: pesimista con gap).
- `trade_start` (M6): indicadores y senales se calculan con todo el frame,
  warmup incluido, pero solo una senal de una vela con etiqueta `>= trade_start`
  abre posicion.
- Los lados son un catalogo (`Side` de `position.py`, M7): la aritmetica se
  escribe una vez sobre el signo `s` y las columnas adversa y favorable; el
  loop no pregunta por el lado en ningun `if`. `direction` elige que lados
  estan activos (`long`: el largo; `both`: el largo y el corto). El largo lee
  los arboles `(buy, sell)` y el corto `(short_entry, short_exit)`.
- Una posicion a la vez. Un flanco de entrada del lado contrario con la
  posicion abierta la cierra y abre la otra en la misma apertura
  (`reason="flip"`: dos trades que comparten la vela, dos costos). Si los dos
  lados tienen flanco de entrada en la misma vela no entra ninguno (tampoco da
  vuelta una posicion abierta), y la vela se cuenta en `conflicts`.
- Stop del lado: el SL del bloque `risk` y, si el lado la tiene
  (`Side.liq_pct`: el corto a 1x, +90%), la liquidacion implicita. Manda el
  nivel mas cercano al fill; con los dos al mismo nivel, el SL. La liquidacion
  va por el mismo camino que el SL (`reason="liq"`): con gap llena en la
  apertura, y si eso deja el equity en cero o menos la corrida termina.
- Funding (M8): `funding` son tasas indexadas por su timestamp real (positiva
  = paga el largo). Cada trade cobra o paga todo evento con
  `hora del fill de entrada <= evento < hora del fill de salida`, sobre el
  nocional valuado a la apertura de la vela base que lo contiene: es
  `funding_path` de `position.py`, sin otra formula aca. Hora de un fill
  (seccion 2.1): en la apertura (entrada, `signal`, `flip`), la etiqueta de la
  vela; dentro de la vela (`sl`, `tp`, `liq`) y en `end`, su cierre. Con
  `market="usdm_perp"` el funding es obligatorio (una serie vacia si la serie
  no tiene perpetuo, como el oro); sin funding, `funding_pct` y la columna
  `funding` del camino valen 0.0.

Campos de cada trade: exactamente los de la seccion 2.1 (`side`,
`entry_time` y `exit_time` como etiqueta de la vela donde cae el fill,
`entry_price`, `exit_price`, `gross_pct`, `funding_pct`, `reason` y `path`, el
camino vela a vela); cada uno pasa `validate_trade` al cerrarse. El neto no se
guarda: depende del costo, y sale de `trade_net`.

Limitaciones vigentes, explicitas:
- direction='long' o 'both', entry='single', sin leverage. Otra cosa
  (incluido direction='short' solo) levanta NotImplementedError.
- Costo plano por lado: no distingue maker de taker ni venue.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from sr_aurum.backtest.metrics import max_drawdown, trade_stats
from sr_aurum.backtest.position import (
    MAX_EXPOSURE,
    REASONS,
    SIDES,
    CostSpec,
    Side,
    equity_curve,
    exit_fill_time,
    funding_path,
    trade_net,
    validate_trade,
)
from sr_aurum.config.loader import ResolvedStrategy
from sr_aurum.data.timeframes import timeframe_ms
from sr_aurum.pipeline.indicators import populate_indicators
from sr_aurum.rules.rule_classes import evaluate_tree

# Costo por defecto de la firma (seccion 2): 0,1% de fee por lado, sin slippage.
DEFAULT_COST = CostSpec(0.001, 0.0)

# Lados activos por `direction` (M7). `short` solo no esta: NotImplementedError.
_DIRECTION_SIDES = {"long": ("long",), "both": ("long", "short")}
# Arboles de ResolvedStrategy que son la entrada y la salida de cada lado (2.1).
_SIDE_TREES = {"long": ("buy", "sell"), "short": ("short_entry", "short_exit")}
# Mercados donde el funding existe y no puede faltar (M8).
_FUNDING_REQUIRED = frozenset({"usdm_perp"})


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
                 Con la convencion de `metrics.py` (ver `_compute_stats`).
    *_signal   : condiciones evaluadas por vela. Las del corto son None en
                 "solo largo".
    conflicts  : velas desde `trade_start` con flanco de entrada de los dos
                 lados a la vez (M7); 0 con un solo lado.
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
    stop  : (fraccion contra el fill, motivo) del stop en reposo, o None.
    """

    side: Side
    entry: np.ndarray
    exit: np.ndarray
    stop: tuple[float, str] | None


@dataclass(slots=True)
class _Open:
    """La posicion abierta: su lado, el fill de entrada y la posicion de esa vela."""

    leg: _Leg
    entry_price: float
    entry_at: int


@dataclass(frozen=True, slots=True)
class _Funding:
    """Los eventos de funding de la corrida y la duracion de la vela base (hora de los fills)."""

    events: pd.Series
    candle: pd.Timedelta


def run_backtest(
    strategy: ResolvedStrategy,
    dfs: dict[str, pd.DataFrame],
    cost: CostSpec = DEFAULT_COST,
    *,
    exposure: float = 1.0,
    trade_start: pd.Timestamp | None = None,
    funding: pd.Series | None = None,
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
    funding     : tasas de funding (fraccion; positiva = paga el largo)
                  indexadas por su timestamp real, con la misma zona horaria
                  que las velas (M8). Obligatorio con market='usdm_perp' (una
                  serie vacia para una serie sin perpetuo); None = sin funding.
    """
    if not (0.0 < exposure <= MAX_EXPOSURE):
        raise ValueError(f"exposure={exposure!r} fuera de (0, {MAX_EXPOSURE}]")
    spec = strategy.spec
    sides = _DIRECTION_SIDES.get(spec.direction)
    if sides is None or spec.entry != "single" or spec.leverage != 1:
        raise NotImplementedError(
            f"El backtest semilla soporta direction long o both, entry single y leverage=1; "
            f"recibido direction={spec.direction!r}, entry={spec.entry!r}, leverage={spec.leverage!r}."
        )
    if funding is None and spec.market in _FUNDING_REQUIRED:
        raise ValueError(
            f"Estrategia '{spec.strategy_id}': market={spec.market!r} paga funding y no se paso "
            f"ninguna serie. Una serie sin perpetuo pasa una serie vacia, declarada."
        )

    base_tf = strategy.base_tf
    df = dfs[base_tf]
    funding_spec = None if funding is None else _funding_spec(funding, df.index, base_tf)
    populate_indicators(dfs, strategy.pipeline_reqs)

    window = _entry_window(df.index, trade_start)
    signals: dict[str, pd.Series] = {}
    legs = []
    for name in sides:
        entry_tree, exit_tree = _SIDE_TREES[name]
        for tree in (entry_tree, exit_tree):
            signals[tree] = evaluate_tree(getattr(strategy, tree), dfs, base_tf)
        side = SIDES[name]
        legs.append(
            _Leg(
                side=side,
                entry=_rising_edge(signals[entry_tree].to_numpy(dtype=bool)) & window,
                exit=signals[exit_tree].to_numpy(dtype=bool),
                stop=_stop(side, spec.risk.sl_pct),
            )
        )
    legs = tuple(legs)

    trades, ruined_at = _simulate(df, legs, spec.risk.tp_pct, cost, exposure, funding_spec)
    equity = equity_curve(df.index[window], trades, cost, exposure)

    return BacktestResult(
        strategy_id=spec.strategy_id,
        trades=trades,
        equity=equity,
        stats=_compute_stats(trades, equity, cost),
        buy_signal=signals["buy"],
        sell_signal=signals["sell"],
        short_entry_signal=signals.get("short_entry"),
        short_exit_signal=signals.get("short_exit"),
        conflicts=_conflicts(legs),
        ruined_at=ruined_at,
    )


def _funding_spec(funding: pd.Series, index: pd.Index, base_tf: str) -> _Funding:
    """
    Valida la serie de funding contra las velas y fija la duracion de la vela
    base, que da la hora de los fills que ocurren a su cierre (seccion 2.1).
    """
    if not isinstance(funding, pd.Series) or not isinstance(funding.index, pd.DatetimeIndex):
        raise ValueError("funding tiene que ser una pd.Series indexada por timestamps (DatetimeIndex)")
    candles_tz = getattr(index, "tz", None)
    if (funding.index.tz is None) != (candles_tz is None):
        raise ValueError(
            f"la zona horaria del funding ({funding.index.tz}) no es la de las velas ({candles_tz})"
        )
    return _Funding(events=funding, candle=pd.Timedelta(milliseconds=timeframe_ms(base_tf)))


def _stop(side: Side, sl_pct: float | None) -> tuple[float, str] | None:
    """
    El stop en reposo de un lado: el SL del bloque `risk` y la liquidacion
    implicita del lado (`liq_pct`, M7), si existen. Manda el mas cercano al
    fill; con los dos al mismo nivel, el SL (`min` se queda con el primero).
    """
    stops = [(pct, reason) for pct, reason in ((sl_pct, "sl"), (side.liq_pct, "liq")) if pct is not None]
    return min(stops, key=lambda stop: stop[0]) if stops else None


def _conflicts(legs: tuple[_Leg, ...]) -> int:
    """Velas con flanco de entrada de mas de un lado a la vez (M7). Ya restringidos a `trade_start`."""
    entries = np.sum([leg.entry for leg in legs], axis=0)
    return int(np.count_nonzero(entries > 1))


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
    tp_pct: float | None,
    cost: CostSpec,
    exposure: float,
    funding: _Funding | None,
) -> tuple[list[dict], pd.Timestamp | None]:
    """
    Recorre las velas en orden y devuelve (trades, ruined_at). En cada vela `j`:

    1. Apertura: ejecuta lo que decidio el cierre de `j-1`, al precio
       `open[j]`: la salida (por senal, o `flip`) y despues la entrada. Un
       `flip` hace las dos cosas en la misma apertura.
    2. Durante la vela: stop y TP en reposo de la posicion abierta, incluida la
       que entro en esta apertura.
    3. Cierre: decide sobre el estado a ese cierre. Un solo lado con flanco de
       entrada entra si no hay posicion, da vuelta la posicion del otro lado y
       se ignora si la posicion ya es de ese lado; con mas de un lado a la vez
       no entra ninguno. Si no da vuelta, la posicion abierta sale si su senal
       de salida lo pide. En la ultima vela no decide nada: no hay apertura
       siguiente, y una posicion abierta se cierra a su cierre (`end`).

    Si un trade cerrado deja el equity en cero o menos, la corrida termina ahi.
    """
    index = df.index
    n = len(df)
    bars = {col: df[col].to_numpy(dtype=np.float64) for col in ("open", "high", "low", "close")}
    opens = bars["open"]

    trades: list[dict] = []
    position: _Open | None = None
    exit_next: str | None = None  # motivo de la salida que pidio el cierre anterior
    enter_next: _Leg | None = None  # el lado que pidio entrar el cierre anterior

    def close(at: int, price: float, reason: str) -> pd.Timestamp | None:
        trade = _trade(position, bars, index, at, price, reason, funding)
        trades.append(trade)
        return _ruin(trade, cost, exposure)

    for j in range(n):
        # 1. Apertura.
        if exit_next is not None:
            ruined_at = close(j, float(opens[j]), exit_next)
            position = None
            if ruined_at is not None:
                return trades, ruined_at
        if enter_next is not None:
            position = _Open(leg=enter_next, entry_price=float(opens[j]), entry_at=j)
        exit_next, enter_next = None, None

        # 2. Ordenes en reposo.
        if position is not None:
            leg = position.leg
            hit = _resting_exit(
                leg.side.sign,
                position.entry_price,
                leg.stop,
                tp_pct,
                float(opens[j]),
                float(bars[leg.side.adverse][j]),
                float(bars[leg.side.favorable][j]),
            )
            if hit is not None:
                ruined_at = close(j, hit[0], hit[1])
                position = None
                if ruined_at is not None:
                    return trades, ruined_at

        # 3. Cierre: decisiones para la apertura de j+1.
        if j + 1 >= n:
            break
        entering = [leg for leg in legs if leg.entry[j]]
        held = position.leg if position is not None else None
        # Mas de un lado a la vez es un conflicto (M7): no entra ninguno. Un
        # flanco del lado que ya esta abierto se ignora.
        if len(entering) == 1 and entering[0] is not held:
            enter_next = entering[0]
        if held is not None:
            if enter_next is not None:
                exit_next = "flip"
            elif held.exit[j]:
                exit_next = "signal"

    # Posicion abierta al final: se cierra al ultimo cierre (M2).
    if position is not None:
        return trades, close(n - 1, float(bars["close"][n - 1]), "end")
    return trades, None


def _resting_exit(
    sign: int,
    entry_price: float,
    stop: tuple[float, str] | None,
    tp_pct: float | None,
    open_: float,
    adverse: float,
    favorable: float,
) -> tuple[float, str] | None:
    """
    (precio de fill, motivo) si el stop (SL o liquidacion) o el TP en reposo
    llenan en esta vela.

    El stop va primero: si los dos se tocan en la misma vela, gana el stop. Se
    toca cuando el extremo adverso llega al nivel; si la apertura ya esta en el
    nivel o pasado el nivel (gap), llena en la apertura, que es peor (M3). El TP
    llena en su nivel aunque la vela abra pasado el nivel: limite, pesimista.
    """
    if stop is not None:
        stop_pct, reason = stop
        level = entry_price * (1.0 - sign * stop_pct)
        if sign * (adverse - level) <= 0.0:
            return (open_ if sign * (open_ - level) <= 0.0 else level), reason
    if tp_pct is not None:
        level = entry_price * (1.0 + sign * tp_pct)
        if sign * (favorable - level) >= 0.0:
            return level, "tp"
    return None


def _trade(
    position: _Open,
    bars: dict[str, np.ndarray],
    index: pd.Index,
    exit_at: int,
    exit_price: float,
    reason: str,
    funding: _Funding | None,
) -> dict:
    """
    Un trade cerrado, con los campos de la seccion 2.1 y su camino vela a vela.

    El camino va de la vela de entrada a la de salida inclusive: el cierre de
    cada vela (en la ultima, `exit_price`), los extremos adverso y favorable del
    lado (en la ultima, segun el motivo: `REASONS` de `position.py`) y el
    funding acumulado `F`.
    """
    side = position.leg.side
    rows = slice(position.entry_at, exit_at + 1)
    labels = index[rows]
    columns = {
        "close": bars["close"][rows].copy(),
        "adverse": bars[side.adverse][rows].copy(),
        "favorable": bars[side.favorable][rows].copy(),
    }
    columns["close"][-1] = exit_price
    for column in ("adverse", "favorable"):
        if column not in REASONS[reason].last_row_extreme:
            columns[column][-1] = exit_price
    if funding is None:
        columns["funding"] = np.zeros(len(labels), dtype=np.float64)
    else:
        # Hora de los fills (seccion 2.1): la entrada siempre en una apertura; la
        # salida, segun el motivo (`exit_fill_time` lee solo la vela y el motivo).
        t_out = exit_fill_time({"exit_time": labels[-1], "reason": reason}, funding.candle)
        columns["funding"] = funding_path(
            funding.events, labels, bars["open"][rows], position.entry_price, labels[0], t_out
        )
    path = pd.DataFrame(columns, index=labels, dtype=np.float64)

    trade = {
        "side": side.name,
        "entry_time": labels[0],
        "exit_time": labels[-1],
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
    Resumen de la corrida, con las funciones y la convencion de `metrics.py`
    (paso 9e, mejora b): ninguna cuenta propia.

    `total_return_pct` sale del ultimo valor de `equity`, y `max_drawdown_pct`
    es `metrics.max_drawdown(equity)`: mark-to-market por vela, con la
    posicion abierta al final incluida y el capital inicial 1.0 como primer
    maximo, como fraccion POSITIVA (0.2 es una caida de 20%). Sin velas, los
    dos valen 0.0.

    `n_trades`, `win_rate` y `avg_pnl_pct` son `n`, `win_rate` y `expectancy`
    de `metrics.trade_stats` (sin los `end`, con funding, a exposicion 1). Sin
    trades el acierto es `nan`, no un 0 inventado, y no hay `avg_pnl_pct`,
    `best_pnl_pct` ni `worst_pnl_pct`; esos dos ultimos son el mayor y el
    menor `trade_net` de los mismos trades.
    """
    if len(equity):
        total_return = float(equity.iloc[-1] - 1.0)
        drawdown = max_drawdown(equity)
    else:
        total_return = drawdown = 0.0

    per_trade = trade_stats(trades, cost)
    stats = {
        "n_trades": per_trade["n"],
        "win_rate": per_trade["win_rate"],
        "total_return_pct": total_return,
        "max_drawdown_pct": drawdown,
    }
    if per_trade["n"]:
        nets = [trade_net(t, cost) for t in trades if t["reason"] != "end"]
        stats["avg_pnl_pct"] = per_trade["expectancy"]
        stats["best_pnl_pct"] = float(max(nets))
        stats["worst_pnl_pct"] = float(min(nets))
    return stats
