package runtime

import (
	"math"
	"path/filepath"
	"testing"
	"time"

	"sr-aurum/internal/config"
	"sr-aurum/pkg/domain"
)

func buildMultiRegime1mCandles(startMs int64, totalDays int) []domain.Candle {
	totalMinutes := totalDays * 24 * 60
	candles := make([]domain.Candle, totalMinutes)
	price := 30000.0
	for i := 0; i < totalMinutes; i++ {
		day := float64(i) / (24.0 * 60.0)
		var drift, amp float64
		switch {
		case day < 30: // Bull trend
			drift = 0.000025
			amp = 0.0018
		case day < 55: // Lateral chop
			drift = 0.0
			amp = 0.0028
		default: // Bear trend with weak bounces
			drift = -0.000030
			amp = 0.0022
		}
		osc := amp * math.Sin(2.0*math.Pi*float64(i)/(8.0*60.0))
		nextClose := price * (1.0 + drift + osc*0.08)
		if nextClose < 5000.0 {
			nextClose = 5000.0
		}
		openP := price
		closeP := nextClose
		highP := math.Max(openP, closeP) * 1.0012
		lowP := math.Min(openP, closeP) * 0.9988
		vol := 8.0 + 4.0*math.Sin(2.0*math.Pi*float64(i)/(4.0*60.0))
		if day >= 55 && osc > 0 {
			vol = 3.5 // Weak bounce volume to exercise VOLUME_RATIO < 1.0
		}
		candles[i] = domain.Candle{
			Timestamp: domain.Timestamp(startMs + int64(i)*domain.MinuteInMs),
			Open:      domain.NewPrice(openP),
			High:      domain.NewPrice(highP),
			Low:       domain.NewPrice(lowP),
			Close:     domain.NewPrice(closeP),
			Volume:    domain.NewQty(vol),
		}
		price = nextClose
	}
	return candles
}

func TestUsr00000002ProfilesValidationAndCompilation(t *testing.T) {
	cfgDir := filepath.Join("..", "..", "config")
	t.Setenv("AURUM_ACTIVE_PROFILE", "")

	// Pre-holdout window to validate instrument specs without touching holdout data.
	startMs := domain.NewTimestamp(time.Date(2022, 7, 1, 0, 0, 0, 0, time.UTC).UnixMilli())
	endMs := domain.NewTimestamp(time.Date(2023, 10, 1, 0, 0, 0, 0, time.UTC).UnixMilli())

	profiles := []struct {
		ref           string
		expectedLabel string
		expectedSlv   int
	}{
		{"usr_00000002/prof_00000001", "cand_moderado_50_50_sin_switch", 3},
		{"usr_00000002/prof_00000002", "cand_agresivo_switch_0d_100pct", 3},
		{"usr_00000002/prof_00000003", "cand_archivado_35_35_30_cuentas_1000usd", 3},
	}

	for _, tc := range profiles {
		t.Run(tc.ref, func(t *testing.T) {
			// Anti-IDOR: usr_00000001 cannot load usr_00000002 profiles.
			if _, err := config.LoadAndResolveProfile(config.LoadOptions{
				ConfigDirOverride:     cfgDir,
				CallerUserID:          "usr_00000001",
				ActiveProfileOverride: tc.ref,
				StartMs:               startMs,
				EndMs:                 endMs,
			}); err == nil {
				t.Fatalf("anti-IDOR falló: usr_00000001 pudo cargar %s", tc.ref)
			}

			rp, err := config.LoadAndResolveProfile(config.LoadOptions{
				ConfigDirOverride:     cfgDir,
				CallerUserID:          "usr_00000002",
				ActiveProfileOverride: tc.ref,
				StartMs:               startMs,
				EndMs:                 endMs,
			})
			if err != nil {
				t.Fatalf("LoadAndResolveProfile(%s) falló: %v", tc.ref, err)
			}
			if rp.Label != tc.expectedLabel {
				t.Fatalf("label = %q, esperado %q", rp.Label, tc.expectedLabel)
			}
			if rp.FeeTier != "vip0_no_bnb" {
				t.Fatalf("fee_tier = %q, esperado vip0_no_bnb", rp.FeeTier)
			}
			if !rp.PessimisticMode {
				t.Fatalf("pessimistic_mode debe ser true en %s", tc.ref)
			}
			if len(rp.Sleeves) != tc.expectedSlv {
				t.Fatalf("sleeves = %d, esperado %d", len(rp.Sleeves), tc.expectedSlv)
			}

			compiled, err := CompileProfile(rp)
			if err != nil {
				t.Fatalf("CompileProfile(%s) falló: %v", tc.ref, err)
			}
			if len(compiled) != tc.expectedSlv {
				t.Fatalf("compiled sleeves = %d, esperado %d", len(compiled), tc.expectedSlv)
			}
		})
	}
}

