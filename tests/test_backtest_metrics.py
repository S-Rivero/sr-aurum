"""
Metricas del exploratorio (`backtest/metrics.py`, seccion 2.1 y 4 del diseño).

Casos armados a mano: velas y trades sinteticos de `tests/helpers_backtest.py`.
Las referencias no repiten la cuenta del modulo: salen de numeros elegidos para
que la respuesta tenga forma cerrada (raices exactas, retornos que se
telescopan, desvios de una serie alternada) o de otra derivacion (la cuenta en
unidades de `test_backtest_position.py`, `trade_net` contra la raiz del costo).
"""

from __future__ import annotations

import math
from statistics import NormalDist

import numpy as np
import pandas as pd
import pytest

from sr_aurum.backtest import metrics
from sr_aurum.backtest.metrics import (
    adverse_drawdown,
    breakeven_cost,
    cagr,
    cagr_at_target_dd,
    calmar,
    deflated_sharpe,
    longest_flat_days,
    max_drawdown,
    passive_log_returns,
    shared_trades_fraction,
    sharpe,
    side_fractions,
    timing_excess,
    trade_profile,
    trade_stats,
    trades_hash,
)
from sr_aurum.backtest.position import CostSpec, equity_curve, funding_by_candle, trade_net

from .helpers_backtest import funding_events, make_trade, synthetic_ohlcv

ZERO = CostSpec(0.0, 0.0)
NO_EVENTS = funding_events({})  # una serie sin funding (el oro): vacia, con DatetimeIndex
COST = CostSpec(0.004, 0.001)  # c = 0,5%: grande a proposito
CLOSES = [100.0, 102.0, 101.0, 99.0, 103.0, 104.0, 98.0, 100.0, 97.0, 101.0, 105.0, 104.0]


def _ohlc(closes=CLOSES, freq: str = "1h") -> pd.DataFrame:
    """Velas con mecha de 1 por arriba y por abajo del cuerpo; cada una abre en el cierre anterior."""
    closes = np.asarray(closes, dtype=float)
    opens = np.concatenate(([closes[0]], closes[:-1]))
    return synthetic_ohlcv(
        closes,
        opens=opens,
        highs=np.maximum(opens, closes) + 1.0,
        lows=np.minimum(opens, closes) - 1.0,
        freq=freq,
    )


def _candles(rows: list[tuple[float, float, float, float]], freq: str = "1h") -> pd.DataFrame:
    """Velas dadas como (open, high, low, close)."""
    o, h, l, c = (list(col) for col in zip(*rows, strict=True))
    return synthetic_ohlcv(c, opens=o, highs=h, lows=l, freq=freq)


def _series(values, start="2024-01-01", freq="1D") -> pd.Series:
    index = pd.date_range(start, periods=len(values), freq=freq, tz="UTC")
    return pd.Series(np.asarray(values, dtype=float), index=index, name="equity")


# ---------------------------------------------------------------------------
# 1. Equity: CAGR, drawdown, Calmar, Sharpe, tramo plano
# ---------------------------------------------------------------------------


def test_cagr_uses_calendar_days():
    """
    1461 dias (cuatro años con un 29 de febrero) de la apertura de la primera
    vela al cierre de la ultima, y el equity se duplica: CAGR = 2^(1/4) - 1,
    con velas diarias, horarias o solo en dias habiles.
    """
    expected = 2.0**0.25 - 1.0
    daily = np.linspace(1.0, 2.0, 1461)
    assert cagr(_series(daily)) == pytest.approx(expected, rel=1e-12)
    hourly = np.linspace(1.0, 2.0, 1461 * 24)
    assert cagr(_series(hourly, freq="1h")) == pytest.approx(expected, rel=1e-12)
    # Lunes 2024-01-01 a viernes 2027-12-31: la ultima vela cierra el 2028-01-01.
    business = pd.bdate_range("2024-01-01", "2027-12-31", tz="UTC")
    weekdays = pd.Series(np.linspace(1.0, 2.0, len(business)), index=business)
    assert cagr(weekdays) == pytest.approx(expected, rel=1e-12)


def test_cagr_of_a_wiped_out_equity_is_minus_one():
    assert cagr(_series([0.5, 0.0, 0.0])) == -1.0


def test_max_drawdown_counts_the_initial_capital():
    assert max_drawdown(_series([0.8, 0.9, 1.1, 0.55, 1.2])) == pytest.approx(0.5)
    # La primera vela ya pierde contra el capital inicial 1.0, que no es una fila.
    assert max_drawdown(_series([0.8, 0.9])) == pytest.approx(0.2)
    assert max_drawdown(_series([1.0, 1.1, 1.2])) == 0.0
    assert max_drawdown(_series([0.5, 0.0, 0.0])) == 1.0


def test_calmar_is_cagr_over_drawdown():
    values = np.linspace(1.0, 2.0, 1461)
    values[700] = values[699] * 0.75  # una caida de 25% en la mitad
    equity = _series(values)
    assert max_drawdown(equity) == pytest.approx(0.25)
    assert calmar(equity) == pytest.approx((2.0**0.25 - 1.0) / 0.25, rel=1e-12)
    # Sin caida: infinito si gano, cero si no se movio.
    assert calmar(_series(np.linspace(1.0, 1.5, 30))) == math.inf
    assert calmar(_series(np.ones(30))) == 0.0


def _alternating_days(days: pd.DatetimeIndex, hours_per_day: int) -> pd.Series:
    """
    Equity cuyo ultimo valor de cada dia rinde +2% y -1% alternados (el primero,
    contra el capital inicial). Las horas del medio llevan ruido que no tiene
    que contar.
    """
    rng = np.random.default_rng(3)
    daily = np.cumprod([1.02 if k % 2 == 0 else 0.99 for k in range(len(days))])
    labels, values = [], []
    for day, close in zip(days, daily, strict=True):
        hours = pd.date_range(day, periods=hours_per_day, freq="1h")
        labels.extend(hours)
        values.extend(list(close * (1.0 + rng.uniform(-0.05, 0.05, hours_per_day - 1))) + [close])
    return pd.Series(values, index=pd.DatetimeIndex(labels), name="equity")


def test_sharpe_annualizes_with_365_when_every_day_has_a_bar():
    """
    Diez retornos diarios +2%, -1%, ...: media 0,005 y desvio muestral
    0,015 x sqrt(10/9), asi que el Sharpe diario es 1/sqrt(10).
    """
    days = pd.date_range("2024-03-04", periods=10, freq="1D", tz="UTC")
    equity = _alternating_days(days, 24)
    assert sharpe(equity) == pytest.approx(math.sqrt(365 / 10), rel=1e-12)


