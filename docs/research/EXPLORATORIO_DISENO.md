# Research exploratorio: diseño y pre-registro (v0.6)

Plan del research de `docs/research/PROPUESTA_EXPLORATORIO.md` (el mandato).
El `strategy-validator` no aprobo la v0.1 (commit `8042532`) ni la v0.4; sus dos
reportes estan en `docs/reportes_agentes/strategy-validator/`
(`REPORTE_VALIDACION_EXPLORATORIO_PLAN_v0.1.md` y el mismo nombre con `v0.4`).
Esta version incorpora los dos y las decisiones de Santi del 2026-10-06 (A1 a
A14). **Estado: aprobado por Santi el 2026-10-07 (paso 0); la v0.6 suma la
enmienda de la seccion 0.1 (dos familias nuevas), aprobada por Santi el
2026-10-08, antes de cualquier corrida con datos reales.** Sin tercera pasada
del gate, por decision de Santi: el PM verifico que los arreglos del reporte
v0.4 estan pegados en esta version. Lo escrito aca al momento de la
primera corrida es el pre-registro: un cambio posterior a familias, grillas,
ventanas o umbrales no cuenta como resultado: va a la Fase 6. La unica excepcion
esta escrita de antemano: los umbrales se confirman o se cambian **una vez**, en
el paso 11c, sobre series sinteticas y antes de cualquier dato real.

**[SANTI]**: lo decide o lo hace Santi. En la seccion 9 no queda ninguna
decision abierta; la del paso 11c se cerro el 2026-10-08 (secciones 5 y 9).
**(Sn)**: decision ya cerrada. **[VERIFICAR]**: no se pudo confirmar (seccion
10). Se planifico leyendo codigo y documentos, y con consultas de solo lectura a
`data/` de **solo metadatos** (conteos y fechas por serie, de velas y de
funding): ningun precio ni tasa. Los trades de 1.4 y las ventanas de SOL y XRP
son estimaciones.

## 0. Cambios al mandato (Santi, 2026-10-06)

Contradicen la propuesta commiteada; ganan estos. Estan cerrados (seccion 9).

| # | Cambio | Contra que va | Donde queda |
|---|---|---|---|
| A1 | **Largo y corto en la misma estrategia.** La definen sus indicadores: una sola posicion a la vez (comprada, vendida o afuera). El corto va en perpetuos a 1x, con el funding real; el resultado se reporta ademas partido por lado (mismos trades, no corridas extra) | Propuesta, secciones 5 y 7: "no se agrega short ni funding" | 1.2, 2 (M7, M8), 4 |
| A1 | El oro no tiene perpetuo antes del corte (el de PAXG se lanzo el 2025-03-27 y no esta en el store): su corto se prueba sobre el precio (XAUUSD, y PAXG 4h en H2) **sin funding**, declarado | `ROADMAP.md`, "el oro va en spot, solo largo": **queda reabierto**. Si el resultado usa el corto de oro hay que escribirlo en ROADMAP; aca no se resuelve | 1.5 |
| A2 | **El plan B sale** y pasa a la Fase 6. Un solo corte para toda serie. "Pasa en grandes, no pasa en chicas" es prioridad baja, sin mas | Propuesta, seccion 4, punto 4 | 3, 5 |
| A3 | **Mas historia de SOL y XRP** anterior al corte | `ROADMAP.md`, "Profundidad de historia" (3 a 4 años): **queda reabierto**, anotarlo ahi | 1.3, paso 2 |
| A4 | **DOGE afuera** (sigue en `universe.yaml`; no se usa) | Propuesta, seccion 4 | no aplica |
| A5 | **Media simple (SMA), indicador nuevo**, para los filtros de tendencia y la regla trivial | v0.1 ("ningun indicador nuevo") | 1.2, 2 |
| A6 | **Exceso de timing** en los criterios 1, 3 y 5 y en las chicas | Propuesta, seccion 8 | 4, 5 |
| A7 | **La plata fuera de posicion rinde 0%.** El Sharpe no resta ninguna tasa (tasa libre de riesgo = 0, declarado), las letras quedan informativas y no hay criterio de piso | Propuesta, seccion 5 (letras como piso y tasa del Sharpe) | 4, 5 |
| A8 | **Despues de un stop no hay reentrada hasta una señal nueva** (la condicion de entrada se apaga y se vuelve a prender). Sin cooldown: eso es de la Fase 6 | Hueco del pre-registro (B2.4) | 2 (M1) |
| A9 | **Cada familia se pre-registra en dos variantes: "solo largo" y "largo y corto".** La familia pasa si pasa cualquiera de las dos, y el resultado dice cual. Se busca alguna con potencial, no la ganadora. Todo en perpetuos (S15 a), con el funding del lado comprado discriminado para comparar contra spot | v0.2, nota de 1.2 ("solo funciona el largo" iba a la Fase 6). Refina A1 y duplica el N | 1.2, 1.4, 1.5, 4, 5, 7 |
| A10 | **El apalancamiento queda afuera y pasa a la Fase 6** (Santi, despues del gate sobre la v0.4). Con velas de 1h no se puede probar bien el scalping, y el stop tiene que ser porcentual a la posicion: a `L` veces, el stop en precio es `stop / L`, asi que apalancar cambia los trades y no sale de multiplicar las mismas corridas. Se retira todo lo que la v0.3 y la v0.4 habian sumado (tabla a 1x, 2x, 3x y 5x, tope, fila apalancada). Queda solo el **perfil del trade** (duracion y excursiones), que es barato y es el dato con el que la Fase 6 va a encarar la pregunta | Vuelve a lo que decia la propuesta (secciones 5 y 7: "no se agrega leverage"); deshace la v0.3 y la v0.4 | 1.5, 4, 7, 10 |
| A11 | **Sin plazo.** "Lo ideal es hacerlo cuanto antes, pero no es un proyecto a entregarle a alguien" | Propuesta, seccion 7: timebox de dos semanas | 6 |
| A12 | **Construccion en paralelo.** Varios agentes a la vez, cada uno en su worktree y con archivos que no comparte con nadie, para commitear por separado y acortar el desarrollo. Los contratos entre frentes se congelan antes | `docs/ORQUESTADOR_FASES.md`, seccion 1: un paso por vez y frenar despues de cada uno. Ese documento ya tiene la regla nueva (su seccion 8) | 2.1, 6.1 |
| A13 | **Calibracion sintetica antes de la primera corrida** (REDISEÑO del validador sobre la v0.4, opcion A). La regla de decision completa se corre sobre series sinteticas, con y sin edge plantado, y con ese reporte Santi confirma o cambia los umbrales una vez. Despues no se toca nada | Seccion 5 de la v0.4 ("cerrados"). No abre la puerta del "conteo ciego" de la seccion 8: una serie sintetica no dice nada de la real | 5, paso 11c |
| A14 | **Tablero completo: ver donde pierde cada una, no solo cuales pasaron.** "Vamos a poder evaluar donde pierde en vez de cuales pasaron". Los seis criterios se evaluan y se reportan para toda variante con centro elegible, con valor, umbral y margen, sin cortar en el primero que falla | v0.4, que solo decia pasa, no pasa o no medible | 5, 7 |

## 0.1 Enmienda v0.6: dos familias nuevas (Santi, 2026-10-08)

Pedidas por Santi despues de confirmar los umbrales (seccion 9) y **antes de la
primera corrida con datos reales**: por eso entran al pre-registro y no a la
Fase 6. Todo lo que este documento dice de "las cinco familias" vale para las
siete, con las mismas reglas (dos variantes, centro, criterios 1 a 6, chicas,
tablero); donde un numero cambia, esta seccion lo dice y manda sobre el resto.
No toca ninguna de las cinco familias anteriores, ni sus grillas ni sus
ventanas, ni ningun umbral.

| # | Familia | TF | Perfil esperado | Busqueda | Celdas por variante | Celdas / corridas, las dos variantes |
|---|---|---|---|---|---|---|
| H6 | Tendencia con dos medias | 1h | Agresivo | BTC y ETH perp | 9 | 18 / 36 |
| H7 | Cruce de medias en cripto, siempre en el mercado | 4h | Agresivo | BTC y ETH perp | 9 | 18 / 36 |

| # | Largo: abre / cierra | Corto: abre / cierra | Riesgo y grilla | De donde sale |
|---|---|---|---|---|
| H6 | `and(sma_above(1h, R), sma_above(1h, L), ema_trend(1h, R))` / `ema_trend_down(1h, R)` | `and(sma_below(1h, R), sma_below(1h, L), ema_trend_down(1h, R))` / `ema_trend(1h, R)` | Sin SL. R en {200, 300, 450}; L en {700, 1000, 1500} | Una regla que Santi vio publicada (comprar con el precio sobre la SMA de 300 y la de 1000; vender bajo la EMA de 300), sin marco temporal declarado: se fija en 1h. El corto es el espejo |
| H7 | `ema_cross_up(4h, F, S)` / `ema_cross_down(4h, F, S)` | `ema_cross_down(4h, F, S)` / `ema_cross_up(4h, F, S)` | Sin SL. F en {1, 10, 20}; S en {50, 100, 150} | Pedido de Santi: un indicador de tendencia, mantener la posicion a su favor y darla vuelta cuando cambia, siempre en el mercado. Es H1 llevada a cripto en velas de 4h (S de 8, 17 y 25 dias) |

| Nota | Detalle |
|---|---|
| Reglas e indicadores | **Ninguno nuevo.** H6 usa `sma_above`, `sma_below`, `ema_trend` y `ema_trend_down`; H7, las de H1 |
| H6, la entrada pide tambien la EMA | La regla publicada no la pide. Santi la sumo el 2026-10-08 (opcion B del PM) por como entra el motor: solo en el flanco (M1, A8). Con la regla literal, tras una salida bajo la EMA con el precio todavia sobre las dos SMA la condicion de entrada no se apaga, y no hay reentrada en el resto de la tendencia; y un flanco con el precio bajo la EMA abre y cierra en la vela siguiente. Con la EMA en la entrada, entrada y salida nunca valen a la vez: entra sobre las tres medias, sale bajo la EMA y vuelve a entrar cuando la recupera. La EMA usa el mismo R que la SMA corta: no hay parametro nuevo |
| H7, "siempre en el mercado" | Solo en "largo y corto", y desde el primer cruce (M1: una condicion ya prendida no entra). Cada cruce da vuelta la posicion (dos costos, M7). "Solo largo" queda comprada con la rapida arriba y afuera con la rapida abajo. F=1: la EMA(1) es el cierre, como en H1 |
| Sin stop | Ninguna de las dos tiene SL. El corto a 1x conserva la liquidacion implicita de +90% (M7) |
| Parentesco | H6 y H7 son de tendencia sobre BTC y ETH, como H2: si una pasa es probable que las otras tambien. El resultado lo dice junto a la conclusion |
| Lo que la calibracion no cubre | El paso 11c midio H2 y H3. Con siete familias en lugar de cinco hay mas chances de que alguna pase sin edge, y cuanto mas no esta medido. Se declara en el resultado |

**Ventanas** (la regla de 1.1 y 1.3: inicio evaluable = primera vela mas el
warmup de la peor celda; corte interno a 2/3 del tramo evaluable de BTC, comun
a la familia). Warmup de la peor celda: H6, 3.600 velas (8 x 450, la EMA de la
salida; la SMA de 1.500 pide 1.501); H7, 1.200 (8 x 150).

| Familia | Instrumento | Pre-corte | Warmup | Evaluables | Desde | Descubrimiento | Corte interno | Verificacion |
|---|---|---|---|---|---|---|---|---|
| H6 | BTC perp | 32.856 | 3.600 | 29.256 | 2020-05-30 | 19.504 (2,22 años) | 2022-08-20 16:00 | 9.752 (1,11) |
| H6 | ETH perp | 27.000 | 3.600 | 23.400 | 2021-01-29 | 13.648 (1,56) | 2022-08-20 16:00 | 9.752 (1,11) |
| H7 | BTC perp | 8.214 | 1.200 | 7.014 | 2020-07-19 | 4.676 (2,13) | 2022-09-06 08:00 | 2.338 (1,07) |
| H7 | ETH perp | 6.750 | 1.200 | 5.550 | 2021-03-20 | 3.212 (1,47) | 2022-09-06 08:00 | 2.338 (1,07) |

| Punto | Como queda con las siete |
|---|---|
| N (1.2 y seccion 4) | Por variante, 120 celdas y 255 corridas de descubrimiento; **las dos variantes: 240 celdas y 510 corridas** (eran 204 y 438). Verificacion: a lo sumo 168 corridas (84 por variante; H6 y H7 suman 10 cada una) |
| Trades esperables (1.4) | **Sin estimar.** El criterio 4 los cuenta; si no llegan, la variante es no medible |
| Muestra (criterio 4 y chicas) | H6 y H7 son de tendencia: 30 trades en descubrimiento, 10 en verificacion y 20 en las chicas, como H1 y H2. En `exploratorio.yaml` son entradas nuevas de `min_trades`, `min_trades_verification` y `min_trades_small` con esos valores: no cambia ningun umbral |
| Criterio 5 | Dos instrumentos medibles (BTC y ETH), como H3, H4 y H5 |
| Chicas | SOL y XRP perp, con la regla de 1.3 |
| Conclusion (seccion 5) | **GO completo si pasa alguna variante de H2 a H7.** El GO reducido sigue siendo "solo H1" |
| Benchmarks | El gate es el 50/50 de su ventana, como en toda la cripto. Sin benchmark "solo el filtro" (es de H3 y H4) |
| Sleeve | Por perfil medido, como las demas (S7) |

**Pasos nuevos**, en serie y antes del paso 12 (tocan los mismos archivos: un
solo frente, sin paralelo). Cada uno es un commit con la suite verde.

| Paso | Contenido | Invariantes | Test que lo cubre |
|---|---|---|---|
| 10c | **H6 en el pre-registro.** `research/decision.py`: `FAMILIAS` suma `H6`, y la conclusion la cuenta para el GO completo. `config/research/exploratorio.yaml`: la familia (grilla, busqueda, ventanas, arboles de las dos variantes) y sus entradas de muestra. `research/preregistro.py`, `scripts/exploratorio/run.py` y `report.py`: donde nombren las familias | 1, 6, 7 | `test_research_decision.py` (umbrales y conclusion con la familia nueva), `test_research_preregistro.py` (carga, celdas, ventanas = carga + warmup de la peor celda, corte interno a 2/3) y `test_exploratorio_integration.py` (cada celda corre en el motor en las dos variantes; sus trades no cambian al truncar) |
| 10d | **H7 en el pre-registro.** Lo mismo, para `H7` | 1, 6, 7 | los mismos |

## 1. Pre-registro

### 1.1 Corte y particion

- **Corte del holdout: `2023-10-01T00:00:00Z`, exclusivo, para TODA serie** de
  `market.db` (velas y funding) y `external.db`. Fecha fija (S14). No hay
  excepciones ni segundo corte.
- **Inicio evaluable** de cada (familia, instrumento): primera vela de la serie
  mas el warmup de la PEOR celda de la grilla. Todas las celdas se evaluan sobre
  la misma ventana; si no, la meseta compara ventanas distintas.
- **2/3 y 1/3 sobre el tramo evaluable** (S11): descubrimiento y
  verificacion interna. **El corte interno es uno por familia:** el mas temprano
  entre sus instrumentos de busqueda (el de BTC; en H1, el del oro), y los demas
  usan esa misma fecha. Si no, parte de la verificacion de BTC cae adentro del
  descubrimiento de ETH, que correlaciona 0,85. Las fechas de 1.3 quedan fijas
  en `config/research/exploratorio.yaml`.
- En las chicas y en la validacion cruzada no hay particion: una sola ventana,
  parametros fijos (el centro de la variante), con el warmup de esos parametros.

### 1.2 Familias

Cinco (siete con H6 y H7, las de la enmienda de 0.1), a 1x, cada una en **dos
variantes escritas antes de correr** (A9):
**solo largo** (`direction: long`, la columna "Largo" de la segunda tabla) y
**largo y corto** (`direction: both`, las dos columnas). Por variante son 102
celdas y 219 corridas de descubrimiento; **el N cuenta las dos: 204 celdas y
438 corridas.** En "largo y corto" el corto no suma celdas: sus parametros
son el espejo de los del largo (ninguno libre) y una corrida da los dos lados.

| # | Familia | TF | Perfil esperado | Busqueda (S15 a, S9) | Celdas por variante | Celdas / corridas, las dos variantes |
|---|---|---|---|---|---|---|
| H1 | Tendencia diaria por cruce de EMAs, siempre en el mercado | 1d | Agresivo | XAUUSD (`stooq`) | 12 | 24 / 24 |
| H2 | Tendencia con filtro ADX y stop fijo | 4h | Agresivo | BTC y ETH perp; PAXG spot | 27 | 54 / 162 |
| H3 | Momentum MACD con filtro diario (MTF) | 4h + 1d | Agresivo | BTC y ETH perp | 9 | 18 / 36 |
| H4 | Reversion RSI con filtro diario (MTF) | 1h + 1d | Conservador | BTC y ETH perp | 27 | 54 / 108 |
| H5 | Reversion a la banda de Bollinger | 1h | Conservador | BTC y ETH perp | 27 | 54 / 108 |

