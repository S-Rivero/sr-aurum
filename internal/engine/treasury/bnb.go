package treasury

import (
	"sr-aurum/pkg/domain"
)

// FeeRecord representa un cobro de comisión devengado en una ejecución para su conciliación post-sweep en BNB.
type FeeRecord struct {
	Timestamp    domain.Timestamp
	NetFeeUSDT   domain.Amount
	GrossFeeUSDT domain.Amount
}

// BNBConciliationResult resume la auditoría de la billetera Spot BNB (saldo, recargas consolidadas y fallback pre-BNBUSDT).
type BNBConciliationResult struct {
	InitialBNB        domain.Qty
	TotalRefillsBNB   domain.Qty
	TotalRefillsUSDT  domain.Amount
	TotalFeesPaidBNB  domain.Qty
	FinalBalanceBNB   domain.Qty
	FallbackGrossUSDT domain.Amount
	RefillCount       int
}

// ConciliateBNB concilia secuencialmente los fees usando cursor monotónico ASOF sobre bnbCandles,
// consolida recargas en múltiplos de refillUnitUSDT, aplica fallback a GrossFeeUSDT si no hay vela BNB previa,
// y verifica el invariante contable de la billetera BNB.
func ConciliateBNB(records []FeeRecord, bnbCandles []domain.Candle, bnbStepMs int64, initialBNB domain.Qty, refillUnitUSDT domain.Amount) BNBConciliationResult {
	if bnbStepMs <= 0 {
		bnbStepMs = domain.MinuteInMs
	}

	res := BNBConciliationResult{
		InitialBNB:        initialBNB,
		FinalBalanceBNB:   initialBNB,
		FallbackGrossUSDT: domain.AmountFromRaw(0),
	}

	bnbIdx := 0

	for _, rec := range records {
		if len(bnbCandles) == 0 || rec.Timestamp < bnbCandles[0].CloseTime(bnbStepMs) {
			res.FallbackGrossUSDT = res.FallbackGrossUSDT.Add(rec.GrossFeeUSDT)
			continue
		}

		for bnbIdx+1 < len(bnbCandles) && bnbCandles[bnbIdx+1].CloseTime(bnbStepMs) <= rec.Timestamp {
			bnbIdx++
		}

		bnbPrice := bnbCandles[bnbIdx].ClosePrice()
		feeBNB := domain.QtyFromRaw(domain.MulDiv(rec.NetFeeUSDT.Raw(), domain.Scale, bnbPrice.Raw()))

		if res.FinalBalanceBNB < feeBNB {
			deficitBNB := feeBNB.Sub(res.FinalBalanceBNB)
			unitBNB := domain.QtyFromRaw(domain.MulDiv(refillUnitUSDT.Raw(), domain.Scale, bnbPrice.Raw()))
			k := domain.MulDivCeil(deficitBNB.Raw(), 1, unitBNB.Raw())
			if k < 1 {
				k = 1
			}
			addedBNB := domain.QtyFromRaw(unitBNB.Raw() * k)
			res.FinalBalanceBNB = res.FinalBalanceBNB.Add(addedBNB)
			res.TotalRefillsBNB = res.TotalRefillsBNB.Add(addedBNB)
			res.TotalRefillsUSDT = res.TotalRefillsUSDT.Add(domain.AmountFromRaw(refillUnitUSDT.Raw() * k))
			res.RefillCount++
		}

		res.FinalBalanceBNB = res.FinalBalanceBNB.Sub(feeBNB)
		res.TotalFeesPaidBNB = res.TotalFeesPaidBNB.Add(feeBNB)
	}

	if res.InitialBNB.Add(res.TotalRefillsBNB).Sub(res.TotalFeesPaidBNB) != res.FinalBalanceBNB || res.FinalBalanceBNB < 0 {
		panic("violación de Invariante 3 en billetera BNB")
	}

	return res
}
