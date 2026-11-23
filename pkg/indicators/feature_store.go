package indicators

import (
	"sr-aurum/pkg/domain"
)

// IndicatorKind identifica el tipo de indicador o serie de precio calculable por FeatureStore.
type IndicatorKind string

// Catálogo de indicadores y series base soportados por FeatureStore.
const (
	KindClose         IndicatorKind = "CLOSE"
	KindHigh          IndicatorKind = "HIGH"
	KindLow           IndicatorKind = "LOW"
	KindSMA           IndicatorKind = "SMA"
	KindWMA           IndicatorKind = "WMA"
	KindEMA           IndicatorKind = "EMA"
	KindRSI           IndicatorKind = "RSI"
	KindMACDLine      IndicatorKind = "MACD_LINE"
	KindMACDSignal    IndicatorKind = "MACD_SIGNAL"
	KindMACDHist      IndicatorKind = "MACD_HIST"
	KindStochK        IndicatorKind = "STOCH_K"
	KindStochD        IndicatorKind = "STOCH_D"
	KindWillR         IndicatorKind = "WILLR"
	KindATR           IndicatorKind = "ATR"
	KindBBUpper       IndicatorKind = "BB_UPPER"
	KindBBMiddle      IndicatorKind = "BB_MIDDLE"
	KindBBLower       IndicatorKind = "BB_LOWER"
	KindPlusDI        IndicatorKind = "PLUS_DI"
	KindMinusDI       IndicatorKind = "MINUS_DI"
	KindADX           IndicatorKind = "ADX"
	KindPSAR          IndicatorKind = "PSAR"
	KindDonchianUpper IndicatorKind = "DONCHIAN_UPPER"
	KindDonchianMid   IndicatorKind = "DONCHIAN_MID"
	KindDonchianLower IndicatorKind = "DONCHIAN_LOWER"
	KindSupertrend    IndicatorKind = "SUPERTREND"
	KindSupertrendDir IndicatorKind = "SUPERTREND_DIR"
	KindVolume        IndicatorKind = "VOLUME"
	KindVolumeSMA     IndicatorKind = "VOLUME_SMA"
	KindVolumeRatio   IndicatorKind = "VOLUME_RATIO"
	KindATRPct        IndicatorKind = "ATR_PCT"
	KindKeltnerUpper  IndicatorKind = "KELTNER_UPPER"
	KindKeltnerMid    IndicatorKind = "KELTNER_MID"
	KindKeltnerLower  IndicatorKind = "KELTNER_LOWER"
	KindVWAPRolling   IndicatorKind = "VWAP_ROLLING"
	KindVWAPSession   IndicatorKind = "VWAP_SESSION"
	KindROC           IndicatorKind = "ROC"
	KindOBV           IndicatorKind = "OBV"
	KindOBVEMA        IndicatorKind = "OBV_EMA"
)

// FeatureSpec define la configuración de una feature nombrada sobre un timeframe específico.
type FeatureSpec struct {
	Name         string
	Timeframe    domain.Timeframe
	Kind         IndicatorKind
	Period       int
	StochKSlow   int
	StochDPeriod int
	FastPeriod   int
	SlowPeriod   int
	SigPeriod    int
	Mult         float64
	Step         float64
	MaxStep      float64
}

type tfBuffers struct {
	timestamps []int64
	high       []float64
	low        []float64
	close      []float64
	volume     []float64
	scratch1   []float64
	scratch2   []float64
}

// FeatureStore mantiene series de velas multi-timeframe, buffers OHLC reutilizables y resultados precomputados
// garantizando 0 alocaciones en Append cuando se prealoca capacidad con Reserve.
type FeatureStore struct {
	series  map[domain.Timeframe][]domain.Candle
	buffers map[domain.Timeframe]*tfBuffers
	specs   []FeatureSpec
	results map[string]IndicatorResult
}

// NewFeatureStore inicializa un FeatureStore vacío listo para registrar series e indicadores.
func NewFeatureStore() *FeatureStore {
	return &FeatureStore{
		series:  make(map[domain.Timeframe][]domain.Candle),
		buffers: make(map[domain.Timeframe]*tfBuffers),
		results: make(map[string]IndicatorResult),
	}
}

func ensureFloatBuf(buf []float64, n, extraCap int) []float64 {
	if cap(buf) >= n {
		return buf[:n]
	}
	targetCap := n + extraCap
	if targetCap < cap(buf)*2 {
		targetCap = cap(buf) * 2
	}
	if targetCap < 64 {
		targetCap = 64
	}
	if targetCap < n {
		targetCap = n
	}
	return make([]float64, n, targetCap)
}

