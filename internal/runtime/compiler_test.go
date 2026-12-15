package runtime

import (
	"path/filepath"
	"strings"
	"testing"
	"time"

	"sr-aurum/internal/config"
	"sr-aurum/internal/engine/exits"
	"sr-aurum/pkg/domain"
)

func loadOfficialResolvedProfile(t *testing.T) *config.ResolvedProfile {
	t.Helper()
	cfgDir := filepath.Join("..", "..", "config")
	t.Setenv("AURUM_ACTIVE_PROFILE", "")
	rp, err := config.LoadAndResolveProfile(config.LoadOptions{
		ConfigDirOverride: cfgDir,
		CallerUserID:      "usr_00000001",
		StartMs:           domain.NewTimestamp(time.Date(2024, 1, 1, 0, 0, 0, 0, time.UTC).UnixMilli()),
		EndMs:             domain.NewTimestamp(time.Date(2024, 2, 1, 0, 0, 0, 0, time.UTC).UnixMilli()),
	})
	if err != nil {
		t.Fatalf("LoadAndResolveProfile falló: %v", err)
	}
	return rp
}

func TestCompileOfficialProfileAndOverrides(t *testing.T) {
	rp := loadOfficialResolvedProfile(t)
	compiled, err := CompileProfile(rp)
	if err != nil {
		t.Fatalf("CompileProfile falló: %v", err)
	}
	if len(compiled) != 1 {
		t.Fatalf("compiled len = %d, esperado 1", len(compiled))
	}

	cs := compiled[0]
	if len(cs.ActiveTFs) != 2 || cs.ActiveTFs[0] != domain.TF1h || cs.ActiveTFs[1] != domain.TF4h {
		t.Fatalf("ActiveTFs = %v, esperado [1h, 4h]", cs.ActiveTFs)
	}
	if len(cs.FeatureSpecs) != 7 {
		t.Fatalf("FeatureSpecs len = %d, esperado 7", len(cs.FeatureSpecs))
	}
	if cs.LoopBaseConfig.SampleInterval != domain.TF1h {
		t.Fatalf("SampleInterval = %s, esperado 1h", cs.LoopBaseConfig.SampleInterval)
	}
	if cs.LoopBaseConfig.TrailCfg.FixedStopCapitalPct != domain.RateFromRaw(5_000_000) {
		t.Fatalf("FixedStopCapitalPct = %s, esperado 0.05", cs.LoopBaseConfig.TrailCfg.FixedStopCapitalPct)
	}

	// Override en memoria con los mismos valores efectivos del YAML debe producir exactamente el mismo EffectiveParamsSHA256 canónico
	csSameHash, err := CompileSleeve(rp.Sleeves[0], map[string]config.RawScalar{
		"ema_fast": {Present: true, Tag: "!!int", Value: "9"},
		"sl_pct":   {Present: true, Tag: "!!str", Value: "0.0500"},
	})
	if err != nil {
		t.Fatalf("CompileSleeve con override idéntico falló: %v", err)
	}
	if csSameHash.EffectiveParamsSHA256 != cs.EffectiveParamsSHA256 {
		t.Fatalf("EffectiveParamsSHA256 debe coincidir entre YAML y memOverride equivalente: got %s vs %s", csSameHash.EffectiveParamsSHA256, cs.EffectiveParamsSHA256)
	}

	// Override en memoria válido actualiza params, FeatureSpecs y EffectiveParamsSHA256
	csOv, err := CompileSleeve(rp.Sleeves[0], map[string]config.RawScalar{
		"ema_fast": {Present: true, Tag: "!!int", Value: "12"},
	})
	if err != nil {
		t.Fatalf("CompileSleeve con override válido falló: %v", err)
	}
	if csOv.EffectiveParams["ema_fast"].IntVal != 12 {
		t.Fatalf("override ema_fast = %d, esperado 12", csOv.EffectiveParams["ema_fast"].IntVal)
	}
	if csOv.EffectiveParamsSHA256 == cs.EffectiveParamsSHA256 {
		t.Fatal("EffectiveParamsSHA256 debía cambiar al modificar ema_fast")
	}

	// Violación de constraint ($ema_fast < $ema_slow)
	if _, err := CompileSleeve(rp.Sleeves[0], map[string]config.RawScalar{
		"ema_fast": {Present: true, Tag: "!!int", Value: "25"},
	}); err == nil || !strings.Contains(err.Error(), "restricción incumplida") {
		t.Fatalf("se esperaba rechazo por constraint ema_fast < ema_slow, err=%v", err)
	}

	// Violación de rango [min, max]
	if _, err := CompileSleeve(rp.Sleeves[0], map[string]config.RawScalar{
		"ema_fast": {Present: true, Tag: "!!int", Value: "1"},
	}); err == nil {
		t.Fatal("se esperaba rechazo por ema_fast=1 < min=2")
	}
}

