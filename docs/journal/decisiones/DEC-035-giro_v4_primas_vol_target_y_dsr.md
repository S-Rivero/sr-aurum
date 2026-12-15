# DEC-035 — Giro `v4`: De Grid Search + Stops Apretados a Primas Estructurales, Vol-Targeting y DSR

* **ID:** `DEC-035`
* **Fecha:** `2026-11-28`
* **Estado:** `Vigente`
* **Capítulos relacionados:** [CAP-034](../capitulos/CAP-034-fase_3_conclusiones_y_cierre.md)

---

## 1. Contexto / Dilema
Tras dos fallos consecutivos en Holdout (`v2.2.1` y `v3`) usando combinaciones de indicadores técnicos optimizados por grid search con posicionamiento binario (`0%/100%`) y stops ajustados (`DC10`, `SL 2.5 ATR`), surgió la pregunta de si `v4` debía hacer *Feature Discovery* masivo (`25–40` variables OHLCV con `Triple-Barrier` y filtro `≥75%` de folds) o cambiar de paradigma hacia hipótesis económicas acotadas.

## 2. Decisión
Adoptar un **cambio de paradigma completo** para `Fase 4` y `Ciclo v4`:
1. **Abandonar grid search fino, sizing binario, stops apretados en tendencia y minería masiva de 40 features.**
2. **Pasar a confirmación de `≤ 3` hipótesis económicas fijas** (parámetros canónicos definidos *a priori*, cero optimización fina), en orden secuencial:
   * **`V4-A` (Carry / Funding Delta-Neutral `8h`):** `BTC/ETH` Spot+Perp `1x` y **`COIN-M`** (sin liquidación al alza), medido **solo post-2022** (controlando efecto Ethena) contra tasa libre `4.5%`.
   * **`V4-B` (TSMOM Lento Continuo + Volatility Targeting + Buffer `±15%` `1d`):** `EWMAC (16/64, 32/128, 64/256)` pesos iguales + *Crowding Overlay* de Funding, comparado contra **B&H Iso-Volatilidad** y `SMA200`.
   * **`V4-C` (Liquidity Sweeps & Liquidation Reversal `1h/4h`):** barrida de mínimo + mecha + pico de volumen + caída de OI (`data.binance.vision/metrics`), con SL pegado detrás de la mecha (`2.5:1–3:1`).
   * *(Opcional futuro `V4-D`: Cross-Sectional Top-K point-in-time con deslistados si escala el capital).*
3. **Higiene estadística obligatoria:** reemplazar `Triple-Barrier` por **Retorno futuro / Volatilidad ex-ante**; implementar **`trials.db` + Deflated Sharpe Ratio (DSR)** contando todos los intentos desde `v2`; exigir **Calibración Nula** (datos permutados por bloques `<5%` falsos positivos).
4. **Ejecución realista en Fase 4:** implementar **Post-Only Chase (Maker `GTX`)**, validación pre-orden de **`MIN_NOTIONAL` / `LOT_SIZE`**, usar **Testnet solo para plumbing** y **Shadow Live en Mainnet** para auditar paridad exacta y slippage antes de **Micro-Live (`$200–$500`)** con Kill-Switch `CUSUM`.

## 3. Evidencia empírica
* Consenso unánime **5/5** en la auditoría externa (`temp/reportes_html/auditoria_comparativa_5_ias_pre_v4.html`).
* Demostración matemática de que exigir `≥75%` de semestres positivos destruye factores reales de `Sharpe 0.80` (cuya tasa real de semestres positivos es ~68–71%).
* Error estándar del Sharpe anual en 60 días = `±2.46` (confirmar `SR 1.0` al 95% requiere ~2.7 años de live).

## 4. Consecuencias y Excepciones
* Un resultado nulo bien documentado en `V4-A/B/C` se considera un **éxito científico** (evita perder capital real).
* El scalping en `5m` con indicadores clásicos queda fuera de alcance por fricción (`30 bps` taker) y selección adversa.
