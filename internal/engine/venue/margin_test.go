package venue

import (
	"testing"

	"sr-aurum/pkg/domain"
)

func TestMarginAndIsolatedLiqPrice(t *testing.T) {
	// Posición Long 1 BTC a $100.000 con apalancamiento 10x:
	// Nocional = $100.000, LockedMargin = $10.000, MMR = 0.4% ($400).
	// Colchón de pérdida hasta liquidación = $10.000 - $400 = $9.600 -> LiqPrice Long = $100.000 - $9.600 = $90.400.
	entry := domain.NewPrice(100000.0)
	qty := domain.NewQty(1.0)
	margin := domain.NewAmount(10000.0)

	mm := CalculateMaintenanceMargin(entry, qty, DefaultMaintMarginRate)
	if mm != domain.NewAmount(400.0) {
		t.Fatalf("MaintMargin esperado $400, obtenido %s", mm)
	}

	liqLong := CalculateIsolatedLiqPrice(domain.SideLong, entry, qty, margin, DefaultMaintMarginRate)
	if liqLong != domain.NewPrice(90400.0) {
		t.Fatalf("LiqPrice Long 10x esperado $90400, obtenido %s", liqLong)
	}

	// Posición Short 1 BTC a $100.000 con 10x:
	// LiqPrice Short = $100.000 + $9.600 = $109.600.
	liqShort := CalculateIsolatedLiqPrice(domain.SideShort, entry, qty, margin, DefaultMaintMarginRate)
	if liqShort != domain.NewPrice(109600.0) {
		t.Fatalf("LiqPrice Short 10x esperado $109600, obtenido %s", liqShort)
	}

	// Verificación de pérdida que supera el margen bloqueado (ej. Gap a $88.000 en Long 10x pierde $12.000 > $10.000)
	pos := Position{
		IsOpen:       true,
		Side:         domain.SideLong,
		EntryPrice:   entry,
		Qty:          qty,
		LockedMargin: margin,
		Leverage:     10,
		LiqPrice:     liqLong,
	}
	if !MaxIsolatedLossExceedsMargin(pos, domain.NewPrice(88000.0)) {
		t.Fatal("En $88000 la pérdida ($12000) supera el LockedMargin ($10000) y debe detectarse")
	}
	if MaxIsolatedLossExceedsMargin(pos, domain.NewPrice(95000.0)) {
		t.Fatal("En $95000 la pérdida ($5000) es menor al LockedMargin ($10000)")
	}
}
