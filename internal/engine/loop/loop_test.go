package loop

import (
	"reflect"
	"testing"
	"time"

	"sr-aurum/internal/engine/exits"
	"sr-aurum/internal/engine/rules"
	"sr-aurum/internal/engine/venue"
	"sr-aurum/pkg/domain"
	"sr-aurum/pkg/indicators"
)

func TestTradingLoopEndToEndCausalityAndInvariants(t *testing.T) {
	// Construir 5 minutos de velas de 1m:
	// Minuto 0 (00:00): señal de entrada al cierre -> DEBE abrir recién en el Open del Minuto 1 (00:01) a $100.00!
	// Minuto 1 (00:01): abre en $100.00, sube a $102.00
	// Minuto 2 (00:02): cae de golpe a $80.00 pero el Stop Loss de 10% sobre el capital en 1x está en $90.00 ->
	//                   sale por SL en ~$90.00 y el MaxDrawdown queda topado al CashBalance post-SL (~10%), jamás al $80.00 (-20%)!
	t0 := domain.NewTimestamp(1_600_000_000_000)
	candles1m := []domain.Candle{
		{Timestamp: t0, Open: domain.NewPrice(95), High: domain.NewPrice(99), Low: domain.NewPrice(94), Close: domain.NewPrice(98), Volume: domain.NewQty(10)},
		{Timestamp: t0.Add(1 * domain.MinuteInMs), Open: domain.NewPrice(100), High: domain.NewPrice(102), Low: domain.NewPrice(99), Close: domain.NewPrice(101), Volume: domain.NewQty(10)},
		{Timestamp: t0.Add(2 * domain.MinuteInMs), Open: domain.NewPrice(101), High: domain.NewPrice(101), Low: domain.NewPrice(80), Close: domain.NewPrice(82), Volume: domain.NewQty(10)},
	}

	indSignal := indicators.IndicatorResult{
		Values: []float64{1.0, 0.0, 0.0},
		Offset: 0,
	}
	entryRule := rules.GreaterThan(rules.NewSeriesOperand(indSignal, 0), rules.NewConstOperand(0.5))

	cfg := LoopConfig{
		Symbol:         "BTCUSDT",
		InitialCapital: domain.NewAmount(1000.0),
		Leverage:       1,
		SizingMode:     SizingPctAvailable,
		SizingRate:     domain.NewRate(1.0), // 100% de la caja
		Instrument: venue.InstrumentSpec{
			Venue:        domain.VenuePerp,
			TickSize:     domain.NewPrice(0.01),
			LotSize:      domain.NewQty(0.001),
			MakerFeeRate: domain.NewRate(0.0002),
			TakerFeeRate: domain.NewRate(0.0005),
			SlippageBps:  2,
		},
		SampleInterval: domain.TF1h,
		ActiveTFs:      []domain.Timeframe{domain.TF1m},
		EntrySide:      domain.SideLong,
		EntryRule:      entryRule,
		TrailCfg:       exits.TrailAndRatchetConfig{FixedStopCapitalPct: domain.NewRate(0.10)}, // 10% SL ($90)
	}

	tl := NewTradingLoop(cfg, [][]domain.Candle{candles1m}, nil)
	if tl == nil {
		t.Fatal("NewTradingLoop retornó nil")
	}

	// Procesar Minuto 0: la regla da true al cierre de 00:00, pero NO debe estar abierta todavía (sin Look-Ahead: se ejecuta en Open de 00:01)
	tl.OnMinuteCandle(candles1m[0])
	if tl.CurrentPos.IsOpen {
		t.Fatal("VIOLACIÓN INVARIANTE 1 (LOOK-AHEAD): La orden se ejecutó en la misma vela que dio la señal en vez del Open de t+1")
	}

	// Procesar Minuto 1: se abre en Open=$100 (+ slippage) y permanece abierta
	tl.OnMinuteCandle(candles1m[1])
	if !tl.CurrentPos.IsOpen {
		t.Fatal("La posición debía abrirse en el Open del Minuto 1")
	}
	tl.Ledger.AssertInvariant3()

	// Procesar Minuto 2: la mecha baja a $80, salta el Stop Loss en ~$90 y la posición queda cerrada
	tl.OnMinuteCandle(candles1m[2])
	if tl.CurrentPos.IsOpen {
		t.Fatal("La posición debía cerrarse por Stop Loss en el Minuto 2")
	}
	tl.Ledger.AssertInvariant3()

	// El MaxDrawdown jamás debe reflejar la caída hasta $80 (~$200 de pérdida), sino quedar topado a la pérdida real del SL (~$100)
	if tl.DDTracker.MaxDrawdown() > domain.NewAmount(125.0) {
		t.Fatalf("MaxDrawdown midió la mecha posterior al SL: obtenido %s (esperado <= $125)", tl.DDTracker.MaxDrawdown())
	}
}

