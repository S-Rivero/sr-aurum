package config

import (
	"os"
	"path/filepath"
	"strings"
	"testing"
	"time"

	"sr-aurum/pkg/domain"
)

func repoConfigDir(t *testing.T) string {
	t.Helper()
	dir := filepath.Join("..", "..", "config")
	if _, err := os.Stat(filepath.Join(dir, "active_config.yaml")); err != nil {
		t.Fatalf("no se encontró config/ del repositorio en %s: %v", dir, err)
	}
	return dir
}

func copyTree(t *testing.T, src, dst string) {
	t.Helper()
	err := filepath.Walk(src, func(path string, info os.FileInfo, err error) error {
		if err != nil {
			return err
		}
		rel, err := filepath.Rel(src, path)
		if err != nil {
			return err
		}
		target := filepath.Join(dst, rel)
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
		t.Fatalf("error copiando árbol %s -> %s: %v", src, dst, err)
	}
}

func TestLoadRepoConfigEndToEnd(t *testing.T) {
	cfgDir := repoConfigDir(t)
	t.Setenv("AURUM_ACTIVE_PROFILE", "")
	t.Setenv("AURUM_CONFIG_DIR", cfgDir)

	rp, err := LoadAndResolveProfile(LoadOptions{
		CallerUserID: "usr_00000001",
		StartMs:      domain.NewTimestamp(time.Date(2024, 1, 1, 0, 0, 0, 0, time.UTC).UnixMilli()),
		EndMs:        domain.NewTimestamp(time.Date(2024, 2, 1, 0, 0, 0, 0, time.UTC).UnixMilli()),
	})
	if err != nil {
		t.Fatalf("LoadAndResolveProfile falló sobre config/ oficial: %v", err)
	}

	if rp.ActiveProfile != "usr_00000001/prof_00000001" {
		t.Fatalf("ActiveProfile = %q, esperado usr_00000001/prof_00000001", rp.ActiveProfile)
	}
	if rp.CredentialRef != "cred_00000001" || rp.SampleInterval != domain.TF1h {
		t.Fatalf("metadatos inesperados en perfil: cred=%s sample=%s", rp.CredentialRef, rp.SampleInterval)
	}
	if len(rp.Sleeves) != 1 {
		t.Fatalf("Sleeves len = %d, esperado 1", len(rp.Sleeves))
	}
	sl := rp.Sleeves[0]
	if sl.Venue != domain.VenueSpot || sl.Symbol != "BTCUSDT" || sl.Leverage != 1 {
		t.Fatalf("sleeve resuelto inesperado: %+v", sl)
	}
	if sl.Instrument.TickSize != domain.PriceFromRaw(1_000_000) || sl.Instrument.LotSize != domain.QtyFromRaw(1000) {
		t.Fatalf("instrumento inesperado: tick=%s lot=%s", sl.Instrument.TickSize, sl.Instrument.LotSize)
	}
	if sl.Instrument.FeePayFactorBps != 7500 || sl.Instrument.MakerFeeRate != domain.RateFromRaw(100_000) {
		t.Fatalf("fee tier vip0_bnb inesperado: %+v", sl.Instrument)
	}
	if len(sl.TemplateSHA256) != 64 || len(sl.EffectiveParamsSHA256) != 64 {
		t.Fatalf("hashes SHA-256 inválidos: tpl=%q eff=%q", sl.TemplateSHA256, sl.EffectiveParamsSHA256)
	}

	// Validar known_gaps.yaml (incluyendo comodines symbol: null) y universe.yaml
	paths := ResolvePaths()
	gaps, err := LoadKnownGaps(paths.KnownGapsPath())
	if err != nil {
		t.Fatalf("LoadKnownGaps falló: %v", err)
	}
	if len(gaps) == 0 {
		t.Fatal("known_gaps.yaml no cargó huecos")
	}
	var foundWildcard bool
	for _, g := range gaps {
		if g.Venue == domain.VenueSpot && g.Symbol == "" {
			foundWildcard = true
			break
		}
	}
	if !foundWildcard {
		t.Fatal("se esperaba al menos un KnownGap con comodín symbol=''")
	}

	univ, err := LoadUniverse(paths.UniversePath())
	if err != nil {
		t.Fatalf("LoadUniverse falló: %v", err)
	}
	if len(univ.Series) != 11 {
		t.Fatalf("universe.series len = %d, esperado 11", len(univ.Series))
	}
}

func TestPrecedenceCLIEnvActiveConfig(t *testing.T) {
	tmp := t.TempDir()
	copyTree(t, repoConfigDir(t), tmp)

	// Crear segundo perfil bajo usr_00000001
	prof2 := `user_id: "usr_00000001"
profile_id: "prof_00000002"
account_id: "acct_00000001"
label: "env_profile"
credential_ref: "cred_00000001"
fee_tier: "reproduccion"
sample_interval: "1h"
pessimistic_mode: true
sleeves:
  - sleeve_id: "slv_00000002"
    venue: "usdm_perp"
    symbol: "BTCUSDT"
    template_ref: "shared/strat_00000001@v1"
    initial_capital: "2000.00"
    leverage: 3
    sizing_mode: "PCT_AVAILABLE"
    sizing_rate: "0.50"
    fixed_order_usdt: "0"
`
	if err := os.WriteFile(filepath.Join(tmp, "profiles", "usr_00000001", "prof_00000002.yaml"), []byte(prof2), 0o644); err != nil {
		t.Fatal(err)
	}

	// Env pisa active_config.yaml
	t.Setenv("AURUM_ACTIVE_PROFILE", "usr_00000001/prof_00000002")
	rpEnv, err := LoadAndResolveProfile(LoadOptions{
		ConfigDirOverride: tmp,
		StartMs:           domain.NewTimestamp(time.Date(2024, 1, 1, 0, 0, 0, 0, time.UTC).UnixMilli()),
		EndMs:             domain.NewTimestamp(time.Date(2024, 2, 1, 0, 0, 0, 0, time.UTC).UnixMilli()),
	})
	if err != nil {
		t.Fatalf("LoadAndResolveProfile vía Env falló: %v", err)
	}
	if rpEnv.ProfileID != "prof_00000002" || !rpEnv.PessimisticMode {
		t.Fatalf("Env override no aplicó: %+v", rpEnv)
	}

	// CLI pisa Env
	rpCLI, err := LoadAndResolveProfile(LoadOptions{
		ConfigDirOverride:     tmp,
		ActiveProfileOverride: "usr_00000001/prof_00000001",
	})
	if err != nil {
		t.Fatalf("LoadAndResolveProfile vía CLI falló: %v", err)
	}
	if rpCLI.ProfileID != "prof_00000001" {
		t.Fatalf("CLI override debía ganar sobre Env, obtenido %s", rpCLI.ProfileID)
	}
}

func TestStrictQuotedStringsAndKnownFieldsAndSecrets(t *testing.T) {
	tmp := t.TempDir()

	// 1. Contrato D2: float sin comillas rechazado en instruments
	instBad := filepath.Join(tmp, "inst_bad.yaml")
	_ = os.WriteFile(instBad, []byte(`name: "bad"
instruments:
  - venue: spot
    symbol: BTCUSDT
    base: BTC
    quote: USDT
    group: crypto
    tick_size: 0.01
    lot_size: "0.00001"
    min_qty: "0.00001"
    min_notional: "5"
    trailing: {step: "0.0001", minimum: "0.0010", maximum: "0.2000"}
    valid_from: "2017-08-17T00:00:00Z"
`), 0o644)
	if _, err := LoadInstruments(instBad); err == nil || !strings.Contains(err.Error(), "D2") {
		t.Fatalf("se esperaba rechazo D2 por !!float sin comillas en tick_size, err=%v", err)
	}

	// 2. Mezcla de niveles: tick_size en perfil rechazado por KnownFields
	profMix := filepath.Join(tmp, "prof_mix.yaml")
	_ = os.WriteFile(profMix, []byte(`user_id: "usr_00000001"
profile_id: "prof_00000001"
account_id: "acct_00000001"
credential_ref: "cred_00000001"
fee_tier: "vip0_bnb"
sample_interval: "1h"
tick_size: "0.01"
sleeves:
  - sleeve_id: "slv_00000001"
    venue: "spot"
    symbol: "BTCUSDT"
    template_ref: "shared/strat_00000001@v1"
    initial_capital: "1000"
    leverage: 1
    sizing_mode: "PCT_AVAILABLE"
    sizing_rate: "1.0"
    fixed_order_usdt: "0"
`), 0o644)
	if _, err := LoadProfile(profMix); err == nil {
		t.Fatal("se esperaba rechazo por mezcla de niveles (tick_size en perfil)")
	}

	// 3. Secretos en YAML rechazados
	profSecret := filepath.Join(tmp, "prof_secret.yaml")
	_ = os.WriteFile(profSecret, []byte(`user_id: "usr_00000001"
profile_id: "prof_00000001"
account_id: "acct_00000001"
credential_ref: "cred_00000001"
api_key: "REAL_KEY"
fee_tier: "vip0_bnb"
sample_interval: "1h"
sleeves:
  - sleeve_id: "slv_00000001"
    venue: "spot"
    symbol: "BTCUSDT"
    template_ref: "shared/strat_00000001@v1"
    initial_capital: "1000"
    leverage: 1
    sizing_mode: "PCT_AVAILABLE"
    sizing_rate: "1.0"
    fixed_order_usdt: "0"
`), 0o644)
	if _, err := LoadProfile(profSecret); err == nil {
		t.Fatal("se esperaba rechazo de api_key en perfil")
	}

	// 4. Secretos en param_overrides también rechazados
	profOvSecret := filepath.Join(tmp, "prof_ov_secret.yaml")
	_ = os.WriteFile(profOvSecret, []byte(`user_id: "usr_00000001"
profile_id: "prof_00000001"
account_id: "acct_00000001"
credential_ref: "cred_00000001"
fee_tier: "vip0_bnb"
sample_interval: "1h"
sleeves:
  - sleeve_id: "slv_00000001"
    venue: "spot"
    symbol: "BTCUSDT"
    template_ref: "shared/strat_00000001@v1"
    initial_capital: "1000"
    leverage: 1
    sizing_mode: "PCT_AVAILABLE"
    sizing_rate: "1.0"
    fixed_order_usdt: "0"
    param_overrides:
      secret: "abc"
`), 0o644)
	if _, err := LoadProfile(profOvSecret); err == nil {
		t.Fatal("se esperaba rechazo de clave secret en param_overrides")
	}

	// 5. Contrato D2 en param_overrides (decimal sin comillas)
	tpl, _, err := LoadStrategyTemplate(filepath.Join(repoConfigDir(t), "strategies", "shared", "strat_00000001@v1.yaml"))
	if err != nil {
		t.Fatalf("LoadStrategyTemplate falló: %v", err)
	}
	profBadOv := filepath.Join(tmp, "prof_bad_ov.yaml")
	_ = os.WriteFile(profBadOv, []byte(`user_id: "usr_00000001"
profile_id: "prof_00000001"
account_id: "acct_00000001"
credential_ref: "cred_00000001"
fee_tier: "vip0_bnb"
sample_interval: "1h"
sleeves:
  - sleeve_id: "slv_00000001"
    venue: "spot"
    symbol: "BTCUSDT"
    template_ref: "shared/strat_00000001@v1"
    initial_capital: "1000"
    leverage: 1
    sizing_mode: "PCT_AVAILABLE"
    sizing_rate: "1.0"
    fixed_order_usdt: "0"
    param_overrides:
      rsi_os: 30.5
`), 0o644)
	pBad, err := LoadProfile(profBadOv)
	if err != nil {
		t.Fatalf("LoadProfile falló inesperadamente: %v", err)
	}
	if _, err := ResolveTemplateParams(tpl, pBad.Sleeves[0].ParamOverrides); err == nil {
		t.Fatal("ResolveTemplateParams debía rechazar rsi_os sin comillas (!!float)")
	}
}

func TestPathTraversalAndMultiUserIsolation(t *testing.T) {
	tmp := t.TempDir()
	copyTree(t, repoConfigDir(t), tmp)

	// Confinamiento directo de ruta
	if _, err := ConfinePathWithinDir(tmp, filepath.Join(tmp, "..", "escape.yaml")); err == nil {
		t.Fatal("ConfinePathWithinDir debía bloquear path traversal")
	}

	// IDs con nombres propios o traversal rechazados
	for _, bad := range []string{"santi/prof_00000001", "../usr_00000001/prof_00000001", "usr_00000001/prof_GGGGGGGG"} {
		if _, err := LoadAndResolveProfile(LoadOptions{
			ConfigDirOverride:     tmp,
			ActiveProfileOverride: bad,
		}); err == nil {
			t.Fatalf("se esperaba rechazo para active_profile %q", bad)
		}
	}

	// Anti-IDOR: caller usr_00000002 no puede cargar perfil de usr_00000001
	if _, err := LoadAndResolveProfile(LoadOptions{
		ConfigDirOverride:     tmp,
		ActiveProfileOverride: "usr_00000001/prof_00000001",
		CallerUserID:          "usr_00000002",
	}); err == nil {
		t.Fatal("se esperaba rechazo anti-IDOR entre usuarios")
	}

	// Plantilla privada de usr_00000002 bloqueada para usr_00000001
	tplBytes, err := os.ReadFile(filepath.Join(tmp, "strategies", "shared", "strat_00000001@v1.yaml"))
	if err != nil {
		t.Fatal(err)
	}
	u2StratDir := filepath.Join(tmp, "strategies", "users", "usr_00000002")
	_ = os.MkdirAll(u2StratDir, 0o755)
	_ = os.WriteFile(filepath.Join(u2StratDir, "strat_00000001@v1.yaml"), tplBytes, 0o644)

	profCross := `user_id: "usr_00000001"
profile_id: "prof_00000009"
account_id: "acct_00000001"
credential_ref: "cred_00000001"
fee_tier: "vip0_bnb"
sample_interval: "1h"
sleeves:
  - sleeve_id: "slv_00000001"
    venue: "spot"
    symbol: "BTCUSDT"
    template_ref: "users/usr_00000002/strat_00000001@v1"
    initial_capital: "1000"
    leverage: 1
    sizing_mode: "PCT_AVAILABLE"
    sizing_rate: "1.0"
    fixed_order_usdt: "0"
`
	_ = os.WriteFile(filepath.Join(tmp, "profiles", "usr_00000001", "prof_00000009.yaml"), []byte(profCross), 0o644)
	if _, err := LoadAndResolveProfile(LoadOptions{
		ConfigDirOverride:     tmp,
		ActiveProfileOverride: "usr_00000001/prof_00000009",
		CallerUserID:          "usr_00000001",
	}); err == nil {
		t.Fatal("se esperaba rechazo al referenciar plantilla privada de otro usuario")
	}
}

func TestInstrumentsWindowAndConstraints(t *testing.T) {
	cat, err := LoadInstruments(filepath.Join(repoConfigDir(t), "system", "instruments.yaml"))
	if err != nil {
		t.Fatalf("LoadInstruments falló: %v", err)
	}

	// Tramo histórico BTCUSDT perp antes de 2023-11-01: min_notional = 5
	entryOld, err := ResolveInstrumentSpecForWindow(
		cat,
		domain.VenuePerp,
		"BTCUSDT",
		domain.NewTimestamp(time.Date(2022, 1, 1, 0, 0, 0, 0, time.UTC).UnixMilli()),
		domain.NewTimestamp(time.Date(2023, 1, 1, 0, 0, 0, 0, time.UTC).UnixMilli()),
	)
	if err != nil {
		t.Fatalf("tramo previo falló: %v", err)
	}
	if entryOld.MinNotional.Value != domain.AmountFromRaw(5*domain.Scale) {
		t.Fatalf("min_notional previo esperado 5, obtenido %s", entryOld.MinNotional.Value)
	}

	// Tramo nuevo BTCUSDT perp desde 2023-11-01: min_notional = 100
	entryNew, err := ResolveInstrumentSpecForWindow(
		cat,
		domain.VenuePerp,
		"BTCUSDT",
		domain.NewTimestamp(time.Date(2024, 1, 1, 0, 0, 0, 0, time.UTC).UnixMilli()),
		domain.NewTimestamp(time.Date(2024, 6, 1, 0, 0, 0, 0, time.UTC).UnixMilli()),
	)
	if err != nil {
		t.Fatalf("tramo vigente falló: %v", err)
	}
	if entryNew.MinNotional.Value != domain.AmountFromRaw(100*domain.Scale) {
		t.Fatalf("min_notional vigente esperado 100, obtenido %s", entryNew.MinNotional.Value)
	}

	// Ventana que cruza 2023-11-01 debe fallar en load-time (D5)
	if _, err := ResolveInstrumentSpecForWindow(
		cat,
		domain.VenuePerp,
		"BTCUSDT",
		domain.NewTimestamp(time.Date(2023, 10, 15, 0, 0, 0, 0, time.UTC).UnixMilli()),
		domain.NewTimestamp(time.Date(2023, 11, 15, 0, 0, 0, 0, time.UTC).UnixMilli()),
	); err == nil {
		t.Fatal("se esperaba error al cruzar cambio de min_notional el 2023-11-01")
	}

	// Validar leverage/min_notional en LoadAndResolveProfile
	tmp := t.TempDir()
	copyTree(t, repoConfigDir(t), tmp)
	profBadLev := `user_id: "usr_00000001"
profile_id: "prof_00000003"
account_id: "acct_00000001"
credential_ref: "cred_00000001"
fee_tier: "vip0_bnb"
sample_interval: "1h"
sleeves:
  - sleeve_id: "slv_00000001"
    venue: "spot"
    symbol: "BTCUSDT"
    template_ref: "shared/strat_00000001@v1"
    initial_capital: "1000"
    leverage: 2
    sizing_mode: "PCT_AVAILABLE"
    sizing_rate: "1.0"
    fixed_order_usdt: "0"
`
	_ = os.WriteFile(filepath.Join(tmp, "profiles", "usr_00000001", "prof_00000003.yaml"), []byte(profBadLev), 0o644)
	if _, err := LoadAndResolveProfile(LoadOptions{
		ConfigDirOverride:     tmp,
		ActiveProfileOverride: "usr_00000001/prof_00000003",
	}); err == nil {
		t.Fatal("se esperaba rechazo de leverage=2 en spot")
	}

	// Nocional menor a min_notional (100 en perp post 2023-11-01)
	profLowNotional := `user_id: "usr_00000001"
profile_id: "prof_00000004"
account_id: "acct_00000001"
credential_ref: "cred_00000001"
fee_tier: "vip0_bnb"
sample_interval: "1h"
sleeves:
  - sleeve_id: "slv_00000001"
    venue: "usdm_perp"
    symbol: "BTCUSDT"
    template_ref: "shared/strat_00000001@v1"
    initial_capital: "50.00"
    leverage: 1
    sizing_mode: "PCT_AVAILABLE"
    sizing_rate: "1.0"
    fixed_order_usdt: "0"
`
	_ = os.WriteFile(filepath.Join(tmp, "profiles", "usr_00000001", "prof_00000004.yaml"), []byte(profLowNotional), 0o644)
	if _, err := LoadAndResolveProfile(LoadOptions{
		ConfigDirOverride:     tmp,
		ActiveProfileOverride: "usr_00000001/prof_00000004",
		StartMs:               domain.NewTimestamp(time.Date(2024, 1, 1, 0, 0, 0, 0, time.UTC).UnixMilli()),
		EndMs:                 domain.NewTimestamp(time.Date(2024, 2, 1, 0, 0, 0, 0, time.UTC).UnixMilli()),
	}); err == nil {
		t.Fatal("se esperaba rechazo por nocional estimado (50) < min_notional (100)")
	}
}

func TestFeeOverridesAndCRLFHashDeterminism(t *testing.T) {
	fees, err := LoadFeeTiers(filepath.Join(repoConfigDir(t), "system", "fee_tiers.yaml"))
	if err != nil {
		t.Fatalf("LoadFeeTiers falló: %v", err)
	}
	spec, err := ResolveFeeForSleeve(fees, "vip0_bnb", domain.VenueSpot, "PAXGUSDC")
	if err != nil {
		t.Fatalf("ResolveFeeForSleeve falló: %v", err)
	}
	if spec.TakerFeeRate.Value != domain.RateFromRaw(95_000) || spec.FeePayFactorBps != 7500 {
		t.Fatalf("override PAXGUSDC inesperado: %+v", spec)
	}

	// Normalización CRLF -> LF en TemplateSHA256
	lfBytes := []byte("line1\nline2\n")
	crlfBytes := []byte("line1\r\nline2\r\n")
	if SHA256NormalizedBytes(lfBytes) != SHA256NormalizedBytes(crlfBytes) {
		t.Fatal("SHA256NormalizedBytes debe producir el mismo hash entre CRLF y LF")
	}

	// KnownGaps sin sufijo Z debe fallar
	tmp := t.TempDir()
	badGap := filepath.Join(tmp, "gaps_bad.yaml")
	_ = os.WriteFile(badGap, []byte(`gaps:
  - venue: spot
    symbol: null
    start: "2020-11-30T06:00:00+00:00"
    end: "2020-11-30T07:00:00Z"
    reason: "sin Z"
`), 0o644)
	if _, err := LoadKnownGaps(badGap); err == nil {
		t.Fatal("LoadKnownGaps debía rechazar timestamp sin sufijo Z")
	}
}
