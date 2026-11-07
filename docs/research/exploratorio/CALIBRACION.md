# Calibracion sintetica de los umbrales (paso 11c)

Salida de `scripts/exploratorio/calibrate.py` (no se edita a mano). Regla de decision completa de la seccion 5 de `EXPLORATORIO_DISENO.md` sobre mercados sinteticos, con el runner (`run_one`), el motor y la decision reales, y los umbrales de partida de `config/research/exploratorio.yaml`. **Ningun dato real**: no entra a `corridas.jsonl` ni al N. Una serie sintetica no dice nada de la real: esto fija ordenes de magnitud de falso pase y de potencia, no porcentajes.

Caminos por mundo: sin_edge 100, alza_baja 100, edge_05 100, edge_10 100. Entre corchetes, el intervalo de Wilson al 95% de cada fraccion, en puntos: con 100 caminos, una fraccion de 5% va de 2 a 11 y una de 50%, de 40 a 60.

## 1. Cuantas veces pasa

Fraccion de caminos en que pasa cada variante en las grandes (centro elegible y criterios 1 a 6 en BTC y ETH), cada familia (pasa alguna de sus dos variantes) y el GO (pasa alguna variante de H2 o H3: en el exploratorio real hay ademas H1, H4 y H5).

| Mundo | H2/long | H2/both | H3/long | H3/both | H2 (familia) | H3 (familia) | GO (H2 o H3) |
|---|---|---|---|---|---|---|---|
| Sin edge, sin deriva | 0% [0-4] | 1% [0-5] | 0% [0-4] | 0% [0-4] | 1% [0-5] | 0% [0-4] | 1% [0-5] |
| Sin edge, alza y baja en descubrimiento (+-2 desvios anuales) | 2% [1-7] | 1% [0-5] | 0% [0-4] | 0% [0-4] | 2% [1-7] | 0% [0-4] | 2% [1-7] |
| Edge plantado, Sharpe neto ~0,5 (H2 k=2,49, H3 k=2,75) | 8% [4-15] | 10% [6-17] | 0% [0-4] | 0% [0-4] | 14% [9-22] | 0% [0-4] | 14% [9-22] |
| Edge plantado, Sharpe neto ~1 (H2 k=3,32, H3 k=3,58) | 22% [15-31] | 21% [14-30] | 1% [0-5] | 4% [2-10] | 30% [22-40] | 5% [2-11] | 33% [25-43] |

## 2. Que criterio la tumba

Por variante y mundo, fraccion de caminos en que cada criterio no se cumple en al menos uno de los dos instrumentos (`no pasa`; en el 4, `no medible`: menos trades que el minimo). "Sin centro": ninguna celda elegible (no medible en las grandes). Entre corchetes, la fraccion de caminos en que ese criterio es el **unico** que falla (sin el, la variante habria pasado). Como con dos instrumentos el criterio 5 exige los dos, no figura aparte: falla cuando falla alguno de 1 a 3.

### Sin edge, sin deriva

| Variante | Pasa | Sin centro | Crit 1 | Crit 2 | Crit 3 | Crit 4 | Crit 6 |
|---|---|---|---|---|---|---|---|
| H2/long | 0% | 0% [0%] | 96% [1%] | 95% [0%] | 82% [1%] | 0% [0%] | 80% [0%] |
| H2/both | 1% | 0% [0%] | 94% [1%] | 93% [0%] | 84% [3%] | 0% [0%] | 80% [0%] |
| H3/long | 0% | 12% [12%] | 83% [0%] | 87% [1%] | 76% [0%] | 4% [0%] | 82% [0%] |
| H3/both | 0% | 0% [0%] | 96% [0%] | 100% [0%] | 88% [0%] | 0% [0%] | 93% [0%] |

Lo que mas tumba: H2/long: 1; H2/both: 1; H3/long: 2; H3/both: 2.

### Sin edge, alza y baja en descubrimiento (+-2 desvios anuales)

| Variante | Pasa | Sin centro | Crit 1 | Crit 2 | Crit 3 | Crit 4 | Crit 6 |
|---|---|---|---|---|---|---|---|
| H2/long | 2% | 0% [0%] | 83% [0%] | 93% [0%] | 85% [1%] | 0% [0%] | 69% [0%] |
| H2/both | 1% | 0% [0%] | 63% [0%] | 81% [3%] | 86% [14%] | 0% [0%] | 47% [0%] |
| H3/long | 0% | 33% [33%] | 60% [0%] | 63% [1%] | 59% [1%] | 5% [1%] | 56% [0%] |
| H3/both | 0% | 0% [0%] | 71% [0%] | 98% [5%] | 88% [2%] | 0% [0%] | 74% [0%] |

