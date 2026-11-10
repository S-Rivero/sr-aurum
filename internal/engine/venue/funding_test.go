package venue

import (
	"testing"

	"sr-aurum/pkg/domain"
)

func TestFundingCursorAndCascade(t *testing.T) {
	pos := Position{
		IsOpen:       true,
		Side:         domain.SideLong,
		EntryPrice:   domain.NewPrice(100000.0),
		Qty:          domain.NewQty(1.0),
		LockedMargin: domain.NewAmount(1000.0),
		Leverage:     100,
		LiqPrice:     domain.NewPrice(99400.0),
	}

	// 1. Con HasMarkPrice = true, Rate = +0.01% (Long paga $10 sobre nocional de $100.000)
	ev := domain.FundingEvent{
		Venue:         domain.VenuePerp,
		Symbol:        "BTCUSDT",
		FundingTimeMs: domain.NewTimestamp(28800_000),
		Rate:          domain.NewRate(0.0001),
		MarkPrice:     domain.NewPrice(100000.0),
		HasMarkPrice:  true,
	}
	cf := ComputeFundingCashflow(pos, ev, domain.NewPrice(95000.0))
	if cf != domain.NewAmount(-10.0) {
		t.Fatalf("Long con Rate +0.01%% debe pagar -$10, obtenido %s", cf)
	}

	// 2. Con HasMarkPrice = false (ej. tras hueco de mantenimiento), usa fallbackOpenPrice (c1m.Open = $50.000 -> -$5)
	evNoMark := ev
	evNoMark.HasMarkPrice = false
	cfFallback := ComputeFundingCashflow(pos, evNoMark, domain.NewPrice(50000.0))
	if cfFallback != domain.NewAmount(-5.0) {
		t.Fatalf("Sin MarkPrice debe usar c1m.Open ($50000 -> -$5), obtenido %s", cfFallback)
	}

	// 3. CASCADA RED TEAM: AvailableBalance tiene solo $3, pero debe pagar $10 de Funding.
	// Consume $3 de AvailableBalance (queda en $0 exacto) y descuenta los $7 restantes de pos.LockedMargin ($1000 -> $993).
	avail := domain.NewAmount(3.0)
	settlement := ApplyFundingCascade(&avail, &pos, domain.NewAmount(-10.0), DefaultMaintMarginRate)
	if avail != 0 {
		t.Fatalf("AvailableBalance debía quedar en 0 exacto, obtenido %s", avail)
	}
	if pos.LockedMargin != domain.NewAmount(993.0) {
		t.Fatalf("LockedMargin debía bajar a $993, obtenido %s", pos.LockedMargin)
	}
	if settlement.DeductedFromCash != domain.NewAmount(3.0) || settlement.DeductedFromMargin != domain.NewAmount(7.0) {
		t.Fatalf("Desglose de cascada erróneo: %+v", settlement)
	}
	if pos.LiqPrice <= domain.NewPrice(99400.0) {
		t.Fatalf("Al reducirse LockedMargin, LiqPrice Long debía subir (> $99400), obtenido %s", pos.LiqPrice)
	}

	// 4. Cuando el pago de Funding reduce LockedMargin por debajo del MaintMargin ($400), dispara TriggeredLiq
	availZero := domain.Amount(0)
	liqSettle := ApplyFundingCascade(&availZero, &pos, domain.NewAmount(-600.0), DefaultMaintMarginRate)
	if !liqSettle.TriggeredLiq {
		t.Fatal("Cuando LockedMargin cae <= MaintMargin ($400), debe disparar TriggeredLiq = true")
	}
}
