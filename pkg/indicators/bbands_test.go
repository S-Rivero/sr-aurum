package indicators

import (
	"math"
	"testing"
)

func TestBollingerBands(t *testing.T) {
	// BollingerBands(period=3, mult=2.0) sobre [10, 20, 30, 30]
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

	if len(BollingerBands(nil, 3, 2.0).Middle.Values) != 0 {
		t.Fatal("Entradas vacías deben retornar slices de longitud 0")
	}
	if len(BollingerBands([]float64{10, 20, 30}, 0, 2.0).Middle.Values) != 0 {
		t.Fatal("Período <= 0 debe retornar slice de longitud 0")
	}

	// Serie más corta que period
	short := BollingerBands([]float64{10, 20}, 5, 2.0)
	if len(short.Middle.Values) != 2 || !math.IsNaN(short.Middle.Values[1]) {
		t.Fatalf("Bollinger con len < period debe retornar NaNs: %+v", short)
	}

	// Serie constante en precios altos (evitar NaN por varianza negativa)
	constant := make([]float64, 1500)
	for i := range constant {
		constant[i] = 98765.4321
	}
	bbConst := BollingerBands(constant, 20, 2.0)
	for i := 19; i < len(constant); i++ {
		if math.IsNaN(bbConst.Upper.Values[i]) || !almostEqual(bbConst.Upper.Values[i], bbConst.Middle.Values[i], 1e-9) {
			t.Fatalf("Serie constante produjo NaN o sigma != 0 en i=%d: U=%v M=%v",
				i, bbConst.Upper.Values[i], bbConst.Middle.Values[i])
		}
	}
}

func TestBBandsParityLargeBTCScale(t *testing.T) {
	src := makeBenchSeries(5000)
	const stdMult = 2.0
	for _, period := range []int{20, 200} {
		got := BollingerBands(src, period, stdMult)
		for i := period - 1; i < len(src); i++ {
			sum := 0.0
			for j := 0; j < period; j++ {
				sum += src[i-period+1+j]
			}
			mean := sum / float64(period)
			sumSq := 0.0
			for j := 0; j < period; j++ {
				d := src[i-period+1+j] - mean
				sumSq += d * d
			}
			sigma := math.Sqrt(sumSq / float64(period))
			wantU := mean + stdMult*sigma
			wantL := mean - stdMult*sigma
			if !almostEqual(got.Middle.Values[i], mean, 1e-9) ||
				!almostEqual(got.Upper.Values[i], wantU, 1e-9) ||
				!almostEqual(got.Lower.Values[i], wantL, 1e-9) {
				t.Fatalf("BBands(%d) paridad BTC falló en i=%d: got=(%v,%v,%v) want=(%v,%v,%v)",
					period, i, got.Upper.Values[i], got.Middle.Values[i], got.Lower.Values[i], wantU, mean, wantL)
			}
		}
	}
}

func BenchmarkBBandsInto_Live1000_P20(b *testing.B) {
	benchmarkBBandsInto(b, 1000, 20)
}

func BenchmarkBBandsInto_Live1000_P200(b *testing.B) {
	benchmarkBBandsInto(b, 1000, 200)
}

func BenchmarkBBandsInto_5Y1H_P20(b *testing.B) {
	benchmarkBBandsInto(b, 43800, 20)
}

func BenchmarkBBandsInto_5Y1H_P200(b *testing.B) {
	benchmarkBBandsInto(b, 43800, 200)
}

func benchmarkBBandsInto(b *testing.B, n, period int) {
	src := makeBenchSeries(n)
	u := make([]float64, n)
	m := make([]float64, n)
	l := make([]float64, n)
	b.ReportAllocs()
	b.ResetTimer()
	for i := 0; i < b.N; i++ {
		_ = BollingerBandsInto(u, m, l, src, period, 2.0)
	}
}
