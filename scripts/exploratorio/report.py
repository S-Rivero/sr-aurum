"""
Reporte del exploratorio (paso 11b): centros y RESULTADO_EXPLORATORIO.md.

ALCANCE
-------
`docs/research/EXPLORATORIO_DISENO.md`: seccion 2.1 (extension para la tanda 2),
secciones 4, 5 y 7. Lee el registro (`docs/research/exploratorio/corridas.jsonl`)
y los trades de cada corrida (`.../trades/<run_id>.jsonl`). No abre `data/`, no
corre el motor y no calcula metricas: todo numero sale del registro.

SIN LOGICA DE DECISION
----------------------
El centro, las vecinas, los ejes inertes y la mediana de la vecindad salen de
`research/plateau.py`; los criterios y el tablero, de `evaluate_variant`; el
pase, de `variant_passes`; la prioridad, de `priority` y `family_priority`; las
chicas, de `evaluate_small`, y cuales tienen ventana operable, de
`Preregistro.small_windows` (paso 15b); "lado no medible", de `side_measurable`;
"pasaria sin funding", de `would_pass_without_funding`; la conclusion, de
`conclusion`.
El gate de cada ventana es la linea de benchmark con `gate: true`. Aca solo se
leen lineas, se arman los `inputs` de esas funciones y se escribe el resultado.

SUBCOMANDOS
-----------
    centros   Paso 14a. Elige el centro de cada (familia, variante) con las
              corridas de descubrimiento y escribe `centros.json`.
    reporte   Paso 16. Escribe `docs/research/RESULTADO_EXPLORATORIO.md`.
              Recalcula los centros y falla si difieren de `centros.json`
              (que se commitea antes de correr la verificacion).
    aprobadas --etapa {crossval,chicas}
              Paso 15. Escribe `aprobadas_<etapa>.json`, con la forma de
              `centros.json`: el centro de cada variante que sigue a esa etapa
              y null en las demas. Es lo que `run.py` recibe en `--centros`
              para la validacion cruzada y para las chicas. Sale del mismo
              estado de cada variante con el que `reporte` arma el tablero
              (`evaluate_states`): `crossval`, las de la familia del oro cuyo
              tablero cumple los otros cinco criterios; `chicas`, las que
              pasaron en las grandes (`decision.variant_passes`). Una variante
              todavia pendiente (le falta la validacion cruzada u otra
              corrida) es error: no se la da por aprobada ni por caida. Falla,
              como `reporte`, si los centros difieren de `centros.json`.

Las rutas son argumentos; los defaults son los de `docs/`. Lo que todavia no
existe (verificacion, chicas, validacion cruzada) figura en el reporte como "no
corrido" o "incompleto" en lugar de fallar; una conclusion con variantes sin
evaluar sale marcada como provisoria. Una chica sin ventana operable para el
centro de la variante (`Preregistro.small_windows`) no se puede correr y no
espera ninguna linea: va a `evaluate_small` como `None` y figura "no medible",
con su motivo (paso 15b).

LO QUE ESTE SCRIPT ASUME DEL REGISTRO (el contrato de 2.1 no lo fija)
---------------------------------------------------------------------
- Encadenado: cada linea trae `hash_anterior`, el sha256 (hexadecimal) del
  texto de la linea anterior, sin el salto de linea. La primera lleva null, ""
  o 64 ceros. Si el runner usa otro campo u otro hash, se cambia `CHAIN_FIELD`
  y `chain_hash`, que son lo unico que lo sabe.
- Una linea `anulacion` lleva el `run_id` de la corrida que anula y el motivo
  en `nota`. Se descartan las lineas de fin de esa corrida.
- Las lineas de benchmark traen `familia` e `instrumento` (la ventana exacta de
  cada (familia, instrumento, tramo), seccion 4); la de solo el filtro puede
  traer `variante`.
- `metricas.<bloque>.n` cuenta los trades cerrados (sin los `end`) de ese bloque.
- `metricas.<bloque>.cagr_real` (retorno real, paso 11d) es opcional: una linea
  sin la clave (registros anteriores) o con null se muestra con "-". El reporte
  no lo calcula ni lo usa para decidir: lo muestra al lado de `cagr`.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import subprocess
import sys
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

from sr_aurum.backtest.metrics import shared_trades_fraction, trades_hash
from sr_aurum.research import decision, plateau
from sr_aurum.research.decision import (
    CROSSVAL_SERIES,
    CROSSVAL_VOTES,
    FAMILIAS,
    NO_CORRIDO,
    NO_PASA,
    PASA,
    VARIANTES,
    CriterionResult,
    SmallResult,
)
from sr_aurum.research.holdout import HOLDOUT_PATH, load_holdout
from sr_aurum.research.plateau import Cell
from sr_aurum.research.preregistro import Preregistro, load_preregistro

ROOT = Path(__file__).resolve().parents[2]
EXPLORATORIO = ROOT / "docs" / "research" / "exploratorio"
DEFAULT_REGISTRO = EXPLORATORIO / "corridas.jsonl"
DEFAULT_TRADES = EXPLORATORIO / "trades"
DEFAULT_CENTROS = EXPLORATORIO / "centros.json"
DEFAULT_PREREG = ROOT / "config" / "research" / "exploratorio.yaml"
DEFAULT_SALIDA = ROOT / "docs" / "research" / "RESULTADO_EXPLORATORIO.md"
CALIBRACION = EXPLORATORIO / "CALIBRACION.md"

# Encadenado del registro: lo unico que sabe como se calcula (ver el docstring).
CHAIN_FIELD = "hash_anterior"
ZERO_HASH = "0" * 64

STAGES = ("descubrimiento", "verificacion", "sensibilidad", "chicas", "crossval")
COUNTED_STAGES = ("descubrimiento", "verificacion", "chicas", "crossval")
# Las etapas que corren solo para las variantes aprobadas (paso 15), en ese orden.
APROBADAS_ETAPAS = ("crossval", "chicas")
BENCH_ORDER = ("50_50", "bh_oro", "bh_btc", "cripto_eq", "sp500", "letras", "trivial", "solo_filtro")
EQUITY_BLOCKS = ("total", "long", "short", "long_sin_funding")
FUNDING_FREE = "long_sin_funding"
# Retorno real (D1): la clave que escribe el runner al lado de `cagr`. Solo se muestra (columna
# "CAGR real", junto a "CAGR"); si la linea no la trae o es null, "-".
REAL_CAGR = "cagr_real"
REAL_CAGR_NOTE = '"CAGR real" es el CAGR deflactado con `CPIAUCSL`; "-" donde el registro no lo trae'
LABELS = {
    1: ("sharpe", "calmar", "timing"),
    2: ("calmar de la vecina exigida",),
    3: ("timing del centro", "timing de la mediana"),
    4: ("trades en descubrimiento", "trades en verificacion"),
    5: (
        "instrumentos que cumplen 1 a 3",
        "series: cuentan",
        "series: fraccion positiva",
        "votos: cuentan",
        "votos: fraccion positiva",
    ),
    6: ("costo de ruptura (bps por lado)",),
}


class Incompleto(ValueError):
    """Faltan corridas que el reporte espera todavia (no es un error del registro)."""


# ---------------------------------------------------------------------------
# Lectura del registro
# ---------------------------------------------------------------------------


def chain_hash(raw_line: str) -> str:
    """El hash que la linea siguiente lleva en `CHAIN_FIELD`."""
    return hashlib.sha256(raw_line.encode("utf-8")).hexdigest()


def read_registro(path: Path) -> tuple[list[dict], dict]:
    """
    Lineas de fin sin las corridas anuladas, y metadatos del registro.

    Verifica el encadenado de TODAS las lineas (inicio, fin y anulacion): si no
    cierra, `ValueError`. Metadatos: `lineas`, `ultimo_hash`, `anuladas` (con su
    motivo) y `sin_fin` (iniciadas, sin fin y sin anular: un crash o una
    corrida en curso).
    """
    raw = path.read_text(encoding="utf-8").split("\n")
    if raw and raw[-1] == "":
        raw.pop()
    parsed: list[dict] = []
    previous: str | None = None
    for number, text in enumerate(raw, start=1):
        if not text.strip():
            raise ValueError(f"{path}:{number}: linea vacia en el registro")
        try:
            obj = json.loads(text)
        except json.JSONDecodeError as e:
            raise ValueError(f"{path}:{number}: no es JSON: {e}") from None
        if not isinstance(obj, dict):
            raise ValueError(f"{path}:{number}: se espera un objeto JSON")
        got = obj.get(CHAIN_FIELD)
        if previous is None:
            if got not in (None, "", ZERO_HASH):
                raise ValueError(f"{path}:{number}: la primera linea trae {CHAIN_FIELD}={got!r}")
        elif got != chain_hash(previous):
            raise ValueError(f"{path}:{number}: el hash encadenado no cierra ({CHAIN_FIELD})")
        previous = text
        parsed.append(obj)

    started, ended, annulled = {}, {}, {}
    for number, obj in enumerate(parsed, start=1):
        event, run_id = obj.get("evento"), obj.get("run_id")
        if event not in ("inicio", "fin", "anulacion") or not isinstance(run_id, str) or not run_id:
            raise ValueError(f"{path}:{number}: evento o run_id invalido ({event!r}, {run_id!r})")
        target = {"inicio": started, "fin": ended, "anulacion": annulled}[event]
        if run_id in target:
            raise ValueError(f"{path}:{number}: {event} repetido para {run_id}")
        target[run_id] = obj
    unknown = sorted(set(annulled) - set(started) - set(ended))
    if unknown:
        raise ValueError(f"anulaciones de corridas que no existen: {unknown}")

    lines = [obj for run_id, obj in ended.items() if run_id not in annulled]
    meta = {
        "lineas": len(parsed),
        "ultimo_hash": chain_hash(previous) if previous is not None else None,
        "anuladas": [
            {
                "run_id": run_id,
                "motivo": str(a.get("nota") or ""),
                "etapa": (ended.get(run_id) or started.get(run_id) or {}).get("etapa"),
                "familia": (ended.get(run_id) or started.get(run_id) or {}).get("familia"),
                "variante": (ended.get(run_id) or started.get(run_id) or {}).get("variante"),
            }
            for run_id, a in annulled.items()
        ],
        "sin_fin": sorted(set(started) - set(ended) - set(annulled)),
    }
    return lines, meta


# ---------------------------------------------------------------------------
# Acceso a las lineas
# ---------------------------------------------------------------------------


def _tuple(value):
    return tuple(_tuple(v) for v in value) if isinstance(value, list | tuple) else value


def _need(line: dict, key: str):
    if key not in line:
        raise ValueError(f"{line.get('run_id', '?')}: falta el campo {key!r}")
    return line[key]


def _decode(value, where: str) -> float:
    """null es NaN; los infinitos del registro son strings ("-inf") o Infinity de JSON."""
    if value is None:
        return math.nan
    if isinstance(value, str):
        text = value.strip().lower().replace("infinity", "inf")
        if text in ("inf", "+inf", "-inf"):
            return float(text)
        raise ValueError(f"{where}: {value!r} no es un numero")
    if isinstance(value, bool) or not isinstance(value, int | float):
        raise ValueError(f"{where}: {value!r} no es un numero")
    return float(value)


def _block(line: dict, bloque: str) -> dict | None:
    metricas = _need(line, "metricas")
    if not isinstance(metricas, dict) or bloque not in metricas:
        raise ValueError(f"{line.get('run_id', '?')}: metricas sin el bloque {bloque!r}")
    return metricas[bloque]


def raw_metric(line: dict, bloque: str, campo: str) -> float:
    """El valor tal como esta en el registro; null es NaN (se muestra, no se usa para decidir)."""
    block = _block(line, bloque)
    if block is None:
        return math.nan
    if campo not in block:
        raise ValueError(f"{line.get('run_id', '?')}: metricas.{bloque} sin {campo!r}")
    return _decode(block[campo], f"{line.get('run_id', '?')} metricas.{bloque}.{campo}")


def metric(line: dict, bloque: str, campo: str) -> float:
    """Un valor que alimenta una decision: null o NaN es error con el run_id."""
    value = raw_metric(line, bloque, campo)
    if math.isnan(value):
        raise ValueError(f"{line.get('run_id', '?')}: metricas.{bloque}.{campo} es null o NaN")
    return value


def count(line: dict, bloque: str) -> int:
    value = metric(line, bloque, "n")
    if value != int(value) or value < 0:
        raise ValueError(f"{line.get('run_id', '?')}: metricas.{bloque}.n no es un conteo: {value!r}")
    return int(value)


def breakeven(line: dict, bloque: str) -> float:
    """Costo de ruptura. Sin trades no existe (null): vale 0.0 de relleno y el instrumento queda no "
    "medible."""
    if count(line, bloque) == 0 and math.isnan(raw_metric(line, bloque, "breakeven_cost")):
        return 0.0
    return metric(line, bloque, "breakeven_cost")


