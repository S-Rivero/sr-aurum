package storage

import (
	"context"
	"errors"
	"sr-aurum/pkg/domain"
)

var ErrVolumeOverflow = errors.New("desborde de entero en acumulación de volumen (VolumeOverflow)")

func Resample(base []domain.Candle, targetTF domain.Timeframe) ([]domain.Candle, error) {
	candles, _, err := ResampleWithCounts(base, targetTF)
	return candles, err
}

func ResampleWithCounts(base []domain.Candle, targetTF domain.Timeframe) ([]domain.Candle, []int, error) {
	if len(base) == 0 {
		return nil, nil, nil
	}

	if targetTF == domain.TF1m {
		copies := make([]domain.Candle, len(base))
		copy(copies, base)
		counts := make([]int, len(base))
		for i := range counts {
			counts[i] = 1
		}
		return copies, counts, nil
	}

	durMs := targetTF.DurationMs()
	result := make([]domain.Candle, 0)
	counts := make([]int, 0)

	var currentBucketStart int64
	var accOpen, accHigh, accLow, accClose, accVol int64
	var count int
	var firstBucketStarted bool

	for _, c := range base {
		bucketStart := targetTF.BucketStart(c.Timestamp)
		if !firstBucketStarted {
			firstBucketStarted = true
			currentBucketStart = bucketStart
			accOpen = c.Open
			accHigh = c.High
			accLow = c.Low
			accClose = c.Close
			accVol = c.Volume
			count = 1
			continue
		}

		if bucketStart != currentBucketStart {
			// Emitir el bucket anterior
			result = append(result, domain.Candle{
				Timestamp: currentBucketStart,
				Open:      accOpen,
				High:      accHigh,
				Low:       accLow,
				Close:     accClose,
				Volume:    accVol,
			})
			counts = append(counts, count)

			// Iniciar nuevo bucket
			currentBucketStart = bucketStart
			accOpen = c.Open
			accHigh = c.High
			accLow = c.Low
			accClose = c.Close
			accVol = c.Volume
			count = 1
		} else {
			// Acumular en el bucket actual
			if c.High > accHigh {
				accHigh = c.High
			}
			if c.Low < accLow {
				accLow = c.Low
			}
			accClose = c.Close
			accVol += c.Volume
			count++
			if accVol < c.Volume {
				// Overflow de volumen
				return nil, nil, ErrVolumeOverflow
			}
		}
	}

	// Emitir el último bucket
	result = append(result, domain.Candle{
		Timestamp: currentBucketStart,
		Open:      accOpen,
		High:      accHigh,
		Low:       accLow,
		Close:     accClose,
		Volume:    accVol,
	})
	counts = append(counts, count)

	// Regla D5 Head Drop: descartar el primer bucket si no empieza en 00
	if len(result) > 0 && base[0].Timestamp != targetTF.BucketStart(base[0].Timestamp) {
		result = result[1:]
		counts = counts[1:]
	}

	// Regla D5 Tail Drop: descartar el último bucket si no termina completo
	if len(result) > 0 {
		lastBaseTs := base[len(base)-1].Timestamp
		if (lastBaseTs + 60000) % durMs != 0 {
			result = result[:len(result)-1]
			counts = counts[:len(counts)-1]
		}
	}

	return result, counts, nil
}

type FrameCache struct {
	Venue  domain.VenueType
	Symbol domain.Symbol
	Base   domain.CandleSeries
	Frames map[domain.Timeframe]domain.CandleSeries
	Gaps   []domain.Gap
}

func (fc *FrameCache) Get(tf domain.Timeframe) (domain.CandleSeries, bool) {
	if fc == nil || fc.Frames == nil {
		return domain.CandleSeries{}, false
	}
	s, ok := fc.Frames[tf]
	return s, ok
}

func LoadFrames(
	ctx context.Context,
	reader CandleReader,
	venue domain.VenueType,
	symbol domain.Symbol,
	fromTsMs, toTsMs int64,
	policy domain.GapPolicy,
	tfs ...domain.Timeframe,
) (*FrameCache, error) {
	// Floor to coarsest timeframe to reduce redundant reads
	if len(tfs) > 0 {
		fromTsMs = domain.FloorToCoarsestBucket(fromTsMs, tfs...)
	}

	baseCandles, err := reader.Load1m(ctx, venue, symbol, fromTsMs, toTsMs)
	if err != nil {
		return nil, err
	}

	baseSeries := domain.NewCandleSeries(venue, symbol, domain.TF1m, baseCandles)

	// Detectar huecos
	gaps, err := FindSeriesGaps(baseSeries, 60000, &fromTsMs, &toTsMs)
	if err != nil {
		return nil, err
	}

	if policy == domain.GapPolicyRaise && len(gaps) > 0 {
		return nil, &domain.GapError{Gaps: gaps}
	}

	fc := &FrameCache{
		Venue:  venue,
		Symbol: symbol,
		Base:   baseSeries,
		Frames: make(map[domain.Timeframe]domain.CandleSeries),
		Gaps:   gaps,
	}

	for _, tf := range tfs {
		if tf == domain.TF1m {
			fc.Frames[tf] = baseSeries
		} else {
			candles, _, err := ResampleWithCounts(baseCandles, tf)
			if err != nil {
				return nil, err
			}
			fc.Frames[tf] = domain.NewCandleSeries(venue, symbol, tf, candles)
		}
	}

	return fc, nil
}
