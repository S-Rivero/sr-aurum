package indicators

// EMA calcula la Media Móvil Exponencial de período period con semilla SMA(period) en Offset = period - 1.
func EMA(src []float64, period int) IndicatorResult {
	return EMAInto(nil, src, period)
}

// EMAInto calcula la Media Móvil Exponencial reutilizando dst si tiene capacidad suficiente (0 allocs/op).
// Multiplicador alpha = 2.0 / float64(period + 1). Semilla inicial en índice period-1 igual al SMA de los primeros period elementos.
func EMAInto(dst []float64, src []float64, period int) IndicatorResult {
	// TODO: implementar en T3
	return IndicatorResult{}
}
