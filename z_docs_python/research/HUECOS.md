# Huecos de las velas 1m en la corrida real (Fase 1, paso 17)

Fuente: `market.db` de la corrida real (sync hasta 2026-10-02, exclusivo), leida
en solo lectura, y el reporte de `python -m sr_aurum.data gaps` sobre ella. Las
explicaciones viven en `config/data/known_gaps.yaml`; este documento es la
evidencia. Todo sale de los propios datos: no se consulto la red ni anuncios de
Binance. Donde una fecha coincide con un incidente conocido se dice
"coincide con", y no esta verificado contra un anuncio.

Resultado: **51 huecos, 0 sin explicar.** 47 se explican con
`known_gaps.yaml` (25 entradas) y 4 con la cuarentena sola (un minuto cada uno,
sin YAML).

## Resumen por serie

Rango revisado: desde la primera vela almacenada hasta 2026-10-02 00:00 UTC
(exclusivo).

| venue | symbol | primera vela | minutos revisados | huecos | velas faltantes | % faltante |
|---|---|---|---|---|---|---|
| spot | BTCUSDT | 2018-09-01 00:00 | 4.252.320 | 25 | 4.728 | 0,111% |
| usdm_perp | BTCUSDT | 2020-01-01 00:00 | 3.551.040 | 0 | 0 | 0 |
| spot | ETHUSDT | 2020-09-01 00:00 | 3.199.680 | 11 | 1.430 | 0,045% |
| usdm_perp | ETHUSDT | 2020-09-01 00:00 | 3.199.680 | 0 | 0 | 0 |
| spot | SOLUSDT | 2022-09-01 00:00 | 2.148.480 | 2 | 82 | 0,0038% |
| usdm_perp | SOLUSDT | 2022-09-01 00:00 | 2.148.480 | 0 | 0 | 0 |
| spot | XRPUSDT | 2022-09-01 00:00 | 2.148.480 | 1 | 81 | 0,0038% |
| usdm_perp | XRPUSDT | 2022-09-01 00:00 | 2.148.480 | 1 | 1 | 0,00005% |
| usdm_perp | DOGEUSDT | 2023-09-01 00:00 | 1.622.880 | 0 | 0 | 0 |
| spot | PAXGUSDT | 2020-08-28 12:00 | 3.204.720 | 11 | 1.430 | 0,045% |
| spot | PAXGUSDC | 2025-04-15 08:00 | 769.920 | 0 | 0 | 0 |

`usdm_perp BTCUSDT` declara `since` 2019-09-08 y su primera vela es 2020-01-01:
esa diferencia no es hueco (el reporte la muestra aparte). Lo mismo PAXGUSDT
(listado 2020-08-28) y PAXGUSDC (2025-04-15).

## Como se clasifico

Para cada hueco sin explicar se miro, en la base:

1. **Simultaneidad:** cuantas velas tienen en el mismo tramo los demas pares
   spot del universo que ya existian en esa fecha.
2. **Perpetuo:** si `usdm_perp` del mismo simbolo (y de los otros) tiene todas
   sus velas en el tramo.
3. **Cuarentena:** si la primera vela del hueco esta en `candle_quarantine`.
4. **Bordes:** cuantas velas seguidas con 0 trades hay inmediatamente antes y
   despues, y cuanto se mueve el precio entre el cierre de la vela anterior y
   la apertura de la siguiente, contra lo que se mueve el perp en el mismo
   tramo.

El punto 4 es el que distingue "el spot estuvo detenido" de "el dump perdio
velas con mercado abierto": en todos los tramos spot el precio sale del hueco
practicamente donde entro (|delta| de 0,00% a 0,28%), mientras el perp, que
opero sin interrupcion, se mueve hasta 1,9% en el mismo tramo. Con el mercado
abierto y el dump incompleto, el spot habria seguido al perp.

## Huecos por tramo

Delta spot: cierre de la vela anterior al hueco contra apertura de la
siguiente. Delta perp: lo mismo en `usdm_perp` del mismo simbolo en el mismo
tramo. "0 trades antes": velas seguidas con 0 trades justo antes del hueco.

### A. Binance spot sin datos en todos los pares; usdm_perp completo (10 tramos, entrada con `symbol: null`)

En cada tramo, **todos** los pares spot del universo que existian tienen el
mismo hueco (0 velas en el tramo) y **todos** los perpetuos que existian tienen
todas sus velas, con volumen normal.

