# Diccionario Oficial de Indicadores y Reglas — `sr-aurum`

> **Catálogo vigente:** 33 `IndicatorKind` causales certificados en `pkg/indicators/`, cableados en `FeatureStore`, `internal/runtime/compiler.go` y `internal/sweeper/cache.go`.
> **Invariantes:** Todos los indicadores son **100% causales** (Invariante 1: operan exclusivamente sobre velas cerradas, invariantes por truncamiento) y **Zero-Alloc** en su versión `*Into` (Invariante 2).

---

## 1. Catálogo de Indicadores (`features:` en YAML)

### A. Series Base (Precio y Volumen)

| `kind` | Parámetros YAML | `Offset` (warmup) | Rango / Unidades | Descripción y uso típico |
| :--- | :--- | :---: | :--- | :--- |
| `CLOSE` | *(ninguno)* | `0` | Precio (USD) | Precio de cierre de vela cerrada. Base para comparaciones contra medias y canales (`close > ema`). |
| `HIGH` | *(ninguno)* | `0` | Precio (USD) | Precio máximo de vela cerrada. Útil para detectar rechazos de mecha (`high > bb_upper AND close < bb_upper`). |
| `LOW` | *(ninguno)* | `0` | Precio (USD) | Precio mínimo de vela cerrada. Útil para absorción en soporte (`low < bb_lower AND close > bb_lower`). |
| `VOLUME` | *(ninguno)* | `0` | Moneda base | Volumen crudo de la vela. No estacionario entre activos; preferir `VOLUME_RATIO` para reglas portables. |

### B. Tendencia

| `kind` | Parámetros YAML | `Offset` (warmup) | Rango / Unidades | Descripción y uso típico |
| :--- | :--- | :---: | :--- | :--- |
| `SMA` | `period` | `period - 1` | Precio (USD) | Media móvil simple sobre `close`. Filtro macro lento (`SMA 200`). |
| `EMA` | `period` | `period - 1` | Precio (USD) | Media móvil exponencial sobre `close`. Cruces rápidos/medios y filtro direccional en `1d`/`4h`. |
| `WMA` | `period` | `period - 1` | Precio (USD) | Media móvil ponderada linealmente (pesos `1..N`). Más reactiva que `SMA`. |
| `PSAR` | `step`, `max_step` | `1` | Precio (USD) | Parabolic SAR de Wilder (`0 < step < max_step`). Nivel de reversión/trailing (`cross_above(close, psar)`). |
| `SUPERTREND` | `period`, `mult` | `period` | Precio (USD) | Línea dinámica de soporte/resistencia basada en ATR de Wilder (`period >= 1`, `mult > 0`). |
| `SUPERTREND_DIR` | `period`, `mult` | `period` | `+1.0` / `-1.0` | Dirección discreta del Supertrend (`+1` alcista, `-1` bajista). Uso: `gt "0"`, `lt "0"`, `cross_above "0"`, `cross_below "0"`. |

### C. Momentum y Osciladores

| `kind` | Parámetros YAML | `Offset` (warmup) | Rango / Unidades | Descripción y uso típico |
| :--- | :--- | :---: | :--- | :--- |
| `RSI` | `period` | `period` | `0 .. 100` | Relative Strength Index de Wilder. Pullbacks (`cross_above "35"`), sobrecompra (`gt "70"`). |
| `WILLR` | `period` | `period - 1` | `-100 .. 0` | Williams %R. Ver nota D2 abajo sobre umbrales negativos en `params`. |
| `MACD_LINE` | `fast_period`, `slow_period`, `sig_period` | `slow_period + sig_period - 2` | Diferencia de precio | `EMA(fast) - EMA(slow)` (exige `fast_period < slow_period`). Cruce contra `MACD_SIGNAL` o `"0"`. |
| `MACD_SIGNAL` | `fast_period`, `slow_period`, `sig_period` | `slow_period + sig_period - 2` | Diferencia de precio | `EMA(MACD_LINE, sig_period)`. Línea de señal para cruces con `MACD_LINE`. |
| `MACD_HIST` | `fast_period`, `slow_period`, `sig_period` | `slow_period + sig_period - 2` | Diferencia de precio | Histograma `MACD_LINE - MACD_SIGNAL`. Impulso (`gt "0"`, `lt "0"`). |
| `STOCH_K` | `period`, `stoch_k_slow`, `stoch_d_period` | `period + stoch_k_slow + stoch_d_period - 3` | `0 .. 100` | Estocástico `%K`. Con `stoch_k_slow: 1, stoch_d_period: 1` equivale exactamente a `WILLR(period) + 100`. |
| `STOCH_D` | `period`, `stoch_k_slow`, `stoch_d_period` | `period + stoch_k_slow + stoch_d_period - 3` | `0 .. 100` | Línea lenta `%D` (SMA de `%K`). Cruces `cross_above(stoch_k, stoch_d)`. |

