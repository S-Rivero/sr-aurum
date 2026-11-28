package sweeper

import (
	"errors"
	"fmt"
	"math"
	"math/bits"
	"sort"
	"strconv"
	"strings"

	"sr-aurum/internal/config"
	"sr-aurum/internal/engine/exits"
	"sr-aurum/pkg/domain"
)

// FilterOp identifica el operador relacional soportado en filtros de parámetros del sweep.
type FilterOp string

// Operadores relacionales exactos (punto fijo 1e-8 / 128 bits, sin float64) soportados en filters:.
const (
	FilterLT       FilterOp = "lt"
	FilterLTE      FilterOp = "lte"
	FilterGT       FilterOp = "gt"
	FilterGTE      FilterOp = "gte"
	FilterEQ       FilterOp = "eq"
	FilterNEQ      FilterOp = "neq"
	FilterRatioGTE FilterOp = "ratio_gte"
	FilterRatioLTE FilterOp = "ratio_lte"
	FilterDiffGTE  FilterOp = "diff_gte"
)

// ExpandedAxis representa un eje de búsqueda validado, deduplicado y ordenado ascendentemente (Acuerdo M2).
type ExpandedAxis struct {
	Name        string
	ParamType   string
	Values      []config.RawScalar
	AffectsTech bool
}

// GridCell representa una celda puntual del producto cartesiano de ejes variables y fijos del sweep.
type GridCell struct {
	LinearIndex      int64
	Coords           []int
	Overrides        map[string]config.RawScalar
	LeverageOverride int64
}

// GridPlan concentra los ejes expandidos, los overrides fijos y el conjunto determinista de celdas válidas.
type GridPlan struct {
	VariableAxes      []ExpandedAxis
	FixedOverrides    map[string]config.RawScalar
	FixedLeverage     int64
	BruteCombinations int64
	FilteredOut       int64
	ValidCells        []GridCell
}

// ExpandAxes valida las claves de params: contra la plantilla y "leverage" (R7), aplica las reglas D2 de comillas,
// expande rangos sin drift binario y ordena ascendentemente/deduplica cada eje con AffectsTech afuera y riesgo adentro.
func ExpandAxes(sweep config.SweepConfigYAML, sleeve config.ResolvedSleeve) ([]ExpandedAxis, map[string]config.RawScalar, int64, error) {
	if len(sweep.Params) == 0 {
		return nil, nil, 0, errors.New("sweep sin parámetros en sección params:")
	}

	techParams := collectTechParams(sleeve.Template)

	names := make([]string, 0, len(sweep.Params))
	for name := range sweep.Params {
		names = append(names, name)
	}
	sort.Strings(names)

	variableAxes := make([]ExpandedAxis, 0, len(names))
	fixedOverrides := make(map[string]config.RawScalar, len(names))
	var fixedLeverage int64

	for _, name := range names {
		spec := sweep.Params[name]

		if name == config.ReservedParamLeverage {
			vals, err := expandIntSpec(name, spec, true, 1, false, 0)
			if err != nil {
				return nil, nil, 0, err
			}
			for _, raw := range vals {
				lev, _ := strconv.ParseInt(raw.Value, 10, 64)
				if sleeve.Venue == domain.VenueSpot {
					if lev != 1 {
						return nil, nil, 0, fmt.Errorf("param 'leverage': venue spot exige leverage=1, recibido %d (R7)", lev)
					}
				} else {
					if lev < 1 || lev > sleeve.Instrument.MaxLeverage {
						return nil, nil, 0, fmt.Errorf("param 'leverage': valor %d fuera de rango permitido [1, %d] para %s/%s (R7)",
							lev, sleeve.Instrument.MaxLeverage, sleeve.Venue, sleeve.Symbol)
					}
				}
			}
			if len(vals) == 1 {
				fixedLeverage, _ = strconv.ParseInt(vals[0].Value, 10, 64)
			} else {
				variableAxes = append(variableAxes, ExpandedAxis{
					Name:        config.ReservedParamLeverage,
					ParamType:   config.ParamTypeInt,
					Values:      vals,
					AffectsTech: false,
				})
			}
			continue
		}

		tplSpec, exists := sleeve.Template.Params[name]
		if !exists {
			return nil, nil, 0, fmt.Errorf("param '%s' en sweep no existe en plantilla '%s@v%d' (R7)",
				name, sleeve.Template.TemplateID.Value, sleeve.Template.Version)
		}

		vals, err := expandParamByType(name, tplSpec, spec)
		if err != nil {
			return nil, nil, 0, err
		}

		if len(vals) == 1 {
			fixedOverrides[name] = vals[0]
		} else {
			variableAxes = append(variableAxes, ExpandedAxis{
				Name:        name,
				ParamType:   tplSpec.Type.Value,
				Values:      vals,
				AffectsTech: techParams[name],
			})
		}
	}

	// Orden determinista: ejes que afectan indicadores/reglas afuera (varían más lento),
	// riesgo/leverage adentro (reutilizan 100% de FeatureCache), desempate alfabético por Name.
	sort.Slice(variableAxes, func(i, j int) bool {
		if variableAxes[i].AffectsTech != variableAxes[j].AffectsTech {
			return variableAxes[i].AffectsTech
		}
		return variableAxes[i].Name < variableAxes[j].Name
	})

	return variableAxes, fixedOverrides, fixedLeverage, nil
}

