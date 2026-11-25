package runtime

import (
	"errors"
	"fmt"

	"sr-aurum/internal/engine/loop"
	"sr-aurum/internal/engine/rules"
	"sr-aurum/internal/storage"
	"sr-aurum/pkg/domain"
	"sr-aurum/pkg/indicators"
)

type featureLookup func(name string) (indicators.IndicatorResult, bool)

// AssembleFromCandles precomputa los indicadores en FeatureStore sobre las series por timeframe,
// enlaza el AST compilado y construye un *loop.TradingLoop listo para ejecutar con 0 allocs/op en el hot-path.
func AssembleFromCandles(compiled *CompiledSleeve, candlesByTF map[domain.Timeframe][]domain.Candle, fundingEvents []domain.FundingEvent) (*loop.TradingLoop, error) {
	if compiled == nil {
		return nil, errors.New("compiled sleeve nil")
	}
	if len(compiled.ActiveTFs) == 0 {
		return nil, errors.New("compiled sleeve sin timeframes activos")
	}
	if candlesByTF == nil {
		return nil, errors.New("mapa candlesByTF nil")
	}

	tfCandles := make([][]domain.Candle, len(compiled.ActiveTFs))
	fs := indicators.NewFeatureStore()

	for i, tf := range compiled.ActiveTFs {
		candles, ok := candlesByTF[tf]
		if !ok || len(candles) == 0 {
			return nil, fmt.Errorf("falta serie de velas no vacía para timeframe activo '%s'", tf)
		}
		tfCandles[i] = candles
		fs.SetCandles(tf, candles)
	}

	fs.ComputeBatch(compiled.FeatureSpecs)

	entryRule, err := materializeRule(compiled.EntryAST, fs.Get)
	if err != nil {
		return nil, fmt.Errorf("error enlazando entry_rule: %w", err)
	}

	var exitRule rules.Rule
	if compiled.ExitAST != nil {
		exitRule, err = materializeRule(*compiled.ExitAST, fs.Get)
		if err != nil {
			return nil, fmt.Errorf("error enlazando exit_rule: %w", err)
		}
	}

	cfg := compiled.LoopBaseConfig
	cfg.EntryRule = entryRule
	cfg.ExitRule = exitRule
	if compiled.ATRFeatureName != "" {
		res, ok := fs.Get(compiled.ATRFeatureName)
		if !ok {
			return nil, fmt.Errorf("feature ATR '%s' no encontrada en FeatureStore", compiled.ATRFeatureName)
		}
		cfg.ATRValues = res.Values
		cfg.ATRTFSlot = compiled.ATRTFSlot
	}

	return loop.NewTradingLoop(cfg, tfCandles, fundingEvents), nil
}

// AssembleFromFrameCache extrae las series requeridas desde un *storage.FrameCache existente y ensambla el TradingLoop.
func AssembleFromFrameCache(compiled *CompiledSleeve, fc *storage.FrameCache, fundingEvents []domain.FundingEvent) (*loop.TradingLoop, error) {
	if compiled == nil {
		return nil, errors.New("compiled sleeve nil")
	}
	if fc == nil {
		return nil, errors.New("FrameCache nil")
	}

	candlesByTF := make(map[domain.Timeframe][]domain.Candle, len(compiled.ActiveTFs))
	for _, tf := range compiled.ActiveTFs {
		series, ok := fc.Get(tf)
		if (!ok || series.IsEmpty()) && tf == domain.TF1m && !fc.Base.IsEmpty() {
			series = fc.Base
			ok = true
		}
		if !ok || series.IsEmpty() {
			return nil, fmt.Errorf("FrameCache no contiene velas para timeframe '%s'", tf)
		}
		candlesByTF[tf] = series.Candles
	}
	return AssembleFromCandles(compiled, candlesByTF, fundingEvents)
}

// AssembleFromBase1m resamplea una serie base de 1m hacia todos los ActiveTFs requeridos y ensambla el TradingLoop.
func AssembleFromBase1m(compiled *CompiledSleeve, base1m []domain.Candle, fundingEvents []domain.FundingEvent) (*loop.TradingLoop, error) {
	if compiled == nil {
		return nil, errors.New("compiled sleeve nil")
	}
	if len(base1m) == 0 {
		return nil, errors.New("serie base 1m vacía")
	}

	candlesByTF := make(map[domain.Timeframe][]domain.Candle, len(compiled.ActiveTFs))
	for _, tf := range compiled.ActiveTFs {
		if tf == domain.TF1m {
			candlesByTF[tf] = base1m
			continue
		}
		resampled, err := storage.Resample(base1m, tf)
		if err != nil {
			return nil, fmt.Errorf("error resampleando 1m -> %s: %w", tf, err)
		}
		if len(resampled) == 0 {
			return nil, fmt.Errorf("serie resampleada para '%s' quedó vacía (velas base insuficientes)", tf)
		}
		candlesByTF[tf] = resampled
	}
	return AssembleFromCandles(compiled, candlesByTF, fundingEvents)
}

