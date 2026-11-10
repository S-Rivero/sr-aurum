package clock

import "sr-aurum/pkg/domain"

// HistoricalClock sincroniza el avance minuto a minuto con las series precalculadas multi-timeframe de FrameCache.
// Ancla nextCloseTs[i] al CloseTime real de tfCandles[i][closedBarIdx[i]+1] (0 divisiones %, 0 desfasaje en huecos).
type HistoricalClock struct {
	activeTFs    []domain.Timeframe
	tfDurMs      []int64
	tfCandles    [][]domain.Candle
	closedBarIdx []int
	nextCloseTs  []domain.Timestamp
}

// NewHistoricalClock inicializa el reloj multi-timeframe con las series reales de cada timeframe activo.
// Al inicio, closedBarIdx[i] = -1 para todo i, y nextCloseTs[i] es el CloseTime de tfCandles[i][0] (o math.MaxInt64 si está vacío).
func NewHistoricalClock(activeTFs []domain.Timeframe, tfCandles [][]domain.Candle) *HistoricalClock {
	// TODO: implementar en T10
	return nil
}

// Advance1m avanza el reloj con el timestamp de apertura de la vela de 1m actual (c1mOpenTs).
// Calcula currentMinuteEndTs = c1mOpenTs.Add(domain.MinuteInMs) y avanza closedBarIdx[i] mientras
// la próxima vela física real en tfCandles[i] haya completado su ventana (currentMinuteEndTs >= nextCloseTs[i]).
// Retorna true si al menos un timeframe activo cerró una nueva barra en este minuto.
func (hc *HistoricalClock) Advance1m(c1mOpenTs domain.Timestamp) bool {
	// TODO: implementar en T10
	return false
}

// ClosedBarIndices retorna el slice de índices de la última barra 100% cerrada de cada timeframe activo.
func (hc *HistoricalClock) ClosedBarIndices() []int {
	// TODO: implementar en T10
	return nil
}

// ClosedIndexFor retorna el índice de la última barra cerrada para el slot tfSlot (o -1 si aún no cerró ninguna).
func (hc *HistoricalClock) ClosedIndexFor(tfSlot int) int {
	// TODO: implementar en T10
	return -1
}
