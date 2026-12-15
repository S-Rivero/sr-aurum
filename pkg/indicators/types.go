package indicators

import (
	"math"
)

// IndicatorResult almacena la serie calculada de un indicador y su Offset de warmup (índices [0..Offset-1] en NaN).
type IndicatorResult struct {
	Values []float64
	Offset int
}

// MACDResult agrupa las tres series de salida del indicador MACD (Line, Signal e Hist).
type MACDResult struct {
	Line   IndicatorResult
	Signal IndicatorResult
	Hist   IndicatorResult
}

// BBandsResult agrupa las tres bandas de Bollinger (Upper, Middle y Lower).
type BBandsResult struct {
	Upper  IndicatorResult
	Middle IndicatorResult
	Lower  IndicatorResult
}

// StochResult agrupa las líneas %K y %D del oscilador Estocástico.
type StochResult struct {
	K IndicatorResult
	D IndicatorResult
}

// ADXResult agrupa las series direccionales +DI, -DI y el índice de fuerza de tendencia ADX.
type ADXResult struct {
	PlusDI  IndicatorResult
	MinusDI IndicatorResult
	ADX     IndicatorResult
}

// DonchianResult agrupa las tres bandas del Canal de Donchian (Upper, Middle y Lower).
type DonchianResult struct {
	Upper  IndicatorResult
	Middle IndicatorResult
	Lower  IndicatorResult
}

// SupertrendResult agrupa la línea de precio del Supertrend y su serie direccional (+1 alcista, -1 bajista).
type SupertrendResult struct {
	Line      IndicatorResult
	Direction IndicatorResult
}

// KeltnerResult agrupa las tres bandas del Canal de Keltner (Upper, Middle y Lower).
type KeltnerResult struct {
	Upper  IndicatorResult
	Middle IndicatorResult
	Lower  IndicatorResult
}

// PrepareBuffer reutiliza dst si cap(dst) >= n (0 allocs en hot-path) o aloca uno nuevo,
// inicializando el tramo de warmup [0..offset-1] en math.NaN().
func PrepareBuffer(dst []float64, n int, offset int) []float64 {
	if n <= 0 {
		return dst[:0]
	}
	if cap(dst) >= n {
		dst = dst[:n]
	} else {
		dst = make([]float64, n)
	}
	for i := 0; i < offset && i < n; i++ {
		dst[i] = math.NaN()
	}
	return dst
}

// Len retorna la cantidad total de elementos en la serie del indicador.
func (r IndicatorResult) Len() int {
	return len(r.Values)
}

// IsValidAt retorna true si idx está dentro de rango, superó el Offset de warmup y no es NaN.
func (r IndicatorResult) IsValidAt(idx int) bool {
	return idx >= r.Offset && idx >= 0 && idx < len(r.Values) && !math.IsNaN(r.Values[idx])
}

// ValueAt retorna el valor del indicador en idx o math.NaN() si el índice está en warmup o fuera de rango.
func (r IndicatorResult) ValueAt(idx int) float64 {
	if r.IsValidAt(idx) {
		return r.Values[idx]
	}
	return math.NaN()
}
