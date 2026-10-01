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

`_warmup_psar = 2 x 153 = 306` velas: margen x2 sobre el peor caso de
convergencia medido (1h, `s=861`), que es tambien el maximo entre 1h, 4h y 1d
(seccion 10, punto 16). Es 6 veces la racha maxima (50) y 2,4 veces el p99 de
convergencia de 1h y 4h. El 300 de Aurum quedaba casi en el mismo lugar por
casualidad; ahora el numero sale de una medicion que un test reproduce:
`test_psar_warmup_is_measured` verifica que desde `s=861` hacen falta
exactamente 153 velas (152 fallan) y que un warmup basado en rachas (2 x 50)
falla. Sube la historia extra en 6 velas del timeframe respecto del 300 (6 h en
1h, 24 h en 4h, 6 dias en 1d).

### Advertencias de muestra

- **1h** es la unica medicion con muestra razonable (152 rachas, 1.974
  inicios), y aun asi son 83 dias de un solo regimen (BTC subiendo de 42k a
  64k a comienzos de 2024).
- **4h** tiene 38 rachas; **1d**, 6 rachas en 83 velas. No dicen nada sobre
  tendencias largas de 1d: una tendencia de meses sin flip no esta en esta
  muestra. Lo que sostiene usar el numero en 1d es que la dinamica del SAR
  esta en velas, no en tiempo (el `af` acelera por vela): la mediana de las
  rachas es 10,5 a 12 en los seis timeframes y la p95 de 18 a 29. Es un
  argumento, no una medicion de 1d.
- **1m, 5m, 15m** salen de dos dias de datos. Son consistentes con el resto,
  no son evidencia independiente.
- **Remedir** con el store real (Fase 1, sync de 1m) sobre años de 1h, 4h y 1d
  antes de que una estrategia con PSAR en 1d pase por research.
