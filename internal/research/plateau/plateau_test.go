package plateau

import (
	"fmt"
	"math"
	"testing"
	"time"

	"sr-aurum/internal/engine/ledger"
	"sr-aurum/internal/research/metrics"
	"sr-aurum/pkg/domain"
)

func assertNearFloat(t *testing.T, label string, got, want, tol float64) {
	t.Helper()
	if math.IsNaN(got) || math.IsInf(got, 0) {
		t.Fatalf("%s produjo NaN/Inf: %v", label, got)
	}
	if math.Abs(got-want) > tol {
		t.Fatalf("%s: obtenido %.8f, esperado %.8f", label, got, want)
	}
}

func TestEvaluatePlateau_ZeroDiscardOption8BAndPrunedNeighbors(t *testing.T) {
	// Grilla 3x3 (ema_fast x ema_slow) con 2 celdas podadas [X] en (1,2) y (2,2) -> 7 celdas válidas.
	// Ninguna celda debe descartarse (C8: len(res.Stats) == 7).
	axes := []GridAxis{
		{Name: "ema_fast", Size: 3, IsCategorical: false},
		{Name: "ema_slow", Size: 3, IsCategorical: false},
	}

	cells := []CellInput{
		{LinearIndex: 0, Coords: []int{0, 0}, CenterScore: 1.0, EffectiveMaxDD: 0.10, TotalTrades: 20, TradesHash: "h00"},
		{LinearIndex: 1, Coords: []int{0, 1}, CenterScore: 1.8, EffectiveMaxDD: 0.10, TotalTrades: 20, TradesHash: "h01"},
		{LinearIndex: 2, Coords: []int{0, 2}, CenterScore: 1.4, EffectiveMaxDD: 0.10, TotalTrades: 20, TradesHash: "h02"},
		{LinearIndex: 3, Coords: []int{1, 0}, CenterScore: 1.6, EffectiveMaxDD: 0.10, TotalTrades: 20, TradesHash: "h10"},
		{LinearIndex: 4, Coords: []int{1, 1}, CenterScore: 2.0, EffectiveMaxDD: 0.12, TotalTrades: 25, TradesHash: "h11"}, // centro
		// (1,2) podada [X] -> no existe en cells
		{LinearIndex: 5, Coords: []int{2, 0}, CenterScore: 1.2, EffectiveMaxDD: 0.10, TotalTrades: 20, TradesHash: "h20"},
		{LinearIndex: 6, Coords: []int{2, 1}, CenterScore: 2.2, EffectiveMaxDD: 0.10, TotalTrades: 20, TradesHash: "h21"},
		// (2,2) podada [X]
	}

	cfg := PlateauConfig{
		TargetMetric:    MetricSortino,
		MinTrades:       5,
		MaxDDLimit:      0.40,
		PlateauFraction: 0.25,
		RejectCorners:   true,
	}

	res := EvaluatePlateau(axes, cells, cfg)
	if len(res.Stats) != len(cells) {
		t.Fatalf("Acuerdo C8 (cero descarte): esperadas %d celdas, obtenidas %d", len(cells), len(res.Stats))
	}

	// Celda centro (1,1) -> índice 4:
	// Vecinas ortogonales posibles: (0,1)=1.8, (2,1)=2.2, (1,0)=1.6, (1,2)=[X] podada.
	// MaxOrthoNeighbors = 4, ExistingNeighbors = 3, NeighborCoverage = 3/4 = 0.75.
	// Mediana de vecinas [1.6, 1.8, 2.2] = 1.8.
	// Opción 8B: PenalizedPlateauScore = 1.8 * (0.5 + 0.5*0.75) = 1.8 * 0.875 = 1.575.
	center := res.Stats[4]
	if center.MaxOrthoNeighbors != 4 {
		t.Fatalf("center.MaxOrthoNeighbors esperado 4, obtenido %d", center.MaxOrthoNeighbors)
	}
	if center.ExistingNeighbors != 3 {
		t.Fatalf("center.ExistingNeighbors esperado 3 (celda podada [X] excluida), obtenido %d", center.ExistingNeighbors)
	}
	if center.ValidNeighbors != 3 {
		t.Fatalf("center.ValidNeighbors esperado 3, obtenido %d", center.ValidNeighbors)
	}
	assertNearFloat(t, "center.NeighborCoverage", center.NeighborCoverage, 0.75, 1e-8)
	assertNearFloat(t, "center.NeighborhoodMedian", center.NeighborhoodMedian, 1.8, 1e-8)
	assertNearFloat(t, "center.PenalizedPlateauScore (Opción 8B)", center.PenalizedPlateauScore, 1.575, 1e-8)
	if center.IsCorner || !center.PassedPlateau {
		t.Fatalf("centro (1,1) no debía ser esquina y debía aprobar meseta: isCorner=%v passed=%v", center.IsCorner, center.PassedPlateau)
	}

	// Esquina (0,0) -> índice 0: marcada IsCorner=true, PassedPlateau=false con RejectCorners=true, pero PRESENTE en Stats.
	corner := res.Stats[0]
	if !corner.IsCorner || corner.PassedPlateau {
		t.Fatalf("esquina (0,0) debía marcarse IsCorner=true y PassedPlateau=false: %+v", corner)
	}
}

