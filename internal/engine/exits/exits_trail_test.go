package exits

import (
	"testing"

	"sr-aurum/internal/engine/venue"
	"sr-aurum/pkg/domain"
)

func TestExitsTrailRatchetAndCapitalROI(t *testing.T) {
	tick := domain.NewPrice(0.01)
	entry := domain.NewPrice(100000.0)

	// 1. REGLA DE ESCALA SOBRE CAPITAL PUESTO (Ejemplo de Santi):
	// Entrada en $100.000 con apalancamiento 10x y Stop Loss de 10% sobre el capital arriesgado:
	// 10% / 10x = 1% de variación del activo -> StopPrice debe ser $99.000!
	sl10PctAt10x := ComputeInitialStopPrice(domain.SideLong, entry, 10, domain.NewRate(0.10), tick)
	if sl10PctAt10x != domain.NewPrice(99000.0) {
		t.Fatalf("En 10x con SL de 10%% del capital, el StopPrice debe ser $99000 (-1%% del activo), obtenido %s", sl10PctAt10x)
	}

	// 2. Tope duro del 30% sobre el capital arriesgado: si configuran 50% en 10x, se topa a 30% -> 30%/10x = 3% -> $97.000
	slCapped := ComputeInitialStopPrice(domain.SideLong, entry, 10, domain.NewRate(0.50), tick)
	if slCapped != domain.NewPrice(97000.0) {
		t.Fatalf("Tope de 30%% en 10x debía limitar StopPrice a $97000, obtenido %s", slCapped)
	}

	// 3. Actualización Monotónica (Fase 2: Ratchet + Trailing Stop en 10x):
	// - Ratchet: si gana +50% sobre el capital (+5% del activo = $105.000), traba el Stop en +20% sobre el capital (+2% = $102.000).
	// - Trailing: se activa en +100% sobre el capital (+10% del activo = $110.000) con distancia de 20% sobre el capital (2% del activo).
	pos := venue.Position{
		IsOpen:     true,
		Side:       domain.SideLong,
		EntryPrice: entry,
		Leverage:   10,
		StopPrice:  sl10PctAt10x, // $99.000
	}
	peak := entry
	cfg := TrailAndRatchetConfig{
		FixedStopCapitalPct:   domain.NewRate(0.10),
		TrailingActivationROI: domain.NewRate(1.00), // +100% ROI (+10% precio = $110.000)
		TrailingDistanceROI:   domain.NewRate(0.20), // 20% ROI (2% de distancia en precio)
		RatchetSteps: []RatchetStep{
			{TriggerCapitalROI: domain.NewRate(0.50), LockCapitalROI: domain.NewRate(0.20)},
		},
	}

	// Vela 1 sube a $106.000 (+60% ROI): activa el Ratchet y sube StopPrice a $102.000
	c1 := domain.Candle{Open: entry, High: domain.NewPrice(106000.0), Low: entry, Close: domain.NewPrice(105000.0)}
	UpdateMonotonicStop(c1, &pos, &peak, cfg, tick)
	if pos.StopPrice != domain.NewPrice(102000.0) {
		t.Fatalf("Ratchet debía subir StopPrice a $102000, obtenido %s", pos.StopPrice)
	}

	// Vela 2 baja a $103.000: el StopPrice JAMÁS puede retroceder (queda en $102.000)
	c2 := domain.Candle{Open: domain.NewPrice(105000.0), High: domain.NewPrice(105000.0), Low: domain.NewPrice(103000.0), Close: domain.NewPrice(103500.0)}
	UpdateMonotonicStop(c2, &pos, &peak, cfg, tick)
	if pos.StopPrice != domain.NewPrice(102000.0) {
		t.Fatalf("StopPrice retrocedió violando la ley del trinquete: %s", pos.StopPrice)
	}

	// Vela 3 sube a $110.000 (+100% ROI): activa Trailing Stop a 2% del activo debajo de $110.000 ($110.000 - $2.200 = $107.800)
	c3 := domain.Candle{Open: domain.NewPrice(103500.0), High: domain.NewPrice(110000.0), Low: domain.NewPrice(103500.0), Close: domain.NewPrice(109000.0)}
	UpdateMonotonicStop(c3, &pos, &peak, cfg, tick)
	if pos.StopPrice != domain.NewPrice(107800.0) {
		t.Fatalf("TrailingStop activado en $110000 debía subir StopPrice a $107800, obtenido %s", pos.StopPrice)
	}
}
