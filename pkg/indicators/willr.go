package indicators

// WilliamsR calcula el oscilador Williams %R sobre (high, low, close) en el rango [-100, 0].
func WilliamsR(high, low, close []float64, period int) IndicatorResult {
	return WilliamsRInto(nil, high, low, close, period)
}

// WilliamsRInto calcula Williams %R reutilizando el buffer dst sin alocaciones internas (Offset = period-1).
func WilliamsRInto(dst, high, low, close []float64, period int) IndicatorResult {
	if period <= 0 || len(close) == 0 || len(high) != len(close) || len(low) != len(close) {
		return IndicatorResult{Values: dst[:0], Offset: 0}
	}

	offset := period - 1
	out := PrepareBuffer(dst, len(close), offset)

	if len(close) < period {
		return IndicatorResult{Values: out, Offset: offset}
	}

	for i := offset; i < len(close); i++ {
		hh := high[i-period+1]
		ll := low[i-period+1]
		for j := 1; j < period; j++ {
			if high[i-period+1+j] > hh {
				hh = high[i-period+1+j]
			}
			if low[i-period+1+j] < ll {
				ll = low[i-period+1+j]
			}
		}
		if hh == ll {
			out[i] = -50.0
		} else {
			out[i] = -100.0 * (hh - close[i]) / (hh - ll)
		}
	}

	return IndicatorResult{Values: out, Offset: offset}
}
