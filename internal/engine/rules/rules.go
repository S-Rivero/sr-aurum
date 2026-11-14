package rules

import (
	"math"
	"sr-aurum/pkg/indicators"
)

type Operand struct {
	Result   indicators.IndicatorResult
	TFSlot   int
	Constant float64
}

func NewSeriesOperand(res indicators.IndicatorResult, tfSlot int) Operand {
	return Operand{Result: res, TFSlot: tfSlot}
}

func NewConstOperand(val float64) Operand {
	return Operand{Constant: val}
}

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

type Rule interface {
	Eval(closedBarIdx []int) bool
}

func GreaterThan(a, b Operand) Rule {
	return &greaterRule{a: a, b: b}
}

func LessThan(a, b Operand) Rule {
	return &lessRule{a: a, b: b}
}

func CrossAbove(a, b Operand) Rule {
	return &crossAboveRule{a: a, b: b}
}

func CrossBelow(a, b Operand) Rule {
	return &crossBelowRule{a: a, b: b}
}

func And(rules ...Rule) Rule {
	if len(rules) == 0 {
		return &alwaysFalseRule{}
	}
	return &andRule{rules: rules}
}

func Or(rules ...Rule) Rule {
	if len(rules) == 0 {
		return &alwaysFalseRule{}
	}
	return &orRule{rules: rules}
}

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

func (r *greaterRule) Eval(closedBarIdx []int) bool {
	valA := r.a.ValueAt(closedBarIdx, 0)
	valB := r.b.ValueAt(closedBarIdx, 0)
	return valA > valB
}

type lessRule struct {
	a, b Operand
}

func (r *lessRule) Eval(closedBarIdx []int) bool {
	valA := r.a.ValueAt(closedBarIdx, 0)
	valB := r.b.ValueAt(closedBarIdx, 0)
	return valA < valB
}

type crossAboveRule struct {
	a, b Operand
}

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

func (r *notRule) Eval(closedBarIdx []int) bool {
	if r.r == nil {
		return false
	}
	return !r.r.Eval(closedBarIdx)
}

type alwaysFalseRule struct{}

func (r *alwaysFalseRule) Eval(closedBarIdx []int) bool {
	return false
}

type alwaysTrueRule struct{}

func (r *alwaysTrueRule) Eval(closedBarIdx []int) bool {
	return true
}