### D. Volatilidad, Canales y Fuerza de Tendencia

| `kind` | Parámetros YAML | `Offset` (warmup) | Rango / Unidades | Descripción y uso típico |
| :--- | :--- | :---: | :--- | :--- |
| `ATR` | `period` | `period` | Precio (USD) | Average True Range de Wilder. No comparable entre niveles de precio distintos; preferir `ATR_PCT`. |
| `ATR_PCT` | `period` | `period` | `%` (`>= 0`) | `ATR / Close * 100`. Volatilidad relativa comparable cross-asset y multi-año (`atr_pct < "4.0"`). |
| `BB_UPPER` | `period`, `mult` | `period - 1` | Precio (USD) | Banda superior de Bollinger (`SMA + mult * std`). Breakouts o rechazo de extremos. |
| `BB_MIDDLE` | `period`, `mult` | `period - 1` | Precio (USD) | Banda central de Bollinger (`SMA`). Objetivo clásico de reversión a la media. |
| `BB_LOWER` | `period`, `mult` | `period - 1` | Precio (USD) | Banda inferior de Bollinger (`SMA - mult * std`). Absorción / sobreventa. |
| `DONCHIAN_UPPER` | `period` | `period` | Precio (USD) | Máximo de las `period` barras **previas** `[i-period .. i-1]`. Sin auto-inclusión → habilita `close > donchian_upper`. |
| `DONCHIAN_MID` | `period` | `period` | Precio (USD) | Punto medio `(DONCHIAN_UPPER + DONCHIAN_LOWER) / 2`. Salida intermedia para shorts. |
| `DONCHIAN_LOWER` | `period` | `period` | Precio (USD) | Mínimo de las `period` barras **previas** `[i-period .. i-1]`. Ruptura bajista o salida Turtle (`close < donchian_lower`). |
| `KELTNER_UPPER` | `period`, `mult` | `period` | Precio (USD) | `EMA(period) + mult * ATR(period)`. Combinado con `BB_UPPER` detecta compresión (*squeeze*). |
| `KELTNER_MID` | `period`, `mult` | `period` | Precio (USD) | `EMA(period)` alineada con `Offset = period`. Salida a la media del canal. |
| `KELTNER_LOWER` | `period`, `mult` | `period` | Precio (USD) | `EMA(period) - mult * ATR(period)`. Combinado con `BB_LOWER` detecta compresión (*squeeze*). |
| `ADX` | `period` | `2 * period - 1` | `0 .. 100` | Fuerza de tendencia sin dirección. Tendencia (`adx > "20"`), lateral (`adx < "22"`). |
| `PLUS_DI` | `period` | `period` | `0 .. 100` | Componente direccional alcista `+DI` de Wilder (`plus_di > minus_di`). |
| `MINUS_DI` | `period` | `period` | `0 .. 100` | Componente direccional bajista `-DI` de Wilder (`minus_di > plus_di`). |

### E. Volumen

| `kind` | Parámetros YAML | `Offset` (warmup) | Rango / Unidades | Descripción y uso típico |
| :--- | :--- | :---: | :--- | :--- |
| `VOLUME_SMA` | `period` | `period - 1` | Moneda base | Media móvil simple del volumen. |
| `VOLUME_RATIO` | `period` | `period - 1` | Ratio (`>= 0`) | `VOLUME / VOLUME_SMA(period)` (devuelve `0.0` si `SMA == 0`). Estacionario y portable (`vol_ratio > "1.3"`). |

---

## 2. Operadores AST (`entry_rule` y `exit_rule`)

