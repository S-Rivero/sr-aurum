package sweeper

import (
	"context"
	"os"
	"path/filepath"
	"testing"
	"time"

	"sr-aurum/internal/config"
	"sr-aurum/internal/storage"
	"sr-aurum/pkg/domain"
)

// BenchmarkSweeper_1000Runs mide el throughput (corridas/seg) y huella de memoria del worker pool en 12 hilos
// ejecutando 1.000 corridas sobre SharedDataset Zero-Copy.
func BenchmarkSweeper_1000Runs(b *testing.B) {
	src := filepath.Join("..", "..", "config")
	tmp := b.TempDir()
	dstCfg := filepath.Join(tmp, "config")
	err := filepath.Walk(src, func(path string, info os.FileInfo, walkErr error) error {
		if walkErr != nil {
			return walkErr
		}
		rel, err := filepath.Rel(src, path)
		if err != nil {
			return err
		}
		target := filepath.Join(dstCfg, rel)
		if info.IsDir() {
			return os.MkdirAll(target, 0o755)
		}
		data, err := os.ReadFile(path)
		if err != nil {
			return err
		}
		return os.WriteFile(target, data, 0o644)
	})
	if err != nil {
		b.Fatalf("error copiando config: %v", err)
	}

	sweepYAML := `sweep_id: "swp_00000009"
label: "bench_1000_runs"
profile_ref: "usr_00000001/prof_00000001"
sleeve_id: "slv_00000001"

max_combinations: 2000
on_constraint_violation: "skip"

execution:
  workers: 12
  feature_cache_max_mb: 256
  initial_ledger_cap: 512

window:
  mode: "IS_PERIODS"
  start: "2020-01-03T00:00:00Z"
  end: "2020-01-10T00:00:00Z"
  warmup_days: 2
  period_days: 7
  fixed_is_end: ""

params:
  tf_fast:    "1h"
  tf_slow:    "4h"
  rsi_period: {min: 7, max: 35, step: 7}
  ema_fast:   9
  ema_slow:   {min: 21, max: 111, step: 10}
  sl_pct:     ["0.02", "0.03", "0.04", "0.05"]
  tp_pct:     ["0.10", "0.15", "0.20", "0.25", "0.30"]

filters: []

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
	paths := config.Paths{ConfigDir: dstCfg, DataDir: filepath.Join(tmp, "data")}
	sPath := filepath.Join(paths.SweepsDir(), "swp_00000009.yaml")
	if err := os.WriteFile(sPath, []byte(sweepYAML), 0o644); err != nil {
		b.Fatalf("error escribiendo sweep bench: %v", err)
	}

	plan, err := PlanSweep(PlanOptions{
		Paths:        paths,
		CallerUserID: "usr_00000001",
		SweepID:      "swp_00000009",
	})
	if err != nil {
		b.Fatalf("PlanSweep bench falló: %v", err)
	}

	loadStart := tsUTC(2020, 1, 1, 0)
	endMs := tsUTC(2020, 1, 10, 0)
	c1m := buildSyntheticMultiRegime1m(loadStart, 9, 5, 7)
	c1h, err := storage.Resample(c1m, domain.TF1h)
	if err != nil {
		b.Fatal(err)
	}
	c4h, err := storage.Resample(c1m, domain.TF4h)
	if err != nil {
		b.Fatal(err)
	}
	ds := &SharedDataset{
		Venue:       domain.VenueSpot,
		Symbol:      "BTCUSDT",
		LoadStartMs: loadStart,
		EndMs:       endMs,
		ByTF: map[domain.Timeframe]SharedTFData{
			domain.TF1m: NewSharedTFData(c1m),
			domain.TF1h: NewSharedTFData(c1h),
			domain.TF4h: NewSharedTFData(c4h),
		},
	}

	ctx := context.Background()
	b.ReportAllocs()
	b.ResetTimer()
	start := time.Now()
	for i := 0; i < b.N; i++ {
		res, err := RunSweep(ctx, plan, RunOptions{Workers: 12, Dataset: ds})
		if err != nil {
			b.Fatalf("RunSweep bench falló: %v", err)
		}
		if res == nil || len(res.Cells) != 1000 {
			b.Fatalf("esperadas 1000 celdas en bench, obtenido %v", res)
		}
	}
	elapsed := time.Since(start).Seconds()
	if elapsed > 0 {
		b.ReportMetric(float64(b.N*1000)/elapsed, "runs/sec")
	}
}
