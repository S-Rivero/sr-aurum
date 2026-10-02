# PAXG: premio, spread, USDT contra USDC y fin de semana (F1.11, F1.12)

Generado por `python -m sr_aurum.data paxg-report`. Es medicion, no research: ningun numero de aca elige parametros.

## Fuentes

- PAXGUSDT 1m: 3203290 velas, 2020-08-28 12:00 a 2026-10-01 23:59 (UTC).
- PAXGUSDC 1m: 769920 velas, 2025-04-15 08:00 a 2026-10-01 23:59 (UTC).
- Oro: `stooq:XAUUSD`, 1578 dias en el rango, lag de publicacion 1.

## Premio contra el oro spot

PAXG: cierre de la vela diaria (24:00 UTC). Oro: cierre diario de `stooq:XAUUSD` (20:00 a 22:00 UTC), lag de publicacion 1 dia(s). Los dos cierres no son simultaneos: hay 2 a 4 horas entre uno y otro.

Solo dias con los dos precios. PAXG cotiza 24/7 y el oro 24/5: los fines de semana y feriados del oro no entran (no se arrastra el oro del viernes).

1572 dias comunes, 2020-08-31 a 2026-09-30.

| Medida | n | media | mediana | p5 | p95 | min | max |
|---|---|---|---|---|---|---|---|
| premio, % | 1572 | 0.036 | 0.114 | -1.089 | 0.924 | -3.100 | 3.971 |
| premio absoluto, % | 1572 | 0.499 | 0.390 | 0.036 | 1.283 | 0.000 | 3.971 |

## Spread de PAXGUSDT

Metodo: efectivo, desde aggTrades: alternancia comprador/vendedor (isBuyerMaker), ventanas de 1 h UTC.

No es el spread cotizado: los klines no lo traen y Data Vision no publica `bookTicker` de spot. El muestreo en vivo de `bookTicker` queda fuera de este informe; si se hace, se reporta aparte declarando su metodo.

Fuente: 73 archivos (`PAXGUSDT-aggTrades-2020-08.zip` a `PAXGUSDT-aggTrades-2026-08.zip`); 52642 horas con trades entre 2020-08-28 12:00 y 2026-08-31 23:00 UTC, 52506 con al menos una alternancia.

Verificacion: 73 de 73 con `.CHECKSUM` que coincide.

| Medida | n | media | mediana | p5 | p95 | min | max |
|---|---|---|---|---|---|---|---|
| spread por hora, bps (todas) | 52506 | 4.276 | 4.562 | -0.084 | 7.907 | -15.391 | 59.146 |
| spread por hora, bps (lun-vie UTC) | 37514 | 4.228 | 4.515 | -0.114 | 7.739 | -7.235 | 56.378 |
| spread por hora, bps (sab-dom UTC) | 14992 | 4.396 | 4.700 | -0.011 | 8.284 | -15.391 | 59.146 |
| trades por hora | 52642 | 696 | 262 | 40 | 2499 | 1 | 115184 |

## PAXGUSDT contra PAXGUSDC

535 dias con velas de los dos pares. `missing_min`: minutos del dia sin vela (Binance puede omitir los minutos sin trades); `zero_volume_min`: velas con volumen 0.

| Medida | n | media | mediana | p5 | p95 | min | max |
|---|---|---|---|---|---|---|---|
| usdt quote_volume por dia | 535 | 33831749 | 18293517 | 3845428 | 103876526 | 1057653 | 562389637 |
| usdc quote_volume por dia | 535 | 1691433 | 869505 | 112532 | 5906324 | 5411 | 38687034 |
| usdt trades por dia | 535 | 63513 | 38846 | 11644 | 182391 | 5401 | 773099 |
| usdc trades por dia | 535 | 5519 | 3442 | 545 | 16804 | 47 | 51346 |
| usdt zero_volume_min por dia | 535 | 38 | 16 | 0 | 173 | 0 | 312 |
| usdc zero_volume_min por dia | 535 | 647 | 620 | 138 | 1252 | 12 | 1415 |
| usdt missing_min por dia | 535 | 0 | 0 | 0 | 0 | 0 | 0 |
| usdc missing_min por dia | 535 | 1 | 0 | 0 | 0 | 0 | 480 |

## Fin de semana

Ventana fija en UTC: viernes 21:00 a domingo 22:00, sin DST. El oro se compara del cierre del viernes a la apertura del lunes (ventanas, no puntos: el oro no cotiza en el medio). La semana de comparacion va del domingo anterior 22:00 al viernes 21:00 UTC.

318 fines de semana, 306 con oro del viernes y del lunes.

| Medida | n | media | mediana | p5 | p95 | min | max |
|---|---|---|---|---|---|---|---|
| retorno PAXG, % | 318 | 0.146 | 0.056 | -0.561 | 1.055 | -1.567 | 4.773 |
| retorno oro, % | 306 | 0.032 | 0.031 | -0.458 | 0.567 | -1.881 | 1.393 |
| PAXG - oro, % | 306 | 0.111 | 0.062 | -0.655 | 0.828 | -1.389 | 4.791 |
| |PAXG - oro|, % | 306 | 0.389 | 0.257 | 0.026 | 0.943 | 0.000 | 4.791 |
| vol. realizada por hora, finde / semana | 317 | 0.782 | 0.780 | 0.201 | 1.318 | 0.103 | 6.857 |
| volumen quote por hora, finde / semana | 317 | 0.550 | 0.424 | 0.169 | 1.210 | 0.091 | 8.558 |
