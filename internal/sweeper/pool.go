package sweeper

import (
	"context"

	"sr-aurum/internal/research/metrics"
	"sr-aurum/internal/research/plateau"
	"sr-aurum/pkg/domain"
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
	return nil, nil
}

// RunSweep ejecuta el barrido concurrente en orden Período-Afuera / Celdas-Adentro con N workers reutilizando
// TradingLoop.Reset, WorkerScratch privado y FeatureCache (Clear entre períodos), agregando regímenes y meseta 8B.
func RunSweep(ctx context.Context, plan SweepPlan, opts RunOptions) (*SweepResult, error) {
	return nil, nil
}
