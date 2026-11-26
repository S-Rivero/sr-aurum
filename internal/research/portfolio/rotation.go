package portfolio

import (
	"errors"
	"fmt"
	"math"
	"sort"

	"sr-aurum/pkg/domain"
	"sr-aurum/pkg/indicators"
)

// MomentumScoreMode define la fórmula de momentum ajustado por volatilidad utilizada en la rotación multi-activo.
type MomentumScoreMode uint8

// Modos de score de momentum ajustado por volatilidad soportados por RunDualMomentumRotation.
const (
	ScoreROCOverVol MomentumScoreMode = iota + 1
	ScoreROCOverATRPct
)

// AssetDailySeries agrupa el símbolo y las velas diarias (1d) ordenadas ascendentemente de un activo del universo.
type AssetDailySeries struct {
	Symbol  domain.Symbol
	Candles []domain.Candle
}

// RotationConfig parametriza la estrategia Dual Momentum / Rotación Multi-Activo (Familia B) con fricción realista.
type RotationConfig struct {
	InitialCapital     float64
	RebalanceEveryDays int
	MomentumLookback   int
	VolLookback        int
	ScoreMode          MomentumScoreMode
	UseSMAFilter       bool
	SMAPeriod          int
	FeeBps             float64
	SlippageBps        float64
	EvalStartMs        domain.Timestamp
}

// DefaultRotationConfig retorna una configuración conservadora estándar (rotación mensual 21d, ROC 60d / Vol 20d, SMA200).
func DefaultRotationConfig() RotationConfig {
	return RotationConfig{
		InitialCapital:     1000.0,
		RebalanceEveryDays: 21,
		MomentumLookback:   60,
		VolLookback:        20,
		ScoreMode:          ScoreROCOverVol,
		UseSMAFilter:       true,
		SMAPeriod:          200,
		FeeBps:             10.0,
		SlippageBps:        5.0,
	}
}

// EquityPoint registra el capital neto MTM del portafolio y la asignación vigente al cierre de una fecha UTC.
type EquityPoint struct {
	Timestamp domain.Timestamp
	Equity    float64
	Holding   domain.Symbol
}

// RotationEvent documenta cada cambio de activo o pase a Cash ejecutado al Open del día t+1 (Invariante 1).
type RotationEvent struct {
	SignalTs     domain.Timestamp
	ExecTs       domain.Timestamp
	FromSymbol   domain.Symbol
	ToSymbol     domain.Symbol
	FrictionUSDT float64
	EquityAfter  float64
}

// RotationResult consolida la curva de equity, métricas agregadas y eventos de rotación de Familia B.
type RotationResult struct {
	InitialCapital    float64
	FinalEquity       float64
	TotalReturnPct    float64
	CAGR              float64
	MaxDD             float64
	Calmar            float64
	RotationsCount    int
	TotalFrictionUSDT float64
	ExposurePct       float64
	CashPct           float64
	EquityCurve       []EquityPoint
	Events            []RotationEvent
}

type preparedAsset struct {
	symbol  domain.Symbol
	candles []domain.Candle
	byTs    map[domain.Timestamp]int
	roc     []float64
	vol     []float64
	atrPct  []float64
	sma     []float64
}

