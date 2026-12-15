package sweeper

import (
	"context"
	"database/sql"
	"encoding/json"
	"errors"
	"fmt"
	"strconv"
	"time"

	"sr-aurum/internal/storage/sqlite"
)

// ResearchSchemaDDL define las 4 tablas relacionales e índices de data/research.db (sweep_runs, sweep_periods, sweep_cells, sweep_cell_periods).
const ResearchSchemaDDL = `
CREATE TABLE IF NOT EXISTS sweep_runs (
    sweep_id                    TEXT    PRIMARY KEY,
    run_ts_ms                   INTEGER NOT NULL,
    label                       TEXT    NOT NULL,
    profile_ref                 TEXT    NOT NULL,
    sleeve_id                   TEXT    NOT NULL,
    venue                       TEXT    NOT NULL,
    symbol                      TEXT    NOT NULL,
    template_ref                TEXT    NOT NULL,
    template_sha256             TEXT    NOT NULL,
    window_mode                 TEXT    NOT NULL,
    start_ms                    INTEGER NOT NULL,
    end_ms                      INTEGER NOT NULL,
    warmup_days                 INTEGER NOT NULL,
    target_metric               TEXT    NOT NULL,
    low_freq_max_trades_per_year INTEGER NOT NULL,
    valid_combinations          INTEGER NOT NULL,
    inert_axes_json             TEXT    NOT NULL
);

CREATE TABLE IF NOT EXISTS sweep_periods (
    sweep_id      TEXT    NOT NULL,
    window_id     TEXT    NOT NULL,
    fold_index    INTEGER NOT NULL,
    kind          TEXT    NOT NULL,
    load_start_ms INTEGER NOT NULL,
    eval_start_ms INTEGER NOT NULL,
    end_ms        INTEGER NOT NULL,
    regime        TEXT    NOT NULL,
    bh_cagr       REAL    NOT NULL,
    bh_max_dd     REAL    NOT NULL,
    PRIMARY KEY (sweep_id, window_id)
);

CREATE TABLE IF NOT EXISTS sweep_cells (
    sweep_id                TEXT    NOT NULL,
    cell_id                 INTEGER NOT NULL,
    params_json             TEXT    NOT NULL,
    profile_tag             TEXT    NOT NULL,
    center_score            REAL    NOT NULL,
    neighborhood_median     REAL    NOT NULL,
    existing_neighbors      INTEGER NOT NULL,
    max_ortho_neighbors     INTEGER NOT NULL,
    valid_neighbors         INTEGER NOT NULL,
    neighbor_coverage       REAL    NOT NULL,
    penalized_plateau_score REAL    NOT NULL,
    distance_to_middle      REAL    NOT NULL,
    is_corner               INTEGER NOT NULL,
    passed_plateau          INTEGER NOT NULL,
    is_global_periods       INTEGER NOT NULL,
    is_global_active        INTEGER NOT NULL,
    is_global_positive      INTEGER NOT NULL,
    is_global_score         REAL    NOT NULL,
    is_global_cagr          REAL    NOT NULL,
    is_global_max_dd        REAL    NOT NULL,
    is_global_rank          INTEGER NOT NULL,
    is_bull_periods         INTEGER NOT NULL,
    is_bull_active          INTEGER NOT NULL,
    is_bull_positive        INTEGER NOT NULL,
    is_bull_score           REAL    NOT NULL,
    is_bull_cagr            REAL    NOT NULL,
    is_bull_max_dd          REAL    NOT NULL,
    is_bull_rank            INTEGER NOT NULL,
    is_bear_periods         INTEGER NOT NULL,
    is_bear_active          INTEGER NOT NULL,
    is_bear_positive        INTEGER NOT NULL,
    is_bear_score           REAL    NOT NULL,
    is_bear_cagr            REAL    NOT NULL,
    is_bear_max_dd          REAL    NOT NULL,
    is_bear_rank            INTEGER NOT NULL,
    is_lat_periods          INTEGER NOT NULL,
    is_lat_active           INTEGER NOT NULL,
    is_lat_positive         INTEGER NOT NULL,
    is_lat_score            REAL    NOT NULL,
    is_lat_cagr             REAL    NOT NULL,
    is_lat_max_dd           REAL    NOT NULL,
    is_lat_rank             INTEGER NOT NULL,
    oos_global_periods      INTEGER NOT NULL,
    oos_global_active       INTEGER NOT NULL,
    oos_global_positive     INTEGER NOT NULL,
    oos_global_score        REAL    NOT NULL,
    oos_global_cagr         REAL    NOT NULL,
    oos_global_max_dd       REAL    NOT NULL,
    oos_global_rank         INTEGER NOT NULL,
    PRIMARY KEY (sweep_id, cell_id)
);

CREATE INDEX IF NOT EXISTS idx_sweep_cells_bull_rank ON sweep_cells (sweep_id, is_bull_rank);
CREATE INDEX IF NOT EXISTS idx_sweep_cells_bear_rank ON sweep_cells (sweep_id, is_bear_rank);
CREATE INDEX IF NOT EXISTS idx_sweep_cells_plateau ON sweep_cells (sweep_id, penalized_plateau_score DESC);

CREATE TABLE IF NOT EXISTS sweep_cell_periods (
    sweep_id         TEXT    NOT NULL,
    cell_id          INTEGER NOT NULL,
    window_id        TEXT    NOT NULL,
    regime           TEXT    NOT NULL,
    profile_tag      TEXT    NOT NULL,
    total_trades     INTEGER NOT NULL,
    closed_trades    INTEGER NOT NULL,
    open_at_end      INTEGER NOT NULL,
    trades_per_year  REAL    NOT NULL,
    win_rate         REAL    NOT NULL,
    profit_factor    REAL    NOT NULL,
    expectancy_usdt  REAL    NOT NULL,
    expectancy_pct   REAL    NOT NULL,
    payoff           REAL    NOT NULL,
    cagr             REAL    NOT NULL,
    effective_max_dd REAL    NOT NULL,
    sharpe           REAL    NOT NULL,
    sortino          REAL    NOT NULL,
    calmar           REAL    NOT NULL,
    excess_cagr           REAL    NOT NULL,
    timing_excess         REAL    NOT NULL,
    deflated_sharpe       REAL    NOT NULL,
    exposure_pct          REAL    NOT NULL DEFAULT 0,
    avg_hold_hours        REAL    NOT NULL DEFAULT 0,
    max_losing_streak     INTEGER NOT NULL DEFAULT 0,
    fees_funding_drag_pct REAL    NOT NULL DEFAULT 0,
    trades_hash           TEXT    NOT NULL,
    PRIMARY KEY (sweep_id, cell_id, window_id)
);
`

