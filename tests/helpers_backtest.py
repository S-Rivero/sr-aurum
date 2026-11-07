"""
Helpers de tests del backtest: velas sinteticas y trades que cumplen el
contrato de `sr_aurum.backtest.position` (seccion 2.1 del diseño del
exploratorio).

Todo trade armado a mano en un test sale de `make_trade` o pasa por
`validate_trade`. Este archivo se congela al cerrar la tanda 0: lo usan el
motor (`test_backtest.py`) y las metricas (`test_backtest_metrics.py`). Unica
excepcion (paso 9e, B1, aprobada por Santi): lo que depende del motivo de
salida sale de `REASONS` y `exit_fill_time` de `position.py`, sin tablas propias.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence

import numpy as np
import pandas as pd

from sr_aurum.backtest.position import (
    REASONS,
    SIDES,
    Side,
    exit_fill_time,
    funding_path,
    validate_trade,
)


def synthetic_ohlcv(
    closes: Sequence[float],
    *,
    opens: Sequence[float] | None = None,
    highs: Sequence[float] | None = None,
    lows: Sequence[float] | None = None,
    start: str | pd.Timestamp = "2024-01-01",
    freq: str = "1h",
    tz: str | None = "UTC",
    volume: float = 1000.0,
) -> pd.DataFrame:
    """
    Velas OHLCV `float64` con `DatetimeIndex` etiquetado por apertura (UTC por
    defecto, como el store).

    Sin `opens`, cada vela abre en el cierre de la anterior (la primera, en su
    propio cierre). Sin `highs` / `lows`, el maximo y el minimo de apertura y
    cierre. Una vela con `high` debajo del cuerpo o `low` encima es
    `ValueError`: el helper solo arma velas posibles.
    """
    close = np.asarray(closes, dtype=np.float64)
    n = len(close)
    if n == 0:
        raise ValueError("synthetic_ohlcv necesita al menos un cierre")
    if opens is None:
        open_ = np.concatenate(([close[0]], close[:-1]))
    else:
        open_ = np.asarray(opens, dtype=np.float64)
    high = np.maximum(open_, close) if highs is None else np.asarray(highs, dtype=np.float64)
    low = np.minimum(open_, close) if lows is None else np.asarray(lows, dtype=np.float64)
    for name, column in (("opens", open_), ("highs", high), ("lows", low)):
        if len(column) != n:
            raise ValueError(f"{name} tiene {len(column)} valores para {n} cierres")
    if (high < np.maximum(open_, close)).any() or (low > np.minimum(open_, close)).any():
        raise ValueError("vela imposible: high o low no envuelven a la apertura y el cierre")
    if (low <= 0).any():
        raise ValueError("los precios tienen que ser positivos")

    index = pd.date_range(start, periods=n, freq=freq, tz=tz)
    return pd.DataFrame(
        {"open": open_, "high": high, "low": low, "close": close, "volume": float(volume)},
        index=index,
        dtype=np.float64,
    )


def funding_events(rates: Mapping[str | pd.Timestamp, float], *, tz: str | None = "UTC") -> pd.Series:
    """
    Serie de funding como la espera `funding_path`: tasas `float64` (fraccion;
    positiva = paga el largo) indexadas por su timestamp real. Vacia si
    `rates` esta vacio.
    """
    index = (
        pd.DatetimeIndex([pd.Timestamp(t) for t in rates], tz=tz) if rates else pd.DatetimeIndex([], tz=tz)
    )
    return pd.Series(list(rates.values()), index=index, dtype=np.float64, name="rate")


def _candle_position(ohlc: pd.DataFrame, at: int | pd.Timestamp) -> int:
    if isinstance(at, pd.Timestamp):
        return int(ohlc.index.get_loc(at))
    position = int(at)
    if position < 0:
        position += len(ohlc)
    if not 0 <= position < len(ohlc):
        raise ValueError(f"la vela {at} esta fuera de las {len(ohlc)} velas")
    return position


def _candle_length(ohlc: pd.DataFrame, candle: str | pd.Timedelta | None) -> pd.Timedelta:
    if candle is not None:
        return pd.Timedelta(candle)
    if ohlc.index.freq is not None:
        return pd.Timedelta(ohlc.index.freq)
    if len(ohlc) > 1:
        return pd.Timedelta(np.diff(ohlc.index.asi8).min(), unit="ns")
    raise ValueError("no se puede inferir la duracion de la vela: pasar `candle`")


def make_trade(
    side: str | Side,
    ohlc: pd.DataFrame,
    entry_at: int | pd.Timestamp,
    exit_at: int | pd.Timestamp,
    *,
    reason: str = "signal",
    exit_price: float | None = None,
    funding: pd.Series | None = None,
    candle: str | pd.Timedelta | None = None,
) -> dict:
    """
    Arma un trade que cumple el contrato y lo pasa por `validate_trade`.

    side       : "long", "short" o un `Side`.
    ohlc       : velas base (las de `synthetic_ohlcv`, o cualquier frame con
                 open/high/low/close y etiquetas de apertura).
    entry_at   : vela de entrada, por posicion (int) o etiqueta. El fill de
                 entrada es su apertura, siempre (M1).
    exit_at    : vela de salida, por posicion o etiqueta.
    reason     : `signal` o `flip` (fill en la apertura de `exit_at`, que tiene
                 que ser posterior a la de entrada), `sl`, `tp` o `liq` (fill
                 dentro de la vela: `exit_price` es obligatorio) o `end` (fill
                 al cierre de `exit_at`).
    exit_price : por defecto, la apertura (`signal`, `flip`) o el cierre
                 (`end`) de la vela de salida; con esas razones, otro valor es
                 `ValueError`.
    funding    : eventos de funding (ver `funding_events`); None = ninguno.
    candle     : duracion de la vela base, para fechar al cierre los fills
                 `sl`, `tp`, `liq` y `end`. Por defecto se infiere del indice.

    El camino sale de las velas: `close` es el cierre (en la ultima fila,
    `exit_price`), `adverse` y `favorable` las columnas del `Side`, con la
    ultima fila segun `reason` (2.1), y `funding` de `funding_path` con la
    hora de fill de entrada y de salida.
    """
    side = SIDES[side] if isinstance(side, str) else side
    exit_reason = REASONS.get(reason)
    if exit_reason is None:
        raise ValueError(f"reason invalido: {reason!r}")
    start = _candle_position(ohlc, entry_at)
    stop = _candle_position(ohlc, exit_at)
    if stop < start:
        raise ValueError("la vela de salida es anterior a la de entrada")
    if exit_reason.fills_at_open and stop == start:
        raise ValueError(f"{reason!r} sale en la apertura de una vela posterior a la de entrada")

    rows = ohlc.iloc[start : stop + 1]
    labels = rows.index
    entry_price = float(rows["open"].iloc[0])
    last = rows.iloc[-1]
    # El fill de salida: la apertura si el motivo llena en la apertura; el
    # cierre con `end`; dentro de la vela (`sl`, `tp`, `liq`), el que se pasa.
    if exit_reason.fills_at_open:
        natural = float(last["open"])
    elif reason == "end":
        natural = float(last["close"])
    else:
        if exit_price is None:
            raise ValueError(f"{reason!r} necesita exit_price (el fill dentro de la vela)")
        natural = float(exit_price)
    if exit_price is not None and float(exit_price) != natural:
        raise ValueError(f"con {reason!r} el fill de salida es {natural}, no {exit_price}")
    exit_price = natural

    close = rows["close"].to_numpy(dtype=np.float64).copy()
    adverse = rows[side.adverse].to_numpy(dtype=np.float64).copy()
    favorable = rows[side.favorable].to_numpy(dtype=np.float64).copy()
    close[-1] = exit_price
    if "adverse" not in exit_reason.last_row_extreme:
        adverse[-1] = exit_price
    if "favorable" not in exit_reason.last_row_extreme:
        favorable[-1] = exit_price

    t_in = labels[0]
    t_out = exit_fill_time({"exit_time": labels[-1], "reason": reason}, _candle_length(ohlc, candle))
    if funding is None:
        funding = funding_events({}, tz=None if labels.tz is None else str(labels.tz))
    accumulated = funding_path(
        funding, labels, rows["open"].to_numpy(dtype=np.float64), entry_price, t_in, t_out
    )

    path = pd.DataFrame(
        {"close": close, "adverse": adverse, "favorable": favorable, "funding": accumulated},
        index=labels,
        dtype=np.float64,
    )
    s = side.sign
    trade = {
        "side": side.name,
        "entry_time": labels[0],
        "exit_time": labels[-1],
        "entry_price": entry_price,
        "exit_price": exit_price,
        "gross_pct": float(s * (exit_price / entry_price - 1.0)),
        "funding_pct": float(s * accumulated[-1]),
        "reason": reason,
        "path": path,
    }
    validate_trade(trade)
    return trade
