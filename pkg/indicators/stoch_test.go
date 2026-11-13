package indicators

import (
	"testing"
)

func TestStochastic(t *testing.T) {
	high := []float64{10, 20, 30, 40, 50, 50}
	low := []float64{0, 10, 20, 30, 40, 50}
	close := []float64{5, 15, 25, 35, 45, 50}

	// Caso borde rango cero (High == Low en toda la ventana): debe devolver 50.0 en Stoch
	flat := []float64{100, 100, 100, 100}
	stFlat := Stochastic(flat, flat, flat, 2, 1, 2)
	if stFlat.K.Offset != 1 || stFlat.D.Offset != 2 {
		t.Fatalf("Offsets Stoch(2,1,2) esperados K=1 D=2, obtenidos K=%d D=%d", stFlat.K.Offset, stFlat.D.Offset)
	}
	if stFlat.K.Values[1] != 50.0 || stFlat.D.Values[2] != 50.0 {
		t.Fatalf("Stochastic en rango cero debe ser 50.0, obtenido K=%v D=%v", stFlat.K.Values[1], stFlat.D.Values[2])
	}

	// Reutilización de buffers con len=0 y cap=10
	bufK := make([]float64, 0, 10)
	bufD := make([]float64, 0, 10)
	stInto := StochasticInto(bufK, bufD, high, low, close, 3, 2, 2)
	if cap(stInto.K.Values) != 10 || cap(stInto.D.Values) != 10 {
		t.Fatal("StochasticInto debe reutilizar buffers prealocados")
	}
	if stInto.K.Offset != 3 || stInto.D.Offset != 4 {
		t.Fatalf("Offsets Stoch(3,2,2) esperados K=3 D=4, obtenidos K=%d D=%d", stInto.K.Offset, stInto.D.Offset)
	}

	// Vacíos
	if len(Stochastic(nil, nil, nil, 3, 2, 2).K.Values) != 0 {
		t.Fatal("Stochastic vacío debe retornar len 0")
	}

	// Paridad exacta cuando kSlow > 1 (detecta corrupción in-place de fast%K):
	// fast%K para Stoch(kPeriod=3) sobre:
	// i=2: H[0..2]=30 L=0  C=25 -> (25/30)*100 = 83.33333333333333
	// i=3: H[1..3]=40 L=10 C=20 -> (10/30)*100 = 33.33333333333333
	// i=4: H[2..4]=40 L=15 C=35 -> (20/25)*100 = 80.0
	// i=5: H[3..5]=45 L=20 C=30 -> (10/25)*100 = 40.0
	sh := []float64{10, 20, 30, 40, 38, 45}
	sl := []float64{0, 10, 15, 20, 15, 25}
	sc := []float64{5, 15, 25, 20, 35, 30}
	stSlow := Stochastic(sh, sl, sc, 3, 2, 2)
	// fast%K:
	// i=2: HH=30 LL=0 C=25 -> 83.33333333333333
	// i=3: HH=40 LL=10 C=20 -> 33.33333333333333
	// i=4: HH=40 LL=15 C=35 -> 80.0
	// i=5: HH=45 LL=15 C=30 -> (30-15)/(45-15)*100 = 50.0
	k3 := (250.0/3.0 + 100.0/3.0) / 2.0 // 58.333333333333336
	k4 := (100.0/3.0 + 80.0) / 2.0      // 56.666666666666664
	k5 := (80.0 + 50.0) / 2.0           // 65.0
	d4 := (k3 + k4) / 2.0               // 57.5
	d5 := (k4 + k5) / 2.0               // 60.833333333333336
	if !almostEqual(stSlow.K.Values[3], k3, 1e-9) ||
		!almostEqual(stSlow.K.Values[4], k4, 1e-9) ||
		!almostEqual(stSlow.K.Values[5], k5, 1e-9) ||
		!almostEqual(stSlow.D.Values[4], d4, 1e-9) ||
		!almostEqual(stSlow.D.Values[5], d5, 1e-9) {
		t.Fatalf("Stochastic(3,2,2) incorrecto: gotK=%v gotD=%v", stSlow.K.Values, stSlow.D.Values)
	}

	// Verificar 0 allocs en StochasticInto
	ak := make([]float64, len(sc))
	ad := make([]float64, len(sc))
	allocs := testing.AllocsPerRun(50, func() {
		_ = StochasticInto(ak, ad, sh, sl, sc, 3, 2, 2)
	})
	if allocs != 0 {
		t.Fatalf("StochasticInto debe tener 0 allocs/op, obtenido %v", allocs)
	}
}
