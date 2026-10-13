# REPORTE design-reviewer: Fase 2, diseño del motor de backtest (v0.1)

_Corrido el 2026-10-10 sobre el diseño reescrito y sin aprobar, antes de construir. Transcripto textual por el PM._

Objeto: `C:\Users\santi\Documents\GitHub\sr-aurum\docs\fases\FASE_2_DISENO.md`, leido entero del disco (4.590 lineas, sin commitear, sobre `a4d546f`). Las lineas citadas son de ese archivo salvo que diga otra cosa. No modifique archivos, no use red, no lei `data/` y no corri la suite (no hay codigo del motor).

## Veredicto

**Sin REDISEÑO, pero no aprobar todavia: dos bloqueantes baratos y varios contratos de 7.3 sin cerrar.**

- La estructura de fondo es correcta: la decision vive en `engine/` al cierre de la vela base, el venue simulado solo empareja, y libro y venue no se conocen.
- B1 hay que cerrarlo antes del paso 12 (`venue/base.py`); B2 antes de los pasos 8 y 13.
- Los contratos de la seccion "Contratos, frentes y contradicciones" hay que cerrarlos antes de lanzar la tanda 3.
- La tanda 0 y los frentes A, B, C, E y G no dependen de nada de esto, salvo V9 (mover `InstrumentId` a `domain`), que toca el paso 1 si se acepta.

## REDISEÑO

Ninguno. El grafo `domain <- venue <- engine -> ledger -> domain` cierra a nivel de paquete. No encontre logica de decision dentro de `venue/simulated.py`: trailing y liquidacion son semantica del exchange, y la regla 4 de D7 es simulacion.

## BLOQUEANTE

### B1. El camino de error de la proteccion queda delegado al adaptador de la Fase 4: decision que solo existiria en vivo

- **Donde:** D29 (1318-1322, 1325-1332), docstring de `replace_order_list` (1902-1904), seccion 9 (4124), 8.1 (3964), 5.5 (3456), seccion 10 item 4 (4169-4173).
- **Que hay:** la interfaz "definitiva" promete cuatro cosas que el simulador hace atomicas y Binance no:
  - reemplazo de lista (dos llamadas en vivo);
  - "una cancela a la otra" en USD-M;
  - `close_position` en spot y en una pata limite;
  - proteccion `attached` colocada al llegar el fill.
- **Por que bloquea:** el diseño dice que "el adaptador tiene que dejar escrito el camino de error". Que hacer con una posicion que quedo sin proteccion (la lista nueva rechazada con la vieja ya cancelada, la adjunta rechazada con `-2021`) es decision, no plomeria. Si vive en el adaptador, es la copia "solo vivo" que prohibe la invariante 6, y el simulador nunca la ejercita. Si no, la Fase 4 toca el loop y rompe la restriccion 3.
- **Hueco concreto:** `OrderListAck` (1808-1811) no puede decir "la nueva no entro y la vieja ya no esta". 5.5 trata el rechazo como "si igual llegara" y no dice que hace el motor despues.
- **Cambio:**
  1. Regla en `venue/base.py`: el adaptador nunca decide; todo no-exito sale como `VenueOrderUpdate` o ack con motivo.
  2. `replace_order_list` enumera sus tres resultados: reemplazada, rechazada con la vieja intacta, rechazada con la vieja perdida.
  3. La reaccion vive en `engine/orders.py`: posicion sin proteccion → salida a mercado con motivo propio, el mismo camino que `floor_miss`. El comentario "salidas que faltan" (2468) no esta especificado en ningun otro lado.
  4. Dos o tres tests con un venue envoltorio en `tests/helpers_*` que hace fallar el reemplazo y la adjunta. Sin superficie nueva en produccion.
- **Que elimina:** la futura rama de decision dentro del adaptador.
- **Costo:** `venue/base.py` (un campo o enum y docstrings), `engine/orders.py` (un manejador), seccion 9 y 5.5; tests nuevos en el paso 20 o 22.

### B2. `OneMinuteResolution` cae a la vela base cuando falta la serie de 1 minuto: fallback por ausencia de dato

