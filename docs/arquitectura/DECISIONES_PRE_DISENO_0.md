# DECISIONES PRE-DISEÑO 0: ESTÁNDARES Y ARQUITECTURA GENERAL
**Documento Vivo de Acuerdos de Diseño, Estándares de Código y Arquitectura del Repositorio**

---

> **Estado:** Documento Oficial de Acuerdos Previos a la Fase 1 (COMPLETADO Y CERRADO)  
> **Objetivo:** Establecer formalmente todas las reglas de juego, estructura de carpetas, estándares de persistencia, testing, seguridad operativa y límites de responsabilidad antes de iniciar la construcción del motor en Go 1.23.

---

## BLOQUE 1: Estructura del Repositorio y Convenciones Raíz (CERRADO)

### 1. Aislamiento de Código Legacy
- Todo el código fuente de Python, entornos virtuales, tests y dependencias se aíslan en la carpeta `z_legacy_python/` (el prefijo `z_` garantiza ordenamiento al fondo en el explorador).
- Las carpetas de exploración previa se renombran explícitamente:
  - `benchmark/` $\to$ `z_legacy_python/benchmark_migracion/`
  - `prototypes/` $\to$ `z_legacy_python/prototypes_migracion/`
- Los datos y configuraciones históricas se mueven temporalmente a:
  - `z_legacy_python/data/` (incluye `market.db` de 3 GB para posterior inspección y migración)
  - `z_legacy_python/config/` (estrategias y universos YAML)
- La documentación histórica de Python se traslada a `z_docs_python/`.
- **Excepción de Scripts Operativos:**  
  El script `scripts/atomic_local_runner.py` se conserva en la raíz (`scripts/`) porque es la herramienta activa para iterar con modelos LLM locales vía el skill `atomic_local`.

### 2. Elevación del Proyecto Go a la Raíz
- El proyecto Go pasa a ser el ciudadano de primera clase en la raíz del repositorio (`sr-aurum`):
  - `go.mod` reside en la raíz con nombre de módulo `module sr-aurum` (Go 1.23.4).
  - Estructura estándar de Go adoptada:
    - `cmd/`: Puntos de entrada ejecutables (CLIs).
    - `pkg/`: Paquetes públicos y desacoplados (`domain`, `indicators`, `rules`).
    - `internal/`: Lógica privada del motor (`backtest`, `venue`, `ledger`, `storage`, `config`).
- **Verificación:** `go test ./...` se ejecuta directamente en la raíz con cero fricción de paths.

---

## BLOQUE 2: Arquitectura Interna de Go (`pkg/` vs `internal/`) (CERRADO)

### 1. Distribución de Responsabilidades
- **En `pkg/` (Librerías Puras y Reutilizables):**
  - `pkg/domain`: Tipos monetarios (`Price`, `Qty`, `Amount`), la vela (`Candle`), timestamps, identificadores opacos (`OrderID`, `TradeID`) y aritmética segura de 128 bits (`MulDiv`). Cero dependencias internas.
  - `pkg/indicators`: Biblioteca matemática pura (SMA, EMA, RSI, ATR, MACD...). Recibe slices primitivos (`[]float64`) o tipos de dominio. Devuelve `Result{ Values, Offset }`.
  - `pkg/rules`: Evaluador del árbol de condiciones lógicas (AND, OR, NOT, cruces).
- **En `internal/` (Núcleo Privado de sr-aurum):**
  - `internal/storage`: Conectores a SQLite (`market.db`, `ledger.db`), parsers y resampleo.
  - `internal/venue`: Microestructura, simulación de fills, slippage, costos y ejecución en vivo con Binance.
  - `internal/ledger`: Libro contable diario (Journal append-only), márgenes, balance y MTM.
  - `internal/engine`: Orquestador, `TradingLoop`, reloj abstracto (`Clock`) y máquina de estados.
  - `internal/metrics`: Métricas de rendimiento cuantitativo (CAGR, MaxDD, Sharpe, mesetas).
  - `internal/sweeper`: Worker pool concurrente de Goroutines para optimización paralela.
  - `internal/config`: Cargador y resolvedor centralizado de configuración y paths.

