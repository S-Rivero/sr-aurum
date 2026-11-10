package ledger

import "sr-aurum/pkg/domain"

// EventType representa el tipo de evento contable en el diario inmutable.
type EventType uint8

const (
	EventDeposit EventType = iota
	EventOrderPlaced
	EventOrderFilled
	EventFeeAccrued
	EventFundingSettled
	EventLiquidation
)

// JournalEntry representa un asiento contable inmutable de exactamente 64 bytes (1 cache line L1, 100% noscan).
type JournalEntry struct {
	SequenceID   int64
	OrderSeq     int64
	Timestamp    domain.Timestamp
	AmountDelta  domain.Amount
	Balance      domain.Amount
	LockedMargin domain.Amount
	FeeAccrued   domain.Amount
	EventType    EventType
	ReasonCode   uint8
	_            [6]byte
}

// Ledger gestiona la contabilidad aislada de una estrategia verificando la Invariante 3 en cada operación.
type Ledger struct {
	Symbol               domain.Symbol
	InitialCapital       domain.Amount
	AvailableCash        domain.Amount
	LockedMargin         domain.Amount
	RealizedPnL          domain.Amount
	NetFundingCashflow   domain.Amount
	AccruedFeesNetUSDT   domain.Amount
	AccruedFeesGrossUSDT domain.Amount
	Entries              []JournalEntry
}

// NewLedger inicializa un Ledger aislado con el capital inicial depositado y verifica la Invariante 3.
func NewLedger(symbol domain.Symbol, initialCapital domain.Amount, preallocEntries int) *Ledger {
	// TODO: implementar en T15
	return nil
}

// AssertInvariant3 verifica al satoshi que:
// InitialCapital + RealizedPnL + NetFundingCashflow == AvailableCash + LockedMargin,
// y que AvailableCash >= 0 y LockedMargin >= 0. Dispara panic inmediato ante cualquier discrepancia.
func (l *Ledger) AssertInvariant3() {
	// TODO: implementar en T15
}

// LockMargin bloquea marginToLock desde AvailableCash para abrir o ampliar una posición.
// Retorna false si AvailableCash < marginToLock (jamás permite saldo negativo ni pide prestado).
func (l *Ledger) LockMargin(orderSeq int64, ts domain.Timestamp, marginToLock, netFee, grossFee domain.Amount) bool {
	// TODO: implementar en T15
	return false
}

// SettleClose liquida un cierre parcial (fillQty < totalPosQty) o total (fillQty == totalPosQty) de posición.
// En cierre parcial libera MulDiv(LockedMargin, fillQty, totalPosQty); en cierre total libera el 100% de LockedMargin
// (0 satoshis huérfanos). Si isLiquidation == true, la pérdida queda topada exactamente en -marginReleased.
func (l *Ledger) SettleClose(orderSeq int64, ts domain.Timestamp, fillQty, totalPosQty domain.Qty, rawPnL, netFee, grossFee domain.Amount, isLiquidation bool, reason uint8) domain.Amount {
	// TODO: implementar en T15
	return 0
}

// SettleFunding registra un cobro o pago de Funding aplicando la cascada AvailableCash -> LockedMargin
// cuando un pago supera AvailableCash.
func (l *Ledger) SettleFunding(ts domain.Timestamp, cashflow domain.Amount) {
	// TODO: implementar en T15
}

// NetPnL retorna el beneficio neto descontando las comisiones con descuento BNB: RealizedPnL - AccruedFeesNetUSDT + NetFundingCashflow.
func (l *Ledger) NetPnL() domain.Amount {
	// TODO: implementar en T15
	return 0
}
