package sweeper

import (
	"context"
	"crypto/sha256"
	"encoding/hex"
	"errors"
	"fmt"
	"runtime"
	"sort"
	"sync"
	"sync/atomic"

	"sr-aurum/internal/config"
	"sr-aurum/internal/engine/loop"
	"sr-aurum/internal/research/metrics"
	"sr-aurum/internal/research/plateau"
	aurumrt "sr-aurum/internal/runtime"
	"sr-aurum/internal/storage"
	"sr-aurum/internal/storage/sqlite"
	"sr-aurum/pkg/domain"
	"sr-aurum/pkg/indicators"
)

// RegimeBucketStats resume el rendimiento de una celda en todos los períodos IS (u OOS) de un mismo régimen macro.
type RegimeBucketStats struct {
	PeriodsCount  int
	ActivePeriods int
	PositiveCount int
	MedianScore   float64
	MedianCAGR    float64
	WorstMaxDD    float64
	Rank          int
}

// CellSweepResult concentra toda la información parametrizada, métricas por período, agregados por régimen y meseta de 1 celda.
type CellSweepResult struct {
	Cell       GridCell
	ByWindow   []metrics.RunMetrics
	ISGlobal   RegimeBucketStats
	ISBull     RegimeBucketStats
	ISBear     RegimeBucketStats
	ISLateral  RegimeBucketStats
	OOSGlobal  RegimeBucketStats
	ProfileTag metrics.StrategyProfileTag
	Plateau    plateau.CellPlateauStats
}

// SharedDataset almacena de forma 100% Read-Only y Zero-Copy las velas pre-resampleadas y eventos de funding
// cargados desde market.db acotados exclusivamente al rango [LoadStartMs, EndMs) de los folds del sweep (Refuerzo R3).
type SharedDataset struct {
	Venue       domain.VenueType
	Symbol      domain.Symbol
	LoadStartMs domain.Timestamp
	EndMs       domain.Timestamp
	ByTF        map[domain.Timeframe]SharedTFData
	Funding     []domain.FundingEvent
}

// RunOptions parametriza la ejecución concurrente del pool de workers de RunSweep.
type RunOptions struct {
	Workers      int
	MarketDBPath string
	Dataset      *SharedDataset
}

// SweepResult agrupa el plan ejecutado, los períodos clasificados por régimen, el 100% de las celdas evaluadas
// (sin descartes in-run, C8) y estadísticas de caché/carga para trazabilidad y persistencia en data/research.db.
type SweepResult struct {
	Plan            SweepPlan
	Windows         []WindowMeta
	Cells           []CellSweepResult
	InertAxes       []string
	LoadedMinTs     domain.Timestamp
	LoadedMaxTs     domain.Timestamp
	LoadedCandles1m int
	CacheStats      CacheStats
}

// LoadSharedDataset abre market.db en modo estricto Read-Only (sqlite.OpenMarketReadOnly), carga únicamente
// el rango [loadStartMs, endMs) y pre-resamplea la unión de timeframes allRequiredTFs en SharedTFData (Refuerzo R3).
func LoadSharedDataset(
	ctx context.Context,
	dbPath string,
	venue domain.VenueType,
	symbol domain.Symbol,
	loadStartMs, endMs domain.Timestamp,
	allRequiredTFs []domain.Timeframe,
) (*SharedDataset, error) {
	if endMs <= loadStartMs {
		return nil, fmt.Errorf("rango inválido para LoadSharedDataset: loadStartMs=%d >= endMs=%d", loadStartMs, endMs)
	}

	db, err := sqlite.OpenMarketReadOnly(dbPath)
	if err != nil {
		return nil, err
	}
	defer db.Close()

	repo := sqlite.NewMarketRepo(db, true)
	c1m, err := repo.Load1m(ctx, venue, symbol, loadStartMs, endMs)
	if err != nil {
		return nil, fmt.Errorf("error cargando velas 1m desde market.db: %w", err)
	}
	if len(c1m) == 0 {
		return nil, fmt.Errorf("market.db sin velas 1m para %s/%s en [%d, %d)", venue, symbol, loadStartMs, endMs)
	}

	var funding []domain.FundingEvent
	if venue == domain.VenuePerp {
		funding, err = repo.LoadFunding(ctx, venue, symbol, loadStartMs, endMs)
		if err != nil {
			return nil, fmt.Errorf("error cargando funding desde market.db: %w", err)
		}
	}

	byTF := make(map[domain.Timeframe]SharedTFData, len(allRequiredTFs)+1)
	byTF[domain.TF1m] = NewSharedTFData(c1m)

	for _, tf := range allRequiredTFs {
		if tf == domain.TF1m {
			continue
		}
		if _, exists := byTF[tf]; exists {
			continue
		}
		resampled, err := storage.Resample(c1m, tf)
		if err != nil {
			return nil, fmt.Errorf("error pre-resampleando 1m -> %s: %w", tf, err)
		}
		byTF[tf] = NewSharedTFData(resampled)
	}

	return &SharedDataset{
		Venue:       venue,
		Symbol:      symbol,
		LoadStartMs: loadStartMs,
		EndMs:       endMs,
		ByTF:        byTF,
		Funding:     funding,
	}, nil
}

