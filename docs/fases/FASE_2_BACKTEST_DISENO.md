# FASE 2 — MOTOR DE BACKTEST CORE (GO 1.23): ESPECIFICACIÓN DE CO-DISEÑO
**Documento Base de Arquitectura, Modelos de Datos, Decisiones Clave y Huecos a Resolver**

---

> **Estado del Documento:** Borrador Base para Co-Diseño Interactivo (Chat 1 $\to$ Chat 2).  
> **Propósito:** Congelar el contexto de la Fase 1, estructurar los 4 subsistemas del motor de simulación en memoria y registrar todas las decisiones de diseño adoptadas y preguntas abiertas para perfeccionar en la siguiente sesión de trabajo.  
> **Invariantes Aplicables:** Invariante 1 (Sin Look-Ahead), Invariante 2 (Ningún `float` toca dinero — Escala fija $10^{-8}$), Invariante 3 (Invariante Contable Exacta al satoshi), Invariante 6 (Tracking Error Cero), Invariante 13 (Tipado de Dominio Centralizado en `pkg/domain`).

---

## 1. CONTEXTO HEREDADO DE LA FASE 1 (CONTRATOS INMUTABLES)

El motor de la Fase 2 se construye directamente sobre las estructuras validadas y optimizadas en la Fase 1:

1. **Estructura de Mercado (`pkg/domain/candle.go`):**
   * Struct plano `domain.Candle` de **48 bytes** en enteros de 64 bits (`Timestamp`, `Open`, `High`, `Low`, `Close`, `Volume`), sin punteros (`noscan` en el recolector de basura de Go, $0\text{ ns}$ de pausa de GC).
   * Almacenamiento base en `data/market.db` exclusivamente en resolución de **1 minuto** (`candles_1m` con clave primaria compuesta `venue, symbol, open_time` `WITHOUT ROWID`).
2. **Compresión y Cache Multi-Timeframe (`internal/storage/resample.go`):**
   * Estructura [`FrameCache`](../../internal/storage/resample.go): Las velas base de 1m se cargan 1 sola vez en RAM desde SQLite. Los timeframes superiores (`5m`, `15m`, `1h`, `4h`, `1d`) se comprimen en memoria en apenas **~12 ms para 5 años**.
   * Reutilización de buffers Zero-Alloc: Métodos [`ResampleInto`](../../internal/storage/resample.go) y extractores [`ClosesFloatInto`](../../pkg/domain/series.go) para alimentar indicadores a $0\text{ B/op}$ y $0\text{ allocs/op}$.
   * Paridad bit a bit con Binance oficial validada en recortes de 1h, 4h y 1d.
3. **Aritmética Monetaria de Precisión (`pkg/domain/types.go`):**
   * Tipos fuertes de dominio: `Price`, `Qty`, `Amount`, `Rate`, `Timestamp`.
   * Multiplicación y división sin desborde mediante [`MulDiv`](../../pkg/domain/types.go) utilizando operaciones nativas de **128 bits** (`bits.Mul64` y `bits.Div64`) en 2 ciclos de CPU.
4. **Pre-acuerdos Críticos de Fase 2 ([`docs/fases/FASE_2_AGREGAR_PRE_IMPLEMENTACION.md`](FASE_2_AGREGAR_PRE_IMPLEMENTACION.md)):**
   * **Filtro rápido en el Venue:** Descarte en 1 ciclo de CPU (`order.Price < Low || order.Price > High`) antes de evaluar el 4-Point Path.
   * **Doble responsabilidad en Drawdown:** Acumulador escalar de Max Drawdown en $O(1)$ de RAM (16 bytes) para capturar mechas de 1m, más muestreo a intervalos discretos (1h o 1d) para graficar la curva de equity y calcular el tiempo bajo el agua (*Time Underwater*).
   * **Aislamiento estricto de carteras:** Cada estrategia posee su propia caja y contabilidad estanca (*Zero-Contention*).

---

## 2. ARQUITECTURA GENERAL DEL MOTOR EN 4 SUBSISTEMAS

```
┌────────────────────────────────────────────────────────────────────────────────────────┐
│                                 4. TRADING LOOP CORE                                   │
│  - Reloj Histórico Determinado (HistoricalClock) paso a paso en ms                     │
│  - Orquestador Multi-Timeframe: Cierre de vela base -> Evaluación de reglas            │
│  - Despachador de Salidas: Stop Loss, Take Profit, Trailing Stop, Trinquetes          │
└───────────────────────┬────────────────────────────────────────┬───────────────────────┘
                        │                                        │
             Consulta   │                             Emite      │ Órdenes
             Señales    ▼                             Intención  ▼
┌───────────────────────────────────────┐      ┌────────────────────────────────────────┐
│     3. INDICADORES Y REGLAS           │      │          1. SIMULATED VENUE            │
│ - Shared Feature Store en RAM         │      │ - Microestructura Intra-Vela 4-Point   │
│ - Slices SoA ([]float64) Zero-Alloc   │      │ - Simulación de Fills y Slippage       │
│ - 11 Indicadores TA-Lib verificados   │      │ - Modelo de Comisiones Maker/Taker     │
│ - Árbol de Reglas Booleano            │      │ - Tramos de Margen y Liquidación       │
└───────────────────────────────────────┘      └──────────────────┬─────────────────────┘
                                                                  │
                                                        Emite     │ FillEvent / FeeEvent
                                                        Eventos   ▼ FundingEvent
                                               ┌────────────────────────────────────────┐
                                               │         2. LEDGER EN MEMORIA           │
                                               │ - Diario inmutable (Event Sourcing)    │
                                               │ - Aislamiento estricto por Sleeve      │
                                               │ - Aritmética de 128 bits (MulDiv)      │
                                               │ - Verificación Invariante 3 por evento │
                                               │ - Drawdown Tracker O(1) + Sampler MTM  │
                                               └────────────────────────────────────────┘
```

---

## 3. SUBSISTEMA 1: SIMULATED VENUE (`internal/engine/venue`)

### Responsabilidad
Emular fielmente el comportamiento de los mercados de Binance (Spot y Contratos Perpetuos USD-M) a nivel de microestructura, fills de órdenes OCO (`STOP_MARKET` Taker + `LIMIT` Maker), comisiones y liquidación forzosa.

### Componentes y Contratos
1. **Tipos de Órdenes Soportadas (Paridad OCO / TP-SL de Binance):**
   * `MarketOrder`: Ejecutada en la apertura de la vela siguiente al precio de `Open` + Slippage (Taker).
   * `LimitOrder`: En reposo en el libro simulado; ejecuta si el precio cruza el límite (Maker, 0 Slippage).
   * `StopLossMarket`: Pata de protección OCO (`STOP_MARKET` Taker); se dispara si una mecha intra-vela o Gap de apertura cruza el precio de stop, aplicando Slippage y comisión Taker.
   * `TakeProfitLimit`: Pata de toma de ganancia OCO (`LIMIT_MAKER` en Spot / `GTX` Post-Only en Futuros); ejecuta al precio límite (o al `Open` si hay Gap favorable) cobrando comisión Maker y 0 Slippage.
