# Research exploratorio: diseño y pre-registro

Plan del research de `docs/research/PROPUESTA_EXPLORATORIO.md` (el mandato).
**Estado: sin aprobar.** No se escribe codigo ni se corre nada hasta que Santi
cierre la seccion 9. Lo escrito aca al momento de la primera corrida es el
pre-registro: un cambio posterior a familias, grillas, ventanas o umbrales no
cuenta como resultado y va a la Fase 6.

**[SANTI]**: decision de Santi (seccion 9; el plan esta escrito con la
recomendacion como supuesto). **[VERIFICAR]**: no se pudo confirmar (seccion
10). Se planifico leyendo codigo y documentos, y con consultas de solo lectura a
`data/` de **solo metadatos** (conteos y fechas por serie): no se leyo ningun
precio ni se calculo nada sobre datos. Los trades de 1.4 son estimaciones. Lo ya
cerrado por Santi no se reabre: drawdown por sleeve, sleeves por perfil, holdout
(c) con plan B, warmups 1,5x, PSAR lento afuera, 17 series de validacion cruzada.

---

## 1. Pre-registro

### 1.1 Corte y particion

- **Corte del holdout: `2023-10-01T00:00:00Z`, exclusivo, para TODA serie** de
  `market.db` y `external.db` (grandes, chicas, oro, validacion cruzada y
  benchmarks). Fecha fija [SANTI S14].
- **Inicio evaluable** de cada (familia, instrumento): primera vela de la serie
  mas el warmup de la PEOR celda de la grilla. Todas las celdas se evaluan sobre
  la misma ventana; si no, la meseta compara ventanas distintas.
- **2/3 y 1/3 sobre el tramo evaluable** [SANTI S11]: descubrimiento y
  verificacion interna. Las fechas de 1.3 quedan fijas en
  `config/research/exploratorio.yaml`.
- En las chicas y en la validacion cruzada no hay particion: una sola ventana,
  parametros fijos (el centro de la meseta), con el warmup de esos parametros.

### 1.2 Familias

Cinco, todas largas, spot, 1x, con reglas que existen hoy (verificado: los cinco
arboles resuelven con `config.loader.resolve`). **Ningun indicador nuevo.**
Total: 102 celdas y 219 corridas de descubrimiento.

| # | Familia | TF | Perfil esperado | Busqueda | Celdas |
|---|---|---|---|---|---|
| H1 | Tendencia diaria por cruce de EMAs | 1d | Agresivo | XAUUSD (`stooq`) | 12 |
| H2 | Tendencia con filtro ADX y stop fijo | 4h | Agresivo | BTC, ETH, PAXG spot | 27 |
| H3 | Momentum MACD con filtro diario (MTF) | 4h + 1d | Agresivo | BTC, ETH spot | 9 |
| H4 | Reversion RSI con filtro diario (MTF) | 1h + 1d | Conservador | BTC, ETH spot | 27 |
| H5 | Reversion a la banda de Bollinger | 1h | Conservador | BTC, ETH spot | 27 |

| # | Regla (`buy` / `sell` / riesgo) | Grilla | Razon estructural |
|---|---|---|---|
| H1 | `ema_cross_up(1d, ema_fast=F, ema_slow=S)` / `ema_cross_down(1d, F, S)` / sin SL ni TP | F en {1, 10, 20}; S en {50, 100, 150, 200} | El trend following diario tiene su registro largo en el oro; los flujos que lo mueven (bancos centrales, inflacion, tasas reales) persisten meses |
| H2 | `and(ema_trend(4h, ema_period=N), adx_strong_trend(4h, adx_period=14, adx_trend_threshold=T))` / `ema_cross_down(4h, ema_fast=1, ema_slow=N)` / `sl_pct=S` | N en {30, 60, 120} (5, 10 y 20 dias); T en {20, 25, 30}; S en {0.05, 0.08, 0.12} | En cripto las tendencias de dias a semanas se alimentan de flujo minorista y apalancamiento; el ADX saca los rangos, donde la tendencia pierde por serrucho |
| H3 | `and(macd_cross_up(4h, f, s, g), vwap_above(1d, volume_period=P))` / `macd_cross_down(4h, f, s, g)` / sin SL | (f, s, g) en {(8, 17, 9), (12, 26, 9), (24, 52, 18)}; P en {20, 50, 100} | El momentum de corto plazo paga solo a favor de la tendencia mayor |
| H4 | `and(rsi_oversold_reversal(1h, rsi_period=R, rsi_os=O), vwap_above(1d, volume_period=50))` / `rsi_overbought(1h, rsi_period=R, rsi_ob=60)` / `sl_pct=S` | R en {7, 10, 14}; O en {25, 30, 35}; S en {0.03, 0.05, 0.08} | En tendencia alcista las caidas intradiarias (liquidaciones) se recompran |
| H5 | `bb_lower(1h, bb_period=B, bb_std=K)` / `vwap_cross_up(1h, volume_period=B)` / `sl_pct=S` | B en {20, 40, 80}; K en {2.0, 2.5, 3.0}; S en {0.03, 0.05, 0.08} | Sobre-reaccion intradiaria: las liquidaciones en cascada alejan el precio de su media y vuelve |

- **H1, F=1:** la EMA(1) es el cierre (verificado con datos sinteticos): "el
  precio cruza la EMA lenta". BTC y ETH no se buscan en H1; se comprueban con
  parametros fijos donde el warmup deje muestra (1.3).
- **H2 cambia respecto de la propuesta:** stop de porcentaje fijo, no por ATR
  (no hay regla de ATR y `RiskSpec` solo tiene `sl_pct`: seria un cambio de
  motor fuera de la tabla). SOL sale y entra PAXG 4h (P2, [SANTI S9]).
