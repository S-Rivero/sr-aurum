# Fase 2 (motor): correcciones propuestas a `FASES.md`, `CLAUDE.md` y `ROADMAP.md`

Acompaña a `docs/fases/FASE_2_DISENO.md`. El diseño no toca esos documentos:
las correcciones se aplican en el paso 32, y solo las que Santi apruebe. El
diseño ya asume la version corregida. Las referencias `D..`, `DM..` y a
secciones numeradas sin otro nombre son del diseño.

Estado de cada una: **aprobada** (Santi aprobo el texto), **sin objecion**
(Santi la vio y no objeto), **a aprobar** (el sentido esta decidido o es una
decision de diseño; falta que Santi vea el texto).

## 1. `FASES.md`

| # | Que | Texto propuesto | Estado |
|---|---|---|---|
| 1 | **F4.8** ("Apalancamiento derivado del sizing, nunca al reves, y respetando la regla de distancia a liquidacion") no describe lo decidido: el apalancamiento es un numero que la estrategia escribe, y FM.2 pide correr reglas a 2x, 3x y 5x | F4.8: "**El apalancamiento lo escribe la estrategia**, junto con la parte del capital que pone en cada operacion y el stop sobre lo puesto (F4.4). Con el stop escrito sobre lo puesto, lo que se arriesga por operacion (parte puesta x stop) no depende del apalancamiento. Una estrategia apalancada es una **variante** de la misma estrategia a 1x, y es operable si cumple la regla de distancia a liquidacion y se reporta siempre al lado de la misma regla a 1x, con el mismo nivel de stop en precio. Regla de distancia: con apalancamiento el stop es obligatorio y se escribe de a lo sumo 30% de lo puesto en la posicion (tope fijo); al armar la orden, con el nivel llevado al tick, se tolera hasta 31%, y por encima la entrada se saltea. Ademas, la distancia del stop por tres no puede pasar de la distancia a la liquidacion, y el stop nunca puede quedar mas alla de la liquidacion. Sin apalancamiento el stop es opcional y no tiene tope. Derivar el apalancamiento del tamaño vuelve con el sizing por riesgo, cuando entren stops de distancia variable." | Decidido por Santi (2026-10-09, 2026-10-10; el tope de 30%, 2026-10-11; la forma unica del tamaño, 2026-10-12; 30% escrito y 31% tolerado, 2026-10-13). Texto **a aprobar** |
| 1a | **F4.4** ("Sizing por riesgo: la posicion se calcula para que la distancia al stop represente un porcentaje fijo del equity del sleeve") sale de esta fase. En los entregables del bloque F4, `engine/risk.py` dice "Sizing por riesgo, stops, topes de exposicion" | F4.4: "**El tamaño se escribe de una sola forma:** que parte del capital de la estrategia va a cada operacion (lo puesto), el apalancamiento, y el stop como % de lo puesto. Ejemplo: capital 1.000; 10% por operacion = 100 puestos; 3x = posicion de 300; stop de 30% = pierde 30 por el movimiento del precio hasta el stop (3% del capital; en precio, -10%); con comisiones y slippage, algo mas (≈30,5 a 3x, ≈31,8 a 10x); con un salto, mas. **El riesgo por operacion es un dato que el motor calcula e informa** en cada resultado (lo puesto, que es el margen, por el stop, como % del capital de la estrategia; en una escalera, el margen de la escalera llena por su stop). Con stops de porcentaje fijo esta forma y el sizing por riesgo son equivalentes (riesgo = parte puesta x stop). El sizing por riesgo (la posicion calculada desde la distancia al stop) vuelve como otra forma de tamaño cuando entren stops de distancia variable." Entregable: "`engine/risk.py`: tamaño, regla de distancia a liquidacion, topes de exposicion". Y en "Decisiones a tomar en el diseño" de la Fase 2, la de "como conviven el sizing por riesgo y la exposicion fija" queda cerrada con este texto | Decidido por Santi (2026-10-12). Texto **a aprobar** |
| 1b | FM.2, la unidad del stop ("sobre el precio o sobre el margen") | "Todo porcentaje de una estrategia se escribe sobre lo puesto en la posicion (el margen): stop loss, take profit, escalones de ganancia, nivel de activacion del trailing, caidas de la escalera a la baja y stop de la escalera. Sobre el precio se escriben solo las dos distancias con las que un stop sigue al precio: la del trailing y la del trinquete. A `L` veces, `s` sobre lo puesto es `s / L` sobre el precio; a 1x es lo mismo. Cada nivel se informa en las dos unidades. Un stop loss es el % de la plata puesta en esa operacion que se acepta perder por movimiento del precio; comisiones y slippage van aparte." | Decidido por Santi (2026-10-11 y 2026-10-12). Texto **a aprobar** |
| 2 | **F3.4 no contempla aportes** (FM.5) ni dice que es `capital_actual` con posiciones abiertas | F3.4: "La invariante se asierta despues de cada evento, no al final", con la formula de la invariante 3 de `CLAUDE.md` en su redaccion nueva (seccion 2). Los aportes son depositos, como el capital inicial | Sentido **aprobado** (Santi, 2026-10-09). Texto: el de la seccion 2, **a aprobar** |
| 3 | **Criterio "reproduce el exploratorio 1"** ("en las corridas del registro") no corre en CI: no hay `data/` fuera de la maquina de Santi | "En CI, sobre todas las celdas del pre-registro con velas sinteticas, specs neutrales y resolucion por vela base, misma lista de trades salvo las diferencias declaradas; y una vez, en la maquina de Santi, contra el registro real, con informe en `docs/research/`." | **Sin objecion** |
| 4 | **Restriccion 2 del bloque F4** ("los tests de comportamiento de `backtest/simple.py` siguen pasando, adaptados a la API nueva") choca con la restriccion 4 de la Fase 2 (`simple.py` no se borra y es la referencia) | "Los casos de comportamiento de `test_backtest.py` se **portan** al motor nuevo; los de `simple.py` quedan como estan." | **Sin objecion** |
| 5 | **F4.1** fija `TradingLoop(clock, venue, ledger, strategies)`; el loop necesita ademas el feed, el riesgo, el gestor de ordenes y **la pieza que compara el libro contra el venue** | "`TradingLoop(clock, venue, ledger, strategies)` como minimo. El feed, el riesgo, el gestor de ordenes y el conciliador (la comparacion del libro contra el venue despues de cada vela: tolerancia cero en backtest, con tolerancia contra Binance) entran por parametro, sin piezas concretas de un modo." | **Sin objecion** a la version anterior; la frase del conciliador: **a aprobar** |
| 6 | **F2.3** pone nocional minimo, cantidad minima y pasos en el modelo de costos "por venue" | "Son por instrumento y cambian con la fecha: viven en las specs del instrumento. El modelo de costos es por mercado, con excepcion por par." | **Sin objecion** (la excepcion por par es de D13, decidida) |
| 7 | **F3.2** lista "ejecucion parcial" como tipo de evento | "Una ejecucion parcial es un fill de una orden que todavia no quedo llena, no un tipo aparte." | **Sin objecion** |
| 8 | **Restriccion nueva (D9)** | Pasa a ser una invariante de `CLAUDE.md` (seccion 2). En `FASES.md`, restriccion dura de la Fase 2: "Una moneda en una billetera tiene un solo dueño (invariante 11 de `CLAUDE.md`)." | **Aprobada** (el texto de la invariante) |
| 9 | **F4.11** en backtest | "En backtest las parciales salen de un modelo de participacion: una orden no llena mas que el 10% del volumen de los 60 minutos anteriores a la vela donde llena. No es evidencia de la vela." | Numeros decididos por Santi (2026-10-11). Texto **a aprobar** |
| 10 | **FM.1** no tiene las reacciones nuevas | "FM.1 Salidas como catalogo (F4.13), combinables: stop; señal del arbol; take profit con cuatro reacciones (vende; piso fijo: el stop sube al take profit y sigue esperando la señal; piso por escalones: el primer escalon lleva el stop a la entrada y despues va un escalon atras, y el ultimo no vende; piso que sigue al precio: trailing nativo en reposo, que no se combina con la venta en el nivel); y señal con ganancia → stop debajo del cierre, que sube mientras la señal siga prendida. Los pisos se mueven al cierre de la vela base. 'Lo primero que llegue' es combinarlas. Cada una con su espejo en corto." | Decidido por Santi (2026-10-10, confirmado el 2026-10-11). Texto **a aprobar** |
| 11 | **F4.7** dice "simuladas contra el rango de la vela" | "Stop loss y take profit como ordenes en reposo: reales en el exchange en vivo; en backtest, resueltas con velas de 1 minuto (o con la vela base en los instrumentos que la corrida nombra), recorriendo cada vela en cuatro puntos, primero el extremo adverso a la posicion. El stop gana el empate dentro de la misma vela de resolucion." | Decidido por Santi (2026-10-10). Texto **a aprobar** |
| 12 | **Nombres y forma de la escalera** (F4.5, F6.9, y "Decisiones a tomar" donde diga DCA) | F4.5: "Con **escalera a la baja** (agrandar una posicion en perdida para acercar el punto de equilibrio), la posicion es la escalera completa, con el capital reservado desde la orden inicial y un stop mas alla del ultimo escalon. Se configura como los bots de DCA de Binance: caida hasta el primer escalon y su multiplicador, cantidad maxima de escalones (tope duro), orden inicial, orden de escalon y multiplicador del tamaño. Las ordenes son **pesos relativos dentro de una operacion**: la operacion entera recibe su parte del capital de la estrategia (F4.4) y se reparte por esos pesos. Las caidas se **suman** desde el precio de la orden inicial y se escriben sobre lo puesto (en precio, divididas por el apalancamiento). El stop de la escalera es un stop loss como cualquier otro: % de lo puesto en la operacion completa, con el tope de 30% si hay apalancamiento, y siempre presente. Si no queda mas alla del ultimo escalon, la config se rechaza. Con apalancamiento, en ningun estado a medio llenar la liquidacion puede quedar antes que el stop: se verifica una vez, al armar la estrategia, y la que no lo cumple no corre. Los escalones pendientes se cancelan cuando la posicion queda plana, por cualquier causa (salida, stop, take profit, liquidacion), y cuando la orden inicial termina sin llenar." F6.9: "Comparacion de `entry: single` contra la escalera sobre los mismos datos...". Y una linea de glosario: "**Compra periodica**: aportar periodicamente y mantener, para diluir el momento de entrada (FM.5 mas una cartera, FM.4). No es la escalera." | Nombres **aprobados** (Santi, 2026-10-09); la forma, decidida (2026-10-11, 2026-10-12 y 2026-10-13). Texto **a aprobar** |
| 13 | **Tabla "Que entra de cada fase"**, fila del bloque F3 | Sumar a "Entra ahora": "la comparacion exacta del libro contra el venue simulado despues de cada vela, como pieza inyectada (el enganche de F3.8)". En "Se difiere": "F3.8 con tolerancia contra el exchange, F3.9 y F3.10". Y en los entregables de la Fase 5, `ledger/reconcile.py` pasa a "se extiende" | Decidido por Santi (2026-10-09). Texto **a aprobar** |
| 14 | **F3.2**, lista de eventos | Sin cambio de fondo; nota: "el cargo de una liquidacion se lleva aparte de las comisiones". | **A aprobar** |
| 15 | **"Decisiones a tomar en el diseño"** de la Fase 2 y de la Fase 5 | Marcar cerrada la politica de cuantizacion (DM1, opcion `Decimal` con `quantize`); en la Fase 5 queda solo la representacion persistida | Decidido por Santi (2026-10-09). Texto **a aprobar** |
| 16 | **FM.4**, el rebalanceo | "El rebalanceo primero vende. La compra se manda en la siguiente vela disponible, con la caja real que dejo la venta: no hace falta que sea inmediata. Si la compra no entra se reintenta en la vela siguiente, con tope de reintentos; agotado el tope, el rebalanceo queda incompleto y anotado hasta la proxima fecha del calendario. La cartera es la unica dueña de ese reintento." | Decidido por Santi (2026-10-11 y 2026-10-12). Texto **a aprobar** |
| 16a | **Criterio de aceptacion de la Fase 2**: "La cartera de pesos fijos 50/50 da lo mismo que `research/benchmarks.rebalanced_portfolio`, salvo cuantizacion" ya no se cumple como esta escrito: el motor compra una vela despues de vender (fila 16) y el benchmark rebalancea de un solo golpe | "La cartera de pesos fijos 50/50 da lo mismo que `research/benchmarks.rebalanced_portfolio`, salvo cuantizacion **y el desfase declarado del rebalanceo** (el motor vende en una apertura y compra en la siguiente). Se comprueba de dos formas, sin tolerancia elegida a ojo: con la vela del desfase plana, los dos coinciden dentro de la tolerancia que sale del costo (`c^2 x rotacion / (1 - 2c)^2` por rebalanceo, mas el redondeo); con la vela del desfase en movimiento, la diferencia es la de la caja de la compra sin invertir esa vela (monto de la compra por el retorno del activo comprado), calculada con los numeros de la corrida." | Consecuencia de la decision de Santi del 2026-10-12. Texto **a aprobar** |
| 16b | **Bloque F4**, el loop | Sumar a las restricciones duras: "El tick tiene una sola pasada: un pedido de novedades al venue, una decision y un envio. Lo que reacciona a un fill o a un rechazo lo hace en el tick siguiente." | Decidido por Santi (2026-10-12). Texto **a aprobar** |
| 17 | **F2.1** y la restriccion 3 de la Fase 2, la interfaz del venue | Sumar: "Un venue no decide: una operacion que no termina bien vuelve como un resultado con su motivo. Reemplazar una lista de proteccion informa uno de tres resultados (reemplazada; rechazada con la vieja intacta; rechazada con la vieja perdida). Una posicion que queda sin proteccion la saca a mercado el motor, en el tick siguiente, con codigo compartido por backtest y vivo, no el adaptador." | Decidido por Santi (2026-10-11; "en el tick siguiente", 2026-10-12). Texto **a aprobar** |
| 18 | **Fase 2, restricciones**: el tamaño | Sumar: "Ninguna estrategia corre con un tamaño que nadie escribio: lo declara la estrategia o lo declara la corrida." | Decidido por Santi (2026-10-11). Texto **a aprobar** |
| 19 | **Fase 4**, "Decisiones a tomar en el diseño" (antes de construirla); y **Fase 5** | Fase 4: "como se evita que Binance use caja de un sleeve para otro cuando dos sleeves comparten una billetera (en backtest lo impiden los bolsillos del venue simulado): entrada de USD-M como LIMIT IOC con precio tope, prohibir dos sleeves en una billetera de USD-M, o subcuentas". Fase 5: "como se persiste lo que guarda el gestor de ordenes". | Decidido por Santi que se decide antes de la Fase 4 (2026-10-13). Texto **a aprobar** |
| 20 | **F4.2**, quien decide en cada tick | Sumar: "Cada estrategia decide solo cuando cierra su propia vela base, que es el timeframe mas chico que usa; los timeframes mayores entran con su ultima vela cerrada." | Decidido por Santi (2026-10-13). Texto **a aprobar** |
| 21 | **FM.4**, carteras | Sumar: "Una cartera opera solo en spot: es tener un activo mucho tiempo, con rebalanceo." | Decidido por Santi (2026-10-14). Texto **a aprobar** |
| 22 | **FM.5**, aportes | Sumar: "En esta fase la corrida programa solo aportes; los retiros programados quedan para cuando aparezcan." | Decision de diseño (D15). **A aprobar** |
| 23 | **FM.4**, compra escalonada por caida (D38) | Sumar: "**Compra escalonada por caida desde un maximo**: una estrategia de acumulacion, solo en spot y solo de compra, que cada dia, semana o mes compra un monto que depende de cuanto cayo el precio desde un maximo (escalones de caida a monto, configurables). El maximo se actualiza (el mas alto de las ultimas N velas diarias cerradas) o se fija en un nivel. Compra con la caja de su sleeve; si no alcanza, ese intervalo no compra y queda anotado." | Decidido por Santi (2026-10-14); la ventana del maximo y como se alimenta la reserva, abiertas (seccion 12 del diseño, A3 y A4). Texto **a aprobar** |

