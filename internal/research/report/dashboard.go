package report

import (
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"math"
	"os"
	"path/filepath"
	"sort"
	"strconv"
	"strings"
	"time"

	"sr-aurum/internal/research/montecarlo"
	"sr-aurum/internal/research/plateau"
	"sr-aurum/internal/storage/sqlite"
)

// DashboardOptions configura la generación del reporte HTML unificado directamente desde data/research.db.
type DashboardOptions struct {
	ResearchDBPath string
	SweepID        string
	OutputHTMLPath string
	BootstrapSims  int
	BootstrapBlock int
}

// SweepRunHeader resume los metadatos principales de una corrida almacenada en sweep_runs.
type SweepRunHeader struct {
	SweepID           string   `json:"sweep_id"`
	RunTsMs           int64    `json:"run_ts_ms"`
	Label             string   `json:"label"`
	ProfileRef        string   `json:"profile_ref"`
	SleeveID          string   `json:"sleeve_id"`
	Venue             string   `json:"venue"`
	Symbol            string   `json:"symbol"`
	TemplateRef       string   `json:"template_ref"`
	WindowMode        string   `json:"window_mode"`
	TargetMetric      string   `json:"target_metric"`
	ValidCombinations int      `json:"valid_combinations"`
	InertAxes         []string `json:"inert_axes"`
}

// PeriodRow representa un período/fold evaluado en sweep_periods.
type PeriodRow struct {
	WindowID string  `json:"window_id"`
	FoldIdx  int     `json:"fold_index"`
	Kind     string  `json:"kind"`
	StartISO string  `json:"start_iso"`
	EndISO   string  `json:"end_iso"`
	Regime   string  `json:"regime"`
	BHCAGR   float64 `json:"bh_cagr"`
	BHMaxDD  float64 `json:"bh_max_dd"`
}

// CellRow representa una celda parametrizada de sweep_cells enriquecida con métricas operativas y scores ML.
type CellRow struct {
	CellID            int                `json:"cell_id"`
	Params            map[string]any     `json:"params"`
	ParamsLabel       string             `json:"params_label"`
	ProfileTag        string             `json:"profile_tag"`
	CenterScore       float64            `json:"center_score"`
	NeighborhoodMed   float64            `json:"neighborhood_median"`
	NeighborCoverage  float64            `json:"neighbor_coverage"`
	PenalizedScore    float64            `json:"penalized_plateau_score"`
	IsCorner          bool               `json:"is_corner"`
	PassedPlateau     bool               `json:"passed_plateau"`
	ISGlobalScore     float64            `json:"is_global_score"`
	ISGlobalCAGR      float64            `json:"is_global_cagr"`
	ISGlobalMaxDD     float64            `json:"is_global_max_dd"`
	ISGlobalPositive  int                `json:"is_global_positive"`
	ISGlobalPeriods   int                `json:"is_global_periods"`
	ISBullCAGR        float64            `json:"is_bull_cagr"`
	ISBearCAGR        float64            `json:"is_bear_cagr"`
	ISLatCAGR         float64            `json:"is_lat_cagr"`
	OOSGlobalCAGR     float64            `json:"oos_global_cagr"`
	AvgExposurePct    float64            `json:"avg_exposure_pct"`
	AvgHoldHours      float64            `json:"avg_hold_hours"`
	WorstLosingStreak int                `json:"worst_losing_streak"`
	AvgFeesDragPct    float64            `json:"avg_fees_drag_pct"`
	CentroidScore     float64            `json:"centroid_score"`
	LogisticProb      float64            `json:"logistic_prob"`
	KNNScore          float64            `json:"knn_score"`
	PeriodCAGR        map[string]float64 `json:"period_cagr"`
	PeriodDD          map[string]float64 `json:"period_dd"`
}

// DashboardPayload concentra todos los datos serializados hacia la vista web interactiva de Fase 3.
type DashboardPayload struct {
	GeneratedAt string                      `json:"generated_at"`
	Run         SweepRunHeader              `json:"run"`
	Available   []string                    `json:"available_sweeps"`
	ParamKeys   []string                    `json:"param_keys"`
	Periods     []PeriodRow                 `json:"periods"`
	Cells       []CellRow                   `json:"cells"`
	MLAudit     *plateau.MLAuditResult      `json:"ml_audit,omitempty"`
	Bootstrap   *montecarlo.BootstrapResult `json:"bootstrap,omitempty"`
}

