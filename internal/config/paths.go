package config

import (
	"os"
	"path/filepath"
)

// Paths centraliza la resolución de directorios y rutas del sistema cumpliendo con el Invariante 11
// (Single Source of Truth para Rutas, sin rutas hardcodeadas en módulos de lógica).
type Paths struct {
	DataDir   string // Directorio base de datos (por defecto "data" o AURUM_DATA_DIR)
	ConfigDir string // Directorio base de configuración (por defecto "config" o AURUM_CONFIG_DIR)
	LegacyDir string // Directorio del repositorio legado Python (por defecto "z_legacy_python" o AURUM_LEGACY_DIR)
}

// ResolvePaths construye y resuelve las rutas leyendo variables de entorno opcionales con fallback a defaults idiomáticos.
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

// MarketDBPath retorna la ruta absoluta o relativa al archivo principal SQLite data/market.db.
func (p Paths) MarketDBPath() string {
	return filepath.Join(p.DataDir, "market.db")
}

// LegacyMarketDBPath retorna la ruta a la base de datos SQLite legada del prototipo Python.
func (p Paths) LegacyMarketDBPath() string {
	return filepath.Join(p.LegacyDir, "data", "market.db")
}

// BinanceFixturesDir retorna la ruta a los archivos CSV de fixtures oficiales de Binance para paridad bit a bit.
func (p Paths) BinanceFixturesDir() string {
	return filepath.Join(p.LegacyDir, "tests", "fixtures", "binance")
}

// KnownGapsPath retorna la ruta al archivo YAML de huecos temporales explicados y documentados.
func (p Paths) KnownGapsPath() string {
	return filepath.Join(p.ConfigDir, "system", "known_gaps.yaml")
}

// ActiveConfigPath retorna la ruta al puntero config/active_config.yaml.
func (p Paths) ActiveConfigPath() string {
	return filepath.Join(p.ConfigDir, "active_config.yaml")
}

// SystemDir retorna el directorio de catálogos de sistema (config/system).
func (p Paths) SystemDir() string {
	return filepath.Join(p.ConfigDir, "system")
}

// InstrumentsPath retorna la ruta al catálogo de especificaciones e historial de instrumentos.
func (p Paths) InstrumentsPath() string {
	return filepath.Join(p.ConfigDir, "system", "instruments.yaml")
}

// FeeTiersPath retorna la ruta al catálogo de escenarios y tiers de comisiones.
func (p Paths) FeeTiersPath() string {
	return filepath.Join(p.ConfigDir, "system", "fee_tiers.yaml")
}

// UniversePath retorna la ruta al catálogo de series históricas del universo.
func (p Paths) UniversePath() string {
	return filepath.Join(p.ConfigDir, "system", "universe.yaml")
}

// StrategiesDir retorna el directorio raíz de plantillas inmutables de estrategia.
func (p Paths) StrategiesDir() string {
	return filepath.Join(p.ConfigDir, "strategies")
}

// ProfilesDir retorna el directorio raíz de perfiles de usuario y cuentas.
func (p Paths) ProfilesDir() string {
	return filepath.Join(p.ConfigDir, "profiles")
}

// HoldoutPath retorna la ruta al archivo de sello de holdout (config/research/holdout.yaml).
func (p Paths) HoldoutPath() string {
	return filepath.Join(p.ConfigDir, "research", "holdout.yaml")
}

// SweepsDir retorna el directorio de configuraciones YAML de sweeps de research (config/research/sweeps).
func (p Paths) SweepsDir() string {
	return filepath.Join(p.ConfigDir, "research", "sweeps")
}

// ResearchDBPath retorna la ruta a la base de datos SQLite dedicada de resultados de research (data/research.db).
func (p Paths) ResearchDBPath() string {
	return filepath.Join(p.DataDir, "research.db")
}
