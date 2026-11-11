package indicators

func WMA(src []float64, period int) IndicatorResult {
	return WMAInto(nil, src, period)
}

func WMAInto(dst []float64, src []float64, period int) IndicatorResult {
	if period <= 0 || len(src) == 0 {
		return IndicatorResult{Values: dst[:0], Offset: 0}
	}

	offset := period - 1
	out := PrepareBuffer(dst, len(src), offset)

	if len(src) < period {
		return IndicatorResult{Values: out, Offset: offset}
	}

	// Calcular WMA para cada posición válida
	for i := period - 1; i < len(src); i++ {
		var sum float64
		for j := 0; j < period; j++ {
			weight := float64(j + 1)
			sum += src[i-period+1+j] * weight
		}
		// Dividir por la suma de los pesos: 1 + 2 + ... + period = period*(period+1)/2
		weightSum := float64(period*(period+1)) / 2.0
		out[i] = sum / weightSum
	}

	return IndicatorResult{Values: out, Offset: offset}
}
