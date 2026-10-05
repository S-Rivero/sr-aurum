"""
Conexion a SQLite y versionado de esquema.

Lo que se prueba aca no es SQLite: son las dos cosas que SQLite hace mal por
defecto y que importan para un ledger.

1. `foreign_keys` viene APAGADO por defecto. Un FK declarado sin el pragma es
   decorativo: acepta huerfanos sin chistar. Aurum tenia cinco FK declarados
   y ninguno activo.
2. No hay migraciones. Sin `user_version`, cambiar el esquema de una tabla con
   anios de velas adentro se vuelve una operacion manual y riesgosa.
"""

from __future__ import annotations

import sqlite3

import pytest

from sr_aurum.persistence import connect, migrate, schema_version


@pytest.fixture
def conn(tmp_path):
    c = connect(tmp_path / "state.db")
    yield c
    c.close()


# ---------------------------------------------------------------------------
# 1. Pragmas
# ---------------------------------------------------------------------------


def test_foreign_keys_are_enforced(conn):
    conn.executescript(
        """
        CREATE TABLE parent (id INTEGER PRIMARY KEY);
        CREATE TABLE child (id INTEGER PRIMARY KEY, parent_id INTEGER REFERENCES parent(id));
        """
    )
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute("INSERT INTO child (id, parent_id) VALUES (1, 999)")


def test_wal_is_enabled(conn):
    assert conn.execute("PRAGMA journal_mode").fetchone()[0].lower() == "wal"


def test_rows_are_accessible_by_name(conn):
    conn.execute("CREATE TABLE t (a INTEGER, b TEXT)")
    conn.execute("INSERT INTO t VALUES (1, 'x')")
    row = conn.execute("SELECT * FROM t").fetchone()
    assert row["a"] == 1
    assert row["b"] == "x"


def test_parent_directory_is_created(tmp_path):
    c = connect(tmp_path / "nested" / "deep" / "state.db")
    c.close()
    assert (tmp_path / "nested" / "deep" / "state.db").is_file()


def test_read_only_connection_rejects_writes(tmp_path):
    path = tmp_path / "state.db"
    w = connect(path)
    w.execute("CREATE TABLE t (a INTEGER)")
    w.commit()
    w.close()

    r = connect(path, read_only=True)
    try:
        with pytest.raises(sqlite3.OperationalError):
            r.execute("INSERT INTO t VALUES (1)")
    finally:
        r.close()


# ---------------------------------------------------------------------------
# 2. Migraciones
# ---------------------------------------------------------------------------


def test_fresh_database_starts_at_zero(conn):
    assert schema_version(conn) == 0


def test_migrations_apply_in_order(conn):
    migrations = [
        (1, "CREATE TABLE a (id INTEGER PRIMARY KEY);"),
        (2, "CREATE TABLE b (id INTEGER PRIMARY KEY);"),
    ]
    assert migrate(conn, migrations) == 2
    tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    assert {"a", "b"} <= tables


def test_migrations_are_idempotent(conn):
    migrations = [(1, "CREATE TABLE a (id INTEGER PRIMARY KEY);")]
    migrate(conn, migrations)
    assert migrate(conn, migrations) == 1  # segunda corrida: no re-ejecuta


def test_only_pending_migrations_run(conn):
    migrate(conn, [(1, "CREATE TABLE a (id INTEGER PRIMARY KEY);")])
    migrate(
        conn,
        [
            (1, "CREATE TABLE a (id INTEGER PRIMARY KEY);"),  # ya aplicada: si corriera, falla
            (2, "CREATE TABLE b (id INTEGER PRIMARY KEY);"),
        ],
    )
    assert schema_version(conn) == 2


def test_a_failed_migration_leaves_the_previous_version(conn):
    migrate(conn, [(1, "CREATE TABLE a (id INTEGER PRIMARY KEY);")])
    with pytest.raises(sqlite3.Error):
        migrate(conn, [(2, "ESTO NO ES SQL VALIDO;")])
    assert schema_version(conn) == 1


def test_a_migration_that_fails_halfway_leaves_nothing_behind(conn):
    """
    Atomicidad: la primera sentencia crea `b`, la segunda falla. La base queda
    exactamente en la version 1, sin `b`, y la migracion corregida aplica limpio
    en el reintento (no se traba en `table b already exists`).
    """
    migrate(conn, [(1, "CREATE TABLE a (id INTEGER PRIMARY KEY);")])
    broken = "CREATE TABLE b (id INTEGER PRIMARY KEY);\nCREATE TABLE a (id INTEGER PRIMARY KEY);"
    with pytest.raises(sqlite3.OperationalError, match="already exists"):
        migrate(conn, [(2, broken)])
    assert schema_version(conn) == 1
    assert not conn.in_transaction
    tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    assert tables == {"a"}

    fixed = "CREATE TABLE b (id INTEGER PRIMARY KEY);\nCREATE INDEX b_id ON b (id);"
    assert migrate(conn, [(2, fixed)]) == 2
    tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    assert tables == {"a", "b"}


