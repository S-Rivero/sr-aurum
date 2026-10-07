# Reporte de diseño, research exploratorio, cierre de la tanda 1, v0.1

> Transcrito por el PM desde la respuesta del agente, textual.

Gate: design-reviewer. Rama `exploratorio-post_fase_1`, HEAD `b483355`, rango
`57f6c20..b483355` (pasos 1b a 9). Pedido por la sección 6.1 del plan
(`docs/research/EXPLORATORIO_DISENO.md`).

---

## design-reviewer: tanda 1 del exploratorio, rama `exploratorio-post_fase_1`, HEAD b483355 (rango 57f6c20..b483355)

**No es REDISEÑO.** El motor se partió bien y una sola vez. `simple.py` no tiene un equity propio: usa `equity_curve` de `position.py` para el equity de la corrida y para detectar la ruina (`_ruin`, simple.py:498). El loop `_simulate` no pregunta por el lado en ningún `if`: el lado entra solo como `leg.side.sign`, `bars[leg.side.adverse/favorable]` y `side.liq_pct`. El corto entró como catálogo y F4.13 lo puede levantar.

El problema está en otro lado: varias reglas chicas que no son ni el equity ni el lado quedaron repartidas en tablas paralelas, y dos de ellas están por duplicarse en los scripts de la tanda 2, que no tienen tests.

---

### BLOQUEANTE

**B1. La hora del fill y lo que lleva la última fila según el motivo están en 4 archivos, y dos de las tablas caen en defaults opuestos.**
- `/home/user/sr-aurum/src/sr_aurum/backtest/position.py:108` `_REASONS` y `:112` `_LAST_ROW_EXTREME`.
- `/home/user/sr-aurum/src/sr_aurum/backtest/simple.py:118` `_EXIT_AT_OPEN` (lo usa en `:477` para el `t_out` del funding) y `:442` `_LAST_ROW_KEEPS_EXTREME`.
- `/home/user/sr-aurum/src/sr_aurum/backtest/metrics.py:95` `_FILL_AT_CLOSE` (lo usa en `:506` para la duración).
- `/home/user/sr-aurum/tests/helpers_backtest.py:22-23` `_EXIT_AT_OPEN` / `_EXIT_INSIDE` y `:180`.
- **Por qué bloquea:** `simple.py` pregunta `reason in _EXIT_AT_OPEN`, si no, al cierre. `metrics.py` pregunta `reason in _FILL_AT_CLOSE`, si no, a la apertura. Las dos tablas son complementarias, así que un motivo nuevo cae en defaults opuestos en cada una. El candidato natural es un trailing en la Fase 4, lo mismo que mató a Aurum. Ese motivo se cobraría el funding como un fill al cierre y se mediría como un fill a la apertura, sin ningún error.
- `validate_trade` solo controla en una dirección. Si `position._LAST_ROW_EXTREME` permite el extremo en una razón donde el productor escribe `exit_price`, pasa igual.
- Además, si "eventos de funding aplicados" (1.3) quiere decir "los que cobraron los trades", el runner va a necesitar `t_in`/`t_out` y escribiría una tercera copia de la hora del fill.
- **Cambio:** un solo catálogo en `position.py`, `REASONS: dict[str, Reason]` con `fills_at_open: bool` y `last_row_extreme: frozenset[str]`, más `exit_fill_time(trade, candle) -> pd.Timestamp`. Se indexa con `REASONS[reason]`, que da `KeyError` si el motivo no existe, nunca un default.
- **Qué elimina:** 7 tablas pasan a 1, y desaparecen las dos ramas de "pertenece o default".
- **Costo:** 3 módulos (`position.py`, `simple.py`, `metrics.py`) más `helpers_backtest.py`, que según 2.1 no se toca después de la tanda 0, así que necesita una excepción del PM. Ningún assert existente cambia; se suma un test de `exit_fill_time`. Es una extensión del contrato de 2.1, no un cambio de firma.

