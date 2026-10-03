"""
Esquema de market.db y external.db.

Cada CHECK se prueba insertando SQL crudo, sin pasar por la validacion en
Python: el CHECK es la red de abajo y tiene que sostenerse solo. Si alguien lo
borra "porque Python ya valida", estos tests lo ven.
"""

from __future__ import annotations

import sqlite3
import subprocess
import sys

import pytest

from sr_aurum.data.schema import (
    DDL_MARKET_V1,
    EXTERNAL_SCHEMA_VERSION,
    MARKET_SCHEMA_VERSION,
    SchemaOutdated,
    open_external_db,
    open_market_db,
)
from sr_aurum.persistence import connect, migrate, schema_version

# 2024-03-15 00:00 UTC
_TS = 1_710_460_800_000
_DAY = 1_710_460_800_000


@pytest.fixture
def market(tmp_path):
    c = open_market_db(tmp_path / "market.db")
    yield c
    c.close()


@pytest.fixture
def external(tmp_path):
    c = open_external_db(tmp_path / "external.db")
    yield c
    c.close()


def _candle(**over):
    row = {
        "venue": "spot",
        "symbol": "BTCUSDT",
        "timeframe": "1m",
        "ts_ms": _TS,
        "open": 100,
        "high": 110,
        "low": 90,
        "close": 105,
        "volume": 10,
        "quote_volume": 1000,
        "trades": 3,
        "taker_buy_volume": 4,
        "taker_buy_quote_volume": 400,
    }
    row.update(over)
    return row


def _insert_candle(conn, **over):
    row = _candle(**over)
    cols = ", ".join(row)
    marks = ", ".join("?" for _ in row)
    conn.execute(f"INSERT INTO candles ({cols}) VALUES ({marks})", list(row.values()))


def _insert_daily(conn, **over):
    row = {
        "source": "stooq",
        "symbol": "XAUUSD",
        "date_ms": _DAY,
        "open": 10,
        "high": 12,
        "low": 9,
        "close": 11,
    }
    row.update(over)
    cols = ", ".join(row)
    marks = ", ".join("?" for _ in row)
    conn.execute(f"INSERT INTO external_daily ({cols}) VALUES ({marks})", list(row.values()))


# ---------------------------------------------------------------------------
# Migraciones y apertura
# ---------------------------------------------------------------------------


