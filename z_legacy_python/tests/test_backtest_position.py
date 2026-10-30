"""
Contratos del motor como codigo (`backtest/position.py`, seccion 2.1 del diseño
del exploratorio): costos, lados, funding, neto de un trade y equity por vela.

Las referencias de los tests no repiten la formula de M2: llevan la cuenta en
unidades (cuanto se compro o se vendio, cuanto se pago de costo y de funding),
que es otra derivacion del mismo numero. Velas y trades sinteticos, de
`tests/helpers_backtest.py`.
"""

from __future__ import annotations

import dataclasses
import math

import numpy as np
import pandas as pd
import pytest

from sr_aurum.backtest import (
    LONG,
    MAX_EXPOSURE,
    SHORT,
    SIDES,
    CostSpec,
    equity_curve,
    funding_path,
    trade_net,
    validate_trade,
)
from sr_aurum.backtest.position import (
    REASONS,
    ExitReason,
    exit_fill_time,
    funding_by_candle,
    funding_events_in,
    trade_marks,
)

from .helpers_backtest import funding_events, make_trade, synthetic_ohlcv

COST = CostSpec(0.004, 0.001)  # c = 0,5%: grande a proposito, para que se vea
CLOSES = [100.0, 102.0, 101.0, 99.0, 103.0, 104.0, 98.0, 100.0, 97.0, 101.0, 105.0, 104.0]


def _ohlc(closes=CLOSES) -> pd.DataFrame:
    """Velas con mecha de 1 por arriba y por abajo del cuerpo: extremos distintos del cierre."""
    closes = np.asarray(closes, dtype=float)
    opens = np.concatenate(([closes[0]], closes[:-1]))
    return synthetic_ohlcv(
        closes,
        opens=opens,
        highs=np.maximum(opens, closes) + 1.0,
        lows=np.minimum(opens, closes) - 1.0,
    )


def _events(ohlc: pd.DataFrame, rates: dict[int, float], minutes: int = 30) -> pd.Series:
    """Un evento por vela pedida, `minutes` despues de su apertura."""
    return funding_events({ohlc.index[k] + pd.Timedelta(minutes=minutes): r for k, r in rates.items()})


def _units_equity(
    side: str, e0: float, f: float, c: float, fill: float, price: float, F: float, exiting: bool
):
    """
    Equity llevando la cuenta en unidades, sin la formula de M2.

    Entra `f x e0`, paga el costo `c` sobre ese nocional y queda con
    `q` unidades. El funding se paga (largo) o se cobra (corto) sobre
    `q x fill x F`. Al salir paga `c` sobre el nocional de salida `q x price`.
    """
    cash = (1.0 - f) * e0
    margin = f * e0
    q = (1.0 - c) * margin / fill
    if side == "long":
        value = cash + q * price - q * fill * F
    else:
        value = cash + (1.0 - c) * margin + q * (fill - price) + q * fill * F
    if exiting:
        value -= c * q * price
    return value


# ---------------------------------------------------------------------------
# 1. Catalogo: costos y lados
# ---------------------------------------------------------------------------


def test_cost_spec_sums_fee_and_slippage_per_side():
    cost = CostSpec(fee_pct=0.001, slippage_pct=0.0005)
    assert cost.per_side == pytest.approx(0.0015)
    with pytest.raises(dataclasses.FrozenInstanceError):
        cost.fee_pct = 0.0  # type: ignore[misc]


def test_sides_are_a_catalog():
    assert (LONG.name, LONG.sign, LONG.adverse, LONG.favorable, LONG.liq_pct) == (
        "long",
        1,
        "low",
        "high",
        None,
    )
    assert (SHORT.name, SHORT.sign, SHORT.adverse, SHORT.favorable, SHORT.liq_pct) == (
        "short",
        -1,
        "high",
        "low",
        0.9,
    )
    assert SIDES == {"long": LONG, "short": SHORT}
    assert MAX_EXPOSURE == 1.0
    with pytest.raises(dataclasses.FrozenInstanceError):
        LONG.sign = -1  # type: ignore[misc]


# ---------------------------------------------------------------------------
# 2. Funding (M8)
# ---------------------------------------------------------------------------


def test_funding_path_charges_each_event_on_the_open_of_its_candle():
    labels = pd.date_range("2024-01-01", periods=4, freq="1h", tz="UTC")
    opens = np.array([100.0, 110.0, 120.0, 130.0])
    events = funding_events(
        {
            "2024-01-01 00:00": 0.001,  # = t_in: se cobra, vela 0
            "2024-01-01 01:30": 0.002,  # mitad de la vela 1
            "2024-01-01 03:59": 0.0005,  # vela 3, antes del cierre
        }
    )
    F = funding_path(events, labels, opens, 100.0, labels[0], labels[-1] + pd.Timedelta("1h"))
    # Cada evento suma tasa x apertura de SU vela / fill.
    expected = np.cumsum([0.001 * 100 / 100, 0.002 * 110 / 100, 0.0, 0.0005 * 130 / 100])
    np.testing.assert_allclose(F, expected, rtol=0, atol=1e-15)