// SaveSweepToSQLite persiste transaccionalmente (BEGIN IMMEDIATE / COMMIT) e idempotentemente el 100% de las celdas y períodos del SweepResult en data/research.db vía sqlite.OpenSQLiteReadWrite sin tocar market.db (Refuerzo R4).
func SaveSweepToSQLite(ctx context.Context, dbPath string, res *SweepResult) error {
	if res == nil {
		return errors.New("SaveSweepToSQLite: SweepResult nil")
	}
	sweepID := res.Plan.SweepConfig.SweepID.Value
	if sweepID == "" {
		return errors.New("SaveSweepToSQLite: sweep_id vacío")
	}

	db, err := sqlite.OpenSQLiteReadWrite(dbPath)
	if err != nil {
		return fmt.Errorf("SaveSweepToSQLite: error abriendo %s: %w", dbPath, err)
	}
	defer db.Close()

	if _, err := db.ExecContext(ctx, ResearchSchemaDDL); err != nil {
		return fmt.Errorf("SaveSweepToSQLite: error inicializando ResearchSchemaDDL: %w", err)
	}
	if err := ensureSweepCellPeriodColumns(ctx, db); err != nil {
		return fmt.Errorf("SaveSweepToSQLite: error migrando columnas de sweep_cell_periods: %w", err)
	}

	conn, err := db.Conn(ctx)
	if err != nil {
		return fmt.Errorf("SaveSweepToSQLite: error obteniendo conexión SQLite: %w", err)
	}
	defer conn.Close()

	if _, err := conn.ExecContext(ctx, "BEGIN IMMEDIATE"); err != nil {
		return fmt.Errorf("SaveSweepToSQLite: error iniciando BEGIN IMMEDIATE: %w", err)
	}
	committed := false
	defer func() {
		if !committed {
			_, _ = conn.ExecContext(context.Background(), "ROLLBACK")
		}
	}()

	// Idempotencia: limpiar filas previas del mismo sweep_id antes de reinsertar.
	for _, delSQL := range []string{
		`DELETE FROM sweep_cell_periods WHERE sweep_id = ?`,
		`DELETE FROM sweep_cells WHERE sweep_id = ?`,
		`DELETE FROM sweep_periods WHERE sweep_id = ?`,
		`DELETE FROM sweep_runs WHERE sweep_id = ?`,
	} {
		if _, err := conn.ExecContext(ctx, delSQL, sweepID); err != nil {
			return fmt.Errorf("SaveSweepToSQLite: error limpiando datos previos: %w", err)
		}
	}

	inertJSONBytes, err := json.Marshal(res.InertAxes)
	if err != nil {
		return fmt.Errorf("SaveSweepToSQLite: error serializando inert_axes: %w", err)
	}
	if len(res.InertAxes) == 0 {
		inertJSONBytes = []byte("[]")
	}

	sc := res.Plan.SweepConfig
	sl := res.Plan.Sleeve
	lowFreq := sc.Plateau.LowFreqMaxTradesPerYear
	if lowFreq <= 0 {
		lowFreq = 10
	}

	if _, err := conn.ExecContext(ctx, `
		INSERT INTO sweep_runs (
			sweep_id, run_ts_ms, label, profile_ref, sleeve_id, venue, symbol,
			template_ref, template_sha256, window_mode, start_ms, end_ms, warmup_days,
			target_metric, low_freq_max_trades_per_year, valid_combinations, inert_axes_json
		) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)`,
		sweepID,
		time.Now().UTC().UnixMilli(),
		sc.Label,
		sc.ProfileRef.Value,
		sc.SleeveID.Value,
		sl.Venue.String(),
		sl.Symbol.String(),
		sl.TemplateRef,
		sl.TemplateSHA256,
		sc.Window.Mode.Value,
		sc.Window.Start.Ms.Raw(),
		sc.Window.End.Ms.Raw(),
		sc.Window.WarmupDays,
		sc.Plateau.TargetMetric.Value,
		lowFreq,
		len(res.Cells),
		string(inertJSONBytes),
	); err != nil {
		return fmt.Errorf("SaveSweepToSQLite: error insertando sweep_runs: %w", err)
	}

	stmtPeriod, err := conn.PrepareContext(ctx, `
		INSERT INTO sweep_periods (
			sweep_id, window_id, fold_index, kind, load_start_ms, eval_start_ms, end_ms, regime, bh_cagr, bh_max_dd
		) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)`)
	if err != nil {
		return fmt.Errorf("SaveSweepToSQLite: error preparando sweep_periods: %w", err)
	}
	defer stmtPeriod.Close()

	for _, w := range res.Windows {
		if _, err := stmtPeriod.ExecContext(ctx,
			sweepID,
			w.WindowID,
			w.FoldIndex,
			w.Kind,
			w.LoadStartMs.Raw(),
			w.EvalStartMs.Raw(),
			w.EndMs.Raw(),
			w.Regime.String(),
			w.BuyAndHoldCAGR,
			w.BuyAndHoldDD,
		); err != nil {
			return fmt.Errorf("SaveSweepToSQLite: error insertando período %s: %w", w.WindowID, err)
		}
	}

	stmtCell, err := conn.PrepareContext(ctx, `
		INSERT INTO sweep_cells (
			sweep_id, cell_id, params_json, profile_tag,
			center_score, neighborhood_median, existing_neighbors, max_ortho_neighbors, valid_neighbors,
			neighbor_coverage, penalized_plateau_score, distance_to_middle, is_corner, passed_plateau,
			is_global_periods, is_global_active, is_global_positive, is_global_score, is_global_cagr, is_global_max_dd, is_global_rank,
			is_bull_periods, is_bull_active, is_bull_positive, is_bull_score, is_bull_cagr, is_bull_max_dd, is_bull_rank,
			is_bear_periods, is_bear_active, is_bear_positive, is_bear_score, is_bear_cagr, is_bear_max_dd, is_bear_rank,
			is_lat_periods, is_lat_active, is_lat_positive, is_lat_score, is_lat_cagr, is_lat_max_dd, is_lat_rank,
			oos_global_periods, oos_global_active, oos_global_positive, oos_global_score, oos_global_cagr, oos_global_max_dd, oos_global_rank
		) VALUES (
			?, ?, ?, ?,
			?, ?, ?, ?, ?,
			?, ?, ?, ?, ?,
			?, ?, ?, ?, ?, ?, ?,
			?, ?, ?, ?, ?, ?, ?,
			?, ?, ?, ?, ?, ?, ?,
			?, ?, ?, ?, ?, ?, ?,
			?, ?, ?, ?, ?, ?, ?
		)`)
	if err != nil {
		return fmt.Errorf("SaveSweepToSQLite: error preparando sweep_cells: %w", err)
	}
	defer stmtCell.Close()

	stmtCellPeriod, err := conn.PrepareContext(ctx, `
		INSERT INTO sweep_cell_periods (
			sweep_id, cell_id, window_id, regime, profile_tag,
			total_trades, closed_trades, open_at_end, trades_per_year, win_rate, profit_factor,
			expectancy_usdt, expectancy_pct, payoff, cagr, effective_max_dd,
			sharpe, sortino, calmar, excess_cagr, timing_excess, deflated_sharpe,
			exposure_pct, avg_hold_hours, max_losing_streak, fees_funding_drag_pct, trades_hash
		) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)`)
	if err != nil {
		return fmt.Errorf("SaveSweepToSQLite: error preparando sweep_cell_periods: %w", err)
	}
	defer stmtCellPeriod.Close()

	for _, cellRes := range res.Cells {
		paramsJSON, err := marshalCellParamsJSON(cellRes.Cell)
		if err != nil {
			return fmt.Errorf("SaveSweepToSQLite: error serializando params_json celda #%d: %w", cellRes.Cell.LinearIndex, err)
		}

		p := cellRes.Plateau
		if _, err := stmtCell.ExecContext(ctx,
			sweepID,
			cellRes.Cell.LinearIndex,
			paramsJSON,
			string(cellRes.ProfileTag),
			p.CenterScore,
			p.NeighborhoodMedian,
			p.ExistingNeighbors,
			p.MaxOrthoNeighbors,
			p.ValidNeighbors,
			p.NeighborCoverage,
			p.PenalizedPlateauScore,
			p.DistanceToMiddle,
			boolToInt(p.IsCorner),
			boolToInt(p.PassedPlateau),
			cellRes.ISGlobal.PeriodsCount, cellRes.ISGlobal.ActivePeriods, cellRes.ISGlobal.PositiveCount,
			cellRes.ISGlobal.MedianScore, cellRes.ISGlobal.MedianCAGR, cellRes.ISGlobal.WorstMaxDD, cellRes.ISGlobal.Rank,
			cellRes.ISBull.PeriodsCount, cellRes.ISBull.ActivePeriods, cellRes.ISBull.PositiveCount,
			cellRes.ISBull.MedianScore, cellRes.ISBull.MedianCAGR, cellRes.ISBull.WorstMaxDD, cellRes.ISBull.Rank,
			cellRes.ISBear.PeriodsCount, cellRes.ISBear.ActivePeriods, cellRes.ISBear.PositiveCount,
			cellRes.ISBear.MedianScore, cellRes.ISBear.MedianCAGR, cellRes.ISBear.WorstMaxDD, cellRes.ISBear.Rank,
			cellRes.ISLateral.PeriodsCount, cellRes.ISLateral.ActivePeriods, cellRes.ISLateral.PositiveCount,
			cellRes.ISLateral.MedianScore, cellRes.ISLateral.MedianCAGR, cellRes.ISLateral.WorstMaxDD, cellRes.ISLateral.Rank,
			cellRes.OOSGlobal.PeriodsCount, cellRes.OOSGlobal.ActivePeriods, cellRes.OOSGlobal.PositiveCount,
			cellRes.OOSGlobal.MedianScore, cellRes.OOSGlobal.MedianCAGR, cellRes.OOSGlobal.WorstMaxDD, cellRes.OOSGlobal.Rank,
		); err != nil {
			return fmt.Errorf("SaveSweepToSQLite: error insertando celda #%d: %w", cellRes.Cell.LinearIndex, err)
		}

		for wIdx, rm := range cellRes.ByWindow {
			if wIdx >= len(res.Windows) {
				break
			}
			w := res.Windows[wIdx]
			if _, err := stmtCellPeriod.ExecContext(ctx,
				sweepID,
				cellRes.Cell.LinearIndex,
				w.WindowID,
				w.Regime.String(),
				string(rm.ProfileTag),
				rm.TotalTrades,
				rm.ClosedTrades,
				boolToInt(rm.OpenAtEnd),
				rm.TradesPerYear,
				rm.WinRate,
				rm.ProfitFactor,
				rm.ExpectancyUSDT,
				rm.ExpectancyPct,
				rm.Payoff,
				rm.CAGR,
				rm.EffectiveMaxDD,
				rm.Sharpe,
				rm.Sortino,
				rm.Calmar,
				rm.ExcessCAGR,
				rm.TimingExcess,
				rm.DeflatedSharpe,
				rm.ExposurePct,
				rm.AvgHoldHours,
				rm.MaxLosingStreak,
				rm.FeesFundingDragPct,
				rm.TradesHash,
			); err != nil {
				return fmt.Errorf("SaveSweepToSQLite: error insertando celda #%d período %s: %w", cellRes.Cell.LinearIndex, w.WindowID, err)
			}
		}
	}

	if _, err := conn.ExecContext(ctx, "COMMIT"); err != nil {
		return fmt.Errorf("SaveSweepToSQLite: error ejecutando COMMIT: %w", err)
	}
	committed = true
	return nil
}

