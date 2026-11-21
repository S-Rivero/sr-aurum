# Conclusiones y Ajustes Finales — Fase 3 (`FASE_3_RESEARCH_DISENO.md`)

> Bitácora de definiciones cerradas para incorporar al plan maestro [`docs/fases/FASE_3_RESEARCH_DISENO.md`](fases/FASE_3_RESEARCH_DISENO.md) previo a la ejecución en Chat 2.

---

## 1. Limpieza y Precisión Matemática en `Acuerdo_C6_v3` (Normalización de Ratios)

### 1.1 Nomenclatura Única (`Acuerdo_C6_v3`)
- Eliminar toda mención residual a `"Variante 6B"` o `"6B"` en `FASE_3_RESEARCH_DISENO.md`.
- El acuerdo vigente y definitivo se denomina en todo el documento **`Acuerdo_C6_v3`**.

### 1.2 Eliminación del Techo Artificial `MaxMetricRatio = 999.9999`
- **Decisión:** Quitar la constante y el recorte `MaxMetricRatio = 999.9999`.
- **Justificación:** En `Acuerdo_C6_v3`, todos los cocientes tienen un denominador con piso positivo estricto (`DD_floor = 0.01`, `LossPrior > 0`, `sigma_floor = 0.002`). Por construcción matemática, **ningún ratio puede dividirse por cero ni producir `+Inf` o `NaN`**, por lo que `json.Marshal` y SQLite son 100% seguros sin necesidad de truncar ni empatar artificialmente estrategias en `999.9999`. (Solo se mantiene el guard de retornar `0.0` cuando el numerador es `<= 0` o no hubo actividad).

### 1.3 Consistencia Dimensional entre `ProfitFactor` (Acumulado) y `Payoff` (Promedio por Trade)
- **Problema corregido:** `GrossLoss` es la pérdida acumulada de **todo el período**, mientras que `AvgLoss = GrossLoss / LosingTrades` es la pérdida promedio de **1 solo trade**. Usar el mismo piso en dólares del período (`0.005 * InitialCapital`, ej. `$5` sobre `$1.000`) dentro de `max(AvgLoss, $5)` pisaba la pérdida promedio real de estrategias con stops cortos (ej. `AvgLoss = $3` en 40 trades) y les reducía artificialmente el `Payoff` (afectando la clasificación `ASYMMETRIC_TREND` que exige `Payoff >= 2.0`).
- **Fórmulas definitivas en `Acuerdo_C6_v3`:**
  1. **`ProfitFactor` (escala del período completo):**
     $$\text{LossPrior}_{\text{total}} = 0.005 \times \text{InitialCapital}$$
     $$\text{ProfitFactor} = \frac{\text{GrossWin}}{\max(\text{GrossLoss},\; \text{LossPrior}_{\text{total}})}$$
  2. **`Payoff` (escala de 1 trade individual):**
     $$\text{LossPrior}_{\text{trade}} = \frac{0.005 \times \text{InitialCapital}}{\max(\text{TotalTrades},\; 1)}$$
     $$\text{Payoff} = \frac{\text{AvgWin}}{\max(\text{AvgLoss},\; \text{LossPrior}_{\text{trade}})}$$
- **Propiedades garantizadas:**
  - En estrategias con pérdidas normales (ej. 40 trades con `AvgWin = $8` y `AvgLoss = $3`, donde `LossPrior_trade = $5 / 40 = $0.125`), respeta el valor real `Payoff = $8 / max($3, $0.125) = 2.67` sin deformarlo.
  - Cuando una celda tiene `0` trades perdedores (`LosingTrades == 0`, `AvgLoss = $0` y `WinningTrades == TotalTrades`), dividir el piso por `TotalTrades` hace que `Payoff` y `ProfitFactor` coincidan exactamente en la misma escala:
    $$\text{Payoff} = \frac{\text{GrossWin} / N}{\text{LossPrior}_{\text{total}} / N} = \frac{\text{GrossWin}}{\text{LossPrior}_{\text{total}}} = \text{ProfitFactor}$$

---

## 2. Refuerzos Confirmados (`R1..R7`)

