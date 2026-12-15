# Checkpoint Maestro Pre-Holdout — sr-aurum (Freeze v2.2)

**Última actualización:** 2026-11-24  
**Rama:** `go/fase-3-research-y-sweeper`  
**Ventanas usadas hasta ahora:**
- **In-Sample (IS):** Spot `2019-07-02 -> 2022-07-01` (3 años) | Perp `2020-07-01 -> 2022-07-01` (2 años) + Crash COVID `2020-02-15 -> 2020-07-01`
- **Out-of-Sample / Validation (IS-2):** `2022-07-01 -> 2023-10-01` (15 meses lateral serrucho post-FTX)
- **Cross-Asset Zero-Shot:** `ETHUSDT`, `SOLUSDT`, `PAXGUSDT` (`<= 2023-10-01`)
- **Holdout Final (`2023-10-01 -> 2026-10-07`, 3 años nuevos):** **100% SELLADO E INTOCADO. REGLA ABSOLUTA: NO CORRER EL HOLDOUT SIN LUZ VERDE EXPLÍCITA DEL USUARIO.**

**Capital real de producción inicial:** `<= $500 USD` (mínimo nocional Binance USDM Futures BTCUSDT `~$100`, `stepSize 0.001 BTC`).  
**Regla de SL en `sr-aurum`:** `fixed_stop_capital_pct` es SIEMPRE sobre el **capital/margen arriesgado** (`VariaciónPrecio = SL / Leverage`). Un SL de `8%` a `2x` se dispara con un `4%` de movimiento de precio y pierde `-8%` del margen del sleeve (`-4%` de la cuenta total en `50/50`, `-8%` en Switch `100%`).

---

## 1. Mapeo Exacto de Estrategias (Referencia para el Usuario)

### Los 3 Bloques Congelados
1. **`BULL` — `Donchian 1d + ADX > 22` (Spot `1x`):**
   - *Base:* `strat_00000019` + filtro macro `ADX_1d(14) > 22`.
   - *Reglas:* Compra ruptura de máximo `25d` solo si `ADX_1d > 22` (apagado en laterales). Sale al perder mínimo `20d` o por `SL 12%`. Sin TP fijo ni trailing (probamos Trailing `15/12` y `20/15` y amputó >50% de la ganancia en ETH/SOL).
2. **`LATERAL` — `Arq 18 8h` (Spot `1x`):**
   - *Plantilla:* `strat_00000040@v1.yaml` (`arq18_lateral_giro_long`).
   - *Reglas:* Solo prende si `ADX_1d(14) < 20` (complemento exacto de `BULL`). Espera toque bajo Keltner `8h` (`LOW < KC_MID(20,1.5)` y `CLOSE > KC_LOWER`) + confirmación de giro al alza (`STOCH_K(21,1,1) cross_above 20`). `SL 3%` / `TP 4%` (o `STOCH_K > 80`).
3. **`BEAR` — `Arq 6 solo Catalizador C3` (USDM Perp `SHORT 2x`):**
   - *Base:* `strat_00000010` + `strat_00000036` (sin `EMA100`, que resultó 100% redundante).
   - *Por qué solo `C3` (y no `1x` base + `2x` C3):* En OOS los 17 trades base sin `C3` perdieron `-18%` (`45%` WR, `PF 0.50`), mientras que `C3` terminó **en verde** en BTC OOS (`+3.4%`, `DD 7.2%`) y SOL OOS (`+10%`).
   - *Reglas:* `ST_1d(10,3) < 0` + `ADX_1d(14) > 28` + rebote agotado `4h` (`HIGH > KC_MID(20,1.5)` y `CLOSE < KC_UPPER`) + `STOCH_K(21,1,1) cross_below 80` + **`VOLUME_RATIO(20) < 1.0`** (rebote débil sin volumen). Salida: `STOCH_K < 15` o `CLOSE cross_above KC_UPPER`, `SL 8%` margen (`4%` precio), `TP1 10%` (cierra `50%` + Breakeven), `Trailing 16% / 6%`.

### Los 2 Candidatos Oficiales para el Holdout (+ 1 Archivado)
- **`Cand_Agresivo`:** **Switch `0d` `100%`** (`ST_1d > 0` -> Spot `[BULL | LATERAL]`; `ST_1d < 0` -> Perp `BEAR`, y si `ADX < 20` sin short activo opera `LATERAL`).
- **`Cand_Moderado` *(Enmienda v2.2.1)*:** **Paralelo `50/50` con rebalanceo en flip de `ST_1d`** (`$250` iniciales en Spot `[BULL | LATERAL]` + `$250` iniciales en Perp `BEAR`). Cada vez que `Supertrend 1d (10, 3)` cambia de signo al cierre diario (`ST_1d[t] != ST_1d[t-1]`, ~7 veces/año), se igualan ambas billeteras al `50% / 50%` (transferencia interna gratuita en Binance). Si alguna billetera tiene posición abierta al flip, **NO se cierra a la fuerza** (`rebalance_pending = true` hasta el primer día con ambas billeteras flat). *(En IS+OOS: BTC `3.35x / +45.1% CAGR / DD 22.5% / Calmar 2.00`; SOL `2.90x / Calmar 1.56`.)*
- **`Cand_Archivado_35_35_30` *(archivado para cuentas `>= $1.000`)*:** `35% BULL + 35% Keltner 8h (ATR%>3.5) + 30% BEAR`. Se archiva porque con `$500` el `30%` en Futuros queda muy justo para `MIN_NOTIONAL` en `TP1`, y `ATR > 3.5%` fijo puede quedarse mudo si baja la volatilidad de BTC.

