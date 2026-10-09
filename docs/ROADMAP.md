# Roadmap y escalas del proyecto

Documento vivo. Define **las escalas** (cuanto capital, que instrumentos, cuanto
drawdown, donde corre) y **el orden de construccion**. El detalle de
implementacion de cada fase se escribe cuando le toca, no antes.

Estado: Fases 0 y 1 cerradas, exploratorio 1 cerrado. Fase 2 (motor de backtest) en diseño.

---

## 1. Escalas

### Capital

| Etapa | Capital | Proposito |
|---|---|---|
| Testnet | Mismos numeros que produccion | Plomeria, sin riesgo |
| Canario | USD 100 reales | Plomeria con dinero real |
| Produccion | USD 1.000 a 3.000 | Despliegue |

**En testnet se usan los numeros de produccion, no numeros de juguete.** El
dinero de testnet es gratis, asi que el unico valor de elegir un monto es que
los minimos de nocional y el sizing se comporten como se van a comportar en
serio.

**Reparto: 75% conservador, 25% agresivo.** El sleeve conservador es el unico
con base de evidencia larga. El agresivo todavia no tiene estrategia definida.
Se pesa hacia donde hay mas evidencia, no hacia donde hay mas expectativa.

**Que es cada sleeve (Santi, 2026-10-01).** Los sleeves se definen por el
perfil de la estrategia, no por el activo:

- **Conservador:** estrategias que priorizan una tasa de acierto alta.
- **Agresivo:** estrategias que priorizan el profit.

Cualquiera de los dos puede operar cualquier instrumento del universo; el oro
no es exclusivo del conservador. *Pendiente:* el motivo del reparto 75/25 de
arriba ("el conservador es el unico con evidencia larga") venia de que el
conservador era el oro con su serie larga; con esta definicion hay que
revisarlo. Y como se formaliza "priorizar acierto" sin chocar con la seccion 3
(la tasa de acierto nunca se mira sola) queda abierto, ver `CLAUDE.md` seccion 10.

### Sizing

**Fraccion del equity del sleeve, nunca un monto fijo en dolares.** Un monto
fijo deja de tener sentido apenas el equity cambia y no escala.

Sizing por riesgo: la posicion se calcula para que la distancia hasta el stop
represente un porcentaje fijo del equity del sleeve. Con 1% de riesgo y un stop
a 5%, la posicion es 20% del sleeve. Se adapta solo a la volatilidad del
instrumento.

Con DCA, **la posicion es la escalera completa, no el primer escalon.**

### Drawdown maximo: 30% conservador, 50% agresivo

Decidido. Se mide **por sleeve**, sobre el equity de cada sleeve,
mark-to-market, de pico a valle; no es la perdida de una operacion.

| Sleeve | Maximo en vivo | Objetivo de diseño en backtest |
|---|---|---|
| Conservador | **30%** | **20%** |
| Agresivo | **50%** | **33%** |

El drawdown en vivo suele ser alrededor de 1,5 veces el del backtest, porque la
estrategia se eligio sobre esos datos. Por eso el objetivo de backtest es el
maximo dividido 1,5.

Con el reparto 75/25, si los dos sleeves tocan su maximo a la vez la cuenta
cae 0,75 x 30% + 0,25 x 50% = **35%**. Es el peor caso de la cuenta, no un
limite aparte.

**Historia del numero.** Hasta el 2026-10-01 era 25% de la cuenta (backtest
17%); ese dia paso brevemente a 70% de la cuenta, y el mismo dia Santi lo
reemplazo por el limite por sleeve de esta tabla. El motivo: el 25% descartaba
de entrada estrategias mas arriesgadas que pueden ser las mas rentables; el
research tiene que poder considerarlas y decidir por cuanto rinden.

Que controla: **el riesgo por operacion y el tope de exposicion agregada.** Con
sizing por riesgo, el drawdown sale del riesgo por operacion multiplicado por la
racha de perdidas, no del apalancamiento. Ver la seccion de apalancamiento: si
el sizing esta bien hecho, apalancar no relaja ni agrava este limite.

Esta escrito antes de operar a proposito. Durante una caida es imposible
distinguir "esto es normal para el sistema" de "el edge se murio", y si el
numero se decide ahi, se decide con miedo.