def opt(line: dict, bloque: str, campo: str) -> float | None:
    """Para mostrar: None si el bloque o el campo no existen o son null (se imprime "-")."""
    block = _block(line, bloque)
    if block is None or block.get(campo) is None:
        return None
    return _decode(block[campo], f"{line.get('run_id', '?')} metricas.{bloque}.{campo}")


def cell_of(line: dict, prereg: Preregistro) -> Cell:
    familia = _need(line, "familia")
    params = _need(line, "params")
    grid = prereg.grid(familia)
    if not isinstance(params, dict) or set(params) != set(grid):
        raise ValueError(
            f"{line['run_id']}: params {params!r} no son los parametros de {familia}: {list(grid)}"
        )
    cell = tuple(_tuple(params[name]) for name in grid)
    for value, (name, values) in zip(cell, grid.items(), strict=True):
        if value not in values:
            raise ValueError(f"{line['run_id']}: {name}={value!r} no es un valor de la grilla {values!r}")
    return cell


class _Index:
    """Las lineas de fin ordenadas por (etapa, familia, variante, celda, instrumento)."""

    def __init__(self, lines: list[dict], prereg: Preregistro) -> None:
        self.prereg = prereg
        self.runs: dict[tuple, dict] = {}
        self.benchmarks: list[dict] = []
        for line in lines:
            etapa = _need(line, "etapa")
            if etapa == "benchmark":
                self.benchmarks.append(line)
                continue
            if etapa not in STAGES:
                raise ValueError(f"{line.get('run_id', '?')}: etapa {etapa!r} no es una de {STAGES}")
            variante = _need(line, "variante")
            if variante not in VARIANTES:
                raise ValueError(f"{line['run_id']}: variante {variante!r} no es una de {VARIANTES}")
            key = (etapa, line["familia"], variante, cell_of(line, prereg), _need(line, "instrumento"))
            if key in self.runs:
                raise ValueError(
                    f"corrida repetida sin anular: {key} ({self.runs[key]['run_id']} y {line['run_id']})"
                )
            self.runs[key] = line

    def get(self, etapa: str, familia: str, variante: str, cell: Cell, instrumento: str) -> dict | None:
        return self.runs.get((etapa, familia, variante, cell, instrumento))

    def stage(
        self, etapa: str, familia: str, variante: str, instruments: tuple[str, ...], cells: list[Cell]
    ) -> dict[str, dict[Cell, dict]]:
        out: dict[str, dict[Cell, dict]] = {}
        missing = []
        for inst in instruments:
            out[inst] = {}
            for cell in cells:
                line = self.get(etapa, familia, variante, cell, inst)
                if line is None:
                    missing.append((inst, cell))
                else:
                    out[inst][cell] = line
        if missing:
            raise Incompleto(
                f"{familia}/{variante}, {etapa}: faltan {len(missing)} de {len(instruments) * len(cells)} "
                f"corridas (la primera: {missing[0]})"
            )
        return out

    def gate(self, familia: str, instrumento: str) -> dict:
        found = [
            b
            for b in self.benchmarks
            if b.get("familia") == familia
            and b.get("instrumento") == instrumento
            and isinstance(b.get("params"), dict)
            and b["params"].get("gate") is True
            and b["params"].get("tramo") == "descubrimiento"
        ]
        if not found:
            raise Incompleto(f"{familia}/{instrumento}: falta el benchmark gate de descubrimiento")
        if len(found) > 1:
            raise ValueError(f"{familia}/{instrumento}: {len(found)} benchmarks gate de descubrimiento")
        line = found[0]
        return {"sharpe": metric(line, "total", "sharpe"), "calmar": metric(line, "total", "calmar")}

    def benchmark_lines(self, familia: str, instrumento: str, tramo: str, variante: str) -> list[dict]:
        found = [
            b
            for b in self.benchmarks
            if b.get("familia") == familia
            and b.get("instrumento") == instrumento
            and b["params"].get("tramo") == tramo
            and b.get("variante") in (None, variante)
        ]
        order = {name: i for i, name in enumerate(BENCH_ORDER)}
        return sorted(found, key=lambda b: order.get(b["params"].get("benchmark"), len(order)))


# ---------------------------------------------------------------------------
# Meseta: los inputs de plateau.py y decision.py
# ---------------------------------------------------------------------------


def _axis_of(grid, center: Cell, neighbor: Cell) -> str:
    names = list(grid)
    (axis,) = [names[i] for i in range(len(names)) if neighbor[i] != center[i]]
    return axis


def _finite(values: dict[Cell, float], what: str) -> dict[Cell, float]:
    for cell, value in values.items():
        if math.isnan(value):
            raise ValueError(f"{what}: NaN en la celda {cell!r}")
    return values


def _discovery(idx: _Index, familia: str, variante: str) -> dict[str, dict[Cell, dict]]:
    prereg = idx.prereg
    return idx.stage(
        "descubrimiento", familia, variante, prereg.search_instruments(familia), prereg.cells(familia)
    )


def _inert(prereg: Preregistro, familia: str, disc: dict[str, dict[Cell, dict]]) -> dict[str, set[str]]:
    grid = prereg.grid(familia)
    return {
        inst: plateau.inert_axes(grid, {c: _need(line, "trades_hash") for c, line in lines.items()})
        for inst, lines in disc.items()
    }


def choose_centers(lines: list[dict], prereg: Preregistro) -> dict[tuple[str, str], Cell | None]:
    """
    Paso 14a: el centro de cada (familia, variante), con `plateau.choose_center`
    sobre las corridas de descubrimiento (Calmar y trades del bloque `total`,
    ejes inertes por `trades_hash`). `None` = ninguna celda elegible (no medible
    en las grandes). Falla (`Incompleto`) si falta una corrida de descubrimiento.
    """
    idx = _Index(lines, prereg)
    out: dict[tuple[str, str], Cell | None] = {}
    for familia in prereg.families:
        grid = prereg.grid(familia)
        for variante in VARIANTES:
            disc = _discovery(idx, familia, variante)
            calmar = {
                inst: _finite(
                    {c: metric(ln, "total", "calmar") for c, ln in lns.items()}, f"{familia}/{inst}"
                )
                for inst, lns in disc.items()
            }
            n_trades = {inst: {c: count(ln, "total") for c, ln in lns.items()} for inst, lns in disc.items()}
            out[(familia, variante)] = plateau.choose_center(
                grid,
                calmar,
                n_trades,
                prereg.thresholds.min_trades[familia],
                inert=_inert(prereg, familia, disc),
            )
    return out


