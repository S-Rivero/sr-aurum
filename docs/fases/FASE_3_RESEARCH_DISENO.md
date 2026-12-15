# FASE 3 — RESEARCH Y OPTIMIZACIÓN MASIVA / SWEEPER (GO 1.23)
**Especificación de Co-Diseño, Auditoría Adversarial Consolidada, Arquitectura Concurrente y Plan de Ejecución por Bloques (`B1..B5`)**

---

> **Estado del Documento:** Diseño Auditado y Actualizado tras Revisión Adversarial (`C1..C8` + `Acuerdo_C6_v3` + `M1..M5` + Refuerzos `R1..R7`).  
> **Rama objetivo recomendada:** `go/fase-3-research-y-sweeper` (creada desde `go/fase-2-motor` o `main` tras merge; nunca trabajar directo sobre `main`).  
> **Invariantes Aplicables:** Invariante 1 (Sin Look-Ahead), Invariante 2 (Punto Fijo $10^{-8}$ sin `float64` en dinero/tasas/filtros + Zero-Alloc en hot-path), Invariante 3 (Invariante Contable Exacta), Invariante 6 (Tracking Error Cero — mismo `Ledger` y `TradingLoop`), Invariante 7 (Mesetas, No Picos), Invariante 8 (Holdout Sellado), Invariante 10 (Cero secretos/DBs en Git), Invariante 11 (Single Source of Truth de rutas en `internal/config/paths.go`), Invariante 12 (Server-Side SL obligatorio / Acuerdo D6), Invariante 13 (Tipado en `pkg/domain`) y [`SEGURIDAD_Y_AUDITORIA.md`](../arquitectura/SEGURIDAD_Y_AUDITORIA.md).

---

## 1. Decisiones Congeladas en Co-Diseño y Auditoría Adversarial (Chat 1)

| # | Decisión | Acuerdo Congelado | Justificación |
| :---: | :--- | :--- | :--- |
| **D1** | **Grilla YAML Dedicada, Validación de Parámetros + `leverage`, Filtros, Orden Canónico y Dry-Run (`C4`, `M2`, `R7`)** | Archivo YAML dedicado en `config/research/sweeps/<sweep_id>.yaml` (`swp_[0-9a-f]{8}`) referenciando `profile_ref` y `sleeve_id`, con `max_combinations` (default `10000`) y `on_constraint_violation` (`"error"` \| `"skip"`). Tres formatos inequívocos por parámetro: fijo escalar, lista explícita (`!!seq`, cuyos valores se ordenan ascendentemente y deduplican al expandir `ExpandedAxis`) y rango struct (`!!map` `{min, max, step}`). Toda clave en `params:` se valida en load-time contra `StrategyTemplate.Params`, aceptando además el parámetro reservado de sleeve **`leverage`** (`!!int`, validado contra venue `spot == 1`, `[1, inst.MaxLeverage]` en `usdm_perp` y tope SL Acuerdo D6, con `AffectsTech = false`). Regla de comillas D2: `!!str` obligatorio en decimales/rates/timeframes/fechas/IDs; `!!int` y `!!bool` sin comillas. Hereda `constraints` de la plantilla y suma `filters:` (`lt/lte/gt/gte/eq/neq/ratio_gte/ratio_lte/diff_gte`) evaluados en punto fijo $10^{-8}$. `LoadAndResolveProfile` recibe `[minLoadStartMs, window.EndMs)` activando `ResolveInstrumentSpecForWindow` (Acuerdo D5). Dry-Run obligatorio previo a abrir `market.db`. | Separa experimentos de research del perfil operativo, frena errores de tipeo en parámetros antes de tocar SQLite, permite barrer `leverage` reutilizando el 100% de `FeatureCache`, evita explosión combinatoria y previene look-ahead en especificaciones históricas de instrumento. |
| **D2** | **Períodos `IS` (2017–2022) Categorizados por Régimen + `OOS` Final + Holdout Sellado + Borde `EvalStartMs` (`C3`, `C7`, `R1`)** | Sello obligatorio en `config/research/holdout.yaml` (`cutoff` UTC `Z`, `applies_to: "all"`), validado con `AssertHoldoutSealed` antes de leer SQLite. El bloque histórico In-Sample (`IS`, ej. `2017..2022`) se divide en períodos/folds consecutivos (`P1, P2, ... Pk`, o modos `IS_PERIODS`, `FIXED_SPLIT`, `ROLLING`, `ANCHORED`) con `LoadStartMs` alineado vía `domain.FloorToCoarsestBucket(EvalStartMs - warmupMs, allActiveTFs...)`. Cada período calienta indicadores desde `LoadStartMs` (consumiendo eventos de funding con `FundingTimeMs <= currentMinuteEndTs` y anclando `EquitySampler` en `(EvalStartMs, InitialCapital)` al cerrar la última vela de warmup, `R1`), arranca con `Ledger` limpio a `InitialCapital` en `EvalStartMs` y se clasifica automáticamente como `BULL`, `BEAR` o `LATERAL` según `BuyAndHoldCAGR`. Los períodos posteriores (`OOS`) se reservan para validar al final las estrategias candidatas descubiertas en `IS`. | Garantiza cero look-ahead (Invariante 1), elimina el cobro fantasma de funding a las `00:00:00Z` en el arranque del período, protege el Holdout (Invariante 8), evita pérdida por Head Drop D5 y permite contrastar si una estrategia ganadora en un período Bull también gana en otros períodos Bull y cómo se comporta en Bear/Lateral. |
| **D3** | **Worker Pool (12 hilos), Carga Acotada a Folds, Sub-Slice MTF Exacto, Scratch Privado, Singleflight Multi-Salida, LRU y `Reset()` (`C1`, `C2`, `C3`, `R2`, `R3`)** | `SharedDataset` carga desde `market.db` **1 sola vez** y **únicamente** el rango `[min(win.LoadStartMs), max(win.EndMs))` cubierto por los folds seleccionados en el sweep (100% Read-Only, Zero-Copy), pre-resampleando la unión de todos los TFs de la grilla (`AllRequiredTFs`) con `High/Low/Close []float64`. Cada período recorta sus series con `SharedTFData.Slice` por búsqueda binaria exigiendo `Timestamp >= win.LoadStartMs` y `CloseTime(tfDurMs) <= win.EndMs` (`R3`). Ejecución en orden **Período afuera / Celdas adentro** haciendo `FeatureCache.Clear()` al cambiar de período. Cada worker (`1..12`) posee su propio `WorkerScratch{S1, S2 []float64}` privado reutilizable para `MACDInto`/`BBandsInto`/`StochasticInto`/`ADXInto` (`0 data races`, `0 allocs`). `FeatureCache` con Singleflight (`ready chan`) pre-publica las series hermanas al calcular un indicador compuesto. `NewTradingLoop` prioriza `cfg.InitialLedgerCap > 0` (`128 KiB/worker`, `R2`), y `TradingLoop.Reset` + `HistoricalClock.Reset` limpian exhaustivamente todo el estado entre corridas. | Elimina el churn de `~40 MiB/corrida` y la prealocación de `~33,6 MiB/worker` de `minutes/4`, evita data races en buffers scratch de indicadores compuestos, impide contaminación de estado o de caché entre folds y mantiene sincronía 1:1 de índices entre `HistoricalClock` y `FeatureCache`. |
| **D4** | **Métricas Regularizadas (`Acuerdo_C6_v3`), Snapshot Realista al Cierre, 5 Perfiles con Umbral Anualizado Configurable y Columnas `Bull/Bear/Lateral` (`C5`, `C6`, `C7`, `M3`, `M4`, `R5`, `R6`)** | Mismo `Ledger` en Sweep, Backtest y Vivo (Invariante 6); tanto `EquitySampler` como `DrawdownTracker` operan sobre `NetEquity` (descontando `AccruedFeesNetUSDT`). En `ExtractTradeCycles`, `prevLocked = e.LockedMargin` se sincroniza en **cada** asiento (absorbiendo funding en cascada y DCA). Si al cerrar un período queda posición abierta (`CurrentPos.IsOpen`), se toma un **snapshot de cierre** (`Close-At-Fold-End` al `lastCandle.Close` con `ExitReasonEndWindow` y `OpenAtEnd = true`) descontando la comisión Taker estimada de cierre (`estCloseNetFee`) **tanto en el ciclo de `TradeCycle` como en `FinalNetEquityUSDT`** (`R6`, garantizando siempre $\sum \text{TradeCycle.NetPnL} == \text{FinalNetEquityUSDT} - \text{InitialCapitalUSDT}$). Regularización `Acuerdo_C6_v3` con pisos positivos estrictos en denominadores (sin techo artificial `999.9999`): `Calmar` con `DD_floor = 0.01`, `ProfitFactor` con `LossPrior_total = 0.005 * InitialCapital`, `Payoff` con piso escalado por trade `LossPrior_trade = (0.005 * InitialCapital) / max(TotalTrades, 1)`, `Sortino`/`Sharpe` con `sigma_floor = 0.002` diario y bucket diario UTC `(ts.Raw()-1)/DayInMs`. Cinco etiquetas de perfil (`LOW_FREQ_HOLDING`, `SNIPER_LOW_FREQ`, `ASYMMETRIC_TREND`, `BALANCED`, `INACTIVE`) clasificadas por **trades anualizados (`TradesPerYear`)** contra `low_freq_max_trades_per_year` (default `10`, configurable en el YAML del sweep, `R5`). | Garantiza `0 Inf` y `0 NaN` analíticamente sin truncar en `999.9999`, mantiene consistencia dimensional entre `ProfitFactor` y `Payoff`, cierra al centavo la identidad entre cuenta y trades cuando `OpenAtEnd == true`, y permite ajustar el umbral de frecuencia (`trades/año`) en `data/research.db`. |
| **D5** | **Cero Descarte In-Run, Vecindad 8B, `TradesHash` Completo y Persistencia SQLite Unificada (`data/research.db`) (`C8`, `M2`, `R4`, `R5`)** | **Cero descarte in-run:** se persisten el 100% de las celdas válidas ejecutadas (indexadas determinísticamente en `results[cell.LinearIndex]` sin locks) para habilitar análisis estadístico posterior por script (Regresión Lineal/Logística, KNN, filtros SQL y cruces) sin sesgo de supervivencia. `TradesHash` hashea todos los asientos reales del `Ledger` (`SequenceID > 1`, cubriendo posiciones abiertas al final). Las celdas `[X]` podadas por `constraints`/`filters` no cuentan como vecinas fallidas; se aplica la **Opción 8B** registrando `CenterScore` (alimentado con `ISGlobal.MedianScore`), `NeighborhoodMedian`, `ExistingNeighbors`, `NeighborCoverage`, `PenalizedPlateauScore` y `PassedPlateau`. Al finalizar el sweep, los resultados se guardan exclusivamente en la base SQLite dedicada **`data/research.db`** abierta mediante `sqlite.OpenSQLiteReadWrite` desde `internal/storage/sqlite/conn.go` (`R4`, 4 tablas relacionales: `sweep_runs`, `sweep_periods`, `sweep_cells`, `sweep_cell_periods`, ignorada en `.gitignore` cumpliendo Invariante 10 sin tocar `data/market.db`). | Cumple Invariante 7 e Invariante 10 sin perder información estadística del espacio de búsqueda, unifica el registro del driver SQLite Pure Go en `conn.go`, evita ensuciar el repo con archivos `.csv`/`.json` sueltos y permite consultar subgrupos o cruzar estrategias Bull/Bear/Lateral con queries SQL directas o scripts de ML. |

