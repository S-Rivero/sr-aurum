"""
Meseta de una variante (`research/plateau.py`, seccion 5 del diseño del
exploratorio): vecinas, vecinas que cuentan, esquinas, tabla de vecinas
exigidas, ejes inertes, mediana de la vecindad (con la grilla completa y con
valores parciales) y eleccion del centro.

Casos armados a mano. Las superficies de los tests de `choose_center` no usan
`neighbors` del modulo para armarse: las mesetas se pintan con desplazamientos
de un paso escritos aca, asi un error en `neighbors` no se esconde en el dato.
"""

from __future__ import annotations

import itertools
import math
import re

import pytest

from sr_aurum.research.plateau import (
    choose_center,
    counting_neighbors,
    inert_axes,
    is_corner,
    neighborhood_median,
    neighbors,
    required_neighbors,
)

# Grillas de la tabla 1.2: H1 (dos parametros), H2 (tres) y H3 (terna del MACD como un valor).
H1 = {"F": (1, 10, 20), "S": (50, 100, 150, 200)}
H2 = {"N": (30, 60, 120), "T": (20, 25, 30), "S": (0.05, 0.08, 0.12)}
H3 = {"macd": ((8, 17, 9), (12, 26, 9), (24, 52, 18)), "P": (20, 50, 100)}

# Grilla generica de 7 x 7 (valores 0..6): deja poner mesetas con vecindades disjuntas.
G7 = {"a": tuple(range(7)), "b": tuple(range(7))}
MIN = 30


def _cells(grid):
    return list(itertools.product(*grid.values()))


def _surface(grid, default, plateaus):
    """Superficie de enteros 0..n-1: `default` en todo, y cada meseta pinta su celda y las de un paso."""
    values = {c: default for c in _cells(grid)}
    for center, v in plateaus.items():
        values[center] = v
        for axis in range(len(center)):
            for step in (-1, 1):
                c = list(center)
                c[axis] += step
                if tuple(c) in values:
                    values[tuple(c)] = v
    return values


def _trades(grid, eligible=None, n=MIN):
    """`n` trades en las celdas de `eligible` (todas si es None) y 0 en el resto."""
    return {c: (n if eligible is None or c in eligible else 0) for c in _cells(grid)}


# --- neighbors -------------------------------------------------------------------------------


def test_neighbors_two_params_interior_edge_and_corner():
    assert neighbors(H1, (10, 100)) == [(1, 100), (20, 100), (10, 50), (10, 150)]
    assert neighbors(H1, (1, 100)) == [(10, 100), (1, 50), (1, 150)]
    assert neighbors(H1, (20, 200)) == [(10, 200), (20, 150)]
    assert neighbors(H1, (1, 50)) == [(10, 50), (1, 100)]


def test_neighbors_three_params_interior_face_edge_and_corner():
    assert neighbors(H2, (60, 25, 0.08)) == [
        (30, 25, 0.08),
        (120, 25, 0.08),
        (60, 20, 0.08),
        (60, 30, 0.08),
        (60, 25, 0.05),
        (60, 25, 0.12),
    ]
    assert neighbors(H2, (30, 25, 0.08)) == [
        (60, 25, 0.08),
        (30, 20, 0.08),
        (30, 30, 0.08),
        (30, 25, 0.05),
        (30, 25, 0.12),
    ]
    assert neighbors(H2, (30, 20, 0.08)) == [(60, 20, 0.08), (30, 25, 0.08), (30, 20, 0.05), (30, 20, 0.12)]
    assert neighbors(H2, (120, 30, 0.12)) == [(60, 30, 0.12), (120, 25, 0.12), (120, 30, 0.08)]