Lo que mas tumba: H2/long: 2; H2/both: 3; H3/long: 2; H3/both: 2.

### Edge plantado, Sharpe neto ~0,5 (H2 k=2,49, H3 k=2,75)

| Variante | Pasa | Sin centro | Crit 1 | Crit 2 | Crit 3 | Crit 4 | Crit 6 |
|---|---|---|---|---|---|---|---|
| H2/long | 8% | 0% [0%] | 73% [7%] | 74% [5%] | 53% [5%] | 0% [0%] | 48% [0%] |
| H2/both | 10% | 0% [0%] | 62% [7%] | 74% [7%] | 47% [8%] | 0% [0%] | 36% [0%] |
| H3/long | 0% | 13% [13%] | 73% [2%] | 79% [3%] | 52% [1%] | 2% [0%] | 65% [0%] |
| H3/both | 0% | 0% [0%] | 73% [0%] | 99% [10%] | 61% [0%] | 0% [0%] | 65% [0%] |

Lo que mas tumba: H2/long: 2; H2/both: 2; H3/long: 2; H3/both: 2.

### Edge plantado, Sharpe neto ~1 (H2 k=3,32, H3 k=3,58)

| Variante | Pasa | Sin centro | Crit 1 | Crit 2 | Crit 3 | Crit 4 | Crit 6 |
|---|---|---|---|---|---|---|---|
| H2/long | 22% | 0% [0%] | 50% [8%] | 54% [9%] | 33% [9%] | 0% [0%] | 33% [1%] |
| H2/both | 21% | 0% [0%] | 42% [10%] | 59% [18%] | 28% [9%] | 0% [0%] | 16% [0%] |
| H3/long | 1% | 12% [12%] | 66% [3%] | 80% [5%] | 39% [3%] | 1% [0%] | 50% [0%] |
| H3/both | 4% | 0% [0%] | 56% [2%] | 89% [16%] | 37% [3%] | 0% [0%] | 36% [0%] |

Lo que mas tumba: H2/long: 2; H2/both: 2; H3/long: 2; H3/both: 2.

## 3. Margenes tipicos

Por comparacion del tablero (`report.labelled`), sobre los caminos con centro y los dos instrumentos juntos: fraccion que pasa y margen (valor - umbral; positivo es por cuanto paso) como mediana [p25, p75]. Criterio 6 en bps por lado. El criterio 1 compara las medianas de la vecindad contra el gate 50/50 sintetico (Sharpe y Calmar) y contra cero (timing).

### Sin edge, sin deriva

| Comparacion | H2/long | H2/both | H3/long | H3/both |
|---|---|---|---|---|
| 1. sharpe | 36%: -0.284 [-0.696, 0.184] | 43%: -0.187 [-0.871, 0.43] | 20%: -0.62 [-0.986, -0.222] | 26%: -0.565 [-1.2, 0.0108] |
| 1. calmar | 16%: -0.445 [-0.644, -0.112] | 18%: -0.38 [-0.822, -0.0866] | 14%: -0.505 [-0.868, -0.307] | 12%: -0.504 [-0.847, -0.279] |
| 1. timing | 42%: -0.112 [-0.368, 0.163] | 44%: -0.088 [-0.356, 0.283] | 26%: -0.258 [-0.5, 0.00308] | 23%: -0.339 [-0.618, -0.00784] |
| 2. calmar de la vecina exigida | 19%: -0.209 [-0.304, -0.0642] | 15%: -0.254 [-0.342, -0.105] | 8%: -0.295 [-0.359, -0.205] | 4%: -0.361 [-0.442, -0.273] |
| 3. timing del centro | 34%: -0.149 [-0.394, 0.0638] | 34%: -0.184 [-0.581, 0.0931] | 31%: -0.214 [-0.449, 0.0915] | 27%: -0.317 [-0.636, 0.027] |
| 3. timing de la mediana | 33%: -0.148 [-0.394, 0.0623] | 33%: -0.184 [-0.55, 0.0701] | 31%: -0.198 [-0.403, 0.039] | 27%: -0.314 [-0.613, 0.0258] |
| 4. trades en descubrimiento | 100%: 22 [10, 40] | 100%: 31 [15, 64] | 100%: 25 [9, 44] | 100%: 66 [28, 112] |
| 4. trades en verificacion | 100%: 25 [14, 32] | 100%: 29 [18, 56] | 98%: 29 [19, 42] | 100%: 63 [28, 74] |
| 6. costo de ruptura (bps por lado) | 32%: -19.1 [-52.7, 11.2] | 35%: -14 [-42, 10.9] | 15%: -26.1 [-42.7, -9.55] | 16%: -22.8 [-36.1, -10.1] |

