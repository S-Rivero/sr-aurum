# Fase 2 — Motor de backtest: diseño detallado

Estado: **diseño, sin aprobar.** Fecha: 2026-10-12.

**Pendiente antes de aprobar (nota del PM, 2026-10-13):**

- **Los dos gates revisaron esta version el 2026-10-13** (`ledger-auditor`
  v0.3 y `design-reviewer` v0.2, en `docs/reportes_agentes/`). Ninguno pide
  REDISEÑO y ninguno aprueba todavia: bloqueantes B9 y B10 del
  `ledger-auditor`, B3 y B4 del `design-reviewer`, todos de texto. Este
  documento todavia no los incorpora.
- **Decisiones de Santi del 2026-10-13, sin pasar al cuerpo:**
  - **Los escalones pendientes de una escalera se cancelan cuando la posicion
    se cierra**, por cualquier causa (una pata de la lista, una salida a
    mercado, una liquidacion por precio o por funding). Una sola regla, en el
    venue. Tambien se cancelan si la orden inicial termina sin llenar nada
    (LA-B10, punto 2).
  - **Tope del stop: 30% escrito, 31% tolerado.** Una estrategia apalancada
    escribe su stop en a lo sumo 30% de lo puesto. Al llevar el nivel al tick,
    lo que de verdad puede perder por precio se tolera hasta 31%; por encima,
    esa entrada se saltea con su motivo. La formula exacta de D8 sigue detras.
    Resuelve LA-B9.
  - **A2 (escalera a medio llenar): opcion (a) con los dos cambios del
    `ledger-auditor`** (LA-V31): se verifica una vez, al construir la
    estrategia (si no pasa, la corrida no arranca), y se declara la erosion por
    funding. El principio, en palabras de Santi: el stop nunca puede quedar
    despues de la liquidacion.
  - **Comprimir** con el plan de la seccion "Tamaño" del `design-reviewer`
    v0.2: de 7.122 a unas 4.000 a 4.500 lineas; el historial de las rondas a
    `docs/fases/FASE_2_HISTORIAL.md` y los textos propuestos para otros
    documentos a `docs/fases/FASE_2_CORRECCIONES_DOCS.md`.
- **No es decision de Santi, va como lo pide el gate:** cada estrategia decide
  solo cuando cierra su propia vela (DR-B4). Santi pregunto por las
  estrategias con varios timeframes (un RSI de 15m con una EMA de 1h o de 4h):
  ya se pueden, y "su propia vela" es la del **timeframe base de la
  estrategia, el mas chico que usa** (`pipeline/warmup.get_base_tf`); los
  indicadores de timeframes mayores entran con su ultima vela cerrada, por la
  alineacion que ya existe. Que el diseño lo diga con esas palabras.
- **Queda para antes de la Fase 4:** que se hace en vivo con dos sleeves en una
  misma billetera (LA-V28, DR-V22). Hoy solo se declara.

Esta version es la tercera pasada sobre el diseño reescrito. Incorpora las
correcciones de Santi del 2026-10-11 (tarde) y del 2026-10-12, que
**simplifican** la version anterior:

- **rebalanceo sin inmediatez:** primero se vende y la compra sale en la vela
  siguiente, con la caja real; el tick vuelve a tener una sola pasada;
- **escalera a la baja:** pesos relativos dentro de una operacion, caidas
  sumadas desde la orden inicial y escritas sobre lo puesto, y un stop que es
  un stop loss como cualquier otro, medido sobre la operacion completa;
- **unidades:** la regla definitiva de que se escribe sobre lo puesto y que
  sobre el precio;
- **una sola forma de escribir el tamaño:** el sizing por riesgo sale de esta
  fase, y el motor informa cuanto se arriesga por operacion;
- **stop:** configurable por estrategia; con apalancamiento, obligatorio y de
  a lo sumo 30% de lo puesto; sin apalancamiento, opcional y sin tope.

Sigue incorporado lo de las dos versiones anteriores:

- el reporte v0.1 del `ledger-auditor`
  (`docs/reportes_agentes/ledger-auditor/REPORTE_LEDGER_FASE2_DISENO_v0.1.md`:
  el REDISEÑO de la parte contable, B1 a B5, V1 a V12 y los once tests que
  faltaban);
- el reporte v0.2 del `ledger-auditor`
  (`docs/reportes_agentes/ledger-auditor/REPORTE_LEDGER_FASE2_DISENO_v0.2.md`:
  sin REDISEÑO; bloqueantes B6, B7 y B8; V13 a V25; tests T12 y T13; tres
  matices);
- el reporte v0.1 del `design-reviewer`
  (`docs/reportes_agentes/design-reviewer/REPORTE_DISENO_FASE2_DISENO_v0.1.md`:
  sin REDISEÑO; bloqueantes B1 y B2; V1 a V14; contratos C1 a C17);
- las decisiones de Santi del 2026-10-09, del 2026-10-10 y del 2026-10-11.

Lo que queda por decidir esta marcado `[SANTI]` y junto en la seccion 12.4. La
seccion 13 dice donde quedo cada hallazgo de cada reporte y cada decision, y
que hallazgos dejaron de aplicar con las simplificaciones de esta pasada.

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
- **Hallazgos de los gates, siempre con prefijo.** Los tres reportes usan los
  mismos nombres para cosas distintas, y la propuesta del exploratorio 2 usa
  `C2` a `C6` para sus estrategias. En este documento:
  - `LA-` es el `ledger-auditor`. `LA-B1` a `LA-B5`, `LA-V1` a `LA-V12`,
    `LA-T1` a `LA-T11` y "cambio a" a "cambio e" son del reporte **v0.1**;
    `LA-B6` a `LA-B8`, `LA-V13` a `LA-V25`, `LA-T12`, `LA-T13` y "matiz i" a
    "matiz iii" son del reporte **v0.2**. La numeracion de los dos reportes no
    se pisa.
  - `DR-` es el `design-reviewer`, reporte **v0.1**: `DR-B1`, `DR-B2`,
    `DR-V1` a `DR-V14`, `DR-C1` a `DR-C17`.
  - `C2` a `C6` sin prefijo son las estrategias de cartera de
    `docs/research/PROPUESTA_EXPLORATORIO_2.md`.
  - `S1` a `S10` y `P1` a `P8` son las preguntas a Santi de las dos versiones
    anteriores de este documento. Quedaron todas cerradas (13.6 y 13.7); lo
    que sigue abierto esta en 12.4.
- **[VERIFICAR]** marca un hecho externo que no se pudo comprobar desde el
  repo (el diseño se hizo sin leer `data/` y sin red). La seccion 11 los junta.
- **[SANTI]** marca una decision o un paso que depende de Santi. Donde hay una
  decision `[SANTI]`, el resto del diseño asume la opcion conservadora y dice
  que cambia si elige otra.
- **Vela base** es la del timeframe base de la estrategia (1h, 4h, 1d).
  **Vela de resolucion** es la que usa el venue simulado para resolver ordenes
  en reposo: la de 1 minuto del store, o la vela base en los instrumentos que
  la corrida nombra uno por uno (D7). Ojo: en `sr_aurum.data` "base" es la
  vela de 1m del store (`BASE_TF`); en este documento, fuera de la seccion de
  `data/`, "base" es siempre la de la estrategia.
- **Lo puesto en la posicion** es el margen: la plata propia que queda
  comprometida en esa operacion. A 1x es el nocional. En una escalera, **lo
  puesto en la operacion completa** es el margen de la escalera llena. Las
  unidades de cada porcentaje estan en D28.
- **Capital de la estrategia** es el equity del sleeve de la estrategia al
  cierre de la vela donde decide. Es contra lo que se mide la parte que va a
  cada operacion (DM4).

Estado de partida: Fase 1 y exploratorio 1 cerrados, rama `fase_2-motor` en
`a4d546f`, suite verde con 2076 tests. Las mediciones de la seccion 8.2 y los
numeros calculados de las tres pasadas (tope del stop, funding que agota el
margen; y en esta, la tabla de la escalera, la liquidacion en sus estados
intermedios y el rebalanceo desfasado una vela contra el benchmark) se
hicieron con prototipos sobre datos sinteticos en una carpeta temporal, fuera
del repo.

---

## 1. RESUMEN

1. Existe el motor de backtest definitivo: el `TradingLoop` del bloque F4 con
   un reloj historico, un venue simulado (spot y perpetuo USD-M) y un libro
   contable en memoria, detras de las interfaces que despues usan Binance (Fase 4)
   y el ledger persistente (Fase 5).
2. El dinero es `Decimal` cuantizado por activo desde la vela entera del store
   hasta el libro. El libro anota lo que el venue informa en cada ejecucion,
   asierta sus invariantes despues de cada evento y se compara contra el venue
   despues de cada vela, con tolerancia cero.
3. Corre estrategias de señales con salidas combinables (stop, take profit con
   cuatro reacciones, señal, trinquete) como ordenes en reposo que se resuelven
   con velas de 1 minuto recorridas en cuatro puntos, entrada simple o en
   escalera a la baja, apalancamiento con liquidacion (stop obligatorio, de a
   lo sumo 30% de lo puesto; cada variante apalancada con su gemela a 1x) y
   varias posiciones. El tamaño se escribe de una sola forma (que parte del
   capital va a cada operacion, apalancamiento y stop) y cada resultado
   informa cuanto se arriesga por operacion. Y corre estrategias de cartera
   con pesos objetivo, reserva de liquidez, rebalanceo que vende primero y
   compra en la vela siguiente, y aportes, medidas por valor cuota y partidas
   por año y por regimen.
4. Reproduce la lista de trades del exploratorio 1 y la cartera 50/50 del
   benchmark (con el desfase declarado de una vela entre la venta y la compra
   de cada rebalanceo), y una corrida de 5 años de velas de 1h, con las
   ordenes resueltas en 1 minuto, tarda menos de un segundo.
5. Nada habla con el exchange ni maneja claves: con este motor se hace el
   research (Fase 3). De paso cierra dos deudas: el warmup del PSAR lento
   queda cubierto por un test, y las metricas quedan verificadas contra una
   referencia externa.

---

## 2. DECISIONES

Una por cada punto de "Decisiones a tomar en el diseño" de la Fase 2 (DM1 a
DM4) y del bloque F4 (D4.1 a D4.4), mas las que aparecieron al diseñar y no se
pueden dejar al implementador (D5 a D37). Las decisiones del bloque F3 que no
son la cuantizacion (tolerancia de reconciliacion contra Binance, que hace el
halt, cada cuanto se materializa una foto) son de la Fase 5: aca el libro vive
en memoria, se compara contra el venue simulado con tolerancia cero (D26) y se
reproyecta en milisegundos (seccion 9).

### DM1. Politica de cuantizacion (F2.5, F3.5, FM.7)

**Decidida por Santi el 2026-10-09: `Decimal` con `quantize`, por activo y por
instrumento.** Cierra la decision abierta de `CLAUDE.md`, seccion 10. Queda
abierta solo la representacion persistida (texto decimal o entero en unidades
minimas en SQLite), que es de la Fase 5 y es sin perdida en los dos sentidos
porque todo valor ya esta cuantizado.

La precision es **por activo** para los saldos (no es lo mismo 0,00002 BTC que
0,00002 USDT) y **por instrumento** para cantidad y precio de una orden.

| Opcion | A favor | En contra |
|---|---|---|
| **A. `Decimal` con `quantize` a la precision de cada activo (saldos) y de cada instrumento (cantidad y precio)**, con la direccion de redondeo declarada por operacion. **Elegida** | Se lee igual que lo que devuelve Binance (`"0.00100000"`); una persona que audita lo sigue sin tablas de escala. `exchangeInfo` trae los pasos como texto decimal y entran sin conversion. El contexto de `decimal` permite **atrapar `FloatOperation`**: un `float` que se cuela en una cuenta de dinero levanta excepcion en vez de redondear en silencio. | Mas lento que enteros (medicion del PM: 5,6 veces `float` contra 1,8 veces de los enteros, sobre 100.000 operaciones de libro). |
| B. Enteros en unidades minimas por activo (satoshis de BTC, 1e-8 de USDT) | Mas rapido; exacto por construccion. | `cantidad x precio` mezcla dos escalas y hay que reescalar con redondeo a mano en cada producto y cada division: es reimplementar `Decimal` con mas superficie para bugs. Un entero suelto no dice en que escala esta; el error tipico (sumar satoshis con centavos) no lo atrapa ningun tipo. Descartada. |
| C. `float` o `float` redondeado | Lo mas rapido. | No cierra la invariante exacta (medicion del PM). Descartada por la invariante 2. |
| D. `Decimal` sin cuantizar | Simple. | Binance cuantiza cada cantidad, comision y saldo; un libro sin cuantizar diverge de lo que la Fase 5 va a reconciliar. Descartada. |

**Lo que pesa la velocidad, medido** (seccion 8.2): un loop vela a vela con
libro `Decimal`, invariantes despues de cada evento, valuacion y comparacion
contra el venue en cada vela, sobre 44.000 velas de 1h y unas 600 operaciones,
tarda 50 ms. La aritmetica de dinero es una parte chica de la corrida.

Todos los contratos de este documento usan el alias `Amount` (`= Decimal`) y
las funciones de `domain/money.py`, nunca operadores de `decimal` directos
sobre importes ajenos ni `round()`, `//` o `.quantize()` fuera de ese modulo
(LA-V4; lo verifica un escaneo, seccion 6).

Tabla de redondeo (la implementa `domain/money.py`; cada llamador nombra la
regla, nunca el modo de `decimal`). Las direcciones son las que el
`ledger-auditor` verifico en sus dos pasadas: ninguna combinacion crea dinero
a favor de la cuenta, tampoco con specs neutrales en USD-M largo y corto. La
ultima columna es la regla con nombre de `domain/money.py` (LA-V19: catorce
filas y siete reglas no se podian programar sin esta columna); hay **un test
por fila**, no por regla (`test_dm1_rounding_table_row_by_row`).

| # | Operacion | Redondeo | Por que | `Rule` y argumentos |
|---|---|---|---|---|
| 1 | Cantidad de una orden, compra o venta | Hacia abajo, al `stepSize` del instrumento | Nunca mas de lo pedido ni del saldo (F2.5: redondear hacia arriba una venta puede intentar vender mas de lo que hay) | `QTY`, paso `step_size` |
| 2 | Monto en quote de una compra spot por monto (`quoteOrderQty`, D19) | Hacia abajo, a la precision del activo quote | Nunca gastar mas de lo disponible | `CREDIT`, precision del quote |
| 3 | **Monto en quote de un fill** (`quote_qty` = `cantidad x precio`), en spot y en USD-M | Exacto si entra en la precision del quote; si no (solo con specs neutrales, D24), **una compra hacia arriba y una venta hacia abajo** | Conservador. Lo calcula **el venue, una sola vez**, y viaja en el fill: nadie vuelve a multiplicar cantidad por precio para mover un saldo (LA-B2, D26) | Compra `CHARGE`, venta `CREDIT`, precision del quote |
| 4 | Comision | Hacia arriba, a la precision del activo de la comision **[VERIFICAR]** como redondea Binance | Un cargo nunca se subestima | `CHARGE`, precision del activo |
| 5 | Funding pagado / cobrado | Pagado hacia arriba, cobrado hacia abajo | Conservador | Pagado `CHARGE`, cobrado `CREDIT` |
| 6 | Margen inicial de un fill que abre o aumenta (`quote_qty / L`) | Hacia arriba, a la precision del quote | El margen bloqueado nunca se subestima | `ratio(..., CHARGE)` |
| 7 | Margen liberado en una reduccion parcial; costo base o nocional de entrada asignado en una venta o reduccion parcial | Mitad al par (`HALF_EVEN`) a la precision del quote; **el resto queda en la posicion y el cierre total se lleva todo lo que queda** | La suma de las partes es exacta: la invariante no depende del modo | `split(...)` (`SPLIT`) |
| 8 | PnL realizado de USD-M | **Sin redondeo propio**: es `s_pos x (quote_qty del fill que reduce - nocional de entrada asignado)`, dos montos ya cuantizados (LA-B2) | El redondeo ya esta en `quote_qty` | — |
| 9 | Nivel de un stop, de un piso (reacciones B y C, trinquete, D18), del stop de la escalera (D37) y del disparo de un trailing | **Hacia el lado adverso a la posicion**: hacia abajo en un largo, hacia arriba en un corto, al `tickSize` | Para un stop debajo de la entrada es "mas lejos de la entrada" (la perdida planificada nunca se subestima); para un piso sobre la entrada es "mas cerca" (la ganancia asegurada nunca se sobreestima). La regla se define por el lado de la posicion, no por la entrada: con la entrada como referencia las dos frases se contradecian (LA-V19) | `LEVEL_ADVERSE`, `sign` = lado de la posicion |
| 10 | Nivel de take profit, de un escalon de la reaccion C y de activacion de un trailing | Hacia el lado favorable a la posicion (hacia arriba en un largo), al `tickSize` | La ganancia nunca se sobreestima: el nivel que hay que tocar queda un poco mas lejos | `LEVEL_FAVORABLE`, `sign` = lado de la posicion |
| 11 | Precio de liquidacion | Hacia el lado favorable a la posicion (hacia arriba en un largo), al `tickSize` | La liquidacion nunca se subestima: dispara un tick antes. Mientras la liquidacion este del lado adverso de la entrada, es "hacia la entrada" | `LEVEL_FAVORABLE`, `sign` = lado de la posicion |
| 12 | Precio de fill de mercado con slippage, y de un stop o trailing empeorado (D4.1) | **Contra la orden**: una compra hacia arriba, una venta hacia abajo, al `tickSize` | Conservador. Se define por el lado de la **orden**, no de la posicion: `LEVEL_ADVERSE` con el signo de una compra redondearia hacia abajo (LA-V19) | `FILL_WORSE`, `sign` = lado de la orden |
| 13 | Un % sobre lo puesto traducido a precio (`pct / L`, D28) | A 1e-8: hacia abajo para un stop (el de la lista de salidas y el de la escalera); hacia arriba para todo lo demas (take profit, escalones de ganancia, activacion del trailing y la primera caida de la escalera) | El stop nunca pierde mas de lo declarado; el take profit nunca queda mas cerca; un escalon de la escalera nunca queda mas cerca | `ratio(pct, L, 1e-8, CREDIT)` para un stop; `ratio(pct, L, 1e-8, CHARGE)` para lo demas |
| 14 | Cuotas emitidas por un aporte, y cuotas rescatadas por un retiro (D15) | Emitidas hacia abajo y rescatadas hacia arriba, a 1e-18 | Ni un aporte ni un retiro bajan el valor cuota (LA-V22) | Emitidas `CREDIT`, rescatadas `CHARGE` |
| 15 | Nivel de un escalon de entrada de la escalera a la baja (D37) | Hacia el lado adverso a la posicion que abriria (una compra, mas abajo), al `tickSize` | El escalon nunca queda mas cerca de lo declarado | `LEVEL_ADVERSE`, `sign` = lado de la escalera |

`CHARGE`, `CREDIT` y `QTY` reciben **magnitudes no negativas** y rechazan lo
demas (LA-V5): con signo, "hacia arriba" depende de si se usa `ROUND_UP` o
`ROUND_CEILING` (-0,894000001 da -0,89400001 o -0,89400000). El signo lo pone
el llamador despues de redondear la magnitud. `CHARGE` es "una magnitud hacia
arriba" y `CREDIT` "una magnitud hacia abajo": por eso sirven tambien para las
filas 13 y 14, que no son cargos ni cobros.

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
  (`snapshot:<archivo>` o `manual:<fuente y fecha>`). La fila vigente de cada
  instrumento tiene que coincidir con la foto: lo verifica un test que parsea la
  foto con `venue.instruments.parse_exchange_info` (que ademas ejercita F2.7
  sobre una respuesta real).
- Los cambios historicos conocidos entran como filas con fecha y fuente; hoy el
  unico conocido es el nocional minimo del perpetuo BTCUSDT (5 → 100 USDT,
  noviembre de 2023, **[VERIFICAR]** fecha exacta y valor previo). Para el
  resto, la fila de la foto rige hacia atras, y **cada resultado lo declara**
  ("specs de 2026 aplicadas a 2019, salvo las filas con fecha"). Cada orden
  anota la version de spec que la valido.
- **Tramos de margen de mantenimiento.** No vienen en `exchangeInfo`, y
  `GET /fapi/v1/leverageBracket` pide firma. La fuente es la respuesta de ese
  endpoint que publica el repo de freqtrade
  (`freqtrade/exchange/binance_leverage_tiers.json`, commit `3a73cdf`, archivo
  del 2026-10-08), que Santi ya bajo a `data/referencia/freqtrade_leverage_tiers/`
  (fuera de git). **Santi transcribe a `instruments.yaml` los tramos de los
  cinco perpetuos del universo desde ese archivo, con fuente y fecha**
  **[SANTI]** (paso 31). El archivo es de un repo GPL y no entra a git tal
  cual; los numeros son datos de Binance. El primer tramo de cada simbolo, que
  es el unico que alcanza una cuenta de 1.000 a 3.000 USDT, esta en D8 y en la
  seccion 11. **Los tramos del pasado no se conocen:** rigen hacia atras los
  de hoy y cada resultado lo declara, como con las specs.
- **Validacion al cargar un `SpecBook` real (LA-B2):** para cada instrumento,
  `tick_size x step_size` tiene que ser multiplo de la precision del activo
  quote. Con eso "el monto en quote de un fill es exacto" queda asertado en
  vez de supuesto. Si una spec real no lo cumple, la carga falla y se decide
  que hacer; no se redondea en silencio. (El `SpecBook` neutral de D24 no lo
  cumple a proposito, y por eso existe la regla de redondeo de `quote_qty`.)
- **Limites del trailing** (D18): paso, minimo y maximo de la distancia, por
  instrumento. En USD-M, `callbackRate` de 0,1% a 10% en pasos de 0,1%
  **[VERIFICAR]** el paso; en spot, el filtro `TRAILING_DELTA` de
  `exchangeInfo`, en puntos basicos **[VERIFICAR]** sus limites con la foto.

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
no existe como regla: se agrega un indicador (`drawdown_from_high`, paso 10,
con el procedimiento de `registrar-indicador`). Ejemplos en la seccion 4.6.

### DM4. Como conviven el sizing por riesgo (F4.4) y la exposicion fija del exploratorio 1

**Decidido por Santi el 2026-10-12: no conviven en esta fase.** El tamaño de
una estrategia de señales se escribe **de una sola forma**, y el sizing por
riesgo sale de la Fase 2.

La forma unica son tres numeros:

| Que | Donde se escribe |
|---|---|
| Que parte del capital de la estrategia va a cada operacion ("lo puesto") | `sizing: {kind: fixed_fraction, fraction: ...}` |
| El apalancamiento | `leverage` de la estrategia (1 en spot) |
| El stop, como % de lo puesto | `exits`, pieza `stop` (`pct`); en una escalera, `entry.stop_pct` (D37) |

Ejemplo de Santi: capital de la estrategia 1.000; 10% por operacion = 100
puestos; 3x = posicion de 300; stop de 30% = pierde como mucho 30 = 3% del
capital de la estrategia; en precio, -10%. ("Capital de la estrategia" es el
equity del sleeve al cierre de la decision. Con la comision de entrada
reservada, y una comision de 0,05%, la posicion es de 299,55 y no de 300:
formula de abajo.)

**El riesgo por operacion no se escribe: el motor lo calcula y lo informa.**
Es lo puesto en la operacion por su stop, como parte del capital de la
estrategia: `riesgo = parte puesta x stop` (en el ejemplo, 10% x 30% = 3%; en
una escalera, el presupuesto entero de la operacion por su stop). Con el stop
escrito sobre lo puesto, ese numero **no depende del apalancamiento**: a mas
apalancamiento el stop queda mas cerca en precio y la perdida al stop es la
misma. Sin stop (solo posible a 1x, D8) lo que se arriesga es lo puesto
entero, y asi se informa. Donde queda:

- en el registro de decisiones, en cada entrada (`DecisionRecord.detail`,
  clave `risk_of_capital`): con el presupuesto que **realmente** se puso, que
  puede ser menor que `fraction` si un tope o la caja libre lo redujeron;
- en cada operacion cerrada (`RoundTrip.risk_of_capital`);
- en el resultado de la corrida, por estrategia, el que sale de la config
  (`RunResult.risk_per_trade`).

No hay un tope de riesgo por operacion validado al cargar: no se pidio, y no
se agrega.

| Opcion | Por que no / por que si |
|---|---|
| Dos formas de escribir el tamaño: `fixed_fraction` y un sizer por riesgo (la version anterior) | Descartada por Santi. El sizer por riesgo calculaba el nocional desde la distancia del stop y **derivaba** el apalancamiento, y por eso arrastraba cuatro excepciones: el stop se tenia que escribir sobre el precio (no habia apalancamiento con el que traducir), el apalancamiento podia cambiar de una operacion a otra, la gemela a 1x tenia un caso propio, y la escalera con ese sizer se rechazaba. Con stops de porcentaje fijo no agrega nada: las dos formas son equivalentes (riesgo = parte puesta x stop) |
| **Una forma: parte del capital, apalancamiento y stop sobre lo puesto; el riesgo, un dato informado** | **Elegida.** |

El catalogo de sizers (`engine/risk.py`, `SIZERS`, F4.13) queda con **una
entrada**, `fixed_fraction`: presupuesto = `fraction` x capital de la
estrategia (acotado por la caja libre del sleeve en esa billetera). Sirve para
reproducir el exploratorio 1 (`fraction: 1`, `leverage: 1`) y para correr la
misma regla a 2x, 3x y 5x (D27). **El sizing por riesgo vuelve como otra
entrada de ese catalogo cuando entren stops de distancia variable** (por ATR u
otro indicador), que es donde deja de ser equivalente (seccion 9). Se propone
corregir F4.4 y F4.8 de `FASES.md` y la regla equivalente de `ROADMAP.md` en
ese sentido (seccion 12).

**Las carteras no pasan por un sizer** (DR-V8). `Sizer.size` es por
instrumento, y el rebalanceo autofinanciado acopla todos los activos de la
cartera: sus cantidades salen de `risk.rebalance_targets` (seccion 3);
`kind: portfolio` no tiene `sizing`.

**La escalera a la baja recibe su tamaño como cualquier estrategia** (D37): la
operacion entera recibe `fraction` del capital, y ese total se reparte entre
la orden inicial y los escalones segun sus pesos. Una estrategia de escalera
puede llevar una `fraction` mayor que una convencional (Santi: 1,5 o 2 veces):
es una eleccion de configuracion, no una regla del motor.

**No hay tamaño predeterminado silencioso** (D36, decision de Santi del
2026-10-11): una estrategia sin `sizing` solo corre si la corrida declara
`default_sizing`.

**Una sola formula de tamaño, que reserva la comision de entrada** (LA-B3 y
LA-V1; reemplaza a "margen = `fraction` x equity"): con presupuesto `P`,
apalancamiento `L` y `c` la tasa de comision de la entrada **cuando se cobra
en la moneda de la cuenta** (siempre en USD-M; en spot solo con
`fee_asset: quote`; con `fee_asset: received` la comision sale de las monedas
recibidas y `c = 0`):

```
nocional = P / (1/L + c)        margen = nocional / L        comision = nocional x c
```

de modo que `margen + comision = P`. Ejemplos calculados: `P = 1.000`, 3x,
`c = 0,05%` → nocional 2.995,51, margen 998,50, comision 1,50; 10x con
`c = 0,1%` → nocional 9.900,99, margen 990,10, comision 9,90; 1x con
`c = 0,15%` → nocional 998,50 (es el `E0 / (1 + c)` de 6.3). El colchon
`entry_buffer_bps` de D19 se aplica ademas, sobre `P`, por el movimiento de
precio entre el cierre de la decision y la apertura del fill. La comision de
salida y el funding no se reservan al entrar: la comision de salida sale del
margen liberado y el funding pagado sale del margen aislado (D8).

**Donde se valida cada cosa** (DR-V1, DR-C14):

- **En el schema** (`config/schema.py`), lo que sale de la config de una
  estrategia sola: `spot` solo admite `leverage: 1` y no admite corto (ya
  existe); la forma de `sizing` y de la escalera (4.6).
- **En `engine/validate.py`** (`validate_run`, antes del primer tick), lo que
  depende del motor: con apalancamiento, el stop es obligatorio y de a lo sumo
  30% de lo puesto (una sola condicion, en `venue/margin.py`, D8); el tamaño
  declarado (D36); los arboles del corto (4.6).
- **Al construir la estrategia** (`build_strategy`, tambien antes del primer
  tick): una escalera cuyo stop no queda mas alla del ultimo escalon no se
  puede armar (D37).

No se validan en el schema dos cosas que el diseño anterior ponia ahi, porque
el caso parametrizado de `tests/test_backtest.py` construye
`StrategySpec(leverage=3)` sin stop y `StrategySpec(direction="short")` sin
arboles del corto **fuera** de su `pytest.raises`, para afirmar que el motor
semilla los rechaza: con el rechazo en el schema ese test dejaria de
construirlos (6.5).

Con esto el apalancamiento es un numero que la estrategia escribe, no algo
que el motor deriva: al reves de como esta redactado F4.8 ("apalancamiento
derivado del sizing, nunca al reves"). Lo que esa regla cuidaba (que apalancar
no agrande lo que se arriesga sin que se vea) queda cubierto de otra forma: el
stop va sobre lo puesto, asi que el riesgo por operacion no cambia con el
apalancamiento y ademas se informa; con apalancamiento el stop es obligatorio
y tiene tope (D8); y **una variante apalancada es operable** solo si se
reporta al lado de la misma regla a 1x (D27). Todo resultado con
apalancamiento mayor que 1 lleva la marca `leverage_axis` en el registro, para
que el reporte y el `strategy-validator` siempre lo vean.

### D4.1. Como se expresa un fill pesimista (F4.10)

Un **catalogo de modelos de fill** (`venue/simulated.py`), con dos entradas que
se diferencian en lo que la vela no puede decir. El orden en que se visitan
los precios de la vela **no** depende del modelo de fill: es el recorrido en
cuatro puntos de D7, igual en los dos.

| | Optimista | Pesimista |
|---|---|---|
| Orden limite (take profit maker, escalones de la escalera) | Llena si el tramo del recorrido **toca** el nivel | Llena solo si el tramo **atraviesa** el nivel por `max(1 tick, penetration_bps)` |
| Stop (orden stop-market) y trailing ya disparado | Llena en el nivel; si la vela de resolucion abre pasado el nivel, en esa apertura | Llena en el nivel empeorado en `stop_slippage_bps`; con salto, en la apertura empeorada igual |
| Mercado (entradas y salidas por señal) | Apertura siguiente + `slippage_bps` del modelo de costos | Igual (el slippage de mercado es del modelo de costos, no del modo) |
| Precio de un limite | Su nivel, siempre, aunque la vela abra mas alla (M3) | Igual |

El llenado es **deterministico**: toca, o atraviesa por un margen. No hay
probabilidad de llenado ni semilla (D25).

La penetracion se expresa en **bps del precio convertidos a ticks, con minimo
de un tick**, no en ticks: un tick de BTCUSDT spot es 0,01 USDT **[VERIFICAR]**
sobre 60.000, y "un tick de penetracion" no distinguiria los dos modos.
Valores por defecto propuestos (van al pre-registro del research, que los puede
cambiar antes de correr): `penetration_bps = 5`, `stop_slippage_bps = 10`.

"Tocar" un nivel para **mover** un stop (reacciones B y C de D18) no pasa por
el modelo de fill: es una decision del catalogo de salidas, que en vivo no
tiene modelo de fill, y usa el extremo de la ultima vela base cerrada tal
cual.

El catalogo se indexa con `[]` y falla con la lista de claves validas, como
todos los de este diseño (regla general en la seccion 3).

### D4.2. Como se modela el complemento tras un fill parcial (F4.11)

En backtest, una ejecucion parcial sale de un **tope de participacion**: una
orden no puede llenar, en una vela de resolucion, mas que `fraction` x el
volumen operado en una ventana **anterior** al fill.

**Contra que vela se mide, ahora que las ordenes se resuelven en 1 minuto**
(decidido por Santi el 2026-10-11: 10% del volumen de los 60 minutos
anteriores al fill):

| Opcion | Por que no / por que si |
|---|---|
| El volumen de la vela de 1 minuto del fill | Descartada. El 10% de un minuto es una fraccion minima del de una hora: en PAXG una orden de 1.000 a 3.000 USDT se partiria casi siempre, y el modelo pasaria a dominar el resultado sin mas evidencia que antes. |
| El volumen de la vela base que contiene el fill, o una ventana hacia adelante | Descartada. Usa volumen posterior al fill: una corrida cortada en esa vela daria un fill distinto, y el guard de truncamiento del diario dejaria de ser exacto. |
| **El volumen de los `window` minutos cerrados antes de la vela del fill** | **Elegida.** Es causal (lo conoceria una ejecucion real), no depende del timeframe de la estrategia y no rompe el truncamiento. |

Regla, definida contra la **apertura de la vela de resolucion del fill**
(LA-V24): `tope = fraction x suma del volumen (en unidades del activo base) de
las velas de resolucion que cerraron a mas tardar en esa apertura, dentro de
los window minutos anteriores a ella`.

- Una orden de mercado llena en la apertura de la vela base que abre en `T`:
  la ventana es `[T - window, T)`.
- Una orden en reposo llena dentro del minuto que abre en `m` (su fill lleva
  la hora del cierre, `m + 1 minuto`): la ventana es `[m - window, m)`. **El
  minuto del propio fill no entra.** Una version anterior decia "cierre <=
  instante del fill", que para una orden en reposo incluia justo ese minuto:
  volumen que una ejecucion real no conoce entero cuando empieza a llenar.

En un instrumento que la corrida resuelve por vela base (D7), la ventana se
arma con velas base: las que entren en `window` antes de la apertura de la
vela del fill y, como minimo, la ultima cerrada.

**Una serie sin volumen no tiene tope, y eso se escribe, no se infiere**
(DR-B2). La corrida nombra los instrumentos que corren sin tope por no tener
volumen (`participation.no_volume`, 4.6). Con el tope prendido, una serie sin
volumen que no esta en esa lista es **error antes del primer tick**, no una
orden que llena entera en silencio. El resultado declara los que corrieron sin
tope.

Valores por defecto: `fraction = 0.10`, `window = 60 minutos`. Con 60 minutos
el tope tiene la magnitud del diseño anterior (10% de una hora) para cualquier
timeframe; con USD 1.000 a 3.000 casi nunca muerde, salvo en PAXG temprano.
`null` lo apaga (la reproduccion del exploratorio lo apaga). Los dos numeros
van al pre-registro del research, que los puede cambiar antes de correr.

- **Orden de mercado:** se comporta como IOC: llena hasta el tope y el resto
  vence (`EXPIRED`). El `OrderManager` (`engine/orders.py`, codigo compartido
  con vivo) emite un **complemento** en el tick siguiente, a mercado, por el
  remanente, con `clientOrderId` derivado (`...-c1`, `...-c2`). Una entrada se
  complementa hasta `max_complements = 3` (parametro del `OrderManager`, que
  es quien los emite, DR-V14) y despues se abandona el remanente (queda
  anotado); **una salida se complementa sin tope** hasta quedar plano.
- **Ordenes de una cartera:** no se complementan por este camino. La cartera
  es la unica dueña de su rebalanceo (D34): lo que falto llenar de una compra
  lo vuelve a pedir ella en el tick siguiente, con la caja real, y cuenta
  como un reintento.
- **Orden limite:** el remanente queda en reposo; sigue llenando en las velas
  de resolucion siguientes, cada una con su tope.
- **Stop y trailing:** al disparar son ordenes de mercado: llenan hasta el
  tope y el resto se complementa como una salida.
- El precio medio de entrada sale de los fills (cada uno con su precio), no de
  la orden. Por eso F4.11 cambia el resultado y se modela.

Se declara: en backtest las parciales salen de un modelo, no de evidencia de la
vela; lo que se prueba es que el motor las aguanta y que el precio medio es el
correcto, no cuantas habra en vivo. Una orden de mercado real no queda a
medias: camina el libro y paga mas; eso lo modela el slippage (con su
excepcion por par, D13), no este tope. Que la entrada abandone el remanente
despues de tres complementos y la salida complemente sin tope es **una
decision de este diseño, no una pregunta para Santi**: no se persigue una
entrada (la señal ya paso, y cada complemento entra a un precio mas lejano
del que la decidio) y no se deja una salida a medias (una posicion que la
estrategia ya decidio cerrar no queda abierta por un remanente). El
`design-reviewer` pidio que quedara a la vista; `max_complements` es un
parametro de la corrida.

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
4. Entradas, por `priority` ascendente y despues por `strategy_id`; cada una
   se dimensiona contra el capital disponible estimado despues de lo anterior.
5. Compras de las carteras, con la caja que **ya hay**: las de un rebalanceo
   cuyas ventas ejecutaron en un tick anterior (D34), los tramos de la reserva
   y la compra periodica. **Las compras de un rebalanceo nunca van en el mismo
   envio que sus ventas.**

Una intencion que no entra entera se **reduce** si lo que queda supera el
nocional minimo, y si no se **saltea**; las dos cosas quedan en el registro de
decisiones con el motivo. Se descarto el prorrateo entre estrategias: esconde
las prioridades y hace que agregar una estrategia cambie el tamaño de todas
las otras.

El apalancamiento no esta en esta lista: es fijo por instrumento durante toda
la corrida y el loop lo manda una vez, antes del primer tick (D29).

Una version anterior de este diseño dimensionaba las compras de un rebalanceo
al cierre, con el producido **estimado** de ventas que llenaban en la apertura
siguiente, les ponia un colchon (`rebalance_buffer_bps`) y, si la apertura
traia un salto, el venue rechazaba la compra y habia que volver a pedirla, con
dos dueños para el reintento (DR-V10). Eso se reemplaza entero por D34: no hay
estimacion, no hay colchon y el reintento tiene un solo dueño.

### D5. El precio exacto llega desde la vela entera del store (F2.4)

`FrameCache` hoy solo entrega frames `float` (`read_candles` divide por
`SCALE`). El venue simulado necesita el OHLC exacto, de la vela base y de la
vela de 1 minuto (D7). Opciones:

| Opcion | Por que no / por que si |
|---|---|
| Recuperar el entero del `float` (`round(p x 1e8)`) | Descartada aunque es exacta en el rango real (verificado: 200.000 velas, vuelta exacta): F2.4 pide que el dinero no pase por `float`, y "es exacto en este rango" es una propiedad que alguien rompe sin enterarse. |
| Dos lecturas del store (enteros y `float`) | Descartada: duplica la lectura mas cara de la corrida. |
| **Una lectura de enteros; el frame `float` se arma de ese arreglo exactamente como hoy, y el OHLC entero se resamplea aparte** | **Elegida.** |

- `data/candles.py`: la lectura a arreglo de `read_candles` se extrae a una
  funcion privada que devuelve `(ts, matriz int64)`; `read_candles` la usa y su
  salida no cambia ni un bit.
- `data/resample.py`: `FrameCache` guarda ademas el OHLC entero de la vela de
  1m del store y ofrece `exact(tf) -> pd.DataFrame` (open, high, low, close y
  volume como `int64` en 1e-8, con `first`/`max`/`min`/`last`/`sum`, exactos
  en enteros) para cualquier timeframe, **incluido `"1m"`**: `exact("1m")` es
  la serie de resolucion del venue y `exact(base_tf)` la de la estrategia. Las
  dos salen del mismo arreglo, asi que **cada vela base es exactamente el
  agregado de sus velas de 1 minuto** (su maximo es el mayor de los maximos,
  su minimo el menor de los minimos): el venue se apoya en eso (D7), un test
  lo fija, y `InstrumentData` lo verifica al construirse, **una vez por
  carga** y no en cada corrida (DR-V13). `data` sigue sin importar nada de
  afuera: el motor lo convierte con `ExactBars.from_scaled_frame`
  (`domain/series.py`), que recibe la duracion de la vela en milisegundos
  para que `domain` no importe `data.timeframes` (DR-C13). Los frames `float` para
  indicadores siguen resampleandose del frame `float`, como hoy: el volumen se
  suma en `float` igual que antes, y los indicadores no cambian ni un bit
  (condicion para reproducir el exploratorio). Medido: el OHLC `float` del
  resampleo es bit a bit el OHLC entero dividido por `SCALE`
  (`max(a/S, b/S) = max(a, b)/S` porque la division correctamente redondeada
  es monotona); un test lo fija.
- **Volumen sin desborde (LA-V12).** El volumen entero en 1e-8 sumado a un dia
  puede pasar de `int64` (un dia de DOGE se acerca a 9,2e18). `exact(tf)`
  verifica cada suma de volumen contra la misma suma en `float` y levanta
  `OverflowError` si se acerca al limite: nunca devuelve un volumen que dio la
  vuelta. Si salta con datos reales **[VERIFICAR]** (no se leyo `data/`), el
  tope de participacion de D4.2 no necesita el volumen resampleado: suma
  ventanas de a lo sumo `window` velas de 1 minuto como enteros de Python
  (los accesores de `ExactBars` devuelven `int` de Python, no `numpy.int64`).
- `research/holdout.py`: `load_frames_sealed` devuelve el mismo `FrameCache`
  (ya trae los enteros; su chequeo posterior ya mira la base de 1m) y se
  agrega `read_daily_exact_sealed` para las series externas (el oro de Stooq),
  que el store ya guarda en enteros.
- Memoria, medida: el OHLCV entero de 1m de un instrumento, 5 años (2,64
  millones de filas x 5 columnas x 8 bytes), son 106 MB, que ahora quedan
  cargados durante la corrida porque el venue los usa. Contra el pico de
  1,7 GB que ya mide el runner al cargar, no cambia el orden de magnitud.

### D6. Decision sobre velas cerradas: precalculo vectorizado detras de una vista acotada (F4.2, invariantes 1 y 6)

El arbol de reglas evalua una `Series` entera (`evaluate_tree`). En vivo se
evalua sobre la ventana cargada y se lee la ultima fila; en backtest, evaluar
la ventana en cada vela cuesta 1,5 ms por vela (medido: 66 s para 44.000 velas)
contra 8 ms para la serie entera.

**Elegida:** la estrategia tiene un solo camino, `prepare(frames)` (calcula
indicadores y señales sobre los frames que le dan) y `decide(ctx)` (lee **solo
el instante `ctx.now`** a traves de una `MarketView`). Lo que cambia entre
backtest y vivo es **cuando se llama `prepare` y con cuanta historia**, y eso
lo decide el feed, no el loop. `feed.refresh(now)` es **lo primero de cada
tick** en los dos modos (DR-V3): `HistoricalFeed.refresh(now)` no recalcula
nada, pero guarda `now`, y `feed.view(now)` levanta si se le pide un instante
posterior al ultimo refrescado; `LiveFeed.refresh(now)` (Fase 6) agrega la
vela nueva y vuelve a preparar. Con el `refresh` vacio y llamado tarde, como
estaba, la valuacion usaria el cierre anterior en vivo y el backtest no lo
mostraria.

Lo que `prepare` devuelve (`PreparedSignals`: arreglos por nombre, alineados a
la vela base) **no se lo queda la estrategia** (DR-C2): el loop se lo entrega
al feed (`feed.attach(strategy_id, prepared)`) y `decide` lo lee solo por
`MarketView.signal` y `MarketView.value`, acotado a `now`. Si la estrategia
guardara los arreglos tendria un canal a `t + 1` por fuera de la vista.

La equivalencia descansa en tres guards:

- La invariancia por truncamiento de indicadores y reglas que ya existe
  (`tests/test_truncation_invariance.py`) y la de la alineacion MTF
  (`test_evaluate_tree_on_truncated_frames_matches_full`): el valor en `t` no
  depende de lo que viene despues.
- La suficiencia de warmup (`tests/test_warmup_sufficiency.py`): el valor en
  `t` no depende de cuanta historia hay antes, si hay al menos el warmup
  declarado. Hoy no cubre el PSAR con aceleraciones lentas: lo cierra el
  paso 9 (D30).
- Un **simulador de vivo** en tests (`IncrementalFeed`: prepara en cada tick
  sobre los frames que veria el vivo) que tiene que producir el mismo diario y
  el mismo registro de decisiones que el feed historico. Es el criterio de
  aceptacion del bloque F4 ("el mismo YAML produce el mismo arbol de
  decisiones en backtest y en el simulador de vivo"). **Trunca por los dos
  lados** (D30): por la derecha en `now`, y por la izquierda a la ventana que
  el vivo cargaria (el warmup del plan de carga). Truncando solo por la
  derecha, el simulador calcula con toda la historia igual que el backtest y
  no puede ver un warmup corto.

  Para que lo probado sea lo que despues se despacha y no un modelo del vivo
  (DR-V2): la **politica de ventana** (plan de carga mas `now` → limites por
  timeframe, y que una vela de un timeframe superior solo se ve cuando
  **cerro**, no por su etiqueta) es una funcion pura de `engine/feed.py`
  (`live_window`), la misma que usara el `LiveFeed` de la Fase 6; y el
  `IncrementalFeed` arma sus frames **re-resampleando la vela de 1 minuto
  truncada** con `FrameCache` y `resample()` reales, no recortando frames ya
  resampleados.

La `MarketView` no expone arreglos: `signal(strategy_id, name)`,
`close(instrument)`, `history(instrument, column, n)` devuelven valores con
indice `<= now`; pedir mas alla levanta `LookAheadError`. Es una barrera estructural, no una
garantia: el guard que garantiza es el de truncamiento del diario (seccion 6).

### D7. Orden de los sucesos: dentro del instante, y dentro de la vela (F4.3, F4.7, F4.9)

**Decidido por Santi el 2026-10-10** en sus dos partes nuevas: las ordenes en
reposo se resuelven con velas de 1 minuto (o con la vela base, en los
instrumentos que la corrida nombra), y cada vela de resolucion se recorre en
cuatro puntos, primero el extremo adverso.

**Dentro del instante.** El tiempo del motor es un entero de milisegundos UTC
(`Instant`). Dentro del venue simulado cada suceso tiene una clave `(instante,
fase)` y se procesan en orden de clave. Las fases son **vocabulario interno
del venue simulado** (`venue/simulated.py`): no viajan en los eventos de la
interfaz ni las conoce el loop (DR-V4). Hacia afuera el orden de la verdad es
`seq`.

| Fase | Que pasa en el instante `t` |
|---|---|
| 0 `INTRABAR` | Los fills de las ordenes en reposo resueltos por la vela de resolucion que **cierra** en `t` (stops, take profits, limites, trailing, liquidaciones). Su hora es `t`, el cierre de esa vela de resolucion |
| 1 `CASH` | Aportes y retiros programados para `t`. Siempre caen en un cierre de vela base: el calendario de aportes ya los lleva ahi (D15). El loop valua la cuenta **antes** de aplicarlos |
| 2 `DECISION` | Decision de las estrategias sobre velas cerradas hasta `t`; ordenes |
| 3 `OPEN_FILL` | Ordenes de mercado decididas en `t` llenan en la apertura de la vela que **abre** en `t`. **Antes de llenar**, si esa apertura ya paso la liquidacion de la posicion que existe en el instrumento, se liquida primero (D8, LA-B6b) |
| 4 `FUNDING` | Eventos de funding con timestamp `t` |

Con esa tabla las reglas de M8 salen solas (un evento de funding en la
apertura de la vela de entrada se cobra; uno en la apertura de la salida por
señal no; uno en el cierre de la vela de resolucion donde salto el stop no) y
se testean como propiedad (seccion 6). Con resolucion de 1 minuto un fill
dentro de la vela base tiene su hora propia (el cierre de su minuto), asi que
un evento de funding dentro de la vela base se cobra o no segun caiga antes o
despues del fill, con un minuto de incertidumbre. **Eso disuelve LA-V10** (el
funding dentro de la vela de salida): el caso que queda es la resolucion por
vela base con una vela mas larga que el intervalo de funding (un perpetuo en
velas diarias), donde todo evento dentro de la vela se aplica antes que un
stop de esa vela; es conservador cuando se paga y optimista cuando se cobra, y
se declara en el resultado.

**Cuando se entera el loop de cada cosa: una sola pasada por tick.**
`venue.poll(now)` devuelve todo lo que le paso a la cuenta y todavia no se
informo, en orden de `seq`. El loop lo llama **una vez por tick, al empezar**,
y recibe todo lo anterior a la decision de `now`: lo pendiente de antes (los
fills de mercado de lo que mando en el tick anterior, fase 3; el funding de
ese instante, fase 4; lo que paso dentro de la vela que acaba de cerrar) y las
fases 0 y 1 de `now`. Los fills de mercado de lo que decide en `now` (fase 3
de `now`) y el funding de `now` (fase 4) llegan en el `poll` del tick
siguiente. **Lo que reacciona a un fill o a un rechazo lo hace en el tick
siguiente**, en backtest y en vivo: el complemento de una parcial (D4.2), la
compra de un rebalanceo (D34) y la salida de una posicion que quedo sin
proteccion (D33). No hay un segundo `poll` dentro del tick ni una segunda
ronda de decisiones (decidido por Santi el 2026-10-12). La unica llamada de
mas es el `poll` de cierre de la corrida, despues del ultimo tick, para
recibir las ordenes que llenan al ultimo cierre (D14).

**Con que vela se resuelven las ordenes en reposo: se escribe, no se infiere**
(DR-B2, DR-V6). `venue.resolution` del `RunSpec` dice, por instrumento, con
que serie se resuelve:

| En el `RunSpec` | Que hace | Para que |
|---|---|---|
| `resolution: {default: one_minute, base_bar: ["spot:XAUUSD"]}` | Cada instrumento se resuelve con sus velas de 1 minuto, **salvo los que la lista nombra**, que se resuelven con su vela base | Todo el research con datos del store; la serie diaria larga del oro va nombrada |
| `resolution: {default: base_bar}` | Todo se resuelve con la vela base | La reproduccion del exploratorio 1, que no puede cambiar (6.3) |

**Que falte la serie de 1 minuto en un instrumento que no esta nombrado es
error antes del primer tick** (`validate_run`), no una caida a la vela base
con una linea en las declaraciones: es el mismo criterio que una spec real
faltante (D24) y que un `mark_price` ausente (D12). En 1.500 corridas nadie
lee las declaraciones, y un `InstrumentData` de BTC armado sin su serie de 1
minuto por error daria un resultado plausible. Por la misma razon, nombrar en
`base_bar` un instrumento que si trae serie de 1 minuto es valido (se resuelve
por vela base porque asi se pidio) y el resultado lo declara por instrumento.

No hay un catalogo de resoluciones: la segunda entrada era el respaldo de la
primera. La composicion le pasa al venue, por instrumento, **la serie con la
que resuelve** (`MarketTape.resolution(instrument)`), y el venue tiene una
sola regla para cualquier serie.

Las ordenes de **mercado** no cambian: llenan en la apertura de la vela base
siguiente a la decision (F4.3), con cualquiera de las dos.

**El trailing (reaccion D de D18) exige serie de 1 minuto** (decidido por
Santi el 2026-10-11). En un instrumento que se resuelve por vela base no esta
disponible: la corrida no arranca. Se eligio no ofrecerlo "aproximado": un
trailing depende del orden de maximos y minimos dentro de la vela, que es
justo lo que una vela diaria no dice, y un numero aproximado al lado de uno
exacto se lee igual. La condicion esta escrita **una vez**
(`venue.instruments.validate_trailing`, que recibe la duracion de la serie de
resolucion): la usan `validate_run` antes del primer tick y el venue al
recibir la orden (`UNSUPPORTED_ORDER_TYPE`). Las demas ordenes (stop, take
profit, limites, liquidacion) si se resuelven con la vela base del oro largo,
con el mismo recorrido en cuatro puntos, y el resultado lo declara.

**Dentro de la vela: recorrido en cuatro puntos.** Cada vela de resolucion se
recorre como cuatro precios en orden, y las ordenes en reposo del instrumento
se emparejan despues de cada punto. El orden es **primero el extremo adverso
a la posicion**:

| Estado del instrumento al empezar la vela | Recorrido |
|---|---|
| Posicion larga (incluida la que entro en esta apertura) | apertura, **minimo**, maximo, cierre |
| Posicion corta | apertura, **maximo**, minimo, cierre |
| Sin posicion, con ordenes de entrada en reposo de un lado (los escalones de la escalera a la baja, un limite de entrada con remanente) | El del lado que esas ordenes abririan: para compras, apertura, minimo, maximo, cierre |
| Sin posicion y sin ordenes en reposo | Nada que emparejar |

Reglas del recorrido, las mismas para toda orden (no hay una regla por tipo):

1. **La apertura es un salto.** Entre el cierre de la vela anterior y esta
   apertura el precio pudo saltar (un hueco, o el oro de un dia al otro). En el
   punto de apertura llena toda orden cuyo nivel quedo del otro lado: un stop
   o un trailing ya activo, **al precio de la apertura** (peor que su nivel,
   M3); un limite, **en su nivel** (M3: pesimista con salto); y si la apertura
   quedo pasada la liquidacion, la posicion se liquida (D8) aunque tambien
   haya saltado el stop. Ese chequeo de la liquidacion en la apertura va
   **antes** que los fills de mercado de esa misma apertura (fase 3 de la
   tabla de arriba).
2. **Entre dos puntos el precio barre el tramo en un solo sentido**, y las
   ordenes disparan en el orden en que el barrido alcanza sus niveles. Yendo
   al extremo adverso de un largo se alcanza primero el stop y despues la
   liquidacion: con stop, llena el stop en su nivel; sin stop, liquida.
3. Al llenar una pata de una lista (D29) las otras se cancelan en ese mismo
   punto; al quedar plana la posicion, sus ordenes de proteccion dejan de
   existir para los puntos que faltan, y tambien las ordenes de entrada
   atadas a esa lista (los escalones que quedaban de una escalera, D29).
4. **Lo que entra dentro del recorrido no sale con ganancia en la misma vela
   de resolucion.** Si en una vela llena una orden de entrada en reposo (un
   escalon), en lo que queda de esa vela siguen activas las ordenes del lado
   adverso (el stop y la liquidacion) pero ningun limite de salida
   llena hasta la vela de resolucion siguiente. Es el mismo criterio pesimista
   aplicado al caso que el orden de los puntos no resuelve: con "adverso
   primero", un escalon que llena en el minimo podria tomar ganancia en el
   maximo de la misma vela, y nada dice que el maximo vino despues. No aplica a
   una entrada a mercado, que llena en la apertura: toda la vela ocurre
   despues (M3 del motor semilla).
5. Un trailing sigue los puntos: su maximo (minimo en el corto) se actualiza
   en cada punto favorable y su nivel se compara en cada punto adverso (D18).
6. Si hubiera ordenes de entrada en reposo de los dos lados sin posicion (el
   catalogo de hoy no lo produce), el recorrido es apertura, maximo, minimo,
   cierre, y el venue lo cuenta (`ambiguous_bar_order`).

Por que "adverso primero" y no otra cosa:

| Opcion | Por que no / por que si |
|---|---|
| Apertura, maximo, minimo, cierre, siempre (el defecto de NautilusTrader) | Descartada. Para un largo visita primero el take profit: cuando stop y take profit caen en la misma vela gana el take profit, al reves de F4.7. |
| Primero el extremo mas cercano a la apertura (la opcion adaptativa de NautilusTrader) | Descartada. Es una heuristica: su propia documentacion dice que la precision "depende del mercado, el intervalo y la fuente". |
| Reglas por tipo de orden ("gana el stop", "la liquidacion va antes", "el trailing asi") | Descartada. Era el diseño anterior; cada orden nueva pedia su regla y sus empates. |
| **Primero el extremo adverso a la posicion** | **Elegida (Santi).** Es el criterio pesimista dicho una sola vez: reproduce "gana el stop" (F4.7) y sirve igual para el stop, el take profit, el trailing y la liquidacion. |

**Que da con resolucion por vela base, contra el motor semilla.** Lo mismo,
caso por caso, salvo uno:

| Caso (largo; el corto es el espejo) | Motor semilla | Cuatro puntos sobre la vela base |
|---|---|---|
| La vela abre en el stop o pasada el stop | Stop en la apertura | Igual (punto de apertura, regla 1) |
| El minimo toca el stop | Stop en su nivel | Igual (tramo al minimo) |
| Minimo toca el stop y maximo toca el take profit, sin salto | Gana el stop | Igual: el minimo se visita antes |
| Solo el maximo toca el take profit | Take profit en su nivel | Igual (tramo al maximo) |
| La vela abre pasada el take profit y no toca el stop | Take profit en su nivel | Igual (punto de apertura, regla 1) |
| Corto a 1x sin stop: la vela abre pasada la liquidacion, o el maximo la toca | `liq`, en la apertura o en el nivel (+90%) | Mismo motivo y misma vela si el precio llega; el nivel y el precio del cierre son los de D8 (diferencia R2, 6.3) |
| **La vela abre pasada el take profit y despues el minimo toca el stop** | **Gana el stop** | **Llena el take profit** en el punto de apertura: la apertura ocurrio antes que el minimo, no hay empate |

El ultimo caso es una diferencia declarada (R8, seccion 6.3). No aparece en la
reproduccion del exploratorio 1: ninguna celda del pre-registro tiene take
profit (`config/research/exploratorio.yaml` solo define `sl_pct`), y los casos
construidos de `tests/test_backtest.py` que combinan stop y take profit
(`test_sl_beats_tp_in_the_same_candle`, `test_take_profit_fires`) no tienen
salto en la apertura. **Decidido por Santi el 2026-10-11:** llena el take
profit, el recorrido tal como esta. No hay excepcion para el take profit en el
punto de apertura.

**Con resolucion de 1 minuto los resultados cambian respecto de la vela
base** solo donde la vela base no alcanzaba: cuando stop y take profit caen
en la misma vela base decide el minuto en que cayo cada uno (el empate queda
confinado a un minuto), y el trailing existe. El venue cuenta las dos cosas
(`stop_tp_same_bar`, a nivel de vela de resolucion).

**Como se recorre sin pagar 60 minutos por vela (descenso perezoso).** Como
la vela base es exactamente el agregado de sus minutos (D5), el venue mira
primero el rango de la vela base: si su minimo y su maximo no alcanzan ningun
nivel en reposo del instrumento (y ningun trailing activo puede disparar ni
activarse en ese rango), no pasa nada en ninguno de sus minutos y no se
desciende. Solo cuando algun nivel cae dentro del rango se recorren los
minutos de esa vela. Es exacto, no una aproximacion: la prueba es la
igualdad de resultados entre el descenso perezoso y el recorrido minuto a
minuto, que es un test (seccion 6) y esta medida (8.2). Con un trailing
activo el chequeo previo usa el nivel mas alto que podria alcanzar en esa vela
(`max(maximo seguido, maximo de la vela) x (1 - distancia)`): si el minimo de
la vela queda por encima, no puede disparar y solo se actualiza el maximo.

**La liquidacion del chequeo previo es la de despues del funding de esa vela**
(LA-V15). Con vela base de 4 horas o de un dia hay eventos de funding adentro;
cada uno que la posicion paga acerca la liquidacion (D8). El chequeo previo
compara el rango de la vela contra la liquidacion **mas cercana al precio que
puede haber en esa vela**: la que resulta de aplicar todos los eventos que la
posicion paga dentro de ella (el funding cobrado no la mueve, y el pagado solo
la acerca, asi que esa es la peor). Si el rango la alcanza, se desciende y el
recorrido usa la liquidacion vigente en cada minuto. Con la liquidacion de
antes del funding, como estaba, el chequeo podia descartar una vela donde la
liquidacion recalculada si caia dentro del rango.

### D8. Margen aislado, liquidacion y regla de distancia (FM.2, F4.8)

**Margen aislado**, una posicion neta por simbolo (modo one-way). Con margen
cruzado la liquidacion de una posicion depende de las otras (FM.3) y la regla
de distancia, que es por posicion, deja de tener sentido. En vivo
(Fase 4) hay que poner el simbolo en aislado por API; hoy Binance arranca en cruzado
**[VERIFICAR]**.

Formula (USD-M, aislado, one-way, la de Binance **[VERIFICAR]**), con `s` = +1
largo y -1 corto, `Q` la cantidad, `EP` el precio de entrada, `M` el margen
aislado, `mmr` y `cum` del tramo del nocional:

```
LP = (M + cum - s x Q x EP) / (Q x mmr - s x Q)
```

que para el largo es `(EP - (M + cum)/Q) / (1 - mmr)` y para el corto
`(EP + (M + cum)/Q) / (1 + mmr)`. El motor no guarda `EP` (un promedio sin
regla de redondeo): guarda el **nocional de entrada** de lo que esta abierto,
`N = Q x EP`, que es una suma de montos ya cuantizados, y la formula se
calcula con `N` en lugar de `Q x EP` (LA-V21). Con `M = N / L`, `cum = 0` y el
primer tramo de BTCUSDT y ETHUSDT (`mmr = 0,40%`):

| L | Liquidacion del largo | Un tercio de esa distancia | Liquidacion del corto | Un tercio de esa distancia | Tope de 30% de lo puesto, en precio | Tabla del roadmap |
|---|---|---|---|---|---|---|
| 2x | -49,80% | 16,60% | +49,40% | 16,47% | 15,00% | — |
| 3x | -33,07% | 11,02% | +32,80% | 10,93% | 10,00% | 11% |
| 5x | -19,68% | 6,56% | +19,52% | 6,51% | 6,00% | 6,6% |
| 10x | -9,64% | 3,21% | +9,56% | 3,19% | 3,00% | 3,3% |

El corto es mas estricto que el largo (LA-V9). A 1x el largo no liquida
(`LP = 0`) y el corto liquida a +99,2%, no al +90% implicito del motor semilla
(`SHORT.liq_pct`); en el registro del exploratorio no hubo ninguna salida `liq`
(verificado sobre los 86.688 trades guardados), asi que la diferencia no cambia
la reproduccion.

**Tramos de margen de mantenimiento, dato del 2026-10-08** (fuente en DM2).
Primer tramo de cada perpetuo del universo:

| Simbolo | Nocional hasta | `mmr` | `cum` | Apalancamiento maximo |
|---|---|---|---|---|
| BTCUSDT | 300.000 | 0,40% | 0 | 150 |
| ETHUSDT | 300.000 | 0,40% | 0 | 150 |
| SOLUSDT | 50.000 | 0,50% | 0 | 100 |
| XRPUSDT | 40.000 | 0,50% | 0 | 100 |
| DOGEUSDT | 80.000 | 0,65% | 0 | 75 |

Una cuenta de 1.000 a 3.000 USDT a 5x no sale del primer tramo de ninguno. El
tramo se elige por el nocional de la posicion cada vez que cambia su cantidad.
Los tramos del pasado no se conocen: se aplican los de hoy y se declara.

**Definicion de stop loss (Santi, 2026-10-11).** Cuando en este proyecto se
habla de un stop loss se habla del **% de la plata puesta en esa operacion que
se acepta perder**. No es un % del tamaño apalancado ni un % del precio. Es la
perdida **por movimiento del precio**: las comisiones y el slippage van
aparte, y el resultado muestra la perdida real de cada operacion
(`RoundTrip.net_return_on_margin`, con comisiones, slippage y funding
adentro). Como se traduce a precio esta en D28. **El stop es configurable por
estrategia.**

**Regla de distancia a liquidacion** (decidida por Santi; el tope, en su forma
del 2026-10-11, confirmado el 2026-10-12):

1. Con apalancamiento mayor que 1, **el stop es obligatorio**.
2. **El stop no puede perder mas de 30% de lo puesto en la posicion**, con
   cualquier apalancamiento mayor que 1. **El tope es fijo**: no es un
   parametro. Por debajo de el, el % es configurable, y el research puede
   probar varios stops y varios apalancamientos, con la grilla declarada antes
   de correr (D27). El 30% reemplaza a "un tercio" como tope escrito: un
   tercio justo no pasaba la formula exacta en ningun caso apalancado con
   specs reales. **Sin apalancamiento no hay tope y el stop es opcional**
   (salvo en la escalera, que siempre lo lleva, D37). Ejemplo de Santi: una
   estrategia que aguanta una caida de 40% es una estrategia a 1x.
3. **Detras queda la formula exacta, como red de seguridad al armar la
   orden:** `distancia del stop x 3 <= distancia a la liquidacion`, con la
   liquidacion de la formula de arriba y el tramo real. Es la regla del
   roadmap (el stop, a un tercio de la distancia a la liquidacion). Con el
   primer tramo de los cinco perpetuos del universo y hasta 10x, el maximo que
   admite va de 33,2% de lo puesto (BTC, 2x, largo) a 31,0% (DOGE, 10x,
   corto): un stop de 30% la pasa siempre ahi, tambien con el redondeo al tick
   en el peor caso (verificado por el `ledger-auditor`). Muerde en lo que el
   tope no ve: un tramo de margen mas alto, un instrumento con otro `mmr`. En
   una escalera se aplica con la escalera llena, y sus estados intermedios
   tienen una condicion propia (D37).

**Donde se aplica y con que nocional** (DR-C14; una version anterior decia
"dos lugares" y tenia tres, uno de ellos con un nocional hipotetico):

| Donde | Que verifica | Con que | Si no pasa |
|---|---|---|---|
| `engine/validate.py`, antes del primer tick | Puntos 1 y 2: con apalancamiento hay un stop, y su % sobre lo puesto es `<= 30%` | Solo la config: no hace falta nocional ni tramo. En una escalera el stop es el suyo (`stop_pct`, que ya esta escrito sobre lo puesto en la operacion completa, D37) y se compara con el tope igual que cualquier otro: **no se verifica prefijo por prefijo** | **La corrida no arranca**, con el motivo |
| `engine/risk.py`, al armar cada orden de entrada | Los tres puntos, con los numeros de esa orden | La cantidad ya cuantizada; el nocional `cantidad x precio del cierre de la decision`; el tramo de ese nocional; el nivel de stop que va a quedar. En una escalera, con la escalera **llena**: la cantidad, el nocional de entrada y el margen de todas sus ordenes, y el tramo de ese nocional total; mas la condicion de los estados intermedios de D37 | **La entrada se saltea** (`LIQUIDATION_DISTANCE`) y queda en el registro. Una escalera se saltea entera: no se manda recortada |

Las dos llaman a `venue/margin.py`, que es el unico lugar que conoce el 30%,
el factor 3 y **la unica condicion "a 1x no se aplica"**
(`margin.stop_rule_applies`): ni el schema ni el riesgo tienen un
`if leverage > 1` propio. A 1x el stop es opcional (el exploratorio 1 corre
cortos sin stop) y el largo no tiene liquidacion.

Con specs neutrales (`mmr = 0`, D24) la formula exacta admite hasta un tercio
justo; el tope de 30% rige igual.

**La regla vale al entrar; el funding la erosiona con el tiempo** (LA-V14).
Cada evento de funding pagado baja el margen y acerca la liquidacion (parrafo
siguiente); el stop no se mueve. Calculado por el auditor para un largo de BTC
con stop de 30% de lo puesto y precio constante:

| L | Tasa cada 8 h | El stop deja de cumplir la formula exacta | La liquidacion queda antes que el stop |
|---|---|---|---|
| 3x | 0,01% | 102 dias | 766 dias |
| 3x | 0,05% | 20 dias | 153 dias |
| 5x | 0,01% | 56 dias | 454 dias |
| 5x | 0,05% | 11 dias | 91 dias |

No se corrige: la mecanica aguanta (la regla 2 de D7 dispara lo que el barrido
alcanza primero), y mover el stop por el funding seria una decision que nadie
pidio. **Se declara y se cuenta** en cada resultado: `stop_rule_eroded` son
las posiciones que dejaron de cumplir la formula exacta mientras estaban
abiertas, y `liq_before_stop` las veces que una liquidacion recalculada quedo
entre el precio y el stop vigente. Es dato para lo que Santi decida sobre
agregar margen (seccion 9), y encaja con el uso que preve (D27: operaciones de
dias, no de meses).

**El funding pagado sale del margen aislado, y la liquidacion se recalcula**
(LA-B3). Cada evento de funding que la posicion paga baja `M` en ese monto y
el venue recalcula `LP` con el margen nuevo; el funding cobrado va al saldo
libre y no toca el margen. Es lo que el diseño cree que hace Binance
**[VERIFICAR]** y es conservador en los dos sentidos (una tenencia larga que
paga funding acerca su liquidacion; una que cobra no la aleja). Con esto el
saldo de la billetera USD-M nunca queda por debajo de la suma de los margenes
bloqueados, y eso es una invariante del libro (I3, seccion 4.2). Ejemplo
calculado: 0,149 BTC a 60.000 a 3x, `LP` inicial 40.160,7; despues de trece
eventos de 0,01% pagados (11,62 USDT), `LP` 40.239,0. Si al recalcular, el
`LP` nuevo queda del otro lado del ultimo precio que el recorrido ya visito,
la posicion se liquida en el punto siguiente del recorrido, como un nivel
saltado (regla 1 de D7).

**Cuando el funding pagado supera el margen que queda** (LA-B6a; decidido por
Santi el 2026-10-11, con el punto 3 confirmado el 2026-10-12, y declarado como
aproximacion). Una posicion en ganancia
no se liquida por precio aunque su margen se achique, asi que el funding puede
comerse el margen entero. Ejemplo ejecutado: largo 5x de 0,03 BTC a 60.000,
margen 360, precio en 120.000, tasa 0,05% cada 8 h (1,80 por evento). Despues
de 197 eventos el margen es 5,40 y la liquidacion 60.060,3, ya **por encima
de la entrada**; en el evento 200 el margen llega a cero. Con 0,01% pasa en el
evento 1.000 (dia 333). Regla:

1. Lo que el margen alcanza a pagar sale del margen, que **nunca baja de
   cero** (I3 prohibe un margen negativo y ese chequeo no se saca: es el que
   sostiene esta regla).
2. **El excedente sale de la caja libre del sleeve en esa billetera.** El
   evento informa las dos partes: `margin_delta` es lo que salio del margen y
   `wallet_flow` el pago entero, con `wallet_flow <= margin_delta <= 0`.
3. **Si la caja libre del sleeve tampoco alcanza, la posicion se liquida** en
   ese instante. El funding de ese evento no se cobra aparte: la liquidacion
   se lleva lo que quedaba del margen, como cualquier otra (abajo). El saldo
   nunca queda negativo.

El venue simulado sabe cuanta caja libre tiene el sleeve dueño de cada
posicion porque lleva su caja **por bolsillo** (D35). En el ejemplo, con 10
USDT de caja libre en el sleeve, los eventos 201 a 205 salen de la caja y la
posicion se liquida en el 206 (calculado).

Es una aproximacion y esta sin verificar **[VERIFICAR]**. Lo unico visto en la
ayuda de Binance (2026-10-11) es que si no hay margen suficiente para cubrir
el funding "puede resultar en una liquidacion", y que el margen que cuenta
para liquidar incluye el PnL no realizado. Por esa segunda frase, es probable
que Binance **no** liquide una posicion con mucha ganancia sin realizar; el
punto 3 si, y con eso **esa ganancia sin realizar se pierde**. Es
deliberadamente pesimista. Pide que una posicion haya pagado en funding todo
su margen y que su sleeve no tenga caja libre (en el ejemplo, 67 dias a cinco
veces la tasa tipica), y se cuenta en el resultado (`funding_liquidations`).
**Santi lo confirmo el 2026-10-12: es una liquidacion comun, y la ganancia sin
realizar se pierde.** La alternativa descartada era cerrar la posicion a
mercado en ese instante, realizar su resultado y pagar el funding con eso.

**Que pasa al liquidar.** La posicion cierra al `LP` y **se pierde el margen
aislado entero** (lo que quedaba despues del funding). El venue informa el PnL
realizado al `LP`, `realized_pnl = s x (quote_qty - nocional de entrada)`, y
aparte el **cargo de liquidacion**, que se define como **el resto del
margen**: `liquidation_fee = margen + realized_pnl`, de modo que
`realized_pnl - liquidation_fee == -margen`. `mmr x Q x LP - cum` es solo su
valor aproximado: difiere por el redondeo de `LP` al tick (23,9890 contra
23,9824 en el ejemplo del auditor, LA-V21). El cargo no es negativo porque
`LP` se redondea hacia el lado favorable a la posicion. **El PnL realizado de
una liquidacion puede ser positivo**: cuando el funding ya se comio el margen,
la liquidacion queda del otro lado de la entrada (en el ejemplo de arriba, con
margen 5,40: PnL +1,809 y cargo 7,209; con margen cero: PnL +7,23 y cargo
7,23). Ningun chequeo de signo sobre ese campo. El libro lleva el cargo en su
propia cuenta, `liquidation_fees`, **no dentro de las comisiones** (LA-V11),
para que el reporte no las infle. Es el comportamiento que el roadmap describe
("se pierde el margen entero en vez de la perdida planificada"), vale tambien
con salto, y es conservador frente a la comision real de liquidacion
**[VERIFICAR]**.

**Una salida a mercado nunca pierde mas que el margen** (LA-B6b). En cada
apertura, antes de llenar las ordenes de mercado de un instrumento, el venue
mira si esa apertura ya paso la liquidacion de la posicion que existe. Si
paso, **liquida primero**, y las ordenes de mercado que reducian esa posicion
vencen sin llenar (`EXPIRED`, motivo `POSITION_GONE`); en una vuelta de lado,
la entrada del lado nuevo llena igual. Sin esto, una salida por señal que
llenaba en una apertura que habia saltado la liquidacion despues de un hueco
perdia mas que el margen aislado (ejecutado por el auditor: 3x, 0,149 BTC a
60.000, liquidacion en 40.160,7, apertura a 39.000: 149 USDT mas que el
margen, sin que ninguna invariante saltara si la cuenta tenia mas caja).

La regla general, de la que ese es un caso: **ningun fill que reduce una
posicion apalancada llena mas alla de su liquidacion vigente.** Si el precio
al que llenaria (una apertura, o el nivel de un stop con el empeoramiento del
modo pesimista de D4.1) cruza `LP`, lo que ocurre es la liquidacion. Con eso
un fill que reduce nunca pierde mas que el margen que libera, que es una de
las cotas que el libro verifica (4.2) y una propiedad del venue con test
(LA-T12).

Simplificacion declarada: no se modela agregar ni quitar margen a una posicion
abierta (seccion 9).

### D9. Una moneda en una billetera tiene un solo dueño

Una cuenta de Binance en modo one-way tiene **una** posicion neta por simbolo
de futuros y **un** saldo por activo en spot. Dos estrategias sobre lo mismo
en la misma billetera se netearian en el exchange y el libro no podria
atribuir fills ni liquidaciones. Regla, **aprobada por Santi el 2026-10-09
como invariante nueva de `CLAUDE.md`** (texto en la seccion 12.2): en spot,
cada moneda la opera una sola estrategia; en futuros, cada moneda la opera una
sola estrategia; la misma moneda si puede estar en spot con una estrategia y
en futuros con otra, porque son billeteras distintas.

En el motor: cada `(market, symbol)` lo opera a lo sumo una estrategia por
corrida, y ademas cada `(market, activo base)` (BTCUSDT y BTCUSDC comparten
el BTC de su billetera). El `RunSpec` lo valida al cargar y el libro lo
vuelve a exigir en cada fill (seccion 4.2). Una estrategia `both` usa una sola
posicion que se da vuelta. Si el research quiere dos estrategias sobre el
perpetuo de BTC, son dos corridas (o, en vivo, dos subcuentas: fuera de
alcance). El activo con el que se pagan comisiones (BNB) tiene como dueño a la
cuenta, no a una estrategia (D11): ninguna estrategia lo opera en esa
billetera.

De D9 depende ademas que el venue simulado pueda saber de que sleeve es cada
instrumento sin que las ordenes lo digan (D35): un instrumento, un dueño, un
sleeve.

### D10. Sleeves: caja propia, y un sleeve no le presta a otro (F4.4, F4.6)

**Decidido por Santi el 2026-10-09:** un sleeve no le presta a otro. El tamaño
de cada posicion deja lugar para comisiones y funding (DM4, D8), y si igual un
sleeve quedara en negativo la corrida se corta con error. Nunca un clamp.

Un sleeve no es una billetera del exchange: es contabilidad propia. Para que
"el equity del sleeve" y "el sleeve en negativo" signifiquen algo (LA-B5), el
libro lleva **la caja de cada sleeve**: cada saldo `(market, asset)` esta
partido en `sleeve_balances[(sleeve, market, asset)]`, con dos invariantes:
la suma de los sleeves es el saldo (I5) y ninguna parte es negativa (I3). Cada
evento lleva `sleeve` y mueve la parte de ese sleeve. La identidad de PnL (I2)
se asierta por sleeve y en total, y ya no es tautologica por sleeve: tiene un
lado derecho propio.

- **Reparto de un aporte, un solo orden** (LA-V25; antes D10 repartia primero
  por sleeve y D15 primero por billetera, y cambiaba quien recibia el resto):
  **primero por sleeve, despues por billetera dentro de cada sleeve.** Por
  sleeve, con los pesos del `RunSpec`; el primer sleeve en orden alfabetico
  recibe el total menos los demas, de modo que la suma es exacta. Dentro de
  cada sleeve, entre **sus** billeteras (`wallets` del sleeve); la primera en
  el orden `spot`, `usdm_perp` recibe la parte del sleeve menos las demas. El
  reparto se calcula **una sola vez**, al armar el calendario de aportes
  (`engine/cash.py`), y el calendario lleva las partes ya calculadas (D15).
- **Cada sleeve dice a que billeteras va su plata** (LA-V16). El reparto por
  billetera es del sleeve, no de la cuenta:
  `sleeves: {conservador: {weight: "0.75", wallets: {spot: "1"}}, agresivo:
  {weight: "0.25", wallets: {usdm_perp: "1"}}}`. Con el reparto a nivel
  cuenta, un sleeve que solo opera spot recibia parte de su aporte en la
  billetera de futuros, donde no puede usarlo (ejecutado por el auditor:
  75/25 y 75/25, aporte de 1.000: 187,50 ociosos), y el motor no transfiere.
  Ademas el `RunSpec` **rechaza al cargar** un sleeve que recibe caja en una
  billetera donde ninguna estrategia suya opera, y uno que tiene estrategias
  en una billetera a la que no manda nada.
- Una transferencia entre billeteras (`Transfer`) es **dentro de un sleeve**.
- El tope del bloque cripto (F4.6) se calcula **sobre la cuenta entera**, no
  por sleeve.
- Sin `sleeves`, hay uno solo, `default` (el caso del research, que no tiene
  sleeves en esta etapa), y hay que decir sus billeteras igual. Existe ademas
  un sleeve reservado, `cuenta`, dueño de la tenencia del activo de comisiones
  (D11); en backtest esta vacio. El nombre es una constante en un solo lugar
  (`domain.account.ACCOUNT_SLEEVE`) y el `RunSpec` rechaza un sleeve de
  usuario que se llame asi.

### D11. Activo de la comision, y la comision en un tercer activo (F3.6)

**La comision se lee del fill, con su activo** (F3.6). Tres casos, tres
asientos distintos (seccion 4.2):

- **En la moneda de la cuenta.** USD-M siempre (el activo de margen, USDT), y
  spot en una venta, o con `fee_asset: quote`.
- **En el activo base del fill.** Binance spot cobra la comision en el
  **activo que se recibe** (comprar BTC cobra en BTC) si no se paga con BNB
  **[VERIFICAR]**. Es `fee_asset: received` y deja polvo: despues de comprar,
  la cantidad de BTC no es multiplo del paso y no se puede vender entera. El
  libro lo modela: la cantidad de la posicion spot es el **saldo neto** del
  activo (LA-B1), y el polvo queda valuado en el equity y cuenta en el tope de
  exposicion.
- **En un tercer activo (BNB).** `[VERIFICAR]` ya visto en la documentacion:
  el ejemplo de `myTrades` trae `commissionAsset: BNB`.

**Decidido por Santi el 2026-10-09 (D13):** en backtest el descuento por BNB
se **aproxima** (el venue simulado cobra la tasa con descuento en la moneda de
la cuenta y nunca emite una comision en BNB); en vivo sera **fiel**, y para
que la Fase 5 no toque el libro, **el libro sabe asentar desde esta fase una
comision en un tercer activo y la tenencia de ese activo a nivel cuenta**, con
sus invariantes, sus tests y su lugar en el generador de property tests.

El asiento (cierra el punto de LA-B5): la cuenta tiene una **tenencia**
(`holdings[(market, asset)]`: cantidad y costo base en la moneda de la cuenta)
cuyo dueño es el sleeve reservado `cuenta`. Entra por un deposito del activo
(con su valor en la moneda de la cuenta, `valued_quote`, que pasa a ser su
costo) o por una compra asentada a nombre de la cuenta. Una comision de monto
`a` en ese activo:

1. baja el saldo del activo y la cantidad de la tenencia en `a`;
2. baja el costo base de la tenencia en `B`, la parte proporcional
   (`Rule.SPLIT`; si se consume toda, todo el costo): la comision vale **a su
   costo**, no a un precio de mercado que el libro no tiene;
3. suma `B` a las comisiones del sleeve **del fill**, y le cobra `B` en la
   moneda de la cuenta a ese sleeve a favor del sleeve `cuenta` (un movimiento
   entre partes del mismo saldo: la billetera no cambia).

Asi la estrategia que opero carga con su comision, la identidad de PnL cierra
por sleeve y en total, y no hace falta un precio de BNB.

Lo que el auditor pidio escribir para que "la Fase 5 no toca el libro" sea
cierto en lo que se puede (LA-V17):

- **La compra a nombre de la cuenta** es un `Fill` de compra con sleeve
  `cuenta`: va a `holdings`, no a `positions` (asiento en 4.2). Lo paga la
  caja del sleeve `cuenta`.
- **Como se valua una tenencia:** `Book.mark` la valua **a su costo base**.
  El libro no recibe un precio para un activo que ninguna estrategia opera, y
  es coherente con cobrar la comision a costo.
- **Un deposito del activo emite cuotas**, por su `valued_quote`, como
  cualquier deposito (D15).
- **Una comision con la tenencia en cero, o mayor que la tenencia**, es
  `LedgerError` explicito, no una division por cero en el reparto ni una
  violacion de I3 despues de aplicar.
- **Una `Commission` cuyo sleeve no es el de su `Fill`** se rechaza.
- **Vender o retirar una tenencia no tiene asiento en esta fase**: el libro lo
  rechaza (`LedgerError`). Son asientos nuevos de la Fase 6, junto con quien
  repone el BNB (seccion 9). "La Fase 5 no toca el libro" vale para los
  asientos que existen: no se modifican; esos dos se suman.
- **Se declara:** la comision vale a costo. Con BNB comprado a 700 y el
  mercado a 500, el sleeve carga 40% mas de lo que el sizer reservo
  (ejecutado por el auditor); lo absorbe el colchon de entrada, que no esta
  pensado para eso. En backtest no ocurre (el venue simulado nunca cobra en
  BNB); queda como dato para la Fase 6.

Si la tenencia no alcanza, Binance cobra en el activo de siempre y el fill lo
dice: el libro asienta lo que diga el fill. Quien repone el BNB en vivo es de
la Fase 6 (seccion 9).

**El valor de una comision no viaja en el evento** (matiz ii del
`ledger-auditor`, aceptado): lo deriva el libro del propio diario, con la
regla de 4.2. Por eso **la regla de valuacion es parte del formato del
diario**: si cambiara, el replay de un diario viejo daria otros totales.
`ledger/events.py` lleva `VALUATION_RULES_VERSION = 1`, y la Fase 5 la guarda
con cada diario persistido.

La reproduccion del exploratorio usa `fee_asset: quote` (su costo era una
fraccion del nocional, en la moneda de la cuenta).

### D12. Valuacion y signo del funding (F3.7, F4.9)

Flujo de un evento = `-s x Q x P_ref x tasa`, en USDT: negativo si la posicion
paga (largo con tasa positiva), positivo si cobra. La magnitud se redondea con
la tabla de DM1 (pagado hacia arriba, cobrado hacia abajo) y despues se le
pone el signo.

**Una sola convencion de signo (LA-V6):** en el evento del venue y en el del
libro el campo se llama `wallet_flow` y es **el flujo de la billetera con
signo** (negativo = salio plata). El acumulado del libro se llama
`funding_paid` y suma `-wallet_flow` (positivo = se pago). Dos nombres para
dos cosas; ningun campo llamado `amount` o `funding` a secas.

`P_ref` sale de un catalogo (`FundingPricing`, con su mapa nombre → clase
`FUNDING_PRICINGS`, DR-V14):

- `candle_open` (por defecto): la apertura de la vela **base** que contiene el
  evento. Es la convencion de M8 y la que reproduce el exploratorio.
- `mark_price`: el `mark_price` del evento, que el store guarda cuando la API
  lo trae. Un evento sin `mark_price` con esta politica es **error**, no un
  respaldo silencioso a la apertura. Que cobertura tiene `mark_price` en el
  store **[VERIFICAR]** con la base de Santi.

### D13. Costos por escenario, con la tabla real de la cuenta (cierra la decision abierta de `CLAUDE.md`: tabla de fees vigente y escenario sin promo)

**Decidida por Santi el 2026-10-09.** El motor no fija comisiones: lee
**escenarios versionados** en `config/venue/costs.yaml`. Cada escenario da,
por mercado, maker, taker, activo de la comision (`fee_asset`), slippage de
las ordenes de mercado y si paga funding, y lleva fecha, fuente y lo que
aproxima.

**Tabla real** (capturas de la cuenta de Santi del 2026-10-09; cuenta
estandar, usuario regular / VIP 0, paga comisiones con BNB; las capturas
quedan fuera de git porque muestran saldos). En % del nocional, maker / taker:

| Mercado y par | Sin BNB | Con BNB (lo que paga hoy) |
|---|---|---|
| Spot, pares contra USDT | 0,1000 / 0,1000 | 0,0750 / 0,0750 (25% menos) |
| Spot, pares contra USDC | 0,1000 / 0,0950 | 0,0750 / 0,07125 |
| Spot, BTC/FDUSD (promo) | 0 / 0,1000 | 0 / 0,0750 |
| Spot, FDUSD/USDT (promo) | 0 / 0 | 0 / 0 |
| USD-M, margen USDT | 0,0200 / 0,0500 | 0,0180 / 0,0450 (10% menos) |
| USD-M, margen USDC (promo; lista tachada 0,02 / 0,05) | 0 / 0,0400 | 0 / 0,0360 |

(En los pares contra USDC la captura dice "maker estandar"; se toma el maker
de los pares comunes. En BTC/FDUSD, "taker estandar", idem. Confirmado por
Santi el 2026-10-11: "estandar" es la tasa de los pares comunes.)

Lo que se decidio y como queda:

- **Moneda de la cuenta: USDT.** Una sola moneda de cuenta por corrida: el
  `RunSpec` declara `account.quote` y **rechaza al cargar** cualquier
  instrumento cuyo activo quote sea otro (cierra el punto de LA-B5 sobre varias
  monedas quote: la identidad de PnL se escribe en una moneda). Las corridas
  de validacion cruzada sobre series en USD, JPY o EUR son corridas aparte,
  cada una con su moneda (D24).
- **Excepcion por par.** El valor de un escenario es por mercado, y admite una
  excepcion por `(mercado, simbolo)` para la comision **y para el slippage**
  (un slippage propio de PAXG entra por ahi). Una excepcion sobre un
  instrumento que no esta en el `SpecBook` de la corrida es error al armar la
  corrida, no una fila muerta.
- **Escenarios del YAML:** los dos del pre-registro del exploratorio que ya
  estaban (`exploratorio`: 10 bps de comision + 5 de slippage por lado, en
  todo; `sensibilidad`: el doble), `reproduccion` (6.3) y dos nuevos con la
  tabla real: `binance_2026_10_bnb` y `binance_2026_10_sin_bnb`, con fecha y
  fuente. El slippage de los dos nuevos es **5 puntos basicos (0,05%)**, el
  del exploratorio 1 (decidido por Santi el 2026-10-11): la tabla de Santi
  trae comisiones, no slippage. El de PAXG se afina en el research, y entra
  por la excepcion por par.
- **BNB en backtest: aproximado.** En `binance_2026_10_bnb` el venue simulado
  cobra la tasa con descuento **en la moneda de la cuenta** (`fee_asset:
  quote`) y no modela la tenencia de BNB ni su precio. Cada resultado lo
  declara (`RunResult.declarations`). `binance_2026_10_sin_bnb` es fiel a lo
  que hace Binance sin BNB: en spot, comision en el activo recibido
  (`fee_asset: received`, con su polvo, D11).
- **BNB en vivo: fiel.** El libro asienta desde esta fase la comision en un
  tercer activo y la tenencia de ese activo a nivel cuenta (D11, seccion 4.2),
  aunque el venue simulado no la emita. Quien repone el BNB en vivo es de la
  Fase 6.
- **Que stablecoin conviene** no es una decision del motor: es research
  (Fase 3), y pesa mas el spread y la liquidez de cada par que la diferencia
  de comision. El store solo tiene pares contra USDT, mas PAXGUSDC por F1.11.
  Las filas de la tabla sobre FDUSD y sobre margen USDC quedan aca como dato y
  no entran al YAML: no hay instrumentos del universo que las usen.

Lo que la tabla no cubre y se declara: los niveles VIP, las pestañas "Promo
USDT" y "Promo de USDC" de spot (no estaban en las capturas), la promo de los
perpetuos de TradFi (fuera del universo) y que las comisiones del pasado
fueron otras: cada escenario se aplica a toda la historia.

### D14. Fin de datos

El reloj historico marca la ultima vela (`Tick.is_last`). Una estrategia que
liquida al final pide cerrar todo y el venue simulado llena esas ordenes de
mercado **al ultimo cierre**, porque no hay apertura siguiente; el round trip
queda con motivo `end`. Por defecto liquidan las de señales (como el `end` de
M2) y no las carteras (como `rebalanced_portfolio`, que no se liquida: el
equity final es la valuacion al ultimo cierre); `RunSpec.liquidate_at_end`
(`true`, `false` o ausente) lo pisa para todas. En vivo no hay ultima vela:
**`WallClock` nunca emite `is_last`**, y esa es la condicion con la que el
`design-reviewer` acepto la marca (es una rama por modo disfrazada, muerta en
vivo; las alternativas duplican orquestacion en la composicion, que es peor).
Que el predeterminado dependa del tipo de estrategia es **una decision de este
diseño, no una pregunta para Santi**: cada tipo hace lo que hace su
referencia (las de señales cierran todo, como el motor semilla; las carteras
quedan valuadas, como el benchmark), y sin eso ni la reproduccion de 6.3 ni
la comparacion de 6.4 se podrian escribir con el predeterminado. Queda
declarado en cada resultado (`declarations`), y la corrida lo puede pisar. El
loop se entera de esos fills en el `poll` de cierre de la corrida (D7).

### D15. Aportes y valor cuota (FM.5)

Un aporte es un **deposito, como el capital inicial** (Santi, 2026-10-09): el
mismo evento del libro, la misma cuenta `deposits_net`.

La cuenta emite **cuotas**: el capital inicial compra cuotas a valor 1; cada
aporte compra cuotas al valor cuota del instante del aporte. El valor cuota es
`equity / cuotas` en cada vela; retorno, CAGR, drawdown y Sharpe se miden
sobre el valor cuota, no sobre el saldo.

- **El capital inicial entra antes del primer tick.** Es el primer movimiento
  del calendario de aportes, con hora en la apertura de la primera vela de la
  ventana (`trade_start`); el loop lo asienta al arrancar, a **valor cuota
  1**, antes de la primera valuacion. Asi la primera fila de la serie vale lo
  que el motor semilla llama capital inicial, y nunca se divide por cero
  cuotas.
- **Primero se valua, despues se aplica el aporte (LA-V2).** En el cierre `T`
  el loop aplica los eventos anteriores a los aportes, valua la cuenta
  (equity `E`, cuotas `U`, valor cuota `E / U`: esa es la fila `T` de la
  serie), y recien entonces aplica los aportes de `T` y emite cuotas a ese
  valor. Asentar el deposito antes de valuar infla el valor cuota para
  siempre (con 1.000 de equity, 1.000 cuotas y un aporte de 100: 1,1 en vez
  de 1).
- **Tolerancia y direccion (LA-V2, LA-V22).** Las cuotas no son dinero y se
  cuantizan a 1e-18. `cuotas nuevas = aporte x U / E`, redondeado **hacia
  abajo**; `cuotas rescatadas = retiro x U / E`, redondeado **hacia arriba**.
  Con eso ni un aporte ni un retiro bajan el valor cuota, y un aporte lo sube
  a lo sumo `valor_cuota^2 x 1e-18 / (E + aporte)` (calculado: una diferencia
  de 1,04e-21 contra una cota de 1,17e-21). El test exige `0 <= valor despues
  - valor antes <= esa cota`, no igualdad.
- **Las cuotas viajan en el evento (LA-V22).** `Deposit` y `Withdrawal` llevan
  `units`, las cuotas emitidas o rescatadas, y el libro las acumula. Los
  eventos son definitivos (restriccion 3) y sin ese campo las cuotas no
  salian del diario: un reinicio reconstruia el libro pero no cuantas cuotas
  habia. La serie de valor cuota por vela no es estado del libro (depende de
  precios): la lleva el loop.
- **A que billetera va.** Cada sleeve reparte su parte entre sus billeteras
  (D10). El calendario de aportes (`CashSchedule`) trae, para cada aporte, el
  total por billetera y las partes por sleeve ya calculadas; el venue informa
  un movimiento por billetera y el loop lo asienta como un `Deposit` por
  sleeve, con las partes del calendario, todos en una sola alta atomica
  (LA-V7). El motor no mueve plata entre billeteras por su cuenta (seccion 9).
- **Un aporte siempre cae en un cierre de vela base (LA-V23).** Si la fecha
  programada no coincide con un cierre (o cae en un hueco), el calendario lo
  lleva **al primer cierre de vela base posterior**, y guarda la fecha
  nominal para el registro. Antes el venue lo acreditaba en su instante y el
  libro lo asentaba despues de todos los fills del tick: los dos diarios
  quedaban en distinto orden.
- **Retiros:** el mismo camino con signo contrario; rescatan cuotas al valor
  cuota del instante. Un retiro mayor que la caja libre del sleeve es error.
  Un retiro que rescata **todas** las cuotas deja el valor cuota sin definir:
  la corrida termina ahi (`LoopOutcome.emptied_at`), como resultado y no como
  error.

### D16. Los numeros de dinero de la config entran como `Decimal` sin pasar por `float` dos veces

PyYAML lee `0.05` como `float`. Todo campo de la config que termina en dinero o
en una fraccion de dinero (pesos, porcentajes de stop y de take profit,
comisiones, aportes, capital) se declara `Decimal` en el schema con un
validador `before` que acepta `str` (preferido), `int` y `float`, y convierte el
`float` por `repr` (`Decimal(repr(0.05)) == Decimal("0.05")`, el decimal mas
corto que vuelve al mismo `float`). Nunca `Decimal(0.05)`. Los campos de
indicadores (periodos, umbrales de RSI) siguen como hoy. `from_config_number`
es la **unica** puerta por la que un `float` puede volverse dinero, y solo se
usa en `sr_aurum.config` (LA-V4: lo verifica el escaneo).

### D17. `clientOrderId` deterministico desde ahora (F2.2 en la firma)

F2.2 se difiere (no hay reintentos sin red), pero la interfaz ya lo lleva y el
motor lo construye: `build_client_order_id(account, strategy_id, instrument,
decision_ms, intent, leg, complement)` es un hash estable truncado a un
prefijo y 32 caracteres en el alfabeto que acepta Binance (hasta 36
caracteres, `^[\.A-Z\:/a-z0-9_-]{1,36}$`, visto en la documentacion de USD-M).
La misma decision da el mismo identificador; dos decisiones distintas,
distintos. Una lista de ordenes (D29) tiene su propio identificador, armado
igual. Las ordenes de una misma decision (las patas de una lista, los
escalones de una escalera) se distinguen por `leg`. Como el tick tiene una
sola pasada (D7), una estrategia decide a lo sumo una vez por instante: un
reintento (la compra de un rebalanceo, D34) sale en otro tick y lleva otro
`decision_ms`. El venue simulado rechaza un identificador repetido como lo
haria el exchange: la Fase 4 hereda un test de idempotencia ya escrito.

### D18. Salidas: un disparador y una reaccion (FM.1, F4.7, F4.13)

**Decidida por Santi el 2026-10-10 y confirmada el 2026-10-11** (la reaccion
C queda como esta; B y C se manejan al cierre de la vela base). Una salida
tiene un **disparador** (el precio toca el take profit; o aparece la señal de
salida con la posicion en ganancia) y una **reaccion**. Mas el stop y la señal
sola, que ya estaban. Ejemplo de la tabla: largo en 100 a 1x, take profit en
103.

| Disparador | Reaccion | Que hace | En el YAML |
|---|---|---|---|
| Toca el take profit | **A. Vende** | Sale en 103: limite maker en reposo | `take_profit`, `mode: exit` |
| Toca el take profit | **B. Piso fijo** | El stop pasa a 103 y sigue esperando la señal | `take_profit`, `mode: lock_stop` |
| Toca cada escalon | **C. Piso por escalones** | Toca 103: stop en la entrada. Toca 106: stop en 103. Toca 109: stop en 106. El stop va siempre un escalon atras | `take_profit`, `mode: step_stop`, `levels` |
| Toca el take profit | **D. Piso que sigue al precio** | Se activa un trailing: el stop va un X% debajo del maximo. Es el trailing nativo de Binance, en reposo en el exchange | `take_profit`, `mode: trailing`, `pct` (la activacion), `trail_pct` (la distancia) |
| Señal de salida, con ganancia | **Trinquete** | Stop debajo del cierre de la vela de la señal; con la señal prendida, sube en cada vela; nunca baja | `signal`, `on_profit` |
| Señal de salida, sin `on_profit` o sin ganancia | Vende | A mercado, en la apertura siguiente | `signal` |
| El precio toca el stop | Vende | Stop-market en reposo | `stop` |

Cada una con su espejo en corto (toda la aritmetica se escribe sobre el signo
del lado). "Lo primero que llegue" es tener varias en la lista. **A y D no se
combinan** (confirmado por Santi).

**Que esta en reposo y que espera el cierre.** A, D y el stop son ordenes en
reposo en el exchange: se ejecutan aunque el proceso se muera, y en backtest
se resuelven dentro de la vela (D7). B, C y el trinquete **mueven** un stop, y
mover es una decision: se toma al cierre de una vela base, con esa vela ya
cerrada, y rige desde la vela siguiente. La decision vive en el catalogo de
salidas (`engine/exits.py`), nunca en el venue: en vivo el venue es Binance y
no sabe de escalones. Un **segundo reloj del motor** (revisar B y C cada
minuto, igual en backtest y en vivo) queda fuera de alcance, a evaluar si el
research muestra que la demora de hasta una vela base pesa (seccion 9).

Reglas comunes a todo lo que mueve un stop:

1. **"Toca"** un nivel = el extremo favorable de la ultima vela base cerrada
   llega al nivel, tal cual (sin la penetracion del modo pesimista, que es del
   venue simulado y en vivo no existe).
2. **Un stop solo se mueve hacia el lado que protege.** Si dos piezas piden
   stop, rige el mas cercano al precio.
3. **Mover es reemplazar** la lista de proteccion entera
   (`replace_order_list`, D29), con identificadores nuevos (los de la decision
   que la mueve, D17). El catalogo de salidas da el nivel por movido **solo
   cuando el venue confirma el reemplazo**; que pasa si no lo confirma esta en
   D33.
4. **Un stop que dispararia al instante no se manda.** Si el nivel nuevo no
   queda del lado protector del ultimo cierre (para un largo, estrictamente
   por debajo), la salida **vende a mercado en la apertura siguiente**, con
   motivo propio (`floor_miss`). Santi lo decidio para B (la vela toca 103 y
   cierra en 102: Binance rechaza con `-2021`, "Order would immediately
   trigger", un stop en 103) y lo confirmo para C. La condicion esta escrita
   **una sola vez**, `venue.base.would_trigger_immediately`, y la usan el
   catalogo de salidas y la validacion del venue (DR-V11): escrita dos veces,
   si las dos difirieran en el borde (estricto o no) un stop pasaria la
   decision y lo rechazaria el venue.

Detalle de cada reaccion:

- **A, `exit`.** Limite maker en reposo en el nivel, desde la vela de entrada.
  Si el stop y el take profit caen en la misma vela de resolucion gana el
  stop (D7). El nivel es relativo al **precio medio de entrada**: si el precio
  medio cambia despues de colocada la orden (un escalon de la escalera que
  llena, un complemento), al cierre de esa vela base el catalogo **recoloca**
  el limite en el nivel nuevo (accion `MoveFavorable`, que tambien es un
  reemplazo de la lista; DR-C5). Mientras tanto queda el viejo. Si el nivel
  nuevo ya no queda del lado favorable del ultimo cierre (el precio ya lo
  paso), no se manda un limite que llenaria al instante: **vende a mercado en
  la apertura siguiente**, con motivo `tp_miss` (la misma idea que
  `floor_miss`).
- **B, `lock_stop`.** Cuando una vela base toca el nivel, al cierre de esa
  vela el stop pasa **al nivel del take profit** (regla 4 si cerro del otro
  lado). Despues espera la señal de salida o que el precio vuelva al piso.
- **C, `step_stop`.** `levels` es una lista creciente de niveles de take
  profit. Al tocar el nivel `k`, el stop pasa al nivel `k - 1`; el nivel 0 es
  el precio medio de entrada: **el primer escalon lleva el stop a la
  entrada**. Si una vela toca varios, el stop va un escalon atras del mas alto
  tocado. **El ultimo escalon no vende**: para vender en un nivel se agrega un
  `take_profit` `exit` mas arriba. Si la vela toca un escalon y cierra del
  otro lado del stop que corresponderia, vende a mercado (`floor_miss`), igual
  que B. Ejemplo que vio Santi: toca 106 y cierra en 102,5; el stop iria a
  103, que quedo por encima del cierre: vende a mercado en la apertura
  siguiente. (La alternativa, bajar al escalon que si queda debajo del
  cierre, se descarto: seria una segunda regla para lo mismo.)
- **D, `trailing`.** Una orden de trailing en reposo, con precio de activacion
  en el nivel del take profit (`pct`, sobre lo puesto, como el de A y B) y
  distancia `trail_pct` (sobre el precio). **Se activa cuando el precio llega
  al nivel del take profit; desde ahi el stop sigue al precio maximo
  alcanzado** (el minimo en el corto), **a su distancia en % del precio**
  (confirmado por Santi el 2026-10-12), y dispara, a mercado, cuando el precio
  retrocede esa distancia desde el maximo. En Binance: en
  USD-M, `TRAILING_STOP_MARKET` con `activationPrice` y `callbackRate` (de
  0,1% a 10%); en spot, `trailingDelta` en puntos basicos sobre `STOP_LOSS` /
  `TAKE_PROFIT` con `stopPrice` como activacion, tambien dentro de un OCO. **La
  distancia se escribe sobre el precio** (D28) y tiene que caer en la grilla y
  en el rango del instrumento (DM2): si no, **la corrida no arranca**; no se
  redondea en silencio. Como ya no se divide por el apalancamiento, un 1% es
  un 1% con cualquier apalancamiento y la grilla deja de chocar por culpa de
  `L`. Exige serie de 1 minuto (D7). En el recorrido de cuatro puntos: la
  activacion y el maximo se actualizan en los puntos favorables, el disparo se
  mira en los adversos, y en el punto de apertura un trailing activo cuyo
  nivel quedo saltado llena en la apertura. Dentro de un minuto, "adverso
  primero" hace que el disparo se mire primero con el maximo viejo y, al
  cierre del minuto, con el nuevo: es la consecuencia de la regla unica de D7,
  y a un minuto la diferencia con cualquier otro orden es menor que el
  slippage del stop.
- **Trinquete, `signal` con `on_profit`.** En cada cierre con la señal de
  salida prendida: si el cierre esta en ganancia respecto del precio medio de
  entrada (antes de comisiones), el candidato es `cierre x (1 - s x
  distancia)`. **El stop resultante tiene que quedar del lado de la ganancia**
  (sobre la entrada en el largo): si no, vende a mercado, como una señal
  comun. Si queda, el stop sube al candidato si es mas protector que el
  vigente. **Sube en cada vela con la señal prendida, nunca baja**; cuando la
  señal se apaga, el stop queda donde esta. Con la señal prendida y la
  posicion sin ganancia, vende a mercado. En el catalogo son dos piezas
  distintas, la señal que vende y la señal con trinquete, no una con un
  parametro que puede faltar (DR-V14).
- **Stop.** Stop-market en reposo desde la vela de entrada. Su % es
  configurable por estrategia. Con apalancamiento es obligatorio y no puede
  perder mas de 30% de lo puesto; sin apalancamiento es opcional y no tiene
  tope (D8). El stop de una escalera no es esta pieza: va escrito en la
  entrada (D37).

Combinaciones que se rechazan. En el schema: mas de una orden en reposo del
lado favorable (`exit` y `trailing` a la vez: en spot stop y take profit solo
coexisten como un OCO de dos patas, D29); `levels` vacio o no creciente. En
`validate_run`, porque dependen del instrumento y de los datos: `trailing` en
un instrumento que se resuelve por vela base; una distancia de trailing fuera
de la grilla o del rango del instrumento.

Motivos de cierre de un round trip (catalogo `REASONS` de
`engine/records.py`): los del motor semilla (`sl`, `tp`, `signal`, `flip`,
`liq`, `end`) mas `floor` (el precio volvio a un piso de B o C), `floor_miss`
(regla 4), `tp_miss` (el take profit recolocado ya estaba pasado), `trail`
(disparo del trailing), `ratchet` (stop del trinquete) y `unprotected` (la
posicion quedo sin proteccion, D33; en backtest no aparece). El stop de una
escalera cierra con `sl`: es un stop loss como cualquier otro (D37).

Las unidades de todos los porcentajes de esta seccion estan en D28.

### D19. Compra spot por monto y entrada en perpetuo con colchon

El sizing se decide al cierre `T` y la orden llena en la apertura siguiente a
otro precio.

- **Spot:** las compras a mercado se mandan **por monto en quote**
  (`quoteOrderQty`, que spot admite en ordenes `MARKET`): la cantidad sale del
  precio del fill, redondeada hacia abajo al paso. El monto es el de la
  formula unica de DM4: `P / (1 + c)`, con `c` la comision **si se cobra en
  quote** y 0 si se cobra en el activo recibido. Una version anterior decia
  "nunca falta saldo" y era falsa con `fee_asset: quote` (LA-V1: con saldo 1.000
  y compra por 1.000, la comision deja el saldo en -0,5998). Con la formula,
  monto mas comision nunca supera `P`: es una propiedad con test (LA-T9), con
  comision en quote y en base.
- **USD-M** no admite monto en quote (su documentacion solo trae `quantity`):
  la cantidad se calcula al cierre con el nocional de DM4 sobre un presupuesto
  reducido por `entry_buffer_bps` (por defecto 50 bps). Si igual falta margen
  en la apertura, el venue rechaza (`INSUFFICIENT_MARGIN`) y queda en el
  registro; no se reintenta (la señal se perdio, como en vivo). El margen que
  cuenta es el del bolsillo del sleeve dueño, no el de la billetera entera
  (D35).

Esto reemplaza la convencion del exploratorio (el trade nuevo entra con el
equity ya salido a la apertura) por la que el vivo puede ejecutar; la
diferencia es de segundo orden y se declara (seccion 6.3).

### D20. Huecos de datos (F1.6, `HUECOS.md`)

El motor no rellena nada. El feed entrega las velas que hay; el reloj salta
las velas base que no existen. Una orden de mercado pendiente llena en la
apertura de la proxima vela base existente, y el fill queda marcado como
posterior a un hueco (en `SimulatedVenue.fill_details()`, no en el evento:
D29). Las ordenes en reposo se resuelven contra la primera vela de
resolucion despues del hueco con la regla de salto de D7 (abre pasado el nivel
→ el stop llena en la apertura, el limite en su nivel). Con resolucion de 1
minuto vale lo mismo para un hueco de minutos **dentro** de una vela base: los
minutos que faltan se saltean y el primero que existe aplica la regla de
salto. Antes de llenar una orden de mercado pendiente en la apertura que
sigue al hueco, el venue mira si esa apertura ya paso la liquidacion de la
posicion que existe, y si paso liquida primero (D8, LA-B6b): es el caso que el
auditor encontro. Los eventos de funding durante el hueco se cobran igual
(existieron).
El tope de participacion de D4.2 suma solo las velas que existen en su
ventana: despues de un hueco el tope es mas chico, que es lo conservador. La
decision de que hacer con un hueco (rechazar, acortar o permitir) sigue siendo
de la estrategia y se toma al cargar (`on_gap` del `RunSpec`, que pasa a
`load_frames_sealed`); el motor solo cuenta fills despues de hueco y trades
que cruzan uno.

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

Objetivo y medicion en la seccion 8.2. Decisiones de arquitectura que lo
sostienen: el recorrido vela a vela es Python puro sobre arreglos `int64`
(comparar un extremo contra un nivel es una comparacion de enteros); las velas
de 1 minuto solo se recorren cuando el rango de la vela base alcanza algun
nivel en reposo (el descenso perezoso de D7); `Decimal` solo aparece en fills,
eventos, valuacion y comparacion contra el venue; ningun objeto de pandas por
trade (lo que hoy es mas del 90% del tiempo del motor semilla). Sin numba ni
GPU en esta fase: el orden del bloque F6 ("Rendimiento") es primero mas
procesos y no recalcular.

### D24. Specs neutrales para la reproduccion

Para comparar contra el motor semilla sin que la cuantizacion real meta ruido,
existe un `SpecBook` **neutral**: tick y paso 1e-8, sin nocional minimo, un
tramo con `mmr = 0`, precision 8 para cualquier activo (incluidos los quote
de la validacion cruzada: USD, JPY, EUR...), sin limites de trailing. Se
construye solo con `neutral_spec_book()`, explicito, y cada resultado anota
que spec book uso. Nunca es un respaldo cuando falta una spec real: una spec
real faltante es error. Con specs neutrales `cantidad x precio` no entra en la
precision del quote (hasta 16 decimales): es el unico caso donde la regla de
redondeo de `quote_qty` de DM1 trabaja, y por eso el costo base y el
realizado se mueven **por `quote_qty`** y no por el producto (LA-B2).

### D25. Comparacion con NautilusTrader: que se tomo y que no

Pedida por Santi (`docs/research/REPOS_EXTERNOS.md`, "Fase 2"). Es lectura de
su documentacion (2026-10-10), no de su codigo: el proyecto es LGPL y no se
copia nada.

Como resuelve ordenes NautilusTrader sobre velas, segun su documentacion:

- Recorre cada vela como cuatro actualizaciones sinteticas, por defecto
  apertura, maximo, minimo y cierre, y empareja ordenes despues de cada una.
- Tiene una opcion (`bar_adaptive_high_low_ordering`) que visita primero el
  extremo mas cercano a la apertura; la describe como una heuristica
  deterministica cuya precision "depende del mercado, el intervalo y la
  fuente".
- Para emparejar elige el tipo de vela mas granular configurado para el
  instrumento, aunque la estrategia reciba velas mas grandes.
- Una orden mandada desde `on_bar`, sin modelo de latencia, se liquida contra
  el cierre de esa misma vela; no tiene un modo nativo de "apertura
  siguiente".
- Reparte el volumen de la vela en partes iguales entre los cuatro puntos.
- Un limite llena al tocar segun una probabilidad (`prob_fill_on_limit`) y el
  slippage es un tick con probabilidad (`prob_slippage`), con semilla.

| | Que hace este diseño | Motivo |
|---|---|---|
| **Se toma:** resolver con la vela mas chica | Las ordenes en reposo se resuelven con la vela de 1 minuto aunque la estrategia mire velas de 1h (D7) | Es el antecedente de la decision de Santi: confina el empate entre stop y take profit a un minuto y hace posible el trailing |
| **Se toma:** recorrer la vela en cuatro puntos | Con orden propio: primero el extremo adverso a la posicion (D7) | Una regla sola para stop, take profit, trailing y liquidacion |
| **No se toma:** el orden por defecto ni la opcion adaptativa | — | El defecto da el take profit antes que el stop en un largo (contra F4.7). La adaptativa es, por su propia documentacion, una heuristica sin precision establecida |
| **No se toma:** llenar contra el cierre de la misma vela una orden mandada al cierre | Llena en la apertura siguiente (F4.3) | Llenar al cierre que decide es el sesgo optimista que F4.3 corrige |
| **No se toma:** llenado de limites y slippage con probabilidad y semilla | Deterministico: toca (optimista) o atraviesa por un margen (pesimista), D4.1 | Dos corridas iguales tienen que dar lo mismo sin depender de una semilla, y F4.10 pide comparar dos modos, no promediar sorteos |
| **No se toma:** repartir el volumen en cuartos entre los puntos | Tope de participacion contra una ventana anterior al fill (D4.2) | El reparto en cuartos no dice nada de la liquidez real, y la ventana anterior es causal |
| **No se toma:** el motor | — | Un segundo motor rompe la invariante 6 |

Sin verificar en su documentacion: como llena un stop cuando la vela abre mas
alla del nivel. Aca llena en la apertura (regla 1 de D7), que es M3 del motor
semilla.

### D26. El libro anota lo que informa el venue y se compara contra el en cada vela (REDISEÑO del `ledger-auditor`; F3.3, F3.4, F3.6)

**Aceptado por Santi el 2026-10-09**, entero. El diseño anterior validaba el
libro contra si mismo: el evento traia cantidad y precio, el libro derivaba los
flujos de dinero, y las dos invariantes leian la misma interpretacion del
mismo evento. Un signo de funding invertido al traducir del venue al libro
cerraba las dos (ejemplo ejecutado por el auditor: 1,788 USDT de diferencia
que nada veia).

| Opcion | Por que no / por que si |
|---|---|
| El libro recalcula los flujos desde cantidad y precio (diseño anterior) | Descartada. Recalcular un flujo en vez de leerlo es lo que F3.6 prohibe para la comision, y en la Fase 5 cada diferencia de redondeo contra Binance seria error de reconciliacion. |
| **El evento trae el flujo que informa el venue, y el libro se compara contra el venue despues de cada vela** | **Elegida.** |

Cinco cambios (las letras son las del reporte):

- **a. Eventos con el flujo.** Cada ejecucion que informa el venue trae, y el
  evento del libro copia: el monto en quote (`quote_qty`), la comision y su
  activo, y en USD-M el PnL realizado (`realized_pnl`) y la variacion de
  margen (`margin_delta`). Es lo que Binance informa por ejecucion (visto en
  su documentacion el 2026-10-09): `myTrades` de spot trae `qty`, `price`,
  `quoteQty`, `commission` y `commissionAsset`; `userTrades` de USD-M trae
  ademas `realizedPnl`. Funding y liquidaciones son eventos propios, no atados
  a una orden. Con eso `invariants.flows(event)` es una **funcion pura del
  evento**: no lee el estado del libro.
- **b. Comparacion libro contra venue despues de cada vela, tolerancia cero.**
  Saldos por `(mercado, activo)` (libre mas bloqueado del lado del venue),
  y cantidad, margen **y nocional de entrada** por posicion (LA-V20: sin el
  nocional, una diferencia ahi aparecia recien en la proxima reduccion). Una
  diferencia corta la corrida con `ReconciliationError`. **Entra al loop como
  una pieza inyectada** (`Reconciler`), sin rama por modo: en backtest es
  `ExactReconciler`; la Fase 5 enchufa ahi la conciliacion contra Binance con
  tolerancia y halt (F3.8, F3.9) **sin tocar el loop** (restriccion 3).

  **Que verifica y que no** (LA-B7; una version anterior decia "no es
  tautologico", y era demasiado fuerte). El venue lleva su cuenta y el libro
  la suya, pero desde el cambio a el libro **copia** los montos que el venue
  informa. La comparacion verifica entonces el **transporte**: que la
  traduccion no cambie un monto ni un signo, que no se pierda ni se repita un
  evento, y que cada evento caiga en la billetera y en la posicion correctas.
  **No verifica el calculo**: si el venue calcula mal un monto y lo informa,
  el libro lo copia y las dos cuentas coinciden. Tampoco ve la atribucion
  entre sleeves, porque la interfaz del venue no conoce sleeves. El calculo
  se controla aparte, con tres cosas: las cotas del libro sobre lo que el
  venue informa (4.2), el oraculo que recalcula desde cantidad y precio sobre
  el diario de cada corrida de test (LA-T13) y las propiedades escritas al
  nivel del venue (LA-T12). La atribucion entre sleeves la cuidan el chequeo
  de dueño de D9 y, en los tests, la comparacion de la caja de cada sleeve
  contra el bolsillo del venue simulado (D35).
- **c. Invariantes con contenido propio** (seccion 4.2, I6): posicion plana
  implica costo base y margen en cero; al cerrar un viaje de USD-M, su
  realizado es la suma con signo de los montos en quote de sus fills (en spot
  esa igualdad es la identidad de PnL restringida al viaje y no agrega nada:
  matiz i del auditor); **el costo unitario solo se mueve como cada asiento
  permite** (un chequeo local por evento, que reemplaza al rango acumulado de
  una version anterior: LA-B8); todo saldo es multiplo de la precision de su
  activo.
- **d. El libro recibe las precisiones por activo.** `AssetSpec` pasa a
  `domain`; `Ledger(journal, assets, ...)` y `Ledger.replay` igual. El libro
  sigue sin importar `venue`.
- **e. Cero ajustes en backtest.** Un `Adjustment` mueve el saldo y su cuenta
  por el mismo monto: cualquier diferencia "cierra". En backtest no existe
  exchange del que divergir, asi que **es error si aparece uno**, con tres
  controles: el `Ledger` de backtest se construye con una politica que
  rechaza el evento; el venue simulado no lo emite; un escaneo verifica que
  `engine` y `venue` no lo construyen. En vivo (Fase 5) cada ajuste referencia
  un hallazgo de conciliacion y se controla la **suma de valores absolutos**
  por activo contra la tolerancia (el neto dejaria que dos errores opuestos se
  cancelen); pasarla es HALT. Esa clausula va en la redaccion de la invariante
  3 (12.2, LA-V18). El asiento de un ajuste **admitido** no esta escrito en
  este diseño: es de la Fase 5 (seccion 9).

Lo que el `ledger-auditor` verifico en su segunda pasada y tampoco se toca:
la estructura de esta decision (eventos con el flujo, `flows` pura, `Tally`
aparte, `Reconciler` inyectado, `ForbidAdjustments` sin valor por defecto,
`append_batch`); la tabla de asientos de 4.2 en lo que su recorrido marco
"cierra"; DM4 (la formula de tamaño; el sizer por riesgo que tambien estaba
ahi salio despues, 13.7) y D19; D15 (valuar antes del aporte, cuotas hacia
abajo); D10 y D32; e I3 con el margen negativo prohibido.

Lo que el `ledger-auditor` verifico en la primera y **no se toca**: diario append-only,
libro como proyeccion, aplicar-verificar-agregar, `InvariantViolation` que
`-O` no borra, invariantes sin interruptor, sin clamp; validacion de `role`
contra el estado; direcciones de la tabla de DM1; formula de D8; D12; el orden
de D7 que reproduce M8; reparto de aportes, conversion por `repr`, precio
entero sin `float`; campos fiscales; el venue simulado no se reinicia.

### D27. Una variante apalancada es operable, y se reporta con su gemela a 1x

**Decidido por Santi (2026-10-09 y 2026-10-10) y confirmado el 2026-10-11.**
Una estrategia es la combinacion de indicadores y parametros; **el
apalancamiento es una variante de esa estrategia**. Una variante apalancada es
operable (Santi la usaria "con cautela") si:

1. cumple la regla de distancia a liquidacion (D8): stop obligatorio, de a lo
   sumo 30% de lo puesto; y
2. se reporta **siempre al lado de la misma regla a 1x**, con el mismo nivel
   de stop en precio.

El % de stop y el apalancamiento son parametros: el research puede probar
varios de cada uno, **con la grilla declarada antes de correr**. El tope de
30% no es un parametro.

**Uso previsto (nota de Santi del 2026-10-11; no cambia el motor).** En la
practica los futuros los usaria en operaciones de intradia o de hasta una
semana, a 1x o 2x. Igual quiere probar en el research estrategias que
mantienen la posicion acompañando la tendencia.

**Lo que el tiempo le hace a una posicion apalancada** (LA-V14). La regla de
distancia vale al entrar; cada funding pagado acerca la liquidacion y el stop
no se mueve (tabla en D8: a 3x y 0,01% cada 8 h, 102 dias hasta que el stop
deja de cumplir la formula exacta). Para las operaciones de dias no pesa; para
las que acompañan la tendencia durante meses, si. Cada resultado lo cuenta
(`stop_rule_eroded`, `liq_before_stop`, `funding_liquidations`), y la gemela a
1x al lado muestra cuanto cambio el resultado.

**La gemela a 1x usa el mismo nivel de stop en precio**: las mismas
operaciones, cambia solo el tamaño. La arma el motor, no el research a mano:

| Opcion | Por que no / por que si |
|---|---|
| Reescalar los round trips de la corrida apalancada | Descartada. Es otra aritmetica de equity, fuera del libro, y no ve lo que cambia con el tamaño (nocional minimo, paso de cantidad, parciales). |
| **Una segunda corrida del motor con la config transformada** | **Elegida.** Cuesta una corrida mas (8.2) y pasa por el mismo libro y las mismas invariantes. |

`engine/twin.py` transforma el `RunSpec` (funcion pura, sin logica de
decision): en cada estrategia con `leverage > 1`, `leverage` pasa a 1 y cada
porcentaje **sobre lo puesto** (D28: el stop, el take profit, los escalones de
ganancia y la activacion del trailing de sus salidas; y de una escalera, la
primera caida y el stop) se reemplaza por su fraccion de precio ya traducida,
con `exits.margin_pct_to_price`, **la misma funcion y el mismo redondeo** que
usa `build_strategy` para la corrida apalancada. A 1x esa funcion devuelve el
numero tal cual, de modo que los niveles son los mismos bit a bit. Los dos
porcentajes que ya estan sobre el precio (la distancia del trailing y la del
trinquete) no se tocan; los pesos y los multiplicadores de una escalera, que
no son porcentajes, tampoco. `sizing.fraction` queda igual: la gemela pone la
misma plata y lleva un nocional `L` veces menor. No hay ningun caso especial.
`engine.backtest.run_pair` corre las dos y compara los round trips por
`(estrategia, instrumento, lado, hora de entrada, hora de salida, motivo)`.
**No siempre son las mismas operaciones**, y la
diferencia se informa en vez de esconderse: una liquidacion, un rechazo por
margen, un nocional minimo o un parcial pueden existir en una y no en la otra.
El resultado trae `same_trades` y la lista de diferencias con su clase.

Toda corrida con alguna estrategia con apalancamiento mayor que 1 lleva la
marca `leverage_axis`, y su `RunResult` referencia a la gemela
(`twin_run_id`). El research no acepta una
variante apalancada sin su gemela: eso es del pre-registro (Fase 3).

### D28. Unidades: todo sobre lo puesto, salvo las dos distancias que siguen al precio

**Decidida por Santi el 2026-10-11 y cerrada el 2026-10-12: es la regla
definitiva.** No tiene excepciones.

**Regla:** todo porcentaje de una estrategia se escribe **sobre lo puesto en
la posicion** (el margen), salvo las dos distancias con las que un stop sigue
al precio, que se escriben **sobre el precio**.

| Se escribe sobre lo puesto | Se escribe sobre el precio |
|---|---|
| Stop loss (`stop`, `pct`) | Distancia del trailing (reaccion D, `trail_pct`) |
| Take profit de las reacciones A y B (`take_profit`, `pct`) | Distancia del trinquete (`ratchet_offset_pct`) |
| Escalones de ganancia de la reaccion C (`levels`) | **Nada mas** |
| Nivel de activacion del trailing (reaccion D, `pct`) | |
| Caidas de la escalera a la baja (`step_pct`, D37) | |
| Stop de la escalera (`stop_pct`, D37) | |

Ejemplo (el de Santi): 1.000 USDT a 3x en BTC a 60.000, una posicion de 3.000.

| En el YAML | Que significa | Precio |
|---|---|---|
| Stop loss 15% | Perder 150 | 57.000 |
| Take profit 30% | Ganar 300 | 66.000 |
| Escalones 15%, 30%, 45% | Ganar 150, 300, 450 | 63.000, 66.000, 69.000 |
| Trailing: activacion 9%, distancia 1% | Se activa al ganar 90 (61.800); desde ahi el stop va 1% debajo del maximo | La activacion, dividida por el apalancamiento; la distancia, igual con cualquier apalancamiento |

A 1x las dos unidades coinciden. **Cada nivel se informa en las dos unidades**
en el registro de decisiones y en el resultado.

**Trailing** (confirmado por Santi): se activa cuando el precio llega al nivel
del take profit; desde ahi el stop sigue al precio maximo alcanzado, a su
distancia en % del precio.

Como queda:

- **No hay campo de unidad.** La unidad de cada porcentaje la fija la tabla de
  arriba, no la config: no se puede elegir ni mezclar.
- **La traduccion se hace una sola vez, al construir la estrategia** (DR-V7).
  `engine.exits.margin_pct_to_price(pct, leverage, rule)` da `pct / L` con el
  redondeo de la fila 13 de DM1, y `build_strategy` la llama para cada
  porcentaje sobre lo puesto: los de las salidas, y la primera caida y el
  stop de una escalera. Las piezas del catalogo de salidas y la entrada en
  escalera reciben **fracciones de precio**: ni `ExitContext`, ni
  `ExitRule.attached`, ni `protection()`, ni `LadderEntry` llevan la unidad
  ni el apalancamiento. El apalancamiento es una constante de la config (D29),
  y hacerlo viajar en cada cierre de vela era indireccion sin uso. La gemela a
  1x (D27) usa esa misma funcion.
- **El apalancamiento siempre existe al construir la estrategia**: es un
  numero escrito en la config (DM4). Por eso la traduccion no tiene casos:
  la excepcion de la version anterior ("con sizing por riesgo el stop se
  escribe sobre el precio", porque el apalancamiento se derivaba despues)
  desaparecio con ese sizer.
- **El nivel de activacion de la reaccion D se escribe sobre lo puesto**
  (confirmado por Santi el 2026-10-12): es el nivel de take profit que la
  dispara, el mismo disparador que A y B; la distancia a la que despues sigue
  al precio va sobre el precio.
- El bloque `risk` heredado de la `StrategySpec` (`sl_pct`, `tp_pct`; no es un
  sizer) solo corre a 1x, donde las dos unidades coinciden: los YAML
  existentes no cambian.
- **En una escalera** (D37), la primera caida se traduce una vez (`step_pct /
  L`) y las siguientes salen de multiplicarla; el stop se traduce igual
  (`stop_pct / L`) y se aplica sobre el precio medio de la escalera llena; y
  el take profit (`pct / L`) sobre el precio medio de lo que este lleno: con
  `L` fijo, lo puesto es siempre `nocional / L`, con un escalon lleno o con
  cinco.

### D29. Ordenes de proteccion como lista, trailing y cierre de la posicion entera (F2.1, F4.7, restriccion 3)

La interfaz de `venue/base.py` se declara definitiva, asi que tiene que poder
decir desde ahora lo que la Fase 4 va a necesitar de Binance:

- **Lista de ordenes (OCO).** En spot, un stop y un take profit en reposo
  sobre las mismas monedas solo pueden coexistir como una lista "una cancela
  a la otra": el saldo se bloquea una vez. `OrderList` es un grupo de una o
  dos patas `reduce_only`, a lo sumo una del lado adverso (`STOP_MARKET`) y
  una del favorable (`LIMIT` o `TRAILING_STOP`); al llenar una, el venue
  cancela la otra. El motor manda **toda** proteccion como `OrderList`, en
  spot y en USD-M: es "el grupo de proteccion de una posicion", no un OCO
  fingido. En USD-M Binance no tiene OCO y el adaptador de la Fase 4 cancela
  la otra pata al llegar el fill; eso es plomeria del adaptador, no una rama
  del loop, **mientras el adaptador no elija nada** (D33).
- **Mover una pata de una lista.** Binance no deja modificar una pata: se
  cancela la lista y se coloca otra. La interfaz lo expresa como una sola
  operacion, `replace_order_list`, que **informa cual de tres cosas paso**
  (`ReplaceOutcome`): reemplazada; rechazada con la vieja intacta; rechazada
  con la vieja perdida. El venue simulado es atomico y solo produce las dos
  primeras. En vivo son dos llamadas con una ventana sin proteccion entre
  medio. **Que hace el motor con cada resultado esta en D33**, no en el
  adaptador.
- **Trailing.** `OrderType.TRAILING_STOP` con `trigger_price` como precio de
  activacion y `trail_distance` como fraccion del precio.
- **Cierre de la posicion entera.** Una pata de proteccion lleva
  `close_position = true`: su cantidad es la de la posicion en el momento de
  disparar. Hace falta porque la cantidad cambia sin que el motor decida nada:
  un escalon de la escalera que llena, una comision en el activo base que
  deja polvo. En spot la cantidad es el saldo del activo redondeado hacia
  abajo al paso (lo que sobra es el polvo). En USD-M existe nativo para
  `STOP_MARKET` **[VERIFICAR]**; en spot y en un limite lo emula el adaptador
  recolocando la lista al llegar cada fill (Fase 4).
- **Proteccion que nace con la entrada.** `OrderRequest.attached` lleva la
  lista de proteccion con niveles relativos al fill; el venue la deja en
  reposo al llenar la entrada, en la misma vela (M3: la vela de entrada esta
  protegida). Si al colocarla el venue la rechaza, lo informa con un
  `VenueOrderUpdate` de esa lista y su motivo (D33).
- **Escalones atados a la proteccion** (D37). Los escalones de una escalera
  son ordenes de entrada en reposo que **agrandan** la posicion. Si el take
  profit o el stop de la escalera la cierran dentro de la vela y un escalon
  quedara vivo, podria llenar despues y abrir una posicion nueva sin
  proteccion. `OrderList.linked_entries` nombra las ordenes de entrada que el
  venue **cancela cuando una pata de esa lista deja plana la posicion**. El
  venue simulado lo hace en ese mismo punto del recorrido. En Binance no
  existe nativo: el adaptador las cancela al llegar el fill, y un escalon que
  llenara en esa ventana sale como un fill mas, que el motor trata como una
  posicion sin proteccion (D33).
- **El apalancamiento es del simbolo, no de la orden** (DR-V4). Binance lo
  fija por simbolo. Queda un solo canal, `Venue.set_leverage`, y
  `OrderRequest` no lleva `leverage`. **Es fijo durante toda la corrida**: el
  apalancamiento de una estrategia es un numero de su config (DM4) y cada
  instrumento tiene un solo dueño (D9), asi que el loop lo manda **una vez,
  antes del primer tick**, para cada instrumento de USD-M, y el venue responde
  si quedo (`LeverageAck`). Si no queda, la corrida no arranca. Ya no forma
  parte del plan de ordenes de cada tick: eso hacia falta solo cuando el
  apalancamiento se derivaba en cada operacion. El venue simulado rechaza un
  **cambio** (un valor distinto del vigente) mientras haya una posicion
  abierta u ordenes de entrada en reposo en ese instrumento, y un valor por
  encima del maximo del tramo. Que restricciones pone Binance a cambiar el
  apalancamiento con una posicion abierta queda **[VERIFICAR]**; el motor no
  lo intenta.
- **Lo que la interfaz no lleva** (DR-V4), porque es vocabulario del simulador
  o del motor y un adaptador real tendria que inventarlo:
  - las **fases** de D7: son internas de `venue/simulated.py`; el orden de la
    verdad es `seq`, y el loop separa los movimientos de caja por el tipo de
    evento;
  - el **`OrderTag`** (estrategia, sleeve, intencion, motivo): no viaja al
    exchange y Binance no lo devuelve. Lo guarda el `OrderManager` por
    `client_order_id`; `OrderRequest` y `OrderList` no lo llevan y
    `OrderState` es de campos planos, sin el pedido original adentro;
  - el **precio de referencia** del modelo y la **marca de hueco** de un
    fill: son una tabla lateral del `SimulatedVenue`, como sus contadores;
  - las **transferencias entre billeteras**: ninguna pieza del motor las
    dispara, y un metodo sin quien lo llame no se puede probar (el mismo
    criterio con el que no se dejo el metodo de agregar margen, seccion 9).
    El evento `Transfer` del libro queda, porque F3.2 lo pide.

**El venue simulado rechaza lo que Binance rechazaria:** una segunda venta en
reposo sobre monedas ya bloqueadas por otra orden (`INSUFFICIENT_BALANCE`:
fuera de una lista el saldo no alcanza para las dos); un stop que dispararia
al instante (`WOULD_TRIGGER_IMMEDIATELY`, el `-2021`); una lista con las patas
del mismo lado del precio o con mas de dos (`INVALID_ORDER_LIST`); un
trailing fuera del rango o de la grilla, o en un instrumento que se resuelve
por vela base (`TRAILING_OUT_OF_RANGE`, `UNSUPPORTED_ORDER_TYPE`); un cambio
de apalancamiento con una posicion abierta o con ordenes de entrada en
reposo, o un apalancamiento por encima del maximo del tramo
(`LEVERAGE_NOT_ALLOWED`); y
lo que ya rechazaba (corto y apalancamiento en spot, bajo el minimo,
identificador repetido). Una orden que reducia una posicion que ya no existe
vence con `POSITION_GONE` (D8). El saldo bloqueado por ordenes en reposo se
informa aparte (`VenueBalance.locked`), y la comparacion contra el libro mira
**libre mas bloqueado** (D26).

### D30. Warmup: el PSAR lento, y la ventana del simulador de vivo

**Decidido por Santi el 2026-10-10:** el test del warmup del PSAR lento entra
como paso de esta fase (paso 9), en carril aparte.

Por que le importa al motor. El backtest precalcula indicadores sobre **toda**
la historia cargada (D6); el vivo calcula sobre una **ventana** de `warmup`
velas. Si el warmup declarado no alcanza, el mismo codigo da valores distintos
en los dos, y en el PSAR la diferencia no es de decimales: es otra direccion
de tendencia y por lo tanto otra operacion. Rompe la invariante 6 sin que el
guard de truncamiento lo vea (ese corta el final de la serie, no el
principio). Hoy `_warmup_psar` devuelve 413 para cualquier aceleracion, y con
(0.01, 0.01, 0.1) la convergencia medida llega a 605 velas en 1h (`CLAUDE.md`,
seccion 5: "ningun test lo detecta").

El paso, con la idea del `recursive-analysis` de freqtrade (la idea, no el
codigo: es GPL):

1. **Test primero.** Parametrizado por aceleracion (la canonica y varias mas
   lentas y mas rapidas): calcula el indicador con toda la historia y con solo
   las velas que su `_warmup_*` declara antes de `t`, y compara el valor en
   `t` (SAR y direccion). Con el warmup de hoy, falla para las lentas. Es el
   mismo metodo de `tests/test_warmup_sufficiency.py`, que hoy solo corre los
   parametros canonicos.
2. **El arreglo que el test pide.** `_warmup_psar` pasa a depender de la
   aceleracion: una tabla de convergencia **medida** por `(af_start, af_step,
   af_max)`, con el margen 1,5x de siempre. **Una aceleracion sin medicion es
   error al cargar la config** (decidido por Santi el 2026-10-11), no un valor
   por defecto: es la unica forma de que una regla no cargue menos historia de
   la que necesita sin que nadie se entere. Se descarto escalar el warmup con una formula (por ejemplo,
   inversamente a `af_step`): no hay medicion que la respalde y el SAR no
   converge de forma suave.
3. **Los peores casos, fijados.** El de la aceleracion lenta (SOLUSDT spot 1h)
   entra como recorte versionado en `tests/fixtures/binance/`, con su
   procedencia, igual que los del paso 17 de la Fase 1. Cortar ese recorte del
   store lo hace Santi en su maquina **[SANTI]** con el procedimiento de la
   Fase 1 (los implementadores no leen `data/`).

**La ventana del simulador de vivo.** El `IncrementalFeed` de los tests
entrega a `prepare`, en cada tick, los frames truncados por la derecha en
`now` **y por la izquierda a la ventana de warmup** que el plan de carga pide
para esa estrategia (`pipeline`, el mismo calculo que usara el vivo). Los
limites salen de `engine.feed.live_window`, la funcion que usara el `LiveFeed`,
y los frames se arman re-resampleando la vela de 1 minuto truncada (D6). Sin el
corte por la izquierda, el simulador y el backtest calculan los dos con toda
la historia y la equivalencia que se "prueba" no dice nada del warmup. Con el
corte, un warmup corto aparece como una decision distinta entre los dos y el
test falla. Una diferencia ahi no se arregla agrandando la ventana del test:
es un warmup insuficiente y se corrige en el plugin.

Limite declarado de esa prueba: los warmups de los indicadores con memoria
(EMA, RSI, ATR, ADX) garantizan convergencia con una tolerancia relativa de
1e-4 (`tests/test_warmup_sufficiency.py`), no igualdad bit a bit. Lo que el
test compara son **decisiones**, que salen de señales booleanas: dan igual
salvo que un indicador quede a menos de esa tolerancia de su umbral justo en
una vela. Sobre las series fijas del test eso se ve o no se ve de forma
deterministica; si aparece, es exactamente lo que le pasaria al vivo, se
analiza ese caso y no se relaja la comparacion.

### D31. `quantstats` como referencia externa de las metricas

**Decidido por Santi el 2026-10-10:** entra como paso de esta fase (paso 11),
igual que TA-Lib con los indicadores.

- Se generan sus numeros **una vez** sobre curvas de prueba versionadas, se
  guardan como fixture con su `generate.py` y su `meta.json` (version de
  quantstats, llamada exacta por metrica, sha256 de cada entrada), y un test
  compara las metricas del proyecto contra ese fixture. Ningun test importa
  `quantstats`.
- **No es una dependencia.** Se instala en un entorno aparte y descartable, no
  en el del proyecto ni en `requirements.lock`. **La instalacion la autoriza
  Santi cuando llegue el paso** **[SANTI]**.
- Que se compara: las formulas de `backtest/metrics.py` que
  `engine/metrics.py` reusa sin reescribir (D21): CAGR, drawdown maximo,
  Sharpe y Calmar sobre una curva, y sobre una lista de operaciones, tasa de
  acierto, profit factor, payoff y racha maxima de perdidas. Los nombres de
  las funciones de quantstats se fijan al escribir `generate.py`
  **[VERIFICAR]**.
- **Una diferencia se entiende antes de corregir.** quantstats supone 252
  dias por año; cripto opera 365. La llamada de `generate.py` pasa la
  convencion del proyecto donde quantstats la admite como parametro, y donde
  no, el test compara contra la conversion escrita y explicada. Vale la regla
  de precedencia de `CLAUDE.md`, seccion 4 (gana la referencia externa) **con
  ese matiz**: una discrepancia que es convencion se documenta en
  `meta.json` y no cambia nada; una que es un error de formula en
  `backtest/metrics.py` **se eleva a Santi antes de tocar nada**, porque esas
  funciones son las que produjeron los numeros del exploratorio 1.

### D32. Ruina (LA-V8)

El motor semilla termina la corrida cuando un trade deja el equity en cero o
menos. El motor nuevo lo dice asi: si hay cuotas emitidas y la valuacion
mark-to-market de la cuenta al cierre de una vela es **menor o igual a cero**
(`cuotas > 0 y equity <= 0`, LA-V22), la corrida termina ahi
(`LoopOutcome.ruined_at`), sin aplicar los aportes que faltaban, y el
resultado lo marca. Es un resultado, no un error. Sin esta regla, el aporte
siguiente dividiria por un valor cuota de cero. El capital inicial se asienta
antes de la primera valuacion (D15), asi que la condicion nunca se evalua con
la cuenta todavia vacia. Con margen aislado la perdida de una posicion esta
acotada por su margen, asi que la ruina de la cuenta es rara; lo que si pasa
es que **un sleeve** se quede sin caja: ahi el sizer no dimensiona nada (queda
en el registro, `SLEEVE_WITHOUT_CASH`), y si un evento lo dejara en negativo
es `InvariantViolation` (D10).

### D33. Una posicion que queda sin proteccion sale a mercado (DR-B1)

**Decidido por Santi el 2026-10-11: como dice el `design-reviewer`.**

La interfaz del venue promete cuatro cosas que el simulador hace atomicas y
Binance no: el reemplazo de una lista (dos llamadas en vivo), "una cancela a
la otra" en USD-M, `close_position` en spot y en una pata limite, y la
proteccion adjunta colocada al llegar el fill. Una version anterior decia que
"el adaptador tiene que dejar escrito el camino de error". Pero que hacer con
una posicion que quedo sin proteccion es una **decision**, no plomeria: si
vive en el adaptador es la copia "solo vivo" que prohibe la invariante 6, y
el simulador nunca la ejercita; si no, la Fase 4 tendria que tocar el loop.

Como queda:

1. **El adaptador nunca decide.** Regla escrita en `venue/base.py` para todo
   venue: una operacion que no termina bien sale como un ack o un
   `VenueOrderUpdate` con su motivo. Ningun venue reintenta, recoloca ni
   cierra una posicion por su cuenta.
2. **La interfaz enumera los tres resultados de un reemplazo de lista**
   (`ReplaceOutcome`): `REPLACED`; `REJECTED_OLD_INTACT` (la nueva no entro y
   la vieja sigue en reposo); `REJECTED_OLD_LOST` (la nueva no entro y la
   vieja ya no esta).
3. **La reaccion vive en el motor**, en `engine/orders.py`, que es codigo
   compartido con el vivo. El `OrderManager` sabe que proteccion deberia tener
   cada posicion. Una posicion queda **sin proteccion** cuando: un reemplazo
   termina en `REJECTED_OLD_LOST`; la proteccion adjunta de una entrada viene
   rechazada; una lista de proteccion aparece cancelada o vencida sin que el
   motor lo haya pedido; o llena una orden de entrada sobre una posicion cuya
   lista ya no existe (D29, escalones). En cualquiera de esos casos emite una
   **salida a mercado, con motivo propio (`unprotected`)**, por el mismo
   camino que `floor_miss`: sale en la decision del tick y llena en la
   apertura siguiente. **Reacciona en el tick siguiente al hecho** (D7; Santi,
   2026-10-12: no se reacciona dentro del mismo instante). Si el motor se
   entera por un evento del `poll` (la proteccion adjunta rechazada, la lista
   cancelada, el escalon huerfano), la salida va en la decision de ese mismo
   tick. Si se entera por el ack de un reemplazo (`REJECTED_OLD_LOST`), que
   llega despues de decidir, la salida va en la decision del tick siguiente.
   **Se declara:** en los dos casos, en vivo la posicion queda sin stop hasta
   una vela base (una hora con velas de 1h, un dia con velas diarias), mas lo
   que tarde en llenar la salida. Acortarlo pediria volver a reaccionar dentro
   del tick o el segundo reloj de la seccion 9.
4. Con `REJECTED_OLD_INTACT` la posicion sigue protegida por la lista vieja:
   no hay salida. Queda en el registro (`stop_move_rejected`), el catalogo de
   salidas **no da el nivel por movido** (D18, regla 3) y lo vuelve a evaluar
   en el cierre siguiente.
5. **Los tests usan un venue envoltorio** (`FaultyVenue`, en
   `tests/helpers_engine.py`): envuelve cualquier `Venue` y finge la falla
   del reemplazo (con la vieja intacta y con la vieja perdida) y el rechazo de
   la proteccion adjunta. No agrega superficie en produccion.

**En las corridas de backtest esto no se dispara nunca, y no se simulan fallas
de Binance.** El venue simulado reemplaza de forma atomica; "un stop
dispararia al instante" es un solo predicado que usan la decision y el venue
(D18, regla 4), asi que lo que la decision manda el venue no lo rechaza; el
nivel de una pata adjunta queda del lado correcto del fill por construccion;
y los escalones se cancelan en el mismo punto en que la posicion queda plana.
El chequeo comun de los tests exige que el contador `unprotected` sea cero en
toda corrida con el venue simulado sin envolver (seccion 6): si aparece, es un
error del motor.

Que queda para la Fase 4: traducir las respuestas de Binance a esos tres
resultados y a `VenueOrderUpdate`. Es plomeria, y tiene tests contra testnet.

### D34. El rebalanceo vende primero y compra en la vela siguiente (FM.4, DR-V10)

**Decidido por Santi el 2026-10-11 y corregido el 2026-10-12:** el rebalanceo
primero vende. La compra se manda **en la siguiente vela disponible**, con la
caja real que dejo la venta: no hace falta que sea inmediata. Si la compra no
entra, se reintenta en la vela siguiente, con tope de reintentos; agotado el
tope, el rebalanceo queda incompleto y anotado hasta la proxima fecha del
calendario. Dueño unico: la cartera.

| Opcion | Por que no / por que si |
|---|---|
| Dimensionar la compra al cierre con el producido estimado de las ventas, con colchon y reintento (la primera version) | Descartada por Santi: no es "con la caja real", y tenia dos dueños para el reintento (DR-V10) |
| Una orden contingente en el venue ("compra con lo que entre de aquella venta") | Descartada. Binance no la tiene: seria el venue decidiendo |
| Una segunda ronda dentro del mismo tick (las "vueltas de seguimiento" de la version anterior: un segundo `poll`, una segunda decision, la compra en la misma apertura que la venta) | **Descartada por Santi el 2026-10-12.** Compraba en la misma apertura, pero le agregaba al loop un protocolo entero (un `poll` despues de cada envio, un metodo mas en toda estrategia, rondas con tope, el numero de ronda en cada registro) para ganar una vela en un rebalanceo trimestral |
| **La compra sale en la vela siguiente: vender en `T`, comprar en `T + 1`** | **Elegida.** No agrega nada al loop: el tick tiene una sola pasada (D7) y la cartera compra en su decision siguiente, cuando el libro ya tiene las ventas |

**La cartera, en tres tiempos**, cada uno en la decision de un tick distinto:

1. **Venta, al cierre `T`.** Con el calendario vencido emite un
   `TargetWeightsIntent` en etapa de venta. `risk.plan` calcula las cantidades
   objetivo autofinanciadas (`risk.rebalance_targets`) con los precios de ese
   cierre y manda **solo las ventas**, que llenan en la apertura siguiente. Si
   no hay nada que vender (la primera compra desde caja), manda las compras
   en ese mismo envio, con la caja que ya hay.
2. **Compra, al cierre de la vela siguiente.** El `poll` de ese tick ya trajo
   los fills de las ventas y el libro los tiene. La cartera ve que sus ventas
   no estan abiertas (`ctx.orders`) y emite el `TargetWeightsIntent` en etapa
   de compra. `risk.plan` **vuelve a calcular** con las tenencias, la caja
   real y los precios de **ese** cierre, y manda **solo las compras**, por
   monto (D19): lo que le falta a cada activo para llegar a su peso. Si lo que
   falta no entra en la caja disponible (porque el calculo esperaba vender
   algo mas), todas las compras se achican en la misma proporcion. Monto mas
   comision nunca supera la caja: una compra de rebalanceo **no se rechaza por
   saldo**. No hay colchon ni estimacion (`rebalance_buffer_bps` no existe).
   Si las ventas todavia estan abiertas (despues de un hueco de datos, o en
   vivo por una demora), la cartera espera un tick mas; eso no cuenta como
   reintento.
3. **Control, un tick despues.** Si las compras llenaron, el rebalanceo queda
   hecho. Si una **no entro** (volvio rechazada, o lleno parcial por el tope
   de participacion), la cartera la vuelve a pedir en esa decision,
   recalculada con la caja real: es un **reintento**, y hay a lo sumo
   `max_buy_retries` (por defecto 3, en el YAML de la cartera), uno por vela.

- **Agotado el tope**, el rebalanceo se cierra incompleto: queda en el
  registro (`REBALANCE_INCOMPLETE`), lo que no se pudo invertir queda en caja
  y la cartera espera la proxima fecha del calendario (decidido por Santi).
- El rebalanceo no se da por hecho hasta que las compras llenaron o se cerro
  incompleto: recien ahi corre la fecha para el calendario y se repone la
  reserva.
- Una venta que lleno parcial por el tope de participacion no se vuelve a
  pedir: la etapa de compra parte de lo que realmente hay, compra con la caja
  que entro, y la deriva que queda se anota.

**Dueño unico: la cartera.** El `OrderManager` no sabe de rebalanceos: lleva
las ordenes y sus resultados para todas las estrategias, y la cartera los lee
por `ctx.orders`. La etapa, los reintentos y la ultima fecha hecha son estado
de la instancia de la cartera. En vivo un rechazo llega en el ack y en
backtest como evento; los dos entran al `OrderManager` por el mismo
manejador.

**Es el mismo codigo en backtest y en vivo, y no es una aproximacion:** en
vivo la compra tambien sale en el cierre de la vela siguiente. Con velas
diarias, la plata de la venta queda un dia sin invertir en cada rebalanceo.
Cada resultado de una cartera lo declara (`RunResult.declarations`).

**El desfase tiene un costo que se puede escribir.** Entre la venta y la
compra, la caja de la compra no esta en el activo que se va a comprar: la
cartera gana o pierde, contra un rebalanceo de un solo golpe, `monto de la
compra x retorno de ese activo en la vela del desfase`. Con un rebalanceo
trimestral que rota 3% de la cartera y un movimiento de 2% ese dia, es 0,06%
de la cartera (verificado con un prototipo sobre series sinteticas: la formula
cerrada coincide con la simulacion, al redondeo). No tiene signo fijo.

**El criterio de aceptacion de 6.4 cambia** por ese desfase: la cartera 50/50
del motor ya no da lo mismo que `rebalanced_portfolio` en cualquier serie. Da
lo mismo cuando la vela del desfase es plana, y cuando no lo es la diferencia
es la de arriba, calculada y no tolerada (6.4). El texto corregido del
criterio de `FASES.md` esta propuesto en la seccion 12.

### D35. El venue simulado lleva la caja por bolsillo (LA-B6a, D10)

La regla de Santi para el funding que agota el margen nombra "la caja libre
**del sleeve**" (D8), y la interfaz del venue no conoce sleeves: Binance tiene
un saldo por billetera. El mismo problema, que nadie habia visto, estaba en
los rechazos por saldo y por margen: con dos sleeves en una billetera, el
venue aceptaba una orden usando caja del otro sleeve y la corrida moria
despues por I3 ("un sleeve no le presta a otro") en un camino legitimo de
mercado.

| Opcion | Por que no / por que si |
|---|---|
| El venue usa el saldo libre de la billetera entera | Descartada. Con dos sleeves en la misma billetera, el excedente del funding de uno sale de la caja del otro: el libro lo ve como un sleeve en negativo y corta la corrida |
| Prohibir que dos sleeves compartan una billetera | Descartada. Los sleeves se definen por perfil, no por mercado (`ROADMAP.md`): los dos pueden operar spot |
| Que el venue le pregunte al libro la caja del sleeve | Descartada. El venue no lee el libro (D26), y dentro de un `poll` el libro va atrasado respecto del venue |
| **El venue simulado lleva su caja partida por bolsillo, uno por sleeve** | **Elegida** |

- `SimulatedVenue(..., pockets=...)` recibe de que bolsillo es cada
  instrumento. La composicion lo sabe por D9 (un instrumento, un dueño, un
  sleeve), y el calendario de aportes ya trae las partes por sleeve (D15).
  Con eso todo flujo de la moneda de la cuenta tiene bolsillo: aportes,
  fills, comisiones, funding, liquidaciones.
- El venue usa el bolsillo para tres cosas: rechazar por saldo insuficiente,
  rechazar por margen insuficiente, y cubrir el excedente del funding (D8).
- **No esta en la interfaz.** `balances()` sigue informando el total por
  billetera, que es lo que Binance informa. Los bolsillos son del simulador,
  como el tope de participacion.
- **En vivo Binance no separa**: puede aceptar una orden o cobrar un funding
  con caja que el libro le atribuye a otro sleeve. Como se evita (subcuentas,
  o el motor verificando antes de mandar y haciendo halt ante la diferencia)
  es de la Fase 5 (seccion 9). Se declara.
- **Lo que suma a los tests:** `run_checked` compara la caja de cada sleeve
  del libro contra el bolsillo del venue (`SimulatedVenue.pocket_balances()`).
  Son dos implementaciones separadas, y es el unico control de la atribucion
  entre sleeves: la comparacion por billetera no la ve (LA-B7).

Con un solo sleeve (el caso del research) hay un solo bolsillo y nada cambia.

### D36. El tamaño se declara: no hay predeterminado silencioso

**Decision de Santi del 2026-10-11:** `fixed_fraction` con `fraction: 1` (todo
el capital de la estrategia) sirve para reproducir el exploratorio 1, pero no
puede ser un predeterminado silencioso fuera de eso. En vivo, ese
predeterminado seria el sleeve entero.

| Opcion | Por que no / por que si |
|---|---|
| `sizing` con valor por defecto `fixed_fraction`, `fraction: 1` (la primera version) | Descartada por Santi |
| `sizing` obligatorio en el YAML de cada estrategia | Descartada. Rompe `config/strategies/dev_smoke.yaml` y cada celda del pre-registro, que no lo tienen y tienen que seguir cargando igual |
| **`sizing` opcional y sin valor por defecto en la estrategia; la corrida puede declarar `default_sizing`; si no lo dice ninguna de las dos, la corrida no arranca** | **Elegida** |

- En el schema, `StrategySpec.sizing` es opcional y su valor por defecto es
  **ausente**, no un tamaño. Los YAML existentes y el pre-registro cargan
  igual y dan el mismo `ResolvedStrategy`; el motor semilla no lo mira.
- En el `RunSpec`, `default_sizing` es opcional y **se escribe**: es el
  tamaño de las estrategias de esa corrida que no traen el suyo.
- `validate_run` rechaza, antes del primer tick, una estrategia de señales
  sin `sizing` en una corrida sin `default_sizing`. Vale igual para una
  estrategia con escalera: sus pesos reparten el tamaño de la operacion, no
  lo fijan (D37).
- La reproduccion del exploratorio 1 escribe
  `default_sizing: {kind: fixed_fraction, fraction: "1"}` (6.3); el research
  lo escribira en su pre-registro. El tamaño de cada estrategia queda en el
  resultado.

### D37. Escalera a la baja: pesos dentro de una operacion, caidas sumadas y un stop como cualquier otro (F4.5)

**Decidida por Santi el 2026-10-11 y corregida el 2026-10-12.** Se configura
como los bots de DCA de Binance, con seis parametros, mas su stop:

| Parametro (como lo nombra el bot) | Campo | Unidad |
|---|---|---|
| % de caida hasta el primer escalon | `step_pct` | **Sobre lo puesto** (D28): en precio, dividido por el apalancamiento |
| Multiplicador de la distancia | `step_multiplier` | El paso `i` es `step_pct x step_multiplier^(i-1)`. Con 2% y 1,5: 2%, 3%, 4,5%... |
| Cantidad maxima de escalones | `max_rungs` | Entero. **Tope duro.** No cuenta la orden inicial |
| Valor de la orden inicial | `initial_order` | **Peso relativo** dentro de la operacion |
| Valor de la orden de escalon | `rung_order` | Peso relativo (el del primer escalon) |
| Multiplicador del tamaño | `size_multiplier` | El escalon `k` pesa `rung_order x size_multiplier^(k-1)`. Con 10 y 1,5: 10, 15, 22,5... |
| Stop de la escalera | `stop_pct` | Sobre lo puesto en **la operacion completa**. Obligatorio siempre |

**Tamaños: pesos, no montos.** La orden inicial, la orden de escalon y el
multiplicador de tamaño son **pesos relativos dentro de una operacion**. La
operacion entera recibe su parte del capital de la estrategia, el tamaño de
siempre (`sizing.fraction`, DM4), y ese total se reparte entre la orden
inicial y los escalones segun los pesos normalizados. El ejemplo de Santi vale
tal cual: inicial 10, escalon 10, multiplicador 1,5, cinco escalones:

| Orden | Peso | Parte de la operacion | Con una operacion de 150 (15% de un capital de 1.000) |
|---|---|---|---|
| Inicial | 10 | 7,05% | 10,57 |
| Escalon 1 | 10 | 7,05% | 10,57 |
| Escalon 2 | 15 | 10,57% | 15,86 |
| Escalon 3 | 22,5 | 15,86% | 23,79 |
| Escalon 4 | 33,75 | 23,79% | 35,68 |
| Escalon 5 | 50,625 | 35,68% | 53,52 |
| Suma | 141,875 | 100% | 150,00 |

**La ultima orden sola es el 35,7% de la operacion**: mas de un tercio de lo
puesto entra en el peor precio, que es el punto de mayor exposicion. El motor
no lo suaviza. El reparto es exacto: cada orden recibe `money.split` del
presupuesto y la ultima se lleva el resto. Cada parte es **lo puesto** en esa
orden (el presupuesto `P` de DM4: margen mas comision de entrada); su nocional
es `P / (1/L + c)`. Los montos fijos pueden entrar mas adelante como otra
opcion (seccion 9).

**Una estrategia de escalera puede llevar un tamaño mayor que una
convencional** (Santi: 1,5 o 2 veces): es una eleccion de configuracion
(`sizing.fraction`), no una regla del motor.

**Distancias: sumadas desde el precio de la orden inicial.** No se encadenan
sobre el precio del escalon anterior. Con `P0` el precio de la orden inicial,
`s` el signo del lado y `L` el apalancamiento:

```
paso_i    = step_pct x step_multiplier^(i-1)
escalon_k = P0 x (1 - s x (paso_1 + ... + paso_k) / L)
```

`P0` es el precio de referencia: el cierre de la vela de la decision. La orden
inicial es a mercado y llena en la apertura siguiente, pero los escalones
viajan en el mismo envio, asi que sus niveles se fijan con el precio que se
conoce al decidir.

**Unidad de las caidas: sobre lo puesto, igual que el stop.** En precio, cada
paso se divide por el apalancamiento. A 1x no cambia nada. Con mas
apalancamiento los escalones quedan mas juntos en precio, en la misma
proporcion en que la perdida sobre lo puesto se acelera. **Una escalera que es
valida a 1x lo es con cualquier apalancamiento** (comprobado sobre 6.895
combinaciones de parametros validas a 1x, cada una a 2x, 3x, 5x, 10x y 20x:
ninguna deja de serlo).

**El stop de la escalera es un stop loss como cualquier otro.** Es el % de lo
puesto en la **operacion completa** (el presupuesto entero, con la escalera
llena) que se acepta perder. Su nivel sale del precio medio de la escalera
llena:

```
precio_medio_lleno = suma de pesos / suma de (peso_k / escalon_k)        (el escalon 0 es P0)
stop               = precio_medio_lleno x (1 - s x stop_pct / L)
```

- Si el precio llega al stop con la escalera llena, se pierde `stop_pct` de
  todo lo puesto: ni mas ni menos que con un stop comun.
- **El tope de 30% con apalancamiento se mide sobre la operacion completa.**
  No se verifica prefijo por prefijo, como si solo hubiera entrado la primera
  orden: esa verificacion de la version anterior se saco.
- **Tiene que quedar mas alla del ultimo escalon** (debajo, en un largo). Si
  no, la config se rechaza al cargar la corrida: una escalera asi no se puede
  armar (`build_strategy`, antes del primer tick).
- **La escalera siempre lleva stop** (regla del roadmap), tambien a 1x, donde
  no hay tope.
- Cierra con el motivo `sl`.

La tabla (2% y multiplicador 1,5, cinco escalones, los pesos de arriba, precio
inicial 100, stop de 30%), verificada con un prototipo:

| | Escalones | Precio medio lleno | Stop | Ultimo escalon menos stop |
|---|---|---|---|---|
| 1x | 98,00 / 95,00 / 90,50 / 83,75 / 73,625 | 83,50 | 58,45 | 15,18 |
| 2x | 99,00 / 97,50 / 95,25 / 91,88 / 86,81 | 92,03 | 78,23 | 8,59 |
| 3x | 99,33 / 98,33 / 96,83 / 94,58 / 91,21 | 94,74 | 85,27 | 5,94 |
| 5x | 99,60 / 99,00 / 98,10 / 96,75 / 94,725 | 96,87 | 91,06 | 3,67 |

En los cuatro el stop queda debajo del ultimo escalon. (Dos niveles caen
justo en medio centavo, 73,625 y 94,725: se escriben con tres decimales. El
motor cuantiza el nivel de un escalon al tick del instrumento, hacia el lado
adverso: con tick de 0,01 son 73,62 y 94,72.)

**Siguen valiendo:** el tope duro de escalones; el capital de la escalera
entera reservado desde la orden inicial; cancelar los escalones pendientes
cuando la posicion se cierra (confirmado por Santi); y el take profit sobre
el precio medio de lo que este lleno, escrito sobre lo puesto como todo take
profit (D28).

**En corto es el espejo**: los escalones van por encima de la referencia y el
stop por encima del ultimo. El nombre "a la baja" describe el largo; la
aritmetica se escribe una vez, sobre el signo del lado.

**Como se manda.** Al cierre de la decision el riesgo fija todo: los niveles
y, con el presupuesto de la operacion (`sizing.fraction` por el capital de la
estrategia de ese cierre) repartido por los pesos, el valor y la cantidad de
cada orden (`valor / nivel`, cuantizada). En el mismo envio van la orden
inicial, a mercado, con su proteccion adjunta; y los escalones, como limites
de entrada en reposo. La proteccion lleva el stop de la escalera, con nivel
absoluto y `close_position`, y el take profit si la estrategia lo tiene; y
nombra los escalones en `linked_entries` (D29), para que se cancelen cuando
la posicion queda plana. **El capital queda reservado desde ese envio**: los
escalones en reposo bloquean su parte en el venue (el quote de una compra en
spot; el margen de la orden en USD-M), y la caja libre que ve el sizer para
cualquier otra entrada del sleeve ya no los cuenta. Cuando un escalon llena,
al cierre de esa vela base el catalogo de salidas recoloca el take profit
sobre el precio medio nuevo (D18, reaccion A). Una salida por señal cancela
los escalones que queden en el mismo envio que la venta. Los niveles y los
tamaños no se recalculan cuando llena cada escalon. El resultado muestra, por
operacion, cuantos escalones llenaron y cuanto quedo puesto.

**Una escalera entra entera o no entra.** Si alguna de sus ordenes queda bajo
el nocional minimo o la cantidad minima del instrumento, la entrada se saltea
entera (`BELOW_MIN_NOTIONAL`), igual que cuando no pasa la seguridad de
liquidacion de abajo: no se manda una escalera a la que le falta un escalon.
**Con capital chico esto muerde, y se declara:** las ordenes mas chicas son la
inicial y el primer escalon, el 7% de la operacion cada una en el ejemplo. En
el perpetuo de BTC, con nocional minimo de 100 USDT, la operacion entera
necesita un nocional de unos 1.420 USDT (473 puestos a 3x) para que esa
escalera entre.

**El nivel del stop viaja en la intencion de entrada**, no en una pieza del
catalogo de salidas (DR-V8). Una pieza del catalogo de salidas no recibe ni
los escalones ni el precio de referencia, asi que no puede dar ese nivel: una
entrada de catalogo que no cabe en la firma de su ABC termina en un
`isinstance` en quien la llama. `EntryPlan.stop_level` lo calcula (lo conoce:
sale de los escalones y de sus pesos), el `EntryIntent` lo lleva, y
`exits.protection` arma con el la pata adversa. Con escalera el schema prohibe
una pieza `stop` suelta en `exits`, asi que la pata adversa tiene una sola
fuente.

**Seguridad de liquidacion.** La formula exacta de D8 sigue siendo la red de
seguridad, y a una escalera se le aplica asi, al armar la entrada
(`risk.plan`), con las cantidades ya cuantizadas:

1. **Con la escalera llena**, como a cualquier posicion (`margin.check_stop`):
   el tope de 30% sobre lo puesto, y la distancia del stop por tres contra la
   distancia a la liquidacion, con la cantidad, el nocional de entrada y el
   margen de todas las ordenes, y el tramo de ese nocional total. Un stop de
   30% la pasa igual que en una entrada simple: la liquidacion de la escalera
   llena queda 3,3 veces mas lejos que el stop (tabla de abajo, ultima fila).
   El tope de 30% se compara contra el `stop_pct` escrito, que es exacto, y no
   contra una distancia medida sobre niveles ya cuantizados: el nivel del stop
   se fijo con los pesos sin cuantizar y despues se llevo al tick, y medido
   asi un stop escrito justo en 30% podria pasarse por un tick.
2. **En cada estado intermedio** (solo la orden inicial, con un escalon, con
   dos...): la liquidacion de esa posicion parcial
   (`margin.liquidation_price`, con su cantidad, su nocional y su margen)
   tiene que quedar **mas alla del stop**. No es el tope de 30% por prefijo:
   compara dos precios, y pide que en ningun estado la posicion se liquide
   antes de que el stop la saque. `[SANTI]`: esta condicion no la pidio
   nadie; es el supuesto conservador de este diseño (12.4, A2).
3. El stop, ya cuantizado al tick, sigue estrictamente mas alla del ultimo
   escalon.

Si algo de eso no pasa, la entrada se saltea **entera**
(`LIQUIDATION_DISTANCE`): no se manda una escalera recortada. A 1x la regla de
distancia no se aplica (`margin.stop_rule_applies`, D8) y solo rige el punto
3.

**Que pasa en los estados intermedios** (calculado para la tabla de arriba,
largo, con el primer tramo real de BTC, `mmr` 0,40%). El margen aislado crece
con cada escalon (`M = N / L`), asi que la liquidacion de la posicion parcial
es `precio medio x (1 - 1/L) / (1 - mmr)`: baja con cada escalon que llena.
Por estado: precio medio de lo que hay / liquidacion / lo que el precio
encuentra antes.

| Escalones llenos | Puesto (de 141,875) | 2x | 3x | 5x |
|---|---|---|---|---|
| 0 (solo la inicial) | 10 | 100,00 / 50,20 / escalon en 99,00 | 100,00 / 66,93 / escalon en 99,33 | 100,00 / 80,32 / escalon en 99,60 |
| 1 | 20 | 99,50 / 49,95 / 97,50 | 99,67 / 66,71 / 98,33 | 99,80 / 80,16 / 99,00 |
| 2 | 35 | 98,63 / 49,51 / 95,25 | 99,09 / 66,33 / 96,83 | 99,46 / 79,88 / 98,10 |
| 3 | 57,5 | 97,28 / 48,84 / 91,88 | 98,19 / 65,73 / 94,58 | 98,92 / 79,45 / 96,75 |
| 4 | 91,25 | 95,21 / 47,80 / 86,81 | 96,83 / 64,81 / 91,21 | 98,11 / 78,80 / 94,725 |
| 5 (llena) | 141,875 | 92,03 / 46,20 / **stop en 78,23** | 94,74 / 63,42 / **stop en 85,27** | 96,87 / 77,81 / **stop en 91,06** |

- **La posicion parcial no puede liquidarse antes de que llene el escalon
  siguiente, ni antes del stop.** En todos los estados la liquidacion queda
  muy por debajo de lo que el precio encuentra primero: a 5x, con solo la
  orden inicial, la liquidacion esta en 80,32 y el primer escalon en 99,60.
  Aun en el peor caso, que la orden inicial quede sola hasta el stop porque
  ningun escalon lleno, el stop (78,23 / 85,27 / 91,06) esta antes que la
  liquidacion (50,20 / 66,93 / 80,32). En corto pasa lo mismo, del otro lado
  (a 5x: stop en 109,24 y liquidacion de la inicial sola en 119,52).
- **Lo que no se cumple en los estados intermedios es el factor 3.** Medida
  desde el precio medio de lo que hay, la liquidacion queda entre 2,2 y 2,8
  veces mas lejos que el stop (2,29 / 2,24 / 2,20 con solo la inicial), y
  recien 3,3 veces con la escalera llena. Es la consecuencia directa de medir
  el stop sobre la operacion completa y no por prefijo, que es lo que Santi
  decidio. **Queda marcado para el `ledger-auditor`** (7.5).
- **Si el stop salta con la escalera a medio llenar**, se pierde menos que lo
  planeado: 3,1% del presupuesto de la operacion con solo la inicial; 6,1%
  con un escalon; 10,3%, 16,0% y 23,0% con dos, tres y cuatro; y 30% con la
  escalera llena (a 3x; a 2x y a 5x difieren en la primera decimal).
- **Por que hace falta el punto 2, si en la tabla sobra.** En un barrido de
  parametros, ningun estado **alcanzable** quedo con la liquidacion antes del
  escalon siguiente o del stop: los escalones llenan antes. Pero hay escaleras
  validas, extremas (en el barrido: caidas que suman 75% de lo puesto o mas,
  con multiplicador de tamaño 5, o sea casi todo el peso en el ultimo
  escalon), donde la liquidacion de la orden inicial sola queda antes que el
  stop. Ese estado solo se alcanza si los escalones **no llenan** mientras el
  precio los atraviesa (un escalon que lleno parcial por el tope de
  participacion, o en vivo una orden que el exchange no acepto). Lo
  conservador es no entrar: el punto 2 saltea esa entrada.
- El funding que la posicion paga erosiona estas distancias con el tiempo,
  como en cualquier posicion apalancada (D8, LA-V14), y los contadores
  `stop_rule_eroded` y `liq_before_stop` lo cuentan.

---

## 3. MODULOS Y CONTRATOS

Paquetes nuevos: `sr_aurum.domain`, `sr_aurum.venue`, `sr_aurum.ledger`,
`sr_aurum.engine` (los de `FASES.md`, bloques F2, F3 y F4). Dependencias, en un solo
sentido:

```
domain  <-  venue  <-  engine  ->  ledger  ->  domain
                         |
                         +->  config, rules, pipeline, data.timeframes, backtest.metrics (solo funciones puras)
config  ->  domain   (domain.money para los numeros de dinero; domain.types y domain.account para Market y el nombre reservado)
```

- `domain` **no importa nada del proyecto** (DR-C13): ni `data.timeframes` ni
  `data.candles`. Tiene `types.py` (`Market`, `Instant`, `InstrumentId`),
  `money.py`, `account.py` (precisiones por activo y la foto de una cuenta: lo
  que comparten el libro y el venue sin conocerse) y `series.py` (las
  estructuras de datos de mercado que comparten venue y motor: `ExactBars`,
  `FundingSeries`, `NoFunding`, `CashSchedule`, y el protocolo `MarketTape`).
- `ledger` importa solo `domain` (ni `venue` ni `engine`: el libro no sabe de
  donde vienen los eventos). Por eso `AssetSpec` vive en `domain` (cambio d de
  D26) y la comparacion contra el venue recibe una foto de `domain`.
- `venue` importa `domain` y `ledger.events` **no**: el venue emite
  `VenueEvent`s propios; el loop los traduce a eventos del libro. Asi la Fase 4
  implementa un venue sin conocer el libro.
- `engine` es el unico que conoce a todos. De `sr_aurum.data` importa solo
  `data.timeframes` (el catalogo, para la duracion de una vela): los datos
  llegan por argumento, cargados por `research/holdout.py` (FM.9). Un test
  fija que la escala de `domain.money.from_scaled` (1e-8) es la `SCALE` de
  `data.candles`.

**Dentro de `engine`** (DR-C17: el grafo interno no estaba escrito, y habia un
ciclo probable entre `strategies.py`, `portfolio.py` y `risk.py`). Cada modulo
importa de `engine` solo lo que dice su fila:

| Modulo | Importa de `engine` |
|---|---|
| `records.py`, `axes.py`, `clock.py`, `cash.py`, `feed.py` | Nada |
| `intents.py` | `records`, `axes` |
| `exits.py` | `intents`, `axes`, `feed` (solo `MarketView`) |
| `risk.py` | `intents`, `axes`, `feed` (solo `MarketView`) |
| `orders.py` | `intents`, `records` |
| `translate.py` | `records` |
| `results.py` | `records` |
| `metrics.py`, `segments.py` | `results` |
| `strategies.py` | `intents`, `axes`, `exits`, `feed` |
| `portfolio.py` | `strategies` (la ABC), `intents`, `feed` |
| `build.py` | `strategies`, `portfolio`, `axes`, `exits`, `risk` |
| `validate.py` | `feed` (solo `InstrumentData`) |
| `loop.py` | `strategies`, `feed` y `clock` (las ABC), `risk`, `orders`, `translate`, `records` |
| `twin.py` | `exits` (solo `margin_pct_to_price`) |
| `backtest.py` | Todos: es la composicion |

Lo que rompe el ciclo: los tipos que varios comparten (`Intent`, `ExitAction`,
`OrderPlan`) viven en `intents.py` y no en `strategies.py`; el catalogo de
tipos de estrategia vive en `build.py`, no en `strategies.py`; y
`rebalance_targets` vive en `risk.py`, que es quien lo llama, no en
`portfolio.py`.

**Regla para todos los catalogos** (DR-V14). Un catalogo es un `Mapping`
nombre → clase (o fabrica). Se indexa con `[]` y falla con la lista de claves
validas, como hace `config/loader.py` con `RULES_SINGLETONS`; nunca
`.get(clave, default)` ni una cadena de `if` en la composicion. Un test de
inventario (`test_schema_literals_match_catalogs`) exige que cada `Literal`
del schema que elige una entrada tenga la suya, y al reves.

Las firmas son la forma, no el cuerpo. `Amount = Decimal` (DM1). `Instant =
int` (milisegundos UTC).

### `domain/types.py`

```python
Market = Literal["spot", "usdm_perp"]     # los mercados que el motor opera
Instant: TypeAlias = int                  # milisegundos UTC

@dataclass(frozen=True, slots=True)
class InstrumentId:
    market: Market
    symbol: str                           # "BTCUSDT"
```

`InstrumentId` vive aca y no en `venue` (DR-V9): es solo mercado y simbolo, y
lo usan el libro, el venue y el motor. Con eso desaparece el `InstrumentRef`
que el libro tenia para no importar `venue`, y la conversion entre los dos en
cada evento. El activo base y el quote, que el libro necesita para mover
saldos, viajan como campos del evento (`ledger/events.py`).

`Market` tiene dos valores. `config/schema.py` define el suyo como este mas
`tradfi_perp`, que el schema acepta desde antes (un test existente lo
parametriza) y que esta fuera del universo: lo rechaza `validate_run`, con un
mensaje propio, antes del primer tick.

### `domain/money.py` (F2.4, F3.5, FM.7, DM1, LA-V4, LA-V5, LA-V19)

Unico lugar que sabe redondear dinero.

```python
Amount: TypeAlias = Decimal
MONEY_CONTEXT: Final[Context]   # prec=40, traps: InvalidOperation, DivisionByZero, Overflow, FloatOperation, Inexact

class MoneyError(Exception)     # no hereda de ValueError

def money_context() -> AbstractContextManager[Context]:
    """`decimal.localcontext(MONEY_CONTEXT)`. Local al hilo: nunca muta el contexto global."""
def require_money_context() -> None
    """MoneyError si el contexto activo no es el del motor. Lo llama Ledger.append (LA-V4)."""
def assert_clean_flags() -> None
    """MoneyError si el contexto de la corrida tiene levantada FloatOperation o Inexact (LA-V4, LA-T10)."""

def from_scaled(value: int, exponent: int = -8) -> Amount:          # entero del store -> exacto. Exige type(value) is int (LA-V4)
def to_scaled(value: Amount, exponent: int = -8) -> int:
    """Decimal -> entero en 10**exponent, exacto. MoneyError si `value` no es multiplo de esa unidad.
    Unica puerta de Decimal a entero (LA-V19): `int(nivel * 10**8)` trunca callado."""
def from_text(text: str) -> Amount:                                  # JSON/YAML como texto; rechaza exponentes raros y NaN
def from_config_number(value: int | float | str) -> Amount:          # D16: float por repr. Solo lo usa sr_aurum.config
def to_float(value: Amount) -> float:                                # unico borde de salida (D21)

class Rule(Enum):  # la regla de la tabla de DM1 (ultima columna), no el modo de decimal
    QTY = ...              # magnitud hacia abajo, al paso. Magnitud >= 0
    CHARGE = ...           # magnitud hacia arriba. Magnitud >= 0 (LA-V5)
    CREDIT = ...           # magnitud hacia abajo. Magnitud >= 0 (LA-V5)
    LEVEL_ADVERSE = ...    # un nivel, hacia el lado adverso a la posicion: sign=+1 (largo) hacia abajo, sign=-1 hacia arriba
    LEVEL_FAVORABLE = ...  # un nivel, hacia el lado favorable: sign=+1 hacia arriba, sign=-1 hacia abajo
    FILL_WORSE = ...       # un precio de fill, contra la orden: sign=+1 (compra) hacia arriba, sign=-1 (venta) hacia abajo
    SPLIT = ...            # parte proporcional: HALF_EVEN

def quantize(value: Amount, step: Amount, rule: Rule, *, sign: int = +1) -> Amount:
    """Multiplo de `step` (que puede no ser potencia de 10: tick 0.5). `sign` es obligatorio en las tres reglas
    de nivel y de fill, y se rechaza en las demas. QTY, CHARGE y CREDIT levantan MoneyError con un valor negativo."""
def ratio(numerator: Amount, denominator: Amount, step: Amount, rule: Rule) -> Amount:
    """La unica division de dinero. Redondea al `step` con `rule`."""
def split(total: Amount, part: Amount, whole: Amount, step: Amount) -> Amount:
    """`total x part / whole` con Rule.SPLIT. Si `part == whole` devuelve `total` exacto (el cierre se lleva todo).
    MoneyError si `whole` es cero: quien llama decide antes que hacer con una tenencia vacia (D11)."""
def is_multiple(value: Amount, step: Amount) -> bool
```

`sign` significa cosas distintas en las reglas de nivel (el lado de la
**posicion**) y en `FILL_WORSE` (el lado de la **orden**): un stop de un largo
es una venta, y las dos lecturas dan "hacia abajo". Por eso son reglas con
nombre distinto y no una sola con un signo ambiguo (LA-V19).

`quantize`, `ratio` y `split` redondean a proposito y corren en un contexto
anidado propio, para que su redondeo no ensucie el de la corrida. Tres
cuidados que pidio el auditor (LA-V19):

- **Exigen `Decimal` en todas sus entradas** (`type(x) is Decimal`;
  `MoneyError` si no) y, al salir, **propagan `FloatOperation`** al contexto de
  la corrida: una igualdad con `float` dentro de un helper no puede perderse
  con el contexto anidado.
- **El producto intermedio de `ratio` y `split` se hace con `Inexact`
  atrapado**; solo la division final corre sin atrapar. Asi un producto que
  pasa de 40 digitos levanta en vez de redondearse callado (con valores
  reales no pasa: 21 digitos; las cuotas a 1e-18, 32 a 37).
- Los niveles que el venue guarda como entero pasan por `to_scaled`, que es
  exacto o levanta.

`FloatOperation` atrapado hace que `Decimal(0.1)`, `Decimal("1") < 0.5` y
`Decimal("1") + numpy.float64(1)` levanten dentro del motor. Lo que **no**
atrapa (LA-V4 y LA-V19, verificado por el auditor) y como se cubre:

| Agujero | Cobertura |
|---|---|
| `Decimal("0.1") == 0.1` devuelve `False` sin levantar; solo deja la bandera | `assert_clean_flags()` al final de `engine.backtest.run` y en el chequeo comun de los tests; los helpers propagan la bandera |
| Un producto que pasa de 40 digitos redondea callado | `Inexact` esta **atrapado** en el contexto de la corrida y en el producto intermedio de los helpers |
| `Decimal(str(x))`, `Decimal(int(x))`, `from_scaled(int(nivel_float))` lavan un `float` | `from_scaled` exige `type(value) is int`; el escaneo de abajo |
| `int(x)`, `math.floor`, `math.ceil`, `math.trunc`, `to_integral_value`, `%`, `divmod` y `//` sobre un `Decimal` truncan sin excepcion ni bandera (`round()` si levanta `Inexact`) | El escaneo de abajo los prohibe a todos; la unica puerta a entero es `to_scaled` |
| Fuera de `money_context()` no levanta nada y la precision es 28 | `Ledger.append` llama `require_money_context()`: tambien los tests del libro corren adentro |
| Un producto `int64` de numpy desborda callado | Los accesores de `ExactBars` devuelven `int` de Python; el volumen resampleado se verifica (D5, LA-V12) |

**El escaneo** (`test_no_float_in_money_paths`) prohibe, en `domain`, `venue`,
`ledger` y **todo** `engine` salvo el borde de salida a `float`
(`results.py`, `metrics.py`, `segments.py`): `float(`; `Decimal(` con un
argumento que no sea un literal de texto o entero; `round(`; `int(`; `//`;
el operador `%` (no el formateo de texto: el escaneo mira el arbol
sintactico); `divmod(`; `math.floor`, `math.ceil`, `math.trunc`;
`.to_integral_value(`; y `.quantize(`. Las excepciones son `domain/money.py`
(todas) y `domain/series.py` (`int(`, en los accesores de `ExactBars`). Una
version anterior dejaba afuera `engine/axes.py` (que calcula los niveles de la
escalera), `strategies.py` y `backtest.py`, y no escaneaba `//`.

Todo el motor corre adentro de `money_context()` (lo abre
`engine.backtest.run`).

### `domain/account.py` (D26, cambio d; F3.5)

```python
ACCOUNT_SLEEVE: Final[str] = "cuenta"   # sleeve reservado: dueño de la tenencia del activo de comisiones (D10, D11)

@dataclass(frozen=True, slots=True)
class AssetSpec:
    asset: str
    precision: Amount                # paso minimo del saldo de ese activo (1e-8 en Binance [VERIFICAR])

class AssetBook:
    """Precisiones por activo. Lo reciben el libro (Ledger) y el venue (dentro del SpecBook).
    Existe, en vez de un dict, para no ofrecer `.get(activo, default)`."""
    def __init__(self, specs: Iterable[AssetSpec]) -> None
    def precision(self, asset: str) -> Amount     # KeyError si no esta: nunca un valor por defecto
    def assets(self) -> frozenset[str]

# La foto de una cuenta, en tipos planos: lo que el libro compara contra el venue (D26, cambio b).
@dataclass(frozen=True, slots=True)
class WalletTotal:
    market: Market
    asset: str
    total: Amount                    # libre + bloqueado

@dataclass(frozen=True, slots=True)
class PositionFoot:
    instrument: InstrumentId
    qty: Amount                      # con signo: positiva larga, negativa corta
    margin: Amount                   # margen aislado
    entry_notional: Amount           # nocional de entrada de lo que queda abierto (LA-V20)

@dataclass(frozen=True, slots=True)
class AccountSnapshot:
    at: Instant
    wallets: tuple[WalletTotal, ...]         # todas las claves con saldo distinto de cero
    positions: tuple[PositionFoot, ...]      # solo USD-M: en spot la posicion es el saldo
```

Lo que la Fase 5 necesite comparar de mas (ordenes abiertas, operaciones)
entra ampliando `AccountSnapshot`, sin tocar la llamada del loop.

### `domain/series.py` (F2.4, F1.7, FM.5, D5, D12)

Estructuras de datos de mercado, sin logica de decision. Las usan el venue
simulado (que no puede importar `engine`) y el feed.

```python
@dataclass(frozen=True, slots=True)
class ExactBars:
    labels: np.ndarray        # int64 ms, apertura
    open: np.ndarray          # int64, 1e-8
    high: np.ndarray
    low: np.ndarray
    close: np.ndarray
    volume: np.ndarray | None # int64, 1e-8 del activo base (participacion, D4.2); None en series externas
    duration_ms: int
    @classmethod
    def from_scaled_frame(cls, frame: pd.DataFrame, duration_ms: int) -> ExactBars
        """Recibe la duracion, no el nombre del timeframe: `domain` no importa `data.timeframes` (DR-C13)."""
    def span(self, start: Instant, end: Instant) -> tuple[int, int]
        """Indices [i, j) de las velas con etiqueta en [start, end). Para bajar de una vela base a sus minutos."""
    def ohlc(self, i: int) -> tuple[int, int, int, int]
    def volume_sum(self, i: int, j: int) -> int
        """Los dos devuelven `int` de Python, nunca numpy.int64: es la frontera de los arreglos a la aritmetica."""

@dataclass(frozen=True, slots=True)
class FundingSeries:          # eventos reales (F1.7)
    at: np.ndarray            # int64 ms
    rate: np.ndarray          # int64, 1e-8
    mark_price: np.ndarray    # int64, 1e-8; -1 donde no hay (nunca un default 0)

@dataclass(frozen=True, slots=True)
class NoFunding:
    reason: str               # "spot" | "serie sin perpetuo (no_funding del pre-registro)"

@dataclass(frozen=True, slots=True)
class CashPart:
    sleeve: str
    amount: Amount

@dataclass(frozen=True, slots=True)
class ScheduledCash:
    ref: str                  # "schedule:<n>:<market>"; el venue lo copia en su evento y el loop busca las partes con el
    at: Instant               # siempre un cierre de vela base (LA-V23); el capital inicial, la apertura de la primera vela
    nominal_at: Instant       # la fecha programada, para el registro
    kind: Literal["deposit", "withdrawal"]
    market: Market
    asset: str
    amount: Amount            # total de esa billetera
    parts: tuple[CashPart, ...]   # por sleeve; suman `amount` exacto (D10). Las calcula engine/cash.py, una sola vez

@dataclass(frozen=True, slots=True)
class CashSchedule:           # FM.5
    movements: tuple[ScheduledCash, ...]   # ordenados por `at`; los de un mismo aporte comparten `at`
    def by_ref(self, ref: str) -> ScheduledCash        # KeyError si no esta

class MarketTape(Protocol):   # lo que el venue simulado necesita del mercado (DR-V5, DR-C3)
    def bars(self, instrument: InstrumentId) -> ExactBars                 # vela base de la estrategia
    def resolution(self, instrument: InstrumentId) -> ExactBars           # la serie con la que se resuelven sus ordenes en reposo (D7)
    def funding(self, instrument: InstrumentId) -> FundingSeries | NoFunding
```

`MarketTape` vive aca, y no en `venue/simulated.py`, porque lo usan el paso 13
(el feed historico lo cumple) y el venue simulado (paso 14): tiene que existir
antes que los dos. Es un protocolo aparte de `MarketFeed`: un feed de vivo no
tiene que implementar lo que solo consume el venue simulado.

### `venue/instruments.py` (F2.3, F2.5, F2.6, F2.7, DM2, D24)

```python
@dataclass(frozen=True, slots=True)
class MarginBracket:
    notional_cap: Amount   # tope de nocional del tramo (inclusive)
    mmr: Amount            # margen de mantenimiento, fraccion
    maint_amount: Amount   # `cum` de Binance
    max_leverage: int

@dataclass(frozen=True, slots=True)
class TrailingLimits:      # D18, DM2. Fracciones del precio
    step: Amount           # 0.001 en USD-M (callbackRate de 0,1%); 0.0001 en spot (1 bps) [VERIFICAR]
    minimum: Amount
    maximum: Amount

@dataclass(frozen=True, slots=True)
class InstrumentSpec:
    id: InstrumentId                 # de domain.types
    base: str
    quote: str
    tick_size: Amount
    step_size: Amount
    min_qty: Amount
    max_qty: Amount | None
    min_notional: Amount
    group: str                       # "crypto" | "gold" | "synthetic" (F4.6)
    brackets: tuple[MarginBracket, ...]   # vacio en spot
    trailing: TrailingLimits | None  # None: el instrumento no admite trailing
    valid_from_ms: Instant
    valid_to_ms: Instant | None
    source: str                      # "snapshot:<archivo>" | "manual:<fuente> <fecha>" | "neutral"

class SpecBook:
    def spec(self, instrument: InstrumentId, at: Instant) -> InstrumentSpec    # KeyError si no hay fila vigente
    @property
    def assets(self) -> AssetBook
    def instruments(self) -> frozenset[InstrumentId]
    @property
    def name(self) -> str                                                        # para el registro de la corrida
    @property
    def declarations(self) -> tuple[str, ...]      # "specs de 2026 aplicadas al pasado", "tramos de margen del 2026-10-08"...

def load_spec_book(instruments_yaml: Path, assets_yaml: Path) -> SpecBook
    """Valida tramos sin solape ni hueco, positivos, brackets crecientes, y que tick_size x step_size
    sea multiplo de la precision del quote (LA-B2). SpecError si no."""
def neutral_spec_book(instruments: Iterable[tuple[InstrumentId, str, str, str]]) -> SpecBook   # (id, base, quote, group); D24
def parse_exchange_info(payload: bytes, market: Market, *, source: str) -> list[InstrumentSpec]
    """F2.7: campo faltante o de tipo inesperado -> ExchangeInfoError. Nunca un default cero."""

class OrderRejected(Exception):   # rechazo ANTES de mandar (F2.6). No hereda de ValueError a proposito
    reason: RejectReason

class RejectReason(Enum):
    BELOW_MIN_NOTIONAL, BELOW_MIN_QTY, ABOVE_MAX_QTY, QTY_NOT_ON_STEP, PRICE_NOT_ON_TICK,
    UNKNOWN_INSTRUMENT, SHORT_NOT_ALLOWED, LEVERAGE_NOT_ALLOWED, LIQUIDATION_DISTANCE,
    INSUFFICIENT_BALANCE, INSUFFICIENT_MARGIN, DUPLICATE_CLIENT_ORDER_ID, REDUCE_ONLY_WOULD_INCREASE,
    WOULD_TRIGGER_IMMEDIATELY, INVALID_ORDER_LIST, TRAILING_OUT_OF_RANGE, UNSUPPORTED_ORDER_TYPE,
    POSITION_GONE          # la orden reducia una posicion que ya no existe (se liquido antes, D8)

def quantize_qty(spec: InstrumentSpec, qty: Amount) -> Amount                      # Rule.QTY
def quantize_price(spec: InstrumentSpec, price: Amount, rule: Rule, sign: int) -> Amount
def validate_order(spec: InstrumentSpec, qty: Amount, reference_price: Amount) -> None   # levanta OrderRejected
def validate_trailing(spec: InstrumentSpec, distance: Amount, resolution_ms: int) -> None
    """La unica copia de "cuando se puede poner un trailing" (D7, DR-V6): el instrumento lo admite, la distancia
    esta en su grilla y en su rango, y la serie con la que se resuelve es de 1 minuto. TRAILING_OUT_OF_RANGE o
    UNSUPPORTED_ORDER_TYPE. La llaman validate_run (antes del primer tick) y el venue (al recibir la orden)."""
def is_unsellable(spec: InstrumentSpec, qty: Amount, reference_price: Amount) -> bool
    """¿Esa cantidad no se puede vender? Bajo el paso, bajo la cantidad minima o bajo el nocional minimo.
    Pura. Es la unica definicion de "polvo" (LA-B1, LA-V13): la usan el traductor y el OrderManager."""
```

### `venue/margin.py` (FM.2, F4.8, D8)

Aritmetica de margen aislado, compartida por el riesgo (para validar la regla
de distancia antes de mandar) y por el venue simulado (para liquidar). Una sola
copia de la formula, y **el unico lugar que conoce el tope de 30%, el factor 3
y la condicion "a 1x no se aplica"** (DR-C14).

```python
MAX_STOP_OF_MARGIN: Final[Amount]     # 0.30: el stop no puede perder mas de 30% de lo puesto (D8)
LIQUIDATION_FACTOR: Final[int]        # 3: distancia del stop x 3 <= distancia a la liquidacion

class StopCheck(Enum): NOT_APPLICABLE, OK, MISSING_STOP, OVER_CAP, TOO_CLOSE_TO_LIQUIDATION

def stop_rule_applies(leverage: int) -> bool
    """La unica copia de "a 1x no se aplica": True con apalancamiento."""
def check_stop_config(leverage: int, stop_on_margin: Amount | None) -> StopCheck
    """Lo que se puede saber con la config sola (validate_run): hay stop y no pasa del tope."""
def bracket_for(spec: InstrumentSpec, notional: Amount) -> MarginBracket
def isolated_margin(notional: Amount, leverage: int, quote_precision: Amount) -> Amount   # Rule.CHARGE
def liquidation_price(spec: InstrumentSpec, sign: int, qty: Amount, entry_notional: Amount, margin: Amount) -> Amount
    """Recibe el nocional de entrada, no un precio medio (LA-V21). `margin` es el margen vigente: el venue la
    vuelve a llamar cada vez que el funding pagado lo baja (LA-B3)."""
def liquidation_distance(spec: InstrumentSpec, sign: int, qty: Amount, entry_notional: Amount, margin: Amount) -> Amount
    """|LP - EP| / EP, fraccion, con EP = entry_notional / qty."""
def check_stop(spec: InstrumentSpec, sign: int, leverage: int, qty: Amount, entry_notional: Amount, margin: Amount,
               stop_level: Amount | None) -> StopCheck
    """La regla entera con los numeros de una orden (risk.plan): tope de 30% sobre lo puesto y formula exacta
    con el tramo de ese nocional. NOT_APPLICABLE a 1x."""
def liquidation_fee(spec: InstrumentSpec, sign: int, qty: Amount, entry_notional: Amount, margin: Amount,
                    liq_price: Amount, quote_precision: Amount) -> tuple[Amount, Amount, Amount]
    """(quote_qty, realized_pnl, liquidation_fee), con realized_pnl == sign x (quote_qty - entry_notional),
    liquidation_fee == margin + realized_pnl y liquidation_fee >= 0. El cargo es el resto del margen (D8)."""
```

### `venue/cost.py` (F2.3, F3.6, F4.9, D11, D13)

```python
Liquidity = Literal["maker", "taker"]

@dataclass(frozen=True, slots=True)
class CostModel:               # ya resuelto para UN instrumento (mercado + excepcion por par)
    maker: Amount              # fraccion del nocional
    taker: Amount
    fee_asset: Literal["quote", "received"]   # D11; usdm_perp solo "quote"
    slippage_bps: Amount       # ordenes de mercado (D4.1)
    pays_funding: bool         # spot False, usdm_perp True (FM.6)

class CostBook:                # un escenario
    name: str
    as_of: str                 # fecha de la tabla
    source: str
    declarations: tuple[str, ...]     # lo que el escenario aproxima ("descuento BNB cobrado en la moneda de la cuenta")
    def model(self, instrument: InstrumentId) -> CostModel
        """El valor del mercado con la excepcion de ese (mercado, simbolo) encima, si la hay (D13)."""
    def overrides(self) -> frozenset[InstrumentId]

def load_cost_scenarios(path: Path) -> dict[str, CostBook]
def commission(cost: CostModel, liquidity: Liquidity, quote_qty: Amount, fill_qty: Amount,
               side_sign: int, spec: InstrumentSpec, assets: AssetBook) -> tuple[str, Amount]
    """(activo, monto). Spot con `received`: en base si compra (tasa x cantidad), en quote si vende.
    Rule.CHARGE a la precision del activo. Monto cero es valido (promo maker)."""
def entry_fee_rate_in_quote(cost: CostModel, side_sign: int, market: Market, liquidity: Liquidity) -> Amount
    """El `c` de la formula de tamaño de DM4: la tasa si la comision de esa entrada se cobra en quote, 0 si no."""
```

`F2.3` pide en el modelo de costos tambien nocional minimo, cantidad minima y
pasos: viven en `InstrumentSpec` porque son por instrumento y cambian con la
fecha. La tabla de trazabilidad lo marca.

### `venue/base.py` (F2.1, F2.2 en la firma, F2.4, F2.7, D29, D33, restriccion 3)

La interfaz definitiva. `SimulatedVenue` la implementa entera; `BinanceSpot` y
`BinanceUsdm` (Fase 4) la van a implementar sin que el loop cambie.

**Regla para toda implementacion (D33): un venue no decide.** Una operacion
que no termina bien sale como un ack o un `VenueOrderUpdate` con su motivo.
Ningun venue reintenta, recoloca ni cierra una posicion por su cuenta.

```python
class OrderType(Enum): MARKET, LIMIT, STOP_MARKET, TRAILING_STOP
class TimeInForce(Enum): GTC, IOC
class OrderStatus(Enum): NEW, PARTIALLY_FILLED, FILLED, CANCELED, EXPIRED, REJECTED

@dataclass(frozen=True, slots=True)
class OrderRequest:
    client_order_id: str
    instrument: InstrumentId
    side_sign: int                        # +1 compra, -1 venta
    type: OrderType
    qty: Amount | None                    # exactamente uno de qty, quote_amount y close_position
    quote_amount: Amount | None           # solo MARKET de compra en spot (D19)
    close_position: bool                  # la cantidad es la posicion entera al disparar; solo en patas de proteccion (D29)
    price: Amount | None                  # LIMIT
    trigger_price: Amount | None          # STOP_MARKET: nivel de disparo. TRAILING_STOP: precio de activacion (None: activa al quedar en reposo)
    trail_distance: Amount | None         # TRAILING_STOP: fraccion del precio (0.01 = 1%)
    time_in_force: TimeInForce
    reduce_only: bool
    post_only: bool                       # take profit maker
    attached: AttachedProtection | None   # proteccion que nace con el fill de esta entrada (D29)
    # Sin `leverage` (es del simbolo: set_leverage) y sin `tag` (no viaja al exchange: lo guarda el OrderManager). DR-V4

@dataclass(frozen=True, slots=True)
class OrderList:                          # el grupo de proteccion de una posicion. En spot bloquea el saldo una sola vez
    list_id: str                          # deterministico (D17)
    instrument: InstrumentId
    legs: tuple[OrderRequest, ...]        # 1 o 2, reduce_only, mismo side_sign; a lo sumo una del lado adverso
                                          # (STOP_MARKET) y una del favorable (LIMIT o TRAILING_STOP)
    linked_entries: tuple[str, ...]       # client_order_id de ordenes de ENTRADA en reposo (escalones) que el venue
                                          # cancela cuando una pata de la lista deja plana la posicion (D29, D37)

@dataclass(frozen=True, slots=True)
class AttachedLeg:                        # pata relativa al fill de la entrada
    type: OrderType                       # STOP_MARKET, LIMIT o TRAILING_STOP
    offset: Amount | None                 # fraccion del precio del fill: contra el fill (stop) o a favor (limite, activacion)
    level: Amount | None                  # nivel absoluto (el stop de una escalera, D37). Exactamente uno de offset y level
    trail_distance: Amount | None
    rule: Rule                            # LEVEL_ADVERSE o LEVEL_FAVORABLE
    client_order_id: str
    post_only: bool

@dataclass(frozen=True, slots=True)
class AttachedProtection:
    list_id: str
    legs: tuple[AttachedLeg, ...]         # mismas reglas que OrderList; todas con close_position
    linked_entries: tuple[str, ...]

@dataclass(frozen=True, slots=True)
class OrderAck:
    client_order_id: str
    status: OrderStatus
    reject_reason: RejectReason | None
    at: Instant

@dataclass(frozen=True, slots=True)
class OrderListAck:
    list_id: str
    legs: tuple[OrderAck, ...]            # una lista entra entera o no entra

class ReplaceOutcome(Enum):               # los tres resultados de reemplazar una lista (D33)
    REPLACED                              # la nueva esta en reposo y la vieja no
    REJECTED_OLD_INTACT                   # la nueva no entro; la vieja sigue en reposo
    REJECTED_OLD_LOST                     # la nueva no entro y la vieja ya no esta: la posicion quedo sin proteccion

@dataclass(frozen=True, slots=True)
class ReplaceAck:
    old_list_id: str
    outcome: ReplaceOutcome
    new: OrderListAck | None              # None si la nueva no entro
    reason: RejectReason | None
    at: Instant

@dataclass(frozen=True, slots=True)
class LeverageAck:
    instrument: InstrumentId
    leverage: int                         # el vigente despues de la llamada
    accepted: bool
    reason: RejectReason | None
    at: Instant

@dataclass(frozen=True, slots=True)
class OrderState:                         # campos planos: lo que un exchange puede devolver de una orden (DR-V4)
    client_order_id: str
    list_id: str | None
    instrument: InstrumentId
    side_sign: int
    type: OrderType
    status: OrderStatus
    qty: Amount | None                    # None en una orden por monto o con close_position
    filled_qty: Amount
    avg_price: Amount | None
    price: Amount | None
    trigger_price: Amount | None
    trail_distance: Amount | None
    reduce_only: bool
    close_position: bool
    trailing_active: bool
    trailing_extreme: Amount | None       # maximo (o minimo) seguido por un trailing activo
    updated_at: Instant

# Lo que el venue reporta. Todo Decimal, todo con hora real, todo con el flujo de dinero (D26, cambio a).
# Ningun evento lleva la fase del simulador ni datos que solo existen en el: el orden es `seq` (DR-V4).
@dataclass(frozen=True, slots=True)
class VenueFill:
    seq: int                               # orden de emision, estrictamente creciente por venue
    trade_id: str
    client_order_id: str
    instrument: InstrumentId
    side_sign: int
    qty: Amount
    price: Amount
    quote_qty: Amount                      # monto en quote del fill, ya redondeado (DM1). Binance: quoteQty
    realized_pnl: Amount                   # USD-M: PnL realizado de este fill, con signo; 0 si abre o aumenta. Spot: 0
    margin_delta: Amount                   # USD-M: variacion del margen aislado (+ al abrir, - al reducir). Spot: 0
    commission: Amount                     # >= 0
    commission_asset: str
    liquidity: Liquidity
    order_qty: Amount | None               # None en una orden por monto o con close_position
    order_quote_amount: Amount | None
    order_filled: bool                     # con este fill la orden quedo FILLED (antes `is_last`, que chocaba con Tick.is_last: DR-C15)
    at: Instant

@dataclass(frozen=True, slots=True)
class VenueFunding:
    seq: int; instrument: InstrumentId; rate: Amount; reference_price: Amount
    wallet_flow: Amount                    # flujo de la billetera CON SIGNO: negativo = se pago (D12, LA-V6)
    margin_delta: Amount                   # lo que salio del margen aislado. Si se pago: wallet_flow <= margin_delta <= 0
                                           # (el excedente salio de la caja libre, D8). Si se cobro: 0
    asset: str; at: Instant

@dataclass(frozen=True, slots=True)
class VenueLiquidation:
    seq: int; trade_id: str; instrument: InstrumentId; qty: Amount; price: Amount; quote_qty: Amount
    realized_pnl: Amount                   # con signo. Casi siempre negativo; puede ser positivo si el funding ya se comio el margen (D8)
    liquidation_fee: Amount                # >= 0: el resto del margen (D8, LA-V11)
    margin_delta: Amount                   # - todo el margen que quedaba
    at: Instant

@dataclass(frozen=True, slots=True)
class VenueCashMovement:
    seq: int; kind: Literal["deposit", "withdrawal"]; market: Market; asset: str; amount: Amount
    ref: str                               # el `ref` del calendario de aportes; el venue no sabe de sleeves (D10, D15)
    at: Instant
@dataclass(frozen=True, slots=True)
class VenueOrderUpdate:                    # todo cambio de estado de una orden que no es un fill: rechazo, cancelacion, vencimiento
    seq: int; client_order_id: str; list_id: str | None; status: OrderStatus; reason: RejectReason | None; at: Instant

VenueEvent: TypeAlias = VenueFill | VenueFunding | VenueLiquidation | VenueCashMovement | VenueOrderUpdate

@dataclass(frozen=True, slots=True)
class VenueBalance: market: Market; asset: str; free: Amount; locked: Amount      # locked: bloqueado por ordenes en reposo o margen (USD-M)
@dataclass(frozen=True, slots=True)
class VenuePosition: instrument: InstrumentId; qty: Amount; entry_notional: Amount
                     margin: Amount; liquidation_price: Amount | None; leverage: int        # qty con signo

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
    # Listas de proteccion (D29):
    @abstractmethod
    def place_order_list(self, order_list: OrderList) -> OrderListAck
    @abstractmethod
    def cancel_order_list(self, instrument: InstrumentId, list_id: str) -> OrderListAck
    @abstractmethod
    def replace_order_list(self, instrument: InstrumentId, list_id: str, new: OrderList) -> ReplaceAck
        """Mover una pata de una lista: saca `list_id` y coloca `new`. Dice cual de los tres resultados ocurrio.
        El simulado es atomico (nunca REJECTED_OLD_LOST). En Binance son dos llamadas (Fase 4)."""
    # Lo que el loop necesita ademas:
    @abstractmethod
    def poll(self, now: Instant) -> list[VenueEvent]
        """Todo lo que le paso a la cuenta y todavia no se informo, hasta `now`, en orden de `seq`, una sola vez.
        El loop lo llama una vez por tick, al empezar, y una vez mas al cerrar la corrida (D7, D14)."""
    @abstractmethod
    def set_leverage(self, instrument: InstrumentId, leverage: int) -> LeverageAck
        """El apalancamiento es del simbolo (D29). El loop lo llama una vez por instrumento de USD-M, antes del
        primer tick. Rige para los fills que abren o aumentan despues de la llamada."""
    @property
    @abstractmethod
    def specs(self) -> SpecBook

def build_client_order_id(account: str, strategy_id: str, instrument: InstrumentId, decision_at: Instant,
                          intent: str, leg: int = 0, complement: int = 0) -> str   # D17
def build_list_id(account: str, strategy_id: str, instrument: InstrumentId, decision_at: Instant, leg: int = 0) -> str
def attached_level(fill_price: Amount, leg: AttachedLeg, sign: int, spec: InstrumentSpec) -> Amount
    """Nivel de una pata relativa: fill x (1 - sign x offset) para el stop, fill x (1 + sign x offset) para el limite
    y la activacion, cuantizado al tick. Una sola copia: la usan el venue simulado y el adaptador de Binance (Fase 4)."""
def would_trigger_immediately(sign: int, stop_level: Amount, last_price: Amount) -> bool
    """¿Un stop en `stop_level` para una posicion de lado `sign` dispararia ya contra `last_price`? No queda
    estrictamente del lado protector. UNA sola copia (DR-V11): la usan exits.combine y validate_order_list."""
def validate_order_list(order_list: OrderList, last_price: Amount, spec: InstrumentSpec, resolution_ms: int) -> None
    """INVALID_ORDER_LIST / WOULD_TRIGGER_IMMEDIATELY / TRAILING_OUT_OF_RANGE / UNSUPPORTED_ORDER_TYPE, antes de mandar (F2.6)."""
def account_snapshot(venue: Venue, at: Instant) -> AccountSnapshot
    """balances() y positions() en tipos de `domain`: total = free + locked. Lo usa el loop para el Reconciler (D26)."""
```

Sobre el orden: el orden total de los eventos es `seq`, y su hora (`at`) es no
decreciente. `poll` nunca devuelve dos veces el mismo evento ni saltea uno: el
`Reconciler` lo veria en el tick (D26).

Lo que salio de la interfaz respecto de la primera version, y por que, esta
en D29 (fases, `OrderTag`, precio de referencia y marca de hueco,
`OrderRequest.leverage`, `transfer`).

### `venue/simulated.py` (F4.3, F4.7, F4.9, F4.10, F4.11, FM.6, D4.1, D4.2, D7, D8, D12, D19, D20, D29, D35)

```python
class Phase(IntEnum): INTRABAR = 0; CASH = 1; DECISION = 2; OPEN_FILL = 3; FUNDING = 4
    # D7. PRIVADO de este modulo: no esta en venue/base.py ni en ningun evento (DR-V4).

class FillModel(ABC):                       # catalogo, D4.1. Precios en enteros 1e-8 (los de ExactBars)
    name: str
    @abstractmethod
    def limit_reached(self, sign: int, level: int, reached: int, tick: int) -> bool
        """¿El tramo que llega a `reached` llena un limite en `level`? Optimista: toca. Pesimista: atraviesa."""
    @abstractmethod
    def stop_price(self, sign: int, level: int, tick: int, *, jumped_open: int | None) -> int
        """Precio de un stop o trailing disparado: su nivel, o la apertura si la vela salto el nivel; con el
        empeoramiento del modo. El venue convierte a Decimal al emitir el fill."""

class OptimisticFill(FillModel): ...
class PessimisticFill(FillModel):
    def __init__(self, penetration_bps: Amount, stop_slippage_bps: Amount) -> None
FILL_MODELS: Mapping[str, Callable[..., FillModel]]          # "optimistic", "pessimistic"

def bar_path(sign: int, open_: int, high: int, low: int, close: int) -> tuple[int, int, int, int]
    """Los cuatro puntos en orden (D7): apertura, extremo adverso al lado `sign`, extremo favorable, cierre.
    `sign` es el lado de la posicion, o el que abririan las ordenes de entrada en reposo."""

class FundingPricing(ABC):                   # catalogo, D12
    @abstractmethod
    def reference_price(self, instrument: InstrumentId, event_index: int, tape: MarketTape) -> Amount
class CandleOpenPricing(FundingPricing): ...
class MarkPricePricing(FundingPricing): ...
FUNDING_PRICINGS: Mapping[str, Callable[[], FundingPricing]]   # "candle_open", "mark_price" (DR-V14)

@dataclass(frozen=True, slots=True)
class ParticipationCap:
    fraction: Amount                         # D4.2
    window_ms: int                           # ventana ANTERIOR a la apertura de la vela del fill (LA-V24)
    no_volume: frozenset[InstrumentId]       # los que la corrida nombro como "sin volumen, sin tope" (DR-B2)

@dataclass(frozen=True, slots=True)
class SimFillDetail:                         # lo que el modelo sabe de un fill y un exchange real no informa (DR-V4)
    reference_price: Amount                  # precio de la vela que uso el modelo (apertura o nivel), antes de slippage y tick
    after_gap: bool

class SimulatedVenue(Venue):
    def __init__(
        self,
        tape: MarketTape,                    # bars, resolution y funding por instrumento (domain/series.py)
        specs: SpecBook,
        costs: CostBook,
        fill_model: FillModel,
        *,
        funding_pricing: FundingPricing,
        cash_schedule: CashSchedule,
        participation: ParticipationCap | None,
        pockets: Mapping[InstrumentId, str],  # de que bolsillo (sleeve) es cada instrumento (D35)
        account: str,
    ) -> None
    # implementa Venue entero; ademas, solo para tests y para el reporte:
    def counters(self) -> Mapping[str, int]  # rechazos por motivo, fills despues de hueco, parciales, liquidaciones,
                                             # funding_liquidations, liq_before_stop, stop_rule_eroded (D8),
                                             # stop_tp_same_bar, descensos a 1m, ambiguous_bar_order
    def declarations(self) -> tuple[str, ...]  # con que serie se resolvio cada instrumento, cuales corrieron sin tope, etc.
    def fill_details(self) -> Mapping[str, SimFillDetail]       # por trade_id
    def pocket_balances(self) -> Mapping[tuple[str, Market, str], Amount]   # (bolsillo, mercado, activo) -> libre + bloqueado
```

No hay catalogo de resoluciones (DR-V6): la serie con la que se resuelve cada
instrumento es un dato que trae la cinta (`tape.resolution(i)`), y el venue
tiene una sola regla para cualquier serie. Que la serie sea de 1 minuto o la
vela base lo decidio la corrida, por escrito (D7).

Responsabilidades internas (privadas, cada una con su test):

- **Llevar la cuenta del exchange simulado**: saldos libres y bloqueados
  (**por bolsillo**, D35), posiciones, margen, nocional de entrada y `LP`. Es
  la "fuente de verdad" contra la que el libro se compara en cada vela (D26);
  el libro no la lee, y el venue no lee el libro.
- **Calcular una sola vez el dinero de cada ejecucion** (`quote_qty`,
  comision, `realized_pnl`, `margin_delta`), con las reglas de DM1, aplicarlo
  a su cuenta e informarlo en el evento.
- **Responder a `poll(now)`**: procesa, en orden de clave, todo lo pendiente
  anterior a la decision de `now` (D7). Lo que el loop manda despues, en ese
  tick, queda para la llamada del tick siguiente. Una segunda llamada con el
  mismo `now` (el `poll` de cierre de la corrida) llena al ultimo cierre las
  ordenes de mercado que quedaron sin vela siguiente (D14).
- **Llenar `OPEN_FILL`**: mercado en la apertura de la vela base, con
  slippage; compras spot por monto; rechazo por saldo o margen **del
  bolsillo**. **Antes de llenar**, si la apertura ya paso la liquidacion de la
  posicion que existe en el instrumento, liquidar primero; lo que reducia esa
  posicion vence con `POSITION_GONE` (D8, LA-B6b).
- **Resolver las ordenes en reposo** con la serie de resolucion del
  instrumento, en cuatro puntos (`bar_path`) y con las seis reglas de D7, con
  el descenso perezoso desde la vela base (y la liquidacion de despues del
  funding de esa vela en el chequeo previo, LA-V15). Listas: al llenar una
  pata, cancela la otra y, si la posicion quedo plana, sus `linked_entries`.
  `close_position`: la cantidad es la de la posicion al disparar. Patas
  `attached`: quedan en reposo al llenar la entrada, en la misma vela.
- **Trailing**: activacion, extremo seguido y disparo, punto por punto.
- **Liquidar** (D8) en el punto donde el recorrido alcanza `LP`, y
  **recalcular `LP`** cuando un funding pagado baja el margen.
- **Aplicar `FUNDING`** en su timestamp, intercalado por hora con los fills
  de las velas de resolucion. Si el pago supera el margen, el excedente sale
  de la caja libre del bolsillo, y si no alcanza, liquida (D8, LA-B6a).
- **Emitir los aportes** del `CashSchedule`, con su `ref`, y acreditar cada
  parte en su bolsillo.
- **Rechazar como rechazaria Binance** (D29; FM.6).
- **Llenar al ultimo cierre** las ordenes de mercado que quedan sin vela
  siguiente (D14).
- **Nunca emitir un ajuste** ni corregir su propia cuenta (D26, cambio e).
- **Nunca fallar a proposito**: el venue simulado no simula fallas de Binance
  (D33). Las fallas de los tests las finge un envoltorio.

### `ledger/events.py` (F3.1, F3.2, F3.6, F3.7, F3.11, D26)

Eventos inmutables. Son **hechos**, no estado: el libro los interpreta. Cada
evento trae **el flujo de dinero que informo el venue** (D26, cambio a): el
libro no vuelve a multiplicar cantidad por precio para mover un saldo.

```python
VALUATION_RULES_VERSION: Final[int] = 1    # la regla con la que el libro valua una comision es parte del formato
                                           # del diario (matiz ii del auditor): la Fase 5 la guarda con cada diario

@dataclass(frozen=True, slots=True)
class EventHeader:
    seq: int                 # lo asigna el diario; orden de la verdad (no el timestamp)
    at: Instant              # hora real del hecho; puede venir desordenada (F3.12)
    account: str
    sleeve: str              # domain.account.ACCOUNT_SLEEVE para lo que es de la cuenta y no de una estrategia (D11)
    strategy_id: str | None
    source: str              # client_order_id, trade_id, "funding:<symbol>:<ms>", "schedule:<n>:<market>"...

@dataclass(frozen=True, slots=True) class Deposit:      header; market: Market; asset: str; amount: Amount; valued_quote: Amount
                                                         units: Amount                # cuotas emitidas, >= 0 (D15, LA-V22)
@dataclass(frozen=True, slots=True) class Withdrawal:   header; market: Market; asset: str; amount: Amount; valued_quote: Amount
                                                         units: Amount                # cuotas rescatadas, >= 0
@dataclass(frozen=True, slots=True) class Transfer:     header; asset: str; amount: Amount; from_market: Market; to_market: Market
@dataclass(frozen=True, slots=True) class Fill:         header; instrument: InstrumentId; base: str; quote: str
                                                         side_sign: int; qty: Amount; price: Amount
                                                         quote_qty: Amount            # monto en quote del fill, del venue
                                                         realized_pnl: Amount         # USD-M, con signo, del venue; 0 en spot y al abrir
                                                         margin_delta: Amount         # USD-M, del venue; 0 en spot
                                                         role: FillRole; liquidity: str; trade_id: str
                                                         order_qty: Amount | None; order_quote_amount: Amount | None
                                                         order_filled: bool           # con este fill la orden quedo llena
@dataclass(frozen=True, slots=True) class Commission:   header; fill_trade_id: str; market: Market; asset: str; amount: Amount   # >= 0; cero es valido
@dataclass(frozen=True, slots=True) class FundingPayment: header; instrument: InstrumentId; rate: Amount; reference_price: Amount
                                                         wallet_flow: Amount          # CON SIGNO: negativo = se pago (D12)
                                                         margin_delta: Amount         # si se pago: wallet_flow <= margin_delta <= 0 (D8)
                                                         asset: str
@dataclass(frozen=True, slots=True) class Liquidation:  header; instrument: InstrumentId; qty: Amount; price: Amount; quote_qty: Amount
                                                         realized_pnl: Amount; liquidation_fee: Amount; margin_delta: Amount; trade_id: str
@dataclass(frozen=True, slots=True) class Adjustment:   header; market: Market; asset: str; amount: Amount; valued_quote: Amount
                                                         reason: str; finding_id: str  # hallazgo de conciliacion que lo justifica (Fase 5)

class FillRole(Enum): OPEN, INCREASE, REDUCE, CLOSE      # F3.2: apertura, cierre; "parcial" = la orden no quedo llena
LedgerEvent: TypeAlias = Deposit | Withdrawal | Transfer | Fill | Commission | FundingPayment | Liquidation | Adjustment
```

- `Fill.instrument` es el `InstrumentId` de `domain` (DR-V9), y **el activo
  base y el quote viajan en el evento**: `flows` los necesita para mover los
  dos saldos de un fill spot, y tiene que seguir siendo funcion pura del
  evento (D26). El libro sigue sin importar `venue`.
- **Ejecucion parcial** (F3.2) no es un tipo aparte: es un `Fill` con
  `order_filled = false`; la parcial de una parcial es otro `Fill` del mismo
  `client_order_id`. Antes eso se leia de `order_qty` y, en una orden por
  monto o con `close_position` (donde `order_qty` es `None`), de un texto
  dentro de `header.source`: ahora es un campo.
- **Comision** es un evento aparte, con su activo (F3.6): una comision en
  BTC, otra en USDT y otra en BNB son tres asientos distintos (4.2). Su valor
  en la moneda de la cuenta **no viaja en el evento**: lo deriva el libro del
  propio diario (igual al monto si es la moneda de la cuenta; monto por precio
  del fill si es el activo base; a costo de la tenencia si es un tercer
  activo). Esa regla es parte del formato del diario
  (`VALUATION_RULES_VERSION`). Una comision de monto cero se asienta igual
  (F3.11). Su sleeve tiene que ser el de su `Fill`.
- `valued_quote` de un `Deposit`, `Withdrawal` o `Adjustment` es su valor en
  la moneda de la cuenta: igual a `amount` si el activo **es** la moneda de la
  cuenta (el libro lo exige), y dato externo obligatorio si no (el deposito de
  BNB de la tenencia). En esta fase el unico deposito en otro activo que el
  libro acepta es el de una tenencia de la cuenta (sleeve `cuenta`).
- `units` de un `Deposit` o `Withdrawal` son las cuotas que ese movimiento
  emitio o rescato. Las calcula el loop con la valuacion de ese tick y el
  libro las acumula: asi las cuotas salen del diario (D15).
- `realized_pnl` de una `Liquidation` es el PnL al precio de liquidacion y
  `liquidation_fee` el resto del margen: `realized_pnl - liquidation_fee ==
  margin_delta` (se pierde todo el margen que quedaba). `realized_pnl` puede
  ser positivo (D8).
- Campos fiscales (F3.11): fecha (`at`), par (`instrument`), cantidad, precio,
  comision y su activo estan en `Fill` + `Commission`, unidos por `trade_id`.
- **Un fill que cruza cero no existe**: dar vuelta una posicion son dos fills
  (`CLOSE` y `OPEN`). El venue simulado nunca emite uno solo, y el libro lo
  rechaza. El adaptador de la Fase 4 tiene que partir un fill de Binance que
  cruce cero en modo one-way (seccion 9).

### `ledger/journal.py` (F3.1, LA-V7)

```python
class Journal(Protocol):
    def append(self, event: LedgerEvent) -> LedgerEvent       # devuelve el evento con `seq` asignado
    def append_batch(self, events: Sequence[LedgerEvent]) -> tuple[LedgerEvent, ...]
        """Alta atomica: entran todos, con `seq` consecutivos, o ninguno (LA-V7)."""
    def __iter__(self) -> Iterator[LedgerEvent]
    def since(self, seq: int) -> Iterator[LedgerEvent]
    def __len__(self) -> int

class MemoryJournal(Journal):
    """Lista append-only. No hay metodos de edicion ni de borrado. `seq` empieza en 1 y es denso."""
```

La Fase 5 agrega `SqliteJournal(Journal)` sin tocar el libro ni el loop; su
`append_batch` es una transaccion.

### `ledger/book.py` y `ledger/invariants.py` (F3.3, F3.4, F3.5, F3.12, restricciones 1 a 3 del bloque F3)

```python
class LedgerError(Exception)          # evento rechazado por el libro. No hereda de ValueError

@dataclass(frozen=True, slots=True)
class PositionView:
    instrument: InstrumentId
    base: str
    quote: str
    strategy_id: str                 # el dueño (D9)
    sleeve: str
    side_sign: int
    qty: Amount                      # SIN signo. Spot: saldo neto del activo base (LA-B1). USD-M: cantidad.
                                     # La cantidad con signo es side_sign x qty (LA-V25)
    cost_basis: Amount               # spot: lo pagado por lo que se tiene. USD-M: 0
    entry_notional: Amount           # USD-M: nocional de entrada de lo que queda abierto. Spot: 0
    margin: Amount                   # USD-M: margen aislado, suma de los margin_delta. Spot: 0
    is_open: bool                    # False: viaje cerrado con residuo (polvo), LA-B1
    round_trip: int
    opened_at: Instant

@dataclass(frozen=True, slots=True)
class HoldingView:  market: Market; asset: str; qty: Amount; cost_basis: Amount      # tenencia de la cuenta (D11)
@dataclass(frozen=True, slots=True)
class PnlTotals:    deposits_net: Amount; realized: Amount; commissions: Amount; liquidation_fees: Amount
                    funding_paid: Amount; adjustments: Amount

class Book:
    """Proyeccion del diario. Solo cambia por `apply`. Recomputable desde cero (F3.3)."""
    def apply(self, event: LedgerEvent) -> None                 # valida contra el estado; LedgerError si no corresponde
    def balance(self, market: Market, asset: str) -> Amount
    def sleeve_balance(self, sleeve: str, market: Market, asset: str) -> Amount
    def position(self, instrument: InstrumentId) -> PositionView | None
    def positions(self) -> list[PositionView]
    def holding(self, market: Market, asset: str) -> HoldingView | None
    def totals(self, sleeve: str | None = None) -> PnlTotals
    def capital(self, sleeve: str | None = None) -> Amount       # capital a valor de libro: el lado derecho de I2
    def units(self) -> Amount                                     # cuotas emitidas menos rescatadas (D15)
    def mark(self, prices: Mapping[InstrumentId, Amount]) -> Valuation
        """Equity MTM, total y por sleeve. Las tenencias de la cuenta valen a su costo base (D11)."""
    def snapshot(self) -> BookSnapshot                            # inmutable, para decisiones y tests

class AdjustmentPolicy(ABC):                                     # D26, cambio e
    @abstractmethod
    def admit(self, adjustment: Adjustment, book: Book) -> None  # levanta si no corresponde
class ForbidAdjustments(AdjustmentPolicy): ...                   # backtest: todo Adjustment es LedgerError

class Ledger:
    """Diario + libro + invariantes. Es lo que recibe el loop (F4.1)."""
    def __init__(self, journal: Journal, assets: AssetBook, *, account_quote: str,
                 adjustments: AdjustmentPolicy) -> None          # las invariantes se asertan siempre: no hay forma de apagarlas
    def append(self, event: LedgerEvent) -> LedgerEvent
        """require_money_context(); aplica al libro; asierta I1 a I6 (I6c contra el estado anterior); y recien
        ahi agrega al diario (seccion 10)."""
    def append_batch(self, events: Sequence[LedgerEvent]) -> tuple[LedgerEvent, ...]
        """Aplica todos, asierta despues de cada uno, y agrega al diario con Journal.append_batch. Si uno falla,
        no entra ninguno, y el libro Y EL TALLY se reproyectan desde el diario (LA-V25)."""
    @property
    def book(self) -> Book
    @property
    def journal(self) -> Journal
    @classmethod
    def replay(cls, journal: Journal, assets: AssetBook, *, account_quote: str,
               adjustments: AdjustmentPolicy) -> Ledger          # reconstruccion (F3.3, base de F3.10)

# invariants.py
class InvariantViolation(Exception):   # no hereda de ValueError ni de AssertionError (`-O` no la borra)
def flows(event: LedgerEvent) -> tuple[tuple[Market, str, Amount], ...]
    """Los movimientos de saldo de un evento. Funcion PURA del evento: no lee el libro (D26, cambio a)."""
class Tally:                                    # el acumulado independiente de I1; lo lleva el Ledger, no el Book
    def add(self, event: LedgerEvent) -> None
    def balance(self, market: Market, asset: str) -> Amount
def check_conservation(book: Book, tally: Tally) -> None   # I1
def check_pnl_identity(book: Book) -> None                 # I2, por sleeve y total
def check_no_negative(book: Book) -> None                  # I3, incluye margen >= 0 y caja USD-M >= suma de margenes
def check_positions(book: Book) -> None                    # I4
def check_sleeves(book: Book) -> None                      # I5
def check_content(book: Book, assets: AssetBook) -> None   # I6 a, b y d
def check_unit_cost_step(before: PositionView | None, event: LedgerEvent, after: PositionView | None,
                         assets: AssetBook) -> None        # I6c: el costo unitario se movio como ese asiento permite
def check_all(book: Book, tally: Tally, assets: AssetBook) -> None   # I1 a I6 salvo I6c, que necesita el antes
```

`flows`, evento por evento (lo que hace que sea pura):

| Evento | Movimientos |
|---|---|
| `Deposit` / `Withdrawal` | `(market, asset, ±amount)` |
| `Transfer` | `(from_market, asset, -amount)`, `(to_market, asset, +amount)` |
| `Fill` spot | `(spot, quote, -side_sign x quote_qty)`, `(spot, base, +side_sign x qty)`, con `base` y `quote` del evento |
| `Fill` USD-M | `(usdm_perp, quote, +realized_pnl)` |
| `Commission` | `(market, asset, -amount)` |
| `FundingPayment` | `(usdm_perp, asset, +wallet_flow)` |
| `Liquidation` | `(usdm_perp, quote, realized_pnl - liquidation_fee)` |
| `Adjustment` | `(market, asset, +amount)` |

### `ledger/reconcile.py` (D26, cambio b; enganche de F3.8 y F3.9)

```python
class ReconciliationError(Exception)            # no hereda de ValueError

@dataclass(frozen=True, slots=True)
class Divergence:
    kind: Literal["wallet", "position_qty", "position_margin", "position_entry_notional"]   # LA-V20
    key: tuple[str, ...]                        # (market, asset) o (market, symbol)
    book: Amount | None                         # None: el libro no tiene esa clave
    external: Amount | None                     # None: el venue no la tiene

def diff(book: Book, external: AccountSnapshot) -> tuple[Divergence, ...]
    """Pura. Compara la union de claves de los dos lados: una clave que falta de un lado con saldo distinto
    de cero del otro ES una divergencia."""

class Reconciler(ABC):                          # la pieza que el loop recibe inyectada
    @abstractmethod
    def check(self, book: Book, external: AccountSnapshot) -> None

class ExactReconciler(Reconciler):
    """Tolerancia cero: cualquier Divergence levanta ReconciliationError con la lista completa. Backtest."""
```

La Fase 5 agrega en este mismo archivo el `Reconciler` con tolerancia por
activo, ordenes abiertas y operaciones (F3.8), y el halt (F3.9). El loop no
cambia.

### `engine/clock.py` (F4.1, restriccion 3 del bloque F4)

```python
@dataclass(frozen=True, slots=True)
class Tick:
    at: Instant          # cierre de una o mas velas base
    closing: tuple[InstrumentId, ...]   # que instrumentos cierran vela base en `at`
    is_last: bool        # ultimo tick de la corrida (D14). WallClock nunca lo emite

class Clock(ABC):
    @abstractmethod
    def ticks(self) -> Iterator[Tick]

class HistoricalClock(Clock):
    def __init__(self, bars: Mapping[InstrumentId, ExactBars], *, trade_start: Instant, end: Instant) -> None
    """Union ordenada de los cierres de vela base de todos los instrumentos, desde la primera
    vela con etiqueta >= trade_start (M6). Salta las velas base que no existen (D20)."""
    def closes(self) -> np.ndarray       # los instantes de todos los ticks; los usa el calendario de aportes (D15)
```

El reloj marca **velas base**: las velas de 1 minuto son asunto del venue
simulado, no del loop (restriccion 4 del bloque F5: nada de reaccionar
intra-minuto para decidir). Recibe las barras, no el feed: no importa nada de
`engine`. `WallClock` es de la Fase 6.

### `engine/records.py` (lo que el loop registra y que no es dinero)

Tipos planos que comparten varios modulos de `engine`. Se crean en el paso 13,
en serie, porque los usan dos frentes de la tanda 3 (DR-C4: el frente de
decision y el de resultados suponian cada uno por su lado de donde salian el
motivo y los precios de un `RoundTrip`).

```python
REASONS: Final[frozenset[str]]   # sl, tp, signal, flip, liq, end, floor, floor_miss, tp_miss, trail, ratchet, unprotected (D18)

@dataclass(frozen=True, slots=True)
class OrderTag:                  # lo que el motor sabe de una orden y el exchange no (DR-V4). Lo guarda el OrderManager
    strategy_id: str
    sleeve: str
    intent: str                  # "entry" | "rung" | "exit" | "stop" | "take_profit" | "trailing" | "complement"
                                 # | "rebalance_sell" | "rebalance_buy" | "close_all"
    reason: str | None           # motivo con el que cierra el round trip si esta orden lo cierra (REASONS)
    decided_at: Instant

@dataclass(frozen=True, slots=True)
class DecisionRecord:
    at: Instant
    strategy_id: str
    instrument: InstrumentId | None
    kind: str                    # "entry", "skip", "reduce", "conflict", "move_stop", "move_favorable", "floor_miss",
                                 # "stop_move_rejected", "unprotected", "rebalance", "rebalance_incomplete"...
    detail: tuple[tuple[str, str], ...]   # pares clave-valor en texto; los niveles, en las dos unidades (D28); en una
                                          # entrada, ademas, `risk_of_capital`: lo que arriesga esa operacion (DM4)

@dataclass(frozen=True, slots=True)
class FillNote:                  # une cada fill del diario con lo que el motor sabia de su orden
    trade_id: str
    client_order_id: str
    tag: OrderTag

@dataclass(frozen=True, slots=True)
class NavRow:
    label: Instant               # etiqueta (apertura) de la vela base que cerro
    equity: Amount
    units: Amount

@dataclass(frozen=True)
class LoopOutcome:               # todo lo que el loop entrega; con esto y nada mas se arma el RunResult
    journal: tuple[LedgerEvent, ...]
    decisions: tuple[DecisionRecord, ...]
    fill_notes: tuple[FillNote, ...]
    nav: tuple[NavRow, ...]
    counters: Mapping[str, int]  # del motor: salteadas, reducidas, conflictos, complementos, unprotected,
                                 # rebalanceos incompletos, reintentos de compra de un rebalanceo
    ruined_at: Instant | None    # D32
    emptied_at: Instant | None   # un retiro rescato todas las cuotas (D15)
    last_tick: Instant
```

El motivo de cierre de un round trip sale del `OrderTag` de la orden que lo
cerro (por `FillNote`), no del `Fill` del libro: `build_result` lo arma solo
con el `LoopOutcome`. Los precios de referencia del simulador salen de
`SimulatedVenue.fill_details()` y los usa solo `to_contract_trades` (ver
`engine/results.py`).

### `engine/feed.py` (F4.2, FM.9, D5, D6, D20)

```python
@dataclass(frozen=True, slots=True)
class InstrumentData:
    instrument: InstrumentId
    base_tf: str
    frames: Mapping[str, pd.DataFrame]   # float, para indicadores (de FrameCache.frames)
    bars: ExactBars                      # vela base exacta (FrameCache.exact(base_tf) o read_daily_exact_sealed)
    fine: ExactBars | None               # vela de 1 minuto exacta (FrameCache.exact("1m")); None en series externas
    funding: FundingSeries | NoFunding
    price_source: str                    # "usdm_perp:BTCUSDT", "stooq:XAUUSD" (serie de validacion, declarada)
    def __post_init__(self) -> None
        """Si hay `fine`, verifica que cada vela base sea el agregado de sus minutos (D5): FeedError si no.
        Se hace aca, una vez por carga, y no en cada corrida (DR-V13)."""

@dataclass(frozen=True)
class PreparedSignals:                   # lo que devuelve Strategy.prepare (DR-C2)
    index: np.ndarray                    # int64 ms: etiquetas de la vela base de la estrategia
    signals: Mapping[str, np.ndarray]    # bool por nombre: "long_entry", "long_exit", "short_entry", "short_exit",
                                         # "when:<simbolo>", "tranche:<nombre>"
    values: Mapping[str, np.ndarray]     # float por nombre: indicadores que una pieza lee como valor. Nunca dinero

def live_window(warmup: Mapping[str, int], now: Instant, durations_ms: Mapping[str, int]) -> Mapping[str, tuple[Instant, Instant]]
    """Politica de ventana del vivo (DR-V2). Por timeframe, el intervalo [desde, hasta) de etiquetas de las velas
    que el vivo tendria cargadas en `now`: las `warmup + 1` ultimas que CERRARON a mas tardar en `now`. Una vela de
    un timeframe superior entra cuando cerro, no por su etiqueta. Pura. La usan IncrementalFeed (tests) y LiveFeed (Fase 6)."""

class MarketFeed(ABC):
    @abstractmethod
    def refresh(self, now: Instant) -> None                                    # lo primero de cada tick (DR-V3)
    @abstractmethod
    def frames(self, instrument: InstrumentId) -> Mapping[str, pd.DataFrame]   # lo que ve prepare()
    @abstractmethod
    def attach(self, strategy_id: str, prepared: PreparedSignals) -> None      # el loop entrega lo que devolvio prepare()
    @abstractmethod
    def view(self, now: Instant) -> MarketView                                 # LookAheadError si `now` > ultimo refresh
    @abstractmethod
    def generation(self) -> int     # sube cada vez que los frames cambian (prepare se vuelve a llamar)

class HistoricalFeed(MarketFeed):   # cumple ademas MarketTape (bars, resolution, funding): es la cinta del venue simulado
    def __init__(self, data: Sequence[InstrumentData], *, base_bar: frozenset[InstrumentId]) -> None
    """`base_bar`: los instrumentos que la corrida mando resolver por vela base (D7). `resolution(i)` devuelve
    `bars` para esos y `fine` para el resto; que `fine` exista ya lo verifico validate_run."""

class MarketView:
    """Acceso acotado a `now` (D6). Nada de arreglos crudos, y nada de la serie de 1 minuto."""
    def close(self, instrument: InstrumentId) -> Amount              # ultimo cierre <= now, exacto
    def last_bar(self, instrument: InstrumentId) -> BarView          # OHLC exacto de la vela base que cerro en <= now
    def history(self, instrument: InstrumentId, column: str, n: int) -> tuple[Amount, ...]
    def signal(self, strategy_id: str, name: str) -> bool             # señal precalculada en el instante
    def value(self, strategy_id: str, name: str) -> float             # indicador precalculado (no dinero)

class LookAheadError(Exception)
class FeedError(Exception)
```

`MarketFeed` ya no lleva `bars`, `fine` ni `funding` como abstractos (DR-V5):
solo los consume el venue simulado, y un `LiveFeed` tendria que implementarlos
vacios. Lo que el venue necesita es el protocolo `MarketTape` de
`domain/series.py`, que el feed historico tambien cumple.

Para tests: `IncrementalFeed(MarketFeed)` en `tests/helpers_engine.py`, no en
el paquete (el "simulador de vivo" de D6). Tiene dos modos de ventana:
`window="all"` (trunca solo por la derecha) y `window="warmup"` (trunca
tambien por la izquierda, con `live_window`, D30). En los dos arma sus frames
re-resampleando la vela de 1 minuto truncada con `FrameCache` y `resample()`
reales (DR-V2); una serie externa diaria, que no tiene vela de 1 minuto, se
recorta por cierre.

### `engine/cash.py` (FM.5, D10, D15)

```python
def split_cash(amount: Amount, sleeves: Mapping[str, SleeveSpec], precision: Amount) -> tuple[tuple[str, Market, Amount], ...]
    """Reparto exacto de un aporte: primero por sleeve (el primero en orden alfabetico recibe el total menos los
    demas), despues por billetera dentro de cada sleeve (la primera en el orden spot, usdm_perp recibe la parte
    del sleeve menos las demas). La UNICA copia del reparto (LA-V25)."""
def build_cash_schedule(account: AccountSpec, sleeves: Mapping[str, SleeveSpec], closes: np.ndarray, *,
                        first_open: Instant, end: Instant, assets: AssetBook) -> CashSchedule
    """El capital inicial (en `first_open`, la apertura de la primera vela de la ventana) y los aportes y retiros
    programados. Cada movimiento se lleva al primer cierre de vela base posterior a su fecha nominal (LA-V23),
    y trae sus partes por sleeve ya calculadas."""
```

Vive aca y no en `feed.py` (DR-V14): no es del feed. Lo usa la composicion.

### `engine/axes.py` (F4.5, F4.13, D37)

```python
@dataclass(frozen=True, slots=True)
class Side:                    # no reusa backtest.position.Side: aquel lleva liq_pct float (M7)
    name: str                  # "long" | "short"
    sign: int
    adverse: str               # "low" | "high": nombre de la columna del extremo adverso (clave de dato)
    favorable: str
LONG: Final[Side]; SHORT: Final[Side]; SIDES: Mapping[str, Side]

@dataclass(frozen=True, slots=True)
class Direction:
    name: str                  # "long" | "short" | "both"
    sides: tuple[Side, ...]
DIRECTIONS: Mapping[str, Direction]

@dataclass(frozen=True, slots=True)
class LegPlan:                 # una orden de la entrada
    index: int                 # 0 = la inicial
    level: Amount | None       # None: a mercado. Si no, nivel absoluto del limite, ya cuantizado al tick
    weight: Amount             # peso relativo de esta orden dentro de la operacion (D37), sin normalizar; 1 en una
                               # entrada simple. El riesgo reparte el presupuesto con money.split

class EntryPlanError(Exception)   # los parametros de la entrada no arman una entrada valida (D37)

class EntryPlan(ABC):          # catalogo de tipo de entrada
    @abstractmethod
    def legs(self, side: Side, reference: Amount, spec: InstrumentSpec) -> tuple[LegPlan, ...]
    @abstractmethod
    def stop_level(self, side: Side, legs: tuple[LegPlan, ...], spec: InstrumentSpec) -> Amount | None
        """Nivel absoluto del stop propio de la entrada, o None si no lo tiene (el stop de una entrada simple es
        una pieza del catalogo de salidas). Viaja en el EntryIntent (DR-V8)."""
    @abstractmethod
    def stop_distance(self) -> Amount | None
        """La distancia de ese stop, como fraccion de precio respecto del precio medio de la entrada completa; None
        si la entrada no tiene stop propio. Es el dato con el que la estrategia llena EntryIntent.stop_distance."""

class SingleEntry(EntryPlan): ...
class LadderEntry(EntryPlan):  # la "escalera a la baja" (F4.5): agrandar una posicion en perdida para acercar el punto de equilibrio
    def __init__(self, first_step: Amount, step_multiplier: Amount, max_rungs: int, initial_weight: Amount,
                 rung_weight: Amount, size_multiplier: Amount, stop_distance: Amount) -> None
    """D37. `first_step` y `stop_distance` llegan como FRACCIONES DE PRECIO: build_strategy ya tradujo `step_pct` y
    `stop_pct` con margin_pct_to_price (D28); esta clase no conoce el apalancamiento. La orden inicial entra a
    mercado, con peso `initial_weight`. El escalon k es un limite en reposo en
    `reference x (1 - sign x (paso_1 + ... + paso_k))`, con `paso_i = first_step x step_multiplier^(i-1)`: las caidas
    se SUMAN desde `reference`, el cierre de la decision; no se encadenan. Su peso es
    `rung_weight x size_multiplier^(k-1)`. El stop va en `precio medio de la escalera llena x (1 - sign x
    stop_distance)`, con `precio medio = suma de pesos / suma de (peso_k / nivel_k)`.
    EntryPlanError si con esos parametros algun nivel no es positivo o el stop no queda mas alla del ultimo
    escalon: una escalera asi no se construye."""
ENTRY_PLANS: Mapping[str, Callable[..., EntryPlan]]    # "single", "ladder"

class EntryTrigger(ABC):       # flanco o nivel de la condicion
    @abstractmethod
    def fires(self, condition: np.ndarray) -> np.ndarray
class RisingEdge(EntryTrigger): ...   # M1/A8 del exploratorio
class Level(EntryTrigger): ...
ENTRY_TRIGGERS: Mapping[str, EntryTrigger]
```

### `engine/intents.py` (contratos de la decision; DR-C1)

Lo que las estrategias piden, lo que las salidas deciden y lo que el riesgo
arma. Vivian en `engine/strategies.py`, que se crea despues que `risk.py` y
`orders.py`, que los usan: un paso usaba un archivo que todavia no existia.
Son tipos, sin logica.

```python
@dataclass(frozen=True, slots=True)
class LegTemplate:                # una pata de proteccion todavia sin identificador (se lo pone el riesgo)
    type: OrderType               # STOP_MARKET, LIMIT o TRAILING_STOP
    offset: Amount | None         # fraccion de precio relativa al fill; o
    level: Amount | None          # nivel absoluto. Exactamente uno de los dos
    trail_distance: Amount | None
    rule: Rule                    # LEVEL_ADVERSE o LEVEL_FAVORABLE
    post_only: bool
    reason: str                   # motivo del round trip si esta pata lo cierra (REASONS)

@dataclass(frozen=True, slots=True)
class ProtectionTemplate:
    legs: tuple[LegTemplate, ...]  # a lo sumo una adversa y una favorable (D29)

@dataclass(frozen=True, slots=True)
class EntryIntent:
    strategy_id: str; instrument: InstrumentId; side_sign: int
    legs: tuple[LegPlan, ...]                 # la inicial y, en una escalera, los escalones
    protection: ProtectionTemplate | None     # incluye el stop de una escalera, con nivel absoluto
    stop_distance: Amount | None              # fraccion de precio del stop respecto del precio de entrada (en una
                                              # escalera, del precio medio de la escalera llena): para la regla de D8
                                              # y para informar el riesgo por operacion (DM4). None: sin stop
@dataclass(frozen=True, slots=True)
class ExitIntent:              strategy_id: str; instrument: InstrumentId; reason: str      # a mercado
@dataclass(frozen=True, slots=True)
class AdjustProtectionIntent:  strategy_id: str; instrument: InstrumentId
                               protection: ProtectionTemplate      # la lista nueva, con niveles absolutos
                               reason: str                         # "move_stop" | "move_favorable"
@dataclass(frozen=True, slots=True)
class TargetWeightsIntent:     strategy_id: str; stage: Literal["sell", "buy"]            # D34: cada etapa, en un tick distinto
                               weights: Mapping[InstrumentId, Amount]
@dataclass(frozen=True, slots=True)
class CloseAllIntent:          strategy_id: str
Intent: TypeAlias = EntryIntent | ExitIntent | AdjustProtectionIntent | TargetWeightsIntent | CloseAllIntent

# Lo que devuelve una pieza del catalogo de salidas en un cierre:
@dataclass(frozen=True, slots=True) class MoveStop:       level: Amount; reason: str
@dataclass(frozen=True, slots=True) class MoveFavorable:  level: Amount; reason: str    # recolocar la pata favorable (DR-C5)
@dataclass(frozen=True, slots=True) class MarketExit:     reason: str
@dataclass(frozen=True, slots=True) class Hold:           pass
ExitAction: TypeAlias = MoveStop | MoveFavorable | MarketExit | Hold

@dataclass(frozen=True, slots=True)
class ExitDecision:               # lo que queda despues de combinar las acciones de todas las piezas
    stop: MoveStop | None
    favorable: MoveFavorable | None
    market_exit: MarketExit | None   # si hay, anula lo demas

@dataclass(frozen=True, slots=True)
class ExitState:                  # lo que las salidas recuerdan entre velas. Lo guarda el OrderManager, por posicion
    highest_step: int             # escalon mas alto tocado (reaccion C); -1 si ninguno
    floor_set: bool               # el piso de la reaccion B ya se puso
    stop_owner: str | None        # nombre de la pieza dueña del stop vigente (de ahi sale el motivo de su cierre)
    stop_level: Amount | None     # el stop vigente, CONFIRMADO por el venue (D18, regla 3)
    favorable_level: Amount | None
    favorable_ref_notional: Amount | None    # con que posicion se coloco la pata favorable (para saber si hay que recolocarla)

@dataclass(frozen=True, slots=True)
class CancelRequest:    instrument: InstrumentId; client_order_id: str | None; list_id: str | None   # exactamente uno
@dataclass(frozen=True, slots=True)
class ListReplacement:  instrument: InstrumentId; old_list_id: str; new: OrderList
@dataclass(frozen=True, slots=True)
class SkippedIntent:    intent: Intent; reason: str; detail: tuple[tuple[str, str], ...]   # reason: un RejectReason o un motivo del riesgo
@dataclass(frozen=True, slots=True)
class OrderOutcome:     client_order_id: str; list_id: str | None; intent: str             # el `intent` del OrderTag
                        status: OrderStatus; reason: RejectReason | None; at: Instant

@dataclass(frozen=True, slots=True)
class OrderPlan:                  # lo que el riesgo arma y el loop manda, en este orden (D4.4)
    cancels: tuple[CancelRequest, ...]
    replacements: tuple[tuple[ListReplacement, OrderTag], ...]   # mover una pata: (list_id viejo, OrderList nueva)
    orders: tuple[tuple[OrderRequest, OrderTag], ...]
    lists: tuple[tuple[OrderList, OrderTag], ...]
    skipped: tuple[SkippedIntent, ...]

class OrderManagerView(Protocol):  # lo que la decision puede leer de las ordenes
    def open_orders(self, strategy_id: str, instrument: InstrumentId | None = None) -> tuple[OrderState, ...]
    def protection(self, strategy_id: str, instrument: InstrumentId) -> OrderList | None
    def exit_state(self, strategy_id: str, instrument: InstrumentId) -> ExitState
    def outcomes(self, strategy_id: str) -> tuple[OrderOutcome, ...]   # rechazos y vencimientos desde su ultima decision
    def reserved(self, sleeve: str, market: Market) -> Amount         # caja reservada por ordenes de entrada en reposo
    def is_flat(self, strategy_id: str, instrument: InstrumentId) -> bool
```

`risk.plan` hace `match` sobre la union cerrada de `Intent`, y `exits.combine`
sobre la de `ExitAction`: un solo lugar cada uno, auditable. No se vuelven
polimorficas: eso meteria la construccion de ordenes dentro de las
intenciones.

### `engine/exits.py` (FM.1, F4.7, F4.13, D18, D28)

Catalogo polimorfico. Cada salida es una pieza independiente; la combinacion
"lo primero que llegue" es tener varias en la lista. Toda la aritmetica se
escribe una vez sobre `side.sign`: ningun `if side.name == "long"`. **Todas
las piezas reciben fracciones de precio**: la traduccion desde "% de lo
puesto" se hace antes, una sola vez, al construir la estrategia (D28, DR-V7).

```python
def margin_pct_to_price(pct: Amount, leverage: int, rule: Rule) -> Amount
    """`pct / leverage`, a 1e-8, con el redondeo de la fila 13 de DM1 (CREDIT para un stop, CHARGE para lo demas:
    take profit, escalones de ganancia, activacion del trailing, primera caida de una escalera). A 1x devuelve
    `pct` tal cual. La unica copia de la traduccion: la usan build_strategy y twin."""

@dataclass(frozen=True, slots=True)
class ExitContext:
    position: PositionView        # cantidad, nocional o costo de entrada, lado
    side: Side
    view: MarketView              # la ultima vela base cerrada sale de aca
    spec: InstrumentSpec
    signal_exit: bool             # la condicion de salida del lado, en este cierre
    state: ExitState              # incluye el stop y la pata favorable vigentes
    now: Instant

class ExitRule(ABC):
    name: str
    @abstractmethod
    def attached(self, side: Side, spec: InstrumentSpec) -> tuple[LegTemplate, ...]
        """Lo que queda en reposo con la entrada, relativo al fill: stop, limite o trailing. Vacio si la pieza solo mueve."""
    @abstractmethod
    def on_close(self, ctx: ExitContext) -> ExitAction      # en cada cierre de vela base con posicion
    def reason(self) -> str                                  # motivo del round trip si esta pieza cierra

class StopExit(ExitRule):             def __init__(self, distance: Amount) -> None                          # motivo "sl"
class TakeProfitSell(ExitRule):       def __init__(self, distance: Amount) -> None                          # A, `exit`; "tp"
class TakeProfitFloor(ExitRule):      def __init__(self, distance: Amount) -> None                          # B, `lock_stop`; "floor"
class TakeProfitSteps(ExitRule):      def __init__(self, levels: tuple[Amount, ...]) -> None                # C, `step_stop`; "floor"
class TakeProfitTrailing(ExitRule):   def __init__(self, activation: Amount, trail_distance: Amount) -> None  # D, `trailing`; "trail"
class SignalExit(ExitRule):           def __init__(self) -> None                                            # vende; "signal"
class SignalRatchet(ExitRule):        def __init__(self, offset: Amount) -> None                            # trinquete; "ratchet"

EXIT_RULES: Mapping[tuple[str, str | None], Callable[..., ExitRule]]
    # ("stop", None), ("take_profit", "exit" | "lock_stop" | "step_stop" | "trailing"), ("signal", None), ("signal", "ratchet")

def protection(rules: Sequence[ExitRule], side: Side, spec: InstrumentSpec, *,
               adverse_level: Amount | None = None) -> ProtectionTemplate | None
    """La proteccion que viaja con la entrada: junta las patas de todas las piezas. A lo sumo una del lado adverso
    (si hay dos stops, el mas cercano al precio) y una del favorable (dos es error de config, D18). `adverse_level`
    es el stop de una escalera, con nivel absoluto: es la pata adversa, con motivo "sl" (D37)."""
def combine(actions: Iterable[ExitAction], ctx: ExitContext) -> ExitDecision
    """Reglas 2 y 4 de D18: un solo stop vigente, el mas protector, y nunca hacia atras; un stop que dispararia
    al instante contra el ultimo cierre (venue.base.would_trigger_immediately) se convierte en
    MarketExit("floor_miss"); una pata favorable recolocada que ya quedo pasada, en MarketExit("tp_miss");
    una salida a mercado anula lo demas."""
```

No hay catalogo de unidades (DR-V7): `PctUnit` y `PCT_UNITS` desaparecen, y
con ellos `unit` y `leverage` de `ExitContext`, de `ExitRule.attached`, de
`protection` y de `SignalStrategy`. El stop de la escalera no es una pieza de
este catalogo (DR-V8): su nivel llega por `adverse_level`. La señal que vende
y la señal con trinquete son dos clases, no una con un parametro que puede
faltar (DR-V14).

`TakeProfitSell.on_close` devuelve `MoveFavorable` cuando el nocional de
entrada de la posicion (en spot, su costo base) cambio desde que se coloco la
pata (un escalon que lleno, un complemento): el limite se recoloca sobre el
precio medio nuevo (D18, reaccion A). Lo mismo `TakeProfitTrailing` con su
activacion, mientras el trailing no este activo.

Las clases son sin estado y compartibles entre procesos. Lo que una salida
recuerda entre velas esta en `ExitState`, que guarda el `OrderManager` y que
**solo cambia cuando el venue confirma** el movimiento (D18, regla 3; D33). El
motivo con el que cierra un stop sale de la pieza dueña del nivel vigente, y
viaja en el `OrderTag` de la pata.

### `engine/risk.py` (F4.4, F4.6, F4.8, FM.2, FM.3, FM.4, DM4, D4.3, D4.4, D8, D34)

```python
class Sizer(ABC):                 # catalogo, DM4
    @abstractmethod
    def size(self, intent: EntryIntent, budget: SleeveBudget, spec: InstrumentSpec, price: Amount,
             fee_rate_in_quote: Amount) -> SizeDecision
class FixedFraction(Sizer):   def __init__(self, fraction: Amount, leverage: int) -> None
                              # presupuesto de la operacion = fraction x capital de la estrategia; en una escalera,
                              # repartido entre sus ordenes por peso (D37)
SIZERS: Mapping[str, Callable[..., Sizer]]       # "fixed_fraction": la unica forma de escribir el tamaño en esta fase
                                                 # (DM4). Las carteras no pasan por aca (DR-V8)

@dataclass(frozen=True, slots=True)
class SleeveBudget:
    sleeve: str
    equity: Amount                # equity MTM del sleeve al cierre de la decision
    free_cash: Amount             # caja libre del sleeve en la billetera del instrumento: saldo, menos margenes,
                                  # menos lo reservado por ordenes de entrada en reposo (los escalones, D37)

@dataclass(frozen=True, slots=True)
class SizedLeg:  index: int; qty: Amount | None; quote_amount: Amount | None; level: Amount | None; budget: Amount

@dataclass(frozen=True, slots=True)
class SizeDecision:
    legs: tuple[SizedLeg, ...]    # una en una entrada simple; la inicial y los escalones en una escalera
    leverage: int
    notional: Amount              # de la entrada completa
    margin: Amount
    fee_reserved: Amount          # la comision de entrada reservada por la formula de DM4
    risk_of_capital: Amount       # lo que arriesga esta operacion: presupuesto x stop sobre lo puesto / capital de la
                                  # estrategia (DM4). Sin stop, el presupuesto entero. Va al registro de decisiones
    notes: tuple[str, ...]        # "reducida por tope cripto", "reducida por caja libre", "stop = 30% de lo puesto"...

@dataclass(frozen=True, slots=True)
class ExposureCap:
    group: str                    # "crypto"
    max_fraction: Amount          # del equity de la cuenta (F4.6)

class RiskManager:
    def __init__(self, sizers: Mapping[str, Sizer], caps: Sequence[ExposureCap], specs: SpecBook, costs: CostBook, *,
                 account: str, entry_buffer_bps: Amount) -> None
        """`sizers` va por `strategy_id`: el sizer ya construido de cada estrategia de señales (DR-V14). No hay un
        `sizer_key` en texto entre dos objetos que arma la misma composicion."""
    def plan(self, intents: Sequence[Intent], book: BookSnapshot, orders: OrderManagerView, view: MarketView,
             now: Instant) -> OrderPlan
        """Ordena (D4.4), dimensiona con la formula de DM4, aplica topes, valida la regla de distancia con
        margin.check_stop (D8; en una escalera, con la escalera llena, mas la liquidacion de cada estado
        intermedio contra el stop, D37) y el nocional minimo ANTES de construir ordenes; pone identificadores y
        tags; convierte cada ProtectionTemplate en la lista que viaja.
        Un TargetWeightsIntent se resuelve con rebalance_targets, con las tenencias, la caja y los precios del
        cierre de ESE tick: en etapa "sell" emite solo las ventas; en etapa "buy", solo las compras, por monto, lo
        que le falta a cada activo para su peso, achicadas todas en la misma proporcion si no entran en la caja
        disponible (D34). Lo que no entra queda en OrderPlan.skipped con el motivo."""

def rebalance_targets(holdings: Mapping[InstrumentId, Amount], prices: Mapping[InstrumentId, Amount],
                      cash: Amount, weights: Mapping[InstrumentId, Amount], fee: Amount) -> Mapping[InstrumentId, Amount]
    """Cantidades objetivo autofinanciadas: resuelve V' = V - fee x sum|w_i V' - h_i| (seccion 6.4). Vive aca
    porque la llama el riesgo, que es quien conoce la comision (DR-V8)."""
```

`max_complements` ya no esta aca: los complementos los emite el
`OrderManager`. `rebalance_buffer_bps` ya no existe (D34). El catalogo de
sizers tiene una sola entrada (DM4), y el plan de ordenes no lleva cambios de
apalancamiento: es fijo por instrumento y el loop lo manda una vez (D29).

### `engine/orders.py` (F4.11, D4.2, D17, D33)

```python
class OrderManager:
    """Une intenciones, ordenes y fills, y guarda lo que el exchange no devuelve (el OrderTag de cada orden, el
    ExitState de cada posicion). Codigo de decision compartido (vivo y backtest)."""
    def __init__(self, specs: SpecBook, *, max_complements: int = 3) -> None
    def register(self, plan: OrderPlan, acks: Sequence[OrderAck | OrderListAck | ReplaceAck], now: Instant) -> None
    def on_events(self, events: Sequence[VenueEvent], book: BookSnapshot) -> None
    def due(self, now: Instant) -> list[Intent]
        """Lo que el propio OrderManager tiene que pedir: complementos de una parcial (D4.2) y la salida a mercado
        de una posicion que quedo sin proteccion (D33). El loop lo consulta una vez por tick, en la decision."""
    def view(self) -> OrderManagerView
    def tag_of(self, client_order_id: str) -> OrderTag
    def fill_notes(self) -> tuple[FillNote, ...]
```

- **Un solo manejador para el resultado de una orden** (DR-V10). Un rechazo
  llega en el ack (`register`) en vivo y puede llegar como `VenueOrderUpdate`
  (`on_events`) en el simulador: los dos terminan en el mismo metodo interno.
- **Posicion sin proteccion** (D33): los cuatro casos, y `ExitState` que solo
  avanza con `ReplaceOutcome.REPLACED`.
- **`is_flat`** usa `venue.instruments.is_unsellable` con la posicion del
  libro: plano para la estrategia es sin cantidad, o en spot con un residuo
  que no se puede vender. Es la misma funcion que usa el traductor para poner
  `CLOSE` (LA-V13).
- **No sabe de rebalanceos** (DR-V10): la cartera lee `outcomes` y
  `open_orders` por la vista y decide ella.
- Al quedar plana una posicion por una salida a mercado, cancela las ordenes
  de entrada en reposo de esa estrategia en ese instrumento (los escalones);
  las que cierra una pata de proteccion las cancela el venue
  (`linked_entries`).

### `engine/translate.py` (D26; F3.6, F3.7)

El unico lugar donde un evento del venue se convierte en eventos del libro.
Funciones puras, sin estado: es donde vivia el riesgo del signo invertido, y
por eso tiene modulo y tests propios, y la comparacion libro contra venue
detras.

```python
def to_ledger(event: VenueEvent, ctx: TranslationContext) -> tuple[LedgerEvent, ...]
    """VenueFill -> (Fill, Commission), siempre los dos, en ese orden. VenueFunding -> FundingPayment (copia
    wallet_flow y margin_delta tal cual). VenueLiquidation -> Liquidation. VenueCashMovement -> un Deposit o
    Withdrawal por sleeve, con las partes del calendario y las cuotas de ese tick. VenueOrderUpdate -> nada."""
def flat_after(position: PositionView | None, fill: VenueFill, spec: InstrumentSpec) -> bool
    """¿La posicion queda plana despues de este fill? Funcion pura de (posicion antes, fill, spec) (LA-V13, DR-C12).
    USD-M: la cantidad queda en cero. Spot: lo que queda despues de una venta no se puede vender
    (instruments.is_unsellable, al precio del fill)."""
def fill_role(position: PositionView | None, fill: VenueFill, spec: InstrumentSpec) -> FillRole
    """OPEN / INCREASE / REDUCE / CLOSE. CLOSE si y solo si flat_after."""
```

`TranslationContext` lleva la cuenta, el `OrderTag` de la orden (sleeve y
estrategia; del `OrderManager`), la posicion **antes** del fill (del libro),
la spec vigente, el calendario de aportes (para las partes de un movimiento de
caja, por su `ref`) y la valuacion del tick (para las cuotas). No construye
`Adjustment`: no hay camino que lo haga.

Una version anterior le preguntaba al `OrderManager` si la posicion "quedaba
plana despues", pero el `OrderManager` se actualiza despues de traducir y su
metodo no recibia el fill: era circular entre tres contratos congelados, y en
spot un rol mal puesto funde dos viajes en uno sin que ninguna invariante lo
vea (el libro no conoce el paso de cantidad). Ahora los dos usan la misma
funcion pura.

### `engine/strategies.py` (F4.2, F4.13, invariante 6)

```python
@dataclass(frozen=True, slots=True)
class DecisionContext:
    now: Instant
    view: MarketView
    book: BookSnapshot
    orders: OrderManagerView
    deposits: Mapping[str, Amount]   # aportes asentados en este tick, por sleeve (FM.5). La compra periodica los necesita (DR-C7)
    is_last: bool

class Strategy(ABC):
    id: str
    sleeve: str
    priority: int
    @abstractmethod
    def instruments(self) -> tuple[InstrumentId, ...]
    @abstractmethod
    def timeframes(self) -> Mapping[InstrumentId, tuple[str, ...]]    # lo que hay que cargar (con warmup)
    @abstractmethod
    def warmup(self) -> Mapping[InstrumentId, Mapping[str, int]]      # velas de arranque por timeframe (plan de carga; D30)
    @abstractmethod
    def prepare(self, frames: Mapping[InstrumentId, Mapping[str, pd.DataFrame]]) -> PreparedSignals
        """Vectorizado sobre los frames `float` que el loop le pasa (los de `feed.frames`). No recibe el feed
        ni las barras exactas, y NO GUARDA ni los frames ni lo que devuelve: el loop se lo entrega al feed
        (`feed.attach`) y en `decide` se lee por la vista (D6, DR-C2)."""
    @abstractmethod
    def decide(self, ctx: DecisionContext) -> list[Intent]
        """Una vez por tick (D7). Lo que dependa de un fill o de un rechazo de lo que mando se decide en el tick
        siguiente, leyendo `ctx.book` y `ctx.orders`."""

class SignalStrategy(Strategy):
    def __init__(self, resolved: ResolvedStrategy, instrument: InstrumentId, *, direction: Direction,
                 entry: EntryPlan, trigger: EntryTrigger, exits: tuple[ExitRule, ...]) -> None
```

`SignalStrategy.decide` reproduce M1 y M7 del motor semilla: flanco de entrada,
sin reentrada hasta que la condicion se apague, conflicto de dos lados a la vez
(no entra ninguno y cuenta), entrada del lado contrario con posicion abierta =
cierre mas apertura en la misma apertura (`flip`), y las salidas del catalogo.
Al entrar arma el `EntryIntent` con `entry.legs`, con la proteccion de
`exits.protection` (y `entry.stop_level` como pata adversa si la entrada
tiene su propio stop) y con la distancia del stop (la de la pata adversa de
la proteccion, o `entry.stop_distance()` si el stop es el de la entrada). No
recibe la unidad ni el apalancamiento: sus salidas y su entrada ya vienen en
fracciones de precio.

### `engine/build.py` y `engine/validate.py` (composicion compartida con el vivo; DR-V1, DR-C17)

```python
# build.py
@dataclass(frozen=True, slots=True)
class Built:
    strategy: Strategy
    sizer: Sizer | None           # None en una cartera
    leverage: tuple[tuple[InstrumentId, int], ...]   # el apalancamiento de cada instrumento de USD-M de la estrategia
                                                     # (D29); vacio si no opera USD-M. La composicion lo junta en LoopSettings
STRATEGY_KINDS: Mapping[str, Callable[..., Built]]     # "signal" (paso 21b); "portfolio" (paso 25)
def build_strategy(config: StrategyConfig, specs: SpecBook, *, default_sizing: SizingSpec | None) -> Built
    """Despacha por el catalogo de kinds. Para una de señales: traduce UNA vez cada % sobre lo puesto a fraccion
    de precio (exits.margin_pct_to_price, D28): los de las salidas y, en una escalera, la primera caida y el stop.
    Arma las piezas de EXIT_RULES, la entrada de ENTRY_PLANS y el sizer de SIZERS (el de la estrategia o, si no
    trae, `default_sizing`; D36). Una escalera que no se puede armar levanta EntryPlanError (D37)."""

# validate.py
class RunConfigError(Exception)       # con TODOS los problemas juntos, no solo el primero
def validate_run(spec: RunSpec, specs: SpecBook, costs: CostBook, data: Sequence[InstrumentData]) -> tuple[str, ...]
    """Todo lo que no sale de la config sola. Trabaja sobre las configs de las estrategias del RunSpec, antes de
    construirlas. Devuelve las declaraciones de la corrida."""
```

`validate_run` es la validacion de la corrida contra datos y specs. Vivia en
`engine/backtest.py`, repartida ademas entre el `RunSpec` y el schema; ahi el
armado de vivo (Fase 6) tendria que reescribirla, y `backtest.py` "solo
construye objetos" (8.3, punto 6). Ahora la llaman las dos composiciones.
`config/run.py` valida solo lo que sale de la config (`config` no puede
importar `venue`, asi que no conoce grupos, tramos ni si hay serie de 1
minuto). Lo que `validate_run` verifica:

- cada instrumento de cada estrategia tiene su `InstrumentData` y una spec
  vigente en toda la ventana; ningun mercado fuera del motor (`tradfi_perp`);
- funding presente en todo perpetuo real, o declarado ausente (D12);
- **resolucion** (D7, DR-B2): un instrumento sin serie de 1 minuto que la
  corrida no nombro en `base_bar` es error;
- **tope de participacion** (D4.2, DR-B2): una serie sin volumen que la
  corrida no nombro en `no_volume`, con el tope prendido, es error;
- **trailing**: `venue.instruments.validate_trailing` para cada estrategia que
  lo usa (instrumento, grilla, serie de 1 minuto);
- cada excepcion de costos nombra un instrumento que existe en el `SpecBook`;
- **stop con apalancamiento**: `margin.check_stop_config` (hay stop; no pasa
  de 30% de lo puesto), D8. En una escalera el stop es el suyo
  (`entry.stop_pct`, que ya esta escrito sobre lo puesto en la operacion
  completa) y se compara igual: sale de la config, sin construir nada;
- **tamaño declarado** (D36): una estrategia de señales sin `sizing`, con o
  sin escalera, en una corrida sin `default_sizing`, es error;
- **arboles del corto**: `direction: short` exige `short_entry` y
  `short_exit` y no lleva `buy` ni `sell` (4.6);
- los pesos de cada cartera respetan los topes de exposicion por grupo.

### `engine/portfolio.py` (FM.4, FM.5, DM3, D34)

```python
@dataclass(frozen=True, slots=True)
class WeightSpec:
    weight: Amount
    when: str | None              # nombre de la señal ("when:<simbolo>") que tiene que estar prendida; None: siempre

class RebalanceCalendar(ABC):
    @abstractmethod
    def due(self, label: Instant, last: Instant | None) -> bool      # con la ETIQUETA de la vela que cierra (seccion 10)
class PeriodCalendar(RebalanceCalendar):  def __init__(self, period: Literal["month", "quarter"]) -> None
class Never(RebalanceCalendar): ...
CALENDARS: Mapping[str, Callable[[], RebalanceCalendar]]    # "month", "quarter", "never" (DR-V14)

class FiringPolicy(ABC): ...      # cuando puede volver a dispararse un tramo de la reserva
class OncePerRebalance(FiringPolicy): ...
class Every(FiringPolicy):        def __init__(self, days: int) -> None
FIRING_POLICIES: Mapping[str, Callable[..., FiringPolicy]]  # "once_per_rebalance", "every_days"

class ReserveTranche:             # disparador = arbol de reglas (su señal), monto = fraccion de la reserva
    def __init__(self, name: str, instrument: InstrumentId, fraction_of_reserve: Amount,
                 trigger: str, fires: FiringPolicy) -> None

class PortfolioStrategy(Strategy):
    def __init__(self, spec: PortfolioSpec, weights: Mapping[InstrumentId, WeightSpec], calendar: RebalanceCalendar, *,
                 also_on_filter_change: bool, reserve: tuple[ReserveTranche, ...], reserve_fraction: Amount,
                 on_deposit: Literal["hold_cash", "invest_by_weights"], max_buy_retries: int = 3) -> None
    # decide(): con el calendario vencido, TargetWeightsIntent en etapa "sell"; en el tick siguiente, con sus ventas
    # ejecutadas, la etapa "buy"; un tick despues, el reintento de una compra que no entro, hasta el tope (D34);
    # tramos de la reserva; compra periodica.
```

- **Pesos.** Una sola forma: cada activo con su peso y, si quiere, una
  condicion `when` (C6); si es falsa, su peso va a caja. No hay una clase para
  pesos fijos y otra para filtrados: la primera era la segunda sin condicion
  (DR-V14). Las condiciones son arboles de reglas que `prepare` evalua y que
  `decide` lee por la vista, nunca como arreglo (DR-C2).
- **Calendarios.** Mensual y trimestral son la misma clase con un parametro.
  El rebalanceo por cambio de filtro es una opcion de la cartera, no un
  calendario.
- **Estado.** La cartera guarda entre ticks la etapa de su rebalanceo, los
  reintentos, la ultima fecha hecha y los tramos disparados. Es estado de la
  instancia, y la instancia es de una corrida (la arma `build_strategy`): no
  hay estado global (FM.10).
- **Aportes.** Con `on_deposit: invest_by_weights`, la cartera lee
  `ctx.deposits` y pide una compra por los pesos con ese monto.

La **compra periodica** (aportar y mantener, para diluir el momento de
entrada) no es una clase: es una cartera con `on_deposit: invest_by_weights`
mas los aportes del `RunSpec` (FM.4 y FM.5). No confundir con la escalera a la
baja de `engine/axes.py`.

`rebalance_targets` vive en `engine/risk.py`.

### `engine/loop.py` (F4.1, F4.2, D7, D26, D29, restricciones 1 y 3 del bloque F4)

```python
@dataclass(frozen=True, slots=True)
class LoopSettings:
    account: str
    account_quote: str
    start: Instant                # apertura de la primera vela de la ventana: ahi se asienta el capital inicial (D15)
    cash: CashSchedule            # para las partes por sleeve de cada movimiento de caja
    leverage: tuple[tuple[InstrumentId, int], ...]   # el de cada instrumento de USD-M: el loop lo fija una vez, antes
                                                     # del primer tick (D29)

class LoopError(Exception)        # el venue no acepto el apalancamiento de un instrumento antes del primer tick

class TradingLoop:
    def __init__(self, clock: Clock, venue: Venue, ledger: Ledger, strategies: Sequence[Strategy], *,
                 feed: MarketFeed, risk: RiskManager, orders: OrderManager, reconciler: Reconciler,
                 settings: LoopSettings) -> None
    def run(self) -> LoopOutcome
```

Lo que hace por tick esta en la seccion 5: **una sola pasada** (un `poll`,
una decision, un envio). Lo que **no** hace: no vuelve a decidir dentro del
mismo tick con lo que resulto de su envio; no importa `venue.simulated`,
`engine.clock.HistoricalClock`, `engine.feed.HistoricalFeed` ni
`ledger.reconcile.ExactReconciler`; no tiene `isinstance` sobre venue,
reloj, feed, estrategia ni conciliador; no tiene una rama por modo; no conoce
las fases del venue simulado (separa los movimientos de caja por el **tipo**
del evento, DR-V4); no construye `Adjustment`. Un test estatico lo verifica
(seccion 6).

### `engine/backtest.py` y `engine/twin.py` (composicion; D27)

```python
def load_venue_config(spec: RunSpec) -> tuple[SpecBook, CostBook]
    """La unica E/S de la composicion: lee instruments.yaml, assets.yaml y costs.yaml. Una vez por carga."""
def run(spec: RunSpec, data: Sequence[InstrumentData], *, specs: SpecBook, costs: CostBook) -> RunResult
    """Valida (validate_run), construye las estrategias (build_strategy) y arma HistoricalFeed + HistoricalClock
    + SimulatedVenue + Ledger(MemoryJournal, ForbidAdjustments) + ExactReconciler + RiskManager + OrderManager
    + TradingLoop, dentro de money_context(), y corre. Al terminar: invariantes, comparacion contra el venue,
    cero Adjustment en el diario y assert_clean_flags().
    Sin E/S y sin estado global: dos llamadas en dos procesos con los mismos argumentos dan el mismo RunResult (FM.10)."""
def run_pair(spec: RunSpec, data: Sequence[InstrumentData], *, specs: SpecBook, costs: CostBook) -> PairResult
    """La corrida y su gemela a 1x (D27). Si ninguna estrategia tiene apalancamiento mayor que 1, la gemela es None."""

# twin.py
def unlevered_twin(spec: RunSpec) -> RunSpec | None
    """Transformacion pura de la config: leverage 1 y cada % sobre lo puesto (de las salidas y de la escalera)
    reemplazado por su fraccion de precio, con exits.margin_pct_to_price (la misma funcion que usa la corrida
    apalancada). Sin logica de decision y sin casos especiales."""
def compare_round_trips(levered: RunResult, unlevered: RunResult) -> tuple[TwinDifference, ...]
```

`run` recibe el `SpecBook` y el `CostBook` ya cargados (DR-V13): cargarlos de
YAML en cada corrida era E/S escondida en el camino que se repite miles de
veces. `backtest.py` es el unico modulo que conoce las piezas concretas de
backtest, y **solo construye objetos y llama**: la construccion de estrategias
(`build.py`) y la validacion (`validate.py`) son compartidas. El equivalente de
vivo (Fase 6) arma `WallClock + BinanceVenue + LiveFeed +` el conciliador con
tolerancia, con el mismo loop, `build_strategy` y `validate_run`.

### `engine/results.py` (FM.5, FM.8, F4.12, DM4, D15, D21, D27, D28, D32)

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
    counters: Mapping[str, int]               # los del motor (LoopOutcome.counters) y los del venue, juntos
    spec_book: str
    cost_scenario: str
    fill_model: str
    resolution: Mapping[str, str]             # instrumento -> "1m" | "base" (D7)
    sizing: Mapping[str, str]                 # estrategia -> el tamaño con el que corrio, y si vino de default_sizing (D36)
    risk_per_trade: Mapping[str, float]       # estrategia de señales -> lo que arriesga cada operacion segun su config:
                                              # parte del capital x stop sobre lo puesto (DM4). Sin stop, la parte entera
    declarations: tuple[str, ...]             # todo lo que la corrida aproxima (specs, tramos, BNB, resolucion, sin tope...)
    leverage_axis: bool                       # alguna estrategia corrio con apalancamiento mayor que 1 (D27)
    twin_run_id: str | None
    ruined_at: Instant | None                 # D32
    emptied_at: Instant | None                # D15

@dataclass(frozen=True, slots=True)
class LevelReport:                            # un nivel, en las dos unidades (D28)
    kind: str                                 # "stop", "take_profit", "step", "trailing_activation", "rung"
    price: Amount
    on_price: float                           # fraccion del precio de entrada
    on_margin: float                          # fraccion de lo puesto

@dataclass(frozen=True, slots=True)
class RoundTrip:                              # de plano a plano, por estrategia e instrumento
    strategy_id: str; instrument: InstrumentId; side: str
    entry_time: Instant; exit_time: Instant; entry_fill_at: Instant; exit_fill_at: Instant
    avg_entry: Amount; avg_exit: Amount
    qty: Amount; entry_notional: Amount; margin: Amount; leverage: int
    rungs_filled: int                         # escalones que llenaron (0 en una entrada simple, D37)
    levels: tuple[LevelReport, ...]           # los niveles con los que entro, en las dos unidades
    risk_of_capital: float                    # lo que arriesgo esta operacion al decidirse: presupuesto realmente puesto
                                              # x stop sobre lo puesto / capital de la estrategia (DM4). Sale del
                                              # registro de decisiones de su entrada
    realized: Amount; commissions: Amount; liquidation_fee: Amount; funding_paid: Amount; reason: str
    net_return: float                         # (realized - commissions - liquidation_fee - funding_paid) / entry_notional
    net_return_on_margin: float               # lo mismo sobre lo puesto: la perdida real de la operacion (D8)

@dataclass(frozen=True)
class PairResult:
    levered: RunResult
    unlevered: RunResult | None
    same_trades: bool
    differences: tuple[TwinDifference, ...]   # (round trip, clase: "liquidation" | "margin_reject" | "min_notional" | "partial" | "other")

def build_result(spec: RunSpec, outcome: LoopOutcome, venue_counters: Mapping[str, int],
                 declarations: Sequence[str]) -> RunResult
    """Solo con el LoopOutcome: el diario, las decisiones (de ahi salen los niveles y el riesgo de cada operacion),
    las notas de cada fill (de ahi salen el motivo y el sleeve de cada round trip) y la serie de valor cuota.
    `risk_per_trade` sale de la config de cada estrategia. No lee el libro ni el venue."""
def to_contract_trades(result: RunResult, bars: Mapping[InstrumentId, ExactBars],
                       details: Mapping[str, SimFillDetail]) -> list[dict]
    """Trades en el contrato de backtest/position.py (pasan validate_trade), con los precios de referencia del
    simulador. `entry_time` y `exit_time` son la etiqueta de la vela BASE donde cae el fill. Solo para comparar
    con el motor semilla y para las metricas heredadas."""
```

`entry_time` y `exit_time` son la etiqueta de la vela base; `entry_fill_at` y
`exit_fill_at` la hora del fill (con resolucion de 1 minuto, el cierre de su
minuto). Los precios de referencia del modelo ya no estan en `RoundTrip`: son
del simulador y entran solo a `to_contract_trades`. `REASONS` vive en
`engine/records.py`.

### `engine/metrics.py` y `engine/segments.py` (FM.8, F4.12, ROADMAP seccion 3, D31)

```python
def run_metrics(result: RunResult) -> dict              # Calmar, CAGR, max DD MTM, Sharpe, tramo plano (de backtest.metrics
                                                        # sobre result.nav), y por operacion: expectativa, profit factor,
                                                        # acierto y payoff juntos, racha maxima de perdidas (sobre round_trips)
def by_period(nav: pd.Series, freq: str = "YE") -> pd.DataFrame       # retorno, max DD, dias, por tramo
def by_label(nav: pd.Series, labels: pd.Series) -> pd.DataFrame       # idem por etiqueta (regimen), tramos no contiguos encadenados
def regime_labels(daily_close: pd.Series, *, window: int = 200, slope_lag: int = 20) -> pd.Series   # D22, sin look-ahead
```

No se reescribe ninguna formula de `backtest/metrics.py`: se importa. Esas
formulas son las que el paso 11 verifica contra `quantstats` (D31).

### `config/` (DM3, DM4, D16, D28, D36, D37, FM.1, FM.2, FM.4, FM.5)

- `config/schema.py` (se toca). `StrategySpec` gana `kind: Literal["signal"]`
  (por defecto), `exits: list[ExitSpec] | None`, `entry: Literal["single"] |
  LadderSpec`, `sizing: SizingSpec | None` (por defecto **ausente**, D36),
  `priority: int = 0`, `sleeve: str = "default"` e `instrument_symbol: str |
  None` (por defecto `asset + quote`). No hay campo de unidad (D28).
  - **`entry`.** El unico texto suelto valido es `"single"`, y **se queda como
    texto**: no se normaliza a un objeto, porque `backtest/simple.py`, que no
    se toca, compara `spec.entry != "single"`. La escalera es siempre el
    objeto `LadderSpec` (`kind: ladder` y los campos de D37). El texto `"dca"`
    deja de existir, **sin alias** (DR-V12; autorizado por Santi el
    2026-10-11). El alias estaba para un solo caso de rechazo de
    `tests/test_backtest.py` y no cumplia su fin: ese test construye la
    `StrategySpec` fuera de su `pytest.raises`, y con el alias un `"ladder"`
    suelto tendria que ser una config valida sin escalones ni stop. Se cambia
    esa linea del test (6.5).
  - **`sizing`.** `SizingSpec` es `{kind: fixed_fraction, fraction}`: la unica
    forma de escribir el tamaño (DM4). El apalancamiento sigue en el campo
    `leverage` de la estrategia, que ya existe.
  - **El bloque `risk` de la `StrategySpec`** (`sl_pct`, `tp_pct`: existe hoy
    y no es un sizer) se conserva: si `exits` falta, las salidas se derivan de
    el (`sl_pct` → `stop`, `tp_pct` → `take_profit` `exit`) mas `signal`;
    `risk` con algo y `exits` a la vez es error. `ExitSpec` es una union
    discriminada por `kind` y `mode` (4.6).
  - **`buy` y `sell`** pasan a ser opcionales en el tipo; el validador los
    sigue exigiendo con `direction: long` y `both`, como hoy. Con
    `direction: short` el schema **no agrega ningun rechazo**: que una
    estrategia solo corta traiga `short_entry` y `short_exit` y no traiga
    `buy` ni `sell` lo exige `validate_run`. Va ahi y no aca porque el caso
    parametrizado de `tests/test_backtest.py` construye una
    `StrategySpec(direction="short")` con `buy` y `sell` y sin arboles del
    corto, fuera de su `pytest.raises`, para afirmar que el motor semilla la
    rechaza con `NotImplementedError`; con el rechazo en el schema esa linea
    dejaria de construir. **Es una decision de este diseño, no una pregunta
    para Santi:** va en `validate_run` porque asi no hace falta tocar una
    segunda linea de un test existente (la primera ya la autorizo, 6.5), y el
    rechazo ocurre igual antes del primer tick. La alternativa, todo en el
    schema cambiando tambien esa linea, es mas prolija y queda anotada: si
    algun dia ese test se reescribe, la regla se muda al schema.
  - **Validadores nuevos**, solo de lo que sale de la config de una estrategia
    (DM4): mas de una orden en reposo del lado favorable (`exit` y `trailing`
    a la vez); `levels` vacio o no creciente; de la escalera, `max_rungs >=
    1`, `step_pct`, los pesos y los multiplicadores positivos, `stop_pct`
    presente (D37), y una pieza `stop` suelta en `exits` junto a la escalera es
    error (su stop es `entry.stop_pct`). Los pesos de la escalera no tienen
    que sumar nada: son relativos.
  - **Lo que no se valida aca**: el stop obligatorio y el tope de 30% con
    apalancamiento (D8; una sola condicion, en `venue/margin.py`), el tamaño
    declarado (D36) y los arboles del corto, que valida `validate_run`; y que
    el stop de una escalera quede mas alla de su ultimo escalon, que depende
    de la geometria de la escalera (una sola copia, en `engine/axes.py`) y
    salta al construir la estrategia (D37).
- `config/portfolio.py` (nuevo): `PortfolioSpec` con `kind: Literal["portfolio"]`,
  `market`, `quote`, `weights`, `rebalance` (`every`, `also_on_filter_change`,
  `max_buy_retries`), `reserve`, `on_deposit`. No tiene `sizing` (DM4).
- `config/run.py` (nuevo): `RunSpec` y `load_run(path) -> RunSpec`. Campos:
  la cuenta (`account`: moneda, capital inicial, aportes); `sleeves` (cada
  uno con su `weight` y sus `wallets`, D10); el venue simulado (`venue`: spec
  book, escenario de costos, modelo de fill, **`resolution`** con su
  predeterminado y la lista `base_bar`, `participation` con su lista
  `no_volume`, politica de funding); el riesgo (`risk`: `entry_buffer_bps`,
  `max_complements`, `exposure_caps`); `default_sizing` (D36); la ventana;
  `liquidate_at_end`; `on_gap`; y las estrategias. El colchon de entrada esta
  bajo `risk` y no bajo `venue` (DR-V14): es del riesgo, y el vivo tambien lo
  necesita. Valida **solo lo que sale de la config** (DR-V1): D9 (una moneda,
  una billetera, un dueño); una sola moneda de cuenta (D13); pesos de los
  sleeves que suman 1, ningun sleeve con el nombre reservado, y cada sleeve
  con plata en las billeteras donde opera y solo en esas (D10).
- `config/loader.py` (se toca): `load_strategy` devuelve un `ResolvedStrategy`
  para `kind: signal` como hoy, y `load_strategy_config(path) -> StrategyConfig`
  (union) para el motor. **`resolve()` cambia en dos lineas** (DR-C11): arma
  `buy=trees.get("buy")` y `sell=trees.get("sell")`, y `ResolvedStrategy.buy`
  y `sell` pasan a `tuple | None`. Hoy hace `trees["buy"]`, que con una
  estrategia solo corta daria `KeyError`; una version anterior de este diseño
  decia a la vez "`resolve()` no cambia" y "con `short`, `buy` y `sell` son
  opcionales". Para todo lo que existe el resultado es el mismo (test de
  regresion). Los arboles de una cartera (`when`, `trigger`) se resuelven con
  el mismo `prepare_rule_cache`.

Lo que depende de las specs del instrumento o de los datos (la grilla del
trailing, el trailing sin serie de 1 minuto, la serie de 1 minuto que falta,
los grupos de los topes) no se puede validar en `config`: lo valida
`engine.validate.validate_run`, antes del primer tick (5.1).

### `rules/_psar.py` (se toca, paso 9; D30)

`_warmup_psar(cfg)` pasa a leer una tabla `_PSAR_MEASURED_CONVERGENCE` por
`(af_start, af_step, af_max)` y devuelve `ceil(1,5 x medido)`. Una aceleracion
que no esta en la tabla levanta `ValueError` con el mensaje "aceleracion sin
warmup medido". El valor para (0.02, 0.02, 0.2) sigue siendo 413: nada de lo
que existe cambia. El calculo `_calc_psar` no se toca.

### `rules/_drawdown.py` (nuevo, paso 10)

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
| `data/resample.py` | `FrameCache` guarda el OHLC y el volumen enteros de 1m; `exact(tf) -> pd.DataFrame` en `int64`, tambien para `"1m"`; chequeo de desborde del volumen; `load_frames` lee una vez | D5, D7, LA-V12 |
| `research/holdout.py` | `load_frames_sealed` sin cambios de firma (el cache ya trae enteros); `read_daily_exact_sealed` nueva; el chequeo posterior cubre `exact` | D5, FM.9 |
| `config/schema.py` | Campos y validadores de la seccion 4.6; `Entry` pierde `"dca"`; `buy` y `sell` opcionales en el tipo | DM3, DM4, D18, D28, D36, D37, FM.1, FM.2 |
| `config/loader.py` | `load_strategy_config`; dos lineas de `resolve()` y el tipo de `ResolvedStrategy.buy` y `sell` | DM3, DR-C11 |
| `rules/_psar.py` | `_warmup_psar` por aceleracion | D30 |
| `tests/test_backtest.py` | **Una sola linea**: en el caso parametrizado de `test_unsupported_axes_are_rejected`, `{"entry": "dca"}` pasa a ser una escalera escrita como objeto (6.5). Autorizado por Santi el 2026-10-11 | DR-V12 |
| `tests/test_holdout_seal.py` | `SCAN_DIRS` suma `src/sr_aurum/engine`, `venue`, `ledger`, `domain` (paso 1) y `scripts/motor` (paso 27) | FM.9 |
| `tests/test_warmup_sufficiency.py` | `WARMUP_OF_KIND` del indicador nuevo; el PSAR por aceleracion | D30, seccion 3 de `CLAUDE.md` |
| `tests/conftest.py` | `PARAM_POOL` e `INDICATOR_SPECS` del indicador nuevo | Seccion 3 de `CLAUDE.md` |
| `backtest/simple.py`, `position.py`, `metrics.py`, `research/benchmarks.py` | **Nada.** Son la referencia (restriccion 4) | |
| `scripts/exploratorio/*`, `config/research/*`, `config/strategies/dev_smoke.yaml` | **Nada.** El registro y el pre-registro del exploratorio 1 no se tocan, y los YAML existentes cargan igual | |

Archivos nuevos fuera de `src/`: `config/venue/assets.yaml`,
`config/venue/instruments.yaml`, `config/venue/costs.yaml`,
`config/venue/snapshots/*.json` **[SANTI]**, `scripts/motor/bench.py`,
`scripts/motor/reproducir_exploratorio.py`,
`tests/fixtures/metrics_reference/` (`generate.py`, `meta.json`, curvas y
numeros de referencia; paso 11), un recorte nuevo en `tests/fixtures/binance/`
(paso 9, **[SANTI]**) y `docs/research/REPRODUCCION_EXPLORATORIO_1.md`
(resultado, paso 30).

---

## 4. DATOS

### 4.1 Que persiste: nada

La Fase 2 no persiste estado. El diario es una lista en memoria (F3.1 en
memoria, segun la tabla de la Fase 2); la persistencia en SQLite, con su DDL,
sus indices y sus migraciones, es de la Fase 5. Por eso **no hay DDL en este
diseño**. Lo que si se fija aca, para que la Fase 5 no tenga que tocar el libro: los
eventos son dataclasses planas e inmutables de tipos simples (`int`, `str`,
`Decimal`, enums), sin referencias a objetos vivos, y `seq` es denso; cada uno
se mapea a una fila sin perder nada, y el alta de varios eventos ya es atomica
en la interfaz (`append_batch`, LA-V7). Tambien queda fijado que **la regla
con la que el libro valua una comision es parte del formato del diario**
(`VALUATION_RULES_VERSION`, D11): la Fase 5 la guarda con cada diario, para
que el replay de un diario viejo no cambie de totales si la regla cambia. Lo que el research guarda de una corrida
(registro encadenado, trades) lo escriben los scripts del research, como en el
exploratorio 1, no el motor.

Tamaño en memoria de una corrida tipica (5 años de 1h, un instrumento): unos
600 round trips son unos 2.400 eventos de fill y comision, mas 5.500 de funding
(cada 8 h), mas los aportes: menos de 10.000 eventos, del orden de 2 a 3 MB. El
valor cuota por vela son 44.000 `float`. La memoria la domina la carga de velas
de 1m: los 106 MB por instrumento del OHLCV entero que el venue usa (D5).

### 4.2 El libro: estado, invariantes y asientos

Reescrita con el REDISEÑO del `ledger-auditor` (D26) y con LA-B1 a LA-B5, y
corregida en la segunda pasada con LA-B6 a LA-B8 y LA-V13 a LA-V25. La tercera
pasada no toca esta seccion: ni los asientos ni las invariantes cambian.

**Estado del `Book`** (todo `Decimal` cuantizado a la precision de su activo;
la moneda de la cuenta es una sola, D13):

| Campo | Clave | Que es |
|---|---|---|
| `balances` | `(market, asset)` | Saldo total de la billetera de ese mercado (lo que en el venue es libre mas bloqueado). En USD-M incluye los margenes aislados; no incluye el PnL no realizado |
| `sleeve_balances` | `(sleeve, market, asset)` | La parte de cada sleeve en ese saldo (D10) |
| `positions` | `InstrumentId` | Una por instrumento, con su dueño (D9): `strategy_id`, `sleeve`, `side_sign`, `qty` (sin signo), `cost_basis` (spot), `entry_notional` y `margin` (USD-M), `is_open`, `round_trip` |
| `holdings` | `(market, asset)` | Tenencia de la cuenta en un tercer activo (D11): `qty`, `cost_basis`. Su dueño es el sleeve `cuenta` |
| `totals[sleeve]` | sleeve | `deposits_net`, `realized`, `commissions`, `liquidation_fees`, `funding_paid` (positivo = se pago), `adjustments` |
| `units` | — | Cuotas emitidas menos rescatadas (D15) |
| `round_trips` | id | Fills y comisiones de cada viaje de plano a plano, para `RoundTrip` |

Dos cosas que cambiaron de nombre a proposito: en USD-M el campo es
`entry_notional`, no `cost_basis` (en spot es plata desplegada y entra en el
capital; en USD-M es un memo para calcular el PnL y **no** entra: el margen ya
esta en el saldo). Y el libro **no** guarda el precio de liquidacion: es del
venue; el libro guarda el margen, que le llega en cada evento.

**Que es la cantidad de una posicion spot (LA-B1):** el **saldo neto** del
activo base. Una compra de 0,01234 BTC con comision de 0,00001234 BTC deja
`qty = 0,01232766`, no 0,01234. El **polvo** no es un campo: es lo que queda
cuando el viaje cierra (lo que no se puede vender por el paso, la cantidad
minima o el nocional minimo; `venue.instruments.is_unsellable`). Queda en la
misma posicion con `is_open = false`, con su costo base, valuado en el equity;
y **se funde con la posicion siguiente del mismo dueño**: la proxima compra
suma sobre esa cantidad y ese costo. Asi el polvo nunca pasa de un paso de
cantidad (simulado por el auditor: sin fundir, 600 viajes de 1.000 USDT dejan
121 USDT sin vender; fundido, 0,6).

**Invariantes**, asertadas por `Ledger.append` despues de **cada** evento
(F3.4), y otra vez en el chequeo comun de los tests (seccion 6):

- **I1, conservacion por activo, exacta.** Para cada `(market, asset)`:
  `balance == suma de flows(evento)` sobre todo el diario. La suma la lleva
  `Tally`, aparte de `Book.apply`, y `flows` es funcion pura del evento
  (seccion 3): si `apply` actualiza mal un saldo, las dos cuentas difieren.
- **I2, identidad de PnL**, por sleeve y total, en la moneda de la cuenta. Es
  la invariante 3 de `CLAUDE.md`:

  ```
  aportes_netos + realizado - comisiones - cargos_de_liquidacion - funding_pagado + ajustes == capital_libro

  capital_libro(sleeve) = caja del sleeve en la moneda de la cuenta, en todas las billeteras
                        + costo base de las posiciones spot de sus estrategias (polvo incluido)
                        + costo base de las tenencias de la cuenta (solo el sleeve `cuenta`)
  ```

  En backtest `ajustes` es cero siempre (D26, cambio e). `capital_libro` no es
  el equity mark-to-market: es el capital a valor de libro, lo que la formula
  de `CLAUDE.md` llama `capital_actual` (el equity es `capital_libro` mas el
  PnL no realizado).
- **I3, sin negativos y sin prestamos.** Ningun saldo negativo; ninguna parte
  de un sleeve negativa (un sleeve no le presta a otro, D10); ninguna posicion
  ni tenencia con `qty`, `cost_basis`, `entry_notional` o **`margin`**
  negativos (el margen negativo prohibido es lo que sostiene la regla del
  funding que agota el margen, D8: no se saca); y, por sleeve, **en la
  billetera USD-M la caja es mayor o igual que la suma de los margenes de sus
  posiciones** (LA-B3). Violarla es `InvariantViolation`; nunca se fuerza a
  cero (restriccion 2 del bloque F3).
- **I4, posiciones.** En spot, `balance(spot, base) == qty` de la posicion (o
  de la tenencia) de ese activo: exacta, **sin termino libre** (LA-B1). En
  USD-M, `side_sign x qty` es la suma con signo de las cantidades de sus fills
  (`qty` se guarda sin signo, LA-V25) y `margin` la suma de sus
  `margin_delta`.
- **I5, sleeves.** Para cada `(market, asset)`, la suma de las partes de los
  sleeves es el saldo.
- **I6, contenido propio** (D26, cambio c): lo que I1 e I2 no pueden ver
  porque leen el mismo asiento.
  - a. Posicion plana (`qty == 0`) implica `cost_basis == 0`,
    `entry_notional == 0` y `margin == 0`.
  - b. Al cerrar un viaje de USD-M, `suma de realized_pnl == s_pos x (suma de
    quote_qty de los fills que reducen - suma de quote_qty de los que
    abren)`, exacta, y no depende de como se repartio el nocional (ejecutado
    por el auditor: 53,2883 en un largo 5x con tres entradas, tres fundings y
    tres salidas; tambien en corto con specs neutrales). **En spot no hay un
    I6b**: la igualdad equivalente (`realizado == ventas - compras +
    comisiones en base a su valor - costo del residuo que entro + costo del
    residuo que sale`) es algebraicamente I2 restringida al viaje y no agrega
    nada (matiz i del auditor). En spot el contenido propio viene de I6c.
  - c. **El costo unitario solo se mueve como cada asiento permite** (LA-B8).
    Es un chequeo **local, por evento**: compara la posicion antes y despues
    de cada asiento (`check_unit_cost_step`), en aritmetica exacta (enteros en
    unidades de la precision, o `Fraction`; sin dividir ni redondear). Con
    `c` el costo (`cost_basis` en spot, `entry_notional` en USD-M), `q` la
    cantidad, `b` y `a` por "antes" y "despues", y `u` la precision del quote:

    | Asiento | Que tiene que cumplir |
    |---|---|
    | Compra, apertura o aumento (un fill de `q_f` a precio `p`) | El costo unitario nuevo queda entre el anterior y el precio del fill: `min(c_b / q_b, p) x q_a - u <= c_a <= max(c_b / q_b, p) x q_a + u`. Si antes no habia cantidad, el costo unitario anterior es `p` |
    | Venta o reduccion parcial | El costo unitario no cambia, salvo el redondeo del reparto: `abs(c_a x q_b - c_b x q_a) <= u x q_b` |
    | Comision en el activo base (monto `a`, al precio `p` del fill) | `q_a == q_b - a` y `abs(c_a - (c_b - a x p)) <= u` |
    | Cierre total, liquidacion | I6a |
    | Cualquier otro evento | La posicion no cambia |

    **Que cuenta `k`:** cada asiento que toca `cost_basis` o `entry_notional`
    (un fill, una comision en base, un reparto parcial) tiene **una** unidad
    de holgura propia. No hay un contador acumulado ni un rango que se
    ensanche con el tiempo. Una version anterior era un rango de precios de
    entrada acumulado desde la ultima vez que la cantidad fue exactamente
    cero, con `k` asientos "con redondeo": no decia si un fill contaba (el
    ejemplo de LA-B2 del propio diseño saltaba en la primera compra con
    `k = 0`), y con comision en base el rango casi nunca se cerraba
    (ejecutado por el auditor: despues de 600 viajes aceptaba cualquier costo
    entre 0,54 y 1,36 veces el real). El chequeo local atrapa la lectura mala
    de LA-B1 (un polvo de 0,00000766 BTC con costo de 156.501 por BTC) en el
    asiento que la produce.
  - d. Todo saldo, toda parte de sleeve, todo costo y todo margen es multiplo
    de la precision de su activo (F3.5, que antes no se asertaba).

**Cotas sobre lo que informa el venue** (LA-B7). El libro copia los montos del
venue (D26), asi que si el venue calcula mal, las invariantes de arriba
cierran igual. `Book.apply` verifica cuatro cosas baratas con campos que los
eventos ya traen; si alguna falla, es `LedgerError` y el evento no entra. Son
**cotas**, no un segundo calculo del flujo: el saldo se sigue moviendo con lo
que informo el venue.

| # | Sobre | Que exige | Que atrapa |
|---|---|---|---|
| a | `FundingPayment` | El signo del flujo: `signo(wallet_flow) == -lado x signo(tasa)` (o cero). El libro conoce el lado de la posicion | El signo del funding invertido **dentro del venue**, que la comparacion libro contra venue no ve |
| b | `Fill` | `quote_qty` a menos de una unidad de `qty x price`, del lado que corresponde: en una compra `0 <= quote_qty - qty x price < u`; en una venta `0 <= qty x price - quote_qty < u` | Un monto en quote que no sale de esa cantidad y ese precio; un redondeo hacia el lado que crea dinero |
| c | `Liquidation` | `realized_pnl == lado x (quote_qty - entry_notional)` | Un venue que reparte cualquier cosa entre PnL y cargo: sin esto el asiento solo exige la suma, y el reporte de LA-V11 quedaba mal sin detector |
| d | `Fill` que reduce (USD-M) | La perdida no supera el margen liberado: `-realized_pnl <= -margin_delta + u` | Un fill mas alla de la liquidacion (D8, LA-B6b) |

**Asientos** (lo que `apply` hace con cada evento; `q` cantidad, `Q` =
`quote_qty`, `B` = parte proporcional con `money.split`, que en un cierre
total es todo lo que queda). Cada movimiento de saldo mueve tambien la parte
del sleeve del evento:

| Evento | Spot | USD-M |
|---|---|---|
| `Deposit` / `Withdrawal` en la moneda de la cuenta | saldo `±amount`; `deposits_net ± amount`; `units ± units`. Exige `valued_quote == amount` | Igual, en la billetera USD-M |
| `Deposit` de un tercer activo (tenencia de la cuenta, sleeve `cuenta`) | saldo del activo `+amount`; tenencia: `qty + amount`, `cost_basis + valued_quote`; `deposits_net[cuenta] + valued_quote`; `units + units` | Igual, en esa billetera |
| `Transfer` | saldo origen `-amount`, destino `+amount`, dentro del sleeve del evento | Igual |
| `Fill` de compra (spot) | quote `-Q`; base `+q`; `qty + q`; `cost_basis + Q`; `is_open = true` | — |
| `Fill` de venta (spot) | quote `+Q`; base `-q`; `B = split(cost_basis, q, qty)`; `cost_basis - B`; `qty - q`; `realized += Q - B`. Con `role = CLOSE` cierra el viaje aunque quede residuo (`is_open = false`) | — |
| `Fill` de compra a nombre de la cuenta (sleeve `cuenta`, D11) | quote `-Q` de la parte de `cuenta`; activo `+q`; tenencia: `qty + q`, `cost_basis + Q`. No toca `positions` | Igual, en esa billetera |
| `Fill` que abre o aumenta (USD-M) | — | `qty + q`; `entry_notional + Q`; `margin + margin_delta` (`> 0`); el saldo no cambia. Exige `realized_pnl == 0` |
| `Fill` que reduce o cierra (USD-M) | — | saldo `+realized_pnl`; `realized += realized_pnl`; `B = split(entry_notional, q, qty)`; `entry_notional - B`; `qty - q`; `margin + margin_delta` (`<= 0`: cero si el funding ya se comio el margen). Verifica `realized_pnl == s_pos x (Q - B)`, y con `CLOSE`, que `margin` y `entry_notional` queden en cero |
| `Commission` en la moneda de la cuenta | saldo `-amount`; `commissions += amount` | Igual |
| `Commission` en el activo base del fill (compra spot, D11) | base `-amount`; `qty - amount`; `V = quantize(amount x precio del fill, CHARGE)`; `cost_basis - V`; `commissions += V`. Si el fill fue a nombre de la cuenta, lo mismo sobre la tenencia | No existe: `LedgerError` |
| `Commission` en un tercer activo (D11) | saldo del activo `-amount`; tenencia: `qty - amount`, `B = split(cost_basis, amount, qty)`, `cost_basis - B`; caja en quote del sleeve del fill `-B` y del sleeve `cuenta` `+B` (el saldo de la billetera no cambia); `commissions[sleeve del fill] += B`. Con la tenencia en cero o menor que `amount`: `LedgerError` | Igual, en la billetera USD-M |
| `FundingPayment` | No existe (FM.6): `LedgerError` | saldo `+wallet_flow`; `funding_paid -= wallet_flow`; `margin + margin_delta`. Si se pago: exige `wallet_flow <= margin_delta <= 0` y, si hubo excedente (`margin_delta > wallet_flow`), que el margen quede en cero (LA-B6a). Si se cobro: exige `margin_delta == 0` (LA-B3). Cota a |
| `Liquidation` | No existe | saldo `+realized_pnl - liquidation_fee`; `realized += realized_pnl`; `liquidation_fees += liquidation_fee`; `qty`, `entry_notional` y `margin` a cero. Exige `realized_pnl - liquidation_fee == -margin` y `liquidation_fee >= 0`; **no** exige signo de `realized_pnl`. Cota c |
| `Adjustment` | Lo decide la `AdjustmentPolicy`: en backtest, `LedgerError` siempre. El asiento de uno admitido es de la Fase 5 | Igual |

Ejemplos calculados (los del reporte del auditor, ya con estos asientos):

- **Compra spot con comision en base.** 1.000 USDT; compra de 0,01234 BTC a
  60.000 (`Q = 740,40`), comision 0,00001234 BTC (`V = 0,7404`). Queda: quote
  259,60; `qty = 0,01232766`; `cost_basis = 739,6596`; comisiones 0,7404. I2:
  `1.000 - 0,7404 = 259,60 + 739,6596`. Venta de 0,01232 a 61.000
  (`Q = 751,52`): `B = 739,20`, realizado 12,32; quedan 0,00000766 BTC con
  costo 0,4596 (60.000 por BTC: el costo unitario no cambio, I6c). El viaje
  cierra (`CLOSE`) con ese residuo.
- **Specs neutrales (LA-B2).** `q = 0,01234567`, `p = 61234,56789012`: `q x p
  = 755,9817677640177804`. El venue informa `Q = 755,98176777` (compra, hacia
  arriba); el libro debita `Q` y suma `Q` al costo base. No queda nada abierto
  por 5,98e-9, y no hace falta ninguna tolerancia: la cota b admite ese
  redondeo (menos de una unidad, hacia arriba en una compra) y I6c tambien
  (una unidad por asiento).
- **Funding contra el margen (LA-B3).** 3.000 USDT, 3x: nocional 8.940 (0,149
  BTC a 60.000), margen 2.980, comision 8,94, caja libre 11,06. Trece eventos
  de 0,894 pagados: saldo 2.979,438, margen 2.968,378, caja libre 11,06 (no
  cambia). Liquidacion: `realized_pnl - liquidation_fee = -2.968,378`; saldo
  final 11,06. Con el diseño anterior el saldo terminaba en -0,562.
- **Funding que supera el margen (LA-B6a).** Margen que queda 1,20, pago de
  1,80: `margin_delta = -1,20`, `wallet_flow = -1,80`. El saldo baja 1,80, el
  margen queda en cero y la caja libre del sleeve baja 0,60. Con la caja libre
  en 0,40 no alcanza: el venue no emite ese funding, emite la liquidacion.
- **Comision en BNB.** Tenencia: deposito de 0,04 BNB con `valued_quote = 24`
  (sleeve `cuenta`). Un fill del sleeve `default` paga 0,0001 BNB: `B =
  split(24, 0,0001, 0,04) = 0,06`. Queda: BNB 0,0399; tenencia con costo
  23,94; caja de `default` -0,06 y de `cuenta` +0,06; comisiones de `default`
  +0,06. I2 de `cuenta`: `24 = 0,06 + 23,94`.

**Rechazos de `apply`** (`LedgerError`, nunca silenciosos): `Fill` con
cantidad cero o negativa, precio no positivo o `quote_qty` no positivo; `role`
que no coincide con lo que el fill hace a la posicion (un `OPEN` sobre una
posicion abierta, un `REDUCE` que da vuelta el lado, un `CLOSE` de USD-M que
no deja plano; en **spot** un `CLOSE` si admite residuo, LA-B1, y el libro no
puede distinguirlo de un `REDUCE` porque no conoce el paso de cantidad: lo
garantiza la funcion unica `translate.flat_after`, LA-V13); un fill que cruza
cero; `realized_pnl` o `margin_delta` distintos de cero en spot; las cuatro
cotas de arriba; `Commission` negativa, o cuyo `fill_trade_id` no existe, o
cuyo sleeve no es el de su fill, o en el activo base de un instrumento de
USD-M, o en un tercer activo con la tenencia en cero o insuficiente; un
`Deposit` en un activo que no es la moneda de la cuenta y que no es una
tenencia de la cuenta; la venta o el retiro de una tenencia de la cuenta
(D11); evento de una estrategia sobre una moneda que tiene otro dueño en esa
billetera (D9; el dueño se establece con el primer fill y se conserva mientras
quede cantidad, polvo incluido); cualquier `Adjustment` con la politica de
backtest. El evento rechazado **no** queda en el diario: `Ledger.append`
aplica sobre el libro primero y agrega al diario solo si cierra; si el libro
quedo a medio aplicar, se reproyecta desde el diario, junto con el `Tally`
(no hay `except` que siga como si nada).

**Que no se define en esta fase y por que no hace falta:** depositos o retiros
de un activo que opera una estrategia (un deposito de BTC a una cartera): el
motor no los genera y el libro los rechaza; llegan, si llegan, con la Fase 5.
La venta y el retiro de una tenencia de la cuenta, y el asiento de un ajuste
admitido: Fases 5 y 6 (seccion 9).

### 4.3 Ordenes, fills y specs

Estan en la seccion 3 (`OrderRequest`, `OrderList`, `OrderState`,
`VenueFill`, `InstrumentSpec`, `MarginBracket`, `CostModel`). Cuatro notas de
datos:

- Los precios del venue simulado viven como `int64` en 1e-8 mientras recorre
  velas (D23) y pasan a `Decimal` con `from_scaled` al emitir un fill (los
  accesores de `ExactBars` ya devuelven `int` de Python). Los niveles de
  stop, take profit y trailing se calculan en `Decimal`, se cuantizan al tick
  y se guardan tambien como entero en 1e-8, con `money.to_scaled`, para
  comparar contra la vela.
- El precio de referencia de un fill (el de la vela que uso el modelo,
  apertura o nivel, antes de slippage y cuantizacion) y su marca de hueco no
  estan en `VenueFill`: son del simulador (`SimulatedVenue.fill_details()`,
  por `trade_id`). Solo sirven para comparar contra el motor semilla; el libro
  usa `price` y `quote_qty`.
- El venue lleva saldo **libre** y **bloqueado**: en spot, una orden de venta
  en reposo bloquea sus monedas y una lista las bloquea una sola vez (D29), y
  una compra en reposo (un escalon) bloquea su quote; en USD-M, el margen
  aislado y el margen de las ordenes de entrada en reposo. El libro lleva el
  total.
- El venue simulado lleva ademas esa caja **por bolsillo** (D35). El libro
  lleva la suya por sleeve; las dos se comparan en los tests.

### 4.4 Lo que el loop registra que no es dinero

Los tipos estan en `engine/records.py` (seccion 3).

- `DecisionRecord`: cada intencion, cada intencion salteada o reducida con su
  motivo, cada conflicto, cada movimiento de stop o de la pata favorable (con
  el nivel **en las dos unidades**, D28), cada `floor_miss` y `tp_miss`, cada
  rechazo de un reemplazo, cada posicion que quedo sin proteccion, cada
  etapa y cada reintento de un rebalanceo; y en cada entrada, lo que arriesga
  esa operacion (`risk_of_capital`, DM4). Es lo que se compara en el guard de
  look-ahead y en el simulador de vivo, y lo que en la Fase 6 se compara
  contra el vivo (tracking error).
- `FillNote`: para cada fill, el `OrderTag` de su orden. De ahi salen el
  sleeve, la estrategia y el motivo de cierre de un round trip, que el evento
  del libro no lleva.
- `NavRow`: equity y cuotas al cierre de cada vela base.

### 4.5 Archivos de configuracion nuevos

`config/venue/assets.yaml`:

```yaml
# Precision de saldo por activo (DM1). Fuente: exchangeInfo (Binance usa 8 decimales en saldos de spot; USD-M [VERIFICAR]).
assets:
  USDT: {precision: "0.00000001"}
  BTC:  {precision: "0.00000001"}
  ETH:  {precision: "0.00000001"}
  PAXG: {precision: "0.00000001"}
  SOL:  {precision: "0.00000001"}
  XRP:  {precision: "0.00000001"}
  DOGE: {precision: "0.00000001"}
  BNB:  {precision: "0.00000001"}     # activo de comisiones (D11); el venue simulado no lo usa
```

`config/venue/instruments.yaml` (ticks, pasos y minimos de ejemplo, todos
**[VERIFICAR]** contra la foto de `exchangeInfo`; los tramos de margen son el
dato del 2026-10-08, DM2 y D8):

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
    trailing: {step: "0.0001", minimum: "0.0010", maximum: "0.2000"}   # filtro TRAILING_DELTA [VERIFICAR]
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
    trailing: {step: "0.001", minimum: "0.001", maximum: "0.100"}      # callbackRate de 0,1% a 10%
    valid_from: 2019-09-08T00:00:00Z
    valid_to: 2023-11-01T00:00:00Z          # [VERIFICAR] fecha exacta del cambio
    source: "manual:ROADMAP.md seccion 2 y anuncio de Binance [VERIFICAR]"
    brackets_source: "manual:leverageBracket de Binance segun freqtrade binance_leverage_tiers.json, commit 3a73cdf, archivo del 2026-10-08"
    brackets:
      - {notional_cap: "300000", mmr: "0.004", maint_amount: "0", max_leverage: 150}
      # ... resto de los tramos, transcriptos del mismo archivo [SANTI]
  - id: {market: usdm_perp, symbol: BTCUSDT}
    # misma fila con min_notional "100" desde 2023-11-01
  - id: {market: usdm_perp, symbol: SOLUSDT}
    # ...
    brackets:
      - {notional_cap: "50000", mmr: "0.005", maint_amount: "0", max_leverage: 100}
  - id: {market: usdm_perp, symbol: DOGEUSDT}
    # ...
    brackets:
      - {notional_cap: "80000", mmr: "0.0065", maint_amount: "0", max_leverage: 75}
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

(ETHUSDT: 300.000, 0,004, 0, 150. XRPUSDT: 40.000, 0,005, 0, 100.)

Validacion al cargar: tramos de un mismo instrumento sin solaparse y sin
huecos entre `valid_from` y `valid_to`; `tick_size`, `step_size` y
`min_notional` positivos; brackets crecientes y con fuente; `group` en el
catalogo del `RunSpec`; **`tick_size x step_size` multiplo de la precision
del quote** (LA-B2); limites de trailing coherentes (`minimum <= maximum`, los
dos multiplos de `step`).

`config/venue/costs.yaml` (D13):

```yaml
scenarios:
  exploratorio:          # el de config/research/exploratorio.yaml, costos.base
    source: "config/research/exploratorio.yaml, costos.base"
    markets:
      spot:      {maker: "0.0010", taker: "0.0010", fee_asset: quote, slippage_bps: "5", pays_funding: false}
      usdm_perp: {maker: "0.0010", taker: "0.0010", fee_asset: quote, slippage_bps: "5", pays_funding: true}
  sensibilidad:          # costos.sensibilidad
    source: "config/research/exploratorio.yaml, costos.sensibilidad"
    markets:
      spot:      {maker: "0.0020", taker: "0.0020", fee_asset: quote, slippage_bps: "10", pays_funding: false}
      usdm_perp: {maker: "0.0020", taker: "0.0020", fee_asset: quote, slippage_bps: "10", pays_funding: true}
  reproduccion:          # para comparar contra el motor semilla (seccion 6.3): todo el costo como comision, sin slippage
    source: "seccion 6.3 del diseño de la Fase 2"
    markets:
      spot:      {maker: "0.0015", taker: "0.0015", fee_asset: quote, slippage_bps: "0", pays_funding: false}
      usdm_perp: {maker: "0.0015", taker: "0.0015", fee_asset: quote, slippage_bps: "0", pays_funding: true}
  binance_2026_10_bnb:   # lo que paga hoy la cuenta de Santi: VIP 0, comisiones con BNB
    as_of: 2026-10-09
    source: "capturas de la cuenta de Santi del 2026-10-09 (fuera de git)"
    declares:
      - "descuento por BNB cobrado en la moneda de la cuenta: no se modela la tenencia de BNB ni su precio"
      - "comisiones de 2026 aplicadas a toda la historia"
      - "slippage de 5 puntos basicos, el del exploratorio 1; el de PAXG se afina en el research"
    markets:
      spot:      {maker: "0.00075", taker: "0.00075", fee_asset: quote, slippage_bps: "5", pays_funding: false}
      usdm_perp: {maker: "0.00018", taker: "0.00045", fee_asset: quote, slippage_bps: "5", pays_funding: true}
    overrides:           # excepcion por par sobre el valor del mercado: comision y/o slippage
      - {market: spot, symbol: PAXGUSDC, taker: "0.0007125"}
      # - {market: spot, symbol: PAXGUSDT, slippage_bps: "..."}   # un slippage propio de PAXG entraria asi
  binance_2026_10_sin_bnb:
    as_of: 2026-10-09
    source: "capturas de la cuenta de Santi del 2026-10-09 (fuera de git)"
    declares:
      - "comisiones de 2026 aplicadas a toda la historia"
      - "slippage de 5 puntos basicos, el del exploratorio 1; el de PAXG se afina en el research"
    markets:
      spot:      {maker: "0.0010", taker: "0.0010", fee_asset: received, slippage_bps: "5", pays_funding: false}
      usdm_perp: {maker: "0.0002", taker: "0.0005", fee_asset: quote, slippage_bps: "5", pays_funding: true}
    overrides:
      - {market: spot, symbol: PAXGUSDC, taker: "0.00095"}
```

Una excepcion puede pisar `maker`, `taker` y `slippage_bps`; nunca
`fee_asset` ni `pays_funding`, que son del mercado. La de PAXGUSDC solo se
aplica en una corrida cuya moneda de cuenta sea USDC (D13); esta para dejar
escrita la tabla.

### 4.6 Cambios al schema YAML de estrategias, con ejemplos

Lo que ya existe sigue valiendo: `dev_smoke.yaml` y cada celda del
pre-registro del exploratorio cargan igual y dan el mismo `ResolvedStrategy`
(test de regresion, seccion 6). Las unidades de cada porcentaje las fija D28,
no la config: **todo sobre lo puesto (stop, take profit, escalones de
ganancia, activacion del trailing, caidas y stop de la escalera), salvo la
distancia del trailing y la del trinquete, que van sobre el precio.** A 1x es
lo mismo. El tamaño se escribe de una sola forma: `sizing.fraction` (que parte
del capital de la estrategia va a cada operacion), `leverage` y el stop (DM4).

**Salida combinada: stop, take profit o señal, lo primero que llegue** (FM.1;
reaccion A):

```yaml
strategy_id: rsi_rebote_tp
asset: BTC
quote: USDT
market: usdm_perp
direction: both
sizing: {kind: fixed_fraction, fraction: "1"}       # leverage 1: lo puesto es el nocional
exits:
  - {kind: stop, pct: "0.05"}
  - {kind: take_profit, mode: exit, pct: "0.03"}    # limite maker en reposo
  - {kind: signal}                                  # el arbol sell / short_exit
buy:   {rule: rsi_oversold_reversal, params: {timeframe: "1h", rsi_period: 14, rsi_os: 30}}
sell:  {rule: rsi_overbought, params: {timeframe: "1h", rsi_period: 14, rsi_ob: 55}}
short_entry: {rule: rsi_overbought_reversal, params: {timeframe: "1h", rsi_period: 14, rsi_ob: 70}}
short_exit:  {rule: rsi_oversold, params: {timeframe: "1h", rsi_period: 14, rsi_os: 45}}
```

**B, piso fijo: al tocar el take profit el stop sube ahi y sigue esperando la
señal** (D18):

```yaml
exits:
  - {kind: stop, pct: "0.05"}
  - {kind: take_profit, mode: lock_stop, pct: "0.03"}   # toca +3%: al cierre de esa vela el stop pasa a +3%
  - {kind: signal}
```

**C, piso por escalones, en una variante a 3x** (D18, D28; el ejemplo de
Santi: 1.000 USDT a 3x en BTC a 60.000):

```yaml
market: usdm_perp
leverage: 3
sizing: {kind: fixed_fraction, fraction: "1"}       # lo puesto = equity del sleeve; nocional ~ 3 veces
exits:
  - {kind: stop, pct: "0.15"}                                                  # perder 15% de lo puesto = 150 = precio 57.000
  - {kind: take_profit, mode: step_stop, levels: ["0.15", "0.30", "0.45"]}     # ganar 150, 300, 450 = 63.000, 66.000, 69.000
  - {kind: signal}
```

Toca 63.000: el stop pasa a la entrada. Toca 66.000: el stop pasa a 63.000.
Toca 69.000: el stop pasa a 66.000 y sigue esperando la señal (el ultimo
escalon no vende). El stop de 15% de lo puesto es 5% del precio: pasa el tope
de 30% y la formula exacta (a 3x la liquidacion del largo esta a 33,07% del
precio). El motor corre esta variante con su gemela a 1x: los mismos niveles
de precio, sin apalancamiento (D27).

**D, piso que sigue al precio: trailing nativo, a 3x** (D18, D27, D28):

```yaml
market: usdm_perp
leverage: 3
sizing: {kind: fixed_fraction, fraction: "1"}
exits:
  - {kind: stop, pct: "0.15"}                                           # 15% de lo puesto = 5% del precio a 3x
  - {kind: take_profit, mode: trailing, pct: "0.09", trail_pct: "0.01"} # se activa al ganar 9% de lo puesto (+3% de precio);
                                                                        # sigue 1% DEL PRECIO debajo del maximo
  - {kind: signal}
```

La distancia del trailing se escribe sobre el precio: 1% es 1% con cualquier
apalancamiento, y cae en la grilla de `callbackRate` (pasos de 0,1%). Con
`trail_pct: "0.0125"` la corrida no arranca (D18).

**Señal con ganancia → stop debajo del cierre, con trinquete** (D18):

```yaml
exits:
  - {kind: stop, pct: "0.05"}
  - {kind: signal, on_profit: {ratchet_offset_pct: "0.01"}}   # con ganancia: stop 1% del precio debajo del cierre, si queda sobre la entrada; si no, vende
```

**El tamaño, en el ejemplo de Santi** (DM4): parte del capital, apalancamiento
y stop sobre lo puesto.

```yaml
market: usdm_perp
leverage: 3
sizing: {kind: fixed_fraction, fraction: "0.10"}   # 10% del capital de la estrategia por operacion:
                                                   # con 1.000, 100 puestos y una posicion de 300
exits:
  - {kind: stop, pct: "0.30"}                      # 30% de lo puesto = pierde como mucho 30 = -10% de precio a 3x
  - {kind: signal}
```

El motor informa `risk_of_capital = 0,03`: cada operacion arriesga 3% del
capital de la estrategia (10% x 30%). A 2x o a 5x ese numero es el mismo;
cambia el nivel del stop en precio (-15% y -6%).

**Escalera a la baja, a 3x** (F4.5, D37; las caidas y el stop, sobre lo
puesto; los valores de las ordenes, pesos relativos):

```yaml
market: usdm_perp
leverage: 3
sizing: {kind: fixed_fraction, fraction: "0.15"}   # la operacion ENTERA recibe 15% del capital de la estrategia
entry:
  kind: ladder
  step_pct: "0.02"            # primera caida: 2% de lo puesto (0,67% de precio a 3x)
  step_multiplier: "1.5"      # caidas de 2%, 3%, 4,5%, 6,75% y 10,125%, SUMADAS desde la orden inicial:
                              # los escalones quedan a 2%, 5%, 9,5%, 16,25% y 26,375% de lo puesto
  max_rungs: 5                # tope duro; no cuenta la orden inicial
  initial_order: "10"         # pesos relativos dentro de la operacion:
  rung_order: "10"            #   10 / 10 / 15 / 22,5 / 33,75 / 50,625   (suma 141,875)
  size_multiplier: "1.5"
  stop_pct: "0.30"            # 30% de lo puesto en la operacion completa; tiene que quedar mas alla del ultimo escalon
exits:
  - {kind: take_profit, mode: exit, pct: "0.04"}   # 4% de lo puesto, sobre el precio medio; se recoloca cuando llena un escalon
  - {kind: signal}
```

Con precio inicial 100, los escalones quedan en 99,33 / 98,33 / 96,83 / 94,58
/ 91,21, el precio medio de la escalera llena en 94,74 y el stop en 85,27
(tabla de D37). La operacion arriesga 15% x 30% = 4,5% del capital de la
estrategia. Con escalera no se escribe una pieza `stop` en `exits` (su stop
es `stop_pct`); el `sizing` se escribe como en cualquier estrategia.

**Una estrategia solo corta** (`direction: short`): lleva `short_entry` y
`short_exit`, y no lleva `buy` ni `sell`. Lo exige `validate_run` (seccion 3,
`config/`).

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
rebalance: {every: quarter, max_buy_retries: 3}   # primer cierre diario de cada trimestre calendario; vende, y compra en la vela siguiente (D34)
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
on_deposit: invest_by_weights             # con aportes en la corrida, esto es la "compra periodica"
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
run_id: ejemplo_compra_periodica
account:
  quote: USDT                             # una sola moneda de cuenta por corrida (D13)
  initial: "1000"
  contributions: {amount: "100", every: month, day: 1, at_utc: "00:00", from: 2019-01-01, to: 2023-09-30}
sleeves:
  default: {weight: "1", wallets: {spot: "1"}}   # cada sleeve dice a que billeteras va su plata (D10)
venue:
  spec_book: real                         # real | neutral (D24)
  cost_scenario: binance_2026_10_bnb
  fill_model: {kind: pessimistic, penetration_bps: "5", stop_slippage_bps: "10"}
  resolution: {default: one_minute, base_bar: []}          # los que se resuelven por vela base se nombran (D7)
  participation: {fraction: "0.10", window_minutes: 60, no_volume: []}   # null lo apaga; los sin volumen se nombran (D4.2)
  funding_pricing: candle_open
risk:
  entry_buffer_bps: "50"
  max_complements: 3
  exposure_caps:
    - {group: crypto, max_fraction: "1"}
# default_sizing: {kind: fixed_fraction, fraction: "1"}    # solo si alguna estrategia de señales no trae su tamaño (D36)
window: {trade_start: 2019-01-01T00:00:00Z, end: 2023-10-01T00:00:00Z}
liquidate_at_end: false
strategies:
  - config/strategies/cartera_btc_oro_reserva20.yaml
```

Los instrumentos de `base_bar` y de `no_volume` se escriben
`"<mercado>:<simbolo>"`. Una corrida que opera el oro de la serie diaria larga
lleva `base_bar: ["spot:XAUUSD"]` y `no_volume: ["spot:XAUUSD"]`; la
reproduccion del exploratorio 1 lleva `resolution: {default: base_bar}`,
`participation: null` y `default_sizing` (6.3).

---

## 5. FLUJO

### 5.1 Antes del primer tick

1. El research carga los datos **solo por el sello** (FM.9):
   `holdout.load_frames_sealed(...)` (frames `float` para indicadores, y del
   mismo `FrameCache`, `exact(base_tf)` y `exact("1m")`, que se convierten con
   `ExactBars.from_scaled_frame` en la vela base y la vela de 1 minuto),
   `holdout.read_funding_sealed` (tasas enteras) y, para el oro largo,
   `holdout.read_daily_exact_sealed` (sin serie de 1 minuto: `fine = None`).
   Arma un `InstrumentData` por instrumento; **al construirse, cada uno
   verifica que su vela base sea el agregado de sus minutos** (una vez por
   carga, no en cada corrida).
2. Carga, tambien una vez, el `SpecBook` y el `CostBook`
   (`engine.backtest.load_venue_config`, o `neutral_spec_book`, D24). Las
   miles de corridas sobre esa carga no vuelven a leer YAML.
3. `engine.backtest.run(spec, data, specs=..., costs=...)` abre
   `money_context()` y llama `validate_run(spec, specs, costs, data)`
   (seccion 3, `engine/validate.py`): datos y specs de cada instrumento;
   funding en todo perpetuo real (D12); la serie de 1 minuto de todo
   instrumento que la corrida no mando resolver por vela base (D7); el
   volumen de todo instrumento que no nombro como "sin tope" (D4.2); trailing
   solo donde se puede y con la distancia en la grilla (D18); cada excepcion
   de costos sobre un instrumento que existe; con apalancamiento, stop
   obligatorio y de a lo sumo 30% de lo puesto (D8); el tamaño de cada
   estrategia declarado (D36); los arboles del corto. Lo que no pasa corta
   aca, con todos los motivos juntos, antes de correr nada.
4. Construye las estrategias con `build_strategy` (catalogo por `kind`), que
   traduce una sola vez cada % sobre lo puesto a fraccion de precio (D28) y
   arma la entrada y el sizer de cada una. Una escalera cuyo stop no queda mas
   alla del ultimo escalon no se puede armar: corta aca (D37).
5. Arma `HistoricalFeed(data, base_bar=...)`, `HistoricalClock(barras base,
   trade_start, end)`, el calendario de aportes (`build_cash_schedule`, con
   los cierres del reloj), `SimulatedVenue(feed, specs, costs, fill_model,
   ..., pockets=...)`, `Ledger(MemoryJournal(), specs.assets,
   account_quote=..., adjustments=ForbidAdjustments())`, `ExactReconciler()`,
   `RiskManager`, `OrderManager` y `TradingLoop`.
6. `TradingLoop.run()` llama `feed.refresh` y, para cada estrategia,
   `prepared = strategy.prepare({i: feed.frames(i) ...})` y
   `feed.attach(strategy.id, prepared)` (y otra vez cada vez que
   `feed.generation()` cambia, que en backtest no pasa): indicadores
   (`populate_indicators`) y arboles (`evaluate_tree`) sobre todo el frame,
   warmup incluido, como el motor semilla (M6). Las señales quedan detras de
   la `MarketView`; la estrategia no se las queda.
7. **El apalancamiento.** El loop llama `venue.set_leverage(instrumento, L)`
   para cada instrumento de USD-M (`LoopSettings.leverage`, que la composicion
   junto de las estrategias construidas). Es la unica vez en la corrida (D29).
   Si el venue no lo acepta, la corrida no arranca (`LoopError`).
8. **El capital inicial.** El loop hace un primer `venue.poll` en la apertura
   de la primera vela de la ventana (`LoopSettings.start`): recibe el
   deposito inicial y lo asienta como un `Deposit` por sleeve, **a valor cuota
   1** (cuotas = monto). Recien despues empieza el primer tick (D15).

### 5.2 Una vela de punta a punta (tick `T`, un perpetuo de BTC en 1h, resolucion de 1 minuto)

Sea la vela base etiquetada `L` (abre en `L`, cierra en `T = L + 1h`), con
sus 60 velas de 1 minuto. Hay una posicion larga abierta, con su lista de
proteccion (stop y take profit) en reposo.

1. **Reloj.** `HistoricalClock.ticks()` entrega `Tick(at=T, closing=(BTC,), is_last=False)`.
2. **Feed.** `feed.refresh(T)`: lo primero del tick. En backtest solo guarda
   `T`; en vivo trae la vela nueva.
3. **Venue: todo lo que paso hasta antes de decidir.** El loop llama
   `venue.poll(T)`. El `SimulatedVenue` procesa, en su orden interno (D7),
   todo lo pendiente anterior a la decision de `T`:
   - **Los fills de mercado de lo que el loop mando en el tick anterior**, a
     la apertura de `L` (F4.3), con slippage, cuantizados al tick. **Si esa
     apertura ya paso la liquidacion de la posicion que habia, la liquidacion
     va primero** (D8). El venue calcula **una vez** `quote_qty`, la comision
     (con su activo), y en USD-M `realized_pnl` y `margin_delta`; los aplica a
     su cuenta y los pone en el `VenueFill`. Las compras spot por monto
     calculan la cantidad con el precio del fill (D19); con tope de
     participacion, llenan hasta el tope y el resto vence (D4.2). Una entrada
     que llena deja en reposo su proteccion adjunta, con los niveles
     calculados desde el precio del fill (`attached_level`).
   - **El funding con timestamp `L`**, despues de los fills de la apertura de
     `L`: flujo `-s x Q x P_ref x tasa` (D12) sobre la posicion que hay.
   - **La vela base, por dentro.** El venue mira el rango de la vela base `L`
     contra los niveles en reposo del instrumento (el stop, el take profit, y
     la liquidacion mas cercana que puede haber en esa vela, D7). Si ni el
     minimo ni el maximo alcanzan ninguno, no hay nada que resolver en sus
     minutos: aplica los eventos de funding de la vela en orden y sigue. Si
     alguno puede tocarse, **desciende**: recorre los minutos de `L` en
     orden, y en cada uno los cuatro puntos (para el largo: apertura, minimo,
     maximo, cierre), emparejando despues de cada punto con las reglas de D7
     y el `FillModel`. Un fill de un minuto que cierra en `m` lleva la hora
     `m`. Al llenar el stop, el take profit de la misma lista se cancela en
     ese punto.
   - **El funding de adentro de la vela**, intercalado por hora con los fills
     de los minutos. Si paga, el monto sale del margen aislado y el venue
     recalcula la liquidacion; si supera el margen, el excedente sale de la
     caja libre del bolsillo, y si no alcanza, liquida (D8).
   - **Los aportes y retiros** programados para `T`.

   Devuelve `VenueFill`, `VenueFunding`, `VenueLiquidation`,
   `VenueCashMovement` y `VenueOrderUpdate`, en orden de `seq`.
4. **Al libro, lo anterior a la caja.** Para cada evento que no es un
   movimiento de caja (se distingue por el **tipo** del evento),
   `translate.to_ledger(event, ctx)` lo convierte en eventos del libro
   (`Fill` + `Commission`, `FundingPayment`, `Liquidation`) con `sleeve` y
   `strategy_id` del `OrderTag` que guarda el `OrderManager`, copiando los
   montos del venue tal cual, y `ledger.append_batch(...)` los aplica:
   `Book.apply` (con sus cotas, 4.2), despues las invariantes I1 a I6 tras
   cada uno (F3.4), y recien entonces al diario. El rol de cada fill sale de
   `translate.fill_role`, con la posicion del libro antes de ese fill. Una
   violacion es `InvariantViolation` y la corrida termina con esa excepcion:
   no hay `except` alrededor.
5. **Ordenes.** `orders.on_events(events, book.snapshot())` actualiza el
   estado de cada orden, de cada lista y de cada posicion (plana o no:
   `is_flat`), cierra round trips y anota lo que va a pedir en la decision de
   este tick (complementos de parciales, D4.2; la salida de una posicion que
   quedo sin proteccion, D33).
6. **Valuacion, antes de los aportes (LA-V2).** `book.mark(precios de cierre
   <= T)` da el equity mark-to-market (F4.12, FM.8); el loop agrega la fila
   `L` al valor cuota (`equity / cuotas`, D15). Si hay cuotas y el equity es
   menor o igual a cero, la corrida termina aca (`ruined_at = T`, D32).
7. **Aportes.** Cada `VenueCashMovement` de `T` se convierte en un `Deposit`
   por sleeve, con las partes del calendario (por su `ref`) y con las cuotas
   que emite al valor cuota del paso 6, redondeadas hacia abajo; entran con
   `append_batch`.
8. **Comparacion contra el venue.** `reconciler.check(ledger.book,
   account_snapshot(venue, T))`: saldos por `(mercado, activo)`, y cantidad,
   margen y nocional de entrada por posicion. En backtest la tolerancia es
   cero: una diferencia es `ReconciliationError` y la corrida termina (D26).
9. **Decision, una vez por tick.** Para cada estrategia,
   `strategy.decide(DecisionContext(now=T, view=feed.view(T), ...))`.
   `SignalStrategy` lee la señal de la vela `L` (cerrada) por la vista; corre
   el catalogo de salidas sobre la posicion abierta (`ExitRule.on_close`, y
   `combine`: tocar el take profit en `lock_stop` o un escalon en `step_stop`
   sube el stop, la señal con ganancia pone el trinquete, un stop que
   dispararia al instante se vuelve salida a mercado, la señal sin ganancia
   sale a mercado) y el de entradas (flanco, conflicto, `flip`). Se suman las
   intenciones del propio `OrderManager` (`orders.due(T)`). Cada intencion
   queda en el registro de decisiones.
10. **Riesgo.** `risk.plan(intents, book.snapshot(), orders.view(), view, T)`:
    ordena (D4.4), dimensiona con la formula de DM4 (que reserva la
    comision), aplica el tope del bloque cripto (F4.6), valida la regla de
    distancia (F4.8, `margin.check_stop`), cuantiza (`quantize_qty`,
    `quantize_price`) y descarta lo que queda bajo el nocional minimo. Arma
    `OrderRequest`s y `OrderList`s con `build_client_order_id` y
    `build_list_id` (D17), cada uno con su `OrderTag` al lado. Cada entrada
    queda en el registro de decisiones con sus niveles en las dos unidades y
    con lo que arriesga (`risk_of_capital`, DM4).
11. **Envio.** El loop manda, en el orden del plan: cancelaciones, reemplazos
    de lista (`venue.replace_order_list`: asi se mueve un stop), ordenes y
    listas. El `SimulatedVenue` valida como el exchange (`validate_order`,
    `validate_order_list`, saldo del bolsillo, duplicado) y deja las de
    mercado para la apertura de `T`. **Una entrada viaja con su proteccion**
    (`OrderRequest.attached`): el stop, el take profit o el trailing que piden
    las salidas del catalogo, como distancia relativa al fill. Quedan en
    reposo **desde la misma vela de entrada**: el fill es su apertura y toda
    la vela ocurre despues, como en el motor semilla. En Binance (Fase 4) el
    adaptador manda la lista apenas llega el fill, con la misma
    `attached_level`. Los acks van a `orders.register(plan, acks, T)`: ahi un
    stop queda **confirmado** como movido (`ReplaceOutcome.REPLACED`) o no.
    **El tick termina aca.** No hay un segundo `poll` ni una segunda decision
    (D7).
12. **Siguiente tick.** El fill de lo que se mando aparece en el `poll` del
    tick `T + 1h`, a la apertura de la vela que abre en `T`; y con el, lo que
    le haya pasado a la posicion nueva dentro de esa vela (el stop que salta
    en uno de sus minutos, el funding con timestamp `T`). Lo que dependa de
    ese fill o de un rechazo (un complemento, la compra de un rebalanceo, la
    salida de una posicion sin proteccion) se decide ahi.
13. **Cierre de la corrida.** Con `is_last`, las estrategias con
    `liquidate_at_end` piden cerrar todo. Cuando el reloj no da mas ticks, el
    loop hace un `poll` de cierre: el venue llena al ultimo cierre las ordenes
    de mercado que quedaron sin vela siguiente (D14); el loop las asienta,
    compara contra el venue y valua una vez mas. No hay decision despues.
    `engine.backtest.run` verifica que el diario no tenga ningun `Adjustment`
    y que las banderas del contexto esten limpias (`assert_clean_flags`).

En un instrumento que se resuelve por vela base, el paso 3 no desciende:
recorre los mismos cuatro puntos sobre la vela base `L`, y los fills en reposo
llevan la hora `T`.

Despues de un hueco de datos, las ordenes de mercado llenan en la apertura de
la primera vela base que existe, con la marca de hueco, y el loop las recibe
en el `poll` del tick de esa vela (D20).

### 5.3 Una cartera en el dia de rebalanceo

1. Tick `T` = cierre de la vela diaria del primer dia del trimestre.
2. `PortfolioStrategy.decide`: `RebalanceCalendar.due(etiqueta, ultimo)` es
   verdadero; arma los pesos (con las condiciones `when` leidas en `T` por la
   vista); la reserva vuelve a su fraccion. Devuelve un `TargetWeightsIntent`
   en etapa `"sell"`.
3. `risk.plan`: `rebalance_targets` resuelve las cantidades objetivo
   autofinanciadas con los precios del cierre y la comision del escenario
   (seccion 6.4), y emite **solo las ventas** (D4.4, D34). Una diferencia
   bajo el nocional minimo no se opera (la deriva queda y se anota).
   Las ventas llenan en la apertura de la vela siguiente.
4. **Tick `T + 1 dia`: la compra.** El `poll` trae los fills de las ventas y
   el libro los asienta. `PortfolioStrategy.decide` ve que sus ventas ya no
   estan abiertas (`ctx.orders`) y devuelve el `TargetWeightsIntent` en etapa
   `"buy"`. `risk.plan` vuelve a calcular con las tenencias, **la caja real**
   y los precios de ese cierre, y emite solo las compras, por monto. Como el
   calculo parte de la caja que hay, monto mas comision no la supera: no hay
   rechazo por saldo, con o sin salto. Las compras llenan en la apertura de la
   vela siguiente: una vela despues que las ventas.
5. **Tick `T + 2 dias`: el control.** Con las compras llenas, el rebalanceo
   queda hecho: corre la fecha del calendario. Si una compra no entro (volvio
   rechazada, que en backtest solo pasa con un venue de test que lo finja; o
   lleno parcial por el tope de participacion), `decide` la vuelve a pedir,
   recalculada: un reintento por vela, hasta `max_buy_retries`. Agotado el
   tope, el rebalanceo se cierra incompleto (`REBALANCE_INCOMPLETE`) y espera
   la proxima fecha del calendario (D34).
6. Un tramo de reserva cuyo disparador (`drawdown_below`, evaluado por el arbol
   en `T`) se prende genera una compra por monto de `fraction_of_reserve` x
   reserva inicial del periodo, si queda reserva.

### 5.4 Un aporte

1. `CashSchedule` tiene un movimiento de 100 USDT a la billetera spot. Su
   fecha nominal es el dia 1 a las 00:00; `build_cash_schedule` lo llevo al
   primer cierre de vela base igual o posterior, `T` (D15), y calculo sus
   partes por sleeve.
2. En el `poll` del tick `T` el venue lo emite como `VenueCashMovement`, con
   su `ref`, y acredita cada parte en su bolsillo. El loop **valua primero**
   (paso 6 de 5.2), y despues asienta un `Deposit` por sleeve en una sola
   alta (I1, I2 e I5 mueven todas sus puntas), cada uno con las cuotas que
   emite al valor cuota de esa valuacion.
3. Con `on_deposit: invest_by_weights` (la compra periodica), la cartera lee
   el aporte del tick en `ctx.deposits` y pide una compra por los pesos con
   ese monto; con `hold_cash`, queda en caja hasta el rebalanceo.

### 5.5 Caminos de error

| Caso | Que pasa | Donde |
|---|---|---|
| **Orden bajo el nocional minimo** | `RiskManager.plan` la saltea antes de construirla y anota `SkippedIntent(reason=BELOW_MIN_NOTIONAL)`; si una orden llegara igual al venue (bug del riesgo), `validate_order` levanta `OrderRejected` y la corrida se cae: es un error de codigo, no de mercado | `risk.plan`, `instruments.validate_order` |
| **Cantidad que no esta en el paso o precio fuera del tick** | Imposible por construccion (`quantize_*`); si pasa, `OrderRejected` | idem |
| **Falta la serie de 1 minuto de un instrumento que la corrida no mando resolver por vela base; o falta el volumen de uno que no nombro como "sin tope"** | La corrida no arranca (`RunConfigError`). Nunca una caida silenciosa a la vela base ni una orden sin tope (DR-B2) | `validate_run` |
| **Una estrategia de señales sin tamaño, en una corrida sin `default_sizing`** | La corrida no arranca (D36) | `validate_run` |
| **Con apalancamiento, sin stop o con un stop de mas de 30% de lo puesto** | La corrida no arranca (D8) | `validate_run`, `margin.check_stop_config` |
| **El stop no pasa la formula exacta con los numeros de la orden** (otro tramo de margen, otro `mmr`); o, en una escalera, algun estado intermedio quedaria con la liquidacion antes que el stop | `risk.plan` saltea la entrada (`LIQUIDATION_DISTANCE`) y queda en el registro. Una escalera se saltea entera | `risk.plan`, `margin.check_stop`, `margin.liquidation_price` |
| **Una escalera cuyo stop no queda mas alla del ultimo escalon** | La corrida no arranca (`EntryPlanError` al construir la estrategia, D37) | `build_strategy`, `LadderEntry` |
| **El venue no acepta el apalancamiento de un instrumento** | La corrida no arranca (`LoopError`): se fija una sola vez, antes del primer tick (D29) | `TradingLoop` |
| **El libro y el venue no coinciden** | `ReconciliationError` con la lista de diferencias (clave, valor del libro, valor del venue); la corrida termina. No se corrige nada: en backtest no existen los ajustes | `ledger/reconcile.py`, paso 8 de 5.2 |
| **El venue informa un monto que no puede ser** (signo del funding, `quote_qty` lejos de cantidad por precio, PnL de una liquidacion, perdida mayor que el margen liberado) | `LedgerError`: el evento no entra y la corrida termina (cotas de 4.2) | `Book.apply` |
| **Aparece un `Adjustment`** | `LedgerError` al intentar asentarlo; y si alguno llegara al diario por otro camino, `engine.backtest.run` falla al final | `ForbidAdjustments`, `backtest.run` |
| **Un sleeve quedaria en negativo** | `InvariantViolation` (I3): un sleeve no le presta a otro. La corrida termina; nunca un clamp. En backtest el venue ya rechaza por el bolsillo antes de que pase (D35) | `ledger/invariants.py`, `SimulatedVenue` |
| **Liquidacion** | En el punto del recorrido donde el precio alcanza `LP` (o en la apertura, si salto), el venue emite `VenueLiquidation` con el PnL realizado a `LP` y el cargo de liquidacion; el libro pierde el margen entero (D8). La estrategia queda plana; la proxima entrada necesita un flanco nuevo | `SimulatedVenue`, `margin.liquidation_price`, `Book.apply` |
| **Una salida a mercado llenaria en una apertura que ya paso la liquidacion** | Se liquida primero; la orden de salida vence con `POSITION_GONE` (D8, LA-B6b). Lo mismo si un stop empeorado cruzara la liquidacion | `SimulatedVenue` |
| **El funding pagado supera el margen que queda** | El excedente sale de la caja libre del sleeve en esa billetera; si no alcanza, la posicion se liquida (D8, LA-B6a). El margen nunca queda negativo | `SimulatedVenue`, `Book.apply` |
| **Stop y take profit en la misma vela de resolucion** | Gana el stop: el extremo adverso se visita antes (D7), en los dos modelos de fill; el venue cuenta cuantas veces paso | `SimulatedVenue`, contador `stop_tp_same_bar` |
| **Un stop movido dispararia al instante** | El catalogo de salidas no lo manda: sale a mercado con motivo `floor_miss` (D18, regla 4). La decision y el venue usan el mismo predicado, asi que el venue simulado no lo rechaza | `exits.combine`, `venue.base.would_trigger_immediately` |
| **El venue no reemplaza una lista y la vieja sigue en reposo** | La posicion sigue protegida: queda en el registro (`stop_move_rejected`), el nivel no se da por movido y se vuelve a evaluar en el cierre siguiente (D33) | `OrderManager` |
| **Una posicion queda sin proteccion** (reemplazo rechazado con la vieja perdida; proteccion adjunta rechazada; lista cancelada sin pedirlo; un escalon que llena sobre una posicion ya cerrada) | Salida a mercado con motivo `unprotected`, en la decision del tick siguiente al hecho (D33): en vivo, hasta una vela base sin proteccion, declarado. **En backtest no ocurre**: el venue simulado es atomico y no finge fallas; los tests lo ejercitan con un venue envoltorio | `OrderManager.due`, `TradingLoop` |
| **Dos ordenes de venta en reposo sobre las mismas monedas, fuera de una lista (spot)** | El venue rechaza la segunda (`INSUFFICIENT_BALANCE`): el saldo ya esta bloqueado. Es un error del motor, no del mercado: el motor manda toda proteccion como lista | `SimulatedVenue.place_order` |
| **Trailing en un instrumento que se resuelve por vela base, o fuera de la grilla** | La corrida no arranca (5.1); si igual llegara, `UNSUPPORTED_ORDER_TYPE` o `TRAILING_OUT_OF_RANGE`. Las dos cosas salen de `validate_trailing` | `validate_run`, `SimulatedVenue` |
| **Fondos insuficientes** | Spot: con la formula de DM4, monto mas comision nunca supera el presupuesto (LA-T9); una venta mayor al saldo es imposible porque `quantize_qty` redondea hacia abajo y la proteccion usa `close_position`. La compra de un rebalanceo se dimensiona con la caja real y no se rechaza por saldo (D34). USD-M: si el margen del bolsillo no alcanza a la apertura, el venue responde `REJECTED(INSUFFICIENT_MARGIN)`; el loop lo anota y no reintenta (la señal se perdio, como en vivo) | `SimulatedVenue`, `OrderManager` |
| **Una compra de rebalanceo no entra** (vuelve rechazada, o llena parcial) | La cartera la vuelve a pedir en la vela siguiente, recalculada, hasta `max_buy_retries`; despues cierra el rebalanceo incompleto, lo anota y espera la proxima fecha del calendario (D34) | `PortfolioStrategy.decide` |
| **Hueco de datos** | El reloj salta las velas base que no existen; la orden pendiente llena en la apertura de la proxima vela, con la marca de hueco, y el loop se entera en el tick siguiente; las ordenes en reposo se resuelven con la regla de salto; el funding del hueco se cobra igual (D20) | `HistoricalClock`, `SimulatedVenue` |
| **`clientOrderId` repetido** | El venue responde `REJECTED(DUPLICATE_CLIENT_ORDER_ID)`; con D17 solo pasa si el loop reenvia la misma decision, que es justo lo que F2.2 quiere atrapar | `SimulatedVenue.place_order` |
| **Un `float` entra a una cuenta de dinero** | `FloatOperation` levanta dentro de `money_context()`; una comparacion por igualdad deja la bandera y la corrida falla al final (`assert_clean_flags`) | `domain/money.py` |
| **Un producto se redondea sin que nadie lo pida** | `Inexact` levanta en el contexto de la corrida | `domain/money.py` |
| **El libro no cierra** | `InvariantViolation` con el evento, la clave y las dos cuentas; la corrida termina | `ledger/invariants.py` |
| **Una estrategia pide un valor posterior a `now`** | `LookAheadError` | `MarketView` |
| **Funding con `mark_price` pedido y ausente** | Error al llegar a ese evento, no un respaldo a la apertura (D12) | `MarkPricePricing` |
| **Ruina** | Hay cuotas y la valuacion da cero o menos: la corrida termina con `ruined_at`, sin error (D32) | `TradingLoop` |
| **Una vela base que no es el agregado de sus minutos** | `FeedError` al construir el `InstrumentData`: el descenso perezoso dejaria de ser exacto (D7) | `InstrumentData` |

### 5.6 Reinicio (preparacion de F3.10)

En memoria, un "reinicio" es: tirar el `Book` y reconstruirlo con
`Ledger.replay(journal, assets, ...)` a mitad de la corrida, y seguir. El
venue simulado no se reinicia (es el exchange, la fuente de verdad: invariante
4). Como los eventos traen el margen, los flujos y las cuotas (D26, D15), el
replay reconstruye **todo** el estado del libro, margen y cuotas incluidos,
sin preguntarle nada al venue. Lo que no sale del diario y no es del libro: la
serie de valor cuota por vela, que depende de precios y la lleva el loop, y
lo que guarda el `OrderManager` (el `OrderTag` de cada orden, el estado de las
salidas); en esta fase quedan en memoria, y como se persisten es de la Fase 5
(seccion 9). Un test corre la misma corrida con un reinicio forzado del libro
en un tick al azar y exige el mismo `RunResult` y que la comparacion contra el
venue siga cerrando (seccion 6). La reconstruccion desde el exchange y la
conciliacion con tolerancia son de la Fase 5.

---

## 6. TESTS

Archivos nuevos: `tests/test_money.py`, `tests/test_money_static.py` (los
escaneos), `tests/test_domain_series.py`, `tests/test_venue_instruments.py`,
`tests/test_venue_margin.py`, `tests/test_venue_cost.py`,
`tests/test_venue_base.py`, `tests/test_venue_simulated.py`,
`tests/test_venue_resolution.py`, `tests/test_venue_properties.py`,
`tests/test_ledger_journal.py`, `tests/test_ledger_book.py`,
`tests/test_ledger_properties.py`, `tests/test_ledger_reconcile.py`,
`tests/test_engine_clock_feed.py`, `tests/test_engine_exits.py`,
`tests/test_engine_risk.py`, `tests/test_engine_orders.py`,
`tests/test_engine_translate.py`, `tests/test_engine_validate.py`,
`tests/test_engine_strategies.py`, `tests/test_engine_loop.py`,
`tests/test_engine_lookahead.py`, `tests/test_engine_reproduces_seed.py`,
`tests/test_engine_portfolio.py`, `tests/test_engine_twin.py`,
`tests/test_engine_results_metrics.py`, `tests/test_engine_speed.py`,
`tests/test_config_engine_yaml.py`, `tests/test_warmup_psar_acceleration.py`,
`tests/test_metrics_reference.py`, `tests/test_motor_reproduccion.py`, y los
helpers `tests/helpers_ledger.py` (el generador de eventos de F3.12),
`tests/helpers_venue.py` y `tests/helpers_engine.py` (velas enteras
sinteticas de 1 minuto y su vela base, `IncrementalFeed`, `FaultyVenue`, la
transcripcion de proteccion, un `RunSpec` minimo, `run_checked`).

**Ningun test toca `data/` ni la red.** Las velas son sinteticas, como en
`tests/helpers_backtest.py`, pero en enteros escalados.

**H** marca property tests con `hypothesis`, con la razon. **LA-T1** a
**LA-T11** marcan los once tests que pidio el `ledger-auditor` en su primera
pasada; **LA-T12** y **LA-T13**, los dos de la segunda.

**El chequeo comun.** Todo test que corre el motor entero lo hace con
`helpers_engine.run_checked(spec, data)`, que al terminar verifica, sobre el
libro final y sobre `Ledger.replay(journal)`:

- `check_all` (I1 a I6, con `check_positions` incluido: **LA-T11**, LA-V3);
- que el libro coincide con el venue simulado (**LA-T1**; ademas el
  `ExactReconciler` ya corrio en cada tick);
- que **la caja de cada sleeve coincide con el bolsillo del venue**
  (`pocket_balances`, D35): el unico control de la atribucion entre sleeves;
- **el oraculo desde cantidad y precio (LA-T13)**: el test recorre el diario
  y recalcula la caja en la moneda de la cuenta desde `qty` y `price` de cada
  fill (**no** desde `quote_qty`), con enteros o `Fraction`: aportes, mas
  ventas, menos compras, menos comisiones cobradas en quote, menos cargos de
  liquidacion, menos funding, mas el PnL de USD-M (por viaje: lo que entro
  por los fills que reducen menos lo que costaron los que abren). Con specs
  reales tiene que dar **exacto**; con specs neutrales, dentro de una unidad
  por fill y **del lado conservador** (la caja real nunca por encima de la
  recalculada). La unica holgura mas es una unidad por cada reduccion parcial
  de un viaje de USD-M que quedo **abierto** al final: ahi el realizado
  depende de como se repartio el nocional. Es el control independiente de
  los montos que calcula el venue;
- que el diario no tiene ningun `Adjustment` (**LA-T6**);
- que las banderas `FloatOperation` e `Inexact` del contexto estan limpias
  (**LA-T10**);
- que el contador `unprotected` es cero (D33: con el venue simulado sin
  envolver, una posicion sin proteccion es un error del motor).

"La invariante se verifica despues de cada evento en todos los tests" (F3,
criterio) no depende de que cada test se acuerde.

**La transcripcion de proteccion** (mitigacion de la integracion tardia que
pidio el `design-reviewer`). `helpers_engine.PROTECTION_TRANSCRIPT` es una
secuencia fija, con numeros, sobre velas sinteticas fijas: una entrada con
proteccion adjunta → su fill → el stop movido (un reemplazo de lista) → el
fill de la pata. Tiene dos mitades: los `OrderRequest` y `OrderList` que el
motor manda, y los `VenueEvent` y acks que el venue responde. Se escribe en el
paso 13, antes de la tanda 3. **El frente del venue la tiene que emitir** (con
esos pedidos, el `SimulatedVenue` responde exactamente esos eventos) **y el
frente de decision la tiene que consumir** (con esos eventos, el
`OrderManager` queda en el estado esperado, y con esas decisiones `risk.plan`
arma exactamente esos pedidos), cada uno en su frente. Si las dos mitades no
encajan, se ve en la tanda 3 y no en el paso 22.

### 6.1 Tabla

| Test | Propiedad que protege | Falla real que atrapa |
|---|---|---|
| **money y domain** | | |
| `test_from_scaled_is_exact` **H** (enteros con signo hasta 9e18, exponentes -8 y -2; y rechazo de `numpy.int64`, `bool` y `float`). Property: el espacio de enteros es enorme y el error tipico aparece en los bordes (cero, negativos, potencias de 10) | F2.4: entero del store → `Decimal` digito a digito; LA-V4 | Conversion que pasa por `float` en el camino; un `from_scaled(int(nivel_float))` |
| `test_to_scaled_is_exact_or_raises` **H** (ida y vuelta con `from_scaled`; un valor que no es multiplo de 1e-8 levanta) | LA-V19 | Un `int(nivel * 10**8)` que trunca callado al guardar un nivel |
| `test_float_raises_inside_money_context` (constructor, suma, comparacion de orden, `numpy.float64`) | Invariante 2: un `float` en una cuenta de dinero levanta | Un `float(...)` "provisorio" en el riesgo o en el venue |
| `test_float_equality_leaves_a_flag_that_fails_the_run` (**LA-T10**): `Decimal("0.1") == 0.1` no levanta, pero `assert_clean_flags()` si; **tambien cuando la igualdad ocurre dentro de un helper** (la bandera se propaga) | LA-V4, LA-V19 | Una comparacion `== 0.0` contra un importe, que da `False` en silencio; una bandera perdida en el contexto anidado |
| `test_inexact_raises_outside_the_helpers` (un producto de mas de 40 digitos levanta; `quantize`, `ratio` y `split` redondean sin ensuciar el contexto; **el producto intermedio de `ratio` y `split` levanta si pasa la precision**) | LA-V4, LA-V19 | Un producto que se redondea callado |
| `test_helpers_require_decimal_inputs` (`quantize`, `ratio` y `split` con un `int` o un `float`: `MoneyError`) | LA-V19 | Un `float` lavado por un helper |
| `test_money_context_is_local` (el contexto global queda igual despues de una corrida; dos hilos con contextos distintos) | FM.10, sin estado global | Un `getcontext().prec = ...` que cambia el resultado de la corrida siguiente en el mismo proceso |
| `test_dm1_rounding_table_row_by_row` (**una afirmacion por fila de la tabla de DM1**, no por regla: cada fila con su `Rule`, sus argumentos, los dos signos y un paso que no es potencia de 10; `CHARGE`, `CREDIT` y `QTY` rechazan magnitudes negativas; **un piso sobre la entrada redondea hacia el lado adverso, o sea hacia la entrada**; **el fill de una compra con slippage redondea hacia arriba**) | Direccion de redondeo declarada (DM1, F2.5); LA-V5, LA-V19 | Un stop redondeado hacia la entrada; un piso que asegura mas ganancia de la que hay; una comision con signo redondeada a favor |
| `test_split_parts_sum_exactly` **H** (**LA-T2**, mitad): N partes de un total al azar, la ultima se lleva el resto; la suma es el total. Property: el contraejemplo vive en restos raros | DM1, fila de `SPLIT` | Un costo base que queda con un 1e-8 huerfano despues de N ventas parciales |
| `test_config_number_goes_through_repr` | D16 | `Decimal(0.05)` = 0,05000000000000000277 en un nivel de stop |
| `test_no_float_in_money_paths` (escaneo: ni `float(`, ni `Decimal(` con argumento que no sea literal de texto o entero, ni `round(`, `int(`, `//`, `%`, `divmod(`, `math.floor`, `math.ceil`, `math.trunc`, `.to_integral_value(`, `.quantize(`, en `domain`, `venue`, `ledger` y **todo** `engine` salvo `results.py`, `metrics.py` y `segments.py`; excepciones: `money.py`, y `int(` en `series.py`) | Invariante 2 (8.3, punto 4); LA-V4, LA-V19 | Un nivel de dinero calculado desde un indicador `float` a mano; un `round()` o un `//` que saltea `Rule`; un `int()` que trunca un `Decimal` |
| `test_no_bare_except_in_money_packages` (escaneo estatico de `domain`, `venue`, `ledger`, `engine`: ni `except:` ni `except Exception` sin re-raise) | Restriccion 3 del bloque F3, `CLAUDE.md` seccion 7 | El `except` que en Aurum se tragaba el error de persistencia |
| `test_domain_imports_nothing_from_the_project` (escaneo) y `test_money_scale_matches_the_store` (`10**8 == data.candles.SCALE`) | DR-C13 | `domain` importando `data.timeframes` |
| `test_exact_bars_accessors_return_python_ints` y `test_span_selects_the_minutes_of_a_base_bar` | D5, seccion 10 | Un producto de `numpy.int64` que desborda callado |
| **instruments, margin, cost** | | |
| `test_quantized_sell_never_exceeds_balance` **H** (saldos y pasos al azar). Property: es el criterio de aceptacion del bloque F2 y el contraejemplo vive en combinaciones raras de paso y saldo | F2.5 | Vender mas de lo que hay por redondear hacia arriba |
| `test_validate_order_rejects_before_sending` (bajo minimo, fuera de paso, fuera de tick, simbolo inexistente) | F2.6 | Una orden que Binance rechazaria llega al venue |
| `test_spec_book_picks_the_row_by_date` y `test_overlapping_or_gapped_rows_are_rejected` | DM2 | El minimo de 100 USDT aplicado a 2020, o una fecha sin spec que cae en un default |
| `test_real_spec_book_requires_tick_times_step_in_quote_precision` | LA-B2: "el monto en quote es exacto" asertado | Una spec real con `tick x step` de 9 decimales que obligaria a redondear en silencio |
| `test_missing_spec_is_an_error_not_neutral` | D24 | Un instrumento sin spec real corre con specs neutrales sin aviso |
| `test_parse_exchange_info_fails_loud` (campo faltante, tipo raro, filtro ausente, respuesta vacia) | F2.7 | Un `.get(..., 0)` que convierte un parseo roto en un nocional minimo de cero |
| `test_snapshot_matches_yaml` (paso 31, cuando exista la foto) | DM2: la fila vigente del YAML es la de la foto | Un paso de cantidad transcripto mal a mano |
| `test_is_unsellable_cases` (bajo el paso, bajo la cantidad minima, bajo el nocional minimo, y justo en cada borde) | LA-B1, LA-V13 | Dos definiciones de polvo que difieren en un borde |
| `test_validate_trailing_is_the_single_rule` (sin limites en la spec; fuera de la grilla; fuera del rango; serie de resolucion que no es de 1 minuto) | D7, D18, DR-V6 | "Trailing exige 1 minuto" escrito tres veces y distinto |
| `test_liquidation_price_cases` (largo **y corto**, L = 1, 2, 3, 5, 10, con `cum`, con los tres `mmr` del universo; numeros calculados a mano en el test con la formula de D8; el recalculo con un margen menor; **con el nocional de entrada, no con un precio medio**; **con margen cero la liquidacion queda del otro lado de la entrada**) | FM.2; LA-V9; LA-B3; LA-V21 | Signo invertido en el corto; `mmr` aplicado sobre el margen en vez del nocional; una liquidacion que no se mueve cuando el funding baja el margen |
| `test_stop_rule_cap_and_exact_formula` (el tope: 30% de lo puesto pasa y 30,01% no, con cualquier L; la formula exacta: 3x → stop maximo 11,02% del precio largo y 10,93% corto; 30% de lo puesto pasa la formula en todo el universo hasta 10x, tambien con el redondeo al tick; un tramo con `mmr` mas alto donde el tope pasa y la formula no; con specs neutrales la formula admite un tercio justo) | Regla de distancia (D8) | Factor 3 aplicado al reves; el tope usado sin la red de seguridad; la tabla redonda del roadmap usada en lugar de la formula |
| `test_stop_rule_does_not_apply_at_1x` (`stop_rule_applies`, `check_stop_config` y `check_stop` devuelven `NOT_APPLICABLE` con `leverage = 1`) y `test_stop_rule_has_a_single_home` (escaneo: el literal del tope y el factor 3 no aparecen fuera de `venue/margin.py`, y ni `config/schema.py`, ni `engine/risk.py`, ni `engine/validate.py` comparan el apalancamiento contra 1 para decidir si rige la regla: preguntan a `margin`) | D8, DR-C14 | Dos `if leverage > 1` que con el tiempo dicen cosas distintas |
| `test_liquidation_loses_exactly_the_remaining_margin` (`realized_pnl == s x (quote_qty - entry_notional)`, `realized_pnl - liquidation_fee == -margin`, `liquidation_fee >= 0`, largo y corto; **con el margen ya comido por el funding el PnL es positivo y el test lo afirma**) | D8, LA-V11, LA-B6a | Un cargo de liquidacion negativo; un chequeo de signo que mata la corrida |
| `test_commission_asset_spot_received_and_perp_quote` (y comision de monto cero valida) | F3.6, D11 | Comision de una compra spot cobrada en USDT cuando es BTC |
| `test_cost_override_by_pair` (comision y slippage; una excepcion sobre un instrumento inexistente es error; no puede pisar `fee_asset`) | D13 | La comision del mercado aplicada a un par que paga otra; una excepcion con el simbolo mal escrito que nunca rige |
| `test_cost_scenarios_carry_the_account_table` (los dos escenarios reales dan los numeros de la tabla de D13, con fecha y fuente, y slippage de 5 puntos basicos) | D13 | Un cero de mas en `costs.yaml` |
| `test_entry_fee_rate_in_quote` (USD-M: la tasa; spot con `quote`: la tasa; spot con `received`: 0) | DM4, LA-V1 | La comision reservada dos veces, o ninguna |
| **ledger** | | |
| `test_invariants_hold_after_every_event` **H**, con el generador completo de F3.12 (`helpers_ledger`): aportes y retiros repartidos por sleeve **con sus cuotas**, transferencias, fills de apertura, aumento, parcial, parcial de parcial, cierre con y sin residuo, `flip` en dos fills, comisiones en quote, **en base** y **en un tercer activo** (con su tenencia, su deposito valuado y su compra a nombre de la cuenta), comision de monto cero, comision mayor que el resultado, funding de los dos signos **contra el margen y con excedente contra la caja**, liquidacion (**con PnL negativo y positivo**), **cantidad cero** (rechazada), **reloj desordenado** (`at` no monotono), **reinicios** (replay en un punto al azar y seguir) y un porcentaje de eventos invalidos (incluido `Adjustment`). Property: la secuencia es el espacio de busqueda; ningun ejemplo a mano cubre "parcial de una parcial con comision en BTC despues de un funding negativo y antes de un reinicio" | F3.4, F3.12, D11 | Un asiento que mueve una punta y no la otra; una comision en base que no baja el costo base; una comision en BNB que no cierra por sleeve |
| `test_replay_equals_incremental` **H** (mismo generador) | F3.3: el estado es proyeccion del diario, **margen y cuotas incluidos** | Estado que depende de algo fuera del diario (un cache, el orden de un dict, un margen que solo sabia el venue, las cuotas) |
| `test_cash_oracle_from_events` **H** (**LA-T3**, nivel del libro): sobre **la caja**, que no necesita valuacion. Al final de cada secuencia con USD-M plano, el test calcula **desde los eventos, sin usar `flows` ni el libro**: `caja en quote == aportes en quote + ventas spot - compras spot - comisiones cobradas en quote - cargos de liquidacion - funding pagado + PnL de USD-M` (este ultimo, desde los `quote_qty` de cada viaje); y, aparte, `capital_libro - caja == costo de residuos y tenencias`. Property: mismo generador | La invariante 3 contra una cuenta que no es la del codigo | Las dos invariantes leyendo mal el mismo evento. (La formula anterior, `aportes + ventas - compras - comisiones == capital_libro`, **no cerraba**: contaba dos veces las comisiones en base, que ya estan dentro de "compras", y no restaba el costo del residuo; ejecutado por el auditor, 2,458 de diferencia en dos viajes) |
| `test_flat_implies_zero_cost_and_margin` **H** (**LA-T2**) | I6a | Costo base o margen huerfano en una posicion cerrada |
| `test_unit_cost_moves_only_as_each_entry_allows` **H** (**LA-T4**; hereda LA-B8): despues de cada asiento, el chequeo local de I6c; y, con un `Book` al que se le inyecta un costo de residuo multiplicado por 0,6, por 1,3 y por 2, la invariante salta en el asiento que lo produce | I6c | La lectura mala de LA-B1: el polvo con un costo de 156.501 por BTC; un error de costo entre 0,54 y 1,36 veces el real, que el rango acumulado no veia |
| `test_unit_cost_step_accepts_the_neutral_specs_example` (el ejemplo de LA-B2, compra y venta en corto de USD-M: I6c no salta) | LA-B8 | Una invariante que salta en la primera compra con specs neutrales, que son el camino de CI |
| `test_every_amount_is_a_multiple_of_its_precision` **H** (**LA-T5**) | I6d, F3.5 | Un saldo con 16 decimales por un producto sin cuantizar |
| `test_book_bounds_on_what_the_venue_reports` (las cuatro cotas de 4.2, una por una, con un evento fabricado que la viola: funding con el signo al reves para ese lado y esa tasa; `quote_qty` a mas de una unidad, y a menos de una unidad pero del lado que crea dinero; una liquidacion con el PnL y el cargo repartidos distinto; un fill que reduce y pierde mas que el margen que libera) | LA-B7 | Un monto mal calculado por el venue, que el libro copia y la comparacion no ve |
| `test_book_rejects_cash_below_margins` (un funding fabricado que deja la caja de USD-M por debajo de los margenes, o el margen negativo: `InvariantViolation`) | I3, LA-B3, LA-B6a | El saldo negativo del ejemplo de LA-B3; un margen de -640,80 sin que nada salte |
| `test_funding_over_the_margin_entry` (el ejemplo de 4.2: margen 1,20, pago 1,80; se rechaza `margin_delta` menor que `wallet_flow`, y un excedente con margen que no queda en cero) | LA-B6a | Un excedente que sale del margen de otra posicion |
| `test_spot_qty_is_the_net_balance` y `test_dust_merges_into_the_next_position` (compra con comision en base, venta "total" con residuo, compra siguiente) | LA-B1, I4 | El polvo acumulado viaje a viaje; un `CLOSE` que no puede cerrar nunca |
| `test_neutral_specs_buy_closes_exactly` (el ejemplo de LA-B2: 0,01234567 a 61234,56789012) | LA-B2 | Una invariante abierta por 5,98e-9 que alguien "arregla" con una tolerancia |
| `test_usdm_realized_must_match_the_notional` (un `Fill` con `realized_pnl` distinto de `s_pos x (Q - B)` se rechaza) | D26, I6b | El PnL informado y el nocional de entrada divergiendo sin detector |
| `test_third_asset_commission_entry` (el ejemplo de 4.2: tenencia, costo, cobro entre sleeves, I2 por sleeve; **dos depositos y reparto con redondeo; consumo total; tenencia en cero o insuficiente: `LedgerError`, no una division por cero; comision con otro sleeve que su fill: rechazada**) y `test_account_purchase_goes_to_holdings` (un `Fill` de compra con sleeve `cuenta` no toca `positions`; vender o retirar una tenencia: `LedgerError`) | D11, LA-B5, LA-V17 | Una comision en BNB que deja la identidad abierta, o que le sale gratis a la estrategia; una compra de BNB que aparece como posicion de una estrategia |
| `test_sleeves_partition_every_balance` y `test_sleeve_cannot_go_negative` (el ejemplo de LA-B3 con dos sleeves: el agresivo no le pide al conservador) | I5, I3, D10 | Un sleeve financiando a otro sin aviso |
| `test_deposit_in_non_quote_asset_needs_value_and_account_owner` | LA-B5 | Un deposito de BTC que mezcla unidades en la identidad |
| `test_units_live_in_the_journal` (las cuotas del libro son la suma de las de sus depositos menos las de sus retiros; el replay las reconstruye) | D15, LA-V22 | Cuotas que solo conocia el loop y se pierden en un reinicio |
| `test_adjustment_is_an_error_in_backtest` (**LA-T6**, mitad) | D26, cambio e | El ajuste de -1,788 que "arregla" el funding invertido |
| `test_append_batch_is_atomic` (falla el segundo de tres: no entra ninguno, **libro y `Tally` reproyectados**; el evento siguiente cierra I1) | LA-V7, LA-V25 | Un `Fill` sin su `Commission`; un `Tally` que quedo con medio lote y hace saltar I1 en el evento siguiente |
| `test_ledger_requires_the_money_context` | LA-V4 | Tests del libro corriendo con precision 28 y sin traps |
| `test_rejected_event_leaves_journal_and_book_unchanged` (cantidad cero, `role` incoherente, comision sin fill, fill que cruza cero) | F3.1, restriccion 3 del bloque F3 | Un evento malo que queda a medio aplicar |
| `test_negative_balance_raises_never_clamps` | Restriccion 2 del bloque F3 | Un `max(0, ...)` que esconde una venta de mas |
| `test_journal_has_no_mutation_api` (introspeccion: ningun metodo publico de `MemoryJournal` salvo `append`, `append_batch`, `__iter__`, `since`, `__len__`; eventos `frozen`) | F3.1 | Un `journal[i] = ...` "para corregir" |
| `test_conservation_uses_an_independent_tally` (se inyecta un `Book` con un asiento roto; la invariante lo ve) y `test_flows_is_a_pure_function_of_the_event` (su firma no recibe el libro; un `Fill` spot trae su base y su quote) | I1 compara contra otra cuenta, no contra si misma; DR-V9 | Una invariante que recalcula con el mismo codigo que verifica |
| `test_pnl_identity_per_sleeve_and_total` | I2, D10 | Un aporte repartido entre sleeves que no suma |
| `test_position_qty_is_unsigned_and_matches_the_fills` (`side_sign x qty` es la suma con signo de los fills, largo y corto) | I4, LA-V25 | Un corto con cantidad negativa en un lado y positiva en el otro |
| `test_fiscal_fields_present_on_every_fill` | F3.11 | Una operacion sin activo de comision |
| `test_funding_sign_convention` (largo con tasa positiva: `wallet_flow < 0`, `funding_paid` sube; corto cobra; tasa negativa al reves; mira el reporte, no solo la invariante) | F3.7, LA-V6 | Signo del funding invertido en el corto; los dos lados equivocados igual |
| `test_exact_reconciler_reports_every_divergence` (saldo distinto, clave que falta de un lado, cantidad, margen, **nocional de entrada**; libre mas bloqueado) | D26, cambio b; LA-V20 | Una comparacion que solo mira las claves del libro y no ve lo que el venue tiene de mas |
| **venue: interfaz** | | |
| `test_order_list_shape_is_validated` (mas de dos patas, dos del mismo lado del precio, patas de lados distintos, sin `reduce_only`) | D29 | Una lista que Binance rechazaria |
| `test_exactly_one_of_qty_quote_amount_close_position` | D29 | Una orden con cantidad y `close_position` a la vez |
| `test_client_and_list_ids_are_deterministic_and_distinct` | D17 | Un stop movido que reusa el identificador |
| `test_account_snapshot_adds_free_and_locked` (y lleva el nocional de entrada de cada posicion) | D26 | La comparacion mirando solo el saldo libre |
| `test_would_trigger_immediately_is_strict_and_mirrored` (largo y corto; justo en el nivel dispara) | D18 regla 4, DR-V11 | El borde estricto o no, distinto entre la decision y el venue |
| `test_interface_carries_no_simulator_vocabulary` (introspeccion de `venue/base.py`: ningun evento tiene `phase`, `reference_price` de modelo ni `after_gap`; `OrderRequest` no tiene `tag` ni `leverage`; `Venue` no tiene `transfer`; `OrderState` no contiene un `OrderRequest`) | DR-V4, restriccion 3 | Un adaptador de Binance obligado a inventar fases o a cachear el pedido original |
| `test_protection_transcript_is_well_formed` (paso 13, en `tests/test_engine_clock_feed.py`: la transcripcion fija de `helpers_engine` cumple la interfaz: identificadores, formas de lista, orden de `seq`) | Mitigacion de la integracion tardia | Dos frentes programando contra una transcripcion que ya es invalida |
| **venue simulado** | | |
| `test_venue_implements_the_whole_interface` | F2.1 | Un metodo de la interfaz sin implementar que recien explota en la Fase 4 |
| `test_venue_money_is_computed_once` (lo que el fill informa es exactamente lo que cambio en `balances()` y `positions()`) | D26, cambio a | Un fill que informa un monto y aplica otro |
| `test_simulated_venue_emits_the_protection_transcript` (con los pedidos de la transcripcion sobre sus velas, el venue responde exactamente sus eventos) | Union de los frentes del venue y de decision | Un `attached`, un `close_position` o un reemplazo que significan otra cosa de un lado que del otro |
| `test_market_order_fills_at_next_open` (y el venue lo informa en el `poll` del tick siguiente) | F4.3, D7 | Fill al cierre de la vela que decide (el sesgo optimista del motor viejo) |
| `test_poll_returns_everything_once_in_seq_order` (un `poll` por tick: trae los fills de mercado del tick anterior y, despues, el funding de ese instante; dos `poll` seguidos con el mismo instante no repiten nada) | D7 | Un evento devuelto dos veces o salteado; un funding de la apertura aplicado antes que la entrada |
| `test_bar_path_is_adverse_first` (largo: apertura, minimo, maximo, cierre; corto: el espejo; sin posicion con entradas en reposo: el lado que abririan) | D7 | El orden por defecto de otro motor |
| `test_stop_wins_tie_with_take_profit` (los dos modelos de fill, largo y corto, resolviendo por vela base y por minuto) | F4.7 | Take profit tomado en una vela donde tambien pego el stop |
| `test_stop_gap_fills_at_open` y `test_tp_gap_fills_at_level` (largo y corto) | Regla de salto (M3) | Stop llenado en su nivel cuando la vela abrio peor |
| `test_tp_gap_at_the_open_fills_before_a_later_stop` | La diferencia declarada R8 (D7), decidida por Santi | Que la diferencia con el motor semilla cambie sin que nadie lo decida |
| `test_stop_touching_exact_level_fills` | Deuda del motor semilla resuelta (`CLAUDE.md` seccion 5: el ulp) | Comparacion en `float` que deja un stop sin llenar |
| `test_attached_protection_covers_the_entry_candle` | 5.2 paso 11 | Vela de entrada sin stop (la proteccion activada un tick tarde) |
| `test_entry_filled_inside_the_bar_cannot_take_profit_in_it` (un escalon que llena en el minimo y un maximo que toca el take profit en la misma vela) | D7, regla 4 | Un escalon que compra abajo y vende arriba en la misma vela |
| `test_linked_entries_are_cancelled_when_the_position_goes_flat` (el take profit de una escalera llena dentro de la vela y despues el precio baja hasta un escalon: el escalon ya no esta) | D29, D37 | Una posicion nueva sin proteccion abierta por un escalon huerfano |
| `test_one_minute_resolution_decides_by_the_minute` (stop y take profit en la misma vela base, en minutos distintos: gana el que cayo primero) | D7 | La resolucion de 1 minuto cableada pero resolviendo con la vela base |
| `test_resolution_series_is_the_one_the_tape_gives` (un instrumento nombrado en `base_bar` se resuelve con su vela base aunque tenga serie de 1 minuto; el resto, con la de 1 minuto) | D7, DR-B2, DR-V6 | Una resolucion elegida por si el dato esta o no |
| `test_lazy_descent_equals_minute_by_minute` **H** (velas de 1 minuto y niveles al azar, con y sin trailing, **y con una posicion apalancada que paga funding dentro de la vela base, en velas de 4 horas y de un dia**: mismo resultado bajando siempre que con el chequeo previo). Property: el chequeo previo es una optimizacion y su unica prueba es la igualdad | D7, D23, LA-V15 | Un nivel que el chequeo previo no vio; un trailing que no se actualizo en una vela sin descenso; una liquidacion recalculada por el funding que cayo en un rango ya descartado |
| `test_trailing_cases` (activacion en el punto favorable, maximo seguido, disparo en el adverso, salto en la apertura, minimo en el corto; antes de activar no dispara) | D18, D | Un trailing que arranca activo; un nivel que baja |
| `test_trailing_is_rejected_on_a_base_bar_instrument_or_off_grid` | D7, D18 | Un trailing "aproximado" sobre velas diarias |
| `test_order_list_cancels_the_other_leg`, `test_spot_list_locks_the_balance_once`, `test_second_resting_sell_outside_a_list_is_rejected`, `test_replace_order_list_is_atomic` (devuelve `REPLACED` o `REJECTED_OLD_INTACT`; nunca `REJECTED_OLD_LOST`), `test_stop_that_would_trigger_immediately_is_rejected`, `test_close_position_leg_uses_the_position_at_trigger` | D29, D33 | Stop y take profit llenando los dos; una proteccion que no cubre el escalon que acaba de llenar |
| `test_set_leverage_applies_to_later_opening_fills` (el fill que abre despues usa el apalancamiento vigente; un cambio con una posicion abierta o con ordenes de entrada en reposo, o un valor por encima del maximo del tramo: `LeverageAck` rechazado; repetir el valor vigente se acepta) | D29, DR-V4 | Dos canales para el apalancamiento que no coinciden |
| `test_pessimistic_limit_needs_penetration` y `test_optimistic_and_pessimistic_differ` (serie construida donde el take profit se toca justo) | F4.10, criterio de aceptacion | Dos modos que dan lo mismo y no sirven para detectar artefactos de ejecucion |
| `test_market_order_fills_up_to_the_cap_and_the_rest_expires` (tope contra la ventana anterior; el remanente de un limite sigue en reposo) | F4.11, D4.2, DR-C8 | Una orden que llena entera pasando el tope |
| `test_participation_window_only_looks_back` (el tope de un fill no cambia al agregar velas posteriores; **el minuto del propio fill de una orden en reposo no entra en su ventana**) | D4.2, invariante 1, LA-V24 | Un tope que usa volumen que todavia no paso |
| `test_funding_phase_rules` (evento en la apertura de entrada se cobra; en la apertura de salida por señal, no; antes del minuto del stop, si; en el cierre de ese minuto, no) **H** sobre la posicion del evento dentro de la tenencia. Property: es la regla de M8 escrita como orden de claves, y los bordes son el riesgo | D7, F3.7, F4.9, LA-V10 | Funding cobrado una vela de mas o de menos; un evento futuro aplicado antes (invariante 1) |
| `test_paid_funding_comes_out_of_the_isolated_margin` (el margen baja, `LP` se acerca, la caja libre no cambia; el cobrado no toca el margen) | LA-B3, D8 | El saldo por debajo del margen bloqueado |
| `test_funding_over_the_margin_uses_the_pocket_then_liquidates` (el ejemplo de D8: margen a cero; el excedente sale de la caja libre **de ese bolsillo**, no del de otro sleeve; cuando no alcanza, liquida y no cobra ese funding; cuenta `funding_liquidations`) | LA-B6a, D35 | Un margen negativo; un funding de un sleeve pagado con caja de otro |
| `test_liquidation_goes_before_market_fills_at_the_open` (el ejemplo de D8: 3x, apertura en 39.000 despues de un hueco, con una salida por señal pendiente; y en una vuelta de lado; y un stop empeorado que cruzaria la liquidacion) | LA-B6b | Una salida a mercado que pierde 149 USDT mas que el margen aislado sin que nada salte |
| `test_counters_of_the_eroded_stop_rule` (funding pagado durante meses: `stop_rule_eroded` y `liq_before_stop` cuentan lo que la tabla de D8 dice) | LA-V14 | Una variante apalancada de larga duracion reportada como si la regla siguiera valiendo |
| `test_spot_rejects_short_and_leverage` y `test_spot_never_pays_funding` | FM.6 | Un corto en spot que el exploratorio permitia sobre un perpetuo sintetico |
| `test_synthetic_perp_requires_declared_no_funding` | D12, M8 | Un perpetuo real corrido sin funding por olvido |
| `test_liquidation_loses_isolated_margin`, `test_liquidation_through_a_gap` y `test_liquidation_fee_is_not_a_commission` | D8, LA-V11 | Liquidacion que pierde solo hasta el stop; comisiones infladas en el reporte |
| `test_duplicate_client_order_id_is_rejected` | F2.2 en la firma, D17 | Un reintento que abre una segunda posicion |
| `test_insufficient_margin_is_rejected_by_the_pocket` (dos sleeves en la billetera de futuros: uno no puede abrir con la caja del otro) | 5.5, D35 | Una orden aceptada con caja ajena, y la corrida muerta despues por I3 |
| `test_quote_amount_buy_never_lacks_balance` **H** (**LA-T9**; precio de apertura al azar contra el cierre de decision, **con comision en quote y en base**) | D19, LA-V1 | El saldo de -0,5998 del ejemplo de LA-V1 |
| `test_gap_fill_is_flagged` (en `fill_details()`, no en el evento) | D20 | Una orden que cruza un hueco de dias sin que nadie lo sepa |
| `test_market_order_at_end_fills_at_last_close` | D14 | Posicion que queda abierta al final sin valuar su salida |
| `test_cash_movement_carries_its_ref_and_credits_the_pockets` | D15, D35 | Un aporte que el loop no puede repartir como lo repartio el venue |
| `test_simulated_venue_never_fails_on_purpose` (ningun camino del venue simulado devuelve `REJECTED_OLD_LOST` ni rechaza una proteccion adjunta bien formada) | D33 | Una falla de Binance simulada a medias, que nadie decidio modelar |
| **venue simulado: propiedades (`test_venue_properties.py`)** | | |
| `test_venue_never_loses_more_than_the_isolated_margin` **H** (**LA-T12**): con funding, saltos y huecos al azar sobre posiciones apalancadas largas y cortas, con stop y sin stop, con uno y dos bolsillos: ningun bolsillo queda con caja negativa; ningun margen negativo; en cada billetera de futuros la caja es mayor o igual que la suma de los margenes; y **ningun fill que reduce pierde mas que el margen que libera, mas una unidad de redondeo**. Property: los dos caminos que encontro el auditor eran combinaciones raras (un hueco con una salida pendiente; meses de funding con la posicion en ganancia), y puede haber un tercero | LA-B6, I3 al nivel del venue | El venue emitiendo una secuencia que el libro tiene que rechazar: la corrida muerta en un camino legitimo de mercado |
| `test_venue_wallet_never_below_margins` **H** (**LA-T7**, al nivel del venue: es la tercera afirmacion de LA-T12, con el generador sesgado a funding y liquidaciones) | I3, LA-B3 | "Caja >= margenes" que se cumplia solo porque el generador del libro respetaba la regla que el libro exige |
| `test_venue_round_trip_at_the_same_price_never_adds_quote` **H** (**LA-T8**, al nivel del venue): comprar y vender la misma cantidad al mismo precio, **con el redondeo del venue**, specs reales y neutrales, spot y USD-M largo y corto, deja el quote igual o menor | Direcciones de DM1 en conjunto, donde se aplican | Un redondeo que fabrica dinero con specs neutrales |
| **engine** | | |
| `test_translate_copies_the_venue_money` (cada tipo de evento; `Fill` y `Commission` siempre juntos; las partes por sleeve salen del calendario por el `ref`) | D26 | Un monto recalculado en la traduccion |
| `test_fill_role_uses_the_single_flat_function` (`CLOSE` si y solo si `flat_after`; en spot, una venta que deja un residuo invendible es `CLOSE` y una que deja uno vendible es `REDUCE`; el `OrderManager` da la misma respuesta para la misma posicion) | LA-V13, DR-C12 | Dos viajes fundidos en uno por un rol mal puesto, sin que ninguna invariante lo vea |
| `test_inverted_funding_sign_is_caught` (**LA-T1**: se corre con un traductor que invierte el signo del funding; salta `ReconciliationError` en el primer tick con funding) | D26, cambio b | El ejemplo del auditor: 1,788 USDT que nada veia |
| `test_miscalculated_venue_money_is_caught` (dos subclases de prueba del venue simulado, en `tests/helpers_venue.py`, que calculan mal **y aplican ese mismo calculo a su propia cuenta**: una con el `quote_qty` un 0,1% mayor, otra con el signo del funding invertido adentro. La comparacion libro contra venue no salta; saltan la cota del libro y el oraculo LA-T13) | LA-B7 | Lo que la comparacion no puede ver porque el libro copia |
| `test_random_market_never_breaks_the_book` **H** (**LA-T12**, por el loop): estrategias apalancadas sobre velas al azar con saltos, huecos y funding; `run_checked` entero | LA-B6 | Un camino de mercado que mata la corrida con una invariante |
| `test_no_adjustment_is_ever_built` (**LA-T6**: escaneo de que `engine` y `venue` no construyen `Adjustment`, mas el chequeo comun) | D26, cambio e | Un "ajuste" para cerrar una corrida |
| `test_journal_is_truncation_invariant` **H** sobre el punto de corte: correr sobre velas `[:k]` y sobre todas; todo lo asentado y decidido **antes de la decision del tick `k`** es identico. Resolviendo por minuto y por vela base. Property: el corte es el espacio; es el guard de look-ahead del motor entero (criterio de aceptacion, invariante 1) | Ninguna decision cambia al agregar velas posteriores | Una salida que mira la vela siguiente; un nivel que usa el maximo de toda la serie; un sizer que lee el precio de la apertura que todavia no paso |
| `test_incremental_feed_matches_batch` (simulador de vivo, D6) para una estrategia de señales con dos timeframes (paso 23) y para una cartera (paso 25), **con `window="all"` y con `window="warmup"`** | Invariante 6, criterio del bloque F4 | `prepare` que depende de cuanta historia hay; un indicador que en vivo ve una vela menos |
| `test_live_window_uses_closed_bars` (una vela de 4 horas no entra en la ventana hasta que cerro, aunque su etiqueta sea anterior a `now`) y `test_incremental_feed_resamples_the_truncated_minutes` | D6, DR-V2 | Un simulador de vivo que ve la vela superior a medio formar |
| `test_short_warmup_is_caught_by_the_live_window` (un indicador de prueba que declara menos warmup del que necesita: con `window="warmup"` el diario difiere del historico) | D30 | Un simulador de vivo que no puede ver un warmup corto |
| `test_view_refuses_the_future` (un instante posterior al ultimo `refresh`: `LookAheadError`) y `test_refresh_is_the_first_thing_in_the_tick` (con un feed que cuenta llamadas: la valuacion ya ve el cierre de `T`) | D6, DR-V3 | Acceso por indice a la serie entera desde `decide`; una valuacion con el cierre anterior en vivo |
| `test_prepared_signals_are_only_read_through_the_view` (escaneo: `strategies.py` y `portfolio.py` no guardan lo que devuelve `prepare`; `decide` no recibe arreglos) | D6, DR-C2 | Un canal a `t + 1` por fuera de la vista |
| `test_every_catalog_entry_is_in_the_lookahead_guard` (inventario: cada clase de `EXIT_RULES`, `ENTRY_PLANS`, `ENTRY_TRIGGERS`, `SIZERS`, `CALENDARS` y `FIRING_POLICIES` aparece en alguna estrategia de `test_journal_is_truncation_invariant`; las de cartera se suman en el paso 25) | Invariante 1 sobre lo que se agregue despues | Una salida nueva que mira el futuro y no corre en ningun guard (8.3, punto 1) |
| `test_schema_literals_match_catalogs` (cada `Literal` del schema que elige una entrada de catalogo tiene la suya, y al reves; todo catalogo falla con la lista de claves validas) | DR-V14 | Un nombre del YAML que cae en un `if` de la composicion |
| `test_decision_code_cannot_reach_raw_bars` (escaneo: `engine/risk.py`, `strategies.py`, `exits.py`, `portfolio.py`, `orders.py`, `intents.py` no importan `ExactBars`, `MarketTape` ni `MarketFeed`) | Invariante 1 por el sizing (8.3, punto 2) | Un sizer que lee la apertura siguiente; una salida que mira los minutos |
| `test_engine_import_graph` (escaneo: cada modulo de `engine` importa solo lo que dice su fila de la tabla de la seccion 3; sin ciclos) | DR-C17 | `risk.py` importando `portfolio.py` |
| `test_loop_has_no_mode_branches` (escaneo estatico de `engine/loop.py`: no importa `simulated`, `HistoricalClock`, `HistoricalFeed`, `ExactReconciler`; ningun `isinstance` sobre venue, reloj, feed, estrategia o conciliador; **no nombra las fases del venue simulado**) | F4.1, restricciones 1 y 3 del bloque F4; DR-V4 | Un `if backtest:` que hace que el vivo corra otra logica |
| `test_composition_only_builds` (escaneo: `engine/backtest.py` no tiene validaciones ni condiciones sobre la config fuera de llamar a `validate_run` y `build_strategy`) | Invariante 6 (8.3, punto 6); DR-V1 | Una validacion que el armado de vivo tendria que reescribir |
| `test_restart_mid_run_gives_the_same_result` (replay del libro en un tick al azar; el libro reconstruido coincide con el venue, cuotas incluidas) | 5.6, F3.12 "reinicios" | Estado del libro que no sale del diario |
| `test_strategies_ordering_is_deterministic` (dos estrategias, capital para una; exits antes que entradas; prioridad) | D4.4 | Resultado que depende del orden de un dict |
| `test_crypto_block_cap` (cinco posiciones cripto con tope 100%; la sexta se reduce o saltea) | F4.6 | Tope por simbolo en vez de por bloque |
| `test_one_owner_per_coin_and_wallet` (prohibido: una cartera con BTC en spot y otra regla sobre BTC en spot; permitido: la cartera con BTC en spot y una regla sobre el perpetuo de BTC) | D9, invariante nueva | Dos estrategias que se netean en el exchange |
| `test_target_weights_stages` (sobre `risk.plan`, sin el loop: la etapa `"sell"` emite solo las ventas del calculo autofinanciado; la etapa `"buy"` emite solo compras, por monto, con las tenencias, la caja y los precios que le dan; si lo que falta no entra en la caja, todas se achican en la misma proporcion; monto mas comision nunca supera la caja) **H** sobre tenencias, precios y caja. Property: la cota "nunca supera la caja" vive en combinaciones raras de pesos y precios | FM.4, D34, DR-C7 | Una compra de rebalanceo rechazada por saldo; las dos etapas mandadas en el mismo envio |
| `test_fixed_fraction_sizes_from_the_strategy_capital` (el ejemplo de Santi: capital 1.000, `fraction` 0,10 y 3x → 100 puestos y, con comision de 0,05%, una posicion de 299,55; el tamaño sigue al capital, no es un monto fijo; acotado por la caja libre del sleeve) | F4.4, DM4 | El tamaño fijo en dolares de Aurum; el nocional tomado por lo puesto |
| `test_risk_per_trade_is_reported` (el mismo ejemplo con stop de 30%: `risk_of_capital` 0,03 en el registro de decisiones de la entrada, en el `RoundTrip` y en `RunResult.risk_per_trade`; a 2x y a 5x da lo mismo; una entrada reducida por un tope informa menos que la config; sin stop informa la parte puesta entera; en una escalera, el presupuesto entero de la operacion por su stop) | DM4, decision de Santi del 2026-10-12 | Un riesgo por operacion que hay que deducir a mano de tres campos; un riesgo que cambia con el apalancamiento |
| `test_sizer_reserves_the_entry_commission` **H** (L de 1 a 10, comisiones de los escenarios: `margen + comision <= presupuesto`; el ejemplo de 10x con 0,1%) | DM4, LA-B3 | El 1.004,95 sobre 1.000 del ejemplo del auditor |
| `test_liquidation_distance_blocks_entry` (con los numeros de la orden y su tramo: un tramo con `mmr` mas alto donde el tope de 30% pasa y la formula exacta no; **en una escalera, con la escalera llena**; no se manda una escalera recortada) | F4.8, D8, D37 | Stop mas lejos que lo que la distancia a la liquidacion admite |
| `test_margin_pct_to_price` (15% de lo puesto a 3x → 5% del precio; 30% → 10%; a 1x devuelve el numero tal cual; el stop redondea hacia abajo y el take profit hacia arriba) y `test_exit_pieces_receive_price_fractions` (introspeccion: ni `ExitContext`, ni `ExitRule.attached`, ni `protection`, ni `LadderEntry` reciben apalancamiento) | FM.2, D28, DR-V7 | La convencion de Santi invertida; la traduccion hecha dos veces |
| `test_units_example_of_santi` (1.000 USDT a 3x en BTC a 60.000: stop 15% → 57.000; take profit 30% → 66.000; escalones 15%, 30%, 45% → 63.000, 66.000, 69.000; trailing con activacion de 9% → se activa en 61.800, y con distancia de 1% → 1% debajo del maximo, igual a 1x que a 3x; cada nivel aparece en el registro y en el resultado **en las dos unidades**) | D28 | Un porcentaje en la unidad equivocada, que a 1x no se nota |
| `test_ladder_table_of_santi` (**la tabla de D37, fila por fila**: 2% y 1,5, cinco escalones, pesos 10 y 10 con multiplicador 1,5, precio inicial 100 y stop de 30%, a 1x, 2x, 3x y 5x: los cinco niveles, el precio medio de la escalera llena y el stop; las caidas se **suman** desde la orden inicial y no se encadenan; el presupuesto se reparte por pesos normalizados y la suma es exacta, con la ultima orden en 35,7%) | F4.5, D37, D28 | Caidas encadenadas sobre el escalon anterior; caidas sin dividir por el apalancamiento; pesos leidos como proporciones del capital |
| `test_ladder_stop_must_be_beyond_the_last_rung` (una escalera cuyo stop cae entre los escalones no se construye: `EntryPlanError`; tampoco una con un nivel no positivo; una valida a 1x se construye a 2x, 3x, 5x y 10x) y `test_ladder_reserves_the_whole_ladder_and_carries_its_stop` (el capital de la escalera entera queda reservado desde el primer envio: otra entrada del sleeve no puede usarlo; tope duro de escalones; el nivel del stop viaja en el `EntryIntent`, es absoluto y cierra con motivo `sl`; una escalera con una orden bajo el nocional minimo se saltea entera) | F4.5, D37, DR-V8 | Capital del primer escalon nada mas; escalera sin stop; un escalon de mas; un stop que saltaria con la escalera a medio llenar |
| `test_ladder_intermediate_states_keep_liquidation_beyond_the_stop` (la tabla de estados intermedios de D37 con el tramo de BTC: en cada estado la liquidacion queda mas alla del escalon siguiente y del stop; una escalera extrema donde la liquidacion de la orden inicial sola queda antes que el stop se saltea entera, con `LIQUIDATION_DISTANCE`; el tope de 30% **no** se aplica por prefijo: la escalera de la tabla entra a 2x, 3x y 5x) | D37, D8 | Una posicion parcial liquidada antes de que el stop la saque; la verificacion por prefijo que se saco, vuelta a poner |
| `test_exit_catalog_cases` parametrizado por lado (largo y corto, espejo): stop solo; A; señal; A o señal, lo primero; **A recolocada cuando cambia el precio medio (`MoveFavorable`), y `tp_miss` cuando el nivel nuevo ya quedo pasado**; **B** (sube y espera la señal; rige desde la vela siguiente; toca y cierra del otro lado → `floor_miss`); **C** (un escalon atras; varios escalones en una vela; el primero deja el stop en la entrada; el ultimo no vende; toca 106 y cierra en 102,5 → `floor_miss`); **D** (arma la pata de trailing con la activacion y la distancia); **trinquete** (con ganancia sube; sube en cada vela con la señal prendida; nunca baja; si el stop no queda sobre la entrada, vende; sin ganancia vende) | FM.1, D18 | Un espejo del corto con el signo mal; un trinquete que baja; un piso por debajo de la entrada |
| `test_exit_catalog_is_polymorphic` (escaneo: `exits.py`, `axes.py`, `risk.py` sin `if ... == "long"`, `"short"`, `"stop"`...) | F4.13 | La cadena de `if` que el catalogo reemplaza |
| `test_order_manager_consumes_the_protection_transcript` (con los eventos de la transcripcion, el `OrderManager` queda con la proteccion, el `ExitState` y las notas esperadas; y `risk.plan`, con esas decisiones, arma exactamente sus pedidos) | Union de los frentes del venue y de decision | Lo mismo que `test_simulated_venue_emits_the_protection_transcript`, del otro lado |
| `test_exit_state_advances_only_on_confirmation` (con `REJECTED_OLD_INTACT` el nivel no se da por movido y se vuelve a pedir en el cierre siguiente) | D18 regla 3, D33 | Un stop que el motor cree movido y el exchange no movio |
| `test_unprotected_position_exits_at_market` (acks y eventos fabricados: reemplazo con la vieja perdida; proteccion adjunta rechazada; lista cancelada sin pedirlo; escalon que llena sobre una posicion cerrada → `due()` devuelve la salida con motivo `unprotected`; un rechazo en el ack y el mismo rechazo como evento dan lo mismo) | D33, DR-B1, DR-V10 | La decision de que hacer con una posicion sin stop viviendo en el adaptador de Binance |
| `test_order_manager_emits_complements` (una parcial que vence: complemento en la decision siguiente, `-c1`; una entrada, hasta `max_complements`; una salida, sin tope; las ordenes de una cartera no se complementan) | F4.11, D4.2, DR-C8 | Un remanente de salida abandonado |
| `test_validate_run_rejects_before_the_first_tick` (un caso por cada punto de la lista de `engine/validate.py`: datos o spec que faltan; `tradfi_perp`; **serie de 1 minuto que falta en un instrumento no nombrado**; **serie sin volumen no nombrada con el tope prendido**; trailing donde no se puede; excepcion de costos sobre un instrumento inexistente; **con apalancamiento, sin stop o con stop de mas de 30%, tambien cuando el stop es el de una escalera**; **estrategia sin tamaño, con o sin escalera, en una corrida sin `default_sizing`**; `short` sin arboles del corto o con arboles del largo; pesos de una cartera sobre el tope; y que devuelve todos los problemas juntos) | DR-V1, DR-B2, D8, D36 | Un `InstrumentData` de BTC armado sin su serie de 1 minuto que corre igual y da un resultado plausible |
| `test_default_sizing_is_explicit` (sin `sizing` y sin `default_sizing` no corre; con `default_sizing` corre y el resultado dice de donde vino el tamaño) | D36 | Todo el sleeve puesto en una operacion por un predeterminado que nadie escribio |
| `test_signal_strategy_cases` (los casos de comportamiento del motor semilla sobre `SignalStrategy.decide` con un contexto de prueba: flanco, sin reentrada, conflicto, `flip`) | M1, M7 | Una diferencia de semantica con el motor semilla que recien se ve en la reproduccion |
| `test_tick_is_a_single_pass` (con un venue y una estrategia que cuentan llamadas: un `poll`, una decision y un envio por tick, y un `poll` mas al cerrar la corrida; el libro asienta el fill de una entrada en el tick siguiente al que la mando; el diario queda en el orden de `seq` del venue: los fills de la apertura de `T`, despues el funding de `T`, despues lo que pasa dentro de la vela `T`) y `test_loop_sets_leverage_once_before_the_first_tick` (un `set_leverage` por instrumento de USD-M, antes del primer `poll`; rechazado → `LoopError` y la corrida no arranca) | D7, D29, decision de Santi del 2026-10-12 | Una segunda ronda de decisiones dentro del tick, vuelta a meter; un orden de los hechos que cambia un resultado; un apalancamiento que cambia a mitad de la corrida |
| `test_unprotected_exit_through_the_loop` (con `FaultyVenue`: falla el reemplazo con la vieja perdida, y falla la proteccion adjunta; la posicion sale a mercado con motivo `unprotected` en la decision del tick siguiente al hecho, y llena en esa apertura; con la vieja intacta, sigue) | D33 | Una posicion sin stop mas de una vela; la reaccion viviendo en el adaptador |
| `test_partial_fill_and_complement_change_average_price` y `test_exit_complements_until_flat` (por el loop: tope de participacion, complemento al tick siguiente, precio medio de los fills) | F4.11, D4.2 | Precio medio de la orden en vez del de los fills; posicion que queda abierta con un remanente |
| `test_unlevered_twin_keeps_the_price_levels` (los niveles de la gemela son los de la apalancada bit a bit, tambien los escalones y el stop de una escalera y la activacion de un trailing; usa `margin_pct_to_price`; la distancia del trailing y la del trinquete no cambian) y `test_run_pair_reports_what_differs` (una liquidacion que solo existe en la apalancada aparece como diferencia) | D27 | Una gemela con otro stop; una variante apalancada sin su 1x |
| `test_rebalance_sells_first_then_buys_on_the_next_bar` (las ventas llenan en la apertura siguiente a la decision y las compras en la apertura de la vela que sigue, nunca en el mismo envio; con un salto en la apertura, las compras se dimensionan con lo que entro, no se rechaza ninguna y no hay saldo negativo; si las ventas siguen abiertas, espera sin gastar un reintento; sin nada que vender, compra en el primer envio) | D34, LA-V1 | Un saldo negativo en un rebalanceo de oro; una compra dimensionada con un producido que todavia no existe |
| `test_rebalance_buy_retry_is_one_per_bar_up_to_the_cap` (con `FaultyVenue` rechazando la compra, y con una compra que llena parcial por el tope de participacion: se reintenta una vez por vela, `max_buy_retries` veces, y despues queda `REBALANCE_INCOMPLETE` hasta la proxima fecha; la fecha del calendario no corre hasta que el rebalanceo termina) | D34, DR-V10 | Un reintento sin tope; un rebalanceo dado por hecho a medias |
| `test_ruin_ends_the_run` (hay cuotas y el equity es cero: termina con `ruined_at`, no aplica el aporte siguiente; **el primer tick no es ruina**; un retiro total termina con `emptied_at`) | D32, LA-V8, LA-V22 | Una division por cero en el valor cuota |
| `test_smoke_strategy_runs_end_to_end` (`dev_smoke.yaml`, dos timeframes, con `default_sizing` en la corrida) | Criterio del bloque F4 | Cableado roto entre YAML, arbol, motor y libro |
| `test_parallel_runs_are_identical` (la misma corrida en el proceso y en un `ProcessPoolExecutor`; mismo `RunResult`) **slow** | FM.10, sin estado global | Un registro de plugins mutado en la corrida, o un contexto `decimal` global |
| **criterios de aceptacion** | | |
| `test_engine_reproduces_seed_trades` (seccion 6.3): todas las celdas del pre-registro del exploratorio en sus dos variantes, sobre las velas sinteticas de `test_exploratorio_integration.py`, con la configuracion equivalente | Criterio "reproduce el exploratorio 1" | Una diferencia de semantica (flanco, conflicto, `flip`, gap, `trade_start`) entre los dos motores |
| `test_fixed_50_50_matches_rebalanced_portfolio` (seccion 6.4: con la vela del desfase plana, coincide con el benchmark dentro de la tolerancia derivada) | Criterio de la cartera | Un rebalanceo que se autofinancia mal, o fuera de fecha |
| `test_rebalance_lag_costs_exactly_the_idle_cash` (seccion 6.4: con la vela del desfase en movimiento, la diferencia contra el benchmark es el monto de la compra por el retorno del activo comprado en esa vela, calculada con los numeros de la corrida) | Criterio de la cartera, con el desfase declarado (D34) | Una tolerancia elegida a ojo que tapa un error de costo; una compra que no sale en la vela siguiente |
| `test_unit_value_ignores_contributions` y `test_deposit_is_valued_before_it_is_applied` (el ejemplo de LA-V2: 1.000 de equity y un aporte de 100; la cota de D15, no igualdad; **un retiro tampoco baja el valor cuota**) | FM.5, D15, LA-V2, LA-V22 | El valor cuota de 1,1 del ejemplo; retorno inflado por los aportes |
| `test_cash_schedule_lands_on_base_bar_closes` (un aporte con fecha nominal entre dos cierres, o en un hueco, cae en el primer cierre posterior; el diario del libro y el del venue lo tienen en el mismo orden) y `test_split_cash_has_one_order` (primero por sleeve, despues por billetera; el caso 75/25 del auditor: ningun sleeve recibe caja donde no opera) | D10, D15, LA-V16, LA-V23, LA-V25 | Un aporte asentado despues de los fills del tick en un diario y antes en el otro; 187,50 ociosos en una billetera |
| `test_segments_partition` (la composicion de los retornos por año da el total; por regimen, cada vela en exactamente una etiqueta) | FM.8 | Un año contado dos veces; un tramo perdido entre etiquetas |
| `test_regime_labels_truncation_invariant` **H** sobre el corte | D22, invariante 1 | Media de 200 centrada |
| `test_metrics_reuse_backtest_metrics` (`run_metrics` sobre un valor cuota conocido da lo mismo que `backtest.metrics` sobre la misma serie) | D21: una sola copia de cada formula | Un Sharpe reescrito con otra convencion |
| `test_build_result_needs_only_the_loop_outcome` (el motivo y el sleeve de cada round trip salen de las notas de fill; los niveles, en las dos unidades, y el riesgo de la operacion salen del registro de decisiones; los escalones llenos) | DR-C4, D28, DM4 | Dos frentes suponiendo cada uno de donde sale el motivo |
| `test_metrics_match_quantstats_reference` (paso 11: cada metrica contra el fixture generado con `quantstats`, con la convencion de dias escrita en `meta.json`) | D31 | Una formula propia que nadie contrasto contra nada externo |
| `test_engine_speed_budget` **slow** (corrida de referencia de la seccion 8.2; falla si tarda mas de 5 veces el objetivo) | FM.10 | Una regresion de un orden de magnitud (un `DataFrame` por vela; los 60 minutos de cada vela recorridos siempre) |
| **config** | | |
| `test_existing_yamls_resolve_unchanged` (`dev_smoke` y cada celda del pre-registro: mismo `ResolvedStrategy`; `sizing` ausente; `entry` sigue siendo el texto `"single"`) | Compatibilidad del schema | Un default nuevo que cambia el exploratorio; un `entry` normalizado que rompe el motor semilla |
| `test_schema_still_builds_what_the_seed_tests_build` (`StrategySpec(leverage=3)` sin stop y `StrategySpec(direction="short")` con `buy` y `sell` siguen construyendo: el rechazo esta en `validate_run`) | 6.5 | Un validador nuevo que rompe `test_unsupported_axes_are_rejected` por fuera de su `pytest.raises` |
| `test_risk_and_exits_are_mutually_exclusive` (el bloque `risk` heredado, `sl_pct` y `tp_pct`, contra `exits`), `test_sizing_has_a_single_form` (`sizing` solo admite `kind: fixed_fraction` con `fraction` positiva; cualquier otro `kind` se rechaza con la lista de los validos), `test_spot_only_leverage_1`, `test_entry_text_is_only_single` (`"dca"` y `"ladder"` sueltos se rechazan), `test_ladder_spec_is_validated` (`max_rungs` cero, `step_pct`, peso o multiplicador no positivo, falta `stop_pct`, una pieza `stop` suelta al lado; los pesos no tienen que sumar nada), `test_two_resting_favorable_exits_are_rejected`, `test_step_levels_must_increase`, `test_exits_have_no_unit_field`, `test_portfolio_weights_sum_at_most_1`, `test_unknown_exit_kind_rejected`, `test_portfolio_rejects_signal_fields` | Rechazo de configs imposibles (restriccion 2 del bloque F2); D18, D28, D37 | Un parametro mal escrito ignorado en silencio |
| `test_resolve_handles_a_short_only_strategy` (`resolve()` con `buy` y `sell` ausentes no levanta `KeyError`) | DR-C11 | Una estrategia solo corta que no carga |
| `test_run_spec_shape_is_validated` (una sola moneda de cuenta; un dueño por moneda y billetera; pesos de los sleeves; el nombre `cuenta` reservado; un sleeve con plata en una billetera donde no opera, o sin plata donde opera; `resolution` y `participation` bien formados) | D9, D10, D13, DR-V1 | Una identidad de PnL que suma USDT con USDC; caja ociosa sin aviso |
| **datos (Fase 1, tocados)** | | |
| `test_exact_bars_match_float_frames_bitwise` **H** (velas 1m al azar en enteros; para cada timeframe, `exact(tf) / SCALE == get(tf)[ohlc]` bit a bit) | D5 | Un frame `float` de indicadores que cambia y desalinea la reproduccion |
| `test_base_bar_is_the_aggregate_of_its_minutes` **H** (`exact(tf)` contra `exact("1m")` agrupado; y `InstrumentData` rechaza al construirse una vela base que no lo cumple) | D5, D7, DR-V13 | Un descenso perezoso que saltea un minuto que si tocaba el nivel |
| `test_exact_volume_overflow_raises` | LA-V12 | Un volumen diario de DOGE que da la vuelta en `int64` |
| `test_read_candles_output_unchanged` (mismo frame antes y despues de la refactorizacion, sobre la base de prueba) | D5 | La extraccion de la lectura cambia el dtype o el indice |
| `test_sealed_exact_loaders_respect_the_cutoff` | FM.9 | Un cargador exacto sin el chequeo posterior del sello |
| **indicadores (pasos 9 y 10)** | | |
| `test_psar_warmup_is_sufficient_by_acceleration` (parametrizado por aceleracion: canonica, lentas y rapidas; toda la historia contra las velas de arranque declaradas; valor y direccion en `t`; sobre el sintetico, el tramo de BTC y los recortes reales, mas el recorte nuevo del peor caso lento) y `test_psar_unmeasured_acceleration_is_rejected` | D30; deuda de `CLAUDE.md` seccion 5 | Un PSAR lento que en vivo arranca con otra tendencia que en backtest |
| `test_drawdown_from_high_*` (los del procedimiento `registrar-indicador`: paridad, referencia ingenua, warmup, truncamiento) | DM3, invariante 1 | La caida medida contra un maximo que incluye el futuro |

### 6.2 Por que esos son property tests y los demas no

- El **libro** (F3.12) es el caso de libro de texto: la propiedad (la invariante)
  es la especificacion, y los errores viven en secuencias que nadie escribe a
  mano. El generador produce eventos validos y un porcentaje de invalidos (que
  tienen que ser rechazados sin tocar nada). Con `max_examples` alto en un
  perfil `slow`. **El generador solo no alcanza** (lo dijo el auditor: prueba
  que `apply` es coherente consigo mismo, y fabrica `quote_qty`,
  `realized_pnl` y `margin_delta` respetando las reglas que el libro exige):
  por eso el oraculo de LA-T3 sobre la caja, que no usa codigo del libro, y
  las propiedades con contenido propio (LA-T2, LA-T4, LA-T5).
- El **venue simulado** (LA-T12, y LA-T7 y LA-T8, que una version anterior
  tenia en el bloque del libro): "caja mayor o igual que los margenes" e "ida
  y vuelta no crea dinero" dependen de como calcula y redondea **el venue**;
  con eventos fabricados por el generador del libro se cumplian por
  construccion. Y los dos caminos donde una posicion perdia mas que su margen
  eran combinaciones que nadie enumera: funding, saltos y huecos al azar.
- El **oraculo desde cantidad y precio** (LA-T13) no es un property test en
  si: corre dentro de `run_checked`, o sea sobre el diario de **toda** corrida
  de test, incluidas las de los property tests del motor.
- El **guard de truncamiento del motor**: el punto de corte es el espacio, y un
  look-ahead de una vela solo se ve en algunos cortes.
- El **descenso perezoso**: la igualdad con el recorrido minuto a minuto es la
  definicion de "exacto", y los casos raros (un nivel justo en el extremo, un
  trailing que se activa y dispara en la misma vela) no se enumeran a mano.
- **Cuantizacion, reparto y monto en quote**: el contraejemplo esta en la
  aritmetica de pasos raros.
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
| Resolucion de ordenes en reposo | La vela base | `resolution: {default: base_bar}` (D7): todo por vela base, escrito; el exploratorio 1 no puede cambiar |
| Costo | `CostSpec(0.001, 0.0005)`, 15 bps por lado sobre el nocional | Escenario `reproduccion`: comision 0,0015 en quote, slippage 0 |
| Sizing | `exposure = 1` | `default_sizing: {kind: fixed_fraction, fraction: "1"}` en la corrida, y `leverage: 1` (nocional `P / (1 + c)`, DM4). Las celdas del pre-registro no traen `sizing`: el tamaño lo declara la corrida (D36) |
| Unidad de las salidas | % del precio | A 1x lo puesto es el nocional: `sl_pct` vale lo mismo en las dos unidades (D28) |
| Fill | Stop en el nivel, gap en la apertura; take profit en el nivel | `OptimisticFill` |
| Parciales | No | `participation: null` |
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
| R2 | **Liquidacion implicita del corto a 1x** | Semilla: +90% (`SHORT.liq_pct`), y con salto llena en la apertura; motor: formula de D8 (+100% con `mmr = 0` en specs neutrales), cierra al nivel y pierde el margen entero | Solo en un corto sin stop que suba mas de 90%. En el registro real no hubo ninguna salida `liq` (86.688 trades, verificado) |
| R3 | **Equity en segundo orden** | Convencion de costo de entrada (arriba) y redondeo a 1e-8 | Solo en el equity, nunca en la lista de trades |
| R8 | **La vela abre pasada el take profit y despues toca el stop** | Semilla: gana el stop. Motor: el take profit llena en el punto de apertura, que ocurrio antes (D7; decidido por Santi el 2026-10-11) | **En ninguna corrida del exploratorio 1**: ninguna celda del pre-registro tiene take profit. Solo en los casos portados con `tp_pct`, donde un test lo fija (`test_tp_gap_at_the_open_fills_before_a_later_stop`) |

La resolucion por vela base con el recorrido en cuatro puntos da, en todos
los demas casos que la reproduccion compara, exactamente lo que hace el motor
semilla (tabla de D7).

**Contra el registro real** (`scripts/motor/reproducir_exploratorio.py`,
paso 30, **[SANTI]** en su maquina, con los datos por el sello): para cada
corrida de `docs/research/exploratorio/corridas.jsonl` con trades guardados, el
motor corre con la configuracion equivalente y se compara contra
`trades/<run_id>.jsonl` campo a campo (`side`, tiempos y motivo exactos;
precios a 1e-8). Con datos reales la apertura no es el cierre anterior, asi
que esta pasada usa `default_sizing` con `fraction: "0.5"` para que ninguna
entrada pueda quedar sin margen por el movimiento entre el cierre y la
apertura: la lista de trades no depende del tamaño. El equity no se compara
en esta pasada, pero para no dejar el resultado sobre datos reales sin
comparar en ninguna (lo señalo el `design-reviewer`), se compara **el retorno
neto de cada trade** (`RoundTrip.net_return`, que tampoco depende del tamaño)
contra el que sale de los campos del trade del registro, con la tolerancia de
segundo orden de R3. El criterio de fondo sobre ese informe es del
`strategy-validator` (7.5).
Ademas, una segunda pasada con las **specs reales**, `resolution: {default:
one_minute}` con las series diarias nombradas en `base_bar`, el escenario
`exploratorio` con slippage en el precio y
`entry_buffer_bps: 100`, que no tiene que dar igual: reporta cada diferencia
con su clase (R1 a R3 y R8, mas R4 tick: con velas en la grilla del tick,
cuantizar el stop hacia el lado adverso no cambia si se toca (para precios en
la grilla, `low <= nivel` equivale a `low <= piso(nivel)`) y solo mueve el
precio del fill menos de un tick; el disparo puede cambiar solo cuando la
serie no esta en la grilla del instrumento, como XAUUSD ejecutado con las
specs de PAXG; R5 paso y nocional minimo; R6 rechazo por margen en la
apertura; R7 cascada: un trade distinto cambia los flancos ignorados
siguientes, que se re-sincronizan en el proximo flanco comun; **R9 resolucion
de 1 minuto**: el stop cae en otro precio o en otro orden respecto de lo que
decia la vela base). Criterio: **cero diferencias sin clase** en la primera
pasada; la segunda es un informe. El resultado va a
`docs/research/REPRODUCCION_EXPLORATORIO_1.md`. El registro y los trades no se
tocan (son de solo lectura para el script).

### 6.4 "La cartera 50/50 fija da lo mismo que `rebalanced_portfolio`", con el desfase de una vela

**Que cambio.** El benchmark rebalancea de un solo golpe, al cierre de la
primera fila de cada trimestre. El motor vende en la apertura siguiente a esa
fila y **compra una vela despues** (D34). Ya no dan lo mismo en cualquier
serie: durante la vela del desfase, la caja de la compra no esta invertida.
El criterio de `FASES.md` ("da lo mismo, salvo cuantizacion") hay que
corregirlo (seccion 12); aca esta como se compara.

**Por que no una tolerancia mas ancha.** La diferencia por el desfase es del
orden de `rotacion x retorno diario`: en el prototipo sintetico (40 series de
400 dias, dos activos con volatilidad diaria de 3% y 1%) llega a 1,7% del
valor. Una cota de ese tamaño taparia cualquier error de costo o de
autofinanciacion, que son de 0,0001% a 0,01%. Por eso se compara en dos
tests, y ninguno con una tolerancia elegida a ojo.

Lo comun a los dos: velas diarias sinteticas de dos activos, con la apertura
de cada dia igual al cierre anterior (asi el precio al que el motor ejecuta
en una apertura es el cierre del dia anterior). Cartera 50/50 sin
condiciones, calendario trimestral (por la etiqueta de la vela que cierra),
comision `c` sin slippage, specs neutrales, `liquidate_at_end: false`,
resolucion `{default: base_bar}` (no hay ordenes en reposo) y tope de
participacion apagado. Se compara el valor cuota del motor con
`rebalanced_portfolio(closes, {"A": 0.5, "B": 0.5}, CostSpec(c, 0))`. La
tolerancia base, derivada y no elegida, es la de siempre: el benchmark cobra
`c x sum|w_i V - h_i|` sobre el valor previo al costo y el motor resuelve el
rebalanceo autofinanciado `V' = V - c x sum|w_i V' - h_i|` (seccion 3,
`risk.rebalance_targets`). De ahi sale que la diferencia relativa que agrega
cada rebalanceo es a lo sumo `c^2 x rotacion / (1 - 2c)^2`, con la rotacion
medida como parte del valor de la cartera (1 en la compra inicial, a lo sumo
2), y que se compone de un rebalanceo al siguiente; mas el redondeo de
cantidades y de comisiones a 1e-8. El test calcula esa cota con los numeros
de la corrida y exige estar debajo. (Las versiones anteriores escribian `c^2
x rotacion` a secas: la compra inicial, que da `c^2 / (1 - c^2)`, la pasa por
un termino de orden `c^4`. En el prototipo la diferencia quedo entre 0,90 y
1,00 veces la cota corregida, con `c` de 0,05% a 0,3%.)

**Test 1, `test_fixed_50_50_matches_rebalanced_portfolio`: con la vela del
desfase plana, da lo mismo.** La serie se construye para que, en la vela que
sigue a cada fila de rebalanceo, los dos activos cierren donde abrieron. Sea
`i` una fila de rebalanceo:

- el motor decide al cierre de `i` y vende en la apertura de `i + 1`, que es
  el cierre de `i`: el precio al que el benchmark rebalancea;
- al cierre de `i + 1` (igual al de `i`, porque esa vela es plana) vuelve a
  calcular con la caja real y compra en la apertura de `i + 2`, que tambien
  es ese precio. Con los mismos precios, el calculo de la etapa de compra da
  exactamente las compras del rebalanceo autofinanciado, y monto mas comision
  es toda la caja que dejo la venta;
- desde la fila `i + 2` las tenencias son las del benchmark.

Se excluyen de la comparacion la fila 0 (el benchmark ya esta neto del costo
de la compra inicial y el motor todavia no opero), cada fila de rebalanceo
`i` y la fila `i + 1`. En todas las demas, la diferencia relativa tiene que
quedar debajo de la tolerancia base. **Con `c = 0` la igualdad es exacta salvo
el redondeo a 1e-8.** En el prototipo: 3,6e-15 con `c = 0`, y 1,0e-6 con `c =
0,1%` (es `c^2`: la compra inicial).

**Test 2, `test_rebalance_lag_costs_exactly_the_idle_cash`: con la vela del
desfase en movimiento, la diferencia es la de la caja sin invertir, y se
calcula.** Una serie con un solo rebalanceo (ademas de la compra inicial), en
la fila `i`, donde en la vela `i + 1` los dos activos suben el mismo `r > 0`.
Con eso la etapa de compra compra un solo activo, el mismo que el benchmark,
con toda la caja. Sea `B` el monto en quote de esa compra (se lee del diario
de la corrida: el `quote_qty` de su fill) y `p_t` el precio del activo
comprado. Para toda fila `t >= i + 2`:

```
valor_motor(t) - valor_benchmark(t) = - B x (r / (1 + r)) x p_t / p_i
                                      (mas o menos la tolerancia base por el valor de la cartera en t)
```

Es "la plata de la compra estuvo una vela afuera": el motor compro `B / p_(i+1)`
unidades y el benchmark `B / p_i`. En la fila `i + 2` vale `-B x r`. Ademas el
test exige que `B` coincida, dentro de la tolerancia base, con lo que el
benchmark compra en esa fila (`|w V' - h|` del activo comprado). En el
prototipo, con `r` de 2% y de 5%: la diferencia contra la formula es 1,8e-15
con `c = 0` y 1,5e-6 con `c = 0,1%`.

Los dos juntos dicen: el motor rebalancea igual que el benchmark, una vela
tarde en la compra, y la diferencia que eso produce es exactamente la que
tiene que ser.

Lo que estos tests no cubren, porque el benchmark no lo tiene, va en tests
aparte (`test_rebalance_sells_first_then_buys_on_the_next_bar`,
`test_target_weights_stages`): con un salto en la apertura las compras se
dimensionan con lo que realmente entro y no se rechaza ninguna; y con una
vela del desfase que mueve los dos activos distinto, la etapa de compra
reparte la caja entre lo que le falta a cada uno.

### 6.5 Tests existentes que hay que adaptar

| Archivo | Cambio |
|---|---|
| `tests/test_holdout_seal.py` | `SCAN_DIRS` suma `src/sr_aurum/engine`, `venue`, `ledger`, `domain` (paso 1) y `scripts/motor` (paso 27); el test de cobertura del escaneo exige que esten. Casos de los cargadores exactos (paso 7) |
| `tests/test_data_resample.py` | Casos de `FrameCache.exact`, incluido `"1m"` y el desborde del volumen (los de 6.1) |
| `tests/test_config_yaml.py` | Siguen todos, sin cambios (ninguno afirma el texto `"dca"`; el que parametriza `tradfi_perp` sigue pasando porque el schema lo sigue aceptando). Los campos nuevos tienen sus tests en `test_config_engine_yaml.py` |
| `tests/test_warmup_sufficiency.py` | `WARMUP_OF_KIND` del indicador nuevo (paso 10); el PSAR pasa a depender de la aceleracion (paso 9): su entrada sigue dando 413 para la canonica |
| `tests/conftest.py` | `PARAM_POOL` (`dd_window`, `dd_pct`) e `INDICATOR_SPECS` (`drawdown_from_high`) |
| `tests/test_backtest.py` | **Una sola linea** (paso 8; autorizada por Santi el 2026-10-11). En `test_unsupported_axes_are_rejected`, el caso parametrizado `{"entry": "dca"}` pasa a `{"entry": {"kind": "ladder", ...}}` con una escalera valida escrita como objeto. El test sigue afirmando lo mismo: el motor semilla rechaza una entrada que no es `single` con `NotImplementedError` (`backtest/simple.py` compara `spec.entry != "single"`). **Los otros dos casos de esa parametrizacion no se tocan y tienen que seguir construyendo**: `{"market": "usdm_perp", "direction": "short"}` (una `StrategySpec` solo corta con `buy` y `sell` y sin arboles del corto) y `{"market": "usdm_perp", "leverage": 3}` (apalancada y sin stop). El test los construye **fuera** de su `pytest.raises`; por eso las reglas "con `short`, arboles del corto" y "con apalancamiento, stop obligatorio" viven en `validate_run` y no en el schema (seccion 3, `config/`). `test_schema_still_builds_what_the_seed_tests_build` lo fija |
| `tests/test_backtest_position.py`, `test_backtest_metrics.py`, `test_exploratorio_integration.py`, y el resto de `test_backtest.py` | **No se tocan**: siguen probando la referencia. La restriccion 2 del bloque F4 ("los tests de comportamiento de `simple.py` siguen pasando, adaptados a la API nueva") se cumple **portando** sus casos de comportamiento al motor en `tests/test_engine_loop.py`, `test_engine_strategies.py` y `test_engine_exits.py` (entrada a la apertura siguiente, flanco, sin reentrada tras stop, conflicto, `flip`, gap del stop, take profit en el nivel, `trade_start`, funding, fin), cada uno con su nombre de origen en el docstring, y con `test_engine_reproduces_seed_trades` que corre los dos motores sobre lo mismo |

---

## 7. PASOS DE CONSTRUCCION

Un paso, un commit, suite verde al final de cada uno (hoy 2076 tests; cada
paso suma los suyos). Los tests van en el mismo commit que el codigo. Tamaño:
**S** menos de 150 lineas de produccion, **M** hasta 400, **L** mas. Son 33
pasos en siete tandas: 32 numerados mas el **21b**, que salio de partir el
paso 22 (era el mas grande: sumaba la validacion de la corrida y la
construccion de estrategias). Se numera 21b para no correr la numeracion, que
citan los reportes de los gates. **Esta pasada no agrega ni saca ningun paso
y no cambia ninguna dependencia:** se achican el 14 y el 22 (un solo `poll`
por tick, sin rondas dentro del tick), el 20 (un solo sizer, y el plan de
ordenes sin cambios de apalancamiento) y el 8 (una sola forma de `sizing`).

### 7.1 Tabla de pasos

| # | Commit | Contenido | Tamaño | Depende de |
|---|---|---|---|---|
| **Tanda 0 (en serie)** | | | | |
| 1 | `domain: dinero en Decimal, tipos y precisiones por activo` | `domain/types.py` (con `InstrumentId`), `domain/money.py` (DM1 con su mapa fila → regla, `to_scaled`, los cuidados de LA-V19; D16, LA-V4, LA-V5), `domain/account.py` (`ACCOUNT_SLEEVE`, `AssetSpec`, `AssetBook`, `AccountSnapshot`), `tests/test_money.py`, `tests/test_money_static.py` (los escaneos, que corren sobre lo que haya). Crea los paquetes `venue`, `ledger` y `engine` vacios (`__init__.py`) y suma los cuatro a `SCAN_DIRS` de `tests/test_holdout_seal.py` | M | — |
| 2 | `domain: series de mercado exactas` | `domain/series.py` (`ExactBars` con `span` y sus accesores, `FundingSeries`, `NoFunding`, `CashSchedule` con sus partes, el protocolo `MarketTape`), `tests/test_domain_series.py` | S | 1 |
| **Tanda 1 (en paralelo: frentes A, B, C, D, E, G)** | | | | |
| 3 | `ledger: eventos con el flujo del venue y diario con alta atomica` | `ledger/events.py` (cuotas en `Deposit` y `Withdrawal`, base y quote en `Fill`, `VALUATION_RULES_VERSION`), `ledger/journal.py` (`append_batch`, LA-V7), `tests/test_ledger_journal.py` | S | 1 |
| 4 | `ledger: libro, invariantes, comparacion contra el venue y property tests` | `ledger/book.py`, `ledger/invariants.py` (I1 a I6 con el chequeo local de I6c, `flows` pura, `Tally`), `ledger/reconcile.py` (`diff`, `Reconciler`, `ExactReconciler`), `tests/helpers_ledger.py` (generador completo de F3.12), `tests/test_ledger_book.py`, `tests/test_ledger_properties.py`, `tests/test_ledger_reconcile.py`. Todo 4.2: spot por saldo neto y polvo, USD-M por `entry_notional` y margen, funding con excedente, las cuatro cotas, tercer activo, sleeves, cuotas, politica de ajustes | L | 3 |
| 5 | `venue: specs por instrumento, cuantizacion y margen aislado` | `venue/instruments.py` (con `is_unsellable` y `validate_trailing`), `venue/margin.py` (el tope de 30%, la formula exacta y la condicion de 1x, en un solo lugar), `config/venue/assets.yaml`, `config/venue/instruments.yaml` (ticks y pasos del roadmap marcados `manual` y `[VERIFICAR]`; primer tramo de margen de cada perpetuo, de D8; la foto y el resto de los tramos llegan en el paso 31), `neutral_spec_book`, `parse_exchange_info` con un payload sintetico en `tests/fixtures/venue/`, validacion de `tick x step` y de los limites del trailing | M | 1 |
| 6 | `venue: costos por escenario con excepcion por par` | `venue/cost.py`, `config/venue/costs.yaml` con los cinco escenarios (D13) | S | 5 |
| 7 | `data: OHLC entero de la vela base y de 1 minuto, y cargadores sellados exactos` | `data/candles.py`, `data/resample.py` (`exact(tf)`, tambien `"1m"`; desborde del volumen, LA-V12), `research/holdout.py` (`read_daily_exact_sealed`); casos en `tests/test_data_resample.py` y `tests/test_holdout_seal.py` | M | — |
| 8 | `config: salidas, sizing, escalera, cartera y corrida` | `config/schema.py` (sin alias `dca`, `LadderSpec` con sus pesos, sus caidas y su stop, `sizing` opcional y con una sola forma, `buy` y `sell` opcionales en el tipo), `config/portfolio.py`, `config/run.py` (sleeves con billeteras, `resolution`, `participation`, `risk`, `default_sizing`), `config/loader.py` (las dos lineas de `resolve()`), `tests/test_config_engine_yaml.py`, compatibilidad con los YAML existentes, y **la linea de `tests/test_backtest.py`** (6.5) | M | 1 |
| 9 | `rules: warmup del PSAR por aceleracion` | `tests/test_warmup_psar_acceleration.py` primero (falla para las lentas), `rules/_psar.py` (tabla medida, rechazo de lo no medido), el recorte nuevo y `warmup_sources.json` en `tests/fixtures/binance/` **[SANTI]** (lo corta Santi del store), `tests/test_warmup_sufficiency.py`, `docs/research/REFERENCIA_INDICADORES.md` | M | — |
| 10 | `rules: indicador drawdown_from_high` | Procedimiento `registrar-indicador` entero (`rules/_drawdown.py`, `tests/conftest.py`, fixtures de paridad y referencia, `tests/test_warmup_sufficiency.py`) | M | 9 (mismo frente: comparten archivos de test) |
| 11 | `tests: referencia externa de las metricas con quantstats` | `tests/fixtures/metrics_reference/` (`generate.py`, `meta.json`, curvas y numeros), `tests/test_metrics_reference.py` contra `backtest/metrics.py`. **[SANTI]** autoriza instalar `quantstats` en un entorno aparte y descartable; no entra a `requirements.lock`. Sin codigo de produccion | S | — |
| **Tanda 2 (en serie)** | | | | |
| 12 | `venue: interfaz definitiva` | `venue/base.py` entero (ordenes sin `tag` ni `leverage`, listas con `linked_entries`, proteccion adjunta, `ReplaceOutcome` y `ReplaceAck`, `LeverageAck`, eventos con el flujo y sin fases, `Venue`, identificadores, `attached_level`, `would_trigger_immediately`, `validate_order_list`, `account_snapshot`), `tests/test_venue_base.py` | M | 1, 5, 6 |
| 13 | `engine: registros, reloj, feed, calendario de aportes y helpers de test` | `engine/records.py` (`OrderTag`, `DecisionRecord`, `FillNote`, `NavRow`, `LoopOutcome`, `REASONS`), `engine/clock.py`, `engine/feed.py` (`InstrumentData` con su verificacion, `PreparedSignals`, `live_window`, `MarketFeed`, `HistoricalFeed`, `MarketView`), `engine/cash.py` (`split_cash`, `build_cash_schedule`), `tests/helpers_engine.py` (velas sinteticas de 1 minuto y su vela base, `IncrementalFeed` con sus dos ventanas, `FaultyVenue`, `PROTECTION_TRANSCRIPT`, un `RunSpec` minimo), `tests/test_engine_clock_feed.py` | L | 2, 4, 7, 8, 12 |
| **Tanda 3 (en paralelo: frentes H, I, J)** | | | | |
| 14 | `venue simulado: mercado, comisiones, funding, aportes, bolsillos y rechazos` | `venue/simulated.py` sin ordenes en reposo: `poll` (uno por tick, y el de cierre), `OPEN_FILL`, `FUNDING` con su signo y contra el margen, `CASH` con `ref`, cuenta propia (libre y bloqueado, por bolsillo), el dinero de cada fill calculado una vez, rechazos, spot por monto, `set_leverage`, fin de datos; `tests/helpers_venue.py`, `tests/test_venue_simulated.py` | L | 13 |
| 15 | `venue simulado: ordenes en reposo en cuatro puntos, por vela base y por minuto` | Recorrido (`bar_path` y las seis reglas de D7), la serie de resolucion que da la cinta, descenso perezoso, `FillModel` optimista y pesimista, listas (una cancela a la otra, saldo bloqueado una vez, reemplazo atomico con su `ReplaceOutcome`, `linked_entries`), proteccion adjunta, `close_position`, rechazos de D29; la mitad del venue de la transcripcion de proteccion; `tests/test_venue_resolution.py` | L | 14 |
| 16 | `venue simulado: trailing` | `TRAILING_STOP`: activacion, extremo, disparo, salto; su parte del chequeo previo del descenso | M | 15 |
| 17 | `venue simulado: parciales por participacion` | `ParticipationCap` con ventana anterior a la apertura de la vela del fill, los instrumentos sin volumen nombrados, IOC de mercado, remanente de limite | S | 15 |
| 18 | `venue simulado: liquidacion en margen aislado` | Liquidacion en el recorrido y con salto; recalculo de `LP` con el funding (y en el chequeo previo del descenso); funding que supera el margen; liquidacion antes de los fills de mercado de la apertura; ningun fill mas alla de la liquidacion; cargo de liquidacion aparte; contadores de D8. `tests/test_venue_properties.py` (LA-T12, LA-T7, LA-T8) | L | 16, 17 |
| 19 | `engine: contratos de la decision, lados, entradas y salidas` | `engine/intents.py` (intenciones, acciones de salida, `OrderPlan`, `OrderManagerView`), `engine/axes.py` (incluida `LadderEntry`: pesos, caidas sumadas, stop sobre el precio medio lleno, y el rechazo de una escalera que no se puede armar), `engine/exits.py` (FM.1 entero: A, B, C, D, señal, trinquete, `margin_pct_to_price`, `protection`, `combine`), `tests/test_engine_exits.py` (con los casos de las entradas: los niveles y el stop de la tabla de D37, y la escalera que no se puede armar), escaneo de `if` por nombre | L | 13 |
| 20 | `engine: riesgo, tamaño, topes, rebalanceo y ordenes` | `engine/risk.py` (formula de DM4 con el unico sizer, el riesgo por operacion informado, regla de distancia con `margin.check_stop`, la escalera llena y sus estados intermedios, `rebalance_targets` y las dos etapas de un `TargetWeightsIntent`), `engine/orders.py` (un solo manejador de resultados, posicion sin proteccion, complementos, `ExitState`, `is_flat`), `tests/test_engine_risk.py`, `tests/test_engine_orders.py` (con la mitad de decision de la transcripcion) | L | 19 |
| 21 | `engine: resultados y metricas por periodo y por regimen` | `engine/results.py` (`RunResult`, `RoundTrip` con los niveles en las dos unidades y el riesgo de cada operacion, `build_result` desde el `LoopOutcome`, `to_contract_trades`), `engine/metrics.py`, `engine/segments.py` (FM.8, D22), `tests/test_engine_results_metrics.py`; el test del paso 11 suma `run_metrics` | M | 13 |
| **Tanda 4 (en serie)** | | | | |
| 21b | `engine: traduccion al libro, validacion de la corrida y estrategia de señales` | `engine/translate.py` (`to_ledger`, `flat_after`, `fill_role`), `engine/validate.py` (`validate_run`), `engine/strategies.py` (`Strategy`, `DecisionContext`, `SignalStrategy`), `engine/build.py` (`build_strategy`, `STRATEGY_KINDS` con `signal`), `tests/test_engine_translate.py`, `tests/test_engine_validate.py`, `tests/test_engine_strategies.py` | M | 18, 20, 21 |
| 22 | `engine: TradingLoop de una pasada por tick y comparacion contra el venue` | `engine/loop.py` (el apalancamiento fijado antes del primer tick, `refresh` primero, un `poll`, valuacion antes de los aportes, `Reconciler` inyectado, una decision y un envio, el `poll` de cierre, ruina), `engine/backtest.py` (`run`, `load_venue_config`), `run_checked` en `helpers_engine` (con el oraculo LA-T13 y la comparacion por bolsillo), `tests/test_engine_loop.py` (smoke de `dev_smoke.yaml`, reinicio a mitad, signo de funding invertido, monto mal calculado por el venue, mercado al azar, el tick de una sola pasada, posicion sin proteccion con `FaultyVenue`, parciales y complementos, el ejemplo de unidades de Santi, casos portados de `test_backtest.py`), escaneos de ramas por modo, de la composicion y del grafo de `engine` | L | 21b |
| 23 | `engine: guard de look-ahead y simulador de vivo` | `tests/test_engine_lookahead.py` (truncamiento del diario resolviendo por minuto y por vela base, `IncrementalFeed` con las dos ventanas sobre una estrategia de señales, warmup corto, inventario de los catalogos que ya existen). Sin codigo de produccion salvo lo que el guard obligue a corregir | M | 22 |
| 24 | `engine: reproduce el motor semilla` | `tests/test_engine_reproduces_seed.py` (6.3, en CI) | M | 23 |
| **Tanda 5 (en paralelo: frentes K, L)** | | | | |
| 25 | `engine: estrategias de cartera, reserva y rebalanceo` | `engine/portfolio.py`, registro del `kind` en `engine/build.py`, `tests/test_engine_portfolio.py` con los dos tests de 6.4, el rebalanceo en dos velas (tambien con salto) y el reintento con tope; y en `tests/test_engine_lookahead.py`, la cartera en el guard, en el simulador de vivo y en el inventario de catalogos | L | 24, 10 |
| 26 | `engine: aportes, compra periodica y valor cuota` | `on_deposit`, tests de FM.5 y de LA-V2 sobre el motor entero | S | 25 |
| 27 | `scripts: reproduccion contra el registro del exploratorio 1` | `scripts/motor/reproducir_exploratorio.py` (lee datos solo por el sello; el registro y los trades en solo lectura), `tests/test_motor_reproduccion.py` sobre una base sintetica y un registro de juguete; `scripts/motor` entra a `SCAN_DIRS` | M | 24 |
| **Tanda 6 (en serie)** | | | | |
| 28 | `engine: gemela a 1x de una variante apalancada` | `engine/twin.py`, `run_pair` en `engine/backtest.py`, marca `leverage_axis`, `tests/test_engine_twin.py` | M | 26 |
| 29 | `engine: velocidad medida` | `scripts/motor/bench.py`, `tests/test_engine_speed.py`, `test_parallel_runs_are_identical`; optimizaciones si la medicion no cumple 8.2. El mensaje del commit lleva la medicion | M | 28 |
| 30 | `docs: reproduccion del exploratorio 1` | Corrida del paso 27 en la maquina de Santi **[SANTI]**, `docs/research/REPRODUCCION_EXPLORATORIO_1.md`. Sin codigo | S | 27, 31 |
| 31 | `venue: specs desde la foto de exchangeInfo y tramos de margen` | Fotos en `config/venue/snapshots/` **[SANTI]**, tramos transcriptos desde el archivo de freqtrade **[SANTI]**, `instruments.yaml` y `assets.yaml` actualizados, `test_snapshot_matches_yaml` | S | 5 |
| 32 | `docs: CLAUDE.md, FASES.md y ROADMAP.md al cierre de la Fase 2` | Las propuestas aprobadas de la seccion 12 (invariante 3, invariante nueva, nombres), secciones 0, 2, 4, 5, 6 y 10 de `CLAUDE.md`, `docs/fases/README.md` | S | todo |

El paso 31 puede entrar en cualquier momento despues del 5, cuando Santi
tenga las fotos; solo lo necesita la segunda pasada del paso 30.

**Ningun paso usa un archivo que se crea despues** (DR-C1, DR-C3, DR-C6): los
tipos que comparten el riesgo, las ordenes y las estrategias estan en
`engine/intents.py` (paso 19), no en `strategies.py` (paso 21b); lo que
comparten la decision y los resultados esta en `engine/records.py` (paso 13);
`MarketTape` esta en `domain/series.py` (paso 2); y lo que el guard de
look-ahead necesita de la cartera lo agrega el paso que crea la cartera (25).

### 7.2 Frentes en paralelo y archivos de cada uno

Cumple la regla de `docs/ORQUESTADOR_FASES.md`, seccion 8: **dos frentes de
la misma tanda no comparten ningun archivo**, y lo que varios usan (los
paquetes, `domain`, la interfaz del venue, los registros, el feed y los
helpers de velas) se crea en una tanda en serie previa.

| Tanda | Frente | Pasos | Archivos que crea o modifica |
|---|---|---|---|
| 1 | A, libro | 3 → 4 | `src/sr_aurum/ledger/{events,journal,book,invariants,reconcile}.py`, `tests/test_ledger_*.py`, `tests/helpers_ledger.py` |
| 1 | B, venue estatico | 5 → 6 | `src/sr_aurum/venue/{instruments,margin,cost}.py`, `config/venue/*.yaml`, `tests/test_venue_{instruments,margin,cost}.py`, `tests/fixtures/venue/` |
| 1 | C, datos | 7 | `src/sr_aurum/data/{candles,resample}.py`, `src/sr_aurum/research/holdout.py`, `tests/test_data_resample.py`, `tests/test_holdout_seal.py` |
| 1 | D, config | 8 | `src/sr_aurum/config/{schema,portfolio,run,loader}.py`, `tests/test_config_engine_yaml.py`, `tests/test_backtest.py` (una linea, 6.5) |
| 1 | E, indicadores | 9 → 10 | `src/sr_aurum/rules/{_psar,_drawdown}.py`, `tests/conftest.py`, `tests/test_warmup_sufficiency.py`, `tests/test_warmup_psar_acceleration.py`, `tests/fixtures/binance/warmup-*` y `warmup_sources.json`, `tests/fixtures/indicators/`, `tests/fixtures/reference/`, `tests/test_indicator_reference.py` (solo si el rol nuevo lo pide), `docs/research/REFERENCIA_INDICADORES.md`, y la cuenta de indicadores y reglas de la seccion 0 de `CLAUDE.md` (lo pide el procedimiento `registrar-indicador`; ningun otro frente de la tanda toca `CLAUDE.md`) |
| 1 | G, referencia de metricas | 11 | `tests/fixtures/metrics_reference/`, `tests/test_metrics_reference.py` |
| 3 | H, venue simulado | 14 → 15 → 16 → 17 → 18 | `src/sr_aurum/venue/simulated.py`, `tests/test_venue_simulated.py`, `tests/test_venue_resolution.py`, `tests/test_venue_properties.py`, `tests/helpers_venue.py` |
| 3 | I, decision | 19 → 20 | `src/sr_aurum/engine/{intents,axes,exits,risk,orders}.py`, `tests/test_engine_exits.py`, `tests/test_engine_risk.py`, `tests/test_engine_orders.py` |
| 3 | J, resultados | 21 | `src/sr_aurum/engine/{results,metrics,segments}.py`, `tests/test_engine_results_metrics.py`, `tests/test_metrics_reference.py` |
| 5 | K, cartera | 25 → 26 | `src/sr_aurum/engine/{portfolio,build}.py`, `tests/test_engine_portfolio.py`, `tests/test_engine_lookahead.py` |
| 5 | L, reproduccion | 27 | `scripts/motor/reproducir_exploratorio.py`, `tests/test_motor_reproduccion.py`, `tests/test_holdout_seal.py` |

Notas sobre los cruces:

- El PSAR (paso 9) va "en carril aparte" del motor, como pidio Santi, pero en
  el **mismo frente** que el indicador nuevo (paso 10): los dos tocan
  `tests/test_warmup_sufficiency.py`, asi que van uno detras del otro, con el
  mismo agente.
- `tests/test_holdout_seal.py` lo tocan el paso 1 (tanda 0), el frente C
  (tanda 1) y el frente L (tanda 5): tandas distintas, permitido.
- `tests/test_metrics_reference.py` lo crea el frente G (tanda 1) y lo
  extiende el frente J (tanda 3): tandas distintas.
- `tests/test_backtest.py` lo toca solo el frente D, en una linea.
- Los frentes H, I y J usan `tests/helpers_engine.py` (creado en el paso 13)
  **sin modificarlo**; lo que les falte va en `tests/helpers_venue.py` (H) o
  dentro de sus propios archivos de test (I, J). `run_checked` se agrega a
  `helpers_engine` en el paso 22, que es serie.
- **Lo que la cartera necesitaba tocar fuera de su frente ya esta hecho
  cuando llega** (DR-C7): las dos etapas del `TargetWeightsIntent` y
  `rebalance_targets` estan en `risk.py` desde el paso 20, con su test
  (`test_target_weights_stages`); el `OrderManager` no tiene nada propio del
  rebalanceo (D34); `DecisionContext.deposits` esta desde el paso 21b; **el
  loop no tiene nada propio de la cartera** (el rebalanceo en dos velas es
  estado de la cartera y se decide en `decide`, D34); y la validacion de los
  pesos contra los topes esta en `validate_run` desde el 21b (la config de la
  cartera existe desde el paso 8). El frente K solo crea
  `portfolio.py`, registra el `kind` en `build.py` y suma sus casos a los dos
  archivos de test.
- **El guard de look-ahead de la cartera** (DR-C6): el paso 23 prueba una
  estrategia de señales e inventaria los catalogos que existen; la cartera,
  sus calendarios y sus politicas de tramo entran al guard y al inventario
  en el paso 25, que por eso tiene `tests/test_engine_lookahead.py` en su
  lista.
- **Los tests de complementos** (DR-C8) estan partidos donde se pueden
  escribir: lo que hace el venue (llenar hasta el tope, vencer el resto) en
  el paso 17; lo que hace el `OrderManager` (emitir el complemento) en el
  paso 20; y el camino entero, con el precio medio, en el paso 22.
- El frente E no necesita datos reales salvo el recorte del paso 9, que corta
  Santi; los worktrees no tienen `data/`.

### 7.3 Contratos congelados entre frentes

Un frente programa contra lo que otro todavia no escribio solo a traves de
estos contratos, que este documento fija con nombres, campos, signos y
unidades (seccion 3). Si uno cambia a mitad de tanda es una duda de diseño:
se eleva.

| Contrato | Lo escribe | Lo usan | Que test cubre la union |
|---|---|---|---|
| `domain/types.py`, `domain/money.py`, `domain/account.py`, `domain/series.py` (con `MarketTape`) | Tanda 0 (codigo, no solo diseño) | Todos | Los de cada frente |
| Eventos del libro, `Book`, `Ledger`, `Reconciler` (seccion 3; signos de `wallet_flow`, `realized_pnl`, `margin_delta`; cuotas; las cuatro cotas) | Frente A | Pasos 12 y 13, frente J, pasos 21b y 22 | `test_engine_translate.py` (paso 21b), `test_inverted_funding_sign_is_caught` (paso 22) |
| `InstrumentSpec`, `SpecBook`, `CostBook`, `margin.*`, `is_unsellable`, `validate_trailing` | Frente B | Paso 12, frentes H e I, paso 21b | Paso 22 (smoke) |
| `FrameCache.exact(tf)` | Frente C | Paso 13 | `test_base_bar_is_the_aggregate_of_its_minutes` |
| Modelos de `config` (`ExitSpec`, `SizingSpec`, `LadderSpec`, `PortfolioSpec`, `RunSpec`) | Frente D | Paso 13, frente I, pasos 21b y 22 | `test_smoke_strategy_runs_end_to_end` |
| `venue/base.py` (`OrderRequest`, `OrderList`, `AttachedProtection`, `ReplaceAck`, `VenueEvent`s, `Venue`, `would_trigger_immediately`) | Paso 12 (codigo) | Frentes H e I | **La transcripcion de proteccion**, en la tanda 3: `test_simulated_venue_emits_the_protection_transcript` (H) y `test_order_manager_consumes_the_protection_transcript` (I); y el paso 22 |
| `engine/records.py` (`OrderTag`, `DecisionRecord`, `FillNote`, `NavRow`, `LoopOutcome`, `REASONS`) | Paso 13 (codigo) | Frentes I y J, pasos 21b y 22 | `test_build_result_needs_only_the_loop_outcome` (J); paso 22 |
| `MarketFeed`, `MarketView`, `PreparedSignals`, `InstrumentData`, `helpers_engine` (con `FaultyVenue` y la transcripcion) | Paso 13 (codigo) | Frentes H, I y J | Paso 22 |
| `engine/intents.py` (`Intent`, `ExitAction`, `OrderPlan`, `OrderManagerView`, `ExitState`) | Frente I, paso 19 | Paso 20 (mismo frente), pasos 21b y 22, frente K | Pasos 21b y 22 |
| `RunResult`, `RoundTrip`, `build_result` (seccion 3) | Frente J | Paso 22 | Paso 22, paso 24 |
| `Strategy`, `DecisionContext` (con `deposits`), `build.STRATEGY_KINDS`, las dos etapas de `TargetWeightsIntent` en `risk.plan` | Pasos 20 y 21b | Frente K | `test_target_weights_stages` (paso 20), y los de la cartera (paso 25) |

La union de la tanda 3 se prueba entera recien en el paso 22 (integracion
tardia, riesgo conocido del protocolo): por eso el paso 22 es serie y tiene el
smoke de punta a punta y la comparacion contra el venue desde el primer tick.
La parte mas delicada de esa union, que es lo que el venue y la decision
entienden por proteccion adjunta, `close_position`, reemplazo y motivo, se
prueba antes, **dentro de la tanda 3**, con la transcripcion fija: un frente
la emite y el otro la consume (seccion 6).

### 7.4 Orden que no se puede cambiar

- 4 antes de 13 y de 22: nada asienta sin el libro con sus invariantes y su
  comparacion contra el venue; y los registros del paso 13 usan sus eventos.
- 12 y 13 antes de la tanda 3: la interfaz, los registros y la transcripcion
  de proteccion se escriben una vez, antes de que tres frentes programen
  contra ellos.
- 15 antes de 16, 17 y 18: el trailing, los parciales y la liquidacion son
  ordenes en reposo y usan el recorrido.
- 19 antes de 20: el riesgo y las ordenes usan los tipos de `intents.py`.
- 21b antes de 22: el loop traduce, valida y decide con piezas que ya tienen
  sus tests.
- 23 antes de 24: el guard de look-ahead existe antes de comparar resultados.
- 24 antes de 25: la cartera se construye sobre un motor que ya reproduce la
  referencia.
- 9 antes de 23: el simulador de vivo con ventana de warmup solo tiene
  sentido con el warmup del PSAR ya corregido.
- 31 antes de la segunda pasada del 30.

### 7.5 Gates

| Gate | Cuando | Sobre que |
|---|---|---|
| `ledger-auditor` y `design-reviewer` (recomendado; lo decide el PM) | Sobre este documento, antes de aprobarlo | Pasada acotada a lo que los gates todavia no vieron. **De esta version:** la escalera (D37), con **la liquidacion en sus estados intermedios marcada para el `ledger-auditor`** (el factor 3 no se cumple con la escalera a medio llenar; la condicion que lo reemplaza); la forma unica del tamaño y el riesgo informado (DM4); el tick de una sola pasada y el rebalanceo en dos velas (D7, D34, 5.2, 6.4 con su cota corregida); la reaccion de una posicion sin proteccion en el tick siguiente (D33); el apalancamiento fijado una vez (D29). **De la version anterior, que tampoco vieron:** la caja por bolsillo (D35), el funding que agota el margen y la liquidacion antes de la apertura (D8), el chequeo local de I6c y las cuatro cotas (4.2) y los contratos de 7.3 |
| `ledger-auditor` | Despues del paso 4 (frente A integrado) | El libro, los eventos, las invariantes, las cotas, la comparacion y el generador de property tests |
| `mutation-tester` | Despues del paso 4 | `ledger/` |
| `design-reviewer` | Despues del paso 13, antes de lanzar la tanda 3 | Que la interfaz del venue y los contratos de 7.3 quedaron en codigo como estan escritos aca (es donde pidio que se cerraran DR-B1 y los contratos) |
| `ledger-auditor` | Despues del paso 18 (frente H integrado) | `domain/money.py`, `venue/instruments.py`, `margin.py`, `cost.py`, `simulated.py`: todo lo que calcula cantidades, precios y saldos |
| `mutation-tester` | Despues del paso 18 y del paso 20 | `venue/simulated.py` (recorrido, listas, trailing, liquidacion) y `engine/exits.py`, `engine/risk.py`, `engine/orders.py` |
| `ledger-auditor` | Despues del paso 22 | `engine/translate.py` y el loop: la traduccion, la valuacion antes de los aportes, la comparacion, el orden de los hechos con un solo `poll` por tick. Y `engine/risk.py`: el tamaño, el reparto por pesos de una escalera, su stop y la liquidacion de sus estados intermedios (D37) |
| `design-reviewer` | Despues del paso 24, antes de construir la cartera encima | Duplicacion entre backtest y vivo (que la decision no viva en el venue ni en `backtest.py`), catalogos (F4.13), interfaces definitivas de venue y libro (restriccion 3) |
| `strategy-validator` | Despues del paso 30 | El informe de la reproduccion (es un resultado de backtest) |
| `ledger-auditor` y `design-reviewer` | Antes del merge | El diff entero de la rama contra `main` |

`security-reviewer` no corre: la fase no agrega red, secretos ni ordenes
reales. Si el paso 31 agregara un comando de descarga de `exchangeInfo` en vez
de la foto a mano, si corre. La instalacion de `quantstats` del paso 11 es en
un entorno descartable y no cambia el del proyecto: la autoriza Santi.

---

## 8. RIESGOS

### 8.1 Tabla

| Riesgo | Como se detecta | Que se hace |
|---|---|---|
| **Look-ahead por la vista**: una salida nueva guarda una referencia a los arreglos precalculados y lee `t + 1` | `test_journal_is_truncation_invariant`, si la salida esta en una estrategia del test | El guard se parametriza **por cada entrada de los catalogos** (salidas, entradas, disparadores, sizers, calendarios, politicas de tramo): un test de inventario falla si una clase registrada no aparece en el guard, como `test_every_rule_param_is_covered` |
| **Look-ahead por el orden dentro del instante o de la vela** (funding de una vela futura, fill a un precio que todavia no existe, tope de participacion con volumen posterior) | `test_funding_phase_rules`, `test_participation_window_only_looks_back`, truncamiento del diario | La tabla y las reglas de D7 son las unicas; el venue no tiene otras |
| **El venue simulado empieza a decidir** (por ejemplo, sube el stop al take profit por su cuenta) | `design-reviewer` despues del paso 24 | El venue solo empareja ordenes contra velas; toda logica de salida esta en `engine/exits.py`. Si aparece en el venue, en vivo no existe: tracking error garantizado. El trailing es la excepcion aparente y no lo es: es una orden nativa del exchange |
| **Las invariantes del libro son una tautologia** | `mutation-tester` sobre `ledger/`; el oraculo de LA-T3 sobre la caja | D26: `flows` pura, I6 con contenido propio (el chequeo local de I6c), comparacion contra el venue en cada vela, oraculo calculado por el test |
| **La comparacion contra el venue verifica transporte, no calculo**: el libro copia lo que el venue informa, asi que un monto mal calculado por el venue coincide de los dos lados | `test_miscalculated_venue_money_is_caught`: la comparacion no salta, y saltan las otras dos | Lo que la comparacion atrapa es la traduccion y los eventos perdidos o repetidos. **No atrapa la atribucion entre sleeves** (la interfaz del venue no los conoce): eso lo cuidan el chequeo de dueño de D9 y, en los tests, la comparacion por bolsillo (D35). El calculo lo controlan las cuatro cotas del libro (4.2), el oraculo desde cantidad y precio sobre cada corrida de test (LA-T13) y las propiedades del venue (LA-T12). En la Fase 5 el otro lado es Binance y deja de ser el mismo codigo |
| **El descenso perezoso saltea un minuto que importaba** | `test_lazy_descent_equals_minute_by_minute` **H**, con funding dentro de la vela; `InstrumentData` rechaza una vela base que no es el agregado de sus minutos | El chequeo previo es un superconjunto por construccion (incluida la liquidacion de despues del funding de esa vela); cualquier orden nueva tiene que sumar su nivel al chequeo, y el property test lo exige |
| **La resolucion de 1 minuto cambia resultados respecto del exploratorio 1** y alguien lo lee como un error | Informe del paso 30 (clase R9) | Es lo esperado: la reproduccion usa `base_bar`; la segunda pasada informa la diferencia |
| **El oro largo se resuelve con vela diaria** y sus resultados se comparan con los de cripto resueltos en 1 minuto | `RunResult.resolution` por instrumento, en `declarations` | La corrida lo escribe (`base_bar`), no lo decide el dato que falta; declarado en cada resultado; el trailing no esta disponible ahi (D7) |
| **Un instrumento corre por vela base, o sin tope de participacion, porque le falto un dato** y nadie lee las declaraciones | `test_validate_run_rejects_before_the_first_tick` | No hay respaldo por ausencia de dato: lo que no esta nombrado en la corrida y no tiene su serie es error antes del primer tick (DR-B2) |
| **Specs y tramos de margen de hoy aplicados al pasado** cambian resultados (paso de cantidad, minimos, `mmr`) | Informe de la segunda pasada del paso 30 | Declarado en cada resultado (DM2); las fechas conocidas entran como filas |
| **Comisiones de hoy aplicadas al pasado, y BNB aproximado** | `RunResult.declarations` | Declarado (D13); el research corre mas de un escenario |
| **Paso de cantidad grueso con capital chico**: el perpetuo BTCUSDT tiene paso 0,001 BTC **[VERIFICAR]**, ~60 a 100 USDT por paso a precios de 2024; con 1.000 USDT una posicion se redondea hasta un 10% | Los resultados con specs reales y capital chico difieren mucho de los normalizados | No es un error: es lo que FM.7 quiere ver. El research reporta el capital de cada corrida y corre los dos (normalizado y real) |
| **El cambio en `FrameCache` mueve un bit de los frames de indicadores** y la reproduccion falla por algo que no es del motor | `test_exact_bars_match_float_frames_bitwise`, `test_read_candles_output_unchanged` | Los frames `float` se arman igual que hoy (D5) |
| **La tolerancia de 6.4 esconde un error** | El caso con `c = 0` es exacto | Tolerancia derivada de la corrida, no elegida. El desfase de una vela no entra en la tolerancia: se calcula aparte (6.4) |
| **La reproduccion contra el registro real no corre en CI** | Solo la corre Santi | La version sintetica corre en CI sobre todas las celdas; el script queda versionado para volver a correrlo |
| **El modelo de parciales es arbitrario** (10% del volumen de los 60 minutos anteriores; los numeros los decidio Santi) | — | Declarado (D4.2); el research puede apagarlo o barrerlo |
| **Liquidacion aproximada** (formula sin verificar contra un caso real, tramos de hoy) | Comparacion con un caso real de Binance cuando exista la Fase 4 | Declarado (D8), conservador en la perdida |
| **`close_position`, el reemplazo de listas y los escalones atados no existen tal cual en Binance** | Fase 4, contra testnet | Declarado (D29); el adaptador los emula **sin decidir nada**: lo que no sale bien vuelve como un resultado con motivo, y la reaccion es del motor (D33). Si no pudiera emularlos, la interfaz cambia y este diseño se corrige: por eso se listan como hechos a verificar |
| **El adaptador de Binance termina decidiendo** que hacer con una posicion sin proteccion | `design-reviewer` en la Fase 4; `test_unprotected_exit_through_the_loop` ya ejercita la reaccion del motor | D33: la reaccion vive en `engine/orders.py` y la interfaz enumera los resultados. En backtest no se dispara, asi que su unica prueba son los tests con el venue envoltorio: no sacarlos |
| **El desfase de una vela del rebalanceo** se lee como un error contra el benchmark, o se tapa con una tolerancia ancha | Los dos tests de 6.4: coincide con la vela del desfase plana, y con la vela en movimiento la diferencia es la calculada | D34: el desfase es una decision de Santi, es igual en vivo, y su costo se escribe (`monto de la compra x retorno del activo comprado en esa vela`). Declarado en cada resultado de una cartera |
| **En vivo, una posicion queda hasta una vela base sin proteccion** cuando pierde su lista (D33): el motor reacciona en el tick siguiente, no en el mismo instante | `test_unprotected_exit_through_the_loop` fija cuando sale; en backtest no ocurre | Declarado (D33): es la consecuencia de que el tick tenga una sola pasada. Si en la Fase 6 pesa, se revisa con el segundo reloj de la seccion 9 |
| **Una escalera a medio llenar queda con el stop a menos de tres veces de la liquidacion** (2,2 a 2,8 en la tabla de D37) | `test_ladder_intermediate_states_keep_liquidation_beyond_the_stop`; `ledger-auditor` sobre D37 | Declarado: es la consecuencia de medir el stop sobre la operacion completa. Lo que si se exige es que en ningun estado intermedio la liquidacion quede antes que el stop; si no, la entrada se saltea |
| **Alguien lee el riesgo por operacion como un tope** | `RunResult.risk_per_trade` y `RoundTrip.risk_of_capital` son datos; ningun codigo los compara contra nada | Declarado (DM4): el motor informa, no limita. Un tope validado al cargar no se pidio |
| **En vivo Binance usa caja de un sleeve para una orden o un funding de otro** (el venue simulado lo impide con los bolsillos; Binance no separa) | En backtest no puede pasar. En vivo lo veria I3 del libro | Declarado (D35). Como se evita en vivo es de la Fase 5 |
| **La liquidacion por funding que agota el margen es mas dura que la de Binance** (pierde la ganancia sin realizar) | Contador `funding_liquidations` en cada resultado | Declarado y `[VERIFICAR]` (D8). Si el contador no es cero en una estrategia que importa, se mira antes de leer su resultado |
| **Una variante apalancada de larga duracion** se lee como si la regla de distancia siguiera valiendo | Contadores `stop_rule_eroded` y `liq_before_stop`; la gemela a 1x al lado | Declarado (D8, D27, LA-V14) |
| **Lo que guarda el `OrderManager` no sale del diario** (el `OrderTag` de cada orden, el estado de las salidas) | En backtest no hay reinicio del motor, solo del libro (5.6) | Declarado: como se persiste es de la Fase 5 (seccion 9). El `clientOrderId` deterministico permite volver a asociar una orden con su decision |
| **`pydantic` convierte un `float` del YAML a `Decimal` con mas digitos** | `test_config_number_goes_through_repr` | Validador `before` propio (D16) |
| **La velocidad no cumple** | `test_engine_speed_budget`, `bench.py` | Seccion 8.2: primero perfilar; el orden del bloque F6 |
| **Memoria con varios instrumentos de 1m** | El runner del exploratorio ya mide 1,7 GB de pico por instrumento al cargar | Una carga por instrumento; los frames `float` de 1m se liberan despues de resamplear (como hoy) y queda el OHLCV entero, 106 MB por instrumento y 5 años |
| **Integracion tardia de la tanda 3** (venue simulado, decision y resultados se juntan en el paso 22) | **La transcripcion de proteccion**, dentro de la tanda 3: un frente la emite y el otro la consume (seccion 6); y el paso 22 | Contratos de 7.3 en codigo antes de la tanda (pasos 12 y 13); si el PM no llega a revisar tres frentes con cuidado, lanza menos |
| **Una metrica difiere de `quantstats` y alguien "corrige" `backtest/metrics.py`** | Revision del paso 11 | D31: una diferencia se entiende primero; un error de formula se eleva a Santi, porque cambia la lectura del exploratorio 1 |

### 8.2 Velocidad (FM.10)

**Medido en la PC de Santi el 2026-10-10** (Windows 10, Python 3.13.7, numpy
2.4.4, pandas 3.0.2, un proceso), con un prototipo sobre **datos sinteticos**
fuera del repo: 2.640.000 velas de 1 minuto (5 años) y sus 44.000 velas de
1h, un perpetuo, RSI largo y corto con stop de 5%, take profit de 3% y señal,
funding cada 8 h, unos 600 round trips, libro `Decimal` con invariantes
despues de cada evento. Mediana de tres corridas:

| Que | Tiempo |
|---|---|
| Recorrido por vela base en cuatro puntos, sin valuar ni comparar | 29 ms |
| Lo mismo, valuando la cuenta en `Decimal` y comparando libro contra venue en cada vela | 48 ms |
| **Resolucion de 1 minuto con descenso perezoso**, con valuacion y comparacion | **51 ms** (159 velas base con descenso, 5.209 minutos recorridos de 2,64 millones) |
| Resolucion de 1 minuto recorriendo los 60 minutos de toda vela con posicion (sin el chequeo previo) | 456 ms (932.329 minutos) |
| Trailing (activacion a +3%, distancia de 1%) con descenso perezoso | 54 ms |
| Trailing activo casi todo el tiempo (activa al entrar, distancia de 10%), **sin** el chequeo previo del trailing | 1.353 ms (1.014.746 minutos) |
| El mismo, **con** el chequeo previo | 98 ms (33.566 minutos) |
| Memoria del OHLCV entero de 1 minuto, un instrumento, 5 años | 106 MB |

El descenso perezoso y el recorrido minuto a minuto dieron **el mismo saldo
final al centavo de 1e-8** en todos los casos medidos: es la verificacion del
prototipo de que el chequeo previo es exacto (en el motor es un property
test). Conclusiones: resolver en 1 minuto cuesta, con el chequeo previo, unos
milisegundos sobre la vela base; sin el chequeo previo, medio segundo en el
caso comun y mas de un segundo con un trailing siempre activo. El chequeo
previo no es una optimizacion opcional: es parte del diseño (D7).

Mediciones heredadas del diseño anterior (contenedor de 4 nucleos, Python
3.13, velas sinteticas de 1h), que siguen valiendo como orden de magnitud:

| Que | Tiempo |
|---|---|
| Motor semilla, `run_backtest` (perpetuo, RSI largo y corto, stop 5%, funding cada 8 h, 597 trades) | 1,10 s, del que el recorrido vela a vela es 0,04 s; el resto es armar un `DataFrame`, `funding_path`, `validate_trade` y `_ruin` por trade |
| Indicadores y arboles vectorizados (4 arboles de RSI) | 0,008 s |
| Los mismos, reevaluados en cada vela sobre una ventana de 500 (como vivo) | 1,5 ms por vela; 66 s para 44.000 |
| Metricas de equity (`cagr`, `max_drawdown`, `sharpe`, tramo plano) | 0,011 s |
| `cagr_at_target_dd` | 0,80 s |
| `adverse_drawdown` | 0,12 s |

El prototipo no tiene lo que el motor real agrega (dataclasses de eventos y
ordenes, `OrderManager`, registro de decisiones, despacho por catalogos,
`check_all` completo con sleeves): por eso el objetivo deja un orden de
magnitud de margen sobre lo medido.

**Lo que cambia con la segunda y la tercera pasada del diseño (2026-10-11 y
2026-10-12).** El prototipo completo no se volvio a medir. Lo que se suma al
camino de una corrida y lo que se saca:

| Cambio | Efecto esperado |
|---|---|
| (Tercera pasada, 2026-10-12) El tick vuelve a tener un solo `venue.poll` y una sola comparacion contra el venue | **Saca** el segundo `poll` y la comparacion extra que la version anterior habia sumado. Lo que se agrega en esta pasada, el riesgo de cada entrada y la liquidacion de los estados intermedios de una escalera, son unas pocas cuentas por entrada |
| El chequeo local de I6c en cada asiento que toca un costo | **Medido** sobre 2.400 fills sinteticos: 1,1 ms con enteros en unidades de la precision; 15 ms con `Fraction`. Se implementa con enteros |
| Las cuatro cotas del libro y la caja por bolsillo del venue | Unas pocas comparaciones y un diccionario mas por evento. Milisegundos |
| La verificacion de que cada vela base es el agregado de sus minutos pasa de cada corrida a cada carga (DR-V13) | **Saca** del camino de la corrida un barrido de 2,64 millones de filas |
| `SpecBook` y `CostBook` se cargan una vez por carga, no en cada corrida (DR-V13) | **Saca** la lectura de tres YAML por corrida |
| El oraculo LA-T13 y la comparacion por bolsillo | Solo en los tests (`run_checked`): no estan en `engine.backtest.run` |

El objetivo y lo esperado no cambian. Si el paso 29 mide otra cosa, vale lo
que mida.

**Corrida de referencia:** 44.000 velas de 1h con sus velas de 1 minuto, un
perpetuo, estrategia de señales largo y corto con stop, take profit y señal,
funding cada 8 h (5.500 eventos), unos 600 round trips, fill pesimista,
`resolution: {default: one_minute}`, participacion 10% sobre 60 minutos, invariantes
despues de cada evento, comparacion contra el venue y valor cuota por vela.

**Objetivo:**

| Medida | Objetivo | Esperado |
|---|---|---|
| `engine.backtest.run` de la corrida de referencia (sin cargar datos) | **≤ 1,0 s** | 0,3 a 0,7 s |
| La misma con un trailing en vez del take profit | ≤ 1,2 s | 0,3 a 0,8 s |
| `run` + `run_metrics` (set del roadmap, por año y por regimen; sin `cagr_at_target_dd`) | **≤ 1,5 s** | ~0,8 s |
| `run_pair` (la corrida y su gemela a 1x) | ≤ 2,0 s | El doble de `run` |
| Cartera diaria de dos activos, 5 años (1.826 velas) | ≤ 0,2 s | |
| `cagr_at_target_dd` sobre el resultado del motor, si el research lo pide | ≤ 0,5 s (reusar el equity en numpy en vez de rearmarlo con pandas: punto 2 del orden del bloque F6) | |

Con eso, las ~1.500 corridas de descubrimiento de la propuesta del
exploratorio 2 son del orden de 1.500 x 1,5 s / 4 procesos ≈ 10 minutos (el
doble si todas llevan gemela). Lo que si crecio es la **carga**: cada proceso
mantiene el OHLCV entero de 1 minuto de sus instrumentos (106 MB por
instrumento y 5 años). El research carga una vez por instrumento y proceso y
corre todas las celdas sobre esa carga (bloque F6, "no recalcular").

**Como se mide:** `scripts/motor/bench.py` arma la corrida de referencia con
una semilla fija, hace una corrida de calentamiento y cinco medidas con
`time.perf_counter`, y reporta la mediana y el desglose (preparar, loop, venue
con cuantos descensos y minutos, libro, comparacion, resultados, metricas) con
la version de Python, pandas y numpy y la cantidad de nucleos. La medicion se
pega en el mensaje del commit del paso 29 y en el informe de cierre.
`test_engine_speed_budget` (marcado `slow`) corre una version de la misma
corrida y falla solo si tarda mas de 5 veces el objetivo: atrapa regresiones
de un orden de magnitud sin volver la suite fragil en una maquina lenta. **Si
el paso 29 mide mas de 1 s**, no se mergea: se perfila y se aplica el orden
del bloque F6 (sacar trabajo del camino caliente, numpy en vez de pandas en
piezas chicas) antes de pensar en compilar. Compilar con numba o usar GPU no
entra en esta fase.

**Sin estado global** (para repartir corridas entre procesos): los catalogos
(`RULES_SINGLETONS`, `EXIT_RULES`, `SIZERS`, `FILL_MODELS`, `FUNDING_PRICINGS`...)
se llenan al importar y no se mutan despues; el contexto `decimal` es local
(`money_context()`); `FrameCache` y todo el estado de una corrida se pasan por
parametro. `test_parallel_runs_are_identical` lo verifica.

### 8.3 Que invariante de `CLAUDE.md` podria romper esta fase sin que los tests lo noten

1. **Invariante 1, look-ahead, por una pieza de catalogo que no esta en el
   guard.** El guard de truncamiento del diario solo ve lo que corre. Por eso
   el test de inventario del riesgo 1 de la tabla: toda clase registrada en un
   catalogo tiene que aparecer en una estrategia del guard.
2. **Invariante 1 por el sizing o por una salida que mira los minutos.** El
   sizer decide al cierre `T` con precios `<= T`; si alguien "mejora" el
   tamaño leyendo la apertura siguiente desde las `ExactBars` (que el venue si
   tiene), o una salida lee la serie de 1 minuto para "saber" cuando se toco
   un nivel, el guard lo ve solo si cambia una decision registrada.
   Mitigacion: el `RiskManager` y las salidas reciben la `MarketView`, que
   solo conoce velas base cerradas; un escaneo estatico prohibe importar
   `ExactBars` o `MarketFeed` en el codigo de decision.
3. **Invariante 1 por el venue.** Con la resolucion de 1 minuto el venue
   tiene a mano mas futuro que antes (los minutos que faltan de la vela). Lo
   usa solo para emparejar ordenes que ya estan en reposo; la unica
   informacion que sale hacia la decision son los fills, con su hora. El
   chequeo previo del descenso mira el rango de la vela base entera, pero no
   decide nada con el: solo elige entre recorrer o no, y el resultado es el
   mismo (property test). El tope de participacion mira hacia atras (D4.2).
4. **Invariante 2 por un nivel derivado de un indicador.** FM.7 deja los
   indicadores en `float`. Hoy ningun nivel de dinero sale de un indicador (los
   stops son porcentajes de la config), pero el dia que entre un stop por ATR,
   un `float` se convierte en precio. Regla escrita: la unica conversion
   permitida es `money.from_indicator(x)`, que cuantiza al tick en el mismo
   paso y queda contada en el resultado. No existe hasta que haga falta; el
   escaneo de `test_no_float_in_money_paths` lo ve si alguien lo hace a mano.
5. **Invariante 3, tautologia.** Era el hallazgo central del `ledger-auditor`
   en su primera pasada, y el de la segunda (LA-B7) es su resto: como el libro
   copia lo que el venue informa, si el venue simulado calcula mal un monto
   las dos cuentas coinciden y la comparacion no lo ve. Lo ven tres cosas que
   no usan el calculo del venue: las cuatro cotas del libro (4.2), que corren
   siempre; el oraculo que recalcula la caja desde cantidad y precio (LA-T13),
   que corre sobre el diario de toda corrida de test; y las propiedades del
   venue (LA-T12). Lo que sigue sin detector automatico es un error que
   respete las cotas (por ejemplo, una comision con la tasa equivocada): eso
   lo ven los tests del venue con numeros calculados a mano y el
   `ledger-auditor` despues del paso 18.
6. **Invariante 6, la composicion.** `engine/backtest.py` y `engine/twin.py`
   son los unicos modulos que solo existen en backtest. Si ahi se agrega
   logica (un filtro de entradas, un ajuste de tamaño, una validacion), el
   vivo no la tiene. Regla: `backtest.py` solo construye objetos y llama; la
   validacion de la corrida (`validate.py`) y la construccion de estrategias
   (`build.py`) son compartidas con el armado de vivo; `twin.py` solo
   transforma config. Un escaneo lo verifica
   (`test_composition_only_builds`) y el `design-reviewer` lo mira en sus
   pasadas.
7. **Invariante 6 por el warmup.** El backtest precalcula con toda la
   historia y el vivo con una ventana. Un warmup declarado corto da decisiones
   distintas con el mismo codigo, y ni el guard de truncamiento ni un
   simulador de vivo que trunca solo por la derecha lo ven. Por eso el
   `IncrementalFeed` trunca tambien por la izquierda y el paso 9 cierra el
   caso conocido (D30). Queda lo que `CLAUDE.md` ya declara: los warmups se
   midieron con parametros canonicos y sobre lo observado; el margen 1,5x no
   es una cota.
8. **Invariante 6 por el adaptador.** La interfaz del venue promete cosas que
   el simulador hace atomicas y Binance no. Si el camino de error de esas
   cosas se escribe en el adaptador de la Fase 4, es logica de decision que
   solo existe en vivo y que ningun backtest ejercita. Por eso la reaccion
   esta en el motor desde esta fase y la interfaz enumera los resultados
   (D33). El riesgo que queda es al reves: como en backtest esa reaccion no
   se dispara nunca, **su unica cobertura son los tests con el venue
   envoltorio**; si alguien los saca "porque nunca pasa", el vivo queda sin
   red.
9. **Invariante 8, holdout.** El motor no carga datos (FM.9), pero hace barato
   correr miles de corridas: nada impide que un script del research pida una
   ventana despues del corte por el sello y la mire dos veces. El sello lo
   rechaza (`HoldoutViolation`); el registro auditable de miradas (F6.3) es de
   la Fase 3. El recorte del paso 9 sale del store por el procedimiento de la
   Fase 1 (convergencia de un indicador, no resultado de una estrategia), y lo
   corta Santi.

---

## 9. FUERA DE ALCANCE

| Que | A donde va y por que |
|---|---|
| `BinanceSpot`, `BinanceUsdm`, reintentos con `clientOrderId` (F2.2 completo), presupuesto de rate limit (F2.8), politica de reintentos (F2.9), testnet y mainnet (F2.10), pendientes de seguridad heredados de la Fase 1 | **Fase 4.** La interfaz y el `clientOrderId` deterministico ya existen (D17); falta lo que habla con el exchange |
| Poner los simbolos en margen aislado y fijar el apalancamiento por API | **Fase 4** (D8) |
| Como emula el adaptador lo que la interfaz promete y Binance no trae tal cual: la lista de proteccion en USD-M (cancelar la otra pata al llegar el fill), `close_position` en spot y en un limite, el reemplazo de una lista en dos llamadas, cancelar los escalones atados al cerrar la posicion, partir un fill que cruza cero | **Fase 4** (D29). El venue simulado lo hace atomico. El adaptador traduce lo que diga Binance a los resultados de la interfaz (`ReplaceOutcome`, `VenueOrderUpdate` con motivo) y **no decide nada**: que hacer con una posicion que quedo sin proteccion ya esta en el motor (D33) |
| Simular fallas de Binance en backtest (un reemplazo que falla, una proteccion rechazada) | **No se hace.** El venue simulado es atomico; la reaccion del motor se prueba con un venue envoltorio en los tests (D33) |
| **Un segundo reloj del motor**: revisar las reacciones B y C cada minuto, igual en backtest y en vivo, en vez de al cierre de la vela base | **A evaluar** si el research muestra que la demora de hasta una vela base pesa (decision de Santi, 2026-10-11). Hoy B, C y el trinquete se manejan al cierre de la vela base (D18) |
| **Escalera a la baja con montos fijos** por orden, en vez de pesos que reparten la parte del capital de la operacion | Mas adelante, como otra opcion de la entrada (D37; decision de Santi, 2026-10-11) |
| **Sizing por riesgo** (F4.4 como esta escrito: la posicion calculada para que la distancia al stop sea un porcentaje fijo del capital, con el apalancamiento derivado de ahi, F4.8) | **Sale de esta fase** (Santi, 2026-10-12). Con stops de porcentaje fijo es equivalente a la forma unica (riesgo = parte puesta x stop), y el motor ya informa ese riesgo en cada resultado (DM4). **Vuelve como otra entrada del catalogo de sizers cuando entren stops de distancia variable** (por ATR u otro indicador; ver "Stops dinamicos", abajo) |
| **Un tope de riesgo por operacion validado al cargar** | No se pidio; no se agrega. El riesgo por operacion es un dato informado, no un limite (DM4) |
| **Reaccionar dentro del mismo tick** a un fill o a un rechazo (un segundo `poll` y una segunda ronda de decisiones: las "vueltas de seguimiento" de la version anterior), para comprar en la misma apertura en que se vende o para sacar a mercado en el mismo instante una posicion sin proteccion | **No se hace** (Santi, 2026-10-12). El tick tiene una sola pasada y todo lo que reacciona lo hace en el tick siguiente (D7, D33, D34) |
| **Como se evita en vivo que Binance use caja de un sleeve para otro** (el venue simulado lo impide con los bolsillos, D35) | **Fase 5**: subcuentas, o verificar antes de mandar y hacer halt ante la diferencia |
| **Persistir lo que guarda el `OrderManager`** (el `OrderTag` de cada orden, el estado de las salidas) y reconstruirlo tras un reinicio | **Fase 5**, con el diario persistente. En esta fase vive en memoria |
| **A que sleeve va un deposito que no estaba programado** (en vivo, la plata que Santi manda a la cuenta) | **Fase 6.** En backtest todo deposito sale del calendario, que trae sus partes (D15) |
| Diario en SQLite, DDL, migraciones, foto materializada, escrituras atomicas (restriccion 4 del bloque F3) | **Fase 5.** El diario en memoria tiene la forma que la Fase 5 persiste (4.1), con alta atomica en la interfaz |
| Conciliacion contra Binance con tolerancia por activo, ordenes abiertas y operaciones (F3.8), halt (F3.9), recuperacion desde diario mas exchange (F3.10) | **Fase 5.** El enganche ya esta en el loop (`Reconciler`, D26) y el reinicio en memoria (5.6) es la base |
| Politica de ajustes en vivo: cada `Adjustment` con su hallazgo de conciliacion, suma de valores absolutos contra la tolerancia, halt; **y el asiento de un ajuste admitido** (que mueve y contra que cuenta) | **Fase 5.** En backtest estan prohibidos (D26, cambio e) y el asiento no esta escrito en este diseño (LA-V18) |
| **Vender o retirar una tenencia de la cuenta** (el BNB de las comisiones) | **Fase 6**, con quien repone el BNB. El libro los rechaza hoy; son asientos que se suman, sin tocar los que existen (D11, LA-V17) |
| Tolerancia de las verificaciones exactas del libro contra lo que informa Binance (el `realizedPnl` de un fill contra el nocional de entrada, I6b) | **Fase 5.** Contra el venue simulado son exactas; como redondea Binance se ve con fills reales |
| Representacion persistida del dinero (texto o entero) | **Fase 5** (DM1 ya esta cerrada) |
| `WallClock`, `LiveFeed`, runner, Telegram, healthcheck, kill switch, tracking error contra el vivo | **Fase 6** |
| **Quien repone el BNB en vivo** (comprarlo, cuando, con plata de que sleeve) | **Fase 6.** El libro ya sabe asentar la tenencia y la comision en BNB (D11) |
| **Que stablecoin conviene** (USDT, USDC, FDUSD) | **Fase 3**, research: pesan el spread y la liquidez de cada par. El motor trae la excepcion de costos por par y una moneda de cuenta por corrida (D13) |
| Sweep, walk-forward, Deflated Sharpe, registro auditable del holdout (F6.3), validacion cruzada, pre-registro del exploratorio 2, test con precios inventados, eleccion final de la definicion de regimen, la grilla de porcentajes de stop, exigir la gemela a 1x para aceptar una variante apalancada | **Fase 3.** El motor da los resultados partidos (FM.8) y la gemela (D27); que se hace con ellos es research |
| `cagr_at_target_dd` corriendo el motor a distintas exposiciones (en vez de reescalar los trades) | **Fase 3**, si el research lo necesita: cuesta una corrida por punto de la busqueda |
| Rendimiento de la caja (reserva en letras, DTB3) | **Fase 3**, como sensibilidad sobre el resultado (propuesta 2, seccion 9). La caja rinde 0% en el motor; un evento de interes no esta en F3.2 y entraria como tipo nuevo si hiciera falta |
| **Agregar margen a una posicion abierta** (idea de Santi, 2026-10-10: apalancar y, si el precio cae antes de subir, sumar margen en vez de que la corte el stop) | **Sin diseñar.** Hoy no se modela agregar ni quitar margen a una posicion abierta. La interfaz del venue **no deja el metodo** (un metodo sin quien lo llame no se puede probar, y `SimulatedVenue` tiene que implementar la interfaz entera); cuando se diseñe, es sumar un metodo al venue y un tipo de evento al libro. Lo que este diseño si deja listo es lo que lo haria caro despues: el libro lleva el margen por variaciones (`margin_delta`) y el venue recalcula la liquidacion cuando el margen cambia (ya lo hace con el funding) |
| Mover plata entre billeteras durante la corrida | No planeado. Cada sleeve reparte sus aportes entre sus billeteras (D10, D15). El evento `Transfer` del libro existe y tiene test (F3.2 lo pide); **el venue no tiene el comando** (DR-V4): ninguna pieza del motor lo dispararia, y un metodo sin quien lo llame no se puede probar. Es el mismo criterio que con agregar margen |
| Trailing sobre instrumentos que se resuelven por vela base (la serie diaria larga del oro) | No se ofrece (D7; decidido por Santi el 2026-10-11) |
| Depositos o retiros de un activo que opera una estrategia | **Fase 5**, si aparece. El libro los rechaza (4.2) |
| Stops dinamicos (por ATR u otro indicador) | Cuando el research lo pida, con `money.from_indicator` (8.3, punto 4). Con ellos vuelve el sizing por riesgo, como otra entrada del catalogo de sizers (DM4) |
| Margen cruzado, modo hedge, subcuentas, COIN-M, futuros trimestrales, `tradfi_perp`, perpetuos con margen USDC | No planeados. COIN-M y trimestrales: propuesta 2, seccion 9; `tradfi_perp` esta en el `Literal` del schema pero fuera del universo, y el motor lo rechaza |
| Niveles VIP, promos de spot que no estaban en las capturas, comisiones historicas | Cuando cambien: son filas de `costs.yaml` (D13) |
| Orden real de los precios **dentro del minuto** (datos tick a tick) | Disparador del roadmap (movimientos bajo 0,8%). Con resolucion de 1 minuto la incertidumbre que queda es la de un minuto, y ahi rige "adverso primero" |
| `direction: short` en el motor semilla | No se toca `simple.py` (restriccion 4); el motor nuevo si lo soporta |
| Corregir una formula de `backtest/metrics.py` por una diferencia con `quantstats` | Se eleva a Santi (D31): esas funciones produjeron los numeros del exploratorio 1 |
| Numba, GPU | **Fase 3**, solo si la medicion lo pide (8.2) |

---

## 10. Donde un implementador se puede equivocar sin que un test lo detecte

1. **El flanco en la primera vela de `trade_start`.** El motor semilla calcula
   el flanco sobre la serie entera y despues lo recorta a la ventana: la primera
   vela de la ventana usa la vela anterior (del warmup) para decidir si es
   flanco. Calcularlo sobre la serie ya recortada pierde ese flanco. El test de
   reproduccion lo ve solo si alguna celda tiene la condicion prendiendose
   justo ahi; agregar ese caso a mano.
2. **El `flip`** son tres cosas en la misma apertura, en este orden: cancelar
   la lista de proteccion de la posicion que se cierra, la salida, y la
   entrada del otro lado (con su proteccion adjunta); la entrada se dimensiona
   al cierre con el equity menos el costo estimado de la salida. Mandarlas en
   otro orden en perpetuo netea; dejar viva la lista vieja deja un stop del
   lado equivocado.
3. **La proteccion de una entrada** (stop, take profit, trailing) queda en
   reposo con el fill, en la misma vela (5.2, paso 11): viaja adjunta a la
   orden de entrada justamente porque el loop se entera del fill recien en el
   tick siguiente. Mandarla aparte, cuando el loop ya vio el fill, deja una
   vela sin proteccion, y el test de reproduccion lo ve solo si hay un stop en
   la vela de entrada (`test_sl_can_fire_on_the_entry_candle` portado lo
   cubre: no sacarlo).
4. **Un stop movido** (B, C, trinquete) es reemplazar la lista entera
   (`replace_order_list`) con identificadores nuevos (los de la decision que
   lo mueve, D17). Reusar el identificador lo hace rechazar como duplicado;
   cancelar y colocar por separado deja, en vivo, una ventana sin proteccion
   que el simulado no muestra. **El nivel se da por movido solo cuando el
   venue contesta
   `REPLACED`**: actualizar `ExitState` al decidir, y no al confirmar, hace
   que el motor crea que el stop esta donde no esta (D33); en backtest no se
   nota, porque el venue simulado siempre confirma.
5. **`Decimal` contra `numpy.int64`.** Los precios del venue son `int64` de
   numpy; compararlos o mezclarlos con `Decimal` depende de como numpy
   implementa la conversion, y un producto de dos `int64` desborda callado
   (1e13 x 1e8). Toda frontera `ExactBars` → aritmetica pasa por los accesores
   de `ExactBars` (`ohlc`, `volume_sum`), que devuelven `int` de Python, y
   toda frontera a dinero por `money.from_scaled`, que ademas rechaza lo que
   no sea `int`. El camino inverso, de un nivel `Decimal` al entero con el
   que se compara contra la vela, es `money.to_scaled`: `int(nivel * 10**8)`
   trunca callado, y el escaneo prohibe `int(` fuera de `money.py` y
   `series.py`.
6. **El calendario trimestral** se evalua con la etiqueta de la vela que
   cierra (la vela del 1 de enero cierra el 2 a las 00:00): es la convencion de
   `rebalanced_portfolio` ("primera fila de cada trimestre"). Usar la hora de
   cierre corre el rebalanceo un dia.
7. **El tope de participacion** compara cantidad en unidades del activo base
   contra el volumen en 1e-8 del activo base (no el volumen en quote), y su
   ventana termina en la **apertura de la vela de resolucion del fill**: son
   las velas que cerraron a mas tardar ahi. Para una orden en reposo, el
   minuto donde llena **no entra** (su fill lleva la hora del cierre de ese
   minuto, y "cierre <= hora del fill" lo incluiria). Una ventana que incluye
   la vela del fill o las siguientes rompe el truncamiento y solo lo ve
   `test_participation_window_only_looks_back`.
8. **Signo del funding.** `wallet_flow` es el flujo de la billetera (negativo
   = se pago) en el venue **y** en el libro; `funding_paid` es el acumulado
   (positivo = se pago). Si alguien vuelve a tener un campo "pagado positivo"
   en un evento, las invariantes cierran igual y el reporte queda al reves.
   `test_funding_sign_convention` mira el reporte, y la comparacion contra el
   venue mira el saldo.
9. **Polvo en spot.** La cantidad de la posicion es el saldo neto del activo;
   despues de vender "todo", lo que queda no es una posicion abierta para la
   estrategia (puede volver a entrar: lo decide `OrderManager.is_flat` con la
   spec), pero sigue en el libro con su costo base y en el equity, y la
   proxima compra **se suma** a el. Tratarlo como posicion abierta bloquea
   todas las entradas siguientes; borrarlo rompe I1 e I4; no fundirlo lo
   acumula viaje a viaje.
10. **El contexto `decimal` en procesos hijos.** Cada corrida abre su
    `money_context()`; un `ProcessPoolExecutor` con `fork` hereda el contexto
    del padre y con `spawn` no. No depender de ninguno: `engine.backtest.run`
    lo abre siempre.
11. **`Ledger.append` no puede dejar un evento en el diario si el libro lo
    rechazo**, ni un libro a medio aplicar si una invariante salto: aplicar
    sobre el libro, verificar, y recien agregar al diario; ante una excepcion,
    reproyectar y relanzar. Lo mismo `append_batch`, para el lote entero. Un
    `try/except` que siga es exactamente lo que la restriccion 3 del bloque F3
    prohibe.
12. **Indices de pandas en los resultados.** El valor cuota va indexado por la
    **etiqueta** de la vela base (apertura), con el valor al cierre, como
    `equity_curve`; indexarlo por la hora de cierre desplaza todas las metricas
    por dia una vela.
13. **Specs por fecha:** la spec de una orden es la vigente en el instante del
    **fill**, no de la decision. Cerca de un cambio de nocional minimo las dos
    pueden diferir; el riesgo valida con la de la decision y el venue con la del
    fill: si difieren, rechaza el venue, y queda en el registro.
14. **`quote_qty` se calcula una vez, en el venue**, con su direccion (compra
    hacia arriba, venta hacia abajo, en spot y en USD-M). Volver a multiplicar
    cantidad por precio en el libro, en el traductor o en los resultados
    **para mover un saldo o un costo** da el mismo numero con specs reales y
    otro con specs neutrales: los tests con specs reales no lo ven. El libro
    si multiplica cantidad por precio en la cota b de 4.2, pero **solo para
    acotar** lo que informo el venue: el saldo se mueve con `quote_qty`.
15. **La hora de un fill en reposo** con resolucion de 1 minuto es el
    **cierre** de su minuto (no su etiqueta, y no el cierre de la vela base).
    De esa hora depende que funding se cobra. El `exit_time` del round trip,
    en cambio, es la etiqueta de la **vela base**: es lo que se compara con el
    motor semilla.
16. **La regla 4 de D7** (lo que entra dentro del recorrido no sale con
    ganancia en la misma vela) es por **vela de resolucion**, no por vela base,
    y no aplica a la entrada a mercado de la apertura. Aplicarla por vela base
    cambia resultados sin que ningun caso chico lo muestre.
17. **El punto de apertura de un trailing activo:** primero se mira si la
    apertura salto el nivel calculado con el extremo **anterior** (llena en la
    apertura), y solo si no, la apertura actualiza el extremo. Al reves, una
    apertura con salto hacia arriba y despues hacia abajo se evalua mal.
18. **La comparacion libro contra venue** mira libre mas bloqueado y la
    **union** de claves de los dos lados. Una implementacion que recorre solo
    las claves del libro no ve un saldo que el venue tiene y el libro no.
19. **La regla de distancia tiene dos piezas y ninguna reemplaza a la otra:**
    el tope de 30% de lo puesto es el limite que se escribe y se entiende; la
    formula exacta al armar la orden es la red de seguridad, y muerde donde el
    tope no ve (otro tramo de margen, otro `mmr`). Dejar solo el tope acepta
    lo que la formula rechazaria. **En una escalera las dos se aplican a la
    operacion completa, con la escalera llena: aplicar el tope de 30% prefijo
    por prefijo es volver a poner lo que Santi saco** (D37); lo que se mira en
    los estados intermedios es otra cosa, que la liquidacion no quede antes
    que el stop. Y las dos, mas la condicion "a 1x no se aplica", viven
    **solo** en `venue/margin.py`: un `if leverage > 1` suelto en el schema o
    en el riesgo es la segunda copia que un dia va a decir otra cosa.
20. **Valuar antes de aplicar los aportes** (LA-V2) y emitir cuotas hacia abajo.
    El test con un solo aporte lo ve; lo que no ve es un aporte con fecha
    nominal entre dos cierres: el calendario ya lo llevo al primer cierre
    posterior (D15), y se valua y se asienta en ese tick, no antes.
21. **`Inexact` esta atrapado:** una division o un `quantize` directo en el
    contexto de la corrida levanta. Toda division de dinero es
    `money.ratio`, y todo redondeo `money.quantize` o `money.split`, que
    trabajan en su contexto anidado. La tentacion es sacar el trap "porque
    molesta".
22. **La gemela a 1x** recibe los porcentajes sobre lo puesto **ya traducidos
    a precio** por la misma funcion que usa la corrida apalancada
    (`exits.margin_pct_to_price`). Recalcularlos a mano (`pct / L`) puede
    diferir en el ultimo digito y dar niveles a un tick de distancia: las
    operaciones dejan de ser las mismas por redondeo y no por tamaño. Los dos
    porcentajes que ya son de precio (la distancia del trailing y la del
    trinquete) no se tocan: dividirlos por `L` es el error contrario. Los de
    una escalera (la primera caida y el stop) **si** se traducen: desde el
    2026-10-12 van sobre lo puesto.
23. **La escalera:** las caidas se **suman** desde el precio de referencia;
    encadenarlas (cada escalon un % debajo del anterior) da otros niveles y
    ningun test de forma lo nota, solo `test_ladder_table_of_santi`. La
    primera caida se traduce a precio una vez y las demas salen de
    multiplicarla: traducir cada paso por separado cambia el ultimo digito y
    desalinea a la gemela. El stop sale del precio medio de la escalera
    **llena**, calculado al decidir, y es un nivel absoluto: no se recalcula
    con el precio medio de lo que va llenando. El stop y el take profit van con
    `close_position`, porque la cantidad crece con cada escalon. El take
    profit sobre el precio medio se vuelve a colocar al cierre de la vela base
    (lo decide el catalogo de salidas, `MoveFavorable`), no dentro de la vela:
    mientras tanto queda el viejo, que esta mas lejos. La lista de proteccion
    **nombra los escalones** (`linked_entries`), tambien cuando se la
    reemplaza: una lista nueva sin ellos deja escalones vivos despues de que
    el take profit cierra la posicion. Los niveles y los tamaños de todos los
    escalones se fijan en la decision, con el presupuesto de la operacion de
    ese cierre repartido por los pesos; no se recalculan cuando llena cada
    uno. Y los pesos son relativos: leerlos como proporciones del capital
    multiplica el tamaño de la operacion por su suma.
24. **El dueño de una moneda** (D9) lo fija el primer fill y lo conserva
    mientras quede cantidad, polvo incluido. Liberarlo al cerrar el viaje deja
    que otra estrategia herede el polvo y su costo.
25. **El orden dentro del unico `poll` del tick.** El `poll` del tick `T + 1`
    aplica, en este orden: los fills de mercado de lo que se mando en `T` (a
    la apertura de `T`), **despues** el funding con timestamp `T`, y despues
    lo que pasa dentro de la vela `T`. Aplicar el funding antes de los fills
    de la apertura rompe M8 (un evento de funding en la apertura de la vela de
    entrada se cobra). Y el loop **no vuelve a llamar `poll` despues de
    mandar**: una segunda llamada "para enterarse antes" del fill es la ronda
    dentro del tick que se saco (D7), y cambia cuando reaccionan el
    complemento, la compra de un rebalanceo y la salida sin proteccion.
26. **La liquidacion va antes que los fills de mercado de la misma apertura**
    (D8). Llenar primero la salida a mercado y despues mirar la liquidacion
    da una salida que pierde mas que el margen. Con mas caja en la cuenta no
    salta ninguna invariante de saldo; lo ve la cota d del libro, y
    `test_liquidation_goes_before_market_fills_at_the_open`.
27. **Cuando el funding supera el margen, el orden es: margen a cero, despues
    la caja libre del bolsillo, y si no alcanza, liquidacion** en lugar del
    funding (no ademas). Cobrar el funding y despues liquidar deja el saldo
    negativo; tomar el excedente de la billetera entera, y no del bolsillo,
    usa caja de otro sleeve.
28. **`entry: "single"` se queda como texto** en la `StrategySpec`. El motor
    semilla, que no se toca, compara `spec.entry != "single"`: normalizarlo a
    un objeto hace que rechace todas las estrategias, y lo ve recien
    `test_existing_yamls_resolve_unchanged` si afirma el tipo.
29. **El chequeo local de I6c es aritmetica exacta**: enteros en unidades de
    la precision (o `Fraction`), con las desigualdades multiplicadas en cruz.
    Dividir para sacar el costo unitario en `Decimal` levanta `Inexact` o,
    con un contexto que lo tolere, mete un redondeo que el chequeo existe
    para no tener.
30. **`prepare` no se queda con lo que devuelve**, ni con los frames. Guardar
    los arreglos en la estrategia "para no pasar por la vista" funciona igual
    en todos los tests de ejemplo y es un canal a `t + 1`.
31. **Las compras de un rebalanceo se dimensionan con la caja real**, en la
    decision del tick siguiente al de las ventas, con las tenencias de despues
    de las ventas **y con los precios de ese cierre**, no con los del cierre
    en que se vendio: la etapa de compra vuelve a calcular todo, no ejecuta un
    plan guardado. Mandar las compras en el mismo envio que las ventas (con un
    producido estimado) es el diseño que se descarto. Y la espera con las
    ventas todavia abiertas no gasta un reintento.
32. **Cada `Deposit` de un aporte lleva sus propias cuotas**, redondeadas
    hacia abajo una por una. La suma puede quedar unas pocas unidades de
    1e-18 por debajo de redondear el aporte entero: esta bien (el valor cuota
    no baja), y el test compara contra la cota, no contra igualdad.
33. **El riesgo por operacion** (`risk_of_capital`) es el presupuesto
    realmente puesto por el stop **sobre lo puesto**, dividido por el capital
    de la estrategia. Calcularlo con el nocional, o con el stop en precio sin
    volver a multiplicar por `L`, lo deja `L` veces mas grande o mas chico; a
    1x no se nota. Sale de la fraccion de precio ya traducida, vuelta a
    multiplicar por `L`: cuando `pct / L` no es exacto queda hasta `L x 1e-8`
    por debajo de `parte puesta x stop`, y un test que compare por igualdad
    falla por eso. Y es un dato: no se compara contra nada ni frena una
    entrada (DM4).
34. **El apalancamiento se manda una sola vez**, antes del primer tick, y no
    viaja en el plan de ordenes. Volver a mandarlo antes de cada entrada "por
    las dudas" no rompe nada en el simulador (repetir el valor vigente se
    acepta), pero en vivo es una escritura al exchange por operacion que nadie
    pidio.

---

## 11. Hechos externos a verificar en la implementacion

| Hecho | Donde importa | Como se verifica |
|---|---|---|
| Pasos de cantidad, ticks y nocionales minimos vigentes de BTCUSDT, ETHUSDT, SOLUSDT, XRPUSDT, DOGEUSDT, PAXGUSDT (spot y USD-M) | DM2, `instruments.yaml` | Foto de `exchangeInfo` (paso 31) **[SANTI]** |
| Fecha exacta y valor previo del cambio del nocional minimo del perpetuo BTCUSDT (5 → 100 USDT, noviembre de 2023) | DM2 | Anuncio de Binance **[SANTI]** |
| Todos los tramos de margen de mantenimiento de los cinco perpetuos (el primero ya esta en D8) | D8, `instruments.yaml` | Transcripcion desde el archivo de freqtrade, con fuente y fecha (paso 31) **[SANTI]** |
| La formula de liquidacion de USD-M en aislado one-way | D8 | Documentacion de Binance; caso real en la Fase 4 |
| Que el funding pagado en aislado se descuenta del margen aislado, y que el cobrado va al saldo | D8, LA-B3 | Documentacion; caso real en la Fase 4 |
| **Que hace Binance cuando el funding agota el margen aislado**: si toma el excedente del saldo disponible, y si liquida una posicion que tiene ganancia sin realizar | D8, LA-B6a | Documentacion; caso real en la Fase 4. Lo unico visto en la ayuda de Binance, el 2026-10-11 (dato que llego con las decisiones de ese dia; este diseño se hizo sin red): si no hay margen suficiente para cubrir el funding "puede resultar en una liquidacion", y el margen que cuenta para liquidar incluye el PnL no realizado |
| Que `quoteQty` de un fill de Binance sea el producto exacto de cantidad por precio | DM1, cota b de 4.2 | Un fill real en la Fase 4. Si no lo fuera, la cota b lo mostraria como rechazo: se ajusta ahi, con el dato |
| Si Binance reserva margen para una orden de entrada en reposo en USD-M aislado, y cuanto | D37 (el capital de la escalera reservado) | Documentacion; testnet en la Fase 4 |
| Que resultados puede dar en Binance cancelar una lista y colocar otra (los tres de `ReplaceOutcome`), en spot y en USD-M | D29, D33 | Documentacion; testnet en la Fase 4 |
| Que restricciones pone Binance a cambiar el apalancamiento de un simbolo con una posicion abierta o con ordenes en reposo | D29 | Documentacion; testnet en la Fase 4 |
| Comision de liquidacion de Binance | D8 | Documentacion |
| Spot cobra la comision en el activo recibido (sin BNB), y que hace si el BNB no alcanza | D11 | Documentacion; un fill real en la Fase 4 |
| Como redondea Binance comisiones, funding y `realizedPnl` | DM1, D26 | Un fill real en la Fase 4 |
| Precision de saldos en USD-M (en spot es 8) | DM1, `assets.yaml` | Foto de `exchangeInfo` / `GET /fapi/v2/account` en la Fase 4 |
| Binance arranca los simbolos de USD-M en margen cruzado | D8 | Documentacion |
| Cobertura de `mark_price` en los eventos de funding del store | D12 | Consulta sobre la base de Santi |
| Que PAXG cotice en la grilla de su tick en todo el historico (y cuanto se aparta XAUUSD) | 6.3, R4 | Consulta sobre la base de Santi |
| Que el volumen diario en 1e-8 no pase de `int64` en ninguna serie (DOGE) | D5, LA-V12 | El chequeo de `exact(tf)` sobre la base de Santi |
| Paso de `callbackRate` en USD-M (se asume 0,1%) y limites del filtro `TRAILING_DELTA` de cada par spot | D18, DM2 | Documentacion; foto de `exchangeInfo` (paso 31) |
| Que tipos de pata admite un OCO de spot (stop mas limite; stop mas trailing), y el codigo de rechazo de spot para un stop que dispararia al instante (en USD-M es `-2021`) | D29 | Documentacion; testnet en la Fase 4 |
| `closePosition` en `STOP_MARKET` de USD-M, y si se puede colocar sin posicion abierta | D29 | Documentacion; testnet en la Fase 4 |
| Nombres y convenciones de las funciones de `quantstats` que se comparan (dias por año, definicion de CAGR) | D31 | Al escribir `generate.py` (paso 11) |
| Fecha y serie exacta del peor caso de convergencia del PSAR lento (605 velas, SOLUSDT spot 1h) | D30 | Santi, al cortar el recorte del store (paso 9) |

Visto en la documentacion publica de Binance el 2026-10-09 y el 2026-10-10 (no
reemplaza la foto de `exchangeInfo` ni un caso real):

- **Precision de saldos en spot:** el ejemplo de `exchangeInfo` trae
  `baseAssetPrecision`, `quoteAssetPrecision`, `baseCommissionPrecision` y
  `quoteCommissionPrecision` en 8. Vienen por simbolo: el test de la foto
  (paso 31) los compara contra `assets.yaml`. USD-M queda sin ver.
- **`quoteOrderQty`:** spot lo admite en ordenes `MARKET`; la pagina de ordenes
  de USD-M solo documenta `quantity`.
- **`newClientOrderId` en USD-M:** `^[\.A-Z\:/a-z0-9_-]{1,36}$`, como asume D17.
- **Tramos de margen de mantenimiento** (2026-10-10): el repo de freqtrade
  publica la respuesta de `leverageBracket` de Binance para 924 simbolos
  (`freqtrade/exchange/binance_leverage_tiers.json`, ultimo cambio del archivo
  el 2026-10-08, commit `3a73cdf`). Santi autorizo bajarlo; esta en
  `data/referencia/freqtrade_leverage_tiers/` (fuera de git, sha256
  `EC83C1DE…9D9E1A`). Primer tramo de cada perpetuo del universo, que es el
  unico que alcanza una cuenta de 1.000 a 3.000 USDT:

  | Simbolo | Nocional hasta | `mmr` | `cum` | Apalancamiento maximo |
  |---|---|---|---|---|
  | BTCUSDT | 300.000 | 0,40% | 0 | 150 |
  | ETHUSDT | 300.000 | 0,40% | 0 | 150 |
  | SOLUSDT | 50.000 | 0,50% | 0 | 100 |
  | XRPUSDT | 40.000 | 0,50% | 0 | 100 |
  | DOGEUSDT | 80.000 | 0,65% | 0 | 75 |

  Ya esta en D8 y en el ejemplo de `instruments.yaml` de 4.5. Es la tabla de
  hoy: no dice como eran los tramos en el pasado. El repo es GPL, asi que el
  archivo no entra a git tal cual; los numeros se transcriben con fuente y
  fecha.
- **Lo que Binance informa por ejecucion:** en spot (`myTrades`), `qty`,
  `price`, `quoteQty`, `commission` y `commissionAsset` (el ejemplo trae
  `BNB`); en USD-M (`userTrades`), ademas `realizedPnl`. Es la base del cambio
  a de D26.
- **Ordenes condicionales de USD-M** (`STOP_MARKET`, `TAKE_PROFIT_MARKET`,
  `TRAILING_STOP_MARKET`): la documentacion las muestra tambien en un endpoint
  aparte ("New Algo Order"). Para la Fase 4.
- **Trailing:** en USD-M, `TRAILING_STOP_MARKET` con precio de activacion y
  `callbackRate` de 0,1% a 10%; en spot, `trailingDelta` en puntos basicos
  sobre `STOP_LOSS` y `TAKE_PROFIT`, con `stopPrice` como activacion, y
  tambien dentro de un OCO.
- **Stop que dispararia al instante:** Binance lo rechaza con `-2021` ("Order
  would immediately trigger").

Visto en la documentacion de NautilusTrader el 2026-10-10: los seis hechos de
D25.

Comisiones: capturas de la cuenta de Santi del 2026-10-09 (D13).

---

## 12. Correcciones propuestas a `FASES.md`, `CLAUDE.md` y `ROADMAP.md`

Este diseño no toca esos documentos: se aplican en el paso 32, y solo las que
Santi apruebe. El diseño ya asume la version corregida. Estado de cada una:
**aprobada** (Santi aprobo el texto), **sin objecion** (Santi la vio y no
objeto), **a aprobar** (el sentido esta decidido o es nuevo de esta version;
falta que Santi vea el texto).

### 12.1 `FASES.md`

| # | Que | Texto propuesto | Estado |
|---|---|---|---|
| 1 | **F4.8** ("Apalancamiento derivado del sizing, nunca al reves, y respetando la regla de distancia a liquidacion") no describe lo decidido: el apalancamiento es un numero que la estrategia escribe, y FM.2 pide correr reglas a 2x, 3x y 5x | F4.8: "**El apalancamiento lo escribe la estrategia**, junto con la parte del capital que pone en cada operacion y el stop sobre lo puesto (F4.4). Con el stop escrito sobre lo puesto, lo que se arriesga por operacion (parte puesta x stop) no depende del apalancamiento. Una estrategia apalancada es una **variante** de la misma estrategia a 1x, y es operable si cumple la regla de distancia a liquidacion y se reporta siempre al lado de la misma regla a 1x, con el mismo nivel de stop en precio. Regla de distancia: con apalancamiento el stop es obligatorio y no puede perder mas de 30% de lo puesto en la posicion (tope fijo); ademas, al armar la orden, la distancia del stop por tres no puede pasar de la distancia a la liquidacion. Sin apalancamiento el stop es opcional y no tiene tope. Derivar el apalancamiento del tamaño vuelve con el sizing por riesgo, cuando entren stops de distancia variable." | Decidido por Santi (2026-10-09, 2026-10-10; el tope de 30%, 2026-10-11; la forma unica del tamaño, 2026-10-12). Texto **a aprobar** |
| 1a | **F4.4** ("Sizing por riesgo: la posicion se calcula para que la distancia al stop represente un porcentaje fijo del equity del sleeve") sale de esta fase. En los entregables del bloque F4, `engine/risk.py` dice "Sizing por riesgo, stops, topes de exposicion" | F4.4: "**El tamaño se escribe de una sola forma:** que parte del capital de la estrategia va a cada operacion (lo puesto), el apalancamiento, y el stop como % de lo puesto. Ejemplo: capital 1.000; 10% por operacion = 100 puestos; 3x = posicion de 300; stop de 30% = pierde como mucho 30 = 3% del capital; en precio, -10%. **El riesgo por operacion es un dato que el motor calcula e informa** en cada resultado (parte puesta x stop, como % del capital de la estrategia; en una escalera, el presupuesto entero de la operacion por su stop). Con stops de porcentaje fijo esta forma y el sizing por riesgo son equivalentes (riesgo = parte puesta x stop). El sizing por riesgo (la posicion calculada desde la distancia al stop) vuelve como otra entrada del catalogo de tamaños cuando entren stops de distancia variable." Entregable: "`engine/risk.py`: tamaño, regla de distancia a liquidacion, topes de exposicion". Y en "Decisiones a tomar en el diseño" de la Fase 2, la de "como conviven el sizing por riesgo y la exposicion fija" queda cerrada con este texto | Decidido por Santi (2026-10-12). Texto **a aprobar** |
| 1b | FM.2, la unidad del stop ("sobre el precio o sobre el margen") | "Todo porcentaje de una estrategia se escribe sobre lo puesto en la posicion (el margen): stop loss, take profit, escalones de ganancia, nivel de activacion del trailing, caidas de la escalera a la baja y stop de la escalera. Sobre el precio se escriben solo las dos distancias con las que un stop sigue al precio: la del trailing y la del trinquete. A `L` veces, `s` sobre lo puesto es `s / L` sobre el precio; a 1x es lo mismo. Cada nivel se informa en las dos unidades. Un stop loss es el % de la plata puesta en esa operacion que se acepta perder por movimiento del precio; comisiones y slippage van aparte." | Decidido por Santi (2026-10-11 y 2026-10-12). Texto **a aprobar** |
| 2 | **F3.4 no contempla aportes** (FM.5) ni dice que es `capital_actual` con posiciones abiertas | F3.4: "La invariante se asierta despues de cada evento, no al final", con la formula de la invariante 3 de `CLAUDE.md` en su redaccion nueva (12.2). Los aportes son depositos, como el capital inicial | Sentido **aprobado** (Santi, 2026-10-09). Texto: el de 12.2, **a aprobar** |
| 3 | **Criterio "reproduce el exploratorio 1"** ("en las corridas del registro") no corre en CI: no hay `data/` fuera de la maquina de Santi | "En CI, sobre todas las celdas del pre-registro con velas sinteticas, specs neutrales y resolucion por vela base, misma lista de trades salvo las diferencias declaradas; y una vez, en la maquina de Santi, contra el registro real, con informe en `docs/research/`." | **Sin objecion** |
| 4 | **Restriccion 2 del bloque F4** ("los tests de comportamiento de `backtest/simple.py` siguen pasando, adaptados a la API nueva") choca con la restriccion 4 de la Fase 2 (`simple.py` no se borra y es la referencia) | "Los casos de comportamiento de `test_backtest.py` se **portan** al motor nuevo; los de `simple.py` quedan como estan." | **Sin objecion** |
| 5 | **F4.1** fija `TradingLoop(clock, venue, ledger, strategies)`; el loop necesita ademas el feed, el riesgo, el gestor de ordenes y **la pieza que compara el libro contra el venue** | "`TradingLoop(clock, venue, ledger, strategies)` como minimo. El feed, el riesgo, el gestor de ordenes y el conciliador (la comparacion del libro contra el venue despues de cada vela: tolerancia cero en backtest, con tolerancia contra Binance) entran por parametro, sin piezas concretas de un modo." | **Sin objecion** a la version anterior; la frase del conciliador: **a aprobar** |
| 6 | **F2.3** pone nocional minimo, cantidad minima y pasos en el modelo de costos "por venue" | "Son por instrumento y cambian con la fecha: viven en las specs del instrumento. El modelo de costos es por mercado, con excepcion por par." | **Sin objecion** (la excepcion por par es de D13, decidida) |
| 7 | **F3.2** lista "ejecucion parcial" como tipo de evento | "Una ejecucion parcial es un fill de una orden que todavia no quedo llena, no un tipo aparte." | **Sin objecion** |
| 8 | **Restriccion nueva (D9)** | Pasa a ser una invariante de `CLAUDE.md` (12.2). En `FASES.md`, restriccion dura de la Fase 2: "Una moneda en una billetera tiene un solo dueño (invariante 11 de `CLAUDE.md`)." | **Aprobada** (el texto de la invariante) |
| 9 | **F4.11** en backtest | "En backtest las parciales salen de un modelo de participacion: una orden no llena mas que el 10% del volumen de los 60 minutos anteriores a la vela donde llena. No es evidencia de la vela." | Numeros decididos por Santi (2026-10-11). Texto **a aprobar** |
| 10 | **FM.1** no tiene las reacciones nuevas | "FM.1 Salidas como catalogo (F4.13), combinables: stop; señal del arbol; take profit con cuatro reacciones (vende; piso fijo: el stop sube al take profit y sigue esperando la señal; piso por escalones: el primer escalon lleva el stop a la entrada y despues va un escalon atras, y el ultimo no vende; piso que sigue al precio: trailing nativo en reposo, que no se combina con la venta en el nivel); y señal con ganancia → stop debajo del cierre, que sube mientras la señal siga prendida. Los pisos se mueven al cierre de la vela base. 'Lo primero que llegue' es combinarlas. Cada una con su espejo en corto." | Decidido por Santi (2026-10-10, confirmado el 2026-10-11). Texto **a aprobar** |
| 11 | **F4.7** dice "simuladas contra el rango de la vela" | "Stop loss y take profit como ordenes en reposo: reales en el exchange en vivo; en backtest, resueltas con velas de 1 minuto (o con la vela base en los instrumentos que la corrida nombra), recorriendo cada vela en cuatro puntos, primero el extremo adverso a la posicion. El stop gana el empate dentro de la misma vela de resolucion." | Decidido por Santi (2026-10-10). Texto **a aprobar** |
| 12 | **Nombres y forma de la escalera** (F4.5, F6.9, y "Decisiones a tomar" donde diga DCA) | F4.5: "Con **escalera a la baja** (agrandar una posicion en perdida para acercar el punto de equilibrio), la posicion es la escalera completa, con el capital reservado desde la orden inicial y un stop mas alla del ultimo escalon. Se configura como los bots de DCA de Binance: caida hasta el primer escalon y su multiplicador, cantidad maxima de escalones (tope duro), orden inicial, orden de escalon y multiplicador del tamaño. Las ordenes son **pesos relativos dentro de una operacion**: la operacion entera recibe su parte del capital de la estrategia (F4.4) y se reparte por esos pesos. Las caidas se **suman** desde el precio de la orden inicial y se escriben sobre lo puesto (en precio, divididas por el apalancamiento). El stop de la escalera es un stop loss como cualquier otro: % de lo puesto en la operacion completa, con el tope de 30% si hay apalancamiento, y siempre presente. Si no queda mas alla del ultimo escalon, la config se rechaza. Los escalones pendientes se cancelan cuando la posicion se cierra." F6.9: "Comparacion de `entry: single` contra la escalera sobre los mismos datos...". Y una linea de glosario: "**Compra periodica**: aportar periodicamente y mantener, para diluir el momento de entrada (FM.5 mas una cartera, FM.4). No es la escalera." | Nombres **aprobados** (Santi, 2026-10-09); la forma, decidida (2026-10-11 y 2026-10-12). Texto **a aprobar** |
| 13 | **Tabla "Que entra de cada fase"**, fila del bloque F3 | Sumar a "Entra ahora": "la comparacion exacta del libro contra el venue simulado despues de cada vela, como pieza inyectada (el enganche de F3.8)". En "Se difiere": "F3.8 con tolerancia contra el exchange, F3.9 y F3.10". Y en los entregables de la Fase 5, `ledger/reconcile.py` pasa a "se extiende" | Decidido por Santi (2026-10-09). Texto **a aprobar** |
| 14 | **F3.2**, lista de eventos | Sin cambio de fondo; nota: "el cargo de una liquidacion se lleva aparte de las comisiones". | **A aprobar** (LA-V11) |
| 15 | **"Decisiones a tomar en el diseño"** de la Fase 2 y de la Fase 5 | Marcar cerrada la politica de cuantizacion (DM1, opcion `Decimal` con `quantize`); en la Fase 5 queda solo la representacion persistida | Decidido por Santi (2026-10-09). Texto **a aprobar** |
| 16 | **FM.4**, el rebalanceo | "El rebalanceo primero vende. La compra se manda en la siguiente vela disponible, con la caja real que dejo la venta: no hace falta que sea inmediata. Si la compra no entra se reintenta en la vela siguiente, con tope de reintentos; agotado el tope, el rebalanceo queda incompleto y anotado hasta la proxima fecha del calendario. La cartera es la unica dueña de ese reintento." | Decidido por Santi (2026-10-11 y 2026-10-12). Texto **a aprobar** |
| 16a | **Criterio de aceptacion de la Fase 2**: "La cartera de pesos fijos 50/50 da lo mismo que `research/benchmarks.rebalanced_portfolio`, salvo cuantizacion" ya no se cumple como esta escrito: el motor compra una vela despues de vender (fila 16) y el benchmark rebalancea de un solo golpe | "La cartera de pesos fijos 50/50 da lo mismo que `research/benchmarks.rebalanced_portfolio`, salvo cuantizacion **y el desfase declarado del rebalanceo** (el motor vende en una apertura y compra en la siguiente). Se comprueba de dos formas, sin tolerancia elegida a ojo: con la vela del desfase plana, los dos coinciden dentro de la tolerancia que sale del costo (`c^2 x rotacion / (1 - 2c)^2` por rebalanceo, mas el redondeo); con la vela del desfase en movimiento, la diferencia es la de la caja de la compra sin invertir esa vela (monto de la compra por el retorno del activo comprado), calculada con los numeros de la corrida." | Consecuencia de la decision de Santi del 2026-10-12. Texto **a aprobar** |
| 16b | **Bloque F4**, el loop | Sumar a las restricciones duras: "El tick tiene una sola pasada: un pedido de novedades al venue, una decision y un envio. Lo que reacciona a un fill o a un rechazo lo hace en el tick siguiente." | Decidido por Santi (2026-10-12). Texto **a aprobar** |
| 17 | **F2.1** y la restriccion 3 de la Fase 2, la interfaz del venue | Sumar: "Un venue no decide: una operacion que no termina bien vuelve como un resultado con su motivo. Reemplazar una lista de proteccion informa uno de tres resultados (reemplazada; rechazada con la vieja intacta; rechazada con la vieja perdida). Una posicion que queda sin proteccion la saca a mercado el motor, en el tick siguiente, con codigo compartido por backtest y vivo, no el adaptador." | Decidido por Santi (2026-10-11, DR-B1; "en el tick siguiente", 2026-10-12). Texto **a aprobar** |
| 18 | **Fase 2, restricciones**: el tamaño | Sumar: "Ninguna estrategia corre con un tamaño que nadie escribio: lo declara la estrategia o lo declara la corrida." | Decidido por Santi (2026-10-11). Texto **a aprobar** |
| 19 | **Fase 5**, "Decisiones a tomar en el diseño" | Sumar como heredado de la Fase 2: "como se evita que Binance use caja de un sleeve para otro (en backtest lo impide el venue simulado)" y "como se persiste lo que guarda el gestor de ordenes". | **A aprobar** (D35, 5.6) |

Requerimientos de `FASES.md` que no se pueden cumplir como estan escritos: los
de las filas 1 a 7 (con la 1a), 9, 11 y 16a.

### 12.2 `CLAUDE.md`

**Invariante 3, redaccion nueva.** Santi aprobo el sentido el 2026-10-09 y, el
2026-10-11, que la formula sume los cargos de liquidacion y que lleve la
clausula de vivo (LA-V18). **La redaccion final la aprueba el.** Propuesta:

> 3. **La invariante contable es exacta.** Lo que se puso (capital inicial mas
>    aportes, menos retiros), mas lo ganado o perdido en operaciones cerradas,
>    menos comisiones, menos cargos de liquidacion, menos funding, es igual a
>    lo que el libro dice que hay; exacto, despues de cada movimiento:
>    `aportes_netos + PnL_realizado - comisiones - cargos_de_liquidacion - funding == capital_del_libro`.
>    Ademas, el saldo de cada moneda coincide con el del exchange: exacto
>    contra el venue simulado, dentro de una tolerancia declarada contra
>    Binance. En backtest no hay ajustes: si aparece uno, es un error. En
>    vivo, todo ajuste referencia un hallazgo de conciliacion; la suma de sus
>    valores absolutos por activo no puede pasar la tolerancia declarada, y
>    pasarla es HALT.
>    Se asierta, no se comenta. Nada de `max(0, ...)` que la esconda.

Una precision para que Santi decida si va al texto o queda en el diseño:
`capital_del_libro` es la caja mas lo pagado por lo que se tiene en spot, no
el valor de mercado (4.2).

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

**Invariante 6, una frase mas** (**a aprobar**; DR-B1, decidido por Santi el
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
  en su forma nueva (12.3); y, en el resumen de la Fase 2, que el tamaño se
  escribe de una sola forma y el sizing por riesgo queda para cuando haya
  stops de distancia variable (12.1, filas 1 y 1a).
- Seccion 7: sumar "No correr una estrategia con un tamaño que nadie
  escribio" (D36).
- Secciones 0, 2 y 4: lo que existe, la estructura y los tests nuevos.

### 12.3 `ROADMAP.md`

**A aprobar** (el sentido de todo esta decidido; el texto no):

- **Seccion de sizing, el parrafo "Sizing por riesgo"** ("la posicion se
  calcula para que la distancia hasta el stop represente un porcentaje fijo
  del equity del sleeve. Con 1% de riesgo y un stop a 5%, la posicion es 20%
  del sleeve. Se adapta solo a la volatilidad del instrumento.") → "**El
  tamaño se escribe de una sola forma:** que parte del capital de la
  estrategia va a cada operacion (lo puesto), el apalancamiento, y el stop
  como % de lo puesto. Ejemplo: capital 1.000; 10% por operacion = 100
  puestos; 3x = posicion de 300; stop de 30% = pierde como mucho 30 = 3% del
  capital; en precio, -10%. **El riesgo por operacion (parte puesta x stop)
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
  mas alla del ultimo escalon.** Se configura como los bots de DCA de Binance.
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
  obligatorio y no puede perder mas de 30% de lo puesto en la posicion, con
  cualquier apalancamiento. El tope es fijo.** Por debajo de el, el % es
  configurable por estrategia. Sin apalancamiento no hay tope y el stop es
  opcional (salvo en la escalera, que siempre lo lleva): una estrategia que
  aguanta una caida de 40% es una estrategia a 1x. Detras, al armar cada
  orden, el motor verifica la regla de siempre con la formula exacta de la
  liquidacion: la distancia del stop, por tres, no puede pasar de la distancia
  a la liquidacion. La regla vale al entrar: el funding que la posicion paga
  la erosiona con el tiempo, y cada resultado lo cuenta."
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

### 12.4 Lo que queda para Santi

Lo que **de verdad** sigue abierto despues de las decisiones del 2026-10-12,
mas sus tareas manuales. Las preguntas S1 a S10 y P1 a P8 de las versiones
anteriores quedaron todas cerradas: P1, P2, P4 y P5 las contesto Santi; P3
desaparecio con el sizing por riesgo; P6 y P8 no eran preguntas para el y
quedaron como decisiones de este diseño, con su motivo (seccion 3, `config/`;
D14 y D4.2). El detalle esta en 13.7.

| # | Que | Opciones | Se asume | Recomendacion | Donde |
|---|---|---|---|---|---|
| A1 | **Aprobar los textos "a aprobar"** de 12.1 a 12.3: la invariante 3; F4.4 y F4.8 (el tamaño de una sola forma, el riesgo informado, el sizing por riesgo para mas adelante); el criterio de aceptacion de la cartera 50/50 con el desfase; la escalera; las unidades; el rebalanceo; el tick de una sola pasada; y los de las versiones anteriores que siguen sin aprobar | — | Los textos como estan | — | 12 |
| A2 | `[SANTI]` **Escalera a medio llenar** (nuevo de esta pasada). Con el stop medido sobre la operacion completa, en los estados intermedios la liquidacion queda a 2,2 a 2,8 veces la distancia del stop, no a 3 (3,3 con la escalera llena). Este diseño agrega una condicion que nadie pidio: que en ningun estado intermedio la liquidacion quede **antes** que el stop; si no, la entrada se saltea | (a) Como esta: se acepta menos de 3 veces a medio llenar y se exige que la liquidacion nunca quede antes que el stop. (b) Sin esa condicion: solo la escalera llena. (c) Exigir tambien 3 veces a medio llenar: es volver a la verificacion por prefijo, y rechaza la tabla de D37 con cualquier apalancamiento | (a) | (a). En la tabla de D37 la condicion sobra; solo frena escaleras extremas, y solo importaria si los escalones no llenan. Que lo mire el `ledger-auditor` | D37 |
| Tarea 1 | Bajar las fotos de `exchangeInfo` (spot y USD-M) | — | Paso 31 | | DM2 |
| Tarea 2 | Transcribir los tramos de margen de los cinco perpetuos desde el archivo de freqtrade, con fuente y fecha | — | Paso 31; el primer tramo ya esta en D8 | | DM2 |
| Tarea 3 | Cortar del store el recorte del peor caso del PSAR lento | Con el procedimiento de la Fase 1 | Paso 9 | | D30 |
| Tarea 4 | Autorizar la instalacion de `quantstats` en un entorno aparte y descartable | — | Paso 11 | | D31 |
| Tarea 5 | Correr la reproduccion contra el registro real | — | Paso 30 | | 6.3 |
| Tarea 6 | Confirmar la fecha y el valor previo del cambio de nocional minimo del perpetuo BTCUSDT | — | Paso 31 | | DM2 |

---

## 13. Trazabilidad

### 13.1 Requisitos de `FASES.md`

| Req. | Seccion del diseño | Paso | Tests principales |
|---|---|---|---|
| FM.1 | `engine/exits.py` (3), D18, D28, 4.6 | 19 | `test_exit_catalog_cases`, `test_exit_catalog_is_polymorphic`, `test_trailing_cases` |
| FM.2 | DM4, D8, D27, D28, `venue/margin.py` | 5, 18, 19, 20, 28 | `test_liquidation_price_cases`, `test_stop_rule_cap_and_exact_formula`, `test_margin_pct_to_price`, `test_units_example_of_santi`, `test_liquidation_loses_isolated_margin`, `test_unlevered_twin_keeps_the_price_levels` |
| FM.3 | D9, D4.4, `RiskManager` | 20, 22 | `test_strategies_ordering_is_deterministic`, `test_crypto_block_cap`, `test_one_owner_per_coin_and_wallet` |
| FM.4 | DM3, D34, `engine/portfolio.py`, `risk.rebalance_targets`, 4.6, 5.3 | 10, 20, 25 | `test_target_weights_stages`, `test_fixed_50_50_matches_rebalanced_portfolio`, `test_rebalance_lag_costs_exactly_the_idle_cash`, `test_rebalance_sells_first_then_buys_on_the_next_bar`, `test_rebalance_buy_retry_is_one_per_bar_up_to_the_cap` |
| FM.5 | D15, `CashSchedule`, `engine/cash.py`, 5.4 | 2, 13, 14, 22, 26 | `test_unit_value_ignores_contributions`, `test_deposit_is_valued_before_it_is_applied`, `test_cash_schedule_lands_on_base_bar_closes`, `test_units_live_in_the_journal` |
| FM.6 | `CostModel.pays_funding`, D11, validadores de spot | 6, 8, 14 | `test_spot_rejects_short_and_leverage`, `test_spot_never_pays_funding`, `test_synthetic_perp_requires_declared_no_funding` |
| FM.7 | DM1, D16, D21, `domain/money.py` | 1, todos | `test_float_raises_inside_money_context`, `test_no_float_in_money_paths`, `test_dm1_rounding_table_row_by_row`, `test_inexact_raises_outside_the_helpers` |
| FM.8 | D15, D22, `engine/segments.py`, valor cuota por vela | 21, 22, 26 | `test_segments_partition`, `test_regime_labels_truncation_invariant` |
| FM.9 | D5, `research/holdout.py`, escaneo del sello | 1, 7, 27 | `test_holdout_seal.py` adaptado, `test_sealed_exact_loaders_respect_the_cutoff` |
| FM.10 | D7 (descenso perezoso), D23, 8.2 | 15, 29 | `test_engine_speed_budget`, `test_parallel_runs_are_identical`, `test_lazy_descent_equals_minute_by_minute`, `bench.py` |
| F2.1 | `venue/base.py`, D29, D33 | 12, 14 | `test_venue_implements_the_whole_interface`, `test_order_list_shape_is_validated`, `test_interface_carries_no_simulator_vocabulary` |
| F2.2 (en la firma) | D17 | 12, 14 | `test_duplicate_client_order_id_is_rejected`, `test_client_and_list_ids_are_deterministic_and_distinct` |
| F2.3 | `venue/cost.py` + `InstrumentSpec` (correccion 6), D13 | 5, 6 | `test_commission_asset_spot_received_and_perp_quote`, `test_cost_override_by_pair`, `test_cost_scenarios_carry_the_account_table` |
| F2.4 | D5, `money.from_scaled`, `ExactBars` | 1, 2, 7, 13 | `test_from_scaled_is_exact`, `test_exact_bars_match_float_frames_bitwise` |
| F2.5 | DM1, `quantize_*` | 1, 5 | `test_quantized_sell_never_exceeds_balance`, `test_dm1_rounding_table_row_by_row`, `test_real_spec_book_requires_tick_times_step_in_quote_precision` |
| F2.6 | `validate_order`, `validate_order_list`, `validate_run`, `RiskManager`, D29 | 5, 12, 15, 20, 21b | `test_validate_order_rejects_before_sending`, `test_stop_that_would_trigger_immediately_is_rejected`, `test_second_resting_sell_outside_a_list_is_rejected`, `test_validate_run_rejects_before_the_first_tick` |
| F2.7 | `parse_exchange_info`, eventos tipados del venue | 5, 12 | `test_parse_exchange_info_fails_loud` |
| F3.1 | `MemoryJournal`, `append_batch`, politica de ajustes | 3, 4 | `test_journal_has_no_mutation_api`, `test_append_batch_is_atomic`, `test_adjustment_is_an_error_in_backtest` |
| F3.2 | `ledger/events.py` (correcciones 7 y 14) | 3 | `test_invariants_hold_after_every_event` |
| F3.3 | `Book` como proyeccion, `Ledger.replay` | 4 | `test_replay_equals_incremental`, `test_restart_mid_run_gives_the_same_result` |
| F3.4 | `Ledger.append`, I1 a I6 (correccion 2) | 4 | `test_invariants_hold_after_every_event`, `test_cash_oracle_from_events`, el chequeo comun |
| F3.5 | DM1, `AssetBook`, I6d | 1, 4 | `test_dm1_rounding_table_row_by_row`, `test_every_amount_is_a_multiple_of_its_precision` |
| F3.6 | D11, `Commission`, D26 (cambio a) | 4, 6, 14, 21b | `test_commission_asset_spot_received_and_perp_quote`, `test_third_asset_commission_entry`, `test_translate_copies_the_venue_money` |
| F3.7 | D12, `FundingPayment`, D7, D8 | 4, 14, 18 | `test_funding_sign_convention`, `test_funding_phase_rules`, `test_paid_funding_comes_out_of_the_isolated_margin`, `test_funding_over_the_margin_uses_the_pocket_then_liquidates` |
| F3.8 (el enganche; la tolerancia es de la Fase 5) | D26 (cambio b), `ledger/reconcile.py`, `TradingLoop` | 4, 22 | `test_exact_reconciler_reports_every_divergence`, `test_inverted_funding_sign_is_caught` |
| F3.11 | `Fill` + `Commission` | 3 | `test_fiscal_fields_present_on_every_fill` |
| F3.12 | Generador de 6.1 (`helpers_ledger`) | 4 | `test_invariants_hold_after_every_event`, `test_replay_equals_incremental` |
| F4.1 | `engine/loop.py` (correccion 5) | 22 | `test_loop_has_no_mode_branches` |
| F4.2 | D6, `MarketView`, D30 | 13, 22, 23 | `test_journal_is_truncation_invariant`, `test_incremental_feed_matches_batch` |
| F4.3 | `OPEN_FILL`, D7 | 14, 22 | `test_market_order_fills_at_next_open`, `test_tick_is_a_single_pass` |
| F4.4 (**corregido, 12.1 fila 1a**: una sola forma de escribir el tamaño; el riesgo por operacion, informado; el sizing por riesgo, fuera de esta fase) | DM4, `FixedFraction`, `SizeDecision.risk_of_capital`, `RunResult.risk_per_trade`, `RoundTrip.risk_of_capital`, seccion 9 | 8, 20, 21 | `test_fixed_fraction_sizes_from_the_strategy_capital`, `test_risk_per_trade_is_reported`, `test_sizer_reserves_the_entry_commission`, `test_sizing_has_a_single_form` |
| F4.5 | D37, `LadderEntry`, `linked_entries` | 15, 19, 20 | `test_ladder_table_of_santi`, `test_ladder_stop_must_be_beyond_the_last_rung`, `test_ladder_reserves_the_whole_ladder_and_carries_its_stop`, `test_ladder_intermediate_states_keep_liquidation_beyond_the_stop`, `test_entry_filled_inside_the_bar_cannot_take_profit_in_it`, `test_linked_entries_are_cancelled_when_the_position_goes_flat` |
| F4.6 | `ExposureCap` | 20 | `test_crypto_block_cap` |
| F4.7 | D7 (cuatro puntos, resolucion), D29 (listas), proteccion adjunta (correccion 11) | 15 | `test_stop_wins_tie_with_take_profit`, `test_bar_path_is_adverse_first`, `test_attached_protection_covers_the_entry_candle`, `test_order_list_cancels_the_other_leg` |
| F4.8 (**corregido, 12.1 fila 1**: el apalancamiento lo escribe la estrategia; se conserva la regla de distancia) | DM4, D8, D27, D29, `margin.check_stop` | 5, 20, 21b, 22, 28 | `test_liquidation_distance_blocks_entry`, `test_stop_rule_cap_and_exact_formula`, `test_validate_run_rejects_before_the_first_tick`, `test_loop_sets_leverage_once_before_the_first_tick`, `test_risk_per_trade_is_reported` (el riesgo no cambia con el apalancamiento) |
| F4.9 | `SimulatedVenue` con `CostBook` y funding en su timestamp | 14 | `test_funding_phase_rules` |
| F4.10 | D4.1 | 15 | `test_optimistic_and_pessimistic_differ`, `test_pessimistic_limit_needs_penetration` |
| F4.11 | D4.2, `OrderManager` (correccion 9) | 17, 20, 22 | `test_market_order_fills_up_to_the_cap_and_the_rest_expires`, `test_order_manager_emits_complements`, `test_partial_fill_and_complement_change_average_price`, `test_exit_complements_until_flat`, `test_participation_window_only_looks_back` |
| F4.12 | Valor cuota por vela, `book.mark` | 21, 22 | `test_metrics_reuse_backtest_metrics`, `test_metrics_match_quantstats_reference` |
| F4.13 | Catalogos de `axes`, `exits` (`EXIT_RULES`), `risk` (`SIZERS`), `portfolio` (`CALENDARS`, `FIRING_POLICIES`), `FILL_MODELS`, `FUNDING_PRICINGS`, `STRATEGY_KINDS` | 15, 19, 20, 21b, 25 | `test_exit_catalog_is_polymorphic`, `test_every_catalog_entry_is_in_the_lookahead_guard`, `test_schema_literals_match_catalogs` |
| Restriccion FM 1 (las del bloque F4) | `engine/loop.py`, `engine/backtest.py`, `engine/validate.py`, `engine/build.py` | 21b, 22 | `test_loop_has_no_mode_branches`, `test_composition_only_builds`, `design-reviewer` |
| Restriccion FM 2 (ningun `float` en dinero) | DM1, `FloatOperation`, `Inexact` | 1 | `test_float_raises_inside_money_context`, `test_no_float_in_money_paths`, `test_float_equality_leaves_a_flag_that_fails_the_run` |
| Restriccion FM 3 (interfaces definitivas) | `venue/base.py` (D29, D33), `ledger/journal.py`, `Ledger`, `Reconciler` | 3, 4, 12 | `design-reviewer`; `test_venue_implements_the_whole_interface`, `test_interface_carries_no_simulator_vocabulary`, `test_unprotected_exit_through_the_loop` |
| Restriccion FM 4 (`simple.py`, `position.py`, `metrics.py` no se borran) | 3, "Codigo existente que se toca" | — | Los tests existentes siguen sin cambios, salvo una linea de `tests/test_backtest.py` (6.5) |
| Criterio: reproduce el exploratorio 1 | 6.3 (correccion 3), `resolution: {default: base_bar}` | 24, 27, 30 | `test_engine_reproduces_seed_trades`, informe del paso 30 |
| Criterio: invariante despues de cada evento | F3.4 | 4, 22 | El chequeo comun (`run_checked`) |
| Criterio: fill optimista y pesimista | D4.1 | 15 | `test_optimistic_and_pessimistic_differ` |
| Criterio: 50/50 = `rebalanced_portfolio` (**corregido, 12.1 fila 16a**: con el desfase declarado de una vela) | 6.4, D34 | 25 | `test_fixed_50_50_matches_rebalanced_portfolio`, `test_rebalance_lag_costs_exactly_the_idle_cash` |
| Criterio: guard de look-ahead | D6, 6.1 | 23, 25 | `test_journal_is_truncation_invariant`, `test_every_catalog_entry_is_in_the_lookahead_guard` |
| Criterio: tiempo de corrida | 8.2 | 29 | `test_engine_speed_budget` |
| Criterio del bloque F4: mismo arbol en backtest y simulador de vivo | D6, D30 | 23, 25 | `test_incremental_feed_matches_batch`, `test_short_warmup_is_caught_by_the_live_window` |
| Criterio del bloque F4: smoke de punta a punta | — | 22 | `test_smoke_strategy_runs_end_to_end` |
| Deuda de `CLAUDE.md` seccion 5: warmup del PSAR lento | D30, `rules/_psar.py` | 9 | `test_psar_warmup_is_sufficient_by_acceleration`, `test_psar_unmeasured_acceleration_is_rejected` |
| Referencia externa de las metricas (`REPOS_EXTERNOS.md`) | D31 | 11, 21 | `test_metrics_match_quantstats_reference` |

### 13.2 Reporte v0.1 del `ledger-auditor`

| Hallazgo | Donde quedo | Paso | Test |
|---|---|---|---|
| REDISEÑO, cambio a (eventos con el flujo) | D26; `VenueFill`, `Fill`, `flows` pura (seccion 3) | 3, 4, 12 | `test_flows_is_a_pure_function_of_the_event`, `test_venue_money_is_computed_once`, `test_translate_copies_the_venue_money` |
| Cambio b (libro contra venue en cada vela) | D26; `ledger/reconcile.py`; `TradingLoop`; 5.2 paso 8 | 4, 22 | **LA-T1**: chequeo comun, `test_inverted_funding_sign_is_caught`, `test_exact_reconciler_reports_every_divergence` |
| Cambio c (invariantes con contenido propio) | 4.2, I6 | 4 | **LA-T2**, **LA-T4**, **LA-T5**, `test_usdm_realized_must_match_the_notional` |
| Cambio d (precisiones al libro) | `domain/account.py`; `Ledger(journal, assets, ...)` | 1, 4 | `test_every_amount_is_a_multiple_of_its_precision`, `test_replay_equals_incremental` |
| Cambio e (ajustes acotados) y LA-B4 | D26; `AdjustmentPolicy`; 12.2 | 4, 22 | **LA-T6**: `test_adjustment_is_an_error_in_backtest`, `test_no_adjustment_is_ever_built`, chequeo comun |
| LA-B1 (spot por saldo neto, polvo, cierre con residuo) | 4.2 ("Que es la cantidad"), I4, `instruments.is_unsellable`, `translate.flat_after` | 4, 5, 20, 21b | `test_spot_qty_is_the_net_balance`, `test_dust_merges_into_the_next_position`, **LA-T4** |
| LA-B2 (costo base por el flujo, realizado de USD-M, `tick x step`) | DM1 (tabla), DM2, D24, 4.2 | 4, 5 | `test_neutral_specs_buy_closes_exactly`, `test_real_spec_book_requires_tick_times_step_in_quote_precision`, **LA-T8** |
| LA-B3 (funding del margen, I3 con margenes, sizer con comision) | D8, DM4, I3 | 4, 14, 18, 20 | **LA-T7** `test_venue_wallet_never_below_margins`, `test_book_rejects_cash_below_margins`, `test_paid_funding_comes_out_of_the_isolated_margin`, `test_sizer_reserves_the_entry_commission` |
| LA-B5: I2 por sleeve, sleeve en negativo | D10, I2, I3, I5 | 4 | `test_sleeves_partition_every_balance`, `test_sleeve_cannot_go_negative`, `test_pnl_identity_per_sleeve_and_total` |
| LA-B5: depositos y ajustes en activo no quote | `valued_quote` (seccion 3), 4.2 | 3, 4 | `test_deposit_in_non_quote_asset_needs_value_and_account_owner` |
| LA-B5: comision en un tercer activo | D11, 4.2 (asiento y ejemplo) | 4 | `test_third_asset_commission_entry`, generador de F3.12 |
| LA-B5: mas de una moneda quote | D13: una moneda de cuenta por corrida, validada | 8, 22 | `test_run_spec_shape_is_validated` |
| LA-B5, menores: margen liberado, comision cero, `order_qty` de una orden por monto | DM1 (`SPLIT`), `Commission` (cero valido), `order_qty: None` y `order_filled` | 3, 4, 6 | `test_split_parts_sum_exactly`, `test_commission_asset_spot_received_and_perp_quote` |
| LA-V1 (D19 con comision en quote; una sola formula; rebalanceo con salto) | DM4, D19, D34, 5.3 | 14, 20, 25 | **LA-T9**, `test_entry_fee_rate_in_quote`, `test_rebalance_sells_first_then_buys_on_the_next_bar` |
| LA-V2 (valuar antes de los aportes; tolerancia de las cuotas) | D7 (fase `CASH`), D15, 5.2 pasos 6 y 7 | 22, 26 | `test_deposit_is_valued_before_it_is_applied` |
| LA-V3 (`check_positions` en todos lados) | `check_all` en `Ledger.append` y en el chequeo comun | 4, 22 | **LA-T11** |
| LA-V4 (el trap no alcanza) | `domain/money.py` (tabla de agujeros) | 1, 4, 22 | **LA-T10**, `test_inexact_raises_outside_the_helpers`, `test_ledger_requires_the_money_context`, `test_no_float_in_money_paths` |
| LA-V5 (`CHARGE` y `CREDIT` con signo) | DM1, `quantize` | 1 | `test_dm1_rounding_table_row_by_row` |
| LA-V6 (una convencion de signo para el funding) | D12: `wallet_flow` y `funding_paid` | 3, 12, 14 | `test_funding_sign_convention` |
| LA-V7 (alta atomica) | `Journal.append_batch`, `Ledger.append_batch` | 3, 4 | `test_append_batch_is_atomic` |
| LA-V8 (ruina) | D32 | 22 | `test_ruin_ends_the_run` |
| LA-V9 (columna del corto) | D8 (tabla) | 5 | `test_liquidation_price_cases`, `test_stop_rule_cap_and_exact_formula` |
| LA-V10 (funding dentro de la vela de salida) | D7: la resolucion de 1 minuto lo disuelve; declarado para la vela base | 14, 15 | `test_funding_phase_rules` |
| LA-V11 (resto del margen fuera de las comisiones) | D8, `liquidation_fees`, `RoundTrip.liquidation_fee` | 4, 18, 21 | `test_liquidation_fee_is_not_a_commission` |
| LA-V12 (volumen `int64`) | D5 | 7 | `test_exact_volume_overflow_raises` |
| "Un solo fill que cruza cero se rechaza: declararlo" | `ledger/events.py` (notas), seccion 9 | 3, 4 | `test_rejected_event_leaves_journal_and_book_unchanged` |
| Los once tests (LA-T1 a LA-T11) | 6.1 y el chequeo comun | 1, 4, 14, 18, 22 | LA-T1 `test_inverted_funding_sign_is_caught` y chequeo comun; LA-T2 `test_flat_implies_zero_cost_and_margin`, `test_split_parts_sum_exactly`; LA-T3 `test_cash_oracle_from_events` (corregido por LA-B7); LA-T4 `test_unit_cost_moves_only_as_each_entry_allows` (corregido por LA-B8); LA-T5 `test_every_amount_is_a_multiple_of_its_precision`; LA-T6 `test_no_adjustment_is_ever_built`; LA-T7 `test_venue_wallet_never_below_margins` (al nivel del venue); LA-T8 `test_venue_round_trip_at_the_same_price_never_adds_quote` (al nivel del venue); LA-T9 `test_quote_amount_buy_never_lacks_balance`; LA-T10 `test_float_equality_leaves_a_flag_that_fails_the_run`; LA-T11 `check_positions` en el chequeo comun |
| NO TOCAR (v0.1) | D26 (ultimo parrafo): sin cambios | — | — |

### 13.3 Reporte v0.2 del `ledger-auditor`

| Hallazgo | Donde quedo | Paso | Test |
|---|---|---|---|
| **LA-B6a** (el funding pagado supera el margen que queda) | D8 ("Cuando el funding pagado supera el margen"): margen a cero, excedente de la caja libre del sleeve, y si no alcanza liquidacion. Decision de Santi; aproximacion y `[VERIFICAR]`. D35 (bolsillos). Asiento `wallet_flow <= margin_delta <= 0` (4.2). Comentario de `VenueLiquidation.realized_pnl` corregido: puede ser positivo | 4, 14, 18 | `test_funding_over_the_margin_uses_the_pocket_then_liquidates`, `test_funding_over_the_margin_entry`, `test_liquidation_loses_exactly_the_remaining_margin` |
| **LA-B6b** (una salida a mercado llena en una apertura que ya salto la liquidacion) | D8 ("Una salida a mercado nunca pierde mas que el margen"), D7 (fase `OPEN_FILL` y regla 1), D20; ningun fill mas alla de la liquidacion | 18 | `test_liquidation_goes_before_market_fills_at_the_open` |
| **LA-T12** | 6.1, `tests/test_venue_properties.py`, y por el loop | 18, 22 | `test_venue_never_loses_more_than_the_isolated_margin`, `test_random_market_never_breaks_the_book` |
| **LA-B7**: D26.b decia "no es tautologico" | D26.b reescrito ("Que verifica y que no"); 8.1; 8.3 punto 5 | — | — |
| LA-B7: LA-T3 en dos niveles | 6.1: sobre la caja, en el libro; y LA-T13 | 4, 22 | `test_cash_oracle_from_events` |
| **LA-T13** (el test recalcula desde `qty` y `price`) | El chequeo comun (`run_checked`), seccion 6 | 22 | El chequeo comun; `test_miscalculated_venue_money_is_caught` |
| LA-B7: LA-T7 y LA-T8 al nivel del venue | 6.1, grupo "venue simulado: propiedades"; 6.2 | 18 | `test_venue_wallet_never_below_margins`, `test_venue_round_trip_at_the_same_price_never_adds_quote` |
| LA-B7: los cuatro chequeos baratos en el libro | 4.2 ("Cotas sobre lo que informa el venue") | 4 | `test_book_bounds_on_what_the_venue_reports` |
| LA-B7: "atribucion" en 8.1 | 8.1 corregido; D35 y la comparacion por bolsillo en `run_checked` | 14, 22 | El chequeo comun |
| **LA-B8** (definir `k`; rango local en vez de acumulado; LA-T4 hereda) | 4.2, I6c: un chequeo local por evento, en aritmetica exacta; `k` es una unidad por asiento. Elegida la opcion "chequeo por evento" de las dos que ofrecio el auditor | 4 | `test_unit_cost_moves_only_as_each_entry_allows`, `test_unit_cost_step_accepts_the_neutral_specs_example` |
| Matiz i (I6b de spot es I2 restringida al viaje) | 4.2, I6b; D26.c | 4 | — |
| Matiz ii (la regla de valuacion es parte del formato del diario; versionarla en la Fase 5) | D11, `VALUATION_RULES_VERSION` en `ledger/events.py`, 4.1 | 3 | — |
| Matiz iii (la comparacion es parcialmente tautologica) | LA-B7, arriba | | |
| LA-V13 (`flat_after` circular entre tres contratos) | `instruments.is_unsellable`, `translate.flat_after` y `fill_role` puras; `OrderManager.is_flat` usa la misma | 5, 20, 21b | `test_is_unsellable_cases`, `test_fill_role_uses_the_single_flat_function` |
| LA-V14 (la regla de distancia vale solo al entrar; el funding la erosiona) | D8 (tabla y contadores), D27 | 18 | `test_counters_of_the_eroded_stop_rule` |
| LA-V15 (el chequeo previo del descenso usa la liquidacion de antes del funding de esa vela) | D7 (descenso perezoso) | 15, 18 | `test_lazy_descent_equals_minute_by_minute`, con funding y posicion apalancada en el generador |
| LA-V16 (`account.wallets` cruzado con los sleeves deja caja ociosa) | D10: las billeteras son de cada sleeve, y el `RunSpec` rechaza un sleeve con plata donde no opera | 8, 13 | `test_run_spec_shape_is_validated`, `test_split_cash_has_one_order` |
| LA-V17 (tercer activo: lo que faltaba) | D11 (lista), 4.2 (asiento de la compra a nombre de la cuenta, rechazos). Vender y retirar una tenencia: sin asiento, `LedgerError`, Fase 6 (seccion 9). Se corrige el alcance de "la Fase 5 no toca el libro" | 4 | `test_third_asset_commission_entry`, `test_account_purchase_goes_to_holdings` |
| LA-V18 (invariante 3: cargos de liquidacion y clausula de vivo; el asiento de un ajuste admitido) | 12.2 (texto nuevo, a aprobar); D26.e; seccion 9 | 32 | — |
| LA-V19: direccion de los pisos | DM1, fila 9: la regla se define por el lado de la posicion | 1 | `test_dm1_rounding_table_row_by_row` |
| LA-V19: mapeo fila de DM1 a `Rule`; un test por fila | DM1 (ultima columna); `Rule` con `LEVEL_ADVERSE`, `LEVEL_FAVORABLE` y `FILL_WORSE` | 1 | `test_dm1_rounding_table_row_by_row` |
| LA-V19: lo que no atrapa ni el contexto ni el escaneo; archivos fuera del escaneo; `//` | `domain/money.py` (tabla de agujeros y "El escaneo") | 1 | `test_no_float_in_money_paths` |
| LA-V19: falta `to_scaled`; el contexto anidado pierde banderas; el producto intermedio | `domain/money.py` | 1 | `test_to_scaled_is_exact_or_raises`, `test_helpers_require_decimal_inputs`, `test_float_equality_leaves_a_flag_that_fails_the_run`, `test_inexact_raises_outside_the_helpers` |
| LA-V20 (sumar `entry_notional` a `PositionFoot`; corregir las dos frases) | `domain/account.py`, `ledger/reconcile.py`, D26.b, 8.1 | 1, 4 | `test_exact_reconciler_reports_every_divergence` |
| LA-V21 (D8, detalles) | D8: 40.160,7; el cargo es "el resto del margen"; `liquidation_price` recibe el nocional de entrada; specs neutrales; la tabla "donde se aplica" dice cuando se corta la corrida y cuando se saltea la entrada | 5 | `test_liquidation_price_cases`, `test_stop_rule_cap_and_exact_formula` |
| LA-V22 (cuotas: no salen del diario; redondeo del retiro; ruina en el primer tick y retiro total) | D15, D32, `Deposit.units` y `Withdrawal.units`, `Book.units`, DM1 fila 14 | 3, 4, 22 | `test_units_live_in_the_journal`, `test_ruin_ends_the_run`, `test_deposit_is_valued_before_it_is_applied` |
| LA-V23 (aporte fuera de un cierre de vela base) | D15, `engine/cash.py` | 13 | `test_cash_schedule_lands_on_base_bar_closes` |
| LA-V24 (tope de participacion: el minuto del propio fill) | D4.2, `ParticipationCap`, seccion 10 punto 7 | 17 | `test_participation_window_only_looks_back` |
| LA-V25 (el rollback reconstruye el `Tally`; `qty` sin signo contra I4; orden del reparto) | `Ledger.append_batch`; `PositionView.qty` e I4; D10 y `engine/cash.py` | 4, 13 | `test_append_batch_is_atomic`, `test_position_qty_is_unsigned_and_matches_the_fills`, `test_split_cash_has_one_order` |
| NO TOCAR (v0.2) | Respetado: estructura de D26, asientos que el recorrido marco "cierra", direcciones de DM1, formula y tabla de D8, DM4, D19, D12, D15, D10, D32, I3 con el margen negativo prohibido (D26, anteultimo parrafo). A la tabla de D8 se le agrego una columna y se renombraron dos; sus numeros no cambiaron. En la tercera pasada DM4 perdio el sizer por riesgo: la formula de tamaño que el auditor verifico (`nocional = P / (1/L + c)`) no cambio | — | — |

### 13.4 Reporte v0.1 del `design-reviewer`

| Hallazgo | Donde quedo | Paso | Test |
|---|---|---|---|
| **DR-B1** (el camino de error de la proteccion, delegado al adaptador) | D33 (decision de Santi), D29, `ReplaceOutcome` y `ReplaceAck` en `venue/base.py`, `engine/orders.py`, 5.5, seccion 9. La reaccion sigue en el motor; desde la tercera pasada sale en el tick siguiente al hecho, por el mismo camino que `floor_miss` (que es lo que pedia el hallazgo) | 12, 13, 20, 22 | `test_unprotected_position_exits_at_market`, `test_unprotected_exit_through_the_loop`, `test_exit_state_advances_only_on_confirmation`, `test_simulated_venue_never_fails_on_purpose` |
| **DR-B2** (`OneMinuteResolution` cae a la vela base cuando falta la serie de 1 minuto; "sin volumen no hay tope") | D7 ("se escribe, no se infiere"), D4.2, `RunSpec.venue.resolution` y `participation.no_volume` (4.6), `validate_run` | 8, 17, 21b | `test_validate_run_rejects_before_the_first_tick`, `test_resolution_series_is_the_one_the_tape_gives` |
| DR-V1 (validacion de la corrida en `backtest.py`, repartida en tres lugares) | `engine/validate.py`; `config/run.py` valida solo la config; DM4 ("Donde se valida cada cosa") | 8, 21b | `test_validate_run_rejects_before_the_first_tick`, `test_run_spec_shape_is_validated`, `test_composition_only_builds` |
| DR-V2 (el simulador de vivo, una tercera implementacion) | D6, D30, `engine.feed.live_window`, `IncrementalFeed` re-resampleando | 13, 23 | `test_live_window_uses_closed_bars`, `test_incremental_feed_resamples_the_truncated_minutes` |
| DR-V3 (`refresh` se llamaba tarde) | D6, 5.2 paso 2, `MarketFeed.view` | 13, 22 | `test_view_refuses_the_future`, `test_refresh_is_the_first_thing_in_the_tick` |
| DR-V4 (vocabulario del simulador en la interfaz: `Phase`, `OrderState.request` y `tag`, `reference_price` y `after_gap`, dos canales de apalancamiento, `transfer`) | D29 ("Lo que la interfaz no lleva"), `venue/base.py`, `SimFillDetail`, `OrderTag` en `engine/records.py`, seccion 9. Del apalancamiento queda un solo canal, `set_leverage`, y un flujo que lo llama: el loop, una vez, antes del primer tick (5.1; el hallazgo decia que ningun flujo lo llamaba) | 12, 13, 14, 22 | `test_interface_carries_no_simulator_vocabulary`, `test_set_leverage_applies_to_later_opening_fills`, `test_loop_sets_leverage_once_before_the_first_tick`, `test_loop_has_no_mode_branches` |
| DR-V5 (`MarketFeed` con `fine` y `funding` abstractos) | `MarketTape` en `domain/series.py`; `MarketFeed` sin ellos | 2, 13 | `test_decision_code_cannot_reach_raw_bars` |
| DR-V6 (`BarResolution`, un catalogo cuya segunda entrada es el respaldo de la primera) | D7; el catalogo desaparece; `MarketTape.resolution`; `validate_trailing` unica | 5, 15 | `test_validate_trailing_is_the_single_rule`, `test_resolution_series_is_the_one_the_tape_gives` |
| DR-V7 (`PctUnit` viaja en tiempo de corrida) | D28; `exits.margin_pct_to_price`, una vez, en `build_strategy`; `PctUnit` desaparece | 19, 21b | `test_margin_pct_to_price`, `test_exit_pieces_receive_price_fractions` |
| DR-V8 (`TargetWeight` y `CatastrophicStop` no caben en la firma de su ABC) | DM4 (las carteras no pasan por un sizer; `rebalance_targets` en `risk.py`); D37 (el nivel viaja en el `EntryIntent`) | 19, 20 | `test_ladder_reserves_the_whole_ladder_and_carries_its_stop`, `test_schema_literals_match_catalogs` |
| DR-V9 (`InstrumentRef` e `InstrumentId`; `Market` dos veces) | `InstrumentId` en `domain/types.py`; `Fill` con `base` y `quote`; `Market` de `config` definido a partir del de `domain`, con `tradfi_perp` rechazado en `validate_run`. **Parcial**: no queda un solo `Literal`, porque un test existente parametriza `tradfi_perp` en el schema | 1, 3, 8, 21b | `test_flows_is_a_pure_function_of_the_event`, `test_validate_run_rejects_before_the_first_tick` |
| DR-V10 (el reintento de la compra de rebalanceo tiene dos dueños; sin tope) | D34 (decision de Santi): la cartera es la unica dueña, con tope, un reintento por vela; un solo manejador de resultados en el `OrderManager` | 20, 25 | `test_rebalance_buy_retry_is_one_per_bar_up_to_the_cap`, `test_unprotected_position_exits_at_market` |
| DR-V11 ("un stop dispararia al instante", escrito dos veces) | `venue.base.would_trigger_immediately`; D18, regla 4 | 12, 19 | `test_would_trigger_immediately_is_strict_and_mirrored` |
| DR-V12 (alias `dca` → `ladder`) | Sacado (autorizado por Santi). Seccion 3, `config/`; 6.5 | 8 | `test_entry_text_is_only_single` |
| DR-V13 (trabajo por corrida que es por carga) | `InstrumentData.__post_init__`; `run(spec, data, *, specs, costs)` y `load_venue_config`; 8.2 | 13, 22 | `test_base_bar_is_the_aggregate_of_its_minutes` |
| DR-V14 (menores) | Sizers por `strategy_id`; `max_complements` en el `OrderManager`; el colchon de entrada bajo `risk`; `FUNDING_PRICINGS`, `CALENDARS`, `FIRING_POLICIES`; la regla de los catalogos y su test de inventario; una sola forma de pesos y un calendario con parametro; `SignalExit` y `SignalRatchet`; `build_cash_schedule` en `engine/cash.py` | 8, 13, 19, 20, 25 | `test_schema_literals_match_catalogs` |
| DR-C1 (`Intent` vivia en `strategies.py`, que se crea despues de quien lo usa) | `engine/intents.py`, paso 19 | 19 | — |
| DR-C2 (`PreparedSignals` sin definir; canal a `t + 1`) | `engine/feed.py` (`PreparedSignals`, `MarketFeed.attach`); D6; las reglas de peso leen por la vista | 13, 21b, 25 | `test_prepared_signals_are_only_read_through_the_view` |
| DR-C3 (donde vive `MarketTape`) | `domain/series.py`, paso 2 | 2 | — |
| DR-C4 (`LoopOutcome` sin campos; de donde salen el motivo y los precios de referencia) | `engine/records.py` (`LoopOutcome`, `FillNote`, `OrderTag`), paso 13; `build_result` | 13, 21, 22 | `test_build_result_needs_only_the_loop_outcome` |
| DR-C5 (falta una accion en `ExitAction` para recolocar el take profit de la escalera) | `MoveFavorable`; D18, reaccion A; motivo `tp_miss` | 19 | `test_exit_catalog_cases` |
| DR-C6 (el paso 23 probaba una cartera que nace en el 25) | 7.1 y 7.2: el paso 25 suma la cartera al guard y tiene `tests/test_engine_lookahead.py` en su lista | 23, 25 | `test_every_catalog_entry_is_in_the_lookahead_guard` |
| DR-C7 (la cartera necesitaba tocar `risk.py`, `orders.py` y `loop.py`) | 7.2 (nota): resuelto antes, en los pasos 20 y 21b: las dos etapas en `risk.py`, `DecisionContext.deposits`. **`loop.py` ya no tiene nada que tocar**: la parte del hallazgo sobre el loop dejo de aplicar cuando se saco la segunda ronda del tick (13.7); el rebalanceo en dos velas es estado de la cartera | 20, 21b | `test_target_weights_stages` |
| DR-C8 (tests de complementos en el frente equivocado) | 6.1 y 7.2: partidos entre los pasos 17, 20 y 22 | 17, 20, 22 | `test_market_order_fills_up_to_the_cap_and_the_rest_expires`, `test_order_manager_emits_complements`, `test_partial_fill_and_complement_change_average_price` |
| DR-C9 (`engine/orders.py` sin archivo de test) | `tests/test_engine_orders.py` | 20 | — |
| DR-C10 (`test_run_spec_validates_data_and_caps` en el paso 8) | Partido: `test_run_spec_shape_is_validated` (paso 8) y `test_validate_run_rejects_before_the_first_tick` (paso 21b) | 8, 21b | — |
| DR-C11 ("`resolve()` no cambia" contra `buy` y `sell` opcionales) | Seccion 3, `config/`: `resolve()` cambia en dos lineas | 8 | `test_resolve_handles_a_short_only_strategy` |
| DR-C12 (`fill_role` y `is_flat`) | Igual que LA-V13 | 5, 20, 21b | `test_fill_role_uses_the_single_flat_function` |
| DR-C13 (`domain` no importa nada, contra `from_scaled_frame(frame, timeframe)`) | `from_scaled_frame(frame, duration_ms)`; seccion 3 (intro) | 2 | `test_domain_imports_nothing_from_the_project` |
| DR-C14 (la regla del tercio "en dos lugares" y una tercera con un nocional hipotetico) | D8 ("Donde se aplica y con que nocional"): dos lugares, y la condicion de 1x solo en `venue/margin.py` | 5, 20, 21b | `test_stop_rule_has_a_single_home`, `test_stop_rule_does_not_apply_at_1x` |
| DR-C15 (`is_last` significaba dos cosas) | `VenueFill.order_filled` y `Fill.order_filled`; `Tick.is_last` queda | 3, 12 | — |
| DR-C16 (dos archivos de test fuera de la lista de la seccion 6) | Seccion 6, lista de archivos | — | — |
| DR-C17 (ciclo probable dentro de `engine`; el grafo interno no estaba escrito) | Seccion 3 (tabla "Dentro de `engine`"); `engine/build.py` | 21b, 22 | `test_engine_import_graph` |
| Mitigacion de la integracion tardia (transcripcion fija) | Seccion 6 ("La transcripcion de proteccion"), 7.3 | 13, 15, 20 | `test_protection_transcript_is_well_formed`, `test_simulated_venue_emits_the_protection_transcript`, `test_order_manager_consumes_the_protection_transcript` |
| "Otras que conviene que vea": el respaldo de resolucion | DR-B2 | | |
| "Otras": `sizing` por defecto `fixed_fraction` con `fraction: 1` | D36 (decision de Santi) | 8, 21b | `test_default_sizing_is_explicit` |
| "Otras": `liquidate_at_end` por tipo de estrategia; complementos 3 y sin tope | D14, D4.2: quedan como decisiones de este diseño, con su motivo escrito ahi (no son preguntas para Santi, 13.7) | — | — |
| Opinion: `floor_miss` tambien en C | D18 (confirmado por Santi, con el ejemplo) | 19 | `test_exit_catalog_cases` |
| Opinion: comision en BNB, el nombre `cuenta` reservado | `domain.account.ACCOUNT_SLEEVE`; el `RunSpec` rechaza un sleeve de usuario con ese nombre | 1, 8 | `test_run_spec_shape_is_validated` |
| Opinion: la regla del tercio no se aplica a 1x, como una sola condicion en `margin.py` | `margin.stop_rule_applies` | 5 | `test_stop_rule_has_a_single_home` |
| Opinion: la reproduccion real con `fraction: 0.5` no compara equity en ninguna pasada | 6.3: se compara el retorno neto por trade | 27, 30 | — |
| Opinion: `Tick.is_last`, con la condicion de que `WallClock` nunca lo emita | D14, `engine/clock.py` | 13 | — |
| NO TOCAR (v0.1 del `design-reviewer`) | Respetado: `venue/margin.py` compartido, `engine/translate.py`, `Reconciler` y `AdjustmentPolicy` inyectados, `AssetBook`, `domain/types.py` y `domain/account.py`, `twin.py` y `run_pair`, decision al cierre de la vela base, dos escalas y descenso perezoso, `FillModel` y `FundingPricing` como catalogos, `match` sobre las uniones cerradas, `Side`, `risk` heredado derivado a `exits`, `Tick.is_last`, la lista limitada a dos patas | — | — |

### 13.5 Decisiones de Santi del 2026-10-09 y 2026-10-10

| Decision | Donde quedo | Paso | Test |
|---|---|---|---|
| DM1: `Decimal` con `quantize` | DM1 | 1 | `test_dm1_rounding_table_row_by_row` |
| El libro anota lo que informa el exchange; comparacion con tolerancia cero; cero ajustes | D26, 4.2, 5.2 | 3, 4, 22 | 13.2 |
| Un sleeve no le presta a otro | D10, I3, D35 | 4, 14 | `test_sleeve_cannot_go_negative` |
| Invariante 3, redaccion nueva | 12.2 | 32 | — |
| D13: tabla real, excepcion por par, escenarios, moneda de cuenta, BNB aproximado y fiel | D13, D11, 4.5 | 4, 6, 8 | `test_cost_scenarios_carry_the_account_table`, `test_cost_override_by_pair`, `test_third_asset_commission_entry`, `test_run_spec_shape_is_validated` |
| D18: reacciones A, B, C y D; regla de B; trinquete | D18, `engine/exits.py`, 4.6 | 16, 19 | `test_exit_catalog_cases`, `test_trailing_cases` |
| Ordenes en reposo con velas de 1 minuto; vela base como otra entrada | D7, D5 | 7, 13, 15 | `test_one_minute_resolution_decides_by_the_minute`, `test_lazy_descent_equals_minute_by_minute` |
| Recorrido en cuatro puntos, adverso primero | D7, `bar_path` | 15 | `test_bar_path_is_adverse_first`, `test_stop_wins_tie_with_take_profit` |
| Unidades en % de lo puesto | **Reemplazada** el 2026-10-11 (13.6): D28 | | |
| OCO en spot, trailing y mover una pata en la interfaz | D29, `venue/base.py` | 12, 15 | `test_order_list_*`, `test_spot_list_locks_the_balance_once`, `test_replace_order_list_is_atomic` |
| Tope de participacion con resolucion de 1 minuto | D4.2 | 17 | `test_participation_window_only_looks_back` |
| Variante apalancada operable, con gemela a 1x; el tercio fijo | D27, D8. El "tercio" como tope escrito, **reemplazado** por 30% el 2026-10-11 (13.6) | 20, 28 | `test_stop_rule_cap_and_exact_formula`, `test_unlevered_twin_keeps_the_price_levels` |
| Tramos de margen reales | D8, DM2, 4.5, 11 | 5, 31 | `test_liquidation_price_cases` |
| Agregar margen a una posicion abierta: sin diseñar | Seccion 9 | — | — |
| Aportes son depositos | D15, 12.1 fila 2 | 22, 26 | `test_deposit_is_valued_before_it_is_applied` |
| D9 como invariante nueva | D9, 12.2 | 8, 4, 32 | `test_one_owner_per_coin_and_wallet` |
| Nombres: compra periodica y escalera a la baja | `LadderEntry`, `entry: {kind: ladder}`, `engine/portfolio.py`, 12.1 fila 12, 12.3. El alias `dca` salio el 2026-10-11 | 8, 19, 32 | `test_entry_text_is_only_single` |
| Test del warmup del PSAR lento | D30 | 9, 23 | `test_psar_warmup_is_sufficient_by_acceleration` |
| `quantstats` como referencia de las metricas | D31 | 11, 21 | `test_metrics_match_quantstats_reference` |
| Comparacion con NautilusTrader | D25 | — | — |

### 13.6 Decisiones de Santi del 2026-10-11

| Decision | Donde quedo | Paso | Test |
|---|---|---|---|
| **Regla de unidades**: lo que se gana o se pierde, sobre lo puesto; las distancias, sobre el precio. Con el ejemplo de 1.000 USDT a 3x | D28 (sin el campo `exit_pct_of`); 4.6; DM1 fila 13; 12.1 fila 1b; 12.3. **Completada el 2026-10-12** (13.7): las caidas y el stop de la escalera pasaron a lo puesto, y sobre el precio quedan solo el trailing y el trinquete | 8, 19, 21b | `test_margin_pct_to_price`, `test_units_example_of_santi`, `test_exits_have_no_unit_field` |
| Cada nivel se informa en las dos unidades | `DecisionRecord.detail`, `RoundTrip.levels` (`LevelReport`) | 13, 21 | `test_units_example_of_santi`, `test_build_result_needs_only_the_loop_outcome` |
| Excepcion: con sizing por riesgo el stop se escribe sobre el precio (cierra S2) | **Ya no aplica**: el sizing por riesgo salio de esta fase el 2026-10-12 y con el la excepcion (13.7). D28 no tiene excepciones | — | — |
| La traduccion se hace una sola vez, al construir la estrategia (DR-V7) | D28, `exits.margin_pct_to_price`, `build_strategy` | 19, 21b | `test_exit_pieces_receive_price_fractions` |
| **Definicion de stop loss** | D8 ("Definicion de stop loss"); 12.1 fila 1b; 12.3 | — | `test_units_example_of_santi` |
| **Tope del stop: 30% de lo puesto**; la formula exacta detras; stop obligatorio con apalancamiento y configurable hasta el tope; grilla declarada antes | D8 (regla, tabla "donde se aplica"), D27, `venue/margin.py`, 12.1 fila 1, 12.3 | 5, 20, 21b | `test_stop_rule_cap_and_exact_formula`, `test_stop_rule_does_not_apply_at_1x`, `test_stop_rule_has_a_single_home`, `test_liquidation_distance_blocks_entry` |
| Reaccion C, confirmada como esta; A y D no se combinan | D18 | 19 | `test_exit_catalog_cases`, `test_two_resting_favorable_exits_are_rejected` |
| B y C al cierre de la vela base; el segundo reloj, fuera de alcance | D18, seccion 9 | — | — |
| S4: la vela abre pasada el take profit y despues toca el stop: llena el take profit | D7 (pierde la marca `[SANTI]`), 6.3 (R8) | 15 | `test_tp_gap_at_the_open_fills_before_a_later_stop` |
| S5: el trailing no esta disponible sin serie de 1 minuto | D7, D18, `validate_trailing`, seccion 9 | 5, 16, 21b | `test_validate_trailing_is_the_single_rule`, `test_trailing_is_rejected_on_a_base_bar_instrument_or_off_grid` |
| **Posicion sin proteccion** (DR-B1): la reaccion vive en el motor; tres resultados del reemplazo; venue envoltorio en los tests; en backtest no se dispara y no se simulan fallas | D33, D29, `venue/base.py`, `engine/orders.py`, 5.5, seccion 9. Desde el 2026-10-12 reacciona en el tick siguiente (13.7) | 12, 13, 20, 22 | `test_unprotected_position_exits_at_market`, `test_unprotected_exit_through_the_loop`, `test_simulated_venue_never_fails_on_purpose` |
| **Escalera a la baja con seis parametros**, como los bots de DCA de Binance (cierra S6); tope duro, capital reservado y stop obligatorio; el ejemplo de 10, 10 y 1,5 | D37, `LadderEntry`, 4.6, seccion 9 (montos fijos). **Corregida el 2026-10-12** (13.7) en cuatro cosas que esta fila decia: las ordenes son pesos y no proporciones del capital; las caidas y el stop van sobre lo puesto y no sobre el precio; las caidas se suman; y el tope de 30% ya no se verifica por prefijo | 8, 19, 20 | `test_ladder_table_of_santi`, `test_ladder_reserves_the_whole_ladder_and_carries_its_stop`, `test_ladder_spec_is_validated` |
| Alias `dca`: se saca; la linea de `tests/test_backtest.py` | Seccion 3, `config/`; 6.5 | 8 | `test_entry_text_is_only_single` |
| S7: slippage de 5 puntos basicos en los dos escenarios reales; el de PAXG, en el research | D13, 4.5 | 6 | `test_cost_scenarios_carry_the_account_table` |
| S8: "estandar" es la tasa de los pares comunes | D13 | 6 | — |
| S3: tope de participacion, 10% del volumen de los 60 minutos anteriores; definido contra la apertura del minuto del fill (LA-V24) | D4.2 | 17 | `test_participation_window_only_looks_back` |
| S9: PSAR con una aceleracion sin warmup medido, error al cargar | D30 | 9 | `test_psar_unmeasured_acceleration_is_rejected` |
| **El tamaño no puede ser un predeterminado silencioso** | D36: `sizing` opcional sin valor por defecto, `default_sizing` en la corrida, y si no esta ninguno la corrida no arranca | 8, 21b | `test_default_sizing_is_explicit`, `test_existing_yamls_resolve_unchanged` |
| **Rebalanceo: primero vender y despues comprar**, con la caja real, con tope de reintentos; dueño unico, la cartera | D34. **Corregido el 2026-10-12** (13.7): la compra sale en la vela siguiente, no en la misma apertura, y el criterio de 6.4 cambia | 20, 25 | `test_target_weights_stages`, `test_rebalance_sells_first_then_buys_on_the_next_bar`, `test_rebalance_buy_retry_is_one_per_bar_up_to_the_cap`, `test_fixed_50_50_matches_rebalanced_portfolio`, `test_rebalance_lag_costs_exactly_the_idle_cash` |
| **LA-B6a**: el excedente del funding sale de la caja libre del sleeve en esa billetera, y si no alcanza la posicion se liquida; aproximacion y `[VERIFICAR]` | D8, D35, 4.2, seccion 11 | 4, 14, 18 | `test_funding_over_the_margin_uses_the_pocket_then_liquidates` |
| LA-B6b: como pide el auditor | D8, D7 | 18 | `test_liquidation_goes_before_market_fills_at_the_open` |
| **Invariante 3**: suma los cargos de liquidacion y la clausula de vivo | 12.2 (texto a aprobar) | 32 | — |
| Apalancamiento (D27) confirmado; LA-V14 declarado y contado | D27, D8 | 18, 28 | `test_counters_of_the_eroded_stop_rule` |
| Uso previsto de los futuros (nota) | D27 | — | — |

### 13.7 Decisiones de Santi del 2026-10-11 (tarde) y del 2026-10-12

| Decision | Donde quedo | Paso | Test |
|---|---|---|---|
| **1. Rebalanceo sin inmediatez**: primero se vende; la compra, en la siguiente vela disponible, con la caja real; si no entra se reintenta en la vela siguiente, con tope; agotado, incompleto y anotado hasta la proxima fecha; dueño unico, la cartera (cierra P4) | D34, D4.4, `engine/portfolio.py`, `risk.plan` (las dos etapas), 5.3 | 20, 25 | `test_target_weights_stages`, `test_rebalance_sells_first_then_buys_on_the_next_bar`, `test_rebalance_buy_retry_is_one_per_bar_up_to_the_cap` |
| 1. Las vueltas de seguimiento del tick no se quieren: el tick vuelve a tener una sola pasada, y lo que reacciona a un fill o a un rechazo lo hace en el tick siguiente | D7 ("una sola pasada por tick"), 5.2, `engine/loop.py`, seccion 9. **Sale:** el segundo `poll` del tick, `Strategy.follow_up`, `DecisionContext.round`, `DecisionRecord.round`, `LoopSettings.max_follow_up_rounds`, el intento dentro de `leg` y en `TargetWeightsIntent`, el contador de vueltas y sus dos tests | 14, 21b, 22 | `test_tick_is_a_single_pass`, `test_poll_returns_everything_once_in_seq_order` |
| 1. La salida de una posicion sin proteccion tambien reacciona en el tick siguiente, y se declara | D33 (punto 3), 5.5, 8.1 | 20, 22 | `test_unprotected_exit_through_the_loop` |
| 1. La comparacion de 6.4 se adapta al desfase de una vela, sin tolerancia elegida a ojo | 6.4 (dos tests), D34, 12.1 fila 16a (texto a aprobar) | 25 | `test_fixed_50_50_matches_rebalanced_portfolio`, `test_rebalance_lag_costs_exactly_the_idle_cash` |
| **2. Escalera**: orden inicial, orden de escalon y multiplicador son pesos relativos dentro de una operacion; la operacion recibe el tamaño de siempre; una escalera puede llevar un tamaño mayor, por configuracion | D37 ("Tamaños"), DM4, D36, `LegPlan.weight`, `FixedFraction`, 4.6 | 8, 19, 20 | `test_ladder_table_of_santi`, `test_ladder_spec_is_validated` |
| 2. Distancias sumadas desde el precio de la orden inicial (cierra P5) | D37 ("Distancias"), `LadderEntry` | 19 | `test_ladder_table_of_santi` |
| 2. Las caidas, sobre lo puesto: en precio, divididas por el apalancamiento; valida a 1x, valida con cualquier apalancamiento | D37, D28, DM1 fila 13, `build_strategy` | 19, 21b | `test_ladder_table_of_santi`, `test_ladder_stop_must_be_beyond_the_last_rung` |
| 2. El stop de la escalera es un stop loss como cualquier otro: % de lo puesto en la operacion completa; tope de 30% sobre la operacion completa, no por prefijo; mas alla del ultimo escalon o la config se rechaza; siempre presente | D37 ("El stop de la escalera"), D8 (tabla "donde se aplica"), `EntryPlan.stop_level`, `EntryPlanError`, `validate_run` | 19, 20, 21b | `test_ladder_table_of_santi`, `test_ladder_stop_must_be_beyond_the_last_rung`, `test_validate_run_rejects_before_the_first_tick` |
| 2. La tabla de 1x, 2x, 3x y 5x | D37 (verificada con un prototipo; dos niveles caen en medio centavo y se escriben con tres decimales) | 19 | `test_ladder_table_of_santi` |
| 2. Seguridad de liquidacion en la escalera, y que pasa en los estados intermedios | D37 ("Seguridad de liquidacion" y la tabla de estados), 12.4 A2 (`[SANTI]`), 7.5 (marcado para el `ledger-auditor`) | 20 | `test_ladder_intermediate_states_keep_liquidation_beyond_the_stop` |
| 2. Sigue valiendo: tope duro, capital reservado desde la orden inicial, cancelar los escalones al cerrar, take profit sobre el precio medio | D37, D29 (`linked_entries`), D18 (reaccion A) | 15, 19, 20 | `test_ladder_reserves_the_whole_ladder_and_carries_its_stop`, `test_linked_entries_are_cancelled_when_the_position_goes_flat` |
| **3. Regla de unidades, definitiva**: sobre lo puesto, stop, take profit, escalones de ganancia, activacion del trailing, caidas y stop de la escalera; sobre el precio, solo la distancia del trailing y la del trinquete (cierra P2) | D28, 4.6, DM1 fila 13, 12.1 fila 1b, 12.3 | 8, 19, 21b | `test_units_example_of_santi`, `test_margin_pct_to_price`, `test_unlevered_twin_keeps_the_price_levels` |
| 3. Trailing: se activa en el nivel del take profit y desde ahi sigue al maximo, a su distancia en % del precio | D18 (reaccion D), D28 | 16, 19 | `test_trailing_cases`, `test_exit_catalog_cases` |
| **4. Tamaño: una sola forma** (parte del capital, apalancamiento, stop sobre lo puesto); el sizing por riesgo sale de esta fase (desaparece P3) | DM4, `SIZERS` con una entrada, `SizingSpec`, seccion 9. **Sale:** `RiskFraction`, sus dos campos, el apalancamiento derivado y `OrderPlan.leverage`, la excepcion de unidades de D28, el caso especial de la gemela en D27, el rechazo de escalera con ese sizer, el ejemplo de 4.6 y cuatro tests | 8, 20 | `test_sizing_has_a_single_form`, `test_fixed_fraction_sizes_from_the_strategy_capital` |
| 4. El motor informa en cada resultado cuanto se arriesga por operacion | DM4, `SizeDecision.risk_of_capital`, `DecisionRecord.detail`, `RoundTrip.risk_of_capital`, `RunResult.risk_per_trade` | 20, 21 | `test_risk_per_trade_is_reported` |
| 4. No se agrega un tope de riesgo por operacion | DM4, seccion 9, 8.1 | — | — |
| 4. Correccion de F4.4 y F4.8 y de la regla del roadmap; anotado en "Fuera de alcance" | 12.1 filas 1 y 1a, 12.3 (textos a aprobar); seccion 9 | 32 | — |
| **5. Stop** configurable por estrategia; con apalancamiento, obligatorio y hasta 30% (tope fijo), con la formula exacta detras; sin apalancamiento, opcional y sin tope, salvo en la escalera; el ejemplo de la caida de 40% | D8 ("Regla de distancia"), D18 (pieza `stop`), 12.3 | 5, 20, 21b | `test_stop_rule_cap_and_exact_formula`, `test_stop_rule_does_not_apply_at_1x` |
| **6.** P1: si, una liquidacion comun; se pierde la ganancia sin realizar; declarado y `[VERIFICAR]` | D8 (pierde la marca `[SANTI]`), seccion 11 | 18 | `test_funding_over_the_margin_uses_the_pocket_then_liquidates` |
| 6. P6 y P8 no son preguntas para Santi: quedan como decisiones del diseño, con su motivo | Seccion 3, `config/` (los arboles del corto se exigen en `validate_run`); D14 (`liquidate_at_end`); D4.2 (complementos) | — | — |
| 6. 12.4 queda solo con lo abierto | 12.4: los textos a aprobar, A2 y las tareas manuales | — | — |

**Hallazgos de los gates y decisiones anteriores que esta pasada toco.**
Ninguno se borro de sus tablas; quedaron anotados donde estaban (13.3, 13.4 y
13.6):

| Hallazgo o decision | Que pasa | Motivo |
|---|---|---|
| DR-C7, la parte del loop ("la cartera necesitaba tocar `loop.py`") | **Ya no aplica** | La version anterior lo habia resuelto dejando un metodo de seguimiento en toda estrategia y las rondas del loop listos antes de la cartera. Sin rondas, el loop no tiene nada propio de la cartera. Las partes de `risk.py` y `orders.py` siguen resueltas como estaban |
| Decision de Santi del 2026-10-11, "con sizing por riesgo el stop se escribe sobre el precio" (S2) | **Ya no aplica** | El sizer salio de la fase (13.6) |
| DR-V4, "ningun flujo llama a `set_leverage`" | Sigue resuelto, de otra forma | Lo llama el loop una vez, antes del primer tick; ya no va en el plan de cada tick, que existia por el apalancamiento derivado |
| DR-B1, la posicion sin proteccion | Sigue resuelto | La reaccion sigue en el motor y sale por el camino de `floor_miss`, como pedia el hallazgo; cambia que ya no sale en el mismo instante |
| DR-V10, el reintento de la compra de un rebalanceo | Sigue resuelto | Un solo dueño y con tope; ahora un reintento por vela |
| LA-V1, "el rebalanceo con salto" | Sigue resuelto | La compra se dimensiona con la caja real, ahora en la vela siguiente: sigue sin poder rechazarse por saldo |
| DM4, verificado por el `ledger-auditor` (NO TOCAR v0.2) | Respetado | Salio el sizer por riesgo; la formula de tamaño que el auditor verifico no cambio |

Invariantes de `CLAUDE.md` que este diseño obligaria a violar: **ninguna**. La
invariante 3 se propone reescribir para que diga lo que ya exigia, con
aportes y cargos de liquidacion, y lo que el rediseño le suma (el saldo
coincide con el del exchange; cero ajustes en backtest; los ajustes acotados
en vivo); se suma una invariante nueva (D9); y a la invariante 6 se le propone
una frase (un venue no decide).