func TestUsr00000002MultiTFTruncationInvarianceZeroLookahead(t *testing.T) {
	cfgDir := filepath.Join("..", "..", "config")
	t.Setenv("AURUM_ACTIVE_PROFILE", "")

	winStart := domain.NewTimestamp(time.Date(2022, 7, 1, 0, 0, 0, 0, time.UTC).UnixMilli())
	winEnd := domain.NewTimestamp(time.Date(2023, 10, 1, 0, 0, 0, 0, time.UTC).UnixMilli())

	rpMod, err := config.LoadAndResolveProfile(config.LoadOptions{
		ConfigDirOverride:     cfgDir,
		CallerUserID:          "usr_00000002",
		ActiveProfileOverride: "usr_00000002/prof_00000001",
		StartMs:               winStart,
		EndMs:                 winEnd,
	})
	if err != nil {
		t.Fatalf("LoadAndResolveProfile(prof_00000001) falló: %v", err)
	}
	rpArch, err := config.LoadAndResolveProfile(config.LoadOptions{
		ConfigDirOverride:     cfgDir,
		CallerUserID:          "usr_00000002",
		ActiveProfileOverride: "usr_00000002/prof_00000003",
		StartMs:               winStart,
		EndMs:                 winEnd,
	})
	if err != nil {
		t.Fatalf("LoadAndResolveProfile(prof_00000003) falló: %v", err)
	}

	sleeves := append(append([]config.ResolvedSleeve{}, rpMod.Sleeves...), rpArch.Sleeves[1])

	// 85 días de 1m (122.400 velas); truncamos en el día 68 + 5h 17m (corte en mitad de vela 4h/8h/1d)
	// para comprobar 0% lookahead incluso con barras superiores incompletas.
	startMs := time.Date(2023, 1, 1, 0, 0, 0, 0, time.UTC).UnixMilli()
	full1m := buildMultiRegime1mCandles(startMs, 85)
	cutIdx := 68*24*60 + 5*60 + 17
	trunc1m := full1m[:cutIdx]
	cutoffTs := trunc1m[len(trunc1m)-1].Timestamp

	for _, slv := range sleeves {
		t.Run(slv.Label, func(t *testing.T) {
			cs, err := CompileSleeve(slv)
			if err != nil {
				t.Fatalf("CompileSleeve(%s) falló: %v", slv.Label, err)
			}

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

			// Todas las entradas de ledger hasta cutoffTs deben coincidir bit a bit.
			var fullBefore, truncBefore int
			for _, e := range tlFull.Ledger.Entries {
				if e.Timestamp <= cutoffTs {
					fullBefore++
				}
			}
			for _, e := range tlTrunc.Ledger.Entries {
				if e.Timestamp <= cutoffTs {
					truncBefore++
				}
			}
			if fullBefore != truncBefore {
				t.Fatalf("LOOKAHEAD detectado en %s: ledger entries <= cutoff: full=%d vs trunc=%d", slv.Label, fullBefore, truncBefore)
			}
			for i := 0; i < truncBefore; i++ {
				ef := tlFull.Ledger.Entries[i]
				et := tlTrunc.Ledger.Entries[i]
				if ef != et {
					t.Fatalf("LOOKAHEAD detectado en %s entrada[%d]: full=%+v vs trunc=%+v", slv.Label, i, ef, et)
				}
			}

			// Todas las muestras de equity hasta cutoffTs deben coincidir bit a bit.
			var samplesFull, samplesTrunc int
			for _, s := range tlFull.Sampler.Samples {
				if s.Timestamp <= cutoffTs {
					samplesFull++
				}
			}
			for _, s := range tlTrunc.Sampler.Samples {
				if s.Timestamp <= cutoffTs {
					samplesTrunc++
				}
			}
			if samplesFull != samplesTrunc {
				t.Fatalf("LOOKAHEAD detectado en %s: equity samples <= cutoff: full=%d vs trunc=%d", slv.Label, samplesFull, samplesTrunc)
			}
			for i := 0; i < samplesTrunc; i++ {
				sf := tlFull.Sampler.Samples[i]
				st := tlTrunc.Sampler.Samples[i]
				if sf != st {
					t.Fatalf("LOOKAHEAD detectado en %s sample[%d]: full=%+v vs trunc=%+v", slv.Label, i, sf, st)
				}
			}
		})
	}
}
