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
			return nil, fmt.Errorf("timestamp %d no está alineado con %dms", ts, stepMs)
		}
	}

	// Validar orden estrictamente creciente sin duplicados
	for i := 1; i < len(tsMs); i++ {
		if tsMs[i] <= tsMs[i-1] {
			return nil, fmt.Errorf("timestamps no están en orden estrictamente creciente: %d <= %d", tsMs[i], tsMs[i-1])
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
			gapStart := prev + stepMs
			gapEnd := curr
			missing := (gapEnd - gapStart) / stepMs
			gaps = append(gaps, domain.Gap{
				StartMs: gapStart,
				EndMs:   gapEnd,
				Missing: missing,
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
	explained = make([]domain.Gap, 0)
	unexplained = make([]domain.Gap, 0)

	for _, g := range gaps {
		found := false
		for _, k := range known {
			if k.Matches(venue, symbol, g) {
				found = true
				break
			}
		}
		if found {
			explained = append(explained, g)
		} else {
			unexplained = append(unexplained, g)
		}
	}

	return explained, unexplained
}

func QuarantineKnownGaps(quarantined []domain.QuarantinedCandle) []domain.KnownGap {
	known := make([]domain.KnownGap, len(quarantined))
	for i, q := range quarantined {
		known[i] = domain.KnownGap{
			Venue:   q.Venue,
			Symbol:  q.Symbol,
			StartMs: q.TsMs,
			EndMs:   q.TsMs + 60000,
			Reason:  q.Reason,
		}
	}
	return known
}

func RenderGapReport(unexplained, explained []domain.Gap, quarantined []domain.QuarantinedCandle) string {
	var sb strings.Builder

	if len(unexplained) > 0 {
		sb.WriteString("## Huecos No Explicados\n\n")
		for _, g := range unexplained {
			sb.WriteString(fmt.Sprintf("- [%d, %d) → %d velas faltantes\n", g.StartMs, g.EndMs, g.Missing))
		}
		sb.WriteString("\n")
	}

	if len(explained) > 0 {
		sb.WriteString("## Huecos Explicados\n\n")
		for _, g := range explained {
			sb.WriteString(fmt.Sprintf("- [%d, %d) → %d velas faltantes\n", g.StartMs, g.EndMs, g.Missing))
		}
		sb.WriteString("\n")
	}

	if len(quarantined) > 0 {
		sb.WriteString("## Velas en Cuarentena\n\n")
		for _, q := range quarantined {
			sb.WriteString(fmt.Sprintf("- Reason: %s, Filename: %s, RowNum: %d\n", q.Reason, q.Filename, q.RowNum))
		}
		sb.WriteString("\n")
	}

	return sb.String()
}
