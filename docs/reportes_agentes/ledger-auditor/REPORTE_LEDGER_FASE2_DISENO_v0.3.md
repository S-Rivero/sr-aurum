# Reporte ledger-auditor: diseño de la Fase 2, tercera pasada (v0.3)

_Corrido el 2026-10-13 en la nube sobre d1cdedc, antes de construir. Transcripto textual por el PM._

_Corrido el 2026-10-13 sobre el diseño en revision, antes de construir. Lo transcribe textual el PM._

**Veredicto: no hace falta REDISEÑO, pero desde el lado contable todavia NO se puede aprobar.** Quedan dos bloqueantes, B9 y B10. Los dos son de texto y estan en contratos que se congelan en los pasos 5 y 12. Cada uno se arregla con una o dos frases y sin tocar la estructura. **Con B9 y B10 escritos, se puede APROBAR para construir.** El resto de este reporte (V26 a V37, T14 a T20) se arregla durante la construccion, cada punto antes del paso que indico.

Lo de v0.2 quedo resuelto en el texto, no solo citado:
- De 26 items, 23 cierran y 3 quedan a medias: V13, V18 y V19 (este por una contradiccion nueva).
- La tercera pasada no rompio nada de lo que en v0.2 cerraba. Los dos problemas nuevos vienen de lo que agrego: la escalera (B10, V29, V31, V32) y el tope de 30% (B9).

**Objeto.** `/home/user/sr-aurum/docs/fases/FASE_2_DISENO.md`, rama `fase_2-motor`, commit `d1cdedc` (7.122 lineas). Es identico en HEAD `b591122`, que solo toca `PROMPT_RELEVO_NUBE.md`. Los numeros de linea (L) son de esa version. Lei entero el documento, mis reportes v0.1 y v0.2, el v0.1 del design-reviewer, `CLAUDE.md` y los bloques F3 y F4 y FM.x de `docs/FASES.md`. Del codigo solo lei `rebalanced_portfolio` en `src/sr_aurum/research/benchmarks.py`.

**Que corri.** No hay codigo de dinero y **no corri la suite**. Las cuentas salen de scripts propios con `Fraction` y `Decimal`, en Python 3.13.16 y solo biblioteca estandar, en `/tmp/claude-0/-home-user-sr-aurum/b75882ad-a72a-53fb-9f6c-6b45c1030ede/scratchpad/la03/`:
- `ladder.py` y `ladderlib.py`: la tabla de D37 y sus estados intermedios.
- `checks.py`: el funding que agota el margen, DM4 y el tope de 30% al tick.
- `erosion.py`: la erosion por funding.
- `sweep*.py`: barrido de 54.085 escaleras validas.
- `reb.py`: rebalanceo en dos velas contra el benchmark.
- `risk.py`: la perdida real al stop.

"Ejecutado" quiere decir que el numero salio de un script; "calculado", que es aritmetica a mano. No modifique ni commitee nada, no use red y no lei `data/`.

---

## REDISEÑO

**Ninguno.** La estructura contable sigue en pie: eventos con el flujo, `flows` pura, cotas sobre lo que informa el venue, I6c local, comparacion por vela y bolsillos en el simulado. Lo que sigue son definiciones que faltan o se contradicen.

---

## BLOQUEANTE (impiden aprobar; los dos son de texto)

### B9. El tope de 30% tiene dos lecturas, y una de ellas saltea casi todas las entradas con stop en 30% justo

**Donde**
- `venue/margin.py`, docstring de `check_stop` (L2921-2924): "La regla entera con los numeros de una orden (risk.plan): tope de 30% sobre lo puesto y formula exacta". Y la tabla de D8 (L946): `risk.plan` verifica "los tres puntos, con los numeros de esa orden ... el nivel de stop que va a quedar".
- D37 (L2465-2468) dice lo contrario: "el tope de 30% se compara contra el `stop_pct` escrito ... medido asi un stop escrito justo en 30% podria pasarse por un tick". Pero `check_stop` no recibe el % escrito: recibe `stop_level`.
- DM1 se contradice en el mismo punto:
  - La fila 13 (L205) baja la distancia del stop a 1e-8, con el motivo "el stop nunca pierde mas de lo declarado".
  - La fila 9 (L201) lleva el nivel al tick hacia el lado adverso, o sea mas lejos.
  - El tick domina: el stop pierde mas de lo declarado, hasta un tick.

