# Reporte de diseño, research exploratorio, paso 9e, v0.1

> Transcrito por el PM desde la respuesta del agente, textual.

Gate: design-reviewer (Opus). Rama `exploratorio-post_fase_1`, HEAD `0114dac`,
acotado al diff `99af2e2..HEAD` de `src/sr_aurum/backtest/` y
`src/sr_aurum/research/` (y sus tests). Pedido: si B1, B2 y B3 del reporte de la
tanda 1 quedaron cerrados contra el código, y si algo nuevo bloquea la tanda 2.

---

# Gate design-reviewer, paso 9e (diff 99af2e2..HEAD, rama exploratorio-post_fase_1)

## Veredicto: APROBADO CON PENDIENTES

Los tres bloqueantes quedaron cerrados en el código: B1 entero, B2 en lo que pedía el plan y B3 casi entero. Nada de este diff bloquea G. Quedan dos pendientes con un punto concreto donde tienen que estar hechos:

- **P1, antes de H1:** contar los eventos de funding aplicados y medir los huecos de funding con la misma regla de ventana que usa `funding_by_candle`.
- **P2, antes de H2:** escribir en `decision.py` la regla "la familia lleva la prioridad de la mejor de sus dos variantes".

Ninguno de los dos toca un criterio ni el GO. Por eso no los marco BLOQUEANTE. Pero los dos son lógica que, si no se hace antes, va a terminar escrita por un script.

Corrí `tests/test_backtest_position.py`, `test_backtest_metrics.py`, `test_research_decision.py` y `test_backtest.py`, y salieron con exit 0. No corrí la suite completa, como pediste. Tampoco corrí nada sobre los cambios que propongo, porque son razonados y no escribí código.

## Cada bloqueante, contra el código

### B1: cerrado

- **Las siete tablas ya no están.** No quedan `_REASONS` ni `_LAST_ROW_EXTREME` en `position.py`, `_EXIT_AT_OPEN` ni `_LAST_ROW_KEEPS_EXTREME` en `simple.py`, `_FILL_AT_CLOSE` en `metrics.py`, ni las cuatro tablas de `tests/helpers_backtest.py`.
- **Todos leen el catálogo único**, `REASONS` y `exit_fill_time` en `/home/user/sr-aurum/src/sr_aurum/backtest/position.py:124` y `:134`:
  - `simple.py:467` y `:474`
  - `metrics.py` (`trade_profile`)
  - `helpers_backtest.py:146-184`
  - `validate_trade` en `position.py:293` y `:355`
- **Un motivo desconocido falla siempre.** Da `KeyError` o `ValueError` explícito, nunca un default.
- **Hay un test que fuerza la coherencia.** `test_every_reason_in_catalog_builds_a_valid_trade` (`test_backtest_position.py:700`) obliga a definir las dos propiedades si alguien suma un motivo.

**El trato especial de `end`** (`position.py:351` `is_close[-1] = reason == "end"`, `helpers_backtest.py:164`, y además `metrics.py:442` en `side_fractions`) no es un resto de las tablas. Es una tercera propiedad del motivo, distinta de las dos que tiene el catálogo: "la posición sigue abierta al cierre de la vela de salida", o sea que el precio de salida es el cierre real y esa vela cuenta como vela en posición.

- Hoy la usan tres lugares en tres archivos, y coinciden.
- Solo divergirían con un motivo nuevo que llene al cierre, por ejemplo una salida por tiempo, y la tanda 2 no agrega ninguno.
- Está bien así para el exploratorio (ver NO TOCAR).
- Los filtros `t["reason"] != "end"` (`metrics.py:163`, `simple.py:539`) son otra pregunta, "es un cierre forzado y no un resultado de trade", y se quedan como están.

### B2: cerrado en lo que pedía el plan

- **Regla única.** `funding_by_candle` (`position.py:183`) es la regla de en qué vela cae un evento. `funding_path` la usa (`position.py:256-257`) y la pasiva de `timing_excess` también (`metrics.py:492-498`).
- **La estrategia y su pasiva cobran igual.** Usan el mismo `searchsorted(side="right") - 1` sobre las mismas etiquetas. Las etiquetas de cada camino son un subconjunto contiguo de `index`, y `side_fractions` lo verifica. El intervalo es semiabierto en los dos lados. En la última vela, el `end` del trade (`exit_fill_time` con `timeframe_ms`) y el de la pasiva (`index[-1] + _candle(index)`) coinciden siempre que la ventana tenga dos velas adyacentes.
- **No queda un camino para mezclar una pasiva con funding y `with_funding=False`.** El flag es uno solo, y con `with_funding=False` no se leen los eventos. Con `True` y `events=None` da error.

Queda un riesgo afuera de esta función: que el runner le pase a `run_backtest` una serie y a `timing_excess` otra, por ejemplo una vacía por error en un perpetuo. Ver NO TOCAR: se cubre en el test de integración de H1, no con código.

### B3: cerrado, salvo un resto (P2)

- `evaluate_small`, `priority`, `would_pass_without_funding` y `side_measurable` existen con las firmas aprobadas (`decision.py:589`, `:625`, `:658`, `:677`).
- Están testeadas.
- No tienen defaults silenciosos: `priority` busca con `[...]` sobre un `estado` ya validado por `SmallResult.__post_init__`.

Falta una regla de la sección 5 que el reporte iba a tener que escribir solo. Ver P2.

## BLOQUEANTE

Ninguno.

## VALE LA PENA

**P1, hacer antes de H1. La regla de la ventana de funding queda partida y el runner va a escribir una tercera copia.**

