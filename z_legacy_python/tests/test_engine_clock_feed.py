"""
Reloj, feed, registros, calendario de aportes y helpers del motor (FASE_2_DISENO.md, paso 13; D5, D6,
D10, D14, D15, D20, D30; seccion 6.1).
"""

from __future__ import annotations

from decimal import Decimal

import numpy as np
import pandas as pd
import pytest
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from sr_aurum.config.run import AccountSpec, ContributionsSpec, SleeveSpec
from sr_aurum.data.candles import SCALE
from sr_aurum.data.resample import FrameCache
from sr_aurum.data.timeframes import BASE_STEP_MS, timeframe_ms
from sr_aurum.domain.account import AssetBook, AssetSpec
from sr_aurum.domain.money import MoneyError, from_scaled, money_context
from sr_aurum.domain.series import ExactBars
from sr_aurum.domain.types import InstrumentId
from sr_aurum.engine.cash import build_cash_schedule, split_cash
from sr_aurum.engine.clock import HistoricalClock
from sr_aurum.engine.feed import (
    FeedError,
    HistoricalFeed,
    InstrumentData,
    LookAheadError,
    PreparedSignals,
    live_window,
)
from sr_aurum.engine.records import REASONS, DecisionRecord, LoopOutcome, NavRow, OrderTag
from sr_aurum.venue.base import (
    CLIENT_ORDER_ID_PREFIX,
    LIST_ID_PREFIX,
    AttachedProtection,
    OrderAck,
    OrderList,
    OrderListAck,
    OrderRequest,
    OrderStatus,
    OrderType,
    ReplaceAck,
    ReplaceOutcome,
    TimeInForce,
    Venue,
    VenueCashMovement,
    VenueFill,
    VenueOrderUpdate,
    attached_level,
    build_client_order_id,
    build_list_id,
    validate_order_list,
    would_trigger_immediately,
)
from sr_aurum.venue.cost import commission
from sr_aurum.venue.instruments import RejectReason

from .helpers_engine import (
    PROTECTION_TRANSCRIPT,
    FaultyVenue,
    IncrementalFeed,
    external_daily_data,
    float_minutes,
    frame_cache,
    instrument_data,
    minimal_run_spec,
    synthetic_minutes,
)

H = timeframe_ms("1h")
H4 = timeframe_ms("4h")
D = timeframe_ms("1d")
T0 = 1_672_617_600_000  # 2023-01-02 00:00 UTC, lunes, en la grilla diaria
BTC = InstrumentId("usdm_perp", "BTCUSDT")
ETH = InstrumentId("spot", "ETHUSDT")
GOLD = InstrumentId("spot", "XAUUSD")


def _bars(labels, duration, price=100):
    labels = np.asarray(labels, dtype=np.int64)
    p = np.full(labels.size, price * SCALE, dtype=np.int64)
    return ExactBars(labels=labels, open=p, high=p, low=p, close=p, volume=None, duration_ms=duration)


# ---------------------------------------------------------------------------
# Reloj
# ---------------------------------------------------------------------------


def test_clock_ticks_are_the_union_of_base_bar_closes():
    """D6, D14, D20, M6: un tick por cierre de vela base, con quienes cierran; huecos salteados."""
    hourly = _bars([T0 - H] + [T0 + k * H for k in range(9) if k != 2], H)  # sin la vela de las 02:00
    four = _bars([T0 + k * H4 for k in range(3)], H4)
    clock = HistoricalClock({ETH: four, BTC: hourly}, trade_start=T0, end=T0 + 8 * H)
    ticks = list(clock.ticks())
    at = [t.at for t in ticks]
    # La vela anterior a trade_start no entra (M6); la de las 02:00 no existe (D20); la de 4h que
    # termina despues de `end` tampoco.
    assert at == [T0 + k * H for k in (1, 2, 4, 5, 6, 7, 8)]
    assert clock.closes().tolist() == at
    assert not clock.closes().flags.writeable
    closing = {t.at: t.closing for t in ticks}
    assert closing[T0 + 4 * H] == (ETH, BTC)  # orden fijo: (mercado, simbolo); "spot" < "usdm_perp"
    assert closing[T0 + 8 * H] == (ETH, BTC)
    assert closing[T0 + 5 * H] == (BTC,)
    assert [t.is_last for t in ticks] == [False] * 6 + [True]


def test_clock_rejects_an_empty_window():
    with pytest.raises(ValueError, match="ninguna vela base"):
        HistoricalClock({BTC: _bars([T0], H)}, trade_start=T0 + H, end=T0 + 3 * H)
    with pytest.raises(ValueError, match="no es anterior"):
        HistoricalClock({BTC: _bars([T0], H)}, trade_start=T0, end=T0)


