package indicators

import (
	"math"
	"testing"

	"sr-aurum/pkg/domain"
)

func TestKeltnerChannel_ExactTruncationAndAlloc(t *testing.T) {
	high := []float64{102, 104, 106, 108, 112, 115, 113, 118}
	low := []float64{98, 100, 101, 103, 107, 109, 108, 111}
	cls := []float64{100, 102, 104, 106, 110, 112, 110, 116}
	period := 3
	mult := 1.5

	kc := KeltnerChannel(high, low, cls, period, mult)
	ema := EMA(cls, period)
	atr := ATR(high, low, cls, period)

	if kc.Upper.Offset != period || kc.Middle.Offset != period || kc.Lower.Offset != period {
		t.Fatalf("offset esperado=%d", period)
	}
	for i := 0; i < period; i++ {
		if !math.IsNaN(kc.Middle.Values[i]) || !math.IsNaN(kc.Upper.Values[i]) || !math.IsNaN(kc.Lower.Values[i]) {
			t.Fatalf("warmup i=%d debía ser NaN", i)
		}
	}
	for i := period; i < len(cls); i++ {
		if !almostEqual(kc.Middle.Values[i], ema.Values[i], 1e-12) {
			t.Fatalf("Middle[%d] esperado %v, obtenido %v", i, ema.Values[i], kc.Middle.Values[i])
		}
		if !almostEqual(kc.Upper.Values[i], ema.Values[i]+mult*atr.Values[i], 1e-12) {
			t.Fatalf("Upper[%d] esperado %v, obtenido %v", i, ema.Values[i]+mult*atr.Values[i], kc.Upper.Values[i])
		}
		if !almostEqual(kc.Lower.Values[i], ema.Values[i]-mult*atr.Values[i], 1e-12) {
			t.Fatalf("Lower[%d] esperado %v, obtenido %v", i, ema.Values[i]-mult*atr.Values[i], kc.Lower.Values[i])
		}
	}

	// Invariante 1: invariancia por truncamiento
	trunc := KeltnerChannel(high[:6], low[:6], cls[:6], period, mult)
	for i := 0; i < 6; i++ {
		if !(math.IsNaN(trunc.Upper.Values[i]) && math.IsNaN(kc.Upper.Values[i])) && trunc.Upper.Values[i] != kc.Upper.Values[i] {
			t.Fatalf("look-ahead detectado en Keltner Upper índice %d", i)
		}
		if !(math.IsNaN(trunc.Lower.Values[i]) && math.IsNaN(kc.Lower.Values[i])) && trunc.Lower.Values[i] != kc.Lower.Values[i] {
			t.Fatalf("look-ahead detectado en Keltner Lower índice %d", i)
		}
	}

	// Invariante 2: 0 allocs/op en KeltnerChannelInto
	d1, d2, d3 := make([]float64, len(cls)), make([]float64, len(cls)), make([]float64, len(cls))
	allocs := testing.AllocsPerRun(50, func() {
		_ = KeltnerChannelInto(d1, d2, d3, high, low, cls, period, mult)
	})
	if allocs != 0 {
		t.Fatalf("KeltnerChannelInto generó %v allocs/op, esperado 0", allocs)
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
		{Name: "kc_up", Timeframe: domain.TF1h, Kind: KindKeltnerUpper, Period: period, Mult: mult},
		{Name: "kc_mid", Timeframe: domain.TF1h, Kind: KindKeltnerMid, Period: period, Mult: mult},
		{Name: "kc_lo", Timeframe: domain.TF1h, Kind: KindKeltnerLower, Period: period, Mult: mult},
	})
	for _, name := range []string{"kc_up", "kc_mid", "kc_lo"} {
		if r, ok := fs.Get(name); !ok || !r.IsValidAt(7) {
			t.Fatalf("FeatureStore no calculó %s correctamente", name)
		}
	}
}
