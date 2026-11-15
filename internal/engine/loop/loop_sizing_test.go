package loop

import (
	"testing"

	"sr-aurum/internal/engine/exits"
	"sr-aurum/internal/engine/venue"
	"sr-aurum/pkg/domain"
)

func TestPositionSizingModesAndEntryBuild(t *testing.T) {
	spec := venue.InstrumentSpec{
		Venue:        domain.VenuePerp,
		TickSize:     domain.NewPrice(0.01),
		LotSize:      domain.NewQty(0.001),
		MakerFeeRate: domain.NewRate(0.0002),
		TakerFeeRate: domain.NewRate(0.0005),
		SlippageBps:  2,
	}

	// 1. Modo Scalper (3% de la Caja Disponible con interés compuesto) vs Modo Swing (40% de la Caja Disponible)
	scalpCfg := LoopConfig{
		InitialCapital: domain.NewAmount(1000.0),
		Leverage:       10,
		SizingMode:     SizingPctAvailable,
		SizingRate:     domain.NewRate(0.03), // 3%
		Instrument:     spec,
		EntrySide:      domain.SideLong,
		TrailCfg:       exits.TrailAndRatchetConfig{FixedStopCapitalPct: domain.NewRate(0.10)},
	}
	if b := ComputeOrderMarginBudget(scalpCfg, domain.NewAmount(2000.0)); b != domain.NewAmount(60.0) {
		t.Fatalf("Scalper 3%% sobre caja de $2000 debía asignar $60, obtenido %s", b)
	}

	swingCfg := scalpCfg
	swingCfg.SizingRate = domain.NewRate(0.40) // 40%
	if b := ComputeOrderMarginBudget(swingCfg, domain.NewAmount(2000.0)); b != domain.NewAmount(800.0) {
		t.Fatalf("Swing 40%% sobre caja de $2000 debía asignar $800, obtenido %s", b)
	}

	// 2. Modo Monto Fijo ($100 fijos, limitado a la caja disponible si queda menos)
	fixedCfg := scalpCfg
	fixedCfg.SizingMode = SizingFixedUSDT
	fixedCfg.FixedOrderUSDT = domain.NewAmount(100.0)
	if b := ComputeOrderMarginBudget(fixedCfg, domain.NewAmount(2500.0)); b != domain.NewAmount(100.0) {
		t.Fatalf("Modo Fijo debía asignar $100, obtenido %s", b)
	}
	if b := ComputeOrderMarginBudget(fixedCfg, domain.NewAmount(45.0)); b != domain.NewAmount(45.0) {
		t.Fatalf("Modo Fijo con caja menor ($45) debía topar a $45, obtenido %s", b)
	}

	// 3. Construcción de posición de entrada en $100.000 con presupuesto de $1.000 a 10x
	pos, netFee, grossFee := BuildMarketEntryPosition(swingCfg, domain.NewAmount(1000.0), domain.NewPrice(100000.0))
	if !pos.IsOpen || pos.Qty <= 0 || pos.StopPrice <= 0 || pos.LiqPrice <= 0 {
		t.Fatalf("BuildMarketEntryPosition generó posición inválida: %+v", pos)
	}
	if netFee <= 0 || grossFee <= netFee {
		t.Fatalf("Fees de entrada inválidos: net=%s gross=%s", netFee, grossFee)
	}
}
