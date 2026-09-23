# Roadmap y escalas del proyecto

Documento vivo. Define **las escalas** (cuanto capital, cuantos instrumentos,
cuanto drawdown, donde corre) y **el orden de construccion**. El detalle de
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
serio. Un testnet con USD 100.000 no prueba nada del sistema real.

**Reparto entre sleeves: 75% conservador, 25% agresivo.** Es el reparto que
propusiste y tiene fundamento: el sleeve conservador es el unico con base de
evidencia larga, decadas de trend following fuera de muestra sobre commodities.
El agresivo todavia no tiene estrategia definida. Se pesa hacia donde hay mas
evidencia, no hacia donde hay mas expectativa.

### Sizing

**El tamano de posicion es una fraccion del equity del sleeve, nunca un monto
fijo en dolares.** Un monto fijo deja de tener sentido apenas el equity cambia y
no escala cuando subis capital.

La forma concreta es sizing por riesgo: la posicion se calcula para que la
distancia hasta el stop loss represente un porcentaje fijo del equity del
sleeve. Con 1% de riesgo por operacion y un stop a 5%, la posicion es 20% del
sleeve. Asi el tamano se adapta solo a la volatilidad del instrumento.

Con DCA, **la posicion es la escalera completa, no el primer escalon.** Si son
cuatro escalones de USD 50, la posicion es de 200 y ese capital queda reservado
desde el primer escalon.

### Una tension que hay que nombrar

A USD 100 o 300 por sleeve, **los minimos de orden de Binance impiden sizear
correctamente.** Si el minimo de BTCUSDT perpetuo es 0,001 BTC, a precios
actuales eso es alrededor de USD 100 de nocional, o sea la sleeve agresiva
entera en una sola posicion.

Consecuencia: el canario valida plomeria, no economia. No hay muestra
suficiente y los minimos hacen que el sizing y los fills no sean
representativos. Son dos validaciones distintas y no se confunden.

**Pendiente de verificar antes de fijar los montos:** cantidad minima y nocional
minimo por instrumento. Va en el prompt de investigacion del universo.

### Drawdown

Rango declarado: 15% a 40%. **Falta el numero unico.**

Tiene que ser uno solo y escrito antes de operar, porque durante el drawdown es
imposible distinguir "esto es normal para el sistema" de "el edge se murio". Si
el numero se decide durante la caida, se decide con miedo.

Regla de diseño: **el drawdown en vivo suele ser alrededor de 1,5 veces el del
backtest**, porque la estrategia se eligio sobre esos datos.

| Tolerancia en vivo | Objetivo de diseño en backtest |
|---|---|
| 15% | 10% |
| 25% | 17% |
| 40% | 27% |

Que controla este numero: el apalancamiento maximo y el sizing. El
apalancamiento multiplica el drawdown por el mismo factor, asi que si la
estrategia sin apalancar tiene 5% de drawdown y tolerás 25%, el apalancamiento
maximo es 5.

**Recomendacion: 25%.** Es el medio de tu rango. 15% es muy restrictivo para
trend following, cuya distribucion de retornos tiene colas largas por diseño.
40% es tolerable en abstracto pero muy pocos lo aguantan cuando pasa.

### Universo de instrumentos

**Pendiente de investigacion.** Ver `docs/research/PROMPT_UNIVERSO.md`.

Decidido de antemano: cripto mas metales via perpetuos de TradFi de Binance.
PAXG descartado a favor de XAUUSDT. Equities y trading por noticias fuera de
alcance.

Sale de ahi: universo final, profundidad de historia por instrumento, minimos de
orden, estructura de correlacion, set de validacion cruzada de 15 a 20
instrumentos que no se operan, y tratamiento de las velas sinteticas de fin de
semana.

### Donde corre

**Pendiente de investigacion.** Ver `docs/research/PROMPT_HOSTING.md`.

Restriccion dura ya conocida: **hace falta IP publica de salida fija**, porque
la API key va con whitelist de IP. Eso descarta la mayoria de los tiers gratuitos
con IP dinamica.

Restriccion economica: a USD 2.000 de capital, un VPS de USD 4 por mes es 2,4%
anual, mas que las comisiones. Es el costo fijo mas grande del proyecto.

---

## 2. Decisiones cerradas

Cerradas en diseño. Cambiarlas requiere justificacion escrita.

### Datos

