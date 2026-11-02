package storage

import (
	"context"
	"errors"
	"math"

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
		counts := make([]int, len(base))
		for i := range counts {
			counts[i] = 1
		}
		// Devolver copia de base
		copies := make([]domain.Candle, len(base))
		copy(copies, base)
		return copies, counts, nil
	}

	durMs := targetTF.DurationMs()
	var result []domain.Candle
	var counts []int

	// Inicializar variables para el primer bucket
	var currentBucketStart int64
	var firstCandle *domain.Candle
	var high, low, vol int64
	var open, close int64

	// Primero bucket
	currentBucketStart = targetTF.BucketStart(base[0].Timestamp)
	firstCandle = &base[0]
	open = base[0].Open
	high = base[0].High
	low = base[0].Low
	vol = base[0].Volume
	close = base[0].Close

	// Procesar velas
	for i := 1; i < len(base); i++ {
		c := base[i]
		bucketStart := targetTF.BucketStart(c.Timestamp)

		if bucketStart == currentBucketStart {
			// Mismo bucket, actualizar valores
			if c.High > high {
				high = c.High
			}
			if c.Low < low {
				low = c.Low
			}
			vol += c.Volume
			close = c.Close
		} else {
			// Nuevo bucket, guardar el anterior
			result = append(result, domain.Candle{
				Timestamp: currentBucketStart,
				Open:      open,
				High:      high,
				Low:       low,
				Close:     close,
				Volume:    vol,
			})
			counts = append(counts, 1)

			// Iniciar nuevo bucket
			currentBucketStart = bucketStart
			firstCandle = &c
			open = c.Open
			high = c.High
			low = c.Low
			vol = c.Volume
			close = c.Close
		}
	}

	// Procesar el último bucket
	if firstCandle != nil {
		// Verificar si el último bucket está completo
		bucketComplete := (base[len(base)-1].Timestamp + 60000) % durMs == 0
		if bucketComplete {
			result = append(result, domain.Candle{
				Timestamp: currentBucketStart,
				Open:      open,
				High:      high,
				Low:       low,
				Close:     close,
				Volume:    vol,
			})
			counts = append(counts, 1)
		}
	}

	// Aplicar D5 Head Drop: descartar primer bucket si no comienza en bucketStart
	if len(result) > 0 && base[0].Timestamp != currentBucketStart {
		result = result[1:]
		counts = counts[1:]
	}

	// Verificar desbordamiento de volumen
	for _, c := range result {
		if c.Volume < 0 || c.Volume > math.MaxInt64 {
			return nil, nil, ErrVolumeOverflow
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
	// Floor to coarsest timeframe
	fromTsMs = domain.FloorToCoarsestBucket(fromTsMs, tfs...)
	baseCandles, err := reader.Load1m(ctx, venue, symbol, fromTsMs, toTsMs)
	if err != nil {
		return nil, err
	}

	baseSeries := domain.NewCandleSeries(venue, symbol, domain.TF1m, baseCandles)

	// Find gaps in base series
	gaps, err := FindSeriesGaps(baseSeries, 60000, &fromTsMs, &toTsMs)
	if err != nil {
		return nil, err
	}

	// Check gap policy
	if policy == domain.GapPolicyRaise && len(gaps) > 0 {
		return nil, &domain.GapError{Gaps: gaps}
	}

	// Create FrameCache
	cache := &FrameCache{
		Venue:  venue,
		Symbol: symbol,
		Base:   baseSeries,
		Frames: make(map[domain.Timeframe]domain.CandleSeries),
		Gaps:   gaps,
	}

	// Resample each timeframe
	for _, tf := range tfs {
		candles, _, err := ResampleWithCounts(baseCandles, tf)
		if err != nil {
			return nil, err
		}
		series := domain.NewCandleSeries(venue, symbol, tf, candles)
		cache.Frames[tf] = series
	}

	return cache, nil
}
