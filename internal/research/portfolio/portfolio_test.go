package portfolio

import (
	"math"
	"testing"
	"time"

	"sr-aurum/pkg/domain"
)

func buildDailyAsset(sym domain.Symbol, start time.Time, prices []float64) AssetDailySeries {
	candles := make([]domain.Candle, len(prices))
	cur := start.UTC()
	for i, px := range prices {
		openP := px
		if i > 0 {
			openP = 0.5 * (prices[i-1] + px)
		}
		hi := math.Max(openP, px) * 1.01
		lo := math.Min(openP, px) * 0.99
		candles[i] = domain.Candle{
			Timestamp: domain.NewTimestamp(cur.UnixMilli()),
			Open:      domain.NewPrice(openP),
			High:      domain.NewPrice(hi),
			Low:       domain.NewPrice(lo),
			Close:     domain.NewPrice(px),
			Volume:    domain.NewQty(1000.0),
		}
		cur = cur.AddDate(0, 0, 1)
	}
	return AssetDailySeries{Symbol: sym, Candles: candles}
}

func TestRunDualMomentumRotation_LeaderSwitchCashAndNoLookahead(t *testing.T) {
	start := time.Date(2023, 1, 1, 0, 0, 0, 0, time.UTC)
	n := 120
	pA := make([]float64, n)
	pB := make([]float64, n)
	pA[0], pB[0] = 100.0, 100.0

	// Tramo 1 (0..49): A sube fuerte (+0.8%/día), B lateral.
	// Tramo 2 (50..84): A cae (-0.6%/día), B sube fuerte (+0.9%/día).
	// Tramo 3 (85..119): ambos caen (-0.8%/día) -> debe rotar a 100% Cash.
	for i := 1; i < n; i++ {
		switch {
		case i < 50:
			pA[i] = pA[i-1] * 1.008
			pB[i] = pB[i-1] * (1.0 + 0.0005*math.Sin(float64(i)))
		case i < 85:
			pA[i] = pA[i-1] * 0.994
			pB[i] = pB[i-1] * 1.009
		default:
			pA[i] = pA[i-1] * 0.992
			pB[i] = pB[i-1] * 0.991
		}
	}

	sA := buildDailyAsset("AAA", start, pA)
	sB := buildDailyAsset("BBB", start, pB)

	cfg := RotationConfig{
		InitialCapital:     1000.0,
		RebalanceEveryDays: 5,
		MomentumLookback:   15,
		VolLookback:        10,
		ScoreMode:          ScoreROCOverVol,
		UseSMAFilter:       true,
		SMAPeriod:          20,
		FeeBps:             10.0,
		SlippageBps:        5.0,
	}

	full, err := RunDualMomentumRotation([]AssetDailySeries{sA, sB}, cfg)
	if err != nil {
		t.Fatalf("RunDualMomentumRotation falló: %v", err)
	}
	if full.RotationsCount < 3 {
		t.Fatalf("esperadas al menos 3 rotaciones (Cash->AAA->BBB->Cash), obtenidas %d: %+v", full.RotationsCount, full.Events)
	}
	if full.TotalFrictionUSDT <= 0 {
		t.Fatalf("esperada fricción > 0 al rotar, obtenida %.6f", full.TotalFrictionUSDT)
	}
	if full.EquityCurve[len(full.EquityCurve)-1].Holding != "" {
		t.Fatalf("al final del tramo bajista global debía estar en Cash, obtenido %s", full.EquityCurve[len(full.EquityCurve)-1].Holding)
	}
	if full.FinalEquity <= 1000.0 {
		t.Fatalf("rotación Dual Momentum debía terminar positiva protegiendo el tramo bajista, obtenido %.2f", full.FinalEquity)
	}

	// Verificar también modo ScoreROCOverATRPct.
	cfgATR := cfg
	cfgATR.ScoreMode = ScoreROCOverATRPct
	resATR, err := RunDualMomentumRotation([]AssetDailySeries{sA, sB}, cfgATR)
	if err != nil {
		t.Fatalf("RunDualMomentumRotation (ATR_PCT) falló: %v", err)
	}
	if resATR.RotationsCount < 3 {
		t.Fatalf("modo ATR_PCT debía rotar >= 3 veces, obtenidas %d", resATR.RotationsCount)
	}

	// Test de invarianza por truncado (Invariante 1: 0% lookahead).
	for _, cut := range []int{35, 65, 95} {
		truncA := AssetDailySeries{Symbol: sA.Symbol, Candles: sA.Candles[:cut]}
		truncB := AssetDailySeries{Symbol: sB.Symbol, Candles: sB.Candles[:cut]}
		trunc, err := RunDualMomentumRotation([]AssetDailySeries{truncA, truncB}, cfg)
		if err != nil {
			t.Fatalf("trunc cut=%d falló: %v", cut, err)
		}
		if len(trunc.EquityCurve) != cut {
			t.Fatalf("cut=%d: esperados %d puntos, obtenidos %d", cut, cut, len(trunc.EquityCurve))
		}
		for i := 0; i < cut; i++ {
			if math.Abs(trunc.EquityCurve[i].Equity-full.EquityCurve[i].Equity) > 1e-12 ||
				trunc.EquityCurve[i].Holding != full.EquityCurve[i].Holding {
				t.Fatalf("cut=%d día=%d: lookahead detectado! trunc=%+v vs full=%+v",
					cut, i, trunc.EquityCurve[i], full.EquityCurve[i])
			}
		}
	}
}

