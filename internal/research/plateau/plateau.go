package plateau

import (
	"sr-aurum/internal/research/metrics"
)

// TargetMetric identifica la métrica objetivo utilizada para evaluar mesetas ortogonales y rankings del sweep.
type TargetMetric string

// Métricas objetivo soportadas para evaluación espacial de mesetas (Invariante 7).
const (
	MetricCalmar       TargetMetric = "calmar"
	MetricSortino      TargetMetric = "sortino"
	MetricSharpe       TargetMetric = "sharpe"
	MetricExcessCAGR   TargetMetric = "excess_cagr"
	MetricProfitFactor TargetMetric = "profit_factor"
)

// PlateauConfig parametriza la evaluación espacial de vecindad ortogonal sin descarte in-run (Opción 8B).
type PlateauConfig struct {
	TargetMetric            TargetMetric
	MinTrades               int
	LowFreqMaxTradesPerYear float64
	MaxDDLimit              float64
	PlateauFraction         float64
	RejectCorners           bool
}

// GridAxis describe un eje variable de la grilla (tamaño y si es categórico/booleano) sin romper el DAG de paquetes.
type GridAxis struct {
	Name          string
	Size          int
	IsCategorical bool
}

// CellInput concentra las coordenadas y métricas resumidas de una celda válida para evaluar su meseta ortogonal.
type CellInput struct {
	LinearIndex    int64
	Coords         []int
	CenterScore    float64
	EffectiveMaxDD float64
	TotalTrades    int
	TradesHash     string
}

// CellPlateauStats almacena las métricas espaciales de vecindad ortogonal de 1 celda bajo la Opción 8B (Invariante 7).
type CellPlateauStats struct {
	CenterScore           float64
	NeighborhoodMedian    float64
	ExistingNeighbors     int
	MaxOrthoNeighbors     int
	ValidNeighbors        int
	NeighborCoverage      float64
	PenalizedPlateauScore float64
	DistanceToMiddle      float64
	IsCorner              bool
	PassedPlateau         bool
}

// PlateauResult agrupa las estadísticas de meseta del 100% de las celdas (0 descartes, C8) y los ejes inertes detectados.
type PlateauResult struct {
	Stats     []CellPlateauStats
	InertAxes []string
}

// ExtractMetricScore extrae de RunMetrics el valor numérico correspondiente a la métrica objetivo configurada.
func ExtractMetricScore(m metrics.RunMetrics, target TargetMetric) float64 {
	return 0
}

// DetectInertAxes identifica qué ejes continuos son inertes (todos los pares de vecinas ortogonales ±1 existentes
// comparten idéntico TradesHash). Los ejes categóricos/booleanos no se marcan como ejes continuos activos.
func DetectInertAxes(axes []GridAxis, cells []CellInput) []bool {
	return nil
}

// EvaluatePlateau evalúa la robustez en meseta ortogonal (Opción 8B, Invariante 7) devolviendo estadísticas para el
// 100% de las celdas recibidas sin descartes in-run, excluyendo celdas podadas [X] de ExistingNeighbors.
func EvaluatePlateau(axes []GridAxis, cells []CellInput, cfg PlateauConfig) PlateauResult {
	return PlateauResult{}
}