2. **Microestructura Intra-Vela Unificada (`EvaluatePositionExits`):**
   * En lugar de separar un filtro de rango (que fallaría ante Gaps) y un bucle de 4 segmentos, `EvaluatePositionExits(c, pos)` unifica el descarte rápido en 1 ciclo de CPU, la prioridad de liquidación aislada (`LiqPrice`), el chequeo de Gap en `Open` ($t_0$), la salida simple y el desempate intra-vela (`Long` y `Short`):
     ```go
     // EvaluatePositionExits evalúa en O(1) si la vela de 1m disparó Liquidación (Perp),
     // Stop Loss (StopMarket Taker) o Take Profit (Limit Maker). Soporta Long y Short,
     // Gaps de apertura (D-F2.4), Modo 4-Point Path y Modo Pesimista (D-F2.2).
     func (v *SimVenue) EvaluatePositionExits(c domain.Candle, pos Position) ExitResolution {
         if !pos.IsOpen {
             return ExitNone
         }

         // Unificar barrera de protección: si LiqPrice es más cercano que StopPrice (o no hay SL),
         // actúa como barrera dura de salida forzosa.
         stopBarrier := pos.StopPrice
         isLiqBarrier := false
         if pos.LiqPrice > 0 {
             if pos.Side == domain.SideLong && (stopBarrier == 0 || pos.LiqPrice >= stopBarrier) {
                 stopBarrier = pos.LiqPrice
                 isLiqBarrier = true
             } else if pos.Side == domain.SideShort && (stopBarrier == 0 || pos.LiqPrice <= stopBarrier) {
                 stopBarrier = pos.LiqPrice
                 isLiqBarrier = true
             }
         }

         hasSL := stopBarrier > 0
         hasTP := pos.TPPrice > 0

         var hitSL, hitTP bool
         if pos.Side == domain.SideLong {
             hitSL = hasSL && c.Low <= stopBarrier
             hitTP = hasTP && c.High >= pos.TPPrice
         } else { // domain.SideShort
             hitSL = hasSL && c.High >= stopBarrier
             hitTP = hasTP && c.Low <= pos.TPPrice
         }

         // 1. FAST-PATH (99.9% de los minutos): Ningún nivel fue tocado en este minuto.
         if !hitSL && !hitTP {
             return ExitNone
         }

         // 2. CHEQUEO DE GAP EN LA APERTURA (t0 = Open):
         // Solo se evalúa en el ~0.1% de los minutos donde sabemos que hubo toque.
         if pos.Side == domain.SideLong {
             if hitSL && c.Open <= stopBarrier {
                 return v.resolveStopOrLiq(c.Open, pos, isLiqBarrier) // Gap bajista -> Open + Slippage (o Liq si cruza LiqPrice)
             }
             if hitTP && c.Open >= pos.TPPrice {
                 return v.fillTakeProfitLimit(c.Open) // Gap alcista sobre TP -> llena al Open (Maker)
             }
         } else { // domain.SideShort
             if hitSL && c.Open >= stopBarrier {
                 return v.resolveStopOrLiq(c.Open, pos, isLiqBarrier) // Gap alcista Short -> Open + Slippage (o Liq)
             }
             if hitTP && c.Open <= pos.TPPrice {
                 return v.fillTakeProfitLimit(c.Open) // Gap bajista sobre TP Short -> llena al Open (Maker)
             }
         }

         // 3. CASO ESTÁNDAR (99% de las salidas reales): Solo se tocó uno de los dos niveles en el minuto.
         if hitSL && !hitTP {
             return v.resolveStopOrLiq(stopBarrier, pos, isLiqBarrier)
         }
         if hitTP && !hitSL {
             return v.fillTakeProfitLimit(pos.TPPrice)
         }

         // 4. COLISIÓN INTRA-VELA (hitSL && hitTP en el mismo minuto):
         if v.PessimisticMode {
             return v.resolveStopOrLiq(stopBarrier, pos, isLiqBarrier)
         }

         // Desempate 4-Point Path:
         // Vela alcista (Close >= Open): Open -> Low -> High -> Close (primero visita Low)
         // Vela bajista (Close < Open):  Open -> High -> Low -> Close (primero visita High)
         firstVisitedLow := c.IsBullish()
         if (pos.Side == domain.SideLong && firstVisitedLow) || (pos.Side == domain.SideShort && !firstVisitedLow) {
             return v.resolveStopOrLiq(stopBarrier, pos, isLiqBarrier)
         }
         return v.fillTakeProfitLimit(pos.TPPrice)
     }
     ```
3. **Modelo de Costos, Comisiones y Cuantización Direccional Post-Slippage (`config/costs.yaml`):**
   * **Spot:** Base `0.10%` (10 bps); con descuento BNB del **25%** = `0.075%` (7.5 bps).
   * **USD-M Perp:** Base `0.02%` Maker / `0.05%` Taker; con descuento BNB del **10%** = `0.018%` Maker (1.8 bps) / `0.045%` Taker (4.5 bps).
   * **Cuantización Direccional Post-Slippage (`tickSize` y `lotSize`):**
     * En órdenes **Taker de Compra** (`SideLong` entrada o `SideShort` salida por SL): se calcula `MulDivCeil(price, BpsScale+bps, BpsScale)` y luego se cuantiza hacia **arriba** al múltiplo de `tickSize` (`Price.QuantizeCeil(tickSize)`), impidiendo que el truncamiento al tick anule el slippage.
     * En órdenes **Taker de Venta** (`SideLong` salida por SL o `SideShort` entrada): se calcula `MulDiv(price, BpsScale-bps, BpsScale)` y luego se cuantiza hacia **abajo** al múltiplo de `tickSize` (`max(tickSize, Price.QuantizeFloor(tickSize))`).
     * Si el precio de ejecución resultante de un `StopLossMarket` produce una pérdida mayor o igual al `LockedMargin` (por un Gap extremo en apertura), `resolveStopOrLiq` lo convierte en `ExitLiquidation` topado en $-\text{LockedMargin}$.
4. **Eventos de Funding Fee y Cascada sobre Margen Aislado (Perpetuos USD-M):**
   * Se intercalan mediante cursor monotónico (`fundingEvent.FundingTimeMs <= currentMinuteEndTs`) para no perder eventos ante huecos de mantenimiento.
   * Si `event.HasMarkPrice == true`, el nocional se calcula con `event.MarkPrice.Mul(posQty)`; si `HasMarkPrice == false`, usa **`c1m.Open`** (el precio exacto de reapertura inmediata al hueco, sin mirar `c1m.Close`).
   * **Cascada `AvailableBalance -> LockedMargin`:**
     * Cuando la posición **cobra** Funding (`cashflow > 0`), se suma directamente a `AvailableBalance`.
     * Cuando la posición **paga** Funding (`cost > 0`), se descuenta primero de `AvailableBalance` hasta donde alcance (`paidFromCash = min(AvailableBalance, cost)`). Si `AvailableBalance` llega a `0` y queda un déficit (`shortfall = cost - paidFromCash > 0`), el `shortfall` **se deduce directamente del `LockedMargin` de la posición abierta** (`pos.LockedMargin -= shortfall`), recalculando inmediatamente `pos.LiqPrice`. Si tras el descuento `pos.LockedMargin <= MaintMargin` o el precio actual ya cruza el nuevo `pos.LiqPrice`, se dispara `EventLiquidation` en ese mismo instante. Esto garantiza el invariante absoluto `AvailableBalance >= 0` y `LockedMargin >= 0`.
5. **Apalancamiento y Liquidación Aislada (`margin.go`):**
   * En el motor base se utiliza un `MaintMarginRate` (`MMR`) parametrizable (por defecto fijo en `0.4%` = `40 bps`), extensible a tabla de tramos sin tocar el `Ledger`.
   * En caso de liquidación forzosa en Margen Aislado, la pérdida máxima realizada del trade está topada estrictamente en $-\text{LockedMargin}$ vigente (el seguro de liquidación absorbe gaps más allá del *Bankruptcy Price*), protegiendo el resto de la `Caja USDT Disponible`.

---

## 4. SUBSISTEMA 2: LEDGER CONTABLE EN MEMORIA (`internal/engine/ledger`)

### Responsabilidad
Llevar la contabilidad exacta de la estrategia mediante **Event Sourcing inmutable**, garantizando la Invariante 3 en cada evento, $0\text{ allocs/op}$ (páginas `noscan` de Go 1.23) y auditabilidad al satoshi.

