# Exploratorio: plan intermedio de arreglos al cierre de la tanda 1 (paso 9e)

Escrito por el PM de nube el 2026-10-07, para que Santi lo termine de decidir
en su PC. **Estado: aprobado por Santi el 2026-10-07** (respuestas en las
secciones 0 y 6).
Contexto: `docs/research/exploratorio/DECISIONES_TANDA1.md` (que se encontro y
por que se corto) y los reportes de los gates de la tanda 1 en
`docs/reportes_agentes/` (design-reviewer y mutation-tester, `..._TANDA1_v0.1.md`).

Lo que este plan arregla se hace en un paso propio, **9e**, entre la tanda 1
(integrada) y la tanda 2 (pre-registro, runner y reporte), que no arranca hasta
que el 9e este integrado y su gate no de BLOQUEANTE.

## 0. Ya decidido por Santi (2026-10-07)

| Punto | Decision |
|---|---|
| Stop o TP que no llena cuando el extremo toca exacto su nivel (mutation S05/S18) | **No se arregla** (cambio del 2026-10-07, en la PC; antes decia "se arregla"). Santi: el error de aproximacion es despreciable y el motor de la Fase 4 no lo va a tener. Queda como deuda anotada (seccion 2) |
| `compound_discount_rate` y `deflated_sharpe`, que faltan | **Se implementan** (seccion 3) |
| B1, B2 y B3 del design-reviewer | Se arreglan; **falta elegir COMO** (seccion 1). Lo termina Santi en la PC |
| Mejoras chicas (a a g) | Pendiente (seccion 4) |

## 1. Los tres bloqueantes: como arreglar cada uno

### B1. La hora del fill y la ultima fila del camino, segun el motivo de salida

**Que hay hoy.** La misma regla esta en siete tablas, en cuatro archivos:

| Archivo | Tabla | Pregunta que hace |
|---|---|---|
| `src/sr_aurum/backtest/position.py:108` y `:112` | `_REASONS`, `_LAST_ROW_EXTREME` | motivos validos; que columna de la ultima fila lleva el extremo de la vela |
| `src/sr_aurum/backtest/simple.py:118` (usada en `:477`) | `_EXIT_AT_OPEN = {signal, flip}` | "si esta, fill en la apertura; si no, al cierre" (para el funding) |
| `src/sr_aurum/backtest/simple.py:442` | `_LAST_ROW_KEEPS_EXTREME` | igual que `position._LAST_ROW_EXTREME` |
| `src/sr_aurum/backtest/metrics.py:95` (usada en `:506`) | `_FILL_AT_CLOSE = {sl, tp, liq, end}` | "si esta, fill al cierre; si no, en la apertura" (para la duracion del trade) |
| `tests/helpers_backtest.py:22-26` | `_EXIT_AT_OPEN`, `_EXIT_INSIDE`, `_LAST_ADVERSE_IS_EXTREME`, `_LAST_FAVORABLE_IS_EXTREME` | las dos cosas, para armar trades a mano |

Hoy coinciden. Un motivo nuevo (por ejemplo un trailing stop) caeria "al
cierre" en `simple.py` y "en la apertura" en `metrics.py`, sin ningun error.

**Opcion A (recomendada): un catalogo unico de motivos en `position.py`.**

```python
@dataclass(frozen=True, slots=True)
class ExitReason:
    name: str
    fills_at_open: bool               # signal, flip: True. sl, tp, liq, end: False (fechado al cierre)
    last_row_extreme: frozenset[str]  # columnas del path que en la ultima fila llevan el extremo

REASONS = {
    "signal": ExitReason("signal", True,  frozenset()),
    "flip":   ExitReason("flip",   True,  frozenset()),
    "sl":     ExitReason("sl",     False, frozenset()),
    "tp":     ExitReason("tp",     False, frozenset({"adverse"})),
    "liq":    ExitReason("liq",    False, frozenset()),
    "end":    ExitReason("end",    False, frozenset({"adverse", "favorable"})),
}

def exit_fill_time(trade: dict, candle: pd.Timedelta) -> pd.Timestamp:
    """Hora del fill de salida (seccion 2.1). KeyError si el motivo no existe: nunca un default."""
    return trade["exit_time"] if REASONS[trade["reason"]].fills_at_open else trade["exit_time"] + candle
```