func TestCompilerRejectsUnportedIndicatorsAndOperators(t *testing.T) {
	rp := loadOfficialResolvedProfile(t)
	base := rp.Sleeves[0]

	// Indicador no portado (ICHIMOKU)
	badKind := base
	badKind.Template.Features = append([]config.FeatureSpecYAML{}, base.Template.Features...)
	badKind.Template.Features[0].Kind = config.QuotedString{Value: "ICHIMOKU"}
	if _, err := CompileSleeve(badKind); err == nil || !strings.Contains(err.Error(), "ICHIMOKU") {
		t.Fatalf("se esperaba rechazo explícito para indicador ICHIMOKU, err=%v", err)
	}

	// Operador no portado (obv_rising)
	badOp := base
	badOp.Template.EntryRule = &config.RuleNode{
		Op:    config.QuotedString{Value: "obv_rising"},
		Left:  &config.QuotedString{Value: "rsi_1h"},
		Right: &config.QuotedString{Value: "50"},
	}
	if _, err := CompileSleeve(badOp); err == nil || !strings.Contains(err.Error(), "obv_rising") {
		t.Fatalf("se esperaba rechazo explícito para operador obv_rising, err=%v", err)
	}
}

func TestCompilerCrossTimeframeAndNotAndMACDValidation(t *testing.T) {
	rp := loadOfficialResolvedProfile(t)
	base := rp.Sleeves[0]

	// cross_above entre 1h (rsi_1h) y 4h (ema_fast_4h) DEBE fallar
	crossDiffTF := base
	crossDiffTF.Template.EntryRule = &config.RuleNode{
		Op:    config.QuotedString{Value: "cross_above"},
		Left:  &config.QuotedString{Value: "rsi_1h"},
		Right: &config.QuotedString{Value: "ema_fast_4h"},
	}
	if _, err := CompileSleeve(crossDiffTF); err == nil || !strings.Contains(err.Error(), "distinto timeframe") {
		t.Fatalf("se esperaba rechazo de cross_above entre 1h y 4h, err=%v", err)
	}

	// gt / lt entre 1h y 4h SÍ está permitido
	gtDiffTF := base
	gtDiffTF.Template.EntryRule = &config.RuleNode{
		Op: config.QuotedString{Value: "not"},
		Child: &config.RuleNode{
			Op:    config.QuotedString{Value: "gt"},
			Left:  &config.QuotedString{Value: "rsi_1h"},
			Right: &config.QuotedString{Value: "ema_fast_4h"},
		},
	}
	if _, err := CompileSleeve(gtDiffTF); err != nil {
		t.Fatalf("gt entre distintos timeframes dentro de not debía compilar, err=%v", err)
	}

	// not con 2 hijos falla
	badNot := base
	badNot.Template.EntryRule = &config.RuleNode{
		Op: config.QuotedString{Value: "not"},
		Children: []config.RuleNode{
			{Op: config.QuotedString{Value: "lt"}, Left: &config.QuotedString{Value: "rsi_1h"}, Right: &config.QuotedString{Value: "30"}},
			{Op: config.QuotedString{Value: "gt"}, Left: &config.QuotedString{Value: "rsi_1h"}, Right: &config.QuotedString{Value: "10"}},
		},
	}
	if _, err := CompileSleeve(badNot); err == nil {
		t.Fatal("se esperaba rechazo de not con 2 hijos")
	}

	// MACD intrínseco fast_period >= slow_period sin constraints explícitas
	badMACD := base
	badMACD.Template.Constraints = nil
	badMACD.Template.Features = []config.FeatureSpecYAML{
		{
			ID:         config.QuotedString{Value: "macd_bad"},
			Kind:       config.QuotedString{Value: "MACD_LINE"},
			Timeframe:  config.QuotedString{Value: "1h"},
			FastPeriod: config.RawScalar{Present: true, Tag: "!!int", Value: "26"},
			SlowPeriod: config.RawScalar{Present: true, Tag: "!!int", Value: "12"},
			SigPeriod:  config.RawScalar{Present: true, Tag: "!!int", Value: "9"},
		},
	}
	badMACD.Template.EntryRule = &config.RuleNode{
		Op:    config.QuotedString{Value: "gt"},
		Left:  &config.QuotedString{Value: "macd_bad"},
		Right: &config.QuotedString{Value: "0"},
	}
	if _, err := CompileSleeve(badMACD); err == nil || !strings.Contains(err.Error(), "fast_period") {
		t.Fatalf("se esperaba rechazo de MACD con fast_period >= slow_period, err=%v", err)
	}
}

