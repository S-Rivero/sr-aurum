package indicators

// WMA calcula la Media Móvil Ponderada Lineal (Weighted Moving Average) sobre src con período period.
func WMA(src []float64, period int) IndicatorResult {
	return WMAInto(nil, src, period)
}

// WMAInto calcula la WMA en O(N) amortizado reutilizando dst (Offset = period-1, 0 allocs),
// usando desplazamiento por ancla local y re-anclaje periódico para preservar precisión numérica.
func WMAInto(dst []float64, src []float64, period int) IndicatorResult {
	if period <= 0 || len(src) == 0 {
		return IndicatorResult{Values: dst[:0], Offset: 0}
	}

	offset := period - 1
	out := PrepareBuffer(dst, len(src), offset)

	if len(src) < period {
		return IndicatorResult{Values: out, Offset: offset}
	}

	if period == 1 {
		copy(out, src)
		return IndicatorResult{Values: out, Offset: offset}
	}
	if _, err := taCore.WMA(0, len(src)-1, src, period, out[offset:]); err == nil {
		return IndicatorResult{Values: out, Offset: offset}
	}

	weightSum := float64(period*(period+1)) / 2.0
	pf := float64(period)

	// Re-anclaje periódico + desplazamiento por ancla local para mantener O(N) amortizado
	// evitando deriva de punto flotante en series largas o precios altos.
	reanchorStep := 1024
	if period*4 > reanchorStep {
		reanchorStep = period * 4
	}

	var anchor, simpleSum, weightedSum float64
	nextReanchor := offset

	for i := offset; i < len(src); i++ {
		if i == nextReanchor || weightedSum != weightedSum {
			anchor = src[i]
			simpleSum = 0.0
			weightedSum = 0.0
			for j := 0; j < period; j++ {
				d := src[i-period+1+j] - anchor
				simpleSum += d
				weightedSum += d * float64(j+1)
			}
			nextReanchor = i + reanchorStep
		} else {
			dIn := src[i] - anchor
			dOut := src[i-period] - anchor
			weightedSum += pf*dIn - simpleSum
			simpleSum += dIn - dOut
		}
		out[i] = anchor + weightedSum/weightSum
	}

	return IndicatorResult{Values: out, Offset: offset}
}