# ---------------------------------------------------------------------------
# Ventana del vivo y simulador de vivo (D6, D30)
# ---------------------------------------------------------------------------


def test_live_window_uses_closed_bars():
    """D6, D30: una vela de 4 horas no entra hasta que cerro, aunque su etiqueta sea anterior a `now`."""
    durations = {"1h": H, "4h": H4}
    now = T0 + 4 * H + H  # una hora despues de abrir la vela de 4h de las 04:00
    window = live_window({"1h": 3, "4h": 2}, now, durations)
    assert window["4h"] == (T0 + 4 * H - 3 * H4, T0 + 4 * H)  # la de 04:00 (etiqueta < now) no entra
    assert window["1h"] == (now - 4 * H, now)  # la de 04:00 de 1h cerro justo en `now`: entra
    later = live_window({"4h": 2}, T0 + 8 * H, durations)
    assert later["4h"] == (T0 + 8 * H - 3 * H4, T0 + 8 * H)  # al cerrar, entra
    mid = live_window({"1h": 0}, now + 1, durations)
    assert mid["1h"] == (now - H, now)  # 1 ms despues de un cierre: la vela que abrio no entra
    with pytest.raises(ValueError, match="dura"):
        live_window({"1h": 1}, now, {"1h": H4})
    with pytest.raises(KeyError, match="Validos"):
        live_window({"1h": 1}, now, {"4h": H4})


def _incremental(minutes, *, window="all", warmup=None, timeframes=("1h", "4h")):
    data = instrument_data(BTC, minutes, base_tf="1h", timeframes=timeframes)
    feed = IncrementalFeed([data], minutes={BTC: float_minutes(minutes)}, window=window, warmup=warmup)
    return data, feed


def test_incremental_feed_resamples_the_truncated_minutes():
    """
    D6, D30: los frames del simulador de vivo son los de re-resamplear los
    minutos truncados; coinciden con las velas cerradas del historico entero, no
    tienen la vela superior a medio formar y no cambian si cambia el futuro.
    """
    minutes = synthetic_minutes(T0, 2 * 1440, seed=7)
    full = FrameCache(float_minutes(minutes))
    data, feed = _incremental(minutes)
    now = T0 + 13 * H + 30 * BASE_STEP_MS  # 13:30: la vela de 4h de las 12:00 esta a medio formar
    feed.refresh(now)
    frames = feed.frames(BTC)
    for tf in ("1h", "4h"):
        expected = full.get(tf)
        closed = expected[expected.index.as_unit("ms").asi8 + timeframe_ms(tf) <= now]
        pd.testing.assert_frame_equal(frames[tf], closed)
    assert frames["4h"].index[-1] == pd.Timestamp(T0 + 8 * H, unit="ms", tz="UTC")
    assert feed.generation() == 1

    # El futuro no cambia lo que se ve en `now`.
    altered = minutes.copy()
    after = altered.index.as_unit("ms").asi8 >= now
    altered.loc[after, ["high", "close"]] += 7 * SCALE
    _, other = _incremental(altered)
    other.refresh(now)
    for tf in ("1h", "4h"):
        pd.testing.assert_frame_equal(other.frames(BTC)[tf], frames[tf])

    # Con la ventana del warmup, tambien se corta por la izquierda (las warmup + 1 ultimas cerradas).
    _, cut = _incremental(minutes, window="warmup", warmup={BTC: {"1h": 5, "4h": 1}})
    cut.refresh(now)
    assert len(cut.frames(BTC)["1h"]) == 6
    assert len(cut.frames(BTC)["4h"]) == 2
    pd.testing.assert_frame_equal(cut.frames(BTC)["1h"], frames["1h"].iloc[-6:])
    pd.testing.assert_frame_equal(cut.frames(BTC)["4h"], frames["4h"].iloc[-2:])
    cut.refresh(now + H)
    assert cut.generation() == 2


def test_incremental_feed_cuts_an_external_series_by_close():
    gold = external_daily_data(GOLD, T0, [2000 * SCALE + k for k in range(10)])
    feed = IncrementalFeed([gold], minutes={})
    feed.refresh(T0 + 3 * D + H)
    frame = feed.frames(GOLD)["1d"]
    assert frame.index.as_unit("ms").asi8.tolist() == [T0, T0 + D, T0 + 2 * D]


# ---------------------------------------------------------------------------
# Vista acotada (D6)
# ---------------------------------------------------------------------------


def _prepared(labels, flags):
    return PreparedSignals(
        index=np.asarray(labels, dtype=np.int64),
        signals={"long_entry": np.asarray(flags, dtype=bool)},
        values={"rsi": np.arange(len(labels), dtype=np.float64)},
    )


