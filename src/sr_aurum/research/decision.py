"""
Regla de decision del exploratorio: los seis criterios, el tablero y la conclusion.

ALCANCE
-------
`docs/research/EXPLORATORIO_DISENO.md`, seccion 5 (criterios 1 a 6, "no
medible", equity en cero, validacion cruzada de H1 y conclusion), con las
firmas de la seccion 2.1. Pura: aplica la seccion 5 a metricas YA calculadas
(`backtest/metrics.py`, `research/plateau.py`). No calcula metricas ni carga
datos. La usan el reporte (11b) y la calibracion sintetica (11c).

UMBRALES
--------
`Thresholds` no tiene valores por defecto: los numeros de la seccion 5 viven en
un solo lugar, `config/research/exploratorio.yaml` (paso 10). Quien la arma le
pasa los numeros (`Thresholds(**mapping)`); un campo faltante o de mas es
`TypeError`. Los umbrales son los mismos para las dos variantes y no se relajan
(`evaluate_variant` no mira la variante para elegir ningun numero). Los ceros de
"positivo" y la "mitad" del voto de las monedas son definiciones, no umbrales.

TABLERO (A14)
-------------
`evaluate_variant` evalua SIEMPRE los seis criterios, en todos los instrumentos,
sin cortar en el primero que falla. Cada fila es una comparacion con su valor,
su umbral y su margen. Un criterio que compara mas de una cosa da una fila por
comparacion, con el mismo numero de criterio, en el orden de `COMPARISONS`
(por instrumento). Margen = valor - umbral: positivo (o cero, donde el umbral es
"al menos") es por cuanto paso; negativo, por cuanto no.

| Criterio | Filas por instrumento | Pasa si |
|---|---|---|
| 1 | Sharpe, Calmar, timing (medianas de la vecindad) | Sharpe > gate; Calmar > max(gate, 0); timing > 0 |
| 2 | Calmar de la k-esima mejor vecina (`required_neighbors`) | >= `plateau_fraction` x Calmar del centro |
| 3 | Exceso de timing en verificacion: centro y mediana de la vecindad | > 0 los dos |
| 4 | Trades en descubrimiento y en verificacion | >= el minimo de la familia (si no: no medible) |
| 6 | Costo de ruptura, fraccion por lado | >= `min_breakeven_cost` |

"Supera" y "positivo" son estrictos; "al menos" no. Un exceso de timing de
`-inf` (la corrida termino con el equity en cero, `timing_excess`) cuenta como
negativo sin trato aparte.

Muestra (criterio 4): si una de las dos filas queda debajo del minimo, el
instrumento es **no medible**: sus filas de 1, 2, 3 y 6 llevan igual su valor,
umbral y margen, pero su estado es "no medible" (no cuenta ni a favor ni en
contra).

Criterio 5, una fila de conteo (antes que las de la validacion cruzada): los
instrumentos medibles que cumplen 1, 2 y 3. `instrumento` nombra cuales ("BTC+ETH"),
`valor` es cuantos y `umbral` es `min_instruments` (en H1, 1: el oro). Con menos
instrumentos medibles que el umbral, "no medible". En H1 siguen cuatro filas de
la validacion cruzada (`CROSSVAL_SERIES`: series que cuentan y fraccion
positiva; `CROSSVAL_VOTES`: votos y fraccion positiva). Figuran "no corrido" si
el oro no cumplio los otros cinco criterios (1, 2, 3, 4 y 6) o si todavia no se
corrio (`crossval` es `None`).

PASE DE UNA VARIANTE
--------------------
`variant_passes`: todas las filas del criterio 5 pasan y al menos `umbral` (el
de la fila de conteo) instrumentos tienen en "pasa" todas sus filas de 1, 2, 3,
4 y 6. El criterio 6 se exige en los instrumentos que sostienen el pase, no en
todos: el 5 deja que uno de tres no cumpla 1 a 3, y el 6 sigue esa misma regla.

CONVENCIONES QUE NO DICTA EL PLAN
---------------------------------
- Familias `H1` a `H7` (`H6` y `H7`: enmienda de la seccion 0.1) y variantes
  `long` y `both` (las del registro, seccion 4). `H1` es la familia del oro: un
  solo instrumento de busqueda y validacion cruzada en el criterio 5.
- Un `NaN` en cualquier entrada es error.
- `h1_crossval_votes` devuelve las dos cuentas (conteos); los umbrales de 60%,
  8 y 5 los aplica `evaluate_variant` con `Thresholds`, porque la firma de 2.1
  no recibe umbrales y los numeros no van en el codigo.
- Las chicas, la prioridad, "pasaria sin funding" y "lado no medible" no tienen
  firma en 2.1: las suma el paso 9e (B3 de `PLAN_ARREGLOS_TANDA1.md`), abajo.

CHICAS, PRIORIDAD Y ETIQUETAS (paso 9e, B3)
-------------------------------------------
- `evaluate_small`: una chica es medible con al menos `min_trades_small[familia]`
  trades. Pasa si la suma del exceso de timing de las medibles es positiva, no
  pasa si es cero o negativa, no medible si ninguna llega (suma `None`). Las no
  medibles no entran a la suma. Un exceso de `-inf` (equity en cero) cuenta
  como negativo. Sin ninguna chica es error: "no se corrieron" no es "no medible".
  Una chica con `None` en lugar de su par (paso 15b) no tiene ventana operable
  segun el pre-registro (`Preregistro.small_windows`: no se pudo correr): no es
  medible y no entra a la suma. Si todas son `None`, la variante es no medible.
- `priority`: la tabla de la seccion 5. Pasar en las grandes y no traer chicas
  es error (las chicas corren para toda variante que paso), y no pasar y traer
  chicas tambien (no se corren). "No medible en las grandes" llega como
  `pasa_grandes=False`: para el GO no paso.
- `would_pass_without_funding`: solo "solo largo" (`long`), que no pasa con
  funding y pasa sin el (`variant_passes` de los dos tableros). En `both`
  siempre False. Los dos tableros tienen que ser de la misma variante: las
  mismas filas de 1, 2, 3, 4 y 6 por instrumento.
- `side_measurable`: un lado es medible con al menos `min_side_trades` trades.
  Informativo: no decide ningun criterio.
"""

