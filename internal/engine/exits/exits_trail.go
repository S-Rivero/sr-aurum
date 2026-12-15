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

// TrailAndRatchetConfig configura el Stop Loss fijo inicial, trailing porcentual, escalones de trinquete y múltiplos ATR.
type TrailAndRatchetConfig struct {
	FixedStopCapitalPct   domain.Rate
	TrailingActivationROI domain.Rate
	TrailingDistanceROI   domain.Rate
	StopATRMult           domain.Rate
	ChandelierATRMult     domain.Rate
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

// ComputeInitialStopPriceWithATR calcula el Stop Loss inicial combinando el tope fijo porcentual sobre margen
// (Invariante 12) con un múltiplo dinámico de ATR (stopATRMult * atrPrice), eligiendo siempre el stop más protector.
func ComputeInitialStopPriceWithATR(
	side domain.Side,
	entryPrice domain.Price,
	leverage int64,
	fixedStopCapitalPct domain.Rate,
	atrPrice domain.Price,
	stopATRMult domain.Rate,
	tickSize domain.Price,
) domain.Price {
	fixedStop := ComputeInitialStopPrice(side, entryPrice, leverage, fixedStopCapitalPct, tickSize)
	if stopATRMult <= 0 || atrPrice <= 0 || entryPrice <= 0 {
		return fixedStop
	}
	atrDelta := domain.PriceFromRaw(domain.MulDiv(atrPrice.Raw(), stopATRMult.Raw(), domain.Scale))
	if atrDelta <= 0 {
		return fixedStop
	}
	switch side {
	case domain.SideLong:
		if atrDelta >= entryPrice {
			return fixedStop
		}
		atrStop := (entryPrice - atrDelta).QuantizeFloor(tickSize)
		if fixedStop == 0 || atrStop > fixedStop {
			return atrStop
		}
		return fixedStop
	case domain.SideShort:
		atrStop := (entryPrice + atrDelta).QuantizeCeil(tickSize)
		if fixedStop == 0 || atrStop < fixedStop {
			return atrStop
		}
		return fixedStop
	default:
		return fixedStop
	}
}

// UpdateChandelierStop actualiza el Stop Loss siguiendo el Chandelier Exit (peakPrice +/- chandelierATRMult * atrPrice)
// respetando estrictamente la ley del trinquete (el stop solo avanza a favor de la posición, jamás retrocede).
func UpdateChandelierStop(
	c1m domain.Candle,
	pos *venue.Position,
	peakPrice *domain.Price,
	atrPrice domain.Price,
	chandelierATRMult domain.Rate,
	tickSize domain.Price,
) {
	if pos == nil || !pos.IsOpen || chandelierATRMult <= 0 || atrPrice <= 0 {
		return
	}
	atrDelta := domain.PriceFromRaw(domain.MulDiv(atrPrice.Raw(), chandelierATRMult.Raw(), domain.Scale))
	if atrDelta <= 0 {
		return
	}
	switch pos.Side {
	case domain.SideLong:
		if c1m.High > *peakPrice {
			*peakPrice = c1m.High
		}
		if atrDelta >= *peakPrice {
			return
		}
		cand := ((*peakPrice) - atrDelta).QuantizeFloor(tickSize)
		if cand > pos.StopPrice {
			pos.StopPrice = cand
		}
	case domain.SideShort:
		if c1m.Low < *peakPrice {
			*peakPrice = c1m.Low
		}
		cand := ((*peakPrice) + atrDelta).QuantizeCeil(tickSize)
		if pos.StopPrice == 0 || cand < pos.StopPrice {
			pos.StopPrice = cand
		}
	}
}
