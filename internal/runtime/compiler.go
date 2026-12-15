package runtime

import (
	"errors"
	"fmt"
	"math"
	"sort"
	"strconv"
	"strings"

	"sr-aurum/internal/config"
	"sr-aurum/internal/engine/exits"
	"sr-aurum/internal/engine/loop"
	"sr-aurum/internal/engine/venue"
	"sr-aurum/pkg/domain"
	"sr-aurum/pkg/indicators"
)

// Operadores AST y reacciones de salida soportados por el compilador de estrategias.
const (
	OpAnd        = "and"
	OpOr         = "or"
	OpNot        = "not"
	OpGT         = "gt"
	OpLT         = "lt"
	OpCrossAbove = "cross_above"
	OpCrossBelow = "cross_below"

	ConstraintLT  = "lt"
	ConstraintLTE = "lte"
	ConstraintGT  = "gt"
	ConstraintGTE = "gte"

	ReactionClose100Pct       = "CLOSE_100_PCT"
	ReactionClosePartialPct   = "CLOSE_PARTIAL_PCT"
	ReactionMoveSLToBreakeven = "MOVE_SL_TO_BE"
	ReactionCancelRemaining   = "CANCEL_REMAINING"
)

// supportedKinds lists the 21 indicator/price series kinds certified in pkg/indicators.
var supportedKinds = map[indicators.IndicatorKind]struct{}{
	indicators.KindClose:         {},
	indicators.KindHigh:          {},
	indicators.KindLow:           {},
	indicators.KindSMA:           {},
	indicators.KindWMA:           {},
	indicators.KindEMA:           {},
	indicators.KindRSI:           {},
	indicators.KindMACDLine:      {},
	indicators.KindMACDSignal:    {},
	indicators.KindMACDHist:      {},
	indicators.KindStochK:        {},
	indicators.KindStochD:        {},
	indicators.KindWillR:         {},
	indicators.KindATR:           {},
	indicators.KindBBUpper:       {},
	indicators.KindBBMiddle:      {},
	indicators.KindBBLower:       {},
	indicators.KindPlusDI:        {},
	indicators.KindMinusDI:       {},
	indicators.KindADX:           {},
	indicators.KindPSAR:          {},
	indicators.KindDonchianUpper: {},
	indicators.KindDonchianMid:   {},
	indicators.KindDonchianLower: {},
	indicators.KindSupertrend:    {},
	indicators.KindSupertrendDir: {},
	indicators.KindVolume:        {},
	indicators.KindVolumeSMA:     {},
	indicators.KindVolumeRatio:   {},
	indicators.KindATRPct:        {},
	indicators.KindKeltnerUpper:  {},
	indicators.KindKeltnerMid:    {},
	indicators.KindKeltnerLower:  {},
	indicators.KindVWAPRolling:   {},
	indicators.KindVWAPSession:   {},
	indicators.KindROC:           {},
	indicators.KindOBV:           {},
	indicators.KindOBVEMA:        {},
}

// CompiledOperand representa un operando compilado previo al enlace de series calculadas en FeatureStore.
type CompiledOperand struct {
	IsSeries    bool
	FeatureName string
	TFSlot      int
	Constant    float64
}

// CompiledRuleNode representa un nodo compilado del árbol booleano de entrada o salida.
type CompiledRuleNode struct {
	Op       string
	Children []CompiledRuleNode
	Child    *CompiledRuleNode
	Left     CompiledOperand
	Right    CompiledOperand
}

// CompiledSleeve contiene el resultado determinista de compilar un ResolvedSleeve:
// ActiveTFs ordenados, FeatureSpecs, AST validado, configuración de salidas y trazabilidad SHA-256.
type CompiledSleeve struct {
	SleeveID              string
	Venue                 domain.VenueType
	Symbol                domain.Symbol
	TemplateRef           string
	TemplateSHA256        string
	EffectiveParams       map[string]config.ResolvedParam
	EffectiveParamsSHA256 string
	ActiveTFs             []domain.Timeframe
	FeatureSpecs          []indicators.FeatureSpec
	EntryAST              CompiledRuleNode
	ExitAST               *CompiledRuleNode
	ATRFeatureName        string
	ATRTFSlot             int
	LoopBaseConfig        loop.LoopConfig
}

