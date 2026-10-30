# Requerimientos por fase

Que tiene que entregar cada fase, bajo que restricciones, y como se sabe que
esta terminada.

**Esto no es el diseño.** Es el contrato de entrada al diseño. Cada fase se
diseña en detalle con `PLANTILLA_DISENO_FASE.md` antes de escribir codigo, y el
diseño resultante vive en `docs/fases/FASE_N_DISENO.md`.

El **por que** de cada decision esta en `ROADMAP.md`. Aca esta el **que**.

Convencion: los requerimientos se numeran `F<fase>.<n>` para poder referirlos
desde los tests y desde los reportes de los agentes.

> **Orden vigente desde el 2026-10-09 (decision de Santi).** Despues del
> exploratorio 1 (GO reducido, `research/RESULTADO_EXPLORATORIO.md`) se
> construye primero el **motor de backtest** para poder probar todas las
> variantes con el codigo que despues va a operar, y recien si el research
> muestra que algo gana plata se construye lo que toca el exchange. Las fases
> se renumeraron en ese orden:
>
> ```
> 1 Datos ──► 2 Motor de backtest ──► 3 Research ──► [si rinde] 4 Conexion a Binance ──► 5 Ledger para operar ──► 6 Vivo y canario
> ```
>
> **Los codigos de requisitos conservan su numeracion original**, por tema:
> son bloques, no fases. Asi no se rompe ninguna referencia de los diseños,
> los tests ni los reportes.
>
> | Bloque | Tema | Fase que lo construye |
> |---|---|---|
> | F1.x | Datos | Fase 1 (hecha) |
> | FM.x | Requisitos propios del motor (los pide el research) | Fase 2 |
> | F2.x | Venue | La parte simulada en la Fase 2; Binance real en la Fase 4 |
> | F3.x | Ledger | El libro en memoria en la Fase 2; persistencia y conciliacion en la Fase 5 |
> | F4.x | TradingLoop | Fase 2, entero salvo `WallClock` (Fase 6) |
> | F5.x | Vivo y canario | Fase 6 |
> | F6.x | Research | Fase 3 |
>
> El canario ya no corre en paralelo al research: va despues, y solo si hay
> algo que operar.

---

## Fase 1 — Datos

Todo lo que viene despues se apoya en esto. Si los precios o los indicadores
estan mal, las cinco fases siguientes construyen sobre arena.

### Entregables

| Modulo | Responsabilidad |
|---|---|
| `data/schema.py` | DDL y migraciones del store de mercado |
| `data/candles.py` | Alta y consulta de velas |
| `data/download.py` | Descarga desde los dumps de Binance Data Vision |
| `data/gaps.py` | Deteccion y reporte de huecos |
| `data/funding.py` | Historico de funding |
| `data/external.py` | Series externas: oro largo y set de validacion cruzada |
| `data/resample.py` | Agregacion del timeframe base hacia arriba |
| `tests/test_indicator_reference.py` | Valores de referencia externa |

### Requerimientos

- **F1.1** Clave de vela `(venue, symbol, timeframe, ts_ms)`. `ts_ms` es
  `INTEGER` de milisegundos UTC, no texto. Aurum usaba texto y ocupaba el doble
  sin zona horaria.
- **F1.2** Insercion en lote con `executemany` y una transaccion por lote.
  Insertar fila a fila fue lo que llevo la base de Aurum a 4,86 GB.
- **F1.3** Descarga desde los dumps mensuales y diarios de Binance Data Vision,
  no paginando la API. Verificar el checksum cuando el dump lo provee.
- **F1.4** Solo se almacena el **timeframe base de 1 minuto**. Los superiores se
  derivan por resampleo.
- **F1.5** El resampleo se verifica: el 1h derivado de velas de 1m tiene que
  coincidir con el 1h que publica Binance, sobre un tramo sin huecos. Es un test,
  no una suposicion.
- **F1.6** Deteccion de huecos: dada una serie, un timeframe y un rango, la
  funcion enumera los intervalos faltantes. Un hueco nunca se rellena
  silenciosamente por interpolacion.
- **F1.7** Funding almacenado con los **timestamps reales que devuelve la API**,
  y el intervalo leido por simbolo. El intervalo puede ser de 8, 4 o 1 hora y
  cambia en episodios de volatilidad. Nunca se generan asumiendo tres por dia.
- **F1.8** Serie larga de oro desde fuente externa, diaria, para validar la regla
  del conservador.
- **F1.9** Set de validacion cruzada: de 15 a 20 instrumentos que no se operan,
  diarios, desde fuentes gratuitas.
- **F1.10** **Verificacion de indicadores contra referencia externa.** Resuelve
  la deuda conocida de la siembra de los EWM, el empate de DM del ADX y el warmup
  del PSAR. Cuando discrepe con un fixture de paridad, **gana la referencia
  externa**: se corrige el codigo y se regenera el fixture.
