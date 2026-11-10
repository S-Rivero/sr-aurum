package indicators

// ATR calcula el Average True Range de Wilder de período period (Offset = period).
func ATR(high, low, close []float64, period int) IndicatorResult {
	return ATRInto(nil, high, low, close, period)
}

// ATRInto calcula el ATR de Wilder reutilizando dst (Offset = period).
// Para i >= 1, TR[i] = max(high[i]-low[i], max(abs(high[i]-close[i-1]), abs(low[i]-close[i-1]))).
// Semilla en i = period igual al promedio simple de TR[1..period]: sum(TR[1..period]) / float64(period).
// Para i > period: ATR[i] = (ATR[i-1]*float64(period-1) + TR[i]) / float64(period).
func ATRInto(dst, high, low, close []float64, period int) IndicatorResult {
	// TODO: implementar en T6
	return IndicatorResult{}
}

// BollingerBands calcula las Bandas de Bollinger (Media SMA(period) ± stdDevMult * sigma poblacional).
func BollingerBands(src []float64, period int, stdDevMult float64) BBandsResult {
	return BollingerBandsInto(nil, nil, nil, src, period, stdDevMult)
}

// BollingerBandsInto calcula las Bandas de Bollinger reutilizando dstUpper, dstMiddle y dstLower (Offset = period - 1).
// La desviación estándar es poblacional: sqrt(sum((x - mean)^2) / float64(period)).
func BollingerBandsInto(dstUpper, dstMiddle, dstLower, src []float64, period int, stdDevMult float64) BBandsResult {
	// TODO: implementar en T6
	return BBandsResult{}
}
