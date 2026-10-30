package indicators

import (
	"math"
)

func applyEWM(series []float64, period int, wilder bool) []float64 {
	values := series
	valid := make([]int, 0)
	for i, v := range values {
		if !math.IsNaN(v) {
			valid = append(valid, i)
		}
	}
	if len(valid) < period {
		return make([]float64, len(values))
	}
	seedAt := valid[period-1]
	seeded := make([]float64, len(values))
	seeded[seedAt] = calculateMean(values[valid[:period]])
	seeded[seedAt+1:] = values[seedAt+1:]
	if wilder {
		return applyWilderEWM(seeded, period)
	}
	return applyStandardEWM(seeded, period)
}

func applyStandardEWM(series []float64, period int) []float64 {
	return applyEWMHelper(series, period, 2.0/float64(period+1))
}

func applyWilderEWM(series []float64, period int) []float64 {
	return applyEWMHelper(series, period, 1.0/float64(period))
}

func applyEWMHelper(series []float64, period int, alpha float64) []float64 {
	result := make([]float64, len(series))
	result[period-1] = series[period-1]
	for i := period; i < len(series); i++ {
		result[i] = alpha*series[i] + (1-alpha)*result[i-1]
	}
	return result
}

func calculateTrueRange(df []float64) []float64 {
	tr := make([]float64, len(df))
	for i := 1; i < len(df); i++ {
		highLow := math.Abs(df[i] - df[i-1])
		highClosePrev := math.Abs(df[i] - df[i-2])
		lowClosePrev := math.Abs(df[i] - df[i-2])
		tr[i] = math.Max(highLow, math.Max(highClosePrev, lowClosePrev))
	}
	return tr
}

func isBelow(series []float64, threshold float64) []bool {
	result := make([]bool, len(series))
	for i := range series {
		result[i] = series[i] < threshold
	}
	return result
}

func isAbove(series []float64, threshold float64) []bool {
	result := make([]bool, len(series))
	for i := range series {
		result[i] = series[i] > threshold
	}
	return result
}

func turnUp(series []float64, threshold float64) []bool {
	result := make([]bool, len(series))
	result[0] = false
	for i := 1; i < len(series); i++ {
		result[i] = series[i] < threshold && series[i] > series[i-1]
	}
	return result
}

func turnDown(series []float64, threshold float64) []bool {
	result := make([]bool, len(series))
	result[0] = false
	for i := 1; i < len(series); i++ {
		result[i] = series[i] > threshold && series[i] < series[i-1]
	}
	return result
}

func crossAbove(s1 []float64, s2 interface{}) []bool {
	result := make([]bool, len(s1))
	result[0] = false
	for i := 1; i < len(s1); i++ {
		var val2 float64
		if s2Val, ok := s2.(float64); ok {
			val2 = s2Val
		} else {
			val2 = s2.([]float64)[i]
		}
		result[i] = s1[i] < val2 && s1[i] > s1[i-1]
	}
	return result
}

func crossBelow(s1 []float64, s2 interface{}) []bool {
	result := make([]bool, len(s1))
	result[0] = false
	for i := 1; i < len(s1); i++ {
		var val2 float64
		if s2Val, ok := s2.(float64); ok {
			val2 = s2Val
		} else {
			val2 = s2.([]float64)[i]
		}
		result[i] = s1[i] > val2 && s1[i] < s1[i-1]
	}
	return result
}

func calculateMean(values []float64) float64 {
	sum := 0.0
	for _, v := range values {
		sum += v
	}
	return sum / float64(len(values))
}