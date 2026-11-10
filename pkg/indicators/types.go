package indicators

// IndicatorResult representa una serie de salida de un indicador alineada 1:1 con el slice de velas de entrada.
// Para todo índice i < Offset, Values[i] contiene math.NaN().
type IndicatorResult struct {
	Values []float64
	Offset int
}

// MACDResult agrupa las 3 líneas de salida del indicador MACD, cada una alineada 1:1 con las velas.
type MACDResult struct {
	Line   IndicatorResult
	Signal IndicatorResult
	Hist   IndicatorResult
}

// BBandsResult agrupa las 3 bandas de Bollinger, cada una alineada 1:1 con las velas.
type BBandsResult struct {
	Upper  IndicatorResult
	Middle IndicatorResult
	Lower  IndicatorResult
}

// StochResult agrupa las líneas %K y %D del oscilador Estocástico, alineadas 1:1 con las velas.
type StochResult struct {
	K IndicatorResult
	D IndicatorResult
}

// ADXResult agrupa las líneas +DI, -DI y ADX del sistema direccional de Wilder, alineadas 1:1 con las velas.
type ADXResult struct {
	PlusDI  IndicatorResult
	MinusDI IndicatorResult
	ADX     IndicatorResult
}

// PrepareBuffer reutiliza dst si cap(dst) >= n (rebanando dst[:n]) o aloca un nuevo slice de longitud n,
// y rellena con math.NaN() las posiciones en el rango [0, min(offset, n)).
func PrepareBuffer(dst []float64, n int, offset int) []float64 {
	// TODO: implementar en T1
	return nil
}

// Len retorna la cantidad de elementos en el resultado del indicador.
func (r IndicatorResult) Len() int {
	// TODO: implementar en T1
	return 0
}

// IsValidAt indica si el índice idx está dentro de rango [Offset, Len()) y su valor no es NaN.
func (r IndicatorResult) IsValidAt(idx int) bool {
	// TODO: implementar en T1
	return false
}

// ValueAt devuelve el valor en idx si IsValidAt(idx) es true, o math.NaN() en caso contrario.
func (r IndicatorResult) ValueAt(idx int) float64 {
	// TODO: implementar en T1
	return 0
}