// CompileSleeve valida y compila un ResolvedSleeve en un CompiledSleeve listo para ensamblar contra velas.
// Acepta overrides en memoria opcionales (para barridos de parámetros en Sweeper) validándolos contra [min, max].
func CompileSleeve(sleeve config.ResolvedSleeve, memOverrides ...map[string]config.RawScalar) (*CompiledSleeve, error) {
	effParams := sleeve.EffectiveParams
	effSHA := sleeve.EffectiveParamsSHA256

	if len(memOverrides) > 0 && len(memOverrides[0]) > 0 {
		mergedOverrides := make(map[string]config.RawScalar, len(memOverrides[0]))
		for k, v := range effParams {
			mergedOverrides[k] = paramToRawScalar(v)
		}
		for k, ov := range memOverrides[0] {
			mergedOverrides[k] = ov
		}
		var err error
		effParams, err = config.ResolveTemplateParams(sleeve.Template, mergedOverrides)
		if err != nil {
			return nil, fmt.Errorf("override en memoria inválido: %w", err)
		}
		// Keep a canonical updated hash when in-memory overrides are supplied.
		effSHA = recomputeEffectiveHash(sleeve, effParams)
	}

	if err := evaluateConstraints(sleeve.Template.Constraints, effParams); err != nil {
		return nil, err
	}

	specs, activeTFs, featSlots, err := compileFeatures(sleeve.Template.Features, effParams)
	if err != nil {
		return nil, err
	}

	if sleeve.Template.EntryRule == nil {
		return nil, errors.New("entry_rule obligatorio en plantilla")
	}
	entryAST, err := compileRuleNode(*sleeve.Template.EntryRule, featSlots, effParams)
	if err != nil {
		return nil, fmt.Errorf("entry_rule: %w", err)
	}

	var exitAST *CompiledRuleNode
	if sleeve.Template.ExitRule != nil {
		compiledExit, err := compileRuleNode(*sleeve.Template.ExitRule, featSlots, effParams)
		if err != nil {
			return nil, fmt.Errorf("exit_rule: %w", err)
		}
		exitAST = &compiledExit
	}

	entrySide, err := parseDirection(sleeve.Template.Direction.Value)
	if err != nil {
		return nil, err
	}
	sizingMode, err := parseSizingMode(sleeve.SizingMode)
	if err != nil {
		return nil, err
	}

	trailCfg, tpStages, dcaLevels, atrFeatName, atrTFSlot, err := compileRiskConfig(sleeve, entrySide, effParams, specs, featSlots)
	if err != nil {
		return nil, fmt.Errorf("risk: %w", err)
	}

	baseCfg := loop.LoopConfig{
		Symbol:          sleeve.Symbol,
		InitialCapital:  sleeve.InitialCapital,
		Leverage:        sleeve.Leverage,
		SizingMode:      sizingMode,
		SizingRate:      sleeve.SizingRate,
		FixedOrderUSDT:  sleeve.FixedOrderUSDT,
		SampleInterval:  sleeve.SampleInterval,
		PessimisticMode: sleeve.PessimisticMode,
		Instrument: venue.InstrumentSpec{
			Venue:           sleeve.Instrument.Venue,
			TickSize:        sleeve.Instrument.TickSize,
			LotSize:         sleeve.Instrument.LotSize,
			MakerFeeRate:    sleeve.Instrument.MakerFeeRate,
			TakerFeeRate:    sleeve.Instrument.TakerFeeRate,
			SlippageBps:     sleeve.Instrument.SlippageBps,
			FeePayFactorBps: sleeve.Instrument.FeePayFactorBps,
		},
		ActiveTFs: activeTFs,
		EntrySide: entrySide,
		TrailCfg:  trailCfg,
		ATRTFSlot: atrTFSlot,
		TPStages:  tpStages,
		DCALevels: dcaLevels,
	}

	return &CompiledSleeve{
		SleeveID:              sleeve.SleeveID,
		Venue:                 sleeve.Venue,
		Symbol:                sleeve.Symbol,
		TemplateRef:           sleeve.TemplateRef,
		TemplateSHA256:        sleeve.TemplateSHA256,
		EffectiveParams:       effParams,
		EffectiveParamsSHA256: effSHA,
		ActiveTFs:             activeTFs,
		FeatureSpecs:          specs,
		EntryAST:              entryAST,
		ExitAST:               exitAST,
		ATRFeatureName:        atrFeatName,
		ATRTFSlot:             atrTFSlot,
		LoopBaseConfig:        baseCfg,
	}, nil
}

// CompileProfile valida y compila todos los sleeves de un ResolvedProfile respetando su SampleInterval y PessimisticMode.
func CompileProfile(profile *config.ResolvedProfile) ([]*CompiledSleeve, error) {
	if profile == nil {
		return nil, errors.New("perfil resuelto nil")
	}
	out := make([]*CompiledSleeve, 0, len(profile.Sleeves))
	for _, sl := range profile.Sleeves {
		cs, err := CompileSleeve(sl)
		if err != nil {
			return nil, fmt.Errorf("sleeve '%s': %w", sl.SleeveID, err)
		}
		cs.LoopBaseConfig.SampleInterval = profile.SampleInterval
		cs.LoopBaseConfig.PessimisticMode = profile.PessimisticMode
		out = append(out, cs)
	}
	return out, nil
}

func paramToRawScalar(p config.ResolvedParam) config.RawScalar {
	switch p.Type {
	case config.ParamTypeInt:
		return config.RawScalar{Present: true, Tag: "!!int", Value: p.Canonical}
	case config.ParamTypeBool:
		return config.RawScalar{Present: true, Tag: "!!bool", Value: p.Canonical}
	default:
		return config.RawScalar{Present: true, Tag: "!!str", Value: p.Canonical}
	}
}

func recomputeEffectiveHash(sleeve config.ResolvedSleeve, params map[string]config.ResolvedParam) string {
	sl := config.SleeveConfigYAML{
		Venue:          config.QuotedString{Value: sleeve.Venue.String()},
		Symbol:         config.QuotedString{Value: sleeve.Symbol.String()},
		InitialCapital: config.QuotedAmount{Value: sleeve.InitialCapital, Raw: sleeve.InitialCapital.String()},
		Leverage:       sleeve.Leverage,
		SizingMode:     config.QuotedString{Value: sleeve.SizingMode},
		SizingRate:     config.QuotedRate{Value: sleeve.SizingRate, Raw: sleeve.SizingRate.String()},
		FixedOrderUSDT: config.QuotedAmount{Value: sleeve.FixedOrderUSDT, Raw: sleeve.FixedOrderUSDT.String()},
	}
	feeSpec := config.VenueFeeSpecYAML{
		MakerFeeRate:    config.QuotedRate{Value: sleeve.Instrument.MakerFeeRate, Raw: sleeve.Instrument.MakerFeeRate.String()},
		TakerFeeRate:    config.QuotedRate{Value: sleeve.Instrument.TakerFeeRate, Raw: sleeve.Instrument.TakerFeeRate.String()},
		SlippageBps:     sleeve.Instrument.SlippageBps,
		FeePayFactorBps: sleeve.Instrument.FeePayFactorBps,
	}
	sampleTF := sleeve.SampleInterval
	if sampleTF == "" {
		sampleTF = domain.TF1m
	}
	h, err := config.ComputeEffectiveParamsSHA256(
		sleeve.Template.TemplateID.Value,
		sleeve.Template.Version,
		sleeve.Template.Direction.Value,
		params,
		sl,
		sleeve.FeeTier,
		feeSpec,
		sleeve.PessimisticMode,
		sampleTF,
	)
	if err != nil {
		return sleeve.EffectiveParamsSHA256
	}
	return h
}

