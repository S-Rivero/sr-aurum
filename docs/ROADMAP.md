# Roadmap y escalas del proyecto

Documento vivo. Define **las escalas** (cuanto capital, que instrumentos, cuanto
drawdown, donde corre) y **el orden de construccion**. El detalle de
implementacion de cada fase se escribe cuando le toca, no antes.

Estado: Fase 0 completa. Fase 1 en diseño.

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

### Sizing

**Fraccion del equity del sleeve, nunca un monto fijo en dolares.** Un monto
fijo deja de tener sentido apenas el equity cambia y no escala.

Sizing por riesgo: la posicion se calcula para que la distancia hasta el stop
represente un porcentaje fijo del equity del sleeve. Con 1% de riesgo y un stop
a 5%, la posicion es 20% del sleeve. Se adapta solo a la volatilidad del
instrumento.

Con DCA, **la posicion es la escalera completa, no el primer escalon.**

### Drawdown maximo: 25%

Decidido. Objetivo de diseño en backtest: **17%**.

El drawdown en vivo suele ser alrededor de 1,5 veces el del backtest, porque la
estrategia se eligio sobre esos datos. Diseñar contra 17% para tolerar 25%.

Que controla: el apalancamiento maximo y el sizing. El apalancamiento multiplica
el drawdown por el mismo factor, asi que si la estrategia sin apalancar tiene 5%
de drawdown, el apalancamiento maximo es 5.

Esta escrito antes de operar a proposito. Durante una caida es imposible
distinguir "esto es normal para el sistema" de "el edge se murio", y si el
numero se decide ahi, se decide con miedo.

### Universo

Definido por la investigacion. Detalle en `research/RESULTADO_UNIVERSO.md`.

| Instrumento | Donde se opera | Sleeve | Nota |
|---|---|---|---|
| BTC | **Spot** | Ambos | El perpetuo pide 100 USDT de nocional minimo: fuera de alcance con USD 100 |
| ETH | Spot y perpetuo | Ambos | Perpetuo desde 20 USDT, holgado |
| XAU (oro) | Perpetuo | Ambos | Minimo 5 USDT. **Acceso desde Argentina sin verificar** |
| XAG (plata) | Perpetuo | Ambos | Minimo 5 USDT. Mismo condicionamiento |
| SOL | Spot y perpetuo | Agresivo | Opcional. Cuenta como el mismo trade que BTC en el sizing |

**BTC, ETH y SOL son el mismo trade.** Correlacionan entre 0,85 y 0,99, y se
aprietan justo en el estres, que es cuando el sizing importa. Correr la misma
señal en los tres no diversifica: concentra apalancamiento sin que se vea. Se
elige **uno** como representante de beta cripto por señal.

La diversificacion real es **{BTC, oro}**, extendible a **{BTC, oro, plata}**
sabiendo que los dos metales correlacionan entre si.

Profundidad de historia por instrumento: BTC de 6 a 8 anios, ETH de 5 a 6, el
resto de cripto 3. No se usa el maximo disponible: los primeros meses de cada
serie tienen microestructura muy distinta a la actual y contaminan la
validacion.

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

Cuatro hallazgos que modifican decisiones ya tomadas.

### El funding puede pasar a cobrarse cada hora

Asumi 8 horas. **Es peor que eso.** El intervalo cambia a **cada hora** cuando
la tasa toca su tope, y vuelve a 4 horas recien despues de 16 periodos
tranquilos. En metales paso de 4 a 8 horas en enero de 2026.

O sea que en un episodio de estres, que es exactamente cuando un short de swing
esta ganando, el costo de carry se multiplica por ocho respecto del supuesto
normal. Refuerza la decision ya tomada: el intervalo se lee por simbolo desde la
API y cada evento se guarda con su timestamp real. **Nunca se generan asumiendo
tres por dia.**

### Las velas sinteticas de fin de semana dejaron de existir

Los perpetuos de metales pasaron de 24/7 a 24/5 el 15 de septiembre de 2026. No
operan de viernes 21:00 a domingo 21:00 UTC.

Simplifica la Fase 1: hacia adelante el fin de semana es un hueco, igual que en
cualquier futuro clasico. El problema queda acotado al historico de enero a
septiembre de 2026, donde si hay velas sinteticas y hay que marcarlas o
filtrarlas antes de calcular indicadores, para que las medias moviles no
arrastren precios artificiales.

### Los metales no se pueden validar con su propia serie

XAUUSDT arranca en enero de 2026. **Menos de un anio, con dos rupturas
estructurales.** No alcanza para validar nada.

Esto obliga a separar dos cosas que veniamos tratando juntas:

- **Donde se valida la regla:** oro spot diario, con decadas de historia, desde
  fuentes externas. Es donde el trend following tiene su registro largo.
- **Donde se ejecuta:** el perpetuo XAUUSDT, con su funding y su microestructura.

Es el enfoque correcto y es el que sostiene el principio de la validacion
cruzada: la regla tiene que funcionar por algo estructural, no por haber sido
ajustada a una serie. Pero **hay que declararlo**, y hay que modelar aparte el
costo de ejecucion del perpetuo, que en la serie de validacion no existe.

### Con USD 100 el perpetuo de BTC queda afuera

El nocional minimo del perpetuo BTCUSDT es 100 USDT desde noviembre de 2023. Con
una sleeve agresiva de USD 100, una posicion minima es la sleeve entera y no
queda margen para gestionar riesgo.