def test_view_refuses_the_future():
    """D6: un instante posterior al ultimo refresh es LookAheadError; el refresh hace ver el cierre de T."""
    minutes = synthetic_minutes(T0, 600, seed=3)
    data = instrument_data(BTC, minutes, base_tf="1h")
    feed = HistoricalFeed([data], base_bar=frozenset())
    with pytest.raises(LookAheadError):
        feed.view(T0 + H)  # sin refresh
    feed.refresh(T0 + 3 * H)
    with pytest.raises(LookAheadError):
        feed.view(T0 + 3 * H + 1)
    view = feed.view(T0 + 3 * H)
    expected = minutes[minutes.index.as_unit("ms").asi8 < T0 + 3 * H]["close"].iloc[-1].item()
    assert view.close(BTC) == from_scaled(expected)
    assert view.last_bar(BTC).label == T0 + 2 * H
    with pytest.raises(FeedError, match="anterior"):
        feed.refresh(T0 + 2 * H)


def test_view_reads_the_last_closed_base_bar_of_each_strategy():
    """
    D6: la señal de una estrategia de 1h en un tick de 15 minutos a mitad de
    hora es la de la hora anterior, nunca la de la vela que todavia no cerro.
    """
    minutes = synthetic_minutes(T0, 600, seed=5)
    hourly = instrument_data(BTC, minutes, base_tf="1h")
    quarter = instrument_data(ETH, synthetic_minutes(T0, 600, seed=6), base_tf="15m")
    feed = HistoricalFeed([hourly, quarter], base_bar=frozenset())
    labels = hourly.bars.labels
    feed.attach("horaria", _prepared(labels, [k % 2 == 0 for k in range(labels.size)]))
    feed.refresh(T0 + 3 * H + 15 * BASE_STEP_MS)
    view = feed.view(T0 + 3 * H + 15 * BASE_STEP_MS)
    assert view.signal("horaria", "long_entry") is True  # la fila de la vela de las 02:00 (par)
    assert view.value("horaria", "rsi") == 2.0  # no la de las 03:00, que no cerro
    assert view.history(BTC, "close", 3) == tuple(from_scaled(v) for v in hourly.bars.close[:3].tolist())
    with pytest.raises(FeedError, match="se pidieron"):
        view.history(BTC, "close", 4)
    with pytest.raises(KeyError, match="Validos"):
        view.history(BTC, "vwap", 1)
    with pytest.raises(KeyError, match="Validos"):
        view.signal("horaria", "short_entry")
    with pytest.raises(FeedError, match="tramo"):
        feed.attach("rara", _prepared(labels + 1, [True] * labels.size))


def test_prepared_signals_are_read_only_and_aligned():
    p = _prepared([T0, T0 + H], [True, False])
    assert not p.index.flags.writeable and not p.signals["long_entry"].flags.writeable
    with pytest.raises(ValueError, match="filas"):
        PreparedSignals(
            index=np.array([T0], dtype=np.int64), signals={"x": np.array([1, 0], bool)}, values={}
        )
    with pytest.raises(TypeError, match="arreglo bool"):
        PreparedSignals(index=np.array([T0], dtype=np.int64), signals={"x": np.array([1.0])}, values={})


def test_historical_feed_is_the_tape_of_the_simulated_venue():
    minutes = synthetic_minutes(T0, 240, seed=1)
    data = instrument_data(BTC, minutes, base_tf="1h")
    gold = external_daily_data(GOLD, T0, [2000 * SCALE] * 3)
    feed = HistoricalFeed([data, gold], base_bar=frozenset({GOLD}))
    assert feed.resolution(BTC) is data.fine
    assert feed.resolution(GOLD) is gold.bars
    assert feed.bars(BTC) is data.bars
    assert feed.funding(BTC) is None
    with pytest.raises(FeedError, match="1 minuto"):
        HistoricalFeed([gold], base_bar=frozenset()).resolution(GOLD)
    with pytest.raises(FeedError, match="sin datos"):
        HistoricalFeed([data], base_bar=frozenset({GOLD}))
    # Lo que prepare le agregue a un frame no queda en el feed.
    seen = feed.frames(BTC)["1h"]
    seen["extra"] = 1.0
    assert "extra" not in feed.frames(BTC)["1h"].columns


# ---------------------------------------------------------------------------
# D5: la vela base es el agregado de sus minutos
# ---------------------------------------------------------------------------


@st.composite
def _minutes_and_tamper(draw):
    n = draw(st.integers(60, 600))
    seed = draw(st.integers(0, 2**31 - 1))
    drop = draw(st.lists(st.integers(0, n - 1), max_size=20))
    field = draw(st.sampled_from(["open", "high", "low", "close", "volume"]))
    return synthetic_minutes(T0, n, seed=seed, drop=drop), field, draw(st.integers(0, 10**6))


