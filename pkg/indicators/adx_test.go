package indicators

import (
	"math"
	"testing"
)

func TestADX(t *testing.T) {
	// Tendencia alcista constante con period = 3:
	// Offset +DI / -DI = 3; Offset ADX = 2*3 - 1 = 5
	high := []float64{10, 12, 14, 16, 18, 20, 22, 24}
	low := []float64{8, 10, 12, 14, 16, 18, 20, 22}
	close := []float64{9, 11, 13, 15, 17, 19, 21, 23}

	res := ADX(high, low, close, 3)
	if res.PlusDI.Offset != 3 || res.MinusDI.Offset != 3 || res.ADX.Offset != 5 {
		t.Fatalf("Offsets ADX(3) esperados PlusDI=3 MinusDI=3 ADX=5, obtenidos %d, %d, %d",
			res.PlusDI.Offset, res.MinusDI.Offset, res.ADX.Offset)
	}
	if !math.IsNaN(res.PlusDI.Values[2]) || math.IsNaN(res.PlusDI.Values[3]) {
		t.Fatal("Alineación NaN en PlusDI incorrecta")
	}
	if !math.IsNaN(res.ADX.Values[4]) || math.IsNaN(res.ADX.Values[5]) {
		t.Fatal("Alineación NaN en ADX incorrecta")
	}
	// En suba pura (+DM = 2, -DM = 0 en cada barra), MinusDI = 0 y DX = 100 -> ADX = 100
	if !almostEqual(res.MinusDI.Values[3], 0.0, 1e-9) || !almostEqual(res.ADX.Values[5], 100.0, 1e-6) {
		t.Fatalf("En tendencia alcista pura MinusDI debe ser 0 y ADX 100, obtenido MinusDI=%v ADX=%v",
			res.MinusDI.Values[3], res.ADX.Values[5])
	}

	// Caso borde: mercado plano (TR=0, DM=0 -> sin división por cero, DI=0, ADX=0)
	flat := []float64{50, 50, 50, 50, 50, 50, 50}
	flatRes := ADX(flat, flat, flat, 3)
	if flatRes.PlusDI.Values[3] != 0.0 || flatRes.ADX.Values[5] != 0.0 {
		t.Fatalf("ADX en serie plana debe dar 0 sin NaN en >= Offset, obtenido %+v", flatRes)
	}

	// Reutilización de buffers y vacíos
	b1, b2, b3 := make([]float64, 0, 12), make([]float64, 0, 12), make([]float64, 0, 12)
	into := ADXInto(b1, b2, b3, high, low, close, 3)
	if cap(into.ADX.Values) != 12 || len(into.ADX.Values) != len(high) {
		t.Fatal("ADXInto debe reutilizar capacidad")
	}
	if len(ADX(nil, nil, nil, 3).ADX.Values) != 0 {
		t.Fatal("ADX sobre vacío debe retornar longitud 0")
	}
}
