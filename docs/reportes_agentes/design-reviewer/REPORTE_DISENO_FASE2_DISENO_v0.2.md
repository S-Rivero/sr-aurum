# REPORTE design-reviewer: Fase 2, diseño del motor de backtest (v0.2, segunda pasada)

_Corrido el 2026-10-13 en la nube sobre d1cdedc, antes de construir. Transcripto textual por el PM._

_Corrido el 2026-10-13 sobre el diseño en revisión, sin aprobar y antes de construir._

Objeto: `/home/user/sr-aurum/docs/fases/FASE_2_DISENO.md`, rama `fase_2-motor`, contenido del commit `d1cdedc` (HEAD `b591122`, que no toca el diseño). Son 7.122 líneas y unas 88.000 palabras; lo leí entero. Las líneas citadas son de ese archivo. No modifiqué nada, no usé red y no corrí la suite: no hay código del motor y ninguna propuesta está probada.

## Veredicto

**Sin REDISEÑO. Desde la estructura, todavía no se puede aprobar para construir. Faltan dos bloqueantes de texto, B3 y B4, que son baratos (horas, no una ronda).**

- La arquitectura de fondo sigue bien:
  - el tick de una sola pasada simplifica de verdad;
  - el grafo interno de `engine` es acíclico;
  - el venue simulado no decide nada que el vivo no tenga, salvo B3;
  - la composición compartida (`build.py`, `validate.py`) está bien ubicada.
- **B3** hay que tenerlo escrito antes del paso 12, porque define la semántica de `linked_entries` en `venue/base.py`.
- **B4** hay que tenerlo antes del paso 13 (`Tick`), y como tarde antes del 21b (`DecisionContext`, `Strategy.decide`).
- Los contratos C18 a C27 no impiden aprobar, pero tienen que estar cerrados antes del paso que figura en cada uno. Casi todos caen antes de lanzar la tanda 3; C25 cae antes del paso 4, en la tanda 1.
- Los V15 a V25 se pueden hacer durante la construcción, en el paso indicado.
- **Recomendación de proceso:** hacer B3, B4, los C y la compresión del punto 6 en una sola pasada. Después, el gate mira solo ese diff, no otra lectura de 7.000 líneas.

## REDISEÑO

Ninguno.

## BLOQUEANTE (impide aprobar)

### B3. "Cancelar los escalones cuando la posición queda plana": tres reglas, ninguna completa, y una sin canal

**Dónde está escrita hoy, y qué dice cada lugar:**
- **Venue, al llenar una pata de la lista:** D29, líneas 1936-1945 (`linked_entries`); `OrderList`, 3004-3005; `SimulatedVenue`, 3285-3286.
- **Motor, en el mismo envío que la venta por señal:** D37, 2430-2431.
- **`OrderManager`, después del fill, "al quedar plana por una salida a mercado":** `engine/orders.py`, 4027-4030.

**Por qué bloquea:**
- **Es la misma regla de decisión escrita dos o tres veces, y ya difieren.**
  - La regla del `OrderManager` no tiene canal: `due()` devuelve `list[Intent]`, y la unión `Intent` (3802) no tiene ninguna intención de cancelar.
  - D37 y `orders.py` se contradicen en quién cancela y cuándo.
- **Ninguna de las tres cubre la liquidación.** Dos caminos legítimos del simulador la producen:
  - la apertura que salta la liquidación con escalones en reposo (regla 1 de D7, 761-769);
  - la liquidación por funding que agota el margen y la caja (D8, 1008-1011).
- **Qué pasa entonces:** los escalones quedan vivos, uno llena sobre una posición plana, y se dispara D33 caso 4 (2124-2125) con una salida `unprotected`.
  - El diseño afirma que eso "en backtest no ocurre" (2147-2155, 5379).
  - El chequeo común exige que el contador `unprotected` sea cero (5466-5467).
  - Resultado: un camino de mercado legítimo mata la corrida en el test, o alguien lo "arregla" en el venue con una cuarta regla.
- **En vivo** el adaptador sería la tercera copia (sección 9, 6313).