- **Timeframe base: 1 minuto.** Todo lo de granularidad mayor se resamplea hacia
  arriba. Una sola fuente de verdad, imposible que el 1h guardado y el 4h
  guardado queden inconsistentes, y el manejo de huecos se hace una sola vez.
- **El costo de resamplear es despreciable** porque se hace una vez por corrida,
  no una por combinacion de parametros. Las velas no cambian entre
  combinaciones; los indicadores si, y eso ya se recalcula.
- **Spot y perpetuo se almacenan por separado.** Son instrumentos distintos con
  precios distintos, y esa diferencia es justamente lo que genera el funding. La
  clave incluye el venue. Aurum no lo hacia y las velas se pisaban.
- **Por debajo de 1 minuto las velas son la abstraccion equivocada.** A esa
  resolucion se trabaja con operaciones, no con barras.
- **Datos tick a tick (aggTrades): diferidos, no cancelados.** A ordenes de USD
  100 a 200 sos microscopico respecto de la profundidad del nivel, asi que la
  posicion en la cola es irrelevante y la vela de 1m alcanza para saber si un
  limite se habria llenado. **Disparador para bajarlos:** si el research muestra
  que lo que funciona son movimientos por debajo del piso de 0,8%, donde el
  spread pasa a ser del 10 al 25% del movimiento.
- **Funding: se baja y se almacena**, con los timestamps reales que devuelve la
  API. El intervalo no siempre es de 8 horas: hay pares con funding cada 4 horas
  y Binance puede cambiarlo en episodios de volatilidad. Generarlos asumiendo
  tres por dia hace que se cuente de menos justo cuando mas importa.
- **Almacenamiento: SQLite para estado y para velas. Parquet para datos en bruto
  de alto volumen**, si alguna vez entran los aggTrades. Meter mil millones de
  filas en SQLite es pelearse con la herramienta.

### Ejecucion

- **Decision sobre velas cerradas, en backtest y en vivo.** Si el live reacciona
  intra-minuto, el backtest no lo puede reproducir y el gate de tracking error
  deja de existir.
- **Entrada a la apertura de la vela siguiente, no al cierre de la que dispara.**
  La vela cierra, el sistema evalua, la orden sale unos cientos de milisegundos
  despues, y para entonces el precio es aproximadamente la apertura de la
  siguiente. Entrar al cierre de la vela que dispara asume latencia cero y es
  sistematicamente optimista. **Corrige el comportamiento actual de
  `backtest/simple.py`.**
- **Politica de orden: entrada taker, stop loss taker, take profit maker.** La
  entrada y el stop tienen urgencia que justifica cruzar el spread. El take
  profit no: el precio objetivo ya se conoce. Con 50% de acierto eso baja el
  round trip promedio de 0,08% a 0,06%.
- **Fill parcial: se acepta y se complementa.** Si pasa un tiempo sin completar,
  se evalua lo ejecutado y se emite una orden nueva por el resto. No cuesta fees
  extra porque Binance cobra sobre cantidad ejecutada, no por orden. **Tiene que
  estar modelado en el backtest tambien**, porque cambia el precio de entrada
  promedio.
- **En vivo, stop loss y take profit son ordenes reales en reposo en el
  exchange**, no chequeos por software. Se ejecutan aunque el proceso se muera.
  En backtest se simulan contra el rango de la vela, con el stop ganando el
  empate.
- **Eleccion de venue por tiempo de tenencia.** Conservador long a spot,
  conservador short a perpetuo, agresivo a futuros. El punto de cruce esta en
  unos cuatro dias.

### Estrategia

- **DCA es un eje, no un modo.** `entry: single | dca` ya esta en el esquema.
  Si conviene DCA o stop loss depende del activo y **lo decide el research**,
  corriendo la misma estrategia con los dos valores sobre los mismos datos.
- **DCA sin tope es la forma clasica de fundir una cuenta.** Va con tope duro de
  escalones, capital de la escalera completa reservado desde el primer escalon,
  y un stop catastrofico debajo del ultimo escalon. DCA y stop loss no son
  excluyentes.
- **El drawdown se mide sobre la escalera completa**, no sobre el primer escalon.
- **El apalancamiento no crea edge.** Multiplica el movimiento y la comision por
  el mismo factor, asi que el hit rate de break-even no cambia. Lo que cambia es
  la velocidad a la que te enteras, y el drawdown, que se multiplica igual.

