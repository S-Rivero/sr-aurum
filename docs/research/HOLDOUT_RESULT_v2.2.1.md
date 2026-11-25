# Resultado Oficial del Holdout — `sr-aurum` (Freeze v2.2.1 — ARCHIVADO)

**Fecha de ejecución:** `2026-11-25`  
**Rama Git:** `go/fase-3-research-y-sweeper`  
**Pre-registro:** `docs/research/HOLDOUT_PRE_REG.md` (commit `01750bb`)  
**Commit congelado evaluado:** `7aca3377de9ca38b5c7b089ede0b2444f5a89719` (`7aca337`)  
**Ventana Holdout ejecutada (corrida única):** `2023-10-01T00:00:00Z -> 2026-10-06T23:59:00Z` (`1.102` días)  
**Condiciones:** `$500.00 USD`, `vip0_no_bnb`, `pessimistic_mode: true`, `min_notional = $100` en `usdm_perp/BTCUSDT` durante toda la ventana, slippage `+5 bps` Real / `+25 bps` + fees `×2` Stress.

---

## 1. Veredicto Oficial Pre-Registrado (`BTCUSDT`)

> **VEREDICTO: `FAIL DOBLE` — Ningún candidato aprobó `H1–H6`.**  
> Conforme a la cláusula 4.3 de `HOLDOUT_PRE_REG.md`: **NO se re-tunea `v2.2.1` mirando el Holdout.**  
> `Freeze v2.2.1` queda **formalmente archivado** y se inicia el diseño estructural de **`v3`** (reglas simples normalizadas por `ATR`, sin pata lateral fija en `%`, validación por Walk-Forward + activos vírgenes + Paper Trading en Fase 4).

---

## 2. Tabla de Resultados Oficiales (`BTCUSDT`) e Informativos (`ETHUSDT`, `SOLUSDT`)

| Activo | Estrategia | Final (`$500`) | CAGR | Max DD | Calmar / Sortino | Peor Año | Stress ×2 (`CAGR / DD`) | Trades / PF / Liqs |
|---|---|---:|---:|---:|---:|---:|---|---|
| **BTCUSDT** *(Oficial)* | *Buy & Hold* | `3.06x ($1.528,1)` | `+44.78%` | `52.97%` | `0.85 / 1.57` | `-6.33%` | — | — |
| **BTCUSDT** *(Oficial)* | **`Cand_Moderado`** *(ST_1d dif., 24/28 rebals)* | `1.08x ($539,3)` | `+2.54%` | `27.06%` | `0.09 / 0.33` | `-13.28%` *(2025)* | `-1.69% / DD 35.04%` | `50` · `PF 0.99` · `0` |
| **BTCUSDT** *(Oficial)* | **`Cand_Agresivo`** *(Switch 0d 100%)* | `0.94x ($470,4)` | `-2.00%` | `59.43%` | `-0.03 / 0.14` | `-39.13%` *(2025)* | `-11.97% / DD 68.64%` | `50` · `PF 1.00` · `0` |
| **ETHUSDT** *(Info)* | *Buy & Hold* | `1.56x ($777,9)` | `+15.77%` | `67.55%` | `0.23 / 0.84` | `-10.97%` | — | — |
| **ETHUSDT** *(Info)* | `Cand_Moderado` / `Cand_Agresivo` | `1.11x` / `1.04x` | `+3.45%` / `+1.24%` | `42.10%` / `60.44%` | `0.08` / `0.02` | `-13.39%` / `-18.00%` | `-2.99%` / `-11.17%` | `56` · `PF 0.90` · `0` |
| **SOLUSDT** *(Info)* | *Buy & Hold* | `5.06x ($2.528,5)` | `+71.06%` | `76.26%` | `0.93 / 1.66` | `-34.16%` | — | — |
| **SOLUSDT** *(Info)* | `Cand_Moderado` / `Cand_Agresivo` | `0.91x` / `0.60x` | `-3.13%` / `-15.33%` | `69.97%` / `88.52%` | `-0.04` / `-0.17` | `-43.15%` / `-63.63%` | `-13.31%` / `-32.54%` | `78` · `PF 0.83` · `0` |

### Evaluación Gate por Gate (`BTCUSDT`)