### Apalancamiento

**Maximo 5x, y solo en el sleeve agresivo.** El conservador va sin apalancar.

**El apalancamiento es una herramienta de margen, no de sizing.** La distincion
decide si ayuda o funde:

- Como amplificador de exposicion: mismo margen, 5 veces el nocional. El
  drawdown sobre el equity se multiplica por 5. Asi se revientan cuentas.
- Como eficiencia de margen: el nocional que el riesgo permite, con menos margen
  posteado. El drawdown no cambia y se libera capital.

Lo segundo es lo que resuelve el problema del nocional minimo. Con una sleeve
agresiva de USD 500, 1% de riesgo por operacion y un stop a 2%, el nocional de
la posicion es USD 250. A 1x eso inmoviliza la mitad de la sleeve; a 5x, USD 50.
Si el stop pega se pierden USD 5 en los dos casos.

**El tamaño sale del riesgo y el apalancamiento se deriva de ahi, nunca al
reves.**

**Regla de distancia a liquidacion.** A apalancamiento L la liquidacion esta
aproximadamente a un movimiento adverso de 100/L por ciento. El stop tiene que
estar como minimo tres veces mas cerca que la liquidacion:

| Apalancamiento | Liquidacion aprox. | Stop maximo tolerable |
|---|---|---|
| 3x | 33% | 11% |
| 5x | 20% | 6,6% |
| 10x | 10% | 3,3% |

Si el stop queda demasiado cerca de la liquidacion, una mecha liquida la
posicion antes de que el stop se ejecute, y se pierde el margen entero en vez de
la perdida planificada. Con stops intradiarios de 2% o 3%, 5x queda holgado.

**Interaccion con el drawdown.** El limite (30% / 50% por sleeve) se mide sobre
el equity del sleeve, no por operacion. El apalancamiento no lo relaja: si el sizing por riesgo esta
bien hecho, el drawdown depende del riesgo por operacion y de la racha, no del
apalancamiento.

### Universo

Definido por la investigacion. Detalle en `research/RESULTADO_UNIVERSO.md`.

| Instrumento | Donde se opera | Sleeve | Nota |
|---|---|---|---|
| BTC | Spot, y perpetuo con apalancamiento | Ambos | El perpetuo pide 100 USDT de nocional. A 5x son 20 USDT de margen |
| ETH | Spot y perpetuo | Ambos | Perpetuo desde 20 USDT, holgado |
| SOL | Spot y perpetuo | Ambos | |
| XRP | Spot y perpetuo | Ambos | |
| DOGE | Perpetuo | Agresivo | Sin spot en el universo |
| PAXG | Spot | Ambos | Oro. Solo largo (spot) |

**El universo es lo que se mantiene, no lo que se opera siempre.** Que simbolos
estan activos para cada estrategia es configuracion en su YAML. Tener la serie
descargada no obliga a generar senales sobre ella. Si conviene correr todo a la
vez o restringir por estrategia se decide con el research, no ahora.

**El oro va en spot, no en perpetuo.** En tenencias de dias o semanas el funding
acumulado se come la ventaja de comision del perpetuo, y en estres puede pasar a
cobrarse cada hora. Se opera **PAXG**: de los dos tokens de oro disponibles, el
emisor es una trust company regulada, lo que importa cuando el activo queda
quieto semanas. Solo largo (en spot no hay corto).

> **Reabierto por el research exploratorio** (2026-10-06, A1 de
> `research/EXPLORATORIO_DISENO.md`): el oro se prueba ademas con corto, sobre
> el precio y sin funding. No se resuelve ahi: si el resultado se apoya en el
> corto de oro (pasa "largo y corto" y no "solo largo"), la decision se escribe
> aca.

Pendiente de medir en Fase 1: spread de PAXG y su premio o descuento contra el
oro spot, y si conviene el par contra USDC, que tiene promocion de comision
taker pero menos volumen.

**Correlacion dentro de cripto.** BTC, ETH y SOL correlacionan entre 0,85 y
0,99, y se aprietan justo en el estres. Correr la misma senal en los tres
concentra exposicion sin que se vea en el sizing. XRP y DOGE tienen algo mas de
comportamiento propio, DOGE sobre todo, pero siguen siendo beta cripto.