| # | Largo: abre / cierra | Corto: abre / cierra | Riesgo y grilla | Razon estructural |
|---|---|---|---|---|
| H1 | `ema_cross_up(1d, F, S)` / `ema_cross_down(1d, F, S)` | `ema_cross_down(1d, F, S)` / `ema_cross_up(1d, F, S)` | Sin SL. F en {1, 10, 20}; S en {50, 100, 150, 200} | Los flujos que mueven el oro (bancos centrales, inflacion, tasas reales) persisten meses, para arriba y para abajo |
| H2 | `and(ema_trend(4h, N), adx_strong_trend(4h, 14, T))` / `ema_cross_down(4h, 1, N)` | `and(ema_trend_down(4h, N), adx_strong_trend(4h, 14, T))` / `ema_cross_up(4h, 1, N)` | `sl_pct=S`. N en {30, 60, 120}; T en {20, 25, 30}; S en {0.05, 0.08, 0.12} | Las tendencias de dias a semanas en cripto se alimentan de flujo minorista y apalancamiento; las bajas, de liquidaciones en cadena. El ADX saca los rangos |
| H3 | `and(macd_cross_up(4h, f, s, g), sma_above(1d, P))` / `macd_cross_down(4h, f, s, g)` | `and(macd_cross_down(4h, f, s, g), sma_below(1d, P))` / `macd_cross_up(4h, f, s, g)` | Sin SL. (f, s, g) en {(8, 17, 9), (12, 26, 9), (24, 52, 18)}; P en {20, 50, 100} | El momentum corto paga solo a favor de la tendencia mayor, en los dos sentidos |
| H4 | `and(rsi_oversold_reversal(1h, R, rsi_os=O), sma_above(1d, 50))` / `rsi_overbought(1h, R, rsi_ob=60)` | `and(rsi_overbought_reversal(1h, R, rsi_ob=100-O), sma_below(1d, 50))` / `rsi_oversold(1h, R, rsi_os=40)` | `sl_pct=S`. R en {7, 10, 14}; O en {25, 30, 35}; S en {0.03, 0.05, 0.08} | En tendencia alcista las caidas intradiarias se recompran; en bajista los rebotes se venden |
| H5 | `bb_lower(1h, B, K)` / `sma_cross_up(1h, B)` | `bb_upper(1h, B, K)` / `sma_cross_down(1h, B)` | `sl_pct=S`. B en {20, 40, 80}; K en {2.0, 2.5, 3.0}; S en {0.03, 0.05, 0.08} | Sobre-reaccion intradiaria: las liquidaciones (de largos o de cortos) alejan el precio de su media y vuelve |

| Nota | Detalle |
|---|---|
| Dos variantes, no un lado elegido despues de mirar (A9) | Cada variante es una estrategia entera: tiene su centro, sus criterios y su fila en el resultado, y la familia pasa si pasa cualquiera. Las dos estan escritas antes de la primera corrida; por eso no es elegir lado con el resultado a la vista. Lo que sigue sin valer es mirar el resultado por lado de "largo y corto" y quedarse con uno. **Son corridas distintas:** en "largo y corto" hay una posicion a la vez, una entrada del corto puede cerrar un largo antes de su salida (dar vuelta, M7) y, si los dos lados dan entrada en la misma vela, no entra ninguno; en "solo largo" nada de eso existe. Aun donde los largos coinciden (en H1, por construccion: la salida del largo es la entrada del corto), el equity, el drawdown y el exceso de timing son otros. **"Solo largo" tambien corre en el perpetuo** (S15 a) y paga su funding; en el oro, sobre el precio y sin funding (1.5). La ventana de 1.3 es la misma en las dos: los espejos usan los mismos indicadores y periodos |
| Reglas nuevas: cinco (quedan 31 reglas y 11 indicadores) | Cuatro del plugin SMA: `sma_above` y `sma_below` (estado: cierre arriba o abajo de la media) y `sma_cross_up` y `sma_cross_down` (evento: el cierre la cruza). Una en `_ema.py`: `ema_trend_down`, el espejo de `ema_trend`. Los demas espejos ya existen (`ema_cross_down`, `macd_cross_down`, `rsi_overbought_reversal`, `rsi_oversold`, `bb_upper`); el ADX no tiene direccion y sirve a los dos lados |
| No se agrega un operador `not` al arbol | Durante el warmup un indicador sin valor da falso, y negarlo daria una señal verdadera sin dato. Un espejo explicito son tres lineas y lo cubren los guards genericos |
| SMA en vez del rol `vwap` de la v0.1 | `vwap` pondera por volumen, y el de BTC spot se inflo con la comision cero de 2022-07 a 2023-03 [VERIFICAR, dato del validador]. La SMA tiene memoria finita (warmup `periodo + 1`) y sirve en el oro y las externas, que no traen volumen. H1 sigue con EMA |
| Por familia | **H1**, F=1: la EMA(1) es el cierre ("el precio cruza la EMA lenta"). **H2**: stop de porcentaje fijo, no por ATR (`RiskSpec` solo tiene `sl_pct`); SOL sale de la busqueda y entra PAXG 4h (S9). **H4**: RSI y no Williams %R (una familia es una regla). **H5**: sin filtro de tendencia a proposito; la salida es la vuelta a la banda media. `bb_lower` es `<` y `bb_upper` es `>=`: difieren solo en la igualdad; no se toca y se declara |

### 1.3 Velas despues del warmup

Con S15 (a), cerrada: cripto sobre el perpetuo, que no tiene huecos (0 minutos
faltantes antes del corte). BTC perp arranca el 2020-01-01: se pierden 16 meses
respecto de la v0.1. Con el corte interno comun (1.1) todos los instrumentos de
una familia verifican en el mismo tramo; ETH y PAXG ya no descubren en 2/3
justos: les queda menos descubrimiento y mas verificacion que en la v0.4.

| Familia | Instrumento | Pre-corte | Warmup (peor celda) | Evaluables | Desde | Descubrimiento | Corte interno | Verificacion |
|---|---|---|---|---|---|---|---|---|
| H1 | XAUUSD | 13.852 | 1.600 (8 x 200) | 12.252 | 1975-10-07 | 8.168 (32 años) | 2007-12-04 | 4.084 (16 años) |
| H2 | BTC perp | 8.214 | 960 (8 x 120) | 7.254 | 2020-06-09 | 4.836 (2,21 años) | 2022-08-24 | 2.418 (1,10) |
| H2 | ETH perp | 6.750 | 960 | 5.790 | 2021-02-08 | 3.372 (1,54) | 2022-08-24 | 2.418 (1,10) |
| H2 | PAXG spot | 6.771 | 960 | 5.811 | 2021-02-04 | 3.393 (1,55) | 2022-08-24 | 2.418 (1,10) |
| H3 | BTC perp | 8.214 | 630 (9 x 70; el filtro pide 101 dias) | 7.584 | 2020-04-15 | 5.056 (2,31) | 2022-08-05 | 2.528 (1,15) |
| H3 | ETH perp | 6.750 | 630 | 6.120 | 2020-12-15 | 3.592 (1,64) | 2022-08-05 | 2.528 (1,15) |
| H4 | BTC perp | 32.856 | 1.224 (51 dias del filtro; el RSI pide 266) | 31.632 | 2020-02-21 | 21.088 (2,41) | 2022-07-18 | 10.544 (1,20) |
| H4 | ETH perp | 27.000 | 1.224 | 25.776 | 2020-10-22 | 15.232 (1,74) | 2022-07-18 | 10.544 (1,20) |
| H5 | BTC perp | 32.856 | 81 | 32.775 | 2020-01-04 | 21.850 (2,49) | 2022-07-02 | 10.925 (1,25) |
| H5 | ETH perp | 27.000 | 81 | 26.919 | 2020-09-04 | 15.994 (1,82) | 2022-07-02 | 10.925 (1,25) |

**Chicas: SOL y XRP perp, con mas historia (A3).** `since` nuevos para
`config/data/universe.yaml` (S17 a), en spot y en perpetuo. Si el primer
archivo publicado es posterior, los 404 anteriores son normales.

**Regla de la ventana de las chicas y cobertura de funding** (se escribe ahora;
las fechas del paso 10 son solo su resultado). Ventana de cada chica: desde
`max(since, primera vela, primer evento de funding)` mas el warmup del centro,
hasta el corte. El `since` de abajo no se mueve despues del paso 3. Si lo nuevo
trae huecos: `allow`, igual que en 1.5. **El runner falla si dentro de una
ventana sobre perpetuo hay mas de 8 h y 5 min sin evento de funding**, y solo
acepta una serie de funding vacia para las series sin perpetuo que el
pre-registro lista: las de oro (XAUUSD y PAXG spot) y las 13 de validacion
cruzada. Cada corrida anota la cantidad de eventos aplicados. Sin esta regla,
un tramo sin funding correria en silencio con funding cero, que es optimista
para el largo.

| Simbolo | `since` hoy | `since` nuevo | Razon |
|---|---|---|---|
| XRPUSDT | 2022-09-01 | **2020-09-01** | Spot y perpetuo ya llevaban mas de seis meses cotizando (spot 2018, perp 2020-01) [VERIFICAR]; es la misma fecha que ETH, asi la cartera cripto de referencia suma las dos series a la vez |
| SOLUSDT | 2022-09-01 | **2021-03-01** | Unos seis meses despues del listado (spot 2020-08, perp 2020-09) [VERIFICAR]: saltea los primeros meses, que el roadmap advierte que tienen otra microestructura |

Velas evaluables con parametros fijos (**estimadas** en SOL y XRP hasta que
exista el dato). H1 no se busca en cripto (el warmup de 8n no deja muestra) y
casi nunca es medible ahi: un pase de H1 es "tendencia diaria en oro".

| Familia | XRP perp (1.125 dias) | SOL perp (944 dias) | BTC, ETH perp |
|---|---|---|---|
| H1, S = 50 / 100 / 150 / 200 | 725 / 325 / 0 / 0 dias | 544 / 144 / 0 / 0 | BTC 969 / 569 / 169 / 0; ETH 725 / 325 / 0 / 0 |
| H2, N = 30 / 60 / 120 | 6.428 / 6.270 / 5.790 velas 4h | 5.342 / 5.184 / 4.704 | (busqueda) |
| H3 | 6.120 a 6.516 velas 4h | 5.034 a 5.430 | (busqueda) |
| H4 | 25.776 velas 1h | 21.432 | (busqueda) |
| H5 | 26.919 a 26.979 velas 1h | 22.575 a 22.635 | (busqueda) |

### 1.4 Trades esperables (estimacion, sin correr nada)

La tabla es la variante **largo y corto**: los de la v0.1 (plausibles para el
validador contra una caminata aleatoria) por dos; **"solo largo" es la mitad**.
Es un techo: la regla de no reentrada los baja. Rango de la grilla y, entre
parentesis, el centro. Con la mitad los centros siguen sobre los minimos del
criterio 4 (el mas justo, H3 en ETH: 65 a 94 contra 60); las mas lentas, no.
ETH esta recalculado con el corte interno comun: menos trades en descubrimiento
que en la v0.4 y, en verificacion, los mismos que BTC (es el mismo tramo).

| Familia | Por año | Descubrimiento BTC | Descubrimiento ETH (y PAXG en H2) | Verificacion, por instrumento |
|---|---|---|---|---|
| H1 oro, F=1 | 8 a 16 | 260 a 520 (oro) | no aplica | 128 a 256 |
| H1 oro, F=10 o 20 | 1,8 a 5 | 58 a 160 (oro) | no aplica | 28 a 80 |
| H2 | 24 a 110 (50 a 64) | 53 a 243 (110 a 141) | 37 a 170 (77 a 99) | 26 a 121 (55 a 70) |
| H3 | 40 a 170 (80 a 114) | 92 a 393 (185 a 263) | 65 a 278 (131 a 187) | 46 a 196 |
| H4 | 24 a 240 (90 a 140) | 58 a 578 (217 a 337) | 42 a 416 (156 a 243) | 29 a 288 |
| H5 | 50 a 380 (110 a 160) | 125 a 946 (274 a 398) | 92 a 694 (201 a 292) | 63 a 475 |

### 1.5 Huecos, costos, funding, oro, validacion cruzada y lo que no entra

| Tema | Que se hace |
|---|---|
| Huecos (S7) | Los perpetuos no tienen. Queda solo PAXG spot 4h (H2) y las series diarias de spot de los benchmarks: **`on_gap="allow"` y la vela incompleta se trata como normal.** Razon, anterior a cualquier resultado: el spot estaba detenido y el precio sale del hueco donde entro (0,00% a 0,28%, `HUECOS.md`). Cada corrida registra velas con `n_base` incompleto y trades a menos de 3 velas de un hueco |
| Costo por lado (S3) | **0,10% de fee + 0,05% de slippage = 15 bps, en todo**; sensibilidad a 30 bps. Es pesimista para el perpetuo (su taker es mas barato) y cubre el medio spread medido de PAXG. Dar vuelta la posicion paga dos lados |
| Funding (A1) | Historial real de la tabla `funding` (timestamps reales, nunca "tres por dia"): BTC 4.445 eventos antes del corte, desde 2019-09-10; ETH 3.375, desde 2020-09-01; SOL 1.260 y XRP 1.185, desde 2022-09-01 (lo anterior hay que bajarlo, paso 2). El largo paga cuando la tasa es positiva y el corto cobra; al reves si es negativa. **El largo en perpetuo paga un funding que en spot no pagaria:** es pesimista para ese lado, en las dos variantes, y los criterios se evaluan asi. **Cuanto costo se discrimina por corrida** (pedido de Santi, para comparar spot contra futuros): el lado comprado se reporta con funding y sin funding sobre **la misma lista de trades**, sin correr de nuevo (entradas y salidas no dependen del funding). En "solo largo", el set completo; en "largo y corto", las metricas por operacion y el exceso de timing del lado largo (en los dos casos, con `L_comprada` tambien sin funding). Si "solo largo" no pasa con funding y pasaria sin el, el resultado lo marca (seccion 5). **Es una aproximacion de "lo mismo en spot", no un backtest en spot:** el precio del perpetuo no es el del spot (las señales saldrian de otra serie), la comision real es otra y el spot tiene huecos. No decide ningun criterio |
| Oro (A1) | XAUUSD diario y PAXG 4h: las dos variantes sobre el precio, **sin funding** (no existe antes del corte), con el costo de PAXG. "Solo largo" es lo que se operaria en PAXG spot. El premio de PAXG contra el oro no se modela (para una regla de tendencia probablemente no es de media cero: p5 a p95 de -1,09% a +0,92%). El corto de oro no era operable antes de 2025-03-27. Todo se declara |
| Validacion cruzada (B2.6) | Solo H1, por cada variante que paso en el oro y con su centro, sin funding, sobre **13 series, lista cerrada:** `DCOILBRENTEU`, `DHHNGSP`, `DEXUSEU`, `DEXJPUS`, `DEXUSUK`, `DTWEXBGS`, `DEXCAUS`, `DEXSZUS`, `NIKKEI225`, `NASDAQCOM`, `^DAX`, `^FTM`, `XAGUSD`. WTI queda afuera por su precio negativo de 2020. Una serie cuenta con al menos 20 trades. Las de FRED solo tienen cierre: O=H=L=C y la "apertura siguiente" es el cierre del dia siguiente (un dia de demora, sin look-ahead). Solo signo del exceso de timing |
| No entra | Plan B, DOGE, DCA, **la variante "solo corto"** (Santi no la pidio; `direction: short` sola sigue sin implementar, M7), **el apalancamiento, en cualquier forma** (A10: pasa a la Fase 6), fills parciales, minimos de nocional, ledger, `Decimal`, TP, PSAR, SRSI, cooldown, Binance Earn, y cualquier familia o celda fuera de 1.2 y de 0.1 |

## 2. Motor, schema e indicador

`backtest/simple.py` sigue siendo la semilla del SimulatedVenue: no nace otro
motor (invariante 6). Los scripts no tienen logica de decision.

```
run_backtest(strategy, dfs, cost=CostSpec(0.001, 0.0), *, exposure: float = 1.0,
             trade_start: pd.Timestamp | None = None,
             funding: pd.Series | None = None) -> BacktestResult
```

`CostSpec`, `Side`, `equity_curve`, los campos de `BacktestResult` y de cada
trade (con su camino vela a vela) estan definidos una sola vez, en 2.1. El
docstring declara que **`float` vale aca porque no hay dinero ni ledger
(incluido el funding, que la Fase 4 aplica con `Decimal`), y que no se hereda a
la Fase 3**. Los tests del motor usan solo velas sinteticas.

