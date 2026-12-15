package metrics

import (
	"encoding/json"
	"math"
	"testing"
	"time"

	"sr-aurum/internal/engine/ledger"
	"sr-aurum/internal/engine/venue"
	"sr-aurum/pkg/domain"
)

func tsUTC(y int, m time.Month, d, h int) domain.Timestamp {
	return domain.NewTimestamp(time.Date(y, m, d, h, 0, 0, 0, time.UTC).UnixMilli())
}

func assertNear(t *testing.T, label string, got, want, tol float64) {
	t.Helper()
	if math.IsNaN(got) || math.IsInf(got, 0) {
		t.Fatalf("%s produjo NaN/Inf: %v", label, got)
	}
	if math.Abs(got-want) > tol {
		t.Fatalf("%s: obtenido %.8f, esperado %.8f (tol=%.8f)", label, got, want, tol)
	}
}

func TestExtractTradeCycles_StagedTP_DCA_FundingCascade_AndSnapshotR6(t *testing.T) {
	t.Run("3_parciales_StagedTP_DCA_y_funding_con_y_sin_cash", func(t *testing.T) {
		initCap := domain.NewAmount(1000.0)
		l := ledger.NewLedger("BTCUSDT", initCap, 32)
		t0 := tsUTC(2020, 1, 1, 0)

		// 1. Entrada inicial: $500 bloqueados, $0.50 fee neta -> Avail=$500, Locked=$500
		if !l.LockMargin(1, t0, domain.NewAmount(500.0), domain.NewAmount(0.50), domain.NewAmount(0.60)) {
			t.Fatal("LockMargin inicial falló")
		}
		// 2. Funding negativo con AvailableCash > 0 (-$10) -> Avail=$490, Locked=$500
		l.SettleFunding(t0.Add(8*3600_000), domain.NewAmount(-10.0))
		// 3. Recompra DCA usando el 100% de AvailableCash ($490) -> Avail=$0, Locked=$990 (LockedPeak=$990)
		if !l.LockMargin(2, t0.Add(10*3600_000), domain.NewAmount(490.0), domain.NewAmount(0.49), domain.NewAmount(0.58)) {
			t.Fatal("LockMargin DCA falló")
		}
		// 4. Funding negativo con AvailableCash == 0 (-$20) -> cascada sobre LockedMargin! Avail=$0, Locked=$970
		l.SettleFunding(t0.Add(16*3600_000), domain.NewAmount(-20.0))
		if l.AvailableCash != 0 || l.LockedMargin != domain.NewAmount(970.0) {
			t.Fatalf("precondición cascada funding falló: avail=%s locked=%s", l.AvailableCash, l.LockedMargin)
		}
		// 5. Parcial 1 (1 de 4 BTC, +$40 gross, $0.25 fee)
		l.SettleClose(3, t0.Add(20*3600_000), domain.NewQty(1.0), domain.NewQty(4.0), domain.NewAmount(40.0), domain.NewAmount(0.25), domain.NewAmount(0.30), false, uint8(venue.ExitReasonTakeProfit))
		// 6. Parcial 2 (1 de 3 BTC restantes, +$30 gross, $0.25 fee)
		l.SettleClose(4, t0.Add(22*3600_000), domain.NewQty(1.0), domain.NewQty(3.0), domain.NewAmount(30.0), domain.NewAmount(0.25), domain.NewAmount(0.30), false, uint8(venue.ExitReasonTakeProfit))
		// 7. Parcial 3 / cierre total (2 de 2 BTC restantes, +$50 gross, $0.51 fee) -> Locked=0
		l.SettleClose(5, t0.Add(24*3600_000), domain.NewQty(2.0), domain.NewQty(2.0), domain.NewAmount(50.0), domain.NewAmount(0.51), domain.NewAmount(0.61), false, uint8(venue.ExitReasonTakeProfit))
		l.AssertInvariant3()

		cycles, estFee, openAtEnd := ExtractTradeCycles(l.Entries, venue.Position{}, venue.InstrumentSpec{}, domain.Candle{}, t0.Add(48*3600_000))
		if openAtEnd || estFee != 0 {
			t.Fatalf("no debía quedar abierto al cierre: openAtEnd=%v estFee=%s", openAtEnd, estFee)
		}
		if len(cycles) != 1 {
			t.Fatalf("se esperaba 1 ciclo consolidado, obtenidos %d", len(cycles))
		}
		c := cycles[0]
		// Verificación al satoshi: GrossPnL=+$120, NetFees=$2.00, Funding=-$30, NetPnL=+$88.00
		if c.GrossPnL != domain.NewAmount(120.0) {
			t.Fatalf("GrossPnL esperado $120.00 (prevLocked actualizado en DCA y funding), obtenido %s", c.GrossPnL)
		}
		if c.NetFeesBNB != domain.NewAmount(2.00) {
			t.Fatalf("NetFeesBNB esperado $2.00, obtenido %s", c.NetFeesBNB)
		}
		if c.FundingCashflow != domain.NewAmount(-30.0) {
			t.Fatalf("FundingCashflow esperado -$30.00, obtenido %s", c.FundingCashflow)
		}
		if c.NetPnL != domain.NewAmount(88.0) {
			t.Fatalf("NetPnL esperado +$88.00, obtenido %s", c.NetPnL)
		}
		if c.LockedPeak != domain.NewAmount(990.0) {
			t.Fatalf("LockedPeak esperado $990.00, obtenido %s", c.LockedPeak)
		}
		if c.PartialCloses != 2 {
			t.Fatalf("PartialCloses esperado 2, obtenido %d", c.PartialCloses)
		}
		if c.ClosedAtWindow {
			t.Fatal("ClosedAtWindow debía ser false")
		}
		// Identidad exacta al satoshi contra el Ledger: NetPnL == (Avail - NetFees) - InitialCapital
		finalNet := l.AvailableCash.Sub(l.AccruedFeesNetUSDT)
		if c.NetPnL != finalNet.Sub(initCap) {
			t.Fatalf("identidad contable rota: cycle.NetPnL=%s vs finalNet-initCap=%s", c.NetPnL, finalNet.Sub(initCap))
		}
	})

	t.Run("snapshot_posicion_abierta_al_cierre_descuenta_estCloseNetFee_en_FinalNetEquity_R6", func(t *testing.T) {
		initCap := domain.NewAmount(1000.0)
		l := ledger.NewLedger("BTCUSDT", initCap, 16)
		t0 := tsUTC(2020, 1, 1, 0)
		evalEnd := t0.Add(10 * DayInMs)

		// Abre Long 1.0 BTC @ $100 con margen $100 y fee neta $0.10 (0.10% taker, sin descuento BNB)
		if !l.LockMargin(1, t0.Add(2*DayInMs), domain.NewAmount(100.0), domain.NewAmount(0.10), domain.NewAmount(0.10)) {
			t.Fatal("LockMargin falló")
		}
		openPos := venue.Position{
			IsOpen:       true,
			Side:         domain.SideLong,
			EntryPrice:   domain.NewPrice(100.0),
			Qty:          domain.NewQty(1.0),
			InitialQty:   domain.NewQty(1.0),
			LockedMargin: domain.NewAmount(100.0),
			Leverage:     1,
		}
		inst := venue.InstrumentSpec{
			Venue:           domain.VenueSpot,
			TickSize:        domain.NewPrice(0.01),
			LotSize:         domain.NewQty(0.001),
			MakerFeeRate:    domain.NewRate(0.001),
			TakerFeeRate:    domain.NewRate(0.001),
			FeePayFactorBps: 10_000,
		}
		lastCandle := domain.Candle{Timestamp: evalEnd.Add(-domain.MinuteInMs), Close: domain.NewPrice(120.0)}

		// Snapshot: Unrealized=+$20.00, estCloseNetFee=$120 * 1.0 * 0.001 = $0.12 -> NetPnL = 20.00 - 0.10 - 0.12 = +$19.78
		cycles, estFee, openAtEnd := ExtractTradeCycles(l.Entries, openPos, inst, lastCandle, evalEnd)
		if !openAtEnd {
			t.Fatal("openAtEnd debía ser true")
		}
		if estFee != domain.NewAmount(0.12) {
			t.Fatalf("estCloseNetFee esperado $0.12, obtenido %s", estFee)
		}
		if len(cycles) != 1 || !cycles[0].ClosedAtWindow || cycles[0].ExitReason != ExitReasonEndWindow {
			t.Fatalf("ciclo de snapshot inválido: %+v", cycles)
		}
		if cycles[0].NetPnL != domain.NewAmount(19.78) {
			t.Fatalf("snapshot NetPnL esperado $19.78, obtenido %s", cycles[0].NetPnL)
		}

		// ComputeRunMetrics debe descontar estCloseNetFee también en FinalNetEquityUSDT (R6)
		// cumpliendo siempre sum(TradeCycle.NetPnL) == FinalNetEquityUSDT - InitialCapitalUSDT
		samples := []ledger.EquitySample{
			{Timestamp: t0, Equity: initCap, AccruedFeesNet: 0},
			{Timestamp: evalEnd, Equity: domain.NewAmount(1020.0), AccruedFeesNet: domain.NewAmount(0.10)},
		}
		m := ComputeRunMetrics(ComputeInput{
			InitialCapital: initCap,
			Entries:        l.Entries,
			Samples:        samples,
			DDTracker:      ledger.NewDrawdownTracker(initCap),
			OpenPos:        openPos,
			Instrument:     inst,
			FirstCandle:    domain.Candle{Timestamp: t0, Close: domain.NewPrice(100.0)},
			LastCandle:     lastCandle,
			EvalStartMs:    t0,
			EvalEndMs:      evalEnd,
		})
		if !m.OpenAtEnd || m.TotalTrades != 1 || m.ClosedTrades != 0 {
			t.Fatalf("conteo de trades con snapshot inesperado: open=%v total=%d closed=%d", m.OpenAtEnd, m.TotalTrades, m.ClosedTrades)
		}
		assertNear(t, "FinalNetEquityUSDT (R6)", m.FinalNetEquityUSDT, 1019.78, 1e-8)
		assertNear(t, "Identidad sum(NetPnL) == FinalNet - Init", cycles[0].NetPnL.ToFloat(), m.FinalNetEquityUSDT-m.InitialCapitalUSDT, 1e-8)
		// ExposurePct = 8 días / 10 días = 0.80
		assertNear(t, "ExposurePct", m.ExposurePct, 0.80, 1e-8)
	})
}

