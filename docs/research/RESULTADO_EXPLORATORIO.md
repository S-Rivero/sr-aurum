# Resultado del research exploratorio

## 1. Conclusion

> **Este documento commiteado no se regenera.** Tiene partes escritas a mano por el PM (secciones 1, 3 y 8) que `report.py reporte` pisa. Si hay que volver a generar el reporte, se hace en otro archivo y se compara; este queda como esta.

- **GO reducido**.
- Por que: pasan 1 de 14 variantes en las grandes; 0 sin centro (ninguna); criterios con alguna fila que no pasa, por variantes que no pasaron: 1: 13, 2: 10, 3: 11, 5: 13, 6: 6.
- Variantes que lo sostienen: H1/long (sostenida por XAUUSD).
- Que significa: Se busca potencial, no una ganadora (A9): alcanza una variante de una familia. El exploratorio no ordena las que pasan ni elige entre variantes (Fase 6), y los umbrales no se relajan por eso. GO reducido: solo pasa H1; ver el cierre (seccion 8) para el recorte segun que variante paso.
- **Salvedad del gate** (a mano, PM, 2026-10-09; `report.py reporte` lo pisa): este GO reducido no alcanza por si solo para el recorte "solo spot, sin perps ni funding" de S4. Ver "De que cuelga el pase" e "Implicancia, corregida por el gate" en la seccion 8.
- Prioridad por familia (la de su mejor variante): H1: media; H2: se cae; H3: se cae; H4: se cae; H5: se cae; H6: se cae; H7: se cae.

Declaraciones de la enmienda v0.6 (seccion 0.1 del plan: familias H6 y H7), que acompañan a la conclusion cualquiera sea:

- **Parentesco.** H6 y H7 son de tendencia sobre BTC y ETH, como H2: si una pasa es probable que las otras tambien.
- **Lo que la calibracion no cubre.** La calibracion sintetica del paso 11c midio solo H2 y H3. Con siete familias en lugar de cinco hay mas chances de que alguna pase sin edge, y cuanto mas no esta medido.

## 2. Tablero

Una fila por comparacion de cada criterio e instrumento, para toda variante con centro elegible (A14). Margen = valor - umbral: positivo es por cuanto paso; negativo, por cuanto no (en el criterio 6, en bps por lado). El criterio 5 cuenta los instrumentos medibles que cumplen 1 a 3 y nombra el par que sostuvo; en H1 siguen las dos cuentas de la validacion cruzada. El gate de cada ventana es el benchmark marcado `gate` en el registro.

**"Pasaria sin funding"** (seccion 5): solo para "solo largo", que no pasa con funding y cumple los mismos criterios recalculados sin funding. El segundo tablero es el de `decision.evaluate_variant` con las metricas del bloque `long_sin_funding` (Sharpe, Calmar y exceso de timing sin funding, y tambien el costo de ruptura, la muestra y las medianas de la vecindad), con el mismo centro y los mismos gates. No es un pase.

### H1/long

Centro: F=10, S=200. Grandes: **pasa**.

| Variante | Crit | Instrumento | Comparacion | Valor | Umbral | Margen | Estado |
|---|---|---|---|---|---|---|---|
| H1/long | 1 | XAUUSD | sharpe | 0.381 | 0.3617 | +0.01922 | pasa |
| H1/long | 1 | XAUUSD | calmar | 0.08414 | 0.07609 | +0.008055 | pasa |
| H1/long | 1 | XAUUSD | timing | 0.72 | 0 | +0.72 | pasa |
| H1/long | 2 | XAUUSD | calmar de la vecina exigida | 0.05331 | 0.02717 | +0.02614 | pasa |
| H1/long | 3 | XAUUSD | timing del centro | 0.08787 | 0 | +0.08787 | pasa |
| H1/long | 3 | XAUUSD | timing de la mediana | 0.02943 | 0 | +0.02943 | pasa |
| H1/long | 4 | XAUUSD | trades en descubrimiento | 42 | 30 | +12 | pasa |
| H1/long | 4 | XAUUSD | trades en verificacion | 26 | 10 | +16 | pasa |
| H1/long | 5 | XAUUSD | instrumentos que cumplen 1 a 3 | 1 | 1 | +0 | pasa |
| H1/long | 5 | validacion cruzada: series | series: cuentan | 12 | 8 | +4 | pasa |
| H1/long | 5 | validacion cruzada: series | series: fraccion positiva | 0.75 | 0.6 | +0.15 | pasa |
| H1/long | 5 | validacion cruzada: votos | votos: cuentan | 8 | 5 | +3 | pasa |
| H1/long | 5 | validacion cruzada: votos | votos: fraccion positiva | 0.75 | 0.6 | +0.15 | pasa |
| H1/long | 6 | XAUUSD | costo de ruptura (bps por lado) | 424.8 | 30 | +394.8 | pasa |

### H1/both

Centro: F=10, S=200. Grandes: **no pasa**.

| Variante | Crit | Instrumento | Comparacion | Valor | Umbral | Margen | Estado |
|---|---|---|---|---|---|---|---|
| H1/both | 1 | XAUUSD | sharpe | 0.2887 | 0.3617 | -0.07306 | no pasa |
| H1/both | 1 | XAUUSD | calmar | 0.06698 | 0.07609 | -0.009105 | no pasa |
| H1/both | 1 | XAUUSD | timing | 1.631 | 0 | +1.631 | pasa |
| H1/both | 2 | XAUUSD | calmar de la vecina exigida | 0.01365 | 0.02788 | -0.01423 | no pasa |
| H1/both | 3 | XAUUSD | timing del centro | 0.2791 | 0 | +0.2791 | pasa |
| H1/both | 3 | XAUUSD | timing de la mediana | 0.19 | 0 | +0.19 | pasa |
| H1/both | 4 | XAUUSD | trades en descubrimiento | 84 | 30 | +54 | pasa |
| H1/both | 4 | XAUUSD | trades en verificacion | 52 | 10 | +42 | pasa |
| H1/both | 5 | - | instrumentos que cumplen 1 a 3 | 0 | 1 | -1 | no pasa |
| H1/both | 5 | validacion cruzada: series | series: cuentan | - | 8 | - | no corrido |
| H1/both | 5 | validacion cruzada: series | series: fraccion positiva | - | 0.6 | - | no corrido |
| H1/both | 5 | validacion cruzada: votos | votos: cuentan | - | 5 | - | no corrido |
| H1/both | 5 | validacion cruzada: votos | votos: fraccion positiva | - | 0.6 | - | no corrido |
| H1/both | 6 | XAUUSD | costo de ruptura (bps por lado) | 226.8 | 30 | +196.8 | pasa |

No pasa: criterio 1, XAUUSD, sharpe (-0.07306); criterio 1, XAUUSD, calmar (-0.009105); criterio 2, XAUUSD, calmar de la vecina exigida (-0.01423); criterio 5, -, instrumentos que cumplen 1 a 3 (-1).

### H2/long

Centro: N=120, T=20, S=0.08. Grandes: **no pasa**.

| Variante | Crit | Instrumento | Comparacion | Valor | Umbral | Margen | Estado |
|---|---|---|---|---|---|---|---|
| H2/long | 1 | BTCUSDT | sharpe | 0.7241 | 1.097 | -0.3731 | no pasa |
| H2/long | 1 | BTCUSDT | calmar | 0.4823 | 0.9164 | -0.4341 | no pasa |
| H2/long | 1 | BTCUSDT | timing | 0.3533 | 0 | +0.3533 | pasa |
| H2/long | 1 | ETHUSDT | sharpe | 0.5759 | -0.2899 | +0.8658 | pasa |
| H2/long | 1 | ETHUSDT | calmar | 0.3954 | 0 | +0.3954 | pasa |
| H2/long | 1 | ETHUSDT | timing | 0.3702 | 0 | +0.3702 | pasa |
| H2/long | 1 | PAXGUSDT | sharpe | -1.729 | -0.05874 | -1.67 | no pasa |
| H2/long | 1 | PAXGUSDT | calmar | -0.6266 | 0 | -0.6266 | no pasa |
| H2/long | 1 | PAXGUSDT | timing | -0.2763 | 0 | -0.2763 | no pasa |
| H2/long | 2 | BTCUSDT | calmar de la vecina exigida | 0.4209 | 0.1206 | +0.3003 | pasa |
| H2/long | 2 | ETHUSDT | calmar de la vecina exigida | -0.09951 | 0.14 | -0.2395 | no pasa |
| H2/long | 2 | PAXGUSDT | calmar de la vecina exigida | -0.6769 | -0.1566 | -0.5202 | no pasa |
| H2/long | 3 | BTCUSDT | timing del centro | -0.008624 | 0 | -0.008624 | no pasa |
| H2/long | 3 | BTCUSDT | timing de la mediana | -0.008624 | 0 | -0.008624 | no pasa |
| H2/long | 3 | ETHUSDT | timing del centro | -0.2089 | 0 | -0.2089 | no pasa |
| H2/long | 3 | ETHUSDT | timing de la mediana | -0.2089 | 0 | -0.2089 | no pasa |
| H2/long | 3 | PAXGUSDT | timing del centro | -0.06912 | 0 | -0.06912 | no pasa |
| H2/long | 3 | PAXGUSDT | timing de la mediana | -0.06912 | 0 | -0.06912 | no pasa |
| H2/long | 4 | BTCUSDT | trades en descubrimiento | 78 | 30 | +48 | pasa |
| H2/long | 4 | BTCUSDT | trades en verificacion | 45 | 10 | +35 | pasa |
| H2/long | 4 | ETHUSDT | trades en descubrimiento | 49 | 30 | +19 | pasa |
| H2/long | 4 | ETHUSDT | trades en verificacion | 37 | 10 | +27 | pasa |
| H2/long | 4 | PAXGUSDT | trades en descubrimiento | 64 | 30 | +34 | pasa |
| H2/long | 4 | PAXGUSDT | trades en verificacion | 36 | 10 | +26 | pasa |
| H2/long | 5 | - | instrumentos que cumplen 1 a 3 | 0 | 2 | -2 | no pasa |
| H2/long | 6 | BTCUSDT | costo de ruptura (bps por lado) | 73.04 | 30 | +43.04 | pasa |
| H2/long | 6 | ETHUSDT | costo de ruptura (bps por lado) | 84.72 | 30 | +54.72 | pasa |
| H2/long | 6 | PAXGUSDT | costo de ruptura (bps por lado) | -7.699 | 30 | -37.7 | no pasa |

No pasa: criterio 1, BTCUSDT, sharpe (-0.3731); criterio 1, BTCUSDT, calmar (-0.4341); criterio 1, PAXGUSDT, sharpe (-1.67); criterio 1, PAXGUSDT, calmar (-0.6266); criterio 1, PAXGUSDT, timing (-0.2763); criterio 2, ETHUSDT, calmar de la vecina exigida (-0.2395); criterio 2, PAXGUSDT, calmar de la vecina exigida (-0.5202); criterio 3, BTCUSDT, timing del centro (-0.008624); criterio 3, BTCUSDT, timing de la mediana (-0.008624); criterio 3, ETHUSDT, timing del centro (-0.2089); criterio 3, ETHUSDT, timing de la mediana (-0.2089); criterio 3, PAXGUSDT, timing del centro (-0.06912); criterio 3, PAXGUSDT, timing de la mediana (-0.06912); criterio 5, -, instrumentos que cumplen 1 a 3 (-2); criterio 6, PAXGUSDT, costo de ruptura (bps por lado) (-37.7).

### H2/both

Centro: N=120, T=20, S=0.08. Grandes: **no pasa**.

| Variante | Crit | Instrumento | Comparacion | Valor | Umbral | Margen | Estado |
|---|---|---|---|---|---|---|---|
| H2/both | 1 | BTCUSDT | sharpe | 0.5046 | 1.097 | -0.5926 | no pasa |
| H2/both | 1 | BTCUSDT | calmar | 0.1956 | 0.9164 | -0.7208 | no pasa |
| H2/both | 1 | BTCUSDT | timing | 0.739 | 0 | +0.739 | pasa |
| H2/both | 1 | ETHUSDT | sharpe | 0.5489 | -0.2899 | +0.8388 | pasa |
| H2/both | 1 | ETHUSDT | calmar | 0.1811 | 0 | +0.1811 | pasa |
| H2/both | 1 | ETHUSDT | timing | 0.8811 | 0 | +0.8811 | pasa |
| H2/both | 1 | PAXGUSDT | sharpe | -1.959 | -0.05874 | -1.901 | no pasa |
| H2/both | 1 | PAXGUSDT | calmar | -0.6527 | 0 | -0.6527 | no pasa |
| H2/both | 1 | PAXGUSDT | timing | -0.438 | 0 | -0.438 | no pasa |
| H2/both | 2 | BTCUSDT | calmar de la vecina exigida | 0.1956 | 0.04223 | +0.1534 | pasa |
| H2/both | 2 | ETHUSDT | calmar de la vecina exigida | -0.1633 | 0.04527 | -0.2086 | no pasa |
| H2/both | 2 | PAXGUSDT | calmar de la vecina exigida | -0.6527 | -0.1632 | -0.4895 | no pasa |
| H2/both | 3 | BTCUSDT | timing del centro | -0.2049 | 0 | -0.2049 | no pasa |
| H2/both | 3 | BTCUSDT | timing de la mediana | -0.1773 | 0 | -0.1773 | no pasa |
| H2/both | 3 | ETHUSDT | timing del centro | -0.228 | 0 | -0.228 | no pasa |
| H2/both | 3 | ETHUSDT | timing de la mediana | -0.228 | 0 | -0.228 | no pasa |
| H2/both | 3 | PAXGUSDT | timing del centro | -0.124 | 0 | -0.124 | no pasa |
| H2/both | 3 | PAXGUSDT | timing de la mediana | -0.124 | 0 | -0.124 | no pasa |
| H2/both | 4 | BTCUSDT | trades en descubrimiento | 156 | 30 | +126 | pasa |
| H2/both | 4 | BTCUSDT | trades en verificacion | 92 | 10 | +82 | pasa |
| H2/both | 4 | ETHUSDT | trades en descubrimiento | 100 | 30 | +70 | pasa |
| H2/both | 4 | ETHUSDT | trades en verificacion | 73 | 10 | +63 | pasa |
| H2/both | 4 | PAXGUSDT | trades en descubrimiento | 125 | 30 | +95 | pasa |
| H2/both | 4 | PAXGUSDT | trades en verificacion | 73 | 10 | +63 | pasa |
| H2/both | 5 | - | instrumentos que cumplen 1 a 3 | 0 | 2 | -2 | no pasa |
| H2/both | 6 | BTCUSDT | costo de ruptura (bps por lado) | 40.54 | 30 | +10.54 | pasa |
| H2/both | 6 | ETHUSDT | costo de ruptura (bps por lado) | 52.61 | 30 | +22.61 | pasa |
| H2/both | 6 | PAXGUSDT | costo de ruptura (bps por lado) | -3.296 | 30 | -33.3 | no pasa |

No pasa: criterio 1, BTCUSDT, sharpe (-0.5926); criterio 1, BTCUSDT, calmar (-0.7208); criterio 1, PAXGUSDT, sharpe (-1.901); criterio 1, PAXGUSDT, calmar (-0.6527); criterio 1, PAXGUSDT, timing (-0.438); criterio 2, ETHUSDT, calmar de la vecina exigida (-0.2086); criterio 2, PAXGUSDT, calmar de la vecina exigida (-0.4895); criterio 3, BTCUSDT, timing del centro (-0.2049); criterio 3, BTCUSDT, timing de la mediana (-0.1773); criterio 3, ETHUSDT, timing del centro (-0.228); criterio 3, ETHUSDT, timing de la mediana (-0.228); criterio 3, PAXGUSDT, timing del centro (-0.124); criterio 3, PAXGUSDT, timing de la mediana (-0.124); criterio 5, -, instrumentos que cumplen 1 a 3 (-2); criterio 6, PAXGUSDT, costo de ruptura (bps por lado) (-33.3).

### H3/long

Centro: fsg=12-26-9, P=50. Grandes: **no pasa**.

| Variante | Crit | Instrumento | Comparacion | Valor | Umbral | Margen | Estado |
|---|---|---|---|---|---|---|---|
| H3/long | 1 | BTCUSDT | sharpe | 0.6946 | 1.318 | -0.6229 | no pasa |
| H3/long | 1 | BTCUSDT | calmar | 0.5902 | 1.201 | -0.6108 | no pasa |
| H3/long | 1 | BTCUSDT | timing | 0.2415 | 0 | +0.2415 | pasa |
| H3/long | 1 | ETHUSDT | sharpe | 0.6315 | 0.6574 | -0.02587 | no pasa |
| H3/long | 1 | ETHUSDT | calmar | 0.6672 | 0.4502 | +0.2171 | pasa |
| H3/long | 1 | ETHUSDT | timing | 0.1805 | 0 | +0.1805 | pasa |
| H3/long | 2 | BTCUSDT | calmar de la vecina exigida | 0.1479 | 0.1475 | +0.0003161 | pasa |
| H3/long | 2 | ETHUSDT | calmar de la vecina exigida | 0.3804 | 0.1761 | +0.2043 | pasa |
| H3/long | 3 | BTCUSDT | timing del centro | 0.03996 | 0 | +0.03996 | pasa |
| H3/long | 3 | BTCUSDT | timing de la mediana | 0.03996 | 0 | +0.03996 | pasa |
| H3/long | 3 | ETHUSDT | timing del centro | 0.0413 | 0 | +0.0413 | pasa |
| H3/long | 3 | ETHUSDT | timing de la mediana | 0.0413 | 0 | +0.0413 | pasa |
| H3/long | 4 | BTCUSDT | trades en descubrimiento | 101 | 60 | +41 | pasa |
| H3/long | 4 | BTCUSDT | trades en verificacion | 34 | 20 | +14 | pasa |
| H3/long | 4 | ETHUSDT | trades en descubrimiento | 67 | 60 | +7 | pasa |
| H3/long | 4 | ETHUSDT | trades en verificacion | 40 | 20 | +20 | pasa |
| H3/long | 5 | - | instrumentos que cumplen 1 a 3 | 0 | 2 | -2 | no pasa |
| H3/long | 6 | BTCUSDT | costo de ruptura (bps por lado) | 41.69 | 30 | +11.69 | pasa |
| H3/long | 6 | ETHUSDT | costo de ruptura (bps por lado) | 58.62 | 30 | +28.62 | pasa |

No pasa: criterio 1, BTCUSDT, sharpe (-0.6229); criterio 1, BTCUSDT, calmar (-0.6108); criterio 1, ETHUSDT, sharpe (-0.02587); criterio 5, -, instrumentos que cumplen 1 a 3 (-2).

### H3/both

Centro: fsg=24-52-18, P=50. Grandes: **no pasa**.

| Variante | Crit | Instrumento | Comparacion | Valor | Umbral | Margen | Estado |
|---|---|---|---|---|---|---|---|
| H3/both | 1 | BTCUSDT | sharpe | 0.3446 | 1.318 | -0.9729 | no pasa |
| H3/both | 1 | BTCUSDT | calmar | 0.1026 | 1.201 | -1.098 | no pasa |
| H3/both | 1 | BTCUSDT | timing | 0.2592 | 0 | +0.2592 | pasa |
| H3/both | 1 | ETHUSDT | sharpe | 0.8538 | 0.6574 | +0.1964 | pasa |
| H3/both | 1 | ETHUSDT | calmar | 0.9088 | 0.4502 | +0.4586 | pasa |
| H3/both | 1 | ETHUSDT | timing | 0.7373 | 0 | +0.7373 | pasa |
| H3/both | 2 | BTCUSDT | calmar de la vecina exigida | -0.2951 | 0.08894 | -0.384 | no pasa |
| H3/both | 2 | ETHUSDT | calmar de la vecina exigida | 0.007917 | 0.2503 | -0.2424 | no pasa |
| H3/both | 3 | BTCUSDT | timing del centro | -0.1902 | 0 | -0.1902 | no pasa |
| H3/both | 3 | BTCUSDT | timing de la mediana | -0.1576 | 0 | -0.1576 | no pasa |
| H3/both | 3 | ETHUSDT | timing del centro | -0.4303 | 0 | -0.4303 | no pasa |
| H3/both | 3 | ETHUSDT | timing de la mediana | -0.2904 | 0 | -0.2904 | no pasa |
| H3/both | 4 | BTCUSDT | trades en descubrimiento | 90 | 60 | +30 | pasa |
| H3/both | 4 | BTCUSDT | trades en verificacion | 38 | 20 | +18 | pasa |
| H3/both | 4 | ETHUSDT | trades en descubrimiento | 69 | 60 | +9 | pasa |
| H3/both | 4 | ETHUSDT | trades en verificacion | 43 | 20 | +23 | pasa |
| H3/both | 5 | - | instrumentos que cumplen 1 a 3 | 0 | 2 | -2 | no pasa |
| H3/both | 6 | BTCUSDT | costo de ruptura (bps por lado) | 51.91 | 30 | +21.91 | pasa |
| H3/both | 6 | ETHUSDT | costo de ruptura (bps por lado) | 85.7 | 30 | +55.7 | pasa |

No pasa: criterio 1, BTCUSDT, sharpe (-0.9729); criterio 1, BTCUSDT, calmar (-1.098); criterio 2, BTCUSDT, calmar de la vecina exigida (-0.384); criterio 2, ETHUSDT, calmar de la vecina exigida (-0.2424); criterio 3, BTCUSDT, timing del centro (-0.1902); criterio 3, BTCUSDT, timing de la mediana (-0.1576); criterio 3, ETHUSDT, timing del centro (-0.4303); criterio 3, ETHUSDT, timing de la mediana (-0.2904); criterio 5, -, instrumentos que cumplen 1 a 3 (-2).

### H4/long

Centro: R=14, O=35, S=0.05. Grandes: **no pasa**.

| Variante | Crit | Instrumento | Comparacion | Valor | Umbral | Margen | Estado |
|---|---|---|---|---|---|---|---|
| H4/long | 1 | BTCUSDT | sharpe | -1.068 | 1.012 | -2.08 | no pasa |
| H4/long | 1 | BTCUSDT | calmar | -0.4952 | 0.8557 | -1.351 | no pasa |
| H4/long | 1 | BTCUSDT | timing | -0.8218 | 0 | -0.8218 | no pasa |
| H4/long | 1 | ETHUSDT | sharpe | -1.156 | 0.8959 | -2.051 | no pasa |
| H4/long | 1 | ETHUSDT | calmar | -0.6184 | 0.718 | -1.336 | no pasa |
| H4/long | 1 | ETHUSDT | timing | -0.9316 | 0 | -0.9316 | no pasa |
| H4/long | 2 | BTCUSDT | calmar de la vecina exigida | -0.5221 | -0.1238 | -0.3983 | no pasa |
| H4/long | 2 | ETHUSDT | calmar de la vecina exigida | -0.6385 | -0.1456 | -0.4929 | no pasa |
| H4/long | 3 | BTCUSDT | timing del centro | -0.1845 | 0 | -0.1845 | no pasa |
| H4/long | 3 | BTCUSDT | timing de la mediana | -0.1538 | 0 | -0.1538 | no pasa |
| H4/long | 3 | ETHUSDT | timing del centro | 0.1935 | 0 | +0.1935 | pasa |
| H4/long | 3 | ETHUSDT | timing de la mediana | 0.1088 | 0 | +0.1088 | pasa |
| H4/long | 4 | BTCUSDT | trades en descubrimiento | 84 | 60 | +24 | pasa |
| H4/long | 4 | BTCUSDT | trades en verificacion | 31 | 20 | +11 | pasa |
| H4/long | 4 | ETHUSDT | trades en descubrimiento | 74 | 60 | +14 | pasa |
| H4/long | 4 | ETHUSDT | trades en verificacion | 44 | 20 | +24 | pasa |
| H4/long | 5 | - | instrumentos que cumplen 1 a 3 | 0 | 2 | -2 | no pasa |
| H4/long | 6 | BTCUSDT | costo de ruptura (bps por lado) | -26.15 | 30 | -56.15 | no pasa |
| H4/long | 6 | ETHUSDT | costo de ruptura (bps por lado) | -30.77 | 30 | -60.77 | no pasa |

No pasa: criterio 1, BTCUSDT, sharpe (-2.08); criterio 1, BTCUSDT, calmar (-1.351); criterio 1, BTCUSDT, timing (-0.8218); criterio 1, ETHUSDT, sharpe (-2.051); criterio 1, ETHUSDT, calmar (-1.336); criterio 1, ETHUSDT, timing (-0.9316); criterio 2, BTCUSDT, calmar de la vecina exigida (-0.3983); criterio 2, ETHUSDT, calmar de la vecina exigida (-0.4929); criterio 3, BTCUSDT, timing del centro (-0.1845); criterio 3, BTCUSDT, timing de la mediana (-0.1538); criterio 5, -, instrumentos que cumplen 1 a 3 (-2); criterio 6, BTCUSDT, costo de ruptura (bps por lado) (-56.15); criterio 6, ETHUSDT, costo de ruptura (bps por lado) (-60.77).

### H4/both

Centro: R=14, O=30, S=0.03. Grandes: **no pasa**.

| Variante | Crit | Instrumento | Comparacion | Valor | Umbral | Margen | Estado |
|---|---|---|---|---|---|---|---|
| H4/both | 1 | BTCUSDT | sharpe | -1.452 | 1.012 | -2.464 | no pasa |
| H4/both | 1 | BTCUSDT | calmar | -0.4806 | 0.8557 | -1.336 | no pasa |
| H4/both | 1 | BTCUSDT | timing | -0.7572 | 0 | -0.7572 | no pasa |
| H4/both | 1 | ETHUSDT | sharpe | -1.613 | 0.8959 | -2.509 | no pasa |
| H4/both | 1 | ETHUSDT | calmar | -0.602 | 0.718 | -1.32 | no pasa |
| H4/both | 1 | ETHUSDT | timing | -0.7178 | 0 | -0.7178 | no pasa |
| H4/both | 2 | BTCUSDT | calmar de la vecina exigida | -0.5469 | -0.1202 | -0.4267 | no pasa |
| H4/both | 2 | ETHUSDT | calmar de la vecina exigida | -0.7265 | -0.1505 | -0.5759 | no pasa |
| H4/both | 3 | BTCUSDT | timing del centro | -0.244 | 0 | -0.244 | no pasa |
| H4/both | 3 | BTCUSDT | timing de la mediana | -0.2555 | 0 | -0.2555 | no pasa |
| H4/both | 3 | ETHUSDT | timing del centro | -0.0456 | 0 | -0.0456 | no pasa |
| H4/both | 3 | ETHUSDT | timing de la mediana | -0.0456 | 0 | -0.0456 | no pasa |
| H4/both | 4 | BTCUSDT | trades en descubrimiento | 103 | 60 | +43 | pasa |
| H4/both | 4 | BTCUSDT | trades en verificacion | 46 | 20 | +26 | pasa |
| H4/both | 4 | ETHUSDT | trades en descubrimiento | 77 | 60 | +17 | pasa |
| H4/both | 4 | ETHUSDT | trades en verificacion | 60 | 20 | +40 | pasa |
| H4/both | 5 | - | instrumentos que cumplen 1 a 3 | 0 | 2 | -2 | no pasa |
| H4/both | 6 | BTCUSDT | costo de ruptura (bps por lado) | -22.54 | 30 | -52.54 | no pasa |
| H4/both | 6 | ETHUSDT | costo de ruptura (bps por lado) | -30.91 | 30 | -60.91 | no pasa |

No pasa: criterio 1, BTCUSDT, sharpe (-2.464); criterio 1, BTCUSDT, calmar (-1.336); criterio 1, BTCUSDT, timing (-0.7572); criterio 1, ETHUSDT, sharpe (-2.509); criterio 1, ETHUSDT, calmar (-1.32); criterio 1, ETHUSDT, timing (-0.7178); criterio 2, BTCUSDT, calmar de la vecina exigida (-0.4267); criterio 2, ETHUSDT, calmar de la vecina exigida (-0.5759); criterio 3, BTCUSDT, timing del centro (-0.244); criterio 3, BTCUSDT, timing de la mediana (-0.2555); criterio 3, ETHUSDT, timing del centro (-0.0456); criterio 3, ETHUSDT, timing de la mediana (-0.0456); criterio 5, -, instrumentos que cumplen 1 a 3 (-2); criterio 6, BTCUSDT, costo de ruptura (bps por lado) (-52.54); criterio 6, ETHUSDT, costo de ruptura (bps por lado) (-60.91).

### H5/long

Centro: B=40, K=3.0, S=0.03. Grandes: **no pasa**.

| Variante | Crit | Instrumento | Comparacion | Valor | Umbral | Margen | Estado |
|---|---|---|---|---|---|---|---|
| H5/long | 1 | BTCUSDT | sharpe | -1.546 | 1.116 | -2.663 | no pasa |
| H5/long | 1 | BTCUSDT | calmar | -0.5047 | 1.019 | -1.524 | no pasa |
| H5/long | 1 | BTCUSDT | timing | -1.012 | 0 | -1.012 | no pasa |
| H5/long | 1 | ETHUSDT | sharpe | -1.079 | 1.077 | -2.156 | no pasa |
| H5/long | 1 | ETHUSDT | calmar | -0.5182 | 0.9511 | -1.469 | no pasa |
| H5/long | 1 | ETHUSDT | timing | -0.6432 | 0 | -0.6432 | no pasa |
| H5/long | 2 | BTCUSDT | calmar de la vecina exigida | -0.5047 | -0.1289 | -0.3757 | no pasa |
| H5/long | 2 | ETHUSDT | calmar de la vecina exigida | -0.6113 | -0.1296 | -0.4817 | no pasa |
| H5/long | 3 | BTCUSDT | timing del centro | -0.4504 | 0 | -0.4504 | no pasa |
| H5/long | 3 | BTCUSDT | timing de la mediana | -0.4504 | 0 | -0.4504 | no pasa |
| H5/long | 3 | ETHUSDT | timing del centro | -0.3791 | 0 | -0.3791 | no pasa |
| H5/long | 3 | ETHUSDT | timing de la mediana | -0.3791 | 0 | -0.3791 | no pasa |
| H5/long | 4 | BTCUSDT | trades en descubrimiento | 134 | 60 | +74 | pasa |
| H5/long | 4 | BTCUSDT | trades en verificacion | 70 | 20 | +50 | pasa |
| H5/long | 4 | ETHUSDT | trades en descubrimiento | 96 | 60 | +36 | pasa |
| H5/long | 4 | ETHUSDT | trades en verificacion | 75 | 20 | +55 | pasa |
| H5/long | 5 | - | instrumentos que cumplen 1 a 3 | 0 | 2 | -2 | no pasa |
| H5/long | 6 | BTCUSDT | costo de ruptura (bps por lado) | -19.62 | 30 | -49.62 | no pasa |
| H5/long | 6 | ETHUSDT | costo de ruptura (bps por lado) | -13.64 | 30 | -43.64 | no pasa |

No pasa: criterio 1, BTCUSDT, sharpe (-2.663); criterio 1, BTCUSDT, calmar (-1.524); criterio 1, BTCUSDT, timing (-1.012); criterio 1, ETHUSDT, sharpe (-2.156); criterio 1, ETHUSDT, calmar (-1.469); criterio 1, ETHUSDT, timing (-0.6432); criterio 2, BTCUSDT, calmar de la vecina exigida (-0.3757); criterio 2, ETHUSDT, calmar de la vecina exigida (-0.4817); criterio 3, BTCUSDT, timing del centro (-0.4504); criterio 3, BTCUSDT, timing de la mediana (-0.4504); criterio 3, ETHUSDT, timing del centro (-0.3791); criterio 3, ETHUSDT, timing de la mediana (-0.3791); criterio 5, -, instrumentos que cumplen 1 a 3 (-2); criterio 6, BTCUSDT, costo de ruptura (bps por lado) (-49.62); criterio 6, ETHUSDT, costo de ruptura (bps por lado) (-43.64).

### H5/both

Centro: B=40, K=3.0, S=0.03. Grandes: **no pasa**.

| Variante | Crit | Instrumento | Comparacion | Valor | Umbral | Margen | Estado |
|---|---|---|---|---|---|---|---|
| H5/both | 1 | BTCUSDT | sharpe | -2.569 | 1.116 | -3.685 | no pasa |
| H5/both | 1 | BTCUSDT | calmar | -0.6543 | 1.019 | -1.673 | no pasa |
| H5/both | 1 | BTCUSDT | timing | -2.018 | 0 | -2.018 | no pasa |
| H5/both | 1 | ETHUSDT | sharpe | -2.055 | 1.077 | -3.132 | no pasa |
| H5/both | 1 | ETHUSDT | calmar | -0.6961 | 0.9511 | -1.647 | no pasa |
| H5/both | 1 | ETHUSDT | timing | -1.249 | 0 | -1.249 | no pasa |
| H5/both | 2 | BTCUSDT | calmar de la vecina exigida | -0.6574 | -0.1636 | -0.4938 | no pasa |
| H5/both | 2 | ETHUSDT | calmar de la vecina exigida | -0.7159 | -0.17 | -0.546 | no pasa |
| H5/both | 3 | BTCUSDT | timing del centro | -0.5521 | 0 | -0.5521 | no pasa |
| H5/both | 3 | BTCUSDT | timing de la mediana | -0.5521 | 0 | -0.5521 | no pasa |
| H5/both | 3 | ETHUSDT | timing del centro | -0.5193 | 0 | -0.5193 | no pasa |
| H5/both | 3 | ETHUSDT | timing de la mediana | -0.6755 | 0 | -0.6755 | no pasa |
| H5/both | 4 | BTCUSDT | trades en descubrimiento | 267 | 60 | +207 | pasa |
| H5/both | 4 | BTCUSDT | trades en verificacion | 153 | 20 | +133 | pasa |
| H5/both | 4 | ETHUSDT | trades en descubrimiento | 160 | 60 | +100 | pasa |
| H5/both | 4 | ETHUSDT | trades en verificacion | 150 | 20 | +130 | pasa |
| H5/both | 5 | - | instrumentos que cumplen 1 a 3 | 0 | 2 | -2 | no pasa |
| H5/both | 6 | BTCUSDT | costo de ruptura (bps por lado) | -24.56 | 30 | -54.56 | no pasa |
| H5/both | 6 | ETHUSDT | costo de ruptura (bps por lado) | -24.02 | 30 | -54.02 | no pasa |

No pasa: criterio 1, BTCUSDT, sharpe (-3.685); criterio 1, BTCUSDT, calmar (-1.673); criterio 1, BTCUSDT, timing (-2.018); criterio 1, ETHUSDT, sharpe (-3.132); criterio 1, ETHUSDT, calmar (-1.647); criterio 1, ETHUSDT, timing (-1.249); criterio 2, BTCUSDT, calmar de la vecina exigida (-0.4938); criterio 2, ETHUSDT, calmar de la vecina exigida (-0.546); criterio 3, BTCUSDT, timing del centro (-0.5521); criterio 3, BTCUSDT, timing de la mediana (-0.5521); criterio 3, ETHUSDT, timing del centro (-0.5193); criterio 3, ETHUSDT, timing de la mediana (-0.6755); criterio 5, -, instrumentos que cumplen 1 a 3 (-2); criterio 6, BTCUSDT, costo de ruptura (bps por lado) (-54.56); criterio 6, ETHUSDT, costo de ruptura (bps por lado) (-54.02).

### H6/long

Centro: R=450, L=1000. Grandes: **no pasa**.

| Variante | Crit | Instrumento | Comparacion | Valor | Umbral | Margen | Estado |
|---|---|---|---|---|---|---|---|
| H6/long | 1 | BTCUSDT | sharpe | 0.8879 | 1.068 | -0.1803 | no pasa |
| H6/long | 1 | BTCUSDT | calmar | 0.7476 | 0.8829 | -0.1354 | no pasa |
| H6/long | 1 | BTCUSDT | timing | 0.5204 | 0 | +0.5204 | pasa |
| H6/long | 1 | ETHUSDT | sharpe | 1.19 | 0.0338 | +1.156 | pasa |
| H6/long | 1 | ETHUSDT | calmar | 2.034 | 0 | +2.034 | pasa |
| H6/long | 1 | ETHUSDT | timing | 0.8612 | 0 | +0.8612 | pasa |
| H6/long | 2 | BTCUSDT | calmar de la vecina exigida | 0.2477 | 0.2188 | +0.02885 | pasa |
| H6/long | 2 | ETHUSDT | calmar de la vecina exigida | 1.465 | 0.5209 | +0.9436 | pasa |
| H6/long | 3 | BTCUSDT | timing del centro | 0.0408 | 0 | +0.0408 | pasa |
| H6/long | 3 | BTCUSDT | timing de la mediana | -0.01444 | 0 | -0.01444 | no pasa |
| H6/long | 3 | ETHUSDT | timing del centro | -0.1143 | 0 | -0.1143 | no pasa |
| H6/long | 3 | ETHUSDT | timing de la mediana | -0.17 | 0 | -0.17 | no pasa |
| H6/long | 4 | BTCUSDT | trades en descubrimiento | 60 | 30 | +30 | pasa |
| H6/long | 4 | BTCUSDT | trades en verificacion | 32 | 10 | +22 | pasa |
| H6/long | 4 | ETHUSDT | trades en descubrimiento | 47 | 30 | +17 | pasa |
| H6/long | 4 | ETHUSDT | trades en verificacion | 40 | 10 | +30 | pasa |
| H6/long | 5 | - | instrumentos que cumplen 1 a 3 | 0 | 2 | -2 | no pasa |
| H6/long | 6 | BTCUSDT | costo de ruptura (bps por lado) | 112.8 | 30 | +82.85 | pasa |
| H6/long | 6 | ETHUSDT | costo de ruptura (bps por lado) | 124.6 | 30 | +94.6 | pasa |

No pasa: criterio 1, BTCUSDT, sharpe (-0.1803); criterio 1, BTCUSDT, calmar (-0.1354); criterio 3, BTCUSDT, timing de la mediana (-0.01444); criterio 3, ETHUSDT, timing del centro (-0.1143); criterio 3, ETHUSDT, timing de la mediana (-0.17); criterio 5, -, instrumentos que cumplen 1 a 3 (-2).

### H6/both

Centro: R=450, L=1000. Grandes: **no pasa**.

| Variante | Crit | Instrumento | Comparacion | Valor | Umbral | Margen | Estado |
|---|---|---|---|---|---|---|---|
| H6/both | 1 | BTCUSDT | sharpe | 0.8302 | 1.068 | -0.238 | no pasa |
| H6/both | 1 | BTCUSDT | calmar | 0.626 | 0.8829 | -0.257 | no pasa |
| H6/both | 1 | BTCUSDT | timing | 1.215 | 0 | +1.215 | pasa |
| H6/both | 1 | ETHUSDT | sharpe | 1.094 | 0.0338 | +1.06 | pasa |
| H6/both | 1 | ETHUSDT | calmar | 1.858 | 0 | +1.858 | pasa |
| H6/both | 1 | ETHUSDT | timing | 1.535 | 0 | +1.535 | pasa |
| H6/both | 2 | BTCUSDT | calmar de la vecina exigida | 0.08668 | 0.2148 | -0.1282 | no pasa |
| H6/both | 2 | ETHUSDT | calmar de la vecina exigida | 0.2915 | 0.3112 | -0.01972 | no pasa |
| H6/both | 3 | BTCUSDT | timing del centro | -0.008159 | 0 | -0.008159 | no pasa |
| H6/both | 3 | BTCUSDT | timing de la mediana | -0.06015 | 0 | -0.06015 | no pasa |
| H6/both | 3 | ETHUSDT | timing del centro | -0.1069 | 0 | -0.1069 | no pasa |
| H6/both | 3 | ETHUSDT | timing de la mediana | -0.2288 | 0 | -0.2288 | no pasa |
| H6/both | 4 | BTCUSDT | trades en descubrimiento | 136 | 30 | +106 | pasa |
| H6/both | 4 | BTCUSDT | trades en verificacion | 74 | 10 | +64 | pasa |
| H6/both | 4 | ETHUSDT | trades en descubrimiento | 105 | 30 | +75 | pasa |
| H6/both | 4 | ETHUSDT | trades en verificacion | 83 | 10 | +73 | pasa |
| H6/both | 5 | - | instrumentos que cumplen 1 a 3 | 0 | 2 | -2 | no pasa |
| H6/both | 6 | BTCUSDT | costo de ruptura (bps por lado) | 66.83 | 30 | +36.83 | pasa |
| H6/both | 6 | ETHUSDT | costo de ruptura (bps por lado) | 68.43 | 30 | +38.43 | pasa |

No pasa: criterio 1, BTCUSDT, sharpe (-0.238); criterio 1, BTCUSDT, calmar (-0.257); criterio 2, BTCUSDT, calmar de la vecina exigida (-0.1282); criterio 2, ETHUSDT, calmar de la vecina exigida (-0.01972); criterio 3, BTCUSDT, timing del centro (-0.008159); criterio 3, BTCUSDT, timing de la mediana (-0.06015); criterio 3, ETHUSDT, timing del centro (-0.1069); criterio 3, ETHUSDT, timing de la mediana (-0.2288); criterio 5, -, instrumentos que cumplen 1 a 3 (-2).

### H7/long

Centro: F=1, S=100. Grandes: **no pasa**.

| Variante | Crit | Instrumento | Comparacion | Valor | Umbral | Margen | Estado |
|---|---|---|---|---|---|---|---|
| H7/long | 1 | BTCUSDT | sharpe | 0.577 | 1.048 | -0.4714 | no pasa |
| H7/long | 1 | BTCUSDT | calmar | 0.2868 | 0.8725 | -0.5857 | no pasa |
| H7/long | 1 | BTCUSDT | timing | 0.1671 | 0 | +0.1671 | pasa |
| H7/long | 1 | ETHUSDT | sharpe | 0.6161 | -0.6415 | +1.258 | pasa |
| H7/long | 1 | ETHUSDT | calmar | 0.3954 | 0 | +0.3954 | pasa |
| H7/long | 1 | ETHUSDT | timing | 0.4168 | 0 | +0.4168 | pasa |
| H7/long | 2 | BTCUSDT | calmar de la vecina exigida | 0.08267 | 0.05487 | +0.0278 | pasa |
| H7/long | 2 | ETHUSDT | calmar de la vecina exigida | 0.3944 | 0.0615 | +0.3329 | pasa |
| H7/long | 3 | BTCUSDT | timing del centro | 0.05352 | 0 | +0.05352 | pasa |
| H7/long | 3 | BTCUSDT | timing de la mediana | -0.03523 | 0 | -0.03523 | no pasa |
| H7/long | 3 | ETHUSDT | timing del centro | -0.08091 | 0 | -0.08091 | no pasa |
| H7/long | 3 | ETHUSDT | timing de la mediana | -0.1141 | 0 | -0.1141 | no pasa |
| H7/long | 4 | BTCUSDT | trades en descubrimiento | 100 | 30 | +70 | pasa |
| H7/long | 4 | BTCUSDT | trades en verificacion | 56 | 10 | +46 | pasa |
| H7/long | 4 | ETHUSDT | trades en descubrimiento | 71 | 30 | +41 | pasa |
| H7/long | 4 | ETHUSDT | trades en verificacion | 58 | 10 | +48 | pasa |
| H7/long | 5 | - | instrumentos que cumplen 1 a 3 | 0 | 2 | -2 | no pasa |
| H7/long | 6 | BTCUSDT | costo de ruptura (bps por lado) | 50.25 | 30 | +20.25 | pasa |
| H7/long | 6 | ETHUSDT | costo de ruptura (bps por lado) | 46.02 | 30 | +16.02 | pasa |

No pasa: criterio 1, BTCUSDT, sharpe (-0.4714); criterio 1, BTCUSDT, calmar (-0.5857); criterio 3, BTCUSDT, timing de la mediana (-0.03523); criterio 3, ETHUSDT, timing del centro (-0.08091); criterio 3, ETHUSDT, timing de la mediana (-0.1141); criterio 5, -, instrumentos que cumplen 1 a 3 (-2).

### H7/both

Centro: F=20, S=100. Grandes: **no pasa**.

| Variante | Crit | Instrumento | Comparacion | Valor | Umbral | Margen | Estado |
|---|---|---|---|---|---|---|---|
| H7/both | 1 | BTCUSDT | sharpe | 0.5414 | 1.048 | -0.507 | no pasa |
| H7/both | 1 | BTCUSDT | calmar | 0.2597 | 0.8725 | -0.6128 | no pasa |
| H7/both | 1 | BTCUSDT | timing | 0.8231 | 0 | +0.8231 | pasa |
| H7/both | 1 | ETHUSDT | sharpe | 0.822 | -0.6415 | +1.463 | pasa |
| H7/both | 1 | ETHUSDT | calmar | 0.7547 | 0 | +0.7547 | pasa |
| H7/both | 1 | ETHUSDT | timing | 1.228 | 0 | +1.228 | pasa |
| H7/both | 2 | BTCUSDT | calmar de la vecina exigida | -0.1118 | 0.108 | -0.2199 | no pasa |
| H7/both | 2 | ETHUSDT | calmar de la vecina exigida | -0.0724 | 0.5974 | -0.6698 | no pasa |
| H7/both | 3 | BTCUSDT | timing del centro | 0.02106 | 0 | +0.02106 | pasa |
| H7/both | 3 | BTCUSDT | timing de la mediana | 0.02048 | 0 | +0.02048 | pasa |
| H7/both | 3 | ETHUSDT | timing del centro | -0.3211 | 0 | -0.3211 | no pasa |
| H7/both | 3 | ETHUSDT | timing de la mediana | -0.2751 | 0 | -0.2751 | no pasa |
| H7/both | 4 | BTCUSDT | trades en descubrimiento | 57 | 30 | +27 | pasa |
| H7/both | 4 | BTCUSDT | trades en verificacion | 26 | 10 | +16 | pasa |
| H7/both | 4 | ETHUSDT | trades en descubrimiento | 30 | 30 | +0 | pasa |
| H7/both | 4 | ETHUSDT | trades en verificacion | 32 | 10 | +22 | pasa |
| H7/both | 5 | - | instrumentos que cumplen 1 a 3 | 0 | 2 | -2 | no pasa |
| H7/both | 6 | BTCUSDT | costo de ruptura (bps por lado) | 93.01 | 30 | +63.01 | pasa |
| H7/both | 6 | ETHUSDT | costo de ruptura (bps por lado) | 304.6 | 30 | +274.6 | pasa |

No pasa: criterio 1, BTCUSDT, sharpe (-0.507); criterio 1, BTCUSDT, calmar (-0.6128); criterio 2, BTCUSDT, calmar de la vecina exigida (-0.2199); criterio 2, ETHUSDT, calmar de la vecina exigida (-0.6698); criterio 3, ETHUSDT, timing del centro (-0.3211); criterio 3, ETHUSDT, timing de la mediana (-0.2751); criterio 5, -, instrumentos que cumplen 1 a 3 (-2).

### Umbrales usados

| Umbral | Valor |
|---|---|
| plateau_fraction (criterio 2) | 0.25 |
| min_trades en descubrimiento (criterio 4) | {"H1": 30, "H2": 30, "H3": 60, "H4": 60, "H5": 60, "H6": 30, "H7": 30} |
| min_trades en verificacion (criterio 4) | {"H1": 10, "H2": 10, "H3": 20, "H4": 20, "H5": 20, "H6": 10, "H7": 10} |
| min_side_trades (lado no medible) | 10 |
| min_instruments (criterio 5) | 2 |
| min_breakeven_cost (criterio 6, por lado) | 0.003 |
| crossval_series_fraction / crossval_min_series | 0.6 / 8 |
| crossval_votes_fraction / crossval_min_votes | 0.6 / 5 |
| min_trades_small (chicas) | {"H1": 20, "H2": 20, "H3": 30, "H4": 30, "H5": 30, "H6": 20, "H7": 20} |
| costo por lado (fee + slippage) | 0.001 + 0.0005 |
| costo de sensibilidad | 0.002 + 0.001 |

Commits que tocaron `config/research/exploratorio.yaml` (si hay mas de uno, se cambiaron umbrales en el paso 11c o despues; los cambios del 11c se commitean antes del paso 12):

```
16b0bf3 2026-10-08 research: ventanas de SOL y XRP en el pre-registro (paso 10, segundo commit)
ff1dd4a 2026-10-08 research: familia H7 en el pre-registro, cruce de medias en cripto en 4h (paso 10d)
2ae4d13 2026-10-08 research: familia H6 en el pre-registro, tendencia con dos medias en 1h (paso 10c)
192e664 2026-10-08 research: umbrales confirmados, meseta a un cuarto (paso 11c)
0fa197a 2026-10-08 research: validacion cruzada de H1 desde la barra del warmup, sin fechas a mano (paso 10b)
3c761fd 2026-10-07 research: pre-registro del exploratorio, sin las ventanas de SOL y XRP (paso 10)
```

Que decia la calibracion sintetica para esos umbrales: `docs/research/exploratorio/CALIBRACION.md`.

## 3. Que se corrio

Registro: 1784 lineas, hash encadenado verificado; hash de la ultima linea `13c0537678eadc557f2373d67073b6cbc4a30492a87054fc11f15f2bf48408b3`.

| Etapa | Corridas | Commits del runner |
|---|---|---|
| benchmark | 213 | a952515f4, f233960be |
| descubrimiento | 510 | d1d39b72f |
| verificacion | 128 | f233960be |
| sensibilidad | 28 | f233960be |
| crossval | 13 | 6dad22a35 |

Pre-registro y sello (ultimo commit que toco cada archivo):

| Archivo | Commit |
|---|---|
| `docs/research/EXPLORATORIO_DISENO.md` | 457066e 2026-10-08 docs: pasos 15b y 15c, una chica sin ventana operable es "no medible" |
| `config/research/holdout.yaml` | a18c106 2026-10-07 research: sello del holdout (paso 1) |
| `config/research/exploratorio.yaml` | 16b0bf3 2026-10-08 research: ventanas de SOL y XRP en el pre-registro (paso 10, segundo commit) |
| `docs/research/exploratorio/CALIBRACION.md` | 70eb604 2026-10-08 scripts: calibracion sintetica de los umbrales (paso 11c) |
| `docs/research/exploratorio/centros.json` | f233960 2026-10-08 research: paso 14a, centros de las siete familias en sus dos variantes |

N que pasa a la Fase 6 (F6.4): celdas unicas (familia, variante y parametros) y corridas (celda por instrumento); cuentan descubrimiento, verificacion, chicas y validacion cruzada, en las dos variantes. No cuentan benchmarks, sensibilidad ni recalculos sin funding.

| Familia | Variante | Celdas unicas | Corridas |
|---|---|---|---|
| H1 | long | 12 | 29 |
| H1 | both | 12 | 16 |
| H1 | las dos | 24 | 45 |
| H2 | long | 27 | 96 |
| H2 | both | 27 | 96 |
| H2 | las dos | 54 | 192 |
| H3 | long | 9 | 28 |
| H3 | both | 9 | 26 |
| H3 | las dos | 18 | 54 |
| H4 | long | 27 | 64 |
| H4 | both | 27 | 64 |
| H4 | las dos | 54 | 128 |
| H5 | long | 27 | 64 |
| H5 | both | 27 | 64 |
| H5 | las dos | 54 | 128 |
| H6 | long | 9 | 26 |
| H6 | both | 9 | 26 |
| H6 | las dos | 18 | 52 |
| H7 | long | 9 | 26 |
| H7 | both | 9 | 26 |
| H7 | las dos | 18 | 52 |
| total | las dos | 240 | 651 |

Corridas que cuentan, por etapa: descubrimiento: 510, verificacion: 128, chicas: 0, crossval: 13.

Corridas anuladas (con motivo; una repeticion tras un arreglo no suma celda y se cuenta aparte):

Ninguna.

Desvios del pre-registro, con fecha (no cuentan como resultado): el registro no los guarda; los escribe el PM a mano en este punto. **Lo que sigue hasta la seccion 4 esta escrito a mano por el PM el 2026-10-09; volver a correr `report.py reporte` lo pisa.**

- **2026-10-09, como se corrio.** El plan pedia frenar despues de cada paso (12 a 16). Santi pidio seguir de corrido hasta que hubiera algo que reportar: 12, 13, 14a y 14b corrieron uno detras del otro, sin revision suya entre medio. El orden que protege el resultado se respeto y esta en git: los centros se commitearon (`f233960`) antes de correr la verificacion, y la lista de variantes que siguen a la validacion cruzada (`6dad22a`) antes de correrla. Ninguna corrida se repitio ni se anulo.
- **2026-10-09, tablero provisorio.** Despues del paso 14b el PM genero un reporte provisorio fuera del repo y se lo mostro a Santi antes de la validacion cruzada. No se decidio nada con el: la lista del paso 15 sale de `report.py aprobadas`, que aplica `decision.py` al mismo registro.
- **2026-10-09, la base cambio entre el paso 14a y el 14b.** Santi pidio correr `python -m sr_aurum.data sync --completar-mensuales` (paso 2c): completo 2022-02-26 a 28 y 2022-04-01 a 02 en SOLUSDT y XRPUSDT perp (7.200 velas de 1m cada uno, con checksum). Ninguna corrida de este registro lee esas series ni esas fechas; las velas que si leen no cambiaron. El reporte de huecos no muestra ninguno sin explicar anterior al corte.
- **2026-10-09, pasos 15b y 15c, con el resultado a la vista** (contrato en `457066e`, codigo en `a37259e` y `957b7dc`). Las chicas de H1 "solo largo" no se pueden correr: el warmup del centro (1.600 velas diarias) cae despues del corte en SOL y en XRP, el "0 dias" que la tabla de 1.3 del plan ya traia para S=200. El reporte la dejaba "pendiente"; por decision de Santi figura "no medible", que es lo que dice la seccion 5 para una chica sin el minimo de trades. Cambia la prioridad de H1 de "pendiente" a "media"; no cambia la conclusion ni ningun numero. El 15c es cosmetico (el margen del criterio 6 en bps en la linea "No pasa"). No se toco `exploratorio.yaml`, `holdout.yaml` ni ningun umbral.
- **Chicas: cero corridas.** No hay `aprobadas_chicas.json`: la unica variante que paso no tiene ventana operable en ninguna chica.
- **D4** (la validacion cruzada contando velas en vez de fechas a mano, paso 10b): Santi la dejo como estaba. Con el centro S=200 el runner opero cada serie desde su vela numero 1.600.

## 4. Declaraciones

- **float.** El motor y las metricas usan `float`: no hay dinero ni ledger, tampoco para el funding (que la Fase 4 aplica con `Decimal`). No se hereda a la Fase 3.
- **Costos.** 0.10% de fee + 0.05% de slippage = 15 bps por lado en todo, con un solo modo de fill (el deslizamiento del stop va dentro de los 5 bps); sensibilidad a 30 bps. Es pesimista para el perpetuo (su taker es mas barato).
- **Caja a 0% y Sharpe sin tasa.** La plata fuera de posicion rinde 0%; el Sharpe no resta ninguna tasa (A7). Las letras (`DTB3`) son informativas, tasa de descuento bancario y no rendimiento.
- **Dos variantes por familia son dos intentos** (A9). El N cuenta las dos; la chance de un falso pase sube y no se compensa con umbrales mas duros.
- **Largo en perpetuo con funding.** Paga un funding que en spot no existe y puede dar NO-GO a una regla viable en spot. El "sin funding" (bloque `long_sin_funding`) es una aproximacion de "lo mismo en spot", no un backtest en spot: el precio del perpetuo no es el del spot, la comision real es otra y el spot tiene huecos.
- **Funding en el borde.** `t_in <= evento < t_out` le da el evento de la hora exacta a la posicion que abre; en el exchange lo paga la que estaba abierta en ese instante (la que cierra). Misma cantidad de eventos por trade, distinto evento: tipicamente 1 bp contra 30 bps de ida y vuelta.
- **Stop fechado al cierre de la vela.** Exacto mientras el funding sea cada 8 h y la vela base de 1h o 4h. SOL tiene 75 eventos pre-corte mas de los que dan tres por dia: hubo un tramo con otro intervalo.
- **Gate 50/50.** Va en spot y no paga funding, contra una estrategia en perpetuo que si: conservador.
- **Verificacion y chicas arrancan afuera.** Una regla lenta pierde la tendencia que ya venia.
- **Oro.** XAUUSD y PAXG van sin funding (no existe antes del corte), con el costo de PAXG y el premio de PAXG contra el oro sin modelar. El corto de oro no era operable antes de 2025-03-27: un pase de H2 sostenido por PAXG en "largo y corto" incluye un corto que no era operable y no tiene funding.
- **XAUUSD, dias planos.** De 13.852 filas hasta el corte, 326 son planas (O=H=L=C): 321 entre 1969 y 1974 (41, 134, 75, 42, 21 y 8 por año, hasta el 53% de 1970) y 5 sueltas entre 1995 y 2002 (seccion 10, paso 1c). Hasta 1974 inclusive, en los dias planos la "apertura siguiente" en el oro es el cierre siguiente. Las ventanas de H1 empiezan en 1975-10-07: esos 321 dias quedan antes del inicio evaluable; las 5 sueltas caen dentro.
- **Series de FRED.** Solo traen cierre (O=H=L=C): la "apertura siguiente" es el cierre del dia siguiente (un dia de demora, sin look-ahead). En ellas el stop de liquidacion del corto siempre llena con gap.
- **Chicas.** La suma del exceso de timing la domina SOL, por su volatilidad.
- **Apalancamiento.** No se probo (A10); queda para la Fase 6, igual que el take profit.
- **Benchmarks.** S&P 500 sin dividendos (subestima algo mas de 1% anual); `CPIAUCSL` llega revisado; el 50/50 alinea BTC con etiqueta D y oro disponible en D+1; la cripto equiponderada usa las series que existan en cada fecha.
- **Trades `end`.** Entran al equity y no a las metricas por operacion.
- **Huecos.** `on_gap="allow"` en PAXG spot y en las series diarias de spot; la vela incompleta se trata como normal. En las corridas medidas: 604 velas con `n_base` incompleto y 337 trades a menos de 3 velas de un hueco.
- **Series excluidas.** DOGE (A4), la variante "solo corto" y WTI (precio negativo de 2020) de la validacion cruzada.
- **Equity en cero y liquidaciones.** Corridas que terminaron con el equity en cero: 0. Trades cerrados por liquidacion (`liq`) en las corridas medidas: 0.
- **Exposicion conocida (`known_exposure` y `known_exposure_docs` de `holdout.yaml`, con su motivo alli).** 11 entradas posteriores al corte que ya estan en git: `tests/fixtures/binance/BTCUSDT-1h-reference.csv`, `tests/fixtures/binance/BTCUSDT-1m-slice.csv`, `tests/fixtures/binance/BTCUSDT-1h-slice.csv`, `tests/fixtures/binance/BTCUSDT-4h-slice.csv`, `tests/fixtures/binance/BTCUSDT-1d-slice.csv`, `tests/fixtures/binance/warmup-spot-XRPUSDT-1d-2025-01-12.csv`, `tests/fixtures/binance/warmup-spot-PAXGUSDT-1h-2024-04-13.csv`, `tests/fixtures/binance/warmup-spot-PAXGUSDT-1h-2025-10-17.csv`, `tests/fixtures/reference/btcusdt_1h`, `docs/research/RESULTADO_PAXG.md`, `docs/research/REFERENCIA_INDICADORES.md`.
- **Holdout.** El holdout que queda es un solo regimen.

## 5. Por familia

### H1/long

Centro: F=10, S=200.

**Superficie** (Calmar de descubrimiento por celda e instrumento; `C` centro, `v` vecina que cuenta, `i` vecina de un eje inerte, que no cuenta; entre parentesis, trades / stops / liquidaciones).

| Celda | XAUUSD |
|---|---|
| F=1, S=50 | -0.001678 (336/0) |
| F=1, S=100 | 0.02403 (228/0) |
| F=1, S=150 | 0.03409 (173/0) |
| F=1, S=200 | 0.05331 v (149/0) |
| F=10, S=50 | 0.05037 (108/0) |
| F=10, S=100 | 0.05845 (74/0) |
| F=10, S=150 | 0.0596 v (58/0) |
| F=10, S=200 | 0.1087 C (42/0) |
| F=20, S=50 | 0.05909 (83/0) |
| F=20, S=100 | 0.06763 (49/0) |
| F=20, S=150 | 0.07653 (38/0) |
| F=20, S=200 | 0.1125 v (28/0) |

**Ejes** (dispersion: minimo y maximo del Calmar a lo largo del eje con el resto en el centro; eje inerte: toda vecina da la misma lista de trades; trades compartidos: fraccion que comparte el centro con cada vecina del eje, `shared_trades_fraction`).

| Eje | Instrumento | Calmar min a max | Inerte | Trades compartidos |
|---|---|---|---|---|
| F | XAUUSD | 0.05331 a 0.1125 | no | 0.02 / 0.01 |
| S | XAUUSD | 0.05037 a 0.1087 | no | 0.02 |

**Set completo del centro, descubrimiento, XAUUSD** (a exposicion 1, con costos y funding; "CAGR real" es el CAGR deflactado con `CPIAUCSL`; "-" donde el registro no lo trae).

| Fila | CAGR | CAGR real | Max DD | DD adverso | Calmar | Sharpe | Plano (dias) | Exceso timing | n | Expectativa | PF | Acierto | Payoff | Racha perdidas | Funding |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| total | 0.06084 | 0.0172 | 0.5598 | 0.5611 | 0.1087 | 0.4305 | 1.015e+04 | 0.9901 | 42 | 0.08744 | 5.571 | 0.2619 | 15.7 | 11 | 0 |
| long | - | - | - | - | - | - | - | 0.9901 | 42 | 0.08744 | 5.571 | 0.2619 | 15.7 | 11 | 0 |
| long_sin_funding | 0.06084 | 0.0172 | 0.5598 | - | 0.1087 | 0.4305 | 1.015e+04 | 0.9901 | 42 | 0.08744 | 5.571 | 0.2619 | 15.7 | 11 | 0 |
| bench: 50_50 | - | - | - | - | - | - | - | - | - | - | - | - | - | - | - |
| bench: bh_oro (gate) | 0.05499 | 0.01159 | 0.7227 | - | 0.07609 | 0.3617 | 1.017e+04 | - | - | - | - | - | - | - | - |
| bench: bh_btc | - | - | - | - | - | - | - | - | - | - | - | - | - | - | - |
| bench: cripto_eq | - | - | - | - | - | - | - | - | - | - | - | - | - | - | - |
| bench: sp500 | - | - | - | - | - | - | - | - | - | - | - | - | - | - | - |
| bench: letras | 0.06197 | 0.01829 | 0 | - | +inf | 18.58 | 5 | - | - | - | - | - | - | - | - |
| bench: trivial | - | - | - | - | - | - | - | - | - | - | - | - | - | - | - |

**Set completo del centro, verificacion, XAUUSD** (a exposicion 1, con costos y funding; "CAGR real" es el CAGR deflactado con `CPIAUCSL`; "-" donde el registro no lo trae).

| Fila | CAGR | CAGR real | Max DD | DD adverso | Calmar | Sharpe | Plano (dias) | Exceso timing | n | Expectativa | PF | Acierto | Payoff | Racha perdidas | Funding |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| total | 0.03753 | 0.01286 | 0.3415 | 0.3422 | 0.1099 | 0.3513 | 3248 | 0.08787 | 26 | 0.03513 | 2.825 | 0.1538 | 15.54 | 8 | 0 |
| long | - | - | - | - | - | - | - | 0.08787 | 26 | 0.03513 | 2.825 | 0.1538 | 15.54 | 8 | 0 |
| long_sin_funding | 0.03753 | 0.01286 | 0.3415 | - | 0.1099 | 0.3513 | 3248 | 0.08787 | 26 | 0.03513 | 2.825 | 0.1538 | 15.54 | 8 | 0 |
| bench: 50_50 | - | - | - | - | - | - | - | - | - | - | - | - | - | - | - |
| bench: bh_oro (gate) | 0.05535 | 0.03027 | 0.4469 | - | 0.1238 | 0.3959 | 3245 | - | - | - | - | - | - | - | - |
| bench: bh_btc | - | - | - | - | - | - | - | - | - | - | - | - | - | - | - |
| bench: cripto_eq | - | - | - | - | - | - | - | - | - | - | - | - | - | - | - |
| bench: sp500 | - | - | - | - | - | - | - | - | - | - | - | - | - | - | - |
| bench: letras | 0.008709 | -0.01526 | 2.5e-06 | - | 3484 | 8.56 | 28 | - | - | - | - | - | - | - | - |
| bench: trivial | - | - | - | - | - | - | - | - | - | - | - | - | - | - | - |

**Funding por lado, y el lado comprado con y sin funding** (misma lista de trades).

| Etapa | Instrumento | Bloque | Funding pagado (fraccion) | Expectativa | Exceso timing |
|---|---|---|---|---|---|
| descubrimiento | XAUUSD | long | 0 | 0.08744 | 0.9901 |
| descubrimiento | XAUUSD | long_sin_funding | 0 | 0.08744 | 0.9901 |
| verificacion | XAUUSD | long | 0 | 0.03513 | 0.08787 |
| verificacion | XAUUSD | long_sin_funding | 0 | 0.03513 | 0.08787 |

**CAGR al DD objetivo** (20% y 33%; exposicion, CAGR y DD que se alcanzan; `reached` si llega).

| Etapa | Instrumento | Bloque | DD objetivo | Exposicion | CAGR | Max DD | Alcanza |
|---|---|---|---|---|---|---|---|
| descubrimiento | XAUUSD | total | 20% | 0.09219 | 0.01016 | 0.201 | si |
| descubrimiento | XAUUSD | total | 33% | 0.2313 | 0.02219 | 0.3302 | si |
| descubrimiento | XAUUSD | long_sin_funding | 20% | 0.09219 | 0.01016 | 0.201 | si |
| descubrimiento | XAUUSD | long_sin_funding | 33% | 0.2313 | 0.02219 | 0.3302 | si |
| verificacion | XAUUSD | total | 20% | 0.4625 | 0.02155 | 0.2 | si |
| verificacion | XAUUSD | total | 33% | 0.9469 | 0.03626 | 0.3297 | si |
| verificacion | XAUUSD | long_sin_funding | 20% | 0.4625 | 0.02155 | 0.2 | si |
| verificacion | XAUUSD | long_sin_funding | 33% | 0.9469 | 0.03626 | 0.3297 | si |

**Perfil del trade** (sin los `end`; solo precio).

| Etapa | Instrumento | Bloque | bars_median | bars_p90 | hours_median | hours_p90 | mae_median | mae_max | mfe_median | mfe_max |
|---|---|---|---|---|---|---|---|---|---|---|
| descubrimiento | XAUUSD | total | 42 | 367.7 | 1008 | 8825 | 0.02165 | 0.1102 | 0.03027 | 5.836 |
| descubrimiento | XAUUSD | long | 42 | 367.7 | 1008 | 8825 | 0.02165 | 0.1102 | 0.03027 | 5.836 |
| verificacion | XAUUSD | total | 29 | 257.5 | 696 | 6180 | 0.02474 | 0.06059 | 0.04046 | 1.287 |
| verificacion | XAUUSD | long | 29 | 257.5 | 696 | 6180 | 0.02474 | 0.06059 | 0.04046 | 1.287 |

**Costo de ruptura y sensibilidad de costo** (descubrimiento; costo de ruptura por lado, en bps).

| Instrumento | Fila | Ruptura (bps) | Ruptura log (bps) | CAGR | CAGR real | Calmar | Sharpe | Exceso timing | Expectativa |
|---|---|---|---|---|---|---|---|---|---|
| XAUUSD | ruptura | 424.8 | 206.5 | - | - | - | - | - | - |
| XAUUSD | sensibilidad {"fee_pct": 0.002, "slippage_pct": 0.001, "per_side": 0.003} | - | - | 0.05658 | 0.01312 | 0.0939 | 0.4069 | 0.8608 | 0.08417 |

**Huecos y reentradas** (velas incompletas, trades a menos de 3 velas de un hueco, conflictos, equity en cero).

| Etapa | Instrumento | Velas incompletas | Trades junto a hueco | Eventos de funding | Conflictos | Equity en cero en |
|---|---|---|---|---|---|---|
| descubrimiento | XAUUSD | - | - | 0 | 0 | - |
| verificacion | XAUUSD | - | - | 0 | 0 | - |

Criterio 5, par que lo sostuvo: XAUUSD.

### H1/both

Centro: F=10, S=200.

**Superficie** (Calmar de descubrimiento por celda e instrumento; `C` centro, `v` vecina que cuenta, `i` vecina de un eje inerte, que no cuenta; entre parentesis, trades / stops / liquidaciones).

| Celda | XAUUSD |
|---|---|
| F=1, S=50 | -0.06453 (672/0) |
| F=1, S=100 | -0.0211 (456/0) |
| F=1, S=150 | -0.01217 (346/0) |
| F=1, S=200 | 0.01365 v (298/0) |
| F=10, S=50 | 0.01395 (216/0) |
| F=10, S=100 | 0.01245 (148/0) |
| F=10, S=150 | 0.02245 v (116/0) |
| F=10, S=200 | 0.1115 C (84/0) |
| F=20, S=50 | 0.006082 (166/0) |
| F=20, S=100 | 0.02635 (98/0) |
| F=20, S=150 | 0.05088 (76/0) |
| F=20, S=200 | 0.1165 v (56/0) |

**Ejes** (dispersion: minimo y maximo del Calmar a lo largo del eje con el resto en el centro; eje inerte: toda vecina da la misma lista de trades; trades compartidos: fraccion que comparte el centro con cada vecina del eje, `shared_trades_fraction`).

| Eje | Instrumento | Calmar min a max | Inerte | Trades compartidos |
|---|---|---|---|---|
| F | XAUUSD | 0.01365 a 0.1165 | no | 0.01 / 0.01 |
| S | XAUUSD | 0.01245 a 0.1115 | no | 0.01 |

**Set completo del centro, descubrimiento, XAUUSD** (a exposicion 1, con costos y funding; "CAGR real" es el CAGR deflactado con `CPIAUCSL`; "-" donde el registro no lo trae).

| Fila | CAGR | CAGR real | Max DD | DD adverso | Calmar | Sharpe | Plano (dias) | Exceso timing | n | Expectativa | PF | Acierto | Payoff | Racha perdidas | Funding |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| total | 0.05768 | 0.01417 | 0.5172 | 0.5186 | 0.1115 | 0.3898 | 6378 | 2.223 | 84 | 0.04374 | 3.107 | 0.25 | 9.322 | 7 | 0 |
| long | - | - | - | - | - | - | - | 0.9901 | 42 | 0.08744 | 5.571 | 0.2619 | 15.7 | 11 | 0 |
| short | - | - | - | - | - | - | - | 1.233 | 42 | 4.218e-05 | 1.002 | 0.2381 | 3.206 | 11 | 0 |
| long_sin_funding | - | - | - | - | - | - | - | 0.9901 | 42 | 0.08744 | 5.571 | 0.2619 | 15.7 | 11 | 0 |
| bench: 50_50 | - | - | - | - | - | - | - | - | - | - | - | - | - | - | - |
| bench: bh_oro (gate) | 0.05499 | 0.01159 | 0.7227 | - | 0.07609 | 0.3617 | 1.017e+04 | - | - | - | - | - | - | - | - |
| bench: bh_btc | - | - | - | - | - | - | - | - | - | - | - | - | - | - | - |
| bench: cripto_eq | - | - | - | - | - | - | - | - | - | - | - | - | - | - | - |
| bench: sp500 | - | - | - | - | - | - | - | - | - | - | - | - | - | - | - |
| bench: letras | 0.06197 | 0.01829 | 0 | - | +inf | 18.58 | 5 | - | - | - | - | - | - | - | - |
| bench: trivial | - | - | - | - | - | - | - | - | - | - | - | - | - | - | - |

**Set completo del centro, verificacion, XAUUSD** (a exposicion 1, con costos y funding; "CAGR real" es el CAGR deflactado con `CPIAUCSL`; "-" donde el registro no lo trae).

| Fila | CAGR | CAGR real | Max DD | DD adverso | Calmar | Sharpe | Plano (dias) | Exceso timing | n | Expectativa | PF | Acierto | Payoff | Racha perdidas | Funding |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| total | 0.0183 | -0.005903 | 0.3906 | 0.393 | 0.04685 | 0.192 | 3256 | 0.2791 | 52 | 0.01227 | 1.614 | 0.1731 | 7.712 | 12 | 0 |
| long | - | - | - | - | - | - | - | 0.08787 | 26 | 0.03513 | 2.825 | 0.1538 | 15.54 | 8 | 0 |
| short | - | - | - | - | - | - | - | 0.1912 | 26 | -0.01059 | 0.4891 | 0.1923 | 2.054 | 7 | 0 |
| long_sin_funding | - | - | - | - | - | - | - | 0.08787 | 26 | 0.03513 | 2.825 | 0.1538 | 15.54 | 8 | 0 |
| bench: 50_50 | - | - | - | - | - | - | - | - | - | - | - | - | - | - | - |
| bench: bh_oro (gate) | 0.05535 | 0.03027 | 0.4469 | - | 0.1238 | 0.3959 | 3245 | - | - | - | - | - | - | - | - |
| bench: bh_btc | - | - | - | - | - | - | - | - | - | - | - | - | - | - | - |
| bench: cripto_eq | - | - | - | - | - | - | - | - | - | - | - | - | - | - | - |
| bench: sp500 | - | - | - | - | - | - | - | - | - | - | - | - | - | - | - |
| bench: letras | 0.008709 | -0.01526 | 2.5e-06 | - | 3484 | 8.56 | 28 | - | - | - | - | - | - | - | - |
| bench: trivial | - | - | - | - | - | - | - | - | - | - | - | - | - | - | - |

**Funding por lado, y el lado comprado con y sin funding** (misma lista de trades).

| Etapa | Instrumento | Bloque | Funding pagado (fraccion) | Expectativa | Exceso timing |
|---|---|---|---|---|---|
| descubrimiento | XAUUSD | long | 0 | 0.08744 | 0.9901 |
| descubrimiento | XAUUSD | short | 0 | 4.218e-05 | 1.233 |
| descubrimiento | XAUUSD | long_sin_funding | 0 | 0.08744 | 0.9901 |
| verificacion | XAUUSD | long | 0 | 0.03513 | 0.08787 |
| verificacion | XAUUSD | short | 0 | -0.01059 | 0.1912 |
| verificacion | XAUUSD | long_sin_funding | 0 | 0.03513 | 0.08787 |

**CAGR al DD objetivo** (20% y 33%; exposicion, CAGR y DD que se alcanzan; `reached` si llega).

| Etapa | Instrumento | Bloque | DD objetivo | Exposicion | CAGR | Max DD | Alcanza |
|---|---|---|---|---|---|---|---|
| descubrimiento | XAUUSD | total | 20% | 0.09219 | 0.01014 | 0.201 | si |
| descubrimiento | XAUUSD | total | 33% | 0.2313 | 0.02202 | 0.3302 | si |
| verificacion | XAUUSD | total | 20% | 0.3969 | 0.01189 | 0.199 | si |
| verificacion | XAUUSD | total | 33% | 0.7812 | 0.01724 | 0.3297 | si |

**Perfil del trade** (sin los `end`; solo precio).

| Etapa | Instrumento | Bloque | bars_median | bars_p90 | hours_median | hours_p90 | mae_median | mae_max | mfe_median | mfe_max |
|---|---|---|---|---|---|---|---|---|---|---|
| descubrimiento | XAUUSD | total | 35 | 366.8 | 840 | 8803 | 0.0215 | 0.1102 | 0.02413 | 5.836 |
| descubrimiento | XAUUSD | long | 42 | 367.7 | 1008 | 8825 | 0.02165 | 0.1102 | 0.03027 | 5.836 |
| descubrimiento | XAUUSD | short | 30 | 339.4 | 720 | 8146 | 0.01945 | 0.1023 | 0.01927 | 0.4932 |
| verificacion | XAUUSD | total | 29 | 248.5 | 696 | 5964 | 0.02434 | 0.1261 | 0.04073 | 1.287 |
| verificacion | XAUUSD | long | 29 | 257.5 | 696 | 6180 | 0.02474 | 0.06059 | 0.04046 | 1.287 |
| verificacion | XAUUSD | short | 29 | 208.5 | 696 | 5004 | 0.02281 | 0.1261 | 0.04231 | 0.2884 |

**Costo de ruptura y sensibilidad de costo** (descubrimiento; costo de ruptura por lado, en bps).

| Instrumento | Fila | Ruptura (bps) | Ruptura log (bps) | CAGR | CAGR real | Calmar | Sharpe | Exceso timing | Expectativa |
|---|---|---|---|---|---|---|---|---|---|
| XAUUSD | ruptura | 226.8 | 105.5 | - | - | - | - | - | - |
| XAUUSD | sensibilidad {"fee_pct": 0.002, "slippage_pct": 0.001, "per_side": 0.003} | - | - | 0.0493 | 0.006131 | 0.08188 | 0.3477 | 1.968 | 0.04061 |

**Huecos y reentradas** (velas incompletas, trades a menos de 3 velas de un hueco, conflictos, equity en cero).

| Etapa | Instrumento | Velas incompletas | Trades junto a hueco | Eventos de funding | Conflictos | Equity en cero en |
|---|---|---|---|---|---|---|
| descubrimiento | XAUUSD | - | - | 0 | 0 | - |
| verificacion | XAUUSD | - | - | 0 | 0 | - |

Lados en descubrimiento: XAUUSD long: 42 trades; XAUUSD short: 42 trades.

Criterio 5, par que lo sostuvo: ninguno.

### H2/long

Centro: N=120, T=20, S=0.08.

**Superficie** (Calmar de descubrimiento por celda e instrumento; `C` centro, `v` vecina que cuenta, `i` vecina de un eje inerte, que no cuenta; entre parentesis, trades / stops / liquidaciones).

| Celda | BTC | ETH | PAXG |
|---|---|---|---|
| N=30, T=20, S=0.05 | 0.003624 (159/12) | -0.2891 (116/18) | -0.7105 (135/0) |
| N=30, T=20, S=0.08 | -0.02216 (159/3) | -0.3345 (116/4) | -0.7105 (135/0) |
| N=30, T=20, S=0.12 | -0.02288 (159/1) | -0.2503 (116/0) | -0.7105 (135/0) |
| N=30, T=25, S=0.05 | 0.3148 (112/10) | -0.3795 (85/20) | -0.6844 (90/0) |
| N=30, T=25, S=0.08 | 0.2 (112/3) | -0.4549 (85/5) | -0.6844 (90/0) |
| N=30, T=25, S=0.12 | 0.2722 (112/0) | -0.3815 (85/0) | -0.6844 (90/0) |
| N=30, T=30, S=0.05 | 0.1207 (70/9) | -0.3821 (49/17) | -0.6624 (47/0) |
| N=30, T=30, S=0.08 | 0.06531 (70/2) | -0.1996 (48/3) | -0.6624 (47/0) |
| N=30, T=30, S=0.12 | 0.08361 (70/0) | 0.007422 (48/0) | -0.6624 (47/0) |
| N=60, T=20, S=0.05 | 0.1557 (111/11) | -0.0928 (82/13) | -0.6769 (102/0) |
| N=60, T=20, S=0.08 | 0.113 v (111/3) | -0.2195 v (82/5) | -0.6769 v (102/0) |
| N=60, T=20, S=0.12 | 0.1073 (111/1) | -0.1555 (82/1) | -0.6769 (102/0) |
| N=60, T=25, S=0.05 | 0.6906 (70/9) | -0.3725 (56/18) | -0.6463 (68/0) |
| N=60, T=25, S=0.08 | 0.494 (70/3) | -0.3669 (55/6) | -0.6463 (68/0) |
| N=60, T=25, S=0.12 | 0.5596 (70/0) | -0.3394 (55/1) | -0.6463 (68/0) |
| N=60, T=30, S=0.05 | 1.531 (39/9) | -0.1002 (31/15) | -0.6588 (34/0) |
| N=60, T=30, S=0.08 | 1.307 (39/1) | -0.29 (30/8) | -0.6588 (34/0) |
| N=60, T=30, S=0.12 | 1.323 (39/0) | -0.1318 (29/2) | -0.6588 (34/0) |
| N=120, T=20, S=0.05 | 0.4869 v (79/8) | 0.3954 v (50/13) | -0.6266 i (64/0) |
| N=120, T=20, S=0.08 | 0.4823 C (78/1) | 0.5599 C (49/4) | -0.6266 C (64/0) |
| N=120, T=20, S=0.12 | 0.4209 v (78/1) | 0.6925 v (49/0) | -0.6266 i (64/0) |
| N=120, T=25, S=0.05 | 0.8575 (56/10) | -0.3417 (46/19) | -0.4892 (45/0) |
| N=120, T=25, S=0.08 | 0.6561 v (56/2) | -0.09951 v (42/6) | -0.4892 v (45/0) |
| N=120, T=25, S=0.12 | 0.5915 (56/1) | 0.157 (41/0) | -0.4892 (45/0) |
| N=120, T=30, S=0.05 | 1.703 (36/6) | -0.3578 (32/18) | -0.4762 (25/0) |
| N=120, T=30, S=0.08 | 1.323 (36/2) | 0.109 (28/5) | -0.4762 (25/0) |
| N=120, T=30, S=0.12 | 1.162 (36/1) | 0.2643 (26/1) | -0.4762 (25/0) |

**Ejes** (dispersion: minimo y maximo del Calmar a lo largo del eje con el resto en el centro; eje inerte: toda vecina da la misma lista de trades; trades compartidos: fraccion que comparte el centro con cada vecina del eje, `shared_trades_fraction`).

| Eje | Instrumento | Calmar min a max | Inerte | Trades compartidos |
|---|---|---|---|---|
| N | BTC | -0.02216 a 0.4823 | no | 0.09 |
| N | ETH | -0.3345 a 0.5599 | no | 0.05 |
| N | PAXG | -0.7105 a -0.6266 | no | 0.09 |
| T | BTC | 0.4823 a 1.323 | no | 0.37 |
| T | ETH | -0.09951 a 0.5599 | no | 0.44 |
| T | PAXG | -0.6266 a -0.4762 | no | 0.42 |
| S | BTC | 0.4209 a 0.4869 | no | 0.80 / 0.97 |
| S | ETH | 0.3954 a 0.6925 | no | 0.57 / 0.85 |
| S | PAXG | -0.6266 a -0.6266 | si | 1.00 / 1.00 |

**Set completo del centro, descubrimiento, BTCUSDT** (a exposicion 1, con costos y funding; "CAGR real" es el CAGR deflactado con `CPIAUCSL`; "-" donde el registro no lo trae).

| Fila | CAGR | CAGR real | Max DD | DD adverso | Calmar | Sharpe | Plano (dias) | Exceso timing | n | Expectativa | PF | Acierto | Payoff | Racha perdidas | Funding |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| total | 0.2701 | 0.1912 | 0.56 | 0.5635 | 0.4823 | 0.7303 | 548.2 | 0.3584 | 78 | 0.01176 | 1.624 | 0.141 | 9.894 | 14 | 0.4385 |
| long | - | - | - | - | - | - | - | 0.3584 | 78 | 0.01176 | 1.624 | 0.141 | 9.894 | 14 | 0.4385 |
| long_sin_funding | 0.4947 | 0.402 | 0.513 | - | 0.9644 | 1.064 | 307.3 | 0.5062 | 78 | 0.01738 | 1.98 | 0.1923 | 8.317 | 11 | 0 |
| bench: 50_50 (gate) | 0.4036 | 0.3165 | 0.4405 | - | 0.9164 | 1.097 | 288 | - | - | - | - | - | - | - | - |
| bench: bh_oro | 0.0125 | -0.05034 | 0.1848 | - | 0.0676 | 0.156 | 746 | - | - | - | - | - | - | - | - |
| bench: bh_btc | 0.4278 | 0.3392 | 0.7191 | - | 0.5949 | 0.8554 | 288 | - | - | - | - | - | - | - | - |
| bench: cripto_eq | 1.075 | 0.9458 | 0.7873 | - | 1.365 | 1.269 | 288 | - | - | - | - | - | - | - | - |
| bench: sp500 | 0.1169 | 0.0476 | 0.2355 | - | 0.4963 | 0.6965 | 231 | - | - | - | - | - | - | - | - |
| bench: letras | 0.003586 | -0.05869 | 0 | - | +inf | 7.427 | 4 | - | - | - | - | - | - | - | - |
| bench: trivial | 0.4631 | 0.3723 | 0.6437 | - | 0.7194 | 0.9818 | 497 | - | - | - | - | - | - | - | - |

**Set completo del centro, descubrimiento, ETHUSDT** (a exposicion 1, con costos y funding; "CAGR real" es el CAGR deflactado con `CPIAUCSL`; "-" donde el registro no lo trae).

| Fila | CAGR | CAGR real | Max DD | DD adverso | Calmar | Sharpe | Plano (dias) | Exceso timing | n | Expectativa | PF | Acierto | Payoff | Racha perdidas | Funding |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| total | 0.2578 | 0.1648 | 0.4605 | 0.4685 | 0.5599 | 0.6783 | 275.5 | 0.4688 | 49 | 0.01415 | 1.532 | 0.1633 | 7.854 | 8 | 0.263 |
| long | - | - | - | - | - | - | - | 0.4688 | 49 | 0.01415 | 1.532 | 0.1633 | 7.854 | 8 | 0.263 |
| long_sin_funding | 0.4513 | 0.3441 | 0.4548 | - | 0.9923 | 0.91 | 275.2 | 0.5587 | 49 | 0.01951 | 1.773 | 0.1633 | 9.088 | 8 | 0 |
| bench: 50_50 (gate) | -0.1515 | -0.2143 | 0.4405 | - | -0.344 | -0.2899 | 288 | - | - | - | - | - | - | - | - |
| bench: bh_oro | -0.03047 | -0.1023 | 0.1724 | - | -0.1768 | -0.1577 | 266 | - | - | - | - | - | - | - | - |
| bench: bh_btc | -0.3193 | -0.3697 | 0.7191 | - | -0.4441 | -0.1424 | 288 | - | - | - | - | - | - | - | - |
| bench: cripto_eq | 0.1401 | 0.05584 | 0.7873 | - | 0.178 | 0.6179 | 288 | - | - | - | - | - | - | - | - |
| bench: sp500 | 0.0346 | -0.04201 | 0.2355 | - | 0.1469 | 0.2776 | 231 | - | - | - | - | - | - | - | - |
| bench: letras | 0.004695 | -0.0697 | 0 | - | +inf | 8.298 | 4 | - | - | - | - | - | - | - | - |
| bench: trivial | -0.2951 | -0.3472 | 0.6437 | - | -0.4584 | -0.4892 | 497 | - | - | - | - | - | - | - | - |

**Set completo del centro, descubrimiento, PAXGUSDT** (a exposicion 1, con costos y funding; "CAGR real" es el CAGR deflactado con `CPIAUCSL`; "-" donde el registro no lo trae).

| Fila | CAGR | CAGR real | Max DD | DD adverso | Calmar | Sharpe | Plano (dias) | Exceso timing | n | Expectativa | PF | Acierto | Payoff | Racha perdidas | Funding |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| total | -0.1725 | -0.2333 | 0.2754 | 0.2862 | -0.6266 | -1.729 | 463.3 | -0.2763 | 64 | -0.004531 | 0.2679 | 0.09375 | 2.59 | 28 | 0 |
| long | - | - | - | - | - | - | - | -0.2763 | 64 | -0.004531 | 0.2679 | 0.09375 | 2.59 | 28 | 0 |
| long_sin_funding | -0.1725 | -0.2333 | 0.2754 | - | -0.6266 | -1.729 | 463.3 | -0.2763 | 64 | -0.004531 | 0.2679 | 0.09375 | 2.59 | 28 | 0 |
| bench: 50_50 (gate) | -0.08371 | -0.1511 | 0.4405 | - | -0.19 | -0.05874 | 288 | - | - | - | - | - | - | - | - |
| bench: bh_oro | -0.03666 | -0.1075 | 0.1724 | - | -0.2127 | -0.2015 | 266 | - | - | - | - | - | - | - | - |
| bench: bh_btc | -0.2959 | -0.3477 | 0.7191 | - | -0.4116 | -0.0982 | 288 | - | - | - | - | - | - | - | - |
| bench: cripto_eq | 0.1958 | 0.1079 | 0.7873 | - | 0.2487 | 0.669 | 288 | - | - | - | - | - | - | - | - |
| bench: sp500 | 0.04191 | -0.03472 | 0.2355 | - | 0.1779 | 0.317 | 231 | - | - | - | - | - | - | - | - |
| bench: letras | 0.004664 | -0.06922 | 0 | - | +inf | 8.276 | 4 | - | - | - | - | - | - | - | - |
| bench: trivial | -0.271 | -0.3246 | 0.6437 | - | -0.421 | -0.419 | 497 | - | - | - | - | - | - | - | - |

**Set completo del centro, verificacion, BTCUSDT** (a exposicion 1, con costos y funding; "CAGR real" es el CAGR deflactado con `CPIAUCSL`; "-" donde el registro no lo trae).

| Fila | CAGR | CAGR real | Max DD | DD adverso | Calmar | Sharpe | Plano (dias) | Exceso timing | n | Expectativa | PF | Acierto | Payoff | Racha perdidas | Funding |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| total | 0.05615 | 0.02116 | 0.2727 | 0.2753 | 0.2059 | 0.3293 | 169.5 | -0.008624 | 45 | 0.00259 | 1.207 | 0.1556 | 6.553 | 9 | 0.03798 |
| long | - | - | - | - | - | - | - | -0.008624 | 45 | 0.00259 | 1.207 | 0.1556 | 6.553 | 9 | 0.03798 |
| long_sin_funding | 0.08816 | 0.05211 | 0.2695 | - | 0.3271 | 0.4273 | 169.5 | -6.721e-05 | 45 | 0.003433 | 1.277 | 0.1556 | 6.934 | 9 | 0 |
| bench: 50_50 (gate) | 0.1753 | 0.1363 | 0.1527 | - | 1.148 | 0.7554 | 169 | - | - | - | - | - | - | - | - |
| bench: bh_oro | 0.05572 | 0.02074 | 0.09973 | - | 0.5587 | 0.4507 | 148 | - | - | - | - | - | - | - | - |
| bench: bh_btc | 0.2229 | 0.1824 | 0.2953 | - | 0.7548 | 0.6588 | 130 | - | - | - | - | - | - | - | - |
| bench: cripto_eq | 0.1546 | 0.1164 | 0.3827 | - | 0.404 | 0.545 | 88 | - | - | - | - | - | - | - | - |
| bench: sp500 | 0.0321 | -0.002094 | 0.1481 | - | 0.2167 | 0.2653 | 274 | - | - | - | - | - | - | - | - |
| bench: letras | 0.0474 | 0.0127 | 0 | - | +inf | 24.89 | 4 | - | - | - | - | - | - | - | - |
| bench: trivial | 0.2754 | 0.2332 | 0.1889 | - | 1.458 | 0.882 | 144 | - | - | - | - | - | - | - | - |

**Set completo del centro, verificacion, ETHUSDT** (a exposicion 1, con costos y funding; "CAGR real" es el CAGR deflactado con `CPIAUCSL`; "-" donde el registro no lo trae).

| Fila | CAGR | CAGR real | Max DD | DD adverso | Calmar | Sharpe | Plano (dias) | Exceso timing | n | Expectativa | PF | Acierto | Payoff | Racha perdidas | Funding |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| total | -0.1809 | -0.208 | 0.4004 | 0.4032 | -0.4518 | -0.3863 | 167 | -0.2089 | 37 | -0.005407 | 0.7187 | 0.1351 | 4.6 | 20 | 0.03093 |
| long | - | - | - | - | - | - | - | -0.2089 | 37 | -0.005407 | 0.7187 | 0.1351 | 4.6 | 20 | 0.03093 |
| long_sin_funding | -0.1603 | -0.1881 | 0.3964 | - | -0.4044 | -0.3167 | 167 | -0.1941 | 37 | -0.004573 | 0.7607 | 0.1351 | 4.869 | 20 | 0 |
| bench: 50_50 (gate) | 0.1753 | 0.1363 | 0.1527 | - | 1.148 | 0.7554 | 169 | - | - | - | - | - | - | - | - |
| bench: bh_oro | 0.05572 | 0.02074 | 0.09973 | - | 0.5587 | 0.4507 | 148 | - | - | - | - | - | - | - | - |
| bench: bh_btc | 0.2229 | 0.1824 | 0.2953 | - | 0.7548 | 0.6588 | 130 | - | - | - | - | - | - | - | - |
| bench: cripto_eq | 0.1546 | 0.1164 | 0.3827 | - | 0.404 | 0.545 | 88 | - | - | - | - | - | - | - | - |
| bench: sp500 | 0.0321 | -0.002094 | 0.1481 | - | 0.2167 | 0.2653 | 274 | - | - | - | - | - | - | - | - |
| bench: letras | 0.0474 | 0.0127 | 0 | - | +inf | 24.89 | 4 | - | - | - | - | - | - | - | - |
| bench: trivial | 0.2754 | 0.2332 | 0.1889 | - | 1.458 | 0.882 | 144 | - | - | - | - | - | - | - | - |

**Set completo del centro, verificacion, PAXGUSDT** (a exposicion 1, con costos y funding; "CAGR real" es el CAGR deflactado con `CPIAUCSL`; "-" donde el registro no lo trae).

| Fila | CAGR | CAGR real | Max DD | DD adverso | Calmar | Sharpe | Plano (dias) | Exceso timing | n | Expectativa | PF | Acierto | Payoff | Racha perdidas | Funding |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| total | -0.03458 | -0.06656 | 0.1285 | 0.1286 | -0.2691 | -0.2718 | 178.7 | -0.06912 | 36 | -0.0008986 | 0.851 | 0.1667 | 4.255 | 9 | 0 |
| long | - | - | - | - | - | - | - | -0.06912 | 36 | -0.0008986 | 0.851 | 0.1667 | 4.255 | 9 | 0 |
| long_sin_funding | -0.03458 | -0.06656 | 0.1285 | - | -0.2691 | -0.2718 | 178.7 | -0.06912 | 36 | -0.0008986 | 0.851 | 0.1667 | 4.255 | 9 | 0 |
| bench: 50_50 (gate) | 0.1753 | 0.1363 | 0.1527 | - | 1.148 | 0.7554 | 169 | - | - | - | - | - | - | - | - |
| bench: bh_oro | 0.05572 | 0.02074 | 0.09973 | - | 0.5587 | 0.4507 | 148 | - | - | - | - | - | - | - | - |
| bench: bh_btc | 0.2229 | 0.1824 | 0.2953 | - | 0.7548 | 0.6588 | 130 | - | - | - | - | - | - | - | - |
| bench: cripto_eq | 0.1546 | 0.1164 | 0.3827 | - | 0.404 | 0.545 | 88 | - | - | - | - | - | - | - | - |
| bench: sp500 | 0.0321 | -0.002094 | 0.1481 | - | 0.2167 | 0.2653 | 274 | - | - | - | - | - | - | - | - |
| bench: letras | 0.0474 | 0.0127 | 0 | - | +inf | 24.89 | 4 | - | - | - | - | - | - | - | - |
| bench: trivial | 0.2754 | 0.2332 | 0.1889 | - | 1.458 | 0.882 | 144 | - | - | - | - | - | - | - | - |

**Funding por lado, y el lado comprado con y sin funding** (misma lista de trades).

| Etapa | Instrumento | Bloque | Funding pagado (fraccion) | Expectativa | Exceso timing |
|---|---|---|---|---|---|
| descubrimiento | BTC | long | 0.4385 | 0.01176 | 0.3584 |
| descubrimiento | BTC | long_sin_funding | 0 | 0.01738 | 0.5062 |
| descubrimiento | ETH | long | 0.263 | 0.01415 | 0.4688 |
| descubrimiento | ETH | long_sin_funding | 0 | 0.01951 | 0.5587 |
| descubrimiento | PAXG | long | 0 | -0.004531 | -0.2763 |
| descubrimiento | PAXG | long_sin_funding | 0 | -0.004531 | -0.2763 |
| verificacion | BTC | long | 0.03798 | 0.00259 | -0.008624 |
| verificacion | BTC | long_sin_funding | 0 | 0.003433 | -6.721e-05 |
| verificacion | ETH | long | 0.03093 | -0.005407 | -0.2089 |
| verificacion | ETH | long_sin_funding | 0 | -0.004573 | -0.1941 |
| verificacion | PAXG | long | 0 | -0.0008986 | -0.06912 |
| verificacion | PAXG | long_sin_funding | 0 | -0.0008986 | -0.06912 |

**CAGR al DD objetivo** (20% y 33%; exposicion, CAGR y DD que se alcanzan; `reached` si llega).

| Etapa | Instrumento | Bloque | DD objetivo | Exposicion | CAGR | Max DD | Alcanza |
|---|---|---|---|---|---|---|---|
| descubrimiento | BTC | total | 20% | 0.2469 | 0.09394 | 0.2008 | si |
| descubrimiento | BTC | total | 33% | 0.4688 | 0.1632 | 0.3291 | si |
| descubrimiento | BTC | long_sin_funding | 20% | 0.2906 | 0.17 | 0.2005 | si |
| descubrimiento | BTC | long_sin_funding | 33% | 0.5344 | 0.2973 | 0.33 | si |
| descubrimiento | ETH | total | 20% | 0.3187 | 0.1246 | 0.1999 | si |
| descubrimiento | ETH | total | 33% | 0.6094 | 0.2036 | 0.33 | si |
| descubrimiento | ETH | long_sin_funding | 20% | 0.325 | 0.1864 | 0.2005 | si |
| descubrimiento | ETH | long_sin_funding | 33% | 0.6188 | 0.3237 | 0.3293 | si |
| descubrimiento | PAXG | total | 20% | 0.6875 | -0.1217 | 0.1992 | si |
| descubrimiento | PAXG | total | 33% | 1 | -0.1725 | 0.2754 | no |
| descubrimiento | PAXG | long_sin_funding | 20% | 0.6875 | -0.1217 | 0.1992 | si |
| descubrimiento | PAXG | long_sin_funding | 33% | 1 | -0.1725 | 0.2754 | no |
| verificacion | BTC | total | 20% | 0.7031 | 0.052 | 0.2006 | si |
| verificacion | BTC | total | 33% | 1 | 0.05615 | 0.2727 | no |
| verificacion | BTC | long_sin_funding | 20% | 0.7125 | 0.07573 | 0.2005 | si |
| verificacion | BTC | long_sin_funding | 33% | 1 | 0.08816 | 0.2695 | no |
| verificacion | ETH | total | 20% | 0.4344 | -0.07336 | 0.1999 | si |
| verificacion | ETH | total | 33% | 0.7812 | -0.1383 | 0.3297 | si |
| verificacion | ETH | long_sin_funding | 20% | 0.4406 | -0.06362 | 0.2002 | si |
| verificacion | ETH | long_sin_funding | 33% | 0.7938 | -0.1232 | 0.3305 | si |
| verificacion | PAXG | total | 20% | 1 | -0.03458 | 0.1285 | no |
| verificacion | PAXG | total | 33% | 1 | -0.03458 | 0.1285 | no |
| verificacion | PAXG | long_sin_funding | 20% | 1 | -0.03458 | 0.1285 | no |
| verificacion | PAXG | long_sin_funding | 33% | 1 | -0.03458 | 0.1285 | no |

**Perfil del trade** (sin los `end`; solo precio).

| Etapa | Instrumento | Bloque | bars_median | bars_p90 | hours_median | hours_p90 | mae_median | mae_max | mfe_median | mfe_max |
|---|---|---|---|---|---|---|---|---|---|---|
| descubrimiento | BTC | total | 5.5 | 79.2 | 22 | 316.8 | 0.01326 | 0.08 | 0.0156 | 1.305 |
| descubrimiento | BTC | long | 5.5 | 79.2 | 22 | 316.8 | 0.01326 | 0.08 | 0.0156 | 1.305 |
| descubrimiento | ETH | total | 4 | 120 | 16 | 480 | 0.02723 | 0.08 | 0.02087 | 0.9853 |
| descubrimiento | ETH | long | 4 | 120 | 16 | 480 | 0.02723 | 0.08 | 0.02087 | 0.9853 |
| descubrimiento | PAXG | total | 4.5 | 83.4 | 18 | 333.6 | 0.006033 | 0.01878 | 0.004567 | 0.133 |
| descubrimiento | PAXG | long | 4.5 | 83.4 | 18 | 333.6 | 0.006033 | 0.01878 | 0.004567 | 0.133 |
| verificacion | BTC | total | 3 | 61 | 12 | 244 | 0.0115 | 0.0545 | 0.008219 | 0.4424 |
| verificacion | BTC | long | 3 | 61 | 12 | 244 | 0.0115 | 0.0545 | 0.008219 | 0.4424 |
| verificacion | ETH | total | 4 | 62.6 | 16 | 250.4 | 0.01877 | 0.07056 | 0.008955 | 0.3732 |
| verificacion | ETH | long | 4 | 62.6 | 16 | 250.4 | 0.01877 | 0.07056 | 0.008955 | 0.3732 |
| verificacion | PAXG | total | 3.5 | 65.5 | 14 | 262 | 0.004504 | 0.01572 | 0.004025 | 0.1121 |
| verificacion | PAXG | long | 3.5 | 65.5 | 14 | 262 | 0.004504 | 0.01572 | 0.004025 | 0.1121 |

**Costo de ruptura y sensibilidad de costo** (descubrimiento; costo de ruptura por lado, en bps).

| Instrumento | Fila | Ruptura (bps) | Ruptura log (bps) | CAGR | CAGR real | Calmar | Sharpe | Exceso timing | Expectativa |
|---|---|---|---|---|---|---|---|---|---|
| BTC | ruptura | 73.04 | 48.63 | - | - | - | - | - | - |
| BTC | sensibilidad {"fee_pct": 0.002, "slippage_pct": 0.001, "per_side": 0.003} | - | - | 0.1417 | 0.07087 | 0.2414 | 0.5156 | 0.1233 | 0.008715 |
| ETH | ruptura | 84.72 | 50.81 | - | - | - | - | - | - |
| ETH | sensibilidad {"fee_pct": 0.002, "slippage_pct": 0.001, "per_side": 0.003} | - | - | 0.1427 | 0.05825 | 0.3015 | 0.525 | 0.3211 | 0.0111 |
| PAXG | ruptura | -7.699 | -7.901 | - | - | - | - | - | - |
| PAXG | sensibilidad {"fee_pct": 0.002, "slippage_pct": 0.001, "per_side": 0.003} | - | - | -0.2693 | -0.323 | -0.6998 | -2.694 | -0.4687 | -0.00752 |

**Huecos y reentradas** (velas incompletas, trades a menos de 3 velas de un hueco, conflictos, equity en cero).

| Etapa | Instrumento | Velas incompletas | Trades junto a hueco | Eventos de funding | Conflictos | Equity en cero en |
|---|---|---|---|---|---|---|
| descubrimiento | BTC | 0 | 0 | 2418 | 0 | - |
| descubrimiento | ETH | 0 | 0 | 1686 | 0 | - |
| descubrimiento | PAXG | 11 | 5 | 0 | 0 | - |
| verificacion | BTC | 0 | 0 | 1209 | 0 | - |
| verificacion | ETH | 0 | 0 | 1209 | 0 | - |
| verificacion | PAXG | 1 | 1 | 0 | 0 | - |

Criterio 5, par que lo sostuvo: ninguno.

### H2/both

Centro: N=120, T=20, S=0.08.

**Superficie** (Calmar de descubrimiento por celda e instrumento; `C` centro, `v` vecina que cuenta, `i` vecina de un eje inerte, que no cuenta; entre parentesis, trades / stops / liquidaciones).

| Celda | BTC | ETH | PAXG |
|---|---|---|---|
| N=30, T=20, S=0.05 | -0.3892 (315/23) | -0.4586 (229/34) | -0.7467 (264/0) |
| N=30, T=20, S=0.08 | -0.4308 (315/6) | -0.5771 (229/10) | -0.7467 (264/0) |
| N=30, T=20, S=0.12 | -0.4351 (315/1) | -0.5276 (229/0) | -0.7467 (264/0) |
| N=30, T=25, S=0.05 | -0.3817 (226/25) | -0.5129 (165/33) | -0.7097 (178/1) |
| N=30, T=25, S=0.08 | -0.451 (225/7) | -0.6405 (165/10) | -0.7056 (178/0) |
| N=30, T=25, S=0.12 | -0.4298 (225/0) | -0.6045 (165/1) | -0.7056 (178/0) |
| N=30, T=30, S=0.05 | -0.1709 (139/18) | -0.5037 (99/35) | -0.6618 (95/0) |
| N=30, T=30, S=0.08 | -0.2691 (139/4) | -0.5774 (97/11) | -0.6618 (95/0) |
| N=30, T=30, S=0.12 | -0.2961 (139/1) | -0.5244 (97/1) | -0.6618 (95/0) |
| N=60, T=20, S=0.05 | -0.2619 (224/21) | -0.08677 (162/24) | -0.6989 (194/0) |
| N=60, T=20, S=0.08 | -0.3404 v (224/6) | -0.2769 v (162/7) | -0.6989 v (194/0) |
| N=60, T=20, S=0.12 | -0.3109 (223/1) | -0.2524 (162/2) | -0.6989 (194/0) |
| N=60, T=25, S=0.05 | -0.1191 (146/25) | -0.3798 (111/26) | -0.666 (133/0) |
| N=60, T=25, S=0.08 | -0.2841 (146/9) | -0.3567 (109/7) | -0.666 (133/0) |
| N=60, T=25, S=0.12 | -0.2263 (145/0) | -0.3586 (109/2) | -0.666 (133/0) |
| N=60, T=30, S=0.05 | 1.275 (85/17) | -0.2381 (63/28) | -0.6521 (70/0) |
| N=60, T=30, S=0.08 | 0.8237 (85/4) | -0.4391 (61/13) | -0.6521 (70/0) |
| N=60, T=30, S=0.12 | 0.6448 (85/2) | -0.3469 (60/2) | -0.6521 (70/0) |
| N=120, T=20, S=0.05 | 0.1956 v (159/19) | 0.2702 v (101/24) | -0.6527 v (125/0) |
| N=120, T=20, S=0.08 | 0.1689 C (156/5) | 0.1811 C (100/8) | -0.6527 C (125/0) |
| N=120, T=20, S=0.12 | 0.2044 v (155/1) | 0.3142 v (100/0) | -0.6527 v (125/0) |
| N=120, T=25, S=0.05 | 0.4571 (116/22) | -0.2162 (88/26) | -0.6371 (90/0) |
| N=120, T=25, S=0.08 | 0.1994 v (115/8) | -0.1633 v (84/9) | -0.6371 v (90/0) |
| N=120, T=25, S=0.12 | 0.196 (114/1) | -0.001643 (83/1) | -0.6371 (90/0) |
| N=120, T=30, S=0.05 | 1.601 (75/12) | -0.5451 (67/35) | -0.6484 (50/0) |
| N=120, T=30, S=0.08 | 1.15 (75/4) | -0.3976 (60/11) | -0.6484 (50/0) |
| N=120, T=30, S=0.12 | 0.9515 (75/2) | -0.3173 (58/2) | -0.6484 (50/0) |

**Ejes** (dispersion: minimo y maximo del Calmar a lo largo del eje con el resto en el centro; eje inerte: toda vecina da la misma lista de trades; trades compartidos: fraccion que comparte el centro con cada vecina del eje, `shared_trades_fraction`).

| Eje | Instrumento | Calmar min a max | Inerte | Trades compartidos |
|---|---|---|---|---|
| N | BTC | -0.4308 a 0.1689 | no | 0.08 |
| N | ETH | -0.5771 a 0.1811 | no | 0.06 |
| N | PAXG | -0.7467 a -0.6527 | no | 0.08 |
| T | BTC | 0.1689 a 1.15 | no | 0.26 |
| T | ETH | -0.3976 a 0.1811 | no | 0.38 |
| T | PAXG | -0.6527 a -0.6371 | no | 0.29 |
| S | BTC | 0.1689 a 0.2044 | no | 0.79 / 0.94 |
| S | ETH | 0.1811 a 0.3142 | no | 0.61 / 0.85 |
| S | PAXG | -0.6527 a -0.6527 | no | 1.00 / 1.00 |

**Set completo del centro, descubrimiento, BTCUSDT** (a exposicion 1, con costos y funding; "CAGR real" es el CAGR deflactado con `CPIAUCSL`; "-" donde el registro no lo trae).

| Fila | CAGR | CAGR real | Max DD | DD adverso | Calmar | Sharpe | Plano (dias) | Exceso timing | n | Expectativa | PF | Acierto | Payoff | Racha perdidas | Funding |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| total | 0.1178 | 0.04842 | 0.6972 | 0.7005 | 0.1689 | 0.5021 | 592.5 | 0.739 | 156 | 0.00514 | 1.278 | 0.1538 | 7.029 | 17 | 0.3794 |
| long | - | - | - | - | - | - | - | 0.3584 | 78 | 0.01176 | 1.624 | 0.141 | 9.894 | 14 | 0.4385 |
| short | - | - | - | - | - | - | - | 0.3806 | 78 | -0.001482 | 0.9183 | 0.1667 | 4.592 | 32 | -0.05914 |
| long_sin_funding | - | - | - | - | - | - | - | 0.5062 | 78 | 0.01738 | 1.98 | 0.1923 | 8.317 | 11 | 0 |
| bench: 50_50 (gate) | 0.4036 | 0.3165 | 0.4405 | - | 0.9164 | 1.097 | 288 | - | - | - | - | - | - | - | - |
| bench: bh_oro | 0.0125 | -0.05034 | 0.1848 | - | 0.0676 | 0.156 | 746 | - | - | - | - | - | - | - | - |
| bench: bh_btc | 0.4278 | 0.3392 | 0.7191 | - | 0.5949 | 0.8554 | 288 | - | - | - | - | - | - | - | - |
| bench: cripto_eq | 1.075 | 0.9458 | 0.7873 | - | 1.365 | 1.269 | 288 | - | - | - | - | - | - | - | - |
| bench: sp500 | 0.1169 | 0.0476 | 0.2355 | - | 0.4963 | 0.6965 | 231 | - | - | - | - | - | - | - | - |
| bench: letras | 0.003586 | -0.05869 | 0 | - | +inf | 7.427 | 4 | - | - | - | - | - | - | - | - |
| bench: trivial | 0.4631 | 0.3723 | 0.6437 | - | 0.7194 | 0.9818 | 497 | - | - | - | - | - | - | - | - |

**Set completo del centro, descubrimiento, ETHUSDT** (a exposicion 1, con costos y funding; "CAGR real" es el CAGR deflactado con `CPIAUCSL`; "-" donde el registro no lo trae).

| Fila | CAGR | CAGR real | Max DD | DD adverso | Calmar | Sharpe | Plano (dias) | Exceso timing | n | Expectativa | PF | Acierto | Payoff | Racha perdidas | Funding |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| total | 0.1073 | 0.02543 | 0.5924 | 0.6002 | 0.1811 | 0.5489 | 513.2 | 0.8811 | 100 | 0.007571 | 1.284 | 0.21 | 4.83 | 11 | 0.2235 |
| long | - | - | - | - | - | - | - | 0.4688 | 49 | 0.01415 | 1.532 | 0.1633 | 7.854 | 8 | 0.263 |
| short | - | - | - | - | - | - | - | 0.4123 | 51 | 0.001248 | 1.047 | 0.2549 | 3.06 | 10 | -0.0395 |
| long_sin_funding | - | - | - | - | - | - | - | 0.5587 | 49 | 0.01951 | 1.773 | 0.1633 | 9.088 | 8 | 0 |
| bench: 50_50 (gate) | -0.1515 | -0.2143 | 0.4405 | - | -0.344 | -0.2899 | 288 | - | - | - | - | - | - | - | - |
| bench: bh_oro | -0.03047 | -0.1023 | 0.1724 | - | -0.1768 | -0.1577 | 266 | - | - | - | - | - | - | - | - |
| bench: bh_btc | -0.3193 | -0.3697 | 0.7191 | - | -0.4441 | -0.1424 | 288 | - | - | - | - | - | - | - | - |
| bench: cripto_eq | 0.1401 | 0.05584 | 0.7873 | - | 0.178 | 0.6179 | 288 | - | - | - | - | - | - | - | - |
| bench: sp500 | 0.0346 | -0.04201 | 0.2355 | - | 0.1469 | 0.2776 | 231 | - | - | - | - | - | - | - | - |
| bench: letras | 0.004695 | -0.0697 | 0 | - | +inf | 8.298 | 4 | - | - | - | - | - | - | - | - |
| bench: trivial | -0.2951 | -0.3472 | 0.6437 | - | -0.4584 | -0.4892 | 497 | - | - | - | - | - | - | - | - |

**Set completo del centro, descubrimiento, PAXGUSDT** (a exposicion 1, con costos y funding; "CAGR real" es el CAGR deflactado con `CPIAUCSL`; "-" donde el registro no lo trae).

| Fila | CAGR | CAGR real | Max DD | DD adverso | Calmar | Sharpe | Plano (dias) | Exceso timing | n | Expectativa | PF | Acierto | Payoff | Racha perdidas | Funding |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| total | -0.2543 | -0.3091 | 0.3896 | 0.3899 | -0.6527 | -1.959 | 463.3 | -0.438 | 125 | -0.003654 | 0.3679 | 0.096 | 3.465 | 46 | 0 |
| long | - | - | - | - | - | - | - | -0.2763 | 64 | -0.004531 | 0.2679 | 0.09375 | 2.59 | 28 | 0 |
| short | - | - | - | - | - | - | - | -0.1617 | 61 | -0.002734 | 0.4892 | 0.09836 | 4.485 | 24 | 0 |
| long_sin_funding | - | - | - | - | - | - | - | -0.2763 | 64 | -0.004531 | 0.2679 | 0.09375 | 2.59 | 28 | 0 |
| bench: 50_50 (gate) | -0.08371 | -0.1511 | 0.4405 | - | -0.19 | -0.05874 | 288 | - | - | - | - | - | - | - | - |
| bench: bh_oro | -0.03666 | -0.1075 | 0.1724 | - | -0.2127 | -0.2015 | 266 | - | - | - | - | - | - | - | - |
| bench: bh_btc | -0.2959 | -0.3477 | 0.7191 | - | -0.4116 | -0.0982 | 288 | - | - | - | - | - | - | - | - |
| bench: cripto_eq | 0.1958 | 0.1079 | 0.7873 | - | 0.2487 | 0.669 | 288 | - | - | - | - | - | - | - | - |
| bench: sp500 | 0.04191 | -0.03472 | 0.2355 | - | 0.1779 | 0.317 | 231 | - | - | - | - | - | - | - | - |
| bench: letras | 0.004664 | -0.06922 | 0 | - | +inf | 8.276 | 4 | - | - | - | - | - | - | - | - |
| bench: trivial | -0.271 | -0.3246 | 0.6437 | - | -0.421 | -0.419 | 497 | - | - | - | - | - | - | - | - |

**Set completo del centro, verificacion, BTCUSDT** (a exposicion 1, con costos y funding; "CAGR real" es el CAGR deflactado con `CPIAUCSL`; "-" donde el registro no lo trae).

| Fila | CAGR | CAGR real | Max DD | DD adverso | Calmar | Sharpe | Plano (dias) | Exceso timing | n | Expectativa | PF | Acierto | Payoff | Racha perdidas | Funding |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| total | -0.2447 | -0.2697 | 0.2956 | 0.3007 | -0.8277 | -0.4711 | 244.2 | -0.2049 | 92 | -0.002487 | 0.8077 | 0.163 | 4.146 | 16 | 0.01992 |
| long | - | - | - | - | - | - | - | -0.008624 | 45 | 0.00259 | 1.207 | 0.1556 | 6.553 | 9 | 0.03798 |
| short | - | - | - | - | - | - | - | -0.1963 | 47 | -0.007348 | 0.4494 | 0.1702 | 2.191 | 8 | -0.01807 |
| long_sin_funding | - | - | - | - | - | - | - | -6.721e-05 | 45 | 0.003433 | 1.277 | 0.1556 | 6.934 | 9 | 0 |
| bench: 50_50 (gate) | 0.1753 | 0.1363 | 0.1527 | - | 1.148 | 0.7554 | 169 | - | - | - | - | - | - | - | - |
| bench: bh_oro | 0.05572 | 0.02074 | 0.09973 | - | 0.5587 | 0.4507 | 148 | - | - | - | - | - | - | - | - |
| bench: bh_btc | 0.2229 | 0.1824 | 0.2953 | - | 0.7548 | 0.6588 | 130 | - | - | - | - | - | - | - | - |
| bench: cripto_eq | 0.1546 | 0.1164 | 0.3827 | - | 0.404 | 0.545 | 88 | - | - | - | - | - | - | - | - |
| bench: sp500 | 0.0321 | -0.002094 | 0.1481 | - | 0.2167 | 0.2653 | 274 | - | - | - | - | - | - | - | - |
| bench: letras | 0.0474 | 0.0127 | 0 | - | +inf | 24.89 | 4 | - | - | - | - | - | - | - | - |
| bench: trivial | 0.2754 | 0.2332 | 0.1889 | - | 1.458 | 0.882 | 144 | - | - | - | - | - | - | - | - |

**Set completo del centro, verificacion, ETHUSDT** (a exposicion 1, con costos y funding; "CAGR real" es el CAGR deflactado con `CPIAUCSL`; "-" donde el registro no lo trae).

| Fila | CAGR | CAGR real | Max DD | DD adverso | Calmar | Sharpe | Plano (dias) | Exceso timing | n | Expectativa | PF | Acierto | Payoff | Racha perdidas | Funding |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| total | -0.3023 | -0.3254 | 0.4975 | 0.5004 | -0.6076 | -0.4835 | 167 | -0.228 | 73 | -0.004685 | 0.738 | 0.1644 | 3.751 | 13 | 0.02959 |
| long | - | - | - | - | - | - | - | -0.2089 | 37 | -0.005407 | 0.7187 | 0.1351 | 4.6 | 20 | 0.03093 |
| short | - | - | - | - | - | - | - | -0.01911 | 36 | -0.003943 | 0.7611 | 0.1944 | 3.153 | 10 | -0.001342 |
| long_sin_funding | - | - | - | - | - | - | - | -0.1941 | 37 | -0.004573 | 0.7607 | 0.1351 | 4.869 | 20 | 0 |
| bench: 50_50 (gate) | 0.1753 | 0.1363 | 0.1527 | - | 1.148 | 0.7554 | 169 | - | - | - | - | - | - | - | - |
| bench: bh_oro | 0.05572 | 0.02074 | 0.09973 | - | 0.5587 | 0.4507 | 148 | - | - | - | - | - | - | - | - |
| bench: bh_btc | 0.2229 | 0.1824 | 0.2953 | - | 0.7548 | 0.6588 | 130 | - | - | - | - | - | - | - | - |
| bench: cripto_eq | 0.1546 | 0.1164 | 0.3827 | - | 0.404 | 0.545 | 88 | - | - | - | - | - | - | - | - |
| bench: sp500 | 0.0321 | -0.002094 | 0.1481 | - | 0.2167 | 0.2653 | 274 | - | - | - | - | - | - | - | - |
| bench: letras | 0.0474 | 0.0127 | 0 | - | +inf | 24.89 | 4 | - | - | - | - | - | - | - | - |
| bench: trivial | 0.2754 | 0.2332 | 0.1889 | - | 1.458 | 0.882 | 144 | - | - | - | - | - | - | - | - |

**Set completo del centro, verificacion, PAXGUSDT** (a exposicion 1, con costos y funding; "CAGR real" es el CAGR deflactado con `CPIAUCSL`; "-" donde el registro no lo trae).

| Fila | CAGR | CAGR real | Max DD | DD adverso | Calmar | Sharpe | Plano (dias) | Exceso timing | n | Expectativa | PF | Acierto | Payoff | Racha perdidas | Funding |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| total | -0.1134 | -0.1428 | 0.1843 | 0.1847 | -0.6154 | -0.8086 | 194.2 | -0.124 | 73 | -0.001901 | 0.6494 | 0.1644 | 3.301 | 14 | 0 |
| long | - | - | - | - | - | - | - | -0.06912 | 36 | -0.0008986 | 0.851 | 0.1667 | 4.255 | 9 | 0 |
| short | - | - | - | - | - | - | - | -0.05492 | 37 | -0.002877 | 0.4049 | 0.1622 | 2.092 | 7 | 0 |
| long_sin_funding | - | - | - | - | - | - | - | -0.06912 | 36 | -0.0008986 | 0.851 | 0.1667 | 4.255 | 9 | 0 |
| bench: 50_50 (gate) | 0.1753 | 0.1363 | 0.1527 | - | 1.148 | 0.7554 | 169 | - | - | - | - | - | - | - | - |
| bench: bh_oro | 0.05572 | 0.02074 | 0.09973 | - | 0.5587 | 0.4507 | 148 | - | - | - | - | - | - | - | - |
| bench: bh_btc | 0.2229 | 0.1824 | 0.2953 | - | 0.7548 | 0.6588 | 130 | - | - | - | - | - | - | - | - |
| bench: cripto_eq | 0.1546 | 0.1164 | 0.3827 | - | 0.404 | 0.545 | 88 | - | - | - | - | - | - | - | - |
| bench: sp500 | 0.0321 | -0.002094 | 0.1481 | - | 0.2167 | 0.2653 | 274 | - | - | - | - | - | - | - | - |
| bench: letras | 0.0474 | 0.0127 | 0 | - | +inf | 24.89 | 4 | - | - | - | - | - | - | - | - |
| bench: trivial | 0.2754 | 0.2332 | 0.1889 | - | 1.458 | 0.882 | 144 | - | - | - | - | - | - | - | - |

**Funding por lado, y el lado comprado con y sin funding** (misma lista de trades).

| Etapa | Instrumento | Bloque | Funding pagado (fraccion) | Expectativa | Exceso timing |
|---|---|---|---|---|---|
| descubrimiento | BTC | long | 0.4385 | 0.01176 | 0.3584 |
| descubrimiento | BTC | short | -0.05914 | -0.001482 | 0.3806 |
| descubrimiento | BTC | long_sin_funding | 0 | 0.01738 | 0.5062 |
| descubrimiento | ETH | long | 0.263 | 0.01415 | 0.4688 |
| descubrimiento | ETH | short | -0.0395 | 0.001248 | 0.4123 |
| descubrimiento | ETH | long_sin_funding | 0 | 0.01951 | 0.5587 |
| descubrimiento | PAXG | long | 0 | -0.004531 | -0.2763 |
| descubrimiento | PAXG | short | 0 | -0.002734 | -0.1617 |
| descubrimiento | PAXG | long_sin_funding | 0 | -0.004531 | -0.2763 |
| verificacion | BTC | long | 0.03798 | 0.00259 | -0.008624 |
| verificacion | BTC | short | -0.01807 | -0.007348 | -0.1963 |
| verificacion | BTC | long_sin_funding | 0 | 0.003433 | -6.721e-05 |
| verificacion | ETH | long | 0.03093 | -0.005407 | -0.2089 |
| verificacion | ETH | short | -0.001342 | -0.003943 | -0.01911 |
| verificacion | ETH | long_sin_funding | 0 | -0.004573 | -0.1941 |
| verificacion | PAXG | long | 0 | -0.0008986 | -0.06912 |
| verificacion | PAXG | short | 0 | -0.002877 | -0.05492 |
| verificacion | PAXG | long_sin_funding | 0 | -0.0008986 | -0.06912 |

**CAGR al DD objetivo** (20% y 33%; exposicion, CAGR y DD que se alcanzan; `reached` si llega).

| Etapa | Instrumento | Bloque | DD objetivo | Exposicion | CAGR | Max DD | Alcanza |
|---|---|---|---|---|---|---|---|
| descubrimiento | BTC | total | 20% | 0.1656 | 0.05287 | 0.2002 | si |
| descubrimiento | BTC | total | 33% | 0.3063 | 0.08704 | 0.3298 | si |
| descubrimiento | ETH | total | 20% | 0.2719 | 0.1001 | 0.1997 | si |
| descubrimiento | ETH | total | 33% | 0.475 | 0.1388 | 0.3295 | si |
| descubrimiento | PAXG | total | 20% | 0.4531 | -0.1235 | 0.2005 | si |
| descubrimiento | PAXG | total | 33% | 0.8125 | -0.2115 | 0.3304 | si |
| verificacion | BTC | total | 20% | 0.6438 | -0.1496 | 0.1995 | si |
| verificacion | BTC | total | 33% | 1 | -0.2447 | 0.2956 | no |
| verificacion | ETH | total | 20% | 0.325 | -0.09579 | 0.1997 | si |
| verificacion | ETH | total | 33% | 0.5844 | -0.1752 | 0.3304 | si |
| verificacion | PAXG | total | 20% | 1 | -0.1134 | 0.1843 | no |
| verificacion | PAXG | total | 33% | 1 | -0.1134 | 0.1843 | no |

**Perfil del trade** (sin los `end`; solo precio).

| Etapa | Instrumento | Bloque | bars_median | bars_p90 | hours_median | hours_p90 | mae_median | mae_max | mfe_median | mfe_max |
|---|---|---|---|---|---|---|---|---|---|---|
| descubrimiento | BTC | total | 4.5 | 76.5 | 18 | 306 | 0.01373 | 0.08 | 0.01686 | 1.305 |
| descubrimiento | BTC | long | 5.5 | 79.2 | 22 | 316.8 | 0.01326 | 0.08 | 0.0156 | 1.305 |
| descubrimiento | BTC | short | 4 | 73.6 | 16 | 294.4 | 0.01393 | 0.08 | 0.01848 | 0.492 |
| descubrimiento | ETH | total | 5 | 85 | 20 | 340 | 0.02686 | 0.08 | 0.02581 | 0.9853 |
| descubrimiento | ETH | long | 4 | 120 | 16 | 480 | 0.02723 | 0.08 | 0.02087 | 0.9853 |
| descubrimiento | ETH | short | 5 | 84 | 20 | 336 | 0.02669 | 0.08 | 0.03593 | 0.6999 |
| descubrimiento | PAXG | total | 5 | 83.2 | 20 | 332.8 | 0.004787 | 0.01878 | 0.004368 | 0.133 |
| descubrimiento | PAXG | long | 4.5 | 83.4 | 18 | 333.6 | 0.006033 | 0.01878 | 0.004567 | 0.133 |
| descubrimiento | PAXG | short | 5 | 58 | 20 | 232 | 0.00444 | 0.01587 | 0.004368 | 0.08529 |
| verificacion | BTC | total | 3.5 | 74 | 14 | 296 | 0.009689 | 0.08 | 0.008026 | 0.4424 |
| verificacion | BTC | long | 3 | 61 | 12 | 244 | 0.0115 | 0.0545 | 0.008219 | 0.4424 |
| verificacion | BTC | short | 5 | 75.8 | 20 | 303.2 | 0.008394 | 0.08 | 0.007501 | 0.2332 |
| verificacion | ETH | total | 5 | 89.8 | 20 | 359.2 | 0.01877 | 0.08 | 0.01327 | 0.3732 |
| verificacion | ETH | long | 4 | 62.6 | 16 | 250.4 | 0.01877 | 0.07056 | 0.008955 | 0.3732 |
| verificacion | ETH | short | 13 | 100 | 52 | 400 | 0.01751 | 0.08 | 0.01817 | 0.2889 |
| verificacion | PAXG | total | 7 | 86.8 | 28 | 347.2 | 0.00379 | 0.02091 | 0.004213 | 0.1121 |
| verificacion | PAXG | long | 3.5 | 65.5 | 14 | 262 | 0.004504 | 0.01572 | 0.004025 | 0.1121 |
| verificacion | PAXG | short | 9 | 87.4 | 36 | 349.6 | 0.00365 | 0.02091 | 0.004523 | 0.0848 |

**Costo de ruptura y sensibilidad de costo** (descubrimiento; costo de ruptura por lado, en bps).

| Instrumento | Fila | Ruptura (bps) | Ruptura log (bps) | CAGR | CAGR real | Calmar | Sharpe | Exceso timing | Expectativa |
|---|---|---|---|---|---|---|---|---|---|
| BTC | ruptura | 40.54 | 23.08 | - | - | - | - | - | - |
| BTC | sensibilidad {"fee_pct": 0.002, "slippage_pct": 0.001, "per_side": 0.003} | - | - | -0.09797 | -0.154 | -0.134 | 0.1792 | 0.2658 | 0.00212 |
| ETH | ruptura | 52.61 | 24.71 | - | - | - | - | - | - |
| ETH | sensibilidad {"fee_pct": 0.002, "slippage_pct": 0.001, "per_side": 0.003} | - | - | -0.09167 | -0.1588 | -0.1472 | 0.3264 | 0.5764 | 0.004548 |
| PAXG | ruptura | -3.296 | -3.561 | - | - | - | - | - | - |
| PAXG | sensibilidad {"fee_pct": 0.002, "slippage_pct": 0.001, "per_side": 0.003} | - | - | -0.4161 | -0.459 | -0.7283 | -3.22 | -0.8168 | -0.006645 |

**Huecos y reentradas** (velas incompletas, trades a menos de 3 velas de un hueco, conflictos, equity en cero).

| Etapa | Instrumento | Velas incompletas | Trades junto a hueco | Eventos de funding | Conflictos | Equity en cero en |
|---|---|---|---|---|---|---|
| descubrimiento | BTC | 0 | 0 | 2418 | 0 | - |
| descubrimiento | ETH | 0 | 0 | 1686 | 0 | - |
| descubrimiento | PAXG | 11 | 10 | 0 | 0 | - |
| verificacion | BTC | 0 | 0 | 1209 | 0 | - |
| verificacion | ETH | 0 | 0 | 1209 | 0 | - |
| verificacion | PAXG | 1 | 1 | 0 | 0 | - |

Lados en descubrimiento: BTC long: 78 trades; BTC short: 78 trades; ETH long: 49 trades; ETH short: 51 trades; PAXG long: 64 trades; PAXG short: 61 trades.

Criterio 5, par que lo sostuvo: ninguno.

### H3/long

Centro: fsg=12-26-9, P=50.

**Superficie** (Calmar de descubrimiento por celda e instrumento; `C` centro, `v` vecina que cuenta, `i` vecina de un eje inerte, que no cuenta; entre parentesis, trades / stops / liquidaciones).

| Celda | BTC | ETH |
|---|---|---|
| fsg=8-17-9, P=20 | 0.4899 (109/0) | 1.054 (80/0) |
| fsg=8-17-9, P=50 | 1.697 v (120/0) | 0.6672 v (85/0) |
| fsg=8-17-9, P=100 | 0.3433 (151/0) | -0.2787 (98/0) |
| fsg=12-26-9, P=20 | 0.1389 v (84/0) | 0.7771 v (60/0) |
| fsg=12-26-9, P=50 | 0.5902 C (101/0) | 0.7044 C (67/0) |
| fsg=12-26-9, P=100 | 0.1479 v (117/0) | -0.1358 v (80/0) |
| fsg=24-52-18, P=20 | 0.3585 (39/0) | 0.4613 (39/0) |
| fsg=24-52-18, P=50 | 1.314 v (46/0) | 0.3804 v (43/0) |
| fsg=24-52-18, P=100 | 1.006 (57/0) | 0.4626 (51/0) |

**Ejes** (dispersion: minimo y maximo del Calmar a lo largo del eje con el resto en el centro; eje inerte: toda vecina da la misma lista de trades; trades compartidos: fraccion que comparte el centro con cada vecina del eje, `shared_trades_fraction`).

| Eje | Instrumento | Calmar min a max | Inerte | Trades compartidos |
|---|---|---|---|---|
| fsg | BTC | 0.5902 a 1.697 | no | 0.04 / 0.00 |
| fsg | ETH | 0.3804 a 0.7044 | no | 0.07 / 0.01 |
| P | BTC | 0.1389 a 0.5902 | no | 0.65 / 0.72 |
| P | ETH | -0.1358 a 0.7771 | no | 0.74 / 0.61 |

**Set completo del centro, descubrimiento, BTCUSDT** (a exposicion 1, con costos y funding; "CAGR real" es el CAGR deflactado con `CPIAUCSL`; "-" donde el registro no lo trae).

| Fila | CAGR | CAGR real | Max DD | DD adverso | Calmar | Sharpe | Plano (dias) | Exceso timing | n | Expectativa | PF | Acierto | Payoff | Racha perdidas | Funding |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| total | 0.1956 | 0.1283 | 0.3314 | 0.3337 | 0.5902 | 0.6946 | 567.8 | 0.2415 | 101 | 0.005372 | 1.347 | 0.3663 | 2.331 | 9 | 0.2027 |
| long | - | - | - | - | - | - | - | 0.2415 | 101 | 0.005372 | 1.347 | 0.3663 | 2.331 | 9 | 0.2027 |
| long_sin_funding | 0.3017 | 0.2284 | 0.2643 | - | 1.141 | 0.9441 | 362.3 | 0.3361 | 101 | 0.007376 | 1.498 | 0.396 | 2.285 | 7 | 0 |
| bench: 50_50 (gate) | 0.529 | 0.4429 | 0.4405 | - | 1.201 | 1.318 | 269 | - | - | - | - | - | - | - | - |
| bench: bh_oro | 0.01851 | -0.03876 | 0.1848 | - | 0.1002 | 0.1946 | 728 | - | - | - | - | - | - | - | - |
| bench: bh_btc | 0.6749 | 0.5806 | 0.7191 | - | 0.9386 | 1.076 | 269 | - | - | - | - | - | - | - | - |
| bench: cripto_eq | 1.417 | 1.281 | 0.7873 | - | 1.8 | 1.442 | 269 | - | - | - | - | - | - | - | - |
| bench: sp500 | 0.1762 | 0.1101 | 0.2355 | - | 0.7482 | 0.9577 | 213 | - | - | - | - | - | - | - | - |
| bench: letras | 0.002957 | -0.05344 | 0 | - | +inf | 7.417 | 4 | - | - | - | - | - | - | - | - |
| bench: trivial | 0.5077 | 0.4228 | 0.6437 | - | 0.7887 | 1.029 | 478 | - | - | - | - | - | - | - | - |
| bench: solo_filtro | 0.7379 | 0.64 | 0.4627 | 0.4676 | 1.595 | 1.279 | 269 | 0.8657 | 21 | 0.149 | 5.103 | 0.2381 | 16.33 | 7 | 1.138 |

**Set completo del centro, descubrimiento, ETHUSDT** (a exposicion 1, con costos y funding; "CAGR real" es el CAGR deflactado con `CPIAUCSL`; "-" donde el registro no lo trae).

| Fila | CAGR | CAGR real | Max DD | DD adverso | Calmar | Sharpe | Plano (dias) | Exceso timing | n | Expectativa | PF | Acierto | Payoff | Racha perdidas | Funding |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| total | 0.2682 | 0.1751 | 0.3808 | 0.3865 | 0.7044 | 0.7277 | 458.2 | 0.2583 | 67 | 0.008809 | 1.395 | 0.4328 | 1.827 | 6 | 0.2157 |
| long | - | - | - | - | - | - | - | 0.2583 | 67 | 0.008809 | 1.395 | 0.4328 | 1.827 | 6 | 0.2157 |
| long_sin_funding | 0.4295 | 0.3246 | 0.359 | - | 1.196 | 0.9747 | 458.2 | 0.368 | 67 | 0.01202 | 1.552 | 0.4478 | 1.915 | 6 | 0 |
| bench: 50_50 (gate) | 0.1983 | 0.1103 | 0.4405 | - | 0.4502 | 0.6574 | 269 | - | - | - | - | - | - | - | - |
| bench: bh_oro | -0.01852 | -0.0905 | 0.1724 | - | -0.1074 | -0.0634 | 423 | - | - | - | - | - | - | - | - |
| bench: bh_btc | 0.1008 | 0.01993 | 0.7191 | - | 0.1402 | 0.5091 | 269 | - | - | - | - | - | - | - | - |
| bench: cripto_eq | 0.8223 | 0.6885 | 0.7873 | - | 1.045 | 1.112 | 269 | - | - | - | - | - | - | - | - |
| bench: sp500 | 0.08021 | 0.0009837 | 0.2355 | - | 0.3405 | 0.5214 | 213 | - | - | - | - | - | - | - | - |
| bench: letras | 0.00369 | -0.06993 | 0 | - | +inf | 7.943 | 4 | - | - | - | - | - | - | - | - |
| bench: trivial | 0.1037 | 0.02262 | 0.6437 | - | 0.1611 | 0.4524 | 478 | - | - | - | - | - | - | - | - |
| bench: solo_filtro | 0.05811 | -0.01962 | 0.5002 | 0.6983 | 0.1162 | 0.4008 | 450 | -0.1575 | 17 | 0.01051 | 1.3 | 0.2353 | 4.226 | 8 | 0.2429 |

**Set completo del centro, verificacion, BTCUSDT** (a exposicion 1, con costos y funding; "CAGR real" es el CAGR deflactado con `CPIAUCSL`; "-" donde el registro no lo trae).

| Fila | CAGR | CAGR real | Max DD | DD adverso | Calmar | Sharpe | Plano (dias) | Exceso timing | n | Expectativa | PF | Acierto | Payoff | Racha perdidas | Funding |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| total | 0.0507 | 0.01751 | 0.2033 | 0.2082 | 0.2494 | 0.3434 | 226.3 | 0.03996 | 34 | 0.002609 | 1.236 | 0.2353 | 4.016 | 9 | 0.01583 |
| long | - | - | - | - | - | - | - | 0.03996 | 34 | 0.002609 | 1.236 | 0.2353 | 4.016 | 9 | 0.01583 |
| long_sin_funding | 0.06473 | 0.0311 | 0.1961 | - | 0.3301 | 0.4087 | 226.3 | 0.04485 | 34 | 0.003074 | 1.284 | 0.2353 | 4.173 | 9 | 0 |
| bench: 50_50 (gate) | 0.1255 | 0.08989 | 0.2073 | - | 0.6052 | 0.5868 | 169 | - | - | - | - | - | - | - | - |
| bench: bh_oro | 0.02523 | -0.007177 | 0.09973 | - | 0.253 | 0.2454 | 148 | - | - | - | - | - | - | - | - |
| bench: bh_btc | 0.1315 | 0.09574 | 0.3543 | - | 0.3712 | 0.4973 | 188 | - | - | - | - | - | - | - | - |
| bench: cripto_eq | 0.0739 | 0.03996 | 0.4153 | - | 0.1779 | 0.4361 | 220 | - | - | - | - | - | - | - | - |
| bench: sp500 | 0.02715 | -0.005315 | 0.1691 | - | 0.1605 | 0.2388 | 300 | - | - | - | - | - | - | - | - |
| bench: letras | 0.04649 | 0.01341 | 0 | - | +inf | 24.62 | 4 | - | - | - | - | - | - | - | - |
| bench: trivial | 0.2622 | 0.2223 | 0.1889 | - | 1.389 | 0.863 | 162 | - | - | - | - | - | - | - | - |
| bench: solo_filtro | 0.1504 | 0.114 | 0.2001 | 0.2589 | 0.7515 | 0.6009 | 169 | 0.1265 | 10 | 0.02251 | 1.898 | 0.3 | 4.428 | 4 | 0.04161 |

**Set completo del centro, verificacion, ETHUSDT** (a exposicion 1, con costos y funding; "CAGR real" es el CAGR deflactado con `CPIAUCSL`; "-" donde el registro no lo trae).

| Fila | CAGR | CAGR real | Max DD | DD adverso | Calmar | Sharpe | Plano (dias) | Exceso timing | n | Expectativa | PF | Acierto | Payoff | Racha perdidas | Funding |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| total | 0.03082 | -0.001737 | 0.1867 | 0.1924 | 0.1651 | 0.2461 | 252.2 | 0.0413 | 40 | 0.001571 | 1.128 | 0.4 | 1.692 | 5 | 0.01725 |
| long | - | - | - | - | - | - | - | 0.0413 | 40 | 0.001571 | 1.128 | 0.4 | 1.692 | 5 | 0.01725 |
| long_sin_funding | 0.04585 | 0.01281 | 0.1809 | - | 0.2534 | 0.3109 | 252.2 | 0.05165 | 40 | 0.002002 | 1.165 | 0.4 | 1.747 | 5 | 0 |
| bench: 50_50 (gate) | 0.1255 | 0.08989 | 0.2073 | - | 0.6052 | 0.5868 | 169 | - | - | - | - | - | - | - | - |
| bench: bh_oro | 0.02523 | -0.007177 | 0.09973 | - | 0.253 | 0.2454 | 148 | - | - | - | - | - | - | - | - |
| bench: bh_btc | 0.1315 | 0.09574 | 0.3543 | - | 0.3712 | 0.4973 | 188 | - | - | - | - | - | - | - | - |
| bench: cripto_eq | 0.0739 | 0.03996 | 0.4153 | - | 0.1779 | 0.4361 | 220 | - | - | - | - | - | - | - | - |
| bench: sp500 | 0.02715 | -0.005315 | 0.1691 | - | 0.1605 | 0.2388 | 300 | - | - | - | - | - | - | - | - |
| bench: letras | 0.04649 | 0.01341 | 0 | - | +inf | 24.62 | 4 | - | - | - | - | - | - | - | - |
| bench: trivial | 0.2622 | 0.2223 | 0.1889 | - | 1.389 | 0.863 | 162 | - | - | - | - | - | - | - | - |
| bench: solo_filtro | -0.06198 | -0.09163 | 0.2751 | 0.2809 | -0.2253 | 0.014 | 167 | -0.042 | 11 | -0.003342 | 0.8924 | 0.1818 | 4.016 | 7 | 0.03878 |

**Funding por lado, y el lado comprado con y sin funding** (misma lista de trades).

| Etapa | Instrumento | Bloque | Funding pagado (fraccion) | Expectativa | Exceso timing |
|---|---|---|---|---|---|
| descubrimiento | BTC | long | 0.2027 | 0.005372 | 0.2415 |
| descubrimiento | BTC | long_sin_funding | 0 | 0.007376 | 0.3361 |
| descubrimiento | ETH | long | 0.2157 | 0.008809 | 0.2583 |
| descubrimiento | ETH | long_sin_funding | 0 | 0.01202 | 0.368 |
| verificacion | BTC | long | 0.01583 | 0.002609 | 0.03996 |
| verificacion | BTC | long_sin_funding | 0 | 0.003074 | 0.04485 |
| verificacion | ETH | long | 0.01725 | 0.001571 | 0.0413 |
| verificacion | ETH | long_sin_funding | 0 | 0.002002 | 0.05165 |

**CAGR al DD objetivo** (20% y 33%; exposicion, CAGR y DD que se alcanzan; `reached` si llega).

| Etapa | Instrumento | Bloque | DD objetivo | Exposicion | CAGR | Max DD | Alcanza |
|---|---|---|---|---|---|---|---|
| descubrimiento | BTC | total | 20% | 0.5812 | 0.1231 | 0.1995 | si |
| descubrimiento | BTC | total | 33% | 0.9938 | 0.1946 | 0.3296 | si |
| descubrimiento | BTC | long_sin_funding | 20% | 0.7375 | 0.2271 | 0.2 | si |
| descubrimiento | BTC | long_sin_funding | 33% | 1 | 0.3017 | 0.2643 | no |
| descubrimiento | ETH | total | 20% | 0.4875 | 0.1562 | 0.2002 | si |
| descubrimiento | ETH | total | 33% | 0.8438 | 0.2403 | 0.329 | si |
| descubrimiento | ETH | long_sin_funding | 20% | 0.5062 | 0.237 | 0.2001 | si |
| descubrimiento | ETH | long_sin_funding | 33% | 0.9031 | 0.3956 | 0.3303 | si |
| verificacion | BTC | total | 20% | 0.9812 | 0.05021 | 0.1999 | si |
| verificacion | BTC | total | 33% | 1 | 0.0507 | 0.2033 | no |
| verificacion | BTC | long_sin_funding | 20% | 1 | 0.06473 | 0.1961 | no |
| verificacion | BTC | long_sin_funding | 33% | 1 | 0.06473 | 0.1961 | no |
| verificacion | ETH | total | 20% | 1 | 0.03082 | 0.1867 | no |
| verificacion | ETH | total | 33% | 1 | 0.03082 | 0.1867 | no |
| verificacion | ETH | long_sin_funding | 20% | 1 | 0.04585 | 0.1809 | no |
| verificacion | ETH | long_sin_funding | 33% | 1 | 0.04585 | 0.1809 | no |

**Perfil del trade** (sin los `end`; solo precio).

| Etapa | Instrumento | Bloque | bars_median | bars_p90 | hours_median | hours_p90 | mae_median | mae_max | mfe_median | mfe_max |
|---|---|---|---|---|---|---|---|---|---|---|
| descubrimiento | BTC | total | 10 | 22 | 40 | 88 | 0.02007 | 0.1875 | 0.02792 | 0.2324 |
| descubrimiento | BTC | long | 10 | 22 | 40 | 88 | 0.02007 | 0.1875 | 0.02792 | 0.2324 |
| descubrimiento | ETH | total | 10 | 22.8 | 40 | 91.2 | 0.02775 | 0.1282 | 0.03638 | 0.6516 |
| descubrimiento | ETH | long | 10 | 22.8 | 40 | 91.2 | 0.02775 | 0.1282 | 0.03638 | 0.6516 |
| verificacion | BTC | total | 10 | 30.8 | 40 | 123.2 | 0.01334 | 0.05855 | 0.02282 | 0.2581 |
| verificacion | BTC | long | 10 | 30.8 | 40 | 123.2 | 0.01334 | 0.05855 | 0.02282 | 0.2581 |
| verificacion | ETH | total | 8.5 | 24 | 34 | 96 | 0.02005 | 0.06845 | 0.02285 | 0.184 |
| verificacion | ETH | long | 8.5 | 24 | 34 | 96 | 0.02005 | 0.06845 | 0.02285 | 0.184 |

**Costo de ruptura y sensibilidad de costo** (descubrimiento; costo de ruptura por lado, en bps).

| Instrumento | Fila | Ruptura (bps) | Ruptura log (bps) | CAGR | CAGR real | Calmar | Sharpe | Exceso timing | Expectativa |
|---|---|---|---|---|---|---|---|---|---|
| BTC | ruptura | 41.69 | 35.91 | - | - | - | - | - | - |
| BTC | sensibilidad {"fee_pct": 0.002, "slippage_pct": 0.001, "per_side": 0.003} | - | - | 0.04664 | -0.01223 | 0.105 | 0.3023 | -0.06551 | 0.002351 |
| ETH | ruptura | 58.62 | 43.71 | - | - | - | - | - | - |
| ETH | sensibilidad {"fee_pct": 0.002, "slippage_pct": 0.001, "per_side": 0.003} | - | - | 0.1193 | 0.03713 | 0.2615 | 0.4655 | 0.05355 | 0.005775 |

**Huecos y reentradas** (velas incompletas, trades a menos de 3 velas de un hueco, conflictos, equity en cero).

| Etapa | Instrumento | Velas incompletas | Trades junto a hueco | Eventos de funding | Conflictos | Equity en cero en |
|---|---|---|---|---|---|---|
| descubrimiento | BTC | 0 | 0 | 2528 | 0 | - |
| descubrimiento | ETH | 0 | 0 | 1796 | 0 | - |
| verificacion | BTC | 0 | 0 | 1264 | 0 | - |
| verificacion | ETH | 0 | 0 | 1264 | 0 | - |

Criterio 5, par que lo sostuvo: ninguno.

**Solo el filtro** (benchmark informativo en la misma ventana).

| Instrumento | Etapa | Variante | CAGR | CAGR real | Calmar | Sharpe | Exceso timing | n |
|---|---|---|---|---|---|---|---|---|
| BTC | descubrimiento | long | 0.7379 | 0.64 | 1.595 | 1.279 | 0.8657 | 21 |
| BTC | verificacion | long | 0.1504 | 0.114 | 0.7515 | 0.6009 | 0.1265 | 10 |
| ETH | descubrimiento | long | 0.05811 | -0.01962 | 0.1162 | 0.4008 | -0.1575 | 17 |
| ETH | verificacion | long | -0.06198 | -0.09163 | -0.2253 | 0.014 | -0.042 | 11 |

### H3/both

Centro: fsg=24-52-18, P=50.

**Superficie** (Calmar de descubrimiento por celda e instrumento; `C` centro, `v` vecina que cuenta, `i` vecina de un eje inerte, que no cuenta; entre parentesis, trades / stops / liquidaciones).

| Celda | BTC | ETH |
|---|---|---|
| fsg=8-17-9, P=20 | -0.4073 (208/0) | -0.2281 (153/0) |
| fsg=8-17-9, P=50 | -0.0581 (237/0) | -0.1976 (163/0) |
| fsg=8-17-9, P=100 | -0.246 (247/0) | -0.4373 (168/0) |
| fsg=12-26-9, P=20 | -0.4369 (157/0) | -0.1284 (119/0) |
| fsg=12-26-9, P=50 | -0.07046 v (184/0) | 0.007917 v (128/0) |
| fsg=12-26-9, P=100 | -0.2033 (193/0) | -0.3256 (133/0) |
| fsg=24-52-18, P=20 | -0.2951 v (79/0) | 0.8162 v (63/0) |
| fsg=24-52-18, P=50 | 0.3558 C (90/0) | 1.001 C (69/0) |
| fsg=24-52-18, P=100 | 0.2756 v (97/0) | 2.072 v (72/0) |

**Ejes** (dispersion: minimo y maximo del Calmar a lo largo del eje con el resto en el centro; eje inerte: toda vecina da la misma lista de trades; trades compartidos: fraccion que comparte el centro con cada vecina del eje, `shared_trades_fraction`).

| Eje | Instrumento | Calmar min a max | Inerte | Trades compartidos |
|---|---|---|---|---|
| fsg | BTC | -0.07046 a 0.3558 | no | 0.00 |
| fsg | ETH | -0.1976 a 1.001 | no | 0.02 |
| P | BTC | -0.2951 a 0.3558 | no | 0.69 / 0.63 |
| P | ETH | 0.8162 a 2.072 | no | 0.76 / 0.61 |

**Set completo del centro, descubrimiento, BTCUSDT** (a exposicion 1, con costos y funding; "CAGR real" es el CAGR deflactado con `CPIAUCSL`; "-" donde el registro no lo trae).

| Fila | CAGR | CAGR real | Max DD | DD adverso | Calmar | Sharpe | Plano (dias) | Exceso timing | n | Expectativa | PF | Acierto | Payoff | Racha perdidas | Funding |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| total | 0.2047 | 0.1369 | 0.5754 | 0.5784 | 0.3558 | 0.6463 | 478.2 | 0.5622 | 90 | 0.00745 | 1.339 | 0.3333 | 2.679 | 11 | 0.2295 |
| long | - | - | - | - | - | - | - | 0.5745 | 46 | 0.01908 | 2.037 | 0.413 | 2.895 | 8 | 0.24 |
| short | - | - | - | - | - | - | - | -0.0123 | 44 | -0.004707 | 0.8166 | 0.25 | 2.45 | 7 | -0.01045 |
| long_sin_funding | - | - | - | - | - | - | - | 0.6992 | 46 | 0.02429 | 2.414 | 0.4348 | 3.139 | 8 | 0 |
| bench: 50_50 (gate) | 0.529 | 0.4429 | 0.4405 | - | 1.201 | 1.318 | 269 | - | - | - | - | - | - | - | - |
| bench: bh_oro | 0.01851 | -0.03876 | 0.1848 | - | 0.1002 | 0.1946 | 728 | - | - | - | - | - | - | - | - |
| bench: bh_btc | 0.6749 | 0.5806 | 0.7191 | - | 0.9386 | 1.076 | 269 | - | - | - | - | - | - | - | - |
| bench: cripto_eq | 1.417 | 1.281 | 0.7873 | - | 1.8 | 1.442 | 269 | - | - | - | - | - | - | - | - |
| bench: sp500 | 0.1762 | 0.1101 | 0.2355 | - | 0.7482 | 0.9577 | 213 | - | - | - | - | - | - | - | - |
| bench: letras | 0.002957 | -0.05344 | 0 | - | +inf | 7.417 | 4 | - | - | - | - | - | - | - | - |
| bench: trivial | 0.5077 | 0.4228 | 0.6437 | - | 0.7887 | 1.029 | 478 | - | - | - | - | - | - | - | - |
| bench: solo_filtro | 0.8142 | 0.712 | 0.4929 | 0.5129 | 1.652 | 1.239 | 194 | 1.835 | 42 | 0.08103 | 3.246 | 0.1905 | 13.79 | 9 | 1.081 |

**Set completo del centro, descubrimiento, ETHUSDT** (a exposicion 1, con costos y funding; "CAGR real" es el CAGR deflactado con `CPIAUCSL`; "-" donde el registro no lo trae).

| Fila | CAGR | CAGR real | Max DD | DD adverso | Calmar | Sharpe | Plano (dias) | Exceso timing | n | Expectativa | PF | Acierto | Payoff | Racha perdidas | Funding |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| total | 0.4177 | 0.3137 | 0.4172 | 0.4243 | 1.001 | 0.892 | 397.3 | 0.817 | 69 | 0.01422 | 1.497 | 0.3043 | 3.421 | 12 | 0.2117 |
| long | - | - | - | - | - | - | - | 0.1106 | 43 | 0.01125 | 1.419 | 0.2558 | 4.129 | 11 | 0.2159 |
| short | - | - | - | - | - | - | - | 0.7063 | 26 | 0.01913 | 1.605 | 0.3846 | 2.568 | 6 | -0.004183 |
| long_sin_funding | - | - | - | - | - | - | - | 0.2163 | 43 | 0.01626 | 1.65 | 0.2791 | 4.262 | 11 | 0 |
| bench: 50_50 (gate) | 0.1983 | 0.1103 | 0.4405 | - | 0.4502 | 0.6574 | 269 | - | - | - | - | - | - | - | - |
| bench: bh_oro | -0.01852 | -0.0905 | 0.1724 | - | -0.1074 | -0.0634 | 423 | - | - | - | - | - | - | - | - |
| bench: bh_btc | 0.1008 | 0.01993 | 0.7191 | - | 0.1402 | 0.5091 | 269 | - | - | - | - | - | - | - | - |
| bench: cripto_eq | 0.8223 | 0.6885 | 0.7873 | - | 1.045 | 1.112 | 269 | - | - | - | - | - | - | - | - |
| bench: sp500 | 0.08021 | 0.0009837 | 0.2355 | - | 0.3405 | 0.5214 | 213 | - | - | - | - | - | - | - | - |
| bench: letras | 0.00369 | -0.06993 | 0 | - | +inf | 7.943 | 4 | - | - | - | - | - | - | - | - |
| bench: trivial | 0.1037 | 0.02262 | 0.6437 | - | 0.1611 | 0.4524 | 478 | - | - | - | - | - | - | - | - |
| bench: solo_filtro | -0.1223 | -0.1868 | 0.5988 | 0.6983 | -0.2042 | 0.2453 | 450 | 0.5999 | 35 | 0.00248 | 1.052 | 0.2286 | 3.55 | 10 | 0.2049 |

**Set completo del centro, verificacion, BTCUSDT** (a exposicion 1, con costos y funding; "CAGR real" es el CAGR deflactado con `CPIAUCSL`; "-" donde el registro no lo trae).

| Fila | CAGR | CAGR real | Max DD | DD adverso | Calmar | Sharpe | Plano (dias) | Exceso timing | n | Expectativa | PF | Acierto | Payoff | Racha perdidas | Funding |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| total | -0.1882 | -0.2138 | 0.2829 | 0.2851 | -0.6651 | -0.7466 | 418.5 | -0.1902 | 38 | -0.005656 | 0.6487 | 0.2632 | 1.816 | 10 | -0.0001455 |
| long | - | - | - | - | - | - | - | -0.068 | 15 | -0.002824 | 0.8379 | 0.2667 | 2.304 | 4 | 0.01011 |
| short | - | - | - | - | - | - | - | -0.1222 | 23 | -0.007503 | 0.5076 | 0.2609 | 1.438 | 9 | -0.01025 |
| long_sin_funding | - | - | - | - | - | - | - | -0.06514 | 15 | -0.002151 | 0.8739 | 0.2667 | 2.403 | 4 | 0 |
| bench: 50_50 (gate) | 0.1255 | 0.08989 | 0.2073 | - | 0.6052 | 0.5868 | 169 | - | - | - | - | - | - | - | - |
| bench: bh_oro | 0.02523 | -0.007177 | 0.09973 | - | 0.253 | 0.2454 | 148 | - | - | - | - | - | - | - | - |
| bench: bh_btc | 0.1315 | 0.09574 | 0.3543 | - | 0.3712 | 0.4973 | 188 | - | - | - | - | - | - | - | - |
| bench: cripto_eq | 0.0739 | 0.03996 | 0.4153 | - | 0.1779 | 0.4361 | 220 | - | - | - | - | - | - | - | - |
| bench: sp500 | 0.02715 | -0.005315 | 0.1691 | - | 0.1605 | 0.2388 | 300 | - | - | - | - | - | - | - | - |
| bench: letras | 0.04649 | 0.01341 | 0 | - | +inf | 24.62 | 4 | - | - | - | - | - | - | - | - |
| bench: trivial | 0.2622 | 0.2223 | 0.1889 | - | 1.389 | 0.863 | 162 | - | - | - | - | - | - | - | - |
| bench: solo_filtro | 0.08866 | 0.05424 | 0.3159 | 0.3789 | 0.2807 | 0.4124 | 150 | 0.2606 | 21 | 0.008313 | 1.371 | 0.381 | 2.228 | 4 | 0.01874 |

**Set completo del centro, verificacion, ETHUSDT** (a exposicion 1, con costos y funding; "CAGR real" es el CAGR deflactado con `CPIAUCSL`; "-" donde el registro no lo trae).

| Fila | CAGR | CAGR real | Max DD | DD adverso | Calmar | Sharpe | Plano (dias) | Exceso timing | n | Expectativa | PF | Acierto | Payoff | Racha perdidas | Funding |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| total | -0.3478 | -0.3684 | 0.4939 | 0.4956 | -0.7041 | -1.204 | 412.7 | -0.4303 | 43 | -0.01072 | 0.4683 | 0.3023 | 1.081 | 6 | 0.008767 |
| long | - | - | - | - | - | - | - | -0.252 | 20 | -0.01201 | 0.4668 | 0.25 | 1.401 | 6 | 0.01314 |
| short | - | - | - | - | - | - | - | -0.1783 | 23 | -0.009593 | 0.4699 | 0.3478 | 0.881 | 5 | -0.004368 |
| long_sin_funding | - | - | - | - | - | - | - | -0.2447 | 20 | -0.01135 | 0.4883 | 0.25 | 1.465 | 6 | 0 |
| bench: 50_50 (gate) | 0.1255 | 0.08989 | 0.2073 | - | 0.6052 | 0.5868 | 169 | - | - | - | - | - | - | - | - |
| bench: bh_oro | 0.02523 | -0.007177 | 0.09973 | - | 0.253 | 0.2454 | 148 | - | - | - | - | - | - | - | - |
| bench: bh_btc | 0.1315 | 0.09574 | 0.3543 | - | 0.3712 | 0.4973 | 188 | - | - | - | - | - | - | - | - |
| bench: cripto_eq | 0.0739 | 0.03996 | 0.4153 | - | 0.1779 | 0.4361 | 220 | - | - | - | - | - | - | - | - |
| bench: sp500 | 0.02715 | -0.005315 | 0.1691 | - | 0.1605 | 0.2388 | 300 | - | - | - | - | - | - | - | - |
| bench: letras | 0.04649 | 0.01341 | 0 | - | +inf | 24.62 | 4 | - | - | - | - | - | - | - | - |
| bench: trivial | 0.2622 | 0.2223 | 0.1889 | - | 1.389 | 0.863 | 162 | - | - | - | - | - | - | - | - |
| bench: solo_filtro | -0.2033 | -0.2285 | 0.3894 | 0.397 | -0.522 | -0.1642 | 173 | -0.04925 | 23 | -0.008725 | 0.7205 | 0.2174 | 2.594 | 14 | 0.03842 |

**Funding por lado, y el lado comprado con y sin funding** (misma lista de trades).

| Etapa | Instrumento | Bloque | Funding pagado (fraccion) | Expectativa | Exceso timing |
|---|---|---|---|---|---|
| descubrimiento | BTC | long | 0.24 | 0.01908 | 0.5745 |
| descubrimiento | BTC | short | -0.01045 | -0.004707 | -0.0123 |
| descubrimiento | BTC | long_sin_funding | 0 | 0.02429 | 0.6992 |
| descubrimiento | ETH | long | 0.2159 | 0.01125 | 0.1106 |
| descubrimiento | ETH | short | -0.004183 | 0.01913 | 0.7063 |
| descubrimiento | ETH | long_sin_funding | 0 | 0.01626 | 0.2163 |
| verificacion | BTC | long | 0.01011 | -0.002824 | -0.068 |
| verificacion | BTC | short | -0.01025 | -0.007503 | -0.1222 |
| verificacion | BTC | long_sin_funding | 0 | -0.002151 | -0.06514 |
| verificacion | ETH | long | 0.01314 | -0.01201 | -0.252 |
| verificacion | ETH | short | -0.004368 | -0.009593 | -0.1783 |
| verificacion | ETH | long_sin_funding | 0 | -0.01135 | -0.2447 |

**CAGR al DD objetivo** (20% y 33%; exposicion, CAGR y DD que se alcanzan; `reached` si llega).

| Etapa | Instrumento | Bloque | DD objetivo | Exposicion | CAGR | Max DD | Alcanza |
|---|---|---|---|---|---|---|---|
| descubrimiento | BTC | total | 20% | 0.2688 | 0.07256 | 0.1994 | si |
| descubrimiento | BTC | total | 33% | 0.4812 | 0.1214 | 0.3309 | si |
| descubrimiento | ETH | total | 20% | 0.4188 | 0.2247 | 0.1993 | si |
| descubrimiento | ETH | total | 33% | 0.7469 | 0.3533 | 0.3295 | si |
| verificacion | BTC | total | 20% | 0.6813 | -0.1283 | 0.1995 | si |
| verificacion | BTC | total | 33% | 1 | -0.1882 | 0.2829 | no |
| verificacion | ETH | total | 20% | 0.3344 | -0.1277 | 0.1996 | si |
| verificacion | ETH | total | 33% | 0.5969 | -0.2199 | 0.3303 | si |

**Perfil del trade** (sin los `end`; solo precio).

| Etapa | Instrumento | Bloque | bars_median | bars_p90 | hours_median | hours_p90 | mae_median | mae_max | mfe_median | mfe_max |
|---|---|---|---|---|---|---|---|---|---|---|
| descubrimiento | BTC | total | 15.5 | 44.2 | 62 | 176.8 | 0.02501 | 0.1517 | 0.03891 | 0.416 |
| descubrimiento | BTC | long | 20.5 | 53 | 82 | 212 | 0.02267 | 0.1517 | 0.0491 | 0.4049 |
| descubrimiento | BTC | short | 12.5 | 37.7 | 50 | 150.8 | 0.0325 | 0.1073 | 0.0237 | 0.416 |
| descubrimiento | ETH | total | 17 | 39.2 | 68 | 156.8 | 0.0352 | 0.1822 | 0.04762 | 0.6776 |
| descubrimiento | ETH | long | 15 | 31.6 | 60 | 126.4 | 0.0352 | 0.1389 | 0.03983 | 0.6776 |
| descubrimiento | ETH | short | 20 | 45 | 80 | 180 | 0.03502 | 0.1822 | 0.0551 | 0.4133 |
| verificacion | BTC | total | 16 | 39.9 | 64 | 159.6 | 0.01962 | 0.07703 | 0.01806 | 0.1649 |
| verificacion | BTC | long | 15 | 34 | 60 | 136 | 0.02692 | 0.07703 | 0.01875 | 0.1649 |
| verificacion | BTC | short | 17 | 41.4 | 68 | 165.6 | 0.01762 | 0.05157 | 0.01737 | 0.1644 |
| verificacion | ETH | total | 19 | 35.6 | 76 | 142.4 | 0.01909 | 0.1101 | 0.02736 | 0.1896 |
| verificacion | ETH | long | 22 | 31.3 | 88 | 125.2 | 0.02677 | 0.1101 | 0.0273 | 0.1292 |
| verificacion | ETH | short | 18 | 36 | 72 | 144 | 0.01674 | 0.09559 | 0.02736 | 0.1896 |

**Costo de ruptura y sensibilidad de costo** (descubrimiento; costo de ruptura por lado, en bps).

| Instrumento | Fila | Ruptura (bps) | Ruptura log (bps) | CAGR | CAGR real | Calmar | Sharpe | Exceso timing | Expectativa |
|---|---|---|---|---|---|---|---|---|---|
| BTC | ruptura | 51.91 | 38.7 | - | - | - | - | - | - |
| BTC | sensibilidad {"fee_pct": 0.002, "slippage_pct": 0.001, "per_side": 0.003} | - | - | 0.07083 | 0.01059 | 0.1135 | 0.3722 | 0.2904 | 0.004419 |
| ETH | ruptura | 85.7 | 56.4 | - | - | - | - | - | - |
| ETH | sensibilidad {"fee_pct": 0.002, "slippage_pct": 0.001, "per_side": 0.003} | - | - | 0.2495 | 0.1578 | 0.527 | 0.6671 | 0.61 | 0.01119 |

**Huecos y reentradas** (velas incompletas, trades a menos de 3 velas de un hueco, conflictos, equity en cero).

| Etapa | Instrumento | Velas incompletas | Trades junto a hueco | Eventos de funding | Conflictos | Equity en cero en |
|---|---|---|---|---|---|---|
| descubrimiento | BTC | 0 | 0 | 2528 | 0 | - |
| descubrimiento | ETH | 0 | 0 | 1796 | 0 | - |
| verificacion | BTC | 0 | 0 | 1264 | 0 | - |
| verificacion | ETH | 0 | 0 | 1264 | 0 | - |

Lados en descubrimiento: BTC long: 46 trades; BTC short: 44 trades; ETH long: 43 trades; ETH short: 26 trades.

Criterio 5, par que lo sostuvo: ninguno.

**Solo el filtro** (benchmark informativo en la misma ventana).

| Instrumento | Etapa | Variante | CAGR | CAGR real | Calmar | Sharpe | Exceso timing | n |
|---|---|---|---|---|---|---|---|---|
| BTC | descubrimiento | both | 0.8142 | 0.712 | 1.652 | 1.239 | 1.835 | 42 |
| BTC | verificacion | both | 0.08866 | 0.05424 | 0.2807 | 0.4124 | 0.2606 | 21 |
| ETH | descubrimiento | both | -0.1223 | -0.1868 | -0.2042 | 0.2453 | 0.5999 | 35 |
| ETH | verificacion | both | -0.2033 | -0.2285 | -0.522 | -0.1642 | -0.04925 | 23 |

### H4/long

Centro: R=14, O=35, S=0.05.

**Superficie** (Calmar de descubrimiento por celda e instrumento; `C` centro, `v` vecina que cuenta, `i` vecina de un eje inerte, que no cuenta; entre parentesis, trades / stops / liquidaciones).

| Celda | BTC | ETH |
|---|---|---|
| R=7, O=25, S=0.03 | -0.5194 (65/36) | -0.653 (53/34) |
| R=7, O=25, S=0.05 | -0.5002 (56/19) | -0.603 (50/19) |
| R=7, O=25, S=0.08 | -0.4834 (53/9) | -0.6142 (45/12) |
| R=7, O=30, S=0.03 | -0.5363 (117/57) | -0.7082 (106/62) |
| R=7, O=30, S=0.05 | -0.5091 (98/30) | -0.6807 (93/33) |
| R=7, O=30, S=0.08 | -0.5066 (91/14) | -0.6894 (83/20) |
| R=7, O=35, S=0.03 | -0.6171 (197/92) | -0.7504 (174/94) |
| R=7, O=35, S=0.05 | -0.577 (162/45) | -0.7471 (145/52) |
| R=7, O=35, S=0.08 | -0.5805 (147/23) | -0.7425 (127/29) |
| R=10, O=25, S=0.03 | -0.463 (43/24) | -0.5867 (29/22) |
| R=10, O=25, S=0.05 | -0.4621 (36/14) | -0.5059 (28/13) |
| R=10, O=25, S=0.08 | -0.4385 (35/8) | -0.5657 (27/10) |
| R=10, O=30, S=0.03 | -0.5066 (85/47) | -0.6424 (70/45) |
| R=10, O=30, S=0.05 | -0.4483 (68/24) | -0.6197 (63/28) |
| R=10, O=30, S=0.08 | -0.4433 (63/13) | -0.6301 (57/18) |
| R=10, O=35, S=0.03 | -0.5767 (147/80) | -0.7051 (128/78) |
| R=10, O=35, S=0.05 | -0.5431 v (116/42) | -0.6925 v (102/43) |
| R=10, O=35, S=0.08 | -0.548 (101/22) | -0.6617 (89/25) |
| R=14, O=25, S=0.03 | -0.444 (19/15) | -0.5116 (17/13) |
| R=14, O=25, S=0.05 | -0.4286 (16/10) | -0.3271 (16/7) |
| R=14, O=25, S=0.08 | -0.3182 (16/5) | -0.404 (15/5) |
| R=14, O=30, S=0.03 | -0.4857 (57/37) | -0.5042 (37/26) |
| R=14, O=30, S=0.05 | -0.4321 v (44/19) | -0.4722 v (33/17) |
| R=14, O=30, S=0.08 | -0.4129 (39/11) | -0.5874 (31/14) |
| R=14, O=35, S=0.03 | -0.5221 v (109/65) | -0.6385 v (92/61) |
| R=14, O=35, S=0.05 | -0.4952 C (84/36) | -0.5826 C (74/35) |
| R=14, O=35, S=0.08 | -0.4596 v (71/17) | -0.6184 v (64/22) |

**Ejes** (dispersion: minimo y maximo del Calmar a lo largo del eje con el resto en el centro; eje inerte: toda vecina da la misma lista de trades; trades compartidos: fraccion que comparte el centro con cada vecina del eje, `shared_trades_fraction`).

| Eje | Instrumento | Calmar min a max | Inerte | Trades compartidos |
|---|---|---|---|---|
| R | BTC | -0.577 a -0.4952 | no | 0.22 |
| R | ETH | -0.7471 a -0.5826 | no | 0.29 |
| O | BTC | -0.4952 a -0.4286 | no | 0.33 |
| O | ETH | -0.5826 a -0.3271 | no | 0.34 |
| S | BTC | -0.5221 a -0.4596 | no | 0.21 / 0.31 |
| S | ETH | -0.6385 a -0.5826 | no | 0.14 / 0.29 |

**Set completo del centro, descubrimiento, BTCUSDT** (a exposicion 1, con costos y funding; "CAGR real" es el CAGR deflactado con `CPIAUCSL`; "-" donde el registro no lo trae).

| Fila | CAGR | CAGR real | Max DD | DD adverso | Calmar | Sharpe | Plano (dias) | Exceso timing | n | Expectativa | PF | Acierto | Payoff | Racha perdidas | Funding |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| total | -0.2745 | -0.3125 | 0.5543 | 0.555 | -0.4952 | -1.045 | 874.7 | -0.8218 | 84 | -0.008195 | 0.6549 | 0.5 | 0.6549 | 4 | 0.05676 |
| long | - | - | - | - | - | - | - | -0.8218 | 84 | -0.008195 | 0.6549 | 0.5 | 0.6549 | 4 | 0.05676 |
| long_sin_funding | -0.2571 | -0.296 | 0.5282 | - | -0.4868 | -0.962 | 874.7 | -0.819 | 84 | -0.00752 | 0.6783 | 0.5119 | 0.6468 | 4 | 0 |
| bench: 50_50 (gate) | 0.3769 | 0.3047 | 0.4405 | - | 0.8557 | 1.012 | 251 | - | - | - | - | - | - | - | - |
| bench: bh_oro | 0.02248 | -0.03121 | 0.1848 | - | 0.1216 | 0.2139 | 708 | - | - | - | - | - | - | - | - |
| bench: bh_btc | 0.3778 | 0.3055 | 0.7191 | - | 0.5254 | 0.8146 | 251 | - | - | - | - | - | - | - | - |
| bench: cripto_eq | 0.9163 | 0.8158 | 0.7873 | - | 1.164 | 1.182 | 251 | - | - | - | - | - | - | - | - |
| bench: sp500 | 0.05678 | 0.001292 | 0.3377 | - | 0.1681 | 0.3419 | 193 | - | - | - | - | - | - | - | - |
| bench: letras | 0.002587 | -0.05006 | 2.5e-06 | - | 1035 | 7.882 | 6 | - | - | - | - | - | - | - | - |
| bench: trivial | 0.3601 | 0.2887 | 0.6437 | - | 0.5594 | 0.841 | 460 | - | - | - | - | - | - | - | - |
| bench: solo_filtro | 0.7902 | 0.6963 | 0.3906 | 0.3955 | 2.023 | 1.354 | 251 | 1.234 | 19 | 0.1701 | 5.905 | 0.2632 | 16.54 | 5 | 1.137 |

**Set completo del centro, descubrimiento, ETHUSDT** (a exposicion 1, con costos y funding; "CAGR real" es el CAGR deflactado con `CPIAUCSL`; "-" donde el registro no lo trae).

| Fila | CAGR | CAGR real | Max DD | DD adverso | Calmar | Sharpe | Plano (dias) | Exceso timing | n | Expectativa | PF | Acierto | Payoff | Racha perdidas | Funding |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| total | -0.35 | -0.3955 | 0.6007 | 0.6031 | -0.5826 | -1.05 | 553.2 | -0.8428 | 74 | -0.009107 | 0.6395 | 0.5 | 0.6395 | 6 | 0.02657 |
| long | - | - | - | - | - | - | - | -0.8428 | 74 | -0.009107 | 0.6395 | 0.5 | 0.6395 | 6 | 0.02657 |
| long_sin_funding | -0.34 | -0.3863 | 0.5914 | - | -0.5749 | -1.008 | 553.2 | -0.8648 | 74 | -0.008749 | 0.6521 | 0.5 | 0.6521 | 6 | 0 |
| bench: 50_50 (gate) | 0.3163 | 0.224 | 0.4405 | - | 0.718 | 0.8959 | 251 | - | - | - | - | - | - | - | - |
| bench: bh_oro | -0.06448 | -0.1302 | 0.1692 | - | -0.3812 | -0.3816 | 483 | - | - | - | - | - | - | - | - |
| bench: bh_btc | 0.3215 | 0.2289 | 0.7191 | - | 0.4472 | 0.746 | 251 | - | - | - | - | - | - | - | - |
| bench: cripto_eq | 1.126 | 0.9768 | 0.7873 | - | 1.43 | 1.268 | 251 | - | - | - | - | - | - | - | - |
| bench: sp500 | 0.06818 | -0.006818 | 0.2355 | - | 0.2895 | 0.4611 | 193 | - | - | - | - | - | - | - | - |
| bench: letras | 0.002798 | -0.06761 | 0 | - | +inf | 7.813 | 4 | - | - | - | - | - | - | - | - |
| bench: trivial | 0.3906 | 0.2931 | 0.6437 | - | 0.6067 | 0.8673 | 460 | - | - | - | - | - | - | - | - |
| bench: solo_filtro | 0.0484 | -0.02509 | 0.4759 | 0.6983 | 0.1017 | 0.3733 | 432 | -0.203 | 16 | 0.01215 | 1.336 | 0.25 | 4.007 | 8 | 0.2428 |

**Set completo del centro, verificacion, BTCUSDT** (a exposicion 1, con costos y funding; "CAGR real" es el CAGR deflactado con `CPIAUCSL`; "-" donde el registro no lo trae).

| Fila | CAGR | CAGR real | Max DD | DD adverso | Calmar | Sharpe | Plano (dias) | Exceso timing | n | Expectativa | PF | Acierto | Payoff | Racha perdidas | Funding |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| total | -0.133 | -0.1593 | 0.1986 | 0.2033 | -0.67 | -0.8071 | 433.3 | -0.1845 | 31 | -0.005121 | 0.6154 | 0.5484 | 0.5068 | 3 | 0.008681 |
| long | - | - | - | - | - | - | - | -0.1845 | 31 | -0.005121 | 0.6154 | 0.5484 | 0.5068 | 3 | 0.008681 |
| long_sin_funding | -0.1267 | -0.1532 | 0.1932 | - | -0.6558 | -0.7625 | 408.5 | -0.1834 | 31 | -0.004841 | 0.632 | 0.5806 | 0.4564 | 3 | 0 |
| bench: 50_50 (gate) | 0.1301 | 0.09585 | 0.2056 | - | 0.6328 | 0.6036 | 169 | - | - | - | - | - | - | - | - |
| bench: bh_oro | 0.06526 | 0.03295 | 0.09973 | - | 0.6544 | 0.5184 | 148 | - | - | - | - | - | - | - | - |
| bench: bh_btc | 0.1625 | 0.1272 | 0.3543 | - | 0.4585 | 0.5525 | 188 | - | - | - | - | - | - | - | - |
| bench: cripto_eq | 0.06289 | 0.03065 | 0.4158 | - | 0.1513 | 0.4212 | 220 | - | - | - | - | - | - | - | - |
| bench: sp500 | 0.09561 | 0.06237 | 0.1691 | - | 0.5653 | 0.5933 | 300 | - | - | - | - | - | - | - | - |
| bench: letras | 0.0456 | 0.01388 | 0 | - | +inf | 24.15 | 4 | - | - | - | - | - | - | - | - |
| bench: trivial | 0.2502 | 0.2123 | 0.1889 | - | 1.325 | 0.8451 | 180 | - | - | - | - | - | - | - | - |
| bench: solo_filtro | -0.03983 | -0.06895 | 0.3518 | 0.3995 | -0.1132 | 0.04799 | 266 | -0.1036 | 13 | 0.00176 | 1.05 | 0.2308 | 3.502 | 7 | 0.04646 |

**Set completo del centro, verificacion, ETHUSDT** (a exposicion 1, con costos y funding; "CAGR real" es el CAGR deflactado con `CPIAUCSL`; "-" donde el registro no lo trae).

| Fila | CAGR | CAGR real | Max DD | DD adverso | Calmar | Sharpe | Plano (dias) | Exceso timing | n | Expectativa | PF | Acierto | Payoff | Racha perdidas | Funding |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| total | 0.181 | 0.1452 | 0.2217 | 0.2239 | 0.8166 | 0.9051 | 231.2 | 0.1935 | 44 | 0.005088 | 1.46 | 0.75 | 0.4866 | 3 | 0.0008794 |
| long | - | - | - | - | - | - | - | 0.1935 | 44 | 0.005088 | 1.46 | 0.75 | 0.4866 | 3 | 0.0008794 |
| long_sin_funding | 0.182 | 0.1462 | 0.2262 | - | 0.8047 | 0.911 | 231.2 | 0.1894 | 44 | 0.005108 | 1.463 | 0.75 | 0.4877 | 3 | 0 |
| bench: 50_50 (gate) | 0.1301 | 0.09585 | 0.2056 | - | 0.6328 | 0.6036 | 169 | - | - | - | - | - | - | - | - |
| bench: bh_oro | 0.06526 | 0.03295 | 0.09973 | - | 0.6544 | 0.5184 | 148 | - | - | - | - | - | - | - | - |
| bench: bh_btc | 0.1625 | 0.1272 | 0.3543 | - | 0.4585 | 0.5525 | 188 | - | - | - | - | - | - | - | - |
| bench: cripto_eq | 0.06289 | 0.03065 | 0.4158 | - | 0.1513 | 0.4212 | 220 | - | - | - | - | - | - | - | - |
| bench: sp500 | 0.09561 | 0.06237 | 0.1691 | - | 0.5653 | 0.5933 | 300 | - | - | - | - | - | - | - | - |
| bench: letras | 0.0456 | 0.01388 | 0 | - | +inf | 24.15 | 4 | - | - | - | - | - | - | - | - |
| bench: trivial | 0.2502 | 0.2123 | 0.1889 | - | 1.325 | 0.8451 | 180 | - | - | - | - | - | - | - | - |
| bench: solo_filtro | -0.05951 | -0.08804 | 0.2751 | 0.2809 | -0.2164 | 0.01371 | 167 | -0.08016 | 11 | -0.003342 | 0.8924 | 0.1818 | 4.016 | 7 | 0.03878 |

**Funding por lado, y el lado comprado con y sin funding** (misma lista de trades).

| Etapa | Instrumento | Bloque | Funding pagado (fraccion) | Expectativa | Exceso timing |
|---|---|---|---|---|---|
| descubrimiento | BTC | long | 0.05676 | -0.008195 | -0.8218 |
| descubrimiento | BTC | long_sin_funding | 0 | -0.00752 | -0.819 |
| descubrimiento | ETH | long | 0.02657 | -0.009107 | -0.8428 |
| descubrimiento | ETH | long_sin_funding | 0 | -0.008749 | -0.8648 |
| verificacion | BTC | long | 0.008681 | -0.005121 | -0.1845 |
| verificacion | BTC | long_sin_funding | 0 | -0.004841 | -0.1834 |
| verificacion | ETH | long | 0.0008794 | 0.005088 | 0.1935 |
| verificacion | ETH | long_sin_funding | 0 | 0.005108 | 0.1894 |

**CAGR al DD objetivo** (20% y 33%; exposicion, CAGR y DD que se alcanzan; `reached` si llega).

| Etapa | Instrumento | Bloque | DD objetivo | Exposicion | CAGR | Max DD | Alcanza |
|---|---|---|---|---|---|---|---|
| descubrimiento | BTC | total | 20% | 0.2969 | -0.08424 | 0.1994 | si |
| descubrimiento | BTC | total | 33% | 0.5219 | -0.1468 | 0.3302 | si |
| descubrimiento | BTC | long_sin_funding | 20% | 0.3187 | -0.08351 | 0.199 | si |
| descubrimiento | BTC | long_sin_funding | 33% | 0.5594 | -0.1459 | 0.3294 | si |
| descubrimiento | ETH | total | 20% | 0.2562 | -0.09713 | 0.2003 | si |
| descubrimiento | ETH | total | 33% | 0.4531 | -0.1685 | 0.3301 | si |
| descubrimiento | ETH | long_sin_funding | 20% | 0.2625 | -0.09583 | 0.1999 | si |
| descubrimiento | ETH | long_sin_funding | 33% | 0.4656 | -0.167 | 0.3306 | si |
| verificacion | BTC | total | 20% | 1 | -0.133 | 0.1986 | no |
| verificacion | BTC | total | 33% | 1 | -0.133 | 0.1986 | no |
| verificacion | BTC | long_sin_funding | 20% | 1 | -0.1267 | 0.1932 | no |
| verificacion | BTC | long_sin_funding | 33% | 1 | -0.1267 | 0.1932 | no |
| verificacion | ETH | total | 20% | 0.8938 | 0.1625 | 0.1999 | si |
| verificacion | ETH | total | 33% | 1 | 0.181 | 0.2217 | no |
| verificacion | ETH | long_sin_funding | 20% | 0.875 | 0.1601 | 0.2001 | si |
| verificacion | ETH | long_sin_funding | 33% | 1 | 0.182 | 0.2262 | no |

**Perfil del trade** (sin los `end`; solo precio).

| Etapa | Instrumento | Bloque | bars_median | bars_p90 | hours_median | hours_p90 | mae_median | mae_max | mfe_median | mfe_max |
|---|---|---|---|---|---|---|---|---|---|---|
| descubrimiento | BTC | total | 25 | 64.7 | 25 | 64.7 | 0.03848 | 0.05 | 0.02296 | 0.1525 |
| descubrimiento | BTC | long | 25 | 64.7 | 25 | 64.7 | 0.03848 | 0.05 | 0.02296 | 0.1525 |
| descubrimiento | ETH | total | 17.5 | 52 | 17.5 | 52 | 0.04599 | 0.05 | 0.02487 | 0.08327 |
| descubrimiento | ETH | long | 17.5 | 52 | 17.5 | 52 | 0.04599 | 0.05 | 0.02487 | 0.08327 |
| verificacion | BTC | total | 36 | 60 | 36 | 60 | 0.0199 | 0.05 | 0.01576 | 0.05049 |
| verificacion | BTC | long | 36 | 60 | 36 | 60 | 0.0199 | 0.05 | 0.01576 | 0.05049 |
| verificacion | ETH | total | 22 | 51.4 | 22 | 51.4 | 0.01485 | 0.05 | 0.02091 | 0.07848 |
| verificacion | ETH | long | 22 | 51.4 | 22 | 51.4 | 0.01485 | 0.05 | 0.02091 | 0.07848 |

**Costo de ruptura y sensibilidad de costo** (descubrimiento; costo de ruptura por lado, en bps).

| Instrumento | Fila | Ruptura (bps) | Ruptura log (bps) | CAGR | CAGR real | Calmar | Sharpe | Exceso timing | Expectativa |
|---|---|---|---|---|---|---|---|---|---|
| BTC | ruptura | -26.15 | -30.97 | - | - | - | - | - | - |
| BTC | sensibilidad {"fee_pct": 0.002, "slippage_pct": 0.001, "per_side": 0.003} | - | - | -0.3468 | -0.3811 | -0.5313 | -1.392 | -1.074 | -0.01117 |
| ETH | ruptura | -30.77 | -35.61 | - | - | - | - | - | - |
| ETH | sensibilidad {"fee_pct": 0.002, "slippage_pct": 0.001, "per_side": 0.003} | - | - | -0.4281 | -0.4682 | -0.6408 | -1.37 | -1.065 | -0.01208 |

**Huecos y reentradas** (velas incompletas, trades a menos de 3 velas de un hueco, conflictos, equity en cero).

| Etapa | Instrumento | Velas incompletas | Trades junto a hueco | Eventos de funding | Conflictos | Equity en cero en |
|---|---|---|---|---|---|---|
| descubrimiento | BTC | 0 | 0 | 2636 | 0 | - |
| descubrimiento | ETH | 0 | 0 | 1904 | 0 | - |
| verificacion | BTC | 0 | 0 | 1318 | 0 | - |
| verificacion | ETH | 0 | 0 | 1318 | 0 | - |

Criterio 5, par que lo sostuvo: ninguno.

**Solo el filtro** (benchmark informativo en la misma ventana).

| Instrumento | Etapa | Variante | CAGR | CAGR real | Calmar | Sharpe | Exceso timing | n |
|---|---|---|---|---|---|---|---|---|
| BTC | descubrimiento | long | 0.7902 | 0.6963 | 2.023 | 1.354 | 1.234 | 19 |
| BTC | verificacion | long | -0.03983 | -0.06895 | -0.1132 | 0.04799 | -0.1036 | 13 |
| ETH | descubrimiento | long | 0.0484 | -0.02509 | 0.1017 | 0.3733 | -0.203 | 16 |
| ETH | verificacion | long | -0.05951 | -0.08804 | -0.2164 | 0.01371 | -0.08016 | 11 |

### H4/both

Centro: R=14, O=30, S=0.03.

**Superficie** (Calmar de descubrimiento por celda e instrumento; `C` centro, `v` vecina que cuenta, `i` vecina de un eje inerte, que no cuenta; entre parentesis, trades / stops / liquidaciones).

| Celda | BTC | ETH |
|---|---|---|
| R=7, O=25, S=0.03 | -0.5592 (140/63) | -0.7274 (118/69) |
| R=7, O=25, S=0.05 | -0.5707 (125/36) | -0.7104 (105/41) |
| R=7, O=25, S=0.08 | -0.5628 (119/16) | -0.6987 (94/22) |
| R=7, O=30, S=0.03 | -0.6093 (246/103) | -0.7903 (220/118) |
| R=7, O=30, S=0.05 | -0.5957 (212/57) | -0.7723 (189/66) |
| R=7, O=30, S=0.08 | -0.5808 (199/25) | -0.77 (167/36) |
| R=7, O=35, S=0.03 | -0.6913 (411/162) | -0.8279 (350/174) |
| R=7, O=35, S=0.05 | -0.6193 (341/76) | -0.8265 (290/97) |
| R=7, O=35, S=0.08 | -0.617 (313/35) | -0.797 (250/47) |
| R=10, O=25, S=0.03 | -0.4802 (86/43) | -0.6681 (59/40) |
| R=10, O=25, S=0.05 | -0.4896 (76/24) | -0.6485 (54/25) |
| R=10, O=25, S=0.08 | -0.503 (74/14) | -0.6769 (51/16) |
| R=10, O=30, S=0.03 | -0.5472 v (171/84) | -0.7265 v (141/86) |
| R=10, O=30, S=0.05 | -0.5112 (143/46) | -0.7216 (120/53) |
| R=10, O=30, S=0.08 | -0.5143 (134/23) | -0.7289 (106/31) |
| R=10, O=35, S=0.03 | -0.6389 (297/143) | -0.8081 (260/152) |
| R=10, O=35, S=0.05 | -0.5993 (240/74) | -0.7889 (207/86) |
| R=10, O=35, S=0.08 | -0.5833 (213/36) | -0.7693 (176/49) |
| R=14, O=25, S=0.03 | -0.4374 v (37/25) | -0.5252 v (29/21) |
| R=14, O=25, S=0.05 | -0.4627 (33/18) | -0.4204 (25/12) |
| R=14, O=25, S=0.08 | -0.4416 (32/10) | -0.5267 (23/9) |
| R=14, O=30, S=0.03 | -0.4806 C (103/58) | -0.602 C (77/52) |
| R=14, O=30, S=0.05 | -0.4624 v (86/32) | -0.5918 v (64/33) |
| R=14, O=30, S=0.08 | -0.5048 (80/21) | -0.6741 (59/24) |
| R=14, O=35, S=0.03 | -0.5469 v (213/117) | -0.7457 v (179/119) |
| R=14, O=35, S=0.05 | -0.5468 (167/66) | -0.7161 (143/72) |
| R=14, O=35, S=0.08 | -0.5076 (144/31) | -0.7285 (120/41) |

**Ejes** (dispersion: minimo y maximo del Calmar a lo largo del eje con el resto en el centro; eje inerte: toda vecina da la misma lista de trades; trades compartidos: fraccion que comparte el centro con cada vecina del eje, `shared_trades_fraction`).

| Eje | Instrumento | Calmar min a max | Inerte | Trades compartidos |
|---|---|---|---|---|
| R | BTC | -0.6093 a -0.4806 | no | 0.31 |
| R | ETH | -0.7903 a -0.602 | no | 0.31 |
| O | BTC | -0.5469 a -0.4374 | no | 0.32 / 0.42 |
| O | ETH | -0.7457 a -0.5252 | no | 0.33 / 0.41 |
| S | BTC | -0.5048 a -0.4624 | no | 0.24 |
| S | ETH | -0.6741 a -0.5918 | no | 0.17 |

**Set completo del centro, descubrimiento, BTCUSDT** (a exposicion 1, con costos y funding; "CAGR real" es el CAGR deflactado con `CPIAUCSL`; "-" donde el registro no lo trae).

| Fila | CAGR | CAGR real | Max DD | DD adverso | Calmar | Sharpe | Plano (dias) | Exceso timing | n | Expectativa | PF | Acierto | Payoff | Racha perdidas | Funding |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| total | -0.2966 | -0.3335 | 0.6172 | 0.6177 | -0.4806 | -1.452 | 823.2 | -0.7572 | 103 | -0.007474 | 0.6019 | 0.4078 | 0.8742 | 8 | 0.008182 |
| long | - | - | - | - | - | - | - | -0.73 | 57 | -0.01192 | 0.4465 | 0.3333 | 0.893 | 9 | 0.01955 |
| short | - | - | - | - | - | - | - | -0.02726 | 46 | -0.001968 | 0.8719 | 0.5 | 0.8719 | 5 | -0.01136 |
| long_sin_funding | - | - | - | - | - | - | - | -0.7334 | 57 | -0.01158 | 0.4581 | 0.3509 | 0.8474 | 9 | 0 |
| bench: 50_50 (gate) | 0.3769 | 0.3047 | 0.4405 | - | 0.8557 | 1.012 | 251 | - | - | - | - | - | - | - | - |
| bench: bh_oro | 0.02248 | -0.03121 | 0.1848 | - | 0.1216 | 0.2139 | 708 | - | - | - | - | - | - | - | - |
| bench: bh_btc | 0.3778 | 0.3055 | 0.7191 | - | 0.5254 | 0.8146 | 251 | - | - | - | - | - | - | - | - |
| bench: cripto_eq | 0.9163 | 0.8158 | 0.7873 | - | 1.164 | 1.182 | 251 | - | - | - | - | - | - | - | - |
| bench: sp500 | 0.05678 | 0.001292 | 0.3377 | - | 0.1681 | 0.3419 | 193 | - | - | - | - | - | - | - | - |
| bench: letras | 0.002587 | -0.05006 | 2.5e-06 | - | 1035 | 7.882 | 6 | - | - | - | - | - | - | - | - |
| bench: trivial | 0.3601 | 0.2887 | 0.6437 | - | 0.5594 | 0.841 | 460 | - | - | - | - | - | - | - | - |
| bench: solo_filtro | 1.124 | 1.013 | 0.4929 | 0.5129 | 2.28 | 1.442 | 176 | 2.516 | 38 | 0.08879 | 3.549 | 0.2105 | 13.31 | 9 | 1.086 |

**Set completo del centro, descubrimiento, ETHUSDT** (a exposicion 1, con costos y funding; "CAGR real" es el CAGR deflactado con `CPIAUCSL`; "-" donde el registro no lo trae).

| Fila | CAGR | CAGR real | Max DD | DD adverso | Calmar | Sharpe | Plano (dias) | Exceso timing | n | Expectativa | PF | Acierto | Payoff | Racha perdidas | Funding |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| total | -0.3527 | -0.3981 | 0.5859 | 0.5882 | -0.602 | -1.613 | 599.1 | -0.6676 | 77 | -0.009157 | 0.5872 | 0.3247 | 1.221 | 8 | -0.003606 |
| long | - | - | - | - | - | - | - | -0.4401 | 37 | -0.01057 | 0.5441 | 0.2973 | 1.286 | 7 | 0.007005 |
| short | - | - | - | - | - | - | - | -0.2274 | 40 | -0.007845 | 0.6306 | 0.35 | 1.171 | 7 | -0.01061 |
| long_sin_funding | - | - | - | - | - | - | - | -0.4455 | 37 | -0.01039 | 0.5509 | 0.2973 | 1.302 | 7 | 0 |
| bench: 50_50 (gate) | 0.3163 | 0.224 | 0.4405 | - | 0.718 | 0.8959 | 251 | - | - | - | - | - | - | - | - |
| bench: bh_oro | -0.06448 | -0.1302 | 0.1692 | - | -0.3812 | -0.3816 | 483 | - | - | - | - | - | - | - | - |
| bench: bh_btc | 0.3215 | 0.2289 | 0.7191 | - | 0.4472 | 0.746 | 251 | - | - | - | - | - | - | - | - |
| bench: cripto_eq | 1.126 | 0.9768 | 0.7873 | - | 1.43 | 1.268 | 251 | - | - | - | - | - | - | - | - |
| bench: sp500 | 0.06818 | -0.006818 | 0.2355 | - | 0.2895 | 0.4611 | 193 | - | - | - | - | - | - | - | - |
| bench: letras | 0.002798 | -0.06761 | 0 | - | +inf | 7.813 | 4 | - | - | - | - | - | - | - | - |
| bench: trivial | 0.3906 | 0.2931 | 0.6437 | - | 0.6067 | 0.8673 | 460 | - | - | - | - | - | - | - | - |
| bench: solo_filtro | -0.01206 | -0.08132 | 0.5988 | 0.6983 | -0.02014 | 0.3668 | 432 | 0.7836 | 33 | 0.00867 | 1.194 | 0.2424 | 3.731 | 10 | 0.2048 |

**Set completo del centro, verificacion, BTCUSDT** (a exposicion 1, con costos y funding; "CAGR real" es el CAGR deflactado con `CPIAUCSL`; "-" donde el registro no lo trae).

| Fila | CAGR | CAGR real | Max DD | DD adverso | Calmar | Sharpe | Plano (dias) | Exceso timing | n | Expectativa | PF | Acierto | Payoff | Racha perdidas | Funding |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| total | -0.1972 | -0.2216 | 0.2936 | 0.3 | -0.6718 | -1.182 | 438 | -0.244 | 46 | -0.005157 | 0.6238 | 0.5217 | 0.5718 | 6 | -0.0004861 |
| long | - | - | - | - | - | - | - | -0.1163 | 20 | -0.005186 | 0.6088 | 0.5 | 0.6088 | 5 | 0.004328 |
| short | - | - | - | - | - | - | - | -0.1277 | 26 | -0.005134 | 0.6347 | 0.5385 | 0.5441 | 5 | -0.004814 |
| long_sin_funding | - | - | - | - | - | - | - | -0.1159 | 20 | -0.00497 | 0.6229 | 0.55 | 0.5096 | 5 | 0 |
| bench: 50_50 (gate) | 0.1301 | 0.09585 | 0.2056 | - | 0.6328 | 0.6036 | 169 | - | - | - | - | - | - | - | - |
| bench: bh_oro | 0.06526 | 0.03295 | 0.09973 | - | 0.6544 | 0.5184 | 148 | - | - | - | - | - | - | - | - |
| bench: bh_btc | 0.1625 | 0.1272 | 0.3543 | - | 0.4585 | 0.5525 | 188 | - | - | - | - | - | - | - | - |
| bench: cripto_eq | 0.06289 | 0.03065 | 0.4158 | - | 0.1513 | 0.4212 | 220 | - | - | - | - | - | - | - | - |
| bench: sp500 | 0.09561 | 0.06237 | 0.1691 | - | 0.5653 | 0.5933 | 300 | - | - | - | - | - | - | - | - |
| bench: letras | 0.0456 | 0.01388 | 0 | - | +inf | 24.15 | 4 | - | - | - | - | - | - | - | - |
| bench: trivial | 0.2502 | 0.2123 | 0.1889 | - | 1.325 | 0.8451 | 180 | - | - | - | - | - | - | - | - |
| bench: solo_filtro | -0.1562 | -0.1818 | 0.4455 | 0.4966 | -0.3505 | -0.1349 | 439 | -0.04017 | 26 | -0.004461 | 0.8475 | 0.3077 | 1.907 | 9 | 0.02303 |

**Set completo del centro, verificacion, ETHUSDT** (a exposicion 1, con costos y funding; "CAGR real" es el CAGR deflactado con `CPIAUCSL`; "-" donde el registro no lo trae).

| Fila | CAGR | CAGR real | Max DD | DD adverso | Calmar | Sharpe | Plano (dias) | Exceso timing | n | Expectativa | PF | Acierto | Payoff | Racha perdidas | Funding |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| total | -0.0618 | -0.09024 | 0.2195 | 0.2208 | -0.2816 | -0.1795 | 209.9 | -0.0456 | 60 | -0.0008216 | 0.9404 | 0.5667 | 0.7191 | 5 | -0.004086 |
| long | - | - | - | - | - | - | - | 0.1002 | 30 | 0.004013 | 1.329 | 0.6 | 0.886 | 4 | -0.0004988 |
| short | - | - | - | - | - | - | - | -0.1458 | 30 | -0.005656 | 0.632 | 0.5333 | 0.553 | 3 | -0.003587 |
| long_sin_funding | - | - | - | - | - | - | - | 0.09651 | 30 | 0.003996 | 1.329 | 0.6 | 0.886 | 4 | 0 |
| bench: 50_50 (gate) | 0.1301 | 0.09585 | 0.2056 | - | 0.6328 | 0.6036 | 169 | - | - | - | - | - | - | - | - |
| bench: bh_oro | 0.06526 | 0.03295 | 0.09973 | - | 0.6544 | 0.5184 | 148 | - | - | - | - | - | - | - | - |
| bench: bh_btc | 0.1625 | 0.1272 | 0.3543 | - | 0.4585 | 0.5525 | 188 | - | - | - | - | - | - | - | - |
| bench: cripto_eq | 0.06289 | 0.03065 | 0.4158 | - | 0.1513 | 0.4212 | 220 | - | - | - | - | - | - | - | - |
| bench: sp500 | 0.09561 | 0.06237 | 0.1691 | - | 0.5653 | 0.5933 | 300 | - | - | - | - | - | - | - | - |
| bench: letras | 0.0456 | 0.01388 | 0 | - | +inf | 24.15 | 4 | - | - | - | - | - | - | - | - |
| bench: trivial | 0.2502 | 0.2123 | 0.1889 | - | 1.325 | 0.8451 | 180 | - | - | - | - | - | - | - | - |
| bench: solo_filtro | -0.1958 | -0.2202 | 0.3894 | 0.397 | -0.5028 | -0.1608 | 173 | -0.02806 | 23 | -0.008725 | 0.7205 | 0.2174 | 2.594 | 14 | 0.03842 |

**Funding por lado, y el lado comprado con y sin funding** (misma lista de trades).

| Etapa | Instrumento | Bloque | Funding pagado (fraccion) | Expectativa | Exceso timing |
|---|---|---|---|---|---|
| descubrimiento | BTC | long | 0.01955 | -0.01192 | -0.73 |
| descubrimiento | BTC | short | -0.01136 | -0.001968 | -0.02726 |
| descubrimiento | BTC | long_sin_funding | 0 | -0.01158 | -0.7334 |
| descubrimiento | ETH | long | 0.007005 | -0.01057 | -0.4401 |
| descubrimiento | ETH | short | -0.01061 | -0.007845 | -0.2274 |
| descubrimiento | ETH | long_sin_funding | 0 | -0.01039 | -0.4455 |
| verificacion | BTC | long | 0.004328 | -0.005186 | -0.1163 |
| verificacion | BTC | short | -0.004814 | -0.005134 | -0.1277 |
| verificacion | BTC | long_sin_funding | 0 | -0.00497 | -0.1159 |
| verificacion | ETH | long | -0.0004988 | 0.004013 | 0.1002 |
| verificacion | ETH | short | -0.003587 | -0.005656 | -0.1458 |
| verificacion | ETH | long_sin_funding | 0 | 0.003996 | 0.09651 |

**CAGR al DD objetivo** (20% y 33%; exposicion, CAGR y DD que se alcanzan; `reached` si llega).

| Etapa | Instrumento | Bloque | DD objetivo | Exposicion | CAGR | Max DD | Alcanza |
|---|---|---|---|---|---|---|---|
| descubrimiento | BTC | total | 20% | 0.2406 | -0.07743 | 0.2003 | si |
| descubrimiento | BTC | total | 33% | 0.4281 | -0.1351 | 0.3303 | si |
| descubrimiento | ETH | total | 20% | 0.2625 | -0.1028 | 0.2008 | si |
| descubrimiento | ETH | total | 33% | 0.4656 | -0.1774 | 0.3304 | si |
| verificacion | BTC | total | 20% | 0.6531 | -0.1312 | 0.2007 | si |
| verificacion | BTC | total | 33% | 1 | -0.1972 | 0.2936 | no |
| verificacion | ETH | total | 20% | 0.9062 | -0.05435 | 0.2007 | si |
| verificacion | ETH | total | 33% | 1 | -0.0618 | 0.2195 | no |

**Perfil del trade** (sin los `end`; solo precio).

| Etapa | Instrumento | Bloque | bars_median | bars_p90 | hours_median | hours_p90 | mae_median | mae_max | mfe_median | mfe_max |
|---|---|---|---|---|---|---|---|---|---|---|
| descubrimiento | BTC | total | 16 | 51.8 | 16 | 51.8 | 0.03 | 0.03 | 0.01662 | 0.1512 |
| descubrimiento | BTC | long | 12 | 45.6 | 12 | 45.6 | 0.03 | 0.03 | 0.01614 | 0.05805 |
| descubrimiento | BTC | short | 20.5 | 53 | 20.5 | 53 | 0.02722 | 0.03 | 0.01677 | 0.1512 |
| descubrimiento | ETH | total | 11 | 31.6 | 11 | 31.6 | 0.03 | 0.03 | 0.02124 | 0.08254 |
| descubrimiento | ETH | long | 8 | 23.4 | 8 | 23.4 | 0.03 | 0.03 | 0.01524 | 0.07367 |
| descubrimiento | ETH | short | 12 | 34.5 | 12 | 34.5 | 0.03 | 0.03 | 0.02213 | 0.08254 |
| verificacion | BTC | total | 21 | 52 | 21 | 52 | 0.02189 | 0.03 | 0.01416 | 0.05641 |
| verificacion | BTC | long | 23 | 48.3 | 23 | 48.3 | 0.0192 | 0.03 | 0.01416 | 0.05049 |
| verificacion | BTC | short | 17 | 53.5 | 17 | 53.5 | 0.0254 | 0.03 | 0.01394 | 0.05641 |
| verificacion | ETH | total | 22 | 49.4 | 22 | 49.4 | 0.02071 | 0.03 | 0.02114 | 0.09045 |
| verificacion | ETH | long | 22 | 50 | 22 | 50 | 0.02226 | 0.03 | 0.02105 | 0.09045 |
| verificacion | ETH | short | 24 | 48.5 | 24 | 48.5 | 0.01908 | 0.03 | 0.02126 | 0.06091 |

**Costo de ruptura y sensibilidad de costo** (descubrimiento; costo de ruptura por lado, en bps).

| Instrumento | Fila | Ruptura (bps) | Ruptura log (bps) | CAGR | CAGR real | Calmar | Sharpe | Exceso timing | Expectativa |
|---|---|---|---|---|---|---|---|---|---|
| BTC | ruptura | -22.54 | -24.98 | - | - | - | - | - | - |
| BTC | sensibilidad {"fee_pct": 0.002, "slippage_pct": 0.001, "per_side": 0.003} | - | - | -0.3824 | -0.4148 | -0.5405 | -1.954 | -1.07 | -0.01045 |
| ETH | ruptura | -30.91 | -33.97 | - | - | - | - | - | - |
| ETH | sensibilidad {"fee_pct": 0.002, "slippage_pct": 0.001, "per_side": 0.003} | - | - | -0.4337 | -0.4734 | -0.6617 | -2.048 | -0.8999 | -0.01214 |

**Huecos y reentradas** (velas incompletas, trades a menos de 3 velas de un hueco, conflictos, equity en cero).

| Etapa | Instrumento | Velas incompletas | Trades junto a hueco | Eventos de funding | Conflictos | Equity en cero en |
|---|---|---|---|---|---|---|
| descubrimiento | BTC | 0 | 0 | 2636 | 0 | - |
| descubrimiento | ETH | 0 | 0 | 1904 | 0 | - |
| verificacion | BTC | 0 | 0 | 1318 | 0 | - |
| verificacion | ETH | 0 | 0 | 1318 | 0 | - |

Lados en descubrimiento: BTC long: 57 trades; BTC short: 46 trades; ETH long: 37 trades; ETH short: 40 trades.

Criterio 5, par que lo sostuvo: ninguno.

**Solo el filtro** (benchmark informativo en la misma ventana).

| Instrumento | Etapa | Variante | CAGR | CAGR real | Calmar | Sharpe | Exceso timing | n |
|---|---|---|---|---|---|---|---|---|
| BTC | descubrimiento | both | 1.124 | 1.013 | 2.28 | 1.442 | 2.516 | 38 |
| BTC | verificacion | both | -0.1562 | -0.1818 | -0.3505 | -0.1349 | -0.04017 | 26 |
| ETH | descubrimiento | both | -0.01206 | -0.08132 | -0.02014 | 0.3668 | 0.7836 | 33 |
| ETH | verificacion | both | -0.1958 | -0.2202 | -0.5028 | -0.1608 | -0.02806 | 23 |

### H5/long

Centro: B=40, K=3.0, S=0.03.

**Superficie** (Calmar de descubrimiento por celda e instrumento; `C` centro, `v` vecina que cuenta, `i` vecina de un eje inerte, que no cuenta; entre parentesis, trades / stops / liquidaciones).

| Celda | BTC | ETH |
|---|---|---|
| B=20, K=2.0, S=0.03 | -0.6707 (495/176) | -0.779 (413/194) |
| B=20, K=2.0, S=0.05 | -0.6394 (458/95) | -0.689 (365/104) |
| B=20, K=2.0, S=0.08 | -0.6025 (436/40) | -0.6633 (343/54) |
| B=20, K=2.5, S=0.03 | -0.632 (314/123) | -0.5603 (250/113) |
| B=20, K=2.5, S=0.05 | -0.5609 (294/60) | -0.6248 (231/69) |
| B=20, K=2.5, S=0.08 | -0.5784 (283/26) | -0.5907 (226/38) |
| B=20, K=3.0, S=0.03 | -0.5047 v (151/61) | -0.5163 v (106/47) |
| B=20, K=3.0, S=0.05 | -0.4637 (147/29) | -0.6038 (103/33) |
| B=20, K=3.0, S=0.08 | -0.4848 (143/15) | -0.5616 (101/18) |
| B=40, K=2.0, S=0.03 | -0.5974 (307/139) | -0.7802 (258/157) |
| B=40, K=2.0, S=0.05 | -0.525 (270/76) | -0.7727 (215/94) |
| B=40, K=2.0, S=0.08 | -0.5838 (249/41) | -0.763 (194/54) |
| B=40, K=2.5, S=0.03 | -0.4844 v (224/110) | -0.7142 v (174/108) |
| B=40, K=2.5, S=0.05 | -0.4921 (201/65) | -0.7138 (153/72) |
| B=40, K=2.5, S=0.08 | -0.4838 (187/34) | -0.5703 (142/37) |
| B=40, K=3.0, S=0.03 | -0.5158 C (134/72) | -0.5182 C (96/57) |
| B=40, K=3.0, S=0.05 | -0.4747 v (129/43) | -0.4094 v (89/37) |
| B=40, K=3.0, S=0.08 | -0.4199 (122/23) | -0.4525 (86/22) |
| B=80, K=2.0, S=0.03 | -0.5341 (192/109) | -0.6893 (166/110) |
| B=80, K=2.0, S=0.05 | -0.5346 (161/68) | -0.7336 (137/74) |
| B=80, K=2.0, S=0.08 | -0.5059 (141/37) | -0.6949 (121/43) |
| B=80, K=2.5, S=0.03 | -0.4077 (144/90) | -0.6303 (113/74) |
| B=80, K=2.5, S=0.05 | -0.4189 (126/61) | -0.3841 (100/51) |
| B=80, K=2.5, S=0.08 | -0.4645 (113/36) | -0.4462 (87/32) |
| B=80, K=3.0, S=0.03 | -0.5266 v (88/60) | -0.6113 v (64/45) |
| B=80, K=3.0, S=0.05 | -0.5334 (73/39) | -0.6374 (55/33) |
| B=80, K=3.0, S=0.08 | -0.5501 (67/24) | -0.6283 (50/22) |

**Ejes** (dispersion: minimo y maximo del Calmar a lo largo del eje con el resto en el centro; eje inerte: toda vecina da la misma lista de trades; trades compartidos: fraccion que comparte el centro con cada vecina del eje, `shared_trades_fraction`).

| Eje | Instrumento | Calmar min a max | Inerte | Trades compartidos |
|---|---|---|---|---|
| B | BTC | -0.5266 a -0.5047 | no | 0.18 / 0.11 |
| B | ETH | -0.6113 a -0.5163 | no | 0.15 / 0.13 |
| K | BTC | -0.5974 a -0.4844 | no | 0.32 |
| K | ETH | -0.7802 a -0.5182 | no | 0.30 |
| S | BTC | -0.5158 a -0.4199 | no | 0.29 |
| S | ETH | -0.5182 a -0.4094 | no | 0.23 |

**Set completo del centro, descubrimiento, BTCUSDT** (a exposicion 1, con costos y funding; "CAGR real" es el CAGR deflactado con `CPIAUCSL`; "-" donde el registro no lo trae).

| Fila | CAGR | CAGR real | Max DD | DD adverso | Calmar | Sharpe | Plano (dias) | Exceso timing | n | Expectativa | PF | Acierto | Payoff | Racha perdidas | Funding |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| total | -0.33 | -0.362 | 0.6399 | 0.6399 | -0.5158 | -1.546 | 867.7 | -1.032 | 134 | -0.006899 | 0.6137 | 0.4328 | 0.8042 | 7 | 0.02575 |
| long | - | - | - | - | - | - | - | -1.032 | 134 | -0.006899 | 0.6137 | 0.4328 | 0.8042 | 7 | 0.02575 |
| long_sin_funding | -0.323 | -0.3553 | 0.6309 | - | -0.512 | -1.507 | 867.7 | -1.041 | 134 | -0.006707 | 0.6222 | 0.4328 | 0.8153 | 7 | 0 |
| bench: 50_50 (gate) | 0.4378 | 0.3691 | 0.4297 | - | 1.019 | 1.116 | 235 | - | - | - | - | - | - | - | - |
| bench: bh_oro | 0.05925 | 0.008576 | 0.1848 | - | 0.3205 | 0.4263 | 694 | - | - | - | - | - | - | - | - |
| bench: bh_btc | 0.4712 | 0.4009 | 0.7191 | - | 0.6553 | 0.8994 | 235 | - | - | - | - | - | - | - | - |
| bench: cripto_eq | 0.976 | 0.8816 | 0.7873 | - | 1.24 | 1.218 | 235 | - | - | - | - | - | - | - | - |
| bench: sp500 | 0.06696 | 0.01592 | 0.3392 | - | 0.1974 | 0.3799 | 181 | - | - | - | - | - | - | - | - |
| bench: letras | 0.002969 | -0.04501 | 2.5e-06 | - | 1187 | 8.26 | 6 | - | - | - | - | - | - | - | - |
| bench: trivial | 0.3577 | 0.2929 | 0.6437 | - | 0.5557 | 0.84 | 444 | - | - | - | - | - | - | - | - |

**Set completo del centro, descubrimiento, ETHUSDT** (a exposicion 1, con costos y funding; "CAGR real" es el CAGR deflactado con `CPIAUCSL`; "-" donde el registro no lo trae).

| Fila | CAGR | CAGR real | Max DD | DD adverso | Calmar | Sharpe | Plano (dias) | Exceso timing | n | Expectativa | PF | Acierto | Payoff | Racha perdidas | Funding |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| total | -0.2858 | -0.3313 | 0.5515 | 0.553 | -0.5182 | -1.079 | 666.4 | -0.6432 | 96 | -0.005712 | 0.7084 | 0.4062 | 1.035 | 8 | 0.009539 |
| long | - | - | - | - | - | - | - | -0.6432 | 96 | -0.005712 | 0.7084 | 0.4062 | 1.035 | 8 | 0.009539 |
| long_sin_funding | -0.2821 | -0.3278 | 0.5478 | - | -0.5149 | -1.061 | 666.4 | -0.6598 | 96 | -0.005612 | 0.7128 | 0.4062 | 1.042 | 8 | 0 |
| bench: 50_50 (gate) | 0.4087 | 0.3188 | 0.4297 | - | 0.9511 | 1.077 | 235 | - | - | - | - | - | - | - | - |
| bench: bh_oro | -0.03778 | -0.09908 | 0.141 | - | -0.268 | -0.1923 | 534 | - | - | - | - | - | - | - | - |
| bench: bh_btc | 0.3979 | 0.3087 | 0.7191 | - | 0.5533 | 0.8211 | 235 | - | - | - | - | - | - | - | - |
| bench: cripto_eq | 1.115 | 0.9796 | 0.7873 | - | 1.416 | 1.271 | 235 | - | - | - | - | - | - | - | - |
| bench: sp500 | 0.06042 | -0.007134 | 0.2355 | - | 0.2565 | 0.417 | 179 | - | - | - | - | - | - | - | - |
| bench: letras | 0.002323 | -0.06153 | 0 | - | +inf | 7.974 | 5 | - | - | - | - | - | - | - | - |
| bench: trivial | 0.5298 | 0.4322 | 0.6437 | - | 0.823 | 1.042 | 444 | - | - | - | - | - | - | - | - |

**Set completo del centro, verificacion, BTCUSDT** (a exposicion 1, con costos y funding; "CAGR real" es el CAGR deflactado con `CPIAUCSL`; "-" donde el registro no lo trae).

| Fila | CAGR | CAGR real | Max DD | DD adverso | Calmar | Sharpe | Plano (dias) | Exceso timing | n | Expectativa | PF | Acierto | Payoff | Racha perdidas | Funding |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| total | -0.2848 | -0.3127 | 0.355 | 0.3581 | -0.8024 | -2.043 | 447.1 | -0.4504 | 70 | -0.005729 | 0.4963 | 0.5143 | 0.4687 | 7 | 0.00738 |
| long | - | - | - | - | - | - | - | -0.4504 | 70 | -0.005729 | 0.4963 | 0.5143 | 0.4687 | 7 | 0.00738 |
| long_sin_funding | -0.2805 | -0.3085 | 0.3504 | - | -0.8006 | -2.01 | 447.1 | -0.4512 | 70 | -0.005624 | 0.5024 | 0.5143 | 0.4745 | 7 | 0 |
| bench: 50_50 (gate) | 0.1863 | 0.1401 | 0.2131 | - | 0.8743 | 0.773 | 169 | - | - | - | - | - | - | - | - |
| bench: bh_oro | 0.01519 | -0.02453 | 0.1042 | - | 0.1458 | 0.1749 | 170 | - | - | - | - | - | - | - | - |
| bench: bh_btc | 0.3073 | 0.2563 | 0.3543 | - | 0.8672 | 0.7898 | 188 | - | - | - | - | - | - | - | - |
| bench: cripto_eq | 0.2862 | 0.2361 | 0.4271 | - | 0.6701 | 0.707 | 240 | - | - | - | - | - | - | - | - |
| bench: sp500 | 0.09261 | 0.04976 | 0.1691 | - | 0.5475 | 0.5794 | 300 | - | - | - | - | - | - | - | - |
| bench: letras | 0.04489 | 0.003917 | 0 | - | +inf | 23.85 | 4 | - | - | - | - | - | - | - | - |
| bench: trivial | 0.2405 | 0.1921 | 0.1889 | - | 1.273 | 0.8301 | 196 | - | - | - | - | - | - | - | - |

**Set completo del centro, verificacion, ETHUSDT** (a exposicion 1, con costos y funding; "CAGR real" es el CAGR deflactado con `CPIAUCSL`; "-" donde el registro no lo trae).

| Fila | CAGR | CAGR real | Max DD | DD adverso | Calmar | Sharpe | Plano (dias) | Exceso timing | n | Expectativa | PF | Acierto | Payoff | Racha perdidas | Funding |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| total | -0.2322 | -0.2621 | 0.3119 | 0.3163 | -0.7446 | -1.366 | 408.5 | -0.3791 | 75 | -0.004114 | 0.6563 | 0.5333 | 0.5742 | 4 | 0.002947 |
| long | - | - | - | - | - | - | - | -0.3791 | 75 | -0.004114 | 0.6563 | 0.5333 | 0.5742 | 4 | 0.002947 |
| long_sin_funding | -0.2303 | -0.2603 | 0.31 | - | -0.7431 | -1.355 | 408.5 | -0.3811 | 75 | -0.004074 | 0.6582 | 0.5467 | 0.5459 | 4 | 0 |
| bench: 50_50 (gate) | 0.1863 | 0.1401 | 0.2131 | - | 0.8743 | 0.773 | 169 | - | - | - | - | - | - | - | - |
| bench: bh_oro | 0.01519 | -0.02453 | 0.1042 | - | 0.1458 | 0.1749 | 170 | - | - | - | - | - | - | - | - |
| bench: bh_btc | 0.3073 | 0.2563 | 0.3543 | - | 0.8672 | 0.7898 | 188 | - | - | - | - | - | - | - | - |
| bench: cripto_eq | 0.2862 | 0.2361 | 0.4271 | - | 0.6701 | 0.707 | 240 | - | - | - | - | - | - | - | - |
| bench: sp500 | 0.09261 | 0.04976 | 0.1691 | - | 0.5475 | 0.5794 | 300 | - | - | - | - | - | - | - | - |
| bench: letras | 0.04489 | 0.003917 | 0 | - | +inf | 23.85 | 4 | - | - | - | - | - | - | - | - |
| bench: trivial | 0.2405 | 0.1921 | 0.1889 | - | 1.273 | 0.8301 | 196 | - | - | - | - | - | - | - | - |

**Funding por lado, y el lado comprado con y sin funding** (misma lista de trades).

| Etapa | Instrumento | Bloque | Funding pagado (fraccion) | Expectativa | Exceso timing |
|---|---|---|---|---|---|
| descubrimiento | BTC | long | 0.02575 | -0.006899 | -1.032 |
| descubrimiento | BTC | long_sin_funding | 0 | -0.006707 | -1.041 |
| descubrimiento | ETH | long | 0.009539 | -0.005712 | -0.6432 |
| descubrimiento | ETH | long_sin_funding | 0 | -0.005612 | -0.6598 |
| verificacion | BTC | long | 0.00738 | -0.005729 | -0.4504 |
| verificacion | BTC | long_sin_funding | 0 | -0.005624 | -0.4512 |
| verificacion | ETH | long | 0.002947 | -0.004114 | -0.3791 |
| verificacion | ETH | long_sin_funding | 0 | -0.004074 | -0.3811 |

**CAGR al DD objetivo** (20% y 33%; exposicion, CAGR y DD que se alcanzan; `reached` si llega).

| Etapa | Instrumento | Bloque | DD objetivo | Exposicion | CAGR | Max DD | Alcanza |
|---|---|---|---|---|---|---|---|
| descubrimiento | BTC | total | 20% | 0.2281 | -0.08256 | 0.1992 | si |
| descubrimiento | BTC | total | 33% | 0.4062 | -0.1441 | 0.3294 | si |
| descubrimiento | BTC | long_sin_funding | 20% | 0.2344 | -0.08254 | 0.1995 | si |
| descubrimiento | BTC | long_sin_funding | 33% | 0.4188 | -0.1446 | 0.3309 | si |
| descubrimiento | ETH | total | 20% | 0.2844 | -0.08462 | 0.2001 | si |
| descubrimiento | ETH | total | 33% | 0.5062 | -0.1491 | 0.3298 | si |
| descubrimiento | ETH | long_sin_funding | 20% | 0.2875 | -0.08416 | 0.2002 | si |
| descubrimiento | ETH | long_sin_funding | 33% | 0.5125 | -0.1486 | 0.3303 | si |
| verificacion | BTC | total | 20% | 0.5188 | -0.1568 | 0.2 | si |
| verificacion | BTC | total | 33% | 0.9188 | -0.2643 | 0.3307 | si |
| verificacion | BTC | long_sin_funding | 20% | 0.525 | -0.1559 | 0.1993 | si |
| verificacion | BTC | long_sin_funding | 33% | 0.9313 | -0.2634 | 0.3301 | si |
| verificacion | ETH | total | 20% | 0.6125 | -0.146 | 0.2009 | si |
| verificacion | ETH | total | 33% | 1 | -0.2322 | 0.3119 | no |
| verificacion | ETH | long_sin_funding | 20% | 0.6125 | -0.1448 | 0.1996 | si |
| verificacion | ETH | long_sin_funding | 33% | 1 | -0.2303 | 0.31 | no |

**Perfil del trade** (sin los `end`; solo precio).

| Etapa | Instrumento | Bloque | bars_median | bars_p90 | hours_median | hours_p90 | mae_median | mae_max | mfe_median | mfe_max |
|---|---|---|---|---|---|---|---|---|---|---|
| descubrimiento | BTC | total | 9 | 25.7 | 9 | 25.7 | 0.03 | 0.03 | 0.01815 | 0.2223 |
| descubrimiento | BTC | long | 9 | 25.7 | 9 | 25.7 | 0.03 | 0.03 | 0.01815 | 0.2223 |
| descubrimiento | ETH | total | 7.5 | 20.5 | 7.5 | 20.5 | 0.03 | 0.03 | 0.0223 | 0.2025 |
| descubrimiento | ETH | long | 7.5 | 20.5 | 7.5 | 20.5 | 0.03 | 0.03 | 0.0223 | 0.2025 |
| verificacion | BTC | total | 17 | 37.4 | 17 | 37.4 | 0.01976 | 0.03 | 0.01082 | 0.05647 |
| verificacion | BTC | long | 17 | 37.4 | 17 | 37.4 | 0.01976 | 0.03 | 0.01082 | 0.05647 |
| verificacion | ETH | total | 17 | 36 | 17 | 36 | 0.01883 | 0.03 | 0.0131 | 0.0673 |
| verificacion | ETH | long | 17 | 36 | 17 | 36 | 0.01883 | 0.03 | 0.0131 | 0.0673 |

**Costo de ruptura y sensibilidad de costo** (descubrimiento; costo de ruptura por lado, en bps).

| Instrumento | Fila | Ruptura (bps) | Ruptura log (bps) | CAGR | CAGR real | Calmar | Sharpe | Exceso timing | Expectativa |
|---|---|---|---|---|---|---|---|---|---|
| BTC | ruptura | -19.62 | -22.26 | - | - | - | - | - | - |
| BTC | sensibilidad {"fee_pct": 0.002, "slippage_pct": 0.001, "per_side": 0.003} | - | - | -0.43 | -0.4572 | -0.5671 | -2.17 | -1.435 | -0.009881 |
| ETH | ruptura | -13.64 | -16.99 | - | - | - | - | - | - |
| ETH | sensibilidad {"fee_pct": 0.002, "slippage_pct": 0.001, "per_side": 0.003} | - | - | -0.3903 | -0.4291 | -0.6154 | -1.604 | -0.9319 | -0.008697 |

**Huecos y reentradas** (velas incompletas, trades a menos de 3 velas de un hueco, conflictos, equity en cero).

| Etapa | Instrumento | Velas incompletas | Trades junto a hueco | Eventos de funding | Conflictos | Equity en cero en |
|---|---|---|---|---|---|---|
| descubrimiento | BTC | 0 | 0 | 2731 | 0 | - |
| descubrimiento | ETH | 0 | 0 | 1999 | 0 | - |
| verificacion | BTC | 0 | 0 | 1365 | 0 | - |
| verificacion | ETH | 0 | 0 | 1365 | 0 | - |

Criterio 5, par que lo sostuvo: ninguno.

### H5/both

Centro: B=40, K=3.0, S=0.03.

**Superficie** (Calmar de descubrimiento por celda e instrumento; `C` centro, `v` vecina que cuenta, `i` vecina de un eje inerte, que no cuenta; entre parentesis, trades / stops / liquidaciones).

| Celda | BTC | ETH |
|---|---|---|
| B=20, K=2.0, S=0.03 | -0.8513 (998/337) | -0.9099 (800/351) |
| B=20, K=2.0, S=0.05 | -0.8217 (926/171) | -0.8867 (713/191) |
| B=20, K=2.0, S=0.08 | -0.8231 (883/78) | -0.8917 (661/98) |
| B=20, K=2.5, S=0.03 | -0.805 (624/231) | -0.8055 (451/205) |
| B=20, K=2.5, S=0.05 | -0.7577 (589/113) | -0.8527 (423/124) |
| B=20, K=2.5, S=0.08 | -0.7754 (568/53) | -0.8569 (411/66) |
| B=20, K=3.0, S=0.03 | -0.6184 v (300/114) | -0.7159 v (193/93) |
| B=20, K=3.0, S=0.05 | -0.6041 (288/58) | -0.7735 (187/61) |
| B=20, K=3.0, S=0.08 | -0.6586 (283/34) | -0.7657 (184/32) |
| B=40, K=2.0, S=0.03 | -0.7634 (620/276) | -0.8927 (506/289) |
| B=40, K=2.0, S=0.05 | -0.7113 (545/149) | -0.9086 (434/183) |
| B=40, K=2.0, S=0.08 | -0.7517 (504/77) | -0.901 (386/99) |
| B=40, K=2.5, S=0.03 | -0.7087 v (435/214) | -0.8262 v (318/190) |
| B=40, K=2.5, S=0.05 | -0.7032 (398/125) | -0.8333 (283/123) |
| B=40, K=2.5, S=0.08 | -0.6775 (373/62) | -0.7522 (268/67) |
| B=40, K=3.0, S=0.03 | -0.6543 C (267/140) | -0.6798 C (160/96) |
| B=40, K=3.0, S=0.05 | -0.6187 v (255/79) | -0.6405 v (152/66) |
| B=40, K=3.0, S=0.08 | -0.6371 (243/45) | -0.7348 (148/44) |
| B=80, K=2.0, S=0.03 | -0.7304 (381/220) | -0.8501 (338/226) |
| B=80, K=2.0, S=0.05 | -0.7313 (322/135) | -0.8579 (274/144) |
| B=80, K=2.0, S=0.08 | -0.7718 (283/80) | -0.8613 (239/87) |
| B=80, K=2.5, S=0.03 | -0.6965 (291/186) | -0.7146 (216/142) |
| B=80, K=2.5, S=0.05 | -0.685 (251/117) | -0.6484 (188/97) |
| B=80, K=2.5, S=0.08 | -0.6832 (222/66) | -0.7042 (161/60) |
| B=80, K=3.0, S=0.03 | -0.6574 v (191/127) | -0.6961 v (118/85) |
| B=80, K=3.0, S=0.05 | -0.681 (164/82) | -0.7419 (102/63) |
| B=80, K=3.0, S=0.08 | -0.6736 (148/46) | -0.7504 (93/41) |

**Ejes** (dispersion: minimo y maximo del Calmar a lo largo del eje con el resto en el centro; eje inerte: toda vecina da la misma lista de trades; trades compartidos: fraccion que comparte el centro con cada vecina del eje, `shared_trades_fraction`).

| Eje | Instrumento | Calmar min a max | Inerte | Trades compartidos |
|---|---|---|---|---|
| B | BTC | -0.6574 a -0.6184 | no | 0.16 / 0.13 |
| B | ETH | -0.7159 a -0.6798 | no | 0.14 / 0.13 |
| K | BTC | -0.7634 a -0.6543 | no | 0.32 |
| K | ETH | -0.8927 a -0.6798 | no | 0.26 |
| S | BTC | -0.6543 a -0.6187 | no | 0.30 |
| S | ETH | -0.7348 a -0.6405 | no | 0.24 |

**Set completo del centro, descubrimiento, BTCUSDT** (a exposicion 1, con costos y funding; "CAGR real" es el CAGR deflactado con `CPIAUCSL`; "-" donde el registro no lo trae).

| Fila | CAGR | CAGR real | Max DD | DD adverso | Calmar | Sharpe | Plano (dias) | Exceso timing | n | Expectativa | PF | Acierto | Payoff | Racha perdidas | Funding |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| total | -0.5928 | -0.6122 | 0.906 | 0.906 | -0.6543 | -2.662 | 835.2 | -2.065 | 267 | -0.007902 | 0.5473 | 0.4307 | 0.7233 | 8 | -0.04582 |
| long | - | - | - | - | - | - | - | -1.032 | 134 | -0.006899 | 0.6137 | 0.4328 | 0.8042 | 7 | 0.02575 |
| short | - | - | - | - | - | - | - | -1.034 | 133 | -0.008912 | 0.4771 | 0.4286 | 0.6362 | 9 | -0.07157 |
| long_sin_funding | - | - | - | - | - | - | - | -1.041 | 134 | -0.006707 | 0.6222 | 0.4328 | 0.8153 | 7 | 0 |
| bench: 50_50 (gate) | 0.4378 | 0.3691 | 0.4297 | - | 1.019 | 1.116 | 235 | - | - | - | - | - | - | - | - |
| bench: bh_oro | 0.05925 | 0.008576 | 0.1848 | - | 0.3205 | 0.4263 | 694 | - | - | - | - | - | - | - | - |
| bench: bh_btc | 0.4712 | 0.4009 | 0.7191 | - | 0.6553 | 0.8994 | 235 | - | - | - | - | - | - | - | - |
| bench: cripto_eq | 0.976 | 0.8816 | 0.7873 | - | 1.24 | 1.218 | 235 | - | - | - | - | - | - | - | - |
| bench: sp500 | 0.06696 | 0.01592 | 0.3392 | - | 0.1974 | 0.3799 | 181 | - | - | - | - | - | - | - | - |
| bench: letras | 0.002969 | -0.04501 | 2.5e-06 | - | 1187 | 8.26 | 6 | - | - | - | - | - | - | - | - |
| bench: trivial | 0.3577 | 0.2929 | 0.6437 | - | 0.5557 | 0.84 | 444 | - | - | - | - | - | - | - | - |

**Set completo del centro, descubrimiento, ETHUSDT** (a exposicion 1, con costos y funding; "CAGR real" es el CAGR deflactado con `CPIAUCSL`; "-" donde el registro no lo trae).

| Fila | CAGR | CAGR real | Max DD | DD adverso | Calmar | Sharpe | Plano (dias) | Exceso timing | n | Expectativa | PF | Acierto | Payoff | Racha perdidas | Funding |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| total | -0.5209 | -0.5514 | 0.7662 | 0.7702 | -0.6798 | -2.055 | 666.4 | -1.249 | 160 | -0.007796 | 0.6044 | 0.3937 | 0.9306 | 13 | -0.02852 |
| long | - | - | - | - | - | - | - | -0.6432 | 96 | -0.005712 | 0.7084 | 0.4062 | 1.035 | 8 | 0.009539 |
| short | - | - | - | - | - | - | - | -0.6063 | 64 | -0.01092 | 0.4507 | 0.375 | 0.7511 | 7 | -0.03806 |
| long_sin_funding | - | - | - | - | - | - | - | -0.6598 | 96 | -0.005612 | 0.7128 | 0.4062 | 1.042 | 8 | 0 |
| bench: 50_50 (gate) | 0.4087 | 0.3188 | 0.4297 | - | 0.9511 | 1.077 | 235 | - | - | - | - | - | - | - | - |
| bench: bh_oro | -0.03778 | -0.09908 | 0.141 | - | -0.268 | -0.1923 | 534 | - | - | - | - | - | - | - | - |
| bench: bh_btc | 0.3979 | 0.3087 | 0.7191 | - | 0.5533 | 0.8211 | 235 | - | - | - | - | - | - | - | - |
| bench: cripto_eq | 1.115 | 0.9796 | 0.7873 | - | 1.416 | 1.271 | 235 | - | - | - | - | - | - | - | - |
| bench: sp500 | 0.06042 | -0.007134 | 0.2355 | - | 0.2565 | 0.417 | 179 | - | - | - | - | - | - | - | - |
| bench: letras | 0.002323 | -0.06153 | 0 | - | +inf | 7.974 | 5 | - | - | - | - | - | - | - | - |
| bench: trivial | 0.5298 | 0.4322 | 0.6437 | - | 0.823 | 1.042 | 444 | - | - | - | - | - | - | - | - |

**Set completo del centro, verificacion, BTCUSDT** (a exposicion 1, con costos y funding; "CAGR real" es el CAGR deflactado con `CPIAUCSL`; "-" donde el registro no lo trae).

| Fila | CAGR | CAGR real | Max DD | DD adverso | Calmar | Sharpe | Plano (dias) | Exceso timing | n | Expectativa | PF | Acierto | Payoff | Racha perdidas | Funding |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| total | -0.3787 | -0.4029 | 0.5151 | 0.5167 | -0.7353 | -1.92 | 453.4 | -0.5521 | 153 | -0.003635 | 0.652 | 0.5686 | 0.4946 | 7 | -0.004415 |
| long | - | - | - | - | - | - | - | -0.4504 | 70 | -0.005729 | 0.4963 | 0.5143 | 0.4687 | 7 | 0.00738 |
| short | - | - | - | - | - | - | - | -0.1017 | 83 | -0.001868 | 0.8066 | 0.6145 | 0.5061 | 3 | -0.01179 |
| long_sin_funding | - | - | - | - | - | - | - | -0.4512 | 70 | -0.005624 | 0.5024 | 0.5143 | 0.4745 | 7 | 0 |
| bench: 50_50 (gate) | 0.1863 | 0.1401 | 0.2131 | - | 0.8743 | 0.773 | 169 | - | - | - | - | - | - | - | - |
| bench: bh_oro | 0.01519 | -0.02453 | 0.1042 | - | 0.1458 | 0.1749 | 170 | - | - | - | - | - | - | - | - |
| bench: bh_btc | 0.3073 | 0.2563 | 0.3543 | - | 0.8672 | 0.7898 | 188 | - | - | - | - | - | - | - | - |
| bench: cripto_eq | 0.2862 | 0.2361 | 0.4271 | - | 0.6701 | 0.707 | 240 | - | - | - | - | - | - | - | - |
| bench: sp500 | 0.09261 | 0.04976 | 0.1691 | - | 0.5475 | 0.5794 | 300 | - | - | - | - | - | - | - | - |
| bench: letras | 0.04489 | 0.003917 | 0 | - | +inf | 23.85 | 4 | - | - | - | - | - | - | - | - |
| bench: trivial | 0.2405 | 0.1921 | 0.1889 | - | 1.273 | 0.8301 | 196 | - | - | - | - | - | - | - | - |

**Set completo del centro, verificacion, ETHUSDT** (a exposicion 1, con costos y funding; "CAGR real" es el CAGR deflactado con `CPIAUCSL`; "-" donde el registro no lo trae).

| Fila | CAGR | CAGR real | Max DD | DD adverso | Calmar | Sharpe | Plano (dias) | Exceso timing | n | Expectativa | PF | Acierto | Payoff | Racha perdidas | Funding |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| total | -0.3667 | -0.3913 | 0.4767 | 0.4801 | -0.7692 | -1.618 | 453.4 | -0.5193 | 150 | -0.003508 | 0.6968 | 0.5533 | 0.5625 | 6 | -0.007512 |
| long | - | - | - | - | - | - | - | -0.3791 | 75 | -0.004114 | 0.6563 | 0.5333 | 0.5742 | 4 | 0.002947 |
| short | - | - | - | - | - | - | - | -0.1402 | 75 | -0.002902 | 0.7403 | 0.5733 | 0.5509 | 5 | -0.01046 |
| long_sin_funding | - | - | - | - | - | - | - | -0.3811 | 75 | -0.004074 | 0.6582 | 0.5467 | 0.5459 | 4 | 0 |
| bench: 50_50 (gate) | 0.1863 | 0.1401 | 0.2131 | - | 0.8743 | 0.773 | 169 | - | - | - | - | - | - | - | - |
| bench: bh_oro | 0.01519 | -0.02453 | 0.1042 | - | 0.1458 | 0.1749 | 170 | - | - | - | - | - | - | - | - |
| bench: bh_btc | 0.3073 | 0.2563 | 0.3543 | - | 0.8672 | 0.7898 | 188 | - | - | - | - | - | - | - | - |
| bench: cripto_eq | 0.2862 | 0.2361 | 0.4271 | - | 0.6701 | 0.707 | 240 | - | - | - | - | - | - | - | - |
| bench: sp500 | 0.09261 | 0.04976 | 0.1691 | - | 0.5475 | 0.5794 | 300 | - | - | - | - | - | - | - | - |
| bench: letras | 0.04489 | 0.003917 | 0 | - | +inf | 23.85 | 4 | - | - | - | - | - | - | - | - |
| bench: trivial | 0.2405 | 0.1921 | 0.1889 | - | 1.273 | 0.8301 | 196 | - | - | - | - | - | - | - | - |

**Funding por lado, y el lado comprado con y sin funding** (misma lista de trades).

| Etapa | Instrumento | Bloque | Funding pagado (fraccion) | Expectativa | Exceso timing |
|---|---|---|---|---|---|
| descubrimiento | BTC | long | 0.02575 | -0.006899 | -1.032 |
| descubrimiento | BTC | short | -0.07157 | -0.008912 | -1.034 |
| descubrimiento | BTC | long_sin_funding | 0 | -0.006707 | -1.041 |
| descubrimiento | ETH | long | 0.009539 | -0.005712 | -0.6432 |
| descubrimiento | ETH | short | -0.03806 | -0.01092 | -0.6063 |
| descubrimiento | ETH | long_sin_funding | 0 | -0.005612 | -0.6598 |
| verificacion | BTC | long | 0.00738 | -0.005729 | -0.4504 |
| verificacion | BTC | short | -0.01179 | -0.001868 | -0.1017 |
| verificacion | BTC | long_sin_funding | 0 | -0.005624 | -0.4512 |
| verificacion | ETH | long | 0.002947 | -0.004114 | -0.3791 |
| verificacion | ETH | short | -0.01046 | -0.002902 | -0.1402 |
| verificacion | ETH | long_sin_funding | 0 | -0.004074 | -0.3811 |

**CAGR al DD objetivo** (20% y 33%; exposicion, CAGR y DD que se alcanzan; `reached` si llega).

| Etapa | Instrumento | Bloque | DD objetivo | Exposicion | CAGR | Max DD | Alcanza |
|---|---|---|---|---|---|---|---|
| descubrimiento | BTC | total | 20% | 0.09844 | -0.08041 | 0.2003 | si |
| descubrimiento | BTC | total | 33% | 0.1758 | -0.1396 | 0.3301 | si |
| descubrimiento | ETH | total | 20% | 0.1609 | -0.1054 | 0.1993 | si |
| descubrimiento | ETH | total | 33% | 0.2875 | -0.182 | 0.3298 | si |
| verificacion | BTC | total | 20% | 0.3156 | -0.1339 | 0.1997 | si |
| verificacion | BTC | total | 33% | 0.5625 | -0.2292 | 0.3301 | si |
| verificacion | ETH | total | 20% | 0.3594 | -0.1446 | 0.1998 | si |
| verificacion | ETH | total | 33% | 0.6344 | -0.2455 | 0.3302 | si |

**Perfil del trade** (sin los `end`; solo precio).

| Etapa | Instrumento | Bloque | bars_median | bars_p90 | hours_median | hours_p90 | mae_median | mae_max | mfe_median | mfe_max |
|---|---|---|---|---|---|---|---|---|---|---|
| descubrimiento | BTC | total | 12 | 30.4 | 12 | 30.4 | 0.03 | 0.03 | 0.0138 | 0.2223 |
| descubrimiento | BTC | long | 9 | 25.7 | 9 | 25.7 | 0.03 | 0.03 | 0.01815 | 0.2223 |
| descubrimiento | BTC | short | 15 | 35 | 15 | 35 | 0.03 | 0.03 | 0.01155 | 0.1234 |
| descubrimiento | ETH | total | 9 | 23 | 9 | 23 | 0.03 | 0.03 | 0.02097 | 0.2025 |
| descubrimiento | ETH | long | 7.5 | 20.5 | 7.5 | 20.5 | 0.03 | 0.03 | 0.0223 | 0.2025 |
| descubrimiento | ETH | short | 11 | 27 | 11 | 27 | 0.03 | 0.03 | 0.01781 | 0.05898 |
| verificacion | BTC | total | 17 | 36.8 | 17 | 36.8 | 0.01706 | 0.03 | 0.0121 | 0.07715 |
| verificacion | BTC | long | 17 | 37.4 | 17 | 37.4 | 0.01976 | 0.03 | 0.01082 | 0.05647 |
| verificacion | BTC | short | 15 | 35.8 | 15 | 35.8 | 0.01586 | 0.03 | 0.01322 | 0.07715 |
| verificacion | ETH | total | 16.5 | 35 | 16.5 | 35 | 0.01628 | 0.03 | 0.0133 | 0.08264 |
| verificacion | ETH | long | 17 | 36 | 17 | 36 | 0.01883 | 0.03 | 0.0131 | 0.0673 |
| verificacion | ETH | short | 15 | 34 | 15 | 34 | 0.01512 | 0.03 | 0.0134 | 0.08264 |

**Costo de ruptura y sensibilidad de costo** (descubrimiento; costo de ruptura por lado, en bps).

| Instrumento | Fila | Ruptura (bps) | Ruptura log (bps) | CAGR | CAGR real | Calmar | Sharpe | Exceso timing | Expectativa |
|---|---|---|---|---|---|---|---|---|---|
| BTC | ruptura | -24.56 | -26.82 | - | - | - | - | - | - |
| BTC | sensibilidad {"fee_pct": 0.002, "slippage_pct": 0.001, "per_side": 0.003} | - | - | -0.7053 | -0.7193 | -0.7383 | -3.584 | -2.871 | -0.01089 |
| ETH | ruptura | -24.02 | -26.82 | - | - | - | - | - | - |
| ETH | sensibilidad {"fee_pct": 0.002, "slippage_pct": 0.001, "per_side": 0.003} | - | - | -0.6323 | -0.6557 | -0.7398 | -2.773 | -1.732 | -0.01079 |

**Huecos y reentradas** (velas incompletas, trades a menos de 3 velas de un hueco, conflictos, equity en cero).

| Etapa | Instrumento | Velas incompletas | Trades junto a hueco | Eventos de funding | Conflictos | Equity en cero en |
|---|---|---|---|---|---|---|
| descubrimiento | BTC | 0 | 0 | 2731 | 0 | - |
| descubrimiento | ETH | 0 | 0 | 1999 | 0 | - |
| verificacion | BTC | 0 | 0 | 1365 | 0 | - |
| verificacion | ETH | 0 | 0 | 1365 | 0 | - |

Lados en descubrimiento: BTC long: 134 trades; BTC short: 133 trades; ETH long: 96 trades; ETH short: 64 trades.

Criterio 5, par que lo sostuvo: ninguno.

### H6/long

Centro: R=450, L=1000.

**Superficie** (Calmar de descubrimiento por celda e instrumento; `C` centro, `v` vecina que cuenta, `i` vecina de un eje inerte, que no cuenta; entre parentesis, trades / stops / liquidaciones).

| Celda | BTC | ETH |
|---|---|---|
| R=200, L=700 | 0.2573 (159/0) | 2.889 (76/0) |
| R=200, L=1000 | 0.5621 (143/0) | 1.528 (87/0) |
| R=200, L=1500 | 0.4414 (139/0) | 1.077 (99/0) |
| R=300, L=700 | 0.02639 (140/0) | 2.573 (58/0) |
| R=300, L=1000 | 0.2477 v (120/0) | 1.985 v (65/0) |
| R=300, L=1500 | 0.1219 (120/0) | 1.845 (66/0) |
| R=450, L=700 | 0.6403 v (84/0) | 2.237 v (53/0) |
| R=450, L=1000 | 0.8753 C (60/0) | 2.084 C (47/0) |
| R=450, L=1500 | 0.8549 v (57/0) | 1.465 v (51/0) |

**Ejes** (dispersion: minimo y maximo del Calmar a lo largo del eje con el resto en el centro; eje inerte: toda vecina da la misma lista de trades; trades compartidos: fraccion que comparte el centro con cada vecina del eje, `shared_trades_fraction`).

| Eje | Instrumento | Calmar min a max | Inerte | Trades compartidos |
|---|---|---|---|---|
| R | BTC | 0.2477 a 0.8753 | no | 0.03 |
| R | ETH | 1.528 a 2.084 | no | 0.03 |
| L | BTC | 0.6403 a 0.8753 | no | 0.45 / 0.65 |
| L | ETH | 1.465 a 2.237 | no | 0.61 / 0.63 |

**Set completo del centro, descubrimiento, BTCUSDT** (a exposicion 1, con costos y funding; "CAGR real" es el CAGR deflactado con `CPIAUCSL`; "-" donde el registro no lo trae).

| Fila | CAGR | CAGR real | Max DD | DD adverso | Calmar | Sharpe | Plano (dias) | Exceso timing | n | Expectativa | PF | Acierto | Payoff | Racha perdidas | Funding |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| total | 0.4478 | 0.3586 | 0.5115 | 0.514 | 0.8753 | 1.009 | 589 | 0.6546 | 60 | 0.01996 | 2.02 | 0.2167 | 7.304 | 6 | 0.4445 |
| long | - | - | - | - | - | - | - | 0.6546 | 60 | 0.01996 | 2.02 | 0.2167 | 7.304 | 6 | 0.4445 |
| long_sin_funding | 0.7017 | 0.5969 | 0.4401 | - | 1.594 | 1.352 | 304 | 0.8147 | 60 | 0.02736 | 2.482 | 0.25 | 7.445 | 6 | 0 |
| bench: 50_50 (gate) | 0.3889 | 0.3033 | 0.4405 | - | 0.8829 | 1.068 | 284 | - | - | - | - | - | - | - | - |
| bench: bh_oro | 0.005828 | -0.05607 | 0.1848 | - | 0.03153 | 0.1128 | 743 | - | - | - | - | - | - | - | - |
| bench: bh_btc | 0.4267 | 0.3388 | 0.7191 | - | 0.5935 | 0.8541 | 284 | - | - | - | - | - | - | - | - |
| bench: cripto_eq | 1.046 | 0.9202 | 0.7873 | - | 1.329 | 1.253 | 284 | - | - | - | - | - | - | - | - |
| bench: sp500 | 0.1575 | 0.08627 | 0.2355 | - | 0.6687 | 0.8922 | 228 | - | - | - | - | - | - | - | - |
| bench: letras | 0.003474 | -0.05828 | 0 | - | +inf | 7.541 | 4 | - | - | - | - | - | - | - | - |
| bench: trivial | 0.4834 | 0.392 | 0.6437 | - | 0.751 | 1.005 | 493 | - | - | - | - | - | - | - | - |

**Set completo del centro, descubrimiento, ETHUSDT** (a exposicion 1, con costos y funding; "CAGR real" es el CAGR deflactado con `CPIAUCSL`; "-" donde el registro no lo trae).

| Fila | CAGR | CAGR real | Max DD | DD adverso | Calmar | Sharpe | Plano (dias) | Exceso timing | n | Expectativa | PF | Acierto | Payoff | Racha perdidas | Funding |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| total | 0.6629 | 0.5413 | 0.3181 | 0.3197 | 2.084 | 1.17 | 260 | 0.8385 | 47 | 0.02237 | 2.264 | 0.2128 | 8.376 | 10 | 0.2249 |
| long | - | - | - | - | - | - | - | 0.8385 | 47 | 0.02237 | 2.264 | 0.2128 | 8.376 | 10 | 0.2249 |
| long_sin_funding | 0.8716 | 0.7348 | 0.3116 | - | 2.797 | 1.381 | 260 | 0.8929 | 47 | 0.02715 | 2.549 | 0.2128 | 9.431 | 10 | 0 |
| bench: 50_50 (gate) | -0.05378 | -0.123 | 0.4405 | - | -0.1221 | 0.0338 | 284 | - | - | - | - | - | - | - | - |
| bench: bh_oro | -0.03622 | -0.1066 | 0.1724 | - | -0.2101 | -0.1982 | 266 | - | - | - | - | - | - | - | - |
| bench: bh_btc | -0.2627 | -0.3167 | 0.7191 | - | -0.3654 | -0.03441 | 284 | - | - | - | - | - | - | - | - |
| bench: cripto_eq | 0.3969 | 0.2947 | 0.7873 | - | 0.5042 | 0.8355 | 284 | - | - | - | - | - | - | - | - |
| bench: sp500 | 0.07121 | -0.007035 | 0.2355 | - | 0.3023 | 0.4689 | 228 | - | - | - | - | - | - | - | - |
| bench: letras | 0.004497 | -0.06888 | 0 | - | +inf | 8.34 | 4 | - | - | - | - | - | - | - | - |
| bench: trivial | -0.2204 | -0.2775 | 0.6437 | - | -0.3425 | -0.2715 | 493 | - | - | - | - | - | - | - | - |

**Set completo del centro, verificacion, BTCUSDT** (a exposicion 1, con costos y funding; "CAGR real" es el CAGR deflactado con `CPIAUCSL`; "-" donde el registro no lo trae).

| Fila | CAGR | CAGR real | Max DD | DD adverso | Calmar | Sharpe | Plano (dias) | Exceso timing | n | Expectativa | PF | Acierto | Payoff | Racha perdidas | Funding |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| total | 0.1006 | 0.06446 | 0.2 | 0.2004 | 0.5031 | 0.4659 | 169.7 | 0.0408 | 32 | 0.005396 | 1.326 | 0.1562 | 7.162 | 8 | 0.03649 |
| long | - | - | - | - | - | - | - | 0.0408 | 32 | 0.005396 | 1.326 | 0.1562 | 7.162 | 8 | 0.03649 |
| long_sin_funding | 0.132 | 0.09485 | 0.1968 | - | 0.6711 | 0.5591 | 169.7 | 0.05032 | 32 | 0.006534 | 1.399 | 0.1562 | 7.557 | 8 | 0 |
| bench: 50_50 (gate) | 0.1707 | 0.1322 | 0.1525 | - | 1.12 | 0.7423 | 169 | - | - | - | - | - | - | - | - |
| bench: bh_oro | 0.04944 | 0.01476 | 0.09973 | - | 0.4958 | 0.4083 | 148 | - | - | - | - | - | - | - | - |
| bench: bh_btc | 0.2413 | 0.2005 | 0.2953 | - | 0.817 | 0.6907 | 130 | - | - | - | - | - | - | - | - |
| bench: cripto_eq | 0.1469 | 0.1092 | 0.3827 | - | 0.3839 | 0.5345 | 88 | - | - | - | - | - | - | - | - |
| bench: sp500 | 0.02993 | -0.004108 | 0.1481 | - | 0.202 | 0.2536 | 274 | - | - | - | - | - | - | - | - |
| bench: letras | 0.04735 | 0.01273 | 0 | - | +inf | 24.85 | 4 | - | - | - | - | - | - | - | - |
| bench: trivial | 0.2731 | 0.2313 | 0.1889 | - | 1.446 | 0.8788 | 147 | - | - | - | - | - | - | - | - |

**Set completo del centro, verificacion, ETHUSDT** (a exposicion 1, con costos y funding; "CAGR real" es el CAGR deflactado con `CPIAUCSL`; "-" donde el registro no lo trae).

| Fila | CAGR | CAGR real | Max DD | DD adverso | Calmar | Sharpe | Plano (dias) | Exceso timing | n | Expectativa | PF | Acierto | Payoff | Racha perdidas | Funding |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| total | -0.1014 | -0.1309 | 0.3318 | 0.3341 | -0.3055 | -0.1155 | 167.2 | -0.1143 | 40 | -0.002031 | 0.8732 | 0.15 | 4.948 | 10 | 0.03346 |
| long | - | - | - | - | - | - | - | -0.1143 | 40 | -0.002031 | 0.8732 | 0.15 | 4.948 | 10 | 0.03346 |
| long_sin_funding | -0.07729 | -0.1076 | 0.3261 | - | -0.237 | -0.04277 | 167.2 | -0.09723 | 40 | -0.001196 | 0.9248 | 0.15 | 5.241 | 10 | 0 |
| bench: 50_50 (gate) | 0.1707 | 0.1322 | 0.1525 | - | 1.12 | 0.7423 | 169 | - | - | - | - | - | - | - | - |
| bench: bh_oro | 0.04944 | 0.01476 | 0.09973 | - | 0.4958 | 0.4083 | 148 | - | - | - | - | - | - | - | - |
| bench: bh_btc | 0.2413 | 0.2005 | 0.2953 | - | 0.817 | 0.6907 | 130 | - | - | - | - | - | - | - | - |
| bench: cripto_eq | 0.1469 | 0.1092 | 0.3827 | - | 0.3839 | 0.5345 | 88 | - | - | - | - | - | - | - | - |
| bench: sp500 | 0.02993 | -0.004108 | 0.1481 | - | 0.202 | 0.2536 | 274 | - | - | - | - | - | - | - | - |
| bench: letras | 0.04735 | 0.01273 | 0 | - | +inf | 24.85 | 4 | - | - | - | - | - | - | - | - |
| bench: trivial | 0.2731 | 0.2313 | 0.1889 | - | 1.446 | 0.8788 | 147 | - | - | - | - | - | - | - | - |

**Funding por lado, y el lado comprado con y sin funding** (misma lista de trades).

| Etapa | Instrumento | Bloque | Funding pagado (fraccion) | Expectativa | Exceso timing |
|---|---|---|---|---|---|
| descubrimiento | BTC | long | 0.4445 | 0.01996 | 0.6546 |
| descubrimiento | BTC | long_sin_funding | 0 | 0.02736 | 0.8147 |
| descubrimiento | ETH | long | 0.2249 | 0.02237 | 0.8385 |
| descubrimiento | ETH | long_sin_funding | 0 | 0.02715 | 0.8929 |
| verificacion | BTC | long | 0.03649 | 0.005396 | 0.0408 |
| verificacion | BTC | long_sin_funding | 0 | 0.006534 | 0.05032 |
| verificacion | ETH | long | 0.03346 | -0.002031 | -0.1143 |
| verificacion | ETH | long_sin_funding | 0 | -0.001196 | -0.09723 |

**CAGR al DD objetivo** (20% y 33%; exposicion, CAGR y DD que se alcanzan; `reached` si llega).

| Etapa | Instrumento | Bloque | DD objetivo | Exposicion | CAGR | Max DD | Alcanza |
|---|---|---|---|---|---|---|---|
| descubrimiento | BTC | total | 20% | 0.2688 | 0.1392 | 0.2009 | si |
| descubrimiento | BTC | total | 33% | 0.5125 | 0.2544 | 0.3297 | si |
| descubrimiento | BTC | long_sin_funding | 20% | 0.3516 | 0.2579 | 0.2004 | si |
| descubrimiento | BTC | long_sin_funding | 33% | 0.6625 | 0.4782 | 0.3303 | si |
| descubrimiento | ETH | total | 20% | 0.5125 | 0.3472 | 0.2006 | si |
| descubrimiento | ETH | total | 33% | 1 | 0.6629 | 0.3181 | no |
| descubrimiento | ETH | long_sin_funding | 20% | 0.525 | 0.4504 | 0.2002 | si |
| descubrimiento | ETH | long_sin_funding | 33% | 1 | 0.8716 | 0.3116 | no |
| verificacion | BTC | total | 20% | 0.9969 | 0.1005 | 0.1994 | si |
| verificacion | BTC | total | 33% | 1 | 0.1006 | 0.2 | no |
| verificacion | BTC | long_sin_funding | 20% | 1 | 0.132 | 0.1968 | no |
| verificacion | BTC | long_sin_funding | 33% | 1 | 0.132 | 0.1968 | no |
| verificacion | ETH | total | 20% | 0.5469 | -0.04601 | 0.2 | si |
| verificacion | ETH | total | 33% | 0.9938 | -0.1005 | 0.3301 | si |
| verificacion | ETH | long_sin_funding | 20% | 0.5563 | -0.03213 | 0.1993 | si |
| verificacion | ETH | long_sin_funding | 33% | 1 | -0.07729 | 0.3261 | no |

**Perfil del trade** (sin los `end`; solo precio).

| Etapa | Instrumento | Bloque | bars_median | bars_p90 | hours_median | hours_p90 | mae_median | mae_max | mfe_median | mfe_max |
|---|---|---|---|---|---|---|---|---|---|---|
| descubrimiento | BTC | total | 30.5 | 503.3 | 30.5 | 503.3 | 0.02102 | 0.09727 | 0.03159 | 1.255 |
| descubrimiento | BTC | long | 30.5 | 503.3 | 30.5 | 503.3 | 0.02102 | 0.09727 | 0.03159 | 1.255 |
| descubrimiento | ETH | total | 10 | 477.4 | 10 | 477.4 | 0.02115 | 0.08839 | 0.02087 | 0.922 |
| descubrimiento | ETH | long | 10 | 477.4 | 10 | 477.4 | 0.02115 | 0.08839 | 0.02087 | 0.922 |
| verificacion | BTC | total | 19 | 315 | 19 | 315 | 0.01347 | 0.05933 | 0.01 | 0.434 |
| verificacion | BTC | long | 19 | 315 | 19 | 315 | 0.01347 | 0.05933 | 0.01 | 0.434 |
| verificacion | ETH | total | 9.5 | 205.2 | 9.5 | 205.2 | 0.01097 | 0.07341 | 0.008251 | 0.3947 |
| verificacion | ETH | long | 9.5 | 205.2 | 9.5 | 205.2 | 0.01097 | 0.07341 | 0.008251 | 0.3947 |

**Costo de ruptura y sensibilidad de costo** (descubrimiento; costo de ruptura por lado, en bps).

| Instrumento | Fila | Ruptura (bps) | Ruptura log (bps) | CAGR | CAGR real | Calmar | Sharpe | Exceso timing | Expectativa |
|---|---|---|---|---|---|---|---|---|---|
| BTC | ruptura | 112.8 | 83.06 | - | - | - | - | - | - |
| BTC | sensibilidad {"fee_pct": 0.002, "slippage_pct": 0.001, "per_side": 0.003} | - | - | 0.3347 | 0.2525 | 0.6118 | 0.8368 | 0.4737 | 0.01689 |
| ETH | ruptura | 124.6 | 98.58 | - | - | - | - | - | - |
| ETH | sensibilidad {"fee_pct": 0.002, "slippage_pct": 0.001, "per_side": 0.003} | - | - | 0.5183 | 0.4073 | 1.529 | 1.007 | 0.6969 | 0.0193 |

**Huecos y reentradas** (velas incompletas, trades a menos de 3 velas de un hueco, conflictos, equity en cero).

| Etapa | Instrumento | Velas incompletas | Trades junto a hueco | Eventos de funding | Conflictos | Equity en cero en |
|---|---|---|---|---|---|---|
| descubrimiento | BTC | 0 | 0 | 2438 | 0 | - |
| descubrimiento | ETH | 0 | 0 | 1706 | 0 | - |
| verificacion | BTC | 0 | 0 | 1219 | 0 | - |
| verificacion | ETH | 0 | 0 | 1219 | 0 | - |

Criterio 5, par que lo sostuvo: ninguno.

### H6/both

Centro: R=450, L=1000.

**Superficie** (Calmar de descubrimiento por celda e instrumento; `C` centro, `v` vecina que cuenta, `i` vecina de un eje inerte, que no cuenta; entre parentesis, trades / stops / liquidaciones).

| Celda | BTC | ETH |
|---|---|---|
| R=200, L=700 | 0.04389 (295/0) | 4.536 (160/0) |
| R=200, L=1000 | 0.4475 (275/0) | 2.075 (167/0) |
| R=200, L=1500 | 0.2373 (281/0) | 0.6411 (165/0) |
| R=300, L=700 | -0.1714 (258/0) | 5.325 (125/0) |
| R=300, L=1000 | 0.08668 v (234/0) | 2.671 v (127/0) |
| R=300, L=1500 | 0.04691 (232/0) | 1.257 (109/0) |
| R=450, L=700 | 0.3926 v (177/0) | 2.471 v (118/0) |
| R=450, L=1000 | 0.8593 C (136/0) | 1.245 C (105/0) |
| R=450, L=1500 | 0.9973 v (121/0) | 0.2915 v (99/0) |

**Ejes** (dispersion: minimo y maximo del Calmar a lo largo del eje con el resto en el centro; eje inerte: toda vecina da la misma lista de trades; trades compartidos: fraccion que comparte el centro con cada vecina del eje, `shared_trades_fraction`).

| Eje | Instrumento | Calmar min a max | Inerte | Trades compartidos |
|---|---|---|---|---|
| R | BTC | 0.08668 a 0.8593 | no | 0.03 |
| R | ETH | 1.245 a 2.671 | no | 0.05 |
| L | BTC | 0.3926 a 0.9973 | no | 0.43 / 0.58 |
| L | ETH | 0.2915 a 2.471 | no | 0.53 / 0.57 |

**Set completo del centro, descubrimiento, BTCUSDT** (a exposicion 1, con costos y funding; "CAGR real" es el CAGR deflactado con `CPIAUCSL`; "-" donde el registro no lo trae).

| Fila | CAGR | CAGR real | Max DD | DD adverso | Calmar | Sharpe | Plano (dias) | Exceso timing | n | Expectativa | PF | Acierto | Payoff | Racha perdidas | Funding |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| total | 0.5071 | 0.4143 | 0.5901 | 0.5928 | 0.8593 | 0.9735 | 525.7 | 1.4 | 136 | 0.01045 | 1.586 | 0.1985 | 6.402 | 14 | 0.3939 |
| long | - | - | - | - | - | - | - | 0.6546 | 60 | 0.01996 | 2.02 | 0.2167 | 7.304 | 6 | 0.4445 |
| short | - | - | - | - | - | - | - | 0.7458 | 76 | 0.002935 | 1.178 | 0.1842 | 5.218 | 19 | -0.05058 |
| long_sin_funding | - | - | - | - | - | - | - | 0.8147 | 60 | 0.02736 | 2.482 | 0.25 | 7.445 | 6 | 0 |
| bench: 50_50 (gate) | 0.3889 | 0.3033 | 0.4405 | - | 0.8829 | 1.068 | 284 | - | - | - | - | - | - | - | - |
| bench: bh_oro | 0.005828 | -0.05607 | 0.1848 | - | 0.03153 | 0.1128 | 743 | - | - | - | - | - | - | - | - |
| bench: bh_btc | 0.4267 | 0.3388 | 0.7191 | - | 0.5935 | 0.8541 | 284 | - | - | - | - | - | - | - | - |
| bench: cripto_eq | 1.046 | 0.9202 | 0.7873 | - | 1.329 | 1.253 | 284 | - | - | - | - | - | - | - | - |
| bench: sp500 | 0.1575 | 0.08627 | 0.2355 | - | 0.6687 | 0.8922 | 228 | - | - | - | - | - | - | - | - |
| bench: letras | 0.003474 | -0.05828 | 0 | - | +inf | 7.541 | 4 | - | - | - | - | - | - | - | - |
| bench: trivial | 0.4834 | 0.392 | 0.6437 | - | 0.751 | 1.005 | 493 | - | - | - | - | - | - | - | - |

**Set completo del centro, descubrimiento, ETHUSDT** (a exposicion 1, con costos y funding; "CAGR real" es el CAGR deflactado con `CPIAUCSL`; "-" donde el registro no lo trae).

| Fila | CAGR | CAGR real | Max DD | DD adverso | Calmar | Sharpe | Plano (dias) | Exceso timing | n | Expectativa | PF | Acierto | Payoff | Racha perdidas | Funding |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| total | 0.5288 | 0.4171 | 0.4248 | 0.4269 | 1.245 | 0.9304 | 288.2 | 1.359 | 105 | 0.01078 | 1.552 | 0.181 | 7.025 | 13 | 0.1916 |
| long | - | - | - | - | - | - | - | 0.8385 | 47 | 0.02237 | 2.264 | 0.2128 | 8.376 | 10 | 0.2249 |
| short | - | - | - | - | - | - | - | 0.5207 | 58 | 0.001378 | 1.066 | 0.1552 | 5.802 | 13 | -0.03332 |
| long_sin_funding | - | - | - | - | - | - | - | 0.8929 | 47 | 0.02715 | 2.549 | 0.2128 | 9.431 | 10 | 0 |
| bench: 50_50 (gate) | -0.05378 | -0.123 | 0.4405 | - | -0.1221 | 0.0338 | 284 | - | - | - | - | - | - | - | - |
| bench: bh_oro | -0.03622 | -0.1066 | 0.1724 | - | -0.2101 | -0.1982 | 266 | - | - | - | - | - | - | - | - |
| bench: bh_btc | -0.2627 | -0.3167 | 0.7191 | - | -0.3654 | -0.03441 | 284 | - | - | - | - | - | - | - | - |
| bench: cripto_eq | 0.3969 | 0.2947 | 0.7873 | - | 0.5042 | 0.8355 | 284 | - | - | - | - | - | - | - | - |
| bench: sp500 | 0.07121 | -0.007035 | 0.2355 | - | 0.3023 | 0.4689 | 228 | - | - | - | - | - | - | - | - |
| bench: letras | 0.004497 | -0.06888 | 0 | - | +inf | 8.34 | 4 | - | - | - | - | - | - | - | - |
| bench: trivial | -0.2204 | -0.2775 | 0.6437 | - | -0.3425 | -0.2715 | 493 | - | - | - | - | - | - | - | - |

**Set completo del centro, verificacion, BTCUSDT** (a exposicion 1, con costos y funding; "CAGR real" es el CAGR deflactado con `CPIAUCSL`; "-" donde el registro no lo trae).

| Fila | CAGR | CAGR real | Max DD | DD adverso | Calmar | Sharpe | Plano (dias) | Exceso timing | n | Expectativa | PF | Acierto | Payoff | Racha perdidas | Funding |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| total | -0.09768 | -0.1273 | 0.3033 | 0.3062 | -0.322 | -0.04638 | 169.7 | -0.008159 | 74 | -0.0004395 | 0.9684 | 0.1892 | 4.15 | 17 | 0.01946 |
| long | - | - | - | - | - | - | - | 0.0408 | 32 | 0.005396 | 1.326 | 0.1562 | 7.162 | 8 | 0.03649 |
| short | - | - | - | - | - | - | - | -0.04895 | 42 | -0.004885 | 0.5905 | 0.2143 | 2.165 | 14 | -0.01702 |
| long_sin_funding | - | - | - | - | - | - | - | 0.05032 | 32 | 0.006534 | 1.399 | 0.1562 | 7.557 | 8 | 0 |
| bench: 50_50 (gate) | 0.1707 | 0.1322 | 0.1525 | - | 1.12 | 0.7423 | 169 | - | - | - | - | - | - | - | - |
| bench: bh_oro | 0.04944 | 0.01476 | 0.09973 | - | 0.4958 | 0.4083 | 148 | - | - | - | - | - | - | - | - |
| bench: bh_btc | 0.2413 | 0.2005 | 0.2953 | - | 0.817 | 0.6907 | 130 | - | - | - | - | - | - | - | - |
| bench: cripto_eq | 0.1469 | 0.1092 | 0.3827 | - | 0.3839 | 0.5345 | 88 | - | - | - | - | - | - | - | - |
| bench: sp500 | 0.02993 | -0.004108 | 0.1481 | - | 0.202 | 0.2536 | 274 | - | - | - | - | - | - | - | - |
| bench: letras | 0.04735 | 0.01273 | 0 | - | +inf | 24.85 | 4 | - | - | - | - | - | - | - | - |
| bench: trivial | 0.2731 | 0.2313 | 0.1889 | - | 1.446 | 0.8788 | 147 | - | - | - | - | - | - | - | - |

**Set completo del centro, verificacion, ETHUSDT** (a exposicion 1, con costos y funding; "CAGR real" es el CAGR deflactado con `CPIAUCSL`; "-" donde el registro no lo trae).

| Fila | CAGR | CAGR real | Max DD | DD adverso | Calmar | Sharpe | Plano (dias) | Exceso timing | n | Expectativa | PF | Acierto | Payoff | Racha perdidas | Funding |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| total | -0.224 | -0.2495 | 0.4867 | 0.4868 | -0.4603 | -0.2261 | 240.2 | -0.1069 | 83 | -0.002713 | 0.8032 | 0.1807 | 3.641 | 12 | 0.03395 |
| long | - | - | - | - | - | - | - | -0.1143 | 40 | -0.002031 | 0.8732 | 0.15 | 4.948 | 10 | 0.03346 |
| short | - | - | - | - | - | - | - | 0.007385 | 43 | -0.003347 | 0.7142 | 0.2093 | 2.698 | 10 | 0.0004807 |
| long_sin_funding | - | - | - | - | - | - | - | -0.09723 | 40 | -0.001196 | 0.9248 | 0.15 | 5.241 | 10 | 0 |
| bench: 50_50 (gate) | 0.1707 | 0.1322 | 0.1525 | - | 1.12 | 0.7423 | 169 | - | - | - | - | - | - | - | - |
| bench: bh_oro | 0.04944 | 0.01476 | 0.09973 | - | 0.4958 | 0.4083 | 148 | - | - | - | - | - | - | - | - |
| bench: bh_btc | 0.2413 | 0.2005 | 0.2953 | - | 0.817 | 0.6907 | 130 | - | - | - | - | - | - | - | - |
| bench: cripto_eq | 0.1469 | 0.1092 | 0.3827 | - | 0.3839 | 0.5345 | 88 | - | - | - | - | - | - | - | - |
| bench: sp500 | 0.02993 | -0.004108 | 0.1481 | - | 0.202 | 0.2536 | 274 | - | - | - | - | - | - | - | - |
| bench: letras | 0.04735 | 0.01273 | 0 | - | +inf | 24.85 | 4 | - | - | - | - | - | - | - | - |
| bench: trivial | 0.2731 | 0.2313 | 0.1889 | - | 1.446 | 0.8788 | 147 | - | - | - | - | - | - | - | - |

**Funding por lado, y el lado comprado con y sin funding** (misma lista de trades).

| Etapa | Instrumento | Bloque | Funding pagado (fraccion) | Expectativa | Exceso timing |
|---|---|---|---|---|---|
| descubrimiento | BTC | long | 0.4445 | 0.01996 | 0.6546 |
| descubrimiento | BTC | short | -0.05058 | 0.002935 | 0.7458 |
| descubrimiento | BTC | long_sin_funding | 0 | 0.02736 | 0.8147 |
| descubrimiento | ETH | long | 0.2249 | 0.02237 | 0.8385 |
| descubrimiento | ETH | short | -0.03332 | 0.001378 | 0.5207 |
| descubrimiento | ETH | long_sin_funding | 0 | 0.02715 | 0.8929 |
| verificacion | BTC | long | 0.03649 | 0.005396 | 0.0408 |
| verificacion | BTC | short | -0.01702 | -0.004885 | -0.04895 |
| verificacion | BTC | long_sin_funding | 0 | 0.006534 | 0.05032 |
| verificacion | ETH | long | 0.03346 | -0.002031 | -0.1143 |
| verificacion | ETH | short | 0.0004807 | -0.003347 | 0.007385 |
| verificacion | ETH | long_sin_funding | 0 | -0.001196 | -0.09723 |

**CAGR al DD objetivo** (20% y 33%; exposicion, CAGR y DD que se alcanzan; `reached` si llega).

| Etapa | Instrumento | Bloque | DD objetivo | Exposicion | CAGR | Max DD | Alcanza |
|---|---|---|---|---|---|---|---|
| descubrimiento | BTC | total | 20% | 0.2188 | 0.1374 | 0.1998 | si |
| descubrimiento | BTC | total | 33% | 0.4125 | 0.249 | 0.3303 | si |
| descubrimiento | ETH | total | 20% | 0.3812 | 0.2552 | 0.1993 | si |
| descubrimiento | ETH | total | 33% | 0.7375 | 0.438 | 0.3293 | si |
| verificacion | BTC | total | 20% | 0.6125 | -0.04341 | 0.2003 | si |
| verificacion | BTC | total | 33% | 1 | -0.09768 | 0.3033 | no |
| verificacion | ETH | total | 20% | 0.3344 | -0.06816 | 0.2001 | si |
| verificacion | ETH | total | 33% | 0.6016 | -0.1285 | 0.3304 | si |

**Perfil del trade** (sin los `end`; solo precio).

| Etapa | Instrumento | Bloque | bars_median | bars_p90 | hours_median | hours_p90 | mae_median | mae_max | mfe_median | mfe_max |
|---|---|---|---|---|---|---|---|---|---|---|
| descubrimiento | BTC | total | 27.5 | 319.5 | 27.5 | 319.5 | 0.01456 | 0.09727 | 0.01911 | 1.255 |
| descubrimiento | BTC | long | 30.5 | 503.3 | 30.5 | 503.3 | 0.02102 | 0.09727 | 0.03159 | 1.255 |
| descubrimiento | BTC | short | 23 | 290.5 | 23 | 290.5 | 0.01138 | 0.09463 | 0.01353 | 0.4791 |
| descubrimiento | ETH | total | 11 | 324.8 | 11 | 324.8 | 0.01946 | 0.1866 | 0.02201 | 0.922 |
| descubrimiento | ETH | long | 10 | 477.4 | 10 | 477.4 | 0.02115 | 0.08839 | 0.02087 | 0.922 |
| descubrimiento | ETH | short | 21 | 304.6 | 21 | 304.6 | 0.01714 | 0.1866 | 0.02454 | 0.6966 |
| verificacion | BTC | total | 23.5 | 323.9 | 23.5 | 323.9 | 0.009595 | 0.05933 | 0.01295 | 0.434 |
| verificacion | BTC | long | 19 | 315 | 19 | 315 | 0.01347 | 0.05933 | 0.01 | 0.434 |
| verificacion | BTC | short | 27 | 315.7 | 27 | 315.7 | 0.009082 | 0.05512 | 0.02049 | 0.201 |
| verificacion | ETH | total | 24 | 342 | 24 | 342 | 0.009386 | 0.09034 | 0.01725 | 0.3947 |
| verificacion | ETH | long | 9.5 | 205.2 | 9.5 | 205.2 | 0.01097 | 0.07341 | 0.008251 | 0.3947 |
| verificacion | ETH | short | 59 | 346.8 | 59 | 346.8 | 0.009355 | 0.09034 | 0.02592 | 0.2395 |

**Costo de ruptura y sensibilidad de costo** (descubrimiento; costo de ruptura por lado, en bps).

| Instrumento | Fila | Ruptura (bps) | Ruptura log (bps) | CAGR | CAGR real | Calmar | Sharpe | Exceso timing | Expectativa |
|---|---|---|---|---|---|---|---|---|---|
| BTC | ruptura | 66.83 | 47.54 | - | - | - | - | - | - |
| BTC | sensibilidad {"fee_pct": 0.002, "slippage_pct": 0.001, "per_side": 0.003} | - | - | 0.2523 | 0.1752 | 0.401 | 0.6725 | 0.9884 | 0.007418 |
| ETH | ruptura | 68.43 | 46.3 | - | - | - | - | - | - |
| ETH | sensibilidad {"fee_pct": 0.002, "slippage_pct": 0.001, "per_side": 0.003} | - | - | 0.2476 | 0.1565 | 0.4765 | 0.6717 | 1.043 | 0.007745 |

**Huecos y reentradas** (velas incompletas, trades a menos de 3 velas de un hueco, conflictos, equity en cero).

| Etapa | Instrumento | Velas incompletas | Trades junto a hueco | Eventos de funding | Conflictos | Equity en cero en |
|---|---|---|---|---|---|---|
| descubrimiento | BTC | 0 | 0 | 2438 | 0 | - |
| descubrimiento | ETH | 0 | 0 | 1706 | 0 | - |
| verificacion | BTC | 0 | 0 | 1219 | 0 | - |
| verificacion | ETH | 0 | 0 | 1219 | 0 | - |

Lados en descubrimiento: BTC long: 60 trades; BTC short: 76 trades; ETH long: 47 trades; ETH short: 58 trades.

Criterio 5, par que lo sostuvo: ninguno.

### H7/long

Centro: F=1, S=100.

**Superficie** (Calmar de descubrimiento por celda e instrumento; `C` centro, `v` vecina que cuenta, `i` vecina de un eje inerte, que no cuenta; entre parentesis, trades / stops / liquidaciones).

| Celda | BTC | ETH |
|---|---|---|
| F=1, S=50 | 0.08267 v (165/0) | 0.3963 v (111/0) |
| F=1, S=100 | 0.2195 C (100/0) | 0.246 C (71/0) |
| F=1, S=150 | 0.6922 v (71/0) | 0.3944 v (55/0) |
| F=10, S=50 | -0.01949 (68/0) | 0.2651 (39/0) |
| F=10, S=100 | 0.3542 v (40/0) | 1.231 v (21/0) |
| F=10, S=150 | 1.178 (26/0) | 1.437 (13/0) |
| F=20, S=50 | 0.2288 (45/0) | 0.08541 (27/0) |
| F=20, S=100 | 0.5271 (29/0) | 1.635 (15/0) |
| F=20, S=150 | 1.023 (24/0) | 0.3491 (13/0) |

**Ejes** (dispersion: minimo y maximo del Calmar a lo largo del eje con el resto en el centro; eje inerte: toda vecina da la misma lista de trades; trades compartidos: fraccion que comparte el centro con cada vecina del eje, `shared_trades_fraction`).

| Eje | Instrumento | Calmar min a max | Inerte | Trades compartidos |
|---|---|---|---|---|
| F | BTC | 0.2195 a 0.5271 | no | 0.00 |
| F | ETH | 0.246 a 1.635 | no | 0.01 |
| S | BTC | 0.08267 a 0.6922 | no | 0.09 / 0.08 |
| S | ETH | 0.246 a 0.3963 | no | 0.03 / 0.10 |

**Set completo del centro, descubrimiento, BTCUSDT** (a exposicion 1, con costos y funding; "CAGR real" es el CAGR deflactado con `CPIAUCSL`; "-" donde el registro no lo trae).

| Fila | CAGR | CAGR real | Max DD | DD adverso | Calmar | Sharpe | Plano (dias) | Exceso timing | n | Expectativa | PF | Acierto | Payoff | Racha perdidas | Funding |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| total | 0.1445 | 0.07313 | 0.6585 | 0.6612 | 0.2195 | 0.5192 | 605.8 | 0.1045 | 100 | 0.007114 | 1.37 | 0.14 | 8.414 | 27 | 0.4553 |
| long | - | - | - | - | - | - | - | 0.1045 | 100 | 0.007114 | 1.37 | 0.14 | 8.414 | 27 | 0.4553 |
| long_sin_funding | 0.3612 | 0.2763 | 0.5813 | - | 0.6213 | 0.8495 | 605.8 | 0.2469 | 100 | 0.01166 | 1.64 | 0.15 | 9.296 | 24 | 0 |
| bench: 50_50 (gate) | 0.3843 | 0.2979 | 0.4405 | - | 0.8725 | 1.048 | 301 | - | - | - | - | - | - | - | - |
| bench: bh_oro | -0.02747 | -0.08824 | 0.1848 | - | -0.1486 | -0.1052 | 760 | - | - | - | - | - | - | - | - |
| bench: bh_btc | 0.4325 | 0.3431 | 0.7191 | - | 0.6015 | 0.8579 | 301 | - | - | - | - | - | - | - | - |
| bench: cripto_eq | 1.126 | 0.9938 | 0.7873 | - | 1.431 | 1.29 | 301 | - | - | - | - | - | - | - | - |
| bench: sp500 | 0.09108 | 0.02265 | 0.2355 | - | 0.3867 | 0.5749 | 242 | - | - | - | - | - | - | - | - |
| bench: letras | 0.004053 | -0.05892 | 0 | - | +inf | 7.672 | 4 | - | - | - | - | - | - | - | - |
| bench: trivial | 0.5281 | 0.4327 | 0.6437 | - | 0.8203 | 1.06 | 510 | - | - | - | - | - | - | - | - |

**Set completo del centro, descubrimiento, ETHUSDT** (a exposicion 1, con costos y funding; "CAGR real" es el CAGR deflactado con `CPIAUCSL`; "-" donde el registro no lo trae).

| Fila | CAGR | CAGR real | Max DD | DD adverso | Calmar | Sharpe | Plano (dias) | Exceso timing | n | Expectativa | PF | Acierto | Payoff | Racha perdidas | Funding |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| total | 0.1257 | 0.04261 | 0.5108 | 0.5181 | 0.246 | 0.4976 | 299.7 | 0.3038 | 71 | 0.006251 | 1.274 | 0.1549 | 6.947 | 12 | 0.202 |
| long | - | - | - | - | - | - | - | 0.3038 | 71 | 0.006251 | 1.274 | 0.1549 | 6.947 | 12 | 0.202 |
| long_sin_funding | 0.2582 | 0.1654 | 0.5051 | - | 0.5113 | 0.676 | 299.7 | 0.3772 | 71 | 0.009092 | 1.401 | 0.1549 | 7.642 | 12 | 0 |
| bench: 50_50 (gate) | -0.2437 | -0.2995 | 0.4405 | - | -0.5533 | -0.6415 | 301 | - | - | - | - | - | - | - | - |
| bench: bh_oro | -0.01187 | -0.08469 | 0.1724 | - | -0.06887 | -0.02267 | 266 | - | - | - | - | - | - | - | - |
| bench: bh_btc | -0.5211 | -0.5565 | 0.7191 | - | -0.7247 | -0.6612 | 301 | - | - | - | - | - | - | - | - |
| bench: cripto_eq | 0.04736 | -0.02996 | 0.7873 | - | 0.06015 | 0.5297 | 301 | - | - | - | - | - | - | - | - |
| bench: sp500 | -0.0001058 | -0.07418 | 0.2355 | - | -0.000449 | 0.09157 | 242 | - | - | - | - | - | - | - | - |
| bench: letras | 0.005503 | -0.06899 | 0 | - | +inf | 8.923 | 4 | - | - | - | - | - | - | - | - |
| bench: trivial | -0.4739 | -0.5127 | 0.6437 | - | -0.7362 | -1.354 | 510 | - | - | - | - | - | - | - | - |

**Set completo del centro, verificacion, BTCUSDT** (a exposicion 1, con costos y funding; "CAGR real" es el CAGR deflactado con `CPIAUCSL`; "-" donde el registro no lo trae).

| Fila | CAGR | CAGR real | Max DD | DD adverso | Calmar | Sharpe | Plano (dias) | Exceso timing | n | Expectativa | PF | Acierto | Payoff | Racha perdidas | Funding |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| total | 0.1751 | 0.1348 | 0.2459 | 0.2485 | 0.7119 | 0.6419 | 169.5 | 0.05352 | 56 | 0.004534 | 1.45 | 0.1071 | 12.08 | 14 | 0.04333 |
| long | - | - | - | - | - | - | - | 0.05352 | 56 | 0.004534 | 1.45 | 0.1071 | 12.08 | 14 | 0.04333 |
| long_sin_funding | 0.217 | 0.1753 | 0.2412 | - | 0.8997 | 0.7455 | 169.5 | 0.06243 | 56 | 0.005306 | 1.538 | 0.1071 | 12.81 | 14 | 0 |
| bench: 50_50 (gate) | 0.2556 | 0.2125 | 0.1545 | - | 1.654 | 1.009 | 169 | - | - | - | - | - | - | - | - |
| bench: bh_oro | 0.07301 | 0.0362 | 0.09973 | - | 0.732 | 0.562 | 148 | - | - | - | - | - | - | - | - |
| bench: bh_btc | 0.3997 | 0.3516 | 0.2953 | - | 1.353 | 0.9415 | 130 | - | - | - | - | - | - | - | - |
| bench: cripto_eq | 0.2173 | 0.1755 | 0.3827 | - | 0.5677 | 0.6244 | 88 | - | - | - | - | - | - | - | - |
| bench: sp500 | 0.08793 | 0.05061 | 0.1298 | - | 0.6776 | 0.5612 | 142 | - | - | - | - | - | - | - | - |
| bench: letras | 0.04806 | 0.01211 | 0 | - | +inf | 25.09 | 4 | - | - | - | - | - | - | - | - |
| bench: trivial | 0.2866 | 0.2425 | 0.1889 | - | 1.518 | 0.8977 | 130 | - | - | - | - | - | - | - | - |

**Set completo del centro, verificacion, ETHUSDT** (a exposicion 1, con costos y funding; "CAGR real" es el CAGR deflactado con `CPIAUCSL`; "-" donde el registro no lo trae).

| Fila | CAGR | CAGR real | Max DD | DD adverso | Calmar | Sharpe | Plano (dias) | Exceso timing | n | Expectativa | PF | Acierto | Payoff | Racha perdidas | Funding |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| total | -0.08463 | -0.116 | 0.3661 | 0.3691 | -0.2312 | -0.03605 | 167 | -0.08091 | 58 | -0.00113 | 0.91 | 0.1379 | 5.687 | 20 | 0.03705 |
| long | - | - | - | - | - | - | - | -0.08091 | 58 | -0.00113 | 0.91 | 0.1379 | 5.687 | 20 | 0.03705 |
| long_sin_funding | -0.05535 | -0.08769 | 0.3594 | - | -0.154 | 0.04497 | 167 | -0.06398 | 58 | -0.000492 | 0.9605 | 0.1379 | 6.003 | 20 | 0 |
| bench: 50_50 (gate) | 0.2556 | 0.2125 | 0.1545 | - | 1.654 | 1.009 | 169 | - | - | - | - | - | - | - | - |
| bench: bh_oro | 0.07301 | 0.0362 | 0.09973 | - | 0.732 | 0.562 | 148 | - | - | - | - | - | - | - | - |
| bench: bh_btc | 0.3997 | 0.3516 | 0.2953 | - | 1.353 | 0.9415 | 130 | - | - | - | - | - | - | - | - |
| bench: cripto_eq | 0.2173 | 0.1755 | 0.3827 | - | 0.5677 | 0.6244 | 88 | - | - | - | - | - | - | - | - |
| bench: sp500 | 0.08793 | 0.05061 | 0.1298 | - | 0.6776 | 0.5612 | 142 | - | - | - | - | - | - | - | - |
| bench: letras | 0.04806 | 0.01211 | 0 | - | +inf | 25.09 | 4 | - | - | - | - | - | - | - | - |
| bench: trivial | 0.2866 | 0.2425 | 0.1889 | - | 1.518 | 0.8977 | 130 | - | - | - | - | - | - | - | - |

**Funding por lado, y el lado comprado con y sin funding** (misma lista de trades).

| Etapa | Instrumento | Bloque | Funding pagado (fraccion) | Expectativa | Exceso timing |
|---|---|---|---|---|---|
| descubrimiento | BTC | long | 0.4553 | 0.007114 | 0.1045 |
| descubrimiento | BTC | long_sin_funding | 0 | 0.01166 | 0.2469 |
| descubrimiento | ETH | long | 0.202 | 0.006251 | 0.3038 |
| descubrimiento | ETH | long_sin_funding | 0 | 0.009092 | 0.3772 |
| verificacion | BTC | long | 0.04333 | 0.004534 | 0.05352 |
| verificacion | BTC | long_sin_funding | 0 | 0.005306 | 0.06243 |
| verificacion | ETH | long | 0.03705 | -0.00113 | -0.08091 |
| verificacion | ETH | long_sin_funding | 0 | -0.000492 | -0.06398 |

**CAGR al DD objetivo** (20% y 33%; exposicion, CAGR y DD que se alcanzan; `reached` si llega).

| Etapa | Instrumento | Bloque | DD objetivo | Exposicion | CAGR | Max DD | Alcanza |
|---|---|---|---|---|---|---|---|
| descubrimiento | BTC | total | 20% | 0.1859 | 0.05523 | 0.1999 | si |
| descubrimiento | BTC | total | 33% | 0.3438 | 0.09151 | 0.3291 | si |
| descubrimiento | BTC | long_sin_funding | 20% | 0.2313 | 0.1174 | 0.2004 | si |
| descubrimiento | BTC | long_sin_funding | 33% | 0.4313 | 0.2032 | 0.3297 | si |
| descubrimiento | ETH | total | 20% | 0.2781 | 0.07356 | 0.2004 | si |
| descubrimiento | ETH | total | 33% | 0.5219 | 0.1131 | 0.3296 | si |
| descubrimiento | ETH | long_sin_funding | 20% | 0.2812 | 0.1138 | 0.1997 | si |
| descubrimiento | ETH | long_sin_funding | 33% | 0.5312 | 0.1886 | 0.3297 | si |
| verificacion | BTC | total | 20% | 0.7875 | 0.1509 | 0.1994 | si |
| verificacion | BTC | total | 33% | 1 | 0.1751 | 0.2459 | no |
| verificacion | BTC | long_sin_funding | 20% | 0.8125 | 0.1882 | 0.201 | si |
| verificacion | BTC | long_sin_funding | 33% | 1 | 0.217 | 0.2412 | no |
| verificacion | ETH | total | 20% | 0.4812 | -0.02931 | 0.199 | si |
| verificacion | ETH | total | 33% | 0.875 | -0.06944 | 0.3296 | si |
| verificacion | ETH | long_sin_funding | 20% | 0.4938 | -0.01446 | 0.1995 | si |
| verificacion | ETH | long_sin_funding | 33% | 0.8969 | -0.0452 | 0.3299 | si |

**Perfil del trade** (sin los `end`; solo precio).

| Etapa | Instrumento | Bloque | bars_median | bars_p90 | hours_median | hours_p90 | mae_median | mae_max | mfe_median | mfe_max |
|---|---|---|---|---|---|---|---|---|---|---|
| descubrimiento | BTC | total | 4 | 62.2 | 16 | 248.8 | 0.01694 | 0.134 | 0.0151 | 1.241 |
| descubrimiento | BTC | long | 4 | 62.2 | 16 | 248.8 | 0.01694 | 0.134 | 0.0151 | 1.241 |
| descubrimiento | ETH | total | 2 | 68 | 8 | 272 | 0.02288 | 0.1026 | 0.01403 | 0.9143 |
| descubrimiento | ETH | long | 2 | 68 | 8 | 272 | 0.02288 | 0.1026 | 0.01403 | 0.9143 |
| verificacion | BTC | total | 3 | 50.5 | 12 | 202 | 0.008219 | 0.06423 | 0.009648 | 0.4424 |
| verificacion | BTC | long | 3 | 50.5 | 12 | 202 | 0.008219 | 0.06423 | 0.009648 | 0.4424 |
| verificacion | ETH | total | 5 | 49.5 | 20 | 198 | 0.01067 | 0.06845 | 0.008459 | 0.3856 |
| verificacion | ETH | long | 5 | 49.5 | 20 | 198 | 0.01067 | 0.06845 | 0.008459 | 0.3856 |

**Costo de ruptura y sensibilidad de costo** (descubrimiento; costo de ruptura por lado, en bps).

| Instrumento | Fila | Ruptura (bps) | Ruptura log (bps) | CAGR | CAGR real | Calmar | Sharpe | Exceso timing | Expectativa |
|---|---|---|---|---|---|---|---|---|---|
| BTC | ruptura | 50.25 | 29.34 | - | - | - | - | - | - |
| BTC | sensibilidad {"fee_pct": 0.002, "slippage_pct": 0.001, "per_side": 0.003} | - | - | -0.00617 | -0.06817 | -0.008814 | 0.2554 | -0.1968 | 0.004084 |
| ETH | ruptura | 46.02 | 25.61 | - | - | - | - | - | - |
| ETH | sensibilidad {"fee_pct": 0.002, "slippage_pct": 0.001, "per_side": 0.003} | - | - | -0.02908 | -0.1007 | -0.05156 | 0.2643 | 0.08706 | 0.003226 |

**Huecos y reentradas** (velas incompletas, trades a menos de 3 velas de un hueco, conflictos, equity en cero).

| Etapa | Instrumento | Velas incompletas | Trades junto a hueco | Eventos de funding | Conflictos | Equity en cero en |
|---|---|---|---|---|---|---|
| descubrimiento | BTC | 0 | 0 | 2338 | 0 | - |
| descubrimiento | ETH | 0 | 0 | 1606 | 0 | - |
| verificacion | BTC | 0 | 0 | 1169 | 0 | - |
| verificacion | ETH | 0 | 0 | 1169 | 0 | - |

Criterio 5, par que lo sostuvo: ninguno.

### H7/both

Centro: F=20, S=100.

**Superficie** (Calmar de descubrimiento por celda e instrumento; `C` centro, `v` vecina que cuenta, `i` vecina de un eje inerte, que no cuenta; entre parentesis, trades / stops / liquidaciones).

| Celda | BTC | ETH |
|---|---|---|
| F=1, S=50 | -0.2581 (329/0) | 0.4456 (223/0) |
| F=1, S=100 | -0.1097 (199/0) | 0.2193 (143/0) |
| F=1, S=150 | 0.4522 (141/0) | 0.2349 (111/0) |
| F=10, S=50 | -0.3661 (135/0) | 0.3345 (79/0) |
| F=10, S=100 | 0.08726 v (79/0) | 1.362 v (42/0) |
| F=10, S=150 | 0.9458 (51/0) | 2.036 (26/0) |
| F=20, S=50 | -0.1118 v (89/0) | -0.0724 v (55/0) |
| F=20, S=100 | 0.4322 C (57/0) | 2.389 C (30/0) |
| F=20, S=150 | 0.8342 v (47/0) | 0.1472 v (26/0) |

**Ejes** (dispersion: minimo y maximo del Calmar a lo largo del eje con el resto en el centro; eje inerte: toda vecina da la misma lista de trades; trades compartidos: fraccion que comparte el centro con cada vecina del eje, `shared_trades_fraction`).

| Eje | Instrumento | Calmar min a max | Inerte | Trades compartidos |
|---|---|---|---|---|
| F | BTC | -0.1097 a 0.4322 | no | 0.01 |
| F | ETH | 0.2193 a 2.389 | no | 0.00 |
| S | BTC | -0.1118 a 0.8342 | no | 0.00 / 0.01 |
| S | ETH | -0.0724 a 2.389 | no | 0.00 / 0.05 |

**Set completo del centro, descubrimiento, BTCUSDT** (a exposicion 1, con costos y funding; "CAGR real" es el CAGR deflactado con `CPIAUCSL`; "-" donde el registro no lo trae).

| Fila | CAGR | CAGR real | Max DD | DD adverso | Calmar | Sharpe | Plano (dias) | Exceso timing | n | Expectativa | PF | Acierto | Payoff | Racha perdidas | Funding |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| total | 0.2446 | 0.167 | 0.5659 | 0.5694 | 0.4322 | 0.66 | 561.5 | 0.9928 | 57 | 0.01588 | 1.377 | 0.2632 | 3.856 | 6 | 0.4389 |
| long | - | - | - | - | - | - | - | 0.3677 | 29 | 0.03327 | 1.766 | 0.2759 | 4.635 | 6 | 0.4948 |
| short | - | - | - | - | - | - | - | 0.6251 | 28 | -0.002133 | 0.9476 | 0.25 | 2.843 | 10 | -0.05588 |
| long_sin_funding | - | - | - | - | - | - | - | 0.5285 | 29 | 0.05031 | 2.241 | 0.2759 | 5.883 | 6 | 0 |
| bench: 50_50 (gate) | 0.3843 | 0.2979 | 0.4405 | - | 0.8725 | 1.048 | 301 | - | - | - | - | - | - | - | - |
| bench: bh_oro | -0.02747 | -0.08824 | 0.1848 | - | -0.1486 | -0.1052 | 760 | - | - | - | - | - | - | - | - |
| bench: bh_btc | 0.4325 | 0.3431 | 0.7191 | - | 0.6015 | 0.8579 | 301 | - | - | - | - | - | - | - | - |
| bench: cripto_eq | 1.126 | 0.9938 | 0.7873 | - | 1.431 | 1.29 | 301 | - | - | - | - | - | - | - | - |
| bench: sp500 | 0.09108 | 0.02265 | 0.2355 | - | 0.3867 | 0.5749 | 242 | - | - | - | - | - | - | - | - |
| bench: letras | 0.004053 | -0.05892 | 0 | - | +inf | 7.672 | 4 | - | - | - | - | - | - | - | - |
| bench: trivial | 0.5281 | 0.4327 | 0.6437 | - | 0.8203 | 1.06 | 510 | - | - | - | - | - | - | - | - |

**Set completo del centro, descubrimiento, ETHUSDT** (a exposicion 1, con costos y funding; "CAGR real" es el CAGR deflactado con `CPIAUCSL`; "-" donde el registro no lo trae).

| Fila | CAGR | CAGR real | Max DD | DD adverso | Calmar | Sharpe | Plano (dias) | Exceso timing | n | Expectativa | PF | Acierto | Payoff | Racha perdidas | Funding |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| total | 1.167 | 1.007 | 0.4882 | 0.4918 | 2.389 | 1.346 | 341.8 | 1.853 | 30 | 0.05967 | 2.311 | 0.3333 | 4.622 | 4 | 0.1889 |
| long | - | - | - | - | - | - | - | 0.9674 | 15 | 0.08163 | 2.763 | 0.3333 | 5.526 | 5 | 0.2204 |
| short | - | - | - | - | - | - | - | 0.8854 | 15 | 0.03771 | 1.843 | 0.3333 | 3.686 | 4 | -0.03151 |
| long_sin_funding | - | - | - | - | - | - | - | 1.024 | 15 | 0.09631 | 3.105 | 0.3333 | 6.21 | 5 | 0 |
| bench: 50_50 (gate) | -0.2437 | -0.2995 | 0.4405 | - | -0.5533 | -0.6415 | 301 | - | - | - | - | - | - | - | - |
| bench: bh_oro | -0.01187 | -0.08469 | 0.1724 | - | -0.06887 | -0.02267 | 266 | - | - | - | - | - | - | - | - |
| bench: bh_btc | -0.5211 | -0.5565 | 0.7191 | - | -0.7247 | -0.6612 | 301 | - | - | - | - | - | - | - | - |
| bench: cripto_eq | 0.04736 | -0.02996 | 0.7873 | - | 0.06015 | 0.5297 | 301 | - | - | - | - | - | - | - | - |
| bench: sp500 | -0.0001058 | -0.07418 | 0.2355 | - | -0.000449 | 0.09157 | 242 | - | - | - | - | - | - | - | - |
| bench: letras | 0.005503 | -0.06899 | 0 | - | +inf | 8.923 | 4 | - | - | - | - | - | - | - | - |
| bench: trivial | -0.4739 | -0.5127 | 0.6437 | - | -0.7362 | -1.354 | 510 | - | - | - | - | - | - | - | - |

**Set completo del centro, verificacion, BTCUSDT** (a exposicion 1, con costos y funding; "CAGR real" es el CAGR deflactado con `CPIAUCSL`; "-" donde el registro no lo trae).

| Fila | CAGR | CAGR real | Max DD | DD adverso | Calmar | Sharpe | Plano (dias) | Exceso timing | n | Expectativa | PF | Acierto | Payoff | Racha perdidas | Funding |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| total | -0.09232 | -0.1234 | 0.3617 | 0.3656 | -0.2552 | 0.01631 | 244.2 | 0.02106 | 26 | -0.000545 | 0.9813 | 0.3462 | 1.854 | 4 | 0.01561 |
| long | - | - | - | - | - | - | - | -0.06124 | 13 | 0.009571 | 1.284 | 0.2308 | 4.281 | 4 | 0.03929 |
| short | - | - | - | - | - | - | - | 0.08231 | 13 | -0.01066 | 0.5676 | 0.4615 | 0.6621 | 5 | -0.02368 |
| long_sin_funding | - | - | - | - | - | - | - | -0.05368 | 13 | 0.01259 | 1.384 | 0.2308 | 4.614 | 4 | 0 |
| bench: 50_50 (gate) | 0.2556 | 0.2125 | 0.1545 | - | 1.654 | 1.009 | 169 | - | - | - | - | - | - | - | - |
| bench: bh_oro | 0.07301 | 0.0362 | 0.09973 | - | 0.732 | 0.562 | 148 | - | - | - | - | - | - | - | - |
| bench: bh_btc | 0.3997 | 0.3516 | 0.2953 | - | 1.353 | 0.9415 | 130 | - | - | - | - | - | - | - | - |
| bench: cripto_eq | 0.2173 | 0.1755 | 0.3827 | - | 0.5677 | 0.6244 | 88 | - | - | - | - | - | - | - | - |
| bench: sp500 | 0.08793 | 0.05061 | 0.1298 | - | 0.6776 | 0.5612 | 142 | - | - | - | - | - | - | - | - |
| bench: letras | 0.04806 | 0.01211 | 0 | - | +inf | 25.09 | 4 | - | - | - | - | - | - | - | - |
| bench: trivial | 0.2866 | 0.2425 | 0.1889 | - | 1.518 | 0.8977 | 130 | - | - | - | - | - | - | - | - |

**Set completo del centro, verificacion, ETHUSDT** (a exposicion 1, con costos y funding; "CAGR real" es el CAGR deflactado con `CPIAUCSL`; "-" donde el registro no lo trae).

| Fila | CAGR | CAGR real | Max DD | DD adverso | Calmar | Sharpe | Plano (dias) | Exceso timing | n | Expectativa | PF | Acierto | Payoff | Racha perdidas | Funding |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| total | -0.3713 | -0.3928 | 0.5961 | 0.5987 | -0.6229 | -0.6169 | 329.7 | -0.3211 | 32 | -0.01345 | 0.5857 | 0.1562 | 3.163 | 14 | 0.006525 |
| long | - | - | - | - | - | - | - | -0.2087 | 16 | -0.01202 | 0.6101 | 0.125 | 4.271 | 8 | 0.02439 |
| short | - | - | - | - | - | - | - | -0.1124 | 16 | -0.01487 | 0.5637 | 0.1875 | 2.443 | 12 | -0.01787 |
| long_sin_funding | - | - | - | - | - | - | - | -0.2035 | 16 | -0.0105 | 0.6601 | 0.1875 | 2.86 | 4 | 0 |
| bench: 50_50 (gate) | 0.2556 | 0.2125 | 0.1545 | - | 1.654 | 1.009 | 169 | - | - | - | - | - | - | - | - |
| bench: bh_oro | 0.07301 | 0.0362 | 0.09973 | - | 0.732 | 0.562 | 148 | - | - | - | - | - | - | - | - |
| bench: bh_btc | 0.3997 | 0.3516 | 0.2953 | - | 1.353 | 0.9415 | 130 | - | - | - | - | - | - | - | - |
| bench: cripto_eq | 0.2173 | 0.1755 | 0.3827 | - | 0.5677 | 0.6244 | 88 | - | - | - | - | - | - | - | - |
| bench: sp500 | 0.08793 | 0.05061 | 0.1298 | - | 0.6776 | 0.5612 | 142 | - | - | - | - | - | - | - | - |
| bench: letras | 0.04806 | 0.01211 | 0 | - | +inf | 25.09 | 4 | - | - | - | - | - | - | - | - |
| bench: trivial | 0.2866 | 0.2425 | 0.1889 | - | 1.518 | 0.8977 | 130 | - | - | - | - | - | - | - | - |

**Funding por lado, y el lado comprado con y sin funding** (misma lista de trades).

| Etapa | Instrumento | Bloque | Funding pagado (fraccion) | Expectativa | Exceso timing |
|---|---|---|---|---|---|
| descubrimiento | BTC | long | 0.4948 | 0.03327 | 0.3677 |
| descubrimiento | BTC | short | -0.05588 | -0.002133 | 0.6251 |
| descubrimiento | BTC | long_sin_funding | 0 | 0.05031 | 0.5285 |
| descubrimiento | ETH | long | 0.2204 | 0.08163 | 0.9674 |
| descubrimiento | ETH | short | -0.03151 | 0.03771 | 0.8854 |
| descubrimiento | ETH | long_sin_funding | 0 | 0.09631 | 1.024 |
| verificacion | BTC | long | 0.03929 | 0.009571 | -0.06124 |
| verificacion | BTC | short | -0.02368 | -0.01066 | 0.08231 |
| verificacion | BTC | long_sin_funding | 0 | 0.01259 | -0.05368 |
| verificacion | ETH | long | 0.02439 | -0.01202 | -0.2087 |
| verificacion | ETH | short | -0.01787 | -0.01487 | -0.1124 |
| verificacion | ETH | long_sin_funding | 0 | -0.0105 | -0.2035 |

**CAGR al DD objetivo** (20% y 33%; exposicion, CAGR y DD que se alcanzan; `reached` si llega).

| Etapa | Instrumento | Bloque | DD objetivo | Exposicion | CAGR | Max DD | Alcanza |
|---|---|---|---|---|---|---|---|
| descubrimiento | BTC | total | 20% | 0.2406 | 0.1034 | 0.2004 | si |
| descubrimiento | BTC | total | 33% | 0.4563 | 0.173 | 0.3309 | si |
| descubrimiento | ETH | total | 20% | 0.3312 | 0.4098 | 0.2003 | si |
| descubrimiento | ETH | total | 33% | 0.5984 | 0.7363 | 0.3294 | si |
| verificacion | BTC | total | 20% | 0.4938 | -0.02911 | 0.1991 | si |
| verificacion | BTC | total | 33% | 0.8938 | -0.07671 | 0.3304 | si |
| verificacion | ETH | total | 20% | 0.2531 | -0.09942 | 0.1996 | si |
| verificacion | ETH | total | 33% | 0.4531 | -0.1761 | 0.3309 | si |

**Perfil del trade** (sin los `end`; solo precio).

| Etapa | Instrumento | Bloque | bars_median | bars_p90 | hours_median | hours_p90 | mae_median | mae_max | mfe_median | mfe_max |
|---|---|---|---|---|---|---|---|---|---|---|
| descubrimiento | BTC | total | 34 | 226.8 | 136 | 907.2 | 0.04626 | 0.2296 | 0.05121 | 1.243 |
| descubrimiento | BTC | long | 29 | 244.4 | 116 | 977.6 | 0.04626 | 0.1667 | 0.02548 | 1.243 |
| descubrimiento | BTC | short | 38 | 205 | 152 | 820 | 0.04876 | 0.2296 | 0.06215 | 0.4216 |
| descubrimiento | ETH | total | 52 | 275.7 | 208 | 1103 | 0.05319 | 0.2627 | 0.08313 | 1.408 |
| descubrimiento | ETH | long | 24 | 283.4 | 96 | 1134 | 0.05562 | 0.2627 | 0.04963 | 1.408 |
| descubrimiento | ETH | short | 74 | 256.4 | 296 | 1026 | 0.02049 | 0.1616 | 0.08313 | 0.7256 |
| verificacion | BTC | total | 88 | 177.5 | 352 | 710 | 0.02698 | 0.1474 | 0.06209 | 0.4439 |
| verificacion | BTC | long | 59 | 206.8 | 236 | 827.2 | 0.04441 | 0.1474 | 0.04171 | 0.4439 |
| verificacion | BTC | short | 104 | 140.2 | 416 | 560.8 | 0.02502 | 0.1193 | 0.07726 | 0.1615 |
| verificacion | ETH | total | 47 | 214.7 | 188 | 858.8 | 0.0389 | 0.1234 | 0.03658 | 0.3732 |
| verificacion | ETH | long | 46 | 163 | 184 | 652 | 0.0389 | 0.1234 | 0.04075 | 0.3732 |
| verificacion | ETH | short | 56.5 | 181 | 226 | 724 | 0.03448 | 0.1161 | 0.03623 | 0.2607 |

**Costo de ruptura y sensibilidad de costo** (descubrimiento; costo de ruptura por lado, en bps).

| Instrumento | Fila | Ruptura (bps) | Ruptura log (bps) | CAGR | CAGR real | Calmar | Sharpe | Exceso timing | Expectativa |
|---|---|---|---|---|---|---|---|---|---|
| BTC | ruptura | 93.01 | 45.49 | - | - | - | - | - | - |
| BTC | sensibilidad {"fee_pct": 0.002, "slippage_pct": 0.001, "per_side": 0.003} | - | - | 0.1463 | 0.07482 | 0.2499 | 0.5374 | 0.8173 | 0.01282 |
| ETH | ruptura | 304.6 | 206.3 | - | - | - | - | - | - |
| ETH | sensibilidad {"fee_pct": 0.002, "slippage_pct": 0.001, "per_side": 0.003} | - | - | 1.033 | 0.8833 | 2.022 | 1.269 | 1.76 | 0.05654 |

**Huecos y reentradas** (velas incompletas, trades a menos de 3 velas de un hueco, conflictos, equity en cero).

| Etapa | Instrumento | Velas incompletas | Trades junto a hueco | Eventos de funding | Conflictos | Equity en cero en |
|---|---|---|---|---|---|---|
| descubrimiento | BTC | 0 | 0 | 2338 | 0 | - |
| descubrimiento | ETH | 0 | 0 | 1606 | 0 | - |
| verificacion | BTC | 0 | 0 | 1169 | 0 | - |
| verificacion | ETH | 0 | 0 | 1169 | 0 | - |

Lados en descubrimiento: BTC long: 29 trades; BTC short: 28 trades; ETH long: 15 trades; ETH short: 15 trades.

Criterio 5, par que lo sostuvo: ninguno.

## 6. Chicas y validacion cruzada

Solo corren las variantes que pasaron en las grandes, cada una con su centro. Una chica es medible con al menos el minimo de trades de su familia; la variante pasa si la suma del exceso de timing de las medibles es positiva (`decision.evaluate_small`).

### H1/long

**Chicas**

| Chica | Ventana | Eventos de funding | Trades | Exceso timing | Signo | Medible |
|---|---|---|---|---|---|---|
| SOL | - | - | - | - | - | no (sin ventana operable) |
| XRP | - | - | - | - | - | no (sin ventana operable) |

Sin ventana operable (SOL, XRP): el warmup del centro termina en el fin de la ventana de la chica o despues, asi que no queda ninguna vela que pueda abrir y el pre-registro no arma esa corrida (`Preregistro.small_windows`). Una chica asi no es medible y no entra a la suma.

Estado: **no medible**; suma del exceso de las medibles: -. Prioridad de la variante: **media** ("sin comprobar en chicas").

| Serie | Ventana | Eventos de funding | Trades | Exceso timing | Signo | Cuenta | Tipo |
|---|---|---|---|---|---|---|---|
| DCOILBRENTEU | 1900-01-01 -> 2023-10-01 | 0 | 46 | 0.2094 | positivo | si | - |
| DHHNGSP | 1900-01-01 -> 2023-10-01 | 0 | 22 | -1.8 | no positivo | si | - |
| DEXUSEU | 1900-01-01 -> 2023-10-01 | 0 | 20 | 0.1384 | positivo | si | moneda |
| DEXJPUS | 1900-01-01 -> 2023-10-01 | 0 | 59 | 0.7421 | positivo | si | moneda |
| DEXUSUK | 1900-01-01 -> 2023-10-01 | 0 | 70 | 0.1978 | positivo | si | moneda |
| DTWEXBGS | 1900-01-01 -> 2023-10-01 | 0 | 18 | 0.02631 | positivo | no (pocos trades) | moneda |
| DEXCAUS | 1900-01-01 -> 2023-10-01 | 0 | 84 | -0.1399 | no positivo | si | moneda |
| DEXSZUS | 1900-01-01 -> 2023-10-01 | 0 | 72 | 0.2349 | positivo | si | moneda |
| NIKKEI225 | 1900-01-01 -> 2023-10-01 | 0 | 76 | 1.437 | positivo | si | - |
| NASDAQCOM | 1900-01-01 -> 2023-10-01 | 0 | 55 | 0.4211 | positivo | si | - |
| ^DAX | 1900-01-01 -> 2023-10-01 | 0 | 79 | 0.5132 | positivo | si | - |
| ^FTM | 1900-01-01 -> 2023-10-01 | 0 | 39 | 0.5214 | positivo | si | - |
| XAGUSD | 1900-01-01 -> 2023-10-01 | 0 | 96 | -0.153 | no positivo | si | - |

Primera cuenta: 9 positivas de 12 que cuentan (minimo 8, 60% o mas). Segunda cuenta: 6 votos positivos de 8 (monedas que cuentan: 5, positivas: 4, voto de las monedas: si; minimo 5, 60% o mas).

## 7. Tabla final

| Familia | Variante | Grandes | Chicas | Prioridad | Perfil (acierto y payoff) | Racha maxima de perdidas | Tramo plano mas largo (dias) | Funding del lado comprado (fraccion) | Duracion mediana (horas) |
|---|---|---|---|---|---|---|---|---|---|
| H1 | long | pasa | no medible | media | XAUUSD: acierto 0.2619 / payoff 15.7 | XAUUSD: 11 | XAUUSD: 1.015e+04 | XAUUSD: 0 | XAUUSD: 1008 |
| H1 | both | no pasa | no se corre | se cae | XAUUSD: acierto 0.25 / payoff 9.322 | XAUUSD: 7 | XAUUSD: 6378 | XAUUSD: 0 | XAUUSD: 840 |
| H2 | long | no pasa | no se corre | se cae | BTC: acierto 0.141 / payoff 9.894; ETH: acierto 0.1633 / payoff 7.854; PAXG: acierto 0.09375 / payoff 2.59 | BTC: 14; ETH: 8; PAXG: 28 | BTC: 548.2; ETH: 275.5; PAXG: 463.3 | BTC: 0.4385; ETH: 0.263; PAXG: 0 | BTC: 22; ETH: 16; PAXG: 18 |
| H2 | both | no pasa | no se corre | se cae | BTC: acierto 0.1538 / payoff 7.029; ETH: acierto 0.21 / payoff 4.83; PAXG: acierto 0.096 / payoff 3.465 | BTC: 17; ETH: 11; PAXG: 46 | BTC: 592.5; ETH: 513.2; PAXG: 463.3 | BTC: 0.4385; ETH: 0.263; PAXG: 0 | BTC: 18; ETH: 20; PAXG: 20 |
| H3 | long | no pasa | no se corre | se cae | BTC: acierto 0.3663 / payoff 2.331; ETH: acierto 0.4328 / payoff 1.827 | BTC: 9; ETH: 6 | BTC: 567.8; ETH: 458.2 | BTC: 0.2027; ETH: 0.2157 | BTC: 40; ETH: 40 |
| H3 | both | no pasa | no se corre | se cae | BTC: acierto 0.3333 / payoff 2.679; ETH: acierto 0.3043 / payoff 3.421 | BTC: 11; ETH: 12 | BTC: 478.2; ETH: 397.3 | BTC: 0.24; ETH: 0.2159 | BTC: 62; ETH: 68 |
| H4 | long | no pasa | no se corre | se cae | BTC: acierto 0.5 / payoff 0.6549; ETH: acierto 0.5 / payoff 0.6395 | BTC: 4; ETH: 6 | BTC: 874.7; ETH: 553.2 | BTC: 0.05676; ETH: 0.02657 | BTC: 25; ETH: 17.5 |
| H4 | both | no pasa | no se corre | se cae | BTC: acierto 0.4078 / payoff 0.8742; ETH: acierto 0.3247 / payoff 1.221 | BTC: 8; ETH: 8 | BTC: 823.2; ETH: 599.1 | BTC: 0.01955; ETH: 0.007005 | BTC: 16; ETH: 11 |
| H5 | long | no pasa | no se corre | se cae | BTC: acierto 0.4328 / payoff 0.8042; ETH: acierto 0.4062 / payoff 1.035 | BTC: 7; ETH: 8 | BTC: 867.7; ETH: 666.4 | BTC: 0.02575; ETH: 0.009539 | BTC: 9; ETH: 7.5 |
| H5 | both | no pasa | no se corre | se cae | BTC: acierto 0.4307 / payoff 0.7233; ETH: acierto 0.3937 / payoff 0.9306 | BTC: 8; ETH: 13 | BTC: 835.2; ETH: 666.4 | BTC: 0.02575; ETH: 0.009539 | BTC: 12; ETH: 9 |
| H6 | long | no pasa | no se corre | se cae | BTC: acierto 0.2167 / payoff 7.304; ETH: acierto 0.2128 / payoff 8.376 | BTC: 6; ETH: 10 | BTC: 589; ETH: 260 | BTC: 0.4445; ETH: 0.2249 | BTC: 30.5; ETH: 10 |
| H6 | both | no pasa | no se corre | se cae | BTC: acierto 0.1985 / payoff 6.402; ETH: acierto 0.181 / payoff 7.025 | BTC: 14; ETH: 13 | BTC: 525.7; ETH: 288.2 | BTC: 0.4445; ETH: 0.2249 | BTC: 27.5; ETH: 11 |
| H7 | long | no pasa | no se corre | se cae | BTC: acierto 0.14 / payoff 8.414; ETH: acierto 0.1549 / payoff 6.947 | BTC: 27; ETH: 12 | BTC: 605.8; ETH: 299.7 | BTC: 0.4553; ETH: 0.202 | BTC: 16; ETH: 8 |
| H7 | both | no pasa | no se corre | se cae | BTC: acierto 0.2632 / payoff 3.856; ETH: acierto 0.3333 / payoff 4.622 | BTC: 6; ETH: 4 | BTC: 561.5; ETH: 341.8 | BTC: 0.4948; ETH: 0.2204 | BTC: 136; ETH: 208 |

Todo en descubrimiento, en el centro de cada variante.

## 8. Cierre

**Lo que no se pudo medir.** Variantes sin centro: ninguna. Variantes sin evaluar por falta de corridas: ninguna. Instrumentos no medibles por muestra (criterio 4): ninguno.

**Como leer el GO reducido** (escrito a mano por el PM el 2026-10-09, con numeros del registro; `report.py reporte` lo pisa). La regla de decision dice GO reducido y eso no se discute aca; esto es lo que el lector tiene que saber de la unica variante que lo sostiene, H1 "solo largo" con F=10 y S=200 sobre XAUUSD:

- **Sin comprobar en chicas.** SOL y XRP no tienen historia para un warmup de 1.600 dias (seccion 6): prioridad media.
- **Le gana al gate por poco.** Criterio 1, medianas de la vecindad: Sharpe 0,381 contra 0,362 y Calmar 0,084 contra 0,076 de comprar y mantener oro.
- **En verificacion (2007-12 a 2023-10) rindio menos que comprar y mantener oro:** CAGR 3,75% contra 5,53%, Sharpe 0,35 contra 0,40 y Calmar 0,110 contra 0,124, con menos drawdown (34% contra 45%). Pasa el criterio 3 porque ese criterio pide solo exceso de timing positivo (0,088 en el centro y 0,029 en la mediana), no ganarle al benchmark.
- **En descubrimiento (1975-10 a 2007-12):** CAGR 6,08% contra 5,50%, drawdown maximo 56% contra 72%, y un tramo plano de 10.146 dias (unos 28 años), casi el mismo que el del oro. El drawdown de 56% supera el tope de los dos sleeves: a exposicion plena no entra.
- **Es lenta y vive de pocos trades:** 42 en 32 años de descubrimiento y 26 en verificacion; acierto de 26% y 15%, payoff cercano a 15.
- **Validacion cruzada:** 9 de 12 series positivas y 6 de 8 votos. `DEXUSEU` cuenta con exactamente el minimo de 20 trades; `DTWEXBGS` (18) no cuenta. Las 13 series son control, no instrumentos operables.
- **Es 1 de 14 variantes.** La calibracion (paso 11c) midio el falso pase con dos familias de 4h, no con siete ni con H1.
- **De las cripto, la que quedo mas cerca** es H3 "solo largo": cumple los criterios 2, 3, 4 y 6 en BTC y ETH y falla el 1, contra el 50/50 (en BTC, Sharpe 0,69 contra 1,32; en ETH, 0,63 contra 0,66), y con el el 5. En 11 de las 14 variantes fallo el criterio 3, cuyo umbral es cero: ahi no es la vara, es que el timing no se sostuvo fuera de muestra.

**De que cuelga el pase de H1 "solo largo"** (escrito a mano por el PM el 2026-10-09, por el bloqueante B1 del `strategy-validator`: `docs/reportes_agentes/strategy-validator/REPORTE_VALIDACION_EXPLORATORIO_RESULTADO_v0.1.md`; cada numero sale del registro o de los archivos de trades, y el PM los volvio a calcular; `report.py reporte` lo pisa):

- **El criterio 2 pasa por el cambio del paso 11c.** La vecina exigida tiene Calmar 0,05331. Con la fraccion de un cuarto el umbral es 0,02717; con la mitad, que era el de partida, 0,05434: no pasaba, por 0,001. El cambio se commiteo antes de la primera corrida (`192e664`), sobre una calibracion que no midio H1.
- **El criterio 1 pasa con el centro adentro de la mediana.** Sharpe en descubrimiento, por celda de la vecindad: (1,200) 0,311; (10,150) 0,331; (10,200) 0,431, el centro; (20,200) 0,439, con 28 trades. Gate 0,362. Calmar: 0,053; 0,060; 0,109; 0,112. Gate 0,076. Dos de las cuatro estan debajo del gate en las dos metricas; con cuatro valores la mediana promedia los dos del medio, que son el centro elegido y la mejor de las que pierden. Sin el centro las medianas son 0,331 y 0,060: no pasa. Sin la esquina (20,200), la de 28 trades, tampoco.
- **La superficie es una arista en el borde de la grilla, no una meseta.** Solo 3 de las 12 celdas le ganan al gate en Sharpe y en Calmar: (10,200), (20,200) y (20,150), esta ultima por 0,0004 de Calmar. De S=200 a S=150 el Calmar del centro cae 45% y queda debajo del gate.
- **Un trade explica el 78% del retorno de descubrimiento.** La compra del 1976-11-10 vendida el 1980-12-15 (133,2 a 587,05) aporta 1,48 de 1,90 de retorno logaritmico neto. Sin ese trade, el CAGR de los 32 años es 1,31% en vez de 6,08%.
- **En verificacion ganan 4 trades de 26.** Sin el mejor (2008-12-22 a 2011-12-28), el retorno logaritmico de los 16 años es negativo (-0,054).
- **En verificacion pierden contra el oro las cuatro celdas de la vecindad, no solo el centro:** CAGR de 3,19% a 3,75% contra 5,53%; Sharpe de 0,308 a 0,351 contra 0,396; Calmar de 0,092 a 0,110 contra 0,124. El exceso de timing es 0,088 en el centro y 0,031, 0,028 y 0,002 en las vecinas.
- **Medida con el objetivo formal del proyecto, rinde poco.** CAGR al drawdown objetivo, nominal: en descubrimiento 1,02% anual a DD 20% (exposicion 0,09) y 2,22% a DD 33% (0,23); en verificacion 2,15% y 3,63%. CAGR real a exposicion plena: 1,72% y 1,29%. En el tramo de descubrimiento las letras dieron 6,20% anual.

**Implicancia, corregida por el gate (REDISEÑO acotado del mismo reporte; Santi pidio el 2026-10-09 cerrar el exploratorio con lo que pide ese bloqueante; a mano, `report.py reporte` lo pisa).** La conclusion formal sigue siendo GO reducido: es lo que da la regla pre-registrada y no se re-corre nada. **Pero este GO reducido no alcanza por si solo para el recorte "solo spot, sin perps ni funding" de S4,** y el parrafo de abajo, que lo da por valido, se lee con esta salvedad. Lo que el resultado sostiene es "un filtro lento de tendencia, solo largo, tuvo timing positivo en el oro y en series macro historicas", no "hay una regla que le gana a tener oro". El validador corrio la regla de decision de H1 sobre series sinteticas (motor, metricas, `plateau.py` y `decision.py` del repo; 200 caminos por mundo): sin ninguna persistencia pasa los criterios 1, 2, 3, 4 y 6 entre 2% y 4,5% de las veces; con una suba y una baja larga solo en descubrimiento y ninguna persistencia en verificacion, 21% (intervalo de 16% a 27%). El criterio 3, el unico fuera de muestra, lo pasa cerca de 3 de cada 10 veces una regla sin edge. Son ordenes de magnitud de una simulacion simple (retornos gaussianos, velas planas) el tercer mundo se armo despues de ver el resultado, y dentro de el no se simulo la validacion cruzada. La parte fuerte es la validacion cruzada: sobre series sin persistencia el signo sale positivo entre 20% y 32% de las veces, asi que 9 de 12 no es azar si las series fueran independientes, que no lo son; confirma que el efecto existio en esas series y esa epoca, no que siga en el oro despues de 2007. Cualquier recorte de las Fases 2 a 5 es una decision de Santi escrita en `ROADMAP.md`, y no puede citar este resultado como evidencia suficiente.

**Otras declaraciones que pidio el gate** (a mano, PM, 2026-10-09; `report.py reporte` lo pisa).

- **Centros en el borde de la grilla** (la seccion 5 del plan pide anotarlo para la Fase 6): todos menos H3 "solo largo". H1 (10,200) esta en el ultimo valor de S. La grilla no se extendio. Para no leerlo de mas: con ejes de tres valores casi toda celda que no es esquina es borde (4 de 5 en las grillas de 3x3, 18 de 19 en las de 3x3x3). Lo que pesa en H1 no es estar en el borde, sino que la superficie sube hacia el (la arista de arriba).
- **Deflated Sharpe** (informativo, seccion 4 del plan; cuenta del validador con `metrics.deflated_sharpe`, suponiendo asimetria 0 y curtosis 3): centro de H1 "solo largo" en descubrimiento, 0,78 con N=12, 0,68 con N=24 y 0,35 con N=240. Es contra cero, no contra el oro.
- **H1 pasa con un solo instrumento.** El numero mas cercano que hay es el de `CALIBRACION_ALTERNATIVAS.md`, seccion 2, para H2 y H3: con un solo instrumento el GO sin edge sube de 1% y 2% a 8% y 19% (medido con la fraccion de la mitad, no con la de un cuarto).
- **En la validacion cruzada, signo positivo no es ganar plata.** De las 4 monedas con signo positivo, 3 quedan en cero o pierden: `DEXSZUS` CAGR -0,48% anual, `DEXUSUK` +0,07%, `DEXUSEU` +0,30%. El signo es positivo porque tener la serie comprada esa fraccion del tiempo perdia mas. Las 13 series no son independientes entre si.
- **"Prioridad media" era el techo de H1.** Con cualquier centro de S de 150 o mas las chicas no tenian ventana (tabla de 1.3): ninguna variante de H1 podia llegar a "alta".
- **El holdout del oro no es ciego.** Lo que hizo el oro despues del corte es de conocimiento publico: una mirada futura al holdout de una regla solo largo de tendencia en oro no va a ser ciega, y esta lectura tampoco lo es.
- **Una barra de desfasaje entre el gate y la estrategia en el oro.** `bh_oro` toma la ventana por disponibilidad y la estrategia por etiqueta (`XAUUSD` tiene un dia de demora de publicacion): el gate compra una barra antes. En 8.168 barras no mueve el margen del criterio 1; es una cota del validador, no una medicion.
- **El margen del criterio 1 contra su ruido.** +0,019 de Sharpe en 32 años; el error estandar de un Sharpe de esa ventana ronda 0,18 (estimacion gruesa del validador).

**Implicancia para las Fases 2 a 5 (S4 y seccion 5).** *(Texto generado por `report.py`. Superado por la "Implicancia, corregida por el gate" de arriba: el recorte que nombra no se apoya solo en este resultado.)* Variantes de H1 que pasaron: long. Si pasa "solo largo" (sola o junto con la otra): vale el recorte "solo spot, sin perps ni funding"; en el oro esa variante ya es PAXG spot. Si pasa solo "largo y corto": el recorte de las Fases 2 a 5 no puede sacar perpetuos ni funding, y reabre el oro en spot. El resultado por lado de "largo y corto" no rescata el recorte. Recortar exige una decision escrita en `ROADMAP.md`; un NO-GO no descarta familias ni cambia por si solo el orden del roadmap.

**Anotado para la Fase 6 (A10).**

- Apalancamiento con stop porcentual a la posicion: a `L` veces, un stop de `s` sobre la posicion es `s / L` en precio, asi que cambia que trades se cortan; se corre con el motor, no se multiplica una corrida a 1x. Va con la regla de distancia a liquidacion de `ROADMAP.md` y el sizing por riesgo de la Fase 4.
- Scalping en velas de 5m o 15m: con velas de 1h no se puede probar; por debajo de 0,8% de movimiento hacen falta datos tick a tick.
- Las comisiones escalan igual que la ganancia: apalancar no mejora la relacion entre el edge y el costo. El insumo que deja el exploratorio es el perfil del trade.
- Lo que dejo el `strategy-validator` para la Fase 6 (REDISEÑO acotado del reporte v0.1, punto 3; pendiente P2 de la pasada v0.2b): una familia de un solo instrumento con historia larga necesita calibracion propia, con un mundo "regimen solo en descubrimiento"; el criterio fuera de muestra tiene que comparar contra el gate, o reportarse con su falso pase; y la mediana de una vecindad de 4 no deberia incluir al centro.
- Take profit: ninguna familia lleva TP en el exploratorio; la Fase 6 evalua las mismas familias con y sin TP. La excursion a favor dice cuanto recorrido se devuelve antes de la salida por señal.
