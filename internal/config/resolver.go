package config

import (
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"errors"
	"fmt"
	"math"
	"os"
	"path/filepath"
	"strings"

	"sr-aurum/pkg/domain"
)

// Tipos de parámetros soportados en plantillas de estrategia.
const (
	ParamTypeInt       = "int"
	ParamTypeDecimal   = "decimal"
	ParamTypeRate      = "rate"
	ParamTypeTimeframe = "timeframe"
	ParamTypeBool      = "bool"
)

// LoadOptions configura la carga y resolución determinista de un perfil con aislamiento multi-usuario y ventana temporal.
type LoadOptions struct {
	CallerUserID          string
	ActiveProfileOverride string
	ConfigDirOverride     string
	StartMs               domain.Timestamp
	EndMs                 domain.Timestamp
}

// ResolvedParam almacena un parámetro de estrategia ya validado contra su tipo y rango [min, max].
type ResolvedParam struct {
	Type         string
	IntVal       int64
	FixedRaw     int64
	TimeframeVal domain.Timeframe
	BoolVal      bool
	Canonical    string
}

// ResolvedInstrument contiene las especificaciones efectivas de instrumento y costos en tipos pkg/domain
// listas para construir venue.InstrumentSpec sin romper el DAG de dependencias.
type ResolvedInstrument struct {
	Venue           domain.VenueType
	Symbol          domain.Symbol
	TickSize        domain.Price
	LotSize         domain.Qty
	MinQty          domain.Qty
	MinNotional     domain.Amount
	MaxLeverage     int64
	MaintMarginRate domain.Rate
	MaintAmount     domain.Amount
	MakerFeeRate    domain.Rate
	TakerFeeRate    domain.Rate
	SlippageBps     int64
	FeePayFactorBps int64
	TrailingStep    domain.Rate
	TrailingMinimum domain.Rate
	TrailingMaximum domain.Rate
}

// ResolvedSleeve agrupa un sleeve validado con su instrumento vigente, plantilla inmutable y trazabilidad SHA-256.
type ResolvedSleeve struct {
	SleeveID              string
	Label                 string
	Venue                 domain.VenueType
	Symbol                domain.Symbol
	TemplateRef           string
	FeeTier               string
	SampleInterval        domain.Timeframe
	PessimisticMode       bool
	InitialCapital        domain.Amount
	Leverage              int64
	SizingMode            string
	SizingRate            domain.Rate
	FixedOrderUSDT        domain.Amount
	Instrument            ResolvedInstrument
	Template              StrategyTemplate
	TemplateSHA256        string
	EffectiveParams       map[string]ResolvedParam
	EffectiveParamsSHA256 string
}

// ResolvedProfile representa un perfil completamente resuelto, confinado y validado en load-time.
type ResolvedProfile struct {
	Paths           Paths
	ActiveProfile   string
	UserID          string
	ProfileID       string
	AccountID       string
	Label           string
	CredentialRef   string
	FeeTier         string
	SampleInterval  domain.Timeframe
	PessimisticMode bool
	Sleeves         []ResolvedSleeve
}

func parseAndValidateParamSpec(name string, spec ParamSpec) (ResolvedParam, error) {
	if !spec.Default.Present {
		return ResolvedParam{}, fmt.Errorf("param '%s': default obligatorio", name)
	}
	return evalParamValue(name, spec.Type.Value, spec.Default, spec.Min, spec.Max)
}

