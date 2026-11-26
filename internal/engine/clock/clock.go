package clock

import (
	"math"

	"sr-aurum/pkg/domain"
)

// HistoricalClock sincroniza el avance minuto a minuto con múltiples timeframes manteniendo causalidad
// estricta (Invariante 1: solo expone índices de barras 100% cerradas).
type HistoricalClock struct {
	activeTFs    []domain.Timeframe
	tfDurMs      []int64
	tfCandles    [][]domain.Candle
	closedBarIdx []int
	nextCloseTs  []domain.Timestamp
}

// NewHistoricalClock inicializa el reloj histórico precalculando duraciones y próximos cierres por timeframe.
func NewHistoricalClock(activeTFs []domain.Timeframe, tfCandles [][]domain.Candle) *HistoricalClock {
	hc := &HistoricalClock{
		activeTFs:    activeTFs,
		tfDurMs:      make([]int64, len(activeTFs)),
		tfCandles:    tfCandles,
		closedBarIdx: make([]int, len(activeTFs)),
		nextCloseTs:  make([]domain.Timestamp, len(activeTFs)),
	}

	for i := range activeTFs {
		hc.tfDurMs[i] = activeTFs[i].DurationMs()
		hc.closedBarIdx[i] = -1

		if len(tfCandles[i]) > 0 {
			hc.nextCloseTs[i] = tfCandles[i][0].CloseTime(hc.tfDurMs[i])
		} else {
			hc.nextCloseTs[i] = domain.Timestamp(math.MaxInt64)
		}
	}

	return hc
}

// Advance1m avanza el reloj hasta el cierre de la vela de 1m (c1mOpenTs + 1m) y retorna true
// si al menos un timeframe cerró una nueva barra en ese instante.
func (hc *HistoricalClock) Advance1m(c1mOpenTs domain.Timestamp) bool {
	return hc.AdvanceBar(c1mOpenTs, domain.MinuteInMs)
}

// AdvanceBar avanza el reloj hasta el cierre de la vela base (barOpenTs + barDurMs) y retorna true
// si al menos un timeframe cerró una nueva barra en ese instante (0 allocs/op, Invariante 1).
func (hc *HistoricalClock) AdvanceBar(barOpenTs domain.Timestamp, barDurMs int64) bool {
	currentBarEndTs := barOpenTs.Add(barDurMs)
	anyClosed := false

	for i, tfDurMs := range hc.tfDurMs {
		for hc.closedBarIdx[i]+1 < len(hc.tfCandles[i]) && currentBarEndTs >= hc.nextCloseTs[i] {
			hc.closedBarIdx[i]++
			nextIdx := hc.closedBarIdx[i] + 1
			if nextIdx < len(hc.tfCandles[i]) {
				hc.nextCloseTs[i] = hc.tfCandles[i][nextIdx].CloseTime(tfDurMs)
			} else {
				hc.nextCloseTs[i] = domain.Timestamp(math.MaxInt64)
			}
			anyClosed = true
		}
	}

	return anyClosed
}

// ClosedBarIndices retorna el slice interno con el último índice cerrado por slot de timeframe (0 allocs).
func (hc *HistoricalClock) ClosedBarIndices() []int {
	return hc.closedBarIdx
}

// ClosedIndexFor retorna el último índice cerrado para tfSlot, o -1 si el slot está fuera de rango o sin cierres.
func (hc *HistoricalClock) ClosedIndexFor(tfSlot int) int {
	if tfSlot < 0 || tfSlot >= len(hc.closedBarIdx) {
		return -1
	}
	return hc.closedBarIdx[tfSlot]
}

// Reset reinicia el reloj histórico para una nueva corrida reutilizando la capacidad interna de los buffers (0 allocs/op, Acuerdo C2).
func (hc *HistoricalClock) Reset(activeTFs []domain.Timeframe, tfCandles [][]domain.Candle) {
	n := len(activeTFs)
	hc.activeTFs = activeTFs
	hc.tfCandles = tfCandles

	if cap(hc.tfDurMs) >= n {
		hc.tfDurMs = hc.tfDurMs[:n]
	} else {
		hc.tfDurMs = make([]int64, n)
	}
	if cap(hc.closedBarIdx) >= n {
		hc.closedBarIdx = hc.closedBarIdx[:n]
	} else {
		hc.closedBarIdx = make([]int, n)
	}
	if cap(hc.nextCloseTs) >= n {
		hc.nextCloseTs = hc.nextCloseTs[:n]
	} else {
		hc.nextCloseTs = make([]domain.Timestamp, n)
	}

	for i := 0; i < n; i++ {
		hc.tfDurMs[i] = activeTFs[i].DurationMs()
		hc.closedBarIdx[i] = -1
		if i < len(tfCandles) && len(tfCandles[i]) > 0 {
			hc.nextCloseTs[i] = tfCandles[i][0].CloseTime(hc.tfDurMs[i])
		} else {
			hc.nextCloseTs[i] = domain.Timestamp(math.MaxInt64)
		}
	}
}