func BenchmarkTradingLoop_OnMinuteCandle(b *testing.B) {
	t0 := domain.NewTimestamp(1_600_000_000_000)
	const n = 2000
	candles := make([]domain.Candle, n)
	vals := make([]float64, n)
	for i := range candles {
		p := 100.0 + float64(i%10)
		candles[i] = domain.Candle{
			Timestamp: t0.Add(int64(i) * domain.MinuteInMs),
			Open:      domain.NewPrice(p),
			High:      domain.NewPrice(p + 2),
			Low:       domain.NewPrice(p - 2),
			Close:     domain.NewPrice(p + 0.5),
			Volume:    domain.NewQty(10),
		}
		if i%50 == 0 {
			vals[i] = 1.0
		}
	}
	entryRule := rules.GreaterThan(
		rules.NewSeriesOperand(indicators.IndicatorResult{Values: vals, Offset: 0}, 0),
		rules.NewConstOperand(0.5),
	)
	exitRule := rules.LessThan(
		rules.NewSeriesOperand(indicators.IndicatorResult{Values: vals, Offset: 0}, 0),
		rules.NewConstOperand(-1.0),
	)
	cfg := LoopConfig{
		Symbol:         "BTCUSDT",
		InitialCapital: domain.NewAmount(10000.0),
		Leverage:       2,
		SizingMode:     SizingPctAvailable,
		SizingRate:     domain.NewRate(0.25),
		Instrument: venue.InstrumentSpec{
			Venue:        domain.VenuePerp,
			TickSize:     domain.NewPrice(0.01),
			LotSize:      domain.NewQty(0.001),
			MakerFeeRate: domain.NewRate(0.0002),
			TakerFeeRate: domain.NewRate(0.0005),
			SlippageBps:  2,
		},
		SampleInterval: domain.TF1h,
		ActiveTFs:      []domain.Timeframe{domain.TF1m},
		EntrySide:      domain.SideLong,
		EntryRule:      entryRule,
		ExitRule:       exitRule,
		TrailCfg:       exits.TrailAndRatchetConfig{FixedStopCapitalPct: domain.NewRate(0.05)},
	}

	b.ReportAllocs()
	for i := 0; i < b.N; i++ {
		b.StopTimer()
		tl := NewTradingLoop(cfg, [][]domain.Candle{candles}, nil)
		b.StartTimer()
		for j := 0; j < n; j++ {
			tl.OnMinuteCandle(candles[j])
		}
	}
}

func TestNewTradingLoop_InitialLedgerCapPriorityR2(t *testing.T) {
	t0 := domain.NewTimestamp(time.Date(2020, 1, 1, 0, 0, 0, 0, time.UTC).UnixMilli())
	// 20.000 minutos -> heurística minutes/4 sería 5.000, pero InitialLedgerCap=2048 debe tener prioridad estricta (R2).
	candles := make([]domain.Candle, 20_000)
	for i := range candles {
		candles[i] = domain.Candle{
			Timestamp: t0.Add(int64(i) * domain.MinuteInMs),
			Open:      domain.NewPrice(100),
			High:      domain.NewPrice(101),
			Low:       domain.NewPrice(99),
			Close:     domain.NewPrice(100),
			Volume:    domain.NewQty(1),
		}
	}
	cfg := LoopConfig{
		Symbol:           "BTCUSDT",
		InitialCapital:   domain.NewAmount(1000.0),
		Leverage:         1,
		SizingMode:       SizingPctAvailable,
		SizingRate:       domain.NewRate(1.0),
		SampleInterval:   domain.TF1h,
		ActiveTFs:        []domain.Timeframe{domain.TF1m},
		EntrySide:        domain.SideLong,
		InitialLedgerCap: 2048,
	}

	tl := NewTradingLoop(cfg, [][]domain.Candle{candles}, nil)
	if cap(tl.Ledger.Entries) != 2048 {
		t.Fatalf("InitialLedgerCap=2048 debía tener prioridad sobre minutes/4 (R2): cap=%d", cap(tl.Ledger.Entries))
	}
}

