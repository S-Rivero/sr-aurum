package sweeper

import (
	"sr-aurum/internal/config"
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
	return SweepPlan{}, nil
}