func ensureInt64Buf(buf []int64, n, extraCap int) []int64 {
	if cap(buf) >= n {
		return buf[:n]
	}
	targetCap := n + extraCap
	if targetCap < cap(buf)*2 {
		targetCap = cap(buf) * 2
	}
	if targetCap < 64 {
		targetCap = 64
	}
	if targetCap < n {
		targetCap = n
	}
	return make([]int64, n, targetCap)
}

func (fs *FeatureStore) getOrCreateBuffers(tf domain.Timeframe) *tfBuffers {
	buf, ok := fs.buffers[tf]
	if !ok {
		buf = &tfBuffers{}
		fs.buffers[tf] = buf
	}
	return buf
}

// Reserve prealoca capacidad para series, buffers OHLC y resultados de cada spec del timeframe
// garantizando 0 allocs/op durante Append en el hot-path.
func (fs *FeatureStore) Reserve(tf domain.Timeframe, capacity int) {
	if capacity <= 0 {
		return
	}
	cur := fs.series[tf]
	if cap(cur) < capacity {
		grown := make([]domain.Candle, len(cur), capacity)
		copy(grown, cur)
		fs.series[tf] = grown
	}
	buf := fs.getOrCreateBuffers(tf)
	if cap(buf.timestamps) < capacity {
		nt := make([]int64, len(buf.timestamps), capacity)
		copy(nt, buf.timestamps)
		buf.timestamps = nt
	}
	if cap(buf.high) < capacity {
		nh := make([]float64, len(buf.high), capacity)
		copy(nh, buf.high)
		buf.high = nh
	}
	if cap(buf.low) < capacity {
		nl := make([]float64, len(buf.low), capacity)
		copy(nl, buf.low)
		buf.low = nl
	}
	if cap(buf.close) < capacity {
		nc := make([]float64, len(buf.close), capacity)
		copy(nc, buf.close)
		buf.close = nc
	}
	if cap(buf.volume) < capacity {
		nv := make([]float64, len(buf.volume), capacity)
		copy(nv, buf.volume)
		buf.volume = nv
	}
	if cap(buf.scratch1) < capacity {
		buf.scratch1 = make([]float64, len(buf.scratch1), capacity)
	}
	if cap(buf.scratch2) < capacity {
		buf.scratch2 = make([]float64, len(buf.scratch2), capacity)
	}
	for _, spec := range fs.specs {
		if spec.Timeframe != tf {
			continue
		}
		res := fs.results[spec.Name]
		if cap(res.Values) < capacity {
			nr := make([]float64, len(res.Values), capacity)
			copy(nr, res.Values)
			res.Values = nr
			fs.results[spec.Name] = res
		}
	}
}

// SetCandles carga una serie histórica de velas para un timeframe y sincroniza sus buffers H/L/C.
func (fs *FeatureStore) SetCandles(tf domain.Timeframe, candles []domain.Candle) {
	cur := fs.series[tf]
	if cap(cur) >= len(candles) {
		cur = cur[:len(candles)]
	} else {
		cur = make([]domain.Candle, len(candles))
	}
	copy(cur, candles)
	fs.series[tf] = cur
	fs.syncTimeframeOHLC(tf)
}

func (fs *FeatureStore) syncTimeframeOHLC(tf domain.Timeframe) *tfBuffers {
	candles := fs.series[tf]
	n := len(candles)
	buf := fs.getOrCreateBuffers(tf)
	buf.timestamps = ensureInt64Buf(buf.timestamps, n, 0)
	buf.high = ensureFloatBuf(buf.high, n, 0)
	buf.low = ensureFloatBuf(buf.low, n, 0)
	buf.close = ensureFloatBuf(buf.close, n, 0)
	buf.volume = ensureFloatBuf(buf.volume, n, 0)
	buf.scratch1 = ensureFloatBuf(buf.scratch1, n, 0)
	buf.scratch2 = ensureFloatBuf(buf.scratch2, n, 0)
	for i, c := range candles {
		buf.timestamps[i] = int64(c.Timestamp)
		buf.high[i] = c.HighPrice().ToFloat()
		buf.low[i] = c.LowPrice().ToFloat()
		buf.close[i] = c.ClosePrice().ToFloat()
		buf.volume[i] = c.Volume.ToFloat()
	}
	return buf
}

