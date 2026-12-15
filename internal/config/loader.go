package config

import (
	"bytes"
	"crypto/sha256"
	"encoding/hex"
	"errors"
	"fmt"
	"io"
	"os"
	"path/filepath"
	"sort"
	"strconv"
	"strings"

	"gopkg.in/yaml.v3"

	"sr-aurum/pkg/domain"
)

// Constantes de modos de sizing y direcciones soportados en configuración.
const (
	SizingModePctAvailable = "PCT_AVAILABLE"
	SizingModeFixedUSDT    = "FIXED_USDT"
	DirectionLong          = "LONG"
	DirectionShort         = "SHORT"
)

// ConfinePathWithinDir resuelve targetPath bajo baseDir aplicando filepath.Clean, filepath.Abs y filepath.Rel
// para bloquear ataques de path traversal (Invariante 11 y SEGURIDAD_Y_AUDITORIA.md).
func ConfinePathWithinDir(baseDir, targetPath string) (string, error) {
	if strings.ContainsRune(targetPath, 0) || strings.ContainsRune(baseDir, 0) {
		return "", errors.New("ruta inválida: contiene byte nulo")
	}
	absBase, err := filepath.Abs(filepath.Clean(baseDir))
	if err != nil {
		return "", fmt.Errorf("error resolviendo directorio base '%s': %w", baseDir, err)
	}
	absTarget, err := filepath.Abs(filepath.Clean(targetPath))
	if err != nil {
		return "", fmt.Errorf("error resolviendo ruta objetivo '%s': %w", targetPath, err)
	}
	rel, err := filepath.Rel(absBase, absTarget)
	if err != nil {
		return "", fmt.Errorf("error verificando confinamiento de ruta '%s': %w", targetPath, err)
	}
	if rel == "." || rel == ".." || strings.HasPrefix(rel, ".."+string(filepath.Separator)) || filepath.IsAbs(rel) {
		return "", fmt.Errorf("path traversal bloqueado: '%s' escapa de '%s'", targetPath, baseDir)
	}
	return absTarget, nil
}

// SHA256NormalizedBytes normaliza saltos CRLF a LF y retorna el digest SHA-256 en hexadecimal minúscula.
func SHA256NormalizedBytes(raw []byte) string {
	norm := bytes.ReplaceAll(raw, []byte("\r\n"), []byte("\n"))
	sum := sha256.Sum256(norm)
	return hex.EncodeToString(sum[:])
}

func decodeStrictYAML(path string, out any) ([]byte, error) {
	raw, err := os.ReadFile(path)
	if err != nil {
		return nil, fmt.Errorf("error leyendo YAML '%s': %w", path, err)
	}
	if len(bytes.TrimSpace(raw)) == 0 {
		return nil, fmt.Errorf("archivo YAML '%s' está vacío", path)
	}
	dec := yaml.NewDecoder(bytes.NewReader(raw))
	dec.KnownFields(true)
	if err := dec.Decode(out); err != nil {
		return nil, fmt.Errorf("error decodificando YAML estricto '%s': %w", path, err)
	}
	var extra any
	if err := dec.Decode(&extra); err != io.EOF {
		if err == nil {
			return nil, fmt.Errorf("archivo YAML '%s' contiene múltiples documentos no permitidos", path)
		}
		return nil, fmt.Errorf("contenido adicional inválido en YAML '%s': %w", path, err)
	}
	return raw, nil
}

func checkIdentifier(label, val string, re interface{ MatchString(string) bool }) error {
	if !re.MatchString(val) {
		return fmt.Errorf("%s inválido '%s': no cumple protocolo canónico", label, val)
	}
	return nil
}

func checkForbiddenSecretKey(key string) error {
	if _, forbidden := forbiddenSecretKeys[strings.ToLower(strings.TrimSpace(key))]; forbidden {
		return fmt.Errorf("violación de seguridad (Invariante 10): clave secreta prohibida '%s' en YAML", key)
	}
	return nil
}

