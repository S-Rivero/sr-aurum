package config

import (
	"os"
	"path/filepath"
	"testing"
)

func TestResolvePathsDefaults(t *testing.T) {
	// Asegurar variables de entorno limpias
	os.Unsetenv("AURUM_DATA_DIR")
	os.Unsetenv("AURUM_CONFIG_DIR")
	os.Unsetenv("AURUM_LEGACY_DIR")

	paths := ResolvePaths()

	if paths.DataDir != "data" {
		t.Fatalf("DataDir default incorrecto: %s", paths.DataDir)
	}
	if paths.ConfigDir != "config" {
		t.Fatalf("ConfigDir default incorrecto: %s", paths.ConfigDir)
	}
	if paths.LegacyDir != "z_legacy_python" {
		t.Fatalf("LegacyDir default incorrecto: %s", paths.LegacyDir)
	}

	if paths.MarketDBPath() != filepath.Join("data", "market.db") {
		t.Fatalf("MarketDBPath incorrecto: %s", paths.MarketDBPath())
	}
	if paths.LegacyMarketDBPath() != filepath.Join("z_legacy_python", "data", "market.db") {
		t.Fatalf("LegacyMarketDBPath incorrecto: %s", paths.LegacyMarketDBPath())
	}
	if paths.BinanceFixturesDir() != filepath.Join("z_legacy_python", "tests", "fixtures", "binance") {
		t.Fatalf("BinanceFixturesDir incorrecto: %s", paths.BinanceFixturesDir())
	}
	if paths.KnownGapsPath() != filepath.Join("config", "known_gaps.yaml") {
		t.Fatalf("KnownGapsPath incorrecto: %s", paths.KnownGapsPath())
	}
}

func TestResolvePathsEnvOverrides(t *testing.T) {
	t.Setenv("AURUM_DATA_DIR", "/custom/data")
	t.Setenv("AURUM_CONFIG_DIR", "/custom/config")
	t.Setenv("AURUM_LEGACY_DIR", "/custom/legacy")

	paths := ResolvePaths()

	if paths.DataDir != "/custom/data" {
		t.Fatalf("DataDir env override falló: %s", paths.DataDir)
	}
	if paths.ConfigDir != "/custom/config" {
		t.Fatalf("ConfigDir env override falló: %s", paths.ConfigDir)
	}
	if paths.LegacyDir != "/custom/legacy" {
		t.Fatalf("LegacyDir env override falló: %s", paths.LegacyDir)
	}
}