func evalParamValue(name, paramType string, valNode, minNode, maxNode RawScalar) (ResolvedParam, error) {
	ctx := fmt.Sprintf("param '%s'", name)
	switch paramType {
	case ParamTypeInt:
		v, err := parseScalarInt(valNode, ctx)
		if err != nil {
			return ResolvedParam{}, err
		}
		var hasMin, hasMax bool
		var minV, maxV int64
		if minNode.Present {
			minV, err = parseScalarInt(minNode, ctx+".min")
			if err != nil {
				return ResolvedParam{}, err
			}
			hasMin = true
		}
		if maxNode.Present {
			maxV, err = parseScalarInt(maxNode, ctx+".max")
			if err != nil {
				return ResolvedParam{}, err
			}
			hasMax = true
		}
		if hasMin && hasMax && minV > maxV {
			return ResolvedParam{}, fmt.Errorf("%s: min (%d) > max (%d)", ctx, minV, maxV)
		}
		if hasMin && v < minV {
			return ResolvedParam{}, fmt.Errorf("%s: valor %d menor al mínimo %d", ctx, v, minV)
		}
		if hasMax && v > maxV {
			return ResolvedParam{}, fmt.Errorf("%s: valor %d mayor al máximo %d", ctx, v, maxV)
		}
		return ResolvedParam{
			Type:      ParamTypeInt,
			IntVal:    v,
			Canonical: fmt.Sprintf("%d", v),
		}, nil

	case ParamTypeDecimal, ParamTypeRate:
		allowNeg := paramType == ParamTypeRate
		v, err := parseScalarFixed(valNode, allowNeg, ctx)
		if err != nil {
			return ResolvedParam{}, err
		}
		var hasMin, hasMax bool
		var minV, maxV int64
		if minNode.Present {
			minV, err = parseScalarFixed(minNode, allowNeg, ctx+".min")
			if err != nil {
				return ResolvedParam{}, err
			}
			hasMin = true
		}
		if maxNode.Present {
			maxV, err = parseScalarFixed(maxNode, allowNeg, ctx+".max")
			if err != nil {
				return ResolvedParam{}, err
			}
			hasMax = true
		}
		if hasMin && hasMax && minV > maxV {
			return ResolvedParam{}, fmt.Errorf("%s: min (%d) > max (%d)", ctx, minV, maxV)
		}
		if hasMin && v < minV {
			return ResolvedParam{}, fmt.Errorf("%s: valor '%s' menor al mínimo '%s'", ctx, valNode.Value, minNode.Value)
		}
		if hasMax && v > maxV {
			return ResolvedParam{}, fmt.Errorf("%s: valor '%s' mayor al máximo '%s'", ctx, valNode.Value, maxNode.Value)
		}
		return ResolvedParam{
			Type:      paramType,
			FixedRaw:  v,
			Canonical: domain.RateFromRaw(v).String(),
		}, nil

	case ParamTypeTimeframe:
		tf, err := parseScalarTimeframe(valNode, ctx)
		if err != nil {
			return ResolvedParam{}, err
		}
		if minNode.Present {
			minTF, err := parseScalarTimeframe(minNode, ctx+".min")
			if err != nil {
				return ResolvedParam{}, err
			}
			if tf.DurationMs() < minTF.DurationMs() {
				return ResolvedParam{}, fmt.Errorf("%s: timeframe '%s' menor al mínimo '%s'", ctx, tf, minTF)
			}
		}
		if maxNode.Present {
			maxTF, err := parseScalarTimeframe(maxNode, ctx+".max")
			if err != nil {
				return ResolvedParam{}, err
			}
			if tf.DurationMs() > maxTF.DurationMs() {
				return ResolvedParam{}, fmt.Errorf("%s: timeframe '%s' mayor al máximo '%s'", ctx, tf, maxTF)
			}
		}
		return ResolvedParam{
			Type:         ParamTypeTimeframe,
			TimeframeVal: tf,
			Canonical:    tf.String(),
		}, nil

	case ParamTypeBool:
		b, err := parseScalarBool(valNode, ctx)
		if err != nil {
			return ResolvedParam{}, err
		}
		return ResolvedParam{
			Type:      ParamTypeBool,
			BoolVal:   b,
			Canonical: fmt.Sprintf("%t", b),
		}, nil

	default:
		return ResolvedParam{}, fmt.Errorf("%s: tipo no soportado '%s'", ctx, paramType)
	}
}

// ResolveTemplateParams aplica defaults y overrides tipados validando rangos [min, max] y rechazando claves inexistentes.
func ResolveTemplateParams(tpl StrategyTemplate, overrides map[string]RawScalar) (map[string]ResolvedParam, error) {
	resolved := make(map[string]ResolvedParam, len(tpl.Params))
	for name, spec := range tpl.Params {
		p, err := parseAndValidateParamSpec(name, spec)
		if err != nil {
			return nil, err
		}
		resolved[name] = p
	}
	for name, ovNode := range overrides {
		spec, exists := tpl.Params[name]
		if !exists {
			return nil, fmt.Errorf("param_override '%s' no está declarado en plantilla '%s@v%d'", name, tpl.TemplateID.Value, tpl.Version)
		}
		p, err := evalParamValue(name, spec.Type.Value, ovNode, spec.Min, spec.Max)
		if err != nil {
			return nil, err
		}
		resolved[name] = p
	}
	return resolved, nil
}