func TestCompilerRiskD6AndExitsValidation(t *testing.T) {
	rp := loadOfficialResolvedProfile(t)
	base := rp.Sleeves[0]

	// 1. SL == 0 rechazado (Invariante 12)
	noSL := base
	noSL.Template.Risk.FixedStopCapitalPct = config.QuotedString{Value: "0"}
	if _, err := CompileSleeve(noSL); err == nil {
		t.Fatal("se esperaba rechazo por SL = 0")
	}

	// 2. Leverage == 1 permite SL = 0.50 (D6)
	spot50SL := base
	spot50SL.Leverage = 1
	spot50SL.Template.Risk.FixedStopCapitalPct = config.QuotedString{Value: "0.50"}
	cs, err := CompileSleeve(spot50SL)
	if err != nil {
		t.Fatalf("en 1x debía permitir SL=0.50, err=%v", err)
	}
	if cs.LoopBaseConfig.TrailCfg.FixedStopCapitalPct != domain.RateFromRaw(50_000_000) {
		t.Fatalf("SL inesperado: %s", cs.LoopBaseConfig.TrailCfg.FixedStopCapitalPct)
	}

	// 3. Leverage == 1 con SL = 1.00 rechazado (D6)
	spot100SL := base
	spot100SL.Leverage = 1
	spot100SL.Template.Risk.FixedStopCapitalPct = config.QuotedString{Value: "1.00"}
	if _, err := CompileSleeve(spot100SL); err == nil {
		t.Fatal("en 1x debía rechazar SL >= 1.00")
	}

	// 4. Leverage > 1 con SL > 0.30 rechazado (D6)
	perp35SL := base
	perp35SL.Leverage = 5
	perp35SL.Template.Risk.FixedStopCapitalPct = config.QuotedString{Value: "0.35"}
	if _, err := CompileSleeve(perp35SL); err == nil {
		t.Fatal("en 5x debía rechazar SL > 0.30")
	}

	// 5. Leverage > 1 con SL == 0.30 permitido
	perp30SL := base
	perp30SL.Leverage = 5
	perp30SL.Template.Risk.FixedStopCapitalPct = config.QuotedString{Value: "0.30"}
	if _, err := CompileSleeve(perp30SL); err != nil {
		t.Fatalf("en 5x debía permitir SL == 0.30, err=%v", err)
	}

	// 6. TP stages no crecientes rechazados
	badTP := base
	badTP.Template.Risk.TPStages = []config.TPStageYAML{
		{TargetCapitalROI: config.QuotedString{Value: "0.20"}, Reaction: config.QuotedString{Value: "CLOSE_PARTIAL_PCT"}, ClosePct: config.QuotedString{Value: "0.50"}},
		{TargetCapitalROI: config.QuotedString{Value: "0.10"}, Reaction: config.QuotedString{Value: "CLOSE_100_PCT"}, ClosePct: config.QuotedString{Value: "1.0"}},
	}
	if _, err := CompileSleeve(badTP); err == nil {
		t.Fatal("se esperaba rechazo por tp_stages no crecientes")
	}

	// 7. DCA levels no crecientes rechazados en compile-time
	badDCAOrder := base
	badDCAOrder.Template.Risk.DCALevels = []config.DCALevelYAML{
		{DropCapitalROI: config.QuotedString{Value: "0.10"}, WeightPct: config.QuotedString{Value: "0.50"}},
		{DropCapitalROI: config.QuotedString{Value: "0.05"}, WeightPct: config.QuotedString{Value: "0.50"}},
	}
	if _, err := CompileSleeve(badDCAOrder); err == nil || !strings.Contains(err.Error(), "estrictamente creciente") {
		t.Fatalf("se esperaba rechazo por dca_levels no crecientes, err=%v", err)
	}

	// 8. DCA ladder que supera el precio de liquidación aislado en futuros rechazada en compile-time (ValidateDCALadder)
	badDCALiq := base
	badDCALiq.Venue = domain.VenuePerp
	badDCALiq.Leverage = 10
	badDCALiq.Template.Risk.DCALevels = []config.DCALevelYAML{
		{DropCapitalROI: config.QuotedString{Value: "0.10"}, WeightPct: config.QuotedString{Value: "0.50"}},
		{DropCapitalROI: config.QuotedString{Value: "1.50"}, WeightPct: config.QuotedString{Value: "0.50"}},
	}
	if _, err := CompileSleeve(badDCALiq); err == nil || !strings.Contains(err.Error(), "ValidateDCALadder") {
		t.Fatalf("se esperaba rechazo de escalera DCA post-liquidación en compile-time, err=%v", err)
	}

	// 9. Ratchet válido + DCA válido compilan correctamente
	goodRisk := base
	goodRisk.Template.Risk.RatchetSteps = []config.RatchetStepYAML{
		{TriggerCapitalROI: config.QuotedString{Value: "0.20"}, LockCapitalROI: config.QuotedString{Value: "0.05"}},
	}
	goodRisk.Template.Risk.DCALevels = []config.DCALevelYAML{
		{DropCapitalROI: config.QuotedString{Value: "0.05"}, WeightPct: config.QuotedString{Value: "0.50"}},
	}
	csGood, err := CompileSleeve(goodRisk)
	if err != nil {
		t.Fatalf("ratchet/dca válidos fallaron: %v", err)
	}
	if len(csGood.LoopBaseConfig.TrailCfg.RatchetSteps) != 1 || len(csGood.LoopBaseConfig.DCALevels) != 1 {
		t.Fatal("ratchet o DCA no fueron compilados en LoopBaseConfig")
	}
	if csGood.LoopBaseConfig.TPStages[0].Reaction != exits.ReactionClose100Pct {
		t.Fatalf("Reaction inesperada: %v", csGood.LoopBaseConfig.TPStages[0].Reaction)
	}
}
