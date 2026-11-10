package indicators

// ADX calcula el sistema direccional de Wilder (+DI, -DI y ADX) de período period.
func ADX(high, low, close []float64, period int) ADXResult {
	return ADXInto(nil, nil, nil, high, low, close, period)
}

// ADXInto calcula +DI, -DI y ADX reutilizando dstPlusDI, dstMinusDI y dstADX.
// +DI y -DI tienen Offset = period (suma inicial de TR, +DM, -DM en i = 1..period; luego suavizado Wilder prev - prev/N + curr).
// DX[i] = 100 * abs(PlusDI[i] - MinusDI[i]) / (PlusDI[i] + MinusDI[i]) (si suma == 0, DX = 0).
// ADX tiene Offset = 2*period - 1: semilla en i = 2*period - 1 igual al promedio simple de DX[period .. 2*period-1],
// y para i >= 2*period recursión Wilder: ADX[i] = (ADX[i-1]*float64(period-1) + DX[i]) / float64(period).
func ADXInto(dstPlusDI, dstMinusDI, dstADX, high, low, close []float64, period int) ADXResult {
	// TODO: implementar en T7
	return ADXResult{}
}
