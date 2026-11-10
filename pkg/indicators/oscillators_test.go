package indicators

import (
	"math"
	"testing"
)

func TestRSIAndMACD(t *testing.T) {
	// 1. RSI(3) con precios conocidos: [10, 13, 16, 13, 19]
	// Cambios en i=1..3: +3, +3, -3 -> sumGain=6 (avgGain=2.0), sumLoss=3 (avgLoss=1.0)
	// i=3 (Offset=3): RS = 2.0/1.0 = 2.0 -> RSI = 100 - 100/(1+2) = 66.6666666667
	// i=4: cambio = +6 -> avgGain = (2.0*2 + 6)/3 = 10/3, avgLoss = (1.0*2 + 0)/3 = 2/3 -> RS = 5 -> RSI = 100 - 100/6 = 83.3333333333
	src := []float64{10, 13, 16, 13, 19}
	rsi := RSI(src, 3)
	if rsi.Offset != 3 || len(rsi.Values) != 5 {
		t.Fatalf("RSI(3) esperado Offset=3 len=5, obtenido Offset=%d len=%d", rsi.Offset, len(rsi.Values))
	}
	for i := 0; i < 3; i++ {
		if !math.IsNaN(rsi.Values[i]) {
			t.Fatalf("RSI[%d] debe ser NaN", i)
		}
	}
	if !almostEqual(rsi.Values[3], 200.0/3.0, 1e-6) {
		t.Fatalf("RSI[3] esperado 66.666667, obtenido %v", rsi.Values[3])
	}
	if !almostEqual(rsi.Values[4], 500.0/6.0, 1e-6) {
		t.Fatalf("RSI[4] esperado 83.333333, obtenido %v", rsi.Values[4])
	}

	// Caso borde RSI: serie plana (avgGain == 0 && avgLoss == 0 -> 0.0) y suba pura (avgLoss == 0 -> 100.0)
	flatRSI := RSI([]float64{50, 50, 50, 50}, 3)
	if flatRSI.Values[3] != 0.0 {
		t.Fatalf("RSI plano esperado 0.0, obtenido %v", flatRSI.Values[3])
	}
	upRSI := RSI([]float64{10, 20, 30, 40}, 3)
	if upRSI.Values[3] != 100.0 {
		t.Fatalf("RSI alcista puro esperado 100.0, obtenido %v", upRSI.Values[3])
	}

	// Reutilización de buffer en RSIInto (len=0, cap=10)
	buf := make([]float64, 0, 10)
	rsiInto := RSIInto(buf, src, 3)
	if cap(rsiInto.Values) != 10 || len(rsiInto.Values) != 5 {
		t.Fatalf("RSIInto no reutilizó buffer: cap=%d len=%d", cap(rsiInto.Values), len(rsiInto.Values))
	}

	// 2. MACD(fast=2, slow=3, signal=2) sobre [10, 20, 30, 40, 50, 60]
	// En serie lineal con paso constante, EMA(2) y EMA(3) tienen diferencia constante:
	// Offset Line = slow - 1 = 2; Offset Signal/Hist = slow + signal - 2 = 3
	macdSrc := []float64{10, 20, 30, 40, 50, 60}
	m := MACD(macdSrc, 2, 3, 2)
	if m.Line.Offset != 2 || m.Signal.Offset != 3 || m.Hist.Offset != 3 {
		t.Fatalf("Offsets MACD incorrectos: Line=%d Signal=%d Hist=%d", m.Line.Offset, m.Signal.Offset, m.Hist.Offset)
	}
	if !math.IsNaN(m.Line.Values[1]) || math.IsNaN(m.Line.Values[2]) {
		t.Fatal("Alineación de NaN en MACD.Line incorrecta")
	}
	if !math.IsNaN(m.Signal.Values[2]) || math.IsNaN(m.Signal.Values[3]) {
		t.Fatal("Alineación de NaN en MACD.Signal incorrecta")
	}
	for i := 3; i < len(macdSrc); i++ {
		if !almostEqual(m.Hist.Values[i], m.Line.Values[i]-m.Signal.Values[i], 1e-9) {
			t.Fatalf("MACD Hist[%d] != Line - Signal", i)
		}
	}

	// Casos borde de longitud insuficiente y vacíos
	if len(RSI(nil, 3).Values) != 0 || len(RSI([]float64{10, 20, 30}, 3).Values) != 3 {
		t.Fatal("Error en manejo de bordes de longitud en RSI")
	}
	if !math.IsNaN(RSI([]float64{10, 20, 30}, 3).Values[2]) {
		t.Fatal("RSI(3) con solo 3 precios (2 cambios) debe tener todos NaN")
	}
	emptyMACD := MACD(nil, 2, 3, 2)
	if len(emptyMACD.Line.Values) != 0 || len(emptyMACD.Signal.Values) != 0 || len(emptyMACD.Hist.Values) != 0 {
		t.Fatal("MACD sobre slice vacío debe devolver slices vacíos")
	}
}
