# Reporte ledger-auditor: diseño de la Fase 2 (motor de backtest), segunda pasada

_Corrido el 2026-10-10 sobre el diseño reescrito y sin commitear, antes de construir. Transcripto textual por el PM._

**Veredicto: no hay REDISEÑO, pero no aprobar todavia.** El rediseño contable de v0.1 quedo bien incorporado: los cinco cambios estan en el texto y los asientos de 4.2 cierran con numeros propios. Quedan **tres bloqueantes de definicion** (B6, B7, B8). Los tres se arreglan en el texto de 4.2, D7, D8 y 6.1, sin cambiar la estructura ni la forma de los eventos. Dos de ellos nacen de arreglos que pedi yo en v0.1 y que tenian un hueco.

**Objeto.** `C:\Users\santi\Documents\GitHub\sr-aurum\docs\fases\FASE_2_DISENO.md`, leido del disco (4.590 lineas, rama `fase_2-motor`, HEAD `a4d546f`, sin commitear). Los numeros de linea (L) son de esa version. Lei entero salvo lo que listo al final. Requisitos: `docs\FASES.md` (Fase 2 y bloque F3 completos; del bloque F4, los enunciados).

**Que corri.** No existe codigo de dinero y **no corri la suite**. Las cuentas salen de un libro de prueba propio, escrito desde la tabla de 4.2, en `Decimal` con precision 40 y con `Inexact` y `FloatOperation` atrapados. Python 3.13.7 del `.venv`. Scripts fuera del repo, en `C:\Users\santi\AppData\Local\Temp\claude\C--Users-santi-Documents-GitHub-sr-aurum\46fdc0cf-16ff-4aae-b5fc-dd945f5e138a\scratchpad\ledger_v02\` (`common.py`, `book.py`, `a1_spot.py` a `a8_v1.py`). No lei `data/`, no use red, no modifique ni commitee nada.

**Numeracion.** Sigo la de v0.1 para no chocar con la tabla 13.2: bloqueantes B6 a B8, vale la pena V13 a V25, tests T12 y T13. "Ejecutado" es que el numero salio de un script; "calculado" es aritmetica a mano.

---

## REDISEÑO

**Ninguno.** El libro anota lo que informa el venue, `flows` es funcion pura del evento, el margen viaja en los eventos y el libro se compara contra el venue en cada vela. Esa estructura se sostiene.

Lo que antes era un problema de diseño (el libro validandose contra si mismo) quedo reducido a un problema de tests, que es B7.

---

## BLOQUEANTE

### B6. Dos caminos alcanzables donde una posicion aislada pierde mas que su margen, y el diseño no dice que pasa

Es el mismo tipo de hallazgo que B3 de v0.1: la corrida muere en un camino legitimo de mercado, y el parche tentador es un clamp. El caso (a) es un hueco de mi propio arreglo de v0.1 ("el funding pagado sale del margen").

**(a) El funding pagado supera el margen que queda** (D8 L668-680; asiento L2890, "exige `margin_delta == wallet_flow` si se pago"; I3 L2842-2846).

- Una posicion en ganancia no se liquida aunque el margen se achique, porque el PnL no realizado la sostiene. El funding sigue bajando el margen hasta cero y despues a negativo.
- Ejemplo, largo 5x de 0,03 BTC a 60.000, margen 360, precio en 120.000, tasa 0,05% cada 8 h (pago de 1,80 por evento):
  - Evento 197 (dia 65), ejecutado: margen 5,40 y precio de liquidacion 60.060,3, ya **por encima de la entrada**.
  - Evento 201 (dia 67), calculado: margen -1,80. I3 levanta `InvariantViolation` con +1.800 de PnL no realizado.
  - Con 0,01% cada 8 h pasa en el evento 1.001 (dia 333).
- El chequeo "caja >= suma de margenes" solo no lo ve: un margen negativo lo cumple mas facil. En mi libro de prueba, sin el chequeo de margen negativo, el margen llego a -640,80 antes de que saltara algo (evento 556, ejecutado).
- Derivado: una liquidacion con el margen ya comido tiene **PnL realizado positivo** (ejecutado: +1,809, cargo 7,209). El comentario de `VenueLiquidation.realized_pnl` dice "(negativo)" (L1858). Un assert de signo ahi mataria la corrida.

**(b) Una salida a mercado llena en una apertura que ya salto la liquidacion** (tabla de fases de D7 L459-465; regla 1 L514-520; huecos D20 L1073-1087).

- La orden de mercado llena en `(T, OPEN_FILL)`. El punto de apertura de esa misma vela, donde se mira la liquidacion, se procesa con la clave del cierre de la vela, o sea despues.
- Ejecutado: 3x, 0,149 BTC a 60.000, margen 2.980, liquidacion en 40.160,7. Salida por señal que llena en una apertura a 39.000 despues de un hueco: PnL realizado -3.129.
  - Con deposito de 3.000: saldo -137,94 y la corrida muere por I3.
  - Con deposito de 6.000: pierde 149 mas que el margen aislado y **ninguna invariante salta**.
- Es raro (pide un hueco de datos con posicion apalancada y salida pendiente), pero una de las dos ramas es silenciosa.

**Arreglo.**
- (a) Escribir la regla. Opciones: el excedente sale de la caja libre del sleeve en esa billetera y, si no alcanza, se liquida; o se liquida directo. Que hace Binance cuando el funding agota el margen aislado: **[VERIFICAR]**. El asiento pasa a `wallet_flow <= margin_delta <= 0`. Corregir el comentario de L1858.
- (b) En cada apertura, el chequeo de liquidacion de una posicion existente va antes que los fills de mercado de esa apertura (tambien en la vuelta de lado).
- T12 (hypothesis, sobre el venue): con funding, saltos y huecos al azar, el venue nunca emite una secuencia que viole I3, y ningun fill que reduce pierde mas que el margen que libera, mas una unidad de redondeo.

### B7. No hay control independiente sobre los montos que calcula el venue en el camino apalancado, y T3, T7 y T8 no prueban lo que dicen

Es la respuesta al matiz (iii). Tambien es consecuencia de dos cambios mios: con el cambio a (el libro copia) el cambio b (comparar) pasa a verificar transporte, no calculo. En v0.1 escribi que la comparacion "no es tautologica"; era demasiado fuerte.

- **El diseño se contradice.** D26.b dice "no es tautologico" (L1197-1199). 8.1 (L3952) y 8.3 punto 5 (L4088-4093) admiten que si el venue calcula mal un monto, el libro lo copia y todo coincide. Lo cierto es lo de 8.1.
- **T3 no toca el venue.** 8.3 dice que el oraculo "parte de precios y cantidades" (L4092). En 6.1 (L3553) corre sobre el generador de eventos del libro, que fabrica `quote_qty`, `realized_pnl` y `margin_delta`.
- **T3 no cierra tal como esta escrito** (la formula imprecisa era la mia de v0.1). Ejecutado, dos viajes spot con comision en base:
  - `aportes + ventas - compras - comisiones` = 2.958,28767119.
  - `capital_libro` = 2.960,74602615.
  - Diferencia 2,45835496 = 1,99835609 (comisiones en base, que ya estan dentro de "compras") + 0,45999887 (costo del residuo).
  - Va a fallar en el paso 4, y el arreglo tentador es una tolerancia.
- **T7 y T8 estan en el bloque del libro** (L3558, L3557), con eventos fabricados. "Caja >= margenes" se cumple porque el generador respeta la regla que el libro exige. "Ida y vuelta no crea dinero" depende de como redondea el venue, que ahi no corre.
- **Lo que si existe:** el equity contra el motor semilla (6.3, L3709-3712) y la cartera contra `rebalanced_portfolio` (6.4). Cubren 1x, comision en quote y specs neutrales.
- **Lo que no verifica ninguna propiedad:** `quote_qty` contra cantidad por precio, la comision, el margen de un fill, la magnitud y el signo del funding **dentro del venue**, la liquidacion y su cargo. Es justo el camino que D27 declara operable.

**Arreglo.**
- **T3 en dos niveles.**
  - En el libro, sobre la caja, que no necesita valuacion: `caja en quote == aportes en quote + ventas - compras - comisiones cobradas en quote - cargos - funding`, mas el PnL de USD-M desde `quote_qty`. Y `capital_libro - caja == costo de residuos y tenencias`.
  - T13, en `run_checked`, sobre el diario de una corrida entera: el test recalcula desde `qty` y `price` (no desde `quote_qty`) con enteros o `Fraction`. Exacto con specs reales; con neutrales, acotado por una unidad por fill en la direccion conservadora.
- **T7 y T8 al nivel del venue** (ver T12).
- **Cuatro chequeos baratos en el libro**, sobre campos que los eventos ya traen. Son cotas, no un segundo calculo del flujo:
  - Signo del funding: `signo(wallet_flow) == -lado x signo(tasa)`. El libro conoce el lado. Atrapa el signo invertido dentro del venue, que hoy no ve nada.
  - `quote_qty` a menos de una unidad de `qty x price`, del lado que corresponde.
  - En `Liquidation`: `realized_pnl == lado x (quote_qty - entry_notional)`. La fila L2891 solo exige la suma, asi que el venue puede repartir cualquier cosa entre PnL y cargo y el reporte de V11 queda mal sin detector.
  - En un fill que reduce: la perdida no supera el margen liberado.

### B8. I6c no esta definida como para programarla, y pierde fuerza con el tiempo

(L2864-2869; `roundings` en L2133 y L2799.)

- **Que cuenta `k`.** "Asientos con redondeo" no dice si un fill cuenta. El libro no sabe si el venue redondeo `quote_qty`.
  - Ejecutado, el ejemplo de B2 del propio diseño (0,01234567 a 61234,56789012): el costo base 755,98176777 queda por encima de `qty x price_high` = 755,9817677640177804. Con `k = 0`, I6c salta en la primera compra.
  - El corto de USD-M con specs neutrales falla por abajo (755,98176776).
  - Las specs neutrales son el camino de CI y de la reproduccion.
- **El rango no se cierra.** Se reinicia solo cuando la cantidad es exactamente cero. Con comision en base (el escenario fiel sin BNB) casi nunca pasa.
  - Ejecutado, 600 viajes con el residuo fundido: rango [64.562,49; 162.861,60] con costo unitario real 119.716,36.
  - I6c acepta cualquier costo unitario dentro de un rango de 82% del precio. Para una posicion de 1.000 USDT, un costo base entre 539 y 1.360.
  - Un error de x1,5, x2 o x0,5 en el costo del residuo lo ve (ejecutado). Uno entre x0,54 y x1,36 no, y I2 cierra igual porque el error se compensa en el realizado.

**Arreglo.**
- `k` suma uno por cada asiento que toca `cost_basis` o `entry_notional` (fill, comision en base, reparto parcial).
- Reemplazar el rango acumulado por uno local. Opciones: al cerrar el viaje, el rango pasa a ser el costo unitario del residuo (redondeado hacia abajo y hacia arriba); o un chequeo por evento (despues de una compra el unitario queda entre el anterior y el precio del fill; despues de una venta no cambia, salvo redondeo).
- T4 hereda la correccion.

---

## Los tres matices que declaro el agente de diseño

- **(i) El realizado no depende de `SPLIT` en USD-M; en spot incluye el costo del polvo. Aceptado, con una precision.**
  - I6b de USD-M es exacta y tiene contenido propio (ejecutado: 53,2883 en un largo 5x con tres entradas, tres fundings y tres salidas; tambien en corto con specs neutrales).
  - I6b de spot (L2861-2863) es algebraicamente I2 restringida al viaje: no agrega nada. El contenido en spot viene solo de I6c, y por eso B8 importa.
- **(ii) El valor de la comision no viaja en el evento. Aceptado.**
  - `flows` sigue pura y el replay es deterministico. Monto y activo de la comision estan en el evento (F3.11).
  - Condicion para la Fase 5: la regla de valuacion pasa a ser parte del formato del diario. Si cambia, el replay de un diario viejo da otros totales; hay que versionarla.
- **(iii) La comparacion es parcialmente tautologica. Aceptado como declaracion honesta, pero los mitigantes que cita son mas debiles de lo que dice.** Detalle y arreglo en B7.
  - ¿Queda algun control independiente? Si, parcial: 6.3 y 6.4, a 1x.
  - ¿Hace falta otro? Si: T12, T13 y los cuatro chequeos del libro.
  - La comparacion **no** atrapa atribucion entre sleeves, aunque 8.1 lo diga: el venue no conoce sleeves. Eso lo cuida solo el chequeo de dueño de D9.

---

## VALE LA PENA

- **V13. `flat_after` es circular entre tres contratos congelados** (L2489, L2494-2496, L2472-2474; 5.2 pasos 3 y 4, L3348-3359).
  - El traductor (paso 3) necesita saber si la posicion "queda plana despues" para poner `CLOSE`. Lo pregunta a `OrderManager.is_flat`, que se actualiza en el paso 4 y cuya firma no recibe ni la cantidad ni el precio del fill.
  - En spot el libro no puede verificar `CLOSE` contra `REDUCE` (no conoce el paso). Un rol mal puesto funde dos viajes en uno y ningun invariante lo ve.
  - Arreglo: una funcion pura `(posicion antes, fill, spec) -> plano`, usada por el traductor y por el `OrderManager`. Resolver antes de la tanda 3.
- **V14. La regla del tercio vale solo al entrar; el funding la erosiona.** Calculado, largo BTC, stop 30% del margen, precio constante:

  | L | Tasa cada 8 h | El stop deja de ser un tercio | La liquidacion queda antes del stop |
  |---|---|---|---|
  | 3x | 0,01% | 102 dias | 766 dias |
  | 3x | 0,05% | 20 dias | 153 dias |
  | 5x | 0,01% | 56 dias | 454 dias |
  | 5x | 0,05% | 11 dias | 91 dias |

  - La mecanica aguanta: la regla 2 de D7 dispara lo que el barrido alcanza primero.
  - Declararlo en D8 y D27, y contar en el resultado cuantas veces la liquidacion recalculada paso al stop. Es dato para la decision de Santi sobre agregar margen (seccion 9).
- **V15. El chequeo previo del descenso usa la liquidacion de antes del funding de esa vela** (5.2 L3330-3334; D7 L582-593).
  - Con vela base de 4h o 1d hay eventos de funding adentro. Despues de aplicarlos, la liquidacion puede caer dentro de un rango que el chequeo ya descarto.
  - `test_lazy_descent_equals_minute_by_minute` (L3593) no dice que genere funding con posicion apalancada. Sumarlo al generador.
- **V16. `account.wallets` cruzado con los sleeves deja caja ociosa sin aviso** (D15 L912-918, D10 L731-735, `SleeveBudget.free_cash` L2426).
  - Ejecutado: sleeves 75/25 y billeteras 75/25, aporte de 1.000. El conservador, que solo opera spot, recibe 562,50 en spot y 187,50 en USD-M que no puede usar. El motor no transfiere.
  - Con un solo sleeve no pasa.
  - Arreglo minimo: error al cargar si un sleeve recibe caja en una billetera donde ninguna estrategia suya opera; o reparto por sleeve.
- **V17. Tercer activo: el asiento cierra, pero "la Fase 5 no toca el libro" no esta garantizado.** Ejecutado: el ejemplo del diseño; uno propio con dos depositos y reparto con redondeo (0,43153429); y consumo total (41,38, I2 por sleeve y total). Lo que falta:
  - La "compra asentada a nombre de la cuenta" (L771) no esta en la tabla. Un fill de compra va a `positions`, no a `holdings`.
  - Como valua `Book.mark` una tenencia (L2151 recibe precios por instrumento).
  - Si un deposito de BNB emite cuotas.
  - El retiro de un tercer activo.
  - Una comision con tenencia en cero divide por cero en `split` (ejecutado: `DivisionUndefined`). Tiene que ser `LedgerError` explicito.
  - Rechazar una `Commission` cuyo sleeve no es el de su `Fill`.
  - A declarar: la comision vale a costo. Con BNB comprado a 700 y mercado a 500, el sleeve carga 40% mas que lo que el sizer reservo (ejecutado). Lo absorbe el colchon de entrada, que no esta pensado para eso.
- **V18. Redaccion de la invariante 3** (L4381-4389). Mas precisa que la actual; conserva "se asierta" y "nada de `max(0, ...)`". Dos faltas:
  - Los cargos de liquidacion no estan en la formula (el diseño lo deja a Santi; conviene que esten).
  - **La clausula de vivo de B4 no esta.** Dice "en backtest no hay ajustes" y calla el vivo. Sumar: "En vivo, todo ajuste referencia un hallazgo de conciliacion; la suma de sus valores absolutos por activo no puede pasar la tolerancia declarada, y pasarla es HALT."
  - `ForbidAdjustments` y los tres controles estan bien. `VenueEvent` no tiene tipo de ajuste, asi que el control es estructural. El asiento de un ajuste admitido no esta escrito: es de la Fase 5 y conviene decirlo en la seccion 9.
- **V19. `domain/money.py` y DM1.**
  - **Direccion de los pisos, contradictoria.** DM1 L131 dice "hacia el lado adverso (mas lejos de la entrada)" para stop **y piso**. Para un piso sobre la entrada (reacciones B, C, trinquete) esas dos cosas son opuestas. `Rule.ADVERSE_LEVEL` (L1515) repite "lejos de la entrada". El motivo escrito ("la ganancia asegurada nunca se sobreestima") pide el lado adverso. Definir la regla por el lado de la posicion, no por la entrada.
  - **Falta el mapeo fila de DM1 a `Rule`.** Hay catorce filas y siete reglas. "Hacia abajo a 1e-8" para un porcentaje, las cuotas y el monto de una compra no tienen regla con nombre. El slippage "hacia el lado adverso" de una compra es hacia arriba, y `ADVERSE_LEVEL` con signo +1 redondea hacia abajo. Escribir la tabla y un test por fila, no por regla.
  - **Lo que no atrapa ni el contexto ni el escaneo** (ejecutado, sin excepcion ni bandera): `int(x)`, `math.floor`, `math.ceil`, `math.trunc`, `to_integral_value`, `%`, `divmod`. `round()` si levanta `Inexact`. El `//` esta en la tabla de L1538 pero falta en el test de L3533.
  - **Archivos fuera del escaneo:** `engine/axes.py` (calcula los niveles de la escalera), `strategies.py` y `backtest.py`.
  - **Falta `to_scaled`.** 4.3 guarda los niveles como entero en 1e-8 y no hay puerta exacta de `Decimal` a entero. `int(nivel x 10**8)` trunca callado (ejecutado).
  - **El contexto anidado pierde banderas** (ejecutado): una igualdad con `float` dentro de un helper no llega a `assert_clean_flags`. Propagar `FloatOperation` al salir, o exigir `Decimal` en las entradas.
  - **El producto intermedio de `split` y `ratio`** se redondea callado si pasa la precision del helper (ejecutado con 42 digitos). Con valores reales no pasa (21 digitos; las cuotas a 1e-18, 32 a 37). Hacer el producto con `Inexact` atrapado y solo la division sin atrapar.
