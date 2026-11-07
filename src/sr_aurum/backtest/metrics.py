"""
Metricas del research exploratorio: funciones puras sobre el equity y los
trades de una corrida ya hecha.

ALCANCE
-------
Contrato de `docs/research/EXPLORATORIO_DISENO.md`, seccion 2.1 (bloque
`backtest/metrics.py (9a)`), con las definiciones de la seccion 4. Es la
semilla de `engine/metrics.py`: el set de metricas del roadmap, el exceso de
timing con las dos series pasivas, el CAGR al DD objetivo, el perfil del
trade, el recalculo sin funding sobre los mismos trades y el costo de ruptura.

`deflated_sharpe` es informativa: no decide ningun criterio. Sus convenciones
(Sharpe por observacion, curtosis total, varianza de la hipotesis nula) estan en
su docstring.

Las funciones reciben el equity, los trades y las series como argumento: no
cargan nada ni deciden nada. `equity` es siempre la `Series` de
`position.equity_curve` (o una con la misma convencion): el equity al CIERRE de
cada vela, indexado por la etiqueta (hora de apertura) de la vela, con capital
inicial 1.0 en la apertura de la primera vela, que no es una fila. Los trades
son los `dict` de la seccion 2.1 (pasan `validate_trade`).

FLOAT, DECLARADO
----------------
Todo es `float` porque aca no hay dinero ni ledger: son fracciones de un
equity normalizado a 1.0. Esta excepcion a la invariante 2 NO se hereda a la
Fase 3.

TRADES `end`
------------
Una posicion abierta al final de la corrida cierra con `reason="end"`. Esta en
el equity, asi que `timing_excess` y `side_fractions` la incluyen;
`trade_stats`, `trade_profile` y `breakeven_cost` no (seccion 2.1).

CONVENCIONES QUE EL PLAN NO FIJA (decididas aca, una sola vez)
---------------------------------------------------------------
- Tiempo de calendario: la corrida va de la apertura de la primera vela (donde
  el capital vale 1.0) al cierre de la ultima. La duracion de la vela base es
  la menor distancia entre etiquetas (con una sola vela, la `freq` del indice).
- Un año de calendario son 365,25 dias (CAGR).
- El pico del drawdown incluye el capital inicial 1.0.
- Sharpe: dias UTC por la etiqueta de la vela (el valor de la vela de las 23:00
  es el del fin de ese dia); el primer retorno diario es contra el capital
  inicial; desvio muestral (`ddof=1`).
- Por operacion: un trade gana si su neto es > 0; si no, es un fallo (perdida
  o cero). Asi acierto y fallo suman 1 y la expectativa es
  `acierto x ganancia media - fallo x perdida media`.
"""

from __future__ import annotations

import hashlib
import math
from statistics import NormalDist

import numpy as np
import pandas as pd

from sr_aurum.backtest.position import (
    SIDES,
    CostSpec,
    equity_curve,
    exit_fill_time,
    funding_by_candle,
    trade_marks,
    trade_net,
)

__all__ = [
    "adverse_drawdown",
    "breakeven_cost",
    "cagr",
    "cagr_at_target_dd",
    "calmar",
    "deflated_sharpe",
    "longest_flat_days",
    "max_drawdown",
    "passive_log_returns",
    "sharpe",
    "shared_trades_fraction",
    "side_fractions",
    "timing_excess",
    "trade_profile",
    "trade_stats",
    "trades_hash",
]

INITIAL_EQUITY = 1.0
DAYS_PER_YEAR = 365.25
# Anualizacion del Sharpe (A7): 365 si hay barra todos los dias, 252 si no.
PERIODS_EVERY_DAY = 365
PERIODS_TRADING_DAYS = 252
# Piso de la serie pasiva vendida: el mismo stop de liquidacion del corto
# (1 - SHORT.liq_pct). Escrito como literal para que valga 0,1 exacto.
PASSIVE_SHORT_FLOOR = 0.1
# CAGR al DD objetivo: tolerancia de 0,1 punto de DD, y cuantos tramos de
# exposicion se recorren antes de bisecar (para quedarse con la menor solucion).
TARGET_DD_TOLERANCE = 0.001
TARGET_DD_SCAN_STEPS = 20
_BISECTION_ITERATIONS = 200
# Constante de Euler-Mascheroni, para el maximo esperado de `deflated_sharpe`.
_EULER_GAMMA = 0.5772156649015329

