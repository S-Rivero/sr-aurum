package exits

import (
	"sr-aurum/internal/engine/venue"
	"sr-aurum/pkg/domain"
)

const MaxFixedStopCapitalRate domain.Rate = 30_000_000

type RatchetStep struct {
	TriggerCapitalROI domain.Rate
	LockCapitalROI    domain.Rate
}

type TrailAndRatchetConfig struct {
	FixedStopCapitalPct   domain.Rate
	TrailingActivationROI domain.Rate
	TrailingDistanceROI   domain.Rate
	RatchetSteps          []RatchetStep
}

func ComputeInitialStopPrice(side domain.Side, entryPrice domain.Price, leverage int64, fixedStopCapitalPct domain.Rate, tickSize domain.Price) domain.Price {
	if fixedStopCapitalPct <= 0 || entryPrice <= 0 {
		return 0
	}
	if leverage < 1 {
		leverage = 1
	}
	effRate := fixedStopCapitalPct
	if effRate > MaxFixedStopCapitalRate {
		effRate = MaxFixedStopCapitalRate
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
