package sweeper

import (
	"container/list"
	"sync"
	"sync/atomic"

	"sr-aurum/pkg/domain"
	"sr-aurum/pkg/indicators"
)

// SharedTFData almacena de forma 100% Read-Only las velas y vectores H/L/C preextraídos de un timeframe
// para compartirse Zero-Copy entre todos los workers del pool concurrente.
type SharedTFData struct {
	Candles []domain.Candle
	High    []float64
	Low     []float64
	Close   []float64
}

// NewSharedTFData construye un SharedTFData preextrayendo los vectores float64 High, Low y Close en 1 sola pasada.
func NewSharedTFData(candles []domain.Candle) SharedTFData {
	return SharedTFData{}
}

// Slice retorna un sub-slice Read-Only [lo:hi] para el período [loadStartMs, endMs) mediante búsqueda binaria,
// exigiendo que toda barra abra en >= loadStartMs y cierre completamente en <= endMs (CloseTime(tfDurMs) <= endMs, R3).
func (d SharedTFData) Slice(loadStartMs, endMs domain.Timestamp, tfDurMs int64) SharedTFData {
	return SharedTFData{}
}

// WorkerScratch agrupa los buffers temporales privados de 1 goroutine worker para calcular indicadores
// compuestos (MACD, Bollinger, Stochastic, ADX) con 0 data races y 0 allocs temporales (Acuerdo C1).
type WorkerScratch struct {
	S1 []float64
	S2 []float64
}

// FeatureKey identifica de forma canónica e inequívoca una serie calculada de indicador dentro del período actual.
type FeatureKey struct {
	Timeframe    domain.Timeframe
	Kind         indicators.IndicatorKind
	Period       int
	StochKSlow   int
	StochDPeriod int
	FastPeriod   int
	SlowPeriod   int
	SigPeriod    int
	MultRaw      int64
	StepRaw      int64
	MaxStepRaw   int64
}

// FeatureKeyFromSpec convierte un indicators.FeatureSpec en su clave canónica entera FeatureKey (escala 1e-8 en tasas).
func FeatureKeyFromSpec(spec indicators.FeatureSpec) FeatureKey {
	return FeatureKey{}
}

// CacheStats expone contadores atómicos y ocupación en bytes del FeatureCache para auditoría y tests deterministas.
type CacheStats struct {
	Hits     int64
	Misses   int64
	Evicts   int64
	Computes int64
	CurBytes int64
	MaxBytes int64
	Entries  int
}

type cacheEntry struct {
	key      FeatureKey
	ready    chan struct{}
	result   indicators.IndicatorResult
	err      error
	sizeByte int64
	lruElem  *list.Element
	evicted  bool
}

// FeatureCache implementa un caché concurrente read-mostly de series []float64 con deduplicación in-flight
// (Singleflight con pre-publicación de salidas hermanas) y evicción LRU acotada estrictamente en bytes (Acuerdo D3).
//
// Mecánica LRU y Singleflight:
//  1. Arranque lazy desde 0 bytes; Clear() reinicia curBytes, mapa y lista al cambiar de período/fold (Acuerdo C3).
//  2. En Hit, promueve lruElem al frente (MRU), libera el mutex y espera <-entry.ready sin bloquear otros workers.
//  3. En Miss, el worker ganador registra in-flight la clave solicitada y, para familias compuestas multi-salida
//     (MACD, Bollinger, Stochastic, ADX), pre-registra también las salidas hermanas ausentes bajo el mismo lock.
//  4. Calcula el indicador fuera del lock usando el WorkerScratch privado del worker, inserta los resultados
//     inmutables desalojando entradas completas desde lruList.Back() mientras curBytes+size > maxBytes, y cierra ready.
//  5. La evicción solo remueve la referencia del mapa; los slices ya entregados permanecen inmutables y 100% race-free.
type FeatureCache struct {
	mu       sync.Mutex
	maxBytes int64
	curBytes int64
	entries  map[FeatureKey]*cacheEntry
	lruList  *list.List
	hits     atomic.Int64
	misses   atomic.Int64
	evicts   atomic.Int64
	computes atomic.Int64
}

// NewFeatureCache crea un FeatureCache lazy con tope máximo expresado en MiB (default 1024 MiB si maxMB <= 0).
func NewFeatureCache(maxMB int) *FeatureCache {
	return &FeatureCache{}
}

// NewFeatureCacheBytes crea un FeatureCache lazy con tope máximo exacto en bytes para control fino de evicción LRU.
func NewFeatureCacheBytes(maxBytes int64) *FeatureCache {
	return &FeatureCache{}
}

// Clear vacía el caché de forma segura entre períodos/folds reiniciando curBytes a 0 y descartando entradas previas.
func (c *FeatureCache) Clear() {
}

// GetOrCompute obtiene la serie de un indicador desde el caché o la calcula una sola vez (Singleflight multi-salida)
// utilizando el WorkerScratch privado del worker y respetando el presupuesto máximo de bytes LRU.
func (c *FeatureCache) GetOrCompute(spec indicators.FeatureSpec, tfData SharedTFData, scratch *WorkerScratch) (indicators.IndicatorResult, error) {
	return indicators.IndicatorResult{}, nil
}

// Stats retorna una instantánea consistente de hits, misses, evicciones, cómputos ejecutados y bytes ocupados.
func (c *FeatureCache) Stats() CacheStats {
	return CacheStats{}
}
