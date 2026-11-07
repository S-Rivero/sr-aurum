# Fase 2 — Historial del diseño

Historia de las pasadas sobre `docs/fases/FASE_2_DISENO.md`: las notas del PM,
el resumen de cada pasada y las tablas de trazabilidad de los reportes de los
gates y de las decisiones de Santi. El diseño describe solo el estado vigente;
lo de aca es el camino. Las referencias a secciones ("13.6", "12.1 fila 16",
"la version anterior") son las del diseño en el momento de cada pasada, y
pueden no existir ya.

---

## 1. Nota del PM del 2026-10-13 (antes de la cuarta pasada)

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

## 2. Encabezado de la tercera pasada (2026-10-12)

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

## 3. Cuarta pasada (2026-10-13): correccion y compresion

Incorpora las decisiones de Santi del 2026-10-13, el reporte v0.3 del
`ledger-auditor`
(`docs/reportes_agentes/ledger-auditor/REPORTE_LEDGER_FASE2_DISENO_v0.3.md`:
sin REDISEÑO; bloqueantes B9 y B10; V26 a V37; tests T14 a T20) y el v0.2 del
`design-reviewer`
(`docs/reportes_agentes/design-reviewer/REPORTE_DISENO_FASE2_DISENO_v0.2.md`:
sin REDISEÑO; bloqueantes B3 y B4; V15 a V25; contratos C18 a C28). Despues
comprime: el diseño queda solo con el estado vigente; la seccion 12 vieja
(12.1 a 12.3) pasa a `docs/fases/FASE_2_CORRECCIONES_DOCS.md`, y 13.2 a 13.7,
la nota del PM, el encabezado de la tercera pasada y las listas NO TOCAR,
a este archivo. El diseño tenia 7.146 lineas antes de esta pasada.

**Cierre de la pasada (2026-10-14).** La pasada se pauso el 2026-10-13 a
pedido de Santi (borrador commiteado en 14f438b) y se retomo para cerrarla:
relectura completa, cruces, y los tres puntos que habian quedado a medias
(LA-V28, DR-B4 y DR-V23 parte 3), escritos en la forma que pidio cada gate.
Santi acepto que el diseño quede en 5.600 a 5.900 lineas sin recortar nada
protegido; no hay otra ronda de compresion.

### 3.1 Decisiones de Santi del 2026-10-13 y del 2026-10-14

| Decision | Donde quedo | Paso | Test |
|---|---|---|---|
| 1. Los escalones (`linked_entries`) se cancelan con cualquier plano (pata de la lista, salida a mercado, liquidacion por precio o por funding) y cuando la inicial termina sin llenar. Una regla, en el venue | D7 regla 3, D29 (`linked_entries`), `venue/base.py` (`OrderList`, `AttachedProtection`, `POSITION_GONE`), `venue/simulated.py` (un solo lugar), D19, D20, 5.5, seccion 9; `orders.py` conserva solo la deteccion (D33) | 12, 15, 18 | `test_linked_entries_cancelled_on_any_flat_and_on_zero_fill_entry`; la escalera en `PROTECTION_TRANSCRIPT` |
| 2. Tope del stop: 30% escrito, 31% tolerado despues del tick; por encima se saltea la entrada; detras la formula exacta de D8; "un tercio" sale como tope | D8 (regla, puntos 1 a 4, tabla "Donde se aplica"), DM1 fila 13, `margin.STOP_TOLERANCE_OF_MARGIN`, `check_stop`, `StopCheck`, 5.5; correcciones F4.8 y `ROADMAP.md` | 5, 20 | `test_stop_rule_cap_and_exact_formula`, `test_stop_at_exactly_30_is_not_skipped` |
| 3. A2: opcion (a) con los dos cambios de LA-V31; se verifica una vez en `build_strategy` (la corrida no arranca si falla); erosion por funding declarada; el stop nunca mas alla de la liquidacion | D37 ("A2"), `margin.liquidation_ratio`, `LadderEntry(..., liquidation_ratio)`, `build_strategy`, `validate_run`, `risk.plan` (re-chequeo con la spec vigente), 8.1 | 5, 19, 20, 21b | `test_ladder_a2_is_the_initial_order_alone`, `test_ladder_intermediate_states_keep_liquidation_beyond_the_stop`, `test_validate_run_rejects_before_the_first_tick` |
| 4. DR-B4: cada estrategia decide solo al cierre de su vela base (`get_base_tf`, la mas chica que usa); los timeframes mayores con su ultima vela cerrada | Encabezado (convencion "vela base"), D6, `engine/loop.py`, `Strategy.decide`, `Tick.closing`, `DecisionContext.closing`, `orders.due` en todo tick, `InstrumentData.base_tf`, `validate_data`, `NavRow`, 5.2 paso 9; correccion F4.2 (fila 20) | 13, 21b, 22 | `test_strategy_decides_only_when_its_base_bar_closes` |
| 5. Dos sleeves en una billetera, en vivo (LA-V28, DR-V22): se decide antes de la Fase 4; hoy solo se declara | D35, seccion 12 (A2, `[SANTI]` con opciones), seccion 9, 8.1; correccion fila 19 | — | `test_insufficient_margin_is_rejected_by_the_pocket` (cuenta `pocket_rejections`) |
| 6. (2026-10-14) LA-B11, "como Binance": una pata adjunta con `level` ya cruzada contra el precio del fill se rechaza con `WOULD_TRIGGER_IMMEDIATELY`; en ese punto se cancelan sus `linked_entries` (Santi confirmo el disparador nuevo, como una causa mas de la regla unica); el motor sale `unprotected` en la decision siguiente, contado en `protection_crossed_at_fill`; `run_checked` exige `unprotected == 0` salvo esa causa. Descartado: que llene a la apertura (-35,46% de lo puesto y distinto del vivo) | D33 punto 6 (con su tabla de alternativas), D7 reglas 1 y 3, D29 (proteccion que nace con la entrada, `linked_entries`), D37, `venue/base.py` (`AttachedLeg.level`, `AttachedProtection.linked_entries`, `POSITION_GONE`, `would_trigger_immediately`), `venue/simulated.py`, `orders.py`, `LoopOutcome.counters`, 5.2, 5.5, chequeo comun de la seccion 6, 8.1, 8.3 punto 8 | 12, 15, 20, 22 | `test_ladder_initial_fill_past_its_stop_after_a_gap`, `test_simulated_venue_never_fails_on_purpose` |
| 7. (2026-10-14) Las carteras son solo spot: "cartera es tener un activo mucho tiempo, con rebalanceo; en ese caso es solo spot" | DM3 (con la alternativa descartada: rechazarlo en `validate_run`); `PortfolioSpec.market: Literal["spot"]` en `config/portfolio.py`; seccion 3 ("Donde se valida cada cosa" y la lista de `validate_run`, que deja de chequearlo); correccion fila 21 | 8 | `test_portfolio_market_is_spot_only` |
| 8. (2026-10-14) Compra escalonada por caida desde un maximo: compras diarias, semanales o mensuales por un monto que depende de la caida desde un maximo; el maximo se actualiza por defecto y se puede fijar; la plata sale de una reserva que el usuario alimenta | D38 (con sus alternativas descartadas); `DrawdownBuySpec` en `config/portfolio.py`; `PeriodCalendar` con `day` y `week`, `drop_band` y `DrawdownBuyStrategy` en `engine/portfolio.py`; `STRATEGY_KINDS`; `validate_run` (nocional minimo); 4.5 (YAML de ejemplo); 5.5; 8.1; seccion 9; seccion 10 punto 18; seccion 12, A3 (la ventana del maximo) y A4 (como se alimenta la reserva), `[SANTI]`; correccion fila 23 | 8, 26b | `test_drawdown_buy_spec_is_validated`, `test_drop_band_cases`, `test_drawdown_buy_buys_the_step_amount_on_schedule`, `test_drawdown_buy_skips_when_the_sleeve_cash_is_short`, y la estrategia en el guard de look-ahead y en el simulador de vivo |