**Cambio:**
1. **Una sola regla, en `venue/base.py`:** "los `linked_entries` de una lista se cancelan cuando la posición del instrumento queda plana, **por cualquier causa**": pata de la lista, reducción a mercado o liquidación, también la del funding.
   - El simulador lo implementa en un solo lugar ("al quedar plana").
   - El adaptador de la Fase 4 lo emula como contingencia declarada, igual que el OCO de USD-M. No elige nada: ejecuta lo que la lista nombró al mandarla.
2. **Se borran** la cancelación de `orders.py` (4027-4030) y la de D37 (2430-2431). Los escalones son compras: no bloquean el saldo que vende la salida.
3. **El `OrderManager` conserva solo la detección** (D33 caso 4), para la carrera en vivo.

**Qué elimina:** dos copias parciales de la regla, la contradicción entre D37 y `orders.py`, y el hueco de la liquidación.

**Costo:**
- Texto: D7 regla 3, D29, D37, `orders.py`, 5.5 y sección 9.
- Tests:
  - `test_linked_entries_are_cancelled_when_the_position_goes_flat` suma la salida por señal, la liquidación con salto y la liquidación por funding.
  - Una segunda transcripción corta de la escalera para la tanda 3: entrada, escalón, take profit y escalón cancelado.
- Pasos 12 y 15.

### B4. No está escrito quién decide en cada tick: `Tick.closing` existe y nadie lo usa

**Dónde:** `Tick.closing` (3535); 5.2 paso 9, "para cada estrategia, `strategy.decide`" (5256-5265); `DecisionContext` sin `closing` (4069-4075); `HistoricalClock` es la unión de los cierres de todos los instrumentos (3543-3545).

**Por qué bloquea.** En una corrida con dos timeframes base (una cartera diaria y una señal en 1h, o cripto con el oro de Stooq, que no cierra los fines de semana), la estrategia diaria decide en cada tick horario sobre la misma vela diaria vieja. Consecuencias:
- **D34 cambia según qué más hay en la corrida.** "Compra en la vela siguiente" pasa a ser "en la hora siguiente", y lo que dice 6.4 deja de valer en una corrida mixta.
- **El calendario queda ambiguo.** `RebalanceCalendar.due(label, ...)` (4175) no dice de qué instrumento es la etiqueta.
- **Una entrada por flanco se puede repetir** en un tick intermedio si el stop la sacó dentro de la vela: la vista devuelve la última vela cerrada, donde el flanco sigue en verdadero.
- **Si el loop no lo escribe, cada estrategia va a meter su propio "¿cerró mi vela?"**: lógica duplicada que diverge.

**Cambio:**
- En el contrato de `engine/loop.py`:
  - una estrategia decide solo si alguno de sus instrumentos está en `tick.closing`; para una cartera con varios, definir cuál manda;
  - `orders.due()` corre en todo tick;
  - la fila de valor cuota se agrega según una regla escrita.
- `DecisionContext` recibe `closing`.
- Test: `test_strategy_decides_only_when_its_base_bar_closes`.

**Qué elimina:** la regla implícita repartida en cada estrategia.

**Además deja la puerta que hoy está cerrada** (punto 2 del encargo). La Fase 6 podría hacer que `WallClock` emita un tick sin cierres ante un evento de orden, y la salida `unprotected` saldría en segundos y no en una vela base. Eso no toca el loop ni duplica la decisión. Hoy, en cambio, un tick extra haría decidir a todas las estrategias.

**Costo:** `clock.py` (docstring), `strategies.py`, `loop.py`, 5.2; un test en el paso 22. Antes del paso 13.

## VALE LA PENA (durante la construcción)

**V15. `Sizer`, `FixedFraction` y `SIZERS` con una sola entrada (3936-3944).**
- **Qué hay:** una ABC más un mapping, más `Built.sizer: Sizer | None` (4120) y `RiskManager(sizers: Mapping[str, Sizer])`. No elimina ninguna rama.
- La segunda entrada no está en ninguna fase del roadmap: es "cuando entren stops variables" (6317, 6339).
- **Cambio:** `FixedFraction` pasa a ser una dataclass de `risk.py`, sin ABC ni catálogo. El `kind: fixed_fraction` del YAML queda; no elige nada del catálogo, así que sale del test de inventario.
- **Elimina** una capa y una entrada del inventario y del guard.
- **Costo:** `risk.py` y `build.py`; pasos 20 y 21b.

