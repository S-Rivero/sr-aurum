package domain

import (
	"fmt"
	"strings"
)

// Gap representa un hueco de datos en la grilla temporal uniforme.
// Los límites son [StartMs, EndMs), donde StartMs es la primera vela faltante
// y EndMs es la primera vela presente posterior al hueco (o el fin del rango pedido).
type Gap struct {
	StartMs Timestamp // Primera vela faltante (inclusivo)
	EndMs   Timestamp // Fin del hueco (exclusivo)
	Missing int64     // Cantidad de velas faltantes: (EndMs - StartMs) / stepMs
}

// GapPolicy define el comportamiento ante la detección de huecos en una serie.
type GapPolicy string

// Políticas soportadas ante la detección de huecos en una serie temporal.
const (
	// GapPolicyRaise detiene la ejecución inmediatamente retornando un *GapError.
	GapPolicyRaise GapPolicy = "raise"
	// GapPolicyAllow permite la carga con huecos, adjuntando la lista de gaps en el cache/reporte.
	GapPolicyAllow GapPolicy = "allow"
)

// GapError es el error retornado cuando una serie contiene huecos y la política es GapPolicyRaise.
type GapError struct {
	Gaps    []Gap
	Message string
}

// Error formatea la descripción legible del error por huecos temporales detectados.
func (e *GapError) Error() string {
	if e.Message != "" {
		return e.Message
	}
	var totalMissing int64
	for _, g := range e.Gaps {
		totalMissing += g.Missing
	}
	return fmt.Sprintf("serie temporal con %d huecos (%d velas faltantes)", len(e.Gaps), totalMissing)
}

// TotalMissing calcula la suma total de velas faltantes en el error.
func (e *GapError) TotalMissing() int64 {
	var total int64
	for _, g := range e.Gaps {
		total += g.Missing
	}
	return total
}

// KnownGap modela un hueco documentado y explicado (ej. por mantenimiento de Binance).
type KnownGap struct {
	Venue   VenueType // Venue específico (VenueSpot, VenuePerp) o vacío para comodín/all
	Symbol  Symbol    // Símbolo específico ("BTCUSDT") o vacío para comodín/all
	StartMs Timestamp // Inicio del mantenimiento (inclusivo)
	EndMs   Timestamp // Fin del mantenimiento (exclusivo)
	Reason  string    // Justificación del hueco
}

// Matches verifica si un Gap detectado en una serie dada coincide con el KnownGap documentado.
func (k KnownGap) Matches(venue VenueType, symbol Symbol, g Gap) bool {
	if k.Venue != "" && !strings.EqualFold(string(k.Venue), string(venue)) {
		return false
	}
	if k.Symbol != "" && !strings.EqualFold(string(k.Symbol), string(symbol)) {
		return false
	}
	// Coincidencia temporal: el gap detectado cae dentro del intervalo documentado
	return g.StartMs >= k.StartMs && g.EndMs <= k.EndMs
}