**Caso, ejecutado** (largo, stop escrito 30%, nivel relativo al precio, fila 13 y despues fila 9):

| Instrumento | Precio | Tick | 2x | 3x | 5x | 10x |
|---|---|---|---|---|---|---|
| BTCUSDT perp | 60.000,1 | 0,1 | 30,0003% | 30,0004% | 30,0008% | 30,0016% |
| XRPUSDT perp | 0,3001 | 0,0001 | 30,06% | 30,09% | 30,16% | 30,32% |
| SOLUSDT perp | 8,12 | 0,01 [VERIFICAR el tick] | 30,05% | 30,30% | 30,17% | 30,79% |

**Lectura 1: el tope se mide con los numeros de la orden (lo que dice la docstring).** Da `OVER_CAP` y la entrada se saltea con `LIQUIDATION_DISTANCE`.
- En BTC a 3x pasa con 9 de cada 10 precios: el nivel `0,9 x p` cae en la grilla solo si `p` es multiplo de 1,0. A 5x, con 49 de cada 50.
- 30% es el borde natural de la grilla de stops del research. Esa celda correria casi sin trades, y en 1.500 corridas nadie lee los motivos de cada entrada salteada.

**Lectura 2: el tope se mide contra el % escrito.** El tope se pasa por un tick, y eso no es peligroso: la formula exacta sigue pasando. SOL a 10x en corto admite 31,5% y XRP 31,5%. Con el tick mas grueso que estime, el peor que encontre es 31,2%.

**Arreglo, antes del paso 5:**
1. El tope de 30% se verifica **solo sobre el % escrito**. Ya lo hace `check_stop_config` en `validate_run`. A `check_stop` se le saca el tope, o recibe aparte `stop_on_margin` (para el tope) y `stop_level` (para el factor 3).
2. Se declara que el nivel en precio puede perder hasta un tick mas de lo escrito. `LevelReport.on_margin` informa el valor realizado.
3. En DM1, la fila 13 cambia su motivo por algo como: "a 1e-8 el stop no pierde mas de lo declarado; la fila 9 lo puede correr hasta un tick".
4. Test T15.

### B10. Escalones vivos sin posicion o sin proteccion: `linked_entries` no cubre dos caminos alcanzables

**Donde**
- D29 (L1936-1945) y la docstring de `OrderList.linked_entries` (L3004-3005) dicen que el venue cancela los escalones "cuando una pata de esa lista deja plana la posicion".
- La regla 3 de D7 (L774-777) dice que se cancelan "al quedar plana la posicion", por cualquier causa.
- Son dos textos distintos en un contrato que se congela en el paso 12. Ademas, D33 (L2147-2155) y `run_checked` (L5466-5467) afirman que `unprotected` es cero en toda corrida con el venue simulado.

**Camino 1: liquidacion con escalones vivos.**
- Una liquidacion no es una pata de la lista. Con la docstring, los escalones siguen en reposo y la proteccion dejo de existir.
- Si el precio sigue bajando y llena un escalon, queda una posicion nueva sin stop hasta el tick siguiente.
- Se llega por tres lados: A2 solo vale al entrar y el funding la erosiona (V31); un salto en la apertura pasa la liquidacion; y la regla 3 del funding que agota el margen liquida sin que el precio toque nada.

**Camino 2: la orden inicial no llena nada.**
- La proteccion viaja adjunta a la orden inicial (`AttachedProtection`), y los escalones van en el mismo envio.
- Si la inicial termina sin fill, los escalones quedan en reposo sin posicion y sin lista. Hay dos causas, ninguna es una falla fingida:
  - **El tope de participacion despues de un hueco.** D20 (L1595-1596) suma solo las velas que existen. Si la ventana de 60 minutos cae entera en un hueco o en minutos sin volumen, el tope es cero y la orden de mercado vence (`EXPIRED`) sin llenar.
  - **`INSUFFICIENT_MARGIN` del bolsillo en USD-M**, si la apertura salta mas que el colchon.
