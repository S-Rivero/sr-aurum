package indicators

// MACD calcula el Moving Average Convergence Divergence (MACD) con sus tres componentes (Line, Signal, Hist).
func MACD(src []float64, fastPeriod, slowPeriod, signalPeriod int) MACDResult {
	return MACDInto(nil, nil, nil, src, fastPeriod, slowPeriod, signalPeriod)
}

// MACDInto calcula el MACD reutilizando los buffers dstLine, dstSignal y dstHist sin alocaciones internas.
func MACDInto(dstLine, dstSignal, dstHist, src []float64, fastPeriod, slowPeriod, signalPeriod int) MACDResult {
	if fastPeriod <= 0 || slowPeriod <= 0 || signalPeriod <= 0 || len(src) == 0 {
		return MACDResult{
			Line:   IndicatorResult{Values: dstLine[:0], Offset: 0},
			Signal: IndicatorResult{Values: dstSignal[:0], Offset: 0},
			Hist:   IndicatorResult{Values: dstHist[:0], Offset: 0},
		}
	}

	lineOffset := slowPeriod - 1
	if fastPeriod-1 > lineOffset {
		lineOffset = fastPeriod - 1
	}
	sigOffset := lineOffset + signalPeriod - 1

	line := PrepareBuffer(dstLine, len(src), lineOffset)
	sig := PrepareBuffer(dstSignal, len(src), sigOffset)
	hist := PrepareBuffer(dstHist, len(src), sigOffset)

	if len(src) <= lineOffset {
		return MACDResult{
			Line:   IndicatorResult{Values: line, Offset: lineOffset},
			Signal: IndicatorResult{Values: sig, Offset: sigOffset},
			Hist:   IndicatorResult{Values: hist, Offset: sigOffset},
		}
	}

	alphaFast := 2.0 / float64(fastPeriod+1)
	alphaSlow := 2.0 / float64(slowPeriod+1)

	var fastVal float64
	for i := 0; i < fastPeriod; i++ {
		fastVal += src[i]
	}
	fastVal /= float64(fastPeriod)
	for i := fastPeriod; i <= lineOffset; i++ {
		fastVal = (src[i]-fastVal)*alphaFast + fastVal
	}

	var slowVal float64
	for i := 0; i < slowPeriod; i++ {
		slowVal += src[i]
	}
	slowVal /= float64(slowPeriod)
	for i := slowPeriod; i <= lineOffset; i++ {
		slowVal = (src[i]-slowVal)*alphaSlow + slowVal
	}

	line[lineOffset] = fastVal - slowVal
	for i := lineOffset + 1; i < len(src); i++ {
		fastVal = (src[i]-fastVal)*alphaFast + fastVal
		slowVal = (src[i]-slowVal)*alphaSlow + slowVal
		line[i] = fastVal - slowVal
	}

	if len(src) > sigOffset {
		var sum float64
		for i := lineOffset; i < lineOffset+signalPeriod; i++ {
			sum += line[i]
		}
		sig[sigOffset] = sum / float64(signalPeriod)

		alphaSig := 2.0 / float64(signalPeriod+1)
		for i := sigOffset + 1; i < len(src); i++ {
			sig[i] = (line[i]-sig[i-1])*alphaSig + sig[i-1]
		}

		for i := sigOffset; i < len(src); i++ {
			hist[i] = line[i] - sig[i]
		}
	}

	return MACDResult{
		Line:   IndicatorResult{Values: line, Offset: lineOffset},
		Signal: IndicatorResult{Values: sig, Offset: sigOffset},
		Hist:   IndicatorResult{Values: hist, Offset: sigOffset},
	}
}
