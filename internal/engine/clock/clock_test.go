package clock

import (
	"testing"

	"sr-aurum/pkg/domain"
)

func TestHistoricalClockMultiTFAndGaps(t *testing.T) {
	// Escenario con hueco de mantenimiento de 2 horas (10:00 a 12:00) en TF1h y combinación con TF4h:
	// En TF1h existen velas en 09:00 (cierra 10:00) y 12:00 (cierra 13:00). NO existen 10:00 ni 11:00.
	t0900 := domain.NewTimestamp(9 * 3600_000)
	t1200 := domain.NewTimestamp(12 * 3600_000)

	candles1h := []domain.Candle{
		{Timestamp: t0900, Open: domain.NewPrice(100), High: domain.NewPrice(110), Low: domain.NewPrice(90), Close: domain.NewPrice(105), Volume: domain.NewQty(1)},
		{Timestamp: t1200, Open: domain.NewPrice(105), High: domain.NewPrice(120), Low: domain.NewPrice(100), Close: domain.NewPrice(115), Volume: domain.NewQty(1)},
	}
	// En TF4h existe vela en 08:00 (cierra 12:00) y 12:00 (cierra 16:00)
	t0800 := domain.NewTimestamp(8 * 3600_000)
	candles4h := []domain.Candle{
		{Timestamp: t0800, Open: domain.NewPrice(100), High: domain.NewPrice(110), Low: domain.NewPrice(90), Close: domain.NewPrice(105), Volume: domain.NewQty(1)},
		{Timestamp: t1200, Open: domain.NewPrice(105), High: domain.NewPrice(120), Low: domain.NewPrice(100), Close: domain.NewPrice(115), Volume: domain.NewQty(1)},
	}

	hc := NewHistoricalClock(
		[]domain.Timeframe{domain.TF1h, domain.TF4h},
		[][]domain.Candle{candles1h, candles4h},
	)
	if hc == nil {
		t.Fatal("NewHistoricalClock retornó nil")
	}

	// Al inicio ambos están en -1
	if hc.ClosedIndexFor(0) != -1 || hc.ClosedIndexFor(1) != -1 {
		t.Fatalf("Estado inicial esperado -1, -1; obtenido %v", hc.ClosedBarIndices())
	}

	// 1. Minuto 09:58 (termina 09:59 -> 1ms antes de las 10:00): ninguna vela de 1h ni 4h debe cerrar
	if hc.Advance1m(t0900.Add(58 * domain.MinuteInMs)) {
		t.Fatal("En 09:58 no debería cerrar ninguna vela")
	}
	if hc.ClosedIndexFor(0) != -1 {
		t.Fatal("En 09:58 closedBarIdx[1h] debe seguir en -1")
	}

	// 2. Minuto 09:59 (termina exactamente a las 10:00): cierra candles1h[0] (09:00..10:00)
	if !hc.Advance1m(t0900.Add(59 * domain.MinuteInMs)) {
		t.Fatal("En 09:59 debe cerrar la vela de 1h de las 09:00")
	}
	if hc.ClosedIndexFor(0) != 0 || hc.ClosedIndexFor(1) != -1 {
		t.Fatalf("Tras 09:59 esperado [0, -1], obtenido %v", hc.ClosedBarIndices())
	}

	// 3. TRAMPA RED TEAM: Salto de mantenimiento a las 12:00 (termina 12:01).
	// La vela de 4h (08:00..12:00) ya terminó (12:01 >= 12:00), por lo que closedBarIdx[4h] pasa a 0.
	// PERO la vela de 1h candles1h[1] abre a las 12:00 y recién cierra a las 13:00: ¡NO debe avanzar a 1 en 12:00!
	if !hc.Advance1m(t1200) {
		t.Fatal("En 12:00 debe detectarse el cierre pendiente de la vela de 4h (08:00..12:00)")
	}
	if hc.ClosedIndexFor(0) != 0 {
		t.Fatalf("LOOK-AHEAD DETECTADO: En 12:00 closedBarIdx[1h] avanzó a %d antes de las 13:00", hc.ClosedIndexFor(0))
	}
	if hc.ClosedIndexFor(1) != 0 {
		t.Fatalf("En 12:00 closedBarIdx[4h] debía pasar a 0, obtenido %d", hc.ClosedIndexFor(1))
	}

	// 4. Minuto 12:59 (termina 13:00): recién ahora cierra candles1h[1] (12:00..13:00)
	if !hc.Advance1m(t1200.Add(59 * domain.MinuteInMs)) {
		t.Fatal("En 12:59 debe cerrar candles1h[1]")
	}
	if hc.ClosedIndexFor(0) != 1 || hc.ClosedIndexFor(1) != 0 {
		t.Fatalf("Tras 12:59 esperado [1, 0], obtenido %v", hc.ClosedBarIndices())
	}

	// 5. Casos borde: serie vacía e índice fuera de rango
	hcEmpty := NewHistoricalClock([]domain.Timeframe{domain.TF1h}, [][]domain.Candle{nil})
	if hcEmpty.Advance1m(t0900) {
		t.Fatal("Serie vacía nunca debe reportar cierre")
	}
	if hcEmpty.ClosedIndexFor(-1) != -1 || hcEmpty.ClosedIndexFor(99) != -1 {
		t.Fatal("ClosedIndexFor fuera de rango debe retornar -1")
	}
}

