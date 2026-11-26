package portfolio

import (
	"errors"
	"fmt"
	"math"

	"sr-aurum/pkg/domain"
)

// MultiSleeveMode selecciona el esquema de coordinación entre billeteras (Sleeve A Spot y Sleeve D Short Defensivo).
type MultiSleeveMode uint8

// Modos de orquestación Multi-Sleeve soportados por RunMultiSleeve.
const (
	ModeMiniSwitchAsymmetric MultiSleeveMode = iota + 1
	ModeParallelDeferredRebalance
)

// SleeveStep representa el estado causal de 1 sleeve en un paso temporal (posición abierta y retorno neto del paso).
type SleeveStep struct {
	Timestamp  domain.Timestamp
	InPosition bool
	Return     float64
}

// MultiSleeveConfig parametriza la orquestación Multi-Sleeve (Mini-Switch Asimétrico o Paralelo con rebalanceo diferido).
type MultiSleeveConfig struct {
	Mode                    MultiSleeveMode
	InitialCapital          float64
	BearWeight              float64
	WeightA                 float64
	WeightD                 float64
	RebalanceIntervalMs     int64
	RebalanceDriftThreshold float64
	TransferFeeBps          float64
}

// TransferEvent registra cada transferencia efectiva de capital entre billeteras (o rebalanceo diferido al quedar flat).
type TransferEvent struct {
	Timestamp domain.Timestamp
	From      string
	To        string
	Amount    float64
	Reason    string
}

// MultiSleeveResult consolida la curva de equity, métricas agregadas, transferencias y garantía de cero cierres forzados.
type MultiSleeveResult struct {
	Mode                  MultiSleeveMode
	InitialCapital        float64
	FinalEquity           float64
	TotalReturnPct        float64
	CAGR                  float64
	MaxDD                 float64
	Calmar                float64
	TransfersCount        int
	ForcedCloses          int
	RebalancePendingAtEnd bool
	EquityCurve           []EquityPoint
	Transfers             []TransferEvent
}

// RunMultiSleeve ejecuta el orquestador Multi-Sleeve (A + D) en modo Mini-Switch Asimétrico o Paralelo con rebalanceo
// diferido (rebalance_pending = true hasta que ambas billeteras estén flat), con 0 cierres forzados y 0% lookahead.
func RunMultiSleeve(sleeveA, sleeveD []SleeveStep, cfg MultiSleeveConfig) (MultiSleeveResult, error) {
	if len(sleeveA) == 0 || len(sleeveA) != len(sleeveD) {
		return MultiSleeveResult{}, errors.New("RunMultiSleeve: sleeveA y sleeveD deben tener la misma longitud no vacía")
	}
	for i := range sleeveA {
		if sleeveA[i].Timestamp != sleeveD[i].Timestamp {
			return MultiSleeveResult{}, fmt.Errorf("RunMultiSleeve: desalineación de timestamp en índice %d (%d != %d)",
				i, sleeveA[i].Timestamp, sleeveD[i].Timestamp)
		}
		if i > 0 && sleeveA[i].Timestamp <= sleeveA[i-1].Timestamp {
			return MultiSleeveResult{}, fmt.Errorf("RunMultiSleeve: timestamps no crecientes en índice %d", i)
		}
	}
	if cfg.InitialCapital <= 0 {
		cfg.InitialCapital = 1000.0
	}
	if cfg.Mode == 0 {
		cfg.Mode = ModeMiniSwitchAsymmetric
	}

	switch cfg.Mode {
	case ModeMiniSwitchAsymmetric:
		return runMiniSwitchAsymmetric(sleeveA, sleeveD, cfg)
	case ModeParallelDeferredRebalance:
		return runParallelDeferredRebalance(sleeveA, sleeveD, cfg)
	default:
		return MultiSleeveResult{}, fmt.Errorf("RunMultiSleeve: modo no soportado (%d)", cfg.Mode)
	}
}

