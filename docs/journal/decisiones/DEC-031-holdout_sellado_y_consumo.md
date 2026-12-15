# DEC-031 — Protocolo de Holdout Pre-Registrado y Consumo Irreversible

* **ID:** `DEC-031`
* **Fecha:** `2026-11-26`
* **Estado:** `Vigente`
* **Capítulos relacionados:** [CAP-032](../capitulos/CAP-032-fase_3_research_v2.md), [CAP-033](../capitulos/CAP-033-fase_3_research_v3.md)

---

## 1. Contexto / Dilema
Al evaluar estrategias candidatas sobre ventanas históricas o activos nuevos, existe la tentación recurrente de "ajustar un parámetro y volver a correr" cuando el Holdout falla, convirtiendo silenciosamente el examen final en un conjunto de entrenamiento más (*data snooping*).

## 2. Decisión
Todo Holdout oficial en `sr-aurum` debe:
1. **Pre-registrarse en Git con commit explícito** (`docs/research/HOLDOUT_PRE_REG_*.md`) fijando reglas, parámetros, fricción, universo y criterios numéricos de `PASS`/`FAIL` **antes** de leer un solo precio del Holdout.
2. **Ejecutarse una única vez** y archivarse formalmente en `docs/research/HOLDOUT_RESULT_*.md` sea `PASS` o `FAIL`.
3. **Considerarse consumido permanentemente** tras esa corrida única: los períodos o activos vistos jamás vuelven a calificar como Holdout virgen.

## 3. Evidencia empírica
* **Holdout `v2.2.1` (`commit 6fd215f` → `89f7b73`):** detectó a tiempo el `FAIL` doble (`Cand_Moderado 1.08x PF 0.99`; `Cand_Agresivo 0.94x DD 59.4%`), consumiendo `2023-10-01 → 2026-10-06` en `BTC/ETH/SOL`.
* **Holdout `v3` (`commit 28f6e3e` → `c1df231`):** detectó a tiempo que `ONLY_A_100` perdía `7/7` en Calmar vs `B&H` y `MINI_SW_50` empeoraba `7/7`, consumiendo `XRPUSDT`, `PAXGUSDT`, `MELI`, `GLD`, `QQQ`, `VT` y `JNJ`.

## 4. Consecuencias y Excepciones
* Para el ciclo `v4`, ningún período histórico cripto hasta `2026-10` ni ninguno de los 7 activos `v3` puede usarse como Holdout virgen: pasan a ser **datos de desarrollo/control**.
* El único Holdout verdaderamente virgen hacia adelante es **prospectivo** (datos futuros en *Shadow Live* y *Micro-Live* sobre Binance Mainnet tras congelar el código).
