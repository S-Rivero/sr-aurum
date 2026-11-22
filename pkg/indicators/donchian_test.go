package indicators

import (
	"math"
	"testing"

	"sr-aurum/pkg/domain"
)

func TestDonchianChannel_CausalBreakoutAndTruncation(t *testing.T) {
	high := []float64{10, 12, 11, 15, 14, 16, 13}
	low := []float64{8, 9, 9.5, 11, 10, 12, 9}
	period := 3

	res := DonchianChannel(high, low, period)
	if res.Upper.Offset != period || res.Middle.Offset != period || res.Lower.Offset != period {
		t.Fatalf("offset esperado=%d, obtenido U=%d M=%d L=%d", period, res.Upper.Offset, res.Middle.Offset, res.Lower.Offset)
	}
	for i := 0; i < period; i++ {
		if !math.IsNaN(res.Upper.Values[i]) || !math.IsNaN(res.Lower.Values[i]) {
			t.Fatalf("índice %d en warmup debe ser NaN", i)
		}
	}
	// i=3 usa barras [0,1,2]: maxH=12, minL=8, mid=10 (no incluye high[3]=15 -> breakout causal)
	if !almostEqual(res.Upper.Values[3], 12.0, 1e-12) || !almostEqual(res.Lower.Values[3], 8.0, 1e-12) || !almostEqual(res.Middle.Values[3], 10.0, 1e-12) {
		t.Fatalf("i=3 esperado (12,10,8), obtenido (%v,%v,%v)", res.Upper.Values[3], res.Middle.Values[3], res.Lower.Values[3])
	}
	// i=5 usa barras [2,3,4]: maxH=15, minL=9.5, mid=12.25
	if !almostEqual(res.Upper.Values[5], 15.0, 1e-12) || !almostEqual(res.Lower.Values[5], 9.5, 1e-12) || !almostEqual(res.Middle.Values[5], 12.25, 1e-12) {
		t.Fatalf("i=5 esperado (15,12.25,9.5), obtenido (%v,%v,%v)", res.Upper.Values[5], res.Middle.Values[5], res.Lower.Values[5])
	}

	// Invariante 1: invariancia por truncamiento
	trunc := DonchianChannel(high[:5], low[:5], period)
	for i := 0; i < 5; i++ {
		if !(math.IsNaN(trunc.Upper.Values[i]) && math.IsNaN(res.Upper.Values[i])) && trunc.Upper.Values[i] != res.Upper.Values[i] {
			t.Fatalf("look-ahead detectado en Donchian Upper índice %d", i)
		}
		if !(math.IsNaN(trunc.Lower.Values[i]) && math.IsNaN(res.Lower.Values[i])) && trunc.Lower.Values[i] != res.Lower.Values[i] {
			t.Fatalf("look-ahead detectado en Donchian Lower índice %d", i)
		}
	}

	// Invariante 2: 0 allocs/op en DonchianChannelInto
	d1, d2, d3 := make([]float64, len(high)), make([]float64, len(high)), make([]float64, len(high))
	allocs := testing.AllocsPerRun(50, func() {
		_ = DonchianChannelInto(d1, d2, d3, high, low, period)
	})
	if allocs != 0 {
		t.Fatalf("DonchianChannelInto generó %v allocs/op, esperado 0", allocs)
	}

	// Integración con FeatureStore
	fs := NewFeatureStore()
	candles := make([]domain.Candle, len(high))
	for i := range candles {
		candles[i] = domain.Candle{
			Timestamp: domain.Timestamp(int64(i) * 3600 * 1000),
			Open:      domain.NewPrice(low[i]),
			High:      domain.NewPrice(high[i]),
			Low:       domain.NewPrice(low[i]),
			Close:     domain.NewPrice(high[i]),
			Volume:    domain.NewQty(100),
		}
	}
	fs.SetCandles(domain.TF1h, candles)
	fs.ComputeBatch([]FeatureSpec{
		{Name: "dc_up", Timeframe: domain.TF1h, Kind: KindDonchianUpper, Period: period},
		{Name: "dc_mid", Timeframe: domain.TF1h, Kind: KindDonchianMid, Period: period},
		{Name: "dc_lo", Timeframe: domain.TF1h, Kind: KindDonchianLower, Period: period},
	})
	for _, name := range []string{"dc_up", "dc_mid", "dc_lo"} {
		if r, ok := fs.Get(name); !ok || !r.IsValidAt(5) {
			t.Fatalf("FeatureStore no calculó %s correctamente", name)
		}
	}
}
