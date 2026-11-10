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