// AssembleConfigOnly enlaza EntryAST y ExitAST contra un mapa de IndicatorResult ya resueltos (ej. desde FeatureCache)
// y retorna el loop.LoopConfig listo para invocar TradingLoop.Reset(...) sin alocar memoria de indicadores.
func AssembleConfigOnly(
	compiled *CompiledSleeve,
	resolved map[string]indicators.IndicatorResult,
	loopOverrides ...func(*loop.LoopConfig),
) (loop.LoopConfig, error) {
	if compiled == nil {
		return loop.LoopConfig{}, errors.New("compiled sleeve nil")
	}
	if resolved == nil {
		return loop.LoopConfig{}, errors.New("mapa resolved de features nil")
	}

	for _, spec := range compiled.FeatureSpecs {
		if _, ok := resolved[spec.Name]; !ok {
			return loop.LoopConfig{}, fmt.Errorf("feature '%s' faltante en mapa resolved", spec.Name)
		}
	}

	lookup := func(name string) (indicators.IndicatorResult, bool) {
		res, ok := resolved[name]
		return res, ok
	}

	entryRule, err := materializeRule(compiled.EntryAST, lookup)
	if err != nil {
		return loop.LoopConfig{}, fmt.Errorf("error enlazando entry_rule: %w", err)
	}

	var exitRule rules.Rule
	if compiled.ExitAST != nil {
		exitRule, err = materializeRule(*compiled.ExitAST, lookup)
		if err != nil {
			return loop.LoopConfig{}, fmt.Errorf("error enlazando exit_rule: %w", err)
		}
	}

	cfg := compiled.LoopBaseConfig
	cfg.EntryRule = entryRule
	cfg.ExitRule = exitRule
	if compiled.ATRFeatureName != "" {
		res, ok := resolved[compiled.ATRFeatureName]
		if !ok {
			return loop.LoopConfig{}, fmt.Errorf("feature ATR '%s' faltante en mapa resolved", compiled.ATRFeatureName)
		}
		cfg.ATRValues = res.Values
		cfg.ATRTFSlot = compiled.ATRTFSlot
	}

	for _, ov := range loopOverrides {
		if ov != nil {
			ov(&cfg)
		}
	}

	return cfg, nil
}

// AssembleWithResolvedFeatures construye un *loop.TradingLoop nuevo a partir de AssembleConfigOnly reutilizando
// series de indicadores ya calculadas externamente.
func AssembleWithResolvedFeatures(
	compiled *CompiledSleeve,
	tfCandles [][]domain.Candle,
	resolved map[string]indicators.IndicatorResult,
	fundingEvents []domain.FundingEvent,
	loopOverrides ...func(*loop.LoopConfig),
) (*loop.TradingLoop, error) {
	if compiled == nil {
		return nil, errors.New("compiled sleeve nil")
	}
	if len(compiled.ActiveTFs) == 0 {
		return nil, errors.New("compiled sleeve sin timeframes activos")
	}
	if len(tfCandles) != len(compiled.ActiveTFs) {
		return nil, fmt.Errorf("cantidad de series tfCandles (%d) no coincide con ActiveTFs (%d)", len(tfCandles), len(compiled.ActiveTFs))
	}
	for i, c := range tfCandles {
		if len(c) == 0 {
			return nil, fmt.Errorf("serie de velas vacía para timeframe activo '%s'", compiled.ActiveTFs[i])
		}
	}

	cfg, err := AssembleConfigOnly(compiled, resolved, loopOverrides...)
	if err != nil {
		return nil, err
	}

	return loop.NewTradingLoop(cfg, tfCandles, fundingEvents), nil
}

func materializeRule(node CompiledRuleNode, get featureLookup) (rules.Rule, error) {
	switch node.Op {
	case OpAnd:
		sub := make([]rules.Rule, len(node.Children))
		for i, ch := range node.Children {
			r, err := materializeRule(ch, get)
			if err != nil {
				return nil, err
			}
			sub[i] = r
		}
		return rules.And(sub...), nil

	case OpOr:
		sub := make([]rules.Rule, len(node.Children))
		for i, ch := range node.Children {
			r, err := materializeRule(ch, get)
			if err != nil {
				return nil, err
			}
			sub[i] = r
		}
		return rules.Or(sub...), nil

	case OpNot:
		if node.Child == nil {
			return nil, errors.New("nodo not sin hijo")
		}
		sub, err := materializeRule(*node.Child, get)
		if err != nil {
			return nil, err
		}
		return rules.Not(sub), nil

	case OpGT:
		l, err := materializeOperand(node.Left, get)
		if err != nil {
			return nil, err
		}
		r, err := materializeOperand(node.Right, get)
		if err != nil {
			return nil, err
		}
		return rules.GreaterThan(l, r), nil

	case OpLT:
		l, err := materializeOperand(node.Left, get)
		if err != nil {
			return nil, err
		}
		r, err := materializeOperand(node.Right, get)
		if err != nil {
			return nil, err
		}
		return rules.LessThan(l, r), nil

	case OpCrossAbove:
		l, err := materializeOperand(node.Left, get)
		if err != nil {
			return nil, err
		}
		r, err := materializeOperand(node.Right, get)
		if err != nil {
			return nil, err
		}
		return rules.CrossAbove(l, r), nil

	case OpCrossBelow:
		l, err := materializeOperand(node.Left, get)
		if err != nil {
			return nil, err
		}
		r, err := materializeOperand(node.Right, get)
		if err != nil {
			return nil, err
		}
		return rules.CrossBelow(l, r), nil

	default:
		return nil, fmt.Errorf("operador no soportado '%s'", node.Op)
	}
}

func materializeOperand(op CompiledOperand, get featureLookup) (rules.Operand, error) {
	if !op.IsSeries {
		return rules.NewConstOperand(op.Constant), nil
	}
	res, ok := get(op.FeatureName)
	if !ok {
		return rules.Operand{}, fmt.Errorf("feature '%s' no encontrada en mapa de indicadores", op.FeatureName)
	}
	return rules.NewSeriesOperand(res, op.TFSlot), nil
}