- **Donde:** D7 (485), `OneMinuteResolution` (1957), D4.2 (300-303).
- **Que hay:** con `resolution: one_minute`, un instrumento con `fine = None` se resuelve con la vela base y solo deja una linea en `declarations`. Sirve para el oro largo, pero un `InstrumentData` de BTC armado sin `fine` por error corre igual y da un resultado plausible. Nada lo asierta, y en 1.500 corridas nadie lee `declarations`.
- **Por que bloquea:** es el patron `.get(clave, DEFAULT)` con el dato como clave. El propio documento lo prohibe en D24 ("una spec real faltante es error") y en D12 (`mark_price` ausente es error).
- **Cambio:** la excepcion se escribe, no se infiere. El `RunSpec` nombra los instrumentos que se resuelven por vela base (por ejemplo `resolution: {default: one_minute, base_bar: ["stooq:XAUUSD"]}`). `fine is None` en un instrumento no listado es error antes del primer tick. Lo mismo para "sin volumen no hay tope".
- **Que elimina:** el fallback. Con V6, tambien el catalogo `BarResolution`.
- **Costo:** `config/run.py`, la validacion previa (V1), `venue/simulated.py`; un test (`test_missing_fine_series_is_an_error`).

## VALE LA PENA

**V1. La validacion de la corrida vive en `engine/backtest.py`, y ademas esta repartida en tres lugares.**
- Donde: 5.1 paso 2 (3286-3296) y 2719-2722 dicen `backtest.run`; D7 (492), D9 (708), D13 (841) y `config/run.py` (2710-2713) dicen "el `RunSpec`"; el test `test_run_spec_validates_data_and_caps` (3652) esta en el grupo de config.
- Problema: 8.3 punto 6 (4094-4099) dice que `backtest.py` "solo construye objetos". `config` no puede importar `venue`, asi que el `RunSpec` no conoce `group`, los tramos ni si hay serie de 1 minuto.
- Cambio: una funcion compartida fuera de `backtest.py` (por ejemplo `validate_run(spec, strategies, specs, costs, feed)`), que llaman este composer y el de vivo. `config/run.py` valida solo lo derivable de la config.
- Elimina: la copia que el composer de vivo tendria que reescribir.
- Costo: mover un bloque; el test pasa del paso 8 al 22.

**V2. El "simulador de vivo" vive en `tests/helpers_engine.py`; el `LiveFeed` real sera una tercera implementacion.**
- Donde: 2302-2305, D6 (434-442), D30 (1388-1396), 4130.
- Problema: el test prueba `HistoricalFeed` contra `IncrementalFeed`, no contra lo que opere. La politica de ventana y el truncado de los timeframes superiores (por cierre, no por etiqueta) quedarian escritos una vez en tests y otra en la Fase 6.
- Cambio: la funcion de ventana (plan de carga + `now` → limites) va en `engine/feed.py` como funcion pura. `IncrementalFeed` arma los frames re-resampleando el 1m truncado con `FrameCache`/`resample()` reales, no recortando frames ya resampleados.
- Elimina: la duplicacion futura helper/`LiveFeed`; hace que lo probado sea lo que se despacha.
- Costo: paso 13, unas 30 lineas.
- Con esto, el test si prueba la equivalencia, con el limite declarado de 1e-4 de D30. Sin esto, prueba un modelo del vivo.

**V3. `feed.refresh(T)` se llama en el paso 8 del tick, despues de valuar (paso 5) y de `venue.poll(T)` (paso 2).**
- Donde: 3360-3372.
- Problema: en backtest `refresh` no hace nada y el orden da igual. En vivo, o con el `IncrementalFeed`, la valuacion usaria el cierre anterior. El no-op esconde el protocolo.
- Cambio: `refresh` es lo primero del tick; `HistoricalFeed.refresh` guarda `now` y `view(now)` levanta si `now` supera lo refrescado.
- Elimina: una divergencia backtest/vivo que hoy solo veria el paso 23.
- Costo: dos lineas de diseño.

