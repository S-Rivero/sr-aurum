package sqlite

import (
	"context"
	"database/sql"
	"errors"
	"iter"

	"sr-aurum/pkg/domain"
)

// MarketRepo gestiona la persistencia de datos de mercado en SQLite (tabla candles_1m, funding, candle_quarantine).
// Soporta modo solo lectura (readOnly) con mapeo en memoria para ultra-alta performance en backtesting.
type MarketRepo struct {
	db       *sql.DB
	readOnly bool
}

// NewMarketRepo construye un nuevo repositorio de mercado sobre una conexión sql.DB existente.
func NewMarketRepo(db *sql.DB, readOnly bool) *MarketRepo {
	return &MarketRepo{
		db:       db,
		readOnly: readOnly,
	}
}

// Load1m carga secuencialmente las velas de 1m en el rango semi-abierto [fromTsMs, toTsMs).
// Pre-asigna con precisión matemática la capacidad del slice destino para minimizar alocaciones en el heap.
func (r *MarketRepo) Load1m(ctx context.Context, venue domain.VenueType, symbol domain.Symbol, fromTsMs, toTsMs domain.Timestamp) ([]domain.Candle, error) {
	if toTsMs <= fromTsMs {
		return []domain.Candle{}, nil
	}

	capacity := int64(toTsMs-fromTsMs) / 60000
	candles := make([]domain.Candle, 0, capacity)

	query := `SELECT open_time, open, high, low, close, volume 
	          FROM candles_1m 
	          WHERE venue = ? AND symbol = ? AND open_time >= ? AND open_time < ? 
	          ORDER BY open_time ASC`

	rows, err := r.db.QueryContext(ctx, query, venue.String(), symbol.String(), fromTsMs.Raw(), toTsMs.Raw())
	if err != nil {
		return nil, err
	}
	defer rows.Close()

	for rows.Next() {
		var ts, o, h, l, c, v int64
		if err := rows.Scan(&ts, &o, &h, &l, &c, &v); err != nil {
			return nil, err
		}
		candles = append(candles, domain.Candle{
			Timestamp: domain.Timestamp(ts),
			Open:      domain.Price(o),
			High:      domain.Price(h),
			Low:       domain.Price(l),
			Close:     domain.Price(c),
			Volume:    domain.Qty(v),
		})
	}

	if err := rows.Err(); err != nil {
		return nil, err
	}

	return candles, nil
}

// Stream transmite velas de 1m una a una mediante un iterador de Go 1.23 (iter.Seq2).
// Permite procesar historiales masivos de millones de velas con 0 consumo de RAM en buffers de slices.
func (r *MarketRepo) Stream(ctx context.Context, venue domain.VenueType, symbol domain.Symbol, fromTsMs, toTsMs domain.Timestamp) iter.Seq2[domain.Candle, error] {
	return func(yield func(domain.Candle, error) bool) {
		query := `SELECT open_time, open, high, low, close, volume 
		          FROM candles_1m 
		          WHERE venue = ? AND symbol = ? AND open_time >= ? AND open_time < ? 
		          ORDER BY open_time ASC`

		rows, err := r.db.QueryContext(ctx, query, venue.String(), symbol.String(), fromTsMs.Raw(), toTsMs.Raw())
		if err != nil {
			yield(domain.Candle{}, err)
			return
		}
		defer rows.Close()

		for rows.Next() {
			var ts, o, h, l, c, v int64
			if err := rows.Scan(&ts, &o, &h, &l, &c, &v); err != nil {
				yield(domain.Candle{}, err)
				return
			}
			if !yield(domain.Candle{
				Timestamp: domain.Timestamp(ts),
				Open:      domain.Price(o),
				High:      domain.Price(h),
				Low:       domain.Price(l),
				Close:     domain.Price(c),
				Volume:    domain.Qty(v),
			}, nil) {
				return
			}
		}

		if err := rows.Err(); err != nil {
			yield(domain.Candle{}, err)
		}
	}
}

// SeriesBounds consulta de forma agregada los timestamps extremos (mínimo y máximo) y el total de velas registradas.
func (r *MarketRepo) SeriesBounds(ctx context.Context, venue domain.VenueType, symbol domain.Symbol) (minTsMs, maxTsMs domain.Timestamp, count int64, err error) {
	query := `SELECT COALESCE(MIN(open_time),0), COALESCE(MAX(open_time),0), COUNT(*) 
	          FROM candles_1m 
	          WHERE venue = ? AND symbol = ?`

	var minRaw, maxRaw int64
	row := r.db.QueryRowContext(ctx, query, venue.String(), symbol.String())
	err = row.Scan(&minRaw, &maxRaw, &count)
	return domain.Timestamp(minRaw), domain.Timestamp(maxRaw), count, err
}

// LoadFunding recupera el historial de tasas de financiamiento para un par en el rango [fromTsMs, toTsMs).
func (r *MarketRepo) LoadFunding(ctx context.Context, venue domain.VenueType, symbol domain.Symbol, fromTsMs, toTsMs domain.Timestamp) ([]domain.FundingEvent, error) {
	query := `SELECT venue, symbol, funding_time_ms, rate, mark_price 
	          FROM funding 
	          WHERE venue = ? AND symbol = ? AND funding_time_ms >= ? AND funding_time_ms < ? 
	          ORDER BY funding_time_ms ASC`

	rows, err := r.db.QueryContext(ctx, query, venue.String(), symbol.String(), fromTsMs.Raw(), toTsMs.Raw())
	if err != nil {
		return nil, err
	}
	defer rows.Close()

	events := make([]domain.FundingEvent, 0)

	for rows.Next() {
		var vStr, sStr string
		var fTime, rate int64
		var markPrice sql.NullInt64

		if err := rows.Scan(&vStr, &sStr, &fTime, &rate, &markPrice); err != nil {
			return nil, err
		}

		events = append(events, domain.FundingEvent{
			Venue:         domain.VenueType(vStr),
			Symbol:        domain.Symbol(sStr),
			FundingTimeMs: domain.Timestamp(fTime),
			Rate:          domain.Rate(rate),
			MarkPrice:     domain.Price(markPrice.Int64),
			HasMarkPrice:  markPrice.Valid,
		})
	}

	if err := rows.Err(); err != nil {
		return nil, err
	}

	return events, nil
}

