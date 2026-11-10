package indicators

import (
	"math"
	"testing"
)

func almostEqual(a, b, tol float64) bool {
	if math.IsNaN(a) && math.IsNaN(b) {
		return true
	}
	return math.Abs(a-b) <= tol
}

func TestSMAAndWMA(t *testing.T) {
	src := []float64{10, 20, 30, 40, 50, 60}

	// 1. Paridad matemática SMA(3): Offset = 2
	smaRes := SMA(src, 3)
	if smaRes.Offset != 2 || len(smaRes.Values) != len(src) {
		t.Fatalf("SMA(3) esperado Offset=2 len=6, obtenido Offset=%d len=%d", smaRes.Offset, len(smaRes.Values))
	}
	wantSMA := []float64{math.NaN(), math.NaN(), 20.0, 30.0, 40.0, 50.0}
	for i := range wantSMA {
		if !almostEqual(smaRes.Values[i], wantSMA[i], 1e-9) {
			t.Fatalf("SMA[%d] esperado %v, obtenido %v", i, wantSMA[i], smaRes.Values[i])
		}
	}

	// 2. Paridad matemática WMA(3): pesos (1, 2, 3) / 6. Offset = 2
	// i=2: (10*1 + 20*2 + 30*3)/6 = 140/6 = 23.333333333333332
	// i=3: (20*1 + 30*2 + 40*3)/6 = 200/6 = 33.333333333333336
	wmaRes := WMA(src, 3)
	if wmaRes.Offset != 2 || len(wmaRes.Values) != len(src) {
		t.Fatalf("WMA(3) esperado Offset=2 len=6, obtenido Offset=%d len=%d", wmaRes.Offset, len(wmaRes.Values))
	}
	wantWMA := []float64{math.NaN(), math.NaN(), 140.0 / 6.0, 200.0 / 6.0, 260.0 / 6.0, 320.0 / 6.0}
	for i := range wantWMA {
		if !almostEqual(wmaRes.Values[i], wantWMA[i], 1e-9) {
			t.Fatalf("WMA[%d] esperado %v, obtenido %v", i, wantWMA[i], wmaRes.Values[i])
		}
	}

	// 3. Casos borde: buffer reutilizable con len=0 y cap>=N, serie vacía, 1 elemento, len < period, period=1
	reuseBuf := make([]float64, 0, 16)
	resInto := SMAInto(reuseBuf, src, 3)
	if cap(resInto.Values) != 16 || len(resInto.Values) != 6 {
		t.Fatalf("SMAInto no reutilizó el buffer prealocado: cap=%d len=%d", cap(resInto.Values), len(resInto.Values))
	}

	wmaInto := WMAInto(reuseBuf[:0], src, 3)
	if cap(wmaInto.Values) != 16 || len(wmaInto.Values) != 6 {
		t.Fatalf("WMAInto no reutilizó el buffer prealocado: cap=%d len=%d", cap(wmaInto.Values), len(wmaInto.Values))
	}

	// Serie más corta que el período (len=2, period=5)
	shortRes := SMA([]float64{10, 20}, 5)
	if len(shortRes.Values) != 2 || !math.IsNaN(shortRes.Values[0]) || !math.IsNaN(shortRes.Values[1]) {
		t.Fatal("Serie con len < period debe devolver todos NaN sin pánico")
	}

	// Serie vacía y período inválido
	if len(SMA(nil, 3).Values) != 0 || len(WMA(nil, 3).Values) != 0 {
		t.Fatal("Serie vacía debe devolver slice de longitud 0")
	}
	if len(SMA(src, 0).Values) != 0 || len(WMA(src, 0).Values) != 0 {
		t.Fatal("Período <= 0 debe devolver slice de longitud 0")
	}

	// Período = 1 (Offset = 0, copia exacta)
	p1 := SMA([]float64{42.5}, 1)
	if p1.Offset != 0 || len(p1.Values) != 1 || p1.Values[0] != 42.5 {
		t.Fatalf("SMA(1) sobre 1 elemento falló: %+v", p1)
	}
}
