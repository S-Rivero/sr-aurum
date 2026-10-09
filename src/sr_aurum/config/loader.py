"""
Carga de una estrategia: YAML -> StrategySpec -> ResolvedStrategy.

`resolve()` hace UNA pasada sobre los arboles presentes (buy y sell siempre;
short_entry y short_exit con direction='both'). En esa pasada:
  - cada nodo se cambia por su Singleton (arbol pre-resuelto),
  - se acumula que indicadores calcular (pipeline_reqs), deduplicados,
  - se acumula cuanto warmup hace falta por timeframe (warmup_reqs).

Despues de esto el hot path solo evalua.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import yaml

import sr_aurum.rules  # noqa: F401  -- dispara el auto-registro de plugins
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
    buy / sell    : arboles pre-resueltos del largo (tuplas Singleton + cfg).
    pipeline_reqs : { tf: { kind: [ {params + cols} ] } } — para populate_indicators.
    warmup_reqs   : { tf: velas } — para el cargador de velas.
    short_entry / short_exit : arboles pre-resueltos del corto, o None si la
                    estrategia no tiene corto. Van al final y con default None
                    para que quien arma un ResolvedStrategy a mano no cambie.
    """

    spec: StrategySpec
    base_tf: str
    buy: tuple
    sell: tuple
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
        buy=trees["buy"],
        sell=trees["sell"],
        pipeline_reqs=pipeline_acc,
        warmup_reqs=warmup_acc,
        short_entry=trees.get("short_entry"),
        short_exit=trees.get("short_exit"),
    )


def load_strategy(path: str | Path) -> ResolvedStrategy:
    """Carga un YAML de estrategia, lo valida y lo resuelve."""
    raw = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise ValueError(f"{path}: se esperaba un mapping YAML en la raiz.")
    return resolve(StrategySpec(**raw))
