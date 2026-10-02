"""
Esquema de las dos bases de datos de mercado.

- `market.db`: Binance. Velas 1m, funding, log de ingesta y cuarentena de velas.
- `external.db`: series diarias externas (oro largo, validacion cruzada).

Distinta fuente, cadencia, ciclo de vida y licencia: no comparten archivo
(D3). El estado (ledger, ordenes) ira en un tercer archivo cuando exista.

Precios, volumenes y tasas se guardan como INTEGER en unidades de 1e-8 (D6):
exactos, sumables por igualdad, y convertibles a Decimal sin pasar por float.

Los CHECK no son decorativos. El de `ts_ms` convierte un dump en
microsegundos mal parseado en un error ruidoso en vez de velas del año
57.000; el de `timeframe` es F1.4 hecho esquema; el de OHLC atrapa un
corrimiento de columnas. La validacion en Python da mejores mensajes; esto es
la red de abajo.
"""

from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Final

from sr_aurum.persistence import Migration, connect, migrate, schema_version

DDL_MARKET_V1: Final = """
CREATE TABLE candles (
    venue                   TEXT    NOT NULL CHECK (venue IN ('spot', 'usdm_perp')),
    symbol                  TEXT    NOT NULL CHECK (symbol = upper(symbol)
                                                    AND length(symbol) BETWEEN 5 AND 20),
    timeframe               TEXT    NOT NULL CHECK (timeframe = '1m'),   -- F1.4 en el esquema
    -- grilla de 1m; 2017-07-14 (antes no existia Binance); 2100-01-01 (un
    -- valor en microsegundos cae por encima)
    ts_ms                   INTEGER NOT NULL CHECK (ts_ms % 60000 = 0
                                                    AND ts_ms >= 1500000000000
                                                    AND ts_ms <  4102444800000),
    open                    INTEGER NOT NULL,   -- unidades 1e-8 (D6)
    high                    INTEGER NOT NULL,
    low                     INTEGER NOT NULL,
    close                   INTEGER NOT NULL,
    volume                  INTEGER NOT NULL CHECK (volume >= 0),
    quote_volume            INTEGER NOT NULL CHECK (quote_volume >= 0),
    trades                  INTEGER NOT NULL CHECK (trades >= 0),
    taker_buy_volume        INTEGER NOT NULL CHECK (taker_buy_volume >= 0 AND taker_buy_volume <= volume),
    taker_buy_quote_volume  INTEGER NOT NULL CHECK (taker_buy_quote_volume >= 0),
    CHECK (low > 0 AND high >= low AND high >= open AND high >= close AND low <= open AND low <= close),
    PRIMARY KEY (venue, symbol, timeframe, ts_ms)
) WITHOUT ROWID;

-- Solo para lectura humana en sqlite3. El codigo no lee de aca.
CREATE VIEW candles_h AS
SELECT venue, symbol, timeframe, ts_ms,
       datetime(ts_ms / 1000, 'unixepoch') AS ts_utc,
       open / 1e8 AS open, high / 1e8 AS high, low / 1e8 AS low, close / 1e8 AS close,
       volume / 1e8 AS volume, quote_volume / 1e8 AS quote_volume, trades
FROM candles;

CREATE TABLE ingest_log (
    id                 INTEGER PRIMARY KEY,
    venue              TEXT    NOT NULL,
    symbol             TEXT    NOT NULL,
    dataset            TEXT    NOT NULL,          -- 'klines-1m', 'aggTrades'
    filename           TEXT    NOT NULL,
    sha256             TEXT    NOT NULL,
    checksum_verified  INTEGER NOT NULL CHECK (checksum_verified IN (0, 1)),
    rows               INTEGER NOT NULL,
    first_ts_ms        INTEGER,
    last_ts_ms         INTEGER,
    ingested_at_ms     INTEGER NOT NULL,
    UNIQUE (venue, symbol, dataset, filename)
);

-- Sin CHECK de grilla en funding_time_ms: se guarda el timestamp real que
-- devuelve la API. Forzar una grilla seria asumir "tres por dia" (F1.7).
CREATE TABLE funding (
    venue            TEXT    NOT NULL CHECK (venue = 'usdm_perp'),   -- spot no paga funding
    symbol           TEXT    NOT NULL,
    funding_time_ms  INTEGER NOT NULL CHECK (funding_time_ms >= 1500000000000
                                             AND funding_time_ms < 4102444800000),
    rate             INTEGER NOT NULL,            -- unidades 1e-8, con signo
    mark_price       INTEGER,                     -- unidades 1e-8; NULL si la API no lo trae
    PRIMARY KEY (venue, symbol, funding_time_ms)
) WITHOUT ROWID;

CREATE TABLE funding_info (
    venue           TEXT    NOT NULL CHECK (venue = 'usdm_perp'),
    symbol          TEXT    NOT NULL,
    fetched_at_ms   INTEGER NOT NULL,
    interval_hours  INTEGER NOT NULL CHECK (interval_hours IN (1, 2, 4, 8)),
    rate_cap        INTEGER,                      -- unidades 1e-8
    rate_floor      INTEGER,
    PRIMARY KEY (venue, symbol, fetched_at_ms)
) WITHOUT ROWID;
"""