@pytest.mark.slow
@settings(max_examples=40, deadline=None, suppress_health_check=[HealthCheck.too_slow])
@given(case=_minutes_and_tamper())
def test_base_bar_is_the_aggregate_of_its_minutes(case):
    """
    D5, D7: `InstrumentData` acepta la vela base que arma el FrameCache (el
    agregado exacto de sus minutos) y rechaza al construirse una vela base a
    la que se le cambio un campo de una vela. Property: el contraejemplo vive
    en huecos y bordes de vela que un caso fijo no cubre.
    """
    minutes, field, pick = case
    cache = frame_cache(minutes)
    fine = ExactBars.from_scaled_frame(cache.exact("1m"), BASE_STEP_MS)
    exact = cache.exact("15m")
    bars = ExactBars.from_scaled_frame(exact, timeframe_ms("15m"))
    good = InstrumentData(BTC, "15m", {}, bars, fine, None, "usdm_perp:BTCUSDT")
    assert good.bars is bars
    if len(exact) == 0:
        return
    tampered = exact.copy()
    row = pick % len(exact)
    tampered.iloc[row, tampered.columns.get_loc(field)] += 1
    with pytest.raises(FeedError, match="agregado"):
        InstrumentData(
            BTC,
            "15m",
            {},
            ExactBars.from_scaled_frame(tampered, timeframe_ms("15m")),
            fine,
            None,
            "usdm_perp:BTCUSDT",
        )


def test_instrument_data_rejects_a_base_bar_without_minutes():
    minutes = synthetic_minutes(T0, 120, seed=2)
    cache = frame_cache(minutes)
    fine = ExactBars.from_scaled_frame(cache.exact("1m"), BASE_STEP_MS)
    bars = ExactBars.from_scaled_frame(cache.exact("1h"), H)
    extra = _bars(np.append(bars.labels, T0 + 5 * H), H)  # una vela base donde no hay minutos
    with pytest.raises(FeedError, match="ninguna vela de 1 minuto"):
        InstrumentData(BTC, "1h", {}, extra, fine, None, "usdm_perp:BTCUSDT")
    with pytest.raises(FeedError, match="dura"):
        InstrumentData(BTC, "4h", {}, bars, fine, None, "usdm_perp:BTCUSDT")


# ---------------------------------------------------------------------------
# Calendario de aportes (D10, D15)
# ---------------------------------------------------------------------------

USDT = AssetBook([AssetSpec("USDT", Decimal("0.00000001"))])


def _sleeves(**specs):
    return {name: SleeveSpec(weight=Decimal(w), wallets=wallets) for name, (w, wallets) in specs.items()}


def test_split_cash_has_one_order():
    """
    D10: primero por sleeve, despues por billetera. El caso 75/25: ningun
    sleeve recibe caja donde no opera (con el reparto a nivel cuenta, 187,50
    ociosos en la billetera de futuros). El primero en orden alfabetico (y la
    primera billetera, spot) recibe el resto.
    """
    sleeves = _sleeves(
        conservador=("0.75", {"spot": Decimal(1)}), agresivo=("0.25", {"usdm_perp": Decimal(1)})
    )
    weights = {n: s.weight for n, s in sleeves.items()}
    parts = split_cash(Decimal("1000"), weights, sleeves, Decimal("0.01"))
    assert parts == (("agresivo", "usdm_perp", Decimal("250.00")), ("conservador", "spot", Decimal("750.00")))

    thirds = _sleeves(
        b=("0.3333", {"usdm_perp": Decimal("0.5"), "spot": Decimal("0.5")}),
        a=("0.3334", {"spot": Decimal(1)}),
        c=("0.3333", {"spot": Decimal(1)}),
    )
    parts = split_cash(Decimal("0.07"), {n: s.weight for n, s in thirds.items()}, thirds, Decimal("0.01"))
    assert [(s, m) for s, m, _ in parts] == [("a", "spot"), ("b", "spot"), ("b", "usdm_perp"), ("c", "spot")]
    with money_context():
        assert sum(a for _, _, a in parts) == Decimal("0.07")
    by = {(s, m): a for s, m, a in parts}
    assert by[("c", "spot")] == Decimal("0.02")  # 0.07 x 0.3333 = 0.023331 -> 0.02
    assert by[("a", "spot")] == Decimal("0.03")  # el primero se lleva el resto
    assert by[("b", "usdm_perp")] == Decimal("0.01") and by[("b", "spot")] == Decimal("0.01")

    with pytest.raises(MoneyError, match="no es multiplo"):
        split_cash(Decimal("1000.005"), weights, sleeves, Decimal("0.01"))
    with pytest.raises(MoneyError, match="suman"):
        split_cash(Decimal("1000"), {"conservador": Decimal("0.5")}, sleeves, Decimal("0.01"))
    with pytest.raises(KeyError, match="Sleeves"):
        split_cash(Decimal("1000"), {"otro": Decimal(1)}, sleeves, Decimal("0.01"))


