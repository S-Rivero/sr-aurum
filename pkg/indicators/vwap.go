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

// VWAPSession calcula el VWAP acumulado de sesión diaria reiniciando en resetHourUTC (0..23 UTC; ej. 0=UTC diario, 8=Europa, 13=NY).
func VWAPSession(timestamps []int64, high, low, close, volume []float64, resetHourUTC int) IndicatorResult {
	return VWAPSessionInto(nil, timestamps, high, low, close, volume, resetHourUTC)
}

// VWAPSessionInto calcula el VWAP de sesión reutilizando dst sin alocaciones internas (0 allocs/op).
func VWAPSessionInto(dst []float64, timestamps []int64, high, low, close, volume []float64, resetHourUTC int) IndicatorResult {
	n := len(close)
	if resetHourUTC < 0 || resetHourUTC > 23 || n == 0 || len(timestamps) != n || len(high) != n || len(low) != n || len(volume) != n {
		return IndicatorResult{Values: dst[:0], Offset: 0}
	}
	out := PrepareBuffer(dst, n, 0)

	const dayMs int64 = 86_400_000
	shiftMs := int64(resetHourUTC) * 3_600_000

	var prevSession int64
	var sumPV, sumV float64

	for i := 0; i < n; i++ {
		shifted := timestamps[i] - shiftMs
		session := shifted / dayMs
		if shifted < 0 && shifted%dayMs != 0 {
			session--
		}
		if i == 0 || session != prevSession {
			sumPV = 0.0
			sumV = 0.0
			prevSession = session
		}
		tp := (high[i] + low[i] + close[i]) / 3.0
		v := volume[i]
		sumPV += tp * v
		sumV += v
		if sumV > 0.0 {
			out[i] = sumPV / sumV
		} else {
			out[i] = close[i]
		}
	}

	return IndicatorResult{Values: out, Offset: 0}
}
