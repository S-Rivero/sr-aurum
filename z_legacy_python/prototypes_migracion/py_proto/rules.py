"""Indicadores y arbol de reglas MTF vectorizados en Pandas/NumPy."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd


def apply_ewm(series: pd.Series, period: int, wilder: bool = False) -> pd.Series:
    values = series.to_numpy(dtype=float)
    valid = np.flatnonzero(~np.isnan(values))
    seeded = np.full(len(values), np.nan)
    if valid.size >= period:
        seed_at = valid[period - 1]
        seeded[seed_at] = values[valid[:period]].mean()
        seeded[seed_at + 1 :] = values[seed_at + 1 :]
    kwargs = {"com": period - 1} if wilder else {"span": period}
    return pd.Series(seeded, index=series.index).ewm(**kwargs, adjust=False).mean()


def calc_ema(close: pd.Series, period: int) -> pd.Series:
    return apply_ewm(close, period, wilder=False)


def calc_rsi(close: pd.Series, period: int) -> pd.Series:
    delta = close.diff()
    avg_gain = apply_ewm(delta.clip(lower=0), period, wilder=True).to_numpy()
    avg_loss = apply_ewm(-delta.clip(upper=0), period, wilder=True).to_numpy()
    rsi = np.full(len(close), np.nan)
    mask = avg_loss > 0
    rsi[mask] = 100.0 - (100.0 / (1.0 + avg_gain[mask] / avg_loss[mask]))
    rsi[(avg_loss == 0) & (avg_gain > 0)] = 100.0
    return pd.Series(rsi, index=close.index)


def cross_above(s1: pd.Series, s2: pd.Series) -> pd.Series:
    v1, v2 = s1.to_numpy(), s2.to_numpy()
    out = np.zeros(len(v1), dtype=bool)
    out[1:] = (v1[1:] > v2[1:]) & ~(v1[:-1] > v2[:-1])
    return pd.Series(out, index=s1.index)


def is_below(s: pd.Series, threshold: float) -> pd.Series:
    return pd.Series(s.to_numpy() < threshold, index=s.index)


def align_to_base(series: pd.Series, base_index: pd.Index, tf_dur_ms: int) -> pd.Series:
    available_at = series.index + pd.Timedelta(milliseconds=tf_dur_ms)
    return (
        pd.Series(series.to_numpy(), index=available_at)
        .reindex(base_index, method="ffill")
        .fillna(False)
        .astype(bool)
    )


@dataclass(frozen=True, slots=True)
class AndRule:
    children: list[object]

    def evaluate(self, dfs: dict[str, pd.DataFrame], base_tf: str) -> pd.Series:
        res = self.children[0].evaluate(dfs, base_tf)
        for c in self.children[1:]:
            res = res & c.evaluate(dfs, base_tf)
        return res


@dataclass(frozen=True, slots=True)
class RsiOversoldRule:
    timeframe: str
    col: str
    threshold: float
    tf_dur_ms: int = 3_600_000

    def evaluate(self, dfs: dict[str, pd.DataFrame], base_tf: str) -> pd.Series:
        raw = is_below(dfs[self.timeframe][self.col], self.threshold)
        return raw if self.timeframe == base_tf else align_to_base(raw, dfs[base_tf].index, self.tf_dur_ms)


@dataclass(frozen=True, slots=True)
class EmaCrossUpRule:
    timeframe: str
    col_fast: str
    col_slow: str
    tf_dur_ms: int = 4 * 3_600_000

    def evaluate(self, dfs: dict[str, pd.DataFrame], base_tf: str) -> pd.Series:
        df = dfs[self.timeframe]
        raw = cross_above(df[self.col_fast], df[self.col_slow])
        return raw if self.timeframe == base_tf else align_to_base(raw, dfs[base_tf].index, self.tf_dur_ms)
