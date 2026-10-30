# Calibracion sintetica: alternativas de umbral (paso 11c)

Salida de `scripts/exploratorio/calibrate.py alternativas` (no se edita a mano). **No corre nada**: toma el crudo de la calibracion (los mismos caminos de `CALIBRACION.md`, sha256 `c7b5ed94b89ca1d065bb061279f47b389870f79c08029d5ca8cfbed4bbb69564`) y vuelve a aplicar el pase de cada variante sobre el tablero guardado de cada camino, con un cambio por vez. El crudo se corrio con fraccion de meseta 0,5. El centro de cada variante es el mismo en todos los casos: su eleccion no usa la fraccion. Todo sintetico, con las mismas salvedades de `CALIBRACION.md`: ordenes de magnitud, no porcentajes.

Caminos por mundo: sin_edge 100, alza_baja 100, edge_05 100, edge_10 100. Los casos comparten caminos: la diferencia entre dos filas es el numero de caminos que cambian de lado, no dos muestras independientes. Entre corchetes, el intervalo de Wilson al 95% del GO.

## 1. Otra fraccion de meseta (criterio 2)

Criterio 2: el Calmar de la vecina exigida es al menos la fraccion por el Calmar del centro. Por mundo y fraccion: caminos en que pasa cada variante, cada familia y el GO (H2 o H3).

### Sin edge, sin deriva

| Fraccion | H2/long | H2/both | H3/long | H3/both | H2 (familia) | H3 (familia) | GO (H2 o H3) |
|---|---|---|---|---|---|---|---|
| 0,5 | 0% | 1% | 0% | 0% | 1% | 0% | 1% [0-5] |
| 0,4 | 0% | 1% | 0% | 0% | 1% | 0% | 1% [0-5] |
| 0,33 | 0% | 1% | 1% | 0% | 1% | 1% | 2% [1-7] |
| 0,25 | 0% | 1% | 1% | 0% | 1% | 1% | 2% [1-7] |
| 0,125 | 0% | 1% | 1% | 0% | 1% | 1% | 2% [1-7] |
| sin criterio 2 | 0% | 1% | 1% | 0% | 1% | 1% | 2% [1-7] |

### Sin edge, alza y baja en descubrimiento (+-2 desvios anuales)

| Fraccion | H2/long | H2/both | H3/long | H3/both | H2 (familia) | H3 (familia) | GO (H2 o H3) |
|---|---|---|---|---|---|---|---|
| 0,5 | 2% | 1% | 0% | 0% | 2% | 0% | 2% [1-7] |
| 0,4 | 2% | 2% | 0% | 0% | 3% | 0% | 3% [1-8] |
| 0,33 | 2% | 2% | 0% | 0% | 3% | 0% | 3% [1-8] |
| 0,25 | 2% | 2% | 1% | 0% | 3% | 1% | 4% [2-10] |
| 0,125 | 2% | 3% | 1% | 1% | 4% | 2% | 6% [3-12] |
| sin criterio 2 | 2% | 4% | 1% | 5% | 5% | 5% | 9% [5-16] |

### Edge plantado, Sharpe neto ~0,5 (H2 k=2,49, H3 k=2,75)

| Fraccion | H2/long | H2/both | H3/long | H3/both | H2 (familia) | H3 (familia) | GO (H2 o H3) |
|---|---|---|---|---|---|---|---|
| 0,5 | 8% | 10% | 0% | 0% | 14% | 0% | 14% [9-22] |
| 0,4 | 9% | 10% | 0% | 1% | 15% | 1% | 16% [10-24] |
| 0,33 | 9% | 11% | 0% | 1% | 15% | 1% | 16% [10-24] |
| 0,25 | 10% | 12% | 1% | 3% | 15% | 4% | 16% [10-24] |
| 0,125 | 10% | 15% | 2% | 3% | 18% | 5% | 20% [13-29] |
| sin criterio 2 | 13% | 17% | 3% | 10% | 21% | 11% | 26% [18-35] |

### Edge plantado, Sharpe neto ~1 (H2 k=3,32, H3 k=3,58)

| Fraccion | H2/long | H2/both | H3/long | H3/both | H2 (familia) | H3 (familia) | GO (H2 o H3) |
|---|---|---|---|---|---|---|---|
| 0,5 | 22% | 21% | 1% | 4% | 30% | 5% | 33% [25-43] |
| 0,4 | 23% | 26% | 1% | 5% | 35% | 6% | 38% [29-48] |
| 0,33 | 24% | 29% | 1% | 8% | 37% | 9% | 42% [33-52] |
| 0,25 | 25% | 30% | 3% | 10% | 39% | 11% | 46% [37-56] |
| 0,125 | 28% | 35% | 4% | 12% | 43% | 14% | 51% [41-61] |
| sin criterio 2 | 31% | 39% | 6% | 20% | 47% | 24% | 54% [44-63] |

## 2. Sin un criterio, o con un solo instrumento

GO por mundo con la fraccion del crudo (0,5) y un cambio por vez: sin el criterio (sus filas se dan por cumplidas en los instrumentos medibles) o alcanzando con un instrumento que cumpla 1, 2, 3, 4 y 6 en lugar de los dos. El criterio 4 no figura: no se saca.

| Caso | Sin edge, sin deriva | Sin edge, alza y baja en descubrimiento (+-2 desvios anuales) | Edge plantado, Sharpe neto ~0,5 (H2 k=2,49, H3 k=2,75) | Edge plantado, Sharpe neto ~1 (H2 k=3,32, H3 k=3,58) |
|---|---|---|---|---|
| Como se corrio | 1% [0-5] | 2% [1-7] | 14% [9-22] | 33% [25-43] |
| Sin el criterio 1 | 2% [1-7] | 2% [1-7] | 24% [17-33] | 45% [36-55] |
| Sin el criterio 2 | 2% [1-7] | 9% [5-16] | 26% [18-35] | 54% [44-63] |
| Sin el criterio 3 | 5% [2-11] | 20% [13-29] | 25% [18-34] | 45% [36-55] |
| Sin el criterio 6 | 1% [0-5] | 2% [1-7] | 14% [9-22] | 34% [25-44] |
| Con un solo instrumento | 8% [4-15] | 19% [13-28] | 43% [34-53] | 73% [64-81] |
