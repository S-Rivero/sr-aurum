"""
Regla de decision del exploratorio (`research/decision.py`, seccion 5 del diseño):
el tablero completo de los seis criterios, la validacion cruzada de H1, el pase
de una variante y la conclusion.

Casos armados a mano. Los umbrales son los de partida de la seccion 5, escritos
aca: el codigo no tiene valores por defecto (los numeros viven en
`config/research/exploratorio.yaml`). Los bordes usan valores exactos en binario
(mitades, 0.6 = 6 / 10) para que "en el umbral" sea exactamente el umbral.
"""

from __future__ import annotations

import copy
import dataclasses
import math

import pytest

from sr_aurum.research.decision import (
    COMPARISONS,
    CROSSVAL_SERIES,
    CROSSVAL_VOTES,
    GO_COMPLETO,
    GO_REDUCIDO,
    NO_CORRIDO,
    NO_GO,
    NO_MEDIBLE,
    NO_PASA,
    PASA,
    PRIORIDAD_ALTA,
    PRIORIDAD_BAJA,
    PRIORIDAD_MEDIA,
    SE_CAE,
    CriterionResult,
    SmallResult,
    Thresholds,
    conclusion,
    evaluate_small,
    evaluate_variant,
    family_priority,
    h1_crossval_votes,
    priority,
    side_measurable,
    variant_passes,
    would_pass_without_funding,
)

FAMILIES = ("H1", "H2", "H3", "H4", "H5", "H6", "H7")

# Seccion 5, umbrales de partida, como los traeria el YAML del pre-registro. H6 y H7 son de
# tendencia (enmienda de la seccion 0.1): los minimos de H1 y H2.
PLAN = {
    "plateau_fraction": 0.5,
    "min_trades": {"H1": 30, "H2": 30, "H3": 60, "H4": 60, "H5": 60, "H6": 30, "H7": 30},
    "min_trades_verification": {"H1": 10, "H2": 10, "H3": 20, "H4": 20, "H5": 20, "H6": 10, "H7": 10},
    "min_side_trades": 10,
    "min_instruments": 2,
    "min_breakeven_cost": 0.003,
    "crossval_series_fraction": 0.6,
    "crossval_min_series": 8,
    "crossval_votes_fraction": 0.6,
    "crossval_min_votes": 5,
    "min_trades_small": {"H1": 20, "H2": 20, "H3": 30, "H4": 30, "H5": 30, "H6": 20, "H7": 20},
}
TH = Thresholds(**copy.deepcopy(PLAN))

# Las seis monedas de la lista cerrada de 1.5 y las siete series que no son monedas.
CURRENCIES = {"DEXUSEU", "DEXJPUS", "DEXUSUK", "DTWEXBGS", "DEXCAUS", "DEXSZUS"}
OTHERS = ("DCOILBRENTEU", "DHHNGSP", "NIKKEI225", "NASDAQCOM", "^DAX", "^FTM", "XAGUSD")


def _inst(*, gate=None, median=None, verification=None, **top):
    """Un instrumento que cumple todo, con lo que se pise. Calmar del centro 2.0: la mitad es 1.0."""
    m = {
        "gate": {"sharpe": 0.5, "calmar": 0.5},
        "median": {"sharpe": 1.0, "calmar": 1.5, "timing": 0.25},
        "center_calmar": 2.0,
        "neighbor_calmars": [1.75, 1.5, 1.25, 0.5],  # 4 vecinas: la tabla exige 3
        "n_trades": 100,
        "verification": {"timing_center": 0.125, "timing_median": 0.0625, "n_trades": 40},
        "breakeven": 0.006,
    }
    m["gate"].update(gate or {})
    m["median"].update(median or {})
    m["verification"].update(verification or {})
    m.update(top)
    return m


def _inputs(familia="H2", variante="both", crossval="omit", **instruments):
    inputs = {"familia": familia, "variante": variante, "instrumentos": instruments}
    if crossval != "omit":
        inputs["crossval"] = crossval
    return inputs


def _rows(results, criterio, instrumento=None):
    return [
        r for r in results if r.criterio == criterio and (instrumento is None or r.instrumento == instrumento)
    ]


def _one(results, criterio, instrumento, comparison):
    """La fila de una comparacion: el orden dentro de (criterio, instrumento) es el de `COMPARISONS`."""
    rows = _rows(results, criterio, instrumento)
    assert len(rows) == len(COMPARISONS[criterio])
    return rows[COMPARISONS[criterio].index(comparison)]


def _crossval(n_pos_others=7, n_others=7, n_pos_money=6, n_money=6):
    others = [s for s in OTHERS][:n_others]
    money = sorted(CURRENCIES)[:n_money]
    signs = {s: i < n_pos_others for i, s in enumerate(others)}
    signs |= {s: i < n_pos_money for i, s in enumerate(money)}
    return {"signs": signs, "currencies": set(CURRENCIES)}


# --- Tablero completo (A14) ------------------------------------------------------------------


def test_board_reports_every_criterion_with_its_margin():
    """Una variante que falla el criterio 1 igual reporta del 2 al 6, con valor, umbral y margen."""
    results = evaluate_variant(_inputs(BTC=_inst(median={"sharpe": 0.25}), ETH=_inst()), TH)

    assert sorted({r.criterio for r in results}) == [1, 2, 3, 4, 5, 6]
    assert [r.criterio for r in results] == sorted(r.criterio for r in results)
    for r in results:
        assert None not in (r.valor, r.umbral, r.margen), r
        assert r.margen == pytest.approx(r.valor - r.umbral)
    for name in ("BTC", "ETH"):
        for criterio in (1, 2, 3, 4, 6):
            assert len(_rows(results, criterio, name)) == len(COMPARISONS[criterio])

    sharpe = _one(results, 1, "BTC", "sharpe")
    assert (sharpe.estado, sharpe.valor, sharpe.umbral, sharpe.margen) == (NO_PASA, 0.25, 0.5, -0.25)
    for criterio in (2, 3, 4, 6):
        for r in _rows(results, criterio, "BTC"):
            assert r.estado == PASA and r.margen >= 0, r
    (c5,) = _rows(results, 5)
    assert (c5.estado, c5.instrumento, c5.valor, c5.umbral, c5.margen) == (NO_PASA, "ETH", 1.0, 2.0, -1.0)
    assert not variant_passes(results)