# Campos que identifican un trade en `trades_hash` y `shared_trades_fraction`.
_IDENTITY_FIELDS = ("side", "entry_time", "exit_time", "entry_price", "exit_price", "reason")


# ---------------------------------------------------------------------------
# Auxiliares
# ---------------------------------------------------------------------------


def _check_equity(equity: pd.Series) -> np.ndarray:
    if not isinstance(equity, pd.Series):
        raise ValueError(f"equity tiene que ser una Series, no {type(equity).__name__}")
    if len(equity) == 0:
        raise ValueError("el equity esta vacio")
    if not isinstance(equity.index, pd.DatetimeIndex):
        raise ValueError("el equity tiene que estar indexado por etiquetas de vela")
    if not (equity.index.is_unique and equity.index.is_monotonic_increasing):
        raise ValueError("las etiquetas del equity tienen que ser crecientes y sin repetir")
    values = equity.to_numpy(dtype=np.float64)
    if not np.isfinite(values).all() or (values < 0).any():
        raise ValueError("el equity tiene valores no finitos o negativos")
    return values


def _candle(index: pd.DatetimeIndex) -> pd.Timedelta:
    """
    Duracion de la vela base: la menor distancia entre etiquetas (un hueco no
    la cambia) o, con una sola vela, lo que avanza la `freq` del indice.
    """
    if len(index) > 1:
        return (index[1:] - index[:-1]).min()
    if index.freq is not None:
        return (index[0] + index.freq) - index[0]
    raise ValueError("con una sola vela y sin freq no se puede saber cuanto dura")


def _times(index: pd.DatetimeIndex) -> pd.DatetimeIndex:
    """Hora de cada valor: la apertura de la primera vela (capital inicial) y el cierre de cada vela."""
    closes = index + _candle(index)
    return closes.insert(0, index[0])


def _with_initial(values: np.ndarray) -> np.ndarray:
    return np.concatenate(([INITIAL_EQUITY], values))


def _check_side(side: str | None) -> None:
    if side is not None and side not in SIDES:
        raise ValueError(f"side invalido: {side!r} (None o {sorted(SIDES)})")


def _of_side(trades: list[dict], side: str | None) -> list[dict]:
    _check_side(side)
    return [t for t in trades if side is None or t["side"] == side]


def _closed(trades: list[dict], side: str | None) -> list[dict]:
    """Los trades del lado pedido, sin los `end` (metricas por operacion)."""
    return [t for t in _of_side(trades, side) if t["reason"] != "end"]


def _identity(trade: dict) -> tuple:
    return (
        str(trade["side"]),
        pd.Timestamp(trade["entry_time"]).value,
        pd.Timestamp(trade["exit_time"]).value,
        float(trade["entry_price"]),
        float(trade["exit_price"]),
        str(trade["reason"]),
    )


# ---------------------------------------------------------------------------
# Equity: CAGR, drawdown, Calmar, Sharpe, tramo plano
# ---------------------------------------------------------------------------


def cagr(equity: pd.Series) -> float:
    """
    Crecimiento anual compuesto, con dias de calendario: de la apertura de la
    primera vela al cierre de la ultima, con años de 365,25 dias. Un equity
    que termina en cero da -1.
    """
    values = _check_equity(equity)
    times = _times(equity.index)
    years = (times[-1] - times[0]) / pd.Timedelta(days=DAYS_PER_YEAR)
    final = values[-1] / INITIAL_EQUITY
    if final == 0.0:
        return -1.0
    return float(final ** (1.0 / years) - 1.0)


def max_drawdown(equity: pd.Series) -> float:
    """Maxima caida desde un pico, mark-to-market por vela (cierre), como fraccion positiva."""
    values = _with_initial(_check_equity(equity))
    peak = np.maximum.accumulate(values)
    return float(np.max(1.0 - values / peak))