from __future__ import annotations

import math
import numbers
from collections.abc import Mapping
from dataclasses import dataclass
from types import MappingProxyType
from typing import Final

from sr_aurum.research.plateau import required_neighbors

__all__ = [
    "COMPARISONS",
    "CROSSVAL_SERIES",
    "CROSSVAL_VOTES",
    "ESTADOS",
    "ESTADOS_CHICAS",
    "FAMILIAS",
    "GO_COMPLETO",
    "GO_REDUCIDO",
    "NO_CORRIDO",
    "NO_GO",
    "NO_MEDIBLE",
    "NO_PASA",
    "PASA",
    "PRIORIDADES",
    "PRIORIDAD_ALTA",
    "PRIORIDAD_BAJA",
    "PRIORIDAD_MEDIA",
    "SE_CAE",
    "VARIANTES",
    "CriterionResult",
    "SmallResult",
    "Thresholds",
    "conclusion",
    "evaluate_small",
    "evaluate_variant",
    "family_priority",
    "h1_crossval_votes",
    "priority",
    "side_measurable",
    "variant_passes",
    "would_pass_without_funding",
]

PASA: Final = "pasa"
NO_PASA: Final = "no pasa"
NO_MEDIBLE: Final = "no medible"
NO_CORRIDO: Final = "no corrido"
ESTADOS: Final = (PASA, NO_PASA, NO_MEDIBLE, NO_CORRIDO)
# Las chicas solo se evaluan si se corrieron: "no corrido" no es un estado suyo.
ESTADOS_CHICAS: Final = (PASA, NO_PASA, NO_MEDIBLE)

PRIORIDAD_ALTA: Final = "alta"
PRIORIDAD_BAJA: Final = "baja"
PRIORIDAD_MEDIA: Final = "media"
SE_CAE: Final = "se cae"
# En el orden de las filas de la tabla de `priority`, NO en orden de rango: el
# rango es `_PRIORITY_RANK`.
PRIORIDADES: Final = (PRIORIDAD_ALTA, PRIORIDAD_BAJA, PRIORIDAD_MEDIA, SE_CAE)
# Rango explicito, de la mejor a la peor (seccion 5, fila "Variantes").
_PRIORITY_RANK: Final = (PRIORIDAD_ALTA, PRIORIDAD_MEDIA, PRIORIDAD_BAJA, SE_CAE)

GO_COMPLETO: Final = "GO completo"
GO_REDUCIDO: Final = "GO reducido"
NO_GO: Final = "NO-GO"

FAMILIAS: Final = ("H1", "H2", "H3", "H4", "H5", "H6", "H7")
VARIANTES: Final = ("long", "both")
# La familia del oro: un solo instrumento de busqueda y validacion cruzada en el criterio 5.
# Si es la unica que pasa, el GO es reducido; cualquier otra (H2 a H7) da el GO completo.
_GOLD_FAMILY: Final = "H1"

