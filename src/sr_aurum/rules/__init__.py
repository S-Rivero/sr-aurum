"""
Reglas e indicadores como plugins auto-registrables.

Agregar una capacidad = agregar un archivo. Cada modulo `_<indicador>.py`
registra su matematica en INDICATOR_CALC_CATALOG y sus reglas en
RULES_SINGLETONS al importarse; este __init__ dispara el descubrimiento.
No hay switch central que tocar.
"""

import importlib
import pkgutil

from sr_aurum.rules.rule_classes import (  # noqa: F401
    INDICATOR_CALC_CATALOG,
    RULES_SINGLETONS,
    AndRule,
    ExplicitRule,
    IndicatorRule,
    OperatorRule,
    OrRule,
    Rule,
    RuleCategory,
    evaluate_tree,
)

_SKIP = {"rule_classes", "_helpers"}

for _, _module_name, _ in pkgutil.iter_modules(__path__):
    if _module_name in _SKIP or _module_name.startswith(("test_", "__")):
        continue
    importlib.import_module(f"{__name__}.{_module_name}")
