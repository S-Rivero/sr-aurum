# Guía de Estrategias y Perfiles — `sr-aurum` (Freeze v2.2.1)

Guía de referencia rápida en castellano claro para el usuario `usr_00000002`. Documenta qué hace cada estrategia congelada, sus parámetros exactos, cuándo se enciende o apaga cada pata y cómo se combinan en los perfiles oficiales pre-Holdout.

> **Base operativa:** Cuenta inicial `<= $500 USD` en Binance (VIP 0 **sin** descuento BNB, modo pesimista de ejecución, activo principal `BTCUSDT`).  
> **Regla de oro de `sr-aurum`:** Todo **LONG** opera en **Spot (`1x`)** para pagar `$0` de funding; todo **SHORT** opera en **USD-M Perp (`2x`)**.  
> **Regla de Stop Loss:** `fixed_stop_capital_pct` mide siempre la pérdida sobre el **capital/margen arriesgado** (`VariaciónPrecio = SL / Leverage`). Ejemplo: un `SL 8%` a `2x` se dispara si el precio sube un `4%` en contra, perdiendo `-8%` del margen asignado a ese sleeve.

---

## 1. Mapa de Archivos (`usr_00000002`)

El usuario `usr_00000002` está completamente separado del laboratorio `usr_00000001` (45 sweeps) y contiene únicamente los artefactos definitivos del Freeze v2.2:

| Tipo | Archivo | Rol | Estado |
|---|---|---|---|
| Plantilla | `config/strategies/users/usr_00000002/strat_00000001@v1.yaml` | **BULL** — `Donchian 1d + ADX > 22` (Spot `1x`) | **Activo** |
| Plantilla | `config/strategies/users/usr_00000002/strat_00000002@v1.yaml` | **BEAR** — `Arq 6 C3` (Perp SHORT `2x`) | **Activo** |
| Plantilla | `config/strategies/users/usr_00000002/strat_00000003@v1.yaml` | **LATERAL** — `Arq 18 8h` (Spot `1x`) | **Activo** |
| Plantilla | `config/strategies/users/usr_00000002/strat_00000004@v1.yaml` | `Keltner 8h + ATR > 3.5%` (Spot `1x`) | **Archivado** (`>= $1.000`) |
| Perfil | `config/profiles/usr_00000002/prof_00000001.yaml` | **`Cand_Moderado`** — Paralelo `50/50` + rebalanceo en flip `ST_1d` | **Candidato Holdout** |
| Perfil | `config/profiles/usr_00000002/prof_00000002.yaml` | **`Cand_Agresivo`** — Switch `0d` `100%` | **Candidato Holdout** |
| Perfil | `config/profiles/usr_00000002/prof_00000003.yaml` | **`Cand_Archivado_35_35_30`** (`$1.000+`) | **Archivado** |

---

## 2. Los 3 Bloques Congelados

### Bloque 1: `BULL` — Donchian `1d` + `ADX > 22` (`strat_00000001@v1`)
* **Qué busca:** Capturar tendencias alcistas fuertes y sostenidas dejando correr la ganancia sin techo fijo (cola derecha).
* **Mercado y apalancamiento:** Spot `1x` (`LONG`).
* **Cuándo ENTRA (al cierre de vela `1d`):**
  1. El precio cierra por encima del máximo de los últimos **25 días** (`CLOSE_1d > DONCHIAN_UPPER(25)`).
  2. Hay tendencia real en diario: **`ADX_1d(14) > 22.0`** (permanece apagada en mercados laterales).
* **Cuándo SALE:**
  * Salida técnica: el cierre diario pierde el mínimo de los últimos **20 días** (`CLOSE_1d < DONCHIAN_LOWER(20)`).
  * Stop Loss fijo: **`-12%`** sobre el capital del sleeve (`-12%` de precio en Spot `1x`).
  * **Sin Take Profit ni Trailing Stop:** En pruebas multi-activo, recortar ganancias con trailing amputó más del 50% del retorno en rallies fuertes (ETH/SOL).