---

## 2. Qué Descartamos y Por Qué (Evidencia Registrada)

| Descartado | Evidencia | Motivo |
|---|---|---|
| **LONG en Futuros (`CAND_4`, `1x/2x`)** | Spot `1x` = `2.85x` vs Perp `1x` = `2.02x` (Perp `2x` = `2.24x`, DD `73%`) | El funding alcista cada 8h en Binance se come ~30% de la cuenta. **Regla:** LONG siempre en Spot (`$0` funding); SHORT solo en Futuros. |
| **B&H + DCA (Periódico y en Caídas `Arq15/16`)** | Periódico `0.76x` (DD `69%`); Caídas `1.80x` vs Donchian `4.47x` | Periódico compra caro en 2021; DCA en caídas deja `60–75%` en cash durante rallies. |
| **`Arq 13` (Espejo `4h` pullback LONG)** | `0%` meseta en 3 años, `-33%` en lateral | Esperar retroceso `4h` en `BULL` deja afuera del rally. |
| **`Arq 17` (Mean-Reversion `BB_LOWER + RSI<30`)** | `-11.7%` en OOS (`DD 19.8%`) | Comprar cuchillos cayendo sin confirmación de giro muere en quiebres tipo FTX. |
| **`CAND_2` (Switch Suave `75/25`)** | Perdió más que Paralelo en todas las monedas OOS (`0.48x` ETH) | Complejidad sin ventaja clara. |
| **`CAND_3_v2b_trailing_sl_15_12`** | ETH colapsó a `1.35x` (vs `2.32x` B&H); SOL cayó de `9.2x` a `4.67x` | Amputa cola derecha en rallies parabólicos; sobreajustado a BTC. |

---

## 3. Resumen de Todos los Tests Previos (Real `$500`, Sin BNB, Modo Pesimista, `<= 2023-10-01`)

### A. Multi-Asset (`BTC`, `ETH`, `SOL`) + Stress Costos ×2 (25 bps slippage)
| Activo | Estrategia | IS / OOS | Total (`CAGR`) | Max DD | Calmar / Sortino | Stress ×2 (`CAGR / DD`) |
|---|---|---|---:|---:|---:|---|
| **BTC** *(3.25a)* | *Buy & Hold* | `2.16x / 1.40x` | `2.92x (+39.0%)` | `76.6%` | `0.51 / 1.24` | — |
| **BTC** | *Dummy `SMA(200)`* | — | `3.24x (+43.6%)` | `64.0%` | `0.68` | — |
| **BTC** | **`Cand_Moderado`** | `3.03x / 1.00x` | **`3.03x (+40.6%)`** | **`21.9%`** | **`1.85 / 2.43`** | `2.62x (+34.5% · DD 23.3%)` |
| **BTC** | **`Cand_Agresivo`** | `5.65x / 1.10x` | **`6.23x (+75.5%)`** | `40.6%` | **`1.86 / 2.40`** | `4.67x (+60.6% · DD 42.6%)` |
| **SOL** *(2.25a)* | *Buy & Hold* | `1.01x / 0.65x` | `0.64x (-17.8%)` | `96.3%` | `-0.19` | — |
| **SOL** | **`Cand_Moderado`** | `2.13x / 1.11x` | **`2.36x (+46.4%)`** | `32.4%` | `1.43 / 2.34` | `2.05x (+37.6% · DD 38.2%)` |
| **SOL** | **`Cand_Agresivo`** | `4.38x / 1.13x` | **`4.94x (+103.3%)`** | `50.7%` | **`2.04 / 2.64`** | `3.73x (+79.3% · DD 58.9%)` |
| **ETH** *(2.75a)* | *Buy & Hold* | `1.47x / 1.58x` | `2.29x (+35.2%)` | `79.3%` | `0.44` | — |
| **ETH** | **`Cand_Moderado`** | `1.87x / 0.81x` | `1.51x (+16.2%)` | `43.3%` | `0.38 / 0.93` | `1.26x (+8.6% · DD 52.6%)` |
| **ETH** | **`Cand_Agresivo`** | `2.53x / 0.80x` | `2.02x (+29.1%)` | `59.7%` | `0.49 / 1.08` | `1.38x (+12.4% · DD 72.2%)` |

### B. Sensibilidad `±20%` y Crash COVID (Marzo 2020, BTC `-50%` en 24h)
- `Donchian ADX > 18 / 22 / 26`: `3.56x` / `3.51x` / `2.73x` (meseta limpia).
- `Arq6 C3 ADX > 24 / 28 / 32`: `1.46x` / `1.89x` / `1.40x` · `VOL < 0.8 / 1.0 / 1.2`: `1.47x` / `1.89x` / `1.61x` (no es pico aislado).
- **Crash COVID (`2020-02-15 -> 2020-07-01`):** `Donchian = 0.88x (DD 12.5%)`, `Arq6 C3 = 0.94x (DD 16.0%)` -> `50/50 = 0.91x (-9%)`.

