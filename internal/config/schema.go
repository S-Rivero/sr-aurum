package config

import (
	"fmt"
	"regexp"
	"strings"
	"time"

	"gopkg.in/yaml.v3"

	"sr-aurum/pkg/domain"
)

// Expresiones regulares estrictas ASCII para validar identificadores tipados y prevenir path traversal (D4).
var (
	ReUserID         = regexp.MustCompile(`^usr_[0-9a-f]{8}$`)
	ReProfileID      = regexp.MustCompile(`^prof_[0-9a-f]{8}$`)
	ReProfileRef     = regexp.MustCompile(`^usr_[0-9a-f]{8}/prof_[0-9a-f]{8}$`)
	ReAccountID      = regexp.MustCompile(`^acct_[0-9a-f]{8}$`)
	ReSleeveID       = regexp.MustCompile(`^slv_[0-9a-f]{8}$`)
	ReCredentialRef  = regexp.MustCompile(`^cred_[0-9a-f]{8}$`)
	ReTemplateID     = regexp.MustCompile(`^strat_[0-9a-f]{8}$`)
	ReTemplateIDVer  = regexp.MustCompile(`^strat_[0-9a-f]{8}@v[1-9][0-9]*$`)
	ReTemplateRef    = regexp.MustCompile(`^(shared|users/usr_[0-9a-f]{8})/strat_[0-9a-f]{8}@v[1-9][0-9]*$`)
	ReSweepID        = regexp.MustCompile(`^swp_[0-9a-f]{8}$`)
	ReParamOrFeature = regexp.MustCompile(`^[a-z][a-z0-9_]{1,62}$`)
)

// forbiddenSecretKeys lists sensitive key names that must never appear in YAML configs (Invariant 10).
var forbiddenSecretKeys = map[string]struct{}{
	"api_key":     {},
	"api_secret":  {},
	"secret":      {},
	"private_key": {},
	"passphrase":  {},
	"token":       {},
}

// QuotedString representa una cadena YAML que debe estar declarada explícitamente con tag !!str (Acuerdo D2).
type QuotedString struct {
	Value string
}

// UnmarshalYAML valida que el nodo escalar YAML tenga tag !!str y almacena su texto literal.
func (q *QuotedString) UnmarshalYAML(value *yaml.Node) error {
	if value.Kind != yaml.ScalarNode || value.Tag != "!!str" {
		return fmt.Errorf("violación contrato D2 en línea %d: se esperaba string entrecomillado (!!str), recibido kind=%d tag=%s", value.Line, value.Kind, value.Tag)
	}
	q.Value = value.Value
	return nil
}

// QuotedPrice representa un precio YAML entrecomillado (!!str) parseado a punto fijo 1e-8 sin float64.
type QuotedPrice struct {
	Value domain.Price
	Raw   string
}

// UnmarshalYAML valida el tag !!str y parsea el precio mediante aritmética entera exacta en pkg/domain.
func (q *QuotedPrice) UnmarshalYAML(value *yaml.Node) error {
	if value.Kind != yaml.ScalarNode || value.Tag != "!!str" {
		return fmt.Errorf("violación contrato D2 en línea %d: precio debe ser string entrecomillado (!!str), recibido tag=%s", value.Line, value.Tag)
	}
	p, err := domain.ParsePrice(value.Value)
	if err != nil {
		return fmt.Errorf("línea %d: %w", value.Line, err)
	}
	q.Value = p
	q.Raw = value.Value
	return nil
}

// QuotedQty representa una cantidad YAML entrecomillada (!!str) parseada a punto fijo 1e-8 sin float64.
type QuotedQty struct {
	Value domain.Qty
	Raw   string
}

// UnmarshalYAML valida el tag !!str y parsea la cantidad mediante aritmética entera exacta en pkg/domain.
func (q *QuotedQty) UnmarshalYAML(value *yaml.Node) error {
	if value.Kind != yaml.ScalarNode || value.Tag != "!!str" {
		return fmt.Errorf("violación contrato D2 en línea %d: cantidad debe ser string entrecomillado (!!str), recibido tag=%s", value.Line, value.Tag)
	}
	qty, err := domain.ParseQty(value.Value)
	if err != nil {
		return fmt.Errorf("línea %d: %w", value.Line, err)
	}
	q.Value = qty
	q.Raw = value.Value
	return nil
}

