package indicators

import (
	"encoding/json"
	"math"
	"os"
	"path/filepath"
	"testing"

	"sr-aurum/pkg/domain"
)

type talibGoldenFile struct {
	TALibVersion string               `json:"talib_version"`
	Datasets     []talibGoldenDataset `json:"datasets"`
}

type talibGoldenDataset struct {
	Name       string                `json:"name"`
	IsRealDB   bool                  `json:"is_real_db"`
	Timestamps []int64               `json:"timestamps"`
	OpenRaw    []int64               `json:"open_raw"`
	HighRaw    []int64               `json:"high_raw"`
	LowRaw     []int64               `json:"low_raw"`
	CloseRaw   []int64               `json:"close_raw"`
	VolumeRaw  []int64               `json:"volume_raw"`
	High       []float64             `json:"high"`
	Low        []float64             `json:"low"`
	Close      []float64             `json:"close"`
	Outputs    map[string][]*float64 `json:"outputs"`
	FirstValid map[string]int        `json:"first_valid"`
}

func loadTALibGolden(t *testing.T) talibGoldenFile {
	t.Helper()
	path := filepath.Join("testdata", "talib_golden.json")
	raw, err := os.ReadFile(path)
	if err != nil {
		t.Fatalf("no se pudo leer %s: %v", path, err)
	}
	var gf talibGoldenFile
	if err := json.Unmarshal(raw, &gf); err != nil {
		t.Fatalf("json invalido en %s: %v", path, err)
	}
	return gf
}

func toNaNFloats(src []*float64) []float64 {
	out := make([]float64, len(src))
	for i, p := range src {
		if p == nil {
			out[i] = math.NaN()
		} else {
			out[i] = *p
		}
	}
	return out
}

func isFlatWindow(high, low []float64, end, period int) bool {
	if end < period-1 {
		return false
	}
	hh := high[end]
	ll := low[end]
	for j := end - period + 1; j < end; j++ {
		if high[j] > hh {
			hh = high[j]
		}
		if low[j] < ll {
			ll = low[j]
		}
	}
	return hh == ll
}

func hasAnyFlatWindow(high, low []float64, fromEnd, toEnd, period int) bool {
	for idx := fromEnd; idx <= toEnd; idx++ {
		if idx >= period-1 && isFlatWindow(high, low, idx, period) {
			return true
		}
	}
	return false
}

func allFlatWindows(high, low []float64, fromEnd, toEnd, period int) bool {
	for idx := fromEnd; idx <= toEnd; idx++ {
		if !isFlatWindow(high, low, idx, period) {
			return false
		}
	}
	return true
}

func assertSeriesParityTALib(t *testing.T, ds talibGoldenDataset, key string, res IndicatorResult, relTol float64) {
	t.Helper()
	ref := toNaNFloats(ds.Outputs[key])
	refFV := ds.FirstValid[key]
	got := res.Values

	if len(got) != len(ref) {
		t.Fatalf("[%s] %s len=%d want=%d", ds.Name, key, len(got), len(ref))
	}

	// stoch_k tiene Offset=15 por FASE_2_BACKTEST_DISENO.md (kPeriod+kSlow-2), mientras TA-Lib paddea [15..16] a NaN para alinear con slowd[17].
	if key == "stoch_k" {
		if res.Offset != 15 {
			t.Fatalf("[%s] stoch_k Offset=%d want=15", ds.Name, res.Offset)
		}
	} else if refFV < len(ref) && res.Offset != refFV {
		t.Fatalf("[%s] %s Offset=%d want=%d (TA-Lib first_valid)", ds.Name, key, res.Offset, refFV)
	}

	maxAbs := 0.0
	maxRel := 0.0

	for i := 0; i < len(ref); i++ {
		// Convención documentada en FASE_2_BACKTEST_DISENO.md: Stoch/Williams%R en rango plano -> 50.0 / -50.0.
		if key == "stoch_k" {
			if i < 15 {
				if !math.IsNaN(got[i]) {
					t.Fatalf("[%s] stoch_k[%d]=%v want=NaN", ds.Name, i, got[i])
				}
				continue
			}
			if allFlatWindows(ds.High, ds.Low, i-2, i, 14) {
				if !almostEqual(got[i], 50.0, 1e-12) {
					t.Fatalf("[%s] stoch_k[%d] en ventana plana = %v want=50.0", ds.Name, i, got[i])
				}
				continue
			}
			if hasAnyFlatWindow(ds.High, ds.Low, i-2, i, 14) {
				if math.IsNaN(got[i]) {
					t.Fatalf("[%s] stoch_k[%d] es NaN inesperado", ds.Name, i)
				}
				continue
			}
			if i < 17 {
				// TA-Lib deja [15..16] en NaN; Go emite valor válido desde i=15.
				if math.IsNaN(got[i]) {
					t.Fatalf("[%s] stoch_k[%d] es NaN inesperado", ds.Name, i)
				}
				continue
			}
		}

		if key == "stoch_d" && i >= 17 {
			// slowd promedia fastK sobre ventana efectiva [i-4..i]; si alguna barra tuvo hh==ll, Go usa 50.0 vs 0.0 en TA-Lib.
			if allFlatWindows(ds.High, ds.Low, i-4, i, 14) {
				if !almostEqual(got[i], 50.0, 1e-12) {
					t.Fatalf("[%s] stoch_d[%d] en ventana plana = %v want=50.0", ds.Name, i, got[i])
				}
				continue
			}
			if hasAnyFlatWindow(ds.High, ds.Low, i-4, i, 14) {
				if math.IsNaN(got[i]) {
					t.Fatalf("[%s] stoch_d[%d] es NaN inesperado", ds.Name, i)
				}
				continue
			}
		}

		if key == "willr14" && i >= 13 && isFlatWindow(ds.High, ds.Low, i, 14) {
			if !almostEqual(got[i], -50.0, 1e-12) {
				t.Fatalf("[%s] willr14[%d] en ventana plana = %v want=-50.0", ds.Name, i, got[i])
			}
			continue
		}

		gNaN := math.IsNaN(got[i])
		rNaN := math.IsNaN(ref[i])
		if gNaN != rNaN {
			t.Fatalf("[%s] %s[%d] NaN mismatch: got=%v ref=%v", ds.Name, key, i, got[i], ref[i])
		}
		if gNaN {
			continue
		}

		diff := math.Abs(got[i] - ref[i])
		rel := diff
		if math.Abs(ref[i]) > 1.0 {
			rel = diff / math.Abs(ref[i])
		}
		if diff > maxAbs {
			maxAbs = diff
		}
		if rel > maxRel {
			maxRel = rel
		}
		if rel > relTol {
			t.Fatalf("[%s] %s[%d] diverge: got=%.12f ref=%.12f abs=%.3e rel=%.3e (tol=%.3e)",
				ds.Name, key, i, got[i], ref[i], diff, rel, relTol)
		}
	}

	_ = maxAbs
	_ = maxRel
}

