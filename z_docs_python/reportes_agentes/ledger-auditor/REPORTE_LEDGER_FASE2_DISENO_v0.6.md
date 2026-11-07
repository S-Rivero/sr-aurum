# REPORTE ledger-auditor: Fase 2, diseño del motor de backtest (v0.6, confirmacion de D38)

_Corrido el 2026-10-14 en la nube sobre 96354b2, contra d81e58a, despues de la aprobacion del diseño base por Santi. Modelo Opus, exigencia alta. Transcripto textual por el PM._

_Nota del PM: por un error del PM, este agente recibio el encargo pensado para el `design-reviewer` (despacho, duplicacion, frentes) y el `design-reviewer` recibio el del `ledger-auditor`. Cada uno lo dijo y reviso el diff con su propio criterio, mas las preguntas del otro. La revision de estructura esta en `REPORTE_DISENO_FASE2_DISENO_v0.5.md`._

**Veredicto: sí se puede implementar, del paso 1 al 26.** El paso 26b no puede arrancar todavía. Ya esperaba A3 y A4, y además tiene una contradicción que hay que escribir antes (B12): D38 pide comparar en `float` dentro de `engine/`, y el escaneo de `float` lo prohíbe en todo `engine/`. El arreglo es de una línea y conviene hacerlo antes del paso 8, porque ahí se fijan los tipos de `DrawdownBuySpec`.

**Aviso de rol: soy el `ledger-auditor`, no el `design-reviewer`.** El encargo es la confirmación del `design-reviewer` (v0.5). Revisé los puntos que pidieron y sumé la mirada contable. Si el PM lo transcribe como `REPORTE_DISENO_FASE2_DISENO_v0.5`, que deje anotado que lo corrió el `ledger-auditor`, o que lance el `design-reviewer` de verdad. Los dos gates no son intercambiables.

**Qué hice**
- Los commits estaban en local, así que no hice `git pull`: no toqué el working tree.
- Leí `git diff d81e58a..96354b2 -- docs/fases/` entero: el diseño, `FASE_2_CORRECCIONES_DOCS.md`, `FASE_2_RESUMEN.md`, `FASE_2_HISTORIAL.md` y el `README`.
- En 96354b2 leí además lo que el diff no tocó y D38 necesita: `DecisionContext`, `Strategy`, `OrderManagerView.reserved`, el escaneo de `float`, `rules/_drawdown.py`, el grafo de imports y 5.6.
- **No corrí la suite.** No edité ni commiteé nada.
- Los números de línea (L) son de 96354b2.

---

## REDISEÑO

Ninguno.

---

## BLOQUEANTE (solo para el paso 26b; no frena el resto)

### B12. D38 compara en `float` dentro de `engine/`, y el escaneo prohíbe `float(` en todo `engine/`

**Dónde**
- D38 (L2484-2489) y `drop_band(dd: float, drops: Sequence[float])` (L4279): con un nivel fijo, `close / nivel - 1` "en float", y el escalón por una comparación en `float`.
- Pero los `drop` y el `max` fijo vienen de la config como `Decimal`. El YAML de 4.5 los escribe entre comillas (`"0.1"`, `"100000"`), y D16 los hace `Decimal`.
- El escaneo `test_no_float_in_money_paths` (L2693-2701) prohíbe `float(` en "**todo** `engine`" salvo `results`, `metrics` y `segments`. `portfolio.py` y `build.py` no entran en esa excepción.

**Qué pasa:** al llegar al 26b no hay un lugar permitido para convertir. El implementador va a sumar una excepción al escaneo (y debilita el guard de dinero) o va a comparar en `Decimal` contra un `dd` en `float` (y salta `FloatOperation`).

**Arreglo, antes del paso 8**
- En `DrawdownBuySpec`, `drop` y el nivel fijo son **umbrales de decisión, no dinero**: se tipan `float`, como `dd_pct` de la regla `drawdown_below`, y se escriben sin comillas.
- `amount` sigue en `Decimal` (D16).
- `config/` no está en el escaneo, así que no hace falta ninguna excepción.
- Corregir el YAML de 4.5 y decirlo en D38.

---

## Lo cerrado

- **C31.** D18 ahora dice "en backtest, solo por una pata adjunta cruzada al llenar".
- **C32.** `flat_after_fill` está en la fila del frente B de 7.3.
- **V42.** El venue llama a `flat_after_fill` con el saldo total (libre más bloqueado), en `instruments` y en `simulated.py`.
- **Decisión 7.** `PortfolioSpec.market: Literal["spot"]` en el schema, con su test y con el chequeo sacado de `validate_run`. Coherente con "Dónde se valida cada cosa".

