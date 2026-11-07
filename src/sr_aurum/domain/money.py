"""
Dinero en `Decimal`: el unico lugar que sabe redondear (FASE_2_DISENO.md, DM1 y D16).

Todo el motor corre adentro de `money_context()`: precision 40 y, atrapadas,
`InvalidOperation`, `DivisionByZero`, `Overflow`, `FloatOperation` e `Inexact`.
Un `float` que se cuela en una cuenta de dinero levanta, y un producto que no
entra en la precision levanta en vez de redondearse callado.

Redondear es nombrar una `Rule` (la ultima columna de la tabla de DM1), nunca
un modo de `decimal`. `quantize`, `ratio` y `split` redondean con aritmetica
entera exacta (un solo redondeo, el de la regla) y corren en un contexto
anidado propio: no dependen del contexto de quien llama, no le dejan banderas
de su redondeo, y le propagan `FloatOperation` si algo adentro comparo contra
un `float`.

Puertas de entrada y salida: `from_scaled` y `to_scaled` (enteros del store en
1e-8), `from_text` (JSON y YAML como texto), `from_config_number` (solo para
`sr_aurum.config`, D16) y `to_float` (el unico borde de salida, D21).
"""

from __future__ import annotations

import re
from collections.abc import Iterator
from contextlib import AbstractContextManager, contextmanager
from decimal import (
    ROUND_HALF_EVEN,
    Clamped,
    Context,
    Decimal,
    DivisionByZero,
    FloatOperation,
    Inexact,
    InvalidOperation,
    Overflow,
    Rounded,
    Subnormal,
    Underflow,
    getcontext,
    localcontext,
)
from enum import Enum
from typing import Final

Amount = Decimal  # alias, no un tipo nuevo: un Amount es un Decimal (DM1)

MONEY_CONTEXT: Final[Context] = Context(
    prec=40,
    rounding=ROUND_HALF_EVEN,
    traps=[InvalidOperation, DivisionByZero, Overflow, FloatOperation, Inexact],
)

_SIGNALS: Final = (
    Clamped,
    DivisionByZero,
    Inexact,
    InvalidOperation,
    Overflow,
    Rounded,
    Subnormal,
    Underflow,
    FloatOperation,
)

_PLAIN_DECIMAL: Final = re.compile(r"[+-]?[0-9]+(?:\.[0-9]+)?")


class MoneyError(Exception):
    """Error de dinero. No hereda de `ValueError`: nadie lo atrapa por accidente."""


# ---------------------------------------------------------------------------
# Contexto
# ---------------------------------------------------------------------------


def money_context() -> AbstractContextManager[Context]:
    """`decimal.localcontext(MONEY_CONTEXT)`. Local al hilo: nunca muta el contexto global."""
    return localcontext(MONEY_CONTEXT)


def _settings(ctx: Context) -> tuple[object, ...]:
    traps = tuple(bool(ctx.traps[s]) for s in _SIGNALS)
    return (ctx.prec, ctx.rounding, ctx.Emin, ctx.Emax, ctx.capitals, ctx.clamp, traps)


def require_money_context() -> None:
    """MoneyError si el contexto activo no es el del motor. Lo llama `Ledger.append`."""
    if _settings(getcontext()) != _settings(MONEY_CONTEXT):
        raise MoneyError(
            "el contexto decimal activo no es el del motor: falta `with money_context():` "
            f"(precision activa {getcontext().prec}, la del motor {MONEY_CONTEXT.prec})"
        )


def assert_clean_flags() -> None:
    """
    MoneyError si el contexto de la corrida tiene levantada FloatOperation o Inexact.

    Exige estar adentro de `money_context()`: mirar las banderas de otro
    contexto daria un chequeo vacio que siempre pasa.
    """
    require_money_context()
    ctx = getcontext()
    raised = [s.__name__ for s in (FloatOperation, Inexact) if ctx.flags[s]]
    if raised:
        raise MoneyError(
            f"banderas levantadas en el contexto de la corrida: {', '.join(raised)}. "
            "FloatOperation: un float se comparo contra un importe; Inexact: algo se redondeo sin Rule"
        )


@contextmanager
def _helper_scope() -> Iterator[Context]:
    """
    Contexto anidado de `quantize`, `ratio` y `split`: una copia limpia del del
    motor, independiente del de quien llama. Al salir propaga `FloatOperation`
    al contexto de afuera: una igualdad contra un `float` adentro de un helper
    no puede perderse con el contexto anidado.
    """
    outer = getcontext()
    inner: Context | None = None
    try:
        with localcontext(MONEY_CONTEXT) as inner:
            inner.clear_flags()
            yield inner
    finally:
        if inner is not None and inner.flags[FloatOperation]:
            outer.flags[FloatOperation] = True


# ---------------------------------------------------------------------------
# Entradas y salidas
# ---------------------------------------------------------------------------


def _require_decimal(name: str, value: object) -> Decimal:
    if type(value) is not Decimal:
        raise MoneyError(f"{name} tiene que ser Decimal, llego {type(value).__name__}: {value!r}")
    if not value.is_finite():
        raise MoneyError(f"{name} no es finito: {value!r}")
    return value