type exactDecimal struct {
	intPart  int64
	fracPart int64 // Always in [0, domain.Scale-1].
}

func exactFromInt(v int64) exactDecimal {
	return exactDecimal{intPart: v, fracPart: 0}
}

func exactFromFixedRaw(raw int64) exactDecimal {
	q := raw / domain.Scale
	rem := raw % domain.Scale
	if rem < 0 {
		q--
		rem += domain.Scale
	}
	return exactDecimal{intPart: q, fracPart: rem}
}

func compareExact(a, b exactDecimal) int {
	if a.intPart < b.intPart {
		return -1
	}
	if a.intPart > b.intPart {
		return 1
	}
	if a.fracPart < b.fracPart {
		return -1
	}
	if a.fracPart > b.fracPart {
		return 1
	}
	return 0
}

func resolveConstraintOperand(raw string, params map[string]config.ResolvedParam) (exactDecimal, string, error) {
	if strings.HasPrefix(raw, "$") {
		pName := strings.TrimPrefix(raw, "$")
		p, ok := params[pName]
		if !ok {
			return exactDecimal{}, "", fmt.Errorf("parámetro '%s' no declarado", raw)
		}
		switch p.Type {
		case config.ParamTypeInt:
			return exactFromInt(p.IntVal), "num", nil
		case config.ParamTypeDecimal, config.ParamTypeRate:
			return exactFromFixedRaw(p.FixedRaw), "num", nil
		case config.ParamTypeTimeframe:
			return exactFromInt(p.TimeframeVal.DurationMs()), "tf", nil
		default:
			return exactDecimal{}, "", fmt.Errorf("parámetro '%s' de tipo '%s' no es comparable", raw, p.Type)
		}
	}
	fixedRaw, err := domain.ParseFixedDecimal(raw, true)
	if err != nil {
		return exactDecimal{}, "", fmt.Errorf("operando de restricción inválido '%s': %w", raw, err)
	}
	return exactFromFixedRaw(fixedRaw), "num", nil
}

func evaluateConstraints(constraints []config.ConstraintSpec, params map[string]config.ResolvedParam) error {
	for i, c := range constraints {
		lv, lKind, err := resolveConstraintOperand(c.Left.Value, params)
		if err != nil {
			return fmt.Errorf("constraints[%d].left: %w", i, err)
		}
		rv, rKind, err := resolveConstraintOperand(c.Right.Value, params)
		if err != nil {
			return fmt.Errorf("constraints[%d].right: %w", i, err)
		}
		if lKind != rKind {
			return fmt.Errorf("constraints[%d]: tipos incompatibles (%s vs %s)", i, lKind, rKind)
		}
		cmp := compareExact(lv, rv)
		var ok bool
		switch c.Op.Value {
		case ConstraintLT:
			ok = cmp < 0
		case ConstraintLTE:
			ok = cmp <= 0
		case ConstraintGT:
			ok = cmp > 0
		case ConstraintGTE:
			ok = cmp >= 0
		default:
			return fmt.Errorf("constraints[%d]: operador no soportado '%s'", i, c.Op.Value)
		}
		if !ok {
			return fmt.Errorf("restricción incumplida en constraints[%d]: %s %s %s", i, c.Left.Value, c.Op.Value, c.Right.Value)
		}
	}
	return nil
}

