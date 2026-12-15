package sqlite

import (
	"path/filepath"
	"strings"
	"testing"
)

func TestOpenSQLiteReadWrite_WALWithoutMarketSchemaR4(t *testing.T) {
	dbPath := filepath.Join(t.TempDir(), "research.db")
	db, err := OpenSQLiteReadWrite(dbPath)
	if err != nil {
		t.Fatalf("OpenSQLiteReadWrite falló: %v", err)
	}
	if db == nil {
		t.Fatal("OpenSQLiteReadWrite retornó db nil")
	}
	defer db.Close()

	var journalMode string
	if err := db.QueryRow(`PRAGMA journal_mode;`).Scan(&journalMode); err != nil {
		t.Fatalf("PRAGMA journal_mode falló: %v", err)
	}
	if !strings.EqualFold(journalMode, "wal") {
		t.Fatalf("journal_mode esperado 'wal', obtenido %q", journalMode)
	}

	// Refuerzo R4: OpenSQLiteReadWrite NO debe aplicar SchemaDDL de market.db (candles_1m no debe existir).
	var tblName string
	err = db.QueryRow(`SELECT name FROM sqlite_master WHERE type = 'table' AND name = 'candles_1m'`).Scan(&tblName)
	if err == nil {
		t.Fatalf("OpenSQLiteReadWrite no debía crear la tabla %q de market.db (Refuerzo R4)", tblName)
	}

	if _, err := db.Exec(`CREATE TABLE test_custom (id INTEGER PRIMARY KEY, val TEXT); INSERT INTO test_custom (id, val) VALUES (1, 'ok');`); err != nil {
		t.Fatalf("escritura sobre tabla propia en OpenSQLiteReadWrite falló: %v", err)
	}
	var got string
	if err := db.QueryRow(`SELECT val FROM test_custom WHERE id = 1`).Scan(&got); err != nil {
		t.Fatalf("lectura sobre tabla propia falló: %v", err)
	}
	if got != "ok" {
		t.Fatalf("valor esperado 'ok', obtenido %q", got)
	}
}
