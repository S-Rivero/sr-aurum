package indicators

import (
	"math"
	"testing"

	"sr-aurum/pkg/domain"
)

func TestSupertrend_TrendFlipAndTruncation(t *testing.T) {
	high := []float64{101, 103, 105, 108, 112, 116, 120, 118, 110, 102, 95, 90, 92, 100, 112, 125}
	low := []float64{99, 101, 103, 105, 109, 113, 117, 112, 104, 96, 89, 85, 88, 95, 106, 118}
	cls := []float64{100, 102, 104, 107, 111, 115, 119, 114, 105, 97, 90, 86, 91, 99, 111, 124}
	period := 3
	mult := 2.0

	res := Supertrend(high, low, cls, period, mult)
	if res.Line.Offset != period || res.Direction.Offset != period {
		t.Fatalf("offset esperado=%d", period)
	}
	if res.Direction.Values[6] != 1.0 {
		t.Fatalf("esperado alcista (+1) en i=6, obtenido %v", res.Direction.Values[6])
	}
	if res.Direction.Values[11] != -1.0 {
		t.Fatalf("esperado bajista (-1) en i=11, obtenido %v", res.Direction.Values[11])
	}
	if res.Direction.Values[15] != 1.0 {
		t.Fatalf("esperado flip alcista (+1) en i=15, obtenido %v", res.Direction.Values[15])
	}

	// Invariante 1: invariancia por truncamiento
	trunc := Supertrend(high[:10], low[:10], cls[:10], period, mult)
	for i := 0; i < 10; i++ {
		if !(math.IsNaN(trunc.Line.Values[i]) && math.IsNaN(res.Line.Values[i])) && trunc.Line.Values[i] != res.Line.Values[i] {
			t.Fatalf("look-ahead detectado en Supertrend Line índice %d", i)
		}
		if !(math.IsNaN(trunc.Direction.Values[i]) && math.IsNaN(res.Direction.Values[i])) && trunc.Direction.Values[i] != res.Direction.Values[i] {
			t.Fatalf("look-ahead detectado en Supertrend Direction índice %d", i)
		}
	}

	// Invariante 2: 0 allocs/op en SupertrendInto
	d1, d2 := make([]float64, len(cls)), make([]float64, len(cls))
	allocs := testing.AllocsPerRun(50, func() {
		_ = SupertrendInto(d1, d2, high, low, cls, period, mult)
	})
	if allocs != 0 {
		t.Fatalf("SupertrendInto generó %v allocs/op, esperado 0", allocs)
	}

	// Integración con FeatureStore
	fs := NewFeatureStore()
	candles := make([]domain.Candle, len(cls))
	for i := range candles {
		candles[i] = domain.Candle{
			Timestamp: domain.Timestamp(int64(i) * 3600 * 1000),
			Open:      domain.NewPrice(cls[i]),
			High:      domain.NewPrice(high[i]),
			Low:       domain.NewPrice(low[i]),
			Close:     domain.NewPrice(cls[i]),
			Volume:    domain.NewQty(100),
		}
	}
	fs.SetCandles(domain.TF1h, candles)
	fs.ComputeBatch([]FeatureSpec{
		{Name: "st_line", Timeframe: domain.TF1h, Kind: KindSupertrend, Period: period, Mult: mult},
		{Name: "st_dir", Timeframe: domain.TF1h, Kind: KindSupertrendDir, Period: period, Mult: mult},
	})
	for _, name := range []string{"st_line", "st_dir"} {
		if r, ok := fs.Get(name); !ok || !r.IsValidAt(15) {
			t.Fatalf("FeatureStore no calculó %s correctamente", name)
		}
	}
}