**V16. `EntryTrigger`, `RisingEdge`, `Level` y `ENTRY_TRIGGERS` (3753-3758): código muerto.**
- Ningún campo del schema elige el disparador: `config/schema.py` no tiene `trigger`, y 4.6 tampoco. F4.13 pide catálogos de dirección y de tipo de entrada, no de disparador.
- `Level` no tiene quién lo use, y el test de inventario (5616) obligaría a inventarle una estrategia.
- **Cambio:** el flanco (M1) queda como función.
- **Elimina** la ABC, el catálogo y una clase muerta.
- **Costo:** `axes.py`, `strategies.py` y el inventario; pasos 19 y 21b.

**V17. La máquina de estados del rebalanceo tiene dos dueños.**
- **Qué hay:** `risk.plan`, en la etapa "sell" sin nada que vender, manda las compras en el mismo envío (2181-2183, 3983-3986, test en 5649). La cartera tiene que adivinar en el tick siguiente qué etapa ocurrió.
- **Cambio:**
  - Lo decide la cartera: sin tenencias, emite directamente la etapa de compra; con tenencias y sin ventas, la etapa de venta sale vacía y compra en la vela siguiente.
  - `risk.plan` no tiene atajo por etapa.
  - En la unión cerrada, `RebalanceSell` y `RebalanceBuy` en lugar del texto `stage`.
  - La cartera guarda en su estado los pesos del rebalanceo en curso. Si una condición `when` cambia entre la venta y la compra, hoy compra contra otros pesos.
- **Elimina** una rama en `risk` y el texto `stage`.
- **Costo:** `intents.py`, `risk.py`, `portfolio.py`; los tests de 5626 y 5649. Pasos 19, 20 y 25.

**V18. `OrderTag.intent: str` se usa para despachar (3568-3569).**
- **Qué hay:** el `OrderManager` decide el complemento por el texto: entrada con tope, salida sin tope, cartera nunca (479-489, 5641). Contradice "no sabe de rebalanceos" (4025).
- **Cambio:** un campo tipado `OrderTag.complement` (`none` / `capped` / `until_flat`) que pone el riesgo.
- **Elimina** la cadena de comparaciones de texto en `orders.py`.
- **Costo:** `records.py` (paso 13) y `orders.py` (paso 20).

**V19. `ExitState.highest_step` y `floor_set` (3818-3824) se derivan del stop confirmado.**
- **Qué hay:** hoy no hay forma de confirmarlos. `AdjustProtectionIntent`, `ListReplacement` y `register` (3794-3796, 3829, 4006) no los llevan al `OrderManager` cuando llega `REPLACED`.
- **Cambio:** que las piezas los recalculen desde `stop_level` y sus niveles.
- **Elimina** dos campos de estado y el canal de confirmación que falta (si no se hace, ver C28).
- **Costo:** `intents.py`, `exits.py`, `orders.py`; paso 19.

**V20. Ramas por mercado en el código de decisión.**
- **Qué hay:** `TakeProfitSell` lee "nocional de entrada, o en spot el costo base" (3921-3925), y el precio medio de B, C y el trinquete sale igual.
- `test_exit_catalog_is_polymorphic` (5637) busca `"long"`, `"short"` y `"stop"`, pero no `market ==`.
- **Cambio:**
  - una propiedad `PositionView.entry_cost`;
  - sumar `market ==` al escaneo de `exits`, `axes` y `strategies`;
  - en `risk`, lo propio de cada mercado (compra por monto contra cantidad, D19) en una sola función.
- **Elimina** la rama por mercado en `exits`.
- **Costo:** `ledger/book.py`; es aditivo, pero es contrato del frente A, así que se decide antes del paso 4.