def _crossval_signs(idx: _Index, familia: str, variante: str, center: Cell, bloque: str) -> dict | None:
    prereg = idx.prereg
    found = {
        key[4]: line
        for key, line in idx.runs.items()
        if key[0] == "crossval" and key[1] == familia and key[2] == variante
    }
    if not found:
        return None
    wrong = sorted(
        k[3] for k in idx.runs if k[0] == "crossval" and k[1:3] == (familia, variante) and k[3] != center
    )
    if wrong:
        raise ValueError(
            f"{familia}/{variante}: validacion cruzada con celdas que no son el centro: {wrong[:2]}"
        )
    missing = [s for s in prereg.crossval_series if s not in found]
    if missing:
        raise Incompleto(f"{familia}/{variante}: validacion cruzada incompleta, faltan {missing}")
    signs = {}
    for serie in prereg.crossval_series:
        line = found[serie]
        if count(line, "total") >= prereg.crossval_min_trades:
            signs[serie] = metric(line, "total", "timing_excess") > 0.0
    return {"signs": signs, "currencies": set(prereg.currencies)}


def variant_inputs(
    lines: list[dict],
    prereg: Preregistro,
    familia: str,
    variante: str,
    center: Cell,
    *,
    bloque: str = "total",
) -> dict:
    """
    El `inputs` de `decision.evaluate_variant` para una variante con centro.

    `bloque` es el bloque de `metricas` que se lee: `total` (con funding) o
    `long_sin_funding` (todos los criterios recalculados sin funding, para
    "pasaria sin funding"). El benchmark gate, los ejes inertes (por
    `trades_hash`, que no depende del funding) y el centro son los mismos.
    `Incompleto` si falta el gate, una corrida de descubrimiento, el centro o
    una vecina en la verificacion, o parte de la validacion cruzada.
    """
    idx = _Index(lines, prereg)
    grid = prereg.grid(familia)
    insts = prereg.search_instruments(familia)
    disc = _discovery(idx, familia, variante)
    inert = _inert(prereg, familia, disc)
    ver = idx.stage("verificacion", familia, variante, insts, [center, *plateau.neighbors(grid, center)])

    out: dict[str, dict] = {}
    for inst in insts:
        d, v = disc[inst], ver[inst]
        what = f"{familia}/{variante}/{inst}"

        def values(lns: dict[Cell, dict], campo: str, what=what) -> dict[Cell, float]:
            return _finite({c: metric(ln, bloque, campo) for c, ln in lns.items()}, what)

        calmar = values(d, "calmar")
        out[inst] = {
            "gate": idx.gate(familia, inst),
            "median": {
                campo: plateau.neighborhood_median(grid, values(d, key), center, inert=inert[inst])
                for campo, key in (("sharpe", "sharpe"), ("calmar", "calmar"), ("timing", "timing_excess"))
            },
            "center_calmar": calmar[center],
            "neighbor_calmars": [
                calmar[n] for n in plateau.counting_neighbors(grid, center, inert=inert[inst])
            ],
            "n_trades": count(d[center], bloque),
            "verification": {
                "timing_center": metric(v[center], bloque, "timing_excess"),
                # La verificacion corre el centro y sus vecinas: la mediana acepta esos valores solos.
                "timing_median": plateau.neighborhood_median(
                    grid, values(v, "timing_excess"), center, inert=inert[inst]
                ),
                "n_trades": count(v[center], bloque),
            },
            "breakeven": breakeven(d[center], bloque),
        }
    inputs = {"familia": familia, "variante": variante, "instrumentos": out}
    if familia == "H1":
        inputs["crossval"] = _crossval_signs(idx, familia, variante, center, bloque)
    return inputs


# ---------------------------------------------------------------------------
# Trades por corrida
# ---------------------------------------------------------------------------


class Trades:
    """Lee `trades/<run_id>.jsonl` y comprueba que cierre con el `trades_hash` de la linea."""

    def __init__(self, directory: Path) -> None:
        self.directory = directory
        self._cache: dict[str, list[dict]] = {}

    def _read(self, line: dict) -> list[dict]:
        path = self.directory / f"{line['run_id']}.jsonl"
        if not path.is_file():
            raise FileNotFoundError(f"falta el archivo de trades de {line['run_id']}: {path}")
        trades = []
        for number, text in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
            try:
                trades.append(json.loads(text))
            except json.JSONDecodeError as e:
                raise ValueError(f"{path}:{number}: no es JSON: {e}") from None
        if trades_hash(trades) != line.get("trades_hash"):
            raise ValueError(f"{path}: los trades no cierran con el trades_hash de {line['run_id']}")
        return trades

    def load(self, line: dict) -> list[dict]:
        """Los trades de la corrida (en cache: se usan los del centro y los de sus vecinas)."""
        run_id = line["run_id"]
        if run_id not in self._cache:
            self._cache[run_id] = self._read(line)
        return self._cache[run_id]

    def reasons(self, line: dict) -> Counter:
        trades = self._cache.get(line["run_id"])
        return Counter(t["reason"] for t in (trades if trades is not None else self._read(line)))


# ---------------------------------------------------------------------------
# Formato
# ---------------------------------------------------------------------------


def fmt(value, signed: bool = False) -> str:
    if value is None:
        return "-"
    if isinstance(value, bool):
        return "si" if value else "no"
    if isinstance(value, int):
        return f"{value:+d}" if signed else str(value)
    if isinstance(value, float):
        if math.isnan(value):
            return "n/d"
        if math.isinf(value):
            return "+inf" if value > 0 else "-inf"
        return f"{value:+.4g}" if signed else f"{value:.4g}"
    return str(value)


def table(headers: list[str], rows: list[list]) -> list[str]:
    out = ["| " + " | ".join(headers) + " |", "|" + "|".join("---" for _ in headers) + "|"]
    for row in rows:
        out.append("| " + " | ".join(c if isinstance(c, str) else fmt(c) for c in row) + " |")
    return [*out, ""]


def bps(value: float | None) -> float | None:
    return None if value is None else value * 1e4


def window_text(line: dict) -> str:
    return " -> ".join(str(t)[:10] for t in line.get("ventana") or []) or "-"


def short(name: str) -> str:
    return name.removesuffix("USDT")


def cell_text(grid, cell: Cell) -> str:
    return ", ".join(
        f"{name}={'-'.join(map(str, v)) if isinstance(v, tuple) else v}"
        for name, v in zip(grid, cell, strict=True)
    )


def git(*args: str) -> str:
    try:
        done = subprocess.run(
            ["git", "-C", str(ROOT), *args], capture_output=True, text=True, check=False, timeout=30
        )
    except (OSError, subprocess.SubprocessError):
        return "no disponible"
    return done.stdout.strip() if done.returncode == 0 and done.stdout.strip() else "no disponible"


# ---------------------------------------------------------------------------
# Estado de cada variante
# ---------------------------------------------------------------------------


@dataclass
class VariantState:
    familia: str
    variante: str
    center: Cell | None
    inputs: dict | None = None
    board: list[CriterionResult] | None = None
    board_sin: list[CriterionResult] | None = None
    passes: bool | None = None  # None = tablero no evaluable todavia
    error: str | None = None
    sin_funding: bool = False
    chicas: SmallResult | None = None
    chicas_ventanas: dict = field(default_factory=dict)  # {chica: tiene ventana operable}
    chicas_filas: dict = field(default_factory=dict)  # {chica con ventana: su linea del registro}
    chicas_nota: str = ""
    prioridad: str | None = None


def _crossval_rows(board: list[CriterionResult]) -> list[CriterionResult]:
    return [r for r in board if r.criterio == 5 and r.instrumento in (CROSSVAL_SERIES, CROSSVAL_VOTES)]


def holds_other_five(board: list[CriterionResult]) -> bool:
    """
    El tablero es de la familia del oro (trae las filas de la validacion cruzada)
    y cumple los otros cinco criterios en el oro: pasan todas las filas que no
    son de la validacion cruzada. Es lo que habilita a correrla (seccion 5,
    "Tablero completo").
    """
    cross = _crossval_rows(board)
    rest = [r for r in board if r not in cross]
    return bool(cross) and all(r.estado == PASA for r in rest)


def awaiting_crossval(board: list[CriterionResult]) -> bool:
    """
    H1 cumple los otros cinco criterios en el oro y la validacion cruzada todavia
    no se corrio: el tablero no dice "no pasa", dice que falta (pendiente).
    """
    return holds_other_five(board) and all(r.estado == NO_CORRIDO for r in _crossval_rows(board))


def evaluate_states(lines: list[dict], prereg: Preregistro, centers: dict) -> list[VariantState]:
    th = prereg.thresholds
    idx = _Index(lines, prereg)
    states = []
    for familia in prereg.families:
        for variante in VARIANTES:
            st = VariantState(familia, variante, centers[(familia, variante)])
            states.append(st)
            if st.center is None:
                st.passes, st.prioridad = False, decision.priority(False, None)
                continue
            try:
                st.inputs = variant_inputs(lines, prereg, familia, variante, st.center)
            except Incompleto as e:
                st.error = str(e)
                continue
            st.board = decision.evaluate_variant(st.inputs, th)
            if awaiting_crossval(st.board):
                st.error = "validacion cruzada no corrida (el oro cumple los otros cinco criterios)"
                continue
            st.passes = decision.variant_passes(st.board)
            if variante == "long" and not st.passes:
                try:
                    sin = variant_inputs(lines, prereg, familia, variante, st.center, bloque=FUNDING_FREE)
                except Incompleto:
                    sin = None
                if sin is not None:
                    st.board_sin = decision.evaluate_variant(sin, th)
                    st.sin_funding = decision.would_pass_without_funding(variante, st.board, st.board_sin)
            if not st.passes:
                st.prioridad = decision.priority(False, None)
                continue
            # Chicas (paso 15b): las que tienen ventana operable para este centro necesitan su linea;
            # las que no, no se pueden correr y van a `evaluate_small` como None.
            st.chicas_ventanas = prereg.small_windows(familia, variante, st.center)
            found = {
                inst: idx.get("chicas", familia, variante, st.center, inst) for inst in st.chicas_ventanas
            }
            unexpected = [i for i, ok in st.chicas_ventanas.items() if not ok and found[i] is not None]
            if unexpected:
                raise ValueError(
                    f"{familia}/{variante}: el registro trae corridas de chicas para {unexpected}, que "
                    f"segun el pre-registro no tienen ventana operable con ese centro"
                )
            expected = [i for i, ok in st.chicas_ventanas.items() if ok]
            present = {i: found[i] for i in expected if found[i] is not None}
            if expected and not present:
                st.chicas_nota = "no corrido"
            elif len(present) < len(expected):
                st.chicas_nota = f"incompleto (faltan {sorted(set(expected) - set(present))})"
            else:
                st.chicas_filas = present
                st.chicas = decision.evaluate_small(
                    {
                        i: (metric(found[i], "total", "timing_excess"), count(found[i], "total"))
                        if ok
                        else None
                        for i, ok in st.chicas_ventanas.items()
                    },
                    familia,
                    th,
                )
                st.prioridad = decision.priority(True, st.chicas)
    return states


