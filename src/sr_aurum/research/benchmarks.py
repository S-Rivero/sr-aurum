"""
Benchmarks del research exploratorio (`docs/research/EXPLORATORIO_DISENO.md`,
seccion 4 y bloque `research/benchmarks.py (9c)` de 2.1): la cartera 50/50
trimestral, la equiponderada, comprar y mantener, el efectivo en letras del
Tesoro y el deflactor.

ALCANCE
-------
Funciones puras sobre series que llegan como argumento. No cargan nada, no
deciden nada y no son un motor: reciben cierres y devuelven un equity con
capital inicial 1, en la misma convencion de costos que `backtest/position.py`
(el `(1 - c)` de entrada y el `c x (1 - c)` de salida de `trade_net`).

FLOAT, DECLARADO
----------------
Todo es `float`: son fracciones de un equity normalizado a 1.0, sin dinero ni
ledger (misma excepcion a la invariante 2 que `position.py`; no se hereda a la
Fase 3). Las series con enteros escalados (las de las velas y las externas
vienen asi) las convierte quien llama, antes de entrar aca.

SIN LOOK-AHEAD, Y DONDE VIVE LA DEMORA DEL ORO
----------------------------------------------
Una serie entra indexada por **cuando se puede usar**, y este modulo no la
corre ni un dia: el arrastre hacia adelante nunca trae un dato a una fecha
anterior a la de su indice.

- BTC va con la etiqueta D de su vela diaria.
- El oro (y toda serie externa) va indexado por disponibilidad: el dato
  fechado `d` figura en `d + publication_lag_days` (1 dia para los cierres de
  mercado). Por eso, en la fila D de la cartera 50/50, el oro es el cierre
  fechado D-1 y el BTC el de D: el oro va un dia detras, declarado (seccion 4).
  Si se pasara el oro indexado por su fecha de la fuente, la demora se
  perderia sin aviso: el que llama es el responsable de pasarlo por
  disponibilidad.
- El fin de semana el oro no cotiza: `align_daily` arrastra el ultimo valor
  disponible el sabado y el domingo, de modo que la cartera no gana ni pierde
  nada por el oro esos dias.

CONVENCIONES DE LA CARTERA REBALANCEADA
---------------------------------------
- Se rebalancea en la primera fila (el inicio, que compra desde caja) y en la
  primera fila de cada trimestre calendario (`ene-mar`, `abr-jun`, ...): el
  "primer cierre del trimestre".
- El costo es `c = cost.per_side` por el valor que cambia de manos:
  `c x sum(|valor_objetivo_i - valor_actual_i|)`, con el valor objetivo medido
  sobre el equity antes del costo. En el inicio rota todo el capital, de modo
  que la primera fila vale `1 - c`, igual que la entrada de `trade_net`.
- La cartera no se liquida al final: solo paga lo que rota (seccion 4). Si el
  benchmark hubiera de pagar la salida, es un cambio de una linea; no lo hace.
"""

from __future__ import annotations

import math

import numpy as np
import pandas as pd

from sr_aurum.backtest.position import CostSpec

__all__ = [
    "align_daily",
    "buy_and_hold",
    "compound_discount_rate",
    "deflate",
    "rebalanced_portfolio",
]

# Con c < 0,5 y una rotacion maxima de 2 veces el equity, el equity no cruza cero.
_MAX_COST = 0.5
_WEIGHT_TOL = 1e-9


def _as_float_series(series: pd.Series, what: str) -> pd.Series:
    """Misma serie como float64 (las enteras nullable pasan a NaN) y con el indice validado."""
    _check_index(series.index, what)
    return series.astype("float64")


def _check_index(index: pd.Index, what: str) -> None:
    if not isinstance(index, pd.DatetimeIndex):
        raise ValueError(f"{what}: el indice tiene que ser de fechas, no {type(index).__name__}")
    if not index.is_unique:
        raise ValueError(f"{what}: el indice tiene fechas repetidas")
    if not index.is_monotonic_increasing:
        raise ValueError(f"{what}: el indice tiene que ser creciente")


def _check_cost(cost: CostSpec) -> float:
    c = cost.per_side
    if not (0.0 <= c < _MAX_COST):
        raise ValueError(f"costo por lado {c!r} fuera de [0, {_MAX_COST})")
    return c


# ---------------------------------------------------------------------------
# Alineacion
# ---------------------------------------------------------------------------