- **El problema:** `funding_by_candle` devuelve **sumas de tasas por vela**. De ahí no sale la "cantidad de eventos aplicados" que pide 1.3: dos o tres eventos caen en la misma vela en 1d, y un evento de tasa 0 no se ve. Tampoco sale el control de "más de 8 h 5 min sin evento", que necesita los timestamps.
- **Lo que va a pasar:** el runner va a filtrar por su cuenta `(t >= index[0]) & (t < index[-1] + vela)`. Esa sería la tercera copia de la regla. Hoy ya hay dos: la máscara en `position.py:205` y el prefiltro `held = events[events.index >= t_in]` en `position.py:256`.
- **El riesgo:** que el control de cobertura mire una ventana corrida en una vela respecto de los eventos que se cobran de verdad. Es justo el tramo en silencio con funding cero que esa regla existe para evitar.
- **La propuesta:** `funding_events_in(events, start, end) -> pd.Series`, pública en `position.py`, con el semiabierto `start <= t < end`, el `DatetimeIndex` y las tasas finitas.
  - `funding_by_candle` la usa para su máscara.
  - `funding_path` la usa en lugar de su prefiltro.
  - El runner hace `len(...)` para contar y `.index.diff()` (con los bordes) para medir el hueco.
- **Lo que elimina:** la doble expresión del intervalo en `position.py:205` y `:256`, y la copia que todavía no se escribió en `scripts/exploratorio/run.py`.
- **Costo:** un archivo de código (`position.py`, sin cambiar ninguna firma existente), unos tres tests en `test_backtest_position.py` (el semiabierto, la vacía y el conteo con dos eventos en una vela) y una línea en 2.1. El 8 h 5 min puede quedar en el runner, pero sobre esta serie.
- **Nota sobre la duración de la vela:** el runner va a necesitar el cierre de la ventana, y `_candle` es privado en `metrics.py`. Que lo saque de `timeframe_ms(base_tf)`, igual que `simple.py:282`.

**P2, hacer antes de H2. Falta "la familia lleva la prioridad de la mejor de sus variantes" (sección 5, fila "Variantes").**

- **El hueco:** no hay función para esta regla, así que `report.py` tendría que ordenar las prioridades por su cuenta.
- **La trampa:** `PRIORIDADES` (`decision.py:150`) está en el orden de las filas de la tabla, `(alta, baja, media, se cae)`, no en orden de rango. Un `min(..., key=PRIORIDADES.index)`, que es lo natural, elige "baja" antes que "media", y eso está mal.
- **La propuesta:** `family_priority(por_variante: Mapping[str, str]) -> str` en `decision.py`, con el rango explícito alta > media > baja > se cae y `ValueError` si recibe una prioridad desconocida o una variante fuera de `VARIANTES`.
- **Lo que elimina:** el `max` u ordenamiento que el reporte escribiría sin tests, y que el orden de `PRIORIDADES` se pueda leer como rango.
- **Costo:** un archivo, unas 10 líneas, más tres o cuatro casos en `test_research_decision.py` ("media" contra "baja", una sola variante, una desconocida) y una línea en 2.1.

## NO TOCAR

- **El `== "end"` de `position.py:351`, `helpers_backtest.py:164` y `metrics.py:442`.** Llevarlo a un tercer campo de `ExitReason` (por ejemplo `holds_to_close`) solo mueve la comparación al catálogo: hoy no elimina ninguna rama que pueda divergir, porque no hay ningún motivo nuevo en vista. Va junto con la mejora c, en la Fase 4, cuando aparezcan salidas por trailing o por tiempo.
- **`REASONS` como dict de dataclass frozen, y no subclases.** Los motivos solo tienen datos, no comportamiento. Unas subclases agregarían una capa sin sacar ningún `if`.
- **`exit_fill_time(trade, candle)`, que recibe un dict.** `simple.py:474` y `helpers_backtest.py:184` arman un dict de dos campos para llamarla. Es un poco torpe, pero la firma está aprobada en 2.1, y cambiarla por `(reason, exit_time, candle)` no saca ninguna rama.
- **`_compute_stats` (`simple.py:539`), que recalcula los netos para best y worst con su propio `!= "end"`.** `stats` solo lo leen los tests del motor, y sumar best y worst a `trade_stats` cambiaría su contrato de 2.1. `simple.py`, que ahora importa `metrics.py`, no forma ciclo.
- **`passive_log_returns`, pública.** Es una segunda vía para armar una pasiva por fuera, pero `timing_excess(side="long", with_funding=False)` ya cubre "L_comprada sin funding" (1.5). Sacarla del contrato no elimina ninguna rama. Basta con revisar en H2 que `report.py` no la llame.
- **Un guard en `timing_excess` que compare los eventos con el funding de los trades.** Agregaría una rama sin quitar ninguna. Lo correcto es que el runner tenga una sola variable de eventos para `run_backtest` y para `timing_excess`, y que el test de integración de H1 lo verifique: un perpetuo con eventos tiene que dar la misma pasiva que la calculada a mano.
- **Las dos fuentes de la duración de la vela**, `timeframe_ms` en `simple.py:282` y `_candle(index)` en `metrics.py:129`. Ya estaba así antes de este diff, y coinciden en toda ventana real.
- **`trade_marks`, `deflated_sharpe` y `compound_discount_rate`.** `trade_marks` elimina una copia de la fórmula de M2. Las otras dos son puras e informativas, sin indirección. El doble barrido de eventos por trade en `funding_path` cuesta lo mismo que nada: unos 6.500 eventos por trade.

Confianza: ALTA.
