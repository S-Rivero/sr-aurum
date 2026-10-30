# PANORAMA INICIAL: HOJA DE RUTA Y ARQUITECTURA GENERAL EN GO 1.23
**Guía Maestra de Diseño Modular, Invariantes y Planificación de Fases para sr-aurum**

---

> **Propósito del Documento:**  
> Este documento establece el panorama general, la redefinición de invariantes para Go 1.23, la estructura de capas del sistema completo (Datos, Reglas, Venue Simulado, Ledger, TradingLoop, Sweeper) y la hoja de ruta modular para trabajar el diseño y la implementación paso a paso a través de chats independientes.

---

## 1. Validación del Flujo de Trabajo: Rediseñar e Implementar Fase a Fase

### La Estrategia
El desarrollo no se aborda como una reescritura monolítica apresurada, sino como una **construcción modular por fases con contratos estrictos**:
1. **Fase 1 (Datos) como Calibrador:** Sirve de banco de pruebas para fijar el modelo de memoria (`domain.Candle`), el acceso a SQLite (`market.db`), el algoritmo de resampleo determinista de 1m a timeframes superiores, y el extractor de series para indicadores sin allocations superfluas.
2. **Fase 2 (Motor de Backtest Core):** Construido sobre la base firme de datos, incorporando el venue simulado, el ledger contable y el bucle de simulación.
3. **Fase a Fase:** Cada bloque se diseña, se valida contra la referencia histórica de Python/TA-Lib, y recién cuando sus tests unitarios y de invariantes están en verde, se avanza a la siguiente.

---

## 2. Reorganización de Documentación: `docs/` vs `docs_python/`

Para mantener la claridad mental y evitar que los desarrolladores o los modelos de IA se confundan con decisiones superadas del prototipo en Python:
- **`docs_python/` (Histórico):** Contiene la especificación original de las Fases 0 a 2 en Python, los reportes del exploratorio (`docs_python/research/`) y las minutas previas. Es material de consulta y contraste.
- **`docs/` (Nuevo Kernel Go 1.23):** Espacio limpio y exclusivo para la arquitectura, especificaciones de diseño y reportes del nuevo motor `sr-aurum/engine`.
  - `docs/PANORAMA_INICIAL_GO.md` (Este documento).
  - `docs/REPORTE_ARQUITECTURA_MIGRACION_GO.md` (Análisis de bajo nivel AoS vs SoA y benchmarks de memoria).
  - Subcarpetas por fase a medida que se diseñen (`docs/fases/`).

---

## 3. Revisión de Invariantes para Go: ¿Cómo se Modela el Dinero?

En Python se utilizaba `Decimal` bajo la Invariante 2 (*"Ningún float toca dinero"*). En Go, el uso indiscriminado de paquetes tipo `shopspring/decimal` genera punteros en el Heap (`*big.Int`), saturando el Garbage Collector en simulaciones de millones de operaciones.

### La Solución Institucional: Fixed-Point Arithmetic (`int64` Escalar a $10^{-8}$)
Binance y los motores cuantitativos de alta velocidad procesan precios y saldos como **enteros fijos (Fixed-Point)**. De hecho, la base de datos `market.db` ya almacenaba los precios como `INTEGER` en unidades de $10^{-8}$.

```go
package domain

// Escala base: 1 unidad = 1e-8 (satoshis / octas).
const Scale = 100_000_000 

type Price int64   // Precio escalado por 1e-8
type Qty int64     // Cantidad de activo escalada por 1e-8
type Amount int64  // Saldo / Dinero / Nocional escalado por 1e-8

// Multiplicación segura sin pérdida ni overflow: (Price * Qty) / Scale
func Notional(p Price, q Qty) Amount {
    return Amount((int64(p) * int64(q)) / Scale)
}
```

- **Ventajas en Go:** Cero allocations en el Heap, ejecución en 1 ciclo de reloj del procesador (FPU libre para indicadores), y verificación bit a bit del balance.

### Tabla de Invariantes Rediseñadas para Go 1.23

| # | Invariante Original | Adaptación a Go 1.23 | Justificación Mecánica |
| :--- | :--- | :--- | :--- |
| **1** | **Sin Look-Ahead Bias** | Vela cerrada obligatoria. Métodos de lectura solo ven $[0..t]$. | Causalidad temporal estricta. |
| **2** | **Ningún `float` toca dinero** | **Dinero, saldo, posiciones y comisiones son `int64` (Fixed-Point $10^{-8}$).** | Cero allocations de GC; precisión exacta al satoshi. Indicadores matemáticos usan `float64`. |
| **3** | **Invariante contable exacta** | $\text{Initial} + \text{PnL} - \text{Fees} - \text{Funding} == \text{Actual}$ | Verificación por igualdad entera bit a bit en cada evento. |
| **4** | **El exchange es fuente de verdad** | El estado se reconcilia contra endpoints REST/WS de Binance. | Cero dependencia de archivos intermedios volátiles. |
| **5** | **Idempotencia de órdenes** | `clientOrderId` determinístico vía hash (`crypto/sha256`). | Seguridad ante reintentos de red. |
| **6** | **Tracking Error Cero** | Mismo código de decisión en Backtest y en Vivo vía interfaces Go. | El live no reimplementa reglas del backtest. |
| **7** | **Mesetas, no picos** | Sweeper analiza vecindades de hiperparámetros. | Evita overfitting; paralelismo nativo. |
| **8** | **Holdout sellado** | Aislamiento estricto del dataset de test final. | Rigor metodológico contra contaminación. |
| **9** | **Retiros deshabilitados** | Configuración de API Key en Binance. | Seguridad de fondos. |
| **10**| **Cero secretos o bases de datos en Git** | Verificación en `.gitignore` y CI. | Seguridad de credenciales. |

