package config

import (
	"errors"
	"fmt"
	"path/filepath"
	"strings"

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

var validWindowModes = map[string]struct{}{
	"IS_PERIODS":  {},
	"FIXED_SPLIT": {},
	"ROLLING":     {},
	"ANCHORED":    {},
}

var validSweepFilterOps = map[string]struct{}{
	"lt":        {},
	"lte":       {},
	"gt":        {},
	"gte":       {},
	"eq":        {},
	"neq":       {},
	"ratio_gte": {},
	"ratio_lte": {},
	"diff_gte":  {},
}

var validTargetMetrics = map[string]struct{}{
	"calmar":        {},
	"sortino":       {},
	"sharpe":        {},
	"excess_cagr":   {},
	"profit_factor": {},
}

// LoadHoldout carga y valida estrictamente el archivo de sello de holdout (KnownFields, sufijo Z y applies_to == "all").
func LoadHoldout(path string) (HoldoutConfig, error) {
	var hc HoldoutConfig
	if _, err := decodeStrictYAML(path, &hc); err != nil {
		return HoldoutConfig{}, err
	}
	if hc.Cutoff.Ms <= 0 {
		return HoldoutConfig{}, errors.New("holdout.yaml: cutoff obligatorio y positivo en UTC con sufijo 'Z'")
	}
	if hc.AppliesTo.Value != HoldoutAppliesAll {
		return HoldoutConfig{}, fmt.Errorf("holdout.yaml: applies_to debe ser '%s', recibido '%s'", HoldoutAppliesAll, hc.AppliesTo.Value)
	}
	return hc, nil
}

// AssertHoldoutSealed verifica que el fin de ventana del sweep no cruce la fecha de corte sellada del holdout (Invariante 8).
// Retorna error explícito si endMs <= 0, cutoffMs <= 0 o endMs > cutoffMs.
func AssertHoldoutSealed(endMs, cutoffMs domain.Timestamp) error {
	if endMs <= 0 {
		return fmt.Errorf("violación de holdout (Invariante 8): endMs inválido (%d)", endMs)
	}
	if cutoffMs <= 0 {
		return fmt.Errorf("violación de holdout (Invariante 8): cutoffMs inválido (%d)", cutoffMs)
	}
	if endMs > cutoffMs {
		return fmt.Errorf("violación de holdout sellado (Invariante 8): window.end (%d) supera holdout.cutoff (%d)", endMs, cutoffMs)
	}
	return nil
}

// LoadSweepConfig carga y valida estrictamente un archivo YAML de configuración de sweep (IDs, defaults y anti-secretos).
func LoadSweepConfig(path string) (SweepConfigYAML, error) {
	var sc SweepConfigYAML
	if _, err := decodeStrictYAML(path, &sc); err != nil {
		return SweepConfigYAML{}, err
	}

	if err := checkIdentifier("sweep_id", sc.SweepID.Value, ReSweepID); err != nil {
		return SweepConfigYAML{}, err
	}
	if err := checkIdentifier("profile_ref", sc.ProfileRef.Value, ReProfileRef); err != nil {
		return SweepConfigYAML{}, err
	}
	if err := checkIdentifier("sleeve_id", sc.SleeveID.Value, ReSleeveID); err != nil {
		return SweepConfigYAML{}, err
	}

	if sc.MaxCombinations == 0 {
		sc.MaxCombinations = DefaultMaxCombinations
	} else if sc.MaxCombinations < 0 {
		return SweepConfigYAML{}, fmt.Errorf("max_combinations debe ser > 0, recibido %d", sc.MaxCombinations)
	}

	if sc.OnConstraintViolation.Value == "" {
		sc.OnConstraintViolation.Value = ViolationModeSkip
	} else if sc.OnConstraintViolation.Value != ViolationModeError && sc.OnConstraintViolation.Value != ViolationModeSkip {
		return SweepConfigYAML{}, fmt.Errorf("on_constraint_violation inválido '%s': debe ser '%s' o '%s'",
			sc.OnConstraintViolation.Value, ViolationModeError, ViolationModeSkip)
	}

	if sc.Execution.Workers < 0 {
		return SweepConfigYAML{}, fmt.Errorf("execution.workers debe ser >= 0, recibido %d", sc.Execution.Workers)
	}
	if sc.Execution.FeatureCacheMaxMB == 0 {
		sc.Execution.FeatureCacheMaxMB = DefaultFeatureCacheMaxMB
	} else if sc.Execution.FeatureCacheMaxMB < 0 {
		return SweepConfigYAML{}, fmt.Errorf("execution.feature_cache_max_mb debe ser > 0, recibido %d", sc.Execution.FeatureCacheMaxMB)
	}
	if sc.Execution.InitialLedgerCap == 0 {
		sc.Execution.InitialLedgerCap = DefaultInitialLedgerCap
	} else if sc.Execution.InitialLedgerCap < 0 {
		return SweepConfigYAML{}, fmt.Errorf("execution.initial_ledger_cap debe ser > 0, recibido %d", sc.Execution.InitialLedgerCap)
	}

	if err := validateSweepWindow(sc.Window); err != nil {
		return SweepConfigYAML{}, err
	}

	if len(sc.Params) == 0 {
		return SweepConfigYAML{}, errors.New("sweep YAML: sección params: debe declarar al menos un parámetro")
	}
	for k := range sc.Params {
		if err := checkForbiddenSecretKey(k); err != nil {
			return SweepConfigYAML{}, err
		}
		if err := checkIdentifier("param", k, ReParamOrFeature); err != nil {
			return SweepConfigYAML{}, err
		}
	}

	for i, f := range sc.Filters {
		if strings.TrimSpace(f.Left.Value) == "" || strings.TrimSpace(f.Right.Value) == "" {
			return SweepConfigYAML{}, fmt.Errorf("filters[%d]: left y right son obligatorios", i)
		}
		if _, ok := validSweepFilterOps[f.Op.Value]; !ok {
			return SweepConfigYAML{}, fmt.Errorf("filters[%d]: operador '%s' no soportado", i, f.Op.Value)
		}
		if f.Op.Value == "ratio_gte" || f.Op.Value == "ratio_lte" {
			if !f.Factor.Present || f.Factor.Tag != "!!str" {
				return SweepConfigYAML{}, fmt.Errorf("filters[%d]: operador '%s' requiere factor entrecomillado (!!str, contrato D2)", i, f.Op.Value)
			}
			if _, err := domain.ParseRate(f.Factor.Value); err != nil {
				return SweepConfigYAML{}, fmt.Errorf("filters[%d]: factor inválido '%s': %w", i, f.Factor.Value, err)
			}
		}
		if f.Op.Value == "diff_gte" && !f.MinDiff.Present {
			return SweepConfigYAML{}, fmt.Errorf("filters[%d]: operador 'diff_gte' requiere min_diff", i)
		}
	}

	if _, ok := validTargetMetrics[sc.Plateau.TargetMetric.Value]; !ok {
		return SweepConfigYAML{}, fmt.Errorf("plateau.target_metric inválido '%s'", sc.Plateau.TargetMetric.Value)
	}
	if sc.Plateau.MinTrades < 0 {
		return SweepConfigYAML{}, fmt.Errorf("plateau.min_trades debe ser >= 0, recibido %d", sc.Plateau.MinTrades)
	}
	if sc.Plateau.LowFreqMaxTradesPerYear == 0 {
		sc.Plateau.LowFreqMaxTradesPerYear = DefaultLowFreqTradesYear
	} else if sc.Plateau.LowFreqMaxTradesPerYear < 0 {
		return SweepConfigYAML{}, fmt.Errorf("plateau.low_freq_max_trades_per_year debe ser > 0, recibido %d", sc.Plateau.LowFreqMaxTradesPerYear)
	}
	if sc.Plateau.MaxDDLimit.Value < 0 {
		return SweepConfigYAML{}, fmt.Errorf("plateau.max_dd_limit debe ser >= 0, recibido %s", sc.Plateau.MaxDDLimit.Raw)
	}
	if sc.Plateau.PlateauFraction.Value < 0 || sc.Plateau.PlateauFraction.Value > domain.Rate(domain.Scale) {
		return SweepConfigYAML{}, fmt.Errorf("plateau.plateau_fraction debe estar en [0, 1], recibido %s", sc.Plateau.PlateauFraction.Raw)
	}

	return sc, nil
}

func validateSweepWindow(w SweepWindowYAML) error {
	if _, ok := validWindowModes[w.Mode.Value]; !ok {
		return fmt.Errorf("window.mode inválido '%s'", w.Mode.Value)
	}
	if w.Start.Ms <= 0 || w.End.Ms <= 0 {
		return errors.New("window.start y window.end son obligatorios en UTC con sufijo 'Z'")
	}
	if w.End.Ms <= w.Start.Ms {
		return fmt.Errorf("window.end (%s) debe ser estrictamente posterior a window.start (%s)", w.End.Raw, w.Start.Raw)
	}
	if w.WarmupDays < 0 {
		return fmt.Errorf("window.warmup_days debe ser >= 0, recibido %d", w.WarmupDays)
	}

	switch w.Mode.Value {
	case "IS_PERIODS":
		if w.PeriodDays <= 0 {
			return fmt.Errorf("window.period_days debe ser > 0 para modo IS_PERIODS, recibido %d", w.PeriodDays)
		}
	case "FIXED_SPLIT":
		if strings.TrimSpace(w.FixedISEnd.Value) == "" {
			return errors.New("window.fixed_is_end es obligatorio para modo FIXED_SPLIT")
		}
		ts, err := parseStrictZonedRFC3339(w.FixedISEnd.Value)
		if err != nil {
			return fmt.Errorf("window.fixed_is_end inválido: %w", err)
		}
		if ts <= w.Start.Ms || ts >= w.End.Ms {
			return fmt.Errorf("window.fixed_is_end (%s) debe estar estrictamente dentro de (window.start, window.end)", w.FixedISEnd.Value)
		}
	case "ROLLING", "ANCHORED":
		if w.TrainDays <= 0 || w.TestDays <= 0 || w.StepDays <= 0 {
			return fmt.Errorf("window.train_days, test_days y step_days deben ser > 0 para modo %s", w.Mode.Value)
		}
	}
	return nil
}

// LoadSweepConfigByID resuelve de forma segura un sweep por su sweep_id confinado dentro de paths.SweepsDir().
func LoadSweepConfigByID(paths Paths, sweepID string) (SweepConfigYAML, error) {
	if err := checkIdentifier("sweep_id", sweepID, ReSweepID); err != nil {
		return SweepConfigYAML{}, err
	}
	target := filepath.Join(paths.SweepsDir(), sweepID+".yaml")
	confined, err := ConfinePathWithinDir(paths.SweepsDir(), target)
	if err != nil {
		return SweepConfigYAML{}, err
	}
	sc, err := LoadSweepConfig(confined)
	if err != nil {
		return SweepConfigYAML{}, err
	}
	if sc.SweepID.Value != sweepID {
		return SweepConfigYAML{}, fmt.Errorf("sweep_id del archivo '%s' no coincide con el ID solicitado '%s'", sc.SweepID.Value, sweepID)
	}
	return sc, nil
}