// EvaluateFilters evalúa constraints de plantilla y filtros explícitos del sweep en punto fijo 1e-8 (sin float64).
// Retorna true si la combinación satisface todas las restricciones.
func EvaluateFilters(overrides map[string]config.RawScalar, tpl config.StrategyTemplate, filters []config.SweepFilterYAML) (bool, error) {
	resolved, err := config.ResolveTemplateParams(tpl, overrides)
	if err != nil {
		return false, err
	}

	for i, c := range tpl.Constraints {
		ok, err := evalRelational(c.Left.Value, FilterOp(c.Op.Value), c.Right.Value, config.RawScalar{}, config.RawScalar{}, resolved)
		if err != nil {
			return false, fmt.Errorf("constraint[%d] de plantilla: %w", i, err)
		}
		if !ok {
			return false, nil
		}
	}

	for i, f := range filters {
		ok, err := evalRelational(f.Left.Value, FilterOp(f.Op.Value), f.Right.Value, f.Factor, f.MinDiff, resolved)
		if err != nil {
			return false, fmt.Errorf("filters[%d]: %w", i, err)
		}
		if !ok {
			return false, nil
		}
	}

	return true, nil
}

// BuildGrid construye el producto cartesiano de ejes variables, aplica constraints/filters y tope SL Acuerdo D6,
// y respeta max_combinations y on_constraint_violation ("error" | "skip").
func BuildGrid(sweep config.SweepConfigYAML, sleeve config.ResolvedSleeve) (GridPlan, error) {
	variableAxes, fixedOverrides, fixedLeverage, err := ExpandAxes(sweep, sleeve)
	if err != nil {
		return GridPlan{}, err
	}

	maxComb := sweep.MaxCombinations
	if maxComb <= 0 {
		maxComb = config.DefaultMaxCombinations
	}
	violMode := sweep.OnConstraintViolation.Value
	if violMode == "" {
		violMode = config.ViolationModeSkip
	}

	brute := int64(1)
	for _, ax := range variableAxes {
		n := int64(len(ax.Values))
		if n > 0 && brute > math.MaxInt64/n {
			return GridPlan{}, fmt.Errorf("desborde combinatorio en grilla al multiplicar eje '%s' (%d valores)", ax.Name, n)
		}
		brute *= n
	}

	// Base overrides desde los parámetros efectivos del sleeve + fijos declarados en el sweep.
	baseOverrides := make(map[string]config.RawScalar, len(sleeve.EffectiveParams)+len(fixedOverrides))
	for k, p := range sleeve.EffectiveParams {
		baseOverrides[k] = resolvedParamToRawScalar(p)
	}
	for k, v := range fixedOverrides {
		baseOverrides[k] = v
	}

	_, hasLeverageParam := sweep.Params[config.ReservedParamLeverage]

	initCap := brute
	if initCap > maxComb {
		initCap = maxComb
	}
	validCells := make([]GridCell, 0, initCap)
	var filteredOut int64

	coords := make([]int, len(variableAxes))
	for idx := int64(0); idx < brute; idx++ {
		cellOverrides := make(map[string]config.RawScalar, len(baseOverrides)+len(variableAxes))
		for k, v := range baseOverrides {
			cellOverrides[k] = v
		}

		cellLeverage := sleeve.Leverage
		if fixedLeverage > 0 {
			cellLeverage = fixedLeverage
		}

		for d, ax := range variableAxes {
			val := ax.Values[coords[d]]
			if ax.Name == config.ReservedParamLeverage {
				cellLeverage, _ = strconv.ParseInt(val.Value, 10, 64)
			} else {
				cellOverrides[ax.Name] = val
			}
		}

		// Validar tope SL Acuerdo D6 (Invariante 12): leverage > 1 exige fixed_stop_capital_pct <= 0.30.
		if err := validateCellD6StopCap(sleeve.Template, cellOverrides, cellLeverage); err != nil {
			if violMode == config.ViolationModeError {
				return GridPlan{}, err
			}
			filteredOut++
			advanceCoords(coords, variableAxes)
			continue
		}

		ok, err := EvaluateFilters(cellOverrides, sleeve.Template, sweep.Filters)
		if err != nil {
			return GridPlan{}, err
		}
		if !ok {
			if violMode == config.ViolationModeError {
				return GridPlan{}, fmt.Errorf("combinación #%d violó constraints/filters con on_constraint_violation='error'", idx)
			}
			filteredOut++
			advanceCoords(coords, variableAxes)
			continue
		}

		if int64(len(validCells)) >= maxComb {
			return GridPlan{}, fmt.Errorf("combinaciones válidas superan max_combinations (%d)", maxComb)
		}

		coordsCopy := make([]int, len(coords))
		copy(coordsCopy, coords)

		var levOverride int64
		if hasLeverageParam {
			levOverride = cellLeverage
		}

		validCells = append(validCells, GridCell{
			LinearIndex:      int64(len(validCells)),
			Coords:           coordsCopy,
			Overrides:        cellOverrides,
			LeverageOverride: levOverride,
		})

		advanceCoords(coords, variableAxes)
	}

	if len(validCells) == 0 {
		return GridPlan{}, fmt.Errorf("la grilla produjo 0 combinaciones válidas (brutas=%d, filtradas=%d)", brute, filteredOut)
	}

	return GridPlan{
		VariableAxes:      variableAxes,
		FixedOverrides:    fixedOverrides,
		FixedLeverage:     fixedLeverage,
		BruteCombinations: brute,
		FilteredOut:       filteredOut,
		ValidCells:        validCells,
	}, nil
}