Requerimientos de `FASES.md` que no se pueden cumplir como estan escritos: los
de las filas 1 a 7 (con la 1a), 9, 11 y 16a.

## 2. `CLAUDE.md`

**Invariante 3, redaccion nueva.** Santi aprobo el sentido el 2026-10-09 y, el
2026-10-11, que la formula sume los cargos de liquidacion y que lleve la
clausula de vivo. **La redaccion final la aprueba el.** Propuesta:

> 3. **La invariante contable es exacta.** Lo que se puso (capital inicial mas
>    aportes, menos retiros), mas lo ganado o perdido en operaciones cerradas,
>    menos comisiones, menos cargos de liquidacion, menos el funding neto
>    pagado, mas los ajustes, es igual a lo que el libro dice que hay, a valor
>    de libro (la caja mas lo pagado por lo que se tiene en spot, no el valor
>    de mercado); exacto, despues de cada movimiento:
>    `aportes_netos + PnL_realizado - comisiones - cargos_de_liquidacion - funding_neto_pagado + ajustes == capital_del_libro`.
>    Ademas, el saldo de cada moneda y cada posicion coinciden con los del exchange: exacto
>    contra el venue simulado, dentro de una tolerancia declarada contra
>    Binance. En backtest no hay ajustes: si aparece uno, es un error. En
>    vivo, todo ajuste referencia un hallazgo de conciliacion; la suma de sus
>    valores absolutos por activo no puede pasar la tolerancia declarada, y
>    pasarla es HALT.
>    Se asierta, no se comenta. Nada de `max(0, ...)` que la esconda.