### Sin edge, alza y baja en descubrimiento (+-2 desvios anuales)

| Comparacion | H2/long | H2/both | H3/long | H3/both |
|---|---|---|---|---|
| 1. sharpe | 59%: 0.22 [-0.275, 0.757] | 67%: 0.609 [-0.175, 1.35] | 37%: -0.299 [-0.723, 0.266] | 58%: 0.238 [-0.435, 1.12] |
| 1. calmar | 34%: -0.219 [-0.448, 0.126] | 56%: 0.0838 [-0.383, 0.966] | 19%: -0.34 [-0.54, -0.145] | 46%: -0.068 [-0.43, 0.576] |
| 1. timing | 66%: 0.192 [-0.112, 0.498] | 68%: 0.302 [-0.126, 0.794] | 47%: -0.0383 [-0.253, 0.178] | 60%: 0.114 [-0.259, 0.565] |
| 2. calmar de la vecina exigida | 26%: -0.157 [-0.275, 0.00905] | 38%: -0.106 [-0.288, 0.114] | 11%: -0.276 [-0.367, -0.18] | 11%: -0.34 [-0.49, -0.204] |
| 3. timing del centro | 32%: -0.18 [-0.389, 0.0579] | 30%: -0.269 [-0.607, 0.0401] | 29%: -0.195 [-0.41, 0.0281] | 24%: -0.347 [-0.687, -0.0382] |
| 3. timing de la mediana | 31%: -0.18 [-0.377, 0.0405] | 30%: -0.276 [-0.607, 0.0492] | 31%: -0.195 [-0.413, 0.0312] | 23%: -0.389 [-0.633, -0.0458] |
| 4. trades en descubrimiento | 100%: 17 [9, 35] | 100%: 35 [19, 55] | 100%: 24 [8, 61] | 100%: 76 [34, 123] |
| 4. trades en verificacion | 100%: 25 [16, 32] | 100%: 35 [23, 51] | 96%: 32 [19, 44] | 100%: 68 [31, 77] |
| 6. costo de ruptura (bps por lado) | 46%: -3.85 [-42, 39.9] | 62%: 21.1 [-16.9, 74.6] | 27%: -19.8 [-30.5, 1.77] | 41%: -4.88 [-19.9, 14.3] |

### Edge plantado, Sharpe neto ~0,5 (H2 k=2,49, H3 k=2,75)

| Comparacion | H2/long | H2/both | H3/long | H3/both |
|---|---|---|---|---|
| 1. sharpe | 59%: 0.135 [-0.282, 0.62] | 66%: 0.42 [-0.344, 1.03] | 39%: -0.242 [-0.608, 0.219] | 49%: -0.0533 [-0.561, 0.772] |
| 1. calmar | 42%: -0.104 [-0.468, 0.292] | 56%: 0.151 [-0.422, 0.778] | 31%: -0.318 [-0.618, 0.118] | 43%: -0.165 [-0.602, 0.356] |
| 1. timing | 74%: 0.228 [-0.0264, 0.536] | 82%: 0.461 [0.0842, 1.08] | 59%: 0.0749 [-0.136, 0.307] | 68%: 0.242 [-0.13, 0.597] |
| 2. calmar de la vecina exigida | 42%: -0.0598 [-0.235, 0.306] | 43%: -0.0649 [-0.276, 0.253] | 21%: -0.265 [-0.355, -0.0868] | 14%: -0.313 [-0.467, -0.157] |
| 3. timing del centro | 65%: 0.125 [-0.134, 0.386] | 67%: 0.186 [-0.111, 0.702] | 58%: 0.0749 [-0.113, 0.295] | 57%: 0.109 [-0.215, 0.522] |
| 3. timing de la mediana | 66%: 0.125 [-0.12, 0.386] | 68%: 0.195 [-0.134, 0.68] | 61%: 0.0732 [-0.116, 0.268] | 60%: 0.108 [-0.157, 0.426] |
| 4. trades en descubrimiento | 100%: 17 [8, 33] | 100%: 33 [16, 56] | 100%: 26 [10, 44] | 100%: 71 [32, 113] |
| 4. trades en verificacion | 100%: 20 [12, 28] | 100%: 27 [18, 43] | 99%: 33 [21, 45] | 100%: 63 [30, 78] |
| 6. costo de ruptura (bps por lado) | 60%: 16 [-25.4, 86.7] | 74%: 29.6 [-2.85, 88.7] | 41%: -4.81 [-20.5, 11.8] | 50%: -0.292 [-16, 17.4] |

