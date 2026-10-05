"""
Genera los recortes reales de los peores inicios de warmup (paso 17).

No es un test. Se corre a mano, en una maquina con el store sincronizado:

    python tests/fixtures/binance/make_warmup_fixtures.py

Entrada: `data/market.db`, abierto SOLO en lectura (`mode=ro`). Ningun codigo
de aca toca la red ni escribe bajo `data/`.

Salida, versionada en este directorio:
- `warmup-<venue>-<SYMBOL>-<tf>-<fecha del peor s>.csv`: velas del timeframe
  resampleadas desde 1m con `load_frames(..., on_gap="allow")`, como las ve el
  research. Columnas `open_time,open,high,low,close,volume` (las primeras de
  `BTCUSDT-1h-reference.csv`; el store no guarda el resto). Los `float` se
  escriben con `repr`: se leen exactos con `float_precision="round_trip"`.
- `warmup_sources.json`: por archivo, venue, simbolo, timeframe, rango de
  `open_time` (inclusivo), filas, velas incompletas (`n_base` menor al
  esperado, por huecos del store), los peores inicios que fija y el sha256 del
  CSV.

Cada recorte arranca `LEAD` velas antes del peor inicio `s` medido con la serie
completa (o en el inicio de la serie, si `s < LEAD`) y termina `TAIL` velas
despues de `s + need`. Con `LEAD = 600` el calculo sobre el recorte ya coincide
con el de la serie completa cuando llega a `s` (ningun inicio pide mas de 275
velas), asi que la necesidad medida sobre el recorte es la de la serie
completa. `tests/test_warmup_sufficiency.py` la re-mide en cada corrida (con
`need` alcanza, con `need - 1` falla). La medicion de la serie completa esta
en `docs/research/REFERENCIA_INDICADORES.md`, seccion "Warmup medido con el
store real (paso 17)".
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
from pathlib import Path

import pandas as pd

from sr_aurum.data.resample import load_frames

REPO = Path(__file__).resolve().parents[3]
DB = REPO / "data" / "market.db"
OUT = Path(__file__).resolve().parent

LEAD = 600
TAIL = 400
STEP_MS = {"1h": 3_600_000, "4h": 14_400_000, "1d": 86_400_000}
EXPECTED_BASE = {"1h": 60, "4h": 240, "1d": 1440}

# (venue, simbolo, timeframe, primer open_time, ultimo open_time, [(kind, open_time del peor s, need)])
# Los rangos salen de LEAD/TAIL alrededor de los peores inicios medidos.
FIXTURES = [
    (
        "usdm_perp",
        "SOLUSDT",
        "4h",
        "2022-09-01 00:00",
        "2023-01-28 12:00",
        [("ema", "2022-11-06 08:00", 100)],
    ),
    ("spot", "XRPUSDT", "1d", "2023-05-23 00:00", "2026-08-11 00:00", [("macd", "2025-01-12 00:00", 177)]),
    ("spot", "BTCUSDT", "4h", "2019-07-16 20:00", "2020-01-28 00:00", [("rsi", "2019-10-25 00:00", 171)]),
    (
        "spot",
        "PAXGUSDT",
        "1h",
        "2024-03-19 19:00",
        "2024-05-08 15:00",
        [("atr", "2024-04-13 19:00", 165), ("srsi", "2024-04-13 20:00", 196)],
    ),
    ("spot", "PAXGUSDT", "1h", "2025-09-22 08:00", "2025-11-11 17:00", [("adx", "2025-10-17 08:00", 210)]),
    (
        "usdm_perp",
        "ETHUSDT",
        "1h",
        "2022-05-20 01:00",
        "2022-07-12 03:00",
        [("psar", "2022-06-14 01:00", 275)],
    ),
]


def _ms(text: str) -> int:
    return int(pd.Timestamp(text, tz="UTC").value // 1_000_000)


def main() -> None:
    conn = sqlite3.connect(f"file:{DB.as_posix()}?mode=ro", uri=True)
    sources = {}
    for venue, symbol, tf, first, last, cases in FIXTURES:
        step = STEP_MS[tf]
        a, b = _ms(first), _ms(last)
        # Un bucket de mas a cada lado: el borde del rango no decide si el bucket es parcial.
        frame = load_frames(conn, venue, symbol, [tf], a - step, b + 2 * step, on_gap="allow").get(tf)
        lo, hi = pd.Timestamp(a, unit="ms", tz="UTC"), pd.Timestamp(b, unit="ms", tz="UTC")
        frame = frame[(frame.index >= lo) & (frame.index <= hi)]
        out = pd.DataFrame({"open_time": frame.index.as_unit("ms").asi8.astype("int64")})
        for col in ("open", "high", "low", "close", "volume"):
            out[col] = frame[col].to_numpy(dtype=float)
        name = f"warmup-{venue}-{symbol}-{tf}-{cases[0][1][:10]}.csv"
        path = OUT / name
        path.write_bytes(out.to_csv(index=False, lineterminator="\n").encode("ascii"))
        starts = []
        for kind, when, need in cases:
            s = int(out.index[out["open_time"] == _ms(when)][0])
            starts.append({"kind": kind, "s": s, "open_time": when, "need": need})
        sources[name] = {
            "venue": venue,
            "symbol": symbol,
            "timeframe": tf,
            "first_open_time": first,
            "last_open_time": last,
            "rows": len(out),
            "incomplete_bars": int((frame["n_base"] < EXPECTED_BASE[tf]).sum()),
            "worst_starts": starts,
            "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        }
        print(name, len(out), starts)
    (OUT / "warmup_sources.json").write_text(
        json.dumps(sources, indent=2) + "\n", encoding="utf-8", newline="\n"
    )


if __name__ == "__main__":
    main()
