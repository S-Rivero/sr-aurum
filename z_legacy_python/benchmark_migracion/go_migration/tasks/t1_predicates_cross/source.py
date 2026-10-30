from __future__ import annotations

import numpy as np
import pandas as pd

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
