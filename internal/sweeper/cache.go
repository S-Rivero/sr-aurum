package sweeper

import (
	"container/list"
	"fmt"
	"sort"
	"sync"
	"sync/atomic"

	"sr-aurum/pkg/domain"
	"sr-aurum/pkg/indicators"
)

const defaultFeatureCacheMB = 1024

// SharedTFData almacena de forma 100% Read-Only las velas y vectores T/H/L/C/V preextraídos de un timeframe
// para compartirse Zero-Copy entre todos los workers del pool concurrente.
type SharedTFData struct {
	Candles    []domain.Candle
	Timestamps []int64
	High       []float64
	Low        []float64
	Close      []float64
	Volume     []float64
}

// NewSharedTFData construye un SharedTFData preextrayendo los vectores Timestamps, High, Low, Close y Volume en 1 sola pasada.
func NewSharedTFData(candles []domain.Candle) SharedTFData {
	n := len(candles)
	if n == 0 {
		return SharedTFData{}
	}
	ts := make([]int64, n)
	high := make([]float64, n)
	low := make([]float64, n)
	cls := make([]float64, n)
	vol := make([]float64, n)
	for i, c := range candles {
		ts[i] = int64(c.Timestamp)
		high[i] = c.HighPrice().ToFloat()
		low[i] = c.LowPrice().ToFloat()
		cls[i] = c.ClosePrice().ToFloat()
		vol[i] = c.Volume.ToFloat()
	}
	return SharedTFData{
		Candles:    candles,
		Timestamps: ts,
		High:       high,
		Low:        low,
		Close:      cls,
		Volume:     vol,
	}
}

// Slice retorna un sub-slice Read-Only [lo:hi] para el período [loadStartMs, endMs) mediante búsqueda binaria,
// exigiendo que toda barra abra en >= loadStartMs y cierre completamente en <= endMs (CloseTime(tfDurMs) <= endMs, R3).
func (d SharedTFData) Slice(loadStartMs, endMs domain.Timestamp, tfDurMs int64) SharedTFData {
	n := len(d.Candles)
	if n == 0 || endMs <= loadStartMs {
		return SharedTFData{}
	}
	lo := sort.Search(n, func(i int) bool {
		return d.Candles[i].Timestamp >= loadStartMs
	})
	hi := sort.Search(n, func(i int) bool {
		return d.Candles[i].CloseTime(tfDurMs) > endMs
	})
	if lo >= hi {
		return SharedTFData{}
	}
	var tsSlice []int64
	if len(d.Timestamps) >= hi {
		tsSlice = d.Timestamps[lo:hi]
	}
	var volSlice []float64
	if len(d.Volume) >= hi {
		volSlice = d.Volume[lo:hi]
	}
	return SharedTFData{
		Candles:    d.Candles[lo:hi],
		Timestamps: tsSlice,
		High:       d.High[lo:hi],
		Low:        d.Low[lo:hi],
		Close:      d.Close[lo:hi],
		Volume:     volSlice,
	}
}

// WorkerScratch agrupa los buffers temporales privados de 1 goroutine worker para calcular indicadores
// compuestos (MACD, Bollinger, Stochastic, ADX) con 0 data races y 0 allocs temporales (Acuerdo C1).
type WorkerScratch struct {
	S1 []float64
	S2 []float64
}

func ensureScratchBuf(buf *[]float64, n int) []float64 {
	if cap(*buf) >= n {
		*buf = (*buf)[:n]
	} else {
		*buf = make([]float64, n)
	}
	return *buf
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
	kSlow := spec.StochKSlow
	dPeriod := spec.StochDPeriod
	if spec.Kind == indicators.KindStochK || spec.Kind == indicators.KindStochD {
		if kSlow <= 0 {
			kSlow = spec.Period
		}
		if dPeriod <= 0 {
			dPeriod = spec.Period
		}
	}
	return FeatureKey{
		Timeframe:    spec.Timeframe,
		Kind:         spec.Kind,
		Period:       spec.Period,
		StochKSlow:   kSlow,
		StochDPeriod: dPeriod,
		FastPeriod:   spec.FastPeriod,
		SlowPeriod:   spec.SlowPeriod,
		SigPeriod:    spec.SigPeriod,
		MultRaw:      domain.NewRate(spec.Mult).Raw(),
		StepRaw:      domain.NewRate(spec.Step).Raw(),
		MaxStepRaw:   domain.NewRate(spec.MaxStep).Raw(),
	}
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
	if maxMB <= 0 {
		maxMB = defaultFeatureCacheMB
	}
	return NewFeatureCacheBytes(int64(maxMB) * 1024 * 1024)
}

