"""
Margen aislado, liquidacion y regla de distancia (FASE_2_DISENO.md, D8; FM.2, F4.8).

Una sola copia de la formula, compartida por el riesgo (valida la regla de
distancia antes de mandar) y por el venue simulado (liquida). Es el unico lugar
que conoce el tope de 30% escrito, la tolerancia de 31%, el factor 3 y la
condicion "a 1x no se aplica" (`stop_rule_applies`): nadie mas compara el
apalancamiento contra 1 para decidir si rige la regla.

Formula (USD-M, aislado, one-way), con `s` = +1 largo y -1 corto, `Q` la
cantidad, `N` el nocional de entrada (`Q x EP`, una suma de montos ya
cuantizados), `M` el margen aislado vigente y `mmr`, `cum` del tramo de `N`:

    LP = (N - s x (M + cum)) / (Q x (1 - s x mmr))

Las comparaciones de la regla (puntos 3 y 4 de D8) son exactas, multiplicadas
en cruz: no dividen.
"""

from __future__ import annotations

from collections.abc import Mapping
from decimal import Decimal
from enum import Enum
from types import MappingProxyType
from typing import Final

from sr_aurum.domain import money
from sr_aurum.domain.money import Amount, MoneyError, Rule
from sr_aurum.venue.instruments import InstrumentSpec, MarginBracket

MAX_STOP_OF_MARGIN: Final[Amount] = Decimal("0.30")  # tope del stop escrito, sobre lo puesto (D8, punto 2)
# Perdida realizada tolerada con el nivel ya en el tick (D8, punto 3): 30% escrito, 31% tolerado.
STOP_TOLERANCE_OF_MARGIN: Final[Amount] = Decimal("0.31")
LIQUIDATION_FACTOR: Final[int] = 3  # distancia del stop x 3 <= distancia a la liquidacion (D8, punto 4)

RATIO_STEP: Final[Amount] = Decimal("0.00000001")  # liquidation_ratio y liquidation_distance, a 1e-8

_ONE: Final = Decimal(1)


class MarginError(Exception):
    """Un argumento imposible para la aritmetica de margen, o una invariante de D8 que no se cumple."""


class StopCheck(Enum):
    NOT_APPLICABLE = "not_applicable"
    OK = "ok"
    MISSING_STOP = "missing_stop"
    # En check_stop_config, el % escrito pasa de 30%; en check_stop, la perdida realizada pasa de 31%.
    OVER_CAP = "over_cap"
    TOO_CLOSE_TO_LIQUIDATION = "too_close_to_liquidation"


# Hacia donde se redondea una liquidacion: hacia el lado favorable a la posicion (DM1, fila 11), que es
# tambien "hacia el stop" para la razon de la escalera (LA-V40, punto 2). True: hacia arriba.
_FAVORABLE_IS_UP: Final[Mapping[int, bool]] = MappingProxyType({+1: True, -1: False})
# El fill que cierra va contra la posicion: un largo vende (hacia abajo), un corto compra (hacia arriba).
_CLOSING_QUOTE_RULE: Final[Mapping[int, Rule]] = MappingProxyType({+1: Rule.CREDIT, -1: Rule.CHARGE})


# ---------------------------------------------------------------------------
# Argumentos
# ---------------------------------------------------------------------------


def _amount(name: str, value: object) -> Decimal:
    if type(value) is not Decimal:
        raise MoneyError(f"{name} tiene que ser Decimal, llego {type(value).__name__}: {value!r}")
    if not value.is_finite():
        raise MoneyError(f"{name} no es finito: {value!r}")
    return value


def _sign(sign: object) -> int:
    if type(sign) is not int or sign not in _FAVORABLE_IS_UP:
        raise MarginError(f"sign tiene que ser +1 (largo) o -1 (corto), llego {sign!r}")
    return sign


def _leverage(leverage: object) -> int:
    if type(leverage) is not int or leverage < 1:
        raise MarginError(f"el apalancamiento es un int >= 1, llego {leverage!r}")
    return leverage


def _position(qty: object, entry_notional: object, margin: object) -> tuple[Decimal, Decimal, Decimal]:
    q, n, m = _amount("qty", qty), _amount("entry_notional", entry_notional), _amount("margin", margin)
    if q <= 0 or n <= 0:
        raise MarginError(f"qty y entry_notional son magnitudes positivas, llego {q} y {n}")
    if m < 0:
        raise MarginError(f"margen negativo: {m} (I3 lo prohibe)")
    return q, n, m


