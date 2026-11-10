package treasury

import "sr-aurum/pkg/domain"

// FeeRecord representa una comisión individual devengada en un fill para conciliar post-sweep.
type FeeRecord struct {
	Timestamp    domain.Timestamp
	NetFeeUSDT   domain.Amount // Comisión con descuento BNB
	GrossFeeUSDT domain.Amount // Comisión tarifa plena sin descuento BNB
}

// BNBConciliationResult resume la auditoría de la billetera Spot BNB post-sweep.
type BNBConciliationResult struct {
	InitialBNB          domain.Qty
	TotalRefillsBNB     domain.Qty
	TotalRefillsUSDT    domain.Amount
	TotalFeesPaidBNB    domain.Qty
	FinalBalanceBNB     domain.Qty
	FallbackGrossUSDT   domain.Amount // Comisiones cobradas a tarifa plena por ocurrir antes del listado de BNBUSDT (2017)
	RefillCount         int
}

// ConciliateBNB ejecuta post-sweep la conciliación de comisiones sobre la serie histórica bnbCandles (ordenada ascendentemente).
// - Usa un cursor monotónico ASOF: avanza bnbIdx mientras bnbCandles[bnbIdx+1].CloseTime(bnbStepMs) <= rec.Timestamp.
// - Si bnbCandles está vacío o rec.Timestamp < bnbCandles[0].CloseTime(bnbStepMs) (período Ago-Nov 2017 pre-BNBUSDT),
//   acumula rec.GrossFeeUSDT en FallbackGrossUSDT sin tocar el saldo BNB.
// - En caso contrario, convierte rec.NetFeeUSDT a BNB al precio Close de bnbCandles[bnbIdx]: feeBNB = MulDiv(NetFeeUSDT, Scale, bnbClose).
// - Si currentBNB < feeBNB, calcula en 1 sola división entera los lotes k = ceil(deficitBNB / refillBatchBNB) donde
//   refillBatchBNB = MulDiv(refillUnitUSDT, Scale, bnbClose), suma k*refillBatchBNB y descuenta feeBNB.
// - Verifica al final la Invariante 3 de Gas: InitialBNB + TotalRefillsBNB - TotalFeesPaidBNB == FinalBalanceBNB >= 0.
func ConciliateBNB(records []FeeRecord, bnbCandles []domain.Candle, bnbStepMs int64, initialBNB domain.Qty, refillUnitUSDT domain.Amount) BNBConciliationResult {
	// TODO: implementar en T17
	return BNBConciliationResult{}
}
