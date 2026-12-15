# CAP-032 — Fase 3: Research `v2.2.1`, Holdout Oficial y Autopsia

**Fase:** `Fase 3 (Research y Sweeper)`  
**Período documentado:** `Freeze v2.2 → v2.2.1` (`commits 9ea02a3 .. 89f7b73`)  
**Veredicto del ciclo:** **`FAIL` DOBLE en Holdout Oficial (`2023-10-01 → 2026-10-06`)**

---

## 1. Objetivo

Validar de forma estrictamente *out-of-sample* (corrida única pre-registrada en Git antes de ejecutar) los portafolios multi-estrategia seleccionados tras las rondas IS/OOS de `v2` (`Cand_Moderado` y `Cand_Agresivo`), evaluando si la combinación de breakout `8h` (`Arq 18`), tendencia diaria `1d` (`DC`) y `C3` generalizaba al período de Holdout temporal `2023-10-01 → 2026-10-06` en `BTCUSDT`, `ETHUSDT` y `SOLUSDT`.

---

## 2. Qué se construyó / experimentó

* **Congelamiento operativo (`commit 9ea02a3`):**
  * Creación del usuario limpio `usr_00000002` con plantillas `strat_00000001..00000004@v1.yaml` y perfiles `prof_00000001..00000003.yaml`, protegidos en `.gitignore` y verificados con `internal/runtime/usr00000002_integrity_test.go` (`16/16 PASS` con `-race`).
  * Redacción de [ESTRATEGIA_USUARIO.md](../../ESTRATEGIA_USUARIO.md) y organización de `temp/` (`reportes_html/`, `scripts_research/`, `datos_json/`, `auditorias_ias/`, `notas_y_planes/`).
* **Pre-registro formal y enmienda (`commits 6fd215f`, `7aca337`, `01750bb`):**
  * Registro previo de [HOLDOUT_PRE_REG.md](../../research/HOLDOUT_PRE_REG.md) (`v2.2`) y enmienda `v2.2.1` incorporando el **rebalanceo diferido 50/50 en flip de `ST_1d`** (`rebalance_pending = true` hasta quedar ambas billeteras flat, garantizando `0` cierres forzados).
* **Corrida única oficial y autopsia (`commit 89f7b73`):**
  * Ejecución única sobre `data/market.db` (`2023-10-01 → 2026-10-06`, resolución intra-vela `1m` con 4-Point Path pesimista y fricción realista).
  * Autopsia retrospectiva `2018–2026` desagregada por sleeve y activo (`temp/reportes_html/autopsia_full_2018_2026_v221.html`).

---

## 3. Resultados reales

### Portafolios congelados en Holdout (`2023-10-01 → 2026-10-06`)

| Candidata | Multiplicador | MaxDD | Profit Factor | Veredicto Pre-Reg |
| :--- | :---: | :---: | :---: | :---: |
| **`Cand_Moderado`** (`v2.2.1`) | `1.08x` | `27.1%` | `0.99` | **FAIL** |
| **`Cand_Agresivo`** (`v2.2.1`) | `0.94x` | `59.4%` | `< 1.00` | **FAIL** |

### Descomposición forense por estrategia (causa del fallo)

| Componente | `BTCUSDT` | `ETHUSDT` | `SOLUSDT` | Diagnóstico |
| :--- | :---: | :---: | :---: | :--- |
| **`Arq 18` (`8h` breakout)** | **`0.73x`** | **`0.96x`** | **`0.75x`** | Destruyó valor en los 3 activos |
| **`DC` (Tendencia `1d`)** | `1.20x` | `1.86x` | Positivo/defensivo | Único motor que sobrevivió en verde |
| **`C3`** | `1.04x` | — | — | Neutro / aporte marginal |

---

## 4. Hallazgos, Bugs y Autopsia

1. **Colapso de la pata `8h` (`Arq 18`):** perdió dinero en los 3 activos durante el Holdout (`0.73x`, `0.96x`, `0.75x`), neutralizando completamente las ganancias de la tendencia diaria `1d` (`DC`) y exponiendo que la mayor frecuencia `8h` era vulnerable a rangos laterales prolongados y fricción acumulada.
2. **Supervivencia exclusiva del `1d`:** la lógica de tendencia diaria simple (`DC`) fue la única que terminó en verde (`1.20x BTC`, `1.86x ETH`) pese a un régimen muy distinto al de entrenamiento.
3. **Valor del protocolo pre-registrado:** archivar formalmente el `FAIL` doble en [HOLDOUT_RESULT_v2.2.1.md](../../research/HOLDOUT_RESULT_v2.2.1.md) sin tocar parámetros post-hoc evitó desplegar un portafolio perdedor y dejó el período `2023-10 → 2026-10` marcado como consumido en `BTC/ETH/SOL`.
4. **Bugs menores corregidos en scripts de autopsia:** corrección en `dc_autopsy_2023_2026` para leer el `Open` real de la vela `1m` en `EntryTime/ExitTime` en lugar del `Close` diario y usar constantes `venue.ExitReason*`.

---

## 5. Decisiones derivadas y Enlaces

* **Decisión formal:** [DEC-031 — Protocolo de Holdout Pre-Registrado y Consumo Irreversible](../decisiones/DEC-031-holdout_sellado_y_consumo.md)
* **Registro de casos fallidos:** [EXPERIENCIAS_FALLIDAS.md](../EXPERIENCIAS_FALLIDAS.md) (`Arq 18 8h`)
* **Documentos oficiales del ciclo:** [HOLDOUT_PRE_REG.md](../../research/HOLDOUT_PRE_REG.md) · [HOLDOUT_RESULT_v2.2.1.md](../../research/HOLDOUT_RESULT_v2.2.1.md)
* **Siguiente paso derivado:** rediseñar desde cero el ciclo `v3` alrededor de reglas `1d` ultra-simples (`2–3` condiciones máx.) y stops adaptativos por `ATR` ([CAP-033](CAP-033-fase_3_research_v3.md)).
