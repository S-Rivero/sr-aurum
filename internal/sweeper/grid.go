package sweeper

import (
	"sr-aurum/internal/config"
)

// FilterOp identifica el operador relacional soportado en filtros de parámetros del sweep.
type FilterOp string

// Operadores relacionales exactos (punto fijo 1e-8 / 128 bits, sin float64) soportados en filters:.
const (
	FilterLT       FilterOp = "lt"
	FilterLTE      FilterOp = "lte"
	FilterGT       FilterOp = "gt"
	FilterGTE      FilterOp = "gte"
	FilterEQ       FilterOp = "eq"
	FilterNEQ      FilterOp = "neq"
	FilterRatioGTE FilterOp = "ratio_gte"
	FilterRatioLTE FilterOp = "ratio_lte"
	FilterDiffGTE  FilterOp = "diff_gte"
)

// ExpandedAxis representa un eje de búsqueda validado, deduplicado y ordenado ascendentemente (Acuerdo M2).
type ExpandedAxis struct {
	Name        string
	ParamType   string
	Values      []config.RawScalar
	AffectsTech bool
}

// GridCell representa una celda puntual del producto cartesiano de ejes variables y fijos del sweep.
type GridCell struct {
	LinearIndex      int64
	Coords           []int
	Overrides        map[string]config.RawScalar
	LeverageOverride int64
}

// GridPlan concentra los ejes expandidos, los overrides fijos y el conjunto determinista de celdas válidas.
type GridPlan struct {
	VariableAxes      []ExpandedAxis
	FixedOverrides    map[string]config.RawScalar
	FixedLeverage     int64
	BruteCombinations int64
	FilteredOut       int64
	ValidCells        []GridCell
}

// ExpandAxes valida las claves de params: contra la plantilla y "leverage" (R7), aplica las reglas D2 de comillas,
// expande rangos sin drift binario y ordena ascendentemente/deduplica cada eje con AffectsTech afuera y riesgo adentro.
func ExpandAxes(sweep config.SweepConfigYAML, sleeve config.ResolvedSleeve) ([]ExpandedAxis, map[string]config.RawScalar, int64, error) {
	return nil, nil, 0, nil
}

// EvaluateFilters evalúa constraints de plantilla y filtros explícitos del sweep en punto fijo 1e-8 (sin float64).
// Retorna true si la combinación satisface todas las restricciones.
func EvaluateFilters(overrides map[string]config.RawScalar, tpl config.StrategyTemplate, filters []config.SweepFilterYAML) (bool, error) {
	return false, nil
}

// BuildGrid construye el producto cartesiano de ejes variables, aplica constraints/filters y tope SL Acuerdo D6,
// y respeta max_combinations y on_constraint_violation ("error" | "skip").
func BuildGrid(sweep config.SweepConfigYAML, sleeve config.ResolvedSleeve) (GridPlan, error) {
	return GridPlan{}, nil
}