### Edge plantado, Sharpe neto ~1 (H2 k=3,32, H3 k=3,58)

| Comparacion | H2/long | H2/both | H3/long | H3/both |
|---|---|---|---|---|
| 1. sharpe | 78%: 0.487 [0.0425, 0.985] | 78%: 0.835 [0.101, 1.58] | 52%: 0.00784 [-0.398, 0.484] | 65%: 0.422 [-0.145, 1.01] |
| 1. calmar | 66%: 0.308 [-0.19, 1.24] | 78%: 0.83 [0.036, 2.1] | 48%: -0.059 [-0.394, 0.45] | 68%: 0.355 [-0.156, 1.17] |
| 1. timing | 87%: 0.574 [0.229, 0.948] | 94%: 0.944 [0.532, 1.65] | 80%: 0.303 [0.0479, 0.495] | 88%: 0.631 [0.279, 1] |
| 2. calmar de la vecina exigida | 62%: 0.151 [-0.121, 0.596] | 61%: 0.117 [-0.168, 0.751] | 27%: -0.199 [-0.347, 0.0247] | 24%: -0.279 [-0.555, -0.0577] |
| 3. timing del centro | 78%: 0.381 [0.0239, 0.658] | 81%: 0.69 [0.141, 1.03] | 73%: 0.187 [-0.0226, 0.428] | 75%: 0.379 [-0.0319, 0.814] |
| 3. timing de la mediana | 77%: 0.384 [0.0328, 0.653] | 81%: 0.663 [0.134, 1.02] | 76%: 0.178 [0.00371, 0.415] | 75%: 0.334 [-0.0023, 0.671] |
| 4. trades en descubrimiento | 100%: 12 [5, 24] | 100%: 33 [18, 50] | 100%: 27 [11, 46] | 100%: 62 [26, 110] |
| 4. trades en verificacion | 100%: 17 [11, 23] | 100%: 29 [19, 39] | 99%: 34 [23, 46] | 100%: 63 [26, 78] |
| 6. costo de ruptura (bps por lado) | 74%: 66.1 [-2.93, 165] | 90%: 76.5 [32.2, 159] | 61%: 7.82 [-12.5, 28.8] | 76%: 20.1 [0.0455, 39.1] |

## 4. El edge plantado: Sharpe neto que da

Sharpe neto (15 bps por lado y funding sintetico) de la celda central de cada familia (H2: N=60, T=25, S=0.08; H3: fsg=12-26-9, P=50) en descubrimiento, sobre los caminos de cada mundo y los dos instrumentos: media, y mediana [p25, p75]. La intensidad k se calibro sobre otros caminos (seccion 6) para que "largo y corto" de media 0,5 y 1,0; esta tabla lo comprueba sobre los caminos evaluados. Al lado, el gate 50/50 sintetico de la ventana de descubrimiento (Sharpe; mediana [p25, p75]).

| Mundo | H2/long | H2/both | H3/long | H3/both | Gate H2 (Sharpe) | Gate H3 (Sharpe) |
|---|---|---|---|---|---|---|
| Sin edge, sin deriva | -0.29; -0.304 [-0.755, 0.236] | -0.38; -0.384 [-0.835, 0.0288] | -0.38; -0.405 [-0.83, 0.189] | -0.55; -0.555 [-1.07, 0.0145] | 0.2 [-0.401, 0.744] | 0.241 [-0.294, 0.674] |
| Sin edge, alza y baja en descubrimiento (+-2 desvios anuales) | -0.03; -0.00694 [-0.562, 0.443] | 0.18; 0.166 [-0.327, 0.686] | -0.05; -0.065 [-0.586, 0.481] | 0.15; 0.102 [-0.553, 0.761] | -0.121 [-0.73, 0.593] | -0.0227 [-0.569, 0.512] |
| Edge plantado, Sharpe neto ~0,5 (H2 k=2,49, H3 k=2,75) | 0.27; 0.229 [-0.303, 0.833] | 0.32; 0.281 [-0.176, 0.778] | 0.23; 0.251 [-0.249, 0.719] | 0.26; 0.307 [-0.299, 0.775] | 0.324 [-0.281, 0.862] | 0.29 [-0.233, 0.797] |
| Edge plantado, Sharpe neto ~1 (H2 k=3,32, H3 k=3,58) | 0.63; 0.616 [-0.038, 1.28] | 0.82; 0.817 [0.226, 1.42] | 0.57; 0.53 [0.0108, 1.05] | 0.74; 0.77 [0.182, 1.29] | 0.399 [-0.296, 0.98] | 0.434 [-0.228, 0.97] |

