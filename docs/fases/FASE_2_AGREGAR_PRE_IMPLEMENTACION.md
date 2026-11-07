# FASE 2 — AGREGAR PRE-IMPLEMENTACIÓN (NOTAS CRÍTICAS DE DISEÑO)
**Componentes de Optimización y Decisiones Técnicas Pendientes para el Motor de Backtest**

---

> **Propósito:**  
> Este documento registra requerimientos técnicos, patrones de optimización de hardware y decisiones de diseño acordadas durante la auditoría de Fase 1 para ser incorporadas formalmente en el diseño e implementación de la **Fase 2: Motor de Backtest Core**.

---

## 1. Filtro Rápido de Mechas para el 4-Point Path (`SimVenue`)

### Contexto y Problemática
En 5 años de datos existen **2.629.440 velas de 1 minuto** por símbolo.
El recorrido sintético intra-vela **4-Point Path** (`Open -> Low -> High -> Close` en alcistas o `Open -> High -> Low -> Close` en bajistas) simula la trayectoria del precio dentro de cada vela para evaluar de forma determinista la precedencia de ejecución cuando hay órdenes en reposo (Stop Loss y Take Profit).

Sin embargo, en el **99% de las velas**, la estrategia se encuentra esperando una señal (sin posición abierta) o los precios de Stop Loss / Take Profit se encuentran lejos de los extremos que alcanzó el mercado en ese minuto particular. Evaluar ciegamente el recorrido intra-vela en cada vela desperdiciaría decenas de millones de ciclos de CPU.

### Solución Arquitectónica (Descarte en 1 Ciclo de CPU)
El método de evaluación de órdenes del `SimVenue` debe estructurarse obligatoriamente con dos compuertas de descarte $O(1)$:

```go
// ProcessCandleOrders evalúa órdenes en reposo con filtro de hardware ultra-rápido.
func (v *SimVenue) ProcessCandleOrders(c domain.Candle, pendingOrders []Order) {
    // Compuerta 1: Si no hay órdenes pendientes en reposo, retorno inmediato (0 ciclos)
    if len(pendingOrders) == 0 {
        return
    }

    for i := range pendingOrders {
        order := &pendingOrders[i]

        // Compuerta 2: Si el precio objetivo no está dentro del rango extremo [Low, High],
        // es físicamente imposible que haya sido tocado en este minuto.
        if order.Price < c.Low || order.Price > c.High {
            continue // Descarte en 1 sola comparación de enteros en registro de CPU
        }

        // SOLO si el precio cayó dentro del rango [Low, High], se activa la simulación
        // de microestructura intra-vela (4-Point Path o Modo Pesimista).
        v.executeIntraCandleResolution(c, order)
    }
}
```

### Impacto Medido
- Reduce las llamadas a la lógica de microestructura de ~2,6 millones a únicamente las velas donde hubo una salida real (~500 a 2.000 veces en 5 años).
- Ahorro de tiempo estimado: **> 95% del tiempo de CPU en el módulo de Venue**.

---

## 2. Evaluación de Resolución Óptima para la Curva de Equity (`Mark-to-Market`)

### Contexto y Problemática
Para evaluar el rendimiento de una estrategia, el `Ledger` debe computar la evolución del patrimonio neto:
$$\text{Equity} = \text{Caja Disponible} + \text{Margen Bloqueado} + \text{PnL No Realizado (MTM)}$$

El almacenamiento de este historial (la curva de balance) debe balancear dos fuerzas opuestas:
1. **Fidelidad máxima:** No perder el peor drawdown intradía por falta de granularidad temporal.
2. **Eficiencia de memoria:** No saturar la RAM con millones de puntos idénticos cuando la posición está flat o quieta.

### Evaluación de Resoluciones Temporales (5 Años)