func advanceCoords(coords []int, axes []ExpandedAxis) {
	for d := len(axes) - 1; d >= 0; d-- {
		coords[d]++
		if coords[d] < len(axes[d].Values) {
			return
		}
		coords[d] = 0
	}
}

func collectTechParams(tpl config.StrategyTemplate) map[string]bool {
	tech := make(map[string]bool)
	markRef := func(s string) {
		if strings.HasPrefix(s, "$") && len(s) > 1 {
			tech[s[1:]] = true
		}
	}
	markRaw := func(r config.RawScalar) {
		if r.Present {
			markRef(r.Value)
		}
	}

	for _, f := range tpl.Features {
		markRef(f.Timeframe.Value)
		markRaw(f.Period)
		markRaw(f.StochKSlow)
		markRaw(f.StochDPeriod)
		markRaw(f.FastPeriod)
		markRaw(f.SlowPeriod)
		markRaw(f.SigPeriod)
		markRaw(f.Mult)
		markRaw(f.Step)
		markRaw(f.MaxStep)
	}

	var walkRule func(n *config.RuleNode)
	walkRule = func(n *config.RuleNode) {
		if n == nil {
			return
		}
		if n.Left != nil {
			markRef(n.Left.Value)
		}
		if n.Right != nil {
			markRef(n.Right.Value)
		}
		if n.Child != nil {
			walkRule(n.Child)
		}
		for i := range n.Children {
			walkRule(&n.Children[i])
		}
	}
	walkRule(tpl.EntryRule)
	walkRule(tpl.ExitRule)

	return tech
}