| # | Cambio | Comportamiento | Tests (en `tests/test_backtest.py`, salvo los que 2.1 muda) |
|---|---|---|---|
| M1 | Apertura siguiente, y entrada solo en el flanco | La señal de la vela cerrada `i` llena en `open[i+1]`; en la ultima vela no entra. La salida por señal tiene la misma latencia. **Se entra solo en el flanco:** la condicion de entrada de ese lado esta prendida en `i` y apagada en `i-1`. De ahi sale A8: despues de un stop no hay reentrada hasta que la condicion se apague y se vuelva a prender; una condicion ya prendida al empezar la ventana tampoco entra (todas las familias arrancan afuera). Un flanco con posicion abierta del mismo lado se ignora. SL y TP son ordenes en reposo, desde la propia vela de entrada; el SL gana el empate (F4.7) | `test_entry_fills_at_next_open`, `test_signal_on_last_candle_does_not_enter`, `test_signal_exit_fills_at_next_open`, `test_sl_can_fire_on_the_entry_candle`, `test_no_reentry_after_stop_until_new_signal` (los dos lados; incluye el flanco en la misma vela del stop, que entra porque es una señal nueva), `test_state_already_on_at_start_does_not_enter`, `test_trades_are_truncation_invariant` (en el paso 6, con arboles de reglas que ya existen: H1 con `ema_fast=1`, H2 largo y uno MTF; la parametrizacion con una celda de cada familia en las dos variantes necesita la SMA y el corto, y va en `test_exploratorio_integration.py`, paso 10) |
| M2 | Equity y drawdown mark-to-market por vela | Fuera de posicion el equity es constante (caja a 0%). En posicion, con equity `E0` al entrar, signo `s` y funding acumulado `F_t` (M8): `E_t = E0 x (1 - f + f x (1 - c) x (1 + s x (close_t / fill - 1) - s x F_t))`; al salir se resta el costo sobre el nocional de salida. `max_drawdown_pct` es el de esta curva (cierra la deuda de `CLAUDE.md` seccion 5); se reporta ademas el DD contra el extremo adverso de cada vela, informativo. Una posicion abierta al final se cierra al ultimo cierre con `reason="end"`: entra al equity y no a las metricas por trade. El camino de cada trade guarda, por vela, el cierre, el funding acumulado y los extremos adverso y favorable (2.1). **`equity_curve` es pura y reescala trades ya corridos**, con `f` en (0, 1]: la usa el CAGR al DD objetivo. **Equity en cero:** si un trade deja el equity en cero o menos, la corrida termina ahi (el loop no abre mas trades, el equity vale 0 desde esa vela y `BacktestResult.ruined_at` lo dice; seccion 5). `with_funding=False` pone `F_t = 0` (1.5) | `test_mtm_drawdown_sees_open_excursion` (los dos lados), `test_equity_is_flat_out_of_position`, `test_equity_end_matches_compounded_trades`, `test_open_position_at_end_is_marked`, `test_trade_path_records_both_extremes` (los dos lados, con y sin stop), `test_equity_stays_at_zero_after_a_wipeout`, `test_run_ends_when_a_trade_wipes_the_equity`, `test_equity_without_funding_equals_a_zero_funding_run` |
| M3 | Fill del SL al peor entre nivel y apertura | Largo: nivel `fill x (1 - sl)`, se toca con el `low`; si la vela abre en el nivel o debajo, llena en `open`. **Corto, espejo:** nivel `fill x (1 + sl)`, se toca con el `high`; si abre en el nivel o arriba, llena en `open`. El TP llena en el nivel (limite: pesimista) | `test_sl_gap_fills_at_open`, `test_sl_inside_candle_fills_at_level`, `test_tp_gap_fills_at_level`, los tres por lado |
| M4 | Costo por lado = fee + slippage | `c` sobre el nocional de cada lado, sin mover el precio de fill: la lista de trades no depende del costo. Semilla del `CostModel` (F2.3, F4.9) | `test_costs_are_charged_on_both_sides`, `test_slippage_adds_to_fee`, `test_trades_do_not_depend_on_cost` |
| M5 | Exposicion como fraccion del equity | `exposure` en (0, 1]; el resto, en caja a 0%. Fuera de rango, `ValueError`, en `run_backtest` y en `equity_curve`. No hay apalancamiento (A10): `spec.leverage` distinto de 1 sigue en `NotImplementedError` | `test_exposure_scales_the_trade`, `test_exposure_out_of_range_is_rejected` (en `run_backtest` y en `equity_curve`) |
| M6 | `trade_start` (S10) | Indicadores y señales se calculan con el warmup incluido, pero ninguna señal anterior a `trade_start` abre posicion y el equity arranca ahi | `test_no_entry_before_trade_start`, `test_indicators_see_candles_before_trade_start` |
| M7 | **Lados como catalogo** (A1) | `Side` lleva el signo y que extremo de la vela es el adverso; toda la aritmetica de M2 y M3 se escribe una vez, sobre el signo. `direction` elige que lados estan activos (`long`: uno; `both`: los dos; `short` solo sigue en `NotImplementedError`). **Las dos variantes de A9 son este eje, sin codigo propio:** "solo largo" es `direction: long` sobre la misma serie, con su funding (M8). **El loop no pregunta por el lado en ningun `if`**: es la forma chica del catalogo de F4.13, que la Fase 4 puede levantar o reemplazar sin desenredar ramas. Una posicion a la vez. **Flanco de entrada del lado contrario con posicion abierta: cierra y abre la otra en la misma apertura** (`reason="flip"`, dos costos). Flanco de los dos lados en la misma vela: no entra ninguno, y se cuenta (`conflicts`). En las cinco familias es imposible por construccion, porque las condiciones de cada lado se excluyen: **el runner trata `conflicts > 0` como anomalia y frena**. Corto sin SL: como a 1x pierde todo si el precio se duplica, lleva un stop implicito de liquidacion en +90% (`reason="liq"`, mismo camino que el SL: con gap llena en la apertura, y si eso deja el equity en cero o menos vale la regla de M2). Es de 1x y no depende de nada del apalancamiento que salio. Se espera cero casos; si hay uno, el resultado lo dice | `test_short_roundtrip`, `test_flip_closes_and_opens_at_the_same_open`, `test_opposite_entry_closes_the_position`, `test_conflicting_entries_do_not_enter`, `test_short_liquidation_stop`, `test_direction_long_never_opens_a_short`, `test_long_leg_of_a_mirrored_strategy_matches_long_only` (si la salida del largo es la entrada del corto, como en H1, los largos de `both` son los de `long`), `test_unsupported_axes_are_rejected` (adaptado) |
| M8 | **Funding** (A1; F4.9) | `funding`: tasas indexadas por su timestamp real. Se aplica todo evento con `fill de entrada <= evento < fill de salida`, sobre el nocional valuado a la apertura de la vela base que lo contiene: `F` suma `tasa x apertura / fill`. Con `market="usdm_perp"`, `funding=None` es `ValueError`: el oro pasa una serie vacia y el registro anota por que | `test_funding_long_pays_short_receives` (el largo, con `direction: long` y con `both`), `test_negative_funding_flips_the_sign`, `test_only_events_inside_the_holding_are_charged`, `test_perp_without_funding_is_rejected`, `test_funding_enters_the_equity_at_its_candle` |

| Pieza | Cambio | Tests |
|---|---|---|
| Schema (`config/schema.py`, `config/loader.py`) | Hoy `Direction` es `long` o `short`, el validador solo rechaza corto en spot y el motor rechaza todo lo que no sea `long`. `direction` suma `both`; `StrategySpec` suma `short_entry` y `short_exit` (arboles opcionales); `buy` y `sell` siguen siendo la entrada y la salida del largo. `both` exige `market` distinto de `spot` y los dos arboles; `long` los prohibe, y vale en `spot` y en `usdm_perp` (asi corre "solo largo" en cripto: perpetuo con funding; ya es valido hoy). `resolve` recorre los arboles presentes y acumula pipeline y warmup de los cuatro. El oro va con `market: usdm_perp` (es donde se operaria) y funding vacio en "largo y corto", y con `market: spot` en "solo largo" (PAXG spot) | `tests/test_config_yaml.py`, con `long` sobre `usdm_perp` entre los casos validos |
| Indicador SMA (`CLAUDE.md` seccion 3) | `rules/_sma.py`: `_calc_sma` (media movil simple del cierre), `_pipeline_sma`, `_warmup_sma` (`sma_period + 1`) y las cuatro reglas. `sma_period` a `PARAM_POOL` y `sma` a `INDICATOR_SPECS` | Fixture de paridad, referencia `talib.SMA` (`tests/fixtures/reference/`, `test_indicator_reference.py`), `test_warmup_sufficiency.py`, y el guard de truncamiento por el pool |
| Metricas y seleccion (S12) | `backtest/metrics.py` (funciones puras sobre equity y trades, semilla de `engine/metrics.py`; ahi viven el exceso de timing, el perfil del trade y el recalculo sin funding), `research/plateau.py` (centro y vecindad por variante), `research/decision.py` (los criterios de la seccion 5 aplicados a metricas ya calculadas: el tablero de A14; lo usan el reporte y la calibracion del paso 11c) y `research/benchmarks.py` (cartera rebalanceada). Los scripts de barrido, reporte y calibracion van sin tests | `test_backtest_metrics.py`, `test_research_plateau.py`, `test_research_decision.py`, `test_research_benchmarks.py`: casos armados a mano. Entre ellos: `test_timing_excess_of_random_entries_is_zero_mean` (sintetico, los dos lados, con funding), `test_passive_long_without_funding_is_plain_log_return`, `test_passive_short_is_floored`, `test_trade_profile_duration_and_excursions`, `test_long_without_funding_reuses_the_trades`, `test_center_is_chosen_per_variant`, `test_inert_axis_leaves_the_median`, `test_board_reports_every_criterion_with_its_margin`, `test_h1_second_count_treats_currencies_as_one_vote` |

### 2.1 Contratos entre frentes (A12)

Con la construccion en paralelo (6.1) un frente programa contra lo que otro
todavia no escribio. Lo que se puede congelar como codigo va en
`backtest/position.py` (paso 1b, antes de la tanda 1): la aritmetica pura de una
posicion, que importan el loop (`simple.py`) y las metricas. No decide nada y no
es otro motor (invariante 6). Un contrato no se cambia desde un frente.

```
# backtest/position.py (paso 1b)
CostSpec(fee_pct: float, slippage_pct: float)     # frozen; por lado; .per_side = suma (la `c` de M2)
Side(name, sign, adverse, favorable, liq_pct)     # frozen; adverse y favorable: columna de la vela
LONG = Side("long", +1, "low", "high", None);  SHORT = Side("short", -1, "high", "low", 0.9)
SIDES = {"long": LONG, "short": SHORT};  MAX_EXPOSURE = 1.0
funding_path(events: pd.Series, labels: pd.DatetimeIndex, opens: np.ndarray, entry_price: float,
             t_in: pd.Timestamp, t_out: pd.Timestamp) -> np.ndarray   # F acumulado por vela (M8)
funding_by_candle(events: pd.Series, labels: pd.DatetimeIndex, end: pd.Timestamp) -> np.ndarray
                                                  # paso 9e (B2): suma de tasas por vela; cada evento con
                                                  # labels[0] <= t < end cae en la ultima vela con etiqueta <= t.
                                                  # Unica regla: la usan funding_path y timing_excess (y el runner)
funding_events_in(events, start, end) -> pd.Series     # paso 9f (P1): los eventos con start <= t < end; el
                                                  # runner cuenta los aplicados (len) y mide el hueco de 8 h 5 min con esta
ExitReason(name, fills_at_open: bool, last_row_extreme: frozenset[str]);  REASONS = {motivo: ExitReason}
exit_fill_time(trade: dict, candle: pd.Timedelta) -> pd.Timestamp   # paso 9e (B1): hora del fill de salida; KeyError si el motivo no existe
trade_marks(trade, prices, equity, cost, exposure, *, with_funding=True) -> np.ndarray
                                                  # paso 9e (mejora a): la marca de M2 por fila, sin el costo de salida
validate_trade(trade: dict) -> None               # ValueError si no cumple la tabla de abajo
trade_net(trade: dict, cost: CostSpec, *, with_funding: bool = True) -> float
equity_curve(index, trades: list[dict], cost: CostSpec, exposure: float, *, with_funding: bool = True) -> pd.Series
```

| Campo del trade (`dict`) | Tipo | Que es |
|---|---|---|
| `side` | `"long"` o `"short"` | Clave de `SIDES`; `s` es su signo |
| `entry_time`, `exit_time` | `pd.Timestamp` | Etiqueta (hora de apertura) de la vela base donde cae el fill |
| `entry_price`, `exit_price` | `float` | Precio de fill, sin costo |
| `gross_pct` | `float` | `s x (exit_price / entry_price - 1)`: fraccion (0.05 es 5%), positiva si gana, sin costo ni funding |
| `funding_pct` | `float` | `s x F` al salir, como fraccion del nocional de entrada: positivo si la posicion pago, negativo si cobro |
| `reason` | `str` | `signal`, `flip`, `sl`, `tp`, `liq` o `end` |
| `path` | `pd.DataFrame`, `float64` | El camino vela a vela: una fila por vela base, de la de entrada a la de salida inclusive, indexada por su etiqueta. `close`: cierre de la vela; en la ultima fila, `exit_price`. `adverse`: `low` de la vela en un largo y `high` en un corto. `favorable`: al reves (`high` y `low`); hace falta para la excursion a favor del perfil del trade (seccion 4). En la ultima fila los dos valen `exit_price`, salvo `adverse` con `tp` y los dos con `end`, que llevan el extremo de la vela. `funding`: `F` acumulado hasta esa vela, sin signo de lado (tasa positiva suma). Una vela cuenta "en posicion" si la posicion sigue abierta a su cierre: todas las filas menos la ultima (con `end`, todas) |

| Contrato | Definicion |
|---|---|
| Neto de un trade | `trade_net = (1 - c) x (1 + gross_pct - funding_pct) - c x (1 - c) x exit_price / entry_price - 1`, a exposicion 1. Con `with_funding=False`, `funding_pct` vale 0. No se guarda en el trade: depende del costo (M4) |
| Hora de un fill (precisa M8) | En la apertura de una vela (entrada, `signal`, `flip`): su etiqueta. Dentro de la vela (`sl`, `tp`, `liq`) y en `end`: el cierre de la vela. Un evento de funding se cobra si `t_in <= evento < t_out`, y cae en la vela cuya etiqueta es la ultima menor o igual a el |
| `equity_curve` | `index`: etiquetas de la vela base desde `trade_start`. Devuelve una `Series` `float64` de nombre `equity` con ese indice: el equity al **cierre** de cada vela, con capital inicial 1.0 (que no es una fila). Los trades van en orden y no se pisan, salvo la vela que comparten los dos de un `flip` (primero cierra el viejo). `exposure` en (0, `MAX_EXPOSURE`]. Si un trade deja el equity en cero o menos, vale 0.0 desde esa vela hasta el final |
| `BacktestResult` | `strategy_id`; `trades` (los `dict` de arriba; todos pasan `validate_trade`); `equity` (el `equity_curve` de la corrida); `stats` (las claves de hoy, con `max_drawdown_pct` sobre `equity`; fuera de los tests del motor nadie lo lee); `buy_signal`, `sell_signal`, `short_entry_signal` y `short_exit_signal` (`None` en "solo largo"); `conflicts` (`int`: entradas simultaneas de los dos lados); `ruined_at` (`pd.Timestamp` o `None`: la vela donde un trade dejo el equity en cero o menos y la corrida termino) |
| Schema para el corto (C para A y G) | `StrategySpec.direction` en {`long`, `short`, `both`}; `StrategySpec.short_entry` y `short_exit`, `RuleNode` o `None`; `rule_tree(side)` acepta `buy`, `sell`, `short_entry` y `short_exit`. `ResolvedStrategy.short_entry` y `short_exit`, `tuple` o `None`, **al final y con default `None`**: los tests que hoy arman un `ResolvedStrategy` a mano no se rompen. El motor lee `(buy, sell)` para el largo y `(short_entry, short_exit)` para el corto |
| Reglas nuevas (D para G y H) | Kind `sma`, spec `{"period": n}`, rol `sma`, columna `sma_{n}`. `sma_above`, `sma_below`, `sma_cross_up` y `sma_cross_down`, las cuatro con `(timeframe, sma_period)`; `ema_trend_down(timeframe, ema_period)`. Canonicos: `PARAM_POOL["sma_period"] = 20` e `INDICATOR_SPECS["sma"] = {"period": 20}` |
| Tests que se mudan | De los listados en M2, M5 y M8, los que prueban solo `equity_curve`, `trade_net` o `funding_path` van en `tests/test_backtest_position.py` (paso 1b): `test_equity_is_flat_out_of_position`, `test_equity_end_matches_compounded_trades`, `test_equity_stays_at_zero_after_a_wipeout`, `test_equity_without_funding_equals_a_zero_funding_run`, el rango de `equity_curve` y `test_only_events_inside_the_holding_are_charged`, mas `test_validate_trade_rejects_a_broken_contract`. El resto queda en `tests/test_backtest.py`, que suma `test_every_trade_passes_validate_trade` |
| Trades `end` | `timing_excess` y `side_fractions` los incluyen (estan en el equity). `trade_stats`, `trade_profile` y `breakeven_cost` no |
| `tests/helpers_backtest.py` (P) | `synthetic_ohlcv(closes, ...)` y `make_trade(side, ohlc, ...)`, que arma un trade que cumple el contrato. Todo trade armado a mano en un test sale de ahi o pasa por `validate_trade`. Despues de la tanda 0 no se modifica |