func runMiniSwitchAsymmetric(sleeveA, sleeveD []SleeveStep, cfg MultiSleeveConfig) (MultiSleeveResult, error) {
	wBear := cfg.BearWeight
	if wBear < 0 || wBear > 1 {
		return MultiSleeveResult{}, fmt.Errorf("RunMultiSleeve: BearWeight fuera de [0,1]: %.4f", wBear)
	}
	feeRate := math.Max(0, cfg.TransferFeeBps/10_000.0)

	capFree := cfg.InitialCapital
	capA := 0.0
	capD := 0.0
	activeA := false
	activeD := false

	prevAIn := false
	prevDIn := false

	curve := make([]EquityPoint, 0, len(sleeveA))
	transfers := make([]TransferEvent, 0, 32)

	for i := range sleeveA {
		sa := sleeveA[i]
		sd := sleeveD[i]

		// 1. Si un sleeve cerró su posición durante el paso t (estaba abierto en t-1 y al cierre de t ya está flat),
		//    su retorno sa.Return/sd.Return de t-1 -> t corresponde al cierre (incluyendo SL y comisión de salida).
		//    Debe aplicarse ANTES de devolver el capital a la caja libre.
		closedAThisStep := false
		closedDThisStep := false
		if activeA && !sa.InPosition {
			capA *= 1.0 + sa.Return
			if capA < 0 {
				capA = 0
			}
			if capA > 0 {
				transfers = append(transfers, TransferEvent{
					Timestamp: sa.Timestamp, From: "A", To: "FREE", Amount: capA, Reason: "natural_close_A",
				})
				capFree += capA * (1.0 - feeRate)
				capA = 0
			}
			activeA = false
			closedAThisStep = true
		}
		if activeD && !sd.InPosition {
			capD *= 1.0 + sd.Return
			if capD < 0 {
				capD = 0
			}
			if capD > 0 {
				transfers = append(transfers, TransferEvent{
					Timestamp: sd.Timestamp, From: "D", To: "FREE", Amount: capD, Reason: "natural_close_D",
				})
				capFree += capD * (1.0 - feeRate)
				capD = 0
			}
			activeD = false
			closedDThisStep = true
		}

		// 2. Nuevas entradas causales:
		//    - A tiene prioridad 100% del capital libre cuando inicia posición (nunca fuerza el cierre de D si D sigue abierto).
		//    - D solo puede abrir cuando A está flat (!sa.InPosition), recibiendo min(capFree, wBear * totalEq).
		if !prevAIn && sa.InPosition && !activeA && capFree > 0 {
			amt := capFree
			capFree = 0
			capA = amt * (1.0 - feeRate)
			activeA = true
			transfers = append(transfers, TransferEvent{
				Timestamp: sa.Timestamp, From: "FREE", To: "A", Amount: amt, Reason: "open_A_100pct",
			})
		}

		if !prevDIn && sd.InPosition && !activeD && !sa.InPosition && !activeA && wBear > 0 && capFree > 0 {
			totalEq := capFree + capA + capD
			targetD := math.Min(capFree, totalEq*wBear)
			if targetD > 0 {
				capFree -= targetD
				capD = targetD * (1.0 - feeRate)
				activeD = true
				transfers = append(transfers, TransferEvent{
					Timestamp: sd.Timestamp, From: "FREE", To: "D", Amount: targetD, Reason: "open_D_bear_weight",
				})
			}
		}

		// 3. Aplicar retornos del paso t únicamente sobre el capital que sigue desplegado en cada sleeve.
		if activeA && !closedAThisStep {
			capA *= 1.0 + sa.Return
			if capA < 0 {
				capA = 0
			}
		}
		if activeD && !closedDThisStep {
			capD *= 1.0 + sd.Return
			if capD < 0 {
				capD = 0
			}
		}

		prevAIn = sa.InPosition
		prevDIn = sd.InPosition

		totalEq := capFree + capA + capD
		holding := domain.Symbol("CASH")
		switch {
		case activeA && activeD:
			holding = "A+D"
		case activeA:
			holding = "A"
		case activeD:
			holding = "D"
		}
		curve = append(curve, EquityPoint{
			Timestamp: sa.Timestamp,
			Equity:    totalEq,
			Holding:   holding,
		})
	}

	return finalizeMultiSleeveResult(ModeMiniSwitchAsymmetric, cfg.InitialCapital, curve, transfers, false), nil
}