def test_neighbors_move_one_step_in_the_grid_not_in_value():
    # La terna del MACD es un solo valor; el paso es de posicion en la tupla, no de magnitud.
    assert neighbors(H3, ((12, 26, 9), 50)) == [
        ((8, 17, 9), 50),
        ((24, 52, 18), 50),
        ((12, 26, 9), 20),
        ((12, 26, 9), 100),
    ]
    # 1 -> 10 y 10 -> 20 son un paso cada uno, aunque las distancias en valor sean distintas.
    assert (20, 100) in neighbors(H1, (10, 100)) and (1, 100) in neighbors(H1, (10, 100))


@pytest.mark.parametrize("cell", [(5, 100), (10,), (10, 100, 1), (10, 125)])
def test_cell_outside_the_grid_is_an_error(cell):
    with pytest.raises(ValueError):
        neighbors(H1, cell)
    with pytest.raises(ValueError):
        is_corner(H1, cell)


# --- counting_neighbors ----------------------------------------------------------------------


@pytest.mark.parametrize("grid", [H1, H2, H3, G7])
def test_counting_neighbors_without_inert_axes_are_the_neighbors(grid):
    for c in _cells(grid):
        assert counting_neighbors(grid, c) == neighbors(grid, c)
        assert counting_neighbors(grid, c, inert=set()) == neighbors(grid, c)


def test_counting_neighbors_drops_the_inert_axis_and_keeps_the_order():
    center = (60, 25, 0.08)
    # Cada eje inerte saca sus dos vecinas y deja las otras cuatro en el orden de `neighbors`.
    assert counting_neighbors(H2, center, inert={"S"}) == [
        (30, 25, 0.08),
        (120, 25, 0.08),
        (60, 20, 0.08),
        (60, 30, 0.08),
    ]
    assert counting_neighbors(H2, center, inert={"T"}) == [
        (30, 25, 0.08),
        (120, 25, 0.08),
        (60, 25, 0.05),
        (60, 25, 0.12),
    ]
    assert counting_neighbors(H2, center, inert={"N"}) == [
        (60, 20, 0.08),
        (60, 30, 0.08),
        (60, 25, 0.05),
        (60, 25, 0.12),
    ]
    # Dos ejes inertes: queda el tercero. Los tres: no cuenta ninguna.
    assert counting_neighbors(H2, center, inert={"N", "S"}) == [(60, 20, 0.08), (60, 30, 0.08)]
    assert counting_neighbors(H2, center, inert={"N", "T", "S"}) == []


def test_counting_neighbors_on_an_edge_drops_the_single_neighbor_of_the_inert_axis():
    # (30, 25, 0.08) esta en el borde de N: a lo largo de N tiene una sola vecina.
    face = (30, 25, 0.08)
    assert counting_neighbors(H2, face, inert={"N"}) == [
        (30, 20, 0.08),
        (30, 30, 0.08),
        (30, 25, 0.05),
        (30, 25, 0.12),
    ]
    # Un eje inerte en el que la celda no esta en el borde saca las dos.
    assert counting_neighbors(H2, face, inert={"T"}) == [(60, 25, 0.08), (30, 25, 0.05), (30, 25, 0.12)]
    # Dos parametros, borde de F: la vecina de F es una; las de S, dos.
    assert counting_neighbors(H1, (1, 100), inert={"F"}) == [(1, 50), (1, 150)]
    assert counting_neighbors(H1, (1, 100), inert={"S"}) == [(10, 100)]


def test_counting_neighbors_unknown_inert_axis_is_an_error():
    with pytest.raises(ValueError):
        counting_neighbors(H1, (10, 100), inert={"stop"})
    with pytest.raises(ValueError):
        counting_neighbors(H1, (10, 100), inert={"F", "stop"})


@pytest.mark.parametrize("cell", [(5, 100), (10,), (10, 100, 1), (10, 125)])
def test_counting_neighbors_cell_outside_the_grid_is_an_error(cell):
    with pytest.raises(ValueError):
        counting_neighbors(H1, cell, inert={"S"})


# --- is_corner -------------------------------------------------------------------------------