// ResolveInstrumentSpecForWindow selecciona un único tramo vigente de (venue, symbol) para [startMs, endMs).
// Falla en load-time si el rango no está cubierto o si cruza un cambio de tick_size, lot_size o min_notional (Acuerdo D5).
func ResolveInstrumentSpecForWindow(cat InstrumentsCatalog, venue domain.VenueType, symbol domain.Symbol, startMs, endMs domain.Timestamp) (InstrumentEntry, error) {
	var matching []InstrumentEntry
	for _, entry := range cat.Instruments {
		if domain.VenueType(strings.ToLower(strings.TrimSpace(entry.Venue))) == venue &&
			domain.Symbol(strings.ToUpper(strings.TrimSpace(entry.Symbol))) == symbol {
			matching = append(matching, entry)
		}
	}
	if len(matching) == 0 {
		return InstrumentEntry{}, fmt.Errorf("instrumento %s/%s no existe en instruments.yaml", venue, symbol)
	}

	// If no explicit window is supplied, return the latest open-ended spec.
	if startMs == 0 && endMs == 0 {
		return matching[len(matching)-1], nil
	}
	if endMs <= startMs {
		return InstrumentEntry{}, fmt.Errorf("ventana temporal inválida [%d, %d): end_ms debe ser > start_ms", startMs, endMs)
	}

	var covered []InstrumentEntry
	for _, entry := range matching {
		overlaps := entry.ValidFrom.Ms < endMs && (entry.ValidTo == nil || entry.ValidTo.Ms > startMs)
		if overlaps {
			covered = append(covered, entry)
		}
	}
	if len(covered) == 0 {
		return InstrumentEntry{}, fmt.Errorf("instrumento %s/%s sin tramo vigente para [%d, %d)", venue, symbol, startMs, endMs)
	}

	first := covered[0]
	last := covered[len(covered)-1]
	if first.ValidFrom.Ms > startMs || (last.ValidTo != nil && last.ValidTo.Ms < endMs) {
		return InstrumentEntry{}, fmt.Errorf("instrumento %s/%s no cubre completamente la ventana [%d, %d)", venue, symbol, startMs, endMs)
	}

	if len(covered) > 1 {
		for i := 1; i < len(covered); i++ {
			cur := covered[i]
			if cur.TickSize.Value != first.TickSize.Value ||
				cur.LotSize.Value != first.LotSize.Value ||
				cur.MinNotional.Value != first.MinNotional.Value {
				return InstrumentEntry{}, fmt.Errorf(
					"ventana [%d, %d) para %s/%s cruza un cambio de tick_size/lot_size/min_notional (Acuerdo D5)",
					startMs, endMs, venue, symbol,
				)
			}
		}
	}

	return first, nil
}

// ResolveFeeForSleeve resuelve el fee tier base del venue y aplica overrides puntuales por (venue, symbol).
func ResolveFeeForSleeve(cat FeeTiersCatalog, tierName string, venue domain.VenueType, symbol domain.Symbol) (VenueFeeSpecYAML, error) {
	tier, ok := cat.Tiers[tierName]
	if !ok {
		return VenueFeeSpecYAML{}, fmt.Errorf("fee_tier '%s' no existe en fee_tiers.yaml", tierName)
	}
	baseSpec, ok := tier.Venues[venue.String()]
	if !ok {
		return VenueFeeSpecYAML{}, fmt.Errorf("fee_tier '%s' no define reglas para venue '%s'", tierName, venue)
	}
	for _, ov := range tier.Overrides {
		if domain.VenueType(strings.ToLower(strings.TrimSpace(ov.Venue))) == venue &&
			domain.Symbol(strings.ToUpper(strings.TrimSpace(ov.Symbol))) == symbol {
			if ov.MakerFeeRate != nil {
				baseSpec.MakerFeeRate = *ov.MakerFeeRate
			}
			if ov.TakerFeeRate != nil {
				baseSpec.TakerFeeRate = *ov.TakerFeeRate
			}
			if ov.SlippageBps != nil {
				baseSpec.SlippageBps = *ov.SlippageBps
			}
			if ov.FeePayFactorBps != nil {
				baseSpec.FeePayFactorBps = *ov.FeePayFactorBps
			}
		}
	}
	return baseSpec, nil
}

