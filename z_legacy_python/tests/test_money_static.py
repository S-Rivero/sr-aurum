"""
Escaneos estaticos de los paquetes de dinero (FASE_2_DISENO.md, DM1, D16; 8.3, punto 4).

Corren sobre lo que exista en `domain`, `venue`, `ledger` y `engine`: hoy casi
vacios, se van llenando paso a paso y el escaneo tiene que valer cuando se
llenen. Por eso cada escaneo tiene, ademas, su autoprueba sobre fragmentos de
codigo: lo que tiene que ver y lo que tiene que dejar pasar.
"""

from __future__ import annotations

import ast
import re
from decimal import Decimal
from pathlib import Path

import pytest

from sr_aurum.data.candles import SCALE
from sr_aurum.domain.money import from_scaled, to_scaled

REPO = Path(__file__).resolve().parents[1]
SRC = REPO / "src" / "sr_aurum"
MONEY_PACKAGES = ("domain", "venue", "ledger", "engine")

# El borde de salida a float (D21): ahi se convierte a proposito.
FLOAT_BORDER = frozenset({"engine/results.py", "engine/metrics.py", "engine/segments.py"})
# Excepciones del escaneo de float: money.py entero; en series.py, `int(` (los accesores de ExactBars).
EXEMPT_ALL = frozenset({"domain/money.py"})
EXEMPT_RULES = {"domain/series.py": frozenset({"int("})}

_MATH_TRUNCATING = frozenset({"floor", "ceil", "trunc"})
_MONEY_MODULE = "sr_aurum.domain.money"
_DECIMAL_TRUNCATING = frozenset({"to_integral_value", "to_integral"})


# ---------------------------------------------------------------------------
# Los escaneos
# ---------------------------------------------------------------------------


def _is_literal_number_or_text(node: ast.expr) -> bool:
    if isinstance(node, ast.Constant):
        return type(node.value) in (str, int)
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub | ast.UAdd):
        return isinstance(node.operand, ast.Constant) and type(node.operand.value) is int
    return False


def _is_domain_package(node: ast.ImportFrom) -> bool:
    """`from sr_aurum.domain import ...`, o `from . import ...` adentro de domain."""
    return (node.level == 0 and node.module == "sr_aurum.domain") or (node.level == 1 and not node.module)


def _dotted(node: ast.expr) -> str | None:
    """`a.b.c` como texto; None si no es una cadena de nombres."""
    parts = []
    while isinstance(node, ast.Attribute):
        parts.append(node.attr)
        node = node.value
    if not isinstance(node, ast.Name):
        return None
    parts.append(node.id)
    return ".".join(reversed(parts))