def test_each_row_is_one_comparison_in_the_documented_order():
    m = _inst()
    results = evaluate_variant(_inputs(BTC=m, ETH=_inst()), TH)
    expected = {
        (1, "sharpe"): (1.0, 0.5),
        (1, "calmar"): (1.5, 0.5),
        (1, "timing"): (0.25, 0.0),
        (2, "calmar_vecina"): (1.25, 1.0),  # la tercera mejor de 4 vecinas, contra la mitad de 2.0
        (3, "timing_centro"): (0.125, 0.0),
        (3, "timing_mediana"): (0.0625, 0.0),
        (4, "trades_descubrimiento"): (100.0, 30.0),
        (4, "trades_verificacion"): (40.0, 10.0),
        (6, "costo_ruptura"): (0.006, 0.003),
    }
    for (criterio, comparison), (valor, umbral) in expected.items():
        r = _one(results, criterio, "BTC", comparison)
        assert (r.valor, r.umbral, r.estado) == (valor, umbral, PASA), (criterio, comparison, r)
    (c5,) = _rows(results, 5)
    assert (c5.estado, c5.instrumento, c5.valor, c5.umbral) == (PASA, "BTC+ETH", 2.0, 2.0)
    assert variant_passes(results)


def test_every_criterion_failing_at_once_is_reported():
    bad = _inst(
        median={"sharpe": 0.0, "calmar": -1.0, "timing": -0.5},
        neighbor_calmars=[0.0, 0.0, 0.0, 0.0],
        verification={"timing_center": -0.1, "timing_median": -0.2},
        breakeven=0.001,
    )
    results = evaluate_variant(_inputs(BTC=bad, ETH=copy.deepcopy(bad)), TH)
    for name in ("BTC", "ETH"):
        for criterio in (1, 2, 3, 6):
            assert {r.estado for r in _rows(results, criterio, name)} == {NO_PASA}
            assert all(r.margen < 0 for r in _rows(results, criterio, name))
    (c5,) = _rows(results, 5)
    assert (c5.estado, c5.instrumento, c5.valor) == (NO_PASA, None, 0.0)


# --- Criterio 1 --------------------------------------------------------------------------------


def test_criterion1_uses_the_neighborhood_median_not_the_center():
    """El centro fue elegido: su Calmar alto no rescata una mediana de la vecindad que no supera el gate."""
    m = _inst(median={"calmar": 0.25}, gate={"calmar": 0.5}, center_calmar=4.0, neighbor_calmars=[2.0] * 4)
    r = _one(evaluate_variant(_inputs(BTC=m, ETH=_inst()), TH), 1, "BTC", "calmar")
    assert (r.valor, r.umbral, r.estado) == (0.25, 0.5, NO_PASA)

    m = _inst(median={"calmar": 1.0}, gate={"calmar": 0.5}, center_calmar=0.25, neighbor_calmars=[1.0] * 4)
    r = _one(evaluate_variant(_inputs(BTC=m, ETH=_inst()), TH), 1, "BTC", "calmar")
    assert (r.valor, r.estado) == (1.0, PASA)


@pytest.mark.parametrize(
    ("comparison", "override", "valor", "umbral", "estado"),
    [
        ("sharpe", {"median": {"sharpe": 0.5}}, 0.5, 0.5, NO_PASA),  # "supera": igualar no alcanza
        ("sharpe", {"median": {"sharpe": 0.5000001}}, 0.5000001, 0.5, PASA),
        ("calmar", {"median": {"calmar": 0.5}}, 0.5, 0.5, NO_PASA),
        ("calmar", {"median": {"calmar": 0.5000001}}, 0.5000001, 0.5, PASA),
        # Gate negativo: manda "Calmar positivo", estricto.
        ("calmar", {"gate": {"calmar": -0.5}, "median": {"calmar": 0.0}}, 0.0, 0.0, NO_PASA),
        ("calmar", {"gate": {"calmar": -0.5}, "median": {"calmar": 0.125}}, 0.125, 0.0, PASA),
        ("timing", {"median": {"timing": 0.0}}, 0.0, 0.0, NO_PASA),
        ("timing", {"median": {"timing": 1e-9}}, 1e-9, 0.0, PASA),
    ],
)
def test_criterion1_is_strict_at_the_threshold(comparison, override, valor, umbral, estado):
    r = _one(evaluate_variant(_inputs(BTC=_inst(**override), ETH=_inst()), TH), 1, "BTC", comparison)
    assert (r.valor, r.umbral, r.estado) == (valor, umbral, estado)
    assert r.margen == pytest.approx(valor - umbral)


# --- Criterio 2 --------------------------------------------------------------------------------


@pytest.mark.parametrize(("n", "required"), [(2, 2), (3, 3), (4, 3), (5, 4), (6, 5)])
def test_criterion2_requires_the_neighbors_of_the_border_table(n, required):
    """Exactamente la mitad del centro alcanza ("al menos"); una vecina exigida menos, no."""
    held = [1.0] * required + [0.25] * (n - required)
    r = _one(
        evaluate_variant(_inputs(BTC=_inst(neighbor_calmars=held), ETH=_inst()), TH),
        2,
        "BTC",
        "calmar_vecina",
    )
    assert (r.valor, r.umbral, r.margen, r.estado) == (1.0, 1.0, 0.0, PASA)

    short = [1.0] * (required - 1) + [0.25] * (n - required + 1)
    r = _one(
        evaluate_variant(_inputs(BTC=_inst(neighbor_calmars=short), ETH=_inst()), TH),
        2,
        "BTC",
        "calmar_vecina",
    )
    assert (r.valor, r.umbral, r.margen, r.estado) == (0.25, 1.0, -0.75, NO_PASA)

    below = [0.9999] * n
    r = _one(
        evaluate_variant(_inputs(BTC=_inst(neighbor_calmars=below), ETH=_inst()), TH),
        2,
        "BTC",
        "calmar_vecina",
    )
    assert r.estado == NO_PASA


