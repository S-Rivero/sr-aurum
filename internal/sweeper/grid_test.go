package sweeper

import (
	"os"
	"path/filepath"
	"reflect"
	"strings"
	"testing"
	"time"

	"sr-aurum/internal/config"
	"sr-aurum/pkg/domain"
)

func copyConfigTree(t *testing.T) (config.Paths, string) {
	t.Helper()
	src := filepath.Join("..", "..", "config")
	tmp := t.TempDir()
	dstCfg := filepath.Join(tmp, "config")
	dstData := filepath.Join(tmp, "data") // intencionalmente vacío: sin market.db

	err := filepath.Walk(src, func(path string, info os.FileInfo, err error) error {
		if err != nil {
			return err
		}
		rel, err := filepath.Rel(src, path)
		if err != nil {
			return err
		}
		target := filepath.Join(dstCfg, rel)
		if info.IsDir() {
			return os.MkdirAll(target, 0o755)
		}
		data, err := os.ReadFile(path)
		if err != nil {
			return err
		}
		return os.WriteFile(target, data, 0o644)
	})
	if err != nil {
		t.Fatalf("error copiando config/ de prueba: %v", err)
	}
	return config.Paths{ConfigDir: dstCfg, DataDir: dstData}, tmp
}

func loadOfficialResolvedSleeve(t *testing.T, venue domain.VenueType, maxLeverage int64) config.ResolvedSleeve {
	t.Helper()
	paths, _ := copyConfigTree(t)
	rp, err := config.LoadAndResolveProfile(config.LoadOptions{
		CallerUserID:      "usr_00000001",
		ConfigDirOverride: paths.ConfigDir,
		StartMs:           domain.NewTimestamp(time.Date(2018, 1, 1, 0, 0, 0, 0, time.UTC).UnixMilli()),
		EndMs:             domain.NewTimestamp(time.Date(2022, 7, 1, 0, 0, 0, 0, time.UTC).UnixMilli()),
	})
	if err != nil {
		t.Fatalf("LoadAndResolveProfile falló: %v", err)
	}
	sl := rp.Sleeves[0]
	sl.Venue = venue
	sl.Instrument.Venue = venue
	sl.Instrument.MaxLeverage = maxLeverage
	return sl
}

func TestPlanSweep_OfficialWithoutMarketDB(t *testing.T) {
	paths, _ := copyConfigTree(t)

	plan, err := PlanSweep(PlanOptions{
		Paths:        paths,
		CallerUserID: "usr_00000001",
		SweepID:      "swp_00000001",
	})
	if err != nil {
		t.Fatalf("PlanSweep falló sobre swp_00000001 sin market.db: %v", err)
	}

	// rsi_period(3) * ema_slow(3) * tp_pct(4) = 36 brutas.
	// tp_pct="0.05" falla ratio_gte 1.5 sobre sl_pct="0.05" (0.05 < 0.075) -> quedan 3 valores de tp_pct.
	// ema_slow=[21,50,100] con ema_fast=9 cumple diff_gte 12 en los 3 (21-9=12 >= 12).
	// Válidas = 3 * 3 * 3 = 27, Filtradas = 9.
	if plan.Report.SweepID != "swp_00000001" {
		t.Fatalf("SweepID inesperado: %q", plan.Report.SweepID)
	}
	if plan.Report.BruteCombinations != 36 {
		t.Fatalf("BruteCombinations esperado 36, obtenido %d", plan.Report.BruteCombinations)
	}
	if plan.Report.FilteredOut != 9 {
		t.Fatalf("FilteredOut esperado 9, obtenido %d", plan.Report.FilteredOut)
	}
	if plan.Report.ValidCombinations != 27 {
		t.Fatalf("ValidCombinations esperado 27, obtenido %d", plan.Report.ValidCombinations)
	}
	wantTFs := []domain.Timeframe{domain.TF1m, domain.TF1h, domain.TF4h}
	if !reflect.DeepEqual(plan.Report.AllRequiredTFs, wantTFs) {
		t.Fatalf("AllRequiredTFs esperado %v, obtenido %v", wantTFs, plan.Report.AllRequiredTFs)
	}
	if plan.Report.TotalUniqueFeatures == 0 {
		t.Fatal("TotalUniqueFeatures debía ser > 0")
	}
}

