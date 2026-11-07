# REPORTE design-reviewer: Fase 2, diseño del motor de backtest (v0.3, confirmacion acotada)

_Corrido el 2026-10-14 en la nube sobre cbe88d8, contra d1cdedc, antes de construir. Modelo Opus, exigencia alta. Transcripto textual por el PM._

**Veredicto: todavía NO se puede aprobar para construir. Falta un bloqueante nuevo, B5, que es de texto y se resuelve en horas. Con B5 escrito y la línea de C29 corregida se puede aprobar sin otra lectura completa del documento.**

Revisé el commit cbe88d8 contra d1cdedc. Las líneas que cito son de `/home/user/sr-aurum/docs/fases/FASE_2_DISENO.md` en cbe88d8. Leí completas las secciones que tocó la pasada: encabezado, D4.2, D4.4, D6, D7, D18, D19, D29, D33 a D37, la sección 3 desde `venue/base.py` hasta `backtest.py`, 5.1 a 5.5, el encabezado de la sección 6 con las filas de 6.1 que corresponden, y las secciones 7, 9, 10, 11 y 12. De 4.x, 6.3, 6.4 y 8 solo verifiqué referencias. Para ver si se perdieron tests, comparé los nombres de test del documento viejo y del nuevo. No modifiqué nada y no corrí ningún test: no hay código del motor.

## REDISEÑO

Ninguno.

## BLOQUEANTE

### B5. "La posición queda plana" no está definido para el venue en spot, y el libro sí lo define

**Dónde:**
- La regla única de B3 dice "cuando la posición queda plana": D7 regla 3 (703-709), D29 (1826-1839), `OrderList.linked_entries` (2876-2879) y `venue/simulated.py` (3167-3169).
- El libro decide "plana" con `translate.flat_after`, que en spot usa `instruments.is_unsellable` al precio del fill (3972-3975). El docstring de `is_unsellable` (2757-2759) dice que la usa "el traductor". Del venue no dice nada.
- D29 (1814-1815) define el polvo de otra manera: "el saldo redondeado hacia abajo al paso (lo que sobra es el polvo)". No incluye ni la cantidad mínima ni el nocional mínimo.

**Por qué bloquea:** es una decisión de dinero ("¿está plana?") que queda con dos definiciones, una en el venue y otra en el motor.
- Caso concreto: una escalera en spot con la comisión en el activo recibido. Llena el take profit y queda un residuo por encima del paso pero por debajo del nocional mínimo.
  - El libro lo marca plano (`is_open = False`).
  - El venue, con la definición obvia (saldo cero, o menor que el paso), no lo marca plano y deja vivos los escalones.
  - Un escalón llena, el `OrderManager` ve "entrada sobre una posición cuya lista ya no existe" (D33 caso 4) y sale `unprotected`.
  - `run_checked` exige que ese contador sea cero, así que el camino legítimo mata la corrida. Es el mismo modo de falla de B3, que vuelve por el polvo.
- El test `test_linked_entries_cancelled_on_any_flat_and_on_zero_fill_entry` (5420) no tiene un caso de spot con polvo.

**Cambio:** que haya una sola función pura en `venue/instruments.py` que diga "plana después de este fill":
- USD-M: la cantidad queda en cero.
- Spot: `is_unsellable(spec, remanente, precio del fill)`.

La usan el venue simulado (`linked_entries`) y `translate.flat_after`, que pasa a envolverla. La frase de D29 sobre el polvo se reemplaza por una cita a esa función.

**Qué elimina:** la segunda definición de "plana", que hoy no está escrita y cada implementador inventaría, y la segunda definición de polvo de D29.

**Costo:**
- Archivos: `instruments.py` (paso 5), `simulated.py` (paso 15), `translate.py` (paso 21b).
- Tests: un caso de spot con polvo en el test de `linked_entries` y el borde de nocional mínimo en `test_is_unsellable_cases`.
- Tiene que quedar escrito antes del paso 5.

## La pregunta 1: B3, B4 y el costo de `due` en todo tick

**B3 cierra**, salvo por B5. La regla está en un solo lugar del código (`simulated.py`).
- `orders.py` (3956-3958) dice explícitamente que no cancela escalones.
- D33 (1990) deja escrito que cancelar no es decidir.
- Están cubiertas la liquidación por precio, la liquidación por funding y la entrada que no llena.
- La escalera está en `PROTECTION_TRANSCRIPT` (5317-5329).