def calmar(equity: pd.Series) -> float:
    """
    CAGR / max DD. Sin drawdown: `inf` si el CAGR es positivo y 0.0 si el
    equity no se movio (no gano nada y no arriesgo nada).
    """
    growth = cagr(equity)
    drawdown = max_drawdown(equity)
    if drawdown == 0.0:
        return math.inf if growth > 0 else 0.0
    return growth / drawdown


def sharpe(equity: pd.Series) -> float:
    """
    Media sobre desvio de los retornos diarios del equity (ultimo valor de cada
    dia UTC), sin restar ninguna tasa (A7), anualizado con 365 si hay barra
    todos los dias del tramo y con 252 si no.

    El primer retorno es contra el capital inicial. Despues de un equity en
    cero los retornos valen 0 (no hay nada que rinda). Con menos de dos
    retornos da `nan`; con desvio cero, 0.0 si la media es cero y `+-inf` si no.
    """
    _check_equity(equity)
    index = equity.index
    if index.tz is not None:
        index = index.tz_convert("UTC")
    days = index.normalize()
    daily = equity.groupby(days).last()
    calendar_days = (daily.index[-1] - daily.index[0]).days + 1
    periods = PERIODS_EVERY_DAY if len(daily) == calendar_days else PERIODS_TRADING_DAYS

    values = _with_initial(daily.to_numpy(dtype=np.float64))
    previous, current = values[:-1], values[1:]
    returns = np.divide(current - previous, previous, out=np.zeros_like(current), where=previous > 0)
    if len(returns) < 2:
        return math.nan
    mean = float(returns.mean())
    std = float(returns.std(ddof=1))
    if std == 0.0:
        return 0.0 if mean == 0.0 else math.copysign(math.inf, mean)
    return mean / std * math.sqrt(periods)


def longest_flat_days(equity: pd.Series) -> float:
    """
    Tramo plano mas largo, en dias de calendario: el mayor tiempo entre un
    maximo del equity y el siguiente maximo estrictamente mayor, o el final de
    la corrida si no lo hubo. El capital inicial es el primer maximo.
    """
    values = _with_initial(_check_equity(equity))
    times = _times(equity.index)
    previous_peak = np.maximum.accumulate(values)[:-1]
    new_high = np.concatenate(([True], values[1:] > previous_peak))
    marks = times[new_high].append(times[-1:])
    return float((marks[1:] - marks[:-1]).max() / pd.Timedelta(days=1))


def adverse_drawdown(index, trades: list[dict], cost: CostSpec, exposure: float = 1.0) -> float:
    """
    Drawdown contra el extremo adverso de cada vela (informativo, M2).

    En cada vela en posicion el equity se valua tambien al extremo adverso del
    camino (`adverse`, con el funding acumulado de la vela), con la misma
    cuenta de M2 (`trade_marks` de `position.py`). En la vela de salida se toma el menor entre esa valuacion
    (sin el costo de salida) y el equity ya salido, y en la vela de un `flip`,
    el menor de los dos trades. La caida se mide contra el maximo del equity al
    cierre de las velas ANTERIORES (y el capital inicial): el extremo de una
    vela no se compara con su propio cierre, que puede haber ocurrido despues.
    Siempre con funding. Es mayor o igual que el `max_drawdown` del mismo equity.
    """
    closes = equity_curve(index, trades, cost, exposure)
    close_values = closes.to_numpy(dtype=np.float64)
    labels = closes.index
    low = close_values.copy()
    ruined = np.flatnonzero(close_values <= 0.0)
    end = int(ruined[0]) if ruined.size else len(labels)

    f = float(exposure)
    equity = INITIAL_EQUITY
    for trade in trades:
        start = labels.get_loc(trade["entry_time"])
        stop = labels.get_loc(trade["exit_time"])
        if start >= end:
            break
        marks = trade_marks(trade, trade["path"]["adverse"], equity, cost, exposure)
        after = equity * (1.0 + f * trade_net(trade, cost))
        marks[-1] = min(marks[-1], after)
        low[start : stop + 1] = np.minimum(low[start : stop + 1], marks)
        equity = after

    low = np.maximum(low, 0.0)
    peak_before = np.maximum.accumulate(_with_initial(close_values))[:-1]
    return float(max(0.0, np.max(1.0 - low / peak_before)))


