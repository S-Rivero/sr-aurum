# Fase 2 — Motor de backtest: diseño detallado

Estado: **diseño, sin aprobar.** Fecha: 2026-10-09.

Generado a partir de `docs/FASES.md` (seccion "Fase 2 — Motor de backtest", mas los
bloques de requisitos F2, F3 y F4 que la Fase 2 toma) con
`docs/PLANTILLA_DISENO_FASE.md`. Se aprueba antes de escribir codigo. Si al
implementar aparece algo que este documento no previo, se actualiza el
documento, no se improvisa en el codigo.

Este documento tiene que bastar solo: lo implementa alguien sin acceso a la
conversacion que lo produjo. Cada decision no obvia lleva la alternativa
descartada, y la seccion 10 lista los lugares donde un implementador se puede
equivocar sin que un test lo note.

Convenciones:

- `FM.x`, `F2.x`, `F3.x`, `F4.x` refieren a `docs/FASES.md`. `M1` a `M8`
  refieren a la semantica del motor semilla (`backtest/simple.py`, docstring,
  y `docs/research/EXPLORATORIO_DISENO.md`, seccion 2).
- **[VERIFICAR]** marca un hecho externo que no se pudo comprobar desde el
  repo (no hay `data/` en la maquina de diseño ni red). La seccion 11 los junta.
- **[SANTI]** marca una decision o un paso que depende de Santi. Donde hay una
  decision `[SANTI]`, el resto del diseño asume la recomendada y dice que
  cambia si elige otra.

Estado de partida: Fase 1 y exploratorio 1 cerrados, rama
`ccr-6dd30829-4t6d1r` en `d70adb1`, suite verde con 2055 tests. Mediciones de
este diseño (seccion 8.2) hechas con prototipos en una carpeta temporal, fuera
del repo.

---

## 1. RESUMEN

1. Existe el motor de backtest definitivo: el `TradingLoop` del bloque F4 con
   un reloj historico, un venue simulado (spot y perpetuo USD-M) y un libro
   contable en memoria, detras de las interfaces que despues usan Binance (Fase 4)
   y el ledger persistente (Fase 5).
2. El dinero es `Decimal` cuantizado por activo desde la vela entera del store
   hasta el libro, que lleva un diario append-only y asierta su invariante
   despues de cada evento.
3. Corre estrategias de señales con salidas combinables (stop, take profit,
   señal, stop que sube, trinquete), apalancamiento con liquidacion y varias
   posiciones, y estrategias de cartera con pesos objetivo, reserva de
   liquidez y aportes, medidas por valor cuota y partidas por año y por
   regimen.
4. Reproduce la lista de trades del exploratorio 1 y la cartera 50/50 del
   benchmark, y una corrida de 5 años de velas de 1h tarda menos de un
   segundo.
5. Nada habla con el exchange ni maneja claves: con este motor se hace el
   research (Fase 3), y solo si algo rinde se construye lo que toca Binance.

---

## 2. DECISIONES

Una por cada punto de "Decisiones a tomar en el diseño" de la Fase 2 (DM1 a
DM4) y del bloque F4 (D4.1 a D4.4), mas las que aparecieron al diseñar y no se
pueden dejar al implementador (D5 a D24). Las decisiones del bloque F3 que no
son la cuantizacion (tolerancia de reconciliacion, que hace el halt, cada
cuanto se materializa una foto) son de la Fase 5: aca el libro vive en memoria, no
se reconcilia contra nada y se reproyecta en milisegundos (seccion 9).

### DM1. Politica de cuantizacion `[SANTI]` (decision abierta de `CLAUDE.md`, seccion 10; F2.5, F3.5, FM.7)

Santi ya fijo que la precision es **por activo** (no es lo mismo 0,00002 BTC
que 0,00002 USDT). Lo que queda abierto es la representacion.

| Opcion | A favor | En contra |
|---|---|---|
| **A. `Decimal` con `quantize` a la precision de cada activo (saldos) y de cada instrumento (cantidad y precio)**, con la direccion de redondeo declarada por operacion | Se lee igual que lo que devuelve Binance (`"0.00100000"`); una persona que audita lo sigue sin tablas de escala. `exchangeInfo` trae los pasos como texto decimal y entran sin conversion. El contexto de `decimal` permite **atrapar `FloatOperation`**: un `float` que se cuela en una cuenta de dinero levanta excepcion en vez de redondear en silencio. Ese guard de la invariante 2 sale gratis. | Mas lento que enteros (medicion del PM: 5,6 veces `float` contra 1,8 veces de los enteros, sobre 100.000 operaciones de libro). |
| B. Enteros en unidades minimas por activo (satoshis de BTC, 1e-8 de USDT) | Mas rapido; exacto por construccion. | `cantidad x precio` mezcla dos escalas (paso de cantidad 1e-5 BTC por tick 1e-2 USDT da 1e-7) y hay que reescalar con redondeo a mano en cada producto y cada division: es reimplementar `Decimal` con mas superficie para bugs. Un entero suelto no dice en que escala esta; el error tipico (sumar satoshis con centavos) no lo atrapa ningun tipo. |
| C. `float` o `float` redondeado | Lo mas rapido. | No cierra la invariante exacta (medicion del PM). Descartada por la invariante 2. |
| D. `Decimal` sin cuantizar | Simple. | Binance cuantiza cada cantidad, comision y saldo; un libro sin cuantizar diverge de lo que la Fase 5 va a reconciliar. Descartada. |

**Lo que pesa la velocidad, medido** (seccion 8.2): un prototipo de loop vela a
vela con libro `Decimal` sobre 44.000 velas de 1h y unas 650 operaciones tarda
10 ms sin valuacion, 43 ms valuando la cuenta en `Decimal` en cada vela y 75 ms
asertando ademas la invariante en cada vela. El motor semilla, en `float`,
tarda 1,1 s en la misma corrida porque arma un `DataFrame` por trade. La
aritmetica de dinero es menos del 10% del tiempo de una corrida: el factor 5,6
se aplica a una parte chica.

**Recomendacion: A.** La representacion persistida (texto decimal o entero en
unidades minimas en SQLite) se decide en la Fase 5 y es sin perdida en los dos
sentidos, porque todo valor ya esta cuantizado.

Tabla de redondeo (vale con A y con B; la implementa `domain/money.py`, y cada
llamador nombra la regla, nunca el modo de `decimal`):

| Operacion | Redondeo | Por que |
|---|---|---|
| Cantidad de una orden, compra o venta | Hacia abajo, al `stepSize` del instrumento | Nunca mas de lo pedido ni del saldo (F2.5: redondear hacia arriba una venta puede intentar vender mas de lo que hay) |
| Monto en quote de una compra spot por monto (`quoteOrderQty`, D19) | Hacia abajo, a la precision del activo quote | Nunca gastar mas de lo disponible |
| Flujo de quote de un fill (`cantidad x precio`) | Exacto si entra en la precision del quote; si no (solo con specs neutrales, D24), lo que sale de la cuenta hacia arriba y lo que entra hacia abajo | Conservador |
| Comision | Hacia arriba, a la precision del activo de la comision **[VERIFICAR]** como redondea Binance | Un cargo nunca se subestima |
| Funding pagado / cobrado | Pagado hacia arriba, cobrado hacia abajo | Conservador |
| Nivel de stop | Hacia el lado adverso (mas lejos de la entrada), al `tickSize` | La perdida planificada nunca se subestima |
| Nivel de take profit | Mas lejos de la entrada, al `tickSize` | La ganancia nunca se sobreestima |
| Precio de liquidacion | Hacia la entrada, al `tickSize` | La liquidacion nunca se subestima |
| Precio de fill de mercado con slippage | Hacia el lado adverso, al `tickSize` | Conservador |
| Costo base asignado en una venta parcial | Mitad al par (`HALF_EVEN`) a la precision del quote; el resto queda en la base | La suma de las partes es exacta: la invariante no depende del modo |

**Si Santi elige B:** cambia solo el interior de `domain/money.py`. Todos los
contratos de este documento usan el alias `Amount` (hoy `= Decimal`) y las
funciones de `money`, nunca operadores de `decimal` directos sobre importes
ajenos; con B, `Amount` pasa a ser un tipo `(entero, escala)` con los mismos
metodos. El costo es un paso 1 de tamaño M en vez de S y perder el trap de
`FloatOperation` (habria que reemplazarlo por un chequeo de tipo en cada borde).

### DM2. De donde salen las specs de cada instrumento (F2.3, F2.5)

| Opcion | Por que no / por que si |
|---|---|
| `exchangeInfo` publico de hoy, consultado en cada corrida | Descartada. Mete red en el motor (la Fase 2 no habla con el exchange) y una corrida de hoy no se reproduce mañana. |
| `exchangeInfo` de hoy congelado, sin fechas | Descartada sola: el nocional minimo del perpetuo BTCUSDT paso a 100 USDT en noviembre de 2023 (`ROADMAP.md`, seccion 2); aplicar el de hoy a 2020 rechaza ordenes que entonces entraban. |
| **Tabla versionada con fechas, sembrada desde una foto de `exchangeInfo`** | **Elegida.** |

Como queda:

- `config/venue/snapshots/` guarda la respuesta cruda de
  `GET /api/v3/exchangeInfo` (spot) y `GET /fapi/v1/exchangeInfo` (USD-M) de un
  dia, filtrada a los simbolos del universo. La baja Santi con `curl` una vez
  **[SANTI]**; son datos publicos, sin secretos, y entran a git. El motor no
  tiene codigo de red.
- `config/venue/instruments.yaml` es la fuente de verdad: una fila por
  instrumento y tramo de vigencia (`valid_from`, `valid_to`), con `source`
  (`snapshot:<archivo>` o `manual:<url y fecha>`). La fila vigente de cada
  instrumento tiene que coincidir con la foto: lo verifica un test que parsea la
  foto con `venue.instruments.parse_exchange_info` (que ademas ejercita F2.7
  sobre una respuesta real).
- Los cambios historicos conocidos entran como filas con fecha y fuente; hoy el
  unico conocido es el nocional minimo del perpetuo BTCUSDT (5 → 100 USDT,
  noviembre de 2023, **[VERIFICAR]** fecha exacta y valor previo). Para el
  resto, la fila de la foto rige hacia atras, y **cada resultado lo declara**
  ("specs de 2026 aplicadas a 2019, salvo las filas con fecha"). Cada orden
  anota la version de spec que la valido.
- **Margen de mantenimiento (brackets).** No viene en `exchangeInfo`; el
  endpoint `GET /fapi/v1/leverageBracket` pide firma **[VERIFICAR]**. Se
  transcribe a mano de la pagina publica de Binance con fecha y URL
  **[SANTI] [VERIFICAR]**, en el mismo YAML.

### DM3. Como se expresa una estrategia de cartera en la config YAML (FM.4)

| Opcion | Por que no / por que si |
|---|---|
| Un solo `StrategySpec` con campos opcionales de pesos | Descartada. Dos formas en un modelo: el validador se llena de `if kind == ...`, y un campo de señales olvidado en una cartera se ignora en silencio. |
| Codigo Python por cartera | Descartada. No es config auditable (`CLAUDE.md`, seccion 2: el YAML es la fuente de verdad). |
| **Union discriminada por `kind`: `signal` (el `StrategySpec` de hoy, extendido) y `portfolio` (modelo nuevo)** | **Elegida.** Cada modelo con `extra="forbid"`. Un YAML sin `kind` es `signal`: los YAML y el pre-registro existentes no cambian. |

Las condiciones de una cartera (el filtro de la media de 200 de C6, los
disparadores de la reserva) se escriben **con el arbol de reglas existente**
(`RuleNode`), no con un mini-lenguaje nuevo: heredan validacion, warmup,
alineacion MTF y el guard de truncamiento. La caida desde el maximo de N dias
no existe como regla: se agrega un indicador (`drawdown_from_high`, paso 17,
con el procedimiento de `registrar-indicador`). Ejemplos en la seccion 4.6.

### DM4. Como conviven el sizing por riesgo (F4.4) y la exposicion fija del exploratorio 1

Un **catalogo de sizers** (`engine/risk.py`, F4.13), elegido en el YAML con
`sizing.kind`:

| `kind` | Que calcula | Apalancamiento | Para que |
|---|---|---|---|
| `fixed_fraction` | Margen = `fraction` x equity del sleeve; nocional = margen x `leverage` | Explicito en el YAML (eje de research, FM.2) | Reproducir el exploratorio 1 (`fraction: 1`, `leverage: 1`) y medir "cuanto apalancamiento aguanta" (2x, 3x, 5x) |
| `risk` | Nocional = `risk_pct` x equity del sleeve / distancia al stop (F4.4) | **Derivado** del nocional y del margen disponible, con tope `max_leverage` (F4.8) | Lo que se opera |
| `target_weight` | Valor objetivo = peso x equity del sleeve | 1 (solo spot) | Carteras (FM.4) |

Validacion cruzada (en el schema, no en el loop): `risk` exige una salida
`stop` con distancia estatica; `leverage > 1` exige una salida `stop` (sin stop,
la liquidacion es el stop y la regla de distancia no se puede cumplir);
`target_weight` solo en `kind: portfolio`; `spot` solo admite `leverage: 1`.

`fixed_fraction` con `leverage > 1` invierte F4.8 a proposito: es la medicion
que pide FM.2. Se propone corregir F4.8 en ese sentido (seccion 12). Todo
resultado con ese sizing lleva la marca `leverage_axis` en el registro, para que
el `strategy-validator` no lo acepte como estrategia operable.

### D4.1. Como se expresa un fill pesimista (F4.10)

Un **catalogo de modelos de fill** (`venue/simulated.py`), con dos entradas que
se diferencian en lo que la vela no puede decir:

| | Optimista | Pesimista |
|---|---|---|
| Orden limite (take profit maker, escalones de DCA) | Llena si el extremo favorable **toca** el nivel | Llena solo si el extremo favorable **atraviesa** el nivel por `max(1 tick, penetration_bps)` |
| Stop (orden stop-market) | Llena en el nivel; con gap, en la apertura | Llena en el nivel empeorado en `stop_slippage_bps`; con gap, en la apertura empeorada igual |
| Mercado (entradas y salidas por señal) | Apertura siguiente + `slippage_bps` del modelo de costos | Igual (el slippage de mercado es del modelo de costos, no del modo) |
| Stop y take profit en la misma vela | Gana el stop (F4.7) | Gana el stop (F4.7) |

La penetracion se expresa en **bps del precio convertidos a ticks, con minimo
de un tick**, no en ticks: un tick de BTCUSDT spot es 0,01 USDT **[VERIFICAR]**
sobre 60.000, y "un tick de penetracion" no distinguiria los dos modos.
Valores por defecto propuestos (van al pre-registro del research, que los puede
cambiar antes de correr): `penetration_bps = 5`, `stop_slippage_bps = 10`.

### D4.2. Como se modela el complemento tras un fill parcial (F4.11)

En backtest, una ejecucion parcial sale de un **tope de participacion**: una
orden no puede llenar en una vela mas que `participation` x el volumen de la
vela base (en unidades del activo base). Por defecto `participation = 0.10`; con
USD 1.000 a 3.000 casi nunca muerde, salvo en PAXG temprano. `None` lo apaga
(la reproduccion del exploratorio lo apaga).

- **Orden de mercado:** se comporta como IOC: llena hasta el tope y el resto
  vence (`EXPIRED`). El `OrderManager` (`engine/orders.py`, codigo compartido
  con vivo) emite un **complemento** en el tick siguiente, a mercado, por el
  remanente, con `clientOrderId` derivado (`...-c1`, `...-c2`). Una entrada se
  complementa hasta `max_complements = 3` y despues se abandona el remanente
  (queda anotado); **una salida se complementa sin tope** hasta quedar plano.
- **Orden limite:** el remanente queda en reposo; sigue llenando en las velas
  siguientes.
- El precio medio de entrada sale de los fills (cada uno con su precio), no de
  la orden. Por eso F4.11 cambia el resultado y se modela.

Se declara: en backtest las parciales salen de un modelo, no de evidencia de la
vela; lo que se prueba es que el motor las aguanta y que el precio medio es el
correcto, no cuantas habra en vivo.

### D4.3. Donde vive la decision de sizing

| Opcion | Por que no / por que si |
|---|---|
| En la estrategia | Descartada. La estrategia tendria que conocer el equity, las specs del venue y los topes de exposicion: viola "la estrategia no conoce el venue" (restriccion 2 del bloque F2). |
| En el loop | Descartada. El loop se volveria el lugar donde se mezclan reglas de riesgo con orquestacion, y crece con cada sizer. |
| **En `engine/risk.py`** | **Elegida.** La estrategia declara una **intencion** (lado, instrumento, distancia de stop, plan de entrada); `RiskManager` la convierte en ordenes con el equity del sleeve, las specs, los topes (F4.6), la regla de liquidacion (F4.8) y el nocional minimo. Es codigo de decision compartido por backtest y vivo. |

### D4.4. Como se ordenan varias estrategias que piden capital en el mismo tick

Orden total y deterministico, sin prorrateo:

1. Cancelaciones y reemplazos de ordenes en reposo (subir un stop).
2. Salidas de todas las estrategias (liberan capital).
3. Ventas de las carteras (rebalanceo: primero lo que sobra).
4. Entradas y compras de carteras, por `priority` ascendente y despues por
   `strategy_id`; cada una se dimensiona contra el capital disponible estimado
   despues de lo anterior.

Una intencion que no entra entera se **reduce** si lo que queda supera el
nocional minimo, y si no se **saltea**; las dos cosas quedan en el registro de
decisiones con el motivo. Se descarto el prorrateo: esconde las prioridades y
hace que agregar una estrategia cambie el tamaño de todas las otras.

### D5. El precio exacto llega desde la vela entera del store (F2.4)

`FrameCache` hoy solo entrega frames `float` (`read_candles` divide por
`SCALE`). El venue simulado necesita el OHLC exacto. Opciones:

| Opcion | Por que no / por que si |
|---|---|
| Recuperar el entero del `float` (`round(p x 1e8)`) | Descartada aunque es exacta en el rango real (verificado: 200.000 velas, vuelta exacta): F2.4 pide que el dinero no pase por `float`, y "es exacto en este rango" es una propiedad que alguien rompe sin enterarse. |
| Dos lecturas del store (enteros y `float`) | Descartada: duplica la lectura mas cara de la corrida. |
| **Una lectura de enteros; el frame `float` se arma de ese arreglo exactamente como hoy, y el OHLC entero se resamplea aparte** | **Elegida.** |

- `data/candles.py`: la lectura a arreglo de `read_candles` se extrae a una
  funcion privada que devuelve `(ts, matriz int64)`; `read_candles` la usa y su
  salida no cambia ni un bit.
- `data/resample.py`: `FrameCache` guarda ademas el OHLC entero de la base y
  ofrece `exact(tf) -> pd.DataFrame` (open, high, low, close y volume como
  `int64` en 1e-8, con `first`/`max`/`min`/`last`/`sum`, exactos en enteros).
  `data` sigue sin importar nada de afuera: el motor lo convierte con
  `ExactBars.from_scaled_frame` (`domain/series.py`). Los frames `float` para
  indicadores siguen resampleandose del frame `float`, como hoy: el volumen se
  suma en `float` igual que antes, y los indicadores no cambian ni un bit
  (condicion para reproducir el exploratorio). Medido: el OHLC `float` del
  resampleo es bit a bit el OHLC entero dividido por `SCALE`
  (`max(a/S, b/S) = max(a, b)/S` porque la division correctamente redondeada
  es monotona); un test lo fija.
- `research/holdout.py`: `load_frames_sealed` devuelve el mismo `FrameCache`
  (ya trae los enteros) y se agrega `read_daily_exact_sealed` para las series
  externas (el oro de Stooq), que el store ya guarda en enteros.
- Memoria: el OHLC entero de la base de BTC perpetuo, 5 años de 1m, son unos
  2,6 millones de filas x 4 columnas x 8 bytes, unos 85 MB, contra el pico de
  1,7 GB que ya mide el runner.

### D6. Decision sobre velas cerradas: precalculo vectorizado detras de una vista acotada (F4.2, invariantes 1 y 6)

El arbol de reglas evalua una `Series` entera (`evaluate_tree`). En vivo se
evalua sobre la ventana cargada y se lee la ultima fila; en backtest, evaluar
la ventana en cada vela cuesta 1,5 ms por vela (medido: 66 s para 44.000 velas)
contra 8 ms para la serie entera.

**Elegida:** la estrategia tiene un solo camino, `prepare(frames)` (calcula
indicadores y señales sobre los frames que le dan) y `decide(ctx)` (lee **solo
el instante `ctx.now`** a traves de una `MarketView`). Lo que cambia entre
backtest y vivo es **cuando se llama `prepare`**, y eso lo decide el feed, no el
loop: `HistoricalFeed.refresh(now)` no hace nada despues de la primera vez;
`LiveFeed.refresh(now)` (Fase 6) agrega la vela nueva y vuelve a preparar. La
equivalencia descansa en dos guards:

- La invariancia por truncamiento de indicadores y reglas que ya existe
  (`tests/test_truncation_invariance.py`) y la de la alineacion MTF
  (`test_evaluate_tree_on_truncated_frames_matches_full`).
