package metrics

import (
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
	TotalTrades     int
	ClosedTrades    int
	WinningTrades   int
	LosingTrades    int
	OpenAtEnd       bool
	TradesPerYear   float64
	WinRate         float64
	ProfitFactor    float64
	ExpectancyUSDT  float64
	ExpectancyPct   float64
	Payoff          float64
	MaxLosingStreak int
	AvgHoldHours    float64
	ExposurePct     float64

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
	return RunMetrics{}
}

// ApplyDeflatedSharpe calcula en post-procesamiento O(M) el Deflated Sharpe Ratio de Bailey & López de Prado
// mediante math.Erfc en [0, 1] sobre las M celdas válidas de un período (Acuerdo M4).
func ApplyDeflatedSharpe(metricsSlice []RunMetrics) {
}

// ComputeBuyAndHoldStats calcula CAGR y máximo drawdown pico-a-valle de Buy & Hold sobre el tramo de velas [evalStartMs, evalEndMs).
func ComputeBuyAndHoldStats(candles []domain.Candle, evalStartMs, evalEndMs domain.Timestamp) (cagr float64, maxDD float64) {
	return 0, 0
}
