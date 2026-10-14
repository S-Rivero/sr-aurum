# Fase 2: resumen del diseño para Santi

Resumen de `docs/fases/FASE_2_DISENO.md` para leer en 15 minutos y para
chequear la construccion a medida que avanza. **Manda el diseño**: si algo de
aca no coincide con el, el error esta en este resumen. Los codigos entre
parentesis (D8, D37...) son las secciones del diseño donde esta el detalle.

Estado: diseño aprobado por Santi el 2026-10-14; en construccion. Ultima
actualizacion: 2026-10-14.

---

## 1. Que es el motor

Es el motor de backtest definitivo: el mismo codigo que despues va a operar en
vivo, cambiando el reloj historico por uno real y el exchange simulado por
Binance. No habla con el exchange ni maneja claves; con el se hace el research
(Fase 3).

Cuando este terminado va a poder:

- **Simular spot y perpetuo USD-M** con comisiones reales (tu tabla, con y sin
  BNB), funding con su hora real, margen aislado y liquidacion.
- **Llevar la plata en `Decimal`**, nunca en `float`, con un libro contable
  que verifica despues de cada movimiento que capital inicial + ganancias -
  comisiones - funding = capital actual, y que se compara contra el exchange
  simulado en cada vela, con tolerancia cero.
- **Correr estrategias de señales** con salidas combinables (stop, take profit
  con cuatro reacciones, salida por señal, trinquete), entrada simple o en
  escalera a la baja, apalancamiento y varias posiciones a la vez.
- **Correr estrategias de cartera** con pesos objetivo, reserva de liquidez,
  rebalanceo y aportes, medidas por valor cuota y partidas por año y por
  regimen de mercado.
- **Reproducir el exploratorio 1**: la lista de trades y la cartera 50/50, para
  probar que el motor nuevo da lo mismo que el viejo donde tiene que dar lo
  mismo.
- **Ser rapido**: 5 años de velas de 1h, con las ordenes resueltas minuto a
  minuto, en menos de un segundo.

De paso cierra dos deudas: el warmup del PSAR lento queda cubierto por un test
y las metricas se verifican contra una referencia externa (`quantstats`).

---

## 2. Tus decisiones, como quedaron

Estas son las que tienen que coincidir con lo que decidiste.

**Tamaño de cada operacion: una sola forma (DM4).** Se escriben tres numeros:
que parte del capital de la estrategia va a cada operacion, el apalancamiento
y el stop. Tu ejemplo: capital 1.000, 10% por operacion = 100, a 3x = posicion
de 300, stop de 30% = pierde 30 por precio, que es el 3% del capital y un -10%
en el precio. El sizing por riesgo sale de esta fase; el motor informa cuanto
se arriesga por operacion. La comision de entrada se reserva, asi que la
posicion es de 299,55 y no de 300.

**Stop loss (D8).** Es el % de la plata puesta en esa operacion que se acepta
perder por movimiento del precio; comisiones y slippage van aparte y el
resultado muestra la perdida real.

- Con apalancamiento, el stop es obligatorio y se escribe en **a lo sumo 30%**
  de lo puesto. El tope es fijo.
- **30% escrito, 31% tolerado:** al llevar el nivel al tick, la perdida real
  hasta el stop puede pasar un poco el 30%; se acepta hasta 31%, y por encima
  esa entrada se saltea con su motivo.
- Sin apalancamiento no hay tope y el stop es opcional (salvo en la escalera).
- Detras queda una red: el stop tiene que quedar a menos de un tercio de la
  distancia a la liquidacion. Con los perpetuos del universo hasta 10x admite
  entre 31% y 33% de lo puesto, asi que casi nunca muerde.

**Unidades (D28).** Todo porcentaje se escribe sobre lo puesto, salvo la
distancia del trailing y la del trinquete, que van sobre el precio. Tu
ejemplo, 1.000 a 3x en BTC a 60.000:

| En la config | Significa | Precio |
|---|---|---|
| Stop 15% | Perder 150 | 57.000 |
| Take profit 30% | Ganar 300 | 66.000 |
| Escalones 15%, 30%, 45% | Ganar 150, 300, 450 | 63.000, 66.000, 69.000 |
| Trailing: activacion 9%, distancia 1% | Se activa al ganar 90 | 61.800; despues sigue 1% debajo del maximo |