**V21. Vocabulario del simulador que volvió a la interfaz (resto de DR-V4).**
- **`OrderState.trailing_extreme` (3073):** ningún exchange lo informa. Va a la tabla lateral del simulador.
- **`OrderState.trailing_active` (3072):** la decisión lo lee (`TakeProfitTrailing`, 3924-3925). Hay que sumar `[VERIFICAR]` en la sección 11: si Binance informa la activación.
- **`validate_order_list(..., resolution_ms)` (3178) y `validate_trailing(..., resolution_ms)` (2888):** mezclan la regla del exchange (grilla y rango) con una limitación del simulador (exige 1 minuto). La segunda va solo en `validate_run` y en `SimulatedVenue`.
- **`VenueFill.margin_delta` (3089):** Binance no lo trae por fill, así que el adaptador lo tiene que derivar. Falta en la sección 11.
- **Costo:** `venue/base.py` e `instruments.py`; antes del paso 12.

**V22. Los bolsillos de D35 (2239-2275).**
- La implementación está bien (NO TOCAR), pero modela **una subcuenta por sleeve**.
- Si la Fase 5 elige "verificar antes de mandar y halt" (6320), simulador y vivo responden distinto a la misma orden:
  - el simulador rechaza con `INSUFFICIENT_MARGIN` y liquida contra el bolsillo;
  - Binance acepta con caja de otro sleeve y cobra de la billetera.
- Eso es tracking error justo en las corridas con varios sleeves.
- **Cambio:** nombrarlo como modelo de subcuentas en D35. En 12.1 fila 19, dejar escrito que en vivo dos sleeves en una billetera exigen subcuentas o se prohíben.
- **Costo:** solo texto.
- Hoy no muerde: el research corre con un sleeve.

**V23. La geometría de la escalera se valida en dos lugares con dos entradas.**
- **Qué hay:**
  - el constructor de `LadderEntry`, sin cuantizar (3749-3750);
  - el punto 3 de `risk.plan`, cuantizado (2476-2477).
- A eso se suman dos tandas de error antes del primer tick: `RunConfigError` con todo junto (4131) y después `EntryPlanError` (5159-5162).
- **Cambio:**
  - un solo predicado en `axes.py` que usan los dos;
  - que `validate_run` junte también el `EntryPlanError`;
  - que `EntryPlan` dé la pata adversa y su distancia. Así desaparecen la rama "la del catálogo o la de la entrada" de `SignalStrategy.decide` (4106-4110) y el parámetro `adverse_level` de `exits.protection` (3902-3906).
- **Costo:** `axes.py`, `exits.py`, `strategies.py`; pasos 19 y 21b.

**V24. `NoFunding` es el patrón de DR-B2 con el funding.**
- **Qué hay:**
  - la exención la trae el dato (`InstrumentData.funding`, 3624);
  - "declarado ausente" (4147) no dice dónde se declara;
  - hay un segundo canal que dice lo mismo, `CostModel.pays_funding` (2942).
- **Cambio:**
  - el `RunSpec` nombra los perpetuos sin funding;
  - un `NoFunding` sobre un perpetuo que no está nombrado es error;
  - spot no necesita `NoFunding`.
- **Costo:** `config/run.py` (paso 8) y `validate.py` (21b).

**V25. Menores, con el mismo criterio.**
- **Defaults duplicados entre el constructor y la config:**
  - `OrderManager(max_complements: int = 3)` (4005) y `risk.max_complements` (4432, 5114);
  - `PortfolioStrategy(max_buy_retries: int = 3)` (4192) y el YAML (5053).
  - Sacar el default de los constructores.
- **`poll` de cierre (3274-3276):** "una segunda llamada con el mismo `now`" es semántica por cantidad de llamadas. Escribirla por estado: órdenes de mercado sin vela siguiente.
- **`validate_run` mezcla** chequeos de la estrategia (compartidos con vivo) con chequeos solo del simulador (1 minuto, volumen, `base_bar`; 4148-4153). Partirlo, o decir qué parte llama el armado de vivo.
- **8.3 punto 6 (6271-6279)** omite `cash.py` y `results.to_contract_trades`, que también son solo de backtest.

## Contratos, frentes y contradicciones (C18 en adelante)

