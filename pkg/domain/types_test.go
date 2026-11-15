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

func TestExtendedTypes(t *testing.T) {
	// Rate
	rate := NewRate(0.0001) // 0.01%
	if rate.Raw() != 10000 {
		t.Fatalf("Esperado raw 10000, obtenido %d", rate.Raw())
	}
	if rate.ToFloat() != 0.0001 {
		t.Fatalf("Esperado float 0.0001, obtenido %f", rate.ToFloat())
	}

	// Negative rate
	negRate := NewRate(-0.00025)
	if negRate.Raw() != -25000 {
		t.Fatalf("Esperado raw -25000, obtenido %d", negRate.Raw())
	}

	// VenueType
	vt, err := NewVenueType("spot")
	if err != nil || vt != VenueSpot {
		t.Fatalf("Esperado VenueSpot, obtenido %s (err: %v)", vt, err)
	}
	vtPerp, err := NewVenueType("USDM_PERP")
	if err != nil || vtPerp != VenuePerp {
		t.Fatalf("Esperado VenuePerp, obtenido %s (err: %v)", vtPerp, err)
	}
	_, err = NewVenueType("invalido")
	if err == nil {
		t.Fatal("Esperado error para venue inválido")
	}
	if !VenueSpot.IsValid() || !VenuePerp.IsValid() {
		t.Fatal("VenueSpot y VenuePerp deberían ser válidos")
	}
	if VenueType("otro").IsValid() {
		t.Fatal("VenueType inválido no debería ser IsValid()")
	}

	// Symbol
	sym, err := NewSymbol("btcusdt")
	if err != nil || sym.String() != "BTCUSDT" {
		t.Fatalf("Esperado BTCUSDT, obtenido %s (err: %v)", sym, err)
	}
	_, err = NewSymbol("btc") // muy corto
	if err == nil {
		t.Fatal("Esperado error para símbolo menor a 5 caracteres")
	}
}

func TestPhase2PrimitivesAndQuantization(t *testing.T) {
	if MinuteInMs != 60_000 {
		t.Fatalf("MinuteInMs esperado 60000, obtenido %d", MinuteInMs)
	}
	if BpsScale != 10_000 {
		t.Fatalf("BpsScale esperado 10000, obtenido %d", BpsScale)
	}

	if !SideLong.IsValid() || !SideShort.IsValid() || Side(0).IsValid() {
		t.Fatal("Validación de Side incorrecta")
	}
	if SideLong.String() != "LONG" || SideShort.String() != "SHORT" || Side(99).String() != "UNKNOWN" {
		t.Fatal("Representación String de Side incorrecta")
	}

	// MulDivCeil en activo barato (PEPE: 100 satoshis, slippage 2 bps = 100 * 10002 / 10000 = 100.02 -> ceil 101)
	pepeRaw := int64(100)
	buySlip := MulDivCeil(pepeRaw, BpsScale+2, BpsScale)
	if buySlip != 101 {
		t.Fatalf("MulDivCeil esperado 101, obtenido %d", buySlip)
	}
	// División exacta no debe incrementar
	exact := MulDivCeil(10_000, BpsScale+2, BpsScale)
	if exact != 10_002 {
		t.Fatalf("MulDivCeil exacto esperado 10002, obtenido %d", exact)
	}
	// Negativos hacia +infinito (-100 * 10002 / 10000 = -100.02 -> ceil hacia +inf es -100)
	negCeil := MulDivCeil(-100, BpsScale+2, BpsScale)
	if negCeil != -100 {
		t.Fatalf("MulDivCeil negativo esperado -100, obtenido %d", negCeil)
	}

	// QuantizeFloor y QuantizeCeil en Price (tickSize = 0.01 = 1_000_000 raw)
	tick := NewPrice(0.01)
	p := PriceFromRaw(10_002_000) // 0.10002000
	if p.QuantizeFloor(tick) != NewPrice(0.10) {
		t.Fatalf("QuantizeFloor esperado 0.10, obtenido %s", p.QuantizeFloor(tick))
	}
	if p.QuantizeCeil(tick) != NewPrice(0.11) {
		t.Fatalf("QuantizeCeil esperado 0.11, obtenido %s", p.QuantizeCeil(tick))
	}
	// Ya alineado al tick
	aligned := NewPrice(0.15)
	if aligned.QuantizeCeil(tick) != aligned || aligned.QuantizeFloor(tick) != aligned {
		t.Fatal("Precio ya alineado al tick no debe cambiar")
	}

	// QuantizeFloor en Qty (lotSize = 0.001 = 100_000 raw)
	lot := NewQty(0.001)
	q := NewQty(0.0037)
	if q.QuantizeFloor(lot) != NewQty(0.003) {
		t.Fatalf("Qty.QuantizeFloor esperado 0.003, obtenido %s", q.QuantizeFloor(lot))
	}
}
