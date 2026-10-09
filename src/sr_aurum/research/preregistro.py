"""
Pre-registro del exploratorio: carga `config/research/exploratorio.yaml` y arma
las corridas de cada etapa.

ALCANCE
-------
`docs/research/EXPLORATORIO_DISENO.md`, seccion 1 (familias, grillas,
ventanas, costos, validacion cruzada), los umbrales de la seccion 5 y los
contratos de la seccion 2.1 (`research/preregistro.py (10)` y su extension para
la tanda 2). No carga velas ni series ni decide nada: lee el YAML, valida que
cumpla el pre-registro y arma `Run`s. Los scripts cargan los datos de cada
`Run` por `research/holdout.py` y corren el motor.

SIN DEFAULTS
------------
Todo lo que es pre-registro (familias, grillas, ventanas, costos, umbrales,
instrumentos, listas) sale del YAML. Una clave de mas o una que falta es
`ValueError`, como en `holdout.py`. El corte del holdout no se repite en el
YAML: se lee de `holdout.yaml` (`HOLDOUT_PATH`), y ninguna ventana lo cruza.

PLANTILLAS
----------
Los arboles de cada familia son plantillas sobre los parametros de la grilla:
el string `"$X"` es el valor del parametro (o del campo de un eje compuesto)
`X`, y `"100-$X"` es 100 menos ese valor (el espejo del RSI de H4). Ningun otro
string con `$` es valido, y cada variante tiene que usar todos los parametros
de la grilla (un parametro sin uso seria un eje inerte por construccion).

VENTANAS
--------
- descubrimiento: `[carga, corte_interno)`, trades desde `desde` (1.1, 1.3).
- verificacion: `[carga, fin)`, trades desde `corte_interno`. Se carga desde la
  primera vela de la serie, asi los indicadores en el corte son los mismos que
  veria una corrida continua y el warmup de toda celda queda adentro.
- chicas: `[inicio, fin)`, trades desde `inicio` mas el warmup del centro, en
  velas (el perpetuo no tiene huecos). Mientras falte `inicio` en el YAML
  (paso 10, segundo commit, en la PC), `runs("chicas", ...)` es `ValueError`.
  Una chica tiene ventana operable si `inicio + warmup del centro < fin` (queda
  al menos una vela que puede abrir); `small_windows` lo dice por chica (paso
  15b). `runs("chicas", ...)` se niega a armar la etapa si alguna no la tiene.
- crossval: `[carga, fin)`, con `carga` (`validacion_cruzada.carga`) anterior a
  toda serie: se carga la serie entera hasta el corte. El pre-registro fija la
  regla, no la fecha (opcion A de Santi, paso 10b): en estas series diarias de
  dias habiles el warmup en barras no se traduce a una fecha sin mirar la
  serie, asi que el `Run` trae `trade_start=None` y `warmup_bars` = el warmup
  del centro en velas de la base, y quien corre opera desde la vela numero
  `warmup_bars` (contando desde 0) de lo cargado en la base. Es la unica etapa
  asi; las demas traen `trade_start` fecha y `warmup_bars=None`.

Al cargar se verifica, para cada (familia, instrumento de busqueda), que
`carga + warmup de la peor celda <= desde < corte_interno < fin <= corte`, con
el warmup de la peor celda de las dos variantes (en barras de calendario: en las
series diarias de dias habiles es una condicion necesaria, no la cuenta exacta).

Fuera de 2.1 (aditivo, lo necesita el reporte): `crossval_family`,
`crossval_series`, `currencies` (alias `crossval_currencies`),
`crossval_min_trades` y `small_windows` (paso 15b, seccion 6 del plan); en
`Run`, `warmup_bars`.
"""

from __future__ import annotations

import dataclasses
import itertools
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Final, Literal

import pandas as pd
import yaml
from pydantic import BaseModel, ConfigDict, Field, StrictFloat, StrictInt, ValidationError, field_validator

from sr_aurum.backtest.position import CostSpec
from sr_aurum.config.loader import resolve
from sr_aurum.config.schema import StrategySpec
from sr_aurum.data.timeframes import timeframe_ms
from sr_aurum.research.decision import FAMILIAS, VARIANTES, Thresholds
from sr_aurum.research.holdout import HOLDOUT_PATH, load_holdout
from sr_aurum.research.plateau import Cell, Grid

__all__ = ["ETAPAS", "Preregistro", "Run", "load_preregistro"]

