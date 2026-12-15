package sweeper

import (
	"context"
	"fmt"
	"math"
	"os"
	"path/filepath"
	"strings"
	"testing"
	"time"

	"sr-aurum/pkg/domain"
)

func TestRunSweep_DailyNativeFromStooqCSV(t *testing.T) {
	paths, _ := copyConfigTree(t)

	// Generar CSV diario Stooq (lunes-viernes) de 160 días hábiles desde 2020-01-02.
	var sb strings.Builder
	sb.WriteString("Date,Open,High,Low,Close,Volume\n")
	cur := time.Date(2020, 1, 2, 0, 0, 0, 0, time.UTC)
	price := 300.0
	written := 0
	for written < 160 {
		if cur.Weekday() == time.Saturday || cur.Weekday() == time.Sunday {
			cur = cur.AddDate(0, 0, 1)
			continue
		}
		drift := 0.8
		if written%30 >= 20 {
			drift = -1.9
		}
		openP := price
		closeP := math.Max(100.0, price+drift+1.2*math.Sin(float64(written)/4.0))
		highP := math.Max(openP, closeP) + 2.5
		lowP := math.Min(openP, closeP) - 2.5
		price = closeP
		sb.WriteString(fmt.Sprintf("%s,%.2f,%.2f,%.2f,%.2f,50000000\n",
			cur.Format("2006-01-02"), openP, highP, lowP, closeP))
		cur = cur.AddDate(0, 0, 1)
		written++
	}
	csvPath := filepath.Join(t.TempDir(), "SPY.csv")
	if err := os.WriteFile(csvPath, []byte(sb.String()), 0o644); err != nil {
		t.Fatalf("error escribiendo SPY.csv: %v", err)
	}

	// Sweep usando exclusivamente timeframe 1d (tf_fast=1d, tf_slow=1d) sin velas 1m ni market.db.
	sweepYAML := `sweep_id: "swp_00000009"
label: "daily_native_stooq_test"
profile_ref: "usr_00000001/prof_00000001"
sleeve_id: "slv_00000001"

max_combinations: 20
on_constraint_violation: "skip"

execution:
  workers: 2
  feature_cache_max_mb: 64
  initial_ledger_cap: 256

window:
  mode: "IS_PERIODS"
  start: "2020-03-02T00:00:00Z"
  end: "2020-07-31T00:00:00Z"
  warmup_days: 45
  period_days: 75
  fixed_is_end: ""

params:
  tf_fast:    "1d"
  tf_slow:    "1d"
  rsi_period: [7, 14]
  ema_fast:   5
  ema_slow:   [12, 20]
  sl_pct:     "0.05"
  tp_pct:     "0.12"

filters:
  - {left: "$ema_slow", op: "diff_gte", right: "$ema_fast", min_diff: 5}

plateau:
  target_metric: "calmar"
  min_trades: 0
  low_freq_max_trades_per_year: 10
  max_dd_limit: "0.40"
  plateau_fraction: "0.25"
  reject_corners: false
  bull_cagr_threshold: "0.20"
  bear_cagr_threshold: "-0.20"
`
	sweepPath := filepath.Join(paths.SweepsDir(), "swp_00000009.yaml")
	if err := os.WriteFile(sweepPath, []byte(sweepYAML), 0o644); err != nil {
		t.Fatalf("error escribiendo swp_00000009.yaml: %v", err)
	}

	plan, err := PlanSweep(PlanOptions{
		Paths:        paths,
		CallerUserID: "usr_00000001",
		SweepID:      "swp_00000009",
	})
	if err != nil {
		t.Fatalf("PlanSweep falló: %v", err)
	}

	ds, err := LoadSharedDailyDataset(csvPath, domain.VenueSpot, "SPY", 0, 0)
	if err != nil {
		t.Fatalf("LoadSharedDailyDataset falló: %v", err)
	}
	if _, has1m := ds.ByTF[domain.TF1m]; has1m {
		t.Fatal("LoadSharedDailyDataset no debía requerir ni poblar TF1m")
	}

	res, err := RunSweep(context.Background(), plan, RunOptions{
		Workers: 2,
		Dataset: ds,
	})
	if err != nil {
		t.Fatalf("RunSweep en modo 1d nativo falló: %v", err)
	}
	if len(res.Cells) != 4 {
		t.Fatalf("esperadas 4 celdas en sweep 1d nativo, obtenidas %d", len(res.Cells))
	}
	if len(res.Windows) == 0 {
		t.Fatal("esperados períodos evaluados > 0")
	}
}
