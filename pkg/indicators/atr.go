package indicators

import (
	"math"
)

// ATR calcula el Average True Range de Wilder para una serie (high, low, close) con período period.
func ATR(high, low, close []float64, period int) IndicatorResult {
	return ATRInto(nil, high, low, close, period)
}

// ATRInto calcula el Average True Range de Wilder reutilizando el buffer dst prealocado sin alocaciones internas.
func ATRInto(dst, high, low, close []float64, period int) IndicatorResult {
	if period <= 0 || len(close) == 0 || len(high) != len(close) || len(low) != len(close) {
		return IndicatorResult{Values: dst[:0], Offset: 0}
	}
	offset := period
	out := PrepareBuffer(dst, len(close), offset)
	if len(close) <= period {
		return IndicatorResult{Values: out, Offset: offset}
	}
	if _, err := taCore.ATR(0, len(close)-1, high, low, close, period, out[offset:]); err == nil {
		return IndicatorResult{Values: out, Offset: offset}
	}

	pf := float64(period)
	sum := 0.0
	for i := 1; i <= period; i++ {
		tr := math.Max(high[i]-low[i], math.Max(math.Abs(high[i]-close[i-1]), math.Abs(low[i]-close[i-1])))
		sum += tr
	}
	out[period] = sum / pf

	for i := period + 1; i < len(close); i++ {
		tr := math.Max(high[i]-low[i], math.Max(math.Abs(high[i]-close[i-1]), math.Abs(low[i]-close[i-1])))
		out[i] = (out[i-1]*(pf-1.0) + tr) / pf
	}

	return IndicatorResult{Values: out, Offset: offset}
}

// ATRPct calcula el Average True Range porcentual (ATR / Close * 100) para una serie (high, low, close).
func ATRPct(high, low, close []float64, period int) IndicatorResult {
	return ATRPctInto(nil, high, low, close, period)
}

// ATRPctInto calcula el ATR porcentual (ATR / Close * 100) in-place reutilizando el buffer dst sin alocaciones.
func ATRPctInto(dst, high, low, close []float64, period int) IndicatorResult {
	res := ATRInto(dst, high, low, close, period)
	for i := res.Offset; i < len(res.Values); i++ {
		if close[i] != 0.0 {
			res.Values[i] = (res.Values[i] / close[i]) * 100.0
		} else {
			res.Values[i] = 0.0
		}
	}
	return res
}