def grandes_text(st: VariantState) -> str:
    if st.center is None:
        return "no medible (sin centro)"
    if st.passes is None:
        return f"pendiente ({st.error})"
    if st.passes:
        return "pasa"
    return "no pasa (pasaria sin funding)" if st.sin_funding else "no pasa"


def labelled(board: list[CriterionResult]) -> list[tuple[CriterionResult, str]]:
    """
    Cada fila del tablero con el nombre de su comparacion. `evaluate_variant`
    ordena las filas de cada criterio por instrumento y, dentro, en el orden de
    `COMPARISONS`; en el criterio 5, la fila de conteo y las cuatro de la
    validacion cruzada (series: cuentan y fraccion; votos: cuentan y fraccion).
    """
    seen: Counter = Counter()
    out = []
    for row in board:
        key = (row.criterio, None if row.criterio == 5 else row.instrumento)
        names = LABELS[row.criterio]
        out.append((row, names[min(seen[key], len(names) - 1)]))
        seen[key] += 1
    return out


def shown(st: VariantState, row: CriterionResult) -> tuple[float | None, float | None, float | None]:
    """
    Valor, umbral y margen de una fila como los muestra el reporte, en la tabla
    del tablero y en la linea "No pasa:". El criterio 6 va en bps por lado (el
    tablero lo trae como fraccion), sin valor ni margen si el instrumento no
    tuvo trades.
    """
    valor, umbral, margen = row.valor, row.umbral, row.margen
    if row.criterio == 6:
        valor, umbral, margen = bps(valor), bps(umbral), bps(margen)
        instruments = (st.inputs or {}).get("instrumentos", {})
        if row.instrumento in instruments and instruments[row.instrumento]["n_trades"] == 0:
            valor = margen = None
    return valor, umbral, margen


def board_rows(st: VariantState, board: list[CriterionResult]) -> list[list]:
    rows = []
    for row, label in labelled(board):
        valor, umbral, margen = shown(st, row)
        rows.append(
            [
                f"{st.familia}/{st.variante}",
                str(row.criterio),
                row.instrumento or "-",
                label,
                fmt(valor),
                fmt(umbral),
                fmt(margen, signed=True),
                row.estado,
            ]
        )
    return rows


BOARD_HEADERS = ["Variante", "Crit", "Instrumento", "Comparacion", "Valor", "Umbral", "Margen", "Estado"]


def failing(st: VariantState, board: list[CriterionResult]) -> list[tuple[int, str, str, float | None]]:
    """Las filas que no pasan: criterio, instrumento, comparacion y margen, el de la tabla (`shown`)."""
    return [
        (r.criterio, r.instrumento or "-", label, shown(st, r)[2])
        for r, label in labelled(board)
        if r.estado == NO_PASA
    ]


# ---------------------------------------------------------------------------
# Secciones
# ---------------------------------------------------------------------------


# Lo que la enmienda v0.6 (seccion 0.1 del plan) pide declarar junto a la conclusion. Texto fijo:
# no depende del resultado ni cambia ninguna regla.
AMENDMENT_DECLARATIONS = (
    "Declaraciones de la enmienda v0.6 (seccion 0.1 del plan: familias H6 y H7), que acompañan a la "
    "conclusion cualquiera sea:",
    "",
    "- **Parentesco.** H6 y H7 son de tendencia sobre BTC y ETH, como H2: si una pasa es probable que las "
    "otras tambien.",
    "- **Lo que la calibracion no cubre.** La calibracion sintetica del paso 11c midio solo H2 y H3. Con "
    "siete familias en lugar de cinco hay mas chances de que alguna pase sin edge, y cuanto mas no esta "
    "medido.",
)


def section_conclusion(states: list[VariantState], prereg: Preregistro) -> list[str]:
    passed = {f: [s.variante for s in states if s.familia == f and s.passes is True] for f in FAMILIAS}
    result = decision.conclusion(passed)
    pending = [s for s in states if s.passes is None]
    out = ["## 1. Conclusion", ""]
    provisional = f" (PROVISORIA: {len(pending)} variantes sin evaluar)" if pending else ""
    out.append(f"- **{result}**{provisional}.")
    winners = [
        f"{s.familia}/{s.variante} (sostenida por {next(r.instrumento for r in s.board if r.criterio == 5)})"
        for s in states
        if s.passes is True
    ]
    sin_centro = [f"{s.familia}/{s.variante}" for s in states if s.center is None]
    evaluated = [s for s in states if s.board is not None]
    tumban: Counter = Counter()
    for s in evaluated:
        if not s.passes:
            tumban.update({c for c, *_ in failing(s, s.board)})
    out.append(
        f"- Por que: pasan {len(winners)} de {len(states)} variantes en las grandes; "
        f"{len(sin_centro)} sin centro ({', '.join(sin_centro) or 'ninguna'}); "
        "criterios con alguna fila que no pasa, por variantes que no pasaron: "
        + (", ".join(f"{c}: {n}" for c, n in sorted(tumban.items())) or "ninguno")
        + "."
    )
    out.append(f"- Variantes que lo sostienen: {', '.join(winners) or 'ninguna'}.")
    if result == decision.NO_GO:
        meaning = (
            'Un NO-GO es "este test no lo encontro", no "no hay edge": no descarta familias ni cambia por si '
            "solo el orden del roadmap (S4); informa el tablero, que dice que criterio tumbo a cada variante "
            "y por cuanto."
        )
    else:
        meaning = (
            "Se busca potencial, no una ganadora (A9): alcanza una variante de una familia. El exploratorio "
            "no "
            "ordena las que pasan ni elige entre variantes (Fase 6), y los umbrales no se relajan por eso. "
            + (
                "GO reducido: solo pasa H1; ver el cierre (seccion 8) para el recorte segun que variante "
                "paso."
                if result == decision.GO_REDUCIDO
                else "GO completo: pasa alguna variante de H2 a H7."
            )
        )
    out.append(f"- Que significa: {meaning}")
    families = []
    for f in FAMILIAS:
        prios = {s.variante: s.prioridad for s in states if s.familia == f}
        families.append(f"{f}: " + (decision.family_priority(prios) if all(prios.values()) else "pendiente"))
    out.append("- Prioridad por familia (la de su mejor variante): " + "; ".join(families) + ".")
    return [*out, "", *AMENDMENT_DECLARATIONS, ""]


def section_tablero(states: list[VariantState], prereg: Preregistro) -> list[str]:
    th = prereg.thresholds
    out = [
        "## 2. Tablero",
        "",
        "Una fila por comparacion de cada criterio e instrumento, para toda variante con centro elegible "
        "(A14). Margen = valor - umbral: positivo es por cuanto paso; negativo, por cuanto no (en el "
        "criterio 6, "
        "en bps por lado). El criterio 5 cuenta los instrumentos medibles que cumplen 1 a 3 y nombra el par "
        "que "
        "sostuvo; en H1 siguen las dos cuentas de la validacion cruzada. El gate de cada ventana es el "
        "benchmark "
        "marcado `gate` en el registro.",
        "",
        '**"Pasaria sin funding"** (seccion 5): solo para "solo largo", que no pasa con funding y cumple los '
        "mismos criterios recalculados sin funding. El segundo tablero es el de `decision.evaluate_variant` "
        "con "
        "las metricas del bloque `long_sin_funding` (Sharpe, Calmar y exceso de timing sin funding, y "
        "tambien el "
        "costo de ruptura, la muestra y las medianas de la vecindad), con el mismo centro y los mismos "
        "gates. "
        "No es un pase.",
        "",
    ]
    for s in states:
        name = f"{s.familia}/{s.variante}"
        out.append(f"### {name}")
        out.append("")
        if s.center is None:
            out.append(
                f"**Sin centro: no medible en las grandes.** {motive_no_center(s, prereg)} "
                "Para el GO cuenta como que no paso; falto muestra, no se probo que no haya edge."
            )
            out.append("")
            continue
        grid = prereg.grid(s.familia)
        out.append(f"Centro: {cell_text(grid, s.center)}. Grandes: **{grandes_text(s)}**.")
        out.append("")
        if s.board is None:
            out.append(f"Tablero no evaluable todavia: {s.error}.")
            out.append("")
            continue
        out += table(BOARD_HEADERS, board_rows(s, s.board))
        if s.error:
            out += [f"**Pendiente:** {s.error}.", ""]
        lost = failing(s, s.board)
        if lost:
            out.append(
                "No pasa: "
                + "; ".join(f"criterio {c}, {i}, {lab} ({fmt(m, signed=True)})" for c, i, lab, m in lost)
                + "."
            )
            out.append("")
        if s.sin_funding:
            out.append(f"**{name}: PASARIA SIN FUNDING.** Tablero recalculado sin funding (no es un pase):")
            out.append("")
            out += table(BOARD_HEADERS, board_rows(s, s.board_sin))
    out += [
        "### Umbrales usados",
        "",
        *table(
            ["Umbral", "Valor"],
            [
                ["plateau_fraction (criterio 2)", th.plateau_fraction],
                ["min_trades en descubrimiento (criterio 4)", json.dumps(dict(th.min_trades))],
                ["min_trades en verificacion (criterio 4)", json.dumps(dict(th.min_trades_verification))],
                ["min_side_trades (lado no medible)", th.min_side_trades],
                ["min_instruments (criterio 5)", th.min_instruments],
                ["min_breakeven_cost (criterio 6, por lado)", th.min_breakeven_cost],
                [
                    "crossval_series_fraction / crossval_min_series",
                    f"{th.crossval_series_fraction} / {th.crossval_min_series}",
                ],
                [
                    "crossval_votes_fraction / crossval_min_votes",
                    f"{th.crossval_votes_fraction} / {th.crossval_min_votes}",
                ],
                ["min_trades_small (chicas)", json.dumps(dict(th.min_trades_small))],
                ["costo por lado (fee + slippage)", f"{prereg.cost.fee_pct} + {prereg.cost.slippage_pct}"],
                [
                    "costo de sensibilidad",
                    f"{prereg.cost_sensitivity.fee_pct} + {prereg.cost_sensitivity.slippage_pct}",
                ],
            ],
        ),
        "Commits que tocaron `config/research/exploratorio.yaml` (si hay mas de uno, se cambiaron umbrales "
        "en el "
        "paso 11c o despues; los cambios del 11c se commitean antes del paso 12):",
        "",
        "```",
        git("log", "--format=%h %ad %s", "--date=short", "--", "config/research/exploratorio.yaml"),
        "```",
        "",
        "Que decia la calibracion sintetica para esos umbrales: "
        + (
            "`docs/research/exploratorio/CALIBRACION.md`."
            if CALIBRACION.is_file()
            else "`docs/research/exploratorio/CALIBRACION.md` (no existe en este arbol: paso 11c no hecho)."
        ),
        "",
    ]
    return out