| # | Qué | Dónde | Antes de |
|---|---|---|---|
| C18 | El complemento de una entrada no tiene `Intent`: `due()` devuelve `list[Intent]` (4008-4010), y un `EntryIntent` lo volvería a dimensionar el sizer. El `-c1` necesita el id original (1401-1402, 3169-3170) | `intents.py` | Paso 19 |
| C19 | Falta la regla para cuando las intenciones de `orders.due()` chocan con las de la estrategia en el mismo tick: un complemento de entrada más una salida por señal reabre la posición en la misma apertura (D4.4, 520-536); una salida `unprotected` más un `AdjustProtectionIntent`. Regla: una salida de (estrategia, instrumento) anula las demás | `risk.plan` | Paso 20 |
| C20 | Los niveles y el `risk_of_capital` viajan de `risk` (frente I) a `build_result` (frente J) como texto en `DecisionRecord.detail` (3580-3581, 4340-4342), con claves que no fija nadie. Hacen falta campos tipados, y `LevelReport` tiene que mudarse de `results.py` a `records.py` | `records.py` | Paso 13 |
| C21 | `to_contract_trades` (frente J, 4343-4347) necesita `SimFillDetail`, que vive en `venue/simulated.py` (frente H, 3231-3233), en la misma tanda 3 y fuera de 7.3. Mover `to_contract_trades` al paso 24 o el tipo al paso 13 | 7.1, 7.3 | Tanda 3 |
| C22 | La fila de `risk.py` en el grafo (2574) no tiene `records`, pero `risk` construye `OrderTag` (3981-3982). `test_engine_import_graph` fallaría | Sección 3 | Paso 20 |
| C23 | `SignalStrategy.__init__` (4098-4099) no recibe el `SpecBook`, y `entry.legs(..., spec)` y `ExitContext.spec` lo necesitan; `DecisionContext` tampoco lo trae | `strategies.py` | Paso 21b |
| C24 | 7.4 dice "9 antes de 23" (6062-6063); la columna de dependencias del paso 23 (5936) no lo dice. El 9 espera un recorte `[SANTI]` y puede frenar el 23 | 7.1 | Tanda 4 |
| C25 | `BookSnapshot`, `Valuation` y `BarView` se usan y no están definidos (3443, 3445, 3662). `BookSnapshot` es la entrada de `risk.plan`, de `OrderManager` y de `DecisionContext`, y lo escribe el frente A | `book.py`, `feed.py` | Paso 4 (`BookSnapshot`, `Valuation`); paso 13 (`BarView`) |
| C26 | `VenueCashMovement`: "el venue no sabe de sleeves" (3117), contra D35: el simulador lleva bolsillos por sleeve y lee las partes del calendario (2256-2260, 3244-3246). En vivo, `ref` no es una referencia del calendario (sección 9, 6322: dejarlo dicho en el docstring) | `base.py` | Paso 12 |
| C27 | El paso 31 entra "en cualquier momento después del 5" (5949) y toca `config/venue/*.yaml`, el mismo glob que el frente B. No puede correr durante la tanda 1 | 7.1 | Tanda 1 |
| C28 | Si no se hace V19: falta el canal por el que `ExitState` avanza al confirmarse un reemplazo | `intents.py` | Paso 19 |

**7.2 literal:** ningún archivo se repite entre frentes de una misma tanda. Lo verifiqué en las tandas 1, 3 y 5. El único cruce oculto es C21.

**7.3:** alcanza, salvo C20, C21, C25 y la regla de B4. **Ningún paso usa algo que se crea después**, salvo C21 (que es en paralelo, no después).

**La transcripción fija** está y sirve para lo que pedí: adjunta, fill, reemplazo, pata, y el motivo. Una salvedad: solo puede llevar pedidos y eventos, porque los `Intent` nacen en el paso 19, así que la mitad de decisión vive en el test del frente I. Eso está bien. Le falta la escalera con `linked_entries` (B3).

## Hallazgos v0.1 → estado

