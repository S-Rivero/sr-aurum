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
    EMA estandar (wilder=False) o suavizado de Wilder (wilder=True).

    NOTA (deuda conocida): usa adjust=False y arranca la recursion en el primer
    valor. TradingView y talib siembran el primer valor con una SMA del periodo.
    La diferencia se diluye pero no es cero. Pendiente de verificar contra
    referencia externa en Fase 1 — ver CLAUDE.md.
    """
    if wilder:
        return series.ewm(com=period - 1, min_periods=period, adjust=False).mean()
    return series.ewm(span=period, min_periods=period, adjust=False).mean()


def _calculate_true_range(df: pd.DataFrame) -> pd.Series:
    """True Range: max(high-low, |high-close_prev|, |low-close_prev|)."""
    prev_close = df["close"].shift(1)
    return pd.concat(
        [
            df["high"] - df["low"],
            (df["high"] - prev_close).abs(),
            (df["low"] - prev_close).abs(),
        ],
        axis=1,
    ).max(axis=1)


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
