package sweeper

import (
	"math"
	"sync"
	"testing"
	"time"

	"sr-aurum/internal/config"
	"sr-aurum/pkg/domain"
	"sr-aurum/pkg/indicators"
)

func tsUTC(y int, m time.Month, d, h int) domain.Timestamp {
	return domain.NewTimestamp(time.Date(y, m, d, h, 0, 0, 0, time.UTC).UnixMilli())
}

func TestBuildWindows_AllModesHoldoutAndFloorToCoarsestBucketC3(t *testing.T) {
	holdout := config.HoldoutConfig{
		Cutoff:    config.QuotedTimestamp{Ms: tsUTC(2023, 10, 1, 0), Raw: "2023-10-01T00:00:00Z"},
		AppliesTo: config.QuotedString{Value: config.HoldoutAppliesAll},
	}
	allTFs := []domain.Timeframe{domain.TF1m, domain.TF1h, domain.TF4h, domain.TF1d}
	const dayMs = 24 * 60 * domain.MinuteInMs

	t.Run("IS_PERIODS_consecutivos_y_FloorToCoarsestBucket", func(t *testing.T) {
		wCfg := config.SweepWindowYAML{
			Mode:       config.QuotedString{Value: string(WFOISPeriods)},
			Start:      config.QuotedTimestamp{Ms: tsUTC(2018, 1, 1, 3), Raw: "2018-01-01T03:00:00Z"},
			End:        config.QuotedTimestamp{Ms: tsUTC(2019, 1, 1, 3), Raw: "2019-01-01T03:00:00Z"},
			WarmupDays: 30,
			PeriodDays: 180,
		}
		wins, err := BuildWindows(wCfg, holdout, allTFs)
		if err != nil {
			t.Fatalf("BuildWindows IS_PERIODS falló: %v", err)
		}
		if len(wins) < 2 {
			t.Fatalf("se esperaban al menos 2 períodos IS, obtenidos %d", len(wins))
		}
		if wins[0].WindowID != "P1_IS" || wins[0].Kind != "IS" || wins[1].WindowID != "P2_IS" {
			t.Fatalf("IDs de períodos IS inesperados: %+v", wins)
		}
		for i, w := range wins {
			wantLoad := domain.FloorToCoarsestBucket(w.EvalStartMs.Add(-int64(wCfg.WarmupDays)*dayMs), allTFs...)
			if w.LoadStartMs != wantLoad {
				t.Fatalf("wins[%d].LoadStartMs esperado %d (FloorToCoarsestBucket C3), obtenido %d", i, wantLoad, w.LoadStartMs)
			}
			if w.EndMs > holdout.Cutoff.Ms {
				t.Fatalf("wins[%d].EndMs cruza holdout", i)
			}
		}
		if wins[0].EndMs != wins[1].EvalStartMs {
			t.Fatalf("períodos IS deben ser contiguos sin huecos: P1.End=%d vs P2.EvalStart=%d", wins[0].EndMs, wins[1].EvalStartMs)
		}
	})

	t.Run("FIXED_SPLIT", func(t *testing.T) {
		wCfg := config.SweepWindowYAML{
			Mode:       config.QuotedString{Value: string(WFOFixedSplit)},
			Start:      config.QuotedTimestamp{Ms: tsUTC(2018, 1, 1, 0), Raw: "2018-01-01T00:00:00Z"},
			End:        config.QuotedTimestamp{Ms: tsUTC(2020, 1, 1, 0), Raw: "2020-01-01T00:00:00Z"},
			WarmupDays: 60,
			FixedISEnd: config.QuotedString{Value: "2019-01-01T00:00:00Z"},
		}
		wins, err := BuildWindows(wCfg, holdout, allTFs)
		if err != nil {
			t.Fatalf("BuildWindows FIXED_SPLIT falló: %v", err)
		}
		if len(wins) != 2 || wins[0].Kind != "IS" || wins[1].Kind != "OOS" {
			t.Fatalf("FIXED_SPLIT debía producir [IS, OOS], obtenido %+v", wins)
		}
		if wins[0].EndMs != tsUTC(2019, 1, 1, 0) || wins[1].EvalStartMs != tsUTC(2019, 1, 1, 0) {
			t.Fatalf("frontera FIXED_SPLIT incorrecta: %+v", wins)
		}
	})

	t.Run("ROLLING_y_ANCHORED", func(t *testing.T) {
		for _, mode := range []WFOMode{WFORolling, WFOAnchored} {
			wCfg := config.SweepWindowYAML{
				Mode:       config.QuotedString{Value: string(mode)},
				Start:      config.QuotedTimestamp{Ms: tsUTC(2018, 1, 1, 0), Raw: "2018-01-01T00:00:00Z"},
				End:        config.QuotedTimestamp{Ms: tsUTC(2021, 1, 1, 0), Raw: "2021-01-01T00:00:00Z"},
				WarmupDays: 30,
				TrainDays:  365,
				TestDays:   180,
				StepDays:   180,
			}
			wins, err := BuildWindows(wCfg, holdout, allTFs)
			if err != nil {
				t.Fatalf("BuildWindows %s falló: %v", mode, err)
			}
			if len(wins) < 4 {
				t.Fatalf("%s debía generar al menos 2 folds (4 tramos IS/OOS), obtenidos %d", mode, len(wins))
			}
			// En ANCHORED, todos los IS parten del mismo EvalStartMs (wCfg.Start.Ms); en ROLLING avanzan.
			if mode == WFOAnchored && wins[2].EvalStartMs != wins[0].EvalStartMs {
				t.Fatalf("ANCHORED debía anclar EvalStartMs de todos los IS en %d, obtenido %d", wins[0].EvalStartMs, wins[2].EvalStartMs)
			}
			if mode == WFORolling && wins[2].EvalStartMs <= wins[0].EvalStartMs {
				t.Fatalf("ROLLING debía deslizar EvalStartMs hacia adelante: fold0=%d fold1=%d", wins[0].EvalStartMs, wins[2].EvalStartMs)
			}
		}
	})

	t.Run("holdout_violado_rechazado", func(t *testing.T) {
		wCfg := config.SweepWindowYAML{
			Mode:       config.QuotedString{Value: string(WFOISPeriods)},
			Start:      config.QuotedTimestamp{Ms: tsUTC(2022, 1, 1, 0), Raw: "2022-01-01T00:00:00Z"},
			End:        config.QuotedTimestamp{Ms: tsUTC(2024, 1, 1, 0), Raw: "2024-01-01T00:00:00Z"},
			WarmupDays: 30,
			PeriodDays: 180,
		}
		if _, err := BuildWindows(wCfg, holdout, allTFs); err == nil {
			t.Fatal("BuildWindows debía rechazar window.End > holdout.Cutoff (Invariante 8)")
		}
	})
}

