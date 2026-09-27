"""
Genera el fixture del parser de Stooq desde el CSV real del oro.

No es un test. Se corre a mano, una vez, con el archivo bajado de Stooq en
`data/external/raw/stooq/xauusd_d.csv` (no se versiona):

    python tests/fixtures/external/make_stooq_fixture.py

Salida, versionada: `stooq_xauusd_sample.csv`, 30 filas copiadas como texto,
con la forma del archivo real: los 3 primeros puntos trimestrales (1793), los
4 ultimos mensuales antes del diario (1969) y las 23 primeras filas diarias
desde 1969-06-02. Sin columna Volume, como el original.
"""

from __future__ import annotations

from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
SRC = REPO / "data" / "external" / "raw" / "stooq" / "xauusd_d.csv"
OUT = Path(__file__).resolve().parent / "stooq_xauusd_sample.csv"
DAILY_SINCE = "1969-06-02"


def main() -> None:
    lines = SRC.read_text(encoding="utf-8").splitlines()
    header, rows = lines[0], lines[1:]
    i0 = next(i for i, r in enumerate(rows) if r.startswith(DAILY_SINCE))
    sample = rows[:3] + rows[i0 - 4 : i0] + rows[i0 : i0 + 23]
    OUT.write_text("\n".join([header, *sample]) + "\n", encoding="utf-8", newline="\n")
    print(f"{len(sample)} filas -> {OUT.name}")


if __name__ == "__main__":
    main()