def test_criterion2_without_a_rule_for_the_number_of_neighbors_is_an_error():
    with pytest.raises(ValueError, match="vecinas"):
        evaluate_variant(_inputs(BTC=_inst(neighbor_calmars=[1.0]), ETH=_inst()), TH)


# --- Criterio 3 --------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("center", "median", "estados"),
    [
        (0.125, 0.0625, (PASA, PASA)),
        (0.0, 0.0625, (NO_PASA, PASA)),
        (0.125, 0.0, (PASA, NO_PASA)),
        (-0.125, -0.0625, (NO_PASA, NO_PASA)),
    ],
)
def test_criterion3_needs_positive_timing_in_the_center_and_its_median(center, median, estados):
    m = _inst(verification={"timing_center": center, "timing_median": median})
    results = evaluate_variant(_inputs(BTC=m, ETH=_inst()), TH)
    rows = _rows(results, 3, "BTC")
    assert [(r.valor, r.umbral, r.estado) for r in rows] == [
        (center, 0.0, estados[0]),
        (median, 0.0, estados[1]),
    ]
    assert variant_passes(results) == (estados == (PASA, PASA))


# --- Equity en cero ------------------------------------------------------------------------------


def test_equity_at_zero_counts_as_negative_timing():
    """`timing_excess` da -inf si la corrida termino con el equity en cero: no pasa y el tablero sigue."""
    m = _inst(median={"timing": -math.inf}, verification={"timing_center": -math.inf})
    results = evaluate_variant(_inputs(BTC=m, ETH=_inst()), TH)
    timing = _one(results, 1, "BTC", "timing")
    center = _one(results, 3, "BTC", "timing_centro")
    for r in (timing, center):
        assert (r.estado, r.valor, r.margen) == (NO_PASA, -math.inf, -math.inf)
    assert sorted({r.criterio for r in results}) == [1, 2, 3, 4, 5, 6]
    assert not variant_passes(results)


# --- Criterio 4 --------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("familia", "n", "n_ver", "estados"),
    [
        ("H2", 30, 10, (PASA, PASA)),  # tendencia: 30 y un tercio, 10
        ("H2", 29, 10, (NO_MEDIBLE, PASA)),
        ("H2", 30, 9, (PASA, NO_MEDIBLE)),
        ("H3", 60, 20, (PASA, PASA)),  # momentum y reversion: 60 y 20
        ("H3", 59, 20, (NO_MEDIBLE, PASA)),
        ("H5", 60, 19, (PASA, NO_MEDIBLE)),
        ("H6", 30, 10, (PASA, PASA)),  # tendencia con dos medias (0.1): como H1 y H2
        ("H6", 29, 10, (NO_MEDIBLE, PASA)),
        ("H6", 30, 9, (PASA, NO_MEDIBLE)),
        ("H7", 30, 10, (PASA, PASA)),  # cruce de medias en cripto (0.1): como H1 y H2
        ("H7", 29, 10, (NO_MEDIBLE, PASA)),
        ("H7", 30, 9, (PASA, NO_MEDIBLE)),
    ],
)
def test_criterion4_sample_minimum_per_family(familia, n, n_ver, estados):
    m = _inst(n_trades=n, verification={"n_trades": n_ver})
    rows = _rows(evaluate_variant(_inputs(familia, BTC=m, ETH=_inst()), TH), 4, "BTC")
    assert [r.estado for r in rows] == list(estados)
    assert [r.margen for r in rows] == [
        n - TH.min_trades[familia],
        n_ver - TH.min_trades_verification[familia],
    ]


def test_instrument_below_the_sample_minimum_is_not_measurable_but_keeps_its_margins():
    """No medible: no cuenta ni a favor ni en contra, pero el tablero muestra por cuanto."""
    m = _inst(n_trades=29, median={"sharpe": 0.25})
    results = evaluate_variant(_inputs(BTC=m, ETH=_inst(), PAXG=_inst()), TH)
    for criterio in (1, 2, 3, 6):
        for r in _rows(results, criterio, "BTC"):
            assert r.estado == NO_MEDIBLE and r.margen is not None, r
    assert _one(results, 1, "BTC", "sharpe").margen == -0.25
    (c5,) = _rows(results, 5)
    assert (c5.estado, c5.instrumento) == (PASA, "ETH+PAXG")
    assert variant_passes(results)


def test_thresholds_do_not_relax_between_variants():
    """ "Solo largo" tiene un solo lado y el minimo es el mismo: no se baja a la mitad."""
    for n in (29, 30, 15):
        a = evaluate_variant(_inputs(variante="long", BTC=_inst(n_trades=n), ETH=_inst()), TH)
        b = evaluate_variant(_inputs(variante="both", BTC=_inst(n_trades=n), ETH=_inst()), TH)
        assert a == b
        assert _one(a, 4, "BTC", "trades_descubrimiento").estado == (PASA if n >= 30 else NO_MEDIBLE)


# --- Criterio 5 --------------------------------------------------------------------------------


def test_criterion5_names_the_pair_that_held_it():
    results = evaluate_variant(_inputs(BTC=_inst(median={"timing": 0.0}), ETH=_inst(), PAXG=_inst()), TH)
    (c5,) = _rows(results, 5)
    assert (c5.estado, c5.instrumento, c5.valor, c5.umbral, c5.margen) == (PASA, "ETH+PAXG", 2.0, 2.0, 0.0)
    assert variant_passes(results)


