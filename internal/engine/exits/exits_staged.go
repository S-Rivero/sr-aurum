package exits

import (
	"sr-aurum/internal/engine/venue"
	"sr-aurum/pkg/domain"
)

// StageReaction define las 4 reacciones posibles al alcanzar un escalón de Take Profit parcial.
type StageReaction uint8

const (
	ReactionClose100Pct StageReaction = iota + 1
	ReactionClosePartialPct
	ReactionMoveSLToBreakeven
	ReactionCancelRemaining
)

// TPStage define un escalón individual de Take Profit (máximo 4 escalones).
type TPStage struct {
	TargetCapitalROI domain.Rate   // Ganancia sobre la plata puesta que dispara el escalón (se divide por Leverage)
	Reaction         StageReaction // Reacción al tocar el escalón
	ClosePct         domain.Rate   // Porcentaje de InitialQty a cerrar (ej. 0.25 = 25%) si Reaction == ReactionClosePartialPct
	MoveToBreakeven  bool          // Si true, además propone mover el StopPrice a EntryPrice para el minuto t+1
}

// DCALevel define un escalón de compra en la Escalera DCA a la baja.
type DCALevel struct {
	DropCapitalROI domain.Rate // Caída porcentual desde el precio inicial (sobre capital o activo)
	WeightPct      domain.Rate // Fracción del presupuesto total DCA asignada a este escalón (la suma de todos debe ser Scale = 1.0)
}

// TargetPriceForStage calcula el precio objetivo del activo para un TPStage dado entryPrice, side y leverage:
// delta = MulDiv(entryPrice, TargetCapitalROI, Scale * leverage).
// En Long: entryPrice + delta (QuantizeCeil(tickSize)). En Short: entryPrice - delta (QuantizeFloor(tickSize)).
func TargetPriceForStage(side domain.Side, entryPrice domain.Price, leverage int64, targetCapitalROI domain.Rate, tickSize domain.Price) domain.Price {
	// TODO: implementar en T20
	return 0
}

// ResolvePartialCloseQty calcula la cantidad exacta a cerrar en un escalón de TP aplicando la Regla Anti-Dust:
//   - Si reaction == ReactionClose100Pct: retorna pos.Qty.
//   - Si reaction == ReactionClosePartialPct: calcula candidate = MulDiv(pos.InitialQty, closePct, Scale).QuantizeFloor(lotSize).
//     Si candidate <= 0, usa lotSize. Si candidate >= pos.Qty o si el remanente (pos.Qty - candidate) < lotSize,
//     retorna pos.Qty (cierra el 100% remanente para no dejar polvo invendible).
func ResolvePartialCloseQty(pos venue.Position, reaction StageReaction, closePct domain.Rate, lotSize domain.Qty) domain.Qty {
	// TODO: implementar en T20
	return 0
}

// ValidateDCALadder verifica antes de abrir la operación que una escalera DCA sea segura frente a liquidación:
// Simula la acumulación de compras nivel por nivel (0..len-1) repartiendo totalBudgetUSDT según WeightPct,
// calculando en cada paso el precio promedio ponderado (WAP) y el LiqPrice aislado acumulado.
// En Long, el precio de entrada del nivel k debe ser estrictamente mayor que el LiqPrice acumulado del nivel k-1.
func ValidateDCALadder(side domain.Side, initialEntryPrice domain.Price, leverage int64, totalBudgetUSDT domain.Amount, levels []DCALevel, mmr domain.Rate, lotSize domain.Qty) bool {
	// TODO: implementar en T20
	return false
}
