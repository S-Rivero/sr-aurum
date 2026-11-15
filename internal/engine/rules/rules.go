package rules

import (
	"math"
	"sr-aurum/pkg/indicators"
)

// Operand representa un operando de regla booleana: una serie de indicador en un TFSlot o una constante escalar.
type Operand struct {
	Result   indicators.IndicatorResult
	TFSlot   int
	Constant float64
}

// NewSeriesOperand crea un operando enlazado a una serie de indicador y su índice de slot en HistoricalClock.
func NewSeriesOperand(res indicators.IndicatorResult, tfSlot int) Operand {
	return Operand{Result: res, TFSlot: tfSlot}
}

// NewConstOperand crea un operando escalar constante para comparar contra indicadores o umbrales.
func NewConstOperand(val float64) Operand {
	return Operand{Constant: val}
}

// ValueAt evalúa el operando en closedBarIdx[TFSlot] + lag; retorna math.NaN() si el slot o el índice no son válidos.
func (op Operand) ValueAt(closedBarIdx []int, lag int) float64 {
	if op.Result.Values == nil {
		return op.Constant
	}
	if op.TFSlot < 0 || op.TFSlot >= len(closedBarIdx) {
		return math.NaN()
	}
	idx := closedBarIdx[op.TFSlot] + lag
	return op.Result.ValueAt(idx)
}

// Rule representa una condición booleana causal evaluada sobre índices de barras 100% cerradas.
type Rule interface {
	Eval(closedBarIdx []int) bool
}

// GreaterThan construye una regla que evalúa a > b en el cierre actual.
func GreaterThan(a, b Operand) Rule {
	return &greaterRule{a: a, b: b}
}

// LessThan construye una regla que evalúa a < b en el cierre actual.
func LessThan(a, b Operand) Rule {
	return &lessRule{a: a, b: b}
}

// CrossAbove construye una regla de cruce alcista: a[t-1] <= b[t-1] && a[t] > b[t].
func CrossAbove(a, b Operand) Rule {
	return &crossAboveRule{a: a, b: b}
}

// CrossBelow construye una regla de cruce bajista: a[t-1] >= b[t-1] && a[t] < b[t].
func CrossBelow(a, b Operand) Rule {
	return &crossBelowRule{a: a, b: b}
}

// And combina múltiples reglas en conjunción lógica; si no recibe reglas retorna alwaysFalseRule por seguridad.
func And(rules ...Rule) Rule {
	if len(rules) == 0 {
		return &alwaysFalseRule{}
	}
	return &andRule{rules: rules}
}

// Or combina múltiples reglas en disyunción lógica; si no recibe reglas retorna alwaysFalseRule por seguridad.
func Or(rules ...Rule) Rule {
	if len(rules) == 0 {
		return &alwaysFalseRule{}
	}
	return &orRule{rules: rules}
}

// Not invierte el resultado de la regla r (retorna false si r == nil).
func Not(r Rule) Rule {
	return &notRule{r: r}
}

// AlwaysTrue retorna una regla constante que siempre evalúa a true (útil en tests y baselines).
func AlwaysTrue() Rule {
	return &alwaysTrueRule{}
}

// AlwaysFalse retorna una regla constante que siempre evalúa a false.
func AlwaysFalse() Rule {
	return &alwaysFalseRule{}
}

type greaterRule struct {
	a, b Operand
}

// Eval evalúa si el operando a es estrictamente mayor que b en la barra cerrada actual (NaN produce false).
func (r *greaterRule) Eval(closedBarIdx []int) bool {
	valA := r.a.ValueAt(closedBarIdx, 0)
	valB := r.b.ValueAt(closedBarIdx, 0)
	return valA > valB
}

type lessRule struct {
	a, b Operand
}

// Eval evalúa si el operando a es estrictamente menor que b en la barra cerrada actual (NaN produce false).
func (r *lessRule) Eval(closedBarIdx []int) bool {
	valA := r.a.ValueAt(closedBarIdx, 0)
	valB := r.b.ValueAt(closedBarIdx, 0)
	return valA < valB
}

type crossAboveRule struct {
	a, b Operand
}

// Eval detecta cruce alcista entre la barra cerrada previa (lag -1) y la actual (lag 0).
func (r *crossAboveRule) Eval(closedBarIdx []int) bool {
	valAPrev := r.a.ValueAt(closedBarIdx, -1)
	valBPrev := r.b.ValueAt(closedBarIdx, -1)
	valACurr := r.a.ValueAt(closedBarIdx, 0)
	valBCurr := r.b.ValueAt(closedBarIdx, 0)

	return valAPrev <= valBPrev && valACurr > valBCurr
}

type crossBelowRule struct {
	a, b Operand
}

// Eval detecta cruce bajista entre la barra cerrada previa (lag -1) y la actual (lag 0).
func (r *crossBelowRule) Eval(closedBarIdx []int) bool {
	valAPrev := r.a.ValueAt(closedBarIdx, -1)
	valBPrev := r.b.ValueAt(closedBarIdx, -1)
	valACurr := r.a.ValueAt(closedBarIdx, 0)
	valBCurr := r.b.ValueAt(closedBarIdx, 0)

	return valAPrev >= valBPrev && valACurr < valBCurr
}

type andRule struct {
	rules []Rule
}

// Eval evalúa todas las subreglas en cortocircuito y retorna true solo si todas se cumplen.
func (r *andRule) Eval(closedBarIdx []int) bool {
	for _, rule := range r.rules {
		if !rule.Eval(closedBarIdx) {
			return false
		}
	}
	return true
}

type orRule struct {
	rules []Rule
}

// Eval evalúa las subreglas en cortocircuito y retorna true si al menos una se cumple.
func (r *orRule) Eval(closedBarIdx []int) bool {
	for _, rule := range r.rules {
		if rule.Eval(closedBarIdx) {
			return true
		}
	}
	return false
}

type notRule struct {
	r Rule
}

// Eval invierte el resultado de la regla envuelta (false si es nil).
func (r *notRule) Eval(closedBarIdx []int) bool {
	if r.r == nil {
		return false
	}
	return !r.r.Eval(closedBarIdx)
}

type alwaysFalseRule struct{}

// Eval retorna siempre false.
func (r *alwaysFalseRule) Eval(closedBarIdx []int) bool {
	return false
}

type alwaysTrueRule struct{}

// Eval retorna siempre true.
func (r *alwaysTrueRule) Eval(closedBarIdx []int) bool {
	return true
}