---

## 2. Arquitectura y DAG de Paquetes (Cero Ciclos)

```text
[ cmd/sweep ]  (CLI: plan | run -> consola + persistencia SQLite en data/research.db)
       │
       ├──► [ internal/sweeper ] (Grid/Filtros/Dry-Run, Períodos WFO/Holdout, FeatureCache LRU+Singleflight, Pool, Store SQLite)
       │          │
       │          ├──► [ internal/research/metrics ] (TradeCycles + Snapshot Cierre, NetEquity, Ratios Acuerdo_C6_v3, Perfiles, DSR)
       │          ├──► [ internal/research/plateau ] (Meseta ortogonal 8B, TradesHash, Ejes Inertes, Cobertura Vecinal)
       │          ├──► [ internal/runtime ] (CompileSleeve, AssembleWithResolvedFeatures, AssembleConfigOnly)
       │          ├──► [ internal/config ] (Paths, HoldoutConfig, SweepConfigYAML, validación D2/D4/D5)
       │          ├──► [ internal/storage ] (Load1m, LoadFunding, Resample)
       │          ├──► [ internal/storage/sqlite ] (OpenMarketReadOnly, OpenSQLiteReadWrite)
       │          └──► [ internal/engine/{loop,ledger,clock,treasury,venue,rules} ]
       │
       └──► [ pkg/indicators ], [ pkg/domain ]
```

### Reglas Estrictas del DAG y Dependencias (`M1`, `R4`)
- `internal/research/metrics` **solo** importa stdlib, `pkg/domain`, `internal/engine/ledger`, `internal/engine/venue` e `internal/engine/treasury`. Jamás importa `internal/sweeper`, `internal/runtime` ni `internal/config`.
- `internal/research/plateau` **solo** importa stdlib, `pkg/domain` e `internal/research/metrics`.
- `internal/engine/ledger`, `internal/engine/clock` e `internal/engine/loop` **no importan** `internal/config`, `internal/runtime`, `internal/research/*` ni `internal/sweeper`.
- `internal/config` **no importa** `internal/engine/*`, `internal/runtime`, `internal/research/*` ni `internal/sweeper` (solo stdlib, `pkg/domain` y `gopkg.in/yaml.v3`).
- `internal/storage/sqlite/conn.go` es el **único** archivo del repositorio que registra el driver `_ "modernc.org/sqlite"` (`R4`); `internal/sweeper` abre `market.db` con `sqlite.OpenMarketReadOnly` y `research.db` con `sqlite.OpenSQLiteReadWrite`.
- **Sincronización de `.ai/rules/human/dependencias.md` (`M1`, `R4`):** En el Bloque B1 se actualiza la línea 30 del driver SQLite a `_ "modernc.org/sqlite"` (Pure Go, 0 CGO, solo en `conn.go`), se registran en modo Append-Only los paquetes de la stdlib de Go 1.23 utilizados en Fase 3 (`"container/list"`, `"sync/atomic"`, `"flag"`, `"sort"`) y se recompila `.ai/rules/compiled/dependencias.json`.

### Árbol de Archivos de Fase 3
```text
sr-aurum/
├── .ai/rules/
│   ├── human/dependencias.md                     # + Driver modernc.org/sqlite (R4) + stdlib Fase 3 (M1)
│   └── compiled/dependencias.json                # Sincronizado vía skill-manage-rules
├── config/
│   └── research/
│       ├── holdout.yaml                          # Sello inmutable: cutoff UTC Z + applies_to: "all"
│       └── sweeps/
│           └── swp_00000001.yaml                 # Ejemplo versionado de sweep sobre strat_00000001@v1
├── pkg/
│   └── domain/
│       └── types.go                              # + MarketRegime (RegimeBull/RegimeBear/RegimeLateral, Invariante 13)
├── internal/
│   ├── config/
│   │   ├── paths.go                              # + HoldoutPath(), SweepsDir(), ResearchDBPath()
│   │   ├── schema.go                             # + ReSweepID, HoldoutConfig, SweepConfigYAML, etc.
│   │   └── research.go                           # LoadHoldout, AssertHoldoutSealed, LoadSweepConfig
│   ├── storage/
│   │   └── sqlite/
│   │       └── conn.go                           # + OpenSQLiteReadWrite(dbPath) con WAL sin SchemaDDL de market.db (R4)
│   ├── engine/
│   │   ├── clock/
│   │   │   └── clock.go                          # + HistoricalClock.Reset(activeTFs, tfCandles) (C2)
│   │   ├── ledger/
│   │   │   ├── journal.go                        # + Ledger.Reset(symbol, initialCapital)
│   │   │   └── sampler.go                        # + EquitySample.AccruedFeesNet, ObserveWithFees, NetEquity, Reset
│   │   └── loop/
│   │       ├── loop_sizing.go                    # + LoopConfig.InitialLedgerCap, LoopConfig.EvalStartMs
│   │       └── loop.go                           # + Prioridad InitialLedgerCap (R2), Reset (C2), DDTracker neto (C6), EvalStartMs (R1)
│   ├── runtime/
│   │   └── assembler.go                          # + AssembleWithResolvedFeatures(...), AssembleConfigOnly(...)
│   ├── research/
│   │   ├── metrics/
│   │   │   ├── trades.go                         # ExtractTradeCycles (prevLocked en cada evento + Snapshot cierre), TradesHash
│   │   │   ├── metrics.go                        # RunMetrics, Ratios Acuerdo_C6_v3 (Payoff por trade, 0 tope 999.9999), DSR
│   │   │   └── regime.go                         # ClassifyRegime (BULL/BEAR/LATERAL), ClassifyStrategyProfile (trades/año, R5)
│   │   └── plateau/
│   │       └── plateau.go                        # GridAxis, CellPlateauStats, InertAxes, Vecindad 8B sin descarte
│   └── sweeper/
│       ├── grid.go                               # Expansión ordenada/deduplicada, soporte leverage (R7), filtros 1e-8, stream
│       ├── dryrun.go                             # PlanSweep: Brutas/Filtradas/Válidas, unión de TFs, validación D5/D6, RAM estimada
│       ├── split.go                              # BuildWindows (IS_PERIODS, FIXED_SPLIT, ROLLING, ANCHORED) + FloorToCoarsestBucket
│       ├── cache.go                              # SharedTFData.Slice (R3) + FeatureCache: Singleflight multi-salida + LRU + Clear()
│       ├── pool.go                               # RunSweep: Período-Outer/Celdas-Inner, workerScratch, recolección sin locks
│       └── store_sqlite.go                       # SaveSweepToSQLite (data/research.db: 4 tablas indexadas vía OpenSQLiteReadWrite)
└── cmd/
    └── sweep/
        └── main.go                               # CLI: aurum-sweep plan | run (persiste resultados en data/research.db)
```

---

## 3. Especificación Detallada de Contratos y Casos Borde

### 3.1 Esquema YAML de Holdout y Sweep (`internal/config`)

#### `config/research/holdout.yaml`
```yaml
cutoff: "2023-10-01T00:00:00Z"
applies_to: "all"
```
- **Reglas de validación:**
  - `KnownFields(true)` obligatorio.
  - `cutoff` debe ser `QuotedTimestamp` (`!!str` con sufijo `Z` obligatorio).
  - `applies_to` debe ser exactamente `"all"`.
  - `AssertHoldoutSealed(endMs, cutoffMs domain.Timestamp) error`: retorna error explícito si `endMs <= 0 || cutoffMs <= 0 || endMs > cutoffMs`. Se invoca **antes** de abrir `market.db` y nuevamente al validar los slices cargados (defensa en profundidad, Invariante 8).

#### `config/research/sweeps/swp_00000001.yaml`
```yaml
sweep_id: "swp_00000001"
label: "smoke_ema_rsi_sweep"
profile_ref: "usr_00000001/prof_00000001"
sleeve_id: "slv_00000001"

max_combinations: 10000
on_constraint_violation: "skip" # "error" | "skip"

execution:
  workers: 0                    # 0 = runtime.NumCPU() (12 en Ryzen 5 5600G)
  feature_cache_max_mb: 1024    # default 1024 MiB local (256-512 MiB en VPS)
  initial_ledger_cap: 2048      # 2048 * 64B = 128 KiB por worker (R2)

window:
  mode: "IS_PERIODS"            # "IS_PERIODS" | "FIXED_SPLIT" | "ROLLING" | "ANCHORED"
  start: "2018-01-01T00:00:00Z"
  end: "2022-07-01T00:00:00Z"   # validado <= holdout.cutoff antes de leer SQLite
  warmup_days: 60               # mínimo previo a eval_start; alineado con FloorToCoarsestBucket
  period_days: 180              # para IS_PERIODS: divide [eval0, end) en períodos IS consecutivos P1..Pk
  fixed_is_end: ""              # obligatorio solo si mode == "FIXED_SPLIT"
  train_days: 365               # obligatorio si mode == "ROLLING" | "ANCHORED"
  test_days: 180                # obligatorio si mode == "ROLLING" | "ANCHORED"
  step_days: 180                # obligatorio si mode == "ROLLING" | "ANCHORED"

params:
  tf_fast:    "1h"
  tf_slow:    "4h"
  rsi_period: {min: 7, max: 21, step: 7}
  ema_fast:   9
  ema_slow:   [21, 50, 100]
  sl_pct:     "0.05"
  tp_pct:     {min: "0.05", max: "0.20", step: "0.05"}
  # Opcional (R7): también admite "leverage" (!!int, fijo, lista [1, 2, 3] o rango {min, max, step})

filters:
  - {left: "$tp_pct", op: "ratio_gte", right: "$sl_pct", factor: "1.5"}
  - {left: "$ema_slow", op: "diff_gte", right: "$ema_fast", min_diff: 12}

plateau:
  target_metric: "sortino"             # "calmar" | "sortino" | "sharpe" | "excess_cagr" | "profit_factor"
  min_trades: 0                        # opcional (default 0; sin filtro rígido de 30)
  low_freq_max_trades_per_year: 10     # umbral anualizado configurable (< N trades/año -> HOLDING / SNIPER) (R5)
  max_dd_limit: "0.40"                 # opcional ("0" = sin tope)
  plateau_fraction: "0.25"             # vecinas válidas deben conservar >= fraction * center_score
  reject_corners: true                 # configurable (marca PassedPlateau, jamás borra la celda de la tabla)
  bull_cagr_threshold: "0.20"          # > +20% anual B&H -> BULL
  bear_cagr_threshold: "-0.20"         # < -20% anual B&H -> BEAR
```

