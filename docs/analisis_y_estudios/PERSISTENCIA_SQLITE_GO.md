# Arquitectura de Persistencia y Almacenamiento en Go 1.23 (`sr-aurum`)

En sistemas de trading algorítmico de baja latencia y alta concurrencia en Go 1.23, el diseño de la capa de datos debe tratar a SQLite no como un servidor de bases de datos tradicional, sino como un motor de almacenamiento embebido con características de bloqueo a nivel de archivo.

---

## 1. Ubicación Física y Separación de Bases de Datos

### Estructura de Directorios e Inyección por Configuración
En un proyecto Go estándar, los binarios de datos jamás deben acoplarse a rutas relativas fijas dentro del árbol de código fuente, aunque durante el desarrollo local es práctico alojarlos en un directorio `data/` en la raíz del proyecto (ignorado en `.gitignore` junto con sus archivos temporales `-wal` y `-shm`).

La ruta debe inyectarse mediante variables de entorno o flags de configuración (`AURUM_DATA_DIR`), permitiendo que en desarrollo apunte a `./data` (preferiblemente en tu unidad NVMe para maximizar el IOPS en lecturas masivas) y en producción en Linux apunte a `/var/lib/sr-aurum/`.

```text
sr-aurum/
├── cmd/
│   ├── backtester/
│   └── engine/
├── internal/
│   ├── domain/         # Entidades puras (Candle, Order) y puertos (Interfaces)
│   ├── engine/         # Lógica de trading / sweeps (agnóstico a SQLite)
│   └── storage/        # Implementación de adaptadores (sqlite, memory)
├── data/               # En .gitignore: *.db, *.db-wal, *.db-shm
│   ├── market.db       # Series temporales (Append-only / Read-heavy)
│   └── ledger.db       # Estado transaccional (ACID / Write-heavy)
└── go.mod
```

### Invariante de Separación: `market.db` vs `ledger.db`
El invariante de diseño (*"Velas históricas y estado/órdenes NO comparten archivo"*) es **estrictamente correcto y crítico** en SQLite por cuatro motivos técnicos:

1. **Aislamiento de Bloqueos (Lock Contention):** En SQLite (incluso en modo WAL), solo puede existir un escritor a la vez por archivo de base de datos. Si un proceso de ingesta está insertando un lote de $10.000$ velas históricas en `market.db`, no bloqueará ni retrasará ni un microsegundo el `INSERT` crítico de una ejecución de orden en `ledger.db`.
2. **Tuning Diferenciado de PRAGMAs:** `market.db` puede configurarse con tamaños de página grandes (`PRAGMA page_size = 32768;` o `65536`) y `synchronous = NORMAL` (o incluso `OFF` durante cargas masivas) para maximizar el throughput secuencial de lectura. En cambio, `ledger.db` requiere páginas estándar (`4096`) y garantías de durabilidad más estrictas para evitar corrupción ante cortes de energía.
3. **Políticas de Backup y Retención:** `ledger.db` pesa pocos megabytes y es candidato a backups continuos o replicación en tiempo real (ej. con Litestream hacia S3). `market.db` pesa $3\text{ GB}+$, es reconstruible desde la API de Binance y no debe ensuciar ni encarecer los snapshots del estado contable.
4. **Inmutabilidad en Sweeps:** Durante un backtest, podés abrir `market.db` con el flag `mode=ro` (Read-Only) o `immutable=1`, eliminando por completo toda la sobrecarga de bloqueos internos del motor SQLite.

---

## 2. Drivers de SQLite en Go: CGO vs Pure Go

Para un sistema cuantitativo que escanea millones de filas, la diferencia entre ambos drivers radica en el overhead de cruce de frontera (FFI) versus la velocidad de ejecución del bytecode SQL en C.

| Característica | `mattn/go-sqlite3` (CGO) | `modernc.org/sqlite` (Pure Go) |
| :--- | :--- | :--- |
| **Compilación y Portabilidad** | Requiere `CGO_ENABLED=1` y toolchain C (`gcc` / `MinGW` en Windows). Compilación inicial lenta. | `CGO_ENABLED=0`. Cross-compilation trivial (`GOOS=linux` desde Windows en $1\text{ s}$). |
| **Velocidad de Escaneo Masivo** | **$100\%$ (Baseline).** El código C compilado con `-O3` ejecuta el motor VDBE de SQLite a máxima velocidad nativa. | **$\sim 50\%$ a $70\%$ del rendimiento de C.** Es una transpilación automática de C a Go vía AST; pierde optimizaciones SIMD y de punteros de C. |
| **Overhead por Llamada (FFI)** | Cada llamada individual a C a través de CGO tiene un costo de $\sim 40\text{--}60\text{ ns}$ (relevante si hacés miles de `Step()`). | Llamadas nativas del runtime de Go (sin penalización de cambio de contexto CGO). |