**B4 cierra en la forma que pedí:**
- D6 (530-557), `Tick.closing` (3428), `Strategy.decide` (4021-4023), `orders.due` (3935-3939), `NavRow` (3496), 5.2 paso 9, y `InstrumentData.base_tf` verificado por `validate_data`.
- D9 (un dueño por instrumento) garantiza que `base_tf` por instrumento esté bien definido.

**El costo que señala el design-writer tiene un error de premisa:**
- Una cartera **nunca** tiene complemento: sus órdenes llevan `complement = "none"` (D4.2, 416; `OrderTag`, 3464-3465; D34, 2091-2093).
- Lo que falta de una compra lo reintenta la cartera en su propio `decide`, que sí espera su vela.
- La dependencia de la compañía existe solo para:
  - los complementos de una estrategia de **señales** (`capped` y `until_flat`);
  - la salida `unprotected`, que en backtest no ocurre.

**Opinión: aceptable. No conviene otra forma.**
- **La alternativa no pasa la regla.** Filtrar `due` por si cerró la vela de la estrategia dueña agrega una condición y no elimina ninguna rama. Además cierra la puerta de la Fase 6 para `unprotected`, salvo que se exima ese caso, y eso serían dos reglas.
- **No rompe la invariante 6.** El `WallClock` de vivo va a emitir la misma unión de cierres para el mismo `RunSpec`, así que backtest y vivo siguen iguales. La gemela a 1x tiene las mismas estrategias y la misma cadencia.
- **No existe un resultado "solo" que preservar.** Dentro de una corrida las estrategias ya se afectan por D4.4 (orden y caja disponible), el tope cripto, la caja del sleeve y D9. La unidad reproducible es el `RunSpec`, con su `spec_hash`.
- **El alcance es chico.** El tope de participación "casi nunca muerde" con USD 1.000 a 3.000, la reproducción lo apaga y el research corre un solo sleeve.

**Condiciones para aceptarlo:**
- una frase en D4.2 que lo declare: "el complemento sale en el tick siguiente de la corrida, no de la estrategia";
- corregir el test (C29), para que el comportamiento quede fijado por un test y no por accidente.

## La pregunta 2: estado de V15 a V25 y C18 a C28

| Hallazgo | Estado |
|---|---|
| V15 (`FixedFraction`, 3861), V16 (`rising_edge`, 3664), V17 (`RebalanceSell`/`RebalanceBuy`, 3712-3717; D34), V19 (`ExitState`, 3748-3749), V20 (`entry_cost`, 3308; escaneo, 5486), V21 (2948, 2965, 3058, 3170), V22 (D35), V24 (`no_funding`), V25 | Cierran |
| V18 | **Cierra a medias.** Ver V26 |
| V23, con la parte 3 | Cierra: `EntryPlan.protect` (3632-3639), `LegPlan` en `intents.py` (3677), y el grafo sigue acíclico (2440-2441) |
| C18 a C27 | Cierran |
| C19 | Cierra con el hueco de V27 |
| C28 | Ya no aplica, porque se hizo V19 |

## VALE LA PENA

- **V26. `OrderOutcome.intent: str` (3758) es el despacho por texto de V18, que se mudó a la cartera.**
  - D34 punto 3 y `orders.py` (3953-3955) dicen que la cartera lee `outcomes` y decide ella.
  - Para separar una compra rechazada (se reintenta) de una venta parcial (no se reintenta), lo único que tiene es ese texto. Un `== "rebalance_buy"` mal escrito no falla: el reintento simplemente no ocurre, y el resultado se ve plausible.
  - Contradice "Nadie despacha por este texto" (3463).
  - **Cambio:** `OrderOutcome` lleva `instrument` y `side_sign`, que son campos planos de una orden, en lugar de `intent`.
  - **Elimina** la última comparación de texto en el camino de decisión.
  - **Costo:** `intents.py` (paso 19), `orders.py` (paso 20) y `portfolio.py` (paso 25).