- **H4:** RSI y no Williams %R: una familia es una regla; la otra duplica el N.
- **H5 va sin filtro de tendencia a proposito:** mide si la reversion existe por
  si sola, y con warmup de 81 velas es la unica familia medible en las chicas.
- **`vwap_above` y `vwap_cross_up` en vez de `ema_trend`:** el rol `vwap` es una
  media movil de `period` velas ponderada por volumen (`CLAUDE.md` seccion 5: no
  es el VWAP de sesion). Se usa a sabiendas como eso: memoria finita, warmup
  `period + 1`. Un `ema_trend(1d, 50)` pide 400 dias: ETH perderia un tercio de
  su ventana y SOL y XRP quedarian en cero. No sirve para el oro ni las externas
  (sin volumen); por eso H1 usa EMA. Alternativa: plugin de SMA ([SANTI S5] b).

### 1.3 Velas despues del warmup

Pre-corte = minutos pre-corte del store / timeframe (XAUUSD: filas de
`external_daily`). Los huecos de spot quitan ademas unas 7 velas de 4h y 70 de
1h en BTC, y 1 de 4h y 20 de 1h en ETH y PAXG (aproximado, de `known_gaps.yaml`).

| Familia | Instrumento | Pre-corte | Warmup (peor celda) | Evaluables | Desde | Descubrimiento | Corte interno | Verificacion |
|---|---|---|---|---|---|---|---|---|
| H1 | XAUUSD | 13.852 | 1.600 (8 x 200) | 12.252 | 1975-10-07 | 8.168 (32 años) | 2007-12-04 | 4.084 (16 años) |
| H2 | BTC | 11.136 | 960 (8 x 120) | 10.176 | 2019-02-08 | 6.784 (3,10 años) | 2022-03-14 | 3.392 (1,55) |
| H2 | ETH | 6.750 | 960 | 5.790 | 2021-02-08 | 3.860 (1,76) | 2022-11-13 | 1.930 (0,88) |
| H2 | PAXG | 6.771 | 960 | 5.811 | 2021-02-04 | 3.874 (1,77) | 2022-11-12 | 1.937 (0,88) |
| H3 | BTC | 11.136 | 630 (9 x 70; el filtro pide 101 dias) | 10.506 | 2018-12-15 | 7.004 (3,20) | 2022-02-24 | 3.502 (1,60) |
| H3 | ETH | 6.750 | 630 | 6.120 | 2020-12-15 | 4.080 (1,86) | 2022-10-26 | 2.040 (0,93) |
| H4 | BTC | 44.544 | 1.224 (51 dias del filtro; el RSI pide 266) | 43.320 | 2018-10-22 | 28.880 (3,29) | 2022-02-06 | 14.440 (1,65) |
| H4 | ETH | 27.000 | 1.224 | 25.776 | 2020-10-22 | 17.184 (1,96) | 2022-10-08 | 8.592 (0,98) |
| H5 | BTC | 44.544 | 81 | 44.463 | 2018-09-04 | 29.642 (3,38) | 2022-01-21 | 14.821 (1,69) |
| H5 | ETH | 27.000 | 81 | 26.919 | 2020-09-04 | 17.946 (2,05) | 2022-09-22 | 8.973 (1,02) |

Comprobacion con parametros fijos (warmup del centro, una sola ventana):

| Familia | BTC, ETH | SOL, XRP spot (395 dias pre-corte) | DOGE perp (30 dias) |
|---|---|---|---|
| H1 | BTC: 1.456 / 1.056 / 656 / 256 dias con S = 50 / 100 / 150 / 200. ETH: 725 / 325 / 0 / 0 | 0 con cualquier S | 0 |
| H2 | (busqueda) | 2.048 / 1.890 / 1.410 velas 4h con N = 30 / 60 / 120 | 0 (180 velas; el ADX pide 322) |
| H3 | (busqueda) | 1.740 a 2.136 velas 4h | 0 |
| H4 | (busqueda) | 8.256 velas 1h (344 dias) | 0 (el filtro pide 51 dias) |
| H5 | (busqueda) | 9.399 a 9.459 velas 1h | 639 a 699 velas 1h |

Descartado por no dejar muestra: H1 como busqueda en BTC y ETH (con S=200 quedan
256 y 0 dias), todo filtro diario por EMA, y DOGE en todo menos H5.

### 1.4 Trades esperables (estimacion, sin correr nada)

Rango de la grilla y, entre parentesis, el centro. Base: frecuencia de cruces de
una serie contra su media (~0,45 / raiz(n) por vela), fraccion de velas con el
oscilador en zona, y un filtro de tendencia activo la mitad del tiempo.

| Familia, instrumento | Trades por año | Descubrimiento | Verificacion interna |
|---|---|---|---|
| H1 oro, F=1 | 4 a 8 | 130 a 260 | 64 a 128 |
| H1 oro, F=10 o 20 | 0,9 a 2,5 | 29 a 80 | 14 a 40 |
| H1 BTC (comprobacion) | igual | 1 a 32 en toda la ventana, segun S | no hay |
| H2 BTC | 12 a 55 (25 a 32) | 37 a 170 (78 a 100) | 19 a 85 (39 a 50) |
| H2 ETH, PAXG | igual | 21 a 97 (44 a 56) | 11 a 48 (22 a 28) |
| H3 BTC | 20 a 85 (40 a 57) | 64 a 270 (130 a 180) | 32 a 136 (64 a 91) |
| H3 ETH | igual | 37 a 158 (74 a 106) | 19 a 79 (37 a 53) |
| H4 BTC | 12 a 120 (45 a 70) | 40 a 395 (150 a 230) | 20 a 198 (74 a 115) |
| H4 ETH | igual | 24 a 235 (88 a 137) | 12 a 118 (44 a 69) |
| H5 BTC | 25 a 190 (55 a 80) | 85 a 640 (185 a 270) | 42 a 320 (93 a 135) |
| H5 ETH | igual | 51 a 390 (113 a 164) | 25 a 194 (56 a 82) |

