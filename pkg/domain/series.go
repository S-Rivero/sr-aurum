package domain

import (
	"errors"
	"fmt"
	"iter"
)

// CandleSeries representa una serie temporal ordenada y homogénea de velas para un par y timeframe.
type CandleSeries struct {
	Venue     VenueType
	Symbol    Symbol
	Timeframe Timeframe
	Candles   []Candle
}

// NewCandleSeries construye una nueva serie inmutable de velas.
func NewCandleSeries(venue VenueType, symbol Symbol, tf Timeframe, candles []Candle) CandleSeries {
	return CandleSeries{
		Venue:     venue,
		Symbol:    symbol,
		Timeframe: tf,
		Candles:   candles,
	}
}

// Len retorna la cantidad de velas en la serie.
func (cs CandleSeries) Len() int {
	return len(cs.Candles)
}

// IsEmpty verifica si la serie no contiene velas.
func (cs CandleSeries) IsEmpty() bool {
	return len(cs.Candles) == 0
}

// First retorna la primera vela de la serie si existe.
func (cs CandleSeries) First() (Candle, bool) {
	if cs.IsEmpty() {
		return Candle{}, false
	}
	return cs.Candles[0], true
}

// Last retorna la última vela de la serie si existe.
func (cs CandleSeries) Last() (Candle, bool) {
	if cs.IsEmpty() {
		return Candle{}, false
	}
	return cs.Candles[cs.Len()-1], true
}

// All retorna un iterador de Go 1.23 (iter.Seq2[int, Candle]) para recorrer las velas
// cronológicamente por índice y valor sin exponer el slice interno ni requerir alocaciones en el heap.
func (cs CandleSeries) All() iter.Seq2[int, Candle] {
	return func(yield func(int, Candle) bool) {
		for i := range cs.Candles {
			if !yield(i, cs.Candles[i]) {
				return
			}
		}
	}
}

// --- Extractores por Columna (Delegación Directa) ---

// OpensFloat extrae los precios de apertura como slice de float64.
func (cs CandleSeries) OpensFloat() []float64   { return cs.OpensFloatInto(nil) }

// HighsFloat extrae los precios máximos como slice de float64.
func (cs CandleSeries) HighsFloat() []float64   { return cs.HighsFloatInto(nil) }

// LowsFloat extrae los precios mínimos como slice de float64.
func (cs CandleSeries) LowsFloat() []float64    { return cs.LowsFloatInto(nil) }

// ClosesFloat extrae los precios de cierre como slice de float64.
func (cs CandleSeries) ClosesFloat() []float64  { return cs.ClosesFloatInto(nil) }

// VolumesFloat extrae los volúmenes como slice de float64.
func (cs CandleSeries) VolumesFloat() []float64 { return cs.VolumesFloatInto(nil) }

// Timestamps extrae las marcas temporales en ms como slice de int64.
func (cs CandleSeries) Timestamps() []Timestamp { return cs.TimestampsInto(nil) }

// --- Extractores In-Place / Zero-Alloc (*Into) ---

// OpensFloatInto llena dst con los precios de apertura. Reutiliza dst si tiene capacidad suficiente.
func (cs CandleSeries) OpensFloatInto(dst []float64) []float64 {
	if cs.IsEmpty() {
		return dst[:0]
	}
	n := cs.Len()
	if cap(dst) >= n {
		dst = dst[:n]
	} else {
		dst = make([]float64, n)
	}
	for i := range cs.Candles {
		dst[i] = cs.Candles[i].OpenPrice().ToFloat()
	}
	return dst
}

// HighsFloatInto llena dst con los precios máximos. Reutiliza dst si tiene capacidad suficiente.
func (cs CandleSeries) HighsFloatInto(dst []float64) []float64 {
	if cs.IsEmpty() {
		return dst[:0]
	}
	n := cs.Len()
	if cap(dst) >= n {
		dst = dst[:n]
	} else {
		dst = make([]float64, n)
	}
	for i := range cs.Candles {
		dst[i] = cs.Candles[i].HighPrice().ToFloat()
	}
	return dst
}

// LowsFloatInto llena dst con los precios mínimos. Reutiliza dst si tiene capacidad suficiente.
func (cs CandleSeries) LowsFloatInto(dst []float64) []float64 {
	if cs.IsEmpty() {
		return dst[:0]
	}
	n := cs.Len()
	if cap(dst) >= n {
		dst = dst[:n]
	} else {
		dst = make([]float64, n)
	}
	for i := range cs.Candles {
		dst[i] = cs.Candles[i].LowPrice().ToFloat()
	}
	return dst
}

// ClosesFloatInto llena dst con los precios de cierre. Reutiliza dst si tiene capacidad suficiente.
func (cs CandleSeries) ClosesFloatInto(dst []float64) []float64 {
	if cs.IsEmpty() {
		return dst[:0]
	}
	n := cs.Len()
	if cap(dst) >= n {
		dst = dst[:n]
	} else {
		dst = make([]float64, n)
	}
	for i := range cs.Candles {
		dst[i] = cs.Candles[i].ClosePrice().ToFloat()
	}
	return dst
}

// VolumesFloatInto llena dst con los volúmenes. Reutiliza dst si tiene capacidad suficiente.
func (cs CandleSeries) VolumesFloatInto(dst []float64) []float64 {
	if cs.IsEmpty() {
		return dst[:0]
	}
	n := cs.Len()
	if cap(dst) >= n {
		dst = dst[:n]
	} else {
		dst = make([]float64, n)
	}
	for i := range cs.Candles {
		dst[i] = cs.Candles[i].VolumeQty().ToFloat()
	}
	return dst
}

// TimestampsInto llena dst con los timestamps. Reutiliza dst si tiene capacidad suficiente.
func (cs CandleSeries) TimestampsInto(dst []Timestamp) []Timestamp {
	if cs.IsEmpty() {
		return dst[:0]
	}
	n := cs.Len()
	if cap(dst) >= n {
		dst = dst[:n]
	} else {
		dst = make([]Timestamp, n)
	}
	for i := range cs.Candles {
		dst[i] = cs.Candles[i].Timestamp
	}
	return dst
}

// ValidateSeries comprueba la validez individual de cada vela y que la secuencia temporal sea estrictamente creciente.
func (cs CandleSeries) ValidateSeries(stepMs int64) error {
	if cs.IsEmpty() {
		return errors.New("empty series")
	}

	for i := range cs.Candles {
		if err := cs.Candles[i].Validate(stepMs); err != nil {
			return fmt.Errorf("candle %d invalid: %w", i, err)
		}
		if i > 0 && cs.Candles[i].Timestamp <= cs.Candles[i-1].Timestamp {
			return fmt.Errorf("timestamp not strictly increasing: %d <= %d", cs.Candles[i].Timestamp, cs.Candles[i-1].Timestamp)
		}
	}

	return nil
}
