package venue

import "sr-aurum/pkg/domain"

// OrderType representa el tipo de orden (Market, Limit, etc.)
type OrderType uint8

const (
	OrderMarket OrderType = iota + 1
	OrderLimit
	OrderStopLossMarket
	OrderTakeProfitLimit
)

// ExitReason representa la razón por la cual se cierra una posición
type ExitReason uint8

const (
	ExitReasonNone ExitReason = iota
	ExitReasonStopLoss
	ExitReasonTakeProfit
	ExitReasonLiquidation
	ExitReasonSignal
)

// Order representa una orden de trading
type Order struct {
	Seq       int64
	Side      domain.Side
	Type      OrderType
	Price     domain.Price
	Qty       domain.Qty
	Timestamp domain.Timestamp
}

// Position representa una posición abierta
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

// ExitResolution representa la resolución de salida de una posición
type ExitResolution struct {
	Reason    ExitReason
	FillPrice domain.Price
	IsMaker   bool
}

// InstrumentSpec define las especificaciones de un instrumento
type InstrumentSpec struct {
	Venue        domain.VenueType
	TickSize     domain.Price
	LotSize      domain.Qty
	MakerFeeRate domain.Rate
	TakerFeeRate domain.Rate
	SlippageBps  int64
}

// ApplySlippageAndQuantize aplica deslizamiento y cuantización a un precio
func ApplySlippageAndQuantize(rawPrice domain.Price, isBuyOrder bool, slippageBps int64, tickSize domain.Price) domain.Price {
	if isBuyOrder {
		// Para compras, usamos MulDivCeil para redondear hacia arriba
		slipped := domain.PriceFromRaw(domain.MulDivCeil(rawPrice.Raw(), domain.BpsScale+slippageBps, domain.BpsScale))
		return slipped.QuantizeCeil(tickSize)
	} else {
		// Para ventas, usamos MulDiv para redondear hacia abajo
		slipped := domain.PriceFromRaw(domain.MulDiv(rawPrice.Raw(), domain.BpsScale-slippageBps, domain.BpsScale))
		q := slipped.QuantizeFloor(tickSize)
		// Si el resultado es menor que tickSize o 1, devolvemos tickSize o 1
		if tickSize > 0 && q < tickSize {
			return tickSize
		}
		if q < 1 {
			return 1
		}
		return q
	}
}

// CalculateFillFees calcula las comisiones de ejecución de una orden
func CalculateFillFees(spec InstrumentSpec, fillPrice domain.Price, qty domain.Qty, isMaker bool) (netFee, grossFee domain.Amount) {
	// Calculamos el nocional
	notional := fillPrice.Mul(qty)

	// Seleccionamos la tasa de comisión según si es maker o taker
	var rate domain.Rate
	if isMaker {
		rate = spec.MakerFeeRate
	} else {
		rate = spec.TakerFeeRate
	}

	// Calculamos la comisión bruta
	grossFee = domain.AmountFromRaw(domain.MulDiv(notional.Raw(), rate.Raw(), domain.Scale))

	// Aplicamos descuento según el tipo de venue
	var netAmount domain.Amount
	switch spec.Venue {
	case domain.VenueSpot:
		// Descuento del 25% para spot (75% del monto)
		netAmount = domain.AmountFromRaw(domain.MulDiv(grossFee.Raw(), 7500, domain.BpsScale))
	case domain.VenuePerp:
		// Descuento del 10% para perp (90% del monto)
		netAmount = domain.AmountFromRaw(domain.MulDiv(grossFee.Raw(), 9000, domain.BpsScale))
	default:
		// Sin descuento si no es spot ni perp
		netAmount = grossFee
	}

	return netAmount, grossFee
}