def test_criterion5_with_a_single_measurable_instrument_is_not_measurable():
    """ETH cumple 1 a 3 con sus metricas, pero es no medible: no suma."""
    results = evaluate_variant(_inputs(BTC=_inst(), ETH=_inst(verification={"n_trades": 9})), TH)
    (c5,) = _rows(results, 5)
    assert (c5.estado, c5.instrumento, c5.valor, c5.umbral) == (NO_MEDIBLE, "BTC", 1.0, 2.0)
    assert not variant_passes(results)


def test_criterion5_counts_only_instruments_that_hold_criteria_1_2_and_3():
    """BTC cumple 1, 2, 4 y 6 pero falla el 3 (timing de verificacion negativo): no cuenta ni se nombra."""
    btc = _inst(verification={"timing_center": -0.125})
    results = evaluate_variant(_inputs(BTC=btc, ETH=_inst()), TH)
    (c5,) = _rows(results, 5)
    assert (c5.estado, c5.instrumento, c5.valor, c5.umbral, c5.margen) == (NO_PASA, "ETH", 1.0, 2.0, -1.0)
    assert _one(results, 3, "BTC", "timing_centro").estado == NO_PASA
    for criterio in (1, 2, 4, 6):
        assert {r.estado for r in _rows(results, criterio, "BTC")} == {PASA}
    assert not variant_passes(results)


def test_criterion5_with_no_measurable_instrument():
    results = evaluate_variant(_inputs(BTC=_inst(n_trades=0), ETH=_inst(n_trades=1)), TH)
    (c5,) = _rows(results, 5)
    assert (c5.estado, c5.instrumento, c5.valor) == (NO_MEDIBLE, None, 0.0)
    assert not variant_passes(results)


def test_the_pass_needs_criterion6_in_the_instruments_that_hold_it():
    """El 5 cuenta 1 a 3; el pase pide ademas el 6 en los que lo sostienen, no en todos."""
    btc = _inst(breakeven=0.0025)
    results = evaluate_variant(_inputs(BTC=btc, ETH=_inst()), TH)
    (c5,) = _rows(results, 5)
    assert (c5.estado, c5.instrumento) == (PASA, "BTC+ETH")
    assert _one(results, 6, "BTC", "costo_ruptura").estado == NO_PASA
    assert not variant_passes(results)

    results = evaluate_variant(_inputs(BTC=copy.deepcopy(btc), ETH=_inst(), PAXG=_inst()), TH)
    assert variant_passes(results)


# --- Criterio 6 --------------------------------------------------------------------------------


@pytest.mark.parametrize(("breakeven", "estado"), [(0.003, PASA), (0.0029, NO_PASA), (0.0031, PASA)])
def test_criterion6_breakeven_of_at_least_30_bps(breakeven, estado):
    results = evaluate_variant(_inputs(BTC=_inst(breakeven=breakeven), ETH=_inst()), TH)
    r = _one(results, 6, "BTC", "costo_ruptura")
    assert (r.valor, r.umbral, r.estado) == (breakeven, 0.003, estado)
    assert r.margen == pytest.approx(breakeven - 0.003)
    assert variant_passes(results) == (estado == PASA)


# --- H1: el oro y la validacion cruzada ---------------------------------------------------------


def test_h1_second_count_treats_currencies_as_one_vote():
    """Seis monedas positivas y 3 de 7 series mas: 9 de 13 series (69%), pero 4 de 8 votos (50%)."""
    cv = _crossval(n_pos_others=3)
    votes = h1_crossval_votes(cv["signs"], cv["currencies"])
    assert votes == {
        "series": 13,
        "series_positivas": 9,
        "monedas": 6,
        "monedas_positivas": 6,
        "voto_monedas": True,
        "votos": 8,
        "votos_positivos": 4,
    }

    results = evaluate_variant(_inputs("H1", crossval=cv, XAUUSD=_inst()), TH)
    series = _rows(results, 5, CROSSVAL_SERIES)
    votes_rows = _rows(results, 5, CROSSVAL_VOTES)
    assert [(r.valor, r.estado) for r in series] == [(13.0, PASA), (9 / 13, PASA)]
    assert [(r.valor, r.umbral, r.estado) for r in votes_rows] == [(8.0, 5.0, PASA), (0.5, 0.6, NO_PASA)]
    assert not variant_passes(results)


@pytest.mark.parametrize(("n_pos_money", "vote"), [(4, True), (3, False), (2, False), (6, True)])
def test_h1_currencies_vote_positive_only_with_more_than_half(n_pos_money, vote):
    """3 a 3 no es "mas de la mitad": el voto de las monedas es negativo."""
    cv = _crossval(n_pos_money=n_pos_money)
    assert h1_crossval_votes(cv["signs"], cv["currencies"])["voto_monedas"] is vote


def test_h1_currencies_that_do_not_count_are_left_out():
    signs = {"DEXUSEU": True, "DEXJPUS": False, "NIKKEI225": True}
    votes = h1_crossval_votes(signs, set(CURRENCIES))
    assert (votes["monedas"], votes["voto_monedas"], votes["votos"], votes["votos_positivos"]) == (
        2,
        False,
        2,
        1,
    )
    votes = h1_crossval_votes({"NIKKEI225": True, "XAGUSD": False}, set(CURRENCIES))
    assert (votes["monedas"], votes["voto_monedas"], votes["votos"]) == (0, None, 2)