def test_a_callable_migration_that_fails_halfway_leaves_nothing_behind(conn):
    def step(c):
        c.execute("CREATE TABLE b (id INTEGER PRIMARY KEY)")
        c.execute("INSERT INTO b (id) VALUES (1)")
        raise sqlite3.IntegrityError("falla a proposito")

    with pytest.raises(sqlite3.IntegrityError, match="a proposito"):
        migrate(conn, [(1, step)])
    assert schema_version(conn) == 0
    assert conn.execute("SELECT count(*) FROM sqlite_master WHERE name='b'").fetchone()[0] == 0


def test_callable_migrations_are_supported(conn):
    def step(c):
        c.execute("CREATE TABLE built_in_python (id INTEGER PRIMARY KEY)")

    assert migrate(conn, [(1, step)]) == 1
    tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    assert "built_in_python" in tables


def test_migrations_run_sorted_even_if_declared_out_of_order(conn):
    migrations = [
        (2, "CREATE TABLE b (id INTEGER PRIMARY KEY, a_id INTEGER REFERENCES a(id));"),
        (1, "CREATE TABLE a (id INTEGER PRIMARY KEY);"),
    ]
    assert migrate(conn, migrations) == 2


def test_migrate_rejects_an_open_transaction_and_leaves_it_to_the_caller(conn):
    """
    E6: `executescript` hace COMMIT de lo pendiente antes de correr. Con una
    transaccion abierta, `migrate` confirmaria en silencio el trabajo a medio
    hacer de quien llama: lo rechaza, y el rollback de quien llama lo deshace.
    """
    conn.execute("CREATE TABLE a (id INTEGER PRIMARY KEY)")
    conn.commit()
    conn.execute("INSERT INTO a (id) VALUES (1)")  # abre una transaccion
    assert conn.in_transaction
    with pytest.raises(RuntimeError, match="transaccion abierta"):
        migrate(conn, [(1, "CREATE TABLE b (id INTEGER PRIMARY KEY);")])
    assert conn.in_transaction  # sigue siendo de quien llama
    conn.rollback()
    assert conn.execute("SELECT count(*) FROM a").fetchone()[0] == 0
    assert schema_version(conn) == 0
    assert _tables(conn) == {"a"}


def _tables(conn) -> set[str]:
    return {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}


def test_a_keyboard_interrupt_halfway_rolls_back_the_migration(conn):
    """
    E7: un Ctrl-C a mitad de una migracion no deja la transaccion abierta. Si
    quedara, un commit posterior de quien sigue usando la conexion confirmaria
    media migracion sin su numero de version.
    """

    def step(c):
        c.execute("CREATE TABLE b (id INTEGER PRIMARY KEY)")
        raise KeyboardInterrupt

    with pytest.raises(KeyboardInterrupt):
        migrate(conn, [(1, step)])
    assert not conn.in_transaction
    conn.commit()  # lo que haria quien sigue usando la conexion
    assert _tables(conn) == set()
    assert schema_version(conn) == 0


class _FailsSettingTheVersion(sqlite3.Connection):
    """Conexion que falla al fijar `user_version`, como un disco lleno en ese punto."""

    def execute(self, sql, *args):
        if sql.startswith("PRAGMA user_version ="):
            raise sqlite3.OperationalError("falla simulada al fijar la version")
        return super().execute(sql, *args)


def test_a_callable_migration_and_its_version_are_one_transaction(tmp_path):
    """
    E8: en una migracion callable el `PRAGMA user_version` va DENTRO de la
    transaccion. Si fuera despues del commit y fallara, la migracion quedaria
    aplicada con la version anterior y el reintento la aplicaria de nuevo.
    """
    flaky = sqlite3.connect(tmp_path / "state.db", factory=_FailsSettingTheVersion)
    try:

        def step(c):
            c.execute("CREATE TABLE b (id INTEGER PRIMARY KEY)")
            c.execute("INSERT INTO b (id) VALUES (1)")

        with pytest.raises(sqlite3.OperationalError, match="falla simulada"):
            migrate(flaky, [(1, step)])
        assert not flaky.in_transaction
        assert _tables(flaky) == set()
        assert schema_version(flaky) == 0
    finally:
        flaky.close()
    # el reintento, ya sin la falla, aplica limpio
    c = connect(tmp_path / "state.db")
    try:
        assert migrate(c, [(1, step)]) == 1
        assert c.execute("SELECT count(*) FROM b").fetchone()[0] == 1
    finally:
        c.close()
