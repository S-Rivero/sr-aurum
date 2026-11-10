package indicators

import (
	"math"
	"testing"
)

func TestATRAndBollinger(t *testing.T) {
	// 1. ATR(3): Offset = 3 (promedio de TR[1..3])
	high := []float64{10, 15, 20, 18, 25}
	low := []float64{8, 11, 14, 12, 19}
	close := []float64{9, 14, 17, 15, 24}
	// i=1: H=15, L=11, prevC=9 -> max(4, |15-9|=6, |11-9|=2) = 6
	// i=2: H=20, L=14, prevC=14 -> max(6, 6, 0) = 6
	// i=3: H=18, L=12, prevC=17 -> max(6, 1, 5) = 6 -> ATR[3] = (6+6+6)/3 = 6.0
	// i=4: H=25, L=19, prevC=15 -> max(6, |25-15|=10, |19-15|=4) = 10 -> ATR[4] = (6*2 + 10)/3 = 22/3
	atr := ATR(high, low, close, 3)
	if atr.Offset != 3 || len(atr.Values) != 5 {
		t.Fatalf("ATR(3) esperado Offset=3 len=5, obtenido Offset=%d len=%d", atr.Offset, len(atr.Values))
	}
	if !math.IsNaN(atr.Values[2]) || !almostEqual(atr.Values[3], 6.0, 1e-9) || !almostEqual(atr.Values[4], 22.0/3.0, 1e-9) {
		t.Fatalf("Valores ATR incorrectos: %v", atr.Values)
	}

	// 2. BollingerBands(period=3, mult=2.0) sobre [10, 20, 30, 30]
	// i=2: ventana [10, 20, 30] -> media = 20.0, var poblacional = ((100 + 0 + 100)/3) = 200/3, sigma = sqrt(200/3)
	bb := BollingerBands([]float64{10, 20, 30, 30}, 3, 2.0)
	if bb.Middle.Offset != 2 || bb.Upper.Offset != 2 || bb.Lower.Offset != 2 {
		t.Fatalf("Bollinger Offsets esperados 2, obtenidos %+v", bb)
	}
	sigma := math.Sqrt(200.0 / 3.0)
	if !almostEqual(bb.Middle.Values[2], 20.0, 1e-9) ||
		!almostEqual(bb.Upper.Values[2], 20.0+2.0*sigma, 1e-9) ||
		!almostEqual(bb.Lower.Values[2], 20.0-2.0*sigma, 1e-9) {
		t.Fatalf("Bollinger[2] erróneo: U=%v M=%v L=%v", bb.Upper.Values[2], bb.Middle.Values[2], bb.Lower.Values[2])
	}

	// Casos borde: reutilización de buffer con len=0 y cap=8, vacíos
	buf := make([]float64, 0, 8)
	atrInto := ATRInto(buf, high, low, close, 3)
	if cap(atrInto.Values) != 8 || len(atrInto.Values) != 5 {
		t.Fatal("ATRInto debe reutilizar capacidad")
	}
	if len(ATR(nil, nil, nil, 3).Values) != 0 || len(BollingerBands(nil, 3, 2.0).Middle.Values) != 0 {
		t.Fatal("Entradas vacías deben retornar slices de longitud 0")
	}
}