func marshalCellParamsJSON(cell GridCell) (string, error) {
	m := make(map[string]any, len(cell.Overrides)+1)
	for k, raw := range cell.Overrides {
		switch raw.Tag {
		case "!!int":
			iv, err := strconv.ParseInt(raw.Value, 10, 64)
			if err != nil {
				m[k] = raw.Value
			} else {
				m[k] = iv
			}
		case "!!bool":
			bv, err := strconv.ParseBool(raw.Value)
			if err != nil {
				m[k] = raw.Value
			} else {
				m[k] = bv
			}
		default:
			m[k] = raw.Value
		}
	}
	if cell.LeverageOverride > 0 {
		m["leverage"] = cell.LeverageOverride
	}
	b, err := json.Marshal(m)
	if err != nil {
		return "", err
	}
	return string(b), nil
}

func boolToInt(v bool) int {
	if v {
		return 1
	}
	return 0
}

// ensureSweepCellPeriodColumns migra idempotentemente bases data/research.db previas agregando las 4 métricas operativas si faltan.
func ensureSweepCellPeriodColumns(ctx context.Context, db *sql.DB) error {
	rows, err := db.QueryContext(ctx, `PRAGMA table_info(sweep_cell_periods)`)
	if err != nil {
		return err
	}
	existing := make(map[string]bool, 32)
	for rows.Next() {
		var cid int
		var name, colType string
		var notNull int
		var dflt sql.NullString
		var pk int
		if err := rows.Scan(&cid, &name, &colType, &notNull, &dflt, &pk); err != nil {
			_ = rows.Close()
			return err
		}
		existing[name] = true
	}
	if err := rows.Close(); err != nil {
		return err
	}
	if err := rows.Err(); err != nil {
		return err
	}

	migrations := []struct {
		col string
		ddl string
	}{
		{"exposure_pct", `ALTER TABLE sweep_cell_periods ADD COLUMN exposure_pct REAL NOT NULL DEFAULT 0`},
		{"avg_hold_hours", `ALTER TABLE sweep_cell_periods ADD COLUMN avg_hold_hours REAL NOT NULL DEFAULT 0`},
		{"max_losing_streak", `ALTER TABLE sweep_cell_periods ADD COLUMN max_losing_streak INTEGER NOT NULL DEFAULT 0`},
		{"fees_funding_drag_pct", `ALTER TABLE sweep_cell_periods ADD COLUMN fees_funding_drag_pct REAL NOT NULL DEFAULT 0`},
	}
	for _, mig := range migrations {
		if existing[mig.col] {
			continue
		}
		if _, err := db.ExecContext(ctx, mig.ddl); err != nil {
			return fmt.Errorf("migrando columna %s: %w", mig.col, err)
		}
	}
	return nil
}