**Escalera a la baja (D37).** Seis parametros como los bots de DCA de
Binance, mas su stop. Los tamaños son pesos que reparten la parte del capital
de la operacion; las caidas se suman desde la orden inicial y se escriben
sobre lo puesto; el stop es obligatorio y se mide sobre la operacion completa.
Con tu ejemplo (inicial 10, escalon 10, multiplicador 1,5, cinco escalones) el
ultimo escalon solo es el 35,7% de la operacion: mas de un tercio entra en el
peor precio, y el motor no lo suaviza. A medio llenar (A2): se verifica al
construir la estrategia que el stop nunca quede despues de la liquidacion; si
no pasa, la corrida no arranca.

**Escalones pendientes.** Se cancelan cuando la posicion se cierra por
cualquier causa, o cuando la orden inicial no llena nada. Una sola regla, en
el exchange simulado.

**B11 (2026-10-14): como Binance.** Si despues de un hueco la orden inicial
llena ya por debajo de su propio stop (entrada a 100, stop a 91,06, abre en
90), el stop se rechaza, los escalones se cancelan y se sale en la vela
siguiente. Se descarto que el stop llenara a 90 con los escalones llenos
(-35,5% de lo puesto), porque en vivo pasaria otra cosa.

**Rebalanceo (D34).** Primero vende; la compra sale en la vela siguiente, con
la caja real que dejo la venta. Si no entra, se reintenta con tope. Se
descarto comprar en la misma vela: era meter un protocolo entero en el loop
para ganar una vela en un rebalanceo trimestral.

**Carteras solo spot (2026-10-14).** Una cartera es tener activos mucho tiempo
con pesos objetivo y rebalanceo; no lleva perpetuos. Lo rechaza el schema de
la config: una cartera con `market: usdm_perp` no carga.

**Compra escalonada por caida (D38, 2026-10-14).** Estrategia propia
(`kind: drawdown_buy`), solo spot y solo compra. Cada dia, semana o mes compra
un monto que depende de cuanto cayo el precio desde un maximo: con tu ejemplo,
10 USDT sin caida, 20 con -10%, 30 con -20%, y asi hasta 70 con -70%. Los
escalones y el intervalo van en la config. El maximo por defecto se actualiza
solo (el mas alto hasta la vela cerrada) y se puede fijar a un nivel. La plata
sale de la caja de su propio sleeve: si no alcanza, ese intervalo no compra y
queda anotado (no compra a medias ni acumula). Un escalon por debajo del
nocional minimo de Binance hace rechazar la config antes de correr. Se
construye en el paso 26b. Te quedan dos preguntas (A3 y A4, seccion 5).
**En revision:** los gates (ledger-auditor v0.6, design-reviewer v0.5)
marcaron dos arreglos de texto antes del 26b. Uno: hoy, si otra estrategia del
mismo sleeve gasta primero en la misma vela, la compra se achicaria; el
arreglo deja una sola regla, todo o nada. Otro: los porcentajes de los
escalones van como umbrales, no como dinero. Se corrigen junto con A3 y A4.

**Comisiones (D13).** Tu tabla real, con y sin BNB, en
`config/venue/costs.yaml` como escenarios. Ejemplo: spot contra USDT 0,10% sin
BNB y 0,075% con BNB; USD-M 0,02% / 0,05% sin BNB y 0,018% / 0,045% con BNB.
En backtest el BNB es aproximado; en vivo, fiel. La cuenta es en USDT.

**Apalancamiento (D27).** Una variante apalancada es operable si cumple la
regla del stop y se reporta siempre al lado de la misma regla a 1x, con el
mismo stop en precio. La gemela la arma el motor sola, con una corrida mas.

**Nombres.** "Compra periodica" (aportar y mantener) y "escalera a la baja"
(agrandar una posicion en perdida). No se dice DCA.

---

## 3. Reglas que cambian resultados

No son decisiones nuevas, pero explican por que un numero del research va a
dar lo que da.

**Solo se decide con velas cerradas (D6).** Cada estrategia decide cuando
cierra su vela base, que es la del timeframe mas chico que usa. Un RSI de 15m
con una EMA de 1h decide cada 15 minutos y ve la EMA de la ultima hora
cerrada. Es lo que impide mirar el futuro.

