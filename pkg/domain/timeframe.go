package domain

import (
	"fmt"
)

// Timeframe representa el intervalo temporal discreto de agregación de una vela OHLCV.
// Todos los timeframes se anclan determinísticamente a la época Unix (1970-01-01 00:00:00 UTC).
type Timeframe string

// Catálogo de constantes Timeframe soportadas por el motor de sr-aurum.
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

// AllTimeframes contiene el catálogo exhaustivo de timeframes soportados por el motor.
var AllTimeframes = []Timeframe{
	TF1m, TF3m, TF5m, TF15m, TF30m,
	TF1h, TF2h, TF4h, TF6h, TF8h, TF12h,
	TF1d,
}

// String retorna la representación en cadena del Timeframe (ej. "1m", "1h").
func (tf Timeframe) String() string {
	return string(tf)
}

// DurationMs retorna la duración exacta del intervalo en milisegundos.
// Retorna 0 para timeframes desconocidos o no inicializados.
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

// BucketStart calcula el timestamp de apertura (inclusivo) del intervalo al que pertenece tsMs.
// Se calcula mediante aritmética modular de entero puro: tsMs - (tsMs % durMs).
func (tf Timeframe) BucketStart(tsMs Timestamp) Timestamp {
	dur := tf.DurationMs()
	if dur == 0 {
		return 0
	}
	return tsMs - Timestamp(int64(tsMs)%dur)
}

// IsFirstMinute determina si tsMs corresponde al primer minuto del intervalo (ej. :00 en 1h).
func (tf Timeframe) IsFirstMinute(tsMs Timestamp) bool {
	dur := tf.DurationMs()
	if dur == 0 {
		return false
	}
	return int64(tsMs)%dur == 0
}

// IsLastMinute determina si tsMs corresponde al último minuto cerrado del intervalo (ej. :59 en 1h).
// Crucial para la regla D5 de descarte de colas en formación (Tail Drop).
func (tf Timeframe) IsLastMinute(tsMs Timestamp) bool {
	dur := tf.DurationMs()
	if dur == 0 {
		return false
	}
	return (int64(tsMs)+60_000)%dur == 0
}

// ParseTimeframe convierte una cadena de texto al tipo fuertemente tipado Timeframe.
// Retorna error si el string no coincide con ninguno de AllTimeframes.
func ParseTimeframe(s string) (Timeframe, error) {
	for _, tf := range AllTimeframes {
		if string(tf) == s {
			return tf, nil
		}
	}
	return "", fmt.Errorf("timeframe no soportado: %s", s)
}

// FloorToCoarsestBucket calcula el límite inferior alineado al timeframe de mayor duración entre los solicitados.
// Evita el descarte del primer bloque completo por la regla D5 (Head Drop) al solicitar datos multi-timeframe.
func FloorToCoarsestBucket(fromTsMs Timestamp, tfs ...Timeframe) Timestamp {
	if len(tfs) == 0 {
		return fromTsMs
	}

	maxDuration := int64(0)
	var coarsest Timeframe

	for _, tf := range tfs {
		dur := tf.DurationMs()
		if dur > maxDuration {
			maxDuration = dur
			coarsest = tf
		}
	}

	if maxDuration == 0 {
		return fromTsMs
	}

	return coarsest.BucketStart(fromTsMs)
}
