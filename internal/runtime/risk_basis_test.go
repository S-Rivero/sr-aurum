package runtime

import (
	"strings"
	"testing"

	"sr-aurum/internal/config"
	"sr-aurum/internal/engine/exits"
	"sr-aurum/pkg/domain"
)

func makeRiskBasisTestSleeve(leverage int64, basis string, slPct string) config.ResolvedSleeve {
	var rb *config.QuotedString
	if basis != "" {
		rb = &config.QuotedString{Value: basis}
	}
	venue := domain.VenueSpot
	if leverage > 1 {
		venue = domain.VenuePerp
	}
	return config.ResolvedSleeve{
		SleeveID:       "slv_rb_test",
		Venue:          venue,
		Symbol:         "BTCUSDT",
		InitialCapital: domain.NewAmount(1000),
		Leverage:       leverage,
		SizingMode:     config.SizingModePctAvailable,
		SizingRate:     domain.NewRate(1.0),
		Instrument: config.ResolvedInstrument{
			Venue:        venue,
			TickSize:     domain.NewPrice(0.01),
			LotSize:      domain.NewQty(0.0001),
			MakerFeeRate: domain.NewRate(0.0002),
			TakerFeeRate: domain.NewRate(0.0005),
		},
		Template: config.StrategyTemplate{
			TemplateID: config.QuotedString{Value: "strat_rb_test"},
			Version:    1,
			Label:      "RiskBasisTest",
			Direction:  config.QuotedString{Value: "LONG"},
			Features: []config.FeatureSpecYAML{
				{ID: config.QuotedString{Value: "close_1d"}, Kind: config.QuotedString{Value: "CLOSE"}, Timeframe: config.QuotedString{Value: "1d"}},
			},
			EntryRule: &config.RuleNode{
				Op:    config.QuotedString{Value: "gt"},
				Left:  &config.QuotedString{Value: "close_1d"},
				Right: &config.QuotedString{Value: "0"},
			},
			Risk: config.RiskConfigYAML{
				RiskBasis:             rb,
				FixedStopCapitalPct:   config.QuotedString{Value: slPct},
				TrailingActivationROI: config.QuotedString{Value: "0.08"},
				TrailingDistanceROI:   config.QuotedString{Value: "0.03"},
				RatchetSteps: []config.RatchetStepYAML{
					{TriggerCapitalROI: config.QuotedString{Value: "0.10"}, LockCapitalROI: config.QuotedString{Value: "0.05"}},
				},
				TPStages: []config.TPStageYAML{
					{
						TargetCapitalROI: config.QuotedString{Value: "0.15"},
						Reaction:         config.QuotedString{Value: ReactionClosePartialPct},
						ClosePct:         config.QuotedString{Value: "0.50"},
					},
				},
				DCALevels: []config.DCALevelYAML{
					{DropCapitalROI: config.QuotedString{Value: "0.05"}, WeightPct: config.QuotedString{Value: "0.50"}},
				},
			},
		},
		EffectiveParams: map[string]config.ResolvedParam{},
	}
}

func TestCompileSleeve_RiskBasisPricePctScalesByLeverageAndPreservesPriceStop(t *testing.T) {
	// En 2x con risk_basis="PRICE_PCT" y SL=0.10 (10% movimiento de precio):
	// debe compilar a 0.20 sobre margen (pasa D6 <= 0.30) y producir EXACTAMENTE el mismo precio de Stop que en 1x.
	slv1x := makeRiskBasisTestSleeve(1, config.RiskBasisPricePct, "0.10")
	slv2x := makeRiskBasisTestSleeve(2, config.RiskBasisPricePct, "0.10")

	cs1, err := CompileSleeve(slv1x)
	if err != nil {
		t.Fatalf("CompileSleeve 1x PRICE_PCT falló: %v", err)
	}
	cs2, err := CompileSleeve(slv2x)
	if err != nil {
		t.Fatalf("CompileSleeve 2x PRICE_PCT falló: %v", err)
	}

	if cs2.LoopBaseConfig.TrailCfg.FixedStopCapitalPct != domain.NewRate(0.20) {
		t.Fatalf("SL 2x PRICE_PCT = %s, esperado 0.20", cs2.LoopBaseConfig.TrailCfg.FixedStopCapitalPct)
	}
	if cs2.LoopBaseConfig.TrailCfg.TrailingActivationROI != domain.NewRate(0.16) {
		t.Fatalf("TrailAct 2x = %s, esperado 0.16", cs2.LoopBaseConfig.TrailCfg.TrailingActivationROI)
	}
	if cs2.LoopBaseConfig.TrailCfg.TrailingDistanceROI != domain.NewRate(0.06) {
		t.Fatalf("TrailDist 2x = %s, esperado 0.06", cs2.LoopBaseConfig.TrailCfg.TrailingDistanceROI)
	}
	if cs2.LoopBaseConfig.TrailCfg.RatchetSteps[0].TriggerCapitalROI != domain.NewRate(0.20) ||
		cs2.LoopBaseConfig.TrailCfg.RatchetSteps[0].LockCapitalROI != domain.NewRate(0.10) {
		t.Fatalf("Ratchet 2x inesperado: %+v", cs2.LoopBaseConfig.TrailCfg.RatchetSteps[0])
	}
	if cs2.LoopBaseConfig.TPStages[0].TargetCapitalROI != domain.NewRate(0.30) {
		t.Fatalf("TP 2x = %s, esperado 0.30", cs2.LoopBaseConfig.TPStages[0].TargetCapitalROI)
	}
	if cs2.LoopBaseConfig.DCALevels[0].DropCapitalROI != domain.NewRate(0.10) {
		t.Fatalf("DCA 2x = %s, esperado 0.10", cs2.LoopBaseConfig.DCALevels[0].DropCapitalROI)
	}

	// Verificar que el precio técnico de Stop Loss es idéntico en 1x y 2x (ambos -10% de precio = $90.00).
	entry := domain.NewPrice(100.0)
	tick := domain.NewPrice(0.01)
	stop1 := exits.ComputeInitialStopPrice(domain.SideLong, entry, 1, cs1.LoopBaseConfig.TrailCfg.FixedStopCapitalPct, tick)
	stop2 := exits.ComputeInitialStopPrice(domain.SideLong, entry, 2, cs2.LoopBaseConfig.TrailCfg.FixedStopCapitalPct, tick)
	if stop1 != stop2 || stop1 != domain.NewPrice(90.0) {
		t.Fatalf("precio técnico de SL difiere entre 1x (%s) y 2x (%s), esperado 90.00", stop1, stop2)
	}
}

func TestCompileSleeve_RiskBasisPricePctRespectsAgreementD6HardCap(t *testing.T) {
	// En 2x, 0.16 de movimiento de precio = 0.32 sobre margen -> debe ser rechazado por tope duro 30% Acuerdo D6.
	slv := makeRiskBasisTestSleeve(2, config.RiskBasisPricePct, "0.16")
	_, err := CompileSleeve(slv)
	if err == nil || !strings.Contains(err.Error(), "30%") {
		t.Fatalf("se esperaba rechazo por tope 30%% Acuerdo D6, recibido: %v", err)
	}
}

func TestCompileSleeve_RiskBasisRejectsInvalidValue(t *testing.T) {
	slv := makeRiskBasisTestSleeve(1, "INVALID_BASIS", "0.10")
	_, err := CompileSleeve(slv)
	if err == nil || !strings.Contains(err.Error(), "risk_basis") {
		t.Fatalf("se esperaba error de risk_basis inválido, recibido: %v", err)
	}
}