**Todo lo que reacciona lo hace en la vela siguiente (D7).** Una orden de
mercado decidida al cierre llena en la apertura de la vela siguiente. Reponer
una orden que lleno a medias, la compra del rebalanceo y salir de una posicion
sin proteccion tambien van al tick siguiente. Es igual en backtest y en vivo.

**Dentro de la vela, primero lo malo (D7).** Las ordenes en reposo (stop, take
profit, escalones) se resuelven con velas de 1 minuto, y cada minuto se
recorre empezando por el extremo adverso. Si en el mismo minuto se tocan el
stop y el take profit, gana el stop. Es pesimista a proposito.

**Cada sleeve tiene su caja y no le presta al otro (D10 y D35).** El libro
lleva la plata partida por sleeve, y el exchange simulado tambien, como si
cada sleeve fuera una subcuenta. Si un sleeve quedara en negativo, la corrida
se corta con error, nunca se tapa.

**La liquidacion es la de Binance (D8).** Margen aislado, con los tramos de
margen reales. A 3x un largo de BTC liquida a -33%; a 10x, a -9,6%. A 1x un
corto liquida a +99,2%.

---

## 4. Decisiones chicas del diseñador

Las tomo el design-writer sin consultarte. Los dos gates las vieron y no
objetaron ninguna.

| Decision | Por que | Que se descarto |
|---|---|---|
| En un salto de precio se resuelven primero los escalones, despues la liquidacion y despues el stop | Un escalon que llena cambia donde liquida y donde esta el stop | Resolver el stop primero, sobre una posicion que ya era otra |
| Una orden limite que llena por un salto paga comision de taker | Llena contra un libro que ya cruzo; es lo conservador. Queda a verificar contra Binance | Cobrarla como maker |
| Dar vuelta una posicion cuenta como cerrarla | Son dos fills y la posicion vieja deja de existir | Tratar el giro como un caso aparte |
| Una salida anula las otras ordenes del mismo par en esa vela, y queda registrado | Que no salgan ordenes contradictorias | Dejarlas pasar y que el exchange las rechace |
| Donde esta el stop se lee de lo que confirmo el exchange | No creer que el stop esta donde no esta | Anotarlo al decidir |
| La recompra del rebalanceo usa la caja que dejo la venta | Es tu decision de "con la caja real" | Recalcular por pesos y comprar de mas o de menos |
| Los retiros programados pasan a la Fase 5 | FM.5 pide aportes; ningun caso pide retiros | Soportarlos sin uso |
| Un contador propio para el caso de B11 | Para que la exigencia de "cero salidas sin proteccion" siga diciendo algo | Aflojar esa exigencia |

Hay cinco mas que son de orden interno y no cambian resultados: cada test
atado a su paso, la seccion de riesgos sin lo que ya cubre un test, donde vive
un tipo, la etiqueta de cada fila de la curva de capital y como se compara la
caja por sleeve.

---

## 5. Que queda afuera y que queda abierto

**Abierto, para antes de la Fase 4 (A2, tuyo).** Binance no separa la caja por
sleeve: con dos sleeves en una misma billetera, en vivo uno podria usar plata
del otro. Opciones: (a) entrar en USD-M con una orden limite con precio tope,
(b) prohibir dos sleeves en una billetera USD-M hasta la Fase 5, o (c)
subcuentas de Binance. El diseñador recomienda (a). Hoy solo se declara y se
cuenta; no frena esta fase.

**Abierto, tuyo, antes del paso 26b (compra escalonada):**

- **A3, que ventana mira el maximo que se actualiza.** Para que backtest y
  vivo den lo mismo sin piezas nuevas, es el maximo de las ultimas N velas
  diarias. Opciones: (a) N obligatorio en cada config, (b) un N por defecto que
  fijas vos, (c) maximo historico real (cambia el indicador del paso 10 y lo que
  carga el vivo). El diseñador recomienda (a) o (b). Ojo: una ventana larga
  atrasa el arranque (con 4 años y BTC desde 2017-08, opera desde 2021-08).
- **A4, como se alimenta la reserva.** Hoy cada sleeve recibe el capital
  inicial y su parte de cada aporte, y no hay como mover plata entre sleeves.
  Opciones: (a) nada nuevo, (b) aportes dirigidos a un sleeve (costo chico),
  (c) redistribuir entre sleeves durante la corrida (abre los retiros y un
  asiento contable nuevo). El diseñador recomienda (b) ahora y (c) con la
  Fase 5.

