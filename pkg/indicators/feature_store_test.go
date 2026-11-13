package indicators

import (
	"testing"

	"sr-aurum/pkg/domain"
)

func TestFeatureStoreBatchAndAppend(t *testing.T) {
	fs := NewFeatureStore()
	if fs == nil {
		t.Fatal("NewFeatureStore retornó nil")
	}

	candles := make([]domain.Candle, 10)
	for i := range candles {
		p := float64(100 + i*10)
		candles[i] = domain.Candle{
			Timestamp: domain.NewTimestamp(int64(i) * domain.MinuteInMs),
			Open:      domain.NewPrice(p),
			High:      domain.NewPrice(p + 5),
			Low:       domain.NewPrice(p - 5),
			Close:     domain.NewPrice(p),
			Volume:    domain.NewQty(1.0),
		}
	}

	fs.SetCandles(domain.TF1m, candles[:8])
	specs := []FeatureSpec{
		{Name: "close_1m", Timeframe: domain.TF1m, Kind: KindClose},
		{Name: "sma3_1m", Timeframe: domain.TF1m, Kind: KindSMA, Period: 3},
		{Name: "rsi3_1m", Timeframe: domain.TF1m, Kind: KindRSI, Period: 3},
		{Name: "bb_upper", Timeframe: domain.TF1m, Kind: KindBBUpper, Period: 3, Mult: 2.0},
		{Name: "macd_line", Timeframe: domain.TF1m, Kind: KindMACDLine, FastPeriod: 2, SlowPeriod: 4, SigPeriod: 2},
	}
	fs.ComputeBatch(specs)

	smaRes, ok := fs.Get("sma3_1m")
	if !ok || smaRes.Len() != 8 || smaRes.Offset != 2 {
		t.Fatalf("sma3_1m esperado len=8 offset=2, obtenido ok=%v len=%d offset=%d", ok, smaRes.Len(), smaRes.Offset)
	}
	if !almostEqual(smaRes.ValueAt(2), 110.0, 1e-9) {
		t.Fatalf("sma3_1m[2] esperado 110.0, obtenido %v", smaRes.ValueAt(2))
	}

	// Probar Append al cierre de vela en Vivo (agrega vela #8 y #9 y mantiene paridad exacta con batch de 10 velas)
	fs.Append(domain.TF1m, candles[8])
	fs.Append(domain.TF1m, candles[9])

	rsiAfterAppend, ok := fs.Get("rsi3_1m")
	if !ok || rsiAfterAppend.Len() != 10 {
		t.Fatalf("Tras 2 Appends len debe ser 10, obtenido %d", rsiAfterAppend.Len())
	}

	// Comparar contra RSI directo sobre las 10 velas
	closes10 := make([]float64, 10)
	for i := range candles {
		closes10[i] = candles[i].ClosePrice().ToFloat()
	}
	wantRSI := RSI(closes10, 3)
	for i := 3; i < 10; i++ {
		if !almostEqual(rsiAfterAppend.ValueAt(i), wantRSI.ValueAt(i), 1e-9) {
			t.Fatalf("Paridad Append vs Batch rota en idx=%d: got=%v want=%v", i, rsiAfterAppend.ValueAt(i), wantRSI.ValueAt(i))
		}
	}

	// Caso borde: consultar indicador inexistente
	if _, exists := fs.Get("no_existe"); exists {
		t.Fatal("Get sobre clave inexistente debe retornar false")
	}
}

