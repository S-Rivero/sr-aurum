package indicators

import (
	"math"
)

func ATR(high, low, close []float64, period int) IndicatorResult {
	return ATRInto(nil, high, low, close, period)
}

func ATRInto(dst, high, low, close []float64, period int) IndicatorResult {
	if period <= 0 || len(close) == 0 || len(high) != len(close) || len(low) != len(close) {
		return IndicatorResult{}
	}
	offset := period
	out := PrepareBuffer(dst, len(close), offset)
	if len(close) <= period {
		return IndicatorResult{Values: out, Offset: offset}
	}

	tr := make([]float64, len(close))
	for i := 1; i < len(close); i++ {
		tr[i] = math.Max(high[i]-low[i], math.Max(math.Abs(high[i]-close[i-1]), math.Abs(low[i]-close[i-1])))
	}

	sum := 0.0
	for i := 1; i <= period; i++ {
		sum += tr[i]
	}
	out[period] = sum / float64(period)

	for i := period + 1; i < len(close); i++ {
		trVal := tr[i]
		out[i] = (out[i-1]*float64(period-1) + trVal) / float64(period)
	}

	return IndicatorResult{Values: out, Offset: offset}
}

func BollingerBands(src []float64, period int, stdDevMult float64) BBandsResult {
	return BollingerBandsInto(nil, nil, nil, src, period, stdDevMult)
}

func BollingerBandsInto(dstUpper, dstMiddle, dstLower, src []float64, period int, stdDevMult float64) BBandsResult {
	if period <= 0 || len(src) == 0 {
		return BBandsResult{}
	}
	offset := period - 1
	u := PrepareBuffer(dstUpper, len(src), offset)
	m := PrepareBuffer(dstMiddle, len(src), offset)
	l := PrepareBuffer(dstLower, len(src), offset)

	for i := offset; i < len(src); i++ {
		sum := 0.0
		for j := 0; j < period; j++ {
			sum += src[i-period+1+j]
		}
		mean := sum / float64(period)

		sumSqDiff := 0.0
		for j := 0; j < period; j++ {
			diff := src[i-period+1+j] - mean
			sumSqDiff += diff * diff
		}
		sigma := math.Sqrt(sumSqDiff / float64(period))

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
