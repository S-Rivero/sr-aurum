package config

import (
	"os"
	"path/filepath"
	"testing"
	"time"

	"sr-aurum/pkg/domain"
)

func TestLoadHoldout_Official(t *testing.T) {
	cfgDir := repoConfigDir(t)
	hPath := filepath.Join(cfgDir, "research", "holdout.yaml")

	hc, err := LoadHoldout(hPath)
	if err != nil {
		t.Fatalf("LoadHoldout falló sobre config/research/holdout.yaml: %v", err)
	}
	wantMs := domain.NewTimestamp(time.Date(2023, 10, 1, 0, 0, 0, 0, time.UTC).UnixMilli())
	if hc.Cutoff.Ms != wantMs {
		t.Fatalf("cutoff esperado %d, obtenido %d", wantMs, hc.Cutoff.Ms)
	}
	if hc.AppliesTo.Value != HoldoutAppliesAll {
		t.Fatalf("applies_to esperado %q, obtenido %q", HoldoutAppliesAll, hc.AppliesTo.Value)
	}
}

func TestLoadHoldout_RejectsInvalid(t *testing.T) {
	cases := []struct {
		name string
		yaml string
	}{
		{
			name: "sin_sufijo_Z",
			yaml: "cutoff: \"2023-10-01T00:00:00\"\napplies_to: \"all\"\n",
		},
		{
			name: "timestamp_sin_comillas",
			yaml: "cutoff: 2023-10-01T00:00:00Z\napplies_to: \"all\"\n",
		},
		{
			name: "clave_desconocida_KnownFields",
			yaml: "cutoff: \"2023-10-01T00:00:00Z\"\napplies_to: \"all\"\nextra_key: \"bad\"\n",
		},
		{
			name: "applies_to_invalido",
			yaml: "cutoff: \"2023-10-01T00:00:00Z\"\napplies_to: \"spot\"\n",
		},
		{
			name: "vacio",
			yaml: "",
		},
	}

	for _, tc := range cases {
		t.Run(tc.name, func(t *testing.T) {
			p := filepath.Join(t.TempDir(), "holdout.yaml")
			if err := os.WriteFile(p, []byte(tc.yaml), 0o644); err != nil {
				t.Fatalf("error escribiendo fixture: %v", err)
			}
			if _, err := LoadHoldout(p); err == nil {
				t.Fatalf("se esperaba error en LoadHoldout para caso %s, pero retornó nil", tc.name)
			}
		})
	}
}

func TestAssertHoldoutSealed(t *testing.T) {
	cutoff := domain.NewTimestamp(time.Date(2023, 10, 1, 0, 0, 0, 0, time.UTC).UnixMilli())

	if err := AssertHoldoutSealed(cutoff.Add(-domain.MinuteInMs), cutoff); err != nil {
		t.Fatalf("endMs < cutoffMs debía ser válido: %v", err)
	}
	if err := AssertHoldoutSealed(cutoff, cutoff); err != nil {
		t.Fatalf("endMs == cutoffMs debía ser válido: %v", err)
	}
	if err := AssertHoldoutSealed(cutoff.Add(1), cutoff); err == nil {
		t.Fatal("endMs > cutoffMs debía retornar error por violación de holdout (Invariante 8)")
	}
	if err := AssertHoldoutSealed(0, cutoff); err == nil {
		t.Fatal("endMs <= 0 debía retornar error")
	}
	if err := AssertHoldoutSealed(cutoff, 0); err == nil {
		t.Fatal("cutoffMs <= 0 debía retornar error")
	}
}

func TestLoadSweepConfig_Official(t *testing.T) {
	cfgDir := repoConfigDir(t)
	sPath := filepath.Join(cfgDir, "research", "sweeps", "swp_00000001.yaml")

	sc, err := LoadSweepConfig(sPath)
	if err != nil {
		t.Fatalf("LoadSweepConfig falló sobre swp_00000001.yaml: %v", err)
	}
	if sc.SweepID.Value != "swp_00000001" {
		t.Fatalf("sweep_id esperado swp_00000001, obtenido %q", sc.SweepID.Value)
	}
	if sc.ProfileRef.Value != "usr_00000001/prof_00000001" {
		t.Fatalf("profile_ref inesperado: %q", sc.ProfileRef.Value)
	}
	if sc.SleeveID.Value != "slv_00000001" {
		t.Fatalf("sleeve_id inesperado: %q", sc.SleeveID.Value)
	}
	if sc.MaxCombinations != 10000 {
		t.Fatalf("max_combinations esperado 10000, obtenido %d", sc.MaxCombinations)
	}
	if sc.OnConstraintViolation.Value != ViolationModeSkip {
		t.Fatalf("on_constraint_violation esperado %q, obtenido %q", ViolationModeSkip, sc.OnConstraintViolation.Value)
	}
	if sc.Params["tf_fast"].Kind != SweepParamFixed || sc.Params["tf_fast"].Fixed.Value != "1h" {
		t.Fatalf("tf_fast debía decodificarse como fijo '1h', obtenido %+v", sc.Params["tf_fast"])
	}
	if sc.Params["ema_slow"].Kind != SweepParamList || len(sc.Params["ema_slow"].List) != 3 {
		t.Fatalf("ema_slow debía decodificarse como lista de 3 elementos, obtenido %+v", sc.Params["ema_slow"])
	}
	if sc.Params["tp_pct"].Kind != SweepParamRange || sc.Params["tp_pct"].Range.Step.Value != "0.05" {
		t.Fatalf("tp_pct debía decodificarse como rango con step '0.05', obtenido %+v", sc.Params["tp_pct"])
	}
	if len(sc.Filters) != 2 {
		t.Fatalf("se esperaban 2 filtros, obtenidos %d", len(sc.Filters))
	}
	if sc.Plateau.LowFreqMaxTradesPerYear != 10 {
		t.Fatalf("low_freq_max_trades_per_year esperado 10, obtenido %d", sc.Plateau.LowFreqMaxTradesPerYear)
	}
}

