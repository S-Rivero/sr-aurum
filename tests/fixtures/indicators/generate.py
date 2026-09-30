"""
Genera los fixtures de paridad (`tests/fixtures/indicators/<kind>.csv`).

No es un test. Se corre a mano:

    .venv/Scripts/python.exe tests/fixtures/indicators/generate.py ema rsi
    .venv/Scripts/python.exe tests/fixtures/indicators/generate.py --check

Entrada: `ohlcv.csv` (el OHLCV sintetico congelado, no se regenera aca).
Salida: un CSV por kind con la salida de `INDICATOR_CALC_CATALOG[kind]` sobre
ese OHLCV, con el spec canonico de `INDICATOR_SPECS` (`tests/conftest.py`).
Formato: `%.17g` (round trip exacto de un `float64`), NaN como celda vacia,
finales de linea `\\n`. Es el formato de los CSV originales de la Fase 0: con
el codigo de ese momento, este script los reproduce byte a byte.

CUANDO SE CORRE (CLAUDE.md seccion 4, diseño 5.4)
-------------------------------------------------
Estos CSV NO son fuente de verdad: congelan la salida actual para que un
cambio no pase desapercibido. Se regenera un kind solo DESPUES de que su
`_calc_*` pase la referencia externa (`tests/test_indicator_reference.py`),
nunca antes ni "para que pase la paridad". El commit anota cuanto cambio.

Sin kinds ni `--all` no escribe nada. `--check` no escribe: lista, por kind y
rol, la max abs diff entre el CSV versionado y la salida actual, y si cambio
el patron de NaN.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd

REPO = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO))

import sr_aurum.rules  # noqa: E402, F401  -- auto-registro
from sr_aurum.rules.rule_classes import INDICATOR_CALC_CATALOG  # noqa: E402
from tests.conftest import FIXTURES, INDICATOR_SPECS, load_ohlcv  # noqa: E402

FLOAT_FORMAT = "%.17g"


def compute(kind: str) -> pd.DataFrame:
    """La salida actual del kind sobre el OHLCV sintetico, con el spec canonico."""
    ohlcv = load_ohlcv()
    spec = {**INDICATOR_SPECS[kind], "kind": kind, "timeframe": "1h"}
    result = INDICATOR_CALC_CATALOG[kind](ohlcv.copy(), spec)
    return pd.DataFrame({rol: np.asarray(s, dtype=float) for rol, s in result.items()}, index=ohlcv.index)


def write(kind: str) -> Path:
    path = FIXTURES / f"{kind}.csv"
    text = compute(kind).to_csv(float_format=FLOAT_FORMAT, lineterminator="\n")
    path.write_bytes(text.encode("ascii"))
    return path


def check(kind: str) -> list[str]:
    """Una linea por rol: max abs diff contra el CSV versionado y cambios en el patron de NaN."""
    old = pd.read_csv(FIXTURES / f"{kind}.csv", index_col="timestamp", float_precision="round_trip")
    new = compute(kind)
    lines = []
    for rol in new.columns:
        if rol not in old.columns:
            lines.append(f"{kind}.{rol}: rol nuevo")
            continue
        a, b = old[rol].to_numpy(dtype=float), new[rol].to_numpy(dtype=float)
        both = np.isfinite(a) & np.isfinite(b)
        diff = float(np.abs(a[both] - b[both]).max()) if both.any() else 0.0
        nan_changed = int((np.isnan(a) != np.isnan(b)).sum())
        lines.append(f"{kind}.{rol}: max abs diff={diff:.6g}, celdas con NaN distinto={nan_changed}")
    return lines


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[1])
    parser.add_argument("kinds", nargs="*", help="kinds a regenerar")
    parser.add_argument("--all", action="store_true", help="regenerar todos los kinds")
    parser.add_argument("--check", action="store_true", help="solo comparar, no escribir")
    args = parser.parse_args(argv)

    kinds = sorted(INDICATOR_SPECS) if (args.all or (args.check and not args.kinds)) else args.kinds
    unknown = set(kinds) - set(INDICATOR_SPECS)
    if unknown:
        parser.error(f"kinds desconocidos: {sorted(unknown)}")
    if not kinds:
        parser.error("indicar kinds o --all")
    for kind in kinds:
        if args.check:
            print("\n".join(check(kind)))
        else:
            print(f"escrito {write(kind).relative_to(REPO)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