### C. Monte Carlo (5.000 sims Block Bootstrap 10d) & Tests Forzados "Peor Día 1" (BTC, Base `$500`)
| Prueba | `Cand_Moderado` | `Cand_Agresivo` |
|---|---|---|
| **Monte Carlo Retorno (`P5 / P50 / P95`)** | `1.40x` / `3.00x` / `6.57x` | `1.50x` / `6.06x` / `24.17x` |
| **Monte Carlo Max DD (`P50 / P95 / P99`)** | `22.8%` / `37.4%` / `44.5%` | `37.2%` / `56.7%` / `66.1%` |
| **Peor `5%` / `1%` en primeros 6 meses** | `$408 (-18.3%)` / `$370 (-26.0%)` | `$345 (-31.1%)` / `$292 (-41.6%)` |
| **Supervivencia de las 50 peores rachas iniciales (`1%`)** | **`49/50` en verde** *(mediana `$1.055`, peor 1% `$531`)* | **`47/50` en verde** *(mediana `$1.648`, peor 1% `$496`)* |
| **Arrancar en el TECHO Abr-2021 (`$64k`)** | Piso `$392 (-21.7%)`, recup. `2.7m`, Final `$674 (1.35x)` | Piso `$374 (-25.3%)`, recup. `2.1m`, Final `$1.238 (2.48x)` |
| **Pesadilla Forzada (Crash May21 + Lateral 2023 en Día 1)** | Piso `$345 (-31.0%)`, Final `$1.516 (3.03x)` | Piso `$324 (-35.2%)`, Final `$3.114 (6.23x)` |

---

## 4. Umbrales y Regla de Desempate Acordados para `HOLDOUT_PRE_REG.md`

- **Criterios `PASS` (BTCUSDT `2023-10-01 -> 2026-10-07`, `$500` reales, sin BNB, pesimista):**
  - **H1:** `CAGR >= +8%/a` (`Moderado`) o `>= +12%/a` (`Agresivo`), y `> 0%` bajo Stress Costos ×2 + 25bp.
  - **H2:** `MaxDD <= 35%` (`Moderado`, `<= 70%` DD B&H) o `<= 48%` (`Agresivo`, `<= 80%` DD B&H).
  - **H3:** `Calmar >= 0.70` y `Sortino >= 1.0`.
  - **H4:** `PF >= 1.25` y `>= 25` trades totales *(si `Arq 6 C3` dispara `< 6` trades por mercado alcista, esa pata se marca no evaluable, no FAIL automático)*.
  - **H5:** Peor año calendario `>= -20%` (`Moderado`) o `>= -30%` (`Agresivo`).
- **Regla de desempate pre-declarada (cabeza a cabeza sin sesgo):**
  - Si **ambos** aprueban `H1–H5`: gana **`Cand_Agresivo`** si su `MaxDD <= 45%` y su `Calmar >= Cand_Moderado`; si no, gana **`Cand_Moderado`**.
  - Si aprueba solo uno: queda ese.
  - Si **ninguno** aprueba: **NO se re-tunea con el Holdout**; se archiva `v2.2` y se pasa a diseñar `v3` (normalizada por múltiplos de ATR para expandir a ETH, Oro `PAXG`, S&P 500 y otras altcoins).

---

## 5. Tareas a Realizar en el Chat Nuevo (ANTES de Abrir el Holdout)

1. **Crear usuario limpio del usuario (`usr_00000002`)** separado de `usr_00000001` (laboratorio de 45 sweeps):
   - Guardar las plantillas definitivas (`Donchian+ADX22`, `Arq6_C3`, `Arq18_Lateral_8h`) + archivada (`Keltner+ATR3.5`) y los perfiles limpios (`Cand_Agresivo`, `Cand_Moderado`, `Cand_Archivado_35_35_30`).
2. **Crear guía de referencia rápida para el usuario** (ej. `docs/ESTRATEGIA_USUARIO.md`) documentando en castellano claro qué hace cada estrategia, sus parámetros y cuándo se activa cada pata.
3. **Correr tests de integridad (`go test -race`)**: validación de perfiles de `usr_00000002` + test de invarianza por truncado (0% lookahead multi-TF).
4. **Categorizar y ordenar `temp/`** en subcarpetas limpias (ej. `temp/reportes_html/` conservando TODOS los HTML como referencia de futuras interfaces y gráficos interactivos, `temp/scripts_research/`, `temp/datos_json/`, `temp/auditorias_ias/`).
5. **Redactar y commitear `docs/research/HOLDOUT_PRE_REG.md`** con hash de Git + SHA-256 de `data/market.db`, umbrales `H1–H6` y regla de desempate.
6. **ESPERAR LUZ VERDE EXPLÍCITA DEL USUARIO** antes de correr la corrida única del Holdout `2023-10-01 -> 2026-10-07`.