### 3.2 Reporte v0.3 del `ledger-auditor`

| Hallazgo | Donde quedo | Paso | Test |
|---|---|---|---|
| LA-B9 (el tope de 30% con dos lecturas) | Decision 2 de 3.1 | 5, 20 | `test_stop_at_exactly_30_is_not_skipped` |
| LA-B10 (los escalones no se cancelan con la liquidacion ni con la inicial sin llenar) | Decision 1 de 3.1 | 12, 15, 18 | `test_linked_entries_cancelled_on_any_flat_and_on_zero_fill_entry` |
| LA-V26 (lo puesto: dos definiciones) | Encabezado (lo puesto = margen; presupuesto `P` = margen mas comision), DM4 (riesgo con el margen real, colchon), D37 (`nocional` por nivel) | 19, 20 | `test_risk_per_trade_is_reported` |
| LA-V27 ("pierde como mucho 30") | DM4; correcciones F4.4 y `ROADMAP.md` | 32 | — |
| LA-V28 (bolsillos en vivo) | D35: modelo de subcuentas, `pocket_rejections`, caja libre sin margenes ni bloqueos; **comparacion por bolsillo en cada vela de toda corrida**, con `PocketReconciler` en `engine/backtest.py` (envuelve al `ExactReconciler`; el loop no se entera) y la clase `pocket` en `Divergence`; vivo: decision 5 de 3.1 y seccion 12 (A2). Completado en el cierre de la pasada (2026-10-14), en la forma del gate | 14, 22 | `test_insufficient_margin_is_rejected_by_the_pocket`, `test_pocket_mismatch_stops_the_run_in_that_bar` |
| LA-V29 (la reserva de los escalones sin comision) | D37 (reserva de `P_k` con comision taker; un limite que llena por salto se cobra taker, `[VERIFICAR]`), `OrderManagerView.reserved`, D35, 5.5 | 20 | `test_resting_fill_never_drives_a_pocket_negative` |
| LA-V30 (`is_flat` y `flat_after` con precios distintos) | `is_flat` lee `PositionView.is_open` (book.py, intents.py, orders.py, seccion 10 del diseño) | 4, 20 | `test_is_flat_equals_book_is_open` |
| LA-V31 (A2) | Decision 3 de 3.1; rango del corto 2,09 a 2,72; la frase "valida a 1x, valida con cualquier apalancamiento" corregida (contraejemplo en el corto) | 19, 20, 21b | `test_ladder_a2_is_the_initial_order_alone` |
| LA-V32 (stop absoluto con el cierre y la inicial en la apertura) | D37, declarado (+0,70 puntos a 5x con un salto de 2%) | 20 | — |
| LA-V33 (invariante 3) | `FASE_2_CORRECCIONES_DOCS.md`, seccion 2 | 32 | — |
| LA-V34 (nadie mira el monto de comision, funding y margen) | Chequeo comun de la seccion 6: el oraculo los recalcula; 8.3 punto 5 | 22 | `run_checked` |
| LA-V35 (cartera en USD-M) | DM3 y `validate_run`: carteras solo en spot; correccion fila 21 | 8, 21b | `test_validate_run_rejects_before_the_first_tick` |
| LA-V36 (retiros programados) | D15 y `config/run.py`: solo aportes; `ScheduledCash` sin `kind`; seccion 9; correccion fila 22 | 2, 8 | — |
| LA-V37 (menores) | Regla general de D8 con el slippage; sleeve de funding y liquidacion del dueño de la posicion (`TranslationContext`, 5.2 paso 4); colchon solo en USD-M (DM4, D19); "−B x r" de 6.4 con la vela `i + 2` plana; oraculo con el signo del lado (seccion 6); cota de cuotas con fracciones exactas y factor `1/(1 − δ/A)` (D15); specs neutrales con `mmr` 0 declaradas (D8); `RoundTrip.risk_of_capital` es el planeado (DM4, `results.py`); suma de bolsillos asertada (D35, `simulated.py`) | varios | `test_unit_value_ignores_contributions` |
| LA-T14 (oraculo extendido) | Chequeo comun de la seccion 6 | 22 | `run_checked` |
| LA-T15 | 6.1 | 5, 20 | `test_stop_at_exactly_30_is_not_skipped` |
| LA-T16 | 6.1 | 15, 18 | `test_linked_entries_cancelled_on_any_flat_and_on_zero_fill_entry` |
| LA-T17 (dos sleeves en USD-M) | 6.1 y `run_checked` (comparacion por bolsillo en cada vela) | 14, 22 | `test_insufficient_margin_is_rejected_by_the_pocket` |
| LA-T18 | 6.1 | 20, 22 | `test_resting_fill_never_drives_a_pocket_negative` |
| LA-T19 | 6.1 | 20 | `test_is_flat_equals_book_is_open` |
| LA-T20 | 6.1 | 19, 21b | `test_ladder_a2_is_the_initial_order_alone` |
| LA-V13, LA-V18, LA-V19 (a medias en v0.2) | Cerrados por LA-V30, LA-V33 y LA-B9 | — | — |

### 3.3 Reporte v0.2 del `design-reviewer`

