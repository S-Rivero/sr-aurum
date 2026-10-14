"""
Resampleo desde 1m y cache por corrida.

Todo timeframe superior se deriva de las velas de 1m del store (F1.4), con
buckets `[L, L + dur)` etiquetados por apertura y anclados a la epoca (la
misma convencion que Binance, verificada contra sus dumps en F1.5).

Solo se entregan velas superiores COMPLETAS respecto de los datos:

- La cola: si la ultima vela base no es el ultimo minuto de su bucket, ese
  bucket esta en formacion y se descarta (restriccion dura 1).
- La cabeza: si la primera vela base no es el primer minuto de su bucket, a
  ese bucket le falta el principio (su apertura no es la de Binance) y se
  descarta. Backtest y live cargan ventanas distintas; entregarlo haria que
  alimenten a los indicadores con una primera vela distinta.

Ambas se deciden por el timestamp de la vela base del borde, no por `n_base`:
un bucket con un hueco en el medio pero con su primer y ultimo minuto esta
cerrado, y se entrega con `n_base` menor al esperado. Si el minuto del borde
falta por un hueco real, el bucket se pierde: conservador a proposito.

Los buckets sin ninguna vela base no existen en la salida: no hay filas NaN.

El OHLCV entero (FASE_2_DISENO.md, D5): `load_frames` guarda en el
`FrameCache`, ademas del frame `float`, el OHLCV de 1m en `int64` (1e-8) leido
del mismo arreglo, y `FrameCache.exact(tf)` lo agrega con las mismas reglas de
cabeza y cola. Cada vela de `exact(tf)` es exactamente el agregado de sus velas
de `exact("1m")`, y su OHLC dividido por `SCALE` es bit a bit el de `get(tf)`.
El volumen entero no se devuelve nunca habiendo dado la vuelta en `int64`.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Iterable, Sequence
from typing import Final, Literal

import numpy as np
import pandas as pd

from sr_aurum.data.candles import EXACT_FIELDS, _candle_index, _exact_frame, _float_frame, _read_array
from sr_aurum.data.gaps import Gap, GapError, find_gaps
from sr_aurum.data.timeframes import BASE_STEP_MS, BASE_TF, Timeframe, floor_to_bucket, get_timeframe

# Como se agrega cada columna conocida. Una columna desconocida es un error:
# no hay forma segura de adivinar su agregacion.
_AGG: dict[str, str] = {
    "open": "first",
    "high": "max",
    "low": "min",
    "close": "last",
    "volume": "sum",
    "quote_volume": "sum",
    "trades": "sum",
    "taker_buy_volume": "sum",
    "taker_buy_quote_volume": "sum",
}
_REQUIRED = ("open", "high", "low", "close", "volume")

# Cota del chequeo de desborde del volumen entero. La suma en `float64` de n
# terminos no negativos tiene error relativo menor que 2n * 2**-53; con
# n <= _MAX_MINUTES_PER_BUCKET = 2**20 (un dia son 1440) es menor que 2**-32.
# Si la suma exacta llega a 2**63, la suma en float queda por encima de
# 2**63 * (1 - 2**-32), que supera esta cota: cuando el chequeo no salta, la
# suma `int64` no dio la vuelta.
_MAX_MINUTES_PER_BUCKET: Final = 2**20
_VOLUME_LIMIT: Final = float(2**63 - 2**43)


class UnsupportedTimeframe(ValueError):
    """Timeframe del catalogo cuyo resampleo no se verifico contra Binance (3d, 1w, 1M)."""


def _index_ms(index: pd.DatetimeIndex) -> pd.Index:
    return pd.Index(index.as_unit("ms").asi8)


def _check_base(df: pd.DataFrame) -> None:
    idx = df.index
    if not isinstance(idx, pd.DatetimeIndex) or idx.tz is None or str(idx.tz) != "UTC":
        raise ValueError("el frame base necesita DatetimeIndex UTC etiquetado por apertura")
    if not idx.is_monotonic_increasing or not idx.is_unique:
        raise ValueError("el indice del frame base tiene que ser creciente y sin duplicados")
    ms = _index_ms(idx)
    if len(ms) and (ms % BASE_STEP_MS != 0).any():
        raise ValueError("el frame base tiene timestamps fuera de la grilla de 1m")
    missing = [c for c in _REQUIRED if c not in df.columns]
    if missing:
        raise ValueError(f"faltan columnas en el frame base: {missing}")
    unknown = [c for c in df.columns if c not in _AGG]
    if unknown:
        raise ValueError(f"columnas sin agregacion conocida: {unknown}")


def _resampleable(tf: str) -> Timeframe:
    spec = get_timeframe(tf)
    if spec.pandas_freq is None:
        raise UnsupportedTimeframe(f"resampleo a {tf!r} no verificado contra Binance (D12)")
    return spec


def resample(df_base: pd.DataFrame, tf: str) -> pd.DataFrame:
    """
    Velas de `tf` desde un frame de 1m, con la columna `n_base`.

    Entrada: el frame de `read_candles` (o cualquier OHLCV con DatetimeIndex
    UTC etiquetado por apertura y paso 1m). La agregacion no cambia el dtype:
    con enteros escalados las sumas son exactas; con el frame float de
    `read_candles`, son sumas float.

    Siempre descarta el bucket inicial parcial y la cola en formacion: no hay
    forma de pedirle al store una vela superior sin cerrar.
    """
    spec = _resampleable(tf)
    _check_base(df_base)

    if tf == BASE_TF:
        out = df_base.copy(deep=False)
        out["n_base"] = 1
        return out
    if df_base.empty:
        out = df_base.iloc[0:0].copy()
        out["n_base"] = pd.Series(dtype="int64")
        return out

    cols = [c for c in df_base.columns if c in _AGG]
    grouped = df_base[cols].resample(spec.pandas_freq, closed="left", label="left", origin="epoch")
    out = grouped.agg({c: _AGG[c] for c in cols})
    out["n_base"] = grouped["close"].count().astype("int64")
    out = out[out["n_base"] > 0]

    dur = spec.ms
    assert dur is not None  # una frecuencia verificada implica duracion fija
    ms = _index_ms(df_base.index)
    first, last = int(ms[0]), int(ms[-1])
    if first % dur != 0:
        out = out.iloc[1:]
    if (last + BASE_STEP_MS) % dur != 0:
        out = out.iloc[:-1]
    return out


def _check_exact_base(exact: pd.DataFrame, base: pd.DataFrame) -> None:
    if tuple(exact.columns) != EXACT_FIELDS:
        raise ValueError(
            f"el OHLCV entero necesita exactamente las columnas {EXACT_FIELDS}, llego {list(exact.columns)}"
        )
    not_int = [c for c in EXACT_FIELDS if exact[c].dtype != np.int64]
    if not_int:
        raise TypeError(f"columnas del OHLCV entero que no son int64 (1e-8): {not_int}")
    if not exact.index.equals(base.index):
        raise ValueError("el OHLCV entero no tiene el mismo indice que el frame base")


def _resample_exact(exact_base: pd.DataFrame, tf: str) -> pd.DataFrame:
    """
    El OHLCV entero de `tf` desde el de 1m, con las mismas reglas que `resample`
    (buckets anclados a la epoca, sin buckets vacios, sin cabeza parcial ni cola
    en formacion). En `numpy` y no con `pandas.resample`: un bucket vacio
    pasaria la columna a `float64` y el volumen perderia precision.

    `OverflowError` si una suma de volumen se acerca al limite de `int64`.
    """
    spec = _resampleable(tf)
    if tf == BASE_TF or exact_base.empty:
        return exact_base.copy(deep=False)
    dur = spec.ms
    assert dur is not None  # una frecuencia verificada implica duracion fija
    ms = _index_ms(exact_base.index).to_numpy()
    bucket = ms // dur
    starts = np.flatnonzero(np.concatenate(([True], bucket[1:] != bucket[:-1])))
    ends = np.concatenate((starts[1:], [len(ms)]))
    if int((ends - starts).max()) > _MAX_MINUTES_PER_BUCKET:
        raise ValueError(f"{tf}: mas de {_MAX_MINUTES_PER_BUCKET} velas base por bucket")

    col = {c: exact_base[c].to_numpy() for c in EXACT_FIELDS}
    volume_float = np.add.reduceat(col["volume"].astype(np.float64), starts)
    over = np.flatnonzero(volume_float >= _VOLUME_LIMIT)
    if over.size:
        label = int(bucket[starts[over[0]]] * dur)
        raise OverflowError(
            f"{tf}: el volumen entero de la vela {label} ms (~{volume_float[over[0]]:.4g} en 1e-8) "
            "se acerca al limite de int64"
        )
    out = pd.DataFrame(
        {
            "open": col["open"][starts],
            "high": np.maximum.reduceat(col["high"], starts),
            "low": np.minimum.reduceat(col["low"], starts),
            "close": col["close"][ends - 1],
            "volume": np.add.reduceat(col["volume"], starts),
        },
        index=_candle_index(bucket[starts] * dur),
    )
    first, last = int(ms[0]), int(ms[-1])
    if first % dur != 0:
        out = out.iloc[1:]
    if (last + BASE_STEP_MS) % dur != 0:
        out = out.iloc[:-1]
    return out


class FrameCache:
    """
    Frames por timeframe para una corrida (D4).

    Resamplea cada timeframe una sola vez y entrega copias superficiales:
    `populate_indicators` agrega columnas al frame que recibe, y sin la copia
    contaminaria el cache para la combinacion siguiente de un sweep. Es un
    objeto que se pasa por parametro, no un global de proceso.

    `exact_base`: el OHLCV de 1m en `int64` (1e-8), con el mismo indice que
    `base`, para `exact(tf)`. Lo pone `load_frames`, que lo arma del mismo
    arreglo que `base`; un cache armado desde un frame `float` no lo tiene.
    """

    def __init__(
        self, base: pd.DataFrame, *, gaps: Sequence[Gap] = (), exact_base: pd.DataFrame | None = None
    ) -> None:
        _check_base(base)
        if exact_base is not None:
            _check_exact_base(exact_base, base)
        self._base = base
        self._exact_base = exact_base
        self._by_tf: dict[str, pd.DataFrame] = {}
        self._exact_by_tf: dict[str, pd.DataFrame] = {}
        self.gaps: list[Gap] = list(gaps)

    def get(self, tf: str) -> pd.DataFrame:
        if tf not in self._by_tf:
            self._by_tf[tf] = resample(self._base, tf)
        return self._by_tf[tf].copy(deep=False)

    def exact(self, tf: str) -> pd.DataFrame:
        """
        OHLCV `int64` en 1e-8 de `tf`, tambien `"1m"` (la serie de resolucion
        del venue): las mismas velas que `get(tf)`, indice `DatetimeIndex` UTC
        etiquetado por apertura. Es la entrada de `ExactBars.from_scaled_frame`.
        `OverflowError` si un volumen se acerca al limite de `int64`.
        """
        if self._exact_base is None:
            raise ValueError("este FrameCache no tiene el OHLCV entero: se arma con load_frames")
        if tf not in self._exact_by_tf:
            self._exact_by_tf[tf] = _resample_exact(self._exact_base, tf)
        return self._exact_by_tf[tf].copy(deep=False)

    def frames(self, timeframes: Iterable[str]) -> dict[str, pd.DataFrame]:
        """Lo que esperan `populate_indicators` y `evaluate_tree`."""
        return {tf: self.get(tf) for tf in timeframes}

    @property
    def base_range(self) -> tuple[int, int]:
        """`[primera, ultima + 1m)` en ms de las velas base cargadas."""
        if self._base.empty:
            raise ValueError("FrameCache sin velas base")
        ms = _index_ms(self._base.index)
        return int(ms[0]), int(ms[-1]) + BASE_STEP_MS


def load_frames(
    conn: sqlite3.Connection,
    venue: str,
    symbol: str,
    timeframes: Iterable[str],
    start_ms: int,
    end_ms: int,
    *,
    on_gap: Literal["raise", "allow"] = "raise",
) -> FrameCache:
    """
    Carga 1m desde `floor_to_bucket(start_ms, timeframes)` hasta `end_ms`
    (exclusivo) y prepara los timeframes pedidos (D5).

    El inicio se alinea hacia abajo al bucket del timeframe mas grueso pedido:
    asi su primer bucket no se descarta por parcial. Los huecos se buscan en
    ese rango alineado, que es el que se lee.

    `on_gap="raise"` lanza `GapError` con la lista de huecos: acortar el rango
    es decision del research, no del store. `"allow"` devuelve el cache con
    los huecos en `FrameCache.gaps`; los buckets incompletos se ven en `n_base`.

    El cache trae ademas el OHLCV entero de 1m (`FrameCache.exact`), de la misma
    lectura. `exact(tf)` se agrega cuando se pide, no aca: un volumen que
    desborda en un timeframe que nadie pide exacto no corta la carga.
    """
    if on_gap not in ("raise", "allow"):
        raise ValueError(f"on_gap invalido: {on_gap!r}")
    timeframes = list(timeframes)
    for tf in timeframes:
        _resampleable(tf)  # antes de alinear: un timeframe invalido falla por lo que es, no como hueco
    start_ms = floor_to_bucket(start_ms, timeframes)
    # Una sola lectura: el frame float y el OHLCV entero salen del mismo arreglo (D5).
    ts, values = _read_array(conn, venue, symbol, start_ms, end_ms)
    index = _candle_index(ts)
    base = _float_frame(index, values)
    gaps = find_gaps(_index_ms(base.index).to_numpy(), BASE_STEP_MS, start_ms=start_ms, end_ms=end_ms)
    if gaps and on_gap == "raise":
        raise GapError(gaps, f"{venue} {symbol}: {len(gaps)} huecos en el rango pedido")
    cache = FrameCache(base, gaps=gaps, exact_base=_exact_frame(index, values))
    for tf in timeframes:
        cache.get(tf)  # valida el timeframe y resamplea ahora, no en el hot path
    return cache
