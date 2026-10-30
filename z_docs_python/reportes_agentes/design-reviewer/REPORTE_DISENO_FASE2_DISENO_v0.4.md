# REPORTE design-reviewer: Fase 2, diseño del motor de backtest (v0.4, confirmacion de B5)

_Corrido el 2026-10-14 en la nube sobre 201aad2, contra cbe88d8, antes de construir. Modelo Opus, exigencia alta. Transcripto textual por el PM._

**Veredicto: SÍ, se puede aprobar para construir.** Quedan dos correcciones de una línea cada una (C31 y C32). No bloquean y conviene meterlas en el mismo commit de la aprobación.

Revisé `git diff cbe88d8..201aad2 -- docs/fases/`: los dos archivos del diseño y del historial, completos. Para buscar frases viejas que contradigan lo nuevo, leí además `FASE_2_DISENO.md` tal como queda en 201aad2. Las líneas que cito son de ese commit. No modifiqué nada y no corrí ningún test, porque no hay código del motor.

## REDISEÑO

Ninguno.

## BLOQUEANTE

Ninguno.

## 1. B5, C29 y C30: cerrados

**B5.** `instruments.flat_after_fill(spec, remaining_qty, fill_price)` está en la línea 2806. En USD-M la posición queda plana si y solo si la cantidad es cero; en spot se usa `is_unsellable` al precio del fill.
- La usan el venue simulado con su saldo (3223) y `translate.flat_after`, que dice "No tiene regla propia" (4033-4035).
- Está citada en D7 regla 3 (719), en D29 (1854), en `OrderList` (2928), en 4.2 (4694) y en 5.5.
- El paso 5 la crea y los pasos 15 y 21b la usan.
- El caso de spot con residuo está en `test_linked_entries_cancelled_on_any_flat_and_on_zero_fill_entry` (5487), y el borde del nocional mínimo en `test_is_unsellable_cases` (5425). Desaparece la segunda definición de "plana".

**C30.** D29 (1830-1832) ya no tiene su propia frase sobre el polvo: cuantiza con `quantize_qty` y remite a `flat_after_fill`. `is_unsellable` (2805) queda como la única definición de polvo.

**C29.** El test de B4 ahora usa el complemento de una estrategia de señales diaria (5565).

**La frase de D4.2** (416-423) y su alternativa descartada (436-438) dicen lo que pedí.

**V29.** "Se da vuelta" ya no aparece en ninguna regla de cancelación, y D29 aclara que dar vuelta una posición son dos fills que pasan por plana. Lo único que queda es la línea 1045, que es D9 y no tiene nada que ver con esto.

## 2. B11: no abre una segunda regla ni un despacho nuevo

**La cancelación sigue en un solo lugar.** El rechazo de la protección al llenar la entrada es una causa más de la regla única: en `simulated.py` sigue siendo "en un solo lugar" (3222-3225) y D33 punto 6 lo dice con esas palabras.

**El predicado sigue siendo uno.** Es `would_trigger_immediately`, que ahora lo usan tres llamadores contra el precio del fill (3108-3109). No aparece una segunda condición de "cruzado".

**El camino de reacción ya existía.** "La protección adjunta de una entrada viene rechazada" era el caso 2 de D33. Lo único nuevo es en qué contador se anota la salida, y depende del `RejectReason`, que es un enum. No hay texto de por medio.

**El contador se gana el lugar.**
- Elimina la alternativa, que era aflojar `run_checked` (exigir `unprotected == 0` dejaría de servir) o eximir el caso con una condición en el test.
- No agrega tipo ni campo: es una clave más en `LoopOutcome.counters`, que ya es un `Mapping`.
- En vivo tiene la misma lectura: el `-2021` de Binance llega con el mismo motivo.

**El hueco que podría esconder errores está cubierto por el lado del venue.** Una pata con `offset` rechazada por error caería en el contador legítimo. Lo impide `test_simulated_venue_never_fails_on_purpose` (5536), que acepta un solo rechazo de protección adjunta: una pata con `level` ya cruzada.

## 3. Contradicciones que quedaron

| # | Qué | Dónde | Antes de |
|---|---|---|---|
| C31 | D18 dice que el motivo `unprotected` "en backtest no aparece". Con B11 sí aparece, por una pata adjunta cruzada al llenar. Corregir a: "en backtest, solo por una pata adjunta cruzada al llenar (D33, punto 6)" | Línea 1499 | Paso 13 (`REASONS`) |
| C32 | La fila del frente B en 7.3 lista `is_unsellable` pero no `flat_after_fill`, y los frentes H y 21b programan contra esa función. Hay que sumarla | Línea 5951 | Tanda 3 |

Fuera de esas dos, lo que la pasada tocó es coherente con todo lo que lo cita: D7 regla 1 (707-709), D29, D37 (2286-2288), 5.2 paso 3, las dos filas de 5.5 (5283-5288), `run_checked` (5376-5379), 8.1 y el punto 8.3.

## 4. Si se puede implementar

Sí.
- **Frentes:** `flat_after_fill` nace en el paso 5 (frente B, tanda 1) y la usan los pasos 15 y 21b, que van en tandas posteriores. Ningún archivo pasa a ser compartido entre frentes de la misma tanda.
- **Test de B11:** `test_ladder_initial_fill_past_its_stop_after_a_gap` (5488) está partido en dos: el lado del venue en el paso 15 y el camino por el loop en el paso 22. El paso 22 lo lista (5853).
- **Pendientes:** los VALE LA PENA de las dos rondas quedan en `FASE_2_HISTORIAL.md` §3.4, cada uno con su paso. Están bien ahí: ninguno es duplicación de lógica de decisión ni despacho con fallback silencioso.

## 5. Bloqueantes nuevos

Ninguno.

## VALE LA PENA

Nada nuevo fuera de C31 y C32. Siguen vigentes, anotados para la construcción en §3.4: V26 (antes del paso 19), V27 (paso 20), V28 (21b), V30 y V31.

## NO TOCAR

- **El contador `protection_crossed_at_fill` separado de `unprotected`.** Es lo que permite que la exigencia de cero en `run_checked` siga diciendo algo.
- **Que el contador dependa del motivo de rechazo y no de si la pata tenía `level`.** El test del venue ya acota cuándo puede aparecer ese rechazo; repetir la condición en el `OrderManager` sería una segunda copia.
- **Las dos alternativas descartadas de D33 punto 6** (que el stop cruzado llene en la apertura, o rechazar la protección dejando vivos los escalones). La primera haría distinto el backtest del vivo (invariante 6) y la segunda deja escalones agrandando una posición sin stop.
- **El chequeo doble de `would_trigger_immediately`**: al mandar, contra el último cierre (`validate_order_list`), y al llenar, contra el precio del fill. Es el mismo predicado aplicado en dos momentos, como hace Binance.
- **Lo marcado NO TOCAR en la v0.3**, según la lista de §3.4.

**Qué no verifiqué:** que Binance rechace con `-2021` la protección adjunta cuando la coloca el adaptador después del fill (es de la Fase 4); los números de B11 (35,46%, 91,06), que son del `ledger-auditor`; y el resto del documento fuera del diff.

**Confianza: ALTA.** Todo lo de arriba se verifica en el texto del diff.
