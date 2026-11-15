package venue

import (
	"testing"

	"sr-aurum/pkg/domain"
)

func TestOrdersSlippageQuantizeAndFees(t *testing.T) {
	// 1. Activo barato (tipo PEPE = 100 satoshis, tickSize = 1 satoshi, slippage = 2 bps)
	// En compra: MulDivCeil(100, 10002, 10000) = 101 satoshis (jamás se trunca a 100!)
	pepe := domain.PriceFromRaw(100)
	tick1 := domain.PriceFromRaw(1)
	buyPepe := ApplySlippageAndQuantize(pepe, true, 2, tick1)
	if buyPepe != domain.PriceFromRaw(101) {
		t.Fatalf("Compra en activo barato debe subir al menos 1 satoshi por MulDivCeil: esperado 101, obtenido %d", buyPepe.Raw())
	}
	sellPepe := ApplySlippageAndQuantize(pepe, false, 2, tick1)
	if sellPepe != domain.PriceFromRaw(99) {
		t.Fatalf("Venta en activo barato debe bajar por MulDiv floor: esperado 99, obtenido %d", sellPepe.Raw())
	}

	// 2. Cuantización direccional a tickSize = $0.01 (1_000_000 raw) sobre precio $10.00
	// Compra: $10.00 + 2 bps = $10.002 -> QuantizeCeil($0.01) = $10.01
	// Venta:  $10.00 - 2 bps = $9.998  -> QuantizeFloor($0.01) = $9.99
	p10 := domain.NewPrice(10.0)
	tickCent := domain.NewPrice(0.01)
	buy10 := ApplySlippageAndQuantize(p10, true, 2, tickCent)
	if buy10 != domain.NewPrice(10.01) {
		t.Fatalf("Compra $10 con tick $0.01 esperado $10.01, obtenido %s", buy10)
	}
	sell10 := ApplySlippageAndQuantize(p10, false, 2, tickCent)
	if sell10 != domain.NewPrice(9.99) {
		t.Fatalf("Venta $10 con tick $0.01 esperado $9.99, obtenido %s", sell10)
	}

	// 3. Caso borde: venta con precio mínimo donde floor daría 0 -> debe quedar en tickSize
	tiny := tickCent
	sellTiny := ApplySlippageAndQuantize(tiny, false, 5000, tickCent)
	if sellTiny != tickCent {
		t.Fatalf("Venta nunca debe caer por debajo de tickSize: esperado %s, obtenido %s", tickCent, sellTiny)
	}

	// 4. Comisiones Spot (25% descuento BNB) vs Perp (10% descuento BNB)
	spotSpec := InstrumentSpec{
		Venue:        domain.VenueSpot,
		TickSize:     tickCent,
		LotSize:      domain.NewQty(0.001),
		MakerFeeRate: domain.NewRate(0.0010), // 0.10%
		TakerFeeRate: domain.NewRate(0.0010), // 0.10%
		SlippageBps:  2,
	}
	// Nocional = $1000 * 1.0 = $1000 -> Gross = $1.00, Net Spot (75%) = $0.75
	netSpot, grossSpot := CalculateFillFees(spotSpec, domain.NewPrice(1000.0), domain.NewQty(1.0), false)
	if grossSpot != domain.NewAmount(1.0) || netSpot != domain.NewAmount(0.75) {
		t.Fatalf("Fees Spot incorrectos: net=%s gross=%s", netSpot, grossSpot)
	}

	perpSpec := InstrumentSpec{
		Venue:        domain.VenuePerp,
		TickSize:     tickCent,
		LotSize:      domain.NewQty(0.001),
		MakerFeeRate: domain.NewRate(0.0002), // 0.02%
		TakerFeeRate: domain.NewRate(0.0005), // 0.05%
		SlippageBps:  2,
	}
	// Nocional = $10000 * 1.0 = $10000 -> Taker Gross = $5.00, Net Perp (90%) = $4.50
	netPerp, grossPerp := CalculateFillFees(perpSpec, domain.NewPrice(10000.0), domain.NewQty(1.0), false)
	if grossPerp != domain.NewAmount(5.0) || netPerp != domain.NewAmount(4.5) {
		t.Fatalf("Fees Perp Taker incorrectos: net=%s gross=%s", netPerp, grossPerp)
	}

	// 5. Factor de pago parametrizado (FeePayFactorBps) y fallback a 100% en otros venues
	spotNoDiscount := spotSpec
	spotNoDiscount.FeePayFactorBps = domain.BpsScale // 10000 bps = 0% descuento
	netNoDisc, grossNoDisc := CalculateFillFees(spotNoDiscount, domain.NewPrice(1000.0), domain.NewQty(1.0), false)
	if grossNoDisc != domain.NewAmount(1.0) || netNoDisc != domain.NewAmount(1.0) {
		t.Fatalf("FeePayFactorBps=10000 debía anular descuento: net=%s gross=%s", netNoDisc, grossNoDisc)
	}

	equitySpec := InstrumentSpec{
		Venue:           domain.VenueType("equities"),
		TickSize:        tickCent,
		LotSize:         domain.NewQty(1.0),
		MakerFeeRate:    domain.NewRate(0.0010),
		TakerFeeRate:    domain.NewRate(0.0010),
		FeePayFactorBps: 8000, // 20% descuento custom
	}
	netEq, grossEq := CalculateFillFees(equitySpec, domain.NewPrice(100.0), domain.NewQty(10.0), true)
	if grossEq != domain.NewAmount(1.0) || netEq != domain.NewAmount(0.80) {
		t.Fatalf("Fees venue custom con FeePayFactorBps=8000 incorrectos: net=%s gross=%s", netEq, grossEq)
	}

	equityDefault := equitySpec
	equityDefault.FeePayFactorBps = 0
	netEqDef, grossEqDef := CalculateFillFees(equityDefault, domain.NewPrice(100.0), domain.NewQty(10.0), true)
	if grossEqDef != domain.NewAmount(1.0) || netEqDef != domain.NewAmount(1.0) {
		t.Fatalf("Venue desconocido con FeePayFactorBps=0 debía cobrar 100%%: net=%s gross=%s", netEqDef, grossEqDef)
	}
}
