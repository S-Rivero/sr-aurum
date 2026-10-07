"""
Meseta de una variante: vecindad, esquinas, ejes inertes y eleccion del centro.

ALCANCE
-------
`docs/research/EXPLORATORIO_DISENO.md`, seccion 5 ("Centro de la meseta",
"Como se elige el centro", celdas de borde, elegibilidad por muestra, empate y
eje inerte), con las firmas de la seccion 2.1. Funciones puras: reciben
metricas ya calculadas por celda e instrumento y no cargan nada.

Invariante 7: el centro NUNCA se elige por el maximo de una celda. Lo que se
maximiza es la mediana de la celda y sus vecinas, y entre instrumentos el
segundo mejor de esas medianas.

GRILLA Y CELDA
--------------
`Grid = {parametro: (valores en orden)}`: el orden de las claves es el orden de
los parametros y el de cada tupla es el de la grilla (tabla 1.2). Un valor puede
ser compuesto (la terna del MACD de H3 es un solo valor). `Cell` es la tupla de
valores en el orden de los parametros. Un paso de grilla es moverse a la
posicion contigua en la tupla de un parametro.

CONVENCIONES QUE NO DICTA EL PLAN
---------------------------------
- Esquina: la celda esta en un extremo de TODOS los ejes. Con tres o mas valores
  por eje equivale a tener tantas vecinas como parametros (2 en las grillas de
  dos, 3 en las de tres). Se mide sobre la grilla completa, sin descontar ejes
  inertes (`is_corner` no los recibe).
- "Orden de la grilla" (ultimo desempate): lexicografico sobre las posiciones,
  el primer parametro varia mas lento (el orden de `itertools.product`).
- "Coinciden a cuatro decimales": `round(valor, 4)` igual.
- Un `NaN` en las metricas es error: no tiene orden y romperia la mediana.
"""

from __future__ import annotations

import itertools
import math
import statistics
from collections.abc import Hashable, Mapping, Sequence
from typing import Final

__all__ = [
    "Cell",
    "Grid",
    "choose_center",
    "inert_axes",
    "is_corner",
    "neighborhood_median",
    "neighbors",
    "required_neighbors",
]

Cell = tuple[Hashable, ...]
Grid = Mapping[str, Sequence[Hashable]]

# Seccion 5, "Celdas de borde": cuantas vecinas tienen que sostener el criterio 2
# segun cuantas haya. Fuera de esta tabla no hay regla escrita.
_REQUIRED: Final = {2: 2, 3: 3, 4: 3, 5: 4, 6: 5}

# "Hay empate si los valores coinciden a cuatro decimales."
_TIE_DECIMALS: Final = 4


def _check_grid(grid: Grid) -> None:
    if not grid:
        raise ValueError("grilla vacia")
    for name, values in grid.items():
        if len(values) < 2:
            raise ValueError(f"el parametro {name!r} necesita al menos dos valores: {values!r}")
        if len(set(values)) != len(values):
            raise ValueError(f"el parametro {name!r} repite valores: {values!r}")


def _positions(grid: Grid, cell: Cell) -> tuple[int, ...]:
    """Posicion de cada valor de `cell` en su eje. Error si la celda no es de la grilla."""
    _check_grid(grid)
    cell = tuple(cell)
    if len(cell) != len(grid):
        raise ValueError(f"la celda {cell!r} tiene {len(cell)} valores y la grilla {len(grid)} parametros")
    positions = []
    for (name, values), value in zip(grid.items(), cell, strict=True):
        values = tuple(values)
        if value not in values:
            raise ValueError(f"{value!r} no es un valor del parametro {name!r}: {values!r}")
        positions.append(values.index(value))
    return tuple(positions)


def _cells(grid: Grid) -> list[Cell]:
    """Todas las celdas, en el orden de la grilla."""
    _check_grid(grid)
    return [tuple(c) for c in itertools.product(*(tuple(v) for v in grid.values()))]


def _check_cells(grid: Grid, mapping: Mapping[Cell, object], what: str) -> None:
    expected = set(_cells(grid))
    got = set(mapping)
    if got != expected:
        missing = sorted(map(repr, expected - got))
        extra = sorted(map(repr, got - expected))
        raise ValueError(f"{what}: las celdas no son las de la grilla (faltan {missing}, sobran {extra})")


def _check_inert(grid: Grid, inert: set[str] | frozenset[str]) -> None:
    unknown = set(inert) - set(grid)
    if unknown:
        raise ValueError(f"ejes inertes que no son parametros de la grilla: {sorted(unknown)}")


def _axis_neighbors(grid: Grid, cell: Cell) -> list[tuple[str, Cell]]:
    """(parametro, vecina) por cada vecina: por parametro, primero el paso hacia atras."""
    positions = _positions(grid, cell)
    cell = tuple(cell)
    out: list[tuple[str, Cell]] = []
    for axis, (name, values) in enumerate(grid.items()):
        for step in (-1, 1):
            j = positions[axis] + step
            if 0 <= j < len(values):
                out.append((name, cell[:axis] + (tuple(values)[j],) + cell[axis + 1 :]))
    return out


def neighbors(grid: Grid, cell: Cell) -> list[Cell]:
    """Las celdas a un paso de grilla en un solo parametro, en orden de parametro y de paso."""
    return [n for _, n in _axis_neighbors(grid, cell)]