def test_new_databases_are_migrated(market, external):
    assert schema_version(market) == MARKET_SCHEMA_VERSION == 2
    assert schema_version(external) == EXTERNAL_SCHEMA_VERSION == 1
    market_tables = {
        r[0] for r in market.execute("SELECT name FROM sqlite_master WHERE type IN ('table','view')")
    }
    assert {
        "candles",
        "candles_h",
        "ingest_log",
        "funding",
        "funding_info",
        "candle_quarantine",
    } <= market_tables
    ext_tables = {r[0] for r in external.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
    assert {"external_daily", "external_meta"} <= ext_tables


def test_reopen_is_idempotent(tmp_path):
    open_market_db(tmp_path / "m.db").close()
    c = open_market_db(tmp_path / "m.db")
    assert schema_version(c) == MARKET_SCHEMA_VERSION
    c.close()


def test_databases_are_separate_files(tmp_path):
    """D3: las velas y las series externas no comparten archivo."""
    m = open_market_db(tmp_path / "market.db")
    e = open_external_db(tmp_path / "external.db")
    assert m.execute("SELECT name FROM sqlite_master WHERE name = 'external_daily'").fetchone() is None
    assert e.execute("SELECT name FROM sqlite_master WHERE name = 'candles'").fetchone() is None
    m.close()
    e.close()


def test_read_only_does_not_migrate_and_rejects_outdated(tmp_path):
    connect(tmp_path / "old.db").close()  # base vacia, user_version 0
    with pytest.raises(SchemaOutdated, match="version 0"):
        open_market_db(tmp_path / "old.db", read_only=True)
    c = connect(tmp_path / "old.db")
    assert schema_version(c) == 0
    c.close()


def test_outdated_schema_closes_the_connection(tmp_path):
    """
    Despues de SchemaOutdated la conexion queda cerrada. Mientras excinfo sigue
    vivo, el traceback retiene el frame de _open y su conexion: si nadie la
    cerro, sigue abierta (en Windows, el .db queda bloqueado). Por eso el
    unlink y el chequeo van con excinfo todavia referenciado.
    """
    path = tmp_path / "old.db"
    connect(path).close()
    with pytest.raises(SchemaOutdated) as excinfo:
        open_market_db(path, read_only=True)
    frames = [e for e in excinfo.traceback if e.frame.code.name == "_open"]
    assert frames, "el traceback no pasa por _open"
    conn = frames[-1].locals["conn"]
    with pytest.raises(sqlite3.ProgrammingError, match="closed"):
        conn.execute("SELECT 1")
    for suffix in ("", "-wal", "-shm"):
        p = path.with_name(path.name + suffix)
        if p.exists():
            p.unlink()  # PermissionError en Windows si la conexion siguiera abierta
    assert excinfo.value is not None  # excinfo vivo hasta aca


def test_read_only_opens_current_schema(tmp_path):
    open_market_db(tmp_path / "m.db").close()
    c = open_market_db(tmp_path / "m.db", read_only=True)
    with pytest.raises(sqlite3.OperationalError):
        _insert_candle(c)
    c.close()


def test_wal_and_foreign_keys_are_inherited(market):
    assert market.execute("PRAGMA journal_mode").fetchone()[0].lower() == "wal"
    assert market.execute("PRAGMA foreign_keys").fetchone()[0] == 1


# ---------------------------------------------------------------------------
# CHECKs de candles
# ---------------------------------------------------------------------------


def test_valid_candle_is_accepted(market):
    _insert_candle(market)
    row = market.execute("SELECT * FROM candles_h").fetchone()
    assert row["ts_utc"] == "2024-03-15 00:00:00"
    assert row["open"] == pytest.approx(100e-8)


def test_microsecond_timestamp_is_rejected_by_check(market):
    """Un dump de spot 2025 en microsegundos, mal parseado, cae fuera de rango."""
    with pytest.raises(sqlite3.IntegrityError, match="CHECK"):
        _insert_candle(market, ts_ms=_TS * 1000)


def test_pre_binance_timestamp_is_rejected(market):
    with pytest.raises(sqlite3.IntegrityError, match="CHECK"):
        _insert_candle(market, ts_ms=60_000 * 1000)


@pytest.mark.parametrize(
    "ts,valid",
    [
        (1_500_000_000_000, True),
        (1_500_000_000_000 - 60_000, False),
        (4_102_444_800_000 - 60_000, True),
        (4_102_444_800_000, False),
    ],
    ids=["min", "min-1m", "max-1m", "max"],
)
def test_timestamp_range_edges_in_check(market, ts, valid):
    """El CHECK solo, por SQL directo: [2017-07-14, 2100-01-01)."""
    if valid:
        _insert_candle(market, ts_ms=ts)
    else:
        with pytest.raises(sqlite3.IntegrityError, match="CHECK"):
            _insert_candle(market, ts_ms=ts)


def test_off_grid_timestamp_is_rejected_by_check(market):
    with pytest.raises(sqlite3.IntegrityError, match="CHECK"):
        _insert_candle(market, ts_ms=_TS + 1)


def test_only_base_timeframe_is_storable(market):
    """F1.4: todo timeframe superior se deriva; nadie guarda 1h 'para acelerar'."""
    with pytest.raises(sqlite3.IntegrityError, match="CHECK"):
        _insert_candle(market, timeframe="1h")


@pytest.mark.parametrize(
    "over",
    [
        {"high": 104},  # high < close
        {"low": 101},  # low > open
        {"high": 89},  # high < low
        {"low": 0, "open": 1},  # low no positivo
    ],
    ids=["high<close", "low>open", "high<low", "low<=0"],
)
def test_ohlc_incoherent_is_rejected_by_check(market, over):
    with pytest.raises(sqlite3.IntegrityError, match="CHECK"):
        _insert_candle(market, **over)


@pytest.mark.parametrize(
    "over",
    [
        {"volume": -1, "taker_buy_volume": 0},
        {"quote_volume": -1},
        {"trades": -1},
        {"taker_buy_volume": 11},  # mayor que volume
        {"taker_buy_quote_volume": -1},
    ],
    ids=["volume", "quote_volume", "trades", "taker>volume", "taker_quote"],
)
def test_negative_or_inconsistent_volumes_are_rejected(market, over):
    with pytest.raises(sqlite3.IntegrityError, match="CHECK"):
        _insert_candle(market, **over)


@pytest.mark.parametrize("over", [{"venue": "coinm"}, {"symbol": "btcusdt"}, {"symbol": "BTC"}])
def test_key_domain_is_checked(market, over):
    with pytest.raises(sqlite3.IntegrityError, match="CHECK"):
        _insert_candle(market, **over)


def test_primary_key_rejects_duplicate(market):
    _insert_candle(market)
    with pytest.raises(sqlite3.IntegrityError, match="UNIQUE"):
        _insert_candle(market)


# ---------------------------------------------------------------------------
# CHECKs de funding e ingest_log
# ---------------------------------------------------------------------------


def test_funding_rate_is_not_null(market):
    """Sin NOT NULL la fila entra y el error aparece recien al leer, como TypeError."""
    with pytest.raises(sqlite3.IntegrityError, match="NOT NULL"):
        market.execute("INSERT INTO funding VALUES ('usdm_perp', 'BTCUSDT', ?, NULL, NULL)", (_TS,))


def test_spot_funding_is_rejected_by_schema(market):
    """Spot no paga funding: un evento asi aplicado a una posicion spot es un bug."""
    with pytest.raises(sqlite3.IntegrityError, match="CHECK"):
        market.execute("INSERT INTO funding VALUES ('spot', 'BTCUSDT', ?, 10000, NULL)", (_TS,))


def test_funding_time_has_no_grid_and_rate_is_signed(market):
    """F1.7: el timestamp real de la API, con sus milisegundos, entra tal cual."""
    market.execute("INSERT INTO funding VALUES ('usdm_perp', 'BTCUSDT', ?, -3750, NULL)", (_TS + 7,))
    assert market.execute("SELECT rate FROM funding").fetchone()[0] == -3750


def test_funding_time_range_is_checked(market):
    with pytest.raises(sqlite3.IntegrityError, match="CHECK"):
        market.execute("INSERT INTO funding VALUES ('usdm_perp', 'BTCUSDT', ?, 1, NULL)", (_TS * 1000,))


@pytest.mark.parametrize("hours,ok", [(1, True), (2, True), (4, True), (8, True), (3, False), (0, False)])
def test_funding_info_interval_domain(market, hours, ok):
    sql = "INSERT INTO funding_info VALUES ('usdm_perp', 'BTCUSDT', ?, ?, NULL, NULL)"
    if ok:
        market.execute(sql, (_TS, hours))
    else:
        with pytest.raises(sqlite3.IntegrityError, match="CHECK"):
            market.execute(sql, (_TS, hours))


def test_ingest_log_is_unique_per_file(market):
    sql = (
        "INSERT INTO ingest_log (venue, symbol, dataset, filename, sha256, checksum_verified, rows,"
        " ingested_at_ms) VALUES ('spot', 'BTCUSDT', 'klines-1m', 'f.zip', 'ab', 1, 10, 0)"
    )
    market.execute(sql)
    with pytest.raises(sqlite3.IntegrityError, match="UNIQUE"):
        market.execute(sql)


def test_ingest_log_checksum_verified_is_boolean(market):
    with pytest.raises(sqlite3.IntegrityError, match="CHECK"):
        market.execute(
            "INSERT INTO ingest_log (venue, symbol, dataset, filename, sha256, checksum_verified, rows,"
            " ingested_at_ms) VALUES ('spot', 'BTCUSDT', 'klines-1m', 'f.zip', 'ab', 2, 10, 0)"
        )


def _dump(conn) -> dict[str, list[tuple]]:
    """Contenido de cada tabla de la migracion 1, ordenado: para comparar antes y despues."""
    return {
        t: [tuple(r) for r in conn.execute(f"SELECT * FROM {t} ORDER BY 1, 2, 3")]
        for t in ("candles", "ingest_log", "funding", "funding_info")
    }


def test_migration_2_applies_over_a_v1_base_with_data_without_touching_it(tmp_path):
    """
    El caso de la base real: market.db creada con la migracion 1 (paso 17),
    con velas, log y funding. Abrirla con el codigo nuevo agrega la tabla de
    cuarentena y no cambia ni una fila de lo que habia.
    """
    path = tmp_path / "market.db"
    old = connect(path)
    assert migrate(old, [(1, DDL_MARKET_V1)]) == 1
    _insert_candle(old)
    _insert_candle(old, ts_ms=_TS + 60_000, close=95)
    old.execute(
        "INSERT INTO ingest_log (venue, symbol, dataset, filename, sha256, checksum_verified, rows,"
        " first_ts_ms, last_ts_ms, ingested_at_ms)"
        " VALUES ('spot', 'BTCUSDT', 'klines-1m', 'f.zip', 'ab', 1, 2, ?, ?, 7)",
        (_TS, _TS + 60_000),
    )
    old.execute(
        "INSERT INTO funding (venue, symbol, funding_time_ms, rate, mark_price)"
        " VALUES ('usdm_perp', 'BTCUSDT', ?, -5, 9)",
        (_TS + 17,),
    )
    old.commit()
    before = _dump(old)
    old.close()

    new = open_market_db(path)
    try:
        assert schema_version(new) == 2
        assert _dump(new) == before
        assert new.execute("SELECT count(*) FROM candle_quarantine").fetchone()[0] == 0
    finally:
        new.close()


def test_read_only_rejects_a_v1_base(tmp_path):
    """`gaps` y `paxg-report` abren en solo lectura: sobre una base en version 1 piden migrar."""
    old = connect(tmp_path / "market.db")
    migrate(old, [(1, DDL_MARKET_V1)])
    old.close()
    with pytest.raises(SchemaOutdated, match="version 1, se espera 2"):
        open_market_db(tmp_path / "market.db", read_only=True)


def _quarantine(**over):
    row = {
        "venue": "spot",
        "symbol": "BTCUSDT",
        "timeframe": "1m",
        "ts_ms": _TS,
        "dataset": "klines-1m",
        "filename": "BTCUSDT-1m-2024-03.zip",
        "row_num": 7,
        "reason": "OHLC incoherente",
        "raw_row": "1,2,3",
        "quarantined_at_ms": 0,
    }
    row.update(over)
    return row


def _insert_quarantine(conn, **over):
    row = _quarantine(**over)
    cols = ", ".join(row)
    marks = ", ".join("?" for _ in row)
    conn.execute(f"INSERT INTO candle_quarantine ({cols}) VALUES ({marks})", list(row.values()))


def test_quarantine_accepts_a_valid_row_and_is_unique_per_file_row(market):
    _insert_quarantine(market)
    _insert_quarantine(market, filename="BTCUSDT-1m-2024-03-15.zip")  # el mismo minuto, otro archivo
    with pytest.raises(sqlite3.IntegrityError, match="UNIQUE|PRIMARY"):
        _insert_quarantine(market)


@pytest.mark.parametrize(
    "over",
    [
        {"ts_ms": _TS + 1},  # fuera de grilla
        {"ts_ms": _TS * 1000},  # microsegundos
        {"ts_ms": 1_499_999_940_000},  # antes de Binance
        {"timeframe": "1h"},
        {"venue": "coinm"},
        {"symbol": "btcusdt"},
        {"row_num": 0},
        {"reason": ""},
        {"raw_row": ""},
    ],
    ids=["grid", "us", "pre", "tf", "venue", "symbol", "row0", "reason", "raw"],
)
def test_quarantine_checks(market, over):
    with pytest.raises(sqlite3.IntegrityError, match="CHECK"):
        _insert_quarantine(market, **over)


@pytest.mark.parametrize("col", ["reason", "raw_row", "filename", "dataset", "quarantined_at_ms"])
def test_quarantine_columns_are_not_null(market, col):
    with pytest.raises(sqlite3.IntegrityError, match="NOT NULL"):
        _insert_quarantine(market, **{col: None})


# ---------------------------------------------------------------------------
# CHECKs de external.db
# ---------------------------------------------------------------------------


def test_external_date_must_be_utc_midnight(external):
    """Una fecha localizada (medianoche de Buenos Aires) corre el dia tres horas."""
    with pytest.raises(sqlite3.IntegrityError, match="CHECK"):
        _insert_daily(external, date_ms=_DAY + 3 * 3_600_000)


def test_negative_close_is_allowed_by_schema(external):
    """WTI cerro en -37,63 el 20 de abril de 2020."""
    _insert_daily(
        external, source="fred", symbol="DCOILWTICO", open=None, high=None, low=None, close=-3763000000
    )


def test_external_close_is_not_null(external):
    with pytest.raises(sqlite3.IntegrityError, match="NOT NULL"):
        _insert_daily(external, source="fred", open=None, high=None, low=None, close=None)


def test_close_only_row_is_allowed(external):
    _insert_daily(external, source="fred", open=None, high=None, low=None)


def test_partial_ohlc_is_rejected(external):
    with pytest.raises(sqlite3.IntegrityError, match="CHECK"):
        _insert_daily(external, open=None)


def test_external_ohlc_incoherent_is_rejected(external):
    with pytest.raises(sqlite3.IntegrityError, match="CHECK"):
        _insert_daily(external, high=10, close=11)


@pytest.mark.parametrize("source", ["stoq", "yahoo"])
def test_external_unknown_source_is_rejected_by_check(external, source):
    with pytest.raises(sqlite3.IntegrityError, match="CHECK"):
        _insert_daily(external, source=source)


_META_COLS = "source, symbol, name, kind, role, fetched_at_ms, publication_lag_days"


def test_external_meta_rows_discarded_is_required(external):
    """
    Sin NOT NULL (o con DEFAULT 0), un escritor que omita la columna deja un
    conteo inventado o desconocido (CLI-S2, CLI-S3).
    """
    with pytest.raises(sqlite3.IntegrityError, match="NOT NULL"):
        external.execute(
            f"INSERT INTO external_meta ({_META_COLS}) VALUES ('fred', 'A', 'a', 'price', 'crossval', 0, 1)"
        )
    with pytest.raises(sqlite3.IntegrityError, match="NOT NULL"):
        external.execute(
            f"INSERT INTO external_meta ({_META_COLS}, rows_discarded)"
            " VALUES ('fred', 'B', 'b', 'price', 'crossval', 0, 1, NULL)"
        )


def test_external_meta_rows_discarded_is_non_negative_and_daily_since_is_optional(external):
    external.execute(
        f"INSERT INTO external_meta ({_META_COLS}, daily_since, rows_discarded)"
        " VALUES ('stooq', 'XAUUSD', 'oro', 'price', 'gold_validation', 0, 1, '1969-06-02', 717)"
    )
    external.execute(
        f"INSERT INTO external_meta ({_META_COLS}, rows_discarded)"
        " VALUES ('fred', 'C', 'c', 'price', 'crossval', 0, 1, 0)"
    )
    rows = {
        r[0]: (r[1], r[2])
        for r in external.execute("SELECT symbol, daily_since, rows_discarded FROM external_meta")
    }
    assert rows == {"XAUUSD": ("1969-06-02", 717), "C": (None, 0)}
    with pytest.raises(sqlite3.IntegrityError, match="CHECK"):
        external.execute(
            f"INSERT INTO external_meta ({_META_COLS}, rows_discarded)"
            " VALUES ('fred', 'D', 'd', 'price', 'crossval', 0, 1, -1)"
        )


def test_external_meta_publication_lag_is_required_and_at_least_one(external):
    """Un lag omitido o 0 haria disponible el cierre de d desde el principio de d: look-ahead."""
    cols = "source, symbol, name, kind, role, fetched_at_ms, rows_discarded"
    with pytest.raises(sqlite3.IntegrityError, match="NOT NULL"):
        external.execute(
            f"INSERT INTO external_meta ({cols}) VALUES ('fred', 'E', 'e', 'price', 'crossval', 0, 0)"
        )
    with pytest.raises(sqlite3.IntegrityError, match="CHECK"):
        external.execute(
            f"INSERT INTO external_meta ({cols}, publication_lag_days)"
            " VALUES ('fred', 'F', 'f', 'price', 'crossval', 0, 0, 0)"
        )
    external.execute(
        f"INSERT INTO external_meta ({cols}, publication_lag_days)"
        " VALUES ('fred', 'G', 'g', 'price', 'crossval', 0, 0, 14)"
    )


@pytest.mark.parametrize("col,val", [("kind", "ratio"), ("role", "trading")])
def test_external_meta_domains(external, col, val):
    row = {"source": "fred", "symbol": "DGS10", "name": "10y", "kind": "yield", "role": "crossval"}
    row[col] = val
    with pytest.raises(sqlite3.IntegrityError, match="CHECK"):
        external.execute(
            "INSERT INTO external_meta (source, symbol, name, kind, role, fetched_at_ms, rows_discarded,"
            " publication_lag_days) VALUES (?, ?, ?, ?, ?, 0, 0, 1)",
            list(row.values()),
        )


# ---------------------------------------------------------------------------
# Restriccion dura 2
# ---------------------------------------------------------------------------


@pytest.mark.slow
def test_data_package_does_not_import_strategy_code():
    """
    El store no importa config ni rules. Se corre en un proceso limpio: en
    este, otros tests ya importaron esos modulos.
    """
    code = (
        "import sys, sr_aurum.data\n"
        "bad = sorted(m for m in sys.modules if m.startswith(('sr_aurum.config', 'sr_aurum.rules')))\n"
        "print(','.join(bad))\n"
    )
    res = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True)
    assert res.stdout.strip() == ""
