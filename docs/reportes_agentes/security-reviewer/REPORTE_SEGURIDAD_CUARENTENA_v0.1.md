# Reporte de seguridad: cuarentena de velas, v0.1

> Transcrito por el PM desde la respuesta del agente.

Gate: security-reviewer. Rama `Fase_1-Datos`, rango `b5d0195..1bbb58b`
(`08f0852` migracion 2 con `candle_quarantine`; `1bbb58b` cuarentena). Criterio
de Santi: BLOQUEANTE solo con riesgo practico real para el `sync` sobre la base
real v1 (1,32 GB).

**Sin REDISEÑO. Sin BLOQUEANTES.** El diseño de D5 punto 6 se sostiene.

## A DECLARAR

- **A1.** El span `close_time - open_time` paso de error de estructura a
  cuarentena: un dump de otro intervalo con 10 filas o menos (diario de 1d, 4h,
  6h, 8h, 12h; mensual de 1w o 3d en febrero) entra como "ingerido, todo en
  cuarentena" con `rows=0` y no se vuelve a bajar. El hueco no se esconde (queda
  sin explicar). Arreglo: span de otro intervalo (`k*60_000 - 1`, k > 1) como
  estructura, y fallar un archivo con 0 velas validas y alguna en cuarentena.
  **Se arregla antes de la corrida.**
- **A2.** `persistence.migrate` usa `executescript` (autocommit) y
  `user_version` aparte: una migracion que falla a la mitad deja la tabla
  creada con `user_version` sin avanzar y el reintento se traba. Docstring
  falso. Riesgo bajo para esta migracion (DDL sobre tabla nueva, milisegundos).
  **Se arregla antes de la corrida.**
- **A3.** Copia de `data/market.db` (con `-wal`/`-shm`) antes de la primera
  escritura con esquema nuevo.
- **A4.** `reason` arma el motivo con el texto crudo de la fila; un campo
  entre comillas con `\n` corta la terminal y la tabla markdown. `raw_row` sin
  tope de largo (hasta el tope del CSV). Riesgo nulo con dumps reales.
- **A5.** El tope de 10 es por archivo, no por periodo: con caida a diarios,
  hasta 310 filas por mes. No esconde nada (todo se lista).
- **A6.** `parse_klines` no verifica que `open_time` caiga dentro del periodo
  del archivo (deuda anterior); una fila en cuarentena de otro dia puede
  explicar un hueco de 1 minuto en otra fecha.

## VERIFICADO

- Fallan el archivo: columnas, parseo, mas de 8 decimales, grilla, rango,
  unidades; `validate_candle` chequea estructura antes que valores; el
  `except` atrapa solo `CandleValueInvalid`.
- Cuarentena e `ingest_log` en una transaccion; idempotencia y crash entre
  velas y log cubiertos por tests.
- La migracion 2 solo crea objetos nuevos; los comandos de solo lectura sobre
  v1 dan `SchemaOutdated`.
- Un hueco solo cuenta como explicado si esta contenido entero en un tramo de
  cuarentena; todas las filas se listan.
- SQL parametrizado; sin red nueva, secretos ni `.db` en el diff.

Confianza: ALTA en que no hay bloqueantes para la corrida.