// QuotedAmount representa un monto monetario YAML entrecomillado (!!str) parseado a punto fijo 1e-8 sin float64.
type QuotedAmount struct {
	Value domain.Amount
	Raw   string
}

// UnmarshalYAML valida el tag !!str y parsea el monto mediante aritmética entera exacta en pkg/domain.
func (q *QuotedAmount) UnmarshalYAML(value *yaml.Node) error {
	if value.Kind != yaml.ScalarNode || value.Tag != "!!str" {
		return fmt.Errorf("violación contrato D2 en línea %d: monto debe ser string entrecomillado (!!str), recibido tag=%s", value.Line, value.Tag)
	}
	amt, err := domain.ParseAmount(value.Value)
	if err != nil {
		return fmt.Errorf("línea %d: %w", value.Line, err)
	}
	q.Value = amt
	q.Raw = value.Value
	return nil
}

// QuotedRate representa una tasa o ratio YAML entrecomillado (!!str) parseado a punto fijo 1e-8 sin float64.
type QuotedRate struct {
	Value domain.Rate
	Raw   string
}

// UnmarshalYAML valida el tag !!str y parsea la tasa mediante aritmética entera exacta en pkg/domain.
func (q *QuotedRate) UnmarshalYAML(value *yaml.Node) error {
	if value.Kind != yaml.ScalarNode || value.Tag != "!!str" {
		return fmt.Errorf("violación contrato D2 en línea %d: tasa debe ser string entrecomillado (!!str), recibido tag=%s", value.Line, value.Tag)
	}
	r, err := domain.ParseRate(value.Value)
	if err != nil {
		return fmt.Errorf("línea %d: %w", value.Line, err)
	}
	q.Value = r
	q.Raw = value.Value
	return nil
}

// QuotedTimestamp representa una fecha RFC3339 UTC entrecomillada con sufijo Z obligatorio.
type QuotedTimestamp struct {
	Ms  domain.Timestamp
	Raw string
}

// UnmarshalYAML valida tag !!str y formato RFC3339 UTC terminado en 'Z'.
func (q *QuotedTimestamp) UnmarshalYAML(value *yaml.Node) error {
	if value.Kind != yaml.ScalarNode || value.Tag != "!!str" {
		return fmt.Errorf("violación contrato D2 en línea %d: timestamp debe ser string entrecomillado (!!str), recibido tag=%s", value.Line, value.Tag)
	}
	ts, err := parseStrictZonedRFC3339(value.Value)
	if err != nil {
		return fmt.Errorf("línea %d: %w", value.Line, err)
	}
	q.Ms = ts
	q.Raw = value.Value
	return nil
}

// ZonedTimestamp representa un timestamp RFC3339 UTC con sufijo Z obligatorio (acepta !!str o !!timestamp en known_gaps.yaml).
type ZonedTimestamp struct {
	Ms  domain.Timestamp
	Raw string
}

// UnmarshalYAML valida formato RFC3339 UTC terminado en 'Z' tanto para !!str como para !!timestamp.
func (z *ZonedTimestamp) UnmarshalYAML(value *yaml.Node) error {
	if value.Kind != yaml.ScalarNode || (value.Tag != "!!str" && value.Tag != "!!timestamp") {
		return fmt.Errorf("línea %d: timestamp inválido (tag=%s)", value.Line, value.Tag)
	}
	ts, err := parseStrictZonedRFC3339(value.Value)
	if err != nil {
		return fmt.Errorf("línea %d: %w", value.Line, err)
	}
	z.Ms = ts
	z.Raw = value.Value
	return nil
}

// CalendarDate representa una fecha calendario YYYY-MM-DD (acepta !!str o !!timestamp en universe.yaml).
type CalendarDate struct {
	Raw string
}

// UnmarshalYAML valida formato de fecha YYYY-MM-DD.
func (c *CalendarDate) UnmarshalYAML(value *yaml.Node) error {
	if value.Kind != yaml.ScalarNode || (value.Tag != "!!str" && value.Tag != "!!timestamp") {
		return fmt.Errorf("línea %d: fecha inválida (tag=%s)", value.Line, value.Tag)
	}
	if _, err := time.Parse("2006-01-02", value.Value); err != nil {
		return fmt.Errorf("línea %d: fecha '%s' no cumple YYYY-MM-DD: %w", value.Line, value.Value, err)
	}
	c.Raw = value.Value
	return nil
}

