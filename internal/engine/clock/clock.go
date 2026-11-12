package clock

import (
	"math"

	"sr-aurum/pkg/domain"
)

type HistoricalClock struct {
	activeTFs    []domain.Timeframe
	tfDurMs      []int64
	tfCandles    [][]domain.Candle
	closedBarIdx []int
	nextCloseTs  []domain.Timestamp
}

func NewHistoricalClock(activeTFs []domain.Timeframe, tfCandles [][]domain.Candle) *HistoricalClock {
	hc := &HistoricalClock{
		activeTFs:    activeTFs,
		tfCandles:    tfCandles,
		closedBarIdx: make([]int, len(activeTFs)),
		nextCloseTs:  make([]domain.Timestamp, len(activeTFs)),
		tfDurMs:      make([]int64, len(activeTFs)),
	}

	for i := range activeTFs {
		hc.closedBarIdx[i] = -1
		hc.tfDurMs[i] = activeTFs[i].DurationMs()
		if len(tfCandles[i]) > 0 {
			hc.nextCloseTs[i] = tfCandles[i][0].CloseTime(hc.tfDurMs[i])
		} else {
			hc.nextCloseTs[i] = domain.Timestamp(math.MaxInt64)
		}
	}

	return hc
}

func (hc *HistoricalClock) Advance1m(c1mOpenTs domain.Timestamp) bool {
	currentMinuteEndTs := c1mOpenTs.Add(domain.MinuteInMs)
	anyClosed := false

	for i, tf := range hc.activeTFs {
		_ = tf // AUTO-FIX: declared and not used
		for hc.closedBarIdx[i]+1 < len(hc.tfCandles[i]) && currentMinuteEndTs >= hc.nextCloseTs[i] {
			hc.closedBarIdx[i]++
			nextIdx := hc.closedBarIdx[i] + 1
			if nextIdx < len(hc.tfCandles[i]) {
				hc.nextCloseTs[i] = hc.tfCandles[i][nextIdx].CloseTime(hc.tfDurMs[i])
			} else {
				hc.nextCloseTs[i] = domain.Timestamp(math.MaxInt64)
			}
			anyClosed = true
		}
	}

	return anyClosed
}

func (hc *HistoricalClock) ClosedBarIndices() []int {
	return hc.closedBarIdx
}

func (hc *HistoricalClock) ClosedIndexFor(tfSlot int) int {
	if tfSlot < 0 || tfSlot >= len(hc.closedBarIdx) {
		return -1
	}
	return hc.closedBarIdx[tfSlot]
}