### `R1` — `[REC]` Borde de Warmup Causal (`EvalStartMs`) en `TradingLoop.OnMinuteCandle`
- **Decisión:** Aprobada (`[REC]`).
- **Detalle a incorporar al plan (§3.3 punto 4, Bloque B2):**
  1. Durante el warmup (`tl.Cfg.EvalStartMs > 0 && c1m.Timestamp < tl.Cfg.EvalStartMs`), avanzar `tl.fundingCursor` para todo evento con **`FundingTimeMs <= currentMinuteEndTs`** (eliminando la condición `< tl.Cfg.EvalStartMs`). Así, el funding de las `00:00:00Z` correspondiente a las 8 horas previas del warmup se consume al cierre de la última vela del warmup (`23:59Z -> 00:00:00Z`) y jamás se cobra sobre una posición que recién abre en `00:00:00Z` Open.
  2. Cuando `currentMinuteEndTs == tl.Cfg.EvalStartMs`, registrar la muestra ancla inicial `tl.Sampler.ObserveWithFees(tl.Cfg.EvalStartMs, tl.Cfg.InitialCapital, 0)` antes de abrir el primer minuto de evaluación, garantizando que la curva de equity arranque exactamente en `(EvalStartMs, InitialCapital)`.

### `R2` — `[REC]` Priorizar `LoopConfig.InitialLedgerCap` en `NewTradingLoop` (`128 KiB` vs `33 MiB` por Worker)
- **Decisión:** Aprobada (`[REC]`).
- **Detalle a incorporar al plan (§3.3 punto 4, Bloque B2):**
  - En `internal/engine/loop/loop.go` (`NewTradingLoop`), verificar primero `if cfg.InitialLedgerCap > 0 { ledgerCap = cfg.InitialLedgerCap }` y usar la heurística `minutes / 4` únicamente como fallback cuando `cfg.InitialLedgerCap <= 0`.
  - Con `initial_ledger_cap: 2048` en el YAML del sweep, cada uno de los 12 workers prealoca `2048 * 64B = 128 KiB` (`1,5 MiB` en total en vez de `403 MiB`), creciendo dinámicamente con `append` solo si alguna estrategia puntual supera los 2048 asientos y reutilizando la capacidad en `Ledger.Reset()`.

### `R3` — `[REC]` Carga Acotada a los Folds Seleccionados y Sub-Slicing Sincronizado `[lo:hi]` con `CloseTime <= win.EndMs`
- **Decisión:** Aprobada (`[REC]`).
- **Detalle a incorporar al plan (§3.4 / §3.8, Bloques B2 y B4):**
  1. **Carga estrictamente acotada a los folds seleccionados:** `SharedDataset` **no** carga toda la base de datos ni años fuera del experimento; consulta en `market.db` únicamente el rango `[min(win.LoadStartMs), max(win.EndMs))` cubierto por los folds/períodos seleccionados en el sweep (o los rangos disjuntos si hubiera folds separados).
  2. **Recorte `SharedTFData.Slice(loadStartMs, endMs, tfDurMs)`:** Para cada período `win`, obtiene los índices `[lo:hi]` por búsqueda binaria (`sort.Search`) exigiendo `Candles[i].Timestamp >= win.LoadStartMs` para `lo` y **`Candles[i].CloseTime(tfDurMs) <= win.EndMs`** para `hi`, aplicando el mismo `[lo:hi]` a `Candles`, `High`, `Low` y `Close`. Garantiza sincronía 1:1 de índices entre `HistoricalClock` y `FeatureCache`, y evita que un timeframe como `1w` (o un corte que no caiga en múltiplo del TF) incluya una última barra incompleta con precios posteriores a `win.EndMs`.

### `R4` — `[REC]` Unificar apertura de SQLite en `internal/storage/sqlite/conn.go` y actualizar `dependencias.md`
- **Decisión:** Aprobada (`[REC]`).
- **Detalle a incorporar al plan (§2, §3.8, Bloques B1 y B5):**
  1. En `internal/storage/sqlite/conn.go`, exponer `func OpenSQLiteReadWrite(dbPath string) (*sql.DB, error)` que crea el directorio si no existe, abre `sql.Open("sqlite", dbPath)` y aplica los pragmas (`WAL`, `synchronous = NORMAL`, `busy_timeout = 5000`) sin ejecutar `SchemaDDL` de `market.db` (`OpenMarketReadWrite` reutiliza esa función y luego llama a `InitSchema`).
  2. `internal/sweeper/store_sqlite.go` importa `internal/storage/sqlite` y usa `sqlite.OpenSQLiteReadWrite(researchDBPath)`, manteniendo el registro del driver `_ "modernc.org/sqlite"` en un único lugar de todo el repositorio (`conn.go`).
  3. En el Bloque B1, actualizar la línea 30 de `.ai/rules/human/dependencias.md` para que refleje `_ "modernc.org/sqlite"` (Pure Go, 0 CGO, solo en `conn.go`).

