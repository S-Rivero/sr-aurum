package storage

import (
	"encoding/csv"
	"errors"
	"fmt"
	"io"
	"os"
	"sort"
	"strconv"
	"strings"
	"time"

	"sr-aurum/pkg/domain"
)

// LoadStooqDailyCSV abre y parsea un archivo CSV diario en formato Stooq (Date,Open,High,Low,Close[,Volume])
// filtrando opcionalmente por el rango semi-abierto [fromTsMs, toTsMs) y retornando velas 1d ordenadas ascendentemente.
func LoadStooqDailyCSV(path string, fromTsMs, toTsMs domain.Timestamp) ([]domain.Candle, error) {
	f, err := os.Open(path)
	if err != nil {
		return nil, fmt.Errorf("LoadStooqDailyCSV: error abriendo %s: %w", path, err)
	}
	defer f.Close()

	candles, err := ParseStooqDailyCSV(f, fromTsMs, toTsMs)
	if err != nil {
		return nil, fmt.Errorf("LoadStooqDailyCSV(%s): %w", path, err)
	}
	return candles, nil
}

// ParseStooqDailyCSV parsea un stream CSV diario formato Stooq (fechas YYYY-MM-DD en UTC 00:00:00Z, días hábiles),
// valida consistencia OHLCV, normaliza orden ascendente sin fechas duplicadas y aplica el filtro [fromTsMs, toTsMs).
func ParseStooqDailyCSV(r io.Reader, fromTsMs, toTsMs domain.Timestamp) ([]domain.Candle, error) {
	if r == nil {
		return nil, errors.New("reader nil")
	}

	cr := csv.NewReader(r)
	cr.FieldsPerRecord = -1
	cr.TrimLeadingSpace = true

	header, err := cr.Read()
	if err != nil {
		if errors.Is(err, io.EOF) {
			return nil, errors.New("CSV diario vacío")
		}
		return nil, fmt.Errorf("error leyendo cabecera CSV: %w", err)
	}

	colIdx := map[string]int{
		"date":   -1,
		"open":   -1,
		"high":   -1,
		"low":    -1,
		"close":  -1,
		"volume": -1,
	}
	for i, raw := range header {
		name := strings.TrimSpace(strings.TrimPrefix(raw, "\uFEFF"))
		name = strings.ToLower(name)
		if _, ok := colIdx[name]; ok {
			colIdx[name] = i
		}
	}
	for _, req := range []string{"date", "open", "high", "low", "close"} {
		if colIdx[req] < 0 {
			return nil, fmt.Errorf("cabecera CSV Stooq incompleta: falta columna '%s'", req)
		}
	}

	minCols := colIdx["date"]
	for _, k := range []string{"open", "high", "low", "close"} {
		if colIdx[k] > minCols {
			minCols = colIdx[k]
		}
	}

	candles := make([]domain.Candle, 0, 1024)
	lineNum := 1
	for {
		rec, err := cr.Read()
		if errors.Is(err, io.EOF) {
			break
		}
		if err != nil {
			return nil, fmt.Errorf("línea %d: error parseando CSV: %w", lineNum+1, err)
		}
		lineNum++
		if len(rec) == 0 || (len(rec) == 1 && strings.TrimSpace(rec[0]) == "") {
			continue
		}
		if len(rec) <= minCols {
			return nil, fmt.Errorf("línea %d: columnas insuficientes (%d)", lineNum, len(rec))
		}

		dateStr := strings.TrimSpace(rec[colIdx["date"]])
		t, err := time.Parse("2006-01-02", dateStr)
		if err != nil {
			return nil, fmt.Errorf("línea %d: fecha inválida '%s' (esperado YYYY-MM-DD): %w", lineNum, dateStr, err)
		}
		ts := domain.NewTimestamp(time.Date(t.Year(), t.Month(), t.Day(), 0, 0, 0, 0, time.UTC).UnixMilli())

		if fromTsMs > 0 && ts < fromTsMs {
			continue
		}
		if toTsMs > 0 && ts >= toTsMs {
			continue
		}

		openF, err := parseStrictFloat(rec[colIdx["open"]], "Open", lineNum)
		if err != nil {
			return nil, err
		}
		highF, err := parseStrictFloat(rec[colIdx["high"]], "High", lineNum)
		if err != nil {
			return nil, err
		}
		lowF, err := parseStrictFloat(rec[colIdx["low"]], "Low", lineNum)
		if err != nil {
			return nil, err
		}
		closeF, err := parseStrictFloat(rec[colIdx["close"]], "Close", lineNum)
		if err != nil {
			return nil, err
		}

		var volF float64
		if vIdx := colIdx["volume"]; vIdx >= 0 && vIdx < len(rec) {
			vs := strings.TrimSpace(rec[vIdx])
			if vs != "" {
				volF, err = parseStrictFloat(vs, "Volume", lineNum)
				if err != nil {
					return nil, err
				}
			}
		}

		if openF <= 0 || highF <= 0 || lowF <= 0 || closeF <= 0 {
			return nil, fmt.Errorf("línea %d (%s): precios OHLC deben ser > 0", lineNum, dateStr)
		}
		if volF < 0 {
			return nil, fmt.Errorf("línea %d (%s): volumen negativo (%.4f)", lineNum, dateStr, volF)
		}
		if highF < openF || highF < closeF || highF < lowF || lowF > openF || lowF > closeF {
			return nil, fmt.Errorf("línea %d (%s): inconsistencia OHLC (O=%.4f H=%.4f L=%.4f C=%.4f)",
				lineNum, dateStr, openF, highF, lowF, closeF)
		}

		candles = append(candles, domain.Candle{
			Timestamp: ts,
			Open:      domain.NewPrice(openF),
			High:      domain.NewPrice(highF),
			Low:       domain.NewPrice(lowF),
			Close:     domain.NewPrice(closeF),
			Volume:    domain.NewQty(volF),
		})
	}

	sort.Slice(candles, func(i, j int) bool {
		return candles[i].Timestamp < candles[j].Timestamp
	})

	for i := 1; i < len(candles); i++ {
		if candles[i].Timestamp == candles[i-1].Timestamp {
			return nil, fmt.Errorf("fecha duplicada en CSV diario: ts=%d", candles[i].Timestamp)
		}
	}

	return candles, nil
}

func parseStrictFloat(raw, field string, lineNum int) (float64, error) {
	s := strings.TrimSpace(raw)
	v, err := strconv.ParseFloat(s, 64)
	if err != nil {
		return 0, fmt.Errorf("línea %d: %s inválido '%s': %w", lineNum, field, raw, err)
	}
	return v, nil
}
