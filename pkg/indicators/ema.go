package indicators

import ()

// EMA calcula la Media Móvil Exponencial (Exponential Moving Average) sobre src con período period.
func EMA(src []float64, period int) IndicatorResult {
	return EMAInto(nil, src, period)
}

// EMAInto calcula la EMA con semilla SMA inicial reutilizando el buffer dst (Offset = period-1, 0 allocs).
func EMAInto(dst []float64, src []float64, period int) IndicatorResult {
	if period <= 0 || len(src) == 0 {
		return IndicatorResult{Values: dst[:0], Offset: 0}
	}

	offset := period - 1
	out := PrepareBuffer(dst, len(src), offset)
	if len(src) < period {
		return IndicatorResult{Values: out, Offset: offset}
	}
	if _, err := taCore.EMA(0, len(src)-1, src, period, out[offset:]); err == nil {
		return IndicatorResult{Values: out, Offset: offset}
	}

	// Calculate the initial simple moving average (SMA)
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
