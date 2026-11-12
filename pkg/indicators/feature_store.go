package indicators

import (
	"sr-aurum/pkg/domain"
)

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

type FeatureStore struct {
	series  map[domain.Timeframe][]domain.Candle
	specs   []FeatureSpec
	results map[string]IndicatorResult
}

func NewFeatureStore() *FeatureStore {
	return &FeatureStore{
		series:  make(map[domain.Timeframe][]domain.Candle),
		results: make(map[string]IndicatorResult),
	}
}

func (fs *FeatureStore) SetCandles(tf domain.Timeframe, candles []domain.Candle) {
	copied := make([]domain.Candle, len(candles))
	copy(copied, candles)
	fs.series[tf] = copied
}

func (fs *FeatureStore) ComputeBatch(specs []FeatureSpec) {
	fs.specs = specs

	for _, spec := range specs {
		var src []float64
		switch spec.Kind {
		case KindClose:
			src = make([]float64, len(fs.series[spec.Timeframe]))
			for i, c := range fs.series[spec.Timeframe] {
				src[i] = c.ClosePrice().ToFloat()
			}
		case KindHigh:
			src = make([]float64, len(fs.series[spec.Timeframe]))
			for i, c := range fs.series[spec.Timeframe] {
				src[i] = c.HighPrice().ToFloat()
			}
		case KindLow:
			src = make([]float64, len(fs.series[spec.Timeframe]))
			for i, c := range fs.series[spec.Timeframe] {
				src[i] = c.LowPrice().ToFloat()
			}
		default:
			// Para otros tipos, usamos el cierre
			src = make([]float64, len(fs.series[spec.Timeframe]))
			for i, c := range fs.series[spec.Timeframe] {
				src[i] = c.ClosePrice().ToFloat()
			}
		}

		var result IndicatorResult
		switch spec.Kind {
		case KindClose, KindHigh, KindLow:
			result = IndicatorResult{
				Values: src,
				Offset: 0,
			}
		case KindSMA:
			result = SMAInto(fs.results[spec.Name].Values, src, spec.Period)
		case KindWMA:
			result = WMAInto(fs.results[spec.Name].Values, src, spec.Period)
		case KindEMA:
			result = EMAInto(fs.results[spec.Name].Values, src, spec.Period)
		case KindRSI:
			result = RSIInto(fs.results[spec.Name].Values, src, spec.Period)
		case KindMACDLine:
			macd := MACDInto(
				fs.results[spec.Name].Values,
				nil,
				nil,
				src,
				spec.FastPeriod,
				spec.SlowPeriod,
				spec.SigPeriod,
			)
			result = macd.Line
		case KindMACDSignal:
			macd := MACDInto(
				nil,
				fs.results[spec.Name].Values,
				nil,
				src,
				spec.FastPeriod,
				spec.SlowPeriod,
				spec.SigPeriod,
			)
			result = macd.Signal
		case KindMACDHist:
			macd := MACDInto(
				nil,
				nil,
				fs.results[spec.Name].Values,
				src,
				spec.FastPeriod,
				spec.SlowPeriod,
				spec.SigPeriod,
			)
			result = macd.Hist
		case KindStochK:
			stoch := StochasticInto(
				fs.results[spec.Name].Values,
				nil,
				make([]float64, len(fs.series[spec.Timeframe])),
				make([]float64, len(fs.series[spec.Timeframe])),
				src,
				spec.Period,
				spec.Period,
				spec.Period,
			)
			result = stoch.K
		case KindStochD:
			stoch := StochasticInto(
				nil,
				fs.results[spec.Name].Values,
				make([]float64, len(fs.series[spec.Timeframe])),
				make([]float64, len(fs.series[spec.Timeframe])),
				src,
				spec.Period,
				spec.Period,
				spec.Period,
			)
			result = stoch.D
		case KindWillR:
			result = WilliamsRInto(
				fs.results[spec.Name].Values,
				make([]float64, len(fs.series[spec.Timeframe])),
				make([]float64, len(fs.series[spec.Timeframe])),
				src,
				spec.Period,
			)
		case KindATR:
			result = ATRInto(
				fs.results[spec.Name].Values,
				make([]float64, len(fs.series[spec.Timeframe])),
				make([]float64, len(fs.series[spec.Timeframe])),
				src,
				spec.Period,
			)
		case KindBBUpper:
			bb := BollingerBandsInto(
				fs.results[spec.Name].Values,
				nil,
				nil,
				src,
				spec.Period,
				spec.Mult,
			)
			result = bb.Upper
		case KindBBMiddle:
			bb := BollingerBandsInto(
				nil,
				fs.results[spec.Name].Values,
				nil,
				src,
				spec.Period,
				spec.Mult,
			)
			result = bb.Middle
		case KindBBLower:
			bb := BollingerBandsInto(
				nil,
				nil,
				fs.results[spec.Name].Values,
				src,
				spec.Period,
				spec.Mult,
			)
			result = bb.Lower
		case KindPlusDI:
			adx := ADXInto(
				fs.results[spec.Name].Values,
				nil,
				nil,
				make([]float64, len(fs.series[spec.Timeframe])),
				make([]float64, len(fs.series[spec.Timeframe])),
				src,
				spec.Period,
			)
			result = adx.PlusDI
		case KindMinusDI:
			adx := ADXInto(
				nil,
				fs.results[spec.Name].Values,
				nil,
				make([]float64, len(fs.series[spec.Timeframe])),
				make([]float64, len(fs.series[spec.Timeframe])),
				src,
				spec.Period,
			)
			result = adx.MinusDI
		case KindADX:
			adx := ADXInto(
				nil,
				nil,
				fs.results[spec.Name].Values,
				make([]float64, len(fs.series[spec.Timeframe])),
				make([]float64, len(fs.series[spec.Timeframe])),
				src,
				spec.Period,
			)
			result = adx.ADX
		case KindPSAR:
			result = ParabolicSARInto(
				fs.results[spec.Name].Values,
				make([]float64, len(fs.series[spec.Timeframe])),
				make([]float64, len(fs.series[spec.Timeframe])),
				spec.Step,
				spec.MaxStep,
			)
		default:
			// No implementado
			result = IndicatorResult{Values: fs.results[spec.Name].Values[:0], Offset: 0}
		}
		fs.results[spec.Name] = result
	}
}