### Componentes y Contratos
1. **Diario de Eventos Inmutable 100% `noscan` y Alineado a Cache Line L1 (64 Bytes) (`JournalEntry`):**
   Para evitar que el Garbage Collector de Go escanee millones de entradas y evitar *cache-line straddling* en procesadores Zen 3 (64B por línea L1), `JournalEntry` **no contiene campos `string` ni punteros** y mide exactamente **64 bytes** (`8 x 8B`):
   ```go
   type EventType uint8
   const (
       EventDeposit EventType = iota
       EventOrderPlaced
       EventOrderFilled
       EventFeeAccrued
       EventFundingSettled
       EventLiquidation
   )

   // JournalEntry mide exactamente 64 bytes (1 línea de caché L1 exacta, 100% noscan).
   type JournalEntry struct {
       SequenceID   int64
       OrderSeq     int64            // Identificador numérico secuencial de orden (0 allocs)
       Timestamp    domain.Timestamp
       AmountDelta  domain.Amount    // Positivo o negativo (escala 1e-8)
       Balance      domain.Amount    // Balance de Caja USDT Disponible posterior al evento
       LockedMargin domain.Amount    // Margen Bloqueado vigente posterior al evento (auditoría Invariante 3 autocontenida)
       FeeAccrued   domain.Amount    // Comisión devengada estimada en USDT (escala 1e-8)
       EventType    EventType
       ReasonCode   uint8            // Código numérico de motivo (ej. SL, TP, Signal, Liq)
       _            [6]byte          // Padding explícito para alinear a 64 bytes exactos
   }
   ```
2. **Aislamiento por Estrategia / Sleeve y Cierres Parciales sin Satoshis Huérfanos:**
   * Cada estrategia cuenta con su propia instancia de `Ledger`.
   * Si la caja disponible no alcanza para una operación, la orden es rechazada por saldo insuficiente; jamás se toma dinero prestado de otra estrategia.
   * **Regla Contable Anti-Huérfanos en Cierres Parciales (`StagedTP`):**
     * Cuando un fill cierra parcialmente una posición (`fillQty < pos.Qty`), el margen liberado se calcula sobre el remanente actual:
       $$\text{releasedMargin} = \text{MulDiv}(\text{pos.LockedMargin}, \text{fillQty}, \text{pos.Qty})$$
       actualizando `pos.LockedMargin -= releasedMargin` y `pos.Qty -= fillQty`.
     * Cuando un fill cierra el **100% del remanente** (`fillQty == pos.Qty`), `releasedMargin = pos.LockedMargin`, dejando `pos.LockedMargin = 0` y `pos.Qty = 0` con **cero satoshis huérfanos** siempre.
3. **Verificación Estricta de la Invariante 3 (Modelo Dual-Wallet) y Acumuladores de Fees $O(1)$:**
   * **Billetera de Trading (Futuros USDT):**
     $$\text{Capital Inicial} + \text{PnL Realizado} + \text{Funding Cashflow Neto} == \text{Caja USDT Actual} + \text{Margen Bloqueado}$$
     Donde `Funding Cashflow Neto` es positivo cuando la posición cobra funding y negativo cuando paga (incluyendo cualquier `shortfall` deducido en cascada sobre `LockedMargin` cuando `Caja USDT Actual == 0`).
   * **Acumuladores Escalares de Comisiones en $O(1)$ (16 bytes):**
     El `Ledger` acumula en cada fill `AccruedFeesNetUSDT` (con descuento BNB: 25% Spot / 10% Futuros) y `AccruedFeesGrossUSDT` (tarifa plena). Esto permite rankear y filtrar estrategias en el Sweep por $\text{PnL Neto} = \text{PnL Realizado} - \text{AccruedFeesNetUSDT}$ en $0\text{ ns}$ sin contaminar la `Caja USDT` ni requerir lookups de BNB durante el bucle.
   * **Billetera de Gas (Spot BNB — Conciliación Post-Sweep):**
     $$\text{Saldo BNB Inicial} + \sum \text{Refills BNB} - \sum \text{Fees BNB Pagados} == \text{Saldo BNB Actual} \ge 0$$
     Se audita fuera del bucle sobre las estrategias ganadoras usando un cursor monotónico `ASOF` (`bnbCandles[idx].CloseTime <= fill.Timestamp`) y consolidando $k = \lceil \text{deficit} / \text{refillUnit} \rceil$ lotes en una sola recarga si un fee individual supera \$10/\$20 USD. Para fills previos al listado de `BNBUSDT` (Ago–Nov 2017 en Spot), aplica fallback automático a `GrossFee` en USDT. Cualquier discrepancia de 1 satoshi genera un `panic` inmediato (*Halt de seguridad*).
4. **Cálculo de Curva de Equity y Métricas de Riesgo:**
   * **Acumulador $O(1)$ de Max Drawdown (24 bytes) con Tope en Salida por SL:** En cada vela de 1m actualiza `peakEquity` (`domain.Amount`), `maxDrawdown` (`domain.Amount`) y `maxDrawdownPct` (`domain.Rate`). **Regla de Tope Post-SL:** Si la posición salió por `StopLoss` o `Liquidation` durante el minuto $t$, el peor equity de ese minuto queda topado exactamente al `CashBalance` posterior a la ejecución del SL (jamás se evalúa la mecha `c.Low`/`c.High` más allá del precio donde la posición ya estaba cerrada).
   * **Muestreador Multiescala de Equity:** Almacena el valor patrimonial total a intervalos parametrizables (`1h` por defecto, con soporte para `6h`, `12h` y `1d`) avanzando su puntero `nextSampleTs` sin inventar puntos sintéticos durante huecos de mantenimiento.

---

## 5. SUBSISTEMA 3: PIPELINE DE INDICADORES Y REGLAS (`pkg/indicators` e `internal/engine/rules`)

### Responsabilidad
Transformar las series de precios en variables matemáticas precalculadas y evaluar condiciones lógicas booleanas sin recalcular datos redundantes.

### Componentes y Contratos
1. **Shared Feature Store en RAM (Precalculado en Bloque + `Append` Zero-Alloc por Recompute `*Into`):**
   * En el **Backtest**, los indicadores se calculan **una sola vez al inicio** sobre las velas cerradas de cada timeframe en `FrameCache` (ej. `FrameCache.Get(TF1h)`, `FrameCache.Get(TF4h)`). Durante el bucle de 1m, el motor únicamente lee por índice `Values[closedBarIdx]`.
   * En **Vivo (Fase 4)**, cuando se cierra una vela del timeframe correspondiente, se invoca `Append(candle)` que anexa la vela cerrada a la serie del TF y re-ejecuta la función `*Into(dst, candles)` reutilizando el buffer prealocado (`< 5 us` para 1.000 velas, $0\text{ allocs/op}$). Esto elimina la necesidad de mantener estados recursivos ocultos separados para `RSI`, `ADX`, `MACD` y `ParabolicSAR`, garantizando paridad bit a bit por construcción entre Backtest y Vivo.