func TestPlanSweep_HoldoutViolationBeforeMarketDB(t *testing.T) {
	paths, _ := copyConfigTree(t)
	sPath := filepath.Join(paths.ConfigDir, "research", "sweeps", "swp_00000001.yaml")
	raw, err := os.ReadFile(sPath)
	if err != nil {
		t.Fatalf("error leyendo sweep: %v", err)
	}
	// Holdout cutoff oficial es 2023-10-01T00:00:00Z -> ponemos end posterior.
	mutated := strings.Replace(string(raw), `end: "2022-07-01T00:00:00Z"`, `end: "2024-01-01T00:00:00Z"`, 1)
	if err := os.WriteFile(sPath, []byte(mutated), 0o644); err != nil {
		t.Fatalf("error escribiendo sweep mutado: %v", err)
	}

	_, err = PlanSweep(PlanOptions{
		Paths:        paths,
		CallerUserID: "usr_00000001",
		SweepID:      "swp_00000001",
	})
	if err == nil {
		t.Fatal("PlanSweep debía rechazar window.end > holdout.cutoff sin abrir market.db (Invariante 8)")
	}
}

func TestPlanSweep_WindowD5InstrumentValidation(t *testing.T) {
	t.Run("antes_de_valid_from", func(t *testing.T) {
		paths, _ := copyConfigTree(t)
		sPath := filepath.Join(paths.ConfigDir, "research", "sweeps", "swp_00000001.yaml")
		raw, err := os.ReadFile(sPath)
		if err != nil {
			t.Fatalf("error leyendo sweep: %v", err)
		}
		// BTCUSDT spot valid_from es 2017-08-17T00:00:00Z; con start=2017-09-01 y warmup=60d cae antes.
		mutated := strings.Replace(string(raw), `start: "2018-11-01T00:00:00Z"`, `start: "2017-09-01T00:00:00Z"`, 1)
		if mutated == string(raw) {
			mutated = strings.Replace(string(raw), `start: "2018-01-01T00:00:00Z"`, `start: "2017-09-01T00:00:00Z"`, 1)
		}
		if mutated == string(raw) {
			t.Fatal("no se pudo mutar window.start en swp_00000001.yaml")
		}
		if err := os.WriteFile(sPath, []byte(mutated), 0o644); err != nil {
			t.Fatalf("error escribiendo sweep: %v", err)
		}

		_, err = PlanSweep(PlanOptions{
			Paths:        paths,
			CallerUserID: "usr_00000001",
			SweepID:      "swp_00000001",
		})
		if err == nil {
			t.Fatal("PlanSweep debía fallar si minLoadStartMs precede valid_from en instruments.yaml (Acuerdo D5)")
		}
	})

	t.Run("cruza_cambio_min_notional", func(t *testing.T) {
		paths, _ := copyConfigTree(t)
		instPath := paths.InstrumentsPath()
		// Reemplazar instruments.yaml con dos tramos contiguos para BTCUSDT spot que cambian min_notional en 2020-01-01.
		splitInst := `name: "instruments.yaml"
declares:
  - "test D5 cambio mid-window"
instruments:
  - venue: spot
    symbol: BTCUSDT
    base: BTC
    quote: USDT
    group: crypto
    tick_size: "0.01"
    lot_size: "0.00001"
    min_qty: "0.00001"
    min_notional: "10"
    trailing: {step: "0.0001", minimum: "0.0010", maximum: "0.2000"}
    valid_from: "2017-08-17T00:00:00Z"
    valid_to: "2020-01-01T00:00:00Z"
    source: "test"
  - venue: spot
    symbol: BTCUSDT
    base: BTC
    quote: USDT
    group: crypto
    tick_size: "0.01"
    lot_size: "0.00001"
    min_qty: "0.00001"
    min_notional: "5"
    trailing: {step: "0.0001", minimum: "0.0010", maximum: "0.2000"}
    valid_from: "2020-01-01T00:00:00Z"
    source: "test"
`
		if err := os.WriteFile(instPath, []byte(splitInst), 0o644); err != nil {
			t.Fatalf("error escribiendo instruments.yaml: %v", err)
		}

		_, err := PlanSweep(PlanOptions{
			Paths:        paths,
			CallerUserID: "usr_00000001",
			SweepID:      "swp_00000001",
		})
		if err == nil {
			t.Fatal("PlanSweep debía fallar si la ventana cruza un cambio de min_notional en instruments.yaml (Acuerdo D5)")
		}
	})
}