#### Reglas Estrictas de Parseo de `SweepParamSpecYAML`, Soporte de `leverage` (`R7`) y Resolución de Ventana (`C4`)
Cada entrada en `params:` implementa `UnmarshalYAML(value *yaml.Node) error` inspeccionando `value.Kind`:
1. **`yaml.ScalarNode` (Fijo):** captura `RawScalar{Present: true, Tag: value.Tag, Value: value.Value, Line: value.Line}`.
2. **`yaml.SequenceNode` (Lista explícita):** decodifica `[]RawScalar` (debe tener `len >= 1`).
3. **`yaml.MappingNode` (Rango struct):** exige únicamente las claves `min`, `max`, `step` (rechaza claves extra con error).
4. **Validación de Existencia en Plantilla + Soporte de `leverage` (`R7`) y Regla de Comillas (`D2`):**
   - Toda clave `name` declarada en `sweep.Params` se valida en load-time: debe existir en `tpl.Params[name]` o ser la clave reservada de sleeve **`"leverage"`** (`ParamTypeInt`). Cualquier clave inexistente o mal tipeada falla de inmediato antes de expandir la grilla o abrir `market.db`.
   - Si se declara `"leverage"` en `sweep.Params`:
     - Cada valor debe ser `!!int` (`>= 1`). Si el sleeve es `venue == "spot"`, cualquier `leverage != 1` falla en load-time; si es `venue == "usdm_perp"`, debe cumplir `1 <= leverage <= inst.MaxLeverage` y respetar el Acuerdo D6 (`fixed_stop_capital_pct <= 0.30` cuando `leverage > 1`).
   - Si el tipo en plantilla es `decimal`, `rate` o `timeframe`, **cada** `RawScalar` (fijo, elemento de lista, o `min`/`max`/`step`) **debe tener `Tag == "!!str"`**. Un `!!float` o `!!int` sin comillas falla explícitamente al cargar el sweep.
   - Si el tipo es `int` (o `"leverage"`), **cada** `RawScalar` debe tener `Tag == "!!int"` (sin comillas).
   - Si el tipo es `bool`, `Tag == "!!bool"` (solo permitido fijo o lista sin rango).
   - En rangos (`{min, max, step}`): `step > 0`, `min <= max`, y se expande por suma entera exacta (`int64` para `int` o `int64` en escala $10^{-8}$ para `decimal`/`rate`, **prohibido `float64`** en la generación del rango).
5. **Integración obligatoria con `ResolveInstrumentSpecForWindow` (`C4` / Acuerdo D5):**
   - Al resolver el perfil referenciado por `profile_ref`, `LoadSweepContext` / `PlanSweep` invoca `config.LoadAndResolveProfile` pasando explícitamente `StartMs: minLoadStartMs` y `EndMs: sweepCfg.Window.End.Ms`.
   - Esto garantiza que se seleccione el tramo histórico real de `instruments.yaml` vigente en esa ventana (sin look-ahead de `min_notional`) y que falle en load-time si el rango no está cubierto o cruza un cambio de `tick_size`/`lot_size`/`min_notional`.
6. **Anti-*Path Traversal* y Seguridad (`SEGURIDAD_Y_AUDITORIA.md`):**
   - `sweep_id` validado con `^swp_[0-9a-f]{8}$`.
   - Resolución de ruta mediante `ConfinePathWithinDir` dentro de `Paths.SweepsDir()` (y `holdout.yaml` dentro de `Paths.ConfigDir`).
   - Rechazo de `forbiddenSecretKeys` y respeto de `CallerUserID` en `LoadOptions`.

---

### 3.2 Generación de Grilla, Ordenamiento Canónico, Filtros Exactos en $10^{-8}$ y Dry-Run (`internal/sweeper`)

#### Firmas Clave (`internal/sweeper/grid.go` y `dryrun.go`)
```go
// FilterOp identifica el operador relacional soportado en filtros del sweep.
type FilterOp string

const (
	FilterLT       FilterOp = "lt"
	FilterLTE      FilterOp = "lte"
	FilterGT       FilterOp = "gt"
	FilterGTE      FilterOp = "gte"
	FilterEQ       FilterOp = "eq"
	FilterNEQ      FilterOp = "neq"
	FilterRatioGTE FilterOp = "ratio_gte" // left >= right * factor (aritmética exacta 128b)
	FilterRatioLTE FilterOp = "ratio_lte" // left <= right * factor
	FilterDiffGTE  FilterOp = "diff_gte"  // left - right >= min_diff
)

// ExpandedAxis representa un eje de búsqueda validado, deduplicado y ordenado ascendentemente.
type ExpandedAxis struct {
	Name        string
	ParamType   string
	Values      []config.RawScalar
	AffectsTech bool // true si el parámetro participa en features/entry_rule/exit_rule; false si solo afecta risk/exits/leverage
}

// GridCell representa una celda puntual del producto cartesiano de ejes variables y fijos.
type GridCell struct {
	LinearIndex      int64
	Coords           []int // índice en cada eje variable (len == len(VariableAxes))
	Overrides        map[string]config.RawScalar
	LeverageOverride int64 // > 0 si la grilla barre "leverage" (R7); 0 usa sleeve.Leverage
}

// DryRunReport resume la planificación completa del sweep sin abrir market.db.
type DryRunReport struct {
	SweepID               string
	BruteCombinations     int64
	FilteredOut           int64
	ValidCombinations     int64
	MaxCombinations       int64
	Windows               []WindowMeta
	AllRequiredTFs        []domain.Timeframe
	UniqueFeaturesByTF    map[domain.Timeframe][]indicators.FeatureSpec
	TotalUniqueFeatures   int
	EstimatedCandlesRAMMB float64
	EstimatedCacheRAMMB   float64
	EstimatedLedgersRAMMB float64
	FeatureCacheMaxMB     int
	CacheExceedsBudget    bool
	Warnings              []string
}
```

#### Reglas de Construcción, Ordenamiento Canónico (`M2`) y Unión de Timeframes (`C1`)
1. **Ordenamiento Canónico y Deduplicación de Ejes (`M2`):**
   - Al expandir cada parámetro (sea rango `{min, max, step}` o lista explícita `!!seq`), sus valores se **ordenan ascendentemente y se deduplican** según su dominio (`int` por `IntVal`, `decimal`/`rate` por `FixedRaw`, `timeframe` por `DurationMs()`, `bool` como `false < true`).
   - Esto garantiza que en cualquier lista explícita (ej. `ema_slow: [100, 21, 50]` o `tf_fast: ["4h", "15m", "1h"]`), un paso `±1` en `Coords` corresponda siempre al vecino inmediato real.
2. **Clasificación de Ejes (`AffectsTech`) y Orden *Indicadores Afuera / Riesgo Adentro* (`R7`):**
   - Todo parámetro `$p` referenciado en `tpl.Features`, `tpl.EntryRule` o `tpl.ExitRule` marca `AffectsTech = true`.
   - Todo parámetro usado únicamente en `tpl.Risk` **o el parámetro reservado `leverage` (`R7`)** marca `AffectsTech = false`.
   - `VariableAxes` se ordena determinísticamente con **`AffectsTech == true` en las posiciones externas** (varían más lento) y **`AffectsTech == false` en las posiciones internas** (varían más rápido), desempate alfabético por `Name`. Así, al variar `sl_pct`, `tp_pct` o `leverage`, se reutiliza el 100% de las series de `FeatureCache` sin recalcular indicadores.
3. **Evaluación Exacta de `constraints` + `filters` y Unión de Timeframes (`C1`):**
   - **Prohibido `float64`:** `ratio_gte` y `ratio_lte` se evalúan en punto fijo $10^{-8}$ con `domain.MulDiv` (128 bits).
   - Durante `PlanSweep`, además de verificar `ValidCombinations > 0` y `ValidCombinations <= MaxCombinations`, se recolecta **`AllRequiredTFs`** (la **unión ordenada** de todos los `domain.Timeframe` requeridos por todas las celdas válidas más `SampleInterval` y `1m`), garantizando que si un eje barre timeframes (`tf_fast: ["15m", "1h", "4h"]`), `SharedDataset` los pre-resamplee todos una sola vez.

---

### 3.3 Períodos `IS` (2017–2022), Validación `OOS`, Holdout y Warmup Causal (`internal/sweeper/split.go`, `internal/engine`)

#### Modos de Ventana e Identificación Simple de Períodos (`C3`, `C7`)
```go
type WFOMode string

const (
	WFOISPeriods  WFOMode = "IS_PERIODS"  // Divide el bloque IS (ej. 2017..2022) en períodos consecutivos P1..Pk
	WFOFixedSplit WFOMode = "FIXED_SPLIT" // 1 tramo IS + 1 tramo OOS
	WFORolling    WFOMode = "ROLLING"     // Ventana deslizante train/test
	WFOAnchored   WFOMode = "ANCHORED"    // Ventana anclada desde el inicio
)

// WindowMeta identifica de forma simple un período/fold temporal del sweep con su régimen real.
type WindowMeta struct {
	WindowID       string               // ID simple: "P1_IS", "P2_IS"... o "F0_IS", "F0_OOS"
	FoldIndex      int                  // 0, 1, 2...
	Kind           string               // "IS" | "OOS"
	LoadStartMs    domain.Timestamp     // Inicio físico alineado con FloorToCoarsestBucket(EvalStartMs - warmupMs)
	EvalStartMs    domain.Timestamp     // Inicio efectivo del TradingLoop (Ledger limpio con InitialCapital)
	EndMs          domain.Timestamp     // Fin exclusivo; siempre <= holdout.CutoffMs
	Regime         domain.MarketRegime  // "BULL" | "BEAR" | "LATERAL" (calculado sobre BuyAndHoldCAGR de este tramo)
	BuyAndHoldCAGR float64
	BuyAndHoldDD   float64
}
```
- **Reglas de construcción (`BuildWindows`):**
  1. Valida `window.Start < window.End` y llama `config.AssertHoldoutSealed(window.End, holdout.CutoffMs)` **antes de abrir `market.db`**.
  2. **Alineación MTF Anti-Head-Drop (`C3`):** Para todo tramo, `rawLoadStart := EvalStartMs.Add(-warmupMs)` se alinea hacia abajo al múltiplo del timeframe más grande del sweep:
     `LoadStartMs = domain.FloorToCoarsestBucket(rawLoadStart, allRequiredTFs...)`.
  3. **Modo `IS_PERIODS` (`C7` — Barrido por Períodos In-Sample):**
     - Parte el bloque `[eval0, window.End)` en períodos `IS` consecutivos de `period_days` (`P1_IS`, `P2_IS`, ..., `Pk_IS`), cada uno con su propio `LoadStartMs` de warmup previo y su `EvalStartMs` limpio.
     - Permite evaluar las celdas sobre múltiples períodos entre `2017` y `2022`, categorizar cada período como `BULL`, `BEAR` o `LATERAL`, y cruzar si una celda ganadora en un período Bull también gana en los demás períodos Bull, reservando las fechas posteriores (`OOS`) para validar al final las estrategias candidatas.
  4. **Independencia estricta:** Cada período corre con un `Ledger` limpio inicializado en `InitialCapital` en `EvalStartMs` (sin arrastrar posiciones ni PnL del período anterior).

