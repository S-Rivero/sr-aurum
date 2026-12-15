package report

import (
	"context"
	"os"
	"path/filepath"
	"strings"
	"testing"

	"sr-aurum/internal/config"
	"sr-aurum/internal/research/metrics"
	"sr-aurum/internal/research/plateau"
	"sr-aurum/internal/sweeper"
	"sr-aurum/pkg/domain"
)

func TestBuildDashboardFromSQLite_GeneratesUnifiedHTMLWithMLAndBootstrap(t *testing.T) {
	dir := t.TempDir()
	dbPath := filepath.Join(dir, "research.db")
	outHTML := filepath.Join(dir, "dashboard.html")

	// Construir SweepResult sintético realista con 9 celdas (3x3) y 4 períodos para poblar research.db.
	windows := []sweeper.WindowMeta{
		{WindowID: "P1_IS", FoldIndex: 0, Kind: "IS", EvalStartMs: 1_600_000_000_000, EndMs: 1_615_552_000_000, Regime: domain.RegimeBull, BuyAndHoldCAGR: 0.40, BuyAndHoldDD: 0.15},
		{WindowID: "P2_IS", FoldIndex: 1, Kind: "IS", EvalStartMs: 1_615_552_000_000, EndMs: 1_631_104_000_000, Regime: domain.RegimeBear, BuyAndHoldCAGR: -0.35, BuyAndHoldDD: 0.45},
		{WindowID: "P3_IS", FoldIndex: 2, Kind: "IS", EvalStartMs: 1_631_104_000_000, EndMs: 1_646_656_000_000, Regime: domain.RegimeLateral, BuyAndHoldCAGR: 0.02, BuyAndHoldDD: 0.12},
		{WindowID: "P4_IS", FoldIndex: 3, Kind: "IS", EvalStartMs: 1_646_656_000_000, EndMs: 1_662_208_000_000, Regime: domain.RegimeBull, BuyAndHoldCAGR: 0.50, BuyAndHoldDD: 0.18},
	}

	var cells []sweeper.CellSweepResult
	cellID := int64(0)
	for _, fast := range []int64{10, 20, 30} {
		for _, slow := range []int64{50, 100, 150} {
			score := 0.8 + float64(fast)/100.0 + float64(slow)/500.0
			byWin := make([]metrics.RunMetrics, len(windows))
			for wIdx, w := range windows {
				cagr := 0.25
				if w.Regime == domain.RegimeBear {
					cagr = -0.05
				} else if w.Regime == domain.RegimeLateral {
					cagr = 0.04
				}
				byWin[wIdx] = metrics.RunMetrics{
					TotalTrades:        12,
					ClosedTrades:       12,
					TradesPerYear:      24,
					CAGR:               cagr,
					EffectiveMaxDD:     0.14,
					Calmar:             score,
					ExposurePct:        0.45,
					AvgHoldHours:       72.5,
					MaxLosingStreak:    3,
					FeesFundingDragPct: 0.012,
					ProfileTag:         metrics.ProfileBalanced,
					TradesHash:         "abc123",
				}
			}
			cells = append(cells, sweeper.CellSweepResult{
				Cell: sweeper.GridCell{
					LinearIndex: cellID,
					Overrides: map[string]config.RawScalar{
						"ema_fast": {Present: true, Tag: "!!int", Value: intStr(fast)},
						"ema_slow": {Present: true, Tag: "!!int", Value: intStr(slow)},
					},
				},
				ByWindow:   byWin,
				ISGlobal:   sweeper.RegimeBucketStats{PeriodsCount: 4, ActivePeriods: 4, PositiveCount: 3, MedianScore: score, MedianCAGR: 0.14, WorstMaxDD: 0.18},
				ISBull:     sweeper.RegimeBucketStats{PeriodsCount: 2, ActivePeriods: 2, PositiveCount: 2, MedianCAGR: 0.25},
				ISBear:     sweeper.RegimeBucketStats{PeriodsCount: 1, ActivePeriods: 1, PositiveCount: 0, MedianCAGR: -0.05},
				ISLateral:  sweeper.RegimeBucketStats{PeriodsCount: 1, ActivePeriods: 1, PositiveCount: 1, MedianCAGR: 0.04},
				ProfileTag: metrics.ProfileBalanced,
				Plateau: plateau.CellPlateauStats{
					CenterScore:           score,
					NeighborhoodMedian:    score * 0.95,
					ExistingNeighbors:     2,
					MaxOrthoNeighbors:     4,
					ValidNeighbors:        2,
					NeighborCoverage:      0.5,
					PenalizedPlateauScore: score * 0.85,
					PassedPlateau:         fast >= 20,
				},
			})
			cellID++
		}
	}

	res := &sweeper.SweepResult{
		Plan: sweeper.SweepPlan{
			SweepConfig: config.SweepConfigYAML{
				SweepID: config.QuotedString{Value: "swp_test_dash"},
				Label:   "Dashboard Test Sweep",
				Window:  config.SweepWindowYAML{Mode: config.QuotedString{Value: "IS_PERIODS"}},
				Plateau: config.SweepPlateauYAML{TargetMetric: config.QuotedString{Value: "calmar"}},
			},
			Sleeve: config.ResolvedSleeve{
				SleeveID:    "slv_1",
				Venue:       domain.VenueSpot,
				Symbol:      "BTCUSDT",
				TemplateRef: "strat_test@v1",
			},
		},
		Windows: windows,
		Cells:   cells,
	}

	ctx := context.Background()
	if err := sweeper.SaveSweepToSQLite(ctx, dbPath, res); err != nil {
		t.Fatalf("SaveSweepToSQLite falló: %v", err)
	}

	payload, err := BuildDashboardFromSQLite(ctx, DashboardOptions{
		ResearchDBPath: dbPath,
		SweepID:        "swp_test_dash",
		OutputHTMLPath: outHTML,
		BootstrapSims:  300,
		BootstrapBlock: 2,
	})
	if err != nil {
		t.Fatalf("BuildDashboardFromSQLite falló: %v", err)
	}
	if len(payload.Cells) != 9 || len(payload.Periods) != 4 {
		t.Fatalf("conteos inesperados: cells=%d periods=%d", len(payload.Cells), len(payload.Periods))
	}
	if payload.MLAudit == nil {
		t.Fatal("se esperaba MLAudit poblado para 9 celdas con 2 ejes numéricos")
	}
	if payload.Bootstrap == nil || payload.Bootstrap.Simulations != 300 {
		t.Fatalf("se esperaba Bootstrap poblado con 300 sims, recibido: %+v", payload.Bootstrap)
	}

	raw, err := os.ReadFile(outHTML)
	if err != nil {
		t.Fatalf("error leyendo HTML generado: %v", err)
	}
	htmlStr := string(raw)
	for _, needle := range []string{"swp_test_dash", "chSens", "chHM", "chFan", "tblBoot", "tblCells"} {
		if !strings.Contains(htmlStr, needle) {
			t.Fatalf("HTML generado no contiene el elemento esperado %q", needle)
		}
	}
}

func intStr(v int64) string {
	if v == 10 {
		return "10"
	}
	if v == 20 {
		return "20"
	}
	if v == 30 {
		return "30"
	}
	if v == 50 {
		return "50"
	}
	if v == 100 {
		return "100"
	}
	return "150"
}