2. **Biblioteca de 11 Indicadores Básicos (Semillas Exactas y Offsets TA-Lib):**
   * Para todo índice `0 <= i < Offset`, `Values[i] = math.NaN()`.
   * **Medias Móviles:**
     * `SMA(N)`: `Offset = N - 1`.
     * `WMA(N)`: `Offset = N - 1`, pesos lineales `1..N`, divisor `N*(N+1)/2`.
     * `EMA(N)`: `Offset = N - 1`, semilla `Values[N-1] = SMA(0..N-1)`, $\alpha = 2.0 / float64(N+1)$.
   * **Osciladores y Momentum:**
     * `RSI(N)` (Wilder): `Offset = N`. Semilla en `i = N` con promedio simple de ganancias y pérdidas en `1..N`; recursión Wilder `(prev*(N-1) + curr) / N`. Si `avgGain == 0 && avgLoss == 0` $\rightarrow$ `0.0` (o `50.0` si plano según contrato de test); si `avgLoss == 0` $\rightarrow$ `100.0`.
     * `MACD(fast, slow, sig)`: `Line` (`Offset = slow - 1`) resta `EMA(fast) - EMA(slow)` donde ambas EMAs corren desde sus propias semillas `SMA(fast)` y `SMA(slow)`. `Signal` e `Hist` tienen `Offset = slow + sig - 2` (semilla `SMA(sig)` sobre `Line[slow-1 : slow+sig-2]`).
     * `Stochastic(kPeriod, kSlow, dPeriod)`: Fast `%K` (`Offset = kPeriod - 1`, si `HighMax == LowMin` vale `50.0`), Full `%K` = `SMA(FastK, kSlow)` (`Offset = kPeriod + kSlow - 2`), `%D` = `SMA(FullK, dPeriod)` (`Offset = kPeriod + kSlow + dPeriod - 3`).
     * `Williams%R(N)`: `Offset = N - 1`, `-100 * (HighMax - Close) / (HighMax - LowMin)` (si rango es `0`, vale `-50.0`).
   * **Volatilidad y Tendencia:**
     * `ATR(N)` (Wilder): `Offset = N`. `TR[0] = High[0] - Low[0]`; semilla `ATR[N] = mean(TR[1..N])`; recursión Wilder `(prev*(N-1) + TR[i]) / N`.
     * `BollingerBands(N, K)`: `Offset = N - 1`, `Middle = SMA(N)`, desviación estándar poblacional ($\div N$).
     * `ADX(N)` (Wilder): `+DI` y `-DI` tienen `Offset = N` (suma inicial de `TR`, `+DM`, `-DM` en `1..N`, luego Wilder `prev - prev/N + curr`). `ADX` tiene `Offset = 2*N - 1` (semilla `mean(DX[N .. 2*N-1])`, luego Wilder `(prev*(N-1) + DX[i]) / N`).
     * `ParabolicSAR(step, maxStep)`: `Offset = 1`, máquina de estados `AF/EP` con sujeción (*clamping*) obligatoria a las 2 velas previas (`Low[i-1], Low[i-2]` en Long; `High[i-1], High[i-2]` en Short).
   * **Alineación 1:1 de Índices y Salidas Multi-Línea:** Toda línea de salida devuelve `IndicatorResult { Values []float64, Offset int }` donde `len(Values) == len(Candles)` siempre.
3. **Árbol de Reglas Booleano Zero-Alloc (`Operand` con Slice Pre-Resuelto):**
   * DSL en Go para componer condiciones: `CrossAbove`, `CrossBelow`, `GreaterThan`, `LessThan`, `And`, `Or`, `Not`.
   * Cada operando es un `Operand { Result IndicatorResult, TFSlot int, Constant float64 }` resuelto una sola vez antes de iniciar el bucle de 1m (cero accesos a `map` y cero riesgo de *data race* en Sweeps paralelos).
   * Toda regla evalúa `Eval(closedBarIdx []int) bool`: lee `idx := closedBarIdx[op.TFSlot] + lag`. Si `idx < op.Result.Offset` o `math.IsNaN(val)`, retorna `false`.

---

## 6. SUBSISTEMA 4: TRADING LOOP Y SALIDAS COMBINABLES (`internal/engine/loop`)

### Responsabilidad
Orquestar el avance del tiempo minuto a minuto, auditar salidas OCO en 1m, detectar cierres de múltiples timeframes y despachar intenciones de orden al Venue.

### Componentes y Contratos
1. **Regla de Oro: Cero Números Mágicos (*No Magic Numbers*):**
   * Queda **estrictamente prohibido** usar literales numéricos sueltos (`60000`, `3600000`, `10000`) en el código.
   * Toda duración o escala debe provenir de constantes nombradas en `pkg/domain` (`domain.MinuteInMs`, `domain.BpsScale`, `tf.DurationMs()`).
2. **Dimensionamiento de Posición Configurable (*Position Sizing* — `loop_sizing.go`):**
   * Cada estrategia tiene su propia Caja USDT aislada y define mediante `SizingMode` cuánta plata asigna a cada operación:
     * **`SizingPctAvailable` (Con Interés Compuesto):** Usa un porcentaje configurable de la `Caja USDT Disponible` actual (ej. `3%` para un scalper que hace muchas operaciones chicas, o `40%` para un swing trader). A medida que la cuenta crece, el tamaño en dólares acompaña el crecimiento.
     * **`SizingFixedUSDT` / `SizingPctInitial` (Sin Interés Compuesto):** Usa siempre un monto fijo en dólares (o un `%` fijo del `Capital Inicial`), siempre que exista saldo disponible suficiente en la caja.
     * **Integración con Escalera DCA:** Cuando la estrategia utiliza Escalera DCA (`T20`), el monto resultante del `Position Sizing` constituye el **presupuesto total de toda la escalera**, repartiéndose entre los escalones de compra según sus ponderaciones.
3. **Orquestador Multi-Timeframe Anclado a `FrameCache` (`OnMinuteCandle` — `loop.go`):**
   * Para evitar cualquier desfasaje de índices o *Look-Ahead* cuando un hueco de mantenimiento o cierre de mercado abarca $\ge 1$ vela entera del timeframe superior, `nextCloseTs[i]` se ancla directamente al `CloseTime` de la **próxima vela física real en `FrameCache.Get(tf).Candles`**:
     ```go
     step1m := domain.TF1m.DurationMs()
     currentMinuteEndTs := c1m.Timestamp.Add(step1m)

     // 1. FASE 1 DEL MINUTO: Evaluar salidas (Liq, SL vigente de t-1 y próximo TP) contra c1m
     res := venue.EvaluatePositionExits(c1m, currentPos)
     // (Actualiza Ledger y DrawdownTracker topado al SL si cerró por SL)

     // 2. FASE 2 DEL MINUTO: Si la posición sigue abierta, actualizar stops monotónicos para t+1
     if currentPos.IsOpen {
         exitsManager.UpdateTrailingAndRatchet(c1m, &currentPos)
     }

     // 3. Verificar cuáles de los Timeframes activos acaban de cerrar su próxima vela real en FrameCache:
     anyTFClosed := false
     for i := range activeTFs {
         for closedBarIdx[i]+1 < len(tfCandles[i]) && currentMinuteEndTs >= nextCloseTs[i] {
             closedBarIdx[i]++
             if closedBarIdx[i]+1 < len(tfCandles[i]) {
                 nextCloseTs[i] = tfCandles[i][closedBarIdx[i]+1].CloseTime(tfDurMs[i])
             } else {
                 nextCloseTs[i] = domain.Timestamp(math.MaxInt64)
             }
             anyTFClosed = true
         }
     }

     // 4. Si se completó al menos una vela de los timeframes de la estrategia, evaluar reglas:
     if anyTFClosed {
         evaluateStrategyRules(closedBarIdx) // Usa siempre la última vela 100% cerrada de cada TF
     }
     ```
4. **Causalidad Estricta (Invariante 1):**
   * Las reglas de trading **solo leen hasta `closedBarIdx[i]`** (velas 100% cerradas sincronizadas 1:1 con `FrameCache`).
   * Las órdenes a mercado emitidas al cierre de la vela $t$ se ejecutan indefectiblemente en el precio de apertura `Open` de la vela de 1m $t+1$.
