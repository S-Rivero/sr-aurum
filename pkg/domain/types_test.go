package domain

import (
	"testing"
)

func TestMulDivOverflowProtection(t *testing.T) {
	// Bitcoin a 70.000 USD (en escala 1e-8: 70_000 * 1e8 = 7_000_000_000_000)
	price := NewPrice(70000.0)

	// Compramos 2.5 BTC (en escala 1e-8: 2.5 * 1e8 = 250_000_000)
	qty := NewQty(2.5)

	// Multiplicación directa en int64: 7e12 * 2.5e8 = 1.75e21 (supera 9.22e18 de int64 max!)
	// Pero price.Mul(qty) usa 128 bits:
	notional := price.Mul(qty)

	expectedNotional := NewAmount(175000.0) // 70.000 * 2.5 = 175.000 USD

	if notional != expectedNotional {
		t.Fatalf("Esperado %s, obtenido %s", expectedNotional, notional)
	}

	if notional.ToFloat() != 175000.0 {
		t.Fatalf("Esperado float 175000.0, obtenido %f", notional.ToFloat())
	}
}

func TestEncapsulatedOrderID(t *testing.T) {
	id1 := NewOrderID("BINANCE_ORD_001")
	id2 := NewOrderID("BINANCE_ORD_001")
	id3 := NewOrderID("BINANCE_ORD_002")

	if id1 != id2 {
		t.Fatal("OrderIDs iguales deberían ser comparables por valor")
	}

	if id1 == id3 {
		t.Fatal("OrderIDs distintos no deberían ser iguales")
	}

	if id1.String() != "BINANCE_ORD_001" {
		t.Fatalf("Esperado string 'BINANCE_ORD_001', obtenido '%s'", id1.String())
	}
}

func TestTypeRestrictedOperations(t *testing.T) {
	amt1 := NewAmount(1000.0)
	amt2 := NewAmount(250.50)

	sum := amt1.Add(amt2)
	expectedSum := NewAmount(1250.50)
	if sum != expectedSum {
		t.Fatalf("Suma errónea: esperado %s, obtenido %s", expectedSum, sum)
	}

	fee := amt1.MulRate(0.0005) // 0.05% de 1000 = 0.50
	expectedFee := NewAmount(0.50)
	if fee != expectedFee {
		t.Fatalf("Comisión errónea: esperado %s, obtenido %s", expectedFee, fee)
	}
}
