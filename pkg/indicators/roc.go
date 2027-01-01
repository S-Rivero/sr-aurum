package indicators

// ROC calcula el Rate of Change porcentual ((close[i] - close[i-period]) / close[i-period] * 100) con Offset = period.
func ROC(src []float64, period int) IndicatorResult {
	return ROCInto(nil, src, period)
}

// ROCInto calcula el Rate of Change porcentual reutilizando el buffer dst sin alocaciones internas (0 allocs/op).
func ROCInto(dst, src []float64, period int) IndicatorResult {
	n := len(src)
	if period <= 0 || n == 0 {
		return IndicatorResult{Values: dst[:0], Offset: 0}
	}
	offset := period
	out := PrepareBuffer(dst, n, offset)
	if n <= period {
		return IndicatorResult{Values: out, Offset: offset}
	}
	if _, err := taCore.ROC(0, n-1, src, period, out[offset:]); err == nil {
		return IndicatorResult{Values: out, Offset: offset}
	}

	for i := period; i < n; i++ {
		prev := src[i-period]
		if prev != 0.0 {
			out[i] = ((src[i] - prev) / prev) * 100.0
		} else {
			out[i] = 0.0
		}
	}

	return IndicatorResult{Values: out, Offset: offset}
}
