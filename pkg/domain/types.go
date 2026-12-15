package domain

import (
	"fmt"
	"math"
	"math/bits"
	"strconv"
	"strings"
)

// ============================================================================
// CONSTANTES GLOBALES Y ESCALAS DE PUNTO FIJO
// ============================================================================

// Scale es la escala de punto fijo estándar para precios, cantidades y montos monetarios.
// 1 unidad real = 100_000_000 unidades en crudo (10^8, satoshis / octas).
const Scale int64 = 100_000_000
const scaleFloat float64 = 100_000_000.0

// MinuteInMs representa la duración exacta de 1 minuto en milisegundos (60.000 ms).
const MinuteInMs int64 = 60_000

// BpsScale representa el denominador de puntos básicos (10.000 bps = 100%).
const BpsScale int64 = 10_000

// Side representa la dirección de una orden o posición (Long o Short).
type Side uint8

// Direcciones de operación soportadas para órdenes y posiciones.
const (
	SideLong Side = iota + 1
	SideShort
)

// String devuelve la representación textual de Side ("LONG", "SHORT" o "UNKNOWN").
func (s Side) String() string {
	switch s {
	case SideLong:
		return "LONG"
	case SideShort:
		return "SHORT"
	default:
		return "UNKNOWN"
	}
}

// IsValid verifica si Side es SideLong o SideShort.
func (s Side) IsValid() bool {
	return s == SideLong || s == SideShort
}

// ============================================================================
// 1. TIPOS MONETARIOS Y NUMÉRICOS CENTRALIZADOS (Requisitos 2a, 2b y 2c)
// ============================================================================

// Price representa un precio unitario de mercado en escala fija de 1e-8.
// No se puede sumar con cantidades (Qty) ni con saldos (Amount) de forma directa.
type Price int64

// Qty representa un volumen o cantidad de activo (ej. 0.05 BTC) en escala de 1e-8.
type Qty int64

// Amount representa dinero, saldo en caja, margen, comisiones o nocional en escala de 1e-8.
type Amount int64

// Timestamp representa una estampa de tiempo en milisegundos Unix UTC.
type Timestamp int64

// Rate representa una tasa porcentual o ratio en escala fija de 1e-8 (ej. funding rate).
// Admite valores positivos o negativos.
type Rate int64

// VenueType representa el tipo de venue o mercado (ej. spot o usdm_perp).
type VenueType string

// Venues oficiales soportados por el motor (Spot y USD-M Perpetuos).
const (
	VenueSpot VenueType = "spot"
	VenuePerp VenueType = "usdm_perp"
)

// Symbol representa un ticker normalizado de instrumento (ej. BTCUSDT).
type Symbol string

// MarketRegime clasifica el régimen macro de mercado de un período histórico según su retorno Buy & Hold.
type MarketRegime string

// Regímenes de mercado soportados para categorización de períodos y agregación de resultados en research.
const (
	RegimeBull    MarketRegime = "BULL"
	RegimeBear    MarketRegime = "BEAR"
	RegimeLateral MarketRegime = "LATERAL"
)

// String devuelve la representación textual canónica del régimen de mercado ("BULL", "BEAR" o "LATERAL").
func (r MarketRegime) String() string {
	return string(r)
}

// IsValid verifica si MarketRegime corresponde a RegimeBull, RegimeBear o RegimeLateral.
func (r MarketRegime) IsValid() bool {
	return r == RegimeBull || r == RegimeBear || r == RegimeLateral
}

// ============================================================================
// 2. IDENTIFICADORES OPACOS Y RESTRINGIDOS (Requisito 2c)
// ============================================================================

// OrderID representa un identificador único de orden.
// Su campo interno es privado: no permite operaciones matemáticas (+, -, *, /)
// y puede migrar de int64 a string (ej. UUID o Binance clientOrderId) sin romper el código.
type OrderID struct {
	id string
}

// NewOrderID crea un OrderID a partir de una cadena o identificador de exchange.
func NewOrderID(id string) OrderID {
	return OrderID{id: id}
}

// OrderIDFromInt genera un OrderID a partir de un entero determinístico.
func OrderIDFromInt(id int64) OrderID {
	return OrderID{id: strconv.FormatInt(id, 10)}
}

// String devuelve la representación textual del OrderID.
func (o OrderID) String() string {
	return o.id
}

// IsEmpty indica si el identificador no ha sido inicializado.
func (o OrderID) IsEmpty() bool {
	return o.id == ""
}

// TradeID representa el identificador único de una operación ejecutada.
type TradeID struct {
	id string
}

// NewTradeID crea un TradeID a partir de una cadena.
func NewTradeID(id string) TradeID {
	return TradeID{id: id}
}

// TradeIDFromInt crea un TradeID a partir de un entero.
func TradeIDFromInt(id int64) TradeID {
	return TradeID{id: strconv.FormatInt(id, 10)}
}

// String devuelve la representación textual del TradeID.
func (t TradeID) String() string {
	return t.id
}