def _as_amount(n: int) -> Amount:
    return money.from_scaled(n, 0)


def _round_toward(numerator: Amount, denominator: Amount, step: Amount, up: bool) -> Amount:
    """`numerator / denominator` (denominador positivo) al `step`, hacia arriba o hacia abajo. Un solo
    redondeo: la magnitud con CHARGE o CREDIT y despues el signo, como pide DM1."""
    if numerator >= 0:
        return money.ratio(numerator, denominator, step, Rule.CHARGE if up else Rule.CREDIT)
    return -money.ratio(-numerator, denominator, step, Rule.CREDIT if up else Rule.CHARGE)


# ---------------------------------------------------------------------------
# La regla de distancia: donde rige y el tope escrito
# ---------------------------------------------------------------------------


def stop_rule_applies(leverage: int) -> bool:
    """La unica copia de "a 1x no se aplica": True con apalancamiento."""
    return _leverage(leverage) > 1


def check_stop_config(leverage: int, stop_on_margin: Amount | None) -> StopCheck:
    """Puntos 1 y 2 de D8 con la config sola (validate_run): hay stop y el % escrito no pasa de 30%."""
    if not stop_rule_applies(leverage):
        return StopCheck.NOT_APPLICABLE
    if stop_on_margin is None:
        return StopCheck.MISSING_STOP
    if _amount("stop_on_margin", stop_on_margin) <= 0:
        raise MarginError(f"un stop sobre lo puesto es positivo, llego {stop_on_margin}")
    if stop_on_margin > MAX_STOP_OF_MARGIN:
        return StopCheck.OVER_CAP
    return StopCheck.OK


# ---------------------------------------------------------------------------
# Margen y liquidacion
# ---------------------------------------------------------------------------


def bracket_for(spec: InstrumentSpec, notional: Amount) -> MarginBracket:
    """El tramo de ese nocional: el primero cuyo tope (inclusive) lo cubre. MarginError si no hay."""
    if _amount("notional", notional) < 0:
        raise MarginError(f"nocional negativo: {notional}")
    if not spec.brackets:
        raise MarginError(f"{spec.id} no tiene tramos de margen ({spec.id.market})")
    for bracket in spec.brackets:
        if notional <= bracket.notional_cap:
            return bracket
    raise MarginError(
        f"{spec.id}: nocional {notional} sobre el ultimo tramo cargado ({spec.brackets[-1].notional_cap})"
    )


def isolated_margin(notional: Amount, leverage: int, quote_precision: Amount) -> Amount:
    """Margen inicial `N / L`, hacia arriba a la precision del quote (DM1, fila 6; Rule.CHARGE)."""
    return money.ratio(
        _amount("notional", notional), _as_amount(_leverage(leverage)), quote_precision, Rule.CHARGE
    )


def liquidation_price(
    spec: InstrumentSpec, sign: int, qty: Amount, entry_notional: Amount, margin: Amount
) -> Amount:
    """
    Recibe el nocional de entrada, no un precio medio. `margin` es el margen
    vigente: el venue la vuelve a llamar cada vez que el funding pagado lo baja.
    Al tick, hacia el lado favorable a la posicion (DM1, fila 11: la
    liquidacion nunca se subestima). En un largo puede dar cero o negativo:
    el precio no la alcanza.
    """
    s = _sign(sign)
    q, n, m = _position(qty, entry_notional, margin)
    bracket = bracket_for(spec, n)
    numerator = n - s * (m + bracket.maint_amount)
    denominator = q * (_ONE - s * bracket.mmr)
    return _round_toward(numerator, denominator, spec.tick_size, _FAVORABLE_IS_UP[s])


def liquidation_ratio(spec: InstrumentSpec, sign: int, leverage: int) -> Amount:
    """
    LP / EP de una posicion recien abierta con M = N / L, el primer tramo y
    cum = 0, a 1e-8, sin tick: (1 - sign/L) / (1 - sign x mmr). Geometria pura,
    sin precio: la usa build_strategy para la condicion de la escalera a medio
    llenar (D37). 0 en un largo a 1x. Redondeado hacia el stop, que es el lado
    favorable a la posicion (hacia arriba en un largo): la comparacion estricta
    de build_strategy queda del lado conservador (LA-V40, punto 2).
    """
    s = _sign(sign)
    lev = _leverage(leverage)
    if not spec.brackets:
        raise MarginError(f"{spec.id} no tiene tramos de margen ({spec.id.market})")
    mmr = spec.brackets[0].mmr
    numerator = _as_amount(lev - s)
    denominator = _as_amount(lev) * (_ONE - s * mmr)
    return _round_toward(numerator, denominator, RATIO_STEP, _FAVORABLE_IS_UP[s])


