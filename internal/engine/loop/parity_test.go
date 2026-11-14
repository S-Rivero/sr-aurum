package loop

import (
	"encoding/json"
	"math"
	"os"
	"path/filepath"
	"testing"

	"sr-aurum/internal/engine/exits"
	"sr-aurum/internal/engine/ledger"
	"sr-aurum/internal/engine/rules"
	"sr-aurum/internal/engine/treasury"
	"sr-aurum/internal/engine/venue"
	"sr-aurum/internal/storage"
	"sr-aurum/pkg/domain"
	"sr-aurum/pkg/indicators"
)

type pythonTradeGolden struct {
	Side        string  `json:"side"`
	Reason      string  `json:"reason"`
	EntryTimeMs int64   `json:"entry_time_ms"`
	ExitTimeMs  int64   `json:"exit_time_ms"`
	EntryPrice  float64 `json:"entry_price"`
	ExitPrice   float64 `json:"exit_price"`
	GrossPct    float64 `json:"gross_pct"`
	FundingPct  float64 `json:"funding_pct"`
}

type pythonRunGolden struct {
	FinalEquity float64             `json:"final_equity"`
	Trades      []pythonTradeGolden `json:"trades"`
}

type oracleLedgerEntry struct {
	TimestampMs int64 `json:"ts"`
	EventType   uint8 `json:"type"`
	ReasonCode  uint8 `json:"reason"`
	AmountDelta int64 `json:"delta"`
	Balance     int64 `json:"bal"`
	Locked      int64 `json:"lock"`
	Fee         int64 `json:"fee"`
}

type oracleBNBResult struct {
	RefillCount        int   `json:"refill_count"`
	TotalRefillsUSDT   int64 `json:"total_refills_usdt_raw"`
	TotalRefillsBNB    int64 `json:"total_refills_bnb_raw"`
	TotalFeesPaidBNB   int64 `json:"total_fees_paid_bnb_raw"`
	FinalBalanceBNBRaw int64 `json:"final_balance_bnb_raw"`
}

type capaBOracle struct {
	AvailableCashRaw int64               `json:"available_cash_raw"`
	LockedMarginRaw  int64               `json:"locked_margin_raw"`
	RealizedPnLRaw   int64               `json:"realized_pnl_raw"`
	NetFundingRaw    int64               `json:"net_funding_raw"`
	FeesNetRaw       int64               `json:"fees_net_raw"`
	FeesGrossRaw     int64               `json:"fees_gross_raw"`
	NetPnLRaw        int64               `json:"net_pnl_raw"`
	PeakEquityRaw    int64               `json:"peak_equity_raw"`
	MaxDDRaw         int64               `json:"max_dd_raw"`
	Entries          []oracleLedgerEntry `json:"entries"`
	BNB              oracleBNBResult     `json:"bnb"`
}

type block2GoldenFile struct {
	Symbol        string          `json:"symbol"`
	Venue         string          `json:"venue"`
	StartMs       int64           `json:"start_ms"`
	EndMs         int64           `json:"end_ms"`
	Candles1m     [][]int64       `json:"candles_1m"`
	Resampled15m  [][]int64       `json:"resampled_15m"`
	Resampled1h   [][]int64       `json:"resampled_1h"`
	Funding       [][]int64       `json:"funding"`
	PythonCapaA1h pythonRunGolden `json:"python_capa_a_1h"`
	PythonCapaA1m pythonRunGolden `json:"python_capa_a_1m"`
	CapaBOracle   capaBOracle     `json:"capa_b_oracle"`
}

func loadBlock2Golden(t *testing.T) block2GoldenFile {
	t.Helper()
	path := filepath.Join("testdata", "backtest_parity_golden.json")
	raw, err := os.ReadFile(path)
	if err != nil {
		t.Fatalf("no se pudo leer %s: %v", path, err)
	}
	var gf block2GoldenFile
	if err := json.Unmarshal(raw, &gf); err != nil {
		t.Fatalf("json invalido en %s: %v", path, err)
	}
	return gf
}

func decodeCandles(rows [][]int64) []domain.Candle {
	out := make([]domain.Candle, len(rows))
	for i, r := range rows {
		out[i] = domain.Candle{
			Timestamp: domain.Timestamp(r[0]),
			Open:      domain.Price(r[1]),
			High:      domain.Price(r[2]),
			Low:       domain.Price(r[3]),
			Close:     domain.Price(r[4]),
			Volume:    domain.Qty(r[5]),
		}
	}
	return out
}