ETAPAS: Final = ("descubrimiento", "verificacion", "chicas", "crossval")
# Etapas que reciben las celdas a correr, y si son solo el centro (una por variante).
_CELLS_REQUIRED: Final = {"verificacion": False, "chicas": True, "crossval": True}

_NAME_RE: Final = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
_PLACEHOLDER_RE: Final = re.compile(r"^\$([A-Za-z_][A-Za-z0-9_]*)$")
_MIRROR_RE: Final = re.compile(r"^([0-9]+)-\$([A-Za-z_][A-Za-z0-9_]*)$")
_MARKET_SOURCES: Final = frozenset({"spot", "usdm_perp"})
_EXTERNAL_SOURCES: Final = frozenset({"stooq", "fred"})
_SERIES_RE: Final = re.compile(r"^([a-z_]+):(\S+)$")


# ---------------------------------------------------------------------------
# Esquema del YAML
# ---------------------------------------------------------------------------


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


def _utc(v: object) -> pd.Timestamp:
    """Fecha y hora con zona UTC explicita (sufijo Z). Una fecha sola o sin zona es error."""
    if isinstance(v, str):
        try:
            v = datetime.fromisoformat(v.strip())
        except ValueError:
            raise ValueError(f"{v!r} no es una fecha y hora ISO 8601") from None
    if not isinstance(v, datetime):
        raise ValueError(f"{v!r}: se espera fecha y hora con zona UTC explicita (sufijo Z)")
    if v.tzinfo is None or v.utcoffset() != timedelta(0):
        raise ValueError(f"{v.isoformat()}: la zona tiene que ser UTC explicita (sufijo Z)")
    return pd.Timestamp(v).tz_convert("UTC")


class _Costo(_Strict):
    fee_pct: StrictFloat = Field(ge=0.0, lt=1.0)
    slippage_pct: StrictFloat = Field(ge=0.0, lt=1.0)


class _Costos(_Strict):
    base: _Costo
    sensibilidad: _Costo


class _Mercados(_Strict):
    long: Literal["spot", "usdm_perp"]
    both: Literal["usdm_perp"]  # largo y corto necesita un perpetuo (schema)


class _Instrumento(_Strict):
    serie_precio: str
    serie_funding: str | None
    asset: str = Field(min_length=1)
    quote: str = Field(min_length=1)
    market: _Mercados
    on_gap: Literal["raise", "allow"]

    @field_validator("serie_precio")
    @classmethod
    def _precio(cls, v: str) -> str:
        m = _SERIES_RE.match(v)
        if m is None or m.group(1) not in _MARKET_SOURCES | _EXTERNAL_SOURCES:
            raise ValueError(
                f"serie_precio {v!r}: se espera '<venue>:<SYMBOL>' ({sorted(_MARKET_SOURCES)}) "
                f"o '<source>:<symbol>' ({sorted(_EXTERNAL_SOURCES)})"
            )
        return v

    @field_validator("serie_funding")
    @classmethod
    def _funding(cls, v: str | None) -> str | None:
        if v is not None:
            m = _SERIES_RE.match(v)
            if m is None or m.group(1) != "usdm_perp":
                raise ValueError(f"serie_funding {v!r}: se espera 'usdm_perp:<SYMBOL>' o null")
        return v


class _Eje(_Strict):
    nombre: str
    campos: tuple[str, ...] | None = None  # solo en un eje compuesto (la terna del MACD)
    valores: tuple[Any, ...] = Field(min_length=2)


class _Ventana(_Strict):
    carga: datetime
    desde: datetime

    @field_validator("carga", "desde", mode="before")
    @classmethod
    def _fecha(cls, v: object) -> datetime:
        return _utc(v).to_pydatetime()


class _Lado(_Strict):
    abre: dict
    cierra: dict


class _Familia(_Strict):
    grilla: tuple[_Eje, ...] = Field(min_length=1)
    busqueda: tuple[str, ...] = Field(min_length=1)
    corte_interno: datetime
    ventanas: dict[str, _Ventana]
    riesgo: dict
    largo: _Lado
    corto: _Lado

    @field_validator("corte_interno", mode="before")
    @classmethod
    def _fecha(cls, v: object) -> datetime:
        return _utc(v).to_pydatetime()


class _Chicas(_Strict):
    instrumentos: tuple[str, ...] = Field(min_length=1)
    inicio: dict[str, datetime | None]

    @field_validator("inicio", mode="before")
    @classmethod
    def _inicio(cls, v: object) -> object:
        if isinstance(v, Mapping):
            return {k: None if d is None else _utc(d).to_pydatetime() for k, d in v.items()}
        return v


