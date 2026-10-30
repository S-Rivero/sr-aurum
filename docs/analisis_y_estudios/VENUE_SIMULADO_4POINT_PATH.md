# ANÁLISIS DE MICROESTRUCTURA DEL VENUE: RECORRIDO 4-POINT PATH Y ANATOMÍA DE LA VELA
**Evaluación de Resolución Intra-Vela, Datos Necesarios y Benchmarks de Optimización de Memoria**

---

> **Propósito del Documento:**  
> Registrar formalmente la lógica de resolución intra-vela (**4-Point Path**), analizar qué atributos de la vela (`Open, High, Low, Close, Volume, Timestamp`) son indispensables para el Venue y el Engine, y cuantificar la ganancia real de optimizar o recortar campos en la memoria caché.

---

## 1. El Recorrido Intra-Vela: "4-Point Path" vs. Modo Pesimista

En backtesting sobre velas consolidadas de 1 minuto, no se dispone del flujo de ticks tick-a-tick. Cuando una sola vela toca simultáneamente el precio de **Stop Loss (SL)** y de **Take Profit (TP)** (o una orden de entrada y un stop en la misma vela), surge el conflicto de precedencia temporal.

```
       [ Vela con Mechas Amplias ]
                  High
                   │  ▲  (¿Tocó Take Profit primero?)
            ┌──────┴──┴──────┐
            │                │
            │   Cuerpo       │
            │   de Vela      │
            │                │
            └──────┬──┬──────┘
                   │  ▼  (¿Tocó Stop Loss primero?)
                  Low
```

Para modelar esto de forma realista y sin auto-engaño estadístico, el Venue implementará dos modos:

### Modo A: Pesimista (Worst-Case Execution)
- Si en el intervalo de la vela el rango $[Low, High]$ cubre tanto el nivel de salida con ganancia como el de salida con pérdida, **el Venue asume siempre que se tocó primero el Stop Loss**.
- Es el modo estándar de auditoría para verificar que el edge de la estrategia no dependa de una supuesta "buena suerte" en las mechas.

### Modo B: 4-Point Path (Recorrido Clásico Sintético)
Modela la trayectoria de precios más probable según el carácter alcista o bajista de la vela:

1. **Vela Alcista ($Close \ge Open$):**  
   Se asume que la apertura buscó liquidez a la baja antes de iniciar el rally alcista:  
   $$\mathbf{Open} \longrightarrow \mathbf{Low} \longrightarrow \mathbf{High} \longrightarrow \mathbf{Close}$$
2. **Vela Bajista ($Close < Open$):**  
   Se asume que la apertura buscó liquidez al alza antes de la caída:  
   $$\mathbf{Open} \longrightarrow \mathbf{High} \longrightarrow \mathbf{Low} \longrightarrow \mathbf{Close}$$

#### Aplicación en el Venue
El evaluador de órdenes no mira el $Low$ y el $High$ a la vez, sino que evalúa las órdenes en reposo secuencialmente a través de esos **4 puntos temporales**:
- En vela alcista: evalúa si $Low$ activó el SL; si no lo activó, evalúa si $High$ tocó el TP; si no, cierra en $Close$.
- En vela bajista: evalúa si $High$ tocó el TP o activación; luego si $Low$ tocó el SL; si no, cierra en $Close$.

---

## 2. Re-evaluación: ¿Qué Atributos de la Vela Necesitan el Venue y el Engine?

Nos planteamos la duda:  
*Si el 4-Point Path solo usa $Open, High, Low, Close$ (4 floats/enteros), ¿tiene sentido que el struct `Candle` tenga también `Volume` y `Timestamp`? ¿O convendría un struct recortado?*

Revisemos la necesidad real de cada uno de los 6 campos:

| Campo | ¿Lo usa el Venue? | ¿Lo usa el Engine / Ledger? | Justificación Técnica de Necesidad |
| :--- | :---: | :---: | :--- |
| **Open** | **SÍ** | **SÍ** | Precios de ejecución de órdenes de mercado en la vela siguiente; inicio del 4-Point Path. |
| **High** | **SÍ** | **SÍ** | Verificación de Take Profit, límites de compra/venta y stops en corto. |
| **Low** | **SÍ** | **SÍ** | Verificación de Stop Loss, liquidación en largo y límites en caída. |
| **Close** | **SÍ** | **SÍ** | Fin del 4-Point Path; precio de **Mark-to-Market (MTM)** para la curva de equity en el Ledger. |
| **Timestamp** | **SÍ** | **SÍ** | **Crítico:** 1) Chequeo de eventos de **Funding Fee** (00:00, 08:00, 16:00 UTC). 2) Sincronización multi-timeframe (detectar cierre de vela de 1h). 3) Registro de timestamp en el `JournalEntry` del Ledger. |
| **Volume** | **Condicional** | **SÍ** | 1) Modelos de slippage basados en impacto de mercado. 2) Filtro de liquidez mínima (evitar llenar 1 BTC en una vela de 0.05 BTC de volumen). 3) Indicadores de volumen (Volume SMA, OBV, VWAP). |

---

## 3. Análisis de Rendimiento y Memoria Caché: ¿Struct de 32 bytes vs 48 bytes?

Evaluemos matemáticamente el impacto en el hardware si creáramos un struct reducido para el Venue:

- **Struct Reducido `PriceQuad` (solo OHLC):**  
  $$4 \text{ campos} \times 8 \text{ bytes} = \mathbf{32 \text{ bytes}}$$  
  En una línea de caché L1 de 64 bytes entran **exactamente 2 velas completas**.
- **Struct Completo `domain.Candle` (Timestamp, OHLCV):**  
  $$6 \text{ campos} \times 8 \text{ bytes} = \mathbf{48 \text{ bytes}}$$  
  En una línea de caché L1 entra **1 vela completa + 16 bytes de la siguiente**.

### ¿Cuánto pesa esto en memoria RAM?
Para un dataset masivo de **500.000 velas de 1 minuto** (casi 1 año continuo):
- A 32 bytes: $500.000 \times 32 = \mathbf{16 \text{ MB}}$.
- A 48 bytes: $500.000 \times 48 = \mathbf{24 \text{ MB}}$.

### El Veredicto del Hardware (L3 Cache):
1. **Ambos caben completamente en la Caché L3:** Cualquier procesador moderno (AMD Ryzen 7/9 o Intel Core i7/i9) dispone de entre **32 MB y 96 MB de caché L3**. Tanto 16 MB como 24 MB quedan residentes en silicio de alta velocidad tras la primera lectura.
2. **El costo oculto de tener structs separados:**  
   Si creamos un `PriceQuad` separado de `Candle`:
   - Debemos mantener dos slices paralelos o transformar `[]Candle` a `[]PriceQuad` en memoria.
   - Esa transformación consume ciclos de CPU y ancho de banda de memoria que superan con creces cualquier beneficio teórico de caché.
   - En el bucle principal, el motor necesita consultar el `Timestamp` para los fundings y el `Volume` para slippage; si estuvieran en arrays separados, obligaríamos a la CPU a hacer saltos de memoria entre punteros distintos (*cache misses adicionales*).

### Conclusión de Diseño:
> **Mantener el struct `domain.Candle` unificado de 48 bytes planos es la decisión arquitectónica superior.**  
> Proporciona todos los datos necesarios para Venue, Ledger y Engine en una única estructura contigua, eliminando duplicaciones de buffers y manteniendo el código simple, seguro y veloz.