func TestComputeRunMetrics_RegularizationAcuerdoC6v3(t *testing.T) {
	t0 := tsUTC(2020, 1, 1, 0)
	evalEnd := t0.Add(100 * DayInMs)
	initCap := domain.NewAmount(1000.0)

	buildSingleWinRun := func(winUSDT float64) RunMetrics {
		l := ledger.NewLedger("BTCUSDT", initCap, 8)
		l.LockMargin(1, t0.Add(1*DayInMs), domain.NewAmount(500.0), 0, 0)
		l.SettleClose(2, t0.Add(50*DayInMs), domain.NewQty(1.0), domain.NewQty(1.0), domain.NewAmount(winUSDT), 0, 0, false, 1)

		// Curva diaria suavemente creciente sin días negativos -> DownsideDev == 0, EffectiveMaxDD == 0
		samples := make([]ledger.EquitySample, 0, 101)
		for d := 0; d <= 100; d++ {
			eq := 1000.0 + winUSDT*float64(d)/100.0
			samples = append(samples, ledger.EquitySample{
				Timestamp: t0.Add(int64(d) * DayInMs),
				Equity:    domain.NewAmount(eq),
			})
		}
		return ComputeRunMetrics(ComputeInput{
			InitialCapital: initCap,
			Entries:        l.Entries,
			Samples:        samples,
			DDTracker:      ledger.NewDrawdownTracker(initCap),
			FirstCandle:    domain.Candle{Timestamp: t0, Close: domain.NewPrice(100.0)},
			LastCandle:     domain.Candle{Timestamp: evalEnd, Close: domain.NewPrice(100.0)},
			EvalStartMs:    t0,
			EvalEndMs:      evalEnd,
		})
	}

	t.Run("cero_perdidas_sin_NaN_Inf_sin_tope_999_y_ordenamiento_estricto", func(t *testing.T) {
		m500 := buildSingleWinRun(500.0)
		m10 := buildSingleWinRun(10.0)
		m6000 := buildSingleWinRun(6000.0)

		// Serialización JSON limpia sin NaN ni Inf
		if _, err := json.Marshal(m500); err != nil {
			t.Fatalf("json.Marshal(m500) falló: %v", err)
		}
		if _, err := json.Marshal(m6000); err != nil {
			t.Fatalf("json.Marshal(m6000) falló: %v", err)
		}

		// LossPrior_total = 0.005 * 1000 = $5.00
		// m500: ProfitFactor = 500/5 = 100.0; Payoff = 500/(5/1) = 100.0 -> Payoff == ProfitFactor
		assertNear(t, "m500.ProfitFactor", m500.ProfitFactor, 100.0, 1e-6)
		assertNear(t, "m500.Payoff", m500.Payoff, m500.ProfitFactor, 1e-6)
		// m10: ProfitFactor = 10/5 = 2.0
		assertNear(t, "m10.ProfitFactor", m10.ProfitFactor, 2.0, 1e-6)
		// m6000: ProfitFactor = 6000/5 = 1200.0 (supera 999.9999 demostrando ausencia de techo artificial!)
		assertNear(t, "m6000.ProfitFactor (sin techo 999.9999)", m6000.ProfitFactor, 1200.0, 1e-6)

		if !(m500.ProfitFactor > m10.ProfitFactor && m500.Calmar > m10.Calmar && m500.Sortino > m10.Sortino && m500.Sharpe > m10.Sharpe) {
			t.Fatalf("+$500 con 0 pérdidas debía rankear estrictamente arriba de +$10: m500=%+v vs m10=%+v", m500, m10)
		}
	})

	t.Run("payoff_escalado_por_trade_en_40_trades_AvgWin_8_AvgLoss_3", func(t *testing.T) {
		// 40 trades: 20 ganancias de +$8 ($160) y 20 pérdidas de -$3 ($60) -> Net = +$100.
		// LossPrior_trade = (0.005 * 1000) / 40 = $0.125 < AvgLoss ($3.00) -> Payoff = 8 / 3 = 2.66666667 exacto.
		l := ledger.NewLedger("BTCUSDT", initCap, 128)
		seq := int64(1)
		for i := 0; i < 40; i++ {
			entryTs := t0.Add(int64(i*2) * DayInMs)
			exitTs := entryTs.Add(DayInMs)
			l.LockMargin(seq, entryTs, domain.NewAmount(100.0), 0, 0)
			seq++
			pnl := domain.NewAmount(8.0)
			if i%2 == 1 {
				pnl = domain.NewAmount(-3.0)
			}
			l.SettleClose(seq, exitTs, domain.NewQty(1.0), domain.NewQty(1.0), pnl, 0, 0, false, 1)
			seq++
		}
		samples := []ledger.EquitySample{
			{Timestamp: t0, Equity: initCap},
			{Timestamp: evalEnd, Equity: domain.NewAmount(1100.0)},
		}
		m := ComputeRunMetrics(ComputeInput{
			InitialCapital: initCap,
			Entries:        l.Entries,
			Samples:        samples,
			DDTracker:      ledger.NewDrawdownTracker(initCap),
			FirstCandle:    domain.Candle{Timestamp: t0, Close: domain.NewPrice(100.0)},
			LastCandle:     domain.Candle{Timestamp: evalEnd, Close: domain.NewPrice(100.0)},
			EvalStartMs:    t0,
			EvalEndMs:      evalEnd,
		})
		if m.TotalTrades != 40 || m.WinningTrades != 20 || m.LosingTrades != 20 {
			t.Fatalf("conteo esperado 40 (20W/20L), obtenido %d (%dW/%dL)", m.TotalTrades, m.WinningTrades, m.LosingTrades)
		}
		assertNear(t, "Payoff exacto 8/3 (2.67)", m.Payoff, 8.0/3.0, 1e-6)
		assertNear(t, "ProfitFactor exacto 160/60", m.ProfitFactor, 160.0/60.0, 1e-6)
	})

	t.Run("ExtractFeeRecords_M3_y_ApplyDeflatedSharpe_M4", func(t *testing.T) {
		l := ledger.NewLedger("BTCUSDT", initCap, 8)
		// NetFee = $0.75 con descuento BNB 25% (feePayFactorBps = 7500) -> GrossFee = $1.00 exacto
		l.LockMargin(1, t0.Add(DayInMs), domain.NewAmount(100.0), domain.NewAmount(0.75), domain.NewAmount(1.00))
		recs := ExtractFeeRecords(l.Entries, 7500)
		if len(recs) != 1 || recs[0].NetFeeUSDT != domain.NewAmount(0.75) || recs[0].GrossFeeUSDT != domain.NewAmount(1.00) {
			t.Fatalf("ExtractFeeRecords inesperado: %+v", recs)
		}

		batch := []RunMetrics{
			buildSingleWinRun(500.0),
			buildSingleWinRun(100.0),
			buildSingleWinRun(10.0),
		}
		ApplyDeflatedSharpe(batch)
		for i, r := range batch {
			if math.IsNaN(r.DeflatedSharpe) || r.DeflatedSharpe < 0.0 || r.DeflatedSharpe > 1.0 {
				t.Fatalf("batch[%d].DeflatedSharpe fuera de [0,1]: %v", i, r.DeflatedSharpe)
			}
		}
		if batch[0].DeflatedSharpe <= batch[2].DeflatedSharpe {
			t.Fatalf("mayor Sharpe debía producir mayor DSR: %.6f vs %.6f", batch[0].DeflatedSharpe, batch[2].DeflatedSharpe)
		}
	})
}

