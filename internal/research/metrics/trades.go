package metrics

import (
	"crypto/sha256"
	"encoding/binary"
	"encoding/hex"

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
	cycles := make([]TradeCycle, 0, len(entries)/2+1)
	var prevLocked domain.Amount
	var cur TradeCycle
	inCycle := false

	for _, e := range entries {
		switch e.EventType {
		case ledger.EventDeposit:
			// Depósito inicial; solo sincroniza prevLocked al final del paso.

		case ledger.EventOrderFilled:
			if e.AmountDelta < 0 {
				// LockMargin inicial o ampliación DCA.
				if !inCycle {
					inCycle = true
					cur = TradeCycle{
						EntryTime: e.Timestamp,
					}
				}
				cur.NetFeesBNB = cur.NetFeesBNB.Add(e.FeeAccrued)
				if e.LockedMargin > cur.LockedPeak {
					cur.LockedPeak = e.LockedMargin
				}
			} else if inCycle {
				// SettleClose parcial o total.
				marginReleased := prevLocked.Sub(e.LockedMargin)
				effPnL := e.AmountDelta.Sub(marginReleased)
				cur.GrossPnL = cur.GrossPnL.Add(effPnL)
				cur.NetFeesBNB = cur.NetFeesBNB.Add(e.FeeAccrued)
				cur.ExitReason = e.ReasonCode
				if e.LockedMargin > 0 {
					cur.PartialCloses++
				}
			}

		case ledger.EventFundingSettled:
			if inCycle {
				cur.FundingCashflow = cur.FundingCashflow.Add(e.AmountDelta)
			}

		case ledger.EventLiquidation:
			if inCycle {
				marginReleased := prevLocked.Sub(e.LockedMargin)
				effPnL := e.AmountDelta.Sub(marginReleased)
				cur.GrossPnL = cur.GrossPnL.Add(effPnL)
				cur.NetFeesBNB = cur.NetFeesBNB.Add(e.FeeAccrued)
				cur.ExitReason = e.ReasonCode
				if e.LockedMargin > 0 {
					cur.PartialCloses++
				}
			}
		}

		// Acuerdo C5: sincronizar prevLocked en CADA asiento para absorber cascada de funding y DCA.
		prevLocked = e.LockedMargin

		if inCycle && e.LockedMargin == 0 {
			cur.ExitTime = e.Timestamp
			cur.NetPnL = cur.GrossPnL.Sub(cur.NetFeesBNB).Add(cur.FundingCashflow)
			cur.HoldDurationMs = cur.ExitTime.Sub(cur.EntryTime)
			if cur.HoldDurationMs < 0 {
				cur.HoldDurationMs = 0
			}
			cycles = append(cycles, cur)
			inCycle = false
		}
	}

	// Refuerzo R6: Snapshot realista al cierre del período (Close-At-Fold-End) si quedó posición abierta.
	var estCloseNetFee domain.Amount
	openAtEnd := false
	if inCycle && openPos.IsOpen && openPos.Qty > 0 {
		openAtEnd = true
		var unrealized domain.Amount
		if openPos.Side == domain.SideShort {
			unrealized = (openPos.EntryPrice - lastCandle.Close).Mul(openPos.Qty)
		} else {
			unrealized = (lastCandle.Close - openPos.EntryPrice).Mul(openPos.Qty)
		}
		// Tope de margen aislado: la pérdida flotante no puede exceder -prevLocked.
		if unrealized < -prevLocked {
			unrealized = -prevLocked
		}
		estCloseNetFee, _ = venue.CalculateFillFees(inst, lastCandle.Close, openPos.Qty, false)

		cur.ExitTime = evalEndMs
		cur.GrossPnL = cur.GrossPnL.Add(unrealized)
		cur.NetFeesBNB = cur.NetFeesBNB.Add(estCloseNetFee)
		cur.NetPnL = cur.GrossPnL.Sub(cur.NetFeesBNB).Add(cur.FundingCashflow)
		cur.ExitReason = ExitReasonEndWindow
		cur.ClosedAtWindow = true
		cur.HoldDurationMs = cur.ExitTime.Sub(cur.EntryTime)
		if cur.HoldDurationMs < 0 {
			cur.HoldDurationMs = 0
		}
		cycles = append(cycles, cur)
	}

	return cycles, estCloseNetFee, openAtEnd
}

// ComputeTradesHash calcula el SHA-256 canónico sobre todos los asientos contables reales (SequenceID > 1) del Ledger
// para detección de ejes inertes, distinguiendo incluso posiciones abiertas al cierre con fechas distintas (Acuerdo C8).
func ComputeTradesHash(entries []ledger.JournalEntry) string {
	h := sha256.New()
	var buf [34]byte
	for _, e := range entries {
		if e.SequenceID <= 1 {
			continue
		}
		binary.LittleEndian.PutUint64(buf[0:8], uint64(e.Timestamp.Raw()))
		binary.LittleEndian.PutUint64(buf[8:16], uint64(e.AmountDelta.Raw()))
		binary.LittleEndian.PutUint64(buf[16:24], uint64(e.LockedMargin.Raw()))
		binary.LittleEndian.PutUint64(buf[24:32], uint64(e.FeeAccrued.Raw()))
		buf[32] = uint8(e.EventType)
		buf[33] = e.ReasonCode
		_, _ = h.Write(buf[:])
	}
	return hex.EncodeToString(h.Sum(nil))
}

// ExtractFeeRecords reconstruye los registros de comisiones para auditoría BNB derivando GrossFeeUSDT mediante MulDiv
// sobre FeeAccrued y feePayFactorBps sin agrandar JournalEntry por encima de 64 bytes (Acuerdo M3).
func ExtractFeeRecords(entries []ledger.JournalEntry, feePayFactorBps int64) []treasury.FeeRecord {
	if feePayFactorBps <= 0 {
		feePayFactorBps = domain.BpsScale
	}
	records := make([]treasury.FeeRecord, 0, len(entries))
	for _, e := range entries {
		if e.FeeAccrued <= 0 {
			continue
		}
		gross := domain.AmountFromRaw(domain.MulDiv(e.FeeAccrued.Raw(), domain.BpsScale, feePayFactorBps))
		records = append(records, treasury.FeeRecord{
			Timestamp:    e.Timestamp,
			NetFeeUSDT:   e.FeeAccrued,
			GrossFeeUSDT: gross,
		})
	}
	return records
}
