# Registro de Experiencias Fallidas (`sr-aurum`)

> **Regla de lectura obligatoria:** antes de proponer una nueva estrategia, filtro o protocolo estadístico, consultar esta tabla. Cada fila representa algo que ya fue testeado con rigor en `sr-aurum` y **refutado con datos reales**. No volver a repetirlo sin cambiar el fundamento de fondo.

---

## 1. Estrategias y Arquitecturas Descartadas

| Experiencia / Estrategia | Ciclo | Por qué parecía prometedora | Qué la mató (datos reales) | Regla aprendida |
| :--- | :---: | :--- | :--- | :--- |
| **`Arq 18` (`8h` breakout)** dentro de `v2.2.1` | `v2.2.1` | Buen desempeño IS/OOS en el portafolio multi-sleeve. | En Holdout oficial (`2023-10 → 2026-10`) perdió en los 3 activos (`BTC 0.73x`, `ETH 0.96x`, `SOL 0.75x`), arrastrando al portafolio a `FAIL` (`1.08x PF 0.99` Mod / `0.94x DD 59.4%` Agr). | Evitar breakouts `8h` con sobre-frecuencia frente a señales diarias limpias. |
| **Familia C (`Volatility Breakout 1d`)** | `v3` | `MedDD 14.9%` y `Med BEAR 0.0%` en 36 folds semestrales. | Correlación `+0.85` con Familia A pero captura BULL mucho menor (`+7.2%` vs `+19.1%`). | Dominada por Familia A; no agrega diversificación real. |
| **Familia D (`Bear-ATR Short Perp 2x`)** | `v3` | En folds 180d logró `Med BEAR +49% a +57%` y `Corr(A,D) = -0.14`. | En Paso 3 continuo destruyó BTC (`0.30x`, `DD 82.7%`) por *volatility drag* y colapsó con `Lag +1d`. | **No operar shorts apalancados `2x`** en cripto direccional ([DEC-033](decisiones/DEC-033-descarte_shorts_2x_y_miniswitch.md)). |
| **Familia B (`Dual Momentum Top-1`)** | `v3` | En folds prometía (`86.7%` pos en Mixta; `49x–79x` en Tradicional). | **Falló todo el Paso 3:** en Mixta `WFO 1.40x (DD 50.7%, Cal 0.13)` pierde vs `SPY B&H 1.97x (Cal 0.56)` y `p=0.078`. En Tradicional era 100% efecto `NVDA (656x)`; sin `NVDA` dio `WFO 1.66x (Cal 0.11)` vs `EW 8.52x (Cal 0.63)` y **peor que elegir activos al azar (`p = 0.613`)**. | Concentrar `100%` en Top-1 sobre 3–5 activos es ruido puro. Controlar siempre outliers tipo `NVDA` y exigir `p < 0.05` contra azar. |
| **Risk Parity (`1/Vol`) + `SMA200` como motor de alpha** | `v3` | Recorta MaxDD a `14.5%–17.1%` y peor semestre a `-5.5%`. | Sin alpha: pierde en Calmar contra `SPY B&H` en Mixta (`2021–2026`) y contra `Equal-Weight` (`7.19x Cal 0.58` vs `3.99x Cal 0.54`) en Tradicional sin `NVDA`. | Conservar solo como herramienta defensiva de preservación de capital, no como motor de alpha. |
| **`ONLY_A_100` (`DC25 + SMA200 + DC10 + SL 2.5 ATR`)** como estrategia general | `v3` | Pasó todos los filtros internos en `BTC` (`8.02x Cal 1.09 p=0.038`) y `ETH` (`4.38x Cal 1.16 p=0.004`). | **Holdout Virgen (`FAIL`):** perdió en Calmar contra `B&H` en **7/7 activos vírgenes** y contra `SMA200` puro en **6/7** (`XRP 0.61x DD 86.1%`, `VT 0.79x`, `PAXG 1.21x vs 2.37x`). | El sizing binario (`0%/100%`) + `DC25` compra techos en altcoins de saltos (`XRP`), y `DC10 + SL 2.5 ATR` saca demasiado temprano en pullbacks sanos ([DEC-035](decisiones/DEC-035-giro_v4_primas_vol_target_y_dsr.md)). |
| **`MINI_SW_50` (`A 100% + D Short 1x 50%`)** | `v3` | En diseño subió `ETH` (`4.38x → 6.46x Cal 1.49`) y `SOL` (`3.25x → 4.58x`). | **Holdout Virgen (`FAIL`):** empeoró a `ONLY_A_100` en **7 de 7 activos vírgenes** (menor retorno y mayor DD en todos). | Shortear cuando un activo queda flat en mercados con drift positivo o squeezes destruye valor ([DEC-033](decisiones/DEC-033-descarte_shorts_2x_y_miniswitch.md)). |