5. **Catálogo de Salidas Combinables y Máquina de Estados de 2 Fases (`Exits`):**
   * **Regla Fundamental de Escala Porcentual (ROI sobre Capital Arriesgado $\div$ Apalancamiento):**
     * Todos los porcentajes de pérdida o ganancia de las salidas se definen en relación al **capital puesto en la operación (Margen Arriesgado / ROI)** y **no** sobre el valor nominal del activo sin apalancar.
     * La conversión a variación de precio del activo divide siempre por el apalancamiento $L \ge 1$:
       $$\Delta P_{\%} = \frac{\text{Porcentaje sobre Capital (ROI)}}{L}$$
     * *Ejemplo:* Comprando a $\$100.000$ con apalancamiento `10x`, un Stop Loss del `10%` (perder 10% de tu plata puesta) se ubica a $-1\%$ de precio del activo ($\$99.000$), y una ganancia del `100%` (duplicar tu plata puesta) se alcanza con $+10\%$ del activo ($\$110.000$). En Spot ($L = 1$), ambos coinciden.
   * **Fase 1 (Ejecución con niveles de $t-1$):** Evalúa el `StopPrice` vigente al abrir el minuto y el próximo escalón de TP.
   * **Fase 2 (Actualización Monotónica — Ley del Trinquete para $t+1$):** El `StopPrice` solo puede mejorar a favor de la posición (`max` en Long, `min` en Short) combinando:
     * **Stop Loss Fijo:** Límite máximo de pérdida admisible sobre el capital puesto en la posición, con **tope duro del 30% del margen arriesgado** (`StopPct <= 30%`, es decir $\Delta P \le 30\% / L$).
     * **Take Profit Parcial (4 Escalones y 4 Reacciones):** Niveles de ganancia sobre el capital puesto con 4 reacciones posibles: cerrar 100%, cerrar porcentaje parcial (con **Regla Anti-Dust**: si `closeQty >= pos.Qty` o `pos.Qty - closeQty < lotSize`, cierra el 100% remanente), mover stop a breakeven (efectivo desde $t+1$), o cancelar órdenes restantes.
     * **Trailing Stop:** Activación tras alcanzar una ganancia mínima fijada sobre el capital, seguido de un trailing dinámico a una distancia porcentual.
     * **Trinquete (*Ratchet*):** Escalones discretos donde el stop loss se sube y se congela permanentemente al alcanzar hitos de ganancia sobre el capital.
     * **Escalera a la Baja (DCA Institucional):** Entradas progresivas en compras descendentes con ponderación y validación previa de no-liquidación (`LevelPrice[k] > LiqPrice[k-1]` en Long).

---

## 7. DECISIONES CLAVE ADOPTADAS Y ACUERDOS DE ARQUITECTURA

A partir del co-diseño interactivo y las dos rondas de auditoría adversarial (Red Team), se congelaron formalmente las siguientes definiciones:

### 1. Avance Temporal Multi-Timeframe Anclado a `FrameCache` (`nextCloseTs` — Acuerdo D-F2.1)
* **Decisión:** **Reloj Global a 1m con punteros `nextCloseTs[i]` anclados a `tfCandles[closedBarIdx[i]+1].CloseTime(durMs)` y Cero Números Mágicos.**
* **Mecánica:**  
  * En cada minuto `c1m`, `SimVenue.EvaluatePositionExits(c1m, pos)` audita Liquidación, Stop Loss y Take Profit contra las mechas de 1m.  
  * Para detectar el cierre de velas mayores (`15m`, `1h`, `4h`, `6h`, `1d`), se compara `currentMinuteEndTs >= nextCloseTs[i]` (en $0,35\text{ ns}$ sin dividir con `%`), donde `nextCloseTs[i]` es el tiempo de cierre de la próxima vela física real en `FrameCache`.  
  * Elimina el 100% del riesgo de desfasaje de índices o *Look-Ahead* ante huecos de mantenimiento que abarquen múltiples velas enteras o cierres de fin de semana.

### 2. Microestructura del Venue: Banderas Directas `hitSL / hitTP`, Prioridad `LiqPrice` y 4-Point Path (Acuerdo D-F2.2)
* **Decisión:** **Resolución directa por desigualdades de semiespacio en `EvaluatePositionExits` (`SideLong` y `SideShort`) con barrera de liquidación integrada.**
* **Mecánica:**  
  * En el 99,9% de los minutos donde `!hitSL && !hitTP`, retorna en 2 comparaciones de registro.  
  * Si `pos.LiqPrice` es más cercano que `pos.StopPrice` (o si un Gap de apertura sobre el SL produce una pérdida $\ge \text{LockedMargin}$), resuelve como `ExitLiquidation` topado en $-\text{LockedMargin}$.  
  * **Arnés de Benchmarks:** Se medirá `BenchmarkVenue4PointPath` vs `BenchmarkVenuePessimistic`.

### 3. Muestreo Multiescala de la Curva de Balance y Drawdown Dual Topado al SL (Acuerdo D-F2.3)
* **Decisión:** **Tracker $O(1)$ de 24 bytes (Monto y Porcentaje sobre mecha adversa topado al SL si hubo salida) + Muestreo paramétrico multiescala con base en 1h.**
* **Mecánica:**  
  * En cada minuto, `DrawdownTracker` actualiza `peakEquity` (`Amount`), `maxDrawdown` (`Amount`) y `maxDrawdownPct` (`Rate`). Si la posición se cerró por Stop Loss en ese minuto, el peor equity del minuto queda topado al `CashBalance` post-SL (sin medir el resto de la mecha donde la posición ya estaba cerrada).  
  * Para la curva de balance visual y las métricas de duración (*Time Underwater* y *Ulcer Index*), el intervalo de muestreo es configurable: `1h` (por defecto, ~350 KB), `6h` (~58 KB), `12h` (~29 KB), `1d` (~14 KB).

### 4. Tratamiento de Gaps de Apertura frente a Stop Loss y Take Profit (Acuerdo D-F2.4)
* **Decisión:** **Evaluación causal en $t_0$ (`c.Open`) previa a las mechas internas.**
* **Mecánica:**  
  * Si la vela abre con un gap superando el Stop Loss (`c.Open <= Stop` en Long, o `c.Open >= Stop` en Short), la orden `STOP_MARKET` se llena al precio real de **`c.Open` + Slippage** (Taker, con tope de pérdida en `LockedMargin` si cruza quiebra).  
  * Si la vela abre con un gap superando el Take Profit (`c.Open >= TP` en Long, o `c.Open <= TP` en Short), la orden `LIMIT` se llena a **`c.Open`** (Maker, 0 Slippage).  
  * Si el `Open` no cruzó el nivel pero la mecha sí, se llena exactamente al precio configurado de la orden.

### 5. Shared Feature Store Precalculado en Bloque con `Append` Zero-Alloc por Recompute `*Into` (Acuerdo D-F2.5)
* **Decisión:** **Precalculado masivo por columna (`[]float64`) al inicio del Backtest y `Append` por recálculo `*Into` sobre buffer prealocado (`< 5 us`, $0\text{ allocs}$) al cierre de vela para Vivo.**
* **Mecánica:**  
  * **En Backtest:** Los indicadores se calculan 1 sola vez sobre las series de `FrameCache` antes de iniciar el bucle de 1m. Todas las salidas tienen `len(Values) == len(Candles)` (alineación 1:1 de índices).  
  * **En Vivo (Fase 4):** Cuando se cierra la vela del timeframe correspondiente, `Append` agrega la vela y re-ejecuta `*Into` reutilizando la capacidad del slice, garantizando paridad bit a bit en `RSI`, `ADX`, `MACD` y `ParabolicSAR` sin duplicar lógica.

