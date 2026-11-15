package indicators

import (
	"math"
)

// Stochastic calcula el oscilador Estocástico (%K suavizado por kSlow y %D como SMA de %K).
func Stochastic(high, low, close []float64, kPeriod, kSlow, dPeriod int) StochResult {
	return StochasticInto(nil, nil, high, low, close, kPeriod, kSlow, dPeriod)
}

// StochasticInto calcula %K y %D reutilizando dstK y dstD con ring buffer en stack (0 allocs para kSlow <= 128).
func StochasticInto(dstK, dstD, high, low, close []float64, kPeriod, kSlow, dPeriod int) StochResult {
	if kPeriod <= 0 || kSlow <= 0 || dPeriod <= 0 || len(close) == 0 || len(high) != len(close) || len(low) != len(close) {
		return StochResult{
			K: IndicatorResult{Values: dstK[:0], Offset: 0},
			D: IndicatorResult{Values: dstD[:0], Offset: 0},
		}
	}

	n := len(close)
	fastOffset := kPeriod - 1
	kOffset := kPeriod + kSlow - 2
	dOffset := kPeriod + kSlow + dPeriod - 3

	outK := PrepareBuffer(dstK, n, kOffset)
	outD := PrepareBuffer(dstD, n, dOffset)

	if n < kPeriod {
		return StochResult{
			K: IndicatorResult{Values: outK, Offset: kOffset},
			D: IndicatorResult{Values: outD, Offset: dOffset},
		}
	}

	// Ring buffer en stack para evitar sobrescribir fast%K in-place y mantener 0 allocs/op en heap.
	var stackRing [128]float64
	var fastRing []float64
	if kSlow <= len(stackRing) {
		fastRing = stackRing[:kSlow]
	} else {
		fastRing = make([]float64, kSlow)
	}
	ringPos := 0
	ringFilled := 0

	for i := fastOffset; i < n; i++ {
		start := i - kPeriod + 1
		hh := high[start]
		ll := low[start]
		for j := start + 1; j <= i; j++ {
			if high[j] > hh || math.IsNaN(hh) {
				hh = high[j]
			}
			if low[j] < ll || math.IsNaN(ll) {
				ll = low[j]
			}
		}

		var fastK float64
		if math.IsNaN(hh) || math.IsNaN(ll) || hh == ll {
			fastK = 50.0
		} else {
			fastK = 100.0 * (close[i] - ll) / (hh - ll)
		}

		if kSlow == 1 {
			outK[i] = fastK
			continue
		}

		fastRing[ringPos] = fastK
		ringPos++
		if ringPos == kSlow {
			ringPos = 0
		}
		if ringFilled < kSlow {
			ringFilled++
		}

		if i >= kOffset {
			sum := 0.0
			count := 0
			for j := 0; j < ringFilled; j++ {
				if !math.IsNaN(fastRing[j]) {
					sum += fastRing[j]
					count++
				}
			}
			if count > 0 {
				outK[i] = sum / float64(count)
			}
		}
	}

	for i := dOffset; i < n; i++ {
		start := i - dPeriod + 1
		sum := 0.0
		count := 0
		for j := start; j <= i; j++ {
			if !math.IsNaN(outK[j]) {
				sum += outK[j]
				count++
			}
		}
		if count > 0 {
			outD[i] = sum / float64(count)
		}
	}

	return StochResult{
		K: IndicatorResult{Values: outK, Offset: kOffset},
		D: IndicatorResult{Values: outD, Offset: dOffset},
	}
}