## 5. Trades compartidos por eje (candidato de "eje casi inerte" desde 90%)

Por variante, eje e instrumento, sobre los caminos con centro: fraccion de caminos en que el eje es inerte (la regla vigente: toda vecina de la grilla da la misma lista de trades, `inert_axes`); fraccion en que el **centro** comparte al menos 90% de sus trades con cada vecina del eje (`shared_trades_fraction`, como la columna del reporte); lo mismo para **todo par de vecinas** de la grilla a lo largo del eje (la version del candidato analoga a `inert_axes`); y la mediana del minimo compartido con el centro. El candidato no se aplica en ningun numero de este reporte.

### Sin edge, sin deriva

| Variante | Eje | Instr. | Inerte (exacto) | Centro >= 90% | Grilla >= 90% | Minimo compartido con el centro |
|---|---|---|---|---|---|---|
| H2/long | N (H2) | BTC | 0% | 0% | 0% | 0.0659 [0.0519, 0.0926] |
| H2/long | N (H2) | ETH | 0% | 0% | 0% | 0.0824 [0.0536, 0.117] |
| H2/long | T (H2) | BTC | 0% | 0% | 0% | 0.153 [0.0923, 0.194] |
| H2/long | T (H2) | ETH | 0% | 0% | 0% | 0.145 [0.0943, 0.182] |
| H2/long | S (H2) | BTC | 0% | 25% | 0% | 0.842 [0.754, 0.896] |
| H2/long | S (H2) | ETH | 0% | 8% | 0% | 0.754 [0.659, 0.826] |
| H2/both | N (H2) | BTC | 0% | 0% | 0% | 0.069 [0.0463, 0.0893] |
| H2/both | N (H2) | ETH | 0% | 0% | 0% | 0.0864 [0.0583, 0.122] |
| H2/both | T (H2) | BTC | 0% | 0% | 0% | 0.0769 [0.0519, 0.112] |
| H2/both | T (H2) | ETH | 0% | 0% | 0% | 0.0805 [0.0506, 0.11] |
| H2/both | S (H2) | BTC | 0% | 12% | 0% | 0.695 [0.509, 0.875] |
| H2/both | S (H2) | ETH | 0% | 1% | 0% | 0.605 [0.443, 0.761] |
| H3/long | fsg (H3) | BTC | 0% | 0% | 0% | 0.016 [0.00617, 0.0577] |
| H3/long | fsg (H3) | ETH | 0% | 0% | 0% | 0.0183 [0, 0.058] |
| H3/long | P (H3) | BTC | 0% | 0% | 0% | 0.645 [0.6, 0.677] |
| H3/long | P (H3) | ETH | 0% | 0% | 0% | 0.649 [0.593, 0.691] |
| H3/both | fsg (H3) | BTC | 0% | 0% | 0% | 0.00702 [0.00345, 0.0113] |
| H3/both | fsg (H3) | ETH | 0% | 0% | 0% | 0.00518 [0, 0.0118] |
| H3/both | P (H3) | BTC | 0% | 0% | 0% | 0.622 [0.587, 0.669] |
| H3/both | P (H3) | ETH | 0% | 0% | 0% | 0.623 [0.589, 0.659] |

### Sin edge, alza y baja en descubrimiento (+-2 desvios anuales)

