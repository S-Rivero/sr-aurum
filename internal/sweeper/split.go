package sweeper

import (
	"errors"
	"fmt"
	"strings"
	"time"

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
	if windowCfg.Start.Ms <= 0 || windowCfg.End.Ms <= windowCfg.Start.Ms {
		return nil, fmt.Errorf("ventana inválida: start (%d) debe ser positivo y menor que end (%d)", windowCfg.Start.Ms, windowCfg.End.Ms)
	}
	if err := config.AssertHoldoutSealed(windowCfg.End.Ms, holdout.Cutoff.Ms); err != nil {
		return nil, err
	}
	if windowCfg.WarmupDays < 0 {
		return nil, fmt.Errorf("window.warmup_days debe ser >= 0, recibido %d", windowCfg.WarmupDays)
	}

	const dayMs = 24 * 60 * domain.MinuteInMs
	warmupMs := int64(windowCfg.WarmupDays) * dayMs

	makeWin := func(id string, foldIdx int, kind string, evalStart, end domain.Timestamp) WindowMeta {
		rawLoadStart := evalStart.Add(-warmupMs)
		loadStart := domain.FloorToCoarsestBucket(rawLoadStart, allRequiredTFs...)
		return WindowMeta{
			WindowID:    id,
			FoldIndex:   foldIdx,
			Kind:        kind,
			LoadStartMs: loadStart,
			EvalStartMs: evalStart,
			EndMs:       end,
		}
	}

	switch WFOMode(windowCfg.Mode.Value) {
	case WFOISPeriods:
		if windowCfg.PeriodDays <= 0 {
			return nil, fmt.Errorf("window.period_days debe ser > 0 para modo IS_PERIODS, recibido %d", windowCfg.PeriodDays)
		}
		periodMs := int64(windowCfg.PeriodDays) * dayMs
		est := int((windowCfg.End.Ms.Sub(windowCfg.Start.Ms) + periodMs - 1) / periodMs)
		windows := make([]WindowMeta, 0, est)
		fold := 0
		for cur := windowCfg.Start.Ms; cur < windowCfg.End.Ms; fold++ {
			next := cur.Add(periodMs)
			if next > windowCfg.End.Ms {
				next = windowCfg.End.Ms
			}
			windows = append(windows, makeWin(fmt.Sprintf("P%d_IS", fold+1), fold, "IS", cur, next))
			cur = next
		}
		return windows, nil

	case WFOFixedSplit:
		rawSplit := strings.TrimSpace(windowCfg.FixedISEnd.Value)
		if rawSplit == "" || !strings.HasSuffix(rawSplit, "Z") {
			return nil, fmt.Errorf("window.fixed_is_end inválido '%s': obligatorio en UTC con sufijo 'Z'", windowCfg.FixedISEnd.Value)
		}
		parsed, err := time.Parse(time.RFC3339, rawSplit)
		if err != nil {
			return nil, fmt.Errorf("window.fixed_is_end RFC3339 inválido '%s': %w", rawSplit, err)
		}
		splitMs := domain.NewTimestamp(parsed.UTC().UnixMilli())
		if splitMs <= windowCfg.Start.Ms || splitMs >= windowCfg.End.Ms {
			return nil, fmt.Errorf("window.fixed_is_end (%s) debe estar estrictamente dentro de (start, end)", rawSplit)
		}
		return []WindowMeta{
			makeWin("F0_IS", 0, "IS", windowCfg.Start.Ms, splitMs),
			makeWin("F0_OOS", 0, "OOS", splitMs, windowCfg.End.Ms),
		}, nil

	case WFORolling, WFOAnchored:
		if windowCfg.TrainDays <= 0 || windowCfg.TestDays <= 0 || windowCfg.StepDays <= 0 {
			return nil, fmt.Errorf("train_days, test_days y step_days deben ser > 0 para modo %s", windowCfg.Mode.Value)
		}
		trainMs := int64(windowCfg.TrainDays) * dayMs
		testMs := int64(windowCfg.TestDays) * dayMs
		stepMs := int64(windowCfg.StepDays) * dayMs
		mode := WFOMode(windowCfg.Mode.Value)

		var windows []WindowMeta
		for fold := 0; ; fold++ {
			var isStart, isEnd domain.Timestamp
			if mode == WFOAnchored {
				isStart = windowCfg.Start.Ms
				isEnd = windowCfg.Start.Ms.Add(trainMs + int64(fold)*stepMs)
			} else {
				isStart = windowCfg.Start.Ms.Add(int64(fold) * stepMs)
				isEnd = isStart.Add(trainMs)
			}
			oosStart := isEnd
			if oosStart >= windowCfg.End.Ms {
				break
			}
			oosEnd := oosStart.Add(testMs)
			if oosEnd > windowCfg.End.Ms {
				oosEnd = windowCfg.End.Ms
			}
			windows = append(windows,
				makeWin(fmt.Sprintf("F%d_IS", fold), fold, "IS", isStart, isEnd),
				makeWin(fmt.Sprintf("F%d_OOS", fold), fold, "OOS", oosStart, oosEnd),
			)
			if oosEnd == windowCfg.End.Ms {
				break
			}
		}
		if len(windows) == 0 {
			return nil, errors.New("ventana demasiado corta para construir al menos 1 fold train/test")
		}
		return windows, nil

	default:
		return nil, fmt.Errorf("window.mode no soportado: '%s'", windowCfg.Mode.Value)
	}
}
