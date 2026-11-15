package rules

import (
	"math"
	"testing"

	"sr-aurum/pkg/indicators"
)

func TestBooleanRulesMultiTFAndCross(t *testing.T) {
	// Slot 0 (TF15m): RSI con Offset = 1 -> [NaN, 28.0, 32.0]
	rsi15m := indicators.IndicatorResult{
		Values: []float64{math.NaN(), 28.0, 32.0},
		Offset: 1,
	}
	// Slot 1 (TF4h): Close y EMA con Offset = 1 -> Close=[NaN, 105.0], EMA=[NaN, 100.0]
	close4h := indicators.IndicatorResult{Values: []float64{math.NaN(), 105.0}, Offset: 0}
	ema4h := indicators.IndicatorResult{Values: []float64{math.NaN(), 100.0}, Offset: 1}

	opRSI := NewSeriesOperand(rsi15m, 0)
	op30 := NewConstOperand(30.0)
	opClose4h := NewSeriesOperand(close4h, 1)
	opEMA4h := NewSeriesOperand(ema4h, 1)

	ruleTrend4h := GreaterThan(opClose4h, opEMA4h)
	ruleCross15m := CrossAbove(opRSI, op30)
	combined := And(ruleTrend4h, ruleCross15m)

	// 1. Cuando idx < Offset (ej. closedBarIdx = [1, 0], donde en idx=1 de 15m el lag=-1 cae en idx=0 que es NaN):
	// CrossAbove debe dar false sin pánico
	if combined.Eval([]int{1, 1}) {
		t.Fatal("Cuando la barra previa (lag=-1) cae en idx < Offset (NaN), CrossAbove debe retornar false")
	}

	// 2. Cuando closedBarIdx = [2, 1]:
	// En 4h (idx=1): Close(105) > EMA(100) == true
	// En 15m (idx=2): RSI[1]=28 <= 30 y RSI[2]=32 > 30 == true -> And da true!
	if !combined.Eval([]int{2, 1}) {
		t.Fatal("Regla Multi-TF combinada debía evaluar true en closedBarIdx=[2, 1]")
	}

	// 3. Verificar CrossBelow, LessThan, Or y Not
	if !Not(LessThan(opClose4h, opEMA4h)).Eval([]int{2, 1}) {
		t.Fatal("Not(LessThan) falló")
	}
	if !Or(LessThan(opClose4h, opEMA4h), ruleTrend4h).Eval([]int{2, 1}) {
		t.Fatal("Or falló")
	}
	// CrossBelow(30, RSI) es equivalente a que 30 cruzó por debajo de RSI (30 >= 28 en t-1 y 30 < 32 en t)
	if !CrossBelow(op30, opRSI).Eval([]int{2, 1}) {
		t.Fatal("CrossBelow falló")
	}

	// 4. Caso borde: índices negativos (-1 antes del primer cierre de vela)
	if combined.Eval([]int{-1, -1}) {
		t.Fatal("Con closedBarIdx = -1 toda regla debe retornar false")
	}

	// 5. Seguridad: Or() y And() vacíos nunca deben evaluar true
	if Or().Eval([]int{2, 1}) || And().Eval([]int{2, 1}) {
		t.Fatal("Or() y And() vacíos deben retornar false por seguridad")
	}

	// 6. Reglas constantes explícitas AlwaysTrue() y AlwaysFalse()
	if !AlwaysTrue().Eval(nil) || !AlwaysTrue().Eval([]int{-1, -1}) {
		t.Fatal("AlwaysTrue() debe evaluar siempre true")
	}
	if AlwaysFalse().Eval(nil) || AlwaysFalse().Eval([]int{2, 1}) {
		t.Fatal("AlwaysFalse() debe evaluar siempre false")
	}
}
