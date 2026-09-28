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
"""

from __future__ import annotations

import sqlite3
from collections.abc import Iterable, Sequence
from typing import Literal

import pandas as pd

from sr_aurum.data.candles import read_candles
from sr_aurum.data.gaps import Gap, GapError, find_gaps
from sr_aurum.data.timeframes import BASE_TF, TIMEFRAMES, Timeframe, floor_to_bucket, timeframe_ms

_STEP_MS = timeframe_ms(BASE_TF)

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
    if len(ms) and (ms % _STEP_MS != 0).any():
        raise ValueError("el frame base tiene timestamps fuera de la grilla de 1m")
    missing = [c for c in _REQUIRED if c not in df.columns]
    if missing:
        raise ValueError(f"faltan columnas en el frame base: {missing}")
    unknown = [c for c in df.columns if c not in _AGG]
    if unknown:
        raise ValueError(f"columnas sin agregacion conocida: {unknown}")


def _resampleable(tf: str) -> Timeframe:
    if tf not in TIMEFRAMES:
        raise KeyError(f"Timeframe desconocido: {tf!r}. Validos: {list(TIMEFRAMES)}.")
    spec = TIMEFRAMES[tf]
    if not spec.resample_ok:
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
    assert dur is not None  # resample_ok implica duracion fija
    ms = _index_ms(df_base.index)
    first, last = int(ms[0]), int(ms[-1])
    if first % dur != 0:
        out = out.iloc[1:]
    if (last + _STEP_MS) % dur != 0:
        out = out.iloc[:-1]
    return out


class FrameCache:
    """
    Frames por timeframe para una corrida (D4).

    Resamplea cada timeframe una sola vez y entrega copias superficiales:
    `populate_indicators` agrega columnas al frame que recibe, y sin la copia
    contaminaria el cache para la combinacion siguiente de un sweep. Es un
    objeto que se pasa por parametro, no un global de proceso.
    """

    def __init__(self, base: pd.DataFrame, *, gaps: Sequence[Gap] = ()) -> None:
        _check_base(base)
        self._base = base
        self._by_tf: dict[str, pd.DataFrame] = {}
        self.gaps: list[Gap] = list(gaps)

    def get(self, tf: str) -> pd.DataFrame:
        if tf not in self._by_tf:
            self._by_tf[tf] = resample(self._base, tf)
        return self._by_tf[tf].copy(deep=False)

    def frames(self, timeframes: Iterable[str]) -> dict[str, pd.DataFrame]:
        """Lo que esperan `populate_indicators` y `evaluate_tree`."""
        return {tf: self.get(tf) for tf in timeframes}

    @property
    def base_range(self) -> tuple[int, int]:
        """`[primera, ultima + 1m)` en ms de las velas base cargadas."""
        if self._base.empty:
            raise ValueError("FrameCache sin velas base")
        ms = _index_ms(self._base.index)
        return int(ms[0]), int(ms[-1]) + _STEP_MS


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
    """
    if on_gap not in ("raise", "allow"):
        raise ValueError(f"on_gap invalido: {on_gap!r}")
    timeframes = list(timeframes)
    for tf in timeframes:
        _resampleable(tf)  # antes de alinear: un timeframe invalido falla por lo que es, no como hueco
    start_ms = floor_to_bucket(start_ms, timeframes)
    base = read_candles(conn, venue, symbol, start_ms, end_ms)
    gaps = find_gaps(_index_ms(base.index).to_numpy(), _STEP_MS, start_ms=start_ms, end_ms=end_ms)
    if gaps and on_gap == "raise":
        raise GapError(gaps, f"{venue} {symbol}: {len(gaps)} huecos en el rango pedido")
    cache = FrameCache(base, gaps=gaps)
    for tf in timeframes:
        cache.get(tf)  # valida el timeframe y resamplea ahora, no en el hot path
    return cache
