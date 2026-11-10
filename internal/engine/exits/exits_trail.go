package exits

import (
	"sr-aurum/internal/engine/venue"
	"sr-aurum/pkg/domain"
)

// MaxFixedStopCapitalRate es el tope máximo permitido para el Stop Loss fijo sobre el capital puesto en la operación (30% = 30_000_000 en escala 1e-8).
const MaxFixedStopCapitalRate domain.Rate = 30_000_000

// RatchetStep define un escalón discreto de trinquete: al alcanzar TriggerCapitalROI sobre el margen puesto,
// el Stop Loss se asegura al nivel LockCapitalROI sobre el margen puesto.
type RatchetStep struct {
	TriggerCapitalROI domain.Rate // Ganancia sobre el capital puesto que activa el escalón (ej. +20% = 0.20)
	LockCapitalROI    domain.Rate // Ganancia mínima sobre el capital puesto donde se clava el Stop (ej. +10% = 0.10)
}

// TrailAndRatchetConfig agrupa las configuraciones de Stop Loss Fijo, Trailing Stop y Trinquete (Ratchet).
// Todos los porcentajes (Rate) están expresados sobre el capital arriesgado en la operación (se dividen por Leverage para obtener variación del activo).
type TrailAndRatchetConfig struct {
	FixedStopCapitalPct   domain.Rate   // Ej. 0.10 = perder 10% del margen puesto (se capea a MaxFixedStopCapitalRate = 30%)
	TrailingActivationROI domain.Rate   // Ganancia sobre el margen puesto para activar el trailing (0 = desactivado)
	TrailingDistanceROI   domain.Rate   // Distancia de seguimiento expresada sobre el margen puesto
	RatchetSteps          []RatchetStep // Escalones de trinquete ordenados
}

// ComputeInitialStopPrice calcula el precio inicial del Stop Loss Fijo a partir del precio de entrada, el lado y el apalancamiento.
// Aplica el tope duro de 30% sobre el capital puesto (effRate = min(fixedStopCapitalPct, MaxFixedStopCapitalRate)).
// Variación de precio del activo: deltaPrice = MulDiv(entryPrice, effRate, Scale * leverage).
// En Long: entryPrice - deltaPrice (cuantizado con QuantizeFloor(tickSize)).
// En Short: entryPrice + deltaPrice (cuantizado con QuantizeCeil(tickSize)).
func ComputeInitialStopPrice(side domain.Side, entryPrice domain.Price, leverage int64, fixedStopCapitalPct domain.Rate, tickSize domain.Price) domain.Price {
	// TODO: implementar en T19
	return 0
}

// UpdateMonotonicStop ejecuta la Fase 2 del minuto (Ley del Trinquete):
// Calcula los candidatos de Stop (Ratchet y TrailingStop usando el extremo favorable c1m.High en Long / c1m.Low en Short,
// actualizando peakPrice por puntero) y actualiza pos.StopPrice de forma estrictamente monotónica
// (en Long: pos.StopPrice = max(pos.StopPrice, candidatos); en Short: pos.StopPrice = min(pos.StopPrice, candidatos)).
func UpdateMonotonicStop(c1m domain.Candle, pos *venue.Position, peakPrice *domain.Price, cfg TrailAndRatchetConfig, tickSize domain.Price) {
	// TODO: implementar en T19
}