**V4. Vocabulario del simulador dentro de la interfaz definitiva.**
- `Phase` (1757) en todos los eventos y en el contrato de `poll` (1907-1908); el loop ramifica por `phase != CASH` (3348). El orden de verdad ya es `seq`. Cambio: `Phase` privado de `simulated.py`; el loop separa los movimientos de caja por tipo de evento. Un adaptador real no tiene que inventar fases.
- `OrderState.request: OrderRequest` (1814-1815) con `tag` y `attached`. Binance no devuelve eso; el adaptador tendria que cachear en memoria (contra la invariante 4). `OrderTag` "no viaja al exchange" (1776). Cambio: sacar `tag` de `OrderRequest` y `OrderList`; el `OrderPlan` lleva pares (pedido, tag) a `OrderManager.register`; `OrderState` lleva campos planos.
- `VenueFill.reference_price` y `after_gap` (1842-1844): solo existen en el simulador. Cambio: tabla lateral del `SimulatedVenue` (como `counters()`), o definir ahora que valen en vivo.
- `set_leverage` (1910) y `OrderRequest.leverage` (1774): dos canales para lo mismo, y ningun flujo de la seccion 5 llama al primero. Cambio: dejar uno.
- `Venue.transfer` y `VenueTransfer` (1912, 1868): 4137 admite que "ninguna pieza del motor los dispara", y 4136 usa ese mismo argumento para no dejar el metodo de agregar margen. Cambio: sacar el comando y el evento del venue; el evento `Transfer` del libro queda (F3.2 lo pide).
- Costo total: `venue/base.py` antes del paso 12; nada escrito todavia.

**V5. `MarketFeed` (2271-2285) lleva `fine()` y `funding()` como abstractos.**
- Problema: solo los consume el venue simulado, y un `LiveFeed` tendria que implementarlos vacios. El `IncrementalFeed` necesita truncar lo que ve la decision y no lo que ve el venue.
- Cambio: `MarketTape` es un protocolo aparte; `HistoricalFeed` cumple los dos; `MarketFeed` queda con `refresh`, `frames`, `view`, `generation`.
- Elimina: dos metodos abstractos sin sentido en vivo.

**V6. `BarResolution` es un catalogo cuya segunda entrada es el fallback de la primera.**
- Donde: 1951-1959.
- Problema: `BaseBarResolution` equivale a `OneMinuteResolution` sobre una cinta sin `fine`. "Trailing exige 1m" esta escrito tres veces (validacion, `allows_trailing`, rechazo del venue).
- Cambio (junto con B2): la serie de resolucion es dato explicito por instrumento; el venue tiene una sola regla.
- Elimina: un ABC, dos clases, un mapping, un parametro del constructor y un metodo.

**V7. `PctUnit` viaja en tiempo de corrida por algo que es constante de config.**
- Donde: 2354-2367, 2379, 2395, 2531.
- Problema: el apalancamiento es estatico con `fixed_fraction`, y con `risk` la unidad es precio obligada (D28). La traduccion se puede hacer siempre al construir.
- Cambio: traducir una vez en `build_strategy`; las `ExitRule` reciben fracciones de precio.
- Elimina: `unit` y `leverage` de `ExitContext`, de `ExitRule.attached`, de `protection()` y de `SignalStrategy`. La gemela (4254-4258) usa esa misma funcion, sin riesgo de recalcular.

**V8. Dos entradas de catalogo no caben en la firma de su ABC.**
- `TargetWeight(Sizer)` (2419): `Sizer.size(intent: EntryIntent, ...)` es por instrumento, y el rebalanceo autofinanciado acopla todos (`rebalance_targets`, 2567-2569). Ademas `sizing.kind: target_weight` no se puede escribir en ningun YAML: `PortfolioSpec` (2704-2705) no tiene `sizing`, y en `signal` esta prohibido (244).
- `CatastrophicStop(ExitRule)` (2391): `attached(side, leverage, unit, spec)` no recibe los escalones ni el precio de referencia, asi que no puede dar su nivel absoluto.
- Riesgo: una entrada que no cabe termina en un `isinstance` en el llamador.
- Cambio: sacar `TargetWeight` de `SIZERS`; `rebalance_targets` se muda a `risk.py`, que es quien lo llama (5.3, 3418) y quien conoce la comision. Para la escalera, decidir si el nivel viaja en el `EntryIntent` o cambia la firma.

**V9. Dos tipos para la misma identidad, y `Market` definido dos veces.**
- `InstrumentRef` en el libro (2067) y `InstrumentId` en el venue (1626-1629) obligan a convertir en cada evento y en `book.mark`. Cambio: `InstrumentId` a `domain/types.py` (es solo mercado y simbolo); elimina un tipo y una conversion.
- `Market` de `domain` tiene dos valores (1485) y el de `C:\Users\santi\Documents\GitHub\sr-aurum\src\sr_aurum\config\schema.py:19` tiene tres. "El motor lo rechaza" (4141) no dice donde. Cambio: un solo `Literal` y un rechazo explicito.

