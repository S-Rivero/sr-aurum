package metrics

import (
	"sr-aurum/internal/engine/ledger"
	"sr-aurum/internal/engine/treasury"
	"sr-aurum/internal/engine/venue"
	"sr-aurum/pkg/domain"
)

// ExitReasonEndWindow identifica un ciclo cerrado virtualmente por snapshot al finalizar la ventana (Close-At-Fold-End).
const ExitReasonEndWindow uint8 = 254

// TradeCycle representa una operación completa desde LockMargin hasta LockedMargin == 0 (o Snapshot al cierre del fold).
type TradeCycle struct {
	EntryTime       domain.Timestamp
	ExitTime        domain.Timestamp
	GrossPnL        domain.Amount
	NetFeesBNB      domain.Amount
	FundingCashflow domain.Amount
	NetPnL          domain.Amount
	LockedPeak      domain.Amount
	ExitReason      uint8
	PartialCloses   int
	HoldDurationMs  int64
	ClosedAtWindow  bool
}

// ExtractTradeCycles reconstruye en O(N) todos los ciclos de operación desde los asientos del Ledger sincronizando
// prevLocked en cada asiento (absorbiendo DCA y cascada de funding, Acuerdo C5). Si openPos queda abierta al final,
// emite un ciclo de snapshot al precio lastCandle.Close y retorna también estCloseNetFee y openAtEnd == true (R6).
func ExtractTradeCycles(
	entries []ledger.JournalEntry,
	openPos venue.Position,
	inst venue.InstrumentSpec,
	lastCandle domain.Candle,
	evalEndMs domain.Timestamp,
) ([]TradeCycle, domain.Amount, bool) {
	return nil, 0, false
}

// ComputeTradesHash calcula el SHA-256 canónico sobre todos los asientos contables reales (SequenceID > 1) del Ledger
// para detección de ejes inertes, distinguiendo incluso posiciones abiertas al cierre con fechas distintas (Acuerdo C8).
func ComputeTradesHash(entries []ledger.JournalEntry) string {
	return ""
}

// ExtractFeeRecords reconstruye los registros de comisiones para auditoría BNB derivando GrossFeeUSDT mediante MulDiv
// sobre FeeAccrued y feePayFactorBps sin agrandar JournalEntry por encima de 64 bytes (Acuerdo M3).
func ExtractFeeRecords(entries []ledger.JournalEntry, feePayFactorBps int64) []treasury.FeeRecord {
	return nil
}