- **V20. Conciliador.**
  - Sumar `entry_notional` a `PositionFoot` (L1566-1571). El venue ya lo tiene; hoy una diferencia aparece recien en la proxima reduccion.
  - Corregir "no es tautologico" en D26.b y "atribucion" en 8.1.
- **V21. D8, detalles.**
  - El ejemplo dice liquidacion inicial 40.160,6 (L676). Con la regla "hacia la entrada" da 40.160,7 (ejecutado; es el numero de v0.1). El 40.239,0 esta bien.
  - "El cargo es `mmr x Q x LP - cum`" (L684-686) no es exacto: ejecutado 23,9890 contra 23,9824, por el redondeo al tick. La definicion que vale es "el resto del margen".
  - `liquidation_price` recibe `entry_price` (L1702), un promedio sin regla de redondeo. Que reciba `entry_notional`.
  - "Un tercio justo no pasa en ningun caso apalancado" es cierto con specs reales. Con specs neutrales (`mmr = 0`) pasa justo en todos (ejecutado).
  - 5.1 (L3294-3296) corta la corrida y D8 (L662-663) saltea la entrada. Decir cual rige en cada caso.
- **V22. Cuotas.**
  - No salen del diario. `Deposit` no trae cuotas ni valor cuota, y el equity depende de precios. El reinicio de 5.6 reconstruye el libro, no la serie de valor cuota. Si los eventos son definitivos, decidir ahora si `Deposit` y `Withdrawal` llevan las cuotas.
  - Falta la direccion de redondeo de las cuotas rescatadas en un retiro (hacia arriba, para no bajar el valor cuota).
  - Ruina: en el primer tick el equity es cero antes del deposito inicial, y 5.1 no dice cuando se asienta. Escribir "cuotas > 0 y equity <= 0", y lo mismo tras un retiro total.