func expandParamByType(name string, tplSpec config.ParamSpec, spec config.SweepParamSpecYAML) ([]config.RawScalar, error) {
	switch tplSpec.Type.Value {
	case config.ParamTypeInt:
		var hasMin, hasMax bool
		var minV, maxV int64
		var err error
		if tplSpec.Min.Present {
			minV, err = parseStrictIntScalar(tplSpec.Min, name+".min")
			if err != nil {
				return nil, err
			}
			hasMin = true
		}
		if tplSpec.Max.Present {
			maxV, err = parseStrictIntScalar(tplSpec.Max, name+".max")
			if err != nil {
				return nil, err
			}
			hasMax = true
		}
		return expandIntSpec(name, spec, hasMin, minV, hasMax, maxV)

	case config.ParamTypeDecimal, config.ParamTypeRate:
		allowNeg := tplSpec.Type.Value == config.ParamTypeRate
		var hasMin, hasMax bool
		var minV, maxV int64
		var err error
		if tplSpec.Min.Present {
			minV, err = parseStrictFixedScalar(tplSpec.Min, allowNeg, name+".min")
			if err != nil {
				return nil, err
			}
			hasMin = true
		}
		if tplSpec.Max.Present {
			maxV, err = parseStrictFixedScalar(tplSpec.Max, allowNeg, name+".max")
			if err != nil {
				return nil, err
			}
			hasMax = true
		}
		return expandFixedSpec(name, spec, allowNeg, hasMin, minV, hasMax, maxV)

	case config.ParamTypeTimeframe:
		return expandTimeframeSpec(name, spec)

	case config.ParamTypeBool:
		return expandBoolSpec(name, spec)

	default:
		return nil, fmt.Errorf("param '%s': tipo de plantilla no soportado '%s'", name, tplSpec.Type.Value)
	}
}

func expandIntSpec(name string, spec config.SweepParamSpecYAML, hasMin bool, minBound int64, hasMax bool, maxBound int64) ([]config.RawScalar, error) {
	var rawInts []int64

	switch spec.Kind {
	case config.SweepParamFixed:
		v, err := parseStrictIntScalar(spec.Fixed, name)
		if err != nil {
			return nil, err
		}
		rawInts = []int64{v}

	case config.SweepParamList:
		if len(spec.List) == 0 {
			return nil, fmt.Errorf("param '%s': lista vacía", name)
		}
		rawInts = make([]int64, 0, len(spec.List))
		for i, item := range spec.List {
			v, err := parseStrictIntScalar(item, fmt.Sprintf("%s[%d]", name, i))
			if err != nil {
				return nil, err
			}
			rawInts = append(rawInts, v)
		}

	case config.SweepParamRange:
		lo, err := parseStrictIntScalar(spec.Range.Min, name+".min")
		if err != nil {
			return nil, err
		}
		hi, err := parseStrictIntScalar(spec.Range.Max, name+".max")
		if err != nil {
			return nil, err
		}
		step, err := parseStrictIntScalar(spec.Range.Step, name+".step")
		if err != nil {
			return nil, err
		}
		if step <= 0 {
			return nil, fmt.Errorf("param '%s': step debe ser > 0, recibido %d", name, step)
		}
		if lo > hi {
			return nil, fmt.Errorf("param '%s': min (%d) > max (%d)", name, lo, hi)
		}
		count := (hi-lo)/step + 1
		rawInts = make([]int64, 0, count)
		for cur := lo; cur <= hi; {
			rawInts = append(rawInts, cur)
			if cur > math.MaxInt64-step {
				break
			}
			cur += step
		}

	default:
		return nil, fmt.Errorf("param '%s': especificación de sweep no inicializada", name)
	}

	sort.Slice(rawInts, func(i, j int) bool { return rawInts[i] < rawInts[j] })
	out := make([]config.RawScalar, 0, len(rawInts))
	for i, v := range rawInts {
		if i > 0 && v == rawInts[i-1] {
			continue
		}
		if hasMin && v < minBound {
			return nil, fmt.Errorf("param '%s': valor %d menor al mínimo permitido %d", name, v, minBound)
		}
		if hasMax && v > maxBound {
			return nil, fmt.Errorf("param '%s': valor %d mayor al máximo permitido %d", name, v, maxBound)
		}
		out = append(out, config.RawScalar{
			Present: true,
			Tag:     "!!int",
			Value:   strconv.FormatInt(v, 10),
		})
	}
	return out, nil
}

