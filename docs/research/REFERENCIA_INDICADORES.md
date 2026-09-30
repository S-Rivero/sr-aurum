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
