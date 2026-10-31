package domain

import (
	"errors"
	"fmt"
)

type CandleSeries struct {
	Venue     string
	Symbol    string
	Timeframe Timeframe
	Candles   []Candle
}

func NewCandleSeries(venue, symbol string, tf Timeframe, candles []Candle) CandleSeries {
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
	if len(cs.Candles) == 0 {
		return Candle{}, false
	}
	return cs.Candles[0], true
}

func (cs CandleSeries) Last() (Candle, bool) {
	if len(cs.Candles) == 0 {
		return Candle{}, false
	}
	return cs.Candles[len(cs.Candles)-1], true
}

func (cs CandleSeries) OpensFloat() []float64 {
	if len(cs.Candles) == 0 {
		return nil
	}
	result := make([]float64, len(cs.Candles))
	for i := range cs.Candles {
		result[i] = float64(cs.Candles[i].Open) / scaleFloat
	}
	return result
}

func (cs CandleSeries) HighsFloat() []float64 {
	if len(cs.Candles) == 0 {
		return nil
	}
	result := make([]float64, len(cs.Candles))
	for i := range cs.Candles {
		result[i] = float64(cs.Candles[i].High) / scaleFloat
	}
	return result
}

func (cs CandleSeries) LowsFloat() []float64 {
	if len(cs.Candles) == 0 {
		return nil
	}
	result := make([]float64, len(cs.Candles))
	for i := range cs.Candles {
		result[i] = float64(cs.Candles[i].Low) / scaleFloat
	}
	return result
}

func (cs CandleSeries) ClosesFloat() []float64 {
	if len(cs.Candles) == 0 {
		return nil
	}
	result := make([]float64, len(cs.Candles))
	for i := range cs.Candles {
		result[i] = float64(cs.Candles[i].Close) / scaleFloat
	}
	return result
}

func (cs CandleSeries) VolumesFloat() []float64 {
	if len(cs.Candles) == 0 {
		return nil
	}
	result := make([]float64, len(cs.Candles))
	for i := range cs.Candles {
		result[i] = float64(cs.Candles[i].Volume) / scaleFloat
	}
	return result
}

func (cs CandleSeries) Timestamps() []int64 {
	if len(cs.Candles) == 0 {
		return nil
	}
	result := make([]int64, len(cs.Candles))
	for i := range cs.Candles {
		result[i] = cs.Candles[i].Timestamp
	}
	return result
}

func (cs CandleSeries) OpensFloatInto(dst []float64) []float64 {
	if len(cs.Candles) == 0 {
		return dst
	}
	if cap(dst) >= len(cs.Candles) {
		dst = dst[:len(cs.Candles)]
	} else {
		dst = make([]float64, len(cs.Candles))
	}
	for i := range cs.Candles {
		dst[i] = float64(cs.Candles[i].Open) / scaleFloat
	}
	return dst
}

func (cs CandleSeries) HighsFloatInto(dst []float64) []float64 {
	if len(cs.Candles) == 0 {
		return dst
	}
	if cap(dst) >= len(cs.Candles) {
		dst = dst[:len(cs.Candles)]
	} else {
		dst = make([]float64, len(cs.Candles))
	}
	for i := range cs.Candles {
		dst[i] = float64(cs.Candles[i].High) / scaleFloat
	}
	return dst
}

func (cs CandleSeries) LowsFloatInto(dst []float64) []float64 {
	if len(cs.Candles) == 0 {
		return dst
	}
	if cap(dst) >= len(cs.Candles) {
		dst = dst[:len(cs.Candles)]
	} else {
		dst = make([]float64, len(cs.Candles))
	}
	for i := range cs.Candles {
		dst[i] = float64(cs.Candles[i].Low) / scaleFloat
	}
	return dst
}

func (cs CandleSeries) ClosesFloatInto(dst []float64) []float64 {
	if len(cs.Candles) == 0 {
		return dst
	}
	if cap(dst) >= len(cs.Candles) {
		dst = dst[:len(cs.Candles)]
	} else {
		dst = make([]float64, len(cs.Candles))
	}
	for i := range cs.Candles {
		dst[i] = float64(cs.Candles[i].Close) / scaleFloat
	}
	return dst
}

func (cs CandleSeries) VolumesFloatInto(dst []float64) []float64 {
	if len(cs.Candles) == 0 {
		return dst
	}
	if cap(dst) >= len(cs.Candles) {
		dst = dst[:len(cs.Candles)]
	} else {
		dst = make([]float64, len(cs.Candles))
	}
	for i := range cs.Candles {
		dst[i] = float64(cs.Candles[i].Volume) / scaleFloat
	}
	return dst
}

func (cs CandleSeries) TimestampsInto(dst []int64) []int64 {
	if len(cs.Candles) == 0 {
		return dst
	}
	if cap(dst) >= len(cs.Candles) {
		dst = dst[:len(cs.Candles)]
	} else {
		dst = make([]int64, len(cs.Candles))
	}
	for i := range cs.Candles {
		dst[i] = cs.Candles[i].Timestamp
	}
	return dst
}

func (cs CandleSeries) ValidateSeries(stepMs int64) error {
	if len(cs.Candles) == 0 {
		return errors.New("serie vacía")
	}
	for i := 1; i < len(cs.Candles); i++ {
		if cs.Candles[i].Timestamp <= cs.Candles[i-1].Timestamp {
			return fmt.Errorf("vela %d tiene timestamp no estrictamente creciente", i)
		}
	}
	return nil
}