func parseStrictZonedRFC3339(raw string) (domain.Timestamp, error) {
	if !strings.HasSuffix(raw, "Z") {
		return 0, fmt.Errorf("timestamp UTC inválido '%s': sufijo 'Z' obligatorio", raw)
	}
	t, err := time.Parse(time.RFC3339, raw)
	if err != nil {
		return 0, fmt.Errorf("timestamp RFC3339 inválido '%s': %w", raw, err)
	}
	return domain.NewTimestamp(t.UTC().UnixMilli()), nil
}

// ActiveConfig representa el contenido de config/active_config.yaml.
type ActiveConfig struct {
	ActiveProfile QuotedString `yaml:"active_profile"`
}

// TrailingSpecYAML modela los límites de trailing stop permitidos por el exchange para un instrumento.
type TrailingSpecYAML struct {
	Step    QuotedRate `yaml:"step"`
	Minimum QuotedRate `yaml:"minimum"`
	Maximum QuotedRate `yaml:"maximum"`
}

// MarginBracketYAML representa un tramo de margen y apalancamiento máximo de USD-M Perp.
type MarginBracketYAML struct {
	NotionalCap QuotedAmount `yaml:"notional_cap"`
	MMR         QuotedRate   `yaml:"mmr"`
	MaintAmount QuotedAmount `yaml:"maint_amount"`
	MaxLeverage int64        `yaml:"max_leverage"`
}

// InstrumentEntry representa un tramo histórico de especificación para un (venue, symbol) en instruments.yaml.
type InstrumentEntry struct {
	Venue          string              `yaml:"venue"`
	Symbol         string              `yaml:"symbol"`
	Base           string              `yaml:"base"`
	Quote          string              `yaml:"quote"`
	Group          string              `yaml:"group"`
	TickSize       QuotedPrice         `yaml:"tick_size"`
	LotSize        QuotedQty           `yaml:"lot_size"`
	MinQty         QuotedQty           `yaml:"min_qty"`
	MinNotional    QuotedAmount        `yaml:"min_notional"`
	Trailing       TrailingSpecYAML    `yaml:"trailing"`
	ValidFrom      QuotedTimestamp     `yaml:"valid_from"`
	ValidTo        *QuotedTimestamp    `yaml:"valid_to"`
	Source         string              `yaml:"source"`
	BracketsSource string              `yaml:"brackets_source"`
	Brackets       []MarginBracketYAML `yaml:"brackets"`
}

// InstrumentsCatalog representa el archivo config/system/instruments.yaml.
type InstrumentsCatalog struct {
	Name        string            `yaml:"name"`
	Declares    []string          `yaml:"declares"`
	Instruments []InstrumentEntry `yaml:"instruments"`
}

// VenueFeeSpecYAML modela las comisiones y slippage base por venue dentro de un tier en fee_tiers.yaml.
type VenueFeeSpecYAML struct {
	MakerFeeRate    QuotedRate `yaml:"maker_fee_rate"`
	TakerFeeRate    QuotedRate `yaml:"taker_fee_rate"`
	SlippageBps     int64      `yaml:"slippage_bps"`
	FeePayFactorBps int64      `yaml:"fee_pay_factor_bps"`
}

// FeeOverrideYAML modela una excepción por (venue, symbol) sobre un tier en fee_tiers.yaml.
type FeeOverrideYAML struct {
	Venue           string      `yaml:"venue"`
	Symbol          string      `yaml:"symbol"`
	MakerFeeRate    *QuotedRate `yaml:"maker_fee_rate"`
	TakerFeeRate    *QuotedRate `yaml:"taker_fee_rate"`
	SlippageBps     *int64      `yaml:"slippage_bps"`
	FeePayFactorBps *int64      `yaml:"fee_pay_factor_bps"`
}

