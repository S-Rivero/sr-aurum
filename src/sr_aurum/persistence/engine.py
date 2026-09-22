"""
Conexion a SQLite y versionado de esquema.

SQLite directo con SQL explicito. Sin ORM: el ledger tiene que ser legible de
punta a punta por una persona que audita, y un ORM esconde exactamente lo que
hay que poder leer.

Que guarda SQLite: ESTADO durable — velas, ordenes, fills, posiciones, asientos
del ledger. La CONFIG de estrategias no: esa vive en YAML versionado en git
(ver sr_aurum.config).

Decisiones:
- `foreign_keys = ON` en cada conexion. SQLite las ignora por defecto, asi que
  un FK declarado sin este pragma es decorativo.
- WAL: permite un escritor y varios lectores a la vez sin bloquear.
- `user_version` como numero de migracion. Sin framework: una lista de pasos
  SQL en orden. Se necesita desde el dia uno porque cambiar el esquema de una
  tabla de velas con anios de historia despues no es opcion.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Callable, Sequence
from pathlib import Path

# Una migracion es (version_destino, sql | callable). Se aplican en orden,
# saltando las que ya corrieron segun PRAGMA user_version.
Migration = tuple[int, str | Callable[[sqlite3.Connection], None]]


def connect(db_path: str | Path, *, read_only: bool = False) -> sqlite3.Connection:
    """
    Abre una conexion con los pragmas del proyecto.

    La conexion se pasa explicita a cada repo: sin globals, storage swappeable
    y tests con la DB en tmp_path.
    """
    path = Path(db_path)
    path.parent.mkdir(parents=True, exist_ok=True)

    if read_only:
        conn = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    else:
        conn = sqlite3.connect(path, timeout=30.0)

    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    if not read_only:
        conn.execute("PRAGMA journal_mode = WAL")
        conn.execute("PRAGMA synchronous = NORMAL")
    return conn


def schema_version(conn: sqlite3.Connection) -> int:
    """Version de esquema actual de la base."""
    return int(conn.execute("PRAGMA user_version").fetchone()[0])


def migrate(conn: sqlite3.Connection, migrations: Sequence[Migration]) -> int:
    """
    Aplica las migraciones pendientes en orden y devuelve la version final.

    Cada migracion corre en su propia transaccion: si falla, la base queda en
    la version anterior y no a mitad de camino.
    """
    current = schema_version(conn)
    for version, step in sorted(migrations, key=lambda m: m[0]):
        if version <= current:
            continue
        try:
            if callable(step):
                step(conn)
            else:
                conn.executescript(step)
            # user_version no acepta parametros ligados; version es int validado.
            conn.execute(f"PRAGMA user_version = {int(version)}")
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        current = version
    return current