**B2. Repartir los eventos de funding entre las velas no tiene dueño, y el runner lo va a escribir por segunda vez.**
- `funding_path` (`/home/user/sr-aurum/src/sr_aurum/backtest/position.py:172`) asigna cada evento a la última vela con etiqueta menor o igual (`searchsorted(side="right") - 1`).
- `passive_log_returns` (`/home/user/sr-aurum/src/sr_aurum/backtest/metrics.py:369`) recibe `funding_by_candle` ya armado por quien llama. Ninguna función del repo lo arma: los tests lo hacen a mano con eventos que caen justo en una etiqueta (`/home/user/sr-aurum/tests/test_backtest_metrics.py:536-537`). El runner 11a, sin tests, va a escribir su propia regla.
- El exceso de timing decide los criterios 1 y 3. Si el runner usa otra regla (por ejemplo, asigna por la hora de cierre de la vela), la pasiva y la regla cobran el funding en velas distintas y el criterio se mueve sin que nadie lo vea.
- **Cambio:** `funding_by_candle(events, labels) -> np.ndarray` en `position.py`. `funding_path` pasa a ser `cumsum(funding_by_candle(events[inside], labels) * opens / entry_price)`, que es la misma cuenta.
- **Qué elimina:** la segunda copia de la regla antes de que nazca.
- **Costo:** `position.py` y el docstring de `metrics.py`, más uno o dos tests. Es una extensión del contrato de 2.1 y la tiene que aprobar el PM antes de H1.

**B3. La decisión de las chicas y la etiqueta "pasaría sin funding" no tienen firma, y van a caer en un script sin tests.**
- `/home/user/sr-aurum/src/sr_aurum/research/decision.py:182` `min_trades_small` y `:175` `min_side_trades`: `Thresholds` los valida pero ninguna función los lee.
- La regla de las chicas de la sección 5 (es medible con 20 trades en tendencia y 30 en el resto; pasa si la suma del exceso es mayor que cero; no es medible si ninguna llega), la tabla de prioridad (grandes por chicas) y "pasaría sin funding" (solo en la variante `long`: no pasa con funding y pasa sin él) son lógica de decisión con umbrales.
- La sección 2 del plan dice "Los scripts no tienen lógica de decisión", pero hoy el único lugar que queda para esas reglas es `report.py` (11b, relajado y sin tests), y quizás `calibrate.py`.
- **Es un hueco de contrato, no algo que esté bien así.** La condición `variante == "long"` de "pasaría sin funding" es justo la que se olvida en un script.
- **Cambio:** en `decision.py`, `evaluate_small(excess, n_trades, familia, th) -> estado`, `priority(pasa_grandes, estado_chicas) -> str` y `would_pass_without_funding(variante, rows_con, rows_sin) -> bool`.
- **Qué elimina:** que la lógica se copie entre el reporte y la calibración, y los dos campos muertos de `Thresholds`.
- **Costo:** `decision.py` y `test_research_decision.py`. Extiende 2.1, así que va al PM antes de que arranque H2.

---

### VALE LA PENA

**V1. `adverse_drawdown` vuelve a escribir la fórmula de marca de M2.** No es un motor paralelo, pero es una segunda copia de la aritmética del equity.
- La marca está en `/home/user/sr-aurum/src/sr_aurum/backtest/metrics.py:284` y en `position.py:380`. El avance del equity trade por trade está en `metrics.py:274-288` y en `position.py:357-391`.
- **Cambio:** `trade_marks(trade, prices, equity, cost, exposure, *, with_funding=True) -> np.ndarray` en `position.py`. `equity_curve` lo llama con `path["close"]` y `adverse_drawdown` con `path["adverse"]`.
- **Qué elimina:** una copia de M2.
- **Costo:** 2 archivos; ningún test cambia (`test_backtest_metrics.py:209-270` cubre los dos).
- No bloquea porque la métrica es informativa y el test de `:257-270` ya aserta que el DD adverso es mayor o igual que el DD al cierre.

**V2. `BacktestResult.stats` es una segunda implementación de métricas.**
- `/home/user/sr-aurum/src/sr_aurum/backtest/simple.py:511-539` calcula el DD con signo negativo, contra el positivo de `metrics.max_drawdown`, y un `win_rate` que vale `0.0` sin trades, contra `nan` en `trade_stats`.
- El plan dice que fuera de los tests del motor nadie lo lee. El riesgo de la tanda 2 es que el runner lea `stats["max_drawdown_pct"]` y lo ponga al lado del de `metrics.py`.
- **Cambio:** borrar `stats` y `_compute_stats`. Los tests del motor pasan a usar `metrics.max_drawdown(result.equity)`, `equity.iloc[-1] - 1` y `trade_stats`.
- **Qué elimina:** una implementación de drawdown con el signo invertido.
- **Costo:** `simple.py` y unos 14 asserts de `/home/user/sr-aurum/tests/test_backtest.py` (líneas 199 a 1439); toca un campo de 2.1, así que va al PM.
- El mínimo aceptable es que `_compute_stats` delegue en `metrics.py`.