- **F1.11** Medicion de PAXG: spread, premio o descuento contra el oro spot, y
  comparacion del par contra USDT frente al par contra USDC.
- **F1.12** Medicion del comportamiento de PAXG los fines de semana, cuando el
  mercado de oro subyacente esta cerrado y el arbitraje esta debilitado.

### Restricciones duras

1. **La vela en formacion nunca entra al store.** Solo velas cerradas. Aurum
   escribia la vela en curso con REPLACE y evaluaba sobre ella.
2. **El store no sabe nada de estrategias.** Es infraestructura: no importa
   `sr_aurum.config` ni `sr_aurum.rules`.
3. **Velas y estado no comparten archivo.** Aurum tenia el log de operaciones
   adentro de la base de velas de 4,86 GB.
4. Ninguna `.db` entra a git.

### Decisiones a tomar en el diseño

- Herramienta de referencia externa para indicadores.
- Fuente concreta de la serie larga de oro.
- Una base o varias, y como se particiona.
- Como se cachea el resampleo dentro de una corrida de sweep.
- Que se hace con un hueco: rechazar la corrida, acortar el rango, o marcarlo.

### Criterios de aceptacion

- Se descargan y almacenan los anios acordados de cada simbolo sin huecos no
  explicados, y los que haya quedan reportados.
- El 1h resampleado coincide con el de Binance en el tramo de control.
- Todos los indicadores quedan dentro de tolerancia contra la referencia
  externa, o la discrepancia esta documentada y el codigo corregido.
- La suite sigue verde, incluida la de invariancia por truncamiento.

### Fuera de alcance

Datos tick a tick, libro de ordenes, datos en vivo. Diferidos con disparador
escrito en `ROADMAP.md`.

### Gate

`design-reviewer` sobre la estructura del modulo de datos.

---

## Fase 2 — Motor de backtest (requisitos FM, mas parte de los bloques F2, F3 y F4)

El motor de backtest definitivo: el `TradingLoop` del bloque F4 con un venue
simulado y un libro contable en memoria, detras de las mismas interfaces que
despues usan Binance y el ledger persistente. Con el se hace el research. Nada
de esta fase habla con el exchange ni maneja claves.

### Que entra de cada fase

| De | Entra ahora | Se difiere (Fases 4, 5 y 6) |
|---|---|---|
| Bloque F2 (venue) | F2.1 (la interfaz completa, implementada por el venue simulado), F2.3, F2.4 (el borde es la vela: los precios del store son enteros exactos y pasan a `Decimal` sin `float`), F2.5, F2.6, F2.7 (sobre lo que devuelve el venue simulado) | F2.2 (`clientOrderId`; la interfaz ya lo lleva en la firma), F2.8, F2.9, F2.10, `binance_spot.py`, `binance_usdm.py` |
| Bloque F3 (ledger) | F3.1 y F3.3 en memoria (diario append-only como lista y estado como proyeccion), F3.2, F3.4, F3.5, F3.6 (la comision viene del fill simulado, con su activo), F3.7, F3.11, F3.12 | Persistencia del diario en SQLite, F3.8 a F3.10 (conciliacion contra el exchange, halt y recuperacion) |
| Bloque F4 (loop) | Todo, del lado de backtest: `HistoricalClock`, `SimulatedVenue`, F4.1 a F4.13 | `WallClock` (va con la Fase 6) |

### Requerimientos propios (los que pide el research)

Salen de la propuesta del exploratorio 2 (`research/PROPUESTA_EXPLORATORIO_2.md`,
v0.2) y de las correcciones de Santi del 2026-10-09. Se numeran `FM.<n>`.

- **FM.1 Salidas como catalogo** (F4.13), combinables: stop; take profit en
  porcentaje; señal del arbol; **"lo primero que llegue"** entre take profit y
  señal; **stop que sube al take profit** cuando el precio lo toca, y sigue
  esperando la señal; y **señal con ganancia → stop en ese precio** (con una
  distancia parametrizable debajo), esperando a ver si sigue subiendo. Cada una
  con su espejo en corto.
- **FM.2 Apalancamiento con liquidacion** (F4.8): nocional, margen, comision y
  funding sobre el nocional, precio de liquidacion aproximado del perpetuo
  USD-M con margen de mantenimiento, y la regla de distancia a liquidacion del
  roadmap. El stop se puede expresar sobre el precio o sobre el margen (a `L`
  veces, `s` sobre el margen es `s / L` sobre el precio: la convencion de
  Santi, A10 del exploratorio 1).
- **FM.3 Varias posiciones e instrumentos a la vez** en una cuenta, con el tope
  de exposicion de F4.6.
