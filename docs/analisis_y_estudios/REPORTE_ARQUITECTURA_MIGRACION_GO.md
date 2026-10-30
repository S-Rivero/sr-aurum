# REPORTE DE ARQUITECTURA: MIGRACIÓN DE SR-AURUM DE PYTHON A GO 1.23
**Documento Maestro de Diseño, Análisis de Memoria (AoS vs SoA), Concurrencia y Hoja de Ruta**

---

> **Aviso para Inteligencias Artificiales y Desarrolladores:**  
> Este documento contiene el contexto completo, las restricciones invariantes, los aprendizajes del sistema original en Python y las decisiones de bajo nivel para la construcción del nuevo motor de trading algorítmico en Go 1.23 (`sr-aurum/engine`). Léase como especificación fundacional antes de escribir o refactorizar cualquier módulo.

---

## 1. Identificación y Propósito del Proyecto

- **Nombre del Sistema:** `sr-aurum`
- **Operador:** Un solo operador (desarrollo independiente).
- **Capital de Operación:** USD 1.000 a USD 3.000.
- **Objetivo Formal de Negocio:** **Maximizar CAGR sujeto a una restricción estricta de Drawdown Máximo.**  
  *(Cualquier estrategia puede inflar el CAGR apalancándose hasta quebrar; el control del drawdown es lo que define si existe un edge cuantitativo real).*
- **Estado Actual:**
  - **Fase 1 (Python) CERRADA:** Store de velas 1m en SQLite (`market.db`) con precios en enteros exactos (1e-8), resampleo verificado, catálogo de 11 indicadores matemáticos verificados contra TA-Lib, árbol de reglas con evaluación de condiciones booleanas, e ingesta de dumps de Binance Data Vision.
  - **Research Exploratorio CERRADO:** 892 corridas de optimización sobre datos históricos. Conclusión: reducción del universo (cripto no dio edge robusto bajo las restricciones; pasó el cruce de EMAs diario sobre oro largo PAXG).
  - **Fase 2 EN CURSO:** Construcción del nuevo **Kernel de Alto Rendimiento en Go 1.23** (`engine/`), reemplazando el stack lento de Python/Pandas para permitir barridos masivos de optimización (sweeps), simulación con tracking error cero y ejecución en vivo de baja latencia con Binance.

---

## 2. Invariantes Duras del Sistema (No Negociables)

Cualquier arquitectura en Go debe respetar estas 10 reglas sin excepción:

1. **Sin Look-Ahead Bias:** Toda vela usada para calcular o decidir debe estar **cerrada**. El valor en $t$ solo puede depender de datos en $[0..t]$.
2. **Ningún `float` toca dinero:** En el ledger y en la contabilidad de la cuenta, todo saldo, importe, precio de liquidación y fee debe ser un entero exacto (escala $10^{-8}$) o un tipo `Decimal`. Los números de punto flotante (`float64`) son exclusivos de la FPU para indicadores matemáticos rápidos.
3. **Invariante Contable Exacta:**  
   $$\text{Capital Inicial} + \text{PnL Realizado} - \text{Fees} - \text{Funding} == \text{Capital Actual}$$
   Se asierta bit a bit; nada de tolerancias artificiales como `max(0, ...)`.
4. **El Exchange es la Fuente de Verdad:** El estado de la cuenta se reconstruye desde Binance, nunca confiando ciegamente en la memoria RAM local.
5. **Idempotencia por `clientOrderId` determinístico:** Una orden reintentada tras un timeout de red no puede duplicarse jamás.
6. **Tracking Error Cero entre Backtest y Live:** El código que evalúa las señales en el backtest y el que decide las órdenes en vivo **debe ser exactamente el mismo**. No puede haber dos implementaciones matemáticas de la misma regla.
7. **El Sweep verifica mesetas, no picos:** Una estrategia es válida si funciona en una meseta de parámetros vecinos. Un pico aislado es sobreajuste (overfitting).
8. **El Holdout se mira una sola vez:** El dataset de testeo final está sellado criptográficamente. Si una estrategia falla en el holdout, se descarta para siempre.
9. **Retiros deshabilitados en la API Key:** Seguridad operacional de exchange.
10. **Cero secretos o bases de datos en Git.**

