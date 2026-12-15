package exits

import (
	"testing"

	"sr-aurum/internal/engine/venue"
	"sr-aurum/pkg/domain"
)

func TestComputeInitialStopPriceWithATR(t *testing.T) {
	tick := domain.NewPrice(0.01)
	entry := domain.NewPrice(1000.0)
	atr := domain.NewPrice(20.0) // 2% ATR

	// Long: fixed SL 10% -> 900; ATR 2.5x -> 1000 - 50 = 950 (tighter -> wins).
	got := ComputeInitialStopPriceWithATR(domain.SideLong, entry, 1, domain.NewRate(0.10), atr, domain.NewRate(2.5), tick)
	want := domain.NewPrice(950.0)
	if got != want {
		t.Fatalf("Long tighter ATR stop = %s, want %s", got, want)
	}

	// Long: fixed SL 3% -> 970; ATR 2.5x -> 950 (fixed floor is tighter -> fixed wins, Invariant 12).
	gotFloor := ComputeInitialStopPriceWithATR(domain.SideLong, entry, 1, domain.NewRate(0.03), atr, domain.NewRate(2.5), tick)
	wantFloor := domain.NewPrice(970.0)
	if gotFloor != wantFloor {
		t.Fatalf("Long fixed safety floor = %s, want %s", gotFloor, wantFloor)
	}

	// Short 2x: fixed SL 20% margin (10% price) -> 1100; ATR 2.0x -> 1040 (tighter -> wins).
	gotShort := ComputeInitialStopPriceWithATR(domain.SideShort, entry, 2, domain.NewRate(0.20), atr, domain.NewRate(2.0), tick)
	wantShort := domain.NewPrice(1040.0)
	if gotShort != wantShort {
		t.Fatalf("Short tighter ATR stop = %s, want %s", gotShort, wantShort)
	}
}

func TestUpdateChandelierStopMonotonicAndZeroAlloc(t *testing.T) {
	tick := domain.NewPrice(0.01)
	atr := domain.NewPrice(10.0)
	mult := domain.NewRate(3.0) // 3 * 10 = 30

	pos := venue.Position{
		IsOpen:     true,
		Side:       domain.SideLong,
		EntryPrice: domain.NewPrice(1000.0),
		Leverage:   1,
		StopPrice:  domain.NewPrice(950.0),
	}
	peak := domain.NewPrice(1000.0)

	// Price rises to 1050 -> Chandelier = 1050 - 30 = 1020 > 950 -> advances!
	UpdateChandelierStop(domain.Candle{High: domain.NewPrice(1050.0)}, &pos, &peak, atr, mult, tick)
	if pos.StopPrice != domain.NewPrice(1020.0) {
		t.Fatalf("StopPrice = %s, want 1020.00", pos.StopPrice)
	}

	// ATR spikes to 25 (3*25=75 -> 1050-75=975 < 1020) -> MUST NOT retreat (ratchet law).
	UpdateChandelierStop(domain.Candle{High: domain.NewPrice(1040.0)}, &pos, &peak, domain.NewPrice(25.0), mult, tick)
	if pos.StopPrice != domain.NewPrice(1020.0) {
		t.Fatalf("Chandelier retrocedió: %s, esperado 1020.00", pos.StopPrice)
	}

	// Short monotonic check.
	posS := venue.Position{
		IsOpen:     true,
		Side:       domain.SideShort,
		EntryPrice: domain.NewPrice(1000.0),
		Leverage:   2,
		StopPrice:  domain.NewPrice(1060.0),
	}
	peakS := domain.NewPrice(1000.0)
	UpdateChandelierStop(domain.Candle{Low: domain.NewPrice(940.0)}, &posS, &peakS, atr, mult, tick)
	if posS.StopPrice != domain.NewPrice(970.0) {
		t.Fatalf("Short Chandelier StopPrice = %s, want 970.00", posS.StopPrice)
	}
	UpdateChandelierStop(domain.Candle{Low: domain.NewPrice(955.0)}, &posS, &peakS, domain.NewPrice(25.0), mult, tick)
	if posS.StopPrice != domain.NewPrice(970.0) {
		t.Fatalf("Short Chandelier retrocedió: %s, esperado 970.00", posS.StopPrice)
	}

	allocs := testing.AllocsPerRun(1000, func() {
		UpdateChandelierStop(domain.Candle{High: domain.NewPrice(1050.0)}, &pos, &peak, atr, mult, tick)
	})
	if allocs > 0 {
		t.Fatalf("UpdateChandelierStop alocó %.1f allocs/op, esperado 0", allocs)
	}
}