DDL_EXTERNAL_V1: Final = """
CREATE TABLE external_daily (
    source   TEXT    NOT NULL CHECK (source IN ('stooq', 'fred', 'csv')),
    symbol   TEXT    NOT NULL,
    date_ms  INTEGER NOT NULL CHECK (date_ms % 86400000 = 0),   -- medianoche UTC
    open     INTEGER,               -- unidades 1e-8; NULL si la fuente solo da cierre (FRED)
    high     INTEGER,
    low      INTEGER,
    close    INTEGER NOT NULL,      -- puede ser negativo: WTI, 20-abr-2020
    -- Los IS NOT NULL de la segunda rama no sobran: en SQLite un CHECK que
    -- evalua a NULL aprueba, y sin ellos una fila con OHLC parcial entraria.
    CHECK ((open IS NULL AND high IS NULL AND low IS NULL)
        OR (open IS NOT NULL AND high IS NOT NULL AND low IS NOT NULL
            AND high >= low AND high >= open AND high >= close AND low <= open AND low <= close)),
    PRIMARY KEY (source, symbol, date_ms)
) WITHOUT ROWID;

-- kind existe para que nadie trate un rendimiento o un nivel como un precio.
CREATE TABLE external_meta (
    source         TEXT NOT NULL,
    symbol         TEXT NOT NULL,
    name           TEXT NOT NULL,
    kind           TEXT NOT NULL CHECK (kind IN ('price', 'yield', 'level')),
    role           TEXT NOT NULL CHECK (role IN ('gold_validation', 'crossval', 'control')),
    file_sha256    TEXT,
    fetched_at_ms  INTEGER NOT NULL,
    -- Desde cuando la serie es diaria (ISO) y cuantas filas previas de otra
    -- frecuencia se descartaron (oro de Stooq: 717, trimestrales y mensuales).
    daily_since    TEXT,
    rows_discarded INTEGER NOT NULL CHECK (rows_discarded >= 0),
    -- El dato fechado d esta disponible en d + publication_lag_days (00:00 UTC).
    -- read_daily indexa por esa disponibilidad; nunca 0 (look-ahead).
    publication_lag_days INTEGER NOT NULL CHECK (publication_lag_days >= 1),
    PRIMARY KEY (source, symbol)
);
"""

