package domain

import (
	"errors"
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
	// TODO
	return Candle{}, false
}

func (cs CandleSeries) Last() (Candle, bool) {
	// TODO
	return Candle{}, false
}

func (cs CandleSeries) OpensFloat() []float64 {
	// TODO
	return nil
}

func (cs CandleSeries) HighsFloat() []float64 {
	// TODO
	return nil
}

func (cs CandleSeries) LowsFloat() []float64 {
	// TODO
	return nil
}

func (cs CandleSeries) ClosesFloat() []float64 {
	// TODO
	return nil
}

func (cs CandleSeries) VolumesFloat() []float64 {
	// TODO
	return nil
}

func (cs CandleSeries) Timestamps() []int64 {
	// TODO
	return nil
}

func (cs CandleSeries) OpensFloatInto(dst []float64) []float64 {
	// TODO
	return nil
}

func (cs CandleSeries) HighsFloatInto(dst []float64) []float64 {
	// TODO
	return nil
}

func (cs CandleSeries) LowsFloatInto(dst []float64) []float64 {
	// TODO
	return nil
}

func (cs CandleSeries) ClosesFloatInto(dst []float64) []float64 {
	// TODO
	return nil
}

func (cs CandleSeries) VolumesFloatInto(dst []float64) []float64 {
	// TODO
	return nil
}

func (cs CandleSeries) TimestampsInto(dst []int64) []int64 {
	// TODO
	return nil
}

func (cs CandleSeries) ValidateSeries(stepMs int64) error {
	// TODO
	return nil
}