```
# backtest/metrics.py (9a). Funciones puras; `equity` es la Series de equity_curve
cagr(equity) -> float;  calmar(equity) -> float;  max_drawdown(equity) -> float    # fraccion positiva
sharpe(equity) -> float;  longest_flat_days(equity) -> float
adverse_drawdown(index, trades, cost, exposure=1.0) -> float           # informativo (M2)
trade_stats(trades, cost, *, side=None, with_funding=True) -> dict    # sin los `end`. Claves: n, expectancy,
                                                    # profit_factor, win_rate, payoff, max_losing_streak, funding_pct
passive_log_returns(opens, closes, funding_by_candle=None) -> tuple[float, float]
                                                    # (L_comprada, L_vendida) de la seccion 4; funding_by_candle: suma de tasas por vela
side_fractions(index, trades) -> tuple[float, float]                  # (f_largo, f_corto): velas en cada lado sobre velas de la ventana
timing_excess(index, trades, cost, opens, closes, events, *, side=None, with_funding=True) -> float
                                                    # paso 9e (B2 opcion B): arma la pasiva adentro con
                                                    # passive_log_returns(opens, closes, funding_by_candle(events, index,
                                                    # cierre de la ultima vela) si with_funding, si no None); opens y closes,
                                                    # uno por vela de index. -inf si la corrida termino con el equity en cero
trade_profile(trades, candle_hours: float, *, side=None) -> dict      # sin los `end`. Claves: bars_median, bars_p90, hours_median,
                                                    # hours_p90, mae_median, mae_max, mfe_median, mfe_max
shared_trades_fraction(trades_a, trades_b) -> float                   # trades en comun sobre trades de cualquiera de las dos listas
cagr_at_target_dd(index, trades, cost, target_dd, *, with_funding=True) -> dict
                                                    # exposure en (0, 1]. Claves: exposure, cagr, max_dd, reached
breakeven_cost(trades, *, log=False, with_funding=True) -> float
deflated_sharpe(sharpe, n_trials, n_obs, skew, kurtosis) -> float
trades_hash(trades) -> str      # sha256 de (side, entry_time, exit_time, entry_price, exit_price, reason)
# research/plateau.py (9b). Grid = {parametro: (valores en orden)}; Cell = tupla de valores en ese orden
neighbors(grid, cell) -> list[Cell];  is_corner(grid, cell) -> bool;  required_neighbors(n: int) -> int
inert_axes(grid, hashes: dict[Cell, str]) -> set[str]
neighborhood_median(grid, values: dict[Cell, float], cell, *, inert: set[str] = frozenset()) -> float
                                                    # las vecinas de un eje inerte no entran
choose_center(grid, calmar: dict[str, dict[Cell, float]], n_trades: dict[str, dict[Cell, int]],
              min_trades: int, *, inert: dict[str, set[str]]) -> Cell | None
                                                    # los tres dict, por instrumento; None = no medible
# research/decision.py (9d). Pura: aplica la seccion 5 a metricas ya calculadas. No calcula metricas ni carga datos
Thresholds                                          # frozen; los numeros de la seccion 5, leidos de exploratorio.yaml (unico lugar)
CriterionResult(criterio: int, instrumento: str | None, valor: float | None, umbral: float | None,
                margen: float | None, estado: str)  # estado: pasa, no pasa, no medible o no corrido
evaluate_variant(inputs: dict, thresholds: Thresholds) -> list[CriterionResult]   # los seis criterios, siempre todos
                                                    # inputs, por instrumento: gate (sharpe, calmar), median (sharpe, calmar, timing),
                                                    # center_calmar, neighbor_calmars, n_trades, verification (timing_center,
                                                    # timing_median, n_trades) y breakeven; en H1, ademas, crossval
h1_crossval_votes(signs: dict[str, bool], currencies: set[str]) -> dict          # las dos cuentas del criterio 5 de H1
variant_passes(results: list[CriterionResult]) -> bool;  conclusion(passed: dict[str, list[str]]) -> str
SmallResult(estado, suma: float | None, medibles: tuple[str, ...])    # paso 9e (B3): las chicas de una variante
evaluate_small(results: dict[str, tuple[float, int]], familia, th) -> SmallResult;  priority(pasa_grandes, chicas) -> str
would_pass_without_funding(variante, board_con, board_sin) -> bool;  side_measurable(n_trades_side, th) -> bool
family_priority(por_variante: dict[str, str]) -> str    # paso 9f (P2): la de la mejor variante, alta > media > baja > se cae
# research/benchmarks.py (9c). Reciben series como argumento; no cargan datos
align_daily(series: dict[str, pd.Series]) -> pd.DataFrame             # union de fechas, arrastre hacia adelante
rebalanced_portfolio(closes: pd.DataFrame, weights: dict[str, float] | None, cost: CostSpec) -> pd.Series
                                                    # trimestral; None = equiponderada entre las que existen
buy_and_hold(open_first: float, closes: pd.Series, cost: CostSpec) -> pd.Series
compound_discount_rate(rate_pct: pd.Series) -> pd.Series;  deflate(equity: pd.Series, cpi: pd.Series) -> pd.Series
# research/preregistro.py (10)
load_preregistro(path) -> Preregistro;  Preregistro.runs(etapa: str) -> list[Run]
Run(familia, variante, params, instrumento, spec: StrategySpec, ventana, trade_start)
```

**Extension de 2.1 para la tanda 2** (PM de nube, 2026-10-07, antes de lanzar G,
H1 y H2). 2.1 fijaba `load_preregistro`, `Preregistro.runs` y `Run`, pero no
como se piden las corridas que dependen de un centro, de donde salen los
umbrales y el costo, ni la forma de `metricas` que el runner escribe y el
reporte lee. Son nombres y formas, no decisiones: no tocan familias, grillas,
ventanas ni umbrales. Lo que agrega es aditivo; las firmas de arriba no cambian.

```
# research/preregistro.py (G)
load_preregistro(path) -> Preregistro              # ValueError si el YAML no cumple; sin defaults en el codigo
Preregistro.thresholds: Thresholds                  # de decision.py, armado con los numeros del YAML (unico lugar)
Preregistro.cost: CostSpec;  Preregistro.cost_sensitivity: CostSpec      # 15 y 30 bps por lado
Preregistro.families: tuple[str, ...]               # ("H1", ..., "H5")
Preregistro.grid(familia) -> Grid                   # {parametro: (valores en orden)}, el Grid de plateau.py
Preregistro.search_instruments(familia) -> tuple[str, ...]   # en el orden de 1.3; el primero manda el corte interno
Preregistro.inner_cut(familia) -> pd.Timestamp      # corte interno comun de la familia (1.1)
Preregistro.no_funding: frozenset[str]              # instrumentos que aceptan funding vacio (oro y las 13 de 1.5)
Preregistro.runs(etapa, cells: dict[tuple[str, str], list[Cell]] | None = None) -> list[Run]
    # etapa: "descubrimiento", "verificacion", "chicas" o "crossval".
    # descubrimiento: cells=None (toda la grilla, los instrumentos de busqueda, las dos variantes).
    # las otras tres: cells obligatorio, {(familia, variante): [celdas]} (centro y vecinas en
    # verificacion; solo el centro en chicas y crossval). "chicas" levanta ValueError mientras falten
    # las ventanas de SOL y XRP (se completan en la PC, despues del paso 3)
Run(familia, variante, params, instrumento, spec: StrategySpec, ventana, trade_start,
    etapa, cell: Cell, base_tf: str, serie_precio: str, serie_funding: str | None, on_gap: str)
    # frozen. params: {parametro: valor}. ventana: (inicio, fin) pd.Timestamp UTC, el rango [inicio, fin)
    # que se carga, warmup incluido; fin <= corte. trade_start: primera vela que puede abrir (M6).
    # serie_precio: "<venue>:<SYMBOL>" de market.db (spot, usdm_perp) o "<source>:<symbol>" de external.db
    # (stooq, fred). serie_funding: "usdm_perp:<SYMBOL>" o None (instrumento en no_funding).
    # on_gap: "raise" o "allow" (1.5)
    # Paso 10b (Santi, 2026-10-08, opcion A): Run suma warmup_bars: int | None. En crossval
    # trade_start es None y warmup_bars es el warmup del centro en velas de la base: la ventana carga
    # la serie entera hasta el corte (validacion_cruzada.carga) y run.py opera desde la vela numero
    # warmup_bars (contando desde 0) de lo cargado (resolve_trade_start). Es la regla de 1.1 sin
    # traducirla a fecha: en series de dias habiles N velas no son una fecha fija. En el resto de las
    # etapas, warmup_bars es None y trade_start es una fecha. Preregistro suma crossval_family y
    # crossval_currencies

# scripts/exploratorio/run.py (H1). Separa cargar de correr (paso 11)
run_one(run: Run, dfs: dict[str, pd.DataFrame], funding: pd.Series, cost: CostSpec) -> RunOutcome
    # sobre marcos ya cargados (la usa calibrate.py del paso 11c, con marcos sinteticos)
RunOutcome(result: BacktestResult, metricas: dict, eventos_funding: int)
    # eventos_funding: len(funding_events_in(eventos, trade_start, fin)): los de la ventana

# Registro (H1 escribe, H2 lee): cada linea de corridas.jsonl con los campos de la seccion 4.
# `metricas` = {"total": M, "long": M, "short": M, "long_sin_funding": M}
#   M = {cagr, max_dd, calmar, sharpe, longest_flat_days, adverse_dd, timing_excess,
#        cagr_dd20: {exposure, cagr, max_dd, reached}, cagr_dd33: {...},
#        n, expectancy, profit_factor, win_rate, payoff, max_losing_streak, funding_pct,
#        bars_median, bars_p90, hours_median, hours_p90, mae_median, mae_max, mfe_median, mfe_max,
#        breakeven_cost, breakeven_cost_log}
#   Las de equity (cagr a adverse_dd y cagr_ddXX) solo en "total" y "long_sin_funding" (el equity es uno);
#   en "long" y "short" van null. "short" es null en la variante "long". JSON sin NaN: null.
#   timing_excess -inf se escribe como el string "-inf".
# Lineas de benchmark: etapa "benchmark", params = {"benchmark": nombre, "tramo": "descubrimiento",
#   "verificacion" o "completa", "gate": bool}; nombre en {"50_50", "bh_oro", "bh_btc", "cripto_eq",
#   "sp500", "letras", "trivial", "solo_filtro"}. "gate" lo pone el runner con la regla de S6: el 50_50
#   en las familias cripto y bh_oro en H1. metricas = {"total": M} con las de equity; el resto, null.
# Trades de cada corrida (H1 escribe, H2 lee): docs/research/exploratorio/trades/<run_id>.jsonl, una
#   linea por trade con side, entry_time, exit_time (ISO UTC), entry_price, exit_price y reason: los
#   campos de trades_hash. Con eso el reporte calcula shared_trades_fraction sin volver a correr.

# scripts/exploratorio/report.py (H2). Lee el registro; la decision sale de decision.py y plateau.py
choose_centers(lines: list[dict], prereg: Preregistro) -> dict[tuple[str, str], Cell | None]
    # paso 14a: el resultado se escribe en docs/research/exploratorio/centros.json
    # ({"H2/long": [30, 25, 0.08] o null}) y se commitea antes de verificar; run.py lo lee con --centros
variant_inputs(lines, prereg, familia, variante, center: Cell) -> dict    # el `inputs` de evaluate_variant
```

**Extension de 2.1 para D1 a D3** (PM, 2026-10-08, antes de lanzar los frentes).
Santi aprobo la opcion (a) de las tres consultas de
`docs/research/exploratorio/DECISIONES_TANDA2.md`. Son nombres y formas: no
tocan familias, grillas, ventanas ni umbrales, y ningun resultado cambia.

```
# research/plateau.py (D3)
counting_neighbors(grid, cell, *, inert: set[str] = frozenset()) -> list[Cell]
    # las vecinas de `cell` que cuentan: las de neighbors(grid, cell), en ese orden, sin las que
    # estan a lo largo de un eje de `inert`. Es la lista del criterio 2 y la de la mediana
neighborhood_median(grid, values, cell, *, inert=frozenset()) -> float
    # `values` puede ser parcial: alcanza con `cell` y sus counting_neighbors. Una clave que no es
    # celda de la grilla es ValueError, y una celda necesaria que falta, tambien. Lo que haya en las
    # demas celdas no cambia el resultado. choose_center sigue pidiendo la grilla completa

# scripts/exploratorio/report.py y tests/test_exploratorio_integration.py (D3): usan
# counting_neighbors y la mediana parcial; se va el relleno de `_partial_median`. `report._axis_of`
# se queda: lo usa calibrate.py

# scripts/exploratorio/report.py (D2): subcomando `aprobadas --etapa {crossval,chicas}`
#   escribe docs/research/exploratorio/aprobadas_<etapa>.json con la forma de centros.json
#   ({"H2/long": [30, 25, 0.08] o null}): una clave por (familia, variante) del pre-registro, con su
#   centro si la variante sigue a esa etapa y null si no. run.py lo lee con --centros, sin cambios.
#   crossval: las variantes de Preregistro.crossval_family con centro que cumplen los otros cinco
#     criterios en el oro (las que el tablero marca "pendiente").
#   chicas: las variantes con decision.variant_passes del tablero (en H1, con la validacion cruzada
#     ya corrida).
#   No decide nada propio: la regla es la de decision.py sobre el mismo tablero del reporte. Falla,
#   como `reporte`, si los centros recalculados difieren de centros.json

# D1, retorno real (seccion 4). M suma `cagr_real`: el CAGR del equity deflactado con
#   research/benchmarks.deflate(equity, ipc). Es una metrica de equity: va donde va `cagr` ("total" y
#   "long_sin_funding", y el "total" de las lineas de benchmark) y null donde las de equity van null.
# scripts/exploratorio/run.py:
#   run_one(run, dfs, funding, cost, cpi: pd.Series | None = None) -> RunOutcome
#   con cpi=None, `cagr_real` es null (calibrate.py no cambia). El runner carga el IPC una vez
#   (`fred:CPIAUCSL`, por research/holdout.py, indexado por disponibilidad como pide `deflate`) y lo
#   pasa a toda corrida y a los benchmarks. Si el IPC no tiene valor publicado al empezar la ventana,
#   `cagr_real` es null y la linea lo anota: no frena la corrida (es informativo)
# scripts/exploratorio/report.py: donde muestra `cagr` suma la columna "CAGR real"; una linea sin
#   la clave se muestra con "-"
```

| Paso | Contenido | Frente y archivos | Test que lo cubre |
|---|---|---|---|
| 9g | D3: `counting_neighbors` y la mediana con dict parcial | P: `research/plateau.py`, `tests/test_research_plateau.py` | `test_research_plateau.py` |
| 11d | D1: `cagr_real` en el runner y en los benchmarks | R: `scripts/exploratorio/run.py`, `scripts/exploratorio/registro.py` (las claves de `metricas`), `scripts/exploratorio/benchmarks.py` | a mano, con `--prueba` sobre una base sintetica; el estatico del sello |
| 11e | D3 en el reporte y en el test de integracion | T: `scripts/exploratorio/report.py`, `tests/test_exploratorio_integration.py` | `test_exploratorio_integration.py`; a mano contra un registro sintetico |
| 11f | D2: subcomando `aprobadas` | T: `scripts/exploratorio/report.py` | a mano contra un registro sintetico |
| 11g | D1: columna "CAGR real" | T: `scripts/exploratorio/report.py` | a mano contra un registro sintetico |
| 11h | Declaraciones de la enmienda de 0.1 en el resultado: junto a la conclusion, que H6 y H7 son parientes de H2, y que la calibracion del 11c midio solo H2 y H3 (con siete familias hay mas chances de un pase sin edge, sin medir) | T: `scripts/exploratorio/report.py` | a mano contra un registro sintetico |

P no comparte archivos con nadie y puede ir junto con 10c y 10d. R y T van
despues de 10d (tocan `run.py` y `report.py`, igual que las familias nuevas),
en paralelo entre si; T necesita 9g integrado.

## 3. Sello del holdout

**Es el paso 1 y lo primero que se integra (6.1), antes que codigo del motor.**

| Pieza | Que hace |
|---|---|
| `config/research/holdout.yaml` | `cutoff: 2023-10-01T00:00:00Z` (exclusivo), `applies_to: all`, y `known_exposure`: los recortes posteriores al corte que ya estan en git (`tests/fixtures/binance/`: XRP diario 2023-05 a 2026-08, BTC 1h de 2024-01 a 2024-03, dos tramos de PAXG 1h de 2024 y 2025), con su motivo. No se borran: fijan los peores casos de warmup. **Tambien se listan**, en una clave aparte (`known_exposure_docs`) que el test (6) no compara porque no figuran en `sources.json`: `tests/fixtures/reference/btcusdt_1h/` (indicadores sobre BTC 1h de 2024-01 a 2024-03; ahi entra `sma.csv`), `docs/research/RESULTADO_PAXG.md` (medido hasta 2026-09) y los warmups de `docs/research/REFERENCIA_INDICADORES.md` (peores casos de 2024 y 2025). Son microestructura e indicadores, no retornos. Sin valor por defecto en el codigo: archivo ausente o fecha sin zona es error |
| `src/sr_aurum/research/holdout.py` | Semilla de F6.3; importa `data`, nunca al reves. `load_holdout`, `HoldoutViolation`, `open_sealed`, `load_frames_sealed`, `read_daily_sealed` y `read_funding_sealed`. Validan `end_ms <= cutoff` antes de delegar y despues afirman que ninguna vela devuelta cierra pasado el corte y que ningun evento de funding es posterior. **Son la unica puerta de los scripts a `data/`** |
| Orden | El sello y el pre-registro se commitean antes de la primera corrida. El runner anota el commit en cada linea y se niega a correr con el arbol sucio (sin contar `corridas.jsonl`) o si `holdout.yaml` o `exploratorio.yaml` difieren de `HEAD` |
| `tests/test_holdout_seal.py` (bases en `tmp_path`) | (1) Un rango que cruza el corte levanta `HoldoutViolation`, en velas, externas y funding; uno entero posterior tambien; `end == cutoff` pasa. (2) La ultima vela de cada timeframe devuelto cierra en el corte o antes. (3) `holdout.yaml` ausente, mal formado o sin UTC explicita es error. (4) El archivo versionado carga y su corte es `2023-10-01T00:00:00Z`: moverlo rompe un test y se ve en el diff. (5) Estatico: ningun archivo de `scripts/exploratorio/`, `src/sr_aurum/research/` (salvo `holdout.py`) ni `src/sr_aurum/backtest/` nombra `load_frames`, `read_candles`, `iter_candles`, `read_daily`, `read_funding`, `open_market_db`, `open_external_db`, `sqlite3` ni `tests/fixtures`; cubre tambien el script de calibracion del paso 11c. (6) `known_exposure` coincide con los recortes posteriores al corte que listan `sources.json` y `warmup_sources.json`: sumar uno sin declararlo rompe el test |
| Lo que no cubre | Una persona con `sqlite3` a mano: para eso estan el historial de git y el `strategy-validator` |