# ---------------------------------------------------------------------------
# Por operacion
# ---------------------------------------------------------------------------


def trade_stats(
    trades: list[dict], cost: CostSpec, *, side: str | None = None, with_funding: bool = True
) -> dict:
    """
    Metricas por operacion, sin los `end`, en total (`side=None`) o de un lado.

    n                 : trades contados.
    expectancy        : media del neto (`trade_net`) a exposicion 1.
    profit_factor     : suma de los netos ganadores sobre la de los perdedores
                        (en valor absoluto); `inf` sin perdedores, `nan` sin
                        ninguno de los dos.
    win_rate          : fraccion con neto > 0.
    payoff            : ganancia media sobre perdida media (en valor absoluto);
                        `inf` sin perdidas, 0.0 sin ganancias, `nan` sin trades.
    max_losing_streak : mas fallos (neto <= 0) seguidos, en el orden de la lista.
    funding_pct       : suma de `funding_pct` de esos trades (fraccion del
                        nocional de entrada de cada uno: positivo si se pago,
                        negativo si se cobro). 0.0 con `with_funding=False`.
    """
    selected = _closed(trades, side)
    nets = np.array([trade_net(t, cost, with_funding=with_funding) for t in selected], dtype=np.float64)
    funding = float(sum(t["funding_pct"] for t in selected)) if with_funding else 0.0
    n = len(nets)
    if n == 0:
        return {
            "n": 0,
            "expectancy": math.nan,
            "profit_factor": math.nan,
            "win_rate": math.nan,
            "payoff": math.nan,
            "max_losing_streak": 0,
            "funding_pct": funding,
        }

    won = nets > 0
    wins, losses = nets[won], -nets[~won]
    gross_win, gross_loss = float(wins.sum()), float(losses.sum())
    if gross_loss > 0:
        profit_factor = gross_win / gross_loss
    else:
        profit_factor = math.inf if gross_win > 0 else math.nan
    mean_win = float(wins.mean()) if wins.size else 0.0
    mean_loss = float(losses.mean()) if losses.size else 0.0
    if mean_loss > 0:
        payoff = mean_win / mean_loss
    else:
        payoff = math.inf if mean_win > 0 else math.nan

    streak = longest = 0
    for is_win in won:
        streak = 0 if is_win else streak + 1
        longest = max(longest, streak)

    return {
        "n": n,
        "expectancy": float(nets.mean()),
        "profit_factor": profit_factor,
        "win_rate": float(won.mean()),
        "payoff": payoff,
        "max_losing_streak": longest,
        "funding_pct": funding,
    }


# ---------------------------------------------------------------------------
# Exceso de timing (seccion 4, B1 del validador)
# ---------------------------------------------------------------------------


