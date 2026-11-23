package indicators

import (
	"math"
	"testing"

	"sr-aurum/pkg/domain"
)

func TestVWAPRolling_ExactTruncationAndAlloc(t *testing.T) {
	high := []float64{102, 106, 112, 116, 110}
	low := []float64{98, 100, 106, 110, 104}
	cls := []float64{100, 103, 109, 113, 107}
	vol := []float64{10, 20, 30, 40, 0}
	period := 3

	res := VWAPRolling(high, low, cls, vol, period)
	if res.Offset != 2 {
		t.Fatalf("offset esperado=2, obtenido=%d", res.Offset)
	}
	if !math.IsNaN(res.Values[0]) || !math.IsNaN(res.Values[1]) {
		t.Fatal("tramo de warmup debe ser NaN")
	}
	// tp = [100, 103, 109, 113, 107]
	// i=2: (100*10 + 103*20 + 109*30) / (10+20+30) = (1000+2060+3270)/60 = 6330/60 = 105.5
	if !almostEqual(res.Values[2], 105.5, 1e-12) {
		t.Fatalf("i=2 esperado 105.5, obtenido %v", res.Values[2])
	}
	// i=3: (103*20 + 109*30 + 113*40) / 90 = (2060+3270+4520)/90 = 9850/90
	if !almostEqual(res.Values[3], 9850.0/90.0, 1e-12) {
		t.Fatalf("i=3 esperado %v, obtenido %v", 9850.0/90.0, res.Values[3])
	}

	// Guarda de volumen cero: no NaN/Inf
	zeroVol := []float64{0, 0, 0, 0, 0}
	zRes := VWAPRolling(high, low, cls, zeroVol, period)
	if !almostEqual(zRes.Values[2], cls[2], 1e-12) {
		t.Fatalf("con volumen cero debía caer a close[2]=%v, obtenido %v", cls[2], zRes.Values[2])
	}

	// Invariante 1: invariancia por truncamiento
	trunc := VWAPRolling(high[:4], low[:4], cls[:4], vol[:4], period)
	for i := 0; i < 4; i++ {
		if !(math.IsNaN(trunc.Values[i]) && math.IsNaN(res.Values[i])) && trunc.Values[i] != res.Values[i] {
			t.Fatalf("look-ahead detectado en VWAPRolling índice %d", i)
		}
	}

	// Invariante 2: 0 allocs/op
	dst := make([]float64, len(cls))
	allocs := testing.AllocsPerRun(50, func() {
		_ = VWAPRollingInto(dst, high, low, cls, vol, period)
	})
	if allocs != 0 {
		t.Fatalf("VWAPRollingInto generó %v allocs/op, esperado 0", allocs)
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
			Volume:    domain.NewQty(vol[i]),
		}
	}
	fs.SetCandles(domain.TF1h, candles)
	fs.ComputeBatch([]FeatureSpec{
		{Name: "vwap_r", Timeframe: domain.TF1h, Kind: KindVWAPRolling, Period: period},
	})
	if r, ok := fs.Get("vwap_r"); !ok || !r.IsValidAt(3) {
		t.Fatal("FeatureStore no calculó VWAP_ROLLING correctamente")
	}
}
