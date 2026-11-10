package venue

import "sr-aurum/pkg/domain"

// FundingSettlement describe el resultado contable de aplicar un evento de Funding sobre una posición abierta.
type FundingSettlement struct {
	Cashflow           domain.Amount // Positivo si la posición cobra funding; negativo si paga
	DeductedFromCash   domain.Amount // Monto descontado de AvailableBalance (>= 0)
	DeductedFromMargin domain.Amount // Déficit descontado de pos.LockedMargin cuando AvailableBalance llegó a 0 (>= 0)
	TriggeredLiq       bool          // True si la reducción de LockedMargin dejó a la posición en liquidación
}

// ComputeFundingCashflow calcula el flujo de caja de un evento de Funding para la posición pos.
// Si event.HasMarkPrice == true, usa event.MarkPrice; en caso contrario usa fallbackOpenPrice (c1m.Open).
// Nocional = refPrice.Mul(pos.Qty); magnitude = MulDiv(notional, event.Rate, Scale).
// Si Rate > 0: Long paga (-magnitude) y Short cobra (+magnitude). Si Rate < 0: Long cobra y Short paga.
func ComputeFundingCashflow(pos Position, event domain.FundingEvent, fallbackOpenPrice domain.Price) domain.Amount {
	// TODO: implementar en T13
	return 0
}

// ApplyFundingCascade aplica el flujo de Funding sobre availableCash y pos (por puntero), ejecutando la cascada
// AvailableBalance -> LockedMargin cuando la posición debe pagar más que el saldo libre disponible,
// recalculando pos.LiqPrice y marcando TriggeredLiq si pos.LockedMargin <= MaintMargin.
func ApplyFundingCascade(availableCash *domain.Amount, pos *Position, cashflow domain.Amount, mmr domain.Rate) FundingSettlement {
	// TODO: implementar en T13
	return FundingSettlement{}
}
