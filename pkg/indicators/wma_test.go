package indicators

import (
	"math"
	"testing"
)

func TestWMA(t *testing.T) {
	src := []float64{10, 20, 30, 40, 50, 60}

	// 1. Paridad matemática WMA(3): pesos (1, 2, 3) / 6. Offset = 2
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

	// 2. Casos borde: buffer reutilizable con len=0 y cap>=N
	reuseBuf := make([]float64, 0, 16)
	wmaInto := WMAInto(reuseBuf, src, 3)
	if cap(wmaInto.Values) != 16 || len(wmaInto.Values) != 6 {
		t.Fatalf("WMAInto no reutilizó el buffer prealocado: cap=%d len=%d", cap(wmaInto.Values), len(wmaInto.Values))
	}

	// Serie vacía y período inválido
	if len(WMA(nil, 3).Values) != 0 {
		t.Fatal("Serie vacía debe devolver slice de longitud 0")
	}
	if len(WMA(src, 0).Values) != 0 {
		t.Fatal("Período <= 0 debe devolver slice de longitud 0")
	}

	// Período = 1 (Offset = 0, copia exacta)
	p1 := WMA([]float64{42.5}, 1)
	if p1.Offset != 0 || len(p1.Values) != 1 || p1.Values[0] != 42.5 {
		t.Fatalf("WMA(1) sobre 1 elemento falló: %+v", p1)
	}

	// Serie más corta que period
	short := WMA([]float64{10, 20}, 5)
	if len(short.Values) != 2 || !math.IsNaN(short.Values[0]) || !math.IsNaN(short.Values[1]) {
		t.Fatalf("WMA con len < period debe retornar NaNs: %+v", short)
	}
}

func TestWMAParityLargeBTCScale(t *testing.T) {
	src := makeBenchSeries(5000)
	for _, period := range []int{20, 200} {
		got := WMA(src, period)
		weightSum := float64(period*(period+1)) / 2.0
		for i := period - 1; i < len(src); i++ {
			sum := 0.0
			for j := 0; j < period; j++ {
				sum += src[i-period+1+j] * float64(j+1)
			}
			want := sum / weightSum
			if !almostEqual(got.Values[i], want, 1e-9) {
				t.Fatalf("WMA(%d) paridad BTC falló en i=%d: got=%v want=%v diff=%g",
					period, i, got.Values[i], want, math.Abs(got.Values[i]-want))
			}
		}
	}
}

func makeBenchSeries(n int) []float64 {
	src := make([]float64, n)
	price := 100000.0
	for i := range src {
		// Oscilación determinista realista alrededor de $100,000
		price += float64((i%17)-8) * 1.25
		src[i] = price
	}
	return src
}

func BenchmarkWMAInto_Live1000_P20(b *testing.B) {
	benchmarkWMAInto(b, 1000, 20)
}

func BenchmarkWMAInto_Live1000_P200(b *testing.B) {
	benchmarkWMAInto(b, 1000, 200)
}

func BenchmarkWMAInto_5Y1H_P20(b *testing.B) {
	benchmarkWMAInto(b, 43800, 20)
}

func BenchmarkWMAInto_5Y1H_P200(b *testing.B) {
	benchmarkWMAInto(b, 43800, 200)
}

func benchmarkWMAInto(b *testing.B, n, period int) {
	src := makeBenchSeries(n)
	dst := make([]float64, n)
	b.ReportAllocs()
	b.ResetTimer()
	for i := 0; i < b.N; i++ {
		_ = WMAInto(dst, src, period)
	}
}