**Invariante nueva (D9), aprobada por Santi tal cual** (seria la 11):

> 11. **Una moneda en una billetera tiene un solo dueño.** Binance no separa
>     por estrategia: en la billetera de spot hay un solo saldo de BTC y en la
>     de futuros una sola posicion de BTC. Si dos estrategias operan lo mismo
>     en la misma billetera, se mezclan y no se puede saber cual gano y cual
>     perdio. En spot, cada moneda la opera una sola estrategia. En futuros,
>     cada moneda la opera una sola estrategia. La misma moneda si puede estar
>     en spot con una estrategia y en futuros con otra, porque son billeteras
>     distintas. Permitido: una cartera que tiene BTC en spot y una regla que
>     opera BTC en futuros. Prohibido: una cartera que tiene BTC en spot y otra
>     regla que compra y vende BTC en spot.

**Invariante 6, una frase mas** (**a aprobar**; decidido por Santi el
2026-10-11): "Un venue no decide: lo que no sale bien vuelve como un resultado
con su motivo, y la reaccion es del motor."

**Otras secciones de `CLAUDE.md`** (paso 32, **a aprobar**):

- Seccion 10, decisiones abiertas: salen "Tabla de fees vigente y escenario
  sin la promo de 0% maker" (D13) y "Politica de cuantizacion del ledger"
  (DM1); pasan a "ya cerradas", con la fecha.