### 6. Slippage Fijo de 2 bps con Redondeo y Cuantización Direccional (`MulDivCeil` + `TickSize` — Acuerdo D-F2.6)
* **Decisión:** **Slippage de 2 bps ($0,02\%$) en toda orden Taker (`MarketOrder` y `StopLossMarket`) con redondeo y cuantización al `tickSize` siempre en contra del trader.**
* **Mecánica:**  
  * Usando la constante `domain.BpsScale = 10_000`:
    * En **Compras** (`BpsScale + bps`): aplica `MulDivCeil` (`if rem > 0 && !negative { q++ }`) seguido de `Price.QuantizeCeil(tickSize)`.
    * En **Ventas** (`BpsScale - bps`): aplica `MulDiv` (`floor`) seguido de `max(tickSize, Price.QuantizeFloor(tickSize))`.
  * El análisis de sensibilidad posterior permite correr las estrategias ganadoras a `1, 2, 3 y 4 bps`.

### 7. Contabilidad Dual-Wallet, `JournalEntry` de 64B, Cascada de Funding y `AccruedFees` en $O(1)$ (Acuerdo D-F2.7)
* **Decisión:** **`JournalEntry` de 64 bytes exactos (incluyendo `LockedMargin`), cascada de Funding `AvailableBalance -> LockedMargin`, liberación proporcional de margen en cierres parciales, y acumuladores `AccruedFeesNetUSDT` / `AccruedFeesGrossUSDT`.**
* **Mecánica:**  
  * Si un pago de Funding supera `AvailableBalance`, consume `AvailableBalance` hasta `0` y descuenta el remanente de `LockedMargin` recalculando `LiqPrice` (garantizando `AvailableBalance >= 0` siempre).
  * En cierres parciales (`StagedTP`), el último escalón libera exactamente el `LockedMargin` remanente para evitar satoshis huérfanos.

### 8. Conciliación de Gas BNB y Período Pre-BNBUSDT (Acuerdo D-F2.8)
* **Decisión:** **Cursor monotónico `ASOF` en `BNBUSDT`, recargas consolidadas en 1 división entera y fallback automático a `GrossFee` para fills previos al listado de `BNBUSDT` (Ago–Nov 2017 en Spot).**
* **Contexto:** Elimina el acoplamiento de doble serie `BNBBTC * BTCUSDT` por 81 días de 2017 manteniendo exactitud contable al satoshi.

---

## 8. ANÁLISIS DE RESPALDO Y MATRICES COMPARATIVAS (SLIPPAGE Y FEES)

> **Nota de Trazabilidad:** Las siguientes matrices resumen el análisis técnico de pros, contras, impacto financiero y consumo computacional que respaldó la adopción unánime de los Acuerdos D-F2.6 y D-F2.7.

---

### A. Matriz Comparativa del Modelo de Slippage

| Criterio / Métrica | Variante 1: Open Puro (0 bps) | Variante 2: Fijo en bps (2 bps Default) [ADOPTADO] | Variante 3: Dinámico por Volatilidad (ATR / Rango) |
| :--- | :--- | :--- | :--- |
| **Mecánica** | `fill.Price = candle.Open` | `MulDiv(Open, 10000 ± bps, 10000)` | $Slippage = \alpha \times (High_{t-1} - Low_{t-1})$ |
| **Impacto en Resultados** | **Optimista.** En swing trading (4h/1d) el impacto es <0.2%. En intradía (1m/5m), omite pérdidas de cruce y produce curvas infladas con falsos positivos. | **Realista y robusto.** Modela el spread típico de Binance (0.5 a 1.5 bps). Filtra ruido de alta frecuencia y permite stress testing ($1 \to 4\text{ bps}$). | **Máxima fidelidad en extremos.** Castiga fuerte en rupturas violentas y poco en consolidación, pero sensible a mechas atípicas de una sola orden. |
| **Tiempo de CPU por Fill** | $\sim 0.5\text{ ns}$ | $\sim 2.8\text{ ns}$ (1 instrucción `MulDiv` entera de 128 bits). | $\sim 11.5\text{ ns}$ (lectura vela previa en L1 cache + aritmética). |
| **Sobrecarga en Sweep (50M fills)** | $0.00\text{ s}$ | $+0.014\text{ s}$ en 10 hilos (imperceptible). | $+0.058\text{ s}$ en 10 hilos. |
| **Alocaciones en Heap** | $0\text{ B/op}$ ($0\text{ allocs/op}$) | $0\text{ B/op}$ ($0\text{ allocs/op}$) | $0\text{ B/op}$ ($0\text{ allocs/op}$) |
| **Acoplamiento de Código** | Cero (solo lee `candle.Open`). | Cero (solo lee `candle.Open` y un entero de configuración). | Medio (requiere acceso a la vela anterior o al slice de ATR). |

---

### B. Matriz Comparativa de Contabilidad de Comisiones con BNB

| Criterio / Métrica | Variante 1: Descuento Neto USDT | Variante 2: Conciliación BNB Post-Sweep [ADOPTADO] | Variante 3: Cartera BNB Multiactivo en el Bucle |
| :--- | :--- | :--- | :--- |
| **Mecánica** | Reduce la tasa en la caja de trading en USDT. | Caja USDT libre de fees en sweep; conciliación con refills de \$10/\$20 USD en BNB post-corrida. | Mantiene saldo BNB en tiempo real dentro del bucle de 1m del sweep. |
| **Fidelidad Operativa** | Alta en el beneficio neto financiero. | **Máxima.** Modela el comportamiento real de cuentas duales (Futures USDT + Spot BNB). | Alta pero propensa a descalces de precios durante 5 años. |
| **Aislamiento del Alpha** | Total (monomoneda pura). | **Total.** El PnL de trading no se contamina con la tenencia de BNB. | **Nula.** El balance de la cuenta sube/baja con el precio de mercado de BNB. |
| **Velocidad en el Sweep** | Máxima ($0\text{ ns}$ extra). | **Máxima ($0\text{ ns}$ extra).** Cero lookups de BNB durante las 5.000 corridas. | Lenta (duplica accesos a memoria en cada tick de 1m). |
| **Huella en RAM en Sweep** | $0\text{ MB}$ extra. | **Controlada:** Solo guarda órdenes del Top de estrategias (evita 3.2 GB de fills). | $+126\text{ MB}$ por hilo si no se comparte adecuadamente. |
| **Invariante 3** | Ecuación lineal en USDT. | **Ecuación pura en USDT** en el motor; ecuación separada en BNB en tesorería. | Compleja por tipo de cambio fluctuante. |

---

## 9. ESTRUCTURA DE ARCHIVOS PROPUESTA PARA LA FASE 2