- `validate_trade` usa `REASONS[reason]` (tambien en las dos direcciones: una
  columna que no esta en `last_row_extreme` tiene que valer `exit_price`).
- `simple.py` arma el `t_out` del funding con `exit_fill_time` y la ultima fila
  con `REASONS[...].last_row_extreme`; se borran sus dos tablas.
- `metrics.py` (`trade_profile`) usa `exit_fill_time`; se borra `_FILL_AT_CLOSE`.
- `tests/helpers_backtest.py` importa `REASONS`; se borran sus cuatro tablas.
  **Necesita la excepcion de Santi**: el plan (2.1) congelo ese archivo despues
  de la tanda 0. El motivo del congelamiento (que dos frentes en paralelo no lo
  pisen) no aplica a un paso con un solo frente sobre el motor.
- Tests: `test_exit_fill_time` (los seis motivos), `test_unknown_reason_is_a_key_error`,
  y uno que recorra `REASONS` y arme un trade por motivo con `make_trade` y lo
  pase por `validate_trade` (si alguien suma un motivo, el test lo obliga a
  definir sus dos propiedades).
- Extiende el contrato de 2.1 sin cambiar ninguna firma existente.

**Opcion B (minima): dejar las tablas y sumar un test de coherencia** que
compare las siete contra una lista escrita en el test. Mas barata, pero la
regla sigue en siete lugares y el test es una octava copia. No la recomiendo.

### B2. Cuanto funding cae en cada vela

**Que hay hoy.** `funding_path` (`position.py:172`) reparte cada evento a la
ultima vela con etiqueta menor o igual (`searchsorted(side="right") - 1`), por
dentro. `passive_log_returns` (`metrics.py:369`) recibe `funding_by_candle` ya
armado y ninguna funcion del repo lo arma: el runner de la tanda 2 (sin tests)
lo iba a escribir de nuevo. Si usa otra regla, la estrategia y su pasiva cobran
el funding en velas distintas y se mueve el exceso de timing (criterios 1 y 3).
Ademas (mejora d): `timing_excess` recibe la pasiva ya calculada y un
`with_funding` aparte, y nada controla que coincidan.

**Opcion A: solo sacar la regla a una funcion.**

```python
def funding_by_candle(events: pd.Series, labels: pd.DatetimeIndex, end: pd.Timestamp) -> np.ndarray:
    """Suma de tasas por vela: cada evento con labels[0] <= t < end cae en la ultima vela con etiqueta <= t."""
```

`funding_path` pasa a ser `cumsum(funding_by_candle(events_dentro, labels, t_out) * opens / entry_price)`
(la misma cuenta), y el docstring de `passive_log_returns` dice que su
`funding_by_candle` se arma con esta funcion. El runner la usa.

**Opcion B (recomendada): A, y ademas `timing_excess` arma la pasiva adentro.**
La firma de 2.1 pasa de `timing_excess(index, trades, cost, passive, *, side, with_funding)`
a `timing_excess(index, trades, cost, opens, closes, events, *, side, with_funding)`,
y adentro llama a `passive_log_returns(opens, closes, funding_by_candle(...) if with_funding else None)`.
Asi la pasiva y la regla no pueden quedar con funding distinto. Cambia una
firma de 2.1 (unos 6 llamados en `tests/test_backtest_metrics.py`); el costo de
computo es despreciable (medido por el design-reviewer: 0,17 s con 637 trades
y 30.000 velas). `passive_log_returns` sigue publica para el reporte.

