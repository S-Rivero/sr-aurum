package indicators

import (
	"math"
)

type IndicatorResult struct {
	Values []float64
	Offset int
}

type MACDResult struct {
	Line   IndicatorResult
	Signal IndicatorResult
	Hist   IndicatorResult
}

type BBandsResult struct {
	Upper  IndicatorResult
	Middle IndicatorResult
	Lower  IndicatorResult
}

type StochResult struct {
	K IndicatorResult
	D IndicatorResult
}

type ADXResult struct {
	PlusDI  IndicatorResult
	MinusDI IndicatorResult
	ADX     IndicatorResult
}

func PrepareBuffer(dst []float64, n int, offset int) []float64 {
	if n <= 0 {
		return dst[:0]
	}
	if cap(dst) >= n {
		dst = dst[:n]
	} else {
		dst = make([]float64, n)
	}
	for i := 0; i < offset && i < n; i++ {
		dst[i] = math.NaN()
	}
	return dst
}

func (r IndicatorResult) Len() int {
	return len(r.Values)
}

func (r IndicatorResult) IsValidAt(idx int) bool {
	return idx >= r.Offset && idx >= 0 && idx < len(r.Values) && !math.IsNaN(r.Values[idx])
}

func (r IndicatorResult) ValueAt(idx int) float64 {
	if r.IsValidAt(idx) {
		return r.Values[idx]
	}
	return math.NaN()
}
