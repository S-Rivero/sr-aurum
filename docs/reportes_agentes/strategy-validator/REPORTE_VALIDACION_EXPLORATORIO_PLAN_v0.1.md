# strategy-validator sobre el PLAN del exploratorio, v0.1

Transcripcion textual del reporte del agente (no tiene herramienta de
escritura). Fecha: 2026-10-06. Revisado: `docs/research/EXPLORATORIO_DISENO.md`
(394 lineas, sin commitear) contra `docs/research/PROPUESTA_EXPLORATORIO.md`,
con HEAD `4f15977`. No hay resultados: se reviso un plan.

---

**Veredicto: no aprobar como esta.** Hay un REDISEÑO acotado (el plan B) y tres bloqueantes, todos sobre la regla de decision y el pre-registro. El motor, el sello y el conteo de N estan bien encaminados. Nada obliga a rehacer el plan entero: se arregla en este documento, antes del paso 0.

No corri backtests, ni pytest, ni `config.loader.resolve` sobre los arboles. No abri ningun CSV de precios. Los niveles de precio y tasas que cito son conocimiento publico aproximado, anterior al corte, no leidos del store.

---

## REDISEÑO: el plan B no puede correr dentro del exploratorio

**Donde:** propuesta seccion 4 punto 4; plan seccion 1.1 (linea 23), seccion 3 (`applies_to: all`), seccion 5 (tabla de chicas), paso 10, seccion 10 (fila "Invariante 8").

**Que asume:** que mirar SOL, XRP y DOGE despues de 2023-10 no toca el holdout de BTC, ETH y oro.

**Por que no se sostiene:**

1. **Contradice el sello del propio plan.** El corte vale para toda serie y los cargadores sellados son la unica puerta. El paso 10 necesita datos posteriores. Como esta escrito, o levanta `HoldoutViolation`, o alguien abre una excepcion al sello con un resultado ya visto.
2. **No decide nada.** Una familia que va al plan B "nunca sube a prioridad alta" (propuesta, linea 136), y el GO sale de las grandes. Tiene costo y ningun efecto sobre la conclusion.
3. **Quema.** Corre los mismos parametros que van a la Fase 6, sobre 2023-10 en adelante, en activos que correlacionan 0,85 o mas con BTC y ETH. Aunque formalmente no se seleccione nada, quien diseñe la Fase 6 ya vio el resultado.
   - Ilustracion sintetica (normal bivariada, correlacion supuesta, no medida): si una familia sin edge pasa una mirada el 20 a 30% de las veces y su resultado en las chicas correlaciona 0,6 con el del holdout, haberla visto pasar el plan B sube su falso pase del 20-30% al 50-58%. Con 0,4 sube a 38-47%.
   - En criollo: el holdout de cripto pierde mas o menos la mitad de su poder para esa familia.
4. **No esta definido.** No hay fechas para (b) ni criterio de "pasa". La particion (a), corte comun, es identica a lo que (c) ya hace con las chicas: no agrega datos.

**Que cambiar (respuesta a 1.a y 1.b):**

- `applies_to: all` queda como esta, con un solo corte.
- El plan B sale del exploratorio y se agenda en la Fase 6, junto con o despues de la unica mirada al holdout.
- El objetivo de "mas datos de las chicas" se cubre con S8 (c): historia anterior al corte, que no toca nada sellado.
- Si Santi lo mantiene igual, tiene que ser una excepcion pre-registrada ahora:
  - bloque `plan_b` en `holdout.yaml` con fechas por serie, solo para las chicas;
  - criterio de pase escrito;
  - (a) eliminada por redundante;
  - una linea de uso por cada mirada (semilla de F6.3);
  - la Fase 6 hereda por escrito "holdout de cripto degradado para la familia X".

---

## BLOQUEANTES

### B1. Con motor solo largo, "le gana al pasivo" y "expectativa positiva" miden el regimen tanto como la regla

**Donde:** seccion 5, criterios 1, 3 y 5, y la regla de las chicas; seccion 4, gate de H1.