def test_sharpe_annualizes_with_252_without_a_bar_every_day():
    """Los mismos diez retornos en dias habiles (dos semanas sin el fin de semana)."""
    days = pd.bdate_range("2024-03-04", periods=10, tz="UTC")
    assert sharpe(_alternating_days(days, 1)) == pytest.approx(math.sqrt(252 / 10), rel=1e-12)
    assert sharpe(_alternating_days(days, 6)) == pytest.approx(math.sqrt(252 / 10), rel=1e-12)


def test_sharpe_takes_the_utc_day():
    """El mismo equity con otra zona horaria en el indice da lo mismo: los dias son UTC."""
    days = pd.date_range("2024-03-04", periods=10, freq="1D", tz="UTC")
    equity = _alternating_days(days, 24)
    shifted = equity.tz_convert("America/New_York")
    assert sharpe(shifted) == pytest.approx(sharpe(equity), rel=1e-12)


def test_sharpe_edges():
    assert math.isnan(sharpe(_series([1.1])))  # un solo retorno
    assert sharpe(_series(np.ones(5))) == 0.0  # sin movimiento


def test_longest_flat_days_runs_between_strict_new_highs():
    """
    Velas diarias; maximos al cierre del dia 0 (1.1) y del dia 5 (1.15). El dia
    2 vuelve a 1.1 pero no lo supera: no corta el tramo. Tramos: del capital
    inicial al cierre del dia 0 (1 dia), del dia 0 al 5 (5 dias), del 5 al
    cierre del ultimo (3 dias).
    """
    equity = _series([1.1, 1.0, 1.1, 1.05, 1.08, 1.15, 1.15, 1.12, 1.14])
    assert longest_flat_days(equity) == pytest.approx(5.0)


def test_longest_flat_days_counts_the_open_tail_and_hours():
    # Un maximo al cierre del dia 0 y nunca mas: el tramo llega al cierre del ultimo dia.
    assert longest_flat_days(_series([1.2, 1.0, 1.0, 1.0])) == pytest.approx(3.0)
    # Sin ganar nunca, toda la corrida es plana: 36 velas horarias son 1,5 dias.
    assert longest_flat_days(_series(np.full(36, 0.99), freq="1h")) == pytest.approx(1.5)


@pytest.mark.parametrize(
    "bad",
    [
        pd.Series([], dtype=float),
        pd.Series([1.0, 1.1], index=[0, 1]),
        _series([1.0, -0.1]),
        _series([1.0, float("nan")]),
    ],
)
def test_equity_metrics_reject_a_broken_equity(bad):
    with pytest.raises(ValueError):
        max_drawdown(bad)


# ---------------------------------------------------------------------------
# 2. Drawdown contra el extremo adverso (M2, informativo)
# ---------------------------------------------------------------------------


# Largo que entra en la apertura de la vela 1 (100) y sale en la de la 4 (108).
# Al cierre: 0.98, 1.10, 1.08. Bajos: 90, 97, 104.
_ADVERSE_LONG = [
    (100.0, 100.0, 100.0, 100.0),
    (100.0, 101.0, 90.0, 98.0),
    (98.0, 112.0, 97.0, 110.0),
    (110.0, 111.0, 104.0, 108.0),
    (108.0, 109.0, 107.0, 108.0),
]


def test_adverse_drawdown_sees_the_extreme_of_the_candle():
    ohlc = _candles(_ADVERSE_LONG)
    trade = make_trade("long", ohlc, 1, 4)
    assert max_drawdown(equity_curve(ohlc.index, [trade], ZERO, 1.0)) == pytest.approx(0.02)
    # Vela 1: el bajo de 90 contra el capital inicial. La vela 2 baja a 97 pero
    # su cierre (110) todavia no ocurrio: se compara contra 1.0, no contra 1.10.
    assert adverse_drawdown(ohlc.index, [trade], ZERO) == pytest.approx(0.10)
    assert adverse_drawdown(ohlc.index, [trade], ZERO, exposure=0.5) == pytest.approx(0.05)
    # Con costo, la cuenta en unidades: entra 1 x (1 - c) a 100 y vale 90 por unidad.
    assert adverse_drawdown(ohlc.index, [trade], COST) == pytest.approx(1.0 - 0.995 * 0.90)


def test_adverse_drawdown_of_a_short_uses_the_high():
    ohlc = _candles(
        [
            (100.0, 100.0, 100.0, 100.0),
            (100.0, 110.0, 99.0, 102.0),
            (102.0, 103.0, 95.0, 96.0),
            (96.0, 97.0, 95.0, 96.0),
        ]
    )
    trade = make_trade("short", ohlc, 1, 3)
    assert max_drawdown(equity_curve(ohlc.index, [trade], ZERO, 1.0)) == pytest.approx(0.02)
    assert adverse_drawdown(ohlc.index, [trade], ZERO) == pytest.approx(0.10)


def test_adverse_drawdown_charges_the_funding_of_the_candle():
    ohlc = _candles(_ADVERSE_LONG)
    events = funding_events({ohlc.index[1]: 0.01})  # el largo paga 1% del nocional en la vela 1
    trade = make_trade("long", ohlc, 1, 4, funding=events)
    assert adverse_drawdown(ohlc.index, [trade], ZERO) == pytest.approx(0.11)


def test_adverse_drawdown_sees_the_extreme_of_the_exit_candle():
    """Un tp lleva el extremo adverso de su vela en la ultima fila: la caida antes de llenar cuenta."""
    ohlc = _candles(
        [
            (100.0, 100.0, 100.0, 100.0),
            (100.0, 101.0, 99.0, 99.0),
            (99.0, 112.0, 92.0, 111.0),
            (111.0, 111.0, 111.0, 111.0),
        ]
    )
    trade = make_trade("long", ohlc, 1, 2, reason="tp", exit_price=112.0)
    assert max_drawdown(equity_curve(ohlc.index, [trade], ZERO, 1.0)) == pytest.approx(0.01)
    assert adverse_drawdown(ohlc.index, [trade], ZERO) == pytest.approx(0.08)