class _Crossval(_Strict):
    familia: str
    min_trades: StrictInt = Field(ge=1)
    series: tuple[str, ...] = Field(min_length=1)
    monedas: tuple[str, ...]
    carga: datetime  # anterior a toda serie: la primera barra real la da la serie (docstring del modulo)

    @field_validator("carga", mode="before")
    @classmethod
    def _fecha(cls, v: object) -> datetime:
        return _utc(v).to_pydatetime()


class _Yaml(_Strict):
    fin: datetime
    costos: _Costos
    umbrales: dict[str, Any]
    instrumentos: dict[str, _Instrumento]
    no_funding: tuple[str, ...]
    familias: dict[str, _Familia]
    chicas: _Chicas
    validacion_cruzada: _Crossval

    @field_validator("fin", mode="before")
    @classmethod
    def _fecha(cls, v: object) -> datetime:
        return _utc(v).to_pydatetime()


# ---------------------------------------------------------------------------
# Plantillas
# ---------------------------------------------------------------------------


def _render(node: Any, values: Mapping[str, Any], used: set[str], where: str) -> Any:
    """Copia de `node` con los placeholders reemplazados; anota en `used` los nombres usados."""
    if isinstance(node, Mapping):
        return {k: _render(v, values, used, f"{where}.{k}") for k, v in node.items()}
    if isinstance(node, list):
        return [_render(v, values, used, f"{where}[{i}]") for i, v in enumerate(node)]
    if isinstance(node, str) and "$" in node:
        m = _PLACEHOLDER_RE.match(node)
        if m is not None:
            name, mirror = m.group(1), None
        else:
            m = _MIRROR_RE.match(node)
            if m is None:
                raise ValueError(f"{where}: plantilla invalida {node!r} (se acepta '$X' o '100-$X')")
            mirror, name = int(m.group(1)), m.group(2)
        if name not in values:
            raise ValueError(f"{where}: {node!r} nombra {name!r}, que no es parametro de la grilla")
        used.add(name)
        value = values[name]
        return value if mirror is None else mirror - value
    return node


@dataclass(frozen=True)
class _Axis:
    nombre: str
    campos: tuple[str, ...] | None
    valores: tuple[Any, ...]


def _scalar(where: str, v: object) -> int | float:
    if isinstance(v, bool) or not isinstance(v, int | float):
        raise ValueError(f"{where}: {v!r} no es un numero")
    return v


def _axis(familia: str, eje: _Eje) -> _Axis:
    where = f"familias.{familia}.grilla.{eje.nombre}"
    if not _NAME_RE.match(eje.nombre):
        raise ValueError(f"{where}: nombre de parametro invalido")
    if eje.campos is None:
        valores = tuple(_scalar(where, v) for v in eje.valores)
    else:
        if len(eje.campos) < 2 or not all(_NAME_RE.match(c) for c in eje.campos):
            raise ValueError(f"{where}: campos invalidos {eje.campos!r}")
        valores = []
        for v in eje.valores:
            if not isinstance(v, list | tuple) or len(v) != len(eje.campos):
                raise ValueError(f"{where}: {v!r} no tiene los campos {eje.campos!r}")
            valores.append(tuple(_scalar(where, x) for x in v))
        valores = tuple(valores)
    if len(set(valores)) != len(valores):
        raise ValueError(f"{where}: valores repetidos {valores!r}")
    return _Axis(eje.nombre, eje.campos, valores)


# ---------------------------------------------------------------------------
# Run
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Run:
    """
    Una corrida pre-registrada (seccion 2.1). `params`: {parametro: valor}.
    `ventana`: (inicio, fin), el rango [inicio, fin) que se carga, warmup
    incluido, en `pd.Timestamp` UTC; fin <= corte. `trade_start`: primera vela
    que puede abrir (M6), o None en crossval. `serie_precio`: "<venue>:<SYMBOL>"
    o "<source>:<symbol>"; `serie_funding`: "usdm_perp:<SYMBOL>" o None
    (instrumento en `no_funding`). `on_gap`: "raise" o "allow" (1.5).
    `warmup_bars`: solo en crossval (con `trade_start=None`): se opera desde la
    vela numero `warmup_bars` (contando desde 0) de lo cargado en la base, que
    resuelve quien corre (paso 10b). Uno y solo uno de `trade_start` y
    `warmup_bars` es None; si no, `ValueError`.
    """

    familia: str
    variante: str
    params: dict
    instrumento: str
    spec: StrategySpec
    ventana: tuple[pd.Timestamp, pd.Timestamp]
    trade_start: pd.Timestamp | None
    etapa: str
    cell: Cell
    base_tf: str
    serie_precio: str
    serie_funding: str | None
    on_gap: str
    warmup_bars: int | None = None

    def __post_init__(self) -> None:
        if (self.trade_start is None) == (self.warmup_bars is None):
            raise ValueError(
                f"{self.spec.strategy_id} ({self.etapa}): trade_start {self.trade_start} y warmup_bars "
                f"{self.warmup_bars}: uno y solo uno tiene que ser None"
            )
        if self.warmup_bars is not None and (
            isinstance(self.warmup_bars, bool)
            or not isinstance(self.warmup_bars, int)
            or self.warmup_bars < 1
        ):
            raise ValueError(
                f"{self.spec.strategy_id}: warmup_bars {self.warmup_bars!r} no es un entero >= 1"
            )