# Migracion 2 (2026-10-02, decision de Santi): cuarentena de velas. La 1 ya
# corrio en la base real (paso 17) y no se edita (seccion 4.3 del diseño).
#
# Una fila de un dump con estructura valida y valores imposibles (close_time
# que no es open_time + 59.999 ms, OHLC incoherente, volumen negativo,
# taker_buy_volume > volume) no entra a `candles`: queda aca, con el archivo,
# la fila y la fila cruda tal como vino. No se corrige nada; el minuto queda
# como hueco de una vela (D5).
#
# - `row_num` es la fila de datos, contando desde 1 despues de la cabecera:
#   la misma numeracion de los mensajes de `parse_klines`.
# - `raw_row` es la fila del CSV unida por comas. Los dumps de Binance no
#   llevan comillas, asi que es la linea original.
# - La clave es la fila del archivo, no el minuto: dos archivos (el mensual y
#   un diario) pueden traer el mismo minuto roto, y los dos se registran.
# - Se escribe en la misma transaccion que la fila de `ingest_log` del
#   archivo: hay cuarentena de un archivo si y solo si el archivo figura como
#   ingerido. Por eso el INSERT no lleva ON CONFLICT: un duplicado es un bug.
DDL_MARKET_V2: Final = """
CREATE TABLE candle_quarantine (
    venue              TEXT    NOT NULL CHECK (venue IN ('spot', 'usdm_perp')),
    symbol             TEXT    NOT NULL CHECK (symbol = upper(symbol)
                                               AND length(symbol) BETWEEN 5 AND 20),
    timeframe          TEXT    NOT NULL CHECK (timeframe = '1m'),
    -- open_time de la fila, ya en ms: en la grilla y en rango, como en candles.
    -- Una fila fuera de grilla o de rango no es una vela imposible: es un
    -- archivo roto, y falla entero.
    ts_ms              INTEGER NOT NULL CHECK (ts_ms % 60000 = 0
                                               AND ts_ms >= 1500000000000
                                               AND ts_ms <  4102444800000),
    dataset            TEXT    NOT NULL,          -- 'klines-1m', como en ingest_log
    filename           TEXT    NOT NULL,
    row_num            INTEGER NOT NULL CHECK (row_num >= 1),
    reason             TEXT    NOT NULL CHECK (length(reason) > 0),
    raw_row            TEXT    NOT NULL CHECK (length(raw_row) > 0),
    quarantined_at_ms  INTEGER NOT NULL,
    PRIMARY KEY (venue, symbol, dataset, filename, row_num)
) WITHOUT ROWID;

-- El reporte de huecos pregunta por serie y rango, como en candles.
CREATE INDEX candle_quarantine_by_series ON candle_quarantine (venue, symbol, timeframe, ts_ms);
"""

MARKET_MIGRATIONS: Final[list[Migration]] = [(1, DDL_MARKET_V1), (2, DDL_MARKET_V2)]
EXTERNAL_MIGRATIONS: Final[list[Migration]] = [(1, DDL_EXTERNAL_V1)]
MARKET_SCHEMA_VERSION: Final = max(v for v, _ in MARKET_MIGRATIONS)
EXTERNAL_SCHEMA_VERSION: Final = max(v for v, _ in EXTERNAL_MIGRATIONS)


class SchemaOutdated(RuntimeError):
    """La base abierta en modo lectura tiene un esquema anterior al del codigo."""


def _open(
    path: str | Path, migrations: list[Migration], expected: int, *, read_only: bool
) -> sqlite3.Connection:
    conn = connect(path, read_only=read_only)
    try:
        if read_only:
            version = schema_version(conn)
            if version < expected:
                raise SchemaOutdated(
                    f"{path}: esquema version {version}, se espera {expected}. "
                    "Abrir en modo escritura para migrar."
                )
        else:
            migrate(conn, migrations)
    except BaseException:
        conn.close()
        raise
    return conn


def open_market_db(path: str | Path, *, read_only: bool = False) -> sqlite3.Connection:
    """Abre `market.db`; en modo escritura aplica las migraciones pendientes."""
    return _open(path, MARKET_MIGRATIONS, MARKET_SCHEMA_VERSION, read_only=read_only)


def open_external_db(path: str | Path, *, read_only: bool = False) -> sqlite3.Connection:
    """Abre `external.db`; en modo escritura aplica las migraciones pendientes."""
    return _open(path, EXTERNAL_MIGRATIONS, EXTERNAL_SCHEMA_VERSION, read_only=read_only)
