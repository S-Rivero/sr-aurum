package venue

import "sr-aurum/pkg/domain"

// DefaultMaintMarginRate es la tasa estándar de margen de mantenimiento (0.4% en escala 1e-8).
const DefaultMaintMarginRate domain.Rate = 400_000

// CalculateMaintenanceMargin calcula el margen de mantenimiento requerido para un nocional dado (entryPrice * qty * mmr).
func CalculateMaintenanceMargin(entryPrice domain.Price, qty domain.Qty, mmr domain.Rate) domain.Amount {
	if mmr <= 0 {
		mmr = DefaultMaintMarginRate
	}
	notional := entryPrice.Mul(qty)
	return domain.AmountFromRaw(domain.MulDiv(notional.Raw(), mmr.Raw(), domain.Scale))
}

// CalculateIsolatedLiqPrice calcula el precio teórico de liquidación en modo aislado descontando el margen de mantenimiento.
func CalculateIsolatedLiqPrice(side domain.Side, entryPrice domain.Price, qty domain.Qty, lockedMargin domain.Amount, mmr domain.Rate) domain.Price {
	if qty <= 0 || entryPrice <= 0 {
		return 0
	}
	maint := CalculateMaintenanceMargin(entryPrice, qty, mmr)
	buffer := lockedMargin.Sub(maint)
	deltaPrice := domain.PriceFromRaw(domain.MulDiv(buffer.Raw(), domain.Scale, qty.Raw()))

	switch side {
	case domain.SideLong:
		if deltaPrice >= entryPrice {
			return 0
		}
		return entryPrice - deltaPrice
	case domain.SideShort:
		return entryPrice + deltaPrice
	default:
		return 0
	}
}

// MaxIsolatedLossExceedsMargin retorna true si la pérdida latente a fillPrice iguala o supera el margen aislado bloqueado.
func MaxIsolatedLossExceedsMargin(pos Position, fillPrice domain.Price) bool {
	if !pos.IsOpen || pos.Qty <= 0 {
		return false
	}
	var loss domain.Amount
	switch pos.Side {
	case domain.SideLong:
		if fillPrice >= pos.EntryPrice {
			return false
		}
		loss = (pos.EntryPrice - fillPrice).Mul(pos.Qty)
	case domain.SideShort:
		if fillPrice <= pos.EntryPrice {
			return false
		}
		loss = (fillPrice - pos.EntryPrice).Mul(pos.Qty)
	default:
		return false
	}
	return loss >= pos.LockedMargin
}