// NewFeatureCacheBytes crea un FeatureCache lazy con tope máximo exacto en bytes para control fino de evicción LRU.
func NewFeatureCacheBytes(maxBytes int64) *FeatureCache {
	if maxBytes <= 0 {
		maxBytes = int64(defaultFeatureCacheMB) * 1024 * 1024
	}
	return &FeatureCache{
		maxBytes: maxBytes,
		entries:  make(map[FeatureKey]*cacheEntry),
		lruList:  list.New(),
	}
}

// Clear vacía el caché de forma segura entre períodos/folds reiniciando curBytes a 0 y descartando entradas previas.
func (c *FeatureCache) Clear() {
	c.mu.Lock()
	c.curBytes = 0
	c.entries = make(map[FeatureKey]*cacheEntry)
	if c.lruList == nil {
		c.lruList = list.New()
	} else {
		c.lruList.Init()
	}
	c.mu.Unlock()
}

// GetOrCompute obtiene la serie de un indicador desde el caché o la calcula una sola vez (Singleflight multi-salida)
// utilizando el WorkerScratch privado del worker y respetando el presupuesto máximo de bytes LRU.
func (c *FeatureCache) GetOrCompute(spec indicators.FeatureSpec, tfData SharedTFData, scratch *WorkerScratch) (indicators.IndicatorResult, error) {
	if scratch == nil {
		scratch = &WorkerScratch{}
	}

	reqKey := FeatureKeyFromSpec(spec)

	c.mu.Lock()
	if c.entries == nil {
		c.entries = make(map[FeatureKey]*cacheEntry)
	}
	if c.lruList == nil {
		c.lruList = list.New()
	}

	// Fast-Path Hit (o Singleflight join si la entrada está in-flight).
	if entry, ok := c.entries[reqKey]; ok {
		if entry.lruElem != nil {
			c.lruList.MoveToFront(entry.lruElem)
		}
		c.hits.Add(1)
		c.mu.Unlock()
		<-entry.ready
		return entry.result, entry.err
	}

	// Miss: registrar in-flight el key solicitado y todas las salidas hermanas ausentes bajo el mismo lock.
	c.misses.Add(1)
	family := compositeFamilyKinds(spec.Kind)
	inFlight := make([]*cacheEntry, 0, len(family))
	inFlightByKind := make(map[indicators.IndicatorKind]*cacheEntry, len(family))
	var reqEntry *cacheEntry

	for _, kind := range family {
		k := reqKey
		k.Kind = kind
		if _, exists := c.entries[k]; exists {
			continue
		}
		e := &cacheEntry{
			key:   k,
			ready: make(chan struct{}),
		}
		c.entries[k] = e
		inFlight = append(inFlight, e)
		inFlightByKind[kind] = e
		if kind == reqKey.Kind {
			reqEntry = e
		}
	}
	c.mu.Unlock()

	// Asegurar cierre de todos los canales ready incluso ante un pánico inesperado.
	closed := false
	defer func() {
		if !closed {
			for _, e := range inFlight {
				close(e.ready)
			}
		}
	}()

	// Cómputo fuera del lock utilizando exclusivamente el WorkerScratch privado del worker.
	c.computes.Add(1)
	results, compErr := computeFamily(spec, tfData, scratch, inFlightByKind)

	for _, e := range inFlight {
		if compErr != nil {
			e.err = compErr
			continue
		}
		res, ok := results[e.key.Kind]
		if !ok {
			e.err = fmt.Errorf("salida hermana faltante para indicador '%s'", e.key.Kind)
			continue
		}
		e.result = res
		e.sizeByte = int64(len(res.Values)) * 8
	}

	// Publicar en el LRU desalojando entradas antiguas desde Back() mientras curBytes+size > maxBytes.
	c.mu.Lock()
	for _, e := range inFlight {
		// Si Clear() vació la tabla mientras se computaba, no reinsertar la entrada obsoleta.
		if cur, ok := c.entries[e.key]; !ok || cur != e {
			continue
		}
		if e.err != nil {
			delete(c.entries, e.key)
			continue
		}
		if c.maxBytes > 0 && e.sizeByte > c.maxBytes {
			// Una sola serie supera el presupuesto total: se entrega al llamador pero no permanece en caché.
			delete(c.entries, e.key)
			continue
		}
		for c.maxBytes > 0 && c.curBytes+e.sizeByte > c.maxBytes && c.lruList.Len() > 0 {
			back := c.lruList.Back()
			victim := back.Value.(*cacheEntry)
			c.lruList.Remove(back)
			victim.lruElem = nil
			victim.evicted = true
			if cur, ok := c.entries[victim.key]; ok && cur == victim {
				delete(c.entries, victim.key)
			}
			c.curBytes -= victim.sizeByte
			c.evicts.Add(1)
		}
		e.lruElem = c.lruList.PushFront(e)
		c.curBytes += e.sizeByte
	}
	c.mu.Unlock()

	// Despertar a todos los goroutines en espera sobre cualquiera de las series hermanas publicadas.
	for _, e := range inFlight {
		close(e.ready)
	}
	closed = true

	return reqEntry.result, reqEntry.err
}