func TestExpandAxes_UnknownParamRejected(t *testing.T) {
	sl := loadOfficialResolvedSleeve(t, domain.VenueSpot, 1)
	sweep := config.SweepConfigYAML{
		OnConstraintViolation: config.QuotedString{Value: config.ViolationModeSkip},
		MaxCombinations:       100,
		Params: map[string]config.SweepParamSpecYAML{
			"ema_typo_inexistente": {
				Kind:  config.SweepParamFixed,
				Fixed: config.RawScalar{Present: true, Tag: "!!int", Value: "14"},
			},
		},
	}

	if _, _, _, err := ExpandAxes(sweep, sl); err == nil {
		t.Fatal("ExpandAxes debía rechazar clave inexistente en tpl.Params (R7)")
	}
}

func TestExpandAxes_LeverageSpotVsPerpAndD6StopCap(t *testing.T) {
	t.Run("spot_rechaza_leverage_mayor_a_1", func(t *testing.T) {
		sl := loadOfficialResolvedSleeve(t, domain.VenueSpot, 1)
		sweep := config.SweepConfigYAML{
			OnConstraintViolation: config.QuotedString{Value: config.ViolationModeSkip},
			MaxCombinations:       100,
			Params: map[string]config.SweepParamSpecYAML{
				"leverage": {
					Kind: config.SweepParamList,
					List: []config.RawScalar{
						{Present: true, Tag: "!!int", Value: "1"},
						{Present: true, Tag: "!!int", Value: "2"},
					},
				},
			},
		}
		if _, _, _, err := ExpandAxes(sweep, sl); err == nil {
			t.Fatal("spot debía rechazar leverage > 1 (R7)")
		}
	})

	t.Run("usdm_perp_acepta_leverage_en_rango_con_AffectsTech_false", func(t *testing.T) {
		sl := loadOfficialResolvedSleeve(t, domain.VenuePerp, 20)
		sweep := config.SweepConfigYAML{
			OnConstraintViolation: config.QuotedString{Value: config.ViolationModeSkip},
			MaxCombinations:       100,
			Params: map[string]config.SweepParamSpecYAML{
				"ema_slow": {
					Kind: config.SweepParamList,
					List: []config.RawScalar{
						{Present: true, Tag: "!!int", Value: "21"},
						{Present: true, Tag: "!!int", Value: "50"},
					},
				},
				"leverage": {
					Kind: config.SweepParamList,
					List: []config.RawScalar{
						{Present: true, Tag: "!!int", Value: "3"},
						{Present: true, Tag: "!!int", Value: "1"},
						{Present: true, Tag: "!!int", Value: "2"},
					},
				},
			},
		}
		axes, _, _, err := ExpandAxes(sweep, sl)
		if err != nil {
			t.Fatalf("usdm_perp debía aceptar leverage [1,2,3]: %v", err)
		}
		if len(axes) != 2 {
			t.Fatalf("se esperaban 2 ejes variables, obtenidos %d", len(axes))
		}
		// ema_slow (AffectsTech=true) debe ir primero; leverage (AffectsTech=false) debe ir adentro.
		if axes[0].Name != "ema_slow" || !axes[0].AffectsTech {
			t.Fatalf("primer eje esperado ema_slow (AffectsTech=true), obtenido %+v", axes[0])
		}
		if axes[1].Name != "leverage" || axes[1].AffectsTech {
			t.Fatalf("segundo eje esperado leverage (AffectsTech=false), obtenido %+v", axes[1])
		}
		gotVals := []string{axes[1].Values[0].Value, axes[1].Values[1].Value, axes[1].Values[2].Value}
		wantVals := []string{"1", "2", "3"}
		if !reflect.DeepEqual(gotVals, wantVals) {
			t.Fatalf("leverage debía ordenarse a %v, obtenido %v", wantVals, gotVals)
		}
	})

	t.Run("usdm_perp_rechaza_leverage_excede_max", func(t *testing.T) {
		sl := loadOfficialResolvedSleeve(t, domain.VenuePerp, 20)
		sweep := config.SweepConfigYAML{
			OnConstraintViolation: config.QuotedString{Value: config.ViolationModeSkip},
			MaxCombinations:       100,
			Params: map[string]config.SweepParamSpecYAML{
				"leverage": {
					Kind:  config.SweepParamFixed,
					Fixed: config.RawScalar{Present: true, Tag: "!!int", Value: "25"},
				},
			},
		}
		if _, _, _, err := ExpandAxes(sweep, sl); err == nil {
			t.Fatal("usdm_perp debía rechazar leverage > MaxLeverage")
		}
	})

	t.Run("usdm_perp_rechaza_violacion_tope_SL_acuerdo_D6", func(t *testing.T) {
		sl := loadOfficialResolvedSleeve(t, domain.VenuePerp, 20)
		// Ampliamos temporalmente el max de sl_pct en la plantilla para probar específicamente el tope D6 (<= 0.30 con leverage > 1).
		slSpec := sl.Template.Params["sl_pct"]
		slSpec.Max = config.RawScalar{Present: true, Tag: "!!str", Value: "0.50"}
		sl.Template.Params["sl_pct"] = slSpec

		sweep := config.SweepConfigYAML{
			OnConstraintViolation: config.QuotedString{Value: config.ViolationModeError},
			MaxCombinations:       100,
			Params: map[string]config.SweepParamSpecYAML{
				"leverage": {
					Kind:  config.SweepParamFixed,
					Fixed: config.RawScalar{Present: true, Tag: "!!int", Value: "2"},
				},
				"sl_pct": {
					Kind:  config.SweepParamFixed,
					Fixed: config.RawScalar{Present: true, Tag: "!!str", Value: "0.35"},
				},
			},
		}
		if _, err := BuildGrid(sweep, sl); err == nil {
			t.Fatal("BuildGrid debía rechazar sl_pct=0.35 (> 0.30) con leverage=2 (Acuerdo D6 / Invariante 12)")
		}
	})
}

