# FASE 1 — DATOS Y MERCADO: DISEÑO TÉCNICO DETALLADO (GO 1.23)
**Especificación Formal de Dominio de Vela, Esquema SQLite Nativo Go, Resampleo Determinista y Ejecución con `atomic_local`**

---

> **Estado del Documento:** Especificación Oficial de Diseño v2 (`FASE_1_DATOS_DISENO.md`) — Actualizada con Esquema SQLite 100% Nativo Go (`candles_1m`) y Plan de Ejecución Híbrido `atomic_local`.  
> **Requisitos Cubiertos:** Fase 1 de [`docs/fases/INDICE_FASES.md`](INDICE_FASES.md) y paridad funcional/matemática con el oráculo de [`z_docs_python/fases/FASE_1_DISENO.md`](../../z_docs_python/fases/FASE_1_DISENO.md).  
> **Invariantes Aplicables:** Invariante 1 (Sin Look-Ahead Bias), Invariante 2 (Ningún `float` toca dinero — escala fija $10^{-8}$), Invariante 6 (Tracking Error Cero en alineación MTF), Invariante 10 (Cero `.db` en Git), Invariante 11 (Single Source of Truth para Rutas), Invariante 13 (Tipado Centralizado en `pkg/domain/types.go`).  
> **Regla de Ejecución:** No se escribe código de producción hasta que este diseño esté aprobado. Cada tarea de construcción cierra con `go test -race ./...` en verde.

---

## 1. RESUMEN EJECUTIVO

Al finalizar la Fase 1, el kernel en Go 1.23 dispone de una capa de datos de mercado diseñada a medida del modelo de memoria de Go, inmutable, determinista y libre de presión sobre el Garbage Collector (`noscan` memory layout).
1. **Dominio (`pkg/domain`):** Provee el struct plano `Candle` de exactamente **48 bytes** en enteros fijos ($10^{-8}$: `Timestamp, Open, High, Low, Close, Volume`), la colección `CandleSeries` con extractores efímeros SoA (`[]float64`) de cero alocaciones repetidas para alimentar indicadores, y el catálogo cerrado de `Timeframe` anclado a la época Unix (`1970-01-01 00:00:00 UTC`).
2. **Base de Datos Optimizada (`data/market.db`):** Almacena **exclusivamente velas de 1 minuto** en la tabla `candles_1m (venue, symbol, ts_ms, open, high, low, close, volume) WITHOUT ROWID`, eliminando las 4 columnas muertas del prototipo Python (`quote_volume`, `trades`, `taker_buy_*`) y la columna redundante `timeframe`. Esto reduce el tamaño de la base en un **~45%** (de ~3,07 GB a ~1,6 GB), mapea 1:1 con `domain.Candle` y duplica la densidad por página B-Tree en lectura secuencial.
3. **Compresión (`Resample`) y Huecos (`Gaps`) en RAM:** Todo timeframe superior (`3m`, `5m`, `15m`, `30m`, `1h`, `2h`, `4h`, `6h`, `8h`, `12h`, `1d`) se comprime en memoria RAM a partir de `1m` en apenas **~1 ms por año de historia**, descartando estrictamente cabezas incompletas y colas en formación (Invariante 1), detectando huecos temporales sin interpolar jamás una sola vela, y validando paridad bit a bit contra los recortes oficiales de Binance.

---

## 2. DECISIONES ARQUITECTÓNICAS DE LA FASE 1 (`D1` a `D7`)

### D1. Esquema Físico de `data/market.db` Diseñado Nativamente para Go (Tabla `candles_1m`)

| Opción | Evaluación y Veredicto |
| :--- | :--- |
| **Esquema limpio `candles_1m (venue, symbol, ts_ms, open, high, low, close, volume)` `WITHOUT ROWID` en `data/market.db`** | **Elegida.** En disco solo se guardan velas de 1 minuto y únicamente los 6 atributos numéricos que consumen los 11 indicadores, el `SimulatedVenue` y el `Ledger`. Elimina las 4 columnas muertas heredadas de Python (`quote_volume`, `trades`, `taker_buy_volume`, `taker_buy_quote_volume`) y elimina el string `'1m'` repetido 27 millones de veces en la clave primaria. Reduce el archivo de ~3,07 GB a **~1,6 GB** y duplica la velocidad de escaneo por caché de páginas. |
| Conservar las 13 columnas de la tabla `candles` de Python | **Descartada.** Arrastra 32 bytes de datos muertos por fila en el árbol B-Tree que ninguna capa de Go utiliza (ni siquiera `Williams %R`, que solo usa `High, Low, Close`, ni `VWAP/OBV`, que usan `Close, Volume`). |

