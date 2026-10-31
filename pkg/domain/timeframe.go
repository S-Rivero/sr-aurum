package domain

import (
	"fmt"
)

// Timeframe representa un intervalo temporal discreto del catálogo cerrado.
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

// AllTimeframes contiene todos los timeframes soportados ordenados de menor a mayor duración.
var AllTimeframes = []Timeframe{
	TF1m, TF3m, TF5m, TF15m, TF30m,
	TF1h, TF2h, TF4h, TF6h, TF8h, TF12h,
	TF1d,
}

// String devuelve la representación textual del timeframe.
func (tf Timeframe) String() string {
	return string(tf)
}

// DurationMs devuelve la duración del timeframe en milisegundos.
func (tf Timeframe) DurationMs() int64 {
	// TODO: Implementar duración en milisegundos para cada timeframe (1m = 60000, etc.)
	return 0
}

// BucketStart calcula el timestamp inicial del bloque al que pertenece tsMs (anclado a Unix UTC).
func (tf Timeframe) BucketStart(tsMs int64) int64 {
	// TODO: Implementar cálculo de bucket start: (tsMs / durMs) * durMs
	return 0
}

// IsFirstMinute determina si tsMs corresponde al primer minuto del bucket.
func (tf Timeframe) IsFirstMinute(tsMs int64) bool {
	// TODO: Implementar validación: tsMs % durMs == 0
	return false
}

// IsLastMinute determina si tsMs corresponde al último minuto cerrado del bucket (ej. minuto 59 en 1h).
func (tf Timeframe) IsLastMinute(tsMs int64) bool {
	// TODO: Implementar validación: (tsMs + 60000) % durMs == 0
	return false
}

// ParseTimeframe valida y convierte un string en un Timeframe del catálogo.
func ParseTimeframe(s string) (Timeframe, error) {
	// TODO: Implementar validación y parseo contra el catálogo
	return "", fmt.Errorf("timeframe no soportado: %s", s)
}

// FloorToCoarsestBucket redondea hacia abajo fromTsMs al inicio del bucket del timeframe más grueso.
// Evita el descarte de la cabeza del timeframe mayor al cargar series compuestas (Decisión D7).
func FloorToCoarsestBucket(fromTsMs int64, tfs ...Timeframe) int64 {
	// TODO: Implementar búsqueda del timeframe con max DurationMs y redondeo hacia abajo
	return fromTsMs
}