#### `Reset()` Exhaustivo, `InitialLedgerCap` y `DrawdownTracker` Neto en `clock`, `ledger` y `loop` (`C2`, `C6`, `R1`, `R2`)
1. **`internal/engine/clock/clock.go` (`C2`):**
   - Agregar `func (hc *HistoricalClock) Reset(activeTFs []domain.Timeframe, tfCandles [][]domain.Candle)`:
     - Reutiliza la capacidad de `hc.tfDurMs`, `hc.closedBarIdx` y `hc.nextCloseTs` (aloca solo si `cap < len(activeTFs)`), asigna `hc.activeTFs = activeTFs`, `hc.tfCandles = tfCandles`, y reinicia todos los `hc.closedBarIdx[i] = -1` y `hc.nextCloseTs[i]` igual que `NewHistoricalClock` (`0 allocs/op`).
2. **`internal/engine/ledger/journal.go`:**
   - Agregar `func (l *Ledger) Reset(symbol domain.Symbol, initialCapital domain.Amount)`:
     - Reinicia todos los escalares (`Symbol`, `InitialCapital`, `AvailableCash = initialCapital`, `LockedMargin = 0`, `RealizedPnL = 0`, `NetFundingCashflow = 0`, `AccruedFeesNetUSDT = 0`, `AccruedFeesGrossUSDT = 0`), trunca `l.Entries = l.Entries[:0]`, inserta `EventDeposit` #1 y ejecuta `l.AssertInvariant3()`.
3. **`internal/engine/ledger/sampler.go`:**
   - `DrawdownTracker` mantiene **exactamente 24 bytes** (`unsafe.Sizeof(DrawdownTracker{}) == 24`, preservando `TestDrawdownTracker24BytesAndSampler`). Agregar `func (d *DrawdownTracker) Reset(initialEquity domain.Amount)`.
   - `EquitySample` agrega `AccruedFeesNet domain.Amount` (24 bytes totales, 100% `noscan`) y método `func (s EquitySample) NetEquity() domain.Amount { return s.Equity.Sub(s.AccruedFeesNet) }`.
   - `EquitySampler` mantiene `Observe(ts, equity)` sin cambios y agrega `ObserveWithFees(currentMinuteEndTs domain.Timestamp, grossEquity, accruedFeesNet domain.Amount) bool` y `Reset(intervalTF domain.Timeframe)`.
4. **`internal/engine/loop/loop_sizing.go` y `loop.go` (`C2`, `C6`, `R1`, `R2`):**
   - `LoopConfig` agrega `InitialLedgerCap int` y `EvalStartMs domain.Timestamp`.
   - **Prioridad de `cfg.InitialLedgerCap` en `NewTradingLoop` (`R2`):**
     - Si `cfg.InitialLedgerCap > 0`, usar `ledgerCap = cfg.InitialLedgerCap` directamente (ej. `2048 * 64B = 128 KiB/worker`), aplicando la heurística `minutes / 4` únicamente cuando `cfg.InitialLedgerCap <= 0`.
   - **`TradingLoop.Reset(cfg LoopConfig, tfCandles [][]domain.Candle, fundingEvents []domain.FundingEvent)` (`C2`):**
     - Limpia exhaustivamente **todos** los campos del loop: `tl.Cfg = cfg`, `tl.Clock.Reset(cfg.ActiveTFs, tfCandles)`, `tl.Venue.Spec = cfg.Instrument`, `tl.Venue.PessimisticMode = cfg.PessimisticMode`, `tl.Ledger.Reset(cfg.Symbol, cfg.InitialCapital)`, `tl.DDTracker.Reset(cfg.InitialCapital)`, `tl.Sampler.Reset(cfg.SampleInterval)`, `tl.FundingEvents = fundingEvents`, `tl.fundingCursor = 0`, `tl.CurrentPos = venue.Position{}`, `tl.peakPosPrice = 0`, `tl.nextTPStageIdx = 0`, `tl.pendingEntry = false`, `tl.pendingExit = false`, `tl.orderSeq = 0`.
   - **`DrawdownTracker` alimentado con Equity Neto (`C6`):**
     - En `OnMinuteCandle` y `updateMinuteDrawdown`, el equity reportado a `tl.DDTracker` descuenta `tl.Ledger.AccruedFeesNetUSDT` (`netCash := tl.Ledger.AvailableCash.Sub(tl.Ledger.AccruedFeesNetUSDT)`), manteniéndose 100% alineado con `EquitySample.NetEquity()`.
   - **Lógica de Warmup Causal `EvalStartMs` en `OnMinuteCandle(c1m)` (`R1`):**
     - `currentMinuteEndTs := c1m.Timestamp.Add(domain.MinuteInMs)`
     - Si `tl.Cfg.EvalStartMs > 0 && c1m.Timestamp < tl.Cfg.EvalStartMs`:
       - Avanzar `tl.fundingCursor` mientras **`FundingTimeMs <= currentMinuteEndTs`** sin tocar `Ledger` (de modo que cualquier evento de funding en `FundingTimeMs == tl.Cfg.EvalStartMs`, como las `00:00:00Z`, quede consumido al cerrar la última vela de warmup `23:59Z -> 00:00:00Z` y jamás se cobre sobre una posición que recién abre en `00:00:00Z` Open).
       - Ejecutar `anyClosed := tl.Clock.Advance1m(c1m.Timestamp)`.
       - Si `currentMinuteEndTs == tl.Cfg.EvalStartMs`:
         - Registrar la muestra ancla inicial `tl.Sampler.ObserveWithFees(tl.Cfg.EvalStartMs, tl.Cfg.InitialCapital, 0)` para que la curva de equity del período arranque exactamente en `(EvalStartMs, InitialCapital)`.
         - Si `anyClosed && tl.Cfg.EntryRule != nil && tl.Cfg.EntryRule.Eval(tl.Clock.ClosedBarIndices())`, marcar `tl.pendingEntry = true` cuya orden llenará en `c1m.Open` del minuto `c1m.Timestamp == tl.Cfg.EvalStartMs`.
       - Retornar inmediatamente.

---

### 3.4 `SharedDataset` Acotado, `SharedTFData.Slice` y `FeatureCache` Concurrente: Singleflight Multi-Salida + LRU por Bytes (`internal/sweeper/cache.go`)

> **Requisito obligatorio del acuerdo D3:** Documentar en detalle la mecánica del LRU tanto aquí como en los comentarios GoDoc/internos de `internal/sweeper/cache.go`.

#### Estructuras Exactas (`C1`, `C3`, `R3`)
```go
// SharedTFData almacena de forma 100% Read-Only las velas y vectores H/L/C preextraídos de un timeframe.
type SharedTFData struct {
	Candles []domain.Candle
	High    []float64
	Low     []float64
	Close   []float64
}

// Slice retorna un sub-slice Read-Only [lo:hi] para el período [loadStartMs, endMs) exigiendo que toda barra
// haya abierto en >= loadStartMs y cerrado completamente en <= endMs (CloseTime(tfDurMs) <= endMs, R3).
func (d SharedTFData) Slice(loadStartMs, endMs domain.Timestamp, tfDurMs int64) SharedTFData

// WorkerScratch agrupa los buffers temporales privados de 1 goroutine worker para calcular
// indicadores compuestos (MACD, Bollinger, Stochastic, ADX) con 0 data races y 0 allocs temporales.
type WorkerScratch struct {
	S1 []float64
	S2 []float64
}

// FeatureKey identifica de forma canónica e inequívoca una serie calculada de indicador dentro del período actual.
type FeatureKey struct {
	Timeframe    domain.Timeframe
	Kind         indicators.IndicatorKind
	Period       int
	StochKSlow   int
	StochDPeriod int
	FastPeriod   int
	SlowPeriod   int
	SigPeriod    int
	MultRaw      int64 // rate * 1e8
	StepRaw      int64 // rate * 1e8
	MaxStepRaw   int64 // rate * 1e8
}

type cacheEntry struct {
	key      FeatureKey
	ready    chan struct{}              // Singleflight: cerrado cuando result es inmutable y publicable
	result   indicators.IndicatorResult // Inmutable una vez cerrado ready
	err      error
	sizeByte int64                      // int64(len(result.Values)) * 8
	lruElem  *list.Element              // Nodo en lruList; nil si in-flight o evictado
	evicted  bool
}

// FeatureCache implementa un caché concurrente read-mostly de series []float64
// con deduplicación in-flight (Singleflight) y evicción LRU acotada estrictamente en bytes.
type FeatureCache struct {
	mu       sync.Mutex
	maxBytes int64
	curBytes int64
	entries  map[FeatureKey]*cacheEntry
	lruList  *list.List // Front = más reciente (MRU); Back = candidato a evicción (LRU)
	hits     atomic.Int64
	misses   atomic.Int64
	evicts   atomic.Int64
}
```

#### Mecánica Paso a Paso (`SharedTFData.Slice`, Singleflight Multi-Salida, LRU y `Clear()` entre Períodos)
1. **Carga Acotada a los Folds Seleccionados y Recorte Sincronizado `[lo:hi]` (`R3`):**
   - `SharedDataset` consulta en `market.db` **únicamente** el rango `[min(win.LoadStartMs), max(win.EndMs))` correspondiente a los folds seleccionados en el sweep (jamás años fuera de los folds seleccionados).
   - Al preparar cada período `win`, `SharedTFData.Slice(win.LoadStartMs, win.EndMs, tf.DurationMs())` halla por búsqueda binaria `lo` (`Candles[i].Timestamp >= win.LoadStartMs`) y `hi` (`Candles[i].CloseTime(tfDurMs) > win.EndMs`), aplicando el mismo `[lo:hi]` a `Candles`, `High`, `Low` y `Close`. Esto garantiza sincronía 1:1 de índices entre `HistoricalClock` y `FeatureCache` y excluye cualquier barra de timeframe superior (ej. `1w`) que cierre después de `win.EndMs`.
2. **Arranque Lazy desde `0 bytes` y `Clear()` entre Períodos (`C3`):**
   - `NewFeatureCache(maxMB int)` inicia `curBytes = 0`, `entries` vacío y `lruList = list.New()`.
   - `Clear()` adquiere `c.mu.Lock()`, reinicia `c.curBytes = 0`, `c.entries = make(map[FeatureKey]*cacheEntry)` y `c.lruList.Init()`, y libera el lock. Se invoca al cambiar de `WindowMeta` (período) en `RunSweep` para que ningún fold lea series de un fold anterior y la RAM ocupada sea la de 1 solo tramo a la vez.
