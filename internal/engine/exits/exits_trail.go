package exits

import (
	"sr-aurum/internal/engine/venue"
	"sr-aurum/pkg/domain"
)

// MaxFixedStopCapitalRate limita el Stop Loss inicial al 30% del capital en riesgo (escala 1e-8).
const MaxFixedStopCapitalRate domain.Rate = 30_000_000

// RatchetStep define un escalón de trinquete que bloquea ganancia mínima al alcanzar un ROI sobre margen.
type RatchetStep struct {
	TriggerCapitalROI domain.Rate
	LockCapitalROI    domain.Rate
}

// TrailAndRatchetConfig configura el Stop Loss fijo inicial, el trailing stop porcentual y los escalones de trinquete.
type TrailAndRatchetConfig struct {
	FixedStopCapitalPct   domain.Rate
	TrailingActivationROI domain.Rate
	TrailingDistanceROI   domain.Rate
	RatchetSteps          []RatchetStep
}

// ComputeInitialStopPrice calcula el Stop Loss fijo inicial a partir de fixedStopCapitalPct sobre el margen,
// topado en 30% (MaxFixedStopCapitalRate) cuando leverage > 1 y permitiendo hasta < 100% (domain.Scale) cuando leverage == 1,
// cuantizado conservadoramente al tickSize correspondiente.
func ComputeInitialStopPrice(side domain.Side, entryPrice domain.Price, leverage int64, fixedStopCapitalPct domain.Rate, tickSize domain.Price) domain.Price {
	if fixedStopCapitalPct <= 0 || entryPrice <= 0 {
		return 0
	}
	if leverage < 1 {
		leverage = 1
	}
	effRate := fixedStopCapitalPct
	if leverage > 1 {
		if effRate > MaxFixedStopCapitalRate {
			effRate = MaxFixedStopCapitalRate
		}
	} else if effRate >= domain.Rate(domain.Scale) {
		return 0
	}
	delta := domain.PriceFromRaw(domain.MulDiv(entryPrice.Raw(), effRate.Raw(), domain.Scale*leverage))
	switch side {
	case domain.SideLong:
		return (entryPrice - delta).QuantizeFloor(tickSize)
	case domain.SideShort:
		return (entryPrice + delta).QuantizeCeil(tickSize)
	default:
		return 0
	}
}

// UpdateMonotonicStop actualiza peakPrice y ajusta pos.StopPrice aplicando escalones Ratchet y Trailing Stop,
// garantizando la ley del trinquete (el stop solo avanza a favor de la posición, jamás retrocede).
func UpdateMonotonicStop(c1m domain.Candle, pos *venue.Position, peakPrice *domain.Price, cfg TrailAndRatchetConfig, tickSize domain.Price) {
	if pos == nil || !pos.IsOpen {
		return
	}
	lev := pos.Leverage
	if lev < 1 {
		lev = 1
	}

	switch pos.Side {
	case domain.SideLong:
		if c1m.High > *peakPrice {
			*peakPrice = c1m.High
		}
		maxROI := domain.RateFromRaw(domain.MulDiv(((*peakPrice)-pos.EntryPrice).Raw()*lev, domain.Scale, pos.EntryPrice.Raw()))
		for _, step := range cfg.RatchetSteps {
			if maxROI >= step.TriggerCapitalROI {
				lockDelta := domain.PriceFromRaw(domain.MulDiv(pos.EntryPrice.Raw(), step.LockCapitalROI.Raw(), domain.Scale*lev))
				cand := (pos.EntryPrice + lockDelta).QuantizeFloor(tickSize)
				if cand > pos.StopPrice {
					pos.StopPrice = cand
				}
			}
		}
		if cfg.TrailingDistanceROI > 0 && maxROI >= cfg.TrailingActivationROI {
			trailDelta := domain.PriceFromRaw(domain.MulDiv((*peakPrice).Raw(), cfg.TrailingDistanceROI.Raw(), domain.Scale*lev))
			cand := ((*peakPrice) - trailDelta).QuantizeFloor(tickSize)
			if cand > pos.StopPrice {
				pos.StopPrice = cand
			}
		}
	case domain.SideShort:
		if c1m.Low < *peakPrice {
			*peakPrice = c1m.Low
		}
		maxROI := domain.RateFromRaw(domain.MulDiv((pos.EntryPrice-(*peakPrice)).Raw()*lev, domain.Scale, pos.EntryPrice.Raw()))
		for _, step := range cfg.RatchetSteps {
			if maxROI >= step.TriggerCapitalROI {
				lockDelta := domain.PriceFromRaw(domain.MulDiv(pos.EntryPrice.Raw(), step.LockCapitalROI.Raw(), domain.Scale*lev))
				cand := (pos.EntryPrice - lockDelta).QuantizeCeil(tickSize)
				if cand < pos.StopPrice {
					pos.StopPrice = cand
				}
			}
		}
		if cfg.TrailingDistanceROI > 0 && maxROI >= cfg.TrailingActivationROI {
			trailDelta := domain.PriceFromRaw(domain.MulDiv((*peakPrice).Raw(), cfg.TrailingDistanceROI.Raw(), domain.Scale*lev))
			cand := ((*peakPrice) + trailDelta).QuantizeCeil(tickSize)
			if cand < pos.StopPrice {
				pos.StopPrice = cand
			}
		}
	}
}