func TestEvaluatePlateau_BoolAxisCategoricalAndInertAxes(t *testing.T) {
	t.Run("eje_bool_es_categorico_y_no_mezcla_true_con_false", func(t *testing.T) {
		axes := []GridAxis{
			{Name: "ema_fast", Size: 3, IsCategorical: false},
			{Name: "use_filter", Size: 2, IsCategorical: true}, // bool: partición categórica
		}
		var cells []CellInput
		idx := int64(0)
		for b := 0; b < 2; b++ {
			for x := 0; x < 3; x++ {
				score := 2.0
				if b == 1 {
					score = -5.0 // la rama bool=true es mala; NO debe contaminar la meseta de bool=false!
				}
				cells = append(cells, CellInput{
					LinearIndex:    idx,
					Coords:         []int{x, b},
					CenterScore:    score,
					EffectiveMaxDD: 0.10,
					TotalTrades:    15,
					TradesHash:     fmt.Sprintf("h_%d_%d", x, b),
				})
				idx++
			}
		}

		res := EvaluatePlateau(axes, cells, PlateauConfig{
			TargetMetric:    MetricSortino,
			PlateauFraction: 0.25,
			RejectCorners:   false,
		})
		if len(res.Stats) != len(cells) {
			t.Fatalf("len(Stats) esperado %d, obtenido %d", len(cells), len(res.Stats))
		}
		// Celda (x=1, b=0) está en índice 1: solo 1 eje continuo -> MaxOrthoNeighbors == 2, ExistingNeighbors == 2,
		// y su NeighborhoodMedian debe ser 2.0 (sin contaminarse con -5.0 de b=1!).
		c := res.Stats[1]
		if c.MaxOrthoNeighbors != 2 || c.ExistingNeighbors != 2 {
			t.Fatalf("eje bool no debía sumar direcciones continuas: max=%d existing=%d", c.MaxOrthoNeighbors, c.ExistingNeighbors)
		}
		assertNearFloat(t, "NeighborhoodMedian sin contaminación bool", c.NeighborhoodMedian, 2.0, 1e-8)
		if !c.PassedPlateau {
			t.Fatal("celda (1, false) debía aprobar meseta en su partición categórica")
		}
	})

	t.Run("deteccion_y_exclusion_de_eje_inerte", func(t *testing.T) {
		axes := []GridAxis{
			{Name: "ema_fast", Size: 3, IsCategorical: false},
			{Name: "unused_param", Size: 2, IsCategorical: false}, // eje inerte: mismo TradesHash en ambos valores
		}
		var cells []CellInput
		idx := int64(0)
		for x := 0; x < 3; x++ {
			for y := 0; y < 2; y++ {
				cells = append(cells, CellInput{
					LinearIndex:    idx,
					Coords:         []int{x, y},
					CenterScore:    1.5,
					EffectiveMaxDD: 0.10,
					TotalTrades:    10,
					TradesHash:     fmt.Sprintf("hash_only_x_%d", x), // invariante respecto a y!
				})
				idx++
			}
		}
		inert := DetectInertAxes(axes, cells)
		if len(inert) != 2 || inert[0] || !inert[1] {
			t.Fatalf("DetectInertAxes debía marcar [false, true], obtenido %v", inert)
		}
		res := EvaluatePlateau(axes, cells, PlateauConfig{TargetMetric: MetricCalmar, PlateauFraction: 0.25})
		if len(res.InertAxes) != 1 || res.InertAxes[0] != "unused_param" {
			t.Fatalf("res.InertAxes esperado [unused_param], obtenido %v", res.InertAxes)
		}
		// Excluido el eje inerte, queda 1 eje continuo activo -> MaxOrthoNeighbors == 2
		if res.Stats[2].MaxOrthoNeighbors != 2 {
			t.Fatalf("MaxOrthoNeighbors debía excluir eje inerte (esperado 2), obtenido %d", res.Stats[2].MaxOrthoNeighbors)
		}
	})
}

func TestComputeTradesHash_DistinguishesOpenAtEndEntryDates(t *testing.T) {
	// Dos estrategias Buy & Hold condicional que quedaron abiertas al cierre (OpenAtEnd == true)
	// pero entraron en fechas distintas: ComputeTradesHash DEBE producir hashes distintos (Acuerdo C8).
	t1 := domain.NewTimestamp(time.Date(2020, 2, 1, 0, 0, 0, 0, time.UTC).UnixMilli())
	t2 := domain.NewTimestamp(time.Date(2020, 3, 1, 0, 0, 0, 0, time.UTC).UnixMilli())

	l1 := ledger.NewLedger("BTCUSDT", domain.NewAmount(1000.0), 8)
	l1.LockMargin(1, t1, domain.NewAmount(500.0), domain.NewAmount(0.5), domain.NewAmount(0.6))

	l2 := ledger.NewLedger("BTCUSDT", domain.NewAmount(1000.0), 8)
	l2.LockMargin(1, t2, domain.NewAmount(500.0), domain.NewAmount(0.5), domain.NewAmount(0.6))

	h1 := metrics.ComputeTradesHash(l1.Entries)
	h2 := metrics.ComputeTradesHash(l2.Entries)

	if h1 == "" || h2 == "" {
		t.Fatalf("ComputeTradesHash no puede retornar cadena vacía: h1=%q h2=%q", h1, h2)
	}
	if h1 == h2 {
		t.Fatalf("Acuerdo C8 violado: dos celdas OpenAtEnd con fechas de entrada distintas produjeron el mismo TradesHash (%s)", h1)
	}
}