func TestSharedTFDataSlice_StrictCloseTimeR3(t *testing.T) {
	dur4h := domain.TF4h.DurationMs()
	base := tsUTC(2020, 1, 1, 0)
	candles := []domain.Candle{
		{Timestamp: base.Add(0 * dur4h), High: domain.NewPrice(101), Low: domain.NewPrice(99), Close: domain.NewPrice(100)},  // 00:00..04:00
		{Timestamp: base.Add(1 * dur4h), High: domain.NewPrice(105), Low: domain.NewPrice(100), Close: domain.NewPrice(104)}, // 04:00..08:00
		{Timestamp: base.Add(2 * dur4h), High: domain.NewPrice(110), Low: domain.NewPrice(103), Close: domain.NewPrice(108)}, // 08:00..12:00
		{Timestamp: base.Add(3 * dur4h), High: domain.NewPrice(115), Low: domain.NewPrice(107), Close: domain.NewPrice(112)}, // 12:00..16:00 -> cierra > 14:00
		{Timestamp: base.Add(4 * dur4h), High: domain.NewPrice(120), Low: domain.NewPrice(111), Close: domain.NewPrice(118)}, // 16:00..20:00
	}

	shared := NewSharedTFData(candles)
	if len(shared.Candles) != 5 || len(shared.High) != 5 || len(shared.Low) != 5 || len(shared.Close) != 5 {
		t.Fatalf("NewSharedTFData no extrajo los 5 elementos: %+v", shared)
	}

	// Ventana [04:00, 14:00): la vela de 12:00 cierra a las 16:00 > 14:00, DEBE excluirse (Refuerzo R3).
	sub := shared.Slice(tsUTC(2020, 1, 1, 4), tsUTC(2020, 1, 1, 14), dur4h)
	if len(sub.Candles) != 2 || len(sub.High) != 2 || len(sub.Low) != 2 || len(sub.Close) != 2 {
		t.Fatalf("Slice debía incluir exactamente 2 velas (04:00 y 08:00) excluyendo 12:00..16:00 (R3), obtenido %d", len(sub.Candles))
	}
	if sub.Candles[0].Timestamp != tsUTC(2020, 1, 1, 4) || sub.Candles[1].Timestamp != tsUTC(2020, 1, 1, 8) {
		t.Fatalf("timestamps inesperados tras Slice: %v, %v", sub.Candles[0].Timestamp, sub.Candles[1].Timestamp)
	}
	if sub.Close[0] != 104.0 || sub.Close[1] != 108.0 {
		t.Fatalf("Close preextraído desincronizado tras Slice: %v", sub.Close)
	}
}