### Veredicto Arquitectónico
* **Si implementás el patrón de carga única en RAM (Punto 3):** Usá **`modernc.org/sqlite`**. La diferencia entre tardar $380\text{ ms}$ (CGO) vs $620\text{ ms}$ (Pure Go) en cargar $1\text{ millón}$ de velas desde un NVMe a la RAM ocurre **una sola vez** al inicio del proceso de sweep. A cambio, ganás compilación cruzada instantánea entre Windows y Linux, binarios $100\%$ estáticos y te olvidás de lidiar con `MinGW/gcc` en Windows.
* **Si vas a ejecutar agregaciones SQL pesadas repetidamente dentro del motor de base de datos:** Usá `mattn/go-sqlite3` (o `ncruces/go-sqlite3`, que usa Wazero/WASM sin CGO pero con rendimiento muy cercano).

---

## 3. Patrón de Acceso a Datos: Backtesting vs Live Trading

### Backtesting Masivo (Grid Search / Parameter Sweeps)
**Nunca** hagas que las goroutines de un sweep consulten SQLite concurrentemente para leer el mismo rango de velas. Si lanzás $16$ goroutines leyendo $1\text{ millón}$ de velas desde SQLite:
* Multiplicás por $16$ el consumo de CPU en deserialización de páginas B-Tree de SQLite.
* Multiplicás por $16$ las asignaciones de memoria (GC pressure) al instanciar millones de structs repetidos.
* Saturás el bus de memoria por falta de localidad de caché.

**El Patrón Óptimo (Zero-Copy Shared Slice):**
1. Antes de iniciar el Grid Search, el coordinador consulta `market.db` **una sola vez** y carga el rango completo en un único slice contiguo en memoria: `[]Candle`.
2. Un struct `Candle` con $6$ campos `int64` (`Timestamp`, `Open`, `High`, `Low`, `Close`, `Volume`) ocupa exactamente **$48\text{ bytes}$**.
3. **Cálculo de memoria:** $1\text{ año}$ de velas de $1\text{ minuto}$ son $525.600\text{ velas} \times 48\text{ bytes} \approx \mathbf{25,2\text{ MB}}$. Cinco años enteros de historia de un par ocupan apenas **$\sim 126\text{ MB}$ de RAM**. Con $32\text{ GB}$ de RAM podés mantener décadas de múltiples pares simultáneamente en memoria.
4. Pasás ese mismo slice `candles []Candle` a los $N$ workers concurrentes. Como en Go pasar un slice copia únicamente el header ($24\text{ bytes}$: puntero, `len`, `cap`) y los workers solo hacen lecturas (`candles[i]`), es **$100\%$ thread-safe sin necesidad de `sync.Mutex`**, y los núcleos del procesador aprovecharán la localidad espacial del array contiguo a velocidades de gigabytes por segundo.

### Ingesta en Vivo y Ledger Transaccional
SQLite permite **múltiples lectores concurrentes pero un solo escritor** en modo WAL (`Write-Ahead Logging`). Si usás un único `*sql.DB` con el pool por defecto de Go (que abre múltiples conexiones simultáneas) e intentás escribir desde dos goroutines a la vez, SQLite devolverá inmediatamente el error `SQLITE_BUSY` (`database is locked`), porque el bloqueo de espera (`busy_timeout`) colisiona cuando dos conexiones intentan escalar un lock de lectura a escritura (deadlock de promoción).

**La Configuración Estándar de Oro en Go para SQLite en Vivo (`ledger.db`):**
Creá **dos pools (`*sql.DB`) separados** apuntando al mismo archivo `ledger.db`:
1. **`writeDB`:** Configurado estrictamente con `writeDB.SetMaxOpenConns(1)`. Esto hace que el propio runtime de `database/sql` de Go serialice las escrituras en una cola FIFO en memoria antes de enviarlas a SQLite. Cero errores `SQLITE_BUSY`.
2. **`readDB`:** Configurado con `readDB.SetMaxOpenConns(runtime.NumCPU())` para permitir lecturas concurrentes sin bloquear ni ser bloqueadas por el escritor gracias a WAL.

**PRAGMAs esenciales al abrir la conexión:**
```sql
PRAGMA journal_mode = WAL;          -- Lectores no bloquean al escritor y viceversa
PRAGMA synchronous = NORMAL;        -- Seguro en WAL ante crashes de app; 10x más rápido que FULL
PRAGMA busy_timeout = 5000;         -- Espera hasta 5s si hay un lock transitorio del OS
PRAGMA foreign_keys = ON;           -- Integridad referencial en el Ledger
PRAGMA temp_store = MEMORY;         -- Tablas e índices temporales en RAM
PRAGMA mmap_size = 3000000000;      -- Memory-Mapped I/O (~3GB): lee directo de la caché de páginas del OS sin syscalls read()
```

