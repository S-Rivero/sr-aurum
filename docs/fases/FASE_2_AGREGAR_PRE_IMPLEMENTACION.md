# FASE 2 — AGREGAR PRE-IMPLEMENTACIÓN (NOTAS CRÍTICAS DE DISEÑO)
**Componentes de Optimización y Decisiones Técnicas Pendientes para el Motor de Backtest**

---

> **Propósito:**  
> Este documento registra requerimientos técnicos, patrones de optimización de hardware y decisiones de diseño acordadas durante la auditoría de Fase 1 para ser incorporadas formalmente en el diseño e implementación de la **Fase 2: Motor de Backtest Core**.

---

## 1. Resolución Rápida de Salidas OCO Intra-Vela en 1 Ciclo (`SimVenue.EvaluatePositionExits`)

### Contexto y Problemática
En 5 años de datos existen **2.629.440 velas de 1 minuto** por símbolo.
En el **99,9% de los minutos**, o bien no hay una posición abierta o bien las mechas (`Low` / `High`) no alcanzaron ni el nivel de Stop Loss (`STOP_MARKET` Taker) ni el de Take Profit (`LIMIT` Maker).
Además, un filtro ingenuo de rango como `order.Price < c.Low || order.Price > c.High` **fallaría ante Gaps de apertura** (Acuerdo D-F2.4), ya que si el mercado abre directamente más allá del Stop Loss, toda la vela cotiza fuera del nivel de Stop.

### Solución Arquitectónica (Banderas Directas de Semiespacio en 1 Ciclo + Barrera de Liquidación — Long & Short)
En lugar de un filtro separado seguido de un bucle de 4 segmentos, `EvaluatePositionExits` unifica el descarte rápido, la prioridad de liquidación aislada (`LiqPrice`), el chequeo de Gap en `Open` ($t_0$), el toque simple y el desempate intra-vela (4-Point Path vs Modo Pesimista) en código plano libre de números mágicos:

