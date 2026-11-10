package indicators

// SMA calcula la Media Móvil Simple de período period sobre src.
func SMA(src []float64, period int) IndicatorResult {
	return SMAInto(nil, src, period)
}

// SMAInto calcula la Media Móvil Simple reutilizando dst si tiene capacidad suficiente (0 allocs/op).
// Offset = period - 1. Si period <= 0 o len(src) == 0, retorna slice vacío con Offset = max(0, period-1).
func SMAInto(dst []float64, src []float64, period int) IndicatorResult {
	// TODO: implementar en T2
	return IndicatorResult{}
}

// WMA calcula la Media Móvil Ponderada lineal de período period sobre src.
func WMA(src []float64, period int) IndicatorResult {
	return WMAInto(nil, src, period)
}

// WMAInto calcula la Media Móvil Ponderada reutilizando dst si tiene capacidad suficiente (0 allocs/op).
// Pesos lineales 1..period con divisor period*(period+1)/2. Offset = period - 1.
func WMAInto(dst []float64, src []float64, period int) IndicatorResult {
	// TODO: implementar en T2
	return IndicatorResult{}
}