func TestFeatureCache_Concurrent12WorkersSingleflightMultiOutputLRUAndClear(t *testing.T) {
	// Construir serie de 200 velas sintéticas de 1h
	base := tsUTC(2020, 1, 1, 0)
	const n = 200
	candles := make([]domain.Candle, n)
	for i := 0; i < n; i++ {
		p := 100.0 + 10.0*math.Sin(float64(i)/7.0)
		candles[i] = domain.Candle{
			Timestamp: base.Add(int64(i) * domain.TF1h.DurationMs()),
			Open:      domain.NewPrice(p),
			High:      domain.NewPrice(p + 2.0),
			Low:       domain.NewPrice(p - 2.0),
			Close:     domain.NewPrice(p + 0.5),
			Volume:    domain.NewQty(10),
		}
	}
	tfData := NewSharedTFData(candles)
	if len(tfData.Close) != n {
		t.Fatalf("NewSharedTFData debía preextraer %d cierres, obtenidos %d", n, len(tfData.Close))
	}

	// Referencia directa desde pkg/indicators para MACD(12,26,9) y EMA(14)
	refMACD := indicators.MACDInto(nil, nil, nil, tfData.Close, 12, 26, 9)
	refEMA := indicators.EMAInto(nil, tfData.Close, 14)

	// 1. Concurrencia con 12 workers pidiendo MACD_LINE + MACD_SIGNAL + EMA bajo -race
	cache := NewFeatureCache(64)
	specMACDLine := indicators.FeatureSpec{Timeframe: domain.TF1h, Kind: indicators.KindMACDLine, FastPeriod: 12, SlowPeriod: 26, SigPeriod: 9}
	specMACDSig := indicators.FeatureSpec{Timeframe: domain.TF1h, Kind: indicators.KindMACDSignal, FastPeriod: 12, SlowPeriod: 26, SigPeriod: 9}
	specEMA := indicators.FeatureSpec{Timeframe: domain.TF1h, Kind: indicators.KindEMA, Period: 14}

	const workers = 12
	startCh := make(chan struct{})
	var wg sync.WaitGroup
	errCh := make(chan error, workers*3)

	for w := 0; w < workers; w++ {
		wg.Add(1)
		go func(id int) {
			defer wg.Done()
			scratch := &WorkerScratch{}
			<-startCh

			// Alternar orden entre MACD_LINE y MACD_SIGNAL para estresar pre-publicación multi-salida (C1)
			var rLine, rSig indicators.IndicatorResult
			var err error
			if id%2 == 0 {
				rLine, err = cache.GetOrCompute(specMACDLine, tfData, scratch)
				if err != nil {
					errCh <- err
					return
				}
				rSig, err = cache.GetOrCompute(specMACDSig, tfData, scratch)
				if err != nil {
					errCh <- err
					return
				}
			} else {
				rSig, err = cache.GetOrCompute(specMACDSig, tfData, scratch)
				if err != nil {
					errCh <- err
					return
				}
				rLine, err = cache.GetOrCompute(specMACDLine, tfData, scratch)
				if err != nil {
					errCh <- err
					return
				}
			}
			rEMA, err := cache.GetOrCompute(specEMA, tfData, scratch)
			if err != nil {
				errCh <- err
				return
			}

			if len(rLine.Values) != n || len(rSig.Values) != n || len(rEMA.Values) != n {
				t.Errorf("worker %d longitudes inválidas: line=%d sig=%d ema=%d", id, len(rLine.Values), len(rSig.Values), len(rEMA.Values))
				return
			}
			last := n - 1
			if math.Abs(rLine.Values[last]-refMACD.Line.Values[last]) > 1e-12 ||
				math.Abs(rSig.Values[last]-refMACD.Signal.Values[last]) > 1e-12 ||
				math.Abs(rEMA.Values[last]-refEMA.Values[last]) > 1e-12 {
				t.Errorf("worker %d discrepancia numérica respecto a pkg/indicators", id)
			}
		}(w)
	}
	close(startCh)
	wg.Wait()
	close(errCh)
	for err := range errCh {
		t.Fatalf("error en worker concurrente: %v", err)
	}

	st := cache.Stats()
	// Singleflight multi-salida: 1 cómputo para la familia MACD (Line+Signal+Hist) + 1 cómputo para EMA = 2 totales.
	if st.Computes != 2 {
		t.Fatalf("Singleflight multi-salida debía ejecutar exactamente 2 cómputos (1 MACD + 1 EMA), ejecutó %d (hits=%d misses=%d)",
			st.Computes, st.Hits, st.Misses)
	}
	if st.CurBytes <= 0 || st.CurBytes > st.MaxBytes {
		t.Fatalf("ocupación de caché fuera de presupuesto: cur=%d max=%d", st.CurBytes, st.MaxBytes)
	}

	// 2. Evicción LRU estricta por bytes: cada serie de 200 float64 ocupa 1.600 bytes -> tope de 3.200 bytes (2 series).
	smallCache := NewFeatureCacheBytes(3200)
	scratch := &WorkerScratch{}
	for _, p := range []int{5, 10, 15, 20} {
		sp := indicators.FeatureSpec{Timeframe: domain.TF1h, Kind: indicators.KindEMA, Period: p}
		res, err := smallCache.GetOrCompute(sp, tfData, scratch)
		if err != nil {
			t.Fatalf("smallCache GetOrCompute(EMA %d) falló: %v", p, err)
		}
		if len(res.Values) != n {
			t.Fatalf("serie EMA(%d) longitud inesperada %d", p, len(res.Values))
		}
		sst := smallCache.Stats()
		if sst.CurBytes > sst.MaxBytes {
			t.Fatalf("LRU violó presupuesto en bytes tras EMA(%d): cur=%d > max=%d", p, sst.CurBytes, sst.MaxBytes)
		}
	}
	if smallCache.Stats().Evicts == 0 {
		t.Fatal("smallCache debía haber ejecutado evicciones LRU")
	}

	// 3. Clear() vacía la caché entre períodos (Acuerdo C3)
	cache.Clear()
	stAfter := cache.Stats()
	if stAfter.CurBytes != 0 || stAfter.Entries != 0 {
		t.Fatalf("Clear() debía vaciar caché completamente, obtenido curBytes=%d entries=%d", stAfter.CurBytes, stAfter.Entries)
	}
}