def test_adverse_drawdown_is_at_least_the_close_drawdown():
    ohlc = _ohlc()
    events = funding_events({ohlc.index[k]: 0.001 * (-1) ** k for k in range(len(ohlc))})
    trades = [
        make_trade("long", ohlc, 0, 2, reason="flip", funding=events),
        make_trade("short", ohlc, 2, 4, reason="sl", exit_price=103.5, funding=events),
        make_trade("short", ohlc, 5, 7, reason="tp", exit_price=99.5, funding=events),
        make_trade("long", ohlc, 9, 11, reason="end", funding=events),
    ]
    for exposure in (1.0, 0.3):
        close = max_drawdown(equity_curve(ohlc.index, trades, COST, exposure))
        assert adverse_drawdown(ohlc.index, trades, COST, exposure) > close


# ---------------------------------------------------------------------------
# 3. Por operacion
# ---------------------------------------------------------------------------


def _plan_ohlc(plan: list[tuple[str, float]]) -> pd.DataFrame:
    """
    Dos velas por trade: la primera abre en 100 y cierra en el precio de salida,
    100 x (1 + movimiento); la segunda abre y cierra ahi.
    """
    opens, closes = [], []
    for _, move in plan:
        exit_price = 100.0 * (1.0 + move)
        opens += [100.0, exit_price]
        closes += [exit_price, exit_price]
    return synthetic_ohlcv(closes, opens=opens)


def _plan_trades(plan, ohlc: pd.DataFrame, funding: pd.Series | None = None) -> list[dict]:
    """El trade k entra en la apertura de la vela 2k (100) y sale en la de la 2k + 1."""
    return [make_trade(side, ohlc, 2 * k, 2 * k + 1, funding=funding) for k, (side, _) in enumerate(plan)]


def _trades_from_returns(plan: list[tuple[str, float]]) -> tuple[list[dict], pd.DataFrame]:
    ohlc = _plan_ohlc(plan)
    return _plan_trades(plan, ohlc), ohlc


# Netos sin costo: +10%, -5%, -1% (largos) y +4%, -2% (cortos).
_PLAN = [("long", 0.10), ("long", -0.05), ("long", -0.01), ("short", -0.04), ("short", 0.02)]


def test_trade_stats_by_hand():
    trades, ohlc = _trades_from_returns(_PLAN)
    end = make_trade("long", ohlc, len(ohlc) - 2, len(ohlc) - 1, reason="end")
    stats = trade_stats([*trades, end], ZERO)  # el `end` no cuenta
    assert stats["n"] == 5
    assert stats["expectancy"] == pytest.approx(0.06 / 5)
    assert stats["profit_factor"] == pytest.approx(0.14 / 0.08)
    assert stats["win_rate"] == pytest.approx(0.4)
    assert stats["payoff"] == pytest.approx((0.14 / 2) / (0.08 / 3))
    assert stats["max_losing_streak"] == 2
    assert stats["funding_pct"] == 0.0


def test_trade_stats_by_side():
    trades, _ = _trades_from_returns(_PLAN)
    long = trade_stats(trades, ZERO, side="long")
    assert (long["n"], long["max_losing_streak"]) == (3, 2)
    assert long["expectancy"] == pytest.approx(0.04 / 3)
    assert long["profit_factor"] == pytest.approx(0.10 / 0.06)
    assert long["win_rate"] == pytest.approx(1 / 3)
    assert long["payoff"] == pytest.approx(0.10 / 0.03)
    short = trade_stats(trades, ZERO, side="short")
    assert (short["n"], short["max_losing_streak"]) == (2, 1)
    assert short["expectancy"] == pytest.approx(0.01)
    assert short["profit_factor"] == pytest.approx(2.0)
    assert short["win_rate"] == pytest.approx(0.5)
    assert short["payoff"] == pytest.approx(2.0)


def test_trade_stats_with_cost_and_funding():
    """
    Con costo, un largo sin funding rinde (1 - c)^2 x X - 1 (paga c al entrar y
    c sobre el nocional de salida). El funding: un evento de 1% en la vela de
    entrada de cada trade, que el largo paga y el corto cobra.
    """
    plan = [("long", 0.10), ("short", -0.04)]
    trades, ohlc = _trades_from_returns(plan)
    long = trade_stats(trades, COST, side="long")
    assert long["expectancy"] == pytest.approx(0.995**2 * 1.10 - 1.0, abs=1e-12)
    events = funding_events({ohlc.index[0]: 0.01, ohlc.index[2]: 0.01})
    funded = _plan_trades(plan, ohlc, funding=events)
    assert trade_stats(funded, ZERO, side="long")["funding_pct"] == pytest.approx(0.01)
    assert trade_stats(funded, ZERO, side="short")["funding_pct"] == pytest.approx(-0.01)
    assert trade_stats(funded, ZERO)["funding_pct"] == pytest.approx(0.0)
    assert trade_stats(funded, ZERO, side="long")["expectancy"] == pytest.approx(0.09)
    assert trade_stats(funded, ZERO, side="short")["expectancy"] == pytest.approx(0.05)
    # Sin funding se recalcula sobre los mismos trades y el funding no figura.
    unfunded = trade_stats(funded, ZERO, side="long", with_funding=False)
    assert unfunded["expectancy"] == pytest.approx(0.10)
    assert unfunded["funding_pct"] == 0.0


def test_trade_stats_edges():
    winners, ohlc = _trades_from_returns([("long", 0.05), ("short", -0.02)])
    stats = trade_stats(winners, ZERO)
    assert stats["profit_factor"] == math.inf and stats["payoff"] == math.inf
    losers, _ = _trades_from_returns([("long", -0.05), ("long", -0.02), ("short", 0.01)])
    stats = trade_stats(losers, ZERO)
    assert stats["profit_factor"] == 0.0 and stats["payoff"] == 0.0 and stats["max_losing_streak"] == 3
    # Un neto de cero exacto es un fallo: no suma al acierto y alarga la racha.
    flat, _ = _trades_from_returns([("long", 0.10), ("long", 0.0), ("short", 0.0)])
    stats = trade_stats(flat, ZERO)
    assert stats["win_rate"] == pytest.approx(1 / 3) and stats["max_losing_streak"] == 2
    assert stats["profit_factor"] == math.inf and stats["payoff"] == math.inf
    only_end = [make_trade("long", ohlc, 0, 1, reason="end")]
    empty = trade_stats(only_end, ZERO)
    assert empty["n"] == 0 and empty["max_losing_streak"] == 0
    assert all(math.isnan(empty[k]) for k in ("expectancy", "profit_factor", "win_rate", "payoff"))
    with pytest.raises(ValueError, match="side"):
        trade_stats(winners, ZERO, side="both")


# ---------------------------------------------------------------------------
# 4. Series pasivas y exceso de timing
# ---------------------------------------------------------------------------