// ComputeEffectiveParamsSHA256 calcula el hash SHA-256 determinista en JSON canónico (claves ordenadas)
// sobre parámetros efectivos, sizing, leverage y fee tier de un sleeve.
func ComputeEffectiveParamsSHA256(
	templateID string,
	version int,
	direction string,
	params map[string]ResolvedParam,
	sl SleeveConfigYAML,
	feeTier string,
	feeSpec VenueFeeSpecYAML,
	pessimisticMode bool,
	sampleInterval domain.Timeframe,
) (string, error) {
	paramCanon := make(map[string]string, len(params))
	for k, v := range params {
		paramCanon[k] = v.Canonical
	}
	// Go's encoding/json serializes map[string]any keys in sorted lexicographical order.
	payload := map[string]any{
		"direction":          direction,
		"fee_pay_factor_bps": feeSpec.FeePayFactorBps,
		"fee_tier":           feeTier,
		"fixed_order_usdt":   sl.FixedOrderUSDT.Value.String(),
		"initial_capital":    sl.InitialCapital.Value.String(),
		"leverage":           sl.Leverage,
		"maker_fee_rate":     feeSpec.MakerFeeRate.Value.String(),
		"params":             paramCanon,
		"pessimistic_mode":   pessimisticMode,
		"sample_interval":    sampleInterval.String(),
		"sizing_mode":        sl.SizingMode.Value,
		"sizing_rate":        sl.SizingRate.Value.String(),
		"slippage_bps":       feeSpec.SlippageBps,
		"symbol":             sl.Symbol.Value,
		"taker_fee_rate":     feeSpec.TakerFeeRate.Value.String(),
		"template_id":        templateID,
		"template_version":   version,
		"venue":              sl.Venue.Value,
	}
	raw, err := json.Marshal(payload)
	if err != nil {
		return "", fmt.Errorf("error serializando parámetros efectivos para SHA-256: %w", err)
	}
	sum := sha256.Sum256(raw)
	return hex.EncodeToString(sum[:]), nil
}

// LoadAndResolveProfile ejecuta la carga completa y jerárquica (Sistema -> Plantilla -> Perfil)
// respetando precedencia CLI > Env > active_config.yaml, confinamiento anti-traversal y aislamiento multi-usuario.
func LoadAndResolveProfile(opts LoadOptions) (*ResolvedProfile, error) {
	paths := ResolvePaths()
	if opts.ConfigDirOverride != "" {
		paths.ConfigDir = opts.ConfigDirOverride
	}

	if opts.CallerUserID != "" {
		if err := checkIdentifier("caller_user_id", opts.CallerUserID, ReUserID); err != nil {
			return nil, err
		}
	}

	activeRef, err := resolveActiveProfileRef(paths, opts.ActiveProfileOverride)
	if err != nil {
		return nil, err
	}
	parts := strings.Split(activeRef, "/")
	pathUserID, pathProfileID := parts[0], parts[1]

	if opts.CallerUserID != "" && opts.CallerUserID != pathUserID {
		return nil, fmt.Errorf("acceso denegado (anti-IDOR): caller '%s' no puede cargar perfil de '%s'", opts.CallerUserID, pathUserID)
	}

	profilePath, err := ConfinePathWithinDir(paths.ConfigDir, filepath.Join(paths.ProfilesDir(), pathUserID, pathProfileID+".yaml"))
	if err != nil {
		return nil, err
	}
	profile, err := LoadProfile(profilePath)
	if err != nil {
		return nil, err
	}
	if profile.UserID.Value != pathUserID || profile.ProfileID.Value != pathProfileID {
		return nil, fmt.Errorf(
			"inconsistencia de identidad en perfil '%s': user_id=%s profile_id=%s no coincide con la ruta",
			activeRef, profile.UserID.Value, profile.ProfileID.Value,
		)
	}
	if opts.CallerUserID != "" && profile.UserID.Value != opts.CallerUserID {
		return nil, fmt.Errorf("acceso denegado (anti-IDOR): perfil pertenece a '%s', no a '%s'", profile.UserID.Value, opts.CallerUserID)
	}

	instPath, err := ConfinePathWithinDir(paths.ConfigDir, paths.InstrumentsPath())
	if err != nil {
		return nil, err
	}
	instruments, err := LoadInstruments(instPath)
	if err != nil {
		return nil, err
	}

	feePath, err := ConfinePathWithinDir(paths.ConfigDir, paths.FeeTiersPath())
	if err != nil {
		return nil, err
	}
	feeTiers, err := LoadFeeTiers(feePath)
	if err != nil {
		return nil, err
	}

	sampleTF, err := domain.ParseTimeframe(profile.SampleInterval.Value)
	if err != nil {
		return nil, err
	}

	effectiveCaller := profile.UserID.Value
	if opts.CallerUserID != "" {
		effectiveCaller = opts.CallerUserID
	}

	resolvedSleeves := make([]ResolvedSleeve, 0, len(profile.Sleeves))
	for _, sl := range profile.Sleeves {
		rs, err := resolveSingleSleeve(paths, profile, sl, effectiveCaller, instruments, feeTiers, sampleTF, opts.StartMs, opts.EndMs)
		if err != nil {
			return nil, fmt.Errorf("sleeve '%s': %w", sl.SleeveID.Value, err)
		}
		resolvedSleeves = append(resolvedSleeves, rs)
	}

	return &ResolvedProfile{
		Paths:           paths,
		ActiveProfile:   activeRef,
		UserID:          profile.UserID.Value,
		ProfileID:       profile.ProfileID.Value,
		AccountID:       profile.AccountID.Value,
		Label:           profile.Label,
		CredentialRef:   profile.CredentialRef.Value,
		FeeTier:         profile.FeeTier.Value,
		SampleInterval:  sampleTF,
		PessimisticMode: profile.PessimisticMode,
		Sleeves:         resolvedSleeves,
	}, nil
}

