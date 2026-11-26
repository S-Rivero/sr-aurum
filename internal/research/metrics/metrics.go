package metrics

import (
	"math"

	"sr-aurum/internal/engine/ledger"
	"sr-aurum/internal/engine/venue"
	"sr-aurum/pkg/domain"
)

// Constantes de regularización con piso teórico positivo estricto (Acuerdo_C6_v3: 0 NaN, 0 Inf sin techo artificial).
const (
	CalmarDrawdownFloor         float64 = 0.01
	LossPriorCapPct             float64 = 0.005
	DailySigmaFloor             float64 = 0.002
	DefaultLowFreqTradesPerYear float64 = 10.0
	DayInMs                     int64   = 24 * 60 * domain.MinuteInMs
	DefaultAnnualizationDays    float64 = 365.0
	DefaultBullCAGRThreshold    float64 = 0.20
	DefaultBearCAGRThreshold    float64 = -0.20
)

const (
	yearInMs        float64 = 365.25 * float64(DayInMs)
	eulerMascheroni float64 = 0.5772156649015329
)

// ComputeInput agrupa las entradas contables, de curva de equity y de ventana necesarias para calcular RunMetrics.
type ComputeInput struct {
	InitialCapital          domain.Amount
	Entries                 []ledger.JournalEntry
	Samples                 []ledger.EquitySample
	DDTracker               ledger.DrawdownTracker
	OpenPos                 venue.Position
	Instrument              venue.InstrumentSpec
	FirstCandle             domain.Candle
	LastCandle              domain.Candle
	BuyAndHoldCAGR          float64
	BuyAndHoldMaxDD         float64
	HasBuyAndHold           bool
	EvalStartMs             domain.Timestamp
	EvalEndMs               domain.Timestamp
	AnnualizationDays       float64
	LowFreqMaxTradesPerYear float64
	BullCAGRThreshold       float64
	BearCAGRThreshold       float64
}

// RunMetrics agrupa todas las métricas puras y regularizadas (Acuerdo_C6_v3) calculadas sobre una corrida en un período.
type RunMetrics struct {
	TotalTrades        int
	ClosedTrades       int
	WinningTrades      int
	LosingTrades       int
	OpenAtEnd          bool
	TradesPerYear      float64
	WinRate            float64
	ProfitFactor       float64
	ExpectancyUSDT     float64
	ExpectancyPct      float64
	Payoff             float64
	MaxLosingStreak    int
	AvgHoldHours       float64
	ExposurePct        float64
	FeesFundingDragPct float64

	InitialCapitalUSDT float64
	FinalNetEquityUSDT float64
	TotalReturnPct     float64
	CAGR               float64
	MaxDDIntraVela     float64
	MaxDDCurva         float64
	EffectiveMaxDD     float64
	Sharpe             float64
	Sortino            float64
	Calmar             float64

	DailyReturnsCount int
	DailySkewness     float64
	DailyKurtosis     float64

	BuyAndHoldCAGR  float64
	BuyAndHoldMaxDD float64
	ExcessCAGR      float64
	TimingExcess    float64
	DeflatedSharpe  float64

	Regime     domain.MarketRegime
	ProfileTag StrategyProfileTag
	TradesHash string
}

