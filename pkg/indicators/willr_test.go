package indicators

import (
	"math"
	"testing"
)

func TestWilliamsR(t *testing.T) {
	high := []float64{10, 20, 30, 40, 50, 50}
	low := []float64{0, 10, 20, 30, 40, 50}
	close := []float64{5, 15, 25, 35, 45, 50}

	// 1. WilliamsR(3): Offset = 2
	// i=2: HH=30, LL=0, C=25 -> -100*(30-25)/30 = -16.6666666667
	w := WilliamsR(high, low, close, 3)
	if w.Offset != 2 || len(w.Values) != 6 {
		t.Fatalf("WilliamsR(3) esperado Offset=2 len=6, obtenido Offset=%d len=%d", w.Offset, len(w.Values))
	}
	if !math.IsNaN(w.Values[0]) || !math.IsNaN(w.Values[1]) {
		t.Fatal("WilliamsR antes de Offset debe ser NaN")
	}
	if !almostEqual(w.Values[2], -100.0*5.0/30.0, 1e-6) {
		t.Fatalf("WilliamsR[2] esperado -16.666667, obtenido %v", w.Values[2])
	}

	// Caso borde rango cero (High == Low en toda la ventana): debe devolver -50.0
	flat := []float64{100, 100, 100, 100}
	wFlat := WilliamsR(flat, flat, flat, 2)
	if wFlat.Values[1] != -50.0 {
		t.Fatalf("WilliamsR en rango cero debe ser -50.0, obtenido %v", wFlat.Values[1])
	}

	// Reutilización de buffer
	buf := make([]float64, 0, 10)
	wInto := WilliamsRInto(buf, high, low, close, 3)
	if cap(wInto.Values) != 10 || len(wInto.Values) != 6 {
		t.Fatal("WilliamsRInto debe reutilizar buffer prealocado")
	}

	// Vacíos
	if len(WilliamsR(nil, nil, nil, 3).Values) != 0 {
		t.Fatal("WilliamsR vacío debe retornar len 0")
	}
}