def passive_log_returns(opens, closes, funding_by_candle=None) -> tuple[float, float]:
    """
    `(L_comprada, L_vendida)`: tener la serie comprada, o vendida, a 1x y
    re-basada en cada vela base.

        L_comprada = suma por vela de log(close_t / base_t - phi_t)
        L_vendida  = suma por vela de log(max(2 - close_t / base_t + phi_t, 0,1))

    `base_t` es el cierre de la vela anterior (en la primera, su apertura) y
    `phi_t = funding_by_candle_t x apertura_t / base_t`, con
    `funding_by_candle` la suma de las tasas de los eventos de cada vela (cero
    sin funding). El piso 0,1 es el stop de liquidacion del corto.

    `funding_by_candle` se arma con `funding_by_candle` de `position.py`, la
    misma regla con la que los trades cobran cada evento: si no, la estrategia
    y su pasiva cobran el funding en velas distintas. `timing_excess` la arma
    asi por dentro; esta funcion queda publica para el reporte.

    Si un termino de `L_comprada` no es positivo el logaritmo no existe (haria
    falta una caida de casi 100% dentro de una vela con funding positivo): es
    `ValueError`, no se recorta.
    """
    open_ = np.asarray(opens, dtype=np.float64)
    close = np.asarray(closes, dtype=np.float64)
    if open_.ndim != 1 or len(open_) == 0 or len(open_) != len(close):
        raise ValueError(
            f"opens y closes tienen que tener el mismo largo, no vacio ({len(open_)}, {len(close)})"
        )
    if (
        not (np.isfinite(open_).all() and np.isfinite(close).all())
        or (open_ <= 0).any()
        or (close <= 0).any()
    ):
        raise ValueError("los precios tienen que ser finitos y positivos")
    base = np.concatenate((open_[:1], close[:-1]))
    ratio = close / base
    if funding_by_candle is None:
        phi = np.zeros_like(ratio)
    else:
        rates = np.asarray(funding_by_candle, dtype=np.float64)
        if rates.shape != ratio.shape:
            raise ValueError(f"funding_by_candle tiene {rates.shape} valores para {ratio.shape} velas")
        if not np.isfinite(rates).all():
            raise ValueError("funding_by_candle tiene valores no finitos")
        phi = rates * open_ / base

    bought = ratio - phi
    if (bought <= 0).any():
        first = int(np.flatnonzero(bought <= 0)[0])
        raise ValueError(f"L_comprada no existe: close/base - phi = {bought[first]!r} en la vela {first}")
    sold = np.maximum(2.0 - ratio + phi, PASSIVE_SHORT_FLOOR)
    return float(np.log(bought).sum()), float(np.log(sold).sum())


def side_fractions(index, trades: list[dict]) -> tuple[float, float]:
    """
    `(f_largo, f_corto)`: velas en posicion de cada lado sobre las velas de la
    ventana (`index`). Una vela esta en posicion si la posicion sigue abierta a
    su cierre: todas las filas del camino menos la ultima, y con `end` todas.
    Incluye los `end`.
    """
    index = pd.Index(index)
    if len(index) == 0:
        raise ValueError("la ventana no tiene velas")
    held = dict.fromkeys(SIDES, 0)
    for trade in trades:
        labels = trade["path"].index
        if (index.get_indexer(labels) < 0).any():
            raise ValueError(f"el trade que entra en {trade['entry_time']} tiene velas fuera de la ventana")
        held[trade["side"]] += len(labels) if trade["reason"] == "end" else len(labels) - 1
    return held["long"] / len(index), held["short"] / len(index)


def timing_excess(
    index,
    trades: list[dict],
    cost: CostSpec,
    opens,
    closes,
    events: pd.Series | None,
    *,
    side: str | None = None,
    with_funding: bool = True,
) -> float:
    """
    Exceso de timing (seccion 4):

        L_regla - f_largo x L_comprada - f_corto x L_vendida

    `L_regla` es el retorno logaritmico neto de la regla a exposicion 1, con
    costos y (salvo `with_funding=False`) funding: la suma de `log(1 + neto)`
    de sus trades, `end` incluidos. Por lado: `L_largo - f_largo x L_comprada`
    o `L_corto - f_corto x L_vendida`; los dos suman el total.

    La pasiva se arma aca adentro (B2 y mejora d del paso 9e), para que no
    pueda quedar con otro funding que la regla:

        passive_log_returns(opens, closes, funding_by_candle(events, index, end))

    con `opens` y `closes` las de las velas de `index` (la ventana) y `end` el
    cierre de la ultima vela de la ventana: su etiqueta mas la duracion de la
    vela base (`_candle`, la menor distancia entre etiquetas). `events` son los
    eventos de funding de la corrida (una `Series` vacia con `DatetimeIndex` si
    la serie no tiene funding, como el oro). Con `with_funding=False` la pasiva
    va sin funding y `events` no se lee.

    Si la corrida termino con el equity en cero (en `equity_curve` a
    exposicion 1, con el mismo `with_funding`), devuelve `-inf`, para el total
    y para cada lado.
    """
    _check_side(side)
    index = pd.DatetimeIndex(index)
    if len(index) == 0:
        raise ValueError("la ventana no tiene velas")
    if not (len(opens) == len(closes) == len(index)):
        raise ValueError(
            f"opens ({len(opens)}) y closes ({len(closes)}) tienen que tener una vela por etiqueta "
            f"de la ventana ({len(index)})"
        )
    if with_funding:
        if events is None:
            raise ValueError("con with_funding=True hacen falta los eventos (una Series vacia si no hay)")
        by_candle = funding_by_candle(events, index, index[-1] + _candle(index))
    else:
        by_candle = None
    passive = passive_log_returns(opens, closes, by_candle)
    passive_by_side = dict(zip(("long", "short"), passive, strict=True))
    fractions = dict(zip(("long", "short"), side_fractions(index, trades), strict=True))
    equity = equity_curve(index, trades, cost, 1.0, with_funding=with_funding)
    if equity.iloc[-1] <= 0.0:
        return -math.inf

    excess = 0.0
    for name in SIDES if side is None else (side,):
        rule = sum(
            math.log1p(trade_net(t, cost, with_funding=with_funding)) for t in trades if t["side"] == name
        )
        excess += rule - fractions[name] * passive_by_side[name]
    return excess