### 1.5 Huecos, costos, validacion cruzada y lo que no entra

| Tema | Que se hace |
|---|---|
| Huecos de spot [SANTI S7] | **`on_gap="allow"` en las cinco familias, y la vela incompleta se trata como normal.** Acortar el rango no es opcion (el ultimo hueco comun es 2023-03-24: quedarian 6 meses). Razon, anterior a cualquier resultado: en todos los tramos el spot estaba detenido y el precio sale del hueco donde entro (0,00% a 0,28%, `HUECOS.md`); no hubo precio que perderse ni forma de operar en vivo. Efecto: una vela superior sale con `n_base` menor, una vela de 1h cubierta entera no existe, y la "apertura siguiente" es la de la primera vela posterior al hueco. Cada corrida registra las velas con `n_base` incompleto y los trades a menos de 3 velas de un hueco. Los tramos C de BTC (2018 y 2019, la evidencia mas debil) caen en el descubrimiento de H3, H4 y H5: si un resultado depende de esos meses, el reporte lo dice |
| Costo por lado [SANTI S3] | **0,10% de fee taker + 0,05% de slippage = 15 bps, en todos los instrumentos**; sensibilidad al doble (30 bps). En PAXG cubre el medio spread medido (2,3 bps mediana, 4 bps p95) |
| Oro y DOGE | La regla del oro se valida sobre XAUUSD con el costo de PAXG; el premio de PAXG contra el oro (media 0,04%, desvio absoluto 0,5%) NO se modela y el resultado lo declara. DOGE es perpetuo: va sin funding y se declara |
| Validacion cruzada | Solo H1, parametros del centro, sobre las 14 series `crossval` con `kind: price`, cortadas en el holdout. Las de FRED solo tienen cierre: van con O=H=L=C, y la "apertura siguiente" es el cierre del dia siguiente (un dia de demora, sin look-ahead). Una serie con precio no positivo en la ventana se excluye y se nombra (WTI, [VERIFICAR]). Solo signo y expectativa |
| No entra | Short (spot no lo permite y un perp trae funding), DCA, leverage, funding, fills parciales, minimos de nocional, ledger, `Decimal`, TP, PSAR, SRSI, y cualquier familia o celda fuera de 1.2 |

---

## 2. Cambios a `backtest/simple.py`

Sigue siendo la semilla del SimulatedVenue: no nace otro motor (invariante 6).
Los scripts no tienen logica de decision: cargan, llaman y registran.

```
CostSpec(fee_pct: float, slippage_pct: float)        # frozen; por lado; c = suma
run_backtest(strategy, dfs, cost=CostSpec(0.001, 0.0), *, exposure: float = 1.0,
             trade_start: pd.Timestamp | None = None) -> BacktestResult
equity_curve(close: pd.Series, trades: list[dict], cost: CostSpec,
             exposure: float, start: pd.Timestamp | None) -> pd.Series
```

`BacktestResult` suma `equity` (float, una fila por vela base desde
`trade_start`); cada trade suma `gross_pct` (de fill a fill, sin costos) y
`reason` en {`signal`, `sl`, `tp`, `end`}. El docstring declara que **`float`
vale aca porque no hay dinero ni ledger, y que no se hereda a la Fase 3**.

| # | Cambio (tabla de la propuesta) | Comportamiento | Tests en `tests/test_backtest.py` |
|---|---|---|---|
| M1 | Entrada a la apertura siguiente | `buy[i]` sobre la vela cerrada `i` llena en `open[i+1]`; una señal en la ultima vela no entra. La salida por señal tiene la misma latencia: `sell[i]` llena en `open[i+1]`. SL y TP son ordenes en reposo: se chequean desde la propia vela de entrada contra `low` y `high`; el SL gana el empate (F4.7) | `test_entry_fills_at_next_open`, `test_signal_on_last_candle_does_not_enter`, `test_signal_exit_fills_at_next_open`, `test_sl_can_fire_on_the_entry_candle` (reemplaza a `test_sl_and_tp_are_not_checked_on_the_entry_candle`), `test_trades_are_truncation_invariant` (agregar velas despues de `t` no cambia los trades cerrados antes de `t`) |
| M2 | Equity y drawdown mark-to-market por vela | Fuera de posicion el equity es constante. En posicion, con equity `E0` al entrar: `E_t = E0 x (1 - f + f x (close_t / fill_entrada) x (1 - c))`; al salir, otra vez `x (1 - c)` sobre el fill de salida. `stats["max_drawdown_pct"]` pasa a ser el de esta curva (cierra la deuda de `CLAUDE.md` seccion 5). Una posicion abierta al final se cierra al ultimo cierre con `reason="end"`: entra al equity y no a las metricas por trade | `test_mtm_drawdown_sees_open_excursion` (un trade que cae 20% y cierra ganando: DD 20%, no 0), `test_equity_is_flat_out_of_position`, `test_equity_end_matches_compounded_trades`, `test_open_position_at_end_is_marked` |
| M3 | Fill del SL al peor entre nivel y apertura | Si la vela abre en el nivel o debajo, llena en `open`; si no, en el nivel. El TP llena en el nivel aunque la vela abra por encima (limite maker: pesimista) | `test_sl_gap_fills_at_open`, `test_sl_inside_candle_fills_at_level`, `test_tp_gap_fills_at_level` |
| M4 | Costo por lado = fee + slippage, por instrumento | `c = fee_pct + slippage_pct`, cobrado sobre el nocional de cada lado. NO mueve el precio de fill: asi la lista de trades no depende del costo y el costo de ruptura sale con formula cerrada. El `CostSpec` de cada instrumento lo pasa quien llama. Semilla del `CostModel` (F2.3, F4.9) | `test_fees_are_charged_on_both_sides` (adaptado), `test_slippage_adds_to_fee`, `test_trades_do_not_depend_on_cost` |
| M5 | Exposicion como fraccion del equity | `exposure` en (0, 1]: fraccion del equity que entra en cada trade, el resto en caja a 0%. Fuera de rango, `ValueError` (sin leverage) | `test_exposure_scales_the_trade`, `test_exposure_out_of_range_is_rejected`, `test_default_exposure_is_full` |
| M6 | **Fuera de la tabla** [SANTI S10]: `trade_start` | Indicadores y señales se calculan sobre todo el frame, warmup incluido, pero no se abre posicion por una señal anterior a `trade_start`, y el equity arranca ahi. `None` es el comportamiento de hoy | `test_no_entry_before_trade_start`, `test_indicators_see_candles_before_trade_start` |

