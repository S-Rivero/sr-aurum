package indicators

import "sr-aurum/pkg/domain"

// IndicatorKind identifica el tipo de indicador o serie a calcular en el FeatureStore.
type IndicatorKind string

const (
	KindClose      IndicatorKind = "CLOSE"
	KindHigh       IndicatorKind = "HIGH"
	KindLow        IndicatorKind = "LOW"
	KindSMA        IndicatorKind = "SMA"
	KindWMA        IndicatorKind = "WMA"
	KindEMA        IndicatorKind = "EMA"
	KindRSI        IndicatorKind = "RSI"
	KindMACDLine   IndicatorKind = "MACD_LINE"
	KindMACDSignal IndicatorKind = "MACD_SIGNAL"
	KindMACDHist   IndicatorKind = "MACD_HIST"
	KindStochK     IndicatorKind = "STOCH_K"
	KindStochD     IndicatorKind = "STOCH_D"
	KindWillR      IndicatorKind = "WILLR"
	KindATR        IndicatorKind = "ATR"
	KindBBUpper    IndicatorKind = "BB_UPPER"
	KindBBMiddle   IndicatorKind = "BB_MIDDLE"
	KindBBLower    IndicatorKind = "BB_LOWER"
	KindPlusDI     IndicatorKind = "PLUS_DI"
	KindMinusDI    IndicatorKind = "MINUS_DI"
	KindADX        IndicatorKind = "ADX"
	KindPSAR       IndicatorKind = "PSAR"
)

// FeatureSpec define la especificación única de una línea de indicador sobre un Timeframe.
type FeatureSpec struct {
	Name       string
	Timeframe  domain.Timeframe
	Kind       IndicatorKind
	Period     int
	FastPeriod int
	SlowPeriod int
	SigPeriod  int
	Mult       float64
	Step       float64
	MaxStep    float64
}

// FeatureStore almacena las series de velas por Timeframe y las líneas de indicadores precalculadas.
type FeatureStore struct {
	series  map[domain.Timeframe][]domain.Candle
	specs   []FeatureSpec
	results map[string]IndicatorResult
}

// NewFeatureStore crea un nuevo FeatureStore vacío.
func NewFeatureStore() *FeatureStore {
	// TODO: implementar en T9
	return nil
}

// SetCandles registra o reemplaza las velas cerradas de un Timeframe en el FeatureStore.
func (fs *FeatureStore) SetCandles(tf domain.Timeframe, candles []domain.Candle) {
	// TODO: implementar en T9
}

// ComputeBatch registra las especificaciones specs y precalcula todas las líneas en bloque sobre las series cargadas.
func (fs *FeatureStore) ComputeBatch(specs []FeatureSpec) {
	// TODO: implementar en T9
}

// Get devuelve el IndicatorResult precalculado para el nombre de especificación name.
func (fs *FeatureStore) Get(name string) (IndicatorResult, bool) {
	// TODO: implementar en T9
	return IndicatorResult{}, false
}

// Append agrega una nueva vela cerrada al Timeframe tf y recalcula las especificaciones asociadas a ese Timeframe
// reutilizando los buffers existentes.
func (fs *FeatureStore) Append(tf domain.Timeframe, candle domain.Candle) {
	// TODO: implementar en T9
}