// ComputeRunMetrics calcula todas las métricas puras y regularizadas (Acuerdo_C6_v3) garantizando 0 NaN, 0 Inf,
// identidad exacta de FinalNetEquityUSDT con estCloseNetFee cuando OpenAtEnd == true (R6) y clasificación de perfil (R5).
func ComputeRunMetrics(in ComputeInput) RunMetrics {
	annDays := in.AnnualizationDays
	if annDays <= 0 {
		annDays = DefaultAnnualizationDays
	}
	lowFreq := in.LowFreqMaxTradesPerYear
	if lowFreq <= 0 {
		lowFreq = DefaultLowFreqTradesPerYear
	}
	bullTh := in.BullCAGRThreshold
	bearTh := in.BearCAGRThreshold
	if bullTh == 0 && bearTh == 0 {
		bullTh = DefaultBullCAGRThreshold
		bearTh = DefaultBearCAGRThreshold
	}

	cycles, estCloseNetFee, openAtEnd := ExtractTradeCycles(
		in.Entries, in.OpenPos, in.Instrument, in.LastCandle, in.EvalEndMs,
	)

	initCapUSDT := in.InitialCapital.ToFloat()
	m := RunMetrics{
		TotalTrades:        len(cycles),
		OpenAtEnd:          openAtEnd,
		InitialCapitalUSDT: initCapUSDT,
		TradesHash:         ComputeTradesHash(in.Entries),
	}

	var grossWinUSDT, grossLossUSDT, sumNetPnLUSDT float64
	var sumNetFeesUSDT, sumFundingUSDT float64
	var totalHoldMs int64
	var curLosingStreak int

	for _, c := range cycles {
		if !c.ClosedAtWindow {
			m.ClosedTrades++
		}
		netF := c.NetPnL.ToFloat()
		sumNetPnLUSDT += netF
		sumNetFeesUSDT += c.NetFeesBNB.ToFloat()
		sumFundingUSDT += c.FundingCashflow.ToFloat()
		totalHoldMs += c.HoldDurationMs

		if c.NetPnL > 0 {
			m.WinningTrades++
			grossWinUSDT += netF
			curLosingStreak = 0
		} else if c.NetPnL < 0 {
			m.LosingTrades++
			grossLossUSDT += -netF
			curLosingStreak++
			if curLosingStreak > m.MaxLosingStreak {
				m.MaxLosingStreak = curLosingStreak
			}
		} else {
			curLosingStreak = 0
		}
	}

	evalDurMs := in.EvalEndMs.Sub(in.EvalStartMs)
	if m.TotalTrades > 0 {
		m.WinRate = float64(m.WinningTrades) / float64(m.TotalTrades)
		m.ExpectancyUSDT = sumNetPnLUSDT / float64(m.TotalTrades)
		if initCapUSDT > 0 {
			m.ExpectancyPct = m.ExpectancyUSDT / initCapUSDT
		}
		m.AvgHoldHours = (float64(totalHoldMs) / float64(m.TotalTrades)) / 3_600_000.0
	}
	if evalDurMs > 0 {
		expPct := float64(totalHoldMs) / float64(evalDurMs)
		if expPct < 0 {
			expPct = 0
		} else if expPct > 1 {
			expPct = 1
		}
		m.ExposurePct = expPct
		m.TradesPerYear = float64(m.TotalTrades) * (yearInMs / float64(evalDurMs))
	}
	if initCapUSDT > 0 {
		// Drag neto de fricción sobre capital inicial: positivo = costo neto (fees pagadas - funding cobrado).
		m.FeesFundingDragPct = (sumNetFeesUSDT - sumFundingUSDT) / initCapUSDT
	}

	// Regularización Acuerdo_C6_v3: pisos estrictamente positivos sin techo artificial 999.9999.
	if initCapUSDT > 0 {
		lossPriorTotal := LossPriorCapPct * initCapUSDT
		if grossWinUSDT > 0 {
			m.ProfitFactor = grossWinUSDT / math.Max(grossLossUSDT, lossPriorTotal)
		}
		if m.WinningTrades > 0 {
			avgWin := grossWinUSDT / float64(m.WinningTrades)
			avgLoss := 0.0
			if m.LosingTrades > 0 {
				avgLoss = grossLossUSDT / float64(m.LosingTrades)
			}
			denomTrades := float64(m.TotalTrades)
			if denomTrades < 1 {
				denomTrades = 1
			}
			lossPriorTrade := lossPriorTotal / denomTrades
			m.Payoff = avgWin / math.Max(avgLoss, lossPriorTrade)
		}
	}

	// Equity final neto descontando también estCloseNetFee del snapshot si OpenAtEnd == true (Refuerzo R6).
	var finalNetAmt domain.Amount
	if len(in.Samples) > 0 {
		finalNetAmt = in.Samples[len(in.Samples)-1].NetEquity()
		if openAtEnd {
			finalNetAmt = finalNetAmt.Sub(estCloseNetFee)
		}
	} else {
		finalNetAmt = in.InitialCapital
		for _, c := range cycles {
			finalNetAmt = finalNetAmt.Add(c.NetPnL)
		}
	}
	m.FinalNetEquityUSDT = finalNetAmt.ToFloat()

	if initCapUSDT > 0 {
		m.TotalReturnPct = (m.FinalNetEquityUSDT - initCapUSDT) / initCapUSDT
		if m.FinalNetEquityUSDT <= 0 {
			m.CAGR = -1.0
		} else if evalDurMs > 0 {
			years := float64(evalDurMs) / yearInMs
			m.CAGR = math.Pow(m.FinalNetEquityUSDT/initCapUSDT, 1.0/years) - 1.0
		}
	}

	// Drawdown intra-vela (DDTracker neto) y pico-a-valle de curva (NetEquity).
	m.MaxDDIntraVela = in.DDTracker.MaxDrawdownPct().ToFloat()
	m.MaxDDCurva = computeCurveMaxDD(in.Samples, openAtEnd, estCloseNetFee)
	m.EffectiveMaxDD = math.Max(m.MaxDDIntraVela, m.MaxDDCurva)

	if initCapUSDT > 0 {
		m.Calmar = m.CAGR / math.Max(m.EffectiveMaxDD, CalmarDrawdownFloor)
	}

	// Retornos diarios UTC por bucket exacto: dayIdx = (ts.Raw() - 1) / DayInMs.
	dailyRets := computeDailyReturnsUTC(in.Samples, openAtEnd, estCloseNetFee)
	m.DailyReturnsCount = len(dailyRets)
	if len(dailyRets) > 0 {
		mean, stdDev, downsideDev, skew, kurt := computeDailyMoments(dailyRets)
		m.DailySkewness = skew
		m.DailyKurtosis = kurt
		sqrtAnn := math.Sqrt(annDays)
		m.Sharpe = (mean / math.Max(stdDev, DailySigmaFloor)) * sqrtAnn
		m.Sortino = (mean / math.Max(downsideDev, DailySigmaFloor)) * sqrtAnn
	}

	// Comparación contra Buy & Hold.
	if in.HasBuyAndHold {
		m.BuyAndHoldCAGR = in.BuyAndHoldCAGR
		m.BuyAndHoldMaxDD = in.BuyAndHoldMaxDD
	} else if in.FirstCandle.Close > 0 && in.LastCandle.Close > 0 && evalDurMs > 0 {
		bhRatio := in.LastCandle.Close.ToFloat() / in.FirstCandle.Close.ToFloat()
		years := float64(evalDurMs) / yearInMs
		if bhRatio <= 0 {
			m.BuyAndHoldCAGR = -1.0
		} else {
			m.BuyAndHoldCAGR = math.Pow(bhRatio, 1.0/years) - 1.0
		}
	}
	m.ExcessCAGR = m.CAGR - m.BuyAndHoldCAGR

	stratRatio := 1.0
	if initCapUSDT > 0 {
		stratRatio = math.Max(m.FinalNetEquityUSDT/initCapUSDT, 1e-9)
	}
	bhPriceRatio := 1.0
	if in.FirstCandle.Close > 0 && in.LastCandle.Close > 0 {
		bhPriceRatio = math.Max(in.LastCandle.Close.ToFloat()/in.FirstCandle.Close.ToFloat(), 1e-9)
	} else if evalDurMs > 0 && m.BuyAndHoldCAGR > -1.0 {
		years := float64(evalDurMs) / yearInMs
		bhPriceRatio = math.Max(math.Pow(1.0+m.BuyAndHoldCAGR, years), 1e-9)
	}
	m.TimingExcess = math.Log(stratRatio) - m.ExposurePct*math.Log(bhPriceRatio)

	m.Regime = ClassifyRegime(m.BuyAndHoldCAGR, bullTh, bearTh)
	m.ProfileTag = ClassifyStrategyProfile(
		m.TotalTrades, m.OpenAtEnd, m.TradesPerYear, m.ExposurePct, m.WinRate, m.Payoff, lowFreq,
	)

	sanitizeRunMetrics(&m)
	return m
}

