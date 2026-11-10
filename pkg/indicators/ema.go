package indicators

import ()

func EMA(src []float64, period int) IndicatorResult {
	return EMAInto(nil, src, period)
}

func EMAInto(dst []float64, src []float64, period int) IndicatorResult {
	if period <= 0 || len(src) == 0 {
		return IndicatorResult{Values: dst[:0], Offset: 0}
	}

	offset := period - 1
	out := PrepareBuffer(dst, len(src), offset)
	if len(src) < period {
		return IndicatorResult{Values: out, Offset: offset}
	}

	// Calculate the initial simple moving average
	sma := 0.0
	for i := 0; i < period; i++ {
		sma += src[i]
	}
	sma /= float64(period)
	out[offset] = sma

	alpha := 2.0 / float64(period+1)
	for i := period; i < len(src); i++ {
		out[i] = (src[i]-out[i-1])*alpha + out[i-1]
	}

	return IndicatorResult{Values: out, Offset: offset}
}