| Hallazgo | Donde quedo | Paso | Test |
|---|---|---|---|
| DR-B3 (`linked_entries` en tres lugares, sin la liquidacion) | Decision 1 de 3.1; la segunda transcripcion, de la escalera, en `PROTECTION_TRANSCRIPT` | 12, 13, 15 | `test_linked_entries_cancelled_on_any_flat_and_on_zero_fill_entry` |
| DR-B4 (quien decide en cada tick) | Decision 4 de 3.1, en la forma del gate (completado en el cierre de la pasada, 2026-10-14): `decide` solo con algun instrumento en `tick.closing`; `DecisionContext.closing`; `orders.due` en todo tick; un tick con `closing` vacio no hace decidir a nadie (la puerta para el reloj de vivo); `NavRow` en todo tick con la etiqueta de la vela base mas chica; D33 ajustado | 13, 21b, 22 | `test_strategy_decides_only_when_its_base_bar_closes` |
| DR-V15 (`Sizer` y `SIZERS` con una entrada) | `FixedFraction` dataclass en `risk.py`; `Sizer`, `SIZERS` fuera; `RiskManager(sizers: Mapping[str, FixedFraction])`; `Built.sizer` | 20, 21b | `test_fixed_fraction_sizes_from_the_strategy_capital` |
| DR-V16 (`EntryTrigger` muerto) | Fuera `EntryTrigger`, `RisingEdge`, `Level`, `ENTRY_TRIGGERS`; el flanco es `axes.rising_edge` | 19, 21b | `test_signal_strategy_cases` |
| DR-V17 (rebalanceo con dos dueños) | `RebalanceSell` y `RebalanceBuy` (con `budget`), la cartera guarda los pesos, `risk.plan` sin atajo (D34, `intents.py`, `risk.py`, `portfolio.py`) | 19, 20, 25 | `test_rebalance_sell_and_buy_intents` |
| DR-V18 (`OrderTag.intent` para despachar) | `OrderTag.complement` (`none`, `capped`, `until_flat`) | 13, 20 | `test_order_manager_emits_complements` |
| DR-V19 (`highest_step` y `floor_set`) | Fuera; se derivan de `stop_level` y de los niveles (D18, `ExitState`) | 19 | `test_exit_catalog_cases` |
| DR-V20 (ramas por mercado) | `PositionView.entry_cost`; `market ==` en el escaneo; lo propio de cada mercado en una funcion de `risk.py` | 4, 19, 20 | `test_exit_catalog_is_polymorphic` |
| DR-V21 (vocabulario del simulador en la interfaz) | `trailing_extreme` a la tabla lateral del simulador; `trailing_active` y `margin_delta` con `[VERIFICAR]` en la seccion 11; `resolution_ms` fuera de `validate_trailing` y `validate_order_list` | 5, 12 | `test_validate_trailing_is_the_single_rule`, `test_interface_carries_no_simulator_vocabulary` |
| DR-V22 (D35 es un modelo de subcuentas) | D35 renombrada; decision 5 de 3.1; correccion fila 19 | — | — |
| DR-V23 (la geometria de la escalera en dos lugares) | `axes.is_beyond`, un solo predicado; `validate_run` junta los `EntryPlanError`; **parte 3, completada en el cierre de la pasada (2026-10-14)**: `EntryPlan.protect` devuelve la proteccion con la pata adversa y su distancia (reemplaza a `stop_level` y `stop_distance`), `exits.protection` pierde `adverse_level`, `SignalStrategy.decide` sin rama por tipo de entrada; `LegPlan` pasa a `intents.py` para que `axes` importe `intents` sin ciclo | 19, 21b | `test_validate_run_rejects_before_the_first_tick`, `test_entry_plan_gives_the_adverse_leg_and_its_distance` |
| DR-V24 (`NoFunding` como dato) | `RunSpec.venue.no_funding`; fuera `NoFunding` y `pays_funding`; `MarketTape.funding` devuelve `None`; `validate_data` (D24) | 2, 6, 8, 21b | `test_synthetic_perp_requires_declared_no_funding` |
| DR-V25 (menores) | Sin default en `OrderManager(max_complements)` ni en `PortfolioStrategy(max_buy_retries)`; `poll` de cierre definido por estado; `validate_run` partido en `validate_run` y `validate_data`; 8.3 punto 6 con `cash.py` y `to_contract_trades` | 20, 21b, 25 | — |
| DR-C18 (el complemento sin `Intent`) | `ComplementIntent` | 19, 20 | `test_order_manager_emits_complements` |
| DR-C19 (choque de intenciones en el mismo tick) | D4.4: una salida del par anula las demas, `superseded_by_exit` | 20 | `test_exit_supersedes_other_intents_of_the_pair` |
| DR-C20 (niveles y riesgo como texto) | `LevelReport` en `records.py`; `DecisionRecord.levels` y `risk_of_capital` tipados | 13 | `test_build_result_needs_only_the_loop_outcome` |
| DR-C21 (`to_contract_trades` y `SimFillDetail` en la misma tanda) | `to_contract_trades` al paso 24; 7.2 | 24 | `test_engine_reproduces_seed_trades` |
| DR-C22 (`risk` importa `records`) | Tabla del grafo de la seccion 3 | 20 | `test_engine_import_graph` |
| DR-C23 (`SignalStrategy` sin `SpecBook`) | `DecisionContext.specs` | 21b | `test_signal_strategy_cases` |
| DR-C24 (paso 23 depende del 9) | 7.1 | 23 | — |
| DR-C25 (`BookSnapshot`, `Valuation`, `BarView` sin definir) | `ledger/book.py` y `engine/feed.py`; 7.3 | 4, 13 | — |
| DR-C26 (`VenueCashMovement` "no sabe de sleeves") | Docstring de `VenueCashMovement.ref` | 12 | — |
| DR-C27 (paso 31 en la tanda 1) | 7.1 y 7.4: despues de la tanda 1 | 31 | — |
| DR-C28 (canal de confirmacion de `ExitState`) | **Ya no aplica**: con DR-V19 no hay estado que confirmar | — | — |
| Plan de compresion (tabla por seccion) | Seguido, con las excepciones del reporte de la pasada: 6.1 conserva sus casos (son la especificacion de cada test) y la seccion 3 no se toca | — | — |

### 3.4 Pasadas cortas del 2026-10-14: `ledger-auditor` v0.4 y v0.5, `design-reviewer` v0.3 y v0.4