> [!TIP]
> **Construcción Instantánea sin Esperar Red:**  
> Para poblar la nueva `data/market.db` optimizada sin esperar horas de descarga por red, se provee una utilidad de compactación/migración que extrae las ~27 millones de velas de 1m, el histórico de `funding` y la tabla `candle_quarantine` desde `z_legacy_python/data/market.db` (o desde los zips crudos) hacia el nuevo esquema limpio en `data/market.db` en cuestión de segundos.

---

### D2. Layout de Memoria de `domain.Candle`: 48 Bytes Planos (`AoS`) y `noscan` en GC

| Opción | Evaluación y Veredicto |
| :--- | :--- |
| **Struct `domain.Candle` de 6 campos `int64` (`Timestamp, Open, High, Low, Close, Volume` = 48 bytes)** | **Elegida.** 1 año de velas de 1m (`525.600` velas) ocupa **24 MB** en RAM (cabe entero en la caché L3 del procesador). Además, al contener únicamente enteros de 64 bits y **cero punteros**, el runtime de Go 1.23 aloja el slice `[]domain.Candle` en páginas de memoria marcadas como **`noscan`**: el Garbage Collector las ignora por completo (`0 ns` de pausa de GC). |
| Struct con punteros, `string` (`Symbol`) o `float64` precalculados adentro | **Descartada.** Incluir un `string` en `Candle` obligaría al Garbage Collector a escanear millones de structs en cada ciclo y rompería la alineación de 48 bytes en caché L1. |

---

### D3. Frontera AoS $\leftrightarrow$ SoA y Reutilización de Buffers `[]float64`

| Opción | Evaluación y Veredicto |
| :--- | :--- |
| **AoS (`CandleSeries`) como estructura troncal + Extractores SoA efímeros (`ClosesFloat()` y `ClosesFloatInto(dst)`)** | **Elegida.** Cumple la Invariante 2: el almacenamiento, el resampleo, el Venue y el Ledger operan exclusivamente sobre `CandleSeries` en enteros $10^{-8}$. Los indicadores (`pkg/indicators`) consumen `[]float64` extraídos en $< 0,5\text{ ms}$ mediante `cs.ClosesFloat()` o con **0 alocaciones de memoria** mediante `cs.ClosesFloatInto(buf)`. |
| Mantener todo en SoA permanente | **Descartada.** Penaliza el bucle del Venue (que en el recorrido 4-Point Path necesita `Open, High, Low, Close, Volume, Timestamp` de la misma vela al mismo tiempo). |

---

### D4. Compresión (`Resample`) en RAM desde `1m` Directa en Enteros $10^{-8}$

| Opción | Evaluación y Veredicto |
| :--- | :--- |
| **Almacenar solo `1m` en disco y comprimir a `5m`, `15m`, `1h`, `4h`, `1d` en RAM sobre enteros $10^{-8}$** | **Elegida.** En Go, comprimir 1 año de `1m` (`525.600` velas) a `1h` toma **~1 milisegundo** (~12 ms para 4 años en todos los timeframes). Se ejecuta **una sola vez** al inicio de la corrida dentro de `FrameCache`, y de esa serie entera comprimida se extraen los `[]float64` para los indicadores. Garantiza coincidencia bit a bit entre la vela que evalúa el indicador y la vela del motor. |
| Guardar `15m`, `1h`, `4h`, `1d` precalculados en SQLite | **Descartada.** Viola la regla de única fuente de verdad (`1m`), infla la base de datos y crea riesgo de desincronización si se actualiza `1m`. |

**Protección de Desborde en `Volume`:**  
Al sumar los volúmenes de `1m` dentro de un bucket superior, antes de cada suma se comprueba `if accVol.Raw() > math.MaxInt64 - c.Volume.Raw()` devolviendo `ErrVolumeOverflow` si se superara el límite de 64 bits.

---

### D5. Reglas de Descarte de Cabeza y Cola al Comprimir (`Resample`)

Cuando comprimimos velas de `1m` para armar velas grandes (por ejemplo, juntar **60 velas de 1 minuto** para fabricar **1 vela de 1 hora** de `10:00` a `10:59`), los bordes del recorte de datos pueden estar incompletos:

1. **Descarte de Cabeza Incompleta (`Partial Head Drop`):**
   - **El problema:** Una vela de `1h` de Binance (`10:00` a `10:59`) toma su precio `Open` del minuto `10:00`. Si por algún motivo tus datos de `1m` empiezan a las `10:15`, te faltan los primeros 15 minutos de esa hora. Si armaras una vela de `1h` con los 45 minutos restantes (`10:15` a `10:59`), tendría como `Open` el precio de las `10:15` (falso) y un `High/Low` incompleto.
   - **La regla:** Si la primera vela de `1m` no es el minuto `00` exacto en que arranca el bloque (`firstTs % durMs != 0`), **ese primer bloque incompleto se tira a la basura** y la serie comprimida arranca recién en el siguiente bloque completo (`11:00`).
2. **Descarte de Cola en Formación (`Open Tail Drop` — Invariante 1):**
   - **El problema:** Supongamos que el reloj de simulación va por las `11:20`. Para la hora `11:00..11:59` recién tenés 21 minutos cerrados (`11:00` a `11:20`); faltan 39 minutos que todavía pertenecen al futuro. Si el compresor entregara esa vela de `1h` a medio hacer como si ya existiera, o peor aún, si en un backtest cargaras hasta las `11:20` y la usaras, estarías operando sobre una vela de 1h no cerrada.
   - **La regla:** Si la última vela de `1m` disponible no es el **último minuto exacto** del bloque (`(lastTs + 60_000) % durMs != 0`, ej. el minuto `11:59`), **ese último bloque está "en formación" y se descarta siempre**.
3. **¿Qué pasa si falta un minuto al medio de la hora (ej. `10:32`) pero están `10:00` y `10:59`?**
   - Como el bloque empezó a las `10:00` y ya pasó su minuto de cierre `10:59`, la hora **ya terminó** en el mundo real (simplemente Binance no tuvo datos en el minuto `10:32`). Por lo tanto, esa vela de `1h` **sí se entrega** (anotando en `nBase` que se formó con 59 minutos en vez de 60).

---

### D6. Tratamiento de Huecos (`Gaps`): Prohibido Inventar Datos

En varios momentos de la historia, Binance frenó el mercado por mantenimiento durante 1 o 2 horas (por ejemplo, de `02:00` a `03:59` no existen velas de `1m`).

1. **Prohibido Rellenar (`No Forward-Fill`):**
   - Muchos sistemas mediocres "rellenan" esos 120 minutos faltantes copiando 120 veces el último precio de cierre con `Volume = 0`.
   - **Por qué es veneno:** Si metés 120 velas falsas con el mismo precio, una media móvil de 50 periodos (`EMA 50`) se aplana artificialmente hacia ese precio, el `ATR` (volatilidad) cae a cero y los indicadores dan señales falsas que en el mercado real jamás existieron.
2. **Qué hace nuestro motor (`FindGaps` + `GapPolicy`):**
   - **En la base de datos y en memoria:** El hueco queda como hueco (salta de `01:59` directo a `04:00`, sin velas inventadas en el medio).
   - **Al cargar un rango para operar o testear (`LoadFrames`):** El detector `FindGaps` revisa si faltan minutos y ofrece dos políticas explícitas:
     - `GapPolicyRaise` (Modo Estricto, por defecto): Si pediste un rango que tiene un hueco adentro, frena de inmediato y te devuelve el error `*GapError` detallando exactamente de qué minuto a qué minuto faltan datos.
     - `GapPolicyAllow` (Modo Consciente): Te entrega las velas reales existentes (sin inventar nada) y te adjunta la lista `[]Gap` en el `FrameCache` para que el reporte deje constancia de los minutos ausentes.

---

### D7. Rangos Semi-Abiertos `[fromTs, toTs)` y Retroceso Automático de Inicio (`FloorToCoarsestBucket`)

Esta decisión resuelve dos problemas prácticos de coordinación temporal:

1. **Por qué rangos semi-abiertos `[fromTs, toTs)` (incluye `fromTs`, excluye `toTs`):**
   - Si cargás el Día 1 `[00:00, 24:00)` y después el Día 2 `[24:00, 48:00)`, el minuto exacto `24:00` entra solo en el Día 2. Si ambos extremos fueran inclusivos `[fromTs, toTs]`, el minuto `24:00` se cargaría duplicado en el borde entre ambos pedidos.