3. **Lookup, Singleflight y Pre-Publicación de Series Hermanas (`C1`):**
   - En `GetOrCompute` (o `ResolveSpec(spec, tfData, scratch)`):
   - **Hit (`ok == true`):** promueve `entry.lruElem` al frente (`MoveToFront`), incrementa `hits`, libera `c.mu.Unlock()`, espera `<-entry.ready` y retorna `entry.result, entry.err`. Dos hilos jamás calculan el mismo indicador a la vez.
   - **Miss (`ok == false`):**
     - Si `spec.Kind` pertenece a una **familia compuesta multi-salida** (`MACD_LINE`/`MACD_SIGNAL`/`MACD_HIST`, `BB_UPPER`/`BB_MIDDLE`/`BB_LOWER`, `STOCH_K`/`STOCH_D`, `PLUS_DI`/`MINUS_DI`/`ADX`), el worker que gana el miss registra bajo el mismo lock las `cacheEntry` in-flight de las series hermanas que aún no existan en `c.entries`.
     - Libera `c.mu.Unlock()` y ejecuta una sola vez la función compuesta (`MACDInto`, `BollingerBandsInto`, `StochasticInto` o `ADXInto`) pasando slices de destino separados para cada salida hermana (y `scratch.S1`/`scratch.S2` privados del worker si hiciera falta buffer intermedio).
     - Readquiere `c.mu.Lock()`, inserta cada salida en el LRU (desalojando desde `c.lruList.Back()` mientras `c.curBytes + entry.sizeByte > c.maxBytes`), libera el lock y cierra los canales `ready` de todas las salidas calculadas.
4. **100% Race-Free ante Evicción:**
   - Una vez cerrado `ready`, `entry.result.Values` es estrictamente inmutable (jamás se sobreescribe). Desalojar del LRU solo quita la entrada del mapa; cualquier `TradingLoop` en curso conserva su slice válido hasta terminar su corrida.

---

### 3.5 `internal/runtime/assembler.go` (Inyección de Features Resueltas)

Agregar en `internal/runtime/assembler.go`:
```go
// AssembleConfigOnly enlaza EntryAST y ExitAST contra un mapa de IndicatorResult ya resueltos
// (ej. desde FeatureCache) y retorna el loop.LoopConfig listo para invocar TradingLoop.Reset(...) sin alocar.
func AssembleConfigOnly(
	compiled *CompiledSleeve,
	resolved map[string]indicators.IndicatorResult,
	loopOverrides ...func(*loop.LoopConfig),
) (loop.LoopConfig, error)

// AssembleWithResolvedFeatures construye un *loop.TradingLoop nuevo a partir de AssembleConfigOnly.
func AssembleWithResolvedFeatures(
	compiled *CompiledSleeve,
	tfCandles [][]domain.Candle,
	resolved map[string]indicators.IndicatorResult,
	fundingEvents []domain.FundingEvent,
	loopOverrides ...func(*loop.LoopConfig),
) (*loop.TradingLoop, error)
```

---

### 3.6 Métricas Regularizadas (`Acuerdo_C6_v3`), Snapshot Realista de Cierre y 5 Perfiles (`internal/research/metrics`)

#### Constantes y Estructuras Exactas (`Acuerdo_C6_v3`, `C5`, `C6`, `M3`, `M4`, `R5`, `R6`)
```go
// Constantes de regularización con piso teórico positivo estricto (Acuerdo_C6_v3: 0 NaN, 0 Inf sin techo artificial).
const (
	CalmarDrawdownFloor           float64 = 0.01  // 1.0% piso mínimo de drawdown para Calmar
	LossPriorCapPct               float64 = 0.005 // 0.5% de InitialCapital como pérdida prior del período para ProfitFactor (y escalado / TotalTrades en Payoff)
	DailySigmaFloor               float64 = 0.002 // 0.2% de volatilidad diaria piso para Sharpe y Sortino
	DefaultLowFreqTradesPerYear   float64 = 10.0  // Umbral anualizado por defecto para perfiles de baja frecuencia (R5)
	ExitReasonEndWindow           uint8   = 254   // Snapshot de posición abierta al cierre de ventana (Close-At-Fold-End)
)

// MarketRegime se define en pkg/domain/types.go (Invariante 13) para compartirse entre sweeper (B1/B2) y metrics (B3):
//   type MarketRegime string
//   const (
//       RegimeBull    MarketRegime = "BULL"
//       RegimeBear    MarketRegime = "BEAR"
//       RegimeLateral MarketRegime = "LATERAL"
//   )

// StrategyProfileTag etiqueta descriptivamente los 5 perfiles operativos (Acuerdo_C6_v3 + R5 con TradesPerYear configurable).
type StrategyProfileTag string

const (
	ProfileLowFreqHolding  StrategyProfileTag = "LOW_FREQ_HOLDING"  // Active && TradesPerYear < LowFreqMaxTradesPerYear && ExposurePct >= 0.50
	ProfileSniperLowFreq   StrategyProfileTag = "SNIPER_LOW_FREQ"   // Active && TradesPerYear < LowFreqMaxTradesPerYear && ExposurePct < 0.50
	ProfileAsymmetricTrend StrategyProfileTag = "ASYMMETRIC_TREND" // TradesPerYear >= LowFreqMaxTradesPerYear && WinRate < 0.45 && Payoff >= 2.0
	ProfileBalanced        StrategyProfileTag = "BALANCED"          // Resto de estrategias activas (TradesPerYear >= LowFreqMaxTradesPerYear)
	ProfileInactive        StrategyProfileTag = "INACTIVE"          // TotalTrades == 0 && !OpenAtEnd
)

// TradeCycle representa una operación completa desde LockMargin hasta LockedMargin == 0 (o Snapshot al cierre del fold).
type TradeCycle struct {
	EntryTime       domain.Timestamp
	ExitTime        domain.Timestamp
	GrossPnL        domain.Amount
	NetFeesBNB      domain.Amount
	FundingCashflow domain.Amount
	NetPnL          domain.Amount // GrossPnL - NetFeesBNB + FundingCashflow
	LockedPeak      domain.Amount
	ExitReason      uint8
	PartialCloses   int
	HoldDurationMs  int64
	ClosedAtWindow  bool // true si fue cerrado por snapshot al finalizar el período (OpenAtEnd)
}

// RunMetrics agrupa todas las métricas puras y regularizadas (Acuerdo_C6_v3) calculadas sobre una corrida en un período.
type RunMetrics struct {
	// Conteo y ciclo de operaciones (incluyendo snapshot final si quedó posición abierta)
	TotalTrades      int
	ClosedTrades     int
	WinningTrades    int
	LosingTrades     int
	OpenAtEnd        bool
	TradesPerYear    float64 // TotalTrades * (365.25 * DayInMs / evalDurationMs) (R5)
	WinRate          float64
	ProfitFactor     float64 // GrossWin / max(GrossLoss, 0.005 * InitialCapital)
	ExpectancyUSDT   float64
	ExpectancyPct    float64 // ExpectancyUSDT / InitialCapitalUSDT (clave para SNIPER_LOW_FREQ)
	Payoff           float64 // AvgWin / max(AvgLoss, (0.005 * InitialCapital) / max(TotalTrades, 1))
	MaxLosingStreak  int
	AvgHoldHours     float64
	ExposurePct      float64 // clamp(sum(HoldDurationMs) / (evalEndMs - evalStartMs), 0.0, 1.0) (R6)

	// Retorno, Drawdown y Ratios Regularizados (sobre NetEquity y DrawdownTracker neto)
	InitialCapitalUSDT float64
	FinalNetEquityUSDT float64 // Si OpenAtEnd == true, descuenta también estCloseNetFee del snapshot (R6)
	TotalReturnPct     float64
	CAGR               float64 // -1.0 si FinalNetEquity <= 0
	MaxDDIntraVela     float64 // desde DrawdownTracker.MaxDrawdownPct() neto de fees
	MaxDDCurva         float64 // máxima caída pico-a-valle sobre EquitySample.NetEquity()
	EffectiveMaxDD     float64 // max(MaxDDIntraVela, MaxDDCurva)
	Sharpe             float64 // (meanDailyRet / max(stdDailyRet, 0.002)) * sqrt(365 o 252)
	Sortino            float64 // (meanDailyRet / max(downsideDev, 0.002)) * sqrt(365 o 252)
	Calmar             float64 // CAGR / max(EffectiveMaxDD, 0.01)

	// Momentos diarios para DeflatedSharpe en post-procesamiento O(M)
	DailyReturnsCount int
	DailySkewness     float64
	DailyKurtosis     float64

	// Deflactor y Comparación contra Buy & Hold
	BuyAndHoldCAGR  float64
	BuyAndHoldMaxDD float64
	ExcessCAGR      float64 // CAGR - BuyAndHoldCAGR
	TimingExcess    float64 // ln(max(FinalNet/Init, 1e-9)) - ExposurePct * ln(max(BHFinal/BHInit, 1e-9))
	DeflatedSharpe  float64 // Bailey & López de Prado (calculado en post-procesamiento O(M) con math.Erfc)

	// Etiquetado de Régimen, Perfil Descriptivo y Huella Contable Completa
	Regime     domain.MarketRegime
	ProfileTag StrategyProfileTag
	TradesHash string // SHA-256 canónico de todos los asientos contables reales (SequenceID > 1)
}
```