---

## 4. El Gran Panorama de `sr-aurum` en Go (El Mapa Completo)

El sistema en Go se estructura en **6 capas desacopladas**, garantizando que cada componente tenga una única responsabilidad bien definida:

```
┌──────────────────────────────────────────────────────────────────────────────────┐
│                             CAPA 6: OPTIMIZACIÓN Y SWEEPER                       │
│  - Worker Pool de Goroutines (runtime.NumCPU())                                 │
│  - Grid Search / Walk-Forward / Análisis de Mesetas                             │
│  - Métricas Puras: CAGR, Max Drawdown, Sharpe, Sortino, Deflactor de Retorno    │
└─────────────────────────────────────────┬────────────────────────────────────────┘
                                          │ Coordina corridas masivas
┌─────────────────────────────────────────▼────────────────────────────────────────┐
│                        CAPA 5: TRADING LOOP Y MOTOR CORE                         │
│  - Reloj Abstracto: Clock interface (HistoricalClock en test, WallClock en vivo)│
│  - Catálogo de Salidas (Exits): Trailing Stop, Take Profit, Señal, Stop Dinámico │
│  - Coordinador de Eventos Multi-Timeframe (Alineación 1m -> 1h sin Look-Ahead) │
└───────────────────────┬──────────────────────────────────┬───────────────────────┘
                        │                                  │
      Evalúa señales    │                                  │ Envía órdenes simuladas
┌───────────────────────▼───────────┐      ┌───────────────▼───────────────────────┐
│  CAPA 2: INDICADORES Y REGLAS     │      │   CAPA 3: VENUE SIMULADO (SimVenue)   │
│ - Indicadores Funcionales ([]f64) │      │ - Fill Optimista vs Pesimista (Slipp.)│
│ - Zero-NaNs (Values + Offset)     │      │ - CostModel (Comisiones Maker/Taker)  │
│ - Árbol de Reglas Booleano        │      │ - Funding Fee Real (eventos de 8h/4h) │
│ - Pipeline Cache precalculado     │      │ - Apalancamiento y Precio Liquidación │
└───────────────────────┬───────────┘      └───────────────┬───────────────────────┘
                        │                                  │
                        │                                  │ Genera Fills y Cashflows
                        │                  ┌───────────────▼───────────────────────┐
                        │                  │      CAPA 4: LEDGER CONTABLE          │
                        │                  │ - Diario de Eventos (Append-Only)     │
                        │                  │ - Balance de Caja (Cash) en int64     │
                        │                  │ - Posición (Qty, EntryPrice, Margin)  │
                        │                  │ - Mark-to-Market (Equity por vela)    │
                        └───────────────┐  └───────────────────────────────────────┘
                                        │
┌───────────────────────────────────────▼──────────────────────────────────────────┐
│                        CAPA 1: DATOS, INGESTA Y PERSISTENCIA                     │
│  - Ingesta Binance Data Vision (.zip / CSV) y SQLite market.db                   │
│  - Resampleo determinista de 1m a timeframes superiores (15m, 1h, 4h, 1d)        │
│  - Dominio Vela: Candle (AoS en int64) y Extractor SoA ([]float64 para Capa 2)  │
│  - Detección y cuarentena de huecos (Gaps)                                      │
└──────────────────────────────────────────────────────────────────────────────────┘
```

### Componentes Críticos del Ecosistema

1. **Venue Simulado (Capa 3):**
   - **Fills Optimistas vs Pesimistas:** Resuelve qué ocurre cuando una sola vela toca tanto el Stop Loss como el Take Profit.
   - **CostModel:** Modela comisiones reales (maker/taker) según el tipo de orden.
   - **Funding Real:** Devenga cobros o pagos de financiamiento en contratos perpetuos según los timestamps reales devueltos por la API de Binance.
   - **Apalancamiento y Liquidación:** Calcula el margen de mantenimiento y frena la operación si la distancia al stop excede el límite de seguridad.