func decodeFunding(rows [][]int64) []domain.FundingEvent {
	out := make([]domain.FundingEvent, len(rows))
	for i, r := range rows {
		out[i] = domain.FundingEvent{
			Venue:         domain.VenuePerp,
			Symbol:        "BTCUSDT",
			FundingTimeMs: domain.Timestamp(r[0]),
			Rate:          domain.RateFromRaw(r[1]),
			MarkPrice:     domain.PriceFromRaw(r[2]),
			HasMarkPrice:  r[3] == 1,
		}
	}
	return out
}

// TestBlock2ResampleParityWithPython verifica que storage.ResampleWithCounts produce OHLCV y n_base
// idénticos al satoshi respecto a sr_aurum.data.resample (Python legacy) en 15m y 1h sobre 14 días reales de BTCUSDT.
func TestBlock2ResampleParityWithPython(t *testing.T) {
	gf := loadBlock2Golden(t)
	c1m := decodeCandles(gf.Candles1m)

	cases := []struct {
		name string
		tf   domain.Timeframe
		want [][]int64
	}{
		{"TF15m", domain.TF15m, gf.Resampled15m},
		{"TF1h", domain.TF1h, gf.Resampled1h},
	}

	for _, tc := range cases {
		t.Run(tc.name, func(t *testing.T) {
			got, counts, err := storage.ResampleWithCounts(c1m, tc.tf)
			if err != nil {
				t.Fatalf("ResampleWithCounts(%s) error: %v", tc.tf, err)
			}
			if len(got) != len(tc.want) {
				t.Fatalf("%s len=%d want=%d", tc.tf, len(got), len(tc.want))
			}
			for i, w := range tc.want {
				g := got[i]
				if int64(g.Timestamp) != w[0] || g.Open.Raw() != w[1] || g.High.Raw() != w[2] ||
					g.Low.Raw() != w[3] || g.Close.Raw() != w[4] || g.Volume.Raw() != w[5] || int64(counts[i]) != w[6] {
					t.Fatalf("%s[%d] mismatch: got=[%d %d %d %d %d %d cnt=%d] want=%v",
						tc.tf, i, g.Timestamp, g.Open.Raw(), g.High.Raw(), g.Low.Raw(), g.Close.Raw(), g.Volume.Raw(), counts[i], w)
				}
			}
		})
	}
}