- Un escalon que llene despues es "una entrada sobre una posicion cuya lista ya no existe". Resultado: `unprotected` mayor que cero con el venue simulado sin envolver.
- Entonces `run_checked` falla en un camino legitimo de mercado. Y si alguien afloja ese chequeo, el research corre posiciones sin stop durante una vela base entera.

**Arreglo, antes del paso 12:**
1. Los `linked_entries` se cancelan cuando la posicion queda plana **por cualquier causa**: una pata, una liquidacion por precio o una liquidacion por funding. Se cancelan en ese mismo punto del recorrido.
2. Tambien se cancelan cuando la entrada que lleva la `AttachedProtection` termina sin haber llenado nada (vencida, rechazada o cancelada). Es la misma plomeria que cancelar la otra pata de una lista. En la Fase 4 el adaptador lo hace al recibir ese evento, sin decidir nada.
3. Unificar la regla 3 de D7, D29 y la docstring. Test T16.

---

## VALE LA PENA (se arregla durante la construccion)

### V26. "Lo puesto" significa dos cosas (antes de los pasos 19 y 20)

**Las dos definiciones**
- Convenciones (L95-98), D8 (L906-912) y D28 dicen que lo puesto es **el margen**. El stop se traduce con `pct / L`, asi que pierde `pct x margen`.
- DM4 (L291), D37 (L2339-2341: "Cada parte es lo puesto en esa orden (el presupuesto `P` de DM4: margen mas comision de entrada)") y F4.4 en 12.1 dicen que lo puesto es **`P`, margen mas comision**.

**Donde un implementador puede leer dos cosas**
- `SizeDecision.risk_of_capital` (L3963) es presupuesto por stop, pero la perdida al stop por precio es margen por stop. A 10x con 0,05% el margen es 99,50 sobre un `P` de 100.
- D37 (L2419-2420) dice "el valor y la cantidad de cada orden (valor / nivel)". Si "valor" se lee como `P_k` y no como el nocional `P_k / (1/L + c)`, a 3x cada orden sale tres veces mas chica.
- `test_risk_per_trade_is_reported` (L5628) espera 0,03 en el registro de la entrada, en el `RoundTrip` y en `RunResult`, con el ejemplo a 3x en USD-M. Pero con `entry_buffer_bps: 50` por defecto, el presupuesto que realmente se pone es 99,5 y el registro da 0,02985. El texto no dice si el colchon cuenta como "un tope que lo redujo".

**Arreglo**
- Una sola definicion: lo puesto es el margen; el presupuesto es `P`, margen mas comision.
- Escribir con que base se calcula el riesgo.
- En L2420, poner "nocional" donde dice "valor".
- Decir si el colchon cuenta.

### V27. El riesgo informado no es lo que se pierde, y "pierde como mucho 30" es falso

DM4 (L295-297), F4.4 (12.1, fila 1a, L6657) y el texto propuesto para `ROADMAP.md` (12.3) dicen "stop de 30% = pierde como mucho 30".

Ejecutado, con `P` = 100 de un capital de 1.000, stop de 30% y salida pesimista con 10 bps:

| Escenario | L | Perdida por precio | Comisiones y slippage | Total | % del capital |
|---|---|---|---|---|---|
| `binance_2026_10_bnb` | 3x | 29,96 | 0,53 | 30,49 | 3,05% |
| `binance_2026_10_bnb` | 10x | 29,87 | 1,85 | 31,71 | 3,17% |
| `binance_2026_10_sin_bnb` | 10x | 29,85 | 1,95 | 31,80 | 3,18% |
| `sensibilidad` | 10x | 29,41 | 4,81 | 34,23 | 3,42% |

- Con un salto se pierde mas, porque el stop llena en la apertura.
- "No depende del apalancamiento" vale para la perdida por precio. Los costos escalan con el nocional, o sea con L.

