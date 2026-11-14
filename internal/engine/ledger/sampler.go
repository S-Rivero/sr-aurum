package ledger

import (
	"sr-aurum/pkg/domain"
)

// DrawdownTracker rastrea el pico histórico de equity y el máximo drawdown absoluto y porcentual.
type DrawdownTracker struct {
	peakEquity     domain.Amount
	maxDrawdown    domain.Amount
	maxDrawdownPct domain.Rate
}

// EquitySample representa una muestra temporal de equity MTM tomada por EquitySampler.
type EquitySample struct {
	Timestamp domain.Timestamp
	Equity    domain.Amount
}

// EquitySampler muestrea la curva de equity a intervalos regulares configurados por intervalTF.
type EquitySampler struct {
	intervalTF   domain.Timeframe
	intervalMs   int64
	nextSampleTs domain.Timestamp
	Samples      []EquitySample
}

// NewDrawdownTracker inicializa un DrawdownTracker con el equity inicial como primer pico.
func NewDrawdownTracker(initialEquity domain.Amount) DrawdownTracker {
	return DrawdownTracker{
		peakEquity:     initialEquity,
		maxDrawdown:    domain.Amount(0),
		maxDrawdownPct: domain.Rate(0),
	}
}

// Update actualiza el pico histórico y el máximo drawdown dado el equity actual.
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

// UpdateMinute registra la excursión intra-minuto (favorable y adversa) o el saldo tras cierre por SL/Liquidación.
func (d *DrawdownTracker) UpdateMinute(exitedBySLOrLiq bool, postCloseCashBalance, favorableEquity, adverseWickEquity domain.Amount) {
	if exitedBySLOrLiq {
		d.Update(postCloseCashBalance)
		return
	}

	d.Update(favorableEquity)
	d.Update(adverseWickEquity)
}

// PeakEquity retorna el máximo equity alcanzado hasta el momento.
func (d DrawdownTracker) PeakEquity() domain.Amount {
	return d.peakEquity
}

// MaxDrawdown retorna la máxima caída absoluta medida desde un pico.
func (d DrawdownTracker) MaxDrawdown() domain.Amount {
	return d.maxDrawdown
}

// MaxDrawdownPct retorna el máximo drawdown relativo al pico en escala 1e-8.
func (d DrawdownTracker) MaxDrawdownPct() domain.Rate {
	return d.maxDrawdownPct
}

// NewEquitySampler crea un muestreador de equity cada intervalTF prealocando prealloc muestras.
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

// Observe registra una muestra de equity si currentMinuteEndTs alcanzó el siguiente bucket de muestreo.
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