No es motivo para sacarlos del universo: es motivo para que **el tope de
exposicion agregada se calcule sobre el bloque cripto entero**, no por simbolo.
Cinco posiciones cripto abiertas no son cinco apuestas.

Profundidad de historia por instrumento:

| | Anios recomendados |
|---|---|
| BTC | 6 a 8 |
| ETH | 5 a 6 |
| SOL, XRP | 3 a 4 |
| DOGE | 2 a 3 |

No se usa el maximo disponible: los primeros meses de cada serie tienen una
microestructura muy distinta a la actual y contaminan la validacion.

> **Reabierto por el research exploratorio** (2026-10-06, A3 de
> `research/EXPLORATORIO_DISENO.md`): SOL y XRP llevan mas historia que la de
> la tabla, en spot y en perpetuo (`config/data/universe.yaml`: XRP desde
> 2020-09-01, SOL desde 2021-03-01), salteando los primeros meses de cada
> listado. Si la tabla cambia, se decide con el resultado.

### Series de validacion frente a series de ejecucion

**Para el oro no son la misma serie, y conviene tenerlo separado desde el
principio.**

PAXG como token tiene pocos anios. Con eso no se valida una regla de tendencia.
Pero el oro tiene fijaciones de LBMA desde 1968 y futuros de COMEX desde 2000:
decadas de datos diarios, gratis, que es donde el trend following tiene su
registro largo.

| | Serie de validacion | Serie de ejecucion |
|---|---|---|
| Oro | Oro spot diario, LBMA desde 1968 o COMEX desde 2000 | PAXG spot en Binance |
| Cripto | Las propias series de Binance, con la profundidad de la tabla | Las mismas |

La regla se valida sobre la serie larga; la ejecucion se modela sobre el
instrumento real, con su spread, su premio contra el oro spot y sus minimos.
**Hay que declararlo en cada resultado**, porque el costo de ejecutar en PAXG no
existe en la serie de validacion y hay que sumarlo aparte.

Es el enfoque que sostiene el principio de la validacion cruzada: la regla tiene
que funcionar por algo estructural, no por haber sido ajustada a una serie.

### Donde corre

**VPS pago con IPv4 estatica dedicada incluida.** Contabo como primera opcion,
Hetzner si hay stock. Mismo lugar para canario y produccion, para no tener que
volver a poner la IP en la whitelist.

Costo del orden de USD 48 a 72 al anio, que sobre USD 2.000 es entre 2,4% y
3,6%. Es el costo fijo mas grande del proyecto y mas que las comisiones. Se
justifica igual: perder una posicion abierta por una caida cuesta mas.

Descartados y por que:

- **La casa.** Las conexiones hogareñas del AMBA salen por CGNAT o con IP
  dinamica. **El DNS dinamico no resuelve esto**, porque Binance filtra la IP de
  salida numerica, no un nombre. IP fija residencial es producto de negocios con
  CUIT.
- **Oracle Always Free.** Da IP reservada gratis, pero reclama instancias
  inactivas si el uso de CPU, red y memoria queda bajo 20% durante 7 dias. **Un
  bot que duerme entre velas de 1 minuto cae justo en ese umbral.** Sumado a
  relatos de cierres de cuenta sin aviso, no va con dinero real.
- **Regiones de Estados Unidos.** Binance las bloquea. El tier gratuito de
  Google Cloud solo existe ahi.
- **Plataformas tipo Heroku, Render, Railway o Fly.** No dan IP de salida fija.

Configuracion minima desde el dia uno: servicio systemd con reinicio
automatico, y un healthcheck **externo** que avise si el bot deja de reportar.
Un bot muerto con posicion abierta y sin aviso es el peor escenario del
proyecto, y la alerta no puede depender de la misma maquina que se cayo.

---

## 2. Que cambio con la investigacion

### El funding puede pasar a cobrarse cada hora

Asumi 8 horas. **Es peor que eso.** En los perpetuos de cripto el intervalo pasa
a **cada hora** cuando la tasa toca su tope, y vuelve a bajar recien despues de
16 periodos tranquilos.

O sea que en un episodio de estres, que es exactamente cuando un short esta
ganando, el costo de carry se multiplica por ocho respecto del supuesto normal.
Refuerza la decision ya tomada: el intervalo se lee por simbolo desde la API y
cada evento se guarda con su timestamp real. **Nunca se generan asumiendo tres
por dia.**