// ApplyDeflatedSharpe calcula en post-procesamiento O(M) el Deflated Sharpe Ratio de Bailey & López de Prado
// mediante math.Erfc en [0, 1] sobre las M celdas válidas de un período (Acuerdo M4).
func ApplyDeflatedSharpe(metricsSlice []RunMetrics) {
	if len(metricsSlice) == 0 {
		return
	}

	// Paso 1: calcular media y varianza transversal de Sharpe entre celdas activas.
	var sumSR float64
	activeCount := 0
	for i := range metricsSlice {
		if metricsSlice[i].TotalTrades > 0 || metricsSlice[i].OpenAtEnd {
			sumSR += metricsSlice[i].Sharpe
			activeCount++
		}
	}
	if activeCount == 0 {
		for i := range metricsSlice {
			metricsSlice[i].DeflatedSharpe = 0
		}
		return
	}

	meanSR := sumSR / float64(activeCount)
	var sumSq float64
	for i := range metricsSlice {
		if metricsSlice[i].TotalTrades > 0 || metricsSlice[i].OpenAtEnd {
			d := metricsSlice[i].Sharpe - meanSR
			sumSq += d * d
		}
	}

	var srStar float64
	if activeCount >= 2 {
		stdSR := math.Sqrt(sumSq / float64(activeCount-1))
		if stdSR > 1e-12 {
			mF := float64(activeCount)
			z1 := normInvCDF(1.0 - 1.0/mF)
			z2 := normInvCDF(1.0 - 1.0/(mF*math.E))
			srStar = stdSR * ((1.0-eulerMascheroni)*z1 + eulerMascheroni*z2)
		}
	}

	// Paso 2: evaluar probabilidad acumulada normal vía 0.5 * math.Erfc(-z / math.Sqrt2) en [0, 1].
	sqrtAnn := math.Sqrt(DefaultAnnualizationDays)
	for i := range metricsSlice {
		m := &metricsSlice[i]
		if m.TotalTrades == 0 && !m.OpenAtEnd {
			m.DeflatedSharpe = 0
			continue
		}
		srObs := m.Sharpe / sqrtAnn
		srStarObs := srStar / sqrtAnn
		var z float64
		if m.DailyReturnsCount >= 2 {
			kurt := m.DailyKurtosis
			if kurt <= 0 {
				kurt = 3.0
			}
			denomSq := 1.0 - m.DailySkewness*srObs + ((kurt-1.0)/4.0)*srObs*srObs
			if denomSq <= 1e-12 {
				denomSq = 1.0
			}
			z = (srObs - srStarObs) * math.Sqrt(float64(m.DailyReturnsCount-1)) / math.Sqrt(denomSq)
		} else {
			z = m.Sharpe - srStar
		}
		dsr := 0.5 * math.Erfc(-z/math.Sqrt2)
		if math.IsNaN(dsr) || dsr < 0 {
			dsr = 0
		} else if dsr > 1 {
			dsr = 1
		}
		m.DeflatedSharpe = dsr
	}
}