@pytest.mark.parametrize("reason", ["signal", "sl"])
def test_only_events_inside_the_holding_are_charged(reason):
    """`t_in <= evento < t_out`: entra el de la hora exacta de entrada, no el de la de salida."""
    labels = pd.date_range("2024-01-01", periods=3, freq="1h", tz="UTC")
    opens = np.array([100.0, 100.0, 100.0])
    t_in = labels[0]
    # signal sale en la apertura de la ultima vela; sl, dentro de ella y fechado a su cierre.
    t_out = labels[-1] if reason == "signal" else labels[-1] + pd.Timedelta("1h")
    events = funding_events(
        {
            t_in - pd.Timedelta("1ns"): 1.0,  # antes de entrar
            t_in: 0.01,  # en la entrada: se cobra
            labels[1]: 0.02,  # adentro
            labels[2]: 0.04,  # = t_out con signal (no se cobra); adentro con sl
            labels[2] + pd.Timedelta("1h"): 0.08,  # = t_out con sl: no se cobra
            labels[2] + pd.Timedelta("2h"): 1.0,  # despues de salir
        }
    )
    F = funding_path(events, labels, opens, 100.0, t_in, t_out)
    last = 0.04 if reason == "sl" else 0.0
    np.testing.assert_allclose(F, [0.01, 0.03, 0.03 + last], rtol=0, atol=1e-15)


def test_negative_funding_flips_the_sign():
    """Con tasa negativa el largo cobra y el corto paga: `funding_pct` cambia de signo."""
    ohlc = _ohlc()
    events = _events(ohlc, {2: -0.001, 3: -0.002})
    long = make_trade("long", ohlc, 1, 5, funding=events)
    short = make_trade("short", ohlc, 1, 5, funding=events)
    F = (
        -0.001 * ohlc["open"].iloc[2] / ohlc["open"].iloc[1]
        - 0.002 * ohlc["open"].iloc[3] / ohlc["open"].iloc[1]
    )
    assert long["path"]["funding"].iloc[-1] == pytest.approx(F)
    assert short["path"]["funding"].iloc[-1] == pytest.approx(F)  # sin signo de lado
    assert long["funding_pct"] == pytest.approx(F) and long["funding_pct"] < 0  # cobro
    assert short["funding_pct"] == pytest.approx(-F) and short["funding_pct"] > 0  # pago
    assert trade_net(long, COST) > trade_net(long, COST, with_funding=False)
    assert trade_net(short, COST) < trade_net(short, COST, with_funding=False)


def test_positive_funding_long_pays_short_receives():
    ohlc = _ohlc()
    events = _events(ohlc, {2: 0.001})
    long = make_trade("long", ohlc, 1, 5, funding=events)
    short = make_trade("short", ohlc, 1, 5, funding=events)
    assert long["funding_pct"] > 0 > short["funding_pct"]
    assert long["funding_pct"] == pytest.approx(-short["funding_pct"])


def test_funding_by_candle_places_each_event_in_the_last_candle_at_or_before_it():
    """
    B2 del paso 9e: la regla unica. Cuenta `labels[0] <= t < end`; un evento
    entre etiquetas cae en la vela anterior, y los de una misma vela suman.
    """
    labels = pd.date_range("2024-01-01", periods=4, freq="1h", tz="UTC")
    end = labels[-1] + pd.Timedelta("1h")
    events = funding_events(
        {
            labels[0] - pd.Timedelta("1us"): 1.0,  # antes de labels[0]: no cuenta
            labels[0]: 0.001,  # borde izquierdo: cuenta, vela 0
            labels[1] + pd.Timedelta("30min"): 0.002,  # entre la 1 y la 2: vela 1
            labels[1] + pd.Timedelta("45min"): 0.004,  # la misma vela: suma
            end - pd.Timedelta("1us"): 0.0005,  # justo antes de `end`: ultima vela
            end: 1.0,  # `end` excluido
        }
    )
    np.testing.assert_array_equal(
        funding_by_candle(events, labels, end), np.array([0.001, 0.002 + 0.004, 0.0, 0.0005])
    )
    # Con `end` antes, el ultimo evento ya no cuenta: `end` manda, no la ultima etiqueta.
    np.testing.assert_array_equal(
        funding_by_candle(events, labels, labels[-1]), np.array([0.001, 0.002 + 0.004, 0.0, 0.0])
    )
    # Desordenados da lo mismo.
    np.testing.assert_array_equal(
        funding_by_candle(events.iloc[::-1], labels, end), funding_by_candle(events, labels, end)
    )


def test_funding_by_candle_without_events_is_zero():
    """Una serie sin funding (el oro) es una Series vacia con DatetimeIndex: ceros, no un error."""
    labels = pd.date_range("2024-01-01", periods=3, freq="1D", tz="UTC")
    by_candle = funding_by_candle(funding_events({}), labels, labels[-1] + pd.Timedelta("1D"))
    assert by_candle.dtype == np.float64
    np.testing.assert_array_equal(by_candle, np.zeros(3))


def test_funding_by_candle_rejects_what_it_cannot_place():
    labels = pd.date_range("2024-01-01", periods=2, freq="1h", tz="UTC")
    end = labels[-1] + pd.Timedelta("1h")
    with pytest.raises(ValueError, match="no finitas"):
        funding_by_candle(funding_events({labels[1]: float("nan")}), labels, end)
    # Un NaN fuera del tramo no molesta: no se cuenta.
    outside = funding_events({end: float("nan")})
    np.testing.assert_array_equal(funding_by_candle(outside, labels, end), [0.0, 0.0])
    with pytest.raises(ValueError, match="DatetimeIndex"):
        funding_by_candle(pd.Series([0.001], index=[0]), labels, end)
    with pytest.raises(ValueError, match="crecientes"):
        funding_by_candle(funding_events({}), labels[::-1], end)
    with pytest.raises(ValueError, match="no tiene velas"):
        funding_by_candle(funding_events({}), labels[:0], end)