func TestTradingLoop_EvalStartMsWarmupFundingAndAnchorR1(t *testing.T) {
	// EvalStartMs = 2020-01-02T00:00:00Z.
	// Warmup: 5 minutos [23:55Z .. 23:59Z] (la vela 23:59Z cierra exactamente en EvalStartMs = 00:00:00Z).
	// Eval:   3 minutos [00:00Z, 00:01Z, 00:02Z].
	evalStart := domain.NewTimestamp(time.Date(2020, 1, 2, 0, 0, 0, 0, time.UTC).UnixMilli())
	loadStart := evalStart.Add(-5 * domain.MinuteInMs)

	candles := make([]domain.Candle, 8)
	signal := make([]float64, 8)
	for i := range candles {
		candles[i] = domain.Candle{
			Timestamp: loadStart.Add(int64(i) * domain.MinuteInMs),
			Open:      domain.NewPrice(100),
			High:      domain.NewPrice(101),
			Low:       domain.NewPrice(99),
			Close:     domain.NewPrice(100),
			Volume:    domain.NewQty(10),
		}
		// Señal activa durante warmup (índices 0..4) para validar que NO abre en warmup,
		// pero la señal al cerrar la última vela de warmup (23:59Z -> 00:00:00Z, índice 4) sí abre en 00:00:00Z Open.
		if i <= 4 {
			signal[i] = 1.0
		}
	}

	entryRule := rules.GreaterThan(
		rules.NewSeriesOperand(indicators.IndicatorResult{Values: signal, Offset: 0}, 0),
		rules.NewConstOperand(0.5),
	)

	// Evento de funding exactamente en EvalStartMs (00:00:00Z): debe consumirse en la última vela de warmup (23:59Z)
	// sin cobrarse sobre la posición que recién abre en 00:00:00Z Open (Acuerdo R1).
	funding := []domain.FundingEvent{
		{FundingTimeMs: evalStart, Rate: domain.NewRate(0.01)},
	}

	initCap := domain.NewAmount(1000.0)
	cfg := LoopConfig{
		Symbol:           "BTCUSDT",
		InitialCapital:   initCap,
		Leverage:         1,
		SizingMode:       SizingPctAvailable,
		SizingRate:       domain.NewRate(1.0),
		SampleInterval:   domain.TF1h,
		ActiveTFs:        []domain.Timeframe{domain.TF1m},
		EntrySide:        domain.SideLong,
		EntryRule:        entryRule,
		InitialLedgerCap: 256,
		EvalStartMs:      evalStart,
		Instrument: venue.InstrumentSpec{
			Venue:        domain.VenuePerp,
			TickSize:     domain.NewPrice(0.01),
			LotSize:      domain.NewQty(0.001),
			MakerFeeRate: domain.NewRate(0.0002),
			TakerFeeRate: domain.NewRate(0.0005),
			SlippageBps:  0,
		},
		TrailCfg: exits.TrailAndRatchetConfig{FixedStopCapitalPct: domain.NewRate(0.10)},
	}

	tl := NewTradingLoop(cfg, [][]domain.Candle{candles}, funding)
	// Correr solo las 5 velas de warmup (indices 0..4)
	for i := 0; i < 5; i++ {
		tl.OnMinuteCandle(candles[i])
		if tl.CurrentPos.IsOpen {
			t.Fatalf("warmup (minuto %d) no debía abrir ninguna posición antes de EvalStartMs", i)
		}
	}
	if len(tl.Sampler.Samples) != 1 {
		t.Fatalf("al cerrar la última vela de warmup (23:59Z->00:00Z) debía anclarse Samples[0] en EvalStartMs (R1), len=%d", len(tl.Sampler.Samples))
	}
	if tl.Sampler.Samples[0].Timestamp != evalStart || tl.Sampler.Samples[0].Equity != initCap || tl.Sampler.Samples[0].AccruedFeesNet != 0 {
		t.Fatalf("ancla Samples[0] incorrecta (R1): %+v", tl.Sampler.Samples[0])
	}

	// Correr las 3 velas de evaluación (00:00Z, 00:01Z, 00:02Z)
	for i := 5; i < len(candles); i++ {
		tl.OnMinuteCandle(candles[i])
	}
	if !tl.CurrentPos.IsOpen {
		t.Fatal("la señal al cierre de 23:59Z debía abrir posición en 00:00:00Z Open")
	}
	if tl.Ledger.NetFundingCashflow != 0 {
		t.Fatalf("VIOLACIÓN R1: el funding de 00:00:00Z fue cobrado a la posición recién abierta en 00:00:00Z Open (NetFunding=%s)", tl.Ledger.NetFundingCashflow)
	}
	tl.Ledger.AssertInvariant3()
}

