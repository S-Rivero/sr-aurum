# ANÁLISIS SISTÉMICO: IMPACTO DE VENUE Y LEDGER EN EL MODELO DE DATOS
**Auditoría Preventiva de Requisitos Ocultos antes de la Implementación en Go 1.23**

---

> **Aviso de Arquitectura:**  
> Este documento registra el análisis sistémico de extremo a extremo realizado antes de congelar las estructuras de datos de la Fase 1. El objetivo fue identificar restricciones del **Simulated Venue** y del **Ledger Contable** que pudieran entrar en conflicto con el modelo híbrido (AoS / SoA) o con la representación numérica del dinero.

---

## 1. El Ciclo de Vida Completo de un Trade

Para asegurar que ninguna capa asuma estructuras incompatibles con la siguiente, se mapeó el flujo secuencial en cada tick de tiempo $t$:

```
[ Store de Datos: SQLite / Memory ]
                │
                ▼
1. ALINEACIÓN TEMPORAL (Clock & Multi-Timeframe)
   - ¿Qué velas cerraron en t? (Cierre de 1m sincronizado con cierre de 1h/4h).
   - ¿Hay evento de Funding en este milisegundo exacto de la API de Binance?
                │
                ▼
2. PIPELINE DE INDICADORES (Matemática Pura)
   - Extrae series de precios necesarias (Closes, Highs, Lows).
   - Calcula SMA, EMA, RSI, ATR, MACD.
   - Devuelve buffers continuos válidos sin NaNs (`Result{ Values, Offset }`).
                │
                ▼
3. ÁRBOL DE REGLAS Y DECISIÓN (Estrategia)
   - Evalúa condiciones lógicas (ej: Close > EMA_200 AND RSI < 30).
   - Consulta estado contable actual: ¿Estamos Flat? ¿Long? ¿Margen libre?
   - Si hay señal: emite una Intención de Orden (`OrderIntent`).
                │
                ▼
4. SIMULATED VENUE (Microestructura y Ejecución)
   - Recibe la orden (Market, Limit, Stop).
   - Cuantización por instrumento: `LotSize`, `TickSize`, `MinNotional`.
   - Simulación de Fill: Slippage, comisiones maker/taker.
   - Evaluación de órdenes en reposo (Stop Loss / Take Profit) contra mechas de resolución.
   - Genera un Reporte de Ejecución (`FillEvent`).
                │
                ▼
5. LEDGER CONTABLE (El Libro Mayor)
   - Recibe el `FillEvent`.
   - Modifica caja (`Cash`), actualiza posición (`Position`), bloquea/libera margen.
   - Debita comisiones y funding fees devengados.
   - Mark-to-Market (MTM) de la posición contra el precio actual de la vela.
   - Verifica la Invariante Contable Exacta en cada evento.
```

---

## 2. Requisitos Ocultos del Simulated Venue

### A. Vela de Estrategia vs. Vela de Resolución (Sub-Candle Resolution)
- **Problema:** Una estrategia puede decidir compras/ventas en velas de 1 hora o 4 horas. Si solo se guardara la serie resampleada en SoA de 1h, las órdenes de Stop Loss o Take Profit en reposo solo se evaluarían cada 60 minutos. En la realidad, un crash de mercado te liquida a los 5 minutos de abrir la vela.
- **Requisito del Venue:** El Venue necesita evaluar las órdenes pendientes contra las velas de **1 minuto** que forman esa hora.
- **Impacto en los datos:** El sistema debe conservar en memoria el slice de 1m en AoS (`[]domain.Candle`) para que el Venue pueda recorrer los 60 minutos con acceso ultra-rápido a toda la vela.

### B. El Dilema de la Mecha (Fills Optimistas vs. Pesimistas)
- **Problema:** Cuando una vela de 1m tiene una mecha violenta que toca tanto el Stop Loss como el Take Profit, el OHLC estático no dice qué ocurrió primero.
- **Requisito del Venue:** Debe soportar dos modos:
  1. *Pesimista:* Prioriza el Stop Loss (asume el peor escenario).
  2. *Optimista / 4-Point Path:* Asume un recorrido intra-vela (`Open -> Low -> High -> Close` para velas alcistas o `Open -> High -> Low -> Close` para bajistas).
- **Impacto en los datos:** El Venue consulta `Open, High, Low, Close` al mismo tiempo. Aquí AoS es inmensamente superior a SoA.

### C. Cuantización de Instrumentos
- **Problema:** Binance rechaza órdenes si el precio no es múltiplo de `tickSize` o la cantidad no es múltiplo de `stepSize`.
- **Requisito del Venue:** Cuantizar cantidades y precios antes de emitir cualquier fill. Con enteros fijos $10^{-8}$, la cuantización se reduce a operaciones de residuo entero sin problemas de precisión flotante.

