package indicators

import (
	"math"
)

// ParabolicSAR calcula el Parabolic Stop and Reverse de Wilder sobre (high, low) con paso step y tope maxStep.
func ParabolicSAR(high, low []float64, step, maxStep float64) IndicatorResult {
	return ParabolicSARInto(nil, high, low, step, maxStep)
}

// ParabolicSARInto calcula Parabolic SAR reutilizando dst con clamping de 2 velas previas (Offset = 1, 0 allocs).
func ParabolicSARInto(dst, high, low []float64, step, maxStep float64) IndicatorResult {
	if len(high) == 0 || len(high) != len(low) || step <= 0 || maxStep <= 0 {
		return IndicatorResult{}
	}
	offset := 1
	out := PrepareBuffer(dst, len(high), offset)
	if len(high) < 2 {
		return IndicatorResult{Values: out, Offset: offset}
	}
	if _, err := taCore.SAR(0, len(high)-1, high, low, step, maxStep, out[offset:]); err == nil {
		return IndicatorResult{Values: out, Offset: offset}
	}

	// Inicialización siguiendo TA-Lib (ta_SAR.c): orienta tendencia inicial con -DM de barra 1.
	diffP := high[1] - high[0]
	diffM := low[0] - low[1]
	isLong := !(diffM > 0 && diffM > diffP)
	af := step
	var sar, ep float64

	if isLong {
		sar = low[0]
		ep = high[1]
	} else {
		sar = high[0]
		ep = low[1]
	}

	for i := 1; i < len(high); i++ {
		if isLong {
			if low[i] <= sar {
				// Reversión alcista -> bajista: ajusta SAR a max(ep, high[i], high[i-1]).
				isLong = false
				sar = ep
				if sar < high[i] {
					sar = high[i]
				}
				if i > 1 && sar < high[i-1] {
					sar = high[i-1]
				}
				out[i] = sar

				af = step
				ep = low[i]
				sar = sar + af*(ep-sar)
				if sar < high[i] {
					sar = high[i]
				}
				if i > 1 && sar < high[i-1] {
					sar = high[i-1]
				}
			} else {
				out[i] = sar
				if high[i] > ep {
					ep = high[i]
					af = math.Min(maxStep, af+step)
				}
				sar = sar + af*(ep-sar)
				if sar > low[i] {
					sar = low[i]
				}
				if i > 1 && sar > low[i-1] {
					sar = low[i-1]
				}
			}
		} else {
			if high[i] >= sar {
				// Reversión bajista -> alcista: ajusta SAR a min(ep, low[i], low[i-1]).
				isLong = true
				sar = ep
				if sar > low[i] {
					sar = low[i]
				}
				if i > 1 && sar > low[i-1] {
					sar = low[i-1]
				}
				out[i] = sar

				af = step
				ep = high[i]
				sar = sar + af*(ep-sar)
				if sar > low[i] {
					sar = low[i]
				}
				if i > 1 && sar > low[i-1] {
					sar = low[i-1]
				}
			} else {
				out[i] = sar
				if low[i] < ep {
					ep = low[i]
					af = math.Min(maxStep, af+step)
				}
				sar = sar + af*(ep-sar)
				if sar < high[i] {
					sar = high[i]
				}
				if i > 1 && sar < high[i-1] {
					sar = high[i-1]
				}
			}
		}
	}

	return IndicatorResult{Values: out, Offset: offset}
}