## 4. Registro, metricas y benchmarks

| Registro | Regla |
|---|---|
| `docs/research/exploratorio/corridas.jsonl` | Solo se agrega. Cada corrida escribe **una linea al empezar y otra al terminar** (un crash con salida vista deja rastro), y cada linea lleva el hash de la anterior. Una corrida con bug no se borra: se anula con motivo. **Toda ejecucion sobre `data/` real queda registrada**; los scripts se desarrollan contra una base sintetica |
| Campos | `run_id`, `evento` (`inicio`, `fin`, `anulacion`), `ts_utc`, `git_commit`, `etapa` (`benchmark`, `descubrimiento`, `sensibilidad`, `verificacion`, `chicas`, `crossval`), `familia`, `variante` (`long`, `both`), `params`, `instrumento`, `serie_precio`, `serie_funding`, `tf`, `ventana`, `trade_start`, `on_gap`, `velas_incompletas`, `trades_junto_a_hueco`, `costo`, `exposure`, `trades_hash`, `eventos_funding`, `conflicts`, `ruined_at`, `metricas` (total, por lado y sin funding), `cuenta_en_N` y `nota` |
| N que pasa a la Fase 6 (F6.4) | Celdas unicas (familia, **variante** y parametros) y corridas (celda por instrumento), por familia, por variante y total. Cuentan descubrimiento, verificacion (centro y vecinas), chicas y validacion cruzada, **en las dos variantes**. **La verificacion corre para toda variante con centro elegible**, pase o no los criterios 1 y 2 (A14): son a lo sumo 128 corridas (64 por variante: H1 5, H2 21, H3 10, H4 14 y H5 14), sobre celdas que el descubrimiento ya conto. No cuentan los benchmarks (tampoco el de "solo el filtro"), la sensibilidad de costo ni los recalculos sin funding sobre trades ya corridos: no eligen nada. **La calibracion sintetica del paso 11c no entra a este archivo ni al N:** no toca datos reales. Una repeticion tras un arreglo no suma celda: se cuenta aparte, con motivo |

| Metrica | Como se calcula (sobre el equity de la ventana y la lista de trades) |
|---|---|
| CAGR, max DD, Calmar | CAGR con dias de calendario; max DD mark-to-market por vela (cierre); Calmar = CAGR / max DD |
| Sharpe (A7) | Media sobre desvio de los retornos diarios del equity (ultimo valor de cada dia UTC), **sin restar ninguna tasa**, anualizado con 365 si hay barra todos los dias y con 252 si no. Vale igual para los benchmarks |
| **Exceso de timing** (A6; definicion del validador sobre la v0.4, B1) | **Exceso de timing** = `L_regla - f_largo x L_comprada - f_corto x L_vendida`. `L_regla`: retorno logaritmico neto de la regla a exposicion 1 (con costos y funding). `L_comprada = suma por vela de log(close_t / base_t - phi_t)` y `L_vendida = suma por vela de log(max(2 - close_t / base_t + phi_t, 0,1))`, con `base_t` = cierre de la vela anterior (en la primera, su apertura) y `phi_t` = suma de `tasa x apertura_t / base_t` de los eventos de funding de esa vela (cero sin funding). Es tener la serie comprada, o vendida, a 1x y re-basada en cada vela base; el piso 0,1 es el mismo stop de liquidacion del corto. `f_largo` y `f_corto`: velas en cada lado sobre velas de la ventana. Por lado: `L_largo - f_largo x L_comprada` y `L_corto - f_corto x L_vendida`; suman el total. Sin funding, `L_comprada` es `log(ultimo cierre / primera apertura)`, igual que antes. **En criollo: cuanto gano la regla por elegir cuando estar comprada, vendida o afuera, por encima de haber tenido la serie comprada la misma fraccion del tiempo que la regla estuvo comprada, y vendida la misma fraccion que estuvo vendida.** Por que cambio: la cuenta anterior (`L_regla - e x L_serie`) regalaba exceso al largo en las ventanas de alza (el funding de una sola posicion de toda la ventana crece con el precio, y su logaritmo puede no existir) y se lo sacaba al corto (un corto sin edge no rinde `-L_serie`: pierde ademas la varianza acumulada). Si la corrida termino con el equity en cero, el exceso cuenta como negativo |
| Por operacion | Expectativa (media del neto a exposicion 1), profit factor, tasa de acierto y payoff juntas, racha maxima de perdidas. **Todo en total y por lado**, mas el funding pagado o cobrado por lado y el lado comprado sin funding (1.5) |
| Tramo plano mas largo | Dias entre maximos del equity |
| CAGR al DD objetivo (20% y 33%, las dos) | Biseccion sobre `exposure` en (0, 1] con `equity_curve` (las señales no se recalculan) hasta que el max DD iguale el objetivo (tolerancia 0,1 punto; si hay mas de una solucion, la menor). Si con exposicion 1 no se llega, se reportan el DD real y el CAGR a 1x. **El DD objetivo solo dice cuanta exposicion entra: no frena ninguna corrida** (seccion 5) |
| **Perfil del trade** | Lo unico que queda de A10: el dato con el que la Fase 6 va a encarar si apalancar rinde en trades cortos con mucho recorrido a favor. Sobre los trades de la corrida (sin los `end`), **en total y por lado**: **duracion**, mediana y p90, en velas base y en horas (del fill de entrada al de salida, con la hora de fill de 2.1); **excursion en contra y a favor** por trade, como fraccion del precio de entrada, contra los extremos de cada vela (`adverse` y `favorable` del camino): mediana y maximo de cada una; y el payoff, que ya esta en "Por operacion". Solo precio, sin comision ni funding. En todas las corridas, oro incluido. No decide ningun criterio |
| Costo de ruptura | El neto de un trade es `(1 - c) x G - c x (1 - c) x X - 1`, con `G = 1 + gross_pct - funding_pct` y `X = exit_price / entry_price` (el `trade_net` de 2.1); como los trades no dependen de `c`, el costo que anula la expectativa es la raiz menor de `m(X) c^2 - (m(G) + m(X)) c + m(G) - 1 = 0` (`m` = media). Se reporta ademas el que anula la media logaritmica, por biseccion. Para el criterio 6 se mide en descubrimiento, sobre los trades del centro y con funding |
| N y Deflated Sharpe | N por familia y total; el Deflated Sharpe es solo informativo |

**Benchmarks**, sobre la ventana exacta de cada (familia, instrumento, tramo),
con los mismos costos y el set completo. **Se corren y se commitean antes del
descubrimiento** (paso 12), para que se vea que gate enfrenta cada ventana.

| Benchmark | Calculo | Serie |
|---|---|---|
| 50/50 BTC y oro, trimestral (**gate** en cripto; S6 a) | Pesos 50/50 al inicio y al primer cierre de cada trimestre; costo sobre lo que rota; el oro se arrastra sabado y domingo. BTC con etiqueta D y oro disponible en D+1, declarado | `spot BTCUSDT` 1d; `stooq:XAUUSD` |
| Comprar y mantener oro (**gate** de H1 en la ventana larga, donde no hay BTC); comprar y mantener BTC | De la primera apertura evaluable al ultimo cierre, un costo por lado | las mismas |
| Cripto equiponderada, trimestral | BTC, ETH, SOL, XRP spot; en cada rebalanceo, las que existan en el store | `market.db` |
| S&P 500 | `SP500` de FRED: indice de precio, sin dividendos (subestima algo mas de 1% anual) | `external.db`, nueva |
| Letras a 3 meses (informativo) | Capitaliza `DTB3` dia a dia; es tasa de descuento bancario, no rendimiento: se declara | `external.db`, nueva |
| Regla trivial, destacada | Solo largo, BTC spot: `buy: sma_above(1d, 200)`, `sell: sma_cross_down(1d, 200)`, mismo motor y costos, parametros fijos, no suma al N. **Se corre una sola vez sobre toda la historia pre-corte de BTC spot y su equity se recorta a cada ventana** (re-basado a 1 al empezar): con M1 una condicion ya prendida no entra, y corrida ventana por ventana quedaria casi plana en las que empiezan en plena suba | `spot BTCUSDT` 1d |
| Solo el filtro (H3 y H4), informativo | Una corrida por centro e instrumento, en su misma ventana: `buy: sma_above(1d, P)`, `sell: sma_cross_down(1d, P)` (el `P` del centro en H3; 50 en H4), y en "largo y corto" tambien su espejo (`sma_below`, `sma_cross_up`). El exceso de timing no separa el filtro diario del gatillo: en una ventana con alza y baja el filtro solo ya da exceso positivo, y esta corrida muestra cuanto es de cada uno. Se corre en el paso 14b; no suma al N ni decide | la del centro |
| Retorno real (columna) | CAGR deflactado con `CPIAUCSL` (llega revisado: se declara) | `external.db`, nueva |
| Series nuevas (S13) | En `config/data/external.yaml`, con `role: control` y cero cambios en el codigo: `SP500` (`price`), `DTB3` (`yield`) y `CPIAUCSL` (`level`, mensual, `max_gap_days: 62` desde el 2026-10-08: FRED no tiene octubre de 2025; era 35, `publication_lag_days: 45`) | FRED |

## 5. Umbrales de decision

Los de abajo eran los umbrales **de partida** (S2 b, con B1 a B3). **El unico
cambio permitido era el del paso 11c** (A13): con el reporte de la calibracion
sintetica Santi los confirma o los cambia una vez, el cambio se commitea antes
del paso 12, y despues no se toca nada. Todo con 15 bps por lado.

**Confirmados por Santi el 2026-10-08, con un solo cambio:** la fraccion de
meseta del criterio 2 pasa de la mitad a **un cuarto**, y el candidato de "eje
casi inerte" desde 90% **se descarta**. Todo lo demas queda como estaba. La
evidencia es `docs/research/exploratorio/CALIBRACION.md` (los umbrales de
partida) y `CALIBRACION_ALTERNATIVAS.md` (los mismos caminos con otra fraccion
y sin cada criterio); el motivo esta en la seccion 9. **Desde aca no se toca
ningun umbral.**

**El motor no corta ninguna estrategia a mitad de camino.** Cada corrida recorre
su ventana entera a 1x y guarda la curva completa; los umbrales se aplican
despues, sobre el resultado. El drawdown objetivo (20% y 33%) solo sirve para
calcular cuanta exposicion entra (seccion 4): no frena nada. La unica corrida
que termina antes es la que se queda sin equity (fila "Equity en cero").

**Centro de la meseta:** para cada celda e instrumento se toma la mediana del
Calmar de la celda y sus vecinas inmediatas (un paso de grilla en un parametro).

| Punto (los huecos de B2 de los dos reportes, y las reglas de A9 y A14) | Regla |
|---|---|
| Variantes (A9) | Todo lo de esta seccion corre **por variante, por separado**. "Solo largo" y "largo y corto" eligen cada una **su** centro, con la regla de abajo y sobre su propia superficie, y recorren los criterios 1 a 6 sin mezclarse: un criterio no se cumple con un instrumento de una variante y otro de la otra. **La familia pasa en las grandes si pasa cualquiera de sus dos variantes.** Los umbrales son los mismos para las dos y no se relajan. En las chicas y en la validacion cruzada de H1 corre cada variante que llego hasta ahi, con su centro; si pasaron las dos, la familia lleva la prioridad de la mejor y el resultado muestra las dos filas |
| Tablero completo (A14) | Los seis criterios se evaluan y se reportan para **toda variante que tenga centro elegible**, sin cortar en el primero que falla: cada uno con su valor, su umbral y el margen (por cuanto paso o por cuanto no), por instrumento. **La verificacion interna corre para todas las variantes con centro**, pasen o no los criterios 1 y 2. Las chicas y la validacion cruzada siguen solo para las que pasaron; en H1 eso quiere decir que el criterio 5 figura "no corrido" si la variante no cumplio los otros cinco en el oro. El tablero es lo primero del resultado despues de la conclusion (seccion 7) |
| Como se elige el centro | Entre las celdas elegibles, la que maximiza el segundo mejor de esos valores entre los instrumentos de busqueda (con dos, el peor; en H1, el del oro). Nunca por el maximo de una celda (invariante 7). **Los centros de todas las familias y variantes se commitean antes de correr ninguna verificacion** (pasos 14a y 14b): la regla es deterministica, y asi queda probado |
| 1. Con que valor se evaluan los criterios 1 y 6 | Criterio 1: con la **mediana de la vecindad** (centro mas vecinas), no con el valor del centro, porque el centro fue elegido. Vale para el Sharpe, el Calmar **y el exceso de timing**. Criterio 6: en descubrimiento, sobre los trades del centro, con funding |
| 2. Celdas de borde | **Las esquinas no pueden ser centro** (2 vecinas en las grillas de dos parametros, 3 en las de tres). Vecinas que tienen que sostener el criterio 2, segun cuantas haya: 2 de 2, 3 de 3, 3 de 4, 4 de 5, 5 de 6. La grilla no se extiende; un centro en un borde se anota para la Fase 6 |
| 3. Elegibilidad por muestra | Solo puede ser centro una celda con el minimo de trades del criterio 4 en al menos dos instrumentos de busqueda (en H1, en el oro). Si ninguna lo cumple, la variante es **"no medible en las grandes"**: para el GO cuenta como que no paso, y el resultado lo nombra aparte (falto muestra, no se probo que no haya edge) |
| 4. Reentrada tras un stop | Decidido por Santi (A8): M1 |
| 5. Ventana del criterio 7 | El criterio 7 se elimino (A7) |
| 6. Validacion cruzada | Lista cerrada y minimo por serie: 1.5 |
| 7. Empate | Hay empate si los valores coinciden a cuatro decimales. Gana la celda mas cercana al medio de la grilla (suma, por parametro, de la distancia en pasos al punto medio); si sigue, la primera en el orden de la tabla de 1.2 |
| Eje inerte | Si a lo largo de un parametro todas las celdas vecinas dan la misma lista de trades (`trades_hash`) en un instrumento, sus vecinas no cuentan para el criterio 2 **ni entran en la mediana de la vecindad** (la que elige el centro y la de los criterios 1 y 3) en ese instrumento, y el resultado lo dice (esperado: el stop de H2 en PAXG). Si entraran, dos clones del centro arrastrarian la mediana al valor del centro, que es lo que la mediana venia a evitar. **Eje casi inerte:** por eje e instrumento se reporta que fraccion de trades comparten las vecinas (`shared_trades_fraction`). Tratar como inerte a un eje desde 90% de trades compartidos era un candidato del paso 11c: **Santi lo descarto el 2026-10-08** (en la calibracion no se activo nunca, asi que su efecto no se pudo medir). Solo cuenta el caso exactamente igual; la fraccion compartida se sigue reportando |
| Equity en cero | Si un trade deja el equity en cero o menos, la corrida termina ahi, su exceso de timing cuenta como negativo, y se informa. Caso esperable: en las series de FRED (O=H=L=C) el stop de liquidacion del corto siempre llena con gap, y Henry Hub tuvo un dia de mas de +100% en 2021 |
| "Pasaria sin funding" | Si "solo largo" no pasa con funding pero cumple los mismos criterios recalculados sin funding (1.5), el resultado la nombra asi. No es un pase: es el caso que le importa a S4, y "solo largo" en perpetuo paga un funding que en spot no existe |

Una variante **pasa en las grandes** si cumple, por instrumento:

| # | Criterio | Umbral |
|---|---|---|
| 1 | Descubrimiento | La mediana de la vecindad supera al benchmark gate de su ventana en Sharpe y en Calmar, con Calmar positivo **y exceso de timing positivo** (los tres, medianas de la vecindad) |
| 2 | Meseta | Las vecinas exigidas (tabla de arriba) conservan un Calmar de al menos **un cuarto** del centro (era la mitad hasta el 2026-10-08, paso 11c) |
| 3 | Verificacion interna | Con los mismos parametros, **exceso de timing positivo en el centro y en la mediana de su vecindad** (se corren el centro y sus vecinas, una sola vez por variante y para toda variante con centro; cuentan en N). La expectativa y el cociente de Calmar contra descubrimiento se reportan, no deciden |
| 4 | Muestra | En descubrimiento, al menos **30 trades** en tendencia (H1, H2) y **60** en momentum y reversion (H3, H4, H5), **contados sobre los trades de la variante**: en "largo y corto" sumando los dos lados; en "solo largo" hay un solo lado y el minimo es el mismo (es el de la v0.1, que era solo largo: no se baja a la mitad). En verificacion, un tercio (10 y 20). Por debajo el instrumento es **no medible**: no cuenta ni a favor ni en contra. En "largo y corto", un lado con menos de 10 trades se marca "lado no medible" (informativo) |
| 5 | Mas de un instrumento | 1 a 3 se cumplen con **la misma variante y** los mismos parametros en al menos dos instrumentos medibles, y el resultado dice que par lo sostuvo (BTC mas ETH es una sola apuesta). Para H1: en el oro, mas dos cuentas sobre el signo del exceso de timing en la validacion cruzada. Primera cuenta: 60% o mas de las series que cuentan, con al menos 8. Segunda: las monedas que cuentan son un voto, positivo solo si mas de la mitad es positiva; 60% o mas de los votos, con al menos 5. Se cumple solo si se cumplen las dos |
| 6 | Costo de ruptura | Al menos 30 bps por lado (el doble del asumido), en descubrimiento, sobre los trades del centro y con funding |