- **V23. Aporte fuera de un cierre de vela base** (5.4 L3435-3440 contra D7 L462). El venue lo acredita en su instante y el libro lo asienta despues de todos los fills del tick: los dos diarios quedan en distinto orden. Que `build_cash_schedule` lo lleve al cierre siguiente.
- **V24. Tope de participacion.** "Cierre <= instante del fill" (L298-300) incluye el minuto del propio fill cuando la orden estaba en reposo, porque su hora es el cierre de ese minuto. El punto 7 de la seccion 10 (L4184-4188) dice que eso no puede pasar. Definirlo contra la apertura del minuto del fill.
- **V25. Menores.**
  - El rollback de `append_batch` (L2165-2167) tiene que reconstruir tambien el `Tally`.
  - `PositionView.qty` es sin signo (L2124) e I4 dice "suma con signo" (L2850).
  - D10 reparte primero por sleeve y D15 primero por billetera: quien recibe el resto cambia.

---

## Recorrido de la tabla de asientos (punto 2)

| Asiento | Veredicto |
|---|---|
| Deposito, retiro, transferencia en quote, con dos sleeves y dos billeteras | Cierra (ejecutado, con un 1e-8 de resto). El retiro mayor que la caja del sleeve levanta I3 |
| Compra y venta spot, comision en quote, dos compras y tres ventas | Cierra. Realizado 24,71306200 == ventas - compras; plano con costo cero |
| Compra spot, comision en base | Cierra. Ejemplo del diseño reproducido: 259,60 / 0,01232766 / 739,6596 / 12,32 / residuo 0,00000766 con costo 0,4596 |
| Residuo fundido con la posicion siguiente | Cierra. I6c debil (B8) |
| Venta parcial con `SPLIT` | Cierra para cualquier reparto, como en v0.1. La defensa es I6c |
| Specs neutrales (B2) | Cierra el asiento. I6c salta con `k = 0` (B8) |
| USD-M abrir, aumentar, reducir, cerrar | Cierra. I6b exacta; margen y `entry_notional` en cero al cerrar |
| Vuelta de lado (dos fills) | Cierra. Ida y vuelta al mismo precio con specs neutrales: -1e-8, no crea dinero |
| Funding pagado (baja el margen) y cobrado | Cierra. Ejemplo de B3 reproducido: saldo 2.979,438, margen 2.968,378, libre 11,06. **Sin definir cuando el pago supera el margen (B6a)** |
| Liquidacion con cargo aparte | Cierra: saldo final 11,06, cargo 23,989. Falta verificar el PnL contra `entry_notional` (B7); el PnL puede ser positivo (B6a) |
| Salida a mercado pasada la liquidacion | **Pierde mas que el margen (B6b)** |
| Comision en tercer activo | Cierra por sleeve y total. Alrededor sin definir (V17) |
| Deposito de tercer activo | Cierra. Retiro y compra a nombre de la cuenta, sin definir (V17) |
| Ajuste | `LedgerError` en backtest. Asiento del admitido: Fase 5 |

