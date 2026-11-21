package ledger

import (
	"testing"
	"unsafe"

	"sr-aurum/pkg/domain"
)

func TestDrawdownTracker24BytesAndSampler(t *testing.T) {
	// 1. Verificar huella exacta de 24 bytes de DrawdownTracker
	if sz := unsafe.Sizeof(DrawdownTracker{}); sz != 24 {
		t.Fatalf("DrawdownTracker debe ocupar exactamente 24 bytes, obtenido %d", sz)
	}

	dd := NewDrawdownTracker(domain.NewAmount(1000.0))
	// Sube a $1200 y luego tiene mecha adversa a $900 (sin saltar SL): caída de $300 sobre $1200 = 25% (0.25)
	dd.UpdateMinute(false, domain.NewAmount(1000.0), domain.NewAmount(1200.0), domain.NewAmount(900.0))
	if dd.PeakEquity() != domain.NewAmount(1200.0) || dd.MaxDrawdown() != domain.NewAmount(300.0) || dd.MaxDrawdownPct() != domain.NewRate(0.25) {
		t.Fatalf("Drawdown incorrecto: Peak=%s MaxDD=%s Pct=%s", dd.PeakEquity(), dd.MaxDrawdown(), dd.MaxDrawdownPct())
	}

	// 2. REGLA DE TOPE POST-SL (Red Team):
	// En el minuto siguiente, la mecha cae hasta un equivalente de $500, PERO el Stop Loss sacó al trader con CashBalance = $1080!
	// Como exitedBySLOrLiq == true, el drawdown de ese minuto se mide con $1080 (caída de $120 sobre $1200 = 10%, NO $700!).
	dd.UpdateMinute(true, domain.NewAmount(1080.0), domain.NewAmount(1200.0), domain.NewAmount(500.0))
	if dd.MaxDrawdown() != domain.NewAmount(300.0) {
		t.Fatalf("ERROR POST-SL: Se imputó la mecha posterior al SL ($500) en vez de topar al CashBalance ($1080): MaxDD=%s", dd.MaxDrawdown())
	}

	// 3. Muestreador MTM (TF1h) con salto de mantenimiento de 3 horas (no debe rellenar horas fantasma)
	sampler := NewEquitySampler(domain.TF1h, 8)
	if sampler == nil {
		t.Fatal("NewEquitySampler retornó nil")
	}
	t0100 := domain.NewTimestamp(3600_000)
	if !sampler.Observe(t0100, domain.NewAmount(1010.0)) {
		t.Fatal("Primera observación en 01:00 debe registrarse")
	}
	// Minuto 01:30 (aún no son las 02:00) -> no registra
	if sampler.Observe(t0100.Add(30*domain.MinuteInMs), domain.NewAmount(1015.0)) {
		t.Fatal("En 01:30 no debe muestrear para intervalo 1h")
	}
	// Salto de mantenimiento hasta las 05:00 -> registra 1 sola muestra en 05:00 y fija próximo corte en 06:00
	t0500 := domain.NewTimestamp(5 * 3600_000)
	if !sampler.Observe(t0500, domain.NewAmount(1050.0)) || len(sampler.Samples) != 2 {
		t.Fatalf("Tras hueco debía haber exactamente 2 muestras reales, obtenido %d", len(sampler.Samples))
	}
	if sampler.Observe(t0500.Add(30*domain.MinuteInMs), domain.NewAmount(1055.0)) {
		t.Fatal("En 05:30 no debe muestrear (próximo corte debe ser 06:00)")
	}
}

func TestDrawdownTrackerResetAndEquitySamplerWithFees(t *testing.T) {
	if sz := unsafe.Sizeof(DrawdownTracker{}); sz != 24 {
		t.Fatalf("DrawdownTracker debe mantener exactamente 24 bytes, obtenido %d", sz)
	}
	if sz := unsafe.Sizeof(EquitySample{}); sz != 24 {
		t.Fatalf("EquitySample debe medir exactamente 24 bytes (100%% noscan), obtenido %d", sz)
	}

	dd := NewDrawdownTracker(domain.NewAmount(1000.0))
	dd.Update(domain.NewAmount(800.0))
	if dd.MaxDrawdown() != domain.NewAmount(200.0) {
		t.Fatalf("precondición DD falló: %s", dd.MaxDrawdown())
	}

	dd.Reset(domain.NewAmount(500.0))
	if dd.PeakEquity() != domain.NewAmount(500.0) || dd.MaxDrawdown() != 0 || dd.MaxDrawdownPct() != 0 {
		t.Fatalf("DrawdownTracker.Reset dejó estado residual: peak=%s dd=%s pct=%s", dd.PeakEquity(), dd.MaxDrawdown(), dd.MaxDrawdownPct())
	}
	if allocs := testing.AllocsPerRun(100, func() { dd.Reset(domain.NewAmount(500.0)) }); allocs != 0 {
		t.Fatalf("DrawdownTracker.Reset debía ser 0 allocs/op, obtenido %.2f", allocs)
	}

	sampler := NewEquitySampler(domain.TF1h, 16)
	origCap := cap(sampler.Samples)
	t0100 := domain.NewTimestamp(3600_000)

	if !sampler.ObserveWithFees(t0100, domain.NewAmount(1020.0), domain.NewAmount(3.5)) {
		t.Fatal("ObserveWithFees debía registrar la primera muestra")
	}
	if len(sampler.Samples) != 1 {
		t.Fatalf("se esperaba 1 muestra, obtenidas %d", len(sampler.Samples))
	}
	s0 := sampler.Samples[0]
	if s0.Equity != domain.NewAmount(1020.0) || s0.AccruedFeesNet != domain.NewAmount(3.5) {
		t.Fatalf("muestra inesperada: %+v", s0)
	}
	if s0.NetEquity() != domain.NewAmount(1016.5) {
		t.Fatalf("NetEquity() esperado 1016.5, obtenido %s", s0.NetEquity())
	}

	sampler.Reset(domain.TF4h)
	if len(sampler.Samples) != 0 || cap(sampler.Samples) != origCap {
		t.Fatalf("EquitySampler.Reset debía vaciar Samples preservando cap=%d, obtenido len=%d cap=%d", origCap, len(sampler.Samples), cap(sampler.Samples))
	}
	// Tras Reset a TF4h, una observación en t0100 debe aceptarse (nextSampleTs == 0) y bloquear t0200 (próximo bucket 04:00)
	if !sampler.ObserveWithFees(t0100, domain.NewAmount(1000.0), 0) {
		t.Fatal("primera muestra post-Reset debía registrarse")
	}
	if sampler.ObserveWithFees(t0100.Add(60*domain.MinuteInMs), domain.NewAmount(1005.0), 0) {
		t.Fatal("muestra dentro del mismo bucket de 4h no debía registrarse")
	}
	if allocs := testing.AllocsPerRun(100, func() { sampler.Reset(domain.TF1h) }); allocs != 0 {
		t.Fatalf("EquitySampler.Reset debía ser 0 allocs/op, obtenido %.2f", allocs)
	}
}