### Bloque 2: `LATERAL` — Arq 18 `8h` (`strat_00000003@v1`)
* **Qué busca:** Generar retornos tácticos cortos durante meses de lateralización/serrucho donde `BULL` y `BEAR` están apagados, pero **solo después de confirmar giro al alza** (no compra cuchillos cayendo).
* **Mercado y apalancamiento:** Spot `1x` (`LONG`).
* **Cuándo ENTRA (al cierre de vela `8h`):**
  1. El mercado diario está sin tendencia: **`ADX_1d(14) < 20.0`** (complemento exacto de `BULL`, con zona muerta de histéresis entre `20` y `22`).
  2. El precio tocó la mitad inferior del canal de Keltner `8h` (`LOW_8h < KC_MID(20, 1.5)`) sin desplomarse por debajo de la banda baja (`CLOSE_8h > KC_LOWER(20, 1.5)`).
  3. Confirmación de giro alcista: **`STOCH_K(21, 1, 1)` cruza hacia arriba el nivel `20.0`**.
* **Cuándo SALE:**
  * Take Profit total: **`+4%`** sobre capital (`CLOSE_100_PCT`).
  * Salida por sobrecompra: `STOCH_K(21) > 80.0`.
  * Stop Loss ajustado: **`-3%`** sobre capital (`-3%` de precio en Spot `1x`).

### Bloque 3: `BEAR` — Arq 6 solo Catalizador `C3` (`strat_00000002@v1`)
* **Qué busca:** Vender rebotes débiles y sin volumen dentro de mercados bajistas confirmados ("dead cat bounce"). Se opera **solo** con el catalizador `C3` porque los trades bajistas sin filtro de volumen débil perdieron en OOS.
* **Mercado y apalancamiento:** USD-M Perp `SHORT 2x`.
* **Cuándo ENTRA (al cierre de vela `4h`):**
  1. Tendencia diaria bajista confirmada: **`SUPERTREND_DIR_1d(10, 3.0) < 0`** y **`ADX_1d(14) > 28.0`**.
  2. El precio rebota hasta la zona alta del canal de Keltner `4h` sin romperlo (`HIGH_4h > KC_MID(20, 1.5)` y `CLOSE_4h < KC_UPPER(20, 1.5)`).
  3. Giro bajista del oscilador: **`STOCH_K(21, 1, 1)` cruza hacia abajo `80.0`**.
  4. **Catalizador `C3` (rebote sin convicción):** **`VOLUME_RATIO_4h(20) < 1.0`** (volumen por debajo del promedio de las últimas 20 velas de 4h).
* **Cuándo SALE:**
  * Stop Loss inicial: **`-8%` de margen** (`+4%` de subida del precio a `2x`).
  * **TP1 parcial:** Al alcanzar **`+10%` de ROI** sobre margen (`-5%` de caída de precio), cierra **`50%`** de la posición y mueve el Stop Loss del resto a **Breakeven (`0%`)**.
  * **Trailing Stop:** Se activa al llegar a **`+16%` de ROI** sobre margen con distancia de **`6%`** de ROI.
  * Salida técnica: `STOCH_K(21) < 15` o `CLOSE_4h` cruza hacia arriba `KC_UPPER(20, 1.5)`.

---

## 3. ¿Cuándo Se Activa Cada Pata? (Matriz de Régimen Diario)

| Régimen Diario (`1d`) | `ST_1d` | `ADX_1d(14)` | Pata Activa en `Cand_Moderado` (`50/50`) | Pata Activa en `Cand_Agresivo` (`Switch 100%`) |
|---|---|---|---|---|
| **Tendencia Alcista Fuerte** | `> 0` | `> 22` | Spot `$250` -> **`BULL`** · Perp `$250` -> *Cash* | `100%` (`$500`) en Spot -> **`BULL`** |
| **Zona Muerta / Transición** | Cualquiera | `20 .. 22` | *Cash* (no abre nuevas entradas) | *Cash* (no abre nuevas entradas) |
| **Lateral / Serrucho** | Cualquiera | `< 20` | Spot `$250` -> **`LATERAL`** · Perp `$250` -> *Cash* | `100%` (`$500`) en Spot -> **`LATERAL`** *(si no hay short abierto)* |
| **Tendencia Bajista Fuerte** | `< 0` | `> 28` | Spot `$250` -> *Cash* · Perp `$250` -> **`BEAR 2x`** | `100%` (`$500`) en Perp -> **`BEAR 2x`** |
| **Bajista Moderada** | `< 0` | `22 .. 28` | Spot `$250` -> *Cash* *(salvo breakout Donchian)* · Perp `$250` -> *Cash* | *Cash* (espera confirmación `ADX > 28` para `BEAR`) |