// ComputeBuyAndHoldStats calcula CAGR y máximo drawdown pico-a-valle de Buy & Hold sobre el tramo de velas [evalStartMs, evalEndMs).
func ComputeBuyAndHoldStats(candles []domain.Candle, evalStartMs, evalEndMs domain.Timestamp) (cagr float64, maxDD float64) {
	if len(candles) == 0 {
		return 0, 0
	}
	var firstClose, lastClose, peak float64
	found := false
	for _, c := range candles {
		if evalStartMs > 0 && c.Timestamp < evalStartMs {
			continue
		}
		if evalEndMs > 0 && c.Timestamp >= evalEndMs {
			break
		}
		cl := c.Close.ToFloat()
		if cl <= 0 {
			continue
		}
		if !found {
			firstClose = cl
			peak = cl
			found = true
		}
		lastClose = cl
		hi := c.High.ToFloat()
		lo := c.Low.ToFloat()
		if hi > peak {
			peak = hi
		} else if cl > peak {
			peak = cl
		}
		if peak > 0 && lo > 0 && lo < peak {
			dd := (peak - lo) / peak
			if dd > maxDD {
				maxDD = dd
			}
		}
	}
	if !found || firstClose <= 0 {
		return 0, 0
	}
	durMs := evalEndMs.Sub(evalStartMs)
	if durMs <= 0 {
		durMs = candles[len(candles)-1].Timestamp.Sub(candles[0].Timestamp)
	}
	if durMs > 0 && lastClose > 0 {
		years := float64(durMs) / yearInMs
		cagr = math.Pow(lastClose/firstClose, 1.0/years) - 1.0
	}
	return finiteOrZero(cagr), finiteOrZero(maxDD)
}