**De paso, definir "eventos de funding aplicados" (seccion 1.3).** Recomiendo:
los eventos de la ventana de la corrida, contados con `funding_by_candle`. Es
una linea del runner y no hace falta tocar el motor. (La otra lectura, "los que
cobraron los trades", obliga a sumar un campo a `BacktestResult`.) La regla del
runner "falla si hay mas de 8 h 5 min sin evento dentro de la ventana" usa los
mismos eventos.

### B3. Las chicas, la prioridad y "pasaria sin funding"

**Que hay hoy.** `decision.py` evalua las grandes, pero la regla de las chicas,
la tabla de prioridad y la etiqueta "pasaria sin funding" (seccion 5 del plan)
no tienen funcion. `Thresholds.min_trades_small` y `min_side_trades` existen y
nadie los lee. Iban a quedar en `report.py`, sin tests, contra la regla "los
scripts no tienen logica de decision".

**Como (una sola opcion razonable; las firmas son las que hay que aprobar):**

```python
@dataclass(frozen=True)
class SmallResult:
    estado: str                      # "pasa", "no pasa" o "no medible"
    suma: float | None               # suma del exceso de timing de las medibles
    medibles: tuple[str, ...]        # que chicas llegaron al minimo de trades

def evaluate_small(results: dict[str, tuple[float, int]], familia: str, th: Thresholds) -> SmallResult:
    """results = {chica: (exceso de timing, trades)}. Medible si trades >= th.min_trades_small[familia].
    Pasa si la suma de las medibles > 0; no pasa si <= 0; no medible si ninguna llega."""

def priority(pasa_grandes: bool, chicas: SmallResult | None) -> str:
    """La tabla de la seccion 5: pasa y pasa -> "alta"; pasa y no pasa -> "baja";
    pasa y no medible -> "media" ("sin comprobar en chicas"); no pasa en las grandes -> "se cae"
    (las chicas no se corren: chicas = None)."""

def would_pass_without_funding(variante: str, board_con: list[CriterionResult], board_sin: list[CriterionResult]) -> bool:
    """True solo si variante == "long", no pasa con funding y pasa sin funding (seccion 5)."""

def side_measurable(n_trades_side: int, th: Thresholds) -> bool:
    """"Lado no medible" (informativo): menos de th.min_side_trades trades en ese lado."""
```

Tests: cada fila de la tabla de prioridad, el borde exacto del minimo de las
chicas por familia, suma cero (no pasa), ninguna medible, "pasaria sin funding"
con `both` (siempre False), y que no se relaje nada entre variantes.

## 2. Stop o TP que no llena con el toque exacto (decidido: NO se arregla)

> **Decision de Santi, 2026-10-07.** No se toca en el exploratorio. Solo falla
> cuando el extremo de la vela coincide exacto con el nivel y ademas el nivel
> quedo corrido un ulp; el take profit esta fuera del exploratorio. Queda como
> deuda para el motor de la Fase 4. Las mutaciones S05 y S18 siguen vivas a
> sabiendas. Lo que sigue es el analisis original, como antecedente.

**Que pasa.** `simple.py:429-435` compara `sign * (adverse - level) <= 0.0`, con
`level = entry * (1 - sign * pct)`. En punto flotante el nivel puede quedar
corrido un ulp: `100 * (1 + 0.10) = 110.00000000000001` y
`30000 * (1 - 0.07) = 27899.999999999996`. Un maximo de exactamente 110, o un
minimo de exactamente 27900, no disparan. Pesa en series diarias con precios
redondos (oro, FRED).

**Opcion A (recomendada): tolerancia relativa unica.** Una constante en
`position.py`, `TOUCH_RTOL = 1e-9`, y las tres comparaciones (toque del stop o
la liquidacion, gap en la apertura, toque del TP) pasan a
`sign * (adverse - level) <= TOUCH_RTOL * level`. El precio de fill no cambia
(el nivel, o la apertura con gap). 1e-9 relativo es 0,00003 en BTC a 30.000:
muy por debajo de cualquier tick, asi que no dispara toques falsos.

**Opcion B: redondear el nivel** a 10 cifras significativas antes de comparar.
Equivalente en la practica, pero mueve el precio de fill del nivel; no la
recomiendo.

Tests: los dos lados, SL de 7% desde 30.000 con minimo exactamente 27.900 (y
maximo exactamente 32.100 en el corto), TP de 10% desde 100 con maximo
exactamente 110, la liquidacion del corto en el borde, y un extremo un tick
antes del nivel que NO dispara.

## 3. Las dos funciones que faltan (decidido: se implementan)

Las dos son informativas: no deciden ningun criterio.

**`compound_discount_rate(rate_pct)`** (`research/benchmarks.py`). Propuesta del
agente E3, que recomiendo aceptar tal cual: tasa en puntos porcentuales (4,5 es
4,5%), act/360, dias corridos entre observaciones (un fin de semana suma 3
dias), rige la tasa de la fila anterior (sin look-ahead), sin convertir de
descuento a rendimiento (el docstring declara que subestima un poco). Devuelve
el equity con 1 en la primera fila y el mismo indice. Tests: tasa constante
contra la formula cerrada, y un fin de semana.

**`deflated_sharpe(sharpe, n_trials, n_obs, skew, kurtosis)`**
(`backtest/metrics.py`). Propuesta del agente E1, con el codigo y los tests en
`DECISIONES_TANDA1.md`, seccion 3. Convenciones a confirmar: `sharpe` por
observacion (quien llama divide el anualizado por la raiz de 365 o 252),
curtosis total (3 en la normal), varianza del Sharpe entre intentos la de la
hipotesis nula, `1 / (n_obs - 1)`.

## 4. Mejoras chicas (pendiente de Santi)

| # | Que | Como | Recomendacion |
|---|---|---|---|
| a | `adverse_drawdown` (`metrics.py:274-288`) repite la formula de marca del equity de `position.py:357-391` | `trade_marks(trade, prices, equity, cost, exposure, *, with_funding)` en `position.py`; `equity_curve` la llama con `path["close"]` y `adverse_drawdown` con `path["adverse"]` | Si, junto con B1 (mismo frente) |
| b | `BacktestResult.stats` (`simple.py:511-539`) calcula un drawdown negativo, al reves que `metrics.max_drawdown`, y un acierto de 0 sin trades | Minimo: que `_compute_stats` delegue en `metrics.py` y quede con la convencion de `metrics.py`; ajustar unos 14 asserts de `test_backtest.py`. Maximo: borrar `stats` (cambia un campo de 2.1) | Si, el minimo |
| c | Que lados activa cada `direction` esta en `schema.py` (con `if`) y en `simple.py` | `DIRECTION_SIDES` y `SIDE_TREES` en `schema.py`, importadas por `simple.py` | No ahora: al diseñar la Fase 4 (F4.13) |
| d | `timing_excess` puede mezclar una pasiva con funding y `with_funding=False` | Es la opcion B de B2 | Si, con B2 |
| e | Ningun test exige que el sello revise la base de 1m (`holdout.py:245`; el codigo lo hace) | Test: un cargador que agrega un minuto de 1m pasado el corte, pedido solo con `["1d"]`, tiene que dar `HoldoutViolation` | Si (invariante 8) |
| f | Ningun test exige que la fila de conteo del criterio 5 cuente solo instrumentos que cumplen 1, 2 y 3 (`decision.py:449`; el codigo lo hace) | Test: dos instrumentos que pasan 1, 2, 4 y 6, uno con timing de verificacion negativo; la fila del 5 vale 1, "no pasa", y nombra solo al otro | Si |
| g | Dejar escrito que `FundingConflict` quedo como defensa en profundidad (security V1-a) | Una linea en el docstring de `sync_funding` | Si |

## 5. Como se construye el 9e

Dos frentes en paralelo, sin archivos en comun:

| Frente | Que | Archivos | Modelo |
|---|---|---|---|
| A' | B1, B2 (opcion elegida), `deflated_sharpe`, a, b, d | `backtest/position.py`, `simple.py`, `metrics.py`, `tests/helpers_backtest.py` (excepcion), `tests/test_backtest_position.py`, `test_backtest.py`, `test_backtest_metrics.py` | Opus, alta |
| E' | B3, `compound_discount_rate`, e, f, g | `research/decision.py`, `research/benchmarks.py`, `data/funding.py` (solo docstring), `tests/test_research_decision.py`, `test_research_benchmarks.py`, `test_holdout_seal.py` | Opus, media |

Un commit por arreglo (o por grupo chico), cada uno con la suite completa.
Despues, `design-reviewer` acotado sobre el 9e (Opus, media): que B1, B2 y B3
queden cerrados contra el codigo. Si no da BLOQUEANTE, sigue la tanda 2.

## 6. Lo que tiene que decidir Santi para arrancar

**Resuelto por Santi el 2026-10-07, en la PC:**

1. B1: **opcion A** (catalogo unico), con la excepcion para tocar
   `tests/helpers_backtest.py`.
2. B2: **opcion B** (`funding_by_candle` y ademas `timing_excess` arma la pasiva
   adentro; cambia su firma de 2.1). "Eventos aplicados" son los de la ventana
   de la corrida.
3. B3: **aprobadas** las cuatro firmas.
4. Punto 2: ~~tolerancia relativa (A) o redondeo (B)~~. **Resuelto 2026-10-07:
   no se arregla.**
5. Punto 3: **confirmadas** las convenciones de las dos funciones.
6. Mejoras: **entran a, b, d, e, f y g. La c queda para la Fase 4** (F4.13).
