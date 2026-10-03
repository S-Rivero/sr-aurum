# Referencia de indicadores

Evidencia de F1.10. El paso 17 completa este documento (seccion PSAR, cierre);
esta primera version registra el control manual contra TradingView que el
diseño exige antes de sacar el primer `xfail` (FASE_1_DISENO.md, seccion 8).

## Spot-checks manuales contra TradingView

**Que controla:** que `tests/fixtures/reference/generate.py` llama a TA-Lib
con los parametros que corresponden a cada spec (camino de error de la
seccion 5.4). No controla nuestros `_calc_*`: eso lo hacen los tests contra
la referencia.

**Desviacion respecto del diseño.** El diseño pedia tres velas del tramo real
de BTCUSDT 1h (2024-01-01 a 2024-03-24). El plan gratuito de TradingView no
deja ir antes del 2026-01-01 en 1h, asi que el control se hizo con **BNBUSDT
spot 1h** (fuera del universo) sobre velas recientes. Lo que se verifica es la
llamada a TA-Lib, que no depende del simbolo ni de la fecha.

- **Datos:** 1.000 velas cerradas de 1h de BNBUSDT spot, API publica de
  Binance (`/api/v3/klines`), 2026-08-19 08:00 a 2026-09-29 23:00 UTC.
- **Calculo:** las funciones de `CALLS` de `generate.py`, con los specs de
  `meta.json` (commit `cd518a8`).
- **TradingView:** `BINANCE:BNBUSDT`, 1h, UTC, indicadores oficiales con su
  configuracion por defecto salvo EMA (length 21). Leido a mano por Santi el
  2026-09-30.
- **Resultado:** los 8 indicadores coinciden con TradingView en las tres
  velas, a la precision que muestra TradingView (2 decimales).

Valores de TA-Lib (velas del 2026-09-29, UTC, etiquetadas por apertura):

| | 08:00 | 15:00 | 22:00 |
|---|---|---|---|
| Cierre | 763.90 | 753.59 | 758.92 |
| EMA(21) | 763.35 | 763.12 | 759.74 |
| RSI(14) | 49.61 | 35.85 | 47.20 |
| MACD(12,26,9) linea / señal / hist | -1.59 / -2.36 / 0.77 | -1.16 / -1.07 / -0.09 | -2.16 / -2.09 / -0.07 |
| DMI(14,14) ADX / +DI / -DI | 16.63 / 23.48 / 19.43 | 14.90 / 17.43 / 28.60 | 15.93 / 19.52 / 21.80 |
| BB(20,2) sup / base / inf | 770.76 / 762.86 / 754.95 | 769.61 / 762.16 / 754.72 | 769.91 / 760.29 / 750.67 |
| ATR(14) | 5.30 | 5.05 | 4.51 |
| Williams %R(14) | -39.44 | -96.39 | -51.24 |
| Stoch RSI(3,3,14,14) K / D | 90.20 / 73.20 | 50.00 / 73.19 | 59.18 / 50.31 |

TradingView coincide en todas las celdas. En particular, confirma dos
decisiones de `generate.py`: Stoch RSI como `talib.STOCH` sobre el RSI (no
`talib.STOCHRSI`) y MACD con EMA separadas (no `talib.MACD`).

PSAR y el VWAP rolling no estan en la lista del diseño: el PSAR se verifica
contra `talib.SAR`/`SAREXT` y el VWAP contra un loop naive, sin TradingView.

## PSAR (paso 15)

### Regla de TA-Lib adoptada

Verificada en scratch contra `talib.SAREXT` (y `talib.SAR`, identicos con
`af_start == af_step`), TA-Lib 0.8.1, sobre el tramo real, el sintetico y tres
series de precios enteros de 3.000 velas (donde los empates son frecuentes):

- **SAR acotado en la vela del flip.** El SAR nuevo es el `ep` de la racha que
  termina, acotado con los extremos de la vela del flip y la anterior: al pasar
  a corto `max(ep, high[i-1], high[i])`, al pasar a largo
  `min(ep, low[i-1], low[i])`. Sin esto `_calc_psar` difiere en 5 velas del
  tramo real (i = 213, 708, 950, 1409, 1526).
- **Flip al tocar.** TA-Lib da vuelta cuando el precio toca el SAR
  (`low <= sar` / `high >= sar`), no solo cuando lo cruza. En los dos datasets
  de referencia no hay ningun toque exacto; en las series enteras, con `<`
  estricto difieren cientos de velas, con `<=` cero. En datos reales pasa:
  el SAR acotado vale exactamente un minimo/maximo previo y la vela siguiente
  puede repetirlo (tick de 0,01). Guard: `test_psar_flips_on_touch`.
