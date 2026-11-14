package venue

import "sr-aurum/pkg/domain"

// OrderType representa el tipo de orden (Mercado, Límite, Stop Loss o Take Profit).
type OrderType uint8

// Tipos de orden soportados por SimVenue.
const (
	OrderMarket OrderType = iota + 1
	OrderLimit
	OrderStopLossMarket
	OrderTakeProfitLimit
)

// ExitReason representa la razón por la cual se cierra una posición.
type ExitReason uint8

// Motivos de salida evaluados por SimVenue y registrados en JournalEntry.ReasonCode.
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

// Position representa una posición abierta en el mercado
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

// Factores de pago neto de comisiones en bps para descuento por tenencia de BNB en Binance.
const (
	// SpotBNBPayFactorBps representa el factor de pago neto en Spot con descuento BNB del 25% (paga 75%).
	SpotBNBPayFactorBps int64 = 7500
	// PerpBNBPayFactorBps representa el factor de pago neto en USD-M Perp con descuento BNB del 10% (paga 90%).
	PerpBNBPayFactorBps int64 = 9000
)

// InstrumentSpec define las especificaciones del instrumento para trading.
// Si FeePayFactorBps > 0, sobreescribe el factor de pago neto de comisiones en bps
// (ej. 10000 = sin descuento, 7500 = 25% off); en 0 usa el default del Venue.
type InstrumentSpec struct {
	Venue           domain.VenueType
	TickSize        domain.Price
	LotSize         domain.Qty
	MakerFeeRate    domain.Rate
	TakerFeeRate    domain.Rate
	SlippageBps     int64
	FeePayFactorBps int64
}

// ApplySlippageAndQuantize aplica slippage y cuantiza el precio según la dirección de la orden.
func ApplySlippageAndQuantize(rawPrice domain.Price, isBuyOrder bool, slippageBps int64, tickSize domain.Price) domain.Price {
	if isBuyOrder {
		// Para compras: aplicar slippage hacia arriba (ceil)
		slipped := domain.PriceFromRaw(domain.MulDivCeil(rawPrice.Raw(), domain.BpsScale+slippageBps, domain.BpsScale))
		return slipped.QuantizeCeil(tickSize)
	}
	// Para ventas: aplicar slippage hacia abajo (floor)
	slipped := domain.PriceFromRaw(domain.MulDiv(rawPrice.Raw(), domain.BpsScale-slippageBps, domain.BpsScale))
	q := slipped.QuantizeFloor(tickSize)
	if tickSize > 0 && q < tickSize {
		return tickSize
	}
	if q < 1 {
		return 1
	}
	return q
}

// CalculateFillFees calcula las comisiones de ejecución (gross y net) según el tipo de venue.
func CalculateFillFees(spec InstrumentSpec, fillPrice domain.Price, qty domain.Qty, isMaker bool) (netFee, grossFee domain.Amount) {
	notional := fillPrice.Mul(qty)
	var rate domain.Rate
	if isMaker {
		rate = spec.MakerFeeRate
	} else {
		rate = spec.TakerFeeRate
	}
	grossFee = domain.AmountFromRaw(domain.MulDiv(notional.Raw(), rate.Raw(), domain.Scale))

	// Aplicar factor de pago/descuento parametrizado o default según el tipo de venue
	payFactor := spec.FeePayFactorBps
	if payFactor <= 0 {
		switch spec.Venue {
		case domain.VenueSpot:
			payFactor = SpotBNBPayFactorBps
		case domain.VenuePerp:
			payFactor = PerpBNBPayFactorBps
		default:
			payFactor = domain.BpsScale
		}
	}
	netFee = domain.AmountFromRaw(domain.MulDiv(grossFee.Raw(), payFactor, domain.BpsScale))
	return netFee, grossFee
}