def motive_no_center(s: VariantState, prereg: Preregistro) -> str:
    return (
        "Ninguna celda del descubrimiento es elegible: una celda es elegible si no es esquina y tiene al "
        "menos "
        f"{prereg.thresholds.min_trades[s.familia]} trades en al menos dos instrumentos de busqueda "
        "(en uno solo si la familia tiene uno, como H1 con el oro; seccion 5, puntos 2 y 3)."
    )


def section_corrido(lines: list[dict], meta: dict, prereg: Preregistro) -> list[str]:
    out = ["## 3. Que se corrio", ""]
    out += [
        f"Registro: {meta['lineas']} lineas, hash encadenado verificado; hash de la ultima linea "
        f"`{meta['ultimo_hash']}`.",
        "",
    ]
    commits = {}
    for ln in lines:
        commits.setdefault(ln.get("etapa"), set()).add(str(ln.get("git_commit")))
    out += table(
        ["Etapa", "Corridas", "Commits del runner"],
        [
            [
                etapa,
                sum(1 for ln in lines if ln.get("etapa") == etapa),
                ", ".join(sorted(c[:9] for c in commits[etapa])),
            ]
            for etapa in ("benchmark", *STAGES)
            if etapa in commits
        ],
    )
    out += [
        "Pre-registro y sello (ultimo commit que toco cada archivo):",
        "",
        *table(
            ["Archivo", "Commit"],
            [
                [f"`{p}`", git("log", "-1", "--format=%h %ad %s", "--date=short", "--", p)]
                for p in (
                    "docs/research/EXPLORATORIO_DISENO.md",
                    "config/research/holdout.yaml",
                    "config/research/exploratorio.yaml",
                    "docs/research/exploratorio/CALIBRACION.md",
                    "docs/research/exploratorio/centros.json",
                )
            ],
        ),
    ]
    counted = [ln for ln in lines if ln.get("cuenta_en_N") is True and ln.get("etapa") in COUNTED_STAGES]
    if any(ln.get("cuenta_en_N") is True and ln.get("etapa") not in COUNTED_STAGES for ln in lines):
        raise ValueError("hay lineas con cuenta_en_N en una etapa que no cuenta para el N (seccion 4)")
    cells = {(ln["familia"], ln["variante"], cell_of(ln, prereg)) for ln in counted}
    rows = []
    for familia in prereg.families:
        for variante in (*VARIANTES, None):
            sel = [ln for ln in counted if ln["familia"] == familia and variante in (None, ln["variante"])]
            uniq = {(ln["variante"], cell_of(ln, prereg)) for ln in sel}
            rows.append([familia, variante or "las dos", len(uniq), len(sel)])
    rows.append(["total", "las dos", len(cells), len(counted)])
    out += [
        "N que pasa a la Fase 6 (F6.4): celdas unicas (familia, variante y parametros) y corridas (celda por "
        "instrumento); cuentan descubrimiento, verificacion, chicas y validacion cruzada, en las dos "
        "variantes. "
        "No cuentan benchmarks, sensibilidad ni recalculos sin funding.",
        "",
        *table(["Familia", "Variante", "Celdas unicas", "Corridas"], rows),
        "Corridas que cuentan, por etapa: "
        + ", ".join(f"{e}: {sum(1 for ln in counted if ln['etapa'] == e)}" for e in COUNTED_STAGES)
        + ".",
        "",
        "Corridas anuladas (con motivo; una repeticion tras un arreglo no suma celda y se cuenta aparte):",
        "",
    ]
    if meta["anuladas"]:
        out += table(
            ["run_id", "Etapa", "Familia", "Variante", "Motivo"],
            [[a["run_id"], a["etapa"], a["familia"], a["variante"], a["motivo"]] for a in meta["anuladas"]],
        )
    else:
        out += ["Ninguna.", ""]
    if meta["sin_fin"]:
        out += [
            f"**Iniciadas sin fin y sin anular ({len(meta['sin_fin'])}):** {', '.join(meta['sin_fin'])}.",
            "",
        ]
    out += [
        "Desvios del pre-registro, con fecha (no cuentan como resultado): el registro no los guarda; "
        "los escribe el PM a mano en este punto.",
        "",
    ]
    return out


def section_declaraciones(lines: list[dict], prereg: Preregistro, trades: Trades) -> list[str]:
    measured = [ln for ln in lines if ln.get("etapa") in COUNTED_STAGES]
    ruined = [ln for ln in measured if ln.get("ruined_at") is not None]
    incomplete = sum(int(ln.get("velas_incompletas") or 0) for ln in measured)
    near_gap = sum(int(ln.get("trades_junto_a_hueco") or 0) for ln in measured)
    liq = sum(trades.reasons(ln).get("liq", 0) for ln in measured)
    holdout = load_holdout(HOLDOUT_PATH)
    exposure = [e.path for e in holdout.known_exposure] + [e.path for e in holdout.known_exposure_docs]
    cost = prereg.cost
    gold = next(
        (ln for ln in lines if ln.get("familia") == "H1" and ln.get("etapa") == "descubrimiento"), None
    )
    gold_start = str(gold["trade_start"])[:10] if gold else "(ver exploratorio.yaml)"
    return [
        "## 4. Declaraciones",
        "",
        "- **float.** El motor y las metricas usan `float`: no hay dinero ni ledger, tampoco para el funding "
        "(que la Fase 4 aplica con `Decimal`). No se hereda a la Fase 3.",
        f"- **Costos.** {cost.fee_pct:.2%} de fee + {cost.slippage_pct:.2%} de slippage = "
        f"{cost.per_side * 1e4:.0f} bps por "
        f"lado en todo, con un solo modo de fill (el deslizamiento del stop va dentro de los "
        f"{cost.slippage_pct * 1e4:.0f} bps); sensibilidad a {prereg.cost_sensitivity.per_side * 1e4:.0f} "
        f"bps. "
        "Es pesimista para el perpetuo (su taker es mas barato).",
        "- **Caja a 0% y Sharpe sin tasa.** La plata fuera de posicion rinde 0%; el Sharpe no resta ninguna "
        "tasa "
        "(A7). Las letras (`DTB3`) son informativas, tasa de descuento bancario y no rendimiento.",
        "- **Dos variantes por familia son dos intentos** (A9). El N cuenta las dos; la chance de un falso "
        "pase "
        "sube y no se compensa con umbrales mas duros.",
        "- **Largo en perpetuo con funding.** Paga un funding que en spot no existe y puede dar NO-GO a una "
        "regla "
        'viable en spot. El "sin funding" (bloque `long_sin_funding`) es una aproximacion de "lo mismo en '
        'spot", '
        "no un backtest en spot: el precio del perpetuo no es el del spot, la comision real es otra y el "
        "spot tiene "
        "huecos.",
        "- **Funding en el borde.** `t_in <= evento < t_out` le da el evento de la hora exacta a la posicion "
        "que "
        "abre; en el exchange lo paga la que estaba abierta en ese instante (la que cierra). Misma cantidad "
        "de "
        "eventos por trade, distinto evento: tipicamente 1 bp contra 30 bps de ida y vuelta.",
        "- **Stop fechado al cierre de la vela.** Exacto mientras el funding sea cada 8 h y la vela base de "
        "1h o "
        "4h. SOL tiene 75 eventos pre-corte mas de los que dan tres por dia: hubo un tramo con otro "
        "intervalo.",
        "- **Gate 50/50.** Va en spot y no paga funding, contra una estrategia en perpetuo que si: "
        "conservador.",
        "- **Verificacion y chicas arrancan afuera.** Una regla lenta pierde la tendencia que ya venia.",
        "- **Oro.** XAUUSD y PAXG van sin funding (no existe antes del corte), con el costo de PAXG y el "
        "premio "
        "de PAXG contra el oro sin modelar. El corto de oro no era operable antes de 2025-03-27: un pase de "
        "H2 "
        'sostenido por PAXG en "largo y corto" incluye un corto que no era operable y no tiene funding.',
        "- **XAUUSD, dias planos.** De 13.852 filas hasta el corte, 326 son planas (O=H=L=C): 321 entre "
        "1969 y 1974 (41, 134, 75, 42, 21 y 8 por año, hasta el 53% de 1970) y 5 sueltas entre 1995 y 2002 "
        '(seccion 10, paso 1c). Hasta 1974 inclusive, en los dias planos la "apertura siguiente" en el oro '
        f"es el cierre siguiente. Las ventanas de H1 empiezan en {gold_start}: esos 321 dias quedan antes "
        "del inicio evaluable; las 5 sueltas caen dentro.",
        '- **Series de FRED.** Solo traen cierre (O=H=L=C): la "apertura siguiente" es el cierre del dia '
        "siguiente (un dia de demora, sin look-ahead). En ellas el stop de liquidacion del corto siempre "
        "llena "
        "con gap.",
        "- **Chicas.** La suma del exceso de timing la domina SOL, por su volatilidad.",
        "- **Apalancamiento.** No se probo (A10); queda para la Fase 6, igual que el take profit.",
        "- **Benchmarks.** S&P 500 sin dividendos (subestima algo mas de 1% anual); `CPIAUCSL` llega "
        "revisado; el "
        "50/50 alinea BTC con etiqueta D y oro disponible en D+1; la cripto equiponderada usa las series que "
        "existan en cada fecha.",
        "- **Trades `end`.** Entran al equity y no a las metricas por operacion.",
        '- **Huecos.** `on_gap="allow"` en PAXG spot y en las series diarias de spot; la vela incompleta se '
        "trata "
        f"como normal. En las corridas medidas: {incomplete} velas con `n_base` incompleto y {near_gap} "
        f"trades a "
        "menos de 3 velas de un hueco.",
        '- **Series excluidas.** DOGE (A4), la variante "solo corto" y WTI (precio negativo de 2020) de la '
        "validacion cruzada.",
        f"- **Equity en cero y liquidaciones.** Corridas que terminaron con el equity en cero: {len(ruined)}"
        + (
            f" ({', '.join(ln['run_id'] for ln in ruined[:10])}{'...' if len(ruined) > 10 else ''})"
            if ruined
            else ""
        )
        + f". Trades cerrados por liquidacion (`liq`) en las corridas medidas: {liq}.",
        f"- **Exposicion conocida (`known_exposure` y `known_exposure_docs` de `holdout.yaml`, con su motivo "
        f"alli).** {len(exposure)} entradas posteriores al corte que ya estan en git: "
        + ", ".join(f"`{p}`" for p in exposure)
        + ".",
        "- **Holdout.** El holdout que queda es un solo regimen.",
        "",
    ]