def align_daily(series: dict[str, pd.Series]) -> pd.DataFrame:
    """
    Una columna por serie sobre la union de todas sus fechas, con arrastre hacia
    adelante: en cada fecha, el ultimo valor que la serie ya tenia.

    Nada hacia atras: antes del primer dato de una serie la celda es NaN (no hay
    valor), nunca el primer dato traido hacia el pasado. Cada serie tiene que
    venir indexada por cuando se puede usar (ver el docstring del modulo).
    """
    if not series:
        raise ValueError("align_daily: no hay series")
    columns = {name: _as_float_series(s, f"serie {name!r}") for name, s in series.items()}
    frame = pd.concat(columns, axis=1, sort=True)
    return frame.ffill()


# ---------------------------------------------------------------------------
# Cartera rebalanceada
# ---------------------------------------------------------------------------


def _check_weights(weights: dict[str, float], columns: pd.Index) -> None:
    missing = [name for name in weights if name not in columns]
    if missing:
        raise ValueError(f"pesos para series que no estan en los cierres: {missing}")
    if any((not math.isfinite(w)) or w < 0.0 for w in weights.values()):
        raise ValueError(f"los pesos tienen que ser finitos y no negativos: {weights}")
    if abs(sum(weights.values()) - 1.0) > _WEIGHT_TOL:
        raise ValueError(f"los pesos tienen que sumar 1, suman {sum(weights.values())!r}")


def rebalanced_portfolio(closes: pd.DataFrame, weights: dict[str, float] | None, cost: CostSpec) -> pd.Series:
    """
    Equity (capital inicial 1) de una cartera rebalanceada cada trimestre.

    closes  : cierres, una columna por serie, de `align_daily`. NaN solo antes
              del primer dato de cada columna.
    weights : peso por columna (no negativos, suman 1); las columnas que no
              figuran no se usan. `None` = equiponderada entre las columnas que
              ya tienen dato en la fecha del rebalanceo: una serie que todavia
              no empezo no entra, y entra en el primer rebalanceo posterior a su
              primer dato. Con pesos explicitos, todas las series con peso
              tienen que tener dato desde la primera fila.
    cost    : `cost.per_side` sobre el valor que rota en cada rebalanceo.

    El equity de cada fila es al cierre. Entre rebalanceos cada posicion sigue
    su serie (no hay rebalanceo diario).
    """
    c = _check_cost(cost)
    _check_index(closes.index, "cierres")
    if closes.empty:
        raise ValueError("cierres vacios")
    if weights is None:
        names = list(closes.columns)
        fixed = None
    else:
        _check_weights(weights, closes.columns)
        names = list(weights)
        fixed = np.array([weights[name] for name in names], dtype=np.float64)
    prices = closes[names].astype("float64").to_numpy()
    exists = ~np.isnan(prices)
    for j, name in enumerate(names):
        first = int(np.argmax(exists[:, j])) if exists[:, j].any() else None
        if first is None:
            if fixed is not None:
                raise ValueError(f"la serie {name!r} no tiene ningun dato")
            continue
        if not exists[first:, j].all():
            raise ValueError(f"la serie {name!r} tiene huecos despues de su primer dato")
        if (prices[first:, j] <= 0.0).any() or not np.isfinite(prices[first:, j]).all():
            raise ValueError(f"la serie {name!r} tiene cierres no positivos o infinitos")
        if fixed is not None and first > 0 and fixed[j] > 0.0:
            raise ValueError(f"la serie {name!r} con peso no tiene dato en la primera fila")
    if not exists[0].any():
        raise ValueError("ninguna serie tiene dato en la primera fila")

    index = closes.index
    quarter = index.year.to_numpy() * 4 + (index.month.to_numpy() - 1) // 3
    held = np.zeros(len(names))  # valor de cada posicion, en unidades de equity
    in_book = np.zeros(len(names), dtype=bool)
    value = 1.0
    out = np.empty(len(index), dtype=np.float64)
    for i in range(len(index)):
        if i > 0:
            held[in_book] *= prices[i, in_book] / prices[i - 1, in_book]
            value = float(held.sum())
        if i == 0 or quarter[i] != quarter[i - 1]:
            if fixed is not None:
                target = fixed
            else:
                target = exists[i].astype(np.float64) / exists[i].sum()
            value -= c * float(np.abs(target * value - held).sum())
            held = target * value
            in_book = target > 0.0
        out[i] = value
    return pd.Series(out, index=index, name="equity", dtype=np.float64)


# ---------------------------------------------------------------------------
# Comprar y mantener
# ---------------------------------------------------------------------------