// LoadActiveConfig carga y valida config/active_config.yaml verificando el formato usr_XXXXXXXX/prof_XXXXXXXX.
func LoadActiveConfig(path string) (ActiveConfig, error) {
	var cfg ActiveConfig
	if _, err := decodeStrictYAML(path, &cfg); err != nil {
		return ActiveConfig{}, err
	}
	if err := checkIdentifier("active_profile", cfg.ActiveProfile.Value, ReProfileRef); err != nil {
		return ActiveConfig{}, err
	}
	return cfg, nil
}

// LoadInstruments carga y valida el catálogo config/system/instruments.yaml incluyendo continuidad sin solapes ni huecos.
func LoadInstruments(path string) (InstrumentsCatalog, error) {
	var cat InstrumentsCatalog
	if _, err := decodeStrictYAML(path, &cat); err != nil {
		return InstrumentsCatalog{}, err
	}
	if len(cat.Instruments) == 0 {
		return InstrumentsCatalog{}, errors.New("instruments.yaml no contiene ningún instrumento")
	}

	type pairKey struct {
		venue  domain.VenueType
		symbol domain.Symbol
	}
	grouped := make(map[pairKey][]InstrumentEntry)

	for i, inst := range cat.Instruments {
		venue, err := domain.NewVenueType(inst.Venue)
		if err != nil {
			return InstrumentsCatalog{}, fmt.Errorf("instruments[%d]: %w", i, err)
		}
		sym, err := domain.NewSymbol(inst.Symbol)
		if err != nil {
			return InstrumentsCatalog{}, fmt.Errorf("instruments[%d]: %w", i, err)
		}
		if strings.TrimSpace(inst.Base) == "" || strings.TrimSpace(inst.Quote) == "" {
			return InstrumentsCatalog{}, fmt.Errorf("instruments[%d] (%s/%s): base y quote obligatorios", i, venue, sym)
		}
		if inst.TickSize.Value <= 0 || inst.LotSize.Value <= 0 || inst.MinQty.Value <= 0 || inst.MinNotional.Value <= 0 {
			return InstrumentsCatalog{}, fmt.Errorf("instruments[%d] (%s/%s): tick_size, lot_size, min_qty y min_notional deben ser > 0", i, venue, sym)
		}
		if inst.MinQty.Value < inst.LotSize.Value || inst.MinQty.Value%inst.LotSize.Value != 0 {
			return InstrumentsCatalog{}, fmt.Errorf("instruments[%d] (%s/%s): min_qty debe ser múltiplo positivo de lot_size", i, venue, sym)
		}
		if inst.Trailing.Step.Value <= 0 || inst.Trailing.Minimum.Value < 0 || inst.Trailing.Maximum.Value < inst.Trailing.Minimum.Value {
			return InstrumentsCatalog{}, fmt.Errorf("instruments[%d] (%s/%s): límites de trailing inválidos", i, venue, sym)
		}
		if inst.ValidTo != nil && inst.ValidTo.Ms <= inst.ValidFrom.Ms {
			return InstrumentsCatalog{}, fmt.Errorf("instruments[%d] (%s/%s): valid_to debe ser posterior a valid_from", i, venue, sym)
		}

		switch venue {
		case domain.VenueSpot:
			if len(inst.Brackets) > 0 {
				return InstrumentsCatalog{}, fmt.Errorf("instruments[%d] (%s/%s): spot no admite brackets de apalancamiento", i, venue, sym)
			}
		case domain.VenuePerp:
			if len(inst.Brackets) == 0 {
				return InstrumentsCatalog{}, fmt.Errorf("instruments[%d] (%s/%s): usdm_perp requiere al menos 1 bracket de margen", i, venue, sym)
			}
			if strings.TrimSpace(inst.BracketsSource) == "" {
				return InstrumentsCatalog{}, fmt.Errorf("instruments[%d] (%s/%s): brackets_source obligatorio para usdm_perp", i, venue, sym)
			}
			var prevCap domain.Amount
			for bIdx, br := range inst.Brackets {
				if br.NotionalCap.Value <= 0 || br.MMR.Value <= 0 || br.MaintAmount.Value < 0 || br.MaxLeverage < 1 {
					return InstrumentsCatalog{}, fmt.Errorf("instruments[%d].brackets[%d] (%s/%s): parámetros de margen inválidos", i, bIdx, venue, sym)
				}
				if bIdx > 0 && br.NotionalCap.Value <= prevCap {
					return InstrumentsCatalog{}, fmt.Errorf("instruments[%d].brackets[%d] (%s/%s): notional_cap debe ser estrictamente creciente", i, bIdx, venue, sym)
				}
				prevCap = br.NotionalCap.Value
			}
		}

		pk := pairKey{venue: venue, symbol: sym}
		grouped[pk] = append(grouped[pk], inst)
	}

	for pk, entries := range grouped {
		sort.Slice(entries, func(i, j int) bool {
			return entries[i].ValidFrom.Ms < entries[j].ValidFrom.Ms
		})
		for i := 0; i < len(entries)-1; i++ {
			cur := entries[i]
			next := entries[i+1]
			if cur.ValidTo == nil {
				return InstrumentsCatalog{}, fmt.Errorf("tramo %s/%s sin valid_to antes de un tramo posterior (%s)", pk.venue, pk.symbol, next.ValidFrom.Raw)
			}
			if cur.ValidTo.Ms < next.ValidFrom.Ms {
				return InstrumentsCatalog{}, fmt.Errorf("hueco temporal en vigencia de %s/%s entre %s y %s", pk.venue, pk.symbol, cur.ValidTo.Raw, next.ValidFrom.Raw)
			}
			if cur.ValidTo.Ms > next.ValidFrom.Ms {
				return InstrumentsCatalog{}, fmt.Errorf("solape temporal en vigencia de %s/%s entre %s y %s", pk.venue, pk.symbol, cur.ValidTo.Raw, next.ValidFrom.Raw)
			}
		}
	}

	return cat, nil
}

