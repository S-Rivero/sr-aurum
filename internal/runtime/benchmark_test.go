package runtime

import (
	"path/filepath"
	"testing"
	"time"

	"sr-aurum/internal/config"
	"sr-aurum/internal/storage"
	"sr-aurum/pkg/domain"
)

func BenchmarkAssembledTradingLoop_OnMinuteCandle(b *testing.B) {
	cfgDir := filepath.Join("..", "..", "config")
	b.Setenv("AURUM_ACTIVE_PROFILE", "")
	rp, err := config.LoadAndResolveProfile(config.LoadOptions{
		ConfigDirOverride: cfgDir,
		CallerUserID:      "usr_00000001",
		StartMs:           domain.NewTimestamp(time.Date(2024, 1, 1, 0, 0, 0, 0, time.UTC).UnixMilli()),
		EndMs:             domain.NewTimestamp(time.Date(2024, 2, 1, 0, 0, 0, 0, time.UTC).UnixMilli()),
	})
	if err != nil {
		b.Fatalf("LoadAndResolveProfile falló: %v", err)
	}
	compiled, err := CompileProfile(rp)
	if err != nil {
		b.Fatalf("CompileProfile falló: %v", err)
	}
	cs := compiled[0]

	const n = 2000
	startMs := time.Date(2024, 1, 1, 0, 0, 0, 0, time.UTC).UnixMilli()
	base1m := buildSynthetic1mWaveCandles(startMs, n)
	c1h, err := storage.Resample(base1m, domain.TF1h)
	if err != nil {
		b.Fatalf("resample 1h falló: %v", err)
	}
	c4h, err := storage.Resample(base1m, domain.TF4h)
	if err != nil {
		b.Fatalf("resample 4h falló: %v", err)
	}
	candlesByTF := map[domain.Timeframe][]domain.Candle{
		domain.TF1h: c1h,
		domain.TF4h: c4h,
	}

	b.ResetTimer()
	b.ReportAllocs()
	for i := 0; i < b.N; i++ {
		b.StopTimer()
		tl, err := AssembleFromCandles(cs, candlesByTF, nil)
		if err != nil {
			b.Fatalf("AssembleFromCandles falló: %v", err)
		}
		b.StartTimer()
		tl.Run(base1m)
	}
}
