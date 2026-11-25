# Pre-Registro Formal de Holdout — `sr-aurum` (Freeze v2.2.1)

**Estado del Holdout:** **SELLADO E INTOCADO** *(este documento se commitea ANTES de ejecutar la corrida única del Holdout; requiere luz verde explícita del usuario para abrirse).*  
**Fecha de pre-registro:** `2026-11-24` *(Enmienda pre-Holdout `v2.2 -> v2.2.1` aplicada antes de abrir datos)*  
**Rama Git:** `go/fase-3-research-y-sweeper`  
**Commit congelado de código, tests y perfiles (`usr_00000002`):** `7aca3377de9ca38b5c7b089ede0b2444f5a89719` (`7aca337`) *(supersede `9ea02a3`)*

---

## 1. Huellas Criptográficas Inmutables (SHA-256)

Cualquier modificación posterior en el dataset, el sello de holdout o los YAML de `usr_00000002` invalida este pre-registro:

| Artefacto | SHA-256 |
|---|---|
| `data/market.db` *(2.15 GB)* | `C6A104489319724EAF315C429037177F572189C228EAA69BFF621D2363D5F91D` |
| `config/research/holdout.yaml` | `DB9CEC570D03E42396A8A080FDE238A8580C094E80A181CFB199987EB0E656FE` |
| `config/strategies/users/usr_00000002/strat_00000001@v1.yaml` *(BULL)* | `B084DC3D32C96569182875BB070AE92877E90C900B7A1E53CCC47FED0EF55386` |
| `config/strategies/users/usr_00000002/strat_00000002@v1.yaml` *(BEAR)* | `EA65C79C675BD3125B35DCD2D87154CC77487E2D97E519D445B8261522D51159` |
| `config/strategies/users/usr_00000002/strat_00000003@v1.yaml` *(LATERAL)* | `B79F6B98374BE9B1611018A88615B3219AB73730D4CA7334C139D02F9AB9CFE6` |
| `config/strategies/users/usr_00000002/strat_00000004@v1.yaml` *(Archivada)* | `E48A4B544125D6567FE31947979C70367D2F8D47EEFA9372BE54B28257EDCC9C` |
| `config/profiles/usr_00000002/prof_00000001.yaml` *(`Cand_Moderado`)* | `049B3871B161C345F680E3E0576F14E914176A5275EDAFFE3F0F3AAADCA5B90E` |
| `config/profiles/usr_00000002/prof_00000002.yaml` *(`Cand_Agresivo`)* | `D3E8B7903F407B71D53D0973C78877B63D0733642CDD2CCD37A06CAB6B9598F7` |
| `config/profiles/usr_00000002/prof_00000003.yaml` *(`Cand_Archivado`)* | `678A66B3FBEE2001F84FB0211724436BE60CCE2C66ECA3025585F5B9C7429182` |

---

## 2. Alcance y Condiciones Exactas de la Corrida Única

* **Ventana Holdout sellada:** `2023-10-01T00:00:00Z` -> `2026-10-07T00:00:00Z` (~3 años completos, nunca consultados ni graficados durante diseño ni validación).
  * Warmup previo permitido estrictamente con datos `< 2023-10-01T00:00:00Z` (solo carga de indicadores, `EvalStartMs = 2023-10-01T00:00:00Z`).
* **Activo primario de evaluación:** `BTCUSDT` (`spot` para `LONG` `1x` + `usdm_perp` para `SHORT` `2x`).
* **Capital real de simulación:** `$500.00 USD` iniciales.
* **Costos y ejecución (Escenario Real):** Tier `vip0_no_bnb` (sin descuento BNB), `pessimistic_mode: true`, slippage base `5 bps` adicional (respetando `tick_size`, `lot_size`, `min_notional`, funding 8h real de Binance).
* **Escenario de Stress:** Comisiones `×2` + `25 bps` de slippage adicional, modo pesimista.
* **Candidatos en competencia (exactamente 2):**
  1. **`Cand_Moderado`** (`usr_00000002/prof_00000001`): Paralelo `50/50` con **rebalanceo al cambio de tendencia (`ST_1d` flip)**.
     * Arranca con `$250` en billetera Spot (`[BULL | LATERAL]`) y `$250` en billetera Perp (`BEAR 2x`).
     * **Regla oficial de rebalanceo (Enmienda `v2.2.1`):** Cada vez que `Supertrend 1d (10, 3)` cambia de signo al cierre diario (`ST_1d[t] != ST_1d[t-1]`, ~7 transferencias/año), se igualan ambas billeteras (Spot y Perp) al **`50% / 50%`** del capital total mediante transferencia interna gratuita en Binance (`$0` comisión).
     * **Regla operativa con posición abierta:** Si al momento del flip de `ST_1d` alguna billetera tiene una posición abierta (capital/margen bloqueado), **NO se cierra a la fuerza**; queda un flag `rebalance_pending = true` y se iguala a `50/50` en el primer día en que ambas billeteras estén **flat** (sin posición abierta).
  2. **`Cand_Agresivo`** (`usr_00000002/prof_00000002`): Switch `0d` `100%` (`ST_1d > 0` -> `$500` Spot `[BULL | LATERAL]`; `ST_1d < 0` -> `$500` Perp `BEAR 2x`, o `LATERAL` si `ADX < 20` sin short activo).
* **Excluido de competencia:** `Cand_Archivado_35_35_30` (`usr_00000002/prof_00000003`) queda archivado para cuentas futuras `>= $1.000 USD` y NO compite en esta prueba.

---

## 3. Criterios Pre-Declarados de Aprobación (`H1–H6`)