// FeeTierEntry modela un escenario o tier completo de tarifas en fee_tiers.yaml.
type FeeTierEntry struct {
	AsOf      QuotedString                `yaml:"as_of"`
	Source    string                      `yaml:"source"`
	Venues    map[string]VenueFeeSpecYAML `yaml:"venues"`
	Overrides []FeeOverrideYAML           `yaml:"overrides"`
}

// FeeTiersCatalog representa el archivo config/system/fee_tiers.yaml.
type FeeTiersCatalog struct {
	Tiers map[string]FeeTierEntry `yaml:"tiers"`
}

// KnownGapYAML representa una entrada cruda del archivo config/system/known_gaps.yaml.
type KnownGapYAML struct {
	Venue  *string        `yaml:"venue"`
	Symbol *string        `yaml:"symbol"`
	Start  ZonedTimestamp `yaml:"start"`
	End    ZonedTimestamp `yaml:"end"`
	Reason string         `yaml:"reason"`
}

// KnownGapsFile representa el archivo config/system/known_gaps.yaml.
type KnownGapsFile struct {
	Gaps []KnownGapYAML `yaml:"gaps"`
}

// UniverseSeriesYAML representa una serie histórica configurada en config/system/universe.yaml.
type UniverseSeriesYAML struct {
	Venue  string        `yaml:"venue"`
	Symbol string        `yaml:"symbol"`
	Since  CalendarDate  `yaml:"since"`
	Until  *CalendarDate `yaml:"until"`
	Note   string        `yaml:"note"`
}

// UniverseFile representa el archivo config/system/universe.yaml.
type UniverseFile struct {
	Series []UniverseSeriesYAML `yaml:"series"`
}

// ParamSpec define un parámetro tipado y acotado dentro de una plantilla de estrategia.
type ParamSpec struct {
	Type    QuotedString `yaml:"type"`
	Default RawScalar    `yaml:"default"`
	Min     RawScalar    `yaml:"min"`
	Max     RawScalar    `yaml:"max"`
}

// ConstraintSpec define una restricción relacional entre parámetros de una plantilla (ej. $ema_fast < $ema_slow).
type ConstraintSpec struct {
	Left  QuotedString `yaml:"left"`
	Op    QuotedString `yaml:"op"`
	Right QuotedString `yaml:"right"`
}

// FeatureSpecYAML define una feature declarada en una plantilla de estrategia (con parámetros literales o $param).
type FeatureSpecYAML struct {
	ID           QuotedString `yaml:"id"`
	Kind         QuotedString `yaml:"kind"`
	Timeframe    QuotedString `yaml:"timeframe"`
	Period       RawScalar    `yaml:"period"`
	StochKSlow   RawScalar    `yaml:"stoch_k_slow"`
	StochDPeriod RawScalar    `yaml:"stoch_d_period"`
	FastPeriod   RawScalar    `yaml:"fast_period"`
	SlowPeriod   RawScalar    `yaml:"slow_period"`
	SigPeriod    RawScalar    `yaml:"sig_period"`
	Mult         RawScalar    `yaml:"mult"`
	Step         RawScalar    `yaml:"step"`
	MaxStep      RawScalar    `yaml:"max_step"`
}

// RuleNode representa un nodo del árbol AST booleano (entry_rule / exit_rule) en una plantilla YAML.
type RuleNode struct {
	Op       QuotedString  `yaml:"op"`
	Children []RuleNode    `yaml:"children"`
	Child    *RuleNode     `yaml:"child"`
	Left     *QuotedString `yaml:"left"`
	Right    *QuotedString `yaml:"right"`
}

// RatchetStepYAML modela un escalón de trinquete en la sección risk de una plantilla.
type RatchetStepYAML struct {
	TriggerCapitalROI QuotedString `yaml:"trigger_capital_roi"`
	LockCapitalROI    QuotedString `yaml:"lock_capital_roi"`
}

// TPStageYAML modela un escalón de Take Profit parcial o total en la sección risk de una plantilla.
type TPStageYAML struct {
	TargetCapitalROI QuotedString `yaml:"target_capital_roi"`
	Reaction         QuotedString `yaml:"reaction"`
	ClosePct         QuotedString `yaml:"close_pct"`
	MoveToBreakeven  bool         `yaml:"move_to_breakeven"`
}