// TestBlock2CapaAParityWithPython contrasta TradingLoop en el subconjunto común (1x, sin fees/slippage, EMA 9/21 1h,
// SL 3%, TP 6%) frente a z_legacy_python/backtest/simple.py sobre 20.160 velas reales de 1m de data/market.db.
func TestBlock2CapaAParityWithPython(t *testing.T) {
	gf := loadBlock2Golden(t)
	c1m := decodeCandles(gf.Candles1m)
	c1h, _, err := storage.ResampleWithCounts(c1m, domain.TF1h)
	if err != nil {
		t.Fatalf("resample 1h error: %v", err)
	}

	fs := indicators.NewFeatureStore()
	fs.SetCandles(domain.TF1h, c1h)
	fs.ComputeBatch([]indicators.FeatureSpec{
		{Name: "ema9_1h", Timeframe: domain.TF1h, Kind: indicators.KindEMA, Period: 9},
		{Name: "ema21_1h", Timeframe: domain.TF1h, Kind: indicators.KindEMA, Period: 21},
	})
	ema9, _ := fs.Get("ema9_1h")
	ema21, _ := fs.Get("ema21_1h")

	entryRule := rules.CrossAbove(rules.NewSeriesOperand(ema9, 0), rules.NewSeriesOperand(ema21, 0))
	exitRule := rules.CrossBelow(rules.NewSeriesOperand(ema9, 0), rules.NewSeriesOperand(ema21, 0))

	cfg := LoopConfig{
		Symbol:         "BTCUSDT",
		InitialCapital: domain.NewAmount(10000.0),
		Leverage:       1,
		SizingMode:     SizingPctAvailable,
		SizingRate:     domain.NewRate(1.0),
		Instrument: venue.InstrumentSpec{
			Venue:           domain.VenuePerp,
			TickSize:        domain.PriceFromRaw(1),
			LotSize:         domain.QtyFromRaw(1),
			MakerFeeRate:    0,
			TakerFeeRate:    0,
			SlippageBps:     0,
			FeePayFactorBps: 10_000,
		},
		ActiveTFs: []domain.Timeframe{domain.TF1h},
		EntrySide: domain.SideLong,
		EntryRule: entryRule,
		ExitRule:  exitRule,
		TrailCfg:  exits.TrailAndRatchetConfig{FixedStopCapitalPct: domain.NewRate(0.03)},
		TPStages:  []exits.TPStage{{TargetCapitalROI: domain.NewRate(0.06), Reaction: exits.ReactionClose100Pct, ClosePct: domain.NewRate(1.0)}},
	}

	tl := NewTradingLoop(cfg, [][]domain.Candle{c1h}, nil)
	tl.Run(c1m)
	tl.Ledger.AssertInvariant3()

	type roundTrip struct {
		entryTs  int64
		exitTs   int64
		reason   uint8
		netDelta domain.Amount
	}
	var trips []roundTrip
	var curEntry int64
	hasOpen := false
	for _, e := range tl.Ledger.Entries {
		if e.EventType != ledger.EventOrderFilled {
			continue
		}
		if e.ReasonCode == 0 && e.AmountDelta < 0 {
			curEntry = int64(e.Timestamp)
			hasOpen = true
		} else if hasOpen {
			trips = append(trips, roundTrip{
				entryTs:  curEntry,
				exitTs:   int64(e.Timestamp),
				reason:   e.ReasonCode,
				netDelta: e.AmountDelta,
			})
			hasOpen = false
		}
	}

	wantTrades := gf.PythonCapaA1h.Trades
	if len(trips) != len(wantTrades) {
		t.Fatalf("cantidad de trades=%d want=%d", len(trips), len(wantTrades))
	}

	hourMs := domain.TF1h.DurationMs()
	for i, tr := range trips {
		py := wantTrades[i]
		if tr.entryTs != py.EntryTimeMs {
			t.Fatalf("T%d entryTs Go=%d != Py1h=%d", i, tr.entryTs, py.EntryTimeMs)
		}
		switch py.Reason {
		case "signal":
			if tr.reason != uint8(venue.ExitReasonSignal) {
				t.Fatalf("T%d reason Go=%d want=ExitReasonSignal", i, tr.reason)
			}
			if tr.exitTs != py.ExitTimeMs {
				t.Fatalf("T%d signal exitTs Go=%d != Py1h=%d", i, tr.exitTs, py.ExitTimeMs)
			}
		case "tp":
			if tr.reason != uint8(venue.ExitReasonTakeProfit) {
				t.Fatalf("T%d reason Go=%d want=ExitReasonTakeProfit", i, tr.reason)
			}
			// El motor Go llena TP intra-vela al minuto exacto dentro de la misma hora que Python base_tf=1h.
			if tr.exitTs < py.ExitTimeMs || tr.exitTs >= py.ExitTimeMs+hourMs {
				t.Fatalf("T%d tp exitTs Go=%d fuera de la barra 1h [%d, %d)", i, tr.exitTs, py.ExitTimeMs, py.ExitTimeMs+hourMs)
			}
		default:
			t.Fatalf("T%d reason Python inesperado: %s", i, py.Reason)
		}
	}

	finalEq := tl.Ledger.AvailableCash.Add(tl.Ledger.LockedMargin)
	eqRatio := finalEq.ToFloat() / cfg.InitialCapital.ToFloat()
	if diff := math.Abs(eqRatio - gf.PythonCapaA1h.FinalEquity); diff > 1e-8 {
		t.Fatalf("finalEquity ratio Go=%.10f vs Py1h=%.10f diff=%.3e > 1e-8", eqRatio, gf.PythonCapaA1h.FinalEquity, diff)
	}
	if tl.Ledger.LockedMargin != 0 || tl.CurrentPos.IsOpen {
		t.Fatalf("posición residual abierta al cierre: locked=%s open=%v", tl.Ledger.LockedMargin, tl.CurrentPos.IsOpen)
	}
}

