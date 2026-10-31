package sqlite

import (
	"context"
	"path/filepath"
	"testing"

	"sr-aurum/pkg/domain"
)

func TestMarketRepoInsertAndLoad1m(t *testing.T) {
	tempDir := t.TempDir()
	dbPath := filepath.Join(tempDir, "test_repo.db")

	rwDB, err := OpenMarketReadWrite(dbPath)
	if err != nil {
		t.Fatalf("OpenMarketReadWrite falló: %v", err)
	}
	defer rwDB.Close()

	repo := NewMarketRepo(rwDB, false)
	ctx := context.Background()

	// Crear 10 velas de prueba
	baseTs := int64(1600000020000 - (1600000020000 % 60000))
	candles := make([]domain.Candle, 10)
	for i := 0; i < 10; i++ {
		candles[i] = domain.Candle{
			Timestamp: baseTs + int64(i)*60000,
			Open:      100 * domain.Scale,
			High:      105 * domain.Scale,
			Low:       95 * domain.Scale,
			Close:     102 * domain.Scale,
			Volume:    10 * domain.Scale,
		}
	}

	err = repo.InsertCandles(ctx, domain.VenueSpot, domain.Symbol("BTCUSDT"), candles)
	if err != nil {
		t.Fatalf("InsertCandles falló: %v", err)
	}

	// 1. SeriesBounds
	minTs, maxTs, count, err := repo.SeriesBounds(ctx, domain.VenueSpot, domain.Symbol("BTCUSDT"))
	if err != nil {
		t.Fatalf("SeriesBounds falló: %v", err)
	}
	if count != 10 || minTs != baseTs || maxTs != baseTs+9*60000 {
		t.Fatalf("Bounds incorrectos: min=%d, max=%d, count=%d", minTs, maxTs, count)
	}

	// 2. Load1m en rango semi-abierto [baseTs, baseTs + 5*60000) -> 5 velas
	loaded, err := repo.Load1m(ctx, domain.VenueSpot, domain.Symbol("BTCUSDT"), baseTs, baseTs+5*60000)
	if err != nil {
		t.Fatalf("Load1m falló: %v", err)
	}
	if len(loaded) != 5 {
		t.Fatalf("Esperado 5 velas, obtenido %d", len(loaded))
	}
	if loaded[0].Timestamp != baseTs || loaded[4].Timestamp != baseTs+4*60000 {
		t.Fatalf("Rango de velas incorrecto: inicio=%d, fin=%d", loaded[0].Timestamp, loaded[4].Timestamp)
	}
}

func TestMarketRepoStream(t *testing.T) {
	tempDir := t.TempDir()
	dbPath := filepath.Join(tempDir, "test_stream.db")

	rwDB, err := OpenMarketReadWrite(dbPath)
	if err != nil {
		t.Fatalf("OpenMarketReadWrite falló: %v", err)
	}
	defer rwDB.Close()

	repo := NewMarketRepo(rwDB, false)
	ctx := context.Background()

	baseTs := int64(1600000020000 - (1600000020000 % 60000))
	candles := make([]domain.Candle, 5)
	for i := 0; i < 5; i++ {
		candles[i] = domain.Candle{
			Timestamp: baseTs + int64(i)*60000,
			Open:      100 * domain.Scale,
			High:      105 * domain.Scale,
			Low:       95 * domain.Scale,
			Close:     102 * domain.Scale,
			Volume:    10 * domain.Scale,
		}
	}
	_ = repo.InsertCandles(ctx, domain.VenueSpot, domain.Symbol("BTCUSDT"), candles)

	var streamedCount int
	for c, err := range repo.Stream(ctx, domain.VenueSpot, domain.Symbol("BTCUSDT"), baseTs, baseTs+5*60000) {
		if err != nil {
			t.Fatalf("Error en streaming: %v", err)
		}
		if c.Timestamp != baseTs+int64(streamedCount)*60000 {
			t.Fatalf("Timestamp desordenado en stream: %d", c.Timestamp)
		}
		streamedCount++
	}

	if streamedCount != 5 {
		t.Fatalf("Esperado 5 velas transmitidas, obtenido %d", streamedCount)
	}
}

func TestMigrateFromLegacyDBSynthetic(t *testing.T) {
	tempDir := t.TempDir()
	legacyDBPath := filepath.Join(tempDir, "legacy.db")
	targetDBPath := filepath.Join(tempDir, "target.db")

	// Crear base legacy simulada con tabla candles (13 columnas)
	legDB, err := OpenMarketReadWrite(legacyDBPath)
	if err != nil {
		t.Fatalf("Error creando legacy db: %v", err)
	}
	ctx := context.Background()
	_, err = legDB.ExecContext(ctx, `
		CREATE TABLE candles (
			venue TEXT NOT NULL,
			symbol TEXT NOT NULL,
			timeframe TEXT NOT NULL,
			open_time INTEGER NOT NULL,
			open INTEGER NOT NULL,
			high INTEGER NOT NULL,
			low INTEGER NOT NULL,
			close INTEGER NOT NULL,
			volume INTEGER NOT NULL,
			close_time INTEGER NOT NULL,
			quote_volume INTEGER NOT NULL,
			trades INTEGER NOT NULL,
			taker_buy_volume INTEGER NOT NULL,
			PRIMARY KEY (venue, symbol, timeframe, open_time)
		);
		INSERT INTO candles VALUES ('spot', 'BTCUSDT', '1m', 1600000020000 - (1600000020000 % 60000), 100000000, 105000000, 95000000, 102000000, 10000000, 1600000079999, 1000, 50, 500);
		INSERT INTO candles VALUES ('spot', 'BTCUSDT', '1h', 1600000020000 - (1600000020000 % 60000), 100000000, 105000000, 95000000, 102000000, 10000000, 1600003599999, 1000, 50, 500);
	`)
	if err != nil {
		t.Fatalf("Error poblando legacy db: %v", err)
	}
	legDB.Close()

	// Ejecutar migración hacia targetDB
	err = MigrateFromLegacyDB(ctx, legacyDBPath, targetDBPath)
	if err != nil {
		t.Fatalf("MigrateFromLegacyDB falló: %v", err)
	}

	// Comprobar que en targetDB solo se importó la vela de 1m y tiene 6 columnas
	tgtDB, err := OpenMarketReadOnly(targetDBPath)
	if err != nil {
		t.Fatalf("Error abriendo target db: %v", err)
	}
	defer tgtDB.Close()

	var count int
	err = tgtDB.QueryRowContext(ctx, "SELECT COUNT(*) FROM candles_1m WHERE venue = 'spot' AND symbol = 'BTCUSDT';").Scan(&count)
	if err != nil {
		t.Fatalf("Error consultando target db: %v", err)
	}
	if count != 1 {
		t.Fatalf("Esperado exactamente 1 vela de 1m migrada, obtenido %d", count)
	}
}
