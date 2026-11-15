package indicators

import (
	"math"
	"testing"
)

func TestMACD(t *testing.T) {
	// MACD(fast=2, slow=3, signal=2) sobre [10, 20, 30, 40, 50, 60]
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

	emptyMACD := MACD(nil, 2, 3, 2)
	if len(emptyMACD.Line.Values) != 0 || len(emptyMACD.Signal.Values) != 0 || len(emptyMACD.Hist.Values) != 0 {
		t.Fatal("MACD sobre slice vacío debe devolver slices vacíos")
	}
	if len(MACD(macdSrc, 0, 3, 2).Line.Values) != 0 {
		t.Fatal("Período fast <= 0 debe devolver slice vacío")
	}

	// Verificar paridad exacta contra EMA() separada y 0 allocs en MACDInto
	srcLong := []float64{10, 12, 11, 14, 15, 13, 16, 18, 17, 20, 22, 21}
	got := MACD(srcLong, 3, 6, 3)
	eFast := EMA(srcLong, 3)
	eSlow := EMA(srcLong, 6)
	for i := 5; i < len(srcLong); i++ {
		if !almostEqual(got.Line.Values[i], eFast.Values[i]-eSlow.Values[i], 1e-9) {
			t.Fatalf("MACD Line[%d] != EMA(3)-EMA(6)", i)
		}
	}

	bl := make([]float64, len(srcLong))
	bs := make([]float64, len(srcLong))
	bh := make([]float64, len(srcLong))
	allocs := testing.AllocsPerRun(50, func() {
		_ = MACDInto(bl, bs, bh, srcLong, 3, 6, 3)
	})
	if allocs != 0 {
		t.Fatalf("MACDInto debe tener 0 allocs/op, obtenido %v", allocs)
	}
}