- **FM.4 Estrategias de cartera:** una estrategia puede pedir **pesos
  objetivo** (por ejemplo 40% BTC, 40% oro, 20% caja) en vez de señales de
  entrada y salida, y el loop los traduce a ordenes. Rebalanceo por calendario
  y **reserva de liquidez** que se gasta por reglas (caida desde el maximo,
  señal fuerte, goteo, recuperacion) y se repone al rebalancear.
- **FM.5 Aportes:** monto inicial mas depositos periodicos programados, como
  eventos de deposito del libro (F3.2). Retorno y caida se miden por unidad de
  cartera (valor cuota), no sobre el saldo, que sube con cada aporte.
- **FM.6 Spot y perpetuo** como dos tipos de venue simulado: spot sin funding,
  sin corto y sin apalancamiento; perpetuo con funding real (F4.9).
- **FM.7 Dinero en `Decimal`, cuantizado por activo:** cada activo con su
  precision (la cantidad de BTC no se redondea como un saldo en USDT; los pasos
  salen de las specs del instrumento, F2.5). Indicadores, señales y metricas
  que no son dinero (Sharpe, porcentajes) siguen en `float`. Es la invariante 2
  sin excepcion: el motor semilla la exceptuaba, este no.
- **FM.8 Equity mark-to-market por vela** (F4.12) y resultados partidos **por
  periodo** (por año) y **por regimen de mercado**, para que un solo tramo
  excepcional no domine el resultado (el trade del oro de 1976 a 1980 del
  exploratorio 1).
- **FM.9 Datos solo por el sello del holdout:** en research el motor carga velas
  y funding solo con `research/holdout.py`.
- **FM.10 Velocidad medida:** una corrida de 5 años en velas de 1h tiene un
  tiempo objetivo que fija el diseño, y miles de corridas se reparten entre
  procesos sin estado global. Las opciones del bloque F6 ("Rendimiento", en la Fase 3) valen
  aca.

### Restricciones duras

1. Las del bloque F4, enteras: cero duplicacion de decision entre backtest y
   vivo, sin ramas por modo adentro del loop, el loop no conoce el venue ni el
   reloj concretos.
2. Ningun `float` en caja, posiciones, comisiones, funding ni PnL.
3. **Las interfaces de venue y de libro son las definitivas.** Binance (Fase 4) y el
   ledger persistente (Fase 5) se enchufan despues sin tocar el loop.
4. `backtest/simple.py`, `backtest/position.py` y `backtest/metrics.py` no se
   borran: son la referencia contra la que se comprueba el motor (criterios de
   aceptacion).

### Decisiones a tomar en el diseño

Las del bloque F4, mas:

- Politica de cuantizacion (decision abierta de `CLAUDE.md`, seccion 10):
  `Decimal` con `quantize` a la precision de cada activo, o enteros en unidades
  minimas. Medicion de referencia del PM (2026-10-09, 100.000 operaciones):
  `Decimal` cuantizado cierra la invariante exacta a 5,6 veces el tiempo de
  `float`, enteros a 1,8 veces; `float` y `float` redondeado no la cierran.
- De donde salen las specs historicas de cada instrumento (pasos de cantidad y
  precio, nocional minimo, margen de mantenimiento): `exchangeInfo` publico de
  hoy, o una tabla versionada con fechas si cambiaron.
- Como se expresa una estrategia de cartera en la config YAML junto a las de
  señales.
- Como conviven el sizing por riesgo (F4.4) y la exposicion fija del
  exploratorio 1.
- **Referencias externas** (nota del 2026-10-10, pedida por Santi): antes de
  aprobar el diseño, mirar `research/REPOS_EXTERNOS.md`, "Fase 2". El recorrido
  de la vela de NautilusTrader se compara contra el orden de sucesos y el fill
  pesimista del diseño, y la idea de `recursive-analysis` de freqtrade cierra
  la deuda del warmup del PSAR lento.

### Criterios de aceptacion

- **Reproduce el exploratorio 1:** con la configuracion equivalente (1x, sin
  take profit, costos del exploratorio), el motor da la misma lista de trades
  que `backtest/simple.py` en las corridas del registro, salvo diferencias
  declaradas y explicadas una por una (cuantizacion, nocional minimo).
- La invariante del libro se asierta despues de cada evento y se cumple al
  final de todo backtest; property tests con hypothesis sobre el libro.
- Fill optimista y pesimista corren y dan resultados distintos (F4.10).
- La cartera de pesos fijos 50/50 da lo mismo que
  `research/benchmarks.rebalanced_portfolio`, salvo cuantizacion.
- Guard de look-ahead: ninguna decision cambia al agregar velas posteriores.
- El tiempo de una corrida cumple el objetivo del diseño.

### Gate