CROSSVAL_SERIES: Final = "validacion cruzada: series"
CROSSVAL_VOTES: Final = "validacion cruzada: votos"

# Orden de las filas de cada criterio, por instrumento. El 5 tiene una fila de conteo y, en H1,
# las cuatro de la validacion cruzada (por etiqueta: cuantas cuentan y fraccion positiva).
COMPARISONS: Final = MappingProxyType(
    {
        1: ("sharpe", "calmar", "timing"),
        2: ("calmar_vecina",),
        3: ("timing_centro", "timing_mediana"),
        4: ("trades_descubrimiento", "trades_verificacion"),
        5: ("instrumentos", "series", "fraccion_series", "votos", "fraccion_votos"),
        6: ("costo_ruptura",),
    }
)

_INSTRUMENT_KEYS: Final = frozenset(
    {"gate", "median", "center_calmar", "neighbor_calmars", "n_trades", "verification", "breakeven"}
)
_GATE_KEYS: Final = frozenset({"sharpe", "calmar"})
_MEDIAN_KEYS: Final = frozenset({"sharpe", "calmar", "timing"})
_VERIFICATION_KEYS: Final = frozenset({"timing_center", "timing_median", "n_trades"})
_CROSSVAL_KEYS: Final = frozenset({"signs", "currencies"})


# --- Umbrales -----------------------------------------------------------------------------------


def _check_int(name: str, value: object) -> None:
    if isinstance(value, bool) or not isinstance(value, numbers.Integral) or value < 1:
        raise ValueError(f"{name} tiene que ser un entero >= 1: {value!r}")


def _check_fraction(name: str, value: object) -> None:
    if isinstance(value, bool) or not isinstance(value, numbers.Real) or not 0 < value <= 1:
        raise ValueError(f"{name} tiene que estar en (0, 1]: {value!r}")


@dataclass(frozen=True)
class Thresholds:
    """
    Los numeros de la seccion 5, sin valores por defecto (los da `exploratorio.yaml`).

    Los minimos de trades van por familia (`H1` a `H7`, todas las de `FAMILIAS`).
    """

    plateau_fraction: float  # criterio 2: fraccion del Calmar del centro que sostienen las vecinas
    min_trades: Mapping[str, int]  # criterio 4: trades en descubrimiento
    min_trades_verification: Mapping[str, int]  # criterio 4: trades en verificacion
    min_side_trades: int  # "lado no medible" en "largo y corto" (informativo)
    min_instruments: int  # criterio 5: instrumentos medibles que cumplen 1 a 3
    min_breakeven_cost: float  # criterio 6: costo de ruptura por lado, como fraccion
    crossval_series_fraction: float  # criterio 5 de H1, primera cuenta
    crossval_min_series: int
    crossval_votes_fraction: float  # criterio 5 de H1, segunda cuenta
    crossval_min_votes: int
    min_trades_small: Mapping[str, int]  # chicas: trades para que una sea medible

    def __post_init__(self) -> None:
        _check_fraction("plateau_fraction", self.plateau_fraction)
        _check_fraction("crossval_series_fraction", self.crossval_series_fraction)
        _check_fraction("crossval_votes_fraction", self.crossval_votes_fraction)
        for name in ("min_side_trades", "min_instruments", "crossval_min_series", "crossval_min_votes"):
            _check_int(name, getattr(self, name))
        c = self.min_breakeven_cost
        if isinstance(c, bool) or not isinstance(c, numbers.Real) or not (math.isfinite(c) and c > 0):
            raise ValueError(f"min_breakeven_cost tiene que ser positivo y finito: {c!r}")
        for name in ("min_trades", "min_trades_verification", "min_trades_small"):
            mapping = getattr(self, name)
            if not isinstance(mapping, Mapping) or set(mapping) != set(FAMILIAS):
                raise ValueError(f"{name} tiene que tener exactamente las familias {FAMILIAS}: {mapping!r}")
            for familia, value in mapping.items():
                _check_int(f"{name}[{familia!r}]", value)
            object.__setattr__(self, name, MappingProxyType(dict(mapping)))


# --- Resultado de un criterio -------------------------------------------------------------------


@dataclass(frozen=True)
class CriterionResult:
    """Una fila del tablero: una comparacion de un criterio en un instrumento (o en la variante)."""

    criterio: int
    instrumento: str | None
    valor: float | None
    umbral: float | None
    margen: float | None
    estado: str

    def __post_init__(self) -> None:
        if self.criterio not in COMPARISONS:
            raise ValueError(f"criterio fuera de 1 a 6: {self.criterio!r}")
        if self.estado not in ESTADOS:
            raise ValueError(f"estado {self.estado!r} no es uno de {ESTADOS}")