def test_corners_two_params():
    corners = {c for c in _cells(H1) if is_corner(H1, c)}
    assert corners == {(1, 50), (1, 200), (20, 50), (20, 200)}
    # Bordes que no son esquina.
    assert not is_corner(H1, (1, 100)) and not is_corner(H1, (10, 50))


def test_corners_three_params():
    corners = {c for c in _cells(H2) if is_corner(H2, c)}
    assert corners == set(itertools.product((30, 120), (20, 30), (0.05, 0.12)))
    assert not is_corner(H2, (30, 20, 0.08))  # arista: 4 vecinas
    assert not is_corner(H2, (30, 25, 0.08))  # cara: 5 vecinas


@pytest.mark.parametrize("grid", [H1, H2, H3, G7])
def test_corner_iff_as_many_neighbors_as_params(grid):
    for c in _cells(grid):
        assert is_corner(grid, c) == (len(neighbors(grid, c)) == len(grid))


# --- required_neighbors ----------------------------------------------------------------------


@pytest.mark.parametrize(("n", "need"), [(2, 2), (3, 3), (4, 3), (5, 4), (6, 5)])
def test_required_neighbors_table(n, need):
    assert required_neighbors(n) == need


@pytest.mark.parametrize("n", [0, 1, 7, 8])
def test_required_neighbors_outside_the_table_is_an_error(n):
    with pytest.raises(ValueError):
        required_neighbors(n)


# --- inert_axes ------------------------------------------------------------------------------


def test_inert_axis_is_the_one_that_never_changes_the_trades():
    # El stop de H2 que nunca se toca: la lista de trades depende de N y T, no de S.
    hashes = {(n, t, s): f"h{n}-{t}" for n, t, s in _cells(H2)}
    assert inert_axes(H2, hashes) == {"S"}


def test_one_different_pair_makes_the_axis_live():
    hashes = {(n, t, s): f"h{n}-{t}" for n, t, s in _cells(H2)}
    hashes[(120, 30, 0.12)] = "otro"  # un solo trade distinto, en una esquina
    assert inert_axes(H2, hashes) == set()


def test_inert_axes_all_and_none():
    assert inert_axes(H1, dict.fromkeys(_cells(H1), "igual")) == {"F", "S"}
    assert inert_axes(H1, {c: repr(c) for c in _cells(H1)}) == set()


def test_inert_axes_needs_every_cell():
    hashes = {c: "igual" for c in _cells(H1)}
    del hashes[(10, 100)]
    with pytest.raises(ValueError):
        inert_axes(H1, hashes)


# --- neighborhood_median ---------------------------------------------------------------------


def test_neighborhood_median_interior_edge_and_even_count():
    values = {c: 0.0 for c in _cells(H1)}
    values.update({(10, 100): 4.0, (1, 100): 1.0, (20, 100): 3.0, (10, 50): 7.0, (10, 150): 2.0})
    # Interior: 4 y sus vecinas 1, 3, 7, 2 -> mediana 3.
    assert neighborhood_median(H1, values, (10, 100)) == 3.0
    # Borde: (1, 100) = 1 con vecinas (10, 100) = 4, (1, 50) = 0, (1, 150) = 0 -> par: (0 + 1) / 2.
    assert neighborhood_median(H1, values, (1, 100)) == 0.5


def test_inert_axis_leaves_the_median():
    # Celda central de H2 que vale 10, con sus dos vecinas del stop clonadas (10 y 10)
    # y las otras cuatro en 1, 2, 3 y 4.
    values = {c: 0.0 for c in _cells(H2)}
    center = (60, 25, 0.08)
    values.update({center: 10.0, (60, 25, 0.05): 10.0, (60, 25, 0.12): 10.0})
    values.update({(30, 25, 0.08): 1.0, (120, 25, 0.08): 2.0, (60, 20, 0.08): 3.0, (60, 30, 0.08): 4.0})
    # Con los clones adentro, la mediana se corre hacia el centro: [1, 2, 3, 4, 10, 10, 10] -> 4.
    assert neighborhood_median(H2, values, center) == 4.0
    # Sin las vecinas del eje inerte: [1, 2, 3, 4, 10] -> 3.
    assert neighborhood_median(H2, values, center, inert={"S"}) == 3.0


