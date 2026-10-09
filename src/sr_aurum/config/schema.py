"""
Contrato de configuracion de una estrategia.

La config vive en YAML versionado en git (config/strategies/*.yaml) y es la
fuente de verdad. SQLite guarda ESTADO (posiciones, ordenes, ledger, velas),
no config. Separar las dos cosas es lo que hace que una estrategia sea
auditable: se ve en el diff quien cambio que parametro y cuando.

`extra="forbid"` en todos los modelos a proposito: un parametro mal escrito
que se ignora en silencio es el modo de falla que mas cuesta encontrar.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

Market = Literal["spot", "usdm_perp", "tradfi_perp"]
Direction = Literal["long", "short", "both"]
Entry = Literal["single", "dca"]
TreeSide = Literal["buy", "sell", "short_entry", "short_exit"]

# Lados de una estrategia, en el orden en que resolve() los recorre. `buy` y
# `sell` son la entrada y la salida del largo; `short_entry` y `short_exit`, las
# del corto (solo con direction='both').
TREE_SIDES: tuple[str, ...] = ("buy", "sell", "short_entry", "short_exit")


class RiskSpec(BaseModel):
    """Parametros de riesgo de la estrategia."""

    model_config = ConfigDict(extra="forbid")

    sl_pct: float | None = Field(default=None, gt=0.0, lt=1.0)
    tp_pct: float | None = Field(default=None, gt=0.0)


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


class StrategySpec(BaseModel):
    """
    Una estrategia completa.

    No existe el concepto de 'mode'. Una estrategia se describe por ejes
    ortogonales: market / direction / entry / leverage.

    `buy` y `sell` son la entrada y la salida del largo. `short_entry` y
    `short_exit` son las del corto y solo existen con direction='both', que
    los exige a los dos; direction='long' los prohibe.
    """

    model_config = ConfigDict(extra="forbid")

    strategy_id: str
    asset: str
    quote: str = "USDT"
    market: Market = "spot"
    direction: Direction = "long"
    entry: Entry = "single"
    leverage: int = Field(default=1, ge=1, le=10)
    is_active: bool = True
    risk: RiskSpec = Field(default_factory=RiskSpec)
    buy: RuleNode
    sell: RuleNode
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
        return self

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
