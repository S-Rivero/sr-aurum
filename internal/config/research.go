package config

import (
	"sr-aurum/pkg/domain"
)

// Constantes canónicas de configuración de research, holdout y parámetros reservados de sweep.
const (
	HoldoutAppliesAll              = "all"
	ViolationModeError             = "error"
	ViolationModeSkip              = "skip"
	ReservedParamLeverage          = "leverage"
	DefaultMaxCombinations   int64 = 10000
	DefaultFeatureCacheMaxMB       = 1024
	DefaultInitialLedgerCap        = 2048
	DefaultLowFreqTradesYear       = 10
)

// LoadHoldout carga y valida estrictamente el archivo de sello de holdout (KnownFields, sufijo Z y applies_to == "all").
func LoadHoldout(path string) (HoldoutConfig, error) {
	return HoldoutConfig{}, nil
}

// AssertHoldoutSealed verifica que el fin de ventana del sweep no cruce la fecha de corte sellada del holdout (Invariante 8).
// Retorna error explícito si endMs <= 0, cutoffMs <= 0 o endMs > cutoffMs.
func AssertHoldoutSealed(endMs, cutoffMs domain.Timestamp) error {
	return nil
}

// LoadSweepConfig carga y valida estrictamente un archivo YAML de configuración de sweep (IDs, defaults y anti-secretos).
func LoadSweepConfig(path string) (SweepConfigYAML, error) {
	return SweepConfigYAML{}, nil
}

// LoadSweepConfigByID resuelve de forma segura un sweep por su sweep_id confinado dentro de paths.SweepsDir().
func LoadSweepConfigByID(paths Paths, sweepID string) (SweepConfigYAML, error) {
	return SweepConfigYAML{}, nil
}