**Arreglo:** corregir los tres textos. Por ejemplo: "pierde 30 por el movimiento del precio hasta el stop; con comisiones y slippage, algo mas (≈30,5 a 3x, ≈31,8 a 10x); con un salto, mas". `net_return_on_margin` ya informa la perdida real de cada operacion.

### V28. D35, bolsillos: cierra en backtest; en vivo hay que declararlo mejor y decidir antes de la Fase 4

**Cierra con I3, I5 y la comparacion por billetera.** Los bolsillos del venue y las cajas de los sleeves salen de la misma fuente: D9 (instrumento, dueño, sleeve) y las partes del calendario de D15. Recorri aportes, fills, comisiones, funding (con su excedente) y liquidaciones: cada uno mueve un solo bolsillo, y la suma de los bolsillos es la billetera.

**Hueco 1: la comparacion por bolsillo solo corre en `run_checked`** (L5449-5450).
- El venue atribuye por instrumento y el libro por `OrderTag`. Si los dos difieren, el venue rechaza o acepta por el bolsillo equivocado, y en una corrida de research con dos sleeves nadie lo ve.
- Arreglo barato: en `backtest.py`, un `Reconciler` que envuelve al exacto y ademas compara `pocket_balances()` en cada vela. Es construccion, asi que el loop no se entera.

**Hueco 2: en vivo es una diferencia de resultado, no de plomeria.**
- Con dos sleeves en una billetera, lo que el simulado rechaza por bolsillo, Binance lo acepta, y el libro levanta `InvariantViolation` por I3. Lo dice 8.1 (L6117). El backtest pierde la entrada y el vivo se cae.
- Lo mismo pasa con el excedente del funding (regla 2 de D8).
- Ahora: contar aparte los rechazos que solo existen por el bolsillo (`pocket_rejections`, distintos de los de billetera), y declararlo en toda corrida con dos sleeves en una billetera.
- Antes de la Fase 4, mi opinion: que la entrada en USD-M sea LIMIT IOC con precio tope `cierre x (1 + colchon)`. Asi el margen queda acotado al mandar, el bolsillo nunca se pasa, y backtest y vivo hacen lo mismo. La otra opcion es prohibir dos sleeves en la billetera de USD-M hasta la Fase 5.

**Hueco 3: definicion.** Escribir que "la caja libre del sleeve" del excedente de D8 (L1005) excluye los margenes y lo bloqueado por ordenes en reposo.

### V29. La reserva de los escalones tiene que incluir la comision (antes del paso 20)

- `OrderManagerView.reserved` (L3849) y `SleeveBudget.free_cash` (L3950-3951) no dicen cuanto reservan.
- El venue bloquea el quote o el margen de la orden (L2426-2427 y L4750-4753), sin la comision.

**Caso:** un sleeve con una escalera y otra estrategia.
- La otra estrategia esta acotada por la caja libre y puede tomar la parte de comision de los escalones.
- Cuando un escalon llena, el fill de una orden en reposo no se rechaza. Su comision deja el bolsillo negativo, salta I3 y la corrida muere en un camino legitimo.
- Ademas, el texto no dice si un limite que llena por salto en la apertura cobra como maker o como taker.

**Arreglo:** `reserved` es la suma de los presupuestos `P_k` pendientes, con la comision a la tasa taker, y el bolsillo excluye ese mismo monto. La linea de 5.5 (L5372: "el venue ya rechaza por el bolsillo antes de que pase") no vale para fills de ordenes en reposo. Test T18.

### V30. V13 a medias: `is_flat` y `flat_after` usan la misma funcion con precios distintos (antes del paso 20)

- `flat_after` (L4044-4047) mira el residuo al precio del fill.
- `is_flat` (L4021-4024) lo mira "con la posicion del libro", sin decir con que precio.
- El nocional minimo depende del precio. Un residuo de 0,00008 BTC vale 4,80 USDT a 60.000 (no se puede vender, el minimo es 5) y 5,04 a 63.000 (si se puede).

**Que pasa en cada sentido**
- Un sentido: el libro cerro el viaje y la estrategia no reentra.
- El otro: el viaje sigue abierto, la estrategia reentra y la compra entra como `INCREASE`. Quedan dos viajes fundidos en un `RoundTrip`, que es justo lo que V13 queria impedir.