#### Reglas de Cálculo Precisas (`Acuerdo_C6_v3`, `C5`, `C6`, `C8`, `M3`, `M4`, `R5`, `R6`)
1. **Reconstrucción Exacta de Ciclos + Snapshot Realista al Cierre del Período (`C5` + `R6`):**
   - `ExtractTradeCycles(entries []ledger.JournalEntry, openPos venue.Position, inst venue.InstrumentSpec, lastCandle domain.Candle, evalEndMs domain.Timestamp) ([]TradeCycle, domain.Amount, bool)`:
   - Recorre `entries` en $O(N)$ manteniendo `var prevLocked domain.Amount`:
     - En `EventOrderFilled` con `e.AmountDelta < 0` (`LockMargin` inicial o ampliación DCA):
       - Si no había ciclo activo (`!inCycle`): inicia ciclo con `EntryTime = e.Timestamp`.
       - Acumula `cur.NetFeesBNB = cur.NetFeesBNB.Add(e.FeeAccrued)` y `cur.LockedPeak = max(cur.LockedPeak, e.LockedMargin)`.
     - En `EventFundingSettled`:
       - Si `inCycle`: acumula `cur.FundingCashflow = cur.FundingCashflow.Add(e.AmountDelta)`.
     - En `EventOrderFilled` o `EventLiquidation` con `e.AmountDelta >= 0` (`SettleClose`):
       - `marginReleased := prevLocked.Sub(e.LockedMargin)`
       - `effPnL := e.AmountDelta.Sub(marginReleased)`
       - Acumula `cur.GrossPnL = cur.GrossPnL.Add(effPnL)`, `cur.NetFeesBNB = cur.NetFeesBNB.Add(e.FeeAccrued)`, `cur.ExitReason = e.ReasonCode`. Si `e.LockedMargin > 0`, incrementa `cur.PartialCloses++`.
     - **Al final de CADA asiento:** actualiza **`prevLocked = e.LockedMargin`** (absorbiendo cualquier `shortfall` de funding descontado de `LockedMargin` o margen agregado por DCA sin duplicarlo jamás en `GrossPnL`).
     - Cuando `inCycle && e.LockedMargin == 0`: calcula `cur.NetPnL = cur.GrossPnL.Sub(cur.NetFeesBNB).Add(cur.FundingCashflow)`, `cur.HoldDurationMs = e.Timestamp.Sub(cur.EntryTime)`, agrega al slice y reinicia `inCycle = false`.
   - **Snapshot al Cierre del Período y Descuento de `estCloseNetFee` en `FinalNetEquityUSDT` (`Close-At-Fold-End`, `R6`):**
     - Si al terminar `entries` queda `inCycle && openPos.IsOpen && openPos.Qty > 0`:
     - Se marca `openAtEnd = true`.
     - Se calcula el PnL flotante al precio `lastCandle.Close` (topado a `-prevLocked` en aislado) y la comisión Taker estimada de cierre (`estCloseNetFee, _ := venue.CalculateFillFees(inst, lastCandle.Close, openPos.Qty, false)`).
     - Se cierra virtualmente el ciclo con `ExitTime = evalEndMs`, `GrossPnL += unrealizedPnL`, `NetFeesBNB += estCloseNetFee`, `ExitReason = ExitReasonEndWindow`, `ClosedAtWindow = true`, y se emite en la lista de `TradeCycle`.
     - **Realismo contable en `FinalNetEquityUSDT` (`R6`):** Como toda posición abierta deberá pagar comisión al cerrarse, `estCloseNetFee` se descuenta también del equity final del período (`finalNetAmt = lastSample.NetEquity().Sub(estCloseNetFee)`), de modo que **siempre** (tanto con `!OpenAtEnd` como con `OpenAtEnd == true`) se cumple la identidad exacta al satoshi:
       $$\sum \text{TradeCycle.NetPnL} == \text{FinalNetEquity} - \text{InitialCapital}$$
   - **Ecuación Explícita de `ExposurePct` (`R6`):**
     $$\text{ExposurePct} = \text{clamp}\left(\frac{\sum \text{cycle.HoldDurationMs}}{\text{evalEndMs} - \text{evalStartMs}},\; 0.0,\; 1.0\right)$$
2. **`TradesHash` Completo sobre Asientos del Ledger (`C8`):**
   - `ComputeTradesHash(entries []ledger.JournalEntry) string`: hashea con `crypto/sha256` todos los asientos contables reales con `SequenceID > 1` (`Timestamp|AmountDelta|LockedMargin|FeeAccrued|EventType|ReasonCode`). Si `len(entries) <= 1` (solo el depósito inicial), retorna el SHA-256 vacío canónico. Así, dos estrategias *Buy & Hold condicional* que compraron en fechas distintas y quedaron abiertas al cierre (`OpenAtEnd == true`) producen hashes distintos.
3. **Retornos Diarios UTC y Regularización `Acuerdo_C6_v3` (Sin Tope Artificial `999.9999` y con `Payoff` Escalado por Trade):**
   - Bucket de día calendario UTC exacto: `dayIdx := (sample.Timestamp.Raw() - 1) / DayInMs` (para que la muestra de cierre de las `23:59Z -> 00:00:00Z` pertenezca al día que acaba de terminar).
   - **`ProfitFactor` (escala acumulada del período):**
     $$\text{LossPrior}_{\text{total}} = 0.005 \times \text{InitialCapitalUSDT}, \qquad \text{ProfitFactor} = \frac{\text{GrossWinUSDT}}{\max(\text{GrossLossUSDT},\; \text{LossPrior}_{\text{total}})}$$
   - **`Payoff` (escala promedio de 1 solo trade):**
     $$\text{LossPrior}_{\text{trade}} = \frac{0.005 \times \text{InitialCapitalUSDT}}{\max(\text{TotalTrades},\; 1)}, \qquad \text{Payoff} = \frac{\text{AvgWinUSDT}}{\max(\text{AvgLossUSDT},\; \text{LossPrior}_{\text{trade}})}$$
     *(Evita pisar el `AvgLoss` real de estrategias con stops cortos y hace que `Payoff == ProfitFactor` cuando `LosingTrades == 0`).*
   - **`Calmar`, `Sharpe` y `Sortino`:**
     $$\text{Calmar} = \frac{\text{CAGR}}{\max(\text{EffectiveMaxDD},\; 0.01)}, \qquad \text{Sharpe} = \frac{\mu_d}{\max(\sigma_d,\; 0.002)}\sqrt{P}, \qquad \text{Sortino} = \frac{\mu_d}{\max(\sigma_{d,-},\; 0.002)}\sqrt{P}$$
   - **Garantía Analítica Cero `NaN` / Cero `Inf` (sin techo `999.9999`):** Como todos los denominadores tienen piso estrictamente positivo (`>= 0.01`, `>= LossPrior > 0`, `>= 0.002`), ningún ratio diverge a infinito ni requiere un recorte artificial en `999.9999`. Si un numerador es `0` o `InitialCapital <= 0`, retorna `0.0`.
4. **Clasificación de los 5 Perfiles con Umbral Anualizado Configurable (`ClassifyStrategyProfile` — `Acuerdo_C6_v3` + `R5`):**
   - Sea `lowFreqMaxTradesPerYear` el umbral configurado en el YAML del sweep (`default = 10.0`) y $\text{TradesPerYear} = \text{TotalTrades} \times \frac{365.25 \times \text{DayInMs}}{\text{evalDurationMs}}$:
   - `TotalTrades == 0 && !OpenAtEnd` $\to$ `ProfileInactive`
   - `TradesPerYear < lowFreqMaxTradesPerYear && ExposurePct >= 0.50` $\to$ `ProfileLowFreqHolding`
   - `TradesPerYear < lowFreqMaxTradesPerYear && ExposurePct < 0.50` $\to$ `ProfileSniperLowFreq`
   - `TradesPerYear >= lowFreqMaxTradesPerYear && WinRate < 0.45 && Payoff >= 2.0` $\to$ `ProfileAsymmetricTrend`
   - Caso contrario $\to$ `ProfileBalanced`.
5. **Reconstrucción de `FeeRecord` para `ConciliateBNB` (`M3`):**
   - `JournalEntry` se mantiene en **64 bytes exactos**. Cuando se audita la tesorería BNB post-sweep sobre una celda, `ExtractFeeRecords(entries []ledger.JournalEntry, feePayFactorBps int64) []treasury.FeeRecord` deriva `GrossFeeUSDT = domain.AmountFromRaw(domain.MulDiv(e.FeeAccrued.Raw(), domain.BpsScale, feePayFactorBps))`.
6. **Cálculo en 2 Pasos de `DeflatedSharpe` (`M4`):**
   - Una vez finalizadas las $M$ celdas válidas de un período, `ApplyDeflatedSharpe(metricsSlice []RunMetrics)` calcula la media y desviación estándar transversal de `Sharpe` sobre las celdas activas, estima el umbral esperado $SR^*$ de Bailey & López de Prado para $M$ ensayos y evalúa la probabilidad normal acumulada vía `0.5 * math.Erfc(-z / math.Sqrt2)` en $[0, 1]$.

---

### 3.7 Algoritmo de Mesetas sin Descarte In-Run (Opción 8B) y Agregación por Régimen (`internal/research/plateau`)

```go
type TargetMetric string

const (
	MetricCalmar       TargetMetric = "calmar"
	MetricSortino      TargetMetric = "sortino"
	MetricSharpe       TargetMetric = "sharpe"
	MetricExcessCAGR   TargetMetric = "excess_cagr"
	MetricProfitFactor TargetMetric = "profit_factor"
)

type PlateauConfig struct {
	TargetMetric            TargetMetric
	MinTrades               int     // default 0
	LowFreqMaxTradesPerYear float64 // default 10.0 (configurable en YAML del sweep, R5)
	MaxDDLimit              float64 // <= 0 desactiva el tope
	PlateauFraction         float64 // ej. 0.25: las vecinas válidas deben conservar >= fraction * center
	RejectCorners           bool    // marca PassedPlateau = false en esquinas, pero NO elimina la fila del reporte
}

// CellPlateauStats almacena las métricas espaciales de vecindad ortogonal de 1 Celda (Opción 8B).
type CellPlateauStats struct {
	CenterScore           float64
	NeighborhoodMedian    float64
	ExistingNeighbors     int     // vecinas ortogonales reales que existen en la grilla válida (no podadas por [X])
	MaxOrthoNeighbors     int     // 2 * cantidad de ejes continuos activos no inertes
	ValidNeighbors        int     // vecinas existentes que cumplen >= PlateauFraction * CenterScore y MaxDDLimit
	NeighborCoverage      float64 // ExistingNeighbors / MaxOrthoNeighbors (1.0 si no hay ejes activos)
	PenalizedPlateauScore float64 // Opción 8B: NeighborhoodMedian * (0.5 + 0.5 * NeighborCoverage)
	DistanceToMiddle      float64
	IsCorner              bool
	PassedPlateau         bool
}
```

#### Reglas Exactas (Invariante 7 + Opción 8B + Cero Descarte `C8`)
1. **Ejes Continuos vs Booleanos (`C8`):**
   - Los ejes con tipo `bool` se tratan como partición categórica (no suman direcciones continuas a `MaxOrthoNeighbors` ni mezclan `true` con `false` como vecinos suaves).
   - Para todo eje continuo (`int`, `decimal`, `rate`, `timeframe`, incluyendo `leverage` si se barre en la grilla) con $\ge 2$ valores: vecindad ortogonal = celdas que difieren en `±1` índice en **exactamente un eje**.
2. **Detección de Ejes Inertes (`DetectInertAxes`):**
   - Un eje continuo $d$ es **inerte** si para todo par de celdas vecinas $(c, n)$ existentes en la grilla separadas por `±1` paso en $d$, sus `TradesHash` coinciden.
   - Los ejes inertes se excluyen de `MaxOrthoNeighbors` (con fallback a conservar todos los ejes si todos resultaran inertes).
