package venue

import "sr-aurum/pkg/domain"

// SimVenue emula la ejecución de órdenes OCO, gaps de apertura, 4-Point Path y liquidación aislada en Binance.
type SimVenue struct {
	Spec            InstrumentSpec
	PessimisticMode bool
}

// NewSimVenue construye una nueva instancia de SimVenue.
func NewSimVenue(spec InstrumentSpec, pessimistic bool) *SimVenue {
	// TODO: implementar en T14
	return nil
}

// EvaluatePositionExits evalúa en O(1) si la vela de 1m disparó Liquidación (Perp),
// Stop Loss (StopMarket Taker con slippage) o Take Profit (Limit Maker con 0 slippage).
// Soporta Long y Short, Gaps de apertura en c.Open, desempate 4-Point Path y Modo Pesimista.
func (v *SimVenue) EvaluatePositionExits(c domain.Candle, pos Position) ExitResolution {
	// TODO: implementar en T14
	return ExitResolution{}
}
