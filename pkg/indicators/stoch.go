package indicators

import (
	"math"
)

func Stochastic(high, low, close []float64, kPeriod, kSlow, dPeriod int) StochResult {
	return StochasticInto(nil, nil, high, low, close, kPeriod, kSlow, dPeriod)
}

func StochasticInto(dstK, dstD, high, low, close []float64, kPeriod, kSlow, dPeriod int) StochResult {
	if kPeriod <= 0 || kSlow <= 0 || dPeriod <= 0 || len(close) == 0 || len(high) != len(close) || len(low) != len(close) {
		return StochResult{
			K: IndicatorResult{Values: dstK, Offset: 0},
			D: IndicatorResult{Values: dstD, Offset: 0},
		}
	}

	fastOffset := kPeriod - 1
	kOffset := kPeriod + kSlow - 2
	dOffset := kPeriod + kSlow + dPeriod - 3

	outK := PrepareBuffer(dstK, len(close), kOffset)
	outD := PrepareBuffer(dstD, len(close), dOffset)

	if len(close) < kPeriod {
		return StochResult{
			K: IndicatorResult{Values: outK, Offset: kOffset},
			D: IndicatorResult{Values: outD, Offset: dOffset},
		}
	}

	for i := fastOffset; i < len(close); i++ {
		start := i - kPeriod + 1
		end := i + 1
		if start < 0 {
			start = 0
		}
		hh := math.NaN()
		ll := math.NaN()
		for j := start; j < end && j < len(high); j++ {
			if math.IsNaN(hh) || high[j] > hh {
				hh = high[j]
			}
			if math.IsNaN(ll) || low[j] < ll {
				ll = low[j]
			}
		}
		if math.IsNaN(hh) || math.IsNaN(ll) || hh == ll {
			outK[i] = 50.0
		} else {
			outK[i] = 100.0 * (close[i] - ll) / (hh - ll)
		}
	}

	for i := kOffset; i < len(close); i++ {
		start := i - kSlow + 1
		end := i + 1
		if start < 0 {
			start = 0
		}
		sum := 0.0
		count := 0
		for j := start; j < end && j < len(outK); j++ {
			if !math.IsNaN(outK[j]) {
				sum += outK[j]
				count++
			}
		}
		if count > 0 {
			outK[i] = sum / float64(count)
		}
	}

	for i := dOffset; i < len(close); i++ {
		start := i - dPeriod + 1
		end := i + 1
		if start < 0 {
			start = 0
		}
		sum := 0.0
		count := 0
		for j := start; j < end && j < len(outK); j++ {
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
