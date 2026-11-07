"""
Primitivas compartidas por los plugins de indicadores.

Todas son backward-looking por construccion: el valor en t depende solo de
[0..t]. Eso lo verifica tests/test_truncation_invariance.py de forma generica.
"""

from __future__ import annotations

import numpy as np
import pandas as pd


def _apply_ewm(series: pd.Series, period: int, wilder: bool = False) -> pd.Series:
    """
    EMA estandar (wilder=False, alpha = 2/(n+1)) o suavizado de Wilder
    (wilder=True, alpha = 1/n), sembrados con una SMA, como TA-Lib y TradingView.

    Siembra: el primer valor es la media simple de los primeros `period`
    valores validos (no NaN) de la serie, y queda en el indice del ultimo de
    ellos. Antes de ese indice, NaN. Desde ahi, la recursion
    `ema_t = alpha * x_t + (1 - alpha) * ema_{t-1}` (`adjust=False`).

    Los NaN iniciales se saltean (la linea del MACD o el delta del RSI arrancan
    con NaN): la ventana de la siembra empieza en el primer valor valido, como
    el wrapper de TA-Lib. Un NaN posterior a la siembra sigue la semantica de
    `ewm(adjust=False)` de pandas, igual que antes.

    Es causal: el valor en t depende solo de [0..t]. La siembra no corre el
    primer valor valido: cae en `first + period - 1` (diseño de Fase 1,
    seccion 10, punto 3). Por eso `min_periods` no se usa: sobre la serie
    sembrada, la siembra es la primera observacion.
    """
    values = series.to_numpy(dtype=float)
    valid = np.flatnonzero(~np.isnan(values))
    seeded = np.full(len(values), np.nan)
    if valid.size >= period:
        seed_at = valid[period - 1]
        seeded[seed_at] = values[valid[:period]].mean()
        seeded[seed_at + 1 :] = values[seed_at + 1 :]
    kwargs = {"com": period - 1} if wilder else {"span": period}
    return pd.Series(seeded, index=series.index, name=series.name).ewm(**kwargs, adjust=False).mean()


def _apply_wilder_sum(series: pd.Series, period: int) -> pd.Series:
    """
    Suavizado de Wilder sembrado con una SUMA, como el DM y el TR de TA-Lib
    (ADX, PLUS_DI, MINUS_DI).

    TA-Lib acumula la suma `S` de los primeros `period - 1` valores validos y
    recien en el siguiente aplica la recursion de Wilder en escala de suma,
    `S_t = S_{t-1} - S_{t-1} / n + x_t`. Aca se devuelve `S_t / n`, la misma
    serie en escala de promedio: desde ahi es `ewm(alpha=1/n, adjust=False)`,
    y el cociente DM/TR (que es lo que usa el DI) no depende de la escala.

    Distinto de `_apply_ewm(wilder=True)`, que siembra con la SMA de `period`
    valores: la serie empieza en el mismo indice (`first + period - 1`) pero
    con otro valor, y la diferencia decae como `(1 - 1/n)^k`. Los NaN
    iniciales se saltean como en `_apply_ewm`. Causal.
    """
    values = series.to_numpy(dtype=float)
    valid = np.flatnonzero(~np.isnan(values))
    seeded = np.full(len(values), np.nan)
    if valid.size >= period:
        seed_at = valid[period - 1]
        prior = values[valid[: period - 1]].sum() / period
        seeded[seed_at] = prior + (values[seed_at] - prior) / period
        seeded[seed_at + 1 :] = values[seed_at + 1 :]
    return pd.Series(seeded, index=series.index, name=series.name).ewm(com=period - 1, adjust=False).mean()


def _calculate_true_range(df: pd.DataFrame) -> pd.Series:
    """
    True Range: max(high-low, |high-close_prev|, |low-close_prev|).

    NaN en la primera vela: sin cierre previo no hay TR, como en TA-Lib. El
    ATR y el ADX siembran desde la segunda vela.
    """
    prev_close = df["close"].shift(1)
    tr = pd.concat(
        [
            df["high"] - df["low"],
            (df["high"] - prev_close).abs(),
            (df["low"] - prev_close).abs(),
        ],
        axis=1,
    ).max(axis=1)
    return tr.where(prev_close.notna())


def is_below(series: pd.Series, threshold: float) -> pd.Series:
    """True si la serie esta por debajo de un umbral."""
    return pd.Series(series.to_numpy() < threshold, index=series.index)


def is_above(series: pd.Series, threshold: float) -> pd.Series:
    """True si la serie esta por encima de un umbral."""
    return pd.Series(series.to_numpy() > threshold, index=series.index)


def turn_up(series: pd.Series, threshold: float) -> pd.Series:
    """True si la serie esta por debajo de un umbral y gira al alza."""
    val = series.to_numpy()
    out = np.empty(len(val), dtype=bool)
    out[0] = False
    out[1:] = (val[1:] < threshold) & (val[1:] > val[:-1])
    return pd.Series(out, index=series.index)


def turn_down(series: pd.Series, threshold: float) -> pd.Series:
    """True si la serie esta por encima de un umbral y gira a la baja."""
    val = series.to_numpy()
    out = np.empty(len(val), dtype=bool)
    out[0] = False
    out[1:] = (val[1:] > threshold) & (val[1:] < val[:-1])
    return pd.Series(out, index=series.index)


def _cross(s1: pd.Series, s2: pd.Series | float, op) -> pd.Series:
    """Cruce de s1 sobre s2 en la direccion de op (np.greater/np.less)."""
    val1 = s1.to_numpy()
    # Escalar o Series: broadcast a la forma de s1 y un unico camino de calculo.
    val2 = np.broadcast_to(s2.to_numpy() if isinstance(s2, pd.Series) else s2, val1.shape)

    out = np.empty(len(val1), dtype=bool)
    out[0] = False
    # ~op cubre el borde del cruce: ~(a > b) == a <= b, ~(a < b) == a >= b.
    out[1:] = op(val1[1:], val2[1:]) & ~op(val1[:-1], val2[:-1])
    return pd.Series(out, index=s1.index)


def cross_above(s1: pd.Series, s2: pd.Series | float) -> pd.Series:
    """True si s1 cruza por encima de s2 (soporta series y escalares)."""
    return _cross(s1, s2, np.greater)


def cross_below(s1: pd.Series, s2: pd.Series | float) -> pd.Series:
    """True si s1 cruza por debajo de s2 (soporta series y escalares)."""
    return _cross(s1, s2, np.less)