def is_corner(grid: Grid, cell: Cell) -> bool:
    """Esquina: en un extremo de todos los ejes (2 vecinas con dos parametros, 3 con tres)."""
    positions = _positions(grid, cell)
    return all(p in (0, len(values) - 1) for p, values in zip(positions, grid.values(), strict=True))


def required_neighbors(n: int) -> int:
    """Vecinas que sostienen el criterio 2 cuando hay `n`: 2 de 2, 3 de 3, 3 de 4, 4 de 5, 5 de 6."""
    try:
        return _REQUIRED[n]
    except (KeyError, TypeError):
        raise ValueError(f"no hay regla para {n!r} vecinas: la tabla cubre {sorted(_REQUIRED)}") from None


def inert_axes(grid: Grid, hashes: dict[Cell, str]) -> set[str]:
    """
    Ejes inertes de UN instrumento: los parametros a lo largo de los cuales
    todas las celdas vecinas dan la misma lista de trades (`trades_hash`).

    Un eje es inerte si, para toda celda de la grilla, su vecina a un paso en
    ese parametro tiene el mismo hash: la lista de trades no depende de ese
    parametro en ningun lugar de la grilla. Un solo par distinto lo saca.
    """
    _check_cells(grid, hashes, "hashes")
    pairs = [(cell, axis, n) for cell in _cells(grid) for axis, n in _axis_neighbors(grid, cell)]
    return {name for name in grid if all(hashes[c] == hashes[n] for c, axis, n in pairs if axis == name)}


def _check_values(values: Mapping[Cell, float], what: str) -> None:
    for cell, v in values.items():
        if isinstance(v, float) and math.isnan(v):
            raise ValueError(f"{what}: NaN en la celda {cell!r}")


def neighborhood_median(
    grid: Grid,
    values: dict[Cell, float],
    cell: Cell,
    *,
    inert: set[str] = frozenset(),
) -> float:
    """
    Mediana del valor de `cell` y de sus vecinas, sin las vecinas a lo largo de
    un eje inerte (si entraran, dos clones del centro arrastrarian la mediana a
    su valor). Con un numero par de valores, el promedio de los dos del medio.
    """
    _check_cells(grid, values, "values")
    _check_values(values, "values")
    _check_inert(grid, inert)
    cell = tuple(cell)
    sample = [values[cell]] + [values[n] for axis, n in _axis_neighbors(grid, cell) if axis not in inert]
    median = float(statistics.median(sample))
    if math.isnan(median):
        raise ValueError(f"la mediana de la vecindad de {cell!r} no esta definida: {sample!r}")
    return median


def _distance_to_middle(grid: Grid, cell: Cell) -> float:
    """Suma, por parametro, de la distancia en pasos al punto medio del eje."""
    positions = _positions(grid, cell)
    return sum(abs(p - (len(values) - 1) / 2) for p, values in zip(positions, grid.values(), strict=True))


def choose_center(
    grid: Grid,
    calmar: dict[str, dict[Cell, float]],
    n_trades: dict[str, dict[Cell, int]],
    min_trades: int,
    *,
    inert: dict[str, set[str]],
) -> Cell | None:
    """
    Centro de la meseta de una variante, o `None` si ninguna celda es elegible
    ("no medible en las grandes").

    Los tres dicts van por instrumento de busqueda, con las mismas claves.

    - Elegible: no es esquina y tiene al menos `min_trades` en al menos dos
      instrumentos (en al menos uno si hay uno solo, como H1 con el oro).
    - Puntaje de una celda: la mediana del Calmar de su vecindad en cada
      instrumento (sin los ejes inertes de ese instrumento), y de esas
      medianas la segunda mejor (con dos instrumentos, la peor; con uno, esa).
    - Gana el mayor puntaje. Empate si coinciden a cuatro decimales: gana la
      mas cercana al medio de la grilla y, si sigue, la primera en el orden de
      la grilla.
    """
    instruments = set(calmar)
    if not instruments:
        raise ValueError("choose_center sin instrumentos de busqueda")
    if set(n_trades) != instruments or set(inert) != instruments:
        raise ValueError(
            f"calmar, n_trades e inert tienen que tener los mismos instrumentos: "
            f"{sorted(calmar)}, {sorted(n_trades)}, {sorted(inert)}"
        )
    for inst in sorted(instruments):
        _check_cells(grid, calmar[inst], f"calmar[{inst!r}]")
        _check_values(calmar[inst], f"calmar[{inst!r}]")
        _check_cells(grid, n_trades[inst], f"n_trades[{inst!r}]")
        _check_inert(grid, inert[inst])

    needed = min(2, len(instruments))
    best: tuple[float, float, int] | None = None
    center: Cell | None = None
    for order, cell in enumerate(_cells(grid)):
        if is_corner(grid, cell):
            continue
        if sum(n_trades[inst][cell] >= min_trades for inst in instruments) < needed:
            continue
        medians = sorted(
            (neighborhood_median(grid, calmar[inst], cell, inert=inert[inst]) for inst in instruments),
            reverse=True,
        )
        score = medians[1] if len(medians) >= 2 else medians[0]
        # Clave de orden: mayor puntaje redondeado, menor distancia al medio, primera en la grilla.
        key = (-round(score, _TIE_DECIMALS), _distance_to_middle(grid, cell), order)
        if best is None or key < best:
            best, center = key, cell
    return center
