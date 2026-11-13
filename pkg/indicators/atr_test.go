package indicators

import (
	"math"
	"testing"
)

func TestATR(t *testing.T) {
	// ATR(3): Offset = 3 (promedio de TR[1..3])
	high := []float64{10, 15, 20, 18, 25}
	low := []float64{8, 11, 14, 12, 19}
	close := []float64{9, 14, 17, 15, 24}
	atr := ATR(high, low, close, 3)
	if atr.Offset != 3 || len(atr.Values) != 5 {
		t.Fatalf("ATR(3) esperado Offset=3 len=5, obtenido Offset=%d len=%d", atr.Offset, len(atr.Values))
	}
	if !math.IsNaN(atr.Values[2]) || !almostEqual(atr.Values[3], 6.0, 1e-9) || !almostEqual(atr.Values[4], 22.0/3.0, 1e-9) {
		t.Fatalf("Valores ATR incorrectos: %v", atr.Values)
	}

	// Casos borde: reutilización de buffer con len=0 y cap=8, vacíos
	buf := make([]float64, 0, 8)
	atrInto := ATRInto(buf, high, low, close, 3)
	if cap(atrInto.Values) != 8 || len(atrInto.Values) != 5 {
		t.Fatal("ATRInto debe reutilizar capacidad")
	}
	if len(ATR(nil, nil, nil, 3).Values) != 0 {
		t.Fatal("Entradas vacías deben retornar slices de longitud 0")
	}
	if len(ATR(high, low, close, 0).Values) != 0 {
		t.Fatal("Período <= 0 debe retornar slice de longitud 0")
	}

	// Verificar 0 allocs en ATRInto con buffer prealocado
	ab := make([]float64, len(close))
	allocs := testing.AllocsPerRun(50, func() {
		_ = ATRInto(ab, high, low, close, 3)
	})
	if allocs != 0 {
		t.Fatalf("ATRInto debe tener 0 allocs/op, obtenido %v", allocs)
	}
}