---

## Hallazgo v0.1 → estado

| Hallazgo | Estado | Nota |
|---|---|---|
| Cambio a (eventos con el flujo) | **Cierra** | `VenueFill`, `Fill`, `flows` pura (L1826-1846, L2047-2052, L2192-2203) |
| Cambio b (libro contra venue por vela) | **Cierra** | Con el cambio a compara transporte, no calculo: B7 |
| Cambio c (invariantes con contenido) | **A medias** | I6a e I6d bien; I6b USD-M bien; I6b spot es I2; I6c: B8 |
| Cambio d (precisiones al libro) | **Cierra** | |
| Cambio e (cero ajustes) | **Cierra** en backtest | Vivo: V18 |
| B1 (saldo neto, polvo) | **Cierra** | Quedan V13 (`flat_after`) y B8 (rango) |
| B2 (costo por el flujo, `tick x step`) | **Cierra** | Ejecutado |
| B3 (funding del margen, I3, sizer) | **A medias** | El ejemplo cierra; hueco nuevo: B6 |
| B4 (invariante 3 y ajustes) | **A medias** | Falta la clausula de vivo (V18); decide Santi |
| B5: I2 por sleeve | **Cierra** | `sleeve_balances`, I5, I3 |
| B5: activo no quote | **Cierra** para esta fase | El libro lo rechaza; retiro y ajuste, sin asiento |
| B5: tercer activo | **A medias** | V17 |
| B5: varias quote | **Cierra** | Una moneda por corrida, validada |
| B5: menores | **Cierra** | |
| V1 | **Cierra** | 200.000 casos al azar sin saldo negativo; el caso de v0.1 deja +0,00083333 |
| V2 | **Cierra** | Falta el retiro (V22) |
| V3 | **Cierra** | |
| V4 | **A medias** | V19 |
| V5, V6 | **Cierran** | |
| V7 | **Cierra** | Falta el `Tally` (V25) |
| V8 | **Cierra** | Primer tick y retiro total (V22) |
| V9 | **Cierra** | Tabla recalculada, coincide |
| V10 | **Cierra** | Disuelto por el minuto; declarado para vela base |
| V11 | **Cierra** | Falta el chequeo del PnL de la liquidacion (B7) |
| V12 | **Cierra** | Sin medir contra datos |
| T1, T2, T5, T6, T9, T10, T11 | **Cierran** | |
| T3 | **No cierra** como esta escrito | B7 |
| T4 | **A medias** | Depende de B8 |
| T7, T8 | **A medias** | En el nivel equivocado: B7 |
| Fill que cruza cero | **Cierra** | |
| Lista NO TOCAR | Respetada | Salvo que en spot el libro ya no verifica `CLOSE` contra `REDUCE` (V13) |