Sin M6 el motor opera durante el warmup con indicadores sin converger, y una
posicion abierta ahi tapa las entradas del tramo evaluable; desde el script no
se resuelve sin duplicar el loop. La Fase 4 lo necesita igual (el reloj
historico arranca con el warmup ya cargado).

**Metricas** [SANTI S12]: `src/sr_aurum/backtest/metrics.py`, funciones puras
sobre `(equity, trades)`, con `tests/test_backtest_metrics.py` (casos armados a
mano). Es la semilla de `engine/metrics.py` (Fase 4): sobrevive, y por la regla
de la propuesta lleva tests. Los scripts de barrido y reporte, sin tests.

---

## 3. Sello del holdout

| Pieza | Que hace |
|---|---|
| `config/research/holdout.yaml` | `cutoff: 2023-10-01T00:00:00Z` (exclusivo), `applies_to: all` y una nota con la politica (c). Sin valor por defecto en el codigo: archivo ausente o fecha sin zona es error |
| `src/sr_aurum/research/holdout.py` | Semilla de F6.3; importa `data`, nunca al reves. `load_holdout`, `HoldoutViolation`, `open_sealed`, `load_frames_sealed` y `read_daily_sealed`. Los cargadores validan `end_ms <= cutoff` antes de delegar en `load_frames` y `read_daily`, y despues afirman que ninguna vela devuelta cierra pasado el corte (en las externas, por fecha de fuente y por disponibilidad). **Son la unica puerta de los scripts a `data/`** |
| Orden | El sello y el pre-registro se commitean antes de la primera corrida. El runner anota el commit en cada linea y se niega a correr con el arbol sucio o si `holdout.yaml` o `exploratorio.yaml` difieren de `HEAD` |
| Lo que no cubre | Una persona con `sqlite3` a mano: para eso estan el historial de git y el `strategy-validator` |

**`tests/test_holdout_seal.py`**, con bases en `tmp_path`: (1) un rango que
cruza el corte levanta `HoldoutViolation`, en velas y en externas; uno entero
posterior tambien; `end == cutoff` pasa. (2) La ultima vela de cada timeframe
devuelto cierra en el corte o antes. (3) `holdout.yaml` ausente, mal formado o
sin UTC explicita es error. (4) El archivo versionado carga y su corte es
`2023-10-01T00:00:00Z`: mover la fecha rompe un test y se ve en el diff.
(5) Estatico: ningun archivo de `scripts/exploratorio/` ni de
`src/sr_aurum/research/` (salvo `holdout.py`) nombra `load_frames`,
`read_candles`, `iter_candles`, `read_daily`, `open_market_db`,
`open_external_db`, `sqlite3` ni `tests/fixtures`.

---

## 4. Registro, metricas y benchmarks

**Registro.** `docs/research/exploratorio/corridas.jsonl`, solo se agrega, una
linea por corrida: `run_id` (hash de familia, parametros, instrumento, ventana,
costo y commit), `ts_utc`, `git_commit`, `etapa` (`benchmark`, `descubrimiento`,
`sensibilidad`, `verificacion`, `chicas`, `crossval`, `planB-b`, `planB-a`),
`familia`, `params`, `instrumento`, `tf`, `ventana`, `trade_start`, `on_gap`,
`velas_incompletas`, `trades_junto_a_hueco`, `costo`, `exposure`, `metricas`,
`cuenta_en_N` y `nota`. Una corrida con bug no se borra: se agrega una linea
`anulacion` con su `run_id` y el motivo. **Toda ejecucion sobre `data/` real
queda registrada**; los scripts se desarrollan contra una base sintetica.

**N que pasa a la Fase 6 (F6.4):** `N_celdas` (pares familia y parametros) y
`N_corridas` (celda por instrumento), por familia y total. Cuentan
descubrimiento, verificacion, chicas, validacion cruzada y plan B. No cuentan
los benchmarks ni la sensibilidad de costo (misma celda, no se elige por ella).