// BuildDashboardFromSQLite lee un sweep desde data/research.db, ejecuta la auditoría ML en Go puro y el Block Bootstrap
// sobre el centroide líder, y genera un reporte HTML interactivo autocontenido en opts.OutputHTMLPath.
func BuildDashboardFromSQLite(ctx context.Context, opts DashboardOptions) (*DashboardPayload, error) {
	if strings.TrimSpace(opts.ResearchDBPath) == "" {
		return nil, errors.New("BuildDashboardFromSQLite: ResearchDBPath obligatorio")
	}
	if strings.TrimSpace(opts.OutputHTMLPath) == "" {
		return nil, errors.New("BuildDashboardFromSQLite: OutputHTMLPath obligatorio")
	}

	db, err := sqlite.OpenMarketReadOnly(opts.ResearchDBPath)
	if err != nil {
		return nil, fmt.Errorf("BuildDashboardFromSQLite: error abriendo %s: %w", opts.ResearchDBPath, err)
	}
	defer db.Close()

	// Listar sweeps disponibles ordenados por timestamp descendente.
	rows, err := db.QueryContext(ctx, `SELECT sweep_id FROM sweep_runs ORDER BY run_ts_ms DESC, sweep_id DESC`)
	if err != nil {
		return nil, fmt.Errorf("BuildDashboardFromSQLite: error consultando sweep_runs: %w", err)
	}
	var available []string
	for rows.Next() {
		var id string
		if err := rows.Scan(&id); err != nil {
			rows.Close()
			return nil, err
		}
		available = append(available, id)
	}
	rows.Close()
	if len(available) == 0 {
		return nil, errors.New("BuildDashboardFromSQLite: data/research.db no contiene corridas en sweep_runs")
	}

	targetID := strings.TrimSpace(opts.SweepID)
	if targetID == "" {
		targetID = available[0]
	}

	var run SweepRunHeader
	var inertJSON string
	err = db.QueryRowContext(ctx, `
		SELECT sweep_id, run_ts_ms, label, profile_ref, sleeve_id, venue, symbol,
		       template_ref, window_mode, target_metric, valid_combinations, inert_axes_json
		FROM sweep_runs WHERE sweep_id = ?`, targetID).Scan(
		&run.SweepID, &run.RunTsMs, &run.Label, &run.ProfileRef, &run.SleeveID,
		&run.Venue, &run.Symbol, &run.TemplateRef, &run.WindowMode, &run.TargetMetric,
		&run.ValidCombinations, &inertJSON,
	)
	if err != nil {
		return nil, fmt.Errorf("BuildDashboardFromSQLite: sweep_id '%s' no encontrado: %w", targetID, err)
	}
	_ = json.Unmarshal([]byte(inertJSON), &run.InertAxes)

	// Cargar períodos.
	pRows, err := db.QueryContext(ctx, `
		SELECT window_id, fold_index, kind, eval_start_ms, end_ms, regime, bh_cagr, bh_max_dd
		FROM sweep_periods WHERE sweep_id = ? ORDER BY fold_index ASC, window_id ASC`, targetID)
	if err != nil {
		return nil, err
	}
	var periods []PeriodRow
	periodDurYears := make(map[string]float64)
	for pRows.Next() {
		var pr PeriodRow
		var sMs, eMs int64
		if err := pRows.Scan(&pr.WindowID, &pr.FoldIdx, &pr.Kind, &sMs, &eMs, &pr.Regime, &pr.BHCAGR, &pr.BHMaxDD); err != nil {
			pRows.Close()
			return nil, err
		}
		pr.StartISO = time.UnixMilli(sMs).UTC().Format("2006-01-02")
		pr.EndISO = time.UnixMilli(eMs).UTC().Format("2006-01-02")
		yrs := float64(eMs-sMs) / (365.25 * 24.0 * 3600.0 * 1000.0)
		if yrs <= 0.01 {
			yrs = 0.25
		}
		periodDurYears[pr.WindowID] = yrs
		periods = append(periods, pr)
	}
	pRows.Close()

	// Cargar celdas.
	cRows, err := db.QueryContext(ctx, `
		SELECT cell_id, params_json, profile_tag, center_score, neighborhood_median,
		       neighbor_coverage, penalized_plateau_score, is_corner, passed_plateau,
		       is_global_score, is_global_cagr, is_global_max_dd, is_global_positive, is_global_periods,
		       is_bull_cagr, is_bear_cagr, is_lat_cagr, oos_global_cagr
		FROM sweep_cells WHERE sweep_id = ? ORDER BY penalized_plateau_score DESC, cell_id ASC`, targetID)
	if err != nil {
		return nil, err
	}
	cellsByID := make(map[int]int)
	var cells []CellRow
	keySet := make(map[string]struct{})
	for cRows.Next() {
		var c CellRow
		var pJSON string
		var cornerInt, passInt int
		if err := cRows.Scan(
			&c.CellID, &pJSON, &c.ProfileTag, &c.CenterScore, &c.NeighborhoodMed,
			&c.NeighborCoverage, &c.PenalizedScore, &cornerInt, &passInt,
			&c.ISGlobalScore, &c.ISGlobalCAGR, &c.ISGlobalMaxDD, &c.ISGlobalPositive, &c.ISGlobalPeriods,
			&c.ISBullCAGR, &c.ISBearCAGR, &c.ISLatCAGR, &c.OOSGlobalCAGR,
		); err != nil {
			cRows.Close()
			return nil, err
		}
		c.IsCorner = cornerInt != 0
		c.PassedPlateau = passInt != 0
		c.Params = make(map[string]any)
		_ = json.Unmarshal([]byte(pJSON), &c.Params)
		for k := range c.Params {
			keySet[k] = struct{}{}
		}
		c.ParamsLabel = formatParamsLabel(c.Params)
		c.PeriodCAGR = make(map[string]float64)
		c.PeriodDD = make(map[string]float64)
		cellsByID[c.CellID] = len(cells)
		cells = append(cells, c)
	}
	cRows.Close()

	paramKeys := make([]string, 0, len(keySet))
	for k := range keySet {
		paramKeys = append(paramKeys, k)
	}
	sort.Strings(paramKeys)

	// Detectar si sweep_cell_periods ya cuenta con las 4 columnas operativas nuevas (retrocompatibilidad read-only con DBs previas).
	hasOpCols := false
	if tiRows, tiErr := db.QueryContext(ctx, `PRAGMA table_info(sweep_cell_periods)`); tiErr == nil {
		for tiRows.Next() {
			var cid int
			var name, ctype string
			var notnull, pk int
			var dflt any
			if scanErr := tiRows.Scan(&cid, &name, &ctype, &notnull, &dflt, &pk); scanErr == nil && name == "exposure_pct" {
				hasOpCols = true
			}
		}
		tiRows.Close()
	}

	cpQuery := `SELECT cell_id, window_id, cagr, effective_max_dd, 0.0, 0.0, 0, 0.0 FROM sweep_cell_periods WHERE sweep_id = ?`
	if hasOpCols {
		cpQuery = `SELECT cell_id, window_id, cagr, effective_max_dd, exposure_pct, avg_hold_hours, max_losing_streak, fees_funding_drag_pct FROM sweep_cell_periods WHERE sweep_id = ?`
	}
	cpRows, err := db.QueryContext(ctx, cpQuery, targetID)
	if err != nil {
		return nil, err
	}
	expSum := make([]float64, len(cells))
	holdSum := make([]float64, len(cells))
	dragSum := make([]float64, len(cells))
	cntPer := make([]int, len(cells))
	for cpRows.Next() {
		var cid int
		var wid string
		var cagr, dd, exp, hold, drag float64
		var streak int
		if err := cpRows.Scan(&cid, &wid, &cagr, &dd, &exp, &hold, &streak, &drag); err != nil {
			cpRows.Close()
			return nil, err
		}
		idx, ok := cellsByID[cid]
		if !ok {
			continue
		}
		cells[idx].PeriodCAGR[wid] = round4(cagr)
		cells[idx].PeriodDD[wid] = round4(dd)
		expSum[idx] += exp
		holdSum[idx] += hold
		dragSum[idx] += drag
		cntPer[idx]++
		if streak > cells[idx].WorstLosingStreak {
			cells[idx].WorstLosingStreak = streak
		}
	}
	cpRows.Close()
	for i := range cells {
		if cntPer[i] > 0 {
			d := float64(cntPer[i])
			cells[i].AvgExposurePct = round4(expSum[i] / d)
			cells[i].AvgHoldHours = round4(holdSum[i] / d)
			cells[i].AvgFeesDragPct = round4(dragSum[i] / d)
		}
	}

	// Auditoría ML en Go puro si hay >= 6 celdas y al menos 1 parámetro numérico variable.
	var mlRes *plateau.MLAuditResult
	numKeys := selectNumericParamKeys(cells, paramKeys)
	if len(cells) >= 6 && len(numKeys) > 0 {
		X := make([][]float64, len(cells))
		yReg := make([]float64, len(cells))
		yCls := make([]float64, len(cells))
		ids := make([]string, len(cells))
		posCnt := 0
		for i, c := range cells {
			row := make([]float64, len(numKeys))
			for j, k := range numKeys {
				row[j] = parseNumericParam(c.Params[k])
			}
			X[i] = row
			yReg[i] = c.PenalizedScore
			if c.PassedPlateau {
				yCls[i] = 1.0
				posCnt++
			}
			ids[i] = fmt.Sprintf("cell_%d", c.CellID)
		}
		// Si todas o ninguna pasaron meseta, usar top 25% por score para la etiqueta binaria.
		if posCnt == 0 || posCnt == len(cells) {
			cp := append([]float64(nil), yReg...)
			sort.Float64s(cp)
			thr := cp[int(0.75*float64(len(cp)-1))]
			for i, v := range yReg {
				if v >= thr {
					yCls[i] = 1.0
				} else {
					yCls[i] = 0.0
				}
			}
		}
		mlCfg := plateau.DefaultMLAuditConfig()
		if len(cells) < mlCfg.KNNNeighbors+2 {
			mlCfg.KNNNeighbors = maxInt(2, len(cells)/2)
		}
		if len(cells) < mlCfg.TreeMinSamples*2 {
			mlCfg.TreeMinSamples = maxInt(2, len(cells)/4)
		}
		if res, err := plateau.RunMLAudit(plateau.MLAuditInput{
			IDs: ids, FeatureNames: numKeys, X: X, YReg: yReg, YCls: yCls,
		}, mlCfg); err == nil {
			mlRes = &res
			byIdx := make(map[int]plateau.CentroidRankingRow, len(res.Centroids))
			for _, cr := range res.Centroids {
				byIdx[cr.Index] = cr
			}
			for i := range cells {
				if cr, ok := byIdx[i]; ok {
					cells[i].CentroidScore = round4(cr.CentroidScore)
					cells[i].LogisticProb = round4(cr.LogisticProb)
					cells[i].KNNScore = round4(cr.KNNScore)
				}
			}
		}
	}

	// Block Bootstrap sobre los retornos por período de la celda líder (centroide o top meseta).
	var bootRes *montecarlo.BootstrapResult
	if len(cells) > 0 && len(periods) >= 2 {
		leader := cells[0]
		periodRets := make([]float64, 0, len(periods))
		avgYrs := 0.0
		for _, p := range periods {
			cagr := leader.PeriodCAGR[p.WindowID]
			yrs := periodDurYears[p.WindowID]
			avgYrs += yrs
			ret := math.Pow(math.Max(1.0+cagr, 1e-4), yrs) - 1.0
			periodRets = append(periodRets, ret)
		}
		avgYrs /= float64(len(periods))
		perYr := 1.0 / math.Max(avgYrs, 0.05)
		bCfg := montecarlo.DefaultBlockBootstrapConfig()
		if opts.BootstrapSims > 0 {
			bCfg.Simulations = opts.BootstrapSims
		}
		if opts.BootstrapBlock > 0 {
			bCfg.BlockSize = opts.BootstrapBlock
		} else {
			bCfg.BlockSize = maxInt(1, minInt(2, len(periodRets)/2))
		}
		bCfg.PeriodsPerYear = perYr
		if br, err := montecarlo.RunBlockBootstrap(periodRets, bCfg); err == nil {
			bootRes = &br
		}
	}

	payload := &DashboardPayload{
		GeneratedAt: time.Now().Format("2006-01-02 15:04:05"),
		Run:         run,
		Available:   available,
		ParamKeys:   paramKeys,
		Periods:     periods,
		Cells:       cells,
		MLAudit:     mlRes,
		Bootstrap:   bootRes,
	}

	if err := os.MkdirAll(filepath.Dir(opts.OutputHTMLPath), 0o755); err != nil {
		return nil, err
	}
	htmlContent, err := renderDashboardHTML(payload)
	if err != nil {
		return nil, err
	}
	if err := os.WriteFile(opts.OutputHTMLPath, []byte(htmlContent), 0o644); err != nil {
		return nil, err
	}
	return payload, nil
}

