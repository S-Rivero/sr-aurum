package loop

import (
	"testing"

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