---

## 3. Fases

Cada fase se diseña antes de construirse. Los agentes revisan, no diseñan.

### Fase 1 — Datos

Store de velas con clave `(venue, symbol, timeframe, ts_ms)`, inserciones en
lote, deteccion de huecos, historico de funding con timestamps reales, marca de
vela sintetica para metales. Descarga desde los dumps de Binance Data Vision, no
paginando la API.

Ademas, y es lo que mas valor tiene: **verificacion de indicadores contra
referencia externa.** Archivo nuevo `test_indicator_reference.py` con valores de
TradingView, talib o pandas_ta. Resuelve la deuda conocida de la siembra de los
EWM, el empate de DM del ADX y el warmup del PSAR. Cuando discrepe con los
fixtures de paridad, gana la referencia externa.

Bloqueada por: resultado del prompt de universo.

### Fase 2 — Venue

Puerto de venue con un modelo de costos por cada uno: spot, perpetuo USDⓈ-M,
perpetuo de TradFi. `Decimal` desde el borde. La estrategia no sabe donde corre:
declara requisitos y el validador rechaza lo imposible.

Gate: `security-reviewer`.

### Fase 3 — Ledger

`Decimal`, journal de eventos append-only, invariante asertada, property tests
con hypothesis, reconciliacion contra el exchange con tolerancia por activo.

Gate: `ledger-auditor`.

### Fase 4 — TradingLoop

`TradingLoop(clock, venue)` mas `SimulatedVenue` basico. Backtest es reloj
historico mas venue simulado; live es reloj real mas venue de Binance. Mismo
ledger, mismo riesgo, misma decision.

Absorbe `backtest/simple.py`, corrigiendo la entrada a la apertura de la vela
siguiente. Sus tests actuales son la especificacion que el venue simulado tiene
que seguir cumpliendo.

Gate: `design-reviewer`.

### Fase 5 — Live y canario

Venue de Binance con `clientOrderId` deterministico, reconciliacion post ciclo,
recuperacion desde el exchange, halt, y bot de Telegram con `/status`, `/pnl`,
`/positions` y `/halt`.

**El canario arranca aca, en paralelo al research.** Seis semanas, USD 100
reales. Criterios de aprobacion: cero divergencias de reconciliacion, cero
excepciones no manejadas, recuperacion verificada tras matar el proceso, y
tracking error dentro de tolerancia contra el backtest corrido sobre los mismos
datos que vio el live.

Gate: `security-reviewer` y `ledger-auditor`.

Bloqueada por: resultado del prompt de hosting.

### Fase 6 — Research

Funding discreto en los timestamps reales, fills optimista y pesimista, sweep
que verifica mesetas, walk-forward anclado, holdout de tres anios mirado una sola
vez, Deflated Sharpe, benchmark pasivo, riesgo a nivel portfolio con la
estructura de correlacion.

Corre en paralelo al canario. Es donde se decide que se opera.

Gate: `strategy-validator`.

---

## 4. Decisiones abiertas

| Decision | Quien | Bloquea |
|---|---|---|
| Numero unico de tolerancia de drawdown | Santi | Sizing, apalancamiento |
| Universo de instrumentos y profundidad | Research | Fase 1 |
| Donde corre en produccion | Research | Fase 5 |
| Elegibilidad de perpetuos de TradFi desde Argentina | Research | Metales |
| Tolerancia numerica de reconciliacion por activo | Diseño Fase 3 | Fase 3 |
| Cuantizacion del ledger: `Decimal` con `quantize` o enteros en unidades minimas | Diseño Fase 3 | Fase 3 |
| Herramienta de referencia externa para indicadores | Diseño Fase 1 | Fase 1 |
| Estrategia concreta del sleeve agresivo | Research | Fase 6 |
| Procesamiento de volumenes grandes si entran los aggTrades | Diferido | Diferido |

---

## 5. El riesgo que ningun backtest modela

El costo caracteristico del trend following son los tramos planos: uno a tres
anios sin ir a ningun lado mientras comprar y mantener funciona perfecto. Ahi
muere la mayoria de estos proyectos, y no muere por un bug.

Antes de desplegar: buscar en el backtest el peor tramo plano de la serie y
decidir honestamente si se banca. Si la respuesta es no, la estrategia no sirve
por mas buen Sharpe que tenga.