### 2. Dirección Unidireccional de Dependencias (DAG Anti-Ciclos)
Queda prohibido cualquier ciclo de importación. El flujo de dependencias viaja estrictamente de arriba hacia abajo:
```
                     [ cmd/aurum (CLI) ]
                              │
                              ▼
            [ internal/engine & internal/sweeper ]
                              │
        ┌─────────────────────┼─────────────────────┐
        │                     │                     │
        ▼                     ▼                     ▼
[ internal/venue ]    [ internal/ledger ]   [ internal/storage ]
        │                     │                     │
        └─────────────────────┼─────────────────────┘
                              │
                              ▼
                        [ pkg/rules ]
                              │
                              ▼
                      [ pkg/indicators ]
                              │
                              ▼
                        [ pkg/domain ]  <-- (Base de todo: NO importa nada de sr-aurum)
```

### 3. Granularidad de Paquetes Modulares
Se adopta la **Opción A**: paquetes modulares y cohesivos por subsistema (`internal/venue`, `internal/ledger`, etc.), con tipos privados bien encapsulados para evitar acoplamiento accidental.

---

## BLOQUE 2.B: Persistencia, Bases de Datos y Rutas Dinámicas (CERRADO)

### 1. Driver de SQLite: Pure Go
- Se adopta **`modernc.org/sqlite`** (`CGO_ENABLED=0`).
- Elimina la necesidad de instalar o mantener toolchains de C (`gcc` / `MinGW`) en Windows.
- Permite compilación cruzada instantánea y binarios 100% estáticos sin pérdida perceptible de rendimiento gracias al patrón de carga a RAM de una sola vez.

### 2. Separación Física de Bases de Datos (Invariante de Almacenamiento)
- **`data/market.db`:** Exclusivo para series temporales de mercado (velas 1m de Binance). Solo lectura en backtest / append-only en ingesta.
- **`data/ledger.db`:** Exclusivo para el libro contable, historial de órdenes y eventos patrimoniales (escritura transaccional ACID).

### 3. Concurrencia y Doble Pool de Conexiones en SQLite
Para eliminar los errores de contención `SQLITE_BUSY`:
- **`writerDB`:** Pool configurado con exactamente **1 conexión abierta** (`SetMaxOpenConns(1)`). Go encola las escrituras en memoria antes de mandarlas a disco.
- **`readerDB`:** Pool configurado con $N$ conexiones concurrentes (`SetMaxOpenConns(runtime.NumCPU())`) operando en modo `PRAGMA journal_mode = WAL;` y `PRAGMA synchronous = NORMAL;`.

### 4. INVARIANTE 11: "Single Source of Truth" para Rutas y Configuración
> **Regla Invariante:** Queda estrictamente prohibido hardcodear rutas relativas o absolutas en el código (`"../../data/market.db"` o `"./config/strat.yaml"`).
- Toda ruta a archivos de datos, bases de datos, logs o configuración se gestiona dinámicamente desde un único módulo centralizado (`internal/config`).
- Las rutas se resuelven a través de variables de configuración o variables de entorno (`AURUM_DATA_DIR`, default: `./data`).
- Si se modifica la ubicación de los datos en el archivo de configuración, la actualización se propaga automáticamente a todo el sistema sin tocar ningún archivo de lógica de negocio.