- **Criterio 1, casi gratis en unas ventanas y durisimo en otras.**
  - H2 en ETH y PAXG (2021-02 a 2022-11): BTC cayo cerca de 60% y el oro quedo plano. El 50/50 tiene Calmar y Sharpe negativos, asi que el criterio se reduce a "Calmar positivo".
  - H3 en ETH (2020-12 a 2022-10): el 50/50 queda casi plano con drawdown grande.
  - Ventanas de BTC (2018-19 a 2022-02): el 50/50 tiene un Calmar excepcional.
  - Con H2 basta ETH mas PAXG, y la regla del "segundo mejor" deja a BTC afuera.
- **Gate de H1 (4.c).** Comprar y mantener oro de 1975 a 2007 rinde cerca de 5,5% anual, con una caida de alrededor de 70% (1980 a 1999) y letras cerca de 6%. Sharpe menor o igual a cero y Calmar cerca de 0,08: cualquier regla de tendencia larga lo pasa. No discrimina.
- **Criterio 3 (4.a): si, sesga por regimen, y distinto por instrumento.**
  - La verificacion de BTC es 2022-02 a 2023-10 (bajista). La de ETH y PAXG es 2022-11 a 2023-10 (rebote).
  - "Calmar al menos la mitad del de descubrimiento" compara un tramo alcista con uno bajista sobre 0,9 a 1,7 años: es ruido.
  - Empuja a NO-GO en BTC y es indulgente en ETH y PAXG.
- **Criterio 5 para H1.** "Expectativa positiva" de una regla larga sobre un activo con deriva positiva (Nikkei, Nasdaq, DAX, FTSE 250) la cumple una entrada al azar. Ademas las 6 series de monedas son una o dos apuestas sobre el dolar, no seis.
- **Chicas.** Mismo problema, sobre una ventana que es casi solo 2023 (alcista para SOL y XRP).

**Cambio propuesto:** una metrica deterministica en `backtest/metrics.py`, con test:

> exceso de timing = retorno logaritmico neto de la regla, menos (fraccion de velas en posicion x retorno logaritmico de comprar y mantener el instrumento en la misma ventana).

Es lo que la regla gana por sobre una exposicion constante del mismo tamaño. Usarla asi:

| Donde | Regla nueva |
|---|---|
| Criterio 1 | Se suma "exceso de timing positivo" |
| Criterio 3 | Pasa a "exceso de timing positivo"; la expectativa y el cociente de Calmar se reportan. Si Santi quiere conservar "expectativa positiva", que sepa que en BTC es un test de regimen |
| Criterio 5 (H1) y chicas | El signo que cuenta es el del exceso de timing, no el de la expectativa |

Ademas, correr y commitear los benchmarks antes del descubrimiento, para que se vea que gate enfrenta cada ventana.

### B2. Huecos del pre-registro que quedan como libertad despues de ver resultados

Hay que escribirlos antes del paso 0:

1. **Criterio 1:** ¿se evalua con el valor de la celda centro o con la mediana de la vecindad? Recomiendo la mediana: la celda fue elegida.
2. **Celdas de borde.**
   - En una grilla de 3x3x3, 26 de 27 celdas son borde. En 3x3 son 8 de 9; en la 3x4 de H1, 10 de 12. "Si cae en un borde se anota" va a ser lo normal.
   - El "70%" queda, segun las vecinas: 2 de 2, 3 de 3, 3 de 4, 4 de 5, 5 de 6.
   - Las esquinas (2 o 3 vecinas) tienen la mediana mas ruidosa y el maximo las favorece.
   - Propuesta: las esquinas no son elegibles como centro, y la tabla de vecinas exigidas queda escrita.
3. **Elegibilidad por muestra.** Si el centro cae en una celda lenta, el instrumento queda "no medible" y la familia no puede cumplir el criterio 5. Las celdas lentas son, por ejemplo, K=3,0 en H5; N=120 con T=30 en H2; (14, 25) en H4; F de 10 o mas con S de 150 o mas en H1.
   - Falta decir si el centro se elige solo entre celdas con el minimo de trades en al menos dos instrumentos.
   - Falta decir que pasa en las grandes con menos de dos instrumentos medibles: ¿"no pasa" o un tercer estado?
