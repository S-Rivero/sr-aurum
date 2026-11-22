package indicators

import (
	"math"
)

// Supertrend calcula el indicador Supertrend basado en ATR de Wilder, retornando la línea de nivel
// y la dirección (+1.0 alcista, -1.0 bajista) con causalidad estricta (Offset = period).
func Supertrend(high, low, close []float64, period int, mult float64) SupertrendResult {
	return SupertrendInto(nil, nil, high, low, close, period, mult)
}

// SupertrendInto calcula el indicador Supertrend reutilizando dstLine y dstDir sin alocaciones internas.
func SupertrendInto(dstLine, dstDir, high, low, close []float64, period int, mult float64) SupertrendResult {
	n := len(close)
	if period <= 0 || mult <= 0 || n == 0 || len(high) != n || len(low) != n {
		return SupertrendResult{}
	}
	offset := period
	line := PrepareBuffer(dstLine, n, offset)
	dir := PrepareBuffer(dstDir, n, offset)

	if n <= period {
		return SupertrendResult{
			Line:      IndicatorResult{Values: line, Offset: offset},
			Direction: IndicatorResult{Values: dir, Offset: offset},
		}
	}

	// Inicialización de ATR de Wilder en i = period.
	pf := float64(period)
	sumTR := 0.0
	for i := 1; i <= period; i++ {
		tr := math.Max(high[i]-low[i], math.Max(math.Abs(high[i]-close[i-1]), math.Abs(low[i]-close[i-1])))
		sumTR += tr
	}
	atr := sumTR / pf

	hl2 := 0.5 * (high[period] + low[period])
	finalUpper := hl2 + mult*atr
	finalLower := hl2 - mult*atr

	curDir := 1.0
	if close[period] < hl2 {
		curDir = -1.0
	}
	dir[period] = curDir
	if curDir > 0 {
		line[period] = finalLower
	} else {
		line[period] = finalUpper
	}

	for i := period + 1; i < n; i++ {
		tr := math.Max(high[i]-low[i], math.Max(math.Abs(high[i]-close[i-1]), math.Abs(low[i]-close[i-1])))
		atr = (atr*(pf-1.0) + tr) / pf

		hl2 = 0.5 * (high[i] + low[i])
		basicUpper := hl2 + mult*atr
		basicLower := hl2 - mult*atr

		if basicUpper < finalUpper || close[i-1] > finalUpper {
			finalUpper = basicUpper
		}
		if basicLower > finalLower || close[i-1] < finalLower {
			finalLower = basicLower
		}

		if curDir > 0 {
			if close[i] < finalLower {
				curDir = -1.0
				line[i] = finalUpper
			} else {
				line[i] = finalLower
			}
		} else {
			if close[i] > finalUpper {
				curDir = 1.0
				line[i] = finalLower
			} else {
				line[i] = finalUpper
			}
		}
		dir[i] = curDir
	}

	return SupertrendResult{
		Line:      IndicatorResult{Values: line, Offset: offset},
		Direction: IndicatorResult{Values: dir, Offset: offset},
	}
}