| Variante | Eje | Instr. | Inerte (exacto) | Centro >= 90% | Grilla >= 90% | Minimo compartido con el centro |
|---|---|---|---|---|---|---|
| H2/long | N (H2) | BTC | 0% | 0% | 0% | 0.07 [0.0497, 0.0893] |
| H2/long | N (H2) | ETH | 0% | 0% | 0% | 0.0745 [0.0471, 0.1] |
| H2/long | T (H2) | BTC | 0% | 0% | 0% | 0.169 [0.116, 0.215] |
| H2/long | T (H2) | ETH | 0% | 0% | 0% | 0.157 [0.104, 0.211] |
| H2/long | S (H2) | BTC | 0% | 25% | 0% | 0.839 [0.778, 0.899] |
| H2/long | S (H2) | ETH | 0% | 12% | 0% | 0.771 [0.662, 0.835] |
| H2/both | N (H2) | BTC | 0% | 0% | 0% | 0.0685 [0.0466, 0.097] |
| H2/both | N (H2) | ETH | 0% | 0% | 0% | 0.0846 [0.0474, 0.134] |
| H2/both | T (H2) | BTC | 0% | 0% | 0% | 0.0756 [0.05, 0.117] |
| H2/both | T (H2) | ETH | 0% | 0% | 0% | 0.0855 [0.0449, 0.118] |
| H2/both | S (H2) | BTC | 0% | 14% | 0% | 0.713 [0.595, 0.843] |
| H2/both | S (H2) | ETH | 0% | 5% | 0% | 0.591 [0.514, 0.776] |
| H3/long | fsg (H3) | BTC | 0% | 0% | 0% | 0.0413 [0.00741, 0.0569] |
| H3/long | fsg (H3) | ETH | 0% | 0% | 0% | 0.0315 [0.01, 0.0504] |
| H3/long | P (H3) | BTC | 0% | 0% | 0% | 0.682 [0.637, 0.723] |
| H3/long | P (H3) | ETH | 0% | 0% | 0% | 0.644 [0.598, 0.709] |
| H3/both | fsg (H3) | BTC | 0% | 0% | 0% | 0.00377 [0.00322, 0.0105] |
| H3/both | fsg (H3) | ETH | 0% | 0% | 0% | 0.0051 [0, 0.0103] |
| H3/both | P (H3) | BTC | 0% | 1% | 0% | 0.667 [0.623, 0.711] |
| H3/both | P (H3) | ETH | 0% | 2% | 0% | 0.671 [0.611, 0.75] |

### Edge plantado, Sharpe neto ~0,5 (H2 k=2,49, H3 k=2,75)

| Variante | Eje | Instr. | Inerte (exacto) | Centro >= 90% | Grilla >= 90% | Minimo compartido con el centro |
|---|---|---|---|---|---|---|
| H2/long | N (H2) | BTC | 0% | 0% | 0% | 0.0694 [0.0513, 0.0885] |
| H2/long | N (H2) | ETH | 0% | 0% | 0% | 0.069 [0.05, 0.115] |
| H2/long | T (H2) | BTC | 0% | 0% | 0% | 0.155 [0.111, 0.2] |
| H2/long | T (H2) | ETH | 0% | 0% | 0% | 0.15 [0.106, 0.2] |
| H2/long | S (H2) | BTC | 0% | 26% | 0% | 0.835 [0.739, 0.901] |
| H2/long | S (H2) | ETH | 0% | 6% | 0% | 0.741 [0.632, 0.811] |
| H2/both | N (H2) | BTC | 0% | 0% | 0% | 0.0754 [0.0521, 0.0962] |
| H2/both | N (H2) | ETH | 0% | 0% | 0% | 0.0845 [0.0508, 0.126] |
| H2/both | T (H2) | BTC | 0% | 0% | 0% | 0.0865 [0.053, 0.122] |
| H2/both | T (H2) | ETH | 0% | 0% | 0% | 0.0876 [0.0521, 0.136] |
| H2/both | S (H2) | BTC | 0% | 13% | 0% | 0.723 [0.549, 0.857] |
| H2/both | S (H2) | ETH | 0% | 3% | 0% | 0.603 [0.455, 0.767] |
| H3/long | fsg (H3) | BTC | 0% | 0% | 0% | 0.0192 [0.00649, 0.0509] |
| H3/long | fsg (H3) | ETH | 0% | 0% | 0% | 0.0139 [0, 0.0511] |
| H3/long | P (H3) | BTC | 0% | 1% | 0% | 0.66 [0.621, 0.699] |
| H3/long | P (H3) | ETH | 0% | 0% | 0% | 0.659 [0.613, 0.706] |
| H3/both | fsg (H3) | BTC | 0% | 0% | 0% | 0.00707 [0.00331, 0.0112] |
| H3/both | fsg (H3) | ETH | 0% | 0% | 0% | 0.0051 [0, 0.011] |
| H3/both | P (H3) | BTC | 0% | 0% | 0% | 0.656 [0.607, 0.686] |
| H3/both | P (H3) | ETH | 0% | 0% | 0% | 0.643 [0.589, 0.703] |

### Edge plantado, Sharpe neto ~1 (H2 k=3,32, H3 k=3,58)

