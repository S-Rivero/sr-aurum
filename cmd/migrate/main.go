package main

import (
	"context"
	"fmt"
	"os"
	"path/filepath"
	"time"

	"sr-aurum/internal/config"
	"sr-aurum/internal/storage/sqlite"
)

func main() {
	paths := config.ResolvePaths()
	legacyDB := paths.LegacyMarketDBPath()
	targetDB := paths.MarketDBPath()

	fmt.Printf("============================================================\n")
	fmt.Printf("sr-aurum: Migración de Base de Datos de Mercado (Go 1.23)\n")
	fmt.Printf("============================================================\n")
	fmt.Printf("Origen (Legacy Python): %s\n", legacyDB)
	fmt.Printf("Destino (Clean Go):     %s\n", targetDB)

	if _, err := os.Stat(legacyDB); os.IsNotExist(err) {
		fmt.Fprintf(os.Stderr, "\n[ERROR] No se encontró el archivo de origen: %s\n", legacyDB)
		os.Exit(1)
	}

	// Asegurar directorio destino
	if err := os.MkdirAll(filepath.Dir(targetDB), 0755); err != nil {
		fmt.Fprintf(os.Stderr, "\n[ERROR] No se pudo crear el directorio destino: %v\n", err)
		os.Exit(1)
	}

	fmt.Printf("\nEjecutando streaming transaccional zero-alloc...\n")
	start := time.Now()

	err := sqlite.MigrateFromLegacyDB(context.Background(), legacyDB, targetDB)
	if err != nil {
		fmt.Fprintf(os.Stderr, "\n[ERROR] Error durante la migración: %v\n", err)
		os.Exit(1)
	}

	elapsed := time.Since(start)
	fi, _ := os.Stat(targetDB)
	var sizeMB float64
	if fi != nil {
		sizeMB = float64(fi.Size()) / (1024 * 1024)
	}

	fmt.Printf("\n[ÉXITO] Migración completada en %v\n", elapsed)
	fmt.Printf("Tamaño final en disco: %.2f MB\n", sizeMB)
	fmt.Printf("============================================================\n")
}
