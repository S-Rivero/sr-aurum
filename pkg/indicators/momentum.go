package indicators

// Stochastic calcula el oscilador Estocástico (%K suavizado con SMA(kSlow) y %D = SMA(%K, dPeriod)).
func Stochastic(high, low, close []float64, kPeriod, kSlow, dPeriod int) StochResult {
	return StochasticInto(nil, nil, high, low, close, kPeriod, kSlow, dPeriod)
}

// StochasticInto calcula %K y %D reutilizando dstK y dstD.
// FastK en i >= kPeriod-1: 100 * (close[i] - lowestLow) / (highestHigh - lowestLow); si highestHigh == lowestLow, FastK = 50.0.
// K = SMA(FastK, kSlow) con Offset = kPeriod + kSlow - 2.
// D = SMA(K, dPeriod) con Offset = kPeriod + kSlow + dPeriod - 3.
func StochasticInto(dstK, dstD, high, low, close []float64, kPeriod, kSlow, dPeriod int) StochResult {
	// TODO: implementar en T5
	return StochResult{}
}

// WilliamsR calcula el oscilador Williams %R de período period.
func WilliamsR(high, low, close []float64, period int) IndicatorResult {
	return WilliamsRInto(nil, high, low, close, period)
}

// WilliamsRInto calcula Williams %R reutilizando dst (Offset = period - 1).
// En i >= period-1: -100 * (highestHigh - close[i]) / (highestHigh - lowestLow); si highestHigh == lowestLow, vale -50.0.
func WilliamsRInto(dst, high, low, close []float64, period int) IndicatorResult {
	// TODO: implementar en T5
	return IndicatorResult{}
}