// LoadFeeTiers carga y valida el catálogo config/system/fee_tiers.yaml.
func LoadFeeTiers(path string) (FeeTiersCatalog, error) {
	var cat FeeTiersCatalog
	if _, err := decodeStrictYAML(path, &cat); err != nil {
		return FeeTiersCatalog{}, err
	}
	if len(cat.Tiers) == 0 {
		return FeeTiersCatalog{}, errors.New("fee_tiers.yaml no contiene ningún tier")
	}

	for tierName, tier := range cat.Tiers {
		if strings.TrimSpace(tier.AsOf.Value) == "" {
			return FeeTiersCatalog{}, fmt.Errorf("fee_tier '%s': as_of obligatorio", tierName)
		}
		for _, reqVenue := range []domain.VenueType{domain.VenueSpot, domain.VenuePerp} {
			vSpec, ok := tier.Venues[reqVenue.String()]
			if !ok {
				return FeeTiersCatalog{}, fmt.Errorf("fee_tier '%s': falta configuración base para venue '%s'", tierName, reqVenue)
			}
			if vSpec.MakerFeeRate.Value < 0 || vSpec.TakerFeeRate.Value < 0 {
				return FeeTiersCatalog{}, fmt.Errorf("fee_tier '%s' (%s): tasas de comisión negativas no permitidas", tierName, reqVenue)
			}
			if vSpec.SlippageBps < 0 {
				return FeeTiersCatalog{}, fmt.Errorf("fee_tier '%s' (%s): slippage_bps no puede ser negativo", tierName, reqVenue)
			}
			if vSpec.FeePayFactorBps <= 0 || vSpec.FeePayFactorBps > domain.BpsScale {
				return FeeTiersCatalog{}, fmt.Errorf("fee_tier '%s' (%s): fee_pay_factor_bps debe estar en (0, 10000]", tierName, reqVenue)
			}
		}
		for idx, ov := range tier.Overrides {
			if _, err := domain.NewVenueType(ov.Venue); err != nil {
				return FeeTiersCatalog{}, fmt.Errorf("fee_tier '%s'.overrides[%d]: %w", tierName, idx, err)
			}
			if _, err := domain.NewSymbol(ov.Symbol); err != nil {
				return FeeTiersCatalog{}, fmt.Errorf("fee_tier '%s'.overrides[%d]: %w", tierName, idx, err)
			}
			if ov.MakerFeeRate != nil && ov.MakerFeeRate.Value < 0 {
				return FeeTiersCatalog{}, fmt.Errorf("fee_tier '%s'.overrides[%d]: maker_fee_rate negativo", tierName, idx)
			}
			if ov.TakerFeeRate != nil && ov.TakerFeeRate.Value < 0 {
				return FeeTiersCatalog{}, fmt.Errorf("fee_tier '%s'.overrides[%d]: taker_fee_rate negativo", tierName, idx)
			}
			if ov.SlippageBps != nil && *ov.SlippageBps < 0 {
				return FeeTiersCatalog{}, fmt.Errorf("fee_tier '%s'.overrides[%d]: slippage_bps negativo", tierName, idx)
			}
			if ov.FeePayFactorBps != nil && (*ov.FeePayFactorBps <= 0 || *ov.FeePayFactorBps > domain.BpsScale) {
				return FeeTiersCatalog{}, fmt.Errorf("fee_tier '%s'.overrides[%d]: fee_pay_factor_bps fuera de (0, 10000]", tierName, idx)
			}
		}
	}

	return cat, nil
}

