package sweeper

import (
	"fmt"
	"math"
	"runtime"
	"sort"

	"sr-aurum/internal/config"
	aurumrt "sr-aurum/internal/runtime"
	"sr-aurum/pkg/domain"
	"sr-aurum/pkg/indicators"
)

// PlanOptions parametriza la ejecución del Dry-Run determinista previo a abrir data/market.db.
type PlanOptions struct {
	Paths        config.Paths
	CallerUserID string
	SweepPath    string
	SweepID      string
}

// DryRunReport resume la planificación completa del sweep, unión de timeframes y estimación de RAM sin abrir market.db.
type DryRunReport struct {
	SweepID               string
	BruteCombinations     int64
	FilteredOut           int64
	ValidCombinations     int64
	MaxCombinations       int64
	Windows               []WindowMeta
	AllRequiredTFs        []domain.Timeframe
	UniqueFeaturesByTF    map[domain.Timeframe][]indicators.FeatureSpec
	TotalUniqueFeatures   int
	EstimatedCandlesRAMMB float64
	EstimatedCacheRAMMB   float64
	EstimatedLedgersRAMMB float64
	FeatureCacheMaxMB     int
	CacheExceedsBudget    bool
	Warnings              []string
}

// SweepPlan agrupa la configuración validada, el perfil resuelto con ventana D5, la grilla y el reporte Dry-Run.
type SweepPlan struct {
	SweepConfig config.SweepConfigYAML
	Holdout     config.HoldoutConfig
	Profile     config.ResolvedProfile
	Sleeve      config.ResolvedSleeve
	Grid        GridPlan
	Report      DryRunReport
}

