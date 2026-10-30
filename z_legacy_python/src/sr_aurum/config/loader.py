"""
Carga de una estrategia: YAML -> StrategySpec -> ResolvedStrategy.

`resolve()` hace UNA pasada sobre los arboles presentes (buy y sell con
direction='long' o 'both'; short_entry y short_exit cuando estan). En esa pasada:
  - cada nodo se cambia por su Singleton (arbol pre-resuelto),
  - se acumula que indicadores calcular (pipeline_reqs), deduplicados,
  - se acumula cuanto warmup hace falta por timeframe (warmup_reqs).

Despues de esto el hot path solo evalua.

`load_strategy` es el camino del motor semilla y del research: solo
`kind: signal`. `load_strategy_config` es el del motor: la union de los tipos
de estrategia (DM3), discriminada por `kind`; un YAML sin `kind` es `signal`.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Annotated

import yaml
from pydantic import BaseModel, Discriminator, Tag, TypeAdapter

import sr_aurum.rules  # noqa: F401  -- dispara el auto-registro de plugins
from sr_aurum.config.portfolio import PortfolioSpec
from sr_aurum.config.schema import TREE_SIDES, StrategySpec
from sr_aurum.pipeline.warmup import get_base_tf
from sr_aurum.rules.rule_classes import RULES_SINGLETONS


@dataclass(slots=True)
class ResolvedStrategy:
    """
    Una estrategia lista para ejecutar.

    spec          : la config cruda validada. Unica fuente de los campos
                    (strategy_id, direction, risk...); no se duplican aca.
    base_tf       : timeframe mas granular del arbol — el indice de las senales.
    buy / sell    : arboles pre-resueltos del largo (tuplas Singleton + cfg), o
                    None si la estrategia no tiene largo (solo corta).
    pipeline_reqs : { tf: { kind: [ {params + cols} ] } } — para populate_indicators.
    warmup_reqs   : { tf: velas } — para el cargador de velas.
    short_entry / short_exit : arboles pre-resueltos del corto, o None si la
                    estrategia no tiene corto. Van al final y con default None
                    para que quien arma un ResolvedStrategy a mano no cambie.
    """

    spec: StrategySpec
    base_tf: str
    buy: tuple | None
    sell: tuple | None
    pipeline_reqs: dict
    warmup_reqs: dict
    short_entry: tuple | None = None
    short_exit: tuple | None = None

    @property
    def strategy_id(self) -> str:
        return self.spec.strategy_id


def resolve(spec: StrategySpec) -> ResolvedStrategy:
    """Resuelve una StrategySpec en una unica pasada sobre sus arboles presentes."""
    pipeline_acc: dict = {}
    warmup_acc: dict = {}
    seen: set = set()

    trees = {}
    for side in TREE_SIDES:
        if getattr(spec, side) is None:
            continue
        node = spec.rule_tree(side)
        root = node["rule"]
        if root not in RULES_SINGLETONS:
            raise KeyError(
                f"Regla desconocida en la raiz de '{side}': {root!r}. "
                f"Registradas: {sorted(RULES_SINGLETONS)}."
            )
        trees[side] = RULES_SINGLETONS[root].prepare_rule_cache(node, pipeline_acc, warmup_acc, seen)

    if not warmup_acc:
        raise ValueError(
            f"Estrategia '{spec.strategy_id}': los arboles no declararon ningun "
            f"timeframe. Toda estrategia necesita al menos una regla de indicador."
        )

    return ResolvedStrategy(
        spec=spec,
        base_tf=get_base_tf(list(warmup_acc.keys())),
        buy=trees.get("buy"),
        sell=trees.get("sell"),
        pipeline_reqs=pipeline_acc,
        warmup_reqs=warmup_acc,
        short_entry=trees.get("short_entry"),
        short_exit=trees.get("short_exit"),
    )


def load_strategy(path: str | Path) -> ResolvedStrategy:
    """Carga un YAML de estrategia de señales, lo valida y lo resuelve."""
    return resolve(StrategySpec(**_read_mapping(path)))


def _config_kind(value: object) -> str | None:
    """El `kind` de una estrategia: un mapping sin `kind` es `signal` (DM3); un modelo trae el suyo."""
    if isinstance(value, dict):
        if "kind" not in value:
            return "signal"
        return value["kind"]
    if isinstance(value, BaseModel) and "kind" in type(value).model_fields:
        return value.kind
    return None


# La config de una estrategia del motor: union discriminada por `kind`. Un `kind`
# desconocido falla con la lista de los validos (los tags).
StrategyConfig = Annotated[
    Annotated[StrategySpec, Tag("signal")] | Annotated[PortfolioSpec, Tag("portfolio")],
    Discriminator(_config_kind),
]
STRATEGY_CONFIG_ADAPTER: TypeAdapter[StrategyConfig] = TypeAdapter(StrategyConfig)


def _read_mapping(path: str | Path) -> dict:
    raw = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise ValueError(f"{path}: se esperaba un mapping YAML en la raiz.")
    return raw


def load_strategy_config(path: str | Path) -> StrategyConfig:
    """Carga y valida un YAML de estrategia del motor, de cualquier `kind`. No resuelve los arboles."""
    return STRATEGY_CONFIG_ADAPTER.validate_python(_read_mapping(path))