def _compare(
    criterio: int, instrumento: str | None, valor: float, umbral: float, *, strict: bool
) -> CriterionResult:
    margen = valor - umbral
    if math.isnan(margen):
        raise ValueError(f"criterio {criterio}, {instrumento!r}: margen indefinido ({valor!r} - {umbral!r})")
    ok = valor > umbral if strict else valor >= umbral
    return CriterionResult(criterio, instrumento, valor, umbral, margen, PASA if ok else NO_PASA)


def _sample(criterio: int, instrumento: str | None, n: int, minimum: int) -> CriterionResult:
    """Un minimo de muestra: por debajo es "no medible", nunca "no pasa"."""
    estado = PASA if n >= minimum else NO_MEDIBLE
    return CriterionResult(criterio, instrumento, float(n), float(minimum), float(n - minimum), estado)


def _with_state(row: CriterionResult, estado: str) -> CriterionResult:
    return CriterionResult(row.criterio, row.instrumento, row.valor, row.umbral, row.margen, estado)


# --- Validacion de las entradas -----------------------------------------------------------------


def _real(where: str, value: object) -> float:
    if isinstance(value, bool) or not isinstance(value, numbers.Real):
        raise ValueError(f"{where} tiene que ser un numero: {value!r}")
    value = float(value)
    if math.isnan(value):
        raise ValueError(f"{where} es NaN")
    return value


def _count(where: str, value: object) -> int:
    if isinstance(value, bool) or not isinstance(value, numbers.Integral) or value < 0:
        raise ValueError(f"{where} tiene que ser un entero >= 0: {value!r}")
    return int(value)


def _keys(where: str, mapping: object, expected: frozenset[str]) -> Mapping:
    if not isinstance(mapping, Mapping) or set(mapping) != expected:
        got = sorted(mapping) if isinstance(mapping, Mapping) else mapping
        raise ValueError(f"{where} tiene que tener exactamente las claves {sorted(expected)}: {got!r}")
    return mapping


# --- Validacion cruzada de H1 -------------------------------------------------------------------


def h1_crossval_votes(signs: dict[str, bool], currencies: set[str]) -> dict:
    """
    Las dos cuentas del criterio 5 de H1 sobre el signo del exceso de timing.

    `signs`: {serie: exceso positivo}, solo las series que cuentan (las que
    llegaron al minimo de trades de 1.5). `currencies`: las series que son
    monedas; las que no estan en `signs` no cuentan.

    Primera cuenta: series positivas sobre series que cuentan. Segunda: las
    monedas que cuentan son UN voto, positivo solo si mas de la mitad de ellas
    es positiva (3 a 3 es negativo); el resto de las series vota cada una.
    Devuelve conteos; los umbrales (fraccion y minimos) los aplica
    `evaluate_variant`.
    """
    if not isinstance(signs, Mapping):
        raise ValueError(f"signs tiene que ser un dict serie -> bool: {signs!r}")
    if not isinstance(currencies, set | frozenset):
        raise ValueError(f"currencies tiene que ser un set: {currencies!r}")
    for serie, positive in signs.items():
        if not isinstance(serie, str) or not isinstance(positive, bool):
            raise ValueError(f"signs: {serie!r} -> {positive!r} no es str -> bool")
    others = [positive for serie, positive in signs.items() if serie not in currencies]
    money = [positive for serie, positive in signs.items() if serie in currencies]
    currency_vote = (2 * sum(money) > len(money)) if money else None
    votes = others + ([currency_vote] if currency_vote is not None else [])
    return {
        "series": len(signs),
        "series_positivas": sum(signs.values()),
        "monedas": len(money),
        "monedas_positivas": sum(money),
        "voto_monedas": currency_vote,
        "votos": len(votes),
        "votos_positivos": sum(votes),
    }


def _fraction_row(label: str, positives: int, total: int, threshold: float) -> CriterionResult:
    if total == 0:
        return CriterionResult(5, label, None, threshold, None, NO_MEDIBLE)
    return _compare(5, label, positives / total, threshold, strict=False)