// PlanSweep ejecuta la validación integral del sweep sin abrir market.db: verifica el sello de holdout,
// resuelve el perfil e instrumento en ventana D5 (Acuerdo C4), valida params/leverage/D6 y genera DryRunReport.
func PlanSweep(opts PlanOptions) (SweepPlan, error) {
	paths := opts.Paths
	if paths.ConfigDir == "" && paths.DataDir == "" {
		paths = config.ResolvePaths()
	}

	// 1. Cargar y confinar holdout.yaml (Invariante 8 y seguridad anti-traversal).
	holdoutConfined, err := config.ConfinePathWithinDir(paths.ConfigDir, paths.HoldoutPath())
	if err != nil {
		return SweepPlan{}, fmt.Errorf("error confinando holdout.yaml: %w", err)
	}
	holdout, err := config.LoadHoldout(holdoutConfined)
	if err != nil {
		return SweepPlan{}, err
	}

	// 2. Cargar sweep YAML (por ruta explícita o por sweep_id confinado en SweepsDir).
	var sweepCfg config.SweepConfigYAML
	if opts.SweepPath != "" {
		sweepCfg, err = config.LoadSweepConfig(opts.SweepPath)
	} else {
		sweepCfg, err = config.LoadSweepConfigByID(paths, opts.SweepID)
	}
	if err != nil {
		return SweepPlan{}, err
	}

	// 3. Verificar Holdout Sellado ANTES de resolver perfiles o abrir market.db (Invariante 8).
	if err := config.AssertHoldoutSealed(sweepCfg.Window.End.Ms, holdout.Cutoff.Ms); err != nil {
		return SweepPlan{}, err
	}

	// 4. Calcular minLoadStartMs inicial para resolver el instrumento en ventana D5 (Acuerdo C4).
	const dayMs = 24 * 60 * domain.MinuteInMs
	warmupMs := int64(sweepCfg.Window.WarmupDays) * dayMs
	rawLoadStart := sweepCfg.Window.Start.Ms.Add(-warmupMs)
	initialTFs := extractCandidateTimeframes(sweepCfg.Params)
	minLoadStartMs := domain.FloorToCoarsestBucket(rawLoadStart, initialTFs...)

	profilePtr, err := config.LoadAndResolveProfile(config.LoadOptions{
		CallerUserID:          opts.CallerUserID,
		ActiveProfileOverride: sweepCfg.ProfileRef.Value,
		ConfigDirOverride:     paths.ConfigDir,
		StartMs:               minLoadStartMs,
		EndMs:                 sweepCfg.Window.End.Ms,
	})
	if err != nil {
		return SweepPlan{}, fmt.Errorf("error resolviendo perfil '%s' para ventana D5: %w", sweepCfg.ProfileRef.Value, err)
	}

	sleeve, err := findSleeveByID(*profilePtr, sweepCfg.SleeveID.Value)
	if err != nil {
		return SweepPlan{}, err
	}

	// 5. Construir grilla validada (claves en tpl.Params + leverage R7, comillas D2, orden M2, filtros 1e-8 y tope D6).
	grid, err := BuildGrid(sweepCfg, sleeve)
	if err != nil {
		return SweepPlan{}, err
	}

	// 6. Recolectar unión ordenada de timeframes y catálogo de features únicas por TF.
	tfSet := map[domain.Timeframe]struct{}{
		domain.TF1m:           {},
		sleeve.SampleInterval: {},
	}
	type featDedupeKey struct {
		tf           domain.Timeframe
		kind         indicators.IndicatorKind
		period       int
		stochKSlow   int
		stochDPeriod int
		fastPeriod   int
		slowPeriod   int
		sigPeriod    int
		multBits     uint64
		stepBits     uint64
		maxStepBits  uint64
	}
	seenFeats := make(map[featDedupeKey]struct{})
	uniqueByTF := make(map[domain.Timeframe][]indicators.FeatureSpec)
	totalUniqueFeats := 0

	for _, cell := range grid.ValidCells {
		cellSleeve := sleeve
		if cell.LeverageOverride > 0 {
			cellSleeve.Leverage = cell.LeverageOverride
		}
		compiled, err := aurumrt.CompileSleeve(cellSleeve, cell.Overrides)
		if err != nil {
			return SweepPlan{}, fmt.Errorf("error compilando celda #%d en Dry-Run: %w", cell.LinearIndex, err)
		}
		for _, tf := range compiled.ActiveTFs {
			tfSet[tf] = struct{}{}
		}
		for _, fs := range compiled.FeatureSpecs {
			k := featDedupeKey{
				tf:           fs.Timeframe,
				kind:         fs.Kind,
				period:       fs.Period,
				stochKSlow:   fs.StochKSlow,
				stochDPeriod: fs.StochDPeriod,
				fastPeriod:   fs.FastPeriod,
				slowPeriod:   fs.SlowPeriod,
				sigPeriod:    fs.SigPeriod,
				multBits:     math.Float64bits(fs.Mult),
				stepBits:     math.Float64bits(fs.Step),
				maxStepBits:  math.Float64bits(fs.MaxStep),
			}
			if _, exists := seenFeats[k]; !exists {
				seenFeats[k] = struct{}{}
				uniqueByTF[fs.Timeframe] = append(uniqueByTF[fs.Timeframe], fs)
				totalUniqueFeats++
			}
		}
	}

	allRequiredTFs := make([]domain.Timeframe, 0, len(tfSet))
	for tf := range tfSet {
		allRequiredTFs = append(allRequiredTFs, tf)
	}
	sort.Slice(allRequiredTFs, func(i, j int) bool {
		return allRequiredTFs[i].DurationMs() < allRequiredTFs[j].DurationMs()
	})

	// Defensa en profundidad D5: si el bucket más grueso final (incluyendo SampleInterval/template defaults)
	// desplazó LoadStartMs hacia atrás, revalidar la ventana en instruments.yaml.
	exactLoadStartMs := domain.FloorToCoarsestBucket(rawLoadStart, allRequiredTFs...)
	if exactLoadStartMs < minLoadStartMs {
		profilePtr, err = config.LoadAndResolveProfile(config.LoadOptions{
			CallerUserID:          opts.CallerUserID,
			ActiveProfileOverride: sweepCfg.ProfileRef.Value,
			ConfigDirOverride:     paths.ConfigDir,
			StartMs:               exactLoadStartMs,
			EndMs:                 sweepCfg.Window.End.Ms,
		})
		if err != nil {
			return SweepPlan{}, fmt.Errorf("error validando ventana D5 alineada a %v: %w", allRequiredTFs, err)
		}
		sleeve, err = findSleeveByID(*profilePtr, sweepCfg.SleeveID.Value)
		if err != nil {
			return SweepPlan{}, err
		}
	}

	// 7. Estimar memoria RAM sin abrir market.db.
	totalSpanMs := sweepCfg.Window.End.Ms.Sub(exactLoadStartMs)
	if totalSpanMs < 0 {
		totalSpanMs = 0
	}
	var candlesBytes float64
	var cacheBytes float64
	for _, tf := range allRequiredTFs {
		dur := tf.DurationMs()
		if dur <= 0 {
			continue
		}
		bars := float64(totalSpanMs / dur)
		// Candle (64 B aprox) + H/L/C float64 (24 B) = 88 B por barra
		candlesBytes += bars * 88.0
		// Cada feature única en caché ocupa 8 B por barra (float64)
		cacheBytes += bars * 8.0 * float64(len(uniqueByTF[tf]))
	}

	workers := sweepCfg.Execution.Workers
	if workers <= 0 {
		workers = runtime.NumCPU()
	}
	ledgerCap := sweepCfg.Execution.InitialLedgerCap
	if ledgerCap <= 0 {
		ledgerCap = config.DefaultInitialLedgerCap
	}
	// JournalEntry = 64 bytes exactos por asiento
	ledgersBytes := float64(workers) * float64(ledgerCap) * 64.0

	const mib = 1024.0 * 1024.0
	estCandlesMB := candlesBytes / mib
	estCacheMB := cacheBytes / mib
	estLedgersMB := ledgersBytes / mib

	cacheBudgetMB := sweepCfg.Execution.FeatureCacheMaxMB
	if cacheBudgetMB <= 0 {
		cacheBudgetMB = config.DefaultFeatureCacheMaxMB
	}
	exceedsBudget := estCacheMB > float64(cacheBudgetMB)
	var warnings []string
	if exceedsBudget {
		warnings = append(warnings, fmt.Sprintf("caché estimada (%.2f MiB) supera feature_cache_max_mb (%d MiB); se activará evicción LRU", estCacheMB, cacheBudgetMB))
	}

	report := DryRunReport{
		SweepID:               sweepCfg.SweepID.Value,
		BruteCombinations:     grid.BruteCombinations,
		FilteredOut:           grid.FilteredOut,
		ValidCombinations:     int64(len(grid.ValidCells)),
		MaxCombinations:       sweepCfg.MaxCombinations,
		AllRequiredTFs:        allRequiredTFs,
		UniqueFeaturesByTF:    uniqueByTF,
		TotalUniqueFeatures:   totalUniqueFeats,
		EstimatedCandlesRAMMB: estCandlesMB,
		EstimatedCacheRAMMB:   estCacheMB,
		EstimatedLedgersRAMMB: estLedgersMB,
		FeatureCacheMaxMB:     cacheBudgetMB,
		CacheExceedsBudget:    exceedsBudget,
		Warnings:              warnings,
	}

	return SweepPlan{
		SweepConfig: sweepCfg,
		Holdout:     holdout,
		Profile:     *profilePtr,
		Sleeve:      sleeve,
		Grid:        grid,
		Report:      report,
	}, nil
}

func findSleeveByID(profile config.ResolvedProfile, sleeveID string) (config.ResolvedSleeve, error) {
	for _, sl := range profile.Sleeves {
		if sl.SleeveID == sleeveID {
			return sl, nil
		}
	}
	return config.ResolvedSleeve{}, fmt.Errorf("sleeve_id '%s' no encontrado en perfil '%s'", sleeveID, profile.ActiveProfile)
}

func extractCandidateTimeframes(params map[string]config.SweepParamSpecYAML) []domain.Timeframe {
	seen := make(map[domain.Timeframe]struct{})
	addIfTF := func(raw config.RawScalar) {
		if raw.Present && raw.Tag == "!!str" {
			if tf, err := domain.ParseTimeframe(raw.Value); err == nil {
				seen[tf] = struct{}{}
			}
		}
	}
	for _, spec := range params {
		switch spec.Kind {
		case config.SweepParamFixed:
			addIfTF(spec.Fixed)
		case config.SweepParamList:
			for _, item := range spec.List {
				addIfTF(item)
			}
		}
	}
	out := make([]domain.Timeframe, 0, len(seen))
	for tf := range seen {
		out = append(out, tf)
	}
	return out
}
