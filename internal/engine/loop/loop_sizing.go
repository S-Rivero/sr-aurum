package loop

import (
	"sr-aurum/internal/engine/exits"
	"sr-aurum/internal/engine/rules"
	"sr-aurum/internal/engine/venue"
	"sr-aurum/pkg/domain"
)

// SizingMode define cómo la estrategia calcula el capital a asignar en cada operación a partir de su Caja.
type SizingMode uint8

const (
	// SizingPctAvailable asigna un porcentaje de la Caja USDT Disponible actual (interés compuesto; ej. 3% scalper, 40% swing).
	SizingPctAvailable SizingMode = iota + 1
	// SizingFixedUSDT asigna siempre un monto fijo en USDT (o porcentaje fijo sobre el Capital Inicial), limitado al saldo disponible.
	SizingFixedUSDT
)

// LoopConfig reúne la configuración completa de una corrida de simulación para una estrategia aislada.
type LoopConfig struct {
	Symbol          domain.Symbol
	InitialCapital  domain.Amount
	Leverage        int64
	SizingMode      SizingMode
	SizingRate      domain.Rate   // Usado en SizingPctAvailable (ej. 0.03 = 3%, 0.40 = 40%)
	FixedOrderUSDT  domain.Amount // Usado en SizingFixedUSDT (ej. $100 fijos por trade)
	Instrument      venue.InstrumentSpec
	PessimisticMode bool
	SampleInterval  domain.Timeframe
	ActiveTFs       []domain.Timeframe
	EntrySide       domain.Side
	EntryRule       rules.Rule
	ExitRule        rules.Rule
	TrailCfg        exits.TrailAndRatchetConfig
	TPStages        []exits.TPStage
	DCALevels       []exits.DCALevel
}

// ComputeOrderMarginBudget calcula el margen en USDT a comprometer en una nueva operación según el SizingMode:
// - En SizingPctAvailable: MulDiv(availableCash, cfg.SizingRate, Scale).
// - En SizingFixedUSDT: min(cfg.FixedOrderUSDT, availableCash).
// Si el presupuesto calculado es <= 0 o > availableCash, retorna 0.
func ComputeOrderMarginBudget(cfg LoopConfig, availableCash domain.Amount) domain.Amount {
	// TODO: implementar en T21
	return 0
}

// BuildMarketEntryPosition construye la Position abierta inicial al ejecutarse una entrada a mercado en nextOpenPrice:
// Aplica slippage Taker y cuantización con venue.ApplySlippageAndQuantize, calcula el nocional = marginBudget * leverage,
// cuantiza la cantidad qty = (notional / fillPrice).QuantizeFloor(lotSize), y si qty <= 0 retorna Position{IsOpen: false}.
// Calcula el StopPrice inicial con exits.ComputeInitialStopPrice y el LiqPrice con venue.CalculateIsolatedLiqPrice.
func BuildMarketEntryPosition(cfg LoopConfig, marginBudget domain.Amount, nextOpenPrice domain.Price) (venue.Position, domain.Amount, domain.Amount) {
	// TODO: implementar en T21
	return venue.Position{}, 0, 0
}