func TestLoadSweepConfig_RejectsInvalidAndPathTraversal(t *testing.T) {
	cfgDir := repoConfigDir(t)
	paths := Paths{ConfigDir: cfgDir, DataDir: t.TempDir()}

	if _, err := LoadSweepConfigByID(paths, "../holdout"); err == nil {
		t.Fatal("LoadSweepConfigByID debía bloquear path traversal")
	}
	if _, err := LoadSweepConfigByID(paths, "invalid_id"); err == nil {
		t.Fatal("LoadSweepConfigByID debía rechazar sweep_id inválido")
	}

	baseValid := `sweep_id: "swp_00000001"
label: "test"
profile_ref: "usr_00000001/prof_00000001"
sleeve_id: "slv_00000001"
max_combinations: 100
on_constraint_violation: "skip"
window:
  mode: "IS_PERIODS"
  start: "2018-01-01T00:00:00Z"
  end: "2022-07-01T00:00:00Z"
  warmup_days: 60
  period_days: 180
  fixed_is_end: ""
params:
  ema_fast: 9
plateau:
  target_metric: "sortino"
  max_dd_limit: "0.40"
  plateau_fraction: "0.25"
  bull_cagr_threshold: "0.20"
  bear_cagr_threshold: "-0.20"
`

	cases := []struct {
		name string
		yaml string
	}{
		{
			name: "clave_desconocida_en_rango",
			yaml: `sweep_id: "swp_00000001"
profile_ref: "usr_00000001/prof_00000001"
sleeve_id: "slv_00000001"
on_constraint_violation: "skip"
window:
  mode: "IS_PERIODS"
  start: "2018-01-01T00:00:00Z"
  end: "2022-07-01T00:00:00Z"
  warmup_days: 60
  period_days: 180
  fixed_is_end: ""
params:
  rsi_period: {min: 7, max: 21, step: 7, extra: 1}
plateau:
  target_metric: "sortino"
  max_dd_limit: "0.40"
  plateau_fraction: "0.25"
  bull_cagr_threshold: "0.20"
  bear_cagr_threshold: "-0.20"
`,
		},
		{
			name: "lista_vacia_en_params",
			yaml: `sweep_id: "swp_00000001"
profile_ref: "usr_00000001/prof_00000001"
sleeve_id: "slv_00000001"
on_constraint_violation: "skip"
window:
  mode: "IS_PERIODS"
  start: "2018-01-01T00:00:00Z"
  end: "2022-07-01T00:00:00Z"
  warmup_days: 60
  period_days: 180
  fixed_is_end: ""
params:
  ema_slow: []
plateau:
  target_metric: "sortino"
  max_dd_limit: "0.40"
  plateau_fraction: "0.25"
  bull_cagr_threshold: "0.20"
  bear_cagr_threshold: "-0.20"
`,
		},
		{
			name: "clave_secreta_prohibida_en_params",
			yaml: baseValid + "  api_key: \"secret_value\"\n",
		},
		{
			name: "on_constraint_violation_invalido",
			yaml: `sweep_id: "swp_00000001"
profile_ref: "usr_00000001/prof_00000001"
sleeve_id: "slv_00000001"
on_constraint_violation: "ignore"
window:
  mode: "IS_PERIODS"
  start: "2018-01-01T00:00:00Z"
  end: "2022-07-01T00:00:00Z"
  warmup_days: 60
  period_days: 180
  fixed_is_end: ""
params:
  ema_fast: 9
plateau:
  target_metric: "sortino"
  max_dd_limit: "0.40"
  plateau_fraction: "0.25"
  bull_cagr_threshold: "0.20"
  bear_cagr_threshold: "-0.20"
`,
		},
	}

	for _, tc := range cases {
		t.Run(tc.name, func(t *testing.T) {
			p := filepath.Join(t.TempDir(), "swp_00000001.yaml")
			if err := os.WriteFile(p, []byte(tc.yaml), 0o644); err != nil {
				t.Fatalf("error escribiendo fixture: %v", err)
			}
			if _, err := LoadSweepConfig(p); err == nil {
				t.Fatalf("se esperaba error en LoadSweepConfig para caso %s, pero retornó nil", tc.name)
			}
		})
	}
}
