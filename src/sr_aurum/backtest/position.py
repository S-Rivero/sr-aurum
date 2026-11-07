"""
Aritmetica pura de una posicion: costos, lados, funding, neto de un trade y
equity por vela.

ALCANCE
-------
Esto es el contrato entre frentes del research exploratorio
(`docs/research/EXPLORATORIO_DISENO.md`, seccion 2.1), escrito como codigo.
Lo importan el loop de `simple.py` (para su propio equity) y las metricas.
No tiene loop de senales, no decide nada y NO es otro motor (invariante 6):
recibe trades ya corridos y los convierte en numeros.

FLOAT, DECLARADO
----------------
Todo es `float` porque aca no hay dinero ni ledger: son fracciones de un
equity normalizado a 1.0. Vale tambien para el funding, que la Fase 4 aplica
con `Decimal`. Esta excepcion a la invariante 2 NO se hereda a la Fase 3: el
ledger nace en `Decimal` y no reusa esta aritmetica.

LADOS COMO CATALOGO (M7)
------------------------
Un `Side` lleva su signo `s` y que columna de la vela es su extremo adverso y
cual el favorable. Toda la aritmetica se escribe una sola vez sobre esos
campos: ninguna funcion de este modulo pregunta por el nombre del lado.

UNIDADES
--------
- Precios: los de la vela, sin costo.
- `gross_pct`, `funding_pct` y `trade_net`: fracciones (0.05 es 5%) del
  nocional de entrada, a exposicion 1.
- `F` (funding acumulado): suma de `tasa x apertura / fill` de los eventos
  cobrados, sin signo de lado (tasa positiva suma). El lado lo pone `s`.
- `c` = `CostSpec.per_side`: fraccion del nocional que se paga en cada lado.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
import pandas as pd

__all__ = [
    "LONG",
    "MAX_EXPOSURE",
    "REASONS",
    "SHORT",
    "SIDES",
    "CostSpec",
    "ExitReason",
    "Side",
    "equity_curve",
    "exit_fill_time",
    "funding_by_candle",
    "funding_events_in",
    "funding_path",
    "trade_marks",
    "trade_net",
    "validate_trade",
]


@dataclass(frozen=True, slots=True)
class CostSpec:
    """Costo por lado: fee mas slippage, como fracciones del nocional."""

    fee_pct: float
    slippage_pct: float

    @property
    def per_side(self) -> float:
        """La `c` de M2: lo que se paga sobre el nocional de cada lado."""
        return self.fee_pct + self.slippage_pct


@dataclass(frozen=True, slots=True)
class Side:
    """
    Un lado de la posicion.

    sign      : +1 comprado, -1 vendido (la `s` de M2).
    adverse   : columna de la vela con el extremo en contra.
    favorable : columna de la vela con el extremo a favor.
    liq_pct   : stop implicito de liquidacion a 1x (fraccion contra el fill), o None.
    """

    name: str
    sign: int
    adverse: str
    favorable: str
    liq_pct: float | None


LONG = Side("long", +1, "low", "high", None)
SHORT = Side("short", -1, "high", "low", 0.9)
SIDES = {"long": LONG, "short": SHORT}
MAX_EXPOSURE = 1.0


@dataclass(frozen=True, slots=True)
class ExitReason:
    """
    Un motivo de salida (seccion 2.1). Unica fuente de las dos preguntas que
    dependen del motivo: el loop, las metricas y los helpers de tests la leen
    de aca, sin tablas propias.

    fills_at_open    : True si el fill de salida ocurre en la apertura de la vela
                       (`signal`, `flip`): la hora del fill es su etiqueta. Si
                       no (`sl`, `tp` y `liq` dentro de la vela; `end` a su
                       cierre), la hora del fill es el cierre de la vela.
    last_row_extreme : columnas del camino (`adverse`, `favorable`) que en la
                       ultima fila llevan el extremo de la vela. Las demas
                       llevan `exit_price`: el fill ocurre adentro de la vela y
                       no se sabe que paso despues.
    """

    name: str
    fills_at_open: bool
    last_row_extreme: frozenset[str]


# Catalogo de motivos de salida. Un motivo nuevo se suma aca, con sus dos
# propiedades, y en ningun otro lado.
REASONS = {
    "signal": ExitReason("signal", True, frozenset()),
    "flip": ExitReason("flip", True, frozenset()),
    "sl": ExitReason("sl", False, frozenset()),
    "tp": ExitReason("tp", False, frozenset({"adverse"})),
    "liq": ExitReason("liq", False, frozenset()),
    "end": ExitReason("end", False, frozenset({"adverse", "favorable"})),
}


def exit_fill_time(trade: dict, candle: pd.Timedelta) -> pd.Timestamp:
    """
    Hora del fill de salida (seccion 2.1): la etiqueta de la vela de salida si
    el motivo llena en la apertura; si no, su cierre (`exit_time + candle`).

    Lee solo `exit_time` y `reason` del trade. `candle` es la duracion de la
    vela base. Un motivo que no esta en `REASONS` es `KeyError`: nunca un
    default.
    """
    reason = REASONS[trade["reason"]]
    return trade["exit_time"] if reason.fills_at_open else trade["exit_time"] + candle


# Contrato del trade (seccion 2.1). Privados: el contrato publico es la tabla.
_TRADE_FIELDS = frozenset(
    {
        "side",
        "entry_time",
        "exit_time",
        "entry_price",
        "exit_price",
        "gross_pct",
        "funding_pct",
        "reason",
        "path",
    }
)
_PATH_COLUMNS = frozenset({"close", "adverse", "favorable", "funding"})
# Para los chequeos de extremos: el adverso queda del lado contrario a `s`.
_EXTREME_DIRECTION = {"adverse": -1, "favorable": +1}
# Igualdad de valores derivados (gross_pct, funding_pct) que el motor calcula en float.
_REL_TOL = 1e-9
_ABS_TOL = 1e-12


# ---------------------------------------------------------------------------
# Funding (M8)
# ---------------------------------------------------------------------------


def _check_labels(labels: pd.DatetimeIndex, what: str) -> pd.DatetimeIndex:
    labels = pd.DatetimeIndex(labels)
    if len(labels) == 0:
        raise ValueError(f"{what} no tiene velas")
    if not (labels.is_unique and labels.is_monotonic_increasing):
        raise ValueError(f"las etiquetas {what} tienen que ser crecientes y sin repetir")
    return labels


def funding_events_in(events: pd.Series, start: pd.Timestamp, end: pd.Timestamp) -> pd.Series:
    """
    Los eventos de funding con `start <= t < end`: el intervalo semiabierto de
    la ventana de funding, escrito una sola vez (P1 del paso 9f).

    events : tasas (fraccion, positiva = paga el largo) indexadas por su
             timestamp real. Vacia (con `DatetimeIndex`) si no hay funding.
    start  : primera hora que cuenta, incluida.
    end    : hora hasta la que se cuenta, excluida.

    Devuelve la sub-serie de `events` con esos eventos, en su orden y con sus
    timestamps. `ValueError` si el indice no es un `DatetimeIndex` o si alguna
    tasa de adentro no es finita (las de afuera no se miran). Una tasa 0 es
    un evento como cualquier otro.

    La usan `funding_by_candle` (que eventos se reparten en las velas) y
    `funding_path` (los de la tenencia de un trade). El runner la usa para
    contar los eventos aplicados de la ventana (`len`) y para medir el hueco
    de 8 h 5 min entre eventos (sobre `.index`, con los bordes de la
    ventana), con la misma regla que los cobra.
    """
    if not isinstance(events.index, pd.DatetimeIndex):
        raise ValueError("los eventos de funding necesitan un DatetimeIndex")
    times = events.index
    inside = events[np.asarray((times >= start) & (times < end), dtype=bool)]
    if not np.isfinite(inside.to_numpy(dtype=np.float64)).all():
        raise ValueError("hay tasas de funding no finitas dentro del tramo")
    return inside


def funding_by_candle(events: pd.Series, labels: pd.DatetimeIndex, end: pd.Timestamp) -> np.ndarray:
    """
    Suma de las tasas de funding que caen en cada vela: la regla unica de en
    que vela cae un evento (seccion 2.1, B2 del paso 9e).

    events : tasas (fraccion, positiva = paga el largo) indexadas por su
             timestamp real. Vacia (con `DatetimeIndex`) si no hay funding.
    labels : etiquetas (hora de apertura) de las velas, crecientes.
    end    : hora hasta la que se cuenta, excluida: el cierre de la ultima
             vela, o la hora del fill de salida.

    Cuenta cada evento con `labels[0] <= t < end` (`funding_events_in`) y lo
    pone en la ultima vela cuya etiqueta es menor o igual a `t`. Devuelve un
    array `float64` con una suma por vela (cero en las velas sin eventos). La
    usan `funding_path` (la tenencia de un trade) y el exceso de timing de
    `metrics.py` (la serie pasiva de la ventana), para que la estrategia y su
    pasiva cobren cada evento en la misma vela.
    """
    labels = _check_labels(labels, "de las velas")
    inside = funding_events_in(events, labels[0], end)

    per_candle = np.zeros(len(labels), dtype=np.float64)
    np.add.at(
        per_candle,
        labels.searchsorted(inside.index, side="right") - 1,
        inside.to_numpy(dtype=np.float64),
    )
    return per_candle


def funding_path(
    events: pd.Series,
    labels: pd.DatetimeIndex,
    opens: np.ndarray,
    entry_price: float,
    t_in: pd.Timestamp,
    t_out: pd.Timestamp,
) -> np.ndarray:
    """
    `F` acumulado al cierre de cada vela del camino.

    events      : tasas (fraccion, positiva = paga el largo) indexadas por su
                  timestamp real.
    labels      : etiquetas (hora de apertura) de las velas base del camino,
                  de la de entrada a la de salida.
    opens       : apertura de cada una de esas velas.
    entry_price : precio de fill de la entrada.
    t_in, t_out : hora del fill de entrada y de salida (seccion 2.1).

    Se cobra todo evento con `t_in <= evento < t_out`. Cae en la vela cuya
    etiqueta es la ultima menor o igual a el (`funding_by_candle`), y suma
    `tasa x apertura / fill` de esa vela: el nocional valuado a la apertura de
    la vela que lo contiene. Es decir,
    `cumsum(funding_by_candle(funding_events_in(events, t_in, t_out), labels, t_out) x opens / fill)`.
    """
    labels = pd.DatetimeIndex(labels)
    opens = np.asarray(opens, dtype=np.float64)
    if len(opens) != len(labels):
        raise ValueError(f"opens tiene {len(opens)} valores para {len(labels)} velas")
    labels = _check_labels(labels, "del camino")
    if t_in < labels[0]:
        raise ValueError(f"t_in={t_in} es anterior a la primera vela del camino ({labels[0]})")
    if t_out < t_in:
        raise ValueError(f"t_out={t_out} es anterior a t_in={t_in}")
    if not (math.isfinite(entry_price) and entry_price > 0):
        raise ValueError(f"entry_price invalido: {entry_price!r}")

    # `t_in >= labels[0]`: `funding_by_candle` reparte en las velas todos los
    # eventos de la tenencia.
    held = funding_events_in(events, t_in, t_out)
    return np.cumsum(funding_by_candle(held, labels, t_out) * opens / entry_price)


# ---------------------------------------------------------------------------
# Contrato del trade
# ---------------------------------------------------------------------------


def _is_price(value) -> bool:
    return isinstance(value, float) and math.isfinite(value) and value > 0


def validate_trade(trade: dict) -> None:
    """
    `ValueError` si el trade no cumple la tabla de campos de la seccion 2.1.

    Exige exactamente los campos del contrato (ni de menos ni de mas), tipos,
    signos (`gross_pct` y `funding_pct` contra `s`) y el camino vela a vela:
    `float64`, indexado por etiquetas crecientes de la vela de entrada a la de
    salida, la ultima fila segun el motivo de salida, y cada extremo de la vela
    del lado que le corresponde (el adverso contra `s`, el favorable a favor)
    respecto del cierre y, en la primera vela, del precio de entrada.
    """
    if not isinstance(trade, dict):
        raise ValueError(f"un trade es un dict, no {type(trade).__name__}")
    keys = set(trade)
    if keys != _TRADE_FIELDS:
        raise ValueError(
            f"campos del trade fuera de contrato: faltan {sorted(_TRADE_FIELDS - keys)}, "
            f"sobran {sorted(keys - _TRADE_FIELDS)}"
        )

    side = SIDES.get(trade["side"]) if isinstance(trade["side"], str) else None
    if side is None:
        raise ValueError(f"side invalido: {trade['side']!r} (claves: {sorted(SIDES)})")
    reason = trade["reason"]
    exit_reason = REASONS.get(reason) if isinstance(reason, str) else None
    if exit_reason is None:
        raise ValueError(f"reason invalido: {reason!r} (validos: {sorted(REASONS)})")

    entry_time, exit_time = trade["entry_time"], trade["exit_time"]
    if not (isinstance(entry_time, pd.Timestamp) and isinstance(exit_time, pd.Timestamp)):
        raise ValueError("entry_time y exit_time tienen que ser pd.Timestamp")
    if exit_time < entry_time:
        raise ValueError(f"exit_time={exit_time} es anterior a entry_time={entry_time}")

    entry_price, exit_price = trade["entry_price"], trade["exit_price"]
    if not (_is_price(entry_price) and _is_price(exit_price)):
        raise ValueError(f"precios invalidos: entry={entry_price!r}, exit={exit_price!r}")

    path = trade["path"]
    if not isinstance(path, pd.DataFrame):
        raise ValueError("path tiene que ser un DataFrame")
    if set(path.columns) != _PATH_COLUMNS or len(path.columns) != len(_PATH_COLUMNS):
        raise ValueError(f"columnas del camino: {list(path.columns)}; se esperan {sorted(_PATH_COLUMNS)}")
    if not all(dtype == np.float64 for dtype in path.dtypes):
        raise ValueError(f"el camino tiene que ser float64: {dict(path.dtypes)}")
    if len(path) == 0:
        raise ValueError("el camino no tiene filas")
    if not isinstance(path.index, pd.DatetimeIndex):
        raise ValueError("el camino tiene que estar indexado por etiquetas de vela")
    if not (path.index.is_unique and path.index.is_monotonic_increasing):
        raise ValueError("las etiquetas del camino tienen que ser crecientes y sin repetir")
    if path.index[0] != entry_time or path.index[-1] != exit_time:
        raise ValueError(
            f"el camino va de {path.index[0]} a {path.index[-1]}; el trade, de {entry_time} a {exit_time}"
        )
    if not np.isfinite(path.to_numpy()).all():
        raise ValueError("el camino tiene valores no finitos")

    s = side.sign
    close = path["close"].to_numpy()
    if close[-1] != exit_price:
        raise ValueError(f"el ultimo cierre del camino ({close[-1]}) no es exit_price ({exit_price})")

    for name in ("gross_pct", "funding_pct"):
        value = trade[name]
        if not (isinstance(value, float) and math.isfinite(value)):
            raise ValueError(f"{name} tiene que ser un float finito: {value!r}")
    expected = {
        "gross_pct": s * (exit_price / entry_price - 1.0),
        "funding_pct": s * float(path["funding"].iloc[-1]),
    }
    for name, value in expected.items():
        if not math.isclose(trade[name], value, rel_tol=_REL_TOL, abs_tol=_ABS_TOL):
            raise ValueError(f"{name}={trade[name]!r} no coincide con el contrato ({value!r})")

    # Extremos de la vela. En las filas intermedias las dos columnas llevan un
    # extremo; en la ultima, segun el motivo de salida. Un extremo se compara con
    # los precios que ocurrieron dentro de esa vela: su cierre (salvo en la
    # ultima fila, donde el "cierre" es el fill de salida, excepto con `end`) y,
    # en la primera, la apertura, que es el fill de entrada.
    n = len(path)
    is_close = np.ones(n, dtype=bool)
    is_close[-1] = reason == "end"
    for column, direction in _EXTREME_DIRECTION.items():
        values = path[column].to_numpy()
        extreme = np.ones(n, dtype=bool)
        extreme[-1] = column in exit_reason.last_row_extreme
        if not extreme[-1] and values[-1] != exit_price:
            raise ValueError(f"con reason={reason!r} la ultima fila de {column!r} tiene que ser exit_price")
        bad = extreme & is_close & (direction * s * (values - close) < 0)
        if extreme[0]:
            bad[0] |= direction * s * (values[0] - entry_price) < 0
        if bad.any():
            where = path.index[np.flatnonzero(bad)[0]]
            raise ValueError(
                f"{column!r} en {where} no es el extremo {column} de un {side.name} "
                f"(columna de la vela: {getattr(side, column)!r})"
            )


# ---------------------------------------------------------------------------
# Neto y equity (M2, M4, M5)
# ---------------------------------------------------------------------------


def trade_net(trade: dict, cost: CostSpec, *, with_funding: bool = True) -> float:
    """
    Neto del trade a exposicion 1, como fraccion del equity al entrar:

        (1 - c) x (1 + gross_pct - funding_pct) - c x (1 - c) x exit_price / entry_price - 1

    El primer `(1 - c)` es el costo de entrada; el segundo termino, el de
    salida sobre el nocional de salida. Con `with_funding=False`,
    `funding_pct` vale 0. No se guarda en el trade porque depende del costo.
    """
    c = cost.per_side
    funding = trade["funding_pct"] if with_funding else 0.0
    ratio = trade["exit_price"] / trade["entry_price"]
    return (1.0 - c) * (1.0 + trade["gross_pct"] - funding) - c * (1.0 - c) * ratio - 1.0


def trade_marks(
    trade: dict,
    prices,
    equity: float,
    cost: CostSpec,
    exposure: float,
    *,
    with_funding: bool = True,
) -> np.ndarray:
    """
    Valuacion del trade en cada fila de su camino (M2), con equity `E0` al entrar:

        E0 x (1 - f + f x (1 - c) x (1 + s x (precio_t / fill - 1) - s x F_t))

    prices   : un precio por fila del camino, el que se valua: `path["close"]`
               (el equity al cierre, `equity_curve`) o `path["adverse"]` (el
               extremo en contra, `adverse_drawdown` de `metrics.py`).
    equity   : `E0`, el equity al entrar.
    exposure : `f`. No se valida aca: lo valida quien llama (`equity_curve`).

    Devuelve un array `float64` con una marca por fila. NINGUNA fila resta el
    costo de salida: la ultima es la valuacion a `prices[-1]` como si la
    posicion siguiera abierta. Cada llamador resuelve la ultima fila:
    `equity_curve` la reemplaza por el equity ya salido,
    `E0 x (1 + f x trade_net)`, y `adverse_drawdown` toma el menor de los dos.
    `with_funding=False` pone `F_t = 0`. Es la unica copia de esta formula.
    """
    path = trade["path"]
    price = np.asarray(prices, dtype=np.float64)
    if price.shape != (len(path),):
        raise ValueError(f"prices tiene {price.shape} valores para {len(path)} filas del camino")
    c = cost.per_side
    f = float(exposure)
    s = SIDES[trade["side"]].sign
    fill = trade["entry_price"]
    funding = path["funding"].to_numpy(dtype=np.float64) if with_funding else 0.0
    return equity * (1.0 - f + f * (1.0 - c) * (1.0 + s * (price / fill - 1.0) - s * funding))


def _position(index: pd.Index, label: pd.Timestamp) -> int:
    try:
        position = index.get_loc(label)
    except KeyError:
        raise ValueError(f"la vela {label} del trade no esta en el indice de la corrida") from None
    return int(position)


def equity_curve(
    index,
    trades: list[dict],
    cost: CostSpec,
    exposure: float,
    *,
    with_funding: bool = True,
) -> pd.Series:
    """
    Equity al CIERRE de cada vela de `index`, con capital inicial 1.0 (no es una fila).

    index    : etiquetas de la vela base desde `trade_start`.
    trades   : en orden y sin pisarse, salvo la vela que comparten los dos de
               un `flip` (primero cierra el viejo). Se asume que pasaron
               `validate_trade`; aca solo se verifica que caigan en `index`, con
               una fila del camino por vela, y el orden.
    exposure : fraccion `f` del equity que entra en cada trade, en
               (0, MAX_EXPOSURE]; el resto queda en caja a 0%.

    Fuera de posicion el equity es constante. En posicion, con equity `E0` al
    entrar (M2):

        E_t = E0 x (1 - f + f x (1 - c) x (1 + s x (close_t / fill - 1) - s x F_t))

    (`trade_marks`), y en la vela de salida se resta el costo sobre el
    nocional de salida, de modo que el equity al cierre de esa vela es
    `E0 x (1 + f x trade_net)`; tambien con `end`, que cierra al ultimo cierre. Si una vela deja el equity
    en cero o menos, vale 0.0 desde esa vela hasta el final y no se aplica
    ningun trade mas. `with_funding=False` pone `F_t = 0`.
    """
    if not (0.0 < exposure <= MAX_EXPOSURE):
        raise ValueError(f"exposure={exposure!r} fuera de (0, {MAX_EXPOSURE}]")
    index = pd.Index(index)
    if not (index.is_unique and index.is_monotonic_increasing):
        raise ValueError("el indice de la corrida tiene que ser creciente y sin repetir")

    f = float(exposure)
    values = np.empty(len(index), dtype=np.float64)
    equity = 1.0
    filled = 0  # primera vela todavia sin valor
    previous: dict | None = None

    for trade in trades:
        start = _position(index, trade["entry_time"])
        stop = _position(index, trade["exit_time"])
        path = trade["path"]
        if stop - start + 1 != len(path) or not path.index.equals(index[start : stop + 1]):
            raise ValueError(
                f"el camino del trade que entra en {trade['entry_time']} "
                "no tiene una fila por vela del indice"
            )
        if previous is not None:
            shared = trade["entry_time"] == previous["exit_time"]
            flip = previous["reason"] == "flip" and previous["side"] != trade["side"]
            if trade["entry_time"] < previous["exit_time"] or (shared and not flip):
                raise ValueError(
                    f"el trade que entra en {trade['entry_time']} pisa al que sale en "
                    f"{previous['exit_time']} (solo un flip comparte la vela)"
                )

        values[filled:start] = equity
        marks = trade_marks(trade, path["close"], equity, cost, exposure, with_funding=with_funding)
        marks[-1] = equity * (1.0 + f * trade_net(trade, cost, with_funding=with_funding))
        values[start : stop + 1] = marks

        ruined = np.flatnonzero(marks <= 0.0)
        if ruined.size:
            values[start + ruined[0] :] = 0.0
            return pd.Series(values, index=index, name="equity", dtype=np.float64)

        equity = float(marks[-1])
        filled = stop + 1
        previous = trade

    values[filled:] = equity
    return pd.Series(values, index=index, name="equity", dtype=np.float64)
