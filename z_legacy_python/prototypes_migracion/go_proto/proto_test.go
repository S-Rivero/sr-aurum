package main

import (
	"math"
	"math/rand"
	"testing"
	"testing/quick"
)

// TestTruncationInvariance replica `tests/test_truncation_invariance.py`:
// Para todo t y todo i <= t: f(data[:t+1])[i] == f(data_completa)[i].
func TestTruncationInvariance(t *testing.T) {
	rng := rand.New(rand.NewSource(42))
	n := 300
	close1h := make([]float64, n)
	idx1h := make([]int64, n)
	price := 2000.0
	for i := 0; i < n; i++ {
		price += rng.NormFloat64() * 15.0
		if price < 100 {
			price = 100
		}
		close1h[i] = price
		idx1h[i] = int64(i) * 3600_000
	}

	fullEma := CalcEMA(close1h, 21)
	fullRsi := CalcRSI(close1h, 14)

	for _, cut := range []int{25, 50, 120, 210, 299} {
		subEma := CalcEMA(close1h[:cut+1], 21)
		subRsi := CalcRSI(close1h[:cut+1], 14)
		for i := 0; i <= cut; i++ {
			if math.IsNaN(fullEma[i]) != math.IsNaN(subEma[i]) || (!math.IsNaN(fullEma[i]) && fullEma[i] != subEma[i]) {
				t.Fatalf("look-ahead en EMA para cut=%d, i=%d: %v vs %v", cut, i, subEma[i], fullEma[i])
			}
			if math.IsNaN(fullRsi[i]) != math.IsNaN(subRsi[i]) || (!math.IsNaN(fullRsi[i]) && fullRsi[i] != subRsi[i]) {
				t.Fatalf("look-ahead en RSI para cut=%d, i=%d: %v vs %v", cut, i, subRsi[i], fullRsi[i])
			}
		}
	}
}

// TestLedgerPropertyQuick usa `testing/quick` (el equivalente estandar en Go a un subconjunto de Hypothesis)
// para verificar que secuencias arbitrarias de aperturas, funding y cierres preservan I1 e I2.
func TestLedgerPropertyQuick(t *testing.T) {
	prop := func(steps []uint16) bool {
		l := NewLedger()
		if err := l.ApplyDeposit(FromScaled(10_000 * Scale)); err != nil {
			return false
		}
		for _, s := range steps {
			notional := FromScaled(int64(100+(s%500)) * Scale)
			margin := FromScaled(int64(20+(s%100)) * Scale)
			fee, err := Ratio(notional, FromScaled(100_000), FromScaled(Scale), RuleFeeUp) // 0.1%
			if err != nil {
				return false
			}
			if !l.Pos.IsOpen {
				if l.Cash.Cmp(margin.Add(fee)) >= 0 {
					if err := l.ApplyOpen(1, FromScaled(Scale), notional, margin, fee); err != nil {
						return false
					}
				}
			} else {
				funding := FromScaled(int64(s%1000) - 500)
				if l.Cash.Cmp(funding) > 0 {
					if err := l.ApplyFunding(funding); err != nil {
						return false
					}
				}
				exitNotional := notional.Add(FromScaled(int64(s%2000) - 1000))
				if err := l.ApplyClose(exitNotional, fee); err != nil {
					return false
				}
			}
		}
		return l.CheckInvariants() == nil
	}

	if err := quick.Check(prop, &quick.Config{MaxCount: 200}); err != nil {
		t.Fatal(err)
	}
}