func expandFixedSpec(name string, spec config.SweepParamSpecYAML, allowNeg bool, hasMin bool, minBound int64, hasMax bool, maxBound int64) ([]config.RawScalar, error) {
	type fixedItem struct {
		raw  int64
		text string
	}
	var items []fixedItem

	switch spec.Kind {
	case config.SweepParamFixed:
		v, err := parseStrictFixedScalar(spec.Fixed, allowNeg, name)
		if err != nil {
			return nil, err
		}
		items = []fixedItem{{raw: v, text: formatFixed1e8(v)}}

	case config.SweepParamList:
		if len(spec.List) == 0 {
			return nil, fmt.Errorf("param '%s': lista vacía", name)
		}
		items = make([]fixedItem, 0, len(spec.List))
		for i, item := range spec.List {
			v, err := parseStrictFixedScalar(item, allowNeg, fmt.Sprintf("%s[%d]", name, i))
			if err != nil {
				return nil, err
			}
			items = append(items, fixedItem{raw: v, text: formatFixed1e8(v)})
		}

	case config.SweepParamRange:
		lo, err := parseStrictFixedScalar(spec.Range.Min, allowNeg, name+".min")
		if err != nil {
			return nil, err
		}
		hi, err := parseStrictFixedScalar(spec.Range.Max, allowNeg, name+".max")
		if err != nil {
			return nil, err
		}
		step, err := parseStrictFixedScalar(spec.Range.Step, false, name+".step")
		if err != nil {
			return nil, err
		}
		if step <= 0 {
			return nil, fmt.Errorf("param '%s': step debe ser > 0, recibido %s", name, spec.Range.Step.Value)
		}
		if lo > hi {
			return nil, fmt.Errorf("param '%s': min (%s) > max (%s)", name, spec.Range.Min.Value, spec.Range.Max.Value)
		}
		count := (hi-lo)/step + 1
		items = make([]fixedItem, 0, count)
		for cur := lo; cur <= hi; {
			items = append(items, fixedItem{raw: cur, text: formatFixed1e8(cur)})
			if cur > math.MaxInt64-step {
				break
			}
			cur += step
		}

	default:
		return nil, fmt.Errorf("param '%s': especificación de sweep no inicializada", name)
	}

	sort.Slice(items, func(i, j int) bool { return items[i].raw < items[j].raw })
	out := make([]config.RawScalar, 0, len(items))
	for i, it := range items {
		if i > 0 && it.raw == items[i-1].raw {
			continue
		}
		if hasMin && it.raw < minBound {
			return nil, fmt.Errorf("param '%s': valor %s menor al mínimo permitido %s", name, it.text, formatFixed1e8(minBound))
		}
		if hasMax && it.raw > maxBound {
			return nil, fmt.Errorf("param '%s': valor %s mayor al máximo permitido %s", name, it.text, formatFixed1e8(maxBound))
		}
		out = append(out, config.RawScalar{
			Present: true,
			Tag:     "!!str",
			Value:   it.text,
		})
	}
	return out, nil
}

func expandTimeframeSpec(name string, spec config.SweepParamSpecYAML) ([]config.RawScalar, error) {
	var tfs []domain.Timeframe

	switch spec.Kind {
	case config.SweepParamFixed:
		tf, err := parseStrictTimeframeScalar(spec.Fixed, name)
		if err != nil {
			return nil, err
		}
		tfs = []domain.Timeframe{tf}

	case config.SweepParamList:
		if len(spec.List) == 0 {
			return nil, fmt.Errorf("param '%s': lista de timeframes vacía", name)
		}
		tfs = make([]domain.Timeframe, 0, len(spec.List))
		for i, item := range spec.List {
			tf, err := parseStrictTimeframeScalar(item, fmt.Sprintf("%s[%d]", name, i))
			if err != nil {
				return nil, err
			}
			tfs = append(tfs, tf)
		}

	case config.SweepParamRange:
		return nil, fmt.Errorf("param '%s': tipo timeframe no admite rango {min, max, step}; usar valor fijo o lista", name)

	default:
		return nil, fmt.Errorf("param '%s': especificación de sweep no inicializada", name)
	}

	sort.Slice(tfs, func(i, j int) bool { return tfs[i].DurationMs() < tfs[j].DurationMs() })
	out := make([]config.RawScalar, 0, len(tfs))
	for i, tf := range tfs {
		if i > 0 && tf == tfs[i-1] {
			continue
		}
		out = append(out, config.RawScalar{
			Present: true,
			Tag:     "!!str",
			Value:   string(tf),
		})
	}
	return out, nil
}

