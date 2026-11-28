package main

import (
	"context"
	"flag"
	"fmt"
	"io"
	"os"
	"strings"

	"sr-aurum/internal/config"
	"sr-aurum/internal/research/report"
	"sr-aurum/internal/sweeper"
)

// FormatDryRunReport formatea un DryRunReport legible para salida estándar de consola en el subcomando plan.
func FormatDryRunReport(report sweeper.DryRunReport) string {
	tfs := make([]string, len(report.AllRequiredTFs))
	for i, tf := range report.AllRequiredTFs {
		tfs[i] = string(tf)
	}

	var b strings.Builder
	fmt.Fprintf(&b, "=== AURUM SWEEP DRY-RUN (%s) ===\n", report.SweepID)
	fmt.Fprintf(&b, "Combinaciones brutas:   %d\n", report.BruteCombinations)
	fmt.Fprintf(&b, "Filtradas (constraints): %d\n", report.FilteredOut)
	fmt.Fprintf(&b, "Combinaciones válidas:  %d (max=%d)\n", report.ValidCombinations, report.MaxCombinations)
	fmt.Fprintf(&b, "Timeframes requeridos:  [%s]\n", strings.Join(tfs, ", "))
	fmt.Fprintf(&b, "Features únicas:        %d\n", report.TotalUniqueFeatures)
	fmt.Fprintf(&b, "RAM estimada (MiB):     velas=%.2f | caché=%.2f (presupuesto=%d) | ledgers=%.2f\n",
		report.EstimatedCandlesRAMMB, report.EstimatedCacheRAMMB, report.FeatureCacheMaxMB, report.EstimatedLedgersRAMMB)
	if report.CacheExceedsBudget {
		fmt.Fprintf(&b, "AVISO: caché estimada supera presupuesto; se activará evicción LRU.\n")
	}
	for _, w := range report.Warnings {
		fmt.Fprintf(&b, "WARNING: %s\n", w)
	}
	return b.String()
}

// RunCLI ejecuta el despachador CLI de aurum-sweep soportando los subcomandos plan (Dry-Run sin abrir market.db), run (ejecución del pool y persistencia en data/research.db) y report (dashboard HTML interactivo con ML y Block Bootstrap desde research.db).
func RunCLI(args []string, stdout, stderr io.Writer) int {
	if len(args) == 0 {
		printUsage(stderr)
		return 2
	}

	subcmd := args[0]
	rest := args[1:]

	switch subcmd {
	case "plan":
		return runPlanSubcmd(rest, stdout, stderr)
	case "run":
		return runExecSubcmd(rest, stdout, stderr)
	case "report":
		return runReportSubcmd(rest, stdout, stderr)
	case "-h", "--help", "help":
		printUsage(stdout)
		return 0
	default:
		fmt.Fprintf(stderr, "subcomando desconocido %q\n", subcmd)
		printUsage(stderr)
		return 2
	}
}

func printUsage(w io.Writer) {
	fmt.Fprintln(w, "Uso: aurum-sweep <plan|run|report> [-sweep <swp_XXXXXXXX>] [-sweep-path <ruta>] [-user <usr_XXXXXXXX>] [-workers N] [-db <research.db>] [-out <dashboard.html>]")
}

func runPlanSubcmd(args []string, stdout, stderr io.Writer) int {
	fs := flag.NewFlagSet("plan", flag.ContinueOnError)
	fs.SetOutput(stderr)
	sweepID := fs.String("sweep", "", "ID del sweep (ej. swp_00000001)")
	sweepPath := fs.String("sweep-path", "", "Ruta explícita al archivo YAML del sweep")
	callerUser := fs.String("user", "", "ID del usuario solicitante (ej. usr_00000001)")

	if err := fs.Parse(args); err != nil {
		return 2
	}
	if *sweepID == "" && *sweepPath == "" {
		fmt.Fprintln(stderr, "error: debe especificar -sweep o -sweep-path")
		return 2
	}

	paths := config.ResolvePaths()
	plan, err := sweeper.PlanSweep(sweeper.PlanOptions{
		Paths:        paths,
		CallerUserID: *callerUser,
		SweepID:      *sweepID,
		SweepPath:    *sweepPath,
	})
	if err != nil {
		fmt.Fprintf(stderr, "error en plan: %v\n", err)
		return 1
	}

	fmt.Fprint(stdout, FormatDryRunReport(plan.Report))
	return 0
}