> **Nota sobre exclusividad Spot:** Como `BULL` exige `ADX_1d > 22` y `LATERAL` exige `ADX_1d < 20`, **nunca pueden disparar una entrada simultáneamente**. Ambas comparten limpiamente la misma billetera Spot sin conflicto de margen.

---

## 4. Comparativa de los 2 Perfiles Candidatos (`$500 USD`)

### `Cand_Moderado` (`usr_00000002/prof_00000001`) — Paralelo `50/50` con Rebalanceo en Flip `ST_1d`
* **Estructura:** Arranca `50/50` (`$250` en billetera Spot `[BULL | LATERAL]` + `$250` en billetera Perp `BEAR 2x`).
* **Regla de Rebalanceo (Enmienda `v2.2.1`):** Cada vez que `Supertrend 1d (10, 3)` cambia de signo al cierre diario (`ST_1d[t] != ST_1d[t-1]`, ~7 veces por año), se igualan ambas billeteras al **`50% / 50%`** del capital total mediante transferencia interna gratuita en Binance.
* **Regla operativa con posición abierta:** Si al momento del flip de `ST_1d` alguna billetera tiene una posición abierta (capital/margen bloqueado), **NO se cierra a la fuerza**; queda un flag `rebalance_pending = true` y se iguala a `50/50` en el primer día en que ambas billeteras estén **flat** (sin posición abierta).
* **Ventajas:** Muy pocas transferencias (~7/año, `$0` costo), drawdown máximo muy contenido (`22.5%` en IS+OOS BTC con `3.35x / +45.1% CAGR / Calmar 2.00`; `2.90x / Calmar 1.56` en SOL), y `49/50` de las peores rachas iniciales en Monte Carlo terminan en verde.
* **Riesgo por stop:** Un SL en `BEAR` (`-8%` de la billetera Perp) impacta solo **`-4%`** de la cuenta total.

### `Cand_Agresivo` (`usr_00000002/prof_00000002`) — Switch `0d` `100%`
* **Estructura:** Mueve el `100%` del capital (`$500`) según `SUPERTREND_DIR_1d(10, 3)`: si `> 0`, todo a Spot (`BULL` | `LATERAL`); si `< 0`, todo a Perp (`BEAR 2x`), operando `LATERAL` si `ADX < 20` sin short activo.
* **Ventajas:** Casi duplica el retorno compuesto respecto a `Moderado` con el mismo Calmar (`~1.86`).
* **Costo / Riesgo:** Requiere transferencias Spot <-> Futuros al cambiar `ST_1d`, tolera drawdowns más profundos (`~41%` en IS+OOS BTC, `P95` Monte Carlo `~57%`), y un SL en `BEAR` impacta **`-8%`** de la cuenta total.

### `Cand_Archivado_35_35_30` (`usr_00000002/prof_00000003`) — Archivado (`>= $1.000`)
* Combina `35% BULL + 35% Keltner 8h (ATR > 3.5%) + 30% BEAR 2x`.
* Se conserva documentado en `usr_00000002` como referencia futura para cuentas `>= $1.000 USD`, pero no compite en el Holdout de `$500` porque el `30%` (`$150`) queda justo frente al `MIN_NOTIONAL` de Binance al partir `TP1` al `50%`, y el umbral fijo `ATR > 3.5%` puede quedar inactivo si baja la volatilidad estructural de BTC.