// ============================================================================
// 3. PRIMITIVAS Y CONSTRUCTORES UNIVERSALES (Requisito 2b)
// ============================================================================

// NewPrice crea un Price a partir de un float64 con redondeo estricto.
func NewPrice(f float64) Price {
	return Price(math.Round(f * scaleFloat))
}

// PriceFromRaw crea un Price directamente desde su valor entero crudo (1e-8).
func PriceFromRaw(raw int64) Price {
	return Price(raw)
}

// NewQty crea un Qty a partir de un float64 con redondeo estricto.
func NewQty(f float64) Qty {
	return Qty(math.Round(f * scaleFloat))
}

// QtyFromRaw crea un Qty directamente desde su valor entero crudo (1e-8).
func QtyFromRaw(raw int64) Qty {
	return Qty(raw)
}

// NewAmount crea un Amount a partir de un float64 con redondeo estricto.
func NewAmount(f float64) Amount {
	return Amount(math.Round(f * scaleFloat))
}

// AmountFromRaw crea un Amount directamente desde su valor entero crudo (1e-8).
func AmountFromRaw(raw int64) Amount {
	return Amount(raw)
}

// NewTimestamp crea un Timestamp desde milisegundos Unix.
func NewTimestamp(ms int64) Timestamp {
	return Timestamp(ms)
}

// NewRate crea un Rate a partir de un float64 con redondeo estricto.
func NewRate(f float64) Rate {
	return Rate(math.Round(f * scaleFloat))
}

// RateFromRaw crea un Rate directamente desde su valor entero crudo (1e-8).
func RateFromRaw(raw int64) Rate {
	return Rate(raw)
}

// NewVenueType valida y normaliza un tipo de venue ("spot" o "usdm_perp").
func NewVenueType(s string) (VenueType, error) {
	v := VenueType(strings.ToLower(strings.TrimSpace(s)))
	if !v.IsValid() {
		return "", fmt.Errorf("venue inválido '%s': debe ser 'spot' o 'usdm_perp'", s)
	}
	return v, nil
}

// NewSymbol valida y normaliza un símbolo (5..20 caracteres en mayúsculas).
func NewSymbol(s string) (Symbol, error) {
	trimmed := strings.ToUpper(strings.TrimSpace(s))
	if len(trimmed) < 5 || len(trimmed) > 20 {
		return "", fmt.Errorf("símbolo inválido '%s': longitud debe estar entre 5 y 20 caracteres", s)
	}
	return Symbol(trimmed), nil
}

// ============================================================================
// 4. MÉTODOS Y OPERACIONES SEGURAS (Requisitos 2a y 2c)
// ============================================================================

// --- Métodos para Price ---

// Raw retorna el valor entero subyacente del precio en escala fija 1e-8.
func (p Price) Raw() int64 {
	return int64(p)
}

// ToFloat convierte el precio a float64 exclusivamente para indicadores o formateo (nunca en dinero).
func (p Price) ToFloat() float64 {
	return float64(p) / scaleFloat
}

// String formatea el precio con 8 decimales fijos para visualización y logs.
func (p Price) String() string {
	return fmt.Sprintf("%.8f", p.ToFloat())
}

// Mul calcula el nocional resultante: (Price * Qty) / Scale.
// Utiliza registros nativos de 128 bits para evitar overflow si los valores son altos.
func (p Price) Mul(q Qty) Amount {
	return Amount(MulDiv(int64(p), int64(q), Scale))
}

// QuantizeFloor redondea el precio hacia abajo al múltiplo exacto de tickSize.
// Si tickSize <= 0, retorna el precio sin cambios.
func (p Price) QuantizeFloor(tickSize Price) Price {
	if tickSize <= 0 {
		return p
	}
	rem := p % tickSize
	if rem < 0 {
		rem += tickSize
	}
	return p - rem
}

// QuantizeCeil redondea el precio hacia arriba al múltiplo exacto de tickSize.
// Si tickSize <= 0, retorna el precio sin cambios.
func (p Price) QuantizeCeil(tickSize Price) Price {
	if tickSize <= 0 {
		return p
	}
	rem := p % tickSize
	if rem < 0 {
		rem += tickSize
	}
	if rem == 0 {
		return p
	}
	return p + (tickSize - rem)
}

// --- Métodos para Qty ---

// Raw retorna el valor entero subyacente de la cantidad en escala fija 1e-8.
func (q Qty) Raw() int64 {
	return int64(q)
}

// ToFloat convierte la cantidad a float64 exclusivamente para lectura de indicadores o formateo.
func (q Qty) ToFloat() float64 {
	return float64(q) / scaleFloat
}

// String formatea la cantidad con 8 decimales fijos para visualización y logs.
func (q Qty) String() string {
	return fmt.Sprintf("%.8f", q.ToFloat())
}

// Add suma dos cantidades en escala fija 1e-8.
func (q Qty) Add(other Qty) Qty {
	return q + other
}

// Sub resta other a la cantidad actual en escala fija 1e-8.
func (q Qty) Sub(other Qty) Qty {
	return q - other
}

