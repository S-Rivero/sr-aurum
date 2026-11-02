---
name: skill-generate-test-candles
description: >-
  Generador determinista de series de velas sintéticas (1m) y datos de mercado falsos con anomalías controladas para testing.
  Construye fixtures con huecos programados, saltos de fin de semana, anomalías de timestamp y colas incompletas
  para validar el Invariante 1 (sin look-ahead) y el Invariante 6 (paridad de centavo contra Binance).
---

# `skill-generate-test-candles` — Generador de Velas Sintéticas y Trampas de Test

> **Invariantes Relacionados:**
> - **Invariante 1 (Sin Look-Ahead Bias):** Descarta de forma estricta velas de cola en formación (`Open Tail Drop`) y cabezas desalineadas (`Partial Head Drop`).
> - **Invariante 2 (Aritmética Entera Exacta):** Precios y volúmenes generados con escala fija de $10^{-8}$.
> - **Invariante 6 (Zero Tracking Error vs Binance):** Reglas idénticas de resampleo y alineación horaria.

---

## 1. ¿Cuándo se utiliza esta Skill?
* **Momento:** Al diseñar los tests unitarios (`_test.go`) de cualquier componente que procese series temporales (resampling, detección de gaps, cálculo de indicadores técnicos, motor de backtest).
* **Frecuencia:** Frecuente (15 a 20 veces a lo largo del desarrollo).
* **Problema que previene:** Evita depender de descargar gigabytes de datos reales de Binance o exchanges para correr tests rápidos; produce series compactas de ~5 KB que se ejecutan en microsegundos (`0.00s`) con casos de borde deterministas.

---

## 2. Trampas y Escenarios Clave a Inyectar

Al generar datos de prueba, la skill provee generadores para estos 5 patrones críticos:

1. **Serie Continua Perfecta (Happy Path):**
   - $N$ velas consecutivas cada 60.000 ms (`TF1m`).
   - Verifica que el resampleo a 5m, 1h o 1d coincida exactamente con la fórmula matemática de OHLCV.
2. **Hueco Intermedio (Gap In-Flight):**
   - Salto de $K$ minutos entre velas (ej. desconexión de red o mantenimiento de exchange).
   - Verifica si `FindGaps` lo reporta como `Gap{StartMs, EndMs, Missing}` exacto.
3. **Cabeza Desalineada (Partial Head Drop — Decisión D5):**
   - La primera vela no comienza en el múltiplo exacto del timeframe superior (ej. empieza a las 10:03 para un timeframe de 5m o 1h).
   - Verifica que el primer bucket incompleto sea descartado y no contamine la media.
4. **Cola en Formación (Open Tail Drop — Invariante 1):**
   - La última vela del período no completa la vela superior (ej. sólo hay 3 minutos acumulados para una vela de 5m).
   - Verifica que no se emita una vela incompleta hacia el motor de trading (eliminando look-ahead bias).
5. **Vela de Volumen Anómalo (Overflow Guard):**
   - Velas donde la acumulación de volumen supera `math.MaxInt64` para verificar que salte `ErrVolumeOverflow` sin causar panic.

---

## 3. Patrón Canónico del Generador en Go (`_test.go`)

Para usar en los tests, se utiliza la siguiente función constructora compacta:

```go
func generateSynthetic1m(baseTsMs int64, count int, stepMs int64, skipIndices map[int]bool) []domain.Candle {
    candles := make([]domain.Candle, 0, count)
    currentTs := baseTsMs

    for i := 0; i < count; i++ {
        if !skipIndices[i] {
            candles = append(candles, domain.Candle{
                Timestamp: currentTs,
                Open:      domain.NewPrice(100.0 + float64(i%10)),
                High:      domain.NewPrice(105.0 + float64(i%10)),
                Low:       domain.NewPrice(98.0 + float64(i%10)),
                Close:     domain.NewPrice(102.0 + float64(i%10)),
                Volume:    domain.NewQty(1.5),
            })
        }
        currentTs += stepMs
    }
    return candles
}
```

### Ejemplo de Test Unitario que usa esta Skill:
```go
func TestResampleWithGaps(t *testing.T) {
    baseTs := int64(1700000000000) // timestamp alineado a 1h
    // Fabricamos 60 velas de 1m, pero con hueco entre minuto 20 y 25
    gaps := map[int]bool{20: true, 21: true, 22: true, 23: true, 24: true}
    candles := generateSynthetic1m(baseTs, 60, 60000, gaps)

    // Ejecutar lógica bajo prueba
    resampled, err := storage.Resample(candles, domain.TF1h)
    // Aserciones deterministas...
}
```