### `R5` — `[REC+]` Umbral Anualizado Configurable (`low_freq_max_trades_per_year`) en `data/research.db` e Inputs de `EvaluatePlateau`
- **Decisión:** Aprobada con variable configurable en el YAML del sweep.
- **Detalle a incorporar al plan (§3.1, §3.6 y §3.8, Bloques B1, B3 y B4):**
  1. Agregar en la sección `plateau:` del YAML del sweep el campo configurable:
     ```yaml
     low_freq_max_trades_per_year: 10  # default 10 (configurable para baja o alta frecuencia, ej. 5, 10, 100)
     ```
  2. Tanto para clasificar cada período en la tabla `sweep_cell_periods` como para clasificar el perfil global de la celda en la tabla `sweep_cells` de **`data/research.db`**, calcular la frecuencia anualizada de trades sobre el tiempo evaluado:
     $$\text{TradesPerYear} = \text{TotalTrades} \times \frac{365.25 \times \text{DayInMs}}{\text{EvalDurationMs}}$$
     - Si `TotalTrades == 0 && !OpenAtEnd` $\to$ `INACTIVE`.
     - Si `TradesPerYear < low_freq_max_trades_per_year && ExposurePct >= 0.50` $\to$ `LOW_FREQ_HOLDING`.
     - Si `TradesPerYear < low_freq_max_trades_per_year && ExposurePct < 0.50` $\to$ `SNIPER_LOW_FREQ`.
     - Si `TradesPerYear >= low_freq_max_trades_per_year && WinRate < 0.45 && Payoff >= 2.0` $\to$ `ASYMMETRIC_TREND`.
     - Caso contrario $\to$ `BALANCED`.
  3. En `EvaluatePlateau` sobre múltiples períodos `IS`, alimentar cada celda con `CenterScore = ISGlobal.MedianScore`, `EffectiveMaxDD = ISGlobal.WorstMaxDD` y `TotalTrades = sum(IS TotalTrades)`.

### `R6` — `[ALT]` Descontar también la comisión estimada de cierre (`estCloseNetFee`) en `FinalNetEquityUSDT` cuando `OpenAtEnd == true` y explicitar `ExposurePct`
- **Decisión:** Aprobada descontando el fee de salida en `FinalNetEquityUSDT` (realismo contable completo).
- **Detalle a incorporar al plan (§3.6, Bloque B3):**
  1. Cuando al finalizar el período queda una posición abierta (`OpenAtEnd == true`), la comisión Taker estimada de cierre (`estCloseNetFee`) que ya se descuenta en el snapshot de `TradeCycle` **también se descuenta de `FinalNetEquityUSDT`** (y por ende de `TotalReturnPct`, `CAGR` y `TimingExcess`).
  2. De esta forma, como esa posición abierta tarde o temprano debe pagar comisión para cerrarse, el resultado final es 100% realista y se cumple **siempre** la identidad contable exacta al centavo/satoshi tanto con posición cerrada como abierta al final:
     $$\sum \text{TradeCycle.NetPnL} == \text{FinalNetEquityUSDT} - \text{InitialCapitalUSDT}$$
  3. Explicitar la ecuación de `ExposurePct`:
     $$\text{ExposurePct} = \text{clamp}\left(\frac{\sum \text{cycle.HoldDurationMs}}{\text{evalEndMs} - \text{evalStartMs}},\; 0.0,\; 1.0\right)$$

### `R7` — `[ALT]` Validar que `params:` exista en `StrategyTemplate.Params` y Soportar además `leverage` en la Grilla del Sweep
- **Decisión:** Aprobada validando existencia contra la plantilla + soporte de `leverage` en `params:`.
- **Detalle a incorporar al plan (§3.1, §3.2, Bloques B1 y B4):**
  1. En `LoadSweepConfig` / `PlanSweep`, validar en load-time que toda clave declarada en `sweep.Params` sea:
     - O bien un parámetro declarado en `StrategyTemplate.Params` (`tpl.Params[name]`),
     - O bien el parámetro reservado de sleeve **`leverage`** (tipo `int`, fijo, lista `[1, 2, 3, 5]` o rango `{min, max, step}`). Cualquier otra clave inexistente o mal tipeada falla de inmediato en el Dry-Run antes de abrir `market.db`.
  2. Cuando la grilla incluye `leverage`:
     - Valida en load-time que si `venue == "spot"`, `leverage` sea exclusivamente `1`; y si `venue == "usdm_perp"`, cada valor de `leverage` esté dentro de `[1, inst.MaxLeverage]` y cumpla el tope de Stop Loss del Acuerdo D6 (`sl_pct <= 30%` cuando `leverage > 1`).
     - En `ExpandedAxis`, `leverage` se clasifica con `AffectsTech = false` (posición interna de la grilla: reutiliza el 100% de los indicadores de `FeatureCache` sin recalcular ninguna EMA/RSI/MACD al cambiar de apalancamiento).
