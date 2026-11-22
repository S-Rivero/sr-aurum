package main

import (
	"io"
	"os"

	"sr-aurum/internal/sweeper"
)

// FormatDryRunReport formatea un DryRunReport legible para salida estándar de consola en el subcomando plan.
func FormatDryRunReport(report sweeper.DryRunReport) string {
	return ""
}

// RunCLI ejecuta el despachador CLI de aurum-sweep soportando los subcomandos plan (Dry-Run sin abrir market.db) y run (ejecución del pool y persistencia en data/research.db).
func RunCLI(args []string, stdout, stderr io.Writer) int {
	return 1
}

func main() {
	os.Exit(RunCLI(os.Args[1:], os.Stdout, os.Stderr))
}