# ---------------------------------------------------------------------------
# Perfil del trade
# ---------------------------------------------------------------------------


def trade_profile(trades: list[dict], candle_hours: float, *, side: str | None = None) -> dict:
    """
    Perfil del trade (seccion 4), sin los `end`, en total o de un lado. Solo
    precio: sin comision ni funding.

    Duracion: del fill de entrada (apertura de su vela) al de salida
    (`exit_fill_time` de `position.py`: apertura de la vela con `signal` y
    `flip`; cierre de la vela con `sl`, `tp` y `liq`), en horas, y en velas
    base como horas / `candle_hours`. Mediana y p90 (percentil con
    interpolacion lineal).

    Excursiones, como fraccion del precio de entrada y en valor positivo: en
    contra (`mae`), la peor del extremo `adverse` del camino; a favor (`mfe`),
    la mejor del extremo `favorable`. Mediana y maximo de cada una.

    Sin trades, todo `nan`.
    """
    if not (math.isfinite(candle_hours) and candle_hours > 0):
        raise ValueError(f"candle_hours invalido: {candle_hours!r}")
    selected = _closed(trades, side)
    candle = pd.Timedelta(hours=candle_hours)
    hours, mae, mfe = [], [], []
    for trade in selected:
        hours.append((exit_fill_time(trade, candle) - trade["entry_time"]) / pd.Timedelta(hours=1))
        s = SIDES[trade["side"]].sign
        entry = trade["entry_price"]
        path = trade["path"]
        mae.append(float(np.max(-s * (path["adverse"].to_numpy(dtype=np.float64) / entry - 1.0))))
        mfe.append(float(np.max(s * (path["favorable"].to_numpy(dtype=np.float64) / entry - 1.0))))

    keys = (
        "bars_median",
        "bars_p90",
        "hours_median",
        "hours_p90",
        "mae_median",
        "mae_max",
        "mfe_median",
        "mfe_max",
    )
    if not selected:
        return dict.fromkeys(keys, math.nan)
    hours_arr = np.asarray(hours, dtype=np.float64)
    bars_arr = hours_arr / candle_hours
    return {
        "bars_median": float(np.median(bars_arr)),
        "bars_p90": float(np.percentile(bars_arr, 90)),
        "hours_median": float(np.median(hours_arr)),
        "hours_p90": float(np.percentile(hours_arr, 90)),
        "mae_median": float(np.median(mae)),
        "mae_max": float(np.max(mae)),
        "mfe_median": float(np.median(mfe)),
        "mfe_max": float(np.max(mfe)),
    }


# ---------------------------------------------------------------------------
# Identidad de una lista de trades (ejes inertes, seccion 5)
# ---------------------------------------------------------------------------


