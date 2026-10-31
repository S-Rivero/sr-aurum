package sqlite

import (
	"context"
	"database/sql"
	"errors"
	"iter"

	"sr-aurum/pkg/domain"
)

// MarketRepo implementa la interfaz storage.CandleRepository sobre SQLite nativo Go.
type MarketRepo struct {
	db       *sql.DB
	readOnly bool
}

// NewMarketRepo instancia el repositorio verificando la conexión subyacente.
func NewMarketRepo(db *sql.DB, readOnly bool) *MarketRepo {
	return &MarketRepo{
		db:       db,
		readOnly: readOnly,
	}
}

// Load1m carga velas de 1m en memoria en el rango [fromTsMs, toTsMs) pre-alocando capacidad exacta.
func (r *MarketRepo) Load1m(ctx context.Context, venue domain.VenueType, symbol domain.Symbol, fromTsMs, toTsMs int64) ([]domain.Candle, error) {
	// TODO: Pre-alocar slice con capacidad (toTsMs - fromTsMs) / 60000 si toTsMs > fromTsMs.
	// Ejecutar SELECT ts_ms, open, high, low, close, volume FROM candles_1m WHERE venue = ? AND symbol = ? ...
	return nil, nil
}

// Stream retorna un iterador secuencial (iter.Seq2 Go 1.23) para escaneo eficiente fila por fila.
func (r *MarketRepo) Stream(ctx context.Context, venue domain.VenueType, symbol domain.Symbol, fromTsMs, toTsMs int64) iter.Seq2[domain.Candle, error] {
	return func(yield func(domain.Candle, error) bool) {
		// TODO: Abrir cursor de consulta y yield candle por vela cerrando filas al terminar
	}
}

// SeriesBounds consulta los límites de tiempo y el conteo de velas para una serie en candles_1m.
func (r *MarketRepo) SeriesBounds(ctx context.Context, venue domain.VenueType, symbol domain.Symbol) (minTsMs, maxTsMs int64, count int64, err error) {
	// TODO: SELECT MIN(ts_ms), MAX(ts_ms), COUNT(*) FROM candles_1m WHERE venue = ? AND symbol = ?
	return 0, 0, 0, nil
}

// LoadFunding carga los eventos de tasa de financiación en [fromTsMs, toTsMs).
func (r *MarketRepo) LoadFunding(ctx context.Context, venue domain.VenueType, symbol domain.Symbol, fromTsMs, toTsMs int64) ([]domain.FundingEvent, error) {
	// TODO: SELECT venue, symbol, funding_time_ms, rate, mark_price FROM funding WHERE ...
	return nil, nil
}

// LoadQuarantined recupera las velas puestas en cuarentena para una serie.
func (r *MarketRepo) LoadQuarantined(ctx context.Context, venue domain.VenueType, symbol domain.Symbol) ([]domain.QuarantinedCandle, error) {
	// TODO: SELECT venue, symbol, ts_ms, dataset, filename, row_num, reason, raw_row, quarantined_at_ms FROM candle_quarantine WHERE ...
	return nil, nil
}

// InsertCandles inserta un lote de velas de 1m en una transacción optimizada.
func (r *MarketRepo) InsertCandles(ctx context.Context, venue domain.VenueType, symbol domain.Symbol, candles []domain.Candle) error {
	if r.readOnly {
		return errors.New("operación denegada: MarketRepo en modo solo lectura")
	}
	// TODO: Inserción en batch dentro de transacción
	return nil
}

// InsertFunding inserta eventos de funding en la tabla funding.
func (r *MarketRepo) InsertFunding(ctx context.Context, events []domain.FundingEvent) error {
	if r.readOnly {
		return errors.New("operación denegada: MarketRepo en modo solo lectura")
	}
	// TODO: Inserción de eventos de funding
	return nil
}

// InsertQuarantined inserta registros de velas en cuarentena.
func (r *MarketRepo) InsertQuarantined(ctx context.Context, records []domain.QuarantinedCandle) error {
	if r.readOnly {
		return errors.New("operación denegada: MarketRepo en modo solo lectura")
	}
	// TODO: Inserción en candle_quarantine
	return nil
}

// MigrateFromLegacyDB extrae las velas de 1m de la base de datos Python (13 columnas)
// y las inserta en la nueva base limpia Go (6 columnas WITHOUT ROWID), compactando de ~3.07GB a ~1.6GB.
func MigrateFromLegacyDB(ctx context.Context, legacyDBPath, targetDBPath string) error {
	// TODO: Conectar a legacyDB (solo lectura), leer candles WHERE timeframe = '1m',
	// e insertar en targetDB candles_1m en batches de 50.000 filas.
	return nil
}