func TestClassifyStrategyProfile_AllFiveProfilesAndRegimesR5(t *testing.T) {
	// 1. Los 5 perfiles operativos usando TradesPerYear vs lowFreqMaxTradesPerYear = 10.0
	if got := ClassifyStrategyProfile(0, false, 0, 0, 0, 0, 10.0); got != ProfileInactive {
		t.Fatalf("esperado INACTIVE, obtenido %s", got)
	}
	if got := ClassifyStrategyProfile(3, false, 6.0, 0.75, 0.66, 2.0, 10.0); got != ProfileLowFreqHolding {
		t.Fatalf("esperado LOW_FREQ_HOLDING, obtenido %s", got)
	}
	if got := ClassifyStrategyProfile(3, false, 6.0, 0.20, 0.66, 2.0, 10.0); got != ProfileSniperLowFreq {
		t.Fatalf("esperado SNIPER_LOW_FREQ, obtenido %s", got)
	}
	if got := ClassifyStrategyProfile(25, false, 50.0, 0.40, 0.35, 2.5, 10.0); got != ProfileAsymmetricTrend {
		t.Fatalf("esperado ASYMMETRIC_TREND, obtenido %s", got)
	}
	if got := ClassifyStrategyProfile(25, false, 50.0, 0.40, 0.55, 1.4, 10.0); got != ProfileBalanced {
		t.Fatalf("esperado BALANCED, obtenido %s", got)
	}

	// Umbral anualizado configurable (R5): 12 trades/año es BALANCED con umbral 10, pero LOW_FREQ_HOLDING con umbral 15
	if got := ClassifyStrategyProfile(6, false, 12.0, 0.70, 0.55, 1.5, 10.0); got != ProfileBalanced {
		t.Fatalf("con umbral 10 esperado BALANCED, obtenido %s", got)
	}
	if got := ClassifyStrategyProfile(6, false, 12.0, 0.70, 0.55, 1.5, 15.0); got != ProfileLowFreqHolding {
		t.Fatalf("con umbral 15 esperado LOW_FREQ_HOLDING, obtenido %s", got)
	}

	// 2. Clasificación de regímenes BULL / BEAR / LATERAL
	if got := ClassifyRegime(0.35, 0.20, -0.20); got != domain.RegimeBull {
		t.Fatalf("esperado BULL, obtenido %s", got)
	}
	if got := ClassifyRegime(-0.35, 0.20, -0.20); got != domain.RegimeBear {
		t.Fatalf("esperado BEAR, obtenido %s", got)
	}
	if got := ClassifyRegime(0.05, 0.20, -0.20); got != domain.RegimeLateral {
		t.Fatalf("esperado LATERAL, obtenido %s", got)
	}
}