**En las chicas** (SOL y XRP perp; cada variante con su centro): una chica es
medible con al menos 20 trades (tendencia) o 30 (resto). La variante **pasa** si
la suma del exceso de timing de las chicas medibles es positiva, **no pasa** si
es cero o negativa, y es **no medible** si ninguna llega al minimo.

| En las grandes | En las chicas | Que se hace |
|---|---|---|
| Pasa | Pasa | Prioridad alta, candidata para la Fase 6 |
| Pasa | No pasa | Prioridad baja. Sin plan B (A2) |
| Pasa | No medible | Prioridad media, "sin comprobar en chicas" |
| No pasa o no medible | no se corre | Se cae |

| Conclusion | Regla |
|---|---|
| GO completo, GO reducido, NO-GO | GO completo si pasa alguna variante de alguna de H2 a H7 (H6 y H7: enmienda de 0.1), GO reducido si solo pasa H1 (en cualquiera de sus variantes), NO-GO si no pasa ninguna. **Se busca potencial, no una ganadora** (A9): alcanza con una variante de una familia. El exploratorio no ordena las que pasan ni elige entre variantes (eso es de la Fase 6), y los umbrales no se relajan por eso |
| Que significa un NO-GO | **"Este test no lo encontro", no "no hay edge".** **Un NO-GO no descarta familias ni cambia por si solo el orden del roadmap** (S4): lo que informa es un GO y el tablero de criterios por variante. Con los umbrales de partida, la calibracion ilustrativa del validador (una familia sintetica, no las reales) dio que una familia con Sharpe neto cerca de 0,6 pasaba entre 3% y 12% de las veces, y una sin edge entre 0% y 4%: NO-GO era lo esperable hubiera o no edge. El paso 11c mide eso mismo con el motor y el runner reales antes de correr, y su reporte acompaña al resultado. El resultado dice que criterio tumbo a cada variante de cada familia, y por cuanto |
| El GO reducido depende de que variante de H1 pase (S4) | Si pasa **"solo largo"** (sola o junto con la otra): vale el recorte "solo spot, sin perps ni funding"; en el oro esa variante ya es PAXG spot. Si pasa **solo "largo y corto"**: el recorte de las Fases 2 a 5 no puede sacar perpetuos ni funding, y reabre el oro en spot. El resultado por lado de "largo y corto" no rescata el recorte: para eso esta la otra variante |
| Sleeve | Sale del perfil medido en descubrimiento (S7); esa etiqueta no mueve ningun gate, y el "CAGR al DD objetivo" se reporta siempre a 20% y a 33%. El perfil del trade tampoco mueve ningun gate |

## 6. Pasos

Un commit por paso, cada uno con la suite completa verde (`pytest -n 4 --dist
loadfile` como maximo, uno a la vez). **No hay fecha ni timebox** (A11): manda
el orden de dependencias de 6.1, que tambien da tanda, tamaño y gate; el numero
de paso ya no es el orden de ejecucion. La columna de invariantes usa los de
`CLAUDE.md` seccion 1. Si un gate devuelve **REDISEÑO**, se vuelve aca; no se
parchea.

| Paso | Contenido | Invariantes | Test que lo cubre |
|---|---|---|---|
| 0 | [SANTI] aprueba esta version (la seccion 9 ya no tiene decisiones abiertas); el documento se commitea como pre-registro | 7, 8 | no aplica |
| 1 | **SELLA EL HOLDOUT:** `holdout.yaml` con `known_exposure`, `research/holdout.py` (velas, externas, funding), `test_holdout_seal.py` | 8, 10 | `test_holdout_seal.py` |
| 1b | **Contratos del motor como codigo** (2.1): `backtest/position.py` con `CostSpec`, `Side`, `funding_path`, `validate_trade`, `trade_net` y `equity_curve` (con y sin funding), y `tests/helpers_backtest.py` | 1, 2 (declarado), 6 | `test_backtest_position.py` |
| 1c | **[VERIFICAR] 2, 3 y 4, con el sello ya integrado.** Los corre el PM por los cargadores sellados, con conteos acotados al corte y sin imprimir precios: filas con O=H=L=C por año en XAUUSD, filas con precio no positivo por serie externa, y tiempo y memoria de una carga de BTC perp. Se anotan en la seccion 10. Si alguna serie de validacion cruzada ademas de WTI tiene precio no positivo, sale de la lista de 1.5 antes del paso 10 | 8 | `test_holdout_seal.py` (los cargadores) |
| 2 | Datos: `since` nuevos de SOL y XRP en `universe.yaml` (A3), las tres series nuevas en `external.yaml`, y **relleno hacia atras del funding**: hoy `sync_funding` arranca desde el ultimo evento guardado y no baja lo anterior al primero | 10 | `test_data_manifest.py`; test nuevo de relleno en los de funding |
| 3 | [SANTI] corre `python -m sr_aurum.data sync`, `funding`, `external` y `gaps`. **Lo corre el, no un agente.** Un hueco sin explicar en lo nuevo se explica antes de seguir (criterio de la Fase 1); ese criterio mira el salto de precio a traves del hueco: solo pre-corte y solo ese numero | 10 | no aplica |
| 4 | Indicador SMA con sus cuatro reglas, y `ema_trend_down` (A5) | 1 | paridad, referencia, truncamiento, warmup |
| 5 | Schema y loader: `direction: both`, `short_entry`, `short_exit` | 6 | `test_config_yaml.py` |
| 6 | Motor: M1, M3 y M6 en el largo (apertura siguiente, flanco, SL con gap, `trade_start`) | 1, 6 | `test_backtest.py` |
| 7 | Motor: M4, M5 y M2 en el loop (costo, exposicion, camino de cada trade con sus dos extremos, cierre `end`, equity y DD por vela con el `equity_curve` del paso 1b) | 1, 2 (declarado), 6 | `test_backtest.py` |
| 8 | Motor: M7 y M8 (lados como catalogo, corto, dar vuelta, liquidacion, y el funding del paso 1b aplicado en el loop) | 1, 2 (declarado), 6 | `test_backtest.py` |
| 9 | Cuatro commits (9a, 9b, 9c, 9d): `backtest/metrics.py` (set del roadmap, exceso de timing con las dos series pasivas, CAGR al DD objetivo, perfil del trade, largo sin funding, costo de ruptura), `research/plateau.py`, `research/benchmarks.py` y `research/decision.py` (los criterios y el tablero) | 6, 7 | `test_backtest_metrics.py`, `test_research_plateau.py`, `test_research_benchmarks.py`, `test_research_decision.py` |
| 10 | `config/research/exploratorio.yaml`: familias en sus dos variantes, grillas, ventanas de 1.3 (las de SOL y XRP salen de la regla de 1.3, ya con el dato real), la lista de series sin funding, costos y umbrales (el unico lugar donde viven los numeros de la seccion 5); su cargador `research/preregistro.py`; y **el test de integracion entre frentes** | 1, 6, 7 | `test_research_preregistro.py` (carga, y cada celda resuelve sus arboles en las dos variantes: dos y cuatro) y `test_exploratorio_integration.py` (6.1) |
| 11 | `scripts/exploratorio/`: runner con registro y benchmarks (11a) y reporte (11b). El runner separa cargar (solo por `research/holdout.py`) de correr sobre marcos ya cargados: el 11c usa lo segundo, con marcos sinteticos. Sin tests propios (relajado); se prueban a mano contra una base sintetica | 1, 6, 8 | el estatico del paso 1 |
| 11c | **Calibracion sintetica.** Con el runner y el motor reales, sobre una base sintetica (ningun dato real), se corre la regla de decision completa de la seccion 5 en cuatro mundos: sin edge y sin deriva; sin edge con un tramo de alza y otro de baja en descubrimiento; y con un edge plantado de Sharpe neto cercano a 0,5 y a 1,0. Dos instrumentos con correlacion 0,85, familias de 4h (H2 y H3), al menos 100 caminos por mundo. Se reporta cuantas veces pasa cada variante y que criterio la tumba. No entra a `corridas.jsonl` ni al N. Con ese reporte Santi confirma o cambia los umbrales UNA vez, y el cambio se commitea antes del paso 12. Despues del paso 12 no se toca nada. **Donde vive:** `scripts/exploratorio/calibrate.py`, sin tests y con las semillas escritas en el script; arma su base sintetica en memoria y no abre `data/` (el test estatico del sello lo cubre). Su reporte queda en `docs/research/exploratorio/CALIBRACION.md`: el tablero por mundo y, aparte, la fraccion de trades compartidos por eje (el candidato de "eje casi inerte" de la seccion 5). **El PM frena aca** [SANTI]: el cambio, si lo hay, es un solo commit a `config/research/exploratorio.yaml` y a la seccion 5 de este documento | 7, 8 | el estatico del paso 1 |
| 12 | **Benchmarks:** se corren sobre todas las ventanas y se commitean; la regla trivial, una vez sobre toda la historia pre-corte de BTC spot | 8 | no aplica |
| 13 | **PRIMERA CORRIDA:** descubrimiento (510 corridas: 255 por variante, con H6 y H7; 0.1). Commit de `corridas.jsonl` | 7, 8 | no aplica |
| 14a | **Centros** de todas las familias y variantes, con la regla de la seccion 5. Se commitean antes de correr ninguna verificacion | 7, 8 | no aplica |
| 14b | Sensibilidad de costo, benchmark "solo el filtro" (H3 y H4) y **verificacion interna** de toda variante con centro (centro y vecinas, una vez por variante) | 7, 8 | no aplica |
| 15 | Solo variantes que pasaron: chicas y validacion cruzada de H1 | 8 | no aplica |
| 16 | `RESULTADO_EXPLORATORIO.md` | 7, 8 | no aplica |

### 6.1 Construccion en paralelo (A12)

Pedido de Santi: varios agentes a la vez, con archivos que no se toquen, para
commitear cada progreso por separado. **Regla dura: dos frentes de la misma
tanda no comparten ningun archivo.** Revisado contra el repo, archivo por
archivo. `+` crea, `~` modifica; rutas desde la raiz del repo.

| Frente | Tanda | Pasos | Tamaño | Archivos | Depende de |
|---|---|---|---|---|---|
| S. Sello | 0 | 1 | S | + `config/research/holdout.yaml`; + `src/sr_aurum/research/__init__.py`; + `src/sr_aurum/research/holdout.py`; + `tests/test_holdout_seal.py` | Paso 0. **Se integra primero** |
| P. Posicion | 0 | 1b | M | + `src/sr_aurum/backtest/position.py`; ~ `src/sr_aurum/backtest/__init__.py`; + `tests/test_backtest_position.py`; + `tests/helpers_backtest.py` | Paso 0 |
| C. Schema | 0 | 5 | S | ~ `src/sr_aurum/config/schema.py`; ~ `src/sr_aurum/config/loader.py`; ~ `tests/test_config_yaml.py` | Paso 0 |
| B. Datos | 0 | 2 | S | ~ `config/data/universe.yaml`; ~ `config/data/external.yaml`; ~ `src/sr_aurum/data/funding.py`; ~ `tests/test_data_funding.py`; ~ `tests/test_data_manifest.py`. Todo `src/sr_aurum/data/`, `config/data/` y `tests/test_data_*.py` queda reservado a B | Paso 0. No cambia la firma de `read_funding`, `load_frames` ni `read_daily`, que usa S |
| A. Motor | 1 | 6, 7 y 8, en serie | M, S, M | ~ `src/sr_aurum/backtest/simple.py`; ~ `tests/test_backtest.py` | P y C |
| D. SMA | 1 | 4 | S | + `src/sr_aurum/rules/_sma.py`; ~ `src/sr_aurum/rules/_ema.py`; ~ `tests/conftest.py`; + `tests/fixtures/indicators/sma.csv`; ~ `tests/fixtures/reference/generate.py` y `meta.json`; + `tests/fixtures/reference/synthetic/sma.csv` y `btcusdt_1h/sma.csv`; ~ `tests/test_warmup_sufficiency.py` y, solo si hace falta, `tests/test_indicator_reference.py` | Solo la tanda 0 integrada |
| E1. Metricas | 1 | 9a | M | + `src/sr_aurum/backtest/metrics.py`; + `tests/test_backtest_metrics.py` | P |
| E2. Meseta y decision | 1 | 9b y 9d, en serie | M | + `src/sr_aurum/research/plateau.py`; + `tests/test_research_plateau.py`; + `src/sr_aurum/research/decision.py`; + `tests/test_research_decision.py` | S (el paquete) |
| E3. Benchmarks | 1 | 9c | S | + `src/sr_aurum/research/benchmarks.py`; + `tests/test_research_benchmarks.py` | S y P |
| PM. Verificaciones | al cerrar la tanda 0 | 1c | S | Ninguno de codigo: anota en la seccion 10 de este documento | S integrado; usa `data/` por los cargadores sellados |
| Santi. Descarga | apenas pueda | 3 | S | `data/` de la raiz (fuera de git) | B integrado y con su gate |
| G. Pre-registro | 2 | 10 | M | + `config/research/exploratorio.yaml`; + `src/sr_aurum/research/preregistro.py`; + `tests/test_research_preregistro.py`; + `tests/test_exploratorio_integration.py` | A, C, D, E1, E2 y el paso 3 (fechas reales de SOL y XRP) |
| H1. Runner | 2 | 11a | M | + `scripts/exploratorio/run.py`, `registro.py` y `benchmarks.py` | Tandas 0 y 1, y la firma de `load_preregistro` (2.1). Se prueba a mano con G integrado |
| H2. Reporte | 2 | 11b | M | + `scripts/exploratorio/report.py` | Los campos del registro (seccion 4), E1 y E2 (el tablero sale de `decision.py`) |
| K. Calibracion | 3 | 11c | M | + `scripts/exploratorio/calibrate.py`; + `docs/research/exploratorio/CALIBRACION.md` | G, H1 y E2 integrados. **Al terminar, el PM frena y Santi confirma o cambia los umbrales** |
| Corridas | 4 | 12, 13, 14a, 14b, 15 y 16, en serie, con Santi | S, M, S, S, S, M | + `docs/research/exploratorio/corridas.jsonl`; + `docs/research/RESULTADO_EXPLORATORIO.md` | Todo integrado y los umbrales confirmados. Sin paralelo |

| Tema | Regla |
|---|---|
| Camino critico | Tanda 0 (el mas largo de S, P, C y B), despues el motor **6, 7 y 8 en serie** (un solo archivo), despues G, despues la calibracion (11c) con la confirmacion de Santi, despues las corridas. D, E1, E2 y E3 corren al costado y terminan antes que el paso 8; H va junto con G. **El paso 3 es tiempo de reloj de Santi**: si la descarga o un hueco sin explicar tardan mas que el motor, el camino critico pasa por ahi (G necesita las fechas reales). Por eso B va en la tanda 0 |
| Partir el motor | Se parte **una vez**: sale `position.py` (costos, lados, funding, equity; 2.1). Vale la pena porque es justo lo que otros frentes importan: sin eso E1 y E3 esperan al paso 7, y el paso 8 carga tambien con el funding. No rompe "una sola semilla": no tiene loop ni señales, y `simple.py` la usa para su propio equity; lo confirma el `design-reviewer`. **No se parte mas** (fills del stop o flancos en modulos propios): los une el mismo loop, y el camino critico seguiria siendo 6, 7 y 8 sobre un archivo |
| Archivos que pedian dos frentes | `tests/conftest.py`: solo D; los helpers de trades van en `tests/helpers_backtest.py` (P). `tests/test_backtest.py`: solo A; los tests de `equity_curve` se mudan (2.1). `backtest/__init__.py`: solo P (A no lo necesita: `run_backtest` y `BacktestResult` ya se exportan; `metrics.py` se importa por su ruta). `research/__init__.py`: solo S. `rules/__init__.py`: nadie, descubre `_sma.py` solo. `test_indicator_parity.py` y `test_truncation_invariance.py`: nadie, leen `INDICATOR_SPECS` y `PARAM_POOL`. Docs (`CLAUDE.md`, `ROADMAP.md`, `docs/research/`): ningun frente; un commit del PM al cerrar cada tanda |
| Nombres prohibidos | El test estatico del sello (seccion 3, test 5) lee `backtest/`, `research/` (salvo `holdout.py`) y `scripts/exploratorio/`, comentarios y docstrings incluidos. `position.py`, `metrics.py`, `plateau.py`, `decision.py`, `benchmarks.py` y `preregistro.py` reciben series, trades o metricas como argumento, y `calibrate.py` fabrica sus propias series; solo los scripts cargan datos, y solo por `research/holdout.py` |
| Test de integracion | `tests/test_exploratorio_integration.py` (G, tanda 2), con velas sinteticas: (1) cada celda del pre-registro resuelve y corre en el motor, en las dos variantes; (2) los trades de una celda de cada familia y variante no cambian al truncar (el guard de M1); (3) lo que devuelve el motor pasa por `validate_trade`, `metrics.py`, `plateau.py` y `decision.py` sin adaptar nada, y componer `trade_net` da el final del equity; (4) la regla trivial corre con la SMA. Es el primer punto donde A, C, D y E se prueban juntos |
| Fixture de la SMA sin `data/` ni red | Unico caso donde un frente podria necesitar `data/`: `tests/fixtures/reference/generate.py` rearma el tramo real desde los zips de `data/raw/` y, si no estan, sale a la red. D le agrega la opcion de saltear ese paso (el tramo ya esta en git, con su sha256 en `meta.json`) y, al regenerar, solo pueden aparecer `sma.csv` y la entrada `sma` de `meta.json`; cualquier otro diff frena. TA-Lib 0.8.1 y numpy 2.4.4 estan en el `.venv` y son los de `meta.json` (comprobado) |
| Reglas generales | Worktree por agente, `PYTHONPATH` al `src` del worktree, tests livianos por frente y suite completa solo del PM, integracion por `cherry-pick` de a un commit, cuando frena el PM y cuando corre un gate: **`docs/ORQUESTADOR_FASES.md`, seccion 8**. No se repiten aca; CPU y frenadas las cerro Santi (seccion 9). Lo propio de este trabajo: S se integra primero; 6, 7 y 8 en ese orden; los generadores de fixtures tambien van con el `PYTHONPATH` del worktree; y si a un frente no le alcanza un contrato de 2.1, frena y eleva |
| Donde frena el PM | Al cerrar las tandas 0, 1 y 2 (`ORQUESTADOR_FASES.md`, seccion 8). **Despues del 11c**: Santi mira el reporte de calibracion y confirma o cambia los umbrales una vez; el cambio se commitea antes del paso 12 y despues no se toca nada. Y en cada paso de las corridas (12 a 16), que van de a uno y con Santi. Un fallo o una consulta frena solo ese frente |
| Gates de este trabajo | `strategy-validator` sobre este plan (v0.5), antes de la tanda 0. `security-reviewer` sobre el commit integrado de B, **antes del paso 3** (es codigo de red que Santi va a ejecutar) y, como siempre, antes del merge. `mutation-tester` y `design-reviewer`, una vez cada uno, al cerrar la tanda 1, sobre la rama integrada (pasos 1b a 9): el segundo mira que no nacio un motor paralelo ni cadenas de `if` por lado. `strategy-validator` sobre el resultado (paso 16), con reporte en `docs/reportes_agentes/strategy-validator/` |

