package plateau

import (
	"math"
	"sort"
	"strconv"
	"strings"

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
	switch target {
	case MetricCalmar:
		return m.Calmar
	case MetricSortino:
		return m.Sortino
	case MetricSharpe:
		return m.Sharpe
	case MetricExcessCAGR:
		return m.ExcessCAGR
	case MetricProfitFactor:
		return m.ProfitFactor
	default:
		return m.Sortino
	}
}

// DetectInertAxes identifica qué ejes continuos son inertes (todos los pares de vecinas ortogonales ±1 existentes
// comparten idéntico TradesHash). Los ejes categóricos/booleanos no se marcan como ejes continuos activos.
func DetectInertAxes(axes []GridAxis, cells []CellInput) []bool {
	inert := make([]bool, len(axes))
	if len(axes) == 0 || len(cells) == 0 {
		return inert
	}

	coordMap := make(map[string]int, len(cells))
	for i, c := range cells {
		coordMap[coordKey(c.Coords)] = i
	}

	probe := make([]int, len(axes))
	for d, ax := range axes {
		if ax.IsCategorical || ax.Size < 2 {
			continue
		}
		pairsFound := 0
		allSame := true
		for _, c := range cells {
			if len(c.Coords) != len(axes) || c.Coords[d]+1 >= ax.Size {
				continue
			}
			copy(probe, c.Coords)
			probe[d]++
			nIdx, ok := coordMap[coordKey(probe)]
			if !ok {
				continue
			}
			pairsFound++
			if c.TradesHash != cells[nIdx].TradesHash {
				allSame = false
				break
			}
		}
		if pairsFound > 0 && allSame {
			inert[d] = true
		}
	}

	return inert
}

// EvaluatePlateau evalúa la robustez en meseta ortogonal (Opción 8B, Invariante 7) devolviendo estadísticas para el
// 100% de las celdas recibidas sin descartes in-run, excluyendo celdas podadas [X] de ExistingNeighbors.
func EvaluatePlateau(axes []GridAxis, cells []CellInput, cfg PlateauConfig) PlateauResult {
	stats := make([]CellPlateauStats, len(cells))
	if len(cells) == 0 {
		return PlateauResult{Stats: stats}
	}

	inertFlags := DetectInertAxes(axes, cells)
	var inertNames []string
	var activeContAxes []int
	var allContAxes []int

	for d, ax := range axes {
		if ax.IsCategorical || ax.Size < 2 {
			continue
		}
		allContAxes = append(allContAxes, d)
		if inertFlags[d] {
			inertNames = append(inertNames, ax.Name)
		} else {
			activeContAxes = append(activeContAxes, d)
		}
	}
	// Fallback (§3.7): si todos los ejes continuos resultaran inertes, conservar todos los ejes continuos.
	if len(activeContAxes) == 0 && len(allContAxes) > 0 {
		activeContAxes = allContAxes
	}

	maxOrtho := 2 * len(activeContAxes)
	coordMap := make(map[string]int, len(cells))
	for i, c := range cells {
		coordMap[coordKey(c.Coords)] = i
	}

	probe := make([]int, len(axes))
	scoresBuf := make([]float64, 0, maxOrtho)

	for i, c := range cells {
		st := CellPlateauStats{
			CenterScore:       c.CenterScore,
			MaxOrthoNeighbors: maxOrtho,
		}

		// Determinar IsCorner y DistanceToMiddle sobre los ejes continuos activos.
		if len(activeContAxes) > 0 && len(c.Coords) == len(axes) {
			isCorner := true
			var distSq float64
			for _, d := range activeContAxes {
				pos := c.Coords[d]
				last := axes[d].Size - 1
				if pos != 0 && pos != last {
					isCorner = false
				}
				norm := float64(pos) / float64(last)
				diff := norm - 0.5
				distSq += diff * diff
			}
			st.IsCorner = isCorner
			st.DistanceToMiddle = math.Sqrt(distSq)
		}

		// Recolectar vecinas ortogonales ±1 únicamente en ejes continuos activos (los ejes bool permanecen fijos).
		scoresBuf = scoresBuf[:0]
		validNeighbors := 0
		if len(c.Coords) == len(axes) {
			for _, d := range activeContAxes {
				for _, delta := range []int{-1, 1} {
					next := c.Coords[d] + delta
					if next < 0 || next >= axes[d].Size {
						continue
					}
					copy(probe, c.Coords)
					probe[d] = next
					nIdx, ok := coordMap[coordKey(probe)]
					if !ok {
						// Celda podada [X] por constraints/filters: NO cuenta como vecina existente ni fallida.
						continue
					}
					nb := cells[nIdx]
					scoresBuf = append(scoresBuf, nb.CenterScore)

					ddOK := cfg.MaxDDLimit <= 0 || nb.EffectiveMaxDD <= cfg.MaxDDLimit
					scoreOK := c.CenterScore > 0 && nb.CenterScore >= cfg.PlateauFraction*c.CenterScore
					if ddOK && scoreOK {
						validNeighbors++
					}
				}
			}
		}

		st.ExistingNeighbors = len(scoresBuf)
		st.ValidNeighbors = validNeighbors

		if maxOrtho == 0 {
			st.NeighborCoverage = 1.0
			st.NeighborhoodMedian = c.CenterScore
			st.PenalizedPlateauScore = c.CenterScore
		} else {
			st.NeighborCoverage = float64(st.ExistingNeighbors) / float64(maxOrtho)
			if st.ExistingNeighbors == 0 {
				st.NeighborhoodMedian = 0
				st.PenalizedPlateauScore = 0
			} else {
				st.NeighborhoodMedian = medianFloat64(scoresBuf)
				if st.NeighborhoodMedian > 0 {
					// Opción 8B: penalización progresiva por cobertura vecinal real.
					st.PenalizedPlateauScore = st.NeighborhoodMedian * (0.5 + 0.5*st.NeighborCoverage)
				} else {
					st.PenalizedPlateauScore = st.NeighborhoodMedian
				}
			}
		}

		okCenter := c.CenterScore > 0
		okTrades := c.TotalTrades >= cfg.MinTrades
		okDD := cfg.MaxDDLimit <= 0 || c.EffectiveMaxDD <= cfg.MaxDDLimit
		okCorner := !cfg.RejectCorners || !st.IsCorner
		okNeighbors := true
		if maxOrtho > 0 {
			okNeighbors = st.ExistingNeighbors > 0 && st.ValidNeighbors >= requiredNeighbors(st.ExistingNeighbors)
		}
		st.PassedPlateau = okCenter && okTrades && okDD && okCorner && okNeighbors

		stats[i] = st
	}

	return PlateauResult{
		Stats:     stats,
		InertAxes: inertNames,
	}
}

func requiredNeighbors(existing int) int {
	if existing <= 0 {
		return 1
	}
	req := (existing + 1) / 2
	if req < 1 {
		req = 1
	}
	return req
}

func coordKey(coords []int) string {
	if len(coords) == 0 {
		return ""
	}
	var sb strings.Builder
	for i, c := range coords {
		if i > 0 {
			sb.WriteByte(',')
		}
		sb.WriteString(strconv.Itoa(c))
	}
	return sb.String()
}

func medianFloat64(vals []float64) float64 {
	n := len(vals)
	if n == 0 {
		return 0
	}
	tmp := make([]float64, n)
	copy(tmp, vals)
	sort.Float64s(tmp)
	mid := n / 2
	if n%2 == 1 {
		return tmp[mid]
	}
	return 0.5 * (tmp[mid-1] + tmp[mid])
}
