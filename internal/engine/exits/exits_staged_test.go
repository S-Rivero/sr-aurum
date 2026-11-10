package exits

import (
	"testing"

	"sr-aurum/internal/engine/venue"
	"sr-aurum/pkg/domain"
)

func TestExitsStagedAntiDustAndDCALadder(t *testing.T) {
	tick := domain.NewPrice(0.01)
	lot := domain.NewQty(0.001)
	entry := domain.NewPrice(100000.0)

	// 1. Precio objetivo de TP sobre capital puesto: +100% ROI en 10x = +10% del activo = $110.000
	tpPrice := TargetPriceForStage(domain.SideLong, entry, 10, domain.NewRate(1.00), tick)
	if tpPrice != domain.NewPrice(110000.0) {
		t.Fatalf("TP +100%% ROI en 10x debía ser $110000, obtenido %s", tpPrice)
	}

	// 2. Regla Anti-Dust en cierres parciales:
	// Posición inicial de 0.003 BTC, actualmente quedan 0.0015 BTC y se pide cerrar 33.33% (0.001 BTC).
	// Como el remanente sería 0.0015 - 0.001 = 0.0005 BTC (< lotSize 0.001 BTC), debe cerrar los 0.0015 BTC completos!
	pos := venue.Position{
		IsOpen:     true,
		Side:       domain.SideLong,
		InitialQty: domain.NewQty(0.003),
		Qty:        domain.NewQty(0.0015),
	}
	closeQty := ResolvePartialCloseQty(pos, ReactionClosePartialPct, domain.NewRate(0.33333333), lot)
	if closeQty != domain.NewQty(0.0015) {
		t.Fatalf("Anti-Dust falló: debía cerrar todo el remanente (0.0015 BTC) al quedar < lotSize, obtenido %s", closeQty)
	}

	// 3. Validación previa de Escalera DCA:
	// Escalera prudente en 2x (caídas de 5% y 10% sobre capital -> muy por encima de la liquidación en 2x): válida
	safeLevels := []DCALevel{
		{DropCapitalROI: 0, WeightPct: domain.NewRate(0.50)},
		{DropCapitalROI: domain.NewRate(0.10), WeightPct: domain.NewRate(0.50)},
	}
	if !ValidateDCALadder(domain.SideLong, entry, 2, domain.NewAmount(1000.0), safeLevels, venue.DefaultMaintMarginRate, lot) {
		t.Fatal("Escalera DCA prudente en 2x debía ser válida")
	}

	// Escalera suicida en 20x donde el 2do escalón compra después de que el 1er escalón ya habría sido liquidado
	unsafeLevels := []DCALevel{
		{DropCapitalROI: 0, WeightPct: domain.NewRate(0.50)},
		{DropCapitalROI: domain.NewRate(1.50), WeightPct: domain.NewRate(0.50)}, // 150% de caída sobre margen (> 100% liquidación)
	}
	if ValidateDCALadder(domain.SideLong, entry, 20, domain.NewAmount(1000.0), unsafeLevels, venue.DefaultMaintMarginRate, lot) {
		t.Fatal("Escalera DCA que compra debajo del LiqPrice previo debía ser rechazada")
	}
}
