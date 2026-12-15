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

// EquitySample representa una muestra temporal de equity MTM y comisiones netas acumuladas (24 bytes, 100% noscan).
type EquitySample struct {
	Timestamp      domain.Timestamp
	Equity         domain.Amount
	AccruedFeesNet domain.Amount
}

// NetEquity retorna el equity neto de la muestra descontando las comisiones netas BNB acumuladas.
func (s EquitySample) NetEquity() domain.Amount {
	return s.Equity.Sub(s.AccruedFeesNet)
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

// Reset reinicia el pico histórico y los contadores de drawdown al equity inicial sin alocar memoria (Acuerdo C2).
func (d *DrawdownTracker) Reset(initialEquity domain.Amount) {
	d.peakEquity = initialEquity
	d.maxDrawdown = 0
	d.maxDrawdownPct = 0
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

// ObserveWithFees registra una muestra de equity bruto junto con las comisiones netas acumuladas (AccruedFeesNet)
// cuando currentMinuteEndTs alcanza el siguiente bucket de muestreo.
func (s *EquitySampler) ObserveWithFees(currentMinuteEndTs domain.Timestamp, grossEquity, accruedFeesNet domain.Amount) bool {
	if s.nextSampleTs != 0 && currentMinuteEndTs < s.nextSampleTs {
		return false
	}

	s.Samples = append(s.Samples, EquitySample{
		Timestamp:      currentMinuteEndTs,
		Equity:         grossEquity,
		AccruedFeesNet: accruedFeesNet,
	})

	s.nextSampleTs = s.intervalTF.BucketStart(currentMinuteEndTs).Add(s.intervalMs)

	return true
}

// Reset limpia las muestras conservando la capacidad del slice y actualiza el intervalo de muestreo (0 allocs/op).
func (s *EquitySampler) Reset(intervalTF domain.Timeframe) {
	if intervalTF.DurationMs() <= 0 {
		intervalTF = domain.TF1h
	}
	s.intervalTF = intervalTF
	s.intervalMs = intervalTF.DurationMs()
	s.nextSampleTs = 0
	s.Samples = s.Samples[:0]
}