4. **Reentrada tras un stop.** H2 (`ema_trend` y `adx_strong_trend`) y H5 (`bb_lower`) entran por estado. Despues de un SL la condicion suele seguir cierta y el motor reentra en la vela siguiente. El plan no dice si `buy[j]` de la vela del stop habilita entrar en `open[j+1]`. Cambia la lista de trades: va en M1, con test.
5. **Criterio 7:** en que ventana se mide (¿descubrimiento?).
6. **Validacion cruzada.** Falta la lista cerrada de series (13 si sale WTI) y un minimo de trades por serie. Sin eso el denominador del 60% se mueve.
7. **Empate "la mas central":** no esta definido en la grilla 3x4.

### B3. Caja al 0% contra piso de letras y Sharpe en exceso

**Donde:** M5 ("el resto en caja a 0%"), seccion 4 (Sharpe), criterio 7, linea 287.

- La linea 287 dice que los criterios 1 a 6 no dependen de la escala. Para el Sharpe es falso cuando la tasa es positiva y la caja no rinde.
- En el descubrimiento de cripto pesa poco (tasas de 0 a 2%).
- En el oro 1975 a 2007 decide el resultado: H1 esta fuera del mercado cerca de la mitad del tiempo y tiene que superar unas letras de 6% anual con la caja en cero.
- Queda asi: el criterio 1 de H1 es casi gratis y el 7 es casi una moneda al aire definida por una convencion.

**Cambio:** elegir una convencion y escribirla. Recomiendo que la caja ociosa devengue la letra en el Sharpe y en el criterio 7 (se mide exceso solo sobre lo invertido), declarado.

---

## VALE LA PENA (no frena)

- **Sellar primero.** El paso 4 puede ser el paso 1: es chico y no depende del motor. Hoy hay tres pasos de motor sin sello.
- **Ampliar el test estatico** a `src/sr_aurum/backtest/`, y que los tests del motor usen solo datos sinteticos.
- **Fixtures post-corte (1.c): riesgo real pero bajo.** Segun `warmup_sources.json` y `sources.json` (no abri los CSV):
  - `warmup-spot-XRPUSDT-1d-2025-01-12.csv`: 1.177 velas diarias, de 2023-05 a 2026-08. Son tres años de XRP post-corte, en git.
  - `BTCUSDT-1h-reference.csv`: armado con los mensuales de 2024-01 a 2024-03.
  - Dos tramos de PAXG 1h de unos 50 dias (2024 y 2025).
  - No borrarlos (fijan los peores casos de warmup). Listarlos en `holdout.yaml` como exposicion conocida, para el registro de F6.3.
- **S5 (b), plugin de SMA para los filtros y la regla trivial.**
  - El rol `vwap` pondera por volumen de Binance. BTCUSDT spot tuvo comision cero entre julio de 2022 y marzo de 2023 (dato publico, no verificado contra el store), con volumen varias veces mayor.
  - Un filtro de 50 a 200 dias que cruza esas fechas se comporta como una media mucho mas corta o mas atrasada.
  - Pasa solo en BTC y justo en su tercio de verificacion, asi que ensucia la comparacion BTC contra ETH del criterio 5.
  - Ademas, la regla trivial de la propuesta es literalmente "la media de 200 dias". H1 puede seguir con EMA.
- **Verificar la vecindad, no solo el centro.** El centro se elige por la mediana de su vecindad, asi que el criterio 2 se cumple en parte por construccion. Correr en verificacion el centro y sus vecinas (cuentan en N) prueba la meseta fuera de muestra.
- **Ejes inertes.**
  - En H2 el stop fijo de 8 o 12% casi nunca se toca antes del cruce bajo la EMA. En PAXG 4h, nunca.
  - El eje S regala 2 de 6 vecinas, y las 27 celdas son en la practica 9.
  - Reportar la dispersion del Calmar por eje, no contar como vecina la de un eje inerte, y contar las cadenas de stop y reentrada.
- **Registro (`corridas.jsonl`).**
  - Una linea al iniciar y otra al terminar: un crash con salida vista hoy no deja rastro.
  - Hash de la linea anterior en cada linea.
  - Excluir el archivo del chequeo de arbol sucio; si no, la segunda corrida no arranca.
  - N sobre celdas unicas, con las repeticiones tras un arreglo contadas aparte y con motivo.