// LoadSharedDailyDataset carga una serie diaria nativa (1d) desde un archivo CSV formato Stooq sin exigir velas 1m,
// construyendo un SharedDataset Read-Only listo para estrategias exclusivamente diarias (ActiveTFs == [1d]).
func LoadSharedDailyDataset(
	csvPath string,
	venue domain.VenueType,
	symbol domain.Symbol,
	loadStartMs, endMs domain.Timestamp,
) (*SharedDataset, error) {
	if endMs > 0 && loadStartMs > 0 && endMs <= loadStartMs {
		return nil, fmt.Errorf("rango inválido para LoadSharedDailyDataset: loadStartMs=%d >= endMs=%d", loadStartMs, endMs)
	}
	c1d, err := storage.LoadStooqDailyCSV(csvPath, loadStartMs, endMs)
	if err != nil {
		return nil, err
	}
	if len(c1d) == 0 {
		return nil, fmt.Errorf("CSV diario %s sin velas en [%d, %d)", csvPath, loadStartMs, endMs)
	}
	byTF := map[domain.Timeframe]SharedTFData{
		domain.TF1d: NewSharedTFData(c1d),
	}
	return &SharedDataset{
		Venue:       venue,
		Symbol:      symbol,
		LoadStartMs: loadStartMs,
		EndMs:       endMs,
		ByTF:        byTF,
	}, nil
}