func runExecSubcmd(args []string, stdout, stderr io.Writer) int {
	fs := flag.NewFlagSet("run", flag.ContinueOnError)
	fs.SetOutput(stderr)
	sweepID := fs.String("sweep", "", "ID del sweep (ej. swp_00000001)")
	sweepPath := fs.String("sweep-path", "", "Ruta explícita al archivo YAML del sweep")
	callerUser := fs.String("user", "", "ID del usuario solicitante (ej. usr_00000001)")
	workers := fs.Int("workers", 0, "Cantidad de workers concurrentes (0 = config/NumCPU)")

	if err := fs.Parse(args); err != nil {
		return 2
	}
	if *sweepID == "" && *sweepPath == "" {
		fmt.Fprintln(stderr, "error: debe especificar -sweep o -sweep-path")
		return 2
	}

	paths := config.ResolvePaths()
	plan, err := sweeper.PlanSweep(sweeper.PlanOptions{
		Paths:        paths,
		CallerUserID: *callerUser,
		SweepID:      *sweepID,
		SweepPath:    *sweepPath,
	})
	if err != nil {
		fmt.Fprintf(stderr, "error planificando sweep: %v\n", err)
		return 1
	}

	ctx := context.Background()
	res, err := sweeper.RunSweep(ctx, plan, sweeper.RunOptions{
		Workers:      *workers,
		MarketDBPath: paths.MarketDBPath(),
	})
	if err != nil {
		fmt.Fprintf(stderr, "error ejecutando sweep: %v\n", err)
		return 1
	}

	researchDB := paths.ResearchDBPath()
	if err := sweeper.SaveSweepToSQLite(ctx, researchDB, res); err != nil {
		fmt.Fprintf(stderr, "error persistiendo en research.db: %v\n", err)
		return 1
	}

	fmt.Fprint(stdout, FormatDryRunReport(plan.Report))
	fmt.Fprintf(stdout, "Sweep %s completado: %d períodos, %d celdas persistidas en %s\n",
		plan.SweepConfig.SweepID.Value, len(res.Windows), len(res.Cells), researchDB)
	return 0
}

func runReportSubcmd(args []string, stdout, stderr io.Writer) int {
	fs := flag.NewFlagSet("report", flag.ContinueOnError)
	fs.SetOutput(stderr)
	paths := config.ResolvePaths()
	dbPath := fs.String("db", paths.ResearchDBPath(), "Ruta a data/research.db")
	sweepID := fs.String("sweep", "", "ID del sweep a reportar (vacío = más reciente)")
	outPath := fs.String("out", "temp/reportes_html/dashboard_research.html", "Ruta de salida del dashboard HTML interactivo")
	sims := fs.Int("sims", 5000, "Cantidad de simulaciones Monte Carlo (Block Bootstrap)")
	block := fs.Int("block", 0, "Tamaño de bloque para Block Bootstrap (0 = automático)")

	if err := fs.Parse(args); err != nil {
		return 2
	}

	payload, err := report.BuildDashboardFromSQLite(context.Background(), report.DashboardOptions{
		ResearchDBPath: *dbPath,
		SweepID:        *sweepID,
		OutputHTMLPath: *outPath,
		BootstrapSims:  *sims,
		BootstrapBlock: *block,
	})
	if err != nil {
		fmt.Fprintf(stderr, "error generando dashboard: %v\n", err)
		return 1
	}

	fmt.Fprintf(stdout, "Dashboard generado -> %s (sweep=%s, celdas=%d, períodos=%d)\n",
		*outPath, payload.Run.SweepID, len(payload.Cells), len(payload.Periods))
	return 0
}

func main() {
	os.Exit(RunCLI(os.Args[1:], os.Stdout, os.Stderr))
}