// TestTALibGoldenParity valida los 11 indicadores contra salidas congeladas de TA-Lib 0.8.1
// sobre series reales de BTCUSDT (1h, 15m, 1m) y 10 casos borde sintéticos.
func TestTALibGoldenParity(t *testing.T) {
	gf := loadTALibGolden(t)
	if len(gf.Datasets) == 0 {
		t.Fatal("talib_golden.json no contiene datasets")
	}

	const relTol = 1e-11

	for _, ds := range gf.Datasets {
		t.Run(ds.Name, func(t *testing.T) {
			sma := SMA(ds.Close, 20)
			wma := WMA(ds.Close, 20)
			ema := EMA(ds.Close, 21)
			rsi := RSI(ds.Close, 14)
			macd := MACD(ds.Close, 12, 26, 9) // EMA(12)-EMA(26) según meta.json y FASE_2_BACKTEST_DISENO.md
			stoch := Stochastic(ds.High, ds.Low, ds.Close, 14, 3, 3)
			willr := WilliamsR(ds.High, ds.Low, ds.Close, 14)
			atr := ATR(ds.High, ds.Low, ds.Close, 14)
			bb := BollingerBands(ds.Close, 20, 2.0)
			adx := ADX(ds.High, ds.Low, ds.Close, 14)
			psar := ParabolicSAR(ds.High, ds.Low, 0.02, 0.2)

			checks := []struct {
				key string
				res IndicatorResult
			}{
				{"sma20", sma},
				{"wma20", wma},
				{"ema21", ema},
				{"rsi14", rsi},
				{"macd_line", macd.Line},
				{"macd_signal", macd.Signal},
				{"macd_hist", macd.Hist},
				{"stoch_k", stoch.K},
				{"stoch_d", stoch.D},
				{"willr14", willr},
				{"atr14", atr},
				{"bb_upper", bb.Upper},
				{"bb_middle", bb.Middle},
				{"bb_lower", bb.Lower},
				{"plus_di", adx.PlusDI},
				{"minus_di", adx.MinusDI},
				{"adx14", adx.ADX},
				{"psar", psar},
			}

			for _, chk := range checks {
				assertSeriesParityTALib(t, ds, chk.key, chk.res, relTol)
			}
		})
	}
}

