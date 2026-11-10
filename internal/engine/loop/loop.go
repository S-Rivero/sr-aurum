package loop

import (
	"sr-aurum/internal/engine/clock"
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
	orderSeq       int64
}

// NewTradingLoop inicializa una instancia completa de TradingLoop lista para correr en Backtest o en Vivo.
func NewTradingLoop(cfg LoopConfig, tfCandles [][]domain.Candle, fundingEvents []domain.FundingEvent) *TradingLoop {
	// TODO: implementar en T22
	return nil
}

// OnMinuteCandle procesa exactamente 1 vela cerrada de 1 minuto (c1m):
// 0. Si había pendingEntry o pendingExit emitida al cierre del minuto anterior (t-1), la ejecuta en c1m.Open (Causalidad Invariante 1).
// 1. Procesa eventos de Funding cuyo FundingTimeMs <= currentMinuteEndTs.
// 2. FASE 1 DEL MINUTO: Si hay posición abierta, evalúa salidas OCO (Liq, SL de t-1, TP) contra c1m y actualiza DrawdownTracker (con tope al SL si salió por SL).
// 3. FASE 2 DEL MINUTO: Si la posición sigue abierta, actualiza stops monotónicos (Ratchet / Trailing) para t+1.
// 4. Avanza HistoricalClock.Advance1m(c1m.Timestamp): si cerró algún TF activo, evalúa EntryRule / ExitRule y agenda pendingEntry / pendingExit para el Open del minuto t+1.
// 5. Registra muestra en EquitySampler.Observe(currentMinuteEndTs, currentEquity).
func (tl *TradingLoop) OnMinuteCandle(c1m domain.Candle) {
	// TODO: implementar en T22
}

// Run ejecuta el bucle completo sobre baseCandles1m de principio a fin.
func (tl *TradingLoop) Run(baseCandles1m []domain.Candle) {
	// TODO: implementar en T22
}