---

## 4. Diseño de la Capa de Storage en Go 1.23 (Arquitectura Hexagonal)

Para desacoplar el motor al $100\%$, definimos los tipos y puertos en el paquete `domain` (usando enteros exactos de punto fijo escala $10^{-8}$) e implementamos tanto el adaptador SQLite como un adaptador en memoria o decorador de caché para los sweeps. Aprovechamos también los nuevos iteradores (`iter.Seq2`) introducidos en **Go 1.23** por si deseás hacer streaming de rangos gigantescos sin alojar todo el slice.

### A. Dominio y Puertos (`internal/domain/market.go`)

```go
package domain

import (
	"context"
	"iter"
)

// FixedPoint representa un valor decimal exacto escalado por 1e8 (Satoshis).
type FixedPoint int64

// Candle ocupa exactamente 48 bytes en arquitecturas de 64 bits (alineación perfecta en caché L1/L2).
type Candle struct {
	Timestamp int64      // Unix timestamp en milisegundos o segundos (UTC)
	Open      FixedPoint // Precio * 1e8
	High      FixedPoint
	Low       FixedPoint
	Close     FixedPoint
	Volume    FixedPoint
}

// CandleReader define el contrato de lectura para Backtesting y Live Engine.
type CandleReader interface {
	// LoadSlice carga un bloque contiguo en RAM. Ideal para Parameter Sweeps / Grid Search.
	LoadSlice(ctx context.Context, symbol, interval string, fromTs, toTs int64) ([]Candle, error)

	// Stream utiliza iteradores nativos de Go 1.23 (iter.Seq2) para recorridos de huella de memoria O(1).
	Stream(ctx context.Context, symbol, interval string, fromTs, toTs int64) iter.Seq2[Candle, error]
}

// LedgerRepository define las operaciones transaccionales del estado en vivo.
type LedgerRepository interface {
	RecordOrderExecution(ctx context.Context, tx OrderExecution) error
	GetOpenPositions(ctx context.Context, strategyID string) ([]Position, error)
}
```

### B. Inicialización de Conexiones SQLite (`internal/storage/sqlite/conn.go`)

```go
package sqlite

import (
	"database/sql"
	"fmt"
	"runtime"

	_ "modernc.org/sqlite" // Driver Pure Go (CGO_ENABLED=0)
)

type DBPools struct {
	Writer *sql.DB
	Reader *sql.DB
}

// NewLedgerPools inicializa el patrón de doble pool (1 Writer / N Readers) para el Ledger.
func NewLedgerPools(dbPath string) (*DBPools, error) {
	// _pragma en el DSN asegura que se apliquen a CADA conexión nueva que abra el pool.
	dsn := fmt.Sprintf("file:%s?_pragma=journal_mode(WAL)&_pragma=synchronous(NORMAL)&_pragma=busy_timeout(5000)&_pragma=foreign_keys(ON)&_pragma=temp_store(MEMORY)", dbPath)

	writer, err := sql.Open("sqlite", dsn)
	if err != nil {
		return nil, fmt.Errorf("abriendo writer pool: %w", err)
	}
	// CRÍTICO: Serializa escrituras a nivel de Go, erradicando SQLITE_BUSY.
	writer.SetMaxOpenConns(1)
	writer.SetMaxIdleConns(1)

	reader, err := sql.Open("sqlite", dsn+"&mode=ro")
	if err != nil {
		writer.Close()
		return nil, fmt.Errorf("abriendo reader pool: %w", err)
	}
	reader.SetMaxOpenConns(runtime.NumCPU())

	return &DBPools{Writer: writer, Reader: reader}, nil
}

// NewMarketReadOnly abre market.db optimizado con Memory-Mapped I/O para lecturas masivas.
func NewMarketReadOnly(dbPath string) (*sql.DB, error) {
	dsn := fmt.Sprintf("file:%s?mode=ro&_pragma=query_only(ON)&_pragma=temp_store(MEMORY)&_pragma=mmap_size(3221225472)", dbPath)
	db, err := sql.Open("sqlite", dsn)
	if err != nil {
		return nil, err
	}
	db.SetMaxOpenConns(runtime.NumCPU())
	return db, nil
}
```

### C. Implementación de `CandleReader` y Uso en Sweeps (`internal/storage/sqlite/market_repo.go`)