def test_funding_events_in_is_half_open():
    """P1 del paso 9f: `start <= t < end`, con `start` incluido y `end` excluido."""
    start = pd.Timestamp("2024-01-01", tz="UTC")
    end = start + pd.Timedelta("1D")
    events = funding_events(
        {
            start - pd.Timedelta("1us"): 1.0,  # antes de `start`: no cuenta
            start: 0.001,  # `start` incluido
            start + pd.Timedelta("8h"): 0.002,
            end - pd.Timedelta("1us"): 0.004,  # justo antes de `end`: cuenta
            end: 1.0,  # `end` excluido
        }
    )
    inside = funding_events_in(events, start, end)
    assert list(inside.index) == [start, start + pd.Timedelta("8h"), end - pd.Timedelta("1us")]
    np.testing.assert_array_equal(inside.to_numpy(), [0.001, 0.002, 0.004])
    # Una ventana vacia (start == end) no tiene eventos, aunque haya uno en `start`.
    assert len(funding_events_in(events, start, start)) == 0


def test_funding_events_in_without_events_is_empty():
    """Una serie sin funding (el oro) da una serie vacia con DatetimeIndex, no un error."""
    start = pd.Timestamp("2024-01-01", tz="UTC")
    inside = funding_events_in(funding_events({}), start, start + pd.Timedelta("1D"))
    assert len(inside) == 0
    assert isinstance(inside.index, pd.DatetimeIndex)


def test_funding_events_in_counts_events_that_share_a_candle():
    """
    Con velas de 1d y funding cada 8 h, tres eventos caen en la misma vela:
    `funding_by_candle` los suma en una, pero `len` cuenta los tres. Y una
    tasa 0 es un evento: cuenta aunque no mueva la suma.
    """
    labels = pd.date_range("2024-01-01", periods=2, freq="1D", tz="UTC")
    end = labels[-1] + pd.Timedelta("1D")
    events = funding_events(
        {
            labels[0]: 0.001,
            labels[0] + pd.Timedelta("8h"): 0.002,  # la misma vela que el anterior
            labels[1] + pd.Timedelta("8h"): 0.0,  # tasa 0: un evento igual
        }
    )
    by_candle = funding_by_candle(events, labels, end)
    np.testing.assert_array_equal(by_candle, [0.001 + 0.002, 0.0])
    assert np.count_nonzero(by_candle) == 1
    inside = funding_events_in(events, labels[0], end)
    assert len(inside) == 3
    assert list(inside.index) == list(events.index)


def test_funding_events_in_rejects_what_it_cannot_count():
    start = pd.Timestamp("2024-01-01", tz="UTC")
    end = start + pd.Timedelta("1D")
    with pytest.raises(ValueError, match="DatetimeIndex"):
        funding_events_in(pd.Series([0.001], index=[0]), start, end)
    with pytest.raises(ValueError, match="no finitas"):
        funding_events_in(funding_events({start: float("inf")}), start, end)
    # Una tasa no finita fuera de la ventana no se mira.
    assert len(funding_events_in(funding_events({end: float("nan")}), start, end)) == 0


def _funding_path_per_event(events, labels, opens, entry_price, t_in, t_out) -> np.ndarray:
    """La cuenta de `funding_path` antes del paso 9e, evento por evento, como referencia."""
    per_candle = np.zeros(len(labels))
    for t, rate in events.items():
        if t_in <= t < t_out:
            k = int(labels.searchsorted(t, side="right")) - 1
            per_candle[k] += rate * opens[k] / entry_price
    return np.cumsum(per_candle)


@pytest.mark.parametrize("reason", ["signal", "sl"])
def test_funding_path_is_funding_by_candle_on_the_holding(reason):
    """
    `funding_path` es `cumsum(funding_by_candle(eventos de [t_in, t_out), labels, t_out)
    x opens / fill)`, y da lo mismo que la cuenta evento por evento de antes,
    con varios eventos por vela (velas de 1d y funding cada 8 h).
    """
    labels = pd.date_range("2024-01-01", periods=5, freq="1D", tz="UTC")
    opens = np.array([100.0, 103.0, 97.0, 110.0, 105.0])
    events = funding_events(
        {t: 0.0001 * (1 + k % 4) for k, t in enumerate(pd.date_range("2023-12-31", periods=21, freq="8h"))}
    )
    t_in = labels[1]
    t_out = labels[-1] if reason == "signal" else labels[-1] + pd.Timedelta("1D")
    path_labels, path_opens = labels[1:], opens[1:]
    F = funding_path(events, path_labels, path_opens, 103.0, t_in, t_out)

    held = events[(events.index >= t_in) & (events.index < t_out)]
    np.testing.assert_array_equal(
        F, np.cumsum(funding_by_candle(held, path_labels, t_out) * path_opens / 103.0)
    )
    reference = _funding_path_per_event(events, path_labels, path_opens, 103.0, t_in, t_out)
    np.testing.assert_allclose(F, reference, rtol=1e-14, atol=1e-18)
    assert np.count_nonzero(np.diff(np.concatenate(([0.0], F)))) >= 3  # el test no es trivial