// LoadKnownGaps carga config/system/known_gaps.yaml convirtiendo entradas a []domain.KnownGap con soporte de comodines null.
func LoadKnownGaps(path string) ([]domain.KnownGap, error) {
	var rawFile KnownGapsFile
	if _, err := decodeStrictYAML(path, &rawFile); err != nil {
		return nil, err
	}
	gaps := make([]domain.KnownGap, 0, len(rawFile.Gaps))
	for i, g := range rawFile.Gaps {
		var v domain.VenueType
		if g.Venue != nil && strings.TrimSpace(*g.Venue) != "" {
			parsedV, err := domain.NewVenueType(*g.Venue)
			if err != nil {
				return nil, fmt.Errorf("known_gaps[%d]: %w", i, err)
			}
			v = parsedV
		}
		var s domain.Symbol
		if g.Symbol != nil && strings.TrimSpace(*g.Symbol) != "" {
			parsedS, err := domain.NewSymbol(*g.Symbol)
			if err != nil {
				return nil, fmt.Errorf("known_gaps[%d]: %w", i, err)
			}
			s = parsedS
		}
		if g.End.Ms <= g.Start.Ms {
			return nil, fmt.Errorf("known_gaps[%d]: end debe ser posterior a start", i)
		}
		if strings.TrimSpace(g.Reason) == "" {
			return nil, fmt.Errorf("known_gaps[%d]: reason obligatorio", i)
		}
		gaps = append(gaps, domain.KnownGap{
			Venue:   v,
			Symbol:  s,
			StartMs: g.Start.Ms,
			EndMs:   g.End.Ms,
			Reason:  g.Reason,
		})
	}
	return gaps, nil
}

// LoadUniverse carga y valida el catálogo de series históricas config/system/universe.yaml.
func LoadUniverse(path string) (UniverseFile, error) {
	var u UniverseFile
	if _, err := decodeStrictYAML(path, &u); err != nil {
		return UniverseFile{}, err
	}
	if len(u.Series) == 0 {
		return UniverseFile{}, errors.New("universe.yaml no contiene series")
	}
	for i, s := range u.Series {
		if _, err := domain.NewVenueType(s.Venue); err != nil {
			return UniverseFile{}, fmt.Errorf("universe.series[%d]: %w", i, err)
		}
		if _, err := domain.NewSymbol(s.Symbol); err != nil {
			return UniverseFile{}, fmt.Errorf("universe.series[%d]: %w", i, err)
		}
		if s.Until != nil && s.Until.Raw < s.Since.Raw {
			return UniverseFile{}, fmt.Errorf("universe.series[%d]: until (%s) anterior a since (%s)", i, s.Until.Raw, s.Since.Raw)
		}
	}
	return u, nil
}