def _crossval_rows(crossval: Mapping | None, gold_ok: bool, th: Thresholds) -> list[CriterionResult]:
    labels = (
        (CROSSVAL_SERIES, th.crossval_min_series, th.crossval_series_fraction),
        (CROSSVAL_VOTES, th.crossval_min_votes, th.crossval_votes_fraction),
    )
    if crossval is not None and not gold_ok:
        raise ValueError(
            "validacion cruzada de una variante que no cumplio los otros cinco criterios en el oro: "
            "no se corre (seccion 5, tablero completo)"
        )
    if crossval is None:
        return [
            CriterionResult(5, label, None, float(value), None, NO_CORRIDO)
            for label, minimum, fraction in labels
            for value in (minimum, fraction)
        ]
    crossval = _keys("crossval", crossval, _CROSSVAL_KEYS)
    votes = h1_crossval_votes(crossval["signs"], crossval["currencies"])
    counts = (
        (votes["series_positivas"], votes["series"]),
        (votes["votos_positivos"], votes["votos"]),
    )
    rows = []
    for (label, minimum, fraction), (positives, total) in zip(labels, counts, strict=True):
        rows.append(_sample(5, label, total, minimum))
        rows.append(_fraction_row(label, positives, total, fraction))
    return rows


# --- Evaluacion de una variante -----------------------------------------------------------------


def _instrument_rows(name: str, m: Mapping, familia: str, th: Thresholds) -> dict[int, list[CriterionResult]]:
    """Filas de los criterios 1, 2, 3, 4 y 6 de un instrumento."""
    where = f"instrumentos[{name!r}]"
    m = _keys(where, m, _INSTRUMENT_KEYS)
    gate = _keys(f"{where}['gate']", m["gate"], _GATE_KEYS)
    median = _keys(f"{where}['median']", m["median"], _MEDIAN_KEYS)
    ver = _keys(f"{where}['verification']", m["verification"], _VERIFICATION_KEYS)
    neighbors = m["neighbor_calmars"]
    if isinstance(neighbors, str | bytes | Mapping) or not hasattr(neighbors, "__iter__"):
        raise ValueError(f"{where}['neighbor_calmars'] tiene que ser una lista de Calmar: {neighbors!r}")
    neighbors = sorted((_real(f"{where}['neighbor_calmars']", v) for v in neighbors), reverse=True)
    required = required_neighbors(len(neighbors))

    sharpe = _real(f"{where}['median']['sharpe']", median["sharpe"])
    calmar = _real(f"{where}['median']['calmar']", median["calmar"])
    timing = _real(f"{where}['median']['timing']", median["timing"])
    gate_sharpe = _real(f"{where}['gate']['sharpe']", gate["sharpe"])
    gate_calmar = _real(f"{where}['gate']['calmar']", gate["calmar"])
    center_calmar = _real(f"{where}['center_calmar']", m["center_calmar"])
    timing_center = _real(f"{where}['verification']['timing_center']", ver["timing_center"])
    timing_median = _real(f"{where}['verification']['timing_median']", ver["timing_median"])
    n_disc = _count(f"{where}['n_trades']", m["n_trades"])
    n_ver = _count(f"{where}['verification']['n_trades']", ver["n_trades"])
    breakeven = _real(f"{where}['breakeven']", m["breakeven"])

    rows = {
        # Criterio 1: medianas de la vecindad, no el centro (el centro fue elegido).
        1: [
            _compare(1, name, sharpe, gate_sharpe, strict=True),
            _compare(1, name, calmar, max(gate_calmar, 0.0), strict=True),
            _compare(1, name, timing, 0.0, strict=True),
        ],
        # Criterio 2: alcanza con que la k-esima mejor vecina llegue (k de la tabla de bordes).
        2: [_compare(2, name, neighbors[required - 1], th.plateau_fraction * center_calmar, strict=False)],
        3: [
            _compare(3, name, timing_center, 0.0, strict=True),
            _compare(3, name, timing_median, 0.0, strict=True),
        ],
        4: [
            _sample(4, name, n_disc, th.min_trades[familia]),
            _sample(4, name, n_ver, th.min_trades_verification[familia]),
        ],
        6: [_compare(6, name, breakeven, th.min_breakeven_cost, strict=False)],
    }
    if not all(r.estado == PASA for r in rows[4]):
        for criterio in (1, 2, 3, 6):
            rows[criterio] = [_with_state(r, NO_MEDIBLE) for r in rows[criterio]]
    return rows


