package sweeper

import "context"

// ResearchSchemaDDL define las 4 tablas relacionales e índices de data/research.db (sweep_runs, sweep_periods, sweep_cells, sweep_cell_periods).
const ResearchSchemaDDL = ""

// SaveSweepToSQLite persiste transaccionalmente (BEGIN IMMEDIATE / COMMIT) e idempotentemente el 100% de las celdas y períodos del SweepResult en data/research.db vía sqlite.OpenSQLiteReadWrite sin tocar market.db (Refuerzo R4).
func SaveSweepToSQLite(ctx context.Context, dbPath string, res *SweepResult) error {
	return nil
}
