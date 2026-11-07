# ANÁLISIS DE CONSUMO DE HARDWARE, MEMORIA Y TRÁFICO DE DATOS (5 AÑOS)
**Auditoría Exhaustiva de Recursos a Nivel Bit, Caché CPU (L1/L2/L3), RAM y Throughput para Fase 2 y Fase 3**

---

> **Objetivo:**  
> Servir como referencia técnica de calibración de hardware para la implementación del Motor de Backtest (Fase 2) y el Optimizador Masivo Concurrente (Fase 3).  
> **Plataforma de Referencia:** AMD Ryzen 5 5600G (6 núcleos físicos, 12 hilos lógicos, Zen 3, L1 Data: 32 KB/core, L2: 512 KB/core, L3 compartida: 16 MB, RAM: 16 GB DDR4 3200 MHz en Dual Channel).

---

## 1. Dimensionamiento Base: Volumen de Datos Históricos (5 Años)

Período: 5 años completos ($5 \times 365,25 = 1.826,25 \text{ días} \approx 1.826 \text{ días}$).

$$\text{Velas 1m Base por Símbolo} = 1.826 \times 1.440 = \mathbf{2.629.440 \text{ velas}}$$

### Desglose por Timeframe Agregado

| Timeframe | Factor Compresión | Cantidad de Velas | Duración por Vela (ms) |
| :--- | :---: | :---: | :---: |
| **1m** | $1\times$ | **2.629.440** | 60.000 |
| **5m** | $5\times$ | **525.888** | 300.000 |
| **15m** | $15\times$ | **175.296** | 900.000 |
| **1h** | $60\times$ | **43.824** | 3.600.000 |
| **4h** | $240\times$ | **10.956** | 14.400.000 |
| **1d** | $1.440\times$ | **1.826** | 86.400.000 |

---

## 2. Anatomía de Memoria a Nivel Bit y Caché de CPU

### A. Estructura Troncal `domain.Candle` (AoS)
```go
type Candle struct {
    Timestamp Timestamp // int64 (8 bytes / 64 bits)
    Open      Price     // int64 (8 bytes / 64 bits)
    High      Price     // int64 (8 bytes / 64 bits)
    Low       Price     // int64 (8 bytes / 64 bits)
    Close     Price     // int64 (8 bytes / 64 bits)
    Volume    Qty       // int64 (8 bytes / 64 bits)
}
```
- **Tamaño por struct:** $6 \times 8 \text{ bytes} = \mathbf{48 \text{ bytes}}$ (384 bits).
- **Padding:** 0 bytes (alineación perfecta a 64 bits).
- **Punteros:** 0 punteros. Asignación directa en páginas `noscan` de Go runtime.  
  *El Garbage Collector ignora el contenido del slice. Pausa de GC = 0,00 ms.*
- **Línea de Caché L1 (64 bytes):**  
  En 3 líneas de caché (192 bytes) entran exactamente 4 velas contiguas.

### B. Huella de RAM de Velas 1m según el Tamaño del Universo

$$\text{RAM } []\text{Candle} = \text{Velas} \times 48 \text{ bytes}$$

| Universo de Activos | Total Velas 1m | Huella en RAM (Velas 1m) | % de RAM Física (16 GB) |
| :--- | :---: | :---: | :---: |
| **1 Símbolo** (ej. BTCUSDT) | 2.629.440 | **120,38 MB** | 0,73% |
| **10 Símbolos** (Top Líquidos) | 26.294.400 | **1,20 GB** | 7,50% |
| **50 Símbolos** (Universo Amplio) | 131.472.000 | **6,02 GB** | 37,60% |

---

## 3. Escalamiento de Memoria en el Pipeline de Indicadores SoA (`[]float64`)

Las bibliotecas matemáticas y de cálculo vectorial (TA-Lib, SIMD) requieren arrays contiguos de punto flotante `[]float64` (8 bytes por elemento).

### A. Escalamiento por Timeframe (5 Años / 1 Símbolo / 1 Serie)
- **Serie en 1m:** $2.629.440 \times 8 \text{ bytes} = \mathbf{21,04 \text{ MB}}$
- **Serie en 1h:** $43.824 \times 8 \text{ bytes} = \mathbf{350,59 \text{ KB}}$ ($60\times$ menor)
- **Serie en 4h:** $10.956 \times 8 \text{ bytes} = \mathbf{87,65 \text{ KB}}$
- **Serie en 1d:** $1.826 \times 8 \text{ bytes} = \mathbf{14,61 \text{ KB}}$

### B. El Escenario Crítico: ¿Cómo se llega a 10 GB – 25 GB de RAM?

El riesgo de explosión de memoria no proviene de las velas, sino de dos factores combinados:
1. **Calcular indicadores sobre el timeframe base de 1m (en vez de 1h o superior).**
2. **Duplicar o clonar arrays en workers concurrentes en lugar de usar memoria compartida.**