// DCALevelYAML modela un escalón de compra DCA en la sección risk de una plantilla.
type DCALevelYAML struct {
	DropCapitalROI QuotedString `yaml:"drop_capital_roi"`
	WeightPct      QuotedString `yaml:"weight_pct"`
}

// Modos válidos para risk_basis en plantillas de estrategia (por defecto CAPITAL_ROI sobre margen).
const (
	RiskBasisCapitalROI = "CAPITAL_ROI"
	RiskBasisPricePct   = "PRICE_PCT"
)

// NormalizeRiskBasis valida y normaliza risk_basis aceptando nil/vacío (default CAPITAL_ROI), CAPITAL_ROI o PRICE_PCT.
func NormalizeRiskBasis(rb *QuotedString) (string, error) {
	if rb == nil || strings.TrimSpace(rb.Value) == "" {
		return RiskBasisCapitalROI, nil
	}
	v := strings.ToUpper(strings.TrimSpace(rb.Value))
	switch v {
	case RiskBasisCapitalROI, RiskBasisPricePct:
		return v, nil
	default:
		return "", fmt.Errorf("risk.risk_basis inválido '%s' (valores permitidos: %s, %s)", rb.Value, RiskBasisCapitalROI, RiskBasisPricePct)
	}
}

// RiskConfigYAML agrupa la configuración de Stop Loss, trailing, ratchet, TP, DCA y salidas adaptativas por ATR.
type RiskConfigYAML struct {
	RiskBasis             *QuotedString     `yaml:"risk_basis,omitempty"`
	FixedStopCapitalPct   QuotedString      `yaml:"fixed_stop_capital_pct"`
	TrailingActivationROI QuotedString      `yaml:"trailing_activation_roi"`
	TrailingDistanceROI   QuotedString      `yaml:"trailing_distance_roi"`
	ATRFeatureID          *QuotedString     `yaml:"atr_feature_id,omitempty"`
	StopATRMult           *QuotedString     `yaml:"stop_atr_mult,omitempty"`
	ChandelierATRMult     *QuotedString     `yaml:"chandelier_atr_mult,omitempty"`
	RatchetSteps          []RatchetStepYAML `yaml:"ratchet_steps"`
	TPStages              []TPStageYAML     `yaml:"tp_stages"`
	DCALevels             []DCALevelYAML    `yaml:"dca_levels"`
}

// StrategyTemplate representa el esquema completo de una plantilla inmutable versionada de estrategia.
type StrategyTemplate struct {
	TemplateID  QuotedString         `yaml:"template_id"`
	Version     int                  `yaml:"version"`
	Label       string               `yaml:"label"`
	Description string               `yaml:"description"`
	Direction   QuotedString         `yaml:"direction"`
	Params      map[string]ParamSpec `yaml:"params"`
	Constraints []ConstraintSpec     `yaml:"constraints"`
	Features    []FeatureSpecYAML    `yaml:"features"`
	EntryRule   *RuleNode            `yaml:"entry_rule"`
	ExitRule    *RuleNode            `yaml:"exit_rule"`
	Risk        RiskConfigYAML       `yaml:"risk"`
}

// SleeveConfigYAML representa la configuración de un sleeve aislado dentro de un perfil de usuario.
type SleeveConfigYAML struct {
	SleeveID       QuotedString         `yaml:"sleeve_id"`
	Label          string               `yaml:"label"`
	Venue          QuotedString         `yaml:"venue"`
	Symbol         QuotedString         `yaml:"symbol"`
	TemplateRef    QuotedString         `yaml:"template_ref"`
	InitialCapital QuotedAmount         `yaml:"initial_capital"`
	Leverage       int64                `yaml:"leverage"`
	SizingMode     QuotedString         `yaml:"sizing_mode"`
	SizingRate     QuotedRate           `yaml:"sizing_rate"`
	FixedOrderUSDT QuotedAmount         `yaml:"fixed_order_usdt"`
	ParamOverrides map[string]RawScalar `yaml:"param_overrides"`
}