**V10. El reintento de la compra de rebalanceo tiene dos dueños.**
- Donde: D4.4 (354-362) dice "la cartera la vuelve a pedir"; `OrderManager.on_events` (2468) dice que devuelve "compras de rebalanceo rechazadas"; 5.3 (3423-3427) dice las dos cosas.
- Otros huecos: no hay tope de reintentos. En vivo el rechazo llega sincronico en el ack y en el simulador llega como evento en el tick siguiente; tienen que pasar por el mismo manejador.
- Cambio: la cartera es el unico dueño. El rebalanceo no se da por hecho hasta que las compras llenan, y mientras tanto vuelve a emitir el `TargetWeightsIntent` con la caja real.
- Elimina: una responsabilidad de `OrderManager` y un camino especial.

**V11. "Un stop dispararia al instante" esta escrito dos veces.**
- Donde: `exits.combine` contra el ultimo cierre (2399-2401, 983-989) y `validate_order_list` contra `last_price` (1923-1924).
- Riesgo: si difieren en el borde (estricto o no), un stop pasa la decision, el venue lo rechaza y "la lista vieja sigue vigente" en silencio.
- Cambio: un predicado en `venue/base.py` que usan los dos.

**V12. Alias `dca` → `ladder`: sacarlo.**
- Donde: 2692-2695.
- Problema: existe para un solo caso de rechazo (`C:\Users\santi\Documents\GitHub\sr-aurum\tests\test_backtest.py:1405`) y no logra su fin. Ese test construye `StrategySpec(entry="dca")` fuera del `pytest.raises` (linea 1415). Con el alias, un `"ladder"` suelto tendria que ser config valida sin escalones ni stop catastrofico, y el mismo parrafo dice que `ladder` exige ese stop (2700).
- Cambio: el texto suelto valido es solo `"single"`; la escalera es siempre el objeto `EntrySpec`; ese caso parametrizado pasa `entry={"kind": "ladder", ...}`. El motor semilla lo rechaza igual (`src\sr_aurum\backtest\simple.py:219`).
- Costo: una linea de test (hoy esta en "no se tocan": necesita el OK de Santi), menos un validador y `test_legacy_dca_text_maps_to_ladder`.

**V13. Trabajo por corrida que es por carga.**
- `HistoricalFeed.__init__` verifica que cada vela base sea el agregado de sus 2,64 millones de minutos (2289) en cada `run`.
- `engine.backtest.run` carga `SpecBook` y `CostBook` de YAML en cada `run` (3286-3288), con E/S escondida.
- Cambio: verificar al construir `InstrumentData`; `run(spec, data, *, specs, costs)` con lo ya cargado.

**V14. Menores, mismo criterio.**
- `sizer_key: str` (2532): indireccion por string entre dos objetos que arma el mismo composer. Indexar los sizers por `strategy_id`.
- `max_complements` esta en `RiskManager` (2446) pero los complementos los emite `OrderManager` (312-316).
- `entry_buffer_bps` y `rebalance_buffer_bps` estan bajo `venue:` en el YAML (3263-3264) y son del riesgo (2445). El vivo tambien los necesita.
- `FundingPricing` (1965-1969) y los calendarios no tienen mapping nombre → clase: terminan como `if` en el composer.
- Dejar escrito que todo catalogo se indexa con `[]` y falla con la lista de claves validas (como `src\sr_aurum\config\loader.py:68`). Sumar un test de inventario: cada `Literal` del schema tiene su entrada en el catalogo y al reves.
- `FixedWeights` es `FilteredWeights` sin `when`; `Quarterly` y `Monthly` son una clase con parametro.
- `SignalExit(ratchet_offset_pct | None)` (2390) son dos comportamientos por un `None`.
- `build_cash_schedule` (2269) esta en `feed.py` y es composicion de backtest.

## Contratos, frentes y contradicciones

**7.2 literal:** ningun archivo se repite entre frentes de una misma tanda. Verificado en las tandas 1, 3 y 5.

Lo que no cierra:

