package domain

import (
	"fmt"
)

type Timeframe string

const (
	TF1m  Timeframe = "1m"
	TF3m  Timeframe = "3m"
	TF5m  Timeframe = "5m"
	TF15m Timeframe = "15m"
	TF30m Timeframe = "30m"
	TF1h  Timeframe = "1h"
	TF2h  Timeframe = "2h"
	TF4h  Timeframe = "4h"
	TF6h  Timeframe = "6h"
	TF8h  Timeframe = "8h"
	TF12h Timeframe = "12h"
	TF1d  Timeframe = "1d"
)

var AllTimeframes = []Timeframe{
	TF1m, TF3m, TF5m, TF15m, TF30m,
	TF1h, TF2h, TF4h, TF6h, TF8h, TF12h,
	TF1d,
}

func (tf Timeframe) String() string {
	return string(tf)
}

func (tf Timeframe) DurationMs() int64 {
	switch tf {
	case TF1m:
		return 60_000
	case TF3m:
		return 180_000
	case TF5m:
		return 300_000
	case TF15m:
		return 900_000
	case TF30m:
		return 1_800_000
	case TF1h:
		return 3_600_000
	case TF2h:
		return 7_200_000
	case TF4h:
		return 14_400_000
	case TF6h:
		return 21_600_000
	case TF8h:
		return 28_800_000
	case TF12h:
		return 43_200_000
	case TF1d:
		return 86_400_000
	default:
		return 0
	}
}

func (tf Timeframe) BucketStart(tsMs int64) int64 {
	durMs := tf.DurationMs()
	return (tsMs / durMs) * durMs
}

func (tf Timeframe) IsFirstMinute(tsMs int64) bool {
	durMs := tf.DurationMs()
	return tsMs%durMs == 0
}

func (tf Timeframe) IsLastMinute(tsMs int64) bool {
	durMs := tf.DurationMs()
	return (tsMs + 60_000)%durMs == 0
}

func ParseTimeframe(s string) (Timeframe, error) {
	switch s {
	case "1m", "3m", "5m", "15m", "30m", "1h", "2h", "4h", "6h", "8h", "12h", "1d":
		return Timeframe(s), nil
	default:
		return "", fmt.Errorf("timeframe no soportado: %s", s)
	}
}

func FloorToCoarsestBucket(fromTsMs int64, tfs ...Timeframe) int64 {
	if len(tfs) == 0 {
		return fromTsMs
	}

	maxDurMs := int64(0)
	for _, tf := range tfs {
		durMs := tf.DurationMs()
		if durMs > maxDurMs {
			maxDurMs = durMs
		}
	}

	if maxDurMs == 0 {
		return fromTsMs
	}

	return fromTsMs - fromTsMs%maxDurMs
}