### Solo hay oro entre los commodities tokenizados

No hay plata, cobre ni otros. Los perpetuos de metales quedan fuera del alcance
y con ellos se va todo el problema de las velas sinteticas de fin de semana, que
era una complicacion prevista para la Fase 1.

### El oro se valida con una serie y se opera con otra

PAXG tiene pocos anios como token. Para validar una regla de tendencia hace
falta la serie larga del oro spot. Detalle en la seccion de escalas.

### PAXG cotiza 24/7 pero el oro no

PAXG opera en el mercado spot de Binance los siete dias, pero el mercado de oro
subyacente opera 24/5. Los fines de semana el precio de PAXG se mueve por su
propia oferta y demanda, con el arbitraje contra el oro fisico debilitado porque
el mercado de referencia esta cerrado.

No es lo mismo que una vela sintetica, pero tampoco es descubrimiento de precio
del oro. **Pendiente de medir en Fase 1:** cuanto se desvia PAXG del oro spot
los fines de semana, y si conviene no generar senales en esa ventana.

### Con USD 100 el perpetuo de BTC queda afuera

El nocional minimo del perpetuo BTCUSDT es 100 USDT desde noviembre de 2023. Con
una sleeve agresiva de USD 100 a 1x, una posicion minima es la sleeve entera.

A 5x el margen baja a 20 USDT y el perpetuo vuelve a entrar. En spot el minimo
ronda los 5 USDT y no hay problema.

Refuerza lo que ya sabiamos: **el canario valida plomeria, no economia.** A ese
tamano los minimos impiden sizear bien.

---

## 3. Como se evalua una estrategia

El drawdown es la restriccion, pero no alcanza para comparar candidatas.

### La tasa de acierto nunca se reporta sola

La tasa de acierto y el tamaño relativo de ganancias contra perdidas son dos
caras de lo mismo. Para empatar, una estrategia necesita:

| Tasa de acierto | Ganancia media / perdida media, solo para empatar |
|---|---|
| 30% | 2,33 |
| 40% | 1,50 |
| 50% | 1,00 |
| 60% | 0,67 |
| 70% | 0,43 |

Un 30% de acierto no es peor que un 70%: es otro perfil. El trend following vive
en el 30 o 40 por ciento con ganadores grandes. La reversion a la media vive en
el 70 con ganadores chicos y algun perdedor enorme. **Reportar una sin la otra
no dice nada.**

### El set de metricas

| Metrica | Para que |
|---|---|
| **Calmar (CAGR / maxDD)** | La principal. Retorno por unidad del riesgo que restringe el proyecto |
| **Sharpe** | Retorno por unidad de volatilidad |
| **Expectativa por operacion** | El edge crudo: acierto x ganancia media menos fallo x perdida media |
| **Profit factor** | Ganancia bruta sobre perdida bruta. Sin sentido con cero perdedores: pedir el N |
| **Tasa de acierto y payoff, juntas** | El perfil. Las dos o ninguna |
| **Racha maxima de perdidas** | Si se puede sostener |
| **Tramo plano mas largo** | Lo mismo, en tiempo de calendario |
| **Max drawdown mark-to-market** | Por vela, no sobre trades cerrados |

### Por que las dos ultimas importan tanto como las primeras

Dos estrategias con Calmar identico pueden ser vivencialmente opuestas.

Con 30% de acierto, diez perdidas seguidas tienen cerca de 3% de probabilidad
por ventana. En doscientas operaciones **va a pasar**. Si en ese momento se
apaga el sistema, el edge no se realiza y las metricas del backtest no
describieron nada de lo que ocurrio.

Es la version cuantificada del riesgo que ningun backtest modela, al final de
este documento. Las metricas de racha y de tramo plano existen para que la
decision de bancarla o no se tome **antes**, con el numero a la vista, y no
durante.

---

## 4. Las fases, en criollo

Siete etapas, de la 0 a la 6. Cada una se diseña antes de construirse.