---

## 2. Métodos Estadísticos, Benchmarks e Hipótesis Refutadas

| Qué se planteó | Por qué parecía razonable | Por qué se descartó | Qué se usa en su lugar |
| :--- | :--- | :--- | :--- |
| **Exigir `Calmar > B&H` en activos TradFi univariados (`1x`, cash `0%`)** | Vara intuitiva de "ganarle al mercado". | En `2011–2026` (bull secular con rebotes en V) hasta `SMA200` puro perdió `7/7` en Calmar. Además Calmar sobre 1 solo camino depende de 1–2 caídas (ruido alto). | Comparar contra **B&H Iso-Volatilidad** (mismo riesgo), **`SMA200` puro** y **Sharpe con block bootstrap** + regresión de alfa. |
| **Feature Discovery masivo (`25–40` features OHLCV diarias)** | Dejar que los datos revelen patrones repetitivos. | Con ~5 años diarios y retornos solapados (`H=20d`), `N_eff ≈ 60–125` y 8 criptos correlacionadas `0.8` son `~1.5–2` apuestas reales → potencia estadística casi nula. | **Enfoque dirigido por hipótesis (`≤ 3–5` primas estructurales fijas)** sin grid search fino ([DEC-035](decisiones/DEC-035-giro_v4_primas_vol_target_y_dsr.md)). |
| **Filtro de `≥ 75%` de folds semestrales con el mismo signo** | Garantizar consistencia extrema. | Demostración matemática: un factor real excelente de `Sharpe 0.80` solo da positivo ~68–71% de los semestres → exigir `≥75%` **mata factores reales** y selecciona suerte muestral. | Combinar factores ortogonales + **DSR (Deflated Sharpe)** + **Calibración Nula** + errores agrupados por fecha. |
| **Target `Triple-Barrier (+2 ATR / -1 ATR)` para tendencias continuas** | Evitar lookahead en etiquetado. | La barrera superior `+2 ATR` amputa la cola derecha (de donde sale >80% del retorno en trend) y suma 3 hiperparámetros arbitrarios. | **Retorno futuro normalizado por volatilidad ex-ante** (`r(t→t+H) / (σ_t · √H)`), winsorizado en `[-3, +3]`. |
| **Confiar en `p = 0.038` de permutación simple tras varios ciclos** | `p < 0.05` estándar. | Sin contabilizar el total $M$ de pruebas acumuladas desde `v2`, `p = 0.038` es indistinguible de ruido por *Multiple Testing*. | **Ledger persistente (`trials.db`) + Deflated Sharpe Ratio (DSR) + PBO (CSCV)**. |
| **Usar Binance Testnet para medir slippage o 60d de Paper para probar alpha** | Intuición común antes de poner plata. | El libro de Testnet es ficticio; y en 60 días el error estándar del Sharpe anual es `±2.46` (confirmar `SR 1.0` exige ~2.7 años). | Testnet solo para plumbing API; **Shadow Live en Mainnet** para auditar paridad y slippage real; **Micro-Live** con Kill-Switch `CUSUM`. |

---

## 3. Bugs Críticos Detectados y Blindados

| Bug | Dónde ocurrió | Impacto que casi produce | Corrección y blindaje |
| :--- | :--- | :--- | :--- |
| **Omisión del retorno del día de cierre/SL en `runMiniSwitchAsymmetric`** | `internal/research/portfolio/multisleeve.go` | En la primera corrida del Holdout `v3`, `MINI_SW_50` mostró falsos positivos extremos (`17.69x` en `MELI`, `2.23x` en `XRP`) porque retiraba `capA` antes de cobrar la pérdida del día en que `InPosition` pasaba a `false`. | Corregido en `commit c1df231` aplicando `sa.Return`/`sd.Return` antes de devolver capital a `capFree` + test de regresión `TestRunMultiSleeve_MiniSwitchAppliesExitDayReturn`. |
| **Compatibilidad read-only de `cmd/sweep report` con `research.db` viejas** | `internal/research/report/dashboard.go` | Fallaba al abrir `data/research.db` generadas antes de agregar las 4 columnas operativas (`exposure_pct`, etc.). | Corregido en `commit d6398e7` consultando `PRAGMA table_info(sweep_cell_periods)` antes de armar el `SELECT`. |
