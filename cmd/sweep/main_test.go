package main

import (
	"bytes"
	"context"
	"math"
	"os"
	"path/filepath"
	"strings"
	"testing"
	"time"

	"sr-aurum/internal/config"
	"sr-aurum/internal/storage/sqlite"
	"sr-aurum/pkg/domain"
)

func copyRepoConfigToTemp(t *testing.T) (config.Paths, string) {
	t.Helper()
	src := filepath.Join("..", "..", "config")
	tmp := t.TempDir()
	dstCfg := filepath.Join(tmp, "config")
	dstData := filepath.Join(tmp, "data")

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
		t.Fatalf("error copiando config/ de prueba: %v", err)
	}
	return config.Paths{ConfigDir: dstCfg, DataDir: dstData}, tmp
}

func buildCLISynthetic1m(startMs domain.Timestamp, totalDays int) []domain.Candle {
	const minsPerDay = 24 * 60
	totalMins := totalDays * minsPerDay
	candles := make([]domain.Candle, totalMins)
	price := 10000.0
	for i := 0; i < totalMins; i++ {
		day := i / minsPerDay
		var drift float64
		switch {
		case day < 10:
			drift = 0.25
		case day < 15:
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
		candles[i] = domain.Candle{
			Timestamp: startMs.Add(int64(i) * domain.MinuteInMs),
			Open:      domain.NewPrice(openP),
			High:      domain.NewPrice(math.Max(openP, closeP) + 15.0),
			Low:       domain.NewPrice(math.Min(openP, closeP) - 15.0),
			Close:     domain.NewPrice(closeP),
			Volume:    domain.NewQty(2.0),
		}
	}
	return candles
}

func TestSweepCLI_PlanWithoutMarketDB(t *testing.T) {
	paths, _ := copyRepoConfigToTemp(t)
	if err := os.MkdirAll(paths.DataDir, 0o755); err != nil {
		t.Fatalf("error creando DataDir vacío: %v", err)
	}
	t.Setenv("AURUM_CONFIG_DIR", paths.ConfigDir)
	t.Setenv("AURUM_DATA_DIR", paths.DataDir)

	var stdout, stderr bytes.Buffer
	code := RunCLI([]string{"plan", "-sweep", "swp_00000001", "-user", "usr_00000001"}, &stdout, &stderr)
	if code != 0 {
		t.Fatalf("RunCLI(plan) esperaba código 0, obtenido %d (stderr=%s)", code, stderr.String())
	}
	out := stdout.String()
	if !strings.Contains(out, "swp_00000001") {
		t.Fatalf("salida de plan debía contener 'swp_00000001', obtenido:\n%s", out)
	}
	if !strings.Contains(out, "27") {
		t.Fatalf("salida de plan debía reportar 27 combinaciones válidas, obtenido:\n%s", out)
	}
	if _, err := os.Stat(paths.MarketDBPath()); !os.IsNotExist(err) {
		t.Fatalf("plan no debía crear ni abrir market.db (stat err=%v)", err)
	}
}

func TestSweepCLI_RunPersistsResearchDB(t *testing.T) {
	paths, _ := copyRepoConfigToTemp(t)
	if err := os.MkdirAll(paths.DataDir, 0o755); err != nil {
		t.Fatalf("error creando DataDir: %v", err)
	}
	t.Setenv("AURUM_CONFIG_DIR", paths.ConfigDir)
	t.Setenv("AURUM_DATA_DIR", paths.DataDir)

	dbStart := domain.NewTimestamp(time.Date(2020, 1, 1, 0, 0, 0, 0, time.UTC).UnixMilli())
	candles := buildCLISynthetic1m(dbStart, 22)
	mktDB, err := sqlite.OpenMarketReadWrite(paths.MarketDBPath())
	if err != nil {
		t.Fatalf("OpenMarketReadWrite falló: %v", err)
	}
	repo := sqlite.NewMarketRepo(mktDB, false)
	if err := repo.InsertCandles(context.Background(), domain.VenueSpot, "BTCUSDT", candles); err != nil {
		mktDB.Close()
		t.Fatalf("InsertCandles falló: %v", err)
	}
	mktDB.Close()

	sweepYAML := `sweep_id: "swp_00000002"
label: "cli_run_test"
profile_ref: "usr_00000001/prof_00000001"
sleeve_id: "slv_00000001"

max_combinations: 100
on_constraint_violation: "skip"

execution:
  workers: 4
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
	sPath := filepath.Join(paths.SweepsDir(), "swp_00000002.yaml")
	if err := os.WriteFile(sPath, []byte(sweepYAML), 0o644); err != nil {
		t.Fatalf("error escribiendo swp_00000002.yaml: %v", err)
	}

	var stdout, stderr bytes.Buffer
	code := RunCLI([]string{"run", "-sweep", "swp_00000002", "-user", "usr_00000001", "-workers", "4"}, &stdout, &stderr)
	if code != 0 {
		t.Fatalf("RunCLI(run) esperaba código 0, obtenido %d (stderr=%s)", code, stderr.String())
	}

	researchDB := paths.ResearchDBPath()
	if _, err := os.Stat(researchDB); err != nil {
		t.Fatalf("se esperaba creación de research.db en %s: %v", researchDB, err)
	}

	db, err := sqlite.OpenSQLiteReadWrite(researchDB)
	if err != nil {
		t.Fatalf("OpenSQLiteReadWrite falló: %v", err)
	}
	if db == nil {
		t.Fatal("OpenSQLiteReadWrite retornó db nil")
	}
	defer db.Close()

	checks := []struct {
		table string
		want  int
	}{
		{"sweep_runs", 1},
		{"sweep_periods", 3},
		{"sweep_cells", 8},
		{"sweep_cell_periods", 24},
	}
	for _, ch := range checks {
		var cnt int
		q := "SELECT COUNT(*) FROM " + ch.table + " WHERE sweep_id = 'swp_00000002'"
		if err := db.QueryRow(q).Scan(&cnt); err != nil {
			t.Fatalf("query sobre %s falló: %v", ch.table, err)
		}
		if cnt != ch.want {
			t.Fatalf("%s esperado %d filas, obtenido %d", ch.table, ch.want, cnt)
		}
	}

	// Validar subcomando report end-to-end generando el dashboard HTML desde research.db.
	dashPath := filepath.Join(t.TempDir(), "dashboard_test.html")
	stdout.Reset()
	stderr.Reset()
	repCode := RunCLI([]string{"report", "-db", researchDB, "-sweep", "swp_00000002", "-out", dashPath, "-sims", "200"}, &stdout, &stderr)
	if repCode != 0 {
		t.Fatalf("RunCLI(report) esperaba código 0, obtenido %d (stderr=%s)", repCode, stderr.String())
	}
	if _, err := os.Stat(dashPath); err != nil {
		t.Fatalf("dashboard HTML no generado en %s: %v", dashPath, err)
	}
}