```go
package sqlite

import (
	"context"
	"database/sql"
	"iter"
	"sr-aurum/internal/domain"
)

type MarketRepo struct {
	db *sql.DB
}

func NewMarketRepo(db *sql.DB) *MarketRepo {
	return &MarketRepo{db: db}
}

func (r *MarketRepo) LoadSlice(ctx context.Context, symbol, interval string, fromTs, toTs int64) ([]domain.Candle, error) {
	const query = `
		SELECT timestamp, open, high, low, close, volume
		FROM candles
		WHERE symbol = ? AND interval = ? AND timestamp >= ? AND timestamp <= ?
		ORDER BY timestamp ASC`

	rows, err := r.db.QueryContext(ctx, query, symbol, interval, fromTs, toTs)
	if err != nil {
		return nil, err
	}
	defer rows.Close()

	// Pre-alocación estimada (ej. 1 minuto entre fromTs y toTs en ms) para evitar realocaciones de slice
	estimatedCap := int((toTs - fromTs) / 60_000)
	if estimatedCap <= 0 || estimatedCap > 5_000_000 {
		estimatedCap = 100_000
	}
	candles := make([]domain.Candle, 0, estimatedCap)

	for rows.Next() {
		var c domain.Candle
		if err := rows.Scan(&c.Timestamp, &c.Open, &c.High, &c.Low, &c.Close, &c.Volume); err != nil {
			return nil, err
		}
		candles = append(candles, c)
	}
	return candles, rows.Err()
}

// Stream implementa el iterador nativo de Go 1.23 (yield).
func (r *MarketRepo) Stream(ctx context.Context, symbol, interval string, fromTs, toTs int64) iter.Seq2[domain.Candle, error] {
	return func(yield func(domain.Candle, error) bool) {
		const query = `
			SELECT timestamp, open, high, low, close, volume
			FROM candles
			WHERE symbol = ? AND interval = ? AND timestamp >= ? AND timestamp <= ?
			ORDER BY timestamp ASC`

		rows, err := r.db.QueryContext(ctx, query, symbol, interval, fromTs, toTs)
		if err != nil {
			yield(domain.Candle{}, err)
			return
		}
		defer rows.Close()

		for rows.Next() {
			var c domain.Candle
			if err := rows.Scan(&c.Timestamp, &c.Open, &c.High, &c.Low, &c.Close, &c.Volume); err != nil {
				yield(domain.Candle{}, err)
				return
			}
			if !yield(c, nil) {
				return // El consumidor cortó el loop (break)
			}
		}
		if err := rows.Err(); err != nil {
			yield(domain.Candle{}, err)
		}
	}
}
```

### D. Ejecución del Parameter Sweep sobre Memoria Compartida (`internal/engine/sweep.go`)

```go
package engine

import (
	"context"
	"sync"
	"sr-aurum/internal/domain"
)

type SweepConfig struct {
	FastEMA int
	SlowEMA int
}

// RunGridSearch carga las velas de SQLite UNA vez y ejecuta cientos de backtests en paralelo sin tocar disco.
func RunGridSearch(ctx context.Context, reader domain.CandleReader, configs []SweepConfig) ([]SweepResult, error) {
	// 1. Única lectura a SQLite (I/O acotado al inicio)
	candles, err := reader.LoadSlice(ctx, "BTCUSDT", "1m", 1704067200000, 1735689600000)
	if err != nil {
		return nil, err
	}

	results := make([]SweepResult, len(configs))
	var wg sync.WaitGroup
	
	// Semáforo para acotar concurrencia al número de hilos de hardware
	sem := make(chan struct{}, 12)

	for i, cfg := range configs {
		wg.Add(1)
		sem <- struct{}{}
		go func(idx int, c SweepConfig) {
			defer wg.Done()
			defer func() { <-sem }()

			// 2. Acceso Zero-Copy: cada goroutine lee el mismo slice subyacente sin locks.
			results[idx] = executeBacktestOnSlice(candles, c)
		}(i, cfg)
	}

	wg.Wait()
	return results, nil
}
```

---

## 5. Optimización del Esquema Físico en `market.db`

Asegurate de que la tabla `candles` en `market.db` esté creada como **`WITHOUT ROWID`** si tu clave primaria es compuesta `PRIMARY KEY (symbol, interval, timestamp)`:

```sql
CREATE TABLE IF NOT EXISTS candles (
    symbol    TEXT    NOT NULL,
    interval  TEXT    NOT NULL,
    timestamp INTEGER NOT NULL,
    open      INTEGER NOT NULL,
    high      INTEGER NOT NULL,
    low       INTEGER NOT NULL,
    close     INTEGER NOT NULL,
    volume    INTEGER NOT NULL,
    PRIMARY KEY (symbol, interval, timestamp)
) WITHOUT ROWID;
```

En SQLite, una tabla `WITHOUT ROWID` almacena los datos directamente en un Clustered Index (B-Tree ordenado físicamente por la clave primaria), lo que reduce el tamaño del archivo `market.db` a casi la mitad y elimina el doble salto de búsqueda ($\text{índice} \rightarrow \text{rowid} \rightarrow \text{dato}$), duplicando la velocidad de `LoadSlice` en escaneos por rango de fechas.