func TestExpandAxes_UnquotedDecimalRejectedD2(t *testing.T) {
	sl := loadOfficialResolvedSleeve(t, domain.VenueSpot, 1)

	cases := []struct {
		name  string
		param string
		spec  config.SweepParamSpecYAML
	}{
		{
			name:  "decimal_fijo_sin_comillas",
			param: "tp_pct",
			spec: config.SweepParamSpecYAML{
				Kind:  config.SweepParamFixed,
				Fixed: config.RawScalar{Present: true, Tag: "!!float", Value: "0.05"},
			},
		},
		{
			name:  "rango_step_sin_comillas",
			param: "tp_pct",
			spec: config.SweepParamSpecYAML{
				Kind: config.SweepParamRange,
				Range: config.SweepParamRangeYAML{
					Min:  config.RawScalar{Present: true, Tag: "!!str", Value: "0.05"},
					Max:  config.RawScalar{Present: true, Tag: "!!str", Value: "0.20"},
					Step: config.RawScalar{Present: true, Tag: "!!float", Value: "0.05"},
				},
			},
		},
		{
			name:  "entero_con_comillas",
			param: "rsi_period",
			spec: config.SweepParamSpecYAML{
				Kind:  config.SweepParamFixed,
				Fixed: config.RawScalar{Present: true, Tag: "!!str", Value: "14"},
			},
		},
	}

	for _, tc := range cases {
		t.Run(tc.name, func(t *testing.T) {
			sweep := config.SweepConfigYAML{
				OnConstraintViolation: config.QuotedString{Value: config.ViolationModeSkip},
				MaxCombinations:       100,
				Params: map[string]config.SweepParamSpecYAML{
					tc.param: tc.spec,
				},
			}
			if _, _, _, err := ExpandAxes(sweep, sl); err == nil {
				t.Fatalf("ExpandAxes debía rechazar violación D2 en caso %s", tc.name)
			}
		})
	}
}