// ProfileConfig representa el esquema completo de un perfil de usuario/cuenta (Nivel 3).
type ProfileConfig struct {
	UserID          QuotedString       `yaml:"user_id"`
	ProfileID       QuotedString       `yaml:"profile_id"`
	AccountID       QuotedString       `yaml:"account_id"`
	Label           string             `yaml:"label"`
	CredentialRef   QuotedString       `yaml:"credential_ref"`
	FeeTier         QuotedString       `yaml:"fee_tier"`
	SampleInterval  QuotedString       `yaml:"sample_interval"`
	PessimisticMode bool               `yaml:"pessimistic_mode"`
	Sleeves         []SleeveConfigYAML `yaml:"sleeves"`
}

// RawScalar representa un valor escalar YAML preservando su tag original (!!str, !!int, !!bool).
type RawScalar struct {
	Present bool
	Tag     string
	Value   string
	Line    int
}

// UnmarshalYAML captura cualquier nodo escalar YAML preservando su tag y contenido literal.
func (r *RawScalar) UnmarshalYAML(value *yaml.Node) error {
	if value.Kind != yaml.ScalarNode {
		return fmt.Errorf("línea %d: se esperaba valor escalar YAML, recibido kind=%d", value.Line, value.Kind)
	}
	r.Present = true
	r.Tag = value.Tag
	r.Value = value.Value
	r.Line = value.Line
	return nil
}

// HoldoutConfig representa el sello inmutable de configuración de holdout (config/research/holdout.yaml, Invariante 8).
type HoldoutConfig struct {
	Cutoff    QuotedTimestamp `yaml:"cutoff"`
	AppliesTo QuotedString    `yaml:"applies_to"`
}

// SweepParamKind identifica la forma sintáctica declarada para un parámetro en params: del sweep YAML.
type SweepParamKind uint8

// Formas sintácticas inequívocas admitidas por SweepParamSpecYAML (fijo, lista explícita o rango struct).
const (
	SweepParamFixed SweepParamKind = iota + 1
	SweepParamList
	SweepParamRange
)

// SweepParamRangeYAML define un rango paramétrico cerrado {min, max, step} expandido en aritmética entera/1e-8 sin float64.
type SweepParamRangeYAML struct {
	Min  RawScalar `yaml:"min"`
	Max  RawScalar `yaml:"max"`
	Step RawScalar `yaml:"step"`
}

// SweepParamSpecYAML modela una entrada en params: del YAML de sweep (escalar fijo, secuencia o mapa {min,max,step}).
type SweepParamSpecYAML struct {
	Kind  SweepParamKind
	Fixed RawScalar
	List  []RawScalar
	Range SweepParamRangeYAML
	Line  int
}

// UnmarshalYAML inspecciona value.Kind para decodificar estrictamente un escalar fijo, una lista o un rango {min,max,step}.
func (s *SweepParamSpecYAML) UnmarshalYAML(value *yaml.Node) error {
	s.Line = value.Line
	switch value.Kind {
	case yaml.ScalarNode:
		var raw RawScalar
		if err := raw.UnmarshalYAML(value); err != nil {
			return err
		}
		s.Kind = SweepParamFixed
		s.Fixed = raw
		return nil

	case yaml.SequenceNode:
		if len(value.Content) == 0 {
			return fmt.Errorf("línea %d: lista de valores en params: no puede estar vacía", value.Line)
		}
		list := make([]RawScalar, len(value.Content))
		for i, elem := range value.Content {
			if err := list[i].UnmarshalYAML(elem); err != nil {
				return fmt.Errorf("línea %d: elemento [%d] inválido en lista de params: %w", value.Line, i, err)
			}
		}
		s.Kind = SweepParamList
		s.List = list
		return nil

	case yaml.MappingNode:
		if len(value.Content)%2 != 0 {
			return fmt.Errorf("línea %d: rango struct malformado en params", value.Line)
		}
		var rng SweepParamRangeYAML
		seen := make(map[string]bool, 3)
		for i := 0; i < len(value.Content); i += 2 {
			kNode := value.Content[i]
			vNode := value.Content[i+1]
			if kNode.Kind != yaml.ScalarNode {
				return fmt.Errorf("línea %d: clave de rango no escalar", kNode.Line)
			}
			key := kNode.Value
			if seen[key] {
				return fmt.Errorf("línea %d: clave duplicada '%s' en rango de params", kNode.Line, key)
			}
			seen[key] = true
			switch key {
			case "min":
				if err := rng.Min.UnmarshalYAML(vNode); err != nil {
					return fmt.Errorf("rango.min: %w", err)
				}
			case "max":
				if err := rng.Max.UnmarshalYAML(vNode); err != nil {
					return fmt.Errorf("rango.max: %w", err)
				}
			case "step":
				if err := rng.Step.UnmarshalYAML(vNode); err != nil {
					return fmt.Errorf("rango.step: %w", err)
				}
			default:
				return fmt.Errorf("línea %d: clave desconocida '%s' en rango de params (solo se permiten min, max, step)", kNode.Line, key)
			}
		}
		if !rng.Min.Present || !rng.Max.Present || !rng.Step.Present {
			return fmt.Errorf("línea %d: rango de params requiere obligatoriamente las claves min, max y step", value.Line)
		}
		s.Kind = SweepParamRange
		s.Range = rng
		return nil

	default:
		return fmt.Errorf("línea %d: tipo YAML no soportado en params (kind=%d)", value.Line, value.Kind)
	}
}