def liquidation_distance(
    spec: InstrumentSpec, sign: int, qty: Amount, entry_notional: Amount, margin: Amount
) -> Amount:
    """|LP - EP| / EP, fraccion, con EP = entry_notional / qty. A 1e-8 hacia abajo: la distancia a la
    liquidacion nunca se sobreestima."""
    lp = liquidation_price(spec, sign, qty, entry_notional, margin)
    q, n, _ = _position(qty, entry_notional, margin)
    return money.ratio(abs(lp * q - n), n, RATIO_STEP, Rule.CREDIT)


def check_stop(
    spec: InstrumentSpec,
    sign: int,
    leverage: int,
    qty: Amount,
    entry_notional: Amount,
    margin: Amount,
    stop_level: Amount | None,
) -> StopCheck:
    """
    Puntos 3 y 4 de D8 con los numeros de una orden (risk.plan), con el nivel
    ya cuantizado: la perdida realizada hasta el stop (qty x |EP - stop_level| /
    margin, EP = entry_notional / qty) no pasa de 31% (OVER_CAP), y la
    distancia del stop por 3 no pasa de la distancia a la liquidacion con el
    tramo de ese nocional (TOO_CLOSE_TO_LIQUIDATION). NOT_APPLICABLE a 1x.
    """
    s = _sign(sign)
    if not stop_rule_applies(leverage):
        return StopCheck.NOT_APPLICABLE
    if stop_level is None:
        return StopCheck.MISSING_STOP
    q, n, m = _position(qty, entry_notional, margin)
    level = _amount("stop_level", stop_level)
    if m == 0:
        raise MarginError("check_stop con margen cero: una entrada apalancada siempre pone margen")
    # Todo multiplicado por Q (> 0): Q x |EP - stop| = |N - Q x stop|; Q x |LP - EP| = |Q x LP - N|.
    stop_gap = abs(n - q * level)
    if stop_gap > STOP_TOLERANCE_OF_MARGIN * m:
        return StopCheck.OVER_CAP
    lp = liquidation_price(spec, s, q, n, m)
    if LIQUIDATION_FACTOR * stop_gap > abs(q * lp - n):
        return StopCheck.TOO_CLOSE_TO_LIQUIDATION
    return StopCheck.OK


def liquidation_fee(
    spec: InstrumentSpec,
    sign: int,
    qty: Amount,
    entry_notional: Amount,
    margin: Amount,
    liq_price: Amount,
    quote_precision: Amount,
) -> tuple[Amount, Amount, Amount]:
    """
    (quote_qty, realized_pnl, liquidation_fee), con realized_pnl == sign x
    (quote_qty - entry_notional), liquidation_fee == margin + realized_pnl y
    liquidation_fee >= 0. El cargo es el resto del margen (D8). `quote_qty` es
    el de un fill que cierra: un largo vende (hacia abajo), un corto compra
    (hacia arriba) (DM1, fila 3). El PnL realizado puede ser positivo (el
    funding ya se comio el margen): ningun chequeo de signo sobre el.
    """
    s = _sign(sign)
    q, n, m = _position(qty, entry_notional, margin)
    price = _amount("liq_price", liq_price)
    if price <= 0:
        raise MarginError(f"precio de liquidacion no positivo: {price}")
    quote_qty = money.quantize(q * price, quote_precision, _CLOSING_QUOTE_RULE[s])
    realized_pnl = s * (quote_qty - n)
    fee = m + realized_pnl
    if fee < 0:
        raise MarginError(
            f"{spec.id}: cargo de liquidacion negativo ({fee}): cerrar a {price} perderia mas "
            f"que el margen {m}: el precio esta pasado la liquidacion de D8"
        )
    return quote_qty, realized_pnl, fee


__all__ = [
    "LIQUIDATION_FACTOR",
    "MAX_STOP_OF_MARGIN",
    "STOP_TOLERANCE_OF_MARGIN",
    "MarginError",
    "StopCheck",
    "bracket_for",
    "check_stop",
    "check_stop_config",
    "isolated_margin",
    "liquidation_distance",
    "liquidation_fee",
    "liquidation_price",
    "liquidation_ratio",
    "stop_rule_applies",
]
