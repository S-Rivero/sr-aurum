package storage

import (
	"errors"

	"sr-aurum/pkg/domain"
)

// FindGaps detecta los intervalos de grilla [StartMs, EndMs) ausentes en tsMs.
// Sin startMs/endMs, revisa entre el primer y último timestamp. Con rango explícito [startMs, endMs),
// detecta huecos de borde al inicio o al final si los datos no cubren el rango solicitado.
func FindGaps(tsMs []int64, stepMs int64, startMs, endMs *int64) ([]domain.Gap, error) {
	// TODO: Validar stepMs > 0, tsMs ordenado estrictamente creciente y alineado a stepMs.
	// Detectar huecos intermedios y de borde.
	if stepMs <= 0 {
		return nil, errors.New("stepMs debe ser positivo")
	}
	return nil, nil
}

// FindSeriesGaps detecta huecos directamente sobre una instancia de CandleSeries.
func FindSeriesGaps(series domain.CandleSeries, stepMs int64, startMs, endMs *int64) ([]domain.Gap, error) {
	// TODO: Extraer timestamps y delegar en FindGaps
	return nil, nil
}

// ClassifyGaps clasifica los huecos detectados en explicados (si coinciden con known) o no explicados.
func ClassifyGaps(gaps []domain.Gap, venue domain.VenueType, symbol domain.Symbol, known []domain.KnownGap) (explained, unexplained []domain.Gap) {
	// TODO: Para cada gap, comprobar si coincide con algún KnownGap
	return nil, nil
}

// QuarantineKnownGaps genera KnownGaps a partir de las velas aisladas en cuarentena.
func QuarantineKnownGaps(quarantined []domain.QuarantinedCandle) []domain.KnownGap {
	// TODO: Generar KnownGap por cada registro de cuarentena con motivo y archivo
	return nil
}

// RenderGapReport construye el informe markdown detallado separando huecos no explicados de explicados.
func RenderGapReport(unexplained, explained []domain.Gap, quarantined []domain.QuarantinedCandle) string {
	// TODO: Formatear reporte markdown para auditoría
	return ""
}