// ComputeBatch calcula todas las features especificadas reutilizando buffers OHLC y scratch por timeframe.
func (fs *FeatureStore) ComputeBatch(specs []FeatureSpec) {
	fs.specs = specs

	// Asegurar buffers OHLC actualizados una sola vez por timeframe presente en specs
	var syncedTFs [16]domain.Timeframe
	syncedCount := 0
	for _, spec := range specs {
		seen := false
		for i := 0; i < syncedCount; i++ {
			if syncedTFs[i] == spec.Timeframe {
				seen = true
				break
			}
		}
		if !seen {
			fs.syncTimeframeOHLC(spec.Timeframe)
			if syncedCount < len(syncedTFs) {
				syncedTFs[syncedCount] = spec.Timeframe
				syncedCount++
			}
		}
	}

	for _, spec := range specs {
		buf := fs.buffers[spec.Timeframe]
		if buf == nil {
			buf = fs.syncTimeframeOHLC(spec.Timeframe)
		}
		fs.computeSpec(spec, buf)
	}
}

// Get retorna el IndicatorResult calculado para la feature name y si existe en el store.
func (fs *FeatureStore) Get(name string) (IndicatorResult, bool) {
	res, ok := fs.results[name]
	return res, ok
}

// Append agrega una vela cerrada al timeframe indicado y recalcula únicamente sus specs asociadas (0 allocs con Reserve).
func (fs *FeatureStore) Append(tf domain.Timeframe, candle domain.Candle) {
	candles := append(fs.series[tf], candle)
	fs.series[tf] = candles
	n := len(candles)

	buf := fs.getOrCreateBuffers(tf)
	if len(buf.close) == n-1 && len(buf.high) == n-1 && len(buf.low) == n-1 && len(buf.volume) == n-1 && len(buf.timestamps) == n-1 {
		buf.timestamps = append(buf.timestamps, int64(candle.Timestamp))
		buf.high = append(buf.high, candle.HighPrice().ToFloat())
		buf.low = append(buf.low, candle.LowPrice().ToFloat())
		buf.close = append(buf.close, candle.ClosePrice().ToFloat())
		buf.volume = append(buf.volume, candle.Volume.ToFloat())
		buf.scratch1 = ensureFloatBuf(buf.scratch1, n, n)
		buf.scratch2 = ensureFloatBuf(buf.scratch2, n, n)
	} else {
		buf = fs.syncTimeframeOHLC(tf)
	}

	for _, spec := range fs.specs {
		if spec.Timeframe != tf {
			continue
		}
		fs.computeSpec(spec, buf)
	}
}