- **Tests para lo que decide el GO.** La seleccion del centro y el benchmark 50/50 rebalanceado son scripts sin test. Un caso armado a mano para cada uno (misma logica que S12).
- **Truncamiento del motor.** `test_trades_are_truncation_invariant` parametrizado con los cinco arboles (una celda cada uno), incluidos los MTF y `ema_fast=1`. El guard actual prueba cada regla en su propio timeframe con los valores canonicos de `PARAM_POOL`. Solo mire los nombres de los tests, no el archivo entero.
- **DOGE afuera.** No es medible en ninguna familia, y un perpetuo largo sin funding es optimista, no neutro.
- **Costo de ruptura sobre la media logaritmica, ademas de la aritmetica.** En tendencia, con un desvio por trade de 10%, la diferencia equivale a unos 25 bps por lado.
- **Drawdown tambien contra el `low` de la vela.** Es barato con una sola posicion larga.
- **Conteo ciego de trades por celda** (sin ningun retorno) antes de congelar umbrales, registrado como etapa propia. La alternativa es aceptar los umbrales tal cual y no tocarlos despues.

---

## A DECLARAR

- **Potencia.** Con 10 a 20 trades en verificacion y el pase exigido en dos instrumentos correlacionados, una familia con edge real modesto probablemente no pasa. Es estimacion mia, no medida. Hay que escribir ahora que NO-GO significa "este test no lo encontro", no "no hay edge", y que el resultado dice que criterio tumbo a cada familia.
- **Criterio 5 con BTC y ETH (4.b).** Es una apuesta, no dos. En H2 PAXG no obliga, porque BTC mas ETH alcanzan. La conclusion tiene que decir que par sostuvo el pase.
- **H1 solo en oro.** Un GO reducido significa "tendencia diaria en oro, sin comprobar en cripto". Es otro alcance que el de la propuesta.
- **Premio de PAXG.** Para una regla de tendencia probablemente no es de media cero: se compra tras subas y se vende tras caidas. El rango medido es de -1,09% a +0,92% (p5 y p95).
- **Arranque de ventana.** Las reglas por evento (H1, H3) arrancan fuera del mercado; las de estado y la regla trivial entran de inmediato.
- **Series y convenciones.**
  - `DTB3` es tasa de descuento bancario, no rendimiento.
  - `CPIAUCSL` llega revisado.
  - La alineacion del 50/50 es BTC con etiqueta D contra oro con `available_at` D+1.
  - La cripto equiponderada es solo BTC hasta 2020-09, por el `since`.
  - Los trades con `reason="end"` quedan fuera de las metricas por operacion.
- **El holdout es un solo regimen**, alcista en BTC y en oro (conocimiento publico). Importa para la Fase 6.

---

## NO TOCAR (revisado, esta bien)

- **M1 a M3 son causales.** Fill en `open[i+1]`, SL desde la vela de entrada (todo su rango es posterior al fill), SL al peor entre nivel y apertura. Las familias no usan TP, asi que no hay ambiguedad de orden dentro de la vela.
- **Alineacion MTF** (`_align_to_base`, leido): por hora de cierre, sin look-ahead.
- **Huecos con `allow`:** causal, y la razon esta escrita antes de cualquier resultado.
- **Externas:** FRED con O=H=L=C y un dia de demora es conservador. El 50/50 no toma decisiones, asi que no puede tener look-ahead. El CPI solo alimenta una columna.
- **M4:** el costo fuera del precio de fill es equivalente, y la formula cerrada es exacta para la expectativa (algebra revisada). Los 15 bps no son optimistas para ordenes de USD 1.000 a 3.000.
- **N:** excluir la sensibilidad de costo y los benchmarks es correcto. La aritmetica de 102 celdas y 219 corridas cierra.
- **Una mirada por familia en verificacion, sin segundo centro.** Ventana evaluable comun por la peor celda. `trade_start` (M6). Corte con fecha fija.
- **Warmups de 1.3:** la aritmetica coincide con el codigo (8n, 23n, 9x(slow+signal), 19n, periodo+1).
- **Conteos pre-corte:** coinciden con el store (ver consultas).
- **Las 11 reglas que nombra el plan existen**, con esos parametros.
- **Las 14 series `crossval` con `kind: price`:** confirmadas (11 de FRED solo con cierre, 3 de Stooq con OHLC).
- **Trades de 1.4 (pregunta 8): plausibles.** Contra una caminata aleatoria sintetica:
  - Precio contra EMA: 0,315/raiz(n) cruces hacia arriba por vela; el plan uso 0,225, razonable para series con tendencia.
  - Cruce de EMAs: 1,3 a 3,6 por año contra 0,9 a 2,5 del plan.
  - MACD en 4h: 45 a 116 por año antes del filtro contra 20 a 85 con filtro.
  - Bollinger (40; 2,5): 86 episodios por año contra 55 a 80.
  - Optimista solo en el borde K=3,0: 11 a 21 episodios por año contra el piso de 25 del plan.
  - Los umbrales no estan sobre una base falsa en las celdas centrales; las lentas van a ser "no medibles" (ver B2.3).