`design-reviewer` (duplicacion entre backtest y vivo, catalogos), y
`ledger-auditor` sobre el libro contable y todo lo que calcula cantidades,
precios y balances. `mutation-tester` despues de los pasos del libro y de las
salidas.

---

## Bloque F4 — TradingLoop (entra entero en la Fase 2, salvo `WallClock`)

Un solo motor para backtest y para vivo. Si esta fase sale mal, el gate de
tracking error deja de significar algo.

### Entregables

| Modulo | Responsabilidad |
|---|---|
| `engine/clock.py` | `HistoricalClock` y `WallClock` |
| `engine/loop.py` | `TradingLoop(clock, venue, ledger, strategies)` |
| `engine/risk.py` | Sizing por riesgo, stops, topes de exposicion |
| `engine/axes.py` | Catalogos de direccion y de tipo de entrada |
| `engine/metrics.py` | El set de metricas de `ROADMAP.md` |
| `venue/simulated.py` | `SimulatedVenue` con modelo de costos |

### Requerimientos

- **F4.1** `TradingLoop(clock, venue, ledger, strategies)`. Backtest es reloj
  historico mas venue simulado; vivo es reloj real mas venue de Binance.
  **Sin ramas por modo adentro del loop.**
- **F4.2** Decision sobre velas cerradas, en los dos modos.
- **F4.3** **Entrada a la apertura de la vela siguiente**, no al cierre de la que
  dispara. Corrige el comportamiento optimista de `backtest/simple.py`.
- **F4.4** Sizing por riesgo: la posicion se calcula para que la distancia al
  stop represente un porcentaje fijo del equity del sleeve.
- **F4.5** Con DCA, la posicion es la **escalera completa**, con el capital
  reservado desde el primer escalon y un stop catastrofico debajo del ultimo.
- **F4.6** Tope de exposicion agregada **sobre el bloque cripto entero**, no por
  simbolo. Cinco posiciones cripto abiertas no son cinco apuestas.
- **F4.7** Stop loss y take profit como **ordenes en reposo**: reales en el
  exchange en vivo, simuladas contra el rango de la vela en backtest. El stop
  gana el empate dentro de la misma vela.
- **F4.8** Apalancamiento derivado del sizing, nunca al reves, y respetando la
  regla de distancia a liquidacion.
- **F4.9** `SimulatedVenue` aplica el mismo modelo de costos del bloque F2, con
  funding discreto en los timestamps reales.
- **F4.10** **Modos de fill optimista y pesimista.** Obligatorio correr los dos
  en el sleeve agresivo. Si el resultado se da vuelta, no es una estrategia, es
  un artefacto de ejecucion.
- **F4.11** Ejecucion parcial con complemento, modelada tambien en backtest
  porque cambia el precio de entrada promedio.
- **F4.12** Drawdown **mark-to-market por vela**, no sobre operaciones cerradas.
- **F4.13** Direccion y tipo de entrada como **catalogos polimorficos**, no como
  cadenas de `if`. Es el punto exacto donde largo y corto se bifurcan y no
  vuelven.

### Restricciones duras

1. **Cero duplicacion de logica de decision** entre backtest y vivo. Aurum tenia
   la condicion de trailing escrita cuatro veces, con una version distinta en el
   camino del vivo.
2. Los tests de comportamiento de `backtest/simple.py` siguen pasando, adaptados
   a la API nueva.
3. El loop no conoce el venue concreto ni el reloj concreto.

### Decisiones a tomar en el diseño

- Como se expresa un fill pesimista: cuantos ticks de penetracion.
- Como se modela el complemento tras un fill parcial.
- Donde vive la decision de sizing: en el loop, en riesgo, o en la estrategia.
- Como se ordenan varias estrategias que piden capital en el mismo tick.

### Criterios de aceptacion

- El mismo YAML produce el mismo arbol de decisiones en backtest y en el
  simulador de vivo sobre los mismos datos.
- Fill optimista y pesimista dan resultados distintos y los dos corren.
- La invariante del ledger se cumple al final de todo backtest.
- Un backtest con la estrategia de smoke test corre de punta a punta.

### Gate

`design-reviewer`, con foco en la duplicacion entre backtest y vivo.

---

## Fase 3 — Research (bloque F6)

Donde se decide que se opera. Va despues del motor (Fase 2) y antes de todo lo
que toca Binance: su resultado decide si se construyen las Fases 4 a 6.

### Entregables

| Modulo | Responsabilidad |
|---|---|
| `research/sweep.py` | Barrido con analisis de vecindad |
| `research/plateau.py` | Deteccion de meseta contra pico |
| `research/walkforward.py` | Walk-forward anclado |
| `research/stats.py` | Deflated Sharpe y correccion por multiple testing |
| `research/crossval.py` | Validacion sobre instrumentos no operados |
| `research/benchmark.py` | Cartera pasiva de referencia |
| `research/holdout.py` | Registro auditable de uso del holdout |

