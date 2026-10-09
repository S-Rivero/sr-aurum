# Exploratorio: consultas y lecturas del contrato al cierre de la tanda 2

Escrito por el PM de nube el 2026-10-08. La tanda 2 (pasos 10, 10b, 11a y 11b)
y el paso 9f están integrados en `exploratorio-post_fase_1`. Nada de esto frenó
un frente: son preguntas que los agentes dejaron abiertas, y lecturas del
contrato (sección 2.1 y su extensión) que tomaron por su cuenta y que conviene
que Santi vea. Las que piden una decisión van primero.

## 1. Piden una decisión de Santi (ninguna frena la calibración del 11c)

**Estado al 2026-10-08:** Santi eligió la opción (a) en D1, D2 y D3, y están
hechas (pasos 9g y 11d a 11g; contratos en la "Extensión de 2.1 para D1 a D3"
del diseño). D4 sigue como está hasta que el PM se la vuelva a explicar.

| # | Qué | De dónde | Opciones | Cuándo hace falta |
|---|---|---|---|---|
| D1 | **Retorno real** (CAGR deflactado con `CPIAUCSL`, sección 4, fila "Retorno real") no tiene lugar en `metricas` y nadie lo calcula. El runner es el único que carga el IPC; el reporte no carga datos | H1 | (a) el runner suma una clave `cagr_real` a los bloques de equity, con `research/benchmarks.deflate`; (b) se saca la columna del reporte. El PM recomienda (a) | Antes del paso 12 |
| D2 | **Quién dice qué variantes corren chicas y validación cruzada.** El runner las corre con `--centros`, pero ningún contrato fija ese archivo filtrado (solo las variantes que pasaron en las grandes; en H1, las que cumplen los otros cinco en el oro). Si se arma a mano, es lógica de decisión fuera de `decision.py` | H1 | (a) `report.py` suma un subcomando que escribe `aprobadas.json` con `variant_passes` y lo que ya usa para "pendiente" en H1; (b) se arma a mano con el tablero a la vista. El PM recomienda (a) | Antes del paso 15 |
| D3 | **`plateau.neighborhood_median` exige un valor por celda de toda la grilla**, pero la verificación solo corre el centro y sus vecinas. El reporte rellena el resto con un valor que no se lee (y comprueba que no cambia el resultado con dos rellenos distintos). Además, "las vecinas que cuentan" (sin eje inerte) no es una función pública de `plateau.py`: el reporte y el test de integración la arman cada uno con `plateau.neighbors` | H2 | (a) `plateau.py` acepta un dict parcial con la vecindad y expone `counting_neighbors(grid, cell, inert)`; (b) se deja como está. El PM recomienda (a): es lógica de decisión que hoy vive en un script | Antes del paso 14b |
| D4 | **Validación cruzada de H1, opción A** (Santi, 2026-10-08): el runner cuenta las velas del warmup en vez de fechas a mano (paso 10b, `0fa197a`). Santi pidió volver a explicarla en profundidad y repensarla | G y PM | Ya está implementada; se puede revertir a fechas a mano en la PC | Antes del paso 15 |

## 2. Lecturas del contrato que tomaron los frentes (para que sepas)

**H2, reporte (`report.py`):**
- "Pasaría sin funding": el tablero sin funding recalcula **todos** los criterios sin funding, incluido el costo de ruptura (criterio 6). Así se lee "cumple los mismos criterios recalculados sin funding" (sección 5). Lo declara el reporte.
- Un instrumento con 0 trades en el centro trae `breakeven_cost` null; el reporte pone 0,0 de relleno (queda "no medible" por el criterio 4) y blanquea valor y margen en la fila del 6.
- H1 sin validación cruzada corrida: se marca "pendiente" (no "no pasa") cuando el oro cumple los otros cinco criterios, para que la prioridad y la conclusión no lo den por caído.
- El reporte recalcula los centros y falla si difieren de `centros.json` commiteado.
- Los textos de "desvíos del pre-registro" quedan como lugar para que los complete el PM.

**H1, runner (`run.py`, `registro.py`, `benchmarks.py`):**
- `long_sin_funding` en "largo y corto": las métricas de equity van null (1.5 pide para esa variante solo las de operación y el exceso del largo). `adverse_dd` va siempre null ahí.
- Todo `inf` se escribe como string (`"inf"`, `"-inf"`), no solo el exceso de timing.
- En "solo el filtro" el bloque `total` va completo (es una corrida real); en los benchmarks fijos solo las métricas de equity.
- Las corridas sobre series externas etiquetan cada vela por la fecha de la fuente; los benchmarks externos van por disponibilidad (como pide `research/benchmarks.py`): hay un día de diferencia en los bordes contra las velas de H1. No es look-ahead (cada corrida opera la serie en su propio tiempo), pero se declara.
- Una corrida con error deja su línea de fin con `metricas` null y la nota "ERROR"; una falla de carga no deja línea (no llegó a correr nada).
- La regla trivial se vuelve a correr en cada invocación de `benchmark`: el paso 12 tiene que ser una sola invocación sin `--familia`.
- La cadena de hashes protege todas las líneas menos la última: conviene anotar el último hash que imprime `registro.py verificar` en el commit del registro.
- `run_id` es un uuid4; `--prueba` permite otro pre-registro y otro registro, y se niega si alguna base está dentro de `data/`.
- Verificado por el PM: el reporte de H2 lee el registro y los archivos de trades que escribe el runner de H1 (hash encadenado, métricas, 64 de 64 archivos de trades con su `trades_hash`).

**E', `decision.py` (paso 9e, B3):**
- `priority(True, None)` y `priority(False, chicas)` son error (combinaciones imposibles). `evaluate_small({})` es error ("no se corrió" no es "no medible"). Un exceso de `-inf` cuenta como negativo; NaN es error.
- `would_pass_without_funding` exige que los dos tableros tengan las mismas filas; no compara umbrales.

**A', motor (paso 9e):**
- `backtest/__init__.py` no reexporta lo nuevo (`REASONS`, `exit_fill_time`, `trade_marks`, `funding_by_candle`, `funding_events_in`); se importa de `sr_aurum.backtest.position`.
- Sin trades, `stats["win_rate"]` es NaN (antes 0): la convención de `metrics.py`. `max_drawdown_pct` es positivo.

**Paso 10b:** `Preregistro.crossval_currencies` duplica a `currencies`, que ya usaba `report.py`. Se puede unificar cuando se toque `report.py` (D2 o D3).