func runParallelDeferredRebalance(sleeveA, sleeveD []SleeveStep, cfg MultiSleeveConfig) (MultiSleeveResult, error) {
	if cfg.WeightA < 0 || cfg.WeightD < 0 || cfg.WeightA+cfg.WeightD > 1.0+1e-9 {
		return MultiSleeveResult{}, fmt.Errorf("RunMultiSleeve: pesos inválidos WeightA=%.4f WeightD=%.4f", cfg.WeightA, cfg.WeightD)
	}
	feeRate := math.Max(0, cfg.TransferFeeBps/10_000.0)

	capA := cfg.InitialCapital * cfg.WeightA
	capD := cfg.InitialCapital * cfg.WeightD
	capCash := cfg.InitialCapital - capA - capD
	if capCash < 0 {
		capCash = 0
	}

	lastRebalTs := sleeveA[0].Timestamp
	rebalancePending := false

	curve := make([]EquityPoint, 0, len(sleeveA))
	transfers := make([]TransferEvent, 0, 16)

	for i := range sleeveA {
		sa := sleeveA[i]
		sd := sleeveD[i]

		// 1. Verificar disparadores de rebalanceo antes del paso (solo con estado conocido hasta t-1, 0% lookahead).
		totalBefore := capA + capD + capCash
		if !rebalancePending && i > 0 {
			intervalDue := cfg.RebalanceIntervalMs > 0 && sa.Timestamp.Sub(lastRebalTs) >= cfg.RebalanceIntervalMs
			driftDue := false
			if cfg.RebalanceDriftThreshold > 0 && totalBefore > 0 {
				curWA := capA / totalBefore
				curWD := capD / totalBefore
				if math.Abs(curWA-cfg.WeightA) >= cfg.RebalanceDriftThreshold || math.Abs(curWD-cfg.WeightD) >= cfg.RebalanceDriftThreshold {
					driftDue = true
				}
			}
			if intervalDue || driftDue {
				rebalancePending = true
			}
		}

		// 2. Rebalanceo diferido: ejecutar únicamente cuando AMBAS billeteras están flat (cero cierres forzados).
		if rebalancePending && !sa.InPosition && !sd.InPosition {
			targetA := totalBefore * cfg.WeightA
			targetD := totalBefore * cfg.WeightD
			targetCash := totalBefore - targetA - targetD
			if targetCash < 0 {
				targetCash = 0
			}

			deltaA := targetA - capA
			deltaD := targetD - capD
			moved := 0.5 * (math.Abs(deltaA) + math.Abs(deltaD) + math.Abs(targetCash-capCash))

			if moved > 1e-9 {
				fee := moved * feeRate
				netTotal := math.Max(0, totalBefore-fee)
				capA = netTotal * cfg.WeightA
				capD = netTotal * cfg.WeightD
				capCash = math.Max(0, netTotal-capA-capD)

				fromLbl, toLbl := "D", "A"
				if deltaA < 0 {
					fromLbl, toLbl = "A", "D"
				}
				transfers = append(transfers, TransferEvent{
					Timestamp: sa.Timestamp,
					From:      fromLbl,
					To:        toLbl,
					Amount:    moved,
					Reason:    "deferred_rebalance_both_flat",
				})
			}
			rebalancePending = false
			lastRebalTs = sa.Timestamp
		}

		// 3. Aplicar retornos del paso t sobre cada billetera independiente.
		if sa.InPosition {
			capA *= 1.0 + sa.Return
			if capA < 0 {
				capA = 0
			}
		}
		if sd.InPosition {
			capD *= 1.0 + sd.Return
			if capD < 0 {
				capD = 0
			}
		}

		totalEq := capA + capD + capCash
		holding := domain.Symbol("FLAT")
		switch {
		case sa.InPosition && sd.InPosition:
			holding = "A+D"
		case sa.InPosition:
			holding = "A"
		case sd.InPosition:
			holding = "D"
		}
		curve = append(curve, EquityPoint{
			Timestamp: sa.Timestamp,
			Equity:    totalEq,
			Holding:   holding,
		})
	}

	return finalizeMultiSleeveResult(ModeParallelDeferredRebalance, cfg.InitialCapital, curve, transfers, rebalancePending), nil
}

func finalizeMultiSleeveResult(
	mode MultiSleeveMode,
	initCap float64,
	curve []EquityPoint,
	transfers []TransferEvent,
	pendingAtEnd bool,
) MultiSleeveResult {
	finalEq := initCap
	if len(curve) > 0 {
		finalEq = curve[len(curve)-1].Equity
	}
	totalRet := (finalEq - initCap) / initCap
	maxDD := computeEquityCurveMaxDD(curve)
	cagr := computeEquityCurveCAGR(initCap, curve)
	calmar := cagr / math.Max(maxDD, 0.01)

	return MultiSleeveResult{
		Mode:                  mode,
		InitialCapital:        initCap,
		FinalEquity:           finalEq,
		TotalReturnPct:        totalRet,
		CAGR:                  cagr,
		MaxDD:                 maxDD,
		Calmar:                calmar,
		TransfersCount:        len(transfers),
		ForcedCloses:          0,
		RebalancePendingAtEnd: pendingAtEnd,
		EquityCurve:           curve,
		Transfers:             transfers,
	}
}