class _MoneyScan(ast.NodeVisitor):
    """Lo que trunca, redondea sin `Rule` o lava un float en un camino de dinero."""

    def __init__(self) -> None:
        self.hits: list[tuple[int, str]] = []
        self.math_modules: set[str] = set()
        self.decimal_modules: set[str] = set()
        self.decimal_names: set[str] = {"Decimal"}
        self.math_names: dict[str, str] = {}
        self.money_modules: set[str] = set()  # nombres ligados a sr_aurum.domain.money

    def _hit(self, node: ast.AST, rule: str) -> None:
        self.hits.append((getattr(node, "lineno", 0), rule))

    def visit_Import(self, node: ast.Import) -> None:
        for alias in node.names:
            bound = alias.asname or alias.name
            if alias.name == "math":
                self.math_modules.add(bound)
            elif alias.name == "decimal":
                self.decimal_modules.add(bound)
            elif alias.name == _MONEY_MODULE:
                self.money_modules.add(bound)  # sin `as`, el nombre ligado es el dotted completo
        self.generic_visit(node)

    def visit_ImportFrom(self, node: ast.ImportFrom) -> None:
        for alias in node.names:
            bound = alias.asname or alias.name
            if node.module == "math" and alias.name in _MATH_TRUNCATING:
                self.math_names[bound] = alias.name
                self._hit(node, f"math.{alias.name}")
            elif node.module == "decimal" and alias.name == "Decimal":
                self.decimal_names.add(bound)
            elif alias.name == "money" and _is_domain_package(node):
                self.money_modules.add(bound)
        self.generic_visit(node)

    def visit_Attribute(self, node: ast.Attribute) -> None:
        if (
            isinstance(node.value, ast.Name)
            and node.value.id in self.math_modules
            and node.attr in _MATH_TRUNCATING
        ):
            self._hit(node, f"math.{node.attr}")
        self.generic_visit(node)

    def _is_decimal_constructor(self, func: ast.expr) -> bool:
        if isinstance(func, ast.Name):
            return func.id in self.decimal_names
        return (
            isinstance(func, ast.Attribute)
            and func.attr == "Decimal"
            and isinstance(func.value, ast.Name)
            and func.value.id in self.decimal_modules
        )

    def visit_Call(self, node: ast.Call) -> None:
        func = node.func
        if isinstance(func, ast.Name) and func.id in ("float", "round", "int", "divmod"):
            self._hit(node, f"{func.id}(")
        elif isinstance(func, ast.Name) and func.id in self.math_names:
            pass  # ya contado en el import
        elif self._is_decimal_constructor(func):
            literal = not node.args or _is_literal_number_or_text(node.args[0])
            if node.keywords or len(node.args) > 1 or not literal:
                self._hit(node, "Decimal(")
        elif isinstance(func, ast.Attribute):
            if func.attr in _DECIMAL_TRUNCATING:
                self._hit(node, ".to_integral_value(")
            elif func.attr == "quantize" and _dotted(func.value) not in self.money_modules:
                self._hit(node, ".quantize(")  # el metodo de Decimal; `money.quantize` es el helper con Rule
            elif func.attr == "from_float":
                self._hit(node, "Decimal(")
        self.generic_visit(node)

    def _operator(self, node: ast.AST, op: ast.operator, left: ast.expr | None) -> None:
        if isinstance(op, ast.FloorDiv):
            self._hit(node, "//")
        elif isinstance(op, ast.Mod):
            is_formatting = (
                left is not None and isinstance(left, ast.Constant) and isinstance(left.value, str | bytes)
            )
            if not is_formatting:
                self._hit(node, "%")

    def visit_BinOp(self, node: ast.BinOp) -> None:
        self._operator(node, node.op, node.left)
        self.generic_visit(node)

    def visit_AugAssign(self, node: ast.AugAssign) -> None:
        self._operator(node, node.op, None)
        self.generic_visit(node)


def money_scan(source: str) -> list[tuple[int, str]]:
    scan = _MoneyScan()
    scan.visit(ast.parse(source))
    return scan.hits


def _handler_raises(handler: ast.ExceptHandler) -> bool:
    """Si el cuerpo del `except` vuelve a levantar (sin contar funciones definidas adentro)."""
    stack: list[ast.AST] = list(handler.body)
    while stack:
        node = stack.pop()
        if isinstance(node, ast.Raise):
            return True
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef | ast.Lambda | ast.ClassDef):
            continue
        stack.extend(ast.iter_child_nodes(node))
    return False


def _names_in(node: ast.expr) -> set[str]:
    return {n.id for n in ast.walk(node) if isinstance(n, ast.Name)} | {
        n.attr for n in ast.walk(node) if isinstance(n, ast.Attribute)
    }


def bare_except_scan(source: str) -> list[tuple[int, str]]:
    hits = []
    for node in ast.walk(ast.parse(source)):
        if not isinstance(node, ast.ExceptHandler):
            continue
        if node.type is None:
            hits.append((node.lineno, "except:"))
        elif _names_in(node.type) & {"Exception", "BaseException"} and not _handler_raises(node):
            hits.append((node.lineno, "except Exception sin re-raise"))
    return hits


