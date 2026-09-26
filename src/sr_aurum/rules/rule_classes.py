"""
Arbol de reglas: operadores (and/or) + hojas tipadas, resueltos una sola vez.

Diseno
------
Una estrategia describe sus condiciones de entrada y salida como un arbol JSON
de operadores y hojas. `prepare_rule_cache()` lo resuelve UNA vez a un arbol de
Singletons y, en la misma pasada, acumula que indicadores hay que calcular
(pipeline_acc) y cuantas velas de calentamiento hace falta (warmup_acc).
El hot path solo evalua: `rule.evaluate(detail, dfs, base_tf)`.

Estructura del arbol pre-resuelto:
    operadores : (rule_singleton, [(child_rule, child_cfg), ...])
    hojas      : (rule_singleton, {"timeframe": "1h", <params>, "_cols": {...}})

Ejemplo AND -> [OR -> [rsi, rsi], ema_cross]:
    (and_rule, [
        (or_rule, [
            (rsi_oversold, {"timeframe": "1h",  "rsi_period": 6,  "rsi_os": 30,
                            "_cols": {"rsi": "rsi_6"}}),
            (rsi_oversold, {"timeframe": "15m", "rsi_period": 21, "rsi_os": 40,
                            "_cols": {"rsi": "rsi_21"}}),
        ]),
        (ema_cross_up, {"timeframe": "4h", "ema_fast": 9, "ema_slow": 21,
                        "_cols": {"ema_fast": "ema_9", "ema_slow": "ema_21"}}),
    ])

La evaluacion es polimorfica: no hay `isinstance` ni dispatch por string en
ningun lado. Un operador nuevo es una subclase de OperatorRule y nada mas.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Callable, Iterable
from enum import Enum
from functools import reduce
from operator import and_, or_
from typing import Any

import pandas as pd

from sr_aurum.data.timeframes import TIMEFRAMES

# Registro de Singletons: una instancia por tipo de regla. Los plugins se
# registran solos al importarse (ver __init__.py).
RULES_SINGLETONS: dict[str, Rule] = {}

# Dispatch dinamico kind -> _calc_* (matematica del indicador). Cada plugin
# registra su calculo al importarse; populate_indicators resuelve por aca.
# Contrato: _calc_*(df, spec) -> dict[rol, pd.Series] con los roles canonicos.
INDICATOR_CALC_CATALOG: dict[str, Callable[[pd.DataFrame, dict], dict[str, pd.Series]]] = {}


class RuleCategory(Enum):
    TREND = "trend"
    OSCILLATOR = "oscillator"
    VOLATILITY = "volatility"
    VOLUME = "volume"


def _align_to_base(series: pd.Series, base_index: pd.Index, timeframe: str) -> pd.Series:
    """
    Proyecta una Series booleana de un TF superior sobre el indice base.

    Semantica multi-timeframe (decision de diseno): la vela superior etiquetada
    `L` (por su open) cierra en `L + dur`, y recien se usa en las velas base
    con etiqueta `t >= L + dur`. Una vela de 4h de las 00:00 se ve desde la
    vela base de las 04:00.

    Se alinea por hora de cierre, no por fila (`shift(1)`): el resultado no
    depende de que la vela superior en formacion este o no en el frame. El
    resampleo la descarta (solo entrega velas cerradas); con `shift(1)`, live
    (donde la vela evaluada siempre cae en un bucket en formacion) veia una
    vela superior mas atrasado que el backtest.

    Cubierto por tests/test_rules_tree.py::test_mtf_alignment_no_lookahead y
    ::test_alignment_ignores_the_forming_bucket.
    """
    tf = TIMEFRAMES.get(timeframe)
    if tf is None:
        raise KeyError(f"Timeframe desconocido para alinear: {timeframe!r}.")
    if tf.ms is None:
        raise ValueError(
            f"Alineacion MTF no soportada para {timeframe!r}: la duracion es variable "
            "y la hora de cierre no es etiqueta + constante."
        )
    available_at = series.index + pd.Timedelta(milliseconds=tf.ms)
    aligned = pd.Series(series.to_numpy(), index=available_at).reindex(base_index, method="ffill")
    return aligned.fillna(False).astype(bool)


# ---------------------------------------------------------------------------
# Clase base abstracta
# ---------------------------------------------------------------------------


class Rule(ABC):
    __slots__ = ()

    @abstractmethod
    def evaluate(self, detail: Any, dfs: dict[str, pd.DataFrame], base_tf: str) -> pd.Series:
        """
        Evalua el nodo del arbol pre-resuelto y retorna una Series booleana
        alineada al indice de dfs[base_tf].

        detail : lista de hijos (operadores) o cfg del nodo (hojas) — la
                 segunda posicion de la tupla del arbol pre-resuelto.
        """

    @abstractmethod
    def prepare_rule_cache(self, json_node: dict, pipeline_acc: dict, warmup_acc: dict, seen: set) -> tuple:
        """
        Pre-resuelve el nodo JSON a su forma runtime (tupla del arbol) y
        acumula requerimientos de pipeline y warmup.

        No muta `json_node`: la config cruda es la fuente de verdad (YAML
        versionado) y tiene que poder re-serializarse igual que entro.
        """

    @abstractmethod
    def required_for_validation(self) -> list[str]:
        """Parametros obligatorios que debe tener el config de la regla."""

    @abstractmethod
    def describe(self, detail: Any, indent: int = 0) -> str:
        """Representacion legible del subarbol (debug/desarrollo)."""


# ---------------------------------------------------------------------------
# OperatorRule — nodos internos del arbol (and, or)
# ---------------------------------------------------------------------------


class OperatorRule(Rule):
    __slots__ = ("name",)

    def __init__(self, name: str) -> None:
        self.name = name
        RULES_SINGLETONS[name] = self

    def evaluate(self, detail: list, dfs: dict[str, pd.DataFrame], base_tf: str) -> pd.Series:
        return self._combine(
            child_rule.evaluate(child_detail, dfs, base_tf) for child_rule, child_detail in detail
        )

    @abstractmethod
    def _combine(self, results: Iterable[pd.Series]) -> pd.Series:
        """Combina las Series booleanas de los hijos (ya alineadas al base_tf)."""

    def prepare_rule_cache(self, json_node: dict, pipeline_acc: dict, warmup_acc: dict, seen: set) -> tuple:
        raw_children = json_node.get("children")
        if not raw_children:
            # reduce() sobre vacio explota con un TypeError sin contexto; un
            # operador sin hijos casi siempre es un YAML mal indentado.
            raise ValueError(
                f"El operador '{self.name}' no tiene hijos. "
                f"Todo nodo '{self.name}' necesita al menos un 'children'."
            )

        children = []
        for child in raw_children:
            child_name = child.get("rule")
            if child_name not in RULES_SINGLETONS:
                raise KeyError(f"Regla desconocida: {child_name!r}. Registradas: {sorted(RULES_SINGLETONS)}.")
            children.append(
                RULES_SINGLETONS[child_name].prepare_rule_cache(child, pipeline_acc, warmup_acc, seen)
            )
        return (self, children)

    def required_for_validation(self) -> list[str]:
        return []

    def describe(self, detail: list, indent: int = 0) -> str:
        lines = [" " * indent + f"[{self.name}]"]
        lines += [child_rule.describe(child_detail, indent + 2) for child_rule, child_detail in detail]
        return "\n".join(lines)

    def __repr__(self) -> str:
        return f"{self.__class__.__name__}(name={self.name!r})"


class AndRule(OperatorRule):
    __slots__ = ()

    def __init__(self) -> None:
        super().__init__("and")

    def _combine(self, results: Iterable[pd.Series]) -> pd.Series:
        return reduce(and_, results)


class OrRule(OperatorRule):
    __slots__ = ()

    def __init__(self) -> None:
        super().__init__("or")

    def _combine(self, results: Iterable[pd.Series]) -> pd.Series:
        return reduce(or_, results)


# ---------------------------------------------------------------------------
# ExplicitRule — hojas del arbol
# ---------------------------------------------------------------------------


class ExplicitRule(Rule, ABC):
    """
    Base de las hojas del arbol de decision.

    name        : identificador unico (clave en RULES_SINGLETONS).
    category    : RuleCategory, para agrupacion y documentacion.
    eval_func   : logica de la regla — recibe df y cfg, retorna pd.Series(bool).
    param_keys  : claves obligatorias del config de esta regla (validacion).
    """

    __slots__ = ("name", "category", "_eval_func", "_param_keys")

    def __init__(
        self,
        name: str,
        category: RuleCategory,
        eval_func: Callable[[pd.DataFrame, dict], pd.Series],
        param_keys: list[str],
    ) -> None:
        self.name = name
        self.category = category
        self._eval_func = eval_func
        self._param_keys = set(param_keys)
        RULES_SINGLETONS[name] = self

    def evaluate(self, detail: dict, dfs: dict[str, pd.DataFrame], base_tf: str) -> pd.Series:
        series = self.is_approved(dfs, detail)
        if detail["timeframe"] == base_tf:
            return series.fillna(False).astype(bool)
        return _align_to_base(series, dfs[base_tf].index, detail["timeframe"])

    def is_approved(self, dfs: dict[str, pd.DataFrame], rule_config: dict) -> pd.Series:
        """Evalua la regla en su propio timeframe, sin alineacion MTF."""
        return self._eval_func(dfs[rule_config["timeframe"]], rule_config)

    def required_for_validation(self) -> list[str]:
        return sorted(self._param_keys)

    def _validated_params(self, json_node: dict) -> dict:
        """Extrae y valida los params del nodo. No muta el nodo."""
        params = json_node.get("params")
        if params is None:
            raise ValueError(f"La regla '{self.name}' necesita un bloque 'params'.")
        missing = sorted(self._param_keys - set(params))
        if missing:
            raise ValueError(
                f"La regla '{self.name}' requiere los parametros {missing}, recibidos: {sorted(params)}."
            )
        return dict(params)

    def describe(self, detail: dict, indent: int = 0) -> str:
        shown = {k: v for k, v in detail.items() if k != "_cols"}
        return " " * indent + f"{self.name}  cfg={shown}"

    def __repr__(self) -> str:
        return f"{self.__class__.__name__}(name={self.name!r}, category={self.category.value})"


# ---------------------------------------------------------------------------
# IndicatorRule — hoja que depende de indicadores tecnicos
# ---------------------------------------------------------------------------


class IndicatorRule(ExplicitRule):
    """
    Hoja que depende de indicadores tecnicos y por lo tanto de warmup.

    Hereda de ExplicitRule (ver alli name, category, eval_func, param_keys).

    pipeline_indicators_func : declara que indicadores necesita y con que params.
        lambda cfg: [{"kind": "rsi", "timeframe": cfg["timeframe"],
                      "period": cfg["rsi_period"], "cols": {"rsi": "rsi_14"}}]
    warmup_func : velas de calentamiento que necesita la regla.
        lambda cfg: cfg["rsi_period"] * 7
    """

    __slots__ = ("_pipeline_indicators_func", "_warmup_func")

    def __init__(
        self,
        name: str,
        category: RuleCategory,
        eval_func: Callable[[pd.DataFrame, dict], pd.Series],
        pipeline_indicators_func: Callable[[dict], list[dict]],
        warmup_func: Callable[[dict], int],
        param_keys: list[str],
    ) -> None:
        self._pipeline_indicators_func = pipeline_indicators_func
        self._warmup_func = warmup_func
        super().__init__(name, category, eval_func, param_keys)

    def prepare_rule_cache(self, json_node: dict, pipeline_acc: dict, warmup_acc: dict, seen: set) -> tuple:
        params = self._validated_params(json_node)
        tf = params["timeframe"]
        merged_cols: dict[str, str] = {}

        for spec in self._pipeline_indicators_func(params):
            merged_cols.update(spec["cols"])
            kind = spec["kind"]
            key = (
                tf,
                kind,
                tuple(sorted((k, spec[k]) for k in spec if k not in ("kind", "timeframe", "cols"))),
            )
            if key not in seen:
                seen.add(key)
                entry = {k: v for k, v in spec.items() if k not in ("kind", "timeframe")}
                pipeline_acc.setdefault(tf, {}).setdefault(kind, []).append(entry)

        cfg = {**params, "_cols": merged_cols}
        warmup_acc[tf] = max(warmup_acc.get(tf, 0), int(self._warmup_func(cfg)))
        return (self, cfg)


# ---------------------------------------------------------------------------
# Singletons de operadores — se auto-registran al instanciar
# ---------------------------------------------------------------------------

and_rule = AndRule()
or_rule = OrRule()


def evaluate_tree(entry: tuple, dfs: dict[str, pd.DataFrame], base_tf: str) -> pd.Series:
    """
    Evalua un arbol pre-resuelto (salida de config.resolve).

    entry   : (rule_singleton, children_list | leaf_cfg)
    dfs     : { timeframe: DataFrame con las columnas de indicadores ya pobladas }
    base_tf : timeframe mas granular — el indice del resultado.

    Cada hoja evalua en su propio TF y se alinea al base_tf con la ultima vela
    CERRADA del TF superior (ver _align_to_base). Requiere que todos los
    DataFrames tengan DatetimeIndex comparables, con las velas etiquetadas por
    open time (convencion de Binance/ccxt).

    Retorna pd.Series booleana indexada como dfs[base_tf].
    """
    rule, detail = entry
    return rule.evaluate(detail, dfs, base_tf)