**Ajustes de construccion (Santi, 2026-10-07, al cerrar la tanda 0).** No tocan
familias, grillas, ventanas ni umbrales: cambian en que orden y donde se
construye.

| Ajuste | Que queda |
|---|---|
| Arreglo V1 del `security-reviewer` (paso 2) | Un paso chico extra del frente B en la tanda 1: `fetch_funding_history` rechaza eventos fuera del rango pedido, con test. Antes del paso 3 |
| Test de `iterdir` | `tests/test_data_download.py::test_agg_trades_bad_checksum_raises_and_leaves_no_zip` compara el listado ordenado (`sorted`): dependia del orden del sistema de archivos. Va con el arreglo V1 |
| Fixture de referencia de la SMA (paso 4) | Lo genera Santi en su PC con TA-Lib (version de `meta.json`). En la nube D hace el resto del paso 4; el test de referencia de la SMA puede quedar rojo hasta entonces |
| Paso 10 en dos commits | En la nube, G hace todo el paso 10 menos las ventanas de SOL y XRP (chicas). Las completa un commit chico en la PC, despues del paso 3, con la regla de 1.3. Solo las usa el paso 15 |
| Modelo por agente | El PM elige modelo y exigencia por frente para bajar costo: Opus alta en lo que decide el resultado (motor, metricas, decision, pre-registro, runner, calibracion), Sonnet donde el procedimiento ya esta escrito (V1, SMA, benchmarks, reporte). Los gates, en Opus |

**Ajuste de datos (Santi, 2026-10-08, despues de bajar la historia del paso 3).**
El `sync` dejo cuatro huecos de dias enteros en lo nuevo: en `usdm_perp`
SOLUSDT y XRPUSDT faltan 2022-02-26 a 2022-02-28 y 2022-04-01 a 2022-04-02.
Causa: los dumps mensuales de esos dos meses estan incompletos; los cinco dias
existen como dumps diarios con su `.CHECKSUM` (comprobado en el listado de Data
Vision). Santi eligio completarlos (opcion A) en vez de declararlos.

| Paso | Contenido | Archivos | Test que lo cubre | Gate |
|---|---|---|---|---|
| 2c | **`sync` completa un mensual incompleto con los diarios.** Para cada mes cuyo dump mensual esta ingerido, si la serie no tiene ninguna vela en un dia UTC entero de ese mes (dentro de `[since, fin)`), se pide el dump diario de ese dia por el mismo camino de siempre (`fetch_dump` con checksum, `parse_klines`, `insert_candles`, `ingest_log`, cuarentena). Solo dias enteros: un hueco parcial (las paradas del spot) no pide nada. Un diario que no existe (404) queda en `missing_404` y el hueco sigue; un conflicto de vela o un checksum que no coincide siguen siendo error. Es idempotente: un diario ya ingerido no se vuelve a pedir. El reporte suma que dias se completaron. **Es una reparacion que se pide, no el comportamiento por defecto** (PM, 2026-10-08, ante la consulta del implementador): `sync_symbol(..., complete_months=False)` y `python -m sr_aurum.data sync --completar-mensuales`. Sin la opcion, `sync` hace exactamente lo de siempre: no suma consultas ni pedidos 404 a las corridas normales, y los tests existentes no se tocan | `src/sr_aurum/data/download.py`, `src/sr_aurum/data/candles.py` (la consulta de dias con velas), `src/sr_aurum/data/cli.py` (la linea del reporte), y sus tests | `tests/test_data_download.py` y `tests/test_data_candles.py`, contra el servidor de loopback | `security-reviewer` sobre el commit integrado, **antes** de que Santi vuelva a correr `sync` |

Despues del 2c Santi corre `sync --completar-mensuales` y el reporte de huecos no puede
mostrar ninguno sin explicar anterior al corte. Solo lo usa el paso 15
(chicas); los pasos 12 a 14b no dependen de SOL ni de XRP.

**Ajuste del reporte, posterior a las corridas (Santi, 2026-10-09, opcion (a)).**
Va despues de los pasos 12 a 15 y con el resultado a la vista: se declara como
desvio en el resultado (seccion 7, fila 3). **No toca `exploratorio.yaml` ni
`holdout.yaml`, ni ninguna familia, grilla, ventana o umbral, y no cambia la
conclusion:** solo decide como figura una etapa que no se puede correr.

Que paso: la unica variante que paso en las grandes es H1 "solo largo" con
centro F=10, S=200. Su warmup son 1.600 velas diarias y la regla de 1.3 pone el
inicio de cada chica en `inicio + warmup del centro`: en SOL y en XRP eso cae
despues del corte. Es el "0 dias" que la tabla de 1.3 ya traia para S=200. El
pre-registro se niega, bien, a armar esa corrida (`Preregistro.runs("chicas")`
da `ValueError`), asi que no hay linea en el registro, y el reporte dejaba la
variante "pendiente" en vez de "no medible": el contrato no decia como se
escribe "no se puede correr". La seccion 5 ya lo resuelve (una chica sin el
minimo de trades es no medible; si ninguna llega, la variante es no medible y
la prioridad es media, "sin comprobar en chicas"): una chica sin ninguna vela
operable tiene cero trades.

```
# research/preregistro.py (paso 15b)
Preregistro.small_windows(familia, variante, cell) -> dict[str, bool]
    # por chica, en el orden de chicas.instrumentos: True si inicio + warmup de la celda < fin (hay
    # al menos una vela que puede abrir), False si no. ValueError si faltan las ventanas de las
    # chicas o la celda no es de la grilla, como runs("chicas"). runs("chicas") no cambia: sigue
    # negandose si una chica pedida no tiene ventana operable (el runner no decide nada)
# research/decision.py (paso 15b)
evaluate_small(results: dict[str, tuple[float, int] | None], familia, th) -> SmallResult
    # None = la chica no tiene ventana operable segun el pre-registro (no se pudo correr): no es
    # medible y no entra a la suma. {} sigue siendo error ("no se corrio" no es "no medible").
    # Todas None: SmallResult("no medible", None, ())
# scripts/exploratorio/report.py (paso 15b)
#   evaluate_states: para una variante que paso, pide small_windows de su centro. Las chicas con
#   ventana operable necesitan su linea en el registro ("no corrido" o "incompleto" si falta, como
#   hoy); las que no, van a evaluate_small como None. La seccion 6 las muestra con su motivo.
# scripts/exploratorio/report.py (paso 15c, cosmetico)
#   la linea "No pasa:" de cada variante muestra el margen del criterio 6 en bps por lado, como
#   la tabla (hoy lo muestra como fraccion: -0.00377 por -37,7 bps)
```

| Paso | Contenido | Archivos | Test que lo cubre |
|---|---|---|---|
| 15b | Una chica sin ventana operable es "no medible" | `src/sr_aurum/research/preregistro.py`, `src/sr_aurum/research/decision.py`, `scripts/exploratorio/report.py` y sus tests | `test_research_preregistro.py` (con el centro real de H1 las dos chicas dan False; con una celda de H5, True) y `test_research_decision.py` (None no es medible ni suma; todas None es no medible; `{}` sigue siendo error) |
| 15c | Margen del criterio 6 en bps en la linea "No pasa:" | `scripts/exploratorio/report.py` | a mano contra el registro real: la linea y la tabla dicen lo mismo |

No se cubre el caso mixto (una chica con ventana y otra sin, en la misma
variante): el reporte lo evalua, pero `runs("chicas")` sigue negandose a armar
la etapa. En este exploratorio no ocurre; queda anotado para la Fase 6.

## 7. Formato de `RESULTADO_EXPLORATORIO.md`

| # | Seccion | Contenido |
|---|---|---|
| 1 | Conclusion | Cinco lineas: GO completo, GO reducido o NO-GO, por que, **que variante de que familia lo sostuvo**, y que significa (seccion 5) |
| 2 | **Tablero** (A14) | Lo primero despues de la conclusion. Una fila por familia, variante, criterio (1 a 6) e instrumento, para toda variante con centro elegible: valor, umbral, margen (por cuanto paso o por cuanto no) y estado (pasa, no pasa, no medible, no corrido). Las variantes sin centro figuran con su motivo. Marca "pasaria sin funding" donde corresponda. Cierra con los umbrales usados, si cambiaron en el 11c (con el commit) y que decia la calibracion para esos umbrales |
| 3 | Que se corrio | Commits del pre-registro, del sello, de la calibracion y de cada tanda; N por familia, por variante y total; repeticiones y corridas anuladas; desvios del pre-registro, con fecha (no cuentan como resultado) |
| 4 | Declaraciones | `float`; costos, con un solo modo de fill (el deslizamiento del stop va dentro de los 5 bps); caja a 0% y Sharpe sin tasa; dos variantes por familia, o sea dos intentos; **largo en perpetuo con funding:** paga un funding que en spot no existe y puede dar NO-GO a una regla viable en spot, y el "sin funding" es una aproximacion y no un backtest en spot; **funding en el borde:** `t_in <= evento < t_out` le da el evento de la hora exacta a la posicion que abre, y en el exchange lo paga la que estaba abierta en ese instante (la que cierra): misma cantidad de eventos por trade, distinto evento, tipicamente 1 bp contra 30 bps de ida y vuelta; **stop fechado al cierre de la vela:** exacto mientras el funding sea cada 8 h y la vela base de 1h o 4h (SOL tiene 75 eventos pre-corte mas de los que dan tres por dia: hubo un tramo con otro intervalo); el gate 50/50 va en spot y no paga funding, contra una estrategia en perpetuo que si: conservador; **verificacion y chicas arrancan afuera:** una regla lenta pierde la tendencia que ya venia; oro sobre XAUUSD y PAXG sin funding, con costo de PAXG y premio sin modelar, y corto de oro no operable antes de 2025-03: un pase de H2 sostenido por PAXG en "largo y corto" incluye un corto que no era operable y no tiene funding; **chicas:** la suma del exceso la domina SOL, por su volatilidad; el apalancamiento no se probo (A10); S&P sin dividendos; `DTB3` y `CPIAUCSL`; alineacion del 50/50; la cripto equiponderada con las series que existan en cada fecha; trades `end` fuera de las metricas por operacion; huecos con `allow`; series excluidas; corridas que terminaron con el equity en cero y liquidaciones (cantidad); la exposicion conocida de `known_exposure`; que el holdout que queda es un solo regimen |
| 5 | Por familia | Un bloque por variante: la superficie (Calmar por celda e instrumento, con el centro, su vecindad y los ejes inertes marcados, la dispersion por eje y la fraccion de trades que comparten las vecinas de cada eje); set completo del centro contra cada benchmark, por instrumento, en descubrimiento y en verificacion, **en total y por lado**; en H3 y H4, la corrida de "solo el filtro" al lado; funding por lado, y **el lado comprado con y sin funding**; CAGR al DD de 20% y de 33%; **el perfil del trade** (duracion y excursiones, en total y por lado); costo de ruptura y metricas a 30 bps; stops por celda; trades y velas junto a huecos; y que par sostuvo el criterio 5 |
| 6 | Chicas y validacion cruzada | Por variante y por serie: ventana, eventos de funding aplicados, trades, exceso de timing y signo; en H1, las dos cuentas del criterio 5 |
| 7 | Tabla final | Una fila por familia y variante: grandes, chicas, prioridad, perfil medido (acierto y payoff juntos), racha maxima de perdidas, tramo plano mas largo, costo del funding del lado comprado y duracion mediana del trade |
| 8 | Cierre | Lo que no se pudo medir; la implicancia para las Fases 2 a 5 segun S4 y segun que variante de H1 paso; y lo anotado para la Fase 6, que incluye las tres lineas de A10 (seccion 10) |

## 8. Que se tomo de los dos reportes del gate

| Parte del reporte sobre la v0.1 | Se tomo | Donde, o por que no |
|---|---|---|
| REDISEÑO y B1 a B3 | Si | A2, A6, A7, A8 y la seccion 5 |
| "A DECLARAR", todo | Si | Fila 3 de la seccion 7 y la conclusion de la seccion 5 |
| "NO TOCAR" | Sin cambios | M1 a M6, alineacion MTF, externas, N, warmups |
| Sellar antes de tocar el motor; test estatico ampliado a `backtest/` y motor solo con datos sinteticos; fixtures post-corte como exposicion conocida | Si | Paso 1 (lo primero que se integra, 6.1) y seccion 3, tests (5) y (6) |
| Registro con linea de inicio y de fin, hash encadenado, archivo fuera del chequeo de arbol sucio, N sobre celdas unicas | Si | Secciones 3 y 4 |
| Tests para la seleccion del centro y el 50/50; truncamiento del motor con los cinco arboles | Si | `research/plateau.py` y `research/benchmarks.py` (paso 9); M1 |
| SMA; DOGE afuera; verificar la vecindad y no solo el centro; ejes inertes | Si | A5, A4, criterio 3, seccion 5. Las cadenas de stop y reentrada ya no existen (A8); se reportan los stops por celda |
| Costo de ruptura sobre la media logaritmica; drawdown contra el extremo adverso de la vela | Si, informativos | Seccion 4 y M2 |
| Conteo ciego de trades antes de congelar umbrales | **No** | Abre una puerta nueva: tocar umbrales despues de ver algo de los datos reales. Los conteos salen con la primera tanda. La calibracion del 11c (A13) no es esa puerta: corre sobre series sinteticas |

| Parte del reporte sobre la v0.4 | Se tomo | Donde, o por que no |
|---|---|---|
| REDISEÑO: la regla casi no puede decir GO | Si, la opcion A (decision de Santi) | A13, paso 11c con el texto del validador, intro de la seccion 5. De la opcion B se tomo la frase sobre el NO-GO (S4) |
| B1: exceso de timing | Si, con su texto | Seccion 4; `passive_log_returns` y `timing_excess` en 2.1; sus tres tests. `signed_exposure` paso a `side_fractions`, porque la cuenta nueva usa las dos fracciones y no su diferencia |
| B2.1: segunda cuenta del criterio 5 de H1 | Si, con su texto | Criterio 5 |
| B2.2: ventana de las chicas y cobertura de funding | Si, con su texto y **una correccion**: la serie de funding vacia se acepta para las de oro y tambien para las 13 de validacion cruzada, que corren sin funding | 1.3, paso 10, campo `eventos_funding` |
| B2.3 y B2.4: con que valor se evaluan los criterios 1 y 6; ejes inertes fuera de la mediana | Si | Seccion 5 (filas 1 y "Eje inerte"), `neighborhood_median` y `choose_center` en 2.1 |
| B2.5: trades `end` | Si, sin `leverage_limits`, que ya no existe | 2.1, fila "Trades `end`" |
| B2.6: equity en cero | Si, con su texto | Seccion 5, M2, M7, `ruined_at` |
| Corte interno comun por familia | Si | 1.1; 1.3 y 1.4 recalculadas para ETH y PAXG |
| Centros commiteados antes de verificar | Si | Pasos 14a y 14b |
| La regla trivial arranca afuera | Si | Benchmarks de la seccion 4 y paso 12 |
| Benchmark "solo el filtro" para H3 y H4 | Si, informativo; en "largo y corto" se le sumo el espejo | Benchmarks de la seccion 4 y paso 14b |
| Eje casi inerte | La fraccion de trades compartidos, si. **El umbral de 90%, no se fija aca** | Era un candidato del 11c: Santi lo descarto el 2026-10-08 (seccion 5) |
| Tope de apalancamiento fuera de muestra; texto de "Como leerla"; Calmar apalancado fuera de la tabla final; punto f | **Sin efecto** | El apalancamiento salio del exploratorio (A10) |
| Etiqueta "pasaria sin funding" | Si | Seccion 5 y tablero de la seccion 7 |
| [VERIFICAR] 2, 3 y 4 despues del sello | Si | Paso 1c |
| `conflicts > 0` como anomalia; flanco en la vela del stop | Si | M7 y el runner; test de reentrada de M1 |
| S9: decir cuando PAXG sostiene un pase de "largo y corto" | Si | Criterio 5 (que par lo sostuvo) y declaraciones |
| "A DECLARAR", todo | Si | Fila 4 de la seccion 7; lo que faltaba en `known_exposure`, seccion 3; el hueco nuevo, paso 3 |
| "NO TOCAR" | Sin cambios | M1, M3, M7, M8, "en posicion", ultima fila del camino, costo de 15 bps, sello y registro |