```go
// EvaluatePositionExits evalúa en O(1) si la vela de 1m disparó Liquidación (Perp),
// Stop Loss (StopMarket Taker) o Take Profit (Limit Maker). Soporta Long y Short,
// Gaps de apertura (D-F2.4), Modo 4-Point Path y Modo Pesimista (D-F2.2).
func (v *SimVenue) EvaluatePositionExits(c domain.Candle, pos Position) ExitResolution {
	if !pos.IsOpen {
		return ExitNone
	}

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

	// 1. FAST-PATH (99.9% de los minutos): Ningún nivel fue alcanzado en esta vela de 1m.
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
			return v.fillTakeProfitLimit(c.Open) // Gap alcista sobre TP -> llena al Open (Maker, 0 Slippage)
		}
	} else { // domain.SideShort
		if hitSL && c.Open >= stopBarrier {
			return v.resolveStopOrLiq(c.Open, pos, isLiqBarrier) // Gap alcista sobre SL Short -> Open + Slippage (o Liq)
		}
		if hitTP && c.Open <= pos.TPPrice {
			return v.fillTakeProfitLimit(c.Open) // Gap bajista sobre TP Short -> llena al Open (Maker, 0 Slippage)
		}
	}

	// 3. CASO ESTÁNDAR (99% de los cierres reales): Solo se tocó uno de los dos niveles en el minuto.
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

### Impacto Medido
- En el 99,9% de los minutos ejecuta únicamente 2 comparaciones de registro (`hitSL`, `hitTP`) y retorna de inmediato.
- El chequeo de Gap en `Open` solo corre cuando `hitSL || hitTP` es verdadero, ahorrando >5 millones de comparaciones en 5 años.
- Garantiza que ningún Gap de apertura quede sin ejecutar.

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

1. **Riesgo y Métricas Extremas en Tiempo Real ($O(1)$ RAM — 24 bytes):**  
   ¿Cómo funciona este acumulador escalar?
   En lugar de guardar en un array gigante el equity de cada minuto ($2.629.440$ puntos), el motor mantiene **tres variables enteras simples** en memoria (en monto absoluto y porcentaje relativo en escala $10^{-8}$):
   ```go
   type DrawdownTracker struct {
       peakEquity     domain.Amount // 8 bytes: El punto más alto de dinero alcanzado hasta ahora
       maxDrawdown    domain.Amount // 8 bytes: La mayor caída en dólares registrada desde un peak
       maxDrawdownPct domain.Rate   // 8 bytes: La mayor caída porcentual (1e-8) registrada desde un peak
   }

   // Se ejecuta en cada vela de 1m dentro del TradingLoop evaluando el extremo adverso de la mecha:
   func (d *DrawdownTracker) Update(currentEquity domain.Amount) {
       if currentEquity > d.peakEquity {
           d.peakEquity = currentEquity
           return
       }
       if d.peakEquity <= 0 {
           return
       }
       drawdown := d.peakEquity.Sub(currentEquity)
       if drawdown > d.maxDrawdown {
           d.maxDrawdown = drawdown
       }
       ddPct := domain.Rate(domain.MulDiv(drawdown.Raw(), domain.Scale, d.peakEquity.Raw()))
       if ddPct > d.maxDrawdownPct {
           d.maxDrawdownPct = ddPct
       }
   }
   ```
   *Explicación clara y Regla de Tope Post-SL:*  
   Solo necesitamos **24 bytes** de memoria (tres enteros de 8 bytes). En cada vela de 1m, evaluando contra el extremo adverso de la mecha (`Low` en Long, `High` en Short), si el patrimonio sube a un nuevo récord se actualiza `peakEquity`. Si cae, se actualizan tanto la caída máxima en dólares (`maxDrawdown`) como la caída máxima porcentual (`maxDrawdownPct`). **Importante:** Si durante el minuto $t$ la posición se cerró por Stop Loss o Liquidación, el peor equity del minuto $t$ queda topado al `CashBalance` posterior a la ejecución del SL (jamás se evalúa el resto de la mecha `c.Low`/`c.High` ocurrido cuando la posición ya estaba cerrada).

2. **Curva Gráfica para Reportes:**  
   - **Resolución por Defecto: 1 Hora (350 KB)** para análisis detallado y visualización de gráficos.  
   - **Resolución Ligera: 1 Día (14,6 KB)** para optimizaciones masivas en Fase 3 (Sweeper de 1.000 combinaciones).
   - El intervalo será parametrizable mediante un enumerado de configuración: `EquitySampleInterval: Interval1h | Interval6h | Interval12h | Interval1d`.

---

## 3. Aislamiento Estricto de Carteras por Estrategia (Zero-Contention)

### Regla Arquitectónica Fundamental
Cada estrategia cuenta con su propia **cartera / ledger completamente independiente y aislado**:
- **Prohibido compartir balance de caja:** Una estrategia jamás comparte capital ni margen con otra estrategia.
- **Sin interferencia ni bloqueos:** No existe sincronización entre estrategias ajenas. Cada estrategia gestiona sus posiciones y su contabilidad en su propio espacio de memoria sin mutexes ni colisiones.
- **Paralelismo Puro en Sweeps (Fase 3):** Esta independencia garantiza que múltiples estrategias o variaciones de parámetros se ejecuten de manera perfectamente paralela (*Embarrassingly Parallel*) en los núcleos del procesador, sin compartir estado mutable.

---

## 4. Checklist Pre-Implementación de Fase 2

- [x] Incorporar `EvaluatePositionExits(c, pos)` con prioridad de `LiqPrice`, banderas directas de semiespacio (`hitSL`, `hitTP`) y soporte de Gaps de apertura en `SimVenue`.
- [x] Anclar `nextCloseTs[i]` al `CloseTime` de la próxima vela real en `FrameCache` (`tfCandles[closedBarIdx[i]+1].CloseTime`) para eliminar desfasajes y *Look-Ahead* en huecos de $\ge 1$ vela.
- [x] Implementar `JournalEntry` de **64 bytes exactos** (1 línea de caché L1 `noscan` con `LockedMargin`), cascada de Funding `AvailableBalance -> LockedMargin` y liberación proporcional de margen sin satoshis huérfanos en cierres parciales.
- [x] Implementar la separación entre acumulador escalar de Max Drawdown ($O(1)$, 24 bytes con tope al `CashBalance` post-SL) y el sampler discreto de Curva de Equity (`1h`, `6h`, `12h`, `1d`).
- [x] Implementar la máquina de estados intra-minuto en 2 fases para salidas combinables (Fase 1: ejecución con niveles de $t-1$ y regla Anti-Dust `< lotSize`; Fase 2: actualización monotónica Ratchet/Trail/BE para $t+1$).
- [x] Prohibir números mágicos (*No Magic Numbers*): usar constantes con nombre (`domain.MinuteInMs`, `domain.BpsScale`, `tf.DurationMs()`).
- [x] Verificar que todo cálculo de margen, nocional y slippage invoque estrictamente `MulDiv` / `MulDivCeil` con aritmética de 128 bits (`bits.Mul64` / `bits.Div64`) y cuantización direccional post-slippage (`QuantizeCeil` / `QuantizeFloor`).