---

## 3. El Flujo de Trabajo Original en Python (Cómo Operaba)

En el prototipo de Fase 1 en Python, el flujo de ejecución estaba fuertemente modelado en torno al ecosistema de **Pandas, NumPy y TA-Lib**:

```
[ market.db (SQLite) ]
         │  Velas 1m (Enteros exactos 1e-8)
         ▼
[ resample.py ] ──> Genera DataFrames float64 para TF base (1m) y TFs superiores (15m, 1h, 4h, 1d)
         │
         ▼
[ prepare_rule_cache ] ──> Lee YAML de estrategia, pre-resuelve árbol de reglas a Singletons,
         │                 calcula pipeline_acc (indicadores requeridos) y warmup_acc (velas necesarias).
         ▼
[ populate_indicators ] ──> BATCH PURO: Itera indicadores requeridos, ejecuta plugins (_calc_ema, _calc_atr),
         │                  y muta los DataFrames agregando columnas nuevas (df["ema_20"] = ...).
         ▼
[ _align_to_base ] ──> Proyecta series booleanas de TFs superiores al índice de 1m sin look-ahead.
         │
         ▼
[ evaluate_tree ] ──> Evalúa condiciones lógicas vectorizadas (&, |) sobre las columnas del DataFrame.
         │
         ▼
[ backtest/simple.py ] ──> Bucle secuencial temporal sobre las filas para simular compras/ventas,
                           calcular equity, fees y funding.
```

### Por qué Python llegó a su techo:
- **Sobrecarga de Memoria:** Un `pd.DataFrame` con 500.000 filas y decenas de columnas de indicadores consume cientos de megabytes de objetos intermedios.
- **Global Interpreter Lock (GIL):** Imposible paralelizar barridos masivos de parámetros (Grid Search de 10.000 combinaciones) en múltiples núcleos sin costosos procesos paralelos (`multiprocessing`), los cuales deben serializar (`pickle`) enormes volúmenes de datos.
- **Inconsistencia de Tipos:** Se saltaba continuamente de `int64` a `float64` y a `Decimal`, lo que exigía comprobaciones defensivas permanentes para no violar la Invariante 2.

---

## 4. Complicaciones al Migrar a Go 1.23 y Detalles Omitidos en Python

Al migrar a Go, desaparece la "caja negra" de Pandas y nos enfrentamos directamente con la memoria, el compilador y los registros del procesador.

### 4.1. Del Tipado Dinámico a Estructuras Estáticas
- En Python, `populate_indicators` mutaba un DataFrame pasándole diccionarios de strings (`spec = {"period": 20}`) y agregando columnas arbitrarias (`df["ema_20"]`).
- En Go, **los tipos y campos son estáticos**. No podemos añadir campos al vuelo a un struct en tiempo de ejecución.
- **Solución en Go:** El motor debe manejar colecciones numéricas explícitas (`[]float64`) o un mapa de buffers indexados (`map[IndicatorID][]float64`), desacoplados del struct de la vela.

---

### 4.2. Análisis Profundo de Memoria: ¿AoS o SoA?

La gran pregunta del debate: **¿Es siempre mejor SoA (Structure of Arrays) que AoS (Array of Structs)? No.**

#### La Mecánica del Hardware (Caché L1/L2 y Líneas de 64 bytes)
- Los procesadores no traen datos de la RAM byte por byte; viajan en **líneas de caché de 64 bytes**.
- En **SoA puro** (`Closes []float64`), una línea de 64 bytes carga **8 precios de cierre consecutivos**. Si el algoritmo solo lee `Close`, la eficiencia de transporte del bus de memoria es del **100%**.
- En **AoS puro** (`[]Candle`), cada vela con Timestamp, Open, High, Low, Close, Volume ocupa al menos 48 bytes. Una línea de caché de 64 bytes trae **1 vela completa y un tercio de la siguiente**. Si el algoritmo solo lee `Close`, el 83% de los datos que viajaron a la CPU fueron inútiles.