| tramo (UTC, fin excl.) | velas | pares spot sin datos | perps completos | delta spot | delta perp | 0 trades antes | 1a vela en cuarentena |
|---|---|---|---|---|---|---|---|
| 2020-11-30 06:00 a 07:00 | 60 | BTC, ETH, PAXG | BTC, ETH | BTC -0,00%, ETH +0,01%, PAXG 0,00% | BTC +0,01%, ETH +0,12% | 0 | no |
| 2020-12-21 14:08 a 18:00 | 232 (BTC 231) | BTC, ETH, PAXG | BTC, ETH | BTC +0,21%, ETH +0,25%, PAXG -0,12% | BTC +0,40%, ETH -0,70% | 48 (BTC 49) | si, los tres |
| 2020-12-25 02:00 a 03:00 | 60 | BTC, ETH, PAXG | BTC, ETH | BTC -0,00%, ETH -0,03%, PAXG -0,11% | BTC -0,49%, ETH -0,43% | 0 (PAXG 6) | no |
| 2021-02-11 03:40 a 05:00 | 80 | BTC, ETH, PAXG | BTC, ETH | BTC +0,00%, ETH -0,01%, PAXG -0,00% | BTC -0,21%, ETH -0,79% | 80, los tres | si, los tres |
| 2021-03-06 02:00 a 03:30 | 90 | BTC, ETH, PAXG | BTC, ETH | BTC -0,00%, ETH -0,01%, PAXG 0,00% | BTC +0,05%, ETH -0,07% | 0 (PAXG 1) | no |
| 2021-04-20 02:00 a 04:30 | 150 | BTC, ETH, PAXG | BTC, ETH | BTC +0,00%, ETH +0,04%, PAXG -0,10% | BTC -0,21%, ETH +0,42% | 0 | no |
| 2021-04-25 04:00 a 08:45 | 285 | BTC, ETH, PAXG | BTC, ETH | BTC +0,14%, ETH +0,28%, PAXG +0,15% | BTC +0,19%, ETH +0,98% | 0 | si, los tres |
| 2021-08-13 01:59 a 06:30 | 271 | BTC, ETH, PAXG | BTC, ETH | BTC +0,07%, ETH +0,02%, PAXG +0,03% | BTC +1,55%, ETH +1,92% | 0 (PAXG 1) | si, los tres |
| 2021-09-29 07:00 a 09:00 | 120 | BTC, ETH, PAXG | BTC, ETH | BTC -0,02%, ETH -0,04%, PAXG -0,06% | BTC -0,17%, ETH -0,35% | 0 | no |
| 2023-03-24 12:39 a 14:00 | 81 | BTC, ETH, SOL, XRP, PAXG | BTC, ETH, SOL, XRP | BTC -0,00%, ETH -0,00%, SOL 0,00%, XRP -0,02%, PAXG 0,00% | BTC -0,10%, ETH -0,40%, SOL -0,17%, XRP -0,47% | 71, los cinco | si, los cinco |

Clasificacion: **mantenimiento o incidente de Binance spot**, no verificado
contra un anuncio. El de 2023-03-24 coincide con la caida de Binance spot de
ese dia (no verificado contra un anuncio; el propio diseño, D5 punto 6, ya lo
llamaba asi).

Detalles:

- **2020-12-21:** BTC empieza un minuto despues que ETH y PAXG porque su vela
  de 14:08 si esta, con 0 trades; la de 14:09 es la que quedo en cuarentena.
  La entrada del YAML cubre 14:08 a 18:00 y contiene los tres huecos.
- **Cuatro tramos (2019-06-07, 2020-12-21, 2021-02-11, 2023-03-24)** vienen
  precedidos por 48 a 80 velas planas con 0 trades en todos los pares spot,
  mientras el perp BTC opera en esos mismos minutos (0 velas sin trades en los
  tres tramos de 2020-2023). Es decir: el spot dejo de operar primero (Binance
  siguio emitiendo velas planas) y despues dejo de emitir velas.
- **Los tramos que empiezan a las 02:00 en punto** (2020-12-25, 2021-03-06,
  2021-04-20) terminan en hora o media hora redonda, sin velas planas antes ni
  cuarentena: forma de mantenimiento programado.

### B. Binance spot BTCUSDT sin datos; usdm_perp BTCUSDT completo (5 tramos, entrada por simbolo)

BTCUSDT era el unico par spot del universo en esa fecha: no se puede ver si
afecto a otros pares, por eso la entrada es por simbolo y no comodin.

| tramo (UTC, fin excl.) | velas | perp BTC en el tramo | delta spot | delta perp | 0 trades antes | 1a vela en cuarentena |
|---|---|---|---|---|---|---|
| 2020-02-09 02:00 a 03:00 | 60 | 60/60 | -0,00% | +0,20% | 0 | no |
| 2020-02-19 11:35 a 17:30 | 355 | 355/355 | -0,00% | +1,07% | 0 | si |
| 2020-03-04 09:21 a 11:30 | 129 | 129/129 | -0,12% | -0,86% | 0 | si |
| 2020-04-25 02:00 a 04:30 | 150 | 150/150 | -0,00% | +0,33% | 0 | no |
| 2020-06-28 02:00 a 05:30 | 210 | 210/210 | +0,00% | -0,02% | 0 | no |