### 5. INVARIANTE 13: Tipado Centralizado en Domain y Abstracción Dinámica
> **Regla Invariante:** Todos los tipos numéricos monetarios y entidades de negocio (`Price`, `Qty`, `Amount`, `Timestamp`, `OrderID`, `TradeID`) deben definirse **exclusivamente en `pkg/domain/types.go`**.
- **Prohibido el uso de primitivos crudos desparramados:** Ningún módulo del motor puede declarar variables de dinero o precios usando `int64`, `float64` o `string` sueltos. Se usan siempre los tipos de dominio.
- **Constructores y Primitivas Universales:** Toda instanciación y extracción se realiza mediante primitivas estándar (`NewPrice`, `PriceFromRaw`, `p.ToFloat()`, `p.Raw()`).
- **Encapsulamiento Restrictivo:** Los identificadores opacos (`OrderID`, `TradeID`) prohíben operaciones aritméticas. Las operaciones matemáticas de dinero se restringen a métodos seguros (`Mul()`, `Add()`, `Sub()`, `MulRate()`).
- **Propagación Dinámica:** Si se altera la representación interna de un tipo (ej. migrar de `int64` a `string` en `OrderID`, cambiar la escala $10^8$ o el tipo base de `Amount`), el cambio se realiza en un único archivo de origen (`pkg/domain/types.go`) y se propaga automáticamente a todo el proyecto sin refactorizaciones colaterales.

---

## BLOQUE 3: Granularidad, Estilo y Convención de Archivos (CERRADO)

### 1. Un Concepto por Archivo (Opción A)
- Archivos pequeños y ultra-enfocados (de 80 a 300 líneas de código).
- Cada indicador, regla o entidad tiene su propio archivo `.go`:
  - `pkg/indicators/result.go`, `ema.go`, `rsi.go`, `atr.go`, etc.
- Favorece la lectura clara, reduce conflictos en Git y permite a los asistentes de IA procesar y refactorizar archivos completos sin truncamiento de contexto.

### 2. Co-localización de Tests Unitarios (Opción A)
- Cada archivo `.go` tiene su suite de pruebas correspondiente al lado, en la misma carpeta:
  - `pkg/domain/types.go` $\to$ `pkg/domain/types_test.go`
  - `pkg/indicators/ema.go` $\to$ `pkg/indicators/ema_test.go`
- Permite probar funciones y helpers privados del paquete sin exponerlos innecesariamente.

### 3. Separación de Interfaces y Adaptadores en Archivo Cabecera
- El contrato público de un módulo se declara en un archivo cabecera nombrado igual que la carpeta:
  - `internal/venue/venue.go` define únicamente la interfaz `type Venue interface` y sus structs de entrada/salida.
  - La implementación de simulación vive en `internal/venue/simulated.go`.
  - La implementación de conexión en vivo vive en `internal/venue/binance.go`.

---

## BLOQUE 4: Filosofía de Testing, Paridad y Fuzzing (CERRADO)

### 1. Tests de Paridad contra Python / TA-Lib (Golden Fixtures)
- En `z_legacy_python/tests/fixtures/reference/synthetic/` residen los CSVs de referencia verificados contra TA-Lib (F1.10).
- **Regla Obligatoria:** Todo indicador implementado en `pkg/indicators` debe incluir un test de paridad (`parity_test.go`) que lea el CSV correspondiente y asierte que la diferencia absoluta entre el cálculo de Go y la referencia es estrictamente menor a la tolerancia fijada:
  - Indicadores con siembra y suavizado estándar (EMA, SMA, BB, etc.): tolerancia $|Go - Ref| \le 10^{-4}$ (o $10^{-8}$ según el indicador).
- Esto garantiza reproducibilidad exacta de todo el research previo sin tracking error matemático.

### 2. Property-Based Testing y Fuzzing en el Ledger
- En `internal/ledger` y en los tipos monetarios (`pkg/domain`), las pruebas no se limitan a casos unitarios estáticos.
- **Regla Obligatoria:** Implementar tests de Fuzzing nativo de Go (`testing.F`) que generen millones de transacciones con combinaciones numéricas aleatorias (precios extremos, compras fraccionarias, depósitos caóticos) para validar que:
  - **Invariante 3:** $\text{Initial} + \text{PnL} - \text{Fees} - \text{Funding} == \text{Actual}$ se cumpla bit a bit en cada evento.
  - La multiplicación y división con `MulDiv` en 128 bits no sufra desbordes (*integer overflow*) en ninguna circunstancia.

