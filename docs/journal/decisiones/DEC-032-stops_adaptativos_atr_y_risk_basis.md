# DEC-032 — Stops Adaptativos por ATR y `risk_basis` (`CAPITAL_ROI` vs `PRICE_PCT`)

* **ID:** `DEC-032`
* **Fecha:** `2026-11-28`
* **Estado:** `Vigente`
* **Capítulos relacionados:** [CAP-033](../capitulos/CAP-033-fase_3_research_v3.md), [CAP-034](../capitulos/CAP-034-fase_3_conclusiones_y_cierre.md)

---

## 1. Contexto / Dilema
En `v2`, los Stop Loss y Trailing dependían exclusivamente de porcentajes fijos sobre el margen (`CAPITAL_ROI`), lo cual generaba dos problemas:
1. Un `%` fijo no se adapta a regímenes de volatilidad distintos ni a activos con volatilidades muy dispares (`BTC` vs `SOL` vs `PAXG`).
2. Al pasar una estrategia de `1x` a `2x`, un SL de `10%` sobre margen equivalía a `5%` de movimiento de precio, obligando a recalcular manualmente todos los parámetros de salida.

## 2. Decisión
1. Incorporar soporte nativo de **Stop Loss inicial y Chandelier Trailing por múltiplos de `ATR`** (`stop_atr_mult`, `chandelier_atr_mult`, `atr_feature_id`, `commit 1f1a962`).
2. Incorporar **`risk_basis: "CAPITAL_ROI" | "PRICE_PCT"`** (`commit 59e5489`), convirtiendo en tiempo de compilación (`compileRiskConfig` y `validateCellD6StopCap`) los porcentajes de precio a ROI de margen (`rate * leverage`) sin costo en runtime y manteniendo intacto el **tope duro del `30%` sobre margen para `leverage > 1`** (Acuerdo D6 / Invariante 12).

## 3. Evidencia empírica
* Validado con `go test -race` (`atr_stop_test.go`, `exits_atr_test.go`, `risk_basis_test.go`), `0 allocs/op` en `TradingLoop` y `0%` lookahead.
* En `risk_basis_test.go`, `SL=0.10` con `PRICE_PCT` produce exactamente el mismo precio técnico de stop (`$90.00` desde `$100.00`) en `1x` y `2x`, mientras `SL=0.16` en `2x` (`32%` margen) es rechazado por Acuerdo D6.

## 4. Consecuencias y Excepciones
* Todas las plantillas previas sin `risk_basis` conservan `CAPITAL_ROI` por retrocompatibilidad total.
* Aunque el motor soporta ambos mecanismos de stop, en **`v4` direccional lento (`V4-B`)** se priorizará **Volatility Targeting** en lugar de stops apretados (ver [DEC-035](DEC-035-giro_v4_primas_vol_target_y_dsr.md)), reservando los stops por nivel/ATR para estrategias *Event-Driven* como `V4-C` (*Liquidity Sweeps*).