#### ¿Cuándo pierde SoA?
1. **Acceso Multi-Atributo Simultáneo:**
   - Si un indicador necesita `High`, `Low` y `Close` al mismo tiempo (ej. **ATR**, **ADX**, **Stochastics**, **Williams %R**):
     - En **SoA**, la CPU debe mantener abiertos **3 canales de streaming independientes en paralelo**, consumiendo 3 líneas de caché distintas y estresando los prefetchers de hardware.
     - En **AoS**, como `High`, `Low` y `Close` viven pegados dentro del mismo struct de la vela, **ya están todos presentes en la misma línea de caché**. Cero cache-miss al saltar de `High` a `Low`.
2. **El Bucle de Simulación (Matching de Órdenes y Ledger):**
   - En cada tick/vela de un backtest, el motor de ejecución necesita:
     - `Timestamp` para calcular funding fees de 8h y eventos de calendario.
     - `High` y `Low` para comprobar si se ejecutó un Stop Loss o Take Profit.
     - `Open` de la vela siguiente para simular la apertura de posición.
     - `Volume` para verificar liquidez y slippage.
   - En este escenario, **AoS es inmensamente superior a SoA**, porque se accede a la totalidad del registro en un solo paso temporal.

#### Clasificación Algoritmo por Algoritmo

| Algoritmo / Componente | Atributos Consumidos | Modelo Óptimo | Justificación Técnica |
| :--- | :--- | :--- | :--- |
| **SMA / EMA / WMA** | Solo `Close` (o `Volume`) | **SoA** (`[]float64`) | 100% de uso de la línea de caché L1. Máxima vectorización. |
| **RSI** | Solo `Close` | **SoA** (`[]float64`) | Calcula $\Delta Close$. Cero bytes desperdiciados. |
| **MACD** | Solo `Close` | **SoA** (`[]float64`) | Cadena de tres EMAs sobre la misma columna. |
| **Bollinger Bands** | Solo `Close` | **SoA** (`[]float64`) | Media y desviación estándar sobre un buffer contiguo. |
| **Stochastic RSI** | Serie previa de RSI | **SoA** (`[]float64`) | Buffer plano de floats intermedio. |
| **Volume SMA / OBV** | `Volume` (y `Close`) | **SoA** (`[]float64`) | Secuencia lineal de 1 o 2 columnas. |
| **ATR (Average True Range)** | `High`, `Low`, $Close_{t-1}$ | **Empate / Ligero AoS** | 3 campos por paso. AoS los tiene contiguos en memoria. |
| **ADX / Wilder's DMI** | $H_t, L_t, C_t, H_{t-1}, L_{t-1}, C_{t-1}$ | **AoS** | 6 accesos cruzados entre dos velas sucesivas. AoS gana en localidad espacial. |
| **Williams %R** | Highest(H), Lowest(L), Close | **SoA (Batch) / AoS (Step)** | SoA acelera el min/max por SIMD; AoS simplifica el paso a paso. |
| **Parabolic SAR (PSAR)** | High, Low, Estado interno | **AoS** | Algoritmo 100% secuencial y path-dependent; no vectorizable. |
| **TradingLoop (Engine)** | Todos los atributos de la vela | **AoS** (`[]Candle`) | El matching y contabilidad requieren la vela entera. |

---

### 4.3. El Manejo de Warmup y el Peligro de `math.NaN()` en Go
En Python/Pandas, los periodos iniciales de warmup se rellenan automáticamente con `NaN`.  
**En Go, usar `math.NaN()` en el core de trading es un error gravísimo:**
- `math.NaN() == math.NaN()` devuelve `false`.
- Cualquier comparación condicional (`>`, `<`, `>=`) contra un `NaN` da `false` sin emitir excepciones ni pánicos.
- **Riesgo crítico de bug financiero:** Si una regla define:
  ```go
  // Si RSI es NaN durante el warmup:
  if !(rsi > 70.0) {
      // Se ejecutará esto si no se valida explícitamente!
      ejecutarCompra() 
  }
  ```