| v0.1 | Estado | Nota |
|---|---|---|
| B1 | **Cierra** | `ReplaceOutcome`, reacción en `orders.py`, `FaultyVenue` en `tests/helpers_engine.py`, regla "un venue no decide". La latencia de una vela base está declarada con honestidad (2134-2137, 6114). La puerta para reaccionar antes la abre B4. `linked_entries` es B3 |
| B2 | **Cierra** | `resolution` y `no_volume` se escriben; error en `validate_run`. La reproducción sigue siendo expresable (`resolution: {default: base_bar}`, 716, 5723). El mismo patrón quedó con el funding (V24) |
| V1 | **Cierra**, con un resto | Hay `validate.py`. Reabre un poco con la escalera (V23) y con los chequeos solo del simulador dentro de lo compartido (V25) |
| V2 | **Cierra** | `live_window` en `feed.py`; `IncrementalFeed` re-resamplea |
| V3 | **Cierra** | |
| V4 | **A medias** | Los cinco puntos originales cierran. Entró vocabulario nuevo: `trailing_extreme`, `resolution_ms`, el comentario de `ref` (V21, C26). "Resuelto de otra forma" para `set_leverage`: confirmado |
| V5 | **Cierra** | |
| V6 | **Cierra** | `resolution_ms` en la validación compartida es V21 |
| V7 | **Cierra** | Una sola traducción; la gemela usa la misma función |
| V8 | **Cierra** | Dejó una rama chica en `decide` (V23) |
| V9 | **Cierra** | El parcial de `Market` es aceptable y está declarado |
| V10 | **A medias** | Dueño único y tope, sí. Quedan el atajo en `risk` y el despacho por texto en `OrderManager` (V17, V18) |
| V11, V12, V13, V14 | **Cierran** | V14 con el resto de defaults de V25 |
| C1, C2, C3, C5, C6, C8 a C16 | **Cierran** | |
| C4 | **A medias** | `LoopOutcome` y `FillNote`, sí; los niveles viajan como texto (C20) |
| C7 | **Cierra** | "Ya no aplica" para el loop: confirmado contra el texto |
| C17 | **Cierra** | Falta una arista en la tabla (C22) |

## Respuestas a los puntos del encargo

**2. Estructura nueva:**
- `records.py` (rompe la dependencia I↔J), `intents.py` (rompe el ciclo), `build.py` y `validate.py` (composición compartida) se ganan el lugar.
- `cash.py` también: es lógica de simulación de caja y no puede vivir en `backtest.py`.
- El grafo cierra sin ciclos.
- **Tick de una pasada:** declarado con honestidad. Hoy la interfaz cierra la puerta a reaccionar antes en vivo; B4 la abre sin costo.
- **`LoopSettings.leverage` y `Built.leverage`:** orquestación aceptable (NO TOCAR).
- **D35:** V22.
- **`linked_entries`:** la abstracción vale como contingencia declarada en la interfaz, pero tiene que ser **la única** regla (B3). No conviene llevarla al motor como B1: en el motor llegaría una vela tarde, y el escalón huérfano sería frecuente en backtest.
- **Escalera:** la validación está repartida en cuatro lugares; V23 la lleva a uno por concepto.
- **D34:** el estado es de la cartera; el recálculo y el prorrateo están bien en `risk`. Sobra el atajo (V17).
- **`SIZERS` y unidades:** V15 y V16. La traducción de unidades no tiene indirección de más.

**3. Invariante 6:**
- No hay decisión fuera de lo compartido, salvo B3.
- No hay ramas por modo nuevas.
- `Tick.is_last`, el `poll` de cierre y los chequeos finales de `backtest.py` son de fin de corrida y están aceptados.

**4. `venue/base.py` como definitiva.** Un adaptador de spot y uno de USD-M la implementan sin cambiar el loop, emulando la lista en USD-M, `close_position`, el reemplazo en dos llamadas, la protección adjunta y `linked_entries`. Para que sea definitiva le faltan B3 y V21.

**5. Sección 7:** arriba (7.2, 7.3, C21, C24, C27).

**7. Contradicciones:**
- D37 contra `orders.py` (B3).
- "En backtest no ocurre" contra la liquidación con escalones (B3).
- "No sabe de rebalanceos" contra "las órdenes de cartera no se complementan" (V18).
- C22, C26, C24.
- 8.3 punto 6 (V25).

