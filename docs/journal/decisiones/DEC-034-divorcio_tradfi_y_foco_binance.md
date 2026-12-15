# DEC-034 — Divorcio de TradFi y Foco 100% en Binance Cripto

* **ID:** `DEC-034`
* **Fecha:** `2026-11-28`
* **Estado:** `Vigente`
* **Capítulos relacionados:** [CAP-033](../capitulos/CAP-033-fase_3_research_v3.md), [CAP-034](../capitulos/CAP-034-fase_3_conclusiones_y_cierre.md)

---

## 1. Contexto / Dilema
Durante `v3` se evaluaron simultáneamente criptomonedas (`BTC`, `ETH`, `SOL`, `XRP`, `PAXG`) y acciones/ETFs tradicionales (`SPY`, `TLT`, `KO`, `AAPL`, `NVDA`, `MELI`, `GLD`, `QQQ`, `VT`, `JNJ`) bajo las mismas reglas y costos (`10 bps` fee + `5 bps` slippage), intentando encontrar una estrategia universal.

## 2. Decisión
**Enfocar 100% el desarrollo operativo de `sr-aurum` (Fase 4 y Ciclo `v4`) en el ecosistema Binance Cripto** (`Spot`, `USDT-M` Perps y soporte futuro `COIN-M`), abandonando la búsqueda de estrategias activas de trading diario sobre acciones/ETFs tradicionales.

## 3. Evidencia empírica
* En diseño TradFi (`2011–2026`), `Familia A` perdió fuertemente contra `B&H` y `SMA200` (`SPY 1.50x vs 7.43x`, `AAPL 6.47x vs 36.10x`, `NVDA 8.04x vs 412.6x`).
* En Holdout TradFi (`2011–2026`), hasta `SMA200` puro perdió contra `B&H` en Calmar en `7/7` activos por el régimen secular alcista con rebotes en V de renta variable EE.UU.
* `Familia B` tradicional sin `NVDA` rindió peor que elegir activos al azar (`p = 0.613`) y perdió contra `Equal-Weight` (`1.66x` WFO vs `8.52x`).
* **Consenso externo:** 4 de 5 auditorías cuantitativas (`ChatGPT`, `Opus`, `Carbon`, `Neon`) coincidieron en separar cripto de TradFi; además, las señales diferenciales de `v4` (**Funding Rate, Open Interest, Basis Spot-Perp**) son nativas de Binance Cripto y no existen en acciones.

## 4. Consecuencias y Excepciones
* El cargador Stooq (`LoadStooqDailyCSV`) y `RunDaily` quedan en el repo como herramientas listas y testeadas.
* **Única excepción permitida (aporte de Claude Sonnet):** al evaluar **`V4-B` (*TSMOM lento puro de precio*)**, se podrá correr un control de laboratorio informativo sobre los CSV históricos de `SPY/GLD/TLT` para verificar consistencia de la ley física de tendencia lenta en otros ciclos, **sin operarlo en el bot ni exigirle ganarle en retorno crudo a `QQQ`**.