def test_passive_long_without_funding_is_plain_log_return():
    """
    Sin funding, `L_comprada` se telescopa a log(ultimo cierre / primera
    apertura): las aperturas del medio (aca con gaps) no cuentan.
    """
    opens = [100.0, 107.0, 95.0, 120.0, 99.0]
    closes = [104.0, 98.0, 115.0, 101.0, 112.0]
    bought, _ = passive_log_returns(opens, closes)
    assert bought == pytest.approx(math.log(112.0 / 100.0), abs=1e-14)
    assert passive_log_returns(opens, closes, np.zeros(5)) == passive_log_returns(opens, closes)


def test_passive_short_is_floored():
    """
    Retornos de vela 1,1, 1,95 y 0,5: el vendido rinde 0,9, 0,05 y 1,5, pero el
    0,05 tiene el piso de 0,1 (el stop de liquidacion del corto). Una vela de
    1,85 no llega al piso.
    """
    opens = [100.0, 110.0, 214.5]
    closes = [110.0, 214.5, 107.25]
    _, sold = passive_log_returns(opens, closes)
    assert sold == pytest.approx(math.log(0.9 * 0.1 * 1.5), abs=1e-14)
    _, unfloored = passive_log_returns([100.0], [185.0])
    assert unfloored == pytest.approx(math.log(0.15), abs=1e-14)


def test_passive_with_funding_by_hand():
    """
    Vela con gap: base 100 (cierre anterior), abre en 102, cierra en 104, y una
    tasa de 1%: `phi = 0,01 x 102 / 100`. El comprado paga, el vendido cobra.
    """
    opens = [100.0, 102.0]
    closes = [100.0, 104.0]
    bought, sold = passive_log_returns(opens, closes, [0.0, 0.01])
    assert bought == pytest.approx(math.log(1.04 - 0.0102), abs=1e-14)
    assert sold == pytest.approx(math.log(2.0 - 1.04 + 0.0102), abs=1e-14)


def test_passive_rejects_a_long_log_that_does_not_exist():
    with pytest.raises(ValueError, match="L_comprada"):
        passive_log_returns([100.0], [1.0], [0.02])
    with pytest.raises(ValueError, match="largo"):
        passive_log_returns([100.0, 100.0], [100.0])
    with pytest.raises(ValueError, match="funding_by_candle"):
        passive_log_returns([100.0, 100.0], [100.0, 100.0], [0.0])


def _flip_and_end(ohlc: pd.DataFrame, funding: pd.Series | None = None) -> list[dict]:
    return [
        make_trade("long", ohlc, 1, 4, reason="flip", funding=funding),
        make_trade("short", ohlc, 4, 7, funding=funding),
        make_trade("long", ohlc, 9, 11, reason="end", funding=funding),
    ]


def test_side_fractions_count_candles_in_position():
    """
    12 velas. Largo de la 1 a la 4 (flip): en posicion 1, 2 y 3. Corto de la 4
    a la 7: 4, 5 y 6. Largo `end` de la 9 a la 11: las tres, porque sigue
    abierto al ultimo cierre.
    """
    ohlc = _ohlc()
    assert side_fractions(ohlc.index, _flip_and_end(ohlc)) == pytest.approx((6 / 12, 3 / 12))
    assert side_fractions(ohlc.index, []) == (0.0, 0.0)
    with pytest.raises(ValueError, match="ventana"):
        side_fractions(ohlc.index[2:], _flip_and_end(ohlc))


# Seis velas que abren en el cierre anterior: un largo de la 1 a la 3 (flip) y
# un corto de la 3 a la 5. Cada uno esta en posicion dos velas de seis.
_SIX = [100.0, 104.0, 102.0, 106.0, 103.0, 108.0]


def _sold_by_hand() -> float:
    """`L_vendida` de `_SIX`, vela por vela: 2 - cierre / cierre anterior."""
    return (
        math.log(96 / 100)
        + math.log(106 / 104)
        + math.log(98 / 102)
        + math.log(109 / 106)
        + math.log(98 / 103)
    )


def test_timing_excess_by_hand():
    ohlc = _ohlc(_SIX)
    trades = [make_trade("long", ohlc, 1, 3, reason="flip"), make_trade("short", ohlc, 3, 5)]
    passive = passive_log_returns(ohlc["open"], ohlc["close"])
    assert passive == pytest.approx((math.log(108 / 100), _sold_by_hand()), abs=1e-14)

    # Sin costo: el largo va de 100 a 102 y el corto de 102 a 103.
    long = math.log(102 / 100) - (2 / 6) * math.log(108 / 100)
    short = math.log(101 / 102) - (2 / 6) * _sold_by_hand()
    window = (ohlc.index, trades, ZERO, ohlc["open"], ohlc["close"], NO_EVENTS)
    assert timing_excess(*window, side="long") == pytest.approx(long, abs=1e-14)
    assert timing_excess(*window, side="short") == pytest.approx(short, abs=1e-14)
    assert timing_excess(*window) == pytest.approx(long + short, abs=1e-14)

    # Con costo: el largo rinde (1 - c)^2 X y el corto (1 - c)(2 - (1 + c) X).
    c = COST.per_side
    long_c = math.log((1 - c) ** 2 * 102 / 100) - (2 / 6) * math.log(108 / 100)
    short_c = math.log((1 - c) * (2 - (1 + c) * 103 / 102)) - (2 / 6) * _sold_by_hand()
    assert timing_excess(ohlc.index, trades, COST, ohlc["open"], ohlc["close"], NO_EVENTS) == pytest.approx(
        long_c + short_c, abs=1e-14
    )


def test_timing_excess_includes_end_trades():
    """Un `end` esta en el equity: entra en `L_regla` y en `f_largo`."""
    ohlc = _ohlc(_SIX)
    trade = make_trade("long", ohlc, 2, 5, reason="end")  # de 104 al ultimo cierre, 108
    expected = math.log(108 / 104) - (4 / 6) * math.log(108 / 100)
    assert timing_excess(ohlc.index, [trade], ZERO, ohlc["open"], ohlc["close"], NO_EVENTS) == pytest.approx(
        expected, abs=1e-14
    )


def test_timing_excess_by_side_sums_to_total():
    ohlc = _ohlc()
    events = funding_events({ohlc.index[k]: 0.001 * (-1) ** k for k in range(len(ohlc))})
    trades = _flip_and_end(ohlc, events)
    window = (ohlc.index, trades, COST, ohlc["open"], ohlc["close"], events)
    total = timing_excess(*window)
    by_side = sum(timing_excess(*window, side=s) for s in ("long", "short"))
    assert by_side == pytest.approx(total, abs=1e-14)
    with pytest.raises(ValueError, match="side"):
        timing_excess(*window, side="flat")


