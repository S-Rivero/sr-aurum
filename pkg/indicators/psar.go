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

	// Inicialización
	isLong := (high[1] - high[0]) >= (low[0] - low[1])
	af := step
	var sar float64
	var ep float64

	if isLong {
		sar = low[0]
		ep = high[1]
	} else {
		sar = high[0]
		ep = low[1]
	}
	out[1] = sar

	for i := 2; i < len(high); i++ {
		sar = sar + af*(ep-sar)

		if isLong {
			// Clamping
			if sar > low[i-1] {
				sar = low[i-1]
			}
			if sar > low[i-2] {
				sar = low[i-2]
			}
			// Reversión
			if low[i] < sar {
				isLong = false
				sar = ep
				ep = low[i]
				af = step
			} else if high[i] > ep {
				ep = high[i]
				af = math.Min(maxStep, af+step)
			}
		} else {
			// Clamping
			if sar < high[i-1] {
				sar = high[i-1]
			}
			if sar < high[i-2] {
				sar = high[i-2]
			}
			// Reversión
			if high[i] > sar {
				isLong = true
				sar = ep
				ep = high[i]
				af = step
			} else if low[i] < ep {
				ep = low[i]
				af = math.Min(maxStep, af+step)
			}
		}
		out[i] = sar
	}

	return IndicatorResult{Values: out, Offset: offset}
}