- **Solución Estándar de la Industria Cuantitativa (Estilo TA-Lib en C):**  
  Devolver slices que contienen **exclusivamente valores válidos y finitos**, acompañados de un `Offset` entero:
  ```go
  type IndicatorResult struct {
      Values []float64 // Contiene N - Warmup valores (todos válidos, 0 NaNs)
      Offset int       // Índice de la vela donde arranca Values[0]
  }
  ```
  De este modo, es físicamente imposible que un `NaN` contamine una orden o una decisión contable.

---

### 4.4. Concurrencia y Goroutines: ¿Por Velas o por Atributos?

Una de las dudas recurrentes es si el trabajo de cálculo debe dividirse temporalmente por velas (chunks en el tiempo) o por columnas/atributos.

> **Respuesta tajante:** En `sr-aurum`, el trabajo concurrente **NUNCA se divide por velas individuales, y rara vez por atributos**. Se divide por **DIMENSIONES DE BÚSQUEDA (Barridos de Parámetros, Estrategias y Símbolos)**.

#### ¿Por qué no paralelizar por velas?
1. **Causalidad Temporal e IIR:** Indicadores como la EMA o el ATR son recursivos: $y_t = \alpha x_t + (1-\alpha)y_{t-1}$. El valor en la vela $50.000$ requiere estrictamente el cálculo acumulado de las $49.999$ velas anteriores. Partir en trozos temporales exigiría warmups independientes para cada hilo, falseando la precisión decimal y violando el principio de reproducibilidad.
2. **Serialidad del Ledger:** El saldo de la cuenta en la vela $t$ depende de si la orden en $t-1$ se ejecutó o no. El tiempo financiero no es paralelizable en una misma cuenta.
3. **Overhead de Planificación:** Un context switch de goroutine tarda ~50-100 ns. Un ciclo de EMA tarda ~1 ns de CPU. Paralelizar a nivel micro hace que el sistema sea órdenes de magnitud más lento por contención y overhead del runtime.

#### El Modelo Real de Concurrencia en Go:
- **Barridos de Optimización (Grid Sweeps / WFO):**  
  Las velas históricas se cargan en RAM como **solo lectura (read-only)** una única vez. Se lanza un pool de workers (`runtime.NumCPU()` goroutines). Cada worker toma un set de parámetros `(FastEMA, SlowEMA, StopLoss)`, simula el backtest completo de 500.000 velas en su propio núcleo sin ningún lock ni mutex, y devuelve el resultado a un canal agregador. **Rendimiento: Escalamiento 100% lineal.**
- **En Vivo (Streaming Pipeline):**  
  Una goroutine lee el WebSocket de Binance, una goroutine procesa el cierre de vela y calcula la estrategia, y una tercera goroutine firma criptográficamente y despacha órdenes vía REST API.

---

## 5. Persistencia y Almacenamiento para el Modelo Híbrido

¿Cómo almacenamos los datos para no degradar el rendimiento al alimentar tanto a SoA como a AoS?

### 5.1. La Realidad de la Ingesta de Binance
- **Histórico (Binance Data Vision):** Dumps CSV comprimidos en ZIP. Cada línea es un registro completo: `[timestamp, open, high, low, close, volume...]`. Formato nativo: **AoS**.
- **En Vivo (WebSockets):** Eventos JSON empujados cada segundo o al cierre del minuto (`@kline_1m`). Formato nativo: **AoS**.

Intentar forzar una base de datos columnar pura (ej. Parquet) en streaming en vivo agrega una capa de serialización innecesaria.

### 5.2. Arquitectura de Almacenamiento e Ingesta Recomendada

```
[ Ingesta Binance: Dumps ZIP / WebSockets ]
                   │
                   ▼ (Guarda como AoS)
[ market.db (SQLite) / Flat Binary File ]
- Tabla `candles` en SQLite (Enteros exactos 1e-8, WITHOUT ROWID)
- Cero floats en disco
                   │
                   ▼ (Lectura en Memoria)
[ CandleSeries en Memoria (AoS Compacto) ]
type Candle struct {
    Timestamp int64   // 8 bytes
    Open      int64   // 8 bytes (unidades 1e-8)
    High      int64   // 8 bytes
    Low       int64   // 8 bytes
    Close     int64   // 8 bytes
    Volume    int64   // 8 bytes
} // 48 bytes exactos (entra perfecta en caché L1)
                   │
       ┌───────────┴───────────┐
       ▼                       ▼
[ Extractor SoA ]       [ Simulación y Ledger ]
Solo para indicadores   Opera directo sobre []Candle
`cs.ClosesFloat()`      Evalúa SL/TP en High/Low
Devuelve `[]float64`    Calcula PnL con enteros/Decimal
```

