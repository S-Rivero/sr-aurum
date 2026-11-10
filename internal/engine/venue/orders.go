package venue

import "sr-aurum/pkg/domain"

// OrderType representa el tipo de orden en el mercado simulado de Binance.
type OrderType uint8

const (
	OrderMarket OrderType = iota + 1
	OrderLimit
	OrderStopLossMarket
	OrderTakeProfitLimit
)

// ExitReason identifica la causa exacta de resolución de una salida en el Venue.
type ExitReason uint8

const (
	ExitReasonNone ExitReason = iota
	ExitReasonStopLoss
	ExitReasonTakeProfit
	ExitReasonLiquidation
	ExitReasonSignal
)

// Order representa una intención de orden enviada al SimVenue.
type Order struct {
	Seq       int64
	Side      domain.Side
	Type      OrderType
	Price     domain.Price
	Qty       domain.Qty
	Timestamp domain.Timestamp
}

// Position representa el estado de una posición aislada abierta en la estrategia.
type Position struct {
	IsOpen       bool
	Side         domain.Side
	EntryPrice   domain.Price
	Qty          domain.Qty
	InitialQty   domain.Qty
	LockedMargin domain.Amount
	Leverage     int64
	StopPrice    domain.Price
	TPPrice      domain.Price
	LiqPrice     domain.Price
}

// ExitResolution describe el resultado de evaluar una vela de 1m contra una posición abierta.
type ExitResolution struct {
	Reason    ExitReason
	FillPrice domain.Price
	IsMaker   bool
}

// InstrumentSpec define las reglas de cuantización y tarifas de un instrumento en el Venue.
type InstrumentSpec struct {
	Venue        domain.VenueType
	TickSize     domain.Price
	LotSize      domain.Qty
	MakerFeeRate domain.Rate // Tarifa base sin descuento BNB (escala 1e-8)
	TakerFeeRate domain.Rate // Tarifa base sin descuento BNB (escala 1e-8)
	SlippageBps  int64       // Slippage Taker en puntos básicos (default 2 bps)
}

// ApplySlippageAndQuantize calcula el precio de ejecución Taker aplicando slippage adverso de slippageBps
// sobre rawPrice y cuantizando direccionalmente al tickSize en contra del trader:
//   - En compra (isBuyOrder == true): aplica domain.MulDivCeil(rawPrice.Raw(), domain.BpsScale + slippageBps, domain.BpsScale)
//     y luego cuantiza hacia arriba con Price.QuantizeCeil(tickSize).
//   - En venta (isBuyOrder == false): aplica domain.MulDiv(rawPrice.Raw(), domain.BpsScale - slippageBps, domain.BpsScale)
//     y luego cuantiza hacia abajo con Price.QuantizeFloor(tickSize), garantizando que el resultado sea >= max(1, tickSize).
func ApplySlippageAndQuantize(rawPrice domain.Price, isBuyOrder bool, slippageBps int64, tickSize domain.Price) domain.Price {
	// TODO: implementar en T11
	return 0
}

// CalculateFillFees calcula la comisión bruta (GrossFee) y la comisión neta con descuento BNB (NetFee: 25% off en Spot, 10% off en Perp)
// sobre el nocional (fillPrice.Mul(qty)).
func CalculateFillFees(spec InstrumentSpec, fillPrice domain.Price, qty domain.Qty, isMaker bool) (netFee, grossFee domain.Amount) {
	// TODO: implementar en T11
	return 0, 0
}