### Requerimientos

- **F6.1** El sweep **reporta la vecindad del optimo, no el maximo**. Un
  resultado que se cae al mover un lookback de 50 a 55 es un accidente.
- **F6.2** Walk-forward anclado: la ventana de entrenamiento arranca siempre al
  principio de la serie y solo crece. La curva que se mira es la concatenacion de
  los tramos de evaluacion.
- **F6.3** **Holdout con registro auditable.** Cada vez que se mira queda
  asentado con fecha y con que configuracion. Si se miro y despues se
  reajustaron parametros, esta quemado y el sistema lo dice.
- **F6.4** Deflated Sharpe con el **N real** de configuraciones probadas, no con
  las que sobrevivieron.
- **F6.5** Validacion cruzada sobre los 15 a 20 instrumentos que no se operan,
  con los mismos parametros. La misma regla funcionando ahi es mucha mas
  evidencia que la mejor regla optimizada sobre un instrumento.
- **F6.6** Benchmark pasivo: mitad Bitcoin, mitad oro, rebalanceado cada
  trimestre.
- **F6.7** Fills optimista y pesimista obligatorios en el sleeve agresivo.
- **F6.8** El set completo de metricas de `ROADMAP.md`, con **tasa de acierto y
  ratio de pago siempre juntas**, mas racha maxima de perdidas y tramo plano mas
  largo.
- **F6.9** Comparacion de `entry: single` contra `entry: dca` sobre los mismos
  datos, por instrumento. Es como se decide si al oro le conviene DCA y a
  Bitcoin el stop.

### Restricciones duras

1. El holdout se mira una sola vez y queda registrado.
2. Ningun resultado se acepta sin pasar por `strategy-validator`.
3. Ningun parametro se elige por el maximo de una metrica sin mirar la vecindad.

### Decisiones a tomar en el diseño

- Que define una meseta en terminos operativos: cuanta caida se tolera a cuanta
  distancia del optimo.
- Tamano del tramo de evaluacion del walk-forward.
- Como se paraleliza el sweep sin globals de proceso.
- Umbral de aceptacion del Deflated Sharpe.
- **Rendimiento: CPU, compilar o GPU** (nota del 2026-10-08, pedida por Santi
  para tenerla en cuenta). Hoy todo corre en CPU y alcanza: un backtest del
  exploratorio tarda del orden de un segundo y se reparten corridas entre
  procesos. Medido sobre una corrida (4h, 5.800 velas, 250 trades): cerca de
  tres cuartos del tiempo se van en las metricas (la curva de equity se rearma
  muchas veces, sobre todo en el "CAGR al DD objetivo") y un cuarto en la
  simulacion; son miles de operaciones chicas de pandas, no cuentas grandes.
  Orden en que conviene buscar velocidad, si hace falta: (1) mas procesos;
  (2) no recalcular (reusar la curva de equity, numpy en lugar de pandas para
  piezas chicas); (3) compilar el recorrido vela por vela (por ejemplo con
  numba), sin escribir un segundo motor; (4) GPU. La GPU recien tiene sentido
  si los barridos pasan a cientos de miles de combinaciones evaluadas como
  operaciones sobre matrices, o si entra un modelo de aprendizaje automatico;
  la PC de Santi tiene una Radeon RX 6600 (AMD), y casi todas las librerias de
  GPU de Python piden NVIDIA. Un motor aparte para GPU chocaria con la
  invariante 6 (backtest y live comparten el codigo de decision).
- **Referencias externas** (nota del 2026-10-10, pedida por Santi):
  `research/REPOS_EXTERNOS.md`, "Fase 3". `arch` es candidata a dependencia
  para el test con precios inventados y la comparacion multiple; `pypbo` y
  `quantstats` sirven para contrastar el Deflated Sharpe y las metricas.

### Criterios de aceptacion

Los cinco gates de research: supera al benchmark pasivo en Sharpe y Calmar,
sobrevive el walk-forward anclado, el Deflated Sharpe sobrevive la correccion,
la superficie de parametros es plana, y el holdout es consistente con el resto.

### Gate

`strategy-validator`.

---

## Fase 4 — Conexion a Binance (bloque F2: venue)

La capa que habla con el exchange. Es donde entra el dinero al sistema y donde
`Decimal` reemplaza a `float`.

### Entregables

| Modulo | Responsabilidad |
|---|---|
| `venue/base.py` | La interfaz que todo venue cumple |
| `venue/instruments.py` | Specs por instrumento desde `exchangeInfo` |
| `venue/cost.py` | Modelo de costos por venue |
| `venue/binance_spot.py` | Implementacion spot |
| `venue/binance_usdm.py` | Implementacion perpetuos |
| `domain/money.py` | `Decimal`, cuantizacion, conversion desde el borde |