def test_funding_path_rejects_inputs_it_cannot_place():
    labels = pd.date_range("2024-01-01", periods=2, freq="1h", tz="UTC")
    opens = np.array([100.0, 100.0])
    empty = funding_events({})
    with pytest.raises(ValueError, match="t_in"):
        funding_path(empty, labels, opens, 100.0, labels[0] - pd.Timedelta("1h"), labels[1])
    with pytest.raises(ValueError, match="opens"):
        funding_path(empty, labels, opens[:1], 100.0, labels[0], labels[1])
    with pytest.raises(ValueError, match="no finitas"):
        funding_path(funding_events({labels[0]: float("nan")}), labels, opens, 100.0, labels[0], labels[1])
    # Un NaN fuera de la tenencia no molesta: no se cobra.
    outside = funding_events({labels[1] + pd.Timedelta("5h"): float("nan")})
    np.testing.assert_array_equal(
        funding_path(outside, labels, opens, 100.0, labels[0], labels[1]), [0.0, 0.0]
    )


# ---------------------------------------------------------------------------
# 3. Neto de un trade
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("side", ["long", "short"])
@pytest.mark.parametrize("with_funding", [True, False])
@pytest.mark.parametrize(
    "reason,exit_at,exit_price",
    [("signal", 6, None), ("sl", 3, 98.5), ("tp", 4, 103.5), ("end", 11, None)],
)
def test_trade_net_matches_units_accounting(side, with_funding, reason, exit_at, exit_price):
    ohlc = _ohlc()
    trade = make_trade(
        side,
        ohlc,
        1,
        exit_at,
        reason=reason,
        exit_price=exit_price,
        funding=_events(ohlc, {1: 0.003, 2: -0.001, 3: 0.002}),
    )
    F = trade["path"]["funding"].iloc[-1] if with_funding else 0.0
    expected = (
        _units_equity(side, 1.0, 1.0, COST.per_side, trade["entry_price"], trade["exit_price"], F, True) - 1.0
    )
    assert trade_net(trade, COST, with_funding=with_funding) == pytest.approx(expected, rel=0, abs=1e-14)


def test_trade_net_by_hand():
    """Un numero escrito a mano: largo 100 -> 110, c = 0,5%, funding pagado 0,2%."""
    trade = {"entry_price": 100.0, "exit_price": 110.0, "gross_pct": 0.10, "funding_pct": 0.002}
    # (1 - c) x (1 + 0,10 - 0,002) - c x (1 - c) x 1,1 - 1
    assert trade_net(trade, COST) == pytest.approx(0.995 * 1.098 - 0.005 * 0.995 * 1.1 - 1.0, abs=1e-15)
    assert trade_net(trade, COST, with_funding=False) == pytest.approx(
        0.995 * 1.1 - 0.005 * 0.995 * 1.1 - 1.0, abs=1e-15
    )
    assert trade_net(trade, CostSpec(0.0, 0.0)) == pytest.approx(0.098, abs=1e-15)


# ---------------------------------------------------------------------------
# 4. Equity por vela (M2, M5)
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("side", ["long", "short"])
@pytest.mark.parametrize("exposure", [1.0, 0.4])
@pytest.mark.parametrize("with_funding", [True, False])
def test_equity_follows_units_accounting(side, exposure, with_funding):
    """
    Cada vela en posicion vale lo que valen la caja y las unidades a su cierre;
    la de salida, ya cobrado el costo de salida.
    """
    ohlc = _ohlc()
    trade = make_trade(side, ohlc, 2, 7, funding=_events(ohlc, {2: 0.003, 4: -0.001, 6: 0.002}))
    equity = equity_curve(ohlc.index, [trade], COST, exposure, with_funding=with_funding)

    c, fill, path = COST.per_side, trade["entry_price"], trade["path"]
    funding = path["funding"] if with_funding else pd.Series(0.0, index=path.index)
    for label in ohlc.index:
        if label < path.index[0]:
            expected = 1.0
        elif label < path.index[-1]:
            expected = _units_equity(
                side, 1.0, exposure, c, fill, path.loc[label, "close"], funding[label], False
            )
        else:
            expected = _units_equity(
                side, 1.0, exposure, c, fill, trade["exit_price"], funding.iloc[-1], True
            )
        assert equity[label] == pytest.approx(expected, rel=0, abs=1e-14), label


@pytest.mark.parametrize("side", ["long", "short"])
def test_equity_is_flat_out_of_position(side):
    ohlc = _ohlc()
    first = make_trade(side, ohlc, 1, 3)
    second = make_trade(side, ohlc, 6, 8, reason="sl", exit_price=96.5)
    equity = equity_curve(ohlc.index, [first, second], COST, 1.0)

    after_first = 1.0 + trade_net(first, COST)
    after_second = after_first * (1.0 + trade_net(second, COST))
    assert (equity.iloc[:1] == 1.0).all()  # antes de la primera entrada
    assert (equity.iloc[3:6] == after_first).all()  # de la salida a la proxima entrada
    assert (equity.iloc[8:] == after_second).all()  # despues de la ultima salida
    # Y en posicion si se mueve: el test no pasa con una curva constante.
    assert equity.iloc[1] != 1.0 and equity.iloc[6] != after_first


