package ledger

import "sr-aurum/pkg/domain"

// EventType identifica el tipo de evento contable registrado en el Ledger.
type EventType uint8

// Eventos contables soportados en el libro mayor aislado.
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
	if preallocEntries < 1 {
		preallocEntries = 1
	}
	l := &Ledger{
		Symbol:         symbol,
		InitialCapital: initialCapital,
		AvailableCash:  initialCapital,
		Entries:        make([]JournalEntry, 0, preallocEntries),
	}
	l.Entries = append(l.Entries, JournalEntry{
		SequenceID:   1,
		AmountDelta:  initialCapital,
		Balance:      l.AvailableCash,
		LockedMargin: 0,
		EventType:    EventDeposit,
	})
	l.AssertInvariant3()
	return l
}

// AssertInvariant3 verifica al satoshi que:
// InitialCapital + RealizedPnL + NetFundingCashflow == AvailableCash + LockedMargin,
// y que AvailableCash >= 0 y LockedMargin >= 0. Dispara panic inmediato ante cualquier discrepancia.
func (l *Ledger) AssertInvariant3() {
	if l.AvailableCash < 0 || l.LockedMargin < 0 {
		panic("violacion de Invariante 3 contable")
	}
	lhs := l.InitialCapital.Add(l.RealizedPnL).Add(l.NetFundingCashflow)
	rhs := l.AvailableCash.Add(l.LockedMargin)
	if lhs != rhs {
		panic("violacion de Invariante 3 contable")
	}
}

// LockMargin bloquea marginToLock desde AvailableCash para abrir o ampliar una posición.
// Retorna false si AvailableCash < marginToLock (jamás permite saldo negativo ni pide prestado).
func (l *Ledger) LockMargin(orderSeq int64, ts domain.Timestamp, marginToLock, netFee, grossFee domain.Amount) bool {
	if marginToLock <= 0 || l.AvailableCash < marginToLock {
		return false
	}
	l.AvailableCash = l.AvailableCash.Sub(marginToLock)
	l.LockedMargin = l.LockedMargin.Add(marginToLock)
	l.AccruedFeesNetUSDT = l.AccruedFeesNetUSDT.Add(netFee)
	l.AccruedFeesGrossUSDT = l.AccruedFeesGrossUSDT.Add(grossFee)

	l.Entries = append(l.Entries, JournalEntry{
		SequenceID:   int64(len(l.Entries) + 1),
		OrderSeq:     orderSeq,
		Timestamp:    ts,
		AmountDelta:  -marginToLock,
		Balance:      l.AvailableCash,
		LockedMargin: l.LockedMargin,
		FeeAccrued:   netFee,
		EventType:    EventOrderFilled,
	})
	l.AssertInvariant3()
	return true
}

// SettleClose liquida un cierre parcial (fillQty < totalPosQty) o total (fillQty == totalPosQty) de posición.
// En cierre parcial libera MulDiv(LockedMargin, fillQty, totalPosQty); en cierre total libera el 100% de LockedMargin
// (0 satoshis huérfanos). Si isLiquidation == true, la pérdida queda topada exactamente en -marginReleased.
func (l *Ledger) SettleClose(orderSeq int64, ts domain.Timestamp, fillQty, totalPosQty domain.Qty, rawPnL, netFee, grossFee domain.Amount, isLiquidation bool, reason uint8) domain.Amount {
	if fillQty <= 0 || totalPosQty <= 0 {
		return 0
	}

	var marginReleased domain.Amount
	if fillQty >= totalPosQty {
		marginReleased = l.LockedMargin
	} else {
		marginReleased = domain.AmountFromRaw(domain.MulDiv(l.LockedMargin.Raw(), fillQty.Raw(), totalPosQty.Raw()))
	}

	effPnL := rawPnL
	if isLiquidation || rawPnL < -marginReleased {
		effPnL = -marginReleased
	}

	l.LockedMargin = l.LockedMargin.Sub(marginReleased)
	l.AvailableCash = l.AvailableCash.Add(marginReleased).Add(effPnL)
	l.RealizedPnL = l.RealizedPnL.Add(effPnL)
	l.AccruedFeesNetUSDT = l.AccruedFeesNetUSDT.Add(netFee)
	l.AccruedFeesGrossUSDT = l.AccruedFeesGrossUSDT.Add(grossFee)

	evType := EventOrderFilled
	if isLiquidation {
		evType = EventLiquidation
	}

	l.Entries = append(l.Entries, JournalEntry{
		SequenceID:   int64(len(l.Entries) + 1),
		OrderSeq:     orderSeq,
		Timestamp:    ts,
		AmountDelta:  marginReleased.Add(effPnL),
		Balance:      l.AvailableCash,
		LockedMargin: l.LockedMargin,
		FeeAccrued:   netFee,
		EventType:    evType,
		ReasonCode:   reason,
	})
	l.AssertInvariant3()
	return effPnL
}

// SettleFunding registra un cobro o pago de Funding aplicando la cascada AvailableCash -> LockedMargin
// cuando un pago supera AvailableCash.
func (l *Ledger) SettleFunding(ts domain.Timestamp, cashflow domain.Amount) {
	l.NetFundingCashflow = l.NetFundingCashflow.Add(cashflow)

	if cashflow >= 0 {
		l.AvailableCash = l.AvailableCash.Add(cashflow)
	} else {
		cost := -cashflow
		if l.AvailableCash >= cost {
			l.AvailableCash = l.AvailableCash.Sub(cost)
		} else {
			shortfall := cost.Sub(l.AvailableCash)
			l.AvailableCash = 0
			l.LockedMargin = l.LockedMargin.Sub(shortfall)
		}
	}

	l.Entries = append(l.Entries, JournalEntry{
		SequenceID:   int64(len(l.Entries) + 1),
		Timestamp:    ts,
		AmountDelta:  cashflow,
		Balance:      l.AvailableCash,
		LockedMargin: l.LockedMargin,
		EventType:    EventFundingSettled,
	})
	l.AssertInvariant3()
}

// NetPnL retorna el beneficio neto descontando comisiones con descuento BNB: RealizedPnL - AccruedFeesNetUSDT + NetFundingCashflow.
func (l *Ledger) NetPnL() domain.Amount {
	return l.RealizedPnL.Sub(l.AccruedFeesNetUSDT).Add(l.NetFundingCashflow)
}

// Reset limpia exhaustivamente el libro mayor reutilizando el slice Entries subyacente, reinserta el depósito inicial
// y verifica la Invariante 3 (0 allocs/op en hot-path del sweeper, Acuerdo C2).
func (l *Ledger) Reset(symbol domain.Symbol, initialCapital domain.Amount) {
	l.Symbol = symbol
	l.InitialCapital = initialCapital
	l.AvailableCash = initialCapital
	l.LockedMargin = 0
	l.RealizedPnL = 0
	l.NetFundingCashflow = 0
	l.AccruedFeesNetUSDT = 0
	l.AccruedFeesGrossUSDT = 0

	if cap(l.Entries) == 0 {
		l.Entries = make([]JournalEntry, 0, 1)
	} else {
		l.Entries = l.Entries[:0]
	}
	l.Entries = append(l.Entries, JournalEntry{
		SequenceID:   1,
		AmountDelta:  initialCapital,
		Balance:      l.AvailableCash,
		LockedMargin: 0,
		EventType:    EventDeposit,
	})
	l.AssertInvariant3()
}