func expandBoolSpec(name string, spec config.SweepParamSpecYAML) ([]config.RawScalar, error) {
	var vals []bool

	switch spec.Kind {
	case config.SweepParamFixed:
		b, err := parseStrictBoolScalar(spec.Fixed, name)
		if err != nil {
			return nil, err
		}
		vals = []bool{b}

	case config.SweepParamList:
		if len(spec.List) == 0 {
			return nil, fmt.Errorf("param '%s': lista booleana vacía", name)
		}
		vals = make([]bool, 0, len(spec.List))
		for i, item := range spec.List {
			b, err := parseStrictBoolScalar(item, fmt.Sprintf("%s[%d]", name, i))
			if err != nil {
				return nil, err
			}
			vals = append(vals, b)
		}

	case config.SweepParamRange:
		return nil, fmt.Errorf("param '%s': tipo bool no admite rango {min, max, step}", name)

	default:
		return nil, fmt.Errorf("param '%s': especificación de sweep no inicializada", name)
	}

	sort.Slice(vals, func(i, j int) bool { return !vals[i] && vals[j] })
	out := make([]config.RawScalar, 0, len(vals))
	for i, b := range vals {
		if i > 0 && b == vals[i-1] {
			continue
		}
		out = append(out, config.RawScalar{
			Present: true,
			Tag:     "!!bool",
			Value:   strconv.FormatBool(b),
		})
	}
	return out, nil
}

func parseStrictIntScalar(raw config.RawScalar, ctx string) (int64, error) {
	if !raw.Present || raw.Tag != "!!int" {
		return 0, fmt.Errorf("violación contrato D2 en %s: se esperaba entero sin comillas (!!int), recibido tag=%s valor=%q", ctx, raw.Tag, raw.Value)
	}
	v, err := strconv.ParseInt(raw.Value, 10, 64)
	if err != nil {
		return 0, fmt.Errorf("%s: entero inválido %q: %w", ctx, raw.Value, err)
	}
	return v, nil
}

func parseStrictFixedScalar(raw config.RawScalar, allowNeg bool, ctx string) (int64, error) {
	if !raw.Present || raw.Tag != "!!str" {
		return 0, fmt.Errorf("violación contrato D2 en %s: decimal/rate debe estar entrecomillado (!!str), recibido tag=%s valor=%q", ctx, raw.Tag, raw.Value)
	}
	v, err := domain.ParseFixedDecimal(raw.Value, allowNeg)
	if err != nil {
		return 0, fmt.Errorf("%s: %w", ctx, err)
	}
	return v, nil
}

func parseStrictTimeframeScalar(raw config.RawScalar, ctx string) (domain.Timeframe, error) {
	if !raw.Present || raw.Tag != "!!str" {
		return "", fmt.Errorf("violación contrato D2 en %s: timeframe debe estar entrecomillado (!!str), recibido tag=%s valor=%q", ctx, raw.Tag, raw.Value)
	}
	tf, err := domain.ParseTimeframe(raw.Value)
	if err != nil {
		return "", fmt.Errorf("%s: %w", ctx, err)
	}
	return tf, nil
}

func parseStrictBoolScalar(raw config.RawScalar, ctx string) (bool, error) {
	if !raw.Present || raw.Tag != "!!bool" {
		return false, fmt.Errorf("violación contrato D2 en %s: bool debe ser booleano sin comillas (!!bool), recibido tag=%s valor=%q", ctx, raw.Tag, raw.Value)
	}
	b, err := strconv.ParseBool(raw.Value)
	if err != nil {
		return false, fmt.Errorf("%s: bool inválido %q: %w", ctx, raw.Value, err)
	}
	return b, nil
}

func formatFixed1e8(raw int64) string {
	neg := raw < 0
	abs := raw
	if neg {
		abs = -abs
	}
	intPart := abs / domain.Scale
	fracPart := abs % domain.Scale
	if fracPart == 0 {
		if neg && intPart > 0 {
			return fmt.Sprintf("-%d", intPart)
		}
		return strconv.FormatInt(intPart, 10)
	}
	fracStr := fmt.Sprintf("%08d", fracPart)
	fracStr = strings.TrimRight(fracStr, "0")
	if neg {
		return fmt.Sprintf("-%d.%s", intPart, fracStr)
	}
	return fmt.Sprintf("%d.%s", intPart, fracStr)
}