func formatParamsLabel(m map[string]any) string {
	keys := make([]string, 0, len(m))
	for k := range m {
		keys = append(keys, k)
	}
	sort.Strings(keys)
	parts := make([]string, 0, len(keys))
	for _, k := range keys {
		parts = append(parts, fmt.Sprintf("%s=%v", k, m[k]))
	}
	return strings.Join(parts, ", ")
}

func parseNumericParam(v any) float64 {
	switch x := v.(type) {
	case float64:
		return x
	case int:
		return float64(x)
	case bool:
		if x {
			return 1
		}
		return 0
	case string:
		f, err := strconv.ParseFloat(strings.TrimSpace(x), 64)
		if err == nil {
			return f
		}
	}
	return math.NaN()
}

func selectNumericParamKeys(cells []CellRow, keys []string) []string {
	var out []string
	for _, k := range keys {
		valid := true
		minV, maxV := math.Inf(1), math.Inf(-1)
		for _, c := range cells {
			v := parseNumericParam(c.Params[k])
			if math.IsNaN(v) || math.IsInf(v, 0) {
				valid = false
				break
			}
			if v < minV {
				minV = v
			}
			if v > maxV {
				maxV = v
			}
		}
		if valid && maxV > minV {
			out = append(out, k)
		}
	}
	return out
}