### Requerimientos

- **F2.1** La interfaz cubre como minimo: colocar orden, cancelar, consultar una
  orden, listar ordenes abiertas, listar posiciones, consultar balance y listar
  operaciones ejecutadas. Aurum tenia solo las cuatro primeras mitades y por eso
  no podia reconciliar.
- **F2.2** **`clientOrderId` deterministico en toda orden.** Un reintento tras
  timeout tiene que producir el mismo identificador para que el exchange lo
  rechace como duplicado en vez de abrir una segunda posicion.
- **F2.3** Modelo de costos por venue: maker, taker, si paga funding, nocional
  minimo, cantidad minima, paso de cantidad y paso de precio.
- **F2.4** **`Decimal` desde el borde.** Toda respuesta del exchange se convierte
  al entrar. Nada debajo de esta capa ve un `float`.
- **F2.5** Cuantizacion por instrumento segun `exchangeInfo`, con la direccion de
  redondeo declarada. Redondear hacia arriba una cantidad a vender puede intentar
  vender mas de lo que hay.
- **F2.6** El venue **rechaza antes de mandar** lo que el exchange va a rechazar:
  bajo el nocional minimo, mal cuantizado, simbolo inexistente.
- **F2.7** Validacion de respuestas. Un campo faltante falla ruidoso. Nunca un
  acceso con valor por defecto cero sobre un campo de dinero: convierte un error
  de parseo en un cero contable.
- **F2.8** Presupuesto de rate limit explicito, con el peso por endpoint.
- **F2.9** Reintento solo ante errores de red o de rate limit, nunca ante error
  del exchange, y **nunca sobre una escritura sin idempotencia**.
- **F2.10** Cambio entre testnet y mainnet explicito y visible. En Aurum estaba
  cableado en el codigo del scheduler.

### Restricciones duras

1. Ningun `float` debajo del borde.
2. La estrategia no conoce el venue. Declara lo que necesita y el validador de
   configuracion rechaza lo imposible.
3. Secretos desde el entorno. Ningun log imprime clave, firma ni URL firmada.
4. Ningun objeto de dominio arrastra credenciales. En Aurum el ledger guardaba
   el diccionario de la cuenta con la API key adentro.

### Decisiones a tomar en el diseño

- ccxt o cliente propio sobre httpx.
- Como se construye el `clientOrderId`: que lo hace deterministico ante un
  reintento y unico entre operaciones distintas.
- Politica de cuantizacion: `Decimal` con `quantize`, o enteros en unidades
  minimas.
- Donde vive el limitador de tasa y como se comparte.
- **Referencias externas** (nota del 2026-10-10, pedida por Santi):
  `research/REPOS_EXTERNOS.md`, "Fase 4". Suma una tercera opcion a "ccxt o
  cliente propio", el conector oficial de Binance, y hummingbot como lectura
  para el `clientOrderId` y el limitador.

### Criterios de aceptacion

- Contra testnet: colocar, consultar, cancelar y reconciliar una orden.
- Un reintento forzado con el mismo `clientOrderId` no duplica la orden.
- Property test de cuantizacion: ninguna cantidad cuantizada excede el saldo.
- Tests de respuestas malformadas: campo faltante, tipo inesperado, respuesta
  vacia.

### Gate

`security-reviewer`.

### Pendientes heredados de la Fase 1 (security-reviewer)

Diferidos a proposito por riesgo practico bajo en una descarga de datos
publicos. Detalle en `docs/reportes_agentes/security-reviewer/`.

- **A7 (v0.1).** Rate limit compartido: un ban 418 de Binance causado por un job
  de datos deja ciego al bot si comparten la IPv4 de la whitelist. Presupuesto
  de peso que respete `Retry-After`, o datos desde otra IP.
- **A9 (v0.1).** URI de SQLite armada interpolando la ruta
  (`persistence/engine.py`): usar `Path.as_uri()`.
- **A10 (v0.1).** TA-Lib instalado a mano, fuera del lock: tenerlo en cuenta en
  la maquina que tenga el `.env`.
- **A11 (v0.1).** `file_sha256` del CSV de Stooq se pisa en cada corrida: sin
  historial de procedencia.
- **A20 (v0.3/v0.4).** El deadline de descarga no cubre TLS, status, headers ni
  trailers. Todo proceso que corra desatendido nace con tope externo
  (`timeout` en el cron o `RuntimeMaxSec=` en systemd). Hasta entonces, las
  corridas manuales se cortan con Ctrl-C.