| Variante | Eje | Instr. | Inerte (exacto) | Centro >= 90% | Grilla >= 90% | Minimo compartido con el centro |
|---|---|---|---|---|---|---|
| H2/long | N (H2) | BTC | 0% | 0% | 0% | 0.0593 [0.0441, 0.0833] |
| H2/long | N (H2) | ETH | 0% | 0% | 0% | 0.0678 [0.0417, 0.0952] |
| H2/long | T (H2) | BTC | 0% | 0% | 0% | 0.167 [0.113, 0.213] |
| H2/long | T (H2) | ETH | 0% | 0% | 0% | 0.168 [0.111, 0.222] |
| H2/long | S (H2) | BTC | 0% | 32% | 0% | 0.854 [0.79, 0.918] |
| H2/long | S (H2) | ETH | 0% | 10% | 0% | 0.75 [0.65, 0.833] |
| H2/both | N (H2) | BTC | 0% | 0% | 0% | 0.0657 [0.0431, 0.0957] |
| H2/both | N (H2) | ETH | 0% | 0% | 0% | 0.0808 [0.0576, 0.118] |
| H2/both | T (H2) | BTC | 0% | 0% | 0% | 0.0857 [0.0609, 0.123] |
| H2/both | T (H2) | ETH | 0% | 0% | 0% | 0.0854 [0.051, 0.126] |
| H2/both | S (H2) | BTC | 0% | 14% | 0% | 0.714 [0.618, 0.852] |
| H2/both | S (H2) | ETH | 0% | 2% | 0% | 0.618 [0.511, 0.761] |
| H3/long | fsg (H3) | BTC | 0% | 0% | 0% | 0.0216 [0.00633, 0.05] |
| H3/long | fsg (H3) | ETH | 0% | 0% | 0% | 0.0126 [0, 0.0479] |
| H3/long | P (H3) | BTC | 0% | 0% | 0% | 0.67 [0.631, 0.717] |
| H3/long | P (H3) | ETH | 0% | 0% | 0% | 0.671 [0.629, 0.707] |
| H3/both | fsg (H3) | BTC | 0% | 0% | 0% | 0.00702 [0.00328, 0.0107] |
| H3/both | fsg (H3) | ETH | 0% | 0% | 0% | 0.00532 [0, 0.0108] |
| H3/both | P (H3) | BTC | 0% | 0% | 0% | 0.661 [0.626, 0.7] |
| H3/both | P (H3) | ETH | 0% | 0% | 0% | 0.664 [0.627, 0.716] |

## 6. Como se armo (declaraciones)