**Arreglo:** `is_flat` lee `PositionView.is_open`, que `CLOSE` fijo en el instante del fill. Test T19.

### V31. Escalera a medio llenar (A2): mi opinion es la opcion (a), con dos cambios

**Lo que verifique (ejecutado, tabla de D37 con `mmr` 0,40%)**
- Niveles, precio medio lleno y stop a 1x, 2x, 3x y 5x: **coinciden**.
- Estados intermedios en largo: **coinciden**.
- Razon entre la distancia a la liquidacion y la del stop: 2,29, 2,24 y 2,20 con solo la inicial; 3,3 con la escalera llena.
- Perdida al stop a 3x: 3,1%, 6,1%, 10,3%, 16,0%, 23,0% y 30%.
- Corto a 5x: stop en 109,24 y liquidacion de la inicial sola en 119,52.
- **En corto el rango no es 2,2 a 2,8, como dice L2508-2513: es 2,09 a 2,72.**
- Nocional minimo: 1.418,75 USDT de nocional, o 473 puestos a 3x. Coincide.

**La propiedad que simplifica la condicion.** La liquidacion de la posicion parcial se mueve en un solo sentido mientras llenan escalones: baja en el largo y sube en el corto.
- Por eso "ningun estado intermedio con la liquidacion antes del stop" equivale a "la orden inicial sola".
- En el barrido de 54.085 escaleras validas (largo y corto, de 2x a 10x) no hubo ninguna excepcion.
- Y como el stop esta mas alla del ultimo escalon, la condicion tambien asegura que la parcial no se liquida antes del escalon siguiente.

**Los dos cambios a (a)**
1. **Verificarla en `build_strategy`, no por entrada.** Es geometria: depende de pesos, caidas, L y `mmr`, no del precio. Una escalera que no la pasa no la pasa nunca. Con (a) como esta escrita, la celda corre entera sin trades y solo queda un `LIQUIDATION_DISTANCE` por entrada. Propuesta: que la corrida no arranque, como con el punto 3, y que `risk.plan` la siga verificando como red, con el tramo real.
2. **Declarar la erosion.** El estado "solo la inicial" se erosiona antes. La liquidacion llega al stop en 609 dias (3x, 0,01%) y en 71 dias (5x, 0,05%), contra 766 y 91 de una entrada simple o de la escalera llena: cerca de 20% antes.

**Donde muerde.** En el largo, desde caidas que suman cerca de 75% de lo puesto. En el corto antes, desde cerca de 64%.

**Por que no (b).** Deja que la liquidacion llegue antes que el stop justo en el estado al que se llega cuando algo fallo.
- Con solo la inicial, la liquidacion pierde el 7,05% de la operacion y el stop el 3,1%.
- Rompe "con apalancamiento, el stop sale antes que la liquidacion".

**Por que no (c).** Con cualquier L, los estados intermedios de la tabla de Santi dan entre 2,09 y 2,79. Exigir 3 rechaza su propio ejemplo y vuelve a poner la verificacion por prefijo que el saco.

**Tramos.** Un estado intermedio tiene un nocional menor, asi que su tramo y su `mmr` son iguales o menores. Con `cum`, la liquidacion es continua entre tramos, asi que la conclusion no cambia.

**Dos cosas mas**
- A 1x en corto, A2 no corre (`stop_rule_applies` es falso), pero se liquida a +99,2%. Con un `stop_pct` mayor que cerca de 80%, la liquidacion de la inicial sola llega antes que el stop. Declararlo, o correr A2 tambien en el corto a 1x: es comparar dos precios, no la regla de distancia.
- **Es falso que "valida a 1x, valida con cualquier apalancamiento" (L2365-2368) en el corto.** El barrido dio 1.307 casos que son validos a 1x y dejan de serlo con mas apalancamiento; en el largo, ninguno.
  - Ejemplo: corto con 8%, multiplicador 1,25, 5 escalones, pesos 10 y 20, multiplicador de tamaño 1,5 y stop de 20%. A 2x el stop queda en 1,3272 y el ultimo escalon en 1,3283.
  - `build_strategy` lo rechaza igual. Solo hay que corregir la frase.