## 9. Decisiones de Santi

| Cerradas (no se reabren) | Como quedo |
|---|---|
| Antes del 2026-10-06 | Drawdown por sleeve, sleeves por perfil, holdout (c), warmups 1,5x, PSAR lento afuera (`CLAUDE.md` seccion 10 y la propuesta) |
| 2026-10-06 | **S2** umbrales: (b) con B1 a B3. **S5** familias: (b), las cinco con SMA. **S6** gate: (a), solo el 50/50 (y comprar y mantener oro en la ventana larga de H1). **S8** chicas: (c), mas historia; "no medible" es un tercer estado. **Plan B:** sale, a la Fase 6. **Corto:** largo y corto en la misma estrategia, corto en perpetuo a 1x con funding real, oro sin funding. **Reentrada:** tras un stop, recien con una señal nueva; sin cooldown. **DOGE:** afuera. **Caja:** 0% fuera de posicion, Sharpe sin tasa, sin criterio de piso |
| 2026-10-06, respuestas a la v0.2 | **El corto sigue**, con el costo declarado (dos pasos nuevos y el relleno del funding). **S15** mercado: (a), todo en perpetuos, "por simplicidad", discriminando cuanto costo el funding para comparar spot contra futuros. **S16** plazo: no hay; "lo ideal es hacerlo cuanto antes, pero no es un proyecto a entregarle a alguien". **S17** historia: (a), XRP desde 2020-09-01 y SOL desde 2021-03-01, en spot y en perpetuo. **Variantes:** cada familia en "solo largo" y en "largo y corto", y pasa con cualquiera; "no estamos buscando a la ganadora, buscamos alguna que demuestre potencial". **Paralelo:** construir con varios agentes a la vez, con archivos que no se toquen, para commitear por separado (6.1) |
| 2026-10-06, respuestas a la v0.3 | **S18** apalancamiento: quedo como dato del informe ("el leverage se que aumenta el DD pero puede ser util en trades cortos si tienen un fuerte upside, es lo que quiero ver si rinde"); **despues salio del exploratorio**, ver la fila de abajo. **S19** CPU en paralelo: "los test corren livianos por su cuenta y la suite al finalizar la corres vos"; cada agente corre solo su archivo de tests, sin `-n`, y la suite completa la corre solo el PM al integrar, de a una, con `-n 4`. Fuera del paralelo sigue la regla de siempre. **S20** cuando frena el PM: "frenas al final de cada tanda"; un fallo o una consulta frena solo ese frente, y holdout, `push`, PR, merge, instalar y bajar archivos siguen parando siempre. La regla general quedo en `docs/ORQUESTADOR_FASES.md`, seccion 8 |
| 2026-10-06, despues del gate sobre la v0.4 | **Las nueve pendientes: aprobadas** ("dale"); estan en la tabla de abajo. **REDISEÑO del validador:** opcion A, calibrar antes de la primera corrida (paso 11c, A13): los umbrales de S2 pasan a ser los de partida. **S18** apalancamiento: **sale, a la Fase 6**. Con velas de 1h no se puede probar scalping bien, y el stop tiene que ser porcentual a la posicion (a `L` veces el stop en precio es `stop / L`): apalancar cambia los trades y no sale de multiplicar las mismas corridas. Queda el perfil del trade. **Tablero:** "vamos a poder evaluar donde pierde en vez de cuales pasaron" (A14) |

| # | Decision | Como quedo (aprobadas por Santi el 2026-10-06) |
|---|---|---|
| S3 | Costos | (a) 10 + 5 bps por lado en todo, sensibilidad a 30 |
| S4 | Si el GO reducido cambia las Fases 2 a 5 | (c) es insumo obligatorio del diseño de la Fase 2; recortar exige una decision escrita en `ROADMAP.md`. Un NO-GO no descarta familias ni cambia por si solo el orden del roadmap |
| S7 | Sleeve, huecos, 75/25 | (a) por perfil medido (acierto de 55% o mas, conservador; 45% o menos, agresivo; en el medio, contra los dos); (a) `allow`; (a) el 75/25 queda para la Fase 6 |
| S9 | SOL en H2 | (b) sale de la busqueda y entra PAXG 4h |
| S10 | `trade_start` | (a) se agrega (M6) |
| S11 | Sobre que se parte 2/3 y 1/3 | (a) sobre el tramo evaluable, con el corte interno comun por familia (1.1) |
| S12 | Donde viven las metricas | (a) en modulos con tests |
| S13 | Series de benchmark | (a) `role: control`, sin tocar codigo |
| S14 | Fecha del corte | (a) `2023-10-01T00:00:00Z`, fija |

**La del paso 11c, cerrada el 2026-10-08** [SANTI]: con el reporte de la
calibracion sintetica, los umbrales de la seccion 5 quedan confirmados con un
cambio. No queda ninguna abierta.

| Punto | Como quedo | Por que |
|---|---|---|
| Fraccion de meseta (criterio 2) | **Un cuarto** (era la mitad) | Con la mitad, el GO sintetico (H2 o H3) daba 1% y 2% en los dos mundos sin edge y 14% y 33% en los dos con edge; con un cuarto, 2% y 4%, y 16% y 46% (`CALIBRACION_ALTERNATIVAS.md`, seccion 1). El criterio 2 era el que mas tumbaba en los cuatro mundos. Santi objeto que cambiar un parametro cambia el contexto de la señal y que las vecinas no tienen por que ir de la mano; el PM le dio la razon en una parte: los pasos de estas grillas son grandes (cada paso de la media de H2 la duplica), una vecina es otra estrategia y no un retoque, y pedirle la mitad del Calmar del centro era pedir de mas. No se saco el criterio: sin el, el mundo de alza y baja da 9%. Un octavo da casi lo mismo que pedir solo que la vecina no pierda (2% y 6%, y 20% y 51%): se eligio un cuarto, que todavia exige algo |
| Los demas umbrales | **Como estaban** | Sin el criterio 3 el GO del mundo de alza y baja sube a 20%; el 6 no cambia nada; con un solo instrumento el edge moderado pasa 73% pero los mundos sin edge 8% y 19% (`CALIBRACION_ALTERNATIVAS.md`, seccion 2). Los criterios 1 y 3 no tienen numero: cambiarlos seria rediseñar la regla |
| Eje casi inerte desde 90% | **Descartado** | No se activo en ningun camino con la version de toda la grilla; el stop de H2 comparte entre 60% y 85% de los trades con el centro. Solo cuenta el eje exactamente inerte |

**Enmienda v0.6, 2026-10-08** [SANTI]: dos familias nuevas, antes de la primera
corrida con datos reales (seccion 0.1). **H6**, tendencia con dos medias: la
regla que Santi trajo, en 1h, con la grilla del PM y la opcion B (la entrada
pide tambien la EMA). **H7**, cruce de medias en cripto: "que siempre este en
mercado acompañando la tendencia", en 4h. Aprobadas "asi" las dos, sabiendo
que son parientes de H2 y que cada familia suma una chance de falsa alarma que
la calibracion no midio. El PM sugirio que H7 sea la ultima que se suma.

**Consultas de la tanda 2 y el IPC, 2026-10-08** [SANTI]: "todo con lo
recomendado". D1 (a): el runner calcula el retorno real. D2 (a): el reporte
escribe la lista de variantes aprobadas. D3 (a): la vecindad parcial y las
vecinas que cuentan pasan a `plateau.py`. Contratos y pasos en la "Extension
de 2.1 para D1 a D3". IPC: `max_gap_days` de `CPIAUCSL` pasa de 35 a 62 (FRED
no tiene octubre de 2025; ese mes es posterior al corte). D4 (la validacion
cruzada del oro contando velas) queda como esta hasta que el PM se la vuelva a
explicar a Santi, antes del paso 15.

Lo que la calibracion deja dicho para leer el resultado: aun sin el criterio 2,
el GO sintetico con edge moderado es 54%. La vara encuentra un edge moderado
alrededor de una de cada dos veces y uno debil casi nunca; un NO-GO sigue
siendo "este test no lo encontro" (seccion 5).

## 10. Choques, riesgos y pendientes

**Ningun choque con una invariante obliga a frenar.** El corto cuesta mas que
"un paso": dos pasos nuevos (5 y 8), un arreglo en codigo de la Fase 1 que no
estaba previsto (el relleno del funding, paso 2) y mas sello, metricas y runner.
A9 no suma pasos ni toca el loop: duplica corridas. El apalancamiento salio.

| Con que | Que pasa | Que se hace |
|---|---|---|
| Invariante 2 | `float` en el motor, ahora tambien para el funding | No hay dinero ni ledger; se declara en el docstring y en el resultado |
| Invariante 6 y F4.13 | El corto entra al motor semilla | Como catalogo de lados, sin `if` por direccion (M7). `position.py` (2.1) es aritmetica pura que usa el mismo loop, no un segundo motor. Lo revisa el `design-reviewer` |
| Invariante 8 | `tests/fixtures/binance/` tiene recortes de 2024 a 2026 | Declarados en `known_exposure`; el test estatico impide que scripts y motor los lean |
| `ROADMAP.md` | "El oro va en spot, solo largo" y "Profundidad de historia" quedan reabiertos (A1, A3) | Anotarlo en ROADMAP; la primera se decide solo si pasa en el oro la variante "largo y corto" y no la otra |
| La propuesta | Ademas de la seccion 0: stop por ATR no expresable; el 50/50 no existe antes de 2018-09; `trade_start` no esta en su tabla; la salida por señal tambien va a la apertura siguiente; muestras inalcanzables en diario cripto | 1.2, seccion 4, M6, M1 y criterio 4 |
| Codigo de la Fase 1 | `data/funding.py` cambia (relleno hacia atras) | Paso 2, con test y `security-reviewer` |
| Fases 4 y 6 | Sin choque: M1 a M8 son F4.3, F4.7, F4.9, F4.12, F4.13 y el arranque del reloj historico; `research/holdout.py` es la semilla de F6.3 | Los benchmarks y el barrido son scripts que la Fase 6 reescribe |

| Riesgo (se dice; no se reintroduce exigencia) | Por que |
|---|---|
| Dos variantes por familia son dos intentos (A9) | La chance de que una familia sin edge pase por suerte sube: hasta el doble si las variantes fueran independientes, menos porque comparten los largos. No se compensa con umbrales mas duros: los fija el 11c, donde las dos variantes corren juntas y el falso pase se mide con ellas. El N cuenta las dos, el resultado dice cual paso y con que criterio cayo la otra, y la Fase 6 lo hereda |
| La calibracion del 11c es el unico lugar donde se mueven umbrales (A13) | Se hace una vez, antes de cualquier dato real y sobre series que no dicen nada de la real. El riesgo que queda es calibrar para que "algo pase": por eso se reportan los cuatro mundos (los dos sin edge miden el falso pase), el cambio va en un commit propio y lo mira el `strategy-validator` sobre el resultado. La base sintetica es una simplificacion: fija el orden de magnitud, no los porcentajes |
| Aun calibrada, la regla puede decir NO-GO con edge | Dos años de Calmar son ruido, y BTC y ETH son una sola apuesta. Por eso un NO-GO no descarta familias (S4) y el tablero muestra por cuanto fallo cada criterio |
| Paralelo: un contrato mal congelado (A12) | Si un campo del trade o una firma de 2.1 esta mal, hay que rehacer en dos frentes a la vez. Por eso lo que se puede va como codigo (`position.py`, `validate_trade`) y se integra antes de la tanda 1; un cambio de contrato frena a los frentes que lo usan y pasa primero por ahi |
| Paralelo: programar contra lo que todavia no existe | E1 prueba con trades armados a mano, G y H1 contra firmas. Un error de lectura del contrato puede estar en los dos lados y pasar los tests de cada frente: recien lo ve `tests/test_exploratorio_integration.py` (paso 10, tanda 2), que corre el motor real y le pasa su salida a metricas y meseta. Hasta ahi, "verde en cada frente" no es "verde junto" |
| Paralelo: mas consumo y mas verificacion para el PM | Hasta 5 agentes a la vez y unas 16 integraciones, cada una con la suite completa. Los riesgos generales del paralelo, y que hace el PM con ellos, estan en `docs/ORQUESTADOR_FASES.md`, seccion 8 |
| Toda la cripto se prueba en 2020 a 2023 | Con el perpetuo BTC pierde 2018 y 2019. Son dos o tres regimenes, no mas, y el corte 2/3 y 1/3 no los separa como lo haria el walk-forward |
| BTC y ETH no son dos instrumentos | Correlacionan 0,85 o mas. Solo H2 (PAXG) y H1 (validacion cruzada) tienen una segunda evidencia real |
| El corto en cripto | Deriva positiva y subas violentas contra el corto; sin SL en H3 depende de que el MACD salga a tiempo. Por eso se reporta por lado y se cuenta cada liquidacion |
| El corto de oro | Sin funding y no operable antes de 2025-03: mide la regla, no una operacion posible |
| Scripts sin tests | Un error en el runner o el reporte cambia la conclusion sin romper nada. Mitigacion: lo que decide el GO (metricas, centro, 50/50) tiene tests |
| Warmups medidos con parametros canonicos | EMA(200), RSI(7) y MACD (24, 52, 18) usan multiplicadores no medidos para esos periodos (`CLAUDE.md` seccion 5) |
| Muestras chicas | Con 30 a 60 trades los criterios filtran lo obviamente malo, no prueban edge. Eso lo hace la Fase 6 |

| Anotado para la Fase 6 (A10) | Detalle |
|---|---|
| Apalancamiento con stop porcentual a la posicion | A `L` veces, un stop de `s` sobre la posicion es `s / L` en precio. Eso cambia que trades se cortan: se corre con el motor, no se multiplica una corrida a 1x. Va con la regla de distancia a liquidacion de `ROADMAP.md` y con el sizing por riesgo de la Fase 4 |
| Scalping en velas de 5m o 15m | Con velas de 1h no se puede probar. Hoy los warmups de 1m, 5m y 15m se midieron con dos dias de datos (`CLAUDE.md` seccion 5), y `ROADMAP.md` marca el piso de 0,8%: por debajo de ese movimiento hacen falta datos tick a tick |
| Las comisiones escalan igual que la ganancia | Apalancar multiplica por lo mismo la ganancia, la comision y el funding: no mejora la relacion entre el edge y el costo. El insumo que deja el exploratorio es el perfil del trade (duracion y excursiones, seccion 4) |
| Take profit (Santi, 2026-10-07) | En el exploratorio ninguna familia lleva TP, por simplicidad: se sale por señal contraria o por stop. La Fase 6 evalua las mismas familias con y sin TP. El insumo es el mismo perfil del trade: la excursion a favor dice cuanto recorrido se devuelve antes de la salida por señal |

**[VERIFICAR]** (2, 3 y 4 se resuelven en el paso 1c)**:**
(1) que FRED sirve `SP500`, `DTB3` y `CPIAUCSL` y que `SP500`
cubre desde 2020-01; (2) que `stooq:XAUUSD` trae apertura real en los años
viejos y no O=H=L=C: si no, la "apertura siguiente" en el oro es el cierre
siguiente, y se declara; (3) que WTI es la unica serie con precio no positivo
antes del corte; (4) memoria y tiempo de `read_candles` con 1,97 millones de
filas (BTC perp); no se escriben caches a disco; (5) **fechas de listado de
SOLUSDT y XRPUSDT, spot y perpetuo** (de memoria, sin red: XRP spot 2018-05 y
perp 2020-01; SOL spot 2020-08 y perp 2020-09) y que Data Vision publica desde
los `since` de 1.3; (6) que la API de funding devuelve historia de SOL y XRP
desde esas fechas; (7) que lo nuevo de SOL y XRP no trae huecos sin explicar;
(8) la comision cero de BTC spot de 2022-07 a 2023-03; (9) que el perpetuo de
PAXG se lanzo el 2025-03-27 (dato del PM); (10) los trades de 1.4: la primera
tanda los reemplaza por conteos.

**Resultado del paso 1c** (PM, 2026-10-07, en la PC, por los cargadores
sellados, hasta el corte y solo con conteos):

- **(2) `stooq:XAUUSD`: apertura real desde 1975.** De 13.852 filas, 326 son
  planas (O=H=L=C): 321 entre 1969 y 1974 (41, 134, 75, 42, 21 y 8 por año,
  hasta el 53% de 1970) y 5 sueltas entre 1995 y 2002. Ninguna fila sin
  apertura. Se declara: hasta 1974 inclusive, en los dias planos la "apertura
  siguiente" en el oro es el cierre siguiente.
- **(3) WTI es la unica serie con precio no positivo** antes del corte
  (`fred:DCOILWTICO`, 1 fila). Las otras 12 de validacion cruzada y XAUUSD dan
  cero: la lista de 1.5 no cambia. `SP500`, `DTB3` y `CPIAUCSL` todavia no
  estan en `external.db` (se bajan en el paso 3) y no se pudieron contar.
- **(4) Carga de BTC perp** (`load_frames_sealed`, 1h, 4h y 1d, 2019-09-08 al
  corte, `on_gap="allow"`): 1.971.360 filas de 1m, 22 s y un pico de 1,7 GB de
  memoria (178 MB una vez cargado). El tiempo se midio con otros procesos
  corriendo. El pico importa si el runner carga varios instrumentos a la vez:
  de a uno, entra.