// Stats retorna una instantánea consistente de hits, misses, evicciones, cómputos ejecutados y bytes ocupados.
func (c *FeatureCache) Stats() CacheStats {
	c.mu.Lock()
	curBytes := c.curBytes
	maxBytes := c.maxBytes
	entries := len(c.entries)
	c.mu.Unlock()
	return CacheStats{
		Hits:     c.hits.Load(),
		Misses:   c.misses.Load(),
		Evicts:   c.evicts.Load(),
		Computes: c.computes.Load(),
		CurBytes: curBytes,
		MaxBytes: maxBytes,
		Entries:  entries,
	}
}

func compositeFamilyKinds(kind indicators.IndicatorKind) []indicators.IndicatorKind {
	switch kind {
	case indicators.KindMACDLine, indicators.KindMACDSignal, indicators.KindMACDHist:
		return []indicators.IndicatorKind{indicators.KindMACDLine, indicators.KindMACDSignal, indicators.KindMACDHist}
	case indicators.KindBBUpper, indicators.KindBBMiddle, indicators.KindBBLower:
		return []indicators.IndicatorKind{indicators.KindBBUpper, indicators.KindBBMiddle, indicators.KindBBLower}
	case indicators.KindStochK, indicators.KindStochD:
		return []indicators.IndicatorKind{indicators.KindStochK, indicators.KindStochD}
	case indicators.KindPlusDI, indicators.KindMinusDI, indicators.KindADX:
		return []indicators.IndicatorKind{indicators.KindPlusDI, indicators.KindMinusDI, indicators.KindADX}
	case indicators.KindDonchianUpper, indicators.KindDonchianMid, indicators.KindDonchianLower:
		return []indicators.IndicatorKind{indicators.KindDonchianUpper, indicators.KindDonchianMid, indicators.KindDonchianLower}
	case indicators.KindSupertrend, indicators.KindSupertrendDir:
		return []indicators.IndicatorKind{indicators.KindSupertrend, indicators.KindSupertrendDir}
	case indicators.KindKeltnerUpper, indicators.KindKeltnerMid, indicators.KindKeltnerLower:
		return []indicators.IndicatorKind{indicators.KindKeltnerUpper, indicators.KindKeltnerMid, indicators.KindKeltnerLower}
	default:
		return []indicators.IndicatorKind{kind}
	}
}