---

## BLOQUE 5: Protocolo y Carpetas para Inteligencias Artificiales (CERRADO)

### 1. Estructura de la Carpeta `.ai/` (Opción A)
Se crea un directorio raíz `.ai/` para organizar el flujo de trabajo con agentes y LLMs:
```
sr-aurum/
└── .ai/
    ├── prompts/    # Plantillas de prompts especializadas para tareas y refactors
    ├── handoffs/   # Bitácoras de traspaso de contexto entre sesiones y modelos
    └── tasks/      # Tareas atómicas delegadas al runner local (atomic_local_runner.py)
```

### 2. Invariante de Sólo Lectura para Carpetas Legacy
> **Regla para Asistentes de IA:** Ningún modelo de IA o agente autónomo tiene autorización para modificar, renombrar o eliminar archivos dentro de `z_docs_python/` ni `z_legacy_python/`.
- Dichas carpetas constituyen el historial inmutable y oráculo de referencia de Fase 1.
- Cualquier código nuevo o refactorizado debe escribirse estrictamente en `pkg/`, `internal/`, `cmd/`, `docs/` o `.ai/`.

---

## BLOQUE 6: Manejo de Errores, Pánicos, Seguridad de Posiciones y Logging (CERRADO)

### 1. Protocolo de Errores vs. Pánicos (HALT de Seguridad)
- **Retorno de `(..., error)` normal:** Para cualquier flujo de negocio o contingencia operativa habitual (timeouts de red, datos de warmup insuficientes, fondos insuficientes para una orden).
- **Disparo de `panic(...)` / HALT de Emergencia:** Exclusivo para violaciones de **Invariantes Duras** (inconsistencia contable en el Ledger, vela en formación intentando ingresar al store, corrupción de datos).
- **INVARIANTE 12: Blindaje de Posición en Exchange (Server-Side Stop Loss):**
  > **Regla Crítica de Seguridad Financiera:** Ninguna posición puede existir abierta en el exchange sin que su orden de **Stop Loss (y Take Profit si aplica) esté registrada del lado del servidor de Binance (`STOP_MARKET` / `STOP_LOSS_LIMIT`) en reposo**.
  - Si el bot en Go colapsa, sufre un pánico, se corta la luz o el proceso muere inesperadamente, los fondos **jamás quedan a la deriva**: el propio motor de matching de Binance ejecutará el Stop Loss en el exchange protegiendo el capital.
  - En caso de parada por pánico o apagado controlado, el sistema emite una alerta crítica de auditoría y aborta de forma segura.

### 2. Sistema de Logging Estructurado Profesional desde el Día 0
- Se estandariza el uso del paquete oficial **`log/slog`** de Go 1.21+ como estándar único de observabilidad para todo el proyecto.
- **Reglas del Sistema de Logs:**
  1. **Cero `fmt.Println` o `print` descontrolados:** Todo mensaje debe pasar por un logger estructurado.
  2. **Formatos Duales por Entorno:**
     - *Modo Desarrollo (CLI local):* Handler de texto estructurado y legible con colores/alineación (`slog.NewTextHandler`).
     - *Modo Producción / Backtesting / Auditoría:* Handler JSON de alta velocidad (`slog.NewJSONHandler`) con timestamp UTC, nivel, componente y campos clave-valor para ingesta en herramientas de análisis.
  3. **Loggers Contextuales por Componente:** Cada módulo inicializa un sub-logger con metadatos fijos:
     ```go
     logger := slog.Default().With("component", "ledger", "symbol", "BTCUSDT")
     logger.Info("fill procesado", "trade_id", tradeID.String(), "amount", amt.String())
     ```
  4. **Nivel de Severidad Dinámico:** Configurable por archivo de configuración central (`DEBUG`, `INFO`, `WARN`, `ERROR`). En sweeps masivos se silencia a nivel `ERROR` o `WARN` para no penalizar el I/O del procesador.