Incorpora los bloqueantes de texto del v0.4 del `ledger-auditor`
(`docs/reportes_agentes/ledger-auditor/REPORTE_LEDGER_FASE2_DISENO_v0.4.md`:
B11) y del v0.3 del `design-reviewer`
(`docs/reportes_agentes/design-reviewer/REPORTE_DISENO_FASE2_DISENO_v0.3.md`:
B5, C29, C30 y la pregunta 1). Lo marcado VALE LA PENA queda para la
construccion, con su paso, salvo lo que el arreglo de un bloqueante tocaba en
la misma frase.
Despues, el v0.5 del `ledger-auditor` y el v0.4 del `design-reviewer`
aprobaron sin bloqueantes; sus dos correcciones de una linea (C31, C32) y los
VALE LA PENA nuevos (V41, V42) estan en las ultimas filas. En esa misma pasada
entraron las decisiones 7 y 8 de 3.1.

| Hallazgo | Donde quedo | Paso | Test |
|---|---|---|---|
| LA-B11 (stop de la escalera ya cruzado al llenar la inicial) | Decision 6 de 3.1 | 12, 15, 20, 22 | `test_ladder_initial_fill_past_its_stop_after_a_gap` |
| DR-B5 ("plana" sin definir para el venue en spot) | `instruments.flat_after_fill` (USD-M: cantidad cero; spot: `is_unsellable` al precio del fill), la unica definicion; la usan el venue simulado (`linked_entries`) y `translate.flat_after`, que la envuelve; citada en D7 regla 3, D29, `OrderList`, `simulated.py`, 4.2 y 5.5 | 5, 15, 21b | `test_is_unsellable_cases` (con `flat_after_fill`), `test_linked_entries_cancelled_on_any_flat_and_on_zero_fill_entry` (caso spot con polvo), `test_fill_role_uses_the_single_flat_function` |
| DR-C29 (el test de B4 complementaba una orden de cartera) | `test_strategy_decides_only_when_its_base_bar_closes`: el complemento es de una señal diaria | 22 | el mismo |
| DR-C30 (dos definiciones de polvo) | D29 cita `flat_after_fill`; cerrado con DR-B5 | 5 | `test_is_unsellable_cases` |
| DR, pregunta 1 (costo de `due` en todo tick) | D4.2: "el complemento sale en el tick siguiente de la corrida, no de la estrategia", con el por que y la alternativa descartada (filtrar por la vela de la dueña) en tabla | 20, 22 | `test_strategy_decides_only_when_its_base_bar_closes` |
| DR-V29 y LA-V40 punto 4 ("plana o se da vuelta") | Resuelto en esta pasada, porque DR-B5 reescribia esas mismas frases: D29, `OrderList`, `simulated.py` y el test dicen "plana", y D29 aclara que dar vuelta son dos fills | 12, 15 | `test_linked_entries_cancelled_on_any_flat_and_on_zero_fill_entry` |
| LA-V38 (el oraculo cobra maker a un escalon llenado por salto) | **Para la construccion**: el oraculo toma la liquidez del tipo de orden y de la marca de salto de `SimFillDetail` | 15, 22 | `run_checked` |
| LA-V39 (que claves compara `PocketReconciler`) | **Para la construccion**: escribir que activos tienen bolsillo (y `ACCOUNT_SLEEVE`) y que el "al reves" mira el mismo conjunto | 14, 22 | `test_pocket_mismatch_stops_the_run_in_that_bar` |
| LA-V40, puntos 1 a 3 (30,0003% es a 2x; redondeo de `liquidation_ratio` hacia el stop; "de lo puesto" en D37) | **Para la construccion** | 5, 19 | `test_liquidation_price_cases`, `test_ladder_a2_is_the_initial_order_alone` |
| DR-V26 (`OrderOutcome.intent` como despacho por texto) | **Para la construccion**: `instrument` y `side_sign` en lugar de `intent` | 19, 20, 25 | `test_rebalance_buy_retry_is_one_per_bar_up_to_the_cap` |
| DR-V27 (dos salidas del mismo par en el mismo tick) | **Para la construccion**: a lo sumo una salida por par y tick; los complementos de salida en el punto 2 de D4.4 | 20 | `test_exit_supersedes_other_intents_of_the_pair` |
| DR-V28 (`DecisionContext.closing` sin lector) | **Para la construccion**: sacarlo con su mitad del test, o escribir que hace la cartera con el | 21b, 25 | `test_strategy_decides_only_when_its_base_bar_closes` |
| DR-V30 (5.5, "Fondos insuficientes", con el `OrderManager` como cancelador) | **Para la construccion**: "`SimulatedVenue` cancela; `OrderManager` anota" | 15, 20 | — |
| DR-V31 (`test_exit_catalog_is_polymorphic` escanea `strategies.py` antes del 21b) | **Para la construccion**: escaneo sobre lo que exista, o la parte de `strategies.py` al paso 21b | 19, 21b | `test_exit_catalog_is_polymorphic` |
| DR v0.4, C31 (D18 decia que `unprotected` no aparece en backtest) | D18: "en backtest, solo por una pata adjunta cruzada al llenar, D33 punto 6" | 13 | — |
| DR v0.4, C32 (falta `flat_after_fill` en la fila del frente B de 7.3) | 7.3 | 5 | — |
| LA v0.5, V41 (que `protection_crossed_at_fill` no esconda un error de `attached_level`) | Escrita en el diseño en la pasada de 3.6 (seccion 6, "El chequeo comun"; LA v0.6, contradiccion 4). Antes estaba solo aca, **para la construccion**: `run_checked` verifica que cada salida contada ahi tenga una pata con `level` y que `would_trigger_immediately(sign, level, precio del fill)` sea verdadero. Es un chequeo del test, no del `OrderManager`, asi que no choca con el NO TOCAR del design-reviewer v0.4 (el contador depende del motivo del rechazo) | 22 | `run_checked` |
| LA v0.5, V42 ("con su saldo") | Aplicada en el diseño: el venue llama a `flat_after_fill` con el saldo total del activo, libre mas bloqueado (`instruments.flat_after_fill` y `simulated.py`) | 5, 15 | `test_linked_entries_cancelled_on_any_flat_and_on_zero_fill_entry` |

### 3.5 Correcciones de contrato durante la construccion

Nombres y formas, no decisiones. Las pidio el implementador del frente A
(pasos 3 y 4) el 2026-10-14, con el diseño ya aprobado.

