package indicators

import (
	"math"
	"testing"
)

func TestParabolicSAR(t *testing.T) {
	// Serie que sube y luego revierte a la baja
	high := []float64{100, 105, 110, 115, 112, 100}
	low := []float64{95, 100, 105, 110, 90, 85}

	res := ParabolicSAR(high, low, 0.02, 0.20)
	if res.Offset != 1 || len(res.Values) != len(high) {
		t.Fatalf("ParabolicSAR esperado Offset=1 len=%d, obtenido Offset=%d len=%d", len(high), res.Offset, len(res.Values))
	}
	if !math.IsNaN(res.Values[0]) {
		t.Fatal("SAR[0] debe ser NaN")
	}
	// i=1: isLong=true (105-100=5 >= 95-100=-5) -> SAR[1] = low[0] = 95.0, EP = 105, AF = 0.02
	if !almostEqual(res.Values[1], 95.0, 1e-9) {
		t.Fatalf("SAR[1] esperado 95.0, obtenido %v", res.Values[1])
	}
	// i=2: sar = 95 + 0.02*(105-95) = 95.2 (<= min(low[1]=100, low[0]=95) -> clamped a 95.0! Porque low[0]=95 < 95.2)
	if res.Values[2] > low[0] || res.Values[2] > low[1] {
		t.Fatalf("SAR[2]=%v violó el clamping contra low[0]=%v, low[1]=%v", res.Values[2], low[0], low[1])
	}
	// En i=4, low[4]=90 perfora el SAR alcista -> invierte a Short poniendo SAR[4] = EP previo (115.0)
	if !almostEqual(res.Values[4], 115.0, 1e-9) {
		t.Fatalf("En reversión bajista SAR[4] debe ser el EP previo (115.0), obtenido %v", res.Values[4])
	}

	// Reutilización de buffer y casos borde (len=0, len=1)
	buf := make([]float64, 0, 10)
	into := ParabolicSARInto(buf, high, low, 0.02, 0.20)
	if cap(into.Values) != 10 || len(into.Values) != len(high) {
		t.Fatal("ParabolicSARInto debe reutilizar el buffer")
	}
	if len(ParabolicSAR(nil, nil, 0.02, 0.20).Values) != 0 {
		t.Fatal("ParabolicSAR vacío debe retornar len 0")
	}
	one := ParabolicSAR([]float64{100}, []float64{90}, 0.02, 0.20)
	if len(one.Values) != 1 || !math.IsNaN(one.Values[0]) {
		t.Fatal("ParabolicSAR de 1 elemento debe retornar [NaN]")
	}
}