func TestComputeRunMetrics_FourOperationalMetrics(t *testing.T) {
	t0 := tsUTC(2020, 1, 1, 0)
	evalEnd := t0.Add(20 * DayInMs)
	initCap := domain.NewAmount(1000.0)

	// 5 trades en 20 días:
	// T1: 24h, pérdida -$10, fee $1.00, funding -$2.00 (pagado)
	// T2: 48h, pérdida -$5,  fee $1.00, funding  $0.00
	// T3: 24h, pérdida -$8,  fee $1.00, funding  $0.00  -> racha perdedora = 3
	// T4: 72h, ganancia +$50, fee $2.00, funding +$5.00 (cobrado) -> corta racha
	// T5: 24h, pérdida -$4,  fee $1.00, funding  $0.00  -> racha perdedora = 1
	// Total hold = 24+48+24+72+24 = 192h (8 días de 20 días -> ExposurePct = 0.40)
	// AvgHoldHours = 192 / 5 = 38.4h
	// Total fees = $6.00, Total funding = -$2.00 + $5.00 = +$3.00 -> Drag = (6 - 3)/1000 = +0.003 (0.3%)
	l := ledger.NewLedger("BTCUSDT", initCap, 32)
	type spec struct {
		startDay int64
		holdHrs  int64
		pnl      float64
		feeIn    float64
		feeOut   float64
		funding  float64
	}
	specs := []spec{
		{0, 24, -10, 0.5, 0.5, -2.0},
		{2, 48, -5, 0.5, 0.5, 0.0},
		{5, 24, -8, 0.5, 0.5, 0.0},
		{7, 72, 50, 1.0, 1.0, 5.0},
		{12, 24, -4, 0.5, 0.5, 0.0},
	}
	seq := int64(1)
	for _, s := range specs {
		entryTs := t0.Add(s.startDay * DayInMs)
		exitTs := entryTs.Add(s.holdHrs * 3_600_000)
		if !l.LockMargin(seq, entryTs, domain.NewAmount(200.0), domain.NewAmount(s.feeIn), domain.NewAmount(s.feeIn)) {
			t.Fatalf("LockMargin falló en seq=%d", seq)
		}
		seq++
		if s.funding != 0 {
			l.SettleFunding(entryTs.Add(8*3_600_000), domain.NewAmount(s.funding))
		}
		l.SettleClose(seq, exitTs, domain.NewQty(1.0), domain.NewQty(1.0), domain.NewAmount(s.pnl), domain.NewAmount(s.feeOut), domain.NewAmount(s.feeOut), false, 1)
		seq++
	}
	l.AssertInvariant3()

	m := ComputeRunMetrics(ComputeInput{
		InitialCapital: initCap,
		Entries:        l.Entries,
		DDTracker:      ledger.NewDrawdownTracker(initCap),
		FirstCandle:    domain.Candle{Timestamp: t0, Close: domain.NewPrice(100.0)},
		LastCandle:     domain.Candle{Timestamp: evalEnd, Close: domain.NewPrice(100.0)},
		EvalStartMs:    t0,
		EvalEndMs:      evalEnd,
	})

	if m.MaxLosingStreak != 3 {
		t.Fatalf("MaxLosingStreak esperado 3, obtenido %d", m.MaxLosingStreak)
	}
	assertNear(t, "AvgHoldHours", m.AvgHoldHours, 38.4, 1e-8)
	assertNear(t, "ExposurePct", m.ExposurePct, 0.40, 1e-8)
	assertNear(t, "FeesFundingDragPct", m.FeesFundingDragPct, 0.003, 1e-8)
}