def test_inert_axis_changes_the_center():
    # Un instrumento. El Calmar depende solo de `a`; a lo largo de `b` las celdas son clones.
    by_a = [-9.0, 9.0, -9.0, -9.0, 2.0, 2.0, 2.0]
    calmar = {(a, b): by_a[a] for a, b in _cells(G7)}
    hashes = {(a, b): f"h{a}" for a, b in _cells(G7)}
    inert = inert_axes(G7, hashes)
    assert inert == {"b"}
    # La cresta a=1 es una sola celda en `a`: con sus clones de `b` adentro valdria 9
    # ([9, -9, -9, 9, 9]); sin ellos, [9, -9, -9] -> -9. La meseta a=4..6 vale 2 de las dos formas.
    assert neighborhood_median(G7, calmar, (1, 3)) == 9.0
    assert neighborhood_median(G7, calmar, (1, 3), inert=inert) == -9.0
    center = choose_center(G7, {"oro": calmar}, {"oro": _trades(G7)}, MIN, inert={"oro": inert})
    # Empatan en 2 las celdas con a de 4 a 6; gana la mas cercana al medio (3, 3).
    assert center == (4, 3)
    # Sin sacar el eje inerte ganaria la cresta.
    assert choose_center(G7, {"oro": calmar}, {"oro": _trades(G7)}, MIN, inert={"oro": set()}) == (1, 3)


def test_unknown_inert_axis_is_an_error():
    values = {c: 1.0 for c in _cells(H1)}
    with pytest.raises(ValueError):
        neighborhood_median(H1, values, (10, 100), inert={"stop"})


def test_nan_is_an_error():
    values = {c: 1.0 for c in _cells(H1)}
    values[(1, 100)] = math.nan
    with pytest.raises(ValueError):
        neighborhood_median(H1, values, (10, 100))


# --- neighborhood_median con valores parciales -----------------------------------------------

# Vecindades escritas a mano (no salen de `counting_neighbors`): la celda y sus vecinas.
H1_INTERIOR = {(10, 100): 4.0, (1, 100): 1.0, (20, 100): 3.0, (10, 50): 7.0, (10, 150): 2.0}
H1_EDGE = {(1, 100): 1.0, (10, 100): 4.0, (1, 50): 6.0, (1, 150): 2.0}
H2_CENTER = (60, 25, 0.08)
H2_LIVE = {
    H2_CENTER: 10.0,
    (30, 25, 0.08): 1.0,
    (120, 25, 0.08): 2.0,
    (60, 20, 0.08): 3.0,
    (60, 30, 0.08): 4.0,
}
H2_STOP = {(60, 25, 0.05): 10.0, (60, 25, 0.12): 10.0}


def _full(grid, partial, filler):
    return {c: partial.get(c, filler) for c in _cells(grid)}


@pytest.mark.parametrize(
    ("grid", "partial", "cell", "inert", "expected"),
    [
        (H1, H1_INTERIOR, (10, 100), set(), 3.0),  # del medio: [1, 2, 3, 4, 7]
        (H1, H1_EDGE, (1, 100), set(), 3.0),  # de borde, par: [1, 2, 4, 6] -> (2 + 4) / 2
        (H2, H2_LIVE, H2_CENTER, {"S"}, 3.0),  # eje inerte, sin sus vecinas: [1, 2, 3, 4, 10]
        (H2, H2_LIVE | H2_STOP, H2_CENTER, set(), 4.0),  # las seis: [1, 2, 3, 4, 10, 10, 10]
    ],
)
def test_partial_median_equals_the_full_grid_median(grid, partial, cell, inert, expected):
    assert neighborhood_median(grid, partial, cell, inert=inert) == expected
    # Con la grilla completa da lo mismo, sea cual sea el relleno de las demas celdas.
    for filler in (-50.0, 0.0, 50.0):
        assert neighborhood_median(grid, _full(grid, partial, filler), cell, inert=inert) == expected