func compileFeatures(rawFeats []config.FeatureSpecYAML, params map[string]config.ResolvedParam) ([]indicators.FeatureSpec, []domain.Timeframe, map[string]int, error) {
	if len(rawFeats) == 0 {
		return nil, nil, nil, errors.New("plantilla sin features declaradas")
	}

	tfSet := make(map[domain.Timeframe]struct{})
	resolvedTFs := make([]domain.Timeframe, len(rawFeats))
	for i, f := range rawFeats {
		tf, err := resolveTimeframeValue(f.Timeframe.Value, params)
		if err != nil {
			return nil, nil, nil, fmt.Errorf("features[%d] (%s).timeframe: %w", i, f.ID.Value, err)
		}
		resolvedTFs[i] = tf
		tfSet[tf] = struct{}{}
	}

	activeTFs := make([]domain.Timeframe, 0, len(tfSet))
	for tf := range tfSet {
		activeTFs = append(activeTFs, tf)
	}
	sort.Slice(activeTFs, func(i, j int) bool {
		return activeTFs[i].DurationMs() < activeTFs[j].DurationMs()
	})
	tfToSlot := make(map[domain.Timeframe]int, len(activeTFs))
	for idx, tf := range activeTFs {
		tfToSlot[tf] = idx
	}

	specs := make([]indicators.FeatureSpec, 0, len(rawFeats))
	featSlots := make(map[string]int, len(rawFeats))

	for i, f := range rawFeats {
		kind := indicators.IndicatorKind(f.Kind.Value)
		if _, ok := supportedKinds[kind]; !ok {
			return nil, nil, nil, fmt.Errorf("features[%d] (%s): indicador '%s' no soportado en pkg/indicators", i, f.ID.Value, f.Kind.Value)
		}

		spec := indicators.FeatureSpec{
			Name:      f.ID.Value,
			Timeframe: resolvedTFs[i],
			Kind:      kind,
		}

		var err error
		if f.Period.Present {
			spec.Period, err = resolveIntScalarOrParam(f.Period, params, fmt.Sprintf("features[%d].period", i))
			if err != nil {
				return nil, nil, nil, err
			}
		}
		if f.StochKSlow.Present {
			spec.StochKSlow, err = resolveIntScalarOrParam(f.StochKSlow, params, fmt.Sprintf("features[%d].stoch_k_slow", i))
			if err != nil {
				return nil, nil, nil, err
			}
		}
		if f.StochDPeriod.Present {
			spec.StochDPeriod, err = resolveIntScalarOrParam(f.StochDPeriod, params, fmt.Sprintf("features[%d].stoch_d_period", i))
			if err != nil {
				return nil, nil, nil, err
			}
		}
		if f.FastPeriod.Present {
			spec.FastPeriod, err = resolveIntScalarOrParam(f.FastPeriod, params, fmt.Sprintf("features[%d].fast_period", i))
			if err != nil {
				return nil, nil, nil, err
			}
		}
		if f.SlowPeriod.Present {
			spec.SlowPeriod, err = resolveIntScalarOrParam(f.SlowPeriod, params, fmt.Sprintf("features[%d].slow_period", i))
			if err != nil {
				return nil, nil, nil, err
			}
		}
		if f.SigPeriod.Present {
			spec.SigPeriod, err = resolveIntScalarOrParam(f.SigPeriod, params, fmt.Sprintf("features[%d].sig_period", i))
			if err != nil {
				return nil, nil, nil, err
			}
		}
		if f.Mult.Present {
			rawMult, err := resolveFixedScalarOrParam(f.Mult, params, false, fmt.Sprintf("features[%d].mult", i))
			if err != nil {
				return nil, nil, nil, err
			}
			// FPU frontier (D2): convert validated 1e-8 domain value to float64 for indicator math.
			spec.Mult = domain.RateFromRaw(rawMult).ToFloat()
		}
		if f.Step.Present {
			rawStep, err := resolveFixedScalarOrParam(f.Step, params, false, fmt.Sprintf("features[%d].step", i))
			if err != nil {
				return nil, nil, nil, err
			}
			spec.Step = domain.RateFromRaw(rawStep).ToFloat()
		}
		if f.MaxStep.Present {
			rawMaxStep, err := resolveFixedScalarOrParam(f.MaxStep, params, false, fmt.Sprintf("features[%d].max_step", i))
			if err != nil {
				return nil, nil, nil, err
			}
			spec.MaxStep = domain.RateFromRaw(rawMaxStep).ToFloat()
		}

		if err := validateFeatureSpecParams(i, spec); err != nil {
			return nil, nil, nil, err
		}

		specs = append(specs, spec)
		featSlots[f.ID.Value] = tfToSlot[resolvedTFs[i]]
	}

	return specs, activeTFs, featSlots, nil
}

func validateFeatureSpecParams(idx int, spec indicators.FeatureSpec) error {
	switch spec.Kind {
	case indicators.KindClose, indicators.KindHigh, indicators.KindLow, indicators.KindVolume, indicators.KindOBV:
		return nil
	case indicators.KindVWAPSession:
		if spec.Period < 0 || spec.Period > 23 {
			return fmt.Errorf("features[%d] (%s): VWAP_SESSION exige period (hora reset UTC) en [0..23], recibido %d", idx, spec.Name, spec.Period)
		}
		return nil
	case indicators.KindMACDLine, indicators.KindMACDSignal, indicators.KindMACDHist:
		if spec.FastPeriod < 1 || spec.SlowPeriod < 2 || spec.SigPeriod < 1 {
			return fmt.Errorf("features[%d] (%s): MACD requiere fast_period>=1, slow_period>=2, sig_period>=1", idx, spec.Name)
		}
		if spec.FastPeriod >= spec.SlowPeriod {
			return fmt.Errorf("features[%d] (%s): MACD exige fast_period (%d) < slow_period (%d)", idx, spec.Name, spec.FastPeriod, spec.SlowPeriod)
		}
		return nil
	case indicators.KindPSAR:
		if spec.Step <= 0 || spec.MaxStep <= 0 || spec.Step >= spec.MaxStep {
			return fmt.Errorf("features[%d] (%s): PSAR exige 0 < step < max_step", idx, spec.Name)
		}
		return nil
	case indicators.KindBBUpper, indicators.KindBBMiddle, indicators.KindBBLower,
		indicators.KindSupertrend, indicators.KindSupertrendDir,
		indicators.KindKeltnerUpper, indicators.KindKeltnerMid, indicators.KindKeltnerLower:
		if spec.Period < 1 || spec.Mult <= 0 {
			return fmt.Errorf("features[%d] (%s): %s requiere period >= 1 y mult > 0", idx, spec.Name, spec.Kind)
		}
		return nil
	default:
		if spec.Period < 1 {
			return fmt.Errorf("features[%d] (%s): %s requiere period >= 1", idx, spec.Name, spec.Kind)
		}
		return nil
	}
}