func resolvedParamToRawScalar(p config.ResolvedParam) config.RawScalar {
	switch p.Type {
	case config.ParamTypeInt:
		return config.RawScalar{Present: true, Tag: "!!int", Value: strconv.FormatInt(p.IntVal, 10)}
	case config.ParamTypeDecimal, config.ParamTypeRate:
		return config.RawScalar{Present: true, Tag: "!!str", Value: formatFixed1e8(p.FixedRaw)}
	case config.ParamTypeTimeframe:
		return config.RawScalar{Present: true, Tag: "!!str", Value: string(p.TimeframeVal)}
	case config.ParamTypeBool:
		return config.RawScalar{Present: true, Tag: "!!bool", Value: strconv.FormatBool(p.BoolVal)}
	default:
		return config.RawScalar{Present: true, Tag: "!!str", Value: p.Canonical}
	}
}

func validateCellD6StopCap(tpl config.StrategyTemplate, overrides map[string]config.RawScalar, leverage int64) error {
	riskBasis, err := config.NormalizeRiskBasis(tpl.Risk.RiskBasis)
	if err != nil {
		return err
	}
	resolved, err := config.ResolveTemplateParams(tpl, overrides)
	if err != nil {
		return err
	}
	slStr := tpl.Risk.FixedStopCapitalPct.Value
	var slRaw int64
	if strings.HasPrefix(slStr, "$") {
		pName := slStr[1:]
		p, ok := resolved[pName]
		if !ok {
			return fmt.Errorf("fixed_stop_capital_pct referencia parámetro inexistente '%s'", pName)
		}
		slRaw = p.FixedRaw
	} else if slStr != "" {
		r, err := domain.ParseRate(slStr)
		if err != nil {
			return fmt.Errorf("fixed_stop_capital_pct inválido '%s': %w", slStr, err)
		}
		slRaw = r.Raw()
	}
	if riskBasis == config.RiskBasisPricePct && leverage > 1 {
		slRaw *= leverage
	}

	slRate := domain.RateFromRaw(slRaw)
	if leverage > 1 {
		if slRate > exits.MaxFixedStopCapitalRate {
			return fmt.Errorf("violación Acuerdo D6 (Invariante 12): fixed_stop_capital_pct (%s en margen, basis=%s) supera tope 30%% para leverage=%dx", slRate, riskBasis, leverage)
		}
	} else if slRate >= domain.Rate(domain.Scale) {
		return fmt.Errorf("violación Acuerdo D6 (Invariante 12): fixed_stop_capital_pct (%s) debe ser < 1.00 en 1x", slRate)
	}
	return nil
}

type operandVal struct {
	kind   string // "int", "fixed", "timeframe"
	intVal int64
	raw1e8 int64
	tfMs   int64
}

func resolveFilterOperand(expr string, params map[string]config.ResolvedParam) (operandVal, error) {
	if strings.HasPrefix(expr, "$") {
		name := expr[1:]
		p, ok := params[name]
		if !ok {
			return operandVal{}, fmt.Errorf("operando '%s' referencia parámetro inexistente", expr)
		}
		switch p.Type {
		case config.ParamTypeInt:
			return operandVal{kind: "int", intVal: p.IntVal, raw1e8: p.IntVal * domain.Scale}, nil
		case config.ParamTypeDecimal, config.ParamTypeRate:
			return operandVal{kind: "fixed", raw1e8: p.FixedRaw}, nil
		case config.ParamTypeTimeframe:
			return operandVal{kind: "timeframe", tfMs: p.TimeframeVal.DurationMs()}, nil
		default:
			return operandVal{}, fmt.Errorf("operando '%s' tiene tipo '%s' no comparable numéricamente", expr, p.Type)
		}
	}

	if iv, err := strconv.ParseInt(expr, 10, 64); err == nil {
		return operandVal{kind: "int", intVal: iv, raw1e8: iv * domain.Scale}, nil
	}
	if fv, err := domain.ParseFixedDecimal(expr, true); err == nil {
		return operandVal{kind: "fixed", raw1e8: fv}, nil
	}
	if tf, err := domain.ParseTimeframe(expr); err == nil {
		return operandVal{kind: "timeframe", tfMs: tf.DurationMs()}, nil
	}
	return operandVal{}, fmt.Errorf("operando literal inválido '%s'", expr)
}