3. **Manejo de Celdas Podadas `[X]` y Penalización Progresiva por Cobertura (`Opción 8B`):**
   - Si una coordenada vecina `±1` cae fuera del borde o fue podada antes de correr por `constraints`/`filters` (`[X]`), **no** se cuenta como vecina fallida: simplemente no incrementa `ExistingNeighbors`.
   - En cambio, toda vecina que **sí existe y corrió el backtest** entra en `ExistingNeighbors` y su score real (incluso si fue `<= 0` o violó `MaxDDLimit`) entra en el cálculo de `NeighborhoodMedian`.
   - `NeighborCoverage = float64(ExistingNeighbors) / float64(MaxOrthoNeighbors)` (si `MaxOrthoNeighbors == 0`, `NeighborCoverage = 1.0`).
   - **Score Ajustado (Opción 8B):** `PenalizedPlateauScore = NeighborhoodMedian * (0.5 + 0.5*NeighborCoverage)` cuando `NeighborhoodMedian > 0` (si `ExistingNeighbors == 0 && MaxOrthoNeighbors > 0`, `PenalizedPlateauScore = 0` y `PassedPlateau = false`).
4. **Cero Descarte In-Run (`C8`):**
   - `EvaluatePlateau` calcula y rellena `CellPlateauStats` para **absolutamente todas las celdas de la grilla**, sin eliminar ninguna fila.
   - `PassedPlateau` se marca `true` si la celda cumple `CenterScore > 0`, `TotalTrades >= MinTrades`, `MaxDD <= MaxDDLimit`, `!RejectCorners || !IsCorner`, tiene `ExistingNeighbors > 0` (cuando `MaxOrthoNeighbors > 0`) y `ValidNeighbors >= requiredNeighbors(ExistingNeighbors)`.

---

### 3.8 Orquestación del Pool y Persistencia en `data/research.db` + Salidas (`internal/sweeper/pool.go`, `store_sqlite.go`, `cmd/sweep`)

```go
// RegimeBucketStats resume el rendimiento de una Celda en todos los períodos IS (u OOS) de un mismo régimen.
type RegimeBucketStats struct {
	PeriodsCount  int     // Cuántos períodos cayeron en este régimen (ej. 3 períodos BULL)
	ActivePeriods int     // En cuántos operó (TotalTrades > 0 || OpenAtEnd)
	PositiveCount int     // En cuántos obtuvo retorno neto > 0
	MedianScore   float64 // Mediana de TargetMetric en esos períodos
	MedianCAGR    float64 // Mediana de CAGR en esos períodos
	WorstMaxDD    float64 // Peor EffectiveMaxDD sufrido en esos períodos
	Rank          int     // Posición en el ranking (1..N) dentro de este régimen (0 si PeriodsCount == 0)
}

// CellSweepResult concentra toda la información parametrizada de 1 Celda en las tablas de data/research.db.
type CellSweepResult struct {
	Cell       GridCell
	ByWindow   []metrics.RunMetrics // Tabla sweep_cell_periods: resultado período por período (P1..Pk)
	ISGlobal   RegimeBucketStats    // Tabla sweep_cells: resumen en todos los períodos IS
	ISBull     RegimeBucketStats    // Tabla sweep_cells: resumen en períodos IS BULL
	ISBear     RegimeBucketStats    // Tabla sweep_cells: resumen en períodos IS BEAR
	ISLateral  RegimeBucketStats    // Tabla sweep_cells: resumen en períodos IS LATERAL
	OOSGlobal  RegimeBucketStats    // Tabla sweep_cells: resumen en períodos OOS (si los hay)
	ProfileTag metrics.StrategyProfileTag
	Plateau    plateau.CellPlateauStats
}
```
- **Determinismo Concurrente Sin Locks (`M2`, `R3`, `R5`, `R7`):**
  - `RunSweep` carga `SharedDataset` desde `market.db` vía `sqlite.OpenMarketReadOnly` acotado estrictamente al rango `[min(win.LoadStartMs), max(win.EndMs))` de los folds seleccionados (`R3`), y prealoca `cells := make([]CellSweepResult, len(validCells))`.
  - Para cada período `wIdx, win := range windows`:
    1. Llama `featureCache.Clear()`.
    2. Toma los sub-slices Read-Only `[win.LoadStartMs, win.EndMs)` de cada TF con `SharedTFData.Slice(win.LoadStartMs, win.EndMs, tf.DurationMs())` (`R3`).
    3. Lanza los `N` workers (`12` hilos); cada worker consume `GridCell` del canal (aplicando `cell.LeverageOverride` si `> 0`, `R7`), resuelve features en `featureCache` usando su `WorkerScratch` privado, ejecuta `tl.Reset(...)` + `tl.Run(...)`, calcula `RunMetrics` (clasificando `ProfileTag` del período con `TradesPerYear` vs `low_freq_max_trades_per_year`, `R5`) y escribe directo en `cells[cell.LinearIndex].ByWindow[wIdx]` (**0 locks, 0 contención, 100% determinista**).
    4. Ejecuta `metrics.ApplyDeflatedSharpe` sobre las $M$ celdas del período (`M4`).
  - Al finalizar todos los períodos:
    - Calcula `ISGlobal`, `ISBull`, `ISBear`, `ISLateral` y `OOSGlobal` de cada celda.
    - Clasifica el `ProfileTag` global de cada celda (para la tabla `sweep_cells` de `data/research.db`) usando la frecuencia anualizada de trades acumulada en todos los períodos `IS` ($\text{TradesPerYear}_{\text{IS}} = \sum \text{TotalTrades}_{\text{IS}} \times \frac{365.25 \times \text{DayInMs}}{\sum \text{EvalDurationMs}_{\text{IS}}}$) contra `low_freq_max_trades_per_year` y los promedios `IS` de `ExposurePct`, `WinRate` y `Payoff` (`R5`).
    - Ejecuta `plateau.EvaluatePlateau` alimentando cada celda con `CenterScore = cell.ISGlobal.MedianScore`, `EffectiveMaxDD = cell.ISGlobal.WorstMaxDD` y `TotalTrades = sum(IS TotalTrades)` (`C7`, `R5`).
- **Persistencia en Base de Datos Dedicada (`data/research.db`) en `cmd/sweep run` (`R4`):**
  1. **Base de Datos SQLite Dedicada `data/research.db` (`internal/sweeper/store_sqlite.go`, `Paths.ResearchDBPath()`):**
     - Separada físicamente de `data/market.db` (que jamás se modifica), abierta mediante `sqlite.OpenSQLiteReadWrite(dbPath)` desde `internal/storage/sqlite/conn.go` (`R4`) e ignorada en `.gitignore` (`data/*.db`, Invariante 10).
     - Se escribe en una única transacción por lotes (`BEGIN IMMEDIATE ... COMMIT` con prepared statements, `< 80 ms` para `10.000` celdas) al finalizar `RunSweep`, poblando 4 tablas relacionales diseñadas para scripts de filtrado SQL, Regresión Lineal/Logística y K-Nearest Neighbors (KNN):
       - **`sweep_runs`**: metadatos de la corrida (`sweep_id`, `run_ts_ms`, `label`, `profile_ref`, `sleeve_id`, `venue`, `symbol`, `template_ref`, `template_sha256`, `window_mode`, `start_ms`, `end_ms`, `warmup_days`, `target_metric`, `low_freq_max_trades_per_year`, `valid_combinations`, `inert_axes_json`).
       - **`sweep_periods`**: catálogo de períodos evaluados (`sweep_id`, `window_id` como `"P1_IS"`, `fold_index`, `kind`, `load_start_ms`, `eval_start_ms`, `end_ms`, `regime` en `BULL|BEAR|LATERAL`, `bh_cagr`, `bh_max_dd`, `PRIMARY KEY (sweep_id, window_id)`).
       - **`sweep_cells`** *(Tabla 1 — 100% de las celdas sin descartes)*: `(sweep_id, cell_id)` con `params_json` (consultable vía `json_extract(params_json, '$.ema_fast')`), `profile_tag`, métricas de meseta 8B (`center_score`, `neighborhood_median`, `existing_neighbors`, `max_ortho_neighbors`, `valid_neighbors`, `neighbor_coverage`, `penalized_plateau_score`, `distance_to_middle`, `is_corner`, `passed_plateau`) y columnas por clima (`is_global_*`, `is_bull_*`, `is_bear_*`, `is_lat_*`, `oos_global_*`) con índices en `(sweep_id, is_bull_rank)`, `(sweep_id, is_bear_rank)` y `(sweep_id, penalized_plateau_score DESC)`.
       - **`sweep_cell_periods`** *(Tabla 2 — detalle Celda × Período)*: `(sweep_id, cell_id, window_id)` con `regime`, `profile_tag` y todas las métricas crudas y regularizadas de `RunMetrics` en ese período puntual (`total_trades`, `closed_trades`, `open_at_end`, `trades_per_year`, `win_rate`, `profit_factor`, `expectancy_usdt`, `expectancy_pct`, `payoff`, `cagr`, `effective_max_dd`, `sharpe`, `sortino`, `calmar`, `excess_cagr`, `timing_excess`, `deflated_sharpe`, `trades_hash`).

---

## 4. Plan de Ejecución por Bloques Cohesivos (`B1..B5`)

