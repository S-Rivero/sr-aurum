# Review Técnico de Candidatos Fase 2 (`Strict` vs `Free` + Rescates)

> **Propósito:** Guía de auditoría previa al diff visual en `comparador_tripartito.html`. Evalúa las 26 micro-tareas de la Fase 2 (`T1`–`T22`), compara `candidate_strict.go` vs `candidate_free.go`, señala **bugs ocultos en tareas que pasaron los tests**, y resume el rescate de los 4 Circuit Breakers (`T14`, `T15`, `T20`, `T22`).

---

## 1. Alertas Críticas Antes de Cerrar Fase 2 (5 Hallazgos en Tareas `PASSED`)

Aunque 22 de 26 tareas pasaron sus tests unitarios locales, la auditoría manual detectó **5 defectos reales** que los tests actuales no cubrieron:

| Prioridad | Tarea / Archivo | Qué está pasando hoy (en lo commiteado) | Comparativa `Strict` vs `Free` | Cómo mejorarlo |
| :--- | :--- | :--- | :--- | :--- |
| **CRÍTICA** | **`T9`** `pkg/indicators/feature_store.go` | En `ComputeBatch` y `Append`, **Strict** pasa `make([]float64, len)` de **todos ceros** como `high` y `low` a `StochasticInto`, `WilliamsRInto`, `ATRInto`, `ADXInto` y `ParabolicSARInto` (e igual usa `spec.Period` para `kSlow`/`dPeriod`). Además `Append()` realoca slices en el heap en cada vela. | **Free es claramente mejor en corrección** (sí extrae `High`, `Low`, `Close` reales en `ComputeBatch`), aunque ambos realocan buffers temporales por spec. | Tomar la extracción `H/L/C` de **Free** y guardar 1 buffer reutilizable `high`/`low`/`close` por `Timeframe` dentro de `FeatureStore` (`0 allocs` en `Append`). |
| **CRÍTICA** | **`T7`** `pkg/indicators/adx.go` | El bucle de semilla de `ADX` (`i == adxOffset`) hace `for j := period; j <= i; j++ { sumDX += dx }`, sumando `period` veces el escalar `dx` del instante `i` en lugar de promediar `DX[period..2*period-1]`. Además **Strict** doble-cuenta la vela `i == period`. | **Ambos tienen el bug de `sumDX += dx`**. **Free** al menos evita el doble conteo en `i == period`, pero cambia la escala de `smoothTR` a promedio. | Mantener un ring buffer/slice de los últimos `period` valores de `DX` (o usar `adx[i]` temporalmente para guardar `DX[period..adxOffset-1]` antes de promediarlos = `0 allocs`). |
| **ALTA** | **`T5a`** `pkg/indicators/stoch.go` | **Strict** (commiteado) sobreescribe `outK[i]` in-place mientras el bucle de `kSlow` sigue leyendo `outK[j]` previos; con `kSlow > 1` corrompe `%K`. | **Free es matemáticamente correcto**, pero hace `fastK := make([]float64, len)` en el heap (viola Invariante 2 Zero-Alloc). | Usar un ring buffer circular en stack/local de tamaño fijo o calcular `fastK` con ventana deslizante sin slice extra en heap. |
| **ALTA** | **`T17`** `internal/engine/treasury/bnb.go` | Línea 34 de **Strict** (commiteado) tiene `if len(bnbCandles) == 0 { return res }`, anulando el fallback a `FallbackGrossUSDT` cuando no hay velas BNB (ej. pre-listado 2017). | **Free es mejor**: omite ese `return` prematuro y deja que el bucle acumule `FallbackGrossUSDT` vía línea 41. | Eliminar el `if len(bnbCandles) == 0 { return res }` temprano (adoptar la versión de **Free**). |
| **MEDIA** | **`T4b`** `macd.go` / **`T6a`** `atr.go` | `MACDInto` invoca `EMA(src, ...)` (2 slices en heap con `dst=nil`) y `ATRInto` hace `tr := make([]float64, len(close))` (1 slice en heap). | Ambos candidatos hacen estas alocaciones internas. | Reemplazar por variables escalares de estado en un único bucle $O(N)$ (`0 B/op`, `0 allocs/op`). |

---

## 2. Veredicto por Tarea para tu Diff (`Strict` vs `Free`)

### Macro-Bloque 1: `pkg/indicators` (`T1` – `T9`)