def section_familias(
    lines: list[dict], states: list[VariantState], prereg: Preregistro, trades: Trades
) -> list[str]:
    idx = _Index(lines, prereg)
    th = prereg.thresholds
    out = ["## 5. Por familia", ""]
    for st in states:
        name = f"{st.familia}/{st.variante}"
        out += [f"### {name}", ""]
        if st.center is None:
            out += [f"Sin centro. {motive_no_center(st, prereg)}", ""]
            continue
        grid = prereg.grid(st.familia)
        insts = prereg.search_instruments(st.familia)
        disc = _discovery(idx, st.familia, st.variante)
        inert = _inert(prereg, st.familia, disc)
        neighbors = plateau.neighbors(grid, st.center)
        out += [f"Centro: {cell_text(grid, st.center)}.", ""]

        # Superficie
        out += [
            "**Superficie** (Calmar de descubrimiento por celda e instrumento; `C` centro, `v` vecina que "
            "cuenta, "
            "`i` vecina de un eje inerte, que no cuenta; entre parentesis, trades / stops / liquidaciones).",
            "",
        ]
        rows = []
        for cell in prereg.cells(st.familia):
            row = [cell_text(grid, cell)]
            for inst in insts:
                ln = disc[inst][cell]
                role = ""
                if cell == st.center:
                    role = " C"
                elif cell in neighbors:
                    role = " i" if _axis_of(grid, st.center, cell) in inert[inst] else " v"
                reasons = trades.reasons(ln)
                extra = f"/{reasons.get('liq', 0)}liq" if reasons.get("liq") else ""
                row.append(
                    f"{fmt(opt(ln, 'total', 'calmar'))}{role} "
                    f"({count(ln, 'total')}/{reasons.get('sl', 0)}{extra})"
                )
            rows.append(row)
        out += table(["Celda", *(short(i) for i in insts)], rows)

        # Ejes: dispersion, inertes y trades compartidos
        rows = []
        for axis in grid:
            for inst in insts:
                line_cells = [
                    c
                    for c in prereg.cells(st.familia)
                    if all(a == axis or c[k] == st.center[k] for k, a in enumerate(grid))
                ]
                calmars = [opt(disc[inst][c], "total", "calmar") for c in line_cells]
                own = [n for n in neighbors if _axis_of(grid, st.center, n) == axis]
                center_trades = trades.load(disc[inst][st.center])
                shared = [shared_trades_fraction(center_trades, trades.load(disc[inst][n])) for n in own]
                rows.append(
                    [
                        axis,
                        short(inst),
                        f"{fmt(min(calmars))} a {fmt(max(calmars))}",
                        "si" if axis in inert[inst] else "no",
                        " / ".join(f"{s:.2f}" for s in shared),
                    ]
                )
        out += [
            "**Ejes** (dispersion: minimo y maximo del Calmar a lo largo del eje con el resto en el centro; "
            "eje inerte: toda vecina da la misma lista de trades; trades compartidos: fraccion que comparte "
            "el "
            "centro con cada vecina del eje, `shared_trades_fraction`).",
            "",
            *table(["Eje", "Instrumento", "Calmar min a max", "Inerte", "Trades compartidos"], rows),
        ]

        # Set completo del centro contra cada benchmark
        head = [
            "Fila", "CAGR", "CAGR real", "Max DD", "DD adverso", "Calmar", "Sharpe", "Plano (dias)",
            "Exceso timing", "n", "Expectativa", "PF", "Acierto", "Payoff", "Racha perdidas", "Funding",
        ]  # fmt: skip
        keys = [
            "cagr", REAL_CAGR, "max_dd", "adverse_dd", "calmar", "sharpe", "longest_flat_days",
            "timing_excess", "n", "expectancy", "profit_factor", "win_rate", "payoff", "max_losing_streak",
            "funding_pct",
        ]  # fmt: skip
        for stage in ("descubrimiento", "verificacion"):
            for inst in insts:
                ln = idx.get(stage, st.familia, st.variante, st.center, inst)
                out += [
                    f"**Set completo del centro, {stage}, {inst}** (a exposicion 1, con costos y funding; "
                    f"{REAL_CAGR_NOTE}).",
                    "",
                ]
                if ln is None:
                    out += ["No corrido.", ""]
                    continue
                rows = []
                for bloque in EQUITY_BLOCKS:
                    if _block(ln, bloque) is not None:
                        rows.append([bloque, *(opt(ln, bloque, k) for k in keys)])
                for b in idx.benchmark_lines(st.familia, inst, stage, st.variante):
                    label = b["params"].get("benchmark", "?") + (" (gate)" if b["params"].get("gate") else "")
                    rows.append([f"bench: {label}"] + [opt(b, "total", k) for k in keys])
                out += table(head, rows)

        # Funding, CAGR al DD objetivo, perfil, ruptura y sensibilidad (centro, descubrimiento y verificacion)
        out += ["**Funding por lado, y el lado comprado con y sin funding** (misma lista de trades).", ""]
        rows = []
        for stage in ("descubrimiento", "verificacion"):
            for inst in insts:
                ln = idx.get(stage, st.familia, st.variante, st.center, inst)
                if ln is None:
                    continue
                for bloque in ("long", "short", FUNDING_FREE):
                    if _block(ln, bloque) is not None:
                        rows.append(
                            [stage, short(inst), bloque]
                            + [opt(ln, bloque, k) for k in ("funding_pct", "expectancy", "timing_excess")]
                        )
        out += table(
            ["Etapa", "Instrumento", "Bloque", "Funding pagado (fraccion)", "Expectativa", "Exceso timing"],
            rows,
        )

        out += [
            "**CAGR al DD objetivo** (20% y 33%; exposicion, CAGR y DD que se alcanzan; `reached` si llega).",
            "",
        ]
        rows = []
        for stage in ("descubrimiento", "verificacion"):
            for inst in insts:
                ln = idx.get(stage, st.familia, st.variante, st.center, inst)
                if ln is None:
                    continue
                for bloque in ("total", FUNDING_FREE):
                    for target in ("cagr_dd20", "cagr_dd33"):
                        block = _block(ln, bloque)
                        if block and block.get(target):
                            t = block[target]
                            rows.append(
                                [stage, short(inst), bloque, target[-2:] + "%"]
                                + [fmt(_decode(t[k], target)) for k in ("exposure", "cagr", "max_dd")]
                                + [fmt(t.get("reached"))]
                            )
        out += table(
            ["Etapa", "Instrumento", "Bloque", "DD objetivo", "Exposicion", "CAGR", "Max DD", "Alcanza"], rows
        )

        out += ["**Perfil del trade** (sin los `end`; solo precio).", ""]
        pkeys = (
            "bars_median",
            "bars_p90",
            "hours_median",
            "hours_p90",
            "mae_median",
            "mae_max",
            "mfe_median",
            "mfe_max",
        )
        rows = []
        for stage in ("descubrimiento", "verificacion"):
            for inst in insts:
                ln = idx.get(stage, st.familia, st.variante, st.center, inst)
                if ln is None:
                    continue
                for bloque in ("total", "long", "short"):
                    if _block(ln, bloque) is not None:
                        rows.append([stage, short(inst), bloque, *(opt(ln, bloque, k) for k in pkeys)])
        out += table(["Etapa", "Instrumento", "Bloque", *pkeys], rows)

        out += [
            "**Costo de ruptura y sensibilidad de costo** (descubrimiento; costo de ruptura por lado, en "
            "bps).",
            "",
        ]
        rows = []
        for inst in insts:
            ln = disc[inst][st.center]
            sens = idx.get("sensibilidad", st.familia, st.variante, st.center, inst)
            rows.append(
                [short(inst), "ruptura"]
                + [bps(opt(ln, "total", k)) for k in ("breakeven_cost", "breakeven_cost_log")]
                + [None] * 6
            )
            if sens is not None:
                rows.append(
                    [short(inst), f"sensibilidad {json.dumps(sens.get('costo'))}", None, None]
                    + [
                        opt(sens, "total", k)
                        for k in ("cagr", REAL_CAGR, "calmar", "sharpe", "timing_excess", "expectancy")
                    ]
                )
        out += table(
            [
                "Instrumento",
                "Fila",
                "Ruptura (bps)",
                "Ruptura log (bps)",
                "CAGR",
                "CAGR real",
                "Calmar",
                "Sharpe",
                "Exceso timing",
                "Expectativa",
            ],
            rows,
        )

        # Trades y velas junto a huecos, par que sostuvo
        out += [
            "**Huecos y reentradas** (velas incompletas, trades a menos de 3 velas de un hueco, conflictos, "
            "equity en cero).",
            "",
        ]
        rows = []
        for stage in ("descubrimiento", "verificacion"):
            for inst in insts:
                ln = idx.get(stage, st.familia, st.variante, st.center, inst)
                if ln is not None:
                    rows.append(
                        [stage, short(inst)]
                        + [
                            ln.get(k)
                            for k in (
                                "velas_incompletas",
                                "trades_junto_a_hueco",
                                "eventos_funding",
                                "conflicts",
                                "ruined_at",
                            )
                        ]
                    )
        out += table(
            [
                "Etapa",
                "Instrumento",
                "Velas incompletas",
                "Trades junto a hueco",
                "Eventos de funding",
                "Conflictos",
                "Equity en cero en",
            ],
            rows,
        )

        if st.variante == "both":
            sides = []
            for inst in insts:
                ln = disc[inst][st.center]
                for lado in ("long", "short"):
                    ok = decision.side_measurable(count(ln, lado), th)
                    sides.append(
                        f"{short(inst)} {lado}: {count(ln, lado)} trades"
                        + ("" if ok else " (lado no medible)")
                    )
            out += ["Lados en descubrimiento: " + "; ".join(sides) + ".", ""]

        if st.board is not None:
            out += [
                f"Criterio 5, par que lo sostuvo: "
                f"{next(r.instrumento for r in st.board if r.criterio == 5) or 'ninguno'}.",
                "",
            ]
            if st.familia == "H2" and st.variante == "both" and st.passes:
                pair = next(r.instrumento for r in st.board if r.criterio == 5) or ""
                if "PAXG" in pair:
                    out += [
                        "Nota: el par incluye PAXG, cuyo corto no era operable antes de 2025-03-27 y no "
                        "tiene funding.",
                        "",
                    ]

        if st.familia in ("H3", "H4"):
            rows = []
            for inst in insts:
                for stage in ("descubrimiento", "verificacion"):
                    for b in idx.benchmark_lines(st.familia, inst, stage, st.variante):
                        if b["params"].get("benchmark") == "solo_filtro":
                            rows.append(
                                [short(inst), stage, b.get("variante") or "-"]
                                + [
                                    opt(b, "total", k)
                                    for k in ("cagr", REAL_CAGR, "calmar", "sharpe", "timing_excess", "n")
                                ]
                            )
            out += ["**Solo el filtro** (benchmark informativo en la misma ventana).", ""]
            out += (
                table(
                    [
                        "Instrumento",
                        "Etapa",
                        "Variante",
                        "CAGR",
                        "CAGR real",
                        "Calmar",
                        "Sharpe",
                        "Exceso timing",
                        "n",
                    ],
                    rows,
                )
                if rows
                else ["No corrido.", ""]
            )
    return out


