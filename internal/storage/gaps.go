package storage

import (
	"errors"
	"fmt"
	"strings"

	"sr-aurum/pkg/domain"
)

func FindGaps(tsMs []int64, stepMs int64, startMs, endMs *int64) ([]domain.Gap, error) {
	if stepMs <= 0 {
		return nil, errors.New("stepMs debe ser positivo")
	}

	if len(tsMs) == 0 {
		return nil, nil
	}

	// Validar que todos los timestamps estén en la grilla
	for _, ts := range tsMs {
		if ts%stepMs != 0 {
			return nil, fmt.Errorf("timestamp %d no es múltiplo de %d", ts, stepMs)
		}
	}

	// Validar orden estrictamente creciente sin duplicados
	for i := 1; i < len(tsMs); i++ {
		if tsMs[i] <= tsMs[i-1] {
			return nil, errors.New("timestamps no están en orden estrictamente creciente sin duplicados")
		}
	}

	var gaps []domain.Gap

	// Detectar hueco inicial
	if startMs != nil && *startMs < tsMs[0] {
		gaps = append(gaps, domain.Gap{
			StartMs: *startMs,
			EndMs:   tsMs[0],
			Missing: (tsMs[0] - *startMs) / stepMs,
		})
	}

	// Detectar huecos intermedios
	for i := 1; i < len(tsMs); i++ {
		prev := tsMs[i-1]
		curr := tsMs[i]
		if curr-prev > stepMs {
			gaps = append(gaps, domain.Gap{
				StartMs: prev + stepMs,
				EndMs:   curr,
				Missing: (curr - (prev + stepMs)) / stepMs,
			})
		}
	}

	// Detectar hueco final
	if endMs != nil && *endMs > tsMs[len(tsMs)-1]+stepMs {
		gaps = append(gaps, domain.Gap{
			StartMs: tsMs[len(tsMs)-1] + stepMs,
			EndMs:   *endMs,
			Missing: (*endMs - (tsMs[len(tsMs)-1] + stepMs)) / stepMs,
		})
	}

	return gaps, nil
}

func FindSeriesGaps(series domain.CandleSeries, stepMs int64, startMs, endMs *int64) ([]domain.Gap, error) {
	return FindGaps(series.Timestamps(), stepMs, startMs, endMs)
}

func ClassifyGaps(gaps []domain.Gap, venue domain.VenueType, symbol domain.Symbol, known []domain.KnownGap) (explained, unexplained []domain.Gap) {
	for _, gap := range gaps {
		found := false
		for _, knownGap := range known {
			if knownGap.Matches(venue, symbol, gap) {
				explained = append(explained, gap)
				found = true
				break
			}
		}
		if !found {
			unexplained = append(unexplained, gap)
		}
	}
	return explained, unexplained
}

func QuarantineKnownGaps(quarantined []domain.QuarantinedCandle) []domain.KnownGap {
	var known []domain.KnownGap
	for _, q := range quarantined {
		known = append(known, domain.KnownGap{
			Venue:   q.Venue,
			Symbol:  q.Symbol,
			StartMs: q.TsMs,
			EndMs:   q.TsMs + 60000,
			Reason:  q.Reason,
		})
	}
	return known
}

func RenderGapReport(unexplained, explained []domain.Gap, quarantined []domain.QuarantinedCandle) string {
	var report strings.Builder

	report.WriteString("## Huecos No Explicados\n")
	for _, gap := range unexplained {
		report.WriteString(fmt.Sprintf("- Desde %d hasta %d (%d velas faltantes)\n", gap.StartMs, gap.EndMs, gap.Missing))
	}
	report.WriteString("\n")

	report.WriteString("## Huecos Explicados\n")
	for _, gap := range explained {
		report.WriteString(fmt.Sprintf("- Desde %d hasta %d (%d velas faltantes)\n", gap.StartMs, gap.EndMs, gap.Missing))
	}
	report.WriteString("\n")

	report.WriteString("## Velas en Cuarentena\n")
	for _, q := range quarantined {
		report.WriteString(fmt.Sprintf("- Motivo: %s, Archivo: %s, Fila: %d\n", q.Reason, q.Filename, q.RowNum))
	}
	report.WriteString("\n")

	return report.String()
}
