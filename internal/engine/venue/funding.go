package venue

import "sr-aurum/pkg/domain"

// FundingSettlement resume el flujo aplicado de Funding y su impacto en caja, margen aislado y liquidación.
type FundingSettlement struct {
	Cashflow           domain.Amount
	DeductedFromCash   domain.Amount
	DeductedFromMargin domain.Amount
	TriggeredLiq       bool
}

// ComputeFundingCashflow calcula el flujo de caja por Funding (+ ingreso / - pago) usando MarkPrice o fallbackOpenPrice.
func ComputeFundingCashflow(pos Position, event domain.FundingEvent, fallbackOpenPrice domain.Price) domain.Amount {
	if !pos.IsOpen || pos.Qty <= 0 || event.Rate == 0 {
		return 0
	}
	refPrice := fallbackOpenPrice
	if event.HasMarkPrice && event.MarkPrice > 0 {
		refPrice = event.MarkPrice
	}
	notional := refPrice.Mul(pos.Qty)
	rawFlow := domain.AmountFromRaw(domain.MulDiv(notional.Raw(), event.Rate.Raw(), domain.Scale))
	if pos.Side == domain.SideLong {
		return -rawFlow
	}
	return rawFlow
}

// ApplyFundingCascade aplica el cashflow de Funding en cascada AvailableCash -> LockedMargin,
// recalculando pos.LiqPrice y marcando TriggeredLiq si el margen cae al nivel de mantenimiento.
func ApplyFundingCascade(availableCash *domain.Amount, pos *Position, cashflow domain.Amount, mmr domain.Rate) FundingSettlement {
	settlement := FundingSettlement{Cashflow: cashflow}
	if cashflow >= 0 {
		*availableCash = availableCash.Add(cashflow)
		return settlement
	}
	cost := -cashflow
	if *availableCash >= cost {
		*availableCash = availableCash.Sub(cost)
		settlement.DeductedFromCash = cost
		return settlement
	}
	paidCash := *availableCash
	shortfall := cost.Sub(paidCash)
	*availableCash = 0
	settlement.DeductedFromCash = paidCash
	if pos != nil && pos.IsOpen {
		if shortfall >= pos.LockedMargin {
			pos.LockedMargin = 0
		} else {
			pos.LockedMargin = pos.LockedMargin.Sub(shortfall)
		}
		pos.LiqPrice = CalculateIsolatedLiqPrice(pos.Side, pos.EntryPrice, pos.Qty, pos.LockedMargin, mmr)
		maint := CalculateMaintenanceMargin(pos.EntryPrice, pos.Qty, mmr)
		settlement.TriggeredLiq = pos.LockedMargin <= maint
	}
	settlement.DeductedFromMargin = shortfall
	return settlement
}
