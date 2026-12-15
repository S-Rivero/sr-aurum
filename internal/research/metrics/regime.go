package metrics

import (
	"sr-aurum/pkg/domain"
)

// StrategyProfileTag etiqueta descriptivamente los 5 perfiles operativos (Acuerdo_C6_v3 + R5 con TradesPerYear configurable).
type StrategyProfileTag string

// Perfiles operativos descriptivos sin huecos ni filtros duros de descarte.
const (
	ProfileLowFreqHolding  StrategyProfileTag = "LOW_FREQ_HOLDING"
	ProfileSniperLowFreq   StrategyProfileTag = "SNIPER_LOW_FREQ"
	ProfileAsymmetricTrend StrategyProfileTag = "ASYMMETRIC_TREND"
	ProfileBalanced        StrategyProfileTag = "BALANCED"
	ProfileInactive        StrategyProfileTag = "INACTIVE"
)

// ClassifyRegime categoriza el régimen macro de un período histórico (BULL, BEAR o LATERAL) según su BuyAndHoldCAGR.
func ClassifyRegime(buyAndHoldCAGR, bullThreshold, bearThreshold float64) domain.MarketRegime {
	if buyAndHoldCAGR > bullThreshold {
		return domain.RegimeBull
	}
	if buyAndHoldCAGR < bearThreshold {
		return domain.RegimeBear
	}
	return domain.RegimeLateral
}

// ClassifyStrategyProfile clasifica una estrategia en uno de los 5 perfiles descriptivos utilizando la frecuencia
// anualizada de trades (TradesPerYear) contra lowFreqMaxTradesPerYear, ExposurePct, WinRate y Payoff (Acuerdo R5).
func ClassifyStrategyProfile(
	totalTrades int,
	openAtEnd bool,
	tradesPerYear float64,
	exposurePct float64,
	winRate float64,
	payoff float64,
	lowFreqMaxTradesPerYear float64,
) StrategyProfileTag {
	if totalTrades == 0 && !openAtEnd {
		return ProfileInactive
	}
	if lowFreqMaxTradesPerYear <= 0 {
		lowFreqMaxTradesPerYear = DefaultLowFreqTradesPerYear
	}
	if tradesPerYear < lowFreqMaxTradesPerYear {
		if exposurePct >= 0.50 {
			return ProfileLowFreqHolding
		}
		return ProfileSniperLowFreq
	}
	if winRate < 0.45 && payoff >= 2.0 {
		return ProfileAsymmetricTrend
	}
	return ProfileBalanced
}
