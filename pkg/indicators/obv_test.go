package indicators

import (
	"math"
	"testing"

	"sr-aurum/pkg/domain"
)

func TestOBV_AndOBVEMA_ExactTruncationAndAlloc(t *testing.T) {
	cls := []float64{100, 102, 102, 99, 105, 101}
	vol := []float64{10, 20, 15, 30, 50, 10}

	res := OBV(cls, vol)
	if res.Offset != 0 {
		t.Fatalf("offset esperado=0, obtenido=%d", res.Offset)
	}
	// Esperado: [10, 30, 30, 0, 50, 40]
	want := []float64{10, 30, 30, 0, 50, 40}
	for i, w := range want {
		if !almostEqual(res.Values[i], w, 1e-12) {
			t.Fatalf("OBV[%d] esperado %v, obtenido %v", i, w, res.Values[i])
		}
	}

	obvEma := OBVEMA(cls, vol, 3)
	emaRef := EMA(want, 3)
	if obvEma.Offset != 2 {
		t.Fatalf("OBVEMA offset esperado=2, obtenido=%d", obvEma.Offset)
	}
	for i := 2; i < len(cls); i++ {
		if !almostEqual(obvEma.Values[i], emaRef.Values[i], 1e-12) {
			t.Fatalf("OBVEMA[%d] esperado %v, obtenido %v", i, emaRef.Values[i], obvEma.Values[i])
		}
	}

	// Invariante 1: invariancia por truncamiento
	trunc := OBV(cls[:4], vol[:4])
	for i := 0; i < 4; i++ {
		if trunc.Values[i] != res.Values[i] {
			t.Fatalf("look-ahead detectado en OBV índice %d", i)
		}
	}
	truncEma := OBVEMA(cls[:4], vol[:4], 3)
	for i := 0; i < 4; i++ {
		if !(math.IsNaN(truncEma.Values[i]) && math.IsNaN(obvEma.Values[i])) && truncEma.Values[i] != obvEma.Values[i] {
			t.Fatalf("look-ahead detectado en OBVEMA índice %d", i)
		}
	}

	// Invariante 2: 0 allocs/op
	dst := make([]float64, len(cls))
	scr := make([]float64, len(cls))
	if allocs := testing.AllocsPerRun(50, func() { _ = OBVInto(dst, cls, vol) }); allocs != 0 {
		t.Fatalf("OBVInto generó %v allocs/op, esperado 0", allocs)
	}
	if allocs := testing.AllocsPerRun(50, func() { _ = OBVEMAInto(dst, scr, cls, vol, 3) }); allocs != 0 {
		t.Fatalf("OBVEMAInto generó %v allocs/op, esperado 0", allocs)
	}

	// Integración con FeatureStore
	fs := NewFeatureStore()
	candles := make([]domain.Candle, len(cls))
	for i := range candles {
		candles[i] = domain.Candle{
			Timestamp: domain.Timestamp(int64(i) * 3600 * 1000),
			Open:      domain.NewPrice(cls[i]),
			High:      domain.NewPrice(cls[i]),
			Low:       domain.NewPrice(cls[i]),
			Close:     domain.NewPrice(cls[i]),
			Volume:    domain.NewQty(vol[i]),
		}
	}
	fs.SetCandles(domain.TF1h, candles)
	fs.ComputeBatch([]FeatureSpec{
		{Name: "obv", Timeframe: domain.TF1h, Kind: KindOBV},
		{Name: "obv_ema", Timeframe: domain.TF1h, Kind: KindOBVEMA, Period: 3},
	})
	if r, ok := fs.Get("obv"); !ok || !almostEqual(r.Values[5], 40.0, 1e-12) {
		t.Fatal("FeatureStore no calculó OBV correctamente")
	}
	if r, ok := fs.Get("obv_ema"); !ok || !r.IsValidAt(5) {
		t.Fatal("FeatureStore no calculó OBV_EMA correctamente")
	}
}