El mapeo 13.2 del diseño es fiel en todo lo que marca como hecho. No encontre una fila que cite algo que el texto no tenga. Lo que no dice son los "a medias" de arriba.

---

## Lo nuevo que toca dinero (punto 6)

- **D27 y `engine/twin.py`:** bien. La gemela es una corrida propia de `run`, con su `Ledger`, su venue y sus invariantes; `twin.py` solo transforma config. Entra en el escaneo de `float`.
- **D7:** stop contra liquidacion dentro del recorrido, bien (regla 2 generica; regla 1 liquida si la apertura salto). Funding dentro de la vela, bien por claves. La regla 4 es conservadora. Huecos: B6b y V15.
- **D4.2:** causal, salvo V24.
- **D29:** bien. `account_snapshot` suma libre y bloqueado; en USD-M el bloqueado es el margen y el libro lleva el total.
- **`account.wallets`:** V16.

## Contradicciones internas (punto 8)

Las once estan desarrolladas arriba: D26.b contra 8.1 (B7); 8.3 contra 6.1 sobre T3 (B7); L1858 contra la liquidacion con PnL positivo (B6); 5.2 contra `TranslationContext` (V13); DM1 L131 contra los pisos, y L1538 contra L3533 por `//` (V19); L676 contra la regla de redondeo, y 5.1 contra D8 (V21); 5.4 contra D7 (V23); D4.2 contra la seccion 10 (V24); I4 contra `PositionView`, y D10 contra D15 (V25).