func (fs *FeatureStore) Get(name string) (IndicatorResult, bool) {
	res, ok := fs.results[name]
	return res, ok
}

func (fs *FeatureStore) Append(tf domain.Timeframe, candle domain.Candle) {
	fs.series[tf] = append(fs.series[tf], candle)

	for _, spec := range fs.specs {
		if spec.Timeframe != tf {
			continue
		}
		var src []float64
		switch spec.Kind {
		case KindClose:
			src = make([]float64, len(fs.series[spec.Timeframe]))
			for i, c := range fs.series[spec.Timeframe] {
				src[i] = c.ClosePrice().ToFloat()
			}
		case KindHigh:
			src = make([]float64, len(fs.series[spec.Timeframe]))
			for i, c := range fs.series[spec.Timeframe] {
				src[i] = c.HighPrice().ToFloat()
			}
		case KindLow:
			src = make([]float64, len(fs.series[spec.Timeframe]))
			for i, c := range fs.series[spec.Timeframe] {
				src[i] = c.LowPrice().ToFloat()
			}
		default:
			// Para otros tipos, usamos el cierre
			src = make([]float64, len(fs.series[spec.Timeframe]))
			for i, c := range fs.series[spec.Timeframe] {
				src[i] = c.ClosePrice().ToFloat()
			}
		}

		var result IndicatorResult
		switch spec.Kind {
		case KindClose, KindHigh, KindLow:
			result = IndicatorResult{
				Values: src,
				Offset: 0,
			}
		case KindSMA:
			result = SMAInto(fs.results[spec.Name].Values, src, spec.Period)
		case KindWMA:
			result = WMAInto(fs.results[spec.Name].Values, src, spec.Period)
		case KindEMA:
			result = EMAInto(fs.results[spec.Name].Values, src, spec.Period)
		case KindRSI:
			result = RSIInto(fs.results[spec.Name].Values, src, spec.Period)
		case KindMACDLine:
			macd := MACDInto(
				fs.results[spec.Name].Values,
				nil,
				nil,
				src,
				spec.FastPeriod,
				spec.SlowPeriod,
				spec.SigPeriod,
			)
			result = macd.Line
		case KindMACDSignal:
			macd := MACDInto(
				nil,
				fs.results[spec.Name].Values,
				nil,
				src,
				spec.FastPeriod,
				spec.SlowPeriod,
				spec.SigPeriod,
			)
			result = macd.Signal
		case KindMACDHist:
			macd := MACDInto(
				nil,
				nil,
				fs.results[spec.Name].Values,
				src,
				spec.FastPeriod,
				spec.SlowPeriod,
				spec.SigPeriod,
			)
			result = macd.Hist
		case KindStochK:
			stoch := StochasticInto(
				fs.results[spec.Name].Values,
				nil,
				make([]float64, len(fs.series[spec.Timeframe])),
				make([]float64, len(fs.series[spec.Timeframe])),
				src,
				spec.Period,
				spec.Period,
				spec.Period,
			)
			result = stoch.K
		case KindStochD:
			stoch := StochasticInto(
				nil,
				fs.results[spec.Name].Values,
				make([]float64, len(fs.series[spec.Timeframe])),
				make([]float64, len(fs.series[spec.Timeframe])),
				src,
				spec.Period,
				spec.Period,
				spec.Period,
			)
			result = stoch.D
		case KindWillR:
			result = WilliamsRInto(
				fs.results[spec.Name].Values,
				make([]float64, len(fs.series[spec.Timeframe])),
				make([]float64, len(fs.series[spec.Timeframe])),
				src,
				spec.Period,
			)
		case KindATR:
			result = ATRInto(
				fs.results[spec.Name].Values,
				make([]float64, len(fs.series[spec.Timeframe])),
				make([]float64, len(fs.series[spec.Timeframe])),
				src,
				spec.Period,
			)
		case KindBBUpper:
			bb := BollingerBandsInto(
				fs.results[spec.Name].Values,
				nil,
				nil,
				src,
				spec.Period,
				spec.Mult,
			)
			result = bb.Upper
		case KindBBMiddle:
			bb := BollingerBandsInto(
				nil,
				fs.results[spec.Name].Values,
				nil,
				src,
				spec.Period,
				spec.Mult,
			)
			result = bb.Middle
		case KindBBLower:
			bb := BollingerBandsInto(
				nil,
				nil,
				fs.results[spec.Name].Values,
				src,
				spec.Period,
				spec.Mult,
			)
			result = bb.Lower
		case KindPlusDI:
			adx := ADXInto(
				fs.results[spec.Name].Values,
				nil,
				nil,
				make([]float64, len(fs.series[spec.Timeframe])),
				make([]float64, len(fs.series[spec.Timeframe])),
				src,
				spec.Period,
			)
			result = adx.PlusDI
		case KindMinusDI:
			adx := ADXInto(
				nil,
				fs.results[spec.Name].Values,
				nil,
				make([]float64, len(fs.series[spec.Timeframe])),
				make([]float64, len(fs.series[spec.Timeframe])),
				src,
				spec.Period,
			)
			result = adx.MinusDI
		case KindADX:
			adx := ADXInto(
				nil,
				nil,
				fs.results[spec.Name].Values,
				make([]float64, len(fs.series[spec.Timeframe])),
				make([]float64, len(fs.series[spec.Timeframe])),
				src,
				spec.Period,
			)
			result = adx.ADX
		case KindPSAR:
			result = ParabolicSARInto(
				fs.results[spec.Name].Values,
				make([]float64, len(fs.series[spec.Timeframe])),
				make([]float64, len(fs.series[spec.Timeframe])),
				spec.Step,
				spec.MaxStep,
			)
		default:
			// No implementado
			result = IndicatorResult{Values: fs.results[spec.Name].Values[:0], Offset: 0}
		}
		fs.results[spec.Name] = result
	}
}