func resolveActiveProfileRef(paths Paths, cliOverride string) (string, error) {
	ref := strings.TrimSpace(cliOverride)
	if ref == "" {
		ref = strings.TrimSpace(os.Getenv("AURUM_ACTIVE_PROFILE"))
	}
	if ref == "" {
		activePath, err := ConfinePathWithinDir(paths.ConfigDir, paths.ActiveConfigPath())
		if err != nil {
			return "", err
		}
		ac, err := LoadActiveConfig(activePath)
		if err != nil {
			return "", err
		}
		ref = ac.ActiveProfile.Value
	}
	if err := checkIdentifier("active_profile", ref, ReProfileRef); err != nil {
		return "", err
	}
	return ref, nil
}

func resolveSingleSleeve(
	paths Paths,
	profile ProfileConfig,
	sl SleeveConfigYAML,
	effectiveCaller string,
	instruments InstrumentsCatalog,
	feeTiers FeeTiersCatalog,
	sampleTF domain.Timeframe,
	startMs, endMs domain.Timestamp,
) (ResolvedSleeve, error) {
	tplRef := sl.TemplateRef.Value
	if strings.HasPrefix(tplRef, "users/") {
		rest := strings.TrimPrefix(tplRef, "users/")
		ownerID, _, ok := strings.Cut(rest, "/")
		if !ok || ownerID != effectiveCaller {
			return ResolvedSleeve{}, fmt.Errorf("acceso denegado a plantilla privada '%s' para usuario '%s'", tplRef, effectiveCaller)
		}
	}

	tplRel := filepath.FromSlash(tplRef) + ".yaml"
	tplPath, err := ConfinePathWithinDir(paths.ConfigDir, filepath.Join(paths.StrategiesDir(), tplRel))
	if err != nil {
		return ResolvedSleeve{}, err
	}
	tpl, tplSHA, err := LoadStrategyTemplate(tplPath)
	if err != nil {
		return ResolvedSleeve{}, err
	}
	expectedBase := fmt.Sprintf("%s@v%d", tpl.TemplateID.Value, tpl.Version)
	refParts := strings.Split(tplRef, "/")
	if refParts[len(refParts)-1] != expectedBase {
		return ResolvedSleeve{}, fmt.Errorf("template_ref '%s' no coincide con metadatos internos '%s'", tplRef, expectedBase)
	}

	venue, err := domain.NewVenueType(sl.Venue.Value)
	if err != nil {
		return ResolvedSleeve{}, err
	}
	symbol, err := domain.NewSymbol(sl.Symbol.Value)
	if err != nil {
		return ResolvedSleeve{}, err
	}

	instEntry, err := ResolveInstrumentSpecForWindow(instruments, venue, symbol, startMs, endMs)
	if err != nil {
		return ResolvedSleeve{}, err
	}
	feeSpec, err := ResolveFeeForSleeve(feeTiers, profile.FeeTier.Value, venue, symbol)
	if err != nil {
		return ResolvedSleeve{}, err
	}

	var maxLev int64 = 1
	var mmr domain.Rate
	var maintAmt domain.Amount
	if venue == domain.VenueSpot {
		if sl.Leverage != 1 {
			return ResolvedSleeve{}, fmt.Errorf("venue spot exige leverage=1, recibido %d", sl.Leverage)
		}
	} else {
		br := instEntry.Brackets[0]
		maxLev = br.MaxLeverage
		mmr = br.MMR.Value
		maintAmt = br.MaintAmount.Value
		if sl.Leverage < 1 || sl.Leverage > maxLev {
			return ResolvedSleeve{}, fmt.Errorf("leverage %d fuera de rango permitido [1, %d] para %s/%s", sl.Leverage, maxLev, venue, symbol)
		}
	}

	if err := validateSleeveBudgetAndNotional(sl, instEntry.MinNotional.Value); err != nil {
		return ResolvedSleeve{}, err
	}

	effParams, err := ResolveTemplateParams(tpl, sl.ParamOverrides)
	if err != nil {
		return ResolvedSleeve{}, err
	}
	effSHA, err := ComputeEffectiveParamsSHA256(
		tpl.TemplateID.Value,
		tpl.Version,
		tpl.Direction.Value,
		effParams,
		sl,
		profile.FeeTier.Value,
		feeSpec,
		profile.PessimisticMode,
		sampleTF,
	)
	if err != nil {
		return ResolvedSleeve{}, err
	}

	return ResolvedSleeve{
		SleeveID:        sl.SleeveID.Value,
		Label:           sl.Label,
		Venue:           venue,
		Symbol:          symbol,
		TemplateRef:     tplRef,
		FeeTier:         profile.FeeTier.Value,
		SampleInterval:  sampleTF,
		PessimisticMode: profile.PessimisticMode,
		InitialCapital:  sl.InitialCapital.Value,
		Leverage:        sl.Leverage,
		SizingMode:      sl.SizingMode.Value,
		SizingRate:      sl.SizingRate.Value,
		FixedOrderUSDT:  sl.FixedOrderUSDT.Value,
		Instrument: ResolvedInstrument{
			Venue:           venue,
			Symbol:          symbol,
			TickSize:        instEntry.TickSize.Value,
			LotSize:         instEntry.LotSize.Value,
			MinQty:          instEntry.MinQty.Value,
			MinNotional:     instEntry.MinNotional.Value,
			MaxLeverage:     maxLev,
			MaintMarginRate: mmr,
			MaintAmount:     maintAmt,
			MakerFeeRate:    feeSpec.MakerFeeRate.Value,
			TakerFeeRate:    feeSpec.TakerFeeRate.Value,
			SlippageBps:     feeSpec.SlippageBps,
			FeePayFactorBps: feeSpec.FeePayFactorBps,
			TrailingStep:    instEntry.Trailing.Step.Value,
			TrailingMinimum: instEntry.Trailing.Minimum.Value,
			TrailingMaximum: instEntry.Trailing.Maximum.Value,
		},
		Template:              tpl,
		TemplateSHA256:        tplSHA,
		EffectiveParams:       effParams,
		EffectiveParamsSHA256: effSHA,
	}, nil
}

func validateSleeveBudgetAndNotional(sl SleeveConfigYAML, minNotional domain.Amount) error {
	var estBudget domain.Amount
	switch sl.SizingMode.Value {
	case SizingModePctAvailable:
		estBudget = domain.AmountFromRaw(domain.MulDiv(sl.InitialCapital.Value.Raw(), sl.SizingRate.Value.Raw(), domain.Scale))
	case SizingModeFixedUSDT:
		estBudget = sl.FixedOrderUSDT.Value
		if estBudget > sl.InitialCapital.Value {
			estBudget = sl.InitialCapital.Value
		}
	default:
		return fmt.Errorf("sizing_mode inválido '%s'", sl.SizingMode.Value)
	}
	if estBudget <= 0 {
		return errors.New("presupuesto inicial estimado de orden <= 0")
	}
	if estBudget.Raw() <= math.MaxInt64/sl.Leverage {
		estNotional := domain.AmountFromRaw(estBudget.Raw() * sl.Leverage)
		if estNotional < minNotional {
			return fmt.Errorf("nocional inicial estimado (%s) menor a min_notional (%s)", estNotional, minNotional)
		}
	}
	return nil
}
