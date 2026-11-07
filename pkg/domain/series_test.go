package domain

import (
	"math"
	"testing"
)

func buildSampleSeries(n int) CandleSeries {
	candles := make([]Candle, n)
	baseTs := Timestamp(1600000000000)
	for i := 0; i < n; i++ {
		candles[i] = Candle{
			Timestamp: baseTs + Timestamp(i*60000),
			Open:      Price(int64(100+i) * Scale),
			High:      Price(int64(105+i) * Scale),
			Low:       Price(int64(95+i) * Scale),
			Close:     Price(int64(102+i) * Scale),
			Volume:    Qty(int64(10+i) * Scale),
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

	tsBuf := make([]Timestamp, 5)
	tsRes := series.TimestampsInto(tsBuf)
	if &tsRes[0] != &tsBuf[0] {
		t.Fatal("TimestampsInto debe reutilizar la memoria del slice destino dst")
	}
}

func TestCandleSeriesZeroAllocExtractors_EdgeCases(t *testing.T) {
	series := buildSampleSeries(5)

	// Caso Borde 1: Buffer con len=0 y cap=5 (patrón idiomático Go de buffer prealocado reusable)
	bufZeroLen := make([]float64, 0, 5)
	resOpens := series.OpensFloatInto(bufZeroLen)
	if len(resOpens) != 5 {
		t.Fatalf("OpensFloatInto falló con len(dst)==0: esperado len 5, obtenido %d", len(resOpens))
	}
	if cap(resOpens) != 5 || &resOpens[0] != &bufZeroLen[:5][0] {
		t.Fatal("OpensFloatInto no reutilizó la capacidad prealocada de dst")
	}

	// Caso Borde 2: Buffer con len=0 y exceso de capacidad (cap=10 > 5)
	bufExcessCap := make([]float64, 0, 10)
	resHighs := series.HighsFloatInto(bufExcessCap)
	if len(resHighs) != 5 || cap(resHighs) != 10 {
		t.Fatalf("HighsFloatInto alteró la capacidad: esperado len 5 y cap 10, obtenido len %d y cap %d", len(resHighs), cap(resHighs))
	}

	// Caso Borde 3: Slice nil como destino (debe alocar el tamaño justo sin paniquear)
	resLows := series.LowsFloatInto(nil)
	if len(resLows) != 5 {
		t.Fatalf("LowsFloatInto con nil dst falló: esperado len 5, obtenido %d", len(resLows))
	}

	// Caso Borde 4: Capacidad insuficiente (cap=2 < 5, debe re-alocar)
	bufSmall := make([]float64, 2)
	resCloses := series.ClosesFloatInto(bufSmall)
	if len(resCloses) != 5 {
		t.Fatalf("ClosesFloatInto con cap insuficiente falló: esperado len 5, obtenido %d", len(resCloses))
	}

	// Caso Borde 5: VolumesFloatInto y TimestampsInto con buffer len=0, cap=5
	bufVolZero := make([]float64, 0, 5)
	resVol := series.VolumesFloatInto(bufVolZero)
	if len(resVol) != 5 {
		t.Fatalf("VolumesFloatInto falló con len(dst)==0: esperado len 5, obtenido %d", len(resVol))
	}

	bufTsZero := make([]Timestamp, 0, 5)
	resTs := series.TimestampsInto(bufTsZero)
	if len(resTs) != 5 {
		t.Fatalf("TimestampsInto falló con len(dst)==0: esperado len 5, obtenido %d", len(resTs))
	}

	// Caso Borde 6: Serie vacía (len=0) con buffer de capacidad 5
	emptySeries := buildSampleSeries(0)
	resEmpty := emptySeries.ClosesFloatInto(make([]float64, 0, 5))
	if len(resEmpty) != 0 {
		t.Fatalf("Serie vacía debe retornar slice de longitud 0, obtenido %d", len(resEmpty))
	}
}

func TestCandleSeriesAll(t *testing.T) {
	series := buildSampleSeries(5)

	// 1. Recorrido completo
	count := 0
	for i, c := range series.All() {
		if i != count {
			t.Fatalf("Índice de iterador incorrecto: esperado %d, obtenido %d", count, i)
		}
		if c.Timestamp != series.Candles[i].Timestamp {
			t.Fatalf("Vela en índice %d incorrecta", i)
		}
		count++
	}
	if count != 5 {
		t.Fatalf("Esperado recorrer 5 velas, recorrido: %d", count)
	}

	// 2. Early exit (break)
	breakAt := 2
	iterCount := 0
	for i := range series.All() {
		iterCount++
		if i == breakAt {
			break
		}
	}
	if iterCount != breakAt+1 {
		t.Fatalf("Early exit falló: esperado %d iteraciones, obtenido %d", breakAt+1, iterCount)
	}

	// 3. Serie vacía
	emptySeries := buildSampleSeries(0)
	for range emptySeries.All() {
		t.Fatal("Serie vacía no debe iterar")
	}
}

func BenchmarkCandleSeriesAll(b *testing.B) {
	series := buildSampleSeries(1000)
	b.ResetTimer()
	b.ReportAllocs()

	sum := int64(0)
	for i := 0; i < b.N; i++ {
		for _, c := range series.All() {
			sum += c.Close.Raw()
		}
	}
	_ = sum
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