func TestFeatureStoreOHLCAndZeroAllocAppend(t *testing.T) {
	fs := NewFeatureStore()
	candles := make([]domain.Candle, 40)
	for i := range candles {
		base := 100.0 + float64((i%7)-3)*2.5 + float64(i)*0.4
		candles[i] = domain.Candle{
			Timestamp: domain.NewTimestamp(int64(i) * domain.MinuteInMs),
			Open:      domain.NewPrice(base - 1.0),
			High:      domain.NewPrice(base + 4.0),
			Low:       domain.NewPrice(base - 4.0),
			Close:     domain.NewPrice(base + 1.0),
			Volume:    domain.NewQty(10.0),
		}
	}

	fs.SetCandles(domain.TF1h, candles[:20])
	specs := []FeatureSpec{
		{Name: "atr3", Timeframe: domain.TF1h, Kind: KindATR, Period: 3},
		{Name: "adx3", Timeframe: domain.TF1h, Kind: KindADX, Period: 3},
		{Name: "willr3", Timeframe: domain.TF1h, Kind: KindWillR, Period: 3},
		{Name: "psar", Timeframe: domain.TF1h, Kind: KindPSAR, Step: 0.02, MaxStep: 0.2},
		{Name: "stoch_k", Timeframe: domain.TF1h, Kind: KindStochK, Period: 5, StochKSlow: 3, StochDPeriod: 3},
		{Name: "stoch_d", Timeframe: domain.TF1h, Kind: KindStochD, Period: 5, StochKSlow: 3, StochDPeriod: 3},
		{Name: "macd_sig", Timeframe: domain.TF1h, Kind: KindMACDSignal, FastPeriod: 3, SlowPeriod: 6, SigPeriod: 2},
		{Name: "bb_low", Timeframe: domain.TF1h, Kind: KindBBLower, Period: 5, Mult: 2.0},
	}
	fs.ComputeBatch(specs)
	fs.Reserve(domain.TF1h, len(candles))

	// Referencia directa H/L/C sobre las primeras 20 velas (detecta si H/L se pasan en ceros)
	h := make([]float64, 20)
	l := make([]float64, 20)
	c := make([]float64, 20)
	for i := 0; i < 20; i++ {
		h[i] = candles[i].HighPrice().ToFloat()
		l[i] = candles[i].LowPrice().ToFloat()
		c[i] = candles[i].ClosePrice().ToFloat()
	}
	wantATR := ATR(h, l, c, 3)
	wantADX := ADX(h, l, c, 3)
	wantStoch := Stochastic(h, l, c, 5, 3, 3)
	wantWillR := WilliamsR(h, l, c, 3)
	wantPSAR := ParabolicSAR(h, l, 0.02, 0.2)

	gotATR, _ := fs.Get("atr3")
	gotADX, _ := fs.Get("adx3")
	gotSK, _ := fs.Get("stoch_k")
	gotSD, _ := fs.Get("stoch_d")
	gotWR, _ := fs.Get("willr3")
	gotPSAR, _ := fs.Get("psar")

	for i := 0; i < 20; i++ {
		if i >= wantATR.Offset && !almostEqual(gotATR.ValueAt(i), wantATR.ValueAt(i), 1e-9) {
			t.Fatalf("ATR parity mismatch i=%d: got=%v want=%v", i, gotATR.ValueAt(i), wantATR.ValueAt(i))
		}
		if i >= wantADX.ADX.Offset && !almostEqual(gotADX.ValueAt(i), wantADX.ADX.ValueAt(i), 1e-9) {
			t.Fatalf("ADX parity mismatch i=%d: got=%v want=%v", i, gotADX.ValueAt(i), wantADX.ADX.ValueAt(i))
		}
		if i >= wantStoch.K.Offset && !almostEqual(gotSK.ValueAt(i), wantStoch.K.ValueAt(i), 1e-9) {
			t.Fatalf("StochK(5,3,3) parity mismatch i=%d: got=%v want=%v", i, gotSK.ValueAt(i), wantStoch.K.ValueAt(i))
		}
		if i >= wantStoch.D.Offset && !almostEqual(gotSD.ValueAt(i), wantStoch.D.ValueAt(i), 1e-9) {
			t.Fatalf("StochD(5,3,3) parity mismatch i=%d: got=%v want=%v", i, gotSD.ValueAt(i), wantStoch.D.ValueAt(i))
		}
		if i >= wantWillR.Offset && !almostEqual(gotWR.ValueAt(i), wantWillR.ValueAt(i), 1e-9) {
			t.Fatalf("WillR parity mismatch i=%d: got=%v want=%v", i, gotWR.ValueAt(i), wantWillR.ValueAt(i))
		}
		if i >= wantPSAR.Offset && !almostEqual(gotPSAR.ValueAt(i), wantPSAR.ValueAt(i), 1e-9) {
			t.Fatalf("PSAR parity mismatch i=%d: got=%v want=%v", i, gotPSAR.ValueAt(i), wantPSAR.ValueAt(i))
		}
	}

	// Validar 0 allocs/op durante Append cuando la capacidad ya está reservada
	idx := 20
	allocs := testing.AllocsPerRun(1, func() {
		for k := 0; k < 10; k++ {
			fs.Append(domain.TF1h, candles[idx+k])
		}
	})
	if allocs != 0 {
		t.Fatalf("FeatureStore.Append debe ejecutar con 0 allocs/op tras Reserve, obtenido %v", allocs)
	}
}