| # | Que | Donde | Efecto |
|---|---|---|---|
| C1 | `Intent` y sus variantes estan en `engine/strategies.py` (2510), que se crea en el paso 22. Los usan `risk.py` y `orders.py` en el paso 20 (2447, 2468). 7.3 dice que los escribe el frente I, que no tiene ese archivo | 3825, 3861, 3898 | Un paso usa un archivo que se crea despues. Definirlos en un modulo del frente I |
| C2 | `PreparedSignals` no esta definido. `MarketFeed` no tiene metodo para recibirlo y `MarketView.signal` lo necesita desde el paso 13. `WeightRule.weights(ctx, signals: PreparedSignals)` lo recibe directo al decidir | 2523, 2548, 3308 | Falta contrato en el paso 13. Si trae arreglos, es un canal a `t+1` por fuera de la vista |
| C3 | `MarketTape` esta en `venue/simulated.py` (1976, paso 14, frente H), pero 7.3 dice que lo escribe el paso 13 | 3897 | Decidir donde vive: `domain/series.py` o un archivo del paso 12 o 13 |
| C4 | `LoopOutcome` no tiene campos. El motivo y los precios de referencia de un `RoundTrip` no estan en el `Fill` del libro; salen del `OrderTag` y del `VenueFill`. No esta dicho por donde llegan a `build_result` | 2584, 2658, 3899 | I y J suponen cada uno por su lado; se ve en el paso 22 |
| C5 | `ExitAction = MoveStop, MarketExit, Hold` (2374). La seccion 10 item 23 pide recolocar el take profit de la escalera al cierre "por el catalogo de salidas" | 4259-4263 | Falta una accion en un contrato congelado |
| C6 | El paso 23 prueba "una cartera" e inventaria reglas de peso, calendarios y tramos, que nacen en el paso 25. El frente K no tiene `tests/test_engine_lookahead.py` | 3616, 3619, 3832, 3863 | Orden imposible o lista de archivos incompleta |
| C7 | El frente K necesita tocar `risk.py` (`TargetWeightsIntent`), `orders.py` (rechazo del rebalanceo) y `loop.py` (el `DecisionContext` no trae los aportes del tick, y `on_deposit` los necesita). Ninguno esta en su lista ni en el paso 20 | 3863, 3418-3427, 2503-2508 | Sumarlos a K (no chocan con L) o resolverlo en los pasos 20 y 22 |
| C8 | `test_partial_fill_and_complement_change_average_price` y `test_exit_complements_until_flat` estan en el grupo del venue (paso 17, frente H), pero el complemento lo emite `OrderManager` (frente I) por el loop (paso 22) | 3598, 3600, 3822 | No se pueden escribir en la tanda 3 tal como estan |
| C9 | `engine/orders.py` no tiene archivo de test asignado | 3825, 3861 | |
| C10 | `test_run_spec_validates_data_and_caps` esta en el paso 8 (frente D), y necesita `InstrumentData` y el `SpecBook` | 3652 | Ver V1 |
| C11 | "`resolve()` no cambia" (2716) contra "`direction: short` deja `buy` y `sell` opcionales" (2701-2703): `loader.py:84` hace `trees["buy"]` | | `KeyError` con un corto solo |
| C12 | `fill_role(..., flat_after)` usa `OrderManager.is_flat(strategy_id, instrument, spec)`, que no recibe el fill. El `OrderManager` se actualiza en el paso 4 del tick, despues de traducir en el paso 3 | 2472-2474, 2489-2496, 3348-3359 | Tiene que ser una funcion pura de (posicion antes, fill, spec) |
| C13 | "`domain` no importa nada del proyecto" (1464) contra `ExactBars.from_scaled_frame(frame, timeframe)` (1596), que necesita `data.timeframes`, y 1475-1476 | | |
| C14 | La regla del tercio "en dos lugares" (650) contra una tercera en la validacion previa (3294-3295), que ademas necesita un nocional hipotetico para elegir el tramo | | |
| C15 | `is_last` significa "la orden quedo llena" en `VenueFill` (1843) y "ultimo tick" en `Tick` y `DecisionContext` (2240, 2508) | | Renombrar uno |
| C16 | `tests/test_domain_series.py` (3804) y `tests/test_ledger_journal.py` (3806) no estan en la lista de la seccion 6 (3487-3502) | | |
| C17 | Ciclo interno probable: `strategies.py` registra el `kind` de cartera (3832) y `portfolio.py` importa `Strategy`; `risk.py` importa `portfolio.rebalance_targets` (5.3). El grafo interno de `engine` no esta escrito | | |

