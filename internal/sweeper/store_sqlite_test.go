package sweeper

import (
	"context"
	"os"
	"path/filepath"
	"testing"

	"sr-aurum/internal/storage/sqlite"
	"sr-aurum/pkg/domain"
)

func TestSaveSweepToSQLite_FourTablesSQLQueriesAndIdempotency(t *testing.T) {
	paths, _ := copyConfigTree(t)

	dbStart := tsUTC(2020, 1, 1, 0)
	allCandles := buildSyntheticMultiRegime1m(dbStart, 22, 10, 15)
	if err := os.MkdirAll(paths.DataDir, 0o755); err != nil {
		t.Fatalf("error creando data dir: %v", err)
	}
	seedTestMarketDB(t, paths.MarketDBPath(), domain.VenueSpot, "BTCUSDT", allCandles)

	sweepYAML := `sweep_id: "swp_00000002"
label: "sqlite_store_test"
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
	res, err := RunSweep(ctx, plan, RunOptions{Workers: 4, MarketDBPath: paths.MarketDBPath()})
	if err != nil {
		t.Fatalf("RunSweep falló: %v", err)
	}

	mktStatBefore, err := os.Stat(paths.MarketDBPath())
	if err != nil {
		t.Fatalf("error inspeccionando market.db antes de SaveSweepToSQLite: %v", err)
	}

	researchDB := paths.ResearchDBPath()
	// Dos ejecuciones consecutivas para validar idempotencia transaccional (BEGIN IMMEDIATE / COMMIT).
	if err := SaveSweepToSQLite(ctx, researchDB, res); err != nil {
		t.Fatalf("primera llamada a SaveSweepToSQLite falló: %v", err)
	}
	if err := SaveSweepToSQLite(ctx, researchDB, res); err != nil {
		t.Fatalf("segunda llamada idempotente a SaveSweepToSQLite falló: %v", err)
	}

	mktStatAfter, err := os.Stat(paths.MarketDBPath())
	if err != nil {
		t.Fatalf("error inspeccionando market.db después de SaveSweepToSQLite: %v", err)
	}
	if mktStatBefore.Size() != mktStatAfter.Size() || !mktStatBefore.ModTime().Equal(mktStatAfter.ModTime()) {
		t.Fatalf("SaveSweepToSQLite no debe modificar market.db (size %d vs %d, mtime %v vs %v)",
			mktStatBefore.Size(), mktStatAfter.Size(), mktStatBefore.ModTime(), mktStatAfter.ModTime())
	}

	db, err := sqlite.OpenSQLiteReadWrite(researchDB)
	if err != nil {
		t.Fatalf("OpenSQLiteReadWrite(%s) falló: %v", researchDB, err)
	}
	if db == nil {
		t.Fatal("OpenSQLiteReadWrite retornó db nil")
	}
	defer db.Close()

	var runsCount, validCombos, lowFreqMax int
	if err := db.QueryRow(
		`SELECT COUNT(*), COALESCE(MAX(valid_combinations), 0), COALESCE(MAX(low_freq_max_trades_per_year), 0)
		 FROM sweep_runs WHERE sweep_id = 'swp_00000002'`,
	).Scan(&runsCount, &validCombos, &lowFreqMax); err != nil {
		t.Fatalf("query sobre sweep_runs falló: %v", err)
	}
	if runsCount != 1 || validCombos != 8 || lowFreqMax != 10 {
		t.Fatalf("sweep_runs inesperado: count=%d valid=%d lowFreq=%d", runsCount, validCombos, lowFreqMax)
	}

	var periodsCount int
	if err := db.QueryRow(`SELECT COUNT(*) FROM sweep_periods WHERE sweep_id = 'swp_00000002'`).Scan(&periodsCount); err != nil {
		t.Fatalf("query sobre sweep_periods falló: %v", err)
	}
	if periodsCount != 3 {
		t.Fatalf("sweep_periods esperado 3, obtenido %d", periodsCount)
	}

	var cellsCount int
	if err := db.QueryRow(`SELECT COUNT(*) FROM sweep_cells WHERE sweep_id = 'swp_00000002'`).Scan(&cellsCount); err != nil {
		t.Fatalf("query sobre sweep_cells falló: %v", err)
	}
	if cellsCount != 8 {
		t.Fatalf("sweep_cells esperado 8 (cero descartes), obtenido %d", cellsCount)
	}

	var cellPeriodsCount int
	if err := db.QueryRow(`SELECT COUNT(*) FROM sweep_cell_periods WHERE sweep_id = 'swp_00000002'`).Scan(&cellPeriodsCount); err != nil {
		t.Fatalf("query sobre sweep_cell_periods falló: %v", err)
	}
	if cellPeriodsCount != 24 {
		t.Fatalf("sweep_cell_periods esperado 24 (8x3), obtenido %d", cellPeriodsCount)
	}

	// Query analítica por clima + json_extract(params_json, '$.ema_fast').
	rows, err := db.Query(`
		SELECT cell_id, is_bull_cagr, is_bear_rank, json_extract(params_json, '$.ema_fast')
		FROM sweep_cells
		WHERE sweep_id = 'swp_00000002'
		ORDER BY penalized_plateau_score DESC`)
	if err != nil {
		t.Fatalf("query analítica por clima y json_extract falló: %v", err)
	}
	defer rows.Close()

	rowCount := 0
	for rows.Next() {
		var cellID, bearRank, emaFast int
		var bullCAGR float64
		if err := rows.Scan(&cellID, &bullCAGR, &bearRank, &emaFast); err != nil {
			t.Fatalf("scan de query analítica falló: %v", err)
		}
		if emaFast != 9 {
			t.Fatalf("json_extract($.ema_fast) esperado 9, obtenido %d en cell_id=%d", emaFast, cellID)
		}
		if bearRank < 1 || bearRank > 8 {
			t.Fatalf("is_bear_rank fuera de [1..8]: %d en cell_id=%d", bearRank, cellID)
		}
		rowCount++
	}
	if err := rows.Err(); err != nil {
		t.Fatalf("iteración de filas falló: %v", err)
	}
	if rowCount != 8 {
		t.Fatalf("esperadas 8 filas en query analítica, obtenidas %d", rowCount)
	}

	// Verificar persistencia de las 4 métricas operativas en sweep_cell_periods.
	var expSum, holdSum, dragSum float64
	var maxStreak int
	if err := db.QueryRow(`
		SELECT COALESCE(SUM(exposure_pct), 0), COALESCE(SUM(avg_hold_hours), 0),
		       COALESCE(MAX(max_losing_streak), 0), COALESCE(SUM(fees_funding_drag_pct), 0)
		FROM sweep_cell_periods WHERE sweep_id = 'swp_00000002'`,
	).Scan(&expSum, &holdSum, &maxStreak, &dragSum); err != nil {
		t.Fatalf("query de las 4 métricas operativas en sweep_cell_periods falló: %v", err)
	}
	if expSum < 0 || holdSum < 0 || maxStreak < 0 {
		t.Fatalf("métricas operativas inválidas: expSum=%.4f holdSum=%.4f maxStreak=%d dragSum=%.6f", expSum, holdSum, maxStreak, dragSum)
	}

	// Verificar migración idempotente sobre una base legacy sin las 4 columnas nuevas.
	legacyDBPath := filepath.Join(t.TempDir(), "legacy_research.db")
	legacyDB, err := sqlite.OpenSQLiteReadWrite(legacyDBPath)
	if err != nil {
		t.Fatalf("OpenSQLiteReadWrite(legacy) falló: %v", err)
	}
	_, err = legacyDB.ExecContext(ctx, `
		CREATE TABLE sweep_cell_periods (
			sweep_id TEXT NOT NULL, cell_id INTEGER NOT NULL, window_id TEXT NOT NULL,
			regime TEXT NOT NULL, profile_tag TEXT NOT NULL, total_trades INTEGER NOT NULL,
			closed_trades INTEGER NOT NULL, open_at_end INTEGER NOT NULL, trades_per_year REAL NOT NULL,
			win_rate REAL NOT NULL, profit_factor REAL NOT NULL, expectancy_usdt REAL NOT NULL,
			expectancy_pct REAL NOT NULL, payoff REAL NOT NULL, cagr REAL NOT NULL,
			effective_max_dd REAL NOT NULL, sharpe REAL NOT NULL, sortino REAL NOT NULL,
			calmar REAL NOT NULL, excess_cagr REAL NOT NULL, timing_excess REAL NOT NULL,
			deflated_sharpe REAL NOT NULL, trades_hash TEXT NOT NULL,
			PRIMARY KEY (sweep_id, cell_id, window_id)
		);`)
	_ = legacyDB.Close()
	if err != nil {
		t.Fatalf("error creando tabla legacy: %v", err)
	}
	if err := SaveSweepToSQLite(ctx, legacyDBPath, res); err != nil {
		t.Fatalf("SaveSweepToSQLite sobre DB legacy con migración automática falló: %v", err)
	}
}
