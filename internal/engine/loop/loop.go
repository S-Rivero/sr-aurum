package loop

import (
	"math"

	"sr-aurum/internal/engine/clock"
	"sr-aurum/internal/engine/exits"
	"sr-aurum/internal/engine/ledger"
	"sr-aurum/internal/engine/venue"
	"sr-aurum/pkg/domain"
)

// TradingLoop orquesta el avance minuto a minuto en 2 fases, el reloj multi-timeframe, el Venue y el Ledger aislado.
type TradingLoop struct {
	Cfg            LoopConfig
	Clock          *clock.HistoricalClock
	Venue          *venue.SimVenue
	Ledger         *ledger.Ledger
	DDTracker      ledger.DrawdownTracker
	Sampler        *ledger.EquitySampler
	FundingEvents  []domain.FundingEvent
	fundingCursor  int
	CurrentPos     venue.Position
	peakPosPrice   domain.Price
	nextTPStageIdx int
	pendingEntry   bool
	pendingExit    bool
	evalAnchored   bool
	orderSeq       int64
}

// NewTradingLoop inicializa una instancia completa de TradingLoop lista para correr en Backtest o en Vivo.
func NewTradingLoop(cfg LoopConfig, tfCandles [][]domain.Candle, fundingEvents []domain.FundingEvent) *TradingLoop {
	ledgerCap := 256
	samplerCap := 64
	if cfg.InitialLedgerCap > 0 {
		// Refuerzo R2: prioridad estricta a cfg.InitialLedgerCap (ej. 2048 * 64B = 128 KiB/worker).
		ledgerCap = cfg.InitialLedgerCap
	}
	if len(tfCandles) > 0 && len(tfCandles[0]) > 0 {
		minutes := len(tfCandles[0])
		if cfg.InitialLedgerCap <= 0 && minutes/4 > ledgerCap {
			ledgerCap = minutes / 4
		}
		durMs := cfg.SampleInterval.DurationMs()
		if durMs <= 0 {
			durMs = domain.TF1h.DurationMs()
		}
		if estSamples := minutes/int(durMs/domain.MinuteInMs) + 8; estSamples > samplerCap {
			samplerCap = estSamples
		}
	}
	return &TradingLoop{
		Cfg:           cfg,
		Clock:         clock.NewHistoricalClock(cfg.ActiveTFs, tfCandles),
		Venue:         venue.NewSimVenue(cfg.Instrument, cfg.PessimisticMode),
		Ledger:        ledger.NewLedger(cfg.Symbol, cfg.InitialCapital, ledgerCap),
		DDTracker:     ledger.NewDrawdownTracker(cfg.InitialCapital),
		Sampler:       ledger.NewEquitySampler(cfg.SampleInterval, samplerCap),
		FundingEvents: fundingEvents,
	}
}

// Reset reinicia exhaustivamente todos los campos y subcomponentes del TradingLoop para reutilizarlo entre celdas
// del sweeper sin alocar memoria ni arrastrar estado de la corrida anterior (Acuerdo C2).
func (tl *TradingLoop) Reset(cfg LoopConfig, tfCandles [][]domain.Candle, fundingEvents []domain.FundingEvent) {
	tl.Cfg = cfg
	tl.Clock.Reset(cfg.ActiveTFs, tfCandles)
	tl.Venue.Spec = cfg.Instrument
	tl.Venue.PessimisticMode = cfg.PessimisticMode
	tl.Ledger.Reset(cfg.Symbol, cfg.InitialCapital)
	tl.DDTracker.Reset(cfg.InitialCapital)
	tl.Sampler.Reset(cfg.SampleInterval)
	tl.FundingEvents = fundingEvents
	tl.fundingCursor = 0
	tl.CurrentPos = venue.Position{}
	tl.peakPosPrice = 0
	tl.nextTPStageIdx = 0
	tl.pendingEntry = false
	tl.pendingExit = false
	tl.evalAnchored = false
	tl.orderSeq = 0
}

// OnMinuteCandle procesa exactamente 1 vela cerrada de 1 minuto (c1m) garantizando causalidad (Invariante 1).
func (tl *TradingLoop) OnMinuteCandle(c1m domain.Candle) {
	tl.onBar(c1m, domain.MinuteInMs)
}