@pytest.mark.parametrize(
    ("cv_args", "estados", "passes"),
    [
        # 7 series y 6 monedas: 13 series, 8 votos. Todo positivo.
        ({}, (PASA, PASA, PASA, PASA), True),
        # 4 series y 6 monedas (4 positivas): 6 de 10 series y 3 de 5 votos, exactamente 60% en las dos.
        ({"n_others": 4, "n_pos_others": 2, "n_money": 6, "n_pos_money": 4}, (PASA, PASA, PASA, PASA), True),
        # 5 de 10 series (50%) con 3 de 5 votos (60%): falla la primera cuenta sola.
        (
            {"n_others": 4, "n_pos_others": 3, "n_money": 6, "n_pos_money": 2},
            (PASA, NO_PASA, PASA, PASA),
            False,
        ),
        # 7 series (todas positivas): falta muestra en la primera cuenta.
        ({"n_others": 7, "n_money": 0}, (NO_MEDIBLE, PASA, PASA, PASA), False),
        # 4 series y 4 monedas: 8 series, pero 5 votos justos.
        ({"n_others": 4, "n_pos_others": 3, "n_money": 4, "n_pos_money": 3}, (PASA, PASA, PASA, PASA), True),
        # 3 series y 5 monedas: 8 series, 4 votos.
        ({"n_others": 3, "n_money": 5}, (PASA, PASA, NO_MEDIBLE, PASA), False),
    ],
)
def test_h1_criterion5_needs_both_counts(cv_args, estados, passes):
    results = evaluate_variant(_inputs("H1", crossval=_crossval(**cv_args), XAUUSD=_inst()), TH)
    rows = _rows(results, 5)
    assert (rows[0].instrumento, rows[0].umbral, rows[0].estado) == ("XAUUSD", 1.0, PASA)
    assert [r.instrumento for r in rows[1:]] == [CROSSVAL_SERIES] * 2 + [CROSSVAL_VOTES] * 2
    assert [r.umbral for r in rows[1:]] == [8.0, 0.6, 5.0, 0.6]
    assert tuple(r.estado for r in rows[1:]) == estados
    assert variant_passes(results) is passes


def test_h1_crossval_is_not_run_when_gold_fails_the_other_five():
    gold = _inst(breakeven=0.0025)  # cumple 1 a 3, falla el 6
    results = evaluate_variant(_inputs("H1", crossval=None, XAUUSD=gold), TH)
    rows = _rows(results, 5)
    assert (rows[0].instrumento, rows[0].estado) == ("XAUUSD", PASA)
    assert [(r.instrumento, r.valor, r.margen, r.estado) for r in rows[1:]] == [
        (CROSSVAL_SERIES, None, None, NO_CORRIDO),
        (CROSSVAL_SERIES, None, None, NO_CORRIDO),
        (CROSSVAL_VOTES, None, None, NO_CORRIDO),
        (CROSSVAL_VOTES, None, None, NO_CORRIDO),
    ]
    assert [r.umbral for r in rows[1:]] == [8.0, 0.6, 5.0, 0.6]
    assert not variant_passes(results)
    with pytest.raises(ValueError, match="no cumplio los otros cinco"):
        evaluate_variant(_inputs("H1", crossval=_crossval(), XAUUSD=gold), TH)


def test_h1_not_yet_run_crossval_is_not_a_pass():
    results = evaluate_variant(_inputs("H1", crossval=None, XAUUSD=_inst()), TH)
    assert [r.estado for r in _rows(results, 5)] == [PASA] + [NO_CORRIDO] * 4
    assert not variant_passes(results)


def test_h1_gold_not_measurable():
    results = evaluate_variant(_inputs("H1", crossval=None, XAUUSD=_inst(n_trades=29)), TH)
    rows = _rows(results, 5)
    assert (rows[0].estado, rows[0].instrumento) == (NO_MEDIBLE, None)
    assert [r.estado for r in rows[1:]] == [NO_CORRIDO] * 4
    assert not variant_passes(results)


def test_crossval_belongs_to_h1_only():
    with pytest.raises(ValueError, match="claves"):
        evaluate_variant(_inputs("H2", crossval=None, BTC=_inst(), ETH=_inst()), TH)
    with pytest.raises(ValueError, match="claves"):
        evaluate_variant(_inputs("H1", XAUUSD=_inst()), TH)
    with pytest.raises(ValueError, match="un solo instrumento"):
        evaluate_variant(_inputs("H1", crossval=None, XAUUSD=_inst(), PAXG=_inst()), TH)


@pytest.mark.parametrize("familia", ["H6", "H7"])
def test_amendment_families_are_evaluated_like_the_other_crypto_ones(familia):
    """
    Enmienda de 0.1: el criterio 5 pide dos instrumentos medibles (BTC y ETH),
    como en H3, H4 y H5, y no hay validacion cruzada (es solo de H1).
    """
    results = evaluate_variant(_inputs(familia, BTC=_inst(), ETH=_inst()), TH)
    (c5,) = _rows(results, 5)
    assert (c5.estado, c5.instrumento, c5.valor, c5.umbral) == (PASA, "BTC+ETH", 2.0, 2.0)
    assert variant_passes(results)

    results = evaluate_variant(_inputs(familia, BTC=_inst(), ETH=_inst(n_trades=29)), TH)
    (c5,) = _rows(results, 5)
    assert (c5.estado, c5.instrumento, c5.valor, c5.umbral) == (NO_MEDIBLE, "BTC", 1.0, 2.0)
    assert not variant_passes(results)

    with pytest.raises(ValueError, match="claves"):
        evaluate_variant(_inputs(familia, crossval=None, BTC=_inst(), ETH=_inst()), TH)


# --- Pase y conclusion --------------------------------------------------------------------------


def test_variant_passes_rejects_something_that_is_not_a_board():
    with pytest.raises(ValueError, match="tablero"):
        variant_passes([])
    with pytest.raises(ValueError, match="tablero"):
        variant_passes([CriterionResult(1, "BTC", 1.0, 0.5, 0.5, PASA)])