2. **Por qué `FloorToCoarsestBucket` (Retroceso Automático al Inicio del Bloque Mayor):**
   - Conectemos esto con **D5 (Descarte de Cabeza)**:
   - Imaginá que tu estrategia usa velas de `4h` (que en UTC arrancan a las `00:00`, `04:00`, `08:00`, `12:00`...) y vos le pedís al cargador: *"Cargame datos desde las `05:17`"*.
   - Si el cargador leyera de SQLite literalmente desde las `05:17`, cuando el compresor (D5) intente armar la vela de `4h` de `[04:00 a 08:00)`, va a ver que le faltan los minutos de `04:00` a `05:16` y **te va a tirar a la basura toda la vela de `4h` de `04:00 a 08:00)`**.
   - Para evitar perder esa primera vela grande, `FloorToCoarsestBucket` mira cuál es el timeframe más grande que pediste (`4h`), y **redondea automáticamente el inicio de lectura hacia abajo hasta las `04:00`** (`05:17` $\to$ `04:00`). Así lee de SQLite desde las `04:00` y tu primera vela de `4h` se arma completa con sus 240 minutos.

---

## 3. ARQUITECTURA DE ARCHIVOS Y CONTRATOS (`pkg/domain` e `internal/`)

```text
sr-aurum/
├── pkg/
│   └── domain/
│       ├── types.go            # [EXISTENTE - SE EXTIENDE] Price, Qty, Amount, Rate, VenueType, Symbol, Timeframe
│       ├── types_test.go       # [EXISTENTE - SE EXTIENDE] Tests de tipos y MulDiv
│       ├── timeframe.go        # [NUEVO] Catálogo Timeframe, duraciones y FloorToCoarsestBucket
│       ├── timeframe_test.go   # [NUEVO] Tests unitarios de grilla y alineación de buckets
│       ├── candle.go           # [NUEVO] Struct Candle (48B), FundingEvent, QuarantinedCandle
│       ├── candle_test.go      # [NUEVO] Tests de tamaño (48B), alineación y validación OHLC
│       ├── series.go           # [NUEVO] CandleSeries y extractores SoA ([]float64 / Into)
│       ├── series_test.go      # [NUEVO] Tests y benchmarks Zero-Alloc de extractores
│       ├── gap.go              # [NUEVO] Structs Gap, KnownGap, GapPolicy y GapError
│       └── gap_test.go         # [NUEVO] Tests de estructuras de huecos
└── internal/
    ├── config/
    │   ├── paths.go            # [NUEVO] Resolvedor dinámico AURUM_DATA_DIR (Invariante 11)
    │   └── paths_test.go       # [NUEVO] Tests de resolución de rutas sin hardcoding
    └── storage/
        ├── storage.go          # [NUEVO] Interfaces CandleReader, FundingReader, CandleRepository
        ├── resample.go         # [NUEVO] Algoritmo Resample, ResampleWithCounts, FrameCache, LoadFrames
        ├── resample_test.go    # [NUEVO] Paridad contra Binance CSV, Fuzzing de prefijo y bordes
        ├── gaps.go             # [NUEVO] FindGaps, ClassifyGaps, QuarantineKnownGaps, RenderGapReport
        ├── gaps_test.go        # [NUEVO] Propiedades de partición de grilla y cuarentena
        └── sqlite/
            ├── conn.go         # [NUEVO] OpenMarketReadOnly (mmap 3GB, query_only) y DDL nativo Go
            ├── conn_test.go    # [NUEVO] Tests de PRAGMAs, modo solo lectura y migración
            ├── market_repo.go  # [NUEVO] MarketRepo (Load1m, Stream iter.Seq2, LoadFunding, MigrateFromLegacy)
            └── market_repo_test.go # [NUEVO] Tests de lectura 1m, pre-alocación y benchmarks
```

---

## 4. ESQUEMA FÍSICO NATIVO EN `data/market.db` (VERSIÓN 1 GO)