**Riesgo de integracion tardia** (ademas del que 7.3 ya declara):
- H con I: la semantica de `attached`, `close_position`, reemplazo y motivo en el tag se une recien en el paso 22.
- I con J: C4.
- La cartera esta repartida entre los pasos 20, 22 y 25: C7.

**Mitigacion barata:** en el paso 12 o 13, una transcripcion fija en tests (entrada con proteccion adjunta → fill → stop movido → fill de la pata) como secuencia de `OrderRequest` y `VenueEvent`. H la tiene que emitir y I la tiene que consumir, cada uno en su frente.

**7.4:** el orden fijo no deja pasos sin insumos, salvo C1, C2, C3 y C6.

## Decisiones del agente que Santi no vio

| Decision | Opinion |
|---|---|
| Regla 4 de D7 (lo que entra en el recorrido no toma ganancia en esa vela) | Es simulacion y vive en el venue: correcto. Hace falta para la escalera a medio llenar. A 1 minuto el efecto es minimo. Dejarla |
| `floor_miss` tambien en C | Coherente: una sola regla en `combine`, codigo compartido. Que Santi vea el caso: toca 106, cierra en 102,5, el stop iria a 103 → vende a mercado. La alternativa es bajar al escalon que si queda debajo del cierre |
| Toda proteccion como `OrderList`, tambien en USD-M | Abstraccion correcta: es "el grupo de proteccion de una posicion", no un OCO fingido. A USD-M le cuesta una cancelacion. Elimina una rama por mercado. Condicion: B1 |
| Comision en BNB a costo de la tenencia, sleeve `cuenta` | La contabilidad es del `ledger-auditor`. Estructura: valuar a costo evita depender de un precio de BNB. Es camino sin productor en las Fases 2 y 3 (el venue simulado nunca lo emite). `cuenta` es un nombre reservado: una constante en un solo lugar, y el `RunSpec` rechaza un sleeve de usuario con ese nombre |
| `account.wallets`, sin transferencias | Bien como dato de config. Consecuencia: `Venue.transfer` queda sin llamador (V4) |
| Compra de rebalanceo rechazada y vuelta a pedir, colchon de 10 bps | Es decision y esta en codigo compartido. Falta dueño unico y tope (V10). Alternativa mas simple para que Santi la vea: vender en `T` y comprar en `T+1` con la caja real (sin colchon, sin rechazo, sin reintento; cuesta una vela de caja ociosa y mueve la comparacion de 6.4) |
| La regla del tercio no se aplica a 1x | Razonable: spot no liquida, y en un perpetuo largo a 1x `LP` es 0. Que quede como una condicion en `margin.py`, no como dos `if leverage > 1` (schema y riesgo) |
| Alias `dca` → `ladder` | Sacarlo (V12) |
| Reproduccion real con `fraction: 0.5` | Sirve para la lista de trades. Pero el equity sobre datos reales no se compara en ninguna pasada (3731-3733). Sugerencia: comparar el retorno neto por trade (`RoundTrip.net_return`), que no depende del tamaño. El criterio de fondo es del `strategy-validator` |

Otras que conviene que vea:
- El fallback de resolucion (B2).
- `sizing` por defecto `fixed_fraction` con `fraction: 1` (2689-2690): bien para reproducir, pero como default en vivo es todo el sleeve.
- `liquidate_at_end` por defecto segun el tipo de estrategia (D14).
- La entrada abandona el remanente tras 3 complementos y la salida complementa sin tope (D4.2).

## NO TOCAR

