package venue

import "sr-aurum/pkg/domain"

// SimVenue emula la ejecución de órdenes OCO, gaps de apertura, 4-Point Path y liquidación aislada en Binance.
type SimVenue struct {
	Spec            InstrumentSpec
	PessimisticMode bool
}

// NewSimVenue construye una nueva instancia de SimVenue.
func NewSimVenue(spec InstrumentSpec, pessimistic bool) *SimVenue {
	return &SimVenue{
		Spec:            spec,
		PessimisticMode: pessimistic,
	}
}

// EvaluatePositionExits evalúa en O(1) si la vela de 1m disparó Liquidación (Perp),
// Stop Loss (StopMarket Taker con slippage) o Take Profit (Limit Maker con 0 slippage).
// Soporta Long y Short, Gaps de apertura en c.Open, desempate 4-Point Path y Modo Pesimista.
func (v *SimVenue) EvaluatePositionExits(c domain.Candle, pos Position) ExitResolution {
	if !pos.IsOpen {
		return ExitResolution{Reason: ExitReasonNone}
	}

	// Unificar barrera protectora: si LiqPrice es más cercano que StopPrice (o no hay SL),
	// actúa como barrera dura de salida forzosa.
	stopBarrier := pos.StopPrice
	isLiqBarrier := false
	if pos.LiqPrice > 0 {
		if pos.Side == domain.SideLong && (stopBarrier == 0 || pos.LiqPrice >= stopBarrier) {
			stopBarrier = pos.LiqPrice
			isLiqBarrier = true
		} else if pos.Side == domain.SideShort && (stopBarrier == 0 || pos.LiqPrice <= stopBarrier) {
			stopBarrier = pos.LiqPrice
			isLiqBarrier = true
		}
	}

	hasSL := stopBarrier > 0
	hasTP := pos.TPPrice > 0

	var hitSL, hitTP bool
	if pos.Side == domain.SideLong {
		hitSL = hasSL && c.Low <= stopBarrier
		hitTP = hasTP && c.High >= pos.TPPrice
	} else {
		hitSL = hasSL && c.High >= stopBarrier
		hitTP = hasTP && c.Low <= pos.TPPrice
	}

	// 1. Fast-Path (99.9% de los minutos): ningún nivel fue alcanzado.
	if !hitSL && !hitTP {
		return ExitResolution{Reason: ExitReasonNone}
	}

	// 2. Chequeo causal de Gap en t0 (c.Open):
	// Si abre por encima/debajo del nivel, llena al precio de apertura real c.Open (no al stopBarrier).
	if pos.Side == domain.SideLong {
		if hitSL && c.Open <= stopBarrier {
			return v.resolveStopOrLiq(c.Open, pos, isLiqBarrier)
		}
		if hitTP && c.Open >= pos.TPPrice {
			return fillTakeProfitLimit(c.Open)
		}
	} else {
		if hitSL && c.Open >= stopBarrier {
			return v.resolveStopOrLiq(c.Open, pos, isLiqBarrier)
		}
		if hitTP && c.Open <= pos.TPPrice {
			return fillTakeProfitLimit(c.Open)
		}
	}

	// 3. Toque simple intra-vela:
	if hitSL && !hitTP {
		return v.resolveStopOrLiq(stopBarrier, pos, isLiqBarrier)
	}
	if hitTP && !hitSL {
		return fillTakeProfitLimit(pos.TPPrice)
	}

	// 4. Colisión intra-vela (hitSL && hitTP en el mismo minuto):
	if v.PessimisticMode {
		return v.resolveStopOrLiq(stopBarrier, pos, isLiqBarrier)
	}

	// 4-Point Path:
	// Vela alcista (Close >= Open): Open -> Low -> High -> Close (visita Low primero)
	// Vela bajista (Close < Open):  Open -> High -> Low -> Close (visita High primero)
	firstVisitedLow := c.IsBullish()
	if (pos.Side == domain.SideLong && firstVisitedLow) || (pos.Side == domain.SideShort && !firstVisitedLow) {
		return v.resolveStopOrLiq(stopBarrier, pos, isLiqBarrier)
	}
	return fillTakeProfitLimit(pos.TPPrice)
}

func (v *SimVenue) resolveStopOrLiq(triggerPrice domain.Price, pos Position, isLiqBarrier bool) ExitResolution {
	// Cerrar Long = orden de venta (isBuyOrder = false); cerrar Short = orden de compra (isBuyOrder = true).
	isBuyOrder := pos.Side == domain.SideShort
	fillPrice := ApplySlippageAndQuantize(triggerPrice, isBuyOrder, v.Spec.SlippageBps, v.Spec.TickSize)
	if isLiqBarrier || MaxIsolatedLossExceedsMargin(pos, fillPrice) {
		return ExitResolution{
			Reason:    ExitReasonLiquidation,
			FillPrice: fillPrice,
			IsMaker:   false,
		}
	}
	return ExitResolution{
		Reason:    ExitReasonStopLoss,
		FillPrice: fillPrice,
		IsMaker:   false,
	}
}

func fillTakeProfitLimit(price domain.Price) ExitResolution {
	return ExitResolution{
		Reason:    ExitReasonTakeProfit,
		FillPrice: price,
		IsMaker:   true,
	}
}