Consecuencia: **BTC se opera en spot** en las etapas chicas. El perpetuo de ETH,
con minimo de 20 USDT, si entra. Los metales, con minimo de 5 USDT, tambien.

Refuerza lo que ya sabiamos: **el canario valida plomeria, no economia.** A ese
tamaño los minimos impiden sizear bien.

---

## 3. Las fases, en criollo

Seis etapas. Cada una se diseña antes de construirse.

### Fase 1 — Datos

**En criollo: conseguir los precios historicos y guardarlos bien.**

Bajar las velas de Binance, guardarlas en una base con la clave correcta,
detectar huecos, y bajar tambien el historico de funding. Y lo mas importante:
**verificar que nuestros indicadores dan los mismos numeros que TradingView.**

Hoy no lo sabemos. Los indicadores se portaron de Aurum y solo se comprobo que
el port no cambio nada, no que estuvieran bien. Si el RSI esta mal calculado,
todo lo que venga despues esta construido sobre arena.

Entrega: base de velas, historico de funding, y un archivo de tests con valores
de referencia externa que resuelve la deuda conocida de la siembra de los
promedios exponenciales, el empate del ADX y el warmup del Parabolic SAR.

### Fase 2 — Venue

**En criollo: enchufar el sistema a los mercados.**

Un "venue" es un lugar donde se opera: Binance spot, perpetuos de cripto,
perpetuos de metales. Cada uno tiene comisiones distintas, minimos distintos,
reglas distintas y costos distintos.

Esta fase construye una capa que traduce "comprá esto" a lo que cada mercado
entiende, y que sabe cuanto cuesta operar en cada uno. La estrategia **no sabe
donde corre**: declara lo que necesita y el sistema rechaza las combinaciones
imposibles, como querer ir en corto en spot.

Entrega: el puerto de venue con su modelo de costos, y `Decimal` desde el borde.

Gate: `security-reviewer`.

### Fase 3 — Ledger

**En criollo: la contabilidad.**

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

### Fase 4 — TradingLoop

**En criollo: el motor.**

El bucle que mira el reloj, pide los precios, evalua las reglas, decide, y manda
las ordenes.

La clave es que **es un solo motor para las dos cosas.** Para backtest se le
enchufa un reloj historico y un mercado simulado; para operar en vivo, el reloj
real y Binance. Mismo ledger, mismo riesgo, misma decision.

Si el backtest y el live corrieran codigo distinto, no habria forma de saber si
el backtest describe la realidad. Con un solo motor, la comparacion es directa.

Absorbe el backtest semilla que ya existe, corrigiendo una cosa: hoy entra al
cierre de la vela que dispara la señal, y eso asume latencia cero. En la
realidad la vela cierra, el sistema evalua, la orden sale unos cientos de
milisegundos despues, y para entonces el precio es aproximadamente la apertura
de la vela siguiente. **Entrar a la apertura de la siguiente, no al cierre de la
que dispara.**

Gate: `design-reviewer`.

### Fase 5 — Live y canario

**En criollo: prenderlo con plata de verdad, pero poquita.**

Conectarlo a Binance real y dejarlo correr con USD 100 durante seis semanas.
Con bot de Telegram para ver como va y para poder frenarlo desde el telefono.

El canario esta explicado abajo en detalle.

Gate: `security-reviewer` y `ledger-auditor`.

### Fase 6 — Research

**En criollo: descubrir que operar.**

Hasta aca construimos la maquina pero no sabemos que estrategia poner adentro.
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

Corre **en paralelo al canario**, no despues.

Gate: `strategy-validator`.

---

## 4. Que es el canario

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

Por eso corre en paralelo al research: el canario son seis semanas de
**calendario** que pasan igual trabajes o no, y el research es **trabajo**. No
tiene sentido encadenarlos.

---

## 5. Decisiones cerradas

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

## 6. Decisiones abiertas

| Decision | Quien | Bloquea |
|---|---|---|
| Acceso a perpetuos de metales desde Argentina | Santi, verificando en su cuenta | Que oro y plata entren al universo |
| Fuente de historia larga de oro para validar | Diseño Fase 1 | Validacion del conservador |
| Herramienta de referencia externa para indicadores | Diseño Fase 1 | Fase 1 |
| Tolerancia numerica de reconciliacion por activo | Diseño Fase 3 | Fase 3 |
| Cuantizacion del ledger | Diseño Fase 3 | Fase 3 |
| Estrategia concreta del sleeve agresivo | Research | Fase 6 |
| Proveedor final de VPS y contratacion | Santi | Fase 5 |

**La primera es la mas urgente y la podes resolver vos en cinco minutos:**
entrar a tu cuenta de Binance con residencia argentina y ver si la pestaña de
TradFi esta activa y deja abrir posicion. Si esta bloqueada, oro y plata salen
del universo, la diversificacion real cae bastante, y hay que bajar el
apalancamiento objetivo en consecuencia.

---

## 7. El riesgo que ningun backtest modela

El costo caracteristico del trend following son los tramos planos: uno a tres
anios sin ir a ningun lado mientras comprar y mantener funciona perfecto. Ahi
muere la mayoria de estos proyectos, y no muere por un bug.

Antes de desplegar: buscar en el backtest el peor tramo plano de la serie y
decidir honestamente si se banca. Si la respuesta es no, la estrategia no sirve
por mas buen Sharpe que tenga.