**Orden vigente desde el 2026-10-09 (Santi).** El exploratorio 1 no encontro
nada que le ganara a tener los activos, y para la siguiente pregunta (¿hay algo
que gane plata?) hace falta un motor que pueda probar salidas combinadas, take
profit, apalancamiento, carteras con reserva y aportes. En vez de un tercer
motor provisorio, se construye **ahora el motor definitivo**, se hace el
research con el, y **solo si algo gana plata** se construye lo que habla con
Binance, el ledger para operar, el vivo y el canario. Las fases se renumeraron
en ese orden:

```
0 Señales ──► 1 Datos ──► 2 Motor de backtest ──► 3 Research ──► [si rinde] 4 Conexion a Binance ──► 5 Ledger para operar ──► 6 Vivo y canario
```

Hechas: 0 (señales), 1 (datos) y el exploratorio 1. Los requisitos de
`FASES.md` conservan sus codigos originales por tema (F2.x venue, F3.x ledger,
F4.x loop, F5.x vivo, F6.x research); la tabla de equivalencias esta al
principio de ese archivo.

### Fase 1 — Datos

**En criollo: conseguir los precios historicos y guardarlos bien.**

Bajar las velas de Binance, guardarlas en una base con la clave correcta,
detectar huecos, y bajar tambien el historico de funding. Y lo mas importante:
**verificar que nuestros indicadores dan los mismos numeros que TradingView.**

Hoy no lo sabemos. Los indicadores se portaron de Aurum y solo se comprobo que
el port no cambio nada, no que estuvieran bien. Si el RSI esta mal calculado,
todo lo que venga despues esta construido sobre arena.

Tambien entra aca la serie larga de oro desde fuente externa, que es con la que
se valida la regla del conservador, y la medicion del spread y el premio de PAXG
contra el oro spot.

Entrega: base de velas de cripto y PAXG, historico de funding, serie larga de
oro, y un archivo de tests con valores de referencia externa que resuelve la
deuda conocida de la siembra de los promedios exponenciales, el empate del ADX y
el warmup del Parabolic SAR.

### Fase 2 — Motor de backtest

**En criollo: el simulador definitivo, el mismo codigo que despues va a operar.**

El bucle que mira el reloj, pide los precios, evalua las reglas, decide, y manda
las ordenes. La clave es que **es un solo motor para las dos cosas.** Para
backtest se le enchufa un reloj historico y un mercado simulado; para operar en
vivo (Fase 6), el reloj real y Binance. Mismo libro contable, mismo riesgo,
misma decision. Si el backtest y el vivo corrieran codigo distinto, no habria
forma de saber si el backtest describe la realidad.

Esta fase construye, sin tocar el exchange:

- **El mercado simulado** ("venue"): sabe cuanto cuesta operar en spot y en
  perpetuo, los minimos y los pasos de cada instrumento, y rechaza lo imposible
  (por ejemplo, ir en corto en spot). La estrategia **no sabe donde corre**.
- **El libro contable en memoria**: cada compra, venta, comision y pago de
  funding, en `Decimal`, con la cuenta que **tiene que cerrar exacta**
  (capital inicial mas ganancias menos comisiones menos funding igual al
  capital actual).
- **El loop**, con todo lo que pide el research: salidas combinadas (stop, take
  profit, señal y stops que suben), apalancamiento con liquidacion, varias
  posiciones a la vez, carteras con reserva de liquidez, aportes periodicos, y
  resultados por año y por regimen de mercado.

Corrige una cosa del backtest semilla: hoy entra al cierre de la vela que
dispara la señal, y eso asume latencia cero. **Entrar a la apertura de la
siguiente, no al cierre de la que dispara.**

Gates: `ledger-auditor`, `design-reviewer` y `mutation-tester`.

### Fase 3 — Research

**En criollo: descubrir que operar.**

Con el motor construido, falta saber que estrategia poner adentro.
Esta fase es probar reglas en serio, con todas las trampas estadisticas tapadas:

- Barrer parametros para verificar que el resultado sea una **meseta** y no un
  pico. Si funciona con lookback 50 y se cae con 55, no hay edge, hubo suerte.
- Probar la regla sobre 15 o 20 instrumentos que **no vamos a operar**. Si la
  misma regla con los mismos parametros funciona en petroleo, cobre, indices y
  bonos, captura algo estructural. Si solo funciona en oro, aprendio la historia
  del oro.
