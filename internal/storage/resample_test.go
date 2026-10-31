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
