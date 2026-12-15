package montecarlo

import (
	"errors"
	"math"
	"math/rand"
	"sort"
)

// BlockBootstrapConfig parametriza la simulación Monte Carlo por bloques (Block Bootstrap) y pruebas de Riesgo de Secuencia.
type BlockBootstrapConfig struct {
	Simulations    int
	BlockSize      int
	FanChartCurves int
	PeriodsPerYear float64
	Seed           int64
}

// DefaultBlockBootstrapConfig retorna una configuración institucional estándar (5.000 simulaciones, bloques de 10 pasos, 100 curvas de abanico, seed determinista).
func DefaultBlockBootstrapConfig() BlockBootstrapConfig {
	return BlockBootstrapConfig{
		Simulations:    5000,
		BlockSize:      10,
		FanChartCurves: 100,
		PeriodsPerYear: 365.0,
		Seed:           42,
	}
}

// PercentileBand resume la distribución estadística (P5, P25, P50, P75, P95 y media) de una métrica simulada.
type PercentileBand struct {
	P5   float64 `json:"p5"`
	P25  float64 `json:"p25"`
	P50  float64 `json:"p50"`
	P75  float64 `json:"p75"`
	P95  float64 `json:"p95"`
	Mean float64 `json:"mean"`
}

// SequenceScenario describe el comportamiento del capital bajo una permutación adversa específica de bloques reales.
type SequenceScenario struct {
	Name            string    `json:"name"`
	FinalMult       float64   `json:"final_mult"`
	MinEquityMult   float64   `json:"min_equity_mult"`
	MaxDD           float64   `json:"max_dd"`
	UnderWaterSteps int       `json:"underwater_steps"`
	Curve           []float64 `json:"curve"`
}

// SequenceStressResult agrupa las pruebas deterministas de Riesgo de Secuencia (Sequence-of-Returns Risk) ordenando bloques reales.
type SequenceStressResult struct {
	WorstBlocksFirst  SequenceScenario `json:"worst_blocks_first"`
	TwoWorstAtStart   SequenceScenario `json:"two_worst_at_start"`
	ReverseBlockOrder SequenceScenario `json:"reverse_block_order"`
}

// BootstrapResult consolida las bandas P5/P50/P95, trayectorias de abanico (Fan Chart), métricas reales y estrés de secuencia.
type BootstrapResult struct {
	Simulations    int                  `json:"simulations"`
	BlockSize      int                  `json:"block_size"`
	Steps          int                  `json:"steps"`
	RealFinalMult  float64              `json:"real_final_mult"`
	RealCAGR       float64              `json:"real_cagr"`
	RealMaxDD      float64              `json:"real_max_dd"`
	RealCurve      []float64            `json:"real_curve"`
	FinalMult      PercentileBand       `json:"final_mult"`
	CAGR           PercentileBand       `json:"cagr"`
	MaxDD          PercentileBand       `json:"max_dd"`
	StepP5         []float64            `json:"step_p5"`
	StepP50        []float64            `json:"step_p50"`
	StepP95        []float64            `json:"step_p95"`
	FanPaths       [][]float64          `json:"fan_paths"`
	SequenceStress SequenceStressResult `json:"sequence_stress"`
}

// ReturnsFromEquityCurve extrae la serie de retornos simples por paso a partir de una curva de equity estrictamente positiva.
func ReturnsFromEquityCurve(equity []float64) []float64 {
	if len(equity) < 2 {
		return nil
	}
	rets := make([]float64, len(equity)-1)
	for i := 1; i < len(equity); i++ {
		if equity[i-1] > 0 {
			rets[i-1] = (equity[i] / equity[i-1]) - 1.0
		}
	}
	return rets
}