def _mixed_trades(ohlc: pd.DataFrame) -> list[dict]:
    """Los dos lados, un flip (vela compartida), un stop, un tp y un `end`, con funding."""
    events = _events(ohlc, {k: 0.001 * (-1) ** k for k in range(len(ohlc))})
    return [
        make_trade("long", ohlc, 0, 2, reason="flip", funding=events),
        make_trade("short", ohlc, 2, 4, reason="sl", exit_price=103.5, funding=events),
        make_trade("short", ohlc, 5, 7, reason="tp", exit_price=99.5, funding=events),
        make_trade("long", ohlc, 9, 11, reason="end", funding=events),
    ]


@pytest.mark.parametrize("exposure", [1.0, 0.3])
@pytest.mark.parametrize("with_funding", [True, False])
def test_equity_end_matches_compounded_trades(exposure, with_funding):
    ohlc = _ohlc()
    trades = _mixed_trades(ohlc)
    equity = equity_curve(ohlc.index, trades, COST, exposure, with_funding=with_funding)
    compounded = math.prod(1.0 + exposure * trade_net(t, COST, with_funding=with_funding) for t in trades)
    assert equity.iloc[-1] == pytest.approx(compounded, rel=1e-14)
    # Tambien al cierre de la vela de salida de cada trade.
    running = 1.0
    for trade in trades[:-1]:
        running *= 1.0 + exposure * trade_net(trade, COST, with_funding=with_funding)
        if trade["reason"] != "flip":  # en el flip la vela es del trade nuevo
            assert equity[trade["exit_time"]] == pytest.approx(running, rel=1e-14)


def test_flip_closes_the_old_trade_first_on_the_shared_candle():
    """En la vela del flip el equity es la marca del trade nuevo, sobre el equity que dejo el viejo."""
    ohlc = _ohlc()
    old = make_trade("long", ohlc, 1, 4, reason="flip")
    new = make_trade("short", ohlc, 4, 8)
    exposure, c = 0.5, COST.per_side
    equity = equity_curve(ohlc.index, [old, new], COST, exposure)

    e_after_old = 1.0 + exposure * trade_net(old, COST)
    shared = ohlc.index[4]
    expected = _units_equity(
        "short", e_after_old, exposure, c, new["entry_price"], ohlc["close"].iloc[4], 0.0, False
    )
    assert equity[shared] == pytest.approx(expected, rel=0, abs=1e-14)
    assert equity.iloc[3] == pytest.approx(
        _units_equity("long", 1.0, exposure, c, old["entry_price"], ohlc["close"].iloc[3], 0.0, False),
        abs=1e-14,
    )


def test_trades_must_be_in_order_and_not_overlap():
    ohlc = _ohlc()
    a = make_trade("long", ohlc, 1, 4)  # signal: no es un flip
    b = make_trade("short", ohlc, 4, 6)
    c = make_trade("long", ohlc, 3, 6)
    flip_long = make_trade("long", ohlc, 1, 4, reason="flip")
    same_side = make_trade("long", ohlc, 4, 6)
    with pytest.raises(ValueError, match="pisa"):
        equity_curve(ohlc.index, [a, b], COST, 1.0)  # comparten vela sin flip
    with pytest.raises(ValueError, match="pisa"):
        equity_curve(ohlc.index, [a, c], COST, 1.0)  # se superponen
    with pytest.raises(ValueError, match="pisa"):
        equity_curve(ohlc.index, [b, a], COST, 1.0)  # desordenados
    with pytest.raises(ValueError, match="pisa"):
        equity_curve(ohlc.index, [flip_long, same_side], COST, 1.0)  # un flip abre el otro lado
    equity_curve(ohlc.index, [flip_long, b], COST, 1.0)  # el flip si comparte


def test_trades_must_fall_on_the_index():
    ohlc = _ohlc()
    trade = make_trade("long", ohlc, 1, 4)
    with pytest.raises(ValueError, match="indice"):
        equity_curve(ohlc.index[2:], [trade], COST, 1.0)  # entra antes de trade_start
    gapped = ohlc.index.delete(2)  # el indice no tiene una vela que el camino si
    with pytest.raises(ValueError, match="una fila por vela"):
        equity_curve(gapped, [trade], COST, 1.0)


def test_equity_is_a_float_series_on_the_given_index():
    ohlc = _ohlc()
    trade_start = ohlc.index[1:]
    equity = equity_curve(trade_start, [make_trade("short", ohlc, 2, 5)], COST, 1.0)
    assert equity.name == "equity"
    assert equity.dtype == np.float64
    assert equity.index.equals(trade_start)
    empty = equity_curve(ohlc.index, [], COST, 1.0)
    assert (empty == 1.0).all() and len(empty) == len(ohlc)