2. **Ledger Contable (Capa 4):**
   - Arquitectura **Append-Only (Event Sourcing)**. No se modifican balances en variables flotantes sueltas; se registran eventos inmutables (`Fill`, `Fee`, `Funding`, `Deposit`).
   - El estado contable actual es una proyección matemática determinista sobre el diario de eventos.
3. **Métricas y Análisis de Mesetas (Capa 6):**
   - No solo reporta el retorno final, sino la calidad estadística del edge: CAGR, Maximum Drawdown, Sharpe Ratio, Sortino Ratio, y el deflactor frente a Buy & Hold.
   - Algoritmo de mesetas: descarta parámetros óptimos que estén rodeados de combinaciones perdedoras (sobreajuste).

---

## 5. Plan de Trabajo Modular para Futuros Chats (Roadmap Paso a Paso)

Para garantizar foco absoluto, cada fase y subsistema se abordará en un chat específico con un alcance acotado y verificable:

```
[ Chat 1: Datos & Store ] ──► [ Chat 2: Indicadores & Reglas ] ──► [ Chat 3: Venue & Costos ]
                                                                             │
[ Chat 6: Concurrencia & Sweeper ] ◄── [ Chat 5: TradingLoop & Exits ] ◄── [ Chat 4: Ledger & Dinero ]
```

---

### Desglose de Chats

#### Chat 1: Fase 1 — Datos, Esquema SQLite y Resampleo en Go
- **Objetivo:** Disponer de la capa de datos de mercado consolidada y testeada bit a bit contra Python.
- **Entregables:**
  - Struct `domain.Candle` (AoS con enteros 1e-8, exactamente 48 bytes).
  - Lector optimizado de `market.db` en Go.
  - Algoritmo de resampleo determinista de 1m a timeframes superiores (15m, 1h, 4h, 1d) anclado a época.
  - Detección y reporte de huecos temporales (gaps).
  - Tests unitarios de paridad contra las salidas de Python.

#### Chat 2: Indicadores Matemáticos y Árbol de Reglas
- **Objetivo:** Construir la biblioteca matemática pura y el evaluador lógico de señales.
- **Entregables:**
  - Extractor de series `cs.Closes() []float64` (SoA bajo demanda).
  - Paquete `pkg/indicators` con el contrato seguro `Result{ Values []float64, Offset int }` (cero NaNs).
  - Los 11 indicadores básicos (SMA, EMA, RSI, ATR, ADX, MACD, Bollinger Bands, etc.).
  - Árbol de reglas booleano (operadores AND/OR multi-timeframe sin look-ahead).
  - Tests de paridad matemática con tolerancia $10^{-4}$ contra TA-Lib.

#### Chat 3: El Venue Simulado y Microestructura
- **Objetivo:** Simular la interacción con el mercado con rigor institucional.
- **Entregables:**
  - Interfaz común `Venue` (compartida entre backtest y vivo).
  - Simulador de ejecución (fills al Open siguiente, mechas de High/Low).
  - Manejo de modos de fill: optimista vs pesimista.
  - Modelo de comisiones (maker/taker) y funding fee en perpetuos.
  - Aritmética de apalancamiento, nocional y reglas de distancia a liquidación.

#### Chat 4: El Ledger en Go y la Representación de Dinero
- **Objetivo:** Blindar la contabilidad de la cuenta para que sea imposible perder un solo centavo.
- **Entregables:**
  - Tipos monetarios fuertemente tipados (`Amount`, `Price`, `Qty` en escala $10^{-8}$).
  - Diario de eventos contables inmutable (`Journal` append-only).
  - Proyección de balances: saldo en caja, margen bloqueado, PnL realizado y flotante (MTM).
  - Tests de propiedades (property-based testing / fuzzing) sobre la invariante contable.

#### Chat 5: TradingLoop, Reloj y Catálogo de Salidas (Exits)
- **Objetivo:** Integrar datos, reglas, venue y ledger en el bucle principal de simulación.
- **Entregables:**
  - Interfaz `Clock` (`HistoricalClock` para backtest, `WallClock` para vivo).
  - Máquina de estados de posición y órdenes.
  - Catálogo de salidas avanzadas: Stop Loss fijo/dinámico, Take Profit porcentual, Trailing Stop, salidas por señal.
  - Verificación del contrato de Tracking Error Cero.

#### Chat 6: Concurrencia, Sweeper Masivo y Motor de Métricas
- **Objetivo:** Paralelizar barridos masivos de parámetros y evaluar la robustez estadística.
- **Entregables:**
  - Worker Pool concurrente (`runtime.NumCPU()` goroutines) sobre velas de solo lectura en RAM.
  - Calculador de métricas: CAGR, Max Drawdown, Sharpe, Sortino, Deflactor.
  - Evaluador de mesetas para prevención de overfitting.
  - Benchmarks de rendimiento en Go: optimización de 1.000 combinaciones en segundos.

---

Este documento queda fijado como la hoja de ruta oficial para la construcción de `sr-aurum` en Go.
