package storage

import (
	"context"
	"errors"
	"fmt"

	"sr-aurum/pkg/domain"
)

// ErrVolumeOverflow se retorna si la suma de volúmenes enteros supera math.MaxInt64.
var ErrVolumeOverflow = errors.New("desborde de entero en acumulación de volumen (VolumeOverflow)")

// Resample comprime un slice continuo de velas base (habitualmente de 1m) hacia un timeframe superior targetTF.
// Aplica estrictamente las reglas de descarte de cabeza incompleta (Partial Head Drop) y cola en formación (Open Tail Drop)
// de acuerdo con la Decisión D5 y el Invariante 1 (Sin Look-Ahead Bias).
func Resample(base []domain.Candle, targetTF domain.Timeframe) ([]domain.Candle, error) {
	candles, _, err := ResampleWithCounts(base, targetTF)
	return candles, err
}

// ResampleWithCounts ejecuta el resampleo y además retorna la cantidad de velas base (nBase)
// que integraron cada vela comprimida (útil para auditoría de minutos faltantes dentro de buckets).
func ResampleWithCounts(base []domain.Candle, targetTF domain.Timeframe) ([]domain.Candle, []int, error) {
	// TODO: Si targetTF == TF1m, retornar copia de base con counts llenos en 1.
	// Validar que base esté ordenado y alineado.
	// Agrupar por targetTF.BucketStart(c.Timestamp).
	// Descartar cabeza incompleta si el primer timestamp no es targetTF.IsFirstMinute(ts).
	// Descartar cola si la última vela del bucket no es targetTF.IsLastMinute(ts).
	// Guard de overflow en Volume: accVol > math.MaxInt64 - c.Volume -> ErrVolumeOverflow.
	if len(base) == 0 {
		return nil, nil, nil
	}
	return nil, nil, nil
}

// FrameCache almacena en RAM la serie base de 1m y las vistas comprimidas en timeframes superiores.
type FrameCache struct {
	Venue  domain.VenueType
	Symbol domain.Symbol
	Base   domain.CandleSeries
	Frames map[domain.Timeframe]domain.CandleSeries
	Gaps   []domain.Gap
}

// Get obtiene la serie correspondiente a tf si existe en el cache.
func (fc *FrameCache) Get(tf domain.Timeframe) (domain.CandleSeries, bool) {
	if fc == nil || fc.Frames == nil {
		return domain.CandleSeries{}, false
	}
	s, ok := fc.Frames[tf]
	return s, ok
}

// LoadFrames es el punto de entrada unificado para cargar un universo de timeframes en RAM (Decisión D4 y D7).
// Aplica FloorToCoarsestBucket para evitar descartes en el timeframe mayor, verifica huecos según GapPolicy,
// y realiza el resampleo determinista en memoria.
func LoadFrames(
	ctx context.Context,
	reader CandleReader,
	venue domain.VenueType,
	symbol domain.Symbol,
	fromTsMs, toTsMs int64,
	policy domain.GapPolicy,
	tfs ...domain.Timeframe,
) (*FrameCache, error) {
	// TODO:
	// 1. flooredFrom := domain.FloorToCoarsestBucket(fromTsMs, tfs...)
	// 2. baseCandles, err := reader.Load1m(ctx, venue, symbol, flooredFrom, toTsMs)
	// 3. Detectar huecos con FindGaps. Si hay huecos y policy == GapPolicyRaise -> retornar *GapError.
	// 4. Para cada tf in tfs -> resampled, err := Resample(baseCandles, tf).
	// 5. Retornar *FrameCache poblado.
	return nil, fmt.Errorf("LoadFrames no implementado")
}