No encontre signos cruzados entre secciones: `wallet_flow`, `funding_paid`, `realized_pnl` y `margin_delta` son coherentes en 2, 3, 4 y 5.

---

## NO TOCAR (verificado en esta pasada)

- **Estructura de D26:** eventos con el flujo, `flows` pura, `Tally` aparte, `Reconciler` inyectado, `ForbidAdjustments` sin valor por defecto, `append_batch`.
- **Tabla de asientos de 4.2**, en todo lo que el recorrido marca "cierra".
- **Direcciones de DM1 en conjunto:** ninguna combinacion probada crea dinero, tampoco con specs neutrales en USD-M largo y corto.
- **D8:** formula y tabla (2x a 10x, largo y corto, 1x corto +99,20%). Maximo admisible de 33,199% (BTC 2x largo) a 30,965% (DOGE 10x corto): coincide con "33,2% a 31,0%". 30% pasa en todo el universo hasta 10x, tambien con el redondeo al tick en el peor caso.
- **DM4:** los tres ejemplos dan margen mas comision igual al presupuesto exacto.
- **D19:** monto mas comision nunca supera el presupuesto. Demostrado (todo es multiplo de la precision) y ejecutado.
- **D12 y V6:** una convencion de signo, dos nombres.
- **D15:** valuar antes del aporte; cuotas hacia abajo.
- **D10 y D32:** un sleeve no presta; ruina como resultado y no como error.
- **I3 con margen negativo prohibido:** es el chequeo que sostiene B6a. No sacarlo.

