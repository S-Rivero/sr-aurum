"""Config de estrategias: schema Pydantic + carga desde YAML versionado."""

from sr_aurum.config.loader import ResolvedStrategy, load_strategy, resolve
from sr_aurum.config.schema import RiskSpec, RuleNode, StrategySpec

__all__ = [
    "ResolvedStrategy",
    "RiskSpec",
    "RuleNode",
    "StrategySpec",
    "load_strategy",
    "resolve",
]