func computeCurveMaxDD(samples []ledger.EquitySample, openAtEnd bool, estCloseNetFee domain.Amount) float64 {
	if len(samples) == 0 {
		return 0
	}
	var peak, maxDD float64
	lastIdx := len(samples) - 1
	for i, s := range samples {
		eqAmt := s.NetEquity()
		if i == lastIdx && openAtEnd {
			eqAmt = eqAmt.Sub(estCloseNetFee)
		}
		eq := eqAmt.ToFloat()
		if eq > peak {
			peak = eq
		} else if peak > 0 {
			dd := (peak - eq) / peak
			if dd > maxDD {
				maxDD = dd
			}
		}
	}
	return maxDD
}

func computeDailyReturnsUTC(samples []ledger.EquitySample, openAtEnd bool, estCloseNetFee domain.Amount) []float64 {
	if len(samples) < 2 {
		return nil
	}
	type dayPoint struct {
		dayIdx int64
		equity float64
	}
	days := make([]dayPoint, 0, len(samples)/24+2)
	lastIdx := len(samples) - 1

	for i, s := range samples {
		tsRaw := s.Timestamp.Raw()
		var dayIdx int64
		if tsRaw > 0 {
			dayIdx = (tsRaw - 1) / DayInMs
		} else {
			dayIdx = tsRaw / DayInMs
		}
		eqAmt := s.NetEquity()
		if i == lastIdx && openAtEnd {
			eqAmt = eqAmt.Sub(estCloseNetFee)
		}
		eq := eqAmt.ToFloat()
		if len(days) > 0 && days[len(days)-1].dayIdx == dayIdx {
			days[len(days)-1].equity = eq
		} else {
			days = append(days, dayPoint{dayIdx: dayIdx, equity: eq})
		}
	}

	if len(days) < 2 {
		return nil
	}
	rets := make([]float64, 0, len(days)-1)
	for i := 1; i < len(days); i++ {
		prev := days[i-1].equity
		if prev > 0 {
			rets = append(rets, (days[i].equity-prev)/prev)
		} else {
			rets = append(rets, 0)
		}
	}
	return rets
}

func computeDailyMoments(rets []float64) (mean, stdDev, downsideDev, skew, kurt float64) {
	n := float64(len(rets))
	if n == 0 {
		return 0, 0, 0, 0, 3.0
	}
	var sum float64
	for _, r := range rets {
		sum += r
	}
	mean = sum / n

	var sumSq, sumDownSq, sumCube, sumQuad float64
	for _, r := range rets {
		d := r - mean
		d2 := d * d
		sumSq += d2
		sumCube += d2 * d
		sumQuad += d2 * d2
		if r < 0 {
			sumDownSq += r * r
		}
	}

	if len(rets) >= 2 {
		stdDev = math.Sqrt(sumSq / (n - 1.0))
	}
	downsideDev = math.Sqrt(sumDownSq / n)

	popVar := sumSq / n
	if popVar > 1e-24 {
		popStd := math.Sqrt(popVar)
		skew = (sumCube / n) / (popStd * popStd * popStd)
		kurt = (sumQuad / n) / (popVar * popVar)
	} else {
		skew = 0
		kurt = 3.0
	}
	return mean, stdDev, downsideDev, finiteOrZero(skew), finiteOrZero(kurt)
}

