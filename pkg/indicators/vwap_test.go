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

func TestVWAPSession_ResetHourTruncationAndAlloc(t *testing.T) {
	// 2021-01-01 06:00, 07:00, 08:00 (reset Europa), 09:00, 13:00 (reset NY), 14:00 UTC
	const base int64 = 1609459200000 // 2021-01-01T00:00:00Z
	const h int64 = 3_600_000
	ts := []int64{base + 6*h, base + 7*h, base + 8*h, base + 9*h, base + 13*h, base + 14*h}
	high := []float64{102, 106, 202, 206, 302, 306}
	low := []float64{98, 102, 198, 202, 298, 302}
	cls := []float64{100, 104, 200, 204, 300, 304}
	vol := []float64{10, 10, 10, 30, 10, 10}

	// Reset a las 08:00 UTC (Europa)
	eu := VWAPSession(ts, high, low, cls, vol, 8)
	if eu.Offset != 0 {
		t.Fatalf("offset esperado=0, obtenido=%d", eu.Offset)
	}
	// i=0 (06:00): 100; i=1 (07:00): (100*10 + 104*10)/20 = 102
	if !almostEqual(eu.Values[0], 100.0, 1e-12) || !almostEqual(eu.Values[1], 102.0, 1e-12) {
		t.Fatalf("pre-reset EU incorrecto: %v, %v", eu.Values[0], eu.Values[1])
	}
	// i=2 (08:00): RESET -> 200; i=3 (09:00): (200*10 + 204*30)/40 = 203
	if !almostEqual(eu.Values[2], 200.0, 1e-12) || !almostEqual(eu.Values[3], 203.0, 1e-12) {
		t.Fatalf("post-reset EU incorrecto: %v, %v", eu.Values[2], eu.Values[3])
	}

	// Reset a las 13:00 UTC (NY): i=4 (13:00) resetea a 300, mientras EU sigue acumulando desde las 08:00
	ny := VWAPSession(ts, high, low, cls, vol, 13)
	if !almostEqual(ny.Values[4], 300.0, 1e-12) || !almostEqual(ny.Values[5], 302.0, 1e-12) {
		t.Fatalf("post-reset NY incorrecto: %v, %v", ny.Values[4], ny.Values[5])
	}
	if almostEqual(eu.Values[4], ny.Values[4], 1e-3) {
		t.Fatal("VWAP Europa y VWAP NY debían divergir a las 13:00 UTC")
	}

	// Invariante 1: invariancia por truncamiento
	trunc := VWAPSession(ts[:4], high[:4], low[:4], cls[:4], vol[:4], 8)
	for i := 0; i < 4; i++ {
		if trunc.Values[i] != eu.Values[i] {
			t.Fatalf("look-ahead detectado en VWAPSession índice %d", i)
		}
	}

	// Invariante 2: 0 allocs/op
	dst := make([]float64, len(cls))
	allocs := testing.AllocsPerRun(50, func() {
		_ = VWAPSessionInto(dst, ts, high, low, cls, vol, 8)
	})
	if allocs != 0 {
		t.Fatalf("VWAPSessionInto generó %v allocs/op, esperado 0", allocs)
	}

	// Integración con FeatureStore + Append
	fs := NewFeatureStore()
	candles := make([]domain.Candle, len(cls))
	for i := range candles {
		candles[i] = domain.Candle{
			Timestamp: domain.Timestamp(ts[i]),
			Open:      domain.NewPrice(cls[i]),
			High:      domain.NewPrice(high[i]),
			Low:       domain.NewPrice(low[i]),
			Close:     domain.NewPrice(cls[i]),
			Volume:    domain.NewQty(vol[i]),
		}
	}
	fs.SetCandles(domain.TF1h, candles[:5])
	fs.ComputeBatch([]FeatureSpec{
		{Name: "vwap_eu", Timeframe: domain.TF1h, Kind: KindVWAPSession, Period: 8},
		{Name: "vwap_ny", Timeframe: domain.TF1h, Kind: KindVWAPSession, Period: 13},
	})
	fs.Reserve(domain.TF1h, 32)
	fs.Append(domain.TF1h, candles[5])
	if r, ok := fs.Get("vwap_ny"); !ok || !almostEqual(r.Values[5], 302.0, 1e-12) {
		t.Fatalf("FeatureStore VWAP_SESSION tras Append incorrecto: %+v", r)
	}
}