func resolveTimeframeValue(raw string, params map[string]config.ResolvedParam) (domain.Timeframe, error) {
	if strings.HasPrefix(raw, "$") {
		pName := strings.TrimPrefix(raw, "$")
		p, ok := params[pName]
		if !ok {
			return "", fmt.Errorf("parámetro '%s' no declarado", raw)
		}
		if p.Type != config.ParamTypeTimeframe {
			return "", fmt.Errorf("parámetro '%s' debe ser de tipo timeframe, es '%s'", raw, p.Type)
		}
		return p.TimeframeVal, nil
	}
	return domain.ParseTimeframe(raw)
}

func resolveIntScalarOrParam(node config.RawScalar, params map[string]config.ResolvedParam, ctx string) (int, error) {
	if node.Tag == "!!str" && strings.HasPrefix(node.Value, "$") {
		pName := strings.TrimPrefix(node.Value, "$")
		p, ok := params[pName]
		if !ok {
			return 0, fmt.Errorf("%s: parámetro '%s' no declarado", ctx, node.Value)
		}
		if p.Type != config.ParamTypeInt {
			return 0, fmt.Errorf("%s: parámetro '%s' debe ser tipo int, es '%s'", ctx, node.Value, p.Type)
		}
		return int(p.IntVal), nil
	}
	if node.Tag != "!!int" {
		return 0, fmt.Errorf("%s: se esperaba entero o $param, recibido tag=%s", ctx, node.Tag)
	}
	v, err := strconv.ParseInt(node.Value, 10, 64)
	if err != nil {
		return 0, fmt.Errorf("%s: entero inválido '%s': %w", ctx, node.Value, err)
	}
	return int(v), nil
}

func resolveFixedScalarOrParam(node config.RawScalar, params map[string]config.ResolvedParam, allowNeg bool, ctx string) (int64, error) {
	if node.Tag != "!!str" {
		return 0, fmt.Errorf("violación contrato D2 en %s: se esperaba string entrecomillado (!!str), recibido tag=%s", ctx, node.Tag)
	}
	return resolveFixedStringOrParam(node.Value, params, allowNeg, ctx)
}

func resolveFixedStringOrParam(raw string, params map[string]config.ResolvedParam, allowNeg bool, ctx string) (int64, error) {
	if strings.HasPrefix(raw, "$") {
		pName := strings.TrimPrefix(raw, "$")
		p, ok := params[pName]
		if !ok {
			return 0, fmt.Errorf("%s: parámetro '%s' no declarado", ctx, raw)
		}
		switch p.Type {
		case config.ParamTypeDecimal, config.ParamTypeRate:
			if !allowNeg && p.FixedRaw < 0 {
				return 0, fmt.Errorf("%s: parámetro '%s' no puede ser negativo", ctx, raw)
			}
			return p.FixedRaw, nil
		default:
			return 0, fmt.Errorf("%s: parámetro '%s' de tipo '%s' no es decimal/rate", ctx, raw, p.Type)
		}
	}
	v, err := domain.ParseFixedDecimal(raw, allowNeg)
	if err != nil {
		return 0, fmt.Errorf("%s: %w", ctx, err)
	}
	return v, nil
}

func compileRuleNode(node config.RuleNode, featSlots map[string]int, params map[string]config.ResolvedParam) (CompiledRuleNode, error) {
	op := node.Op.Value
	switch op {
	case OpAnd, OpOr:
		if len(node.Children) == 0 || node.Child != nil || node.Left != nil || node.Right != nil {
			return CompiledRuleNode{}, fmt.Errorf("operador '%s' requiere children no vacío y sin child/left/right", op)
		}
		children := make([]CompiledRuleNode, len(node.Children))
		for i, ch := range node.Children {
			compiledCh, err := compileRuleNode(ch, featSlots, params)
			if err != nil {
				return CompiledRuleNode{}, fmt.Errorf("%s.children[%d]: %w", op, i, err)
			}
			children[i] = compiledCh
		}
		return CompiledRuleNode{Op: op, Children: children}, nil

	case OpNot:
		if node.Left != nil || node.Right != nil {
			return CompiledRuleNode{}, errors.New("operador 'not' no admite left/right")
		}
		var target config.RuleNode
		switch {
		case node.Child != nil && len(node.Children) == 0:
			target = *node.Child
		case node.Child == nil && len(node.Children) == 1:
			target = node.Children[0]
		default:
			return CompiledRuleNode{}, errors.New("operador 'not' requiere exactamente 1 hijo (child o children de longitud 1)")
		}
		compiledCh, err := compileRuleNode(target, featSlots, params)
		if err != nil {
			return CompiledRuleNode{}, fmt.Errorf("not: %w", err)
		}
		return CompiledRuleNode{Op: op, Child: &compiledCh}, nil

	case OpGT, OpLT, OpCrossAbove, OpCrossBelow:
		if node.Left == nil || node.Right == nil || node.Child != nil || len(node.Children) > 0 {
			return CompiledRuleNode{}, fmt.Errorf("operador '%s' requiere left y right sin children/child", op)
		}
		leftOp, err := compileOperand(node.Left.Value, featSlots, params)
		if err != nil {
			return CompiledRuleNode{}, fmt.Errorf("%s.left: %w", op, err)
		}
		rightOp, err := compileOperand(node.Right.Value, featSlots, params)
		if err != nil {
			return CompiledRuleNode{}, fmt.Errorf("%s.right: %w", op, err)
		}
		// Causality constraint: cross_above / cross_below between two series requires identical timeframe (TFSlot).
		if (op == OpCrossAbove || op == OpCrossBelow) && leftOp.IsSeries && rightOp.IsSeries && leftOp.TFSlot != rightOp.TFSlot {
			return CompiledRuleNode{}, fmt.Errorf(
				"operador '%s' entre series de distinto timeframe (%s slot=%d vs %s slot=%d) no permitido",
				op, leftOp.FeatureName, leftOp.TFSlot, rightOp.FeatureName, rightOp.TFSlot,
			)
		}
		return CompiledRuleNode{Op: op, Left: leftOp, Right: rightOp}, nil

	default:
		return CompiledRuleNode{}, fmt.Errorf("operador de regla no soportado '%s'", op)
	}
}