- **A23 (v0.4), cerrado con otra regla.** `testzip` abre todas las entradas
  del zip, y una entrada de directorio con bzip2/lzma descomprimia sin tope
  (solo camino sin `.CHECKSUM`). Proponia exigir una sola entrada, pero un zip
  real verificado (`PAXGUSDT-aggTrades-2021-12.zip`) trae el mismo CSV dos
  veces. Regla: `_csv_member` mira metodo (solo deflate o stored), cifrado y
  tope de tamaño en TODAS las entradas antes de abrir ninguna, y las
  entradas de directorio ya no se ignoran. Se acepta un solo CSV o varias
  copias identicas del CSV esperado (mismo nombre base, `file_size` y CRC);
  se lee la primera. Eso cierra el riesgo de entradas extra no deflate/stored.
- **A24 (v0.4), cerrado.** Una entrada cifrada salia como `RuntimeError` y
  cortaba todo el `sync`: `_csv_member` la rechaza con `DumpFormatError`.
- **A25 (v0.4).** El mensaje de rechazo de URL puede dejar ver parte de un
  password con `/`, `?` o `#`: mostrar solo el host.
- **Cuarentena A4.** El motivo de cuarentena se arma con texto crudo de la
  fila: armarlo con los enteros parseados, imprimir con `repr()` y poner tope
  de largo a `raw_row` (`CHECK (length(raw_row) <= 1024)`).
- **Cuarentena A5.** Tope de cuarentena por serie y mes, o alerta, ademas del
  tope por archivo.
- **Cuarentena A6.** Validar que `open_time` caiga dentro del periodo del
  archivo (dia o mes del `DumpRef`), para velas y cuarentena.
- **Mutacion R7v2 (v0.8).** Ningun test fija `filename` por separado en el
  `WHERE` del `UPDATE` de `_reverify`: sin el, dos archivos de una serie con
  los mismos bytes quedarian verificados al aparecer el `.CHECKSUM` de uno.
  Falta un caso con el mismo zip bajo dos nombres. Se cruza con A6: `sync`
  ingiere un zip cuyo nombre dice un dia y sus velas son de otro.

---

## Fase 5 — Ledger para operar (bloque F3)

El modulo con la barra mas alta del proyecto. La invariante es exacta, no
aproximada.

### Entregables

| Modulo | Responsabilidad |
|---|---|
| `ledger/events.py` | Tipos de evento |
| `ledger/journal.py` | Diario append-only |
| `ledger/book.py` | Proyeccion del estado desde el diario |
| `ledger/invariants.py` | La invariante, asertada |
| `ledger/reconcile.py` | Comparacion contra el exchange |
| `tests/test_ledger_properties.py` | Property tests con hypothesis |

### Requerimientos

- **F3.1** Diario **append-only**. Nada se edita ni se borra. Una correccion es
  un evento de ajuste, no una sobrescritura.
- **F3.2** Tipos de evento como minimo: deposito, retiro, apertura, cierre,
  ejecucion parcial, comision, funding, transferencia, liquidacion y ajuste.
- **F3.3** **El estado es una proyeccion del diario**, recomputable desde cero.
  Si el estado y el diario discrepan, gana el diario.
- **F3.4** **La invariante se asierta despues de cada evento**, no al final:
  `capital_inicial + PnL_realizado - fees - funding == capital_actual`.
- **F3.5** `Decimal` en todo, con cuantizacion por activo.
- **F3.6** **La comision se lee del fill real**, con su activo. Puede cobrarse en
  la moneda cotizada o en otra, y son asientos distintos. Un porcentaje asumido
  diverge de lo cobrado y esa diferencia va al error de reconciliacion.
- **F3.7** Funding como evento discreto en su timestamp real, con signo segun
  lado y tasa.
- **F3.8** `reconcile()` contra balances, posiciones, ordenes abiertas y
  operaciones del exchange, despues de cada ciclo.
- **F3.9** Divergencia fuera de tolerancia produce **halt**. La tolerancia es un
  numero declarado por activo, no cero absoluto: el polvo por redondeo del paso
  de cantidad es real.
- **F3.10** Recuperacion tras caida: el estado se reconstruye desde el diario
  mas el exchange. Nunca desde un archivo suelto.
- **F3.11** Trazabilidad fiscal: fecha, par, cantidad, precio, comision y activo
  de la comision en cada operacion.
- **F3.12** Property tests con hypothesis. Cualquier secuencia de ejecuciones
  parciales, cancelaciones, comisiones en distinto activo y reinicios tiene que
  cerrar. El generador incluye los casos feos: cantidad cero, ejecucion parcial
  de una parcial, comision mayor al resultado, reloj desordenado.

### Restricciones duras

1. Ningun `float`.
2. **Ningun clamp que esconda la invariante.** Nada de forzar un saldo negativo
   a cero. Eso convierte una inconsistencia detectable en un numero plausible y
   equivocado.
3. Ningun `except` que se trague un error de dinero. En Aurum la persistencia del
   ledger estaba envuelta en un `except` que ignoraba la excepcion.
4. Escrituras atomicas: transaccion, o archivo temporal mas renombrado.

