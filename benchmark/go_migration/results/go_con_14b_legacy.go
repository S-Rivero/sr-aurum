package helpers

import (
	"math"
	"math/rand"
	"time"
)

func init() {
	rand.Seed(time.Now().UnixNano())
}

func applyEWMA(series []float64, period int, wilder bool) []float64 {
	n := len(series)
	if n == 0 {
		return nil
	}

	seeded := make([]float64, n)
	var alpha float64
	if wilder {
		alpha = 1.0 / float64(period)
	} else {
		alpha = 2.0 / float64(period+1)
	}

	// Find the first valid (non-NaN) value
	var seedAt int
	for i, v := range series {
		if !math.IsNaN(v) {
			seedAt = i
			break
		}
	}

	// Calculate the initial seed value
	var sum float64
	for i := seedAt - period + 1; i <= seedAt; i++ {
		sum += series[i]
	}
	seeded[seedAt] = sum / float64(period)

	// Apply the EMA formula
	for i := seedAt + 1; i < n; i++ {
		if !math.IsNaN(series[i]) {
			seeded[i] = alpha*series[i] + (1-alpha)*seeded[i-1]
		} else {
			seeded[i] = math.NaN()
		}
	}

	return seeded
}

func applyWilderSum(series []float64, period int) []float64 {
	n := len(series)
	if n == 0 {
		return nil
	}

	seeded := make([]float64, n)

	// Find the first valid (non-NaN) value
	var seedAt int
	for i, v := range series {
		if !math.IsNaN(v) {
			seedAt = i
			break
		}
	}

	// Calculate the initial seed value
	var sum float64
	for i := seedAt - period + 1; i < seedAt; i++ {
		sum += series[i]
	}
	seeded[seedAt] = sum / float64(period)

	// Apply the Wilder sum formula
	for i := seedAt + 1; i < n; i++ {
		if !math.IsNaN(series[i]) {
			seeded[i] = seeded[i-1] - seeded[i-1]/float64(period) + series[i]
		} else {
			seeded[i] = math.NaN()
		}
	}

	return seeded
}

func calculateTrueRange(df map[string][]float64) []float64 {
	high := df["high"]
	low := df["low"]
	close := df["close"]

	n := len(high)
	if n == 0 {
		return nil
	}

	tr := make([]float64, n)
	for i := 0; i < n; i++ {
		if i == 0 || math.IsNaN(close[i-1]) {
			tr[i] = math.NaN()
			continue
		}
		tr[i] = math.Max(math.Max(high[i]-low[i], math.Abs(high[i]-close[i-1])), math.Abs(low[i]-close[i-1]))
	}

	return tr
}

func isBelow(series []float64, threshold float64) []bool {
	n := len(series)
	result := make([]bool, n)
	for i := 0; i < n; i++ {
		result[i] = series[i] < threshold
	}
	return result
}

func isAbove(series []float64, threshold float64) []bool {
	n := len(series)
	result := make([]bool, n)
	for i := 0; i < n; i++ {
		result[i] = series[i] > threshold
	}
	return result
}

func turnUp(series []float64, threshold float64) []bool {
	n := len(series)
	result := make([]bool, n)
	if n < 2 {
		return result
	}
	for i := 1; i < n; i++ {
		result[i] = series[i] < threshold && series[i] > series[i-1]
	}
	return result
}

func turnDown(series []float64, threshold float64) []bool {
	n := len(series)
	result := make([]bool, n)
	if n < 2 {
		return result
	}
	for i := 1; i < n; i++ {
		result[i] = series[i] > threshold && series[i] < series[i-1]
	}
	return result
}

func crossAbove(s1 []float64, s2 []float64) []bool {
	return cross(s1, s2, func(a, b float64) bool { return a > b })
}

func crossBelow(s1 []float64, s2 []float64) []bool {
	return cross(s1, s2, func(a, b float64) bool { return a < b })
}

func cross(s1 []float64, s2 []float64, op func(float64, float64) bool) []bool {
	n := len(s1)
	result := make([]bool, n)
	if n < 2 {
		return result
	}
	for i := 1; i < n; i++ {
		result[i] = op(s1[i], s2[i]) && !op(s1[i-1], s2[i-1])
	}
	return result
}