func TestExpandAxes_CanonicalSortDedupeAndDecimalRangeNoDrift(t *testing.T) {
	sl := loadOfficialResolvedSleeve(t, domain.VenueSpot, 1)

	sweep := config.SweepConfigYAML{
		OnConstraintViolation: config.QuotedString{Value: config.ViolationModeSkip},
		MaxCombinations:       1000,
		Params: map[string]config.SweepParamSpecYAML{
			"ema_slow": {
				Kind: config.SweepParamList,
				List: []config.RawScalar{
					{Present: true, Tag: "!!int", Value: "100"},
					{Present: true, Tag: "!!int", Value: "21"},
					{Present: true, Tag: "!!int", Value: "50"},
					{Present: true, Tag: "!!int", Value: "21"},
				},
			},
			"tf_fast": {
				Kind: config.SweepParamList,
				List: []config.RawScalar{
					{Present: true, Tag: "!!str", Value: "4h"},
					{Present: true, Tag: "!!str", Value: "15m"},
					{Present: true, Tag: "!!str", Value: "1h"},
					{Present: true, Tag: "!!str", Value: "15m"},
				},
			},
			"tp_pct": {
				Kind: config.SweepParamRange,
				Range: config.SweepParamRangeYAML{
					Min:  config.RawScalar{Present: true, Tag: "!!str", Value: "0.05"},
					Max:  config.RawScalar{Present: true, Tag: "!!str", Value: "0.20"},
					Step: config.RawScalar{Present: true, Tag: "!!str", Value: "0.05"},
				},
			},
		},
	}

	axes, _, _, err := ExpandAxes(sweep, sl)
	if err != nil {
		t.Fatalf("ExpandAxes falló: %v", err)
	}
	if len(axes) != 3 {
		t.Fatalf("se esperaban 3 ejes variables, obtenidos %d", len(axes))
	}

	// Orden esperado: ema_slow (tech), tf_fast (tech), tp_pct (risk)
	if axes[0].Name != "ema_slow" || axes[1].Name != "tf_fast" || axes[2].Name != "tp_pct" {
		t.Fatalf("orden de ejes esperado [ema_slow, tf_fast, tp_pct], obtenido [%s, %s, %s]", axes[0].Name, axes[1].Name, axes[2].Name)
	}

	// [100, 21, 50, 21] -> [21, 50, 100]
	emaVals := make([]string, len(axes[0].Values))
	for i, v := range axes[0].Values {
		emaVals[i] = v.Value
	}
	if !reflect.DeepEqual(emaVals, []string{"21", "50", "100"}) {
		t.Fatalf("ema_slow esperado [21 50 100], obtenido %v", emaVals)
	}

	// ["4h", "15m", "1h", "15m"] -> ["15m", "1h", "4h"]
	tfVals := make([]string, len(axes[1].Values))
	for i, v := range axes[1].Values {
		tfVals[i] = v.Value
	}
	if !reflect.DeepEqual(tfVals, []string{"15m", "1h", "4h"}) {
		t.Fatalf("tf_fast esperado [15m 1h 4h], obtenido %v", tfVals)
	}

	// {min: "0.05", max: "0.20", step: "0.05"} -> exactos 1e-8 sin drift binario
	if len(axes[2].Values) != 4 {
		t.Fatalf("tp_pct esperado 4 valores, obtenidos %d (%+v)", len(axes[2].Values), axes[2].Values)
	}
	wantRaws := []int64{5_000_000, 10_000_000, 15_000_000, 20_000_000}
	for i, v := range axes[2].Values {
		gotRate, parseErr := domain.ParseRate(v.Value)
		if parseErr != nil {
			t.Fatalf("tp_pct[%d] valor %q inválido: %v", i, v.Value, parseErr)
		}
		if gotRate.Raw() != wantRaws[i] {
			t.Fatalf("tp_pct[%d] esperado raw=%d, obtenido raw=%d (%q)", i, wantRaws[i], gotRate.Raw(), v.Value)
		}
	}
}