// OnDailyCandle procesa exactamente 1 vela cerrada diaria (1d) preservando Invariante 1 (señal al cierre de día t,
// ejecución al Open de día t+1) y compatibilidad con SL/Chandelier ATR, huecos de fin de semana y Ledger (Invariante 3).
func (tl *TradingLoop) OnDailyCandle(c1d domain.Candle) {
	tl.onBar(c1d, domain.TF1d.DurationMs())
}

func (tl *TradingLoop) onBar(c1m domain.Candle, barDurMs int64) {
	currentMinuteEndTs := c1m.Timestamp.Add(barDurMs)

	// Warmup causal (Refuerzo R1): consume funding <= currentMinuteEndTs sin tocar Ledger,
	// avanza el reloj multi-TF y, exactamente al cerrar la última vela de warmup (currentMinuteEndTs == EvalStartMs),
	// ancla EquitySampler en (EvalStartMs, InitialCapital) y evalúa señal de entrada para el Open de EvalStartMs.
	if tl.Cfg.EvalStartMs > 0 && c1m.Timestamp < tl.Cfg.EvalStartMs {
		for tl.fundingCursor < len(tl.FundingEvents) && tl.FundingEvents[tl.fundingCursor].FundingTimeMs <= currentMinuteEndTs {
			tl.fundingCursor++
		}
		anyClosed := tl.Clock.AdvanceBar(c1m.Timestamp, barDurMs)
		if currentMinuteEndTs == tl.Cfg.EvalStartMs {
			tl.evalAnchored = true
			tl.Sampler.ObserveWithFees(tl.Cfg.EvalStartMs, tl.Cfg.InitialCapital, 0)
			if anyClosed && tl.Cfg.EntryRule != nil && tl.Cfg.EntryRule.Eval(tl.Clock.ClosedBarIndices()) {
				tl.pendingEntry = true
			}
		}
		return
	}

	// En series diarias con huecos de fin de semana/feriados, la última barra de warmup puede cerrar antes de EvalStartMs;
	// anclamos el sampler al abrir la primera barra de evaluación y evaluamos la señal usando únicamente barras cerradas previas (Invariante 1).
	if tl.Cfg.EvalStartMs > 0 && !tl.evalAnchored {
		tl.evalAnchored = true
		tl.Sampler.ObserveWithFees(c1m.Timestamp, tl.Cfg.InitialCapital, 0)
		if barDurMs > domain.MinuteInMs && !tl.pendingEntry && !tl.CurrentPos.IsOpen && tl.Cfg.EntryRule != nil {
			idxs := tl.Clock.ClosedBarIndices()
			hasClosed := false
			for _, idx := range idxs {
				if idx >= 0 {
					hasClosed = true
					break
				}
			}
			if hasClosed && tl.Cfg.EntryRule.Eval(idxs) {
				tl.pendingEntry = true
			}
		}
	}

	exitedSLOrLiqThisMin := false

	// Paso 0: Órdenes pendientes emitidas al cierre de t-1 ejecutadas en c1m.Open.
	if tl.pendingExit && tl.CurrentPos.IsOpen {
		fillPrice := venue.ApplySlippageAndQuantize(
			c1m.Open,
			tl.CurrentPos.Side == domain.SideShort,
			tl.Cfg.Instrument.SlippageBps,
			tl.Cfg.Instrument.TickSize,
		)
		rawPnL := positionPnL(tl.CurrentPos, tl.CurrentPos.Qty, fillPrice)
		netFee, grossFee := venue.CalculateFillFees(tl.Cfg.Instrument, fillPrice, tl.CurrentPos.Qty, false)
		isLiq := venue.MaxIsolatedLossExceedsMargin(tl.CurrentPos, fillPrice)

		tl.orderSeq++
		tl.Ledger.SettleClose(
			tl.orderSeq,
			c1m.Timestamp,
			tl.CurrentPos.Qty,
			tl.CurrentPos.Qty,
			rawPnL,
			netFee,
			grossFee,
			isLiq,
			uint8(venue.ExitReasonSignal),
		)
		tl.CurrentPos.IsOpen = false
		tl.CurrentPos.Qty = 0
		tl.CurrentPos.LockedMargin = 0
		tl.pendingExit = false
	}

	if tl.pendingEntry && !tl.CurrentPos.IsOpen {
		budget := ComputeOrderMarginBudget(tl.Cfg, tl.Ledger.AvailableCash)
		pos, netFee, grossFee := BuildMarketEntryPosition(tl.Cfg, budget, c1m.Open)
		if pos.IsOpen {
			if tl.Cfg.TrailCfg.StopATRMult > 0 {
				if atrPx := tl.currentClosedATR(); atrPx > 0 {
					pos.StopPrice = exits.ComputeInitialStopPriceWithATR(
						pos.Side,
						pos.EntryPrice,
						pos.Leverage,
						tl.Cfg.TrailCfg.FixedStopCapitalPct,
						atrPx,
						tl.Cfg.TrailCfg.StopATRMult,
						tl.Cfg.Instrument.TickSize,
					)
				}
			}
			tl.orderSeq++
			if tl.Ledger.LockMargin(tl.orderSeq, c1m.Timestamp, pos.LockedMargin, netFee, grossFee) {
				tl.CurrentPos = pos
				tl.peakPosPrice = pos.EntryPrice
				tl.nextTPStageIdx = 0
			}
		}
		tl.pendingEntry = false
	}

	// Paso 1: Cursor monotónico de Funding cada 8h.
	for tl.fundingCursor < len(tl.FundingEvents) && tl.FundingEvents[tl.fundingCursor].FundingTimeMs <= currentMinuteEndTs {
		ev := tl.FundingEvents[tl.fundingCursor]
		tl.fundingCursor++
		if tl.CurrentPos.IsOpen {
			cf := venue.ComputeFundingCashflow(tl.CurrentPos, ev, c1m.Open)
			if cf != 0 {
				tl.Ledger.SettleFunding(currentMinuteEndTs, cf)
				tl.CurrentPos.LockedMargin = tl.Ledger.LockedMargin
				tl.CurrentPos.LiqPrice = venue.CalculateIsolatedLiqPrice(
					tl.CurrentPos.Side,
					tl.CurrentPos.EntryPrice,
					tl.CurrentPos.Qty,
					tl.CurrentPos.LockedMargin,
					venue.DefaultMaintMarginRate,
				)
				maint := venue.CalculateMaintenanceMargin(tl.CurrentPos.EntryPrice, tl.CurrentPos.Qty, venue.DefaultMaintMarginRate)
				if tl.CurrentPos.LockedMargin <= maint {
					tl.orderSeq++
					tl.Ledger.SettleClose(
						tl.orderSeq,
						currentMinuteEndTs,
						tl.CurrentPos.Qty,
						tl.CurrentPos.Qty,
						-tl.CurrentPos.LockedMargin,
						0,
						0,
						true,
						uint8(venue.ExitReasonLiquidation),
					)
					tl.CurrentPos.IsOpen = false
					tl.CurrentPos.Qty = 0
					tl.CurrentPos.LockedMargin = 0
					netCash := tl.Ledger.AvailableCash.Sub(tl.Ledger.AccruedFeesNetUSDT)
					tl.DDTracker.UpdateMinute(true, netCash, netCash, netCash)
					exitedSLOrLiqThisMin = true
				}
			}
		}
	}

	// Paso 2: Fase 1 de Salidas OCO contra c1m e Invariante Drawdown Post-SL.
	if tl.CurrentPos.IsOpen {
		res := tl.Venue.EvaluatePositionExits(c1m, tl.CurrentPos)
		switch res.Reason {
		case venue.ExitReasonStopLoss, venue.ExitReasonLiquidation:
			rawPnL := positionPnL(tl.CurrentPos, tl.CurrentPos.Qty, res.FillPrice)
			netFee, grossFee := venue.CalculateFillFees(tl.Cfg.Instrument, res.FillPrice, tl.CurrentPos.Qty, res.IsMaker)
			isLiq := res.Reason == venue.ExitReasonLiquidation

			tl.orderSeq++
			tl.Ledger.SettleClose(
				tl.orderSeq,
				currentMinuteEndTs,
				tl.CurrentPos.Qty,
				tl.CurrentPos.Qty,
				rawPnL,
				netFee,
				grossFee,
				isLiq,
				uint8(res.Reason),
			)
			tl.CurrentPos.IsOpen = false
			tl.CurrentPos.Qty = 0
			tl.CurrentPos.LockedMargin = 0
			netCash := tl.Ledger.AvailableCash.Sub(tl.Ledger.AccruedFeesNetUSDT)
			tl.DDTracker.UpdateMinute(true, netCash, netCash, netCash)
			exitedSLOrLiqThisMin = true

		case venue.ExitReasonTakeProfit:
			closeQty := tl.CurrentPos.Qty
			if tl.nextTPStageIdx < len(tl.Cfg.TPStages) {
				stage := tl.Cfg.TPStages[tl.nextTPStageIdx]
				if stage.Reaction == exits.ReactionCancelRemaining {
					tl.CurrentPos.TPPrice = 0
					closeQty = 0
				} else {
					closeQty = exits.ResolvePartialCloseQty(tl.CurrentPos, stage.Reaction, stage.ClosePct, tl.Cfg.Instrument.LotSize)
					if stage.Reaction == exits.ReactionMoveSLToBreakeven || stage.MoveToBreakeven {
						if tl.CurrentPos.Side == domain.SideLong && (tl.CurrentPos.StopPrice == 0 || tl.CurrentPos.EntryPrice > tl.CurrentPos.StopPrice) {
							tl.CurrentPos.StopPrice = tl.CurrentPos.EntryPrice
						} else if tl.CurrentPos.Side == domain.SideShort && (tl.CurrentPos.StopPrice == 0 || tl.CurrentPos.EntryPrice < tl.CurrentPos.StopPrice) {
							tl.CurrentPos.StopPrice = tl.CurrentPos.EntryPrice
						}
					}
				}
			}

			if closeQty > 0 {
				rawPnL := positionPnL(tl.CurrentPos, closeQty, res.FillPrice)
				netFee, grossFee := venue.CalculateFillFees(tl.Cfg.Instrument, res.FillPrice, closeQty, res.IsMaker)
				totalQty := tl.CurrentPos.Qty

				tl.orderSeq++
				tl.Ledger.SettleClose(
					tl.orderSeq,
					currentMinuteEndTs,
					closeQty,
					totalQty,
					rawPnL,
					netFee,
					grossFee,
					false,
					uint8(venue.ExitReasonTakeProfit),
				)
				tl.CurrentPos.Qty = tl.CurrentPos.Qty.Sub(closeQty)
				tl.CurrentPos.LockedMargin = tl.Ledger.LockedMargin
				if tl.CurrentPos.Qty <= 0 {
					tl.CurrentPos.IsOpen = false
					tl.CurrentPos.TPPrice = 0
				} else {
					tl.nextTPStageIdx++
					if tl.nextTPStageIdx < len(tl.Cfg.TPStages) {
						tl.CurrentPos.TPPrice = exits.TargetPriceForStage(
							tl.CurrentPos.Side,
							tl.CurrentPos.EntryPrice,
							tl.CurrentPos.Leverage,
							tl.Cfg.TPStages[tl.nextTPStageIdx].TargetCapitalROI,
							tl.Cfg.Instrument.TickSize,
						)
					} else {
						tl.CurrentPos.TPPrice = 0
					}
				}
			}
			tl.updateMinuteDrawdown(c1m)

		default:
			tl.updateMinuteDrawdown(c1m)
		}
	} else if !exitedSLOrLiqThisMin {
		netCash := tl.Ledger.AvailableCash.Sub(tl.Ledger.AccruedFeesNetUSDT)
		tl.DDTracker.UpdateMinute(false, netCash, netCash, netCash)
	}

	// Paso 3: Fase 2 Monotónica (Ratchet, Trailing Stop porcentual y Chandelier ATR para t+1).
	if tl.CurrentPos.IsOpen {
		exits.UpdateMonotonicStop(c1m, &tl.CurrentPos, &tl.peakPosPrice, tl.Cfg.TrailCfg, tl.Cfg.Instrument.TickSize)
		if tl.Cfg.TrailCfg.ChandelierATRMult > 0 {
			if atrPx := tl.currentClosedATR(); atrPx > 0 {
				exits.UpdateChandelierStop(c1m, &tl.CurrentPos, &tl.peakPosPrice, atrPx, tl.Cfg.TrailCfg.ChandelierATRMult, tl.Cfg.Instrument.TickSize)
			}
		}
	}

	// Paso 4: Reloj Multi-TF y evaluación booleana de reglas sobre velas 100% cerradas.
	if tl.Clock.AdvanceBar(c1m.Timestamp, barDurMs) {
		idxs := tl.Clock.ClosedBarIndices()
		if !tl.CurrentPos.IsOpen && tl.Cfg.EntryRule != nil && tl.Cfg.EntryRule.Eval(idxs) {
			tl.pendingEntry = true
		}
		if tl.CurrentPos.IsOpen && tl.Cfg.ExitRule != nil && tl.Cfg.ExitRule.Eval(idxs) {
			tl.pendingExit = true
		}
	}

	// Paso 5: Sampler MTM al cierre de la barra (registrando también AccruedFeesNetUSDT para NetEquity, Acuerdo C6).
	mtmEquity := tl.Ledger.AvailableCash.Add(tl.Ledger.LockedMargin)
	if tl.CurrentPos.IsOpen {
		mtmEquity = mtmEquity.Add(positionPnL(tl.CurrentPos, tl.CurrentPos.Qty, c1m.Close))
	}
	tl.Sampler.ObserveWithFees(currentMinuteEndTs, mtmEquity, tl.Ledger.AccruedFeesNetUSDT)
}

