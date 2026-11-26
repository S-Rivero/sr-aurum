# Pre-Registro Formal de Holdout Virgen — Ciclo `v3` (`sr-aurum`)

**Fecha de congelamiento:** `2026-11-26`  
**Rama:** `go/fase-3-research-y-sweeper`  
**Regla de oro:** Este documento se commitea en Git **antes** de leer un solo precio, retorno o métrica de los 7 activos vírgenes sellados. No se permite ajustar ningún parámetro tras ejecutar la corrida única.

---

## 1. Estrategias Candidatas Congeladas (Sobrevivientes de Pasos 1, 2 y 3)

De las 4 familias evaluadas en el universo de diseño (`BTCUSDT`, `ETHUSDT`, `SOLUSDT`, `SPY`, `TLT`, `KO`, `AAPL`, `NVDA`), solo **2 candidatas** superaron Folds Semestrales 180d reseteados, Auditoría ML (4 algoritmos), WFO Rolling Ciego (`2a -> 15d embargo -> 6m`), `Lag +1d`, Permutación `500x` (`p < 0.05`) y Navaja de Ockham:

### Candidata #1 (Principal — Solo Long Spot `1x`): `ONLY_A_100`
* **Motor:** Familia A (`Trend-ATR 1d` — `DC25__SMA200__DC10_SL2.5ATR`)
* **Regla de Entrada (al cierre `1d`, ejecución al `Open` de la siguiente barra):**
  * `Close > DonchianHigh(25)` **Y** `Close > SMA(200)`
* **Regla de Salida:**
  * Salida de tendencia al cierre `1d`: `Close < DonchianLow(10)`
  * Stop Loss inicial duro adaptativo: `2.5 * ATR(14)` (`stop_atr_mult = 2.5`)
* **Capital y Fricción:** `100%` Spot Long `1x`, `0` transferencias/año, comisión `10 bps` + slippage `5 bps` por pata.

### Candidata #2 (Secundaria — Mini-Switch Asimétrico `A 100% + D Short 1x 50%`): `MINI_SW_50__A_DC25__D_DC30_ROC60`
* **Orquestación (`portfolio.RunMultiSleeve` en modo Mini-Switch):**
  * Mientras `A` está abierto: `100%` capital en `A`, módulo `D` bloqueado (`0` cierres forzados).
  * Cuando `A` está flat (`100% Cash`): habilita **`50%`** del capital en `D` (`SHORT 1x`, `0` apalancamiento).
* **Módulo `D` (`Bear-ATR 1d`, `SHORT 1x`):**
  * Entrada (al cierre `1d`): `Close < DonchianLow(30)` **Y** `Close < SMA(200)` **Y** `ROC(60) < -5%`
  * Salida: `Close > DonchianHigh(10)` **O** Stop Loss inicial `2.0 * ATR(14)` (`stop_atr_mult = 2.0`)
* **Fricción:** `10 bps` comisión + `5 bps` slippage por pata (en futuros `1x`, `4 bps` taker + `5 bps` slippage + funding histórico si aplica; para uniformidad conservadora se cobra `10 bps + 5 bps`).

*(Familias descartadas y excluidas del Holdout: Familia C absorbida por A; Familia D `2x` rechazada en Paso 3; Familia B Dual Momentum Top-1 rechazada en Paso 3 por fallar WFO ciego y Permutación `500x`).*

---

## 2. Universo Holdout Virgen Sellado (7 Activos en 5 Mundos)

Toda la historia disponible tras un warmup fijo de `220` días (para estabilizar `SMA200`) hasta el fin de la base (`2026-10-07` en Binance, último cierre disponible `<= 2026-10-07` en Stooq):

1. **Grupo 1 — Cripto / Alta Volatilidad (Core target de `sr-aurum`):**
   * **`XRPUSDT`** (`data/market.db`, `1m + 1d` nativo con `loop.Run` + `RunMultiSleeve`)
   * **`MELI`** (`data/csv_daily/meli_us_d.csv`, Growth alta volatilidad, `1d` nativo con `loop.RunDaily`)
2. **Grupo 2 — Oro / Refugio:**
   * **`PAXGUSDT`** (`data/market.db`, `1m + 1d` nativo con `loop.Run` + `RunMultiSleeve`)
   * **`GLD`** (`data/csv_daily/gld_us_d.csv`, ETF Oro `2011 -> 2026`, `1d` nativo)
3. **Grupo 3 — Equities / Índices Tradicionales (Test de frontera):**
   * **`QQQ`** (`data/csv_daily/qqq_us_d.csv`, Nasdaq-100 `2011 -> 2026`, `1d`)
   * **`VT`** (`data/csv_daily/vt_us_d.csv`, Global conservador `2011 -> 2026`, `1d`)
   * **`JNJ`** (`data/csv_daily/jnj_us_d.csv`, Defensiva salud `2011 -> 2026`, `1d`)

---

## 3. Criterios Pre-Registrados de Aprobación (`PASS` / `FAIL`)

### A. Aprobación para Producción Cripto (Fase 4 Paper Live)
La candidata **`ONLY_A_100`** (y opcionalmente **`MINI_SW_50`**) **APRUEBA** si cumple simultáneamente:
1. En **`XRPUSDT`** (cripto virgen): `Mult > 1.0x`, **`MaxDD < 45%`** (frente a caídas típicas `>75%` de B&H), **`Calmar > Calmar(B&H)`** y `0` liquidaciones.
2. En **`PAXGUSDT`** (oro cripto virgen): `Mult > 1.0x`, **`MaxDD < 20%`** y `0` liquidaciones.
3. En **`MELI`** (acción growth de alta volatilidad): `Mult > 1.0x` con **`MaxDD` estrictamente menor al de `B&H`**.
4. **Criterio de selección entre `ONLY_A_100` y `MINI_SW_50`:** `MINI_SW_50` solo justifica su complejidad operativa si mejora el `Calmar` o reduce el `MaxDD` respecto a `ONLY_A_100` en `XRPUSDT` sin destruir `PAXGUSDT`.

### B. Hipótesis Pre-Registrada de Frontera (Equities lentos: `VT`, `JNJ`, `QQQ`, `GLD`)
* Basado en el hallazgo del universo de diseño (`SPY/KO/AAPL`), nuestra hipótesis previa es que `ONLY_A_100` **protegerá el `MaxDD`**, pero **quedará debajo de `B&H` en retorno total** en índices/defensivas de baja volatilidad (`VT`, `JNJ`), confirmando que `sr-aurum v3` es un especialista en activos de alta volatilidad/tendencia y no reemplaza a un ETF pasivo en bolsa lenta.
* **Prohibición post-Holdout:** Si el Holdout falla en `XRPUSDT` o `PAXGUSDT`, se archiva como `FAIL` en `docs/research/HOLDOUT_RESULT_v3.md` sin re-optimizar sobre estos 7 activos.