### Decisiones a tomar en el diseño

- Tolerancia de reconciliacion por activo.
- Politica de cuantizacion, si no quedo cerrada en la Fase 2 (motor, DM1).
- Que hace exactamente el halt: cancela abiertas, cierra posiciones, o solo deja
  de operar y avisa.
- Cada cuanto se materializa una foto del estado para no reproyectar el diario
  entero.
- **Referencias externas** (nota del 2026-10-10, pedida por Santi):
  `research/REPOS_EXTERNOS.md`, "Fase 5" (beancount como lectura para el
  diario y las aserciones de saldo).

### Criterios de aceptacion

- Los property tests pasan con el generador completo.
- Matar el proceso a mitad de una secuencia y reconstruir da el mismo estado.
- Una divergencia inyectada dispara el halt.
- La invariante se verifica despues de cada evento en todos los tests.

### Gate

`ledger-auditor`. Es el gate mas estricto del proyecto.

---

## Fase 6 — Vivo y canario (bloque F5)

### Entregables

| Modulo | Responsabilidad |
|---|---|
| `live/runner.py` | El proceso que corre |
| `live/telegram.py` | Interfaz de control |
| `live/health.py` | Latido hacia el monitor externo |
| `live/halt.py` | Kill switch |
| `deploy/` | Unidad de systemd y notas de despliegue |
| `docs/RUNBOOK_CANARIO.md` | Que mirar, cada cuanto, y que hacer si pasa X |

### Requerimientos

- **F5.1** **Al arrancar, reconciliar contra el exchange ANTES del primer tick.**
  Aurum leia su estado de un JSON y nunca preguntaba al exchange.
- **F5.2** Recuperacion tras caida desde diario mas exchange.
- **F5.3** Kill switch alcanzable y testeado, disparado por divergencia de
  reconciliacion, excepcion no manejada, o drawdown sobre el limite. En Aurum el
  contador de errores se reseteaba en cada iteracion y el switch era inalcanzable.
- **F5.4** Telegram con `/status`, `/pnl`, `/positions` y `/halt`. El halt desde
  el telefono vale mas que cualquier tablero.
- **F5.5** Healthcheck **externo**: si el bot deja de reportar, salta la alerta.
  No puede depender de la maquina que se cayo.
- **F5.6** Servicio de systemd con reinicio automatico.
- **F5.7** Metricas operativas continuas: tasa de rechazo de ordenes por motivo,
  slippage realizado contra esperado, uptime, velas perdidas, reconexiones, y
  comisiones y funding como porcentaje del resultado bruto.
- **F5.8** Ningun log imprime secretos.
- **F5.9** Deteccion de velas perdidas y relleno al reconectar. Aurum solo
  refrescaba las ultimas diez y un hueco mayor quedaba invisible.

### Restricciones duras

1. Testnet y mainnet son cuentas separadas con ledgers separados.
2. El cambio a mainnet es explicito, nunca un valor por defecto.
3. API key sin retiros, con whitelist de IP. Es configuracion, no codigo.
4. Nada de reaccionar intra-minuto para decidir entradas.

### Decisiones a tomar en el diseño

- Que hace el halt exactamente.
- Cada cuanto late el healthcheck y cual es el umbral de alerta.
- Como se despliega una version nueva con posiciones abiertas. Posiblemente: no
  se despliega, se espera a estar plano.

### Criterios de aceptacion: el canario

| Criterio | Umbral |
|---|---|
| Semanas sin intervencion manual | 6 |
| Divergencias de reconciliacion | 0 |
| Excepciones no manejadas | 0 |
| Recuperacion tras matar el proceso | Verificada |
| Tracking error contra el backtest | Dentro de tolerancia |

El ultimo se mide corriendo el backtest **sobre los mismos datos que vio el
vivo** y comparando las dos secuencias de decisiones.

### Gate

`security-reviewer` y `ledger-auditor`.

---

## Dependencias entre fases

```
1 Datos ──► 2 Motor de backtest ──► 3 Research ──► [si rinde] 4 Conexion a Binance ──► 5 Ledger para operar ──► 6 Vivo y canario
```

Research necesita el motor completo porque sus resultados tienen que salir del
mismo codigo que va a operar. Desde el 2026-10-09 el canario va despues del
research y no en paralelo (decision de Santi): primero se averigua si hay algo
que gane plata, y recien entonces se construye lo que toca el exchange.

Orden anterior, para la historia (con la numeracion vieja: 2 Venue, 3 Ledger, 4 TradingLoop, 5 Live, 6 Research):

```
1 Datos ──┬──► 2 Venue ──► 3 Ledger ──► 4 TradingLoop ──┬──► 5 Live + canario
          │                                             │
          └─────────────────────────────────────────────┴──► 6 Research
```
