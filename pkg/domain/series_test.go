package domain

import (
	"math"
	"testing"
)

func buildSampleSeries(n int) CandleSeries {
	candles := make([]Candle, n)
	baseTs := int64(1600000000000)
	for i := 0; i < n; i++ {
		candles[i] = Candle{
			Timestamp: baseTs + int64(i)*60000,
			Open:      int64(100+i) * Scale,
			High:      int64(105+i) * Scale,
			Low:       int64(95+i) * Scale,
			Close:     int64(102+i) * Scale,
			Volume:    int64(10+i) * Scale,
		}
	}
	return NewCandleSeries(VenueSpot, Symbol("BTCUSDT"), TF1m, candles)
}

func TestCandleSeriesExtractors(t *testing.T) {
	series := buildSampleSeries(3)

	closes := series.ClosesFloat()
	if len(closes) != 3 {
		t.Fatalf("Esperado slice de longitud 3, obtenido %d", len(closes))
	}
	if math.Abs(closes[0]-102.0) > 1e-9 || math.Abs(closes[2]-104.0) > 1e-9 {
		t.Fatalf("Valores incorrectos de ClosesFloat: %v", closes)
	}

	opens := series.OpensFloat()
	if math.Abs(opens[0]-100.0) > 1e-9 {
		t.Fatalf("Valores incorrectos de OpensFloat: %v", opens)
	}

	highs := series.HighsFloat()
	if math.Abs(highs[0]-105.0) > 1e-9 {
		t.Fatalf("Valores incorrectos de HighsFloat: %v", highs)
	}

	lows := series.LowsFloat()
	if math.Abs(lows[0]-95.0) > 1e-9 {
		t.Fatalf("Valores incorrectos de LowsFloat: %v", lows)
	}

	vols := series.VolumesFloat()
	if math.Abs(vols[0]-10.0) > 1e-9 {
		t.Fatalf("Valores incorrectos de VolumesFloat: %v", vols)
	}

	ts := series.Timestamps()
	if ts[0] != 1600000000000 || ts[1] != 1600000060000 {
		t.Fatalf("Timestamps incorrectos: %v", ts)
	}
}

func TestCandleSeriesZeroAllocExtractors(t *testing.T) {
	series := buildSampleSeries(5)

	buf := make([]float64, 5)
	res := series.ClosesFloatInto(buf)
	if len(res) != 5 {
		t.Fatalf("Esperado len 5, obtenido %d", len(res))
	}
	if &res[0] != &buf[0] {
		t.Fatal("ClosesFloatInto debe reutilizar la memoria del slice destino dst")
	}

	tsBuf := make([]int64, 5)
	tsRes := series.TimestampsInto(tsBuf)
	if &tsRes[0] != &tsBuf[0] {
		t.Fatal("TimestampsInto debe reutilizar la memoria del slice destino dst")
	}
}

func BenchmarkClosesFloatIntoZeroAlloc(b *testing.B) {
	series := buildSampleSeries(1000)
	buf := make([]float64, 1000)
	b.ResetTimer()
	b.ReportAllocs()

	for i := 0; i < b.N; i++ {
		_ = series.ClosesFloatInto(buf)
	}
}