func computeFamily(
	spec indicators.FeatureSpec,
	tfData SharedTFData,
	scratch *WorkerScratch,
	needed map[indicators.IndicatorKind]*cacheEntry,
) (map[indicators.IndicatorKind]indicators.IndicatorResult, error) {
	n := len(tfData.Close)
	out := make(map[indicators.IndicatorKind]indicators.IndicatorResult, len(needed))

	allocOrScratch := func(k indicators.IndicatorKind, slot *[]float64) []float64 {
		if _, ok := needed[k]; ok {
			return make([]float64, n)
		}
		return ensureScratchBuf(slot, n)
	}

	switch spec.Kind {
	case indicators.KindClose:
		out[indicators.KindClose] = indicators.IndicatorResult{Values: tfData.Close, Offset: 0}
	case indicators.KindHigh:
		out[indicators.KindHigh] = indicators.IndicatorResult{Values: tfData.High, Offset: 0}
	case indicators.KindLow:
		out[indicators.KindLow] = indicators.IndicatorResult{Values: tfData.Low, Offset: 0}
	case indicators.KindVolume:
		out[indicators.KindVolume] = indicators.IndicatorResult{Values: tfData.Volume, Offset: 0}
	case indicators.KindVolumeSMA:
		out[indicators.KindVolumeSMA] = indicators.SMAInto(make([]float64, n), tfData.Volume, spec.Period)
	case indicators.KindVolumeRatio:
		out[indicators.KindVolumeRatio] = indicators.VolumeRatioInto(make([]float64, n), tfData.Volume, spec.Period)
	case indicators.KindVWAPRolling:
		out[indicators.KindVWAPRolling] = indicators.VWAPRollingInto(make([]float64, n), tfData.High, tfData.Low, tfData.Close, tfData.Volume, spec.Period)
	case indicators.KindVWAPSession:
		out[indicators.KindVWAPSession] = indicators.VWAPSessionInto(make([]float64, n), tfData.Timestamps, tfData.High, tfData.Low, tfData.Close, tfData.Volume, spec.Period)
	case indicators.KindOBV:
		out[indicators.KindOBV] = indicators.OBVInto(make([]float64, n), tfData.Close, tfData.Volume)
	case indicators.KindOBVEMA:
		out[indicators.KindOBVEMA] = indicators.OBVEMAInto(make([]float64, n), ensureScratchBuf(&scratch.S1, n), tfData.Close, tfData.Volume, spec.Period)
	case indicators.KindSMA:
		out[indicators.KindSMA] = indicators.SMAInto(make([]float64, n), tfData.Close, spec.Period)
	case indicators.KindWMA:
		out[indicators.KindWMA] = indicators.WMAInto(make([]float64, n), tfData.Close, spec.Period)
	case indicators.KindEMA:
		out[indicators.KindEMA] = indicators.EMAInto(make([]float64, n), tfData.Close, spec.Period)
	case indicators.KindRSI:
		out[indicators.KindRSI] = indicators.RSIInto(make([]float64, n), tfData.Close, spec.Period)
	case indicators.KindROC:
		out[indicators.KindROC] = indicators.ROCInto(make([]float64, n), tfData.Close, spec.Period)
	case indicators.KindWillR:
		out[indicators.KindWillR] = indicators.WilliamsRInto(make([]float64, n), tfData.High, tfData.Low, tfData.Close, spec.Period)
	case indicators.KindATR:
		out[indicators.KindATR] = indicators.ATRInto(make([]float64, n), tfData.High, tfData.Low, tfData.Close, spec.Period)
	case indicators.KindATRPct:
		out[indicators.KindATRPct] = indicators.ATRPctInto(make([]float64, n), tfData.High, tfData.Low, tfData.Close, spec.Period)
	case indicators.KindPSAR:
		out[indicators.KindPSAR] = indicators.ParabolicSARInto(make([]float64, n), tfData.High, tfData.Low, spec.Step, spec.MaxStep)

	case indicators.KindMACDLine, indicators.KindMACDSignal, indicators.KindMACDHist:
		dstLine := allocOrScratch(indicators.KindMACDLine, &scratch.S1)
		dstSig := allocOrScratch(indicators.KindMACDSignal, &scratch.S2)
		var dstHist []float64
		if _, ok := needed[indicators.KindMACDHist]; ok {
			dstHist = make([]float64, n)
		} else if _, ok := needed[indicators.KindMACDLine]; ok {
			dstHist = ensureScratchBuf(&scratch.S1, n)
		} else {
			dstHist = ensureScratchBuf(&scratch.S2, n)
		}
		res := indicators.MACDInto(dstLine, dstSig, dstHist, tfData.Close, spec.FastPeriod, spec.SlowPeriod, spec.SigPeriod)
		out[indicators.KindMACDLine] = res.Line
		out[indicators.KindMACDSignal] = res.Signal
		out[indicators.KindMACDHist] = res.Hist

	case indicators.KindBBUpper, indicators.KindBBMiddle, indicators.KindBBLower:
		dstUp := allocOrScratch(indicators.KindBBUpper, &scratch.S1)
		dstMid := allocOrScratch(indicators.KindBBMiddle, &scratch.S2)
		var dstLow []float64
		if _, ok := needed[indicators.KindBBLower]; ok {
			dstLow = make([]float64, n)
		} else if _, ok := needed[indicators.KindBBUpper]; ok {
			dstLow = ensureScratchBuf(&scratch.S1, n)
		} else {
			dstLow = ensureScratchBuf(&scratch.S2, n)
		}
		res := indicators.BollingerBandsInto(dstUp, dstMid, dstLow, tfData.Close, spec.Period, spec.Mult)
		out[indicators.KindBBUpper] = res.Upper
		out[indicators.KindBBMiddle] = res.Middle
		out[indicators.KindBBLower] = res.Lower

	case indicators.KindStochK, indicators.KindStochD:
		kSlow := spec.StochKSlow
		if kSlow <= 0 {
			kSlow = spec.Period
		}
		dPeriod := spec.StochDPeriod
		if dPeriod <= 0 {
			dPeriod = spec.Period
		}
		dstK := allocOrScratch(indicators.KindStochK, &scratch.S1)
		dstD := allocOrScratch(indicators.KindStochD, &scratch.S2)
		res := indicators.StochasticInto(dstK, dstD, tfData.High, tfData.Low, tfData.Close, spec.Period, kSlow, dPeriod)
		out[indicators.KindStochK] = res.K
		out[indicators.KindStochD] = res.D

	case indicators.KindPlusDI, indicators.KindMinusDI, indicators.KindADX:
		dstP := allocOrScratch(indicators.KindPlusDI, &scratch.S1)
		dstM := allocOrScratch(indicators.KindMinusDI, &scratch.S2)
		var dstA []float64
		if _, ok := needed[indicators.KindADX]; ok {
			dstA = make([]float64, n)
		} else if _, ok := needed[indicators.KindPlusDI]; ok {
			dstA = ensureScratchBuf(&scratch.S1, n)
		} else {
			dstA = ensureScratchBuf(&scratch.S2, n)
		}
		res := indicators.ADXInto(dstP, dstM, dstA, tfData.High, tfData.Low, tfData.Close, spec.Period)
		out[indicators.KindPlusDI] = res.PlusDI
		out[indicators.KindMinusDI] = res.MinusDI
		out[indicators.KindADX] = res.ADX

	case indicators.KindDonchianUpper, indicators.KindDonchianMid, indicators.KindDonchianLower:
		dstUp := allocOrScratch(indicators.KindDonchianUpper, &scratch.S1)
		dstMid := allocOrScratch(indicators.KindDonchianMid, &scratch.S2)
		var dstLow []float64
		if _, ok := needed[indicators.KindDonchianLower]; ok {
			dstLow = make([]float64, n)
		} else if _, ok := needed[indicators.KindDonchianUpper]; ok {
			dstLow = ensureScratchBuf(&scratch.S1, n)
		} else {
			dstLow = ensureScratchBuf(&scratch.S2, n)
		}
		res := indicators.DonchianChannelInto(dstUp, dstMid, dstLow, tfData.High, tfData.Low, spec.Period)
		out[indicators.KindDonchianUpper] = res.Upper
		out[indicators.KindDonchianMid] = res.Middle
		out[indicators.KindDonchianLower] = res.Lower

	case indicators.KindSupertrend, indicators.KindSupertrendDir:
		dstLine := allocOrScratch(indicators.KindSupertrend, &scratch.S1)
		dstDir := allocOrScratch(indicators.KindSupertrendDir, &scratch.S2)
		res := indicators.SupertrendInto(dstLine, dstDir, tfData.High, tfData.Low, tfData.Close, spec.Period, spec.Mult)
		out[indicators.KindSupertrend] = res.Line
		out[indicators.KindSupertrendDir] = res.Direction

	case indicators.KindKeltnerUpper, indicators.KindKeltnerMid, indicators.KindKeltnerLower:
		dstUp := allocOrScratch(indicators.KindKeltnerUpper, &scratch.S1)
		dstMid := allocOrScratch(indicators.KindKeltnerMid, &scratch.S2)
		var dstLow []float64
		if _, ok := needed[indicators.KindKeltnerLower]; ok {
			dstLow = make([]float64, n)
		} else if _, ok := needed[indicators.KindKeltnerUpper]; ok {
			dstLow = ensureScratchBuf(&scratch.S1, n)
		} else {
			dstLow = ensureScratchBuf(&scratch.S2, n)
		}
		res := indicators.KeltnerChannelInto(dstUp, dstMid, dstLow, tfData.High, tfData.Low, tfData.Close, spec.Period, spec.Mult)
		out[indicators.KindKeltnerUpper] = res.Upper
		out[indicators.KindKeltnerMid] = res.Middle
		out[indicators.KindKeltnerLower] = res.Lower

	default:
		return nil, fmt.Errorf("indicador no soportado en FeatureCache: '%s'", spec.Kind)
	}

	return out, nil
}