### V32. Escalera: el stop absoluto se calcula con el cierre y la inicial llena en la apertura

- El precio de referencia es el cierre de la decision (L2357-2360), pero la orden inicial llena en la apertura, con slippage.
- Con la escalera llena, la perdida al stop pasa el `stop_pct` en `peso inicial / suma de pesos x L x salto`. A 5x, con un salto de 2% hacia arriba, son +0,70 puntos.
- Arreglo: declararlo, como B9. No pide cambiar nada.

### V33. Redaccion de la invariante 3 (12.2, L6689-6700)

- La formula no tiene `+ ajustes`, pero el mismo parrafo admite ajustes en vivo. En vivo la formula seria falsa.
- "funding" deberia decir "funding neto pagado".
- Conviene meter en el texto la precision "a valor de libro: la caja mas lo pagado por lo que se tiene en spot" (L6702-6704). Si no, alguien la compara contra el equity.
- "El saldo de cada moneda coincide con el del exchange": sumar "y cada posicion".
- Lo demas esta bien: los cargos de liquidacion, la clausula de vivo, "se asierta" y "nada de `max(0, ...)`".

### V34. Lo que ningun control independiente mira: el monto de la comision, del funding y del margen

- 8.3, punto 5 (L6260-6270), lo admite. El oraculo T13 toma la comision y el funding del evento. La cota (a) mira solo el signo del funding. Nadie recalcula el margen de apertura.
- Ejemplos que pasan sin que nada salte: una tasa maker en lugar de la taker; un `P_ref` equivocado; un margen calculado con otro L.
- Arreglo: T14.

### V35. Una cartera sobre USD-M

- `PortfolioSpec` tiene `market` (L4423-4425). "La compra de un rebalanceo no se rechaza por saldo" (D34, L2187-2193) solo vale en spot, que compra por monto.
- Arreglo: carteras solo en spot, validado en `validate_run`; o escribir como funciona en USD-M.

### V36. Retiros programados

- D15 (L1380-1384) dice que "un retiro mayor que la caja libre del sleeve es error". Una cartera siempre invertida no tiene caja libre, asi que esa corrida muere en un camino legitimo.
- FM.5 solo pide depositos. Arreglo: que el `RunSpec` de esta fase solo programe depositos.

### V37. Menores

- **Regla general de D8 (L1062-1064).** "El precio al que llenaria" tiene que incluir el slippage de mercado. Si no, la cota (d) salta con una apertura que queda menos de 5 bps sobre la liquidacion.
- **Sleeve de funding y liquidacion.** `TranslationContext` (L4052-4055) y el paso 4 de 5.2 (L5231-5232) sacan sleeve y estrategia del `OrderTag`, pero el funding y la liquidacion no tienen orden. Tiene que ser el dueño de la posicion en el libro (D9).
- **El colchon.** DM4 (L366-367) lo aplica sobre `P` en general; D19 (L1567-1570) solo en USD-M.
- **6.4 (L5859-5860).** "En la fila i + 2 vale −B x r" vale solo si la fila i + 2 cierra al precio de la fila i + 1.
- **Oraculo T13 (L5455-5457).** "Lo que entro menos lo que costaron los que abren" esta escrito para el largo; tiene que ser con el signo del lado.
- **Cota de cuotas de D15 (L1359-1361).** El test tiene que comparar fracciones exactas (`E/U`), no un valor cuota cuantizado: el redondeo de la division (1e-18) es mil veces la cota (1e-21). Ademas la cota es de primer orden: la exacta lleva un factor `1/(1 − δ/A)`.
- **Specs neutrales con `mmr = 0`.** Una salida justo antes de la liquidacion no alcanza a pagar su comision con el margen liberado. Con specs reales no pasa (`mmr` 0,40% o mas, contra un taker de 0,2% o menos). Declararlo.
- **`RoundTrip.risk_of_capital` (L4324).** Es el presupuesto planeado al decidir, no lo que lleno. En una escalera los escalones pueden no llenar. Escribirlo.
- **El venue simulado** deberia asertar que la suma de sus bolsillos es la billetera.