def test_equity_stays_at_zero_after_a_wipeout():
    """Un corto liquidado con gap muy por encima del +90% deja el equity en cero o menos."""
    closes = [100.0, 100.0, 100.0, 250.0, 250.0, 240.0, 260.0, 300.0]
    opens = [100.0, 100.0, 100.0, 250.0, 250.0, 250.0, 240.0, 260.0]
    ohlc = synthetic_ohlcv(closes, opens=opens)
    wipeout = make_trade("short", ohlc, 1, 3, reason="liq", exit_price=250.0)  # abre en 250 > 190
    winner = make_trade("long", ohlc, 5, 7)  # despues del cero no se aplica
    assert 1.0 + trade_net(wipeout, COST) <= 0.0
    equity = equity_curve(ohlc.index, [wipeout, winner], COST, 1.0)
    assert (equity.iloc[:3] > 0).all()
    assert (equity.iloc[3:] == 0.0).all()


def test_equity_is_zero_from_the_candle_whose_mark_is_not_positive():
    """
    Un corto sin liquidar cuyo cierre pasa el doble del fill: cero desde esa
    vela, aunque despues se recupere.
    """
    closes = [100.0, 100.0, 150.0, 205.0, 120.0, 90.0, 80.0]
    ohlc = synthetic_ohlcv(closes)
    trade = make_trade("short", ohlc, 1, 6)
    assert trade_net(trade, COST) > 0  # el trade solo termina ganando
    equity = equity_curve(ohlc.index, [trade], COST, 1.0)
    assert equity.iloc[2] > 0
    assert (equity.iloc[3:] == 0.0).all()


def test_equity_exactly_zero_counts_as_a_wipeout():
    """Cero exacto tambien es ruina: un corto sin costo cuyo cierre es justo el doble del fill."""
    ohlc = synthetic_ohlcv([100.0, 100.0, 200.0, 150.0, 120.0])
    trade = make_trade("short", ohlc, 1, 4)
    equity = equity_curve(ohlc.index, [trade], CostSpec(0.0, 0.0), 1.0)
    assert equity.iloc[1] == 1.0
    assert (equity.iloc[2:] == 0.0).all()  # 1 + (-1) x (200 / 100 - 1) = 0, y no se recupera


def test_equity_without_funding_equals_a_zero_funding_run():
    ohlc = _ohlc()
    events = _events(ohlc, {k: 0.002 for k in range(len(ohlc))})
    plan = [("long", 0, 2, "flip"), ("short", 2, 5, "signal"), ("long", 7, 11, "end")]
    funded = [make_trade(s, ohlc, a, b, reason=r, funding=events) for s, a, b, r in plan]
    unfunded = [make_trade(s, ohlc, a, b, reason=r) for s, a, b, r in plan]

    without = equity_curve(ohlc.index, funded, COST, 0.7, with_funding=False)
    pd.testing.assert_series_equal(without, equity_curve(ohlc.index, unfunded, COST, 0.7), check_exact=True)
    for f, u in zip(funded, unfunded, strict=True):
        assert trade_net(f, COST, with_funding=False) == trade_net(u, COST)
    # El funding si cuenta cuando se pide: si no, el test no prueba nada.
    assert not equity_curve(ohlc.index, funded, COST, 0.7).equals(without)


@pytest.mark.parametrize("side", ["long", "short"])
@pytest.mark.parametrize("column", ["close", "adverse"])
@pytest.mark.parametrize("with_funding", [True, False])
def test_trade_marks_values_every_row_without_the_exit_cost(side, column, with_funding):
    """
    `trade_marks` (mejora a del paso 9e) valua cada fila al precio que se le
    pasa, sobre el equity al entrar, y en NINGUNA fila resta el costo de salida:
    la ultima la resuelve quien llama.
    """
    ohlc = _ohlc()
    trade = make_trade(side, ohlc, 2, 7, funding=_events(ohlc, {2: 0.003, 4: -0.001, 6: 0.002}))
    path, e0, f = trade["path"], 1.3, 0.6
    marks = trade_marks(trade, path[column], e0, COST, f, with_funding=with_funding)
    assert isinstance(marks, np.ndarray) and marks.dtype == np.float64 and marks.shape == (len(path),)
    funding = path["funding"] if with_funding else pd.Series(0.0, index=path.index)
    expected = [
        _units_equity(side, e0, f, COST.per_side, trade["entry_price"], price, F, False)
        for price, F in zip(path[column], funding, strict=True)
    ]
    np.testing.assert_allclose(marks, expected, rtol=0, atol=1e-14)
    with pytest.raises(ValueError, match="prices"):
        trade_marks(trade, path[column].iloc[:-1], e0, COST, f)


@pytest.mark.parametrize("exposure", [0.0, -0.5, 1.0 + 1e-9, 2.0, float("nan"), float("inf")])
def test_exposure_out_of_range_is_rejected(exposure):
    ohlc = _ohlc()
    with pytest.raises(ValueError, match="exposure"):
        equity_curve(ohlc.index, [make_trade("long", ohlc, 1, 3)], COST, exposure)


@pytest.mark.parametrize("exposure", [1e-6, 0.5, MAX_EXPOSURE])
def test_exposure_inside_the_range_is_accepted(exposure):
    ohlc = _ohlc()
    equity = equity_curve(ohlc.index, [make_trade("long", ohlc, 1, 3)], COST, exposure)
    assert equity.iloc[-1] == pytest.approx(1.0 + exposure * trade_net(make_trade("long", ohlc, 1, 3), COST))


