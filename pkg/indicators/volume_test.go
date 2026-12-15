package indicators

import (
	"math"
	"testing"

	"sr-aurum/pkg/domain"
)

func TestVolumeRatio_ExactZeroGuardAndAlloc(t *testing.T) {
	vol := []float64{10, 20, 30, 60, 0, 0, 0}
	res := VolumeRatio(vol, 3)
	if res.Offset != 2 {
		t.Fatalf("offset esperado=2, obtenido=%d", res.Offset)
	}
	if !almostEqual(res.Values[2], 1.5, 1e-12) {
		t.Fatalf("i=2 esperado 1.5, obtenido %v", res.Values[2])
	}
	if !almostEqual(res.Values[3], 60.0/(110.0/3.0), 1e-12) {
		t.Fatalf("i=3 inesperado: %v", res.Values[3])
	}
	if res.Values[6] != 0.0 || math.IsNaN(res.Values[6]) || math.IsInf(res.Values[6], 0) {
		t.Fatalf("i=6 con volumen cero debía ser 0.0, obtenido %v", res.Values[6])
	}

	// Invariante 1: invariancia por truncamiento
	trunc := VolumeRatio(vol[:4], 3)
	for i := 0; i < 4; i++ {
		if !(math.IsNaN(trunc.Values[i]) && math.IsNaN(res.Values[i])) && trunc.Values[i] != res.Values[i] {
			t.Fatalf("look-ahead detectado en VolumeRatio índice %d", i)
		}
	}

	// Invariante 2: 0 allocs/op
	dst := make([]float64, len(vol))
	allocs := testing.AllocsPerRun(50, func() {
		_ = VolumeRatioInto(dst, vol, 3)
	})
	if allocs != 0 {
		t.Fatalf("VolumeRatioInto generó %v allocs/op, esperado 0", allocs)
	}

	// Integración con FeatureStore + Append
	fs := NewFeatureStore()
	candles := make([]domain.Candle, len(vol))
	for i := range candles {
		candles[i] = domain.Candle{
			Timestamp: domain.Timestamp(int64(i) * 3600 * 1000),
			Open:      domain.NewPrice(100),
			High:      domain.NewPrice(102),
			Low:       domain.NewPrice(98),
			Close:     domain.NewPrice(101),
			Volume:    domain.NewQty(vol[i]),
		}
	}
	fs.SetCandles(domain.TF1h, candles)
	fs.ComputeBatch([]FeatureSpec{
		{Name: "vol", Timeframe: domain.TF1h, Kind: KindVolume},
		{Name: "vol_sma", Timeframe: domain.TF1h, Kind: KindVolumeSMA, Period: 3},
		{Name: "vol_ratio", Timeframe: domain.TF1h, Kind: KindVolumeRatio, Period: 3},
	})
	fs.Reserve(domain.TF1h, 32)
	fs.Append(domain.TF1h, domain.Candle{
		Timestamp: domain.Timestamp(7 * 3600 * 1000),
		Open:      domain.NewPrice(101),
		High:      domain.NewPrice(103),
		Low:       domain.NewPrice(100),
		Close:     domain.NewPrice(102),
		Volume:    domain.NewQty(90),
	})
	for _, name := range []string{"vol", "vol_sma", "vol_ratio"} {
		if r, ok := fs.Get(name); !ok || !r.IsValidAt(7) {
			t.Fatalf("FeatureStore no calculó %s tras Append", name)
		}
	}
}
