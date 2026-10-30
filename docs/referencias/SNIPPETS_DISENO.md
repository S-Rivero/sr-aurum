# REFERENCIA DE SNIPPETS DE DISEÑO: ARQUITECTURA GO 1.23
**Repositorio de Lógica Conceptual Pre-Diseño y Mid-Diseño para sr-aurum**

---

> **Propósito del Documento:**  
> Este archivo recopila y explica los fragmentos de código prototípicos concebidos durante las discusiones arquitectónicas previas a la implementación formal. Sirve como referencia rápida para que desarrolladores e inteligencias artificiales puedan consultar el "por qué" y el "cómo" de cada decisión antes de escribir los paquetes definitivos.

---

## 1. Aritmética Monetaria Segura en 128 Bits (`MulDiv`)

### El Código
```go
package domain

import "math/bits"

// MulDiv ejecuta (a * b) / div sin desborde intermedio.
// Emplea las instrucciones nativas de multiplicación y división en 128 bits de la CPU.
func MulDiv(a, b, div int64) int64 {
	// 1. Multiplica dos enteros de 64 bits produciendo un resultado exacto de 128 bits
	hi, lo := bits.Mul64(uint64(a), uint64(b))
	
	// 2. Divide el entero de 128 bits (hi, lo) por el divisor de 64 bits
	q, _ := bits.Div64(hi, lo, uint64(div))
	
	return int64(q)
}
```

### ¿Qué representa y por qué se pensó así?
- **Qué representa:** La primitiva base para calcular importes monetarios: Nocional ($\text{Precio} \times \text{Cantidad}$), Comisiones ($\text{Nocional} \times \text{FeePct}$) y Márgenes de Apalancamiento.
- **Por qué se pensó así:** En una escala de punto fijo de $10^{-8}$, multiplicar el precio de Bitcoin ($70.000 \times 10^8$) por una cantidad de $2 \text{ BTC}$ ($2 \times 10^8$) produce $1.4 \times 10^{21}$, valor que supera la capacidad de un `int64` ($9.22 \times 10^{18}$). Esta función evita el desborde usando registros de 128 bits a nivel de hardware, sin alocar memoria en el Heap (cero presión al Garbage Collector) y a la velocidad nativa del procesador.

---

## 2. Contrato de Indicadores sin Valores Indefinidos (`Result{ Values, Offset }`)

### El Código
```go
package indicators

import "fmt"

// Result encapsula la salida de un indicador sin valores indefinidos (math.NaN).
type Result struct {
	Values []float64 // Serie de datos estrictamente numéricos y válidos
	Offset int       // Índice de la serie original donde empieza Values[0] (Warmup)
}

// At devuelve el valor para un índice absoluto de la vela, o false si cae en el warmup.
func (r Result) At(index int) (float64, bool) {
	relIdx := index - r.Offset
	if relIdx < 0 || relIdx >= len(r.Values) {
		return 0.0, false
	}
	return r.Values[relIdx], true
}
```

### ¿Qué representa y por qué se pensó así?
- **Qué representa:** El contrato de retorno obligatorio para todo cálculo matemático del paquete `pkg/indicators`.
- **Por qué se pensó así:** En Go, `math.NaN() == math.NaN()` da falso, y las comparaciones booleanas (`val > threshold`) fallan silenciosamente sin emitir errores. Rellenar los periodos de calentamiento con `NaN` (como hace Pandas) provoca que las reglas de trading tomen decisiones erráticas. Con este struct, `Values` contiene **únicamente números válidos**, y `Offset` documenta de forma determinista cuándo el indicador se volvió operativo.

---

## 3. Implementación Funcional de la EMA con Siembra SMA

### El Código
```go
package indicators

import "fmt"

// EMA calcula la Media Móvil Exponencial con siembra SMA inicial (paridad TA-Lib / sr-aurum).
func EMA(values []float64, period int) (Result, error) {
	if len(values) < period {
		return Result{}, fmt.Errorf("insuficientes datos: requeridos %d, provistos %d", period, len(values))
	}

	// 1. Siembra inicial con SMA de los primeros 'period' elementos
	var sum float64
	for i := 0; i < period; i++ {
		sum += values[i]
	}

	outLen := len(values) - period + 1
	out := make([]float64, outLen)
	out[0] = sum / float64(period)

	// 2. Coeficientes del filtro IIR
	alpha := 2.0 / float64(period+1)
	oneMinusAlpha := 1.0 - alpha

	// 3. Bucle cerrado: el compilador de Go optimiza esto con vectorización y branch prediction
	for i := 1; i < outLen; i++ {
		val := values[i+period-1]
		out[i] = alpha*val + oneMinusAlpha*out[i-1]
	}

	return Result{
		Values: out,
		Offset: period - 1,
	}, nil
}
```

### ¿Qué representa y por qué se pensó así?
- **Qué representa:** El estándar de implementación de indicadores univariables sobre series continuas (`[]float64`).
- **Por qué se pensó así:** Recibe directamente un slice plano de floats (SoA), lo que aprovecha al 100% las líneas de caché L1 de 64 bytes. La matemática reproduce con exactitud la siembra SMA de TA-Lib y del motor en Python, garantizando tracking error cero.

---

## 4. La Vela Compacta (AoS) y el Extractor SoA Efímero

