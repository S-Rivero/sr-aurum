package ledger

import "sr-aurum/pkg/domain"

// DrawdownTracker mantiene en O(1) y exactamente 24 bytes (3 x int64) el pico de capital y la caída máxima.
type DrawdownTracker struct {
	peakEquity     domain.Amount
	maxDrawdown    domain.Amount
	maxDrawdownPct domain.Rate
}

// EquitySample representa un punto muestreado de la curva de patrimonio Mark-to-Market.
type EquitySample struct {
	Timestamp domain.Timestamp
	Equity    domain.Amount
}

// EquitySampler muestrea el patrimonio a intervalos discretos (1h, 6h, 12h, 1d) sin rellenar huecos fantasma.
type EquitySampler struct {
	intervalTF   domain.Timeframe
	intervalMs   int64
	nextSampleTs domain.Timestamp
	Samples      []EquitySample
}

// NewDrawdownTracker inicializa el DrawdownTracker con el capital inicial como primer pico.
func NewDrawdownTracker(initialEquity domain.Amount) DrawdownTracker {
	// TODO: implementar en T16
	return DrawdownTracker{}
}

// Update registra un valor de patrimonio currentEquity, actualizando peakEquity si marca nuevo máximo
// o actualizando maxDrawdown (en dólares) y maxDrawdownPct (en escala 1e-8) si cae desde el pico.
func (d *DrawdownTracker) Update(currentEquity domain.Amount) {
	// TODO: implementar en T16
}

// UpdateMinute evalúa el patrimonio del minuto aplicando la Regla de Tope Post-SL:
//   - Si exitedBySLOrLiq == true: la posición ya se cerró en el precio del SL/Liq; evalúa únicamente postCloseCashBalance
//     (ignorando el resto de la mecha adversa que ocurrió cuando ya estaba 100% en USDT).
//   - Si exitedBySLOrLiq == false: evalúa primero favorableEquity (para registrar picos si corresponde) y luego adverseWickEquity.
func (d *DrawdownTracker) UpdateMinute(exitedBySLOrLiq bool, postCloseCashBalance, favorableEquity, adverseWickEquity domain.Amount) {
	// TODO: implementar en T16
}

func (d DrawdownTracker) PeakEquity() domain.Amount   { return d.peakEquity }
func (d DrawdownTracker) MaxDrawdown() domain.Amount  { return d.maxDrawdown }
func (d DrawdownTracker) MaxDrawdownPct() domain.Rate { return d.maxDrawdownPct }

// NewEquitySampler crea un muestreador MTM para el timeframe de muestreo dado (ej. TF1h, TF6h, TF12h, TF1d).
func NewEquitySampler(intervalTF domain.Timeframe, prealloc int) *EquitySampler {
	// TODO: implementar en T16
	return nil
}

// Observe registra una muestra cuando currentMinuteEndTs >= nextSampleTs y alinea nextSampleTs al siguiente borde
// posterior a currentMinuteEndTs: intervalTF.BucketStart(currentMinuteEndTs).Add(intervalMs).
func (s *EquitySampler) Observe(currentMinuteEndTs domain.Timestamp, equity domain.Amount) bool {
	// TODO: implementar en T16
	return false
}
