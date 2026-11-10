package indicators

// RSI calcula el Relative Strength Index con suavizado de Wilder (Offset = period).
func RSI(src []float64, period int) IndicatorResult {
	return RSIInto(nil, src, period)
}

// RSIInto calcula el RSI reutilizando dst si cap(dst) >= len(src) (0 allocs/op).
// Semilla en i = period con promedio simple de ganancias y pérdidas en i = 1..period.
// Si avgGain == 0 && avgLoss == 0 -> 0.0; si avgLoss == 0 -> 100.0.
func RSIInto(dst []float64, src []float64, period int) IndicatorResult {
	// TODO: implementar en T4
	return IndicatorResult{}
}

// MACD calcula Moving Average Convergence Divergence (Line = EMA(fast)-EMA(slow), Signal = EMA(Line, signal), Hist = Line-Signal).
func MACD(src []float64, fastPeriod, slowPeriod, signalPeriod int) MACDResult {
	return MACDInto(nil, nil, nil, src, fastPeriod, slowPeriod, signalPeriod)
}

// MACDInto calcula MACD reutilizando dstLine, dstSignal y dstHist.
// Line tiene Offset = slowPeriod - 1 (restando EMA(fast) y EMA(slow) desde slowPeriod - 1).
// Signal e Hist tienen Offset = slowPeriod + signalPeriod - 2 (semilla SMA(signalPeriod) sobre Line[slowPeriod-1 : slowPeriod+signalPeriod-1]).
func MACDInto(dstLine, dstSignal, dstHist, src []float64, fastPeriod, slowPeriod, signalPeriod int) MACDResult {
	// TODO: implementar en T4
	return MACDResult{}
}
