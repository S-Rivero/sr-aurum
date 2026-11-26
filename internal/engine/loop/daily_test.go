package loop

import (
	"math"
	"testing"
	"time"

	"sr-aurum/internal/engine/exits"
	"sr-aurum/internal/engine/rules"
	"sr-aurum/internal/engine/venue"
	"sr-aurum/pkg/domain"
	"sr-aurum/pkg/indicators"
)

// buildWeekdayDailySeries genera velas diarias lunes-viernes (omitiendo sábados y domingos) con una onda de tendencia + pullback.
func buildWeekdayDailySeries(start time.Time, tradingDays int) []domain.Candle {
	candles := make([]domain.Candle, 0, tradingDays)
	cur := start.UTC()
	price := 100.0
	for len(candles) < tradingDays {
		if cur.Weekday() == time.Saturday || cur.Weekday() == time.Sunday {
			cur = cur.AddDate(0, 0, 1)
			continue
		}
		i := len(candles)
		// Tendencia alcista con pullbacks periódicos para disparar entradas, Chandelier y SL ATR.
		drift := 0.45
		if i%25 >= 16 && i%25 <= 21 {
			drift = -1.65
		}
		openP := price
		closeP := math.Max(20.0, price+drift+0.8*math.Sin(float64(i)/3.0))
		highP := math.Max(openP, closeP) + 1.8
		lowP := math.Max(10.0, math.Min(openP, closeP)-1.6)
		price = closeP

		candles = append(candles, domain.Candle{
			Timestamp: domain.NewTimestamp(time.Date(cur.Year(), cur.Month(), cur.Day(), 0, 0, 0, 0, time.UTC).UnixMilli()),
			Open:      domain.NewPrice(openP),
			High:      domain.NewPrice(highP),
			Low:       domain.NewPrice(lowP),
			Close:     domain.NewPrice(closeP),
			Volume:    domain.NewQty(1_000_000),
		})
		cur = cur.AddDate(0, 0, 1)
	}
	return candles
}

func runDailyBacktestForSlice(candles []domain.Candle, evalStartMs domain.Timestamp) *TradingLoop {
	n := len(candles)
	hi := make([]float64, n)
	lo := make([]float64, n)
	cl := make([]float64, n)
	for i, c := range candles {
		hi[i] = c.High.ToFloat()
		lo[i] = c.Low.ToFloat()
		cl[i] = c.Close.ToFloat()
	}

	smaFast := indicators.SMAInto(make([]float64, n), cl, 5)
	smaSlow := indicators.SMAInto(make([]float64, n), cl, 12)
	atr := indicators.ATRInto(make([]float64, n), hi, lo, cl, 10)

	entryRule := rules.GreaterThan(
		rules.NewSeriesOperand(smaFast, 0),
		rules.NewSeriesOperand(smaSlow, 0),
	)
	exitRule := rules.LessThan(
		rules.NewSeriesOperand(smaFast, 0),
		rules.NewSeriesOperand(smaSlow, 0),
	)

	cfg := LoopConfig{
		Symbol:         "SPY",
		InitialCapital: domain.NewAmount(10000.0),
		Leverage:       1,
		SizingMode:     SizingPctAvailable,
		SizingRate:     domain.NewRate(0.95),
		Instrument: venue.InstrumentSpec{
			Venue:           domain.VenueSpot,
			TickSize:        domain.NewPrice(0.01),
			LotSize:         domain.NewQty(0.01),
			MakerFeeRate:    domain.NewRate(0.0005),
			TakerFeeRate:    domain.NewRate(0.0005),
			SlippageBps:     5,
			FeePayFactorBps: 10_000,
		},
		PessimisticMode: true,
		SampleInterval:  domain.TF1d,
		ActiveTFs:       []domain.Timeframe{domain.TF1d},
		EntrySide:       domain.SideLong,
		EntryRule:       entryRule,
		ExitRule:        exitRule,
		TrailCfg: exits.TrailAndRatchetConfig{
			StopATRMult:       domain.NewRate(2.0),
			ChandelierATRMult: domain.NewRate(2.5),
		},
		ATRValues:   atr.Values,
		ATRTFSlot:   0,
		EvalStartMs: evalStartMs,
	}

	tl := NewTradingLoop(cfg, [][]domain.Candle{candles}, nil)
	tl.RunDaily(candles)
	return tl
}

func TestTradingLoop_DailyNative_TruncationInvarianceNoLookahead(t *testing.T) {
	start := time.Date(2023, 1, 2, 0, 0, 0, 0, time.UTC) // Lunes
	fullCandles := buildWeekdayDailySeries(start, 95)
	// EvalStartMs cae en un lunes después de 20 días hábiles de warmup (viernes previo cierra < EvalStartMs).
	evalStartMs := fullCandles[20].Timestamp

	full := runDailyBacktestForSlice(fullCandles, evalStartMs)
	full.Ledger.AssertInvariant3()

	if len(full.Ledger.Entries) < 4 {
		t.Fatalf("la serie diaria debía generar múltiples entradas/salidas, obtenidas %d entries", len(full.Ledger.Entries))
	}

	// Verificar Invariante 1 (0% lookahead) truncando en múltiples horizontes T con huecos de fin de semana.
	cutPoints := []int{30, 45, 60, 75, 90}
	for _, cut := range cutPoints {
		trunc := runDailyBacktestForSlice(fullCandles[:cut], evalStartMs)
		trunc.Ledger.AssertInvariant3()

		cutEndTs := fullCandles[cut-1].Timestamp.Add(domain.TF1d.DurationMs())

		// Contar entries de full con Timestamp <= cutEndTs: deben coincidir bit a bit con trunc.Ledger.Entries.
		fullPrefixCount := 0
		for _, e := range full.Ledger.Entries {
			if e.Timestamp <= cutEndTs {
				fullPrefixCount++
			}
		}
		if len(trunc.Ledger.Entries) != fullPrefixCount {
			t.Fatalf("cut=%d: divergencia en cantidad de asientos Ledger (lookahead!): trunc=%d vs fullPrefix=%d",
				cut, len(trunc.Ledger.Entries), fullPrefixCount)
		}
		for i := 0; i < fullPrefixCount; i++ {
			if trunc.Ledger.Entries[i] != full.Ledger.Entries[i] {
				t.Fatalf("cut=%d entry[%d]: divergencia bit a bit:\ntrunc=%+v\nfull =%+v",
					cut, i, trunc.Ledger.Entries[i], full.Ledger.Entries[i])
			}
		}

		// Verificar igualdad exacta de EquitySampler hasta cutEndTs.
		fullSamplesCount := 0
		for _, s := range full.Sampler.Samples {
			if s.Timestamp <= cutEndTs {
				fullSamplesCount++
			}
		}
		if len(trunc.Sampler.Samples) != fullSamplesCount {
			t.Fatalf("cut=%d: divergencia en muestras EquitySampler: trunc=%d vs fullPrefix=%d",
				cut, len(trunc.Sampler.Samples), fullSamplesCount)
		}
		for i := 0; i < fullSamplesCount; i++ {
			if trunc.Sampler.Samples[i] != full.Sampler.Samples[i] {
				t.Fatalf("cut=%d sample[%d]: divergencia bit a bit:\ntrunc=%+v\nfull =%+v",
					cut, i, trunc.Sampler.Samples[i], full.Sampler.Samples[i])
			}
		}
	}
}