- **V27. Dos salidas del mismo par en el mismo tick.**
  - D4.4 (459-463) dice que una salida anula "las demás", pero no qué pasa entre dos salidas. Casos: un `ExitIntent` por señal más el `unprotected` de `due`, o una salida más el complemento `until_flat` de una salida anterior.
  - Tampoco dice en qué lugar del orden van los complementos de salida: el punto 4 solo ubica los de entrada.
  - Si se mandan las dos: en spot la segunda sale `INSUFFICIENT_BALANCE`, que 5.5 llama "error del motor"; en USD-M, una reduce-only rechazada.
  - **Cambio:** una línea en D4.4: a lo sumo una salida por par y por tick, por la posición entera, que anula el complemento de salida pendiente; los complementos de salida van en el punto 2.
  - **Costo:** D4.4, el docstring de `risk.plan` y un caso más en `test_exit_supersedes_other_intents_of_the_pair`. Antes del paso 20.
- **V28. `DecisionContext.closing` (4000-4001) no lo lee nadie.**
  - Lo pedí yo en la v0.2. Con la regla final ("decide si cierra cualquiera de sus instrumentos"), `SignalStrategy` tiene un solo instrumento y siempre está en la lista, y `portfolio.py` no dice qué haría con ese campo: el calendario usa `now` menos la duración de la vela.
  - Por el criterio 5 es un parámetro muerto.
  - **Cambio:** sacarlo, junto con su mitad del test de 5497, o escribir en `portfolio.py` qué decide con él.
  - **Costo:** `strategies.py` (paso 21b) y una fila de 6.1.
- **V29. "Plana o se da vuelta"** aparece en D29 (1829), en `OrderList` (2877), en `simulated.py` (3167) y en el test (5420). En D7 regla 3, D37, 5.5 y la sección 9 dice solo "plana".
  - Dar vuelta una posición siempre pasa por plana: son dos fills (3262-3265).
  - **Cambio:** sacar "o se da vuelta" y agregar media frase en D29.
  - **Elimina** un segundo chequeo que un implementador escribiría.
  - **Costo:** solo texto.
- **V30. 5.5, fila "Fondos insuficientes" (5226):** pone `OrderManager` en la columna "Donde" de una cancelación de escalones. Se lee como un segundo cancelador, el fantasma de B3. Debe decir "`SimulatedVenue` cancela; `OrderManager` anota". Solo texto.
- **V31. `test_exit_catalog_is_polymorphic` (paso 19, 5486)** escanea `strategies.py`, que nace en el paso 21b, y el 21b no lista `test_engine_exits.py`.
  - **Cambio:** decir que el escaneo corre sobre lo que exista, como `test_money_static`, o mover la parte de `strategies.py` a `test_engine_strategies.py` en el paso 21b.
  - **Costo:** una línea de 7.1.

## Contradicciones que dejó la pasada

| # | Qué | Dónde | Antes de |
|---|---|---|---|
| C29 | El test de B4 dice "un complemento de la cartera sale en la hora siguiente", y una orden de cartera nunca se complementa (D4.2, D34) | 6.1, línea 5497 | Paso 22. Cambiar a "un complemento de una estrategia de señales diaria" |
| C30 | Dos definiciones de polvo (D29 contra `is_unsellable`) | 1814-1815 contra 2757-2759 | Paso 5 (lo cierra B5) |

## La pregunta 3: qué se perdió con la compresión

No se perdieron contratos ni pasos. De tests salieron cinco nombres, todos con reemplazo:
- `test_linked_entries_are_cancelled_when_the_position_goes_flat`, `test_target_weights_stages` y `test_run_spec_validates_data_and_caps`: renombrados.
- `test_order_list_*` era un comodín y hoy son nombres concretos.
- `test_sl_can_fire_on_the_entry_candle` salió de la vieja sección 10, punto 3. Hoy lo cubre `test_attached_protection_covers_the_entry_candle` (paso 15), así que ya no corresponde a la sección 10, que es "lo que no ve ningún test".

Las únicas contradicciones nuevas son C29 y C30. No quedaron referencias a secciones que ya no existen ni prosa de historia.

## La pregunta 4: repeticiones

Casi todas son una cita más una línea, y son coherentes entre sí. La única con variación es la primera.
- **Cancelación de los `linked_entries`:**
  - D7 regla 3 (703-709), D29 (1823-1839), comentarios de `OrderList` y de `AttachedProtection` (2876-2897);
  - `simulated.py` (3167-3169), D33 (1990 y 2027-2028), D37 (2295-2298), D19 (1507-1508);
  - 5.5 (5219 y 5226), `orders.py` (3956-3958), sección 9 (6152), 6.1 (5420), pasos 15 y 18.
  - La lista completa de causas aparece en D7, D29, `OrderList` y la sección 9. Es la que tiene la variación de V29.