| Bloque | Nombre y Alcance | Archivos a Modificar / Crear | Comando de Validación (PowerShell 5.1) |
| :--- | :--- | :--- | :--- |
| **B1** | **Reglas de Dependencias (`M1`, `R4`), `domain.MarketRegime`, Config de Research, Holdout, Grilla Ordenada + `leverage` (`M2`, `R7`), Validación D5 (`C4`) y Dry-Run** | `.ai/rules/human/dependencias.md`, `.ai/rules/compiled/dependencias.json`, `pkg/domain/types.go`, `internal/config/{paths.go,paths_test.go,schema.go,research.go,research_test.go}`, `config/research/{holdout.yaml,sweeps/swp_00000001.yaml}`, `internal/sweeper/{grid.go,dryrun.go,split.go (struct WindowMeta),grid_test.go}` | `gofmt -w pkg internal cmd ; go vet ./pkg/... ./internal/... ; go test -count=1 ./pkg/domain/... ./internal/config/... ./internal/sweeper/... ; z_legacy_python\.venv\Scripts\python.exe .agents\skills\skill-go-docstrings\scripts\check_docstrings.py --changed` |
| **B2** | **Períodos WFO (`C3`, `C7`), Borde `EvalStartMs` (`R1`), `InitialLedgerCap` (`R2`), `Reset()` Exhaustivo (`C2`), `DDTracker` Neto (`C6`), `SharedTFData.Slice` (`R3`) y `FeatureCache` Multi-Salida + LRU (`C1`)** | `internal/engine/clock/{clock.go,clock_test.go}`, `internal/engine/ledger/{journal.go,journal_test.go,sampler.go,sampler_test.go}`, `internal/engine/loop/{loop_sizing.go,loop.go,loop_test.go}`, `internal/runtime/{assembler.go,assembler_test.go}`, `internal/sweeper/{split.go,cache.go,split_cache_test.go}` | `gofmt -w pkg internal cmd ; go vet ./pkg/... ./internal/... ; go test -race -count=1 ./internal/engine/clock/... ./internal/engine/ledger/... ./internal/engine/loop/... ./internal/runtime/... ./internal/sweeper/... ; z_legacy_python\.venv\Scripts\python.exe .agents\skills\skill-go-docstrings\scripts\check_docstrings.py --changed` |
| **B3** | **Métricas Regularizadas (`Acuerdo_C6_v3` sin tope `999.9999` + `Payoff` por trade), Snapshot Cierre con `estCloseNetFee` en `FinalNetEquityUSDT` (`C5`, `R6`), 5 Perfiles por `TradesPerYear` (`R5`) y Mesetas 8B Sin Descarte (`C8`)** | `internal/research/metrics/{trades.go,metrics.go,regime.go,metrics_test.go}`, `internal/research/plateau/{plateau.go,plateau_test.go}` | `gofmt -w pkg internal cmd ; go vet ./pkg/... ./internal/... ; go test -count=1 ./internal/research/... ; z_legacy_python\.venv\Scripts\python.exe .agents\skills\skill-go-docstrings\scripts\check_docstrings.py --changed` |
| **B4** | **Worker Pool Concurrente (12 hilos), Carga Acotada a Folds (`R3`), Recolección Determinista por Período/Régimen y Benchmarks** | `internal/sweeper/{pool.go,pool_test.go,benchmark_test.go}` | `gofmt -w pkg internal cmd ; go vet ./pkg/... ./internal/... ; go test -race -count=1 ./internal/sweeper/... ; go test -run=NONE -bench=Benchmark -benchmem ./internal/runtime ./internal/engine/loop ./internal/sweeper ; z_legacy_python\.venv\Scripts\python.exe .agents\skills\skill-go-docstrings\scripts\check_docstrings.py --changed` |
| **B5** | **Conexión SQLite Unificada (`R4`), Persistencia `data/research.db`, CLI `cmd/sweep` y Cierre (`M5`)** | `internal/storage/sqlite/{conn.go,sqlite_test.go}`, `internal/sweeper/{store_sqlite.go,store_sqlite_test.go}`, `cmd/sweep/{main.go,main_test.go}`, `.MEMORY/active_tasks.md` | `gofmt -w pkg internal cmd ; go vet ./pkg/... ./internal/... ./cmd/... ; go test -race -count=1 ./internal/storage/sqlite/... ./internal/sweeper/... ./cmd/... ; go test -count=1 ./pkg/... ./internal/... ./cmd/... ; z_legacy_python\.venv\Scripts\python.exe .agents\skills\skill-go-docstrings\scripts\check_docstrings.py --all cmd` |

---

## 5. Matriz Mínima de Casos Borde Obligatorios (Anti-Atajos)

1. **Bloque B1 (Config, Grilla, `leverage`, D5 y Dry-Run):**
   - `holdout.yaml` sin sufijo `Z` o con clave extra $\to$ error en carga.
   - `window.end > holdout.cutoff` $\to$ error explícito **sin abrir `market.db`**.
   - Validación D5 (`C4`): ventana del sweep fuera de `valid_from` en `instruments.yaml` o cruzando cambio de `tick_size`/`min_notional` $\to$ error en `PlanSweep`.
   - Validación de existencia en `params:` (`R7`): clave inexistente en `tpl.Params` (que no sea `"leverage"`) $\to$ error en load-time; `"leverage"` con `> 1` en `spot` o violando tope SL Acuerdo D6 (`> 30%` con `leverage > 1`) $\to$ error en `PlanSweep`.
   - Decimal/rate en sweep YAML sin comillas (`tp_pct: 0.05` en `!!float` o `step: 0.05` sin comillas) $\to$ error contrato D2.
   - Lista explícita desordenada (`ema_slow: [100, 21, 50]`) $\to$ expandida y ordenada canónicamente a `[21, 50, 100]` (`M2`).
   - Expansión de `tp_pct: {min: "0.05", max: "0.20", step: "0.05"}` $\to$ exactamente `["0.05", "0.10", "0.15", "0.20"]` sin drift binario.
   - Filtros `ratio_gte` y `diff_gte` evaluados en punto fijo $10^{-8}$ (`128 bits`) sin `float64`; `on_constraint_violation: error` vs `skip`.
2. **Bloque B2 (Períodos, Warmup Causal `R1`, `InitialLedgerCap` `R2`, `SharedTFData.Slice` `R3`, Reset Exhaustivo y LRU):**
   - `IS_PERIODS`, `FIXED_SPLIT`, `ROLLING` y `ANCHORED` con `LoadStartMs` alineado vía `FloorToCoarsestBucket` (`C3`) y `SharedTFData.Slice` excluyendo barras cuyo `CloseTime(tfDurMs) > win.EndMs` (`R3`).
   - Borde `EvalStartMs` (`R1`): un evento de funding con `FundingTimeMs == EvalStartMs` (`00:00:00Z`) es consumido durante la última vela de warmup (`23:59Z`) y **no** se cobra sobre una posición que abre en `00:00:00Z` Open; `Sampler.Samples[0]` queda anclado exactamente en `(EvalStartMs, InitialCapital)`.
   - `NewTradingLoop` con `InitialLedgerCap: 2048` (`R2`) prealoca `cap(tl.Ledger.Entries) == 2048` (`128 KiB`) sin ser pisado por `minutes / 4`.
   - `TradingLoop.Reset` + `HistoricalClock.Reset` (`C2`) tras una corrida que dejó posición abierta (`OpenAtEnd == true`) produce en la corrida siguiente resultados bit a bit idénticos a un `NewTradingLoop` recién creado y conserva **`0 allocs/op`**.
   - `FeatureCache` bajo `go test -race` (`C1`): 12 goroutines pidiendo indicadores simples y compuestos (`MACD_LINE` + `MACD_SIGNAL`) con `WorkerScratch` privado ejecutan `MACDInto` 1 sola vez por parámetro, respetan `curBytes <= maxBytes` y `Clear()` vacía la caché al cambiar de período.
3. **Bloque B3 (Métricas `Acuerdo_C6_v3`, Snapshot Cierre Realista `R6`, Perfiles `R5` y Mesetas 8B):**
   - `ExtractTradeCycles` + Snapshot realista (`C5` + `R6`): trade con 3 parciales `StagedTP` + recompra DCA + funding negativo tanto con `AvailableCash > 0` como con `AvailableCash == 0` cumple exactitud al satoshi; posición abierta al final del período genera el ciclo de snapshot `ClosedAtWindow == true` con `OpenAtEnd == true`, descuenta `estCloseNetFee` también en `FinalNetEquityUSDT` y cumple siempre $\sum \text{TradeCycle.NetPnL} == \text{FinalNetEquityUSDT} - \text{InitialCapitalUSDT}$.
   - Regularización `Acuerdo_C6_v3` (`C6`): sin techo artificial `999.9999`, celda con `0` pérdidas (`GrossLoss == 0`, `EffectiveMaxDD == 0`, `DownsideDev == 0`) produce ratios finitos que serializan sin error en `json.Marshal`, `+$500` con `0` pérdidas rankea más alto que `+$10` con `0` pérdidas, `Payoff == ProfitFactor` cuando `LosingTrades == 0`, y en estrategias de 40 trades con `AvgLoss = $3` (`< $5`) el piso por trade (`$5 / 40 = $0.125`) no deforma el `Payoff` real.
   - `ClassifyStrategyProfile` (`R5`): clasifica sin huecos los 5 perfiles (`INACTIVE`, `LOW_FREQ_HOLDING`, `SNIPER_LOW_FREQ`, `ASYMMETRIC_TREND`, `BALANCED`) usando `TradesPerYear` contra `low_freq_max_trades_per_year` configurable.
   - `EvaluatePlateau` (`C8` / Opción 8B): retorna el 100% de las celdas sin descartes; vecinas podadas por `constraints` (`[X]`) reducen `NeighborCoverage` sin contar como vecinas fallidas; `TradesHash` distingue dos celdas `OpenAtEnd == true` que entraron en fechas distintas.
4. **Bloque B4 (Worker Pool Concurrente y Benchmarks):**
   - `RunSweep` carga de `market.db` únicamente el rango `[minLoadStartMs, maxEndMs)` de los folds seleccionados (`R3`), y con 1 worker vs 12 workers produce exactamente las mismas métricas por celda, mismos rankings `Bull/Bear/Lateral` y mismos `TradesHash` (`M2`).
   - `BenchmarkSweeper_1000Runs` validando throughput alto y baja huella de memoria en 12 hilos.
5. **Bloque B5 (Persistencia SQLite `data/research.db` vía `sqlite.OpenSQLiteReadWrite` y CLI `cmd/sweep`):**
   - `SaveSweepToSQLite` abre `research.db` mediante `sqlite.OpenSQLiteReadWrite` (`R4`) e inserta de forma transaccional e idempotente (`BEGIN IMMEDIATE / COMMIT`) el 100% de las celdas y períodos en `sweep_runs`, `sweep_periods`, `sweep_cells` y `sweep_cell_periods` dentro de `t.TempDir()/research.db` sin tocar jamás `market.db`, permitiendo queries SQL con filtro por régimen (`is_bull_cagr`, `is_bear_max_dd`) y `json_extract(params_json, ...)`.
   - `cmd/sweep plan` (imprime el `DryRunReport` por consola sin tocar `market.db`) y `cmd/sweep run` (ejecuta el sweep completo y persiste las 4 tablas en `research.db`).

---

## 6. Template U1 — Handoff Prompt para Chat 2

> **Nota:** Usar este bloque en **Chat 2** únicamente cuando finalicemos todas las consultas de diseño.

```text
/atomic continue docs/fases/FASE_3_RESEARCH_DISENO.md
Seguí el plan de bloques B1..B5 definido en el documento.
1. Leé .MEMORY/architecture.md, docs/INVARIANTES.md, docs/arquitectura/SEGURIDAD_Y_AUDITORIA.md y docs/fases/FASE_3_RESEARCH_DISENO.md, y respetá todas las invariantes duras de sr-aurum (sin look-ahead, punto fijo 1e-8 en dinero/filtros, DAG sin ciclos, Zero-Alloc, Zero-Copy, Singleflight + LRU documentado en detalle, regularización Acuerdo_C6_v3 sin tope 999.9999 y con Payoff escalado por trade, refuerzos R1..R7, persistencia en data/research.db vía sqlite.OpenSQLiteReadWrite sin tocar market.db, docstrings V3).
2. Regla PowerShell 5.1: nunca uses `&&`; encadená con `;`.
3. Ejecutá cada bloque en secuencia (B1 -> B2 -> B3 -> B4 -> B5), validá por consola con su comando específico (go vet / go test -race / -benchmem / check_docstrings.py), y hacé 1 commit explícito por bloque (`feat(sweeper): Bi <descripción>`).
4. Al finalizar B5, corré la suite Go completa, verificá que no existan archivos .db/.env en git, actualizá .MEMORY/active_tasks.md a COMPLETADO y emití el Reporte Final (Template U2).
```