// LoadProfile carga y valida un perfil de usuario/cuenta verificando IDs, sizing y ausencia de secretos.
func LoadProfile(path string) (ProfileConfig, error) {
	var p ProfileConfig
	if _, err := decodeStrictYAML(path, &p); err != nil {
		return ProfileConfig{}, err
	}
	if err := checkIdentifier("user_id", p.UserID.Value, ReUserID); err != nil {
		return ProfileConfig{}, err
	}
	if err := checkIdentifier("profile_id", p.ProfileID.Value, ReProfileID); err != nil {
		return ProfileConfig{}, err
	}
	if err := checkIdentifier("account_id", p.AccountID.Value, ReAccountID); err != nil {
		return ProfileConfig{}, err
	}
	if err := checkIdentifier("credential_ref", p.CredentialRef.Value, ReCredentialRef); err != nil {
		return ProfileConfig{}, err
	}
	if strings.TrimSpace(p.FeeTier.Value) == "" {
		return ProfileConfig{}, errors.New("fee_tier obligatorio en perfil")
	}
	if _, err := domain.ParseTimeframe(p.SampleInterval.Value); err != nil {
		return ProfileConfig{}, fmt.Errorf("sample_interval inválido en perfil: %w", err)
	}
	if len(p.Sleeves) == 0 {
		return ProfileConfig{}, errors.New("perfil debe declarar al menos 1 sleeve")
	}

	seenSleeves := make(map[string]struct{}, len(p.Sleeves))
	for i, sl := range p.Sleeves {
		if err := checkIdentifier(fmt.Sprintf("sleeves[%d].sleeve_id", i), sl.SleeveID.Value, ReSleeveID); err != nil {
			return ProfileConfig{}, err
		}
		if _, dup := seenSleeves[sl.SleeveID.Value]; dup {
			return ProfileConfig{}, fmt.Errorf("sleeve_id duplicado '%s'", sl.SleeveID.Value)
		}
		seenSleeves[sl.SleeveID.Value] = struct{}{}

		if _, err := domain.NewVenueType(sl.Venue.Value); err != nil {
			return ProfileConfig{}, fmt.Errorf("sleeves[%d]: %w", i, err)
		}
		if _, err := domain.NewSymbol(sl.Symbol.Value); err != nil {
			return ProfileConfig{}, fmt.Errorf("sleeves[%d]: %w", i, err)
		}
		if err := checkIdentifier(fmt.Sprintf("sleeves[%d].template_ref", i), sl.TemplateRef.Value, ReTemplateRef); err != nil {
			return ProfileConfig{}, err
		}
		if sl.InitialCapital.Value <= 0 {
			return ProfileConfig{}, fmt.Errorf("sleeves[%d]: initial_capital debe ser > 0", i)
		}
		if sl.Leverage < 1 {
			return ProfileConfig{}, fmt.Errorf("sleeves[%d]: leverage debe ser >= 1", i)
		}
		switch sl.SizingMode.Value {
		case SizingModePctAvailable:
			if sl.SizingRate.Value <= 0 || sl.SizingRate.Value > domain.Rate(domain.Scale) {
				return ProfileConfig{}, fmt.Errorf("sleeves[%d]: sizing_rate debe estar en (0, 1.00]", i)
			}
		case SizingModeFixedUSDT:
			if sl.FixedOrderUSDT.Value <= 0 {
				return ProfileConfig{}, fmt.Errorf("sleeves[%d]: fixed_order_usdt debe ser > 0 en modo FIXED_USDT", i)
			}
		default:
			return ProfileConfig{}, fmt.Errorf("sleeves[%d]: sizing_mode inválido '%s'", i, sl.SizingMode.Value)
		}

		for k, v := range sl.ParamOverrides {
			if err := checkForbiddenSecretKey(k); err != nil {
				return ProfileConfig{}, err
			}
			if err := checkIdentifier("param_override", k, ReParamOrFeature); err != nil {
				return ProfileConfig{}, err
			}
			if !v.Present {
				return ProfileConfig{}, fmt.Errorf("sleeves[%d].param_overrides[%s]: se esperaba valor escalar", i, k)
			}
		}
	}

	return p, nil
}