| Metrica | Como se calcula (sobre el equity de la ventana y la lista de trades) |
|---|---|
| CAGR, max DD, Calmar | CAGR con dias de calendario; max DD mark-to-market por vela (cierre); Calmar = CAGR / max DD |
| Sharpe | Retornos diarios del equity (ultimo valor de cada dia UTC) en exceso de la letra a 3 meses, anualizado con 365 si hay barra todos los dias (cripto) y con 252 si no (oro, externas). No es un Sharpe por trade |
| Por operacion | Expectativa (media de `pnl_pct` neto a exposicion 1), profit factor (con N), tasa de acierto y payoff juntas, racha maxima de perdidas |
| Tramo plano mas largo | Dias entre maximos del equity |
| CAGR al DD objetivo (20% y 33%, siempre las dos) | Biseccion sobre `exposure` en (0, 1] con `equity_curve` (las señales no se recalculan) hasta que el max DD iguale el objetivo (tolerancia 0,1 punto). Si con exposicion 1 no se llega, se reportan el DD real y el CAGR a 1x |
| Costo de ruptura | Como `neto = (1 + bruto) x (1 - c)^2 - 1` y los trades no dependen de `c`, el costo por lado que anula la expectativa es `c* = 1 - (1 + media(bruto))^(-1/2)` |
| N y Deflated Sharpe | N por familia y total; el Deflated Sharpe es solo informativo |

**Benchmarks**, sobre la ventana exacta de cada (familia, instrumento, tramo),
con los mismos costos y el set completo; para el "CAGR al DD objetivo" el
benchmark es un unico trade con exposicion `f`.

| Benchmark | Calculo | Serie |
|---|---|---|
| 50/50 BTC y oro, trimestral (gate en cripto) | Pesos 50/50 al inicio y al primer cierre de cada trimestre calendario; costo sobre lo que rota; el oro se arrastra sabado y domingo | `spot BTCUSDT` 1d; `stooq:XAUUSD` (lag 1) |
| Comprar y mantener BTC; comprar y mantener oro | De la primera apertura evaluable al ultimo cierre, un costo por lado | las mismas |
| Cripto equiponderada, trimestral | BTC, ETH, SOL, XRP spot; en cada rebalanceo, las que existan en el store | `market.db` |
| S&P 500 | Comprar y mantener `SP500` de FRED. Indice de precio, sin dividendos: subestima algo mas de 1% anual, se declara. Solo cubre ventanas desde ~2016 | `external.db`, serie nueva |
| Letras a 3 meses (piso y tasa libre de riesgo) | Capitaliza `DTB3` dia a dia | `external.db`, serie nueva |
| Regla trivial, destacada | `buy: vwap_above(1d, 200)`, `sell: vwap_cross_down(1d, 200)` en BTC spot, mismo motor y costos, parametros fijos, no suma al N. Es la media de 200 dias ponderada por volumen: una EMA(200) pediria 1.600 dias | `spot BTCUSDT` 1d |
| Retorno real (columna) | CAGR deflactado con `CPIAUCSL`, ultimo dato disponible al inicio y al fin | `external.db`, serie nueva |

En la ventana larga del oro (1975 a 2023) no existen ni BTC ni el `SP500` de
FRED: ahi el gate de H1 es comprar y mantener oro, y el 50/50 se reporta solo en
el tramo comun [SANTI S6]. Series nuevas en `config/data/external.yaml`
[SANTI S13]: `SP500` (`price`) y `DTB3` (`yield`) con los defaults, y `CPIAUCSL`
(`level`, mensual) con `max_gap_days: 35` y `publication_lag_days: 45`, las tres
con `role: control`: cero cambios en `external.py`, `manifest.py` y el esquema.

---

## 5. Umbrales de decision

Parten de la seccion 8 de la propuesta; lo que cambia esta marcado. Todo es
[SANTI S2] y se aprueba antes de correr.

**Centro de la meseta (nuevo; hace operativo el criterio 1).** Para cada celda
se toma la mediana del Calmar de la celda y sus vecinas inmediatas (un paso de
grilla en un parametro). El centro es la celda que maximiza, entre los
instrumentos de busqueda, el segundo mejor de esos valores (con dos
instrumentos, el peor de los dos; en H1, el del oro). Empate: la mas central.
Nunca se elige por el maximo de una celda (invariante 7).

Una familia **pasa en las grandes** si, con 15 bps por lado:

| # | Criterio | Umbral |
|---|---|---|
| 1 | Descubrimiento | El centro supera al benchmark gate de su ventana en Sharpe y en Calmar, con Calmar positivo |
| 2 | Meseta | Al menos 70% de las vecinas inmediatas conservan un Calmar de al menos la mitad del centro (con 6 vecinas, 5). Si el centro cae en un borde, la grilla no se extiende: se anota para la Fase 6 |
| 3 | Verificacion interna | Con los mismos parametros, expectativa positiva y Calmar de al menos la mitad del de descubrimiento. Una mirada por familia |
| 4 | Muestra (**cambia**, P3) | En descubrimiento y por instrumento, al menos **30 trades** en tendencia (H1, H2) y **60** en momentum y reversion (H3, H4, H5); en verificacion interna, un tercio (10 y 20). Por debajo el instrumento es **no medible**: no cuenta ni a favor ni en contra |
| 5 | Mas de un instrumento | 1 a 3 se cumplen con los mismos parametros en al menos dos instrumentos medibles; para H1, en el oro mas expectativa positiva en al menos 60% de las series de validacion cruzada corridas |
| 6 | Costo de ruptura | Al menos 30 bps por lado (el doble del asumido) |
| 7 | Piso (**nuevo**, si se aprueba S6 b) | El CAGR al DD objetivo de su sleeve supera al de las letras en la misma ventana |

**En las chicas** (parametros fijos, P1): una chica es medible con al menos 20
trades (tendencia) o 30 (resto). La familia **pasa** si la expectativa neta del
conjunto de trades de las chicas medibles es positiva, **no pasa** si es cero o
negativa, y es **no medible** si ninguna chica llega al minimo.