func TestHistoricalClockResetZeroAllocs(t *testing.T) {
	t0900 := domain.NewTimestamp(9 * 3600_000)
	t1000 := domain.NewTimestamp(10 * 3600_000)
	t0800 := domain.NewTimestamp(8 * 3600_000)

	c1h := []domain.Candle{
		{Timestamp: t0900, Close: domain.NewPrice(100)},
		{Timestamp: t1000, Close: domain.NewPrice(105)},
	}
	c4h := []domain.Candle{
		{Timestamp: t0800, Close: domain.NewPrice(100)},
	}
	activeTFs := []domain.Timeframe{domain.TF1h, domain.TF4h}
	tfCandles := [][]domain.Candle{c1h, c4h}

	hc := NewHistoricalClock(activeTFs, tfCandles)
	// Avanzar reloj hasta cerrar velas
	hc.Advance1m(t0900.Add(59 * domain.MinuteInMs))
	hc.Advance1m(t1000.Add(59 * domain.MinuteInMs))
	if hc.ClosedIndexFor(0) != 1 {
		t.Fatalf("precondición fallida: esperado closedBarIdx[0]==1, obtenido %d", hc.ClosedIndexFor(0))
	}

	// Reset debe devolver todos los índices a -1 y reproducir exactamente NewHistoricalClock
	hc.Reset(activeTFs, tfCandles)
	if hc.ClosedIndexFor(0) != -1 || hc.ClosedIndexFor(1) != -1 {
		t.Fatalf("Reset no reinició closedBarIdx a [-1, -1]: obtenido %v", hc.ClosedBarIndices())
	}

	fresh := NewHistoricalClock(activeTFs, tfCandles)
	for m := int64(0); m < 180; m++ {
		ts := t0900.Add(m * domain.MinuteInMs)
		gotReset := hc.Advance1m(ts)
		gotFresh := fresh.Advance1m(ts)
		if gotReset != gotFresh || hc.ClosedIndexFor(0) != fresh.ClosedIndexFor(0) || hc.ClosedIndexFor(1) != fresh.ClosedIndexFor(1) {
			t.Fatalf("divergencia tras Reset en minuto %d: reset=(%v,%v) vs fresh=(%v,%v)",
				m, gotReset, hc.ClosedBarIndices(), gotFresh, fresh.ClosedBarIndices())
		}
	}

	allocs := testing.AllocsPerRun(100, func() {
		hc.Reset(activeTFs, tfCandles)
	})
	if allocs != 0 {
		t.Fatalf("HistoricalClock.Reset debía ejecutar con 0 allocs/op, obtenido %.2f", allocs)
	}
}