// RunBlockBootstrap ejecuta simulaciones Monte Carlo por bloques (preservando autocorrelación de rachas de BlockSize pasos)
// y pruebas deterministas de Riesgo de Secuencia para estimar percentiles P5/P50/P95 de retorno y MaxDD.
func RunBlockBootstrap(returns []float64, cfg BlockBootstrapConfig) (BootstrapResult, error) {
	n := len(returns)
	if n < 2 {
		return BootstrapResult{}, errors.New("RunBlockBootstrap: se requieren al menos 2 retornos")
	}
	if cfg.Simulations <= 0 {
		cfg.Simulations = 5000
	}
	if cfg.BlockSize <= 0 {
		cfg.BlockSize = 10
	}
	if cfg.BlockSize > n {
		cfg.BlockSize = n
	}
	if cfg.FanChartCurves < 0 {
		cfg.FanChartCurves = 0
	}
	if cfg.FanChartCurves > cfg.Simulations {
		cfg.FanChartCurves = cfg.Simulations
	}
	if cfg.PeriodsPerYear <= 0 {
		cfg.PeriodsPerYear = 365.0
	}

	// Sanitizar retornos contra NaN/Inf y pérdidas <= -100%.
	clean := make([]float64, n)
	for i, r := range returns {
		if math.IsNaN(r) || math.IsInf(r, 0) {
			clean[i] = 0
		} else if r <= -0.9999 {
			clean[i] = -0.9999
		} else {
			clean[i] = r
		}
	}

	years := float64(n) / cfg.PeriodsPerYear
	if years <= 0 {
		years = 1.0 / cfg.PeriodsPerYear
	}

	realCurve, realFinal, realDD, _ := evalReturnPath(clean)
	realCAGR := computeCAGR(realFinal, years)

	// Preparar almacenamiento para percentiles globales y por paso temporal (para el abanico P5/P50/P95).
	finalMults := make([]float64, cfg.Simulations)
	cagrs := make([]float64, cfg.Simulations)
	maxDDs := make([]float64, cfg.Simulations)

	// Para mantener memoria acotada en series largas, muestrear hasta 250 puntos temporales del abanico.
	stride := 1
	if n > 250 {
		stride = n / 250
	}
	sampleIndices := make([]int, 0, (n/stride)+2)
	for i := 0; i <= n; i += stride {
		sampleIndices = append(sampleIndices, i)
	}
	if sampleIndices[len(sampleIndices)-1] != n {
		sampleIndices = append(sampleIndices, n)
	}
	numSamplePts := len(sampleIndices)
	stepSamples := make([][]float64, numSamplePts)
	for s := 0; s < numSamplePts; s++ {
		stepSamples[s] = make([]float64, cfg.Simulations)
	}

	fanPaths := make([][]float64, 0, cfg.FanChartCurves)
	fanStride := 1
	if cfg.FanChartCurves > 0 && cfg.Simulations > cfg.FanChartCurves {
		fanStride = cfg.Simulations / cfg.FanChartCurves
	}

	rng := rand.New(rand.NewSource(cfg.Seed))
	maxStart := n - cfg.BlockSize + 1
	if maxStart < 1 {
		maxStart = 1
	}
	simRets := make([]float64, n)

	for sim := 0; sim < cfg.Simulations; sim++ {
		pos := 0
		for pos < n {
			start := rng.Intn(maxStart)
			end := start + cfg.BlockSize
			if end > n {
				end = n
			}
			copied := copy(simRets[pos:], clean[start:end])
			pos += copied
		}

		curve, fin, dd, _ := evalReturnPath(simRets)
		finalMults[sim] = fin
		cagrs[sim] = computeCAGR(fin, years)
		maxDDs[sim] = dd

		for sIdx, step := range sampleIndices {
			stepSamples[sIdx][sim] = curve[step]
		}
		if len(fanPaths) < cfg.FanChartCurves && sim%fanStride == 0 {
			sub := make([]float64, numSamplePts)
			for sIdx, step := range sampleIndices {
				sub[sIdx] = round4(curve[step])
			}
			fanPaths = append(fanPaths, sub)
		}
	}

	stepP5 := make([]float64, numSamplePts)
	stepP50 := make([]float64, numSamplePts)
	stepP95 := make([]float64, numSamplePts)
	realSampled := make([]float64, numSamplePts)
	for sIdx, step := range sampleIndices {
		band := computePercentileBand(stepSamples[sIdx])
		stepP5[sIdx] = round4(band.P5)
		stepP50[sIdx] = round4(band.P50)
		stepP95[sIdx] = round4(band.P95)
		realSampled[sIdx] = round4(realCurve[step])
	}

	seqStress := computeSequenceStress(clean, cfg.BlockSize, sampleIndices)

	return BootstrapResult{
		Simulations:    cfg.Simulations,
		BlockSize:      cfg.BlockSize,
		Steps:          n,
		RealFinalMult:  round4(realFinal),
		RealCAGR:       round4(realCAGR),
		RealMaxDD:      round4(realDD),
		RealCurve:      realSampled,
		FinalMult:      roundBand(computePercentileBand(finalMults)),
		CAGR:           roundBand(computePercentileBand(cagrs)),
		MaxDD:          roundBand(computePercentileBand(maxDDs)),
		StepP5:         stepP5,
		StepP50:        stepP50,
		StepP95:        stepP95,
		FanPaths:       fanPaths,
		SequenceStress: seqStress,
	}, nil
}