// normInvCDF computes the inverse standard normal CDF (Acklam's rational approximation, accuracy ~1e-9).
func normInvCDF(p float64) float64 {
	if p <= 0 {
		return -8.0
	}
	if p >= 1 {
		return 8.0
	}
	const (
		a1 = -3.969683028665376e+01
		a2 = 2.209460984245205e+02
		a3 = -2.759285104469687e+02
		a4 = 1.383577518672690e+02
		a5 = -3.066479806614716e+01
		a6 = 2.506628277459239e+00

		b1 = -5.447609879822406e+01
		b2 = 1.615858368580409e+02
		b3 = -1.556989798598866e+02
		b4 = 6.680131188771972e+01
		b5 = -1.328068155288572e+01

		c1 = -7.784894002430293e-03
		c2 = -3.223964580411365e-01
		c3 = -2.400758277161838e+00
		c4 = -2.549732539343734e+00
		c5 = 4.374664141464968e+00
		c6 = 2.938163982698783e+00

		d1 = 7.784695709041462e-03
		d2 = 3.224671290700398e-01
		d3 = 2.445134137142996e+00
		d4 = 3.754408661907416e+00

		pLow  = 0.02425
		pHigh = 1.0 - pLow
	)

	if p < pLow {
		q := math.Sqrt(-2.0 * math.Log(p))
		return (((((c1*q+c2)*q+c3)*q+c4)*q+c5)*q + c6) / ((((d1*q+d2)*q+d3)*q+d4)*q + 1.0)
	}
	if p <= pHigh {
		q := p - 0.5
		r := q * q
		return (((((a1*r+a2)*r+a3)*r+a4)*r+a5)*r + a6) * q / (((((b1*r+b2)*r+b3)*r+b4)*r+b5)*r + 1.0)
	}
	q := math.Sqrt(-2.0 * math.Log(1.0-p))
	return -(((((c1*q+c2)*q+c3)*q+c4)*q+c5)*q + c6) / ((((d1*q+d2)*q+d3)*q+d4)*q + 1.0)
}

func finiteOrZero(v float64) float64 {
	if math.IsNaN(v) || math.IsInf(v, 0) {
		return 0
	}
	return v
}

func sanitizeRunMetrics(m *RunMetrics) {
	m.TradesPerYear = finiteOrZero(m.TradesPerYear)
	m.WinRate = finiteOrZero(m.WinRate)
	m.ProfitFactor = finiteOrZero(m.ProfitFactor)
	m.ExpectancyUSDT = finiteOrZero(m.ExpectancyUSDT)
	m.ExpectancyPct = finiteOrZero(m.ExpectancyPct)
	m.Payoff = finiteOrZero(m.Payoff)
	m.AvgHoldHours = finiteOrZero(m.AvgHoldHours)
	m.ExposurePct = finiteOrZero(m.ExposurePct)
	m.FeesFundingDragPct = finiteOrZero(m.FeesFundingDragPct)
	m.InitialCapitalUSDT = finiteOrZero(m.InitialCapitalUSDT)
	m.FinalNetEquityUSDT = finiteOrZero(m.FinalNetEquityUSDT)
	m.TotalReturnPct = finiteOrZero(m.TotalReturnPct)
	m.CAGR = finiteOrZero(m.CAGR)
	m.MaxDDIntraVela = finiteOrZero(m.MaxDDIntraVela)
	m.MaxDDCurva = finiteOrZero(m.MaxDDCurva)
	m.EffectiveMaxDD = finiteOrZero(m.EffectiveMaxDD)
	m.Sharpe = finiteOrZero(m.Sharpe)
	m.Sortino = finiteOrZero(m.Sortino)
	m.Calmar = finiteOrZero(m.Calmar)
	m.DailySkewness = finiteOrZero(m.DailySkewness)
	m.DailyKurtosis = finiteOrZero(m.DailyKurtosis)
	m.BuyAndHoldCAGR = finiteOrZero(m.BuyAndHoldCAGR)
	m.BuyAndHoldMaxDD = finiteOrZero(m.BuyAndHoldMaxDD)
	m.ExcessCAGR = finiteOrZero(m.ExcessCAGR)
	m.TimingExcess = finiteOrZero(m.TimingExcess)
	m.DeflatedSharpe = finiteOrZero(m.DeflatedSharpe)
}