| Hallazgo | Donde quedo | Paso | Test |
|---|---|---|---|
| A-F1 (`Liquidation` no dice en que activo cae su flujo: la tabla de `flows` usa `quote` y ni `Liquidation` ni `VenueLiquidation` lo traen) | `quote: str` en `Liquidation` (`ledger/events.py`) y en `VenueLiquidation` (`venue/base.py`); `to_ledger` lo copia tal cual (`engine/translate.py`); la nota de `events.py` sobre los activos que viajan en el evento y la fila de `Liquidation` en la tabla de `flows` ("con `quote` del evento"); contenido del paso 3 | 3, 4, 12, 21b | `test_flows_is_a_pure_function_of_the_event` (suma el caso de `Liquidation`), `test_translate_copies_the_venue_money` |
| A-F2 (`check_unit_cost_step` no recibe el precio del fill que pide la fila de comision en base de I6c) | Firma `check_unit_cost_step(before, event, after, assets, *, fill: Fill \| None)`, `fill` obligatorio de solo palabra clave: el propio evento si es un `Fill`, el `Fill` de la comision si es una `Commission` (el `Ledger` lo pide al libro por `fill_trade_id`), `None` en los demas; uno que no corresponde es `InvariantViolation`. La fila de I6c en 4.2 cita el argumento | 4 | `test_unit_cost_moves_only_as_each_entry_allows`, `test_unit_cost_step_accepts_the_neutral_specs_example` |

### 3.6 Pasada del 2026-10-14 (tarde): A3, A4 y los gates de la compra por caida

Incorpora las respuestas de Santi a A3 y A4, el v0.6 del `ledger-auditor`
(`docs/reportes_agentes/ledger-auditor/REPORTE_LEDGER_FASE2_DISENO_v0.6.md`:
sin REDISEÑO; bloqueante B12; V43 a V47; contradicciones 1 a 4) y el v0.5 del
`design-reviewer`
(`docs/reportes_agentes/design-reviewer/REPORTE_DISENO_FASE2_DISENO_v0.5.md`:
sin REDISEÑO; bloqueante B6; V43 a V45). Los dos gates recibieron el encargo
cruzado (nota del PM en cada reporte) y cada uno reviso con su criterio.

Reglas del PM para esta pasada: lo nuevo va en pasos posteriores, sin
reescribir los pasos 1 a 8 ya construidos; la dependencia del paso 28 no se
toca (la decide Santi). Por eso todo entra en el 26b (que ya existia) y en uno
nuevo, el **26c**, despues del 26b en el frente K. La unica edicion sobre un
paso construido es la fila del paso 8 en 7.1, que decia que construia
`DrawdownBuySpec` y no lo hizo (commit fbb9ee7: "Sin DrawdownBuySpec (D38,
paso 26b frenado)"): ahora lo dice, y `DrawdownBuySpec`, su etiqueta en
`StrategyConfig`, `_owned` y su test pasan al 26b. Por la misma razon B12 se
arregla en el 26b y no "antes del paso 8", como pedia el `ledger-auditor`.

El diseño paso de 6.668 a 6.853 lineas: suma una decision (D39), un paso
(26c), siete tests y una incognita para Santi (A5); saca A3 y A4 de la seccion
12.

**Decisiones de Santi**

| Decision | Donde quedo | Paso | Test |
|---|---|---|---|
| 9. A3 = (b): el maximo que se actualiza mira las ultimas N velas diarias, con N = 730 por defecto, que cada config puede cambiar | D38 (`max` como union por clave; sin `max`, `{rolling_days: 730}`; consecuencia: con BTC spot desde 2017-08, la primera compra con la ventana llena es de 2019-08); `DrawdownBuySpec` (seccion 3, `config/`); `DROP_REFERENCES`; 4.5; 8.1; A3 sale de la seccion 12 | 26b | `test_drawdown_buy_spec_is_validated`, `test_drawdown_buy_buys_the_step_amount_on_schedule` |
| 10. A4 = "dirigidos y mover": aportes dirigidos a un sleeve, y mover plata entre sleeves durante la corrida | D39 (nueva, con sus alternativas descartadas); D10, D15 y D38 la citan; `config/run.py` (aporte suelto o lista, `sleeves` por aporte, `account.moves`); `ScheduledMove` y `CashSchedule.moves` (`domain/series.py`); `split_cash` con los pesos del aporte; `simulated.py` (fase de caja, `sleeve_moves_skipped`); `DecisionContext.deposits`; 4.5; 5.2 pasos 3 y 7; 5.5; seccion 6 (oraculo con retiros); seccion 9; seccion 10 punto 19; A4 sale de la seccion 12 y entra A5; 7.5 (`ledger-auditor` despues del 26c) | 26c | `test_contributions_and_moves_are_validated`, `test_directed_contribution_goes_to_its_sleeve`, `test_sleeve_move_is_scheduled_as_two_legs`, `test_sleeve_move_moves_the_pockets_or_nothing`, `test_sleeve_move_through_the_loop` |

**Reporte v0.6 del `ledger-auditor`**

