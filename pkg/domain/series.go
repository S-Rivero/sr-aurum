package domain

import (
	"errors"
	"fmt"
)

type CandleSeries struct {
	Venue     VenueType
	Symbol    Symbol
	Timeframe Timeframe
	Candles   []Candle
}

func NewCandleSeries(venue VenueType, symbol Symbol, tf Timeframe, candles []Candle) CandleSeries {
	return CandleSeries{
		Venue:     venue,
		Symbol:    symbol,
		Timeframe: tf,
		Candles:   candles,
	}
}

func (cs CandleSeries) Len() int {
	return len(cs.Candles)
}

func (cs CandleSeries) IsEmpty() bool {
	return len(cs.Candles) == 0
}

func (cs CandleSeries) First() (Candle, bool) {
	if cs.IsEmpty() {
		return Candle{}, false
	}
	return cs.Candles[0], true
}

func (cs CandleSeries) Last() (Candle, bool) {
	if cs.IsEmpty() {
		return Candle{}, false
	}
	return cs.Candles[len(cs.Candles)-1], true
}

func (cs CandleSeries) OpensFloat() []float64 {
	if cs.IsEmpty() {
		return nil
	}
	result := make([]float64, len(cs.Candles))
	for i, c := range cs.Candles {
		result[i] = float64(c.Open) / scaleFloat
	}
	return result
}

func (cs CandleSeries) HighsFloat() []float64 {
	if cs.IsEmpty() {
		return nil
	}
	result := make([]float64, len(cs.Candles))
	for i, c := range cs.Candles {
		result[i] = float64(c.High) / scaleFloat
	}
	return result
}

func (cs CandleSeries) LowsFloat() []float64 {
	if cs.IsEmpty() {
		return nil
	}
	result := make([]float64, len(cs.Candles))
	for i, c := range cs.Candles {
		result[i] = float64(c.Low) / scaleFloat
	}
	return result
}

func (cs CandleSeries) ClosesFloat() []float64 {
	if cs.IsEmpty() {
		return nil
	}
	result := make([]float64, len(cs.Candles))
	for i, c := range cs.Candles {
		result[i] = float64(c.Close) / scaleFloat
	}
	return result
}

func (cs CandleSeries) VolumesFloat() []float64 {
	if cs.IsEmpty() {
		return nil
	}
	result := make([]float64, len(cs.Candles))
	for i, c := range cs.Candles {
		result[i] = float64(c.Volume) / scaleFloat
	}
	return result
}

func (cs CandleSeries) Timestamps() []int64 {
	if cs.IsEmpty() {
		return nil
	}
	result := make([]int64, len(cs.Candles))
	for i, c := range cs.Candles {
		result[i] = c.Timestamp
	}
	return result
}

func (cs CandleSeries) OpensFloatInto(dst []float64) []float64 {
	if cs.IsEmpty() {
		return dst
	}
	l := len(cs.Candles)
	if cap(dst) < l {
		dst = make([]float64, l)
	} else {
		dst = dst[:l]
	}
	for i, c := range cs.Candles {
		dst[i] = float64(c.Open) / scaleFloat
	}
	return dst
}

func (cs CandleSeries) HighsFloatInto(dst []float64) []float64 {
	if cs.IsEmpty() {
		return dst
	}
	l := len(cs.Candles)
	if cap(dst) < l {
		dst = make([]float64, l)
	} else {
		dst = dst[:l]
	}
	for i, c := range cs.Candles {
		dst[i] = float64(c.High) / scaleFloat
	}
	return dst
}

func (cs CandleSeries) LowsFloatInto(dst []float64) []float64 {
	if cs.IsEmpty() {
		return dst
	}
	l := len(cs.Candles)
	if cap(dst) < l {
		dst = make([]float64, l)
	} else {
		dst = dst[:l]
	}
	for i, c := range cs.Candles {
		dst[i] = float64(c.Low) / scaleFloat
	}
	return dst
}

func (cs CandleSeries) ClosesFloatInto(dst []float64) []float64 {
	if cs.IsEmpty() {
		return dst
	}
	l := len(cs.Candles)
	if cap(dst) < l {
		dst = make([]float64, l)
	} else {
		dst = dst[:l]
	}
	for i, c := range cs.Candles {
		dst[i] = float64(c.Close) / scaleFloat
	}
	return dst
}

func (cs CandleSeries) VolumesFloatInto(dst []float64) []float64 {
	if cs.IsEmpty() {
		return dst
	}
	l := len(cs.Candles)
	if cap(dst) < l {
		dst = make([]float64, l)
	} else {
		dst = dst[:l]
	}
	for i, c := range cs.Candles {
		dst[i] = float64(c.Volume) / scaleFloat
	}
	return dst
}

func (cs CandleSeries) TimestampsInto(dst []int64) []int64 {
	if cs.IsEmpty() {
		return dst
	}
	l := len(cs.Candles)
	if cap(dst) < l {
		dst = make([]int64, l)
	} else {
		dst = dst[:l]
	}
	for i, c := range cs.Candles {
		dst[i] = c.Timestamp
	}
	return dst
}

func (cs CandleSeries) ValidateSeries(stepMs int64) error {
	if cs.IsEmpty() {
		return errors.New("la serie está vacía")
	}

	for i, c := range cs.Candles {
		if err := c.Validate(stepMs); err != nil {
			return fmt.Errorf("candle %d inválido: %w", i, err)
		}
		if i > 0 && c.Timestamp <= cs.Candles[i-1].Timestamp {
			return fmt.Errorf("timestamp no estrictamente creciente en candle %d: %d <= %d", i, c.Timestamp, cs.Candles[i-1].Timestamp)
		}
	}

	return nil
}