---

## Tests que faltan (T14 a T20)

| Test | Que fija | Paso |
|---|---|---|
| **T14** `run_checked` extendido (oraculo T13) | Recalcula por su cuenta: la comision desde la tasa de la liquidez que sale del tipo de orden; el funding desde la cantidad de los fills, el `P_ref` de la cinta y la tasa, con la direccion de DM1; y el margen de apertura (`quote_qty / L`, con L del `RunSpec`) | 22 |
| **T15** `test_stop_at_exactly_30_is_not_skipped` | Un stop de 30% justo, a un precio con el nivel fuera de la grilla: la entrada no se saltea, y el valor realizado queda en 30% mas a lo sumo un tick | 5, 20 |
| **T16** `test_linked_entries_cancelled_on_any_flat_and_on_zero_fill_entry` | Se cancelan con una liquidacion por precio, con una por funding, y cuando la inicial vence sin llenar por el tope de participacion despues de un hueco | 15, 18 |
| **T17** dos sleeves en USD-M | Los `pocket_rejections` se cuentan, y la comparacion por bolsillo corre en cada vela | 14, 22 |
| **T18** **H** `test_resting_fill_never_drives_a_pocket_negative` | Escalera y otra estrategia en el mismo sleeve, con la caja libre agotada | 20, 22 |
| **T19** `test_is_flat_equals_book_is_open` | Un residuo que se puede o no vender segun el precio | 20 |
| **T20** **H** escalera, A2 | A2 equivale a mirar la inicial sola; la liquidacion se mueve en un solo sentido; un corto valido a 1x e invalido a 2x da `EntryPlanError`; y, si se adopta V31, el rechazo antes del primer tick | 19, 20 |

---

## Hallazgo v0.2 → estado

| Hallazgo | Estado | Nota |
|---|---|---|
| B6a, funding que supera el margen | **Cierra** | Regla, asiento `wallet_flow <= margin_delta <= 0` y ejemplos recalculados (abajo). Que el venue no emite el funding cuando liquida esta escrito (L4699). En vivo: V28 |
| B6b, salida mas alla de la liquidacion | **Cierra** | Matiz del slippage en V37 |
| B7, T3 en dos niveles | **Cierra** | `test_cash_oracle_from_events` y T13 |
| B7, T13 | **Cierra** | Se puede ampliar: T14 |
| B7, T7 y T8 al nivel del venue | **Cierra** | |
| B7, T12 | **Cierra** | |
| B7, las cuatro cotas | **Cierra** | Recorri que ningun camino legitimo las rompa con specs reales |
| B7, D26.b y "atribucion" | **Cierra** | |
| B8, I6c local | **Cierra** | Verifique algebraicamente las cotas de compra, reparto y comision en base, con una unidad por asiento |
| V13 | **A medias** | V30 |
| V14 | **Cierra** | La escalera se erosiona antes: V31 |
| V15, V16, V17 | **Cierran** | |
| V18 | **A medias** | V33 |
| V19 | **Cierra salvo una cosa** | Contradiccion nueva entre las filas 9 y 13 de DM1 (B9) |
| V20, V21 | **Cierran** | |
| V22 | **Cierra** | Test en fracciones exactas: V37 |
| V23, V24, V25 | **Cierran** | |
| T12, T13 | **Cierran** | |
| Matices i, ii, iii | **Cierran** | `VALUATION_RULES_VERSION` en `ledger/events.py` y en 4.1 |
| NO TOCAR de v0.2 | **Respetado** | La formula de DM4 no cambio al sacar el sizer por riesgo |

---

## Recalculos de esta pasada

