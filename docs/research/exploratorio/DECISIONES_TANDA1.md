# Exploratorio: decisiones pendientes al cierre de la tanda 1

Escrito por el PM el 2026-10-07. La tanda 1 (pasos 4, 6 a 9 y el arreglo V1)
esta integrada en `exploratorio-post_fase_1`. **La tanda 2 no arranco**: el
`design-reviewer` marco tres BLOQUEANTES, y por la regla de Santi un
BLOQUEANTE corta. Nada de esto se resuelve sin Santi. Los reportes enteros:
`docs/reportes_agentes/design-reviewer/REPORTE_DISENO_EXPLORATORIO_TANDA1_v0.1.md`
y `docs/reportes_agentes/mutation-tester/REPORTE_MUTACION_EXPLORATORIO_TANDA1_v0.1.md`.

> **Actualizacion 2026-10-07.** Santi decidio arreglar el stop con toque exacto
> (mutation S05/S18) e implementar las dos funciones informativas. El COMO de
> cada arreglo, con opciones y recomendacion, esta en
> `docs/research/exploratorio/PLAN_ARREGLOS_TANDA1.md` (paso 9e), que Santi
> termina de decidir en su PC.

> **Actualizacion 2026-10-07, en la PC.** Santi aprobo el plan del 9e y cambio
> una decision: **el stop con toque exacto NO se arregla** (despreciable; deuda
> para la Fase 4). Las respuestas completas estan en
> `PLAN_ARREGLOS_TANDA1.md`, secciones 0 y 6, que manda sobre este documento.

## 1. Los tres BLOQUEANTES del design-reviewer (antes de la tanda 2)

Ninguno es un error que hoy cambie un resultado: los tests pasan y el
`mutation-tester` atrapo 85 de 89 mutaciones. Son reglas escritas en mas de un
lugar, o sin lugar, que la tanda 2 (scripts sin tests) iba a copiar otra vez.

| # | Que pasa | Arreglo propuesto | Archivos |
|---|---|---|---|
| B1 | La hora del fill segun el motivo de salida (apertura o cierre) y que lleva la ultima fila del camino estan en tablas separadas en `position.py`, `simple.py`, `metrics.py` y `tests/helpers_backtest.py`, y dos caen en defaults opuestos: un motivo nuevo se cobraria como fill al cierre y se mediria como fill a la apertura, sin error | Un solo catalogo de motivos en `position.py` (`REASONS[reason]`, que falla si el motivo no existe) y `exit_fill_time(trade, candle)` | `position.py`, `simple.py`, `metrics.py`, `helpers_backtest.py` (que el plan congelo despues de la tanda 0: hace falta tu excepcion) |
| B2 | Repartir los eventos de funding entre las velas solo lo hace `funding_path`, por dentro. `passive_log_returns` lo recibe ya armado y ninguna funcion lo arma: el runner lo iba a escribir por su cuenta, y si usa otra regla la pasiva y la regla cobran el funding en velas distintas (mueve el exceso de timing, criterios 1 y 3) | `funding_by_candle(events, labels)` en `position.py`, usada por `funding_path` y por quien arma la pasiva | `position.py`, `metrics.py` (docstring), tests |
| B3 | La regla de las chicas (medible, pasa, no medible), la prioridad (alta, media, baja) y la etiqueta "pasaria sin funding" no tienen funcion: iban a quedar en `report.py`, sin tests, contra la regla "los scripts no tienen logica de decision" | `evaluate_small`, `priority` y `would_pass_without_funding` en `decision.py` | `decision.py`, `test_research_decision.py` |

