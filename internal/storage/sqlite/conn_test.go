package sqlite

import (
	"context"
	"path/filepath"
	"testing"
)

func TestOpenMarketReadWriteAndReadOnly(t *testing.T) {
	tempDir := t.TempDir()
	dbPath := filepath.Join(tempDir, "test_market.db")

	// 1. Abrir en modo lectura/escritura y validar inicialización de esquema
	rwDB, err := OpenMarketReadWrite(dbPath)
	if err != nil {
		t.Fatalf("OpenMarketReadWrite falló: %v", err)
	}

	// Insertar una fila de prueba
	ctx := context.Background()
	_, err = rwDB.ExecContext(ctx, `
		INSERT INTO candles_1m (venue, symbol, open_time, open, high, low, close, volume)
		VALUES ('spot', 'BTCUSDT', 1500000040000 - (1500000040000 % 60000), 100000000, 105000000, 99000000, 102000000, 50000000);
	`)
	if err != nil {
		t.Fatalf("Inserción en rwDB falló: %v", err)
	}
	rwDB.Close()

	// 2. Abrir en modo estricto de solo lectura
	roDB, err := OpenMarketReadOnly(dbPath)
	if err != nil {
		t.Fatalf("OpenMarketReadOnly falló: %v", err)
	}
	defer roDB.Close()

	// Comprobar que la fila insertada se puede leer
	var count int
	err = roDB.QueryRowContext(ctx, "SELECT COUNT(*) FROM candles_1m WHERE symbol = 'BTCUSDT';").Scan(&count)
	if err != nil {
		t.Fatalf("Lectura en roDB falló: %v", err)
	}
	if count != 1 {
		t.Fatalf("Esperado 1 registro, obtenido %d", count)
	}

	// Comprobar que cualquier intento de escritura en modo ro falla por PRAGMA query_only
	_, err = roDB.ExecContext(ctx, "DELETE FROM candles_1m;")
	if err == nil {
		t.Fatal("Esperado error al intentar escribir en conexión de solo lectura (query_only)")
	}
}
