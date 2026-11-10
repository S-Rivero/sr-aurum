package indicators

import (
	"math"
	"testing"
)

func TestEMA(t *testing.T) {
	// Serie de prueba: [10, 20, 30, 40, 50] con period = 3 (alpha = 2/(3+1) = 0.5)
	// Semilla en idx=2: SMA(10, 20, 30) = 20.0
	// idx=3: (40 - 20.0)*0.5 + 20.0 = 30.0
	// idx=4: (50 - 30.0)*0.5 + 30.0 = 40.0
	src := []float64{10, 20, 30, 40, 50}
	res := EMA(src, 3)

	if res.Offset != 2 || len(res.Values) != 5 {
		t.Fatalf("EMA(3) esperado Offset=2 len=5, obtenido Offset=%d len=%d", res.Offset, len(res.Values))
	}
	want := []float64{math.NaN(), math.NaN(), 20.0, 30.0, 40.0}
	for i := range want {
		if !almostEqual(res.Values[i], want[i], 1e-9) {
			t.Fatalf("EMA[%d] esperado %v, obtenido %v", i, want[i], res.Values[i])
		}
	}

	// Reutilización de buffer con len=0 y cap=12
	buf := make([]float64, 0, 12)
	resInto := EMAInto(buf, src, 3)
	if cap(resInto.Values) != 12 || len(resInto.Values) != 5 {
		t.Fatalf("EMAInto no reutilizó cap=12: cap=%d len=%d", cap(resInto.Values), len(resInto.Values))
	}

	// Casos borde: len < period, len == 0, period <= 0, period == 1
	short := EMA([]float64{10, 20}, 4)
	if len(short.Values) != 2 || !math.IsNaN(short.Values[0]) || !math.IsNaN(short.Values[1]) {
		t.Fatal("EMA con len < period debe retornar NaNs")
	}
	if len(EMA(nil, 3).Values) != 0 || len(EMA(src, 0).Values) != 0 {
		t.Fatal("EMA con entrada vacía o period <= 0 debe retornar vacío")
	}
	p1 := EMA([]float64{15.5, 25.5}, 1)
	if p1.Offset != 0 || p1.Values[0] != 15.5 || p1.Values[1] != 25.5 {
		t.Fatalf("EMA(1) debe copiar la serie original: %+v", p1)
	}
}