def buy_and_hold(open_first: float, closes: pd.Series, cost: CostSpec) -> pd.Series:
    """
    Equity (capital inicial 1) de comprar en `open_first` (la primera apertura
    evaluable) y mantener hasta el ultimo cierre, con un costo por lado.

    Misma convencion que `equity_curve` con un trade `end`: cada fila vale
    `(1 - c) x close / open_first`, neta de la entrada, y la ultima, ademas, de
    la salida sobre el nocional de salida: `(1 - c)^2 x close / open_first`.
    """
    c = _check_cost(cost)
    if not (math.isfinite(open_first) and open_first > 0.0):
        raise ValueError(f"apertura inicial {open_first!r} no es un precio positivo")
    closes = _as_float_series(closes, "cierres")
    if closes.empty:
        raise ValueError("cierres vacios")
    if not (np.isfinite(closes.to_numpy()).all() and (closes.to_numpy() > 0.0).all()):
        raise ValueError("los cierres tienen que ser positivos y finitos")
    equity = (1.0 - c) * closes.to_numpy() / open_first
    equity[-1] *= 1.0 - c
    return pd.Series(equity, index=closes.index, name="equity", dtype=np.float64)


# ---------------------------------------------------------------------------
# Efectivo
# ---------------------------------------------------------------------------


def compound_discount_rate(rate_pct: pd.Series) -> pd.Series:
    """
    Equity (capital inicial 1) de tener el capital en letras del Tesoro: el
    benchmark de efectivo, con la serie `DTB3` de FRED.

    rate_pct : tasa anual en puntos porcentuales (4,5 es 4,5%), una por fecha,
               indexada por disponibilidad como el resto de las series externas.

    Convencion (act/360): el tramo entre dos filas consecutivas rinde
    `tasa / 100 x dias_corridos / 360`, con los dias de calendario entre las dos
    fechas (de viernes a lunes son 3). Rige la tasa de la fila anterior: la de
    la fila `i` recien se conoce en `i`, asi que rinde el tramo siguiente y no
    el que termina en ella (sin look-ahead). Se compone:
    `equity_i = equity_{i-1} x (1 + tramo)`. La primera fila vale 1 y el indice
    es el de la entrada.

    DTB3 es una tasa de descuento bancario, no un rendimiento: aca se usa como
    si fuera un rendimiento simple, sin convertirla. Eso subestima un poco lo que
    rinde la letra (la tasa de descuento es menor que el rendimiento equivalente);
    el sesgo va contra el benchmark de efectivo y se declara.
    """
    rate = _as_float_series(rate_pct, "tasa")
    if rate.empty:
        raise ValueError("tasa vacia")
    if not np.isfinite(rate.to_numpy()).all():
        raise ValueError("la tasa tiene valores no finitos")
    days = np.diff(rate.index.values) / np.timedelta64(1, "D")
    growth = 1.0 + rate.to_numpy()[:-1] / 100.0 * days / 360.0
    equity = np.concatenate(([1.0], np.cumprod(growth)))
    return pd.Series(equity, index=rate.index, name="equity", dtype=np.float64)


# ---------------------------------------------------------------------------
# Retorno real
# ---------------------------------------------------------------------------


def deflate(equity: pd.Series, cpi: pd.Series) -> pd.Series:
    """
    Equity en terminos reales: `equity_t x IPC_0 / IPC_t`, con el IPC de la
    primera fila como base (el equity real arranca igual que el nominal).

    cpi : nivel del IPC indexado por disponibilidad (el mensual figura recien
          45 dias despues de su fecha). En cada fecha se usa el ultimo valor ya
          publicado, nunca uno futuro: entre publicaciones el nivel de precios
          queda quieto y la inflacion se reconoce con retraso. Llega revisado
          (FRED da la ultima revision, no la que se conocia entonces): se declara.
    """
    equity = _as_float_series(equity, "equity")
    cpi = _as_float_series(cpi, "IPC")
    if equity.empty:
        raise ValueError("equity vacio")
    if cpi.isna().any() or not (cpi > 0.0).all():
        raise ValueError("el IPC tiene que ser positivo y sin huecos")
    level = cpi.reindex(equity.index, method="ffill")
    if level.isna().any():
        raise ValueError(
            f"el IPC no tiene ningun valor publicado al {equity.index[0]}: no hay con que deflactar"
        )
    real = equity * (float(level.iloc[0]) / level)
    real.name = "equity_real"
    return real