def test_cells_outside_the_neighborhood_do_not_change_the_median():
    values = _full(H1, H1_INTERIOR, 0.0)
    # Diagonales del centro y celdas lejanas: no son de la vecindad.
    for other in [(1, 50), (20, 50), (1, 150), (20, 150), (1, 200), (10, 200), (20, 200)]:
        for v in (-1e9, 1e9):
            assert neighborhood_median(H1, {**values, other: v}, (10, 100)) == 3.0
            # Tambien si la celda viene en un dict parcial, ademas de la vecindad.
            assert neighborhood_median(H1, {**H1_INTERIOR, other: v}, (10, 100)) == 3.0
    # Cambiar una celda de la vecindad si la cambia.
    assert neighborhood_median(H1, {**values, (20, 100): 9.0}, (10, 100)) == 4.0


def test_inert_neighbors_do_not_change_the_median():
    # Las vecinas del eje inerte pueden venir en el dict (la verificacion las corre): no se leen.
    for v in (-1e9, 10.0, 1e9):
        stop = dict.fromkeys(H2_STOP, v)
        assert neighborhood_median(H2, H2_LIVE | stop, H2_CENTER, inert={"S"}) == 3.0
        assert neighborhood_median(H2, _full(H2, H2_LIVE | stop, 0.0), H2_CENTER, inert={"S"}) == 3.0


@pytest.mark.parametrize("missing", list(H1_INTERIOR))
def test_partial_median_missing_cell_of_the_neighborhood_is_an_error(missing):
    # Falta el centro o una vecina que cuenta: el mensaje dice cual.
    partial = {c: v for c, v in H1_INTERIOR.items() if c != missing}
    with pytest.raises(ValueError, match="faltan.*" + re.escape(repr(missing))):
        neighborhood_median(H1, partial, (10, 100))
    # Aunque haya otras celdas de la grilla en el dict.
    with pytest.raises(ValueError, match="faltan.*" + re.escape(repr(missing))):
        neighborhood_median(H1, {**partial, (1, 50): 0.0, (20, 200): 0.0}, (10, 100))


def test_partial_median_missing_neighbor_depends_on_the_inert_axes():
    # Faltan las dos vecinas del stop: no es error si S es inerte, y si lo es si no.
    assert neighborhood_median(H2, H2_LIVE, H2_CENTER, inert={"S"}) == 3.0
    with pytest.raises(ValueError):
        neighborhood_median(H2, H2_LIVE, H2_CENTER)
    with pytest.raises(ValueError):
        neighborhood_median(H2, H2_LIVE, H2_CENTER, inert={"T"})
    # Falta una vecina de un eje vivo, con S inerte: error.
    partial = {c: v for c, v in H2_LIVE.items() if c != (60, 30, 0.08)}
    with pytest.raises(ValueError, match="faltan.*" + re.escape(repr((60, 30, 0.08)))):
        neighborhood_median(H2, partial, H2_CENTER, inert={"S"})


@pytest.mark.parametrize("key", [(5, 100), (10, 125), (10,), (10, 100, 1), "10-100"])
def test_partial_median_key_outside_the_grid_is_an_error(key):
    with pytest.raises(ValueError, match="claves.*" + re.escape(repr(key))):
        neighborhood_median(H1, {**H1_INTERIOR, key: 0.0}, (10, 100))
    # Tambien con la grilla completa y una clave de mas.
    with pytest.raises(ValueError, match="claves.*" + re.escape(repr(key))):
        neighborhood_median(H1, {**_full(H1, H1_INTERIOR, 0.0), key: 0.0}, (10, 100))