| Hallazgo | Donde quedo | Paso | Test |
|---|---|---|---|
| LA v0.6, B12 (`float` dentro de `engine/` contra el escaneo) | D38: caidas y nivel fijo son umbrales de decision en `float`, sin comillas; montos en `Decimal`; `config/` fuera del escaneo, sin excepcion. `DrawdownBuySpec` (seccion 3) y el YAML de 4.5. En el 26b, no en el 8 (ver arriba) | 26b | `test_drawdown_buy_spec_is_validated` (tipos al cargar) |
| LA v0.6, V43 (`max` como union discriminada) | D38 y `DrawdownBuySpec`: `{rolling_days: N}` o `{level: x}`; `build_strategy` elige en `DROP_REFERENCES` un objeto con una sola forma de dar la caida; sin regla cruzada ni rama en `prepare`. Alternativa descartada en D38; el catalogo entra en el inventario del guard (6.1, 8.1) y en F4.13 (13.1) | 26b | `test_drawdown_buy_spec_is_validated`, `test_schema_literals_match_catalogs`, `test_every_catalog_entry_is_in_the_lookahead_guard` |
| LA v0.6, V44 (una sola comparacion) | `rules/_drawdown.py`: primitiva `drawdown_reached`, que usan `drawdown_below`, `drawdown_above` y `drop_band`; `drop_band` sin `max(0, -dd)`: el ultimo `k >= 1` que la cumple, o 0; seccion 10 punto 18 | 26b | `test_drop_band_cases` (con la primitiva cambiada, el borde cambia en los dos) |
| LA v0.6, V45 (el warmup sale del plugin) | D38; `RollingHigh.warmup()` y `DrawdownBuyStrategy.warmup()` (seccion 3, `portfolio.py`); el simulador de vivo la cubre desde el 26b (6.1; 13.1, criterio del bloque F4) | 26b | `test_drawdown_buy_buys_the_step_amount_on_schedule`, `test_incremental_feed_matches_batch` |
| LA v0.6, V46 (nocional minimo con una sola funcion) | `risk.spot_buy_amount` publica, la usan la rama de spot de `risk.plan` y `validate_run`; grafo de imports (`validate.py` importa `risk`); D38; lista de `validate_run` | 26b | `test_spot_buy_amount_cases`, `test_validate_run_rejects_before_the_first_tick` (escalon cuyo monto llega y la orden no) |
| LA v0.6, V47 (`drop_band` en `None`) | D38, "Sin escalon no compra": `skip` con `drawdown_buy_no_drop` y el intervalo pasado (decision de diseño, reportada al PM); 5.5 | 26b | `test_drop_band_cases`, `test_drawdown_buy_buys_the_step_amount_on_schedule` |
| LA v0.6, contradiccion 1 ("no compra a medias" contra "se achica") | La opcion "un dato en el intent" del gate: `RebalanceBuy.min_fill` (0 la cartera, 1 la compra por caida); `risk.plan` saltea entera si la caja no llega a esa fraccion (`CASH_BELOW_MIN_FILL`). D4.4, `intents.py`, `risk.plan`, D38, 5.5. La estrategia ya no calcula la caja libre. "No compra a medias" de `FASE_2_RESUMEN.md` queda cierto | 26b | `test_drawdown_buy_skips_when_the_sleeve_cash_is_short`, `test_min_fill_skips_the_whole_buy` |
| LA v0.6, contradiccion 2 (el estado de la instancia se pierde en vivo) | 5.6 (estado de las estrategias, y que un reinicio puede repetir una compra por caida), D38, `portfolio.py` ("Estado"), seccion 9 (persistir tambien el estado de las estrategias). La alternativa descartada "Maximo desde el inicio de la operacion" no se toco (NO TOCAR) | — | — |
| LA v0.6, contradiccion 3 (`CALENDARS` contra los `Literal`) | `portfolio.py`, "Calendarios": `RebalanceSpec.every` sigue `month`, `quarter`, `never`; `DrawdownBuySpec.every` es `day`, `week`, `month`; el test exige que la union sea el catalogo | 21b, 26b | `test_schema_literals_match_catalogs` |
| LA v0.6, contradiccion 4 (V41 del v0.5 solo en el historial) | Seccion 6, "El chequeo comun"; fila de V41 en 3.4 | 22 | `run_checked` |
| LA v0.6, A4 (b) sin rama y archivos fuera del frente K | D39: pesos por aporte, un solo `split_cash`; 7.2: el frente K lista `config/run.py`, `engine/cash.py`, `domain/series.py` y `venue/simulated.py`, de tandas cerradas, que el frente L no toca | 26c | `test_directed_contribution_goes_to_its_sleeve` |
| LA v0.6, A4 (c) pide otra pasada del `ledger-auditor` | 7.5: `ledger-auditor` despues del 26c. El movimiento usa `Withdrawal` y `Deposit` existentes: 4.2 no cambia | 26c | — |
| LA v0.6, riesgo de orden del paso 28 (depende del 26b sin usarlo) | **No incorporado**: el PM lo deja a Santi. 7.1 sigue con el 28 dependiendo del 26b; el 26c no se suma a esa dependencia | — | — |

**Reporte v0.5 del `design-reviewer`**

| Hallazgo | Donde quedo | Paso | Test |
|---|---|---|---|
| DR v0.5, B6 (la falta de caja decidida en dos lugares) | Como LA v0.6, contradiccion 1: la decision vive solo en `risk.plan`. **Forma distinta de la que propone el gate**: no un miembro nuevo `FixedBuy`, sino el dato `RebalanceBuy.min_fill`. Choque entre gates: el `ledger-auditor` v0.6 pone bajo NO TOCAR "la compra como `RebalanceBuy(budget)`, sin pieza nueva en el riesgo" y sugiere el dato en el intent; el `design-reviewer` dice que una bandera seria una rama sin eliminar nada. `min_fill` no es una rama por el origen (es un numero en la unica comparacion de achicar o saltear) y si elimina algo: la segunda copia de la caja libre en la estrategia. `FixedBuy` queda como alternativa descartada en D38 | 26b | `test_drawdown_buy_skips_when_the_sleeve_cash_is_short` (sin la segunda mitad que achicaba), `test_min_fill_skips_the_whole_buy` |
| DR v0.5, V43 (nocional minimo con dos numeros) | Como LA v0.6, V46 | 26b | `test_spot_buy_amount_cases` |
| DR v0.5, V44 (`None` en `drop_band`) | Como LA v0.6, V47 | 26b | `test_drop_band_cases` |
| DR v0.5, V45 (tipo de `drop`) | Como LA v0.6, B12 | 26b | `test_drawdown_buy_spec_is_validated` |
| DR v0.5, A4 (b) sin rama; A4 (c) toca 4.2 | D39 con pesos por aporte; el movimiento no suma asiento a 4.2 (usa `Withdrawal` y `Deposit`) y no reabre los retiros de la cuenta | 26c | — |

**Textos propuestos para `FASE_2_CORRECCIONES_DOCS.md`** (ese archivo no se
toco en esta pasada; los aplica el PM):

- Fila 22 (FM.5), texto nuevo: "En esta fase la corrida programa aportes
  (repartidos por los pesos de los sleeves, o dirigidos a uno) y movimientos
  de plata entre sleeves; los retiros de la cuenta quedan para cuando
  aparezcan." Estado: decidido por Santi (A4, 2026-10-14); texto **a
  aprobar**.
- Fila 23 (FM.4), en el texto: "El maximo se actualiza (el mas alto de las
  ultimas N velas diarias cerradas, 730 por defecto, configurable) o se fija
  en un nivel. Compra con la caja de su sleeve, que se alimenta con aportes
  dirigidos o con plata movida desde otro sleeve; si no alcanza, ese
  intervalo no compra y queda anotado." En la columna de estado, sacar "la
  ventana del maximo y como se alimenta la reserva, abiertas (seccion 12 del
  diseño, A3 y A4)". Estado: decidido por Santi (2026-10-14); texto **a
  aprobar**.

### 3.7 Pasada del 2026-10-14 (noche): cinco decisiones de Santi

Pasada acotada con el diseño ya aprobado: escribe cinco respuestas de Santi
(preguntas abiertas del relevo del 2026-10-14) y nada mas. Sin reportes de
gates. El diseño paso de 6.853 a 6.907 lineas: suma dos alternativas
descartadas en D38 y dos en D39, un bullet en D39, la nota del paso 4d en 7.1,
una nota en 7.2, una linea en 7.4 y un test; saca A5 de la seccion 12.

