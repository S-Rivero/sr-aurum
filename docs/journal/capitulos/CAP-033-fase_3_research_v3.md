# CAP-033 — Fase 3: Research `v3` (4 Familias, ML en Go y Holdout Virgen)

**Fase:** `Fase 3 (Research y Sweeper)`  
**Período documentado:** `Ciclo v3` (`commits 1f1a962 .. c1df231`)  
**Veredicto del ciclo:** **`FAIL` en Holdout Virgen Cross-Asset (7 activos sellados)**

---

## 1. Objetivo

Tras el fallo de `v2.2.1`, abandonar sistemas multi-timeframe complejos en `8h` y evaluar sistemáticamente **4 familias de estrategias `1d` simples** (`2–3` reglas, `0` stops fijos en `%`, todo en múltiplos de `ATR`) bajo un protocolo duro de 3 pasos (**Folds semestrales independientes de 180d con reset → Auditoría ML de mesetas → Filtros de Realidad: WFO ciego, Lag +1d, Permutación 500x y Navaja de Ockham**), reservando **7 activos vírgenes en 5 mundos** para un examen final único.

---

## 2. Qué se construyó / experimentó

### 2.1 Infraestructura Go agregada en Fase 3 (4 commits atómicos)
1. **`1f1a962` — Stops adaptativos por `ATR`:** `stop_atr_mult`, `chandelier_atr_mult` y `atr_feature_id` en `schema.go`, `exits_trail.go`, `loop.go`, `compiler.go` y `assembler.go` (`0 allocs/op`, `0%` lookahead).
2. **`46fc403` — Métricas operativas + ML Audit en Go puro:** `exposure_pct`, `avg_hold_hours`, `max_losing_streak`, `fees_funding_drag_pct` en `research.db` + 4 algoritmos en `internal/research/plateau/ml_audit.go` (`FitRidge`, `FitLogistic`, `RunKNNAudit`, `BuildDecisionTree` CART prof. 2–3 y `RunMLAudit`).
3. **`894e9b7` — Stooq CSV + backtest `1d` nativo:** `LoadStooqDailyCSV` (`internal/storage/csv_daily.go`) y `RunDaily` / `LoadSharedDailyDataset` sin exigir velas `1m`.
4. **`f4a5147` — Portafolio Multi-Activo y Multi-Sleeve:** `RunDualMomentumRotation` (Familia B) y `RunMultiSleeve` (`ModeMiniSwitchAsymmetric` y `ModeParallelDeferredRebalance`) en `internal/research/portfolio/`.

### 2.2 Universo y Familias Evaluadas
* **Universo de diseño (8 activos):** `BTCUSDT`, `ETHUSDT`, `SOLUSDT` (`market.db`) + `SPY`, `TLT`, `KO`, `AAPL`, `NVDA` (`data/csv_daily/*_us_d.csv`).
* **Universo Holdout Virgen sellado hasta pre-registro `28f6e3e` (7 activos):** `XRPUSDT`, `PAXGUSDT`, `MELI`, `GLD`, `QQQ`, `VT`, `JNJ`.
* **Familias probadas:**
  * **Familia A (`Trend-ATR 1d`):** sweep de 1.260 combos + 271 combos en 36 folds de 180d + Paso 3 + stress-test en tradicionales `2011–2026`.
  * **Familia C (`Volatility Breakout 1d`):** 216 combos × 36 folds.
  * **Familia D (`Bear-ATR Short Perp`):** 168 combos a `2x` + 560 combos extendidos a `1x` + sweep de 63 combos **Mini-Switch `A + D 1x`**.
  * **Familia B (`Dual Momentum Top-1`):** 80 combos × 3 canastas (`Mixta 3`, `Mixta 4`, `Tradicional`) en folds 180d + Paso 3 (con control **sin `NVDA`**) + estudio informativo de **Risk Parity (`1/Vol`) + `SMA200`**.

---

## 3. Resultados reales

### 3.1 Filtro en Universo de Diseño (Pasos 1, 2 y 3)

| Familia / Candidata | Resultado en Diseño (Pasos 1–3) | Estado Pre-Holdout |
| :--- | :--- | :---: |
| **Familia A (`ONLY_A_100`: `DC25+SMA200+DC10+SL 2.5 ATR`)** | Cripto: `BTC 8.02x (DD 34.6%, Cal 1.09, p=0.038)`, `ETH 4.38x (DD 26.4%, Cal 1.16, p=0.004)`, `SOL 3.25x (Cal 0.49)`, `Med BEAR 0.0%`. En Tradicionales (`2011–2026`) perdió fuerte vs `B&H`/`SMA200` (`SPY 1.50x vs 7.43x`). | **CANDIDATA #1** |
| **Familia C (`Volatility Breakout 1d`)** | `Corr(A, C) = +0.85` con menor captura BULL (`+7.2%` vs `+19.1%`). | **ABSORBIDA POR A** |
| **Familia D (`Short Perp 2x`)** | En Paso 3 destruyó BTC (`0.30x`, `DD 82.7%`) y colapsó con `Lag +1d`. | **DESCARTADA** |
| **Mini-Switch (`MINI_SW_50`: `A 100% + D 1x 50%`)** | En diseño subió `ETH` (`4.38x → 6.46x Cal 1.49`) y `SOL` (`3.25x → 4.58x`), `0` liquidaciones. | **CANDIDATA #2** |
| **Familia B (`Dual Momentum Top-1`)** | **FAIL total en Paso 3:** Mixta `WFO 1.40x (DD 50.7%, Cal 0.13)` vs `SPY B&H 1.97x (Cal 0.56)` (`p=0.078`); Tradicional sin `NVDA`: `WFO 1.66x (Cal 0.11)` vs `EW 8.52x (Cal 0.63)` y peor que azar (`p = 0.613`). | **DESCARTADA** |
| **Risk Parity (`1/Vol + SMA200`)** *(informativo)* | Recorta DD a `14.5%–17.1%` (peor sem `-5.5%`), pero pierde en Calmar vs `SPY` en Mixta y vs `EW` en Tradicional sin `NVDA`. | **SOLO DEFENSIVO** |