| En las grandes | En las chicas | Que se hace |
|---|---|---|
| Pasa | Pasa | Prioridad alta, candidata para la Fase 6 |
| Pasa | No pasa | Prioridad baja y plan B (propuesta, seccion 4) |
| Pasa | No medible | **Nuevo** [SANTI S8]: prioridad media, "sin comprobar en chicas"; sin plan B |
| No pasa | no se corre | Se cae |

Conclusion, como en la propuesta: **GO completo** si pasa alguna de H2 a H5,
**GO reducido** si solo pasa H1, **NO-GO** si no pasa ninguna. El sleeve de cada
familia sale del perfil medido en descubrimiento [SANTI S7]; aca esa etiqueta no
mueve ningun gate: los criterios 1 a 6 no dependen de la escala y el "CAGR al DD
objetivo" se reporta siempre a 20% y a 33%.

---

## 6. Pasos

Un commit por paso, cada uno con la suite completa verde (`pytest -n 4 --dist
loadfile` como maximo, uno a la vez). Timebox: dos semanas desde la aprobacion.
La columna de invariantes usa los numeros de `CLAUDE.md` seccion 1.

| Paso | Contenido | Tamaño | Invariantes | Test que lo cubre | Gate |
|---|---|---|---|---|---|
| 0 | [SANTI] cierra la seccion 9; este documento se actualiza y se commitea como pre-registro | S | 7, 8 | no aplica | `strategy-validator` sobre el plan, antes del paso 1 |
| 1 | Motor: M1 y M3 (apertura siguiente, SL y TP desde la vela de entrada, gap del SL) | M | 1, 6 | `test_backtest.py` (M1, M3) | no |
| 2 | Motor: M4, M5, M6 y M2 (`CostSpec`, exposicion, `trade_start`, `equity_curve`, DD por vela) | M | 1, 2 (declarado), 6 | `test_backtest.py` (M2, M4, M5, M6) | no |
| 3 | `backtest/metrics.py`: set del roadmap, CAGR al DD objetivo, costo de ruptura | M | 6 | `test_backtest_metrics.py` | `mutation-tester` (una vez, pasos 1 a 3) y `design-reviewer` (una vez: que no nacio un motor paralelo) |
| 4 | **SELLA EL HOLDOUT:** `holdout.yaml`, `research/holdout.py`, `test_holdout_seal.py` | S | 8, 10 | `test_holdout_seal.py` | no |
| 5 | `config/research/exploratorio.yaml` (familias, grillas, ventanas de 1.3, costos, umbrales) y las tres series nuevas en `external.yaml` | S | 7 | test de que carga y de que cada celda resuelve con las reglas existentes; `test_data_manifest.py` sigue verde | no |
| 6 | `scripts/exploratorio/`: runner con registro, benchmarks y reporte. Sin tests propios (relajado); se prueban a mano contra una base sintetica | M | 1, 6, 8 | el estatico del paso 4 | no |
| 7 | [SANTI] corre `python -m sr_aurum.data sync` y `python -m sr_aurum.data external`. **Lo corre el, no un agente** | S | 10 | no aplica | no |
| 8 | **PRIMERA CORRIDA:** benchmarks y descubrimiento (219 corridas). Commit de `corridas.jsonl` | M | 7, 8 | no aplica | no |
| 9 | Centros por la regla de la seccion 5, sensibilidad de costo y verificacion interna (una vez por familia) | S | 7, 8 | no aplica | no |
| 10 | Solo familias que pasaron: chicas, validacion cruzada de H1 y, si corresponde, plan B | S | 8 | no aplica | no |
| 11 | `RESULTADO_EXPLORATORIO.md` | M | 7, 8 | no aplica | `strategy-validator` sobre el resultado; reporte en `docs/reportes_agentes/strategy-validator/` |

Si un gate devuelve **REDISEÑO**, se vuelve a este documento; no se parchea.

---

## 7. Formato de `RESULTADO_EXPLORATORIO.md`

| # | Seccion | Contenido |
|---|---|---|
| 1 | Conclusion | Cinco lineas: GO completo, GO reducido o NO-GO, y por que |
| 2 | Que se corrio | Commits del pre-registro, del sello y de cada tanda; N por familia y total; corridas anuladas; desvios del pre-registro, con fecha (no cuentan como resultado) |
| 3 | Declaraciones | `float`; costos; oro sobre XAUUSD con costo de PAXG y premio sin modelar; S&P sin dividendos; DOGE sin funding; huecos con `allow`; series excluidas |
| 4 | Por familia | La superficie (Calmar por celda e instrumento, con el centro y su vecindad marcados); set completo del centro contra cada benchmark, por instrumento, en descubrimiento y en verificacion; CAGR al DD de 20% y de 33%; costo de ruptura y metricas a 30 bps; trades y velas junto a huecos; y los criterios 1 a 7, cada uno con pasa, no pasa o no medible |
| 5 | Chicas y validacion cruzada | Por serie: trades, expectativa y signo |
| 6 | Tabla final | Familia, grandes, chicas, prioridad, perfil medido (acierto y payoff juntos), racha maxima de perdidas y tramo plano mas largo |
| 7 | Cierre | Lo que no se pudo medir, lo anotado para la Fase 6, y la implicancia para las Fases 2 a 5 segun [SANTI S4] |

---

## 8. Tres preguntas del PM

