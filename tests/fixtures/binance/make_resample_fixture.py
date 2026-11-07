"""
Genera el fixture del test F1.5 (resampleo contra Binance) desde dumps reales.

No es un test. Se corre a mano, una vez, en una maquina que tenga los zips:

    python tests/fixtures/binance/make_resample_fixture.py

Entrada: dumps diarios de spot BTCUSDT de Data Vision, 1m/1h/4h/1d, del
2024-03-14 al 2024-03-16, con sus `.CHECKSUM`, en
`data/raw/binance/spot/BTCUSDT/klines/`. Los baja una persona (ningun codigo
del repo toca la red para esto). URL de cada uno:
`https://data.binance.vision/data/spot/daily/klines/BTCUSDT/<tf>/BTCUSDT-<tf>-<dia>.zip`

Salida, versionada en este directorio:
- `BTCUSDT-1m-slice.csv`: 1m desde 2024-03-14 01:00 hasta 2024-03-16 01:00
  (exclusivo), 2880 velas. Arranca a las 01:00 a proposito: el primer bucket
  de 4h (00:00 del 14) y de 1d (el 14) queda parcial y el resampleo lo tiene
  que descartar.
- `BTCUSDT-{1h,4h,1d}-slice.csv`: las velas de Binance con apertura en
  `[2024-03-14 00:00, 2024-03-16 01:00)`.
- `sources.json`: nombre y sha256 de cada zip usado.

Las filas se copian como texto, sin parsear: el test las convierte con
`to_scaled`, asi que el fixture conserva los decimales exactos del dump.
"""

from __future__ import annotations

import csv
import hashlib
import io
import json
import zipfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
RAW = REPO / "data" / "raw" / "binance" / "spot" / "BTCUSDT" / "klines"
OUT = Path(__file__).resolve().parent

DAYS = ["2024-03-14", "2024-03-15", "2024-03-16"]
HEADER = [
    "open_time",
    "open",
    "high",
    "low",
    "close",
    "volume",
    "close_time",
    "quote_volume",
    "trades",
    "taker_buy_volume",
    "taker_buy_quote_volume",
    "ignore",
]
T_14_00 = 1_710_374_400_000  # 2024-03-14 00:00 UTC
T_14_01 = T_14_00 + 3_600_000
T_16_01 = T_14_00 + 2 * 86_400_000 + 3_600_000


def _verified_rows(zip_path: Path) -> list[list[str]]:
    expected = (zip_path.parent / (zip_path.name + ".CHECKSUM")).read_text().split()[0]
    got = hashlib.sha256(zip_path.read_bytes()).hexdigest()
    if got != expected:
        raise SystemExit(f"checksum distinto en {zip_path.name}: {got} != {expected}")
    with zipfile.ZipFile(zip_path) as zf:
        (name,) = zf.namelist()
        text = zf.read(name).decode("utf-8")
    rows = [r for r in csv.reader(io.StringIO(text)) if r]
    if rows and not rows[0][0].isdigit():
        rows = rows[1:]  # cabecera
    return rows


def main() -> None:
    sources = {}
    for tf, lo, hi in [("1m", T_14_01, T_16_01), ("1h", T_14_00, T_16_01), ("4h", T_14_00, T_16_01),
                       ("1d", T_14_00, T_16_01)]:  # fmt: skip
        rows: list[list[str]] = []
        for day in DAYS:
            zp = RAW / f"BTCUSDT-{tf}-{day}.zip"
            rows += _verified_rows(zp)
            sources[zp.name] = hashlib.sha256(zp.read_bytes()).hexdigest()
        rows = [r for r in rows if lo <= int(r[0]) < hi]
        with (OUT / f"BTCUSDT-{tf}-slice.csv").open("w", newline="", encoding="utf-8") as f:
            w = csv.writer(f, lineterminator="\n")
            w.writerow(HEADER)
            w.writerows(rows)
        print(f"{tf}: {len(rows)} filas")
    (OUT / "sources.json").write_text(json.dumps(sources, indent=2, sort_keys=True) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