func computeSequenceStress(rets []float64, blockSize int, sampleIndices []int) SequenceStressResult {
	type block struct {
		idx      int
		data     []float64
		totalRet float64
	}
	var blocks []block
	for i := 0; i < len(rets); i += blockSize {
		end := i + blockSize
		if end > len(rets) {
			end = len(rets)
		}
		eq := 1.0
		for _, r := range rets[i:end] {
			eq *= 1.0 + r
		}
		blocks = append(blocks, block{idx: len(blocks), data: rets[i:end], totalRet: eq - 1.0})
	}

	buildScenario := func(name string, ordered []block) SequenceScenario {
		flat := make([]float64, 0, len(rets))
		for _, b := range ordered {
			flat = append(flat, b.data...)
		}
		curve, fin, dd, uw := evalReturnPath(flat)
		minEq := curve[0]
		for _, v := range curve {
			if v < minEq {
				minEq = v
			}
		}
		sampled := make([]float64, len(sampleIndices))
		for i, step := range sampleIndices {
			if step < len(curve) {
				sampled[i] = round4(curve[step])
			} else {
				sampled[i] = round4(curve[len(curve)-1])
			}
		}
		return SequenceScenario{
			Name:            name,
			FinalMult:       round4(fin),
			MinEquityMult:   round4(minEq),
			MaxDD:           round4(dd),
			UnderWaterSteps: uw,
			Curve:           sampled,
		}
	}

	// 1. Peores bloques al inicio (orden ascendente de retorno de bloque).
	worstFirst := append([]block(nil), blocks...)
	sort.SliceStable(worstFirst, func(i, j int) bool { return worstFirst[i].totalRet < worstFirst[j].totalRet })

	// 2. Los 2 peores bloques al inicio seguidos del resto en orden cronológico real.
	twoWorst := make([]block, 0, len(blocks))
	used := make(map[int]bool, 2)
	limit := 2
	if len(worstFirst) < limit {
		limit = len(worstFirst)
	}
	for i := 0; i < limit; i++ {
		twoWorst = append(twoWorst, worstFirst[i])
		used[worstFirst[i].idx] = true
	}
	for _, b := range blocks {
		if !used[b.idx] {
			twoWorst = append(twoWorst, b)
		}
	}

	// 3. Orden inverso cronológico de bloques.
	reversed := make([]block, len(blocks))
	for i := range blocks {
		reversed[i] = blocks[len(blocks)-1-i]
	}

	return SequenceStressResult{
		WorstBlocksFirst:  buildScenario("Peores bloques primero (estrés extremo)", worstFirst),
		TwoWorstAtStart:   buildScenario("2 peores rachas al inicio + resto real", twoWorst),
		ReverseBlockOrder: buildScenario("Orden cronológico invertido", reversed),
	}
}

func evalReturnPath(rets []float64) (curve []float64, finalMult, maxDD float64, underWater int) {
	curve = make([]float64, len(rets)+1)
	curve[0] = 1.0
	peak := 1.0
	curUW := 0
	maxUW := 0
	for i, r := range rets {
		eq := curve[i] * (1.0 + r)
		if eq < 0 {
			eq = 0
		}
		curve[i+1] = eq
		if eq >= peak {
			peak = eq
			curUW = 0
		} else {
			curUW++
			if curUW > maxUW {
				maxUW = curUW
			}
			if peak > 0 {
				dd := (peak - eq) / peak
				if dd > maxDD {
					maxDD = dd
				}
			}
		}
	}
	return curve, curve[len(rets)], maxDD, maxUW
}

func computeCAGR(mult, years float64) float64 {
	if mult <= 0 || years <= 0 {
		return -1.0
	}
	return math.Pow(mult, 1.0/years) - 1.0
}

func computePercentileBand(vals []float64) PercentileBand {
	if len(vals) == 0 {
		return PercentileBand{}
	}
	cp := append([]float64(nil), vals...)
	sort.Float64s(cp)
	sum := 0.0
	for _, v := range cp {
		sum += v
	}
	pct := func(q float64) float64 {
		idx := q * float64(len(cp)-1)
		lo := int(math.Floor(idx))
		hi := int(math.Ceil(idx))
		if lo == hi {
			return cp[lo]
		}
		frac := idx - float64(lo)
		return cp[lo]*(1-frac) + cp[hi]*frac
	}
	return PercentileBand{
		P5:   pct(0.05),
		P25:  pct(0.25),
		P50:  pct(0.50),
		P75:  pct(0.75),
		P95:  pct(0.95),
		Mean: sum / float64(len(cp)),
	}
}

func round4(v float64) float64 {
	return math.Round(v*10000) / 10000
}

func roundBand(b PercentileBand) PercentileBand {
	return PercentileBand{
		P5:   round4(b.P5),
		P25:  round4(b.P25),
		P50:  round4(b.P50),
		P75:  round4(b.P75),
		P95:  round4(b.P95),
		Mean: round4(b.Mean),
	}
}