Para obtener veredicto **`PASS`**, un candidato debe cumplir simultáneamente los 6 criterios sobre `BTCUSDT` en `2023-10-01 -> 2026-10-07` (`$500` reales, `vip0_no_bnb`, modo pesimista):

| ID | Dimensión | Umbral `Cand_Moderado` (`50/50`) | Umbral `Cand_Agresivo` (`Switch 100%`) |
|---|---|---|---|
| **H1** | **Retorno Neto y Stress Costos** | `CAGR >= +8.0%/año` **y** `CAGR > 0%` bajo Stress Costos `×2` + `25 bps` | `CAGR >= +12.0%/año` **y** `CAGR > 0%` bajo Stress Costos `×2` + `25 bps` |
| **H2** | **Drawdown Absoluto y Relativo** | `MaxDD <= 35.0%` **y** `MaxDD <= 70%` del `MaxDD` de Buy & Hold | `MaxDD <= 48.0%` **y** `MaxDD <= 80%` del `MaxDD` de Buy & Hold |
| **H3** | **Eficiencia Ajustada por Riesgo** | `Calmar >= 0.70` **y** `Sortino >= 1.00` | `Calmar >= 0.70` **y** `Sortino >= 1.00` |
| **H4** | **Calidad y Masa Crítica de Trades** | `Profit Factor >= 1.25` **y** `>= 25` trades cerrados totales *(nota 1)* | `Profit Factor >= 1.25` **y** `>= 25` trades cerrados totales *(nota 1)* |
| **H5** | **Resistencia Anual (Peor Año)** | Peor año calendario `>= -20.0%` | Peor año calendario `>= -30.0%` |
| **H6** | **Integridad Técnica y Operativa** | `0%` lookahead, `0` violaciones de Invariante 3 de ledger, `0` liquidaciones en Perp `2x`, cumplimiento estricto de `MIN_NOTIONAL`/`lot_size` con `$500` | Idem |

> **Nota 1 (cláusula `BEAR` en mercado predominantemente alcista):** Si la pata `Arq 6 C3` (`BEAR`) dispara `< 6` trades en los 3 años del Holdout debido a un régimen macro mayormente alcista, esa pata individual se marca como **no evaluable estadísticamente** (no genera `FAIL` automático), evaluándose `H4` sobre el portafolio completo.

---

## 4. Regla de Desempate Pre-Declarada (Sin Sesgo Post-Hoc)

1. **Si ambos candidatos aprueban `H1–H6`:**
   * Gana **`Cand_Agresivo`** si y solo si cumple **`MaxDD <= 45.0%`** **y** **`Calmar(Cand_Agresivo) >= Calmar(Cand_Moderado)`**.
   * En cualquier otro caso, gana **`Cand_Moderado`**.
2. **Si aprueba exactamente uno:**
   * Queda seleccionado automáticamente el candidato aprobado para pasar a Fase 4 (Paper Trading / Ejecución Live).
3. **Si ninguno aprueba (`FAIL` doble):**
   * **PROHIBIDO re-tunear parámetros de `v2.2` mirando el Holdout.**
   * Se archiva `Freeze v2.2` con su reporte de autopsia y se abre el diseño estructural de **`v3`** (umbrales normalizados por múltiplos de ATR para expansión multi-activo: ETH, Oro `PAXG`, S&P 500 y altcoins).

---

## 5. Auditoría Pre-Holdout Completada

Antes de sellar este pre-registro se verificó:
- `go test -race ./cmd/... ./internal/... ./pkg/...`: **16/16 paquetes en verde (exit 0)** en commit `9ea02a3`, y re-validación de `internal/runtime` con `-race` en commit `7aca337` (`ok 2.027s`).
- Validación de perfiles, aislamiento anti-IDOR, `fee_tier: vip0_no_bnb`, `pessimistic_mode: true` y compilación de los 3 perfiles de `usr_00000002` (`TestUsr00000002ProfilesValidationAndCompilation`).
- Invarianza exacta por truncado multi-TF (`1m` + `4h` + `8h` + `1d`) con corte en mitad de vela superior comprobando **0% lookahead bit a bit** en ledger y curva de equity para las 4 plantillas de `usr_00000002` (`TestUsr00000002MultiTFTruncationInvarianceZeroLookahead`).

---

## 6. Registro de Enmiendas Pre-Holdout

### Enmienda `v2.2 -> v2.2.1` (`2026-11-24`, Holdout 100% sellado y sin abrir)
- **Commits anteriores:** `9ea02a3` (freeze `v2.2`) y `6fd215f` (`HOLDOUT_PRE_REG.md` `v2.2`).
- **Cambio exacto:** Se reemplaza el esquema ambiguo ("sin rebalanceo / drift puro" vs "rebalanceo diario teórico") de `Cand_Moderado` por la regla operativa **Rebalanceo `50/50` al flip de `ST_1d(10, 3)`** (`ST_1d[t] != ST_1d[t-1]`, transferencia interna gratuita en Binance) con cláusula **`rebalance_pending = true`** (si alguna billetera tiene posición abierta al momento del flip, no se cierra a la fuerza; se iguala `50/50` en el primer día con ambas billeteras flat).
- **Evidencia IS+OOS (`<= 2023-10-01`):** En BTC mejoró a `3.35x` / `+45.1%` CAGR / `DD 22.5%` / `Calmar 2.00` (~7 transferencias/año); en SOL `2.90x` / `Calmar 1.56`.
- **Parámetros de estrategias:** Sin cambios en ninguna de las 3 plantillas activas (`strat_00000001..00000003@v1`), ni en umbrales `H1–H6`, ni en la regla de desempate.