// QuantizeFloor redondea la cantidad hacia abajo al múltiplo exacto de lotSize.
// Si lotSize <= 0, retorna la cantidad sin cambios.
func (q Qty) QuantizeFloor(lotSize Qty) Qty {
	if lotSize <= 0 {
		return q
	}
	rem := q % lotSize
	if rem < 0 {
		rem += lotSize
	}
	return q - rem
}

// --- Métodos para Amount ---

// Raw retorna el valor entero subyacente del monto en escala fija 1e-8.
func (a Amount) Raw() int64 {
	return int64(a)
}

// ToFloat convierte el monto a float64 exclusivamente para métricas finales o formateo (nunca en contabilidad).
func (a Amount) ToFloat() float64 {
	return float64(a) / scaleFloat
}

// String formatea el monto monetario con 8 decimales fijos.
func (a Amount) String() string {
	return fmt.Sprintf("%.8f", a.ToFloat())
}

// Add suma dos montos monetarios en escala fija 1e-8.
func (a Amount) Add(other Amount) Amount {
	return a + other
}

// Sub resta other al monto monetario actual en escala fija 1e-8.
func (a Amount) Sub(other Amount) Amount {
	return a - other
}

// MulRate multiplica un Amount por una tasa en float (ej. comisión de 0.0004 = 0.04%).
func (a Amount) MulRate(rate float64) Amount {
	rateRaw := int64(math.Round(rate * scaleFloat))
	return Amount(MulDiv(int64(a), rateRaw, Scale))
}

// --- Métodos para Timestamp ---

// Raw retorna el valor entero Unix UTC en milisegundos.
func (t Timestamp) Raw() int64 {
	return int64(t)
}

// Add suma una duración en milisegundos a la marca temporal.
func (t Timestamp) Add(ms int64) Timestamp {
	return t + Timestamp(ms)
}

// Sub calcula la diferencia en milisegundos entre dos marcas temporales (t - other).
func (t Timestamp) Sub(other Timestamp) int64 {
	return int64(t - other)
}

// --- Métodos para Rate ---

// Raw retorna el valor entero subyacente de la tasa en escala fija 1e-8.
func (r Rate) Raw() int64 {
	return int64(r)
}

// ToFloat convierte la tasa a float64 exclusivamente para cálculo de indicadores o formateo.
func (r Rate) ToFloat() float64 {
	return float64(r) / scaleFloat
}

// String formatea la tasa con 8 decimales fijos.
func (r Rate) String() string {
	return fmt.Sprintf("%.8f", r.ToFloat())
}

// --- Métodos para VenueType ---

// String devuelve la representación textual canónica del venue ("spot" o "usdm_perp").
func (v VenueType) String() string {
	return string(v)
}

// IsValid verifica si VenueType corresponde a VenueSpot o VenuePerp.
func (v VenueType) IsValid() bool {
	return v == VenueSpot || v == VenuePerp
}

// --- Métodos para Symbol ---

// String devuelve el ticker normalizado del símbolo como cadena.
func (s Symbol) String() string {
	return string(s)
}

// ============================================================================
// 5. ARITMÉTICA EXACTA DE 128 BITS (Hardware Accelerated)
// ============================================================================

// MulDiv calcula (a * b) / div sin desborde intermedio.
// Si ambos números son de 64 bits, su producto cabe exactamente en un entero de 128 bits.
func MulDiv(a, b, div int64) int64 {
	if a == 0 || b == 0 {
		return 0
	}
	if div == 0 {
		panic("domain.MulDiv: división por cero")
	}

	// Manejo seguro del signo
	negative := false
	if a < 0 {
		negative = !negative
		a = -a
	}
	if b < 0 {
		negative = !negative
		b = -b
	}
	if div < 0 {
		negative = !negative
		div = -div
	}

	// Multiplicación completa de 64x64 bits -> resultado exacto en 128 bits (hi, lo)
	hi, lo := bits.Mul64(uint64(a), uint64(b))

	// División de 128 bits por 64 bits
	q, _ := bits.Div64(hi, lo, uint64(div))

	res := int64(q)
	if negative {
		return -res
	}
	return res
}

// MulDivCeil calcula ceil((a * b) / div) hacia +infinito sin desborde intermedio de 64 bits.
// Si existe resto positivo y el resultado no es negativo, incrementa el cociente en 1 unidad.
func MulDivCeil(a, b, div int64) int64 {
	if a == 0 || b == 0 {
		return 0
	}
	if div == 0 {
		panic("domain.MulDivCeil: división por cero")
	}

	negative := false
	if a < 0 {
		negative = !negative
		a = -a
	}
	if b < 0 {
		negative = !negative
		b = -b
	}
	if div < 0 {
		negative = !negative
		div = -div
	}

	hi, lo := bits.Mul64(uint64(a), uint64(b))
	q, rem := bits.Div64(hi, lo, uint64(div))
	if rem > 0 && !negative {
		q++
	}

	res := int64(q)
	if negative {
		return -res
	}
	return res
}