- **`due` en todo tick:** D4.4 (445-446), D6 (547-551), D33 (2008-2010), docstring de `orders.due` (3937), `loop.py` (4183), 5.2 paso 9 (5113-5114), 6.1 (5497).
- **Quién decide en cada tick:** D6, el comentario de `Tick.closing`, el docstring de `Strategy.decide`, la prosa de `loop.py` (4179-4184), 5.2 paso 9 y 7.3.
- **Reaccionar en el tick siguiente:** D7 (639-644), D33, D34, 5.2 paso 12, `Strategy.decide` y la sección 9 (6158).
- **El rebalanceo en tres tiempos:** D34 (2050-2089), 5.3 (5161-5177) y el comentario de `portfolio.py` (4131-4133).
- **Un venue no decide:** D33 punto 1, la intro de `base.py` (2843-2845), D29 (1799), la sección 9 y `simulated.py` (3184).
- **`is_open` como única fuente de "plana":** `PositionView` (3303-3304), `OrderManagerView.is_flat` (3781), `orders.py` (3950-3952), la prosa de `translate.py` y la sección 10 punto 6.
- **`would_trigger_immediately`, una copia:** D18 regla 4, `base.py` (3053-3055), `exits.combine` y 5.5.
- **A2 de la escalera:** D37, el docstring de `LadderEntry`, `risk.plan`, `build_strategy`, `validate_run` y 5.5.
- **Bien resuelto:** el 30% y el "a 1x no se aplica" pasaron de 21 lugares a D8 más `margin.py`, más citas.

## La pregunta 5: si alguien sin contexto lo puede implementar

**Sí, con B5.**
- **7.2:** en las tandas 1, 3 y 5 ningún archivo se repite entre frentes de la misma tanda.
- **7.3:** completa. `clock.py` no está, pero solo lo usan los pasos en serie.
- **Grafo de `engine`:** acíclico (2437-2454).
- **Pasos:** ninguno usa algo que se crea después, salvo el escaneo de V31.

## La pregunta 6: bloqueantes nuevos

B5, que se volvió más filoso porque la pasada hizo del venue el único dueño de la regla. Fuera de eso, C29 y V26.

## NO TOCAR

- **`due` en todo tick, sin filtrar por la vela de la estrategia dueña.** Es la respuesta a la pregunta 1: el filtro agrega una rama y no elimina ninguna.
- **El doble chequeo de A2: en `build_strategy` con la spec del inicio y en `risk.plan` con la spec vigente.** Las specs cambian por fecha (DM2), así que el chequeo de `risk.plan` es el único con la spec real. Los dos usan `is_beyond`.
- **`EntryPlan.protect` y `LegPlan` en `intents.py`.** Eliminan la rama por tipo de entrada de `SignalStrategy.decide` y el parámetro `adverse_level`, y no abren un ciclo.
- **`PocketReconciler` envolviendo al `ExactReconciler` dentro de `backtest.py`.** Es la única forma de comparar bolsillos sin una rama en el loop ni conocimiento del simulador en `ledger`.
- **`FixedFraction` como dataclass, y `RebalanceSell`/`RebalanceBuy` como tipos separados.** Hechos como se pidió; eliminan la ABC, el catálogo y el texto `stage`.
- **`OrderTag.intent` como texto descriptivo para el registro.** Vale mientras nadie despache por él (ver V26).
- **5.3 como recorrido de D34.** Repite, pero es la sección de flujo y no contradice.
- **El comentario de `Tick.at` y "una `NavRow` por tick" suponen `closing` no vacío.** En la Fase 6 un tick por evento de orden no cierra vela. Es del `WallClock` de la Fase 6; ajustarlo ahora es especulación.
- **La sección 10 sin el viejo punto de la protección adjunta.** Hoy tiene test propio.

**Qué no verifiqué:** ningún hecho de Binance; la contabilidad y los números de D8 y D37 (son del `ledger-auditor`); 4.x, 6.3, 6.4 y 8 a fondo; y `FASE_2_CORRECCIONES_DOCS.md` más allá de las filas 19 a 22.

**Confianza: MEDIA.** ALTA en B5, C29, V26 y la respuesta sobre el costo de B4, que se verifican en el texto. MEDIA en lo que no releí entero.

Sobre la arquitectura, una línea: está bien. Lo que queda son reglas de "cuándo" y "qué es plano" que el texto todavía dice en dos idiomas.
