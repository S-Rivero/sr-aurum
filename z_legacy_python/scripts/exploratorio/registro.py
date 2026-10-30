"""
Registro de corridas del exploratorio: `docs/research/exploratorio/corridas.jsonl`
(EXPLORATORIO_DISENO.md, secciones 3 y 4, y la extension de 2.1 para la tanda 2).

QUE GARANTIZA
-------------
- Solo se agrega. Cada corrida escribe una linea al empezar (`inicio`) y otra
  al terminar (`fin`), tambien si termina con error: un crash con salida vista
  deja rastro. Una corrida con bug no se borra: se anula con motivo
  (`anulacion`).
- Cada linea lleva `hash_anterior`, el sha256 de los bytes de la linea anterior
  (sin el salto de linea); la primera lleva 64 ceros. `verificar` recorre la
  cadena entera.
- Todas las lineas tienen todos los campos de la seccion 4 (`FIELDS`), con null
  donde no aplica, y `run_id` unico (uuid4).
- Con la linea de fin se escribe `trades/<run_id>.jsonl` al lado del registro:
  una linea por trade con los campos de `trades_hash` (side, entry_time,
  exit_time en ISO UTC, entry_price, exit_price, reason).
- JSON sin NaN: un `nan` se escribe null; `inf` y `-inf` como los strings "inf"
  y "-inf" (la extension de 2.1 lo fija para el exceso de timing; aca vale para
  todo valor no finito, como el profit factor sin perdedores).

Las comprobaciones de git del runner (seccion 3, "Orden") tambien viven aca:
arbol limpio salvo el registro y los trades, y `holdout.yaml` y
`exploratorio.yaml` iguales a HEAD.

CLI (no toca datos):
    python scripts/exploratorio/registro.py verificar [--registro RUTA]
    python scripts/exploratorio/registro.py anular RUN_ID --motivo TEXTO [--registro RUTA]
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import subprocess
import sys
import uuid
from collections.abc import Iterable, Mapping, Sequence
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any, Final

import numpy as np
import pandas as pd

REPO: Final = Path(__file__).resolve().parents[2]
# Rutas del registro versionado, relativas a la raiz del repo.
REGISTRO_REL: Final = "docs/research/exploratorio/corridas.jsonl"
TRADES_REL: Final = "docs/research/exploratorio/trades"
DEFAULT_REGISTRO: Final = REPO / REGISTRO_REL

GENESIS: Final = "0" * 64
EVENTOS: Final = ("inicio", "fin", "anulacion")
ETAPAS: Final = ("benchmark", "descubrimiento", "sensibilidad", "verificacion", "chicas", "crossval")

# Campos de cada linea (seccion 4), en este orden, mas el hash encadenado.
FIELDS: Final = (
    "run_id",
    "evento",
    "ts_utc",
    "git_commit",
    "etapa",
    "familia",
    "variante",
    "params",
    "instrumento",
    "serie_precio",
    "serie_funding",
    "tf",
    "ventana",
    "trade_start",
    "on_gap",
    "velas_incompletas",
    "trades_junto_a_hueco",
    "costo",
    "exposure",
    "trades_hash",
    "eventos_funding",
    "conflicts",
    "ruined_at",
    "metricas",
    "cuenta_en_N",
    "nota",
    "hash_anterior",
)
# Los que pone el registro; el resto los pasa quien escribe la linea.
_OWN_FIELDS: Final = frozenset({"run_id", "evento", "ts_utc", "git_commit", "hash_anterior"})
# Los que una anulacion copia de la linea de inicio, para que se lea sola.
_ID_FIELDS: Final = ("etapa", "familia", "variante", "params", "instrumento", "serie_precio", "tf", "ventana")

# Forma de `metricas` (extension de 2.1): {"total": M, "long": M, "short": M, "long_sin_funding": M}.
METRICAS_KEYS: Final = ("total", "long", "short", "long_sin_funding")
CAGR_DD_KEYS: Final = ("exposure", "cagr", "max_dd", "reached")
# Las de equity: solo en "total" y "long_sin_funding" (el equity de la corrida es uno).
# `cagr_real` (D1, seccion 4): el CAGR del equity deflactado con el IPC; va donde va `cagr`, y
# ademas es null si quien corre no tiene IPC o el IPC no estaba publicado al empezar la ventana.
EQUITY_KEYS: Final = (
    "cagr",
    "cagr_real",
    "max_dd",
    "calmar",
    "sharpe",
    "longest_flat_days",
    "adverse_dd",
    "cagr_dd20",
    "cagr_dd33",
)
M_KEYS: Final = (
    "cagr",
    "cagr_real",
    "max_dd",
    "calmar",
    "sharpe",
    "longest_flat_days",
    "adverse_dd",
    "timing_excess",
    "cagr_dd20",
    "cagr_dd33",
    "n",
    "expectancy",
    "profit_factor",
    "win_rate",
    "payoff",
    "max_losing_streak",
    "funding_pct",
    "bars_median",
    "bars_p90",
    "hours_median",
    "hours_p90",
    "mae_median",
    "mae_max",
    "mfe_median",
    "mfe_max",
    "breakeven_cost",
    "breakeven_cost_log",
)
TRADE_FIELDS: Final = ("side", "entry_time", "exit_time", "entry_price", "exit_price", "reason")


class RegistroCorrupto(ValueError):
    """La cadena de hashes no cierra, o una linea no cumple el formato."""


class Rechazo(RuntimeError):
    """Una precondicion del runner no se cumple (arbol sucio, config distinta de HEAD)."""


# ---------------------------------------------------------------------------
# Valores
# ---------------------------------------------------------------------------


def iso(ts: pd.Timestamp | datetime | None) -> str | None:
    """Instante en ISO 8601 UTC con sufijo Z. Sin zona es error: nada se adivina."""
    if ts is None:
        return None
    ts = pd.Timestamp(ts)
    if ts.tz is None:
        raise ValueError(f"instante sin zona horaria: {ts}")
    return ts.tz_convert("UTC").isoformat().replace("+00:00", "Z")


def json_safe(value: Any) -> Any:
    """
    `value` listo para JSON estricto: NaN -> None, inf -> "inf", -inf -> "-inf",
    enteros y floats de numpy -> de Python, instantes -> ISO UTC, tuplas -> listas.
    Un tipo desconocido es `TypeError`: no se convierte a string a ciegas.
    """
    if value is None or isinstance(value, str | bool):
        return value
    if isinstance(value, np.bool_):
        return bool(value)
    if isinstance(value, int | np.integer):
        return int(value)
    if isinstance(value, float | np.floating):
        v = float(value)
        if math.isnan(v):
            return None
        if math.isinf(v):
            return "inf" if v > 0 else "-inf"
        return v
    if isinstance(value, pd.Timestamp | datetime):
        return iso(value)
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, Mapping):
        return {str(k): json_safe(v) for k, v in value.items()}
    if isinstance(value, list | tuple):
        return [json_safe(v) for v in value]
    raise TypeError(f"valor sin conversion a JSON: {type(value).__name__} {value!r}")


def dumps(obj: Any) -> str:
    """Una linea de JSON estricto (sin NaN ni Infinity), ASCII, compacta."""
    return json.dumps(json_safe(obj), ensure_ascii=True, allow_nan=False, separators=(",", ":"))


def empty_m() -> dict:
    """Un M con todas sus claves en null."""
    return dict.fromkeys(M_KEYS)


def _sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def _now() -> str:
    return iso(pd.Timestamp(datetime.now(UTC)))


# ---------------------------------------------------------------------------
# Git (seccion 3, "Orden")
# ---------------------------------------------------------------------------


def _git(repo: Path, *args: str, check: bool = True) -> subprocess.CompletedProcess:
    return subprocess.run(["git", *args], cwd=repo, capture_output=True, text=True, check=check)


def head_commit(repo: Path = REPO) -> str:
    return _git(repo, "rev-parse", "HEAD").stdout.strip()


def dirty_paths(repo: Path = REPO) -> list[str]:
    """
    Rutas modificadas, agregadas, borradas o sin seguir (no ignoradas) respecto
    de HEAD, salvo el registro versionado y su carpeta de trades.
    """
    out = _git(repo, "status", "--porcelain=v1", "-z", "--untracked-files=all").stdout
    entries = out.split("\0")
    paths: list[str] = []
    i = 0
    while i < len(entries):
        entry = entries[i]
        i += 1
        if not entry:
            continue
        status, path = entry[:2], entry[3:]
        paths.append(path)
        if status[0] in "RC":  # renombre o copia: la entrada siguiente es la ruta de origen
            paths.append(entries[i])
            i += 1
    return [p for p in paths if p != REGISTRO_REL and not p.startswith(TRADES_REL + "/")]


def check_clean_tree(repo: Path = REPO) -> None:
    dirty = dirty_paths(repo)
    if dirty:
        shown = ", ".join(dirty[:10]) + (" ..." if len(dirty) > 10 else "")
        raise Rechazo(
            f"arbol sucio: {len(dirty)} rutas distintas de HEAD ({shown}). El runner solo corre "
            f"con todo commiteado (salvo {REGISTRO_REL} y {TRADES_REL}/), asi el commit anotado es "
            f"el codigo que corrio"
        )


def check_matches_head(paths: Iterable[str], repo: Path = REPO) -> None:
    """Cada ruta (relativa al repo) esta en git y es igual a HEAD, en el indice y en el disco."""
    for rel in paths:
        if _git(repo, "ls-files", "--error-unmatch", "--", rel, check=False).returncode != 0:
            raise Rechazo(f"{rel} no esta en git: el runner corre solo con la config versionada")
        if _git(repo, "diff", "--quiet", "HEAD", "--", rel, check=False).returncode != 0:
            raise Rechazo(f"{rel} difiere de HEAD: el runner se niega (seccion 3, Orden)")


# ---------------------------------------------------------------------------
# Lectura y verificacion
# ---------------------------------------------------------------------------


def read_lines(path: Path) -> tuple[list[dict], str, int]:
    """
    (lineas parseadas, hash de la ultima linea, bytes del archivo). Verifica la
    cadena, los campos y los eventos de cada `run_id`. Archivo ausente o vacio:
    ([], GENESIS, 0). `RegistroCorrupto` si algo no cierra.
    """
    if not path.exists():
        return [], GENESIS, 0
    raw = path.read_bytes()
    if raw and not raw.endswith(b"\n"):
        raise RegistroCorrupto(f"{path}: la ultima linea no termina en salto de linea (escritura cortada?)")
    lines: list[dict] = []
    previous = GENESIS
    state: dict[str, str] = {}  # run_id -> abierta, cerrada, anulada
    for n, chunk in enumerate(raw.split(b"\n")[:-1], start=1):
        where = f"{path}:{n}"
        if b"\r" in chunk:
            raise RegistroCorrupto(f"{where}: hay un retorno de carro (el registro es LF)")
        try:
            line = json.loads(chunk.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as e:
            raise RegistroCorrupto(f"{where}: no es JSON: {e}") from None
        if not isinstance(line, dict) or tuple(line) != FIELDS:
            raise RegistroCorrupto(f"{where}: los campos no son los de la seccion 4 ({FIELDS})")
        if line["hash_anterior"] != previous:
            raise RegistroCorrupto(
                f"{where}: hash_anterior {line['hash_anterior']} no es el de la linea anterior {previous}"
            )
        run_id, evento = line["run_id"], line["evento"]
        if evento not in EVENTOS:
            raise RegistroCorrupto(f"{where}: evento invalido {evento!r}")
        current = state.get(run_id)
        if evento == "inicio" and current is not None:
            raise RegistroCorrupto(f"{where}: run_id {run_id} repetido")
        if evento == "fin" and current != "abierta":
            raise RegistroCorrupto(f"{where}: fin de {run_id} sin un inicio abierto ({current})")
        if evento == "anulacion" and current not in ("abierta", "cerrada"):
            raise RegistroCorrupto(f"{where}: anulacion de {run_id}, que no existe o ya esta anulada")
        state[run_id] = {"inicio": "abierta", "fin": "cerrada", "anulacion": "anulada"}[evento]
        lines.append(line)
        previous = _sha(chunk)
    return lines, previous, len(raw)


# ---------------------------------------------------------------------------
# Escritura
# ---------------------------------------------------------------------------


class Registro:
    """
    El registro abierto para agregar. Verifica la cadena al abrir y, antes de
    cada linea, que nadie mas haya escrito (el tamaño del archivo es el que dejo
    la linea anterior). Una sola instancia por proceso y por archivo.
    """

    def __init__(self, path: Path, *, commit: str) -> None:
        self.path = Path(path)
        self.trades_dir = self.path.parent / "trades"
        self.commit = commit
        lines, self._last, self._size = read_lines(self.path)
        self._state: dict[str, dict] = {}
        for line in lines:
            if line["evento"] == "inicio":
                self._state[line["run_id"]] = {"open": True, "inicio": line}
            elif line["evento"] == "fin":
                self._state[line["run_id"]]["open"] = False
            else:
                self._state[line["run_id"]]["anulada"] = True

    def _append(self, run_id: str, evento: str, fields: Mapping[str, Any]) -> dict:
        unknown = sorted(set(fields) - set(FIELDS))
        own = sorted(set(fields) & _OWN_FIELDS)
        if unknown or own:
            raise KeyError(f"campos fuera de la seccion 4 {unknown} o que pone el registro {own}")
        line = dict.fromkeys(FIELDS)
        line.update(fields)
        line.update(
            run_id=run_id, evento=evento, ts_utc=_now(), git_commit=self.commit, hash_anterior=self._last
        )
        text = dumps(line)
        raw = text.encode("ascii")
        self.path.parent.mkdir(parents=True, exist_ok=True)
        size = self.path.stat().st_size if self.path.exists() else 0
        if size != self._size:
            raise RegistroCorrupto(
                f"{self.path} cambio desde la ultima linea de este proceso ({self._size} -> {size} bytes): "
                f"otro proceso escribe el registro"
            )
        with self.path.open("ab") as fh:
            fh.write(raw + b"\n")
            fh.flush()
            os.fsync(fh.fileno())
        self._last = _sha(raw)
        self._size += len(raw) + 1
        return json.loads(text)

    def inicio(self, **fields: Any) -> str:
        """Escribe la linea de inicio y devuelve el `run_id` nuevo."""
        run_id = uuid.uuid4().hex
        if run_id in self._state:  # imposible con uuid4; si pasa, que se vea
            raise RegistroCorrupto(f"run_id {run_id} repetido")
        line = self._append(run_id, "inicio", fields)
        self._state[run_id] = {"open": True, "inicio": line}
        return run_id

    def fin(self, run_id: str, *, trades: Sequence[dict] | None = None, **fields: Any) -> None:
        """
        Escribe `trades/<run_id>.jsonl` (si `trades` no es None) y despues la
        linea de fin. Un `run_id` sin inicio abierto es error.
        """
        state = self._state.get(run_id)
        if state is None or not state["open"]:
            raise KeyError(f"run_id {run_id} sin inicio abierto en este registro")
        if trades is not None:
            self.write_trades(run_id, trades)
        self._append(run_id, "fin", fields)
        state["open"] = False

    def anular(self, run_id: str, motivo: str) -> None:
        """Linea de anulacion con motivo. No borra nada."""
        if not motivo.strip():
            raise ValueError("una anulacion necesita motivo")
        state = self._state.get(run_id)
        if state is None:
            raise KeyError(f"run_id {run_id} no esta en el registro")
        if state.get("anulada"):
            raise ValueError(f"run_id {run_id} ya esta anulada")
        copied = {k: state["inicio"][k] for k in _ID_FIELDS}
        self._append(run_id, "anulacion", {**copied, "nota": motivo})
        state["anulada"] = True

    def write_trades(self, run_id: str, trades: Sequence[dict]) -> Path:
        """`trades/<run_id>.jsonl`, una linea por trade; nunca pisa un archivo que ya existe."""
        self.trades_dir.mkdir(parents=True, exist_ok=True)
        path = self.trades_dir / f"{run_id}.jsonl"
        body = "".join(dumps({k: t[k] for k in TRADE_FIELDS}) + "\n" for t in trades)
        with path.open("xb") as fh:
            fh.write(body.encode("ascii"))
            fh.flush()
            os.fsync(fh.fileno())
        return path


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="registro.py", description=__doc__.split("\n\n")[0])
    parser.add_argument("--registro", type=Path, default=DEFAULT_REGISTRO)
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("verificar", help="recorre la cadena de hashes y los eventos de cada run_id")
    anular = sub.add_parser("anular", help="anula una corrida con motivo (no borra nada)")
    anular.add_argument("run_id")
    anular.add_argument("--motivo", required=True)
    args = parser.parse_args(argv)

    try:
        if args.cmd == "verificar":
            lines, last, _ = read_lines(args.registro)
            runs = {line["run_id"] for line in lines}
            print(f"{args.registro}: {len(lines)} lineas, {len(runs)} run_id, cadena OK, ultimo hash {last}")
            return 0
        reg = Registro(args.registro, commit=head_commit())
        reg.anular(args.run_id, args.motivo)
        print(f"{args.run_id}: anulada")
        return 0
    except (RegistroCorrupto, KeyError, ValueError) as e:
        print(f"registro.py: error: {e.args[0] if e.args else e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