**Tests citados:** comprobé que existen en el repo `test_sl_can_fire_on_the_entry_candle`, `test_sl_beats_tp_in_the_same_candle`, `test_take_profit_fires`, `test_evaluate_tree_on_truncated_frames_matches_full` y `test_unsupported_axes_are_rejected`. Todos los tests que cita 13.4 están en 6.1.

## NO TOCAR

- **El tick de una sola pasada (D7, 5.2).** Sacó un protocolo entero (rondas, `follow_up`, el número de ronda) a cambio de una vela en un rebalanceo trimestral. Es el tipo de simplificación que este gate pide.
- **`set_leverage` una vez antes del primer tick, `LoopSettings.leverage` y `Built.leverage`.** El vivo hace lo mismo al arrancar, así que no es una pieza de un modo. Hay un solo canal. `Built.leverage` repite un número de la config, pero lo pasa explícito, no lo deriva.
- **`records.py`, `intents.py`, `cash.py`, `build.py`, `validate.py`.** Cada uno elimina un ciclo, un cruce de frentes o una copia futura en el armado de vivo.
- **Los bolsillos dentro del simulador (D35), como implementación.** Son el único control de la atribución entre sleeves, y sin ellos el simulador aceptaría lo que I3 rechaza. Lo que falta es declararlos (V22), no sacarlos.
- **`MarketTape` en `domain`, `would_trigger_immediately` en `base.py`, `validate_trailing` única, `margin.py` como único lugar del 30%, del factor 3 y de "a 1x no se aplica".**
- **`ReplaceOutcome` y `FaultyVenue` solo en tests.** No suman superficie en producción.
- **`ENTRY_PLANS` (simple y escalera).** Es polimorfismo real: elimina `if entry == ...`.
- **`EXIT_RULES` por `(kind, mode)`; `SignalExit` y `SignalRatchet` separadas.**
- **`STRATEGY_KINDS` con dos entradas.** Equivale a un `match` sobre la unión, en un solo lugar.
- **`LegTemplate` contra `AttachedLeg`.** Parecen duplicados, pero separan el vocabulario del motor (motivo) del del venue (ids).
- **`twin.py` y `margin_pct_to_price`.** Una transformación de config y una sola función de traducción.
- **La regla de catálogos con `[]` y su test de inventario.**

## Tamaño (punto 6)