```text
sr-aurum/
├── pkg/
│   ├── domain/
│   │   └── types.go            # Constantes nombradas (MinuteInMs, BpsScale) y MulDivCeil (if rem > 0 { q++ })
│   └── indicators/             # Biblioteca matemática de indicadores en []float64 (Zero-Alloc, 1:1 Aligned)
│       ├── types.go            # IndicatorResult { Values, Offset }, resultados multi-línea y contratos
│       ├── sma.go              # SMA y WMA verificadas contra TA-Lib
│       ├── ema.go              # EMA con semilla SMA(N) en Offset = N-1
│       ├── oscillators.go      # RSI (Wilder) y MACD (Line, Signal, Hist)
│       ├── momentum.go         # Stochastic (%K, %D) y Williams %R
│       ├── volatility.go       # ATR (Wilder) y BollingerBands (Upper, Middle, Lower con sigma poblacional)
│       ├── adx.go              # ADX / DMI (+DI, -DI, ADX con doble suavizado Wilder)
│       ├── psar.go             # ParabolicSAR con máquina de estados AF/EP
│       └── feature_store.go    # Shared Feature Store precalculado en bloque y API Append al cierre
└── internal/
    └── engine/
        ├── clock/
        │   └── clock.go        # Reloj histórico multi-timeframe basado en nextCloseTs[i] (sin %)
        ├── venue/
        │   ├── orders.go       # Órdenes OCO (Market, Limit, StopLossMarket, TakeProfitLimit) y cuantización
        │   ├── margin.go       # Apalancamiento, MMR parametrizable y precio de liquidación aislada (LiqPrice)
        │   ├── funding.go      # Cursor monotónico de Funding cada 8h y cascada AvailableBalance -> LockedMargin
        │   └── venue.go        # SimVenue: EvaluatePositionExits (banderas directas Long/Short) y Slippage 2 bps
        ├── ledger/
        │   ├── journal.go      # JournalEntry 100% noscan (64B), Invariante 3 Dual-Wallet y AccruedFees (Net/Gross)
        │   └── sampler.go      # Tracker O(1) de Max Drawdown (24 bytes: Amount + Rate) y Sampler MTM
        ├── treasury/
        │   └── bnb.go          # BNBConciliator post-sweep: lookup ASOF, refills consolidados y fallback 2017
        ├── rules/
        │   └── rules.go        # Árbol booleano Zero-Alloc (CrossAbove, CrossBelow, GreaterThan, And, Or, Not)
        ├── exits/
        │   ├── exits_trail.go  # Stop Loss fijo (tope 30% sobre margen), Trailing Stop dinámico y Trinquete (Ratchet)
        │   └── exits_staged.go # Take Profit parcial escalonado (4 reacciones, anti-dust) y Escalera DCA
        └── loop/
            ├── loop_sizing.go  # LoopConfig, Position Sizing (% Caja Disponible vs Fijo USDT) y preparación de órdenes
            └── loop.go         # TradingLoop (OnMinuteCandle multi-TF en 2 fases compartido para Backtest y Vivo)
```

---

## 10. PLAN DE DESCOMPOSICIÓN: DE MACRO-BLOQUES A 22 MICRO-TAREAS ATÓMICAS (RUNNER LOCAL)

### A. Principio Rector de Atomicidad para LLMs Locales (Lección de Fase 1 - T7/T8)
En la Fase 1 aprendimos que asignar un bloque macro completo a un modelo local (`Qwen3-Coder-30B-A3B`) en un solo paso genera sobrecarga de contexto, riesgo de atajos ingenuos o timeouts de compilación (como ocurrió originalmente con la tarea T7, que debió partirse en T7 y T8).

Por lo tanto, la Fase 2 divide la arquitectura en **5 Macro-Bloques Cohesivos** y se descompone operativamente en **26 Micro-Tareas Atómicas** en `local_tasks.json` utilizando 1 archivo `.go` y 1 archivo `*_test.go` por cada indicador individual en `pkg/indicators`, y archivos hermanos dentro del mismo paquete Go (`margin.go` vs `funding.go`, y `loop_sizing.go` vs `loop.go`) para que `extract_sibling_signatures` inyecte el contexto hermano automáticamente sin que una tarea pise el archivo de la anterior. Cada micro-tarea cumple estrictamente:
1. **Un único archivo de implementación (`target_file`) de ~80-120 líneas de Go.**
2. **Un arnés de test de aceptación inmutable (`*_test.go`)** preescrito por Antigravity con casos de frontera obligatorios (`cap > len`, series vacías, límites de tiempo, `NaNs`).
3. **Cero números mágicos y cero ambigüedad en el contrato:** Tipos de entrada, constantes nombradas (`domain.MinuteInMs`, `domain.BpsScale`) y código de referencia crítico congelados en skeletons/specs.

```mermaid
flowchart TD
    subgraph MB1 ["Macro-Bloque 1: pkg/indicators"]
        T1["T1: Types & Multi-Output"] --> T2a["T2a: SMA"]
        T2a --> T2b["T2b: WMA"]
        T2b --> T3["T3: EMA"]
        T3 --> T4a["T4a: RSI (Wilder)"]
        T4a --> T4b["T4b: MACD"]
        T4b --> T5a["T5a: Stochastic"]
        T5a --> T5b["T5b: Williams %R"]
        T5b --> T6a["T6a: ATR (Wilder)"]
        T6a --> T6b["T6b: BollingerBands"]
        T6b --> T7["T7: ADX / DMI"]
        T7 --> T8["T8: ParabolicSAR"]
        T8 --> T9["T9: FeatureStore Batch+Append"]
    end

    subgraph MB2 ["Macro-Bloque 2: clock & venue"]
        T10["T10: HistoricalClock Multi-TF"] --> T11["T11: SimVenue Orders & Quantize"]
        T11 --> T12["T12: Margin & Isolated LiqPrice"]
        T12 --> T13["T13: Funding Cursor & Cascade"]
        T13 --> T14["T14: SimVenue EvaluatePositionExits"]
    end

    subgraph MB3 ["Macro-Bloque 3: ledger & treasury"]
        T15["T15: Ledger noscan 64B & Invariante 3"] --> T16["T16: Max DD Dual & Sampler"]
        T16 --> T17["T17: BNBConciliator ASOF"]
    end

    subgraph MB4 ["Macro-Bloque 4: rules & exits"]
        T18["T18: Boolean Rules DSL"] --> T19["T19: Exits Trail & Ratchet"]
        T19 --> T20["T20: Exits Staged TP & DCA"]
    end

    subgraph MB5 ["Macro-Bloque 5: loop & e2e"]
        T21["T21: LoopConfig & Position Sizing"] --> T22["T22: TradingLoop OnMinuteCandle"]
    end

    MB1 --> MB2
    MB2 --> MB3
    MB1 --> MB4
    MB3 --> MB5
    MB4 --> MB5
```

---

### B. Prerrequisito Pre-T1 en Nube (`pkg/domain/types.go`) y Grafo Acíclico de Paquetes (DAG)
* **Prerrequisito en Etapa 1 (Nube):** Antes de iniciar el runner local (`T1..T22`), se congelan en `pkg/domain/types.go` (y `pkg/domain/types_test.go`) las primitivas base compartidas: `Side` (`SideLong`, `SideShort`), las constantes `MinuteInMs = 60_000` y `BpsScale = 10_000`, `MulDivCeil(a, b, div int64)` (`if rem > 0 && !negative { q++ }`), y los cuantizadores direccionales `Price.QuantizeFloor(tick)`, `Price.QuantizeCeil(tick)` y `Qty.QuantizeFloor(lot)`. `pkg/domain/types.go` queda protegido en `protected_files`.
* **Grafo de Importación Estricto (Cero Ciclos):**
  * `pkg/domain` $\leftarrow$ `pkg/indicators` (`T1..T9`)
  * `pkg/domain` $\leftarrow$ `internal/engine/clock` (`T10`), `internal/engine/venue` (`T11..T14`), `internal/engine/ledger` (`T15..T16`), `internal/engine/treasury` (`T17`)
  * `pkg/domain` + `pkg/indicators` $\leftarrow$ `internal/engine/rules` (`T18`)
  * `pkg/domain` + `internal/engine/venue` $\leftarrow$ `internal/engine/exits` (`T19..T20`)
  * Todos los anteriores $\leftarrow$ `internal/engine/loop` (`T21..T22`)

### C. Desglose Exhaustivo de las 26 Micro-Tareas Atómicas