// RunDualMomentumRotation evalúa una rotación multi-activo causal (Familia B): decide al cierre del día t cada K días
// invirtiendo 100% en el Top 1 por momentum ajustado por volatilidad (o 100% Cash si ninguno califica) y ejecuta al Open de t+1.
func RunDualMomentumRotation(series []AssetDailySeries, cfg RotationConfig) (RotationResult, error) {
	if len(series) == 0 {
		return RotationResult{}, errors.New("RunDualMomentumRotation: se requiere al menos 1 serie diaria")
	}
	if cfg.InitialCapital <= 0 {
		cfg.InitialCapital = 1000.0
	}
	if cfg.RebalanceEveryDays <= 0 {
		cfg.RebalanceEveryDays = 21
	}
	if cfg.MomentumLookback <= 0 {
		cfg.MomentumLookback = 60
	}
	if cfg.VolLookback <= 1 {
		cfg.VolLookback = 20
	}
	if cfg.ScoreMode == 0 {
		cfg.ScoreMode = ScoreROCOverVol
	}
	if cfg.UseSMAFilter && cfg.SMAPeriod <= 0 {
		cfg.SMAPeriod = 200
	}

	// Ordenar activos determinísticamente por símbolo y precalcular indicadores causales sobre cada serie.
	assets := make([]preparedAsset, 0, len(series))
	seenSym := make(map[domain.Symbol]bool, len(series))
	dateSet := make(map[domain.Timestamp]struct{}, 2048)

	for _, s := range series {
		if s.Symbol == "" {
			return RotationResult{}, errors.New("RunDualMomentumRotation: símbolo vacío")
		}
		if seenSym[s.Symbol] {
			return RotationResult{}, fmt.Errorf("RunDualMomentumRotation: símbolo duplicado '%s'", s.Symbol)
		}
		seenSym[s.Symbol] = true
		if len(s.Candles) == 0 {
			return RotationResult{}, fmt.Errorf("RunDualMomentumRotation: serie vacía para '%s'", s.Symbol)
		}

		n := len(s.Candles)
		byTs := make(map[domain.Timestamp]int, n)
		hi := make([]float64, n)
		lo := make([]float64, n)
		cl := make([]float64, n)
		for i, c := range s.Candles {
			if i > 0 && c.Timestamp <= s.Candles[i-1].Timestamp {
				return RotationResult{}, fmt.Errorf("RunDualMomentumRotation: timestamps no estrictamente crecientes en '%s'", s.Symbol)
			}
			byTs[c.Timestamp] = i
			dateSet[c.Timestamp] = struct{}{}
			hi[i] = c.High.ToFloat()
			lo[i] = c.Low.ToFloat()
			cl[i] = c.Close.ToFloat()
		}

		rocRes := indicators.ROCInto(make([]float64, n), cl, cfg.MomentumLookback)
		vol := rollingDailyReturnStd(cl, cfg.VolLookback)
		var atrPct []float64
		if cfg.ScoreMode == ScoreROCOverATRPct {
			atrRes := indicators.ATRPctInto(make([]float64, n), hi, lo, cl, cfg.VolLookback)
			atrPct = atrRes.Values
		}
		var sma []float64
		if cfg.UseSMAFilter {
			smaRes := indicators.SMAInto(make([]float64, n), cl, cfg.SMAPeriod)
			sma = smaRes.Values
		}

		assets = append(assets, preparedAsset{
			symbol:  s.Symbol,
			candles: s.Candles,
			byTs:    byTs,
			roc:     rocRes.Values,
			vol:     vol,
			atrPct:  atrPct,
			sma:     sma,
		})
	}
	sort.Slice(assets, func(i, j int) bool {
		return assets[i].symbol < assets[j].symbol
	})

	dates := make([]domain.Timestamp, 0, len(dateSet))
	for ts := range dateSet {
		dates = append(dates, ts)
	}
	sort.Slice(dates, func(i, j int) bool {
		return dates[i] < dates[j]
	})

	// Puntero causal del último índice cerrado <= fecha actual para cada activo (maneja feriados/fines de semana sin lookahead).
	lastClosedIdx := make([]int, len(assets))
	for i := range lastClosedIdx {
		lastClosedIdx[i] = -1
	}

	frictionRate := (cfg.FeeBps + cfg.SlippageBps) / 10_000.0
	if frictionRate < 0 {
		frictionRate = 0
	}

	cash := cfg.InitialCapital
	holdingIdx := -1 // -1 = 100% Cash
	qty := 0.0
	hasPendingTarget := false
	pendingTargetIdx := -1
	pendingSignalTs := domain.Timestamp(0)

	evalBars := 0
	investedBars := 0
	var totalFriction float64
	curve := make([]EquityPoint, 0, len(dates))
	events := make([]RotationEvent, 0, len(dates)/cfg.RebalanceEveryDays+4)

	for _, ts := range dates {
		// Fase A (Apertura día t): ejecutar rotación pendiente emitida al cierre de t-1 al Open real de día t.
		if hasPendingTarget && (cfg.EvalStartMs == 0 || ts >= cfg.EvalStartMs) {
			canExit := holdingIdx < 0
			if holdingIdx >= 0 {
				_, canExit = assets[holdingIdx].byTs[ts]
			}
			canEnter := pendingTargetIdx < 0
			if pendingTargetIdx >= 0 {
				_, canEnter = assets[pendingTargetIdx].byTs[ts]
			}

			// Solo rotamos cuando los activos involucrados tienen barra real abierta hoy (sin precios ficticios).
			if canExit && canEnter {
				fromSym := domain.Symbol("")
				toSym := domain.Symbol("")
				var stepFriction float64

				if holdingIdx >= 0 {
					fromSym = assets[holdingIdx].symbol
					barIdx := assets[holdingIdx].byTs[ts]
					openPx := assets[holdingIdx].candles[barIdx].Open.ToFloat()
					grossProceeds := qty * openPx
					fric := grossProceeds * frictionRate
					cash = grossProceeds - fric
					if cash < 0 {
						cash = 0
					}
					stepFriction += fric
					qty = 0
					holdingIdx = -1
				}

				if pendingTargetIdx >= 0 && cash > 0 {
					toSym = assets[pendingTargetIdx].symbol
					barIdx := assets[pendingTargetIdx].byTs[ts]
					openPx := assets[pendingTargetIdx].candles[barIdx].Open.ToFloat()
					if openPx > 0 {
						fric := cash * frictionRate
						netDeploy := cash - fric
						if netDeploy < 0 {
							netDeploy = 0
						}
						stepFriction += fric
						qty = netDeploy / openPx
						cash = 0
						holdingIdx = pendingTargetIdx
					}
				}

				totalFriction += stepFriction
				eqNow := cash
				if holdingIdx >= 0 {
					barIdx := assets[holdingIdx].byTs[ts]
					eqNow += qty * assets[holdingIdx].candles[barIdx].Open.ToFloat()
				}
				events = append(events, RotationEvent{
					SignalTs:     pendingSignalTs,
					ExecTs:       ts,
					FromSymbol:   fromSym,
					ToSymbol:     toSym,
					FrictionUSDT: stepFriction,
					EquityAfter:  eqNow,
				})
				hasPendingTarget = false
			}
		}

		// Fase B (Cierre día t): actualizar barras cerradas hasta ts inclusive.
		for a := range assets {
			if idx, ok := assets[a].byTs[ts]; ok {
				lastClosedIdx[a] = idx
			}
		}

		if cfg.EvalStartMs > 0 && ts < cfg.EvalStartMs {
			continue
		}

		// Registrar equity MTM al cierre de día t usando el último Close conocido <= ts.
		eqClose := cash
		var curSym domain.Symbol
		if holdingIdx >= 0 {
			curSym = assets[holdingIdx].symbol
			if ci := lastClosedIdx[holdingIdx]; ci >= 0 {
				eqClose += qty * assets[holdingIdx].candles[ci].Close.ToFloat()
			}
			investedBars++
		}
		curve = append(curve, EquityPoint{
			Timestamp: ts,
			Equity:    eqClose,
			Holding:   curSym,
		})

		// Evaluar señal de rotación cada RebalanceEveryDays barras al cierre de día t (para ejecutar en t+1).
		if evalBars%cfg.RebalanceEveryDays == 0 {
			bestIdx := selectTopMomentumAsset(assets, lastClosedIdx, cfg)
			if bestIdx != holdingIdx {
				hasPendingTarget = true
				pendingTargetIdx = bestIdx
				pendingSignalTs = ts
			} else {
				hasPendingTarget = false
			}
		}
		evalBars++
	}

	finalEq := cfg.InitialCapital
	if len(curve) > 0 {
		finalEq = curve[len(curve)-1].Equity
	}
	totalRet := (finalEq - cfg.InitialCapital) / cfg.InitialCapital
	maxDD := computeEquityCurveMaxDD(curve)
	cagr := computeEquityCurveCAGR(cfg.InitialCapital, curve)
	calmar := cagr / math.Max(maxDD, 0.01)

	expPct := 0.0
	if evalBars > 0 {
		expPct = float64(investedBars) / float64(evalBars)
	}

	return RotationResult{
		InitialCapital:    cfg.InitialCapital,
		FinalEquity:       finalEq,
		TotalReturnPct:    totalRet,
		CAGR:              cagr,
		MaxDD:             maxDD,
		Calmar:            calmar,
		RotationsCount:    len(events),
		TotalFrictionUSDT: totalFriction,
		ExposurePct:       expPct,
		CashPct:           1.0 - expPct,
		EquityCurve:       curve,
		Events:            events,
	}, nil
}