**V3. Qué lados activa cada `direction` y qué árboles lee cada lado está en dos lugares, y en uno es con ramas.** Esto es para antes de F4.13, no para la tanda 2.
- `/home/user/sr-aurum/src/sr_aurum/config/schema.py:95-124`: `if direction == "short"` en spot (`:96`), `if direction == "both"`, que repite la regla de spot (`:107`), y `elif direction == "long"`.
- `/home/user/sr-aurum/src/sr_aurum/backtest/simple.py:111-113`: `_DIRECTION_SIDES` y `_SIDE_TREES`.
- Hoy `direction: short` pasa el schema sin ninguna regla de árboles.
- **Cambio:** `DIRECTION_SIDES` y `SIDE_TREES` pasan a `schema.py`. El validador exige los árboles de los lados activos, prohíbe el resto, y la regla de spot queda en una línea: `"short" in DIRECTION_SIDES[direction]`. `simple.py` las importa y se queda solo con su lista de direcciones soportadas.
- **Qué elimina:** el `if/elif` por dirección, la regla de spot duplicada y la tabla copiada en `simple.py`. De paso se resuelve el doble sentido de "side": hoy `TREE_SIDES` y `rule_tree(side)` lo usan para nombres de árbol, mientras que el `Side` de `position.py` es largo o corto.
- **Costo:** 2 archivos; puede que haya que ajustar los `match=` de `test_config_yaml.py`.

**V4. En `timing_excess`, el par `passive` y el flag `with_funding` tienen que coincidir, y nada lo controla.** Está en `/home/user/sr-aurum/src/sr_aurum/backtest/metrics.py:437-476`.
- Si se pasa una pasiva calculada con funding junto con `with_funding=False`, el exceso de timing sale mal en silencio. Eso afecta el recálculo sin funding, es decir, "pasaría sin funding".
- **Cambio:** `timing_excess` recibe `opens`, `closes` y los eventos (con B2) y arma la pasiva adentro.
- **Qué elimina:** un parámetro que duplica el estado del flag.
- **Costo de cómputo:** despreciable. Medí `timing_excess` en 0,17 s con 637 trades sobre 30.000 velas, y casi todo ese tiempo es su propio `equity_curve`.
- **Costo:** `metrics.py` y unos 6 llamados en los tests; cambia la firma de 2.1. Si se hace B2, conviene hacer las dos cosas juntas.

---

### NO TOCAR