| Decision | Donde quedo | Paso | Test |
|---|---|---|---|
| 11. El maximo de `rolling_days` (730 por defecto) usa desde el primer dia el maximo de las velas que haya, sin esperar a llenar la ventana | D38 (la caida con ventana parcial al arranque; "backtest y vivo coinciden una vez que hay N velas"; `None` solo por un hueco; dos alternativas descartadas: esperar a llenar la ventana, y la ventana parcial tambien en el indicador); `RollingHigh` (seccion 3, `portfolio.py`); `rules/_drawdown.py` (primitiva `drawdown_series(high, close, window, min_periods)`, el indicador con `min_periods = window`); 7.1 fila del 26b; 8.1 | 26b | `test_drawdown_buy_buys_the_step_amount_on_schedule` (la primera semana ya compra), `test_drop_band_cases` (`RollingHigh` parcial y despues igual al indicador), `test_incremental_feed_matches_batch` (tramo parcial y lleno) |
| 12. A5 = (b): un movimiento entre sleeves sin caja libre en el origen no se hace; se cuenta en `sleeve_moves_skipped` y se informa | D39 (decidido, con (a) y (c) como alternativas descartadas); 5.5 sin la marca; A5 sale de la seccion 12; encabezado del diseño | 26c | `test_sleeve_move_moves_the_pockets_or_nothing` |
| 13. Un sleeve puede arrancar con peso 0 y vivir de aportes dirigidos y movimientos | D39 (bullet nuevo: `weight >= 0`, la suma 1 asegura uno positivo, el resto del reparto al primero con peso positivo, un sleeve sin eventos no se le pide a `totals` ni a `capital`, el valor cuota es de la cuenta); D10 (el resto); `split_cash`; `config/run.py` (26c); 7.1 fila del 26c | 26c | `test_contributions_and_moves_are_validated`, `test_directed_contribution_goes_to_its_sleeve`, `test_sleeve_move_through_the_loop` |
| 14. El paso 28 depende del 26, no del 26b | 7.1; 7.2 (nota: no comparte archivos con K ni L, el PM lo puede adelantar; `unlevered_twin` deja tal cual lo que no tiene `leverage`); 7.4. Cierra "LA v0.6, riesgo de orden del paso 28" de 3.6, que habia quedado para Santi | 28 | — |
| 15. Una comision en base igual (o mayor) que toda la posicion spot o la tenencia se rechaza con `LedgerError` antes de aplicar, con mensaje claro, en vez de `InvariantViolation` I6a | 4.2 (fila de la comision en base y rechazos de `apply`); seccion 3 (`Book.apply`); 5.5; paso de arreglo **4d** fuera de la tabla 7.1, despues del 4c (aviso A2 del implementador del 4b) | 4d | `test_base_commission_taking_the_whole_buy_is_rejected` |

**Decisiones de forma de esta pasada (del design-writer, para que el PM las
eleve):** la ventana parcial vive solo en `RollingHigh`, por un `min_periods`
en una primitiva unica, y no en el indicador (las reglas `drawdown_below` y
`drawdown_above` siguen en `NaN` hasta llenar su ventana); con peso 0, el
resto del reparto va al primer sleeve con peso positivo; el 4d va antes del
22. Pregunta abierta, sin resolver: si un sleeve con peso 0 que ningun aporte
dirigido ni movimiento alimenta se rechaza al cargar (hoy carga y nunca
opera).

**Texto propuesto para `FASE_2_CORRECCIONES_DOCS.md`** (no se toco; lo
aplica el PM): en la fila 23 (FM.4), el parentesis del maximo pasa a "(el mas
alto de las ultimas N velas diarias cerradas, 730 por defecto, configurable;
mientras no haya N, el de las que haya)". Estado: decidido por Santi
(2026-10-14); texto **a aprobar**.

## 4. Lo que los gates marcaron NO TOCAR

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


Del `ledger-auditor`, v0.3 (verificado en su tercera pasada): la regla del
funding que agota el margen y su asiento; las cotas a) a d); el I6c local;
D34 y las dos pruebas de 6.4; las cuotas en `Deposit` y `Withdrawal`, y
`VALUATION_RULES_VERSION`; la formula de DM4; el reparto de la escalera por
pesos con `split`; que el stop de la escalera cierre con motivo `sl`; que el
apalancamiento se fije una vez, antes del primer tick; I3 con el margen
negativo prohibido.

Del `design-reviewer`, v0.2: la implementacion de los bolsillos de D35;
`LoopSettings.leverage` y `Built.leverage`.

Del `ledger-auditor`, v0.4: lo de v0.3, mas la regla "30% escrito, 31%
tolerado" tal como quedo en `margin.py`; la regla unica de `linked_entries` en
el venue; A2 en `build_strategy` con `risk.plan` como red; `PocketReconciler`
como pieza de composicion.

Del `design-reviewer`, v0.3: `due` en todo tick sin filtrar por la vela de la
dueña; el doble chequeo de A2; `EntryPlan.protect` y `LegPlan` en
`intents.py`; `PocketReconciler` envolviendo al `ExactReconciler` en
`backtest.py`; `FixedFraction` dataclass y `RebalanceSell`/`RebalanceBuy`
separados; `OrderTag.intent` descriptivo mientras nadie despache por el; 5.3
como recorrido de D34; `Tick.at` y "una `NavRow` por tick" con `closing` no
vacio (es de la Fase 6); la seccion 10 sin el viejo punto de la proteccion
adjunta.

Del `ledger-auditor`, v0.5: D33 punto 6 como quedo; `instruments.flat_after_fill`
como unica definicion de "plana". Del `design-reviewer`, v0.4: el contador
`protection_crossed_at_fill` separado de `unprotected` y dependiente del motivo
del rechazo; las dos alternativas descartadas de D33 punto 6; el doble chequeo
de `would_trigger_immediately` (al mandar y al llenar).

Del `ledger-auditor`, v0.6: `drawdown_buy` como `kind` propio en el catalogo;
la compra como `RebalanceBuy(budget)`, sin pieza nueva en el riesgo; la
reserva como caja del sleeve, sin prestamo entre sleeves (D10: un movimiento
de D39 es programado y explicito, no un prestamo); la cartera solo en spot,
cerrada en el schema; el maximo como ventana movil; las alternativas
descartadas de D38 salvo "comprar lo que alcance" (que quedo igual); lo de sus
reportes v0.4 y v0.5. Del `design-reviewer`, v0.5: `drawdown_buy` en
`STRATEGY_KINDS`; `PeriodCalendar` con `day` y `week` como parametro, sin
clases nuevas; reusar la compra por monto de D19 (solo cambio de quien es la
decision cuando falta caja); la cartera en USD-M cerrada en el schema; el
maximo como ventana movil; la seccion 10, punto 18 (solo se le agrego el
nombre de la primitiva).