def test_cash_schedule_lands_on_base_bar_closes():
    """
    D15: el capital inicial en la apertura de la primera vela; un aporte con
    fecha nominal entre dos cierres, o en un hueco, cae en el primer cierre
    posterior, y en el cierre mismo si coincide. Todo `at` de un aporte es un
    tick del reloj: el venue lo emite y el loop lo asienta en el mismo tick.
    """
    first_open = T0
    daily = [T0 + k * D for k in range(70) if k not in (29, 30, 31)]  # sin las velas de 31-ene a 2-feb
    closes = _bars(daily, D).labels + D
    closes.flags.writeable = False
    contributions = ContributionsSpec.model_validate(
        {
            "amount": "100",
            "every": "month",
            "day": 1,
            "at_utc": "12:30",
            "from": "2022-12-01",
            "to": "2023-03-01",
        }
    )
    account = AccountSpec(quote="USDT", initial=Decimal("1000"), contributions=contributions)
    sleeves = _sleeves(default=("1", {"spot": Decimal(1)}))
    schedule = build_cash_schedule(
        account, sleeves, closes, first_open=first_open, end=T0 + 70 * D, assets=USDT
    )
    refs = [m.ref for m in schedule.movements]
    # 2022-12-01 y 2023-01-01 son anteriores a la ventana (abre el 2023-01-02): no entran.
    assert refs == ["schedule:0:spot", "schedule:1:spot", "schedule:2:spot"]
    initial, feb, mar = schedule.movements[0], schedule.movements[1], schedule.movements[2]
    assert (initial.at, initial.nominal_at, initial.amount) == (first_open, first_open, Decimal("1000"))
    feb_nominal = T0 + 30 * D + 12 * H + 30 * BASE_STEP_MS  # 2023-02-01 12:30, dentro del hueco
    assert feb.nominal_at == feb_nominal
    assert feb.at == T0 + 33 * D  # no hay velas del 31-ene al 2-feb: cae en el cierre de la del 3-feb
    mar_nominal = T0 + 58 * D + 12 * H + 30 * BASE_STEP_MS  # 2023-03-01 12:30, entre dos cierres
    assert mar.nominal_at == mar_nominal and mar.at == T0 + 59 * D
    for movement in schedule.movements[1:]:
        assert movement.at in set(closes.tolist())
    assert schedule.by_ref("schedule:2:spot").parts[0].amount == Decimal("100")

    on_close = ContributionsSpec.model_validate(
        {
            "amount": "100",
            "every": "month",
            "day": 2,
            "at_utc": "00:00",
            "from": "2023-02-01",
            "to": "2023-02-28",
        }
    )
    exact = build_cash_schedule(
        account.model_copy(update={"contributions": on_close}),
        sleeves,
        _bars([T0 + k * D for k in range(70)], D).labels + D,
        first_open=first_open,
        end=T0 + 70 * D,
        assets=USDT,
    )
    assert exact.movements[1].at == exact.movements[1].nominal_at == T0 + 31 * D

    with pytest.raises(ValueError, match="no hay cierre"):
        build_cash_schedule(
            account, sleeves, closes[:10], first_open=first_open, end=T0 + 70 * D, assets=USDT
        )


# ---------------------------------------------------------------------------
# Registros
# ---------------------------------------------------------------------------


def test_records_reject_what_is_not_in_their_catalogs():
    assert {"sl", "tp", "signal", "flip", "liq", "end", "unprotected"} <= REASONS
    tag = OrderTag("s", "default", "entry", "capped", None, T0)
    assert tag.reason is None
    with pytest.raises(ValueError, match="Validos"):
        OrderTag("s", "default", "entry", "capped", "stop_loss", T0)
    with pytest.raises(ValueError, match="Validos"):
        OrderTag("s", "default", "entrada", "capped", None, T0)
    with pytest.raises(ValueError, match="Validos"):
        OrderTag("s", "default", "entry", "always", None, T0)
    with pytest.raises(MoneyError):
        NavRow(T0, 1000.0, Decimal(1))  # type: ignore[arg-type]
    with pytest.raises(TypeError, match="par"):
        DecisionRecord(T0, "s", None, "skip", (), None, (("a", 1),))  # type: ignore[arg-type]
    outcome = LoopOutcome((), (), (), (), {"skipped": 1}, None, T0)
    with pytest.raises(TypeError):
        outcome.counters["skipped"] = 2  # type: ignore[index]


