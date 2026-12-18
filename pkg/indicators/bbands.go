package indicators

import (
	"math"

	talib "ta-lib.github.io/go"
)

// BollingerBands calcula las Bandas de Bollinger (Upper, Middle, Lower) para la serie src.
func BollingerBands(src []float64, period int, stdDevMult float64) BBandsResult {
	return BollingerBandsInto(nil, nil, nil, src, period, stdDevMult)
}

// BollingerBandsInto calcula las Bandas de Bollinger reutilizando los buffers dstUpper, dstMiddle y dstLower.
func BollingerBandsInto(dstUpper, dstMiddle, dstLower, src []float64, period int, stdDevMult float64) BBandsResult {
	if period <= 0 || len(src) == 0 {
		return BBandsResult{}
	}
	offset := period - 1
	u := PrepareBuffer(dstUpper, len(src), offset)
	m := PrepareBuffer(dstMiddle, len(src), offset)
	l := PrepareBuffer(dstLower, len(src), offset)

	if len(src) < period {
		return BBandsResult{
			Upper:  IndicatorResult{Values: u, Offset: offset},
			Middle: IndicatorResult{Values: m, Offset: offset},
			Lower:  IndicatorResult{Values: l, Offset: offset},
		}
	}
	if _, err := taCore.BBANDS(0, len(src)-1, src, period, stdDevMult, stdDevMult, talib.MATypeSMA,
		u[offset:], m[offset:], l[offset:]); err == nil {
		return BBandsResult{
			Upper:  IndicatorResult{Values: u, Offset: offset},
			Middle: IndicatorResult{Values: m, Offset: offset},
			Lower:  IndicatorResult{Values: l, Offset: offset},
		}
	}

	pf := float64(period)

	// Re-anclaje periódico + shift por ancla local para evitar cancelación catastrófica
	// en var = E[X^2] - E[X]^2 con precios altos (ej. BTC ~ $100k) manteniendo O(N) amortizado.
	reanchorStep := 1024
	if period*4 > reanchorStep {
		reanchorStep = period * 4
	}

	var anchor, sum, sumSq float64
	nextReanchor := offset

	for i := offset; i < len(src); i++ {
		if i == nextReanchor || sum != sum || sumSq != sumSq {
			anchor = src[i]
			sum = 0.0
			sumSq = 0.0
			for j := 0; j < period; j++ {
				d := src[i-period+1+j] - anchor
				sum += d
				sumSq += d * d
			}
			nextReanchor = i + reanchorStep
		} else {
			dIn := src[i] - anchor
			dOut := src[i-period] - anchor
			sum += dIn - dOut
			sumSq += dIn*dIn - dOut*dOut
		}

		localMean := sum / pf
		variance := (sumSq / pf) - (localMean * localMean)
		if variance < 0 {
			variance = 0
		}
		sigma := math.Sqrt(variance)
		mean := anchor + localMean

		u[i] = mean + stdDevMult*sigma
		m[i] = mean
		l[i] = mean - stdDevMult*sigma
	}

	return BBandsResult{
		Upper:  IndicatorResult{Values: u, Offset: offset},
		Middle: IndicatorResult{Values: m, Offset: offset},
		Lower:  IndicatorResult{Values: l, Offset: offset},
	}
}