// TestFeatureStoreTALibParity verifica que FeatureStore (ComputeBatch + Append incremental 0-alloc)
// produce resultados idénticos a TA-Lib 0.8.1 sobre velas reales de data/market.db.
func TestFeatureStoreTALibParity(t *testing.T) {
	gf := loadTALibGolden(t)
	const relTol = 1e-11

	for _, ds := range gf.Datasets {
		if !ds.IsRealDB {
			continue
		}
		t.Run(ds.Name, func(t *testing.T) {
			candles := make([]domain.Candle, len(ds.Timestamps))
			for i := range ds.Timestamps {
				candles[i] = domain.Candle{
					Timestamp: domain.Timestamp(ds.Timestamps[i]),
					Open:      domain.Price(ds.OpenRaw[i]),
					High:      domain.Price(ds.HighRaw[i]),
					Low:       domain.Price(ds.LowRaw[i]),
					Close:     domain.Price(ds.CloseRaw[i]),
					Volume:    domain.Qty(ds.VolumeRaw[i]),
				}
			}

			split := len(candles) - 25
			fs := NewFeatureStore()
			fs.SetCandles(domain.TF1h, candles[:split])

			specs := []FeatureSpec{
				{Name: "sma20", Timeframe: domain.TF1h, Kind: KindSMA, Period: 20},
				{Name: "wma20", Timeframe: domain.TF1h, Kind: KindWMA, Period: 20},
				{Name: "ema21", Timeframe: domain.TF1h, Kind: KindEMA, Period: 21},
				{Name: "rsi14", Timeframe: domain.TF1h, Kind: KindRSI, Period: 14},
				{Name: "macd_line", Timeframe: domain.TF1h, Kind: KindMACDLine, FastPeriod: 12, SlowPeriod: 26, SigPeriod: 9},
				{Name: "macd_signal", Timeframe: domain.TF1h, Kind: KindMACDSignal, FastPeriod: 12, SlowPeriod: 26, SigPeriod: 9},
				{Name: "macd_hist", Timeframe: domain.TF1h, Kind: KindMACDHist, FastPeriod: 12, SlowPeriod: 26, SigPeriod: 9},
				{Name: "stoch_k", Timeframe: domain.TF1h, Kind: KindStochK, Period: 14, StochKSlow: 3, StochDPeriod: 3},
				{Name: "stoch_d", Timeframe: domain.TF1h, Kind: KindStochD, Period: 14, StochKSlow: 3, StochDPeriod: 3},
				{Name: "willr14", Timeframe: domain.TF1h, Kind: KindWillR, Period: 14},
				{Name: "atr14", Timeframe: domain.TF1h, Kind: KindATR, Period: 14},
				{Name: "bb_upper", Timeframe: domain.TF1h, Kind: KindBBUpper, Period: 20, Mult: 2.0},
				{Name: "bb_middle", Timeframe: domain.TF1h, Kind: KindBBMiddle, Period: 20, Mult: 2.0},
				{Name: "bb_lower", Timeframe: domain.TF1h, Kind: KindBBLower, Period: 20, Mult: 2.0},
				{Name: "plus_di", Timeframe: domain.TF1h, Kind: KindPlusDI, Period: 14},
				{Name: "minus_di", Timeframe: domain.TF1h, Kind: KindMinusDI, Period: 14},
				{Name: "adx14", Timeframe: domain.TF1h, Kind: KindADX, Period: 14},
				{Name: "psar", Timeframe: domain.TF1h, Kind: KindPSAR, Step: 0.02, MaxStep: 0.2},
			}

			fs.ComputeBatch(specs)
			// Reservar margen extra para la corrida de warmup + medida de AllocsPerRun, y verificar 0 allocs aparte.
			fs.Reserve(domain.TF1h, len(candles))
			for i := split; i < len(candles); i++ {
				fs.Append(domain.TF1h, candles[i])
			}

			for _, sp := range specs {
				res, ok := fs.Get(sp.Name)
				if !ok {
					t.Fatalf("[%s] feature %q faltante en FeatureStore", ds.Name, sp.Name)
				}
				assertSeriesParityTALib(t, ds, sp.Name, res, relTol)
			}

			// Verificación estricta de 0 allocs/op en Append incremental con todos los 11 indicadores activos.
			fsAlloc := NewFeatureStore()
			fsAlloc.SetCandles(domain.TF1h, candles[:split])
			fsAlloc.ComputeBatch(specs)
			fsAlloc.Reserve(domain.TF1h, len(candles)+30)
			idx := split
			allocs := testing.AllocsPerRun(1, func() {
				fsAlloc.Append(domain.TF1h, candles[idx])
				idx++
			})
			if allocs != 0 {
				t.Fatalf("[%s] FeatureStore.Append tuvo %v allocs/op tras Reserve, esperado 0", ds.Name, allocs)
			}
		})
	}
}

// TestTALibIntoZeroAllocReuse verifica que reutilizar buffers con las variantes *Into de ADX y PSAR
// no produce alocaciones en el heap.
func TestTALibIntoZeroAllocReuse(t *testing.T) {
	gf := loadTALibGolden(t)
	ds := gf.Datasets[0]
	n := len(ds.Close)

	dstPDI := make([]float64, n)
	dstMDI := make([]float64, n)
	dstADX := make([]float64, n)
	dstPSAR := make([]float64, n)

	allocADX := testing.AllocsPerRun(5, func() {
		ADXInto(dstPDI, dstMDI, dstADX, ds.High, ds.Low, ds.Close, 14)
	})
	if allocADX != 0 {
		t.Fatalf("ADXInto tuvo %v allocs/op, esperado 0", allocADX)
	}

	allocPSAR := testing.AllocsPerRun(5, func() {
		ParabolicSARInto(dstPSAR, ds.High, ds.Low, 0.02, 0.2)
	})
	if allocPSAR != 0 {
		t.Fatalf("ParabolicSARInto tuvo %v allocs/op, esperado 0", allocPSAR)
	}
}