**Fuera de esta fase, a proposito:**

- **Todo lo que habla con Binance**: ordenes reales, reintentos, rate limit,
  testnet (Fase 4).
- **El ledger persistente** en SQLite, la conciliacion contra Binance y el halt
  (Fase 5). Aca el libro vive en memoria.
- **El vivo**: reloj real, Telegram, kill switch (Fase 6).
- **Sizing por riesgo**: vuelve cuando entren stops por ATR u otro indicador.
- **Escalera con montos fijos** en vez de pesos: mas adelante, como otra opcion.
- **Un segundo reloj** que revise salidas cada minuto: a evaluar si el research
  muestra que esperar al cierre de la vela pesa.
- **Agregar margen a una posicion abierta** (tu idea de sumar margen en vez de
  que corte el stop): sin diseñar, pero el diseño no lo hace caro despues.
- **Margen cruzado, modo hedge, COIN-M, futuros trimestrales**: no planeados.
- **Sweep, walk-forward, holdout, que stablecoin conviene**: es research (Fase 3).

**Tareas que te tocan durante la construccion**, en tu PC porque necesitan
`data/` o descargas:

1. Bajar las fotos de `exchangeInfo` de spot y USD-M (paso 31).
2. Transcribir los tramos de margen de los cinco perpetuos (paso 31).
3. Cortar del store el recorte del peor caso del PSAR lento (paso 9).
4. Autorizar instalar `quantstats` en un entorno aparte y descartable (paso 11).
5. Correr la reproduccion contra el registro real del exploratorio 1 (paso 30).
6. Confirmar la fecha y el valor previo del cambio de nocional minimo del
   perpetuo BTCUSDT (paso 31).

---

## 6. Como se construye

Son 34 pasos en siete tandas. Cada paso es un commit con sus tests y termina
con la suite verde. Las tandas pares van en serie y las impares tienen frentes
en paralelo que no comparten archivos. Para chequear el avance: `git log` de
la rama `fase_2-motor` muestra un commit por paso, con el mensaje de la tabla
7.1 del diseño.

| Tanda | Pasos | Que se construye | Gate al final |
|---|---|---|---|
| 0 | 1 a 2 | Dinero en `Decimal`, tipos, series de mercado | — |
| 1 | 3 a 11 | Libro contable con sus invariantes, specs y margen, costos, datos exactos, config, PSAR, indicador de drawdown, metricas contra `quantstats` | ledger-auditor y mutation-tester despues del paso 4 |
| 2 | 12 a 13 | Interfaz definitiva del exchange; reloj, feed y registros | design-reviewer despues del 13 |
| 3 | 14 a 21 | Exchange simulado (mercado, ordenes en reposo, trailing, parciales, liquidacion), salidas, riesgo y ordenes, resultados | ledger-auditor despues del 18; mutation-tester despues del 18 y del 20 |
| 4 | 21b a 24 | Traduccion al libro, validacion, el loop, guard de look-ahead, reproduccion del motor semilla | ledger-auditor despues del 22; design-reviewer despues del 24 |
| 5 | 25 a 27 | Carteras, rebalanceo, aportes, compra escalonada (26b), script de reproduccion | mutation-tester despues del 26b |
| 6 | 28 a 32 | Gemela a 1x, velocidad, reproduccion real (en tu PC), fotos de `exchangeInfo`, docs al cierre | strategy-validator despues del 30 |

Antes del merge corren ledger-auditor y design-reviewer sobre todo el diff
contra `main`. El PR y el merge los apruebas vos. No corre security-reviewer
porque la fase no agrega red, secretos ni ordenes reales.

---

## 7. Que estas aprobando

Aprobar es decir "construyanlo asi": `docs/fases/FASE_2_DISENO.md` pasa a ser
el plan que sigue el implementador, sin improvisar.

**No entra en la aprobacion del diseño:**

- Los cambios a `FASES.md`, `CLAUDE.md` y `ROADMAP.md`
  (`FASE_2_CORRECCIONES_DOCS.md`). Van aparte.
- A2, lo de dos sleeves en una billetera: queda para antes de la Fase 4.
- A3 y A4, de la compra escalonada: frenan solo el paso 26b.
