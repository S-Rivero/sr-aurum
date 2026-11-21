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
	if paths.KnownGapsPath() != filepath.Join("config", "system", "known_gaps.yaml") {
		t.Fatalf("KnownGapsPath incorrecto: %s", paths.KnownGapsPath())
	}
	if paths.ActiveConfigPath() != filepath.Join("config", "active_config.yaml") {
		t.Fatalf("ActiveConfigPath incorrecto: %s", paths.ActiveConfigPath())
	}
	if paths.SystemDir() != filepath.Join("config", "system") {
		t.Fatalf("SystemDir incorrecto: %s", paths.SystemDir())
	}
	if paths.InstrumentsPath() != filepath.Join("config", "system", "instruments.yaml") {
		t.Fatalf("InstrumentsPath incorrecto: %s", paths.InstrumentsPath())
	}
	if paths.FeeTiersPath() != filepath.Join("config", "system", "fee_tiers.yaml") {
		t.Fatalf("FeeTiersPath incorrecto: %s", paths.FeeTiersPath())
	}
	if paths.UniversePath() != filepath.Join("config", "system", "universe.yaml") {
		t.Fatalf("UniversePath incorrecto: %s", paths.UniversePath())
	}
	if paths.StrategiesDir() != filepath.Join("config", "strategies") {
		t.Fatalf("StrategiesDir incorrecto: %s", paths.StrategiesDir())
	}
	if paths.ProfilesDir() != filepath.Join("config", "profiles") {
		t.Fatalf("ProfilesDir incorrecto: %s", paths.ProfilesDir())
	}
	if paths.HoldoutPath() != filepath.Join("config", "research", "holdout.yaml") {
		t.Fatalf("HoldoutPath incorrecto: %s", paths.HoldoutPath())
	}
	if paths.SweepsDir() != filepath.Join("config", "research", "sweeps") {
		t.Fatalf("SweepsDir incorrecto: %s", paths.SweepsDir())
	}
	if paths.ResearchDBPath() != filepath.Join("data", "research.db") {
		t.Fatalf("ResearchDBPath incorrecto: %s", paths.ResearchDBPath())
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
	if paths.HoldoutPath() != filepath.Join("/custom/config", "research", "holdout.yaml") {
		t.Fatalf("HoldoutPath env override falló: %s", paths.HoldoutPath())
	}
	if paths.SweepsDir() != filepath.Join("/custom/config", "research", "sweeps") {
		t.Fatalf("SweepsDir env override falló: %s", paths.SweepsDir())
	}
	if paths.ResearchDBPath() != filepath.Join("/custom/data", "research.db") {
		t.Fatalf("ResearchDBPath env override falló: %s", paths.ResearchDBPath())
	}
}