# ---------------------------------------------------------------------------
# La transcripcion de proteccion
# ---------------------------------------------------------------------------


def _requests(calls):
    """Pedidos de la transcripcion: ordenes sueltas y listas (las de un reemplazo, con su lista vieja)."""
    orders, lists = [], []
    for call in calls:
        if call.method == "place_order":
            orders.append(call.args[0])
        elif call.method == "replace_order_list":
            lists.append(call.args[2])
        elif call.method != "poll":
            raise AssertionError(f"metodo inesperado en la transcripcion: {call.method}")
    return orders, lists


@pytest.mark.parametrize("name", sorted(PROTECTION_TRANSCRIPT))
def test_protection_transcript_is_well_formed(name):
    """
    Seccion 6 (mitigacion de la integracion tardia): la transcripcion fija
    cumple la interfaz de `venue/base.py`: identificadores deterministicos,
    formas de lista que pasan `validate_order_list`, `seq` en orden, montos
    coherentes con las velas, los costos y la posicion, y el registro de cada
    fill con su `OrderTag`.
    """
    seq = PROTECTION_TRANSCRIPT[name]
    spec = seq.specs.spec(seq.instrument, seq.trade_start)
    cost = seq.costs.model(seq.instrument)
    bars = seq.data.bars
    fine = seq.data.fine
    orders, lists = _requests(seq.calls)

    # Identificadores: cada uno sale de build_client_order_id / build_list_id con su OrderTag.
    def expected_ids(cid):
        tag = seq.tags[cid]
        return {
            build_client_order_id(
                seq.account, tag.strategy_id, seq.instrument, tag.decided_at, tag.intent, leg
            )
            for leg in range(4)
        }

    all_cids = [o.client_order_id for o in orders]
    all_cids += [leg.client_order_id for o in orders if o.attached for leg in o.attached.legs]
    all_cids += [leg.client_order_id for lst in lists for leg in lst.legs]
    assert len(all_cids) == len(set(all_cids)) == len(seq.tags)
    for cid in all_cids:
        assert cid.startswith(CLIENT_ORDER_ID_PREFIX) and len(cid) <= 36
        assert cid in expected_ids(cid)
        assert seq.tags[cid].strategy_id == seq.strategy_id and seq.tags[cid].sleeve == seq.sleeve
    groups = [
        (o.attached.list_id, [leg.client_order_id for leg in o.attached.legs]) for o in orders if o.attached
    ]
    groups += [(lst.list_id, [leg.client_order_id for leg in lst.legs]) for lst in lists]
    for list_id, legs in groups:
        decided = {seq.tags[c].decided_at for c in legs}
        assert len(decided) == 1
        assert list_id.startswith(LIST_ID_PREFIX)
        assert list_id == build_list_id(seq.account, seq.strategy_id, seq.instrument, decided.pop())

    # Polls: el primero trae el capital inicial; seq de 0 en adelante sin saltos; hora no decreciente y no
    # posterior al poll; los acks con la hora del ultimo poll.
    first = seq.calls[0]
    assert first.method == "poll" and first.args == (seq.trade_start,)
    initial = seq.cash.movements[0]
    assert first.response == [
        VenueCashMovement(
            0, "deposit", initial.market, initial.asset, initial.amount, initial.ref, initial.at
        )
    ]
    events, last_poll = [], None
    for call in seq.calls:
        if call.method == "poll":
            (now,) = call.args
            assert last_poll is None or now > last_poll
            for event in call.response:
                assert event.at <= now
            events += call.response
            last_poll = now
            continue
        ack = call.response
        acks = ack.new.legs if isinstance(ack, ReplaceAck) else [ack]
        assert ack.at == last_poll and all(a.at == last_poll for a in acks)
        if isinstance(ack, ReplaceAck):
            assert ack.outcome is ReplaceOutcome.REPLACED and ack.reason is None
            assert ack.old_list_id == call.args[1]
            assert ack.new == OrderListAck(
                call.args[2].list_id,
                tuple(
                    OrderAck(leg.client_order_id, OrderStatus.NEW, None, last_poll)
                    for leg in call.args[2].legs
                ),
            )
        else:
            assert ack == OrderAck(call.args[0].client_order_id, OrderStatus.NEW, None, last_poll)
    assert [e.seq for e in events] == list(range(len(events)))
    assert [e.at for e in events] == sorted(e.at for e in events)

    # Cada lista nueva pasa validate_order_list contra el cierre de la vela de su decision; la adjunta,
    # armada con attached_level contra el precio del fill de su entrada, tambien.
    def close_at(t):
        return from_scaled(bars.close[np.searchsorted(bars.labels, t - bars.duration_ms)].item())

    for call in seq.calls:
        if call.method == "replace_order_list":
            validate_order_list(call.args[2], close_at(call.response.at), spec)
    fills = [e for e in events if isinstance(e, VenueFill)]
    for order in orders:
        if order.attached is None:
            continue
        (entry_fill,) = [f for f in fills if f.client_order_id == order.client_order_id]
        legs = []
        for leg in order.attached.legs:
            level = attached_level(entry_fill.price, leg, order.side_sign, spec)
            if leg.type is OrderType.STOP_MARKET:
                assert not would_trigger_immediately(order.side_sign, level, entry_fill.price)
            price, trigger = (level, None) if leg.type is OrderType.LIMIT else (None, level)
            legs.append(
                OrderRequest(
                    leg.client_order_id,
                    seq.instrument,
                    -order.side_sign,
                    leg.type,
                    None,
                    None,
                    True,
                    price,
                    trigger,
                    leg.trail_distance,
                    TimeInForce.GTC,
                    True,
                    leg.post_only,
                    None,
                )
            )
        validate_order_list(
            OrderList(order.attached.list_id, seq.instrument, tuple(legs), order.attached.linked_entries),
            entry_fill.price,
            spec,
        )

    # Fills: precio en la vela, comision de los costos, liquidez del tipo de orden, montos de la posicion.
    by_cid = {o.client_order_id: o for o in orders}
    by_cid |= {leg.client_order_id: leg for lst in lists for leg in lst.legs}
    qty = notional = Decimal(0)
    with money_context():
        for fill in fills:
            request = by_cid[fill.client_order_id]
            assert fill.trade_id == f"trade-{fill.seq}"
            assert fill.side_sign == request.side_sign and fill.order_filled
            assert fill.order_qty == request.qty
            assert fill.quote_qty == fill.qty * fill.price
            liquidity = "maker" if request.type is OrderType.LIMIT else "taker"
            assert fill.liquidity == liquidity
            assert (fill.commission_asset, fill.commission) == commission(
                cost, liquidity, fill.quote_qty, fill.qty, fill.side_sign, spec, seq.specs.assets
            )
            if request.type is OrderType.MARKET:  # en la apertura de la vela base que abre en `at`
                k = np.searchsorted(bars.labels, fill.at)
                assert fill.price == from_scaled(bars.open[k].item())
            else:  # dentro del minuto que cierra en `at`
                k = np.searchsorted(fine.labels, fill.at - BASE_STEP_MS)
                assert from_scaled(fine.low[k].item()) <= fill.price <= from_scaled(fine.high[k].item())
            if fill.side_sign == 1:  # abre o aumenta un largo
                assert (fill.realized_pnl, fill.margin_delta) == (0, fill.quote_qty / seq.leverage)
                qty += fill.qty
                notional += fill.quote_qty
            else:  # cierra el largo entero (close_position)
                assert request.close_position and fill.qty == qty
                assert fill.realized_pnl == fill.quote_qty - notional
                assert fill.margin_delta == -notional / seq.leverage
                qty = notional = Decimal(0)
    assert qty == 0  # cada secuencia termina plana

    # Al quedar plana: la otra pata de la lista sale CANCELED sin motivo, con su list_id; despues, los
    # escalones pendientes, CANCELED con POSITION_GONE (D29).
    last_fill = fills[-1]
    after = [e for e in events if e.seq > last_fill.seq]
    assert all(isinstance(e, VenueOrderUpdate) and e.at == last_fill.at for e in after)
    closing_list = next(
        lst for lst in lists if last_fill.client_order_id in {g.client_order_id for g in lst.legs}
    )
    others = [g.client_order_id for g in closing_list.legs if g.client_order_id != last_fill.client_order_id]
    assert [(e.client_order_id, e.list_id, e.status, e.reason) for e in after] == [
        *[(c, closing_list.list_id, OrderStatus.CANCELED, None) for c in others],
        *[(c, None, OrderStatus.CANCELED, RejectReason.POSITION_GONE) for c in closing_list.linked_entries],
    ]

    # Registro: una nota por fill, con el OrderTag de su orden; el que cierra lleva su motivo.
    assert [(n.trade_id, n.client_order_id, n.tag) for n in seq.fill_notes] == [
        (f.trade_id, f.client_order_id, seq.tags[f.client_order_id]) for f in fills
    ]
    assert seq.tags[last_fill.client_order_id].reason in REASONS