// TestBlock2CapaBExactSatoshiParity certifica todas las capacidades completas de Fase 2
// (multi-TF 15m/1h, apalancamiento 5x, tick/lot, slippage, descuento BNB, TP escalonado + MoveToBE,
// Ratchet + Trailing, 42 eventos reales de funding y ConciliateBNB) al satoshi exacto (0 int64 diff)
// frente al oráculo independiente en punto fijo 1e-8.
func TestBlock2CapaBExactSatoshiParity(t *testing.T) {
	gf := loadBlock2Golden(t)
	c1m := decodeCandles(gf.Candles1m)
	c15m, _, err := storage.ResampleWithCounts(c1m, domain.TF15m)
	if err != nil {
		t.Fatalf("resample 15m error: %v", err)
	}
	c1h, _, err := storage.ResampleWithCounts(c1m, domain.TF1h)
	if err != nil {
		t.Fatalf("resample 1h error: %v", err)
	}
	fund := decodeFunding(gf.Funding)

	fs := indicators.NewFeatureStore()
	fs.SetCandles(domain.TF15m, c15m)
	fs.SetCandles(domain.TF1h, c1h)
	fs.ComputeBatch([]indicators.FeatureSpec{
		{Name: "rsi14_15m", Timeframe: domain.TF15m, Kind: indicators.KindRSI, Period: 14},
		{Name: "ema9_1h", Timeframe: domain.TF1h, Kind: indicators.KindEMA, Period: 9},
		{Name: "ema21_1h", Timeframe: domain.TF1h, Kind: indicators.KindEMA, Period: 21},
	})
	rsi15m, _ := fs.Get("rsi14_15m")
	ema9, _ := fs.Get("ema9_1h")
	ema21, _ := fs.Get("ema21_1h")

	entryRule := rules.And(
		rules.CrossAbove(rules.NewSeriesOperand(ema9, 1), rules.NewSeriesOperand(ema21, 1)),
		rules.LessThan(rules.NewSeriesOperand(rsi15m, 0), rules.NewConstOperand(68.0)),
	)
	exitRule := rules.CrossBelow(rules.NewSeriesOperand(ema9, 1), rules.NewSeriesOperand(ema21, 1))

	cfg := LoopConfig{
		Symbol:         "BTCUSDT",
		InitialCapital: domain.NewAmount(10000.0),
		Leverage:       5,
		SizingMode:     SizingPctAvailable,
		SizingRate:     domain.NewRate(0.40),
		Instrument: venue.InstrumentSpec{
			Venue:           domain.VenuePerp,
			TickSize:        domain.NewPrice(0.10),
			LotSize:         domain.NewQty(0.001),
			MakerFeeRate:    domain.NewRate(0.0002),
			TakerFeeRate:    domain.NewRate(0.0005),
			SlippageBps:     2,
			FeePayFactorBps: 9000,
		},
		SampleInterval: domain.TF1h,
		ActiveTFs:      []domain.Timeframe{domain.TF15m, domain.TF1h},
		EntrySide:      domain.SideLong,
		EntryRule:      entryRule,
		ExitRule:       exitRule,
		TrailCfg: exits.TrailAndRatchetConfig{
			FixedStopCapitalPct:   domain.NewRate(0.12),
			TrailingActivationROI: domain.NewRate(0.25),
			TrailingDistanceROI:   domain.NewRate(0.08),
			RatchetSteps: []exits.RatchetStep{
				{TriggerCapitalROI: domain.NewRate(0.10), LockCapitalROI: domain.NewRate(0.02)},
			},
		},
		TPStages: []exits.TPStage{
			{TargetCapitalROI: domain.NewRate(0.15), Reaction: exits.ReactionClosePartialPct, ClosePct: domain.NewRate(0.50), MoveToBreakeven: true},
			{TargetCapitalROI: domain.NewRate(0.35), Reaction: exits.ReactionClose100Pct, ClosePct: domain.NewRate(1.0)},
		},
	}

	tl := NewTradingLoop(cfg, [][]domain.Candle{c15m, c1h}, fund)
	tl.Run(c1m)
	tl.Ledger.AssertInvariant3()

	or := gf.CapaBOracle
	if tl.Ledger.AvailableCash.Raw() != or.AvailableCashRaw {
		t.Fatalf("AvailableCash=%d want=%d", tl.Ledger.AvailableCash.Raw(), or.AvailableCashRaw)
	}
	if tl.Ledger.LockedMargin.Raw() != or.LockedMarginRaw {
		t.Fatalf("LockedMargin=%d want=%d", tl.Ledger.LockedMargin.Raw(), or.LockedMarginRaw)
	}
	if tl.Ledger.RealizedPnL.Raw() != or.RealizedPnLRaw {
		t.Fatalf("RealizedPnL=%d want=%d", tl.Ledger.RealizedPnL.Raw(), or.RealizedPnLRaw)
	}
	if tl.Ledger.NetFundingCashflow.Raw() != or.NetFundingRaw {
		t.Fatalf("NetFunding=%d want=%d", tl.Ledger.NetFundingCashflow.Raw(), or.NetFundingRaw)
	}
	if tl.Ledger.AccruedFeesNetUSDT.Raw() != or.FeesNetRaw {
		t.Fatalf("AccruedFeesNet=%d want=%d", tl.Ledger.AccruedFeesNetUSDT.Raw(), or.FeesNetRaw)
	}
	if tl.Ledger.AccruedFeesGrossUSDT.Raw() != or.FeesGrossRaw {
		t.Fatalf("AccruedFeesGross=%d want=%d", tl.Ledger.AccruedFeesGrossUSDT.Raw(), or.FeesGrossRaw)
	}
	if tl.Ledger.NetPnL().Raw() != or.NetPnLRaw {
		t.Fatalf("NetPnL=%d want=%d", tl.Ledger.NetPnL().Raw(), or.NetPnLRaw)
	}
	if tl.DDTracker.PeakEquity().Raw() != or.PeakEquityRaw {
		t.Fatalf("PeakEquity=%d want=%d", tl.DDTracker.PeakEquity().Raw(), or.PeakEquityRaw)
	}
	if tl.DDTracker.MaxDrawdown().Raw() != or.MaxDDRaw {
		t.Fatalf("MaxDrawdown=%d want=%d", tl.DDTracker.MaxDrawdown().Raw(), or.MaxDDRaw)
	}

	// Comparación asiento por asiento (saltando el depósito inicial seq=1) al satoshi exacto
	gotEntries := tl.Ledger.Entries[1:]
	if len(gotEntries) != len(or.Entries) {
		t.Fatalf("Ledger entries post-deposit=%d want=%d", len(gotEntries), len(or.Entries))
	}
	var feeRecords []treasury.FeeRecord
	for i, e := range gotEntries {
		w := or.Entries[i]
		if int64(e.Timestamp) != w.TimestampMs || uint8(e.EventType) != w.EventType || e.ReasonCode != w.ReasonCode ||
			e.AmountDelta.Raw() != w.AmountDelta || e.Balance.Raw() != w.Balance ||
			e.LockedMargin.Raw() != w.Locked || e.FeeAccrued.Raw() != w.Fee {
			t.Fatalf("Entry[%d] satoshi mismatch: got={ts:%d type:%d reason:%d delta:%d bal:%d lock:%d fee:%d} want=%+v",
				i, e.Timestamp, e.EventType, e.ReasonCode, e.AmountDelta.Raw(), e.Balance.Raw(), e.LockedMargin.Raw(), e.FeeAccrued.Raw(), w)
		}
		if e.FeeAccrued > 0 {
			grossFee := domain.AmountFromRaw(domain.MulDivCeil(e.FeeAccrued.Raw(), 10_000, cfg.Instrument.FeePayFactorBps))
			feeRecords = append(feeRecords, treasury.FeeRecord{
				Timestamp:    e.Timestamp,
				NetFeeUSDT:   e.FeeAccrued,
				GrossFeeUSDT: grossFee,
			})
		}
	}

	// Conciliación BNB contra oráculo exacto
	bnbCandles := make([]domain.Candle, 24)
	for i := range bnbCandles {
		px := domain.NewPrice(600.0 + float64(i))
		bnbCandles[i] = domain.Candle{
			Timestamp: domain.Timestamp(gf.StartMs + int64(i)*domain.TF1h.DurationMs()),
			Open:      px, High: px, Low: px, Close: px, Volume: domain.NewQty(100),
		}
	}
	bnbRes := treasury.ConciliateBNB(feeRecords, bnbCandles, domain.TF1h.DurationMs(), 0, domain.NewAmount(10.0))
	if bnbRes.RefillCount != or.BNB.RefillCount ||
		bnbRes.TotalRefillsUSDT.Raw() != or.BNB.TotalRefillsUSDT ||
		bnbRes.TotalRefillsBNB.Raw() != or.BNB.TotalRefillsBNB ||
		bnbRes.TotalFeesPaidBNB.Raw() != or.BNB.TotalFeesPaidBNB ||
		bnbRes.FinalBalanceBNB.Raw() != or.BNB.FinalBalanceBNBRaw ||
		bnbRes.FallbackGrossUSDT != 0 {
		t.Fatalf("BNBConciliation mismatch: got=%+v want=%+v", bnbRes, or.BNB)
	}
	if len(tl.Sampler.Samples) == 0 {
		t.Fatal("EquitySampler no registró muestras")
	}
}
