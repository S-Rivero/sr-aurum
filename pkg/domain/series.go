package domain

import (
	"errors"
	"fmt"
)

// CandleSeries representa una serie de velas temporales con metadatos de mercado.
type CandleSeries struct {
	Venue     VenueType
	Symbol    Symbol
	Timeframe Timeframe
	Candles   []Candle
}

// NewCandleSeries crea una nueva serie de velas con los metadatos dados.
func NewCandleSeries(venue VenueType, symbol Symbol, tf Timeframe, candles []Candle) CandleSeries {
	return CandleSeries{
		Venue:     venue,
		Symbol:    symbol,
		Timeframe: tf,
		Candles:   candles,
	}
}

// Len devuelve la cantidad de velas en la serie.
func (cs CandleSeries) Len() int {
	return len(cs.Candles)
}

// IsEmpty indica si la serie está vacía.
func (cs CandleSeries) IsEmpty() bool {
	return len(cs.Candles) == 0
}

// First devuelve la primera vela y un booleano indicando si existe.
func (cs CandleSeries) First() (Candle, bool) {
	if len(cs.Candles) == 0 {
		return Candle{}, false
	}
	return cs.Candles[0], true
}

// Last devuelve la última vela y un booleano indicando si existe.
func (cs CandleSeries) Last() (Candle, bool) {
	if len(cs.Candles) == 0 {
		return Candle{}, false
	}
	return cs.Candles[len(cs.Candles)-1], true
}

// OpensFloat convierte los precios de apertura a float64.
func (cs CandleSeries) OpensFloat() []float64 {
	if len(cs.Candles) == 0 {
		return nil
	}
	result := make([]float64, len(cs.Candles))
	for i, c := range cs.Candles {
		result[i] = Price(c.Open).ToFloat()
	}
	return result
}

// HighsFloat convierte los máximos a float64.
func (cs CandleSeries) HighsFloat() []float64 {
	if len(cs.Candles) == 0 {
		return nil
	}
	result := make([]float64, len(cs.Candles))
	for i, c := range cs.Candles {
		result[i] = Price(c.High).ToFloat()
	}
	return result
}

// LowsFloat convierte los mínimos a float64.
func (cs CandleSeries) LowsFloat() []float64 {
	if len(cs.Candles) == 0 {
		return nil
	}
	result := make([]float64, len(cs.Candles))
	for i, c := range cs.Candles {
		result[i] = Price(c.Low).ToFloat()
	}
	return result
}

// ClosesFloat convierte los cierres a float64.
func (cs CandleSeries) ClosesFloat() []float64 {
	if len(cs.Candles) == 0 {
		return nil
	}
	result := make([]float64, len(cs.Candles))
	for i, c := range cs.Candles {
		result[i] = Price(c.Close).ToFloat()
	}
	return result
}

// VolumesFloat convierte los volúmenes a float64.
func (cs CandleSeries) VolumesFloat() []float64 {
	if len(cs.Candles) == 0 {
		return nil
	}
	result := make([]float64, len(cs.Candles))
	for i, c := range cs.Candles {
		result[i] = Qty(c.Volume).ToFloat()
	}
	return result
}

// Timestamps extrae los timestamps crudos como int64.
func (cs CandleSeries) Timestamps() []int64 {
	if len(cs.Candles) == 0 {
		return nil
	}
	result := make([]int64, len(cs.Candles))
	for i, c := range cs.Candles {
		result[i] = c.Timestamp
	}
	return result
}

// OpensFloatInto reutiliza la capacidad del slice destino para los precios de apertura.
func (cs CandleSeries) OpensFloatInto(dst []float64) []float64 {
	if len(cs.Candles) == 0 {
		return dst
	}
	if cap(dst) < len(cs.Candles) {
		dst = make([]float64, len(cs.Candles))
	} else {
		dst = dst[:len(cs.Candles)]
	}
	for i, c := range cs.Candles {
		dst[i] = Price(c.Open).ToFloat()
	}
	return dst
}

// HighsFloatInto reutiliza la capacidad del slice destino para los máximos.
func (cs CandleSeries) HighsFloatInto(dst []float64) []float64 {
	if len(cs.Candles) == 0 {
		return dst
	}
	if cap(dst) < len(cs.Candles) {
		dst = make([]float64, len(cs.Candles))
	} else {
		dst = dst[:len(cs.Candles)]
	}
	for i, c := range cs.Candles {
		dst[i] = Price(c.High).ToFloat()
	}
	return dst
}

// LowsFloatInto reutiliza la capacidad del slice destino para los mínimos.
func (cs CandleSeries) LowsFloatInto(dst []float64) []float64 {
	if len(cs.Candles) == 0 {
		return dst
	}
	if cap(dst) < len(cs.Candles) {
		dst = make([]float64, len(cs.Candles))
	} else {
		dst = dst[:len(cs.Candles)]
	}
	for i, c := range cs.Candles {
		dst[i] = Price(c.Low).ToFloat()
	}
	return dst
}

// ClosesFloatInto reutiliza la capacidad del slice destino para los cierres.
func (cs CandleSeries) ClosesFloatInto(dst []float64) []float64 {
	if len(cs.Candles) == 0 {
		return dst
	}
	if cap(dst) < len(cs.Candles) {
		dst = make([]float64, len(cs.Candles))
	} else {
		dst = dst[:len(cs.Candles)]
	}
	for i, c := range cs.Candles {
		dst[i] = Price(c.Close).ToFloat()
	}
	return dst
}

// VolumesFloatInto reutiliza la capacidad del slice destino para los volúmenes.
func (cs CandleSeries) VolumesFloatInto(dst []float64) []float64 {
	if len(cs.Candles) == 0 {
		return dst
	}
	if cap(dst) < len(cs.Candles) {
		dst = make([]float64, len(cs.Candles))
	} else {
		dst = dst[:len(cs.Candles)]
	}
	for i, c := range cs.Candles {
		dst[i] = Qty(c.Volume).ToFloat()
	}
	return dst
}

// TimestampsInto reutiliza la capacidad del slice destino para los timestamps.
func (cs CandleSeries) TimestampsInto(dst []int64) []int64 {
	if len(cs.Candles) == 0 {
		return dst
	}
	if cap(dst) < len(cs.Candles) {
		dst = make([]int64, len(cs.Candles))
	} else {
		dst = dst[:len(cs.Candles)]
	}
	for i, c := range cs.Candles {
		dst[i] = c.Timestamp
	}
	return dst
}

// ValidateSeries valida cada vela en la serie y verifica el orden estrictamente creciente.
func (cs CandleSeries) ValidateSeries(stepMs int64) error {
	if len(cs.Candles) == 0 {
		return errors.New("serie vacía")
	}
	for i, c := range cs.Candles {
		if err := c.Validate(stepMs); err != nil {
			return fmt.Errorf("válida vela %d: %w", i, err)
		}
		if i > 0 && c.Timestamp <= cs.Candles[i-1].Timestamp {
			return fmt.Errorf("timestamp no creciente: %d <= %d", c.Timestamp, cs.Candles[i-1].Timestamp)
		}
	}
	return nil
}