// SweepExecutionYAML agrupa la configuración de concurrencia y límites de memoria del sweep.
type SweepExecutionYAML struct {
	Workers           int `yaml:"workers"`
	FeatureCacheMaxMB int `yaml:"feature_cache_max_mb"`
	InitialLedgerCap  int `yaml:"initial_ledger_cap"`
}

// SweepWindowYAML define el modo de partición temporal (WFO/IS_PERIODS), fechas límite y warmup del sweep.
type SweepWindowYAML struct {
	Mode       QuotedString    `yaml:"mode"`
	Start      QuotedTimestamp `yaml:"start"`
	End        QuotedTimestamp `yaml:"end"`
	WarmupDays int             `yaml:"warmup_days"`
	PeriodDays int             `yaml:"period_days"`
	FixedISEnd QuotedString    `yaml:"fixed_is_end"`
	TrainDays  int             `yaml:"train_days"`
	TestDays   int             `yaml:"test_days"`
	StepDays   int             `yaml:"step_days"`
}

// SweepFilterYAML modela un filtro relacional exacto evaluado sobre parámetros del sweep en punto fijo 1e-8.
type SweepFilterYAML struct {
	Left    QuotedString `yaml:"left"`
	Op      QuotedString `yaml:"op"`
	Right   QuotedString `yaml:"right"`
	Factor  RawScalar    `yaml:"factor"`
	MinDiff RawScalar    `yaml:"min_diff"`
}

// SweepPlateauYAML agrupa los parámetros de evaluación de meseta (Invariante 7), clasificación de régimen y perfil operativo.
type SweepPlateauYAML struct {
	TargetMetric            QuotedString `yaml:"target_metric"`
	MinTrades               int          `yaml:"min_trades"`
	LowFreqMaxTradesPerYear int          `yaml:"low_freq_max_trades_per_year"`
	MaxDDLimit              QuotedRate   `yaml:"max_dd_limit"`
	PlateauFraction         QuotedRate   `yaml:"plateau_fraction"`
	RejectCorners           bool         `yaml:"reject_corners"`
	BullCAGRThreshold       QuotedRate   `yaml:"bull_cagr_threshold"`
	BearCAGRThreshold       QuotedRate   `yaml:"bear_cagr_threshold"`
}

// SweepConfigYAML representa el esquema completo de un archivo de configuración de sweep (config/research/sweeps/swp_*.yaml).
type SweepConfigYAML struct {
	SweepID               QuotedString                  `yaml:"sweep_id"`
	Label                 string                        `yaml:"label"`
	ProfileRef            QuotedString                  `yaml:"profile_ref"`
	SleeveID              QuotedString                  `yaml:"sleeve_id"`
	MaxCombinations       int64                         `yaml:"max_combinations"`
	OnConstraintViolation QuotedString                  `yaml:"on_constraint_violation"`
	Execution             SweepExecutionYAML            `yaml:"execution"`
	Window                SweepWindowYAML               `yaml:"window"`
	Params                map[string]SweepParamSpecYAML `yaml:"params"`
	Filters               []SweepFilterYAML             `yaml:"filters"`
	Plateau               SweepPlateauYAML              `yaml:"plateau"`
}