---

## Lo que preguntaron

**¿`drawdown_buy` se gana su `kind`? Sí.**
- No vende, opera un solo instrumento y su monto depende de una banda de caída. Eso no cabe en una `signal`, que se dimensiona por fracción y sale por flanco.
- Meterlo en `portfolio` le daría a `PortfolioSpec` dos formas en un modelo, que es justo lo que DM3 evita.
- Los tramos de reserva están bien descartados: son fracciones que se superponen y cada banda pediría dos reglas.
- Reusa sin pieza nueva lo que tiene que reusar: `PeriodCalendar` y `RebalanceBuy(budget=...)`. Entra por el catálogo `STRATEGY_KINDS`, no por un `if`.

**Despacho y ramas: hay una, chica.**
- `max: auto | nivel` es una rama dentro de `prepare`. Además lleva una regla cruzada entre campos: `max_window_days` es obligatorio con `auto` y está prohibido con un nivel.
- Es una unión disfrazada. Ver V43.

**Lógica duplicada entre backtest y vivo: no hay.**
- `prepare` corre igual en los dos (por `IncrementalFeed`).
- `test_incremental_feed_matches_batch` cubre la compra por caída con `max: auto`, con `window="all"` y con `window="warmup"`.
- Sí hay **una comparación escrita dos veces**: `drop_band` (`drops[k] <= max(0, -dd)`) y la regla `drawdown_below` (`dd <= -dd_pct`, L4556).
  - Hoy son equivalentes en `float`, porque la negación es exacta.
  - Pero D38 y la sección 10, punto 18, dicen que "la que vale es la de `drawdown_below`". Con dos copias, alguien va a cambiar `<=` por `<` en una sola.
  - Ver V44.
- El `max(0, -dd)` es una cuenta de decisión, no de dinero: no es un clamp de los que prohíbe la invariante 3.

**El frente K no comparte archivos.**
- K pasa a tener `validate.py` y `test_engine_validate.py`, que nacen en el 21b (tanda 4, en serie, antes).
- L, en paralelo, solo toca `scripts/motor/reproducir_exploratorio.py`, `test_motor_reproduccion.py` y `test_holdout_seal.py`. No se cruzan.
- El 28 pasa a depender del 26b.
- Riesgo de orden: el 28 no puede arrancar mientras el 26b espera a A3 y A4. Si Santi tarda, la tanda 6 queda frenada sin necesidad: el 28 no usa nada del 26b. Conviene que el 28 dependa del 26 y que el 26b quede como rama lateral.

**El guard de look-ahead cubre el kind.**
- `test_every_catalog_entry_is_in_the_lookahead_guard` suma cada `kind` de `STRATEGY_KINDS` y `day` y `week`.
- `test_journal_is_truncation_invariant` lo corre.
- `test_prepared_signals_are_only_read_through_the_view` ya escanea `portfolio.py` desde el 25.

**A3 y A4 (no las resuelvo)**
- **A3 (c)** abre un camino paralelo. El vivo cargaría "toda la historia diaria" en lugar del warmup declarado, que es una excepción a D30 para un solo indicador. `test_short_warmup_is_caught_by_the_live_window` dejaría de valer para esa estrategia. Las opciones (a) y (b) no abren nada.
- **A4 (b)** está descripta como "una rama en `build_cash_schedule`". Se puede hacer sin rama: cada aporte lleva sus pesos por sleeve, por defecto los del `RunSpec`, y un aporte dirigido es `{sleeve: 1}`. Las partes por sleeve ya existen (D15). Además toca `config/run.py` (paso 8) y `engine/cash.py` (paso 13), que no son archivos del frente K: hay que decir quién los toca en la tanda 5.
- **A4 (c)** suma un asiento a 4.2 (o reabre los retiros programados). Eso pide otra pasada del `ledger-auditor`.

---

## Contradicciones con lo que el diff no tocó

1. **"No compra a medias" contra "se achica".**
   - D38 descarta "Comprar lo que alcance", porque "el monto deja de ser el del escalón". `FASE_2_RESUMEN.md` le dice a Santi "no compra a medias ni acumula".
   - Pero D38 (L2504-2505) y `test_drawdown_buy_skips_when_the_sleeve_cash_is_short` dicen que, si otra estrategia del sleeve gasta primero en el mismo tick, `risk.plan` **achica** la compra.
   - Arreglo, a elección:
     - todo o nada, con un dato en el intent (`RebalanceBuy.min_fill: "all"`, no una rama por el origen); o
     - declarar la excepción y corregir el resumen de Santi.