func (fs *FeatureStore) computeSpec(spec FeatureSpec, buf *tfBuffers) {
	n := len(buf.close)
	dst := fs.results[spec.Name].Values
	if cap(dst) < n {
		dst = ensureFloatBuf(dst, n, n)
	}

	var result IndicatorResult
	switch spec.Kind {
	case KindClose:
		out := PrepareBuffer(dst, n, 0)
		copy(out, buf.close)
		result = IndicatorResult{Values: out, Offset: 0}
	case KindHigh:
		out := PrepareBuffer(dst, n, 0)
		copy(out, buf.high)
		result = IndicatorResult{Values: out, Offset: 0}
	case KindLow:
		out := PrepareBuffer(dst, n, 0)
		copy(out, buf.low)
		result = IndicatorResult{Values: out, Offset: 0}
	case KindSMA:
		result = SMAInto(dst, buf.close, spec.Period)
	case KindWMA:
		result = WMAInto(dst, buf.close, spec.Period)
	case KindEMA:
		result = EMAInto(dst, buf.close, spec.Period)
	case KindRSI:
		result = RSIInto(dst, buf.close, spec.Period)
	case KindMACDLine:
		macd := MACDInto(dst, buf.scratch1, buf.scratch2, buf.close, spec.FastPeriod, spec.SlowPeriod, spec.SigPeriod)
		result = macd.Line
	case KindMACDSignal:
		macd := MACDInto(buf.scratch1, dst, buf.scratch2, buf.close, spec.FastPeriod, spec.SlowPeriod, spec.SigPeriod)
		result = macd.Signal
	case KindMACDHist:
		macd := MACDInto(buf.scratch1, buf.scratch2, dst, buf.close, spec.FastPeriod, spec.SlowPeriod, spec.SigPeriod)
		result = macd.Hist
	case KindStochK:
		kSlow := spec.StochKSlow
		if kSlow <= 0 {
			kSlow = spec.Period
		}
		dPeriod := spec.StochDPeriod
		if dPeriod <= 0 {
			dPeriod = spec.Period
		}
		stoch := StochasticInto(dst, buf.scratch1, buf.high, buf.low, buf.close, spec.Period, kSlow, dPeriod)
		result = stoch.K
	case KindStochD:
		kSlow := spec.StochKSlow
		if kSlow <= 0 {
			kSlow = spec.Period
		}
		dPeriod := spec.StochDPeriod
		if dPeriod <= 0 {
			dPeriod = spec.Period
		}
		stoch := StochasticInto(buf.scratch1, dst, buf.high, buf.low, buf.close, spec.Period, kSlow, dPeriod)
		result = stoch.D
	case KindWillR:
		result = WilliamsRInto(dst, buf.high, buf.low, buf.close, spec.Period)
	case KindATR:
		result = ATRInto(dst, buf.high, buf.low, buf.close, spec.Period)
	case KindBBUpper:
		bb := BollingerBandsInto(dst, buf.scratch1, buf.scratch2, buf.close, spec.Period, spec.Mult)
		result = bb.Upper
	case KindBBMiddle:
		bb := BollingerBandsInto(buf.scratch1, dst, buf.scratch2, buf.close, spec.Period, spec.Mult)
		result = bb.Middle
	case KindBBLower:
		bb := BollingerBandsInto(buf.scratch1, buf.scratch2, dst, buf.close, spec.Period, spec.Mult)
		result = bb.Lower
	case KindPlusDI:
		adx := ADXInto(dst, buf.scratch1, buf.scratch2, buf.high, buf.low, buf.close, spec.Period)
		result = adx.PlusDI
	case KindMinusDI:
		adx := ADXInto(buf.scratch1, dst, buf.scratch2, buf.high, buf.low, buf.close, spec.Period)
		result = adx.MinusDI
	case KindADX:
		adx := ADXInto(buf.scratch1, buf.scratch2, dst, buf.high, buf.low, buf.close, spec.Period)
		result = adx.ADX
	case KindPSAR:
		result = ParabolicSARInto(dst, buf.high, buf.low, spec.Step, spec.MaxStep)
	case KindDonchianUpper:
		dc := DonchianChannelInto(dst, buf.scratch1, buf.scratch2, buf.high, buf.low, spec.Period)
		result = dc.Upper
	case KindDonchianMid:
		dc := DonchianChannelInto(buf.scratch1, dst, buf.scratch2, buf.high, buf.low, spec.Period)
		result = dc.Middle
	case KindDonchianLower:
		dc := DonchianChannelInto(buf.scratch1, buf.scratch2, dst, buf.high, buf.low, spec.Period)
		result = dc.Lower
	case KindSupertrend:
		st := SupertrendInto(dst, buf.scratch1, buf.high, buf.low, buf.close, spec.Period, spec.Mult)
		result = st.Line
	case KindSupertrendDir:
		st := SupertrendInto(buf.scratch1, dst, buf.high, buf.low, buf.close, spec.Period, spec.Mult)
		result = st.Direction
	case KindVolume:
		out := PrepareBuffer(dst, n, 0)
		copy(out, buf.volume)
		result = IndicatorResult{Values: out, Offset: 0}
	case KindVolumeSMA:
		result = SMAInto(dst, buf.volume, spec.Period)
	case KindVolumeRatio:
		result = VolumeRatioInto(dst, buf.volume, spec.Period)
	case KindATRPct:
		result = ATRPctInto(dst, buf.high, buf.low, buf.close, spec.Period)
	case KindKeltnerUpper:
		kc := KeltnerChannelInto(dst, buf.scratch1, buf.scratch2, buf.high, buf.low, buf.close, spec.Period, spec.Mult)
		result = kc.Upper
	case KindKeltnerMid:
		kc := KeltnerChannelInto(buf.scratch1, dst, buf.scratch2, buf.high, buf.low, buf.close, spec.Period, spec.Mult)
		result = kc.Middle
	case KindKeltnerLower:
		kc := KeltnerChannelInto(buf.scratch1, buf.scratch2, dst, buf.high, buf.low, buf.close, spec.Period, spec.Mult)
		result = kc.Lower
	case KindVWAPRolling:
		result = VWAPRollingInto(dst, buf.high, buf.low, buf.close, buf.volume, spec.Period)
	case KindVWAPSession:
		result = VWAPSessionInto(dst, buf.timestamps, buf.high, buf.low, buf.close, buf.volume, spec.Period)
	case KindROC:
		result = ROCInto(dst, buf.close, spec.Period)
	case KindOBV:
		result = OBVInto(dst, buf.close, buf.volume)
	case KindOBVEMA:
		result = OBVEMAInto(dst, buf.scratch1, buf.close, buf.volume, spec.Period)
	default:
		result = IndicatorResult{Values: dst[:0], Offset: 0}
	}
	fs.results[spec.Name] = result
}