def section_chicas(lines: list[dict], states: list[VariantState], prereg: Preregistro) -> list[str]:
    th = prereg.thresholds
    idx = _Index(lines, prereg)
    out = [
        "## 6. Chicas y validacion cruzada",
        "",
        "Solo corren las variantes que pasaron en las grandes, cada una con su centro. Una chica es medible "
        "con al "
        "menos el minimo de trades de su familia; la variante pasa si la suma del exceso de timing de las "
        "medibles "
        "es positiva (`decision.evaluate_small`).",
        "",
    ]
    ran = False
    for st in states:
        name = f"{st.familia}/{st.variante}"
        if not st.passes:
            continue
        ran = True
        out += [f"### {name}", ""]
        no_window = [short(inst) for inst, ok in st.chicas_ventanas.items() if not ok]
        window_note = (
            [
                f"Sin ventana operable ({', '.join(no_window)}): el warmup del centro termina en el fin de "
                "la ventana de la chica o despues, asi que no queda ninguna vela que pueda abrir y el "
                "pre-registro no arma esa corrida (`Preregistro.small_windows`). Una chica asi no es medible "
                "y no entra a la suma.",
                "",
            ]
            if no_window
            else []
        )
        if st.chicas is None:
            out += [f"Chicas: {st.chicas_nota}.", "", *window_note]
        else:
            rows = []
            for inst, ok in st.chicas_ventanas.items():
                if not ok:
                    rows.append([short(inst), "-", "-", "-", "-", "-", "no (sin ventana operable)"])
                    continue
                ln = st.chicas_filas[inst]
                timing = metric(ln, "total", "timing_excess")
                rows.append(
                    [
                        short(inst),
                        window_text(ln),
                        ln.get("eventos_funding"),
                        count(ln, "total"),
                        timing,
                        "positivo" if timing > 0 else "no positivo",
                        "si" if inst in st.chicas.medibles else "no",
                    ]
                )
            out += ["**Chicas**", ""]
            out += table(
                ["Chica", "Ventana", "Eventos de funding", "Trades", "Exceso timing", "Signo", "Medible"],
                rows,
            )
            out += window_note
            out += [
                f"Estado: **{st.chicas.estado}**; suma del exceso de las medibles: {fmt(st.chicas.suma)}. "
                f"Prioridad de la variante: **{st.prioridad}**"
                + (' ("sin comprobar en chicas")' if st.prioridad == decision.PRIORIDAD_MEDIA else "")
                + ".",
                "",
            ]
        if st.familia == "H1":
            data = _crossval_signs(idx, st.familia, st.variante, st.center, "total")
            if data is None:
                out += ["Validacion cruzada: no corrido.", ""]
                continue
            rows = []
            for serie in prereg.crossval_series:
                ln = idx.get("crossval", st.familia, st.variante, st.center, serie)
                timing = metric(ln, "total", "timing_excess")
                rows.append(
                    [
                        serie,
                        window_text(ln),
                        ln.get("eventos_funding"),
                        count(ln, "total"),
                        timing,
                        "positivo" if timing > 0 else "no positivo",
                        "si" if serie in data["signs"] else "no (pocos trades)",
                        "moneda" if serie in prereg.currencies else "-",
                    ]
                )
            out += table(
                [
                    "Serie",
                    "Ventana",
                    "Eventos de funding",
                    "Trades",
                    "Exceso timing",
                    "Signo",
                    "Cuenta",
                    "Tipo",
                ],
                rows,
            )
            counts = decision.h1_crossval_votes(data["signs"], data["currencies"])
            out += [
                f"Primera cuenta: {counts['series_positivas']} positivas de {counts['series']} que cuentan "
                f"(minimo {th.crossval_min_series}, {th.crossval_series_fraction:.0%} o mas). "
                f"Segunda cuenta: {counts['votos_positivos']} votos positivos de {counts['votos']} "
                f"(monedas que cuentan: {counts['monedas']}, positivas: {counts['monedas_positivas']}, "
                f"voto de las monedas: {fmt(counts['voto_monedas'])}; minimo {th.crossval_min_votes}, "
                f"{th.crossval_votes_fraction:.0%} o mas).",
                "",
            ]
    if not ran:
        out += ["Ninguna variante paso en las grandes: no se corrieron.", ""]
    return out


def section_final(lines: list[dict], states: list[VariantState], prereg: Preregistro) -> list[str]:
    idx = _Index(lines, prereg)
    out = ["## 7. Tabla final", ""]
    rows = []
    for st in states:
        row = [st.familia, st.variante, grandes_text(st)]
        if st.chicas is not None:
            # Sin ninguna chica medible no hay suma que mostrar.
            suma = "" if st.chicas.suma is None else f" (suma {fmt(st.chicas.suma)})"
            row.append(st.chicas.estado + suma)
        else:
            row.append(st.chicas_nota or ("no se corre" if st.passes is False else "-"))
        row.append(st.prioridad or "pendiente")
        if st.center is None:
            rows.append([*row, "-", "-", "-", "-", "-"])
            continue
        parts: dict[str, list[str]] = {k: [] for k in ("perfil", "racha", "plano", "funding", "dur")}
        for inst in prereg.search_instruments(st.familia):
            ln = idx.get("descubrimiento", st.familia, st.variante, st.center, inst)
            s = short(inst)
            parts["perfil"].append(
                f"{s}: acierto {fmt(opt(ln, 'total', 'win_rate'))} / payoff {fmt(opt(ln, 'total', 'payoff'))}"
            )
            parts["racha"].append(f"{s}: {fmt(opt(ln, 'total', 'max_losing_streak'))}")
            parts["plano"].append(f"{s}: {fmt(opt(ln, 'total', 'longest_flat_days'))}")
            parts["funding"].append(f"{s}: {fmt(opt(ln, 'long', 'funding_pct'))}")
            parts["dur"].append(f"{s}: {fmt(opt(ln, 'total', 'hours_median'))}")
        rows.append([*row, *("; ".join(parts[k]) for k in ("perfil", "racha", "plano", "funding", "dur"))])
    out += table(
        [
            "Familia", "Variante", "Grandes", "Chicas", "Prioridad", "Perfil (acierto y payoff)",
            "Racha maxima de perdidas", "Tramo plano mas largo (dias)", "Funding del lado comprado "
            "(fraccion)",
            "Duracion mediana (horas)",
        ],
        rows,
    )  # fmt: skip
    out += ["Todo en descubrimiento, en el centro de cada variante.", ""]
    return out


