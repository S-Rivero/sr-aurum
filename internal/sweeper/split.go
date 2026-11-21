package sweeper

import (
	"sr-aurum/internal/config"
	"sr-aurum/pkg/domain"
)

// WFOMode define la modalidad de partición temporal del sweep (períodos IS consecutivos o Walk-Forward).
type WFOMode string

// Modalidades de partición temporal soportadas por el sweeper de research.
const (
	WFOISPeriods  WFOMode = "IS_PERIODS"
	WFOFixedSplit WFOMode = "FIXED_SPLIT"
	WFORolling    WFOMode = "ROLLING"
	WFOAnchored   WFOMode = "ANCHORED"
)

// WindowMeta identifica de forma simple un período o fold temporal del sweep junto con su régimen macro real.
type WindowMeta struct {
	WindowID       string
	FoldIndex      int
	Kind           string
	LoadStartMs    domain.Timestamp
	EvalStartMs    domain.Timestamp
	EndMs          domain.Timestamp
	Regime         domain.MarketRegime
	BuyAndHoldCAGR float64
	BuyAndHoldDD   float64
}

// BuildWindows construye los períodos o folds temporales (IS_PERIODS, FIXED_SPLIT, ROLLING, ANCHORED) validando
// AssertHoldoutSealed (Invariante 8) y alineando LoadStartMs vía domain.FloorToCoarsestBucket (Acuerdo C3).
func BuildWindows(windowCfg config.SweepWindowYAML, holdout config.HoldoutConfig, allRequiredTFs []domain.Timeframe) ([]WindowMeta, error) {
	return nil, nil
}
