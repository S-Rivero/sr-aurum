package storage

import (
	"context"
	"errors"
	"math"

	"sr-aurum/pkg/domain"
)

// ErrVolumeOverflow indica un desborde de entero al acumular el volumen de un bucket de velas.
var ErrVolumeOverflow = errors.New("desborde de entero en acumulación de volumen (VolumeOverflow)")

// Resample sintetiza una serie de velas a un timeframe superior descartando head incompleto y tail en formación.
// Asigna dinámicamente la memoria necesaria en el heap para el slice de salida.
func Resample(base []domain.Candle, targetTF domain.Timeframe) ([]domain.Candle, error) {
	return ResampleInto(nil, base, targetTF)
}

// ResampleInto resamplea reutilizando la capacidad prealocada de dst para lograr 0 allocs/op en el hot path.
// Si cap(dst) es suficiente para albergar las velas agregadas, reutiliza la memoria sin alocar en el heap.
func ResampleInto(dst []domain.Candle, base []domain.Candle, targetTF domain.Timeframe) ([]domain.Candle, error) {
	candles, _, err := resampleCore(dst, nil, base, targetTF, false)
	return candles, err
}

// ResampleWithCounts resamplea velas y además retorna la cantidad de velas base de 1m acumuladas en cada bucket.
func ResampleWithCounts(base []domain.Candle, targetTF domain.Timeframe) ([]domain.Candle, []int, error) {
	return ResampleWithCountsInto(nil, nil, base, targetTF)
}

// ResampleWithCountsInto resamplea reutilizando dst (para velas) y dstCounts (para conteos).
// Permite ejecución Zero-Alloc completa cuando ambos buffers prealocados tienen capacidad suficiente.
func ResampleWithCountsInto(dst []domain.Candle, dstCounts []int, base []domain.Candle, targetTF domain.Timeframe) ([]domain.Candle, []int, error) {
	return resampleCore(dst, dstCounts, base, targetTF, true)
}

func resampleCore(dst []domain.Candle, dstCounts []int, base []domain.Candle, targetTF domain.Timeframe, trackCounts bool) ([]domain.Candle, []int, error) {
	if len(base) == 0 {
		return dst[:0], dstCounts[:0], nil
	}

	if targetTF == domain.TF1m {
		n := len(base)
		result := dst[:0]
		if cap(result) >= n {
			result = result[:n]
		} else {
			result = make([]domain.Candle, n)
		}
		copy(result, base)

		var counts []int
		if trackCounts {
			counts = dstCounts[:0]
			if cap(counts) >= n {
				counts = counts[:n]
			} else {
				counts = make([]int, n)
			}
			for i := range counts {
				counts[i] = 1
			}
		}
		return result, counts, nil
	}

	durMs := targetTF.DurationMs()
	approxCap := len(base)/int(durMs/60000) + 2

	result := dst[:0]
	if cap(result) < approxCap {
		result = make([]domain.Candle, 0, approxCap)
	}

	var counts []int
	if trackCounts {
		counts = dstCounts[:0]
		if cap(counts) < approxCap {
			counts = make([]int, 0, approxCap)
		}
	}

	currentBucketStart := targetTF.BucketStart(base[0].Timestamp)
	nextBucketStart := currentBucketStart + domain.Timestamp(durMs)
	open := base[0].OpenPrice()
	high := base[0].HighPrice()
	low := base[0].LowPrice()
	close := base[0].ClosePrice()
	accVol := base[0].VolumeQty()
	count := 1

	for i := 1; i < len(base); i++ {
		c := &base[i]

		if c.Timestamp >= nextBucketStart {
			// Emitir el bucket anterior
			result = append(result, domain.Candle{
				Timestamp: currentBucketStart,
				Open:      open,
				High:      high,
				Low:       low,
				Close:     close,
				Volume:    accVol,
			})
			if trackCounts {
				counts = append(counts, count)
			}

			// Iniciar nuevo bucket
			currentBucketStart = targetTF.BucketStart(c.Timestamp)
			nextBucketStart = currentBucketStart + domain.Timestamp(durMs)
			open = c.OpenPrice()
			high = c.HighPrice()
			low = c.LowPrice()
			close = c.ClosePrice()
			accVol = c.VolumeQty()
			count = 1
		} else {
			// Acumular dentro del bucket actual
			if c.HighPrice() > high {
				high = c.HighPrice()
			}
			if c.LowPrice() < low {
				low = c.LowPrice()
			}
			close = c.ClosePrice()

			if accVol > math.MaxInt64-c.VolumeQty() {
				return nil, nil, ErrVolumeOverflow
			}
			accVol += c.VolumeQty()
			count++
		}
	}

	// Emitir el último bucket
	result = append(result, domain.Candle{
		Timestamp: currentBucketStart,
		Open:      open,
		High:      high,
		Low:       low,
		Close:     close,
		Volume:    accVol,
	})
	if trackCounts {
		counts = append(counts, count)
	}

	// Regla D5 Head Drop: descartar el primer bucket si empezó a mitad de intervalo
	if len(result) > 0 && base[0].Timestamp != targetTF.BucketStart(base[0].Timestamp) {
		result = result[1:]
		if trackCounts {
			counts = counts[1:]
		}
	}

	// Regla D5/Invariante 1 Tail Drop: descartar el último bucket si no completó todos sus minutos
	if len(result) > 0 {
		lastBaseTs := base[len(base)-1].Timestamp
		if (int64(lastBaseTs)+60000)%durMs != 0 {
			result = result[:len(result)-1]
			if trackCounts {
				counts = counts[:len(counts)-1]
			}
		}
	}

	return result, counts, nil
}

// FrameCache almacena la serie base de 1m y sus proyecciones resampleadas multi-timeframe.
type FrameCache struct {
	Venue  domain.VenueType
	Symbol domain.Symbol
	Base   domain.CandleSeries
	Frames map[domain.Timeframe]domain.CandleSeries
	Gaps   []domain.Gap
}

// Get obtiene la serie resampleada para el timeframe solicitado si existe en el cache.
func (fc *FrameCache) Get(tf domain.Timeframe) (domain.CandleSeries, bool) {
	if fc == nil || fc.Frames == nil {
		return domain.CandleSeries{}, false
	}
	s, ok := fc.Frames[tf]
	return s, ok
}

// LoadFrames carga velas de 1m desde el repositorio, verifica huecos según la política y construye el cache multi-timeframe.
func LoadFrames(
	ctx context.Context,
	reader CandleReader,
	venue domain.VenueType,
	symbol domain.Symbol,
	fromTsMs, toTsMs domain.Timestamp,
	policy domain.GapPolicy,
	tfs ...domain.Timeframe,
) (*FrameCache, error) {
	floor := domain.FloorToCoarsestBucket(fromTsMs, tfs...)
	baseCandles, err := reader.Load1m(ctx, venue, symbol, floor, toTsMs)
	if err != nil {
		return nil, err
	}

	baseSeries := domain.NewCandleSeries(venue, symbol, domain.TF1m, baseCandles)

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