# ---------------------------------------------------------------------------
# FaultyVenue
# ---------------------------------------------------------------------------


class _StubVenue(Venue):
    """Un venue minimo que devuelve eventos guionados; lo justo para probar el envoltorio."""

    def __init__(self, script):
        self.script = dict(script)
        self.placed, self.canceled, self.canceled_lists, self.replaced = [], [], [], []

    def place_order(self, request):
        self.placed.append(request)
        return OrderAck(request.client_order_id, OrderStatus.NEW, None, 0)

    def cancel_order(self, instrument, client_order_id):
        self.canceled.append(client_order_id)
        return OrderAck(client_order_id, OrderStatus.CANCELED, None, 0)

    def cancel_order_list(self, instrument, list_id):
        self.canceled_lists.append(list_id)
        return OrderListAck(list_id, ())

    def replace_order_list(self, instrument, list_id, new):
        self.replaced.append(list_id)
        return ReplaceAck(list_id, ReplaceOutcome.REPLACED, OrderListAck(new.list_id, ()), None, 0)

    def poll(self, now):
        return self.script.pop(now, [])

    def get_order(self, instrument, client_order_id):
        raise NotImplementedError

    def open_orders(self, instrument=None):
        return []

    def positions(self):
        return []

    def balances(self):
        return []

    def my_trades(self, since):
        return []

    def place_order_list(self, order_list):
        raise NotImplementedError

    def set_leverage(self, instrument, leverage):
        raise NotImplementedError

    @property
    def specs(self):
        raise NotImplementedError