// Run ejecuta el bucle completo sobre baseCandles1m de principio a fin.
func (tl *TradingLoop) Run(baseCandles1m []domain.Candle) {
	for i := range baseCandles1m {
		tl.OnMinuteCandle(baseCandles1m[i])
	}
}

// RunDaily ejecuta el bucle completo sobre velas diarias (1d) nativas sin requerir velas de 1m.
func (tl *TradingLoop) RunDaily(dailyCandles []domain.Candle) {
	for i := range dailyCandles {
		tl.OnDailyCandle(dailyCandles[i])
	}
}

func (tl *TradingLoop) updateMinuteDrawdown(c1m domain.Candle) {
	if !tl.CurrentPos.IsOpen {
		netCash := tl.Ledger.AvailableCash.Sub(tl.Ledger.AccruedFeesNetUSDT)
		tl.DDTracker.UpdateMinute(false, netCash, netCash, netCash)
		return
	}
	// Acuerdo C6: DrawdownTracker opera sobre equity neto descontando AccruedFeesNetUSDT.
	baseEq := tl.Ledger.AvailableCash.Add(tl.Ledger.LockedMargin).Sub(tl.Ledger.AccruedFeesNetUSDT)
	favPrice, advPrice := c1m.High, c1m.Low
	if tl.CurrentPos.Side == domain.SideShort {
		favPrice, advPrice = c1m.Low, c1m.High
	}
	closeEq := baseEq.Add(positionPnL(tl.CurrentPos, tl.CurrentPos.Qty, c1m.Close))
	favEq := baseEq.Add(positionPnL(tl.CurrentPos, tl.CurrentPos.Qty, favPrice))
	advEq := baseEq.Add(positionPnL(tl.CurrentPos, tl.CurrentPos.Qty, advPrice))
	tl.DDTracker.UpdateMinute(false, closeEq, favEq, advEq)
}

func (tl *TradingLoop) currentClosedATR() domain.Price {
	if len(tl.Cfg.ATRValues) == 0 || tl.Cfg.ATRTFSlot < 0 {
		return 0
	}
	idxs := tl.Clock.ClosedBarIndices()
	if tl.Cfg.ATRTFSlot >= len(idxs) {
		return 0
	}
	barIdx := idxs[tl.Cfg.ATRTFSlot]
	if barIdx < 0 || barIdx >= len(tl.Cfg.ATRValues) {
		return 0
	}
	v := tl.Cfg.ATRValues[barIdx]
	if math.IsNaN(v) || math.IsInf(v, 0) || v <= 0 {
		return 0
	}
	return domain.NewPrice(v)
}

func positionPnL(pos venue.Position, qty domain.Qty, exitPrice domain.Price) domain.Amount {
	if qty <= 0 {
		return 0
	}
	if pos.Side == domain.SideLong {
		return (exitPrice - pos.EntryPrice).Mul(qty)
	}
	return (pos.EntryPrice - exitPrice).Mul(qty)
}
