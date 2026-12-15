package indicators

import (
	"math"
)

// KeltnerChannel calcula el Canal de Keltner (Upper = EMA + mult*ATR, Middle = EMA, Lower = EMA - mult*ATR)
// con Offset = period uniforme en las tres bandas.
func KeltnerChannel(high, low, close []float64, period int, mult float64) KeltnerResult {
	return KeltnerChannelInto(nil, nil, nil, high, low, close, period, mult)
}

// KeltnerChannelInto calcula el Canal de Keltner reutilizando dstUpper, dstMiddle y dstLower sin alocaciones internas.
func KeltnerChannelInto(dstUpper, dstMiddle, dstLower, high, low, close []float64, period int, mult float64) KeltnerResult {
	n := len(close)
	if period <= 0 || mult <= 0 || n == 0 || len(high) != n || len(low) != n {
		return KeltnerResult{}
	}
	offset := period
	u := PrepareBuffer(dstUpper, n, offset)
	m := PrepareBuffer(dstMiddle, n, offset)
	l := PrepareBuffer(dstLower, n, offset)

	if n <= period {
		return KeltnerResult{
			Upper:  IndicatorResult{Values: u, Offset: offset},
			Middle: IndicatorResult{Values: m, Offset: offset},
			Lower:  IndicatorResult{Values: l, Offset: offset},
		}
	}

	// Calcular EMA(close, period) en m y alinear Offset = period para consistencia con ATR.
	emaRes := EMAInto(m, close, period)
	m = emaRes.Values
	m[period-1] = math.NaN()

	// Calcular ATR de Wilder on-the-fly para poblar Upper y Lower con 0 allocs.
	pf := float64(period)
	sumTR := 0.0
	for i := 1; i <= period; i++ {
		tr := math.Max(high[i]-low[i], math.Max(math.Abs(high[i]-close[i-1]), math.Abs(low[i]-close[i-1])))
		sumTR += tr
	}
	atr := sumTR / pf
	u[period] = m[period] + mult*atr
	l[period] = m[period] - mult*atr

	for i := period + 1; i < n; i++ {
		tr := math.Max(high[i]-low[i], math.Max(math.Abs(high[i]-close[i-1]), math.Abs(low[i]-close[i-1])))
		atr = (atr*(pf-1.0) + tr) / pf
		u[i] = m[i] + mult*atr
		l[i] = m[i] - mult*atr
	}

	return KeltnerResult{
		Upper:  IndicatorResult{Values: u, Offset: offset},
		Middle: IndicatorResult{Values: m, Offset: offset},
		Lower:  IndicatorResult{Values: l, Offset: offset},
	}
}