@dataclass(frozen=True)
class _Template:
    """Una celda de una variante, ya resuelta: los arboles y el riesgo con sus valores."""

    params: dict
    trees: dict
    riesgo: dict
    base_tf: str
    warmup: pd.Timedelta  # el mayor, entre timeframes, de velas de warmup por duracion
    warmup_reqs: dict  # {timeframe: velas de warmup}, el de `resolve`


def _fmt(value: Any) -> str:
    if isinstance(value, tuple):
        return "-".join(_fmt(v) for v in value)
    return repr(value)


def _normalize_cell(cell: object) -> Cell:
    """Una celda que llega de JSON trae listas: la terna del MACD vuelve a ser tupla."""
    if not isinstance(cell, list | tuple):
        raise ValueError(f"una celda es una tupla de valores: {cell!r}")
    return tuple(tuple(v) if isinstance(v, list) else v for v in cell)


# ---------------------------------------------------------------------------
# Preregistro
# ---------------------------------------------------------------------------


class Preregistro:
    """
    El pre-registro cargado. Se arma con `load_preregistro`; no se modifica.

    thresholds        : `decision.Thresholds` con los numeros del YAML.
    cost              : costo por lado (15 bps); cost_sensitivity: 30 bps.
    families          : ("H1", ..., "H7").
    no_funding        : instrumentos que aceptan una serie de funding vacia.
    crossval_family   : la familia de la validacion cruzada ("H1").
    crossval_series   : las 13 series de validacion cruzada de H1, en orden.
    currencies        : las que son monedas (un voto en la segunda cuenta);
                        `crossval_currencies` es el mismo conjunto.
    crossval_min_trades : trades para que una serie de validacion cruzada cuente.
    """

    def __init__(self, raw: _Yaml, cutoff: pd.Timestamp) -> None:
        self._raw = raw
        self._cutoff = cutoff
        self._fin = pd.Timestamp(raw.fin)
        self.thresholds = _thresholds(raw.umbrales)
        self.cost = CostSpec(raw.costos.base.fee_pct, raw.costos.base.slippage_pct)
        self.cost_sensitivity = CostSpec(
            raw.costos.sensibilidad.fee_pct, raw.costos.sensibilidad.slippage_pct
        )
        self.families: tuple[str, ...] = tuple(raw.familias)
        self.no_funding: frozenset[str] = frozenset(raw.no_funding)
        self.crossval_family: str = raw.validacion_cruzada.familia
        self.crossval_series: tuple[str, ...] = raw.validacion_cruzada.series
        self.currencies: frozenset[str] = frozenset(raw.validacion_cruzada.monedas)
        self.crossval_currencies: frozenset[str] = self.currencies
        self.crossval_min_trades: int = raw.validacion_cruzada.min_trades
        self._axes = {f: tuple(_axis(f, e) for e in raw.familias[f].grilla) for f in self.families}
        self._templates: dict[tuple[str, str, Cell], _Template] = {}

    # --- Consultas (2.1) ------------------------------------------------------------------------

    def _family(self, familia: str) -> _Familia:
        if familia not in self._raw.familias:
            raise ValueError(f"familia {familia!r} no es una de {self.families}")
        return self._raw.familias[familia]

    def grid(self, familia: str) -> Grid:
        """{parametro: (valores en orden)}, el `Grid` de `plateau.py`."""
        self._family(familia)
        return {a.nombre: a.valores for a in self._axes[familia]}

    def search_instruments(self, familia: str) -> tuple[str, ...]:
        """Instrumentos de busqueda en el orden de 1.3; el primero manda el corte interno."""
        return self._family(familia).busqueda

    def inner_cut(self, familia: str) -> pd.Timestamp:
        """Corte interno comun de la familia (1.1)."""
        return pd.Timestamp(self._family(familia).corte_interno)

    def cells(self, familia: str) -> list[Cell]:
        """Todas las celdas de la grilla, en el orden de la grilla (el de `itertools.product`)."""
        return [tuple(c) for c in itertools.product(*self.grid(familia).values())]

    # --- Celdas ---------------------------------------------------------------------------------

    def _template(self, familia: str, variante: str, cell: Cell) -> _Template:
        key = (familia, variante, cell)
        cached = self._templates.get(key)
        if cached is not None:
            return cached
        fam = self._family(familia)
        axes = self._axes[familia]
        if variante not in VARIANTES:
            raise ValueError(f"variante {variante!r} no es una de {VARIANTES}")
        if len(cell) != len(axes) or any(v not in a.valores for v, a in zip(cell, axes, strict=False)):
            raise ValueError(f"{familia}: la celda {cell!r} no es de la grilla {self.grid(familia)!r}")
        params = {a.nombre: v for a, v in zip(axes, cell, strict=True)}
        values: dict[str, Any] = {}
        for a, v in zip(axes, cell, strict=True):
            if a.campos is None:
                values[a.nombre] = v
            else:
                values.update(zip(a.campos, v, strict=True))
        used: set[str] = set()
        where = f"familias.{familia}"
        trees = {
            "buy": _render(fam.largo.abre, values, used, f"{where}.largo.abre"),
            "sell": _render(fam.largo.cierra, values, used, f"{where}.largo.cierra"),
        }
        if variante == "both":
            trees["short_entry"] = _render(fam.corto.abre, values, used, f"{where}.corto.abre")
            trees["short_exit"] = _render(fam.corto.cierra, values, used, f"{where}.corto.cierra")
        riesgo = _render(fam.riesgo, values, used, f"{where}.riesgo")
        unused = sorted(set(values) - used)
        if unused:
            raise ValueError(f"{where}, variante {variante!r}: la plantilla no usa {unused}")
        probe = StrategySpec(
            strategy_id="probe", asset="X", market="usdm_perp", direction=variante, risk=riesgo, **trees
        )
        try:
            resolved = resolve(probe)
        except KeyError as e:
            raise ValueError(f"{where}, variante {variante!r}, celda {cell!r}: {e}") from None
        warmup = max(
            pd.Timedelta(milliseconds=n * timeframe_ms(tf)) for tf, n in resolved.warmup_reqs.items()
        )
        template = _Template(params, trees, riesgo, resolved.base_tf, warmup, dict(resolved.warmup_reqs))
        self._templates[key] = template
        return template

    def worst_warmup(self, familia: str) -> pd.Timedelta:
        """El warmup de la peor celda de la grilla, en las dos variantes, como duracion."""
        return max(self._template(familia, v, c).warmup for v in VARIANTES for c in self.cells(familia))

    def warmup_bars(self, familia: str, variante: str, cell: Cell) -> int:
        """
        El warmup de una celda en velas de la base. Solo si todo el warmup es de
        la base (H1: todo 1d): en series de dias habiles un warmup de otro
        timeframe no se cuenta en velas de la base sin mirar la serie.
        """
        t = self._template(familia, variante, cell)
        others = sorted(tf for tf, n in t.warmup_reqs.items() if tf != t.base_tf and n > 0)
        if others:
            raise ValueError(
                f"{familia} {variante} {cell!r}: warmup en {others}, fuera de la base {t.base_tf}; "
                f"no se cuenta en velas de la base"
            )
        return int(t.warmup_reqs[t.base_tf])

    def _small_starts(self) -> dict[str, pd.Timestamp]:
        """El inicio de cada chica, en el orden de `chicas.instrumentos`. `ValueError` si falta alguno."""
        chicas = self._raw.chicas
        missing = [i for i in chicas.instrumentos if chicas.inicio[i] is None]
        if missing:
            raise ValueError(
                f"faltan las ventanas de las chicas {missing}: se completan en la PC despues del paso 3 "
                f"(regla de 1.3, chicas.inicio en exploratorio.yaml)"
            )
        return {i: pd.Timestamp(chicas.inicio[i]) for i in chicas.instrumentos}

    def small_windows(self, familia: str, variante: str, cell: Cell) -> dict[str, bool]:
        """
        Que chicas tienen ventana operable para una celda (paso 15b).

        Por chica, en el orden de `chicas.instrumentos`: True si `inicio +
        warmup de la celda < fin` (queda al menos una vela que puede abrir),
        False si no. Es la misma cuenta con la que `runs("chicas", ...)` arma
        `trade_start`, y valida lo mismo y por el mismo camino: `ValueError` si
        la familia, la variante o la celda no son del pre-registro, o si faltan
        las ventanas de las chicas. No arma corridas ni decide nada:
        `runs("chicas", ...)` se sigue negando si una chica no tiene ventana
        operable.
        """
        # El camino de `runs("chicas")`: valida familia, variante y celda, y normaliza la celda.
        ((_, (cell,)),) = self._selected("chicas", {(familia, variante): [cell]})
        warmup = self._template(familia, variante, cell).warmup
        return {inst: inicio + warmup < self._fin for inst, inicio in self._small_starts().items()}

    def _run(
        self,
        etapa: str,
        familia: str,
        variante: str,
        cell: Cell,
        instrumento: str,
        ventana: tuple[pd.Timestamp, pd.Timestamp],
        trade_start: pd.Timestamp | None,
        warmup_bars: int | None = None,
    ) -> Run:
        t = self._template(familia, variante, cell)
        inst = self._raw.instrumentos[instrumento]
        strategy_id = "_".join(
            [familia, variante, *(f"{k}{_fmt(v)}" for k, v in t.params.items()), instrumento]
        )
        spec = StrategySpec(
            strategy_id=strategy_id,
            asset=inst.asset,
            quote=inst.quote,
            market=getattr(inst.market, variante),
            direction=variante,
            risk=t.riesgo,
            **t.trees,
        )
        inicio, fin = ventana
        # Solo crossval resuelve el inicio al correr (paso 10b); las demas lo traen como fecha.
        if (etapa == "crossval") != (trade_start is None) or (trade_start is None) == (warmup_bars is None):
            raise ValueError(
                f"{strategy_id} ({etapa}): trade_start {trade_start} y warmup_bars {warmup_bars} no son "
                f"coherentes: solo crossval trae trade_start None, y entonces warmup_bars"
            )
        if trade_start is None:
            if not (inicio < fin <= self._cutoff):
                raise ValueError(
                    f"{strategy_id} ({etapa}): ventana [{inicio}, {fin}) no cumple inicio < fin <= corte "
                    f"({self._cutoff})"
                )
        elif not (inicio <= trade_start < fin <= self._cutoff):
            raise ValueError(
                f"{strategy_id} ({etapa}): ventana [{inicio}, {fin}) con trade_start {trade_start} "
                f"no cumple inicio <= trade_start < fin <= corte ({self._cutoff})"
            )
        return Run(
            familia=familia,
            variante=variante,
            params=dict(t.params),
            instrumento=instrumento,
            spec=spec,
            ventana=(inicio, fin),
            trade_start=trade_start,
            etapa=etapa,
            cell=cell,
            base_tf=t.base_tf,
            serie_precio=inst.serie_precio,
            serie_funding=inst.serie_funding,
            on_gap=inst.on_gap,
            warmup_bars=warmup_bars,
        )

    # --- Corridas (2.1) -------------------------------------------------------------------------

    def runs(self, etapa: str, cells: dict[tuple[str, str], list[Cell]] | None = None) -> list[Run]:
        """
        Las corridas de una etapa.

        descubrimiento: `cells=None`; toda la grilla, los instrumentos de
        busqueda y las dos variantes (en ese orden: familia, variante, celda,
        instrumento). verificacion, chicas y crossval: `cells` obligatorio,
        {(familia, variante): [celdas]} (centro y vecinas en verificacion; solo
        el centro en chicas y crossval).
        """
        if etapa not in ETAPAS:
            raise ValueError(f"etapa {etapa!r} no es una de {ETAPAS}")
        if etapa == "descubrimiento":
            if cells is not None:
                raise ValueError("descubrimiento corre toda la grilla: cells tiene que ser None")
            out = []
            for familia in self.families:
                fam = self._family(familia)
                for variante in VARIANTES:
                    for cell in self.cells(familia):
                        for inst in fam.busqueda:
                            v = fam.ventanas[inst]
                            ventana = (pd.Timestamp(v.carga), self.inner_cut(familia))
                            out.append(
                                self._run(
                                    etapa, familia, variante, cell, inst, ventana, pd.Timestamp(v.desde)
                                )
                            )
            return out

        selected = self._selected(etapa, cells)
        if etapa == "verificacion":
            out = []
            for (familia, variante), chosen in selected:
                fam = self._family(familia)
                for cell in chosen:
                    for inst in fam.busqueda:
                        ventana = (pd.Timestamp(fam.ventanas[inst].carga), self._fin)
                        out.append(
                            self._run(etapa, familia, variante, cell, inst, ventana, self.inner_cut(familia))
                        )
            return out
        if etapa == "chicas":
            starts = self._small_starts()
            out = []
            for (familia, variante), chosen in selected:
                for cell in chosen:
                    warmup = self._template(familia, variante, cell).warmup
                    for inst, inicio in starts.items():
                        ventana = (inicio, self._fin)
                        out.append(self._run(etapa, familia, variante, cell, inst, ventana, inicio + warmup))
            return out
        # crossval: la serie entera hasta el corte; se opera desde la vela `warmup_bars` (paso 10b).
        cv = self._raw.validacion_cruzada
        ventana = (pd.Timestamp(cv.carga), self._fin)
        out = []
        for (familia, variante), chosen in selected:
            for cell in chosen:
                bars = self.warmup_bars(familia, variante, cell)
                for inst in cv.series:
                    out.append(self._run(etapa, familia, variante, cell, inst, ventana, None, bars))
        return out

    def _selected(self, etapa: str, cells: object) -> list[tuple[tuple[str, str], list[Cell]]]:
        if cells is None:
            raise ValueError(f"{etapa} necesita cells: {{(familia, variante): [celdas]}}")
        if not isinstance(cells, Mapping) or not cells:
            raise ValueError(
                f"cells tiene que ser un dict no vacio {{(familia, variante): [celdas]}}: {cells!r}"
            )
        only_center = _CELLS_REQUIRED[etapa]
        allowed = (self._raw.validacion_cruzada.familia,) if etapa == "crossval" else self.families
        out = {}
        for key, chosen in cells.items():
            if not (isinstance(key, tuple) and len(key) == 2):
                raise ValueError(f"clave {key!r}: se espera (familia, variante)")
            familia, variante = key
            if familia not in allowed:
                raise ValueError(f"{etapa}: familia {familia!r} no es una de {allowed}")
            if variante not in VARIANTES:
                raise ValueError(f"variante {variante!r} no es una de {VARIANTES}")
            if isinstance(chosen, str | bytes) or not isinstance(chosen, Sequence) or not chosen:
                raise ValueError(f"{key}: se espera una lista no vacia de celdas: {chosen!r}")
            normalized = [_normalize_cell(c) for c in chosen]
            if len(set(normalized)) != len(normalized):
                raise ValueError(f"{key}: celdas repetidas {normalized!r}")
            if only_center and len(normalized) != 1:
                raise ValueError(f"{etapa} corre solo el centro: {key} trae {len(normalized)} celdas")
            for c in normalized:
                self._template(familia, variante, c)  # valida que sea de la grilla
            out[(familia, variante)] = normalized
        order = {(f, v): i for i, (f, v) in enumerate(itertools.product(self.families, VARIANTES))}
        return sorted(out.items(), key=lambda item: order[item[0]])


