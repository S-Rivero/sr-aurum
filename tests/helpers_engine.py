"""
Helpers del motor para los tests (FASE_2_DISENO.md, seccion 6; D6, D30, D33, 7.3).

Lo que comparten los frentes del venue simulado, de la decision y de los
resultados, escrito antes de la tanda 3 (paso 13):

- **Velas sinteticas de 1 minuto y su vela base**, en enteros escalados como
  el store (1e-8), armadas por el `FrameCache` real: la vela base es el
  agregado exacto de sus minutos (D5) por construccion.
- **`IncrementalFeed`**, el simulador de vivo de D6: en cada `refresh` arma los
  frames que veria el vivo re-resampleando la vela de 1 minuto truncada con
  `FrameCache` y `resample()` reales. `window="all"` trunca solo por la
  derecha; `window="warmup"` trunca tambien por la izquierda con
  `engine.feed.live_window` (D30). Una serie externa diaria, sin vela de 1
  minuto, se recorta por cierre.
- **`FaultyVenue`**, el envoltorio que finge las fallas de D33: el reemplazo
  de una lista que falla con la vieja intacta o con la vieja perdida, y el
  rechazo de la proteccion adjunta de una entrada.
- **`PROTECTION_TRANSCRIPT`**: dos secuencias fijas, con numeros, de lo que el
  motor manda y lo que el venue responde (seccion 6, "La transcripcion de
  proteccion"). El frente del venue la tiene que emitir y el de decision la
  tiene que consumir.
- **`minimal_run_spec`**: un `RunSpec` minimo que carga.

Ningun helper lee `data/` ni la red.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from decimal import Decimal
from types import MappingProxyType
from typing import Final, Literal

import numpy as np
import pandas as pd

from sr_aurum.config.run import AccountSpec, RunSpec, SleeveSpec
from sr_aurum.data.candles import SCALE
from sr_aurum.data.resample import FrameCache
from sr_aurum.data.timeframes import BASE_STEP_MS, timeframe_ms
from sr_aurum.domain.money import Amount, Rule, from_text, to_scaled
from sr_aurum.domain.series import CashSchedule, ExactBars, FundingSeries
from sr_aurum.domain.types import Instant, InstrumentId
from sr_aurum.engine.cash import build_cash_schedule
from sr_aurum.engine.feed import (
    FeedError,
    HistoricalFeed,
    InstrumentData,
    LookAheadError,
    MarketFeed,
    MarketView,
    PreparedSignals,
    live_window,
    signal_bar_ms,
)
from sr_aurum.engine.records import FillNote, OrderTag
from sr_aurum.venue.base import (
    AttachedLeg,
    AttachedProtection,
    LeverageAck,
    OrderAck,
    OrderList,
    OrderListAck,
    OrderRequest,
    OrderState,
    OrderStatus,
    OrderType,
    ReplaceAck,
    ReplaceOutcome,
    TimeInForce,
    Venue,
    VenueBalance,
    VenueCashMovement,
    VenueEvent,
    VenueFill,
    VenueOrderUpdate,
    VenuePosition,
    build_client_order_id,
    build_list_id,
)
from sr_aurum.venue.cost import CostBook, CostModel
from sr_aurum.venue.instruments import RejectReason, SpecBook, neutral_spec_book

EXACT_COLUMNS: Final = ("open", "high", "low", "close", "volume")

# ---------------------------------------------------------------------------
# Velas sinteticas
# ---------------------------------------------------------------------------


def _index(labels_ms: np.ndarray) -> pd.DatetimeIndex:
    return pd.DatetimeIndex(pd.to_datetime(labels_ms, unit="ms", utc=True), name="ts")


def minutes_from_ints(labels_ms: Sequence[int] | np.ndarray, ohlcv: np.ndarray) -> pd.DataFrame:
    """OHLCV entero de 1 minuto (1e-8, columnas `EXACT_COLUMNS`) con indice UTC etiquetado por apertura."""
    labels = np.asarray(labels_ms, dtype=np.int64)
    values = np.asarray(ohlcv, dtype=np.int64).reshape(labels.size, len(EXACT_COLUMNS))
    return pd.DataFrame(
        {name: np.ascontiguousarray(values[:, j]) for j, name in enumerate(EXACT_COLUMNS)},
        index=_index(labels),
    )


def synthetic_minutes(
    start_ms: int, n: int, *, seed: int = 0, price: int = 100 * SCALE, drop: Sequence[int] = ()
) -> pd.DataFrame:
    """
    `n` velas enteras de 1 minuto desde `start_ms` (alineado a 1 minuto), un
    paseo al azar reproducible alrededor de `price`, coherentes (low <= open,
    close <= high) y con volumen positivo. `drop`: posiciones que se sacan
    (huecos).
    """
    if start_ms % BASE_STEP_MS:
        raise ValueError("start_ms tiene que estar en la grilla de 1 minuto")
    rng = np.random.default_rng(seed)
    steps = rng.integers(-price // 500, price // 500 + 1, size=n)
    close = price + np.cumsum(steps)
    open_ = np.concatenate(([price], close[:-1]))
    wick_up = rng.integers(0, price // 1000 + 1, size=n)
    wick_down = rng.integers(0, price // 1000 + 1, size=n)
    high = np.maximum(open_, close) + wick_up
    low = np.minimum(open_, close) - wick_down
    volume = rng.integers(1, 10 * SCALE, size=n)
    labels = start_ms + BASE_STEP_MS * np.arange(n, dtype=np.int64)
    frame = minutes_from_ints(labels, np.stack([open_, high, low, close, volume], axis=1))
    keep = np.ones(n, dtype=bool)
    keep[[d for d in drop if 0 <= d < n]] = False
    return frame[keep]


def float_minutes(exact: pd.DataFrame) -> pd.DataFrame:
    """El frame `float` de indicadores desde el entero, como lo arma el store (division por SCALE)."""
    return pd.DataFrame({c: exact[c].to_numpy() / SCALE for c in EXACT_COLUMNS}, index=exact.index)


def frame_cache(exact_minutes: pd.DataFrame) -> FrameCache:
    """El `FrameCache` real sobre minutos sinteticos: frames `float` y OHLCV entero del mismo arreglo."""
    return FrameCache(float_minutes(exact_minutes), exact_base=exact_minutes[list(EXACT_COLUMNS)])


def instrument_data(
    instrument: InstrumentId,
    exact_minutes: pd.DataFrame,
    *,
    base_tf: str,
    timeframes: Sequence[str] = (),
    funding: FundingSeries | None = None,
    price_source: str | None = None,
) -> InstrumentData:
    """
    `InstrumentData` de un instrumento con vela de 1 minuto: los frames de
    `timeframes` (y el base), la vela base exacta y la de 1 minuto, todo del
    mismo `FrameCache`.
    """
    cache = frame_cache(exact_minutes)
    tfs = list(dict.fromkeys([base_tf, *timeframes]))
    return InstrumentData(
        instrument=instrument,
        base_tf=base_tf,
        frames=cache.frames(tfs),
        bars=ExactBars.from_scaled_frame(cache.exact(base_tf), timeframe_ms(base_tf)),
        fine=ExactBars.from_scaled_frame(cache.exact("1m"), BASE_STEP_MS),
        funding=funding,
        price_source=price_source or f"{instrument.market}:{instrument.symbol}",
    )


def external_daily_data(
    instrument: InstrumentId, first_label_ms: int, closes: Sequence[int], *, skip: Sequence[int] = ()
) -> InstrumentData:
    """Una serie externa diaria (sin vela de 1 minuto ni volumen), como el oro de Stooq: OHLC = cierre."""
    day = timeframe_ms("1d")
    rows = [(first_label_ms + k * day, c) for k, c in enumerate(closes) if k not in set(skip)]
    labels = np.array([r[0] for r in rows], dtype=np.int64)
    price = np.array([r[1] for r in rows], dtype=np.int64)
    exact = pd.DataFrame({"open": price, "high": price, "low": price, "close": price}, index=_index(labels))
    frame = pd.DataFrame({c: exact[c].to_numpy() / SCALE for c in exact.columns}, index=exact.index)
    return InstrumentData(
        instrument=instrument,
        base_tf="1d",
        frames={"1d": frame},
        bars=ExactBars.from_scaled_frame(exact, day),
        fine=None,
        funding=None,
        price_source=f"stooq:{instrument.symbol}",
    )


# ---------------------------------------------------------------------------
# El simulador de vivo (D6, D30)
# ---------------------------------------------------------------------------

_NO_LEFT_EDGE: Final = -(2**62)


class IncrementalFeed(MarketFeed):
    """
    Simulador de vivo: en cada `refresh(now)` arma, por instrumento y
    timeframe, los frames que el vivo tendria en `now` y sube la generacion
    (el loop vuelve a llamar a `prepare`). Las señales anteriores se descartan:
    hasta que el loop entrega las nuevas, la vista no tiene que leer.

    - Con vela de 1 minuto: re-resamplea los minutos con etiqueta en la
      ventana de `live_window` (`[desde, hasta)` por timeframe) con el
      `FrameCache` real. `window="all"` no corta por la izquierda.
    - Serie externa diaria: las filas que cerraron a mas tardar en `now` (y,
      con `window="warmup"`, con etiqueta desde el limite izquierdo).

    `warmup`, solo con `window="warmup"`: por instrumento, las velas de
    arranque por timeframe (el plan de carga, `Strategy.warmup`).
    Tambien cumple `MarketTape`, delegando en un `HistoricalFeed` con los
    mismos datos: el venue resuelve igual con los dos feeds.
    """

    def __init__(
        self,
        data: Sequence[InstrumentData],
        *,
        minutes: Mapping[InstrumentId, pd.DataFrame],
        base_bar: frozenset[InstrumentId] = frozenset(),
        window: Literal["all", "warmup"] = "all",
        warmup: Mapping[InstrumentId, Mapping[str, int]] | None = None,
    ) -> None:
        if window not in ("all", "warmup"):
            raise ValueError(f"window desconocida: {window!r}. Validas: ['all', 'warmup']")
        if (window == "warmup") != (warmup is not None):
            raise ValueError("warmup va si y solo si window='warmup'")
        self._tape = HistoricalFeed(data, base_bar=base_bar)
        self._data = {d.instrument: d for d in data}
        unknown = set(minutes) - set(self._data)
        if unknown:
            raise KeyError(f"minutos de instrumentos sin datos: {sorted(map(str, unknown))}")
        for instrument, item in self._data.items():
            if item.fine is not None and instrument not in minutes:
                raise KeyError(f"{instrument} tiene vela de 1 minuto: falta su frame float de minutos")
        self._minutes = dict(minutes)
        self._window = window
        self._warmup = dict(warmup) if warmup is not None else None
        self._bars = MappingProxyType({i: d.bars for i, d in self._data.items()})
        self._frames: dict[InstrumentId, dict[str, pd.DataFrame]] = {}
        self._signals: dict[str, tuple[PreparedSignals, int]] = {}
        self._generation = 0
        self._now: Instant | None = None

    def _bounds(self, instrument: InstrumentId, now: Instant) -> Mapping[str, tuple[int, int]]:
        tfs = list(self._data[instrument].frames)
        durations = {tf: timeframe_ms(tf) for tf in tfs}
        if self._warmup is None:
            right = live_window(dict.fromkeys(tfs, 0), now, durations)
            return {tf: (_NO_LEFT_EDGE, until) for tf, (_, until) in right.items()}
        plan = self._warmup[instrument]
        missing = [tf for tf in tfs if tf not in plan]
        if missing:
            raise KeyError(f"{instrument}: sin warmup para {missing}; plan: {dict(plan)}")
        return live_window({tf: plan[tf] for tf in tfs}, now, durations)

    def _frames_at(self, instrument: InstrumentId, now: Instant) -> dict[str, pd.DataFrame]:
        out = {}
        bounds = self._bounds(instrument, now)
        item = self._data[instrument]
        for tf, (since, until) in bounds.items():
            if item.fine is not None:
                minutes = self._minutes[instrument]
                ms = minutes.index.as_unit("ms").asi8
                cut = minutes[(ms >= since) & (ms < until)]
                out[tf] = FrameCache(cut).get(tf)
            else:
                frame = item.frames[tf]
                ms = frame.index.as_unit("ms").asi8
                out[tf] = frame[(ms >= since) & (ms + timeframe_ms(tf) <= now)].copy(deep=False)
        return out

    def refresh(self, now: Instant) -> None:
        if self._now is not None and now < self._now:
            raise FeedError(f"IncrementalFeed.refresh: {now} es anterior al ultimo refresh {self._now}")
        self._now = now
        self._frames = {i: self._frames_at(i, now) for i in self._data}
        self._signals = {}
        self._generation += 1

    def frames(self, instrument: InstrumentId) -> Mapping[str, pd.DataFrame]:
        if instrument not in self._frames:
            raise KeyError(f"{instrument}: sin frames (falta refresh, o instrumento desconocido)")
        return MappingProxyType({tf: df.copy(deep=False) for tf, df in self._frames[instrument].items()})

    def attach(self, strategy_id: str, prepared: PreparedSignals) -> None:
        self._signals[strategy_id] = (prepared, signal_bar_ms(prepared, self._bars))

    def view(self, now: Instant) -> MarketView:
        if self._now is None or now > self._now:
            raise LookAheadError(f"view({now}) posterior al ultimo refresh ({self._now})")
        return MarketView(now, self._bars, MappingProxyType(dict(self._signals)))

    def generation(self) -> int:
        return self._generation

    # MarketTape
    def bars(self, instrument: InstrumentId) -> ExactBars:
        return self._tape.bars(instrument)

    def resolution(self, instrument: InstrumentId) -> ExactBars:
        return self._tape.resolution(instrument)

    def funding(self, instrument: InstrumentId) -> FundingSeries | None:
        return self._tape.funding(instrument)


# ---------------------------------------------------------------------------
# El venue que finge fallas (D33)
# ---------------------------------------------------------------------------


class FaultyVenue(Venue):
    """
    Envoltorio de un `Venue` que finge las fallas de Binance que el venue
    simulado no simula (D33, punto 5). Cada falla se arma por identificador y
    ocurre una vez:

    - `replace_faults[list_id] = (outcome, motivo)`: el reemplazo de esa lista
      falla. `REJECTED_OLD_INTACT`: no toca nada y la vieja sigue en reposo.
      `REJECTED_OLD_LOST`: cancela la vieja en el venue de adentro y la nueva
      no entra (la posicion queda sin proteccion).
    - `attached_rejections[client_order_id de la entrada] = motivo`: la
      entrada va sin su proteccion adjunta; cuando llena, el envoltorio
      informa cada pata como `VenueOrderUpdate` `REJECTED` con ese motivo y
      cancela sus `linked_entries` (`CANCELED`, `POSITION_GONE`), como manda
      D29. Si la entrada termina sin llenar nada, cancela igual sus
      `linked_entries`.

    Renumera `seq` en orden de emision: los eventos fingidos van despues del
    evento que los provoca, en el mismo `poll`. Los acks llevan la hora del
    ultimo `poll`. Limite: un escalon que el venue de adentro llene en el
    mismo `poll` que la entrada, antes de que el envoltorio lo cancele, sale
    como un fill mas.
    """

    def __init__(
        self,
        inner: Venue,
        *,
        replace_faults: Mapping[str, tuple[ReplaceOutcome, RejectReason]] | None = None,
        attached_rejections: Mapping[str, RejectReason] | None = None,
    ) -> None:
        self._inner = inner
        self._replace_faults = dict(replace_faults or {})
        for outcome, _ in self._replace_faults.values():
            if outcome is ReplaceOutcome.REPLACED:
                raise ValueError("FaultyVenue: REPLACED no es una falla")
        self._attached_rejections = dict(attached_rejections or {})
        self._pending: dict[str, tuple[InstrumentId, AttachedProtection, RejectReason]] = {}
        self._seq = 0
        self._now: Instant | None = None

    def _at(self) -> Instant:
        if self._now is None:
            raise RuntimeError("FaultyVenue: sin poll previo, un ack no tiene hora")
        return self._now

    def _stamp(self, event: VenueEvent) -> VenueEvent:
        stamped = replace(event, seq=self._seq)
        self._seq += 1
        return stamped

    def _update(self, cid: str, list_id: str | None, status: OrderStatus, reason: RejectReason, at: int):
        return self._stamp(
            VenueOrderUpdate(seq=0, client_order_id=cid, list_id=list_id, status=status, reason=reason, at=at)
        )

    def _cancel_linked(self, instrument: InstrumentId, linked: tuple[str, ...], at: Instant) -> list:
        out = []
        for cid in linked:
            self._inner.cancel_order(instrument, cid)
            out.append(self._update(cid, None, OrderStatus.CANCELED, RejectReason.POSITION_GONE, at))
        return out

    def place_order(self, request: OrderRequest) -> OrderAck:
        reason = self._attached_rejections.pop(request.client_order_id, None)
        if reason is not None:
            if request.attached is None:
                raise ValueError(f"FaultyVenue: {request.client_order_id} no lleva proteccion adjunta")
            self._pending[request.client_order_id] = (request.instrument, request.attached, reason)
            request = replace(request, attached=None)
        return self._inner.place_order(request)

    def poll(self, now: Instant) -> list[VenueEvent]:
        self._now = now
        out: list[VenueEvent] = []
        for event in self._inner.poll(now):
            out.append(self._stamp(event))
            cid = getattr(event, "client_order_id", None)
            if cid not in self._pending:
                continue
            instrument, attached, reason = self._pending[cid]
            if type(event) is VenueFill:
                del self._pending[cid]
                for leg in attached.legs:
                    out.append(
                        self._update(
                            leg.client_order_id, attached.list_id, OrderStatus.REJECTED, reason, event.at
                        )
                    )
                out += self._cancel_linked(instrument, attached.linked_entries, event.at)
            elif type(event) is VenueOrderUpdate and event.status in (
                OrderStatus.CANCELED,
                OrderStatus.EXPIRED,
                OrderStatus.REJECTED,
            ):
                del self._pending[cid]
                out += self._cancel_linked(instrument, attached.linked_entries, event.at)
        return out

    def replace_order_list(self, instrument: InstrumentId, list_id: str, new: OrderList) -> ReplaceAck:
        fault = self._replace_faults.pop(list_id, None)
        if fault is None:
            return self._inner.replace_order_list(instrument, list_id, new)
        outcome, reason = fault
        if outcome is ReplaceOutcome.REJECTED_OLD_LOST:
            self._inner.cancel_order_list(instrument, list_id)
        return ReplaceAck(old_list_id=list_id, outcome=outcome, new=None, reason=reason, at=self._at())

    # Lo demas pasa derecho.
    def cancel_order(self, instrument: InstrumentId, client_order_id: str) -> OrderAck:
        return self._inner.cancel_order(instrument, client_order_id)

    def get_order(self, instrument: InstrumentId, client_order_id: str) -> OrderState:
        return self._inner.get_order(instrument, client_order_id)

    def open_orders(self, instrument: InstrumentId | None = None) -> list[OrderState]:
        return self._inner.open_orders(instrument)

    def positions(self) -> list[VenuePosition]:
        return self._inner.positions()

    def balances(self) -> list[VenueBalance]:
        return self._inner.balances()

    def my_trades(self, since: Instant) -> list[VenueFill]:
        return self._inner.my_trades(since)

    def place_order_list(self, order_list: OrderList) -> OrderListAck:
        return self._inner.place_order_list(order_list)

    def cancel_order_list(self, instrument: InstrumentId, list_id: str) -> OrderListAck:
        return self._inner.cancel_order_list(instrument, list_id)

    def set_leverage(self, instrument: InstrumentId, leverage: int) -> LeverageAck:
        return self._inner.set_leverage(instrument, leverage)

    @property
    def specs(self) -> SpecBook:
        return self._inner.specs


# ---------------------------------------------------------------------------
# La transcripcion de proteccion (seccion 6; D29, D33, D37)
# ---------------------------------------------------------------------------
#
# Convenciones que la transcripcion fija (las dos mitades tienen que encajar):
#
# - El primer `poll` es en la apertura de la primera vela de la ventana y trae el capital inicial
#   (`VenueCashMovement`, ref `schedule:0:<billetera>`, D15). `seq` empieza en 0 y crece de a 1.
# - Los acks llevan la hora del ultimo `poll` (el instante de la decision que los mando).
# - `trade_id` es `trade-<seq>` del fill.
# - Un fill de mercado lleva la hora de la apertura en la que lleno; uno en reposo, el cierre de su
#   minuto (D7, D4.2).
# - Una proteccion adjunta que queda en reposo al llenar la entrada no emite evento (solo su rechazo,
#   D33). Un reemplazo hecho se informa solo con su `ReplaceAck`: la lista vieja que el motor pidio
#   sacar no sale como `VenueOrderUpdate`.
# - Al llenar una pata, la otra pata de su lista sale como `VenueOrderUpdate` `CANCELED` sin motivo,
#   con su `list_id`; despues, cada `linked_entries` pendiente, `CANCELED` con `POSITION_GONE` y sin
#   `list_id` (D29, regla 3 de D7), en el orden de la lista.
# - Montos: USD-M a 1x, specs neutrales, maker 0.0002, taker 0.0005, sin slippage, sin funding
#   (`no_funding`), sin tope de participacion, fill optimista. Un limite que llena dentro de su minuto
#   es maker; mercado y stop, taker. `margin_delta` = `quote_qty / L` al abrir o aumentar y menos el
#   margen de lo que cierra al reducir.

TRANSCRIPT_ACCOUNT: Final = "transcripcion"
TRANSCRIPT_SLEEVE: Final = "default"
TRANSCRIPT_INSTRUMENT: Final = InstrumentId("usdm_perp", "BTCUSDT")
TRANSCRIPT_BASE_TF: Final = "5m"
TRANSCRIPT_T0: Final = 1_699_999_800_000  # 2023-11-14 22:10 UTC, en la grilla de 5 minutos
TRANSCRIPT_LEVERAGE: Final = 1
_BASE_MS: Final = timeframe_ms(TRANSCRIPT_BASE_TF)


def transcript_cost_book() -> CostBook:
    model = CostModel(
        maker=Decimal("0.0002"), taker=Decimal("0.0005"), fee_asset="quote", slippage_bps=Decimal(0)
    )
    return CostBook(
        name="transcripcion",
        as_of="2023-11-14",
        source="tests/helpers_engine.py",
        declarations=["costos fijos de la transcripcion de proteccion"],
        markets={"spot": model, "usdm_perp": model},
        overrides={},
    )


def transcript_spec_book() -> SpecBook:
    return neutral_spec_book([(TRANSCRIPT_INSTRUMENT, "BTC", "USDT", "crypto")])


@dataclass(frozen=True)
class VenueCall:
    """Una llamada a la interfaz del venue y lo que respondio: un ack, o la lista de eventos de `poll`."""

    method: str  # "poll", "place_order", "place_order_list", "replace_order_list", "cancel_order"...
    args: tuple[object, ...]
    response: object


@dataclass(frozen=True)
class TranscriptSequence:
    name: str
    account: str
    strategy_id: str
    sleeve: str
    instrument: InstrumentId
    leverage: int
    minutes: pd.DataFrame  # OHLCV entero de 1 minuto
    data: InstrumentData  # vela base de 5 minutos y la de 1 minuto, del mismo FrameCache
    specs: SpecBook
    costs: CostBook
    cash: CashSchedule
    trade_start: Instant
    end: Instant
    calls: tuple[VenueCall, ...]
    tags: Mapping[str, OrderTag]  # lo que el motor guarda de cada client_order_id
    fill_notes: tuple[FillNote, ...]  # lo que el OrderManager anota de cada fill


def _p(text: str) -> int:
    """Precio de la transcripcion en enteros de 1e-8, desde texto decimal."""
    return to_scaled(from_text(text))


def _minutes(rows: Sequence[tuple[str, str, str, str]]) -> pd.DataFrame:
    labels = TRANSCRIPT_T0 + BASE_STEP_MS * np.arange(len(rows), dtype=np.int64)
    ints = np.array([[_p(o), _p(h), _p(lo), _p(c), SCALE] for o, h, lo, c in rows], dtype=np.int64)
    return minutes_from_ints(labels, ints)


# La vela 0 es la misma en las dos secuencias: cierra en 100.0, el precio de referencia de la decision.
_BAR_0: Final = (
    ("100.0", "100.2", "99.8", "100.1"),
    ("100.1", "100.3", "99.9", "100.0"),
    ("100.0", "100.1", "99.7", "99.9"),
    ("99.9", "100.2", "99.8", "100.1"),
    ("100.1", "100.2", "99.9", "100.0"),
)


def _sequence_frame(rows: Sequence[tuple[str, str, str, str]]):
    minutes = _minutes(rows)
    data = instrument_data(TRANSCRIPT_INSTRUMENT, minutes, base_tf=TRANSCRIPT_BASE_TF)
    specs = transcript_spec_book()
    end = TRANSCRIPT_T0 + _BASE_MS * len(data.bars)
    account = AccountSpec(quote="USDT", initial=Decimal("10000"))
    sleeves = {TRANSCRIPT_SLEEVE: SleeveSpec(weight=Decimal(1), wallets={"usdm_perp": Decimal(1)})}
    closes = data.bars.labels + _BASE_MS
    closes.flags.writeable = False
    cash = build_cash_schedule(
        account, sleeves, closes, first_open=TRANSCRIPT_T0, end=end, assets=specs.assets
    )
    return minutes, data, specs, cash, end


def _ids(strategy_id: str):
    inst = TRANSCRIPT_INSTRUMENT

    def cid(decided_at: int, intent: str, leg: int = 0) -> str:
        return build_client_order_id(TRANSCRIPT_ACCOUNT, strategy_id, inst, decided_at, intent, leg)

    def lid(decided_at: int) -> str:
        return build_list_id(TRANSCRIPT_ACCOUNT, strategy_id, inst, decided_at)

    return cid, lid


def _leg(cid: str, order_type: OrderType, *, price: Amount | None = None, trigger: Amount | None = None):
    """Pata de una lista de proteccion de un largo: vende la posicion entera al disparar (D29)."""
    return OrderRequest(
        client_order_id=cid,
        instrument=TRANSCRIPT_INSTRUMENT,
        side_sign=-1,
        type=order_type,
        qty=None,
        quote_amount=None,
        close_position=True,
        price=price,
        trigger_price=trigger,
        trail_distance=None,
        time_in_force=TimeInForce.GTC,
        reduce_only=True,
        post_only=False,
        attached=None,
    )


def _buy(cid: str, qty: str, *, limit: str | None = None, attached: AttachedProtection | None = None):
    return OrderRequest(
        client_order_id=cid,
        instrument=TRANSCRIPT_INSTRUMENT,
        side_sign=1,
        type=OrderType.MARKET if limit is None else OrderType.LIMIT,
        qty=Decimal(qty),
        quote_amount=None,
        close_position=False,
        price=None if limit is None else Decimal(limit),
        trigger_price=None,
        trail_distance=None,
        time_in_force=TimeInForce.IOC if limit is None else TimeInForce.GTC,
        reduce_only=False,
        post_only=False,
        attached=attached,
    )


def _fill(
    seq: int,
    cid: str,
    side: int,
    qty: str,
    price: str,
    quote: str,
    *,
    pnl: str,
    margin: str,
    fee: str,
    liquidity: str,
    order_qty: str | None,
    at: int,
) -> VenueFill:
    return VenueFill(
        seq=seq,
        trade_id=f"trade-{seq}",
        client_order_id=cid,
        instrument=TRANSCRIPT_INSTRUMENT,
        side_sign=side,
        qty=Decimal(qty),
        price=Decimal(price),
        quote_qty=Decimal(quote),
        realized_pnl=Decimal(pnl),
        margin_delta=Decimal(margin),
        commission=Decimal(fee),
        commission_asset="USDT",
        liquidity=liquidity,  # type: ignore[arg-type]
        order_qty=None if order_qty is None else Decimal(order_qty),
        order_quote_amount=None,
        order_filled=True,
        at=at,
    )


def _ack(cid: str, at: int) -> OrderAck:
    return OrderAck(client_order_id=cid, status=OrderStatus.NEW, reject_reason=None, at=at)


def _deposit(cash: CashSchedule) -> VenueCashMovement:
    (initial,) = cash.movements
    return VenueCashMovement(
        seq=0,
        kind="deposit",
        market=initial.market,
        asset=initial.asset,
        amount=initial.amount,
        ref=initial.ref,
        at=initial.at,
    )


def _tag(strategy_id: str, intent: str, complement: str, reason: str | None, at: int) -> OrderTag:
    return OrderTag(
        strategy_id=strategy_id,
        sleeve=TRANSCRIPT_SLEEVE,
        intent=intent,
        complement=complement,  # type: ignore[arg-type]
        reason=reason,
        decided_at=at,
    )


def _attached_then_moved_stop() -> TranscriptSequence:
    """
    Una entrada larga a mercado con proteccion adjunta (stop a 2% y take
    profit a 5% del fill) -> su fill en la apertura -> el stop movido a 100.5
    con un reemplazo de lista -> el fill de la pata, con la otra cancelada.
    """
    sid = "transcripcion_stop"
    cid, lid = _ids(sid)
    minutes, data, specs, cash, end = _sequence_frame(
        [
            *_BAR_0,
            # Vela 1: abre en 100 (llena la entrada); minimo 99 y maximo 102: ni el stop (98) ni el take
            # profit (105). Cierra en 101.5.
            ("100.0", "100.6", "99.8", "100.5"),
            ("100.5", "101.0", "99.0", "100.9"),
            ("100.9", "102.0", "100.8", "101.8"),
            ("101.8", "101.9", "101.2", "101.4"),
            ("101.4", "101.7", "101.3", "101.5"),
            # Vela 2: el segundo minuto baja a 100.2 y toca el stop movido (100.5).
            ("101.5", "101.6", "101.0", "101.2"),
            ("101.2", "101.3", "100.2", "100.4"),
            ("100.4", "100.8", "100.1", "100.6"),
            ("100.6", "100.9", "100.5", "100.7"),
            ("100.7", "101.0", "100.6", "100.9"),
        ],
    )
    t0, t1, t2, t3 = (TRANSCRIPT_T0 + k * _BASE_MS for k in range(4))
    entry, stop1, tp1 = cid(t1, "entry"), cid(t1, "stop", 0), cid(t1, "take_profit", 1)
    attached = AttachedProtection(
        list_id=lid(t1),
        legs=(
            AttachedLeg(OrderType.STOP_MARKET, Decimal("0.02"), None, None, Rule.LEVEL_ADVERSE, stop1, False),
            AttachedLeg(OrderType.LIMIT, Decimal("0.05"), None, None, Rule.LEVEL_FAVORABLE, tp1, False),
        ),
        linked_entries=(),
    )
    stop2, tp2 = cid(t2, "stop", 0), cid(t2, "take_profit", 1)
    moved = OrderList(
        list_id=lid(t2),
        instrument=TRANSCRIPT_INSTRUMENT,
        legs=(
            _leg(stop2, OrderType.STOP_MARKET, trigger=Decimal("100.5")),
            _leg(tp2, OrderType.LIMIT, price=Decimal("105")),
        ),
        linked_entries=(),
    )
    stop_fill_at = t2 + 2 * BASE_STEP_MS
    calls = (
        VenueCall("poll", (t0,), [_deposit(cash)]),
        VenueCall("poll", (t1,), []),
        VenueCall("place_order", (_buy(entry, "1", attached=attached),), _ack(entry, t1)),
        VenueCall(
            "poll",
            (t2,),
            [
                _fill(
                    1,
                    entry,
                    1,
                    "1",
                    "100",
                    "100",
                    pnl="0",
                    margin="100",
                    fee="0.05",
                    liquidity="taker",
                    order_qty="1",
                    at=t1,
                )
            ],
        ),
        VenueCall(
            "replace_order_list",
            (TRANSCRIPT_INSTRUMENT, attached.list_id, moved),
            ReplaceAck(
                old_list_id=attached.list_id,
                outcome=ReplaceOutcome.REPLACED,
                new=OrderListAck(list_id=moved.list_id, legs=(_ack(stop2, t2), _ack(tp2, t2))),
                reason=None,
                at=t2,
            ),
        ),
        VenueCall(
            "poll",
            (t3,),
            [
                _fill(
                    2,
                    stop2,
                    -1,
                    "1",
                    "100.5",
                    "100.5",
                    pnl="0.5",
                    margin="-100",
                    fee="0.05025",
                    liquidity="taker",
                    order_qty=None,
                    at=stop_fill_at,
                ),
                VenueOrderUpdate(
                    seq=3,
                    client_order_id=tp2,
                    list_id=moved.list_id,
                    status=OrderStatus.CANCELED,
                    reason=None,
                    at=stop_fill_at,
                ),
            ],
        ),
    )
    tags = {
        entry: _tag(sid, "entry", "capped", None, t1),
        stop1: _tag(sid, "stop", "none", "sl", t1),
        tp1: _tag(sid, "take_profit", "none", "tp", t1),
        stop2: _tag(sid, "stop", "none", "floor", t2),
        tp2: _tag(sid, "take_profit", "none", "tp", t2),
    }
    notes = (FillNote("trade-1", entry, tags[entry]), FillNote("trade-2", stop2, tags[stop2]))
    return TranscriptSequence(
        name="attached_stop_moved",
        account=TRANSCRIPT_ACCOUNT,
        strategy_id=sid,
        sleeve=TRANSCRIPT_SLEEVE,
        instrument=TRANSCRIPT_INSTRUMENT,
        leverage=TRANSCRIPT_LEVERAGE,
        minutes=minutes,
        data=data,
        specs=specs,
        costs=transcript_cost_book(),
        cash=cash,
        trade_start=t0,
        end=end,
        calls=calls,
        tags=MappingProxyType(tags),
        fill_notes=notes,
    )


def _ladder() -> TranscriptSequence:
    """
    Una escalera larga (D37): la inicial a mercado con su proteccion adjunta
    (stop con nivel absoluto 80, take profit a 3% del fill) y dos escalones
    en reposo (98 y 95) atados a ella -> la inicial llena en la apertura -> el
    escalon de 98 llena -> el take profit recolocado sobre el precio medio
    (99 x 1.03 = 101.97) con un reemplazo de lista -> el take profit llena ->
    el stop cancelado y el escalon que quedaba, cancelado con POSITION_GONE.
    """
    sid = "transcripcion_escalera"
    cid, lid = _ids(sid)
    minutes, data, specs, cash, end = _sequence_frame(
        [
            *_BAR_0,
            # Vela 1: abre en 100 (llena la inicial); el segundo minuto baja a 97.5 y llena el escalon de 98.
            # El de 95, el stop (80) y el take profit (103) quedan lejos. Cierra en 99.5.
            ("100.0", "100.3", "99.6", "99.8"),
            ("99.8", "99.9", "97.5", "98.2"),
            ("98.2", "99.0", "98.1", "98.9"),
            ("98.9", "99.6", "98.8", "99.4"),
            ("99.4", "99.7", "99.2", "99.5"),
            # Vela 2: el tercer minuto sube a 102.5 y llena el take profit recolocado (101.97).
            ("99.5", "100.5", "99.4", "100.4"),
            ("100.4", "101.5", "100.3", "101.4"),
            ("101.4", "102.5", "101.3", "102.2"),
            ("102.2", "102.4", "101.9", "102.0"),
            ("102.0", "102.3", "101.8", "102.1"),
        ],
    )
    t0, t1, t2, t3 = (TRANSCRIPT_T0 + k * _BASE_MS for k in range(4))
    entry = cid(t1, "entry", 0)
    rung1, rung2 = cid(t1, "rung", 1), cid(t1, "rung", 2)
    stop1, tp1 = cid(t1, "stop", 0), cid(t1, "take_profit", 1)
    attached = AttachedProtection(
        list_id=lid(t1),
        legs=(
            AttachedLeg(OrderType.STOP_MARKET, None, Decimal("80"), None, Rule.LEVEL_ADVERSE, stop1, False),
            AttachedLeg(OrderType.LIMIT, Decimal("0.03"), None, None, Rule.LEVEL_FAVORABLE, tp1, False),
        ),
        linked_entries=(rung1, rung2),
    )
    stop2, tp2 = cid(t2, "stop", 0), cid(t2, "take_profit", 1)
    moved = OrderList(
        list_id=lid(t2),
        instrument=TRANSCRIPT_INSTRUMENT,
        legs=(
            _leg(stop2, OrderType.STOP_MARKET, trigger=Decimal("80")),
            _leg(tp2, OrderType.LIMIT, price=Decimal("101.97")),
        ),
        linked_entries=(rung2,),
    )
    rung_fill_at = t1 + 2 * BASE_STEP_MS
    tp_fill_at = t2 + 3 * BASE_STEP_MS
    calls = (
        VenueCall("poll", (t0,), [_deposit(cash)]),
        VenueCall("poll", (t1,), []),
        VenueCall("place_order", (_buy(entry, "1", attached=attached),), _ack(entry, t1)),
        VenueCall("place_order", (_buy(rung1, "1", limit="98"),), _ack(rung1, t1)),
        VenueCall("place_order", (_buy(rung2, "2", limit="95"),), _ack(rung2, t1)),
        VenueCall(
            "poll",
            (t2,),
            [
                _fill(
                    1,
                    entry,
                    1,
                    "1",
                    "100",
                    "100",
                    pnl="0",
                    margin="100",
                    fee="0.05",
                    liquidity="taker",
                    order_qty="1",
                    at=t1,
                ),
                _fill(
                    2,
                    rung1,
                    1,
                    "1",
                    "98",
                    "98",
                    pnl="0",
                    margin="98",
                    fee="0.0196",
                    liquidity="maker",
                    order_qty="1",
                    at=rung_fill_at,
                ),
            ],
        ),
        VenueCall(
            "replace_order_list",
            (TRANSCRIPT_INSTRUMENT, attached.list_id, moved),
            ReplaceAck(
                old_list_id=attached.list_id,
                outcome=ReplaceOutcome.REPLACED,
                new=OrderListAck(list_id=moved.list_id, legs=(_ack(stop2, t2), _ack(tp2, t2))),
                reason=None,
                at=t2,
            ),
        ),
        VenueCall(
            "poll",
            (t3,),
            [
                _fill(
                    3,
                    tp2,
                    -1,
                    "2",
                    "101.97",
                    "203.94",
                    pnl="5.94",
                    margin="-198",
                    fee="0.040788",
                    liquidity="maker",
                    order_qty=None,
                    at=tp_fill_at,
                ),
                VenueOrderUpdate(
                    seq=4,
                    client_order_id=stop2,
                    list_id=moved.list_id,
                    status=OrderStatus.CANCELED,
                    reason=None,
                    at=tp_fill_at,
                ),
                VenueOrderUpdate(
                    seq=5,
                    client_order_id=rung2,
                    list_id=None,
                    status=OrderStatus.CANCELED,
                    reason=RejectReason.POSITION_GONE,
                    at=tp_fill_at,
                ),
            ],
        ),
    )
    tags = {
        entry: _tag(sid, "entry", "capped", None, t1),
        rung1: _tag(sid, "rung", "none", None, t1),
        rung2: _tag(sid, "rung", "none", None, t1),
        stop1: _tag(sid, "stop", "none", "sl", t1),
        tp1: _tag(sid, "take_profit", "none", "tp", t1),
        stop2: _tag(sid, "stop", "none", "sl", t2),
        tp2: _tag(sid, "take_profit", "none", "tp", t2),
    }
    notes = (
        FillNote("trade-1", entry, tags[entry]),
        FillNote("trade-2", rung1, tags[rung1]),
        FillNote("trade-3", tp2, tags[tp2]),
    )
    return TranscriptSequence(
        name="ladder",
        account=TRANSCRIPT_ACCOUNT,
        strategy_id=sid,
        sleeve=TRANSCRIPT_SLEEVE,
        instrument=TRANSCRIPT_INSTRUMENT,
        leverage=TRANSCRIPT_LEVERAGE,
        minutes=minutes,
        data=data,
        specs=specs,
        costs=transcript_cost_book(),
        cash=cash,
        trade_start=t0,
        end=end,
        calls=calls,
        tags=MappingProxyType(tags),
        fill_notes=notes,
    )


PROTECTION_TRANSCRIPT: Final[Mapping[str, TranscriptSequence]] = MappingProxyType(
    {s.name: s for s in (_attached_then_moved_stop(), _ladder())}
)


# ---------------------------------------------------------------------------
# Un RunSpec minimo
# ---------------------------------------------------------------------------

_BUY: Final = {"rule": "rsi_oversold", "params": {"timeframe": "1h", "rsi_period": 14, "rsi_os": 30}}
_SELL: Final = {"rule": "rsi_overbought", "params": {"timeframe": "1h", "rsi_period": 14, "rsi_ob": 55}}


def minimal_run_raw(**overrides: object) -> dict:
    """El dict de un `RunSpec` minimo: una estrategia de señales spot de BTC, un sleeve, specs neutrales."""
    raw: dict = {
        "run_id": "minimo",
        "account": {"quote": "USDT", "initial": "1000"},
        "sleeves": {"default": {"weight": "1", "wallets": {"spot": "1"}}},
        "venue": {
            "spec_book": "neutral",
            "cost_scenario": "reproduccion",
            "fill_model": {"kind": "optimistic"},
            "resolution": {"default": "one_minute"},
            "participation": None,
        },
        "risk": {"max_complements": 3, "exposure_caps": [{"group": "crypto", "max_fraction": "1"}]},
        "default_sizing": {"kind": "fixed_fraction", "fraction": "1"},
        "window": {"trade_start": "2023-01-02T00:00:00Z", "end": "2023-01-09T00:00:00Z"},
        "strategies": [{"strategy_id": "minima", "asset": "BTC", "buy": _BUY, "sell": _SELL}],
    }
    raw.update(overrides)
    return raw


def minimal_run_spec(**overrides: object) -> RunSpec:
    return RunSpec.model_validate(minimal_run_raw(**overrides))