@pytest.mark.parametrize(
    ("passed", "expected"),
    [
        ({}, NO_GO),
        ({f: [] for f in FAMILIES}, NO_GO),
        ({"H1": ["long"]}, GO_REDUCIDO),
        ({"H1": ["both"], "H3": []}, GO_REDUCIDO),
        ({"H1": ["long", "both"]}, GO_REDUCIDO),
        ({"H4": ["both"]}, GO_COMPLETO),
        ({"H2": ["long"], "H1": ["long"]}, GO_COMPLETO),
        ({"H5": ["long", "both"]}, GO_COMPLETO),
        # Enmienda de 0.1: el GO completo es "alguna variante de H2 a H7".
        ({"H6": ["long"]}, GO_COMPLETO),
        ({"H6": ["both"], "H1": ["long", "both"]}, GO_COMPLETO),
        ({"H1": ["long"], "H6": []}, GO_REDUCIDO),
        ({"H7": ["both"]}, GO_COMPLETO),
        ({"H7": ["long"], "H1": ["long"]}, GO_COMPLETO),
        ({"H1": ["both"], "H6": [], "H7": []}, GO_REDUCIDO),
    ],
)
def test_conclusion(passed, expected):
    assert conclusion(passed) == expected


@pytest.mark.parametrize("passed", [{"H9": ["long"]}, {"h2": ["long"]}, {"H2": ["short"]}, {"H2": "long"}])
def test_conclusion_rejects_unknown_families_and_variants(passed):
    with pytest.raises(ValueError):
        conclusion(passed)


# --- Chicas (seccion 5) -------------------------------------------------------------------------


@pytest.mark.parametrize("familia", FAMILIES)
def test_small_minimum_per_family_at_the_border(familia):
    """En el minimo de la familia la chica es medible; uno menos, no (y no entra a la suma)."""
    minimum = PLAN["min_trades_small"][familia]
    r = evaluate_small({"SOL": (0.25, minimum), "XRP": (-1.0, minimum - 1)}, familia, TH)
    assert r == SmallResult(PASA, 0.25, ("SOL",))

    r = evaluate_small({"SOL": (0.25, minimum - 1), "XRP": (-1.0, minimum - 1)}, familia, TH)
    assert r == SmallResult(NO_MEDIBLE, None, ())


def test_small_minimum_is_the_one_of_the_plan():
    """Tendencia 20, el resto 30: 25 trades es medible en H2, H6 y H7, y no en H3."""
    assert evaluate_small({"SOL": (0.5, 25)}, "H2", TH).estado == PASA
    assert evaluate_small({"SOL": (0.5, 25)}, "H6", TH).estado == PASA
    assert evaluate_small({"SOL": (0.5, 25)}, "H7", TH).estado == PASA
    assert evaluate_small({"SOL": (0.5, 25)}, "H3", TH).estado == NO_MEDIBLE


@pytest.mark.parametrize(
    ("results", "expected"),
    [
        ({"SOL": (0.5, 40), "XRP": (-0.25, 40)}, SmallResult(PASA, 0.25, ("SOL", "XRP"))),
        ({"SOL": (0.25, 40), "XRP": (-0.5, 40)}, SmallResult(NO_PASA, -0.25, ("SOL", "XRP"))),
        # Suma cero: "no pasa", no "pasa".
        ({"SOL": (0.25, 40), "XRP": (-0.25, 40)}, SmallResult(NO_PASA, 0.0, ("SOL", "XRP"))),
        ({"SOL": (0.0, 40)}, SmallResult(NO_PASA, 0.0, ("SOL",))),
        # La no medible no entra: sin XRP la suma seria negativa.
        ({"SOL": (-0.25, 40), "XRP": (1.0, 29)}, SmallResult(NO_PASA, -0.25, ("SOL",))),
        ({"SOL": (0.25, 29), "XRP": (-1.0, 0)}, SmallResult(NO_MEDIBLE, None, ())),
        # Equity en cero en una chica: exceso -inf, cuenta como negativo.
        ({"SOL": (-math.inf, 40), "XRP": (5.0, 40)}, SmallResult(NO_PASA, -math.inf, ("SOL", "XRP"))),
    ],
)
def test_small_sum_of_the_measurable_ones(results, expected):
    assert evaluate_small(results, "H3", TH) == expected


@pytest.mark.parametrize(
    ("results", "familia"),
    [
        ({}, "H2"),
        ({"SOL": (0.25, 40)}, "H9"),
        ({"SOL": (math.nan, 40)}, "H2"),
        ({"SOL": (0.25, 40.0)}, "H2"),
        ({"SOL": (0.25, -1)}, "H2"),
        ({"SOL": 0.25}, "H2"),
        ({"": (0.25, 40)}, "H2"),
        ({"SOL": (math.inf, 40), "XRP": (-math.inf, 40)}, "H2"),
    ],
)
def test_small_rejects_malformed_inputs(results, familia):
    with pytest.raises(ValueError):
        evaluate_small(results, familia, TH)


# Paso 15b: `None` es una chica sin ventana operable segun el pre-registro (no se pudo correr).


@pytest.mark.parametrize(
    ("measurable", "expected"),
    [
        ({"XRP": (0.5, 40)}, SmallResult(PASA, 0.5, ("XRP",))),
        ({"XRP": (-0.25, 40)}, SmallResult(NO_PASA, -0.25, ("XRP",))),
        ({"XRP": (0.0, 40)}, SmallResult(NO_PASA, 0.0, ("XRP",))),
        ({"XRP": (1.0, 29)}, SmallResult(NO_MEDIBLE, None, ())),  # la que corrio no llega al minimo
    ],
)
def test_small_without_an_operable_window_is_not_measurable_and_does_not_add(measurable, expected):
    """Mezclada con una chica que corrio, el resultado es el de esa chica sola."""
    assert evaluate_small({"SOL": None, **measurable}, "H3", TH) == expected
    assert evaluate_small({**measurable, "SOL": None}, "H3", TH) == expected
    assert evaluate_small(measurable, "H3", TH) == expected