// LoadQuarantined recupera los registros de velas anómalas aisladas durante la ingesta para un par determinado.
func (r *MarketRepo) LoadQuarantined(ctx context.Context, venue domain.VenueType, symbol domain.Symbol) ([]domain.QuarantinedCandle, error) {
	query := `SELECT venue, symbol, open_time, dataset, filename, row_num, reason, raw_row, quarantined_at_ms 
	          FROM candle_quarantine 
	          WHERE venue = ? AND symbol = ? 
	          ORDER BY open_time ASC`

	rows, err := r.db.QueryContext(ctx, query, venue.String(), symbol.String())
	if err != nil {
		return nil, err
	}
	defer rows.Close()

	records := make([]domain.QuarantinedCandle, 0)

	for rows.Next() {
		var vStr, sStr, dataset, filename, reason, rawRow string
		var tsMs, rowNum, quarantinedAtMs int64

		if err := rows.Scan(&vStr, &sStr, &tsMs, &dataset, &filename, &rowNum, &reason, &rawRow, &quarantinedAtMs); err != nil {
			return nil, err
		}

		records = append(records, domain.QuarantinedCandle{
			Venue:           domain.VenueType(vStr),
			Symbol:          domain.Symbol(sStr),
			TsMs:            domain.Timestamp(tsMs),
			Dataset:         dataset,
			Filename:        filename,
			RowNum:          rowNum,
			Reason:          reason,
			RawRow:          rawRow,
			QuarantinedAtMs: domain.Timestamp(quarantinedAtMs),
		})
	}

	if err := rows.Err(); err != nil {
		return nil, err
	}

	return records, nil
}

// InsertCandles inserta o reemplaza un lote de velas de 1m en una única transacción atómica.
func (r *MarketRepo) InsertCandles(ctx context.Context, venue domain.VenueType, symbol domain.Symbol, candles []domain.Candle) error {
	if r.readOnly {
		return errors.New("operación denegada: MarketRepo en modo solo lectura")
	}

	tx, err := r.db.BeginTx(ctx, nil)
	if err != nil {
		return err
	}
	defer tx.Rollback()

	query := `INSERT OR REPLACE INTO candles_1m (venue, symbol, open_time, open, high, low, close, volume) 
	          VALUES (?, ?, ?, ?, ?, ?, ?, ?)`

	stmt, err := tx.PrepareContext(ctx, query)
	if err != nil {
		return err
	}
	defer stmt.Close()

	for _, c := range candles {
		_, err = stmt.ExecContext(ctx, venue.String(), symbol.String(), c.Timestamp.Raw(), c.Open.Raw(), c.High.Raw(), c.Low.Raw(), c.Close.Raw(), c.Volume.Raw())
		if err != nil {
			return err
		}
	}

	return tx.Commit()
}

// InsertFunding inserta o reemplaza eventos de funding fee en una única transacción atómica.
func (r *MarketRepo) InsertFunding(ctx context.Context, events []domain.FundingEvent) error {
	if r.readOnly {
		return errors.New("operación denegada: MarketRepo en modo solo lectura")
	}

	tx, err := r.db.BeginTx(ctx, nil)
	if err != nil {
		return err
	}
	defer tx.Rollback()

	query := `INSERT OR REPLACE INTO funding (venue, symbol, funding_time_ms, rate, mark_price) 
	          VALUES (?, ?, ?, ?, ?)`

	stmt, err := tx.PrepareContext(ctx, query)
	if err != nil {
		return err
	}
	defer stmt.Close()

	for _, ev := range events {
		_, err = stmt.ExecContext(ctx, ev.Venue.String(), ev.Symbol.String(), ev.FundingTimeMs.Raw(), ev.Rate.Raw(), ev.MarkPrice.Raw())
		if err != nil {
			return err
		}
	}

	return tx.Commit()
}

// InsertQuarantined registra velas corruptas aisladas en una única transacción atómica.
func (r *MarketRepo) InsertQuarantined(ctx context.Context, records []domain.QuarantinedCandle) error {
	if r.readOnly {
		return errors.New("operación denegada: MarketRepo en modo solo lectura")
	}

	tx, err := r.db.BeginTx(ctx, nil)
	if err != nil {
		return err
	}
	defer tx.Rollback()

	query := `INSERT OR REPLACE INTO candle_quarantine 
	          (venue, symbol, open_time, dataset, filename, row_num, reason, raw_row, quarantined_at_ms) 
	          VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)`

	stmt, err := tx.PrepareContext(ctx, query)
	if err != nil {
		return err
	}
	defer stmt.Close()

	for _, rec := range records {
		_, err = stmt.ExecContext(ctx, rec.Venue.String(), rec.Symbol.String(), rec.TsMs.Raw(), rec.Dataset, rec.Filename, rec.RowNum, rec.Reason, rec.RawRow, rec.QuarantinedAtMs.Raw())
		if err != nil {
			return err
		}
	}

	return tx.Commit()
}