func TestEvaluateFilters_FixedPoint1e8AndViolationModes(t *testing.T) {
	sl := loadOfficialResolvedSleeve(t, domain.VenueSpot, 1)

	filters := []config.SweepFilterYAML{
		{
			Left:   config.QuotedString{Value: "$tp_pct"},
			Op:     config.QuotedString{Value: string(FilterRatioGTE)},
			Right:  config.QuotedString{Value: "$sl_pct"},
			Factor: config.RawScalar{Present: true, Tag: "!!str", Value: "1.5"},
		},
		{
			Left:    config.QuotedString{Value: "$ema_slow"},
			Op:      config.QuotedString{Value: string(FilterDiffGTE)},
			Right:   config.QuotedString{Value: "$ema_fast"},
			MinDiff: config.RawScalar{Present: true, Tag: "!!int", Value: "12"},
		},
	}

	// Borde exacto en punto fijo 1e-8: 0.075 == 0.05 * 1.5 y 21 - 9 == 12 -> true.
	passOverrides := map[string]config.RawScalar{
		"sl_pct":   {Present: true, Tag: "!!str", Value: "0.05"},
		"tp_pct":   {Present: true, Tag: "!!str", Value: "0.075"},
		"ema_fast": {Present: true, Tag: "!!int", Value: "9"},
		"ema_slow": {Present: true, Tag: "!!int", Value: "21"},
	}
	ok, err := EvaluateFilters(passOverrides, sl.Template, filters)
	if err != nil {
		t.Fatalf("EvaluateFilters falló en borde exacto: %v", err)
	}
	if !ok {
		t.Fatal("EvaluateFilters debía retornar true en borde exacto 0.075 >= 0.05*1.5 y 21-9 >= 12")
	}

	// 1 satoshi por debajo: 0.07499999 < 0.075 -> false.
	failRatio := map[string]config.RawScalar{
		"sl_pct":   {Present: true, Tag: "!!str", Value: "0.05"},
		"tp_pct":   {Present: true, Tag: "!!str", Value: "0.07499999"},
		"ema_fast": {Present: true, Tag: "!!int", Value: "9"},
		"ema_slow": {Present: true, Tag: "!!int", Value: "21"},
	}
	ok, err = EvaluateFilters(failRatio, sl.Template, filters)
	if err != nil {
		t.Fatalf("EvaluateFilters falló en failRatio: %v", err)
	}
	if ok {
		t.Fatal("EvaluateFilters debía retornar false para 0.07499999 < 0.05*1.5")
	}

	// diff_gte fallido: 20 - 9 = 11 < 12 -> false.
	failDiff := map[string]config.RawScalar{
		"sl_pct":   {Present: true, Tag: "!!str", Value: "0.05"},
		"tp_pct":   {Present: true, Tag: "!!str", Value: "0.10"},
		"ema_fast": {Present: true, Tag: "!!int", Value: "9"},
		"ema_slow": {Present: true, Tag: "!!int", Value: "20"},
	}
	ok, err = EvaluateFilters(failDiff, sl.Template, filters)
	if err != nil {
		t.Fatalf("EvaluateFilters falló en failDiff: %v", err)
	}
	if ok {
		t.Fatal("EvaluateFilters debía retornar false para 20-9 < 12")
	}

	// on_constraint_violation: "error" vs "skip" en BuildGrid
	baseSweep := config.SweepConfigYAML{
		MaxCombinations: 100,
		Params: map[string]config.SweepParamSpecYAML{
			"sl_pct": {
				Kind:  config.SweepParamFixed,
				Fixed: config.RawScalar{Present: true, Tag: "!!str", Value: "0.05"},
			},
			"tp_pct": {
				Kind: config.SweepParamList,
				List: []config.RawScalar{
					{Present: true, Tag: "!!str", Value: "0.05"},
					{Present: true, Tag: "!!str", Value: "0.10"},
				},
			},
		},
		Filters: filters[:1],
	}

	skipSweep := baseSweep
	skipSweep.OnConstraintViolation = config.QuotedString{Value: config.ViolationModeSkip}
	planSkip, err := BuildGrid(skipSweep, sl)
	if err != nil {
		t.Fatalf("BuildGrid con skip no debía fallar: %v", err)
	}
	if planSkip.BruteCombinations != 2 || planSkip.FilteredOut != 1 || len(planSkip.ValidCells) != 1 {
		t.Fatalf("planSkip inesperado: brute=%d filtered=%d valid=%d", planSkip.BruteCombinations, planSkip.FilteredOut, len(planSkip.ValidCells))
	}

	errSweep := baseSweep
	errSweep.OnConstraintViolation = config.QuotedString{Value: config.ViolationModeError}
	if _, err := BuildGrid(errSweep, sl); err == nil {
		t.Fatal("BuildGrid con on_constraint_violation='error' debía retornar error ante violación de filtro")
	}
}