## 5. Trazabilidad de las pasadas anteriores

Las secciones 13.2 a 13.7 del diseño, tal como estaban al cerrar la tercera
pasada. Sus referencias de seccion son las de ese momento.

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
| DR-C7 (la cartera necesitaba tocar `risk.py`, `orders.py` y `loop.py`) | 7.2 (nota): resuelto antes, en los pasos 20 y 21b: las dos etapas en `risk.py`, `DecisionContext.deposits`. **`loop.py` ya no tiene nada que tocar**: la parte del hallazgo sobre el loop dejo de aplicar cuando se saco la segunda ronda del tick (13.7); el rebalanceo en dos velas es estado de la cartera | 20, 21b | `test_rebalance_sell_and_buy_intents` |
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
| **Rebalanceo: primero vender y despues comprar**, con la caja real, con tope de reintentos; dueño unico, la cartera | D34. **Corregido el 2026-10-12** (13.7): la compra sale en la vela siguiente, no en la misma apertura, y el criterio de 6.4 cambia | 20, 25 | `test_rebalance_sell_and_buy_intents`, `test_rebalance_sells_first_then_buys_on_the_next_bar`, `test_rebalance_buy_retry_is_one_per_bar_up_to_the_cap`, `test_fixed_50_50_matches_rebalanced_portfolio`, `test_rebalance_lag_costs_exactly_the_idle_cash` |
| **LA-B6a**: el excedente del funding sale de la caja libre del sleeve en esa billetera, y si no alcanza la posicion se liquida; aproximacion y `[VERIFICAR]` | D8, D35, 4.2, seccion 11 | 4, 14, 18 | `test_funding_over_the_margin_uses_the_pocket_then_liquidates` |
| LA-B6b: como pide el auditor | D8, D7 | 18 | `test_liquidation_goes_before_market_fills_at_the_open` |
| **Invariante 3**: suma los cargos de liquidacion y la clausula de vivo | 12.2 (texto a aprobar) | 32 | — |
| Apalancamiento (D27) confirmado; LA-V14 declarado y contado | D27, D8 | 18, 28 | `test_counters_of_the_eroded_stop_rule` |
| Uso previsto de los futuros (nota) | D27 | — | — |

### 13.7 Decisiones de Santi del 2026-10-11 (tarde) y del 2026-10-12

| Decision | Donde quedo | Paso | Test |
|---|---|---|---|
| **1. Rebalanceo sin inmediatez**: primero se vende; la compra, en la siguiente vela disponible, con la caja real; si no entra se reintenta en la vela siguiente, con tope; agotado, incompleto y anotado hasta la proxima fecha; dueño unico, la cartera (cierra P4) | D34, D4.4, `engine/portfolio.py`, `risk.plan` (las dos etapas), 5.3 | 20, 25 | `test_rebalance_sell_and_buy_intents`, `test_rebalance_sells_first_then_buys_on_the_next_bar`, `test_rebalance_buy_retry_is_one_per_bar_up_to_the_cap` |
| 1. Las vueltas de seguimiento del tick no se quieren: el tick vuelve a tener una sola pasada, y lo que reacciona a un fill o a un rechazo lo hace en el tick siguiente | D7 ("una sola pasada por tick"), 5.2, `engine/loop.py`, seccion 9. **Sale:** el segundo `poll` del tick, `Strategy.follow_up`, `DecisionContext.round`, `DecisionRecord.round`, `LoopSettings.max_follow_up_rounds`, el intento dentro de `leg` y en `TargetWeightsIntent`, el contador de vueltas y sus dos tests | 14, 21b, 22 | `test_tick_is_a_single_pass`, `test_poll_returns_everything_once_in_seq_order` |
| 1. La salida de una posicion sin proteccion tambien reacciona en el tick siguiente, y se declara | D33 (punto 3), 5.5, 8.1 | 20, 22 | `test_unprotected_exit_through_the_loop` |
| 1. La comparacion de 6.4 se adapta al desfase de una vela, sin tolerancia elegida a ojo | 6.4 (dos tests), D34, 12.1 fila 16a (texto a aprobar) | 25 | `test_fixed_50_50_matches_rebalanced_portfolio`, `test_rebalance_lag_costs_exactly_the_idle_cash` |
| **2. Escalera**: orden inicial, orden de escalon y multiplicador son pesos relativos dentro de una operacion; la operacion recibe el tamaño de siempre; una escalera puede llevar un tamaño mayor, por configuracion | D37 ("Tamaños"), DM4, D36, `LegPlan.weight`, `FixedFraction`, 4.6 | 8, 19, 20 | `test_ladder_table_of_santi`, `test_ladder_spec_is_validated` |
| 2. Distancias sumadas desde el precio de la orden inicial (cierra P5) | D37 ("Distancias"), `LadderEntry` | 19 | `test_ladder_table_of_santi` |
| 2. Las caidas, sobre lo puesto: en precio, divididas por el apalancamiento; valida a 1x, valida con cualquier apalancamiento | D37, D28, DM1 fila 13, `build_strategy` | 19, 21b | `test_ladder_table_of_santi`, `test_ladder_stop_must_be_beyond_the_last_rung` |
| 2. El stop de la escalera es un stop loss como cualquier otro: % de lo puesto en la operacion completa; tope de 30% sobre la operacion completa, no por prefijo; mas alla del ultimo escalon o la config se rechaza; siempre presente | D37 ("El stop de la escalera"), D8 (tabla "donde se aplica"), `EntryPlan.stop_level`, `EntryPlanError`, `validate_run` | 19, 20, 21b | `test_ladder_table_of_santi`, `test_ladder_stop_must_be_beyond_the_last_rung`, `test_validate_run_rejects_before_the_first_tick` |
| 2. La tabla de 1x, 2x, 3x y 5x | D37 (verificada con un prototipo; dos niveles caen en medio centavo y se escriben con tres decimales) | 19 | `test_ladder_table_of_santi` |
| 2. Seguridad de liquidacion en la escalera, y que pasa en los estados intermedios | D37 ("Seguridad de liquidacion" y la tabla de estados), 12.4 A2 (`[SANTI]`), 7.5 (marcado para el `ledger-auditor`) | 20 | `test_ladder_intermediate_states_keep_liquidation_beyond_the_stop` |
| 2. Sigue valiendo: tope duro, capital reservado desde la orden inicial, cancelar los escalones al cerrar, take profit sobre el precio medio | D37, D29 (`linked_entries`), D18 (reaccion A) | 15, 19, 20 | `test_ladder_reserves_the_whole_ladder_and_carries_its_stop`, `test_linked_entries_cancelled_on_any_flat_and_on_zero_fill_entry` |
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