### 3.2 Examen Final Único — Holdout Virgen (`commit 28f6e3e` → `c1df231`)

| Activo Virgen | Ventana / Motor | `B&H` | `SMA200` puro | **`ONLY_A_100`** | **`MINI_SW_50`** |
| :--- | :--- | :---: | :---: | :---: | :---: |
| **`XRPUSDT`** | `2021–2026` (`1m+1d`) | `1.47x` (`DD 83.2%`, `Cal 0.09`) | `0.26x` | **`0.61x`** (`DD 86.1%`, `Cal -0.10`) | **`0.59x`** (`DD 88.5%`, `Cal -0.10`) |
| **`PAXGUSDT`** | `2021–2026` (`1m+1d`) | **`2.37x`** (`DD 28.1%`, `Cal 0.61`) | `1.73x` (`Cal 0.40`) | `1.21x` (`DD 24.3%`, `Cal 0.14`) | `1.20x` (`DD 27.0%`, `Cal 0.12`) |
| **`MELI`** | `2011–2026` (`1d`) | **`27.14x`** (`DD 69.1%`, `Cal 0.34`) | `5.22x` (`Cal 0.19`) | `2.41x` (`DD 51.0%`, `Cal 0.11`) | `1.24x` (`DD 64.0%`, `Cal 0.02`) |
| **`GLD`** | `2011–2026` (`1d`) | **`2.84x`** (`DD 45.2%`, `Cal 0.15`) | `1.92x` (`Cal 0.11`) | `1.43x` (`DD 25.0%`, `Cal 0.09`) | `1.37x` (`DD 25.2%`, `Cal 0.08`) |
| **`QQQ`** | `2011–2026` (`1d`) | **`15.76x`** (`DD 35.1%`, `Cal 0.54`) | `6.76x` (`Cal 0.46`) | `2.30x` (`DD 19.7%`, `Cal 0.27`) | `1.64x` (`DD 30.0%`, `Cal 0.11`) |
| **`VT`** | `2011–2026` (`1d`) | **`4.70x`** (`DD 32.6%`, `Cal 0.32`) | `2.73x` (`Cal 0.31`) | **`0.79x`** (`DD 28.8%`, `Cal -0.05`) | **`0.63x`** (`DD 40.0%`, `Cal -0.07`) |
| **`JNJ`** | `2011–2026` (`1d`) | **`6.32x`** (`DD 22.1%`, `Cal 0.56`) | `1.64x` (`Cal 0.06`) | `1.41x` (`DD 30.7%`, `Cal 0.07`) | **`0.96x`** (`DD 42.3%`, `Cal -0.01`) |

---

## 4. Hallazgos, Bugs y Autopsia

1. **Bug crítico atrapado antes de publicar (`commit c1df231`):** en la primera corrida del Holdout, `MINI_SW_50` mostró retornos irreales (`17.69x` en `MELI`, `2.23x` en `XRP`). Al auditar `internal/research/portfolio/multisleeve.go`, se detectó que `runMiniSwitchAsymmetric` retiraba el capital a `capFree` cuando `InPosition` pasaba a `false` **antes** de aplicar `sa.Return`/`sd.Return` del día de cierre/Stop-Loss. Corregido y blindado con `TestRunMultiSleeve_MiniSwitchAppliesExitDayReturn`.
2. **Doble fallo del Holdout `v3`:**
   * `ONLY_A_100` perdió en Calmar contra `B&H` en **7/7 activos** y contra `SMA200` puro en **6/7**.
   * `MINI_SW_50` empeoró a `ONLY_A_100` en **7/7 activos** (menor retorno y mayor Drawdown en todos).
3. **Causa raíz estructural:**
   * En **`XRPUSDT`** (saltos explosivos con reversión rápida), el sizing binario `0%/100%` + `DC25` compra techos y `DC10/SL 2.5 ATR` cristaliza la reversión (`-38.3%` peor semestre, `DD 86.1%`).
   * En **Oro/Equities**, `DC10` expulsa posiciones en pullbacks sanos y `DC25` obliga a recomprar tarde.
   * En **Familia B**, el `49x–79x` tradicional era un espejismo producido por un único outlier (`NVDA 656x`).

---

## 5. Decisiones derivadas y Enlaces

* [DEC-031 — Protocolo de Holdout Pre-Registrado y Consumo Irreversible](../decisiones/DEC-031-holdout_sellado_y_consumo.md)
* [DEC-032 — Stops Adaptativos por ATR y `risk_basis`](../decisiones/DEC-032-stops_adaptativos_atr_y_risk_basis.md)
* [DEC-033 — Descarte de Shorts `2x` y Orquestación `Mini-Switch A+D`](../decisiones/DEC-033-descarte_shorts_2x_y_miniswitch.md)
* **Registro de fallos:** [EXPERIENCIAS_FALLIDAS.md](../EXPERIENCIAS_FALLIDAS.md)
* **Documentos oficiales:** [HOLDOUT_PRE_REG_v3.md](../../research/HOLDOUT_PRE_REG_v3.md) · [HOLDOUT_RESULT_v3.md](../../research/HOLDOUT_RESULT_v3.md)