# ---------------------------------------------------------------------------
# 5. Contrato del trade
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("side", ["long", "short"])
@pytest.mark.parametrize(
    "reason,exit_price",
    [("signal", None), ("flip", None), ("sl", 98.5), ("tp", 103.5), ("liq", 98.5), ("end", None)],
)
def test_last_row_of_the_path_follows_the_exit_reason(side, reason, exit_price):
    ohlc = _ohlc()
    trade = make_trade(side, ohlc, 1, 4, reason=reason, exit_price=exit_price)
    path, candle, s = trade["path"], ohlc.iloc[4], SIDES[side]
    assert list(path.index) == list(ohlc.index[1:5])
    assert path["close"].iloc[-1] == trade["exit_price"]
    # Filas intermedias: los extremos de la vela, segun el lado.
    np.testing.assert_array_equal(path["adverse"].iloc[:-1], ohlc[s.adverse].iloc[1:4])
    np.testing.assert_array_equal(path["favorable"].iloc[:-1], ohlc[s.favorable].iloc[1:4])
    adverse = candle[s.adverse] if reason in ("tp", "end") else trade["exit_price"]
    favorable = candle[s.favorable] if reason == "end" else trade["exit_price"]
    assert path["adverse"].iloc[-1] == adverse
    assert path["favorable"].iloc[-1] == favorable
    validate_trade(trade)


def _valid_trade() -> dict:
    ohlc = _ohlc()
    return make_trade("short", ohlc, 1, 5, funding=_events(ohlc, {2: 0.001, 3: 0.002}))


def _with_path(trade: dict, path: pd.DataFrame) -> dict:
    return {**trade, "path": path}


def _set_last(trade: dict, column: str, value: float) -> dict:
    path = trade["path"].copy()
    path.iloc[-1, path.columns.get_loc(column)] = value
    return _with_path(trade, path)


BROKEN = {
    "falta un campo": lambda t: {k: v for k, v in t.items() if k != "funding_pct"},
    "sobra un campo": lambda t: {**t, "pnl_pct": 0.0},
    "lado desconocido": lambda t: {**t, "side": "buy"},
    "lado como objeto": lambda t: {**t, "side": SHORT},
    "motivo desconocido": lambda t: {**t, "reason": "stop"},
    "hora como texto": lambda t: {**t, "entry_time": str(t["entry_time"])},
    "sale antes de entrar": lambda t: {**t, "exit_time": t["entry_time"] - pd.Timedelta("1h")},
    "precio entero": lambda t: {**t, "entry_price": int(t["entry_price"])},
    "precio negativo": lambda t: {**t, "exit_price": -t["exit_price"]},
    "precio nan": lambda t: {**t, "entry_price": float("nan")},
    "gross sin signo de lado": lambda t: {**t, "gross_pct": -t["gross_pct"]},
    "gross no float": lambda t: {**t, "gross_pct": 0},
    "funding sin signo de lado": lambda t: {**t, "funding_pct": -t["funding_pct"]},
    "camino no es frame": lambda t: {**t, "path": t["path"].to_dict()},
    "columna renombrada": lambda t: _with_path(t, t["path"].rename(columns={"funding": "f"})),
    "columna de mas": lambda t: _with_path(t, t["path"].assign(extra=0.0)),
    "columna float32": lambda t: _with_path(t, t["path"].astype({"adverse": np.float32})),
    "sin la vela de entrada": lambda t: _with_path(t, t["path"].iloc[1:]),
    "sin la vela de salida": lambda t: _with_path(t, t["path"].iloc[:-1]),
    "camino al reves": lambda t: _with_path(t, t["path"].iloc[::-1]),
    "camino vacio": lambda t: _with_path(t, t["path"].iloc[:0]),
    "nan en el camino": lambda t: _with_path(t, t["path"].replace(t["path"]["close"].iloc[1], np.nan)),
    "ultimo cierre no es la salida": lambda t: _set_last(t, "close", t["exit_price"] + 1.0),
    "adverso de signal no es la salida": lambda t: _set_last(t, "adverse", t["exit_price"] + 1.0),
    "favorable de signal no es la salida": lambda t: _set_last(t, "favorable", t["exit_price"] - 1.0),
    "extremos de largo en un corto": lambda t: _with_path(
        t, t["path"].rename(columns={"adverse": "favorable", "favorable": "adverse"})
    ),
}


@pytest.mark.parametrize("breakage", sorted(BROKEN))
def test_validate_trade_rejects_a_broken_contract(breakage):
    trade = _valid_trade()
    validate_trade(trade)  # el de partida cumple
    broken = BROKEN[breakage](trade)
    with pytest.raises(ValueError):
        validate_trade(broken)


def test_validate_trade_rejects_extremes_on_the_wrong_side_of_the_entry():
    """En la vela de entrada el extremo adverso no puede quedar del lado favorable del fill (la apertura)."""
    ohlc = _ohlc()
    trade = make_trade("long", ohlc, 1, 3)
    path = trade["path"].copy()
    path.iloc[0, path.columns.get_loc("adverse")] = trade["entry_price"] + 0.5  # low arriba de la apertura
    path.iloc[0, path.columns.get_loc("close")] = (
        trade["entry_price"] + 1.0
    )  # sin tocar el chequeo del cierre
    with pytest.raises(ValueError, match="adverse"):
        validate_trade(_with_path(trade, path))


# ---------------------------------------------------------------------------
# 6. Motivos de salida (paso 9e, B1): un solo catalogo
# ---------------------------------------------------------------------------

