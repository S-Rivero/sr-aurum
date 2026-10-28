from __future__ import annotations

import numpy as np
import pandas as pd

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
