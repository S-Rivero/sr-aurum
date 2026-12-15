package indicators

// DonchianChannel calcula el Canal de Donchian (Upper, Middle, Lower) sobre las period barras previas cerradas
// [i-period .. i-1] (Offset = period), permitiendo evaluar rupturas causales close > donchian_upper y close < donchian_lower.
func DonchianChannel(high, low []float64, period int) DonchianResult {
	return DonchianChannelInto(nil, nil, nil, high, low, period)
}

// DonchianChannelInto calcula el Canal de Donchian reutilizando los buffers dstUpper, dstMiddle y dstLower sin alocaciones.
func DonchianChannelInto(dstUpper, dstMiddle, dstLower, high, low []float64, period int) DonchianResult {
	n := len(high)
	if period <= 0 || n == 0 || len(low) != n {
		return DonchianResult{}
	}
	offset := period
	u := PrepareBuffer(dstUpper, n, offset)
	m := PrepareBuffer(dstMiddle, n, offset)
	l := PrepareBuffer(dstLower, n, offset)

	if n <= period {
		return DonchianResult{
			Upper:  IndicatorResult{Values: u, Offset: offset},
			Middle: IndicatorResult{Values: m, Offset: offset},
			Lower:  IndicatorResult{Values: l, Offset: offset},
		}
	}

	for i := period; i < n; i++ {
		maxH := high[i-period]
		minL := low[i-period]
		for j := i - period + 1; j < i; j++ {
			if high[j] > maxH {
				maxH = high[j]
			}
			if low[j] < minL {
				minL = low[j]
			}
		}
		u[i] = maxH
		l[i] = minL
		m[i] = 0.5 * (maxH + minL)
	}

	return DonchianResult{
		Upper:  IndicatorResult{Values: u, Offset: offset},
		Middle: IndicatorResult{Values: m, Offset: offset},
		Lower:  IndicatorResult{Values: l, Offset: offset},
	}
}