| Resolución | Puntos por Simulación | Huella en RAM (`int64`) | Pros | Contras |
| :--- | :---: | :---: | :--- | :--- |
| **1 Minuto (Crudo)** | 2.629.440 | **21,04 MB** | Resolución milimétrica. | Ruido masivo; satura la memoria en sweeps paralelos; ninguna UI gráfica procesa 2,6M de puntos. |
| **1 Hora** | 43.824 | **350 KB** | Captura drawdowns intra-diarios y sesiones de volatilidad (apertura NY, Londres). | 60 veces más liviano que 1m. |
| **6 Horas / 12 Horas** | 7.304 / 3.652 | **58 KB / 29 KB** | Muy compacto. Bueno para swing trading largo. | Puede subestimar un "flash crash" de 15 minutos en el cálculo de drawdown. |
| **1 Día (Estándar)** | 1.826 | **14,6 KB** | Estándar institucional de la industria (cálculo de Sharpe, Sortino, Calmar diario). | No refleja drawdowns que ocurrieron y se recuperaron en el mismo día. |
| **Trade-by-Trade (Por Operación)** | ~500 a 2.000 | **< 16 KB** | Tamaño exacto proporcional a la actividad real. | No muestra las fluctuaciones de balance mientras la posición estuvo abierta. |

### Veredicto y Diseño Híbrido Recomendado

Se implementará un enfoque de **Doble Responsabilidad**:

1. **Riesgo y Métricas Extremas en Tiempo Real ($O(1)$ RAM — 16 bytes):**  
   ¿Cómo funciona este acumulador escalar?
   En lugar de guardar en un array gigante el equity de cada minuto ($2.629.440$ puntos), el motor mantiene solo **dos variables enteras simples** en memoria:
   ```go
   type DrawdownTracker struct {
       peakEquity  Amount // 8 bytes: El punto más alto de dinero alcanzado hasta ahora
       maxDrawdown Amount // 8 bytes: La mayor caída (pérdida máxima) registrada desde el peak
   }

   // Se ejecuta en cada vela de 1m dentro del TradingLoop:
   func (d *DrawdownTracker) Update(currentEquity Amount) {
       if currentEquity > d.peakEquity {
           d.peakEquity = currentEquity
       }
       drawdown := d.peakEquity - currentEquity
       if drawdown > d.maxDrawdown {
           d.maxDrawdown = drawdown
       }
   }
   ```
   *Explicación clara:*  
   Solo necesitamos **16 bytes** de memoria (dos enteros de 8 bytes). En cada vela de 1m, si el dinero sube a un nuevo récord, se actualiza `peakEquity`. Si cae, se calcula la distancia contra ese pico. Si la caída actual supera al récord previo de caída, se actualiza `maxDrawdown`.  
   Al terminar la corrida de 5 años, `d.maxDrawdown` tiene el peor drawdown exacto al satoshi que sufrió la cuenta en cualquier minuto de la historia, habiendo consumido exactamente **cero megabytes de arrays**.

2. **Curva Gráfica para Reportes:**  
   - **Resolución por Defecto: 1 Hora (350 KB)** para análisis detallado y visualización de gráficos.  
   - **Resolución Ligera: 1 Día (14,6 KB)** para optimizaciones masivas en Fase 3 (Sweeper de 1.000 combinaciones).
   - El intervalo será parametrizable mediante un enumerado de configuración: `EquitySampleInterval: Interval1h | Interval1d | IntervalTradeOnly`.

---

## 3. Aislamiento Estricto de Carteras por Estrategia (Zero-Contention)

### Regla Arquitectónica Fundamental
Cada estrategia cuenta con su propia **cartera / ledger completamente independiente y aislado**:
- **Prohibido compartir balance de caja:** Una estrategia jamás comparte capital ni margen con otra estrategia.
- **Sin interferencia ni bloqueos:** No existe sincronización entre estrategias ajenas. Cada estrategia gestiona sus posiciones y su contabilidad en su propio espacio de memoria sin mutexes ni colisiones.
- **Paralelismo Puro en Sweeps (Fase 3):** Esta independencia garantiza que múltiples estrategias o variaciones de parámetros se ejecuten de manera perfectamente paralela (*Embarrassingly Parallel*) en los núcleos del procesador, sin compartir estado mutable.

---

## 4. Checklist Pre-Implementación de Fase 2

- [ ] Incorporar el filtro de descarte de 1 ciclo (`Price < Low || Price > High`) en `SimVenue`.
- [ ] Implementar la separación entre acumulador escalar de Max Drawdown ($O(1)$) y el sampler discreto de Curva de Equity (1h/1d).
- [ ] Asegurar el aislamiento estricto de carteras e instancias contables (`Ledger`) por estrategia.
- [ ] Verificar que todo cálculo de margen y nocional invoque estrictamente `price.Mul(qty)` con aritmética de 128 bits (`bits.Mul64`).