Clasificacion: **mantenimiento o incidente de Binance spot**, no verificado
contra un anuncio. El 2020-06-28 el perp tampoco se movio (-0,02%): en ese
tramo el delta no discrimina, y la clasificacion se apoya en que el perp tiene
todas sus velas y en la forma (02:00 a 05:30).

### C. Binance spot BTCUSDT sin datos, sin serie para comparar (9 tramos, entrada por simbolo)

Antes de 2020-01 el universo no tiene otra serie: el perp BTC arranca en
2020-01-01 y los demas spot en 2020-08 o despues. La unica evidencia es la de
la propia serie.

| tramo (UTC, fin excl.) | velas | delta spot | 0 trades antes | 1a vela en cuarentena |
|---|---|---|---|---|
| 2018-10-19 06:00 a 09:30 | 210 | -0,00% | 0 | no |
| 2018-11-14 02:00 a 09:00 | 420 | -0,05% | 0 | no |
| 2019-03-12 02:00 a 08:00 | 360 | +0,00% | 0 | no |
| 2019-05-15 03:00 a 13:00 | 600 | +0,00% | 0 | no |
| 2019-06-07 21:13 a 22:15 | 62 | +0,00% | 72 | si |
| 2019-08-15 02:00 a 10:00 | 480 | -0,09% | 0 | no |
| 2019-11-13 02:00 a 04:20 | 140 | +0,00% | 0 | no |
| 2019-11-13 05:30 a 05:33 | 3 | +0,00% | 0 | no |
| 2019-11-25 02:00 a 04:00 | 120 | +0,06% | 0 | no |

Clasificacion: **spot detenido (mantenimiento o incidente)**, no verificado
contra un anuncio. Mas debil que A y B: se sostiene en que el precio no se
mueve a traves de huecos de hasta 10 horas (en 2018-2019 BTC se movia bastante
mas que eso en 10 horas), en la forma (inicio en hora redonda, casi siempre
02:00) y en que es la misma firma que los tramos de A, que si se verificaron
en todos los pares. Si en el futuro el universo suma una serie con historia
en esas fechas, conviene reverificar.

### D. Hueco solo en un par (1 tramo, entrada por simbolo)

| serie | tramo (UTC, fin excl.) | velas | evidencia |
|---|---|---|---|
| spot SOLUSDT | 2023-02-14 16:39 a 16:40 | 1 | El minuto no esta en `SOLUSDT-1m-2023-02.zip` (checksum verificado; la fila 19719 es 16:38 y la 19720 es 16:40). Todos los demas pares spot y todos los perps, incluido SOLUSDT perp, tienen vela con trades en ese minuto. La vela anterior cierra en 21,74 y la siguiente abre en 21,74. |

Clasificacion: **hueco solo en este par, causa no determinada con los datos.**
Se explica en el YAML porque el origen esta probado (Binance no publico ese
minuto); el por que no.

### E. Explicados por la cuarentena sola (sin YAML)

| serie | minuto | evidencia |
|---|---|---|
| spot BTCUSDT, ETHUSDT, PAXGUSDT | 2021-12-24 04:59 | Un minuto, los tres pares a la vez; la vela de cada uno esta en cuarentena (fila 33420 del mensual de 2021-12). |
| usdm_perp XRPUSDT | 2023-11-30 12:35 | Un minuto; la vela esta en cuarentena con `taker_buy_volume > volume`. Es el unico minuto faltante de todos los perpetuos. |

## Velas en cuarentena (24), por fecha

Ninguna entro a `candles` ni se corrigio (D5 punto 6). Todas menos una son del
mismo tipo: `close_time - open_time` distinto de 59.999 ms. Diez de los once
minutos son la primera vela de un hueco de los tramos A, B o C, o el minuto
unico de E: la vela del minuto en que el spot se detuvo, con un `close_time`
dentro del minuto (o antes del `open_time`). Es consistente con una vela
cerrada en el momento de la detencion; los datos no permiten afirmar mas.