| | Que se verifico | Opciones | Recomendacion |
|---|---|---|---|
| **P1.** Las chicas casi no tienen datos antes del corte | En el store, SOL y XRP spot tienen 395 dias pre-corte (568.718 y 568.719 minutos) y DOGE perp 30 dias (43.200). Despues del warmup (1.3): DOGE no es medible en ninguna familia (solo H5 deja 639 velas de 1h, 2 a 14 trades). SOL y XRP son medibles en H5 (60 a 85 trades cada una con el centro), quedan al borde en H3 (32 a 55) y H4 (42 a 66), casi nunca en H2 (16 a 30) y nunca en H1. Con la tabla de la propuesta, "no medible" caeria en "no pasa" y casi todo iria al plan B | (a) "no medible" es un tercer estado: prioridad media, sin plan B. (b) "No medible" va al plan B. (c) Bajar mas historia de SOL, XRP y DOGE (`since: 2020-09-01`): las hace medibles sin tocar nada posterior al corte, pero reabre la profundidad de historia, que esta cerrada, y cuesta disco [VERIFICAR] | **(a).** El plan B mira SOL, XRP y DOGE despues de 2023-10, que correlacionan 0,85 o mas con el BTC y el ETH del holdout: mandar ahi todo lo que no se pudo medir es espiar el holdout por un instrumento vecino. Si Santi quiere que las chicas pesen, el camino honesto es (c) |
| **P2.** SOL en H2 contra "se busca solo en BTC, ETH y oro" | Es una contradiccion de la propuesta: la seccion 6 lista SOL en H2 y la seccion 4, marcada como definida, lo prohibe. Ademas SOL deja 1.410 a 2.048 velas de 4h: no alcanza para ver una meseta | (a) SOL sale de H2 y queda solo como chica. (b) Como (a), y entra PAXG 4h como tercer instrumento de busqueda (es "oro", tiene 5.811 velas evaluables y el mismo corte). (c) SOL se busca en H2 como excepcion | **(b).** BTC y ETH correlacionan 0,85 o mas: "dos instrumentos" con esos dos es casi una sola apuesta, y PAXG es el unico intradiario del universo que no es beta cripto. Cuesta 27 corridas mas, que cuentan en el N |
| **P3.** El minimo de 30 trades en diario | La estimacion del PM se confirma y queda corta. En BTC diario, 2/3 de la ventana son 3,4 años sin warmup: 3 a 8 trades con cruce de EMAs y 14 a 27 con precio contra EMA. El warmup de 8n se come ademas 400 a 1.600 dias: quedan 1 a 32 trades en toda la ventana, y en ETH menos. **H1 solo junta 30 en el oro** (29 a 260 segun la celda). El "100 en intradia" tampoco se alcanza parejo: H5 si (113 a 270 con el centro), H3 y H4 solo en BTC (130 a 230; en ETH, 74 a 137) y H2 nunca (78 a 100 en BTC, 44 a 56 en ETH) | (a) Literal: 30 y 100; solo H5 podria cumplir "dos instrumentos". (b) Por tipo de tenencia: 30 en tendencia (H1, H2), 60 en momentum y reversion, un tercio en verificacion interna, y "no medible" por debajo. (c) Muestra conjunta entre instrumentos (60 y 150) con piso de 20 y 50 por instrumento | **(b).** No se baja mas: con 30 trades de tendencia o 60 de reversion el estadistico t de la expectativa ya ronda 1; por debajo es ruido. (c) suma trades de BTC y ETH como si fueran independientes |

---

## 9. Decisiones de Santi

Entre parentesis, el punto de la seccion 10 de la propuesta (el 1 esta cerrado).

| # | Decision | Opciones | Recomendacion y por que |
|---|---|---|---|
| S2 (2) | Umbrales de la seccion 5 | (a) los de la propuesta, literales; (b) los de la seccion 5: centro por vecindad, muestra por tipo de tenencia, estado "no medible"; (c) mas estrictos (80% de vecinas, costo de ruptura 3x) | **(b).** Con (a) solo H5 puede pasar entera (P3) |
| S3 (3) | Fee y slippage pesimistas | (a) 10 + 5 bps por lado en todo; (b) 10 + 10 en SOL, XRP, DOGE y PAXG; (c) 7,5 + 5 (descuento por pagar en BNB) | **(a).** Es taker pleno, cubre el spread medido de PAXG, y la sensibilidad al doble cubre (b) |
| S4 (4) | Si el GO reducido cambia el alcance de las Fases 2 a 5 | (a) vinculante: se recortan; (b) solo informa; (c) es insumo obligatorio del diseño de la Fase 2, y recortar exige una decision escrita en `ROADMAP.md` | **(c).** Un research relajado no deberia recortar solo cuatro fases, ni ignorarse |
| S5 (5) | Lista de familias | (a) las cinco de 1.2; (b) las mismas con un plugin de SMA para los filtros, H1 y la regla trivial (un paso S mas, con fixture de paridad y referencia); (c) cuatro familias, sin H5 | **(a).** Todo sale con reglas existentes; la SMA no cambia que H1 solo junta muestra en el oro |
| S6 (6) | Benchmarks que son gate | (a) solo el 50/50 (comprar y mantener oro en la ventana larga de H1, donde no hay BTC); (b) lo de (a) mas las letras como piso; (c) lo de (b) mas la regla trivial de 200 dias | **(b).** Perder contra no arriesgar nada no puede ser un pase; la regla trivial tiene pocos trades para ser gate |
| S7 (7) | Criterio de sleeve; huecos de spot; reparto 75/25 | Sleeve: (a) por perfil medido en descubrimiento (acierto de 55% o mas, conservador; 45% o menos, agresivo; en el medio se reporta contra los dos); (b) por tipo de familia. Huecos: (a) `allow` y vela incompleta como normal; (b) `allow` sin entrar con señal de vela incompleta (pide tocar el motor); (c) decidir sobre el perpetuo. 75/25: (a) se deja para la Fase 6; (b) lo evalua el exploratorio | **(a), (a), (a).** La etiqueta no mueve gates aca; el spot estaba detenido en los huecos; el exploratorio mide familias sueltas, no carteras |
| S8 | "No medible" en las chicas (P1) | (a) tercer estado, prioridad media, sin plan B; (b) va al plan B; (c) bajar mas historia de las chicas | **(a).** Ver P1 |
| S9 | SOL en H2 (P2) | (a) sale; (b) sale y entra PAXG 4h; (c) se queda como excepcion | **(b).** Ver P2 |
| S10 | `trade_start`, fuera de la tabla de la propuesta | (a) se agrega (M6); (b) no se agrega y se opera durante el warmup; (c) el script recorta el frame y cada celda pierde su warmup | **(a).** Sin eso el warmup medido en la Fase 1 no se respeta |
| S11 | Sobre que se parte 2/3 y 1/3 | (a) sobre el tramo evaluable de cada familia e instrumento; (b) sobre el calendario pre-corte, igual para todas | **(a).** Con (b) el warmup sale entero del descubrimiento |
| S12 | Donde viven las metricas | (a) `backtest/metrics.py`, con tests; (b) en el script, sin tests, como dice la propuesta al pie de la letra | **(a).** Deciden el GO y la Fase 4 las necesita igual |
| S13 | Series de benchmark en `external.yaml` | (a) `SP500`, `DTB3` y `CPIAUCSL` con `role: control`; (b) un rol nuevo `benchmark` (cambia `manifest.py` y pide una migracion de `external.db`); (c) sin `CPIAUCSL` ni columna de retorno real | **(a).** Cero codigo de la Fase 1 tocado |
| S14 | Fecha exacta del corte | (a) `2023-10-01T00:00:00Z`, fija; (b) tres años antes del ultimo sync | **(a).** Una fecha que se mueve con cada sync no es un sello |

