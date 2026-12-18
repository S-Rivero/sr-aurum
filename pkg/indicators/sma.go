package indicators

// SMA calcula la Media Móvil Simple (Simple Moving Average) sobre src con ventana period.
func SMA(src []float64, period int) IndicatorResult {
	return SMAInto(nil, src, period)
}

// SMAInto calcula la SMA en O(N) con ventana deslizante reutilizando el buffer dst (Offset = period-1, 0 allocs).
func SMAInto(dst []float64, src []float64, period int) IndicatorResult {
	if period <= 0 || len(src) == 0 {
		return IndicatorResult{Values: dst[:0], Offset: 0}
	}

	offset := period - 1
	out := PrepareBuffer(dst, len(src), offset)

	if len(src) < period {
		return IndicatorResult{Values: out, Offset: offset}
	}
	if _, err := taCore.SMA(0, len(src)-1, src, period, out[offset:]); err == nil {
		return IndicatorResult{Values: out, Offset: offset}
	}

	var sum float64
	for i := 0; i < period; i++ {
		sum += src[i]
	}
	out[offset] = sum / float64(period)

	for i := period; i < len(src); i++ {
		sum += src[i] - src[i-period]
		out[i] = sum / float64(period)
	}

	return IndicatorResult{Values: out, Offset: offset}
}
