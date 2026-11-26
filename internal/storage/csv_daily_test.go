package storage

import (
	"os"
	"path/filepath"
	"strings"
	"testing"
	"time"

	"sr-aurum/pkg/domain"
)

func tsDateUTC(y int, m time.Month, d int) domain.Timestamp {
	return domain.NewTimestamp(time.Date(y, m, d, 0, 0, 0, 0, time.UTC).UnixMilli())
}

func TestParseStooqDailyCSV_StandardDescendingBOMAndRangeFilter(t *testing.T) {
	// Incluye BOM UTF-8, orden descendente (como algunos exports) y hueco de fin de semana (vie 2024-01-05 -> lun 2024-01-08).
	csvData := "\uFEFFDate,Open,High,Low,Close,Volume\n" +
		"2024-01-09,472.00,475.50,470.10,474.20,62000000\n" +
		"2024-01-08,468.00,473.00,467.50,472.50,58000000\n" +
		"2024-01-05,467.00,470.00,465.00,468.20,71000000\n" +
		"2024-01-04,469.50,471.00,466.00,467.20,65000000\n"

	all, err := ParseStooqDailyCSV(strings.NewReader(csvData), 0, 0)
	if err != nil {
		t.Fatalf("ParseStooqDailyCSV falló: %v", err)
	}
	if len(all) != 4 {
		t.Fatalf("esperadas 4 velas diarias, obtenidas %d", len(all))
	}
	// Debe estar normalizado en orden ascendente estricto.
	wantDates := []domain.Timestamp{
		tsDateUTC(2024, 1, 4),
		tsDateUTC(2024, 1, 5),
		tsDateUTC(2024, 1, 8),
		tsDateUTC(2024, 1, 9),
	}
	for i, wts := range wantDates {
		if all[i].Timestamp != wts {
			t.Fatalf("vela[%d] timestamp esperado %d, obtenido %d", i, wts, all[i].Timestamp)
		}
	}
	if all[2].Open != domain.NewPrice(468.00) || all[2].Close != domain.NewPrice(472.50) {
		t.Fatalf("OHLC lunes inesperado: %+v", all[2])
	}

	// Filtro semi-abierto [2024-01-05, 2024-01-09) -> debe retornar solo 2024-01-05 y 2024-01-08.
	filtered, err := ParseStooqDailyCSV(strings.NewReader(csvData), tsDateUTC(2024, 1, 5), tsDateUTC(2024, 1, 9))
	if err != nil {
		t.Fatalf("ParseStooqDailyCSV filtrado falló: %v", err)
	}
	if len(filtered) != 2 || filtered[0].Timestamp != tsDateUTC(2024, 1, 5) || filtered[1].Timestamp != tsDateUTC(2024, 1, 8) {
		t.Fatalf("filtro [from, to) inesperado: %+v", filtered)
	}

	// Carga desde disco vía LoadStooqDailyCSV.
	csvPath := filepath.Join(t.TempDir(), "SPY.csv")
	if err := os.WriteFile(csvPath, []byte(csvData), 0o644); err != nil {
		t.Fatalf("error escribiendo CSV temporal: %v", err)
	}
	fromDisk, err := LoadStooqDailyCSV(csvPath, 0, 0)
	if err != nil {
		t.Fatalf("LoadStooqDailyCSV falló: %v", err)
	}
	if len(fromDisk) != 4 {
		t.Fatalf("LoadStooqDailyCSV esperadas 4 velas, obtenidas %d", len(fromDisk))
	}
}

func TestParseStooqDailyCSV_ValidationErrors(t *testing.T) {
	cases := []struct {
		name string
		data string
	}{
		{"vacio", ""},
		{"sin_columna_close", "Date,Open,High,Low\n2024-01-04,10,12,9\n"},
		{"fecha_invalida", "Date,Open,High,Low,Close,Volume\n04/01/2024,10,12,9,11,100\n"},
		{"ohlc_inconsistente", "Date,Open,High,Low,Close,Volume\n2024-01-04,10,9,8,11,100\n"},
		{"fecha_duplicada", "Date,Open,High,Low,Close,Volume\n2024-01-04,10,12,9,11,100\n2024-01-04,10,12,9,11,100\n"},
	}
	for _, tc := range cases {
		t.Run(tc.name, func(t *testing.T) {
			if _, err := ParseStooqDailyCSV(strings.NewReader(tc.data), 0, 0); err == nil {
				t.Fatalf("caso %s debía retornar error", tc.name)
			}
		})
	}
}
