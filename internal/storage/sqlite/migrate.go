package sqlite

import (
	"context"
	"fmt"
)

func MigrateFromLegacyDB(ctx context.Context, legacyDBPath, targetDBPath string) error {
	legacyDB, err := OpenMarketReadOnly(legacyDBPath)
	if err != nil {
		return fmt.Errorf("no se pudo abrir la base de datos legada en modo solo lectura: %w", err)
	}
	defer legacyDB.Close()

	targetDB, err := OpenMarketReadWrite(targetDBPath)
	if err != nil {
		return fmt.Errorf("no se pudo abrir la base de datos objetivo en modo lectura/escritura: %w", err)
	}
	defer targetDB.Close()

	query := `SELECT venue, symbol, open_time, open, high, low, close, volume FROM candles WHERE timeframe = '1m'`

	rows, err := legacyDB.QueryContext(ctx, query)
	if err != nil {
		return fmt.Errorf("error al ejecutar consulta en base de datos legada: %w", err)
	}
	defer rows.Close()

	tx, err := targetDB.BeginTx(ctx, nil)
	if err != nil {
		return fmt.Errorf("error al iniciar transacción en base de datos objetivo: %w", err)
	}
	defer tx.Rollback()

	stmt, err := tx.PrepareContext(ctx, `INSERT OR REPLACE INTO candles_1m (venue, symbol, open_time, open, high, low, close, volume) VALUES (?, ?, ?, ?, ?, ?, ?, ?)`)
	if err != nil {
		return fmt.Errorf("error al preparar sentencia de inserción: %w", err)
	}
	defer stmt.Close()

	batchSize := 5000
	batch := make([]struct {
		venueStr, symbolStr string
		ts, o, h, l, c, v   int64
	}, 0, batchSize)

	for rows.Next() {
		var venueStr, symbolStr string
		var ts, o, h, l, c, v int64

		if err := rows.Scan(&venueStr, &symbolStr, &ts, &o, &h, &l, &c, &v); err != nil {
			return fmt.Errorf("error al escanear fila: %w", err)
		}

		batch = append(batch, struct {
			venueStr, symbolStr string
			ts, o, h, l, c, v   int64
		}{venueStr, symbolStr, ts, o, h, l, c, v})

		if len(batch) >= batchSize {
			for _, item := range batch {
				_, err = stmt.ExecContext(ctx, item.venueStr, item.symbolStr, item.ts, item.o, item.h, item.l, item.c, item.v)
				if err != nil {
					return fmt.Errorf("error al insertar lote: %w", err)
				}
			}
			batch = batch[:0]
		}
	}

	if err := rows.Err(); err != nil {
		return fmt.Errorf("error durante iteración de filas: %w", err)
	}

	// Insertar el resto de los elementos del lote
	for _, item := range batch {
		_, err = stmt.ExecContext(ctx, item.venueStr, item.symbolStr, item.ts, item.o, item.h, item.l, item.c, item.v)
		if err != nil {
			return fmt.Errorf("error al insertar último lote: %w", err)
		}
	}

	if err = tx.Commit(); err != nil {
		return fmt.Errorf("error al confirmar transacción: %w", err)
	}

	return nil
}