def test_timing_excess_is_minus_inf_after_a_wipeout():
    # Un corto liquidado con gap muy por encima del +90%: el equity queda en cero.
    closes = [100.0, 100.0, 100.0, 250.0, 250.0, 240.0, 260.0, 300.0]
    opens = [100.0, 100.0, 100.0, 250.0, 250.0, 250.0, 240.0, 260.0]
    ohlc = synthetic_ohlcv(closes, opens=opens)
    trades = [make_trade("short", ohlc, 1, 3, reason="liq", exit_price=250.0), make_trade("long", ohlc, 5, 7)]
    for side in (None, "long", "short"):
        assert (
            timing_excess(ohlc.index, trades, COST, ohlc["open"], ohlc["close"], NO_EVENTS, side=side)
            == -math.inf
        )


def test_timing_excess_is_minus_inf_when_a_mark_wipes_the_equity():
    """El corto termina ganando, pero su cierre paso el doble del fill: el equity quedo en cero ahi."""
    ohlc = synthetic_ohlcv([100.0, 100.0, 150.0, 205.0, 120.0, 90.0, 80.0])
    trade = make_trade("short", ohlc, 1, 6)
    assert trade_net(trade, COST) > 0
    assert timing_excess(ohlc.index, [trade], COST, ohlc["open"], ohlc["close"], NO_EVENTS) == -math.inf


def test_timing_excess_builds_the_passive_with_funding_by_candle():
    """
    B2 del paso 9e: la pasiva sale de los eventos con `funding_by_candle`
    hasta el cierre de la ultima vela de la ventana. Un evento dentro de la
    ultima vela cuenta; uno en su cierre, no.
    """
    ohlc = _ohlc()
    trades = _flip_and_end(ohlc)
    end = ohlc.index[-1] + pd.Timedelta("1h")
    events = funding_events(
        {
            ohlc.index[0]: 0.003,
            ohlc.index[2] + pd.Timedelta("20min"): -0.002,
            ohlc.index[-1] + pd.Timedelta("59min"): 0.004,  # dentro de la ultima vela
            end: 0.5,  # en el cierre de la ventana: no cuenta
        }
    )
    by_candle = np.zeros(len(ohlc))
    by_candle[[0, 2, -1]] = [0.003, -0.002, 0.004]
    L_bought, L_sold = passive_log_returns(ohlc["open"], ohlc["close"], by_candle)
    f_long, f_short = side_fractions(ohlc.index, trades)
    for side, passive in (("long", f_long * L_bought), ("short", f_short * L_sold)):
        rule = sum(math.log1p(trade_net(t, COST)) for t in trades if t["side"] == side)
        assert timing_excess(
            ohlc.index, trades, COST, ohlc["open"], ohlc["close"], events, side=side
        ) == pytest.approx(rule - passive, abs=1e-14)


def test_timing_excess_without_funding_ignores_the_events():
    """
    Mejora d del paso 9e: con `with_funding=False` la pasiva va sin funding,
    sean cuales sean los eventos: la mezcla de una pasiva con funding y una
    regla sin funding ya no se puede armar.
    """
    ohlc = _ohlc()
    events = funding_events({ohlc.index[k]: 0.002 for k in range(len(ohlc))})
    trades = _flip_and_end(ohlc, events)
    prices = (ohlc["open"], ohlc["close"])
    for side in (None, "long", "short"):
        without = timing_excess(ohlc.index, trades, COST, *prices, events, side=side, with_funding=False)
        for other in (NO_EVENTS, None, funding_events({ohlc.index[3]: 0.5})):
            assert (
                timing_excess(ohlc.index, trades, COST, *prices, other, side=side, with_funding=False)
                == without
            )
        # Lo que tiene que dar: la pasiva sin funding y los netos sin funding.
        L_bought, L_sold = passive_log_returns(*prices)
        f_long, f_short = side_fractions(ohlc.index, trades)
        expected = 0.0
        for name, passive in (("long", f_long * L_bought), ("short", f_short * L_sold)):
            if side in (None, name):
                rule = sum(
                    math.log1p(trade_net(t, COST, with_funding=False)) for t in trades if t["side"] == name
                )
                expected += rule - passive
        assert without == pytest.approx(expected, abs=1e-14)
    with pytest.raises(ValueError, match="eventos"):
        timing_excess(ohlc.index, trades, COST, *prices, None)


def test_timing_excess_needs_one_price_per_candle_of_the_window():
    ohlc = _ohlc()
    with pytest.raises(ValueError, match="ventana"):
        timing_excess(ohlc.index, [], COST, ohlc["open"].iloc[1:], ohlc["close"].iloc[1:], NO_EVENTS)
    with pytest.raises(ValueError, match="ventana"):
        timing_excess(
            ohlc.index, [], COST, ohlc["open"].iloc[1:], ohlc["close"].iloc[1:], None, with_funding=False
        )


def _random_world(rng: np.random.Generator, n: int) -> tuple[pd.DataFrame, pd.Series, np.ndarray, list[dict]]:
    """
    Una serie de 1h sin deriva (retorno aritmetico de media cero, desvio 0,2%),
    funding cada 8 h en la etiqueta de la vela (0,3% por evento: exagerado a
    proposito, para que el funding pese) y trades al azar, independientes del
    precio: 70% largos, de 20 a 80 velas, a veces seguidos por un flip.
    """
    rate = 0.003
    closes = 100.0 * np.cumprod(1.0 + rng.normal(0.0, 0.002, n))
    ohlc = synthetic_ohlcv(closes)
    events = funding_events({ohlc.index[k]: rate for k in range(0, n, 8)})
    by_candle = np.zeros(n)
    by_candle[::8] = rate

    plan = []
    t = int(rng.integers(0, 40))
    while True:
        side = "long" if rng.random() < 0.7 else "short"
        stop = t + int(rng.integers(20, 80))
        if stop >= n:
            break
        if plan and plan[-1][2] == t and plan[-1][0] == side:
            t += 1  # el mismo lado no comparte vela: solo un flip
        plan.append((side, t, stop))
        t = stop if rng.random() < 0.5 else stop + int(rng.integers(1, 40))
    trades = []
    for k, (side, start, stop) in enumerate(plan):
        flip = k + 1 < len(plan) and plan[k + 1][1] == stop
        trades.append(
            make_trade(side, ohlc, start, stop, reason="flip" if flip else "signal", funding=events)
        )
    return ohlc, events, by_candle, trades