// LoadStrategyTemplate carga, valida y calcula el SHA-256 normalizado (CRLF->LF) de una plantilla de estrategia.
func LoadStrategyTemplate(path string) (StrategyTemplate, string, error) {
	var tpl StrategyTemplate
	raw, err := decodeStrictYAML(path, &tpl)
	if err != nil {
		return StrategyTemplate{}, "", err
	}
	if err := checkIdentifier("template_id", tpl.TemplateID.Value, ReTemplateID); err != nil {
		return StrategyTemplate{}, "", err
	}
	if tpl.Version < 1 {
		return StrategyTemplate{}, "", fmt.Errorf("version inválida %d: debe ser >= 1", tpl.Version)
	}
	if tpl.Direction.Value != DirectionLong && tpl.Direction.Value != DirectionShort {
		return StrategyTemplate{}, "", fmt.Errorf("direction inválida '%s': debe ser LONG o SHORT", tpl.Direction.Value)
	}

	for name, spec := range tpl.Params {
		if err := checkForbiddenSecretKey(name); err != nil {
			return StrategyTemplate{}, "", err
		}
		if err := checkIdentifier("param", name, ReParamOrFeature); err != nil {
			return StrategyTemplate{}, "", err
		}
		if _, err := parseAndValidateParamSpec(name, spec); err != nil {
			return StrategyTemplate{}, "", err
		}
	}

	if len(tpl.Features) == 0 {
		return StrategyTemplate{}, "", errors.New("plantilla debe declarar al menos 1 feature")
	}
	seenFeat := make(map[string]struct{}, len(tpl.Features))
	for i, f := range tpl.Features {
		if err := checkIdentifier(fmt.Sprintf("features[%d].id", i), f.ID.Value, ReParamOrFeature); err != nil {
			return StrategyTemplate{}, "", err
		}
		if _, dup := seenFeat[f.ID.Value]; dup {
			return StrategyTemplate{}, "", fmt.Errorf("feature id duplicado '%s'", f.ID.Value)
		}
		seenFeat[f.ID.Value] = struct{}{}
	}

	if tpl.EntryRule == nil {
		return StrategyTemplate{}, "", errors.New("entry_rule obligatorio en plantilla")
	}
	if strings.TrimSpace(tpl.Risk.FixedStopCapitalPct.Value) == "" {
		return StrategyTemplate{}, "", errors.New("risk.fixed_stop_capital_pct obligatorio (Invariante 12)")
	}
	if _, err := NormalizeRiskBasis(tpl.Risk.RiskBasis); err != nil {
		return StrategyTemplate{}, "", err
	}

	return tpl, SHA256NormalizedBytes(raw), nil
}

func parseScalarInt(node RawScalar, ctx string) (int64, error) {
	if !node.Present || node.Tag != "!!int" {
		return 0, fmt.Errorf("%s: se esperaba entero YAML (!!int), recibido tag=%s", ctx, node.Tag)
	}
	v, err := strconv.ParseInt(node.Value, 10, 64)
	if err != nil {
		return 0, fmt.Errorf("%s: entero inválido '%s': %w", ctx, node.Value, err)
	}
	return v, nil
}

func parseScalarBool(node RawScalar, ctx string) (bool, error) {
	if !node.Present || node.Tag != "!!bool" {
		return false, fmt.Errorf("%s: se esperaba booleano YAML (!!bool), recibido tag=%s", ctx, node.Tag)
	}
	v, err := strconv.ParseBool(strings.ToLower(node.Value))
	if err != nil {
		return false, fmt.Errorf("%s: booleano inválido '%s': %w", ctx, node.Value, err)
	}
	return v, nil
}

func parseScalarFixed(node RawScalar, allowNeg bool, ctx string) (int64, error) {
	if !node.Present || node.Tag != "!!str" {
		return 0, fmt.Errorf("violación contrato D2 en %s: decimal/tasa debe ser string entrecomillado (!!str), recibido tag=%s", ctx, node.Tag)
	}
	v, err := domain.ParseFixedDecimal(node.Value, allowNeg)
	if err != nil {
		return 0, fmt.Errorf("%s: %w", ctx, err)
	}
	return v, nil
}

func parseScalarTimeframe(node RawScalar, ctx string) (domain.Timeframe, error) {
	if !node.Present || node.Tag != "!!str" {
		return "", fmt.Errorf("violación contrato D2 en %s: timeframe debe ser string entrecomillado (!!str), recibido tag=%s", ctx, node.Tag)
	}
	tf, err := domain.ParseTimeframe(node.Value)
	if err != nil {
		return "", fmt.Errorf("%s: %w", ctx, err)
	}
	return tf, nil
}