- Apartar los ultimos tres anios y **mirarlos una sola vez**, al final. Si
  fallan, la estrategia se cayo. No se reintenta con otros parametros: eso quema
  esos tres anios para siempre.
- Compararse contra no hacer nada: mitad Bitcoin, mitad oro, rebalanceado cada
  trimestre. Si no le gana ajustado por riesgo, el sistema es un hobby caro.

Antes corria en paralelo al canario; desde el 2026-10-09 va antes, y **su
resultado decide si se construyen las Fases 4 a 6**.

Gate: `strategy-validator`.

---

### Fase 4 — Conexion a Binance

**En criollo: enchufar el sistema a Binance de verdad.** Solo si el research
encontro algo que gane plata.

Un "venue" es un lugar donde se opera: Binance spot y perpetuos de cripto.
Cada uno tiene comisiones distintas, minimos distintos, reglas distintas y
costos distintos. El spot no paga funding; el perpetuo si.

El mercado simulado ya existe desde la Fase 2. Esta fase suma la version real:
una capa que traduce "comprá esto" a lo que cada mercado
entiende, y que sabe cuanto cuesta operar en cada uno. La estrategia **no sabe
donde corre**: declara lo que necesita y el sistema rechaza las combinaciones
imposibles, como querer ir en corto en spot.

Entrega: el adaptador de Binance detras de la misma interfaz del simulado, con
claves, ordenes que no se duplican en un reintento, limites de pedidos y testnet.

Gate: `security-reviewer`.

### Fase 5 — Ledger para operar

**En criollo: la contabilidad, lista para plata real.** El libro en memoria ya
existe desde la Fase 2; esta fase lo guarda en disco, lo reconstruye si el
programa se cae y lo compara contra Binance.

El libro que anota cada peso que entra y sale: cada compra, cada venta, cada
comision, cada pago de funding. Y que **tiene que cerrar exacto**, no
aproximado.

La cuenta es: capital inicial mas ganancias menos comisiones menos funding tiene
que dar igual al capital actual. Si da 0,02 de diferencia, el ledger no esta
"casi bien", esta roto y el error todavia es chico. Despues se acumula hasta que
la comparacion contra Binance no cierra y hay que frenar todo para entender por
que.

Ademas se compara contra el exchange despues de cada ciclo. **Binance es la
fuente de verdad, no nuestra memoria.** Si hay diferencia mas alla de la
tolerancia, el sistema se frena solo.

Gate: `ledger-auditor`.

### Fase 6 — Vivo y canario

**En criollo: prenderlo con plata de verdad, pero poquita.**

Conectarlo a Binance real y dejarlo correr con USD 100 durante seis semanas.
Con bot de Telegram para ver como va y para poder frenarlo desde el telefono.

El canario esta explicado abajo en detalle.

Gate: `security-reviewer` y `ledger-auditor`.

## 5. Que es el canario

El nombre viene de las minas de carbon. Los mineros bajaban con un canario en
una jaula: si el canario se moria, habia gas y habia que salir. Un aviso chico y
barato antes de que el problema te cueste caro.

Aca es lo mismo: **USD 100 reales, seis semanas, para que si algo esta roto se
rompa con 100 dolares y no con 3.000.**

**Que valida:** que las ordenes salen de verdad, que el ledger cierra contra
Binance, que la reconciliacion da cero, que el sistema se levanta solo si se
cae, y que lo que hace en vivo se parece a lo que el backtest dijo que iba a
hacer.

**Que NO valida:** si la estrategia gana plata. En seis semanas con USD 100 no
hay muestra suficiente, y los minimos de orden hacen que el sizing y los fills
no sean representativos. **Son dos validaciones distintas y no se confunden.**
Que el canario termine en verde no dice nada sobre el edge; que termine en rojo,
tampoco.

**Criterios para aprobarlo**, todos obligatorios:

| Criterio | Umbral |
|---|---|
| Semanas sin intervencion manual | 6 |
| Divergencias de reconciliacion | 0 |
| Excepciones no manejadas | 0 |
| Recuperacion tras matar el proceso | Verificada |
| Tracking error contra el backtest | Dentro de tolerancia |

El ultimo es el interesante: se corre el backtest sobre **los mismos datos que
vio el live** y se comparan las dos secuencias de decisiones. Si el live entro
donde el backtest no, o salio a otro precio, ahi aparece la diferencia entre el
modelo y la realidad. Es la unica forma de saber si el backtest sirve para algo.