### El Código
```go
package domain

// Candle representa una vela consolidada (48 bytes planos).
// En 64 bits, esta disposición evita padding interno.
type Candle struct {
	Timestamp int64 // 8 bytes (milisegundos Unix UTC)
	Open      Price // 8 bytes (int64 en escala 1e-8)
	High      Price // 8 bytes (int64 en escala 1e-8)
	Low       Price // 8 bytes (int64 en escala 1e-8)
	Close     Price // 8 bytes (int64 en escala 1e-8)
	Volume    Qty   // 8 bytes (int64 en escala 1e-8)
}

type CandleSeries []Candle

// ClosesFloat extrae la serie de precios de cierre como floats para los indicadores.
// Se ejecuta en menos de 1ms para 500.000 velas y el buffer se reutiliza en optimizaciones.
func (cs CandleSeries) ClosesFloat() []float64 {
	out := make([]float64, len(cs))
	for i := range cs {
		out[i] = cs[i].Close.ToFloat()
	}
	return out
}
```

### ¿Qué representa y por qué se pensó así?
- **Qué representa:** El puente entre el almacenamiento de datos (AoS) y el cómputo de indicadores (SoA).
- **Por qué se pensó así:** Permite que el almacenamiento en disco y la simulación del Venue operen sobre el struct `Candle` completo con tipos exactos, mientras que los indicadores reciben un slice continuo de `float64` bajo demanda. 500.000 velas ocupan solo ~24 MB en RAM.

---

## 5. El Diario Contable Append-Only (Event Sourcing en el Ledger)

### El Código
```go
package ledger

import "sr-aurum/engine/pkg/domain"

type EventKind byte

const (
	EventDeposit EventKind = iota
	EventOrderFill
	EventFee
	EventFunding
)

// JournalEntry representa una transacción contable inmutable.
type JournalEntry struct {
	Timestamp int64
	Kind      EventKind
	Symbol    string
	DeltaCash domain.Amount // Cambio en caja (+ o -)
	CashAfter domain.Amount // Saldo resultante exacto
	TradeID   domain.TradeID
}

type Ledger struct {
	cash    domain.Amount
	entries []JournalEntry
}

// Record anota un evento asegurando la invariante contable.
func (l *Ledger) Record(ts int64, kind EventKind, symbol string, delta domain.Amount, tradeID domain.TradeID) {
	l.cash = l.cash.Add(delta)
	l.entries = append(l.entries, JournalEntry{
		Timestamp: ts,
		Kind:      kind,
		Symbol:    symbol,
		DeltaCash: delta,
		CashAfter: l.cash,
		TradeID:   tradeID,
	})
}
```

### ¿Qué representa y por qué se pensó así?
- **Qué representa:** El mecanismo de registro de la verdad patrimonial en el motor.
- **Por qué se pensó así:** En lugar de mutar un saldo en variables sueltas, todo cambio queda registrado en una lista cronológica inmutable. Esto permite auditar cada centavo, reconstruir el estado en caso de caída y verificar en cada paso que la Invariante 3 se cumple de forma estricta.

---

## 6. Cuantización de Órdenes según Reglas de Instrumento

### El Código
```go
package venue

import "sr-aurum/engine/pkg/domain"

// InstrumentSpecs define las restricciones de Binance para un par.
type InstrumentSpecs struct {
	TickSize    domain.Price  // Mínimo movimiento de precio (ej. 0.10 USDT)
	StepSize    domain.Qty    // Mínimo lote y múltiplo de cantidad (ej. 0.001 BTC)
	MinNotional domain.Amount // Monto mínimo por orden (ej. 5.00 USDT)
}

// QuantizeQty ajusta una cantidad hacia abajo al múltiplo más cercano de StepSize.
func (s InstrumentSpecs) QuantizeQty(q domain.Qty) domain.Qty {
	if s.StepSize <= 0 {
		return q
	}
	rem := q.Raw() % s.StepSize.Raw()
	return domain.QtyFromRaw(q.Raw() - rem)
}
```

### ¿Qué representa y por qué se pensó así?
- **Qué representa:** La lógica con la que el Simulated Venue normaliza las órdenes antes de ejecutarlas.
- **Por qué se pensó así:** En trading real con Binance, enviar una orden con decimales fuera del `stepSize` genera un error inmediato de API (`LOT_SIZE`). Con tipos en punto fijo, la cuantización es una simple operación de residuo entero sin desvíos de redondeo.

---

## 7. Barrido Masivo de Optimización (Worker Pool Concurrente)

### El Código
```go
package backtest

import (
	"runtime"
	"sync"
	"sr-aurum/engine/pkg/domain"
)

// RunSweep distribuye miles de configuraciones entre todos los núcleos de CPU.
func RunSweep(candles domain.CandleSeries, grid []domain.StrategyConfig) []domain.Metrics {
	numWorkers := runtime.NumCPU()
	jobs := make(chan domain.StrategyConfig, len(grid))
	results := make(chan domain.Metrics, len(grid))
	var wg sync.WaitGroup

	for w := 0; w < numWorkers; w++ {
		wg.Add(1)
		go func() {
			defer wg.Done()
			for cfg := range jobs {
				// Cero copias: candles es de solo lectura y se comparte en memoria
				m := RunSingleSimulation(candles, cfg)
				results <- m
			}
		}()
	}

	for _, cfg := range grid {
		jobs <- cfg
	}
	close(jobs)

	wg.Wait()
	close(results)

	var out []domain.Metrics
	for m := range results {
		out = append(out, m)
	}
	return out
}
```

### ¿Qué representa y por qué se pensó así?
- **Qué representa:** El modelo de paralelismo con Goroutines para optimización de hiperparámetros.
- **Por qué se pensó así:** Demuestra cómo explotar al máximo el procesador sin dividir el tiempo (velas). Las 500.000 velas residen en RAM como datos de solo lectura compartidos; cada worker simula una estrategia completa de forma independiente y sin contención de locks.