func TestRunMultiSleeve_MiniSwitchAsymmetric_ZeroForcedClosesAndExactTransfers(t *testing.T) {
	t0 := time.Date(2024, 1, 1, 0, 0, 0, 0, time.UTC)
	mkTs := func(day int) domain.Timestamp {
		return domain.NewTimestamp(t0.AddDate(0, 0, day).UnixMilli())
	}

	// Escenario:
	// Día 0: ambos flat.
	// Día 1: D entra (A flat) -> FREE->D ($250 = 25% de $1000), D gana +10% ($275). Total = $1025.
	// Día 2: A entra mientras D sigue abierto! CERO cierre forzado de D: A toma el FREE ($750), D sigue con $275.
	//        A gana +10% ($825), D pierde -4% ($264). Total = $1089.
	// Día 3: D cierra naturalmente -> D->FREE ($264). A sigue abierto y gana +0% ($825). Total = $1089.
	// Día 4: A cierra naturalmente -> A->FREE ($825). Ambos flat, FREE = $1089.
	sleeveA := []SleeveStep{
		{Timestamp: mkTs(0), InPosition: false, Return: 0},
		{Timestamp: mkTs(1), InPosition: false, Return: 0},
		{Timestamp: mkTs(2), InPosition: true, Return: 0.10},
		{Timestamp: mkTs(3), InPosition: true, Return: 0.00},
		{Timestamp: mkTs(4), InPosition: false, Return: 0},
	}
	sleeveD := []SleeveStep{
		{Timestamp: mkTs(0), InPosition: false, Return: 0},
		{Timestamp: mkTs(1), InPosition: true, Return: 0.10},
		{Timestamp: mkTs(2), InPosition: true, Return: -0.04},
		{Timestamp: mkTs(3), InPosition: false, Return: 0},
		{Timestamp: mkTs(4), InPosition: false, Return: 0},
	}

	cfg := MultiSleeveConfig{
		Mode:           ModeMiniSwitchAsymmetric,
		InitialCapital: 1000.0,
		BearWeight:     0.25,
	}
	res, err := RunMultiSleeve(sleeveA, sleeveD, cfg)
	if err != nil {
		t.Fatalf("RunMultiSleeve Mini-Switch falló: %v", err)
	}
	if res.ForcedCloses != 0 {
		t.Fatalf("ForcedCloses debía ser 0, obtenido %d", res.ForcedCloses)
	}
	// 4 transferencias exactas: FREE->D (día 1), FREE->A (día 2), D->FREE (día 3), A->FREE (día 4).
	if res.TransfersCount != 4 {
		t.Fatalf("esperadas 4 transferencias exactas, obtenidas %d: %+v", res.TransfersCount, res.Transfers)
	}
	if math.Abs(res.FinalEquity-1089.0) > 1e-8 {
		t.Fatalf("FinalEquity esperado $1089.00, obtenido %.6f", res.FinalEquity)
	}

	// Invarianza por truncado (0% lookahead).
	for cut := 1; cut < len(sleeveA); cut++ {
		trunc, err := RunMultiSleeve(sleeveA[:cut], sleeveD[:cut], cfg)
		if err != nil {
			t.Fatalf("trunc cut=%d falló: %v", cut, err)
		}
		for i := 0; i < cut; i++ {
			if math.Abs(trunc.EquityCurve[i].Equity-res.EquityCurve[i].Equity) > 1e-12 {
				t.Fatalf("lookahead en Mini-Switch cut=%d i=%d", cut, i)
			}
		}
	}
}