El plan original lo corria en paralelo al research: el canario son seis semanas
de **calendario** que pasan igual trabajes o no, y el research es **trabajo**.
Desde el 2026-10-09 va despues (Fase 6): si el research no encuentra nada que
gane plata, no hay estrategia que justifique construir la conexion a Binance.
El costo es que, si el research da bien, esas seis semanas se suman al final.

---

## 6. Decisiones cerradas

Cambiarlas requiere justificacion escrita.

### Datos

- **Timeframe base: 1 minuto.** Todo lo mayor se resamplea hacia arriba. Una
  sola fuente de verdad y el manejo de huecos se hace una vez.
- **El costo de resamplear es despreciable** porque se hace una vez por corrida,
  no una por combinacion de parametros.
- **Spot y perpetuo se almacenan por separado.** Son instrumentos distintos con
  precios distintos, y esa diferencia es lo que genera el funding.
- **Por debajo de 1 minuto las velas son la abstraccion equivocada.**
- **Datos tick a tick: diferidos, no cancelados.** A ordenes de USD 100 a 200
  sos microscopico respecto de la profundidad del nivel, asi que la vela de 1m
  alcanza para saber si un limite se habria llenado. **Disparador para
  bajarlos:** si el research muestra que lo que funciona son movimientos por
  debajo del piso de 0,8%.
- **Funding: se almacena con los timestamps reales de la API**, leyendo el
  intervalo por simbolo. Puede ser de 8, 4 o 1 hora segun el momento.
- **SQLite para estado y velas. Parquet para datos en bruto de alto volumen**,
  si alguna vez entran los tick a tick.

### Ejecucion

- **Decision sobre velas cerradas, en backtest y en vivo.** Si el live reacciona
  intra-minuto, el backtest no lo puede reproducir.
- **Entrada a la apertura de la vela siguiente**, no al cierre de la que dispara.
- **Entrada taker, stop loss taker, take profit maker.** La entrada y el stop
  tienen urgencia que justifica cruzar el spread; el take profit no.
- **Fill parcial: se acepta y se complementa.** Modelado tambien en el backtest,
  porque cambia el precio de entrada promedio.
- **En vivo, stop loss y take profit son ordenes reales en reposo en el
  exchange**, no chequeos por software. Se ejecutan aunque el proceso se muera.
- **Eleccion de venue por tiempo de tenencia.** El cruce esta en unos 4 dias.

### Estrategia

- **DCA es un eje, no un modo.** Si conviene DCA o stop loss lo decide el
  research corriendo las dos variantes sobre los mismos datos.
- **DCA va con tope duro de escalones, capital de la escalera completa reservado
  desde el primer escalon, y un stop catastrofico debajo del ultimo.** No son
  excluyentes.
- **El apalancamiento no crea edge.** Multiplica el movimiento y la comision por
  el mismo factor. Lo que multiplica de verdad es el drawdown.
- **Un solo representante de beta cripto por señal.**

---

## 7. Decisiones abiertas

| Decision | Quien | Bloquea |
|---|---|---|
| Spread y premio de PAXG contra oro spot, y USDT contra USDC | Diseño Fase 1 | Oro del conservador |
| Fuente de historia larga de oro para validar | Diseño Fase 1 | Validacion del conservador |
| Herramienta de referencia externa para indicadores | Diseño Fase 1 | Fase 1 |
| Tolerancia numerica de reconciliacion por activo | Diseño Fase 5 | Fase 5 |
| Cuantizacion del ledger | Diseño Fase 2 (DM1) | Fase 2 |
| Estrategia concreta del sleeve agresivo | Research | Fase 3 |
| Proveedor final de VPS y contratacion | Santi | Fase 6 |

## 8. El riesgo que ningun backtest modela

El costo caracteristico del trend following son los tramos planos: uno a tres
anios sin ir a ningun lado mientras comprar y mantener funciona perfecto. Ahi
muere la mayoria de estos proyectos, y no muere por un bug.

Antes de desplegar: buscar en el backtest el peor tramo plano de la serie y
decidir honestamente si se banca. Si la respuesta es no, la estrategia no sirve
por mas buen Sharpe que tenga.