def test_timing_excess_of_random_entries_is_zero_mean():
    """
    B1 del validador: con entradas al azar (sin edge), sin costo y con funding,
    el exceso de timing tiene media cero en los dos lados y en total.

    12 caminos de 400 velas. Con desvio de 0,2% por vela el error estandar de
    la media queda debajo de 0,01; los sesgos que el exceso viene a evitar son
    del orden del funding de la ventana (0,15) por la fraccion del lado: medir
    contra una sola posicion de toda la ventana, olvidar el funding de las
    pasivas o cambiar `f_largo` por `f_corto` mueven la media entre 0,05 y
    0,1. Semilla fija: el test es deterministico.
    """
    rng = np.random.default_rng(20261007)
    excess = {None: [], "long": [], "short": []}
    sides = set()
    for _ in range(12):
        ohlc, events, by_candle, trades = _random_world(rng, 400)
        sides |= {t["side"] for t in trades}
        # La pasiva que arma timing_excess cobra cada evento en la vela de su etiqueta.
        end = ohlc.index[-1] + pd.Timedelta("1h")
        np.testing.assert_array_equal(funding_by_candle(events, ohlc.index, end), by_candle)
        for side, values in excess.items():
            values.append(
                timing_excess(ohlc.index, trades, ZERO, ohlc["open"], ohlc["close"], events, side=side)
            )
    assert sides == {"long", "short"}
    for side, values in excess.items():
        values = np.asarray(values)
        mean, se = values.mean(), values.std(ddof=1) / math.sqrt(len(values))
        assert se < 0.01, side
        assert abs(mean) < 4 * se, (side, mean, se)


# ---------------------------------------------------------------------------
# 5. Perfil del trade
# ---------------------------------------------------------------------------


def _profile_trades(ohlc: pd.DataFrame) -> list[dict]:
    """
    Sobre `_ohlc()` (mecha de 1 alrededor del cuerpo):
    - largo, entra en la 1 (100) y sale en la apertura de la 5 (103): 4 velas;
      bajo minimo 98, alto maximo 104.
    - corto, entra en la 6 (104), stop en la 7 a 101: del fill de entrada al
      cierre de la 7, 2 velas; alto 105 en la 6, bajo 97 en la 6.
    - largo, entra en la 9 (97) y toma ganancia en la misma vela a 101,5:
      1 vela; el bajo de la vela (96) queda en la fila del tp.
    - largo `end` de la 10 a la 11: no cuenta.
    """
    return [
        make_trade("long", ohlc, 1, 5),
        make_trade("short", ohlc, 6, 7, reason="sl", exit_price=101.0),
        make_trade("long", ohlc, 9, 9, reason="tp", exit_price=101.5),
        make_trade("long", ohlc, 10, 11, reason="end"),
    ]


def test_trade_profile_duration_and_excursions():
    ohlc = _ohlc()
    profile = trade_profile(_profile_trades(ohlc), 1.0)
    # Velas [4, 2, 1]: mediana 2; p90 interpolado entre 2 y 4 (posicion 1,8).
    assert profile["bars_median"] == pytest.approx(2.0)
    assert profile["bars_p90"] == pytest.approx(3.6)
    assert profile["hours_median"] == pytest.approx(2.0)
    assert profile["hours_p90"] == pytest.approx(3.6)
    mae = [2 / 100, 105 / 104 - 1, 1 / 97]
    mfe = [4 / 100, 1 - 97 / 104, 101.5 / 97 - 1]
    assert profile["mae_median"] == pytest.approx(1 / 97)
    assert profile["mae_max"] == pytest.approx(max(mae))
    assert profile["mfe_median"] == pytest.approx(101.5 / 97 - 1)
    assert profile["mfe_max"] == pytest.approx(max(mfe))


def test_trade_profile_by_side_and_in_hours():
    ohlc = _ohlc(freq="4h")
    profile = trade_profile(_profile_trades(ohlc), 4.0, side="long")
    # Largos sin el `end`: 4 velas y 1 vela.
    assert profile["bars_median"] == pytest.approx(2.5)
    assert profile["bars_p90"] == pytest.approx(3.7)
    assert profile["hours_median"] == pytest.approx(10.0)
    assert profile["hours_p90"] == pytest.approx(14.8)
    assert profile["mae_max"] == pytest.approx(2 / 100)
    short = trade_profile(_profile_trades(ohlc), 4.0, side="short")
    assert (short["bars_median"], short["hours_median"]) == pytest.approx((2.0, 8.0))
    assert short["mfe_max"] == pytest.approx(1 - 97 / 104)


def test_trade_profile_edges():
    ohlc = _ohlc()
    only_end = [make_trade("long", ohlc, 10, 11, reason="end")]
    assert all(math.isnan(v) for v in trade_profile(only_end, 1.0).values())
    with pytest.raises(ValueError, match="candle_hours"):
        trade_profile(only_end, 0.0)


# ---------------------------------------------------------------------------
# 6. Identidad de los trades
# ---------------------------------------------------------------------------


def _hash_trades() -> list[dict]:
    ohlc = _ohlc()
    return [
        make_trade("long", ohlc, 1, 4, reason="flip"),
        make_trade("short", ohlc, 4, 6, reason="sl", exit_price=99.5),
    ]


def test_trades_hash_is_stable():
    """
    Fijado: `corridas.jsonl` guarda este hash; cambiar la serializacion cambia
    todos. Es el sha256 de las dos lineas `long|<entrada ns>|<salida ns>|100.0|99.0|flip`
    y `short|...|99.0|99.5|sl`, unidas por un salto de linea, calculado aparte.
    """
    trades = _hash_trades()
    assert trades_hash(trades) == trades_hash(_hash_trades())
    assert trades_hash(trades) == "8414d0e6f864f0622c70b3ca49d76a3968614187b9e2c23caf4dc8db3668c779"


