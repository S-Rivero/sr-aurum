package indicators

import (
	"math"
	"testing"

	"sr-aurum/pkg/domain"
)

func TestROC_ExactTruncationAndAlloc(t *testing.T) {
	cls := []float64{100, 110, 120, 100, 150, 75}
	period := 2

	res := ROC(cls, period)
	if res.Offset != period {
		t.Fatalf("offset esperado=%d, obtenido=%d", period, res.Offset)
	}
	if !math.IsNaN(res.Values[0]) || !math.IsNaN(res.Values[1]) {
		t.Fatal("tramo de warmup debe ser NaN")
	}
	// i=2: (120-100)/100*100 = +20%
	if !almostEqual(res.Values[2], 20.0, 1e-12) {
		t.Fatalf("i=2 esperado 20.0, obtenido %v", res.Values[2])
	}
	// i=4: (150-120)/120*100 = +25%
	if !almostEqual(res.Values[4], 25.0, 1e-12) {
		t.Fatalf("i=4 esperado 25.0, obtenido %v", res.Values[4])
	}
	// i=5: (75-100)/100*100 = -25%
	if !almostEqual(res.Values[5], -25.0, 1e-12) {
		t.Fatalf("i=5 esperado -25.0, obtenido %v", res.Values[5])
	}

	// Invariante 1: invariancia por truncamiento
	trunc := ROC(cls[:4], period)
	for i := 0; i < 4; i++ {
		if !(math.IsNaN(trunc.Values[i]) && math.IsNaN(res.Values[i])) && trunc.Values[i] != res.Values[i] {
			t.Fatalf("look-ahead detectado en ROC índice %d", i)
		}
	}

	// Invariante 2: 0 allocs/op
	dst := make([]float64, len(cls))
	allocs := testing.AllocsPerRun(50, func() {
		_ = ROCInto(dst, cls, period)
	})
	if allocs != 0 {
		t.Fatalf("ROCInto generó %v allocs/op, esperado 0", allocs)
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
			Volume:    domain.NewQty(100),
		}
	}
	fs.SetCandles(domain.TF1h, candles)
	fs.ComputeBatch([]FeatureSpec{
		{Name: "roc", Timeframe: domain.TF1h, Kind: KindROC, Period: period},
	})
	if r, ok := fs.Get("roc"); !ok || !almostEqual(r.Values[5], -25.0, 1e-12) {
		t.Fatal("FeatureStore no calculó ROC correctamente")
	}
}