| Gate | `Cand_Moderado` | `Cand_Agresivo` | Resultado |
|---|---|---|---|
| **H1** *(CAGR >= 8%/12% y Stress ×2 > 0%)* | `FAIL` | `FAIL` | `+2.54%` / `-2.00%`; Stress ×2 negativo en ambos |
| **H2** *(MaxDD <= 35%/48% y <= 70%/80% B&H)* | `PASS` | `FAIL` | `27.06%` vs `59.43%` (B&H `52.97%`) |
| **H3** *(Calmar >= 0.70 y Sortino >= 1.00)* | `FAIL` | `FAIL` | `0.09 / 0.33` y `-0.03 / 0.14` |
| **H4** *(PF >= 1.25 y >= 25 trades)* | `FAIL` | `FAIL` | `PF 0.99` / `1.00` (`50` trades; `C3` evaluable con `13` trades) |
| **H5** *(Peor año >= -20% / -30%)* | `PASS` | `FAIL` | `-13.28%` vs `-39.13%` |
| **H6** *(0% lookahead, Invariante 3, 0 liquidaciones)* | `PASS` | `PASS` | `0` liquidaciones, `AssertInvariant3()` OK |

---

## 3. Autopsia por Pata Individual (Holdout `2023-10 -> 2026-10`, `$250` base)

| Pata | `BTCUSDT` | `ETHUSDT` | `SOLUSDT` | Diagnóstico |
|---|---|---|---|---|
| **`DC` (`BULL` — Donchian 1d + ADX>22)** | `1.20x` (`10` tr · `WR 54.5%` · `PF 1.38`) | `1.86x` (`9` tr · `PF 1.89`, superó B&H `1.56x`) | `0.77x` (`13` tr · `PF 0.91`) | Sobrevivió en verde en BTC y ETH, pero con captura moderada en BTC frente a un rally más lento y menos volátil. |
| **`C3` (`BEAR` — Arq 6 C3 2x)** | `1.04x` (`13` tr · `WR 61.5%` · `PF 1.11`) | `0.48x` (`34` tr · `PF 0.61`) | `0.80x` (`23` tr · `PF 0.78`) | Terminó en verde en BTC incluso con BTC `3.06x` al alza; sufre en alts más volátiles por SL/TP en `%` fijo. |
| **`A18` (`LATERAL` — Arq 18 8h)** | `0.73x` (`27` tr · `WR 37.0%` · `PF 0.43`) | `0.96x` (`13` tr · `PF 0.81`) | `0.75x` (`42` tr · `PF 0.70`) | **Causa raíz principal del fallo:** sobreajustada al lateral único 2022–2023 (`SL 3% / TP 4%` fijos). Perdió en los 3 activos. |

### Referencia de Historia Completa (`2018-11 -> 2026-10`, 8 años BTC, informativo)
- `Buy & Hold`: `13.35x (+38.6% CAGR, DD 76.6%, Calmar 0.50)`.
- `Cand_Moderado`: `5.11x (+22.8% CAGR, DD 35.0%, Calmar 0.65, Sortino 1.41)`.
- `Cand_Agresivo`: `10.70x (+34.8% CAGR, DD 60.9%, Calmar 0.57, Sortino 1.47)`.
- Sleeves (`$250` base): `DC = 7.43x` BTC / `8.04x` ETH / `3.06x` SOL · `C3 = 1.82x` BTC · `A18 = 0.96x` BTC / `0.69x` ETH / `0.43x` SOL.

---

## 4. Aprendizajes Estructurales para `v3`
1. **Eliminar patas laterales forzadas en `%` fijo:** En mercados sin tendencia, quedarse en cash (USDT / Earn) supera a forzar reversión de rango.
2. **Normalizar riesgo por volatilidad (`ATR`):** Reemplazar SL/TP/Trailing en `%` fijo por múltiplos de `ATR(14)` para adaptarse a cambios estructurales de volatilidad (BTC post-ETF) y portar a ETH, Oro (`PAXG`), `XRP` y ETFs (`SPY`).
3. **Protocolo de validación para `v3`:** Como `2023-10 -> 2026-10` en BTC/ETH/SOL ya fue abierto, `v3` se validará mediante **Walk-Forward Rolling estricto (WFO)** + **activos vírgenes sellados** (`PAXGUSDT`, `XRPUSDT`, `SPY`) + **Paper Trading en vivo (Fase 4)** como Holdout forward real.
