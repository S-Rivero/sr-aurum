package indicators

// VWAPRolling calcula el Volume Weighted Average Price móvil sobre una ventana de period velas cerradas
// usando precio típico HLC3 = (High + Low + Close) / 3.
func VWAPRolling(high, low, close, volume []float64, period int) IndicatorResult {
	return VWAPRollingInto(nil, high, low, close, volume, period)
}

// VWAPRollingInto calcula el VWAP móvil reutilizando el buffer dst sin alocaciones internas (0 allocs/op).
func VWAPRollingInto(dst, high, low, close, volume []float64, period int) IndicatorResult {
	n := len(close)
	if period <= 0 || n == 0 || len(high) != n || len(low) != n || len(volume) != n {
		return IndicatorResult{Values: dst[:0], Offset: 0}
	}
	offset := period - 1
	out := PrepareBuffer(dst, n, offset)
	if n < period {
		return IndicatorResult{Values: out, Offset: offset}
	}

	reanchorStep := 1024
	if period*4 > reanchorStep {
		reanchorStep = period * 4
	}

	var sumPV, sumV float64
	nextReanchor := offset

	for i := offset; i < n; i++ {
		if i == nextReanchor || sumPV != sumPV || sumV != sumV {
			sumPV = 0.0
			sumV = 0.0
			for j := i - period + 1; j <= i; j++ {
				tp := (high[j] + low[j] + close[j]) / 3.0
				v := volume[j]
				sumPV += tp * v
				sumV += v
			}
			nextReanchor = i + reanchorStep
		} else {
			tpIn := (high[i] + low[i] + close[i]) / 3.0
			vIn := volume[i]
			tpOut := (high[i-period] + low[i-period] + close[i-period]) / 3.0
			vOut := volume[i-period]
			sumPV += tpIn*vIn - tpOut*vOut
			sumV += vIn - vOut
		}

		if sumV > 0.0 {
			out[i] = sumPV / sumV
		} else {
			out[i] = close[i]
		}
	}

	return IndicatorResult{Values: out, Offset: offset}
}