def _require_int(name: str, value: object) -> int:
    # `type(...) is int` rechaza bool, numpy.int64 y float.
    if type(value) is not int:
        raise MoneyError(f"{name} tiene que ser int de Python, llego {type(value).__name__}: {value!r}")
    return value


def from_scaled(value: int, exponent: int = -8) -> Amount:
    """Entero del store (en 10**exponent) -> Decimal exacto, digito a digito. Exige `type(value) is int`."""
    _require_int("value", value)
    _require_int("exponent", exponent)
    # Constructor desde texto: exacto y sin contexto, sin importar la cantidad de digitos.
    return Decimal(f"{value}E{exponent}")


def to_scaled(value: Amount, exponent: int = -8) -> int:
    """
    Decimal -> entero en 10**exponent, exacto. MoneyError si `value` no es
    multiplo de esa unidad. Unica puerta de Decimal a entero: `int(nivel * 10**8)`
    trunca callado.
    """
    _require_decimal("value", value)
    _require_int("exponent", exponent)
    num, den = value.as_integer_ratio()
    if exponent <= 0:
        num *= 10**-exponent
    else:
        den *= 10**exponent
    q, r = divmod(num, den)
    if r:
        raise MoneyError(f"{value} no es multiplo de 1E{exponent}: no se convierte a entero sin redondear")
    return q


def from_text(text: str) -> Amount:
    """
    Texto decimal plano (`"0.00100000"`, `"-12"`) -> Decimal exacto. Lo que
    devuelven JSON y YAML como texto. Rechaza NaN, infinitos, exponentes
    (`"1E+3"`, `"1e-8"`), espacios y todo lo que no sea notacion decimal plana.
    """
    if type(text) is not str:
        raise MoneyError(f"from_text recibe str, llego {type(text).__name__}: {text!r}")
    if _PLAIN_DECIMAL.fullmatch(text) is None:
        raise MoneyError(f"{text!r} no es un numero decimal plano (sin exponente, sin espacios)")
    return Decimal(text)


def from_config_number(value: int | float | str) -> Amount:
    """
    D16: un numero de dinero de la config. `str` (preferido) por `from_text`,
    `int` exacto, y `float` por `repr` (`Decimal(repr(0.05)) == Decimal("0.05")`,
    el decimal mas corto que vuelve al mismo float), nunca `Decimal(0.05)`.
    Unica puerta por la que un float puede volverse dinero; solo la usa
    `sr_aurum.config`.
    """
    kind = type(value)
    if kind is str:
        return from_text(value)
    if kind is int:
        return Decimal(value)
    if kind is float:
        d = Decimal(repr(value))
        if not d.is_finite():
            raise MoneyError(f"numero de config no finito: {value!r}")
        return d
    raise MoneyError(f"numero de config: se acepta str, int o float, llego {kind.__name__}: {value!r}")


def to_float(value: Amount) -> float:
    """Unico borde de salida a float (D21): resultados y metricas, nunca de vuelta a dinero."""
    _require_decimal("value", value)
    return float(value)


# ---------------------------------------------------------------------------
# Redondeo con nombre
# ---------------------------------------------------------------------------


class Rule(Enum):
    """La regla de la tabla de DM1 (ultima columna), no el modo de `decimal`."""

    QTY = "qty"  # magnitud hacia abajo, al paso. Magnitud >= 0
    CHARGE = "charge"  # magnitud hacia arriba. Magnitud >= 0
    CREDIT = "credit"  # magnitud hacia abajo. Magnitud >= 0
    LEVEL_ADVERSE = "level_adverse"  # nivel hacia el lado adverso a la posicion: +1 abajo, -1 arriba
    LEVEL_FAVORABLE = "level_favorable"  # nivel hacia el lado favorable: +1 arriba, -1 abajo
    FILL_WORSE = "fill_worse"  # precio de fill contra la orden: +1 (compra) arriba, -1 (venta) abajo
    SPLIT = "split"  # parte proporcional: mitad al par


_FLOOR: Final = "floor"
_CEIL: Final = "ceil"
_HALF_EVEN: Final = "half_even"

# Reglas sin signo: un solo sentido.
_UNSIGNED: Final = {Rule.QTY: _FLOOR, Rule.CHARGE: _CEIL, Rule.CREDIT: _FLOOR, Rule.SPLIT: _HALF_EVEN}
# Reglas con signo: (sentido con sign=+1, sentido con sign=-1).
_SIGNED: Final = {
    Rule.LEVEL_ADVERSE: (_FLOOR, _CEIL),
    Rule.LEVEL_FAVORABLE: (_CEIL, _FLOOR),
    Rule.FILL_WORSE: (_CEIL, _FLOOR),
}
_MAGNITUDES: Final = frozenset({Rule.QTY, Rule.CHARGE, Rule.CREDIT})


def _require_rule(rule: object) -> Rule:
    if type(rule) is not Rule:
        raise MoneyError(f"rule tiene que ser un Rule, llego {rule!r}. Validas: {[r.name for r in Rule]}")
    return rule


