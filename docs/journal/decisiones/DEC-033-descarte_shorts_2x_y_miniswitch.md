# DEC-033 — Descarte de Shorts `2x` y Orquestación `Mini-Switch A+D`

* **ID:** `DEC-033`
* **Fecha:** `2026-11-26`
* **Estado:** `Vigente`
* **Capítulos relacionados:** [CAP-033](../capitulos/CAP-033-fase_3_research_v3.md)

---

## 1. Contexto / Dilema
Para monetizar mercados bajistas sin quedar 100% en Cash cuando la pata alcista (`Familia A`) estaba flat, se investigó agregar una pata `SHORT` direccional en Perps (`Familia D`), primero a `2x` y luego a `1x` en modo asimétrico (`MINI_SW_50`: `100% A` cuando `A` está abierta, `50% D 1x` cuando `A` está flat, `0` cierres forzados).

## 2. Decisión
**Descartar definitivamente** del roadmap operativo tanto:
1. Los **shorts direccionales apalancados `2x`** (`Familia D 2x`).
2. El esquema **`MINI_SW_50` (`A + D Short 1x`)** y cualquier regla que intente shortear activos por simple ausencia de tendencia alcista.

## 3. Evidencia empírica
* **`Familia D 2x` (Paso 3):** en `BTCUSDT` terminó en **`0.30x` con `MaxDD 82.7%`** por *volatility drag* y colapsó bajo `Lag +1d`.
* **`MINI_SW_50` (Holdout Virgen `v3`, tras corregir el bug de día de cierre en `commit c1df231`):** empeoró a `ONLY_A_100` en **7 de 7 activos vírgenes** (`XRP 0.59x vs 0.61x`, `PAXG 1.20x vs 1.21x`, `MELI 1.24x vs 2.41x`, `GLD 1.37x vs 1.43x`, `QQQ 1.64x vs 2.30x`, `VT 0.63x vs 0.79x`, `JNJ 0.96x vs 1.41x`), aumentando el Drawdown en absolutamente todos los casos.

## 4. Consecuencias y Excepciones
* El código de `portfolio.RunMultiSleeve` permanece en el repositorio (corregido y testeado) como herramienta de portafolio genérica, pero no se promueve `MINI_SW_50` a Fase 4 ni a `v4`.
* **Única excepción permitida para posiciones cortas en `v4`:** shorts **`1x` cubiertos / delta-neutral** dentro de estrategias de **Carry / Basis (`V4-A`, especialmente `COIN-M`)** donde el objetivo es cobrar Funding Rate, nunca apostar direccionalmente a la baja en mercados laterales.