| Tarea ID | Macro-Bloque | Archivo Objetivo (`target_file`) | Alcance y Contrato Atómico | Tier Runner | Dual Sample | Estado |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **T1** | MB1: Indicators | `pkg/indicators/types.go` | `IndicatorResult { Values []float64, Offset int }` (longitud 1:1 con velas) y structs multi-línea (`MACDResult`, `BBandsResult`, `StochResult`, `ADXResult`). | `fast` | Sí | `PASSED` |
| **T2a** | MB1: Indicators | `pkg/indicators/sma.go` | `SMA` y `SMAInto` Zero-Alloc con suma móvil $O(n)$ (`Offset = period-1`). | `cascade` | Sí | `PASSED` |
| **T2b** | MB1: Indicators | `pkg/indicators/wma.go` | `WMA` y `WMAInto` Zero-Alloc en $O(N)$ amortizado con ancla local y re-anclaje periódico (`Offset = period-1`). | `cascade` | Sí | `PASSED` |
| **T3** | MB1: Indicators | `pkg/indicators/ema.go` | `EMA` exponencial con multiplicador $\alpha = 2/(N+1)$ y semilla `SMA(N)` en `Offset = N-1`. | `cascade` | Sí | `PASSED` |
| **T4a** | MB1: Indicators | `pkg/indicators/rsi.go` | `RSI` (Wilder, `Offset = N`) con asignación explícita de `out[period]` y suavizado recursivo posterior. | `cascade` | Sí | `PASSED` |
| **T4b** | MB1: Indicators | `pkg/indicators/macd.go` | `MACD` (`Line` en `slow-1`, `Signal` e `Hist` en `slow+sig-2`) sobre buffers contiguos Zero-Alloc sin slices auxiliares. | `cascade` | Sí | `PASSED` |
| **T5a** | MB1: Indicators | `pkg/indicators/stoch.go` | `Stochastic` (`%K`, `%D`) con ring buffer en stack para `kSlow > 1` (0 allocs) y manejo seguro de rangos cero ($H == L \to 50.0$). | `cascade` | Sí | `PASSED` |
| **T5b** | MB1: Indicators | `pkg/indicators/willr.go` | `Williams %R` (`Offset = period-1`) con manejo seguro de rangos cero ($H == L \to -50.0$). | `cascade` | Sí | `PASSED` |
| **T6a** | MB1: Indicators | `pkg/indicators/atr.go` | `ATR` (Wilder, `Offset = period`) calculando True Range al vuelo (0 allocs). | `cascade` | Sí | `PASSED` |
| **T6b** | MB1: Indicators | `pkg/indicators/bbands.go` | `BollingerBands` (Media ± $K \times \sigma$ poblacional $\div N$, `Offset = period-1`) en $O(N)$ amortizado con re-anclaje numérico. | `cascade` | Sí | `PASSED` |
| **T7** | MB1: Indicators | `pkg/indicators/adx.go` | `ADX` / `DMI` (`+DI`, `-DI` en `Offset = N`, `ADX` en `Offset = 2*N-1`) con doble suavizado Wilder y semilla `DX[N..2N-1]`. | `heavy` | Sí | `PASSED` |
| **T8** | MB1: Indicators | `pkg/indicators/psar.go` | `ParabolicSAR` (`Offset = 1`) con máquina de estados `AF/EP` ($AF \in [0.02, 0.20]$) y sujeción a las 2 velas previas. | `heavy` | Sí | `PASSED` |
| **T9** | MB1: Indicators | `pkg/indicators/feature_store.go` | `FeatureStore` con extracción OHLC real, `Reserve()` y `Append` Zero-Alloc por recompute `*Into`. | `heavy` | Sí | `PASSED` |
| **T10** | MB2: Venue | `internal/engine/clock/clock.go` | `HistoricalClock`: avance multi-TF anclado a `tfCandles[closedBarIdx[i]+1].CloseTime(durMs)` (0 desfasaje en huecos, sin `%`). | `cascade` | Sí | `PASSED` |
| **T11** | MB2: Venue | `internal/engine/venue/orders.go` | Structs `Order`, `Position`, `ExitResolution`, `InstrumentSpec` (con `FeePayFactorBps` opcional) y cuantización direccional post-slippage. | `cascade` | Sí | `PASSED` |
| **T12** | MB2: Venue | `internal/engine/venue/margin.go` | Apalancamiento, `MaintMarginRate` parametrizable (default `0.4%`) y cálculo de precio de liquidación aislada (`LiqPrice`). | `cascade` | Sí | `PASSED` |
| **T13** | MB2: Venue | `internal/engine/venue/funding.go` | Cursor monotónico de Funding cada 8h (`MarkPrice` o `c1m.Open` post-hueco) y cascada `AvailableBalance -> LockedMargin`. | `heavy` | Sí | `PASSED` |
| **T14** | MB2: Venue | `internal/engine/venue/venue.go` | `SimVenue`: `EvaluatePositionExits(c1m, pos)` (prioridad `LiqPrice`, banderas Long/Short, Gaps `Open`, 4-Point Path vs Pesimista) y Slippage 2 bps. | `heavy` | Sí | `PASSED` |
| **T15** | MB3: Ledger | `internal/engine/ledger/journal.go` | `JournalEntry` de **64B exactos** `noscan`, Invariante 3, cierres parciales sin satoshis huérfanos y `AccruedFees`. | `heavy` | Sí | `PASSED` |
| **T16** | MB3: Ledger | `internal/engine/ledger/sampler.go` | `DrawdownTracker` $O(1)$ (24B: topado al `CashBalance` post-SL si hubo salida por SL) y Sampler MTM (`1h`, `6h`, `12h`, `1d`). | `cascade` | Sí | `PASSED` |
| **T17** | MB3: Ledger | `internal/engine/treasury/bnb.go` | `BNBConciliator` post-sweep: cursor monotónico `ASOF` en `BNBUSDT`, recarga consolidada en 1 división y fallback a `GrossFee` pre-BNBUSDT (2017). | `cascade` | Sí | `PASSED` |
| **T18** | MB4: Rules | `internal/engine/rules/rules.go` | DSL booleano Zero-Alloc (`CrossAbove`, `CrossBelow`, `GreaterThan`, `LessThan`, `And`, `Or`, `Not`, `AlwaysTrue`, `AlwaysFalse`) con `Or()`/`And()` vacíos seguros. | `cascade` | Sí | `PASSED` |
| **T19** | MB4: Exits | `internal/engine/exits/exits_trail.go` | Salidas de seguimiento (ROI sobre margen $\div L$, Fase 2 monotónica): Stop Loss fijo (tope 30%), Trailing Stop dinámico y Trinquete (*Ratchet*). | `heavy` | Sí | `PASSED` |
| **T20** | MB4: Exits | `internal/engine/exits/exits_staged.go` | Take Profit parcial (4 niveles sobre margen $\div L$, 4 reacciones, regla Anti-Dust `< lotSize`) y Escalera DCA con validación previa de no-liquidación. | `heavy` | Sí | `PASSED` |
| **T21** | MB5: Loop | `internal/engine/loop/loop_sizing.go` | `LoopConfig`, `SizingMode` (`% Caja Disponible` compuesto vs `Monto/Pct Fijo` sobre capital inicial + reparto DCA) y armado de órdenes. | `heavy` | Sí | `PASSED` |
| **T22** | MB5: Loop | `internal/engine/loop/loop.go` | Orquestador `TradingLoop` (`OnMinuteCandle` en 2 fases por minuto, prealocación proporcional, sincronización Multi-TF y `Run`). | `heavy` | Sí | `PASSED` |

> **Estado de Consolidación V3:** Las 26 micro-tareas están implementadas, documentadas con GoDoc V3 (`skill-go-docstrings` / `check_docstrings.py` = 0 faltantes), con los 12 paquetes de `./pkg/...` e `./internal/...` en verde y los benchmarks críticos (`WMAInto`, `BBandsInto`, `TradingLoop.OnMinuteCandle`) certificados en `0 allocs/op`. Pendiente de certificación externa: suite de paridad numérica contra `TA-Lib` (Python `0.8.1`) y paridad end-to-end contra el exploratorio de Python antes de iniciar Fase 3.
