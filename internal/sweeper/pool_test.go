package sweeper

import (
	"context"
	"math"
	"os"
	"path/filepath"
	"reflect"
	"testing"

	"sr-aurum/internal/storage/sqlite"
	"sr-aurum/pkg/domain"
)

// buildSyntheticMultiRegime1m generates 1m candles across [startMs, startMs + totalDays) with 3 distinct regimes:
// days [0..bullEndDay): strong uptrend (BULL), days [bullEndDay..bearEndDay): strong downtrend (BEAR),
// days [bearEndDay..totalDays): oscillating sideways wave (LATERAL).
func buildSyntheticMultiRegime1m(startMs domain.Timestamp, totalDays int, bullEndDay, bearEndDay int) []domain.Candle {
	const minsPerDay = 24 * 60
	totalMins := totalDays * minsPerDay
	candles := make([]domain.Candle, totalMins)

	price := 10000.0
	for i := 0; i < totalMins; i++ {
		day := i / minsPerDay
		var drift float64
		switch {
		case day < bullEndDay:
			drift = 0.25
		case day < bearEndDay:
			drift = -0.35
		default:
			drift = 0.0
		}
		wave := 120.0 * math.Sin(float64(i)/180.0*2.0*math.Pi)
		price += drift
		if price < 1000.0 {
			price = 1000.0
		}
		mid := price + wave
		openP := mid - 5.0
		closeP := mid + 5.0
		if i%2 == 1 {
			openP, closeP = closeP, openP
		}
		highP := math.Max(openP, closeP) + 15.0
		lowP := math.Min(openP, closeP) - 15.0

		candles[i] = domain.Candle{
			Timestamp: startMs.Add(int64(i) * domain.MinuteInMs),
			Open:      domain.NewPrice(openP),
			High:      domain.NewPrice(highP),
			Low:       domain.NewPrice(lowP),
			Close:     domain.NewPrice(closeP),
			Volume:    domain.NewQty(2.0),
		}
	}
	return candles
}

func seedTestMarketDB(t *testing.T, dbPath string, venue domain.VenueType, symbol domain.Symbol, candles []domain.Candle) {
	t.Helper()
	db, err := sqlite.OpenMarketReadWrite(dbPath)
	if err != nil {
		t.Fatalf("OpenMarketReadWrite falló: %v", err)
	}
	defer db.Close()

	repo := sqlite.NewMarketRepo(db, false)
	if err := repo.InsertCandles(context.Background(), venue, symbol, candles); err != nil {
		t.Fatalf("InsertCandles falló: %v", err)
	}
}

func TestLoadSharedDataset_BoundedToSelectedFoldsR3(t *testing.T) {
	dbStart := tsUTC(2020, 1, 1, 0)
	allCandles := buildSyntheticMultiRegime1m(dbStart, 16, 6, 11)
	dbPath := filepath.Join(t.TempDir(), "market.db")
	seedTestMarketDB(t, dbPath, domain.VenueSpot, "BTCUSDT", allCandles)

	loadStart := tsUTC(2020, 1, 5, 0)
	endMs := tsUTC(2020, 1, 12, 0)
	reqTFs := []domain.Timeframe{domain.TF1m, domain.TF1h, domain.TF4h}

	ds, err := LoadSharedDataset(context.Background(), dbPath, domain.VenueSpot, "BTCUSDT", loadStart, endMs, reqTFs)
	if err != nil {
		t.Fatalf("LoadSharedDataset falló: %v", err)
	}
	if ds == nil {
		t.Fatal("LoadSharedDataset retornó nil")
	}

	c1m := ds.ByTF[domain.TF1m].Candles
	wantCount1m := 7 * 24 * 60
	if len(c1m) != wantCount1m {
		t.Fatalf("Refuerzo R3: esperadas %d velas 1m acotadas a [Jan 5, Jan 12), cargadas %d", wantCount1m, len(c1m))
	}
	if c1m[0].Timestamp < loadStart || c1m[len(c1m)-1].CloseTime(domain.MinuteInMs) > endMs {
		t.Fatalf("rango cargado escapó de [%d, %d): [%d .. %d]",
			loadStart, endMs, c1m[0].Timestamp, c1m[len(c1m)-1].CloseTime(domain.MinuteInMs))
	}
	for _, tf := range reqTFs {
		tfData, ok := ds.ByTF[tf]
		if !ok || len(tfData.Candles) == 0 || len(tfData.Close) != len(tfData.Candles) {
			t.Fatalf("timeframe %s no fue pre-resampleado/pre-extraído correctamente: len=%d", tf, len(tfData.Candles))
		}
	}
}

