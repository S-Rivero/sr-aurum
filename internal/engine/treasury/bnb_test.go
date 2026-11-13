package treasury

import (
	"testing"

	"sr-aurum/pkg/domain"
)

func TestBNBConciliatorASOFAnd2017Fallback(t *testing.T) {
	// Serie BNBUSDT que arranca en t = 10:00 (cierra 10:01) a $10.00 y luego tiene hueco hasta t = 10:10 a $20.00
	t1000 := domain.NewTimestamp(10 * 3600_000)
	t1010 := t1000.Add(10 * domain.MinuteInMs)

	bnbCandles := []domain.Candle{
		{Timestamp: t1000, Open: domain.NewPrice(10), High: domain.NewPrice(10), Low: domain.NewPrice(10), Close: domain.NewPrice(10), Volume: domain.NewQty(100)},
		{Timestamp: t1010, Open: domain.NewPrice(20), High: domain.NewPrice(20), Low: domain.NewPrice(20), Close: domain.NewPrice(20), Volume: domain.NewQty(100)},
	}

	records := []FeeRecord{
		// 1. Fill en t = 09:00 (antes de que exista la primera vela cerrada de BNBUSDT en 10:01) -> Fallback a GrossFee ($1.00)
		{Timestamp: t1000.Add(-3600_000), NetFeeUSDT: domain.NewAmount(0.75), GrossFeeUSDT: domain.NewAmount(1.00)},
		// 2. Fill en t = 10:05 (en medio del hueco de liquidez: ASOF usa la vela de 10:00 cerrada a las 10:01 con BNB = $10.00)
		// Comisión grande de $25.00 USD -> con refillUnit = $10.00 USD debe consolidar k = 3 lotes ($30.00 = 3.0 BNB) en 1 sola recarga!
		{Timestamp: t1000.Add(5 * domain.MinuteInMs), NetFeeUSDT: domain.NewAmount(25.0), GrossFeeUSDT: domain.NewAmount(30.0)},
		// 3. Fill en t = 10:15 (usa vela de 10:10 cerrada a las 10:11 con BNB = $20.00):
		// Comisión de $5.00 USD = 0.25 BNB -> alcanza con los 0.50 BNB sobrantes del refill anterior (sin nueva recarga).
		{Timestamp: t1010.Add(5 * domain.MinuteInMs), NetFeeUSDT: domain.NewAmount(5.0), GrossFeeUSDT: domain.NewAmount(6.0)},
	}

	res := ConciliateBNB(records, bnbCandles, domain.MinuteInMs, 0, domain.NewAmount(10.0))

	if res.FallbackGrossUSDT != domain.NewAmount(1.0) {
		t.Fatalf("Fill previo a BNBUSDT debía ir a FallbackGrossUSDT ($1.00), obtenido %s", res.FallbackGrossUSDT)
	}
	if res.RefillCount != 1 || res.TotalRefillsUSDT != domain.NewAmount(30.0) || res.TotalRefillsBNB != domain.NewQty(3.0) {
		t.Fatalf("Recarga consolidada incorrecta: esperado Count=1 USDT=$30 BNB=3.0, obtenido %+v", res)
	}
	if res.TotalFeesPaidBNB != domain.NewQty(2.75) || res.FinalBalanceBNB != domain.NewQty(0.25) {
		t.Fatalf("Invariante 3 de Gas BNB incorrecto: Paid=%s Final=%s", res.TotalFeesPaidBNB, res.FinalBalanceBNB)
	}

	// Caso sin velas BNB disponibles en absoluto (ej. pre-listado): todos los fees deben caer a FallbackGrossUSDT
	emptyRes := ConciliateBNB(records, nil, domain.MinuteInMs, domain.NewQty(1.0), domain.NewAmount(10.0))
	wantFallback := domain.NewAmount(1.0).Add(domain.NewAmount(30.0)).Add(domain.NewAmount(6.0))
	if emptyRes.FallbackGrossUSDT != wantFallback || emptyRes.FinalBalanceBNB != domain.NewQty(1.0) || emptyRes.RefillCount != 0 {
		t.Fatalf("ConciliateBNB sin velas BNB falló fallback: obtenido %+v wantFallback=%s", emptyRes, wantFallback)
	}
}