- **Inicializacion:** no se alineo (opcional en D1). Con las dos reglas de
  arriba, sr-aurum coincide exacto desde el primer flip comun (vela 3 en el
  tramo real, 7 en el sintetico).

El fixture de paridad `psar.csv` no cambio (max abs diff 0): el sintetico no
tiene ni flips acotados ni toques.

### Medicion del warmup

**Datos:** solo lo que hay en el repo, sin red. `BTCUSDT-1h-reference.csv`
(2.000 velas 1h, 2024-01-01 a 2024-03-24) y su resampleo a 4h y 1d con
`sr_aurum.data.resample.resample` (descarta el bucket de cola: 499 velas 4h,
83 velas 1d). Ademas `BTCUSDT-1m-slice.csv` (2.880 velas 1m, dos dias) y su
resampleo a 5m y 15m. Parametros canonicos (0.02, 0.02, 0.2) y el
`_calc_psar` de este paso.

**Rachas entre flips consecutivos** (velas del timeframe):

| Timeframe | Velas | Flips | Rachas | Mediana | p95 | Maximo |
|---|---|---|---|---|---|---|
| 1m (2 dias) | 2.880 | 233 | 232 | 11 | 25 | 45 |
| 5m (2 dias) | 576 | 47 | 46 | 11 | 27 | 35 |
| 15m (2 dias) | 192 | 18 | 17 | 11 | 18 | 22 |
| **1h** | 2.000 | 153 | 152 | 12 | 26 | **50** |
| 4h | 499 | 39 | 38 | 10,5 | 29 | 34 |
| 1d | 83 | 7 | 6 | 11 | 22 | 23 |

**Una racha no es el criterio.** El diseño suponia que despues de un flip
dentro de la ventana la inicializacion deja de importar. No alcanza: en el
flip el SAR nuevo es el extremo de la racha que termina; si esa racha empezo
antes del inicio de la carga, el extremo visto puede ser otro, el SAR queda
distinto, y el flip siguiente puede caer en otra vela. Las dos series se
reenganchan recien cuando coinciden un flip y su extremo. Por eso se midio lo
que exige `test_warmup_is_sufficient`: para **cada** inicio `s`, cuantas velas
tarda `calc(data[s:])` en coincidir **exactamente** (psar y trend) con
`calc(data)` de ahi en adelante. Con `rtol=1e-4` los maximos dan igual.

**Velas hasta reengancharse, sobre todos los inicios `s`:**

| Timeframe | Inicios medidos | Mediana | p95 | p99 | Maximo (en `s`) | Flips cruzados (max) |
|---|---|---|---|---|---|---|
| 1m (2 dias) | 2.863 | 21 | 65 | 92 | 132 (1717) | 10 |
| 5m (2 dias) | 550 | 26 | 91 | 121 | 126 (186) | 8 |
| 15m (2 dias) | 155 | 29 | 61 | 68 | 70 (102) | 5 |
| **1h** | 1.974 | 25 | 85 | 125 | **153 (861)** | 11 |
| 4h | 466 | 25 | 91 | 128 | 135 (57) | 11 |
| 1d | 64 | 17 | 41 | 43 | 44 (12) | 2 |

"Inicios medidos" excluye los inicios del final de la serie que no llegan a
reengancharse antes de que se acaben los datos (censurados). Todos estan a
menos de 54 velas del final, asi que no esconden una convergencia mas larga
que el maximo de la tabla.

**Sensibilidad a `af`** (1h): con 0.01/0.01/0.1 la racha maxima es 118 y la
convergencia maxima 204 (s=1336); con 0.01/0.02/0.2, 117 y 170. El warmup no
escala con `af`: un juego de aceleraciones mas lento que estos no esta medido.

### Numero elegido

**Vigente: `_warmup_psar = ceil(1,5 x 275) = 413` velas (margen 1,5x, Santi,
2026-10-02; era `ceil(1,2 x 275) = 330` en el paso 17).** La
medicion de arriba, sobre 2.000 velas de un solo regimen, daba 153 y el paso 15
eligio `2 x 153 = 306`. Re-medido con el store real (seccion "Warmup medido con
el store real (paso 17)"), el peor caso es 275 velas (ETHUSDT perp 1h, inicio
2022-06-14 01:00): 306 alcanzaba con solo 1,11x. Se aplico el margen minimo de
los demas kinds, 1,2x en el paso 17 y 1,5x desde el 2026-10-02.
`test_psar_warmup_is_measured` verifica, sobre el recorte
`warmup-usdm_perp-ETHUSDT-1h-2022-06-14.csv`, que desde ese inicio hacen falta
exactamente 275 velas (274 fallan), que un warmup basado en rachas (2 x 46, la
racha maxima del recorte) falla, y que el warmup deja 1,5x.

