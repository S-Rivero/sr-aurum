# Fase 2 — Motor de backtest: diseño detallado

Estado: **diseño aprobado por Santi el 2026-10-14** ("Aprobado, que en el horario
programado empiecen a implementar"). La compra por caida (D38, paso 26b) y
los aportes dirigidos y movimientos entre sleeves (D39, paso 26c) se pueden
construir; A5 lo decidio Santi el mismo dia (D39). Fecha: 2026-10-14.

Generado a partir de `docs/FASES.md` (seccion "Fase 2 — Motor de backtest", mas
los bloques de requisitos F2, F3 y F4 que la Fase 2 toma) con
`docs/PLANTILLA_DISENO_FASE.md`. Se aprueba antes de escribir codigo. Si al
implementar aparece algo que este documento no previo, se actualiza el
documento, no se improvisa en el codigo.

Este documento describe el estado vigente y tiene que bastar solo: lo
implementa alguien sin acceso a la conversacion que lo produjo. Cada decision
no obvia lleva la alternativa descartada, y la seccion 10 lista los lugares
donde un implementador se puede equivocar sin que un test lo note. Dos
archivos lo acompañan:

- `docs/fases/FASE_2_HISTORIAL.md`: las pasadas, las notas del PM y la
  trazabilidad de cada reporte de los gates (`LA-` es el `ledger-auditor`,
  `DR-` el `design-reviewer`) y de cada decision de Santi.
- `docs/fases/FASE_2_CORRECCIONES_DOCS.md`: los textos propuestos para
  `FASES.md`, `CLAUDE.md` y `ROADMAP.md`, cada uno con su estado. Se aplican
  en el paso 32. El diseño ya asume la version corregida; donde cita "la
  correccion N" se refiere a ese archivo.

Convenciones:

- `FM.x`, `F2.x`, `F3.x`, `F4.x` refieren a `docs/FASES.md`. `M1` a `M8`
  refieren a la semantica del motor semilla (`backtest/simple.py`, docstring,
  y `docs/research/EXPLORATORIO_DISENO.md`, seccion 2). `C2` a `C6` son las
  estrategias de cartera de `docs/research/PROPUESTA_EXPLORATORIO_2.md`.
- Los hallazgos de los gates no se citan en la prosa; donde quedo cada uno
  esta en el historial. Un comentario dentro de un bloque de codigo puede
  nombrarlo.
- **[VERIFICAR]** marca un hecho externo que no se pudo comprobar desde el
  repo (el diseño se hizo sin leer `data/` y sin red). La seccion 11 los junta.
- **[SANTI]** marca una decision o un paso que depende de Santi. La seccion
  12 los junta.
- **Vela base** es la del timeframe base de la estrategia: el mas chico que
  usa (`pipeline/warmup.get_base_tf`). **Vela de resolucion** es la que usa el
  venue simulado para resolver ordenes en reposo: la de 1 minuto del store, o
  la vela base en los instrumentos que la corrida nombra uno por uno (D7). En
  `sr_aurum.data` "base" es la vela de 1m del store (`BASE_TF`); en este
  documento, fuera de la seccion de `data/`, "base" es siempre la de la
  estrategia.
- **Lo puesto en la posicion** es el margen: la plata propia que queda
  comprometida en esa operacion. A 1x es el nocional. **El presupuesto** de
  una orden (`P`, DM4) es lo puesto mas la comision de entrada. En una
  escalera, **lo puesto en la operacion completa** es el margen de la escalera
  llena. Las unidades de cada porcentaje estan en D28.
- **Capital de la estrategia** es el equity del sleeve de la estrategia al
  cierre de la vela donde decide. Es contra lo que se mide la parte que va a
  cada operacion (DM4).

Estado de partida: Fase 1 y exploratorio 1 cerrados, rama `fase_2-motor`,
suite verde con 2076 tests. Las mediciones de la seccion 8.2 y los numeros
calculados de este documento (tope del stop, funding que agota el margen,
tabla de la escalera y sus estados intermedios, rebalanceo desfasado una vela)
salen de prototipos sobre datos sinteticos, fuera del repo.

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
   por año y por regimen. Y la compra escalonada por caida desde un maximo:
   cada dia, semana o mes, un monto que crece con la caida (D38), con su
   reserva alimentada por aportes dirigidos a un sleeve o por plata movida
   desde otro (D39).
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
pueden dejar al implementador (D5 a D39). Las decisiones del bloque F3 que no
son la cuantizacion (tolerancia de reconciliacion contra Binance, que hace el
halt, cada cuanto se materializa una foto) son de la Fase 5: aca el libro vive
en memoria, se compara contra el venue simulado con tolerancia cero (D26) y se
reproyecta en milisegundos (seccion 9).

### DM1. Politica de cuantizacion (F2.5, F3.5, FM.7)

**Decidida por Santi: `Decimal` con `quantize`, por activo y por
instrumento.** Cierra la decision abierta de `CLAUDE.md`, seccion 10. Queda
abierta solo la representacion persistida (texto decimal o entero en unidades
minimas en SQLite), que es de la Fase 5 y es sin perdida en los dos sentidos
porque todo valor ya esta cuantizado. La precision es **por activo** para los
saldos y **por instrumento** para cantidad y precio de una orden, con la
direccion de redondeo declarada por operacion. Se lee igual que lo que
devuelve Binance (`"0.00100000"`), los pasos de `exchangeInfo` entran sin
conversion, y el contexto de `decimal` **atrapa `FloatOperation`**: un `float`
que se cuela en una cuenta de dinero levanta excepcion en vez de redondear en
silencio. Cuesta velocidad (5,6 veces `float` contra 1,8 de los enteros, sobre
100.000 operaciones de libro), pero un loop entero de 44.000 velas con libro
`Decimal` tarda 50 ms (8.2).

| Alternativa descartada | Por que no |
|---|---|
| Enteros en unidades minimas por activo | `cantidad x precio` mezcla dos escalas y hay que reescalar con redondeo a mano en cada producto: es reimplementar `Decimal` con mas superficie para bugs. Un entero suelto no dice en que escala esta |
| `float` o `float` redondeado | No cierra la invariante exacta (invariante 2) |
| `Decimal` sin cuantizar | Binance cuantiza cada cantidad, comision y saldo; el libro divergiria de lo que la Fase 5 reconcilia |

Todos los contratos de este documento usan el alias `Amount` (`= Decimal`) y
las funciones de `domain/money.py`, nunca operadores de `decimal` directos
sobre importes ajenos ni `round()`, `//` o `.quantize()` fuera de ese modulo
(lo verifica un escaneo, seccion 6).

Tabla de redondeo (la implementa `domain/money.py`; cada llamador nombra la
regla, nunca el modo de `decimal`). Ninguna combinacion crea dinero a favor de
la cuenta, tampoco con specs neutrales en USD-M largo y corto. La ultima
columna es la regla con nombre de `domain/money.py`; hay **un test por fila**,
no por regla (`test_dm1_rounding_table_row_by_row`).

| # | Operacion | Redondeo | Por que | `Rule` y argumentos |
|---|---|---|---|---|
| 1 | Cantidad de una orden, compra o venta | Hacia abajo, al `stepSize` del instrumento | Nunca mas de lo pedido ni del saldo (F2.5: redondear hacia arriba una venta puede intentar vender mas de lo que hay) | `QTY`, paso `step_size` |
| 2 | Monto en quote de una compra spot por monto (`quoteOrderQty`, D19) | Hacia abajo, a la precision del activo quote | Nunca gastar mas de lo disponible | `CREDIT`, precision del quote |
| 3 | **Monto en quote de un fill** (`quote_qty` = `cantidad x precio`), en spot y en USD-M | Exacto si entra en la precision del quote; si no (solo con specs neutrales, D24), **una compra hacia arriba y una venta hacia abajo** | Conservador. Lo calcula **el venue, una sola vez**, y viaja en el fill: nadie vuelve a multiplicar cantidad por precio para mover un saldo (D26) | Compra `CHARGE`, venta `CREDIT`, precision del quote |
| 4 | Comision | Hacia arriba, a la precision del activo de la comision **[VERIFICAR]** como redondea Binance | Un cargo nunca se subestima | `CHARGE`, precision del activo |
| 5 | Funding pagado / cobrado | Pagado hacia arriba, cobrado hacia abajo | Conservador | Pagado `CHARGE`, cobrado `CREDIT` |
| 6 | Margen inicial de un fill que abre o aumenta (`quote_qty / L`) | Hacia arriba, a la precision del quote | El margen bloqueado nunca se subestima | `ratio(..., CHARGE)` |
| 7 | Margen liberado en una reduccion parcial; costo base o nocional de entrada asignado en una venta o reduccion parcial | Mitad al par (`HALF_EVEN`) a la precision del quote; **el resto queda en la posicion y el cierre total se lleva todo lo que queda** | La suma de las partes es exacta: la invariante no depende del modo | `split(...)` (`SPLIT`) |
| 8 | PnL realizado de USD-M | **Sin redondeo propio**: es `s_pos x (quote_qty del fill que reduce - nocional de entrada asignado)`, dos montos ya cuantizados | El redondeo ya esta en `quote_qty` | — |
| 9 | Nivel de un stop, de un piso (reacciones B y C, trinquete, D18), del stop de la escalera (D37) y del disparo de un trailing | **Hacia el lado adverso a la posicion**: hacia abajo en un largo, hacia arriba en un corto, al `tickSize` | Para un stop debajo de la entrada es "mas lejos de la entrada" (la perdida planificada nunca se subestima); para un piso sobre la entrada es "mas cerca" (la ganancia asegurada nunca se sobreestima). La regla se define por el lado de la posicion, no por la entrada | `LEVEL_ADVERSE`, `sign` = lado de la posicion |
| 10 | Nivel de take profit, de un escalon de la reaccion C y de activacion de un trailing | Hacia el lado favorable a la posicion (hacia arriba en un largo), al `tickSize` | La ganancia nunca se sobreestima: el nivel que hay que tocar queda un poco mas lejos | `LEVEL_FAVORABLE`, `sign` = lado de la posicion |
| 11 | Precio de liquidacion | Hacia el lado favorable a la posicion (hacia arriba en un largo), al `tickSize` | La liquidacion nunca se subestima: dispara un tick antes. Mientras la liquidacion este del lado adverso de la entrada, es "hacia la entrada" | `LEVEL_FAVORABLE`, `sign` = lado de la posicion |
| 12 | Precio de fill de mercado con slippage, y de un stop o trailing empeorado (D4.1) | **Contra la orden**: una compra hacia arriba, una venta hacia abajo, al `tickSize` | Conservador. Se define por el lado de la **orden**, no de la posicion: `LEVEL_ADVERSE` con el signo de una compra redondearia hacia abajo | `FILL_WORSE`, `sign` = lado de la orden |
| 13 | Un % sobre lo puesto traducido a precio (`pct / L`, D28) | A 1e-8: hacia abajo para un stop (el de la lista de salidas y el de la escalera); hacia arriba para todo lo demas (take profit, escalones de ganancia, activacion del trailing y la primera caida de la escalera) | A 1e-8 el stop no pierde mas de lo escrito; la fila 9 lo puede correr hasta un tick mas lejos, y por eso el tope se mide sobre el % escrito y la perdida realizada se tolera hasta 31% (D8). El take profit nunca queda mas cerca; un escalon de la escalera nunca queda mas cerca | `ratio(pct, L, 1e-8, CREDIT)` para un stop; `ratio(pct, L, 1e-8, CHARGE)` para lo demas |
| 14 | Cuotas emitidas por un aporte, y cuotas rescatadas por un retiro (D15) | Emitidas hacia abajo y rescatadas hacia arriba, a 1e-18 | Ni un aporte ni un retiro bajan el valor cuota | Emitidas `CREDIT`, rescatadas `CHARGE` |
| 15 | Nivel de un escalon de entrada de la escalera a la baja (D37) | Hacia el lado adverso a la posicion que abriria (una compra, mas abajo), al `tickSize` | El escalon nunca queda mas cerca de lo declarado | `LEVEL_ADVERSE`, `sign` = lado de la escalera |

`CHARGE`, `CREDIT` y `QTY` reciben **magnitudes no negativas** y rechazan lo
demas: con signo, "hacia arriba" depende de si se usa `ROUND_UP` o
`ROUND_CEILING` (-0,894000001 da -0,89400001 o -0,89400000). El signo lo pone
el llamador despues de redondear la magnitud. `CHARGE` es "una magnitud hacia
arriba" y `CREDIT` "una magnitud hacia abajo": por eso sirven tambien para las
filas 13 y 14, que no son cargos ni cobros.

### DM2. De donde salen las specs de cada instrumento (F2.3, F2.5)

**Una tabla versionada con fechas, sembrada desde una foto de
`exchangeInfo`.**

| Alternativa descartada | Por que no |
|---|---|
| `exchangeInfo` publico de hoy, consultado en cada corrida | Mete red en el motor y una corrida de hoy no se reproduce mañana |
| `exchangeInfo` de hoy congelado, sin fechas | El nocional minimo del perpetuo BTCUSDT paso a 100 USDT en noviembre de 2023 (`ROADMAP.md`, seccion 2): aplicar el de hoy a 2020 rechaza ordenes que entonces entraban |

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
  es el unico que alcanza una cuenta de 1.000 a 3.000 USDT, esta en D8. **Los
  tramos del pasado no se conocen:** rigen hacia atras los de hoy y cada
  resultado lo declara, como con las specs.
- **Validacion al cargar un `SpecBook` real:** para cada instrumento,
  `tick_size x step_size` tiene que ser multiplo de la precision del activo
  quote. Con eso "el monto en quote de un fill es exacto" queda asertado en
  vez de supuesto. Si una spec real no lo cumple, la carga falla y se decide
  que hacer; no se redondea en silencio. (El `SpecBook` neutral de D24 no lo
  cumple a proposito, y por eso existe la fila 3 de DM1.)
- **Limites del trailing** (D18): paso, minimo y maximo de la distancia, por
  instrumento. En USD-M, `callbackRate` de 0,1% a 10% en pasos de 0,1%
  **[VERIFICAR]** el paso; en spot, el filtro `TRAILING_DELTA` de
  `exchangeInfo`, en puntos basicos **[VERIFICAR]** sus limites con la foto.

### DM3. Como se expresa una estrategia de cartera en la config YAML (FM.4)

**Union discriminada por `kind`: `signal` (el `StrategySpec` de hoy,
extendido), `portfolio` (modelo nuevo) y `drawdown_buy` (la compra escalonada
por caida, D38)**, cada modelo con `extra="forbid"`. Un
YAML sin `kind` es `signal`: los YAML y el pre-registro existentes no cambian.

| Alternativa descartada | Por que no |
|---|---|
| Un solo `StrategySpec` con campos opcionales de pesos | Dos formas en un modelo: el validador se llena de `if kind == ...`, y un campo de señales olvidado en una cartera se ignora en silencio |
| Codigo Python por cartera | No es config auditable (`CLAUDE.md`, seccion 2) |

Las condiciones de una cartera (el filtro de la media de 200 de C6, los
disparadores de la reserva) se escriben **con el arbol de reglas existente**
(`RuleNode`), no con un mini-lenguaje nuevo: heredan validacion, warmup,
alineacion MTF y el guard de truncamiento. La caida desde el maximo de N dias
no existe como regla: se agrega un indicador (`drawdown_from_high`, paso 10,
con el procedimiento de `registrar-indicador`).

**Decidido por Santi: una cartera opera solo en spot** ("cartera es tener un
activo mucho tiempo, con rebalanceo; en ese caso es solo spot"). Tambien lo
pide la mecanica: el rebalanceo compra por monto con la caja real (D34), y eso
solo existe en spot. Lo cierra el schema: `PortfolioSpec.market` es
`Literal["spot"]`, y una cartera con `market: usdm_perp` no carga. Ejemplos en
la seccion 4.5.

| Alternativa descartada | Por que no |
|---|---|
| Rechazar la cartera de USD-M en `validate_run` | Es un dato de la config sola: se rechaza al cargar, donde vive el resto de lo que la config dice (seccion 3, `config/`) |

### DM4. Como conviven el sizing por riesgo (F4.4) y la exposicion fija del exploratorio 1

**Decidido por Santi: no conviven en esta fase.** El tamaño de una estrategia
de señales se escribe **de una sola forma**, y el sizing por riesgo sale de la
Fase 2. La forma unica son tres numeros:

| Que | Donde se escribe |
|---|---|
| Que parte del capital de la estrategia va a cada operacion (el presupuesto `P`) | `sizing: {kind: fixed_fraction, fraction: ...}` |
| El apalancamiento | `leverage` de la estrategia (1 en spot) |
| El stop, como % de lo puesto | `exits`, pieza `stop` (`pct`); en una escalera, `entry.stop_pct` (D37) |

Ejemplo de Santi: capital de la estrategia 1.000; 10% por operacion = 100;
3x = posicion de 300; stop de 30% = 30 de perdida por el movimiento del precio
hasta el stop = 3% del capital; en precio, -10%. Con comisiones y slippage se
pierde algo mas (≈30,5 a 3x y ≈31,8 a 10x con la tabla con BNB y la salida
pesimista), y con un salto en la apertura, mas. Con la comision de entrada
reservada (0,05%), la posicion es de 299,55 y no de 300 (formula de abajo).

**Una sola formula de tamaño, que reserva la comision de entrada.** Con
presupuesto `P`, apalancamiento `L` y `c` la tasa de comision de la entrada
**cuando se cobra en la moneda de la cuenta** (siempre en USD-M; en spot solo
con `fee_asset: quote`; con `fee_asset: received` la comision sale de las
monedas recibidas y `c = 0`):

```
nocional = P / (1/L + c)        margen = nocional / L        comision = nocional x c
```

de modo que `margen + comision = P`: el presupuesto es lo puesto (el margen)
mas la comision de entrada. Ejemplos calculados: `P = 1.000`, 3x,
`c = 0,05%` → nocional 2.995,51, margen 998,50, comision 1,50; 10x con
`c = 0,1%` → nocional 9.900,99, margen 990,10, comision 9,90; 1x con
`c = 0,15%` → nocional 998,50 (es el `E0 / (1 + c)` de 6.3). En USD-M el
colchon `entry_buffer_bps` de D19 reduce ademas `P`, por el movimiento de
precio entre el cierre de la decision y la apertura del fill; en spot no hay
colchon (la compra es por monto). La comision de salida y el funding no se
reservan al entrar: la comision de salida sale del margen liberado y el
funding pagado sale del margen aislado (D8).

`P = fraction x capital de la estrategia`, acotado por la caja libre del
sleeve en esa billetera y por los topes de exposicion. Lo implementa
`FixedFraction`, una clase de `engine/risk.py`; no hay catalogo de sizers. Con
`fraction: 1` y `leverage: 1` reproduce el exploratorio 1; la misma regla corre
a 2x, 3x y 5x (D27). **El sizing por riesgo vuelve cuando entren stops de
distancia variable** (por ATR u otro indicador), que es donde deja de ser
equivalente a esta forma (seccion 9); con el, `FixedFraction` pasa a ser una
de dos entradas.

| Alternativa descartada | Por que no |
|---|---|
| Dos formas: `fixed_fraction` y un sizer por riesgo que deriva el apalancamiento | Arrastraba cuatro excepciones (stop sobre el precio, apalancamiento distinto en cada operacion, un caso propio en la gemela a 1x, escalera rechazada) y con stops de porcentaje fijo no agrega nada: las dos formas son equivalentes |

**El riesgo por operacion no se escribe: el motor lo calcula y lo informa.**
Es lo puesto por su stop, como parte del capital de la estrategia. Con el stop
sobre lo puesto, la perdida por precio al stop **no depende del
apalancamiento**; las comisiones y el slippage si, porque escalan con el
nocional. Sin stop (solo posible a 1x, D8) lo que se arriesga es lo puesto
entero, y asi se informa. Donde queda:

- **en el registro de decisiones**, en cada entrada
  (`DecisionRecord.risk_of_capital`): `margen x stop_pct / capital`, con el
  margen que la orden **realmente** pone (despues del colchon, de los topes y
  de la caja libre); en una escalera, el margen de la escalera llena por su
  stop;
- **en cada operacion cerrada** (`RoundTrip.risk_of_capital`): el mismo
  numero, el planeado al decidir la entrada, aunque los escalones de una
  escalera no hayan llenado;
- **en el resultado de la corrida**, por estrategia
  (`RunResult.risk_per_trade`): el nominal de la config, `fraction x stop_pct`
  (en el ejemplo, 10% x 30% = 3%; el registro de esa entrada dice 2,9955%
  sin colchon, porque el margen es 99,85 y no 100, y 2,9805% con el colchon de
  50 bps, margen 99,35).

No hay un tope de riesgo por operacion validado al cargar: no se pidio.

**Las carteras no pasan por `FixedFraction`.** El rebalanceo autofinanciado
acopla todos los activos de la cartera: sus cantidades salen de
`risk.rebalance_targets` (seccion 3); `kind: portfolio` no tiene `sizing`.
**La escalera a la baja recibe su tamaño como cualquier estrategia** (D37): la
operacion entera recibe `fraction` del capital y se reparte por pesos. Una
estrategia de escalera puede llevar una `fraction` mayor que una convencional:
es una eleccion de configuracion, no una regla del motor. **No hay tamaño
predeterminado silencioso** (D36).

**Donde se valida cada cosa:**

- **En el schema** (`config/schema.py`), lo que sale de la config de una
  estrategia sola: `spot` solo admite `leverage: 1` y no admite corto (ya
  existe); la forma de `sizing` y de la escalera (4.5); una cartera y una
  compra por caida solo admiten `market: spot` (DM3, D38).
- **En `engine/validate.py`** (`validate_run`, antes del primer tick), lo que
  depende del motor: la regla del stop sobre el % escrito (D8, en
  `venue/margin.py`); el tamaño declarado (D36); los arboles del corto (4.5);
  la orden de cada escalon de una compra por caida contra el nocional minimo
  (D38); y la
  geometria de la escalera, que
  `validate_run` obtiene construyendo cada estrategia (`build_strategy`,
  D37).

No se validan en el schema el stop obligatorio ni los arboles del corto: el
caso parametrizado de `tests/test_backtest.py` construye
`StrategySpec(leverage=3)` sin stop y `StrategySpec(direction="short")` sin
arboles del corto **fuera** de su `pytest.raises`, para afirmar que el motor
semilla los rechaza; con el rechazo en el schema ese test dejaria de
construirlos (6.5).

El apalancamiento es un numero que la estrategia escribe, no algo que el
motor deriva (correccion de F4.8). Lo que la regla vieja cuidaba (que apalancar
no agrande lo que se arriesga sin que se vea) queda cubierto asi: la perdida
por precio al stop no cambia con el apalancamiento y se informa; con
apalancamiento el stop es obligatorio y tiene tope (D8); y una variante
apalancada se reporta al lado de la misma regla a 1x (D27). Todo resultado con
apalancamiento mayor que 1 lleva la marca `leverage_axis` en el registro.

### D4.1. Como se expresa un fill pesimista (F4.10)

Un **catalogo de modelos de fill** (`venue/simulated.py`, `FILL_MODELS`), con
dos entradas que se diferencian en lo que la vela no puede decir. El orden en
que se visitan los precios de la vela **no** depende del modelo de fill: es el
recorrido en cuatro puntos de D7, igual en los dos.

| | Optimista | Pesimista |
|---|---|---|
| Orden limite (take profit maker, escalones de la escalera) | Llena si el tramo del recorrido **toca** el nivel | Llena solo si el tramo **atraviesa** el nivel por `max(1 tick, penetration_bps)` |
| Stop (orden stop-market) y trailing ya disparado | Llena en el nivel; si la vela de resolucion abre pasado el nivel, en esa apertura | Llena en el nivel empeorado en `stop_slippage_bps`; con salto, en la apertura empeorada igual |
| Mercado (entradas y salidas por señal) | Apertura siguiente + `slippage_bps` del modelo de costos | Igual (el slippage de mercado es del modelo de costos, no del modo) |
| Precio de un limite | Su nivel, siempre, aunque la vela abra mas alla (M3) | Igual |

El llenado es **deterministico**: toca, o atraviesa por un margen; no hay
probabilidad de llenado ni semilla (D25). La penetracion se expresa en **bps
del precio convertidos a ticks, con minimo de un tick**: un tick de BTCUSDT
spot es 0,01 USDT **[VERIFICAR]** sobre 60.000, y "un tick de penetracion" no
distinguiria los dos modos. Valores por defecto (van al pre-registro del
research): `penetration_bps = 5`, `stop_slippage_bps = 10`.

"Tocar" un nivel para **mover** un stop (reacciones B y C de D18) no pasa por
el modelo de fill: es una decision del catalogo de salidas, que en vivo no
tiene modelo de fill, y usa el extremo de la ultima vela base cerrada tal
cual.

### D4.2. Como se modela el complemento tras un fill parcial (F4.11)

En backtest, una ejecucion parcial sale de un **tope de participacion**
(decidido por Santi: 10% del volumen de los 60 minutos anteriores al fill),
definido contra la **apertura de la vela de resolucion del fill**:
`tope = fraction x suma del volumen (en unidades del activo base) de las velas
de resolucion que cerraron a mas tardar en esa apertura, dentro de los window
minutos anteriores a ella`.

- Una orden de mercado llena en la apertura de la vela base que abre en `T`:
  la ventana es `[T - window, T)`.
- Una orden en reposo llena dentro del minuto que abre en `m` (su fill lleva
  la hora del cierre, `m + 1 minuto`): la ventana es `[m - window, m)`. **El
  minuto del propio fill no entra**: una ejecucion real no conoce su volumen
  entero cuando empieza a llenar.
- En un instrumento que la corrida resuelve por vela base (D7), la ventana se
  arma con velas base: las que entren en `window` antes de la apertura de la
  vela del fill y, como minimo, la ultima cerrada.

| Alternativa descartada | Por que no |
|---|---|
| El volumen de la vela de 1 minuto del fill | El 10% de un minuto es minimo: en PAXG una orden de 1.000 a 3.000 USDT se partiria casi siempre, y el modelo dominaria el resultado sin mas evidencia |
| El volumen de la vela base que contiene el fill, o una ventana hacia adelante | Usa volumen posterior al fill: rompe el guard de truncamiento del diario |

**Una serie sin volumen no tiene tope, y eso se escribe, no se infiere.** La
corrida nombra los instrumentos que corren sin tope por no tener volumen
(`participation.no_volume`, 4.5). Con el tope prendido, una serie sin volumen
que no esta en esa lista es **error antes del primer tick**. El resultado
declara los que corrieron sin tope. Una ventana que cae entera en un hueco o
en minutos sin volumen da tope cero: la orden de mercado vence sin llenar
(D20).

Valores por defecto: `fraction = 0.10`, `window = 60 minutos`; con USD 1.000 a
3.000 casi nunca muerde, salvo en PAXG temprano. `null` lo apaga (la
reproduccion del exploratorio lo apaga). Los dos numeros van al pre-registro
del research.

- **Orden de mercado:** IOC: llena hasta el tope y el resto vence
  (`EXPIRED`). El `OrderManager` emite en el tick siguiente un
  `ComplementIntent` por el remanente (`...-c1`, `...-c2`), que no vuelve a
  pasar por el tamaño, segun `OrderTag.complement`: una entrada (`capped`)
  hasta `max_complements` (3 en el pre-registro) y despues se abandona,
  anotado; **una salida (`until_flat`) sin tope**; una orden de cartera
  (`none`) nunca: lo que falto lo vuelve a pedir la cartera (D34). **El
  complemento sale en el tick siguiente de la corrida, no de la
  estrategia**: `orders.due` corre en todo tick (D6), asi que el de una
  estrategia diaria sale una hora despues si en la corrida hay una de 1h, y
  al dia siguiente si corre sola. La unidad reproducible es el `RunSpec`
  (dentro de una corrida las estrategias ya se afectan por D4.4, el tope
  cripto y la caja del sleeve), y el reloj de vivo emite los mismos ticks
  para el mismo `RunSpec`.
- **Orden limite:** el remanente queda en reposo; sigue llenando en las velas
  de resolucion siguientes, cada una con su tope.
- **Stop y trailing:** al disparar son ordenes de mercado: llenan hasta el
  tope y el resto se complementa como una salida.
- El precio medio de entrada sale de los fills, no de la orden.

Se declara: las parciales salen de un modelo, no de evidencia de la vela; una
orden de mercado real camina el libro y paga mas, y eso lo modela el slippage
(D13). Abandonar el remanente de una entrada y complementar sin tope una
salida es **decision de este diseño**: no se persigue una entrada y no se deja
una salida a medias.

| Alternativa descartada | Por que no |
|---|---|
| Correr `orders.due` solo en el tick en que cierra la vela de la estrategia dueña | Agrega una condicion y no saca ninguna rama; y le cierra a la salida `unprotected` la puerta del tick de vivo (D6, D33), salvo que se la exima, que serian dos reglas |

### D4.3. Donde vive la decision de sizing

**En `engine/risk.py`.** La estrategia declara una **intencion** (lado,
instrumento, plan de entrada, salidas); `RiskManager` la convierte en ordenes
con el capital del sleeve, las specs, los topes (F4.6), la regla de distancia
(D8) y el nocional minimo. Es codigo de decision compartido por backtest y
vivo.

| Alternativa descartada | Por que no |
|---|---|
| En la estrategia | Tendria que conocer el equity, las specs del venue y los topes: viola "la estrategia no conoce el venue" (restriccion 2 del bloque F2) |
| En el loop | Mezcla reglas de riesgo con orquestacion |

### D4.4. Como se ordenan varias estrategias que piden capital en el mismo tick

Orden total y deterministico, sin prorrateo, sobre las intenciones de las
estrategias que deciden en ese tick y las del `OrderManager`, que salen en
todo tick (D6):

1. Cancelaciones y reemplazos de ordenes en reposo (subir un stop).
2. Salidas de todas las estrategias (liberan capital).
3. Ventas de las carteras (rebalanceo: primero lo que sobra).
4. Entradas, por `priority` ascendente y despues por `strategy_id`; cada una
   se dimensiona contra el capital disponible estimado despues de lo anterior.
   Los complementos de entrada van en este lugar, sin volver a dimensionarse.
5. Compras de las carteras, con la caja que **ya hay**: las de un rebalanceo
   cuyas ventas ejecutaron en un tick anterior (D34), los tramos de la
   reserva, la compra periodica y la compra por caida (D38). **Las compras
   de un rebalanceo nunca van en el mismo envio que sus ventas.**

**Una salida de (estrategia, instrumento) anula las demas intenciones de ese
par en el mismo tick**: un complemento de entrada, un ajuste de proteccion o
una entrada nueva. Asi una salida `unprotected` o por señal no convive en el
mismo envio con algo que reabre o retoca la posicion. Lo anulado queda en el
registro con su motivo (`superseded_by_exit`).

Una intencion que no entra entera se **reduce** si lo que queda supera el
nocional minimo, y si no se **saltea**; las dos cosas quedan en el registro de
decisiones con el motivo. Una compra por monto (`RebalanceBuy`) lleva ademas
la fraccion minima que acepta (`min_fill`, seccion 3, `intents.py`): si la
caja libre no llega a esa fraccion de lo pedido, se saltea entera
(`CASH_BELOW_MIN_FILL`). Una cartera manda 0 (se achica siempre); la compra
por caida manda 1 (entra entera o no entra, D38). Es un dato del intent, no
una rama por quien lo emite. Se descarto el prorrateo entre estrategias:
esconde las prioridades y hace que agregar una estrategia cambie el tamaño de todas
las otras. El apalancamiento no esta en esta lista: es fijo por instrumento
durante toda la corrida y el loop lo manda una vez, antes del primer tick
(D29).

### D5. El precio exacto llega desde la vela entera del store (F2.4)

`FrameCache` hoy solo entrega frames `float` (`read_candles` divide por
`SCALE`). El venue simulado necesita el OHLC exacto, de la vela base y de la
vela de 1 minuto (D7). **Una lectura de enteros; el frame `float` se arma de
ese arreglo exactamente como hoy, y el OHLC entero se resamplea aparte.**

| Alternativa descartada | Por que no |
|---|---|
| Recuperar el entero del `float` (`round(p x 1e8)`) | Es exacta en el rango real (200.000 velas, vuelta exacta), pero F2.4 pide que el dinero no pase por `float`, y "es exacto en este rango" es una propiedad que alguien rompe sin enterarse |
| Dos lecturas del store (enteros y `float`) | Duplica la lectura mas cara de la corrida |

- `data/candles.py`: la lectura a arreglo de `read_candles` se extrae a una
  funcion privada que devuelve `(ts, matriz int64)`; `read_candles` la usa y su
  salida no cambia ni un bit.
- `data/resample.py`: `FrameCache` guarda ademas el OHLC entero de 1m y
  ofrece `exact(tf)` (OHLCV `int64` en 1e-8) para cualquier timeframe,
  **incluido `"1m"`**, la serie de resolucion del venue. Las dos salen del
  mismo arreglo, asi que **cada vela base es exactamente el agregado de sus
  velas de 1 minuto**: el venue se apoya en eso (D7) e `InstrumentData` lo
  verifica al construirse, una vez por carga. El motor convierte con
  `ExactBars.from_scaled_frame`, que recibe la duracion en milisegundos para
  que `domain` no importe `data`. Los frames `float` de indicadores se siguen
  resampleando como hoy y no cambian ni un bit; el OHLC `float` del resampleo
  es bit a bit el entero dividido por `SCALE` (la division correctamente
  redondeada es monotona), y un test lo fija.
- **Volumen sin desborde.** El volumen entero en 1e-8 sumado a un dia
  puede pasar de `int64` (un dia de DOGE se acerca a 9,2e18). `exact(tf)`
  verifica cada suma de volumen contra la misma suma en `float` y levanta
  `OverflowError` si se acerca al limite: nunca devuelve un volumen que dio la
  vuelta. Si salta con datos reales **[VERIFICAR]** (no se leyo `data/`), el
  tope de participacion de D4.2 no necesita el volumen resampleado: suma
  ventanas de a lo sumo `window` velas de 1 minuto como enteros de Python
  (los accesores de `ExactBars` devuelven `int` de Python, no `numpy.int64`).
- `research/holdout.py`: `load_frames_sealed` devuelve el mismo `FrameCache`
  y se agrega `read_daily_exact_sealed` para las series externas (el oro de
  Stooq). Memoria: 106 MB por instrumento y 5 años, que quedan cargados
  durante la corrida (8.1).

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
tick** en los dos modos: `HistoricalFeed.refresh(now)` no recalcula nada, pero
guarda `now`, y `feed.view(now)` levanta si se le pide un instante posterior
al ultimo refrescado; `LiveFeed.refresh(now)` (Fase 6) agrega la vela nueva y
vuelve a preparar. Si el `refresh` se llamara tarde, la valuacion usaria el
cierre anterior en vivo y el backtest no lo mostraria.

**Cada estrategia decide solo cuando cierra su propia vela.** Su propia vela
es la del timeframe base de la estrategia, el mas chico que usa
(`pipeline/warmup.get_base_tf`). Los indicadores de timeframes mayores entran
con su ultima vela cerrada, por la alineacion que ya existe
(`rules/rule_classes._align_to_base`). Las estrategias con varios timeframes
(un RSI de 15m con una EMA de 1h o de 4h) ya se pueden: deciden cada 15
minutos, y la EMA de 1h que ven es la de la ultima hora cerrada. En el loop:

- todos los instrumentos de una estrategia tienen el timeframe base de la
  estrategia (`InstrumentData.base_tf == get_base_tf(...)`, lo verifica
  `validate_data`);
- el reloj emite un tick por cada instante en que cierra alguna vela base de
  alguna estrategia, y `Tick.closing` dice que instrumentos cierran;
- el loop llama a `decide` solo para las estrategias con algun instrumento en
  `tick.closing`; una cartera con varios instrumentos decide cuando cierra
  cualquiera de ellos (la diaria de BTC el sabado, aunque el oro de Stooq no
  cierre), y `DecisionContext.closing` le dice cuales cerraron;
- `orders.due(now)` corre en **todo** tick: un complemento o la salida de una
  posicion sin proteccion (D33) no esperan el cierre de la vela de su
  estrategia. Un tick con `closing` vacio no hace decidir a nadie y si corre
  `due`: es la puerta para que el reloj de vivo (Fase 6) emita un tick ante un
  evento de orden sin tocar el loop;
- la estrategia no pregunta si cerro su vela: si `decide` corre, cerro. El
  calendario de una cartera usa como etiqueta `now` menos la duracion de su
  vela base.

Asi D34 ("compra en la vela siguiente") y el flanco de una entrada (M1) no
dependen de que otras estrategias haya en la corrida.

Lo que `prepare` devuelve (`PreparedSignals`: arreglos por nombre, alineados a
la vela base) **no se lo queda la estrategia**: el loop se lo entrega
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

  Para que lo probado sea lo que despues se despacha y no un modelo del vivo:
  la **politica de ventana** (plan de carga mas `now` → limites por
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

**Decidido por Santi:** las ordenes en reposo se resuelven con velas de 1
minuto (o con la vela base, en los instrumentos que la corrida nombra), y cada
vela de resolucion se recorre en cuatro puntos, primero el extremo adverso.

**Dentro del instante.** El tiempo del motor es un entero de milisegundos UTC
(`Instant`). Dentro del venue simulado cada suceso tiene una clave `(instante,
fase)` y se procesan en orden de clave. Las fases son **vocabulario interno
del venue simulado** (`venue/simulated.py`): no viajan en los eventos de la
interfaz ni las conoce el loop. Hacia afuera el orden de la verdad es `seq`.

| Fase | Que pasa en el instante `t` |
|---|---|
| 0 `INTRABAR` | Los fills de las ordenes en reposo resueltos por la vela de resolucion que **cierra** en `t` (stops, take profits, limites, trailing, liquidaciones). Su hora es `t`, el cierre de esa vela de resolucion |
| 1 `CASH` | Aportes programados para `t`, y despues los movimientos entre sleeves (D39). Siempre caen en un cierre de vela base: el calendario de aportes ya los lleva ahi (D15). El loop valua la cuenta **antes** de aplicarlos |
| 2 `DECISION` | Decision de las estrategias sobre velas cerradas hasta `t`; ordenes |
| 3 `OPEN_FILL` | Ordenes de mercado decididas en `t` llenan en la apertura de la vela que **abre** en `t`. **Antes de llenar**, si esa apertura ya paso la liquidacion de la posicion que existe en el instrumento, se liquida primero (D8) |
| 4 `FUNDING` | Eventos de funding con timestamp `t` |

Con esa tabla las reglas de M8 salen solas (un evento de funding en la
apertura de la vela de entrada se cobra; uno en la apertura de la salida por
señal no; uno en el cierre de la vela de resolucion donde salto el stop no) y
se testean como propiedad (seccion 6). Con resolucion de 1 minuto un fill
dentro de la vela base tiene su hora propia (el cierre de su minuto), asi que
un evento de funding dentro de la vela base se cobra o no segun caiga antes o
despues del fill, con un minuto de incertidumbre. El caso que queda es la
resolucion por vela base con una vela mas larga que el intervalo de funding (un perpetuo en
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
ronda de decisiones (decidido por Santi). La unica llamada de mas es el `poll`
de cierre de la corrida, despues del ultimo tick (D14).

**Con que vela se resuelven las ordenes en reposo: se escribe, no se
infiere.** `venue.resolution` del `RunSpec` dice, por instrumento, con
que serie se resuelve:

| En el `RunSpec` | Que hace | Para que |
|---|---|---|
| `resolution: {default: one_minute, base_bar: ["spot:XAUUSD"]}` | Cada instrumento se resuelve con sus velas de 1 minuto, **salvo los que la lista nombra**, que se resuelven con su vela base | Todo el research con datos del store; la serie diaria larga del oro va nombrada |
| `resolution: {default: base_bar}` | Todo se resuelve con la vela base | La reproduccion del exploratorio 1, que no puede cambiar (6.3) |

**Que falte la serie de 1 minuto en un instrumento que no esta nombrado es
error antes del primer tick** (`validate_data`), no una caida a la vela base:
en 1.500 corridas nadie lee las declaraciones, y un BTC armado sin su serie de
1 minuto por error daria un resultado plausible (el mismo criterio que D12 y
D24). Nombrar en `base_bar` un instrumento que si trae serie de 1 minuto es
valido, y se declara. No hay catalogo de resoluciones: la composicion le pasa
al venue la serie de cada instrumento (`MarketTape.resolution`) y el venue
tiene una sola regla. Las ordenes de **mercado** llenan igual con las dos: en
la apertura de la vela base siguiente (F4.3).

**El trailing (reaccion D de D18) exige serie de 1 minuto** (decidido por
Santi): depende del orden de maximos y minimos dentro de la vela, que una vela
diaria no dice, y no se ofrece "aproximado". Es una limitacion del simulador,
no del exchange: la verifican `validate_data` y el `SimulatedVenue`
(`UNSUPPORTED_ORDER_TYPE`); `validate_trailing` mira solo la grilla y el
rango. Las demas ordenes se resuelven con la vela base del oro largo, con el
mismo recorrido, y se declara.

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
   haya saltado el stop. El salto se trata como un barrido desde el cierre
   anterior: primero llenan, en su nivel, los limites de entrada que cruzo
   (los escalones); despues se compara la apertura contra la liquidacion de la
   posicion que resulta; y si no liquida, el stop llena en la apertura. Ese
   chequeo de la liquidacion en la apertura va **antes** que los fills de
   mercado de esa misma apertura (fase 3 de la tabla de arriba). Una pata
   adjunta no esta en reposo en ese salto: nace con el fill de su entrada
   (D29), y si su nivel absoluto ya quedo cruzado contra ese fill se rechaza
   y no llena (D33).
2. **Entre dos puntos el precio barre el tramo en un solo sentido**, y las
   ordenes disparan en el orden en que el barrido alcanza sus niveles. Yendo
   al extremo adverso de un largo se alcanza primero el stop y despues la
   liquidacion: con stop, llena el stop en su nivel; sin stop, liquida.
3. Al llenar una pata de una lista (D29) las otras se cancelan en ese mismo
   punto. **Cuando la posicion del instrumento queda plana
   (`instruments.flat_after_fill`), por cualquier causa** (una pata de la
   lista, una salida a mercado, una liquidacion por precio o por funding),
   sus ordenes de proteccion dejan de existir y sus `linked_entries` (los
   escalones que quedaban de una escalera) se cancelan en ese mismo punto; lo
   mismo cuando la entrada que lleva la proteccion adjunta termina sin haber
   llenado nada, o cuando esa proteccion se rechaza al llenar la entrada
   (D33). Es la regla unica de D29.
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

"Adverso primero" es el criterio pesimista dicho una sola vez: reproduce "gana
el stop" (F4.7) y sirve igual para toda orden.

| Alternativa descartada | Por que no |
|---|---|
| Apertura, maximo, minimo, cierre, siempre (el defecto de NautilusTrader) | Para un largo visita primero el take profit: gana el take profit, al reves de F4.7 |
| Primero el extremo mas cercano a la apertura (la opcion adaptativa de NautilusTrader) | Es una heuristica: su propia documentacion dice que la precision "depende del mercado, el intervalo y la fuente" |
| Reglas por tipo de orden ("gana el stop", "la liquidacion va antes") | Cada orden nueva pide su regla y sus empates |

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
salto en la apertura. **Decidido por Santi:** llena el take profit; no hay
excepcion para el take profit en el punto de apertura.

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

**La liquidacion del chequeo previo es la de despues del funding de esa
vela.** Con vela base de 4 horas o de un dia hay eventos de funding adentro;
cada uno que la posicion paga acerca la liquidacion (D8). El chequeo previo
compara el rango de la vela contra la liquidacion **mas cercana al precio que
puede haber en esa vela**: la que resulta de aplicar todos los eventos que la
posicion paga dentro de ella (el funding cobrado no la mueve, y el pagado solo
la acerca, asi que esa es la peor). Si el rango la alcanza, se desciende y el
recorrido usa la liquidacion vigente en cada minuto.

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
calcula con `N` en lugar de `Q x EP`. Con `M = N / L`, `cum = 0` y el
primer tramo de BTCUSDT y ETHUSDT (`mmr = 0,40%`):

| L | Liquidacion del largo | Stop maximo por la formula (distancia / 3) | Liquidacion del corto | Stop maximo por la formula (distancia / 3) | Tope de 30% de lo puesto, en precio | Tabla del roadmap |
|---|---|---|---|---|---|---|
| 2x | -49,80% | 16,60% | +49,40% | 16,47% | 15,00% | — |
| 3x | -33,07% | 11,02% | +32,80% | 10,93% | 10,00% | 11% |
| 5x | -19,68% | 6,56% | +19,52% | 6,51% | 6,00% | 6,6% |
| 10x | -9,64% | 3,21% | +9,56% | 3,19% | 3,00% | 3,3% |

El corto es mas estricto que el largo. A 1x el largo no liquida
(`LP = 0`) y el corto liquida a +99,2%, no al +90% implicito del motor semilla
(`SHORT.liq_pct`); en el registro del exploratorio no hubo ninguna salida `liq`
(verificado sobre los 86.688 trades guardados), asi que la diferencia no cambia
la reproduccion.

**Tramos de margen de mantenimiento, dato del 2026-10-08** (fuente en DM2;
**[VERIFICAR]** contra la foto que transcribe Santi en el paso 31).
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

**Definicion de stop loss (Santi).** Cuando en este proyecto se habla de un
stop loss se habla del **% de la plata puesta en esa operacion que se acepta
perder**. No es un % del tamaño apalancado ni un % del precio. Es la perdida
**por movimiento del precio**: las comisiones y el slippage van aparte, y el
resultado muestra la perdida real de cada operacion
(`RoundTrip.net_return_on_margin`, con comisiones, slippage y funding
adentro). Como se traduce a precio esta en D28. **El stop es configurable por
estrategia.**

**Regla de distancia a liquidacion** (decidida por Santi). El principio: con
apalancamiento, el stop sale antes que la liquidacion, y nunca puede quedar
despues de ella.

1. Con apalancamiento mayor que 1, **el stop es obligatorio**.
2. **El stop se escribe en a lo sumo 30% de lo puesto en la posicion**, con
   cualquier apalancamiento mayor que 1. **El tope es fijo**: no es un
   parametro. Por debajo de el, el % es configurable, y el research puede
   probar varios stops y varios apalancamientos, con la grilla declarada antes
   de correr (D27). Se verifica sobre el **% escrito**. **Sin apalancamiento
   no hay tope y el stop es opcional** (salvo en la escalera, que siempre lo
   lleva, D37). Ejemplo de Santi: una estrategia que aguanta una caida de 40%
   es una estrategia a 1x.
3. **30% escrito, 31% tolerado.** Al llevar el nivel al tick (fila 9 de DM1,
   hacia el lado adverso), lo que la orden de verdad puede perder por precio
   hasta el stop pasa lo escrito en hasta un tick. Esa perdida realizada
   (`cantidad x |cierre de la decision - nivel del stop| / margen`, con los
   numeros de la orden) se tolera **hasta 31% de lo puesto**; por encima, esa
   entrada se saltea con su motivo. Con un stop escrito en 30% y los ticks del
   universo, lo realizado va de 30,0003% (BTC a 3x) a cerca de 30,8% (SOL a
   10x) **[VERIFICAR]** los ticks de SOL, XRP y DOGE; con un tick mas grueso
   que el supuesto, la entrada se saltea y queda contada. El fill real puede
   diferir de ese nivel en menos de un tick, y en mas con el slippage del
   modo pesimista o con un salto; eso va a la perdida real de la operacion,
   no a esta regla.
4. **Detras queda la formula exacta, como red de seguridad al armar la
   orden:** `distancia del stop x 3 <= distancia a la liquidacion`, con el
   nivel ya cuantizado, la liquidacion de la formula de arriba y el tramo
   real. Con el primer tramo de los cinco perpetuos del universo y hasta 10x,
   el maximo que admite va de 33,2% de lo puesto (BTC, 2x, largo) a 31,0%
   (DOGE, 10x, corto). Muerde en lo que el tope no ve: un tramo de margen mas
   alto, un instrumento con otro `mmr`. En una escalera se aplica con la
   escalera llena, y sus estados intermedios tienen una condicion propia
   (D37).

**Donde se aplica y con que nocional:**

| Donde | Que verifica | Con que | Si no pasa |
|---|---|---|---|
| `engine/validate.py`, antes del primer tick (`margin.check_stop_config`) | Puntos 1 y 2 | Solo la config: el % escrito. En una escalera, su `stop_pct` (ya escrito sobre lo puesto en la operacion completa, D37) | **La corrida no arranca**, con el motivo |
| `engine/build.py`, al construir una escalera (antes del primer tick) | Que la liquidacion de la orden inicial sola quede mas alla del stop de la escalera (D37) | La geometria: pesos, caidas, `L` y el `mmr` del primer tramo (`margin.liquidation_ratio`) | **La corrida no arranca** |
| `engine/risk.py`, al armar cada orden de entrada (`margin.check_stop`) | Puntos 3 y 4, con los numeros de esa orden | La cantidad ya cuantizada; el nocional `cantidad x cierre de la decision`; el tramo de ese nocional; el nivel de stop cuantizado. En una escalera, con la escalera **llena** (cantidad, nocional y margen de todas sus ordenes, tramo del total), y otra vez la condicion de la orden inicial sola con el tramo real | **La entrada se saltea** (`LIQUIDATION_DISTANCE`) y queda en el registro. Una escalera se saltea entera: no se manda recortada |

Las tres llaman a `venue/margin.py`, que es el unico lugar que conoce el 30%,
el 31%, el factor 3 y **la unica condicion "a 1x no se aplica"**
(`margin.stop_rule_applies`): ni el schema ni el riesgo tienen un
`if leverage > 1` propio. A 1x el stop es opcional (el exploratorio 1 corre
cortos sin stop) y el largo no tiene liquidacion. La condicion de la escalera
no es la regla de distancia sino comparar dos precios, y corre tambien a 1x
en corto (D37).

Con specs neutrales (`mmr = 0`, D24) la formula exacta admite justo la
distancia a la liquidacion dividida por 3; el tope de 30% rige igual. Con
`mmr = 0` una salida justo antes de la liquidacion no alcanza a pagar su
comision con el margen liberado; con specs reales no pasa (`mmr` de 0,40% o
mas, contra un taker de 0,2% o menos), y la reproduccion no tiene posiciones
apalancadas. Se declara.

**La regla vale al entrar; el funding la erosiona con el tiempo.** Cada evento
de funding pagado baja el margen y acerca la liquidacion (parrafo siguiente);
el stop no se mueve. Calculado para un largo de BTC con stop de 30% de lo
puesto y precio constante:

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
entre el precio y el stop vigente. Una escalera con solo la orden inicial
llena se erosiona antes (D37).

**El funding pagado sale del margen aislado, y la liquidacion se
recalcula.** Cada evento de funding que la posicion paga baja `M` en ese monto y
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

**Cuando el funding pagado supera el margen que queda** (decidido por Santi, y
declarado como aproximacion). Una posicion en ganancia
no se liquida por precio aunque su margen se achique, asi que el funding puede
comerse el margen entero. Ejemplo ejecutado: largo 5x de 0,03 BTC a 60.000,
margen 360, precio en 120.000, tasa 0,05% cada 8 h (1,80 por evento). Despues
de 197 eventos el margen es 5,40 y la liquidacion 60.060,3, ya **por encima
de la entrada**; en el evento 200 el margen llega a cero. Con 0,01% pasa en el
evento 1.000 (dia 333). Regla:

1. Lo que el margen alcanza a pagar sale del margen, que **nunca baja de
   cero** (I3 prohibe un margen negativo y ese chequeo no se saca: es el que
   sostiene esta regla).
2. **El excedente sale de la caja libre del sleeve en esa billetera**: su
   bolsillo (D35) menos los margenes de sus posiciones y lo bloqueado por sus
   ordenes en reposo. El evento informa las dos partes: `margin_delta` es lo
   que salio del margen y `wallet_flow` el pago entero, con
   `wallet_flow <= margin_delta <= 0`.
3. **Si la caja libre del sleeve tampoco alcanza, la posicion se liquida** en
   ese instante. El funding de ese evento no se cobra aparte: la liquidacion
   se lleva lo que quedaba del margen, como cualquier otra (abajo). El saldo
   nunca queda negativo.

El venue simulado sabe cuanta caja libre tiene el sleeve dueño de cada
posicion porque lleva su caja **por bolsillo** (D35). En el ejemplo, con 10
USDT de caja libre en el sleeve, los eventos 201 a 205 salen de la caja y la
posicion se liquida en el 206 (calculado).

Es una aproximacion **[VERIFICAR]** (seccion 11): es probable que Binance no
liquide una posicion con mucha ganancia sin realizar, y el punto 3 si, y con
eso **esa ganancia se pierde**. Es deliberadamente pesimista, pide que una
posicion haya pagado todo su margen en funding y que su sleeve no tenga caja
libre (en el ejemplo, 67 dias a cinco veces la tasa tipica), y se cuenta
(`funding_liquidations`). **Santi lo confirmo: es una liquidacion comun.** La
alternativa descartada era cerrar a mercado en ese instante y pagar el
funding con el resultado.

**Que pasa al liquidar.** La posicion cierra al `LP` y **se pierde el margen
aislado entero** (lo que quedaba despues del funding). El venue informa el PnL
realizado al `LP`, `realized_pnl = s x (quote_qty - nocional de entrada)`, y
aparte el **cargo de liquidacion**, que se define como **el resto del
margen**: `liquidation_fee = margen + realized_pnl`, de modo que
`realized_pnl - liquidation_fee == -margen`. `mmr x Q x LP - cum` es solo su
valor aproximado: difiere por el redondeo de `LP` al tick (23,9890 contra
23,9824 en un ejemplo calculado). El cargo no es negativo porque
`LP` se redondea hacia el lado favorable a la posicion. **El PnL realizado de
una liquidacion puede ser positivo**: cuando el funding ya se comio el margen,
la liquidacion queda del otro lado de la entrada (en el ejemplo de arriba, con
margen 5,40: PnL +1,809 y cargo 7,209; con margen cero: PnL +7,23 y cargo
7,23). Ningun chequeo de signo sobre ese campo. El libro lleva el cargo en su
propia cuenta, `liquidation_fees`, **no dentro de las comisiones**, para que
el reporte no las infle. Es el comportamiento que el roadmap describe
("se pierde el margen entero en vez de la perdida planificada"), vale tambien
con salto, y es conservador frente a la comision real de liquidacion
**[VERIFICAR]**.

**Una salida a mercado nunca pierde mas que el margen.** En cada
apertura, antes de llenar las ordenes de mercado de un instrumento, el venue
mira si esa apertura ya paso la liquidacion de la posicion que existe. Si
paso, **liquida primero**, y las ordenes de mercado que reducian esa posicion
vencen sin llenar (`EXPIRED`, motivo `POSITION_GONE`); en una vuelta de lado,
la entrada del lado nuevo llena igual. Sin esto, una salida por señal que
llena en una apertura que salto la liquidacion despues de un hueco pierde
mas que el margen aislado (3x, 0,149 BTC a 60.000, liquidacion en 40.160,7,
apertura a 39.000: 149 USDT mas que el margen, sin que ninguna invariante
salte si la cuenta tiene mas caja).

La regla general, de la que ese es un caso: **ningun fill que reduce una
posicion apalancada llena mas alla de su liquidacion vigente.** Si el precio
al que llenaria (una apertura con el slippage de mercado, o el nivel de un
stop con el empeoramiento del modo pesimista de D4.1) cruza `LP`, lo que
ocurre es la liquidacion. Con eso un fill que reduce nunca pierde mas que el
margen que libera, que es una de las cotas que el libro verifica (4.2) y una
propiedad del venue con test (`test_venue_never_loses_more_than_the_isolated_margin`).

Simplificacion declarada: no se modela agregar ni quitar margen a una posicion
abierta (seccion 9).

### D9. Una moneda en una billetera tiene un solo dueño

Una cuenta de Binance en modo one-way tiene **una** posicion neta por simbolo
de futuros y **un** saldo por activo en spot. Dos estrategias sobre lo mismo
en la misma billetera se netearian en el exchange y el libro no podria
atribuir fills ni liquidaciones. Regla, **aprobada por Santi como invariante
nueva de `CLAUDE.md`** (texto en `FASE_2_CORRECCIONES_DOCS.md`): en spot,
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

**Decidido por Santi:** un sleeve no le presta a otro. El tamaño
de cada posicion deja lugar para comisiones y funding (DM4, D8), y si igual un
sleeve quedara en negativo la corrida se corta con error. Nunca un clamp. La
plata pasa de un sleeve a otro solo por un movimiento que la corrida programa
(D39), nunca para cubrir lo que le falta a uno.

Un sleeve no es una billetera del exchange: es contabilidad propia. Para que
"el equity del sleeve" y "el sleeve en negativo" signifiquen algo, el
libro lleva **la caja de cada sleeve**: cada saldo `(market, asset)` esta
partido en `sleeve_balances[(sleeve, market, asset)]`, con dos invariantes:
la suma de los sleeves es el saldo (I5) y ninguna parte es negativa (I3). Cada
evento lleva `sleeve` y mueve la parte de ese sleeve. La identidad de PnL (I2)
se asierta por sleeve y en total, y ya no es tautologica por sleeve: tiene un
lado derecho propio.

- **Reparto de un aporte: primero por sleeve, despues por billetera dentro de
  cada sleeve.** Por
  sleeve, con los pesos del aporte (los de los sleeves, salvo un aporte
  dirigido, D39); el primer sleeve en orden alfabetico **con peso positivo
  en ese aporte** recibe el total menos los demas, de modo que la suma es
  exacta, y uno con peso 0 no recibe nada (D39). Dentro de
  cada sleeve, entre **sus** billeteras (`wallets` del sleeve); la primera en
  el orden `spot`, `usdm_perp` recibe la parte del sleeve menos las demas. El
  reparto se calcula **una sola vez**, al armar el calendario de aportes
  (`engine/cash.py`), y el calendario lleva las partes ya calculadas (D15).
- **Cada sleeve dice a que billeteras va su plata.** El reparto por
  billetera es del sleeve, no de la cuenta:
  `sleeves: {conservador: {weight: "0.75", wallets: {spot: "1"}}, agresivo:
  {weight: "0.25", wallets: {usdm_perp: "1"}}}`. Con el reparto a nivel
  cuenta, un sleeve que solo opera spot recibiria parte de su aporte en la
  billetera de futuros, donde no puede usarlo, y el motor no transfiere.
  El `RunSpec` **rechaza al cargar** un sleeve que recibe caja en una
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
  activo, y el polvo queda valuado en el equity y cuenta en el tope de
  exposicion.
- **En un tercer activo (BNB).** `[VERIFICAR]` ya visto en la documentacion:
  el ejemplo de `myTrades` trae `commissionAsset: BNB`.

**Decidido por Santi (D13):** en backtest el descuento por BNB
se **aproxima** (el venue simulado cobra la tasa con descuento en la moneda de
la cuenta y nunca emite una comision en BNB); en vivo sera **fiel**, y para
que la Fase 5 no toque el libro, **el libro sabe asentar desde esta fase una
comision en un tercer activo y la tenencia de ese activo a nivel cuenta**, con
sus invariantes, sus tests y su lugar en el generador de property tests.

El asiento: la cuenta tiene una **tenencia**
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

Para que "la Fase 5 no toca el libro" sea cierto en lo que se puede:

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
  mercado a 500, el sleeve carga 40% mas de lo que el tamaño reservo; lo
  absorbe el colchon de entrada, que no esta pensado para eso. En backtest no
  ocurre (el venue simulado nunca cobra en BNB); queda como dato para la
  Fase 6.

Si la tenencia no alcanza, Binance cobra en el activo de siempre y el fill lo
dice: el libro asienta lo que diga el fill. Quien repone el BNB en vivo es de
la Fase 6 (seccion 9).

**El valor de una comision no viaja en el evento**: lo deriva el libro del
propio diario, con la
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

**Una sola convencion de signo:** en el evento del venue y en el del
libro el campo se llama `wallet_flow` y es **el flujo de la billetera con
signo** (negativo = salio plata). El acumulado del libro se llama
`funding_paid` y suma `-wallet_flow` (positivo = se pago). Dos nombres para
dos cosas; ningun campo llamado `amount` o `funding` a secas.

`P_ref` sale de un catalogo (`FundingPricing`, con su mapa nombre → clase
`FUNDING_PRICINGS`):

- `candle_open` (por defecto): la apertura de la vela **base** que contiene el
  evento. Es la convencion de M8 y la que reproduce el exploratorio.
- `mark_price`: el `mark_price` del evento, que el store guarda cuando la API
  lo trae. Un evento sin `mark_price` con esta politica es **error**, no un
  respaldo silencioso a la apertura. Que cobertura tiene `mark_price` en el
  store **[VERIFICAR]** con la base de Santi.

### D13. Costos por escenario, con la tabla real de la cuenta (cierra la decision abierta de `CLAUDE.md`: tabla de fees vigente y escenario sin promo)

**Decidida por Santi.** El motor no fija comisiones: lee **escenarios
versionados** en `config/venue/costs.yaml`. Cada escenario da, por mercado,
maker, taker, activo de la comision (`fee_asset`) y slippage de las ordenes de
mercado, y lleva fecha, fuente y lo que aproxima. Quien paga funding no es del
escenario: lo dice el mercado (solo `usdm_perp`) y la corrida nombra los
perpetuos sin funding (D24).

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
Santi: "estandar" es la tasa de los pares comunes.)

Lo que se decidio y como queda:

- **Moneda de la cuenta: USDT.** Una sola moneda de cuenta por corrida: el
  `RunSpec` declara `account.quote` y **rechaza al cargar** cualquier
  instrumento cuyo activo quote sea otro (la identidad de PnL se escribe en
  una moneda). Las corridas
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
  del exploratorio 1 (decidido por Santi): la tabla de Santi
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
**`WallClock` nunca emite `is_last`** (es una rama de fin de corrida, muerta
en vivo; las alternativas duplican orquestacion en la composicion). Que el
predeterminado dependa del tipo de estrategia es **decision de este
diseño**: cada tipo hace lo que hace su
referencia (las de señales cierran todo, como el motor semilla; las carteras
quedan valuadas, como el benchmark), y sin eso ni la reproduccion de 6.3 ni
la comparacion de 6.4 se podrian escribir con el predeterminado. Queda
declarado en cada resultado (`declarations`), y la corrida lo puede pisar. El
loop se entera de esos fills en el `poll` de cierre de la corrida (D7).

### D15. Aportes y valor cuota (FM.5)

Un aporte es un **deposito, como el capital inicial** (Santi): el mismo evento
del libro, la misma cuenta `deposits_net`. **El `RunSpec` de esta fase
programa depositos y movimientos entre sleeves, no retiros de la cuenta**
(FM.5 no pide retiros): un retiro programado contra una cartera siempre
invertida no tendria caja libre. El libro asienta un `Withdrawal` con las
mismas reglas de cuotas, al reves; en esta fase solo lo emite la pata de
salida de un movimiento entre sleeves (D39).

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
- **Primero se valua, despues se aplica el aporte.** En el cierre `T`
  el loop aplica los eventos anteriores a los aportes, valua la cuenta
  (equity `E`, cuotas `U`, valor cuota `E / U`: esa es la fila `T` de la
  serie), y recien entonces aplica los aportes de `T` y emite cuotas a ese
  valor. Asentar el deposito antes de valuar infla el valor cuota para
  siempre (con 1.000 de equity, 1.000 cuotas y un aporte de 100: 1,1 en vez
  de 1).
- **Tolerancia y direccion.** Las cuotas no son dinero y se cuantizan a
  1e-18. `cuotas nuevas = aporte x U / E`, redondeado **hacia abajo**;
  `cuotas rescatadas = retiro x U / E`, redondeado **hacia arriba**. Con eso
  ni un aporte ni un retiro bajan el valor cuota, y un aporte lo sube a lo
  sumo `valor_cuota^2 x 1e-18 / (E + aporte)` en primer orden (calculado: una
  diferencia de 1,04e-21 contra una cota de 1,17e-21); la cota exacta lleva
  ademas un factor `1/(1 - δ/A)`, con `δ` el redondeo de las cuotas y `A` las
  cuotas emitidas. El test compara **fracciones exactas** (`E/U` como
  `Fraction`), no un valor cuota cuantizado: el redondeo de la division
  (1e-18) es mil veces la cota. Exige `0 <= valor despues - valor antes <=
  esa cota`, no igualdad.
- **Las cuotas viajan en el evento.** `Deposit` y `Withdrawal` llevan
  `units`, las cuotas emitidas o rescatadas, y el libro las acumula: los
  eventos son definitivos (restriccion 3) y sin ese campo un reinicio
  reconstruiria el libro pero no cuantas cuotas habia. La serie de valor
  cuota por vela no es estado del libro (depende de precios): la lleva el
  loop.
- **A que billetera va.** Cada sleeve reparte su parte entre sus billeteras
  (D10). El calendario de aportes (`CashSchedule`) trae, para cada aporte, el
  total por billetera y las partes por sleeve ya calculadas; el venue informa
  un movimiento por billetera y el loop lo asienta como un `Deposit` por
  sleeve, con las partes del calendario, todos en una sola alta atomica. El
  motor no mueve plata entre billeteras por su cuenta (seccion 9).
- **Un aporte siempre cae en un cierre de vela base.** Si la fecha
  programada no coincide con un cierre (o cae en un hueco), el calendario lo
  lleva **al primer cierre de vela base posterior**, y guarda la fecha
  nominal para el registro; asi el venue y el libro lo ven en el mismo orden.

### D16. Los numeros de dinero de la config entran como `Decimal` sin pasar por `float` dos veces

PyYAML lee `0.05` como `float`. Todo campo de la config que termina en dinero o
en una fraccion de dinero (pesos, porcentajes de stop y de take profit,
comisiones, aportes, capital) se declara `Decimal` en el schema con un
validador `before` que acepta `str` (preferido), `int` y `float`, y convierte el
`float` por `repr` (`Decimal(repr(0.05)) == Decimal("0.05")`, el decimal mas
corto que vuelve al mismo `float`). Nunca `Decimal(0.05)`. Los campos de
indicadores (periodos, umbrales de RSI) siguen como hoy. `from_config_number`
es la **unica** puerta por la que un `float` puede volverse dinero, y solo se
usa en `sr_aurum.config` (lo verifica el escaneo).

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

**Decidida por Santi** (B y C se manejan al cierre de la vela base). Una salida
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
   catalogo de salidas y la validacion del venue: escrita dos veces, si las
   dos difirieran en el borde (estricto o no) un stop pasaria la decision y lo
   rechazaria el venue.

Detalle de cada reaccion:

- **A, `exit`.** Limite maker en reposo en el nivel, desde la vela de entrada.
  Si el stop y el take profit caen en la misma vela de resolucion gana el
  stop (D7). El nivel es relativo al **precio medio de entrada**: si el precio
  medio cambia despues de colocada la orden (un escalon de la escalera que
  llena, un complemento), al cierre de esa vela base el catalogo **recoloca**
  el limite en el nivel nuevo (accion `MoveFavorable`, que tambien es un
  reemplazo de la lista). Mientras tanto queda el viejo. Si el nivel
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
  tocado. Que escalon ya se alcanzo no se guarda: se deriva del stop vigente
  confirmado (el escalon `k` alcanzado es el que tiene al stop en `k - 1`).
  **El ultimo escalon no vende**: para vender en un nivel se agrega un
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
  (confirmado por Santi), y dispara, a mercado, cuando el precio
  retrocede esa distancia desde el maximo. En Binance es la orden nativa
  (seccion 11). **La distancia se escribe sobre el precio** (D28), un 1% con
  cualquier apalancamiento, y tiene que caer en la grilla y en el rango del
  instrumento (DM2): si no, **la corrida no arranca**; no se redondea en
  silencio. Exige serie de 1 minuto (D7). En el recorrido de cuatro puntos: la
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
  parametro que puede faltar.
- **Stop.** Stop-market en reposo desde la vela de entrada. Su % es
  configurable por estrategia, con la regla de D8. El stop de una escalera no
  es esta pieza: va escrito en la entrada (D37).

Combinaciones que se rechazan. En el schema: mas de una orden en reposo del
lado favorable (`exit` y `trailing` a la vez: en spot stop y take profit solo
coexisten como un OCO de dos patas, D29); `levels` vacio o no creciente. En
`validate_run`, porque depende del instrumento: una distancia de trailing
fuera de la grilla o del rango. En `validate_data`, porque depende de los
datos: `trailing` en un instrumento que se resuelve por vela base.

Motivos de cierre de un round trip (catalogo `REASONS` de
`engine/records.py`): los del motor semilla (`sl`, `tp`, `signal`, `flip`,
`liq`, `end`) mas `floor` (el precio volvio a un piso de B o C), `floor_miss`
(regla 4), `tp_miss` (el take profit recolocado ya estaba pasado), `trail`
(disparo del trailing), `ratchet` (stop del trinquete) y `unprotected` (la
posicion quedo sin proteccion, D33; en backtest, solo por una pata adjunta
cruzada al llenar, D33 punto 6). El stop de una
escalera cierra con `sl`: es un stop loss como cualquier otro (D37).

Las unidades de todos los porcentajes de esta seccion estan en D28.

### D19. Compra spot por monto y entrada en perpetuo con colchon

El sizing se decide al cierre `T` y la orden llena en la apertura siguiente a
otro precio.

- **Spot:** las compras a mercado se mandan **por monto en quote**
  (`quoteOrderQty`, que spot admite en ordenes `MARKET`): la cantidad sale del
  precio del fill, redondeada hacia abajo al paso. El monto es el de la
  formula unica de DM4: `P / (1 + c)`, con `c` la comision **si se cobra en
  quote** y 0 si se cobra en el activo recibido. Monto mas comision nunca
  supera `P`, tambien con `fee_asset: quote` (una compra por el saldo entero
  dejaria el saldo negativo por la comision): es una propiedad con test, con
  comision en quote y en base. En spot no hay colchon: la compra por monto no
  depende del precio de la apertura.
- **USD-M** no admite monto en quote (su documentacion solo trae `quantity`):
  la cantidad se calcula al cierre con el nocional de DM4 sobre un presupuesto
  reducido por `entry_buffer_bps` (por defecto 50 bps). El colchon existe
  solo en USD-M. Si igual falta margen
  en la apertura, el venue rechaza (`INSUFFICIENT_MARGIN`) y queda en el
  registro; no se reintenta (la señal se perdio, como en vivo), y la
  proteccion y los escalones que viajaban con ella se cancelan (D29). El
  margen que cuenta es el del bolsillo del sleeve dueño, no el de la billetera
  entera (D35).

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
posicion que existe, y si paso liquida primero (D8). Los eventos de funding
durante el hueco se cobran igual (existieron).
El tope de participacion de D4.2 suma solo las velas que existen en su
ventana: despues de un hueco el tope es mas chico, que es lo conservador, y
si la ventana cae entera en el hueco es cero: la orden de mercado vence sin
llenar, y si era una entrada con proteccion adjunta, su proteccion y sus
escalones se cancelan (D29). La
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
realizado se mueven **por `quote_qty`** y no por el producto.

### D25. Comparacion con NautilusTrader: que se tomo y que no

Pedida por Santi (`docs/research/REPOS_EXTERNOS.md`, "Fase 2"). Es lectura de
su documentacion, no de su codigo: el proyecto es LGPL y no se copia nada.

| | Que hace este diseño | Motivo |
|---|---|---|
| **Se toma:** resolver con la vela mas chica | Las ordenes en reposo se resuelven con la vela de 1 minuto aunque la estrategia mire velas de 1h (D7) | Es el antecedente de la decision de Santi: confina el empate entre stop y take profit a un minuto y hace posible el trailing |
| **Se toma:** recorrer la vela en cuatro puntos | Con orden propio: primero el extremo adverso a la posicion (D7) | Una regla sola para stop, take profit, trailing y liquidacion |
| **No se toma:** el orden por defecto (apertura, maximo, minimo, cierre) ni la opcion adaptativa (`bar_adaptive_high_low_ordering`) | — | El defecto da el take profit antes que el stop en un largo (contra F4.7). La adaptativa es, por su propia documentacion, una heuristica sin precision establecida |
| **No se toma:** llenar contra el cierre de la misma vela una orden mandada desde `on_bar` | Llena en la apertura siguiente (F4.3) | Llenar al cierre que decide es el sesgo optimista que F4.3 corrige |
| **No se toma:** llenado de limites y slippage con probabilidad y semilla (`prob_fill_on_limit`, `prob_slippage`) | Deterministico: toca (optimista) o atraviesa por un margen (pesimista), D4.1 | Dos corridas iguales tienen que dar lo mismo sin depender de una semilla, y F4.10 pide comparar dos modos, no promediar sorteos |
| **No se toma:** repartir el volumen de la vela en cuartos entre los puntos | Tope de participacion contra una ventana anterior al fill (D4.2) | El reparto en cuartos no dice nada de la liquidez real, y la ventana anterior es causal |
| **No se toma:** el motor | — | Un segundo motor rompe la invariante 6 |

Sin verificar en su documentacion: como llena un stop cuando la vela abre mas
alla del nivel. Aca llena en la apertura (regla 1 de D7), que es M3 del motor
semilla.

### D26. El libro anota lo que informa el venue y se compara contra el en cada vela (F3.3, F3.4, F3.6)

**Aceptado por Santi.** El evento trae el flujo que informa el venue, y el
libro se compara contra el venue despues de cada vela.

| Alternativa descartada | Por que no |
|---|---|
| El libro recalcula los flujos desde cantidad y precio | Valida el libro contra si mismo: las dos invariantes leen la misma interpretacion del mismo evento, y un signo de funding invertido al traducir cierra las dos (1,788 USDT de diferencia que nada ve). Ademas F3.6 prohibe recalcular la comision, y en la Fase 5 cada diferencia de redondeo contra Binance seria error de reconciliacion |

Cinco partes:

- **a. Eventos con el flujo.** Cada ejecucion que informa el venue trae, y el
  evento del libro copia: el monto en quote (`quote_qty`), la comision y su
  activo, y en USD-M el PnL realizado (`realized_pnl`) y la variacion de
  margen (`margin_delta`). Es lo que Binance informa por ejecucion (visto en
  su documentacion): `myTrades` de spot trae `qty`, `price`,
  `quoteQty`, `commission` y `commissionAsset`; `userTrades` de USD-M trae
  ademas `realizedPnl`; `margin_delta` no viene por ejecucion y el adaptador
  de la Fase 4 lo deriva **[VERIFICAR]** como. Funding y liquidaciones son eventos propios, no atados
  a una orden. Con eso `invariants.flows(event)` es una **funcion pura del
  evento**: no lee el estado del libro.
- **b. Comparacion libro contra venue despues de cada vela, tolerancia cero.**
  Saldos por `(mercado, activo)` (libre mas bloqueado del lado del venue),
  y cantidad, margen **y nocional de entrada** por posicion (sin el nocional,
  una diferencia ahi apareceria recien en la proxima reduccion). Una
  diferencia corta la corrida con `ReconciliationError`. **Entra al loop como
  una pieza inyectada** (`Reconciler`), sin rama por modo: en backtest es
  `ExactReconciler`; la Fase 5 enchufa ahi la conciliacion contra Binance con
  tolerancia y halt (F3.8, F3.9) **sin tocar el loop** (restriccion 3).

  **Que verifica y que no.** El venue lleva su cuenta y el libro la suya,
  pero por la parte a el libro **copia** los montos que el venue
  informa. La comparacion verifica entonces el **transporte**: que la
  traduccion no cambie un monto ni un signo, que no se pierda ni se repita un
  evento, y que cada evento caiga en la billetera y en la posicion correctas.
  **No verifica el calculo**: si el venue calcula mal un monto y lo informa,
  el libro lo copia y las dos cuentas coinciden. Tampoco ve la atribucion
  entre sleeves, porque la interfaz del venue no conoce sleeves. El calculo
  se controla aparte, con tres cosas: las cotas del libro sobre lo que el
  venue informa (4.2), el oraculo que recalcula desde cantidad, precio, tasa
  y apalancamiento sobre el diario de cada corrida de test (`run_checked`,
  6.1) y las propiedades escritas al nivel del venue (6.1). La atribucion
  entre sleeves la cuidan el chequeo de dueño de D9 y la comparacion de la
  caja de cada sleeve contra el bolsillo del venue simulado en cada vela
  (D35).
- **c. Invariantes con contenido propio** (seccion 4.2, I6): posicion plana
  implica costo base y margen en cero; al cerrar un viaje de USD-M, su
  realizado es la suma con signo de los montos en quote de sus fills (en spot
  esa igualdad es la identidad de PnL restringida al viaje y no agrega nada);
  **el costo unitario solo se mueve como cada asiento permite** (un chequeo
  local por evento); todo saldo es multiplo de la precision de su activo.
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
  3 (`FASE_2_CORRECCIONES_DOCS.md`). El asiento de un ajuste **admitido** no
  esta escrito en este diseño: es de la Fase 5 (seccion 9).

Lo que el `ledger-auditor` marco **NO TOCAR** esta listado en el historial;
el implementador no lo cambia sin volver al diseño.

### D27. Una variante apalancada es operable, y se reporta con su gemela a 1x

**Decidido por Santi.** Una estrategia es la combinacion de indicadores y
parametros; **el
apalancamiento es una variante de esa estrategia**. Una variante apalancada es
operable (Santi la usaria "con cautela") si:

1. cumple la regla de distancia a liquidacion (D8); y
2. se reporta **siempre al lado de la misma regla a 1x**, con el mismo nivel
   de stop en precio.

El % de stop y el apalancamiento son parametros: el research puede probar
varios de cada uno, **con la grilla declarada antes de correr**.

Uso previsto (Santi; no cambia el motor): futuros en operaciones de hasta una
semana, a 1x o 2x; las que acompañan la tendencia mas tiempo cargan la
erosion por funding (D8), y la gemela muestra cuanto pesa.

**La gemela a 1x usa el mismo nivel de stop en precio**: las mismas
operaciones, cambia solo el tamaño. La arma el motor, como **una segunda
corrida con la config transformada**: cuesta una corrida mas (8.2) y pasa por
el mismo libro y las mismas invariantes.

| Alternativa descartada | Por que no |
|---|---|
| Reescalar los round trips de la corrida apalancada | Otra aritmetica de equity, fuera del libro, que no ve lo que cambia con el tamaño (nocional minimo, paso de cantidad, parciales) |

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

**Decidida por Santi: es la regla definitiva.** No tiene excepciones.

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
- **La traduccion se hace una sola vez, al construir la estrategia.**
  `engine.exits.margin_pct_to_price(pct, leverage, rule)` da `pct / L` con el
  redondeo de la fila 13 de DM1, y `build_strategy` la llama para cada
  porcentaje sobre lo puesto: los de las salidas, y la primera caida y el
  stop de una escalera. Las piezas del catalogo de salidas y la entrada en
  escalera reciben **fracciones de precio**: ni `ExitContext`, ni
  `ExitRule.attached`, ni `protection()`, ni `LadderEntry` llevan la unidad
  ni el apalancamiento. El apalancamiento es una constante de la config (D29),
  y hacerlo viajar en cada cierre de vela era indireccion sin uso. La gemela a
  1x (D27) usa esa misma funcion.
- **El nivel de activacion de la reaccion D se escribe sobre lo puesto**
  (confirmado por Santi): es el nivel de take profit que la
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
  deja polvo. En spot la cantidad es el saldo del activo cuantizado hacia
  abajo al paso (`quantize_qty`); si lo que queda es polvo lo dice
  `instruments.flat_after_fill`, la unica definicion. En USD-M existe nativo para
  `STOP_MARKET` **[VERIFICAR]**; en spot y en un limite lo emula el adaptador
  recolocando la lista al llegar cada fill (Fase 4).
- **Proteccion que nace con la entrada.** `OrderRequest.attached` lleva la
  lista de proteccion con niveles relativos al fill (`offset`) o absolutos
  (`level`: el stop de una escalera, D37); el venue la deja en reposo al
  llenar la entrada, en la misma vela (M3: la vela de entrada esta
  protegida). Si al colocarla el venue la rechaza, lo informa con un
  `VenueOrderUpdate` de esa lista y su motivo (D33). Una pata con `level` que
  ya quedo cruzada contra el precio del fill (`would_trigger_immediately`)
  se rechaza con `WOULD_TRIGGER_IMMEDIATELY`, como en Binance (D33).
- **Escalones atados a la proteccion** (D37). Los escalones de una escalera
  son ordenes de entrada en reposo que **agrandan** la posicion; uno que
  quedara vivo sin posicion podria llenar despues y abrir una posicion nueva
  sin proteccion. **Una sola regla, en el venue** (decidida por Santi):
  `linked_entries` (de `OrderList` y de `AttachedProtection`) nombra las
  ordenes de entrada que el venue cancela **cuando la posicion del
  instrumento queda plana, por cualquier causa** (una pata de
  la lista, una salida a mercado, una liquidacion por precio o por funding),
  **cuando la entrada que lleva la proteccion adjunta termina sin haber
  llenado nada** (vencida, rechazada o cancelada), y **cuando esa proteccion
  se rechaza al llenar la entrada** (una pata con `level` ya cruzada, D33).
  "Plana" es `instruments.flat_after_fill`, la misma funcion que usa el
  traductor del libro; dar vuelta una posicion son dos fills y pasa por
  plana, asi que no es otra causa. El motor no las cancela
  por su cuenta. El venue simulado lo hace en ese mismo punto del recorrido
  (regla 3 de D7) e informa cada una como un `VenueOrderUpdate` `CANCELED`
  con motivo `POSITION_GONE`. En Binance no existe nativo: el adaptador de la
  Fase 4 lo emula como contingencia declarada al recibir el evento, sin
  elegir nada (ejecuta lo que la lista nombro al mandarla), y un escalon que
  llenara en esa ventana sale como un fill mas, que el motor trata como una
  posicion sin proteccion (D33).
- **El apalancamiento es del simbolo, no de la orden.** Binance lo fija por
  simbolo. Queda un solo canal, `Venue.set_leverage`, y `OrderRequest` no
  lleva `leverage`. **Es fijo durante toda la corrida**: el apalancamiento de
  una estrategia es un numero de su config (DM4) y cada instrumento tiene un
  solo dueño (D9), asi que el loop lo manda **una vez, antes del primer
  tick**, para cada instrumento de USD-M, y el venue responde si quedo
  (`LeverageAck`). Si no queda, la corrida no arranca. El venue simulado rechaza un
  **cambio** (un valor distinto del vigente) mientras haya una posicion
  abierta u ordenes de entrada en reposo en ese instrumento, y un valor por
  encima del maximo del tramo. Que restricciones pone Binance a cambiar el
  apalancamiento con una posicion abierta queda **[VERIFICAR]**; el motor no
  lo intenta.
- **Lo que la interfaz no lleva**, porque es vocabulario del simulador o del
  motor y un adaptador real tendria que inventarlo: las fases de D7; el
  `OrderTag` (lo guarda el `OrderManager` por `client_order_id`); el precio
  de referencia del modelo, la marca de hueco de un fill y el maximo seguido
  por un trailing (tablas laterales del `SimulatedVenue`); la duracion de la
  serie de resolucion; y las transferencias entre billeteras (ninguna pieza
  las dispara; el evento `Transfer` del libro queda, porque F3.2 lo pide).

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

**Decidido por Santi:** el test del warmup del PSAR lento entra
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
   error al cargar la config** (decidido por Santi), no un valor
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

Limite declarado: los warmups de los indicadores con memoria (EMA, RSI, ATR,
ADX) garantizan convergencia a 1e-4 relativo, no bit a bit. El test compara
**decisiones**, que dan igual salvo un indicador a menos de esa tolerancia de
su umbral justo en una vela; si aparece, es lo que le pasaria al vivo: se
analiza el caso y no se relaja la comparacion.

### D31. `quantstats` como referencia externa de las metricas

**Decidido por Santi:** entra como paso de esta fase (paso 11),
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

### D32. Ruina

El motor semilla termina la corrida cuando un trade deja el equity en cero o
menos. El motor nuevo lo dice asi: si hay cuotas emitidas y la valuacion
mark-to-market de la cuenta al cierre de una vela es **menor o igual a cero**
(`cuotas > 0 y equity <= 0`), la corrida termina ahi
(`LoopOutcome.ruined_at`), sin aplicar los aportes que faltaban, y el
resultado lo marca. Es un resultado, no un error. Sin esta regla, el aporte
siguiente dividiria por un valor cuota de cero. El capital inicial se asienta
antes de la primera valuacion (D15), asi que la condicion nunca se evalua con
la cuenta todavia vacia. Con margen aislado la perdida de una posicion esta
acotada por su margen, asi que la ruina de la cuenta es rara; lo que si pasa
es que **un sleeve** se quede sin caja: ahi el tamaño da cero (queda
en el registro, `SLEEVE_WITHOUT_CASH`), y si un evento lo dejara en negativo
es `InvariantViolation` (D10).

### D33. Una posicion que queda sin proteccion sale a mercado

**Decidido por Santi.** La interfaz del venue promete cuatro cosas que el
simulador hace atomicas y Binance no: el reemplazo de una lista (dos llamadas
en vivo), "una cancela a la otra" en USD-M, `close_position` en spot y en una
pata limite, y la proteccion adjunta colocada al llegar el fill. Que hacer con
una posicion que quedo sin proteccion es una **decision**, no plomeria: si
vive en el adaptador es la copia "solo vivo" que prohibe la invariante 6, y el
simulador nunca la ejercita.

1. **El adaptador nunca decide.** Regla escrita en `venue/base.py` para todo
   venue: una operacion que no termina bien sale como un ack o un
   `VenueOrderUpdate` con su motivo. Ningun venue reintenta, recoloca ni
   cierra una posicion por su cuenta. (Cancelar los `linked_entries` no es
   decidir: ejecuta lo que la lista nombro al mandarla, D29.)
2. **La interfaz enumera los tres resultados de un reemplazo de lista**
   (`ReplaceOutcome`): `REPLACED`; `REJECTED_OLD_INTACT` (la nueva no entro y
   la vieja sigue en reposo); `REJECTED_OLD_LOST` (la nueva no entro y la
   vieja ya no esta).
3. **La reaccion vive en el motor**, en `engine/orders.py`, compartido con el
   vivo. El `OrderManager` sabe que proteccion deberia tener cada posicion.
   Una posicion queda **sin proteccion** cuando: un reemplazo termina en
   `REJECTED_OLD_LOST`; la proteccion adjunta de una entrada viene rechazada;
   una lista de proteccion aparece cancelada o vencida sin que el motor lo
   haya pedido; o llena una orden de entrada sobre una posicion cuya lista ya
   no existe (la carrera de los escalones en vivo, D29). En cualquiera de esos
   casos emite una **salida a mercado, con motivo propio (`unprotected`)**,
   por el mismo camino que `floor_miss`: sale en una decision y llena en la
   apertura siguiente. **Reacciona en el tick siguiente al hecho** (D7): si el
   motor se entera por un evento del `poll`, la salida va en la decision de
   ese mismo tick; si se entera por el ack de un reemplazo, que llega despues
   de decidir, en la decision del tick siguiente. `orders.due` corre en todo
   tick (D6), pero el reloj marca cierres de vela base: con una sola
   estrategia, el tick siguiente es su proxima vela. **Se declara**: en vivo
   la posicion queda sin stop hasta una vela base, mas lo que tarde en llenar
   la salida. Acortarlo pediria un tick de vivo ante el evento de orden (la
   puerta de D6, Fase 6) o el segundo reloj de la seccion 9.
4. Con `REJECTED_OLD_INTACT` la posicion sigue protegida por la lista vieja:
   no hay salida. Queda en el registro (`stop_move_rejected`), el catalogo de
   salidas **no da el nivel por movido** (D18, regla 3) y lo vuelve a evaluar
   en el cierre siguiente.
5. **Los tests usan un venue envoltorio** (`FaultyVenue`, en
   `tests/helpers_engine.py`): finge la falla del reemplazo (con la vieja
   intacta y con la vieja perdida) y el rechazo de la proteccion adjunta. No
   agrega superficie en produccion.
6. **Una pata adjunta ya cruzada al llenar la entrada (decidido por Santi:
   como Binance).** Una pata con `level` (el stop de una escalera, D37) tiene
   su nivel fijado con el cierre de la decision, y la inicial llena despues,
   en la apertura. Si un salto la deja del otro lado del fill (con un hueco y
   `on_gap: allow`, D20, o un salto mayor que la distancia al stop), el venue
   rechaza la proteccion con `WOULD_TRIGGER_IMMEDIATELY` (el `-2021` de
   Binance) y en ese mismo punto cancela sus `linked_entries`: es una causa
   mas de la regla unica de D29, no otra regla. El motor ve la proteccion
   rechazada y sale a mercado con motivo `unprotected` en la decision
   siguiente, como en vivo; el `OrderManager` lo cuenta con su causa propia,
   `protection_crossed_at_fill`, separada de `unprotected`.

| Alternativa descartada | Por que no |
|---|---|
| Que el stop ya cruzado llene en la apertura, como un stop en reposo que salta (regla 1 de D7) | Backtest y vivo harian cosas distintas (invariante 6): en Binance la pata se rechaza. Y los escalones llenarian en esa misma vela: en la escalera de la tabla de Santi a 5x, con apertura en 90 y stop en 91,06, se pierde el 35,46% de lo puesto con motivo `sl` |
| Rechazar la proteccion y dejar vivos los escalones | Agrandan, en la misma vela, una posicion que el motor va a cerrar sin stop |

**En las corridas de backtest esto se dispara por una sola causa, y no se
simulan fallas de Binance.** El venue simulado reemplaza de forma atomica;
"un stop dispararia al instante" es un solo predicado que usan la decision y
el venue (D18, regla 4); una pata adjunta con `offset` queda del lado
correcto del fill por construccion, y la unica que puede quedar cruzada es
una con `level` (punto 6); y los escalones se cancelan en el mismo punto en
que la posicion queda plana, la entrada termina sin llenar o su proteccion
se rechaza (D29). El chequeo comun de los tests exige que el contador
`unprotected` sea cero en toda corrida con el venue simulado sin envolver
(6.1): si aparece, es un error del motor. `protection_crossed_at_fill` no
entra en esa exigencia: es un camino de mercado legitimo. Que queda para la
Fase 4: traducir las respuestas de Binance a esos tres resultados y a
`VenueOrderUpdate`, con tests contra testnet.

### D34. El rebalanceo vende primero y compra en la vela siguiente (FM.4)

**Decidido por Santi:** el rebalanceo primero vende. La compra se manda **en
la siguiente vela disponible**, con la caja real que dejo la venta. Si la
compra no entra, se reintenta en la vela siguiente, con tope de reintentos;
agotado el tope, el rebalanceo queda incompleto y anotado hasta la proxima
fecha del calendario. **Dueño unico: la cartera.** No agrega nada al loop: el
tick tiene una sola pasada (D7) y la cartera compra en su decision siguiente,
cuando el libro ya tiene las ventas.

| Alternativa descartada | Por que no |
|---|---|
| Dimensionar la compra al cierre con el producido estimado de las ventas, con colchon y reintento | No es "con la caja real", y tiene dos dueños para el reintento |
| Una orden contingente en el venue ("compra con lo que entre de aquella venta") | Binance no la tiene: seria el venue decidiendo |
| Una segunda ronda dentro del mismo tick (un segundo `poll`, otra decision, la compra en la misma apertura que la venta) | Descartada por Santi: un protocolo entero en el loop para ganar una vela en un rebalanceo trimestral |

**La cartera, en tres tiempos**, cada uno en la decision de un tick distinto
de la cartera (al cierre de su vela base, D6). La etapa la decide la cartera,
y guarda en su estado los pesos del rebalanceo en curso: la compra usa los
mismos pesos que la venta aunque una condicion `when` cambie entre las dos.

1. **Venta, al cierre `T`.** Con el calendario vencido y tenencias en la
   cartera, emite `RebalanceSell(strategy_id, weights)`. `risk.plan` calcula
   las cantidades objetivo autofinanciadas (`risk.rebalance_targets`) con los
   precios de ese cierre y manda **solo las ventas**, que llenan en la
   apertura siguiente. Si no hay nada que vender, no manda nada y la compra
   sale igual en la vela siguiente. Sin tenencias (la primera compra desde
   caja) la cartera emite directamente la compra del paso 2.
2. **Compra, al cierre de la vela siguiente.** El `poll` de ese tick ya trajo
   los fills de las ventas y el libro los tiene. La cartera ve que sus ventas
   no estan abiertas (`ctx.orders`) y emite `RebalanceBuy(strategy_id,
   weights, budget=None)`. `risk.plan` **vuelve a calcular** con las
   tenencias, la caja real y los precios de **ese** cierre, y manda **solo
   las compras**, por monto (D19): lo que le falta a cada activo para llegar a
   su peso. Si lo que falta no entra en la caja disponible, todas las compras
   se achican en la misma proporcion. Monto mas comision nunca supera la
   caja: una compra de rebalanceo **no se rechaza por saldo**. Si las ventas
   todavia estan abiertas (despues de un hueco de datos, o en vivo por una
   demora), la cartera espera un tick mas; eso no cuenta como reintento.
3. **Control, un tick despues.** Si las compras llenaron, el rebalanceo queda
   hecho. Si una **no entro** (volvio rechazada, o lleno parcial por el tope
   de participacion), la cartera la vuelve a pedir en esa decision,
   recalculada con la caja real: es un **reintento**, y hay a lo sumo
   `max_buy_retries` (en el YAML de la cartera), uno por vela.

- **Agotado el tope**, el rebalanceo se cierra incompleto: queda en el
  registro (`REBALANCE_INCOMPLETE`), lo que no se pudo invertir queda en caja
  y la cartera espera la proxima fecha del calendario (decidido por Santi).
- El rebalanceo no se da por hecho hasta que las compras llenaron o se cerro
  incompleto: recien ahi corre la fecha para el calendario y se repone la
  reserva.
- Una venta que lleno parcial por el tope de participacion no se vuelve a
  pedir: la compra parte de lo que realmente hay, y la deriva se anota.
- **Las otras compras de una cartera** (un tramo de la reserva, la compra
  periodica de un aporte) son `RebalanceBuy` con `budget`: el monto a
  invertir, repartido por los pesos; sin venta previa.

El `OrderManager` no sabe de rebalanceos: lleva las ordenes y sus resultados
para todas las estrategias (las de una cartera con `OrderTag.complement =
"none"`), y la cartera los lee por `ctx.orders`. La etapa, los reintentos y la
ultima fecha hecha son estado de la instancia de la cartera. En vivo un
rechazo llega en el ack y en backtest como evento; los dos entran al
`OrderManager` por el mismo manejador.

**Es el mismo codigo en backtest y en vivo, y no es una aproximacion:** en
vivo la compra tambien sale en el cierre de la vela siguiente. Con velas
diarias, la plata de la venta queda un dia sin invertir en cada rebalanceo.
Cada resultado de una cartera lo declara (`RunResult.declarations`).

**El desfase tiene un costo que se puede escribir.** Entre la venta y la
compra, la caja de la compra no esta en el activo que se va a comprar: la
cartera gana o pierde, contra un rebalanceo de un solo golpe, `monto de la
compra x retorno de ese activo en la vela del desfase`. Con un rebalanceo
trimestral que rota 3% de la cartera y un movimiento de 2% ese dia, es 0,06%
de la cartera (la formula cerrada coincide con una simulacion sintetica, al
redondeo). No tiene signo fijo. Por eso el criterio de aceptacion de la
cartera 50/50 contra `rebalanced_portfolio` se comprueba con el desfase
declarado (6.4, correccion 16a).

### D35. El venue simulado lleva la caja por bolsillo: modelo de subcuentas (D10)

La regla del funding que agota el margen nombra "la caja libre **del
sleeve**" (D8), y la interfaz del venue no conoce sleeves: Binance tiene un
saldo por billetera. Lo mismo pasa con los rechazos por saldo y por margen:
con dos sleeves en una billetera, un venue que mira la billetera entera
aceptaria una orden usando caja del otro sleeve y la corrida moriria despues
por I3 en un camino legitimo de mercado. **El venue simulado lleva su caja
partida por bolsillo, uno por sleeve: modela cada sleeve como una subcuenta.**

| Alternativa descartada | Por que no |
|---|---|
| El venue usa el saldo libre de la billetera entera | Con dos sleeves en la misma billetera, el excedente del funding de uno sale de la caja del otro: el libro lo ve como un sleeve en negativo y corta la corrida |
| Prohibir que dos sleeves compartan una billetera | Los sleeves se definen por perfil, no por mercado (`ROADMAP.md`): los dos pueden operar spot |
| Que el venue le pregunte al libro la caja del sleeve | El venue no lee el libro (D26), y dentro de un `poll` el libro va atrasado respecto del venue |

- `SimulatedVenue(..., pockets=...)` recibe de que bolsillo es cada
  instrumento. La composicion lo sabe por D9 (un instrumento, un dueño, un
  sleeve), y el calendario de aportes ya trae las partes por sleeve (D15).
  Con eso todo flujo de la moneda de la cuenta tiene bolsillo: aportes,
  fills, comisiones, funding, liquidaciones. El venue aserta despues de cada
  movimiento que la suma de sus bolsillos es la billetera.
- El venue usa el bolsillo para tres cosas: rechazar por saldo insuficiente,
  rechazar por margen insuficiente, y cubrir el excedente del funding (D8).
  Lo que el bolsillo tiene libre excluye los margenes de sus posiciones y lo
  bloqueado por sus ordenes en reposo. Un rechazo que existe solo por el
  bolsillo (la billetera entera lo habria aceptado) se cuenta aparte,
  `pocket_rejections`, y el resultado lo declara.
- **No esta en la interfaz.** `balances()` sigue informando el total por
  billetera, que es lo que Binance informa. Los bolsillos son del simulador,
  como el tope de participacion.
- **La atribucion se controla en cada vela de toda corrida:** el conciliador
  que arma `engine.backtest.run` (`PocketReconciler`) envuelve al exacto y
  ademas compara la caja de cada sleeve en el libro
  (`Book.sleeve_balance`) contra el bolsillo del venue
  (`SimulatedVenue.pocket_balances()`); una diferencia es
  `ReconciliationError` en la vela en que aparece. Son dos implementaciones
  separadas, y la comparacion por billetera no ve esa atribucion. Es
  construccion: el loop recibe un
  `Reconciler` y no se entera.
- **En vivo Binance no separa**: con dos sleeves en una billetera puede
  aceptar una orden o cobrar un funding con caja que el libro le atribuye a
  otro sleeve, y lo que el simulador rechaza por bolsillo, Binance lo acepta.
  Es una diferencia de resultado, no de plomeria: tracking error justo en las
  corridas con varios sleeves. **Que se hace en vivo queda para antes de la
  Fase 4** (seccion 12); hoy solo se declara en toda corrida con dos sleeves
  en una billetera.

Con un solo sleeve (el caso del research) hay un solo bolsillo y nada cambia.

### D36. El tamaño se declara: no hay predeterminado silencioso

**Decidido por Santi:** `fixed_fraction` con `fraction: 1` (todo el capital de
la estrategia) sirve para reproducir el exploratorio 1, pero no puede ser un
predeterminado silencioso: en vivo seria el sleeve entero. **`sizing` es
opcional y sin valor por defecto en la estrategia; la corrida puede declarar
`default_sizing`; si no lo dice ninguna de las dos, la corrida no arranca.**

| Alternativa descartada | Por que no |
|---|---|
| `sizing` con valor por defecto `fixed_fraction`, `fraction: 1` | Descartada por Santi |
| `sizing` obligatorio en el YAML de cada estrategia | Rompe `config/strategies/dev_smoke.yaml` y cada celda del pre-registro, que no lo tienen y tienen que seguir cargando igual |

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

**Decidida por Santi.** Se configura como los bots de DCA de Binance, con
seis parametros, mas su stop:

| Parametro (como lo nombra el bot) | Campo | Unidad |
|---|---|---|
| % de caida hasta el primer escalon | `step_pct` | **Sobre lo puesto** (D28): en precio, dividido por el apalancamiento |
| Multiplicador de la distancia | `step_multiplier` | El paso `i` es `step_pct x step_multiplier^(i-1)`. Con 2% y 1,5: 2%, 3%, 4,5%... |
| Cantidad maxima de escalones | `max_rungs` | Entero. **Tope duro.** No cuenta la orden inicial |
| Valor de la orden inicial | `initial_order` | **Peso relativo** dentro de la operacion |
| Valor de la orden de escalon | `rung_order` | Peso relativo (el del primer escalon) |
| Multiplicador del tamaño | `size_multiplier` | El escalon `k` pesa `rung_order x size_multiplier^(k-1)`. Con 10 y 1,5: 10, 15, 22,5... |
| Stop de la escalera | `stop_pct` | Sobre lo puesto en **la operacion completa**. Obligatorio siempre |

**Tamaños: pesos, no montos.** La operacion entera recibe su parte del
capital de la estrategia, el tamaño de siempre (`sizing.fraction`, DM4), y ese
presupuesto se reparte entre la orden inicial y los escalones segun los pesos
normalizados. El ejemplo de Santi: inicial 10, escalon 10, multiplicador 1,5,
cinco escalones:

| Orden | Peso | Parte de la operacion | Con una operacion de 150 (15% de un capital de 1.000) |
|---|---|---|---|
| Inicial | 10 | 7,05% | 10,57 |
| Escalon 1 | 10 | 7,05% | 10,57 |
| Escalon 2 | 15 | 10,57% | 15,86 |
| Escalon 3 | 22,5 | 15,86% | 23,79 |
| Escalon 4 | 33,75 | 23,79% | 35,68 |
| Escalon 5 | 50,625 | 35,68% | 53,52 |
| Suma | 141,875 | 100% | 150,00 |

**La ultima orden sola es el 35,7% de la operacion**: mas de un tercio entra
en el peor precio, que es el punto de mayor exposicion. El motor no lo
suaviza. El reparto es exacto: cada orden recibe `money.split` del
presupuesto y la ultima se lleva el resto. Cada parte es el presupuesto `P_k`
de esa orden (DM4: lo puesto mas la comision de entrada); su nocional es
`P_k / (1/L + c)`. Los montos fijos pueden entrar mas adelante (seccion 9).

**Distancias: sumadas desde el precio de la orden inicial.** No se encadenan
sobre el precio del escalon anterior. Con `P0` el precio de referencia, `s` el
signo del lado y `L` el apalancamiento:

```
paso_i    = step_pct x step_multiplier^(i-1)
escalon_k = P0 x (1 - s x (paso_1 + ... + paso_k) / L)
```

`P0` es el cierre de la vela de la decision: la orden inicial es a mercado y
llena en la apertura siguiente, pero los escalones y el stop viajan en el
mismo envio, asi que sus niveles se fijan con el precio que se conoce al
decidir. **Se declara:** si la inicial llena con un salto o con slippage, la
perdida al stop con la escalera llena pasa `stop_pct` en
`peso inicial / suma de pesos x L x salto` (a 5x, con un salto de 2% en
contra, 0,70 puntos). Si el salto pasa el stop, la proteccion se rechaza al
llenar la inicial, los escalones se cancelan y la operacion sale (D33,
punto 6).

**Unidad de las caidas: sobre lo puesto, igual que el stop.** En precio, cada
paso se divide por el apalancamiento; a 1x no cambia nada. En el largo, una
escalera valida a 1x lo es con cualquier apalancamiento (6.895 combinaciones,
cada una a 2x, 3x, 5x, 10x y 20x). **En el corto no:** en un barrido de 54.085
escaleras hubo 1.307 validas a 1x que dejan de serlo con mas apalancamiento
(corto con 8%, multiplicador 1,25, cinco escalones, pesos 10 y 20,
multiplicador de tamaño 1,5 y stop de 20%: a 2x el stop queda en 1,3272 y el
ultimo escalon en 1,3283, con `P0 = 1`). `build_strategy` las rechaza como a
cualquier otra.

**El stop de la escalera es un stop loss como cualquier otro.** Es el % de lo
puesto en la **operacion completa** (con la escalera llena) que se acepta
perder. Su nivel sale del precio medio de la escalera llena:

```
precio_medio_lleno = suma de pesos / suma de (peso_k / escalon_k)        (el escalon 0 es P0)
stop               = precio_medio_lleno x (1 - s x stop_pct / L)
```

- Si el precio llega al stop con la escalera llena, se pierde `stop_pct` de
  todo lo puesto, como con un stop comun. La regla de distancia (D8) se mide
  sobre la operacion completa, no orden por orden.
- **Tiene que quedar mas alla del ultimo escalon** (debajo, en un largo); si
  no, la escalera no se puede armar y la corrida no arranca.
- **La escalera siempre lleva stop** (regla del roadmap), tambien a 1x, donde
  no hay tope. Cierra con el motivo `sl`.
- El take profit va sobre el precio medio de lo que este lleno, escrito sobre
  lo puesto como todo take profit (D28).

La tabla (2% y multiplicador 1,5, cinco escalones, los pesos de arriba, precio
inicial 100, stop de 30%), verificada con un prototipo:

| | Escalones | Precio medio lleno | Stop | Ultimo escalon menos stop |
|---|---|---|---|---|
| 1x | 98,00 / 95,00 / 90,50 / 83,75 / 73,625 | 83,50 | 58,45 | 15,18 |
| 2x | 99,00 / 97,50 / 95,25 / 91,88 / 86,81 | 92,03 | 78,23 | 8,59 |
| 3x | 99,33 / 98,33 / 96,83 / 94,58 / 91,21 | 94,74 | 85,27 | 5,94 |
| 5x | 99,60 / 99,00 / 98,10 / 96,75 / 94,725 | 96,87 | 91,06 | 3,67 |

(Dos niveles caen justo en medio centavo, 73,625 y 94,725. El motor cuantiza
el nivel de un escalon al tick, hacia el lado adverso, fila 15 de DM1: con
tick de 0,01 son 73,62 y 94,72.) **En corto es el espejo**: los escalones van
por encima de la referencia y el stop por encima del ultimo; la aritmetica se
escribe una vez, sobre el signo del lado.

**Como se manda.** Al cierre de la decision el riesgo fija todo: los niveles
y, con el presupuesto de la operacion repartido por los pesos, el nocional y
la cantidad de cada orden (`nocional / nivel`, cuantizada). En el mismo envio
van la orden inicial, a mercado, con su proteccion adjunta; y los escalones,
como limites de entrada en reposo. La proteccion lleva el stop de la escalera,
con nivel absoluto y `close_position`, y el take profit si la estrategia lo
tiene; y nombra los escalones en `linked_entries`, asi que el venue los
cancela cuando la posicion queda plana por cualquier causa o la inicial
termina sin llenar (D29). Cuando un escalon llena, al cierre de esa vela base
el catalogo de salidas recoloca el take profit sobre el precio medio nuevo
(D18, reaccion A). Los niveles y los tamaños no se recalculan cuando llena
cada escalon. El resultado muestra, por operacion, cuantos escalones llenaron
y cuanto quedo puesto.

**El capital queda reservado desde ese envio.** Los escalones en reposo
bloquean en el venue el quote de la compra (spot) o el margen de la orden
(USD-M). Lo reservado por la escalera para el resto del sleeve
(`OrderManagerView.reserved`) es la suma de los presupuestos `P_k` de los
escalones pendientes, con la comision a la tasa taker, y el bolsillo del
venue excluye ese mismo monto de su caja libre: asi otra entrada del sleeve
no puede tomar la comision de un escalon, y el fill de un escalon (que no se
rechaza: es una orden en reposo) nunca deja el bolsillo negativo. **Un limite
que llena por salto en la apertura cobra como taker** (decision de este
diseño, conservadora; como cobra Binance en ese caso **[VERIFICAR]**); dentro
de la vela cobra como maker.

**Una escalera entra entera o no entra.** Si alguna de sus ordenes queda bajo
el nocional minimo o la cantidad minima del instrumento, la entrada se saltea
entera (`BELOW_MIN_NOTIONAL`); no se manda una escalera a la que le falta un
escalon. **Con capital chico esto muerde, y se declara:** las ordenes mas
chicas son la inicial y el primer escalon, el 7% de la operacion cada una. En
el perpetuo de BTC, con nocional minimo de 100 USDT, la operacion entera
necesita un nocional de unos 1.420 USDT (473 puestos a 3x) para que esa
escalera entre.

**El nivel del stop viaja en la intencion de entrada**, no en una pieza del
catalogo de salidas: una pieza de salidas no recibe ni los escalones ni el
precio de referencia. `EntryPlan.protect` lo calcula y lo agrega como pata
adversa a la proteccion que armo el catalogo, y el `EntryIntent` lo lleva.
Con escalera el schema prohibe una pieza `stop` suelta en `exits`, asi que la
pata adversa tiene una sola fuente.

**Escalera a medio llenar** (decidido por Santi). El principio: **el stop
nunca puede quedar despues de la liquidacion**, tampoco cuando no llenaron
todos los escalones. El margen aislado crece con cada escalon (`M = N / L`),
asi que la liquidacion de la posicion parcial es
`precio medio x (1 - s/L) / (1 - s x mmr)` y se mueve en un solo sentido
mientras llenan escalones (baja en el largo, sube en el corto). Por eso "en
ningun estado intermedio la liquidacion queda antes que el stop" equivale a
mirar **la orden inicial sola**, y eso es geometria: depende de los pesos, las
caidas, `L` y `mmr`, no del precio.

- **Se verifica una vez, al construir la estrategia.** `build_strategy` le
  pasa a `LadderEntry` la razon entre la liquidacion de la orden inicial sola
  y su precio (`margin.liquidation_ratio`, con el primer tramo del
  instrumento); el constructor levanta `EntryPlanError` si esa liquidacion no
  queda estrictamente mas alla del stop, y la corrida no arranca. Corre
  tambien a 1x en corto (que liquida a +99,2%: con un `stop_pct` mayor que
  cerca de 80% la liquidacion de la inicial sola llegaria antes que el stop);
  a 1x en largo no hay liquidacion. Un estado intermedio tiene un nocional
  menor, asi que su tramo es igual o menor, y la conclusion no cambia con
  tramos (`cum` hace la liquidacion continua entre tramos).
- **`risk.plan` la vuelve a verificar al armar cada entrada**, como red, con
  el tramo real; si no pasa, la entrada se saltea entera
  (`LIQUIDATION_DISTANCE`).
- **Donde muerde:** en el largo, desde caidas que suman cerca de 75% de lo
  puesto con casi todo el peso en el ultimo escalon; en el corto antes, desde
  cerca de 64%. En la tabla de Santi sobra.

Por estado, para la tabla de arriba en largo con el primer tramo real de BTC
(`mmr` 0,40%): precio medio de lo que hay / liquidacion / lo que el precio
encuentra antes.

| Escalones llenos | Puesto (de 141,875) | 2x | 3x | 5x |
|---|---|---|---|---|
| 0 (solo la inicial) | 10 | 100,00 / 50,20 / escalon en 99,00 | 100,00 / 66,93 / escalon en 99,33 | 100,00 / 80,32 / escalon en 99,60 |
| 1 | 20 | 99,50 / 49,95 / 97,50 | 99,67 / 66,71 / 98,33 | 99,80 / 80,16 / 99,00 |
| 2 | 35 | 98,63 / 49,51 / 95,25 | 99,09 / 66,33 / 96,83 | 99,46 / 79,88 / 98,10 |
| 3 | 57,5 | 97,28 / 48,84 / 91,88 | 98,19 / 65,73 / 94,58 | 98,92 / 79,45 / 96,75 |
| 4 | 91,25 | 95,21 / 47,80 / 86,81 | 96,83 / 64,81 / 91,21 | 98,11 / 78,80 / 94,725 |
| 5 (llena) | 141,875 | 92,03 / 46,20 / **stop en 78,23** | 94,74 / 63,42 / **stop en 85,27** | 96,87 / 77,81 / **stop en 91,06** |

- Aun si la orden inicial queda sola hasta el stop, el stop (78,23 / 85,27 /
  91,06) esta antes que la liquidacion (50,20 / 66,93 / 80,32). En corto, del
  otro lado: a 5x, stop en 109,24 y liquidacion de la inicial sola en 119,52.
- **Lo que no se cumple en los estados intermedios es el factor 3.** Medida
  desde el precio medio de lo que hay, la liquidacion queda entre 2,2 y 2,8
  veces mas lejos que el stop en el largo y entre 2,09 y 2,72 en el corto
  (2,29 / 2,24 / 2,20 en el largo con solo la inicial), y 3,3 veces con la
  escalera llena. Es la consecuencia de medir el stop sobre la operacion
  completa, que es lo que Santi decidio.
- **Si el stop salta con la escalera a medio llenar**, se pierde menos que lo
  planeado: 3,1% del presupuesto de la operacion con solo la inicial; 6,1%
  con un escalon; 10,3%, 16,0% y 23,0% con dos, tres y cuatro; y 30% con la
  escalera llena (a 3x).
- **La erosion por funding llega antes con la escalera a medio llenar.** Con
  solo la inicial, la liquidacion llega al stop en 609 dias (3x, 0,01% cada
  8 h) y en 71 dias (5x, 0,05%), contra 766 y 91 de una entrada simple o de
  la escalera llena (D8). Los contadores `stop_rule_eroded` y
  `liq_before_stop` lo cuentan.

**El riesgo de la operacion completa, al armar la entrada** (`risk.plan`, con
las cantidades ya cuantizadas): con apalancamiento, `margin.check_stop` con la
escalera **llena** (la perdida realizada hasta el stop, tolerada hasta 31% de
lo puesto en la operacion completa, y el factor 3 con la cantidad, el
nocional, el margen y el tramo del total); y, a cualquier apalancamiento, el
stop ya cuantizado tiene que seguir estrictamente mas alla del ultimo escalon
cuantizado. Las dos comparaciones "mas alla" (la del constructor, sin
cuantizar, y esta) usan un solo predicado, `axes.is_beyond`. Si algo no pasa,
la entrada se saltea **entera**.

### D38. Compra escalonada por caida desde un maximo (FM.4)

**Decidido por Santi:** una estrategia de acumulacion que compra cada dia,
semana o mes un monto que depende de cuanto cayo el precio desde un maximo. El
ejemplo de Santi: maximo de BTC 100.000, compras semanales; sin caida (o si
sigue subiendo) compra 10 USDT, con 10% de caida 20, con 20% 30, y asi hasta
70 con 70%. El intervalo y los escalones se configuran. El maximo por defecto
se actualiza, y la config lo puede fijar en un nivel. La plata sale de una
reserva propia. No confundir con la escalera a la baja (D37), que agranda una
posicion dentro de una operacion.

**Decidido por Santi (2026-10-14):** el maximo que se actualiza es el de las
ultimas N velas diarias, con **N = 730 por defecto**, que cada config puede
cambiar, y **desde el primer dia** usa el maximo de las velas que haya, sin
esperar a llenar la ventana; y la reserva se alimenta con aportes dirigidos a
su sleeve y con plata movida desde otro sleeve durante la corrida (D39).

- **Es un `kind` propio, `drawdown_buy`**, solo spot y solo compra: nunca
  vende (lo que tiene se cierra solo con `liquidate_at_end`). La config es
  `DrawdownBuySpec` (seccion 3, `config/`) y la clase vive en
  `engine/portfolio.py`, porque usa los calendarios de la cartera.
- **Decide al cierre de su vela base, que es diaria** (D6): el timeframe es
  `1d`, fijo. El calendario de la cartera (`PeriodCalendar`, que suma `day` y
  `week`) dice en que cierres compra, con la etiqueta de la vela que cierra
  (seccion 10): `week` es la primera vela de cada semana ISO, `month` la
  primera de cada mes.
- **La caida sale en `prepare`, vectorizada, y `max` es una union por
  clave.** `max: {rolling_days: N}`, el valor por defecto con N = 730, usa la
  formula del indicador `drawdown_from_high` (paso 10) con `dd_window = N` y
  la ventana **parcial al arranque**: `close / max(high de las ultimas N velas
  diarias, o de todas las que haya si son menos, la que cierra incluida) - 1`
  (`rules._drawdown.drawdown_series` con `min_periods = 1`; el indicador la
  llama con `min_periods = N`). Mira solo velas cerradas, y `warmup()`
  devuelve lo que declara el plugin (`_warmup_drawdown_from_high` con esa
  ventana), no `N` escrito a mano: el vivo carga esa ventana entera (D30).
  **Backtest y vivo coinciden una vez que hay N velas diarias de historia**;
  antes solo existe el backtest (el arranque de la historia de datos: con BTC
  spot desde 2017-08 y N = 730, hasta 2019-08), y el simulador de vivo, que
  corta la ventana por la izquierda, ve en ese tramo las mismas velas que el
  backtest. `max: {level: x}` da `close / x - 1`, como un indicador, sin
  warmup. `build_strategy` elige por la clave en el catalogo
  `DROP_REFERENCES` (seccion 3, `portfolio.py`) un objeto con una sola forma
  de dar la caida, y `prepare` no tiene rama.
- **Las caidas y el nivel fijo son umbrales de decision, en `float`**, como
  `dd_pct` de `drawdown_below`, y se escriben sin comillas; los montos son
  dinero, en `Decimal` (D16). `config/` no esta en el escaneo de `float`
  (seccion 3, `domain/money.py`): no hace falta ninguna excepcion.
- **El escalon** (`drop_band`) es el ultimo `k >= 1` con
  `drawdown_reached(dd, drops[k])`, la primitiva de `rules/_drawdown.py` que
  usan tambien `drawdown_below` y `drawdown_above` (`dd <= -caida`): la
  comparacion existe una sola vez. Si ningun `k` la cumple (sin caida, o con
  el precio por encima del nivel fijo), es el 0. Con `dd` en `NaN` (un hueco)
  es `None`. `prepare` entrega el indice del escalon
  por vela y `decide` lo lee por la vista; el monto sale de la config, en
  `Decimal`.
- **Sin escalon no compra.** Con `None`, `decide` no emite nada, anota un
  `skip` con motivo `drawdown_buy_no_drop` y da el intervalo por pasado: un
  hueco no corre la compra a otro dia.
- **La compra es un `RebalanceBuy(weights={instrumento: 1}, budget=monto,
  min_fill=1)`**: una compra de mercado por monto en la apertura siguiente
  (D19, F4.3), sin pieza nueva en el riesgo. Lleva `complement = "none"`: un
  remanente por el tope de participacion no se vuelve a pedir.
- **La reserva es la caja del sleeve de la estrategia, en spot.** Una reserva
  propia es un sleeve propio: con otras estrategias en el mismo sleeve la
  caja es compartida y la ordena D4.4. Se alimenta con el capital inicial del
  sleeve, con los aportes que le tocan (por su peso, o dirigidos a el) y con
  la plata que la corrida mueve desde otro sleeve (D39).
- **Si la caja libre del sleeve no alcanza el monto, no compra.** Lo decide
  un solo lugar, `risk.plan`, que conoce la caja despues del orden de D4.4:
  con `min_fill = 1` una compra que no entra entera se saltea
  (`CASH_BELOW_MIN_FILL`, en `OrderPlan.skipped` y en el registro), tambien
  cuando otra estrategia del mismo sleeve gasto antes en el mismo tick. La
  estrategia no mira la caja: emite la compra y da el intervalo por pasado.
- **Nocional minimo.** `validate_run` rechaza un escalon cuya orden queda
  bajo el nocional minimo de la spec vigente al inicio de la ventana, con la
  misma funcion con la que `risk.plan` arma la orden (`risk.spot_buy_amount`:
  `P / (1 + c)` con la comision en quote, `P` con la comision en el activo
  recibido; D19). Si la spec cambia durante la corrida y una compra queda
  abajo, `risk.plan` la saltea (`BELOW_MIN_NOTIONAL`) y queda en el
  registro. Con la comision en el activo recibido (D11), lo que sale de la
  caja es exactamente el monto.
- **Estado de la instancia:** la ultima fecha del calendario. En vivo se
  pierde en un reinicio hasta la Fase 5, como el de la cartera (5.6).

| Alternativa descartada | Por que no |
|---|---|
| Una cartera con tramos de reserva | Un tramo es una fraccion de la reserva, no un monto; los tramos se superponen (con 20% de caida se dispararian los de 0, 10 y 20%) y cada banda pediria dos reglas; semanal y mensual no son `every_days`. Seria la cartera con dos formas en un modelo (DM3) |
| Maximo historico desde el primer dato | El backtest lo calcula con toda la historia y el vivo con su ventana: el mismo codigo da otro maximo (invariante 6, D30) |
| No comprar hasta llenar la ventana (`None` en las primeras N velas) | Santi: la estrategia compra desde el primer dia. Con 730 dias y BTC spot desde 2017-08 perdia las compras de 2017-08 a 2019-08, y el maximo parcial es el que veria un vivo con esa misma historia |
| La ventana parcial tambien en el indicador `drawdown_from_high` | Cambiaria cuando empiezan a decidir `drawdown_below` y `drawdown_above` (los tramos de una cartera), que Santi no decidio; `min_periods` es un numero en la unica formula, no una segunda formula ni una rama |
| Maximo desde el inicio de la operacion | Es estado que el vivo pierde en un reinicio hasta la Fase 5, y en vivo el inicio es el dia del despliegue, no un dato del mercado |
| Comprar lo que alcance | El monto deja de ser el del escalon y el resultado mezcla dos reglas; el resto suele quedar bajo el nocional minimo |
| Sumar lo no comprado al intervalo siguiente | Cambia la regla: un monto por intervalo, segun la caida de ese dia |
| `max: auto` con la ventana en un campo aparte | Una union disfrazada: una regla cruzada entre campos (obligatoria con `auto`, prohibida con un nivel) y una rama en `prepare` |
| La estrategia mira la caja libre antes de emitir | Dos fotos de la misma caja (antes del tick y despues del orden de D4.4) y dos reglas para la misma falta de caja: saltear o achicar segun quien gasto primero |
| Un miembro nuevo de la union de intenciones para la compra fija | Una pieza nueva en el riesgo para lo que `RebalanceBuy` ya hace; el dato `min_fill` saca la segunda copia de la caja sin un brazo mas en el despacho |

### D39. Aportes dirigidos y movimientos entre sleeves (FM.5, D10, D15)

**Decidido por Santi (2026-10-14):** un aporte puede ir dirigido a un sleeve,
y la corrida puede mover plata de un sleeve a otro mientras corre. Es como se
alimenta la reserva de una compra por caida (D38), y sirve para cualquier
sleeve.

- **Un aporte dirigido es un aporte con sus propios pesos por sleeve.**
  `account.contributions` admite uno o una lista; cada uno lleva `sleeves`
  (pesos que suman 1), y si no lo trae, el `RunSpec` lo completa al cargar
  con los pesos de los sleeves. Aportar todo a la reserva es `sleeves:
  {reserva: 1}`. El reparto sigue siendo uno solo (`split_cash`, D10): recibe
  los pesos del aporte, y dentro de cada sleeve reparte por sus billeteras
  como siempre. El capital inicial se reparte con los pesos de los sleeves.
- **Un movimiento entre sleeves** (`account.moves`) es un monto fijo en la
  moneda de la cuenta, de un sleeve a otro, dentro de una billetera que los
  dos tienen, con el mismo calendario que un aporte (mismos campos y la misma
  funcion de fechas). El calendario lo lleva al primer cierre de vela base
  posterior, como un aporte (D15), y lo arma como dos patas con su `ref`:
  la salida del sleeve origen y la entrada al destino.
- **Lo ejecuta el venue simulado, como una transferencia entre subcuentas**
  (D35): en la fase de caja de `poll`, despues de los aportes del mismo
  instante, mueve la plata del bolsillo origen al destino y emite dos
  `VenueCashMovement`, `withdrawal` y `deposit`, cada uno con el `ref` de su
  pata. La billetera no cambia. Si lo libre del bolsillo origen (D35) no
  alcanza el monto, no mueve nada: lo cuenta (`sleeve_moves_skipped`) y lo
  declara (**decidido por Santi**, 2026-10-14). Un movimiento programado
  contra un sleeve invertido es un caso normal de mercado, no un error del
  motor, y es la misma regla con la que el venue rechaza una orden por el
  saldo del bolsillo.
- **Un sleeve puede arrancar con peso 0** (**decidido por Santi**,
  2026-10-14) y vivir de aportes dirigidos y movimientos: `SleeveSpec.weight`
  es `>= 0`. Los pesos de los sleeves siguen sumando 1, asi que alguno es
  positivo. Un sleeve con peso 0 en un reparto no recibe nada, tampoco el
  resto del redondeo (D10). Hasta su primer aporte o movimiento no tiene
  eventos en el libro: lo que recorre los sleeves lee su caja con
  `Book.sleeve_balance` (cero) y no le pide `totals` ni `capital` a un
  sleeve que `Book.sleeves()` no trae. Las cuotas y el valor cuota son de la
  cuenta (D15): nada divide por el peso de un sleeve.
- **El libro no gana evento ni asiento.** El loop traduce las dos patas como
  traduce cualquier movimiento de caja (`translate.to_ledger`): un
  `Withdrawal` del sleeve origen y un `Deposit` al destino, en una sola alta
  atomica, con las cuotas del valor cuota del paso 6 de 5.2 (rescatadas hacia
  arriba, emitidas hacia abajo, D15). Las cuotas de la cuenta bajan a lo sumo
  1e-18 y el valor cuota no baja. `deposits_net` de cada sleeve registra lo
  que entro y salio, y la identidad de PnL por sleeve (I2) sigue cerrando.
- **`DecisionContext.deposits` es lo que entro a cada sleeve en el tick**:
  aportes y patas de entrada de un movimiento. Una cartera con
  `on_deposit: invest_by_weights` invierte tambien lo que le movieron.
- **En vivo** Binance no ve sleeves: un movimiento es solo del libro, y como
  se registra es de la Fase 5 (seccion 9).

| Alternativa descartada | Por que no |
|---|---|
| Un aporte dirigido como un campo `sleeve` y una rama en el calendario | Dos formas de repartir; con pesos por aporte el reparto sigue siendo uno |
| Un evento nuevo de transferencia entre sleeves en el libro | Un asiento mas en 4.2, y el bolsillo del venue no se enteraria sin una pieza fuera de la interfaz: la caja se moveria en dos lugares |
| Que el loop asiente el movimiento sin pasar por el venue | El libro y los bolsillos se moverian por caminos distintos, y `PocketReconciler` (D35) cortaria la corrida en la primera diferencia |
| Un movimiento por fraccion de la caja del sleeve | El monto dependeria del estado del sleeve en ese tick; un monto fijo es lo que se programa como un aporte |
| Sin caja libre en el origen, error de la corrida (como un sleeve en negativo, D10) | Santi eligio no mover: un sleeve invertido no es un error del motor |
| Sin caja libre en el origen, mover lo que haya libre | Cambia el monto que se programo |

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

- `domain` **no importa nada del proyecto**: ni `data.timeframes` ni
  `data.candles`. Tiene `types.py` (`Market`, `Instant`, `InstrumentId`),
  `money.py`, `account.py` (precisiones por activo y la foto de una cuenta: lo
  que comparten el libro y el venue sin conocerse) y `series.py` (las
  estructuras de datos de mercado que comparten venue y motor: `ExactBars`,
  `FundingSeries`, `CashSchedule`, y el protocolo `MarketTape`).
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

**Dentro de `engine`**, cada modulo importa de `engine` solo lo que dice su
fila (lo fija `test_engine_import_graph`):

| Modulo | Importa de `engine` |
|---|---|
| `records.py`, `clock.py`, `cash.py`, `feed.py` | Nada |
| `intents.py` | `records` |
| `axes.py` | `intents` (`LegPlan`, `LegTemplate`, `ProtectionTemplate`) |
| `exits.py` | `intents`, `axes`, `feed` (solo `MarketView`) |
| `risk.py` | `intents`, `axes`, `records`, `feed` (solo `MarketView`) |
| `orders.py` | `intents`, `records` |
| `translate.py` | `records` |
| `results.py` | `records` |
| `metrics.py`, `segments.py` | `results` |
| `strategies.py` | `intents`, `axes`, `exits`, `feed` |
| `portfolio.py` | `strategies` (la ABC), `intents`, `feed` |
| `build.py` | `strategies`, `portfolio`, `axes`, `exits`, `risk` |
| `validate.py` | `build`, `feed` (solo `InstrumentData`), `risk` (solo `spot_buy_amount`, D38) |
| `loop.py` | `strategies`, `feed` y `clock` (las ABC), `risk`, `orders`, `translate`, `records` |
| `twin.py` | `exits` (solo `margin_pct_to_price`) |
| `backtest.py` | Todos: es la composicion |

Lo que rompe el ciclo: los tipos que varios comparten (`Intent`, `ExitAction`,
`OrderPlan`, y las patas `LegPlan`, `LegTemplate` y `ProtectionTemplate`) viven
en `intents.py` y no en `strategies.py` ni en `axes.py`; el catalogo de
tipos de estrategia vive en `build.py`, no en `strategies.py`; y
`rebalance_targets` vive en `risk.py`, que es quien lo llama, no en
`portfolio.py`.

**Regla para todos los catalogos.** Un catalogo es un `Mapping`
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

`InstrumentId` vive aca y no en `venue`: es solo mercado y simbolo, y lo usan
el libro, el venue y el motor. El activo base y el quote, que el libro
necesita para mover saldos, viajan como campos del evento (`ledger/events.py`).

`Market` tiene dos valores. `config/schema.py` define el suyo como este mas
`tradfi_perp`, que el schema acepta desde antes (un test existente lo
parametriza) y que esta fuera del universo: lo rechaza `validate_run`, con un
mensaje propio, antes del primer tick.

### `domain/money.py` (F2.4, F3.5, FM.7, DM1)

Unico lugar que sabe redondear dinero.

```python
Amount: TypeAlias = Decimal
MONEY_CONTEXT: Final[Context]   # prec=40, traps: InvalidOperation, DivisionByZero, Overflow, FloatOperation, Inexact

class MoneyError(Exception)     # no hereda de ValueError

def money_context() -> AbstractContextManager[Context]:
    """`decimal.localcontext(MONEY_CONTEXT)`. Local al hilo: nunca muta el contexto global."""
def require_money_context() -> None
    """MoneyError si el contexto activo no es el del motor. Lo llama Ledger.append."""
def assert_clean_flags() -> None
    """MoneyError si el contexto de la corrida tiene levantada FloatOperation o Inexact."""

def from_scaled(value: int, exponent: int = -8) -> Amount:          # entero del store -> exacto. Exige type(value) is int
def to_scaled(value: Amount, exponent: int = -8) -> int:
    """Decimal -> entero en 10**exponent, exacto. MoneyError si `value` no es multiplo de esa unidad.
    Unica puerta de Decimal a entero: `int(nivel * 10**8)` trunca callado."""
def from_text(text: str) -> Amount:                                  # JSON/YAML como texto; rechaza exponentes raros y NaN
def from_config_number(value: int | float | str) -> Amount:          # D16: float por repr. Solo lo usa sr_aurum.config
def to_float(value: Amount) -> float:                                # unico borde de salida (D21)

class Rule(Enum):  # la regla de la tabla de DM1 (ultima columna), no el modo de decimal
    QTY = ...              # magnitud hacia abajo, al paso. Magnitud >= 0
    CHARGE = ...           # magnitud hacia arriba. Magnitud >= 0
    CREDIT = ...           # magnitud hacia abajo. Magnitud >= 0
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
nombre distinto y no una sola con un signo ambiguo.

`quantize`, `ratio` y `split` redondean a proposito y corren en un contexto
anidado propio, para que su redondeo no ensucie el de la corrida. Tres
cuidados:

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
atrapa y como se cubre:

| Agujero | Cobertura |
|---|---|
| `Decimal("0.1") == 0.1` devuelve `False` sin levantar; solo deja la bandera | `assert_clean_flags()` al final de `engine.backtest.run` y en el chequeo comun de los tests; los helpers propagan la bandera |
| Un producto que pasa de 40 digitos redondea callado | `Inexact` esta **atrapado** en el contexto de la corrida y en el producto intermedio de los helpers |
| `Decimal(str(x))`, `Decimal(int(x))`, `from_scaled(int(nivel_float))` lavan un `float` | `from_scaled` exige `type(value) is int`; el escaneo de abajo |
| `int(x)`, `math.floor`, `math.ceil`, `math.trunc`, `to_integral_value`, `%`, `divmod` y `//` sobre un `Decimal` truncan sin excepcion ni bandera (`round()` si levanta `Inexact`) | El escaneo de abajo los prohibe a todos; la unica puerta a entero es `to_scaled` |
| Fuera de `money_context()` no levanta nada y la precision es 28 | `Ledger.append` llama `require_money_context()`: tambien los tests del libro corren adentro |
| Un producto `int64` de numpy desborda callado | Los accesores de `ExactBars` devuelven `int` de Python; el volumen resampleado se verifica (D5) |

**El escaneo** (`test_no_float_in_money_paths`) prohibe, en `domain`, `venue`,
`ledger` y **todo** `engine` salvo el borde de salida a `float`
(`results.py`, `metrics.py`, `segments.py`): `float(`; `Decimal(` con un
argumento que no sea un literal de texto o entero; `round(`; `int(`; `//`;
el operador `%` (no el formateo de texto: el escaneo mira el arbol
sintactico); `divmod(`; `math.floor`, `math.ceil`, `math.trunc`;
`.to_integral_value(`; y `.quantize(`. Las excepciones son `domain/money.py`
(todas) y `domain/series.py` (`int(`, en los accesores de `ExactBars`).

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
    entry_notional: Amount           # nocional de entrada de lo que queda abierto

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
        """Recibe la duracion, no el nombre del timeframe: `domain` no importa `data.timeframes`."""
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
class CashPart:
    sleeve: str
    amount: Amount

@dataclass(frozen=True, slots=True)
class ScheduledCash:
    ref: str                  # "schedule:<n>:<market>"; el venue lo copia en su evento y el loop busca las partes con el
    at: Instant               # siempre un cierre de vela base; el capital inicial, la apertura de la primera vela
    nominal_at: Instant       # la fecha programada, para el registro
    market: Market            # un deposito, o una pata de un movimiento entre sleeves (D39); nunca un retiro de la cuenta
    asset: str
    amount: Amount            # total de esa billetera
    parts: tuple[CashPart, ...]   # por sleeve; suman `amount` exacto (D10). Las calcula engine/cash.py, una sola vez

@dataclass(frozen=True, slots=True)
class ScheduledMove:          # D39, paso 26c. Las dos patas tienen el mismo `at`, `market`, `asset` y `amount`
    out: ScheduledCash        # ref "move:<n>:out"; parts = (CashPart(origen, amount),). El venue la emite como withdrawal
    into: ScheduledCash       # ref "move:<n>:in";  parts = (CashPart(destino, amount),). El venue la emite como deposit

@dataclass(frozen=True, slots=True)
class CashSchedule:           # FM.5
    movements: tuple[ScheduledCash, ...]   # ordenados por `at`; los de un mismo aporte comparten `at`
    moves: tuple[ScheduledMove, ...] = ()  # D39, paso 26c; ordenados por `at`
    def by_ref(self, ref: str) -> ScheduledCash        # aportes y patas de los movimientos; KeyError si no esta

class MarketTape(Protocol):   # lo que el venue simulado necesita del mercado
    def bars(self, instrument: InstrumentId) -> ExactBars                 # vela base de la estrategia
    def resolution(self, instrument: InstrumentId) -> ExactBars           # la serie con la que se resuelven sus ordenes en reposo (D7)
    def funding(self, instrument: InstrumentId) -> FundingSeries | None
        """None: spot, o un perpetuo que la corrida nombra en `venue.no_funding` (D24)."""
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
    sea multiplo de la precision del quote. SpecError si no."""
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
    POSITION_GONE          # la orden reducia una posicion que ya no existe (se liquido antes, D8), o era un
                           # linked_entry de una posicion que quedo plana, de una entrada que no lleno o de una
                           # proteccion adjunta rechazada al llenar (D29)

def quantize_qty(spec: InstrumentSpec, qty: Amount) -> Amount                      # Rule.QTY
def quantize_price(spec: InstrumentSpec, price: Amount, rule: Rule, sign: int) -> Amount
def validate_order(spec: InstrumentSpec, qty: Amount, reference_price: Amount) -> None   # levanta OrderRejected
def validate_trailing(spec: InstrumentSpec, distance: Amount) -> None
    """La unica copia de "cuando se puede poner un trailing" segun el exchange: el instrumento lo admite y la
    distancia esta en su grilla y en su rango. TRAILING_OUT_OF_RANGE o UNSUPPORTED_ORDER_TYPE. La llaman
    validate_run y el venue. Que la serie de resolucion sea de 1 minuto es una limitacion del simulador: la
    verifican validate_data y SimulatedVenue (D7)."""
def is_unsellable(spec: InstrumentSpec, qty: Amount, reference_price: Amount) -> bool
    """¿Esa cantidad no se puede vender al precio dado? Bajo el paso, bajo la cantidad minima o bajo el nocional
    minimo. Pura. Es la unica definicion de "polvo"; la usa flat_after_fill."""
def flat_after_fill(spec: InstrumentSpec, remaining_qty: Amount, fill_price: Amount) -> bool
    """¿La posicion queda plana despues de un fill que la deja con `remaining_qty`? USD-M: si y solo si es cero.
    Spot: is_unsellable(spec, remaining_qty, fill_price). Pura. Es la unica definicion de "plana": la usan el
    venue simulado (linked_entries, D29) con su saldo total del activo (libre mas bloqueado, en spot), y
    translate.flat_after con la posicion del libro; las dos
    cantidades son la misma porque libro y venue se comparan en cada vela (D26)."""
```

### `venue/margin.py` (FM.2, F4.8, D8)

Aritmetica de margen aislado, compartida por el riesgo (para validar la regla
de distancia antes de mandar) y por el venue simulado (para liquidar). Una sola
copia de la formula, y **el unico lugar que conoce el tope de 30%, la
tolerancia de 31%, el factor 3 y la condicion "a 1x no se aplica"** (D8).

```python
MAX_STOP_OF_MARGIN: Final[Amount]          # 0.30: tope del stop escrito, sobre lo puesto (D8, punto 2)
STOP_TOLERANCE_OF_MARGIN: Final[Amount]    # 0.31: perdida realizada tolerada con el nivel ya en el tick (D8, punto 3)
LIQUIDATION_FACTOR: Final[int]             # 3: distancia del stop x 3 <= distancia a la liquidacion

class StopCheck(Enum): NOT_APPLICABLE, OK, MISSING_STOP, OVER_CAP, TOO_CLOSE_TO_LIQUIDATION
    # OVER_CAP: en check_stop_config, el % escrito pasa de 30%; en check_stop, la perdida realizada pasa de 31%

def stop_rule_applies(leverage: int) -> bool
    """La unica copia de "a 1x no se aplica": True con apalancamiento."""
def check_stop_config(leverage: int, stop_on_margin: Amount | None) -> StopCheck
    """Puntos 1 y 2 de D8 con la config sola (validate_run): hay stop y el % escrito no pasa de 30%."""
def bracket_for(spec: InstrumentSpec, notional: Amount) -> MarginBracket
def isolated_margin(notional: Amount, leverage: int, quote_precision: Amount) -> Amount   # Rule.CHARGE
def liquidation_price(spec: InstrumentSpec, sign: int, qty: Amount, entry_notional: Amount, margin: Amount) -> Amount
    """Recibe el nocional de entrada, no un precio medio. `margin` es el margen vigente: el venue la vuelve a
    llamar cada vez que el funding pagado lo baja."""
def liquidation_ratio(spec: InstrumentSpec, sign: int, leverage: int) -> Amount
    """LP / EP de una posicion recien abierta con M = N / L, el primer tramo y cum = 0, a 1e-8, sin tick:
    (1 - sign/L) / (1 - sign x mmr). Geometria pura, sin precio: la usa build_strategy para la condicion de la
    escalera a medio llenar (D37). 0 en un largo a 1x."""
def liquidation_distance(spec: InstrumentSpec, sign: int, qty: Amount, entry_notional: Amount, margin: Amount) -> Amount
    """|LP - EP| / EP, fraccion, con EP = entry_notional / qty."""
def check_stop(spec: InstrumentSpec, sign: int, leverage: int, qty: Amount, entry_notional: Amount, margin: Amount,
               stop_level: Amount | None) -> StopCheck
    """Puntos 3 y 4 de D8 con los numeros de una orden (risk.plan), con el nivel ya cuantizado: la perdida
    realizada hasta el stop (qty x |EP - stop_level| / margin, EP = entry_notional / qty) no pasa de 31%
    (OVER_CAP), y la distancia del stop por 3 no pasa de la distancia a la liquidacion con el tramo de ese
    nocional (TOO_CLOSE_TO_LIQUIDATION). NOT_APPLICABLE a 1x."""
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
    # Sin `leverage` (es del simbolo: set_leverage) y sin `tag` (no viaja al exchange: lo guarda el OrderManager)

@dataclass(frozen=True, slots=True)
class OrderList:                          # el grupo de proteccion de una posicion. En spot bloquea el saldo una sola vez
    list_id: str                          # deterministico (D17)
    instrument: InstrumentId
    legs: tuple[OrderRequest, ...]        # 1 o 2, reduce_only, mismo side_sign; a lo sumo una del lado adverso
                                          # (STOP_MARKET) y una del favorable (LIMIT o TRAILING_STOP)
    linked_entries: tuple[str, ...]       # client_order_id de ordenes de ENTRADA en reposo (escalones). El venue las
                                          # cancela cuando la posicion del instrumento queda plana (flat_after_fill), por
                                          # cualquier causa: una pata, una salida a mercado, una liquidacion por precio o
                                          # por funding. Cada una sale como VenueOrderUpdate CANCELED, POSITION_GONE (D29)

@dataclass(frozen=True, slots=True)
class AttachedLeg:                        # pata de la proteccion que nace con el fill de la entrada
    type: OrderType                       # STOP_MARKET, LIMIT o TRAILING_STOP
    offset: Amount | None                 # fraccion del precio del fill: contra el fill (stop) o a favor (limite, activacion)
    level: Amount | None                  # nivel absoluto (el stop de una escalera, D37). Exactamente uno de offset y level.
                                          # Ya cruzado contra el fill: la proteccion se rechaza, WOULD_TRIGGER_IMMEDIATELY (D33)
    trail_distance: Amount | None
    rule: Rule                            # LEVEL_ADVERSE o LEVEL_FAVORABLE
    client_order_id: str
    post_only: bool

@dataclass(frozen=True, slots=True)
class AttachedProtection:
    list_id: str
    legs: tuple[AttachedLeg, ...]         # mismas reglas que OrderList; todas con close_position
    linked_entries: tuple[str, ...]       # la misma regla que OrderList.linked_entries, y ademas: se cancelan si la
                                          # entrada que lleva esta proteccion termina sin haber llenado nada
                                          # (vencida, rechazada o cancelada) o si esta proteccion se rechaza al
                                          # llenar la entrada (D29, D33)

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
class OrderState:                         # campos planos: lo que un exchange puede devolver de una orden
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
    trailing_active: bool                 # lo lee TakeProfitTrailing. Si Binance lo informa [VERIFICAR] (seccion 11)
    updated_at: Instant

# Lo que el venue reporta. Todo Decimal, todo con hora real, todo con el flujo de dinero (D26, cambio a).
# Ningun evento lleva la fase del simulador ni datos que solo existen en el: el orden es `seq`.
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
    margin_delta: Amount                   # USD-M: variacion del margen aislado (+ al abrir, - al reducir). Spot: 0.
                                           # Binance no lo trae por fill: el adaptador lo deriva [VERIFICAR] (seccion 11)
    commission: Amount                     # >= 0
    commission_asset: str
    liquidity: Liquidity
    order_qty: Amount | None               # None en una orden por monto o con close_position
    order_quote_amount: Amount | None
    order_filled: bool                     # con este fill la orden quedo FILLED
    at: Instant

@dataclass(frozen=True, slots=True)
class VenueFunding:
    seq: int; instrument: InstrumentId; rate: Amount; reference_price: Amount
    wallet_flow: Amount                    # flujo de la billetera CON SIGNO: negativo = se pago (D12)
    margin_delta: Amount                   # lo que salio del margen aislado. Si se pago: wallet_flow <= margin_delta <= 0
                                           # (el excedente salio de la caja libre, D8). Si se cobro: 0
    asset: str; at: Instant

@dataclass(frozen=True, slots=True)
class VenueLiquidation:
    seq: int; trade_id: str; instrument: InstrumentId; qty: Amount; price: Amount; quote_qty: Amount
    quote: str                             # activo del flujo de la liquidacion (el quote del instrumento)
    realized_pnl: Amount                   # con signo. Casi siempre negativo; puede ser positivo si el funding ya se comio el margen (D8)
    liquidation_fee: Amount                # >= 0: el resto del margen (D8)
    margin_delta: Amount                   # - todo el margen que quedaba
    at: Instant

@dataclass(frozen=True, slots=True)
class VenueCashMovement:
    seq: int; kind: Literal["deposit", "withdrawal"]; market: Market; asset: str; amount: Amount
    ref: str                               # la interfaz no sabe de sleeves. En el simulado es el `ref` del calendario de
                                           # aportes (o de una pata de un movimiento entre sleeves, D39), con el que el
                                           # loop busca las partes por sleeve (y el simulado reparte
                                           # sus bolsillos, D35); en vivo, la referencia del movimiento en Binance (Fase 4)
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
    estrictamente del lado protector. UNA sola copia: la usan exits.combine, validate_order_list y el venue
    simulado con una pata adjunta con `level`, contra el precio del fill (D33, punto 6)."""
def validate_order_list(order_list: OrderList, last_price: Amount, spec: InstrumentSpec) -> None
    """INVALID_ORDER_LIST / WOULD_TRIGGER_IMMEDIATELY / TRAILING_OUT_OF_RANGE / UNSUPPORTED_ORDER_TYPE, antes de mandar (F2.6).
    Solo reglas del exchange: la exigencia de 1 minuto para el trailing es del simulador (D7)."""
def account_snapshot(venue: Venue, at: Instant) -> AccountSnapshot
    """balances() y positions() en tipos de `domain`: total = free + locked. Lo usa el loop para el Reconciler (D26)."""
```

Sobre el orden: el orden total de los eventos es `seq`, y su hora (`at`) es no
decreciente. `poll` nunca devuelve dos veces el mismo evento ni saltea uno: el
`Reconciler` lo veria en el tick (D26). Lo que la interfaz no lleva, y por
que, esta en D29.

### `venue/simulated.py` (F4.3, F4.7, F4.9, F4.10, F4.11, FM.6, D4.1, D4.2, D7, D8, D12, D19, D20, D29, D35)

```python
class Phase(IntEnum): INTRABAR = 0; CASH = 1; DECISION = 2; OPEN_FILL = 3; FUNDING = 4
    # D7. PRIVADO de este modulo: no esta en venue/base.py ni en ningun evento.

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
FUNDING_PRICINGS: Mapping[str, Callable[[], FundingPricing]]   # "candle_open", "mark_price"

@dataclass(frozen=True, slots=True)
class ParticipationCap:
    fraction: Amount                         # D4.2
    window_ms: int                           # ventana ANTERIOR a la apertura de la vela del fill
    no_volume: frozenset[InstrumentId]       # los que la corrida nombro como "sin volumen, sin tope"

@dataclass(frozen=True, slots=True)
class SimFillDetail:                         # lo que el modelo sabe de un fill y un exchange real no informa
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
    def counters(self) -> Mapping[str, int]  # rechazos por motivo, pocket_rejections (D35), fills despues de hueco,
                                             # parciales, liquidaciones, funding_liquidations, liq_before_stop,
                                             # stop_rule_eroded (D8), stop_tp_same_bar, descensos a 1m, ambiguous_bar_order,
                                             # sleeve_moves_skipped (D39)
    def declarations(self) -> tuple[str, ...]  # con que serie se resolvio cada instrumento, cuales corrieron sin tope, etc.
    def fill_details(self) -> Mapping[str, SimFillDetail]       # por trade_id
    def pocket_balances(self) -> Mapping[tuple[str, Market, str], Amount]   # (bolsillo, mercado, activo) -> libre + bloqueado
```

No hay catalogo de resoluciones: la serie con la que se resuelve cada
instrumento es un dato que trae la cinta (`tape.resolution(i)`), y el venue
tiene una sola regla para cualquier serie (D7).

Responsabilidades internas (privadas, cada una con su test):

- **Llevar la cuenta del exchange simulado**: saldos libres y bloqueados
  (**por bolsillo**, D35), posiciones, margen, nocional de entrada y `LP`. Es
  la "fuente de verdad" contra la que el libro se compara en cada vela (D26);
  el libro no la lee, y el venue no lee el libro. Aserta despues de cada
  movimiento que la suma de los bolsillos es la billetera. Lo libre de un
  bolsillo excluye los margenes, lo bloqueado por ordenes en reposo y, por
  cada orden de entrada en reposo, su comision a la tasa taker (D37).
- **Calcular una sola vez el dinero de cada ejecucion** (`quote_qty`,
  comision, `realized_pnl`, `margin_delta`), con las reglas de DM1, aplicarlo
  a su cuenta e informarlo en el evento.
- **Responder a `poll(now)`**: procesa, en orden de clave, todo lo pendiente
  anterior a la decision de `now` (D7). Lo que el loop manda despues, en ese
  tick, queda para la llamada del tick siguiente. Una orden de mercado
  pendiente cuya vela siguiente no existe en la cinta llena al ultimo cierre
  (D14): eso pasa solo en el `poll` de cierre de la corrida.
- **Llenar `OPEN_FILL`**: mercado en la apertura de la vela base, con
  slippage; compras spot por monto; rechazo por saldo o margen **del
  bolsillo**. **Antes de llenar**, si la apertura ya paso la liquidacion de la
  posicion que existe en el instrumento, liquidar primero; lo que reducia esa
  posicion vence con `POSITION_GONE` (D8).
- **Resolver las ordenes en reposo** con la serie de resolucion del
  instrumento, en cuatro puntos (`bar_path`) y con las seis reglas de D7, con
  el descenso perezoso desde la vela base (y la liquidacion de despues del
  funding de esa vela en el chequeo previo). Listas: al llenar una pata,
  cancela la otra. `close_position`: la cantidad es la de la posicion al
  disparar. Patas `attached`: quedan en reposo al llenar la entrada, en la
  misma vela; una con `level` ya cruzada contra el precio del fill rechaza la
  proteccion con `WOULD_TRIGGER_IMMEDIATELY` (D33, punto 6).
- **Cancelar los `linked_entries`** en un solo lugar: al quedar plana la
  posicion (`instruments.flat_after_fill` con su saldo total: libre mas
  bloqueado), lo cause lo que lo
  cause; cuando la entrada que lleva la proteccion adjunta termina sin llenar
  nada; y cuando esa proteccion se rechaza al llenar (D29).
- **Trailing**: activacion, extremo seguido (tabla lateral: no esta en
  `OrderState`) y disparo, punto por punto. Un trailing en un instrumento sin
  serie de 1 minuto se rechaza (`UNSUPPORTED_ORDER_TYPE`, D7).
- **Liquidar** (D8) en el punto donde el recorrido alcanza `LP`, y
  **recalcular `LP`** cuando un funding pagado baja el margen.
- **Aplicar `FUNDING`** en su timestamp, intercalado por hora con los fills
  de las velas de resolucion. Si el pago supera el margen, el excedente sale
  de la caja libre del bolsillo, y si no alcanza, liquida (D8).
- **Emitir los aportes** del `CashSchedule`, con su `ref`, y acreditar cada
  parte en su bolsillo. Despues, los **movimientos entre sleeves** del mismo
  instante (D39, paso 26c): si lo libre del bolsillo origen alcanza, pasa el
  monto al destino y emite la pata de salida (`withdrawal`) y la de entrada
  (`deposit`); si no, ninguna, y lo cuenta.
- **Rechazar como rechazaria Binance** (D29; FM.6).
- **Llenar al ultimo cierre** las ordenes de mercado que quedan sin vela
  siguiente (D14).
- **Nunca emitir un ajuste** ni corregir su propia cuenta (D26, cambio e).
- **Nunca fallar a proposito**: el venue simulado no simula fallas de Binance
  (D33). Las fallas de los tests las finge un envoltorio. Rechazar una pata
  adjunta ya cruzada no es una falla fingida: es lo que hace Binance.

### `ledger/events.py` (F3.1, F3.2, F3.6, F3.7, F3.11, D26)

Eventos inmutables. Son **hechos**, no estado: el libro los interpreta. Cada
evento trae **el flujo de dinero que informo el venue** (D26, cambio a): el
libro no vuelve a multiplicar cantidad por precio para mover un saldo.

```python
VALUATION_RULES_VERSION: Final[int] = 1    # la regla con la que el libro valua una comision es parte del formato
                                           # del diario (D11): la Fase 5 la guarda con cada diario

@dataclass(frozen=True, slots=True)
class EventHeader:
    seq: int                 # lo asigna el diario; orden de la verdad (no el timestamp)
    at: Instant              # hora real del hecho; puede venir desordenada (F3.12)
    account: str
    sleeve: str              # domain.account.ACCOUNT_SLEEVE para lo que es de la cuenta y no de una estrategia (D11)
    strategy_id: str | None
    source: str              # client_order_id, trade_id, "funding:<symbol>:<ms>", "schedule:<n>:<market>"...

@dataclass(frozen=True, slots=True) class Deposit:      header; market: Market; asset: str; amount: Amount; valued_quote: Amount
                                                         units: Amount                # cuotas emitidas, >= 0 (D15)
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
@dataclass(frozen=True, slots=True) class Liquidation:  header; instrument: InstrumentId; quote: str; qty: Amount; price: Amount; quote_qty: Amount
                                                         realized_pnl: Amount; liquidation_fee: Amount; margin_delta: Amount; trade_id: str
@dataclass(frozen=True, slots=True) class Adjustment:   header; market: Market; asset: str; amount: Amount; valued_quote: Amount
                                                         reason: str; finding_id: str  # hallazgo de conciliacion que lo justifica (Fase 5)

class FillRole(Enum): OPEN, INCREASE, REDUCE, CLOSE      # F3.2: apertura, cierre; "parcial" = la orden no quedo llena
LedgerEvent: TypeAlias = Deposit | Withdrawal | Transfer | Fill | Commission | FundingPayment | Liquidation | Adjustment
```

- `Fill.instrument` y `Liquidation.instrument` son el `InstrumentId` de
  `domain`, y **los activos que mueve el evento viajan en el evento**: el
  base y el quote en `Fill` (`flows` los necesita para mover los dos saldos
  de un fill spot) y el quote en `Liquidation` (el activo de su flujo).
  `flows` tiene que seguir siendo funcion pura del evento (D26). El libro
  sigue sin importar `venue`.
- **Ejecucion parcial** (F3.2) no es un tipo aparte: es un `Fill` con
  `order_filled = false`; la parcial de una parcial es otro `Fill` del mismo
  `client_order_id`.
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

### `ledger/journal.py` (F3.1)

```python
class Journal(Protocol):
    def append(self, event: LedgerEvent) -> LedgerEvent       # devuelve el evento con `seq` asignado
    def append_batch(self, events: Sequence[LedgerEvent]) -> tuple[LedgerEvent, ...]
        """Alta atomica: entran todos, con `seq` consecutivos, o ninguno."""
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
    qty: Amount                      # SIN signo. Spot: saldo neto del activo base. USD-M: cantidad.
                                     # La cantidad con signo es side_sign x qty
    cost_basis: Amount               # spot: lo pagado por lo que se tiene. USD-M: 0
    entry_notional: Amount           # USD-M: nocional de entrada de lo que queda abierto. Spot: 0
    margin: Amount                   # USD-M: margen aislado, suma de los margin_delta. Spot: 0
    is_open: bool                    # False: viaje cerrado con residuo (polvo). Lo fija el CLOSE en el instante del
                                     # fill; es la unica fuente de "esta plana" para el motor (OrderManagerView.is_flat)
    round_trip: int
    opened_at: Instant
    @property
    def entry_cost(self) -> Amount   # cost_basis en spot, entry_notional en USD-M: lo que la decision usa para el
                                     # precio medio de entrada, sin preguntar el mercado

@dataclass(frozen=True, slots=True)
class Valuation:    equity: Amount; sleeves: Mapping[str, Amount]                    # equity MTM total y por sleeve
@dataclass(frozen=True, slots=True)
class BookSnapshot:
    """Foto inmutable del libro en un instante. Mismos metodos de lectura que Book (balance, sleeve_balance,
    position, positions, holding, totals, capital, units), sin `apply`. La reciben risk.plan, el OrderManager y
    DecisionContext: nada que decide puede mutar el libro."""

@dataclass(frozen=True, slots=True)
class HoldingView:  market: Market; asset: str; qty: Amount; cost_basis: Amount      # tenencia de la cuenta (D11)
@dataclass(frozen=True, slots=True)
class PnlTotals:    deposits_net: Amount; realized: Amount; commissions: Amount; liquidation_fees: Amount
                    funding_paid: Amount; adjustments: Amount

class Book:
    """Proyeccion del diario. Solo cambia por `apply`. Recomputable desde cero (F3.3)."""
    def apply(self, event: LedgerEvent) -> None                 # valida contra el estado; LedgerError si no corresponde,
                                                                # antes de mover nada (rechazos de 4.2; p. ej. una comision
                                                                # en base que se lleva toda la posicion o la tenencia)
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
        ahi agrega al diario."""
    def append_batch(self, events: Sequence[LedgerEvent]) -> tuple[LedgerEvent, ...]
        """Aplica todos, asierta despues de cada uno, y agrega al diario con Journal.append_batch. Si uno falla,
        no entra ninguno, y el libro Y EL TALLY se reproyectan desde el diario."""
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
                         assets: AssetBook, *, fill: Fill | None) -> None
    """I6c: el costo unitario se movio como ese asiento permite. `fill` es obligatorio y da el precio del fill:
    el propio evento si es un `Fill`; el `Fill` de la comision si es una `Commission` (el `Ledger` lo pide al
    libro por `fill_trade_id`: es el registro con el que `Book.apply` ya valua esa comision); `None` en los
    demas. Un `fill` que no corresponde al evento es InvariantViolation."""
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
| `Liquidation` | `(usdm_perp, quote, realized_pnl - liquidation_fee)`, con `quote` del evento |
| `Adjustment` | `(market, asset, +amount)` |

### `ledger/reconcile.py` (D26, cambio b; enganche de F3.8 y F3.9)

```python
class ReconciliationError(Exception)            # no hereda de ValueError

@dataclass(frozen=True, slots=True)
class Divergence:
    kind: Literal["wallet", "position_qty", "position_margin", "position_entry_notional", "pocket"]
    key: tuple[str, ...]                        # (market, asset), (market, symbol) o, en "pocket", (sleeve, market, asset)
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
    closing: tuple[InstrumentId, ...]   # que instrumentos cierran vela base en `at`: el loop llama a `decide` solo
                                        # para las estrategias con alguno de ellos (D6)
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
en serie, porque los usan dos frentes de la tanda 3 (el de decision y el de
resultados).

```python
REASONS: Final[frozenset[str]]   # sl, tp, signal, flip, liq, end, floor, floor_miss, tp_miss, trail, ratchet, unprotected (D18)

@dataclass(frozen=True, slots=True)
class OrderTag:                  # lo que el motor sabe de una orden y el exchange no. Lo guarda el OrderManager
    strategy_id: str
    sleeve: str
    intent: str                  # descriptivo, para el registro: "entry" | "rung" | "exit" | "stop" | "take_profit"
                                 # | "trailing" | "complement" | "rebalance_sell" | "rebalance_buy" | "close_all".
                                 # Nadie despacha por este texto
    complement: Literal["none", "capped", "until_flat"]   # que hace el OrderManager con un remanente (D4.2). Lo pone
                                 # risk.plan: entrada "capped", salida "until_flat", cartera y patas en reposo "none"
    reason: str | None           # motivo con el que cierra el round trip si esta orden lo cierra (REASONS)
    decided_at: Instant

@dataclass(frozen=True, slots=True)
class LevelReport:               # un nivel de una entrada, en las dos unidades (D28)
    name: str                    # "stop", "take_profit", "trail_activation", "rung_3"...
    price: Amount                # el nivel ya cuantizado
    on_margin: Amount            # fraccion de lo puesto que ese nivel gana o pierde, REALIZADA con el nivel cuantizado
    on_price: Amount             # fraccion del precio de referencia

@dataclass(frozen=True, slots=True)
class DecisionRecord:
    at: Instant
    strategy_id: str
    instrument: InstrumentId | None
    kind: str                    # "entry", "skip", "reduce", "conflict", "superseded_by_exit", "move_stop",
                                 # "move_favorable", "floor_miss", "stop_move_rejected", "unprotected", "rebalance",
                                 # "rebalance_incomplete"...
    levels: tuple[LevelReport, ...]       # en una entrada: cada nivel en las dos unidades (D28); vacio si no aplica
    risk_of_capital: Amount | None        # en una entrada: margen x stop / capital de la estrategia (DM4)
    detail: tuple[tuple[str, str], ...]   # lo demas, en texto, para lectura humana: nadie lo parsea

@dataclass(frozen=True, slots=True)
class FillNote:                  # une cada fill del diario con lo que el motor sabia de su orden
    trade_id: str
    client_order_id: str
    tag: OrderTag

@dataclass(frozen=True, slots=True)
class NavRow:                    # una por tick
    label: Instant               # `tick.at` menos la duracion de la vela base mas chica de la corrida
    equity: Amount
    units: Amount

@dataclass(frozen=True)
class LoopOutcome:               # todo lo que el loop entrega; con esto y nada mas se arma el RunResult
    journal: tuple[LedgerEvent, ...]
    decisions: tuple[DecisionRecord, ...]
    fill_notes: tuple[FillNote, ...]
    nav: tuple[NavRow, ...]
    counters: Mapping[str, int]  # del motor: salteadas, reducidas, conflictos, anuladas por una salida, complementos,
                                 # unprotected, protection_crossed_at_fill (D33), rebalanceos incompletos, reintentos
                                 # de compra de un rebalanceo
    ruined_at: Instant | None    # D32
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
    base_tf: str                         # el timeframe base de la estrategia dueña: get_base_tf de sus timeframes
                                         # (D6). Lo verifica validate_data
    frames: Mapping[str, pd.DataFrame]   # float, para indicadores (de FrameCache.frames)
    bars: ExactBars                      # vela base exacta (FrameCache.exact(base_tf) o read_daily_exact_sealed)
    fine: ExactBars | None               # vela de 1 minuto exacta (FrameCache.exact("1m")); None en series externas
    funding: FundingSeries | None        # None en spot y en un perpetuo de `venue.no_funding` (D24)
    price_source: str                    # "usdm_perp:BTCUSDT", "stooq:XAUUSD" (serie de validacion, declarada)
    def __post_init__(self) -> None
        """Si hay `fine`, verifica que cada vela base sea el agregado de sus minutos (D5): FeedError si no.
        Se hace aca, una vez por carga, y no en cada corrida."""

@dataclass(frozen=True, slots=True)
class BarView:                           # una vela base cerrada, exacta
    label: Instant                       # apertura
    open: Amount; high: Amount; low: Amount; close: Amount

@dataclass(frozen=True)
class PreparedSignals:                   # lo que devuelve Strategy.prepare
    index: np.ndarray                    # int64 ms: etiquetas de la vela base de la estrategia
    signals: Mapping[str, np.ndarray]    # bool por nombre: "long_entry", "long_exit", "short_entry", "short_exit",
                                         # "when:<simbolo>", "tranche:<nombre>"
    values: Mapping[str, np.ndarray]     # float por nombre: indicadores que una pieza lee como valor. Nunca dinero

def live_window(warmup: Mapping[str, int], now: Instant, durations_ms: Mapping[str, int]) -> Mapping[str, tuple[Instant, Instant]]
    """Politica de ventana del vivo. Por timeframe, el intervalo [desde, hasta) de etiquetas de las velas
    que el vivo tendria cargadas en `now`: las `warmup + 1` ultimas que CERRARON a mas tardar en `now`. Una vela de
    un timeframe superior entra cuando cerro, no por su etiqueta. Pura. La usan IncrementalFeed (tests) y LiveFeed (Fase 6)."""

class MarketFeed(ABC):
    @abstractmethod
    def refresh(self, now: Instant) -> None                                    # lo primero de cada tick (D6)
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
    `bars` para esos y `fine` para el resto; que `fine` exista ya lo verifico validate_data."""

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

`MarketFeed` no lleva `bars`, `fine` ni `funding`: solo los consume el venue
simulado, por el protocolo `MarketTape`, que el feed historico tambien cumple.

Para tests: `IncrementalFeed(MarketFeed)` en `tests/helpers_engine.py`, no en
el paquete (el "simulador de vivo" de D6). Tiene dos modos de ventana:
`window="all"` (trunca solo por la derecha) y `window="warmup"` (trunca
tambien por la izquierda, con `live_window`, D30). En los dos arma sus frames
re-resampleando la vela de 1 minuto truncada con `FrameCache` y `resample()`
reales; una serie externa diaria, que no tiene vela de 1 minuto, se recorta
por cierre.

### `engine/cash.py` (FM.5, D10, D15)

```python
def split_cash(amount: Amount, weights: Mapping[str, Amount], sleeves: Mapping[str, SleeveSpec],
               precision: Amount) -> tuple[tuple[str, Market, Amount], ...]
    """Reparto exacto de un aporte: primero por sleeve con `weights` (el primero en orden alfabetico con peso positivo
    recibe el total menos los demas; uno con peso 0 no recibe nada, desde el paso 26c), despues por billetera dentro de
    cada sleeve (la primera en el orden spot, usdm_perp recibe la parte del sleeve menos las demas). La UNICA copia
    del reparto. `weights` son los pesos del aporte (D39, paso 26c): los de los sleeves para el capital inicial y
    para un aporte no dirigido."""
def build_cash_schedule(account: AccountSpec, sleeves: Mapping[str, SleeveSpec], closes: np.ndarray, *,
                        first_open: Instant, end: Instant, assets: AssetBook) -> CashSchedule
    """El capital inicial (en `first_open`, la apertura de la primera vela de la ventana), los aportes
    programados y, desde el paso 26c, los movimientos entre sleeves con sus dos patas (D39); ningun retiro de la
    cuenta (D15). Cada movimiento se lleva al primer cierre de vela base posterior a su fecha nominal, con una sola
    funcion de fechas para aportes y movimientos, y trae sus partes por sleeve ya calculadas."""
```

Lo usa la composicion (`engine/backtest.py`): es simulacion de caja, no es
del feed.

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

class EntryPlanError(Exception)   # los parametros de la entrada no arman una entrada valida (D37)

class EntryPlan(ABC):          # catalogo de tipo de entrada. LegPlan, LegTemplate y ProtectionTemplate vienen de intents
    @abstractmethod
    def legs(self, side: Side, reference: Amount, spec: InstrumentSpec) -> tuple[LegPlan, ...]
    @abstractmethod
    def protect(self, side: Side, legs: tuple[LegPlan, ...], spec: InstrumentSpec,
                protection: ProtectionTemplate | None) -> tuple[ProtectionTemplate | None, Amount | None]
        """La pata adversa de la operacion y su distancia (D37). Recibe lo que armo exits.protection con las piezas
        del catalogo y devuelve lo que la estrategia copia a EntryIntent.protection y EntryIntent.stop_distance
        (con su misma definicion), sin preguntar que entrada es.
        SingleEntry devuelve la proteccion tal cual y el `offset` de su pata adversa. LadderEntry le agrega su stop,
        con nivel absoluto y motivo "sl"; la que recibe no trae pata adversa (el schema prohibe una pieza `stop`
        junto a la escalera)."""

class SingleEntry(EntryPlan): ...
class LadderEntry(EntryPlan):  # la "escalera a la baja" (F4.5): agrandar una posicion en perdida para acercar el punto de equilibrio
    def __init__(self, first_step: Amount, step_multiplier: Amount, max_rungs: int, initial_weight: Amount,
                 rung_weight: Amount, size_multiplier: Amount, stop_distance: Amount,
                 liquidation_ratio: Amount) -> None
    """D37. `first_step` y `stop_distance` llegan como FRACCIONES DE PRECIO: build_strategy ya tradujo `step_pct` y
    `stop_pct` con margin_pct_to_price (D28); `liquidation_ratio` es LP / EP de la orden inicial sola, de
    margin.liquidation_ratio. Esta clase no conoce el apalancamiento. La orden inicial entra a
    mercado, con peso `initial_weight`. El escalon k es un limite en reposo en
    `reference x (1 - sign x (paso_1 + ... + paso_k))`, con `paso_i = first_step x step_multiplier^(i-1)`: las caidas
    se SUMAN desde `reference`, el cierre de la decision; no se encadenan. Su peso es
    `rung_weight x size_multiplier^(k-1)`. El stop va en `precio medio de la escalera llena x (1 - sign x
    stop_distance)`, con `precio medio = suma de pesos / suma de (peso_k / nivel_k)`.
    EntryPlanError si con esos parametros algun nivel no es positivo, si el stop no queda mas alla del ultimo
    escalon, o si la liquidacion de la orden inicial sola (`liquidation_ratio` x referencia) no queda mas alla
    del stop. Todo es relativo a la referencia: se verifica una vez, con referencia 1, y una escalera asi no se
    construye."""
ENTRY_PLANS: Mapping[str, Callable[..., EntryPlan]]    # "single", "ladder"

def is_beyond(side_sign: int, level: Amount, reference: Amount) -> bool
    """¿`level` queda estrictamente del lado adverso de `reference` para una posicion de lado `side_sign`?
    (debajo en un largo). La unica copia de "mas alla": la usan LadderEntry (sin cuantizar) y risk.plan (con
    los niveles en el tick), para el stop contra el ultimo escalon y la liquidacion contra el stop (D37)."""
def rising_edge(condition: np.ndarray) -> np.ndarray
    """La entrada en el flanco de la condicion (M1 del exploratorio): True donde la condicion pasa de falsa a
    verdadera. Pura. Ningun campo del schema elige otro disparador."""
```

### `engine/intents.py` (contratos de la decision)

Lo que las estrategias piden, lo que las salidas deciden y lo que el riesgo
arma. Son tipos, sin logica. Viven aparte de `strategies.py` porque `risk.py`
y `orders.py` los usan y se crean antes.

```python
@dataclass(frozen=True, slots=True)
class LegPlan:                    # una orden de la entrada; la arma EntryPlan.legs (axes)
    index: int                    # 0 = la inicial
    level: Amount | None          # None: a mercado. Si no, nivel absoluto del limite, ya cuantizado al tick
    weight: Amount                # peso relativo de esta orden dentro de la operacion (D37), sin normalizar; 1 en una
                                  # entrada simple. El riesgo reparte el presupuesto con money.split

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
class RebalanceSell:           strategy_id: str; weights: Mapping[InstrumentId, Amount]   # D34, paso 1: solo ventas
@dataclass(frozen=True, slots=True)
class RebalanceBuy:            strategy_id: str; weights: Mapping[InstrumentId, Amount]   # D34, paso 2: solo compras
                               budget: Amount | None     # None: lo que le falta a cada activo para su peso, con la
                                                         # caja real. Un monto: invertir eso, repartido por los pesos
                                                         # (un tramo de la reserva, la compra periodica, la
                                                         # compra por caida de D38)
                               min_fill: Amount          # paso 26b, sin valor por defecto. Fraccion minima de lo
                                                         # pedido que acepta, en [0, 1]: si la caja libre no llega,
                                                         # se saltea entera (D4.4). La cartera manda 0; D38, 1
@dataclass(frozen=True, slots=True)
class ComplementIntent:        strategy_id: str; instrument: InstrumentId    # lo emite OrderManager.due (D4.2)
                               original_client_order_id: str; qty: Amount    # el remanente; no pasa por el tamaño
                               complement: int                               # 1, 2...: sufijo -cN del id (D17)
@dataclass(frozen=True, slots=True)
class CloseAllIntent:          strategy_id: str
Intent: TypeAlias = (EntryIntent | ExitIntent | AdjustProtectionIntent | RebalanceSell | RebalanceBuy
                     | ComplementIntent | CloseAllIntent)

# Lo que devuelve una pieza del catalogo de salidas en un cierre:
@dataclass(frozen=True, slots=True) class MoveStop:       level: Amount; reason: str
@dataclass(frozen=True, slots=True) class MoveFavorable:  level: Amount; reason: str    # recolocar la pata favorable
@dataclass(frozen=True, slots=True) class MarketExit:     reason: str
@dataclass(frozen=True, slots=True) class Hold:           pass
ExitAction: TypeAlias = MoveStop | MoveFavorable | MarketExit | Hold

@dataclass(frozen=True, slots=True)
class ExitDecision:               # lo que queda despues de combinar las acciones de todas las piezas
    stop: MoveStop | None
    favorable: MoveFavorable | None
    market_exit: MarketExit | None   # si hay, anula lo demas

@dataclass(frozen=True, slots=True)
class ExitState:                  # lo que las salidas leen de la proteccion vigente. Lo arma el OrderManager, por
                                  # posicion, desde la lista CONFIRMADA por el venue y el OrderTag de cada pata: al
                                  # llegar REPLACED pasa a la lista nueva; con REJECTED_OLD_INTACT sigue la vieja
    stop_owner: str | None        # pieza dueña del stop vigente: el `reason` del OrderTag de la pata adversa
    stop_level: Amount | None     # el stop vigente, CONFIRMADO por el venue (D18, regla 3)
    favorable_level: Amount | None
    favorable_ref_notional: Amount | None    # con que posicion se coloco la pata favorable (para saber si hay que recolocarla)
    # Sin estado propio de las piezas: el escalon alcanzado de la reaccion C y si el piso de B ya se puso se derivan
    # de `stop_level` y de los niveles de la pieza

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
    replacements: tuple[ListReplacement, ...]   # mover una pata: (list_id viejo, OrderList nueva)
    orders: tuple[OrderRequest, ...]
    lists: tuple[OrderList, ...]
    tags: Mapping[str, OrderTag]  # uno por client_order_id: cada orden, cada pata de cada lista y cada pata adjunta.
                                  # Asi el motivo y el dueño de cada pata viajan sin texto y el OrderManager los
                                  # tiene cuando el venue confirma
    skipped: tuple[SkippedIntent, ...]

class OrderManagerView(Protocol):  # lo que la decision puede leer de las ordenes
    def open_orders(self, strategy_id: str, instrument: InstrumentId | None = None) -> tuple[OrderState, ...]
    def protection(self, strategy_id: str, instrument: InstrumentId) -> OrderList | None
    def exit_state(self, strategy_id: str, instrument: InstrumentId) -> ExitState
    def outcomes(self, strategy_id: str) -> tuple[OrderOutcome, ...]   # rechazos y vencimientos desde su ultima decision
    def reserved(self, sleeve: str, market: Market) -> Amount
        """Caja reservada por ordenes de entrada en reposo: la suma de sus presupuestos P_k, con la comision a la
        tasa taker (D37). El bolsillo del simulado excluye el mismo monto."""
    def is_flat(self, strategy_id: str, instrument: InstrumentId) -> bool
        """Lee PositionView.is_open del libro: no recalcula el polvo con otro precio."""
```

`risk.plan` hace `match` sobre la union cerrada de `Intent`, y `exits.combine`
sobre la de `ExitAction`: un solo lugar cada uno, auditable. No se vuelven
polimorficas: eso meteria la construccion de ordenes dentro de las
intenciones.

### `engine/exits.py` (FM.1, F4.7, F4.13, D18, D28)

Catalogo polimorfico. Cada salida es una pieza independiente; la combinacion
"lo primero que llegue" es tener varias en la lista. Toda la aritmetica se
escribe una vez sobre `side.sign`: ningun `if side.name == "long"` ni `if
market == ...`. **Todas las piezas reciben fracciones de precio**: la
traduccion desde "% de lo puesto" se hace antes, una sola vez, al construir la
estrategia (D28).

```python
def margin_pct_to_price(pct: Amount, leverage: int, rule: Rule) -> Amount
    """`pct / leverage`, a 1e-8, con el redondeo de la fila 13 de DM1 (CREDIT para un stop, CHARGE para lo demas:
    take profit, escalones de ganancia, activacion del trailing, primera caida de una escalera). A 1x devuelve
    `pct` tal cual. La unica copia de la traduccion: la usan build_strategy y twin."""

@dataclass(frozen=True, slots=True)
class ExitContext:
    position: PositionView        # cantidad, lado y `entry_cost` (el precio medio sale de ahi, sin mirar el mercado)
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

def protection(rules: Sequence[ExitRule], side: Side, spec: InstrumentSpec) -> ProtectionTemplate | None
    """La proteccion que viaja con la entrada: junta las patas de todas las piezas. A lo sumo una del lado adverso
    (si hay dos stops, el mas cercano al precio) y una del favorable (dos es error de config, D18)."""
def combine(actions: Iterable[ExitAction], ctx: ExitContext) -> ExitDecision
    """Reglas 2 y 4 de D18: un solo stop vigente, el mas protector, y nunca hacia atras; un stop que dispararia
    al instante contra el ultimo cierre (venue.base.would_trigger_immediately) se convierte en
    MarketExit("floor_miss"); una pata favorable recolocada que ya quedo pasada, en MarketExit("tp_miss");
    una salida a mercado anula lo demas."""
```

El stop de la escalera no es una pieza de este catalogo: lo agrega
`EntryPlan.protect` (D37).

`TakeProfitSell.on_close` devuelve `MoveFavorable` cuando `position.entry_cost`
cambio desde que se coloco la pata (un escalon que lleno, un complemento): el
limite se recoloca sobre el precio medio nuevo (D18, reaccion A). Lo mismo
`TakeProfitTrailing` con su activacion, mientras el trailing no este activo.

Las clases son sin estado y compartibles entre procesos. Lo que una salida
lee de la proteccion vigente esta en `ExitState`, que el `OrderManager` arma
desde la lista que el venue **confirmo** (D18, regla 3; D33). El motivo con el
que cierra un stop sale del `OrderTag` de su pata.

### `engine/risk.py` (F4.4, F4.6, F4.8, FM.2, FM.3, FM.4, DM4, D4.3, D4.4, D8, D34)

```python
@dataclass(frozen=True, slots=True)
class FixedFraction:              # la unica forma de escribir el tamaño en esta fase (DM4). Sin ABC ni catalogo
    fraction: Amount
    leverage: int
    def size(self, intent: EntryIntent, budget: SleeveBudget, spec: InstrumentSpec, price: Amount,
             fee_rate_in_quote: Amount) -> SizeDecision
        """Presupuesto de la operacion = fraction x capital de la estrategia, acotado por la caja libre; en una
        escalera, repartido entre sus ordenes por peso (D37). Formula de DM4. Las carteras no pasan por aca."""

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
    risk_of_capital: Amount       # margen x stop sobre lo puesto / capital de la estrategia, con el margen que la
                                  # orden realmente pone (DM4). Sin stop, margen / capital. Va a DecisionRecord
    notes: tuple[str, ...]        # "reducida por tope cripto", "reducida por caja libre", "stop = 30% de lo puesto"...

@dataclass(frozen=True, slots=True)
class ExposureCap:
    group: str                    # "crypto"
    max_fraction: Amount          # del equity de la cuenta (F4.6)

class RiskManager:
    def __init__(self, sizers: Mapping[str, FixedFraction], caps: Sequence[ExposureCap], specs: SpecBook,
                 costs: CostBook, *, account: str, entry_buffer_bps: Amount) -> None
        """`sizers` va por `strategy_id`: el tamaño ya construido de cada estrategia de señales."""
    def plan(self, intents: Sequence[Intent], book: BookSnapshot, orders: OrderManagerView, view: MarketView,
             now: Instant) -> OrderPlan
        """Ordena (D4.4; una salida de (estrategia, instrumento) anula las demas intenciones de ese par en el
        tick, `superseded_by_exit`), dimensiona con la formula de DM4, aplica topes, valida la regla de
        distancia con margin.check_stop (D8; en una escalera, con la escalera llena, y otra vez la liquidacion
        de la orden inicial sola contra el stop, con el tramo real, D37) y el nocional minimo ANTES de construir
        ordenes; pone identificadores, un OrderTag por client_order_id (con su `complement`) y convierte cada
        ProtectionTemplate en la lista que viaja.
        Un ComplementIntent se arma a mercado por el remanente, con el id -cN y el tag de la orden original, sin
        pasar por el tamaño.
        Un RebalanceSell o RebalanceBuy se resuelve con rebalance_targets, con las tenencias, la caja y los
        precios del cierre de ESE tick: el primero emite solo las ventas; el segundo, solo las compras, por
        monto, lo que le falta a cada activo para su peso (o `budget` repartido por los pesos), achicadas todas
        en la misma proporcion si no entran en la caja disponible (D34); si esa proporcion queda debajo de
        `min_fill`, la compra se saltea entera (CASH_BELOW_MIN_FILL, D4.4). No hay atajo de una etapa a la otra.
        Lo que no entra queda en OrderPlan.skipped con el motivo."""

def spot_buy_amount(budget: Amount, spec: InstrumentSpec, fee_rate_in_quote: Amount) -> Amount | None
    """Paso 26b. El monto de una compra spot por monto (D19, formula de DM4): budget / (1 + c), con c la tasa si
    la comision se cobra en quote y 0 si se cobra en el activo recibido, cuantizado con la fila 2 de DM1. None si
    queda bajo spec.min_notional. La llaman la funcion de spot de este modulo y validate_run (D38): el monto de la
    orden y su chequeo contra el nocional minimo se calculan en un solo lugar."""

def rebalance_targets(holdings: Mapping[InstrumentId, Amount], prices: Mapping[InstrumentId, Amount],
                      cash: Amount, weights: Mapping[InstrumentId, Amount], fee: Amount) -> Mapping[InstrumentId, Amount]
    """Cantidades objetivo autofinanciadas: resuelve V' = V - fee x sum|w_i V' - h_i| (seccion 6.4). Vive aca
    porque la llama el riesgo, que es quien conoce la comision."""
```

El plan de ordenes no lleva cambios de apalancamiento: es fijo por
instrumento y el loop lo manda una vez (D29). Lo propio de cada mercado (compra
por monto en spot, cantidad con colchon en USD-M, D19) vive en una sola
funcion privada de este modulo; la rama de spot calcula el monto con
`spot_buy_amount`, que es publica porque `validate_run` la usa (D38).

### `engine/orders.py` (F4.11, D4.2, D17, D33)

```python
class OrderManager:
    """Une intenciones, ordenes y fills, y guarda lo que el exchange no devuelve (el OrderTag de cada orden, el
    ExitState de cada posicion). Codigo de decision compartido (vivo y backtest)."""
    def __init__(self, specs: SpecBook, *, max_complements: int) -> None      # sin valor por defecto: lo da la config
    def register(self, plan: OrderPlan, acks: Sequence[OrderAck | OrderListAck | ReplaceAck], now: Instant) -> None
    def on_events(self, events: Sequence[VenueEvent], book: BookSnapshot) -> None
    def due(self, now: Instant) -> list[Intent]
        """Lo que el propio OrderManager tiene que pedir: ComplementIntent de una parcial (D4.2, segun
        OrderTag.complement) y la salida a mercado de una posicion que quedo sin proteccion (D33). Corre en todo
        tick, decida o no la estrategia dueña (D6). Se calcula del estado y no consume nada: lo que se mando queda
        registrado por `register`."""
    def view(self) -> OrderManagerView
    def tag_of(self, client_order_id: str) -> OrderTag
    def fill_notes(self) -> tuple[FillNote, ...]
```

- **Un solo manejador para el resultado de una orden.** Un rechazo llega en
  el ack (`register`) en vivo y puede llegar como `VenueOrderUpdate`
  (`on_events`) en el simulador: los dos terminan en el mismo metodo interno.
- **Posicion sin proteccion** (D33): los cuatro casos, y `ExitState` que solo
  pasa a la lista nueva con `ReplaceOutcome.REPLACED`. Una proteccion adjunta
  rechazada con `WOULD_TRIGGER_IMMEDIATELY` sale igual, con motivo
  `unprotected`, pero cuenta en `protection_crossed_at_fill` y no en
  `unprotected` (D33, punto 6).
- **`is_flat`** lee `PositionView.is_open` del libro, que el traductor fijo
  con `CLOSE` en el instante del fill: una sola fuente, sin recalcular el
  polvo con otro precio.
- **No sabe de rebalanceos ni despacha por texto:** que hace con un remanente
  lo dice `OrderTag.complement`; la cartera lee `outcomes` y `open_orders` por
  la vista y decide ella.
- **No cancela escalones.** Los `linked_entries` los cancela el venue (D29);
  aca queda solo la deteccion de un escalon que llena sobre una posicion sin
  lista (la carrera en vivo, D33 caso 4).

### `engine/translate.py` (D26; F3.6, F3.7)

El unico lugar donde un evento del venue se convierte en eventos del libro.
Funciones puras, sin estado: es donde vivia el riesgo del signo invertido, y
por eso tiene modulo y tests propios, y la comparacion libro contra venue
detras.

```python
def to_ledger(event: VenueEvent, ctx: TranslationContext) -> tuple[LedgerEvent, ...]
    """VenueFill -> (Fill, Commission), siempre los dos, en ese orden. VenueFunding -> FundingPayment (copia
    wallet_flow y margin_delta tal cual). VenueLiquidation -> Liquidation (copia quote tal cual).
    VenueCashMovement -> un Deposit o Withdrawal por sleeve, con las partes del calendario y las cuotas de ese
    tick. VenueOrderUpdate -> nada."""
def flat_after(position: PositionView | None, fill: VenueFill, spec: InstrumentSpec) -> bool
    """¿La posicion queda plana despues de este fill? Funcion pura de (posicion antes, fill, spec): calcula la
    cantidad que queda segun el libro y llama a instruments.flat_after_fill con el precio del fill. No tiene
    regla propia."""
def fill_role(position: PositionView | None, fill: VenueFill, spec: InstrumentSpec) -> FillRole
    """OPEN / INCREASE / REDUCE / CLOSE. CLOSE si y solo si flat_after."""
```

`TranslationContext` lleva la cuenta; el sleeve y la estrategia (de un fill,
del `OrderTag` de su orden; de un funding o una liquidacion, que no tienen
orden, del dueño de la posicion en el libro, D9); la posicion **antes** del
fill (del libro); la spec vigente; el calendario de aportes (para las partes
de un movimiento de caja, por su `ref`) y la valuacion del tick (para las
cuotas). No construye `Adjustment`: no hay camino que lo haga. `CLOSE` sale de
`flat_after`, y `PositionView.is_open` queda fijado por ese rol: en spot un rol
mal puesto funde dos viajes en uno sin que ninguna invariante lo vea.

### `engine/strategies.py` (F4.2, F4.13, invariante 6)

```python
@dataclass(frozen=True, slots=True)
class DecisionContext:
    now: Instant
    view: MarketView
    book: BookSnapshot
    orders: OrderManagerView
    specs: SpecBook                  # para entry.legs(..., spec) y ExitContext.spec
    deposits: Mapping[str, Amount]   # lo que entro a cada sleeve en este tick: aportes y patas de entrada de un
                                     # movimiento entre sleeves (FM.5, D39). La compra periodica lo necesita
    closing: tuple[InstrumentId, ...]   # cuales de los instrumentos de la estrategia cierran vela base en `now` (D6);
                                        # nunca vacio. Una cartera sabe asi que precios son de una vela que cerro ahora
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
        (`feed.attach`) y en `decide` se lee por la vista (D6)."""
    @abstractmethod
    def decide(self, ctx: DecisionContext) -> list[Intent]
        """Solo cuando cierra su vela base: el loop la llama si alguno de sus instrumentos esta en `tick.closing`
        (D6), a lo sumo una vez por tick. La estrategia no pregunta si cerro su vela. Lo que dependa de un fill o
        de un rechazo de lo que mando se decide en su decision siguiente, leyendo `ctx.book` y `ctx.orders`."""

class SignalStrategy(Strategy):
    def __init__(self, resolved: ResolvedStrategy, instrument: InstrumentId, *, direction: Direction,
                 entry: EntryPlan, exits: tuple[ExitRule, ...]) -> None
```

`SignalStrategy.decide` reproduce M1 y M7 del motor semilla: flanco de entrada
(`axes.rising_edge`, aplicado en `prepare`),
sin reentrada hasta que la condicion se apague, conflicto de dos lados a la vez
(no entra ninguno y cuenta), entrada del lado contrario con posicion abierta =
cierre mas apertura en la misma apertura (`flip`), y las salidas del catalogo.
Al entrar arma el `EntryIntent` con `entry.legs` y con lo que devuelve
`entry.protect(..., exits.protection(...))`: la proteccion y la distancia del
stop, sin una rama por tipo de entrada. No
recibe la unidad ni el apalancamiento: sus salidas y su entrada ya vienen en
fracciones de precio.

### `engine/build.py` y `engine/validate.py` (composicion compartida con el vivo)

```python
# build.py
@dataclass(frozen=True, slots=True)
class Built:
    strategy: Strategy
    sizer: FixedFraction | None   # None en una cartera
    leverage: tuple[tuple[InstrumentId, int], ...]   # el apalancamiento de cada instrumento de USD-M de la estrategia
                                                     # (D29); vacio si no opera USD-M. La composicion lo junta en LoopSettings
STRATEGY_KINDS: Mapping[str, Callable[..., Built]]     # "signal" (paso 21b); "portfolio" (paso 25); "drawdown_buy" (paso 26b)
def build_strategy(config: StrategyConfig, specs: SpecBook, *, default_sizing: SizingSpec | None) -> Built
    """Despacha por el catalogo de kinds. Para una de señales: traduce UNA vez cada % sobre lo puesto a fraccion
    de precio (exits.margin_pct_to_price, D28): los de las salidas y, en una escalera, la primera caida y el stop.
    Arma las piezas de EXIT_RULES, la entrada de ENTRY_PLANS (a una escalera le pasa
    margin.liquidation_ratio con la spec vigente al inicio de la ventana, D37) y el FixedFraction (el de la
    estrategia o, si no trae, `default_sizing`; D36). Una escalera que no se puede armar levanta
    EntryPlanError."""

# validate.py
class RunConfigError(Exception)       # con TODOS los problemas juntos, no solo el primero
def validate_run(spec: RunSpec, specs: SpecBook, costs: CostBook) -> tuple[tuple[Built, ...], tuple[str, ...]]
    """Lo que vale igual en backtest y en vivo y no sale de la config sola. Construye cada estrategia con
    build_strategy y junta sus EntryPlanError con los demas problemas en un solo RunConfigError. Devuelve las
    estrategias construidas y las declaraciones de la corrida. La llaman las dos composiciones."""
def validate_data(spec: RunSpec, specs: SpecBook, data: Sequence[InstrumentData]) -> tuple[str, ...]
    """Lo que solo existe en el simulador: datos, serie de resolucion, volumen y funding de las series. Solo la
    llama engine/backtest.py. RunConfigError con todo junto; devuelve sus declaraciones."""
```

`config/run.py` valida solo lo que sale de la config (`config` no puede
importar `venue`, asi que no conoce grupos, tramos ni si hay serie de 1
minuto). `validate_run` verifica:

- cada instrumento de cada estrategia tiene una spec vigente en toda la
  ventana; ningun mercado fuera del motor (`tradfi_perp`);
- **trailing**: `venue.instruments.validate_trailing` para cada estrategia que
  lo usa (instrumento, grilla y rango);
- cada excepcion de costos nombra un instrumento que existe en el `SpecBook`;
- **stop con apalancamiento**: `margin.check_stop_config` sobre el % escrito
  (D8). En una escalera el stop es el suyo (`entry.stop_pct`);
- **escalera**: lo que `build_strategy` rechaza (D37), junto con lo demas;
- **tamaño declarado** (D36): una estrategia de señales sin `sizing`, con o
  sin escalera, en una corrida sin `default_sizing`, es error;
- **arboles del corto**: `direction: short` exige `short_entry` y
  `short_exit` y no lleva `buy` ni `sell` (4.5);
- **carteras**: sus pesos respetan los topes de exposicion por grupo (que
  sean solo spot lo cierra el schema, DM3);
- **compra por caida** (D38): la orden de cada escalon
  (`risk.spot_buy_amount`, con la spec y la comision vigentes al inicio de la
  ventana) llega al nocional minimo.

`validate_data` verifica:

- cada instrumento tiene su `InstrumentData`, y su `base_tf` es el de la
  estrategia dueña (`get_base_tf`, D6);
- **funding** (D24): un perpetuo sin serie de funding tiene que estar en
  `venue.no_funding`, y uno nombrado ahi no trae serie;
- **resolucion** (D7): un instrumento sin serie de 1 minuto que la corrida no
  nombro en `base_bar` es error; un trailing en un instrumento que se
  resuelve por vela base, tambien;
- **tope de participacion** (D4.2): una serie sin volumen que la corrida no
  nombro en `no_volume`, con el tope prendido, es error.

### `engine/portfolio.py` (FM.4, FM.5, DM3, D34)

```python
@dataclass(frozen=True, slots=True)
class WeightSpec:
    weight: Amount
    when: str | None              # nombre de la señal ("when:<simbolo>") que tiene que estar prendida; None: siempre

class RebalanceCalendar(ABC):
    @abstractmethod
    def due(self, label: Instant, last: Instant | None) -> bool      # con la ETIQUETA de la vela base de la cartera que
                                                                     # cierra: `now` menos su duracion (D6, seccion 10)
class PeriodCalendar(RebalanceCalendar):  def __init__(self, period: Literal["day", "week", "month", "quarter"]) -> None
class Never(RebalanceCalendar): ...
CALENDARS: Mapping[str, Callable[[], RebalanceCalendar]]    # "day", "week" (semana ISO), "month", "quarter", "never"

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
                 on_deposit: Literal["hold_cash", "invest_by_weights"], max_buy_retries: int) -> None
    # decide(): con el calendario vencido, RebalanceSell (o, sin tenencias, directamente RebalanceBuy); en su decision
    # siguiente, con sus ventas ejecutadas, RebalanceBuy con los pesos guardados; despues, el reintento de una compra
    # que no entro, hasta el tope (D34); tramos de la reserva y compra periodica como RebalanceBuy con `budget`.

def drop_band(dd: float, drops: Sequence[float]) -> int | None
    """D38. None si dd es NaN. Si no, el ultimo k >= 1 con rules._drawdown.drawdown_reached(dd, drops[k]), o 0 si
    ninguno. drops empieza en 0 y crece. Pura."""

class DropReference(ABC):         # D38: de donde sale la caida. build_strategy elige por la clave de `max`
    @abstractmethod
    def drawdown(self, daily: pd.DataFrame) -> pd.Series    # float, por vela diaria cerrada; NaN donde no hay dato
    @abstractmethod
    def warmup(self) -> int                                 # velas diarias de arranque
class RollingHigh(DropReference):  def __init__(self, days: int) -> None     # drawdown_series(window=days, min_periods=1):
                                                                             # parcial al arranque (D38);
                                                                             # warmup: el que declara el plugin
class FixedLevel(DropReference):   def __init__(self, level: float) -> None  # close / level - 1; warmup 0
DROP_REFERENCES: Mapping[str, Callable[..., DropReference]]  # "rolling_days", "level"

class DrawdownBuyStrategy(Strategy):
    def __init__(self, spec: DrawdownBuySpec, instrument: InstrumentId, calendar: RebalanceCalendar,
                 reference: DropReference) -> None
    # D38. warmup(): {instrumento: {"1d": reference.warmup()}}. prepare(): reference.drawdown y drop_band por vela.
    # decide(): con el calendario vencido, el escalon de esa vela. Con un escalon, RebalanceBuy({instrumento: 1},
    # budget=monto, min_fill=1); con None, un DecisionRecord `skip` (drawdown_buy_no_drop). En los dos casos el
    # intervalo queda pasado. No mira la caja: si no alcanza, risk.plan la saltea (D4.4).
```

- **Pesos.** Una sola forma: cada activo con su peso y, si quiere, una
  condicion `when` (C6); si es falsa, su peso va a caja. Las condiciones son
  arboles de reglas que `prepare` evalua y que `decide` lee por la vista,
  nunca como arreglo.
- **Calendarios.** Diario, semanal, mensual y trimestral son la misma clase
  con un parametro. El rebalanceo por cambio de filtro es una opcion de la
  cartera, no un calendario. Cada config elige de `CALENDARS` con su propio
  `Literal`: la cartera `month`, `quarter` o `never`
  (`RebalanceSpec.every`); la compra por caida `day`, `week` o `month`
  (`DrawdownBuySpec.every`). Entre los dos cubren el catalogo entero.
- **Estado.** La cartera guarda entre ticks la etapa de su rebalanceo, los
  pesos del rebalanceo en curso, los reintentos, la ultima fecha hecha y los
  tramos disparados; la compra por caida, la ultima fecha. Es estado de la
  instancia, y la instancia es de una corrida (la arma `build_strategy`): no
  hay estado global (FM.10). En vivo se pierde en un reinicio (5.6).
- **Aportes.** Con `on_deposit: invest_by_weights`, la cartera lee
  `ctx.deposits` y pide `RebalanceBuy` con `budget` igual a ese monto.

La **compra periodica** (aportar y mantener, para diluir el momento de
entrada) no es una clase: es una cartera con `on_deposit: invest_by_weights`
mas los aportes del `RunSpec` (FM.4 y FM.5). No confundir con la escalera a la
baja de `engine/axes.py`, ni con la compra escalonada por caida, que si es una
clase porque el monto depende de la caida (D38).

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

Lo que hace por tick esta en 5.2: **una sola pasada** (un `poll`, una
decision, un envio). **Quien decide en cada tick lo escribe el loop, una vez**
(D6): `decide` corre solo para las estrategias con algun instrumento en
`tick.closing`, con `DecisionContext.closing`. `orders.due(now)`, el `poll`,
la traduccion, la comparacion contra el venue y la fila de valor cuota
(`NavRow`, una por tick, D15) corren en todo tick. Lo que
**no** hace: no vuelve a decidir dentro del mismo tick con lo que resulto de
su envio; no importa `venue.simulated`, `engine.clock.HistoricalClock`,
`engine.feed.HistoricalFeed` ni `ledger.reconcile.ExactReconciler`; no tiene
`isinstance` sobre venue, reloj, feed, estrategia ni conciliador; no tiene una
rama por modo; no conoce las fases del venue simulado (separa los movimientos
de caja por el **tipo** del evento); no construye `Adjustment`. Un test
estatico lo verifica (6.1).

### `engine/backtest.py` y `engine/twin.py` (composicion; D27)

```python
def load_venue_config(spec: RunSpec) -> tuple[SpecBook, CostBook]
    """La unica E/S de la composicion: lee instruments.yaml, assets.yaml y costs.yaml. Una vez por carga."""
def run(spec: RunSpec, data: Sequence[InstrumentData], *, specs: SpecBook, costs: CostBook) -> RunResult
    """Valida y construye (validate_run, que devuelve las estrategias construidas; validate_data) y arma
    HistoricalFeed + HistoricalClock + SimulatedVenue + Ledger(MemoryJournal, ForbidAdjustments) +
    PocketReconciler(ExactReconciler) + RiskManager + OrderManager + TradingLoop, dentro de money_context(), y
    corre. Al terminar: invariantes, comparacion contra el venue, cero Adjustment en el diario y
    assert_clean_flags().
    Sin E/S y sin estado global: dos llamadas en dos procesos con los mismos argumentos dan el mismo RunResult (FM.10)."""
class PocketReconciler(Reconciler):
    def __init__(self, inner: ExactReconciler, venue: SimulatedVenue) -> None
    """D35. check() llama a inner.check y despues compara cada clave (bolsillo = sleeve, mercado, activo) de
    venue.pocket_balances() contra Book.sleeve_balance, y al reves; una diferencia es ReconciliationError con la
    lista completa. Solo backtest: el vivo no tiene bolsillos."""
def run_pair(spec: RunSpec, data: Sequence[InstrumentData], *, specs: SpecBook, costs: CostBook) -> PairResult
    """La corrida y su gemela a 1x (D27). Si ninguna estrategia tiene apalancamiento mayor que 1, la gemela es None."""

# twin.py
def unlevered_twin(spec: RunSpec) -> RunSpec | None
    """Transformacion pura de la config: leverage 1 y cada % sobre lo puesto (de las salidas y de la escalera)
    reemplazado por su fraccion de precio, con exits.margin_pct_to_price (la misma funcion que usa la corrida
    apalancada). Sin logica de decision y sin casos especiales."""
def compare_round_trips(levered: RunResult, unlevered: RunResult) -> tuple[TwinDifference, ...]
```

`run` recibe el `SpecBook` y el `CostBook` ya cargados: cargarlos de YAML en
cada corrida seria E/S escondida en el camino que se repite miles de veces.
`backtest.py` es el unico modulo que conoce las piezas concretas de backtest,
y **solo construye objetos y llama**: la construccion de estrategias
(`build.py`) y `validate_run` son compartidas. El equivalente de vivo (Fase 6)
arma `WallClock + BinanceVenue + LiveFeed +` el conciliador con tolerancia,
con el mismo loop, `build_strategy` y `validate_run`; `validate_data` es solo
de backtest.

### `engine/results.py` (FM.5, FM.8, F4.12, DM4, D15, D21, D27, D28, D32)

```python
@dataclass(frozen=True)
class RunResult:
    run_id: str
    spec_hash: str
    journal: tuple[LedgerEvent, ...]
    decisions: tuple[DecisionRecord, ...]     # lo que se decidio en cada tick, aunque no genere orden
    nav: pd.Series                            # valor cuota float, una fila por tick, con la etiqueta de NavRow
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
    risk_per_trade: Mapping[str, float]       # estrategia de señales -> nominal de la config: fraction x stop_pct (DM4).
                                              # Sin stop, fraction
    declarations: tuple[str, ...]             # todo lo que la corrida aproxima (specs, tramos, BNB, resolucion, sin tope...)
    leverage_axis: bool                       # alguna estrategia corrio con apalancamiento mayor que 1 (D27)
    twin_run_id: str | None
    ruined_at: Instant | None                 # D32

@dataclass(frozen=True, slots=True)
class RoundTrip:                              # de plano a plano, por estrategia e instrumento
    strategy_id: str; instrument: InstrumentId; side: str
    entry_time: Instant; exit_time: Instant; entry_fill_at: Instant; exit_fill_at: Instant
    avg_entry: Amount; avg_exit: Amount
    qty: Amount; entry_notional: Amount; margin: Amount; leverage: int
    rungs_filled: int                         # escalones que llenaron (0 en una entrada simple, D37)
    levels: tuple[LevelReport, ...]           # records.LevelReport: los niveles con los que entro, en las dos unidades
    risk_of_capital: float                    # el PLANEADO al decidir la entrada (DecisionRecord.risk_of_capital): margen
                                              # x stop / capital. En una escalera, con la escalera llena, aunque los
                                              # escalones no hayan llenado (DM4)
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
    con el motor semilla y para las metricas heredadas. Se escribe en el paso 24, despues de venue/simulated.py."""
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
    deja de existir, **sin alias** (autorizado por Santi): ese caso de rechazo
    de `tests/test_backtest.py` construye la `StrategySpec` fuera de su
    `pytest.raises`, y con un alias un `"ladder"` suelto tendria que ser una
    config valida sin escalones ni stop. Se cambia esa linea del test (6.5).
  - **`sizing`.** `SizingSpec` es `{kind: fixed_fraction, fraction}`: la unica
    forma de escribir el tamaño (DM4). El apalancamiento sigue en el campo
    `leverage` de la estrategia, que ya existe.
  - **El bloque `risk` de la `StrategySpec`** (`sl_pct`, `tp_pct`: existe hoy
    y no es un sizer) se conserva: si `exits` falta, las salidas se derivan de
    el (`sl_pct` → `stop`, `tp_pct` → `take_profit` `exit`) mas `signal`;
    `risk` con algo y `exits` a la vez es error. `ExitSpec` es una union
    discriminada por `kind` y `mode` (4.5).
  - **`buy` y `sell`** pasan a ser opcionales en el tipo; el validador los
    sigue exigiendo con `direction: long` y `both`, como hoy. Con
    `direction: short` el schema **no agrega ningun rechazo**: que una
    estrategia solo corta traiga `short_entry` y `short_exit` y no traiga
    `buy` ni `sell` lo exige `validate_run`, por la razon de DM4 (el caso
    parametrizado de `tests/test_backtest.py`). **Decision de este diseño:**
    asi no hace falta tocar una segunda linea de un test existente, y el
    rechazo ocurre igual antes del primer tick. Si algun dia ese test se
    reescribe, la regla se muda al schema.
  - **Validadores nuevos**, solo de lo que sale de la config de una estrategia
    (DM4): mas de una orden en reposo del lado favorable (`exit` y `trailing`
    a la vez); `levels` vacio o no creciente; de la escalera, `max_rungs >=
    1`, `step_pct`, los pesos y los multiplicadores positivos, `stop_pct`
    presente (D37), y una pieza `stop` suelta en `exits` junto a la escalera es
    error (su stop es `entry.stop_pct`). Los pesos de la escalera no tienen
    que sumar nada: son relativos.
  - **Lo que no se valida aca**: la regla del stop con apalancamiento (D8,
    en `venue/margin.py`), el tamaño declarado (D36), los arboles del corto y
    la geometria de la escalera (D37): los valida `validate_run`.
- `config/portfolio.py` (nuevo): `PortfolioSpec` con `kind: Literal["portfolio"]`,
  `market: Literal["spot"]` (DM3), `quote`, `weights`, `rebalance` (`every`,
  `also_on_filter_change`, `max_buy_retries`), `reserve`, `on_deposit`. No
  tiene `sizing` (DM4). Y, desde el paso 26b, `DrawdownBuySpec` (D38), con
  `kind: Literal["drawdown_buy"]`, `strategy_id`, `market: Literal["spot"]`,
  `symbol`, `quote`, `sleeve`, `priority`, `every` (`Literal["day", "week",
  "month"]`), `max` y `steps` (lista de `{drop, amount}`). `max` es una
  union por clave: `{rolling_days: int}` (`>= 1`) o `{level: float}`
  (positivo); si falta, `{rolling_days: 730}`. `drop` y `level` son `float`
  (umbrales de decision) y `amount` es `Decimal` (D16). Valida: al menos un
  escalon; la primera caida es 0; las caidas estrictamente crecientes y
  menores que 1; los montos positivos. Los montos no tienen que crecer. El
  mismo paso suma la etiqueta `drawdown_buy` a la union `StrategyConfig` de
  `config/loader.py` y la estrategia a `_owned` de `config/run.py` (D9).
- `config/run.py` (nuevo): `RunSpec` y `load_run(path) -> RunSpec`. Campos:
  la cuenta (`account`: moneda, capital inicial, aportes y, desde el paso
  26c, movimientos entre sleeves); `sleeves` (cada
  uno con su `weight` y sus `wallets`, D10); el venue simulado (`venue`: spec
  book, escenario de costos, modelo de fill, **`resolution`** con su
  predeterminado y la lista `base_bar`, `participation` con su lista
  `no_volume`, politica de funding, **`no_funding`**: los perpetuos que corren
  sin funding, D24); el riesgo (`risk`: `entry_buffer_bps`,
  `max_complements`, `exposure_caps`); `default_sizing` (D36); la ventana;
  `liquidate_at_end`; `on_gap`; y las estrategias. La cuenta no programa
  retiros (D15). El colchon de entrada esta bajo `risk` y no bajo `venue`:
  es del riesgo, y el vivo tambien lo necesita. Valida **solo lo que sale de
  la config**: D9 (una moneda, una billetera, un dueño); una sola moneda de
  cuenta (D13); pesos de los sleeves que suman 1, ningun sleeve con el nombre
  reservado, y cada sleeve con plata en las billeteras donde opera y solo en
  esas (D10).
  - **Paso 26c (D39).** `account.contributions` admite un aporte o una
    lista (un validador previo envuelve el suelto, como el peso suelto de
    una cartera). Los campos de calendario de un aporte (`amount`, `every`,
    `day`, `at_utc`, `from`, `to`) pasan a una base comun; el aporte suma
    `sleeves` (pesos por sleeve que suman 1; si falta, el `RunSpec` lo
    completa con los pesos de los sleeves) y un movimiento
    (`account.moves`, lista) suma `from_sleeve`, `to_sleeve` y `market`. El
    `RunSpec` valida que los sleeves nombrados existan, que origen y destino
    sean distintos y que los dos tengan esa billetera. `SleeveSpec.weight`
    pasa de positivo a `>= 0` (un sleeve que arranca en 0, D39); la suma 1
    no cambia.
- `config/loader.py` (se toca): `load_strategy` devuelve un `ResolvedStrategy`
  para `kind: signal` como hoy, y `load_strategy_config(path) -> StrategyConfig`
  (union) para el motor. **`resolve()` cambia en dos lineas**: arma
  `buy=trees.get("buy")` y `sell=trees.get("sell")`, y `ResolvedStrategy.buy`
  y `sell` pasan a `tuple | None`. Hoy hace `trees["buy"]`, que con una
  estrategia solo corta daria `KeyError`. Para todo lo que existe el resultado
  es el mismo (test de regresion). Los arboles de una cartera (`when`,
  `trigger`) se resuelven con el mismo `prepare_rule_cache`.

Lo que depende de las specs del instrumento o de los datos (la grilla del
trailing, la serie de 1 minuto, los grupos de los topes) no se puede validar
en `config`: lo validan `engine.validate.validate_run` y `validate_data`,
antes del primer tick (5.1).

### `rules/_psar.py` (se toca, paso 9; D30)

`_warmup_psar(cfg)` pasa a leer una tabla `_PSAR_MEASURED_CONVERGENCE` por
`(af_start, af_step, af_max)` y devuelve `ceil(1,5 x medido)`. Una aceleracion
que no esta en la tabla levanta `ValueError` con el mensaje "aceleracion sin
warmup medido". El valor para (0.02, 0.02, 0.2) sigue siendo 413: nada de lo
que existe cambia. El calculo `_calc_psar` no se toca.

### `rules/_drawdown.py` (nuevo, paso 10)

Indicador `drawdown_from_high` (rol `dd`: `close / max(high, window) - 1`, con
`window` en velas del timeframe) y reglas `drawdown_below` (`dd <= -dd_pct`) y
`drawdown_above`. El paso 26b saca la comparacion a una primitiva publica,
`drawdown_reached(dd, depth)` (`dd <= -depth`, sobre un `float`, un arreglo o
una `Series`), que usan las dos reglas y `drop_band` (D38): la comparacion
existe una sola vez. El mismo paso saca la formula a otra,
`drawdown_series(high, close, window, min_periods) -> pd.Series` (`close /
high.rolling(window, min_periods).max() - 1`): el indicador la llama con
`min_periods = window` (`NaN` hasta llenar la ventana) y `RollingHigh` con
`min_periods = 1` (D38). Sigue `registrar-indicador` entero: `PARAM_POOL`,
`INDICATOR_SPECS`, fixture de paridad, referencia externa (no hay en TA-Lib: se
verifica contra un calculo ingenuo con un loop, como el VWAP rolling), warmup
(`window`), guard de truncamiento.

### Codigo existente que se toca

| Archivo | Cambio | Por que |
|---|---|---|
| `data/candles.py` | Extraer la lectura a arreglo de `read_candles` a una funcion privada compartida | D5. `read_candles` no cambia su salida |
| `data/resample.py` | `FrameCache` guarda el OHLC y el volumen enteros de 1m; `exact(tf) -> pd.DataFrame` en `int64`, tambien para `"1m"`; chequeo de desborde del volumen; `load_frames` lee una vez | D5, D7 |
| `research/holdout.py` | `load_frames_sealed` sin cambios de firma (el cache ya trae enteros); `read_daily_exact_sealed` nueva; el chequeo posterior cubre `exact` | D5, FM.9 |
| `config/schema.py` | Campos y validadores de la seccion 4.5; `Entry` pierde `"dca"`; `buy` y `sell` opcionales en el tipo | DM3, DM4, D18, D28, D36, D37, FM.1, FM.2 |
| `config/loader.py` | `load_strategy_config`; dos lineas de `resolve()` y el tipo de `ResolvedStrategy.buy` y `sell` | DM3 |
| `rules/_psar.py` | `_warmup_psar` por aceleracion | D30 |
| `tests/test_backtest.py` | **Una sola linea**: en el caso parametrizado de `test_unsupported_axes_are_rejected`, `{"entry": "dca"}` pasa a ser una escalera escrita como objeto (6.5). Autorizado por Santi | `config/` |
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
en la interfaz (`append_batch`). Tambien queda fijado que **la regla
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

**Que es la cantidad de una posicion spot:** el **saldo neto** del
activo base. Una compra de 0,01234 BTC con comision de 0,00001234 BTC deja
`qty = 0,01232766`, no 0,01234. El **polvo** no es un campo: es lo que queda
cuando el viaje cierra (lo que no se puede vender por el paso, la cantidad
minima o el nocional minimo; `venue.instruments.is_unsellable`). Queda en la
misma posicion con `is_open = false`, con su costo base, valuado en el equity;
y **se funde con la posicion siguiente del mismo dueño**: la proxima compra
suma sobre esa cantidad y ese costo. Asi el polvo nunca pasa de un paso de
cantidad (simulado: sin fundir, 600 viajes de 1.000 USDT dejan 121 USDT sin
vender; fundido, 0,6).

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
  posiciones**. Violarla es `InvariantViolation`; nunca se fuerza a
  cero (restriccion 2 del bloque F3).
- **I4, posiciones.** En spot, `balance(spot, base) == qty` de la posicion (o
  de la tenencia) de ese activo: exacta, **sin termino libre**. En
  USD-M, `side_sign x qty` es la suma con signo de las cantidades de sus fills
  (`qty` se guarda sin signo) y `margin` la suma de sus `margin_delta`.
- **I5, sleeves.** Para cada `(market, asset)`, la suma de las partes de los
  sleeves es el saldo.
- **I6, contenido propio** (D26, cambio c): lo que I1 e I2 no pueden ver
  porque leen el mismo asiento.
  - a. Posicion plana (`qty == 0`) implica `cost_basis == 0`,
    `entry_notional == 0` y `margin == 0`.
  - b. Al cerrar un viaje de USD-M, `suma de realized_pnl == s_pos x (suma de
    quote_qty de los fills que reducen - suma de quote_qty de los que
    abren)`, exacta, y no depende de como se repartio el nocional (53,2883 en
    un largo 5x con tres entradas, tres fundings y tres salidas; tambien en
    corto con specs neutrales). **En spot no hay un I6b**: la igualdad
    equivalente (`realizado == ventas - compras + comisiones en base a su
    valor - costo del residuo que entro + costo del residuo que sale`) es
    algebraicamente I2 restringida al viaje y no agrega nada. En spot el
    contenido propio viene de I6c.
  - c. **El costo unitario solo se mueve como cada asiento permite.**
    Es un chequeo **local, por evento**: compara la posicion antes y despues
    de cada asiento (`check_unit_cost_step`), en aritmetica exacta (enteros en
    unidades de la precision, o `Fraction`; sin dividir ni redondear). Con
    `c` el costo (`cost_basis` en spot, `entry_notional` en USD-M), `q` la
    cantidad, `b` y `a` por "antes" y "despues", y `u` la precision del quote:

    | Asiento | Que tiene que cumplir |
    |---|---|
    | Compra, apertura o aumento (un fill de `q_f` a precio `p`) | El costo unitario nuevo queda entre el anterior y el precio del fill: `min(c_b / q_b, p) x q_a - u <= c_a <= max(c_b / q_b, p) x q_a + u`. Si antes no habia cantidad, el costo unitario anterior es `p` |
    | Venta o reduccion parcial | El costo unitario no cambia, salvo el redondeo del reparto: `abs(c_a x q_b - c_b x q_a) <= u x q_b` |
    | Comision en el activo base (monto `a`, al precio `p` del fill, que llega en el argumento `fill`) | `q_a == q_b - a` y `abs(c_a - (c_b - a x p)) <= u` |
    | Cierre total, liquidacion | I6a |
    | Cualquier otro evento | La posicion no cambia |

    **Que cuenta `k`:** cada asiento que toca `cost_basis` o `entry_notional`
    (un fill, una comision en base, un reparto parcial) tiene **una** unidad
    de holgura propia. No hay un contador acumulado ni un rango que se
    ensanche con el tiempo: un rango acumulado, con comision en base, casi
    nunca se cierra (despues de 600 viajes aceptaria cualquier costo entre
    0,54 y 1,36 veces el real). El chequeo local atrapa una lectura mala del
    polvo (0,00000766 BTC con costo de 156.501 por BTC) en el asiento que la
    produce.
  - d. Todo saldo, toda parte de sleeve, todo costo y todo margen es multiplo
    de la precision de su activo (F3.5, que antes no se asertaba).

**Cotas sobre lo que informa el venue.** El libro copia los montos del
venue (D26), asi que si el venue calcula mal, las invariantes de arriba
cierran igual. `Book.apply` verifica cuatro cosas baratas con campos que los
eventos ya traen; si alguna falla, es `LedgerError` y el evento no entra. Son
**cotas**, no un segundo calculo del flujo: el saldo se sigue moviendo con lo
que informo el venue.

| # | Sobre | Que exige | Que atrapa |
|---|---|---|---|
| a | `FundingPayment` | El signo del flujo: `signo(wallet_flow) == -lado x signo(tasa)` (o cero). El libro conoce el lado de la posicion | El signo del funding invertido **dentro del venue**, que la comparacion libro contra venue no ve |
| b | `Fill` | `quote_qty` a menos de una unidad de `qty x price`, del lado que corresponde: en una compra `0 <= quote_qty - qty x price < u`; en una venta `0 <= qty x price - quote_qty < u` | Un monto en quote que no sale de esa cantidad y ese precio; un redondeo hacia el lado que crea dinero |
| c | `Liquidation` | `realized_pnl == lado x (quote_qty - entry_notional)` | Un venue que reparte cualquier cosa entre PnL y cargo: sin esto el asiento solo exige la suma, y el cargo de liquidacion apartado de las comisiones quedaria mal sin detector |
| d | `Fill` que reduce (USD-M) | La perdida no supera el margen liberado: `-realized_pnl <= -margin_delta + u` | Un fill mas alla de la liquidacion (D8) |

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
| `Commission` en el activo base del fill (compra spot, D11) | base `-amount`; `qty - amount`; `V = quantize(amount x precio del fill, CHARGE)`; `cost_basis - V`; `commissions += V`. Si el fill fue a nombre de la cuenta, lo mismo sobre la tenencia. Exige `amount < qty` de la posicion (o de la tenencia): con `amount == qty` quedaria `qty = 0` con `cost_basis = c_b - V`, que no tiene por que ser cero (I6a), y con mas, negativa | No existe: `LedgerError` |
| `Commission` en un tercer activo (D11) | saldo del activo `-amount`; tenencia: `qty - amount`, `B = split(cost_basis, amount, qty)`, `cost_basis - B`; caja en quote del sleeve del fill `-B` y del sleeve `cuenta` `+B` (el saldo de la billetera no cambia); `commissions[sleeve del fill] += B`. Con la tenencia en cero o menor que `amount`: `LedgerError` | Igual, en la billetera USD-M |
| `FundingPayment` | No existe (FM.6): `LedgerError` | saldo `+wallet_flow`; `funding_paid -= wallet_flow`; `margin + margin_delta`. Si se pago: exige `wallet_flow <= margin_delta <= 0` y, si hubo excedente (`margin_delta > wallet_flow`), que el margen quede en cero (D8). Si se cobro: exige `margin_delta == 0`. Cota a |
| `Liquidation` | No existe | saldo `+realized_pnl - liquidation_fee`; `realized += realized_pnl`; `liquidation_fees += liquidation_fee`; `qty`, `entry_notional` y `margin` a cero. Exige `realized_pnl - liquidation_fee == -margin` y `liquidation_fee >= 0`; **no** exige signo de `realized_pnl`. Cota c |
| `Adjustment` | Lo decide la `AdjustmentPolicy`: en backtest, `LedgerError` siempre. El asiento de uno admitido es de la Fase 5 | Igual |

Ejemplos calculados con estos asientos:

- **Compra spot con comision en base.** 1.000 USDT; compra de 0,01234 BTC a
  60.000 (`Q = 740,40`), comision 0,00001234 BTC (`V = 0,7404`). Queda: quote
  259,60; `qty = 0,01232766`; `cost_basis = 739,6596`; comisiones 0,7404. I2:
  `1.000 - 0,7404 = 259,60 + 739,6596`. Venta de 0,01232 a 61.000
  (`Q = 751,52`): `B = 739,20`, realizado 12,32; quedan 0,00000766 BTC con
  costo 0,4596 (60.000 por BTC: el costo unitario no cambio, I6c). El viaje
  cierra (`CLOSE`) con ese residuo.
- **Specs neutrales.** `q = 0,01234567`, `p = 61234,56789012`: `q x p
  = 755,9817677640177804`. El venue informa `Q = 755,98176777` (compra, hacia
  arriba); el libro debita `Q` y suma `Q` al costo base. No queda nada abierto
  por 5,98e-9, y no hace falta ninguna tolerancia: la cota b admite ese
  redondeo (menos de una unidad, hacia arriba en una compra) y I6c tambien
  (una unidad por asiento).
- **Funding contra el margen.** 3.000 USDT, 3x: nocional 8.940 (0,149
  BTC a 60.000), margen 2.980, comision 8,94, caja libre 11,06. Trece eventos
  de 0,894 pagados: saldo 2.979,438, margen 2.968,378, caja libre 11,06 (no
  cambia). Liquidacion: `realized_pnl - liquidation_fee = -2.968,378`; saldo
  final 11,06.
- **Funding que supera el margen.** Margen que queda 1,20, pago de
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
no deja plano; en **spot** un `CLOSE` si admite residuo, y el libro no
puede distinguirlo de un `REDUCE` porque no conoce el paso de cantidad: lo
garantiza la funcion unica `instruments.flat_after_fill`, que
`translate.flat_after` envuelve); un fill que cruza
cero; `realized_pnl` o `margin_delta` distintos de cero en spot; las cuatro
cotas de arriba; `Commission` negativa, o cuyo `fill_trade_id` no existe, o
cuyo sleeve no es el de su fill, o en el activo base de un instrumento de
USD-M, o en el activo base por un monto **igual o mayor** que la cantidad de
la posicion o de la tenencia (se llevaria toda la compra: el mensaje lo dice
con el monto, la cantidad y el instrumento; **decidido por Santi**,
2026-10-14: no es un `InvariantViolation` de I6a despues de aplicar), o en un
tercer activo con la tenencia en cero o insuficiente; un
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

### 4.3 Ordenes, fills, specs y registros

Los tipos estan en la seccion 3 (`venue/base.py`, `venue/instruments.py`,
`engine/records.py`). Dos notas de datos:

- Los precios del venue simulado viven como `int64` en 1e-8 mientras recorre
  velas (D23) y pasan a `Decimal` con `from_scaled` al emitir un fill. Los
  niveles se calculan en `Decimal`, se cuantizan al tick y se guardan tambien
  como entero en 1e-8, con `money.to_scaled`, para comparar contra la vela.
- El venue lleva saldo **libre** y **bloqueado** (en spot, una venta en
  reposo bloquea sus monedas y una lista las bloquea una sola vez, D29; una
  compra en reposo bloquea su quote; en USD-M, el margen aislado y el de las
  ordenes de entrada en reposo), y ademas **por bolsillo** (D35). El libro
  lleva el total y la parte de cada sleeve.

El registro de decisiones (`DecisionRecord`) es lo que se compara en el guard
de look-ahead y en el simulador de vivo, y lo que en la Fase 6 se compara
contra el vivo (tracking error).

### 4.4 Archivos de configuracion nuevos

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
del quote**; limites de trailing coherentes (`minimum <= maximum`, los
dos multiplos de `step`).

`config/venue/costs.yaml` (D13):

```yaml
scenarios:
  exploratorio:          # el de config/research/exploratorio.yaml, costos.base
    source: "config/research/exploratorio.yaml, costos.base"
    markets:
      spot:      {maker: "0.0010", taker: "0.0010", fee_asset: quote, slippage_bps: "5"}
      usdm_perp: {maker: "0.0010", taker: "0.0010", fee_asset: quote, slippage_bps: "5"}
  sensibilidad:          # costos.sensibilidad
    source: "config/research/exploratorio.yaml, costos.sensibilidad"
    markets:
      spot:      {maker: "0.0020", taker: "0.0020", fee_asset: quote, slippage_bps: "10"}
      usdm_perp: {maker: "0.0020", taker: "0.0020", fee_asset: quote, slippage_bps: "10"}
  reproduccion:          # para comparar contra el motor semilla (seccion 6.3): todo el costo como comision, sin slippage
    source: "seccion 6.3 del diseño de la Fase 2"
    markets:
      spot:      {maker: "0.0015", taker: "0.0015", fee_asset: quote, slippage_bps: "0"}
      usdm_perp: {maker: "0.0015", taker: "0.0015", fee_asset: quote, slippage_bps: "0"}
  binance_2026_10_bnb:   # lo que paga hoy la cuenta de Santi: VIP 0, comisiones con BNB
    as_of: 2026-10-09
    source: "capturas de la cuenta de Santi del 2026-10-09 (fuera de git)"
    declares:
      - "descuento por BNB cobrado en la moneda de la cuenta: no se modela la tenencia de BNB ni su precio"
      - "comisiones de 2026 aplicadas a toda la historia"
      - "slippage de 5 puntos basicos, el del exploratorio 1; el de PAXG se afina en el research"
    markets:
      spot:      {maker: "0.00075", taker: "0.00075", fee_asset: quote, slippage_bps: "5"}
      usdm_perp: {maker: "0.00018", taker: "0.00045", fee_asset: quote, slippage_bps: "5"}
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
      spot:      {maker: "0.0010", taker: "0.0010", fee_asset: received, slippage_bps: "5"}
      usdm_perp: {maker: "0.0002", taker: "0.0005", fee_asset: quote, slippage_bps: "5"}
    overrides:
      - {market: spot, symbol: PAXGUSDC, taker: "0.00095"}
```

Una excepcion puede pisar `maker`, `taker` y `slippage_bps`; nunca
`fee_asset`, que es del mercado. La de PAXGUSDC solo se
aplica en una corrida cuya moneda de cuenta sea USDC (D13); esta para dejar
escrita la tabla.

### 4.5 Cambios al schema YAML de estrategias, con ejemplos

Lo que ya existe sigue valiendo: `dev_smoke.yaml` y cada celda del
pre-registro del exploratorio cargan igual y dan el mismo `ResolvedStrategy`
(test de regresion, seccion 6). Las unidades de cada porcentaje las fija D28,
no la config: **todo sobre lo puesto (stop, take profit, escalones de
ganancia, activacion del trailing, caidas y stop de la escalera), salvo la
distancia del trailing y la del trinquete, que van sobre el precio.** A 1x es
lo mismo. El tamaño se escribe de una sola forma: `sizing.fraction` (que parte
del capital de la estrategia va a cada operacion), `leverage` y el stop (DM4).

Las reacciones B, D y el trinquete se escriben como en la tabla de D18
(`mode: lock_stop`; `mode: trailing` con `pct` y `trail_pct`; `signal` con
`on_profit: {ratchet_offset_pct: ...}`).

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
escalon no vende). El stop de 15% de lo puesto es 5% del precio: cumple el
tope de 30% y la formula exacta (a 3x la liquidacion del largo esta a 33,07% del
precio). El motor corre esta variante con su gemela a 1x: los mismos niveles
de precio, sin apalancamiento (D27).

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
(tabla de D37). El riesgo nominal es 15% x 30% = 4,5% del capital de la
estrategia (`RunResult.risk_per_trade`, DM4). Con escalera no se escribe una
pieza `stop` en `exits` (su stop es `stop_pct`).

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

**Compra escalonada por caida desde un maximo** (D38; el ejemplo de Santi):

```yaml
kind: drawdown_buy
strategy_id: btc_compra_por_caida
market: spot                    # el unico valido
symbol: BTCUSDT
quote: USDT
sleeve: acumulacion             # su reserva es la caja de este sleeve
every: week                     # day | week | month
max: {rolling_days: 365}        # si falta, {rolling_days: 730}; o un nivel fijo: {level: 100000}
steps:                          # caida desde el maximo -> monto en quote; la primera caida es 0
  - {drop: 0,   amount: "10"}    # caidas sin comillas (float); montos con comillas (Decimal, D16)
  - {drop: 0.1, amount: "20"}
  - {drop: 0.2, amount: "30"}
  - {drop: 0.7, amount: "70"}    # Santi dio 0, 10, 20 y 70%; los intermedios se agregan como filas
```

Con 25% de caida compra 30 USDT (el ultimo escalon cuya caida no pasa de
25%); con 75%, 70. Sin caja suficiente en el sleeve, no compra ese intervalo.

**La corrida, con aportes** (FM.5, `config/run.py`; el research la arma en
codigo desde su pre-registro, el YAML es para corridas sueltas):

```yaml
run_id: ejemplo_compra_periodica
account:
  quote: USDT                             # una sola moneda de cuenta por corrida (D13)
  initial: "1000"
  contributions: {amount: "100", every: month, day: 1, at_utc: "00:00", from: 2019-01-01, to: 2023-09-30}
  # uno o una lista; con `sleeves: {acumulacion: "1"}` el aporte va entero a ese sleeve (D39)
  # moves: [{amount: "50", from_sleeve: default, to_sleeve: acumulacion, market: spot, every: month, day: 15,
  #          at_utc: "00:00", from: 2019-01-01, to: 2023-09-30}]   # movimientos entre sleeves (D39)
sleeves:
  default: {weight: "1", wallets: {spot: "1"}}   # cada sleeve dice a que billeteras va su plata (D10)
venue:
  spec_book: real                         # real | neutral (D24)
  cost_scenario: binance_2026_10_bnb
  fill_model: {kind: pessimistic, penetration_bps: "5", stop_slippage_bps: "10"}
  resolution: {default: one_minute, base_bar: []}          # los que se resuelven por vela base se nombran (D7)
  participation: {fraction: "0.10", window_minutes: 60, no_volume: []}   # null lo apaga; los sin volumen se nombran (D4.2)
  funding_pricing: candle_open
  no_funding: []                          # perpetuos que corren sin funding, nombrados (D24)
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
   `money_context()` y llama `validate_run(spec, specs, costs)` y
   `validate_data(spec, specs, data)` (lista completa en seccion 3,
   `engine/validate.py`). `validate_run` construye cada estrategia con
   `build_strategy`, que traduce una sola vez cada % sobre lo puesto a
   fraccion de precio (D28) y arma la entrada y el `FixedFraction`; una
   escalera que no se puede armar (D37, A2 incluido) es un problema mas. Lo
   que no pasa corta aca, con todos los motivos juntos, antes de correr nada.
4. Arma `HistoricalFeed(data, base_bar=...)`, `HistoricalClock(barras base,
   trade_start, end)`, el calendario de aportes (`build_cash_schedule`, con
   los cierres del reloj), `SimulatedVenue(feed, specs, costs, fill_model,
   ..., pockets=...)`, `Ledger(MemoryJournal(), specs.assets,
   account_quote=..., adjustments=ForbidAdjustments())`,
   `PocketReconciler(ExactReconciler(), venue)` (D35),
   `RiskManager`, `OrderManager` y `TradingLoop`.
5. `TradingLoop.run()` llama `feed.refresh` y, para cada estrategia,
   `prepared = strategy.prepare({i: feed.frames(i) ...})` y
   `feed.attach(strategy.id, prepared)` (y otra vez cada vez que
   `feed.generation()` cambia, que en backtest no pasa): indicadores
   (`populate_indicators`) y arboles (`evaluate_tree`) sobre todo el frame,
   warmup incluido, como el motor semilla (M6). Las señales quedan detras de
   la `MarketView`; la estrategia no se las queda.
6. **El apalancamiento.** El loop llama `venue.set_leverage(instrumento, L)`
   para cada instrumento de USD-M (`LoopSettings.leverage`, que la composicion
   junto de las estrategias construidas). Es la unica vez en la corrida (D29).
   Si el venue no lo acepta, la corrida no arranca (`LoopError`).
7. **El capital inicial.** El loop hace un primer `venue.poll` en la apertura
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
     calculados desde el precio del fill (`attached_level`); si una pata con
     `level` ya quedo cruzada, la rechaza y cancela sus escalones (D33,
     punto 6).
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
   - **Los aportes** programados para `T`, y despues los movimientos entre
     sleeves (D39).

   Devuelve `VenueFill`, `VenueFunding`, `VenueLiquidation`,
   `VenueCashMovement` y `VenueOrderUpdate`, en orden de `seq`.
4. **Al libro, lo anterior a la caja.** Para cada evento que no es un
   movimiento de caja (se distingue por el **tipo** del evento),
   `translate.to_ledger(event, ctx)` lo convierte en eventos del libro
   (`Fill` + `Commission`, `FundingPayment`, `Liquidation`) con `sleeve` y
   `strategy_id` del `OrderTag` que guarda el `OrderManager` (en funding y
   liquidacion, los del dueño de la posicion), copiando los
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
6. **Valuacion, antes de los aportes.** `book.mark(precios de cierre
   <= T)` da el equity mark-to-market (F4.12, FM.8); el loop agrega la
   `NavRow` del tick (`equity / cuotas`, etiqueta `L`, D15). Si hay cuotas y el equity es
   menor o igual a cero, la corrida termina aca (`ruined_at = T`, D32).
7. **Aportes.** Cada `VenueCashMovement` de `T` se convierte en un `Deposit`
   por sleeve (o, la pata de salida de un movimiento entre sleeves, en un
   `Withdrawal`, D39), con las partes del calendario (por su `ref`) y con las
   cuotas al valor cuota del paso 6: emitidas hacia abajo, rescatadas hacia
   arriba. Entran con `append_batch`.
8. **Comparacion contra el venue.** `reconciler.check(ledger.book,
   account_snapshot(venue, T))`: saldos por `(mercado, activo)`, y cantidad,
   margen y nocional de entrada por posicion. En backtest la tolerancia es
   cero, y el conciliador compara ademas la caja de cada sleeve contra su
   bolsillo (`PocketReconciler`, D35): una diferencia es
   `ReconciliationError` y la corrida termina (D26).
9. **Decision, una vez por tick.** Para cada estrategia con algun
   instrumento en `tick.closing` (D6; aca, las de vela base 1h sobre BTC),
   `strategy.decide(DecisionContext(now=T, view=feed.view(T), ...))`.
   `SignalStrategy` lee la señal de la vela `L` (cerrada) por la vista; corre
   el catalogo de salidas sobre la posicion abierta (`ExitRule.on_close`, y
   `combine`: tocar el take profit en `lock_stop` o un escalon en `step_stop`
   sube el stop, la señal con ganancia pone el trinquete, un stop que
   dispararia al instante se vuelve salida a mercado, la señal sin ganancia
   sale a mercado) y el de entradas (flanco, conflicto, `flip`). Se suman las
   intenciones del propio `OrderManager` (`orders.due(T)`), de todas las
   estrategias, decidan o no en este tick (D6). Cada intencion queda en el
   registro de decisiones.
10. **Riesgo.** `risk.plan(intents, book.snapshot(), orders.view(), view, T)`:
    ordena (D4.4), dimensiona con la formula de DM4 (que reserva la
    comision), aplica el tope del bloque cripto (F4.6), valida la regla de
    distancia (F4.8, `margin.check_stop`), cuantiza (`quantize_qty`,
    `quantize_price`) y descarta lo que queda bajo el nocional minimo. Arma
    `OrderRequest`s y `OrderList`s con `build_client_order_id` y
    `build_list_id` (D17), y el `OrderTag` de cada id en `OrderPlan.tags`.
    Cada entrada queda en el registro de decisiones con sus niveles
    (`DecisionRecord.levels`) y lo que arriesga (`risk_of_capital`, DM4).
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

Tick `T` = cierre de la vela diaria del primer dia del trimestre. Los tres
tiempos de D34, cada uno en un tick:

1. **`T`, venta.** `RebalanceCalendar.due(etiqueta, ultimo)` es verdadero; la
   cartera arma los pesos (condiciones `when` leidas en `T`), los guarda y
   emite `RebalanceSell`. `risk.plan` resuelve `rebalance_targets` con los
   precios de `T` y manda solo las ventas; una diferencia bajo el nocional
   minimo no se opera y la deriva se anota.
2. **`T + 1 dia`, compra.** El `poll` trae los fills de las ventas; la cartera
   ve por `ctx.orders` que no quedan abiertas y emite `RebalanceBuy(budget=None)`
   con los pesos guardados. `risk.plan` recalcula con la caja real y manda las
   compras por monto (D19): no se rechazan por saldo.
3. **`T + 2 dias`, control.** Compras llenas: el rebalanceo queda hecho y
   corre la fecha. Una compra que no entro se reintenta, hasta
   `max_buy_retries`; agotado, `REBALANCE_INCOMPLETE` (D34).

Un tramo de reserva cuyo disparador (`drawdown_below`, evaluado por el arbol
en `T`) se prende emite `RebalanceBuy` con `budget` = `fraction_of_reserve` x
reserva inicial del periodo, si queda reserva.

### 5.4 Un aporte

1. `CashSchedule` tiene 100 USDT a la billetera spot, con fecha nominal el dia
   1 a las 00:00; `build_cash_schedule` lo llevo al primer cierre de vela base
   igual o posterior, `T`, con sus partes por sleeve (D15).
2. En el `poll` de `T` el venue lo emite como `VenueCashMovement` con su `ref`
   y acredita cada parte en su bolsillo. El loop **valua primero** (paso 6 de
   5.2) y despues asienta un `Deposit` por sleeve en una sola alta, con las
   cuotas que emite a ese valor cuota.
3. Con `on_deposit: invest_by_weights`, la cartera lee el aporte en
   `ctx.deposits` y emite `RebalanceBuy` con `budget` igual al monto; con
   `hold_cash`, queda en caja hasta el rebalanceo.

### 5.5 Caminos de error

Toda corrida que no arranca levanta `RunConfigError` con todos los motivos
juntos (`validate_run`, `validate_data`); toda corrida que se corta en el
medio termina con la excepcion, sin `except` alrededor.

| Caso | Que pasa | Donde |
|---|---|---|
| Orden bajo el nocional minimo | Se saltea (`BELOW_MIN_NOTIONAL`); si llegara al venue, `OrderRejected`: bug del riesgo | `risk.plan`, `instruments.validate_order` |
| Cantidad fuera del paso o precio fuera del tick | Imposible por construccion; si pasa, `OrderRejected` | `quantize_*`, `validate_order` |
| Falta la serie de 1 minuto (sin `base_bar`) o el volumen (sin `no_volume`) | No arranca: nunca una caida silenciosa a la vela base ni una orden sin tope (D7, D4.2) | `validate_data` |
| Un perpetuo sin funding que no esta en `no_funding` | No arranca (D24) | `validate_data` |
| Estrategia de señales sin tamaño ni `default_sizing` | No arranca (D36) | `validate_run` |
| Con apalancamiento, sin stop o con stop escrito de mas de 30% | No arranca (D8) | `margin.check_stop_config` |
| Escalera mal armada o que no pasa A2 con la spec del inicio | No arranca (`EntryPlanError`, D37) | `build_strategy`, `LadderEntry` |
| Con los numeros de la orden, el stop perderia mas de 31% del margen o queda a menos de 3 veces de la liquidacion | Se saltea la entrada (`LIQUIDATION_DISTANCE`); una escalera, entera (D8, D37) | `risk.plan`, `margin.check_stop` |
| El venue no acepta el apalancamiento | No arranca (`LoopError`, D29) | `TradingLoop` |
| Libro y venue no coinciden, o la caja de un sleeve no es su bolsillo | `ReconciliationError` con las diferencias, en esa vela; nada se corrige (D26, D35) | `ledger/reconcile.py`, `backtest.PocketReconciler` |
| El venue informa un monto imposible (signo del funding, `quote_qty`, PnL de liquidacion, perdida mayor que el margen, una comision en base que se lleva toda la compra) | `LedgerError`: el evento no entra (cotas y rechazos de 4.2) | `Book.apply` |
| Aparece un `Adjustment` | `LedgerError`; y si llegara al diario, `backtest.run` falla al final | `ForbidAdjustments`, `backtest.run` |
| Un sleeve quedaria en negativo | `InvariantViolation` (I3), nunca un clamp. Una orden nueva sin saldo en su bolsillo ya se rechaza al colocarla; lo que llena en reposo tenia su saldo bloqueado (D35) | `ledger/invariants.py`, `SimulatedVenue` |
| Liquidacion por precio o por funding | `VenueLiquidation` a `LP`, se pierde el margen entero; el excedente del funding sale de la caja libre del bolsillo antes de liquidar (D8). La estrategia necesita un flanco nuevo | `SimulatedVenue`, `margin` |
| Una salida o un stop llenaria pasada la liquidacion | Se liquida primero; la orden vence con `POSITION_GONE` (D8) | `SimulatedVenue` |
| Posicion plana con escalones en reposo, entrada inicial que vence sin llenar, o su proteccion rechazada al llenar | El venue cancela los escalones (`POSITION_GONE`, D29) | `SimulatedVenue`, `instruments.flat_after_fill` |
| La proteccion adjunta con `level` ya quedo cruzada al llenar la entrada (un salto) | La proteccion se rechaza (`WOULD_TRIGGER_IMMEDIATELY`), los escalones se cancelan y la posicion sale `unprotected` en la decision siguiente; se cuenta en `protection_crossed_at_fill` (D33, punto 6) | `SimulatedVenue`, `OrderManager` |
| Stop y take profit en la misma vela | Gana el stop; se cuenta (`stop_tp_same_bar`, D7) | `SimulatedVenue` |
| Un stop movido dispararia al instante | Salida a mercado `floor_miss` (D18); mismo predicado en la decision y el venue | `exits.combine`, `would_trigger_immediately` |
| El venue no reemplaza una lista | La vieja sigue; `stop_move_rejected`, se reevalua al cierre siguiente (D33) | `OrderManager` |
| Posicion sin proteccion por otra causa | Salida a mercado `unprotected` en la decision siguiente (D33). En backtest no ocurre; lo ejercita `FaultyVenue` | `OrderManager.due` |
| Dos ventas en reposo sobre las mismas monedas fuera de una lista (spot) | `INSUFFICIENT_BALANCE` a la segunda: error del motor, que manda toda proteccion como lista | `SimulatedVenue.place_order` |
| Trailing donde no se puede o fuera de la grilla | No arranca; si llegara, `UNSUPPORTED_ORDER_TYPE` o `TRAILING_OUT_OF_RANGE` (D18) | `validate_trailing`, `validate_data`, `SimulatedVenue` |
| Fondos insuficientes | Spot: imposible por DM4 y `quantize_qty` hacia abajo. USD-M: `INSUFFICIENT_MARGIN`, se anota, no se reintenta y se cancelan su proteccion y escalones (D19, D29) | `SimulatedVenue`, `OrderManager` |
| Una compra de rebalanceo no entra | Reintento hasta `max_buy_retries`, despues `REBALANCE_INCOMPLETE` (D34) | `PortfolioStrategy.decide` |
| La caja libre del sleeve no alcanza el monto de una compra por caida | No compra: la compra se saltea entera (`CASH_BELOW_MIN_FILL`); el intervalo queda pasado (D38, D4.4) | `risk.plan` |
| La caida de la vela de una compra por caida es `NaN` | No compra; `skip` con motivo `drawdown_buy_no_drop`; el intervalo queda pasado (D38) | `DrawdownBuyStrategy.decide` |
| Lo libre del bolsillo origen no alcanza un movimiento entre sleeves | No se mueve nada; `sleeve_moves_skipped` y la declaracion (D39) | `SimulatedVenue` |
| Un escalon de una compra por caida bajo el nocional minimo | No arranca con la spec del inicio; con una spec posterior, `BELOW_MIN_NOTIONAL` (D38) | `validate_run`, `risk.plan` |
| Hueco de datos | El reloj salta; lo pendiente llena en la proxima apertura con marca de hueco; el funding se cobra igual (D20) | `HistoricalClock`, `SimulatedVenue` |
| `clientOrderId` repetido | `DUPLICATE_CLIENT_ORDER_ID`: solo si el loop reenvia una decision (F2.2, D17) | `SimulatedVenue.place_order` |
| Un `float` o un redondeo no pedido en una cuenta de dinero | `FloatOperation` o `Inexact`; una comparacion deja la bandera y `assert_clean_flags` falla al final | `domain/money.py` |
| El libro no cierra | `InvariantViolation` con el evento, la clave y las dos cuentas | `ledger/invariants.py` |
| Una estrategia pide un valor posterior a `now` | `LookAheadError` | `MarketView` |
| Funding con `mark_price` pedido y ausente | Error en ese evento, sin respaldo (D12) | `MarkPricePricing` |
| Ruina | Termina con `ruined_at`, sin error (D32) | `TradingLoop` |
| Vela base que no es el agregado de sus minutos | `FeedError` al construir el `InstrumentData` (D7) | `InstrumentData` |

### 5.6 Reinicio (preparacion de F3.10)

En memoria, un "reinicio" es: tirar el `Book` y reconstruirlo con
`Ledger.replay(journal, assets, ...)` a mitad de la corrida, y seguir. El
venue simulado no se reinicia (es el exchange, la fuente de verdad: invariante
4). Como los eventos traen el margen, los flujos y las cuotas (D26, D15), el
replay reconstruye **todo** el estado del libro, margen y cuotas incluidos,
sin preguntarle nada al venue. Lo que no sale del diario y no es del libro: la
serie de valor cuota por vela, que depende de precios y la lleva el loop;
lo que guarda el `OrderManager` (el `OrderTag` de cada orden, el estado de las
salidas); y el estado de cada estrategia (la etapa, los reintentos y la ultima
fecha de una cartera; la ultima fecha de una compra por caida). En esta fase
quedan en memoria, y como se persisten es de la Fase 5 (seccion 9). En vivo,
hasta entonces, un reinicio puede repetir la compra por caida de un intervalo:
la ultima fecha no sale del diario, porque una compra salteada tambien da el
intervalo por pasado. Un test corre la misma corrida con un reinicio forzado
del libro en un tick al azar y exige el mismo `RunResult` y que la comparacion
contra el venue siga cerrando (seccion 6). La reconstruccion desde el exchange y la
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

**H** marca property tests con `hypothesis`, con la razon. La columna
**Paso** es el paso de construccion (7.1) donde entra el test, en el archivo
de test que ese paso crea o toca.

**El chequeo comun.** Todo test que corre el motor entero lo hace con
`helpers_engine.run_checked(spec, data)`, que corre `backtest.run` (con su
comparacion en cada vela contra el venue y contra los bolsillos, D26 y D35) y
ademas verifica, sobre el libro final y sobre `Ledger.replay(journal)`:

- `check_all` (I1 a I6, con `check_positions` incluido);
- que el libro coincide con el venue simulado (ademas el `ExactReconciler`
  ya corrio en cada tick);
- **el oraculo desde cantidad y precio**: el test recorre el diario y
  recalcula la caja en la moneda de la cuenta desde `qty` y `price` de cada
  fill (**no** desde `quote_qty`), con enteros o `Fraction`: aportes, menos
  retiros (un movimiento entre sleeves suma cero), mas ventas, menos compras,
  menos comisiones cobradas en quote, menos cargos de liquidacion, menos
  funding, mas el PnL de USD-M (por viaje y con el signo
  del lado: `s x` (lo que entro por los fills que reducen menos lo que
  costaron los que abren)). Tambien recalcula por su cuenta **la comision**
  (con la tasa de la liquidez que sale del tipo de orden), **el funding**
  (desde la cantidad de los fills, el `P_ref` de la cinta y la tasa, con la
  direccion de DM1) y **el margen de apertura** (`quote_qty / L`, con `L` del
  `RunSpec`). Con specs reales tiene que dar **exacto**; con specs
  neutrales, dentro de una unidad por fill y **del lado conservador** (la
  caja real nunca por encima de la recalculada). La unica holgura mas es una
  unidad por cada reduccion parcial de un viaje de USD-M que quedo
  **abierto** al final: ahi el realizado depende de como se repartio el
  nocional. Es el control independiente de los montos que calcula el venue;
- que el diario no tiene ningun `Adjustment`;
- que las banderas `FloatOperation` e `Inexact` del contexto estan limpias;
- que el contador `unprotected` es cero (D33: con el venue simulado sin
  envolver, una posicion sin proteccion es un error del motor); la salida
  por una pata adjunta cruzada al llenar se cuenta aparte
  (`protection_crossed_at_fill`) y no entra aca;
- que cada salida contada en `protection_crossed_at_fill` viene de una
  entrada que, segun el registro de decisiones, llevaba una pata adjunta con
  `level`, y que `would_trigger_immediately(sign, level, precio del fill)` da
  verdadero: el contador aparte no puede esconder una posicion sin proteccion
  por otra causa (un error de `attached_level`).

"La invariante se verifica despues de cada evento en todos los tests" (F3,
criterio) no depende de que cada test se acuerde.

**La transcripcion de proteccion.** `helpers_engine.PROTECTION_TRANSCRIPT`
son dos secuencias fijas, con numeros, sobre velas sinteticas fijas: una
entrada con proteccion adjunta → su fill → el stop movido (un reemplazo de
lista) → el fill de la pata; y una escalera: la entrada inicial → un escalon
que llena → el take profit → el escalon que quedaba, cancelado con
`POSITION_GONE` (D29). Cada una tiene dos mitades: los `OrderRequest` y `OrderList` que el
motor manda, y los `VenueEvent` y acks que el venue responde. Se escribe en el
paso 13, antes de la tanda 3. **El frente del venue la tiene que emitir** (con
esos pedidos, el `SimulatedVenue` responde exactamente esos eventos) **y el
frente de decision la tiene que consumir** (con esos eventos, el
`OrderManager` queda en el estado esperado, y con esas decisiones `risk.plan`
arma exactamente esos pedidos), cada uno en su frente. Si las dos mitades no
encajan, se ve en la tanda 3 y no en el paso 22.

### 6.1 Tabla

| Test | Paso | Propiedad que protege | Falla real que atrapa |
|---|---|---|---|
| **money y domain** | | | |
| `test_from_scaled_is_exact` **H** (enteros con signo hasta 9e18, exponentes -8 y -2; y rechazo de `numpy.int64`, `bool` y `float`). Property: el espacio de enteros es enorme y el error tipico aparece en los bordes (cero, negativos, potencias de 10) | 1 | F2.4: entero del store → `Decimal` digito a digito | Conversion que pasa por `float` en el camino; un `from_scaled(int(nivel_float))` |
| `test_to_scaled_is_exact_or_raises` **H** (ida y vuelta con `from_scaled`; un valor que no es multiplo de 1e-8 levanta) | 1 | DM1: la vuelta a entero es exacta o levanta | Un `int(nivel * 10**8)` que trunca callado al guardar un nivel |
| `test_float_raises_inside_money_context` (constructor, suma, comparacion de orden, `numpy.float64`) | 1 | Invariante 2: un `float` en una cuenta de dinero levanta | Un `float(...)` "provisorio" en el riesgo o en el venue |
| `test_float_equality_leaves_a_flag_that_fails_the_run`: `Decimal("0.1") == 0.1` no levanta, pero `assert_clean_flags()` si; **tambien cuando la igualdad ocurre dentro de un helper** (la bandera se propaga) | 1 | Invariante 2: una igualdad contra `float` no pasa callada | Una comparacion `== 0.0` contra un importe, que da `False` en silencio; una bandera perdida en el contexto anidado |
| `test_inexact_raises_outside_the_helpers` (un producto de mas de 40 digitos levanta; `quantize`, `ratio` y `split` redondean sin ensuciar el contexto; **el producto intermedio de `ratio` y `split` levanta si pasa la precision**) | 1 | Invariante 2: ningun redondeo sin `Rule` | Un producto que se redondea callado |
| `test_helpers_require_decimal_inputs` (`quantize`, `ratio` y `split` con un `int` o un `float`: `MoneyError`) | 1 | Invariante 2 dentro de los helpers | Un `float` lavado por un helper |
| `test_money_context_is_local` (el contexto global queda igual despues de una corrida; dos hilos con contextos distintos) | 1 | FM.10, sin estado global | Un `getcontext().prec = ...` que cambia el resultado de la corrida siguiente en el mismo proceso |
| `test_dm1_rounding_table_row_by_row` (**una afirmacion por fila de la tabla de DM1**, no por regla: cada fila con su `Rule`, sus argumentos, los dos signos y un paso que no es potencia de 10; `CHARGE`, `CREDIT` y `QTY` rechazan magnitudes negativas; **un piso sobre la entrada redondea hacia el lado adverso, o sea hacia la entrada**; **el fill de una compra con slippage redondea hacia arriba**) | 1 | Direccion de redondeo declarada (DM1, F2.5) | Un stop redondeado hacia la entrada; un piso que asegura mas ganancia de la que hay; una comision con signo redondeada a favor |
| `test_split_parts_sum_exactly` **H**: N partes de un total al azar, la ultima se lleva el resto; la suma es el total. Property: el contraejemplo vive en restos raros | 1 | DM1, fila de `SPLIT` | Un costo base que queda con un 1e-8 huerfano despues de N ventas parciales |
| `test_config_number_goes_through_repr` | 1 | D16 | `Decimal(0.05)` = 0,05000000000000000277 en un nivel de stop |
| `test_no_float_in_money_paths` (escaneo: ni `float(`, ni `Decimal(` con argumento que no sea literal de texto o entero, ni `round(`, `int(`, `//`, `%`, `divmod(`, `math.floor`, `math.ceil`, `math.trunc`, `.to_integral_value(`, `.quantize(`, en `domain`, `venue`, `ledger` y **todo** `engine` salvo `results.py`, `metrics.py` y `segments.py`; excepciones: `money.py`, y `int(` en `series.py`) | 1 | Invariante 2 (8.3, punto 4) | Un nivel de dinero calculado desde un indicador `float` a mano; un `round()` o un `//` que saltea `Rule`; un `int()` que trunca un `Decimal` |
| `test_no_bare_except_in_money_packages` (escaneo estatico de `domain`, `venue`, `ledger`, `engine`: ni `except:` ni `except Exception` sin re-raise) | 1 | Restriccion 3 del bloque F3, `CLAUDE.md` seccion 7 | El `except` que en Aurum se tragaba el error de persistencia |
| `test_domain_imports_nothing_from_the_project` (escaneo) y `test_money_scale_matches_the_store` (`10**8 == data.candles.SCALE`) | 1 | `domain` es la base del grafo de imports | `domain` importando `data.timeframes` |
| `test_exact_bars_accessors_return_python_ints` y `test_span_selects_the_minutes_of_a_base_bar` | 2 | D5, seccion 10 | Un producto de `numpy.int64` que desborda callado |
| **instruments, margin, cost** | | | |
| `test_quantized_sell_never_exceeds_balance` **H** (saldos y pasos al azar). Property: es el criterio de aceptacion del bloque F2 y el contraejemplo vive en combinaciones raras de paso y saldo | 5 | F2.5 | Vender mas de lo que hay por redondear hacia arriba |
| `test_validate_order_rejects_before_sending` (bajo minimo, fuera de paso, fuera de tick, simbolo inexistente) | 5 | F2.6 | Una orden que Binance rechazaria llega al venue |
| `test_spec_book_picks_the_row_by_date` y `test_overlapping_or_gapped_rows_are_rejected` | 5 | DM2 | El minimo de 100 USDT aplicado a 2020, o una fecha sin spec que cae en un default |
| `test_real_spec_book_requires_tick_times_step_in_quote_precision` | 5 | DM2: "el monto en quote es exacto" asertado | Una spec real con `tick x step` de 9 decimales que obligaria a redondear en silencio |
| `test_missing_spec_is_an_error_not_neutral` | 5 | D24 | Un instrumento sin spec real corre con specs neutrales sin aviso |
| `test_parse_exchange_info_fails_loud` (campo faltante, tipo raro, filtro ausente, respuesta vacia) | 5 | F2.7 | Un `.get(..., 0)` que convierte un parseo roto en un nocional minimo de cero |
| `test_snapshot_matches_yaml` (paso 31, cuando exista la foto) | 31 | DM2: la fila vigente del YAML es la de la foto | Un paso de cantidad transcripto mal a mano |
| `test_is_unsellable_cases` (bajo el paso, bajo la cantidad minima, bajo el nocional minimo, y justo en cada borde; y `flat_after_fill`: en USD-M plana solo con cantidad cero; en spot, un remanente por encima del paso y por debajo del nocional minimo al precio del fill es plana, y justo en el nocional minimo no) | 5 | Una sola definicion de polvo (4.2) y de plana (D29) | Dos definiciones de polvo o de plana que difieren en un borde |
| `test_validate_trailing_is_the_single_rule` (sin limites en la spec; fuera de la grilla; fuera del rango) | 5 | D7, D18 | "Trailing exige 1 minuto" escrito tres veces y distinto |
| `test_liquidation_price_cases` (largo **y corto**, L = 1, 2, 3, 5, 10, con `cum`, con los tres `mmr` del universo; numeros calculados a mano en el test con la formula de D8; el recalculo con un margen menor; **con el nocional de entrada, no con un precio medio**; **con margen cero la liquidacion queda del otro lado de la entrada**) | 5 | FM.2 | Signo invertido en el corto; `mmr` aplicado sobre el margen en vez del nocional; una liquidacion que no se mueve cuando el funding baja el margen |
| `test_stop_rule_cap_and_exact_formula` (el tope escrito: 30% pasa y 30,01% no, con cualquier L; con los numeros de la orden, una perdida realizada de hasta 31% del margen pasa y una mayor da `OVER_CAP`; la formula exacta: 3x → stop maximo 11,02% del precio largo y 10,93% corto; 30% pasa la formula en todo el universo hasta 10x, tambien con el redondeo al tick; un tramo con `mmr` mas alto donde el tope pasa y la formula no; con specs neutrales, `mmr` 0, la formula da la distancia a la liquidacion dividida por 3) | 5 | Regla de distancia (D8) | Factor 3 aplicado al reves; el tope usado sin la red de seguridad; la tabla redonda del roadmap usada en lugar de la formula |
| `test_stop_at_exactly_30_is_not_skipped` (stop escrito de 30% justo, a un precio donde el nivel cae fuera de la grilla: la entrada no se saltea y la perdida realizada queda en 30% mas a lo sumo un tick) | 5, 20 | D8: 30% escrito, 31% tolerado | Toda variante con stop de 30% sin un solo trade, por el redondeo al tick |
| `test_stop_rule_does_not_apply_at_1x` (`stop_rule_applies`, `check_stop_config` y `check_stop` devuelven `NOT_APPLICABLE` con `leverage = 1`) y `test_stop_rule_has_a_single_home` (escaneo: el literal del tope y el factor 3 no aparecen fuera de `venue/margin.py`, y ni `config/schema.py`, ni `engine/risk.py`, ni `engine/validate.py` comparan el apalancamiento contra 1 para decidir si rige la regla: preguntan a `margin`) | 5 | D8 | Dos `if leverage > 1` que con el tiempo dicen cosas distintas |
| `test_liquidation_loses_exactly_the_remaining_margin` (`realized_pnl == s x (quote_qty - entry_notional)`, `realized_pnl - liquidation_fee == -margin`, `liquidation_fee >= 0`, largo y corto; **con el margen ya comido por el funding el PnL es positivo y el test lo afirma**) | 5 | D8 | Un cargo de liquidacion negativo; un chequeo de signo que mata la corrida |
| `test_commission_asset_spot_received_and_perp_quote` (y comision de monto cero valida) | 6 | F3.6, D11 | Comision de una compra spot cobrada en USDT cuando es BTC |
| `test_cost_override_by_pair` (comision y slippage; una excepcion sobre un instrumento inexistente es error; no puede pisar `fee_asset`) | 6 | D13 | La comision del mercado aplicada a un par que paga otra; una excepcion con el simbolo mal escrito que nunca rige |
| `test_cost_scenarios_carry_the_account_table` (los dos escenarios reales dan los numeros de la tabla de D13, con fecha y fuente, y slippage de 5 puntos basicos) | 6 | D13 | Un cero de mas en `costs.yaml` |
| `test_entry_fee_rate_in_quote` (USD-M: la tasa; spot con `quote`: la tasa; spot con `received`: 0) | 6 | DM4 | La comision reservada dos veces, o ninguna |
| **ledger** | | | |
| `test_invariants_hold_after_every_event` **H**, con el generador completo de F3.12 (`helpers_ledger`): aportes y retiros repartidos por sleeve **con sus cuotas**, transferencias, fills de apertura, aumento, parcial, parcial de parcial, cierre con y sin residuo, `flip` en dos fills, comisiones en quote, **en base** y **en un tercer activo** (con su tenencia, su deposito valuado y su compra a nombre de la cuenta), comision de monto cero, comision mayor que el resultado, funding de los dos signos **contra el margen y con excedente contra la caja**, liquidacion (**con PnL negativo y positivo**), **cantidad cero** (rechazada), **reloj desordenado** (`at` no monotono), **reinicios** (replay en un punto al azar y seguir) y un porcentaje de eventos invalidos (incluido `Adjustment`). Property: la secuencia es el espacio de busqueda; ningun ejemplo a mano cubre "parcial de una parcial con comision en BTC despues de un funding negativo y antes de un reinicio" | 4 | F3.4, F3.12, D11 | Un asiento que mueve una punta y no la otra; una comision en base que no baja el costo base; una comision en BNB que no cierra por sleeve |
| `test_replay_equals_incremental` **H** (mismo generador) | 4 | F3.3: el estado es proyeccion del diario, **margen y cuotas incluidos** | Estado que depende de algo fuera del diario (un cache, el orden de un dict, un margen que solo sabia el venue, las cuotas) |
| `test_cash_oracle_from_events` **H** (nivel del libro): sobre **la caja**, que no necesita valuacion. Al final de cada secuencia con USD-M plano, el test calcula **desde los eventos, sin usar `flows` ni el libro**: `caja en quote == aportes en quote + ventas spot - compras spot - comisiones cobradas en quote - cargos de liquidacion - funding pagado + PnL de USD-M` (este ultimo, desde los `quote_qty` de cada viaje); y, aparte, `capital_libro - caja == costo de residuos y tenencias`. Property: mismo generador | 4 | La invariante 3 contra una cuenta que no es la del codigo | Las dos invariantes leyendo mal el mismo evento; una formula ingenua (`aportes + ventas - compras - comisiones`) que cuenta dos veces la comision en base y no resta el costo del residuo |
| `test_flat_implies_zero_cost_and_margin` **H** | 4 | I6a | Costo base o margen huerfano en una posicion cerrada |
| `test_unit_cost_moves_only_as_each_entry_allows` **H**: despues de cada asiento, el chequeo local de I6c; y, con un `Book` al que se le inyecta un costo de residuo multiplicado por 0,6, por 1,3 y por 2, la invariante salta en el asiento que lo produce | 4 | I6c | La lectura mala del polvo (0,00000766 BTC con un costo de 156.501 por BTC); un error de costo entre 0,54 y 1,36 veces el real, que el rango acumulado no veia |
| `test_unit_cost_step_accepts_the_neutral_specs_example` (el ejemplo de specs neutrales de 4.2, compra y venta en corto de USD-M: I6c no salta) | 4 | I6c con specs neutrales | Una invariante que salta en la primera compra con specs neutrales, que son el camino de CI |
| `test_every_amount_is_a_multiple_of_its_precision` **H** | 4 | I6d, F3.5 | Un saldo con 16 decimales por un producto sin cuantizar |
| `test_book_bounds_on_what_the_venue_reports` (las cuatro cotas de 4.2, una por una, con un evento fabricado que la viola: funding con el signo al reves para ese lado y esa tasa; `quote_qty` a mas de una unidad, y a menos de una unidad pero del lado que crea dinero; una liquidacion con el PnL y el cargo repartidos distinto; un fill que reduce y pierde mas que el margen que libera) | 4 | Las cotas a) a d) de 4.2 | Un monto mal calculado por el venue, que el libro copia y la comparacion no ve |
| `test_book_rejects_cash_below_margins` (un funding fabricado que deja la caja de USD-M por debajo de los margenes, o el margen negativo: `InvariantViolation`) | 4 | I3 | Una caja de USD-M por debajo de los margenes; un margen de -640,80 sin que nada salte |
| `test_funding_over_the_margin_entry` (el ejemplo de 4.2: margen 1,20, pago 1,80; se rechaza `margin_delta` menor que `wallet_flow`, y un excedente con margen que no queda en cero) | 4 | Funding con excedente (4.2, D8) | Un excedente que sale del margen de otra posicion |
| `test_spot_qty_is_the_net_balance` y `test_dust_merges_into_the_next_position` (compra con comision en base, venta "total" con residuo, compra siguiente) | 4 | 4.2 (polvo), I4 | El polvo acumulado viaje a viaje; un `CLOSE` que no puede cerrar nunca |
| `test_neutral_specs_buy_closes_exactly` (el ejemplo de 4.2: 0,01234567 a 61234,56789012) | 4 | El monto en quote es exacto con specs neutrales | Una invariante abierta por 5,98e-9 que alguien "arregla" con una tolerancia |
| `test_usdm_realized_must_match_the_notional` (un `Fill` con `realized_pnl` distinto de `s_pos x (Q - B)` se rechaza) | 4 | D26, I6b | El PnL informado y el nocional de entrada divergiendo sin detector |
| `test_third_asset_commission_entry` (el ejemplo de 4.2: tenencia, costo, cobro entre sleeves, I2 por sleeve; **dos depositos y reparto con redondeo; consumo total; tenencia en cero o insuficiente: `LedgerError`, no una division por cero; comision con otro sleeve que su fill: rechazada**) y `test_account_purchase_goes_to_holdings` (un `Fill` de compra con sleeve `cuenta` no toca `positions`; vender o retirar una tenencia: `LedgerError`) | 4 | D11 | Una comision en BNB que deja la identidad abierta, o que le sale gratis a la estrategia; una compra de BNB que aparece como posicion de una estrategia |
| `test_base_commission_taking_the_whole_buy_is_rejected` (sobre una posicion y sobre una tenencia de la cuenta: comision en base igual a la cantidad, y mayor: `LedgerError` con el monto, la cantidad y el instrumento en el mensaje, ningun `InvariantViolation`, el diario y el libro sin cambios; un paso de cantidad menos: entra) | 4d | 4.2 (rechazos), I6a | Una comision que deja una posicion plana con costo base, rechazada recien por la invariante y con un mensaje que no dice que paso |
| `test_sleeves_partition_every_balance` y `test_sleeve_cannot_go_negative` (dos sleeves en USD-M: el funding del agresivo no sale de la caja del conservador) | 4 | I5, I3, D10 | Un sleeve financiando a otro sin aviso |
| `test_deposit_in_non_quote_asset_needs_value_and_account_owner` | 4 | D11: un activo que no es la moneda de la cuenta entra valuado y a nombre de la cuenta | Un deposito de BTC que mezcla unidades en la identidad |
| `test_units_live_in_the_journal` (las cuotas del libro son la suma de las de sus depositos menos las de sus retiros; el replay las reconstruye) | 4 | D15 | Cuotas que solo conocia el loop y se pierden en un reinicio |
| `test_adjustment_is_an_error_in_backtest` | 4 | D26, cambio e | El ajuste de -1,788 que "arregla" el funding invertido |
| `test_append_batch_is_atomic` (falla el segundo de tres: no entra ninguno, **libro y `Tally` reproyectados**; el evento siguiente cierra I1) | 4 | Alta atomica del lote | Un `Fill` sin su `Commission`; un `Tally` que quedo con medio lote y hace saltar I1 en el evento siguiente |
| `test_ledger_requires_the_money_context` | 4 | Invariante 2 en el libro | Tests del libro corriendo con precision 28 y sin traps |
| `test_rejected_event_leaves_journal_and_book_unchanged` (cantidad cero, `role` incoherente, comision sin fill, fill que cruza cero) | 4 | F3.1, restriccion 3 del bloque F3 | Un evento malo que queda a medio aplicar |
| `test_negative_balance_raises_never_clamps` | 4 | Restriccion 2 del bloque F3 | Un `max(0, ...)` que esconde una venta de mas |
| `test_journal_has_no_mutation_api` (introspeccion: ningun metodo publico de `MemoryJournal` salvo `append`, `append_batch`, `__iter__`, `since`, `__len__`; eventos `frozen`) | 3 | F3.1 | Un `journal[i] = ...` "para corregir" |
| `test_conservation_uses_an_independent_tally` (se inyecta un `Book` con un asiento roto; la invariante lo ve) y `test_flows_is_a_pure_function_of_the_event` (su firma no recibe el libro; un `Fill` spot trae su base y su quote; una `Liquidation`, su quote) | 4 | I1 compara contra otra cuenta, no contra si misma | Una invariante que recalcula con el mismo codigo que verifica |
| `test_pnl_identity_per_sleeve_and_total` | 4 | I2, D10 | Un aporte repartido entre sleeves que no suma |
| `test_position_qty_is_unsigned_and_matches_the_fills` (`side_sign x qty` es la suma con signo de los fills, largo y corto) | 4 | I4 | Un corto con cantidad negativa en un lado y positiva en el otro |
| `test_fiscal_fields_present_on_every_fill` | 4 | F3.11 | Una operacion sin activo de comision |
| `test_funding_sign_convention` (largo con tasa positiva: `wallet_flow < 0`, `funding_paid` sube; corto cobra; tasa negativa al reves; mira el reporte, no solo la invariante) | 4 | F3.7 | Signo del funding invertido en el corto; los dos lados equivocados igual |
| `test_exact_reconciler_reports_every_divergence` (saldo distinto, clave que falta de un lado, cantidad, margen, **nocional de entrada**; libre mas bloqueado) | 4 | D26, cambio b | Una comparacion que solo mira las claves del libro y no ve lo que el venue tiene de mas |
| **venue: interfaz** | | | |
| `test_order_list_shape_is_validated` (mas de dos patas, dos del mismo lado del precio, patas de lados distintos, sin `reduce_only`) | 12 | D29 | Una lista que Binance rechazaria |
| `test_exactly_one_of_qty_quote_amount_close_position` | 12 | D29 | Una orden con cantidad y `close_position` a la vez |
| `test_client_and_list_ids_are_deterministic_and_distinct` | 12 | D17 | Un stop movido que reusa el identificador |
| `test_account_snapshot_adds_free_and_locked` (y lleva el nocional de entrada de cada posicion) | 12 | D26 | La comparacion mirando solo el saldo libre |
| `test_would_trigger_immediately_is_strict_and_mirrored` (largo y corto; justo en el nivel dispara) | 12 | D18 regla 4 | El borde estricto o no, distinto entre la decision y el venue |
| `test_interface_carries_no_simulator_vocabulary` (introspeccion de `venue/base.py`: ningun evento tiene `phase`, `reference_price` de modelo ni `after_gap`; `OrderRequest` no tiene `tag` ni `leverage`; `Venue` no tiene `transfer`; `OrderState` no contiene un `OrderRequest`) | 12 | D29, restriccion 3 | Un adaptador de Binance obligado a inventar fases o a cachear el pedido original |
| `test_protection_transcript_is_well_formed` (paso 13, en `tests/test_engine_clock_feed.py`: la transcripcion fija de `helpers_engine` cumple la interfaz: identificadores, formas de lista, orden de `seq`) | 13 | Mitigacion de la integracion tardia | Dos frentes programando contra una transcripcion que ya es invalida |
| **venue simulado** | | | |
| `test_venue_implements_the_whole_interface` | 14 | F2.1 | Un metodo de la interfaz sin implementar que recien explota en la Fase 4 |
| `test_venue_money_is_computed_once` (lo que el fill informa es exactamente lo que cambio en `balances()` y `positions()`) | 14 | D26, cambio a | Un fill que informa un monto y aplica otro |
| `test_simulated_venue_emits_the_protection_transcript` (con los pedidos de la transcripcion sobre sus velas, el venue responde exactamente sus eventos) | 15 | Union de los frentes del venue y de decision | Un `attached`, un `close_position` o un reemplazo que significan otra cosa de un lado que del otro |
| `test_market_order_fills_at_next_open` (y el venue lo informa en el `poll` del tick siguiente) | 14 | F4.3, D7 | Fill al cierre de la vela que decide (el sesgo optimista del motor viejo) |
| `test_poll_returns_everything_once_in_seq_order` (un `poll` por tick: trae los fills de mercado del tick anterior y, despues, el funding de ese instante; dos `poll` seguidos con el mismo instante no repiten nada) | 14 | D7 | Un evento devuelto dos veces o salteado; un funding de la apertura aplicado antes que la entrada |
| `test_bar_path_is_adverse_first` (largo: apertura, minimo, maximo, cierre; corto: el espejo; sin posicion con entradas en reposo: el lado que abririan) | 15 | D7 | El orden por defecto de otro motor |
| `test_stop_wins_tie_with_take_profit` (los dos modelos de fill, largo y corto, resolviendo por vela base y por minuto) | 15 | F4.7 | Take profit tomado en una vela donde tambien pego el stop |
| `test_stop_gap_fills_at_open` y `test_tp_gap_fills_at_level` (largo y corto) | 15 | Regla de salto (M3) | Stop llenado en su nivel cuando la vela abrio peor |
| `test_tp_gap_at_the_open_fills_before_a_later_stop` | 15 | La diferencia declarada R8 (D7), decidida por Santi | Que la diferencia con el motor semilla cambie sin que nadie lo decida |
| `test_stop_touching_exact_level_fills` | 15 | Deuda del motor semilla resuelta (`CLAUDE.md` seccion 5: el ulp) | Comparacion en `float` que deja un stop sin llenar |
| `test_attached_protection_covers_the_entry_candle` | 15 | 5.2 paso 11 | Vela de entrada sin stop (la proteccion activada un tick tarde) |
| `test_entry_filled_inside_the_bar_cannot_take_profit_in_it` (un escalon que llena en el minimo y un maximo que toca el take profit en la misma vela) | 15 | D7, regla 4 | Un escalon que compra abajo y vende arriba en la misma vela |
| `test_linked_entries_cancelled_on_any_flat_and_on_zero_fill_entry` (los escalones en reposo se cancelan con `POSITION_GONE` cuando la posicion queda plana por el take profit dentro de la vela, por el stop, por una salida a mercado, por una liquidacion por precio y por una por funding; en spot, cuando el take profit deja un residuo por encima del paso y por debajo del nocional minimo (plana segun `flat_after_fill`); y cuando la entrada inicial vence sin llenar por el tope de participacion despues de un hueco) | 15, 18 | D29, D37 | Una posicion nueva sin proteccion abierta por un escalon huerfano |
| `test_ladder_initial_fill_past_its_stop_after_a_gap` (la escalera larga de la tabla de Santi a 5x, `P0 = 100`, stop en 91,06; hueco con `on_gap: allow` y la vela siguiente abre en 90. Paso 15, el venue: la inicial llena a 90, la proteccion se rechaza con `WOULD_TRIGGER_IMMEDIATELY` y los cinco escalones se cancelan con `POSITION_GONE` en ese mismo punto; ninguno llena. Paso 22, por el loop con `run_checked`: la posicion sale a mercado con motivo `unprotected` en la decision siguiente, `protection_crossed_at_fill = 1`, `unprotected = 0`, y la corrida pasa) | 15, 22 | D33 punto 6, D29, D7 regla 1 | Un stop ya cruzado que llena a la apertura (35,46% de lo puesto, distinto del vivo), escalones que agrandan una posicion sin stop, o `run_checked` que mata un camino legitimo de mercado |
| `test_one_minute_resolution_decides_by_the_minute` (stop y take profit en la misma vela base, en minutos distintos: gana el que cayo primero) | 15 | D7 | La resolucion de 1 minuto cableada pero resolviendo con la vela base |
| `test_resolution_series_is_the_one_the_tape_gives` (un instrumento nombrado en `base_bar` se resuelve con su vela base aunque tenga serie de 1 minuto; el resto, con la de 1 minuto) | 15 | D7 | Una resolucion elegida por si el dato esta o no |
| `test_lazy_descent_equals_minute_by_minute` **H** (velas de 1 minuto y niveles al azar, con y sin trailing, **y con una posicion apalancada que paga funding dentro de la vela base, en velas de 4 horas y de un dia**: mismo resultado bajando siempre que con el chequeo previo). Property: el chequeo previo es una optimizacion y su unica prueba es la igualdad | 15, 18 | D7, D23 | Un nivel que el chequeo previo no vio; un trailing que no se actualizo en una vela sin descenso; una liquidacion recalculada por el funding que cayo en un rango ya descartado |
| `test_trailing_cases` (activacion en el punto favorable, maximo seguido, disparo en el adverso, salto en la apertura, minimo en el corto; antes de activar no dispara) | 16 | D18 (reaccion D) | Un trailing que arranca activo; un nivel que baja |
| `test_trailing_is_rejected_on_a_base_bar_instrument_or_off_grid` | 16 | D7, D18 | Un trailing "aproximado" sobre velas diarias |
| `test_order_list_cancels_the_other_leg`, `test_spot_list_locks_the_balance_once`, `test_second_resting_sell_outside_a_list_is_rejected`, `test_replace_order_list_is_atomic` (devuelve `REPLACED` o `REJECTED_OLD_INTACT`; nunca `REJECTED_OLD_LOST`), `test_stop_that_would_trigger_immediately_is_rejected`, `test_close_position_leg_uses_the_position_at_trigger` | 15 | D29, D33 | Stop y take profit llenando los dos; una proteccion que no cubre el escalon que acaba de llenar |
| `test_set_leverage_applies_to_later_opening_fills` (el fill que abre despues usa el apalancamiento vigente; un cambio con una posicion abierta o con ordenes de entrada en reposo, o un valor por encima del maximo del tramo: `LeverageAck` rechazado; repetir el valor vigente se acepta) | 14 | D29 | Dos canales para el apalancamiento que no coinciden |
| `test_pessimistic_limit_needs_penetration` y `test_optimistic_and_pessimistic_differ` (serie construida donde el take profit se toca justo) | 15 | F4.10, criterio de aceptacion | Dos modos que dan lo mismo y no sirven para detectar artefactos de ejecucion |
| `test_market_order_fills_up_to_the_cap_and_the_rest_expires` (tope contra la ventana anterior; el remanente de un limite sigue en reposo) | 17 | F4.11, D4.2 | Una orden que llena entera pasando el tope |
| `test_participation_window_only_looks_back` (el tope de un fill no cambia al agregar velas posteriores; **el minuto del propio fill de una orden en reposo no entra en su ventana**) | 17 | D4.2, invariante 1 | Un tope que usa volumen que todavia no paso |
| `test_funding_phase_rules` (evento en la apertura de entrada se cobra; en la apertura de salida por señal, no; antes del minuto del stop, si; en el cierre de ese minuto, no) **H** sobre la posicion del evento dentro de la tenencia. Property: es la regla de M8 escrita como orden de claves, y los bordes son el riesgo | 14 | D7, F3.7, F4.9 | Funding cobrado una vela de mas o de menos; un evento futuro aplicado antes (invariante 1) |
| `test_paid_funding_comes_out_of_the_isolated_margin` (el margen baja, `LP` se acerca, la caja libre no cambia; el cobrado no toca el margen) | 14 | D8 | El saldo por debajo del margen bloqueado |
| `test_funding_over_the_margin_uses_the_pocket_then_liquidates` (el ejemplo de D8: margen a cero; el excedente sale de la caja libre **de ese bolsillo**, no del de otro sleeve; cuando no alcanza, liquida y no cobra ese funding; cuenta `funding_liquidations`) | 18 | D8, D35 | Un margen negativo; un funding de un sleeve pagado con caja de otro |
| `test_liquidation_goes_before_market_fills_at_the_open` (el ejemplo de D8: 3x, apertura en 39.000 despues de un hueco, con una salida por señal pendiente; y en una vuelta de lado; y un stop empeorado que cruzaria la liquidacion) | 18 | D8: ningun fill mas alla de la liquidacion | Una salida a mercado que pierde 149 USDT mas que el margen aislado sin que nada salte |
| `test_counters_of_the_eroded_stop_rule` (funding pagado durante meses: `stop_rule_eroded` y `liq_before_stop` cuentan lo que la tabla de D8 dice) | 18 | D8: la erosion se cuenta | Una variante apalancada de larga duracion reportada como si la regla siguiera valiendo |
| `test_spot_rejects_short_and_leverage` y `test_spot_never_pays_funding` | 14 | FM.6 | Un corto en spot que el exploratorio permitia sobre un perpetuo sintetico |
| `test_synthetic_perp_requires_declared_no_funding` | 21b | D24, M8 | Un perpetuo real corrido sin funding por olvido |
| `test_liquidation_loses_isolated_margin`, `test_liquidation_through_a_gap` y `test_liquidation_fee_is_not_a_commission` | 18 | D8 | Liquidacion que pierde solo hasta el stop; comisiones infladas en el reporte |
| `test_duplicate_client_order_id_is_rejected` | 14 | F2.2 en la firma, D17 | Un reintento que abre una segunda posicion |
| `test_insufficient_margin_is_rejected_by_the_pocket` (dos sleeves en la billetera de futuros: uno no puede abrir con la caja del otro, aunque la billetera entera alcance; el rechazo cuenta en `pocket_rejections`; la entrada rechazada cancela su proteccion y sus escalones) | 14 | D19, D35 | Una orden aceptada con caja ajena, y la corrida muerta despues por I3 |
| `test_quote_amount_buy_never_lacks_balance` **H** (precio de apertura al azar contra el cierre de decision, **con comision en quote y en base**) | 14 | D19 | Una compra por monto que deja la caja en negativo por la comision en base |
| `test_gap_fill_is_flagged` (en `fill_details()`, no en el evento) | 14 | D20 | Una orden que cruza un hueco de dias sin que nadie lo sepa |
| `test_market_order_at_end_fills_at_last_close` | 14 | D14 | Posicion que queda abierta al final sin valuar su salida |
| `test_cash_movement_carries_its_ref_and_credits_the_pockets` | 14 | D15, D35 | Un aporte que el loop no puede repartir como lo repartio el venue |
| `test_simulated_venue_never_fails_on_purpose` (ningun camino del venue simulado devuelve `REJECTED_OLD_LOST` ni rechaza una proteccion adjunta salvo por una pata con `level` ya cruzada contra el fill, que es lo que hace Binance) | 15 | D33 | Una falla de Binance simulada a medias, que nadie decidio modelar |
| **venue simulado: propiedades (`test_venue_properties.py`)** | | | |
| `test_venue_never_loses_more_than_the_isolated_margin` **H**: con funding, saltos y huecos al azar sobre posiciones apalancadas largas y cortas, con stop y sin stop, con uno y dos bolsillos: ningun bolsillo queda con caja negativa; ningun margen negativo; en cada billetera de futuros la caja es mayor o igual que la suma de los margenes; y **ningun fill que reduce pierde mas que el margen que libera, mas una unidad de redondeo**. Property: los caminos conocidos son combinaciones raras (un hueco con una salida pendiente; meses de funding con la posicion en ganancia), y puede haber otro | 18 | D8, I3 al nivel del venue | El venue emitiendo una secuencia que el libro tiene que rechazar: la corrida muerta en un camino legitimo de mercado |
| `test_venue_wallet_never_below_margins` **H** (al nivel del venue: es la tercera afirmacion de `test_venue_never_loses_more_than_the_isolated_margin`, con el generador sesgado a funding y liquidaciones) | 18 | I3 | "Caja >= margenes" que se cumplia solo porque el generador del libro respetaba la regla que el libro exige |
| `test_venue_round_trip_at_the_same_price_never_adds_quote` **H** (al nivel del venue): comprar y vender la misma cantidad al mismo precio, **con el redondeo del venue**, specs reales y neutrales, spot y USD-M largo y corto, deja el quote igual o menor | 18 | Direcciones de DM1 en conjunto, donde se aplican | Un redondeo que fabrica dinero con specs neutrales |
| **engine** | | | |
| `test_translate_copies_the_venue_money` (cada tipo de evento, tambien un movimiento de caja `withdrawal`, con las cuotas rescatadas hacia arriba; `Fill` y `Commission` siempre juntos; las partes por sleeve salen del calendario por el `ref`) | 21b | D26 | Un monto recalculado en la traduccion |
| `test_fill_role_uses_the_single_flat_function` (`CLOSE` si y solo si `flat_after`, que da lo mismo que `instruments.flat_after_fill` con la cantidad que queda; en spot, una venta que deja un residuo invendible es `CLOSE` y una que deja uno vendible es `REDUCE`; el `OrderManager` da la misma respuesta para la misma posicion) | 21b | Una sola funcion de "plana" (4.2, D29) | Dos viajes fundidos en uno por un rol mal puesto, sin que ninguna invariante lo vea |
| `test_inverted_funding_sign_is_caught` (se corre con un traductor que invierte el signo del funding; salta `ReconciliationError` en el primer tick con funding) | 22 | D26, cambio b | Un signo de funding invertido al traducir, que las invariantes no ven |
| `test_miscalculated_venue_money_is_caught` (dos subclases de prueba del venue simulado, en `tests/helpers_venue.py`, que calculan mal **y aplican ese mismo calculo a su propia cuenta**: una con el `quote_qty` un 0,1% mayor, otra con el signo del funding invertido adentro. La comparacion libro contra venue no salta; saltan la cota del libro y el oraculo) | 22 | Las cotas de 4.2 y el oraculo de `run_checked` | Lo que la comparacion no puede ver porque el libro copia |
| `test_random_market_never_breaks_the_book` **H** (por el loop): estrategias apalancadas sobre velas al azar con saltos, huecos y funding; `run_checked` entero | 22 | D8, I3 por el loop | Un camino de mercado que mata la corrida con una invariante |
| `test_no_adjustment_is_ever_built` (escaneo de que `engine` y `venue` no construyen `Adjustment`, mas el chequeo comun) | 22 | D26, cambio e | Un "ajuste" para cerrar una corrida |
| `test_journal_is_truncation_invariant` **H** sobre el punto de corte: correr sobre velas `[:k]` y sobre todas; todo lo asentado y decidido **antes de la decision del tick `k`** es identico. Resolviendo por minuto y por vela base. Property: el corte es el espacio; es el guard de look-ahead del motor entero (criterio de aceptacion, invariante 1) | 23 | Ninguna decision cambia al agregar velas posteriores | Una salida que mira la vela siguiente; un nivel que usa el maximo de toda la serie; un sizer que lee el precio de la apertura que todavia no paso |
| `test_incremental_feed_matches_batch` (simulador de vivo, D6) para una estrategia de señales con dos timeframes (paso 23), para una cartera (paso 25) y para una compra por caida con `max: {rolling_days: N}` (paso 26b, con historia que empieza antes de llenar N velas: el tramo parcial y el lleno), **con `window="all"` y con `window="warmup"`** | 23, 25, 26b | Invariante 6, criterio del bloque F4 | `prepare` que depende de cuanta historia hay; un indicador que en vivo ve una vela menos |
| `test_live_window_uses_closed_bars` (una vela de 4 horas no entra en la ventana hasta que cerro, aunque su etiqueta sea anterior a `now`) y `test_incremental_feed_resamples_the_truncated_minutes` | 13 | D6 | Un simulador de vivo que ve la vela superior a medio formar |
| `test_short_warmup_is_caught_by_the_live_window` (un indicador de prueba que declara menos warmup del que necesita: con `window="warmup"` el diario difiere del historico) | 23 | D30 | Un simulador de vivo que no puede ver un warmup corto |
| `test_view_refuses_the_future` (un instante posterior al ultimo `refresh`: `LookAheadError`) y `test_refresh_is_the_first_thing_in_the_tick` (con un feed que cuenta llamadas: la valuacion ya ve el cierre de `T`) | 13, 22 | D6 | Acceso por indice a la serie entera desde `decide`; una valuacion con el cierre anterior en vivo |
| `test_prepared_signals_are_only_read_through_the_view` (escaneo sobre los que existan; `portfolio.py` entra en el paso 25: `strategies.py` y `portfolio.py` no guardan lo que devuelve `prepare`; `decide` no recibe arreglos) | 21b | D6 | Un canal a `t + 1` por fuera de la vista |
| `test_every_catalog_entry_is_in_the_lookahead_guard` (inventario: cada clase de `EXIT_RULES`, `ENTRY_PLANS`, `CALENDARS`, `FIRING_POLICIES` y `DROP_REFERENCES`, y cada `kind` de `STRATEGY_KINDS`, aparece en alguna estrategia de `test_journal_is_truncation_invariant`; las de cartera se suman en el paso 25, y la compra por caida con `day`, `week` y sus dos referencias en el 26b) | 23, 25, 26b | Invariante 1 sobre lo que se agregue despues | Una salida nueva que mira el futuro y no corre en ningun guard (8.3, punto 1) |
| `test_schema_literals_match_catalogs` (cada `Literal` del schema que elige una entrada de catalogo tiene la suya, y al reves; todo catalogo falla con la lista de claves validas. Desde el paso 26b, `CALENDARS` es la union de `RebalanceSpec.every` y `DrawdownBuySpec.every`, cada uno contenido en el catalogo, y las claves de `max` son las de `DROP_REFERENCES`) | 21b, 26b | F4.13: cada nombre del YAML elige por catalogo | Un nombre del YAML que cae en un `if` de la composicion |
| `test_decision_code_cannot_reach_raw_bars` (escaneo sobre los que existan, que crecen con los pasos 20, 21b y 25: `engine/risk.py`, `strategies.py`, `exits.py`, `portfolio.py`, `orders.py`, `intents.py` no importan `ExactBars`, `MarketTape` ni `MarketFeed`) | 19 | Invariante 1 por el sizing (8.3, punto 2) | Un sizer que lee la apertura siguiente; una salida que mira los minutos |
| `test_engine_import_graph` (escaneo: cada modulo de `engine` importa solo lo que dice su fila de la tabla de la seccion 3; sin ciclos) | 22 | El grafo de imports de la seccion 3 | `risk.py` importando `portfolio.py` |
| `test_loop_has_no_mode_branches` (escaneo estatico de `engine/loop.py`: no importa `simulated`, `HistoricalClock`, `HistoricalFeed`, `ExactReconciler`; ningun `isinstance` sobre venue, reloj, feed, estrategia o conciliador; **no nombra las fases del venue simulado**) | 22 | F4.1, restricciones 1 y 3 del bloque F4 | Un `if backtest:` que hace que el vivo corra otra logica |
| `test_composition_only_builds` (escaneo: `engine/backtest.py` no tiene validaciones ni condiciones sobre la config fuera de llamar a `validate_run` y `validate_data`) | 22 | Invariante 6 (8.3, punto 6) | Una validacion que el armado de vivo tendria que reescribir |
| `test_restart_mid_run_gives_the_same_result` (replay del libro en un tick al azar; el libro reconstruido coincide con el venue, cuotas incluidas) | 22 | 5.6, F3.12 "reinicios" | Estado del libro que no sale del diario |
| `test_strategies_ordering_is_deterministic` (dos estrategias, capital para una; exits antes que entradas; prioridad) | 20 | D4.4 | Resultado que depende del orden de un dict |
| `test_crypto_block_cap` (cinco posiciones cripto con tope 100%; la sexta se reduce o saltea) | 20 | F4.6 | Tope por simbolo en vez de por bloque |
| `test_one_owner_per_coin_and_wallet` (prohibido: una cartera con BTC en spot y otra regla sobre BTC en spot; permitido: la cartera con BTC en spot y una regla sobre el perpetuo de BTC) | 8 | D9, invariante nueva | Dos estrategias que se netean en el exchange |
| `test_rebalance_sell_and_buy_intents` (sobre `risk.plan`, sin el loop: `RebalanceSell` emite solo las ventas del calculo autofinanciado, y vacio si no hay nada que vender; `RebalanceBuy` emite solo compras, por monto, con las tenencias, la caja y los precios que le dan; si lo que falta no entra en la caja, todas se achican en la misma proporcion; monto mas comision nunca supera la caja) **H** sobre tenencias, precios y caja. Property: la cota "nunca supera la caja" vive en combinaciones raras de pesos y precios | 20 | FM.4, D34 | Una compra de rebalanceo rechazada por saldo; ventas y compras mandadas en el mismo envio |
| `test_fixed_fraction_sizes_from_the_strategy_capital` (el ejemplo de Santi: capital 1.000, `fraction` 0,10 y 3x → 100 puestos y, con comision de 0,05%, una posicion de 299,55; el tamaño sigue al capital, no es un monto fijo; acotado por la caja libre del sleeve) | 20 | F4.4, DM4 | El tamaño fijo en dolares de Aurum; el nocional tomado por lo puesto |
| `test_risk_per_trade_is_reported` (el mismo ejemplo con stop de 30%: `RunResult.risk_per_trade` 3%; el registro de la entrada y su `RoundTrip`, 2,9955% sin colchon y 2,9805% con 50 bps; a 2x y a 5x da lo mismo; una entrada reducida por un tope informa menos; sin stop informa lo puesto entero; en una escalera, el margen de la escalera llena por su stop, aunque los escalones no llenen) | 20, 21 | DM4 | Un riesgo por operacion que hay que deducir a mano de tres campos; un riesgo que cambia con el apalancamiento |
| `test_sizer_reserves_the_entry_commission` **H** (L de 1 a 10, comisiones de los escenarios: `margen + comision <= presupuesto`; el ejemplo de 10x con 0,1%) | 20 | DM4 | Margen mas comision por encima del presupuesto (1.004,95 sobre 1.000 a 10x con 0,1%) |
| `test_liquidation_distance_blocks_entry` (con los numeros de la orden y su tramo: un tramo con `mmr` mas alto donde el tope de 30% pasa y la formula exacta no; **en una escalera, con la escalera llena, y A2 otra vez con la spec vigente**; no se manda una escalera recortada) | 20 | F4.8, D8, D37 | Stop mas lejos que lo que la distancia a la liquidacion admite |
| `test_margin_pct_to_price` (15% de lo puesto a 3x → 5% del precio; 30% → 10%; a 1x devuelve el numero tal cual; el stop redondea hacia abajo y el take profit hacia arriba) y `test_exit_pieces_receive_price_fractions` (introspeccion: ni `ExitContext`, ni `ExitRule.attached`, ni `protection`, ni `LadderEntry` reciben apalancamiento) | 19 | FM.2, D28 | La convencion de Santi invertida; la traduccion hecha dos veces |
| `test_units_example_of_santi` (1.000 USDT a 3x en BTC a 60.000: stop 15% → 57.000; take profit 30% → 66.000; escalones 15%, 30%, 45% → 63.000, 66.000, 69.000; trailing con activacion de 9% → se activa en 61.800, y con distancia de 1% → 1% debajo del maximo, igual a 1x que a 3x; cada nivel aparece en el registro y en el resultado **en las dos unidades**) | 22 | D28 | Un porcentaje en la unidad equivocada, que a 1x no se nota |
| `test_ladder_table_of_santi` (**la tabla de D37, fila por fila**: 2% y 1,5, cinco escalones, pesos 10 y 10 con multiplicador 1,5, precio inicial 100 y stop de 30%, a 1x, 2x, 3x y 5x: los cinco niveles, el precio medio de la escalera llena y el stop; las caidas se **suman** desde la orden inicial y no se encadenan; el presupuesto se reparte por pesos normalizados y la suma es exacta, con la ultima orden en 35,7%) | 19 | F4.5, D37, D28 | Caidas encadenadas sobre el escalon anterior; caidas sin dividir por el apalancamiento; pesos leidos como proporciones del capital |
| `test_ladder_stop_must_be_beyond_the_last_rung` (una escalera cuyo stop cae entre los escalones no se construye: `EntryPlanError`; tampoco una con un nivel no positivo; una valida a 1x se construye a 2x, 3x, 5x y 10x) y `test_ladder_reserves_the_whole_ladder_and_carries_its_stop` (el capital de la escalera entera queda reservado desde el primer envio: otra entrada del sleeve no puede usarlo; tope duro de escalones; el nivel del stop viaja en el `EntryIntent`, es absoluto y cierra con motivo `sl`; una escalera con una orden bajo el nocional minimo se saltea entera) | 19, 20 | F4.5, D37 | Capital del primer escalon nada mas; escalera sin stop; un escalon de mas; un stop que saltaria con la escalera a medio llenar |
| `test_ladder_intermediate_states_keep_liquidation_beyond_the_stop` (la tabla de estados intermedios de D37 con el tramo de BTC: en cada estado la liquidacion queda mas alla del escalon siguiente y del stop; el tope de 30% **no** se aplica por prefijo: la escalera de la tabla entra a 2x, 3x y 5x) | 19, 20 | D37, D8 | Una posicion parcial liquidada antes de que el stop la saque; una verificacion por prefijo que rechaza el ejemplo de Santi |
| `test_ladder_a2_is_the_initial_order_alone` **H** (escaleras al azar, largo y corto, de 1x a 10x: ningun estado intermedio tiene la liquidacion antes del stop si y solo si la orden inicial sola no la tiene; la liquidacion de la parcial se mueve en un solo sentido al llenar escalones; el corto del contraejemplo de D37, valido a 1x e invalido a 2x, da `EntryPlanError` y la corrida no arranca). Property: el barrido es la prueba de la equivalencia | 19, 21b | D37, A2 | Una escalera que pasa al construirse y deja una parcial liquidable antes del stop |
| `test_entry_plan_gives_the_adverse_leg_and_its_distance` (largo y corto: `SingleEntry.protect` devuelve la proteccion del catalogo tal cual y el `offset` de su stop como distancia, y `None` sin stop; `LadderEntry.protect` agrega su stop con nivel absoluto y motivo `sl`, con la distancia sobre el precio medio de la escalera llena) | 19 | D37, una sola fuente de la pata adversa | Una rama por tipo de entrada en `decide` que se olvida del stop de la escalera; la distancia de la escalera medida desde la orden inicial |
| `test_exit_catalog_cases` parametrizado por lado (largo y corto, espejo): stop solo; A; señal; A o señal, lo primero; **A recolocada cuando cambia el precio medio (`MoveFavorable`), y `tp_miss` cuando el nivel nuevo ya quedo pasado**; **B** (sube y espera la señal; rige desde la vela siguiente; toca y cierra del otro lado → `floor_miss`); **C** (un escalon atras; varios escalones en una vela; el primero deja el stop en la entrada; el ultimo no vende; toca 106 y cierra en 102,5 → `floor_miss`); **D** (arma la pata de trailing con la activacion y la distancia); **trinquete** (con ganancia sube; sube en cada vela con la señal prendida; nunca baja; si el stop no queda sobre la entrada, vende; sin ganancia vende) | 19 | FM.1, D18 | Un espejo del corto con el signo mal; un trinquete que baja; un piso por debajo de la entrada |
| `test_exit_catalog_is_polymorphic` (escaneo: `exits.py`, `axes.py`, `strategies.py` sin `if ... == "long"`, `"short"`, `"stop"`... ni `market ==`; `risk.py` sin texto de lado ni de pieza, y con lo propio de cada mercado en una sola funcion) | 19 | F4.13 | La cadena de `if` que el catalogo reemplaza |
| `test_order_manager_consumes_the_protection_transcript` (con los eventos de la transcripcion, el `OrderManager` queda con la proteccion, el `ExitState` y las notas esperadas; y `risk.plan`, con esas decisiones, arma exactamente sus pedidos) | 20 | Union de los frentes del venue y de decision | Lo mismo que `test_simulated_venue_emits_the_protection_transcript`, del otro lado |
| `test_resting_fill_never_drives_a_pocket_negative` **H** (una escalera y otra estrategia en el mismo sleeve, con la caja libre agotada y saltos al azar: ningun escalon en reposo deja el bolsillo en negativo al llenar, porque `reserved` guardo cada `P_k` con la comision taker; un limite llenado por salto en la apertura se cobra como taker). Property: el contraejemplo vive en el orden de llenado y en el salto | 20, 22 | D35, D37 | Un escalon que llena sin caja y mata la corrida por I3 en un camino de mercado |
| `test_is_flat_equals_book_is_open` (un residuo spot que se puede o no vender segun el precio: `is_flat` de `OrderManager` y `PositionView.is_open` del libro dan lo mismo, tambien cuando el precio cruza el nocional minimo despues del `CLOSE`) | 20 | Una sola definicion de "plana" | Dos viajes fundidos en un `RoundTrip`, o una reentrada que el libro asienta como `INCREASE` |
| `test_exit_state_advances_only_on_confirmation` (con `REJECTED_OLD_INTACT` el nivel no se da por movido y se vuelve a pedir en el cierre siguiente) | 20 | D18 regla 3, D33 | Un stop que el motor cree movido y el exchange no movio |
| `test_unprotected_position_exits_at_market` (acks y eventos fabricados: reemplazo con la vieja perdida; proteccion adjunta rechazada; lista cancelada sin pedirlo; escalon que llena sobre una posicion cerrada → `due()` devuelve la salida con motivo `unprotected`; un rechazo en el ack y el mismo rechazo como evento dan lo mismo) | 20 | D33 | La decision de que hacer con una posicion sin stop viviendo en el adaptador de Binance |
| `test_order_manager_emits_complements` (una parcial que vence: `ComplementIntent` en el tick siguiente, `-c1`, por la cantidad que falta y sin pasar por el sizer; `OrderTag.complement` `capped` hasta `max_complements`, `until_flat` sin tope, `none` nunca) y `test_exit_supersedes_other_intents_of_the_pair` (un complemento de entrada y una salida por señal del mismo par en el mismo tick: solo la salida, y el complemento queda `superseded_by_exit`; lo mismo una salida `unprotected` contra un `AdjustProtectionIntent`) | 20 | F4.11, D4.2, D4.4 | Un remanente de salida abandonado |
| `test_validate_run_rejects_before_the_first_tick` (un caso por cada punto de las dos listas de `engine/validate.py`. `validate_run`: spec que falta; `tradfi_perp`; trailing fuera de la grilla o del rango; excepcion de costos sobre un instrumento inexistente; **con apalancamiento, sin stop o con stop de mas de 30%, tambien cuando el stop es el de una escalera**; **una escalera que no se puede armar o no pasa A2**; **estrategia sin tamaño en una corrida sin `default_sizing`**; `short` sin arboles del corto o con arboles del largo; una cartera con pesos sobre el tope; y, desde el paso 26b, una compra por caida con un escalon cuya orden (`spot_buy_amount`, con la comision en quote) queda bajo el nocional minimo aunque el monto del escalon no. `validate_data`: datos que faltan; `base_tf` distinto del de la estrategia; un perpetuo sin funding fuera de `no_funding`, o uno nombrado con serie; **serie de 1 minuto que falta en un instrumento no nombrado**; trailing sobre un instrumento resuelto por vela base; **serie sin volumen no nombrada con el tope prendido**. Y que cada una devuelve todos los problemas juntos) | 21b, 26b | D7, D8, D24, D36, D37, D38 | Un `InstrumentData` de BTC armado sin su serie de 1 minuto que corre igual y da un resultado plausible |
| `test_default_sizing_is_explicit` (sin `sizing` y sin `default_sizing` no corre; con `default_sizing` corre y el resultado dice de donde vino el tamaño) | 21b | D36 | Todo el sleeve puesto en una operacion por un predeterminado que nadie escribio |
| `test_signal_strategy_cases` (los casos de comportamiento del motor semilla sobre `SignalStrategy.decide` con un contexto de prueba: flanco, sin reentrada, conflicto, `flip`) | 21b | M1, M7 | Una diferencia de semantica con el motor semilla que recien se ve en la reproduccion |
| `test_pocket_mismatch_stops_the_run_in_that_bar` (dos sleeves; un venue simulado con un instrumento asignado al bolsillo del otro sleeve: `backtest.run`, sin `run_checked`, levanta `ReconciliationError` con una `Divergence` de tipo `pocket` en la vela del primer fill, no al final) | 22 | D35 | Una atribucion entre sleeves equivocada que la comparacion por billetera no ve y que en una corrida de research nadie mira |
| `test_strategy_decides_only_when_its_base_bar_closes` (una cartera diaria, una señal diaria y una señal en 1h en la misma corrida: las diarias deciden una vez por dia y la de 1h una vez por hora; `DecisionContext.closing` trae solo los instrumentos que cerraron; `orders.due` corre en todo tick: un complemento de la señal diaria sale en la hora siguiente, sin esperar el dia (D4.2); un tick con `closing` vacio no hace decidir a nadie y si entrega lo de `due`; una señal RSI en 15m con una EMA en 1h y 4h decide cada 15 minutos con la ultima vela cerrada de 1h y 4h; la `NavRow` sale en todo tick con la etiqueta de la vela base mas chica) | 22 | D6 | Una estrategia diaria que decide en cada hora sobre la misma vela vieja y repite una entrada por flanco |
| `test_tick_is_a_single_pass` (con un venue y una estrategia que cuentan llamadas: un `poll`, una decision y un envio por tick, y un `poll` mas al cerrar la corrida; el libro asienta el fill de una entrada en el tick siguiente al que la mando; el diario queda en el orden de `seq` del venue: los fills de la apertura de `T`, despues el funding de `T`, despues lo que pasa dentro de la vela `T`) y `test_loop_sets_leverage_once_before_the_first_tick` (un `set_leverage` por instrumento de USD-M, antes del primer `poll`; rechazado → `LoopError` y la corrida no arranca) | 22 | D7, D29 | Una segunda ronda de decisiones dentro del tick, vuelta a meter; un orden de los hechos que cambia un resultado; un apalancamiento que cambia a mitad de la corrida |
| `test_unprotected_exit_through_the_loop` (con `FaultyVenue`: falla el reemplazo con la vieja perdida, y falla la proteccion adjunta; la posicion sale a mercado con motivo `unprotected` en la decision del tick siguiente al hecho, y llena en esa apertura; con la vieja intacta, sigue) | 22 | D33 | Una posicion sin stop mas de una vela; la reaccion viviendo en el adaptador |
| `test_partial_fill_and_complement_change_average_price` y `test_exit_complements_until_flat` (por el loop: tope de participacion, complemento al tick siguiente, precio medio de los fills) | 22 | F4.11, D4.2 | Precio medio de la orden en vez del de los fills; posicion que queda abierta con un remanente |
| `test_unlevered_twin_keeps_the_price_levels` (los niveles de la gemela son los de la apalancada bit a bit, tambien los escalones y el stop de una escalera y la activacion de un trailing; usa `margin_pct_to_price`; la distancia del trailing y la del trinquete no cambian) y `test_run_pair_reports_what_differs` (una liquidacion que solo existe en la apalancada aparece como diferencia) | 28 | D27 | Una gemela con otro stop; una variante apalancada sin su 1x |
| `test_rebalance_sells_first_then_buys_on_the_next_bar` (las ventas llenan en la apertura siguiente a la decision y las compras en la apertura de la vela que sigue, nunca en el mismo envio; con un salto en la apertura, las compras se dimensionan con lo que entro, no se rechaza ninguna y no hay saldo negativo; si las ventas siguen abiertas, espera sin gastar un reintento; sin nada que vender, compra en el primer envio) | 25 | D34 | Un saldo negativo en un rebalanceo de oro; una compra dimensionada con un producido que todavia no existe |
| `test_rebalance_buy_retry_is_one_per_bar_up_to_the_cap` (con `FaultyVenue` rechazando la compra, y con una compra que llena parcial por el tope de participacion: se reintenta una vez por vela, `max_buy_retries` veces, y despues queda `REBALANCE_INCOMPLETE` hasta la proxima fecha; la fecha del calendario no corre hasta que el rebalanceo termina) | 25 | D34 | Un reintento sin tope; un rebalanceo dado por hecho a medias |
| `test_drop_band_cases` (caida 0, precio por encima del nivel fijo (`dd > 0`) y caida menor que el segundo escalon: el 0; exactamente en una caida: ese escalon; 75% con el ultimo en 70%: el ultimo; `NaN`: `None`; y con `drawdown_reached` cambiada por una comparacion estricta, el borde cambia a la vez en `drop_band` y en `drawdown_below`: hay una sola comparacion; `RollingHigh.drawdown` con menos de N velas da la caida contra el maximo de las que hay, y desde la vela N es igual, vela a vela, al indicador `drawdown_from_high`, que sigue en `NaN` antes) | 26b | D38 | Un escalon de mas o de menos en el borde, un `dd` positivo sin escalon, dos copias de la comparacion, o la ventana parcial filtrada al indicador |
| `test_drawdown_buy_buys_the_step_amount_on_schedule` (por el loop con `run_checked`; el ejemplo de Santi: compras semanales, `max` por defecto (`rolling_days: 730`, y `warmup()` igual al del plugin), velas diarias que bajan de 100.000 a 65.000 y vuelven: cada semana una compra de mercado por monto en la apertura siguiente al primer cierre de la semana, por el monto del escalon de esa vela (10, 20, 30... 70); nunca una venta; con `max: {level: 100000}` y el precio por encima, 10; con `day` y `month`, el dia y el mes; una semana cuya vela tiene la caida en `NaN`: ninguna orden, `skip` con `drawdown_buy_no_drop`, y la semana siguiente compra normal; con la ventana empezando en la primera vela de la historia y `rolling_days` mayor que la historia, la primera semana ya compra, con la caida contra el maximo de las velas que hay) | 26b | D38, D6 | Un monto de otro escalon, una compra fuera de fecha, una venta, un hueco que corre la compra, o una compra por caida que espera a llenar la ventana |
| `test_drawdown_buy_skips_when_the_sleeve_cash_is_short` (la caja libre del sleeve por debajo del monto: ninguna orden, `CASH_BELOW_MIN_FILL` en `skipped`, y la semana siguiente compra solo su propio monto; con otra estrategia del sleeve que gasta antes en el mismo tick, la compra tambien se saltea entera) | 26b | D38, D4.4 | Una compra a medias, o un intervalo que se acumula |
| `test_min_fill_skips_the_whole_buy` (sobre `risk.plan`, sin el loop: con caja libre del 99% de lo pedido, `min_fill` 1 saltea entera con `CASH_BELOW_MIN_FILL` y `min_fill` 0 achica al 99%; con la caja justa entra entera) y `test_spot_buy_amount_cases` (`P / (1 + c)` con la comision en quote y `P` con la comision en el activo recibido; `None` un paso debajo del nocional minimo y el monto justo en el) | 26b | D4.4, D19, D38 | Dos reglas para la misma falta de caja; un nocional minimo que `validate_run` y `risk.plan` miden distinto |
| `test_ruin_ends_the_run` (hay cuotas y el equity es cero: termina con `ruined_at`, no aplica el aporte siguiente; **el primer tick no es ruina**) | 22 | D32 | Una division por cero en el valor cuota |
| `test_smoke_strategy_runs_end_to_end` (`dev_smoke.yaml`, dos timeframes, con `default_sizing` en la corrida) | 22 | Criterio del bloque F4 | Cableado roto entre YAML, arbol, motor y libro |
| `test_parallel_runs_are_identical` (la misma corrida en el proceso y en un `ProcessPoolExecutor`; mismo `RunResult`) **slow** | 29 | FM.10, sin estado global | Un registro de plugins mutado en la corrida, o un contexto `decimal` global |
| **criterios de aceptacion** | | | |
| `test_engine_reproduces_seed_trades` (seccion 6.3): todas las celdas del pre-registro del exploratorio en sus dos variantes, sobre las velas sinteticas de `test_exploratorio_integration.py`, con la configuracion equivalente | 24 | Criterio "reproduce el exploratorio 1" | Una diferencia de semantica (flanco, conflicto, `flip`, gap, `trade_start`) entre los dos motores |
| `test_fixed_50_50_matches_rebalanced_portfolio` (seccion 6.4: con la vela del desfase plana, coincide con el benchmark dentro de la tolerancia derivada) | 25 | Criterio de la cartera | Un rebalanceo que se autofinancia mal, o fuera de fecha |
| `test_rebalance_lag_costs_exactly_the_idle_cash` (seccion 6.4: con la vela del desfase en movimiento, la diferencia contra el benchmark es el monto de la compra por el retorno del activo comprado en esa vela, calculada con los numeros de la corrida) | 25 | Criterio de la cartera, con el desfase declarado (D34) | Una tolerancia elegida a ojo que tapa un error de costo; una compra que no sale en la vela siguiente |
| `test_unit_value_ignores_contributions` y `test_deposit_is_valued_before_it_is_applied` (1.000 de equity y un aporte de 100; la cota de D15, no igualdad, con fracciones exactas `E/U`) | 26 | FM.5, D15 | El valor cuota de 1,1 de un aporte valuado despues de sumarlo; retorno inflado por los aportes |
| `test_cash_schedule_lands_on_base_bar_closes` (un aporte con fecha nominal entre dos cierres, o en un hueco, cae en el primer cierre posterior; el diario del libro y el del venue lo tienen en el mismo orden) y `test_split_cash_has_one_order` (primero por sleeve, despues por billetera; el caso 75/25: ningun sleeve recibe caja donde no opera) | 13 | D10, D15 | Un aporte asentado despues de los fills del tick en un diario y antes en el otro; 187,50 ociosos en una billetera |
| `test_directed_contribution_goes_to_its_sleeve` (`split_cash` con `{reserva: 1}` le da todo a la reserva, repartido por sus billeteras; un aporte sin `sleeves` reparte igual que con los pesos de los sleeves; un sleeve con peso 0, primero en orden alfabetico, con un monto que no se reparte exacto entre los demas: no recibe nada, ni el resto, y no aparece en las partes) y `test_sleeve_move_is_scheduled_as_two_legs` (`build_cash_schedule` arma las dos patas con sus `ref`, el mismo `at` y el primer cierre posterior a la fecha nominal; `by_ref` encuentra las dos) | 26c | D39, D10 | Un segundo reparto para los aportes dirigidos; un movimiento que el venue y el libro ven en ticks distintos |
| `test_sleeve_move_moves_the_pockets_or_nothing` (venue simulado: con lo libre del bolsillo origen suficiente, un `withdrawal` y un `deposit` con sus `ref`, la billetera igual y los bolsillos movidos, despues de los aportes del mismo instante; con lo libre de menos, contando lo bloqueado por una orden en reposo: ningun evento, `sleeve_moves_skipped` en 1 y la declaracion) | 26c | D39, D35 | Un movimiento que deja un bolsillo en negativo, o uno a medias |
| `test_sleeve_move_through_the_loop` (con `run_checked`: un movimiento mensual de un sleeve con una cartera a otro con una compra por caida; el libro asienta el `Withdrawal` del origen y el `Deposit` del destino en una sola alta; la caja de cada sleeve es su bolsillo en cada vela; las cuotas bajan a lo sumo 1e-18 y el valor cuota no baja, con fracciones exactas; `ctx.deposits` del destino trae el monto movido; un movimiento salteado no deja nada en el diario; y la misma corrida con el sleeve destino en peso 0: sin eventos hasta el primer movimiento, la compra por caida saltea por caja (`CASH_BELOW_MIN_FILL`) hasta entonces, y las invariantes y la comparacion contra el venue cierran desde el primer tick) | 26c | D39, D15 | Un movimiento que el libro asienta y el bolsillo no, o que baja el valor cuota |
| `test_segments_partition` (la composicion de los retornos por año da el total; por regimen, cada vela en exactamente una etiqueta) | 21 | FM.8 | Un año contado dos veces; un tramo perdido entre etiquetas |
| `test_regime_labels_truncation_invariant` **H** sobre el corte | 21 | D22, invariante 1 | Media de 200 centrada |
| `test_metrics_reuse_backtest_metrics` (`run_metrics` sobre un valor cuota conocido da lo mismo que `backtest.metrics` sobre la misma serie) | 21 | D21: una sola copia de cada formula | Un Sharpe reescrito con otra convencion |
| `test_build_result_needs_only_the_loop_outcome` (el motivo y el sleeve de cada round trip salen de las notas de fill; los niveles, en las dos unidades, y el riesgo de la operacion salen del registro de decisiones; los escalones llenos) | 21 | D28, DM4 | Dos frentes suponiendo cada uno de donde sale el motivo |
| `test_metrics_match_quantstats_reference` (paso 11: cada metrica contra el fixture generado con `quantstats`, con la convencion de dias escrita en `meta.json`) | 11 | D31 | Una formula propia que nadie contrasto contra nada externo |
| `test_engine_speed_budget` **slow** (corrida de referencia de la seccion 8.2; falla si tarda mas de 5 veces el objetivo) | 29 | FM.10 | Una regresion de un orden de magnitud (un `DataFrame` por vela; los 60 minutos de cada vela recorridos siempre) |
| **config** | | | |
| `test_existing_yamls_resolve_unchanged` (`dev_smoke` y cada celda del pre-registro: mismo `ResolvedStrategy`; `sizing` ausente; `entry` sigue siendo el texto `"single"`) | 8 | Compatibilidad del schema | Un default nuevo que cambia el exploratorio; un `entry` normalizado que rompe el motor semilla |
| `test_schema_still_builds_what_the_seed_tests_build` (`StrategySpec(leverage=3)` sin stop y `StrategySpec(direction="short")` con `buy` y `sell` siguen construyendo: el rechazo esta en `validate_run`) | 8 | 6.5 | Un validador nuevo que rompe `test_unsupported_axes_are_rejected` por fuera de su `pytest.raises` |
| `test_risk_and_exits_are_mutually_exclusive` (el bloque `risk` heredado, `sl_pct` y `tp_pct`, contra `exits`), `test_sizing_has_a_single_form` (`sizing` solo admite `kind: fixed_fraction` con `fraction` positiva; cualquier otro `kind` se rechaza con la lista de los validos), `test_spot_only_leverage_1`, `test_entry_text_is_only_single` (`"dca"` y `"ladder"` sueltos se rechazan), `test_ladder_spec_is_validated` (`max_rungs` cero, `step_pct`, peso o multiplicador no positivo, falta `stop_pct`, una pieza `stop` suelta al lado; los pesos no tienen que sumar nada), `test_two_resting_favorable_exits_are_rejected`, `test_step_levels_must_increase`, `test_exits_have_no_unit_field`, `test_portfolio_weights_sum_at_most_1`, `test_unknown_exit_kind_rejected`, `test_portfolio_rejects_signal_fields`, `test_portfolio_market_is_spot_only` (`market: usdm_perp` no carga, DM3) | 8 | Rechazo de configs imposibles (restriccion 2 del bloque F2); D18, D28, D37, DM3 | Un parametro mal escrito ignorado en silencio |
| `test_drawdown_buy_spec_is_validated` (sin escalones; primera caida distinta de 0; caidas no crecientes o de 1 o mas; un monto cero o negativo; `max` con las dos claves, con `rolling_days` 0 o con `level` no positivo; sin `max`, `{rolling_days: 730}`; `drop` y `level` cargan como `float` y `amount` como `Decimal`; `every` fuera de `day`, `week` y `month`; `market` distinto de `spot`; un campo de venta) y, en `test_strategy_config_dispatches_by_kind`, `kind: drawdown_buy` pasa a cargar como `DrawdownBuySpec` (hasta el paso 26b se rechaza) | 26b | D38, D16 | Un parametro mal escrito ignorado en silencio; un umbral de decision que llega a `engine/` como `Decimal` |
| `test_resolve_handles_a_short_only_strategy` (`resolve()` con `buy` y `sell` ausentes no levanta `KeyError`) | 8 | `resolve` con arboles opcionales | Una estrategia solo corta que no carga |
| `test_run_spec_shape_is_validated` (una sola moneda de cuenta; un dueño por moneda y billetera; pesos de los sleeves; el nombre `cuenta` reservado; un sleeve con plata en una billetera donde no opera, o sin plata donde opera; `resolution` y `participation` bien formados) | 8 | D9, D10, D13 | Una identidad de PnL que suma USDT con USDC; caja ociosa sin aviso |
| `test_contributions_and_moves_are_validated` (un aporte suelto y una lista cargan igual; `sleeves` que no suman 1 o que nombran un sleeve que no existe; sin `sleeves`, el `RunSpec` pone los pesos de los sleeves; un movimiento con origen igual al destino, con un sleeve que no existe o con una billetera que uno de los dos no tiene; un sleeve con `weight: 0` carga y uno negativo no; y `test_section_4_5_run_example_loads` lee el aporte de la lista) | 26c | D39 | Un aporte dirigido a un sleeve que no existe, que se reparte en silencio |
| **datos (Fase 1, tocados)** | | | |
| `test_exact_bars_match_float_frames_bitwise` **H** (velas 1m al azar en enteros; para cada timeframe, `exact(tf) / SCALE == get(tf)[ohlc]` bit a bit) | 7 | D5 | Un frame `float` de indicadores que cambia y desalinea la reproduccion |
| `test_base_bar_is_the_aggregate_of_its_minutes` **H** (`exact(tf)` contra `exact("1m")` agrupado; y `InstrumentData` rechaza al construirse una vela base que no lo cumple) | 7, 13 | D5, D7 | Un descenso perezoso que saltea un minuto que si tocaba el nivel |
| `test_exact_volume_overflow_raises` | 7 | D5: el volumen exacto no desborda callado | Un volumen diario de DOGE que da la vuelta en `int64` |
| `test_read_candles_output_unchanged` (mismo frame antes y despues de la refactorizacion, sobre la base de prueba) | 7 | D5 | La extraccion de la lectura cambia el dtype o el indice |
| `test_sealed_exact_loaders_respect_the_cutoff` | 7 | FM.9 | Un cargador exacto sin el chequeo posterior del sello |
| **indicadores (pasos 9 y 10)** | | | |
| `test_psar_warmup_is_sufficient_by_acceleration` (parametrizado por aceleracion: canonica, lentas y rapidas; toda la historia contra las velas de arranque declaradas; valor y direccion en `t`; sobre el sintetico, el tramo de BTC y los recortes reales, mas el recorte nuevo del peor caso lento) y `test_psar_unmeasured_acceleration_is_rejected` | 9 | D30; deuda de `CLAUDE.md` seccion 5 | Un PSAR lento que en vivo arranca con otra tendencia que en backtest |
| `test_drawdown_from_high_*` (los del procedimiento `registrar-indicador`: paridad, referencia ingenua, warmup, truncamiento) | 10 | DM3, invariante 1 | La caida medida contra un maximo que incluye el futuro |

### 6.2 Por que esos son property tests y los demas no

- El **libro** (F3.12) es el caso de libro de texto: la propiedad (la invariante)
  es la especificacion, y los errores viven en secuencias que nadie escribe a
  mano. El generador produce eventos validos y un porcentaje de invalidos (que
  tienen que ser rechazados sin tocar nada). Con `max_examples` alto en un
  perfil `slow`. **El generador solo no alcanza**: prueba que `apply` es
  coherente consigo mismo, y fabrica `quote_qty`, `realized_pnl` y
  `margin_delta` respetando las reglas que el libro exige. Por eso el oraculo
  sobre la caja (`test_cash_oracle_from_events`), que no usa codigo del
  libro, y las propiedades con contenido propio (I6a, I6c, I6d).
- El **venue simulado** (`test_venue_properties.py`): "caja mayor o igual que
  los margenes" e "ida y vuelta no crea dinero" dependen de como calcula y
  redondea **el venue**; con eventos fabricados por el generador del libro se
  cumplen por construccion. Y los caminos donde una posicion pierde mas que
  su margen son combinaciones que nadie enumera: funding, saltos y huecos al
  azar.
- El **oraculo desde cantidad y precio** (`run_checked`) no es un property test en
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
| Mercado | `market` de la celda (perpetuo sintetico sin funding para oro y PAXG en `both`) | Igual, con esos instrumentos en `venue.no_funding` (D24) |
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
| R8 | **La vela abre pasada el take profit y despues toca el stop** | Semilla: gana el stop. Motor: el take profit llena en el punto de apertura, que ocurrio antes (D7, decidido por Santi) | **En ninguna corrida del exploratorio 1**: ninguna celda del pre-registro tiene take profit. Solo en los casos portados con `tp_pct`, donde un test lo fija (`test_tp_gap_at_the_open_fills_before_a_later_stop`) |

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
comparar en ninguna, se compara **el retorno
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

**El desfase.** El benchmark rebalancea de un solo golpe, al cierre de la
primera fila de cada trimestre. El motor vende en la apertura siguiente a esa
fila y **compra una vela despues** (D34). Ya no dan lo mismo en cualquier
serie: durante la vela del desfase, la caja de la compra no esta invertida.
El criterio de `FASES.md` ("da lo mismo, salvo cuantizacion") hay que
corregirlo (`FASE_2_CORRECCIONES_DOCS.md`, seccion 1, fila 16a); aca esta como se compara.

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
de la corrida y exige estar debajo. (`c^2 x rotacion` a secas no alcanza: la
compra inicial, que da `c^2 / (1 - c^2)`, la pasa por un termino de orden
`c^4`. En el prototipo la diferencia quedo entre 0,90 y 1,00 veces la cota,
con `c` de 0,05% a 0,3%.)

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
unidades y el benchmark `B / p_i`. Si la vela `i + 2` tambien es plana
(`p_(i+2) = p_(i+1) = p_i (1 + r)`), en esa fila vale `-B x r`. Ademas el
test exige que `B` coincida, dentro de la tolerancia base, con lo que el
benchmark compra en esa fila (`|w V' - h|` del activo comprado). En el
prototipo, con `r` de 2% y de 5%: la diferencia contra la formula es 1,8e-15
con `c = 0` y 1,5e-6 con `c = 0,1%`.

Los dos juntos dicen: el motor rebalancea igual que el benchmark, una vela
tarde en la compra, y la diferencia que eso produce es exactamente la que
tiene que ser.

Lo que estos tests no cubren, porque el benchmark no lo tiene, va en tests
aparte (`test_rebalance_sells_first_then_buys_on_the_next_bar`,
`test_rebalance_sell_and_buy_intents`): con un salto en la apertura las compras se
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
| `tests/test_backtest.py` | **Una sola linea** (paso 8; autorizada por Santi). En `test_unsupported_axes_are_rejected`, el caso parametrizado `{"entry": "dca"}` pasa a `{"entry": {"kind": "ladder", ...}}` con una escalera valida escrita como objeto. El test sigue afirmando lo mismo: el motor semilla rechaza una entrada que no es `single` con `NotImplementedError` (`backtest/simple.py` compara `spec.entry != "single"`). **Los otros dos casos de esa parametrizacion no se tocan y tienen que seguir construyendo**: `{"market": "usdm_perp", "direction": "short"}` (una `StrategySpec` solo corta con `buy` y `sell` y sin arboles del corto) y `{"market": "usdm_perp", "leverage": 3}` (apalancada y sin stop). El test los construye **fuera** de su `pytest.raises`; por eso las reglas "con `short`, arboles del corto" y "con apalancamiento, stop obligatorio" viven en `validate_run` y no en el schema (seccion 3, `config/`). `test_schema_still_builds_what_the_seed_tests_build` lo fija |
| `tests/test_backtest_position.py`, `test_backtest_metrics.py`, `test_exploratorio_integration.py`, y el resto de `test_backtest.py` | **No se tocan**: siguen probando la referencia. La restriccion 2 del bloque F4 ("los tests de comportamiento de `simple.py` siguen pasando, adaptados a la API nueva") se cumple **portando** sus casos de comportamiento al motor en `tests/test_engine_loop.py`, `test_engine_strategies.py` y `test_engine_exits.py` (entrada a la apertura siguiente, flanco, sin reentrada tras stop, conflicto, `flip`, gap del stop, take profit en el nivel, `trade_start`, funding, fin), cada uno con su nombre de origen en el docstring, y con `test_engine_reproduces_seed_trades` que corre los dos motores sobre lo mismo |

---

## 7. PASOS DE CONSTRUCCION

Un paso, un commit, suite verde al final de cada uno (hoy 2076 tests; cada
paso suma los suyos). Los tests van en el mismo commit que el codigo. Tamaño:
**S** menos de 150 lineas de produccion, **M** hasta 400, **L** mas. Son 35
pasos en siete tandas: 32 numerados mas el **21b** (la validacion de la
corrida y la construccion de estrategias, separadas del loop), el **26b** (la
compra escalonada por caida, D38) y el **26c** (aportes dirigidos y
movimientos entre sleeves, D39); se numera asi para no correr la numeracion
que citan los reportes de los gates.

### 7.1 Tabla de pasos

| # | Commit | Contenido | Tamaño | Depende de |
|---|---|---|---|---|
| **Tanda 0 (en serie)** | | | | |
| 1 | `domain: dinero en Decimal, tipos y precisiones por activo` | `domain/types.py` (con `InstrumentId`), `domain/money.py` (DM1 con su mapa fila → regla, `to_scaled`, los helpers que exigen `Decimal`, el contexto local; D16), `domain/account.py` (`ACCOUNT_SLEEVE`, `AssetSpec`, `AssetBook`, `AccountSnapshot`), `tests/test_money.py`, `tests/test_money_static.py` (los escaneos, que corren sobre lo que haya). Crea los paquetes `venue`, `ledger` y `engine` vacios (`__init__.py`) y suma los cuatro a `SCAN_DIRS` de `tests/test_holdout_seal.py` | M | — |
| 2 | `domain: series de mercado exactas` | `domain/series.py` (`ExactBars` con `span` y sus accesores, `FundingSeries`, `CashSchedule` con sus partes (solo aportes), el protocolo `MarketTape`), `tests/test_domain_series.py` | S | 1 |
| **Tanda 1 (en paralelo: frentes A, B, C, D, E, G)** | | | | |
| 3 | `ledger: eventos con el flujo del venue y diario con alta atomica` | `ledger/events.py` (cuotas en `Deposit` y `Withdrawal`, base y quote en `Fill`, quote en `Liquidation`, `VALUATION_RULES_VERSION`), `ledger/journal.py` (`append_batch`), `tests/test_ledger_journal.py` | S | 1 |
| 4 | `ledger: libro, invariantes, comparacion contra el venue y property tests` | `ledger/book.py` (con `BookSnapshot` y `Valuation`), `ledger/invariants.py` (I1 a I6 con el chequeo local de I6c, `flows` pura, `Tally`), `ledger/reconcile.py` (`diff`, `Reconciler`, `ExactReconciler`), `tests/helpers_ledger.py` (generador completo de F3.12), `tests/test_ledger_book.py`, `tests/test_ledger_properties.py`, `tests/test_ledger_reconcile.py`. Todo 4.2: spot por saldo neto y polvo, USD-M por `entry_notional` y margen, funding con excedente, las cuatro cotas, tercer activo, sleeves, cuotas, politica de ajustes | L | 3 |
| 5 | `venue: specs por instrumento, cuantizacion y margen aislado` | `venue/instruments.py` (con `is_unsellable`, `flat_after_fill` y `validate_trailing`), `venue/margin.py` (30% escrito y 31% tolerado, la formula exacta, `liquidation_ratio` y la condicion de 1x, en un solo lugar), `config/venue/assets.yaml`, `config/venue/instruments.yaml` (ticks y pasos del roadmap marcados `manual` y `[VERIFICAR]`; primer tramo de margen de cada perpetuo, de D8; la foto y el resto de los tramos llegan en el paso 31), `neutral_spec_book`, `parse_exchange_info` con un payload sintetico en `tests/fixtures/venue/`, validacion de `tick x step` y de los limites del trailing | M | 1 |
| 6 | `venue: costos por escenario con excepcion por par` | `venue/cost.py`, `config/venue/costs.yaml` con los cinco escenarios (D13) | S | 5 |
| 7 | `data: OHLC entero de la vela base y de 1 minuto, y cargadores sellados exactos` | `data/candles.py`, `data/resample.py` (`exact(tf)`, tambien `"1m"`; desborde del volumen), `research/holdout.py` (`read_daily_exact_sealed`); casos en `tests/test_data_resample.py` y `tests/test_holdout_seal.py` | M | — |
| 8 | `config: salidas, sizing, escalera, cartera y corrida` | `config/schema.py` (sin alias `dca`, `LadderSpec` con sus pesos, sus caidas y su stop, `sizing` opcional y con una sola forma, `buy` y `sell` opcionales en el tipo), `config/portfolio.py` (`PortfolioSpec` solo spot; `DrawdownBuySpec` entra en el 26b), `config/run.py` (sleeves con billeteras, aportes, `resolution`, `participation`, `no_funding`, `risk`, `default_sizing`), `config/loader.py` (las dos lineas de `resolve()`), `tests/test_config_engine_yaml.py`, compatibilidad con los YAML existentes, y **la linea de `tests/test_backtest.py`** (6.5) | M | 1 |
| 9 | `rules: warmup del PSAR por aceleracion` | `tests/test_warmup_psar_acceleration.py` primero (falla para las lentas), `rules/_psar.py` (tabla medida, rechazo de lo no medido), el recorte nuevo y `warmup_sources.json` en `tests/fixtures/binance/` **[SANTI]** (lo corta Santi del store), `tests/test_warmup_sufficiency.py`, `docs/research/REFERENCIA_INDICADORES.md` | M | — |
| 10 | `rules: indicador drawdown_from_high` | Procedimiento `registrar-indicador` entero (`rules/_drawdown.py`, `tests/conftest.py`, fixtures de paridad y referencia, `tests/test_warmup_sufficiency.py`) | M | 9 (mismo frente: comparten archivos de test) |
| 11 | `tests: referencia externa de las metricas con quantstats` | `tests/fixtures/metrics_reference/` (`generate.py`, `meta.json`, curvas y numeros), `tests/test_metrics_reference.py` contra `backtest/metrics.py`. **[SANTI]** autoriza instalar `quantstats` en un entorno aparte y descartable; no entra a `requirements.lock`. Sin codigo de produccion | S | — |
| **Tanda 2 (en serie)** | | | | |
| 12 | `venue: interfaz definitiva` | `venue/base.py` entero (ordenes sin `tag` ni `leverage`, listas con `linked_entries`, proteccion adjunta, `ReplaceOutcome` y `ReplaceAck`, `LeverageAck`, eventos con el flujo y sin fases, `Venue`, identificadores, `attached_level`, `would_trigger_immediately`, `validate_order_list`, `account_snapshot`), `tests/test_venue_base.py` | M | 1, 5, 6 |
| 13 | `engine: registros, reloj, feed, calendario de aportes y helpers de test` | `engine/records.py` (`OrderTag` con `complement`, `LevelReport`, `DecisionRecord` con `levels` y `risk_of_capital`, `FillNote`, `NavRow`, `LoopOutcome`, `REASONS`), `engine/clock.py`, `engine/feed.py` (`InstrumentData` con su verificacion, `BarView`, `PreparedSignals`, `live_window`, `MarketFeed`, `HistoricalFeed`, `MarketView`), `engine/cash.py` (`split_cash`, `build_cash_schedule`), `tests/helpers_engine.py` (velas sinteticas de 1 minuto y su vela base, `IncrementalFeed` con sus dos ventanas, `FaultyVenue`, `PROTECTION_TRANSCRIPT` con sus dos secuencias, un `RunSpec` minimo), `tests/test_engine_clock_feed.py` | L | 2, 4, 7, 8, 12 |
| **Tanda 3 (en paralelo: frentes H, I, J)** | | | | |
| 14 | `venue simulado: mercado, comisiones, funding, aportes, bolsillos y rechazos` | `venue/simulated.py` sin ordenes en reposo: `poll` (uno por tick, y el de cierre), `OPEN_FILL`, `FUNDING` con su signo y contra el margen, `CASH` con `ref`, cuenta propia (libre y bloqueado, por bolsillo), el dinero de cada fill calculado una vez, rechazos, spot por monto, `set_leverage`, fin de datos; `tests/helpers_venue.py`, `tests/test_venue_simulated.py` | L | 13 |
| 15 | `venue simulado: ordenes en reposo en cuatro puntos, por vela base y por minuto` | Recorrido (`bar_path` y las seis reglas de D7), la serie de resolucion que da la cinta, descenso perezoso, `FillModel` optimista y pesimista, listas (una cancela a la otra, saldo bloqueado una vez, reemplazo atomico con su `ReplaceOutcome`, `linked_entries` cancelados en un solo lugar al quedar plana segun `flat_after_fill`, al vencer la inicial sin llenar o al rechazarse su proteccion), proteccion adjunta (una pata con `level` ya cruzada al llenar se rechaza, D33), `close_position`, rechazos de D29; la mitad del venue de la transcripcion de proteccion; `tests/test_venue_resolution.py` | L | 14 |
| 16 | `venue simulado: trailing` | `TRAILING_STOP`: activacion, extremo, disparo, salto; su parte del chequeo previo del descenso | M | 15 |
| 17 | `venue simulado: parciales por participacion` | `ParticipationCap` con ventana anterior a la apertura de la vela del fill, los instrumentos sin volumen nombrados, IOC de mercado, remanente de limite | S | 15 |
| 18 | `venue simulado: liquidacion en margen aislado` | Liquidacion en el recorrido y con salto; recalculo de `LP` con el funding (y en el chequeo previo del descenso); funding que supera el margen; liquidacion antes de los fills de mercado de la apertura; ningun fill mas alla de la liquidacion; cargo de liquidacion aparte; contadores de D8; la cancelacion de `linked_entries` tambien con la liquidacion. `tests/test_venue_properties.py` | L | 16, 17 |
| 19 | `engine: contratos de la decision, lados, entradas y salidas` | `engine/intents.py` (intenciones, `LegPlan`, `ComplementIntent`, `RebalanceSell` y `RebalanceBuy`, acciones de salida, `OrderPlan` con `tags`, `OrderManagerView`), `engine/axes.py` (`is_beyond`, `rising_edge`, `EntryPlan.protect` y `LadderEntry`: pesos, caidas sumadas, stop sobre el precio medio lleno, A2 con `liquidation_ratio`, y el rechazo de una escalera que no se puede armar), `engine/exits.py` (FM.1 entero: A, B, C, D, señal, trinquete, `margin_pct_to_price`, `protection`, `combine`), `tests/test_engine_exits.py` (con los casos de las entradas: los niveles y el stop de la tabla de D37, y la escalera que no se puede armar), escaneo de `if` por nombre | L | 13 |
| 20 | `engine: riesgo, tamaño, topes, rebalanceo y ordenes` | `engine/risk.py` (formula de DM4 con `FixedFraction`, el riesgo por operacion informado, regla de distancia con `margin.check_stop`, la escalera llena y A2 con la spec vigente, una salida que anula las demas intenciones del par, `rebalance_targets` con `RebalanceSell` y `RebalanceBuy`), `engine/orders.py` (un solo manejador de resultados, posicion sin proteccion, complementos por `OrderTag.complement`, `ExitState`, `is_flat`), `tests/test_engine_risk.py`, `tests/test_engine_orders.py` (con la mitad de decision de la transcripcion) | L | 19 |
| 21 | `engine: resultados y metricas por periodo y por regimen` | `engine/results.py` (`RunResult`, `RoundTrip` con los niveles en las dos unidades y el riesgo de cada operacion, `build_result` desde el `LoopOutcome`), `engine/metrics.py`, `engine/segments.py` (FM.8, D22), `tests/test_engine_results_metrics.py`; el test del paso 11 suma `run_metrics` | M | 13 |
| **Tanda 4 (en serie)** | | | | |
| 21b | `engine: traduccion al libro, validacion de la corrida y estrategia de señales` | `engine/translate.py` (`to_ledger`, `flat_after` sobre `instruments.flat_after_fill`, `fill_role`), `engine/validate.py` (`validate_run`, que construye, y `validate_data`), `engine/strategies.py` (`Strategy`, `DecisionContext`, `SignalStrategy`), `engine/build.py` (`build_strategy`, `STRATEGY_KINDS` con `signal`), `tests/test_engine_translate.py`, `tests/test_engine_validate.py`, `tests/test_engine_strategies.py` | M | 18, 20, 21 |
| 22 | `engine: TradingLoop de una pasada por tick y comparacion contra el venue` | `engine/loop.py` (el apalancamiento fijado antes del primer tick, `refresh` primero, quien decide en cada tick, un `poll`, valuacion antes de los aportes, `Reconciler` inyectado, una decision y un envio, el `poll` de cierre, ruina), `engine/backtest.py` (`run`, `load_venue_config`, `PocketReconciler`), `run_checked` en `helpers_engine` (con el oraculo), `tests/test_engine_loop.py` (smoke de `dev_smoke.yaml`, reinicio a mitad, signo de funding invertido, monto mal calculado por el venue, mercado al azar, el tick de una sola pasada, posicion sin proteccion con `FaultyVenue`, parciales y complementos, la escalera con el salto que pasa su stop, el ejemplo de unidades de Santi, casos portados de `test_backtest.py`), escaneos de ramas por modo, de la composicion y del grafo de `engine` | L | 21b |
| 23 | `engine: guard de look-ahead y simulador de vivo` | `tests/test_engine_lookahead.py` (truncamiento del diario resolviendo por minuto y por vela base, `IncrementalFeed` con las dos ventanas sobre una estrategia de señales, warmup corto, inventario de los catalogos que ya existen). Sin codigo de produccion salvo lo que el guard obligue a corregir | M | 22, 9 |
| 24 | `engine: reproduce el motor semilla` | `engine/results.py` (`to_contract_trades`, que lee `SimFillDetail` del venue simulado), `tests/test_engine_reproduces_seed.py` (6.3, en CI) | M | 23 |
| **Tanda 5 (en paralelo: frentes K, L)** | | | | |
| 25 | `engine: estrategias de cartera, reserva y rebalanceo` | `engine/portfolio.py`, registro del `kind` en `engine/build.py`, `tests/test_engine_portfolio.py` con los dos tests de 6.4, el rebalanceo en dos velas (tambien con salto) y el reintento con tope; y en `tests/test_engine_lookahead.py`, la cartera en el guard, en el simulador de vivo y en el inventario de catalogos | L | 24, 10 |
| 26 | `engine: aportes, compra periodica y valor cuota` | `on_deposit` en `engine/portfolio.py`; en `tests/test_engine_portfolio.py`, los tests de FM.5 y de la valuacion antes del aporte sobre el motor entero | S | 25 |
| 26b | `engine: compra escalonada por caida desde un maximo` | `config/portfolio.py` (`DrawdownBuySpec`, con `max` como union por clave y los tipos de D38), `config/loader.py` (la etiqueta `drawdown_buy` en `StrategyConfig`), `config/run.py` (la estrategia en `_owned`, D9), `rules/_drawdown.py` (las primitivas `drawdown_reached` y `drawdown_series`), `engine/intents.py` (`RebalanceBuy.min_fill`), `engine/risk.py` (la regla de `min_fill` y `spot_buy_amount`); en `engine/portfolio.py`: `day` y `week` en `PeriodCalendar`, `drop_band`, `DROP_REFERENCES`, `DrawdownBuyStrategy` y `min_fill=0` en las compras de la cartera; el `kind` `drawdown_buy` en `engine/build.py`; el chequeo del nocional minimo en `engine/validate.py`; sus tests de 6.1 en `tests/test_config_engine_yaml.py`, `tests/test_engine_risk.py`, `tests/test_engine_portfolio.py` y `tests/test_engine_validate.py` (el nocional minimo y los calendarios en `test_schema_literals_match_catalogs`, que vive ahi desde el 21b); en `tests/test_engine_lookahead.py`, la estrategia en el guard, en el simulador de vivo y en el inventario | M | 26, 10 |
| 26c | `engine: aportes dirigidos y movimientos entre sleeves` | `config/run.py` (aporte suelto o lista, la base comun de calendario, `sleeves` por aporte completado al cargar, `account.moves` y sus validaciones, `SleeveSpec.weight >= 0`), `domain/series.py` (`ScheduledMove`, `CashSchedule.moves`, `by_ref` con las patas), `engine/cash.py` (`split_cash` con los pesos del aporte y el resto al primero con peso positivo, las patas de cada movimiento), `venue/simulated.py` (los movimientos en la fase de caja, `sleeve_moves_skipped`); sus tests de 6.1 en `tests/test_config_engine_yaml.py` (con `test_section_4_5_run_example_loads` leyendo la lista), `tests/test_engine_clock_feed.py`, `tests/test_venue_simulated.py` y `tests/test_engine_portfolio.py` (D39) | M | 26b |
| 27 | `scripts: reproduccion contra el registro del exploratorio 1` | `scripts/motor/reproducir_exploratorio.py` (lee datos solo por el sello; el registro y los trades en solo lectura), `tests/test_motor_reproduccion.py` sobre una base sintetica y un registro de juguete; `scripts/motor` entra a `SCAN_DIRS` | M | 24 |
| **Tanda 6 (en serie)** | | | | |
| 28 | `engine: gemela a 1x de una variante apalancada` | `engine/twin.py`, `run_pair` en `engine/backtest.py`, marca `leverage_axis`, `tests/test_engine_twin.py` | M | 26 |
| 29 | `engine: velocidad medida` | `scripts/motor/bench.py`, `tests/test_engine_speed.py`, `test_parallel_runs_are_identical`; optimizaciones si la medicion no cumple 8.2. El mensaje del commit lleva la medicion | M | 28 |
| 30 | `docs: reproduccion del exploratorio 1` | Corrida del paso 27 en la maquina de Santi **[SANTI]**, `docs/research/REPRODUCCION_EXPLORATORIO_1.md`. Sin codigo | S | 27, 31 |
| 31 | `venue: specs desde la foto de exchangeInfo y tramos de margen` | Fotos en `config/venue/snapshots/` **[SANTI]**, tramos transcriptos desde el archivo de freqtrade **[SANTI]**, `instruments.yaml` y `assets.yaml` actualizados, `test_snapshot_matches_yaml` | S | 5 |
| 32 | `docs: CLAUDE.md, FASES.md y ROADMAP.md al cierre de la Fase 2` | Las propuestas aprobadas de `FASE_2_CORRECCIONES_DOCS.md` (invariante 3, invariante nueva, nombres), secciones 0, 2, 4, 5, 6 y 10 de `CLAUDE.md`, `docs/fases/README.md` | S | todo |

El paso 31 puede entrar en cualquier momento despues de la tanda 1 (toca
`config/venue/*.yaml`, que es del frente B), cuando Santi tenga las fotos;
solo lo necesita la segunda pasada del paso 30.

**Paso de arreglo 4d**, fuera de la tabla y sin correr la numeracion, como
el 4b y el 4c: `ledger: comision en base que se lleva toda la compra`. En
`ledger/book.py`, el rechazo con `LedgerError` de 4.2 (comision en base igual
o mayor que la cantidad de la posicion o de la tenencia, antes de aplicar) y
`test_base_commission_taking_the_whole_buy_is_rejected` en
`tests/test_ledger_book.py`. Tamaño S; va despues del 4c (los dos tocan los
tests del libro) y antes del 22, que es el primero que asienta fills del
venue simulado.

**Ningun paso usa un archivo que se crea despues**: los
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
| 5 | K, cartera | 25 → 26 → 26b → 26c | `src/sr_aurum/engine/{portfolio,build,validate,intents,risk,cash}.py`, `src/sr_aurum/config/{portfolio,loader,run}.py`, `src/sr_aurum/rules/_drawdown.py`, `src/sr_aurum/domain/series.py`, `src/sr_aurum/venue/simulated.py`, `tests/test_engine_portfolio.py`, `tests/test_engine_lookahead.py`, `tests/test_engine_validate.py`, `tests/test_engine_risk.py`, `tests/test_config_engine_yaml.py`, `tests/test_engine_clock_feed.py`, `tests/test_venue_simulated.py` |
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
- `engine/results.py` lo crea el frente J (tanda 3) y el paso 24 (tanda 4,
  en serie) le suma `to_contract_trades`, que lee `SimFillDetail` del
  frente H: tandas distintas.
- Los frentes H, I y J usan `tests/helpers_engine.py` (creado en el paso 13)
  **sin modificarlo**; lo que les falte va en `tests/helpers_venue.py` (H) o
  dentro de sus propios archivos de test (I, J). `run_checked` se agrega a
  `helpers_engine` en el paso 22, que es serie.
- **Lo que la cartera necesitaba tocar fuera de su frente ya esta hecho
  cuando llega**: `RebalanceSell`, `RebalanceBuy` y `rebalance_targets`
  estan en `intents.py` y `risk.py` desde los pasos 19 y 20, con su test
  (`test_rebalance_sell_and_buy_intents`); el `OrderManager` no tiene nada propio del
  rebalanceo (D34); `DecisionContext.deposits` esta desde el paso 21b; **el
  loop no tiene nada propio de la cartera** (el rebalanceo en dos velas es
  estado de la cartera y se decide en `decide`, D34); y la validacion de los
  pesos contra los topes esta en `validate_run` desde el 21b (la config de la
  cartera existe desde el paso 8). El frente K solo crea
  `portfolio.py`, registra los `kind` en `build.py` y suma sus casos a los
  archivos de test. Los pasos 26b y 26c tocan ademas archivos de tandas
  anteriores, ya cerradas, que el frente L no toca: el 26b, `config/` (la
  config de la compra por caida), `rules/_drawdown.py`, `intents.py`,
  `risk.py` y `validate.py` (D38); el 26c, `config/run.py`,
  `domain/series.py`, `engine/cash.py` y `venue/simulated.py` (D39). El
  frente L importa `config/run.py` sin modificarlo; un aporte suelto sigue
  cargando despues del 26c.
- **El guard de look-ahead de la cartera**: el paso 23 prueba una
  estrategia de señales e inventaria los catalogos que existen; la cartera,
  sus calendarios y sus politicas de tramo entran al guard y al inventario
  en el paso 25, que por eso tiene `tests/test_engine_lookahead.py` en su
  lista.
- **Los tests de complementos** estan partidos donde se pueden
  escribir: lo que hace el venue (llenar hasta el tope, vencer el resto) en
  el paso 17; lo que hace el `OrderManager` (emitir el complemento) en el
  paso 20; y el camino entero, con el precio medio, en el paso 22.
- El frente E no necesita datos reales salvo el recorte del paso 9, que corta
  Santi; los worktrees no tienen `data/`.
- **El paso 28 depende del 26, no del 26b** (Santi, 2026-10-14): la gemela no
  usa la compra por caida ni los movimientos entre sleeves, y
  `unlevered_twin` deja tal cual toda estrategia sin `leverage` (una cartera
  y, desde el 26b, una compra por caida). Sus archivos (`engine/twin.py`,
  `engine/backtest.py`, `tests/test_engine_twin.py`) no son de los frentes K
  ni L, asi que el PM lo puede lanzar en paralelo con 26b, 26c y 27; si no,
  queda primero en la tanda 6.

### 7.3 Contratos congelados entre frentes

Un frente programa contra lo que otro todavia no escribio solo a traves de
estos contratos, que este documento fija con nombres, campos, signos y
unidades (seccion 3). Si uno cambia a mitad de tanda es una duda de diseño:
se eleva.

| Contrato | Lo escribe | Lo usan | Que test cubre la union |
|---|---|---|---|
| `domain/types.py`, `domain/money.py`, `domain/account.py`, `domain/series.py` (con `MarketTape`) | Tanda 0 (codigo, no solo diseño) | Todos | Los de cada frente |
| Eventos del libro, `Book`, `BookSnapshot`, `Valuation`, `Ledger`, `Reconciler` (seccion 3; signos de `wallet_flow`, `realized_pnl`, `margin_delta`; cuotas; las cuatro cotas) | Frente A | Pasos 12 y 13, frente J, pasos 21b y 22 | `test_engine_translate.py` (paso 21b), `test_inverted_funding_sign_is_caught` (paso 22) |
| `InstrumentSpec`, `SpecBook`, `CostBook`, `margin.*`, `is_unsellable`, `flat_after_fill`, `validate_trailing` | Frente B | Paso 12, frentes H e I, paso 21b | Paso 22 (smoke) |
| `FrameCache.exact(tf)` | Frente C | Paso 13 | `test_base_bar_is_the_aggregate_of_its_minutes` |
| Modelos de `config` (`ExitSpec`, `SizingSpec`, `LadderSpec`, `PortfolioSpec`, `RunSpec`) | Frente D | Paso 13, frente I, pasos 21b y 22 | `test_smoke_strategy_runs_end_to_end` |
| `venue/base.py` (`OrderRequest`, `OrderList` con la regla de `linked_entries`, `AttachedProtection`, `ReplaceAck`, `VenueEvent`s, `Venue`, `would_trigger_immediately`) | Paso 12 (codigo) | Frentes H e I | **La transcripcion de proteccion**, en la tanda 3: `test_simulated_venue_emits_the_protection_transcript` (H) y `test_order_manager_consumes_the_protection_transcript` (I); y el paso 22 |
| `engine/records.py` (`OrderTag` con `complement`, `LevelReport`, `DecisionRecord` con `levels` y `risk_of_capital`, `FillNote`, `NavRow`, `LoopOutcome`, `REASONS`) | Paso 13 (codigo) | Frentes I y J, pasos 21b y 22 | `test_build_result_needs_only_the_loop_outcome` (J); paso 22 |
| `MarketFeed`, `MarketView`, `BarView`, `PreparedSignals`, `InstrumentData`, `helpers_engine` (con `FaultyVenue` y la transcripcion) | Paso 13 (codigo) | Frentes H, I y J | Paso 22 |
| `engine/intents.py` (`Intent` con `ComplementIntent`, `RebalanceSell` y `RebalanceBuy`; `ExitAction`, `OrderPlan`, `OrderManagerView`, `ExitState`) | Frente I, paso 19 | Paso 20 (mismo frente), pasos 21b y 22, frente K | Pasos 21b y 22 |
| `RunResult`, `RoundTrip`, `build_result` (seccion 3) | Frente J | Paso 22 | Paso 22, paso 24 |
| `Strategy`, `DecisionContext` (con `deposits`, `specs` y `closing`), `build.STRATEGY_KINDS`, `RebalanceSell` y `RebalanceBuy` en `risk.plan`, la regla de quien decide en cada tick (D6, paso 22) | Pasos 20, 21b y 22 | Frente K | `test_rebalance_sell_and_buy_intents` (paso 20), `test_strategy_decides_only_when_its_base_bar_closes` (paso 22), y los de la cartera (paso 25) |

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
- 26 antes de 26b, y 10 antes de 26b: la compra por caida usa los calendarios
  y la compra por monto de la cartera, y el indicador `drawdown_from_high`.
- 26b antes de 26c: los dos tocan `config/run.py` y
  `tests/test_engine_portfolio.py`, y la prueba de punta a punta de un
  movimiento alimenta una compra por caida.
- 26 antes de 28 (Santi): la gemela se construye sobre el motor con
  carteras y aportes cerrado; no espera al 26b ni al 26c (7.2).
- 9 antes de 23: el simulador de vivo con ventana de warmup solo tiene
  sentido con el warmup del PSAR ya corregido.
- 31 despues de la tanda 1 (comparte `config/venue/*.yaml` con el frente B)
  y antes de la segunda pasada del 30.

### 7.5 Gates

| Gate | Cuando | Sobre que |
|---|---|---|
| `ledger-auditor` y `design-reviewer` (lo decide el PM) | Sobre este documento, antes de aprobarlo | Lo que cada uno todavia no vio; `FASE_2_HISTORIAL.md` dice que cambio en cada pasada |
| `ledger-auditor` | Despues del paso 4 (frente A integrado) | El libro, los eventos, las invariantes, las cotas, la comparacion y el generador de property tests |
| `mutation-tester` | Despues del paso 4 | `ledger/` |
| `design-reviewer` | Despues del paso 13, antes de lanzar la tanda 3 | Que la interfaz del venue y los contratos de 7.3 quedaron en codigo como estan escritos aca |
| `ledger-auditor` | Despues del paso 18 (frente H integrado) | `domain/money.py`, `venue/instruments.py`, `margin.py`, `cost.py`, `simulated.py`: todo lo que calcula cantidades, precios y saldos |
| `mutation-tester` | Despues del paso 18 y del paso 20 | `venue/simulated.py` (recorrido, listas, trailing, liquidacion) y `engine/exits.py`, `engine/risk.py`, `engine/orders.py` |
| `ledger-auditor` | Despues del paso 22 | `engine/translate.py` y el loop: la traduccion, la valuacion antes de los aportes, la comparacion, el orden de los hechos con un solo `poll` por tick. Y `engine/risk.py`: el tamaño, el reparto por pesos de una escalera, su stop y la liquidacion de sus estados intermedios (D37) |
| `design-reviewer` | Despues del paso 24, antes de construir la cartera encima | Duplicacion entre backtest y vivo (que la decision no viva en el venue ni en `backtest.py`), catalogos (F4.13), interfaces definitivas de venue y libro (restriccion 3) |
| `mutation-tester` | Despues del paso 26c | `engine/portfolio.py`: calendarios, rebalanceo, tramos, `drop_band` y la compra por caida (D38); la regla de `min_fill` y `spot_buy_amount` en `engine/risk.py`; los movimientos entre sleeves en `venue/simulated.py` (D39) |
| `ledger-auditor` | Despues del paso 26c | Los movimientos entre sleeves: el `Withdrawal` que ahora se asienta en backtest, las cuotas de las dos patas y los bolsillos (D39) |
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
| **Look-ahead por la vista**: una salida nueva guarda una referencia a los arreglos precalculados y lee `t + 1` | `test_journal_is_truncation_invariant`, si la salida esta en una estrategia del test | El guard se parametriza **por cada entrada de los catalogos** (salidas, entradas, calendarios, politicas de tramo, referencias de la caida): un test de inventario falla si una clase registrada no aparece en el guard, como `test_every_rule_param_is_covered` |
| **Look-ahead por el orden dentro del instante o de la vela** (funding de una vela futura, fill a un precio que todavia no existe, tope de participacion con volumen posterior) | `test_funding_phase_rules`, `test_participation_window_only_looks_back`, truncamiento del diario | La tabla y las reglas de D7 son las unicas; el venue no tiene otras |
| **El venue simulado empieza a decidir** (por ejemplo, sube el stop al take profit por su cuenta) | `design-reviewer` despues del paso 24 | El venue solo empareja ordenes contra velas; toda logica de salida esta en `engine/exits.py`. Si aparece en el venue, en vivo no existe: tracking error garantizado. El trailing es la excepcion aparente y no lo es: es una orden nativa del exchange |
| **Las invariantes del libro son una tautologia** | `mutation-tester` sobre `ledger/`; el oraculo sobre la caja (`test_cash_oracle_from_events`) | D26: `flows` pura, I6 con contenido propio (el chequeo local de I6c), comparacion contra el venue en cada vela, oraculo calculado por el test |
| **La comparacion contra el venue verifica transporte, no calculo**: el libro copia lo que el venue informa, asi que un monto mal calculado por el venue coincide de los dos lados | `test_miscalculated_venue_money_is_caught`: la comparacion no salta, y saltan las otras dos | D26 (cambio b) y 8.3, punto 5: la comparacion atrapa la traduccion y los eventos perdidos o repetidos; el calculo y la atribucion entre sleeves se controlan con otras piezas. En la Fase 5 el otro lado es Binance y deja de ser el mismo codigo |
| **El descenso perezoso saltea un minuto que importaba** | `test_lazy_descent_equals_minute_by_minute` **H**, con funding dentro de la vela; `InstrumentData` rechaza una vela base que no es el agregado de sus minutos | El chequeo previo es un superconjunto por construccion (incluida la liquidacion de despues del funding de esa vela); cualquier orden nueva tiene que sumar su nivel al chequeo, y el property test lo exige |
| **La resolucion de 1 minuto cambia resultados respecto del exploratorio 1** y alguien lo lee como un error | Informe del paso 30 (clase R9) | Es lo esperado: la reproduccion usa `base_bar`; la segunda pasada informa la diferencia |
| **El oro largo se resuelve con vela diaria** y sus resultados se comparan con los de cripto resueltos en 1 minuto | `RunResult.resolution` por instrumento, en `declarations` | La corrida lo escribe (`base_bar`), no lo decide el dato que falta; declarado en cada resultado; el trailing no esta disponible ahi (D7) |
| **Un instrumento corre por vela base, o sin tope de participacion, porque le falto un dato** y nadie lee las declaraciones | `test_validate_run_rejects_before_the_first_tick` | No hay respaldo por ausencia de dato: lo que no esta nombrado en la corrida y no tiene su serie es error antes del primer tick |
| **Specs y tramos de margen de hoy aplicados al pasado** cambian resultados (paso de cantidad, minimos, `mmr`) | Informe de la segunda pasada del paso 30 | Declarado en cada resultado (DM2); las fechas conocidas entran como filas |
| **Paso de cantidad grueso con capital chico**: el perpetuo BTCUSDT tiene paso 0,001 BTC **[VERIFICAR]**, ~60 a 100 USDT por paso a precios de 2024; con 1.000 USDT una posicion se redondea hasta un 10% | Los resultados con specs reales y capital chico difieren mucho de los normalizados | No es un error: es lo que FM.7 quiere ver. El research reporta el capital de cada corrida y corre los dos (normalizado y real) |
| **El cambio en `FrameCache` mueve un bit de los frames de indicadores** y la reproduccion falla por algo que no es del motor | `test_exact_bars_match_float_frames_bitwise`, `test_read_candles_output_unchanged` | Los frames `float` se arman igual que hoy (D5) |
| **La tolerancia de 6.4 esconde un error** | El caso con `c = 0` es exacto | Tolerancia derivada de la corrida, no elegida. El desfase de una vela no entra en la tolerancia: se calcula aparte (6.4) |
| **La reproduccion contra el registro real no corre en CI** | Solo la corre Santi | La version sintetica corre en CI sobre todas las celdas; el script queda versionado para volver a correrlo |
| **Liquidacion aproximada** (formula sin verificar contra un caso real, tramos de hoy) | Comparacion con un caso real de Binance cuando exista la Fase 4 | Declarado (D8), conservador en la perdida |
| **`close_position`, el reemplazo de listas y los escalones atados no existen tal cual en Binance** | Fase 4, contra testnet | Declarado (D29); el adaptador los emula **sin decidir nada**: lo que no sale bien vuelve como un resultado con motivo, y la reaccion es del motor (D33). Si no pudiera emularlos, la interfaz cambia y este diseño se corrige: por eso se listan como hechos a verificar |
| **El adaptador de Binance termina decidiendo** que hacer con una posicion sin proteccion | `design-reviewer` en la Fase 4; `test_unprotected_exit_through_the_loop` ya ejercita la reaccion del motor | D33: la reaccion vive en `engine/orders.py` y la interfaz enumera los resultados. En backtest solo se dispara por una pata adjunta cruzada al llenar (D33, punto 6); las otras causas solo las prueban los tests con el venue envoltorio: no sacarlos |
| **El desfase de una vela del rebalanceo** se lee como un error contra el benchmark, o se tapa con una tolerancia ancha | Los dos tests de 6.4: coincide con la vela del desfase plana, y con la vela en movimiento la diferencia es la calculada | D34: el desfase es una decision de Santi, es igual en vivo, y su costo se escribe (`monto de la compra x retorno del activo comprado en esa vela`). Declarado en cada resultado de una cartera |
| **En vivo, una posicion queda hasta una vela base sin proteccion** cuando pierde su lista (D33): el motor reacciona en el tick siguiente, no en el mismo instante | `test_unprotected_exit_through_the_loop` fija cuando sale; en backtest solo por una pata adjunta cruzada al llenar (`test_ladder_initial_fill_past_its_stop_after_a_gap`) | Declarado (D33): es la consecuencia de que el tick tenga una sola pasada. Si en la Fase 6 pesa, se revisa con el segundo reloj de la seccion 9 |
| **Una escalera a medio llenar queda con el stop a menos de tres veces de la liquidacion** (2,09 a 2,79 en la tabla de D37), y ese estado se erosiona con el funding antes que la escalera llena | `test_ladder_intermediate_states_keep_liquidation_beyond_the_stop`, `test_ladder_a2_is_the_initial_order_alone` | Declarado (D37): es la consecuencia de medir el stop sobre la operacion completa. Se exige A2: una escalera con la liquidacion antes que el stop en algun estado intermedio no se construye |
| **En vivo Binance usa caja de un sleeve para una orden o un funding de otro** | En backtest no puede pasar (bolsillos, D35). En vivo lo veria I3 del libro | Se decide antes de la Fase 4 (seccion 12) |
| **La liquidacion por funding que agota el margen es mas dura que la de Binance** (pierde la ganancia sin realizar) | Contador `funding_liquidations` en cada resultado | Declarado y `[VERIFICAR]` (D8). Si el contador no es cero en una estrategia que importa, se mira antes de leer su resultado |
| **Una variante apalancada de larga duracion** se lee como si la regla de distancia siguiera valiendo | Contadores `stop_rule_eroded` y `liq_before_stop`; la gemela a 1x al lado | Declarado (D8, D27) |
| **`pydantic` convierte un `float` del YAML a `Decimal` con mas digitos** | `test_config_number_goes_through_repr` | Validador `before` propio (D16) |
| **La velocidad no cumple** | `test_engine_speed_budget`, `bench.py` | Seccion 8.2: primero perfilar; el orden del bloque F6 |
| **El maximo que se actualiza de una compra por caida se lee como un maximo historico** | Declarado en cada resultado (`rolling_days`) | D38: es el maximo de las ultimas N velas diarias (730 si la config no dice otra cosa; al arranque de la historia, de las que haya); con una caida que empezo antes de la ventana, el maximo baja y el escalon tambien |
| **Memoria con varios instrumentos de 1m** | El runner del exploratorio ya mide 1,7 GB de pico por instrumento al cargar | Una carga por instrumento; los frames `float` de 1m se liberan despues de resamplear (como hoy) y queda el OHLCV entero, 106 MB por instrumento y 5 años |
| **Integracion tardia de la tanda 3** (venue simulado, decision y resultados se juntan en el paso 22) | **La transcripcion de proteccion**, dentro de la tanda 3: un frente la emite y el otro la consume (seccion 6); y el paso 22 | Contratos de 7.3 en codigo antes de la tanda (pasos 12 y 13); si el PM no llega a revisar tres frentes con cuidado, lanza menos |
| **Una metrica difiere de `quantstats` y alguien "corrige" `backtest/metrics.py`** | Revision del paso 11 | D31: una diferencia se entiende primero; un error de formula se eleva a Santi, porque cambia la lectura del exploratorio 1 |

### 8.2 Velocidad (FM.10)

**Medido en la PC de Santi** (Windows 10, Python 3.13.7, numpy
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

Del motor semilla y las metricas (contenedor de 4 nucleos, velas sinteticas
de 1h): `run_backtest` con 597 trades tarda 1,10 s, del que el recorrido es
0,04 s y el resto pandas por trade; los indicadores vectorizados, 0,008 s
(reevaluados en cada vela sobre una ventana de 500, 66 s para 44.000); las
metricas de equity, 0,011 s; `cagr_at_target_dd`, 0,80 s.

El prototipo no tiene lo que el motor real agrega (dataclasses de eventos y
ordenes, `OrderManager`, registro de decisiones, despacho por catalogos,
`check_all` completo con sleeves): por eso el objetivo deja un orden de
magnitud de margen sobre lo medido. Lo que el prototipo no tiene y cuesta
poco: el chequeo local de I6c (medido aparte sobre 2.400 fills sinteticos:
1,1 ms con enteros en unidades de la precision, 15 ms con `Fraction`; se
implementa con enteros), las cuatro cotas del libro, los bolsillos del venue
y su comparacion con el libro en cada vela, A2 y el riesgo de cada entrada (unas pocas cuentas por evento o por
entrada). Lo que no esta en el camino de la corrida: la verificacion de que
la vela base es el agregado de sus minutos y la lectura de specs y costos
(una vez por carga), y el oraculo (solo en `run_checked`). Si el paso 29 mide
otra cosa, vale lo que mida.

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
(`RULES_SINGLETONS`, `EXIT_RULES`, `ENTRY_PLANS`, `FILL_MODELS`, `FUNDING_PRICINGS`...)
se llenan al importar y no se mutan despues; el contexto `decimal` es local
(`money_context()`); `FrameCache` y todo el estado de una corrida se pasan por
parametro. `test_parallel_runs_are_identical` lo verifica.

### 8.3 Que invariante de `CLAUDE.md` podria romper esta fase sin que los tests lo noten

1. **Invariante 1, look-ahead, por una pieza de catalogo que no esta en el
   guard.** El guard de truncamiento del diario solo ve lo que corre. Por eso
   el test de inventario del riesgo 1 de la tabla: toda clase registrada en un
   catalogo tiene que aparecer en una estrategia del guard.
2. **Invariante 1 por el sizing o por una salida que mira los minutos.** El
   tamaño se decide al cierre `T` con precios `<= T`; si alguien "mejora" el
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
5. **Invariante 3, tautologia.** Como el libro copia lo que el venue
   informa, si el venue simulado calcula mal un monto las dos cuentas
   coinciden y la comparacion no lo ve. Lo ven tres cosas que no usan el
   calculo del venue: las cuatro cotas del libro (4.2), que corren siempre;
   el oraculo de `run_checked`, que recalcula la caja desde cantidad y precio
   y, por su cuenta, la comision, el funding y el margen de apertura, sobre
   el diario de toda corrida de test; y las propiedades del venue. Lo que
   sigue sin detector automatico es un numero mal escrito en la config que
   el oraculo lee igual (una tasa en `costs.yaml`, un `mmr` en
   `instruments.yaml`): eso lo ven `test_cost_scenarios_carry_the_account_table`,
   `test_snapshot_matches_yaml` y el `ledger-auditor` despues del paso 18.
6. **Invariante 6, la composicion.** `engine/backtest.py`, `engine/twin.py`,
   `engine/cash.py` (el calendario de aportes), `validate.validate_data` y
   `results.to_contract_trades` son lo unico que solo existe en backtest. Si
   ahi se agrega logica (un filtro de entradas, un ajuste de tamaño, una
   validacion de la estrategia), el vivo no la tiene. Regla: `backtest.py`
   solo construye objetos y llama; `validate_run` y la construccion de
   estrategias (`build.py`) son compartidas con el armado de vivo;
   `validate_data` solo mira datos del simulador; `twin.py` solo transforma
   config; `cash.py` solo reparte montos y fechas. Un escaneo lo verifica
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
   (D33). El riesgo que queda es al reves: en backtest esa reaccion se
   dispara por una sola causa (D33, punto 6), asi que **la cobertura de las
   demas son los tests con el venue envoltorio**; si alguien los saca "porque
   nunca pasa", el vivo queda sin red.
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
| Como emula el adaptador lo que la interfaz promete y Binance no trae tal cual: la lista de proteccion en USD-M (cancelar la otra pata al llegar el fill), `close_position` en spot y en un limite, el reemplazo de una lista en dos llamadas, cancelar los escalones atados cuando la posicion queda plana por cualquier causa o la inicial vence sin llenar, partir un fill que cruza cero | **Fase 4** (D29). El venue simulado lo hace atomico. El adaptador traduce lo que diga Binance a los resultados de la interfaz (`ReplaceOutcome`, `VenueOrderUpdate` con motivo) y **no decide nada**: que hacer con una posicion que quedo sin proteccion ya esta en el motor (D33) |
| Simular fallas de Binance en backtest (un reemplazo que falla, una proteccion rechazada) | **No se hace.** El venue simulado es atomico; la reaccion del motor se prueba con un venue envoltorio en los tests (D33) |
| **Un segundo reloj del motor**: revisar las reacciones B y C cada minuto, igual en backtest y en vivo, en vez de al cierre de la vela base | **A evaluar** si el research muestra que la demora de hasta una vela base pesa (decision de Santi). Hoy B, C y el trinquete se manejan al cierre de la vela base (D18) |
| **Escalera a la baja con montos fijos** por orden, en vez de pesos que reparten la parte del capital de la operacion | Mas adelante, como otra opcion de la entrada (D37; decision de Santi) |
| **Sizing por riesgo** (F4.4 como esta escrito: la posicion calculada para que la distancia al stop sea un porcentaje fijo del capital, con el apalancamiento derivado de ahi, F4.8) | **Sale de esta fase** (Santi). Con stops de porcentaje fijo es equivalente a la forma unica (riesgo = parte puesta x stop), y el motor ya informa ese riesgo en cada resultado (DM4). **Vuelve como otra forma de tamaño en `risk.py` cuando entren stops de distancia variable** (por ATR u otro indicador; ver "Stops dinamicos", abajo) |
| **Un tope de riesgo por operacion validado al cargar** | No se pidio; no se agrega. El riesgo por operacion es un dato informado, no un limite (DM4) |
| **Reaccionar dentro del mismo tick** a un fill o a un rechazo (un segundo `poll` y una segunda ronda de decisiones), para comprar en la misma apertura en que se vende o para sacar a mercado en el mismo instante una posicion sin proteccion | **No se hace** (Santi). El tick tiene una sola pasada y todo lo que reacciona lo hace en el tick siguiente (D7, D33, D34) |
| **Como se evita en vivo que Binance use caja de un sleeve para otro** (el venue simulado lo impide con los bolsillos, D35) | **Se decide antes de la Fase 4** (seccion 12) |
| **Retiros programados** de la cuenta en el calendario de la corrida | **Fase 5**, si aparecen. FM.5 pide aportes; el `RunSpec` programa aportes y movimientos entre sleeves (D15, D39). El evento `Withdrawal` del libro existe, tiene test y en esta fase lo usa solo la pata de salida de un movimiento |
| **Persistir lo que guarda el `OrderManager`** (el `OrderTag` de cada orden, el estado de las salidas) **y el estado de cada estrategia** (la etapa y la ultima fecha de una cartera, la ultima fecha de una compra por caida), y reconstruirlo tras un reinicio | **Fase 5**, con el diario persistente. En esta fase vive en memoria; en vivo, hasta entonces, un reinicio puede repetir una compra por caida en el mismo intervalo (5.6) |
| **A que sleeve va un deposito que no estaba programado** (en vivo, la plata que Santi manda a la cuenta) | **Fase 6.** En backtest todo deposito sale del calendario, que trae sus partes (D15) |
| Diario en SQLite, DDL, migraciones, foto materializada, escrituras atomicas (restriccion 4 del bloque F3) | **Fase 5.** El diario en memoria tiene la forma que la Fase 5 persiste (4.1), con alta atomica en la interfaz |
| Conciliacion contra Binance con tolerancia por activo, ordenes abiertas y operaciones (F3.8), halt (F3.9), recuperacion desde diario mas exchange (F3.10) | **Fase 5.** El enganche ya esta en el loop (`Reconciler`, D26) y el reinicio en memoria (5.6) es la base |
| Politica de ajustes en vivo: cada `Adjustment` con su hallazgo de conciliacion, suma de valores absolutos contra la tolerancia, halt; **y el asiento de un ajuste admitido** (que mueve y contra que cuenta) | **Fase 5.** En backtest estan prohibidos (D26, cambio e) y el asiento no esta escrito en este diseño |
| **Vender o retirar una tenencia de la cuenta** (el BNB de las comisiones) | **Fase 6**, con quien repone el BNB. El libro los rechaza hoy; son asientos que se suman, sin tocar los que existen (D11) |
| Tolerancia de las verificaciones exactas del libro contra lo que informa Binance (el `realizedPnl` de un fill contra el nocional de entrada, I6b) | **Fase 5.** Contra el venue simulado son exactas; como redondea Binance se ve con fills reales |
| Representacion persistida del dinero (texto o entero) | **Fase 5** (DM1 ya esta cerrada) |
| `WallClock`, `LiveFeed`, runner, Telegram, healthcheck, kill switch, tracking error contra el vivo | **Fase 6** |
| **Quien repone el BNB en vivo** (comprarlo, cuando, con plata de que sleeve) | **Fase 6.** El libro ya sabe asentar la tenencia y la comision en BNB (D11) |
| **Que stablecoin conviene** (USDT, USDC, FDUSD) | **Fase 3**, research: pesan el spread y la liquidez de cada par. El motor trae la excepcion de costos por par y una moneda de cuenta por corrida (D13) |
| Sweep, walk-forward, Deflated Sharpe, registro auditable del holdout (F6.3), validacion cruzada, pre-registro del exploratorio 2, test con precios inventados, eleccion final de la definicion de regimen, la grilla de porcentajes de stop, exigir la gemela a 1x para aceptar una variante apalancada | **Fase 3.** El motor da los resultados partidos (FM.8) y la gemela (D27); que se hace con ellos es research |
| `cagr_at_target_dd` corriendo el motor a distintas exposiciones (en vez de reescalar los trades) | **Fase 3**, si el research lo necesita: cuesta una corrida por punto de la busqueda |
| Rendimiento de la caja (reserva en letras, DTB3) | **Fase 3**, como sensibilidad sobre el resultado (propuesta 2, seccion 9). La caja rinde 0% en el motor; un evento de interes no esta en F3.2 y entraria como tipo nuevo si hiciera falta |
| **Agregar margen a una posicion abierta** (idea de Santi: apalancar y, si el precio cae antes de subir, sumar margen en vez de que la corte el stop) | **Sin diseñar.** Hoy no se modela agregar ni quitar margen a una posicion abierta. La interfaz del venue **no deja el metodo** (un metodo sin quien lo llame no se puede probar, y `SimulatedVenue` tiene que implementar la interfaz entera); cuando se diseñe, es sumar un metodo al venue y un tipo de evento al libro. Lo que este diseño si deja listo es lo que lo haria caro despues: el libro lleva el margen por variaciones (`margin_delta`) y el venue recalcula la liquidacion cuando el margen cambia (ya lo hace con el funding) |
| Mover plata entre billeteras durante la corrida | No planeado. Cada sleeve reparte sus aportes entre sus billeteras (D10, D15). El evento `Transfer` del libro existe y tiene test (F3.2 lo pide); **el venue no tiene el comando**: ninguna pieza del motor lo dispararia, y un metodo sin quien lo llame no se puede probar. Es el mismo criterio que con agregar margen |
| **Registrar en vivo un movimiento entre sleeves** (Binance no ve sleeves: es solo del libro) | **Fase 5**, con el diario persistente. En backtest lo ejecuta el venue simulado como una transferencia entre subcuentas (D39) |
| Trailing sobre instrumentos que se resuelven por vela base (la serie diaria larga del oro) | No se ofrece (D7; decidido por Santi) |
| Depositos o retiros de un activo que opera una estrategia | **Fase 5**, si aparece. El libro los rechaza (4.2) |
| Stops dinamicos (por ATR u otro indicador) | Cuando el research lo pida, con `money.from_indicator` (8.3, punto 4). Con ellos vuelve el sizing por riesgo (DM4) |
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
3. **Un stop movido** (B, C, trinquete) es reemplazar la lista entera
   (`replace_order_list`) con identificadores nuevos (los de la decision que
   lo mueve, D17). Reusar el identificador lo hace rechazar como duplicado;
   cancelar y colocar por separado deja, en vivo, una ventana sin proteccion
   que el simulado no muestra. **El nivel se da por movido solo cuando el
   venue contesta
   `REPLACED`**: actualizar `ExitState` al decidir, y no al confirmar, hace
   que el motor crea que el stop esta donde no esta (D33); en backtest no se
   nota, porque el venue simulado siempre confirma.
4. **`Decimal` contra `numpy.int64`.** Los precios del venue son `int64` de
   numpy; compararlos o mezclarlos con `Decimal` depende de como numpy
   implementa la conversion, y un producto de dos `int64` desborda callado
   (1e13 x 1e8). Toda frontera `ExactBars` → aritmetica pasa por los accesores
   de `ExactBars` (`ohlc`, `volume_sum`), que devuelven `int` de Python, y
   toda frontera a dinero por `money.from_scaled`, que ademas rechaza lo que
   no sea `int`. El camino inverso, de un nivel `Decimal` al entero con el
   que se compara contra la vela, es `money.to_scaled`: `int(nivel * 10**8)`
   trunca callado, y el escaneo prohibe `int(` fuera de `money.py` y
   `series.py`.
5. **El calendario trimestral** se evalua con la etiqueta de la vela que
   cierra (la vela del 1 de enero cierra el 2 a las 00:00): es la convencion de
   `rebalanced_portfolio` ("primera fila de cada trimestre"). Usar la hora de
   cierre corre el rebalanceo un dia.
6. **Polvo en spot.** La cantidad de la posicion es el saldo neto del activo;
   despues de vender "todo", lo que queda no es una posicion abierta para la
   estrategia (puede volver a entrar: `OrderManager.is_flat` lee
   `PositionView.is_open`, que fijo el `CLOSE`), pero sigue en el libro con su costo base y en el equity, y la
   proxima compra **se suma** a el. Tratarlo como posicion abierta bloquea
   todas las entradas siguientes; borrarlo rompe I1 e I4; no fundirlo lo
   acumula viaje a viaje.
7. **El contexto `decimal` en procesos hijos.** Cada corrida abre su
    `money_context()`; un `ProcessPoolExecutor` con `fork` hereda el contexto
    del padre y con `spawn` no. No depender de ninguno: `engine.backtest.run`
    lo abre siempre.
8. **Indices de pandas en los resultados.** El valor cuota va indexado por la
    **etiqueta** de la `NavRow` (la apertura de la vela base mas chica de la
    corrida), con el valor al cierre, como `equity_curve`; indexarlo por la
    hora de cierre desplaza todas las metricas por dia una vela.
9. **Specs por fecha:** la spec de una orden es la vigente en el instante del
    **fill**, no de la decision. Cerca de un cambio de nocional minimo las dos
    pueden diferir; el riesgo valida con la de la decision y el venue con la del
    fill: si difieren, rechaza el venue, y queda en el registro.
10. **`quote_qty` se calcula una vez, en el venue**, con su direccion (compra
    hacia arriba, venta hacia abajo, en spot y en USD-M). Volver a multiplicar
    cantidad por precio en el libro, en el traductor o en los resultados
    **para mover un saldo o un costo** da el mismo numero con specs reales y
    otro con specs neutrales: los tests con specs reales no lo ven. El libro
    si multiplica cantidad por precio en la cota b de 4.2, pero **solo para
    acotar** lo que informo el venue: el saldo se mueve con `quote_qty`.
11. **La hora de un fill en reposo** con resolucion de 1 minuto es el
    **cierre** de su minuto (no su etiqueta, y no el cierre de la vela base).
    De esa hora depende que funding se cobra. El `exit_time` del round trip,
    en cambio, es la etiqueta de la **vela base**: es lo que se compara con el
    motor semilla.
12. **La regla 4 de D7** (lo que entra dentro del recorrido no sale con
    ganancia en la misma vela) es por **vela de resolucion**, no por vela base,
    y no aplica a la entrada a mercado de la apertura. Aplicarla por vela base
    cambia resultados sin que ningun caso chico lo muestre.
13. **El punto de apertura de un trailing activo:** primero se mira si la
    apertura salto el nivel calculado con el extremo **anterior** (llena en la
    apertura), y solo si no, la apertura actualiza el extremo. Al reves, una
    apertura con salto hacia arriba y despues hacia abajo se evalua mal.
14. **`Inexact` esta atrapado:** una division o un `quantize` directo en el
    contexto de la corrida levanta. Toda division de dinero es
    `money.ratio`, y todo redondeo `money.quantize` o `money.split`, que
    trabajan en su contexto anidado. La tentacion es sacar el trap "porque
    molesta".
15. **El dueño de una moneda** (D9) lo fija el primer fill y lo conserva
    mientras quede cantidad, polvo incluido. Liberarlo al cerrar el viaje deja
    que otra estrategia herede el polvo y su costo.
16. **`entry: "single"` se queda como texto** en la `StrategySpec`. El motor
    semilla, que no se toca, compara `spec.entry != "single"`: normalizarlo a
    un objeto hace que rechace todas las estrategias, y lo ve recien
    `test_existing_yamls_resolve_unchanged` si afirma el tipo.
17. **El chequeo local de I6c es aritmetica exacta**: enteros en unidades de
    la precision (o `Fraction`), con las desigualdades multiplicadas en cruz.
    Dividir para sacar el costo unitario en `Decimal` levanta `Inexact` o,
    con un contexto que lo tolere, mete un redondeo que el chequeo existe
    para no tener.
18. **El escalon de una compra por caida sale de `prepare`** (D38).
    `decide` lo lee por la vista y no recalcula la caida con el cierre
    exacto en `Decimal`: en el borde de un escalon las dos cuentas pueden dar
    escalones distintos, y la que vale es la de `drawdown_below`
    (`drawdown_reached`). Y la semana del calendario es la semana ISO de la
    **etiqueta** de la vela (punto 5), no de la hora de cierre.
19. **Las dos patas de un movimiento entre sleeves van juntas** (D39): el
    venue emite las dos o ninguna, y el loop las asienta en una sola alta.
    Las cuotas de las dos salen del valor cuota del paso 6 de 5.2, no del que
    deja la primera pata: con el de despues, las cuotas dependen del orden
    de las patas.

---

## 11. Hechos externos a verificar en la implementacion

| Hecho | Donde importa | Como se verifica |
|---|---|---|
| Pasos de cantidad, ticks y nocionales minimos vigentes de BTCUSDT, ETHUSDT, SOLUSDT, XRPUSDT, DOGEUSDT, PAXGUSDT (spot y USD-M) | DM2, `instruments.yaml` | Foto de `exchangeInfo` (paso 31) **[SANTI]** |
| Fecha exacta y valor previo del cambio del nocional minimo del perpetuo BTCUSDT (5 → 100 USDT, noviembre de 2023) | DM2 | Anuncio de Binance **[SANTI]** |
| Todos los tramos de margen de mantenimiento de los cinco perpetuos (el primero ya esta en D8) | D8, `instruments.yaml` | Transcripcion desde el archivo de freqtrade, con fuente y fecha (paso 31) **[SANTI]** |
| La formula de liquidacion de USD-M en aislado one-way | D8 | Documentacion de Binance; caso real en la Fase 4 |
| Que el funding pagado en aislado se descuenta del margen aislado, y que el cobrado va al saldo | D8 | Documentacion; caso real en la Fase 4 |
| **Que hace Binance cuando el funding agota el margen aislado**: si toma el excedente del saldo disponible, y si liquida una posicion que tiene ganancia sin realizar | D8 | Documentacion; caso real en la Fase 4. Lo unico visto (ayuda de Binance, dato que trajo Santi; este diseño se hizo sin red): si no hay margen suficiente para cubrir el funding "puede resultar en una liquidacion", y el margen que cuenta para liquidar incluye el PnL no realizado |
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
| Que el volumen diario en 1e-8 no pase de `int64` en ninguna serie (DOGE) | D5 | El chequeo de `exact(tf)` sobre la base de Santi |
| Paso de `callbackRate` en USD-M (se asume 0,1%) y limites del filtro `TRAILING_DELTA` de cada par spot | D18, DM2 | Documentacion; foto de `exchangeInfo` (paso 31) |
| Que tipos de pata admite un OCO de spot (stop mas limite; stop mas trailing), y el codigo de rechazo de spot para un stop que dispararia al instante (en USD-M es `-2021`) | D29 | Documentacion; testnet en la Fase 4 |
| `closePosition` en `STOP_MARKET` de USD-M, y si se puede colocar sin posicion abierta | D29 | Documentacion; testnet en la Fase 4 |
| Nombres y convenciones de las funciones de `quantstats` que se comparan (dias por año, definicion de CAGR) | D31 | Al escribir `generate.py` (paso 11) |
| Ticks de SOLUSDT, XRPUSDT y DOGEUSDT en USD-M (fijan cuanto pasa del 30% la perdida realizada de un stop escrito de 30%) | D8 (30% escrito, 31% tolerado) | Foto de `exchangeInfo` (paso 31) |
| Si Binance informa si un trailing ya se activo (`trailing_active` de `OrderState`) | D18, `venue/base.py` | Documentacion; testnet en la Fase 4 |
| Como deriva el adaptador el `margin_delta` de un fill de USD-M (Binance no lo trae por fill) | D26, `VenueFill` | Documentacion; testnet en la Fase 4 |
| Si un limite que llena por salto en la apertura se cobra como maker o como taker (el simulador lo cobra taker) | D37, `reserved` | Documentacion; un fill real en la Fase 4 |
| Si una liquidacion en USD-M cancela las ordenes abiertas del simbolo (los escalones de una escalera) | D29 (`linked_entries`) | Documentacion; testnet en la Fase 4 |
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
  `EC83C1DE…9D9E1A`). El primer tramo de cada perpetuo, el unico que alcanza
  una cuenta de 1.000 a 3.000 USDT, esta en la tabla de D8 y en el ejemplo de
  `instruments.yaml` de 4.4. Es la tabla de hoy: no dice como eran los tramos
  en el pasado. El repo es GPL, asi que el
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

## 12. Lo que queda para Santi

Las correcciones a `FASES.md`, `CLAUDE.md` y `ROADMAP.md` que este diseño
asume, con su texto y su estado, estan en
`docs/fases/FASE_2_CORRECCIONES_DOCS.md`. Se aplican en el paso 32, solo las
aprobadas.

| # | Que | Opciones | Se asume | Recomendacion | Donde |
|---|---|---|---|---|---|
| A1 | **Aprobar los textos "a aprobar"** de `FASE_2_CORRECCIONES_DOCS.md`: la invariante 3; F4.4 y F4.8 (el tamaño de una sola forma, el riesgo informado, 30% escrito y 31% tolerado); el criterio de la cartera 50/50 con el desfase; la escalera; las unidades; el rebalanceo; el tick de una sola pasada; quien decide en cada tick (F4.2); carteras solo en spot y la compra escalonada por caida (FM.4); aportes y movimientos entre sleeves, sin retiros de la cuenta (FM.5). Las filas 22 y 23 piden el texto nuevo que trae `FASE_2_HISTORIAL.md`, seccion 3.6 | — | Los textos como estan | — | `FASE_2_CORRECCIONES_DOCS.md` |
| A2 | `[SANTI]` **Dos sleeves en una billetera, en vivo.** Binance no separa la caja por sleeve: lo que el simulador rechaza por el bolsillo, Binance lo acepta, y el libro corta por I3. Santi decidio resolverlo antes de la Fase 4; hoy solo se declara y se cuenta (`pocket_rejections`, D35) | (a) La entrada de USD-M como LIMIT IOC con precio tope `cierre x (1 + colchon)`: el margen queda acotado al mandar y backtest y vivo hacen lo mismo. (b) Prohibir dos sleeves en una billetera de USD-M hasta la Fase 5. (c) Subcuentas de Binance, una por sleeve | Nada en esta fase | (a): no pierde la flexibilidad de los sleeves y no necesita otra cuenta; queda por ver en la Fase 4 el slippage contra el tope | D35, D19 |
| Tarea 1 | Bajar las fotos de `exchangeInfo` (spot y USD-M) | — | Paso 31 | | DM2 |
| Tarea 2 | Transcribir los tramos de margen de los cinco perpetuos desde el archivo de freqtrade, con fuente y fecha | — | Paso 31; el primer tramo ya esta en D8 | | DM2 |
| Tarea 3 | Cortar del store el recorte del peor caso del PSAR lento | Con el procedimiento de la Fase 1 | Paso 9 | | D30 |
| Tarea 4 | Autorizar la instalacion de `quantstats` en un entorno aparte y descartable | — | Paso 11 | | D31 |
| Tarea 5 | Correr la reproduccion contra el registro real | — | Paso 30 | | 6.3 |
| Tarea 6 | Confirmar la fecha y el valor previo del cambio de nocional minimo del perpetuo BTCUSDT | — | Paso 31 | | DM2 |

---

## 13. Trazabilidad

### 13.1 Requisitos de `FASES.md`

"Correccion N" es la fila N de la seccion 1 de
`FASE_2_CORRECCIONES_DOCS.md`. Donde quedo cada hallazgo de los gates y cada
decision de Santi esta en `FASE_2_HISTORIAL.md`.

| Req. | Seccion del diseño | Paso | Tests principales |
|---|---|---|---|
| FM.1 | `engine/exits.py` (3), D18, D28, 4.5 | 19 | `test_exit_catalog_cases`, `test_exit_catalog_is_polymorphic`, `test_trailing_cases` |
| FM.2 | DM4, D8, D27, D28, `venue/margin.py` | 5, 18, 19, 20, 28 | `test_liquidation_price_cases`, `test_stop_rule_cap_and_exact_formula`, `test_margin_pct_to_price`, `test_units_example_of_santi`, `test_liquidation_loses_isolated_margin`, `test_unlevered_twin_keeps_the_price_levels` |
| FM.3 | D9, D4.4, `RiskManager` | 20, 22 | `test_strategies_ordering_is_deterministic`, `test_crypto_block_cap`, `test_one_owner_per_coin_and_wallet` |
| FM.4 (correcciones 21: solo spot, decidido por Santi; y 23: compra escalonada por caida) | DM3, D34, D38, `engine/portfolio.py`, `risk.rebalance_targets`, 4.5, 5.3 | 8, 10, 20, 25, 26b | `test_portfolio_market_is_spot_only`, `test_drawdown_buy_spec_is_validated`, `test_drawdown_buy_buys_the_step_amount_on_schedule`, `test_drawdown_buy_skips_when_the_sleeve_cash_is_short`, `test_min_fill_skips_the_whole_buy`, `test_drop_band_cases`, `test_rebalance_sell_and_buy_intents`, `test_fixed_50_50_matches_rebalanced_portfolio`, `test_rebalance_lag_costs_exactly_the_idle_cash`, `test_rebalance_sells_first_then_buys_on_the_next_bar`, `test_rebalance_buy_retry_is_one_per_bar_up_to_the_cap` |
| FM.5 (correccion 22: aportes y movimientos entre sleeves, sin retiros de la cuenta) | D15, D39, `CashSchedule`, `engine/cash.py`, 5.4 | 2, 13, 14, 22, 26, 26c | `test_unit_value_ignores_contributions`, `test_deposit_is_valued_before_it_is_applied`, `test_cash_schedule_lands_on_base_bar_closes`, `test_units_live_in_the_journal`, `test_directed_contribution_goes_to_its_sleeve`, `test_sleeve_move_moves_the_pockets_or_nothing`, `test_sleeve_move_through_the_loop` |
| FM.6 | D24 (`venue.no_funding`), `MarketTape.funding`, D11, validadores de spot | 8, 14, 21b | `test_spot_rejects_short_and_leverage`, `test_spot_never_pays_funding`, `test_synthetic_perp_requires_declared_no_funding` |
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
| F3.8 (el enganche; la tolerancia es de la Fase 5) | D26 (cambio b), D35, `ledger/reconcile.py`, `TradingLoop`, `PocketReconciler` | 4, 22 | `test_pocket_mismatch_stops_the_run_in_that_bar`, `test_exact_reconciler_reports_every_divergence`, `test_inverted_funding_sign_is_caught` |
| F3.11 | `Fill` + `Commission` | 3 | `test_fiscal_fields_present_on_every_fill` |
| F3.12 | Generador de 6.1 (`helpers_ledger`) | 4 | `test_invariants_hold_after_every_event`, `test_replay_equals_incremental` |
| F4.1 | `engine/loop.py` (correccion 5) | 22 | `test_loop_has_no_mode_branches` |
| F4.2 (correccion 20: decide al cierre de su vela base) | D6, `MarketView`, D30 | 13, 22, 23 | `test_strategy_decides_only_when_its_base_bar_closes`, `test_journal_is_truncation_invariant`, `test_incremental_feed_matches_batch` |
| F4.3 | `OPEN_FILL`, D7 | 14, 22 | `test_market_order_fills_at_next_open`, `test_tick_is_a_single_pass` |
| F4.4 (**correccion 1a**: una sola forma de escribir el tamaño; el riesgo por operacion, informado; el sizing por riesgo, fuera de esta fase) | DM4, `FixedFraction`, `SizeDecision.risk_of_capital`, `RunResult.risk_per_trade`, `RoundTrip.risk_of_capital`, seccion 9 | 8, 20, 21 | `test_fixed_fraction_sizes_from_the_strategy_capital`, `test_risk_per_trade_is_reported`, `test_sizer_reserves_the_entry_commission`, `test_sizing_has_a_single_form` |
| F4.5 | D37, D33 punto 6, `LadderEntry`, `linked_entries` | 15, 19, 20, 22 | `test_ladder_table_of_santi`, `test_entry_plan_gives_the_adverse_leg_and_its_distance`, `test_ladder_stop_must_be_beyond_the_last_rung`, `test_ladder_reserves_the_whole_ladder_and_carries_its_stop`, `test_ladder_intermediate_states_keep_liquidation_beyond_the_stop`, `test_ladder_a2_is_the_initial_order_alone`, `test_entry_filled_inside_the_bar_cannot_take_profit_in_it`, `test_linked_entries_cancelled_on_any_flat_and_on_zero_fill_entry`, `test_ladder_initial_fill_past_its_stop_after_a_gap` |
| F4.6 | `ExposureCap` | 20 | `test_crypto_block_cap` |
| F4.7 | D7 (cuatro puntos, resolucion), D29 (listas), proteccion adjunta (correccion 11) | 15 | `test_stop_wins_tie_with_take_profit`, `test_bar_path_is_adverse_first`, `test_attached_protection_covers_the_entry_candle`, `test_order_list_cancels_the_other_leg` |
| F4.8 (**correccion 1**: el apalancamiento lo escribe la estrategia; se conserva la regla de distancia) | DM4, D8, D27, D29, `margin.check_stop` | 5, 20, 21b, 22, 28 | `test_liquidation_distance_blocks_entry`, `test_stop_rule_cap_and_exact_formula`, `test_stop_at_exactly_30_is_not_skipped`, `test_validate_run_rejects_before_the_first_tick`, `test_loop_sets_leverage_once_before_the_first_tick`, `test_risk_per_trade_is_reported` (el riesgo no cambia con el apalancamiento) |
| F4.9 | `SimulatedVenue` con `CostBook` y funding en su timestamp | 14 | `test_funding_phase_rules` |
| F4.10 | D4.1 | 15 | `test_optimistic_and_pessimistic_differ`, `test_pessimistic_limit_needs_penetration` |
| F4.11 | D4.2, `OrderManager` (correccion 9) | 17, 20, 22 | `test_market_order_fills_up_to_the_cap_and_the_rest_expires`, `test_order_manager_emits_complements`, `test_partial_fill_and_complement_change_average_price`, `test_exit_complements_until_flat`, `test_participation_window_only_looks_back` |
| F4.12 | Valor cuota por vela, `book.mark` | 21, 22 | `test_metrics_reuse_backtest_metrics`, `test_metrics_match_quantstats_reference` |
| F4.13 | Catalogos de `axes`, `exits` (`EXIT_RULES`), `portfolio` (`CALENDARS`, `FIRING_POLICIES`, `DROP_REFERENCES`), `FILL_MODELS`, `FUNDING_PRICINGS`, `STRATEGY_KINDS` | 15, 19, 20, 21b, 25, 26b | `test_exit_catalog_is_polymorphic`, `test_every_catalog_entry_is_in_the_lookahead_guard`, `test_schema_literals_match_catalogs` |
| Restriccion FM 1 (las del bloque F4) | `engine/loop.py`, `engine/backtest.py`, `engine/validate.py`, `engine/build.py` | 21b, 22 | `test_loop_has_no_mode_branches`, `test_composition_only_builds`, `design-reviewer` |
| Restriccion FM 2 (ningun `float` en dinero) | DM1, `FloatOperation`, `Inexact` | 1 | `test_float_raises_inside_money_context`, `test_no_float_in_money_paths`, `test_float_equality_leaves_a_flag_that_fails_the_run` |
| Restriccion FM 3 (interfaces definitivas) | `venue/base.py` (D29, D33), `ledger/journal.py`, `Ledger`, `Reconciler` | 3, 4, 12 | `design-reviewer`; `test_venue_implements_the_whole_interface`, `test_interface_carries_no_simulator_vocabulary`, `test_unprotected_exit_through_the_loop` |
| Restriccion FM 4 (`simple.py`, `position.py`, `metrics.py` no se borran) | 3, "Codigo existente que se toca" | — | Los tests existentes siguen sin cambios, salvo una linea de `tests/test_backtest.py` (6.5) |
| Criterio: reproduce el exploratorio 1 | 6.3 (correccion 3), `resolution: {default: base_bar}` | 24, 27, 30 | `test_engine_reproduces_seed_trades`, informe del paso 30 |
| Criterio: invariante despues de cada evento | F3.4 | 4, 22 | El chequeo comun (`run_checked`) |
| Criterio: fill optimista y pesimista | D4.1 | 15 | `test_optimistic_and_pessimistic_differ` |
| Criterio: 50/50 = `rebalanced_portfolio` (**correccion 16a**: con el desfase declarado de una vela) | 6.4, D34 | 25 | `test_fixed_50_50_matches_rebalanced_portfolio`, `test_rebalance_lag_costs_exactly_the_idle_cash` |
| Criterio: guard de look-ahead | D6, 6.1 | 23, 25, 26b | `test_journal_is_truncation_invariant`, `test_every_catalog_entry_is_in_the_lookahead_guard` |
| Criterio: tiempo de corrida | 8.2 | 29 | `test_engine_speed_budget` |
| Criterio del bloque F4: mismo arbol en backtest y simulador de vivo | D6, D30 | 23, 25, 26b | `test_incremental_feed_matches_batch`, `test_short_warmup_is_caught_by_the_live_window` |
| Criterio del bloque F4: smoke de punta a punta | — | 22 | `test_smoke_strategy_runs_end_to_end` |
| Deuda de `CLAUDE.md` seccion 5: warmup del PSAR lento | D30, `rules/_psar.py` | 9 | `test_psar_warmup_is_sufficient_by_acceleration`, `test_psar_unmeasured_acceleration_is_rejected` |
| Referencia externa de las metricas (`REPOS_EXTERNOS.md`) | D31 | 11, 21 | `test_metrics_match_quantstats_reference` |

Invariantes de `CLAUDE.md` que este diseño obligaria a violar: **ninguna**. La
invariante 3 se propone reescribir para que diga lo que ya exigia, con
aportes y cargos de liquidacion, y lo que el rediseño le suma (el saldo
coincide con el del exchange; cero ajustes en backtest; los ajustes acotados
en vivo); se suma una invariante nueva (D9); y a la invariante 6 se le propone
una frase (un venue no decide).