2. **El estado de la instancia.**
   - D38 descarta "máximo desde el inicio de la operación" porque es estado que el vivo pierde al reiniciar.
   - Pero su propio estado, la última fecha del calendario, también se pierde (5.6: lo que guarda la estrategia queda en memoria hasta la Fase 5). En vivo, un reinicio puede comprar dos veces en la misma semana.
   - No se puede derivar del diario, porque un `skip` también da el intervalo por pasado. Declararlo en 5.6, como el estado de la cartera.
3. **`CALENDARS` contra los `Literal` del schema.**
   - `CALENDARS` suma `day` y `week`. `test_schema_literals_match_catalogs` exige que cada entrada del catálogo tenga su `Literal`, "y al revés".
   - No queda escrito si `PortfolioSpec.rebalance.every` admite `day` y `week`. Decirlo, para que el test no dependa de la unión de dos modelos.
4. **V41 vive solo en el historial.** El chequeo de `protection_crossed_at_fill` está en `FASE_2_HISTORIAL.md` §3.4 como "para la construcción", pero el implementador del paso 22 lee el diseño. Escribirlo en "El chequeo común" de la sección 6.

---

## VALE LA PENA

- **V43. `max` como unión discriminada.** `max: {rolling_days: N}` o `max: {level: x}`, y se construye en `build_strategy` un objeto con una sola forma de dar `dd`. `prepare` queda sin rama y desaparece la regla cruzada con `max_window_days`. Si A3 resulta (b), el N por defecto va en `rolling_days`.
- **V44. Una sola comparación.** `drop_band` llama a la primitiva de `rules/_drawdown.py` que usa `drawdown_below`; no la reescribe.
- **V45. El warmup sale del plugin.** `DrawdownBuyStrategy.warmup()` llama a `_warmup_drawdown_from_high`, no devuelve `N` a mano. Así el margen 1,5x, si el plugin lo aplica, no se pierde.
- **V46. El nocional mínimo con una sola función** (mirada contable).
  - `validate_run` compara "el monto del escalón" contra `minNotional`.
  - Pero con comisión en quote, lo que se manda es `monto / (1 + c)` (DM4 y D19). Un escalón justo en el mínimo pasa la validación y se saltea en cada compra con `BELOW_MIN_NOTIONAL`.
  - `validate_run` tiene que llamar a la misma función que `risk.plan`, con el monto de la orden.
- **V47. `drop_band` puede devolver `None` y falta qué hace `decide` entonces.** Pasa con `dd` en `NaN`, por un hueco o por falta de datos. Hay que escribir si no compra y si da el intervalo por pasado o no.

**Verificado del lado contable**
- La caja libre (`sleeve_balance` menos `reserved`) usa interfaces que ya existen en `DecisionContext`.
- La compra pasa por la fórmula de DM4, así que el total que sale de la caja es el monto también con comisión en quote.
- `complement = "none"` está declarado.
- La prueba de punta a punta corre con `run_checked`.

---

## NO TOCAR

- `drawdown_buy` como `kind` propio, en el catálogo.
- La compra como `RebalanceBuy(budget)`, sin pieza nueva en el riesgo.
- La reserva como caja del sleeve, sin préstamo entre sleeves (D10).
- La cartera solo en spot, cerrada en el schema.
- El máximo como ventana móvil, la única forma que da lo mismo en backtest y en vivo.
- Las alternativas descartadas de D38, salvo la de "comprar lo que alcance", que contradice el comportamiento (punto 1).
- Lo de mis reportes v0.4 y v0.5.

## Qué no verifiqué

- **La suite: no la corrí.**
- **No tengo los reportes del `design-reviewer`** v0.3 y v0.4. Confirmé C31 y C32 contra el diff y la tabla del historial, no contra el texto del reviewer.
- **Hechos de Binance:** el `minNotional` de spot y si se aplica sobre `quoteOrderQty`.
- **Lo que no recorrí:** la parte del `README` y del `RESUMEN` que no toca D38, y el diseño fuera de las secciones citadas.

**Confianza: ALTA** en B12, la contradicción 1 y que los frentes no se cruzan (leídos en el texto). **MEDIA** en cuánto pesa V46 en la práctica: depende del `minNotional` real y de los montos que escriba Santi.