func compileOperand(raw string, featSlots map[string]int, params map[string]config.ResolvedParam) (CompiledOperand, error) {
	if strings.HasPrefix(raw, "$") {
		pName := strings.TrimPrefix(raw, "$")
		p, ok := params[pName]
		if !ok {
			return CompiledOperand{}, fmt.Errorf("parámetro '%s' no declarado", raw)
		}
		switch p.Type {
		case config.ParamTypeInt:
			return CompiledOperand{Constant: float64(p.IntVal)}, nil
		case config.ParamTypeDecimal, config.ParamTypeRate:
			// FPU frontier (D2): convert validated 1e-8 parameter to float64 for indicator threshold comparison.
			return CompiledOperand{Constant: domain.RateFromRaw(p.FixedRaw).ToFloat()}, nil
		default:
			return CompiledOperand{}, fmt.Errorf("parámetro '%s' de tipo '%s' no puede usarse como operando numérico", raw, p.Type)
		}
	}

	if slot, isFeat := featSlots[raw]; isFeat {
		return CompiledOperand{
			IsSeries:    true,
			FeatureName: raw,
			TFSlot:      slot,
		}, nil
	}

	fixedRaw, err := domain.ParseFixedDecimal(raw, true)
	if err != nil {
		return CompiledOperand{}, fmt.Errorf("operando '%s' no es feature declarada, $param ni literal decimal válido: %w", raw, err)
	}
	return CompiledOperand{Constant: domain.RateFromRaw(fixedRaw).ToFloat()}, nil
}

