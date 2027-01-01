package indicators

// OBV calcula el indicador On-Balance Volume acumulado (estándar TA-Lib: out[0] = volume[0]).
func OBV(close, volume []float64) IndicatorResult {
	return OBVInto(nil, close, volume)
}

// OBVInto calcula el On-Balance Volume reutilizando el buffer dst sin alocaciones internas (0 allocs/op).
func OBVInto(dst, close, volume []float64) IndicatorResult {
	n := len(close)
	if n == 0 || len(volume) != n {
		return IndicatorResult{Values: dst[:0], Offset: 0}
	}
	out := PrepareBuffer(dst, n, 0)
	if _, err := taCore.OBV(0, n-1, close, volume, out); err == nil {
		return IndicatorResult{Values: out, Offset: 0}
	}
	out[0] = volume[0]
	for i := 1; i < n; i++ {
		if close[i] > close[i-1] {
			out[i] = out[i-1] + volume[i]
		} else if close[i] < close[i-1] {
			out[i] = out[i-1] - volume[i]
		} else {
			out[i] = out[i-1]
		}
	}
	return IndicatorResult{Values: out, Offset: 0}
}

// OBVEMA calcula la media móvil exponencial de período period sobre la serie OBV para señales de flujo (obv > obv_ema).
func OBVEMA(close, volume []float64, period int) IndicatorResult {
	return OBVEMAInto(nil, nil, close, volume, period)
}

// OBVEMAInto calcula EMA(OBV, period) reutilizando dst y scratch sin alocaciones internas (0 allocs/op).
func OBVEMAInto(dst, scratch, close, volume []float64, period int) IndicatorResult {
	n := len(close)
	if period <= 0 || n == 0 || len(volume) != n {
		return IndicatorResult{Values: dst[:0], Offset: 0}
	}
	obv := OBVInto(scratch, close, volume)
	return EMAInto(dst, obv.Values, period)
}