```sql
-- Tabla principal: SOLO velas de 1m y SOLO los 6 campos de domain.Candle
CREATE TABLE candles_1m (
    venue   TEXT    NOT NULL CHECK (venue IN ('spot', 'usdm_perp')),
    symbol  TEXT    NOT NULL CHECK (symbol = upper(symbol) AND length(symbol) BETWEEN 5 AND 20),
    ts_ms   INTEGER NOT NULL CHECK (ts_ms % 60000 = 0
                                    AND ts_ms >= 1500000000000
                                    AND ts_ms <  4102444800000),
    open    INTEGER NOT NULL, -- unidades 1e-8 (domain.Price)
    high    INTEGER NOT NULL, -- unidades 1e-8 (domain.Price)
    low     INTEGER NOT NULL, -- unidades 1e-8 (domain.Price)
    close   INTEGER NOT NULL, -- unidades 1e-8 (domain.Price)
    volume  INTEGER NOT NULL CHECK (volume >= 0), -- unidades 1e-8 (domain.Qty)
    CHECK (low > 0 AND high >= low AND high >= open AND high >= close AND low <= open AND low <= close),
    PRIMARY KEY (venue, symbol, ts_ms)
) WITHOUT ROWID;

-- Eventos históricos de Funding Fee en contratos perpetuos (timestamps reales de API)
CREATE TABLE funding (
    venue            TEXT    NOT NULL CHECK (venue = 'usdm_perp'),
    symbol           TEXT    NOT NULL,
    funding_time_ms  INTEGER NOT NULL CHECK (funding_time_ms >= 1500000000000 AND funding_time_ms < 4102444800000),
    rate             INTEGER NOT NULL, -- unidades 1e-8 con signo (domain.Rate)
    mark_price       INTEGER,          -- unidades 1e-8; NULL si no vino en API histórica
    PRIMARY KEY (venue, symbol, funding_time_ms)
) WITHOUT ROWID;

-- Registro de velas imposibles aisladas en cuarentena durante la ingesta
CREATE TABLE candle_quarantine (
    venue              TEXT    NOT NULL CHECK (venue IN ('spot', 'usdm_perp')),
    symbol             TEXT    NOT NULL CHECK (symbol = upper(symbol) AND length(symbol) BETWEEN 5 AND 20),
    ts_ms              INTEGER NOT NULL CHECK (ts_ms % 60000 = 0
                                               AND ts_ms >= 1500000000000
                                               AND ts_ms <  4102444800000),
    dataset            TEXT    NOT NULL,
    filename           TEXT    NOT NULL,
    row_num            INTEGER NOT NULL CHECK (row_num >= 1),
    reason             TEXT    NOT NULL CHECK (length(reason) > 0),
    raw_row            TEXT    NOT NULL CHECK (length(raw_row) > 0),
    quarantined_at_ms  INTEGER NOT NULL,
    PRIMARY KEY (venue, symbol, dataset, filename, row_num)
) WITHOUT ROWID;

CREATE INDEX candle_quarantine_by_series ON candle_quarantine (venue, symbol, ts_ms);
```

### Consulta de Escaneo Directo (`Load1m`)
```sql
SELECT ts_ms, open, high, low, close, volume
FROM candles_1m
WHERE venue = ? AND symbol = ? AND ts_ms >= ? AND ts_ms < ?
ORDER BY ts_ms ASC;
```

---

## 5. PLAN DE CONSTRUCCIÓN DISEÑADO PARA `/atomic_local`

Para ejecutar la Fase 1 aprovechando tu flujo híbrido **`/atomic_local`** (`Qwen3-8B` / `Qwen3-Coder-30B-A3B` vía `scripts/atomic_local_runner.py`), el trabajo se divide en las **2 Etapas de `atomic_local`**:

### Etapa 1 (En Nube — Antigravity): Skeletons, Arnés de Tests (`*_test.go`) y `local_tasks.json`
El agente de nube prepara el terreno inmutable para que el LLM local no pueda "hacer trampa" modificando los tests:
1. Escribe todos los archivos **`*_test.go`** con los casos borde, fuzzers y el lector de los CSV de paridad de Binance (`BTCUSDT-{1m,1h,4h,1d}-slice.csv`).
2. Escribe los **Skeletons** (archivos `.go` con las firmas exportadas, tipos y `// TODO` en el cuerpo de las funciones) y las interfaces puras (`internal/storage/storage.go`).
3. Genera el manifiesto `.ai/tasks/fase_1_datos/local_tasks.json` con **7 tareas atómicas (`T1` a `T7`)**.

### Etapa 2 (Ejecución Autónoma Local — `scripts/atomic_local_runner.py`): Las 7 Tareas (`T1` a `T7`)

Cada tarea toca **un único archivo objetivo (`target_file`)**, tiene un comando `go test` determinista y realiza un commit automático al pasar en verde:

