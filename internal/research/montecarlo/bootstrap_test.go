package montecarlo

import (
	"math"
	"testing"
)

func TestRunBlockBootstrap_DeterministicAndValidPercentiles(t *testing.T) {
	// Serie sintética de 120 pasos alternando rachas alcistas y correcciones.
	rets := make([]float64, 120)
	for i := range rets {
		switch {
		case i%20 < 12:
			rets[i] = 0.012
		case i%20 < 17:
			rets[i] = -0.015
		default:
			rets[i] = 0.002
		}
	}

	cfg := BlockBootstrapConfig{
		Simulations:    1000,
		BlockSize:      10,
		FanChartCurves: 50,
		PeriodsPerYear: 365.0,
		Seed:           12345,
	}

	r1, err := RunBlockBootstrap(rets, cfg)
	if err != nil {
		t.Fatalf("RunBlockBootstrap falló: %v", err)
	}
	r2, err := RunBlockBootstrap(rets, cfg)
	if err != nil {
		t.Fatalf("RunBlockBootstrap segunda corrida falló: %v", err)
	}

	// Determinismo exacto con misma semilla.
	if r1.FinalMult != r2.FinalMult || r1.MaxDD != r2.MaxDD || r1.CAGR != r2.CAGR {
		t.Fatalf("resultados no deterministas: %+v vs %+v", r1.FinalMult, r2.FinalMult)
	}

	// Orden monotónico de percentiles P5 <= P25 <= P50 <= P75 <= P95.
	if !(r1.FinalMult.P5 <= r1.FinalMult.P25 && r1.FinalMult.P25 <= r1.FinalMult.P50 &&
		r1.FinalMult.P50 <= r1.FinalMult.P75 && r1.FinalMult.P75 <= r1.FinalMult.P95) {
		t.Fatalf("percentiles FinalMult fuera de orden: %+v", r1.FinalMult)
	}
	if !(r1.MaxDD.P5 <= r1.MaxDD.P50 && r1.MaxDD.P50 <= r1.MaxDD.P95) {
		t.Fatalf("percentiles MaxDD fuera de orden: %+v", r1.MaxDD)
	}
	if len(r1.FanPaths) != 50 {
		t.Fatalf("FanPaths = %d, esperado 50", len(r1.FanPaths))
	}
	if len(r1.StepP5) != len(r1.RealCurve) || len(r1.StepP95) != len(r1.RealCurve) {
		t.Fatalf("longitudes de abanico inconsistentes: P5=%d Real=%d P95=%d", len(r1.StepP5), len(r1.RealCurve), len(r1.StepP95))
	}
}

func TestRunBlockBootstrap_SequenceRiskWorstBlocksFirstPreservesFinalMult(t *testing.T) {
	// Reordenar bloques reales cambia profundamente el MaxDD y el piso mínimo de capital,
	// pero el producto multiplicativo final DEBE coincidir exactamente con la serie real.
	rets := []float64{
		0.05, 0.05, 0.04, 0.03, 0.02, // bloque +20.4%
		-0.06, -0.05, -0.04, -0.03, -0.02, // bloque -18.5%
		0.04, 0.03, 0.03, 0.02, 0.02, // bloque +14.8%
		-0.04, -0.04, -0.03, -0.02, -0.01, // bloque -13.2%
	}

	res, err := RunBlockBootstrap(rets, BlockBootstrapConfig{
		Simulations:    200,
		BlockSize:      5,
		FanChartCurves: 10,
		PeriodsPerYear: 252.0,
		Seed:           7,
	})
	if err != nil {
		t.Fatalf("RunBlockBootstrap falló: %v", err)
	}

	wf := res.SequenceStress.WorstBlocksFirst
	if math.Abs(wf.FinalMult-res.RealFinalMult) > 1e-3 {
		t.Fatalf("WorstBlocksFirst FinalMult=%v != RealFinalMult=%v", wf.FinalMult, res.RealFinalMult)
	}
	if wf.MaxDD <= res.RealMaxDD {
		t.Fatalf("se esperaba que WorstBlocksFirst tuviera MaxDD (%v) > RealMaxDD (%v)", wf.MaxDD, res.RealMaxDD)
	}
	if wf.MinEquityMult >= 1.0 {
		t.Fatalf("se esperaba piso mínimo < 1.0 al arrancar con los peores bloques, obtenido %v", wf.MinEquityMult)
	}
}

func TestReturnsFromEquityCurve(t *testing.T) {
	eq := []float64{100, 110, 99}
	rets := ReturnsFromEquityCurve(eq)
	if len(rets) != 2 {
		t.Fatalf("len=%d, esperado 2", len(rets))
	}
	if math.Abs(rets[0]-0.10) > 1e-9 || math.Abs(rets[1]-(-0.10)) > 1e-9 {
		t.Fatalf("retornos inesperados: %+v", rets)
	}
}