Historia del numero: 300 en Aurum (sin medicion), 306 en el paso 15 (2 x 153,
tramo de referencia), 330 en el paso 17 (1,2 x 275, store real), 413 con el
margen 1,5x (2026-10-02). Respecto del 330 la historia extra sube 83 velas del
timeframe (83 h en 1h, ~14 dias en 4h, 83 dias en 1d).

### Advertencias de muestra

- **Resueltas en el paso 17.** La medicion del paso 15 era de 83 dias de un
  solo regimen y en 1d tenia 6 rachas. El store real cubre 10 series y hasta 8
  años: en 1d el peor caso es 157 velas (ETHUSDT perp, 2023-07-07), y 413
  alcanza con 2,6x (330 alcanzaba con 2,1x). La advertencia de que el numero
  no estaba medido en 1d queda cerrada.
- **Aceleraciones lentas: limitacion abierta.** Con (0.01, 0.01, 0.1) la
  convergencia llega a 605 velas en 1h (SOLUSDT spot, 2022-11-16), 419 en 4h y
  348 en 1d: 413 no alcanza en 1h ni en 4h (330 no alcanzaba en ninguno).
  `_warmup_psar` no depende de `af`: una regla con un PSAR mas lento que el
  canonico puede cargar menos historia de la que necesita, y ningun test lo
  detecta.
- **1m, 5m, 15m** siguen medidos solo sobre dos dias de datos (tabla de
  arriba). El paso 17 re-midio solo 1h, 4h y 1d.

## Warmup medido con el store real (paso 17)

Re-medicion de los warmups de los kinds recursivos (ema, macd, rsi, atr, srsi,
adx, psar) con el store de velas, para reemplazar la medicion del paso 11/15
sobre las 2.000 velas de `BTCUSDT-1h-reference.csv`.

### Como se midio

- **Series:** spot BTC, ETH, PAXG, SOL, XRP; perp USD-M BTC, ETH, SOL, XRP,
  DOGE. Toda la historia del store hasta 2026-10-01 (BTC spot desde
  2018-09-01; BTC perp desde 2020-01-01; ETH y PAXG desde 2020-08/09; SOL y XRP
  desde 2022-09-01; DOGE desde 2023-09-01).
- **Timeframes:** 1h, 4h y 1d, resampleados desde 1m con
  `load_frames(..., on_gap="allow")`: los huecos del store quedan como
  buckets incompletos (`n_base` menor al esperado; hasta 37 velas 4h en BTC
  spot) y se miden igual, como los veria el research.
- **Inicios:** todos los `s` desde 1 hasta `len - 600` (454.292 inicios en 1h,
  109.092 en 4h, 13.183 en 1d por kind), parametros canonicos de
  `INDICATOR_SPECS`.
- **Criterio:** el de `tests/test_warmup_sufficiency.py`. `need(s)` es el
  minimo `w` tal que `calc(data[s:])[w:]` coincide con `calc(data)[s + w:]`
  (`rtol=1e-4`; `atol = RTOL x mediana(|rol|)` de la serie completa en los
  roles del MACD, y desde este paso en los del SRSI). Los peores casos se
  re-verificaron con `calc(data[s:])` hasta el final de la serie: con `need`
  alcanza y con `need - 1` falla.

### Resultado y warmup elegido

Decision del usuario en el paso 17: margen minimo 1,2x sobre el peor caso
real, redondeando el multiplicador de `n` para arriba. EMA paso de 5n a 6n y
MACD de 6x(slow + signal) a 7x; PSAR de 306 a 330. RSI, ATR, ADX y SRSI no
cambiaron.

**Vigente: margen minimo 1,5x (decision de Santi, 2026-10-02)**, misma
medicion, mismo redondeo: EMA **8n** (1,5 x 100/21 = 7,14), MACD
**9x**(slow + signal) (1,5 x 195/35 = 8,36), RSI **19n** (1,5 x 171/14 =
18,3), ATR **18n** (1,5 x 165/14 = 17,7), ADX **23n** (1,5 x 210/14 = 22,5),
PSAR **413** (ceil(1,5 x 275)). SRSI no cambia: hacen falta 1,5 x 196 = 294 y
20n + ventanas = 300 alcanza (19n + ventanas = 286 no).