def test_partial_median_empty_values_is_an_error():
    with pytest.raises(ValueError):
        neighborhood_median(H1, {}, (10, 100))


def test_nan_only_matters_in_the_cells_that_are_read():
    # En el centro o en una vecina que cuenta: error, con dict parcial o completo.
    for cell in H1_INTERIOR:
        with pytest.raises(ValueError, match="NaN"):
            neighborhood_median(H1, {**H1_INTERIOR, cell: math.nan}, (10, 100))
        with pytest.raises(ValueError, match="NaN"):
            neighborhood_median(H1, {**_full(H1, H1_INTERIOR, 0.0), cell: math.nan}, (10, 100))
    # En una celda que no se lee (fuera de la vecindad, o vecina de un eje inerte): no importa.
    assert neighborhood_median(H1, {**H1_INTERIOR, (20, 200): math.nan}, (10, 100)) == 3.0
    assert neighborhood_median(H1, {**_full(H1, H1_INTERIOR, 0.0), (1, 50): math.nan}, (10, 100)) == 3.0
    stop = dict.fromkeys(H2_STOP, math.nan)
    assert neighborhood_median(H2, H2_LIVE | stop, H2_CENTER, inert={"S"}) == 3.0
    with pytest.raises(ValueError, match="NaN"):
        neighborhood_median(H2, H2_LIVE | stop, H2_CENTER)


# --- choose_center ---------------------------------------------------------------------------


def _choose(calmars, trades=None, min_trades=MIN, inert=None):
    trades = trades if trades is not None else {k: _trades(G7) for k in calmars}
    inert = inert if inert is not None else {k: set() for k in calmars}
    return choose_center(G7, calmars, trades, min_trades, inert=inert)


def test_isolated_peak_does_not_beat_a_plateau():
    # Pico aislado de 50 en (1, 1) en los dos instrumentos; meseta de 1 alrededor de (4, 4).
    calmar = _surface(G7, 0.0, {(4, 4): 1.0})
    calmar[(1, 1)] = 50.0
    assert _choose({"BTC": calmar, "ETH": dict(calmar)}) == (4, 4)


def test_center_is_chosen_per_variant():
    # Misma grilla e instrumentos; cada variante tiene su superficie y su centro.
    long_ = {
        "BTC": _surface(G7, 0.0, {(1, 1): 2.0, (4, 4): 1.0}),
        "ETH": _surface(G7, 0.0, {(1, 1): 2.0, (4, 4): 1.0}),
    }
    both = {
        "BTC": _surface(G7, 0.0, {(1, 1): 0.5, (4, 4): 3.0}),
        "ETH": _surface(G7, 0.0, {(1, 1): 0.5, (4, 4): 3.0}),
    }
    assert _choose(long_) == (1, 1)
    assert _choose(both) == (4, 4)
    # Los ejes inertes tambien van por instrumento: el de ETH no toca la mediana de BTC.
    inert = {"BTC": set(), "ETH": {"a"}}
    assert _choose(both, inert=inert) == (4, 4)


def test_score_is_the_second_best_instrument():
    # Tres mesetas disjuntas; la vecindad de cada una es uniforme, asi la mediana es el valor.
    # (1, 1): 5, 0.5, 0.4 -> segunda 0.5   (1, 4): 3, 0.8, 0.1 -> 0.8   (4, 1): 0.7, 0.7, 0.7 -> 0.7
    centers = [(1, 1), (1, 4), (4, 1)]
    per_inst = {"BTC": (5.0, 3.0, 0.7), "ETH": (0.5, 0.8, 0.7), "PAXG": (0.4, 0.1, 0.7)}
    calmars = {k: _surface(G7, -1.0, dict(zip(centers, v, strict=True))) for k, v in per_inst.items()}
    # Con el maximo ganaria (1, 1); con el peor, (4, 1).
    assert _choose(calmars) == (1, 4)