def test_faulty_venue_fakes_the_three_failures():
    """D33, punto 5: reemplazo con la vieja intacta, con la vieja perdida, y proteccion adjunta rechazada."""
    ladder = PROTECTION_TRANSCRIPT["ladder"]
    entry_call = next(c for c in ladder.calls if c.method == "place_order" and c.args[0].attached)
    entry = entry_call.args[0]
    attached: AttachedProtection = entry.attached
    fill = next(
        c for c in ladder.calls if c.method == "poll" and c.response and isinstance(c.response[0], VenueFill)
    )
    t1, t2 = entry_call.response.at, fill.args[0]
    inner = _StubVenue({t1: [], t2: list(fill.response)})
    venue = FaultyVenue(
        inner,
        attached_rejections={entry.client_order_id: RejectReason.INSUFFICIENT_MARGIN},
        replace_faults={
            "vieja": (ReplaceOutcome.REJECTED_OLD_INTACT, RejectReason.INVALID_ORDER_LIST),
            "perdida": (ReplaceOutcome.REJECTED_OLD_LOST, RejectReason.INVALID_ORDER_LIST),
        },
    )
    venue.poll(t1)
    venue.place_order(entry)
    assert inner.placed[0].attached is None  # la entrada va sin su proteccion
    events = venue.poll(t2)
    assert [e.seq for e in events] == list(range(len(events)))
    rejected = [(e.client_order_id, e.status, e.reason) for e in events if isinstance(e, VenueOrderUpdate)]
    assert rejected == [
        *[
            (leg.client_order_id, OrderStatus.REJECTED, RejectReason.INSUFFICIENT_MARGIN)
            for leg in attached.legs
        ],
        *[(c, OrderStatus.CANCELED, RejectReason.POSITION_GONE) for c in attached.linked_entries],
    ]
    assert inner.canceled == list(attached.linked_entries)
    # Los eventos fingidos van despues del fill de la entrada y antes del fill siguiente.
    kinds = [type(e).__name__ for e in events]
    assert kinds == [
        "VenueFill",
        "VenueOrderUpdate",
        "VenueOrderUpdate",
        "VenueOrderUpdate",
        "VenueOrderUpdate",
        "VenueFill",
    ]

    new = next(c for c in ladder.calls if c.method == "replace_order_list").args[2]
    intact = venue.replace_order_list(ladder.instrument, "vieja", new)
    assert (intact.outcome, intact.new, intact.at) == (ReplaceOutcome.REJECTED_OLD_INTACT, None, t2)
    assert inner.canceled_lists == [] and inner.replaced == []
    lost = venue.replace_order_list(ladder.instrument, "perdida", new)
    assert lost.outcome is ReplaceOutcome.REJECTED_OLD_LOST and inner.canceled_lists == ["perdida"]
    # Cada falla ocurre una vez: el segundo reemplazo de la misma lista pasa derecho.
    assert venue.replace_order_list(ladder.instrument, "vieja", new).outcome is ReplaceOutcome.REPLACED


# ---------------------------------------------------------------------------
# RunSpec minimo
# ---------------------------------------------------------------------------


def test_minimal_run_spec_loads():
    run = minimal_run_spec()
    assert [s.strategy_id for s in run.strategies] == ["minima"]
    assert run.venue.resolution.default == "one_minute"
    assert minimal_run_spec(run_id="otro").run_id == "otro"
