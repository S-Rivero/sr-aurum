"""
El feed del loop y la vista acotada a `now` (FASE_2_DISENO.md, seccion 3, `engine/feed.py`; F4.2, FM.9,
D5, D6, D20, D30).

La estrategia tiene un solo camino (D6): `prepare(frames)` calcula indicadores
y señales sobre los frames `float` que le da el feed, y `decide(ctx)` lee solo
el instante `ctx.now` por una `MarketView`. Lo que `prepare` devuelve
(`PreparedSignals`) no se lo queda la estrategia: el loop se lo entrega al feed
(`attach`) y la vista lo sirve acotado a `now`.

- `feed.refresh(now)` es lo primero de cada tick. `HistoricalFeed` no
  recalcula nada pero guarda `now`, y `view(now)` levanta `LookAheadError` si
  se le pide un instante posterior al ultimo refrescado.
- La `MarketView` no expone arreglos ni la serie de 1 minuto: el cierre, la
  ultima vela base cerrada, una historia corta, y la señal o el valor
  precalculado de la ultima vela base de la estrategia que cerro a mas tardar
  en `now`. Es una barrera estructural; el guard que garantiza es el de
  truncamiento del diario.
- `HistoricalFeed` cumple ademas `MarketTape` (`bars`, `resolution`,
  `funding`): es la cinta del venue simulado (D7).
- `live_window` es la politica de ventana del vivo (D30): la usan el
  simulador de vivo de los tests y el `LiveFeed` de la Fase 6.

`InstrumentData` verifica al construirse, una vez por carga, que cada vela
base sea exactamente el agregado de sus minutos (D5): el venue baja de la vela
base a sus minutos y se apoya en eso.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from types import MappingProxyType
from typing import Final

import numpy as np
import pandas as pd

from sr_aurum.data.timeframes import BASE_STEP_MS, floor_to_bucket, timeframe_ms
from sr_aurum.domain.money import Amount, from_scaled
from sr_aurum.domain.series import ExactBars, FundingSeries
from sr_aurum.domain.types import Instant, InstrumentId


class LookAheadError(Exception):
    """Se pidio un instante posterior al ultimo `refresh` (D6)."""


class FeedError(Exception):
    """Datos incoherentes: una vela base que no es el agregado de sus minutos, una serie que falta."""


def _require_instant(owner: str, name: str, value: object) -> int:
    # `type(...) is int` rechaza bool y numpy.int64.
    if type(value) is not int:
        raise TypeError(
            f"{owner}: {name} tiene que ser int (ms UTC), llego {type(value).__name__}: {value!r}"
        )
    return value


def _lookup(catalog: Mapping, key: object, what: str) -> object:
    try:
        return catalog[key]
    except KeyError:
        known = sorted(str(k) for k in catalog)
        raise KeyError(f"{what} desconocido: {key!r}. Validos: {known}") from None


# ---------------------------------------------------------------------------
# Los datos de un instrumento
# ---------------------------------------------------------------------------

_OHLC: Final = ("open", "high", "low", "close")


def _check_aggregate(instrument: InstrumentId, bars: ExactBars, fine: ExactBars) -> None:
    """
    D5: cada vela base de `bars` es exactamente el agregado de las velas de
    `fine` con etiqueta en `[L, L + duracion)`: la apertura del primer minuto,
    el maximo y el minimo de todos, el cierre del ultimo y la suma del volumen.
    Una vela base sin minutos tampoco cumple. Vectorizado: corre una vez por
    carga, sobre millones de minutos.
    """
    n = len(bars)
    if n == 0:
        return
    labels = bars.labels
    owner_of = np.searchsorted(labels, fine.labels, side="right") - 1
    inside = owner_of >= 0
    inside[inside] = fine.labels[inside] < labels[owner_of[inside]] + bars.duration_ms
    ids = owner_of[inside]
    starts = np.searchsorted(ids, np.arange(n), side="left")
    ends = np.searchsorted(ids, np.arange(n), side="right")
    empty = np.flatnonzero(ends <= starts)
    if empty.size:
        label = labels[empty[0]].item()
        raise FeedError(f"{instrument}: la vela base {label} no tiene ninguna vela de 1 minuto (D5)")
    minutes = {name: getattr(fine, name)[inside] for name in _OHLC}
    expected = {
        "open": minutes["open"][starts],
        "high": np.maximum.reduceat(minutes["high"], starts),
        "low": np.minimum.reduceat(minutes["low"], starts),
        "close": minutes["close"][ends - 1],
    }
    if (bars.volume is None) != (fine.volume is None):
        raise FeedError(f"{instrument}: la vela base y la de 1 minuto no coinciden en tener volumen (D5)")
    if bars.volume is not None and fine.volume is not None:
        expected["volume"] = np.add.reduceat(fine.volume[inside], starts)
    for name, values in expected.items():
        wrong = np.flatnonzero(values != getattr(bars, name))
        if wrong.size:
            label = labels[wrong[0]].item()
            raise FeedError(
                f"{instrument}: la vela base {label} no es el agregado de sus minutos en {name!r} "
                f"({getattr(bars, name)[wrong[0]].item()} contra {values[wrong[0]].item()}; D5)"
            )


@dataclass(frozen=True, slots=True, eq=False)
class InstrumentData:
    instrument: InstrumentId
    # El timeframe base de la estrategia dueña: get_base_tf de sus timeframes (D6). Lo verifica validate_data
    base_tf: str
    frames: Mapping[str, pd.DataFrame]  # float, para indicadores (de FrameCache.frames)
    bars: ExactBars  # vela base exacta (FrameCache.exact(base_tf) o read_daily_exact_sealed)
    fine: ExactBars | None  # vela de 1 minuto exacta (FrameCache.exact("1m")); None en series externas
    funding: FundingSeries | None  # None en spot y en un perpetuo de `venue.no_funding` (D24)
    price_source: str  # "usdm_perp:BTCUSDT", "stooq:XAUUSD" (serie de validacion, declarada)

    def __post_init__(self) -> None:
        """
        Si hay `fine`, verifica que cada vela base sea el agregado de sus
        minutos (D5): FeedError si no. Se hace aca, una vez por carga, y no en
        cada corrida.
        """
        owner = f"InstrumentData {self.instrument}"
        if type(self.instrument) is not InstrumentId:
            raise TypeError(
                f"InstrumentData.instrument tiene que ser InstrumentId, llego {self.instrument!r}"
            )
        if type(self.bars) is not ExactBars:
            raise TypeError(f"{owner}: bars tiene que ser ExactBars")
        if timeframe_ms(self.base_tf) != self.bars.duration_ms:
            raise FeedError(
                f"{owner}: base_tf {self.base_tf!r} dura {timeframe_ms(self.base_tf)} ms y la vela base "
                f"{self.bars.duration_ms} ms"
            )
        frames = dict(self.frames)
        for tf, frame in frames.items():
            timeframe_ms(tf)  # un timeframe desconocido es KeyError con los validos
            if not isinstance(frame, pd.DataFrame):
                raise TypeError(f"{owner}: el frame {tf!r} no es un DataFrame")
        object.__setattr__(self, "frames", MappingProxyType(frames))
        if self.fine is not None:
            if type(self.fine) is not ExactBars:
                raise TypeError(f"{owner}: fine tiene que ser ExactBars o None")
            if self.fine.duration_ms != BASE_STEP_MS:
                raise FeedError(f"{owner}: fine es la vela de 1 minuto, llego de {self.fine.duration_ms} ms")
            _check_aggregate(self.instrument, self.bars, self.fine)
        if self.funding is not None and type(self.funding) is not FundingSeries:
            raise TypeError(f"{owner}: funding tiene que ser FundingSeries o None")
        if type(self.price_source) is not str or not self.price_source:
            raise ValueError(f"{owner}: price_source tiene que ser texto no vacio")


@dataclass(frozen=True, slots=True)
class BarView:
    """Una vela base cerrada, exacta."""

    label: Instant  # apertura
    open: Amount
    high: Amount
    low: Amount
    close: Amount


@dataclass(frozen=True, eq=False)
class PreparedSignals:
    """Lo que devuelve Strategy.prepare. Arreglos de solo lectura, alineados a `index`."""

    index: np.ndarray  # int64 ms: etiquetas de la vela base de la estrategia
    # bool por nombre: "long_entry", "long_exit", "short_entry", "short_exit", "when:<simbolo>",
    # "tranche:<nombre>"
    signals: Mapping[str, np.ndarray]
    values: Mapping[
        str, np.ndarray
    ]  # float por nombre: indicadores que una pieza lee como valor. Nunca dinero

    def __post_init__(self) -> None:
        index = self.index
        if not isinstance(index, np.ndarray) or index.ndim != 1 or index.dtype != np.int64:
            raise TypeError("PreparedSignals.index tiene que ser un arreglo int64 de una dimension")
        if index.size > 1 and not bool(np.all(index[1:] > index[:-1])):
            raise ValueError("PreparedSignals.index tiene que ser estrictamente creciente")
        object.__setattr__(self, "index", _frozen(index))
        for field_name, kinds in (("signals", (np.bool_,)), ("values", (np.float64,))):
            table = {}
            for name, arr in dict(getattr(self, field_name)).items():
                if type(name) is not str or not name:
                    raise ValueError(f"PreparedSignals.{field_name}: nombre invalido {name!r}")
                if not isinstance(arr, np.ndarray) or arr.ndim != 1 or arr.dtype.type not in kinds:
                    raise TypeError(
                        f"PreparedSignals.{field_name}[{name!r}] tiene que ser un arreglo "
                        f"{kinds[0].__name__} de una dimension"
                    )
                if arr.size != index.size:
                    raise ValueError(
                        f"PreparedSignals.{field_name}[{name!r}] tiene {arr.size} filas y el indice "
                        f"{index.size}"
                    )
                table[name] = _frozen(arr)
            object.__setattr__(self, field_name, MappingProxyType(table))


def _frozen(arr: np.ndarray) -> np.ndarray:
    out = np.array(arr, copy=True)
    out.flags.writeable = False
    return out


def signal_bar_ms(prepared: PreparedSignals, bars: Mapping[InstrumentId, ExactBars]) -> int:
    """
    La duracion de la vela base de la estrategia dueña de `prepared`. Su
    `index` son las etiquetas de su vela base (D6): tienen que ser un tramo
    contiguo de las velas base de algun instrumento del feed, y todos los que
    coinciden tienen que durar lo mismo. FeedError si ninguno coincide o si
    coinciden velas de duraciones distintas: la vista no adivina cual vela
    cerro.
    """
    index = prepared.index
    if index.size == 0:
        raise FeedError("PreparedSignals sin filas: no hay vela base que leer")
    durations = set()
    for series in bars.values():
        i = np.searchsorted(series.labels, index[0]).item()
        window = series.labels[i : i + index.size]
        if window.size == index.size and bool(np.array_equal(window, index)):
            durations.add(series.duration_ms)
    if len(durations) != 1:
        found = sorted(durations) or "ninguna"
        raise FeedError(
            "el indice de PreparedSignals tiene que ser un tramo de las velas base de un instrumento del "
            f"feed, con una sola duracion; duraciones que coinciden: {found}"
        )
    return durations.pop()


# ---------------------------------------------------------------------------
# La politica de ventana del vivo (D30)
# ---------------------------------------------------------------------------


def live_window(
    warmup: Mapping[str, int], now: Instant, durations_ms: Mapping[str, int]
) -> Mapping[str, tuple[Instant, Instant]]:
    """
    Politica de ventana del vivo. Por timeframe, el intervalo [desde, hasta)
    de etiquetas de las velas que el vivo tendria cargadas en `now`: las
    `warmup + 1` ultimas que CERRARON a mas tardar en `now`. Una vela de un
    timeframe superior entra cuando cerro, no por su etiqueta. Pura. La usan
    IncrementalFeed (tests) y LiveFeed (Fase 6).

    `hasta` es el inicio del bucket que contiene a `now` (anclado a la epoca,
    `floor_to_bucket`, la unica regla de "desde donde cargar"): la vela con esa
    etiqueta todavia no cerro, salvo que `now` sea justo su apertura, y
    entonces tampoco. `desde = hasta - (warmup + 1) x duracion`.
    """
    _require_instant("live_window", "now", now)
    out: dict[str, tuple[Instant, Instant]] = {}
    for tf, candles in warmup.items():
        if type(candles) is not int or candles < 0:
            raise ValueError(
                f"live_window: warmup de {tf!r} tiene que ser un int no negativo, llego {candles!r}"
            )
        duration = _lookup(durations_ms, tf, "timeframe sin duracion")
        if duration != timeframe_ms(tf):
            raise ValueError(
                f"live_window: {tf!r} dura {timeframe_ms(tf)} ms en el catalogo y llego {duration!r}"
            )
        until = floor_to_bucket(now, [tf])
        out[tf] = (until - (candles + 1) * duration, until)
    return MappingProxyType(out)


# ---------------------------------------------------------------------------
# La vista acotada a `now`
# ---------------------------------------------------------------------------

# Columnas de una vela base que la vista sirve: un catalogo, no una rama por nombre.
_COLUMNS: Final[Mapping[str, Callable[[ExactBars], np.ndarray]]] = MappingProxyType(
    {
        "open": lambda b: b.open,
        "high": lambda b: b.high,
        "low": lambda b: b.low,
        "close": lambda b: b.close,
    }
)


class MarketView:
    """
    Acceso acotado a `now` (D6). Nada de arreglos crudos, y nada de la serie
    de 1 minuto. Todo lo que sirve es de velas base que cerraron a mas tardar
    en `now`.

    `signals`: por estrategia, lo que devolvio `prepare` y la duracion de su
    vela base (`signal_bar_ms`). La arman los feeds; una estrategia la recibe
    hecha.
    """

    __slots__ = ("_now", "_bars", "_signals")

    def __init__(
        self,
        now: Instant,
        bars: Mapping[InstrumentId, ExactBars],
        signals: Mapping[str, tuple[PreparedSignals, int]],
    ) -> None:
        self._now = _require_instant("MarketView", "now", now)
        self._bars = bars
        self._signals = signals

    @property
    def now(self) -> Instant:
        return self._now

    def _closed(self, instrument: InstrumentId) -> tuple[ExactBars, int]:
        """La serie y el indice de su ultima vela base cerrada a mas tardar en `now`."""
        series: ExactBars = _lookup(self._bars, instrument, "instrumento")  # type: ignore[assignment]
        k = np.searchsorted(series.labels, self._now - series.duration_ms, side="right").item() - 1
        if k < 0:
            raise FeedError(f"{instrument}: ninguna vela base cerro a mas tardar en {self._now}")
        return series, k

    def close(self, instrument: InstrumentId) -> Amount:
        """Ultimo cierre <= now, exacto."""
        series, k = self._closed(instrument)
        return from_scaled(series.close[k].item())

    def last_bar(self, instrument: InstrumentId) -> BarView:
        """OHLC exacto de la vela base que cerro en <= now."""
        series, k = self._closed(instrument)
        o, h, low, c = series.ohlc(k)
        return BarView(
            label=series.labels[k].item(),
            open=from_scaled(o),
            high=from_scaled(h),
            low=from_scaled(low),
            close=from_scaled(c),
        )

    def history(self, instrument: InstrumentId, column: str, n: int) -> tuple[Amount, ...]:
        """Los `n` ultimos valores de `column` de las velas base cerradas, del mas viejo al mas nuevo."""
        getter = _lookup(_COLUMNS, column, "columna")
        if type(n) is not int or n < 1:
            raise ValueError(f"history: n tiene que ser un int positivo, llego {n!r}")
        series, k = self._closed(instrument)
        if k + 1 < n:
            raise FeedError(
                f"{instrument}: se pidieron {n} velas y cerraron {k + 1} a mas tardar en {self._now}"
            )
        values = getter(series)[k + 1 - n : k + 1].tolist()  # type: ignore[operator]
        return tuple(from_scaled(v) for v in values)

    def _row(self, strategy_id: str) -> tuple[PreparedSignals, int]:
        prepared, duration = _lookup(self._signals, strategy_id, "estrategia sin señales")  # type: ignore[misc]
        k = np.searchsorted(prepared.index, self._now - duration, side="right").item() - 1
        if k < 0:
            raise FeedError(
                f"{strategy_id}: ninguna vela base de la estrategia cerro a mas tardar en {self._now}"
            )
        return prepared, k

    def signal(self, strategy_id: str, name: str) -> bool:
        """Señal precalculada de la ultima vela base de la estrategia cerrada a mas tardar en `now`."""
        prepared, k = self._row(strategy_id)
        value = _lookup(prepared.signals, name, f"señal de {strategy_id}")[k].item()  # type: ignore[index]
        if type(value) is not bool:
            raise TypeError(f"{strategy_id}: la señal {name!r} no es bool")
        return value

    def value(self, strategy_id: str, name: str) -> float:
        """Indicador precalculado (no dinero) de la ultima vela base de la estrategia cerrada."""
        prepared, k = self._row(strategy_id)
        return _lookup(prepared.values, name, f"valor de {strategy_id}")[k].item()  # type: ignore[index]


# ---------------------------------------------------------------------------
# Los feeds
# ---------------------------------------------------------------------------


class MarketFeed(ABC):
    @abstractmethod
    def refresh(self, now: Instant) -> None:
        """Lo primero de cada tick (D6)."""

    @abstractmethod
    def frames(self, instrument: InstrumentId) -> Mapping[str, pd.DataFrame]:
        """Lo que ve prepare()."""

    @abstractmethod
    def attach(self, strategy_id: str, prepared: PreparedSignals) -> None:
        """El loop entrega lo que devolvio prepare()."""

    @abstractmethod
    def view(self, now: Instant) -> MarketView:
        """LookAheadError si `now` > ultimo refresh."""

    @abstractmethod
    def generation(self) -> int:
        """Sube cada vez que los frames cambian (prepare se vuelve a llamar)."""


class HistoricalFeed(MarketFeed):
    """
    El feed del backtest: los frames de toda la ventana, warmup incluido,
    preparados una sola vez (la generacion no cambia). Cumple ademas
    `MarketTape` (`bars`, `resolution`, `funding`): es la cinta del venue
    simulado.
    """

    def __init__(self, data: Sequence[InstrumentData], *, base_bar: frozenset[InstrumentId]) -> None:
        """
        `base_bar`: los instrumentos que la corrida mando resolver por vela base
        (D7). `resolution(i)` devuelve `bars` para esos y `fine` para el resto;
        que `fine` exista ya lo verifico validate_data.
        """
        by_instrument: dict[InstrumentId, InstrumentData] = {}
        for item in data:
            if type(item) is not InstrumentData:
                raise TypeError(f"HistoricalFeed recibe InstrumentData, llego {type(item).__name__}")
            if item.instrument in by_instrument:
                raise FeedError(f"HistoricalFeed: instrumento repetido {item.instrument}")
            by_instrument[item.instrument] = item
        if not by_instrument:
            raise FeedError("HistoricalFeed sin instrumentos")
        unknown = sorted(f"{i.market}:{i.symbol}" for i in set(base_bar) - set(by_instrument))
        if unknown:
            raise FeedError(f"HistoricalFeed: base_bar nombra instrumentos sin datos: {unknown}")
        self._data = MappingProxyType(by_instrument)
        self._bars = MappingProxyType({i: d.bars for i, d in by_instrument.items()})
        self._base_bar = frozenset(base_bar)
        self._signals: dict[str, tuple[PreparedSignals, int]] = {}
        self._now: Instant | None = None

    def _item(self, instrument: InstrumentId) -> InstrumentData:
        return _lookup(self._data, instrument, "instrumento")  # type: ignore[return-value]

    # MarketFeed

    def refresh(self, now: Instant) -> None:
        _require_instant("HistoricalFeed.refresh", "now", now)
        if self._now is not None and now < self._now:
            raise FeedError(f"HistoricalFeed.refresh: {now} es anterior al ultimo refresh {self._now}")
        self._now = now

    def frames(self, instrument: InstrumentId) -> Mapping[str, pd.DataFrame]:
        """Copias superficiales: lo que `prepare` agregue a un frame no queda en el feed."""
        return MappingProxyType({tf: df.copy(deep=False) for tf, df in self._item(instrument).frames.items()})

    def attach(self, strategy_id: str, prepared: PreparedSignals) -> None:
        if type(strategy_id) is not str or not strategy_id:
            raise ValueError(f"attach: strategy_id invalido {strategy_id!r}")
        if type(prepared) is not PreparedSignals:
            raise TypeError(f"attach: se esperaba PreparedSignals, llego {type(prepared).__name__}")
        self._signals[strategy_id] = (prepared, signal_bar_ms(prepared, self._bars))

    def view(self, now: Instant) -> MarketView:
        _require_instant("HistoricalFeed.view", "now", now)
        if self._now is None or now > self._now:
            raise LookAheadError(f"view({now}) posterior al ultimo refresh ({self._now})")
        return MarketView(now, self._bars, MappingProxyType(dict(self._signals)))

    def generation(self) -> int:
        return 0

    # MarketTape

    def bars(self, instrument: InstrumentId) -> ExactBars:
        return self._item(instrument).bars

    def resolution(self, instrument: InstrumentId) -> ExactBars:
        item = self._item(instrument)
        if instrument in self._base_bar:
            return item.bars
        if item.fine is None:
            raise FeedError(
                f"{instrument} no tiene serie de 1 minuto y la corrida no lo nombra en "
                "resolution.base_bar (D7)"
            )
        return item.fine

    def funding(self, instrument: InstrumentId) -> FundingSeries | None:
        return self._item(instrument).funding
