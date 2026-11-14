package exits

import (
	"sr-aurum/internal/engine/venue"
	"sr-aurum/pkg/domain"
)

// StageReaction define las 4 reacciones posibles al alcanzar un escalón de Take Profit parcial.
type StageReaction uint8

// Reacciones soportadas al alcanzar TargetCapitalROI en un escalón de Take Profit.
const (
	ReactionClose100Pct StageReaction = iota + 1
	ReactionClosePartialPct
	ReactionMoveSLToBreakeven
	ReactionCancelRemaining
)

// TPStage define un escalón individual de Take Profit.
type TPStage struct {
	TargetCapitalROI domain.Rate
	Reaction         StageReaction
	ClosePct         domain.Rate
	MoveToBreakeven  bool
}

// DCALevel define un escalón de compra en la Escalera DCA a la baja.
type DCALevel struct {
	DropCapitalROI domain.Rate
	WeightPct      domain.Rate
}

// TargetPriceForStage calcula el precio objetivo del activo para un TPStage dado entryPrice, side y leverage.
func TargetPriceForStage(side domain.Side, entryPrice domain.Price, leverage int64, targetCapitalROI domain.Rate, tickSize domain.Price) domain.Price {
	if entryPrice <= 0 {
		return 0
	}
	if leverage < 1 {
		leverage = 1
	}

	delta := domain.PriceFromRaw(domain.MulDiv(entryPrice.Raw(), targetCapitalROI.Raw(), domain.Scale*leverage))
	switch side {
	case domain.SideLong:
		return (entryPrice + delta).QuantizeCeil(tickSize)
	case domain.SideShort:
		res := (entryPrice - delta).QuantizeFloor(tickSize)
		if res < 0 {
			return 0
		}
		return res
	default:
		return 0
	}
}

// ResolvePartialCloseQty calcula la cantidad exacta a cerrar en un escalón de TP aplicando la Regla Anti-Dust.
func ResolvePartialCloseQty(pos venue.Position, reaction StageReaction, closePct domain.Rate, lotSize domain.Qty) domain.Qty {
	if !pos.IsOpen || pos.Qty <= 0 {
		return 0
	}
	if reaction == ReactionClose100Pct {
		return pos.Qty
	}
	if reaction != ReactionClosePartialPct {
		return 0
	}

	baseQty := pos.InitialQty
	if baseQty <= 0 {
		baseQty = pos.Qty
	}

	cand := domain.QtyFromRaw(domain.MulDiv(baseQty.Raw(), closePct.Raw(), domain.Scale)).QuantizeFloor(lotSize)
	if cand <= 0 {
		cand = lotSize
	}

	if cand >= pos.Qty || (lotSize > 0 && pos.Qty.Sub(cand) < lotSize) {
		return pos.Qty
	}
	return cand
}

// ValidateDCALadder verifica antes de abrir la operación que una escalera DCA sea segura frente a liquidación.
func ValidateDCALadder(side domain.Side, initialEntryPrice domain.Price, leverage int64, totalBudgetUSDT domain.Amount, levels []DCALevel, mmr domain.Rate, lotSize domain.Qty) bool {
	if len(levels) == 0 || !side.IsValid() || initialEntryPrice <= 0 || totalBudgetUSDT <= 0 {
		return false
	}
	if leverage < 1 {
		leverage = 1
	}

	var accQty domain.Qty
	var accMargin domain.Amount
	var accNotional domain.Amount
	var prevLiqPrice domain.Price

	for k := 0; k < len(levels); k++ {
		lvl := levels[k]
		if lvl.WeightPct <= 0 || lvl.DropCapitalROI < 0 {
			return false
		}

		delta := domain.PriceFromRaw(domain.MulDiv(initialEntryPrice.Raw(), lvl.DropCapitalROI.Raw(), domain.Scale*leverage))
		var lvlPrice domain.Price
		if side == domain.SideLong {
			lvlPrice = initialEntryPrice - delta
		} else {
			lvlPrice = initialEntryPrice + delta
		}
		if lvlPrice <= 0 {
			return false
		}

		if k > 0 {
			if side == domain.SideLong && lvlPrice <= prevLiqPrice {
				return false
			}
			if side == domain.SideShort && prevLiqPrice > 0 && lvlPrice >= prevLiqPrice {
				return false
			}
		}

		lvlMargin := domain.AmountFromRaw(domain.MulDiv(totalBudgetUSDT.Raw(), lvl.WeightPct.Raw(), domain.Scale))
		if lvlMargin <= 0 {
			return false
		}

		lvlQty := domain.QtyFromRaw(domain.MulDiv(lvlMargin.Raw()*leverage, domain.Scale, lvlPrice.Raw())).QuantizeFloor(lotSize)
		if lvlQty <= 0 {
			return false
		}

		accNotional = accNotional.Add(lvlPrice.Mul(lvlQty))
		accQty = accQty.Add(lvlQty)
		accMargin = accMargin.Add(lvlMargin)

		wap := domain.PriceFromRaw(domain.MulDiv(accNotional.Raw(), domain.Scale, accQty.Raw()))
		prevLiqPrice = venue.CalculateIsolatedLiqPrice(side, wap, accQty, accMargin, mmr)
	}

	return true
}