def _direction(rule: Rule, sign: int | None) -> str:
    """Sentido de redondeo de `rule`. `sign`: obligatorio en las reglas con signo, prohibido en las demas."""
    if rule in _SIGNED:
        if type(sign) is not int or sign not in (1, -1):
            raise MoneyError(f"{rule.name} exige sign=+1 o sign=-1, llego {sign!r}")
        up, down = _SIGNED[rule]
        return up if sign == 1 else down
    if sign is not None:
        raise MoneyError(f"{rule.name} no lleva sign (llego {sign!r}): su sentido no depende del lado")
    return _UNSIGNED[rule]


def _require_step(step: object) -> Decimal:
    _require_decimal("step", step)
    if step <= 0:
        raise MoneyError(f"step tiene que ser positivo, llego {step}")
    return step


def _div_round(num: int, den: int, direction: str) -> int:
    """`num / den` redondeado a entero en `direction`, exacto. `den > 0`."""
    q, r = divmod(num, den)  # divmod de Python es piso
    if r == 0 or direction == _FLOOR:
        return q
    if direction == _CEIL:
        return q + 1
    twice = 2 * r
    if twice < den:
        return q
    if twice > den:
        return q + 1
    return q + (q & 1)  # empate: al par


def _to_step(num: int, den: int, step: Decimal, direction: str) -> Amount:
    """
    El multiplo de `step` mas cercano a `num / den` en `direction`. Un solo
    redondeo, en enteros. El producto final `k x step` corre con Inexact
    atrapado: si no entra en la precision, levanta.
    """
    if den < 0:
        num, den = -num, -den
    s_num, s_den = step.as_integer_ratio()
    k = _div_round(num * s_den, den * s_num, direction)
    return Decimal(k) * step


def quantize(value: Amount, step: Amount, rule: Rule, *, sign: int | None = None) -> Amount:
    """
    Multiplo de `step` (que puede no ser potencia de 10: tick 0.5) segun `rule`.
    `sign` es obligatorio en las tres reglas de nivel y de fill (lado de la
    posicion en LEVEL_*, lado de la orden en FILL_WORSE) y se rechaza en las
    demas. QTY, CHARGE y CREDIT levantan MoneyError con un valor negativo: el
    signo lo pone quien llama, despues de redondear la magnitud.
    """
    with _helper_scope():
        _require_decimal("value", value)
        _require_step(step)
        direction = _direction(_require_rule(rule), sign)
        if rule in _MAGNITUDES and value < 0:
            raise MoneyError(f"{rule.name} recibe una magnitud no negativa, llego {value}")
        num, den = value.as_integer_ratio()
        return _to_step(num, den, step, direction)


def ratio(numerator: Amount, denominator: Amount, step: Amount, rule: Rule) -> Amount:
    """
    La unica division de dinero: `numerator / denominator` al `step` con `rule`.
    Admite las reglas sin signo (QTY, CHARGE, CREDIT, SPLIT); en las de
    magnitud, el numerador es >= 0 y el denominador > 0.
    """
    with _helper_scope():
        _require_decimal("numerator", numerator)
        _require_decimal("denominator", denominator)
        _require_step(step)
        if _require_rule(rule) in _SIGNED:
            raise MoneyError(f"ratio no admite {rule.name}: las reglas con signo son de quantize")
        direction = _direction(rule, None)
        if denominator == 0:
            raise MoneyError(f"ratio: division por cero ({numerator} / 0)")
        if rule in _MAGNITUDES and (numerator < 0 or denominator < 0):
            raise MoneyError(f"{rule.name} recibe magnitudes no negativas, llego {numerator} / {denominator}")
        n_num, n_den = numerator.as_integer_ratio()
        d_num, d_den = denominator.as_integer_ratio()
        return _to_step(n_num * d_den, n_den * d_num, step, direction)


def split(total: Amount, part: Amount, whole: Amount, step: Amount) -> Amount:
    """
    `total x part / whole` con Rule.SPLIT. Si `part == whole` devuelve `total`
    exacto (el cierre se lleva todo). MoneyError si `whole` es cero: quien llama
    decide antes que hacer con una tenencia vacia (D11). El producto
    `total x part` corre con Inexact atrapado.
    """
    with _helper_scope():
        _require_decimal("total", total)
        _require_decimal("part", part)
        _require_decimal("whole", whole)
        _require_step(step)
        if whole == 0:
            raise MoneyError(f"split: whole es cero (total {total}, part {part})")
        if part == whole:
            return total
        product = total * part  # Inexact atrapado: un producto que no entra levanta
        p_num, p_den = product.as_integer_ratio()
        w_num, w_den = whole.as_integer_ratio()
        return _to_step(p_num * w_den, p_den * w_num, step, _HALF_EVEN)


def is_multiple(value: Amount, step: Amount) -> bool:
    """Si `value` es multiplo exacto de `step`."""
    _require_decimal("value", value)
    _require_step(step)
    v_num, v_den = value.as_integer_ratio()
    s_num, s_den = step.as_integer_ratio()
    return (v_num * s_den) % (v_den * s_num) == 0
