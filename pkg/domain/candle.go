package domain

import (
	"errors"
	"fmt"
)

// Candle representa una vela física OHLCV en memoria de exactamente 48 bytes (6 x int64 tipados).
// Diseñada para layout de memoria plano (AoS) en páginas 'noscan' de Go 1.23,
// eliminando completamente las pausas del Garbage Collector (0 ns GC overhead).
// Todos los precios y volúmenes están fuertemente tipados con escala fija Scale = 1e8.
type Candle struct {
	Timestamp Timestamp // Marca temporal de apertura en milisegundos Unix (UTC)
	Open      Price     // Precio de apertura escalado (unidades 1e-8)
	High      Price     // Precio máximo alcanzado escalado (unidades 1e-8)
	Low       Price     // Precio mínimo alcanzado escalado (unidades 1e-8)
	Close     Price     // Precio de cierre escalado (unidades 1e-8)
	Volume    Qty       // Volumen transaccionado en moneda base escalado (unidades 1e-8)
}

// OpenPrice retorna el precio de apertura como tipo fuertemente tipado Price.
func (c Candle) OpenPrice() Price {
	return c.Open
}

// HighPrice retorna el precio máximo como tipo fuertemente tipado Price.
func (c Candle) HighPrice() Price {
	return c.High
}

// LowPrice retorna el precio mínimo como tipo fuertemente tipado Price.
func (c Candle) LowPrice() Price {
	return c.Low
}

// ClosePrice retorna el precio de cierre como tipo fuertemente tipado Price.
func (c Candle) ClosePrice() Price {
	return c.Close
}

// VolumeQty retorna el volumen acumulado como tipo fuertemente tipado Qty.
func (c Candle) VolumeQty() Qty {
	return c.Volume
}

// Validate comprueba exhaustivamente la integridad física y temporal de una vela OHLCV.
// Valida:
//  1. Parámetro stepMs estrictamente positivo.
//  2. Rango de Timestamp UNIX ms válido (2017 a 2100) para rechazar datos corruptos en segundos o microsegundos.
//  3. Alineación exacta del timestamp al múltiplo del timeframe (stepMs).
//  4. Precio Low estrictamente positivo (evita precios <= 0).
//  5. Coherencia física OHLC: High debe ser el máximo (High >= Low, Open, Close) y Low el mínimo.
//  6. Volumen no negativo (Volume >= 0).
func (c Candle) Validate(stepMs int64) error {
	// 1. Paso temporal válido
	if stepMs <= 0 {
		return errors.New("stepMs must be positive")
	}

	// 2. Rango temporal UNIX en ms (entre 2017-07-14 y 2100-01-01) para descartar timestamps en seg/microseg
	if c.Timestamp < 1500000000000 || c.Timestamp >= 4102444800000 {
		return fmt.Errorf("timestamp out of range: %d", c.Timestamp)
	}

	// 3. Alineación temporal al múltiplo exacto del timeframe (stepMs)
	if int64(c.Timestamp)%stepMs != 0 {
		return fmt.Errorf("timestamp not aligned with timeframe: %d", c.Timestamp)
	}

	// 4. Low debe ser estrictamente positivo (> 0)
	if c.Low <= 0 {
		return fmt.Errorf("low price must be positive: %d", c.Low)
	}

	// 5. Invariantes de envolvente OHLC: High debe ser el precio máximo (High >= Low, Open, Close)
	if c.High < c.Low {
		return fmt.Errorf("high price less than low price: %d < %d", c.High, c.Low)
	}
	if c.High < c.Open {
		return fmt.Errorf("high price less than open price: %d < %d", c.High, c.Open)
	}
	if c.High < c.Close {
		return fmt.Errorf("high price less than close price: %d < %d", c.High, c.Close)
	}

	// 6. Invariantes de envolvente OHLC: Low debe ser el precio mínimo (Low <= Open, Close)
	if c.Low > c.Open {
		return fmt.Errorf("low price greater than open price: %d > %d", c.Low, c.Open)
	}
	if c.Low > c.Close {
		return fmt.Errorf("low price greater than close price: %d > %d", c.Low, c.Close)
	}

	// 7. Volumen no negativo
	if c.Volume < 0 {
		return fmt.Errorf("volume must be non-negative: %d", c.Volume)
	}

	return nil
}

// CloseTime retorna el timestamp de cierre del intervalo (Timestamp + stepMs).
func (c Candle) CloseTime(stepMs int64) Timestamp {
	return c.Timestamp + Timestamp(stepMs)
}

// IsBullish determina si la vela cerró al alza o neutral (Close >= Open).
func (c Candle) IsBullish() bool {
	return c.Close >= c.Open
}

// FundingEvent registra un pago periódico de tasa de financiamiento en contratos perpetuos USDⓈ-M.
type FundingEvent struct {
	Venue         VenueType // Venue del contrato (ej. VenueUSDMPerp)
	Symbol        Symbol    // Símbolo del par (ej. "BTCUSDT")
	FundingTimeMs Timestamp // Timestamp exacto de liquidación del funding (cada 8h)
	Rate          Rate      // Tasa aplicada en unidades 1e-8 con signo (positivo: long paga short)
	MarkPrice     Price     // Precio de marca al momento del cálculo (unidades 1e-8)
	HasMarkPrice  bool      // Indica si la API proveyó mark_price en el evento histórico
}

// QuarantinedCandle almacena velas corruptas detectadas y aisladas durante la ingesta sin frenar el pipeline.
type QuarantinedCandle struct {
	Venue           VenueType // Venue del par con anomalía
	Symbol          Symbol    // Símbolo afectado
	TsMs            Timestamp // Timestamp de la vela anómala
	Dataset         string    // Identificador del dataset o dump
	Filename        string    // Nombre del archivo de origen
	RowNum          int64     // Número de línea en el archivo CSV
	Reason          string    // Causa del descarte (ej. "High < Low", "Negative Volume")
	RawRow          string    // Fila CSV cruda completa para auditoría posterior
	QuarantinedAtMs Timestamp // Timestamp en que se aisló el registro
}
