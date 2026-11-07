# Mutation testing, Fase 1 (Datos): verificación de los tests nuevos

- **Alcance:** las 22 sobrevivientes de `REPORTE_MUTACION_FASE1_REVISION.md`.
- **Código mutado:** `src/sr_aurum/data/*`.
- **HEAD:** `75452c3`, rama `Fase_1-Datos`.
- **Tests evaluados:** `bcf1c64` (bloqueantes) y `10d62f2` (sobrevivientes restantes).
- **Fecha:** 2026-09-27.

## Resultado: 22/22 atrapadas

El código de producción no cambió entre `1a32a8a` y HEAD: `git diff --stat 1a32a8a HEAD -- src/` sale vacío. Por eso cada mutación se aplicó exactamente igual que en la corrida anterior. A las 22 las atrapa al menos un test nuevo. En la línea de base, ningún test anterior fallaba con estas mutaciones.

## Montaje

- Worktree desechable en HEAD. Intérprete `.venv`, con `PYTHONPATH` al `src` del worktree; se verificó que el import saliera de la copia.
- `PYTHONDONTWRITEBYTECODE=1`, y `__pycache__` borrado antes de cada mutación, para que un `.pyc` viejo no tape una mutación del mismo tamaño.
- Línea de base: 441 tests en verde, código de salida 0.
- Control: `INSERT OR REPLACE`. Salió con código 1 y fallaron 8 tests.
- En cada mutación, el resultado se decidió por el código de salida de la suite completa. Después se revirtió y se comprobó que `git diff --quiet` diera limpio.

| # | Archivo:línea | Mutado | Resultado | Test que la atrapó |
|---|---|---|---|---|
| T2b | timeframes.py:35 | 15m `ms = 5 min` | ATRAPADA | `test_ms_matches_the_duration_in_the_name[15m]`, `test_pandas_freq_matches_ms[15m]` |
| T2 | timeframes.py:33 | 3m `ms = 5 min` | ATRAPADA | `test_ms_matches_the_duration_in_the_name[3m]`, `test_pandas_freq_matches_ms[3m]` |
| M36 | resample.py:70 | sin chequeo de grilla 1m | ATRAPADA | `test_off_grid_base_is_rejected[1m,5m,1h]`, `test_off_grid_base_is_rejected_by_frame_cache` |
| D20 | download.py:350 | close por `float` | ATRAPADA (ver nota) | `test_parse_klines_never_goes_through_float` |
| F11 | funding.py:215 | `funding_time_ms <= ?` | ATRAPADA | `test_read_funding_is_half_open` |
| M34 | resample.py:184 | `find_gaps` sin rango | ATRAPADA | `test_range_wider_than_store_is_a_gap_at_head_and_tail` |
| M6 | candles.py:103 | `% 1000` | ATRAPADA | `test_timestamp_off_the_minute_grid_is_rejected`, `test_invalid_row_is_a_dump_format_error_not_an_integrity_error` |
| M7 | candles.py:105 | `ts <= _MAX` | ATRAPADA | `test_timestamp_range_edges[max]`, `test_invalid_row_…[max]` |
| M8 | candles.py:105 | `_MIN < ts` | ATRAPADA | `test_timestamp_range_edges[min]` |
| S2 | schema.py:38 | CHECK `<=` | ATRAPADA | `test_timestamp_range_edges_in_check[max]` |
| S2b | schema.py:37 | CHECK `>` | ATRAPADA | `test_timestamp_range_edges_in_check[min]` |
| M11 | candles.py:121 | `> volume + 1` | ATRAPADA | `test_taker_volume_edge`, `test_invalid_row_…[taker>volume]` |
| M5 | candles.py:101 | `isinstance` | ATRAPADA | `test_bool_field_is_rejected` |
| S18 | schema.py:82 | `rate` nullable | ATRAPADA | `test_funding_rate_is_not_null` |
| S20 | schema.py:153 | sin `conn.close()` | ATRAPADA | `test_outdated_schema_closes_the_connection` |
| N1 | manifest.py:43 | `4 <= len` | ATRAPADA | `test_universe_symbol_length_edges[4-False]` |
| T8 | timeframes.py:42 | `"12H"` | ATRAPADA | `test_pandas_freq_matches_ms[12h]` |
| F7 | funding.py:187 | `start < end_ms` | ATRAPADA | `test_single_instant_range_returns_its_event` |
| F18 | funding.py:343 | `start >= now_ms` | ATRAPADA | `test_sync_funding_includes_an_event_exactly_at_now` |
| D14 | download.py:459 | `candles[0].ts_ms` | ATRAPADA | `test_ingest_log_records_row_count_and_edges` |
| M37 | resample.py:67 | solo chequeo monotónico | ATRAPADA | `test_duplicate_minute_is_rejected` |
| M32 | gaps.py:208 | suma solo los huecos sin explicar | ATRAPADA | `test_series_row_counts_explained_and_unexplained_gaps` |

## Nota sobre D20

Con la mutación exacta (solo el close pasa por `float`), el test falla por el camino de la validación OHLC y no por su `assert` de igualdad exacta. El close redondeado (`…700`) queda por encima del `high` (`…678`), y `parse_klines` lanza `DumpFormatError` antes de llegar al `assert`.

Para comprobar que la igualdad exacta funciona sola, se corrieron dos variantes que la validación de coherencia no detecta:

- **`float` en open, high, low y close a la vez:** los cuatro valores quedan coherentes entre sí. ATRAPADA por el `assert` de igualdad exacta.
- **`float` solo en `volume`:** ATRAPADA por el `assert` de igualdad exacta.

El test especifica bien la invariante 2 y no hace falta cambiarlo.

## Otras observaciones

- **T8:** el test falla con un error, no con una aserción, porque `to_offset("12H")` lanza `ValueError` dentro del test. Es el caso que el test declara cubrir, así que no es un falso positivo.
- **S20:** el test falla en la aserción de `ProgrammingError`, que prueba que la conexión se cerró. No depende del bloqueo de archivos de Windows.
- **Property tests:** ninguna de las 22 la atrapa solo un property test. Todos los tests que fallaron son deterministas.

## Limpieza

El worktree se borró. `git status --porcelain` quedó idéntico al estado inicial (solo `?? docs/reportes_agentes/`). No hubo commits. HEAD sigue en `75452c3`.

**Confianza: ALTA.**
