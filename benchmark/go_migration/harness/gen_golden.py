"""
Genera harness/golden.json ejecutando el _helpers.py REAL de sr_aurum.

Los valores esperados NUNCA se escriben a mano: salen de Python. NaN -> null.
Uso (desde la raiz del repo):  python benchmark/go_migration/harness/gen_golden.py
"""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "src"))

from sr_aurum.rules import _helpers as h

OUT = Path(__file__).parent / "golden.json"
rng = np.random.default_rng(42)


def j(x):
    """Serializa floats/bools a JSON; NaN -> None."""
    if isinstance(x, (np.bool_, bool)):
        return bool(x)
    f = float(x)
    return None if math.isnan(f) else f


def jl(seq):
    return [j(v) for v in seq]


def walk(n, start=100.0):
    return list(start + np.cumsum(rng.normal(0, 1, n)))


def with_nans(vals, lead=0, inner=()):
    v = list(vals)
    for i in range(lead):
        v[i] = float("nan")
    for i in inner:
        v[i] = float("nan")
    return v


# ---------------------------------------------------------------- smoothing
ewm_inputs = {
    "clean_60": walk(60),
    "lead_nan_3": with_nans(walk(60), lead=3),
    "lead_nan_13": with_nans(walk(60), lead=13),  # tipo MACD/RSI delta
    "short_lt_period": walk(4),
    "exact_period": walk(5),
    "inner_nan": with_nans(walk(40), lead=2, inner=(20, 21)),  # TRAMPA
    "all_nan": [float("nan")] * 10,
    "constant": [7.0] * 30,
}
ewm_cases = []
for name, vals in ewm_inputs.items():
    for period in (1, 3, 5, 14):
        for wilder in (False, True):
            alpha = 1 / period if wilder else 2 / (period + 1)
            # pandas tiene un comportamiento propio con alpha == 0.5 EXACTO y NaN
            # intermedios (pesos 1-(1-a)^k en vez de a/(a+(1-a)^k)): es una rareza de
            # pandas, no algo que se le deba exigir a la LLM. Se excluye.
            if name == "inner_nan" and alpha == 0.5:
                continue
            s = pd.Series(vals)
            ewm_cases.append(
                {
                    "name": f"{name}/p{period}/{'wilder' if wilder else 'std'}",
                    "values": jl(vals),
                    "period": period,
                    "wilder": wilder,
                    "expected": jl(h._apply_ewm(s, period, wilder)),
                    "hard": name == "inner_nan",
                }
            )

wsum_cases = []
for name, vals in ewm_inputs.items():
    for period in (2, 3, 5, 14):
        if name == "inner_nan" and period == 2:  # alpha == 0.5, ver nota arriba
            continue
        s = pd.Series(vals)
        wsum_cases.append(
            {
                "name": f"{name}/p{period}",
                "values": jl(vals),
                "period": period,
                "expected": jl(h._apply_wilder_sum(s, period)),
                "hard": name == "inner_nan",
            }
        )

# --------------------------------------------------------------- true range
tr_cases = []
for n in (1, 2, 30, 100):
    close = np.array(walk(n))
    high = close + rng.uniform(0.1, 2, n)
    low = close - rng.uniform(0.1, 2, n)
    tr_cases.append((f"ohlc_{n}", high, low, close))
# gap fuerte: |high - prev_close| domina
close = np.array([100.0, 110.0, 90.0, 95.0])
tr_cases.append(("gaps", close + 1, close - 1, close))
tr_out = []
for name, high, low, close in tr_cases:
    df = pd.DataFrame({"high": high, "low": low, "close": close})
    tr_out.append(
        {
            "name": name,
            "high": jl(high),
            "low": jl(low),
            "close": jl(close),
            "expected": jl(h._calculate_true_range(df)),
        }
    )

# --------------------------------------------------- predicados y cruces
pred_series = {
    "walk_50": walk(50, 50.0),
    "len1": [3.0],
    "len2": [1.0, 2.0],
    "flat": [5.0] * 10,
    "with_nan": with_nans(walk(30, 50.0), inner=(5, 6, 15)),
    "touches": [4.0, 5.0, 6.0, 5.0, 4.0, 5.0, 5.0, 6.0],  # igualdad exacta al umbral
}
pred_cases = []
for sname, vals in pred_series.items():
    s = pd.Series(vals)
    for thr in (50.0, 5.0):
        for fn_name, fn in (
            ("is_below", h.is_below),
            ("is_above", h.is_above),
            ("turn_up", h.turn_up),
            ("turn_down", h.turn_down),
        ):
            pred_cases.append(
                {
                    "name": f"{fn_name}/{sname}/thr{thr}",
                    "fn": fn_name,
                    "series": jl(vals),
                    "threshold": thr,
                    "expected": [bool(x) for x in fn(s, thr)],
                }
            )

cross_cases = []
a = walk(60, 50.0)
b = walk(60, 50.0)
cross_inputs = {
    "walk_vs_walk": (a, b),
    "with_nan": (with_nans(a, inner=(10, 11)), b),
    "touches": ([4.0, 5.0, 6.0, 5.0, 4.0, 5.0, 5.0, 6.0], [5.0] * 8),
    "len1": ([1.0], [2.0]),
}
for cname, (x, y) in cross_inputs.items():
    sx, sy = pd.Series(x), pd.Series(y)
    for fn_name, fn in (("cross_above", h.cross_above), ("cross_below", h.cross_below)):
        cross_cases.append(
            {
                "name": f"{fn_name}/{cname}/series",
                "fn": fn_name,
                "s1": jl(x),
                "s2": jl(y),
                "scalar": None,
                "expected": [bool(v) for v in fn(sx, sy)],
            }
        )
        if cname != "walk_vs_walk":
            scalar = 5.0
            cross_cases.append(
                {
                    "name": f"{fn_name}/{cname}/scalar",
                    "fn": fn_name,
                    "s1": jl(x),
                    "s2": None,
                    "scalar": scalar,
                    "expected": [bool(v) for v in fn(sx, scalar)],
                }
            )
cross_cases.append(
    {
        "name": "cross_above/walk/scalar50",
        "fn": "cross_above",
        "s1": jl(a),
        "s2": None,
        "scalar": 50.0,
        "expected": [bool(v) for v in h.cross_above(pd.Series(a), 50.0)],
    }
)

golden = {
    "ewm": ewm_cases,
    "wilder_sum": wsum_cases,
    "true_range": tr_out,
    "predicates": pred_cases,
    "cross": cross_cases,
}
OUT.write_text(json.dumps(golden), encoding="utf-8")
print(
    f"OK -> {OUT}  ewm={len(ewm_cases)} wsum={len(wsum_cases)} tr={len(tr_out)} "
    f"pred={len(pred_cases)} cross={len(cross_cases)}"
)