def trades_hash(trades: list[dict]) -> str:
    """
    sha256 de `(side, entry_time, exit_time, entry_price, exit_price, reason)`
    de cada trade, en el orden de la lista. Las horas entran como instante
    (nanosegundos desde la epoca) y los precios con `repr` de `float`, que es
    exacto e ida y vuelta.
    """
    lines = []
    for trade in trades:
        side, entry_ns, exit_ns, entry_price, exit_price, reason = _identity(trade)
        lines.append(f"{side}|{entry_ns}|{exit_ns}|{entry_price!r}|{exit_price!r}|{reason}")
    return hashlib.sha256("\n".join(lines).encode("utf-8")).hexdigest()


def shared_trades_fraction(trades_a: list[dict], trades_b: list[dict]) -> float:
    """
    Trades en comun sobre trades de cualquiera de las dos listas (la identidad
    de `trades_hash`). Dos listas vacias son iguales: 1.0.
    """
    a = {_identity(t) for t in trades_a}
    b = {_identity(t) for t in trades_b}
    union = a | b
    if not union:
        return 1.0
    return len(a & b) / len(union)


# ---------------------------------------------------------------------------
# CAGR al DD objetivo y costo de ruptura
# ---------------------------------------------------------------------------


def cagr_at_target_dd(
    index, trades: list[dict], cost: CostSpec, target_dd: float, *, with_funding: bool = True
) -> dict:
    """
    Exposicion en (0, 1] cuyo max DD iguala `target_dd` (tolerancia 0,1 punto),
    con `equity_curve` sobre los mismos trades: las señales no se recalculan.

    Si hay mas de una solucion, la menor: se recorre la exposicion en
    `TARGET_DD_SCAN_STEPS` tramos iguales hasta el primero cuyo extremo llega
    al objetivo, y se biseca dentro de ese tramo. Una solucion que sube y baja
    dentro de un mismo tramo no se ve.

    Si con exposicion 1 no se llega, se reportan el DD real y el CAGR a 1x, con
    `reached=False`. Claves: exposure, cagr, max_dd, reached.
    """
    if not (math.isfinite(target_dd) and 0.0 < target_dd < 1.0):
        raise ValueError(f"target_dd={target_dd!r} fuera de (0, 1)")

    def measure(exposure: float) -> tuple[float, pd.Series]:
        equity = equity_curve(index, trades, cost, exposure, with_funding=with_funding)
        return max_drawdown(equity), equity

    def result(exposure: float, drawdown: float, equity: pd.Series, reached: bool) -> dict:
        return {"exposure": exposure, "cagr": cagr(equity), "max_dd": drawdown, "reached": reached}

    low = 0.0  # max DD(0) = 0: sin exposicion no hay caida
    high = None
    for step in range(1, TARGET_DD_SCAN_STEPS + 1):
        exposure = step / TARGET_DD_SCAN_STEPS
        drawdown, equity = measure(exposure)
        if drawdown >= target_dd:
            high = exposure
            break
        low = exposure

    if high is None:  # con exposicion 1 no llega
        return result(1.0, drawdown, equity, target_dd - drawdown <= TARGET_DD_TOLERANCE)

    for _ in range(_BISECTION_ITERATIONS):
        middle = (low + high) / 2.0
        drawdown, equity = measure(middle)
        if abs(drawdown - target_dd) <= TARGET_DD_TOLERANCE:
            return result(middle, drawdown, equity, True)
        if drawdown >= target_dd:
            high = middle
        else:
            low = middle
    drawdown, equity = measure(high)
    return result(high, drawdown, equity, abs(drawdown - target_dd) <= TARGET_DD_TOLERANCE)