def evaluate_variant(inputs: dict, thresholds: Thresholds) -> list[CriterionResult]:
    """
    El tablero de una variante con centro elegible: los seis criterios, siempre todos.

    `inputs`:

        {
            "familia": "H1" a "H7",
            "variante": "long" o "both",
            "instrumentos": {          # los de busqueda, en el orden del reporte
                nombre: {
                    "gate": {"sharpe", "calmar"},              # benchmark gate de su ventana
                    "median": {"sharpe", "calmar", "timing"},  # medianas de la vecindad, descubrimiento
                    "center_calmar": float,                    # Calmar del centro, descubrimiento
                    "neighbor_calmars": [float, ...],          # vecinas que cuentan (sin eje inerte)
                    "n_trades": int,                           # trades del centro, descubrimiento
                    "verification": {"timing_center", "timing_median", "n_trades"},
                    "breakeven": float,                        # costo de ruptura del centro, por lado
                },
            },
            "crossval": None o {"signs": {serie: bool}, "currencies": set},   # solo en H1
        }

    Devuelve las filas ordenadas por criterio; dentro de cada criterio, por
    instrumento (en el orden de `inputs`) y por comparacion (`COMPARISONS`).
    """
    if not isinstance(thresholds, Thresholds):
        raise ValueError(f"thresholds tiene que ser un Thresholds: {thresholds!r}")
    if not isinstance(inputs, Mapping):
        raise ValueError(f"inputs tiene que ser un dict: {inputs!r}")
    familia = inputs.get("familia")
    if familia not in FAMILIAS:
        raise ValueError(f"familia {familia!r} no es una de {FAMILIAS}")
    gold = familia == _GOLD_FAMILY
    expected = {"familia", "variante", "instrumentos"} | ({"crossval"} if gold else set())
    _keys("inputs", inputs, frozenset(expected))
    if inputs["variante"] not in VARIANTES:
        raise ValueError(f"variante {inputs['variante']!r} no es una de {VARIANTES}")
    instruments = inputs["instrumentos"]
    if not isinstance(instruments, Mapping) or not instruments:
        raise ValueError(f"instrumentos tiene que ser un dict no vacio: {instruments!r}")
    if not all(isinstance(name, str) and name for name in instruments):
        raise ValueError(f"los instrumentos se nombran con un str no vacio: {list(instruments)!r}")
    if gold and len(instruments) != 1:
        raise ValueError(
            f"{_GOLD_FAMILY} tiene un solo instrumento de busqueda (el oro): {sorted(instruments)}"
        )

    per_instrument = {name: _instrument_rows(name, m, familia, thresholds) for name, m in instruments.items()}

    def all_pass(name: str, criterios: tuple[int, ...]) -> bool:
        return all(r.estado == PASA for c in criterios for r in per_instrument[name][c])

    measurable = [name for name in instruments if all_pass(name, (4,))]
    holding = [name for name in measurable if all_pass(name, (1, 2, 3))]
    needed = 1 if gold else thresholds.min_instruments
    if len(measurable) < needed:
        state = NO_MEDIBLE
    else:
        state = PASA if len(holding) >= needed else NO_PASA
    pair = "+".join(holding) or None
    criterion5 = [
        CriterionResult(5, pair, float(len(holding)), float(needed), float(len(holding) - needed), state)
    ]
    if gold:
        (name,) = instruments
        criterion5 += _crossval_rows(inputs["crossval"], all_pass(name, (1, 2, 3, 4, 6)), thresholds)

    results: list[CriterionResult] = []
    for criterio in sorted(COMPARISONS):
        if criterio == 5:
            results += criterion5
        else:
            for name in instruments:
                results += per_instrument[name][criterio]
    return results


def variant_passes(results: list[CriterionResult]) -> bool:
    """
    La variante pasa en las grandes: todas las filas del criterio 5 pasan y al
    menos `umbral` (el de la fila de conteo del 5) instrumentos tienen en
    "pasa" todas sus filas de 1, 2, 3, 4 y 6. "No medible" y "no corrido" no
    son un pase.
    """
    criterion5 = [r for r in results if r.criterio == 5]
    counting = [r for r in criterion5 if r.instrumento not in (CROSSVAL_SERIES, CROSSVAL_VOTES)]
    if len(counting) != 1:
        raise ValueError(
            f"results no es un tablero de evaluate_variant: {len(counting)} filas de conteo del 5"
        )
    states: dict[str, bool] = {}
    for r in results:
        if r.criterio != 5:
            states[r.instrumento] = states.get(r.instrumento, True) and r.estado == PASA
    holding = sum(states.values())
    return all(r.estado == PASA for r in criterion5) and holding >= counting[0].umbral


