package runtime

import (
	"testing"
	"time"

	"sr-aurum/internal/config"
)

func TestATRStopAndChandelierCompileAndZeroLookahead(t *testing.T) {
	rp := loadOfficialResolvedProfile(t)
	slv := rp.Sleeves[0]

	// Build a minimal Family A Trend-ATR 1d template in memory.
	atrID := config.QuotedString{Value: "atr_1d"}
	stopMult := config.QuotedString{Value: "$stop_atr"}
	chandMult := config.QuotedString{Value: "$chand_atr"}

	slv.Template = config.StrategyTemplate{
		TemplateID: config.QuotedString{Value: "strat_00000099"},
		Version:    1,
		Label:      "test_trend_atr_1d",
		Direction:  config.QuotedString{Value: "LONG"},
		Params: map[string]config.ParamSpec{
			"stop_atr":  {Type: config.QuotedString{Value: "decimal"}, Default: config.RawScalar{Present: true, Tag: "!!str", Value: "2.5"}, Min: config.RawScalar{Present: true, Tag: "!!str", Value: "0.5"}, Max: config.RawScalar{Present: true, Tag: "!!str", Value: "10.0"}},
			"chand_atr": {Type: config.QuotedString{Value: "decimal"}, Default: config.RawScalar{Present: true, Tag: "!!str", Value: "3.0"}, Min: config.RawScalar{Present: true, Tag: "!!str", Value: "0.5"}, Max: config.RawScalar{Present: true, Tag: "!!str", Value: "10.0"}},
		},
		Features: []config.FeatureSpecYAML{
			{ID: config.QuotedString{Value: "close_1d"}, Kind: config.QuotedString{Value: "CLOSE"}, Timeframe: config.QuotedString{Value: "1d"}},
			{ID: config.QuotedString{Value: "dc_up_1d"}, Kind: config.QuotedString{Value: "DONCHIAN_UPPER"}, Timeframe: config.QuotedString{Value: "1d"}, Period: config.RawScalar{Present: true, Tag: "!!int", Value: "10"}},
			{ID: config.QuotedString{Value: "atr_1d"}, Kind: config.QuotedString{Value: "ATR"}, Timeframe: config.QuotedString{Value: "1d"}, Period: config.RawScalar{Present: true, Tag: "!!int", Value: "14"}},
		},
		EntryRule: &config.RuleNode{
			Op:    config.QuotedString{Value: "gt"},
			Left:  &config.QuotedString{Value: "close_1d"},
			Right: &config.QuotedString{Value: "dc_up_1d"},
		},
		Risk: config.RiskConfigYAML{
			FixedStopCapitalPct:   config.QuotedString{Value: "0.25"},
			TrailingActivationROI: config.QuotedString{Value: "0"},
			TrailingDistanceROI:   config.QuotedString{Value: "0"},
			ATRFeatureID:          &atrID,
			StopATRMult:           &stopMult,
			ChandelierATRMult:     &chandMult,
		},
	}
	var err error
	slv.EffectiveParams, err = config.ResolveTemplateParams(slv.Template, nil)
	if err != nil {
		t.Fatalf("ResolveTemplateParams falló: %v", err)
	}

	// Negative check: non-ATR feature id must be rejected.
	badSlv := slv
	badID := config.QuotedString{Value: "close_1d"}
	badSlv.Template.Risk.ATRFeatureID = &badID
	if _, err := CompileSleeve(badSlv); err == nil {
		t.Fatal("CompileSleeve debía rechazar atr_feature_id que no es kind ATR")
	}

	cs, err := CompileSleeve(slv)
	if err != nil {
		t.Fatalf("CompileSleeve(ATR) falló: %v", err)
	}
	if cs.ATRFeatureName != "atr_1d" || cs.ATRTFSlot < 0 {
		t.Fatalf("ATR metadata inválida: name=%q slot=%d", cs.ATRFeatureName, cs.ATRTFSlot)
	}

	// Truncation invariance (0% lookahead) across 80 days, cutting mid-day at day 62 + 7h 11m.
	startMs := time.Date(2023, 1, 1, 0, 0, 0, 0, time.UTC).UnixMilli()
	full1m := buildMultiRegime1mCandles(startMs, 80)
	cutIdx := 62*24*60 + 7*60 + 11
	trunc1m := full1m[:cutIdx]
	cutoffTs := trunc1m[len(trunc1m)-1].Timestamp

	tlFull, err := AssembleFromBase1m(cs, full1m, nil)
	if err != nil {
		t.Fatalf("AssembleFromBase1m(full) falló: %v", err)
	}
	tlFull.Run(full1m)
	tlFull.Ledger.AssertInvariant3()

	tlTrunc, err := AssembleFromBase1m(cs, trunc1m, nil)
	if err != nil {
		t.Fatalf("AssembleFromBase1m(trunc) falló: %v", err)
	}
	tlTrunc.Run(trunc1m)
	tlTrunc.Ledger.AssertInvariant3()

	if len(tlFull.Ledger.Entries) <= 1 {
		t.Fatalf("se esperaba actividad de órdenes en test ATR, entries=%d", len(tlFull.Ledger.Entries))
	}

	var fCount, tCount int
	for _, e := range tlFull.Ledger.Entries {
		if e.Timestamp <= cutoffTs {
			fCount++
		}
	}
	for _, e := range tlTrunc.Ledger.Entries {
		if e.Timestamp <= cutoffTs {
			tCount++
		}
	}
	if fCount != tCount {
		t.Fatalf("LOOKAHEAD en ATR/Chandelier: entries full=%d vs trunc=%d", fCount, tCount)
	}
	for i := 0; i < tCount; i++ {
		if tlFull.Ledger.Entries[i] != tlTrunc.Ledger.Entries[i] {
			t.Fatalf("LOOKAHEAD entrada[%d]: full=%+v vs trunc=%+v", i, tlFull.Ledger.Entries[i], tlTrunc.Ledger.Entries[i])
		}
	}
}