def breakeven_cost(trades: list[dict], *, log: bool = False, with_funding: bool = True) -> float:
    """
    Costo por lado que anula la expectativa de los trades (sin los `end`).

    Con `G = 1 + gross_pct - funding_pct` y `X = exit_price / entry_price`, el
    neto es `(1 - c) x G - c x (1 - c) x X - 1` (el `trade_net` de 2.1), y la
    media se anula en las raices de

        m(X) c^2 - (m(G) + m(X)) c + m(G) - 1 = 0        (m = media)

    Se devuelve la menor, que es real siempre (el discriminante es
    `(m(G) - m(X))^2 + 4 m(X) > 0`) y negativa si la expectativa sin costo ya
    es negativa. Se calcula como `2 (m(G) - 1) / (m(G) + m(X) + sqrt(disc))`,
    que es la misma raiz sin la resta que pierde precision.

    Con `log=True`, el costo que anula la media de `log(1 + neto)`, por
    biseccion. Esa media es estrictamente decreciente en `c` mientras todos los
    netos sean mayores que -1, asi que la raiz es unica en ese tramo.

    Sin trades, `nan`.
    """
    selected = _closed(trades, None)
    if not selected:
        return math.nan
    x = np.array([t["exit_price"] / t["entry_price"] for t in selected], dtype=np.float64)
    funding = np.array([t["funding_pct"] if with_funding else 0.0 for t in selected], dtype=np.float64)
    g = 1.0 + np.array([t["gross_pct"] for t in selected], dtype=np.float64) - funding

    if not log:
        mg, mx = float(g.mean()), float(x.mean())
        disc = (mg - mx) ** 2 + 4.0 * mx
        return 2.0 * (mg - 1.0) / (mg + mx + math.sqrt(disc))

    # 1 + neto = (1 - c) x (G - c X): positivo para c < min(1, G / X).
    upper = float(min(1.0, np.min(g / x)))

    def mean_log(c: float) -> float:
        growth = (1.0 - c) * (g - c * x)
        if (growth <= 0).any():
            return -math.inf
        return float(np.log(growth).mean())

    low = upper - 1.0
    while mean_log(low) <= 0.0:
        low = upper - 2.0 * (upper - low)
    high = upper
    for _ in range(_BISECTION_ITERATIONS):
        middle = (low + high) / 2.0
        if middle in (low, high):
            break
        if mean_log(middle) > 0.0:
            low = middle
        else:
            high = middle
    return (low + high) / 2.0


# ---------------------------------------------------------------------------
# Deflated Sharpe (informativa)
# ---------------------------------------------------------------------------


def deflated_sharpe(sharpe: float, n_trials: int, n_obs: int, skew: float, kurtosis: float) -> float:
    """
    Deflated Sharpe Ratio de Bailey y Lopez de Prado: la probabilidad de que el
    Sharpe verdadero supere el maximo que se esperaria por azar entre
    `n_trials` intentos sin edge. Es informativa: no decide ningun criterio.

    Convenciones:
    - `sharpe` es POR OBSERVACION, no anualizado: quien llama divide el
      anualizado por la raiz de 365 o de 252.
    - `kurtosis` es la total (3 en la normal), no el exceso. `skew` es la
      asimetria. Ambos, de los retornos por observacion.
    - La varianza del Sharpe entre intentos es la de la hipotesis nula,
      `1 / (n_obs - 1)`. El Sharpe de referencia es `sqrt(V) x E[max]`, con
      `E[max] = (1 - g) Phi^-1(1 - 1/N) + g Phi^-1(1 - 1/(N e))` y `g` la
      constante de Euler. Con `n_trials == 1` el de referencia es 0 y da el
      Probabilistic Sharpe contra 0.

    `ValueError` si `n_trials < 1`, `n_obs < 2` o el denominador
    `1 - skew x sharpe + (kurtosis - 1) / 4 x sharpe^2` no es positivo.
    """
    if n_trials < 1 or n_obs < 2:
        raise ValueError(f"n_trials={n_trials!r} debe ser >= 1 y n_obs={n_obs!r} >= 2")
    z = NormalDist()
    if n_trials == 1:
        benchmark = 0.0
    else:
        expected_max = (1.0 - _EULER_GAMMA) * z.inv_cdf(1.0 - 1.0 / n_trials) + _EULER_GAMMA * z.inv_cdf(
            1.0 - 1.0 / (n_trials * math.e)
        )
        benchmark = math.sqrt(1.0 / (n_obs - 1)) * expected_max
    denominator = 1.0 - skew * sharpe + (kurtosis - 1.0) / 4.0 * sharpe**2
    if not denominator > 0.0:
        raise ValueError("el denominador del Deflated Sharpe no es positivo")
    return z.cdf((sharpe - benchmark) * math.sqrt(n_obs - 1) / math.sqrt(denominator))