| Sección | Hoy | Qué está repetido o es historia | Destino | Queda |
|---|---|---|---|---|
| Encabezado | 112 lín. | La nota del PM, la historia de las pasadas (18-51) y la procedencia de las mediciones | Historial aparte | ~50 |
| 1 | 32 | — | Queda | 32 |
| 2 | 2.389 lín., 26.900 palabras | 22 párrafos "una versión anterior" y 37 sellos "decidido por Santi el...". El 30% y "a 1x no se aplica" aparecen en 21 lugares (D8, DM4, D27, D37, `margin.py`, `validate.py`, 5.1, 5.5, 8.1, 10.19, 12, 13). D34 repite 5.3. D29 "lo que la interfaz no lleva" repite `base.py` y 13.4. D37 "cómo se manda" y "seguridad" repiten el docstring de `risk.plan` y 10.23. D26: los dos últimos párrafos son historia. D25 (Nautilus) | Las tablas de opciones pasan a una línea de alternativa descartada. Lo que la sección 3 ya dice con firma y docstring, en la 2 queda solo como el porqué | ~1.150 |
| 3 | 1.966 / 15.300 | Prosa que repite la 2 y cita DR/LA ("`PctUnit` desaparece", "vivían en `strategies.py`", "una versión anterior le preguntaba...") | Se sacan esos párrafos; firmas y docstrings **no se tocan** | ~1.450 |
| 4 | 632 | 4.3 y 4.4 repiten la 3. La historia de I6c dentro de 4.2. Los ejemplos B, D, trinquete y tamaño de 4.6 repiten D18, D28 y DM4 | 4.2 queda entera (es del `ledger-auditor`); en 4.6 quedan A, C a 3x, escalera, cartera y corrida | ~470 |
| 5 | 280 | 5.3 contra D34 (dejar uno). 5.5 re-explica las decisiones | 5.5 pasa a índice de una línea por caso | ~200 |
| 6 | 479 / 11.600 (6.1 sola: 8.300) | Las filas de 6.1 traen especificación, ejemplos y la historia ("la fórmula anterior no cerraba") | 6.1 queda en nombre, propiedad y falla en una línea, con columna de paso y archivo. 6.3 y 6.4 quedan, sin la historia del prototipo | ~360 |
| 7 | 197 | "Esta pasada no agrega...", y en 7.5 "de esta versión / de la anterior" | Queda | ~180 |
| 8 | 219 | Las filas de 8.1 que dicen "Declarado (Dxx)". En 8.2, "mediciones heredadas" y "lo que cambia con la segunda y la tercera pasada" | 8.3 queda | ~140 |
| 9 | 42 | Filas que re-explican decisiones | Queda | ~40 |
| 10 | 216 | Ítems 19, 22, 23, 25, 31, 33 y 34 repiten reglas que ya tienen sección y test | Quedan solo los que de verdad "no ve ningún test" | ~150 |
| 11 | 79 | La tabla de tramos repetida (ya está en D8) | Se saca la repetida | ~50 |
| 12 | 202 / 4.400 | Texto para Santi y para el paso 32, no para el implementador | `docs/fases/FASE_2_CORRECCIONES_DOCS.md`; aquí queda 12.4 | ~15 |
| 13 | 277 / 6.500 | 13.2 a 13.7 son historia de las rondas | 13.1 queda; el resto va a `docs/fases/FASE_2_HISTORIAL.md` | ~60 |

**Lo que no se puede recortar, porque un implementador lo necesita:**
- las firmas de la sección 3;
- la tabla de DM1;
- las tablas y las seis reglas de D7, y su comparación con el motor semilla;
- la fórmula, los tramos y la regla de D8;
- las fórmulas y la tabla de Santi de D37;
- 4.2 entera;
- 4.5;
- 5.2;
- 6.3 y 6.4;
- 7.1 a 7.4;
- 8.3;
- la tabla de la sección 11.

**Estimación:** de 7.122 a **unas 4.000 a 4.500 líneas** (de ~88.000 a ~45.000 palabras). Por debajo de unas 3.800 empieza a costar contratos o tests.

**Regla para comprimir:** mover y borrar repeticiones; no reescribir contratos. Cada regla vive en un solo lugar y los demás la citan por número.

## Qué no verifiqué

- **Ningún hecho de Binance.** No comprobé si informa la activación de un trailing, cómo obtiene el adaptador `margin_delta`, si cancela solas las órdenes `closePosition` al quedar plano, ni los tipos de OCO. Lo que digo sale del diseño y de mi conocimiento, sin red.
- **La contabilidad:** 4.2, las cotas, los redondeos y A2. Es del `ledger-auditor`.
- **El encadenamiento exacto de B3 en el punto de apertura** (escalón contra liquidación dentro del mismo punto). No está especificado: lo razoné, no lo ejecuté.
- **Los números de D37, D8, 6.4 y 8.2.**
- **`docs/ROADMAP.md`, `docs/research/REPOS_EXTERNOS.md` y los reportes del `ledger-auditor`:** no los leí.
- **Del código existente leí solo** `config/schema.py` (campos y validador), `config/loader.py:60-90`, `tests/test_backtest.py:1398-1425` y `research/benchmarks.py` (firmas).
- **No corrí ningún test**; no hay código del motor.

**Confianza: MEDIA.**
- ALTA en las contradicciones, en los frentes y en B4, que se verifican en el texto.
- MEDIA en B3 (alcanzable sobre todo por la liquidación por funding y por el salto de apertura) y en V21, que dependen de cómo se comporte Binance.

Sobre la arquitectura, una línea: está bien. Su punto débil es que cada regla que "vale en todo el motor" se escribió también en la sección de cada pieza que la toca, y de ahí salen casi todas las contradicciones de esta pasada.