func compileRiskConfig(
	sleeve config.ResolvedSleeve,
	entrySide domain.Side,
	params map[string]config.ResolvedParam,
	specs []indicators.FeatureSpec,
	featSlots map[string]int,
) (exits.TrailAndRatchetConfig, []exits.TPStage, []exits.DCALevel, string, int, error) {
	risk := sleeve.Template.Risk
	leverage := sleeve.Leverage
	riskBasis, err := config.NormalizeRiskBasis(risk.RiskBasis)
	if err != nil {
		return exits.TrailAndRatchetConfig{}, nil, nil, "", -1, err
	}
	scaleBasis := func(raw int64, field string) (int64, error) {
		if riskBasis != config.RiskBasisPricePct || leverage <= 1 || raw == 0 {
			return raw, nil
		}
		if raw > math.MaxInt64/leverage {
			return 0, fmt.Errorf("%s: overflow al escalar PRICE_PCT por apalancamiento %dx", field, leverage)
		}
		return raw * leverage, nil
	}

	slRaw, err := resolveFixedStringOrParam(risk.FixedStopCapitalPct.Value, params, false, "fixed_stop_capital_pct")
	if err != nil {
		return exits.TrailAndRatchetConfig{}, nil, nil, "", -1, err
	}
	slRaw, err = scaleBasis(slRaw, "fixed_stop_capital_pct")
	if err != nil {
		return exits.TrailAndRatchetConfig{}, nil, nil, "", -1, err
	}
	slRate := domain.RateFromRaw(slRaw)
	if slRate <= 0 {
		return exits.TrailAndRatchetConfig{}, nil, nil, "", -1, errors.New("fixed_stop_capital_pct debe ser > 0 (Invariante 12)")
	}
	// Agreement D6: leverage > 1 caps SL at 30%; leverage == 1 allows up to < 100%.
	if leverage > 1 {
		if slRate > exits.MaxFixedStopCapitalRate {
			return exits.TrailAndRatchetConfig{}, nil, nil, "", -1, fmt.Errorf("fixed_stop_capital_pct (%s en margen, basis=%s) supera el tope de 30%% para apalancamiento %dx (Acuerdo D6)", slRate, riskBasis, leverage)
		}
	} else if slRate >= domain.Rate(domain.Scale) {
		return exits.TrailAndRatchetConfig{}, nil, nil, "", -1, fmt.Errorf("fixed_stop_capital_pct (%s) debe ser < 1.00 en 1x (Acuerdo D6)", slRate)
	}

	trailActRaw, err := resolveFixedStringOrParam(risk.TrailingActivationROI.Value, params, false, "trailing_activation_roi")
	if err != nil {
		return exits.TrailAndRatchetConfig{}, nil, nil, "", -1, err
	}
	trailActRaw, err = scaleBasis(trailActRaw, "trailing_activation_roi")
	if err != nil {
		return exits.TrailAndRatchetConfig{}, nil, nil, "", -1, err
	}
	trailDistRaw, err := resolveFixedStringOrParam(risk.TrailingDistanceROI.Value, params, false, "trailing_distance_roi")
	if err != nil {
		return exits.TrailAndRatchetConfig{}, nil, nil, "", -1, err
	}
	trailDistRaw, err = scaleBasis(trailDistRaw, "trailing_distance_roi")
	if err != nil {
		return exits.TrailAndRatchetConfig{}, nil, nil, "", -1, err
	}

	var stopATRRaw, chandATRRaw int64
	if risk.StopATRMult != nil && strings.TrimSpace(risk.StopATRMult.Value) != "" {
		stopATRRaw, err = resolveFixedStringOrParam(risk.StopATRMult.Value, params, false, "stop_atr_mult")
		if err != nil {
			return exits.TrailAndRatchetConfig{}, nil, nil, "", -1, err
		}
	}
	if risk.ChandelierATRMult != nil && strings.TrimSpace(risk.ChandelierATRMult.Value) != "" {
		chandATRRaw, err = resolveFixedStringOrParam(risk.ChandelierATRMult.Value, params, false, "chandelier_atr_mult")
		if err != nil {
			return exits.TrailAndRatchetConfig{}, nil, nil, "", -1, err
		}
	}
	atrFeatName := ""
	atrTFSlot := -1
	if stopATRRaw > 0 || chandATRRaw > 0 {
		if risk.ATRFeatureID == nil || strings.TrimSpace(risk.ATRFeatureID.Value) == "" {
			return exits.TrailAndRatchetConfig{}, nil, nil, "", -1, errors.New("atr_feature_id obligatorio cuando stop_atr_mult o chandelier_atr_mult > 0")
		}
		atrFeatName = strings.TrimSpace(risk.ATRFeatureID.Value)
		slot, ok := featSlots[atrFeatName]
		if !ok {
			return exits.TrailAndRatchetConfig{}, nil, nil, "", -1, fmt.Errorf("atr_feature_id '%s' no está declarado en features", atrFeatName)
		}
		isATR := false
		for _, sp := range specs {
			if sp.Name == atrFeatName && sp.Kind == indicators.KindATR {
				isATR = true
				break
			}
		}
		if !isATR {
			return exits.TrailAndRatchetConfig{}, nil, nil, "", -1, fmt.Errorf("atr_feature_id '%s' debe ser una feature de kind ATR", atrFeatName)
		}
		atrTFSlot = slot
	}

	ratchetSteps := make([]exits.RatchetStep, 0, len(risk.RatchetSteps))
	var prevTrigger domain.Rate
	for i, rs := range risk.RatchetSteps {
		trigRaw, err := resolveFixedStringOrParam(rs.TriggerCapitalROI.Value, params, false, fmt.Sprintf("ratchet_steps[%d].trigger_capital_roi", i))
		if err != nil {
			return exits.TrailAndRatchetConfig{}, nil, nil, "", -1, err
		}
		trigRaw, err = scaleBasis(trigRaw, fmt.Sprintf("ratchet_steps[%d].trigger_capital_roi", i))
		if err != nil {
			return exits.TrailAndRatchetConfig{}, nil, nil, "", -1, err
		}
		lockRaw, err := resolveFixedStringOrParam(rs.LockCapitalROI.Value, params, false, fmt.Sprintf("ratchet_steps[%d].lock_capital_roi", i))
		if err != nil {
			return exits.TrailAndRatchetConfig{}, nil, nil, "", -1, err
		}
		lockRaw, err = scaleBasis(lockRaw, fmt.Sprintf("ratchet_steps[%d].lock_capital_roi", i))
		if err != nil {
			return exits.TrailAndRatchetConfig{}, nil, nil, "", -1, err
		}
		trig := domain.RateFromRaw(trigRaw)
		lock := domain.RateFromRaw(lockRaw)
		if lock <= 0 || lock >= trig {
			return exits.TrailAndRatchetConfig{}, nil, nil, "", -1, fmt.Errorf("ratchet_steps[%d]: exige 0 < lock_capital_roi (%s) < trigger_capital_roi (%s)", i, lock, trig)
		}
		if i > 0 && trig <= prevTrigger {
			return exits.TrailAndRatchetConfig{}, nil, nil, "", -1, fmt.Errorf("ratchet_steps[%d]: trigger_capital_roi debe ser estrictamente creciente", i)
		}
		prevTrigger = trig
		ratchetSteps = append(ratchetSteps, exits.RatchetStep{
			TriggerCapitalROI: trig,
			LockCapitalROI:    lock,
		})
	}

	tpStages := make([]exits.TPStage, 0, len(risk.TPStages))
	var prevTarget domain.Rate
	for i, tp := range risk.TPStages {
		targetRaw, err := resolveFixedStringOrParam(tp.TargetCapitalROI.Value, params, false, fmt.Sprintf("tp_stages[%d].target_capital_roi", i))
		if err != nil {
			return exits.TrailAndRatchetConfig{}, nil, nil, "", -1, err
		}
		targetRaw, err = scaleBasis(targetRaw, fmt.Sprintf("tp_stages[%d].target_capital_roi", i))
		if err != nil {
			return exits.TrailAndRatchetConfig{}, nil, nil, "", -1, err
		}
		closeRaw, err := resolveFixedStringOrParam(tp.ClosePct.Value, params, false, fmt.Sprintf("tp_stages[%d].close_pct", i))
		if err != nil {
			return exits.TrailAndRatchetConfig{}, nil, nil, "", -1, err
		}
		target := domain.RateFromRaw(targetRaw)
		closePct := domain.RateFromRaw(closeRaw)
		if target <= 0 {
			return exits.TrailAndRatchetConfig{}, nil, nil, "", -1, fmt.Errorf("tp_stages[%d]: target_capital_roi debe ser > 0", i)
		}
		if i > 0 && target <= prevTarget {
			return exits.TrailAndRatchetConfig{}, nil, nil, "", -1, fmt.Errorf("tp_stages[%d]: target_capital_roi debe ser estrictamente creciente", i)
		}
		if closePct <= 0 || closePct > domain.Rate(domain.Scale) {
			return exits.TrailAndRatchetConfig{}, nil, nil, "", -1, fmt.Errorf("tp_stages[%d]: close_pct debe estar en (0, 1.0]", i)
		}
		reaction, err := parseStageReaction(tp.Reaction.Value)
		if err != nil {
			return exits.TrailAndRatchetConfig{}, nil, nil, "", -1, fmt.Errorf("tp_stages[%d]: %w", i, err)
		}
		prevTarget = target
		tpStages = append(tpStages, exits.TPStage{
			TargetCapitalROI: target,
			Reaction:         reaction,
			ClosePct:         closePct,
			MoveToBreakeven:  tp.MoveToBreakeven,
		})
	}

	dcaLevels := make([]exits.DCALevel, 0, len(risk.DCALevels))
	var prevDrop domain.Rate
	for i, dca := range risk.DCALevels {
		dropRaw, err := resolveFixedStringOrParam(dca.DropCapitalROI.Value, params, false, fmt.Sprintf("dca_levels[%d].drop_capital_roi", i))
		if err != nil {
			return exits.TrailAndRatchetConfig{}, nil, nil, "", -1, err
		}
		dropRaw, err = scaleBasis(dropRaw, fmt.Sprintf("dca_levels[%d].drop_capital_roi", i))
		if err != nil {
			return exits.TrailAndRatchetConfig{}, nil, nil, "", -1, err
		}
		weightRaw, err := resolveFixedStringOrParam(dca.WeightPct.Value, params, false, fmt.Sprintf("dca_levels[%d].weight_pct", i))
		if err != nil {
			return exits.TrailAndRatchetConfig{}, nil, nil, "", -1, err
		}
		drop := domain.RateFromRaw(dropRaw)
		weight := domain.RateFromRaw(weightRaw)
		if drop <= 0 || weight <= 0 {
			return exits.TrailAndRatchetConfig{}, nil, nil, "", -1, fmt.Errorf("dca_levels[%d]: drop_capital_roi y weight_pct deben ser > 0", i)
		}
		if i > 0 && drop <= prevDrop {
			return exits.TrailAndRatchetConfig{}, nil, nil, "", -1, fmt.Errorf("dca_levels[%d]: drop_capital_roi debe ser estrictamente creciente", i)
		}
		prevDrop = drop
		dcaLevels = append(dcaLevels, exits.DCALevel{
			DropCapitalROI: drop,
			WeightPct:      weight,
		})
	}
	if len(dcaLevels) > 0 {
		refPrice := domain.PriceFromRaw(10_000 * domain.Scale)
		budget := sleeve.InitialCapital
		if budget <= 0 {
			budget = domain.AmountFromRaw(1_000 * domain.Scale)
		}
		mmr := sleeve.Instrument.MaintMarginRate
		if mmr <= 0 && sleeve.Leverage > 1 {
			mmr = venue.DefaultMaintMarginRate
		}
		lotSize := sleeve.Instrument.LotSize
		if lotSize <= 0 {
			lotSize = domain.QtyFromRaw(1)
		}
		if !exits.ValidateDCALadder(entrySide, refPrice, sleeve.Leverage, budget, dcaLevels, mmr, lotSize) {
			return exits.TrailAndRatchetConfig{}, nil, nil, "", -1, errors.New("dca_levels: escalera DCA inválida o supera precio de liquidación (ValidateDCALadder)")
		}
	}

	return exits.TrailAndRatchetConfig{
		FixedStopCapitalPct:   slRate,
		TrailingActivationROI: domain.RateFromRaw(trailActRaw),
		TrailingDistanceROI:   domain.RateFromRaw(trailDistRaw),
		StopATRMult:           domain.RateFromRaw(stopATRRaw),
		ChandelierATRMult:     domain.RateFromRaw(chandATRRaw),
		RatchetSteps:          ratchetSteps,
	}, tpStages, dcaLevels, atrFeatName, atrTFSlot, nil
}

func parseStageReaction(raw string) (exits.StageReaction, error) {
	switch raw {
	case ReactionClose100Pct:
		return exits.ReactionClose100Pct, nil
	case ReactionClosePartialPct:
		return exits.ReactionClosePartialPct, nil
	case ReactionMoveSLToBreakeven:
		return exits.ReactionMoveSLToBreakeven, nil
	case ReactionCancelRemaining:
		return exits.ReactionCancelRemaining, nil
	default:
		return 0, fmt.Errorf("reaction inválida '%s'", raw)
	}
}

func parseDirection(raw string) (domain.Side, error) {
	switch raw {
	case config.DirectionLong:
		return domain.SideLong, nil
	case config.DirectionShort:
		return domain.SideShort, nil
	default:
		return 0, fmt.Errorf("direction inválida '%s'", raw)
	}
}

func parseSizingMode(raw string) (loop.SizingMode, error) {
	switch raw {
	case config.SizingModePctAvailable:
		return loop.SizingPctAvailable, nil
	case config.SizingModeFixedUSDT:
		return loop.SizingFixedUSDT, nil
	default:
		return 0, fmt.Errorf("sizing_mode inválido '%s'", raw)
	}
}