# ---------------------------------------------------------------------------
# Carga
# ---------------------------------------------------------------------------


def _thresholds(raw: Mapping[str, Any]) -> Thresholds:
    expected = {f.name for f in dataclasses.fields(Thresholds)}
    missing, extra = sorted(expected - set(raw)), sorted(set(raw) - expected)
    if missing or extra:
        raise ValueError(f"umbrales: faltan {missing}, sobran {extra}")
    try:
        return Thresholds(**raw)
    except (TypeError, ValueError) as e:
        raise ValueError(f"umbrales: {e}") from e


def _check(raw: _Yaml, cutoff: pd.Timestamp) -> None:
    """Las reglas que cruzan secciones del YAML."""
    if tuple(raw.familias) != FAMILIAS:
        raise ValueError(f"familias: se esperan {FAMILIAS}, en ese orden; hay {tuple(raw.familias)}")
    fin = pd.Timestamp(raw.fin)
    if fin > cutoff:
        raise ValueError(f"fin {fin} pasa el corte del holdout ({cutoff})")
    known = set(raw.instrumentos)

    def exist(where: str, names: Sequence[str]) -> None:
        unknown = sorted(set(names) - known)
        if unknown:
            raise ValueError(f"{where}: instrumentos desconocidos {unknown}")
        if len(set(names)) != len(names):
            raise ValueError(f"{where}: instrumentos repetidos {list(names)}")

    exist("no_funding", raw.no_funding)
    without = {n for n, i in raw.instrumentos.items() if i.serie_funding is None}
    if set(raw.no_funding) != without:
        raise ValueError(
            f"no_funding {sorted(raw.no_funding)} tiene que ser exactamente los instrumentos sin "
            f"serie_funding {sorted(without)}"
        )
    for familia, fam in raw.familias.items():
        where = f"familias.{familia}"
        exist(f"{where}.busqueda", fam.busqueda)
        if set(fam.ventanas) != set(fam.busqueda):
            raise ValueError(
                f"{where}.ventanas: tiene que haber una por instrumento de busqueda {fam.busqueda}"
            )
        names = [e.nombre for e in fam.grilla] + [c for e in fam.grilla for c in (e.campos or ())]
        if len(set(names)) != len(names):
            raise ValueError(f"{where}.grilla: nombres repetidos {names}")
        cut = pd.Timestamp(fam.corte_interno)
        for inst in fam.busqueda:
            v = fam.ventanas[inst]
            carga, desde = pd.Timestamp(v.carga), pd.Timestamp(v.desde)
            if not (carga <= desde < cut < fin):
                raise ValueError(
                    f"{where}.ventanas.{inst}: se espera carga <= desde < corte_interno < fin: "
                    f"{carga}, {desde}, {cut}, {fin}"
                )
    chicas = raw.chicas
    exist("chicas.instrumentos", chicas.instrumentos)
    if set(chicas.inicio) != set(chicas.instrumentos):
        raise ValueError(f"chicas.inicio: tiene que haber una entrada por chica {chicas.instrumentos}")
    funded = sorted(set(chicas.instrumentos) & set(raw.no_funding))
    if funded:
        raise ValueError(
            f"chicas: {funded} estan en no_funding; las chicas corren en el perpetuo con funding"
        )
    for inst, inicio in chicas.inicio.items():
        if inicio is not None and not pd.Timestamp(inicio) < fin:
            raise ValueError(f"chicas.inicio.{inst}: {inicio} no es anterior a fin ({fin})")
    cv = raw.validacion_cruzada
    if cv.familia not in raw.familias:
        raise ValueError(f"validacion_cruzada.familia {cv.familia!r} no es una familia")
    exist("validacion_cruzada.series", cv.series)
    if not set(cv.series) <= set(raw.no_funding):
        raise ValueError(
            "validacion_cruzada.series: todas corren sin funding (tienen que estar en no_funding)"
        )
    if len(set(cv.monedas)) != len(cv.monedas) or not set(cv.monedas) <= set(cv.series):
        raise ValueError("validacion_cruzada.monedas: sin repetidas y todas entre las series")
    if not pd.Timestamp(cv.carga) < fin:
        raise ValueError(f"validacion_cruzada.carga: {cv.carga} no es anterior a fin ({fin})")