---

## Que no verifique

- **La suite: no la corri.** No hay codigo de dinero; todo lo "ejecutado" es mi libro de prueba, que es una lectura de la tabla. Donde la tabla es ambigua digo que lectura use.
- Hechos de Binance, sin red: de donde sale el funding en aislado y que pasa cuando agota el margen; la formula de liquidacion; que `quoteQty` sea el producto exacto; como redondea comisiones.
- Los numeros de D15 sobre la cota de las cuotas (1,04e-21 contra 1,17e-21): el diseño no da las entradas.
- Las mediciones de 8.2 y cualquier cosa contra datos reales (desborde del volumen, grilla de PAXG).
- `backtest/position.py` y `simple.py`: en esta pasada solo busquedas puntuales. La equivalencia con M8 es la de v0.1.
- No audite a fondo D5, D6, D30, D31, la aritmetica del rebalanceo de 6.4, ni el catalogo de salidas de D18 mas alla de las direcciones de redondeo.
- Durante la corrida aparecio en el arbol `docs/reportes_agentes/design-reviewer/REPORTE_DISENO_FASE2_DISENO_v0.1.md`. No es mio y no lo lei.

**Confianza: ALTA** en la aritmetica ejecutada, en las contradicciones citadas por linea y en que B6 y B8 son alcanzables. **MEDIA** en la mejor salida para B6a, que depende de un hecho de Binance sin verificar, y en que no quede otro camino de perdida mayor al margen ademas de los dos que encontre.
