2. Repaso Exhaustivo de Todos los Tipos de Datos del Proyecto

Para diseñar la Fase 1 (Datos) sin quedarnos cortos ni tener que reescribir cosas cuando lleguemos al Venue o al Ledger, este es el mapa completo de tipos clasificados por capa:
```
┌────────────────────────────────────────────────────────────────────────┐
│ 1. PRIMITIVAS NUMÉRICAS Y DE TIEMPO (pkg/domain/types.go)             │
│ - Price     : int64 (escala 1e-8) -> Precios unitarios                 │
│ - Qty       : int64 (escala 1e-8) -> Cantidades y volúmenes de activo │
│ - Amount    : int64 (escala 1e-8) -> Dinero, saldo, margen, nocional   │
│ - Timestamp : int64 -> Milisegundos Unix UTC                           │
│ - Timeframe : string/enum ("1m", "5m", "15m", "1h", "4h", "1d")       │
│ - OrderID   : Struct opaco -> Identificador determinístico de orden    │
│ - TradeID   : Struct opaco -> Identificador único de ejecución         │
│ - Symbol    : Struct/string validado ASCII (ej. "BTCUSDT")             │
└───────────────────────────────────┬────────────────────────────────────┘
                                    │
┌───────────────────────────────────▼────────────────────────────────────┐
│ 2. DATOS DE MERCADO (Fase 1: pkg/domain & internal/storage)           │
│ - Candle: AoS de 48 bytes planos (Timestamp, Open, High, Low, Close, V)│
│ - CandleSeries: []Candle con extractores SoA (ClosesFloat(), etc.)     │
│ - Gap: Rango faltante [FromTs, ToTs) sin interpolar                    │
│ - FundingRateEvent: Timestamp, Symbol, Rate (eventos asíncronos 8h/4h) │
│ - TimeframeBucket: Reglas de anclaje a época y descarte de cola/cabeza │
│ - CandleReader / CandleRepository: Interfaces de acceso desacoplado    │
└───────────────────────────────────┬────────────────────────────────────┘
                                    │
┌───────────────────────────────────▼────────────────────────────────────┐
│ 3. INDICADORES Y SEÑALES (Fase 2: pkg/indicators & pkg/rules)          │
│ - Result: Values []float64, Offset int (Zero NaNs)                     │
│ - Signal: Enum/bool (Neutral, Long, Short)                             │
│ - RuleNode / IndicatorRule: Árbol de condiciones lógicas con Singletons│
│ - PipelineReqs: Mapa de indicadores requeridos y cálculo de warmup     │
└───────────────────────────────────┬────────────────────────────────────┘
                                    │
┌───────────────────────────────────▼────────────────────────────────────┐
│ 4. VENUE Y MICROESTRUCTURA (Fase 2/4: internal/venue)                  │
│ - Side: Enum (Buy, Sell / Long, Short)                                 │
│ - OrderType: Enum (Market, Limit, StopMarket, StopLossLimit)           │
│ - OrderIntent: Orden emitida por la estrategia                         │
│ - FillEvent / ExecutionReport: Fill real con Fee, Slippage y Timestamp │
│ - InstrumentSpecs: TickSize, StepSize, MinNotional, MaintMarginRate    │
│ - FillMode: Enum (Optimistic, Pessimistic, FourPoint)                  │
└───────────────────────────────────┬────────────────────────────────────┘
                                    │
┌───────────────────────────────────▼────────────────────────────────────┐
│ 5. LEDGER CONTABLE (Fase 2/5: internal/ledger)                         │
│ - EventKind: Enum (Deposit, Withdrawal, OrderFill, Fee, Funding)       │
│ - JournalEntry: Entrada append-only inmutable del libro mayor          │
│ - Position: Qty, EntryPrice, Margin, UnrealizedPnL, LiquidationPrice   │
│ - AccountState: Snapshot (Cash, LockedMargin, RealizedPnL, Equity MTM) │
└───────────────────────────────────┬────────────────────────────────────┘
                                    │
┌───────────────────────────────────▼────────────────────────────────────┐
│ 6. MOTOR Y OPTIMIZACIÓN (Fase 2/3: internal/engine & internal/sweeper) │
│ - Clock: Interfaz (HistoricalClock en test, WallClock en vivo)         │
│ - ExitType: Catálogo de salidas combinables (Stop, TP, Trailing, Regla)│
│ - StrategyParams: Tupla de hiperparámetros para la grilla              │
│ - Metrics: CAGR, MaxDrawdown, Sharpe, Sortino, WinRate, Deflactor      │
│ - PlateauMatrix: Evaluación de estabilidad en vecindades de parámetros │
└────────────────────────────────────────────────────────────────────────┘
```