| ID Tarea | `tier` | `target_file` | Qué implementa el LLM Local | Comando Juez (`test_cmd`) |
| :---: | :---: | :--- | :--- | :--- |
| **`T1_domain_timeframe`** | `heavy` | `pkg/domain/timeframe.go` | Catálogo `TF1m..TF1M`, `DurationMs()`, `BucketStart()`, `IsFirstMinute()`, `IsLastMinute()` y `FloorToCoarsestBucket()`. | `go test -v ./pkg/domain -run "TestTimeframe\|TestFloorToCoarsestBucket"` |
| **`T2_domain_candle`** | `fast` | `pkg/domain/candle.go` | Struct `Candle` (48B), `Validate(stepMs)`, `CloseTime(stepMs)`, `IsBullish()`, `FundingEvent` y `QuarantinedCandle`. | `go test -v ./pkg/domain -run "TestCandle"` |
| **`T3_domain_series`** | `fast` | `pkg/domain/series.go` | `CandleSeries`, extractores SoA (`OpensFloat`, `HighsFloat`, `LowsFloat`, `ClosesFloat`, `VolumesFloat`), variantes Zero-Alloc `*FloatInto(dst)` y `ValidateSeries`. | `go test -v ./pkg/domain -run "TestSeries"` |
| **`T4_config_paths`** | `fast` | `internal/config/paths.go` | `ResolvePaths()` leyendo `AURUM_DATA_DIR`, `AURUM_CONFIG_DIR`, `AURUM_LEGACY_DIR` y métodos `MarketDBPath()`, `BinanceFixturesDir()`, etc. (Invariante 11). | `go test -v ./internal/config -run "TestResolvePaths"` |
| **`T5_storage_gaps`** | `heavy` | `internal/storage/gaps.go` | `FindGaps`, `FindSeriesGaps`, `QuarantineKnownGaps`, `ClassifyGaps` y `RenderGapReport` (port exacto de `z_legacy_python/src/sr_aurum/data/gaps.py`). | `go test -v ./internal/storage -run "TestGaps\|TestClassify\|TestQuarantine\|FuzzFindGaps"` |
| **`T6_storage_resample`** | `heavy` | `internal/storage/resample.go` | `Resample`, `ResampleWithCounts`, `FrameCache` y `LoadFrames` con descarte de cabeza/cola, protección de overflow de volumen y paridad bit a bit con Binance. | `go test -v ./internal/storage -run "TestResample\|TestFrameCache\|TestLoadFrames\|FuzzResample"` |
| **`T7_sqlite_repo`** | `heavy` | `internal/storage/sqlite/market_repo.go` | `Load1m` (con pre-alocación exacta), `Stream` (`iter.Seq2` Go 1.23), `SeriesBounds`, `LoadFunding`, `LoadQuarantined`, `InsertCandles` y `MigrateFromLegacyDB`. | `go test -v ./internal/storage/sqlite/...` |

---

## 6. MATRIZ DE TESTS Y CRITERIOS DE ACEPTACIÓN

| Archivo de Test | Test / Propiedad | Qué Falla Real Atrapa |
| :--- | :--- | :--- |
| `pkg/domain/candle_test.go` | `TestCandleMemoryLayout48Bytes` | Verifica `unsafe.Sizeof(Candle{}) == 48` y `Alignof == 8`. |
| `pkg/domain/series_test.go` | `BenchmarkClosesFloatIntoZeroAlloc` | Verifica `0 allocs/op` al reutilizar el buffer `[]float64`. |
| `internal/storage/resample_test.go` | `TestResampleMatchesBinanceFixturesBitwise` | **Criterio F1.5:** Igualdad entera bit a bit de `1m` $\to$ `1h`, `4h`, `1d` contra los CSV oficiales de Binance. |
| `internal/storage/resample_test.go` | `FuzzResamplePrefixInvariance` | **Invariante 1:** `Resample(base[:t], tf)` es prefijo exacto de `Resample(base, tf)` para cualquier corte $t$. |
| `internal/storage/gaps_test.go` | `FuzzFindGapsGridPartition` | $\text{Presentes} \cup \text{Huecos} == \text{Grilla}$, disjuntos y maximales. |
| `internal/storage/sqlite/market_repo_test.go` | `TestMarketRepoReadOnlyAndMmap` | Verifica escaneo rápido desde `candles_1m`, bloqueo de escrituras en `mode=ro` y migración desde la DB legacy. |