func TestRunMultiSleeve_ParallelDeferredRebalance_WaitsUntilBothFlat(t *testing.T) {
	t0 := time.Date(2024, 1, 1, 0, 0, 0, 0, time.UTC)
	mkTs := func(day int) domain.Timestamp {
		return domain.NewTimestamp(t0.AddDate(0, 0, day).UnixMilli())
	}

	// Pesos objetivo: 70% A / 30% D ($700 / $300). Drift threshold = 5%.
	// Día 0: A gana +50% -> A=$1050, D=$300 (peso A = 77.78%, deriva > 5%).
	// Día 1: A sigue abierto, D flat -> rebalance_pending = true, NO rebalancea (0 cierres forzados).
	// Día 2: A cierra, pero D abre -> rebalance_pending sigue true, NO rebalancea.
	// Día 3: Ambos flat -> ejecuta exactamente 1 rebalanceo diferido a 70%/30% sobre $1350 ($945 / $405).
	sleeveA := []SleeveStep{
		{Timestamp: mkTs(0), InPosition: true, Return: 0.50},
		{Timestamp: mkTs(1), InPosition: true, Return: 0.00},
		{Timestamp: mkTs(2), InPosition: false, Return: 0.00},
		{Timestamp: mkTs(3), InPosition: false, Return: 0.00},
	}
	sleeveD := []SleeveStep{
		{Timestamp: mkTs(0), InPosition: false, Return: 0.00},
		{Timestamp: mkTs(1), InPosition: false, Return: 0.00},
		{Timestamp: mkTs(2), InPosition: true, Return: 0.00},
		{Timestamp: mkTs(3), InPosition: false, Return: 0.00},
	}

	cfg := MultiSleeveConfig{
		Mode:                    ModeParallelDeferredRebalance,
		InitialCapital:          1000.0,
		WeightA:                 0.70,
		WeightD:                 0.30,
		RebalanceDriftThreshold: 0.05,
	}

	// Al truncar en día 2 (antes de quedar ambos flat), RebalancePendingAtEnd debe ser true y TransfersCount == 0.
	trunc2, err := RunMultiSleeve(sleeveA[:3], sleeveD[:3], cfg)
	if err != nil {
		t.Fatalf("trunc2 falló: %v", err)
	}
	if !trunc2.RebalancePendingAtEnd || trunc2.TransfersCount != 0 {
		t.Fatalf("en día 2 debía quedar rebalance_pending=true con 0 transferencias: pending=%v transfers=%d",
			trunc2.RebalancePendingAtEnd, trunc2.TransfersCount)
	}

	// En la corrida completa hasta día 3 (ambos flat), debe ejecutar exactamente 1 transferencia de $105 ($1050 -> $945).
	full, err := RunMultiSleeve(sleeveA, sleeveD, cfg)
	if err != nil {
		t.Fatalf("RunMultiSleeve Parallel falló: %v", err)
	}
	if full.ForcedCloses != 0 {
		t.Fatalf("ForcedCloses debía ser 0, obtenido %d", full.ForcedCloses)
	}
	if full.RebalancePendingAtEnd {
		t.Fatal("RebalancePendingAtEnd debía ser false tras quedar ambos flat en día 3")
	}
	if full.TransfersCount != 1 {
		t.Fatalf("esperada exactamente 1 transferencia diferida, obtenidas %d: %+v", full.TransfersCount, full.Transfers)
	}
	if full.Transfers[0].Timestamp != mkTs(3) || math.Abs(full.Transfers[0].Amount-105.0) > 1e-8 {
		t.Fatalf("transferencia diferida inesperada: %+v (esperado ts=%d amount=105.0)", full.Transfers[0], mkTs(3))
	}
}

func TestRunMultiSleeve_MiniSwitchAppliesExitDayReturn(t *testing.T) {
	// Verifica que el retorno del día de cierre (p.ej. Stop Loss -10% donde InPosition pasa a false al cierre)
	// se aplique al capital de A ANTES de devolverlo a capFree. Con BearWeight=0 debe igualar exactamente a A solo.
	mkTs := func(day int) domain.Timestamp {
		return domain.Timestamp(int64(day) * 24 * 3600 * 1000)
	}
	sleeveA := []SleeveStep{
		{Timestamp: mkTs(1), InPosition: true, Return: 0.05},   // abre y sube +5% -> 1050
		{Timestamp: mkTs(2), InPosition: false, Return: -0.10}, // cierra por SL -10% -> 945
		{Timestamp: mkTs(3), InPosition: false, Return: 0.0},   // flat -> 945
	}
	sleeveD := []SleeveStep{
		{Timestamp: mkTs(1), InPosition: false, Return: 0.0},
		{Timestamp: mkTs(2), InPosition: false, Return: 0.0},
		{Timestamp: mkTs(3), InPosition: false, Return: 0.0},
	}
	res, err := RunMultiSleeve(sleeveA, sleeveD, MultiSleeveConfig{
		Mode:           ModeMiniSwitchAsymmetric,
		InitialCapital: 1000.0,
		BearWeight:     0.0,
	})
	if err != nil {
		t.Fatalf("RunMultiSleeve falló: %v", err)
	}
	want := 1000.0 * 1.05 * 0.90
	if math.Abs(res.FinalEquity-want) > 1e-6 {
		t.Fatalf("FinalEquity=%v, esperado %v (el retorno del día de cierre no fue aplicado correctamente)", res.FinalEquity, want)
	}
}
