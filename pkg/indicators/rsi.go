package indicators

import (
	"math"
)

// RSI calcula el Relative Strength Index (suavizado de Wilder) sobre src con período period.
func RSI(src []float64, period int) IndicatorResult {
	return RSIInto(nil, src, period)
}

// RSIInto calcula el RSI de Wilder reutilizando el buffer dst sin alocaciones internas (Offset = period).
func RSIInto(dst []float64, src []float64, period int) IndicatorResult {
	if period <= 0 || len(src) == 0 {
		return IndicatorResult{Values: dst[:0], Offset: 0}
	}

	offset := period
	out := PrepareBuffer(dst, len(src), offset)

	if len(src) <= period {
		return IndicatorResult{Values: out, Offset: offset}
	}

	var avgGain, avgLoss float64
	for i := 1; i <= period; i++ {
		change := src[i] - src[i-1]
		if change > 0 {
			avgGain += change
		} else {
			avgLoss -= change // loss es positivo
		}
	}
	avgGain /= float64(period)
	avgLoss /= float64(period)

	// Asignar RSI en i = period (CRÍTICO: inmediatamente antes de entrar al bucle de Wilder)
	if avgGain == 0 && avgLoss == 0 {
		out[period] = 0.0
	} else if avgLoss == 0 {
		out[period] = 100.0
	} else {
		rs := avgGain / avgLoss
		out[period] = 100.0 - 100.0/(1.0+rs)
	}

	for i := period + 1; i < len(src); i++ {
		change := src[i] - src[i-1]
		var gain, loss float64
		if change > 0 {
			gain = change
			loss = 0.0
		} else {
			gain = 0.0
			loss = -change
		}

		avgGain = (avgGain*float64(period-1) + gain) / float64(period)
		avgLoss = (avgLoss*float64(period-1) + loss) / float64(period)

		var rs float64
		if avgGain == 0 && avgLoss == 0 {
			rs = 0.0
		} else if avgLoss == 0 {
			rs = math.Inf(1)
		} else {
			rs = avgGain / avgLoss
		}
		out[i] = 100.0 - 100.0/(1.0+rs)
	}

	return IndicatorResult{Values: out, Offset: offset}
}