func round4(v float64) float64 {
	if math.IsNaN(v) || math.IsInf(v, 0) {
		return 0
	}
	return math.Round(v*10000) / 10000
}

func maxInt(a, b int) int {
	if a > b {
		return a
	}
	return b
}

func minInt(a, b int) int {
	if a < b {
		return a
	}
	return b
}

func renderDashboardHTML(payload *DashboardPayload) (string, error) {
	rawJSON, err := json.Marshal(payload)
	if err != nil {
		return "", err
	}
	// Escapar </script> si existiera en cualquier cadena JSON.
	safeJSON := strings.ReplaceAll(string(rawJSON), "</script>", `<\/script>`)

	var b strings.Builder
	b.WriteString(`<!doctype html>
<html lang="es">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>sr-aurum — Dashboard Unificado de Research (`)
	b.WriteString(payload.Run.SweepID)
	b.WriteString(`)</title>
<script src="https://cdn.plot.ly/plotly-2.35.2.min.js"></script>
<style>
  :root { --bg:#0b0f17; --surf:#131926; --surf2:#192132; --brd:#263147; --txt:#e6edf7; --mut:#93a1b8; --blue:#60a5fa; --grn:#34d399; --amb:#fbbf24; --red:#f87171; }
  * { box-sizing:border-box; }
  body { font-family:Inter,system-ui,sans-serif; background:var(--bg); color:var(--txt); margin:0; padding:24px; }
  .wrap { max-width:1360px; margin:0 auto; }
  h1,h2,h3 { margin:0 0 10px; }
  .sub { color:var(--mut); font-size:13px; margin:0 0 20px; }
  .kpis { display:grid; grid-template-columns:repeat(auto-fit,minmax(185px,1fr)); gap:12px; margin-bottom:20px; }
  .kpi { background:var(--surf); border:1px solid var(--brd); border-radius:10px; padding:14px; }
  .kpi .l { font-size:11px; color:var(--mut); text-transform:uppercase; }
  .kpi .v { font-size:20px; font-weight:700; margin-top:4px; }
  .card { background:var(--surf); border:1px solid var(--brd); border-radius:12px; padding:18px 20px; margin-bottom:20px; }
  .grid2 { display:grid; grid-template-columns:repeat(auto-fit,minmax(460px,1fr)); gap:18px; }
  .ctrl { display:flex; flex-wrap:wrap; gap:10px; align-items:center; margin-bottom:12px; font-size:13px; }
  select, input { background:#0b0f17; color:var(--txt); border:1px solid var(--brd); border-radius:6px; padding:6px 10px; font-size:12.5px; }
  table { width:100%; border-collapse:collapse; font-size:12.5px; }
  th, td { border-bottom:1px solid var(--brd); padding:7px 8px; text-align:right; }
  th:first-child, td:first-child, th:nth-child(2), td:nth-child(2) { text-align:left; }
  th { color:var(--mut); font-size:11px; text-transform:uppercase; }
  .good { color:var(--grn); font-weight:600; }
  .warn { color:var(--amb); font-weight:600; }
  .bad { color:var(--red); font-weight:600; }
  .chart { width:100%; height:360px; }
  .pill { display:inline-block; padding:2px 7px; border-radius:999px; font-size:11px; background:var(--surf2); border:1px solid var(--brd); }
</style>
</head>
<body>
<div class="wrap">
  <h1>sr-aurum — Dashboard Unificado de Research (Go Nativo)</h1>
  <p class="sub" id="subLine"></p>

  <div class="kpis" id="kpiRow"></div>

  <div class="grid2">
    <div class="card">
      <h2>1. Curva de Sensibilidad y Normalización por Parámetro</h2>
      <div class="ctrl">
        Eje: <select id="sensParam" onchange="renderSens()"></select>
        Métrica: <select id="sensMetric" onchange="renderSens()">
          <option value="penalized_plateau_score">Score Meseta 8B</option>
          <option value="is_global_cagr">IS CAGR</option>
          <option value="is_global_max_dd">IS MaxDD</option>
        </select>
      </div>
      <div id="chSens" class="chart"></div>
    </div>
    <div class="card">
      <h2>2. Heatmap 2D de Mesetas</h2>
      <div class="ctrl">
        X: <select id="hmX" onchange="renderHeatmap()"></select>
        Y: <select id="hmY" onchange="renderHeatmap()"></select>
      </div>
      <div id="chHM" class="chart"></div>
    </div>
  </div>

  <div class="grid2">
    <div class="card">
      <h2>3. Monte Carlo Block Bootstrap — Fan Chart (P5 / P50 / P95)</h2>
      <div id="chFan" class="chart"></div>
    </div>
    <div class="card">
      <h2>4. Riesgo de Secuencia (Sequence-of-Returns) y Percentiles</h2>
      <table id="tblBoot"><thead><tr><th>Escenario / Métrica</th><th>P5 / Peor</th><th>P50 / Mediana</th><th>P95 / Cola</th><th>Real</th></tr></thead><tbody></tbody></table>
      <div id="mlBox" style="margin-top:16px"></div>
    </div>
  </div>

  <div class="card">
    <h2>5. Explorador y Comparador de Celdas (100% sin descartes)</h2>
    <div class="ctrl">
      <input id="qCell" placeholder="Filtrar parámetros o perfil..." oninput="renderTable()">
      <label><input type="checkbox" id="onlyPlat" onchange="renderTable()"> Solo aprobadas en meseta</label>
    </div>
    <div style="overflow:auto; max-height:460px">
      <table id="tblCells">
        <thead>
          <tr><th>Cell</th><th>Parámetros</th><th>Perfil</th><th>Meseta 8B</th><th>Centroide ML</th><th>IS CAGR</th><th>IS MaxDD</th><th>BULL</th><th>BEAR</th><th>Expos%</th><th>Hold(h)</th><th>Streak</th><th>Drag%</th></tr>
        </thead>
        <tbody></tbody>
      </table>
    </div>
  </div>
</div>

<script>
const dashData = `)
	b.WriteString(safeJSON)
	b.WriteString(`;

document.getElementById("subLine").textContent =
  "Sweep: " + dashData.run.sweep_id + " (" + dashData.run.label + ") · " + dashData.run.venue + " / " + dashData.run.symbol +
  " · Modo: " + dashData.run.window_mode + " · Métrica: " + dashData.run.target_metric + " · Generado: " + dashData.generated_at;

const passCnt = dashData.cells.filter(c => c.passed_plateau).length;
const topCell = dashData.cells[0] || {};
document.getElementById("kpiRow").innerHTML = [
  ["Celdas Evaluadas", dashData.cells.length, "100% sin descartes"],
  ["Aprobadas Meseta", passCnt + " (" + (dashData.cells.length ? (passCnt/dashData.cells.length*100).toFixed(1) : 0) + "%)", "Cobertura ortogonal 8B"],
  ["Períodos / Folds", dashData.periods.length, dashData.run.window_mode],
  ["Top Meseta Score", (topCell.penalized_plateau_score||0).toFixed(3), topCell.params_label || "-"],
  ["Bootstrap P95 DD", dashData.bootstrap ? (dashData.bootstrap.max_dd.p95*100).toFixed(1)+"%" : "-", dashData.bootstrap ? dashData.bootstrap.simulations + " sims" : "N/A"]
].map(k => '<div class="kpi"><div class="l">'+k[0]+'</div><div class="v">'+k[1]+'</div><div style="font-size:11px;color:var(--mut)">'+k[2]+'</div></div>').join("");

const pKeys = dashData.param_keys || [];
["sensParam","hmX","hmY"].forEach((id, idx) => {
  const el = document.getElementById(id);
  pKeys.forEach((k, ki) => {
    const o = document.createElement("option");
    o.value = k; o.textContent = k;
    if (id === "hmY" && ki === Math.min(1, pKeys.length-1)) o.selected = true;
    el.appendChild(o);
  });
});

function renderSens() {
  const k = document.getElementById("sensParam").value;
  const m = document.getElementById("sensMetric").value;
  if (!k) return;
  const grp = {};
  dashData.cells.forEach(c => {
    const v = String(c.params[k]);
    (grp[v] = grp[v] || []).push(c[m]);
  });
  const xs = Object.keys(grp).sort((a,b) => parseFloat(a)-parseFloat(b));
  const med = xs.map(x => { const a = grp[x].slice().sort((u,v)=>u-v); return a[Math.floor(a.length/2)]; });
  const mx = xs.map(x => Math.max(...grp[x]));
  const mn = xs.map(x => Math.min(...grp[x]));
  Plotly.newPlot("chSens", [
    { x: xs, y: mx, name: "Máx", line:{color:"#60a5fa", dash:"dot", width:1.3} },
    { x: xs, y: med, name: "Mediana (meseta)", line:{color:"#34d399", width:2.8} },
    { x: xs, y: mn, name: "Mín", line:{color:"#f87171", dash:"dot", width:1.3} }
  ], { paper_bgcolor:"#131926", plot_bgcolor:"#0b0f17", font:{color:"#e6edf7"}, margin:{l:50,r:15,t:15,b:40}, xaxis:{title:k,type:"category"}, yaxis:{title:m,gridcolor:"#1e293b"} }, {responsive:true});
}

function renderHeatmap() {
  const kx = document.getElementById("hmX").value, ky = document.getElementById("hmY").value;
  if (!kx || !ky) return;
  const xs = [...new Set(dashData.cells.map(c => String(c.params[kx])))].sort((a,b)=>parseFloat(a)-parseFloat(b));
  const ys = [...new Set(dashData.cells.map(c => String(c.params[ky])))].sort((a,b)=>parseFloat(a)-parseFloat(b));
  const z = ys.map(yv => xs.map(xv => {
    const vals = dashData.cells.filter(c => String(c.params[kx])===xv && String(c.params[ky])===yv).map(c => c.penalized_plateau_score);
    return vals.length ? vals.reduce((a,b)=>a+b,0)/vals.length : null;
  }));
  Plotly.newPlot("chHM", [{ z, x:xs, y:ys, type:"heatmap", colorscale:"Viridis" }],
    { paper_bgcolor:"#131926", plot_bgcolor:"#0b0f17", font:{color:"#e6edf7"}, margin:{l:60,r:15,t:15,b:45}, xaxis:{title:kx,type:"category"}, yaxis:{title:ky,type:"category"} }, {responsive:true});
}

if (dashData.bootstrap) {
  const boot = dashData.bootstrap;
  const steps = boot.real_curve.map((_,i) => i);
  const traces = (boot.fan_paths || []).map(p => ({
    x: steps, y: p, mode:"lines", line:{color:"rgba(96,165,250,0.10)", width:1}, showlegend:false, hoverinfo:"skip"
  }));
  traces.push(
    { x: steps, y: boot.step_p95, name:"P95", line:{color:"#34d399", dash:"dash", width:1.8} },
    { x: steps, y: boot.step_p50, name:"P50 Mediana", line:{color:"#60a5fa", width:2.2} },
    { x: steps, y: boot.step_p5, name:"P5 Cola", line:{color:"#f87171", dash:"dash", width:1.8} },
    { x: steps, y: boot.real_curve, name:"Curva Real", line:{color:"#fbbf24", width:2.8} }
  );
  Plotly.newPlot("chFan", traces, {
    paper_bgcolor:"#131926", plot_bgcolor:"#0b0f17", font:{color:"#e6edf7"},
    margin:{l:50,r:15,t:15,b:40}, xaxis:{title:"Paso"}, yaxis:{title:"Multiplicador",gridcolor:"#1e293b"},
    legend:{orientation:"h", y:-0.2}
  }, {responsive:true});

  const tb = document.querySelector("#tblBoot tbody");
  const sq = boot.sequence_stress;
  tb.innerHTML =
    '<tr><td>Multiplicador Final</td><td>'+boot.final_mult.p5.toFixed(2)+'x</td><td>'+boot.final_mult.p50.toFixed(2)+'x</td><td>'+boot.final_mult.p95.toFixed(2)+'x</td><td><b>'+boot.real_final_mult.toFixed(2)+'x</b></td></tr>' +
    '<tr><td>Max Drawdown</td><td>'+(boot.max_dd.p5*100).toFixed(1)+'%</td><td>'+(boot.max_dd.p50*100).toFixed(1)+'%</td><td class="bad">'+(boot.max_dd.p95*100).toFixed(1)+'%</td><td><b>'+(boot.real_max_dd*100).toFixed(1)+'%</b></td></tr>' +
    '<tr><td>'+sq.worst_blocks_first.name+'</td><td class="bad">Piso '+sq.worst_blocks_first.min_equity_mult.toFixed(2)+'x</td><td>UW '+sq.worst_blocks_first.underwater_steps+'p</td><td class="bad">DD '+(sq.worst_blocks_first.max_dd*100).toFixed(1)+'%</td><td>'+sq.worst_blocks_first.final_mult.toFixed(2)+'x</td></tr>' +
    '<tr><td>'+sq.two_worst_at_start.name+'</td><td class="warn">Piso '+sq.two_worst_at_start.min_equity_mult.toFixed(2)+'x</td><td>UW '+sq.two_worst_at_start.underwater_steps+'p</td><td class="warn">DD '+(sq.two_worst_at_start.max_dd*100).toFixed(1)+'%</td><td>'+sq.two_worst_at_start.final_mult.toFixed(2)+'x</td></tr>';
}

if (dashData.ml_audit) {
  const ml = dashData.ml_audit;
  const betas = (ml.Ridge.Betas || []).map(x => '<span class="pill">'+x.Name+': '+(x.Weight>=0?'+':'')+x.Weight.toFixed(3)+'</span>').join(" ");
  const rules = (ml.TreeRules || []).map(r => '<li>'+r+'</li>').join("");
  document.getElementById("mlBox").innerHTML =
    '<h3>Auditoría ML en Go (Ridge R²=' + ml.Ridge.R2CV.toFixed(3) + ' · Logística Acc=' + (ml.Logistic.AccuracyCV*100).toFixed(1) + '%)</h3>' +
    '<div style="margin-bottom:8px">' + betas + '</div>' +
    (rules ? '<ul style="font-size:12px;color:var(--mut);margin:4px 0;padding-left:18px">'+rules+'</ul>' : '');
}

function renderTable() {
  const q = document.getElementById("qCell").value.trim().toLowerCase();
  const onlyP = document.getElementById("onlyPlat").checked;
  const tb = document.querySelector("#tblCells tbody");
  tb.innerHTML = dashData.cells.filter(c => {
    if (onlyP && !c.passed_plateau) return false;
    if (q && !(c.params_label.toLowerCase().includes(q) || c.profile_tag.toLowerCase().includes(q))) return false;
    return true;
  }).slice(0, 300).map(c => '<tr>' +
    '<td>#'+c.cell_id+'</td>' +
    '<td><code>'+c.params_label+'</code></td>' +
    '<td><span class="pill">'+c.profile_tag+'</span></td>' +
    '<td class="'+(c.passed_plateau?'good':'warn')+'">'+c.penalized_plateau_score.toFixed(3)+'</td>' +
    '<td>'+c.centroid_score.toFixed(3)+'</td>' +
    '<td>'+(c.is_global_cagr*100).toFixed(1)+'%</td>' +
    '<td>'+(c.is_global_max_dd*100).toFixed(1)+'%</td>' +
    '<td>'+(c.is_bull_cagr*100).toFixed(1)+'%</td>' +
    '<td>'+(c.is_bear_cagr*100).toFixed(1)+'%</td>' +
    '<td>'+(c.avg_exposure_pct*100).toFixed(1)+'%</td>' +
    '<td>'+c.avg_hold_hours.toFixed(1)+'</td>' +
    '<td>'+c.worst_losing_streak+'</td>' +
    '<td>'+(c.avg_fees_drag_pct*100).toFixed(2)+'%</td>' +
  '</tr>').join("");
}

renderSens();
renderHeatmap();
renderTable();
</script>
</body>
</html>`)
	return b.String(), nil
}