// RunSweep ejecuta el barrido concurrente en orden Período-Afuera / Celdas-Adentro con N workers reutilizando
// TradingLoop.Reset, WorkerScratch privado y FeatureCache (Clear entre períodos), agregando regímenes y meseta 8B.
func RunSweep(ctx context.Context, plan SweepPlan, opts RunOptions) (*SweepResult, error) {
	numCells := len(plan.Grid.ValidCells)
	if numCells == 0 {
		return nil, errors.New("RunSweep: plan sin celdas válidas")
	}

	// Defensa en profundidad: revalidar Holdout Sellado antes de abrir market.db (Invariante 8).
	if err := config.AssertHoldoutSealed(plan.SweepConfig.Window.End.Ms, plan.Holdout.Cutoff.Ms); err != nil {
		return nil, err
	}

	windows, err := BuildWindows(plan.SweepConfig.Window, plan.Holdout, plan.Report.AllRequiredTFs)
	if err != nil {
		return nil, fmt.Errorf("error construyendo ventanas WFO: %w", err)
	}
	if len(windows) == 0 {
		return nil, errors.New("BuildWindows retornó 0 períodos")
	}

	minLoadStartMs := windows[0].LoadStartMs
	maxEndMs := windows[0].EndMs
	for _, w := range windows[1:] {
		if w.LoadStartMs < minLoadStartMs {
			minLoadStartMs = w.LoadStartMs
		}
		if w.EndMs > maxEndMs {
			maxEndMs = w.EndMs
		}
	}
	if err := config.AssertHoldoutSealed(maxEndMs, plan.Holdout.Cutoff.Ms); err != nil {
		return nil, err
	}

	// Cargar SharedDataset 1 sola vez acotado a [minLoadStartMs, maxEndMs) (Refuerzo R3).
	ds := opts.Dataset
	if ds == nil {
		dbPath := opts.MarketDBPath
		if dbPath == "" {
			dbPath = plan.Profile.Paths.MarketDBPath()
		}
		ds, err = LoadSharedDataset(
			ctx, dbPath, plan.Sleeve.Venue, plan.Sleeve.Symbol,
			minLoadStartMs, maxEndMs, plan.Report.AllRequiredTFs,
		)
		if err != nil {
			return nil, err
		}
	}

	base1mData, has1m := ds.ByTF[domain.TF1m]
	dailyNativeMode := false
	var baseData SharedTFData
	if has1m && len(base1mData.Candles) > 0 {
		baseData = base1mData
	} else if d1Data, has1d := ds.ByTF[domain.TF1d]; has1d && len(d1Data.Candles) > 0 {
		dailyNativeMode = true
		baseData = d1Data
	} else {
		return nil, errors.New("SharedDataset no contiene serie base 1m ni serie diaria nativa 1d")
	}
	loadedMinTs := baseData.Candles[0].Timestamp
	loadedMaxTs := baseData.Candles[len(baseData.Candles)-1].Timestamp
	loadedCandles1m := len(baseData.Candles)

	// Precompilar 1 sola vez cada celda válida (aplicando LeverageOverride R7).
	compiledSleeves := make([]*aurumrt.CompiledSleeve, numCells)
	cells := make([]CellSweepResult, numCells)
	for i, cell := range plan.Grid.ValidCells {
		cellSleeve := plan.Sleeve
		if cell.LeverageOverride > 0 {
			cellSleeve.Leverage = cell.LeverageOverride
		}
		cs, err := aurumrt.CompileSleeve(cellSleeve, cell.Overrides)
		if err != nil {
			return nil, fmt.Errorf("error compilando celda #%d: %w", cell.LinearIndex, err)
		}
		if dailyNativeMode && (len(cs.ActiveTFs) != 1 || cs.ActiveTFs[0] != domain.TF1d) {
			return nil, fmt.Errorf("celda #%d requiere timeframes %v pero el dataset es 1d nativo sin velas 1m", cell.LinearIndex, cs.ActiveTFs)
		}
		compiledSleeves[i] = cs
		cells[i] = CellSweepResult{
			Cell:     cell,
			ByWindow: make([]metrics.RunMetrics, len(windows)),
		}
	}

	workers := opts.Workers
	if workers <= 0 {
		workers = plan.SweepConfig.Execution.Workers
	}
	if workers <= 0 {
		workers = runtime.NumCPU()
	}
	if workers < 1 {
		workers = 1
	}
	if workers > numCells {
		workers = numCells
	}

	ledgerCap := plan.SweepConfig.Execution.InitialLedgerCap
	if ledgerCap <= 0 {
		ledgerCap = config.DefaultInitialLedgerCap
	}
	bullTh := plan.SweepConfig.Plateau.BullCAGRThreshold.Value.ToFloat()
	bearTh := plan.SweepConfig.Plateau.BearCAGRThreshold.Value.ToFloat()
	lowFreqMax := float64(plan.SweepConfig.Plateau.LowFreqMaxTradesPerYear)
	if lowFreqMax <= 0 {
		lowFreqMax = metrics.DefaultLowFreqTradesPerYear
	}
	targetMetric := plateau.TargetMetric(plan.SweepConfig.Plateau.TargetMetric.Value)

	featureCache := NewFeatureCache(plan.SweepConfig.Execution.FeatureCacheMaxMB)
	periodMetricsBuf := make([]metrics.RunMetrics, numCells)

	// Orden obligatorio Período-Afuera / Celdas-Adentro (Acuerdo D3).
	for wIdx := range windows {
		if err := ctx.Err(); err != nil {
			return nil, err
		}
		win := windows[wIdx]
		featureCache.Clear()

		// Recortar sub-slices Read-Only por búsqueda binaria exigiendo CloseTime(tfDurMs) <= win.EndMs (Refuerzo R3).
		winByTF := make(map[domain.Timeframe]SharedTFData, len(ds.ByTF))
		for tf, tfData := range ds.ByTF {
			winByTF[tf] = tfData.Slice(win.LoadStartMs, win.EndMs, tf.DurationMs())
		}
		var winBase SharedTFData
		if dailyNativeMode {
			winBase = winByTF[domain.TF1d]
			if len(winBase.Candles) == 0 {
				return nil, fmt.Errorf("período %s sin velas 1d en [%d, %d)", win.WindowID, win.LoadStartMs, win.EndMs)
			}
		} else {
			winBase = winByTF[domain.TF1m]
			if len(winBase.Candles) == 0 {
				return nil, fmt.Errorf("período %s sin velas 1m en [%d, %d)", win.WindowID, win.LoadStartMs, win.EndMs)
			}
		}
		winFunding := sliceFunding(ds.Funding, win.LoadStartMs, win.EndMs)

		bhCAGR, bhMaxDD := metrics.ComputeBuyAndHoldStats(winBase.Candles, win.EvalStartMs, win.EndMs)
		windows[wIdx].BuyAndHoldCAGR = bhCAGR
		windows[wIdx].BuyAndHoldDD = bhMaxDD
		windows[wIdx].Regime = metrics.ClassifyRegime(bhCAGR, bullTh, bearTh)

		firstEvalCandle := findFirstCandleAtOrAfter(winBase.Candles, win.EvalStartMs)
		lastEvalCandle := winBase.Candles[len(winBase.Candles)-1]

		var nextIdx atomic.Int64
		var firstErrMu sync.Mutex
		var firstErr error
		setErr := func(e error) {
			firstErrMu.Lock()
			if firstErr == nil {
				firstErr = e
			}
			firstErrMu.Unlock()
		}
		hasErr := func() bool {
			firstErrMu.Lock()
			defer firstErrMu.Unlock()
			return firstErr != nil
		}

		var wg sync.WaitGroup
		wg.Add(workers)
		for w := 0; w < workers; w++ {
			go func() {
				defer wg.Done()
				scratch := &WorkerScratch{}
				var tl *loop.TradingLoop
				resolved := make(map[string]indicators.IndicatorResult, 16)
				tfCandles := make([][]domain.Candle, 0, len(plan.Report.AllRequiredTFs))

				for {
					if ctx.Err() != nil || hasErr() {
						return
					}
					cIdx := int(nextIdx.Add(1) - 1)
					if cIdx >= numCells {
						return
					}

					compiled := compiledSleeves[cIdx]
					tfCandles = tfCandles[:0]
					for _, tf := range compiled.ActiveTFs {
						tfSlice := winByTF[tf]
						if len(tfSlice.Candles) == 0 {
							setErr(fmt.Errorf("período %s: serie vacía para TF '%s' en celda #%d", win.WindowID, tf, cIdx))
							return
						}
						tfCandles = append(tfCandles, tfSlice.Candles)
					}

					clear(resolved)
					for _, spec := range compiled.FeatureSpecs {
						res, err := featureCache.GetOrCompute(spec, winByTF[spec.Timeframe], scratch)
						if err != nil {
							setErr(fmt.Errorf("período %s celda #%d feature '%s': %w", win.WindowID, cIdx, spec.Name, err))
							return
						}
						resolved[spec.Name] = res
					}

					cfg, err := aurumrt.AssembleConfigOnly(compiled, resolved, func(c *loop.LoopConfig) {
						c.InitialLedgerCap = ledgerCap
						c.EvalStartMs = win.EvalStartMs
					})
					if err != nil {
						setErr(fmt.Errorf("período %s celda #%d AssembleConfigOnly: %w", win.WindowID, cIdx, err))
						return
					}

					if tl == nil {
						tl = loop.NewTradingLoop(cfg, tfCandles, winFunding)
					} else {
						tl.Reset(cfg, tfCandles, winFunding)
					}
					if dailyNativeMode {
						tl.RunDaily(winBase.Candles)
					} else {
						tl.Run(winBase.Candles)
					}

					rm := metrics.ComputeRunMetrics(metrics.ComputeInput{
						InitialCapital:          cfg.InitialCapital,
						Entries:                 tl.Ledger.Entries,
						Samples:                 tl.Sampler.Samples,
						DDTracker:               tl.DDTracker,
						OpenPos:                 tl.CurrentPos,
						Instrument:              cfg.Instrument,
						FirstCandle:             firstEvalCandle,
						LastCandle:              lastEvalCandle,
						BuyAndHoldCAGR:          bhCAGR,
						BuyAndHoldMaxDD:         bhMaxDD,
						HasBuyAndHold:           true,
						EvalStartMs:             win.EvalStartMs,
						EvalEndMs:               win.EndMs,
						LowFreqMaxTradesPerYear: lowFreqMax,
						BullCAGRThreshold:       bullTh,
						BearCAGRThreshold:       bearTh,
					})
					// Escritura lock-free indexada por LinearIndex (0 contención, 100% determinista).
					cells[cIdx].ByWindow[wIdx] = rm
				}
			}()
		}
		wg.Wait()
		if firstErr != nil {
			return nil, firstErr
		}

		// Paso 2 de DeflatedSharpe transversal sobre las M celdas del período (Acuerdo M4).
		for i := 0; i < numCells; i++ {
			periodMetricsBuf[i] = cells[i].ByWindow[wIdx]
		}
		metrics.ApplyDeflatedSharpe(periodMetricsBuf)
		for i := 0; i < numCells; i++ {
			cells[i].ByWindow[wIdx].DeflatedSharpe = periodMetricsBuf[i].DeflatedSharpe
		}
	}

	// Agregación por régimen (ISGlobal, ISBull, ISBear, ISLateral, OOSGlobal) y ProfileTag global IS (R5).
	const yearInMs = 365.25 * float64(metrics.DayInMs)
	plateauInputs := make([]plateau.CellInput, numCells)

	for i := range cells {
		c := &cells[i]
		c.ISGlobal = aggregateRegimeBucket(windows, c.ByWindow, "IS", "", targetMetric)
		c.ISBull = aggregateRegimeBucket(windows, c.ByWindow, "IS", domain.RegimeBull, targetMetric)
		c.ISBear = aggregateRegimeBucket(windows, c.ByWindow, "IS", domain.RegimeBear, targetMetric)
		c.ISLateral = aggregateRegimeBucket(windows, c.ByWindow, "IS", domain.RegimeLateral, targetMetric)
		c.OOSGlobal = aggregateRegimeBucket(windows, c.ByWindow, "OOS", "", targetMetric)

		var totalISTrades int
		var anyISOpen bool
		var totalISEvalMs int64
		var sumExp, sumWR, sumPayoff float64
		var isCount int
		hasher := sha256.New()

		for wIdx, w := range windows {
			if w.Kind != "IS" {
				continue
			}
			rm := c.ByWindow[wIdx]
			isCount++
			totalISTrades += rm.TotalTrades
			if rm.OpenAtEnd {
				anyISOpen = true
			}
			totalISEvalMs += w.EndMs.Sub(w.EvalStartMs)
			sumExp += rm.ExposurePct
			sumWR += rm.WinRate
			sumPayoff += rm.Payoff
			_, _ = hasher.Write([]byte(rm.TradesHash))
		}

		var globalTPY, avgExp, avgWR, avgPayoff float64
		if totalISEvalMs > 0 {
			globalTPY = float64(totalISTrades) * (yearInMs / float64(totalISEvalMs))
		}
		if isCount > 0 {
			fN := float64(isCount)
			avgExp = sumExp / fN
			avgWR = sumWR / fN
			avgPayoff = sumPayoff / fN
		}
		c.ProfileTag = metrics.ClassifyStrategyProfile(
			totalISTrades, anyISOpen, globalTPY, avgExp, avgWR, avgPayoff, lowFreqMax,
		)

		plateauInputs[i] = plateau.CellInput{
			LinearIndex:    c.Cell.LinearIndex,
			Coords:         c.Cell.Coords,
			CenterScore:    c.ISGlobal.MedianScore,
			EffectiveMaxDD: c.ISGlobal.WorstMaxDD,
			TotalTrades:    totalISTrades,
			TradesHash:     hex.EncodeToString(hasher.Sum(nil)),
		}
	}

	// Asignar rankings deterministas (1..N) dentro de cada bucket de régimen.
	assignBucketRanks(cells, func(c *CellSweepResult) *RegimeBucketStats { return &c.ISGlobal })
	assignBucketRanks(cells, func(c *CellSweepResult) *RegimeBucketStats { return &c.ISBull })
	assignBucketRanks(cells, func(c *CellSweepResult) *RegimeBucketStats { return &c.ISBear })
	assignBucketRanks(cells, func(c *CellSweepResult) *RegimeBucketStats { return &c.ISLateral })
	assignBucketRanks(cells, func(c *CellSweepResult) *RegimeBucketStats { return &c.OOSGlobal })

	// Evaluar meseta ortogonal Opción 8B alimentada con ISGlobal (0 descartes, C8).
	gridAxes := make([]plateau.GridAxis, len(plan.Grid.VariableAxes))
	for d, ax := range plan.Grid.VariableAxes {
		gridAxes[d] = plateau.GridAxis{
			Name:          ax.Name,
			Size:          len(ax.Values),
			IsCategorical: ax.ParamType == config.ParamTypeBool,
		}
	}
	pCfg := plateau.PlateauConfig{
		TargetMetric:            targetMetric,
		MinTrades:               plan.SweepConfig.Plateau.MinTrades,
		LowFreqMaxTradesPerYear: lowFreqMax,
		MaxDDLimit:              plan.SweepConfig.Plateau.MaxDDLimit.Value.ToFloat(),
		PlateauFraction:         plan.SweepConfig.Plateau.PlateauFraction.Value.ToFloat(),
		RejectCorners:           plan.SweepConfig.Plateau.RejectCorners,
	}
	pRes := plateau.EvaluatePlateau(gridAxes, plateauInputs, pCfg)
	for i := range cells {
		cells[i].Plateau = pRes.Stats[i]
	}

	return &SweepResult{
		Plan:            plan,
		Windows:         windows,
		Cells:           cells,
		InertAxes:       pRes.InertAxes,
		LoadedMinTs:     loadedMinTs,
		LoadedMaxTs:     loadedMaxTs,
		LoadedCandles1m: loadedCandles1m,
		CacheStats:      featureCache.Stats(),
	}, nil
}

