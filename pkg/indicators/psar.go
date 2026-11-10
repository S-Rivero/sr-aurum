package indicators

// ParabolicSAR calcula el Parabolic Stop And Reverse con paso inicial step y máximo maxStep (ej. 0.02, 0.20).
func ParabolicSAR(high, low []float64, step, maxStep float64) IndicatorResult {
	return ParabolicSARInto(nil, high, low, step, maxStep)
}

// ParabolicSARInto calcula ParabolicSAR reutilizando dst (Offset = 1).
// Dirección inicial en i = 1: isLong = (high[1] - high[0]) >= (low[0] - low[1]).
// Si isLong: SAR[1] = low[0], EP = high[1], AF = step. Si !isLong: SAR[1] = high[0], EP = low[1], AF = step.
// Para i >= 2: proyecta sar = SAR[i-1] + AF*(EP - SAR[i-1]), aplica clamping a las barras previas
// (en Long: sar = min(sar, low[i-1], low[i-2] si i>=2); en Short: sar = max(sar, high[i-1], high[i-2] si i>=2)),
// y si el precio cruza el sar (en Long: low[i] < sar; en Short: high[i] > sar) invierte dirección con SAR[i] = EP previo, AF = step y nuevo EP.
func ParabolicSARInto(dst, high, low []float64, step, maxStep float64) IndicatorResult {
	// TODO: implementar en T8
	return IndicatorResult{}
}