@pytest.mark.parametrize("familia", FAMILIES)
def test_small_with_no_operable_window_at_all_is_not_measurable(familia):
    r = evaluate_small({"SOL": None, "XRP": None}, familia, TH)
    assert r == SmallResult(NO_MEDIBLE, None, ())
    assert evaluate_small({"SOL": None}, familia, TH) == r
    # Tabla de la seccion 5: pasa en las grandes y no medible en las chicas es prioridad media.
    assert priority(True, r) == PRIORIDAD_MEDIA


def test_small_never_run_is_still_an_error():
    """`{}` es "no se corrio", no "no medible"; y `None` no afloja el resto de la validacion."""
    with pytest.raises(ValueError, match="no vacio"):
        evaluate_small({}, "H1", TH)
    for bad in ({"": None}, {"SOL": None, "XRP": 0.25}, {"SOL": None, "XRP": ()}, {"SOL": None, 7: None}):
        with pytest.raises(ValueError):
            evaluate_small(bad, "H1", TH)
    with pytest.raises(ValueError):
        evaluate_small({"SOL": None}, "H9", TH)


@pytest.mark.parametrize(
    ("estado", "suma", "medibles"),
    [
        ("no corrido", None, ()),
        ("no corrido", -0.25, ("SOL",)),  # las chicas no tienen "no corrido": se corrieron o no hay resultado
        (PASA, 0.0, ("SOL",)),
        (NO_PASA, 0.25, ("SOL",)),
        (PASA, None, ("SOL",)),
        (PASA, 0.25, ()),
        (NO_MEDIBLE, 0.0, ()),
        (NO_MEDIBLE, None, ("SOL",)),
        (PASA, 0.25, ["SOL"]),
        (PASA, 0.25, ("SOL", "SOL")),
    ],
)
def test_small_result_rejects_incoherent_states(estado, suma, medibles):
    with pytest.raises(ValueError):
        SmallResult(estado, suma, medibles)


# --- Prioridad (tabla de la seccion 5) -----------------------------------------------------------


@pytest.mark.parametrize(
    ("pasa_grandes", "chicas", "expected"),
    [
        (True, SmallResult(PASA, 0.25, ("SOL", "XRP")), PRIORIDAD_ALTA),
        (True, SmallResult(NO_PASA, 0.0, ("SOL",)), PRIORIDAD_BAJA),
        (True, SmallResult(NO_MEDIBLE, None, ()), PRIORIDAD_MEDIA),
        (False, None, SE_CAE),
    ],
)
def test_priority_table(pasa_grandes, chicas, expected):
    assert priority(pasa_grandes, chicas) == expected


def test_priority_strings_are_the_plan_ones():
    assert (PRIORIDAD_ALTA, PRIORIDAD_BAJA, PRIORIDAD_MEDIA, SE_CAE) == ("alta", "baja", "media", "se cae")


@pytest.mark.parametrize(
    ("pasa_grandes", "chicas"),
    [
        (False, SmallResult(PASA, 0.25, ("SOL",))),  # no paso: las chicas no se corren
        (False, SmallResult(NO_MEDIBLE, None, ())),
        (True, None),  # paso: las chicas se corren
        (1, SmallResult(PASA, 0.25, ("SOL",))),
        (True, PASA),
    ],
)
def test_priority_rejects_impossible_combinations(pasa_grandes, chicas):
    with pytest.raises(ValueError):
        priority(pasa_grandes, chicas)


# --- Prioridad de la familia (P2 del paso 9f) ---------------------------------------------------

_RANKED = (PRIORIDAD_ALTA, PRIORIDAD_MEDIA, PRIORIDAD_BAJA, SE_CAE)  # de la mejor a la peor


@pytest.mark.parametrize(
    ("long", "both", "expected"),
    [
        (PRIORIDAD_MEDIA, PRIORIDAD_BAJA, PRIORIDAD_MEDIA),  # gana media: PRIORIDADES no es un rango
        (PRIORIDAD_BAJA, PRIORIDAD_MEDIA, PRIORIDAD_MEDIA),
        (SE_CAE, PRIORIDAD_BAJA, PRIORIDAD_BAJA),  # "se cae" con algo mejor
        (PRIORIDAD_ALTA, SE_CAE, PRIORIDAD_ALTA),
        (PRIORIDAD_MEDIA, PRIORIDAD_ALTA, PRIORIDAD_ALTA),
        (SE_CAE, SE_CAE, SE_CAE),  # las dos iguales
        (PRIORIDAD_BAJA, PRIORIDAD_BAJA, PRIORIDAD_BAJA),
    ],
)
def test_family_priority_is_the_one_of_the_best_variant(long, both, expected):
    assert family_priority({"long": long, "both": both}) == expected


@pytest.mark.parametrize("variante", ["long", "both"])
@pytest.mark.parametrize("prioridad", _RANKED)
def test_family_priority_with_a_single_variant(variante, prioridad):
    assert family_priority({variante: prioridad}) == prioridad


def test_family_priority_follows_the_explicit_rank_for_every_pair():
    for i, mejor in enumerate(_RANKED):
        for peor in _RANKED[i:]:
            assert family_priority({"long": mejor, "both": peor}) == mejor
            assert family_priority({"long": peor, "both": mejor}) == mejor


@pytest.mark.parametrize(
    ("por_variante", "match"),
    [
        ({}, "no vacio"),
        ([("long", PRIORIDAD_ALTA)], "no vacio"),  # no es un mapping
        ({"short": PRIORIDAD_ALTA}, "variante 'short' no es una de"),  # fuera de VARIANTES
        ({"long": PRIORIDAD_ALTA, "corto": PRIORIDAD_BAJA}, "variante 'corto' no es una de"),
        ({"long": "altisima"}, "prioridad 'altisima' de 'long' no es una de"),  # desconocida
        ({"long": PRIORIDAD_BAJA, "both": "Media"}, "prioridad 'Media' de 'both' no es una de"),
        ({"long": None}, "prioridad None de 'long' no es una de"),
    ],
)
def test_family_priority_rejects_unknown_inputs(por_variante, match):
    with pytest.raises(ValueError, match=match):
        family_priority(por_variante)