func selectTopMomentumAsset(assets []preparedAsset, lastClosedIdx []int, cfg RotationConfig) int {
	bestIdx := -1
	bestScore := math.Inf(-1)

	for i, a := range assets {
		ci := lastClosedIdx[i]
		if ci < 0 {
			continue
		}
		roc := a.roc[ci]
		if math.IsNaN(roc) || math.IsInf(roc, 0) || roc <= 0 {
			continue
		}
		if cfg.UseSMAFilter {
			smaVal := a.sma[ci]
			if math.IsNaN(smaVal) || math.IsInf(smaVal, 0) || a.candles[ci].Close.ToFloat() <= smaVal {
				continue
			}
		}

		var denom float64
		if cfg.ScoreMode == ScoreROCOverATRPct {
			denom = a.atrPct[ci]
		} else {
			denom = a.vol[ci]
		}
		if math.IsNaN(denom) || math.IsInf(denom, 0) {
			continue
		}
		if denom < 1e-6 {
			denom = 1e-6
		}
		score := roc / denom
		if score > bestScore {
			bestScore = score
			bestIdx = i
		}
	}
	return bestIdx
}

// rollingDailyReturnStd calcula la desviación estándar causal de los últimos period retornos diarios en O(N).
func rollingDailyReturnStd(closes []float64, period int) []float64 {
	n := len(closes)
	out := make([]float64, n)
	for i := range out {
		out[i] = math.NaN()
	}
	if n <= period || period <= 1 {
		return out
	}
	rets := make([]float64, n)
	for i := 1; i < n; i++ {
		if closes[i-1] > 0 {
			rets[i] = (closes[i] - closes[i-1]) / closes[i-1]
		}
	}
	for i := period; i < n; i++ {
		var sum float64
		for k := i - period + 1; k <= i; k++ {
			sum += rets[k]
		}
		mean := sum / float64(period)
		var sumSq float64
		for k := i - period + 1; k <= i; k++ {
			d := rets[k] - mean
			sumSq += d * d
		}
		out[i] = math.Sqrt(sumSq / float64(period-1))
	}
	return out
}

func computeEquityCurveMaxDD(curve []EquityPoint) float64 {
	if len(curve) == 0 {
		return 0
	}
	peak := curve[0].Equity
	maxDD := 0.0
	for _, pt := range curve {
		if pt.Equity > peak {
			peak = pt.Equity
		} else if peak > 0 {
			dd := (peak - pt.Equity) / peak
			if dd > maxDD {
				maxDD = dd
			}
		}
	}
	return maxDD
}

func computeEquityCurveCAGR(initCap float64, curve []EquityPoint) float64 {
	if initCap <= 0 || len(curve) < 2 {
		return 0
	}
	finalEq := curve[len(curve)-1].Equity
	if finalEq <= 0 {
		return -1.0
	}
	durMs := curve[len(curve)-1].Timestamp.Sub(curve[0].Timestamp)
	if durMs <= 0 {
		return 0
	}
	const yearInMs = 365.25 * 24.0 * 60.0 * float64(domain.MinuteInMs)
	years := float64(durMs) / yearInMs
	if years <= 0 {
		return 0
	}
	return math.Pow(finalEq/initCap, 1.0/years) - 1.0
}