def _imported_modules(tree: ast.AST) -> list[tuple[int, str, int]]:
    """(linea, modulo, nivel relativo) de cada import."""
    found = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            found.extend((node.lineno, alias.name, 0) for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            found.append((node.lineno, node.module or "", node.level))
    return found


def domain_import_scan(source: str) -> list[tuple[int, str]]:
    """Imports del proyecto que no son de `sr_aurum.domain`. Relativo: solo dentro del paquete (nivel 1)."""
    hits = []
    for line, module, level in _imported_modules(ast.parse(source)):
        if level >= 2:
            hits.append((line, "." * level + module))
        elif level == 0 and (module == "sr_aurum" or module.startswith("sr_aurum.")):
            if not (module == "sr_aurum.domain" or module.startswith("sr_aurum.domain.")):
                hits.append((line, module))
    return hits


def _package_files(packages: tuple[str, ...]) -> list[tuple[str, Path]]:
    files = []
    for pkg in packages:
        for p in sorted((SRC / pkg).rglob("*.py")):
            if "__pycache__" not in p.parts:
                files.append((p.relative_to(SRC).as_posix(), p))
    return files


# ---------------------------------------------------------------------------
# Autopruebas de los escaneos
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "source, rule",
    [
        ("x = float(y)", "float("),
        ("x = Decimal(y)", "Decimal("),
        ("x = Decimal(0.1)", "Decimal("),
        ("x = Decimal(str(y))", "Decimal("),
        ("import decimal\nx = decimal.Decimal(y)", "Decimal("),
        ("from decimal import Decimal as Dec\nx = Dec(y)", "Decimal("),
        ("x = Decimal.from_float(y)", "Decimal("),
        ("x = round(y, 2)", "round("),
        ("x = int(y * 10**8)", "int("),
        ("x = a // b", "//"),
        ("x //= 2", "//"),
        ("x = a % b", "%"),
        ("x %= 2", "%"),
        ("x = divmod(a, b)", "divmod("),
        ("import math\nx = math.floor(y)", "math.floor"),
        ("import math\nx = math.ceil(y)", "math.ceil"),
        ("import math as m\nx = m.trunc(y)", "math.trunc"),
        ("from math import floor\nx = floor(y)", "math.floor"),
        ("import math\nf = math.floor", "math.floor"),
        ("x = y.to_integral_value()", ".to_integral_value("),
        ("x = y.to_integral()", ".to_integral_value("),
        ("x = y.quantize(step)", ".quantize("),
        ("x = money.quantize(a, step)", ".quantize("),  # `money` sin import: no se sabe que es
        ("from sr_aurum.domain import money\nx = y.quantize(step)", ".quantize("),
    ],
)
def test_money_scan_sees_each_forbidden_form(source, rule):
    assert rule in {r for _, r in money_scan(source)}


@pytest.mark.parametrize(
    "source",
    [
        'x = Decimal("0.1")',
        "x = Decimal(3)",
        "x = Decimal(-1)",
        "x = Decimal()",
        'msg = "%s de %s" % (a, b)',
        'msg = f"{a}"',
        "x = a / b",
        # El helper con Rule, no el metodo de Decimal, por cualquiera de los imports del modulo.
        "from sr_aurum.domain import money\nx = money.quantize(a, step, Rule.QTY)",
        "from sr_aurum.domain import money as m\nx = m.quantize(a, step, Rule.QTY)",
        "import sr_aurum.domain.money\nx = sr_aurum.domain.money.quantize(a, step, Rule.QTY)",
        "import sr_aurum.domain.money as mn\nx = mn.quantize(a, step, Rule.QTY)",
        "from . import money\nx = money.quantize(a, step, Rule.QTY)",
        "from sr_aurum.domain.money import quantize\nx = quantize(a, step, Rule.QTY)",
        "import math\nx = math.isfinite(y)",
        "x = type(y) is int",
    ],
)
def test_money_scan_lets_the_allowed_forms_pass(source):
    assert money_scan(source) == []