def conclusion(passed: dict[str, list[str]]) -> str:
    """
    GO completo, GO reducido o NO-GO.

    `passed`: {familia: variantes que pasaron en las grandes}. GO completo si
    pasa alguna variante de H2 a H7; GO reducido si solo pasa H1 (en cualquiera
    de sus variantes); NO-GO si no pasa ninguna. Una variante "no medible en las
    grandes" no va en `passed` (para el GO no paso; el reporte la nombra aparte).
    """
    if not isinstance(passed, Mapping):
        raise ValueError(f"passed tiene que ser un dict familia -> variantes: {passed!r}")
    for familia, variants in passed.items():
        if familia not in FAMILIAS:
            raise ValueError(f"familia {familia!r} no es una de {FAMILIAS}")
        if isinstance(variants, str) or any(v not in VARIANTES for v in variants):
            raise ValueError(f"{familia}: variantes {variants!r}, tienen que ser de {VARIANTES}")
        if len(set(variants)) != len(variants):
            raise ValueError(f"{familia}: variantes repetidas {variants!r}")
    if any(passed.get(f) for f in FAMILIAS if f != _GOLD_FAMILY):
        return GO_COMPLETO
    if passed.get(_GOLD_FAMILY):
        return GO_REDUCIDO
    return NO_GO


# --- Chicas, prioridad y etiquetas (paso 9e, B3) -------------------------------------------------


@dataclass(frozen=True)
class SmallResult:
    """
    Las chicas de una variante (seccion 5): estado, suma del exceso de timing de
    las medibles y cuales fueron medibles. Coherente por construccion: "no
    medible" sin suma ni medibles; "pasa" con suma positiva; "no pasa" con suma
    cero o negativa.
    """

    estado: str
    suma: float | None
    medibles: tuple[str, ...]

    def __post_init__(self) -> None:
        if self.estado not in ESTADOS_CHICAS:
            raise ValueError(f"estado {self.estado!r} de las chicas no es uno de {ESTADOS_CHICAS}")
        if not isinstance(self.medibles, tuple) or not all(isinstance(c, str) and c for c in self.medibles):
            raise ValueError(f"medibles tiene que ser una tupla de nombres: {self.medibles!r}")
        if len(set(self.medibles)) != len(self.medibles):
            raise ValueError(f"medibles repetidas: {self.medibles!r}")
        if self.estado == NO_MEDIBLE:
            if self.suma is not None or self.medibles:
                raise ValueError(f"chicas no medibles con suma o medibles: {self.suma!r}, {self.medibles!r}")
            return
        if not self.medibles:
            raise ValueError(f"chicas en {self.estado!r} sin ninguna medible")
        suma = _real("suma de las chicas", self.suma)
        if (suma > 0) != (self.estado == PASA):
            raise ValueError(f"chicas en {self.estado!r} con suma {suma!r}: pasa si y solo si es positiva")


def evaluate_small(results: dict[str, tuple[float, int] | None], familia: str, th: Thresholds) -> SmallResult:
    """
    Las chicas de una variante, con su centro (seccion 5).

    `results`: {chica: (exceso de timing, trades)}, en el orden del reporte.
    Una chica es medible si trades >= `th.min_trades_small[familia]`. La
    variante pasa si la suma del exceso de las medibles es positiva, no pasa si
    es cero o negativa, y es no medible (suma `None`) si ninguna llega. Las no
    medibles no entran a la suma.

    Un valor `None` (paso 15b) es una chica sin ventana operable segun el
    pre-registro: no se pudo correr, tiene cero trades, no es medible y no
    entra a la suma. Con todas en `None` la variante es no medible. `{}` sigue
    siendo error: "no se corrio" no es "no medible".
    """
    if not isinstance(th, Thresholds):
        raise ValueError(f"th tiene que ser un Thresholds: {th!r}")
    if familia not in FAMILIAS:
        raise ValueError(f"familia {familia!r} no es una de {FAMILIAS}")
    if not isinstance(results, Mapping) or not results:
        raise ValueError(f"results tiene que ser un dict chica -> (exceso, trades) no vacio: {results!r}")
    minimum = th.min_trades_small[familia]
    medibles: list[str] = []
    suma = 0.0
    for chica, pair in results.items():
        if not isinstance(chica, str) or not chica:
            raise ValueError(f"las chicas se nombran con un str no vacio: {chica!r}")
        if pair is None:  # sin ventana operable: no es medible ni suma
            continue
        if not isinstance(pair, tuple) or len(pair) != 2:
            raise ValueError(f"results[{chica!r}] tiene que ser (exceso, trades) o None: {pair!r}")
        excess = _real(f"results[{chica!r}] exceso", pair[0])
        trades = _count(f"results[{chica!r}] trades", pair[1])
        if trades >= minimum:
            medibles.append(chica)
            suma += excess
    if not medibles:
        return SmallResult(NO_MEDIBLE, None, ())
    if math.isnan(suma):
        raise ValueError(f"suma del exceso de las chicas indefinida: {dict(results)!r}")
    return SmallResult(PASA if suma > 0 else NO_PASA, suma, tuple(medibles))