def load_preregistro(path: str | Path) -> Preregistro:
    """
    Carga y valida `exploratorio.yaml`. `FileNotFoundError` si no esta;
    `ValueError` si no cumple (clave de mas o faltante, fecha sin UTC, ventana
    que cruza el corte de `holdout.yaml`, plantilla que no resuelve, warmup que
    no entra entre la carga y el inicio evaluable).
    """
    p = Path(path)
    text = p.read_text(encoding="utf-8")
    try:
        data = yaml.safe_load(text)
    except yaml.YAMLError as e:
        raise ValueError(f"{p}: YAML invalido: {e}") from e
    if not isinstance(data, dict):
        raise ValueError(f"{p}: se espera un mapeo en la raiz, no {type(data).__name__}")
    try:
        raw = _Yaml.model_validate(data)
    except ValidationError as e:
        raise ValueError(f"{p}: {e}") from e
    cutoff = pd.Timestamp(load_holdout(HOLDOUT_PATH).cutoff)
    _check(raw, cutoff)
    prereg = Preregistro(raw, cutoff)
    for familia in prereg.families:
        worst = prereg.worst_warmup(familia)  # de paso resuelve toda celda en las dos variantes
        fam = raw.familias[familia]
        for inst in fam.busqueda:
            v = fam.ventanas[inst]
            if pd.Timestamp(v.carga) + worst > pd.Timestamp(v.desde):
                raise ValueError(
                    f"familias.{familia}.ventanas.{inst}: el warmup de la peor celda ({worst}) no entra "
                    f"entre carga ({v.carga}) y desde ({v.desde})"
                )
    return prereg