- **Por qué funciona:** Extraer un slice `[]float64` de 500.000 velas desde un slice continuo `[]Candle` toma **menos de 1 milisegundo** en Go. Además, ese slice de floats se asigna **una sola vez** y se reutiliza a lo largo de todo el grid search de optimización.

---

## 6. Debate Metodológico: ¿Diseño Profundo de Raíz vs Prototipado Simple y Refactorización?

Uno de los mayores dilemas del equipo:  
*¿Conviene diseñar todo perfecto de entrada (AoS vs SoA, layouts, offsets) o armar un prototipo simple y luego ir optimizando según surja la necesidad?*

### Comparación de Ambos Enfoques en Go

| Criterio | Enfoque A: Diseño Profundo de Raíz (BDUF) | Enfoque B: Prototipado Simple y Optimización Posterior |
| :--- | :--- | :--- |
| **Tiempo hasta ver algo funcionando** | Lento (se debate y planifica mucho antes de compilar). | Muy rápido (se tiene un backtest corriendo en días). |
| **Costo de Refactorizar en Go** | Casi nulo (las bases ya están pensadas). | **Extremadamente alto y doloroso.** Go no tiene duck-typing; cambiar un layout de datos central exige reescribir firmas en 50 archivos. |
| **Riesgo de Bloqueo Arquitectónico** | Sobreingeniería prematura si los requerimientos cambian. | Quedar atrapado en un diseño con cuellos de botella de memoria insalvables. |
| **Facilidad para IA / Agentes** | Muy alta (las IAs operan mejor sobre contratos y tipos firmes). | Media (las IAs tienden a parchar código sobre diseños ambiguos). |

### La Respuesta Definitiva y Recomendación: "El Camino del Medio Cuantitativo"

> **Se deben diseñar DE RAÍZ Y BIEN los CONTRATOS Y LÍMITES DE MEMORIA (Interfaces de entrada y salida), pero se debe implementar de forma SIMPLE y LIMPIA la lógica interna, sin optimizaciones esotéricas prematuras.**

1. **Lo que SÍ se diseña bien desde el Día 1 (No negociable):**
   - **Firmas de funciones matemáticas:** `EMA(values []float64, period int) Result`. Si la función recibe floats planos, la matemática ya está desacoplada para siempre de si la vela es AoS, SoA o viene de un WebSocket.
   - **Estructura del Resultado (Offsets en vez de NaNs):** Diseñar `Result{ Values []float64, Offset int }` desde el inicio evita tener que purgar miles de `math.NaN` en el futuro.
   - **Separación de Moneda y Matemática:** Mantener el ledger en enteros/Decimal y los indicadores en `float64`.
2. **Lo que se implementa SIMPLE y se optimiza después:**
   - No pierdas tiempo escribiendo ensamblador AVX-512 ni buffers circulares lock-free para la primera versión. Un bucle `for` convencional en Go es optimizado agresivamente por el compilador (`go build -gcflags="-m"`).
   - No crees un motor distribuido de actores si un worker pool con canales de Go estándar resuelve el problema en 20 líneas de código.

---

## 7. Blueprint de Implementación: Código de Referencia

A continuación, la estructura de paquetes y el código idiomático para Go 1.23:

```
engine/
├── cmd/
│   └── aurum/
│       └── main.go              # CLI y puntos de entrada
├── pkg/
│   ├── domain/
│   │   ├── candle.go            # Struct Candle (AoS), Timeframes, Money (enteros 1e-8)
│   │   └── series.go            # Extractores de columnas hacia []float64
│   ├── indicators/
│   │   ├── result.go            # Struct Result (Values []float64, Offset int)
│   │   ├── ema.go               # Implementación funcional de EMA
│   │   ├── rsi.go               # Implementación funcional de RSI
│   │   └── atr.go               # Implementación funcional de ATR
│   └── rules/
│       └── rules.go             # Árbol de condiciones y reglas booleanas
└── internal/
    ├── backtest/
    │   ├── engine.go            # TradingLoop secuencial (AoS)
    │   ├── sweep.go             # Worker Pool concurrente por parámetros
    │   └── metrics.go           # CAGR, Drawdown, Sharpe, Sortino
    └── storage/
        └── sqlite.go            # Lector de market.db
```