| Tarea | Archivo | `diff_lines` | Opción Recomendada | Opinión y Mejora Sugerida |
| :--- | :--- | :---: | :--- | :--- |
| **`T1`** | `pkg/indicators/types.go` | 14 | **Indistinto** (preferir **Strict**) | Strict es más compacto en `IsValidAt` (`return` booleano en 1 línea vs `if/return false`). |
| **`T2a`** | `pkg/indicators/sma.go` | 24 | **Preferir Free** | Free separa el warmup `0..period` del bucle deslizante `period..len`, evitando 2 `if` por iteración en el hot-path. |
| **`T2b`** | `pkg/indicators/wma.go` | 17 | **Preferir Free** (ambos mejorables) | Free es más limpio, pero ambos calculan `WMA` en $O(N \cdot P)$ con doble bucle en vez de recurrencia $O(N)$ (`weightedSum` + `simpleSum`). |
| **`T3`** | `pkg/indicators/ema.go` | 11 | **Indistinto** | Prácticamente idénticos (solo comentarios). Correcto y Zero-Alloc cuando recibe `dst`. |
| **`T4a`** | `pkg/indicators/rsi.go` | 31 | **Indistinto** (preferir **Free**) | Free es más conciso en la asignación de `gain`/`loss`. Ambos cumplen `Offset = period` y asignación previa de `out[period]`. |
| **`T4b`** | `pkg/indicators/macd.go` | — | **Refactorizar Zero-Alloc** | `MACDInto` funciona bien matemáticamente, pero aloca 2 slices llamando a `EMA(...)`. Conviene inline con 2 acumuladores escalares. |
| **`T5a`** | `pkg/indicators/stoch.go` | 109 | **Corregir** (ninguno ideal) | Strict tiene bug en `kSlow > 1` (sobreescribe `outK`). Free da el resultado correcto pero aloca `fastK` en el heap. |
| **`T5b`** | `pkg/indicators/willr.go` | 9 | **Indistinto** | Correcto, limpio y `0 allocs` con `dst`. |
| **`T6a`** | `pkg/indicators/atr.go` | — | **Mejorar Zero-Alloc** | Correcto en matemática Wilder, pero aloca `tr := make([]float64, len(close))`. Se puede calcular `TR` al vuelo sin slice auxiliar. |
| **`T6b`** | `pkg/indicators/bbands.go` | — | **Aceptable** (mejorable a $O(N)$) | Correcto (desviación poblacional $\div N$), aunque con doble bucle $O(N \cdot P)$. Para períodos grandes se puede optimizar con suma móvil + suma de cuadrados (cuidando estabilidad numérica). |
| **`T7`** | `pkg/indicators/adx.go` | 121 | **Corregir ambos** | Bug compartido en la semilla `ADX[2*period-1]` (`sumDX += dx`) y doble conteo en Strict. Requiere test contra valores de referencia TA-Lib. |
| **`T8`** | `pkg/indicators/psar.go` | 41 | **Indistinto** | Ambos implementan correctamente clamping de 2 velas previas y máquina `AF/EP`. |
| **`T9`** | `pkg/indicators/feature_store.go` | 720 | **Tomar base de Free y optimizar** | **Strict tiene bug grave** (pasa ceros en `H/L`). Además conviene añadir `StochKSlow`/`StochDPeriod` a `FeatureSpec` y reutilizar buffers `H/L/C` en `Append`. |

---

### Macro-Bloque 2: `clock` & `venue` (`T10` – `T14`)

| Tarea | Archivo | `diff_lines` | Opción Recomendada | Opinión y Mejora Sugerida |
| :--- | :--- | :---: | :--- | :--- |
| **`T10`** | `internal/engine/clock/clock.go` | 37 | **Preferir Free** | Free elimina la variable muerta `_ = tf // AUTO-FIX` e itera limpio sobre `tfDurMs`. |
| **`T11`** | `internal/engine/venue/orders.go` | 94 | **Preferir Free** | Free factoriza `discount` en el `switch` y hace un solo `MulDiv` para `netFee` (menos duplicación). |
| **`T12`** | `internal/engine/venue/margin.go` | 44 | **Preferir Free** | Free usa `switch side` con `default: return 0`, más defensivo que `if/else` si llega un `Side` inválido. |
| **`T13`** | `internal/engine/venue/funding.go` | 0 | **Aprobado** | Strict y Free idénticos (`diff = 0`). Cascada `AvailableCash -> LockedMargin` limpia y sin alocaciones. |
| **`T14`** | `internal/engine/venue/venue.go` | 168 | **Rescatado y Commiteado** (`cfc22a3`) | Ambos modelos fallaron por confundir `c.Open` con `stopBarrier` en Gaps (y Strict ignoraba mechas sin Gap; Free invertía `firstVisitedLow` en Short). La versión final unifica fast-path, gaps en `c.Open`, toque simple y desempate 4-Point Path vs Pesimista. |

---

