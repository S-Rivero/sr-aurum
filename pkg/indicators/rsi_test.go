package indicators

import (
	"math"
	"testing"
)

func TestRSI(t *testing.T) {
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

	// Casos borde de longitud insuficiente y vacíos
	if len(RSI(nil, 3).Values) != 0 || len(RSI([]float64{10, 20, 30}, 3).Values) != 3 {
		t.Fatal("Error en manejo de bordes de longitud en RSI")
	}
	if !math.IsNaN(RSI([]float64{10, 20, 30}, 3).Values[2]) {
		t.Fatal("RSI(3) con solo 3 precios (2 cambios) debe tener todos NaN")
	}
	if len(RSI(src, 0).Values) != 0 {
		t.Fatal("Período <= 0 debe devolver slice de longitud 0")
	}
}