| Que | Resultado |
|---|---|
| Funding que agota el margen (D8): 0,03 BTC a 5x, margen 360, pago de 1,80 | Margen en cero en el evento 200; con 0,01%, en el 1.000 (dia 333). En el 197: margen 5,40 y liquidacion 60.060,3. PnL +1,809 y cargo 7,209; con margen cero, +7,23 y 7,23. Con 10 de caja libre, liquida en el evento 206. **Coincide** |
| Asiento de 4.2: margen 1,20, pago 1,80 | Saldo −1,80, margen en cero, caja libre −0,60; con 0,40 de caja, liquidacion sin funding. **Cierra** |
| DM4 | 2.995,51 / 998,50 / 1,50; 9.900,99 / 990,10 / 9,90; 998,50; ejemplo de Santi 299,55. **Coincide** |
| Tabla de D37 y estados intermedios | **Coincide** en el largo; el corto, en V31 |
| 6.4: cota `c^2 x rotacion / (1 − 2c)^2` | Con relacion al benchmark se deriva `<= c^2 rot / ((1−c)(1−c rot))`, que queda debajo. **Vale.** Simulado en fracciones exactas: diferencia con la vela del desfase plana 1,000001e-6 con `c = 0,1%`, que es `c^2/(1−c^2)` de la compra inicial |
| Formula del desfase `−B x r/(1+r) x p_t/p_i` | Simulada con `r = 5%`: coincide en las filas 32, 33, 40 y 59, con la diferencia en la tolerancia base (1,0e-6). Las dos etapas llegan exactamente al rebalanceo autofinanciado cuando la vela es plana |

---

## Puntos 3 y 4 del encargo

**Textos que tocan dinero** (12.1 y 12.2):
- F4.4: V27.
- F4.8: le falta "el tope se mide sobre el % escrito; el nivel cuantizado puede pasarlo un tick" (B9).
- Invariante 3: V33.

**Donde un implementador puede leer dos cosas:**
- B9: `check_stop` contra D37 y contra la tabla de D8; las filas 9 y 13 de DM1.
- B10: la regla 3 de D7 contra D29 y la docstring; D33 contra el camino 2.
- V26: "lo puesto"; "valor / nivel"; el colchon en el test de riesgo.
- V30: `is_flat` contra `flat_after`.
- V37: sleeve de funding y liquidacion en `TranslationContext`; el colchon en spot.
- V31: el rango en corto y "valida a 1x".

**Signos.** No encontre signos cruzados: `wallet_flow`, `funding_paid`, `realized_pnl`, `margin_delta` y `liquidation_fee` coinciden en las secciones 2, 3, 4 y 5.

**NO TOCAR (verificado en esta pasada):**
- La regla del funding que agota el margen y su asiento.
- Las cotas (a) a (d).
- El I6c local.
- D34 y las dos pruebas de 6.4.
- Las cuotas en `Deposit` y `Withdrawal`, y `VALUATION_RULES_VERSION`.
- La formula de DM4.
- El reparto de la escalera por pesos con `split`.
- Que el stop de la escalera cierre con motivo `sl`.
- Que el apalancamiento se fije una vez, antes del primer tick.
- I3 con el margen negativo prohibido.

---

## Que no verifique

- **La suite: no la corri.** No hay codigo de dinero. Todo lo "ejecutado" es mi lectura del texto en scripts propios.
- **Hechos de Binance** (sin red):
  - los ticks de los perpetuos de SOL, XRP y DOGE (los de B9 son supuestos);
  - que pasa cuando el funding agota el margen aislado;
  - si una liquidacion cancela las ordenes abiertas;
  - si se reserva margen para ordenes de entrada en reposo;
  - si un limite que llena por salto en la apertura cobra como maker o como taker.
- **Datos reales:** cuantas ventanas de 60 minutos sin volumen hay. De eso depende la frecuencia del camino 2 de B10.
- **Lo que no audite:** D5, D6, D22, D30, D31, la seccion 8.2, el tope de exposicion cripto (F4.6) con escaleras reservadas, `simple.py` y `position.py`.
- **Lo que tome de v0.2 sin volver a correr:** el ejemplo de LA-B3 (40.160,7 y 40.239,0).

**Confianza: ALTA** en la aritmetica ejecutada y en las contradicciones citadas por linea. **MEDIA** en cuanto pesa en la practica el camino 2 de B10 (depende de los huecos reales) y en los ticks de B9.