- Un **simulador de vivo** en tests (`IncrementalFeed`: prepara en cada tick
  sobre los frames truncados al instante) que tiene que producir el mismo
  diario y el mismo registro de decisiones que el feed historico. Es el
  criterio de aceptacion del bloque F4 ("el mismo YAML produce el mismo arbol de
  decisiones en backtest y en el simulador de vivo").

La `MarketView` no expone arreglos: `signal(name)`, `close(instrument)`,
`history(instrument, column, n)` devuelven valores con indice `<= now`; pedir
mas alla levanta `LookAheadError`. Es una barrera estructural, no una
garantia: el guard que garantiza es el de truncamiento del diario (seccion 6).

### D7. Orden de los sucesos dentro de un instante

El tiempo del motor es un entero de milisegundos UTC (`Instant`). En un mismo
instante `T` pasan cosas que el exploratorio ya ordeno implicitamente (M8: un
evento de funding en la apertura de la vela de entrada se cobra; uno en la
apertura de la salida por señal no; uno al cierre de una vela donde salto el
stop no). El motor lo escribe una vez, como una clave `(T, fase)`:

| Fase | Que pasa en `T` |
|---|---|
| 0 `INTRABAR` | Resolucion de la vela base que **cierra** en `T`: stops, take profits, limites y liquidaciones contra su rango. Su hora de fill es `T` (el cierre), como en el exploratorio |
| 1 `CASH` | Valuacion al cierre `T` (la fila `T` del valor cuota); aportes y retiros programados para `T`, al valor cuota de esa valuacion |
| 2 `DECISION` | Decision de las estrategias sobre velas cerradas hasta `T`, con el equity ya aportado; ordenes |
| 3 `OPEN_FILL` | Ordenes de mercado decididas en `T` llenan en la apertura de la vela que **abre** en `T` |
| 4 `FUNDING` | Eventos de funding con timestamp `T` |

Un evento de funding con timestamp estrictamente dentro de una vela (`T < E <
T + dur`) tiene clave `(E, FUNDING)`: queda despues de los fills de la apertura
`T` y antes de la resolucion `INTRABAR` del cierre `T + dur`. Con esta tabla
las reglas de M8 salen solas y se testean como propiedad (seccion 6).

### D8. Margen aislado y precio de liquidacion aproximado (FM.2, F4.8)

**Margen aislado**, una posicion neta por simbolo (modo one-way). Con margen
cruzado la liquidacion de una posicion depende de las otras (FM.3) y la regla
de distancia del roadmap, que es por posicion, deja de tener sentido. En vivo
(Fase 4) hay que poner el simbolo en aislado por API; hoy Binance arranca en cruzado
**[VERIFICAR]**.

Formula (USD-M, aislado, one-way, la de Binance **[VERIFICAR]**), con `s` = +1
largo y -1 corto, `Q` la cantidad, `EP` el precio de entrada, `M` el margen
aislado, `mmr` y `cum` del bracket del nocional:

```
LP = (M + cum - s x Q x EP) / (Q x mmr - s x Q)
```

que para el largo es `(EP - (M + cum)/Q) / (1 - mmr)` y para el corto
`(EP + (M + cum)/Q) / (1 + mmr)`. Con `M = Q x EP / L` y `cum = 0`:

| L | Liquidacion del largo | Un tercio (stop maximo) | Tabla del roadmap |
|---|---|---|---|
| 3x | -33,07% | 11,02% | 11% |
| 5x | -19,68% | 6,56% | 6,6% |
| 10x | -9,64% | 3,21% | 3,3% |

(con `mmr = 0,4%` **[VERIFICAR]** el primer bracket de BTCUSDT). La tabla del
roadmap usa `100/L`; el motor usa la formula y es un poco mas estricto. A 1x el
corto liquida a +99,2%, no al +90% implicito del motor semilla
(`SHORT.liq_pct`); en el registro del exploratorio no hubo ninguna salida `liq`
(verificado sobre los 86.688 trades guardados), asi que la diferencia no cambia
la reproduccion.

Que pasa al liquidar: la posicion cierra al `LP` y **se pierde el margen
aislado entero** (lo que queda despues del PnL a `LP` va a un asiento de
comision de liquidacion). Es el comportamiento que el roadmap describe ("se
pierde el margen entero en vez de la perdida planificada") y es conservador
frente a la comision real de liquidacion **[VERIFICAR]**.

Simplificaciones declaradas: el `LP` se calcula al abrir y al cambiar la
posicion, y no se recalcula con el funding (el funding va al saldo de la
billetera, no al margen aislado; en Binance se descuenta del margen aislado
**[VERIFICAR]**, lo que acerca un poco la liquidacion en tenencias largas). El
bracket se elige por el nocional al abrir.

### D9. Una estrategia por instrumento y cuenta

Una cuenta de Binance en modo one-way tiene **una** posicion neta por simbolo
de futuros y **un** saldo por activo en spot. Dos estrategias sobre el mismo
`(market, symbol)` se netearian en el exchange y el libro no podria atribuir
fills ni liquidaciones. Regla: **cada `(market, symbol)` lo opera a lo sumo una
estrategia por corrida**, y en spot ademas **cada activo base** (BTCUSDT y
BTCUSDC spot comparten el saldo de BTC); el `RunSpec` lo valida al cargar. Una estrategia
`both` usa una sola posicion que se da vuelta. Si el research quiere dos
estrategias sobre el perpetuo de BTC, son dos corridas (o, en vivo, dos
subcuentas: fuera de alcance).

### D10. Sleeves como etiqueta de cada asiento (F4.4, F4.6)

El equity de un sleeve es una proyeccion del diario: cada evento lleva
`sleeve`, y el libro acumula por sleeve. Los aportes se reparten por los pesos
del `RunSpec` (`sleeves: {conservador: 0.75, agresivo: 0.25}`), con el resto
del redondeo al primer sleeve en orden alfabetico, de modo que la suma es
exacta. Un sleeve no es una billetera del exchange: es contabilidad propia,
y el tope del bloque cripto (F4.6) se calcula **sobre la cuenta entera**, no
por sleeve. Sin `sleeves`, hay uno solo, `default` (el caso del research, que
no tiene sleeves en esta etapa).

### D11. Activo de la comision (F3.6)

- **USD-M:** la comision se cobra en el activo de margen (USDT).
- **Spot:** Binance cobra la comision en el **activo que se recibe** (comprar
  BTC cobra en BTC; vender, en USDT) si no se paga con BNB **[VERIFICAR]**. Es
  el valor por defecto del modelo de costos (`fee_asset: received`) y deja
  polvo: despues de comprar, la cantidad de BTC no es multiplo del paso y no se
  puede vender entera. El libro lo modela (el polvo queda valuado en el equity y
  cuenta en el tope de exposicion).
- La reproduccion del exploratorio usa `fee_asset: quote` (su costo era una
  fraccion del nocional, en la moneda de la cuenta).

### D12. Valuacion del funding (F3.7, F4.9)

Monto de un evento = `-s x Q x P_ref x tasa`, en USDT, con el redondeo de DM1.
`P_ref` sale de un catalogo (`FundingPricing`):

- `candle_open` (por defecto): la apertura de la vela base que contiene el
  evento. Es la convencion de M8 y la que reproduce el exploratorio.
- `mark_price`: el `mark_price` del evento, que el store guarda cuando la API
  lo trae. Un evento sin `mark_price` con esta politica es **error**, no un
  respaldo silencioso a la apertura. Que cobertura tiene `mark_price` en el
  store **[VERIFICAR]** con la base de Santi.

### D13. Costos por escenario `[SANTI]` (decision abierta de `CLAUDE.md`: tabla de fees vigente y escenario sin promo)

El motor no fija comisiones: lee **escenarios versionados** en
`config/venue/costs.yaml` (maker, taker, `fee_asset`, `slippage_bps`, si paga
funding, por mercado). Este diseño trae los dos que ya existen en el
pre-registro del exploratorio (`exploratorio`: 10 bps de comision + 5 de
slippage por lado, en todo; `sensibilidad`: el doble). La tabla real de Binance
y el escenario sin la promo de 0% maker son la decision abierta: **recomendacion**
que Santi pase la tabla vigente de su cuenta y se carguen como dos escenarios
mas (`binance_vigente`, `binance_sin_promo`) antes del research; hasta entonces
el research corre con `exploratorio` y `sensibilidad`. Nada del diseño cambia
con la respuesta: son filas del YAML.

### D14. Fin de datos

El reloj historico marca la ultima vela (`Tick.is_last`). Una estrategia que
liquida al final pide cerrar todo y el venue simulado llena esas ordenes de
mercado **al ultimo cierre**, porque no hay apertura siguiente; el round trip
queda con motivo `end`. Por defecto liquidan las de señales (como el `end` de
M2) y no las carteras (como `rebalanced_portfolio`, que no se liquida: el
equity final es la valuacion al ultimo cierre); `RunSpec.liquidate_at_end`
(`true`, `false` o ausente) lo pisa para todas. En vivo no hay ultima vela.

### D15. Valor cuota (FM.5)

La cuenta emite **cuotas**: el capital inicial compra cuotas a valor 1; cada
aporte compra cuotas al valor cuota del instante del aporte (equity antes del
aporte / cuotas). El valor cuota es `equity / cuotas` en cada vela; retorno,
CAGR, drawdown y Sharpe se miden sobre el valor cuota, no sobre el saldo. Las
cuotas son `Decimal` sin cuantizar a precision de activo (no son dinero; se
cuantizan a 1e-18 para que la serie sea reproducible). Un aporte no cambia el
valor cuota en el instante del aporte: es un test.

### D16. Los numeros de dinero de la config entran como `Decimal` sin pasar por `float` dos veces

PyYAML lee `0.05` como `float`. Todo campo de la config que termina en dinero o
en una fraccion de dinero (pesos, porcentajes de stop y de take profit,
comisiones, aportes, capital) se declara `Decimal` en el schema con un
validador `before` que acepta `str` (preferido), `int` y `float`, y convierte el
`float` por `repr` (`Decimal(repr(0.05)) == Decimal("0.05")`, el decimal mas
corto que vuelve al mismo `float`). Nunca `Decimal(0.05)`. Los campos de
indicadores (periodos, umbrales de RSI) siguen como hoy.

### D17. `clientOrderId` deterministico desde ahora (F2.2 en la firma)

F2.2 se difiere (no hay reintentos sin red), pero la interfaz ya lo lleva y el
motor lo construye: `build_client_order_id(account, strategy_id, instrument,
decision_ms, intent, leg, complement)` es un hash estable truncado a un
prefijo y 32 caracteres en el alfabeto que acepta Binance (hasta 36
caracteres, `[.A-Z:/a-z0-9_-]` **[VERIFICAR]**). La misma decision da el mismo
identificador; dos decisiones distintas, distintos. El venue simulado rechaza un
`clientOrderId` repetido como lo haria el exchange: la Fase 4 hereda un test de
idempotencia ya escrito.

### D18. Interpretaciones de FM.1 a confirmar `[SANTI]` (no bloquea)

FM.1 deja dos cosas abiertas. El diseño elige y sigue; si Santi elige otra cosa
cambia una clase del catalogo de salidas y sus tests, nada mas.

1. **"Stop que sube al take profit cuando el precio lo toca."** El precio
   "toca" el take profit si el extremo favorable de una vela cerrada llega al
   nivel (con la penetracion del modo pesimista). El stop sube **al nivel del
   take profit** y queda activo **desde la vela siguiente**: dentro de la vela
   que toco no se sabe si el precio volvio despues. Recomendado.
2. **"Señal con ganancia → stop en ese precio, con una distancia debajo."**
   "Ese precio" es el **cierre de la vela de la señal** (lo unico que se sabe al
   decidir); "con ganancia" es cierre por encima del precio medio de entrada
   (por debajo en el corto), antes de comisiones. El stop se pone a
   `cierre x (1 - s x offset)` y **solo sube** (trinquete): cada nueva señal de
   salida con ganancia lo sube si queda mas arriba. Una señal de salida sin
   ganancia sale a mercado, como la salida por señal comun. Recomendado.

### D19. Compra spot por monto y entrada en perpetuo con colchon

El sizing se decide al cierre `T` y la orden llena en la apertura siguiente a
otro precio. Con `fraction: 1`, una compra por cantidad puede no tener saldo
si el precio sube entre el cierre y la apertura.

- **Spot:** las compras a mercado se mandan **por monto en quote**
  (`quoteOrderQty` de Binance spot **[VERIFICAR]**): la cantidad sale del
  precio del fill, redondeada hacia abajo al paso. Nunca falta saldo.
- **USD-M** no admite monto en quote **[VERIFICAR]**: la cantidad se calcula al
  cierre con un colchon `entry_buffer_bps` (por defecto 50 bps) sobre el margen
  disponible. Si igual falta margen, el venue rechaza (`INSUFFICIENT_MARGIN`) y
  queda en el registro.

Esto reemplaza la convencion del exploratorio (el trade nuevo entra con el
equity ya salido a la apertura) por la que el vivo puede ejecutar; la
diferencia es de segundo orden y se declara (seccion 6.3).

### D20. Huecos de datos (F1.6, `HUECOS.md`)

El motor no rellena nada. El feed entrega las velas que hay; el reloj salta los
buckets vacios. Una orden de mercado pendiente llena en la apertura de la
proxima vela existente, y el fill lleva `after_gap = true`. Las ordenes en
reposo se resuelven contra la primera vela despues del hueco con la regla de
gap (abre pasado el nivel → llena en la apertura). Los eventos de funding
durante el hueco se cobran igual (existieron). La decision de que hacer con un
hueco (rechazar, acortar o permitir) sigue siendo de la estrategia y se toma al
cargar (`on_gap` del `RunSpec`, que pasa a `load_frames_sealed`); el motor solo
cuenta fills despues de hueco y trades que cruzan uno.

### D21. Resultados en `float` por un solo borde (FM.7)

El libro y el venue son `Decimal`. Lo que sale para metricas (valor cuota por
vela, retornos de cada round trip, exposicion) cruza a `float` en
`engine/results.py` con `money.to_float`, en un solo lugar. Las metricas
reusan las funciones puras de `backtest/metrics.py` sobre el valor cuota
(misma convencion: valor al cierre de cada vela, etiquetado por la apertura,
capital inicial 1).

### D22. Regimen de mercado (FM.8)

El motor parte resultados por **cualquier** serie de etiquetas
(`engine/segments.py`); de donde salen las etiquetas es research. Para no dejar
FM.8 a medias trae una implementacion, la de la propuesta del exploratorio 2
(alcista: cierre diario sobre la media de 200 y la media mas alta que 20 dias
antes; bajista: lo contrario; lateral: el resto), como funcion pura de velas
diarias cerradas, con su guard de truncamiento. El research puede cambiarla sin
tocar el motor.

### D23. Velocidad (FM.10)

Objetivo y medicion en la seccion 8.2. Decision de arquitectura que lo
sostiene: el recorrido vela a vela es Python puro sobre arreglos `int64`
(comparar un extremo contra un nivel es una comparacion de enteros); `Decimal`
solo aparece en fills, eventos y valuacion; ningun objeto de pandas por trade
(lo que hoy es mas del 90% del tiempo del motor semilla). Sin numba ni GPU en esta fase: el
orden del bloque F6 ("Rendimiento") es primero mas procesos y no recalcular.

### D24. Specs neutrales para la reproduccion

Para comparar contra el motor semilla sin que la cuantizacion real meta ruido,
existe un `SpecBook` **neutral**: tick y paso 1e-8, sin nocional minimo, un
bracket con `mmr = 0`, precision 8 para cualquier activo (incluidos los quote
de la validacion cruzada: USD, JPY, EUR...). Se construye solo con
`neutral_spec_book()`, explicito, y cada resultado anota que spec book uso.
Nunca es un respaldo cuando falta una spec real: una spec real faltante es
error.

---

## 3. MODULOS Y CONTRATOS

Paquetes nuevos: `sr_aurum.domain`, `sr_aurum.venue`, `sr_aurum.ledger`,
`sr_aurum.engine` (los de `FASES.md`, bloques F2, F3 y F4). Dependencias, en un solo
sentido:

```
domain  <-  venue  <-  engine  ->  ledger  ->  domain
                         |
                         +->  config, rules, pipeline, backtest.metrics (solo funciones puras)
```

- `domain` no importa nada del proyecto. Ademas de `money.py` tiene
  `series.py`: las estructuras de datos de mercado que comparten venue y motor
  (`ExactBars`, `FundingSeries`, `NoFunding`, `CashSchedule`), para que el
  venue no dependa de `engine`.
- `ledger` importa solo `domain` (ni `venue` ni `engine`: el libro no sabe de
  donde vienen los eventos).
- `venue` importa `domain` y `ledger.events` **no**: el venue emite
  `VenueEvent`s propios; el loop los traduce a eventos del libro. Asi la Fase 4
  implementa un venue sin conocer el libro.
- `engine` es el unico que conoce a todos. Ninguno de los cuatro importa
  `sr_aurum.data` salvo `data.timeframes` (catalogo) y `data.candles.SCALE`:
  los datos llegan por argumento, cargados por `research/holdout.py` (FM.9).

Las firmas son la forma, no el cuerpo. `Amount = Decimal` (DM1). `Instant =
int` (milisegundos UTC).

### `domain/money.py` (F2.4, F3.5, FM.7, DM1)

Unico lugar que sabe redondear dinero.

```python
Amount: TypeAlias = Decimal
MONEY_CONTEXT: Final[Context]   # prec=40, traps: InvalidOperation, DivisionByZero, Overflow, FloatOperation

def money_context() -> AbstractContextManager[Context]:
    """`decimal.localcontext(MONEY_CONTEXT)`. Local al hilo: nunca muta el contexto global."""

def from_scaled(value: int, exponent: int = -8) -> Amount:          # entero del store -> exacto
def from_text(text: str) -> Amount:                                  # JSON/YAML como texto; rechaza exponentes raros y NaN
def from_config_number(value: int | float | str) -> Amount:          # D16: float por repr
def to_float(value: Amount) -> float:                                # unico borde de salida (D21)

class Rule(Enum):  # la regla de la tabla de DM1, no el modo de decimal
    QTY = ...            # hacia abajo al paso
    CHARGE = ...         # lo que sale de la cuenta: hacia arriba
    CREDIT = ...         # lo que entra: hacia abajo
    ADVERSE_LEVEL = ...  # stop: lejos de la entrada segun el signo
    FAVORABLE_LEVEL = ...# take profit: lejos de la entrada segun el signo
    TOWARD_ENTRY = ...   # liquidacion
    SPLIT = ...          # costo base asignado: HALF_EVEN

def quantize(value: Amount, step: Amount, rule: Rule, *, sign: int = +1) -> Amount:
    """Multiplo de `step` (que puede no ser potencia de 10: tick 0.5). `sign` solo para las reglas de nivel."""

def is_multiple(value: Amount, step: Amount) -> bool
```

`FloatOperation` atrapado hace que `Decimal(0.1)`, `Decimal("1") < 0.5` y
`Decimal("1") + numpy.float64(1)` levanten dentro del motor. Todo el motor
corre adentro de `money_context()` (lo abre `engine.backtest.run`).

### `venue/instruments.py` (F2.3, F2.5, F2.6, F2.7, DM2, D24)

```python
from sr_aurum.domain.series import Market   # Literal["spot", "usdm_perp"]

@dataclass(frozen=True, slots=True)
class InstrumentId:
    market: Market
    symbol: str            # "BTCUSDT"

@dataclass(frozen=True, slots=True)
class MarginBracket:
    notional_cap: Amount   # tope de nocional del tramo (inclusive)
    mmr: Amount            # margen de mantenimiento, fraccion
    maint_amount: Amount   # `cum` de Binance
    max_leverage: int

@dataclass(frozen=True, slots=True)
class InstrumentSpec:
    id: InstrumentId
    base: str
    quote: str
    tick_size: Amount
    step_size: Amount
    min_qty: Amount
    max_qty: Amount | None
    min_notional: Amount
    group: str                       # "crypto" | "gold" | "synthetic" (F4.6)
    brackets: tuple[MarginBracket, ...]   # vacio en spot
    valid_from_ms: Instant
    valid_to_ms: Instant | None
    source: str                      # "snapshot:<archivo>" | "manual:<url> <fecha>" | "neutral"

@dataclass(frozen=True, slots=True)
class AssetSpec:
    asset: str
    precision: Amount                # 1e-8 en Binance para los saldos [VERIFICAR]

class SpecBook:
    def spec(self, instrument: InstrumentId, at: Instant) -> InstrumentSpec    # KeyError si no hay fila vigente
    def asset(self, asset: str) -> AssetSpec                                     # KeyError si no esta
    def instruments(self) -> frozenset[InstrumentId]
    @property
    def name(self) -> str                                                        # para el registro de la corrida

def load_spec_book(instruments_yaml: Path, assets_yaml: Path) -> SpecBook
def neutral_spec_book(instruments: Iterable[tuple[InstrumentId, str, str, str]]) -> SpecBook   # (id, base, quote, group); D24
def parse_exchange_info(payload: bytes, market: Market, *, source: str) -> list[InstrumentSpec]
    """F2.7: campo faltante o de tipo inesperado -> ExchangeInfoError. Nunca un default cero."""

class OrderRejected(Exception):   # rechazo ANTES de mandar (F2.6). No hereda de ValueError a proposito
    reason: RejectReason

class RejectReason(Enum):
    BELOW_MIN_NOTIONAL, BELOW_MIN_QTY, ABOVE_MAX_QTY, QTY_NOT_ON_STEP, PRICE_NOT_ON_TICK,
    UNKNOWN_INSTRUMENT, SHORT_NOT_ALLOWED, LEVERAGE_NOT_ALLOWED, LIQUIDATION_DISTANCE,
    INSUFFICIENT_BALANCE, INSUFFICIENT_MARGIN, DUPLICATE_CLIENT_ORDER_ID, REDUCE_ONLY_WOULD_INCREASE

def quantize_qty(spec: InstrumentSpec, qty: Amount) -> Amount                      # Rule.QTY
def quantize_price(spec: InstrumentSpec, price: Amount, rule: Rule, sign: int) -> Amount
def validate_order(spec: InstrumentSpec, qty: Amount, reference_price: Amount) -> None   # levanta OrderRejected
```

### `venue/margin.py` (FM.2, F4.8, D8)

Aritmetica de margen aislado, compartida por el riesgo (para validar la regla
de distancia antes de mandar) y por el venue simulado (para liquidar). Una sola
copia de la formula.

```python
def bracket_for(spec: InstrumentSpec, notional: Amount) -> MarginBracket
def isolated_margin(notional: Amount, leverage: int) -> Amount          # Rule.CHARGE a precision del quote
def liquidation_price(spec: InstrumentSpec, sign: int, qty: Amount, entry_price: Amount, margin: Amount) -> Amount
def liquidation_distance(spec: InstrumentSpec, sign: int, leverage: int, entry_price: Amount, qty: Amount) -> Amount
    """|LP - EP| / EP, fraccion."""
def check_stop_vs_liquidation(stop_distance: Amount, liq_distance: Amount, *, factor: int = 3) -> bool
    """Regla del roadmap: stop_distance x factor <= liq_distance."""
```

### `venue/cost.py` (F2.3, F3.6, F4.9, D11, D13)

```python
Liquidity = Literal["maker", "taker"]

@dataclass(frozen=True, slots=True)
class CostModel:
    market: Market
    maker: Amount              # fraccion del nocional
    taker: Amount
    fee_asset: Literal["quote", "received"]   # D11; usdm_perp solo "quote"
    slippage_bps: Amount       # ordenes de mercado (D4.1)
    pays_funding: bool         # spot False, usdm_perp True (FM.6)

def load_cost_scenarios(path: Path) -> dict[str, dict[Market, CostModel]]
def commission(cost: CostModel, liquidity: Liquidity, notional: Amount, fill_qty: Amount,
               side_sign: int, spec: InstrumentSpec, assets: SpecBook) -> tuple[str, Amount]
    """(activo, monto). Spot con `received`: en base si compra, en quote si vende. Rule.CHARGE."""
```

`F2.3` pide en el modelo de costos tambien nocional minimo, cantidad minima y
pasos: viven en `InstrumentSpec` porque son por instrumento y cambian con la
fecha; `CostModel` es por mercado. La tabla de trazabilidad lo marca.

### `venue/base.py` (F2.1, F2.2 en la firma, F2.4, F2.7, restriccion 3)

La interfaz definitiva. `SimulatedVenue` la implementa entera; `BinanceSpot` y
`BinanceUsdm` (Fase 4) la van a implementar sin que el loop cambie.

```python
class OrderType(Enum): MARKET, LIMIT, STOP_MARKET
class TimeInForce(Enum): GTC, IOC
class OrderStatus(Enum): NEW, PARTIALLY_FILLED, FILLED, CANCELED, EXPIRED, REJECTED

@dataclass(frozen=True, slots=True)
class OrderRequest:
    client_order_id: str
    instrument: InstrumentId
    side_sign: int                        # +1 compra, -1 venta
    type: OrderType
    qty: Amount | None                    # exactamente uno de qty y quote_amount
    quote_amount: Amount | None           # solo MARKET de compra en spot (D19)
    price: Amount | None                  # LIMIT
    trigger_price: Amount | None          # STOP_MARKET
    time_in_force: TimeInForce
    reduce_only: bool
    post_only: bool                       # take profit maker
    leverage: int                         # usdm_perp; 1 en spot
    attached: tuple[AttachedOrder, ...]   # hijas de una entrada: stop y take profit relativos al fill (5.2, paso 9)
    tag: OrderTag                         # strategy_id, sleeve, intencion; no viaja al exchange

@dataclass(frozen=True, slots=True)
class AttachedOrder:
    type: OrderType                       # STOP_MARKET o LIMIT
    offset: Amount                        # fraccion contra el fill (stop) o a favor (take profit)
    rule: Rule                            # ADVERSE_LEVEL o FAVORABLE_LEVEL
    client_order_id: str
    post_only: bool

@dataclass(frozen=True, slots=True)
class OrderAck:
    client_order_id: str
    status: OrderStatus
    reject_reason: RejectReason | None
    at: Instant

@dataclass(frozen=True, slots=True)
class OrderState:
    request: OrderRequest
    status: OrderStatus
    filled_qty: Amount
    avg_price: Amount | None
    updated_at: Instant

# Lo que el venue reporta. Todo Decimal, todo con hora real.
@dataclass(frozen=True, slots=True)
class VenueFill:
    trade_id: str
    client_order_id: str
    instrument: InstrumentId
    side_sign: int
    qty: Amount
    price: Amount
    reference_price: Amount               # precio de la vela que uso el modelo (apertura o nivel); solo informativo
    liquidity: Liquidity
    commission: Amount
    commission_asset: str
    is_last: bool                          # la orden quedo FILLED
    after_gap: bool
    at: Instant
    phase: Phase

@dataclass(frozen=True, slots=True)
class VenueFunding:  instrument: InstrumentId; rate: Amount; reference_price: Amount; amount: Amount; asset: str; at: Instant
@dataclass(frozen=True, slots=True)
class VenueLiquidation: instrument: InstrumentId; qty: Amount; price: Amount; margin_lost: Amount; at: Instant
@dataclass(frozen=True, slots=True)
class VenueCashMovement: kind: Literal["deposit", "withdrawal"]; market: Market; asset: str; amount: Amount; at: Instant
@dataclass(frozen=True, slots=True)
class VenueTransfer: asset: str; amount: Amount; from_market: Market; to_market: Market; at: Instant
@dataclass(frozen=True, slots=True)
class VenueOrderUpdate: client_order_id: str; status: OrderStatus; reason: RejectReason | None; at: Instant

VenueEvent: TypeAlias = VenueFill | VenueFunding | VenueLiquidation | VenueCashMovement | VenueTransfer | VenueOrderUpdate

class Venue(ABC):
    # F2.1, las siete de FASES.md:
    @abstractmethod
    def place_order(self, request: OrderRequest) -> OrderAck
    @abstractmethod
    def cancel_order(self, instrument: InstrumentId, client_order_id: str) -> OrderAck
    @abstractmethod
    def get_order(self, instrument: InstrumentId, client_order_id: str) -> OrderState
    @abstractmethod
    def open_orders(self, instrument: InstrumentId | None = None) -> list[OrderState]
    @abstractmethod
    def positions(self) -> list[VenuePosition]
    @abstractmethod
    def balances(self) -> list[VenueBalance]
    @abstractmethod
    def my_trades(self, since: Instant) -> list[VenueFill]
    # Lo que el loop necesita ademas:
    @abstractmethod
    def poll(self, until: Instant) -> list[VenueEvent]
        """Todo lo que paso en la cuenta con clave < (until, DECISION), en orden, una sola vez."""
    @abstractmethod
    def set_leverage(self, instrument: InstrumentId, leverage: int) -> None
    @abstractmethod
    def transfer(self, asset: str, amount: Amount, from_market: Market, to_market: Market) -> VenueTransfer
    @property
    @abstractmethod
    def specs(self) -> SpecBook

def build_client_order_id(account: str, strategy_id: str, instrument: InstrumentId, decision_at: Instant,
                          intent: str, leg: int = 0, complement: int = 0) -> str   # D17
def attached_level(fill_price: Amount, offset: Amount, sign: int, rule: Rule, spec: InstrumentSpec) -> Amount
    """Nivel de una hija: fill x (1 - sign x offset) para el stop, fill x (1 + sign x offset) para el take profit,
    cuantizado al tick. Una sola copia: la usan el venue simulado y el adaptador de Binance (Fase 4)."""
class Phase(IntEnum): INTRABAR = 0; CASH = 1; DECISION = 2; OPEN_FILL = 3; FUNDING = 4    # D7
```

`VenuePosition` y `VenueBalance` son las fotos que la Fase 5 va a reconciliar
(cantidad, precio de entrada, margen aislado, `LP`; activo, libre, bloqueado).
En la Fase 2 nadie las reconcilia, pero existen y tienen test (F2.1).

### `venue/simulated.py` (F4.3, F4.7, F4.9, F4.10, F4.11, FM.6, D4.1, D4.2, D7, D8, D12, D19, D20)

```python
class FillModel(ABC):                       # catalogo, D4.1
    name: str
    @abstractmethod
    def limit_fill(self, sign: int, level: int, open_: int, favorable: int, tick: int) -> int | None
    @abstractmethod
    def stop_fill(self, sign: int, level: int, open_: int, adverse: int, tick: int) -> int | None
    # precios en enteros escalados 1e-8 (los de ExactBars); el venue convierte a Decimal al emitir el fill

class OptimisticFill(FillModel): ...
class PessimisticFill(FillModel):
    def __init__(self, penetration_bps: Amount, stop_slippage_bps: Amount) -> None
FILL_MODELS: Mapping[str, Callable[..., FillModel]]

class FundingPricing(ABC):                   # catalogo, D12
    @abstractmethod
    def reference_price(self, instrument: InstrumentId, event_index: int, tape: MarketTape) -> Amount
class CandleOpenPricing(FundingPricing): ...
class MarkPricePricing(FundingPricing): ...

@dataclass(frozen=True, slots=True)
class ParticipationCap:
    fraction: Amount                         # D4.2

class MarketTape(Protocol):                  # lo que el venue necesita del mercado; MarketFeed lo cumple
    def bars(self, instrument: InstrumentId) -> ExactBars
    def funding(self, instrument: InstrumentId) -> FundingSeries | NoFunding

class SimulatedVenue(Venue):
    def __init__(
        self,
        tape: MarketTape,
        specs: SpecBook,
        costs: Mapping[Market, CostModel],
        fill_model: FillModel,
        *,
        funding_pricing: FundingPricing,
        cash_schedule: CashSchedule,
        participation: ParticipationCap | None,
        account: str,
        entry_buffer_bps: Amount,
    ) -> None
    # implementa Venue entero; ademas, solo para tests y para el reporte:
    def counters(self) -> Mapping[str, int]  # rechazos por motivo, fills despues de hueco, parciales, liquidaciones
```

Responsabilidades internas (privadas, cada una con su test): resolver la vela
`INTRABAR` (stop antes que take profit; liquidacion segun D8: si la apertura
esta pasada la liquidacion, liquida; si esta pasado el stop, stop en la
apertura; si el extremo adverso toca el stop, stop; si toca la liquidacion,
liquida), llenar `OPEN_FILL`, aplicar `FUNDING` en su timestamp, emitir aportes
del `CashSchedule`, llevar saldos y posiciones **del exchange simulado** (que
son la "fuente de verdad" contra la que en vivo se reconciliaria: el libro del
motor no los lee), rechazar como rechazaria Binance (spot sin corto ni
apalancamiento, FM.6; saldo insuficiente; `clientOrderId` repetido), y llenar
al ultimo cierre las ordenes de mercado que quedan sin vela siguiente (D14).

### `ledger/events.py` (F3.1, F3.2, F3.6, F3.7, F3.11)

Eventos inmutables. Son **hechos**, no estado: el libro los interpreta.

```python
@dataclass(frozen=True, slots=True)
class EventHeader:
    seq: int                 # lo asigna el diario; orden de la verdad (no el timestamp)
    at: Instant              # hora real del hecho; puede venir desordenada (F3.12)
    account: str
    sleeve: str
    strategy_id: str | None
    source: str              # client_order_id, trade_id, "funding:<symbol>:<ms>", "schedule:<n>"...

@dataclass(frozen=True, slots=True) class Deposit:      header; market: Market; asset: str; amount: Amount
@dataclass(frozen=True, slots=True) class Withdrawal:   header; market: Market; asset: str; amount: Amount
@dataclass(frozen=True, slots=True) class Transfer:     header; asset: str; amount: Amount; from_market: Market; to_market: Market
@dataclass(frozen=True, slots=True) class Fill:         header; instrument: InstrumentRef; side_sign: int; qty: Amount; price: Amount;
                                                         role: FillRole; order_qty: Amount; trade_id: str
@dataclass(frozen=True, slots=True) class Commission:   header; fill_trade_id: str; asset: str; amount: Amount; valued_quote: Amount
@dataclass(frozen=True, slots=True) class FundingPayment: header; instrument: InstrumentRef; rate: Amount; reference_price: Amount; amount: Amount; asset: str
@dataclass(frozen=True, slots=True) class Liquidation:  header; instrument: InstrumentRef; qty: Amount; price: Amount; margin_lost: Amount
@dataclass(frozen=True, slots=True) class Adjustment:   header; market: Market; asset: str; amount: Amount; reason: str   # correccion (F3.1)

class FillRole(Enum): OPEN, INCREASE, REDUCE, CLOSE      # F3.2: apertura, cierre; "parcial" = qty < order_qty
LedgerEvent: TypeAlias = Deposit | Withdrawal | Transfer | Fill | Commission | FundingPayment | Liquidation | Adjustment
```

- `InstrumentRef` es `(market, symbol, base, quote)` en texto: el libro no
  importa `venue`. `Market` (`Literal["spot", "usdm_perp"]`) vive en
  `domain/series.py` y lo importan los dos.
- **Ejecucion parcial** (F3.2) no es un tipo aparte: es un `Fill` con
  `qty < order_qty`; la parcial de una parcial es otro `Fill` del mismo
  `client_order_id`. **Comision** es un evento aparte, con su activo (F3.6):
  una comision en BTC y otra en USDT son dos asientos.
- `valued_quote` de una comision en activo no quote es su valor al precio del
  fill, cuantizado con `Rule.CHARGE`; es lo que entra en el acumulado de
  comisiones de la identidad de PnL (seccion 4.2).
- Campos fiscales (F3.11): fecha (`at`), par (`instrument`), cantidad, precio,
  comision y su activo estan en `Fill` + `Commission`, unidos por `trade_id`.

### `ledger/journal.py` (F3.1)

```python
class Journal(Protocol):
    def append(self, event: LedgerEvent) -> LedgerEvent       # devuelve el evento con `seq` asignado
    def __iter__(self) -> Iterator[LedgerEvent]
    def since(self, seq: int) -> Iterator[LedgerEvent]
    def __len__(self) -> int

class MemoryJournal(Journal):
    """Lista append-only. No hay metodos de edicion ni de borrado. `seq` empieza en 1 y es denso."""
```

La Fase 5 agrega `SqliteJournal(Journal)` sin tocar el libro ni el loop.

### `ledger/book.py` y `ledger/invariants.py` (F3.3, F3.4, F3.5, F3.12, restricciones 1 a 3 del bloque F3)

```python
class Book:
    """Proyeccion del diario. Solo cambia por `apply`. Recomputable desde cero (F3.3)."""
    def apply(self, event: LedgerEvent) -> None                 # valida contra el estado; LedgerError si no cierra
    def balance(self, market: Market, asset: str) -> Amount
    def position(self, strategy_id: str, instrument: InstrumentRef) -> PositionView | None
    def positions(self) -> list[PositionView]
    def totals(self, sleeve: str | None = None) -> PnlTotals     # aportes netos, realizado, comisiones, funding, capital
    def mark(self, prices: Mapping[InstrumentRef, Amount], valuation: Mapping[str, Amount]) -> Valuation   # equity MTM
    def snapshot(self) -> BookSnapshot                            # inmutable, para decisiones y tests

class Ledger:
    """Diario + libro + invariantes. Es lo que recibe el loop (F4.1)."""
    def __init__(self, journal: Journal) -> None    # las invariantes se asertan siempre: no hay forma de apagarlas
    def append(self, event: LedgerEvent) -> LedgerEvent         # aplica al libro, asierta I1 a I4, y recien ahi agrega al diario (seccion 10, punto 11)
    @property
    def book(self) -> Book
    @property
    def journal(self) -> Journal
    @classmethod
    def replay(cls, journal: Journal) -> Ledger                  # reconstruccion (F3.3, base de F3.10)

# invariants.py
class InvariantViolation(Exception):   # no hereda de ValueError ni de AssertionError (`-O` no la borra)
def check_conservation(book: Book) -> None     # por activo y mercado, exacta (4.2, I1)
def check_pnl_identity(book: Book) -> None     # CLAUDE.md invariante 3 generalizada (4.2, I2), por sleeve y total
def check_no_negative(book: Book) -> None      # ningun saldo spot negativo; nunca se fuerza a cero (I3)
def check_positions(book: Book) -> None        # cantidad = suma de fills; saldo base spot = posicion + polvo (I4)
```

### `engine/clock.py` (F4.1, restriccion 3 del bloque F4)

```python
@dataclass(frozen=True, slots=True)
class Tick:
    at: Instant          # cierre de una o mas velas base
    closing: tuple[InstrumentId, ...]   # que instrumentos cierran vela en `at`
    is_last: bool

class Clock(ABC):
    @abstractmethod
    def ticks(self) -> Iterator[Tick]

class HistoricalClock(Clock):
    def __init__(self, feed: MarketFeed, *, trade_start: Instant, end: Instant) -> None
    """Union ordenada de los cierres de vela base de todos los instrumentos, desde la primera
    vela con etiqueta >= trade_start (M6). Salta buckets vacios (D20)."""
```

`WallClock` es de la Fase 6.

### `domain/series.py` (F2.4, F1.7, FM.5, D5, D12)

Estructuras de datos de mercado, sin logica de decision. Las usan el venue
simulado (que no puede importar `engine`) y el feed.

```python
Market = Literal["spot", "usdm_perp"]
Instant: TypeAlias = int      # milisegundos UTC

@dataclass(frozen=True, slots=True)
class ExactBars:
    labels: np.ndarray        # int64 ms, apertura
    open: np.ndarray          # int64, 1e-8
    high: np.ndarray
    low: np.ndarray
    close: np.ndarray
    volume: np.ndarray | None # int64, 1e-8 (participacion, D4.2); None en series externas
    duration_ms: int
    @classmethod
    def from_scaled_frame(cls, frame: pd.DataFrame, timeframe: str) -> ExactBars

@dataclass(frozen=True, slots=True)
class FundingSeries:          # eventos reales (F1.7)
    at: np.ndarray            # int64 ms
    rate: np.ndarray          # int64, 1e-8
    mark_price: np.ndarray    # int64, 1e-8; -1 donde no hay (nunca un default 0)

@dataclass(frozen=True, slots=True)
class NoFunding:
    reason: str               # "spot" | "serie sin perpetuo (no_funding del pre-registro)"

@dataclass(frozen=True, slots=True)
class ScheduledCash:
    at: Instant
    kind: Literal["deposit", "withdrawal"]
    market: Market
    asset: str
    amount: Amount

@dataclass(frozen=True, slots=True)
class CashSchedule:           # FM.5
    movements: tuple[ScheduledCash, ...]   # ordenados por `at`
```

### `engine/feed.py` (F4.2, FM.9, D6, D20)

```python
@dataclass(frozen=True, slots=True)
class InstrumentData:
    instrument: InstrumentId
    base_tf: str
    frames: Mapping[str, pd.DataFrame]   # float, para indicadores (de FrameCache.frames)
    bars: ExactBars                      # base_tf exacta (ExactBars.from_scaled_frame de FrameCache.exact o de read_daily_exact_sealed)
    funding: FundingSeries | NoFunding
    price_source: str                    # "usdm_perp:BTCUSDT", "stooq:XAUUSD" (serie de validacion, declarada)

def build_cash_schedule(spec: ContributionsSpec, start: Instant, end: Instant) -> CashSchedule

class MarketFeed(ABC):          # cumple MarketTape (bars, funding)
    @abstractmethod
    def refresh(self, now: Instant) -> None
    @abstractmethod
    def frames(self, instrument: InstrumentId) -> Mapping[str, pd.DataFrame]   # lo que ve prepare()
    @abstractmethod
    def view(self, now: Instant) -> MarketView
    @abstractmethod
    def bars(self, instrument: InstrumentId) -> ExactBars                      # lo que ve el venue simulado
    @abstractmethod
    def funding(self, instrument: InstrumentId) -> FundingSeries | NoFunding
    @abstractmethod
    def generation(self) -> int     # sube cada vez que los frames cambian (prepare se vuelve a llamar)

class HistoricalFeed(MarketFeed):
    def __init__(self, data: Sequence[InstrumentData]) -> None

class MarketView:
    """Acceso acotado a `now` (D6). Nada de arreglos crudos."""
    def close(self, instrument: InstrumentId) -> Amount              # ultimo cierre <= now, exacto
    def last_bar(self, instrument: InstrumentId) -> BarView          # OHLC exacto de la vela que cerro en <= now
    def history(self, instrument: InstrumentId, column: str, n: int) -> tuple[Amount, ...]
    def signal(self, strategy_id: str, name: str) -> bool             # señal precalculada en el instante
    def value(self, strategy_id: str, name: str) -> float             # indicador precalculado (no dinero)

class LookAheadError(Exception)
```

Para tests: `IncrementalFeed(MarketFeed)` en `tests/helpers_engine.py`, no en
el paquete (el "simulador de vivo" de D6).

### `engine/axes.py` (F4.5, F4.13)

```python
@dataclass(frozen=True, slots=True)
class Side:                    # no reusa backtest.position.Side: aquel lleva liq_pct float (M7)
    name: str                  # "long" | "short"
    sign: int
    adverse: str               # "low" | "high"
    favorable: str
LONG: Final[Side]; SHORT: Final[Side]; SIDES: Mapping[str, Side]

@dataclass(frozen=True, slots=True)
class Direction:
    name: str                  # "long" | "short" | "both"
    sides: tuple[Side, ...]
DIRECTIONS: Mapping[str, Direction]

class EntryPlan(ABC):          # catalogo de tipo de entrada
    @abstractmethod
    def legs(self, side: Side, reference: Amount, spec: InstrumentSpec) -> tuple[LegPlan, ...]
    @abstractmethod
    def total_fraction(self) -> Amount           # capital de la escalera completa, en unidades del sizer (F4.5)
    @abstractmethod
    def catastrophic_stop(self, side: Side, legs: tuple[LegPlan, ...]) -> Amount | None

class SingleEntry(EntryPlan): ...
class DcaLadder(EntryPlan):
    def __init__(self, rungs: int, step_pct: Amount, weights: tuple[Amount, ...], catastrophic_stop_pct: Amount) -> None
ENTRY_PLANS: Mapping[str, Callable[..., EntryPlan]]

class EntryTrigger(ABC):       # flanco o nivel de la condicion
    @abstractmethod
    def fires(self, condition: np.ndarray) -> np.ndarray
class RisingEdge(EntryTrigger): ...   # M1/A8 del exploratorio
class Level(EntryTrigger): ...
ENTRY_TRIGGERS: Mapping[str, EntryTrigger]
```

### `engine/exits.py` (FM.1, F4.7, F4.13, D18)

Catalogo polimorfico. Cada salida es una pieza independiente; la combinacion
"lo primero que llegue" es tener varias en la lista. Toda la aritmetica se
escribe una vez sobre `side.sign`: ningun `if side.name == "long"`.

```python
@dataclass(frozen=True, slots=True)
class ExitContext:
    position: PositionView        # cantidad, precio medio, lado, nivel de stop vigente
    side: Side
    view: MarketView
    spec: InstrumentSpec
    signal_exit: bool             # la condicion de salida del lado, en este cierre
    now: Instant

class ExitAction: ...             # union: RestingStop(level), RestingLimit(level), MoveStop(level), MarketExit(reason), Hold

class ExitRule(ABC):
    name: str
    @abstractmethod
    def on_open(self, ctx: ExitContext) -> list[ExitAction]      # ordenes en reposo al abrir (stop, take profit)
    @abstractmethod
    def on_close(self, ctx: ExitContext, state: ExitState) -> list[ExitAction]   # en cada cierre con posicion
    def reason(self) -> str                                      # motivo del round trip

class StopExit(ExitRule):         # stop sobre precio o sobre margen (FM.2: s/L en precio)
    def __init__(self, pct: Amount, on: Literal["price", "margin"], leverage: int) -> None
class TakeProfitExit(ExitRule):   # mode "exit": limite maker en reposo; mode "lock_stop": sube el stop al nivel (D18.1)
    def __init__(self, pct: Amount, mode: Literal["exit", "lock_stop"]) -> None
class SignalExit(ExitRule):       # on_profit None: sale a mercado; TrailOnProfit(offset): D18.2
    def __init__(self, on_profit: TrailOnProfit | None) -> None
class CatastrophicStop(ExitRule): # lo agrega DcaLadder (F4.5), no se escribe en el YAML

EXIT_RULES: Mapping[str, Callable[..., ExitRule]]
def combine(actions: Iterable[ExitAction], side: Side) -> list[ExitAction]
    """Un solo stop vigente: si dos piezas piden stop, gana el mas cercano al precio (mas protector).
    Una salida a mercado anula las demas acciones de esa vela."""
```

`ExitState` guarda lo que una salida recuerda entre velas (si el take profit ya
se toco, el nivel del trinquete); vive en la posicion del `OrderManager`, no en
la clase (las clases son sin estado y compartibles entre procesos).

### `engine/risk.py` (F4.4, F4.6, F4.8, FM.2, FM.3, DM4, D4.3, D4.4)

```python
class Sizer(ABC):                 # catalogo, DM4
    @abstractmethod
    def size(self, intent: EntryIntent, budget: SleeveBudget, spec: InstrumentSpec, price: Amount) -> SizeDecision
class FixedFraction(Sizer):   def __init__(self, fraction: Amount, leverage: int) -> None
class RiskFraction(Sizer):    def __init__(self, risk_pct: Amount, max_leverage: int) -> None
class TargetWeight(Sizer): ...
SIZERS: Mapping[str, Callable[..., Sizer]]

@dataclass(frozen=True, slots=True)
class SizeDecision:
    qty: Amount | None
    quote_amount: Amount | None
    leverage: int
    notional: Amount
    margin: Amount
    notes: tuple[str, ...]        # "reducida por tope cripto", "apalancamiento derivado 3x"...

@dataclass(frozen=True, slots=True)
class ExposureCap:
    group: str                    # "crypto"
    max_fraction: Amount          # del equity de la cuenta (F4.6)

class RiskManager:
    def __init__(self, sizers: Mapping[str, Sizer], caps: Sequence[ExposureCap], specs: SpecBook, *,
                 liquidation_factor: int = 3, entry_buffer_bps: Amount, max_complements: int = 3) -> None
    def plan(self, intents: Sequence[Intent], book: BookSnapshot, view: MarketView, now: Instant) -> OrderPlan
        """Ordena (D4.4), dimensiona, aplica topes, valida la regla de liquidacion y el nocional minimo
        ANTES de construir ordenes. Lo que no entra queda en OrderPlan.skipped con el motivo."""

@dataclass(frozen=True, slots=True)
class OrderPlan:
    cancels: tuple[CancelRequest, ...]
    orders: tuple[OrderRequest, ...]      # en el orden en que se mandan
    skipped: tuple[SkippedIntent, ...]
```

### `engine/orders.py` (F4.11, D4.2, D17)

```python
class OrderManager:
    """Une intenciones, ordenes y fills. Codigo de decision compartido (vivo y backtest)."""
    def register(self, plan: OrderPlan, now: Instant) -> None
    def on_events(self, events: Sequence[VenueEvent]) -> list[Intent]     # complementos, salidas que faltan
    def resting_for(self, strategy_id: str, instrument: InstrumentId) -> list[OrderState]
    def exit_state(self, strategy_id: str, instrument: InstrumentId) -> ExitState
```

### `engine/strategies.py` (F4.2, F4.13, invariante 6)

```python
@dataclass(frozen=True, slots=True)
class DecisionContext:
    now: Instant
    view: MarketView
    book: BookSnapshot
    orders: OrderManagerView
    is_last: bool

class Intent: ...   # union: EntryIntent, ExitIntent, AdjustStopIntent, TargetWeightsIntent, CloseAllIntent

class Strategy(ABC):
    id: str
    sleeve: str
    priority: int
    @abstractmethod
    def instruments(self) -> tuple[InstrumentId, ...]
    @abstractmethod
    def timeframes(self) -> Mapping[InstrumentId, tuple[str, ...]]    # lo que hay que cargar (con warmup)
    @abstractmethod
    def prepare(self, frames: Mapping[InstrumentId, Mapping[str, pd.DataFrame]]) -> PreparedSignals
        """Vectorizado sobre los frames `float` que el loop le pasa (los de `feed.frames`). No recibe el feed
        ni las barras exactas, y no guarda los frames: lo que necesite en `decide` lo lee de la vista (D6)."""
    @abstractmethod
    def decide(self, ctx: DecisionContext) -> list[Intent]

class SignalStrategy(Strategy):
    def __init__(self, resolved: ResolvedStrategy, instrument: InstrumentId, *, direction: Direction,
                 entry: EntryPlan, trigger: EntryTrigger, exits: tuple[ExitRule, ...], sizer_key: str) -> None

def build_strategy(config: StrategyConfig, specs: SpecBook) -> Strategy      # despacha por el catalogo de kinds
STRATEGY_KINDS: Mapping[str, Callable[[StrategyConfig, SpecBook], Strategy]]
```

`SignalStrategy.decide` reproduce M1 y M7 del motor semilla: flanco de entrada,
sin reentrada hasta que la condicion se apague, conflicto de dos lados a la vez
(no entra ninguno y cuenta), entrada del lado contrario con posicion abierta =
cierre mas apertura en la misma apertura (`flip`), y las salidas del catalogo.

### `engine/portfolio.py` (FM.4, FM.5, DM3)

```python
class WeightRule(ABC):            # catalogo
    @abstractmethod
    def weights(self, ctx: DecisionContext, signals: PreparedSignals) -> Mapping[InstrumentId, Amount]
class FixedWeights(WeightRule): ...
class FilteredWeights(WeightRule): ...    # cada activo con su condicion `when` (C6): si es falsa, su peso va a caja

class RebalanceCalendar(ABC):
    @abstractmethod
    def due(self, now: Instant, last: Instant | None) -> bool
class Quarterly, Monthly, Never, OnFilterChange(RebalanceCalendar): ...

class ReserveTranche:             # disparador = arbol de reglas, monto = fraccion de la reserva
    def __init__(self, name: str, instrument: InstrumentId, fraction_of_reserve: Amount,
                 trigger: ResolvedTree, fires: FiringPolicy) -> None
class FiringPolicy(ABC): ...      # OncePerRebalance, Every(days)  (C2/C3/C5 y C4 de la propuesta)

class PortfolioStrategy(Strategy):
    def __init__(self, spec: PortfolioSpec, weights: WeightRule, calendar: RebalanceCalendar,
                 reserve: tuple[ReserveTranche, ...], reserve_fraction: Amount,
                 on_deposit: Literal["hold_cash", "invest_by_weights"]) -> None

def rebalance_targets(holdings: Mapping[InstrumentId, Amount], prices: Mapping[InstrumentId, Amount],
                      cash: Amount, weights: Mapping[InstrumentId, Amount], fee: Amount) -> Mapping[InstrumentId, Amount]
    """Cantidades objetivo autofinanciadas: resuelve V' = V - fee x sum|w_i V' - h_i| (seccion 6.3)."""
```

### `engine/loop.py` (F4.1, F4.2, restricciones 1 y 3 del bloque F4)

```python
class TradingLoop:
    def __init__(self, clock: Clock, venue: Venue, ledger: Ledger, strategies: Sequence[Strategy], *,
                 feed: MarketFeed, risk: RiskManager, orders: OrderManager, settings: LoopSettings) -> None
    def run(self) -> LoopOutcome
```

Lo que hace por tick esta en la seccion 5. Lo que **no** hace: no importa
`venue.simulated`, `engine.clock.HistoricalClock` ni `engine.feed.HistoricalFeed`;
no tiene `isinstance` sobre venue, reloj, feed ni estrategia; no tiene una
rama por modo. Un test estatico lo verifica (seccion 6).

### `engine/backtest.py` (composicion)

```python
def run(spec: RunSpec, data: Sequence[InstrumentData]) -> RunResult
    """Arma HistoricalFeed + HistoricalClock + SimulatedVenue + Ledger(MemoryJournal) + estrategias
    + RiskManager + OrderManager + TradingLoop, dentro de money_context(), y corre. Sin estado global:
    dos llamadas en dos procesos con los mismos argumentos dan el mismo RunResult (FM.10)."""
```

Es el unico modulo que conoce las piezas concretas de backtest. El equivalente
de vivo (Fase 6) arma `WallClock + BinanceVenue + LiveFeed` con el mismo loop.

### `engine/results.py` (FM.5, FM.8, F4.12, D15, D21)

```python
@dataclass(frozen=True)
class RunResult:
    run_id: str
    spec_hash: str
    journal: tuple[LedgerEvent, ...]
    decisions: tuple[DecisionRecord, ...]     # lo que se decidio en cada tick, aunque no genere orden
    nav: pd.Series                            # valor cuota float al cierre de cada vela base, etiqueta = apertura
    equity: pd.Series                         # equity float (sube con los aportes)
    units: Amount
    final_equity: Amount
    round_trips: tuple[RoundTrip, ...]
    counters: Mapping[str, int]               # rechazos, salteadas, conflictos, fills despues de hueco, parciales, liq
    spec_book: str
    cost_scenario: str
    fill_model: str

@dataclass(frozen=True, slots=True)
class RoundTrip:                              # de plano a plano, por estrategia e instrumento
    strategy_id: str; instrument: InstrumentId; side: str
    entry_time: Instant; exit_time: Instant; entry_fill_at: Instant; exit_fill_at: Instant
    avg_entry: Amount; avg_exit: Amount; reference_entry: Amount; reference_exit: Amount
    qty: Amount; entry_notional: Amount
    realized: Amount; commissions: Amount; funding: Amount; reason: str
    net_return: float                         # (realized - commissions - funding) / entry_notional, por to_float

def to_contract_trades(result: RunResult, bars: Mapping[InstrumentId, ExactBars]) -> list[dict]
    """Trades en el contrato de backtest/position.py (pasan validate_trade), con precios de referencia.
    Solo para comparar con el motor semilla y para las metricas heredadas."""
```

### `engine/metrics.py` y `engine/segments.py` (FM.8, F4.12, ROADMAP seccion 3)

```python
def run_metrics(result: RunResult) -> dict              # Calmar, CAGR, max DD MTM, Sharpe, tramo plano (de backtest.metrics
                                                        # sobre result.nav), y por operacion: expectativa, profit factor,
                                                        # acierto y payoff juntos, racha maxima de perdidas (sobre round_trips)
def by_period(nav: pd.Series, freq: str = "YE") -> pd.DataFrame       # retorno, max DD, dias, por tramo
def by_label(nav: pd.Series, labels: pd.Series) -> pd.DataFrame       # idem por etiqueta (regimen), tramos no contiguos encadenados
def regime_labels(daily_close: pd.Series, *, window: int = 200, slope_lag: int = 20) -> pd.Series   # D22, sin look-ahead
```

No se reescribe ninguna formula de `backtest/metrics.py`: se importa.

### `config/` (DM3, DM4, D16, FM.1, FM.2, FM.4, FM.5)

- `config/schema.py` (se toca): `StrategySpec` gana `kind: Literal["signal"]`
  (por defecto), `exits: list[ExitSpec] | None`, `entry: Entry | EntrySpec`
  (el texto `"single"`/`"dca"` sigue valiendo), `sizing: SizingSpec`
  (por defecto `fixed_fraction` con `fraction: 1`), `priority: int = 0`,
  `sleeve: str = "default"`, `instrument_symbol: str | None` (por defecto
  `asset + quote`). `risk` se conserva: si `exits` falta, las salidas se derivan
  de `risk` (`sl_pct` → `stop` sobre precio, `tp_pct` → `take_profit exit`) mas
  `signal`; `risk` con algo y `exits` a la vez es error. Validadores nuevos:
  los de DM4, `on: margin` exige `leverage` explicito, `dca` exige su stop
  catastrofico y prohibe un `stop` suelto, `direction: short` exige
  `short_entry` y `short_exit` y deja `buy` y `sell` opcionales (solo con
  `short`; el motor semilla lo sigue rechazando con su `NotImplementedError`).
- `config/portfolio.py` (nuevo): `PortfolioSpec` con `kind: Literal["portfolio"]`,
  `market`, `quote`, `weights`, `rebalance`, `reserve`, `on_deposit`.
- `config/run.py` (nuevo): `RunSpec` (cuenta, sleeves, aportes, venue simulado,
  escenario de costos, modelo de fill, participacion, politica de funding,
  topes de exposicion, ventana, `liquidate_at_end`, `on_gap`, estrategias) y
  `load_run(path) -> RunSpec`. Valida D9 (un instrumento, una estrategia) y que
  los pesos de las carteras respeten los topes.
- `config/loader.py` (se toca): `load_strategy` devuelve un `ResolvedStrategy`
  para `kind: signal` como hoy, y `load_strategy_config(path) -> StrategyConfig`
  (union) para el motor. `resolve()` no cambia. Los arboles de una cartera
  (`when`, `trigger`) se resuelven con el mismo `prepare_rule_cache`.

### `rules/_drawdown.py` (nuevo, paso 17)

Indicador `drawdown_from_high` (rol `dd`: `close / max(high, window) - 1`, con
`window` en velas del timeframe) y reglas `drawdown_below` (`dd <= -dd_pct`) y
`drawdown_above`. Sigue `registrar-indicador` entero: `PARAM_POOL`,
`INDICATOR_SPECS`, fixture de paridad, referencia externa (no hay en TA-Lib: se
verifica contra un calculo ingenuo con un loop, como el VWAP rolling), warmup
(`window`), guard de truncamiento.

### Codigo existente que se toca

| Archivo | Cambio | Por que |
|---|---|---|
| `data/candles.py` | Extraer la lectura a arreglo de `read_candles` a una funcion privada compartida | D5. `read_candles` no cambia su salida |
| `data/resample.py` | `FrameCache` guarda el OHLC y el volumen enteros; `exact(tf) -> pd.DataFrame` en `int64`; `load_frames` lee una vez | D5 |
| `research/holdout.py` | `load_frames_sealed` sin cambios de firma (el cache ya trae enteros); `read_daily_exact_sealed` nueva; el chequeo posterior cubre `exact` | D5, FM.9 |
| `config/schema.py`, `config/loader.py` | Campos y validadores de la seccion 4.6 | DM3, DM4, FM.1, FM.2 |
| `tests/test_holdout_seal.py` | `SCAN_DIRS` suma `src/sr_aurum/engine`, `venue`, `ledger`, `domain` y `scripts/motor` | FM.9 |
| `tests/conftest.py` | `PARAM_POOL` e `INDICATOR_SPECS` del indicador nuevo | Seccion 3 de `CLAUDE.md` |
| `backtest/simple.py`, `position.py`, `metrics.py`, `research/benchmarks.py` | **Nada.** Son la referencia (restriccion 4) | |
| `scripts/exploratorio/*` | **Nada.** El registro del exploratorio 1 no se toca | |

Archivos nuevos fuera de `src/`: `config/venue/assets.yaml`,
`config/venue/instruments.yaml`, `config/venue/costs.yaml`,
`config/venue/snapshots/*.json` **[SANTI]**, `scripts/motor/bench.py`,
`scripts/motor/reproducir_exploratorio.py`,
`docs/research/REPRODUCCION_EXPLORATORIO_1.md` (resultado, paso 23).

---

## 4. DATOS

### 4.1 Que persiste: nada

La Fase 2 no persiste estado. El diario es una lista en memoria (F3.1 en
memoria, segun la tabla de la Fase 2); la persistencia en SQLite, con su DDL,
sus indices y sus migraciones, es de la Fase 5. Por eso **no hay DDL en este
diseño**. Lo que si se fija aca, para que la Fase 5 no tenga que tocar el libro: los
eventos son dataclasses planas e inmutables de tipos simples (`int`, `str`,
`Decimal`, enums), sin referencias a objetos vivos, y `seq` es denso; cada uno
se mapea a una fila sin perder nada. Lo que el research guarda de una corrida
(registro encadenado, trades) lo escriben los scripts del research, como en el
exploratorio 1, no el motor.

Tamaño en memoria de una corrida tipica (5 años de 1h, un instrumento): unos
600 round trips son unos 2.400 eventos de fill y comision, mas 5.500 de funding
(cada 8 h), mas los aportes: menos de 10.000 eventos, del orden de 2 a 3 MB. El
valor cuota por vela son 44.000 `float`. La memoria la domina la carga de velas
de 1m (D5), no el motor.

### 4.2 El libro: estado e invariantes

Estado del `Book` (todo `Decimal` cuantizado salvo donde se dice):

| Campo | Clave | Que es |
|---|---|---|
| `balances` | `(market, asset)` | Saldo de la billetera de ese mercado. En USD-M incluye el margen aislado bloqueado; no incluye el PnL no realizado |
| `positions` | `(strategy_id, instrument)` | `side_sign`, `qty`, `cost_basis` (quote: suma exacta de `qty x precio` de las aperturas menos lo asignado en cierres), `margin` (USD-M), `liq_price` (USD-M), `opened_at`, `round_trip` (id) |
| `totals[sleeve]` | sleeve | `deposits_net`, `realized`, `commissions` (valuadas en quote), `funding` (pagado positivo), `adjustments` |
| `round_trips` | id | Fills y comisiones de cada viaje de plano a plano, para `RoundTrip` |

Invariantes, asertadas por `Ledger.append` despues de **cada** evento (F3.4):

- **I1, conservacion por activo, exacta.** Para cada `(market, asset)`:
  `balance == suma de los flujos de todos los eventos sobre esa clave`. Los
  flujos los calcula una funcion **independiente** de `Book.apply`
  (`invariants.flows(event)`), que lleva su propio acumulado: si `apply`
  actualiza mal un saldo, las dos cuentas difieren. Es la invariante que la Fase 5
  reconcilia contra los saldos del exchange.
- **I2, identidad de PnL** (la invariante 3 de `CLAUDE.md`, generalizada para
  aportes y para spot), por sleeve y total, en la moneda de la cuenta:

  ```
  aportes_netos + PnL_realizado - comisiones - funding + ajustes == capital_libro
  capital_libro = saldos en quote + costo base de las posiciones spot abiertas (polvo incluido)
  ```

  En USD-M el costo base no entra: el margen ya esta en el saldo. `capital_libro`
  no es el equity mark-to-market: es el capital a valor de libro, que es lo que
  la formula de `CLAUDE.md` llama `capital_actual` (el equity es
  `capital_libro + PnL no realizado`). Exacta por construccion de los asientos
  de la tabla de abajo; lo que verifica es que cada evento movio las dos puntas.
- **I3, sin negativos.** Ningun saldo spot negativo; ninguna billetera USD-M con
  saldo total negativo; ninguna posicion con `qty < 0` o `cost_basis < 0`.
  Violarla es `InvariantViolation`; nunca se fuerza a cero (restriccion 2 de la
  bloque F3).
- **I4, posiciones.** La cantidad de cada posicion es la suma con signo de sus
  fills; en spot, el saldo del activo base es la cantidad de la posicion mas el
  polvo atribuido (D9 hace que el activo base tenga un solo dueño).

Asientos (lo que `apply` hace con cada evento; `s` signo del fill, `q`
cantidad, `p` precio, `B` costo base asignado con `Rule.SPLIT`):

| Evento | Spot | USD-M |
|---|---|---|
| `Deposit` / `Withdrawal` | saldo quote ±; `deposits_net` ± | igual, en la billetera USD-M |
| `Transfer` | saldo origen -, destino + (neto cero) | igual |
| `Fill` que abre o aumenta (en spot, una compra; en USD-M, de cualquier lado) | quote `- q p` (`Rule.CHARGE` si no es exacto); base `+ q`; `cost_basis += q p` | `cost_basis += q p`; `margin += margen del aumento`; saldo sin cambio |
| `Fill` que reduce o cierra (en spot, una venta) | quote `+ q p` (`Rule.CREDIT`); base `- q`; `cost_basis -= B`; `realized += q p - B` | `realized += s_pos x (q p - B)` (`s_pos` el lado de la posicion); saldo `+= ` eso; `cost_basis -= B`; margen liberado proporcional |
| `Commission` en quote | saldo quote `-` monto; `commissions += ` monto | igual |
| `Commission` en base (spot, D11) | saldo base `-` monto; `cost_basis -= valued_quote`; `commissions += valued_quote` | no existe (USD-M cobra en USDT) |
| `FundingPayment` | no existe (FM.6) | saldo `-` monto (positivo = pagado); `funding += ` monto |
| `Liquidation` | no existe | cierre a `LP` como un `Fill`, y el margen restante como `Commission` de liquidacion (D8) |
| `Adjustment` | saldo `±`; `adjustments ±` | igual |

Rechazos de `apply` (`LedgerError`, nunca silenciosos): `Fill` con cantidad
cero o negativa, precio no positivo, `role` que no coincide con lo que el fill
hace a la posicion (un `CLOSE` que no deja plano, un `REDUCE` que da vuelta el
lado), `Commission` cuyo `fill_trade_id` no existe, evento de una estrategia
sobre un instrumento que no es suyo (D9). El evento rechazado **no** queda en el
diario: `Ledger.append` aplica sobre el libro primero y agrega al diario solo si
cierra; si el libro quedo a medio aplicar, se reproyecta desde el diario (no hay
`except` que siga como si nada).

### 4.3 Ordenes, fills y specs

Estan en la seccion 3 (`OrderRequest`, `OrderState`, `VenueFill`,
`InstrumentSpec`, `MarginBracket`, `CostModel`). Dos notas de datos:

- Los precios del venue simulado viven como `int64` en 1e-8 mientras recorre
  velas (D23) y pasan a `Decimal` con `from_scaled` al emitir un fill. Los
  niveles de stop y take profit se calculan en `Decimal`, se cuantizan al tick
  y se guardan tambien como entero en 1e-8 para comparar contra la vela.
- `VenueFill.reference_price` es el precio de la vela que uso el modelo
  (apertura o nivel) antes de slippage y cuantizacion. Solo sirve para comparar
  contra el motor semilla; el libro usa `price`.

### 4.4 Lo que el loop registra que no es dinero

`DecisionRecord(at, strategy_id, instrument, kind, detail)`: cada intencion,
cada intencion salteada o reducida con su motivo, cada conflicto, cada
movimiento de stop. Es lo que se compara en el guard de look-ahead y en el
simulador de vivo, y lo que en la Fase 6 se compara contra el vivo (tracking
error).

### 4.5 Archivos de configuracion nuevos

`config/venue/assets.yaml`:

```yaml
# Precision de saldo por activo (DM1). Fuente: exchangeInfo [VERIFICAR] (Binance usa 8 decimales en saldos).
assets:
  USDT: {precision: "0.00000001"}
  BTC:  {precision: "0.00000001"}
  ETH:  {precision: "0.00000001"}
  PAXG: {precision: "0.00000001"}
  SOL:  {precision: "0.00000001"}
  XRP:  {precision: "0.00000001"}
  DOGE: {precision: "0.00000001"}
```

`config/venue/instruments.yaml` (valores de ejemplo, todos **[VERIFICAR]** contra
la foto de `exchangeInfo`):

```yaml
instruments:
  - id: {market: spot, symbol: BTCUSDT}
    base: BTC
    quote: USDT
    group: crypto
    tick_size: "0.01"
    step_size: "0.00001"
    min_qty: "0.00001"
    min_notional: "5"
    valid_from: 2017-08-17T00:00:00Z
    source: "snapshot:exchangeInfo_spot_2026-10-xx.json"
  - id: {market: usdm_perp, symbol: BTCUSDT}
    base: BTC
    quote: USDT
    group: crypto
    tick_size: "0.10"
    step_size: "0.001"
    min_qty: "0.001"
    min_notional: "5"
    valid_from: 2019-09-08T00:00:00Z
    valid_to: 2023-11-01T00:00:00Z          # [VERIFICAR] fecha exacta del cambio
    source: "manual:ROADMAP.md seccion 2 y anuncio de Binance [VERIFICAR]"
    brackets:
      - {notional_cap: "50000", mmr: "0.004", maint_amount: "0", max_leverage: 125}
      # ... resto de los tramos, transcriptos [SANTI] [VERIFICAR]
  - id: {market: usdm_perp, symbol: BTCUSDT}
    # misma fila con min_notional "100" desde 2023-11-01
  - id: {market: spot, symbol: PAXGUSDT}
    base: PAXG
    quote: USDT
    group: gold
    tick_size: "0.01"
    step_size: "0.0001"
    min_qty: "0.0001"
    min_notional: "5"
    valid_from: 2020-01-01T00:00:00Z
    source: "snapshot:..."
```

Validacion al cargar: tramos de un mismo instrumento sin solaparse y sin
huecos entre `valid_from` y `valid_to`; `tick_size`, `step_size` y
`min_notional` positivos; brackets crecientes; `group` en el catalogo del
`RunSpec`.

`config/venue/costs.yaml` (D13):

```yaml
scenarios:
  exploratorio:          # el de config/research/exploratorio.yaml, costos.base
    spot:      {maker: "0.0010", taker: "0.0010", fee_asset: quote, slippage_bps: "5", pays_funding: false}
    usdm_perp: {maker: "0.0010", taker: "0.0010", fee_asset: quote, slippage_bps: "5", pays_funding: true}
  sensibilidad:          # costos.sensibilidad
    spot:      {maker: "0.0020", taker: "0.0020", fee_asset: quote, slippage_bps: "10", pays_funding: false}
    usdm_perp: {maker: "0.0020", taker: "0.0020", fee_asset: quote, slippage_bps: "10", pays_funding: true}
  reproduccion:          # para comparar contra el motor semilla (seccion 6.3): todo el costo como comision, sin slippage
    spot:      {maker: "0.0015", taker: "0.0015", fee_asset: quote, slippage_bps: "0", pays_funding: false}
    usdm_perp: {maker: "0.0015", taker: "0.0015", fee_asset: quote, slippage_bps: "0", pays_funding: true}
  # binance_vigente y binance_sin_promo: [SANTI] (D13)
```

### 4.6 Cambios al schema YAML de estrategias, con ejemplos

Lo que ya existe sigue valiendo: `dev_smoke.yaml` y cada celda del
pre-registro del exploratorio cargan igual y dan el mismo `ResolvedStrategy`
(test de regresion, seccion 6).

**Salida combinada: stop, take profit o señal, lo primero que llegue** (FM.1):

```yaml
strategy_id: rsi_rebote_tp
asset: BTC
quote: USDT
market: usdm_perp
direction: both
sizing: {kind: fixed_fraction, fraction: "1"}
exits:
  - {kind: stop, pct: "0.05", on: price}
  - {kind: take_profit, pct: "0.03", mode: exit}   # limite maker en reposo
  - {kind: signal}                                  # el arbol sell / short_exit
buy:   {rule: rsi_oversold_reversal, params: {timeframe: "1h", rsi_period: 14, rsi_os: 30}}
sell:  {rule: rsi_overbought, params: {timeframe: "1h", rsi_period: 14, rsi_ob: 55}}
short_entry: {rule: rsi_overbought_reversal, params: {timeframe: "1h", rsi_period: 14, rsi_ob: 70}}
short_exit:  {rule: rsi_oversold, params: {timeframe: "1h", rsi_period: 14, rsi_os: 45}}
```

**Take profit que sube el stop y sigue esperando la señal** (FM.1, D18.1):

```yaml
exits:
  - {kind: stop, pct: "0.05", on: price}
  - {kind: take_profit, pct: "0.03", mode: lock_stop}   # al tocar +3%, el stop pasa a +3% desde la vela siguiente
  - {kind: signal}
```

**Señal con ganancia → stop debajo del precio, con trinquete** (FM.1, D18.2):

```yaml
exits:
  - {kind: stop, pct: "0.05", on: price}
  - {kind: signal, on_profit: {trail_stop_offset_pct: "0.01"}}   # con ganancia: stop a cierre x 0,99; sin ganancia: sale
```

**Apalancamiento con stop sobre el margen** (FM.2, eje de research, DM4):

```yaml
market: usdm_perp
leverage: 3
sizing: {kind: fixed_fraction, fraction: "1"}      # margen = equity del sleeve; nocional = 3 x margen
exits:
  - {kind: stop, pct: "0.15", on: margin}          # = 5% sobre el precio a 3x; liquidacion ~33%: 5% x 3 <= 33%, pasa la regla
  - {kind: signal}
```

**Sizing por riesgo con apalancamiento derivado** (F4.4, F4.8):

```yaml
market: usdm_perp
sizing: {kind: risk, risk_pct: "0.01", max_leverage: 5}   # sin `leverage`: lo deriva el riesgo
exits:
  - {kind: stop, pct: "0.02", on: price}
```

**DCA** (F4.5):

```yaml
entry: {kind: dca, rungs: 4, step_pct: "0.03", weights: ["1", "1", "1", "1"], catastrophic_stop_pct: "0.03"}
exits:
  - {kind: take_profit, pct: "0.04", mode: exit}   # sobre el precio medio
  - {kind: signal}
```

**Estrategia de cartera con reserva y rebalanceo trimestral** (FM.4, DM3; la
reserva de 20% en dos tramos de 10%, correccion de Santi):

```yaml
kind: portfolio
strategy_id: cartera_btc_oro_reserva20
market: spot
quote: USDT
sleeve: default
weights:                                  # el resto (0.2) es la reserva en caja
  BTCUSDT: "0.4"
  PAXGUSDT: "0.4"
rebalance: {every: quarter}               # primer cierre diario de cada trimestre calendario; repone la reserva
reserve:
  fraction: "0.2"
  tranches:
    - name: btc_caida_30
      symbol: BTCUSDT
      fraction_of_reserve: "0.5"          # primer tramo: 10% del equity
      trigger: {rule: drawdown_below, params: {timeframe: "1d", dd_window: 365, dd_pct: 0.30}}
      fires: once_per_rebalance
    - name: btc_caida_50
      symbol: BTCUSDT
      fraction_of_reserve: "0.5"          # segundo tramo, por si sigue cayendo
      trigger: {rule: drawdown_below, params: {timeframe: "1d", dd_window: 365, dd_pct: 0.50}}
      fires: once_per_rebalance
on_deposit: invest_by_weights
```

Un tramo que se dispara con la reserva ya gastada se saltea y queda en el
registro de decisiones; la reserva se repone solo al rebalancear. El goteo (C4)
es un tramo con otra politica de disparo:

```yaml
    - name: oro_goteo
      symbol: PAXGUSDT
      fraction_of_reserve: "0.125"        # un octavo de la reserva por semana, mientras siga abajo
      trigger: {rule: drawdown_below, params: {timeframe: "1d", dd_window: 365, dd_pct: 0.20}}
      fires: {every_days: 7}
```

**Filtro lento por activo (C6)**:

```yaml
kind: portfolio
strategy_id: filtro_sma200
market: spot
weights:
  BTCUSDT:  {weight: "0.5", when: {rule: sma_above, params: {timeframe: "1d", sma_period: 200}}}
  PAXGUSDT: {weight: "0.5", when: {rule: sma_above, params: {timeframe: "1d", sma_period: 200}}}
rebalance: {every: quarter, also_on_filter_change: true}
```

**La corrida, con aportes** (FM.5, `config/run.py`; el research la arma en
codigo desde su pre-registro, el YAML es para corridas sueltas):

```yaml
run_id: ejemplo_aportes
account:
  quote: USDT
  initial: "1000"
  contributions: {amount: "100", every: month, day: 1, at_utc: "00:00", from: 2019-01-01, to: 2023-09-30}
sleeves: {default: "1"}
venue:
  spec_book: real                         # real | neutral (D24)
  cost_scenario: exploratorio
  fill_model: {kind: pessimistic, penetration_bps: "5", stop_slippage_bps: "10"}
  participation: "0.10"
  funding_pricing: candle_open
  entry_buffer_bps: "50"
exposure_caps:
  - {group: crypto, max_fraction: "1"}
window: {trade_start: 2019-01-01T00:00:00Z, end: 2023-10-01T00:00:00Z}
liquidate_at_end: false
strategies:
  - config/strategies/cartera_btc_oro_reserva20.yaml
```

---

## 5. FLUJO

### 5.1 Antes del primer tick

1. El research carga los datos **solo por el sello** (FM.9):
   `holdout.load_frames_sealed(...)` (frames `float` para indicadores y
   `FrameCache.exact(base_tf)`, que se convierte con `ExactBars.from_scaled_frame`,
   para el venue), `holdout.read_funding_sealed`
   (tasas enteras) y, para el oro, `holdout.read_daily_exact_sealed`. Arma un
   `InstrumentData` por instrumento.
2. `engine.backtest.run(spec, data)` abre `money_context()`, carga el
   `SpecBook` (`load_spec_book` o `neutral_spec_book`, D24) y el escenario de
   costos, construye las estrategias con `build_strategy` (catalogo por `kind`)
   y valida el `RunSpec` contra los datos (cada instrumento de cada estrategia
   tiene su `InstrumentData`; funding presente en todo perpetuo real, D12).
3. Arma `HistoricalFeed(data)`, `HistoricalClock(feed, trade_start, end)`,
   `SimulatedVenue(feed, specs, costs, fill_model, ...)` con el
   `build_cash_schedule(...)`, `Ledger(MemoryJournal())`, `RiskManager`,
   `OrderManager` y `TradingLoop`.
4. `TradingLoop.run()` llama `feed.refresh(primer_tick)` y
   `strategy.prepare({i: feed.frames(i) for i in strategy.instruments()})`
   para cada estrategia (y otra vez cada vez que `feed.generation()` cambia,
   que en backtest no pasa): indicadores (`populate_indicators`) y arboles
   (`evaluate_tree`) sobre todo el frame, warmup incluido, como el motor
   semilla (M6). Las señales quedan en `PreparedSignals`, detras de la
   `MarketView`.

### 5.2 Una vela de punta a punta (tick `T`, un perpetuo de BTC en 1h)

Sea la vela base etiquetada `L` (abre en `L`, cierra en `T = L + 1h`).

1. **Reloj.** `HistoricalClock.ticks()` entrega `Tick(at=T, closing=(BTC,), is_last=False)`.
2. **Venue: todo lo que paso hasta antes de decidir.** El loop llama
   `venue.poll(T)`. El `SimulatedVenue` procesa, en orden de clave `(instante,
   fase)` (D7), todo lo pendiente con clave `< (T, DECISION)`:
   - `(L, OPEN_FILL)`: las ordenes de mercado decididas al cierre anterior
     llenan en `open[L]` (F4.3), con `slippage_bps` hacia el lado adverso,
     cuantizado al tick; la comision sale de `cost.commission` con su activo.
     Las compras spot por monto calculan la cantidad con el precio del fill
     (D19). Con tope de participacion, llenan hasta el tope y el resto vence
     (D4.2).
   - `(E, FUNDING)` para cada evento con `L <= E < T`: monto
     `-s x Q x P_ref x tasa` (D12) sobre la posicion **despues** de los fills de
     la apertura `L`.
   - `(T, INTRABAR)`: las ordenes en reposo contra el rango de la vela `L`, en
     enteros: primero la liquidacion y el stop (D8), despues el take profit y
     los limites; si el stop y el take profit se tocan en la misma vela, **gana
     el stop** (F4.7) y el take profit se cancela. El modelo de fill
     (`FillModel.stop_fill`, `limit_fill`) da el precio. Hora del fill: `T`.
   - `(T, CASH)`: los aportes y retiros programados para `T` (el venue los
     emite en `poll` porque su clave es menor que `(T, DECISION)`).

   Devuelve `VenueFill`, `VenueFunding`, `VenueLiquidation`,
   `VenueCashMovement` y `VenueOrderUpdate`, en ese orden de claves.
3. **Al libro.** Por cada evento, `TradingLoop._to_ledger(event)` lo traduce a
   uno o dos eventos del libro (`Fill` + `Commission`, `FundingPayment`,
   `Liquidation`, `Deposit`) con `sleeve` y `strategy_id` del `OrderTag`, y
   `ledger.append(...)` los aplica: `Book.apply`, despues `check_conservation`,
   `check_pnl_identity`, `check_no_negative` (F3.4). Una violacion es
   `InvariantViolation` y la corrida termina con esa excepcion: no hay
   `except` alrededor.
4. **Ordenes.** `OrderManager.on_events(events)` actualiza el estado de cada
   orden, cierra round trips y devuelve las intenciones que el venue genero
   (complementos de parciales, D4.2).
5. **Valuacion.** `book.mark(precios de cierre <= T)` da el equity
   mark-to-market (F4.12, FM.8); el loop agrega la fila `L` al valor cuota (D15).
6. **Aportes.** Si hubo `VenueCashMovement` en `T`, las cuotas nuevas se
   emiten al valor cuota del paso 5.
7. **Decision.** `feed.refresh(T)` (no hace nada en backtest), y para cada
   estrategia `strategy.decide(DecisionContext(now=T, view=feed.view(T), ...))`.
   `SignalStrategy` lee la señal de la vela `L` (cerrada) por la vista; corre
   el catalogo de salidas sobre la posicion abierta (`ExitRule.on_close`:
   tocar el take profit en `lock_stop` sube el stop, la señal con ganancia
   pone el trinquete, la señal sin ganancia sale a mercado) y el de entradas
   (flanco, conflicto, `flip`). Cada intencion queda en el registro de
   decisiones.
8. **Riesgo.** `risk.plan(intents, book.snapshot(), view, T)`: ordena (D4.4),
   dimensiona con el sizer de cada estrategia, aplica el tope del bloque cripto
   (F4.6), deriva o valida el apalancamiento y la regla de distancia a
   liquidacion (F4.8, `margin.check_stop_vs_liquidation`), cuantiza
   (`quantize_qty`, `quantize_price`) y descarta lo que queda bajo el nocional
   minimo. Arma `OrderRequest`s con `build_client_order_id` (D17).
9. **Envio.** El loop manda las cancelaciones y despues las ordenes, en el
   orden del plan: `venue.cancel_order(...)`, `venue.place_order(...)`. El
   `SimulatedVenue` valida como el exchange (`validate_order`, saldo, duplicado)
   y las encola para `(T, OPEN_FILL)`. **Una entrada viaja con sus ordenes
   hijas** (`OrderRequest.attached`): el stop y el take profit que piden las
   salidas del catalogo (`ExitRule.on_open`), expresados como distancia
   relativa al fill. Al llenar la entrada, el venue calcula cada nivel con
   `venue.base.attached_level(fill_price, offset, sign, spec)` (cuantizado con
   `Rule.ADVERSE_LEVEL` o `FAVORABLE_LEVEL`) y las deja en reposo **desde la
   misma vela de entrada**: el fill es su apertura y toda la vela ocurre
   despues, como en el motor semilla. En Binance (Fase 4) el adaptador manda las
   hijas apenas llega el fill, con la misma funcion.
10. **Siguiente tick.** El fill de la entrada aparece en el `poll` del tick
    `T + 1h`, con clave `(T, OPEN_FILL)`, y si el stop salto en esa misma vela,
    tambien su fill, con clave `(T + 1h, INTRABAR)`.
11. **Ultimo tick.** Con `is_last`, las estrategias con
    `liquidate_at_end` piden cerrar todo; el venue llena al ultimo cierre
    (D14); el loop hace un `poll` final y asierta las invariantes una vez mas
    (F4: "la invariante del ledger se cumple al final de todo backtest").

### 5.3 Una cartera en el dia de rebalanceo

1. Tick `T` = cierre de la vela diaria del primer dia del trimestre.
2. `PortfolioStrategy.decide`: `RebalanceCalendar.due(T, ultimo)` es verdadero;
   pesos de `WeightRule` (con los filtros `when` evaluados en `T`); la reserva
   vuelve a su fraccion. Devuelve un `TargetWeightsIntent`.
3. `risk.plan`: `rebalance_targets` resuelve las cantidades objetivo
   autofinanciadas con la comision del escenario (seccion 6.3) y las convierte
   en ventas primero y compras despues (D4.4); una diferencia bajo el nocional
   minimo no se opera (la deriva queda y se anota).
4. Los fills llegan en el `poll` del dia siguiente, a la apertura.
5. Un tramo de reserva cuyo disparador (`drawdown_below`, evaluado por el arbol
   en `T`) se prende genera una compra por monto de `fraction_of_reserve` x
   reserva inicial del periodo, si queda reserva.

### 5.4 Un aporte

1. `CashSchedule` tiene `(T_aporte, deposit, spot, USDT, 100)`.
2. En el `poll` del tick `T >= T_aporte` el venue lo emite como
   `VenueCashMovement`; el libro asienta `Deposit` (I1 e I2 se mueven las dos
   puntas). Si `T_aporte` no coincide con un cierre, entra en el primer tick
   posterior y las cuotas se emiten al valor cuota de ese tick.
3. Con `on_deposit: invest_by_weights`, la cartera pide una compra por los pesos
   con el monto del aporte; con `hold_cash`, queda en caja hasta el rebalanceo.

### 5.5 Caminos de error

| Caso | Que pasa | Donde |
|---|---|---|
| **Orden bajo el nocional minimo** | `RiskManager.plan` la saltea antes de construirla y anota `SkippedIntent(reason=BELOW_MIN_NOTIONAL)`; si una orden llegara igual al venue (bug del riesgo), `validate_order` levanta `OrderRejected` y la corrida se cae: es un error de codigo, no de mercado | `risk.plan`, `instruments.validate_order` |
| **Cantidad que no esta en el paso o precio fuera del tick** | Imposible por construccion (`quantize_*`); si pasa, `OrderRejected` | idem |
| **Liquidacion** | En `INTRABAR`: si la apertura esta pasada `LP`, o si el extremo adverso toca `LP` antes que un stop (solo sin stop o con un stop mas lejano, que la regla de distancia impide al entrar), el venue emite `VenueLiquidation`; el libro asienta el cierre a `LP` y el margen restante como comision de liquidacion (D8). La estrategia queda plana; la proxima entrada necesita un flanco nuevo | `SimulatedVenue`, `margin.liquidation_price`, `Book.apply` |
| **Stop y take profit en la misma vela** | Gana el stop (F4.7), en los dos modelos de fill; el venue cuenta cuantas veces paso (riesgo de la propuesta 2, seccion 11) | `SimulatedVenue`, contador `stop_tp_same_candle` |
| **Fondos insuficientes** | Spot: no pasa con compras por monto (D19); una venta mayor al saldo es imposible porque `quantize_qty` redondea hacia abajo y el riesgo vende a lo sumo el saldo. USD-M: si el margen no alcanza a la apertura, el venue responde `REJECTED(INSUFFICIENT_MARGIN)` en el `OrderAck`; el loop lo anota y no reintenta (la señal se perdio, como en vivo) | `SimulatedVenue.place_order` / `OPEN_FILL` |
| **Hueco de datos** | El reloj salta los buckets vacios; la orden pendiente llena en la apertura de la proxima vela con `after_gap = true`; las ordenes en reposo se resuelven con la regla de gap; el funding del hueco se cobra igual (D20) | `HistoricalClock`, `SimulatedVenue` |
| **Regla de distancia a liquidacion violada** | `risk.plan` saltea la entrada (`LIQUIDATION_DISTANCE`) o, con `risk`, baja el apalancamiento derivado si eso la cumple sin pasar el margen disponible | `risk.plan`, `margin` |
| **`clientOrderId` repetido** | El venue responde `REJECTED(DUPLICATE_CLIENT_ORDER_ID)`; con D17 solo pasa si el loop reenvia la misma decision, que es justo lo que F2.2 quiere atrapar | `SimulatedVenue.place_order` |
| **Un `float` entra a una cuenta de dinero** | `FloatOperation` levanta dentro de `money_context()` | `domain/money.py` |
| **El libro no cierra** | `InvariantViolation` con el evento, la clave y las dos cuentas; la corrida termina | `ledger/invariants.py` |
| **Una estrategia pide un valor posterior a `now`** | `LookAheadError` | `MarketView` |
| **Funding con `mark_price` pedido y ausente** | Error al llegar a ese evento, no un respaldo a la apertura (D12) | `MarkPricePricing` |

### 5.6 Reinicio (preparacion de F3.10)

En memoria, un "reinicio" es: tirar el `Book` y reconstruirlo con
`Ledger.replay(journal)` a mitad de la corrida, y seguir. El venue simulado no
se reinicia (es el exchange, la fuente de verdad: invariante 4). Un test corre
la misma corrida con un reinicio forzado en un tick al azar y exige el mismo
`RunResult` (seccion 6). La reconstruccion desde el exchange y la conciliacion
son de la Fase 5.

---

## 6. TESTS

Archivos nuevos: `tests/test_money.py`, `tests/test_venue_instruments.py`,
`tests/test_venue_margin.py`, `tests/test_venue_cost.py`,
`tests/test_venue_simulated.py`, `tests/test_ledger_book.py`,
`tests/test_ledger_properties.py`, `tests/test_engine_clock_feed.py`,
`tests/test_engine_exits.py`, `tests/test_engine_risk.py`,
`tests/test_engine_loop.py`, `tests/test_engine_lookahead.py`,
`tests/test_engine_reproduces_seed.py`, `tests/test_engine_portfolio.py`,
`tests/test_engine_results_metrics.py`, `tests/test_engine_speed.py`,
`tests/test_config_engine_yaml.py`, y los helpers `tests/helpers_engine.py`
(velas enteras sinteticas, `IncrementalFeed`, un `RunSpec` minimo).

**Ningun test toca `data/` ni la red.** Las velas son sinteticas, como en
`tests/helpers_backtest.py`, pero en enteros escalados.

**H** marca property tests con `hypothesis`, con la razon. Todo test que corre
el motor entero pasa por un fixture que, al terminar, verifica
`check_conservation`, `check_pnl_identity` y `check_no_negative` sobre el libro
final y sobre `Ledger.replay(journal)`: "la invariante se verifica despues de
cada evento en todos los tests" (F3, criterio) no depende de que cada test se
acuerde.

### 6.1 Tabla

| Test | Propiedad que protege | Falla real que atrapa |
|---|---|---|
| **money** | | |
| `test_from_scaled_is_exact` **H** (enteros con signo hasta 9e18, exponentes -8 y -2). Property: el espacio de enteros es enorme y el error tipico aparece en los bordes (cero, negativos, potencias de 10) | F2.4: entero del store → `Decimal` digito a digito | Conversion que pasa por `float` en el camino |
| `test_float_raises_inside_money_context` (constructor, suma, comparacion, `numpy.float64`) | Invariante 2: un `float` en una cuenta de dinero levanta | Un `float(...)` "provisorio" en el riesgo o en el venue |
| `test_money_context_is_local` (el contexto global queda igual despues de una corrida; dos hilos con contextos distintos) | FM.10, sin estado global | Un `getcontext().prec = ...` que cambia el resultado de la corrida siguiente en el mismo proceso |
| `test_quantize_rules` (cada `Rule` con signo + y -, paso no potencia de 10) | Direccion de redondeo declarada (DM1, F2.5) | Un stop redondeado hacia la entrada; una comision redondeada a favor |
| `test_config_number_goes_through_repr` | D16 | `Decimal(0.05)` = 0,05000000000000000277 en un nivel de stop |
| **instruments, margin, cost** | | |
| `test_quantized_sell_never_exceeds_balance` **H** (saldos y pasos al azar). Property: es el criterio de aceptacion del bloque F2 y el contraejemplo vive en combinaciones raras de paso y saldo | F2.5 | Vender mas de lo que hay por redondear hacia arriba |
| `test_validate_order_rejects_before_sending` (bajo minimo, fuera de paso, fuera de tick, simbolo inexistente) | F2.6 | Una orden que Binance rechazaria llega al venue |
| `test_spec_book_picks_the_row_by_date` y `test_overlapping_or_gapped_rows_are_rejected` | DM2 | El minimo de 100 USDT aplicado a 2020, o una fecha sin spec que cae en un default |
| `test_missing_spec_is_an_error_not_neutral` | D24 | Un instrumento sin spec real corre con specs neutrales sin aviso |
| `test_parse_exchange_info_fails_loud` (campo faltante, tipo raro, filtro ausente, respuesta vacia) | F2.7 | Un `.get(..., 0)` que convierte un parseo roto en un nocional minimo de cero |
| `test_snapshot_matches_yaml` (paso 24, cuando exista la foto) | DM2: la fila vigente del YAML es la de la foto | Un paso de cantidad transcripto mal a mano |
| `test_liquidation_price_cases` (largo y corto, L = 1, 3, 5, 10, con `cum`; numeros calculados a mano en el test con la formula de D8) | FM.2 | Signo invertido en el corto; `mmr` aplicado sobre el margen en vez del nocional |
| `test_liquidation_rule_matches_roadmap_table` (3x → stop maximo ~11%, 5x ~6,6%, 10x ~3,3%, con la diferencia de la formula declarada) | Regla del roadmap | Factor 3 aplicado al reves |
| `test_commission_asset_spot_received_and_perp_quote` | F3.6, D11 | Comision de una compra spot cobrada en USDT cuando es BTC |
| **ledger** | | |
| `test_invariants_hold_after_every_event` **H**, con el generador completo de F3.12: aportes, retiros, transferencias, fills de apertura, aumento, parcial, parcial de parcial, cierre, `flip` en dos fills, comisiones en quote, en base y en un tercer activo (con valuacion), comision mayor que el resultado, funding de los dos signos, liquidacion, ajustes, **cantidad cero** (rechazada), **reloj desordenado** (`at` no monotono) y **reinicios** (replay en un punto al azar y seguir). Property: la secuencia es el espacio de busqueda; ningun ejemplo a mano cubre "parcial de una parcial con comision en BTC despues de un funding negativo y antes de un reinicio" | F3.4, F3.12 | Un asiento que mueve una punta y no la otra; una comision en base que no baja el costo base |
| `test_replay_equals_incremental` **H** (mismo generador) | F3.3: el estado es proyeccion del diario | Estado que depende de algo fuera del diario (un cache, el orden de un dict) |
| `test_rejected_event_leaves_journal_and_book_unchanged` (cantidad cero, `role` incoherente, comision sin fill) | F3.1, restriccion 3 del bloque F3 | Un evento malo que queda a medio aplicar |
| `test_negative_balance_raises_never_clamps` | Restriccion 2 del bloque F3 | Un `max(0, ...)` que esconde una venta de mas |
| `test_journal_has_no_mutation_api` (introspeccion: ningun metodo publico de `MemoryJournal` salvo `append`, `__iter__`, `since`, `__len__`; eventos `frozen`) | F3.1 | Un `journal[i] = ...` "para corregir" |
| `test_conservation_uses_an_independent_tally` (se inyecta un `Book` con un asiento roto; la invariante lo ve) | I1 compara contra otra cuenta, no contra si misma | Una invariante que recalcula con el mismo codigo que verifica |
| `test_pnl_identity_per_sleeve_and_total` | I2, D10 | Un aporte repartido entre sleeves que no suma |
| `test_fiscal_fields_present_on_every_fill` | F3.11 | Una operacion sin activo de comision |
| `test_funding_sign_by_side_and_rate` (largo con tasa positiva paga; corto cobra; tasa negativa al reves) | F3.7 | Signo del funding invertido en el corto |
| `test_no_bare_except_in_money_packages` (escaneo estatico de `domain`, `venue`, `ledger`, `engine`: ni `except:` ni `except Exception` sin re-raise) | Restriccion 3 del bloque F3, `CLAUDE.md` seccion 7 | El `except` que en Aurum se tragaba el error de persistencia |
| **venue simulado** | | |
| `test_venue_implements_the_whole_interface` | F2.1 | Un metodo de la interfaz sin implementar que recien explota en la Fase 4 |
| `test_market_order_fills_at_next_open` | F4.3 | Fill al cierre de la vela que decide (el sesgo optimista del motor viejo) |
| `test_stop_wins_tie_with_take_profit` (los dos modelos de fill, largo y corto) | F4.7 | Take profit tomado en una vela donde tambien pego el stop |
| `test_stop_gap_fills_at_open` y `test_tp_gap_fills_at_level` (largo y corto) | Regla de gap (M3) | Stop llenado en su nivel cuando la vela abrio peor |
| `test_stop_touching_exact_level_fills` | Deuda del motor semilla resuelta (`CLAUDE.md` seccion 5: el ulp) | Comparacion en `float` que deja un stop sin llenar |
| `test_attached_orders_protect_the_entry_candle` | 5.2 paso 9 | Vela de entrada sin stop (la hija activada un tick tarde) |
| `test_pessimistic_limit_needs_penetration` y `test_optimistic_and_pessimistic_differ` (serie construida donde el take profit se toca justo) | F4.10, criterio de aceptacion | Dos modos que dan lo mismo y no sirven para detectar artefactos de ejecucion |
| `test_partial_fill_and_complement_change_average_price` (tope de participacion, complemento al tick siguiente, `-c1`) | F4.11, D4.2 | Precio medio de la orden en vez del de los fills |
| `test_exit_complements_until_flat` | D4.2 | Posicion que queda abierta con un remanente de salida abandonado |
| `test_funding_phase_rules` (evento en la apertura de entrada se cobra; en la apertura de salida por señal, no; dentro de una vela con stop, si; en el cierre de esa vela, no) **H** sobre la posicion del evento dentro de la tenencia. Property: es la regla de M8 escrita como orden de claves, y los bordes son el riesgo | D7, F3.7, F4.9 | Funding cobrado una vela de mas o de menos; un evento futuro aplicado antes (invariante 1) |
| `test_spot_rejects_short_and_leverage` y `test_spot_never_pays_funding` | FM.6 | Un corto en spot que el exploratorio permitia sobre un perpetuo sintetico |
| `test_synthetic_perp_requires_declared_no_funding` | D12, M8 | Un perpetuo real corrido sin funding por olvido |
| `test_liquidation_loses_isolated_margin` y `test_liquidation_through_a_gap` | D8 | Liquidacion que pierde solo hasta el stop |
| `test_duplicate_client_order_id_is_rejected` | F2.2 en la firma, D17 | Un reintento que abre una segunda posicion |
| `test_insufficient_margin_is_rejected_and_logged` | 5.5 | Una orden sin margen que llena igual |
| `test_quote_amount_buy_never_lacks_balance` **H** (precio de apertura al azar contra el cierre de decision) | D19 | Compra spot rechazada porque el precio subio entre el cierre y la apertura |
| `test_gap_fill_is_flagged` | D20 | Una orden que cruza un hueco de dias sin que nadie lo sepa |
| `test_market_order_at_end_fills_at_last_close` | D14 | Posicion que queda abierta al final sin valuar su salida |
| **engine** | | |
| `test_journal_is_truncation_invariant` **H** sobre el punto de corte: correr sobre velas `[:k]` y sobre todas; los eventos y decisiones con clave `< (cierre de k, DECISION)` son identicos, salvo el `end` del corte. Property: el corte es el espacio; es el guard de look-ahead del motor entero (criterio de aceptacion, invariante 1) | Ninguna decision cambia al agregar velas posteriores | Una salida que mira la vela siguiente; un nivel que usa el maximo de toda la serie; un sizer que lee el precio de la apertura que todavia no paso |
| `test_incremental_feed_matches_batch` (simulador de vivo, D6) para una estrategia de señales con dos timeframes y una cartera | Invariante 6, criterio del bloque F4 | `prepare` que depende de cuanta historia hay; un indicador que en vivo ve una vela menos |
| `test_view_refuses_the_future` | D6 | Acceso por indice a la serie entera desde `decide` |
| `test_every_catalog_entry_is_in_the_lookahead_guard` (inventario: cada clase de `EXIT_RULES`, `ENTRY_PLANS`, `ENTRY_TRIGGERS`, `SIZERS`, reglas de peso, calendarios y politicas de tramo aparece en alguna estrategia de `test_journal_is_truncation_invariant`) | Invariante 1 sobre lo que se agregue despues | Una salida nueva que mira el futuro y no corre en ningun guard (8.3, punto 1) |
| `test_decision_code_cannot_reach_raw_bars` (escaneo: `engine/risk.py`, `strategies.py`, `exits.py`, `portfolio.py` no importan `ExactBars` ni `MarketFeed`) | Invariante 1 por el sizing (8.3, punto 2) | Un sizer que lee la apertura siguiente |
| `test_no_float_in_money_paths` (escaneo: ni `float(` ni `Decimal(` con argumento que no sea texto o entero en `domain`, `venue`, `ledger`, `engine/risk.py`, `engine/orders.py`, salvo `money.py` y `results.py`) | Invariante 2 (8.3, punto 3) | Un nivel de dinero calculado desde un indicador `float` a mano |
| `test_loop_has_no_mode_branches` (escaneo estatico de `engine/loop.py`: no importa `simulated`, `HistoricalClock`, `HistoricalFeed`; ningun `isinstance` sobre venue, reloj, feed o estrategia) | F4.1, restricciones 1 y 3 del bloque F4 | Un `if backtest:` que hace que el vivo corra otra logica |
| `test_restart_mid_run_gives_the_same_result` (replay del libro en un tick al azar) | 5.6, F3.12 "reinicios" | Estado del loop que no sale del diario |
| `test_strategies_ordering_is_deterministic` (dos estrategias, capital para una; exits antes que entradas; prioridad) | D4.4 | Resultado que depende del orden de un dict |
| `test_crypto_block_cap` (cinco posiciones cripto con tope 100%; la sexta se reduce o saltea) | F4.6 | Tope por simbolo en vez de por bloque |
| `test_one_strategy_per_instrument_and_base_asset` | D9 | Dos estrategias que se netean en el exchange |
| `test_risk_sizing` (1% de riesgo y stop a 5% → nocional 20% del sleeve) | F4.4 | El tamaño fijo en dolares de Aurum |
| `test_leverage_is_derived_from_sizing` (nocional 250 con sleeve 500 y tope 5x → 1x; con poco margen libre → mas) | F4.8 | El apalancamiento elegido primero y el tamaño despues |
| `test_liquidation_distance_rule_blocks_entry` | F4.8, roadmap | Stop mas lejos que un tercio de la liquidacion |
| `test_margin_stop_is_s_over_L_on_price` (stop de 15% sobre margen a 3x → 5% sobre el precio) | FM.2, A10 del exploratorio 1 | La convencion de Santi invertida |
| `test_dca_reserves_the_whole_ladder_and_has_catastrophic_stop` | F4.5 | Capital del primer escalon nada mas; escalera sin stop |
| `test_exit_catalog_cases` parametrizado por lado (largo y corto, espejo): stop solo; take profit `exit`; señal; take profit o señal, lo primero; `lock_stop` (sube y espera la señal; la vela que toca no usa el stop nuevo); trinquete con ganancia (sube, no baja; sin ganancia sale) | FM.1, D18 | Un espejo del corto con el signo mal; un trinquete que baja |
| `test_exit_catalog_is_polymorphic` (escaneo: `exits.py`, `axes.py`, `risk.py` sin `if ... == "long"`, `"short"`, `"stop"`...) | F4.13 | La cadena de `if` que el catalogo reemplaza |
| `test_smoke_strategy_runs_end_to_end` (`dev_smoke.yaml`, dos timeframes) | Criterio del bloque F4 | Cableado roto entre YAML, arbol, motor y libro |
| `test_parallel_runs_are_identical` (la misma corrida en el proceso y en un `ProcessPoolExecutor`; mismo `RunResult`) **slow** | FM.10, sin estado global | Un registro de plugins mutado en la corrida, o un contexto `decimal` global |
| **criterios de aceptacion** | | |
| `test_engine_reproduces_seed_trades` (seccion 6.3): todas las celdas del pre-registro del exploratorio en sus dos variantes, sobre las velas sinteticas de `test_exploratorio_integration.py`, con la configuracion equivalente | Criterio "reproduce el exploratorio 1" | Una diferencia de semantica (flanco, conflicto, `flip`, gap, `trade_start`) entre los dos motores |
| `test_fixed_50_50_matches_rebalanced_portfolio` (seccion 6.4) | Criterio de la cartera | Un rebalanceo que se autofinancia mal, o fuera de fecha |
| `test_unit_value_ignores_contributions` y `test_deposit_does_not_move_unit_value` | FM.5, D15 | Retorno inflado por los aportes |
| `test_segments_partition` (la composicion de los retornos por año da el total; por regimen, cada vela en exactamente una etiqueta) | FM.8 | Un año contado dos veces; un tramo perdido entre etiquetas |
| `test_regime_labels_truncation_invariant` **H** sobre el corte | D22, invariante 1 | Media de 200 centrada |
| `test_metrics_reuse_backtest_metrics` (`run_metrics` sobre un valor cuota conocido da lo mismo que `backtest.metrics` sobre la misma serie) | D21: una sola copia de cada formula | Un Sharpe reescrito con otra convencion |
| `test_engine_speed_budget` **slow** (corrida de referencia de la seccion 8.2; falla si tarda mas de 5 veces el objetivo) | FM.10 | Una regresion de un orden de magnitud (un `DataFrame` por vela) |
| **config** | | |
| `test_existing_yamls_resolve_unchanged` (`dev_smoke` y cada celda del pre-registro: mismo `ResolvedStrategy`) | Compatibilidad del schema | Un default nuevo que cambia el exploratorio |
| `test_risk_and_exits_are_mutually_exclusive`, `test_risk_sizing_requires_static_stop`, `test_leverage_requires_stop`, `test_margin_stop_requires_explicit_leverage`, `test_spot_only_leverage_1`, `test_dca_requires_catastrophic_stop`, `test_portfolio_weights_sum_at_most_1`, `test_unknown_exit_kind_rejected`, `test_portfolio_rejects_signal_fields` | Rechazo de configs imposibles (restriccion 2 del bloque F2) | Un parametro mal escrito ignorado en silencio |
| `test_run_spec_validates_data_and_caps` | D9, F4.6 | Cartera con 80% cripto y tope de 60% que "funciona" |
| **datos (Fase 1, tocados)** | | |
| `test_exact_bars_match_float_frames_bitwise` **H** (velas 1m al azar en enteros; para cada timeframe, `exact(tf) / SCALE == get(tf)[ohlc]` bit a bit) | D5 | Un frame `float` de indicadores que cambia y desalinea la reproduccion |
| `test_read_candles_output_unchanged` (mismo frame antes y despues de la refactorizacion, sobre la base de prueba) | D5 | La extraccion de la lectura cambia el dtype o el indice |
| `test_sealed_exact_loaders_respect_the_cutoff` | FM.9 | Un cargador exacto sin el chequeo posterior del sello |
| `test_drawdown_from_high_*` (los del procedimiento `registrar-indicador`: paridad, referencia ingenua, warmup, truncamiento) | DM3, invariante 1 | La caida medida contra un maximo que incluye el futuro |

### 6.2 Por que esos son property tests y los demas no

- El **libro** (F3.12) es el caso de libro de texto: la propiedad (la invariante)
  es la especificacion, y los errores viven en secuencias que nadie escribe a
  mano. El generador produce eventos validos y un porcentaje de invalidos (que
  tienen que ser rechazados sin tocar nada). Con `max_examples` alto en un
  perfil `slow`.
- El **guard de truncamiento del motor**: el punto de corte es el espacio, y un
  look-ahead de una vela solo se ve en algunos cortes.
- **Cuantizacion y monto en quote**: el contraejemplo esta en la aritmetica de
  pasos raros.
- El resto son reglas con casos finitos y conocidos: un test de ejemplo por
  caso, parametrizado por lado, es mas legible y falla con un mensaje mejor.

### 6.3 "Reproduce el exploratorio 1": como se compara y que diferencias se declaran

**En CI** (`test_engine_reproduces_seed_trades`): cada celda del pre-registro
(`config/research/exploratorio.yaml`) en sus dos variantes, sobre las velas
sinteticas de `test_exploratorio_integration.py` (que no tocan `data/`), corre
en `backtest/simple.run_backtest` y en el motor con la **configuracion
equivalente**:

| Eje | Motor semilla | Motor (configuracion equivalente) |
|---|---|---|
| Specs | Sin specs | `neutral_spec_book()` (D24) |
| Costo | `CostSpec(0.001, 0.0005)`, 15 bps por lado sobre el nocional | Escenario `reproduccion`: comision 0,0015 en quote, slippage 0 |
| Sizing | `exposure = 1` | `fixed_fraction`, `fraction: 1`, `leverage: 1` |
| Fill | Stop en el nivel, gap en la apertura; take profit en el nivel | `OptimisticFill` |
| Parciales | No | `participation: None` |
| Funding | M8 | `candle_open` (D12) |
| Mercado | `market` de la celda (perpetuo sintetico sin funding para oro y PAXG en `both`) | Igual, con `NoFunding("no_funding del pre-registro")` |
| Fin | `end` al ultimo cierre | `liquidate_at_end: true` |
| Capital | 1,0 normalizado | 1.000.000 USDT (el tamaño no cambia los trades) |
| Colchon de entrada | No existe | 0 bps: en las velas sinteticas la apertura es el cierre anterior |

Se exige, trade por trade: `side`, `entry_time`, `exit_time` y `reason`
**iguales**; `entry_price` igual a la apertura exacta; `exit_price` igual
salvo en stops, donde la diferencia es a lo sumo un paso neutral (1e-8) por la
cuantizacion del nivel. Y del equity: la diferencia relativa al final de cada
trade acotada por `n_trades x c^2` (la convencion de entrada del motor semilla
invierte `E0 x (1 - c)` y la del motor compra `E0 / (1 + c)`; difieren en
segundo orden). Diferencias declaradas, una por una:

| # | Diferencia | Por que | Se ve en |
|---|---|---|---|
| R1 | **Stop que toca exacto su nivel** | El motor semilla compara en `float` y un nivel corrido un ulp puede no llenar (`CLAUDE.md`, seccion 5); el motor compara enteros y llena | Un trade que en el semilla sigue y en el motor sale por `sl`. Las velas sinteticas del test se construyen para que no pase salvo en un caso fijado a proposito, donde la diferencia se espera y se afirma |
| R2 | **Liquidacion implicita del corto a 1x** | Semilla: +90% (`SHORT.liq_pct`); motor: formula de D8 (+100% con `mmr = 0` en specs neutrales) | Solo en un corto sin stop que suba mas de 90%. En el registro real no hubo ninguna salida `liq` (86.688 trades, verificado) |
| R3 | **Equity en segundo orden** | Convencion de costo de entrada (arriba) y redondeo a 1e-8 | Solo en el equity, nunca en la lista de trades |

**Contra el registro real** (`scripts/motor/reproducir_exploratorio.py`,
paso 23, **[SANTI]** en su maquina, con los datos por el sello): para cada
corrida de `docs/research/exploratorio/corridas.jsonl` con trades guardados, el
motor corre con la configuracion equivalente y se compara contra
`trades/<run_id>.jsonl` campo a campo (`side`, tiempos y motivo exactos;
precios a 1e-8). Ademas, una segunda pasada con las **specs reales**, el
escenario `exploratorio` con slippage en el precio y `entry_buffer_bps: 100`,
que no tiene que dar igual: reporta cada diferencia con su clase (R1 a R3, mas
R4 tick: con velas en la grilla del tick, cuantizar el stop hacia el lado adverso no cambia si se toca (para precios en la grilla, `low <= nivel` equivale a `low <= piso(nivel)`) y solo mueve el precio del fill menos de un tick; el disparo puede cambiar solo cuando la serie no esta en la grilla del instrumento, como XAUUSD ejecutado con las specs de PAXG; R5 paso
y nocional minimo; R6 rechazo por margen en la apertura; R7 cascada: un trade
distinto cambia los flancos ignorados siguientes, que se re-sincronizan en el
proximo flanco comun). Criterio: **cero diferencias sin clase** en la primera
pasada; la segunda es un informe. El resultado va a
`docs/research/REPRODUCCION_EXPLORATORIO_1.md`. El registro y los trades no se
tocan (son de solo lectura para el script).

### 6.4 "La cartera 50/50 fija da lo mismo que `rebalanced_portfolio`"

Velas diarias sinteticas de dos activos, con la apertura de cada dia igual al
cierre anterior (asi el precio al que el motor ejecuta a la apertura siguiente
es el cierre al que el benchmark rebalancea). Cartera `FixedWeights` 50/50,
`Quarterly` (por la etiqueta de la vela que cierra), comision `c` sin slippage,
specs neutrales, `liquidate_at_end: false`. Se compara el valor cuota del motor
con `rebalanced_portfolio(closes, {"A": 0.5, "B": 0.5}, CostSpec(c, 0))`:

- En las filas de rebalanceo el benchmark ya esta neto de costo y el motor
  todavia no (ejecuta a la apertura siguiente): esas filas, y la fila 0, se
  excluyen; desde la fila siguiente las tenencias son las mismas.
- Tolerancia, derivada y no elegida: el benchmark cobra `c x sum|w_i V - h_i|`
  sobre el valor previo al costo; el motor resuelve el rebalanceo
  autofinanciado `V' = V - c x sum|w_i V' - h_i|` (seccion 3,
  `rebalance_targets`). La diferencia por rebalanceo es a lo sumo
  `c^2 x rotacion`, mas el redondeo de cantidades a 1e-8 y de comisiones a
  1e-8 sobre el capital. El test calcula esa cota con los numeros de la corrida
  y exige estar debajo.
- Con `c = 0` la igualdad tiene que ser exacta salvo el redondeo a 1e-8.

### 6.5 Tests existentes que hay que adaptar

| Archivo | Cambio |
|---|---|
| `tests/test_holdout_seal.py` | `SCAN_DIRS` suma `src/sr_aurum/engine`, `venue`, `ledger`, `domain` y `scripts/motor`; el test de cobertura del escaneo exige que esten |
| `tests/test_data_resample.py` | Casos de `FrameCache.exact` (los de 6.1) |
| `tests/test_config_yaml.py` | Siguen todos; los campos nuevos tienen sus tests en `test_config_engine_yaml.py` |
| `tests/conftest.py` | `PARAM_POOL` (`dd_window`, `dd_pct`) e `INDICATOR_SPECS` (`drawdown_from_high`) |
| `tests/test_backtest.py`, `test_backtest_position.py`, `test_backtest_metrics.py`, `test_exploratorio_integration.py` | **No se tocan**: siguen probando la referencia. La restriccion 2 del bloque F4 ("los tests de comportamiento de `simple.py` siguen pasando, adaptados a la API nueva") se cumple **portando** sus casos de comportamiento al motor en `tests/test_engine_loop.py` y `test_engine_exits.py` (entrada a la apertura siguiente, flanco, sin reentrada tras stop, conflicto, `flip`, gap del stop, take profit en el nivel, `trade_start`, funding, fin), cada uno con su nombre de origen en el docstring, y con `test_engine_reproduces_seed_trades` que corre los dos motores sobre lo mismo |

---

## 7. PASOS DE CONSTRUCCION

Un paso, un commit, suite verde al final de cada uno (hoy 2055 tests; cada
paso suma los suyos). Los tests van en el mismo commit que el codigo. Tamaño:
**S** menos de 150 lineas de produccion, **M** hasta 400, **L** mas.

| # | Commit | Contenido | Tamaño | Depende de |
|---|---|---|---|---|
| 1 | `domain: dinero en Decimal con contexto local` | `domain/money.py` (DM1 con la opcion recomendada, D16), `tests/test_money.py`. **Antes de este paso, Santi responde DM1** | S | — |
| 2 | `venue: specs por instrumento, cuantizacion y margen aislado` | `venue/instruments.py`, `venue/margin.py`, `config/venue/assets.yaml`, `config/venue/instruments.yaml` con los valores del roadmap marcados `manual` y `[VERIFICAR]` (la foto llega en el paso 24), `neutral_spec_book`, `parse_exchange_info` con un payload sintetico en `tests/fixtures/venue/` | M | 1 |
| 3 | `venue: modelo de costos por escenario` | `venue/cost.py`, `config/venue/costs.yaml` (D13) | S | 1, 2 |
| 4 | `ledger: eventos y diario append-only` | `ledger/events.py`, `ledger/journal.py` | S | 1 |
| 5 | `ledger: libro, invariantes y property tests` | `ledger/book.py`, `ledger/invariants.py`, `tests/test_ledger_book.py`, `tests/test_ledger_properties.py` (generador completo de F3.12), escaneo de `except` | L | 4 |
| 6 | `data: OHLC entero en FrameCache y cargadores sellados exactos` | `data/candles.py`, `data/resample.py`, `research/holdout.py`; `test_holdout_seal.py` con los directorios nuevos (todavia vacios salvo `domain`) | M | — |
| 7 | `config: salidas, sizing, entrada, cartera y corrida` | `config/schema.py`, `config/portfolio.py`, `config/run.py`, `config/loader.py`, `tests/test_config_engine_yaml.py`, compatibilidad con los YAML existentes | M | 1 |
| 8 | `engine: reloj historico, feed y vista acotada` | `domain/series.py`, `engine/clock.py`, `engine/feed.py` (`MarketView`, `build_cash_schedule`), `tests/helpers_engine.py` | M | 1, 6 |
| 9 | `venue: interfaz y venue simulado (mercado, comisiones, funding, aportes, rechazos)` | `venue/base.py`, `venue/simulated.py` sin ordenes en reposo: `OPEN_FILL`, `FUNDING`, `CASH`, rechazos, spot por monto, fin de datos | L | 2, 3, 8 |
| 10 | `venue: ordenes en reposo, modelos de fill y parciales` | `INTRABAR` (stop, take profit, limites, ordenes hijas), `FillModel` optimista y pesimista, tope de participacion | M | 9 |
| 11 | `venue: liquidacion en margen aislado` | Liquidacion en `INTRABAR` y con gap, asientos de D8 | M | 5, 10 |
| 12 | `engine: catalogos de lados, entradas y salidas` | `engine/axes.py`, `engine/exits.py` (FM.1 entero, D18), escaneo de `if` por nombre | L | 7, 9 |
| 13 | `engine: riesgo, sizers, topes y ordenes` | `engine/risk.py`, `engine/orders.py` (DM4, D4.2, D4.3, D4.4, F4.6, F4.8, D17) | M | 11, 12 |
| 14 | `engine: estrategia de señales y TradingLoop` | `engine/strategies.py`, `engine/loop.py`, `engine/backtest.py`, `engine/results.py` (round trips, valor cuota sin aportes todavia), escaneo de ramas por modo, smoke de `dev_smoke.yaml`, reinicio a mitad | L | 5, 13 |
| 15 | `engine: guard de look-ahead y simulador de vivo` | `test_engine_lookahead.py` (truncamiento del diario, `IncrementalFeed`) | M | 14 |
| 16 | `engine: reproduce el motor semilla` | `test_engine_reproduces_seed.py` (6.3, en CI) y los casos de `test_backtest.py` portados (6.5) | M | 15 |
| 17 | `rules: indicador drawdown_from_high` | Procedimiento `registrar-indicador` entero | M | — |
| 18 | `engine: estrategias de cartera, reserva y rebalanceo` | `engine/portfolio.py`, `test_engine_portfolio.py` con 6.4 | L | 16, 17 |
| 19 | `engine: aportes y valor cuota` | Cuotas en `results.py`, `on_deposit`, tests de FM.5 | S | 18 |
| 20 | `engine: metricas por periodo y por regimen` | `engine/metrics.py`, `engine/segments.py` (FM.8, D22) | M | 19 |
| 21 | `engine: velocidad medida` | `scripts/motor/bench.py`, `test_engine_speed.py`, `test_parallel_runs_are_identical`; optimizaciones si la medicion no cumple 8.2. El mensaje del commit lleva la medicion | M | 20 |
| 22 | `scripts: reproduccion contra el registro del exploratorio 1` | `scripts/motor/reproducir_exploratorio.py` (lee datos solo por el sello; el registro y los trades en solo lectura), con un test sobre una base sintetica y un registro de juguete | M | 16, 6 |
| 23 | `docs: reproduccion del exploratorio 1` | Corrida del paso 22 en la maquina de Santi **[SANTI]**, `docs/research/REPRODUCCION_EXPLORATORIO_1.md`. Sin codigo | S | 22, 24 |
| 24 | `venue: specs desde la foto de exchangeInfo` | Fotos en `config/venue/snapshots/` **[SANTI]**, brackets transcriptos **[SANTI]**, `instruments.yaml` actualizado, `test_snapshot_matches_yaml` | S | 2 |
| 25 | `docs: CLAUDE.md y FASES.md al cierre de la Fase 2` | Secciones 0, 1 (invariante 3 con la redaccion aprobada), 2, 4, 5, 6 y 10 de `CLAUDE.md`; correcciones de `FASES.md` aprobadas (seccion 12); `docs/fases/README.md` | S | todo |

**Lo que se puede hacer en paralelo, por agentes distintos, sin tocar los
mismos archivos** (despues del paso 1):

| Carril | Pasos | Archivos que toca |
|---|---|---|
| A, libro | 4 → 5 | `src/sr_aurum/ledger/`, `tests/test_ledger_*` |
| B, venue estatico | 2 → 3 (→ 24 cuando lleguen las fotos) | `src/sr_aurum/venue/instruments.py`, `margin.py`, `cost.py`, `config/venue/`, `tests/test_venue_{instruments,margin,cost}.py`, `tests/fixtures/venue/` |
| C, datos | 6 | `src/sr_aurum/data/candles.py`, `resample.py`, `src/sr_aurum/research/holdout.py`, `tests/test_data_resample.py`, `tests/test_holdout_seal.py` |
| D, config | 7 | `src/sr_aurum/config/`, `tests/test_config_engine_yaml.py` |
| E, indicador | 17 | `src/sr_aurum/rules/_drawdown.py`, `tests/conftest.py`, fixtures de paridad y referencia |

Se juntan en el paso 8 (necesita C) y 9 (necesita B y 8). Del 9 al 16 es un
solo carril (cada paso usa los tipos del anterior). Despues del 16, el 22 (C y
16) puede ir en paralelo con 18 a 21. El carril E solo choca con otros en
`tests/conftest.py`, que nadie mas toca.

**Orden que no se puede cambiar:** 5 antes de 11 y de 14 (nada asienta sin el
libro con sus invariantes); 15 antes de 16 (el guard de look-ahead existe antes
de comparar resultados); 16 antes de 18 (la cartera se construye sobre un
motor que ya reproduce la referencia); 24 antes de la segunda pasada del 23.

**Gates:**

| Gate | Cuando | Sobre que |
|---|---|---|
| `ledger-auditor` | Despues del paso 5 | El libro, los eventos, las invariantes y el generador de property tests |
| `mutation-tester` | Despues del paso 5 | `ledger/` |
| `ledger-auditor` | Despues del paso 11 | `domain/money.py`, `venue/instruments.py`, `margin.py`, `cost.py`, `simulated.py`: todo lo que calcula cantidades, precios y saldos |
| `mutation-tester` | Despues del paso 10 y del 12 | `venue/simulated.py` (ordenes en reposo, fills) y `engine/exits.py` |
| `design-reviewer` | Despues del paso 16, antes de construir la cartera encima | Duplicacion entre backtest y vivo (que la decision no viva en el venue ni en `backtest.py`), catalogos (F4.13), interfaces definitivas de venue y libro (restriccion 3) |
| `ledger-auditor` y `design-reviewer` | Antes del merge | El diff entero de la rama contra `main` |

`security-reviewer` no corre: la fase no agrega red, secretos ni ordenes
reales. Si el paso 24 agregara un comando de descarga de `exchangeInfo` en vez
de la foto a mano, si corre.

---

## 8. RIESGOS

### 8.1 Tabla

| Riesgo | Como se detecta | Que se hace |
|---|---|---|
| **Look-ahead por la vista**: una salida nueva guarda una referencia a los arreglos precalculados y lee `t + 1` | `test_journal_is_truncation_invariant`, si la salida esta en una estrategia del test | El guard se parametriza **por cada entrada de los catalogos** (salidas, entradas, sizers, reglas de peso, tramos): un test de inventario falla si una clase registrada no aparece en el guard, como `test_every_rule_param_is_covered` |
| **Look-ahead por el orden dentro del instante** (funding de una vela futura, fill a un precio que todavia no existe) | `test_funding_phase_rules`, truncamiento del diario | La tabla de D7 es la unica regla; el venue no tiene otra |
| **El venue simulado empieza a decidir** (por ejemplo, sube el stop al take profit por su cuenta) | `design-reviewer` despues del paso 16 | El venue solo empareja ordenes contra velas; toda logica de salida esta en `engine/exits.py`. Si aparece en el venue, en vivo no existe: tracking error garantizado |
| **La identidad de PnL (I2) es una tautologia** porque se cumple por construccion de los asientos | `mutation-tester` sobre `ledger/` | I1 compara contra un acumulado independiente; el property test incluye eventos invalidos que tienen que rechazarse |
| **Specs de hoy aplicadas al pasado** cambian resultados (paso de cantidad, minimos) | Informe de la segunda pasada del paso 23 | Declarado en cada resultado (DM2); las fechas conocidas entran como filas |
| **Paso de cantidad grueso con capital chico**: el perpetuo BTCUSDT tiene paso 0,001 BTC **[VERIFICAR]**, ~60 a 100 USDT por paso a precios de 2024; con 1.000 USDT una posicion se redondea hasta un 10% | Los resultados con specs reales y capital chico difieren mucho de los normalizados | No es un error: es lo que FM.7 quiere ver. El research reporta el capital de cada corrida y corre los dos (normalizado y real) |
| **El cambio en `FrameCache` mueve un bit de los frames de indicadores** y la reproduccion falla por algo que no es del motor | `test_exact_bars_match_float_frames_bitwise`, `test_read_candles_output_unchanged` | Los frames `float` se arman igual que hoy (D5) |
| **La tolerancia de 6.4 esconde un error** | El caso con `c = 0` es exacto | Tolerancia derivada de la corrida, no elegida |
| **La reproduccion contra el registro real no corre en CI** | Solo la corre Santi | La version sintetica corre en CI sobre todas las celdas; el script queda versionado para volver a correrlo |
| **El modelo de parciales es arbitrario** (10% del volumen) | — | Declarado (D4.2); el research puede apagarlo o barrerlo |
| **Liquidacion aproximada** (bracket por nocional al abrir, funding fuera del margen aislado) | Comparacion con un caso real de Binance cuando exista la Fase 4 | Declarado (D8), conservador en la perdida |
| **`pydantic` convierte un `float` del YAML a `Decimal` con mas digitos** | `test_config_number_goes_through_repr` | Validador `before` propio (D16) |
| **La velocidad no cumple** | `test_engine_speed_budget`, `bench.py` | Seccion 8.2: primero perfilar; el orden del bloque F6 |
| **Memoria con varios instrumentos de 1m** | El runner del exploratorio ya mide 1,7 GB de pico por instrumento | Una carga por instrumento y liberar la base de 1m despues de resamplear (como hoy); el OHLC entero suma ~85 MB por instrumento |

### 8.2 Velocidad (FM.10)

**Medido en la maquina de diseño** (contenedor de 4 nucleos, Python 3.13.16,
pandas 3.0.5, numpy 2.5.3; velas sinteticas de 1h, 44.000 velas = 5 años):

| Que | Tiempo |
|---|---|
| Motor semilla, `run_backtest` (perpetuo, RSI largo y corto, stop 5%, funding cada 8 h, 597 trades) | 1,10 s, del que el recorrido vela a vela es 0,04 s; el resto es armar un `DataFrame`, `funding_path`, `validate_trade` y `_ruin` por trade |
| Indicadores y arboles vectorizados (4 arboles de RSI) | 0,008 s |
| Los mismos, reevaluados en cada vela sobre una ventana de 500 (como vivo) | 1,5 ms por vela; 66 s para 44.000 |
| Metricas de equity (`cagr`, `max_drawdown`, `sharpe`, tramo plano) | 0,011 s |
| `cagr_at_target_dd` | 0,80 s |
| `adverse_drawdown` | 0,12 s |
| Prototipo de loop con libro `Decimal` (650 operaciones): sin valuacion / con valuacion `Decimal` por vela / con la invariante en cada vela | 0,010 s / 0,043 s / 0,075 s |

**Corrida de referencia:** 44.000 velas de 1h, un perpetuo, estrategia de
señales largo y corto con stop, take profit y señal, funding cada 8 h (5.500
eventos), unos 600 round trips, fill pesimista, participacion 10%, invariantes
despues de cada evento, valor cuota por vela.

**Objetivo:**

| Medida | Objetivo | Esperado |
|---|---|---|
| `engine.backtest.run` (sin cargar datos) | **≤ 1,0 s** | 0,3 a 0,6 s |
| `run` + `run_metrics` (set del roadmap, por año y por regimen; sin `cagr_at_target_dd`) | **≤ 1,5 s** | ~0,7 s |
| Cartera diaria de dos activos, 5 años (1.826 velas) | ≤ 0,2 s | |
| `cagr_at_target_dd` sobre el resultado del motor, si el research lo pide | ≤ 0,5 s (reusar el equity en numpy en vez de rearmarlo con pandas: punto 2 del orden del bloque F6) | |

Con eso, las ~1.500 corridas de descubrimiento de la propuesta del
exploratorio 2 son del orden de 1.500 x 1,5 s / 4 procesos ≈ 10 minutos.

**Como se mide:** `scripts/motor/bench.py` arma la corrida de referencia con
una semilla fija, hace una corrida de calentamiento y cinco medidas con
`time.perf_counter`, y reporta la mediana y el desglose (preparar, loop, venue,
libro, resultados, metricas) con la version de Python, pandas y numpy y la
cantidad de nucleos. La medicion se pega en el mensaje del commit del paso 21 y
en el informe de cierre. `test_engine_speed_budget` (marcado `slow`) corre una
version de la misma corrida y falla solo si tarda mas de 5 veces el objetivo:
atrapa regresiones de un orden de magnitud sin volver la suite fragil en una
maquina lenta. **Si el paso 21 mide mas de 1 s**, no se mergea: se perfila y se
aplica el orden del bloque F6 (sacar trabajo del camino caliente, numpy en vez
de pandas en piezas chicas) antes de pensar en compilar. Compilar con numba
o usar GPU no entra en esta fase.

**Sin estado global** (para repartir corridas entre procesos): los catalogos
(`RULES_SINGLETONS`, `EXIT_RULES`, `SIZERS`, `FILL_MODELS`...) se llenan al
importar y no se mutan despues; el contexto `decimal` es local
(`money_context()`); `FrameCache` y todo el estado de una corrida se pasan por
parametro. `test_parallel_runs_are_identical` lo verifica.

### 8.3 Que invariante de `CLAUDE.md` podria romper esta fase sin que los tests lo noten

1. **Invariante 1, look-ahead, por una pieza de catalogo que no esta en el
   guard.** El guard de truncamiento del diario solo ve lo que corre. Por eso
   el test de inventario del riesgo 1 de la tabla: toda clase registrada en un
   catalogo tiene que aparecer en una estrategia del guard.
2. **Invariante 1 por el sizing.** El sizer decide al cierre `T` con precios
   `<= T`; si alguien "mejora" el tamaño leyendo la apertura siguiente desde las
   `ExactBars` (que el venue si tiene), el guard lo ve solo si cambia una
   decision registrada. Mitigacion: el `RiskManager` recibe la `MarketView`,
   nunca el feed ni las barras; un escaneo estatico de `engine/risk.py` y
   `engine/strategies.py` prohibe importar `ExactBars` o `MarketFeed`.
3. **Invariante 2 por un nivel derivado de un indicador.** FM.7 deja los
   indicadores en `float`. Hoy ningun nivel de dinero sale de un indicador (los
   stops son porcentajes de la config), pero el dia que entre un stop por ATR,
   un `float` se convierte en precio. Regla escrita: la unica conversion
   permitida es `money.from_indicator(x)`, que cuantiza al tick en el mismo
   paso y queda contada en el resultado. No existe hasta que haga falta; el
   escaneo de `test_no_float_in_money_paths` (que busca `float(` y `Decimal(`
   con argumento no texto en `domain`, `venue`, `ledger`, `engine/risk.py`) lo
   ve si alguien lo hace a mano.
4. **Invariante 3, tautologia.** Ver la tabla: I1 contra acumulado
   independiente y `mutation-tester`.
5. **Invariante 6, la composicion.** `engine/backtest.py` es el unico modulo
   que solo existe en backtest. Si ahi se agrega logica (un filtro de
   entradas, un ajuste de tamaño), el vivo no la tiene. Regla: `backtest.py`
   solo construye objetos y llama `TradingLoop.run`; el `design-reviewer` lo
   mira en sus dos pasadas.
6. **Invariante 8, holdout.** El motor no carga datos (FM.9), pero hace barato
   correr miles de corridas: nada impide que un script del research pida una
   ventana despues del corte por el sello y la mire dos veces. El sello lo
   rechaza (`HoldoutViolation`); el registro auditable de miradas (F6.3) es de
   la Fase 3.

---

## 9. FUERA DE ALCANCE

| Que | A donde va y por que |
|---|---|
| `BinanceSpot`, `BinanceUsdm`, reintentos con `clientOrderId` (F2.2 completo), presupuesto de rate limit (F2.8), politica de reintentos (F2.9), testnet y mainnet (F2.10), pendientes de seguridad heredados de la Fase 1 | **Fase 4.** La interfaz y el `clientOrderId` deterministico ya existen (D17); falta lo que habla con el exchange |
| Poner los simbolos en margen aislado y fijar el apalancamiento por API | **Fase 4** (D8) |
| Diario en SQLite, DDL, migraciones, foto materializada, escrituras atomicas (restriccion 4 del bloque F3) | **Fase 5.** El diario en memoria tiene la forma que la Fase 5 persiste (4.1) |
| `reconcile()` (F3.8), halt (F3.9), recuperacion desde diario mas exchange (F3.10), tolerancia de reconciliacion por activo | **Fase 5.** El reinicio en memoria (5.6) es la base |
| Representacion persistida del dinero (texto o entero) | **Fase 5**, despues de DM1 |
| `WallClock`, `LiveFeed`, runner, Telegram, healthcheck, kill switch, tracking error contra el vivo | **5** |
| Sweep, walk-forward, Deflated Sharpe, registro auditable del holdout (F6.3), validacion cruzada, pre-registro del exploratorio 2, test con precios inventados, eleccion final de la definicion de regimen | **6.** El motor da los resultados partidos (FM.8); que se hace con ellos es research |
| `cagr_at_target_dd` corriendo el motor a distintas exposiciones (en vez de reescalar los trades) | **6**, si el research lo necesita: cuesta una corrida por punto de la busqueda |
| Rendimiento de la caja (reserva en letras, DTB3) | **6**, como sensibilidad sobre el resultado (propuesta 2, seccion 9). La caja rinde 0% en el motor; un evento de interes no esta en F3.2 y entraria como tipo nuevo si hiciera falta |
| Stops dinamicos (por ATR u otro indicador) | Cuando el research lo pida, con `money.from_indicator` (8.3, punto 3) |
| Margen cruzado, modo hedge, subcuentas, COIN-M, futuros trimestrales, `tradfi_perp` | No planeados. COIN-M y trimestrales: propuesta 2, seccion 9; `tradfi_perp` esta en el `Literal` del schema pero fuera del universo, y el motor lo rechaza |
| Descuento de comision en BNB, niveles VIP | Cuando Santi pase la tabla (D13) |
| Orden real de los precios dentro de una vela (datos tick a tick) | Disparador del roadmap (movimientos bajo 0,8%). Hasta entonces: gana el stop y modo pesimista |
| `direction: short` en el motor semilla | No se toca `simple.py` (restriccion 4); el motor nuevo si lo soporta |
| Numba, GPU | **6**, solo si la medicion lo pide (8.2) |

---

## 10. Donde un implementador se puede equivocar sin que un test lo detecte

1. **El flanco en la primera vela de `trade_start`.** El motor semilla calcula
   el flanco sobre la serie entera y despues lo recorta a la ventana: la primera
   vela de la ventana usa la vela anterior (del warmup) para decidir si es
   flanco. Calcularlo sobre la serie ya recortada pierde ese flanco. El test de
   reproduccion lo ve solo si alguna celda tiene la condicion prendiendose
   justo ahi; agregar ese caso a mano.
2. **El `flip`** son dos ordenes en la misma apertura, primero la salida y
   despues la entrada, y la entrada se dimensiona al cierre con el equity menos
   el costo estimado de la salida. Mandarlas en otro orden en spot da saldo
   insuficiente; en perpetuo, netea.
3. **Las hijas de una entrada** (stop y take profit) se activan con el fill,
   en la misma vela (5.2, paso 9). Activarlas en el tick siguiente deja una vela
   sin proteccion y el test de reproduccion lo ve solo si hay un stop en la
   vela de entrada (`test_sl_can_fire_on_the_entry_candle` portado lo cubre:
   no sacarlo).
4. **Un stop movido** (`lock_stop`, trinquete) es cancelar y mandar uno nuevo
   con otro `clientOrderId` (`leg` + 1). Reusar el identificador lo hace
   rechazar como duplicado.
5. **`Decimal` contra `numpy.int64`.** Los precios del venue son `int64` de
   numpy; compararlos o mezclarlos con `Decimal` sin pasar por `int(...)`
   depende de como numpy implementa la conversion. Toda frontera
   `ExactBars` → `Decimal` pasa por `money.from_scaled(int(x))`.
6. **El calendario trimestral** se evalua con la etiqueta de la vela que
   cierra (la vela del 1 de enero cierra el 2 a las 00:00): es la convencion de
   `rebalanced_portfolio` ("primera fila de cada trimestre"). Usar la hora de
   cierre corre el rebalanceo un dia.
7. **El tope de participacion** compara cantidad en unidades del activo base
   contra el volumen de la vela base en 1e-8 del activo base, no el volumen en
   quote.
8. **Signo del funding.** En el libro, `funding` acumula lo **pagado** (positivo
   = salio plata); en el evento del venue, `amount` tiene el signo del flujo de
   la billetera. Mezclarlos cierra I2 (los dos lados se equivocan igual) y
   rompe el reporte. `test_funding_sign_by_side_and_rate` mira el reporte, no
   solo la invariante.
9. **Polvo en spot.** Despues de vender "todo", lo que queda bajo `min_qty` no
   es una posicion abierta para la estrategia (puede volver a entrar), pero
   sigue en el libro con su costo base y en el equity. Tratarlo como posicion
   abierta bloquea todas las entradas siguientes; borrarlo rompe I1.
10. **El contexto `decimal` en procesos hijos.** Cada corrida abre su
    `money_context()`; un `ProcessPoolExecutor` con `fork` hereda el contexto
    del padre y con `spawn` no. No depender de ninguno: `engine.backtest.run`
    lo abre siempre.
11. **`Ledger.append` no puede dejar un evento en el diario si el libro lo
    rechazo**, ni un libro a medio aplicar si una invariante salto: aplicar
    sobre el libro, verificar, y recien agregar al diario; ante una excepcion,
    reproyectar y relanzar. Un `try/except` que siga es exactamente lo que la
    restriccion 3 del bloque F3 prohibe.
12. **Indices de pandas en los resultados.** El valor cuota va indexado por la
    **etiqueta** de la vela base (apertura), con el valor al cierre, como
    `equity_curve`; indexarlo por la hora de cierre desplaza todas las metricas
    por dia una vela.
13. **Specs por fecha:** la spec de una orden es la vigente en el instante del
    **fill**, no de la decision. Cerca de un cambio de nocional minimo las dos
    pueden diferir; el riesgo valida con la de la decision y el venue con la del
    fill: si difieren, rechaza el venue, y queda en el registro.

---

## 11. Hechos externos a verificar en la implementacion

| Hecho | Donde importa | Como se verifica |
|---|---|---|
| Pasos de cantidad, ticks y nocionales minimos vigentes de BTCUSDT, ETHUSDT, SOLUSDT, XRPUSDT, DOGEUSDT, PAXGUSDT (spot y USD-M) | DM2, `instruments.yaml` | Foto de `exchangeInfo` (paso 24) **[SANTI]** |
| Fecha exacta y valor previo del cambio del nocional minimo del perpetuo BTCUSDT (5 → 100 USDT, noviembre de 2023) | DM2 | Anuncio de Binance **[SANTI]** |
| Brackets de margen de mantenimiento (mmr, `cum`, apalancamiento maximo) por simbolo | D8 | Pagina publica de Binance; `leverageBracket` pide firma |
| La formula de liquidacion de USD-M en aislado one-way | D8 | Documentacion de Binance; caso real en la Fase 4 |
| Si el funding en aislado se descuenta del margen aislado o de la billetera | D8 | Documentacion; caso real en la Fase 4 |
| Comision de liquidacion de Binance | D8 | Documentacion |
| Spot cobra la comision en el activo recibido (sin BNB) | D11 | Documentacion; un fill real en la Fase 4 |
| Como redondea Binance comisiones y funding | DM1 | Un fill real en la Fase 4 |
| `quoteOrderQty` en ordenes de mercado spot; USD-M no lo admite | D19 | Documentacion |
| Precision de saldos (8 decimales) por activo | DM1, `assets.yaml` | Foto de `exchangeInfo` / `GET /api/v3/account` en la Fase 4 |
| Largo y alfabeto de `newClientOrderId` | D17 | Documentacion |
| Binance arranca los simbolos de USD-M en margen cruzado | D8 | Documentacion |
| Cobertura de `mark_price` en los eventos de funding del store | D12 | Consulta sobre la base de Santi |
| Que PAXG cotice en la grilla de su tick en todo el historico (y cuanto se aparta XAUUSD) | 6.3, R4 | Consulta sobre la base de Santi |

---

## 12. Correcciones propuestas a `FASES.md`

Ninguno de estos cambios se aplica sin que Santi los apruebe; el diseño ya
asume la version corregida.

1. **F4.8 y FM.2 se contradicen.** F4.8: "apalancamiento derivado del sizing,
   nunca al reves". FM.2 y la propuesta del exploratorio 2 piden correr reglas
   a 2x, 3x y 5x elegidos de antemano. Correccion: "F4.8 rige para el sizing
   `risk`, que es el unico que se opera. El sizing `fixed_fraction` con
   `leverage` explicito existe para medir cuanto apalancamiento aguanta una
   regla (FM.2); sus resultados llevan la marca `leverage_axis` y no se aceptan
   como estrategia operable. La regla de distancia a liquidacion vale en los
   dos."
2. **F3.4 y la invariante 3 de `CLAUDE.md` no contemplan aportes** (FM.5) ni
   dicen que es `capital_actual` con posiciones abiertas. Redaccion propuesta:
   "`aportes_netos + PnL_realizado - comisiones - funding + ajustes ==
   capital_libro`, por sleeve y total, donde `capital_libro` es el saldo en la
   moneda de la cuenta mas el costo base de las posiciones spot abiertas; y
   ademas, por activo, el saldo es exactamente la suma de los flujos del
   diario." (Seccion 4.2.) La invariante 3 de `CLAUDE.md` se reescribe igual en
   el paso 25, si Santi la aprueba.
3. **Criterio "reproduce el exploratorio 1".** Como esta escrito ("en las
   corridas del registro") no corre en CI: no hay `data/` fuera de la maquina
   de Santi. Correccion: "en CI, sobre todas las celdas del pre-registro con
   velas sinteticas y specs neutrales, misma lista de trades salvo las
   diferencias declaradas (6.3); y una vez, en la maquina de Santi, contra el
   registro real, con informe en `docs/research/`".
4. **Restriccion 2 del bloque F4** ("los tests de comportamiento de
   `backtest/simple.py` siguen pasando, adaptados a la API nueva") choca con la
   restriccion 4 de la Fase 2 (`simple.py` no se borra y es la referencia).
   Correccion: "los casos de comportamiento de `test_backtest.py` se **portan**
   al motor nuevo; los de `simple.py` quedan como estan".
5. **F4.1** fija `TradingLoop(clock, venue, ledger, strategies)`. El loop
   necesita ademas el feed, el riesgo y el gestor de ordenes. Correccion: "como
   minimo esos cuatro; lo demas, por parametro, sin piezas concretas de un
   modo".
6. **F2.3** pone nocional minimo, cantidad minima y pasos en el modelo de
   costos "por venue". Son por instrumento y cambian con la fecha: viven en
   `InstrumentSpec` (DM2). Correccion de redaccion, no de fondo.
7. **F3.2** lista "ejecucion parcial" como tipo de evento. En el diseño es un
   `Fill` con cantidad menor que la de la orden (4.2); tener un tipo aparte
   duplicaria la logica del libro. Correccion de redaccion.
8. **Restriccion nueva para la Fase 2 (D9):** "cada `(mercado, simbolo)`, y en
   spot cada activo base, lo opera a lo sumo una estrategia por cuenta".
9. **F4.11** en backtest: aclarar que las parciales salen de un modelo de
   participacion (D4.2), no de evidencia de la vela.

---

## 13. Trazabilidad

| Req. | Seccion del diseño | Paso | Tests principales |
|---|---|---|---|
| FM.1 | `engine/exits.py` (3), D18, 4.6 | 12 | `test_exit_catalog_cases`, `test_exit_catalog_is_polymorphic` |
| FM.2 | DM4, D8, `venue/margin.py`, `StopExit(on="margin")` | 2, 11, 12, 13 | `test_liquidation_price_cases`, `test_margin_stop_is_s_over_L_on_price`, `test_liquidation_loses_isolated_margin` |
| FM.3 | D9, D4.4, `RiskManager` | 13, 14 | `test_strategies_ordering_is_deterministic`, `test_crypto_block_cap`, `test_one_strategy_per_instrument_and_base_asset` |
| FM.4 | DM3, `engine/portfolio.py`, 4.6, 5.3 | 17, 18 | `test_fixed_50_50_matches_rebalanced_portfolio`, `test_engine_portfolio.py` |
| FM.5 | D15, `CashSchedule`, 5.4 | 8, 9, 19 | `test_unit_value_ignores_contributions`, `test_deposit_does_not_move_unit_value` |
| FM.6 | `CostModel.pays_funding`, D11, validadores de spot | 3, 7, 9 | `test_spot_rejects_short_and_leverage`, `test_spot_never_pays_funding`, `test_synthetic_perp_requires_declared_no_funding` |
| FM.7 | DM1, D16, D21, `domain/money.py` | 1, todos | `test_float_raises_inside_money_context`, `test_no_float_in_money_paths`, `test_quantize_rules` |
| FM.8 | D15, D22, `engine/segments.py`, valor cuota por vela | 14, 19, 20 | `test_segments_partition`, `test_regime_labels_truncation_invariant` |
| FM.9 | D5, `research/holdout.py`, escaneo del sello | 6, 22 | `test_holdout_seal.py` adaptado, `test_sealed_exact_loaders_respect_the_cutoff` |
| FM.10 | D23, 8.2 | 21 | `test_engine_speed_budget`, `test_parallel_runs_are_identical`, `bench.py` |
| F2.1 | `venue/base.py` | 9 | `test_venue_implements_the_whole_interface` |
| F2.2 (en la firma) | D17 | 9 | `test_duplicate_client_order_id_is_rejected` |
| F2.3 | `venue/cost.py` + `InstrumentSpec` (correccion 6) | 2, 3 | `test_commission_asset_spot_received_and_perp_quote` |
| F2.4 | D5, `money.from_scaled`, `ExactBars` | 1, 6, 8 | `test_from_scaled_is_exact`, `test_exact_bars_match_float_frames_bitwise` |
| F2.5 | DM1, `quantize_*` | 1, 2 | `test_quantized_sell_never_exceeds_balance`, `test_quantize_rules` |
| F2.6 | `validate_order`, `RiskManager` | 2, 13 | `test_validate_order_rejects_before_sending` |
| F2.7 | `parse_exchange_info`, eventos tipados del venue | 2, 9 | `test_parse_exchange_info_fails_loud` |
| F3.1 | `MemoryJournal`, `Adjustment` | 4 | `test_journal_has_no_mutation_api` |
| F3.2 | `ledger/events.py` (correccion 7) | 4 | `test_invariants_hold_after_every_event` |
| F3.3 | `Book` como proyeccion, `Ledger.replay` | 5 | `test_replay_equals_incremental`, `test_restart_mid_run_gives_the_same_result` |
| F3.4 | `Ledger.append`, I1 a I4 (correccion 2) | 5 | `test_invariants_hold_after_every_event`, fixture de invariantes al final |
| F3.5 | DM1 | 1, 5 | `test_quantize_rules` |
| F3.6 | D11, `Commission` | 3, 5, 9 | `test_commission_asset_spot_received_and_perp_quote` |
| F3.7 | D12, `FundingPayment`, D7 | 5, 9 | `test_funding_sign_by_side_and_rate`, `test_funding_phase_rules` |
| F3.11 | `Fill` + `Commission` | 4 | `test_fiscal_fields_present_on_every_fill` |
| F3.12 | Generador de 6.1 | 5 | `test_invariants_hold_after_every_event`, `test_replay_equals_incremental` |
| F4.1 | `engine/loop.py` (correccion 5) | 14 | `test_loop_has_no_mode_branches` |
| F4.2 | D6, `MarketView` | 8, 14, 15 | `test_journal_is_truncation_invariant`, `test_incremental_feed_matches_batch` |
| F4.3 | `OPEN_FILL` | 9 | `test_market_order_fills_at_next_open` |
| F4.4 | DM4, `RiskFraction` | 13 | `test_risk_sizing` |
| F4.5 | `DcaLadder`, `CatastrophicStop` | 12, 13 | `test_dca_reserves_the_whole_ladder_and_has_catastrophic_stop` |
| F4.6 | `ExposureCap` | 13 | `test_crypto_block_cap` |
| F4.7 | `INTRABAR`, ordenes hijas | 10 | `test_stop_wins_tie_with_take_profit`, `test_attached_orders_protect_the_entry_candle` |
| F4.8 | DM4, `margin.check_stop_vs_liquidation` (correccion 1) | 13 | `test_leverage_is_derived_from_sizing`, `test_liquidation_distance_rule_blocks_entry` |
| F4.9 | `SimulatedVenue` con `CostModel` y funding en su timestamp | 9 | `test_funding_phase_rules` |
| F4.10 | D4.1 | 10 | `test_optimistic_and_pessimistic_differ` |
| F4.11 | D4.2, `OrderManager` (correccion 9) | 10, 13 | `test_partial_fill_and_complement_change_average_price`, `test_exit_complements_until_flat` |
| F4.12 | Valor cuota por vela, `book.mark` | 14, 19 | `test_metrics_reuse_backtest_metrics` |
| F4.13 | Catalogos de `axes`, `exits`, `risk`, `portfolio`, `FillModel` | 12, 13, 18 | `test_exit_catalog_is_polymorphic` |
| Restriccion FM 1 (las del bloque F4) | `engine/loop.py`, `engine/backtest.py` | 14 | `test_loop_has_no_mode_branches`, `design-reviewer` |
| Restriccion FM 2 (ningun `float` en dinero) | DM1, `FloatOperation` | 1 | `test_float_raises_inside_money_context`, `test_no_float_in_money_paths` |
| Restriccion FM 3 (interfaces definitivas) | `venue/base.py`, `ledger/journal.py`, `Ledger` | 4, 9 | `design-reviewer` |
| Restriccion FM 4 (`simple.py`, `position.py`, `metrics.py` no se borran) | 3, "Codigo existente que se toca" | — | Los tests existentes siguen sin cambios |
| Criterio: reproduce el exploratorio 1 | 6.3 (correccion 3) | 16, 22, 23 | `test_engine_reproduces_seed_trades`, informe del paso 23 |
| Criterio: invariante despues de cada evento | F3.4 | 5, 14 | Fixture de invariantes |
| Criterio: fill optimista y pesimista | D4.1 | 10 | `test_optimistic_and_pessimistic_differ` |
| Criterio: 50/50 = `rebalanced_portfolio` | 6.4 | 18 | `test_fixed_50_50_matches_rebalanced_portfolio` |
| Criterio: guard de look-ahead | D6, 6.1 | 15 | `test_journal_is_truncation_invariant`, `test_every_catalog_entry_is_in_the_lookahead_guard` |
| Criterio: tiempo de corrida | 8.2 | 21 | `test_engine_speed_budget` |
| Criterio del bloque F4: mismo arbol en backtest y simulador de vivo | D6 | 15 | `test_incremental_feed_matches_batch` |
| Criterio del bloque F4: smoke de punta a punta | — | 14 | `test_smoke_strategy_runs_end_to_end` |

Requerimientos de `FASES.md` que no se pueden cumplir como estan escritos, con
su correccion: los de la seccion 12 (1 a 7 y 9). Invariantes de `CLAUDE.md`
que este diseño obligaria a violar: **ninguna**; la invariante 3 se propone
reescribir para que diga lo que ya exigia con aportes (correccion 2).