- **Lógicos:** `and` (`children: [...]`), `or` (`children: [...]`), `not` (`child: {...}`).
- **Comparación:** `gt` (`>`), `lt` (`<`), `cross_above` (cruce alcista entre vela `t-1` y vela cerrada `t`), `cross_below` (cruce bajista).
- **Timeframes soportados:** `1m`, `5m`, `15m`, `30m`, `1h`, `4h`, `1d` (combinables en una misma estrategia; siempre se lee la última vela cerrada de cada timeframe).

---

## 3. Gestión de Riesgo (`risk:`)

| Campo YAML | Obligatorio | Descripción |
| :--- | :---: | :--- |
| `fixed_stop_capital_pct` | **Sí (Acuerdo D6)** | Stop Loss fijo como tasa del capital (`"0.05"` = 5%). |
| `tp_stages` | Opcional | Lista de escalones `{target_capital_roi, reaction, close_pct, move_to_breakeven}`. Reacciones: `CLOSE_100_PCT`, `CLOSE_PARTIAL_PCT`, `MOVE_SL_TO_BE`, `CANCEL_REMAINING`. |
| `trailing_activation_roi` / `trailing_distance_roi` | Opcional | Trailing Stop por ROI (`"0"` desactiva). |
| `ratchet_steps` | Opcional | Lista de `{trigger_capital_roi, lock_capital_roi}` para bloquear pisos de ganancia progresivos. |
| `dca_levels` | Opcional | Lista de `{drop_capital_roi, weight_pct}` para entradas escalonadas (subordinadas al SL global). |

---

## 4. Notas Prácticas del Contrato YAML (`D2` / `D5`)

1. **Constantes entrecomilladas (D2):** en `entry_rule` y `exit_rule`, los literales numéricos en `left`/`right` deben ir como string entrecomillado (`right: "0"`, `right: "72"`, `right: "-85"`).
2. **Parámetros `decimal` y `rate` no negativos (D2):** en la sección `params:`, los tipos `decimal` y `rate` no admiten valores negativos. Si necesitás barrer umbrales de Williams %R (`-100..0`), usá `STOCH_K` con `stoch_k_slow: 1, stoch_d_period: 1` y umbrales positivos (`0..100`), que es matemáticamente idéntico a `WILLR + 100`.
3. **Perfiles separados por venue (D5):** `PlanSweep` valida todos los sleeves del perfil contra la ventana `[load_start, end)` del sweep. Como `spot` (`2018-09-01`) y `usdm_perp` (`2020-01-01`) tienen distinta historia inicial en `data/market.db`, mantener los sleeves `spot` y `usdm_perp` en perfiles separados.
4. **Warmup para indicadores `1d`:** asegurarse de que `window.warmup_days` en el sweep sea mayor al `Offset` del indicador diario más lento (ej. `warmup_days: 120` para `1d:EMA(100)`).

---

## 5. Plantilla Mínima de Referencia

```yaml
features:
  - {id: "close_1d",     kind: "CLOSE",          timeframe: "1d"}
  - {id: "ema_1d",       kind: "EMA",            timeframe: "1d", period: "$ema_macro"}
  - {id: "close_4h",     kind: "CLOSE",          timeframe: "4h"}
  - {id: "dc_up_4h",     kind: "DONCHIAN_UPPER", timeframe: "4h", period: "$dc_entry"}
  - {id: "vol_ratio_4h", kind: "VOLUME_RATIO",   timeframe: "4h", period: 20}

entry_rule:
  op: "and"
  children:
    - {op: "gt", left: "close_1d",     right: "ema_1d"}
    - {op: "gt", left: "close_4h",     right: "dc_up_4h"}
    - {op: "gt", left: "vol_ratio_4h", right: "$vol_mult"}

risk:
  fixed_stop_capital_pct: "$sl_pct"
  trailing_activation_roi: "0"
  trailing_distance_roi: "0"
  ratchet_steps:
    - {trigger_capital_roi: "0.06", lock_capital_roi: "0.015"}
  tp_stages:
    - {target_capital_roi: "0.05", reaction: "CLOSE_PARTIAL_PCT", close_pct: "0.40", move_to_breakeven: true}
  dca_levels: []
```