def test_trades_hash_is_sensitive_to_each_field():
    trades = _hash_trades()
    base = trades_hash(trades)
    one_ns = pd.Timedelta(1, unit="ns")
    changes = {
        "side": "short",
        "entry_time": trades[0]["entry_time"] + one_ns,
        "exit_time": trades[0]["exit_time"] + one_ns,
        "entry_price": math.nextafter(trades[0]["entry_price"], math.inf),
        "exit_price": math.nextafter(trades[0]["exit_price"], 0.0),
        "reason": "signal",
    }
    for field, value in changes.items():
        changed = [{**trades[0], field: value}, trades[1]]
        assert trades_hash(changed) != base, field
    assert trades_hash(trades[::-1]) != base  # el orden cuenta
    assert trades_hash(trades[:1]) != base
    # Lo que no identifica al trade no entra: depende del costo o es derivado.
    assert trades_hash([{**trades[0], "gross_pct": 0.5, "path": None}, trades[1]]) == base
    # El mismo precio como float de numpy da lo mismo.
    assert (
        trades_hash([{**trades[0], "entry_price": np.float64(trades[0]["entry_price"])}, trades[1]]) == base
    )


def test_shared_trades_fraction():
    ohlc = _ohlc()
    t1, t2, t3, t4 = (make_trade("long", ohlc, a, a + 2) for a in (0, 3, 6, 9))
    assert shared_trades_fraction([t1, t2, t3], [t2, t3, t4]) == pytest.approx(2 / 4)
    assert shared_trades_fraction([t1, t2], [t3, t4]) == 0.0
    assert shared_trades_fraction([t1, t2], [make_trade("long", ohlc, 0, 2), t2]) == 1.0
    assert shared_trades_fraction([t1], [make_trade("long", ohlc, 0, 2, reason="end")]) == 0.0
    assert shared_trades_fraction([], []) == 1.0


# ---------------------------------------------------------------------------
# 7. CAGR al DD objetivo
# ---------------------------------------------------------------------------


def _linear_dd() -> tuple[pd.DataFrame, list[dict]]:
    """
    Un largo sin costo: entra a 100, cierra la primera vela en 80, la segunda
    en 90 y sale a 90. A exposicion `f` el equity hace 1 - 0,2 f, 1 - 0,1 f:
    max DD = 0,2 f.
    """
    ohlc = synthetic_ohlcv([100.0, 80.0, 90.0, 90.0, 90.0], opens=[100.0, 100.0, 80.0, 90.0, 90.0])
    return ohlc, [make_trade("long", ohlc, 1, 3)]


def test_cagr_at_target_dd_bisects_the_exposure():
    ohlc, trades = _linear_dd()
    result = cagr_at_target_dd(ohlc.index, trades, ZERO, 0.10)
    assert result["reached"] is True
    assert abs(result["max_dd"] - 0.10) <= 0.001  # tolerancia de 0,1 punto
    assert result["max_dd"] == pytest.approx(0.2 * result["exposure"])
    assert result["exposure"] == pytest.approx(0.5, abs=0.005)
    final = 1.0 - 0.1 * result["exposure"]
    assert result["cagr"] == pytest.approx(cagr(_series([final] * 5, freq="1h")), rel=1e-12)


def test_cagr_at_target_dd_unreachable_reports_one_x():
    ohlc, trades = _linear_dd()
    result = cagr_at_target_dd(ohlc.index, trades, ZERO, 0.33)
    assert result["reached"] is False
    assert result["exposure"] == 1.0
    assert result["max_dd"] == pytest.approx(0.2)
    assert result["cagr"] == pytest.approx(cagr(equity_curve(ohlc.index, trades, ZERO, 1.0)))
    # Justo en el borde de la tolerancia, a 1x si llega.
    assert cagr_at_target_dd(ohlc.index, trades, ZERO, 0.2005)["reached"] is True


def test_cagr_at_target_dd_takes_the_smallest_solution(monkeypatch):
    """
    El max DD casi siempre crece con la exposicion; si no, hay mas de una
    solucion y vale la menor. Se reemplaza la medicion por un DD de juguete
    que sube a 0,3 en f = 0,3, baja a 0,1 en 0,6 y sube a 0,5 en 1: el
    objetivo 0,2 se cruza en 0,2, 0,45 y 0,7.
    """
    seen = []
    real_curve = metrics.equity_curve

    def curve(index, trades, cost, exposure, *, with_funding=True):
        seen.append(exposure)
        return real_curve(index, trades, cost, exposure, with_funding=with_funding)

    def toy_dd(equity):
        f = seen[-1]
        return np.interp(f, [0.0, 0.3, 0.6, 1.0], [0.0, 0.3, 0.1, 0.5])

    monkeypatch.setattr(metrics, "equity_curve", curve)
    monkeypatch.setattr(metrics, "max_drawdown", toy_dd)
    ohlc, trades = _linear_dd()
    result = cagr_at_target_dd(ohlc.index, trades, ZERO, 0.2)
    assert result["exposure"] == pytest.approx(0.2, abs=0.001)


@pytest.mark.parametrize("target", [0.0, 1.0, -0.1, float("nan")])
def test_cagr_at_target_dd_rejects_a_target_out_of_range(target):
    ohlc, trades = _linear_dd()
    with pytest.raises(ValueError, match="target_dd"):
        cagr_at_target_dd(ohlc.index, trades, ZERO, target)


# ---------------------------------------------------------------------------
# 8. Costo de ruptura
# ---------------------------------------------------------------------------


def _mean_net(trades: list[dict], c: float, *, log: bool = False, with_funding: bool = True) -> float:
    nets = [trade_net(t, CostSpec(c, 0.0), with_funding=with_funding) for t in trades if t["reason"] != "end"]
    return float(np.mean(np.log1p(nets) if log else nets))


def test_breakeven_cost_is_the_smaller_root():
    """
    Largos sin funding: el neto es (1 - c)^2 X - 1, asi que la media se anula
    en (1 - c)^2 = 1 / m(X). Con X = 1,1 y 1,32, m(X) = 1,21 y las raices son
    1 - 1/1,1 y 1 + 1/1,1: vale la menor.
    """
    trades, ohlc = _trades_from_returns([("long", 0.10), ("long", 0.32)])
    end = make_trade("long", ohlc, len(ohlc) - 2, len(ohlc) - 1, reason="end")
    c = breakeven_cost([*trades, end])  # el `end` no cuenta
    assert c == pytest.approx(1.0 - 1.0 / 1.1, abs=1e-14)
    assert _mean_net(trades, c) == pytest.approx(0.0, abs=1e-14)
    assert _mean_net(trades, c * 0.99) > 0 > _mean_net(trades, c * 1.01)


def test_breakeven_cost_on_the_log_mean():
    """La media de log((1 - c)^2 X) se anula en (1 - c)^2 = 1 / media geometrica de X."""
    trades, _ = _trades_from_returns([("long", 0.10), ("long", 0.32)])
    c = breakeven_cost(trades, log=True)
    assert c == pytest.approx(1.0 - (1.1 * 1.32) ** -0.25, abs=1e-12)
    assert _mean_net(trades, c, log=True) == pytest.approx(0.0, abs=1e-12)


