package venue

import "sr-aurum/pkg/domain"

// DefaultMaintMarginRate es la tasa de margen de mantenimiento estándar de Binance USD-M (0.4% = 40 bps = 400_000 en escala 1e-8).
const DefaultMaintMarginRate domain.Rate = 400_000

// CalculateMaintenanceMargin calcula el margen de mantenimiento requerido sobre el nocional de la posición:
// notional = entryPrice.Mul(qty); maintMargin = MulDiv(notional, mmr, Scale).
// Si mmr <= 0, utiliza DefaultMaintMarginRate.
func CalculateMaintenanceMargin(entryPrice domain.Price, qty domain.Qty, mmr domain.Rate) domain.Amount {
	// TODO: implementar en T12
	return 0
}

// CalculateIsolatedLiqPrice calcula el precio de liquidación en Margen Aislado para una posición abierta.
// En VenueSpot o si leverage <= 1 y lockedMargin >= entryPrice.Mul(qty) en Long, retorna 0 (sin liquidación).
// En Long: el precio donde la pérdida no realizada (entryPrice - liqPrice)*qty iguala (lockedMargin - maintMargin).
// En Short: el precio donde la pérdida no realizada (liqPrice - entryPrice)*qty iguala (lockedMargin - maintMargin).
func CalculateIsolatedLiqPrice(side domain.Side, entryPrice domain.Price, qty domain.Qty, lockedMargin domain.Amount, mmr domain.Rate) domain.Price {
	// TODO: implementar en T12
	return 0
}

// MaxIsolatedLossExceedsMargin verifica si ejecutar un cierre al precio fillPrice genera una pérdida bruta
// mayor o igual al lockedMargin de la posición (lo cual dispara liquidación topada en -lockedMargin).
func MaxIsolatedLossExceedsMargin(pos Position, fillPrice domain.Price) bool {
	// TODO: implementar en T12
	return false
}