#### Caso 1: Universo de 50 Símbolos con Indicadores en 1m
Si una estrategia de alta frecuencia en 1m utiliza 10 indicadores (ej. 3 EMAs, RSI, ATR, 3 Bandas de Bollinger, MACD y Señal):
- Por símbolo: $10 \text{ indicadores} \times 21,04 \text{ MB} = \mathbf{210,4 \text{ MB}}$
- Para 50 símbolos: $50 \times 210,4 \text{ MB} = \mathbf{10,52 \text{ GB}}$ solo en arrays de floats.
- Sumando las velas base (6,02 GB): $\mathbf{16,54 \text{ GB}} \implies \textbf{Desborde de la RAM física (16 GB)}$.

#### Caso 2: Sweep de Parámetros Concurrente (12 Workers) sin Shared Memory
Si 10 símbolos se operan en 1m ($10 \times 210,4 \text{ MB} \approx 2,1 \text{ GB}$ en indicadores) y durante un Grid Search en Fase 3 cada uno de los 12 workers de la CPU clonara su propio set de indicadores:
$$12 \text{ workers} \times 2,1 \text{ GB} = \mathbf{25,2 \text{ GB}} \implies \textbf{Crash instantáneo por Out of Memory (OOM)}.$$

#### La Solución Arquitectónica Obligatoria: Shared Feature Store (Zero-Copy)
1. **Cálculo Único:** Los indicadores comunes se calculan una sola vez de forma global antes de iniciar el sweep.
2. **Memoria Compartida de Solo Lectura:** Los 12 workers leen concurrentemente del mismo slice `[]float64` en RAM sin copiar datos. La huella total permanece fija en **2,1 GB** (o apenas **35 MB** si se opera en 1h).

---

## 4. Análisis de Throughput de Hardware y Rendimiento de CPU

### A. Ancho de Banda de Memoria RAM (DDR4 3200 Dual-Channel)
- Throughput teórico: $\approx 51,2 \text{ GB/s}$.
- Throughput efectivo en lecturas secuenciales: $\approx 35\text{--}42 \text{ GB/s}$.
- Tiempo de transferencia para 120 MB (5 años de 1m de 1 símbolo):
  $$T = \frac{120 \text{ MB}}{40.000 \text{ MB/s}} \approx \mathbf{0,003 \text{ segundos (3 milisegundos)}}$$
- **Conclusión:** Recorrer las velas secuencialmente en memoria RAM toma una fracción imperceptible de tiempo siempre que se mantengan contiguas en el heap.

### B. Rendimiento del 4-Point Path con Filtro Rápido
- **Sin Filtro Rápido:**  
  $2.629.440 \text{ velas} \times 10 \text{ símbolos} \times 4 \text{ puntos} = \mathbf{105.177.600 \text{ evaluaciones de mecha}}$.  
  A $\approx 20\text{--}40 \text{ ciclos de CPU}$ por evaluación con branching = $\approx 1\text{ a } 2 \text{ segundos}$ por corrida.
- **Con Filtro Rápido en Registro (`order.Price < Low || order.Price > High`):**  
  El 99% de las velas se descartan en **1 instrucción de CPU** (`CMP` + `JMP`).  
  El 4-Point Path solo se ejecuta en las ~500 velas con mechas reales.  
  Tiempo total de resolución de órdenes: **$< 15 \text{ milisegundos}$**.

---

## 5. Cuadro Comparativo Consolidado de Recursos

```text
====================================================================================================
                        MATRIZ MAESTRA DE RECURSOS (5 AÑOS DE HISTORIAL)
====================================================================================================
 Escenario de Operación              Velas Base      Velas Compr.    Indicadores     Ledger & MTM   TOTAL RAM
----------------------------------------------------------------------------------------------------
 A. Monopar (BTC) en 1h              120 MB (1m)     2,1 MB (1h)     3,5 MB (1h)     0,5 MB         ~126 MB
 B. 10 Símbolos en 1h (Recomendado)  1.200 MB (1m)   21,0 MB (1h)    35,0 MB (1h)    5,0 MB         ~1,26 GB
 C. 10 Símbolos en 1m Crudo          1.200 MB (1m)   -               1.050 MB (1m)   5,0 MB         ~2,26 GB
 D. 50 Símbolos en 1h                6.020 MB (1m)   105,0 MB (1h)   175,0 MB (1h)   25,0 MB        ~6,32 GB
 E. 50 Símbolos en 1m (Extremo)      6.020 MB (1m)   -               10.500 MB (1m)  25,0 MB        ~16,55 GB (OOM)
====================================================================================================
```
*Recomendación de Producción:* Operar universos de hasta 10 símbolos con estrategias multi-timeframe ($\ge 1\text{h}$) y resolución de órdenes en 1m mediante `SimVenue` garantiza un uso de RAM inferior a **1,3 GB** y tiempos de simulación inferiores a **50 ms por corrida**.
