package indicators

func SMA(src []float64, period int) IndicatorResult {
	return SMAInto(nil, src, period)
}

func SMAInto(dst []float64, src []float64, period int) IndicatorResult {
	if period <= 0 || len(src) == 0 {
		return IndicatorResult{Values: dst[:0], Offset: 0}
	}

	offset := period - 1
	out := PrepareBuffer(dst, len(src), offset)

	if len(src) < period {
		return IndicatorResult{Values: out, Offset: offset}
	}

	var sum float64
	for i := 0; i < len(src); i++ {
		sum += src[i]
		if i >= period {
			sum -= src[i-period]
		}
		if i >= period-1 {
			out[i] = sum / float64(period)
		}
	}

	return IndicatorResult{Values: out, Offset: offset}
}
