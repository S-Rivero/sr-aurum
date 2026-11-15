package runtime

import (
	"math"
	"testing"
	"time"

	"sr-aurum/internal/config"
	"sr-aurum/internal/storage"
	"sr-aurum/pkg/domain"
)

func buildSynthetic1mWaveCandles(startMs int64, totalMinutes int) []domain.Candle {
	candles := make([]domain.Candle, totalMinutes)
	for i := 0; i < totalMinutes; i++ {
		// Smooth sinusoidal wave across 4h buckets to trigger EMA/PSAR/MACD crossovers naturally.
		phase := float64(i) / (24.0 * 60.0) * 2.0 * math.Pi
		mid := 50000.0 + 4000.0*math.Sin(phase) + 1200.0*math.Cos(phase*2.5)
		openP := mid - 25.0
		closeP := mid + 25.0
		if i%2 == 1 {
			openP, closeP = closeP, openP
		}
		highP := math.Max(openP, closeP) + 60.0
		lowP := math.Min(openP, closeP) - 60.0
		candles[i] = domain.Candle{
			Timestamp: domain.Timestamp(startMs + int64(i)*domain.MinuteInMs),
			Open:      domain.NewPrice(openP),
			High:      domain.NewPrice(highP),
			Low:       domain.NewPrice(lowP),
			Close:     domain.NewPrice(closeP),
			Volume:    domain.NewQty(5.0),
		}
	}
	return candles
}

func TestEndToEndYAMLToFeatureStoreToTradingLoop(t *testing.T) {
	rp := loadOfficialResolvedProfile(t)
	compiled, err := CompileProfile(rp)
	if err != nil {
		t.Fatalf("CompileProfile falló: %v", err)
	}
	cs := compiled[0]

	// 25 días de velas 1m alineadas a 00:00 UTC (36.000 minutos = 600 velas 1h = 150 velas 4h)
	startMs := time.Date(2024, 1, 1, 0, 0, 0, 0, time.UTC).UnixMilli()
	base1m := buildSynthetic1mWaveCandles(startMs, 25*24*60)

	tl, err := AssembleFromBase1m(cs, base1m, nil)
	if err != nil {
		t.Fatalf("AssembleFromBase1m falló: %v", err)
	}

	tl.Run(base1m)
	tl.Ledger.AssertInvariant3()

	if len(tl.Ledger.Entries) <= 1 {
		t.Fatalf("se esperaba actividad de órdenes en smoke E2E, entradas=%d", len(tl.Ledger.Entries))
	}
	if len(tl.Sampler.Samples) == 0 {
		t.Fatal("EquitySampler no registró muestras")
	}

	// Verificar invariante 1: toda entrada ocurre al Open del minuto siguiente (00:00:00 de alguna barra 4h cerrada en :59)
	for _, e := range tl.Ledger.Entries[1:] {
		if e.ReasonCode == 0 && e.AmountDelta < 0 {
			if int64(e.Timestamp)%domain.TF4h.DurationMs() != 0 {
				t.Fatalf("entrada ejecutada fuera de apertura posterior a cierre 4h: ts=%d", e.Timestamp)
			}
		}
	}

	// Verificar AssembleFromFrameCache con paridad bit a bit
	c1h, err := storage.Resample(base1m, domain.TF1h)
	if err != nil {
		t.Fatal(err)
	}
	c4h, err := storage.Resample(base1m, domain.TF4h)
	if err != nil {
		t.Fatal(err)
	}
	fc := &storage.FrameCache{
		Venue:  cs.Venue,
		Symbol: cs.Symbol,
		Base:   domain.NewCandleSeries(cs.Venue, cs.Symbol, domain.TF1m, base1m),
		Frames: map[domain.Timeframe]domain.CandleSeries{
			domain.TF1h: domain.NewCandleSeries(cs.Venue, cs.Symbol, domain.TF1h, c1h),
			domain.TF4h: domain.NewCandleSeries(cs.Venue, cs.Symbol, domain.TF4h, c4h),
		},
	}
	tlFC, err := AssembleFromFrameCache(cs, fc, nil)
	if err != nil {
		t.Fatalf("AssembleFromFrameCache falló: %v", err)
	}
	tlFC.Run(base1m)
	tlFC.Ledger.AssertInvariant3()

	if tlFC.Ledger.AvailableCash != tl.Ledger.AvailableCash || tlFC.Ledger.LockedMargin != tl.Ledger.LockedMargin {
		t.Fatalf("FrameCache vs Base1m difieren: cash %s vs %s", tlFC.Ledger.AvailableCash, tl.Ledger.AvailableCash)
	}
}

func TestAssemblerMissingSeriesAndMultiSleeveIsolation(t *testing.T) {
	rp := loadOfficialResolvedProfile(t)
	cs, err := CompileSleeve(rp.Sleeves[0])
	if err != nil {
		t.Fatal(err)
	}

	startMs := time.Date(2024, 1, 1, 0, 0, 0, 0, time.UTC).UnixMilli()
	base1m := buildSynthetic1mWaveCandles(startMs, 10*24*60)
	c1h, _ := storage.Resample(base1m, domain.TF1h)

	// Falta serie 4h -> debe fallar explícitamente
	if _, err := AssembleFromCandles(cs, map[domain.Timeframe][]domain.Candle{
		domain.TF1h: c1h,
	}, nil); err == nil {
		t.Fatal("se esperaba error al faltar serie TF4h")
	}

	// Aislamiento de Ledger entre dos sleeves (Invariante 3)
	rp2 := *rp
	sl1 := rp.Sleeves[0]
	sl2 := rp.Sleeves[0]
	sl2.SleeveID = "slv_00000002"
	sl2.InitialCapital = domain.AmountFromRaw(2500 * domain.Scale)
	rp2.Sleeves = []config.ResolvedSleeve{sl1, sl2}

	compiledBoth, err := CompileProfile(&rp2)
	if err != nil {
		t.Fatal(err)
	}
	tl1, err := AssembleFromBase1m(compiledBoth[0], base1m, nil)
	if err != nil {
		t.Fatal(err)
	}
	tl2, err := AssembleFromBase1m(compiledBoth[1], base1m, nil)
	if err != nil {
		t.Fatal(err)
	}
	tl1.Run(base1m)
	tl2.Run(base1m)
	tl1.Ledger.AssertInvariant3()
	tl2.Ledger.AssertInvariant3()
	if tl1.Ledger == tl2.Ledger {
		t.Fatal("sleeves no pueden compartir instancia de Ledger")
	}
	if tl1.Ledger.InitialCapital == tl2.Ledger.InitialCapital {
		t.Fatal("Ledgers debían preservar capitales iniciales independientes")
	}
}