- **`venue/margin.py` compartido por riesgo y venue simulado** (1693-1697), y `attached_level` y `validate_order` con una sola copia. Es el patron correcto.
- **`engine/translate.py`.** Un solo lugar puro para venue → libro. Sin el, el loop tendria la cadena de tipos adentro.
- **`Reconciler` inyectado con una sola implementacion hoy.** Elimina la rama por modo del loop, y la segunda implementacion esta en el roadmap (Fase 5). Lo que la Fase 5 necesite de mas (ordenes abiertas, operaciones) entra ampliando `AccountSnapshot`, sin tocar la llamada.
- **`AdjustmentPolicy` con una sola entrada.** Misma razon. La firma `admit(adjustment, book)` es una apuesta sobre la Fase 5, pero rechazar fijo en `Book` obligaria a reabrir el libro.
- **`AssetBook` en vez de un `dict`.** Existe para no ofrecer `.get(activo, default)`.
- **`domain/types.py` y `domain/account.py`.** Chicos, y son lo que deja a libro y venue sin conocerse.
- **`engine/twin.py` y `run_pair`.** Transformacion pura de config mas reporte. No es decision.
- **Decision al cierre de vela base para B, C y trinquete, con el extremo "tal cual"** (D18, D4.1). Es lo que el vivo puede hacer igual.
- **Dos escalas y descenso perezoso en el venue.** `MarketView` no expone el minuto, y el escaneo `test_decision_code_cannot_reach_raw_bars` esta bien ubicado. No filtra futuro a la decision, salvo C2.
- **`FillModel` y `FundingPricing` como catalogos de dos entradas.** Polimorfismo real.
- **`match` sobre la union cerrada de `Intent` en `risk.plan` y de `ExitAction` en `combine`.** Un solo lugar, auditable. Volverlo polimorfico meteria construccion de ordenes en las intenciones.
- **`Side.adverse` y `Side.favorable` como nombre de columna.** Es clave de dato (`KeyError` si falla), igual que en `backtest/position.py`. Un segundo `Side` se justifica: el viejo lleva `liq_pct` en `float`.
- **`risk` heredado derivado a `exits`.** El pre-registro no se puede editar; es una funcion y da error si vienen los dos.
- **`Tick.is_last` y `liquidate_at_end`.** Es una rama por modo disfrazada, muerta en vivo. Las alternativas duplican orquestacion en el composer, que es peor. Condicion: dejar escrito que `WallClock` nunca lo emite.
- **La lista de proteccion limitada a una pata adversa y una favorable.** Minimo comun entre spot y USD-M; evita una rama por mercado.

## Respuesta corta a los nueve puntos

1. **Grafo:** cierra a nivel de paquete. Detalles en C13, C17 y V9. Nadie conoce a quien no debe, salvo C2.
2. **Invariante 6:** el venue no decide. Fuera de lo compartido quedan B1, V1 y V2. Ramas por modo escondidas: `is_last` (aceptada), `phase != CASH` (V4) y el `refresh` vacio (V3).
3. **Catalogos:** bien en salidas y modelos de fill. Sobran `BarResolution` (V6) y `PctUnit` en tiempo de corrida (V7). No caben `TargetWeight` y `CatastrophicStop` (V8).
4. **Interfaz definitiva:** implementable con emulacion. No es definitiva mientras falte B1 y tenga lo de V4.
5. **Tamaño:** cada modulo nuevo se gana el lugar, salvo el alias (V12) y los metodos sin llamador (V4).
6. **Dos escalas e `IncrementalFeed`:** bien ubicadas; la equivalencia se prueba de verdad solo con V2 y V3.
7. **Frentes:** sin archivos repetidos; contratos incompletos (C1 a C8).
8. **Decisiones del agente:** tabla de arriba.
9. **Contradicciones:** C1 a C17, V1, V10, V12.

En una linea, sobre la arquitectura: con un loop que solo marca cierres de vela base, todo el mantenimiento de la proteccion entre ticks cae en el adaptador. Es aceptable mientras el adaptador no elija nada (B1).

## No verifique

- Ningun hecho de Binance: tipos de pata de un OCO de spot, `closePosition`, trailing en spot, reemplazo de listas. Lo que digo de eso sale del propio diseño y de mi conocimiento, sin red.
- La contabilidad: asientos, invariantes I1 a I6, redondeos. Es del `ledger-auditor`.
- Las mediciones de 8.2 y los numeros de D8.
- `docs/ROADMAP.md`, `docs/research/REPOS_EXTERNOS.md` y el reporte v0.1 del `ledger-auditor`: no los lei.
- El codigo existente lo lei solo en lo que el diseño toca: `config/schema.py`, `config/loader.py`, `pipeline/warmup.py`, parte de `data/resample.py`, firmas de `research/holdout.py` y `rules/rule_classes.py`, `backtest/simple.py:219`, `tests/test_backtest.py:1395-1420`.
- V12 (el alias no cumple su fin) y C11 son lectura del codigo, no ejecucion.

**Confianza: MEDIA.** Alta en las contradicciones internas y de frentes, que se verifican en el texto. Media en B1 y V4, que dependen de como se comporte Binance de verdad.
