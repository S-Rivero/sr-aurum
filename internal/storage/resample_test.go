package storage

import (
	"encoding/csv"
	"io"
	"math"
	"os"
	"path/filepath"
	"strconv"
	"testing"

	"sr-aurum/internal/config"
	"sr-aurum/pkg/domain"
)

func parseScaled(s string) int64 {
	f, _ := strconv.ParseFloat(s, 64)
	return int64(math.Round(f * 1e8))
}

func readBinanceCSV(path string) ([]domain.Candle, error) {
	file, err := os.Open(path)
	if err != nil {
		return nil, err
	}
	defer file.Close()

	reader := csv.NewReader(file)
	_, err = reader.Read() // skip header
	if err != nil {
		return nil, err
	}

	var candles []domain.Candle
	for {
		row, err := reader.Read()
		if err == io.EOF {
			break
		}
		if err != nil {
			return nil, err
		}
		ts, _ := strconv.ParseInt(row[0], 10, 64)
		candles = append(candles, domain.Candle{
			Timestamp: ts,
			Open:      parseScaled(row[1]),
			High:      parseScaled(row[2]),
			Low:       parseScaled(row[3]),
			Close:     parseScaled(row[4]),
			Volume:    parseScaled(row[5]),
		})
	}
	return candles, nil
}

func TestResampleMatchesBinanceFixturesBitwise(t *testing.T) {
	paths := config.ResolvePaths()
	fixturesDir := paths.BinanceFixturesDir()

	m1Path := filepath.Join(fixturesDir, "BTCUSDT-1m-slice.csv")
	base1m, err := readBinanceCSV(m1Path)
	if err != nil {
		t.Skipf("Omitiendo test de Binance por ausencia de fixture: %v", err)
		return
	}
	if len(base1m) != 2880 {
		t.Fatalf("Esperado fixture 1m de 2880 velas, obtenido %d", len(base1m))
	}

	tfs := []struct {
		tf       domain.Timeframe
		filename string
	}{
		{domain.TF1h, "BTCUSDT-1h-slice.csv"},
		{domain.TF4h, "BTCUSDT-4h-slice.csv"},
		{domain.TF1d, "BTCUSDT-1d-slice.csv"},
	}

	for _, tc := range tfs {
		refPath := filepath.Join(fixturesDir, tc.filename)
		refCandles, err := readBinanceCSV(refPath)
		if err != nil {
			t.Fatalf("Error leyendo referencia %s: %v", tc.filename, err)
		}

		resampled, err := Resample(base1m, tc.tf)
		if err != nil {
			t.Fatalf("Resample a %s falló: %v", tc.tf, err)
		}

		refMap := make(map[int64]domain.Candle)
		for _, c := range refCandles {
			refMap[c.Timestamp] = c
		}

		if len(resampled) == 0 {
			t.Fatalf("Resample a %s no generó ninguna vela", tc.tf)
		}

		for _, got := range resampled {
			ref, ok := refMap[got.Timestamp]
			if !ok {
				continue // bucket fuera de la referencia recortada
			}
			if got.Open != ref.Open || got.High != ref.High || got.Low != ref.Low || got.Close != ref.Close || got.Volume != ref.Volume {
				t.Fatalf("F1.5 Discrepancia bitwise en %s ts=%d:\n  got: %+v\n  ref: %+v", tc.tf, got.Timestamp, got, ref)
			}
		}
	}
}

func TestPartialHeadDrop(t *testing.T) {
	// Vela de 1m a las 10:15 UTC (no arranca en 10:00)
	ts1015 := int64(1704104100000)
	candles := make([]domain.Candle, 45) // 10:15 a 10:59
	for i := 0; i < 45; i++ {
		candles[i] = domain.Candle{
			Timestamp: ts1015 + int64(i)*60000,
			Open:      100 * domain.Scale,
			High:      105 * domain.Scale,
			Low:       95 * domain.Scale,
			Close:     102 * domain.Scale,
			Volume:    1 * domain.Scale,
		}
	}

	// Al comprimir a 1h, ese bucket incompleto debe descartarse
	res, err := Resample(candles, domain.TF1h)
	if err != nil {
		t.Fatalf("Resample falló: %v", err)
	}
	if len(res) != 0 {
		t.Fatalf("Decisión D5 violada: cabeza incompleta no fue descartada; len = %d", len(res))
	}
}