@pytest.mark.parametrize(
    "source, flagged",
    [
        ("try:\n    f()\nexcept:\n    pass", True),
        ("try:\n    f()\nexcept:\n    raise", True),
        ("try:\n    f()\nexcept Exception:\n    pass", True),
        ("try:\n    f()\nexcept BaseException:\n    log()", True),
        ("try:\n    f()\nexcept (ValueError, Exception) as e:\n    x = e", True),
        ("try:\n    f()\nexcept Exception:\n    def g():\n        raise\n    g", True),
        ("try:\n    f()\nexcept Exception:\n    rollback()\n    raise", False),
        ("try:\n    f()\nexcept Exception as e:\n    raise MoneyError('x') from e", False),
        ("try:\n    f()\nexcept KeyError:\n    pass", False),
    ],
)
def test_bare_except_scan_sees_swallowing_handlers(source, flagged):
    assert bool(bare_except_scan(source)) is flagged


@pytest.mark.parametrize(
    "source, flagged",
    [
        ("from sr_aurum.data.timeframes import timeframe_ms", True),
        ("import sr_aurum.data.candles", True),
        ("from sr_aurum import data", True),
        ("from .. import data", True),
        ("from ..data import candles", True),
        ("from sr_aurum.domain.money import Amount", False),
        ("from sr_aurum.domain import money", False),
        ("from .money import Amount", False),
        ("import numpy as np\nimport pandas as pd", False),
    ],
)
def test_domain_import_scan(source, flagged):
    assert bool(domain_import_scan(source)) is flagged


# ---------------------------------------------------------------------------
# Los escaneos sobre el codigo
# ---------------------------------------------------------------------------


def test_money_packages_exist():
    for pkg in MONEY_PACKAGES:
        assert (SRC / pkg / "__init__.py").is_file(), f"falta el paquete sr_aurum.{pkg}"


def test_no_float_in_money_paths():
    hits = []
    for rel, path in _package_files(MONEY_PACKAGES):
        if rel in FLOAT_BORDER or rel in EXEMPT_ALL:
            continue
        exempt = EXEMPT_RULES.get(rel, frozenset())
        for line, rule in money_scan(path.read_text(encoding="utf-8")):
            if rule not in exempt:
                hits.append(f"{rel}:{line}: {rule}")
    assert hits == [], "conversion o redondeo fuera de domain/money.py:\n" + "\n".join(hits)


def test_no_bare_except_in_money_packages():
    hits = [
        f"{rel}:{line}: {what}"
        for rel, path in _package_files(MONEY_PACKAGES)
        for line, what in bare_except_scan(path.read_text(encoding="utf-8"))
    ]
    assert hits == [], "except que se traga errores en un paquete de dinero:\n" + "\n".join(hits)


def test_domain_imports_nothing_from_the_project():
    files = _package_files(("domain",))
    assert files, "domain sin modulos: el escaneo no veria nada"
    hits = [
        f"{rel}:{line}: {module}"
        for rel, path in files
        for line, module in domain_import_scan(path.read_text(encoding="utf-8"))
    ]
    assert hits == [], "domain importa del proyecto:\n" + "\n".join(hits)


def test_config_number_is_only_used_by_config():
    """D16: `from_config_number` es la unica puerta de un float a dinero, y solo la usa `sr_aurum.config`."""
    pattern = re.compile(r"\bfrom_config_number\b")
    hits = []
    for path in sorted(SRC.rglob("*.py")):
        rel = path.relative_to(SRC).as_posix()
        if rel.startswith("config/") or rel == "domain/money.py" or "__pycache__" in path.parts:
            continue
        for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
            if pattern.search(line):
                hits.append(f"{rel}:{n}")
    assert hits == [], "from_config_number fuera de sr_aurum.config:\n" + "\n".join(hits)


def test_money_scale_matches_the_store():
    assert 10**8 == SCALE
    assert from_scaled(SCALE) == Decimal(1)
    assert from_scaled(1) == Decimal("1E-8")
    assert to_scaled(Decimal(1)) == SCALE