- Seccion 5, deuda: "El warmup del PSAR no escala con la aceleracion" pasa a
  resuelta (paso 9, D30); el drawdown por vela y el ulp del stop ya no aplican
  al motor nuevo.
- Seccion 6: "Con DCA" → "Con la escalera a la baja"; la regla de distancia
  en su forma nueva (seccion 3); y, en el resumen de la Fase 2, que el tamaño se
  escribe de una sola forma y el sizing por riesgo queda para cuando haya
  stops de distancia variable (seccion 1, filas 1 y 1a).
- Seccion 7: sumar "No correr una estrategia con un tamaño que nadie
  escribio" (D36).
- Secciones 0, 2 y 4: lo que existe, la estructura y los tests nuevos.

## 3. `ROADMAP.md`

**A aprobar** (el sentido de todo esta decidido; el texto no):

- **Seccion de sizing, el parrafo "Sizing por riesgo"** ("la posicion se
  calcula para que la distancia hasta el stop represente un porcentaje fijo
  del equity del sleeve. Con 1% de riesgo y un stop a 5%, la posicion es 20%
  del sleeve. Se adapta solo a la volatilidad del instrumento.") → "**El
  tamaño se escribe de una sola forma:** que parte del capital de la
  estrategia va a cada operacion (lo puesto), el apalancamiento, y el stop
  como % de lo puesto. Ejemplo: capital 1.000; 10% por operacion = 100
  puestos; 3x = posicion de 300; stop de 30% = pierde 30 por el movimiento del
  precio hasta el stop (3% del capital; en precio, -10%); con comisiones y
  slippage, algo mas (≈30,5 a 3x, ≈31,8 a 10x); con un salto, mas. **El riesgo por operacion (parte puesta x stop)
  es un dato que el motor calcula e informa en cada resultado.** Con stops de
  porcentaje fijo es lo mismo que el sizing por riesgo, dicho al reves. El
  sizing por riesgo, que calcula la posicion desde la distancia al stop y se
  adapta a la volatilidad, vuelve cuando entren stops de distancia variable."
- **Seccion de apalancamiento**, la frase "**El tamaño sale del riesgo y el
  apalancamiento se deriva de ahi, nunca al reves.**" → "**El apalancamiento
  lo escribe la estrategia. Con el stop escrito sobre lo puesto, lo que se
  arriesga por operacion (parte puesta x stop) no depende del
  apalancamiento:** a mas apalancamiento el stop queda mas cerca en precio y
  la perdida al stop es la misma." El ejemplo de esa seccion queda igual,
  dicho en la forma nueva: sleeve de 500; 10% por operacion = 50 puestos; 5x
  = posicion de 250; stop de 10% de lo puesto = 2% del precio; si el stop
  pega se pierden 5, el 1% del sleeve. A 1x esa misma posicion de 250
  inmovilizaria la mitad del sleeve.
- **Seccion de drawdown**, "Que controla" e "Interaccion con el drawdown":
  donde dice "con sizing por riesgo" y "si el sizing por riesgo esta bien
  hecho" → "con el stop escrito sobre lo puesto" y "si el riesgo por
  operacion (parte puesta x stop) es el mismo". El sentido no cambia: el
  drawdown sale del riesgo por operacion y de la racha, no del
  apalancamiento.
- Seccion de sizing: "Con DCA, **la posicion es la escalera completa...**" →
  "Con la escalera a la baja, **la posicion es la escalera completa, no el
  primer escalon.**"
- Seccion de estrategia: "**DCA es un eje, no un modo.** Si conviene DCA o
  stop loss..." → "**La escalera a la baja es un eje, no un modo.** Si
  conviene la escalera o el stop loss lo decide el research corriendo las dos
  variantes sobre los mismos datos." y "**DCA va con tope duro de
  escalones...**" → "**La escalera a la baja va con tope duro de escalones,
  capital de la escalera completa reservado desde la orden inicial, y un stop
  mas alla del ultimo escalon; con apalancamiento, ningun estado a medio
  llenar con la liquidacion antes que el stop; los escalones pendientes se
  cancelan cuando la posicion queda plana, por cualquier causa, o cuando la
  orden inicial termina sin llenar.** Se configura como los bots de DCA de Binance.
  Los valores de las ordenes son pesos relativos dentro de una operacion: la
  operacion entera recibe su parte del capital de la estrategia y se reparte
  por esos pesos. Las caidas se suman desde el precio de la orden inicial y
  se escriben sobre lo puesto. El stop de la escalera es un stop loss como
  cualquier otro, medido sobre la operacion completa. Con multiplicador de
  tamaño, la mayor parte de lo puesto entra en el peor precio: con pesos 10 y
  10, multiplicador 1,5 y cinco escalones, la ultima orden sola es el 35,7%
  de la operacion."
- **Definicion de stop loss**, donde el roadmap habla del stop: "Un stop loss
  es el % de la plata puesta en esa operacion que se acepta perder. No es un %
  del tamaño apalancado ni un % del precio. Es la perdida por movimiento del
  precio: comisiones y slippage van aparte, y el resultado muestra la perdida
  real de cada operacion."
- **Regla de distancia a liquidacion**, la forma decidida por Santi (reemplaza
  a "un tercio" como tope escrito): "**Con apalancamiento el stop es
  obligatorio y se escribe de a lo sumo 30% de lo puesto en la posicion, con
  cualquier apalancamiento. El tope es fijo.** Al armar cada orden, con el
  nivel llevado al tick, se tolera hasta 31%; por encima, la entrada se
  saltea. Por debajo de el, el % es
  configurable por estrategia. Sin apalancamiento no hay tope y el stop es
  opcional (salvo en la escalera, que siempre lo lleva): una estrategia que
  aguanta una caida de 40% es una estrategia a 1x. Detras, al armar cada
  orden, el motor verifica la regla de siempre con la formula exacta de la
  liquidacion: la distancia del stop, por tres, no puede pasar de la distancia
  a la liquidacion, y el stop nunca puede quedar mas alla de la liquidacion.
  La regla vale al entrar: el funding que la posicion paga la erosiona con el
  tiempo, y cada resultado lo cuenta."
- **Unidades:** "Todo porcentaje de una estrategia se escribe sobre lo puesto
  en la posicion: stop loss, take profit, escalones de ganancia, activacion
  del trailing, caidas y stop de la escalera a la baja. Sobre el precio van
  solo la distancia del trailing y la del trinquete. Ejemplo: 1.000 USDT a 3x
  en BTC a 60.000; stop loss 15% = perder 150 = precio 57.000; take profit 30%
  = ganar 300 = precio 66.000; trailing de 1% = 1% debajo del maximo, con
  cualquier apalancamiento."
- Apalancamiento: sumar "Una variante apalancada de una estrategia es operable
  si cumple la regla de distancia y se reporta siempre al lado de la misma
  regla a 1x, con el mismo nivel de stop en precio y la grilla de stops y de
  apalancamientos declarada antes de correr."
- Rebalanceo de carteras: "Primero se vende; la compra sale en la vela
  siguiente, con la caja real. Si no entra se reintenta en la vela siguiente,
  con tope; agotado el tope queda incompleto hasta la proxima fecha."
- La tabla "Regla de distancia a liquidacion" (stop maximo tolerable 11%,
  6,6% y 3,3% del precio a 3x, 5x y 10x) queda como ilustracion de la formula;
  el tope que se escribe es el 30% de lo puesto (10%, 6% y 3% del precio).