Peor caso por kind y timeframe sobre las 10 series (canonicos: EMA 21,
MACD 12/26/9, RSI/ATR/ADX 14, SRSI 14/14/3/3, PSAR 0.02/0.02/0.2). "Ratio" es
warmup vigente / peor caso:

| Kind | TF | Warmup antes | Paso 17 (1,2x) | Vigente (1,5x) | Peor caso | Donde (inicio) | Ratio |
|---|---|---|---|---|---|---|---|
| ema | 1h | 105 | 126 | 168 | 93 | SOL perp, 2022-11-09 16:00 | 1,81 |
| ema | 4h | 105 | 126 | 168 | **100** | SOL perp, 2022-11-06 08:00 | **1,68** |
| ema | 1d | 105 | 126 | 168 | 96 | ETH spot, 2021-05-03 (empatan SOL spot y ETH perp) | 1,75 |
| macd | 1h | 210 | 245 | 315 | **195** | XRP spot, 2025-02-02 20:00 | **1,62** |
| macd | 4h | 210 | 245 | 315 | 188 | PAXG spot, 2026-01-27 08:00 | 1,68 |
| macd | 1d | 210 | 245 | 315 | 177 | XRP spot y perp, 2025-01-12 | 1,78 |
| rsi | 1h | 210 | 210 | 266 | 166 | PAXG spot, 2024-04-13 20:00 | 1,60 |
| rsi | 4h | 210 | 210 | 266 | **171** | BTC spot, 2019-10-25 00:00 | **1,56** |
| rsi | 1d | 210 | 210 | 266 | 145 | BTC spot, 2023-03-09 | 1,83 |
| atr | 1h | 210 | 210 | 252 | **165** | PAXG spot, 2024-04-13 19:00 | **1,53** |
| atr | 4h | 210 | 210 | 252 | 159 | SOL perp, 2022-11-08 12:00 | 1,58 |
| atr | 1d | 210 | 210 | 252 | 146 | PAXG spot, 2024-04-10 | 1,73 |
| srsi | 1h | 300 | 300 | 300 | **196** | PAXG spot, 2024-04-13 20:00 | **1,53** |
| srsi | 4h | 300 | 300 | 300 | 173 | XRP spot, 2023-07-12 20:00 | 1,73 |
| srsi | 1d | 300 | 300 | 300 | 168 | SOL perp, 2022-11-05 | 1,79 |
| adx | 1h | 280 | 280 | 322 | **210** | PAXG spot, 2025-10-17 08:00 | **1,53** |
| adx | 4h | 280 | 280 | 322 | 204 | XRP perp, 2023-07-12 16:00 | 1,58 |
| adx | 1d | 280 | 280 | 322 | 192 | PAXG spot, 2024-04-10 | 1,68 |
| psar | 1h | 306 | 330 | 413 | **275** | ETH perp, 2022-06-14 01:00 | **1,50** |
| psar | 4h | 306 | 330 | 413 | 251 | XRP perp, 2023-08-17 20:00 | 1,65 |
| psar | 1d | 306 | 330 | 413 | 157 | ETH perp, 2023-07-07 | 2,63 |

Con los warmups de antes del paso 17, EMA quedaba en 1,05x (105 / 100), MACD en
1,08x (210 / 195) y PSAR en 1,11x (306 / 275): alcanzaban, sin el margen que
piden los demas kinds.

**Costo del margen 1,5x.** Es historia al inicio de la carga (del backtest y de
live), no tiempo de ejecucion. En 1d, una vela es un dia:

| Caso tipico | Margen 1,2x | Margen 1,5x | Dias extra en 1d |
|---|---|---|---|
| EMA(21) | 126 | 168 | +42 |
| EMA(200) | 1.200 | 1.600 | +400 |
| MACD(12, 26, 9) | 245 | 315 | +70 |
| RSI(14) | 210 | 266 | +56 |
| ATR(14) | 210 | 252 | +42 |
| ADX(14) | 280 | 322 | +42 |
| SRSI(14, 14, 3, 3) | 300 | 300 | 0 |
| PSAR (0.02, 0.02, 0.2) | 330 | 413 | +83 |

Una estrategia con EMA(200) en 1d no decide hasta ~4,4 años despues del inicio
de la serie (con 1,2x eran ~3,3).

### SRSI y su `atol`