func sliceFunding(events []domain.FundingEvent, loadStartMs, endMs domain.Timestamp) []domain.FundingEvent {
	if len(events) == 0 {
		return nil
	}
	lo := sort.Search(len(events), func(i int) bool {
		return events[i].FundingTimeMs >= loadStartMs
	})
	hi := sort.Search(len(events), func(i int) bool {
		return events[i].FundingTimeMs > endMs
	})
	if lo >= hi {
		return nil
	}
	return events[lo:hi]
}

func findFirstCandleAtOrAfter(candles []domain.Candle, ts domain.Timestamp) domain.Candle {
	if len(candles) == 0 {
		return domain.Candle{}
	}
	idx := sort.Search(len(candles), func(i int) bool {
		return candles[i].Timestamp >= ts
	})
	if idx < len(candles) {
		return candles[idx]
	}
	return candles[0]
}

func aggregateRegimeBucket(
	windows []WindowMeta,
	byWin []metrics.RunMetrics,
	kind string,
	regime domain.MarketRegime,
	target plateau.TargetMetric,
) RegimeBucketStats {
	var stats RegimeBucketStats
	scores := make([]float64, 0, len(windows))
	cagrs := make([]float64, 0, len(windows))

	for i, w := range windows {
		if w.Kind != kind {
			continue
		}
		if regime != "" && w.Regime != regime {
			continue
		}
		rm := byWin[i]
		stats.PeriodsCount++
		if rm.TotalTrades > 0 || rm.OpenAtEnd {
			stats.ActivePeriods++
		}
		if rm.TotalReturnPct > 0 {
			stats.PositiveCount++
		}
		if rm.EffectiveMaxDD > stats.WorstMaxDD {
			stats.WorstMaxDD = rm.EffectiveMaxDD
		}
		scores = append(scores, plateau.ExtractMetricScore(rm, target))
		cagrs = append(cagrs, rm.CAGR)
	}

	if stats.PeriodsCount > 0 {
		stats.MedianScore = medianFloatSlice(scores)
		stats.MedianCAGR = medianFloatSlice(cagrs)
	}
	return stats
}

func assignBucketRanks(cells []CellSweepResult, pick func(*CellSweepResult) *RegimeBucketStats) {
	if len(cells) == 0 {
		return
	}
	if pick(&cells[0]).PeriodsCount == 0 {
		return
	}
	order := make([]int, len(cells))
	for i := range order {
		order[i] = i
	}
	sort.Slice(order, func(a, b int) bool {
		ba := pick(&cells[order[a]])
		bb := pick(&cells[order[b]])
		if ba.MedianScore != bb.MedianScore {
			return ba.MedianScore > bb.MedianScore
		}
		if ba.MedianCAGR != bb.MedianCAGR {
			return ba.MedianCAGR > bb.MedianCAGR
		}
		return cells[order[a]].Cell.LinearIndex < cells[order[b]].Cell.LinearIndex
	})
	for rankIdx, cellIdx := range order {
		pick(&cells[cellIdx]).Rank = rankIdx + 1
	}
}

func medianFloatSlice(vals []float64) float64 {
	n := len(vals)
	if n == 0 {
		return 0
	}
	sort.Float64s(vals)
	mid := n / 2
	if n%2 == 1 {
		return vals[mid]
	}
	return 0.5 * (vals[mid-1] + vals[mid])
}