def priority(pasa_grandes: bool, chicas: SmallResult | None) -> str:
    """
    La tabla de la seccion 5.

    | Grandes | Chicas | Prioridad |
    |---|---|---|
    | pasa | pasa | "alta" |
    | pasa | no pasa | "baja" |
    | pasa | no medible | "media" ("sin comprobar en chicas") |
    | no pasa o no medible | no se corren (`None`) | "se cae" |

    Combinaciones imposibles, `ValueError`: pasa sin chicas (las chicas corren
    para toda variante que paso) y no pasa con chicas (no se corren).
    """
    if not isinstance(pasa_grandes, bool):
        raise ValueError(f"pasa_grandes tiene que ser un bool: {pasa_grandes!r}")
    if chicas is not None and not isinstance(chicas, SmallResult):
        raise ValueError(f"chicas tiene que ser un SmallResult o None: {chicas!r}")
    if not pasa_grandes:
        if chicas is not None:
            raise ValueError("una variante que no paso en las grandes no corre las chicas (seccion 5)")
        return SE_CAE
    if chicas is None:
        raise ValueError("una variante que paso en las grandes corre las chicas: falta su resultado")
    return {PASA: PRIORIDAD_ALTA, NO_PASA: PRIORIDAD_BAJA, NO_MEDIBLE: PRIORIDAD_MEDIA}[chicas.estado]


def family_priority(por_variante: Mapping[str, str]) -> str:
    """
    La prioridad de una familia: la de la mejor de sus variantes (seccion 5,
    fila "Variantes"), con el rango explicito alta > media > baja > se cae.

    por_variante : variante ("long" o "both") -> su prioridad (`priority`).
                   Puede traer una sola variante.

    El orden de `PRIORIDADES` es el de las filas de la tabla, no un rango: aca
    no se usa. `ValueError` con un mapping vacio, una variante fuera de
    `VARIANTES` o una prioridad fuera de `PRIORIDADES`.
    """
    if not isinstance(por_variante, Mapping) or not por_variante:
        raise ValueError(
            f"por_variante tiene que ser un dict variante -> prioridad, no vacio: {por_variante!r}"
        )
    for variante, prioridad in por_variante.items():
        if not isinstance(variante, str) or variante not in VARIANTES:
            raise ValueError(f"variante {variante!r} no es una de {VARIANTES}")
        if not isinstance(prioridad, str) or prioridad not in _PRIORITY_RANK:
            raise ValueError(f"prioridad {prioridad!r} de {variante!r} no es una de {_PRIORITY_RANK}")
    return min(por_variante.values(), key=_PRIORITY_RANK.index)


def _board_shape(results: list[CriterionResult]) -> tuple[list[tuple[int, str | None]], int]:
    """Filas de 1, 2, 3, 4 y 6 (criterio, instrumento) y cantidad de filas del 5."""
    rows = [(r.criterio, r.instrumento) for r in results if r.criterio != 5]
    return rows, sum(r.criterio == 5 for r in results)


def would_pass_without_funding(
    variante: str, board_con: list[CriterionResult], board_sin: list[CriterionResult]
) -> bool:
    """
    "Pasaria sin funding" (seccion 5): True solo si `variante` es "long", no
    pasa con funding y pasa con los criterios recalculados sin funding (1.5).
    No es un pase. En "both" es siempre False. Los dos tableros se validan
    (`variant_passes`) y tienen que ser de la misma variante: las mismas filas
    de 1, 2, 3, 4 y 6, por instrumento.
    """
    if variante not in VARIANTES:
        raise ValueError(f"variante {variante!r} no es una de {VARIANTES}")
    con = variant_passes(board_con)
    sin = variant_passes(board_sin)
    if _board_shape(board_con) != _board_shape(board_sin):
        raise ValueError("board_con y board_sin no son tableros de la misma variante (filas distintas)")
    return variante == "long" and not con and sin


def side_measurable(n_trades_side: int, th: Thresholds) -> bool:
    """
    "Lado no medible" (criterio 4, informativo): en "largo y corto", un lado
    con menos de `th.min_side_trades` trades no es medible. True si llega.
    """
    if not isinstance(th, Thresholds):
        raise ValueError(f"th tiene que ser un Thresholds: {th!r}")
    return _count("n_trades_side", n_trades_side) >= th.min_side_trades