# --- "Pasaria sin funding" ----------------------------------------------------------------------


_PASSING = evaluate_variant(_inputs(BTC=_inst(), ETH=_inst()), TH)
_FAILING = evaluate_variant(_inputs(BTC=_inst(median={"timing": -0.25}), ETH=_inst()), TH)


@pytest.mark.parametrize(
    ("board_con", "board_sin", "expected"),
    [
        (_FAILING, _PASSING, True),  # el unico caso
        (_PASSING, _PASSING, False),  # pasa con funding: es un pase, no una etiqueta
        (_PASSING, _FAILING, False),
        (_FAILING, _FAILING, False),
    ],
)
def test_would_pass_without_funding_long(board_con, board_sin, expected):
    assert variant_passes(_PASSING) and not variant_passes(_FAILING)
    assert would_pass_without_funding("long", board_con, board_sin) is expected


@pytest.mark.parametrize("boards", [(_FAILING, _PASSING), (_PASSING, _PASSING), (_PASSING, _FAILING)])
def test_would_pass_without_funding_is_never_for_both(boards):
    assert would_pass_without_funding("both", *boards) is False


def test_would_pass_without_funding_rejects_bad_inputs():
    with pytest.raises(ValueError, match="variante"):
        would_pass_without_funding("short", _FAILING, _PASSING)
    with pytest.raises(ValueError, match="tablero"):
        would_pass_without_funding("long", _FAILING, [])
    other = evaluate_variant(_inputs(BTC=_inst(), PAXG=_inst()), TH)
    with pytest.raises(ValueError, match="misma variante"):
        would_pass_without_funding("long", _FAILING, other)


# --- Lado no medible ----------------------------------------------------------------------------


def test_side_measurable_at_the_border():
    """Un lado con menos de `min_side_trades` (10) trades es "lado no medible"."""
    assert side_measurable(10, TH)
    assert not side_measurable(9, TH)
    assert not side_measurable(0, TH)


@pytest.mark.parametrize("n", [-1, 9.0, True, None])
def test_side_measurable_rejects_non_counts(n):
    with pytest.raises(ValueError):
        side_measurable(n, TH)


def test_small_and_side_read_their_thresholds():
    """Los minimos salen de `Thresholds`, no del codigo."""
    th = Thresholds(
        **(copy.deepcopy(PLAN) | {"min_side_trades": 3, "min_trades_small": dict.fromkeys(FAMILIES, 5)})
    )
    assert side_measurable(3, th) and not side_measurable(2, th)
    assert evaluate_small({"SOL": (0.25, 5)}, "H4", th).estado == PASA
    assert evaluate_small({"SOL": (0.25, 4)}, "H4", th).estado == NO_MEDIBLE


# --- Umbrales y entradas -------------------------------------------------------------------------


def test_thresholds_have_no_defaults_and_come_whole_from_a_mapping():
    with pytest.raises(TypeError):
        Thresholds()
    partial = {k: v for k, v in PLAN.items() if k != "min_breakeven_cost"}
    with pytest.raises(TypeError):
        Thresholds(**partial)
    with pytest.raises(TypeError):
        Thresholds(**PLAN, extra=1)
    for field in dataclasses.fields(Thresholds):
        assert field.default is dataclasses.MISSING and field.default_factory is dataclasses.MISSING


def test_thresholds_are_frozen_and_copy_their_mappings():
    source = copy.deepcopy(PLAN)
    th = Thresholds(**source)
    source["min_trades"]["H2"] = 1
    assert th.min_trades["H2"] == 30
    with pytest.raises(TypeError):
        th.min_trades["H2"] = 1
    with pytest.raises(dataclasses.FrozenInstanceError):
        th.min_instruments = 1


@pytest.mark.parametrize(
    "override",
    [
        {"plateau_fraction": 0.0},
        {"plateau_fraction": 1.5},
        {"crossval_series_fraction": 0.0},
        {"crossval_votes_fraction": 60},
        {"crossval_min_series": 0},
        {"min_instruments": 1.5},
        {"min_breakeven_cost": 0.0},
        {"min_breakeven_cost": math.nan},
        {"min_trades": {"H1": 30, "H2": 30, "H3": 60, "H4": 60}},
        # Falta solo la ultima familia nueva: las seis de antes ya no alcanzan.
        {"min_trades": {"H1": 30, "H2": 30, "H3": 60, "H4": 60, "H5": 60, "H6": 30}},
        {"min_trades_verification": {"H1": 10, "H2": 10, "H3": 20, "H4": 20, "H5": 20, "H6": 10, "H7": 0}},
        {"min_trades_small": {"H1": 20, "H2": 20, "H3": 30, "H4": 30, "H5": 30, "H6": 20, "H7": True}},
    ],
)
def test_thresholds_reject_values_out_of_range(override):
    with pytest.raises(ValueError):
        Thresholds(**(copy.deepcopy(PLAN) | override))


@pytest.mark.parametrize(
    "bad",
    [
        _inst(median={"calmar": math.nan}),
        _inst(neighbor_calmars=[1.0, math.nan, 1.0]),
        _inst(n_trades=30.0),
        _inst(breakeven=None),
        {k: v for k, v in _inst().items() if k != "breakeven"},
    ],
)
def test_malformed_inputs_are_rejected(bad):
    with pytest.raises(ValueError):
        evaluate_variant(_inputs(BTC=bad, ETH=_inst()), TH)


def test_unknown_family_or_variant_is_rejected():
    with pytest.raises(ValueError, match="familia"):
        evaluate_variant(_inputs("H9", BTC=_inst(), ETH=_inst()), TH)
    with pytest.raises(ValueError, match="variante"):
        evaluate_variant(_inputs(variante="short", BTC=_inst(), ETH=_inst()), TH)