# La hora del fill de salida de la seccion 2.1, escrita aca a proposito: es la
# especificacion contra la que se mide el catalogo, no una copia que lo use.
FILLS_AT_OPEN = {"signal": True, "flip": True, "sl": False, "tp": False, "liq": False, "end": False}


@pytest.mark.parametrize("reason", sorted(FILLS_AT_OPEN))
def test_exit_fill_time(reason):
    """En la apertura (`signal`, `flip`): la etiqueta de la vela. Si no, su cierre."""
    label = pd.Timestamp("2024-01-01 05:00", tz="UTC")
    candle = pd.Timedelta("4h")
    expected = label if FILLS_AT_OPEN[reason] else label + candle
    assert exit_fill_time({"exit_time": label, "reason": reason}, candle) == expected
    # Con un trade entero da lo mismo: solo lee la vela y el motivo.
    ohlc = _ohlc()
    trade = make_trade("long", ohlc, 1, 4, reason=reason, exit_price=_inside_fill(ohlc, 4, reason))
    assert exit_fill_time(trade, pd.Timedelta("1h")) == (
        ohlc.index[4] if FILLS_AT_OPEN[reason] else ohlc.index[4] + pd.Timedelta("1h")
    )


def test_the_catalog_has_the_six_reasons_of_the_contract():
    assert set(REASONS) == set(FILLS_AT_OPEN)
    assert {name: r.fills_at_open for name, r in REASONS.items()} == FILLS_AT_OPEN


@pytest.mark.parametrize("reason", ["stop", "trailing", "", "SL"])
def test_unknown_reason_is_a_key_error(reason):
    """Un motivo que no esta en el catalogo no cae en ningun default."""
    label = pd.Timestamp("2024-01-01", tz="UTC")
    with pytest.raises(KeyError):
        exit_fill_time({"exit_time": label, "reason": reason}, pd.Timedelta("1h"))


def _inside_fill(ohlc: pd.DataFrame, at: int, reason: str) -> float | None:
    """Fill de salida para `make_trade`: None si el motivo lo fija solo; si no, uno dentro de la vela."""
    if REASONS[reason].fills_at_open or reason == "end":
        return None
    return float((ohlc["high"].iloc[at] + ohlc["low"].iloc[at]) / 2.0)


@pytest.mark.parametrize("side", ["long", "short"])
@pytest.mark.parametrize("reason", sorted(REASONS))
def test_every_reason_in_the_catalog_builds_a_valid_trade(side, reason):
    """
    Cada motivo del catalogo arma un trade con `make_trade` que pasa
    `validate_trade`, con la ultima fila del camino que dicen sus dos
    propiedades. Un motivo nuevo entra a este test solo, y lo obliga a
    definirlas.
    """
    exit_reason = REASONS[reason]
    assert isinstance(exit_reason, ExitReason) and exit_reason.name == reason
    assert isinstance(exit_reason.fills_at_open, bool)
    assert exit_reason.last_row_extreme <= {"adverse", "favorable"}

    ohlc = _ohlc()
    trade = make_trade(side, ohlc, 1, 4, reason=reason, exit_price=_inside_fill(ohlc, 4, reason))
    validate_trade(trade)
    candle, s = ohlc.iloc[4], SIDES[side]
    for column in ("adverse", "favorable"):
        expected = (
            candle[getattr(s, column)] if column in exit_reason.last_row_extreme else trade["exit_price"]
        )
        assert trade["path"][column].iloc[-1] == expected, column
    # Y la columna que no lleva el extremo tiene que valer exit_price: si no, no valida.
    for column in {"adverse", "favorable"} - exit_reason.last_row_extreme:
        with pytest.raises(ValueError, match=column):
            validate_trade(_set_last(trade, column, trade["exit_price"] * 1.001))


# ---------------------------------------------------------------------------
# 7. Helpers
# ---------------------------------------------------------------------------


def test_synthetic_ohlcv_defaults():
    ohlc = synthetic_ohlcv([10.0, 12.0, 11.0])
    assert list(ohlc.columns) == ["open", "high", "low", "close", "volume"]
    assert (ohlc.dtypes == np.float64).all()
    assert str(ohlc.index.tz) == "UTC"
    assert list(ohlc["open"]) == [10.0, 10.0, 12.0]
    assert list(ohlc["high"]) == [10.0, 12.0, 12.0]
    assert list(ohlc["low"]) == [10.0, 10.0, 11.0]
    with pytest.raises(ValueError, match="imposible"):
        synthetic_ohlcv([10.0, 12.0], highs=[10.0, 11.0])


def test_make_trade_rejects_fills_the_engine_cannot_produce():
    ohlc = _ohlc()
    with pytest.raises(ValueError, match="exit_price"):
        make_trade("long", ohlc, 1, 3, reason="sl")
    with pytest.raises(ValueError, match="fill de salida"):
        make_trade("long", ohlc, 1, 3, reason="signal", exit_price=1.0)
    with pytest.raises(ValueError, match="posterior"):
        make_trade("short", ohlc, 2, 2, reason="flip")
    # sl en la misma vela de entrada si es posible (M1): una sola fila.
    same = make_trade("long", ohlc, 2, 2, reason="sl", exit_price=100.5)
    assert len(same["path"]) == 1