### Macro-Bloque 3: `ledger` & `treasury` (`T15` – `T17`)

| Tarea | Archivo | `diff_lines` | Opción Recomendada | Opinión y Mejora Sugerida |
| :--- | :--- | :---: | :--- | :--- |
| **`T15`** | `internal/engine/ledger/journal.go` | 84 | **Rescatado y Commiteado** (`762bd99`) | Falló en ambos por `.Neg()` inexistente en `domain.Amount`; además Strict ponía `FeeAccrued` acumulado en lugar del fee del evento. La versión final usa `-marginToLock`, libera el 100% del margen al cerrar el remanente y verifica `AssertInvariant3()` en cada evento. |
| **`T16`** | `internal/engine/ledger/sampler.go` | 94 | **Preferir Strict** | Strict usa `domain.Amount(0)` y `domain.Timestamp(0)` directo (cero conversión float/round innecesaria como `domain.NewAmount(0)` en Free). |
| **`T17`** | `internal/engine/treasury/bnb.go` | 40 | **Preferir Free** | Free no tiene el `if len(bnbCandles) == 0 { return res }` prematuro de Strict, permitiendo el fallback correcto a `FallbackGrossUSDT`. |

---

### Macro-Bloque 4: `rules` & `exits` (`T18` – `T20`)

| Tarea | Archivo | `diff_lines` | Opción Recomendada | Opinión y Mejora Sugerida |
| :--- | :--- | :---: | :--- | :--- |
| **`T18`** | `internal/engine/rules/rules.go` | 125 | **Preferir Strict** | **Detalle crítico:** ante `Or()` sin reglas, Strict retorna `alwaysFalseRule` mientras Free inventa `alwaysTrueRule` (muy peligroso si una estrategia queda sin condiciones). En lo demás son equivalentes. |
| **`T19`** | `internal/engine/exits/exits_trail.go` | 63 | **Indistinto** | Solo diferencias de líneas en blanco (`diff = 63`). Matemática de ROI sobre margen $\div L$ y ley del trinquete correctas. |
| **`T20`** | `internal/engine/exits/exits_staged.go` | 75 | **Rescatado y Commiteado** (`f997c51`) | Ambos fallaron por `entryPrice.Add`/`Sub` inexistentes en `domain.Price` y por invertir el signo de la validación `lvlPrice <= prevLiqPrice` en `ValidateDCALadder`. La versión final corrige ambos y mantiene precisión de `wap` acumulada con `accNotional`. |

---

### Macro-Bloque 5: `loop` (`T21` – `T22`)

| Tarea | Archivo | `diff_lines` | Opción Recomendada | Opinión y Mejora Sugerida |
| :--- | :--- | :---: | :--- | :--- |
| **`T21`** | `internal/engine/loop/loop_sizing.go` | 0 | **Aprobado** | Strict y Free idénticos (`diff = 0`). Sizing compuesto/fijo y construcción de orden Taker con slippage direccional bien resueltos. |
| **`T22`** | `internal/engine/loop/loop.go` | 81 | **Rescatado y Commiteado** (`4a468ea`) | Ambos fallaron por `venue.UpdateMonotonicStop` (paquete incorrecto) y aridad de `UpdateMinute`. Además el intento `k=3` de Strict tenía bugs graves (no incrementaba `orderSeq`, marcaba `pendingExit` como `isLiquidation=true`, hardcodeaba PnL=0 en TP y calculaba mal `adverseWickEquity`). La versión final integra los 5 pasos del minuto con TP parciales/breakeven, funding liquidation y MTM exacto. |

---

## 3. Conclusión General sobre los Modelos Locales (`Strict` vs `Free`)

1. **Patrón observado:** `Strict` ($T=0.20$) tiende a respetar mejor contratos de seguridad (ej. `alwaysFalseRule` en `T18`, casts enteros directos en `T16`), mientras que `Free` ($T=0.60$) suele producir código Go más idiomático y limpio cuando la tarea está bien acotada (`T10`, `T11`, `T12`, `T17`, `T9`), aunque a veces introduce alocaciones extra (`fastK` en `T5a`) o suposiciones arriesgadas (`alwaysTrueRule` en `T18`).
2. **Siguiente paso recomendado antes de Fase 3:**
   - Corregir los 5 puntos de la Sección 1 (`feature_store.go`, `adx.go`, `stoch.go`, `bnb.go` y eliminar slices temporales en `atr.go`/`macd.go`).
   - Agregar tests de paridad numérica contra TA-Lib para `ADX` y `Stochastic(kSlow > 1)` y un benchmark `go test -bench=. -benchmem` sobre `TradingLoop.Run` confirmando `0 B/op`, `0 allocs/op`.