### Código Clave: `pkg/indicators/result.go`
```go
package indicators

import "fmt"

// Result representa el resultado de un cálculo matemático sin valores indefinidos (NaNs).
type Result struct {
	Values []float64 // Serie de datos estrictamente válidos
	Offset int       // Índice original del primer dato (Warmup)
}

// At devuelve el valor en el índice absoluto de la vela, o error si cae en el warmup.
func (r Result) At(index int) (float64, bool) {
	relIdx := index - r.Offset
	if relIdx < 0 || relIdx >= len(r.Values) {
		return 0.0, false
	}
	return r.Values[relIdx], true
}
```

### Código Clave: `pkg/indicators/ema.go`
```go
package indicators

import "fmt"

// EMA calcula la media exponencial sembrada con SMA (paridad estricta con TA-Lib y sr-aurum Python).
func EMA(values []float64, period int) (Result, error) {
	if len(values) < period {
		return Result{}, fmt.Errorf("insuficientes datos para periodo %d (recibidos: %d)", period, len(values))
	}

	// 1. Siembra inicial SMA
	var sum float64
	for i := 0; i < period; i++ {
		sum += values[i]
	}

	outLen := len(values) - period + 1
	out := make([]float64, outLen)
	out[0] = sum / float64(period)

	// 2. Recursión IIR en bucle cerrado (aprovecha vectorización y branch prediction)
	alpha := 2.0 / float64(period+1)
	oneMinusAlpha := 1.0 - alpha

	for i := 1; i < outLen; i++ {
		out[i] = alpha*values[i+period-1] + oneMinusAlpha*out[i-1]
	}

	return Result{
		Values: out,
		Offset: period - 1,
	}, nil
}
```

### Código Clave: `internal/backtest/sweep.go` (Concurrencia)
```go
package backtest

import (
	"runtime"
	"sync"
	"sr-aurum/engine/pkg/domain"
)

// RunSweep ejecuta una grilla de parámetros de forma 100% paralela sobre datos Read-Only.
func RunSweep(candles []domain.Candle, grid []domain.StrategyConfig) []domain.Metrics {
	numWorkers := runtime.NumCPU()
	jobs := make(chan domain.StrategyConfig, len(grid))
	results := make(chan domain.Metrics, len(grid))
	var wg sync.WaitGroup

	for w := 0; w < numWorkers; w++ {
		wg.Add(1)
		go func() {
			defer wg.Done()
			for cfg := range jobs {
				// Cero copias: candles se pasa por referencia de solo lectura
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

	out := make([]domain.Metrics, 0, len(grid))
	for m := range results {
		out = append(out, m)
	}
	return out
}
```

---

## 8. Conclusiones y Próximos Pasos

1. **AoS vs SoA:** La respuesta no es binaria. El sistema adopta una arquitectura de **Almacenamiento e Ingesta AoS (`[]Candle`)**, **Cálculo SoA Funcional (`[]float64`)** y **Simulación/Matching AoS**.
2. **Goroutines:** Se descarta completamente la partición por velas en el tiempo. La concurrencia se concentra en los **barridos de optimización (Grid Sweeps)** sobre memoria compartida de solo lectura y en los procesos de red en vivo.
3. **Warmup Seguro:** Cero tolerancia a `math.NaN()` en las decisiones de trading. El estándar es `Result{ Values, Offset }`.
4. **Estrategia de Construcción:** Diseñar de raíz las interfaces y estructuras de datos con precisión milimétrica (Memory Boundaries), pero implementar la lógica interna de forma sencilla y directa antes de cualquier optimización prematura.

Este documento sirve como contrato de arquitectura vinculante para la construcción de `sr-aurum/engine` en Go 1.23.