- **Todo es sintetico.** Ninguna serie sale de una base; las fechas son las de las ventanas del pre-registro (1.3), solo para que el largo de cada tramo y la particion (corte interno comun de H2 y H3) sean los reales. No entra a `corridas.jsonl` ni al N (seccion 4).
- **Mismo codigo que las corridas reales.** Cada corrida es `run.run_one` sobre marcos armados en memoria; las lineas tienen la forma del registro y la decision sale de `report.choose_centers`, `report.variant_inputs`, `decision.evaluate_variant`, `variant_passes` y `conclusion`. El gate es `benchmarks.bench_equity("50_50", ...)`. Descubrimiento: toda la grilla, dos variantes, dos instrumentos; verificacion: el centro y sus vecinas de toda variante con centro (A14).
- **Dos instrumentos, no tres en H2.** El paso 11c pide dos instrumentos (BTC y ETH, correlacion 0,85). En H2 el pre-registro busca tambien en PAXG, que da una tercera chance: con tres, el centro se elige por el segundo mejor y el criterio 5 pide 2 de 3. Aca el centro es el peor de los dos y el criterio 5 pide los dos: el pase de H2 real puede ser mayor que el de esta tabla.
- **Precio.** Caminata aleatoria geometrica en subpasos de 15 minutos (16 por vela de 4h): volatilidad anual 0,65 (BTC) y 0,8 (ETH), correlacion 0,85 de los retornos, sin colas gordas ni volatilidad variable. Apertura = cierre anterior (sin gaps, como el perpetuo); maximo y minimo, los extremos de los subpasos (algo menores que los de un camino continuo: los stops se tocan un poco menos). 1d resampleado de las mismas velas de 4h, solo dias completos.
- **Funding sintetico.** Un evento cada 8 h (00, 08 y 16 UTC) con tasa fija de 0,0001 (0,01%: el largo paga y el corto cobra, unos 11% anuales en posicion), para que pase el control de cobertura del runner. Es la tasa base de Binance; el funding real varia y fue mas alto en las alzas.
- **Gate 50/50 sintetico.** El de `bench_equity` (trimestral, 15 bps sobre lo que rota), con la pata BTC = el BTC sintetico del camino (el perpetuo, no el spot) y un oro sintetico: caminata sin deriva de volatilidad anual 0,15, dias habiles, disponible al dia siguiente.
- **Mundo sin edge.** Deriva cero del logaritmo del precio: el precio mediano no se mueve, y el retorno aritmetico medio es sigma^2/2 por año (comprar y mantener tiene CAGR mediano cero y un Sharpe medio de cerca de sigma/2, unos 0,3 en BTC). El exceso de timing, que es logaritmico, no lo ve.
- **Mundo de alza y baja.** Deriva de +2 desvios anuales (en BTC, 1.30 de retorno log por año) desde la carga hasta la mitad del tramo de descubrimiento de BTC de cada familia, y de -2 desde ahi hasta el corte interno; verificacion sin deriva. Es una forma de 2020 a 2022, sin edge: un timing que la aprovecha en descubrimiento no tiene con que seguir.
- **Edge plantado.** Tendencia por regimenes: la deriva vale +k o -k desvios anuales, con signo alternado (el primero al azar) y regimenes de duracion uniforme entre 60 y 180 dias, los mismos en los dos instrumentos. Sin deriva neta. Es lo que capturan H2 (tendencia con EMA y ADX) y H3 (MACD a favor del filtro diario), en los dos sentidos.
- **Como se calibro k.** Sobre 40 caminos propios (semilla 20261009, distintos de los evaluados), con los mismos ruidos para todo k, se corrio la celda central de cada familia en "largo y corto" (`run_one`, descubrimiento, BTC y ETH) para k en [0.0, 1.0, 1.5, 2.0, 2.5, 3.0, 3.5, 4.0, 5.0] y se tomo el Sharpe neto medio (caminos e instrumentos; `metrics.sharpe` del equity de la corrida, con costos y funding). Para cada objetivo (0,5 y 1,0), k interpola linealmente entre el primer candidato cuyo Sharpe medio lo alcanza y el anterior. La seccion 4 comprueba el Sharpe que da sobre los caminos evaluados, en las dos variantes.
- Curva de calibracion (Sharpe neto medio por k): H2: k=0: -0.27, k=1: -0.14, k=1.5: 0.04, k=2: 0.22, k=2.5: 0.51, k=3: 0.79, k=3.5: 1.12, k=4: 1.47, k=5: 2.34; H3: k=0: -0.49, k=1: -0.37, k=1.5: -0.16, k=2: 0.08, k=2.5: 0.35, k=3: 0.65, k=3.5: 0.95, k=4: 1.29, k=5: 1.83. k elegido: edge_05: H2 2.49, H3 2.75; edge_10: H2 3.32, H3 3.58.
- **Semillas.** SEED = 20261008 (camino p: ruido `SeedSequence([SEED, p])`, regimenes `[SEED, p, 1]`, oro `[SEED, p, 2]`). Los cuatro mundos comparten el ruido del camino p: difieren solo en la deriva (numeros aleatorios comunes; los mundos no son muestras independientes entre si, cada uno si lo es entre sus caminos).
- **Simplificaciones.** Sin huecos, sin chicas (solo las grandes: la prioridad no se mide), sin "pasaria sin funding", costo de 15 bps por lado como en el pre-registro.
- **Tiempos.** 72078 corridas (`run_one`) en 400 caminos, con 4 procesos: 0.33 h de reloj (reanudada: sin contar la parte anterior); calibracion de k, 4.4 min. Por camino: mediana 84 s (suma de los caminos, 9.3 h de proceso).

## 7. Lo que Santi tiene que decidir

- **Falso pase (mundos sin edge).** Sin edge, sin deriva: H2 1%, H3 0%; Sin edge, alza y baja en descubrimiento (+-2 desvios anuales): H2 2%, H3 0%.
- **Potencia (mundos con edge).** Edge plantado, Sharpe neto ~0,5 (H2 k=2,49, H3 k=2,75): H2 14%, H3 0%; Edge plantado, Sharpe neto ~1 (H2 k=3,32, H3 k=3,58): H2 30%, H3 5%.
- **El que mas tumba, por mundo** (sumando las cuatro variantes): sin_edge: el criterio 2 (94% de las variantes-camino); alza_baja: el criterio 2 (84% de las variantes-camino); edge_05: el criterio 2 (82% de las variantes-camino); edge_10: el criterio 2 (70% de las variantes-camino).
- **La decision (una vez, antes del paso 12):** confirmar los umbrales de partida de la seccion 5 o cambiarlos, con lo que muestran los dos mundos sin edge (cuanto pasa algo que no tiene edge) y los dos con edge (cuanto pasa algo que si). Si se cambian, es un solo commit a `config/research/exploratorio.yaml` y a la seccion 5 del diseño. Este reporte no propone ningun cambio.
- **El candidato de "eje casi inerte" desde 90%** (seccion 5): confirmarlo o descartarlo con la seccion 5 de este reporte. Mientras no se confirme, solo cuenta el eje exactamente inerte.