**Recomendacion del PM:** hacer los tres como un paso chico antes de la tanda 2
(frente A' sobre `position.py`, `simple.py`, `metrics.py` y los helpers para
B1 y B2; frente E2' sobre `decision.py` para B3), con Opus y la misma
verificacion de siempre. B1 y B2 extienden el contrato de 2.1 sin cambiar
firmas existentes; B3 suma firmas nuevas.

## 2. VALE LA PENA (no frenan; decidis si entran)

| Origen | Que | Recomendacion del PM |
|---|---|---|
| design V1 | `adverse_drawdown` repite la formula de marca del equity | Junto con B1, si se hace: `trade_marks` en `position.py` |
| design V2 | `BacktestResult.stats` calcula un drawdown con el signo al reves que `metrics.py` | El minimo: que `stats` delegue en `metrics.py` |
| design V3 | Que lados activa cada `direction` esta en `schema.py` (con `if`) y en `simple.py` | Para antes de la Fase 4, no ahora |
| design V4 | `timing_excess` puede recibir una pasiva con funding y `with_funding=False` sin darse cuenta | Junto con B2 |
| mutation S05/S18 | Un SL o TP no llena si el extremo toca **exacto** su nivel, y el nivel `entrada x (1 +- pct)` queda corrido por punto flotante (`100 x 1,10 = 110,00000000000001`) | Arreglar: comparar con tolerancia, y el test de toque exacto en los dos lados. Pesa en series diarias con precios redondos |
| mutation H05 | Ningun test exige que el sello revise la base de 1m (el codigo si lo hace) | Sumar el test (invariante 8) |
| mutation D11 | La fila del criterio 5 del tablero puede nombrar un par que no cumplio el criterio 3 (el GO no cambia) | Sumar el test |
| security V1-a | Dejar escrito en `sync_funding` que `FundingConflict` quedo como defensa en profundidad | Una linea de docstring |

## 3. Dos funciones del contrato que faltan (las dos informativas)

**`compound_discount_rate` (benchmarks, letras `DTB3`).** El plan no fija la
convencion. Propuesta del agente: act/360, dias corridos entre observaciones,
la tasa de la fila anterior rige el tramo (sin look-ahead), sin convertir de
descuento a rendimiento (se declara que subestima). Unas 10 lineas y 2 tests.

**`deflated_sharpe` (metrics).** La firma de 2.1 no alcanza para la formula de
Bailey y Lopez de Prado. Propuesta del agente: `sharpe` por observacion (no
anualizado: quien llama divide por la raiz de 365 o 252), curtosis total (3 en
la normal), y la varianza del Sharpe entre intentos de la hipotesis nula,
`V = 1 / (n_obs - 1)`; con un solo intento da el Probabilistic Sharpe contra 0.
El codigo propuesto:

```python
_EULER_GAMMA = 0.5772156649015329

def deflated_sharpe(sharpe, n_trials, n_obs, skew, kurtosis):
    if n_trials < 1 or n_obs < 2:
        raise ValueError(...)
    z = NormalDist()
    if n_trials == 1:
        sr0 = 0.0
    else:
        expected_max = (1 - _EULER_GAMMA) * z.inv_cdf(1 - 1 / n_trials) + _EULER_GAMMA * z.inv_cdf(
            1 - 1 / (n_trials * math.e)
        )
        sr0 = math.sqrt(1.0 / (n_obs - 1)) * expected_max
    denom = 1.0 - skew * sharpe + (kurtosis - 1.0) / 4.0 * sharpe**2
    if denom <= 0:
        raise ValueError("el denominador del Deflated Sharpe no es positivo")
    return z.cdf((sharpe - sr0) * math.sqrt(n_obs - 1) / math.sqrt(denom))
```

Tests propuestos: `n_trials=1`, normal y `sharpe=0` da 0,5; `sharpe=0,1`,
`n_obs=101`, normal, un intento da `Phi(0,1 x 10 / sqrt(1,005))`; decrece con
`n_trials` y crece con `n_obs`; con asimetria negativa y curtosis alta da menos.

**Recomendacion del PM:** aceptar las dos propuestas (son informativas y no
deciden nada) y meterlas en el paso chico de la seccion 1.

## 4. Lecturas del contrato que tomaron los agentes (para que sepas)

- **Eje inerte (E2):** un eje es inerte en un instrumento si en TODA la grilla
  las celdas vecinas por ese eje dan los mismos trades. La firma de 2.1 no
  recibe celda, asi que no cabe una lectura por celda.
- **Tablero (E2):** una fila por comparacion (el criterio 1 compara Sharpe,
  Calmar y timing: tres filas con el mismo numero de criterio). El reporte va a
  mostrar varias filas por criterio.
- **Criterio 6 (E2):** se exige en los instrumentos que sostienen el pase, no en
  todos.
- **`Thresholds` (E2):** sin ningun numero en el codigo; el paso 10 la arma
  desde `exploratorio.yaml`.
- **Corto con SL (A):** manda el nivel mas cercano entre el SL y la liquidacion
  de +90%; empatados, gana el SL.
- **`conflicts` (A):** se cuenta por vela con flanco de los dos lados, haya o no
  posicion.
- **Funding (A):** el oro tiene que pasar una serie vacia con indice de fechas
  en UTC; `tradfi_perp` sin funding se acepta; en `spot`, si se pasa funding, se
  aplica. La cantidad de eventos aplicados (1.3) no esta en `BacktestResult`: el
  design-reviewer dice que si "aplicados" son los que cobraron los trades, hay
  que sumarla al motor (se decide en el paso 10).
- **50/50 (E3):** la cartera no paga costo de salida al final; las estrategias si
  (el `end`). Es conservador: le pone la vara un poco mas alta a la estrategia.
- **Exceso de timing con entradas al azar (E1):** no da cero exacto, da un poco
  negativo (-0,003 por ventana de 400 velas, contra un desvio de 0,029). Es
  chico y coincide con lo que dijo el validador.
- **SMA (D):** en la primera vela con media, el cruce da verdadero si el cierre
  esta arriba (igual que en la EMA); cae dentro del warmup.