| minuto (UTC) | series | motivo | cierre declarado | volumen de la fila | hueco que abre |
|---|---|---|---|---|---|
| 2019-06-07 21:13 | spot BTC | close_time | +13,5 s | 0 | C, 62 velas |
| 2020-02-19 11:35 | spot BTC | close_time | +32,3 s | 2,7 BTC, 65 trades | B, 355 velas |
| 2020-03-04 09:21 | spot BTC | close_time | +46,7 s | 0,8 BTC, 32 trades | B, 129 velas |
| 2020-12-21 14:08 | spot ETH, PAXG | close_time | 13:47:20, **anterior** al open_time | 0 | A, 232 velas |
| 2020-12-21 14:09 | spot BTC | close_time | 13:47:20, **anterior** al open_time | 0 | A, 231 velas |
| 2021-02-11 03:40 | spot BTC, ETH, PAXG | close_time | +54,8 a +57,4 s | 0 | A, 80 velas |
| 2021-04-25 04:00 | spot BTC, ETH, PAXG | close_time | +58,1 a +60,9 s | con trades (PAXG 2) | A, 285 velas |
| 2021-08-13 01:59 | spot BTC, ETH, PAXG | close_time | +59,000 s exacto | con trades (PAXG 0) | A, 271 velas |
| 2021-12-24 04:59 | spot BTC, ETH, PAXG | close_time | +54,4 a +59,1 s | con trades | E, 1 vela |
| 2023-03-24 12:39 | spot BTC, ETH, SOL, XRP, PAXG | close_time | +41,6 a +48,3 s | 0 | A, 81 velas |
| 2023-11-30 12:35 | usdm_perp XRP | taker_buy_volume 132.462,5 > volume 91.695,7 | normal | - | E, 1 vela |

Total: 1 + 1 + 1 + 2 + 1 + 3 + 3 + 3 + 3 + 5 + 1 = 24 filas, en 11 minutos.

## Hallazgo lateral: minutos sin trades

Binance **emite** velas de volumen cero en los minutos sin trades; no las
omite (era un hecho a verificar, seccion 11 del diseño). PAXGUSDT tiene
650.543 velas con 0 trades de 3.203.290 (20%) y PAXGUSDC 345.964 de 769.920
(45%), y ninguno de los dos tiene huecos por iliquidez: todos los huecos de
PAXGUSDT son los tramos A de todo spot. El riesgo "cientos de huecos de un
minuto en PAXG" de la seccion 8 no se materializo.

## Conclusiones para el research

- **Los perpetuos estan completos.** BTC, ETH, SOL, XRP y DOGE `usdm_perp`: 0
  minutos faltantes, salvo XRPUSDT 2023-11-30 12:35 (un minuto en
  cuarentena). Durante todos los tramos A y B el perp opero normal.
- **El spot tiene huecos y son el mercado, no el store.** BTCUSDT spot: 0,111%
  faltante (4.728 minutos, 25 huecos, el mas largo de 600 minutos, 2019-05-15).
  ETH y PAXG: 0,045% (1.430 minutos, 11 huecos cada uno, el mas largo de 285).
  SOL y XRP spot: 0,004%. En todos los casos el spot estaba detenido: no hubo
  precio que perderse, y rellenar con el ultimo cierre seria inventar velas
  (D5: no se rellena en el store).
- **`load_frames(on_gap="raise")` va a cortar** cualquier rango spot que toque
  uno de estos tramos: con BTCUSDT spot, todo rango que incluya 2018-10 a
  2021-09 o 2023-03-24; con ETH y PAXG, todo rango que cruce 2020-11 a 2021-09
  o 2023-03-24; con SOL y XRP, 2023-02-14 (SOL) y 2023-03-24. El research tiene
  que decidir, por estrategia y antes de mirar resultados:
  - `on_gap="allow"`: frames con las filas ausentes y `n_base` en los buckets
    superiores. Un bucket de 1h o 4h que cruza un tramo queda incompleto y se
    ve; los indicadores sobre el timeframe superior lo atraviesan. Hay que
    decidir que hace la regla con un bucket incompleto (no operar, o tratarlo
    como normal).
  - **Acortar** el rango para que empiece despues del ultimo tramo: para ETH y
    PAXG spot eso es despues de 2023-03-24 14:00; para BTC spot tambien. Es
    perder la mitad de la historia spot por 0,1% de minutos.
  - **Usar el perpetuo** como serie de decision donde exista (desde 2020-01
    en BTC, 2020-09 en ETH): no tiene huecos. No es el mismo instrumento
    (funding, basis), y la eleccion tiene que salir del diseño del sleeve, no
    de la comodidad.
- **Los tramos son simultaneos en todo spot.** Una estrategia multi-par sobre
  spot pierde todos los pares a la vez; no hay un par de reemplazo dentro de
  spot durante el tramo. En vivo, eso es lo que pasa en un mantenimiento: el
  `TradingLoop` de la Fase 4 tiene que tratar "sin vela" como estado, no como
  error, y el backtest con `allow` lo reproduce.
- **Los tramos C (2018-2019) estan explicados con la evidencia mas debil.**
  Si un resultado de research depende de ese periodo en BTC spot, conviene
  confirmarlos contra los anuncios de mantenimiento de Binance antes de
  aceptarlo.
