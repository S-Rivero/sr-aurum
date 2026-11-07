package domain

import (
	"testing"
)

func TestGapErrorFormatting(t *testing.T) {
	gaps := []Gap{
		{StartMs: 60000, EndMs: 180000, Missing: 2},
		{StartMs: 300000, EndMs: 420000, Missing: 2},
	}

	err := &GapError{Gaps: gaps}
	if err.TotalMissing() != 4 {
		t.Fatalf("Esperado 4 faltantes, obtenido %d", err.TotalMissing())
	}

	expectedStr := "serie temporal con 2 huecos (4 velas faltantes)"
	if err.Error() != expectedStr {
		t.Fatalf("Esperado error string '%s', obtenido '%s'", expectedStr, err.Error())
	}
}

func TestKnownGapMatching(t *testing.T) {
	kg := KnownGap{
		Venue:   VenueSpot,
		Symbol:  Symbol("BTCUSDT"),
		StartMs: 1000,
		EndMs:   5000,
		Reason:  "Mantenimiento programado de motor",
	}

	// Coincide exacto o submantenimiento
	matchingGap := Gap{StartMs: 1000, EndMs: 4000, Missing: 3}
	if !kg.Matches(VenueSpot, Symbol("BTCUSDT"), matchingGap) {
		t.Fatal("Debería coincidir con el mantenimiento programado")
	}

	// No coincide símbolo
	if kg.Matches(VenueSpot, Symbol("ETHUSDT"), matchingGap) {
		t.Fatal("No debería coincidir para otro símbolo")
	}

	// Comodín de venue y símbolo
	kgWildcard := KnownGap{
		StartMs: 1000,
		EndMs:   5000,
		Reason:  "Incidente global de red",
	}
	if !kgWildcard.Matches(VenuePerp, Symbol("SOLUSDT"), matchingGap) {
		t.Fatal("Comodín debería coincidir con cualquier venue y símbolo")
	}
}
