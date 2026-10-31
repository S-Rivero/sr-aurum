package domain

import (
	"testing"
)

func TestTimeframeDuration(t *testing.T) {
	cases := []struct {
		tf       Timeframe
		expected int64
	}{
		{TF1m, 60_000},
		{TF3m, 180_000},
		{TF5m, 300_000},
		{TF15m, 900_000},
		{TF30m, 1_800_000},
		{TF1h, 3_600_000},
		{TF2h, 7_200_000},
		{TF4h, 14_400_000},
		{TF6h, 21_600_000},
		{TF8h, 28_800_000},
		{TF12h, 43_200_000},
		{TF1d, 86_400_000},
	}

	for _, c := range cases {
		dur := c.tf.DurationMs()
		if dur != c.expected {
			t.Errorf("Timeframe %s: esperado %d ms, obtenido %d ms", c.tf, c.expected, dur)
		}
	}
}

func TestTimeframeBucketStart(t *testing.T) {
	// 2024-01-01 10:23:45 UTC = 1704104625000 ms
	tsMs := int64(1704104625000)

	// 1h bucket start debe ser 10:00:00 UTC = 1704103200000
	h1Start := TF1h.BucketStart(tsMs)
	if h1Start != 1704103200000 {
		t.Fatalf("TF1h BucketStart: esperado 1704103200000, obtenido %d", h1Start)
	}

	// 4h bucket start: 10:23 cae en el bucket [08:00, 12:00) -> 08:00:00 = 1704096000000
	h4Start := TF4h.BucketStart(tsMs)
	if h4Start != 1704096000000 {
		t.Fatalf("TF4h BucketStart: esperado 1704096000000, obtenido %d", h4Start)
	}
}

func TestTimeframeBoundaries(t *testing.T) {
	// Minuto 10:00:00 UTC (1704103200000)
	min00 := int64(1704103200000)
	// Minuto 10:59:00 UTC (1704106740000)
	min59 := int64(1704106740000)
	// Minuto 10:15:00 UTC (1704104100000)
	min15 := int64(1704104100000)

	if !TF1h.IsFirstMinute(min00) {
		t.Fatal("10:00 debería ser FirstMinute de TF1h")
	}
	if TF1h.IsFirstMinute(min15) {
		t.Fatal("10:15 no debería ser FirstMinute de TF1h")
	}

	if !TF1h.IsLastMinute(min59) {
		t.Fatal("10:59 debería ser LastMinute de TF1h")
	}
	if TF1h.IsLastMinute(min15) {
		t.Fatal("10:15 no debería ser LastMinute de TF1h")
	}
}

func TestFloorToCoarsestBucket(t *testing.T) {
	// 10:23:00 UTC = 1704104580000
	tsMs := int64(1704104580000)

	// Con timeframes 1m, 15m, 4h -> el más grueso es 4h (08:00:00 UTC = 1704096000000)
	floored := FloorToCoarsestBucket(tsMs, TF1m, TF15m, TF4h)
	if floored != 1704096000000 {
		t.Fatalf("Esperado 1704096000000 (08:00 UTC), obtenido %d", floored)
	}

	// Con solo 1h -> redondea a 10:00:00 UTC = 1704103200000
	floored1h := FloorToCoarsestBucket(tsMs, TF1h)
	if floored1h != 1704103200000 {
		t.Fatalf("Esperado 1704103200000 (10:00 UTC), obtenido %d", floored1h)
	}
}