func TestTradingLoop_ResetAfterOpenAtEndZeroAllocsAndNetDD(t *testing.T) {
	t0 := domain.NewTimestamp(time.Date(2020, 6, 1, 0, 0, 0, 0, time.UTC).UnixMilli())
	candles := make([]domain.Candle, 10)
	entrySig := make([]float64, 10)
	exitSig := make([]float64, 10)
	for i := range candles {
		candles[i] = domain.Candle{
			Timestamp: t0.Add(int64(i) * domain.MinuteInMs),
			Open:      domain.NewPrice(100),
			High:      domain.NewPrice(100),
			Low:       domain.NewPrice(100),
			Close:     domain.NewPrice(100),
			Volume:    domain.NewQty(10),
		}
	}
	// Señal de entrada en minuto 0 (abre en minuto 1) y queda ABIERTA al cierre (OpenAtEnd == true).
	entrySig[0] = 1.0

	// Configuración con fee taker alta (1%) y precio constante $100: el equity bruto queda en $1000,
	// pero el equity NETO de comisiones cae exactamente en AccruedFeesNetUSDT -> DDTracker debe reflejarlo (Acuerdo C6).
	cfg := LoopConfig{
		Symbol:           "BTCUSDT",
		InitialCapital:   domain.NewAmount(1000.0),
		Leverage:         1,
		SizingMode:       SizingPctAvailable,
		SizingRate:       domain.NewRate(1.0),
		SampleInterval:   domain.TF1m,
		ActiveTFs:        []domain.Timeframe{domain.TF1m},
		EntrySide:        domain.SideLong,
		InitialLedgerCap: 256,
		EntryRule: rules.GreaterThan(
			rules.NewSeriesOperand(indicators.IndicatorResult{Values: entrySig, Offset: 0}, 0),
			rules.NewConstOperand(0.5),
		),
		ExitRule: rules.GreaterThan(
			rules.NewSeriesOperand(indicators.IndicatorResult{Values: exitSig, Offset: 0}, 0),
			rules.NewConstOperand(0.5),
		),
		Instrument: venue.InstrumentSpec{
			Venue:        domain.VenuePerp,
			TickSize:     domain.NewPrice(0.01),
			LotSize:      domain.NewQty(0.001),
			MakerFeeRate: domain.NewRate(0.01),
			TakerFeeRate: domain.NewRate(0.01),
			SlippageBps:  0,
		},
		TrailCfg: exits.TrailAndRatchetConfig{FixedStopCapitalPct: domain.NewRate(0.20)},
	}

	tl := NewTradingLoop(cfg, [][]domain.Candle{candles}, nil)
	tl.Run(candles)
	if !tl.CurrentPos.IsOpen {
		t.Fatal("precondición: la corrida 1 debía terminar con posición abierta (OpenAtEnd == true)")
	}
	// Validar Acuerdo C6: DDTracker y EquitySampler deben descontar AccruedFeesNetUSDT (~$10)
	if tl.Ledger.AccruedFeesNetUSDT <= 0 {
		t.Fatal("precondición: debían devengarse comisiones > 0")
	}
	if tl.DDTracker.MaxDrawdown() != tl.Ledger.AccruedFeesNetUSDT {
		t.Fatalf("Acuerdo C6: DDTracker debía descontar comisiones netas (%s), obtenido MaxDD=%s",
			tl.Ledger.AccruedFeesNetUSDT, tl.DDTracker.MaxDrawdown())
	}
	lastSample := tl.Sampler.Samples[len(tl.Sampler.Samples)-1]
	if lastSample.AccruedFeesNet != tl.Ledger.AccruedFeesNetUSDT {
		t.Fatalf("EquitySampler debía registrar AccruedFeesNet=%s, obtenido %s",
			tl.Ledger.AccruedFeesNetUSDT, lastSample.AccruedFeesNet)
	}

	// Corrida 2 tras Reset debe coincidir bit a bit con un NewTradingLoop limpio (Acuerdo C2).
	tl.Reset(cfg, [][]domain.Candle{candles}, nil)
	tl.Run(candles)

	fresh := NewTradingLoop(cfg, [][]domain.Candle{candles}, nil)
	fresh.Run(candles)

	if tl.Ledger.AvailableCash != fresh.Ledger.AvailableCash ||
		tl.Ledger.LockedMargin != fresh.Ledger.LockedMargin ||
		tl.Ledger.AccruedFeesNetUSDT != fresh.Ledger.AccruedFeesNetUSDT ||
		tl.DDTracker != fresh.DDTracker ||
		tl.CurrentPos != fresh.CurrentPos ||
		!reflect.DeepEqual(tl.Ledger.Entries, fresh.Ledger.Entries) ||
		!reflect.DeepEqual(tl.Sampler.Samples, fresh.Sampler.Samples) {
		t.Fatalf("TradingLoop.Reset divergió respecto a NewTradingLoop limpio")
	}

	// Verificar 0 allocs/op en Reset + Run
	tfSlice := [][]domain.Candle{candles}
	allocs := testing.AllocsPerRun(50, func() {
		tl.Reset(cfg, tfSlice, nil)
		tl.Run(candles)
	})
	if allocs != 0 {
		t.Fatalf("TradingLoop.Reset + Run debía ejecutar con 0 allocs/op, obtenido %.2f", allocs)
	}
}