func TestOpenTailDrop(t *testing.T) {
	// Velas de 10:00 a 10:40 (faltan minutos para cerrar 10:59)
	ts1000 := int64(1704103200000)
	candles := make([]domain.Candle, 41)
	for i := 0; i < 41; i++ {
		candles[i] = domain.Candle{
			Timestamp: ts1000 + int64(i)*60000,
			Open:      100 * domain.Scale,
			High:      105 * domain.Scale,
			Low:       95 * domain.Scale,
			Close:     102 * domain.Scale,
			Volume:    1 * domain.Scale,
		}
	}

	// Al comprimir a 1h, la cola en formación debe descartarse (Invariante 1)
	res, err := Resample(candles, domain.TF1h)
	if err != nil {
		t.Fatalf("Resample falló: %v", err)
	}
	if len(res) != 0 {
		t.Fatalf("Invariante 1 violada: cola abierta no fue descartada; len = %d", len(res))
	}
}

func TestVolumeOverflowGuard(t *testing.T) {
	candles := []domain.Candle{
		{Timestamp: 1704103200000, Volume: math.MaxInt64 - 10},
		{Timestamp: 1704103260000, Volume: 20},
	}
	for i := 2; i < 60; i++ {
		candles = append(candles, domain.Candle{Timestamp: 1704103200000 + int64(i)*60000, Volume: 0})
	}

	_, err := Resample(candles, domain.TF1h)
	if err != ErrVolumeOverflow {
		t.Fatalf("Esperado ErrVolumeOverflow, obtenido: %v", err)
	}
}

func TestResampleEdgeCases(t *testing.T) {
	// Caso Borde 1: Slice de velas vacío
	resNil, countsNil, err := ResampleWithCounts(nil, domain.TF1h)
	if err != nil || len(resNil) != 0 || len(countsNil) != 0 {
		t.Fatalf("ResampleWithCounts(nil) debe retornar slices vacíos y err nil: %v", err)
	}

	// Caso Borde 2: Target TF1m con 3 velas (debe clonar con count=1 por vela)
	sample := []domain.Candle{
		{Timestamp: 1704103200000, Open: 100, High: 105, Low: 95, Close: 102, Volume: 10},
		{Timestamp: 1704103260000, Open: 102, High: 108, Low: 101, Close: 106, Volume: 15},
		{Timestamp: 1704103320000, Open: 106, High: 107, Low: 99, Close: 100, Volume: 12},
	}
	res1m, counts1m, err := ResampleWithCounts(sample, domain.TF1m)
	if err != nil || len(res1m) != 3 || len(counts1m) != 3 {
		t.Fatalf("Resample TF1m falló: len=%d, err=%v", len(res1m), err)
	}
	for i, cnt := range counts1m {
		if cnt != 1 {
			t.Fatalf("Count en TF1m debe ser 1 en índice %d, obtenido %d", i, cnt)
		}
	}

	// Caso Borde 3: Exactamente 1 bucket completo de 1h (60 velas de 1m, 10:00 a 10:59)
	ts1000 := int64(1704103200000)
	fullHour := make([]domain.Candle, 60)
	for i := 0; i < 60; i++ {
		fullHour[i] = domain.Candle{
			Timestamp: ts1000 + int64(i)*60000,
			Open:      100 * domain.Scale,
			High:      110 * domain.Scale,
			Low:       90 * domain.Scale,
			Close:     105 * domain.Scale,
			Volume:    2 * domain.Scale,
		}
	}
	resHour, countsHour, err := ResampleWithCounts(fullHour, domain.TF1h)
	if err != nil {
		t.Fatalf("Resample bucket completo 1h falló: %v", err)
	}
	if len(resHour) != 1 || len(countsHour) != 1 {
		t.Fatalf("Esperado exactamente 1 vela de 1h, obtenido %d", len(resHour))
	}
	if countsHour[0] != 60 {
		t.Fatalf("Esperado count=60, obtenido %d", countsHour[0])
	}
	if resHour[0].Volume != 120*domain.Scale {
		t.Fatalf("Volumen acumulado incorrecto: esperado 120, obtenido %d", resHour[0].Volume/domain.Scale)
	}

	// Caso Borde 4: FrameCache Get en nil o vacío
	var nilFC *FrameCache
	if _, ok := nilFC.Get(domain.TF1h); ok {
		t.Fatal("Get en nil FrameCache debe retornar ok=false")
	}
}
