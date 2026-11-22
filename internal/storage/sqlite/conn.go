package sqlite

import (
	"context"
	"database/sql"
	"fmt"
	"os"
	"path/filepath"

	_ "modernc.org/sqlite"
)

// SchemaDDL define las 3 tablas oficiales de la Fase 1 optimizadas nativamente para Go.
const SchemaDDL = `
CREATE TABLE IF NOT EXISTS candles_1m (
    venue      TEXT    NOT NULL CHECK (venue IN ('spot', 'usdm_perp')),
    symbol     TEXT    NOT NULL CHECK (symbol = upper(symbol) AND length(symbol) BETWEEN 5 AND 20),
    open_time  INTEGER NOT NULL CHECK (open_time % 60000 = 0
                                    AND open_time >= 1500000000000
                                    AND open_time <  4102444800000),
    open       INTEGER NOT NULL,
    high       INTEGER NOT NULL,
    low        INTEGER NOT NULL,
    close      INTEGER NOT NULL,
    volume     INTEGER NOT NULL CHECK (volume >= 0),
    CHECK (low > 0 AND high >= low AND high >= open AND high >= close AND low <= open AND low <= close),
    PRIMARY KEY (venue, symbol, open_time)
) WITHOUT ROWID;

CREATE TABLE IF NOT EXISTS funding (
    venue            TEXT    NOT NULL CHECK (venue = 'usdm_perp'),
    symbol           TEXT    NOT NULL,
    funding_time_ms  INTEGER NOT NULL CHECK (funding_time_ms >= 1500000000000 AND funding_time_ms < 4102444800000),
    rate             INTEGER NOT NULL,
    mark_price       INTEGER,
    PRIMARY KEY (venue, symbol, funding_time_ms)
) WITHOUT ROWID;

CREATE TABLE IF NOT EXISTS candle_quarantine (
    venue              TEXT    NOT NULL CHECK (venue IN ('spot', 'usdm_perp')),
    symbol             TEXT    NOT NULL CHECK (symbol = upper(symbol) AND length(symbol) BETWEEN 5 AND 20),
    open_time          INTEGER NOT NULL CHECK (open_time % 60000 = 0
                                                AND open_time >= 1500000000000
                                                AND open_time <  4102444800000),
    dataset            TEXT    NOT NULL,
    filename           TEXT    NOT NULL,
    row_num            INTEGER NOT NULL CHECK (row_num >= 1),
    reason             TEXT    NOT NULL CHECK (length(reason) > 0),
    raw_row            TEXT    NOT NULL CHECK (length(raw_row) > 0),
    quarantined_at_ms  INTEGER NOT NULL,
    PRIMARY KEY (venue, symbol, dataset, filename, row_num)
) WITHOUT ROWID;

CREATE INDEX IF NOT EXISTS candle_quarantine_by_series ON candle_quarantine (venue, symbol, open_time);
`

// InitSchema aplica el esquema DDL sobre una conexión de base de datos.
func InitSchema(ctx context.Context, db *sql.DB) error {
	_, err := db.ExecContext(ctx, SchemaDDL)
	if err != nil {
		return fmt.Errorf("error al inicializar esquema sqlite: %w", err)
	}
	return nil
}

// OpenMarketReadOnly abre la base de datos de mercado en modo estricto de solo lectura
// con PRAGMAs afinados para lectura secuencial ultra rápida (mmap 3GB, cache 64MB).
func OpenMarketReadOnly(dbPath string) (*sql.DB, error) {
	if _, err := os.Stat(dbPath); err != nil {
		return nil, fmt.Errorf("archivo de base de datos no encontrado en %s: %w", dbPath, err)
	}

	normPath := filepath.ToSlash(dbPath)
	dsn := fmt.Sprintf("file:%s?mode=ro", normPath)
	db, err := sql.Open("sqlite", dsn)
	if err != nil {
		return nil, fmt.Errorf("error al abrir sqlite read-only %s: %w", dbPath, err)
	}

	pragmas := []string{
		"PRAGMA query_only = ON;",
		"PRAGMA mmap_size = 3221225472;", // 3 GB mmap
		"PRAGMA cache_size = -64000;",    // 64 MB cache
		"PRAGMA busy_timeout = 5000;",
	}
	for _, p := range pragmas {
		if _, err := db.Exec(p); err != nil {
			db.Close()
			return nil, fmt.Errorf("error al aplicar %s: %w", p, err)
		}
	}

	return db, nil
}

// OpenMarketReadWrite abre o crea la base de datos de mercado en modo lectura/escritura (WAL).
func OpenMarketReadWrite(dbPath string) (*sql.DB, error) {
	db, err := OpenSQLiteReadWrite(dbPath)
	if err != nil {
		return nil, err
	}

	if err := InitSchema(context.Background(), db); err != nil {
		db.Close()
		return nil, err
	}

	return db, nil
}

// OpenSQLiteReadWrite abre o crea una base de datos SQLite genérica en modo lectura/escritura (WAL) sin aplicar SchemaDDL de market.db (Refuerzo R4).
func OpenSQLiteReadWrite(dbPath string) (*sql.DB, error) {
	dir := filepath.Dir(dbPath)
	if err := os.MkdirAll(dir, 0755); err != nil {
		return nil, fmt.Errorf("no se pudo crear directorio %s: %w", dir, err)
	}

	db, err := sql.Open("sqlite", dbPath)
	if err != nil {
		return nil, fmt.Errorf("error al abrir sqlite read-write %s: %w", dbPath, err)
	}

	pragmas := []string{
		"PRAGMA journal_mode = WAL;",
		"PRAGMA synchronous = NORMAL;",
		"PRAGMA busy_timeout = 5000;",
	}
	for _, p := range pragmas {
		if _, err := db.Exec(p); err != nil {
			db.Close()
			return nil, fmt.Errorf("error al aplicar %s: %w", p, err)
		}
	}

	return db, nil
}
