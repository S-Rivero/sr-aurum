package storage

import (
	"context"
	"iter"

	"sr-aurum/pkg/domain"
)

// CandleReader define las operaciones de lectura de alta velocidad sobre velas de 1m.
type CandleReader interface {
	// Load1m lee velas de 1m en el rango semi-abierto [fromTsMs, toTsMs) ordenadas ascendentemente.
	// Pre-aloca la capacidad exacta si se conoce el rango para evitar re-alocaciones.
	Load1m(ctx context.Context, venue domain.VenueType, symbol domain.Symbol, fromTsMs, toTsMs domain.Timestamp) ([]domain.Candle, error)

	// Stream provee un iterador secuencial (iter.Seq2 Go 1.23) para escaneo de grandes volúmenes.
	Stream(ctx context.Context, venue domain.VenueType, symbol domain.Symbol, fromTsMs, toTsMs domain.Timestamp) iter.Seq2[domain.Candle, error]

	// SeriesBounds retorna el timestamp mínimo, máximo y conteo total de velas de 1m para la serie.
	SeriesBounds(ctx context.Context, venue domain.VenueType, symbol domain.Symbol) (minTsMs, maxTsMs domain.Timestamp, count int64, err error)
}

// FundingReader define las operaciones de lectura de tasas de financiación históricas.
type FundingReader interface {
	// LoadFunding lee eventos de funding en el rango [fromTsMs, toTsMs) ordenados ascendentemente.
	LoadFunding(ctx context.Context, venue domain.VenueType, symbol domain.Symbol, fromTsMs, toTsMs domain.Timestamp) ([]domain.FundingEvent, error)
}

// QuarantineReader define las operaciones de lectura del registro de velas en cuarentena.
type QuarantineReader interface {
	// LoadQuarantined recupera las velas descartadas e invalidadas durante la ingesta.
	LoadQuarantined(ctx context.Context, venue domain.VenueType, symbol domain.Symbol) ([]domain.QuarantinedCandle, error)
}

// CandleRepository engloba lectura y escritura sobre el repositorio de datos de mercado.
type CandleRepository interface {
	CandleReader
	FundingReader
	QuarantineReader

	// InsertCandles inserta un lote de velas de 1m optimizado en la tabla candles_1m.
	InsertCandles(ctx context.Context, venue domain.VenueType, symbol domain.Symbol, candles []domain.Candle) error

	// InsertFunding inserta eventos de funding en la tabla funding.
	InsertFunding(ctx context.Context, events []domain.FundingEvent) error

	// InsertQuarantined registra velas inválidas en la tabla candle_quarantine.
	InsertQuarantined(ctx context.Context, records []domain.QuarantinedCandle) error
}
