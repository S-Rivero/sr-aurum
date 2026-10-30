# PLAN MAESTRO DE FASES DE SR-AURUM (GO 1.23)
**Hoja de Ruta de Construcción Secuencial, Alcances y Criterios de Aceptación**

---

> **Estrategia de Desarrollo:**  
> Cada fase se diseña en detalle en su propio documento (`FASE_N_DISENO.md`) antes de escribir código. No se avanza a la fase siguiente hasta que la actual tenga todos sus tests unitarios, de paridad e invariantes en verde.  
> 
> **Orden de Fases Vigente:**  
> ```
> 1. Datos ──► 2. Motor de Backtest ──► 3. Research ──► [si rinde] 4. Conexión Binance ──► 5. Ledger Persistente ──► 6. Vivo y Canario
> ```

---

## Índice General de Fases

| Fase | Nombre | Responsabilidad Principal | Entregables Clave |
| :---: | :--- | :--- | :--- |
| **Fase 1** | **Datos y Mercado** | Base de datos SQLite, dominio de vela, resampleo y extracción SoA. | `Candle`, `market.db`, resampleo 1m $\to$ MTF, gaps, paridad. |
| **Fase 2** | **Motor de Backtest Core** | Motor de simulación institucional en memoria sin conexión a red. | `SimVenue` (4-point path), `Ledger` en memoria, `TradingLoop`, salidas combinables. |
| **Fase 3** | **Research y Optimización** | Sweeps masivos de parámetros y búsqueda de mesetas robustas. | Worker pool concurrente (12 hilos), métricas (CAGR, MaxDD, Sharpe), análisis de mesetas. |
| **Fase 4** | **Conexión a Binance** | Adaptador de conectividad real REST y WebSockets con Binance. | Claves API, firma HMAC SHA-256, WebSocket `@kline_1m`, reconciliación. |
| **Fase 5** | **Ledger Persistente** | Persistencia transaccional ACID de la contabilidad real. | `ledger.db` (doble pool writer/reader), diario append-only en disco, halt ante discrepancias. |
| **Fase 6** | **Operativa en Vivo y Canario** | Ejecución desatendida con dinero real y supervisión activa. | `WallClock`, canario con capital mínimo ($100), alertas de salud y apagado de emergencia. |

---

## Detalle y Alcance de Cada Fase

### Fase 1: Datos y Mercado (El Calibrador)
Todo el sistema se apoya sobre la fidelidad de los datos. Si los precios o las agregaciones tienen un solo error, el resto del proyecto construye sobre arena.
- **Qué construye:**
  - Struct `domain.Candle` (AoS de 48 bytes) y colección `CandleSeries`.
  - Extractor de series numéricas `[]float64` para los indicadores.
  - Conector de lectura a `data/market.db` con `modernc.org/sqlite` en modo lectura ultra-rápida.
  - Algoritmo de resampleo determinista de 1m a timeframes superiores (15m, 1h, 4h, 1d) con descarte estricto de cabeza y cola (Invariante 1).
  - Detección y reporte de saltos temporales (`Gaps`) sin interpolación artificial.
- **Qué difiere:**
  - Ingesta de dumps automáticos y descargas por red (se usan las bases SQLite ya existentes generadas en Fase 1 legacy).
- **Criterio de Aceptación:**
  - El resampleo en Go coincide bit a bit con los datos de Binance y con la salida de Python.

---

### Fase 2: Motor de Backtest Core (Simulated Venue + Ledger + Loop)
Construye el corazón de simulación bajo las mismas interfaces que después utilizará Binance en vivo (Invariante 6: Tracking Error Cero).
- **Qué construye:**
  - **Simulated Venue:** Microestructura con resolución intra-vela por **4-Point Path** (`Open -> Low -> High -> Close` en velas verdes y `Open -> High -> Low -> Close` en rojas) y modo Pesimista; modelos de costos (maker/taker) y slippage.
  - **Ledger en Memoria:** Diario contable inmutable (*Event Sourcing*), cálculo de balance en caja, margen bloqueado y PnL flotante (MTM) por vela.
  - **TradingLoop:** Máquina de estados temporal y orquestador multi-timeframe.
  - **Catálogo de Salidas Combinables:** Stop Loss, Take Profit parcial, Trailing Stop, salidas por señal y trinquetes.
  - **Biblioteca de Indicadores y Reglas:** Los 11 indicadores básicos verificados contra TA-Lib y árbol de reglas booleanas.
- **Qué difiere:**
  - Persistencia de operaciones en disco (el diario vive en RAM durante el backtest) y conexión a internet.
- **Criterio de Aceptación:**
  - Reproduce la lista de operaciones del exploratorio 1 de Python y la Invariante 3 contable se asierta en cada evento.

---

### Fase 3: Research y Optimización Masiva (Sweeper)
Aprovecha los 6 núcleos y 12 hilos de tu procesador para encontrar estrategias con mesetas robustas.
- **Qué construye:**
  - Worker Pool de Goroutines sobre memoria compartida de solo lectura (Zero-Copy).
  - Generador de grillas de parámetros (Grid Search y Walk-Forward Optimization).
  - Calculador de métricas estadísticas puras: CAGR, Max Drawdown, Sharpe Ratio, Sortino Ratio, Calmar Ratio y deflactor frente a Buy & Hold.
  - Algoritmo de detección de mesetas (descarta picos aislados sobreajustados; Invariante 7).
- **Criterio de Aceptación:**
  - Simula 1.000 backtests completos en cuestión de segundos sobre tu Ryzen 5 5600G.

---

### Fase 4: Conexión a Binance (Venue en Vivo)
Convierte el venue simulado en un cliente real conectado a los servidores de Binance.
- **Qué construye:**
  - Cliente REST autenticado con firma HMAC-SHA256 para envío de órdenes.
  - Invariante 5: Generación de `clientOrderId` determinístico único por orden.
  - Cliente WebSocket para consumo de streams en tiempo real (`@kline_1m`, `@trade`, `@depth`).
  - Invariante 12: Registro obligatorio de Stop Loss del lado del servidor de Binance en reposo.
- **Qué difiere:**
  - No toca dinero grande; solo valida conectividad y latencia.

---

### Fase 5: Ledger Persistente (Contabilidad Real)
Blinda la contabilidad para que ningún fallo de alimentación o cuelgue del software altere el registro contable.
- **Qué construye:**
  - Base de datos transaccional `data/ledger.db` en SQLite.
  - Doble pool de conexiones (`writerDB` con 1 conexión para evitar `SQLITE_BUSY`, y `readerDB` concurrentes con WAL).
  - Módulo de reconciliación periódica contra la cuenta real de Binance (Invariante 4).
  - Parada de emergencia (HALT) ante cualquier discrepancia contable de 1 satoshi.

---

### Fase 6: Operativa en Vivo y Modo Canario
Puesta en marcha del sistema desatendido con dinero real bajo supervisión continua.
- **Qué construye:**
  - `WallClock` (reloj atado al tiempo real del sistema).
  - Modo Canario: Operativa con capital mínimo (ej. USD 100) para comprobar fills, comisiones y slippage real contra la simulación.
  - Servidor de métricas de salud (Heartbeat) y alertas automáticas (Telegram / Discord / Logs JSON).
  - Procedimiento de apagado ordenado de emergencia.