### D. Eventos Asíncronos de Funding (Perpetuos)
- **Problema:** El funding no ocurre por "velas", sino por timestamps exactos de exchange (habitualmente cada 8h, pero variable a 4h o 1h según volatilidad).
- **Requisito del Venue:** El motor de despacho temporal debe intercalar eventos de funding independientes de la grilla de velas.

---

## 3. Requisitos Ocultos del Ledger Contable

### A. Event Sourcing (El Diario Append-Only)
- **Problema:** Modificar variables globales de saldo en memoria destruye la auditabilidad y hace imposible la reconciliación exacta con Binance.
- **Requisito del Ledger:** Cada cambio patrimonial se anota como un evento inmutable (`Deposit`, `Fill`, `Fee`, `Funding`). El balance actual es una proyección determinista del historial.

### B. Prevención de Desborde Entero (Integer Overflow con 128 Bits)
- **Problema:** En escala $10^{-8}$, un `int64` soporta hasta $\approx 9.22 \times 10^{10}$ unidades. Sin embargo, al multiplicar **Precio $\times$ Cantidad** para obtener el Nocional:
  $$\text{Precio (BTC)} \times \text{Cantidad} = (70.000 \times 10^8) \times (2 \times 10^8) = 1.4 \times 10^{21} > 2^{63}-1$$
  Esta multiplicación **desborda el `int64` dando un valor negativo y quebrando la cuenta**.
- **Solución Obligatoria:** Toda multiplicación monetaria intermedia debe ejecutarse en **128 bits** mediante el paquete estándar `math/bits` (`bits.Mul64` y `bits.Div64`). Cero allocations en heap y resolución en 2 ciclos de CPU.

### C. Mark-to-Market (MTM) y Equity Curve
- **Requisito del Ledger:** En cada vela, el Ledger debe computar el valor de liquidación hipotético ($\text{Equity} = \text{Cash} + \text{UnrealizedPnL}$) utilizando el precio de cierre exacto en entero.

---

## 4. El Veredicto sobre el Modelo Híbrido (AoS / SoA)

Este análisis sistémico confirma y blinda el modelo:

```
                            [ BASE DE DATOS / BINANCE ]
                                         │
                                         ▼
                     [ AoS: []Candle (1m exacto, int64) ]
                               (Memoria Raíz)
                                         │
         ┌───────────────────────────────┼───────────────────────────────┐
         │                               │                               │
         ▼                               ▼                               ▼
[ Extractor SoA ]            [ Simulated Venue ]               [ Ledger Contable ]
Solo para Indicadores        Usa []Candle (1m)                 Usa int64 (Fixed-Point)
- Closes []float64           - Resuelve SL/TP                  - Aplica Fills
- Highs  []float64           - Mechas High/Low                 - MTM con Close exacto
- Lows   []float64           - Fills en Open siguiente         - Cero floats
```

1. **SoA queda estrictamente confinado al cálculo de indicadores.**
2. **AoS es la estructura troncal del sistema**, alimentando tanto al Venue (resolución de órdenes) como al Ledger (precios exactos para MTM).

---

## 5. Matriz de Puntos Ciegos Prevenidos

| Punto Ciego Evitado | Consecuencia si no se detectaba | Decisión Arquitectónica Tomada |
| :--- | :--- | :--- |
| **Pérdida de resolución de 1m** | Resamplear a 1h descartando 1m impediría stops intra-vela realistas. | **El store conserva el 1m en AoS.** El Venue usa 1m para evaluar órdenes mientras los indicadores usan 1h. |
| **Overflow en multiplicación** | Multiplicar Precio por Cantidad desbordaría `int64` en activos de alto precio. | **Uso obligatorio de aritmética de 128 bits (`bits.Mul64`)** en el paquete `domain`. |
| **NaNs en el Ledger** | Un indicador devolviendo `math.NaN` en warmup corrompería el dimensionamiento de posición. | **Contrato `Result{ Values, Offset }`**: cero floats indefinidos en el sistema. |
| **Inconsistencia de Funding** | Tratar el funding como una columna de vela en vez de como un evento temporal asíncrono. | **Diseño del Clock como despachador de eventos** (Velas + Timestamps de funding). |

---

## 6. Registro de Decisiones Aceptadas

- [x] **Aceptado:** Modelo Híbrido (AoS troncal en `[]Candle`, SoA efímero para indicadores univariables).
- [x] **Aceptado:** Vela de resolución en 1m para el Simulated Venue independiente del timeframe de la regla.
- [x] **Aceptado:** Aritmética de dinero en enteros fijos ($10^{-8}$) con operaciones intermedias de 128 bits (`MulDiv`).
- [x] **Aceptado:** Centralización de tipos de dominio en `engine/pkg/domain/types.go` con encapsulamiento estricto de operaciones (Newtype pattern).