- **El corte `position.py` / `simple.py` y el loop `_simulate`.** Separar ahora el paso 3 (la decisión) en una función `_decide` agregaría una capa sin sacar ninguna rama. Ese corte le corresponde a la Fase 4, en el borde entre reloj y venue.
- **`_ruin` (`simple.py:498`).** Reusa `equity_curve` en lugar de escribir otra fórmula. Recalcular por trade cuesta muy poco.
- **`validate_trade` por cada trade en producción.** Cuesta unos 2 ms por trade y es lo que hace cumplir el contrato.
- **`_DIRECTION_SIDES.get(...)` (`simple.py:217`).** Es un `.get`, pero si devuelve `None` el código levanta `NotImplementedError`. No es un fallback silencioso.
- **`getattr(strategy, tree)` (`simple.py:240`) y `getattr(spec, side)` en `schema.py` y `loader.py`.** Recorren tuplas cerradas, sin default; un nombre mal escrito da `AttributeError`, y `rule_tree` controla la pertenencia antes.
- **`simple.py` importa `sr_aurum.data.timeframes`.** Es un catálogo de constantes que ya se importaba por `pipeline/warmup.py:9`, así que no suma ninguna arista al grafo de dependencias. No está en `FORBIDDEN_NAMES` del test del sello. Pasar la duración de la vela como parámetro sumaría un dato que quien llama tiene que mantener coherente con `base_tf`.
- **`buy_and_hold` (`benchmarks.py:219-220`).** Repite M2 con largo, exposición 1 y sin funding, pero trabaja sobre cierres diarios sin camino OHLC. Armar un trade falso para llamar a `equity_curve` sería indirección. Lo ata `test_buy_and_hold_matches_trade_net_of_the_engine`, aunque solo en el valor final; extender ese test a la curva entera es un cambio de test, no de código.
- **`rebalanced_portfolio`.** El bucle es diario y depende del camino; cuesta muy poco.
- **`passive_log_returns`: las fórmulas por lado y `PASSIVE_SHORT_FLOOR = 0.1` (`metrics.py:86, 410-414`).** Son literalmente las de la sección 4 y se auditan línea por línea. Lo único acoplado es el piso con `SHORT.liq_pct`; sugiero un test de una línea, `PASSIVE_SHORT_FLOOR == approx(1 - SHORT.liq_pct)`.
- **`decision.py`: `FAMILIAS`, `_GOLD_FAMILY` y los tres `if gold`.** H1 es estructuralmente distinta (un instrumento más la validación cruzada); una jerarquía de familias agregaría una capa para un solo caso. La lista cerrada falla fuerte si algo no coincide. `variant_passes` deriva el pase de las filas del tablero, que queda como único artefacto.
- **`plateau.py`.** No duplica nada con `decision.py`: la única regla compartida, `required_neighbors`, se importa. Recalcula `_cells` y `_check_cells` muchas veces, pero con grillas de decenas de celdas no importa.
- **`cagr_at_target_dd`.** Medido en 0,86 s con 637 trades y 30.000 velas; no hace falta optimizarlo.
- **`open_sealed` (`holdout.py:198-203`).** Las dos ramas terminan en un `raise` explícito; un diccionario no sacaría ese `else`.
- **`_sma.py` y `ema_trend_down`.** Siguen el patrón de plugin de referencia y no hay nada que sacar.
- **`BacktestResult` con cuatro campos de señal con nombre.** Pasarlos a un diccionario no saca ninguna rama y cambia el contrato.
- **La exposición validada dos veces (`simple.py:214` y `position.py:344`).** La primera falla antes de calcular indicadores, y M5 pide las dos.
- **`side_fractions` y `timing_excess` con las tuplas `("long", "short")`.** Es el contrato congelado, y `zip(strict=True)` falla fuerte.
- **La duración de la vela sale de tres lugares** (`timeframe_ms` en `simple.py`, `_candle(index)` en `metrics.py` y el parámetro `candle_hours` de `trade_profile`). Unificarla no saca ninguna rama; B1 solo hace explícito el parámetro.

---

### Respuestas al punto 4 (contratos para la tanda 2)

- **`decision.py` sin las chicas ni "pasaría sin funding":** es un hueco real (B3).
- **`BacktestResult` sin la cantidad de eventos de funding aplicados:** depende de qué quiere decir "aplicados", y conviene fijarlo en el paso 10.
  - Si son los eventos de la ventana, el runner los cuenta de la serie que pasa. Es una línea, no duplica nada y no hay hueco.
  - Si son los que cobraron los trades, es un hueco: solo el motor conoce la máscara `inside` de `funding_path`. Hay que sumar `funding_events: int` a `BacktestResult` (no al trade, porque `validate_trade` exige los campos exactos), calculado con esa misma máscara. Si no, el runner escribe la tercera copia de la hora del fill (B1).
- **`simple.py` importa `data.timeframes`:** está bien así (NO TOCAR).
- **Fuera de mi alcance, para que el PM lo tenga en cuenta:** `compound_discount_rate` y `deflated_sharpe` están en 2.1 y no existen. Quedaron como consultas declaradas en los commits 435fa16 y 117582a.

### Sobre la arquitectura, en una línea

El trade como `dict` con claves exactas sirve para el exploratorio. En la Fase 4 conviene que pase a ser un dataclass congelado, y así desaparece el control de claves de `validate_trade`.

### Tests

Corrí los 8 archivos de los módulos revisados (`test_backtest`, `test_backtest_position`, `test_backtest_metrics`, `test_research_decision`, `test_research_plateau`, `test_research_benchmarks`, `test_config_yaml`, `test_holdout_seal`): 477 pasan, sin escribir caché y con el árbol limpio. **No corrí la suite completa** ni probé ninguno de los cambios propuestos: son razonamiento, no código verificado. El script de medición de costos quedó en `/tmp/claude-0/-home-user-sr-aurum/00c98ec6-a9bc-5983-b06e-08df4bf2800c/scratchpad/gate_design/bench.py`.

**Confianza: ALTA** en que los hallazgos existen: leí completas las cinco piezas centrales (`position.py`, `simple.py`, `metrics.py`, `decision.py`, `benchmarks.py`) y lo pertinente del resto. **MEDIA** en que B3 sea bloqueante: depende de si el PM considera la prioridad de las chicas como decisión o como reporte. La sección 5 la escribe como decisión.
