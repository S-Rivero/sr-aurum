"""
Contrato de configuracion de una estrategia.

La config vive en YAML versionado en git (config/strategies/*.yaml) y es la
fuente de verdad. SQLite guarda ESTADO (posiciones, ordenes, ledger, velas),
no config. Separar las dos cosas es lo que hace que una estrategia sea
auditable: se ve en el diff quien cambio que parametro y cuando.

`extra="forbid"` en todos los modelos a proposito: un parametro mal escrito
que se ignora en silencio es el modo de falla que mas cuesta encontrar.

Los numeros de dinero y las fracciones de dinero de los modelos nuevos
(salidas, tamaño, escalera) son `Decimal` y entran por `ConfigDecimal`, que
convierte con `domain.money.from_config_number` (D16): el `float` que trae
PyYAML pasa por `repr`, nunca por `Decimal(0.05)`. El bloque `risk` heredado
(`sl_pct`, `tp_pct`) sigue en `float` para que los YAML existentes den lo
mismo; `StrategySpec.exit_specs()` lo traduce a salidas en `Decimal` por la
misma puerta.

Unidades (D28): todo porcentaje de una estrategia es sobre lo puesto (el
margen), salvo la distancia del trailing (`trail_pct`) y la del trinquete
(`ratchet_offset_pct`), que son sobre el precio. No hay campo de unidad.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, model_validator

from sr_aurum.domain.money import MoneyError, from_config_number

Market = Literal["spot", "usdm_perp", "tradfi_perp"]
Direction = Literal["long", "short", "both"]
TreeSide = Literal["buy", "sell", "short_entry", "short_exit"]

# Lados de una estrategia, en el orden en que resolve() los recorre. `buy` y
# `sell` son la entrada y la salida del largo; `short_entry` y `short_exit`, las
# del corto.
TREE_SIDES: tuple[str, ...] = ("buy", "sell", "short_entry", "short_exit")


def _config_decimal(value: object) -> Decimal:
    """
    D16: un numero de dinero de la config. `str` (preferido), `int` y `float`
    por `from_config_number`; un `Decimal` finito ya construido pasa tal cual
    (la config armada en codigo, o un modelo vuelto a validar).

    El `MoneyError` se vuelve a levantar como `ValueError` para que pydantic
    diga en que campo esta el numero invalido; no se pierde: va en la cadena.
    """
    if type(value) is Decimal:
        if not value.is_finite():
            raise ValueError(f"numero de config no finito: {value!r}")
        return value
    try:
        return from_config_number(value)  # type: ignore[arg-type]
    except MoneyError as e:
        raise ValueError(str(e)) from e


ConfigDecimal = Annotated[Decimal, BeforeValidator(_config_decimal)]
PositiveDecimal = Annotated[ConfigDecimal, Field(gt=0)]


class RiskSpec(BaseModel):
    """
    Bloque `risk` heredado: stop y take profit como % del precio a 1x (D28).

    No es un sizer. Si una estrategia no trae `exits`, sus salidas se derivan
    de aca (`StrategySpec.exit_specs`); con `exits` tiene que estar vacio.
    """

    model_config = ConfigDict(extra="forbid")

    sl_pct: float | None = Field(default=None, gt=0.0, lt=1.0)
    tp_pct: float | None = Field(default=None, gt=0.0)

    def is_empty(self) -> bool:
        return self.sl_pct is None and self.tp_pct is None


class RuleNode(BaseModel):
    """
    Un nodo del arbol de reglas: operador (con `children`) u hoja (con `params`).

    La validacion profunda (que la regla exista, que tenga sus parametros) la
    hace prepare_rule_cache contra RULES_SINGLETONS al resolver: es el unico
    lugar que conoce el catalogo, y conocerlo dos veces se desincroniza.
    """

    model_config = ConfigDict(extra="forbid")

    rule: str
    children: list[RuleNode] | None = None
    params: dict | None = None

    @model_validator(mode="after")
    def _exactly_one_shape(self) -> RuleNode:
        if (self.children is None) == (self.params is None):
            raise ValueError(
                f"El nodo '{self.rule}' debe tener 'children' (operador) o 'params' (hoja), exactamente uno."
            )
        if self.children is not None and len(self.children) == 0:
            raise ValueError(f"El operador '{self.rule}' no puede tener 'children' vacio.")
        return self


# ---------------------------------------------------------------------------
# Salidas (D18, FM.1): un disparador y una reaccion. Union discriminada por
# `kind` y, en el take profit, por `mode`. Los nombres casan con el catalogo
# EXIT_RULES de engine/exits.py.
# ---------------------------------------------------------------------------


class _Exit(BaseModel):
    model_config = ConfigDict(extra="forbid")


class StopExitSpec(_Exit):
    """Stop-market en reposo desde la vela de entrada. `pct` sobre lo puesto."""

    kind: Literal["stop"]
    pct: PositiveDecimal


class TakeProfitSellSpec(_Exit):
    """Reaccion A: limite maker en reposo en el nivel; vende. `pct` sobre lo puesto."""

    kind: Literal["take_profit"]
    mode: Literal["exit"]
    pct: PositiveDecimal


class TakeProfitFloorSpec(_Exit):
    """Reaccion B: al tocar el nivel, el stop pasa al nivel. `pct` sobre lo puesto."""

    kind: Literal["take_profit"]
    mode: Literal["lock_stop"]
    pct: PositiveDecimal


class TakeProfitStepsSpec(_Exit):
    """Reaccion C: piso por escalones; `levels` sobre lo puesto, crecientes. El ultimo no vende."""

    kind: Literal["take_profit"]
    mode: Literal["step_stop"]
    levels: list[PositiveDecimal]

    @model_validator(mode="after")
    def _levels_increase(self) -> TakeProfitStepsSpec:
        if not self.levels:
            raise ValueError("take_profit step_stop: 'levels' no puede estar vacio.")
        for prev, nxt in zip(self.levels, self.levels[1:], strict=False):
            if not nxt > prev:
                raise ValueError(
                    f"take_profit step_stop: 'levels' tiene que ser estrictamente creciente: "
                    f"{[str(x) for x in self.levels]}."
                )
        return self


class TakeProfitTrailingSpec(_Exit):
    """Reaccion D: trailing; activacion `pct` sobre lo puesto, distancia `trail_pct` sobre el precio."""

    kind: Literal["take_profit"]
    mode: Literal["trailing"]
    pct: PositiveDecimal
    trail_pct: PositiveDecimal


class RatchetSpec(BaseModel):
    """El trinquete de la salida por señal: distancia sobre el precio."""

    model_config = ConfigDict(extra="forbid")

    ratchet_offset_pct: PositiveDecimal


class SignalExitSpec(_Exit):
    """La señal de salida del lado. Con `on_profit`, el trinquete (D18); sin el, vende a mercado."""

    kind: Literal["signal"]
    on_profit: RatchetSpec | None = None


TakeProfitSpec = Annotated[
    TakeProfitSellSpec | TakeProfitFloorSpec | TakeProfitStepsSpec | TakeProfitTrailingSpec,
    Field(discriminator="mode"),
]
ExitSpec = Annotated[StopExitSpec | TakeProfitSpec | SignalExitSpec, Field(discriminator="kind")]

# Las piezas del take profit que quedan en reposo del lado favorable (D18, D29): a lo sumo una.
_RESTING_FAVORABLE: tuple[type[BaseModel], ...] = (TakeProfitSellSpec, TakeProfitTrailingSpec)


# ---------------------------------------------------------------------------
# Tamaño (DM4, D36) y escalera a la baja (D37)
# ---------------------------------------------------------------------------


class SizingSpec(BaseModel):
    """La unica forma de escribir el tamaño: que parte del capital de la estrategia va a cada operacion."""

    model_config = ConfigDict(extra="forbid")

    kind: Literal["fixed_fraction"]
    fraction: PositiveDecimal


class LadderSpec(BaseModel):
    """
    Escalera a la baja (D37). Las caidas (`step_pct`) y el stop (`stop_pct`)
    son sobre lo puesto; los valores de las ordenes son pesos relativos
    dentro de la operacion y no tienen que sumar nada. La geometria (niveles
    positivos, stop mas alla del ultimo escalon, liquidacion) la valida
    `build_strategy`, no el schema.
    """

    model_config = ConfigDict(extra="forbid")

    kind: Literal["ladder"]
    step_pct: PositiveDecimal
    step_multiplier: PositiveDecimal
    max_rungs: int = Field(ge=1)
    initial_order: PositiveDecimal
    rung_order: PositiveDecimal
    size_multiplier: PositiveDecimal
    stop_pct: PositiveDecimal


class StrategySpec(BaseModel):
    """
    Una estrategia de señales (`kind: signal`, el valor por defecto: un YAML
    sin `kind` es esto).

    No existe el concepto de 'mode'. Una estrategia se describe por ejes
    ortogonales: market / direction / entry / leverage.

    `buy` y `sell` son la entrada y la salida del largo: opcionales en el
    tipo, obligatorios con direction='long' y 'both'. `short_entry` y
    `short_exit` son las del corto; direction='both' los exige y 'long' los
    prohibe. Que una estrategia solo corta traiga sus arboles del corto y no
    los del largo lo exige `validate_run`, no el schema.

    `entry` es el texto "single" (se queda como texto: el motor semilla
    compara `spec.entry != "single"`) o una `LadderSpec`. `sizing` es
    opcional y sin valor por defecto (D36). `exits` y el bloque `risk`
    heredado se excluyen.
    """

    model_config = ConfigDict(extra="forbid")

    kind: Literal["signal"] = "signal"
    strategy_id: str
    asset: str
    quote: str = "USDT"
    market: Market = "spot"
    direction: Direction = "long"
    entry: Literal["single"] | LadderSpec = "single"
    leverage: int = Field(default=1, ge=1, le=10)
    is_active: bool = True
    risk: RiskSpec = Field(default_factory=RiskSpec)
    exits: list[ExitSpec] | None = None
    sizing: SizingSpec | None = None
    priority: int = 0
    sleeve: str = "default"
    instrument_symbol: str | None = None
    buy: RuleNode | None = None
    sell: RuleNode | None = None
    short_entry: RuleNode | None = None
    short_exit: RuleNode | None = None

    @model_validator(mode="after")
    def _reject_impossible_combinations(self) -> StrategySpec:
        if self.market == "spot":
            if self.direction == "short":
                raise ValueError(
                    f"Estrategia '{self.strategy_id}': spot no permite short. "
                    f"Un short necesita market='usdm_perp'."
                )
            if self.leverage != 1:
                raise ValueError(
                    f"Estrategia '{self.strategy_id}': spot no tiene leverage (recibido {self.leverage})."
                )
        if self.direction in ("long", "both"):
            long_trees = {"buy": self.buy, "sell": self.sell}
            missing = [name for name, tree in long_trees.items() if tree is None]
            if missing:
                raise ValueError(
                    f"Estrategia '{self.strategy_id}': direction={self.direction!r} exige "
                    f"'buy' y 'sell'; falta {missing}."
                )
        short_trees = {"short_entry": self.short_entry, "short_exit": self.short_exit}
        if self.direction == "both":
            if self.market == "spot":
                raise ValueError(
                    f"Estrategia '{self.strategy_id}': spot no permite direction='both' "
                    f"(no hay corto en spot). Largo y corto necesitan un perpetuo."
                )
            missing = [name for name, tree in short_trees.items() if tree is None]
            if missing:
                raise ValueError(
                    f"Estrategia '{self.strategy_id}': direction='both' exige "
                    f"'short_entry' y 'short_exit'; falta {missing}."
                )
        elif self.direction == "long":
            present = [name for name, tree in short_trees.items() if tree is not None]
            if present:
                raise ValueError(
                    f"Estrategia '{self.strategy_id}': direction='long' no lleva arboles "
                    f"del corto; sobra {present}. Largo y corto es direction='both'."
                )
        self._check_exits()
        return self

    def _check_exits(self) -> None:
        """Lo que sale de la config de las salidas sola (D18, D37). Lo que depende del instrumento, no."""
        if self.exits is not None:
            if not self.risk.is_empty():
                raise ValueError(
                    f"Estrategia '{self.strategy_id}': 'risk' (sl_pct, tp_pct) y 'exits' a la vez. "
                    f"Las salidas se escriben en un solo lugar: 'exits'."
                )
            if not self.exits:
                raise ValueError(f"Estrategia '{self.strategy_id}': 'exits' no puede estar vacio.")
            favorable = [type(e).__name__ for e in self.exits if isinstance(e, _RESTING_FAVORABLE)]
            if len(favorable) > 1:
                raise ValueError(
                    f"Estrategia '{self.strategy_id}': mas de una orden en reposo del lado favorable "
                    f"({favorable}). 'take_profit' con mode 'exit' o 'trailing': a lo sumo uno."
                )
        if isinstance(self.entry, LadderSpec):
            stops = [e for e in self.exit_specs() if isinstance(e, StopExitSpec)]
            if stops:
                raise ValueError(
                    f"Estrategia '{self.strategy_id}': con escalera el stop es 'entry.stop_pct'; "
                    f"sobra la pieza 'stop' (en 'exits' o como 'risk.sl_pct')."
                )

    def exit_specs(self) -> tuple[StopExitSpec | TakeProfitSpec | SignalExitSpec, ...]:
        """
        Las salidas de la estrategia. Las de `exits` tal cual; sin `exits`, las
        derivadas del bloque `risk` heredado: `sl_pct` -> `stop`, `tp_pct` ->
        `take_profit` `exit`, mas `signal`. Los `float` del bloque entran a
        `Decimal` por `from_config_number` (D16), la unica puerta.
        """
        if self.exits is not None:
            return tuple(self.exits)
        derived: list[StopExitSpec | TakeProfitSpec | SignalExitSpec] = []
        if self.risk.sl_pct is not None:
            derived.append(StopExitSpec(kind="stop", pct=from_config_number(self.risk.sl_pct)))
        if self.risk.tp_pct is not None:
            derived.append(
                TakeProfitSellSpec(kind="take_profit", mode="exit", pct=from_config_number(self.risk.tp_pct))
            )
        derived.append(SignalExitSpec(kind="signal"))
        return tuple(derived)

    def rule_tree(self, side: TreeSide) -> dict:
        """El arbol del lado pedido como dict plano, listo para prepare_rule_cache."""
        if side not in TREE_SIDES:
            raise ValueError(f"Lado desconocido: {side!r}. Validos: {TREE_SIDES}.")
        node: RuleNode | None = getattr(self, side)
        if node is None:
            raise ValueError(
                f"Estrategia '{self.strategy_id}': no tiene arbol '{side}' (direction={self.direction!r})."
            )
        return node.model_dump(exclude_none=True)
