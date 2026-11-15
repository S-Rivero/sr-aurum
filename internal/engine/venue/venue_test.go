package venue

import (
	"testing"

	"sr-aurum/pkg/domain"
)

func TestSimVenueEvaluatePositionExits(t *testing.T) {
	spec := InstrumentSpec{
		Venue:        domain.VenuePerp,
		TickSize:     domain.NewPrice(0.01),
		LotSize:      domain.NewQty(0.001),
		MakerFeeRate: domain.NewRate(0.0002),
		TakerFeeRate: domain.NewRate(0.0005),
		SlippageBps:  2,
	}
	v4p := NewSimVenue(spec, false)
	vPess := NewSimVenue(spec, true)
	if v4p == nil || vPess == nil {
		t.Fatal("NewSimVenue retornó nil")
	}

	posLong := Position{
		IsOpen:       true,
		Side:         domain.SideLong,
		EntryPrice:   domain.NewPrice(100.0),
		Qty:          domain.NewQty(1.0),
		LockedMargin: domain.NewAmount(20.0),
		Leverage:     5,
		StopPrice:    domain.NewPrice(95.0),
		TPPrice:      domain.NewPrice(105.0),
		LiqPrice:     domain.NewPrice(80.4),
	}

	// 1. Fast-Path (ningún nivel tocado)
	cQuiet := domain.Candle{Open: domain.NewPrice(100), High: domain.NewPrice(104), Low: domain.NewPrice(96), Close: domain.NewPrice(102)}
	if res := v4p.EvaluatePositionExits(cQuiet, posLong); res.Reason != ExitReasonNone {
		t.Fatalf("Fast-path debía retornar ExitReasonNone, obtenido %+v", res)
	}

	// 2. Gap bajista en apertura (Open = $94 <= Stop $95): llena al Open ($94) con slippage Taker en venta ($94 - 2bps = $93.98)
	cGapDown := domain.Candle{Open: domain.NewPrice(94), High: domain.NewPrice(98), Low: domain.NewPrice(93), Close: domain.NewPrice(97)}
	resGapSL := v4p.EvaluatePositionExits(cGapDown, posLong)
	if resGapSL.Reason != ExitReasonStopLoss || resGapSL.IsMaker || resGapSL.FillPrice != domain.NewPrice(93.98) {
		t.Fatalf("Gap bajista sobre SL debía llenar a $93.98 Taker, obtenido %+v", resGapSL)
	}

	// 3. Gap alcista en apertura sobre TP (Open = $106 >= TP $105): llena al Open ($106) Maker sin slippage
	cGapUp := domain.Candle{Open: domain.NewPrice(106), High: domain.NewPrice(108), Low: domain.NewPrice(105), Close: domain.NewPrice(107)}
	resGapTP := v4p.EvaluatePositionExits(cGapUp, posLong)
	if resGapTP.Reason != ExitReasonTakeProfit || !resGapTP.IsMaker || resGapTP.FillPrice != domain.NewPrice(106.0) {
		t.Fatalf("Gap alcista sobre TP debía llenar a $106 Maker, obtenido %+v", resGapTP)
	}

	// 4. Colisión intra-vela (Low=$94 toca SL $95 y High=$106 toca TP $105 en el mismo minuto):
	// Vela alcista (Close=$102 >= Open=$100) visita Low primero -> en Long toca SL primero en 4-Point Path
	cCollisionBull := domain.Candle{Open: domain.NewPrice(100), High: domain.NewPrice(106), Low: domain.NewPrice(94), Close: domain.NewPrice(102)}
	if res := v4p.EvaluatePositionExits(cCollisionBull, posLong); res.Reason != ExitReasonStopLoss {
		t.Fatalf("En vela alcista con colisión Long, 4-Point Path visita Low primero (SL), obtenido %+v", res)
	}
	// Vela bajista (Close=$98 < Open=$100) visita High primero -> en Long toca TP primero en 4-Point Path, pero SL en Modo Pesimista
	cCollisionBear := domain.Candle{Open: domain.NewPrice(100), High: domain.NewPrice(106), Low: domain.NewPrice(94), Close: domain.NewPrice(98)}
	if res := v4p.EvaluatePositionExits(cCollisionBear, posLong); res.Reason != ExitReasonTakeProfit {
		t.Fatalf("En vela bajista con colisión Long, 4-Point Path visita High primero (TP), obtenido %+v", res)
	}
	if res := vPess.EvaluatePositionExits(cCollisionBear, posLong); res.Reason != ExitReasonStopLoss {
		t.Fatalf("En Modo Pesimista toda colisión debe resolver a StopLoss, obtenido %+v", res)
	}

	// 5. Prioridad de Liquidación cuando un Mega-Gap en apertura ($75) supera el margen bloqueado ($20)
	cMegaCrash := domain.Candle{Open: domain.NewPrice(75), High: domain.NewPrice(76), Low: domain.NewPrice(70), Close: domain.NewPrice(72)}
	resLiq := v4p.EvaluatePositionExits(cMegaCrash, posLong)
	if resLiq.Reason != ExitReasonLiquidation {
		t.Fatalf("Mega-gap que supera LockedMargin debe resolver como ExitReasonLiquidation, obtenido %+v", resLiq)
	}
}