func evalRelational(leftExpr string, op FilterOp, rightExpr string, factorNode, minDiffNode config.RawScalar, params map[string]config.ResolvedParam) (bool, error) {
	lv, err := resolveFilterOperand(leftExpr, params)
	if err != nil {
		return false, err
	}
	rv, err := resolveFilterOperand(rightExpr, params)
	if err != nil {
		return false, err
	}

	if lv.kind == "timeframe" || rv.kind == "timeframe" {
		if lv.kind != "timeframe" || rv.kind != "timeframe" {
			return false, fmt.Errorf("no se puede comparar timeframe con operando numérico (%s vs %s)", leftExpr, rightExpr)
		}
		return cmpBasicOp(lv.tfMs, rv.tfMs, op)
	}

	switch op {
	case FilterLT, FilterLTE, FilterGT, FilterGTE, FilterEQ, FilterNEQ:
		if lv.kind == "int" && rv.kind == "int" {
			return cmpBasicOp(lv.intVal, rv.intVal, op)
		}
		return cmpBasicOp(lv.raw1e8, rv.raw1e8, op)

	case FilterRatioGTE, FilterRatioLTE:
		factorRaw, err := parseStrictFixedScalar(factorNode, true, "filter.factor")
		if err != nil {
			return false, err
		}
		// Comparación exacta en 128 bits: left1e8 * Scale <=> right1e8 * factorRaw (cero float64, cero truncamiento).
		cmp := cmpMul128(lv.raw1e8, domain.Scale, rv.raw1e8, factorRaw)
		if op == FilterRatioGTE {
			return cmp >= 0, nil
		}
		return cmp <= 0, nil

	case FilterDiffGTE:
		if !minDiffNode.Present {
			return false, errors.New("operador diff_gte requiere min_diff")
		}
		if lv.kind == "int" && rv.kind == "int" {
			minDiff, err := parseStrictIntScalar(minDiffNode, "filter.min_diff")
			if err != nil {
				return false, err
			}
			return lv.intVal-rv.intVal >= minDiff, nil
		}
		minDiff1e8, err := parseStrictFixedScalar(minDiffNode, true, "filter.min_diff")
		if err != nil {
			return false, err
		}
		return lv.raw1e8-rv.raw1e8 >= minDiff1e8, nil

	default:
		return false, fmt.Errorf("operador relacional no soportado '%s'", op)
	}
}

func cmpBasicOp(a, b int64, op FilterOp) (bool, error) {
	switch op {
	case FilterLT:
		return a < b, nil
	case FilterLTE:
		return a <= b, nil
	case FilterGT:
		return a > b, nil
	case FilterGTE:
		return a >= b, nil
	case FilterEQ:
		return a == b, nil
	case FilterNEQ:
		return a != b, nil
	default:
		return false, fmt.Errorf("operador '%s' no válido para comparación directa", op)
	}
}

// cmpMul128 compares exact signed 128-bit products (a*b) vs (c*d) returning -1, 0 or +1.
func cmpMul128(a, b, c, d int64) int {
	negL, hiL, loL := mul128Signed(a, b)
	negR, hiR, loR := mul128Signed(c, d)

	if hiL == 0 && loL == 0 {
		negL = false
	}
	if hiR == 0 && loR == 0 {
		negR = false
	}
	if negL != negR {
		if negL {
			return -1
		}
		return 1
	}

	var magCmp int
	if hiL < hiR {
		magCmp = -1
	} else if hiL > hiR {
		magCmp = 1
	} else if loL < loR {
		magCmp = -1
	} else if loL > loR {
		magCmp = 1
	}

	if negL {
		return -magCmp
	}
	return magCmp
}

func mul128Signed(a, b int64) (neg bool, hi, lo uint64) {
	if a == 0 || b == 0 {
		return false, 0, 0
	}
	var ua, ub uint64
	if a < 0 {
		neg = !neg
		ua = uint64(-a)
	} else {
		ua = uint64(a)
	}
	if b < 0 {
		neg = !neg
		ub = uint64(-b)
	} else {
		ub = uint64(b)
	}
	hi, lo = bits.Mul64(ua, ub)
	return neg, hi, lo
}
