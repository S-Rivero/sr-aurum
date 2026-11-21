package ledger

import (
	"testing"
	"unsafe"

	"sr-aurum/pkg/domain"
)

func TestLedgerJournal64BytesAndInvariant3(t *testing.T) {
	// 1. Verificar tamaño exacto de 64 bytes (1 cache line L1) de JournalEntry
	if sz := unsafe.Sizeof(JournalEntry{}); sz != 64 {
		t.Fatalf("JournalEntry debe medir exactamente 64 bytes, obtenido %d", sz)
	}

	l := NewLedger("BTCUSDT", domain.NewAmount(1000.0), 16)
	if l == nil {
		t.Fatal("NewLedger retornó nil")
	}
	l.AssertInvariant3()

	// 2. Rechazo por saldo insuficiente (jamás toma prestado)
	if l.LockMargin(1, domain.NewTimestamp(60_000), domain.NewAmount(1500.0), 0, 0) {
		t.Fatal("LockMargin debía rechazar orden mayor a AvailableCash")
	}

	// 3. Apertura con $100 de margen y cierre en 3 tercios iguales (0.001 de 0.003 BTC cada uno)
	// Verifica que NO quede ni 1 satoshi huérfano en LockedMargin al cerrar el 3er tercio!
	if !l.LockMargin(1, domain.NewTimestamp(60_000), domain.NewAmount(100.0), domain.NewAmount(0.1), domain.NewAmount(0.12)) {
		t.Fatal("LockMargin de $100 debía ser aceptado")
	}
	// Tramo 1: 0.001 de 0.003 BTC
	l.SettleClose(2, domain.NewTimestamp(120_000), domain.NewQty(0.001), domain.NewQty(0.003), domain.NewAmount(5.0), domain.NewAmount(0.1), domain.NewAmount(0.12), false, 1)
	// Tramo 2: 0.001 de los 0.002 BTC restantes
	l.SettleClose(3, domain.NewTimestamp(180_000), domain.NewQty(0.001), domain.NewQty(0.002), domain.NewAmount(5.0), domain.NewAmount(0.1), domain.NewAmount(0.12), false, 1)
	// Tramo 3 (último): 0.001 de 0.001 BTC restante -> LockedMargin debe quedar en 0 exacto!
	l.SettleClose(4, domain.NewTimestamp(240_000), domain.NewQty(0.001), domain.NewQty(0.001), domain.NewAmount(5.0), domain.NewAmount(0.1), domain.NewAmount(0.12), false, 1)

	if l.LockedMargin != 0 {
		t.Fatalf("SATOSHI HUÉRFANO DETECTADO: LockedMargin debía ser 0 tras cerrar los 3 tercios, quedó en %d", l.LockedMargin.Raw())
	}
	l.AssertInvariant3()

	// 4. Cascada de Funding cuando AvailableCash == 0 y posterior Liquidación topada al LockedMargin restante
	// Caja actual = $1015. Bloqueamos los $1015 enteros (AvailableCash = 0).
	if !l.LockMargin(5, domain.NewTimestamp(300_000), l.AvailableCash, 0, 0) {
		t.Fatal("Debía permitir bloquear el 100% de AvailableCash")
	}
	// Paga -$15 de Funding -> AvailableCash sigue en 0, LockedMargin baja de $1015 a $1000
	l.SettleFunding(domain.NewTimestamp(360_000), domain.NewAmount(-15.0))
	if l.AvailableCash != 0 || l.LockedMargin != domain.NewAmount(1000.0) {
		t.Fatalf("Cascada de Funding en Ledger falló: Avail=%s Locked=%s", l.AvailableCash, l.LockedMargin)
	}
	l.AssertInvariant3()

	// Liquidación con pérdida bruta de -$1500 sobre margen restante de $1000 -> la pérdida se topa en -$1000 y la cuenta queda en $0 exactos!
	l.SettleClose(6, domain.NewTimestamp(420_000), domain.NewQty(1.0), domain.NewQty(1.0), domain.NewAmount(-1500.0), 0, 0, true, 9)
	if l.AvailableCash != 0 || l.LockedMargin != 0 {
		t.Fatalf("Tras liquidación total la cuenta debía quedar en 0 exacto, obtenido Avail=%s Locked=%s", l.AvailableCash, l.LockedMargin)
	}
	l.AssertInvariant3()
}

func TestLedgerResetZeroAllocsAndInvariant3(t *testing.T) {
	l := NewLedger("BTCUSDT", domain.NewAmount(1000.0), 64)
	origCap := cap(l.Entries)

	if !l.LockMargin(1, domain.NewTimestamp(60_000), domain.NewAmount(200.0), domain.NewAmount(0.5), domain.NewAmount(0.6)) {
		t.Fatal("LockMargin falló")
	}
	l.SettleFunding(domain.NewTimestamp(120_000), domain.NewAmount(-2.0))
	l.SettleClose(2, domain.NewTimestamp(180_000), domain.NewQty(1.0), domain.NewQty(1.0), domain.NewAmount(50.0), domain.NewAmount(0.5), domain.NewAmount(0.6), false, 1)

	newCap := domain.NewAmount(2500.0)
	l.Reset("ETHUSDT", newCap)

	if l.Symbol != "ETHUSDT" || l.InitialCapital != newCap || l.AvailableCash != newCap {
		t.Fatalf("Ledger.Reset no reinició cabecera: sym=%s init=%s cash=%s", l.Symbol, l.InitialCapital, l.AvailableCash)
	}
	if l.LockedMargin != 0 || l.RealizedPnL != 0 || l.NetFundingCashflow != 0 || l.AccruedFeesNetUSDT != 0 || l.AccruedFeesGrossUSDT != 0 {
		t.Fatalf("Ledger.Reset dejó estado residual: locked=%s pnl=%s fund=%s feesNet=%s feesGross=%s",
			l.LockedMargin, l.RealizedPnL, l.NetFundingCashflow, l.AccruedFeesNetUSDT, l.AccruedFeesGrossUSDT)
	}
	if len(l.Entries) != 1 || l.Entries[0].EventType != EventDeposit || l.Entries[0].SequenceID != 1 || l.Entries[0].AmountDelta != newCap {
		t.Fatalf("Ledger.Reset debía dejar exactamente 1 EventDeposit inicial, obtenido len=%d entry0=%+v", len(l.Entries), l.Entries[0])
	}
	if cap(l.Entries) != origCap {
		t.Fatalf("Ledger.Reset debía reutilizar capacidad del slice Entries (%d), obtenido %d", origCap, cap(l.Entries))
	}
	l.AssertInvariant3()

	allocs := testing.AllocsPerRun(100, func() {
		l.Reset("ETHUSDT", newCap)
	})
	if allocs != 0 {
		t.Fatalf("Ledger.Reset debía ejecutar con 0 allocs/op, obtenido %.2f", allocs)
	}
}