---

## 10. Choques, riesgos y pendientes

**Ningun choque obliga a frenar.**

| Con que | Que pasa | Que se hace |
|---|---|---|
| Invariante 2 | `float` en el motor | No hay dinero ni ledger; se declara en el docstring y en el resultado |
| Invariante 8 | El plan B no toca el holdout de BTC, ETH y oro, pero mira 2023-10 en adelante en instrumentos que correlacionan 0,85 o mas con ellos: no rompe la letra, debilita el holdout | No se reabre (esta cerrado). Se recomienda no ampliarlo (S8) y que el resultado diga cada vez que se uso |
| Invariante 8 | `tests/fixtures/binance/` tiene recortes de 2024 a 2026 | Se usaron para verificar indicadores, no para evaluar reglas; el test estatico impide que los scripts los lean |
| La propuesta | Stop por ATR de H2 no expresable; SOL en H2 contradice el holdout; el 50/50 no existe antes de 2018-09; `trade_start` no esta en la tabla; los umbrales de muestra son inalcanzables en diario cripto y en H2; la salida por señal tambien va a la apertura siguiente (la tabla solo nombra la entrada) | 1.2, P2, S6, S10, P3 y M1 |
| Fases 4 y 6 | Sin choque: M1 a M6 son F4.3, F4.7, F4.9, F4.12 y el arranque del reloj historico; el fill del SL es una forma del fill pesimista de F4.10; `research/holdout.py` es la semilla de F6.3 sin el registro de uso | Los benchmarks y el barrido son scripts que la Fase 6 reescribe como modulos |

**Riesgos de lo relajado** (se dicen; no se reintroduce nada):

| Riesgo | Por que |
|---|---|
| BTC y ETH no son dos instrumentos | Correlacionan 0,85 o mas: el criterio 5 con esos dos es debil. Solo H2 (PAXG) y H1 (validacion cruzada) tienen una segunda evidencia real |
| Un solo regimen por tramo | En cripto el descubrimiento es sobre todo 2019 a 2021 (alcista) y la verificacion 2022 a 2023 (bajista y rebote): una familia larga puede pasar o caer por el regimen, y el corte 2/3 y 1/3 no lo separa como lo haria el walk-forward |
| Scripts sin tests | Un error en el reporte o en los benchmarks cambia la conclusion sin romper nada. Mitigacion: S12 y el `strategy-validator` |
| Warmups medidos con parametros canonicos | EMA(200), RSI(7) y MACD (24, 52, 18) usan multiplicadores no medidos para esos periodos (`CLAUDE.md` seccion 5) |
| Muestras chicas | Con 30 a 60 trades los criterios filtran lo obviamente malo, no prueban edge. Eso lo hace la Fase 6 |

**[VERIFICAR]:** (1) que FRED sirve `SP500`, `DTB3` y `CPIAUCSL` por
`fredgraph.csv` y que `SP500` cubre desde 2018-09 (no habia red al planificar);
(2) que `stooq:XAUUSD` trae apertura real en los años viejos y no O=H=L=C (las
14.627 filas tienen OHLC; no se miraron valores): si no, la "apertura siguiente"
en el oro es el cierre siguiente, y se declara; (3) que WTI es la unica serie
con precio no positivo antes del corte; (4) memoria y tiempo de `read_candles`
con 2,67 millones de filas (BTC); no se escriben caches a disco, el disco C
tiene poco lugar; (5) si se elige S8 (c), el primer mes publicado de SOL, XRP y
DOGE en Data Vision y el espacio que ocupan; (6) los trades de 1.4: la primera
tanda los reemplaza por conteos.