Con el criterio literal (`atol = 0`) el SRSI no converge nunca en parte de las
series: `k` y `d` son `rolling().mean()` de un estocastico que se clava en 0 (o
100) en las rachas, la suma movil de pandas arrastra residuo de float, y donde
la serie completa da `k = 0` la cargada desde `s` da `k ~ 1e-13`. `rtol` sobre
0 es 0, asi que el punto falla aunque el valor sea el mismo; la "necesidad" con
`atol = 0` llega al largo de la ventana medida (1.500 velas, censurada) en
siete series de 1h y en PAXG 4h, y a 420-560 en varias de 4h y 1d. No es
convergencia: con un `atol` absoluto de `1e-9` la censura desaparece y el
maximo baja a 292 (PAXG spot 1h). El guard ahora aplica al SRSI el mismo `atol`
que al MACD, `RTOL x mediana(|rol|)` (~5e-3 sobre la escala 0-100), y con el el
peor caso es 196 (PAXG spot 1h): el warmup de 300 deja 1,53x y no cambia.

### Fijado en los tests

Los tests no leen `data/`. Los peores casos estan versionados como recortes en
`tests/fixtures/binance/warmup-*.csv` (generados por `make_warmup_fixtures.py`
abriendo el store en solo lectura; procedencia, rango, filas y sha256 en
`warmup_sources.json`). Cada recorte arranca 600 velas antes del peor inicio
(o en el inicio de la serie, si esta mas cerca) y termina 400 despues de
`s + need`, y se verifico que la necesidad medida sobre el recorte es la misma
que con la serie completa:

| Archivo | Filas | Rango | Fija |
|---|---|---|---|
| `warmup-usdm_perp-SOLUSDT-4h-2022-11-06.csv` | 898 | 2022-09-01 a 2023-01-28 | ema 100 |
| `warmup-spot-XRPUSDT-1d-2025-01-12.csv` | 1.177 | 2023-05-23 a 2026-08-11 | macd 177 |
| `warmup-spot-BTCUSDT-4h-2019-10-25.csv` | 1.171 | 2019-07-16 a 2020-01-28 (5 velas incompletas) | rsi 171 |
| `warmup-spot-PAXGUSDT-1h-2024-04-13.csv` | 1.197 | 2024-03-19 a 2024-05-08 | atr 165, srsi 196 |
| `warmup-spot-PAXGUSDT-1h-2025-10-17.csv` | 1.210 | 2025-09-22 a 2025-11-11 | adx 210 |
| `warmup-usdm_perp-ETHUSDT-1h-2022-06-14.csv` | 1.275 | 2022-05-20 a 2022-07-12 | psar 275 |

`MEASURED_NEED` y `KNOWN_WORST_STARTS` de `test_warmup_sufficiency.py` apuntan
a estos recortes: con `need` alcanza, con `need - 1` falla, y el warmup del
plugin deja al menos `MARGEN_MINIMO` = 1,5x. Bajar cualquier multiplicador al
valor del margen 1,2x (EMA 6n, MACD 7x, RSI o ATR 15n, ADX 20n, PSAR 330)
hace fallar `test_recursive_warmup_keeps_the_minimum_margin` (y el de cada
regla; el PSAR tambien `test_psar_warmup_is_measured`).

**MACD 195 no esta fijado, 177 si.** El 195 de XRP spot 1h depende del `atol`
escalado a la mediana de la serie completa (2022-2026): en cualquier recorte de
2025 la mediana del oscilador es mayor, el `atol` se afloja y la necesidad cae
a 171. No hay recorte chico que lo reproduzca. Se fijo el peor caso que si se
reproduce, XRP spot 1d (177). Con margen 1,5x exige 8x: 7x = 245 < 1,5 x 177 =
265,5. El multiplicador se eligio sobre 195 (1,5 x 195 = 292,5 > 8x = 280, de
ahi 9x). Como dato literal (`UNPINNED_WORST_NEED`), el test de margen exige
tambien `warmup >= 1,5 x 195`: con 8x falla.

### Limitaciones

- **PSAR con aceleraciones lentas.** Con (0.01, 0.01, 0.1) la necesidad llega
  a 605 velas en 1h (SOLUSDT spot, 2022-11-16 17:00), 419 en 4h (ETHUSDT spot)
  y 348 en 1d (XRPUSDT spot). 413 no alcanza en 1h ni en 4h. `_warmup_psar`
  no escala con
  `af`: es una limitacion documentada, no cubierta por ningun test (seccion
  PSAR, advertencias).
- Solo parametros canonicos. Los multiplicadores escalan con el periodo por
  construccion (EWM), pero no se midio con periodos distintos.
- Las necesidades dependen del regimen: una serie nueva puede pedir mas. El
  margen de 1,5x es sobre lo observado, no una cota.
