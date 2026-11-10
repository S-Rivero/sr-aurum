package rules

import "sr-aurum/pkg/indicators"

// Operand representa un enchufe universal de una regla: puede ser una línea pre-resuelta del FeatureStore
// en un timeframe específico (TFSlot) o una constante escalar fija (cuando Result.Values == nil).
type Operand struct {
	Result   indicators.IndicatorResult
	TFSlot   int
	Constant float64
}

// NewSeriesOperand crea un Operand conectado a un IndicatorResult del slot de timeframe tfSlot.
func NewSeriesOperand(res indicators.IndicatorResult, tfSlot int) Operand {
	return Operand{Result: res, TFSlot: tfSlot}
}

// NewConstOperand crea un Operand de valor escalar constante (ej. 70.0 para RSI > 70).
func NewConstOperand(val float64) Operand {
	return Operand{Constant: val}
}

// ValueAt obtiene el valor del operando en el índice cerrado actual más lag (ej. lag=0 actual, lag=-1 barra previa).
// Si es una constante, devuelve Constant. Si es una serie y el índice está fuera de rango o < Offset, devuelve math.NaN().
func (op Operand) ValueAt(closedBarIdx []int, lag int) float64 {
	// TODO: implementar en T18
	return 0
}

// Rule define cualquier condición booleana evaluable sin alocaciones sobre los índices cerrados de cada timeframe.
type Rule interface {
	Eval(closedBarIdx []int) bool
}

func GreaterThan(a, b Operand) Rule { return nil }
func LessThan(a, b Operand) Rule    { return nil }
func CrossAbove(a, b Operand) Rule  { return nil }
func CrossBelow(a, b Operand) Rule  { return nil }
func And(rules ...Rule) Rule        { return nil }
func Or(rules ...Rule) Rule         { return nil }
func Not(r Rule) Rule               { return nil }