def test_with_two_instruments_the_score_is_the_worst():
    # (1, 1): 5 y 0.5 -> 0.5; (4, 4): 1 y 1 -> 1.
    calmars = {
        "BTC": _surface(G7, -1.0, {(1, 1): 5.0, (4, 4): 1.0}),
        "ETH": _surface(G7, -1.0, {(1, 1): 0.5, (4, 4): 1.0}),
    }
    assert _choose(calmars) == (4, 4)


def test_single_instrument_uses_its_own_median():
    # H1: solo el oro.
    calmar = _surface(G7, 0.0, {(1, 1): 1.0, (4, 4): 2.0})
    assert _choose({"oro": calmar}) == (4, 4)


def test_corners_are_never_center():
    # La mejor vecindad es la de la esquina (0, 0): vale 9 con sus dos vecinas.
    calmar = {c: 0.0 for c in _cells(G7)}
    calmar.update({(0, 0): 9.0, (1, 0): 9.0, (0, 1): 9.0})
    # (0, 1) y (1, 0): [9, 9, 0, 0] -> 4,5; empatan a la misma distancia y va primero (0, 1).
    assert _choose({"oro": calmar}) == (0, 1)
    # Si solo la esquina tiene muestra, no hay centro.
    trades = {"oro": _trades(G7, eligible={(0, 0)})}
    assert _choose({"oro": calmar}, trades=trades) is None


def test_corner_is_excluded_in_three_params():
    calmar = {c: 0.0 for c in _cells(H2)}
    corner = (30, 20, 0.05)
    calmar.update({corner: 9.0, (60, 20, 0.05): 9.0, (30, 25, 0.05): 9.0, (30, 20, 0.08): 9.0})
    center = choose_center(H2, {"oro": calmar}, {"oro": _trades(H2)}, MIN, inert={"oro": set()})
    assert center != corner and not is_corner(H2, center)


def test_eligibility_needs_the_minimum_in_two_instruments():
    calmars = {
        "BTC": _surface(G7, -10.0, {(1, 1): 5.0, (4, 4): 1.0}),
        "ETH": _surface(G7, -10.0, {(1, 1): 5.0, (4, 4): 1.0}),
    }
    # (1, 1) llega al minimo solo en BTC: no es elegible.
    trades = {
        "BTC": _trades(G7),
        "ETH": {c: (MIN - 1 if c == (1, 1) else MIN) for c in _cells(G7)},
    }
    assert _choose(calmars, trades=trades) == (4, 4)
    # Exactamente el minimo alcanza.
    assert _choose(calmars, trades={"BTC": _trades(G7), "ETH": _trades(G7)}) == (1, 1)


def test_eligibility_two_of_three_instruments():
    calmars = {k: _surface(G7, -10.0, {(1, 1): 5.0, (4, 4): 1.0}) for k in ("BTC", "ETH", "PAXG")}
    # (1, 1) con muestra en BTC y PAXG, no en ETH: dos de tres alcanza.
    trades = {
        "BTC": _trades(G7),
        "ETH": {c: (0 if c == (1, 1) else MIN) for c in _cells(G7)},
        "PAXG": _trades(G7),
    }
    assert _choose(calmars, trades=trades) == (1, 1)
    # Con muestra solo en BTC, no.
    trades["PAXG"] = dict(trades["ETH"])
    assert _choose(calmars, trades=trades) == (4, 4)


def test_eligibility_with_a_single_instrument():
    calmar = _surface(G7, -10.0, {(1, 1): 5.0, (4, 4): 1.0})
    trades = {"oro": {c: (MIN - 1 if c == (1, 1) else MIN) for c in _cells(G7)}}
    assert _choose({"oro": calmar}, trades=trades) == (4, 4)