func TestRunSweep_DeterministicParity1Vs12WorkersAndRegimesM2(t *testing.T) {
	paths, _ := copyConfigTree(t)

	dbStart := tsUTC(2020, 1, 1, 0)
	allCandles := buildSyntheticMultiRegime1m(dbStart, 22, 10, 15)
	if err := os.MkdirAll(paths.DataDir, 0o755); err != nil {
		t.Fatalf("error creando data dir: %v", err)
	}
	seedTestMarketDB(t, paths.MarketDBPath(), domain.VenueSpot, "BTCUSDT", allCandles)

	sweepYAML := `sweep_id: "swp_00000002"
label: "parity_1_vs_12_workers"
profile_ref: "usr_00000001/prof_00000001"
sleeve_id: "slv_00000001"

max_combinations: 100
on_constraint_violation: "skip"

execution:
  workers: 12
  feature_cache_max_mb: 128
  initial_ledger_cap: 512

window:
  mode: "IS_PERIODS"
  start: "2020-01-06T00:00:00Z"
  end: "2020-01-21T00:00:00Z"
  warmup_days: 2
  period_days: 5
  fixed_is_end: ""

params:
  tf_fast:    "1h"
  tf_slow:    "4h"
  rsi_period: [7, 14]
  ema_fast:   9
  ema_slow:   [21, 50]
  sl_pct:     "0.05"
  tp_pct:     ["0.10", "0.20"]

filters:
  - {left: "$tp_pct", op: "ratio_gte", right: "$sl_pct", factor: "1.5"}
  - {left: "$ema_slow", op: "diff_gte", right: "$ema_fast", min_diff: 12}

plateau:
  target_metric: "sortino"
  min_trades: 0
  low_freq_max_trades_per_year: 10
  max_dd_limit: "0.40"
  plateau_fraction: "0.25"
  reject_corners: false
  bull_cagr_threshold: "0.20"
  bear_cagr_threshold: "-0.20"
`
	sweepPath := filepath.Join(paths.SweepsDir(), "swp_00000002.yaml")
	if err := os.WriteFile(sweepPath, []byte(sweepYAML), 0o644); err != nil {
		t.Fatalf("error escribiendo swp_00000002.yaml: %v", err)
	}

	plan, err := PlanSweep(PlanOptions{
		Paths:        paths,
		CallerUserID: "usr_00000001",
		SweepID:      "swp_00000002",
	})
	if err != nil {
		t.Fatalf("PlanSweep falló: %v", err)
	}

	ctx := context.Background()
	res1, err := RunSweep(ctx, plan, RunOptions{Workers: 1, MarketDBPath: paths.MarketDBPath()})
	if err != nil {
		t.Fatalf("RunSweep(workers=1) falló: %v", err)
	}
	res12, err := RunSweep(ctx, plan, RunOptions{Workers: 12, MarketDBPath: paths.MarketDBPath()})
	if err != nil {
		t.Fatalf("RunSweep(workers=12) falló: %v", err)
	}
	if res1 == nil || res12 == nil {
		t.Fatal("RunSweep retornó resultado nil")
	}

	wantLoadStart := tsUTC(2020, 1, 4, 0)
	wantEnd := tsUTC(2020, 1, 21, 0)
	if res1.LoadedMinTs < wantLoadStart || res1.LoadedMaxTs >= wantEnd {
		t.Fatalf("Refuerzo R3: RunSweep cargó fuera de [%d, %d): [%d .. %d]",
			wantLoadStart, wantEnd, res1.LoadedMinTs, res1.LoadedMaxTs)
	}

	if len(res1.Windows) != 3 {
		t.Fatalf("esperados 3 períodos IS, obtenidos %d", len(res1.Windows))
	}
	regimes := map[domain.MarketRegime]int{}
	for _, w := range res1.Windows {
		regimes[w.Regime]++
	}
	if regimes[domain.RegimeBull] == 0 || regimes[domain.RegimeBear] == 0 || regimes[domain.RegimeLateral] == 0 {
		t.Fatalf("se esperaban períodos BULL, BEAR y LATERAL, obtenido %+v (windows=%+v)", regimes, res1.Windows)
	}

	if len(res1.Cells) != 8 || len(res12.Cells) != 8 {
		t.Fatalf("esperadas 8 celdas en ambos runs, obtenido 1w=%d 12w=%d", len(res1.Cells), len(res12.Cells))
	}

	if !reflect.DeepEqual(res1.Windows, res12.Windows) {
		t.Fatalf("divergencia en Windows entre 1w y 12w:\n1w=%+v\n12w=%+v", res1.Windows, res12.Windows)
	}
	if !reflect.DeepEqual(res1.InertAxes, res12.InertAxes) {
		t.Fatalf("divergencia en InertAxes entre 1w y 12w: %v vs %v", res1.InertAxes, res12.InertAxes)
	}
	for i := range res1.Cells {
		c1 := res1.Cells[i]
		c12 := res12.Cells[i]
		if !reflect.DeepEqual(c1.ByWindow, c12.ByWindow) {
			t.Fatalf("celda[%d] ByWindow divergió entre 1w y 12w", i)
		}
		if c1.ISGlobal != c12.ISGlobal || c1.ISBull != c12.ISBull || c1.ISBear != c12.ISBear || c1.ISLateral != c12.ISLateral {
			t.Fatalf("celda[%d] agregados/rankings por régimen divergieron entre 1w y 12w", i)
		}
		if c1.ProfileTag != c12.ProfileTag || c1.Plateau != c12.Plateau {
			t.Fatalf("celda[%d] ProfileTag o Plateau divergió entre 1w y 12w", i)
		}
		if c1.ISGlobal.Rank < 1 || c1.ISGlobal.Rank > 8 {
			t.Fatalf("celda[%d] ISGlobal.Rank fuera de [1..8]: %d", i, c1.ISGlobal.Rank)
		}
	}
}