@pytest.mark.parametrize("log", [False, True])
def test_breakeven_cost_with_both_sides_and_funding(log):
    """Con cortos, funding y una expectativa sin costo negativa (la raiz menor queda negativa)."""
    ohlc = _ohlc()
    events = funding_events({ohlc.index[k]: 0.002 for k in range(len(ohlc))})
    # El corto va de 103 a 100 y el largo de 97 a 105; los perdedores, al reves.
    winners = [
        make_trade("short", ohlc, 5, 8, funding=events),
        make_trade("long", ohlc, 9, 11, funding=events),
    ]
    c = breakeven_cost(winners, log=log)
    assert c > 0
    assert _mean_net(winners, c, log=log) == pytest.approx(0.0, abs=1e-12)
    losers = [
        make_trade("long", ohlc, 5, 8, funding=events),
        make_trade("short", ohlc, 9, 11, funding=events),
    ]
    c = breakeven_cost(losers, log=log)
    assert c < 0
    assert _mean_net(losers, c, log=log) == pytest.approx(0.0, abs=1e-12)
    # Sin funding, la raiz de los netos sin funding.
    c = breakeven_cost(winners, log=log, with_funding=False)
    assert _mean_net(winners, c, log=log, with_funding=False) == pytest.approx(0.0, abs=1e-12)


def test_breakeven_cost_without_trades_is_nan():
    ohlc = _ohlc()
    assert math.isnan(breakeven_cost([make_trade("long", ohlc, 1, 3, reason="end")]))
    assert math.isnan(breakeven_cost([], log=True))


# ---------------------------------------------------------------------------
# 9. El lado comprado sin funding, sobre los mismos trades (1.5)
# ---------------------------------------------------------------------------


def test_long_without_funding_reuses_the_trades():
    """
    "Sin funding" no es otra corrida: son los mismos trades (mismo hash) con
    `with_funding=False`, y da lo mismo que unos trades sin eventos de funding.
    """
    ohlc = _ohlc()
    events = funding_events({ohlc.index[k]: 0.002 for k in range(len(ohlc))})
    funded = _flip_and_end(ohlc, events)
    unfunded = _flip_and_end(ohlc)
    assert trades_hash(funded) == trades_hash(unfunded)

    prices = (ohlc["open"], ohlc["close"])
    for side in ("long", None):
        assert trade_stats(funded, COST, side=side, with_funding=False) == trade_stats(
            unfunded, COST, side=side
        )
        assert timing_excess(
            ohlc.index, funded, COST, *prices, events, side=side, with_funding=False
        ) == pytest.approx(
            timing_excess(ohlc.index, unfunded, COST, *prices, NO_EVENTS, side=side), abs=1e-15
        )
        # Y el funding si pesa cuando se lo pide: si no, el test no prueba nada.
        assert trade_stats(funded, COST, side=side) != trade_stats(unfunded, COST, side=side)
        assert timing_excess(ohlc.index, funded, COST, *prices, events, side=side) != pytest.approx(
            timing_excess(ohlc.index, unfunded, COST, *prices, NO_EVENTS, side=side), abs=1e-6
        )
    for log in (False, True):
        assert breakeven_cost(funded, log=log, with_funding=False) == breakeven_cost(unfunded, log=log)
    assert cagr_at_target_dd(ohlc.index, funded, COST, 0.02, with_funding=False) == cagr_at_target_dd(
        ohlc.index, unfunded, COST, 0.02
    )


# ---------------------------------------------------------------------------
# Deflated Sharpe
# ---------------------------------------------------------------------------


def test_deflated_sharpe_single_trial_zero_sharpe_is_a_coin_flip():
    assert deflated_sharpe(0.0, 1, 100, 0.0, 3.0) == pytest.approx(0.5, abs=1e-15)


def test_deflated_sharpe_single_trial_is_the_probabilistic_sharpe():
    # Normal: el denominador es 1 + 0,1^2 / 2 = 1,005 y (n_obs - 1) = 100.
    expected = NormalDist().cdf(0.1 * 10 / math.sqrt(1.005))
    assert deflated_sharpe(0.1, 1, 101, 0.0, 3.0) == pytest.approx(expected, abs=1e-12)


def test_deflated_sharpe_decreases_with_trials_and_grows_with_observations():
    by_trials = [deflated_sharpe(0.1, n, 500, 0.0, 3.0) for n in (1, 2, 10, 100, 1000)]
    assert by_trials == sorted(by_trials, reverse=True)
    assert len(set(by_trials)) == len(by_trials)
    by_obs = [deflated_sharpe(0.1, 10, n, 0.0, 3.0) for n in (50, 100, 500, 2000)]
    assert by_obs == sorted(by_obs)
    assert len(set(by_obs)) == len(by_obs)


def test_deflated_sharpe_penalizes_negative_skew_and_fat_tails():
    normal = deflated_sharpe(0.1, 1, 101, 0.0, 3.0)
    assert deflated_sharpe(0.1, 1, 101, -1.0, 8.0) < normal


def test_deflated_sharpe_multiple_trials_against_the_hand_computed_value():
    # Diez intentos: E[max] = (1 - g) Phi^-1(0,9) + g Phi^-1(1 - 1/(10 e)).
    gamma = 0.5772156649015329
    q1 = 1.2815515655446004  # Phi^-1(0,9)
    q2 = NormalDist().inv_cdf(1.0 - 1.0 / (10.0 * math.e))
    expected_max = (1.0 - gamma) * q1 + gamma * q2
    assert 1.5 < expected_max < 1.7  # sanidad de la cuenta
    benchmark = expected_max / math.sqrt(100)  # V = 1 / (n_obs - 1), n_obs = 101
    z = (0.2 - benchmark) * 10 / math.sqrt(1.0 + 0.2**2 / 2.0)
    assert deflated_sharpe(0.2, 10, 101, 0.0, 3.0) == pytest.approx(NormalDist().cdf(z), abs=1e-12)


@pytest.mark.parametrize(
    "args",
    [
        (0.1, 0, 100, 0.0, 3.0),  # n_trials < 1
        (0.1, 1, 1, 0.0, 3.0),  # n_obs < 2
        (2.0, 1, 100, 1.0, 1.0),  # denominador 1 - 2 + 0 = -1
    ],
)
def test_deflated_sharpe_rejects_invalid_inputs(args):
    with pytest.raises(ValueError):
        deflated_sharpe(*args)
