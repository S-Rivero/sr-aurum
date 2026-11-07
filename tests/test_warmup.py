"""
Resolucion del timeframe base y del plan de carga de velas.
"""

from __future__ import annotations

import pytest

from sr_aurum.pipeline.warmup import calculate_candles, get_base_tf


def test_base_tf_is_the_most_granular():
    assert get_base_tf(["4h", "1h", "1d"]) == "1h"
    assert get_base_tf(["1d", "1w"]) == "1d"
    assert get_base_tf(["5m"]) == "5m"


def test_minutes_beat_months():
    """El orden es por granularidad, no alfabetico: '1M' es un mes, '1m' un minuto."""
    assert get_base_tf(["1M", "1m"]) == "1m"


def test_empty_timeframes_is_rejected():
    with pytest.raises(ValueError, match="no puede estar vacia"):
        get_base_tf([])


def test_unknown_timeframe_is_rejected():
    """
    Un typo de timeframe corrompe la alineacion MTF sin lanzar nada.

    '1H' no es '1h': si se colara, la hoja evaluaria contra un DataFrame que no
    es el que cree, o se alinearia con el ranking equivocado.
    """
    with pytest.raises(ValueError, match="Timeframes desconocidos"):
        get_base_tf(["1h", "1H"])


def test_candles_include_the_evaluated_bar():
    """El warmup son las velas previas; hace falta una mas, la que se evalua."""
    plan = calculate_candles({"5m": 40})
    assert plan["5m"]["candles"] == 41
    assert plan["5m"]["is_base"] is True


def test_candles_across_timeframes():
    plan = calculate_candles({"5m": 40, "4h": 35, "1d": 28})
    assert plan["5m"]["candles"] == 41
    assert plan["4h"]["candles"] == 36
    assert plan["1d"]["candles"] == 29
    assert plan["5m"]["is_base"] is True
    assert plan["4h"]["is_base"] is False
    assert plan["1d"]["is_base"] is False


def test_empty_warmup_gives_an_empty_plan():
    assert calculate_candles({}) == {}


def test_unknown_timeframe_in_plan_is_rejected():
    with pytest.raises(ValueError, match="Timeframes desconocidos"):
        calculate_candles({"1h": 20, "funky_tf": 20})
