package storage

import (
	"strings"
	"testing"

	"sr-aurum/pkg/domain"
)

func TestFindGapsSynthetic(t *testing.T) {
	stepMs := int64(60_000)

	// Timestamps con un hueco de 2 minutos entre 120_000 y 300_000 (faltan 180k y 240k)
	ts := []domain.Timestamp{60_000, 120_000, 300_000, 360_000}

	// 1. Sin rango explícito
	gaps, err := FindGaps(ts, stepMs, nil, nil)
	if err != nil {
		t.Fatalf("FindGaps falló: %v", err)
	}
	if len(gaps) != 1 {
		t.Fatalf("Esperado 1 gap, obtenido %d", len(gaps))
	}
	if gaps[0].StartMs != 180_000 || gaps[0].EndMs != 300_000 || gaps[0].Missing != 2 {
		t.Fatalf("Gap inesperado: %+v", gaps[0])
	}

	// 2. Con rango extendido al inicio y al final: [0, 480_000)
	start := domain.Timestamp(0)
	end := domain.Timestamp(480_000)
	gapsExt, err := FindGaps(ts, stepMs, &start, &end)
	if err != nil {
		t.Fatalf("FindGaps con rango falló: %v", err)
	}
	// Debe haber 3 huecos: [0, 60k) (1 min), [180k, 300k) (2 min), [420k, 480k) (1 min)
	if len(gapsExt) != 3 {
		t.Fatalf("Esperado 3 gaps, obtenido %d: %+v", len(gapsExt), gapsExt)
	}
	if gapsExt[0].StartMs != 0 || gapsExt[0].Missing != 1 {
		t.Errorf("Gap inicial incorrecto: %+v", gapsExt[0])
	}
	if gapsExt[1].StartMs != 180_000 || gapsExt[1].Missing != 2 {
		t.Errorf("Gap intermedio incorrecto: %+v", gapsExt[1])
	}
	if gapsExt[2].StartMs != 420_000 || gapsExt[2].Missing != 1 {
		t.Errorf("Gap final incorrecto: %+v", gapsExt[2])
	}
}

func TestFindGapsErrors(t *testing.T) {
	stepMs := int64(60_000)

	// Off grid
	_, err := FindGaps([]domain.Timestamp{60_000, 120_015}, stepMs, nil, nil)
	if err == nil {
		t.Fatal("Esperado error por timestamp fuera de grilla")
	}

	// Duplicado
	_, err = FindGaps([]domain.Timestamp{60_000, 60_000}, stepMs, nil, nil)
	if err == nil {
		t.Fatal("Esperado error por timestamp duplicado")
	}

	// Desordenado
	_, err = FindGaps([]domain.Timestamp{120_000, 60_000}, stepMs, nil, nil)
	if err == nil {
		t.Fatal("Esperado error por timestamps desordenados")
	}
}

func TestClassifyGaps(t *testing.T) {
	gaps := []domain.Gap{
		{StartMs: 180_000, EndMs: 300_000, Missing: 2},
		{StartMs: 500_000, EndMs: 600_000, Missing: 1}, // no explicado
	}
	known := []domain.KnownGap{
		{Venue: domain.VenueSpot, Symbol: domain.Symbol("BTCUSDT"), StartMs: 120_000, EndMs: 360_000, Reason: "Mantenimiento"},
	}

	exp, unexp := ClassifyGaps(gaps, domain.VenueSpot, domain.Symbol("BTCUSDT"), known)
	if len(exp) != 1 || exp[0].StartMs != 180_000 {
		t.Fatalf("Explicados incorrectos: %+v", exp)
	}
	if len(unexp) != 1 || unexp[0].StartMs != 500_000 {
		t.Fatalf("No explicados incorrectos: %+v", unexp)
	}
}

func TestRenderGapReport(t *testing.T) {
	unexp := []domain.Gap{{StartMs: 100_000, EndMs: 200_000, Missing: 1}}
	exp := []domain.Gap{{StartMs: 300_000, EndMs: 400_000, Missing: 1}}
	quar := []domain.QuarantinedCandle{
		{Venue: domain.VenueSpot, Symbol: domain.Symbol("BTCUSDT"), TsMs: 100_000, Reason: "High < Low", Filename: "file.csv", RowNum: 42},
	}

	report := RenderGapReport(unexp, exp, quar)
	if !strings.Contains(report, "Huecos No Explicados") || !strings.Contains(report, "High < Low") {
		t.Fatalf("Reporte incompleto: %s", report)
	}
}

func TestFindGapsEdgeCases(t *testing.T) {
	stepMs := int64(60_000)

	// Caso Borde 1: Slice de timestamps vacío ([]domain.Timestamp{})
	gaps, err := FindGaps([]domain.Timestamp{}, stepMs, nil, nil)
	if err != nil {
		t.Fatalf("FindGaps con slice vacío no debe dar error: %v", err)
	}
	if len(gaps) != 0 {
		t.Fatalf("FindGaps con slice vacío debe retornar 0 gaps, obtenido %d", len(gaps))
	}

	// Caso Borde 2: Un solo timestamp sin rango extendido
	single := []domain.Timestamp{60_000}
	gapsSingle, err := FindGaps(single, stepMs, nil, nil)
	if err != nil || len(gapsSingle) != 0 {
		t.Fatalf("Un solo timestamp no tiene huecos intermedios: %v, gaps: %d", err, len(gapsSingle))
	}

	// Caso Borde 3: Un solo timestamp con rango [0, 180k) -> hueco previo [0, 60k) y posterior [120k, 180k)
	start := domain.Timestamp(0)
	end := domain.Timestamp(180_000)
	gapsSingleExt, err := FindGaps(single, stepMs, &start, &end)
	if err != nil || len(gapsSingleExt) != 2 {
		t.Fatalf("Esperado 2 gaps en rango extendido de 1 sola vela, obtenido %d: %+v", len(gapsSingleExt), gapsSingleExt)
	}

	// Caso Borde 4: FindSeriesGaps con CandleSeries vacía
	emptySeries := domain.NewCandleSeries(domain.VenueSpot, domain.Symbol("BTCUSDT"), domain.TF1m, nil)
	gapsSeries, err := FindSeriesGaps(emptySeries, stepMs, nil, nil)
	if err != nil || len(gapsSeries) != 0 {
		t.Fatalf("FindSeriesGaps sobre serie vacía falló: %v, gaps: %d", err, len(gapsSeries))
	}

	// Caso Borde 5: QuarantineKnownGaps con slice vacío
	knownEmpty := QuarantineKnownGaps(nil)
	if len(knownEmpty) != 0 {
		t.Fatalf("QuarantineKnownGaps con nil debe retornar slice vacío, obtenido %d", len(knownEmpty))
	}
}