def section_cierre(states: list[VariantState], meta: dict) -> list[str]:
    h1 = [s.variante for s in states if s.familia == "H1" and s.passes is True]
    notmeasurable = [f"{s.familia}/{s.variante}" for s in states if s.center is None]
    lado = []
    pend = [f"{s.familia}/{s.variante}" for s in states if s.passes is None]
    for s in states:
        if s.board is None:
            continue
        for r, label in labelled(s.board):
            if r.estado == decision.NO_MEDIBLE and r.criterio == 4:
                lado.append(f"{s.familia}/{s.variante} {r.instrumento} ({label})")
    return [
        "## 8. Cierre",
        "",
        "**Lo que no se pudo medir.** Variantes sin centro: "
        + (", ".join(notmeasurable) or "ninguna")
        + ". Variantes sin evaluar por falta de corridas: "
        + (", ".join(pend) or "ninguna")
        + ". Instrumentos no medibles por muestra (criterio 4): "
        + ("; ".join(dict.fromkeys(lado)) or "ninguno")
        + ".",
        "",
        "**Implicancia para las Fases 2 a 5 (S4 y seccion 5).** Variantes de H1 que pasaron: "
        + (", ".join(h1) or "ninguna")
        + '. Si pasa "solo largo" (sola o junto con la otra): vale el recorte "solo spot, sin perps ni '
        'funding"; en el oro esa variante ya es PAXG spot. Si pasa solo "largo y corto": el recorte de las '
        "Fases 2 a 5 no puede sacar perpetuos ni funding, y reabre el oro en spot. El resultado por lado de "
        '"largo y corto" no rescata el recorte. Recortar exige una decision escrita en `ROADMAP.md`; un '
        "NO-GO no "
        "descarta familias ni cambia por si solo el orden del roadmap.",
        "",
        "**Anotado para la Fase 6 (A10).**",
        "",
        "- Apalancamiento con stop porcentual a la posicion: a `L` veces, un stop de `s` sobre la posicion "
        "es `s / L` "
        "en precio, asi que cambia que trades se cortan; se corre con el motor, no se multiplica una corrida "
        "a 1x. "
        "Va con la regla de distancia a liquidacion de `ROADMAP.md` y el sizing por riesgo de la Fase 4.",
        "- Scalping en velas de 5m o 15m: con velas de 1h no se puede probar; por debajo de 0,8% de "
        "movimiento hacen "
        "falta datos tick a tick.",
        "- Las comisiones escalan igual que la ganancia: apalancar no mejora la relacion entre el edge y el "
        "costo. "
        "El insumo que deja el exploratorio es el perfil del trade.",
        "- Take profit: ninguna familia lleva TP en el exploratorio; la Fase 6 evalua las mismas familias "
        "con y sin "
        "TP. La excursion a favor dice cuanto recorrido se devuelve antes de la salida por señal.",
        "",
    ]


def build_report(lines: list[dict], meta: dict, prereg: Preregistro, trades: Trades, centers: dict) -> str:
    states = evaluate_states(lines, prereg, centers)
    parts = [
        ["# Resultado del research exploratorio", ""],
        section_conclusion(states, prereg),
        section_tablero(states, prereg),
        section_corrido(lines, meta, prereg),
        section_declaraciones(lines, prereg, trades),
        section_familias(lines, states, prereg, trades),
        section_chicas(lines, states, prereg),
        section_final(lines, states, prereg),
        section_cierre(states, meta),
    ]
    return "\n".join(line for part in parts for line in part).rstrip("\n") + "\n"


# ---------------------------------------------------------------------------
# Subcomandos
# ---------------------------------------------------------------------------


def centers_payload(centers: dict) -> dict:
    return {f"{f}/{v}": (None if c is None else json.loads(json.dumps(c))) for (f, v), c in centers.items()}


def write_centers(path: Path, payload: dict) -> None:
    """La forma de `centros.json`, una entrada por linea: {"H2/long": [30, 25, 0.08], ...}."""
    body = ",\n".join(f"  {json.dumps(k)}: {json.dumps(v)}" for k, v in payload.items())
    path.write_bytes(("{\n" + body + "\n}\n").encode("utf-8"))


def checked_centers(lines: list[dict], prereg: Preregistro, centros: Path) -> dict:
    """Los centros recalculados; `ValueError` si difieren de los commiteados en `centros`."""
    centers = choose_centers(lines, prereg)
    if centros.is_file():
        committed = json.loads(centros.read_text(encoding="utf-8"))
        if committed != centers_payload(centers):
            raise ValueError(f"los centros recalculados no coinciden con {centros}")
    else:
        print(f"aviso: no existe {centros}; los centros se recalcularon sin compararlos", file=sys.stderr)
    return centers


def cmd_centros(args: argparse.Namespace) -> None:
    prereg = load_preregistro(args.prereg)
    lines, _ = read_registro(args.registro)
    payload = centers_payload(choose_centers(lines, prereg))
    write_centers(args.salida, payload)
    print(f"centros escritos en {args.salida}")
    for key, center in payload.items():
        print(f"  {key}: {center}")


def cmd_reporte(args: argparse.Namespace) -> None:
    prereg = load_preregistro(args.prereg)
    lines, meta = read_registro(args.registro)
    centers = checked_centers(lines, prereg, args.centros)
    text = build_report(lines, meta, prereg, Trades(args.trades), centers)
    args.salida.write_bytes(text.encode("utf-8"))
    print(f"reporte escrito en {args.salida} ({len(text.splitlines())} lineas)")


def approved(states: list[VariantState], prereg: Preregistro, etapa: str) -> dict:
    """
    Paso 15: el centro de cada variante que sigue a `etapa` y `None` en las demas.

    No decide nada: lee el estado que `evaluate_states` arma para el tablero.
    `crossval`: las variantes de `prereg.crossval_family` con centro cuyo tablero
    cumple los otros cinco criterios en el oro (`holds_other_five`, lo mismo que
    las marca "pendiente" mientras la validacion cruzada no se corrio). `chicas`:
    las que pasaron en las grandes (`VariantState.passes`, de
    `decision.variant_passes`). Una variante con centro cuyo estado todavia no
    se puede decir (en `chicas`, cualquier pendiente; en `crossval`, una de la
    familia del oro sin tablero) es `ValueError`: no se la da por aprobada ni
    por caida.
    """
    if etapa not in APROBADAS_ETAPAS:
        raise ValueError(f"etapa {etapa!r} no es una de {APROBADAS_ETAPAS}")
    out: dict[tuple[str, str], Cell | None] = {}
    pending = []
    for st in states:
        follows: bool | None = False
        if st.center is not None:
            if etapa == "chicas":
                follows = st.passes
            elif st.familia == prereg.crossval_family:
                follows = None if st.board is None else holds_other_five(st.board)
        if follows is None:
            pending.append(f"{st.familia}/{st.variante} ({st.error})")
        out[(st.familia, st.variante)] = st.center if follows else None
    if pending:
        raise ValueError(
            f"aprobadas --etapa {etapa}: hay variantes pendientes, que no se dan por aprobadas ni por "
            f"caidas: {'; '.join(pending)}. Hay que correr lo que falta y volver a pedirlas"
        )
    return out


def cmd_aprobadas(args: argparse.Namespace) -> None:
    prereg = load_preregistro(args.prereg)
    lines, _ = read_registro(args.registro)
    centers = checked_centers(lines, prereg, args.centros)
    states = evaluate_states(lines, prereg, centers)
    payload = centers_payload(approved(states, prereg, args.etapa))
    salida = args.salida or EXPLORATORIO / f"aprobadas_{args.etapa}.json"
    write_centers(salida, payload)
    print(f"aprobadas para {args.etapa} escritas en {salida}")
    for key, center in payload.items():
        print(f"  {key}: {center}")
    if not any(center is not None for center in payload.values()):
        print(f"aviso: ninguna variante sigue a {args.etapa}", file=sys.stderr)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="report.py", description=__doc__.split("\n")[1])
    sub = parser.add_subparsers(dest="cmd", required=True)
    for name, default_out, fn in (
        ("centros", DEFAULT_CENTROS, cmd_centros),
        ("reporte", DEFAULT_SALIDA, cmd_reporte),
        ("aprobadas", None, cmd_aprobadas),  # por defecto, aprobadas_<etapa>.json
    ):
        p = sub.add_parser(name)
        p.add_argument("--registro", type=Path, default=DEFAULT_REGISTRO)
        p.add_argument("--prereg", type=Path, default=DEFAULT_PREREG)
        p.add_argument("--salida", type=Path, default=default_out)
        if name == "reporte":
            p.add_argument("--trades", type=Path, default=DEFAULT_TRADES)
        if name in ("reporte", "aprobadas"):
            p.add_argument("--centros", type=Path, default=DEFAULT_CENTROS)
        if name == "aprobadas":
            p.add_argument("--etapa", required=True, choices=APROBADAS_ETAPAS)
        p.set_defaults(fn=fn)
    args = parser.parse_args(argv)
    try:
        args.fn(args)
    except (ValueError, FileNotFoundError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
