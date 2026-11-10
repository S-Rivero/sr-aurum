package ledger

import (
	"sr-aurum/pkg/domain"
)

type DrawdownTracker struct {
	peakEquity     domain.Amount
	maxDrawdown    domain.Amount
	maxDrawdownPct domain.Rate
}

type EquitySample struct {
	Timestamp domain.Timestamp
	Equity    domain.Amount
}

type EquitySampler struct {
	intervalTF   domain.Timeframe
	intervalMs   int64
	nextSampleTs domain.Timestamp
	Samples      []EquitySample
}

func NewDrawdownTracker(initialEquity domain.Amount) DrawdownTracker {
	return DrawdownTracker{
		peakEquity:     initialEquity,
		maxDrawdown:    domain.Amount(0),
		maxDrawdownPct: domain.Rate(0),
	}
}

func (d *DrawdownTracker) Update(currentEquity domain.Amount) {
	if currentEquity.Raw() > d.peakEquity.Raw() {
		d.peakEquity = currentEquity
		return
	}

	if d.peakEquity.Raw() <= 0 {
		return
	}

	dd := d.peakEquity.Sub(currentEquity)
	if dd.Raw() > d.maxDrawdown.Raw() {
		d.maxDrawdown = dd
	}

	ddPct := domain.RateFromRaw(domain.MulDiv(dd.Raw(), domain.Scale, d.peakEquity.Raw()))
	if ddPct.Raw() > d.maxDrawdownPct.Raw() {
		d.maxDrawdownPct = ddPct
	}
}

func (d *DrawdownTracker) UpdateMinute(exitedBySLOrLiq bool, postCloseCashBalance, favorableEquity, adverseWickEquity domain.Amount) {
	if exitedBySLOrLiq {
		d.Update(postCloseCashBalance)
		return
	}

	d.Update(favorableEquity)
	d.Update(adverseWickEquity)
}

func (d DrawdownTracker) PeakEquity() domain.Amount {
	return d.peakEquity
}

func (d DrawdownTracker) MaxDrawdown() domain.Amount {
	return d.maxDrawdown
}

func (d DrawdownTracker) MaxDrawdownPct() domain.Rate {
	return d.maxDrawdownPct
}

func NewEquitySampler(intervalTF domain.Timeframe, prealloc int) *EquitySampler {
	if intervalTF.DurationMs() <= 0 {
		intervalTF = domain.TF1h
	}

	sampler := &EquitySampler{
		intervalTF:   intervalTF,
		intervalMs:   intervalTF.DurationMs(),
		nextSampleTs: domain.Timestamp(0),
		Samples:      make([]EquitySample, 0, prealloc),
	}

	return sampler
}

func (s *EquitySampler) Observe(currentMinuteEndTs domain.Timestamp, equity domain.Amount) bool {
	if s.nextSampleTs != 0 && currentMinuteEndTs < s.nextSampleTs {
		return false
	}

	s.Samples = append(s.Samples, EquitySample{
		Timestamp: currentMinuteEndTs,
		Equity:    equity,
	})

	s.nextSampleTs = s.intervalTF.BucketStart(currentMinuteEndTs).Add(s.intervalMs)

	return true
}