def test_no_eligible_cell_is_not_measurable():
    calmars = {"BTC": _surface(G7, 0.0, {(3, 3): 1.0}), "ETH": _surface(G7, 0.0, {(3, 3): 1.0})}
    # Cada celda llega al minimo en un solo instrumento.
    trades = {"BTC": _trades(G7), "ETH": _trades(G7, eligible=set())}
    assert _choose(calmars, trades=trades) is None
    assert _choose({"oro": calmars["BTC"]}, trades={"oro": _trades(G7, eligible=set())}) is None


def test_tie_at_four_decimals_goes_to_the_cell_nearest_the_middle():
    # (1, 1) a 4 pasos del medio (3, 3) vale apenas mas; (3, 4) esta a 1 paso. A cuatro decimales empatan.
    calmar = _surface(G7, 0.0, {(1, 1): 1.00004, (3, 4): 1.00001})
    assert _choose({"oro": calmar}) == (3, 4)
    # A la cuarta decimal ya no es empate: gana el mayor aunque este lejos.
    calmar = _surface(G7, 0.0, {(1, 1): 1.0001, (3, 4): 1.0})
    assert _choose({"oro": calmar}) == (1, 1)


def test_tie_at_the_same_distance_goes_to_the_first_in_grid_order():
    # (1, 3) y (5, 3) estan a 2 pasos del medio; (1, 3) va antes en la grilla aunque valga apenas menos.
    calmar = _surface(G7, 0.0, {(5, 3): 1.00004, (1, 3): 1.00001})
    assert _choose({"oro": calmar}) == (1, 3)


def test_tie_distance_on_an_even_axis():
    # H1: S tiene cuatro valores y su medio cae entre 100 y 150. Superficie plana: empatan todas
    # las no esquinas; (10, 100) y (10, 150) estan a 0,5 pasos y gana la primera.
    calmar = {c: 1.0 for c in _cells(H1)}
    center = choose_center(H1, {"oro": calmar}, {"oro": _trades(H1)}, MIN, inert={"oro": set()})
    assert center == (10, 100)


def test_instruments_must_match_across_the_three_dicts():
    calmar = _surface(G7, 0.0, {(3, 3): 1.0})
    with pytest.raises(ValueError):
        choose_center(G7, {"BTC": calmar}, {"ETH": _trades(G7)}, MIN, inert={"BTC": set()})
    with pytest.raises(ValueError):
        choose_center(G7, {"BTC": calmar}, {"BTC": _trades(G7)}, MIN, inert={})
    with pytest.raises(ValueError):
        choose_center(G7, {}, {}, MIN, inert={})


def test_every_cell_must_be_present():
    calmar = _surface(G7, 0.0, {(3, 3): 1.0})
    del calmar[(6, 6)]
    with pytest.raises(ValueError):
        _choose({"oro": calmar})


def test_choose_center_still_needs_the_full_grid_and_rejects_nan_anywhere():
    # La mediana acepta valores parciales; `choose_center` no: recorre toda la grilla.
    calmar = _surface(G7, 0.0, {(3, 3): 1.0})
    only = {"oro": _trades(G7, eligible={(3, 3)})}
    assert _choose({"oro": calmar}, trades=only) == (3, 3)
    # La vecindad de la unica celda elegible, sola, no alcanza.
    hood = {c: calmar[c] for c in [(3, 3), (2, 3), (4, 3), (3, 2), (3, 4)]}
    assert neighborhood_median(G7, hood, (3, 3)) == 1.0
    with pytest.raises(ValueError):
        _choose({"oro": hood}, trades=only)
    # Un NaN lejos de la unica celda elegible sigue siendo error, aunque esa mediana no lo lea.
    with_nan = {**calmar, (6, 6): math.nan}
    assert neighborhood_median(G7, with_nan, (3, 3)) == 1.0
    with pytest.raises(ValueError, match="NaN"):
        _choose({"oro": with_nan}, trades=only)