---

## Decisiones [SANTI]

| # | Mi lectura |
|---|---|
| S2 | (b), con los cambios de B1 a B3. No (c): subir porcentajes no arregla que los criterios midan regimen |
| S3 | (a). Coincido |
| S4 | (c). Coincido, y sumar por escrito que significa un NO-GO |
| S5 | **(b)**, acotado a los filtros y la regla trivial, por el volumen de comision cero. Si no, (a) declarandolo |
| S6 | (b), con la convencion de caja resuelta (B3). No (c) |
| S7 | (a), (a), (a). Coincido |
| S8 | **(c)**, con SOL desde unos 6 meses despues de listar, XRP desde 2020-09 y DOGE afuera. Si no se reabre la profundidad de historia, (a). Nunca (b) |
| S9 | (b). Coincido, diciendo que par sostuvo el criterio 5 y que el eje S es inerte en PAXG |
| S10 | (a). Coincido |
| S11 | (a). Coincido, declarando que BTC y ETH verifican en regimenes distintos |
| S12 | (a). Coincido; ahi van tambien el exceso de timing y la seleccion del centro |
| S13 | (a). Coincido |
| S14 | (a). Coincido |

Sobre S8 (c): estimo unos 0,3 GB mas (`market.db` pesa 2,7 GB) y hay 136 GB libres en C. Reemplaza al plan B sin tocar nada posterior al corte.

---

## Que corri

**Consultas a `data/`** (solo lectura, `mode=ro`, solo metadatos):

1. `market.db`: por serie, primera y ultima vela, conteo total y conteo anterior a 2023-10-01. Coincide con el plan:
   - BTC spot 2.667.912 minutos pre-corte;
   - SOL 568.718 y XRP 568.719;
   - DOGE perp 43.200;
   - ETH 1.618.570 y PAXG 1.623.610.
2. `external.db`: por serie, primera y ultima fecha, conteo total, conteo disponible antes del corte y conteo de filas con `open` nulo. XAUUSD tiene 14.627 filas, 13.852 pre-corte y ninguna sin OHLC.
   - No verifique si los años viejos traen O=H=L=C: habria sido mirar valores. Sigue como [VERIFICAR 2].
3. `ls` de `data/` y espacio libre en disco.

**Calculos sinteticos, sin datos de mercado:** frecuencias de cruce sobre una caminata aleatoria, la ilustracion de probabilidad condicional del plan B y el conteo de vecinas por grilla.

**Confianza: MEDIA.** Lei completos el plan, el mandato, el motor, las reglas y los cargadores, y verifique aritmetica y metadatos. Las afirmaciones sobre el regimen de cada ventana salen de conocimiento publico aproximado, no del store. Los numeros de potencia y de quema son ilustrativos. No ejecute tests ni resolvi los arboles.

**Archivos leidos:** `docs/research/EXPLORATORIO_DISENO.md`, `docs/research/PROPUESTA_EXPLORATORIO.md`, `src/sr_aurum/backtest/simple.py`, `src/sr_aurum/rules/rule_classes.py`, `src/sr_aurum/rules/_volume.py`, `src/sr_aurum/rules/_ema.py`, `src/sr_aurum/data/resample.py`, `src/sr_aurum/data/external.py`, `config/data/external.yaml`, `config/data/universe.yaml`, `tests/fixtures/binance/warmup_sources.json`, `tests/fixtures/binance/sources.json`.
