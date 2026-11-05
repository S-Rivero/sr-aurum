package config

import (
	"os"
	"path/filepath"
)

type Paths struct {
	DataDir   string
	ConfigDir string
	LegacyDir string
}

func ResolvePaths() Paths {
	dataDir := os.Getenv("AURUM_DATA_DIR")
	if dataDir == "" {
		dataDir = "data"
	}

	configDir := os.Getenv("AURUM_CONFIG_DIR")
	if configDir == "" {
		configDir = "config"
	}

	legacyDir := os.Getenv("AURUM_LEGACY_DIR")
	if legacyDir == "" {
		legacyDir = "z_legacy_python"
	}

	return Paths{
		DataDir:   dataDir,
		ConfigDir: configDir,
		LegacyDir: legacyDir,
	}
}

func (p Paths) MarketDBPath() string {
	return filepath.Join(p.DataDir, "market.db")
}

func (p Paths) LegacyMarketDBPath() string {
	return filepath.Join(p.LegacyDir, "data", "market.db")
}

func (p Paths) BinanceFixturesDir() string {
	return filepath.Join(p.LegacyDir, "tests", "fixtures", "binance")
}

func (p Paths) KnownGapsPath() string {
	return filepath.Join(p.ConfigDir, "known_gaps.yaml")
}
