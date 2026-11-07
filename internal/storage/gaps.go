package storage

import (
	"errors"
	"fmt"
	"strings"
	"time"

	"sr-aurum/pkg/domain"
)

// FindGaps detecta huecos temporales en una secuencia de timestamps con respecto a stepMs.
func FindGaps(tsMs []domain.Timestamp, stepMs int64, startMs, endMs *domain.Timestamp) ([]domain.Gap, error) {
	if stepMs <= 0 {
		return nil, errors.New("stepMs debe ser positivo")
	}

	if len(tsMs) == 0 {
		var gaps []domain.Gap
		if startMs != nil && endMs != nil && *startMs < *endMs {
			gaps = append(gaps, domain.Gap{
				StartMs: *startMs,
				EndMs:   *endMs,
				Missing: int64(*endMs-*startMs) / stepMs,
			})
		}
		return gaps, nil
	}

	for i, ts := range tsMs {
		if int64(ts)%stepMs != 0 {
			return nil, fmt.Errorf("timestamp %d no está alineado con la grilla de %d ms", ts, stepMs)
		}
		if i > 0 && ts <= tsMs[i-1] {
			return nil, errors.New("timestamps deben estar estrictamente crecientes")
		}
	}

	var gaps []domain.Gap

	if startMs != nil && *startMs < tsMs[0] {
		gaps = append(gaps, domain.Gap{
			StartMs: *startMs,
			EndMs:   tsMs[0],
			Missing: int64(tsMs[0]-*startMs) / stepMs,
		})
	}

	for i := 1; i < len(tsMs); i++ {
		prevTs := tsMs[i-1]
		currTs := tsMs[i]
		if int64(currTs-prevTs) > stepMs {
			gaps = append(gaps, domain.Gap{
				StartMs: prevTs + domain.Timestamp(stepMs),
				EndMs:   currTs,
				Missing: int64(currTs-(prevTs+domain.Timestamp(stepMs))) / stepMs,
			})
		}
	}

	if endMs != nil && *endMs > tsMs[len(tsMs)-1]+domain.Timestamp(stepMs) {
		gaps = append(gaps, domain.Gap{
			StartMs: tsMs[len(tsMs)-1] + domain.Timestamp(stepMs),
			EndMs:   *endMs,
			Missing: int64(*endMs-(tsMs[len(tsMs)-1]+domain.Timestamp(stepMs))) / stepMs,
		})
	}

	return gaps, nil
}

// FindSeriesGaps es un envoltorio de conveniencia que extrae los timestamps de una serie y detecta sus huecos.
func FindSeriesGaps(series domain.CandleSeries, stepMs int64, startMs, endMs *domain.Timestamp) ([]domain.Gap, error) {
	return FindGaps(series.Timestamps(), stepMs, startMs, endMs)
}

// ClassifyGaps clasifica los huecos encontrados en explicados (coincidentes con KnownGaps) y no explicados.
func ClassifyGaps(gaps []domain.Gap, venue domain.VenueType, symbol domain.Symbol, known []domain.KnownGap) (explained, unexplained []domain.Gap) {
	for _, gap := range gaps {
		found := false
		for _, k := range known {
			if k.Matches(venue, symbol, gap) {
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

// QuarantineKnownGaps convierte las velas en cuarentena en huecos conocidos de 1m para excluir falsas alarmas.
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

// RenderGapReport formatea el informe de auditoría de huecos en formato Markdown legible con fechas UTC.
func RenderGapReport(unexplained, explained []domain.Gap, quarantined []domain.QuarantinedCandle) string {
	var buf strings.Builder

	buf.WriteString("## Huecos No Explicados\n")
	if len(unexplained) == 0 {
		buf.WriteString("*No hay huecos no explicados*\n\n")
	} else {
		for _, gap := range unexplained {
			startUTC := time.UnixMilli(gap.StartMs.Raw()).UTC().Format("2006-01-02 15:04:05 MST")
			endUTC := time.UnixMilli(gap.EndMs.Raw()).UTC().Format("2006-01-02 15:04:05 MST")
			buf.WriteString(fmt.Sprintf("- [%d (%s), %d (%s)) → %d velas faltantes\n", gap.StartMs.Raw(), startUTC, gap.EndMs.Raw(), endUTC, gap.Missing))
		}
		buf.WriteString("\n")
	}

	buf.WriteString("## Huecos Explicados\n")
	if len(explained) == 0 {
		buf.WriteString("*No hay huecos explicados*\n\n")
	} else {
		for _, gap := range explained {
			startUTC := time.UnixMilli(gap.StartMs.Raw()).UTC().Format("2006-01-02 15:04:05 MST")
			endUTC := time.UnixMilli(gap.EndMs.Raw()).UTC().Format("2006-01-02 15:04:05 MST")
			buf.WriteString(fmt.Sprintf("- [%d (%s), %d (%s)) → %d velas faltantes\n", gap.StartMs.Raw(), startUTC, gap.EndMs.Raw(), endUTC, gap.Missing))
		}
		buf.WriteString("\n")
	}

	buf.WriteString("## Velas en Cuarentena\n")
	if len(quarantined) == 0 {
		buf.WriteString("*No hay registros en cuarentena*\n")
	} else {
		for _, q := range quarantined {
			tsUTC := time.UnixMilli(q.TsMs.Raw()).UTC().Format("2006-01-02 15:04:05 MST")
			buf.WriteString(fmt.Sprintf("- Reason: %s | Filename: %s | RowNum: %d | Ts: %d (%s)\n", q.Reason, q.Filename, q.RowNum, q.TsMs.Raw(), tsUTC))
		}
	}

	return buf.String()
}
