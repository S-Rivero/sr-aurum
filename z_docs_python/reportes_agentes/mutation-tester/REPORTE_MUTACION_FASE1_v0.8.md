# Mutation testing, Fase 1 (Datos): re-verificación corta previa al merge (v0.8)

- **Alcance:** solo lo que responde al v0.7. Rango `c596f6b..e8b4dd3`: 10 commits de tests, ningún cambio en `src/` (verificado: `git diff 993739e..e8b4dd3 -- src` vacío, así que las líneas del v0.7 siguen valiendo). Código mutado: `src/sr_aurum/data/download.py`, `candles.py`, `gaps.py`, `cli.py`, `paxg.py`, `src/sr_aurum/persistence/engine.py` y `src/sr_aurum/rules/_adx.py`.
- **Commit mutado:** `e8b4dd3`, en un worktree desechable fijado en ese commit.
- **Resultado:** **las 36 sobrevivientes del v0.7 ahora quedan atrapadas (36 de 36).** De 15 mutaciones vecinas de los 5 bloqueantes: 12 atrapadas, 2 equivalentes y **1 sobreviviente (R7v2, VALE LA PENA, prioridad baja)**. En total, 48 atrapadas de 51, más el control, atrapado.
- **Bloqueantes: 0.** Los 5 del v0.7 (F7, R7, G1/G2/G6, K7, CA7b/CA7c) están cerrados, y sus vecinas confirman que los tests especifican la regla y no solo el caso del reporte, con una salvedad menor en el `WHERE` de `_reverify` (R7v2).
- **REDISEÑO DE TESTS de `gaps.quarantine_known_gaps`: resuelto.** 7 de 7 mutaciones caen (las 3 del v0.7 y 4 vecinas), todas por los tests propios de la función.
- **H0:** `test_sync_reports_progress_one_line_per_file` pasó 30 de 30 corridas seguidas, y la causa está arreglada en el origen (ver H0).
- **Agente:** `mutation-tester`, una corrida, worktree `sr-aurum-mutacion-1791165262-1968` y subcarpeta propia en el scratchpad.
- **Fecha:** 2026-10-04.

## Diferencias en el árbol del usuario (van primero)

- `git status --porcelain` al final es igual al del inicio: los dos archivos sin seguimiento del usuario, `PROMPT_ORQUESTADOR.md` y `docs/research/PROPUESTA_EXPLORATORIO.md`, que no estaban en el worktree y no son código.
- **La rama avanzó durante la corrida, y no fui yo:** `Fase_1-Datos` pasó de `e8b4dd3` a `1fb9a92` ("docs: plan de arreglos v0.7 ejecutado; 1237 tests", 22:54:20, autor S-Rivero). Toca solo `CLAUDE.md`, `README.md` y `docs/reportes_agentes/mutation-tester/PLAN_ARREGLOS_v0.7.md`; ni `src/` ni `tests/`. Las mutaciones corrieron sobre `e8b4dd3`, como pedía el encargo. Por ser un commit solo de documentación el resultado debería valer igual para `1fb9a92`, pero no corrí la suite sobre ese commit.
- Ningún archivo que yo haya mutado aparece modificado en el árbol principal.

## Resumen

| Grupo | Mutaciones | Atrapadas | Sobrevivientes | Equivalentes |
|---|---|---|---|---|
| Bloqueantes del v0.7 re-aplicados (F7, R7, G1, G2, G6, K7, CA7b, CA7c) | 8 | 8 | 0 | 0 |
| "Vale la pena" del v0.7 re-aplicados | 28 | 28 | 0 | 0 |
| Vecinas de F7 | 3 | 3 | 0 | 0 |
| Vecinas de R7 | 4 | 1 | 1 (R7v2) | 2 (R7v1, R7v4) |
| Vecinas de G1/G2/G6 | 4 | 4 | 0 | 0 |
| Vecinas de K7 | 2 | 2 | 0 | 0 |
| Vecinas de CA7b/CA7c | 2 | 2 | 0 | 0 |
| **Total** (más 1 control, atrapado) | **51** | **48** | **1** | **2** |

| Gravedad | Cantidad | Qué |
|---|---|---|
| BLOQUEANTE | 0 | |
| VALE LA PENA | 1 | R7v2: el `UPDATE` de `_reverify` sin `filename` en el `WHERE` (marca verificado todo archivo de la serie con el mismo sha256) |

---

## H0. `test_sync_reports_progress_one_line_per_file` ya no es intermitente

- 30 corridas seguidas del test, una por proceso: **30 verdes, 0 rojas** (decidido por código de salida).
- 30 corridas solas no alcanzan como prueba: con el 3% de falla medido en el v0.7, 30 verdes seguidas salen el 40% de las veces aunque el test siga roto. Lo que sí lo prueba es que la causa ya no existe: `_zip` de `tests/test_data_download.py` arma la entrada con `zipfile.ZipInfo(..., date_time=_ZIP_DATE_TIME)` (fecha fija), y `test_test_zips_do_not_carry_the_wall_clock` lo fija. El mismo contenido generado dos veces da los mismos bytes sin depender del reloj.
- Además, durante la corrida `tests/test_data_download.py` se ejecutó entero 33 veces (27 mutaciones de `download.py`, la línea de base y 5 corridas más de suite completa) y ese test no falló nunca fuera de una mutación que debía tocarlo.
- **Observación, no hallazgo:** quedan helpers de zips que usan `writestr(nombre, ...)` con la hora del reloj en `tests/test_data_download.py` (líneas 503, 517, 649, 654, 704, 755) y en `tests/test_data_paxg.py` (323, 444, 561, 696 a 701, 775). No vi fallar ninguno y no revisé si alguno regenera un zip y compara su sha, que es la única forma en que la hora importa. Si un test nuevo lo hace con esos helpers, vuelve H0.

---

## Tabla de resultados

Una fila por mutación. "(+N)" son otros tests que también fallaron. Las líneas son las de `e8b4dd3`, iguales a las del v0.7.

### Control

| # | Archivo:línea | Mutación | Resultado | Test que la atrapó |
|---|---|---|---|---|
| C1 (control) | `data/candles.py:148` | `ON CONFLICT DO NOTHING` -> `INSERT OR REPLACE` | ATRAPADA | `test_conflict_rolls_back_the_whole_batch` (+5) |

### Las 36 sobrevivientes del v0.7, re-aplicadas

| # | Archivo:línea | Mutación (la misma del v0.7) | Resultado | Test que la atrapó |
|---|---|---|---|---|
| F7 | `data/download.py:478` | zip en disco sin `.CHECKSUM` local: se acepta sin comparar con el publicado | ATRAPADA | `test_cached_zip_without_local_checksum_is_compared_with_the_published_one` (+1) |
| R7 | `data/download.py:894` | `_reverify`: el `UPDATE` pierde `filename` y `sha256` del `WHERE` | ATRAPADA | `test_reverification_marks_only_the_file_whose_checksum_appeared` |
| G1 | `data/gaps.py:182` | minutos no consecutivos se unen en un solo hueco conocido | ATRAPADA | `test_quarantine_known_gaps_are_the_maximal_runs_of_quarantined_minutes[2-9]` (+6) |
| G2 | `data/gaps.py:179` | el hueco conocido se extiende un minuto de más | ATRAPADA | `test_quarantine_known_gaps_are_the_maximal_runs_of_quarantined_minutes[2]` (+7) |
| G6 | `data/gaps.py:179` | el hueco conocido empieza un minuto antes | ATRAPADA | `test_quarantine_known_gaps_are_the_maximal_runs_of_quarantined_minutes[2]` (+7) |
| K7 | `data/download.py:669` | open/close en unidades distintas ya no falla | ATRAPADA | `test_a_structural_error_still_fails_the_whole_file[units_us_ms]` (+2) |
| CA7b | `data/candles.py:288` | `insert_quarantine` con `OR IGNORE` | ATRAPADA | `test_insert_quarantine_duplicate_is_loud_and_keeps_the_first_row` |
| CA7c | `data/candles.py:288` | `insert_quarantine` con `OR REPLACE` | ATRAPADA | `test_insert_quarantine_duplicate_is_loud_and_keeps_the_first_row` |
| D7 | `data/download.py:133` | `redact_urls` no redacta el fragmento | ATRAPADA | `test_redaction_also_removes_the_fragment[fragmento]` (+1) |
| D9 | `data/download.py:157` | `_without_query` no corta en el fragmento | ATRAPADA | `test_url_outside_the_allowlist_is_reported_without_query[fragmento]` (+2) |
| D19 | `data/download.py:252` | detalle de `past_deadline` sin redactar | ATRAPADA | `test_fetch_error_past_the_deadline_never_carries_the_query_string` |
| D21 | `data/download.py:262` | URL final de otra URL sin redactar | ATRAPADA | `test_response_from_another_url_is_reported_without_its_query` |
| CL3 | `data/cli.py:243` | `paxg-report` `FALLA:` sin redactar | ATRAPADA | `test_cli_paxg_report_failure_never_prints_a_query_string` (en `test_data_paxg.py`) |
| Z4 | `data/download.py:557` | zip: sin rechazo temprano por `file_size` declarado | ATRAPADA | `test_unverified_zip_with_a_csv_over_the_cap_is_not_written[klines]` (+1) |
| Z7 | `data/download.py:569` | zip: copias comparan solo el CRC, no el tamaño | ATRAPADA | `test_copies_with_the_same_crc_and_another_declared_size_are_rejected` |
| Z9 | `data/download.py:563` | zip: un solo miembro, sin exigir `.csv` | ATRAPADA | `test_a_single_member_that_is_not_a_csv_is_rejected` |
| Z14 | `data/download.py:519` | `_ZIP_ERRORS` sin `EOFError` | ATRAPADA | `test_a_member_that_ends_before_its_declared_size_is_a_dump_format_error` |
| Z15 | `data/download.py:519` | `_ZIP_ERRORS` sin `zlib.error` | ATRAPADA | `test_a_corrupt_deflate_stream_is_a_dump_format_error` |
| E6 | `persistence/engine.py:79` | `migrate` no rechaza una transacción abierta | ATRAPADA | `test_migrate_rejects_an_open_transaction_and_leaves_it_to_the_caller` |
| E7 | `persistence/engine.py:93` | `except BaseException` -> `Exception` | ATRAPADA | `test_a_keyboard_interrupt_halfway_rolls_back_the_migration` |
| E8 | `persistence/engine.py:87` | migración callable: `user_version` fuera de la transacción | ATRAPADA | `test_a_callable_migration_and_its_version_are_one_transaction` |
| P1 | `data/paxg.py:221` | `effective_spread` ordena por id y después por tiempo | ATRAPADA | `test_effective_spread_orders_by_time_not_by_id` |
| P1b | `data/paxg.py:221` | `effective_spread` sin desempate por `agg_trade_id` | ATRAPADA | `test_effective_spread_breaks_time_ties_by_agg_trade_id` |
| P2 | `data/paxg.py:470` | solapamiento: rangos que comparten un id no cuentan | ATRAPADA | `test_paxg_report_rejects_two_dumps_that_share_exactly_one_trade` |
| P7 | `data/paxg.py:466` | solapamiento: rangos sin ordenar | ATRAPADA | `test_paxg_report_compares_id_ranges_in_id_order_not_in_name_order` |
| CL6 | `data/cli.py:240` | `paxg-report`: `except` ampliado a `Exception` | ATRAPADA | `test_cli_paxg_report_lets_an_unexpected_error_propagate` (en `test_data_paxg.py`) |
| CL8 | `data/cli.py:122` | `sync`: total sin verificar solo de esta corrida | ATRAPADA | `test_cli_sync_counts_unverified_files_of_the_whole_database` |
| CL10 | `data/cli.py:116` | `sync` no lista los re-verificados | ATRAPADA | `test_cli_sync_lists_files_without_published_checksum` |
| AX5 | `rules/_adx.py:48` | DI+: epsilon (1e-9) en vez de cero exacto | ATRAPADA | `test_adx_smoothed_tr_that_decays_without_reaching_zero_keeps_the_quotient` |
| AX9 | `rules/_adx.py:52` | DX: epsilon (1e-9) en vez de cero exacto | ATRAPADA | `test_adx_di_sum_that_decays_without_reaching_zero_keeps_the_dx` |
| F8 | `data/download.py:433` | `_atomic_write` deja el `.part` si falla | ATRAPADA | `test_atomic_write_leaves_no_temporary_file_when_it_fails` |
| F9 | `data/download.py:420` | `local_checksum_state` sin comparar el nombre | ATRAPADA | `test_local_checksum_state` |
| K10 | `data/download.py:709` | cuarentena guarda solo el primer motivo | ATRAPADA | `test_a_row_with_two_impossible_values_keeps_both_reasons` |
| D11 | `data/download.py:210` | `Content-Length > tope` -> `>=` | ATRAPADA | `test_fetcher_accepts_a_declared_content_length_of_exactly_the_cap` |
| D24 | `data/download.py:271` | `300 <= e.code` -> `300 < e.code` | ATRAPADA | `test_fetcher_turns_a_redirect_into_fetch_error_without_retry[300]` |
| A4c | `data/download.py:788` | aggTrades: rango inferior `<=` -> `<` | ATRAPADA | `test_parse_agg_trades_time_range_includes_its_lower_edge[us]` (+1) |

Notas:

- **Z14** ya no es "sin demostración": el test nuevo arma un miembro que termina antes de su tamaño declarado y, sin `EOFError` en la tupla, falla. La rama no era inalcanzable.
- **AX5 y AX9** las re-apliqué con epsilon `1e-9` y preservando el NaN previo a la siembra (sin eso la mutación sería AX8, que ya caía). No probé otros valores de epsilon.
- **CL3 y CL6** no las atrapa `tests/test_data_cli.py` sino `tests/test_data_paxg.py`, donde viven los tests del subcomando `paxg-report`.

### Vecinas de los 5 bloqueantes

| # | Archivo:línea | Original | Mutado | Resultado | Test que la atrapó |
|---|---|---|---|---|---|
| F7v1 | `data/download.py:480` | `if got != expected: zip_path.unlink()` | `if got != expected: pass` (compara pero no borra) | ATRAPADA | `test_cached_zip_without_local_checksum_is_compared_with_the_published_one` (+1) |
| F7v2 | `data/download.py:478` | borra el zip que difiere y después baja | no lo borra: lo marca y baja encima (el viejo queda si la bajada da 404 o falla) | ATRAPADA | `test_cached_zip_that_differs_from_the_published_one_is_not_kept_on_404` |
| F7v3 | `data/download.py:480` | `if got != expected:` | `if got == expected:` (borra el que coincide) | ATRAPADA | `test_cached_zip_without_checksum_asks_again` (+2) |
| R7v1 | `data/download.py:894` | `... AND filename = ? AND sha256 = ?` | sin `AND sha256 = ?` | EQUIVALENTE | |
| R7v2 | `data/download.py:894` | `... AND filename = ? AND sha256 = ?` | sin `AND filename = ?` | SOBREVIVIO | |
| R7v3 | `data/download.py:894` | `WHERE venue = ? AND symbol = ? ...` | sin `venue = ?` | ATRAPADA | `test_reverification_marks_only_the_file_whose_checksum_appeared` |
| R7v4 | `data/download.py:894` | `WHERE venue = ? AND symbol = ? ...` | sin `symbol = ?` | EQUIVALENTE | |
| Gv1 | `data/gaps.py:179` | `run[-1] + step_ms` (fin exclusivo) | `run[-1]` (el tramo pierde su último minuto) | ATRAPADA | `test_quarantine_known_gaps_are_the_maximal_runs_of_quarantined_minutes[2]` (+9) |
| Gv2 | `data/gaps.py:182` | `t != run[-1] + step_ms` | `t > run[-1] + 2 * step_ms` (une tramos separados por un solo minuto) | ATRAPADA | `test_quarantine_known_gaps_are_the_maximal_runs_of_quarantined_minutes[tres-tramos]` (+1) |
| Gv3 | `data/gaps.py:179` | `run[0]` como inicio | `run[-1]` (el tramo queda solo con su último minuto) | ATRAPADA | `test_quarantine_known_gaps_are_the_maximal_runs_of_quarantined_minutes[2-3]` (+5) |
| Gv4 | `data/gaps.py:181` | `for t in sorted(by_ts):` | `for t in by_ts:` (depende del orden de llegada) | ATRAPADA | `test_quarantine_known_gaps_are_the_maximal_runs_of_quarantined_minutes[2-3]` (+4) |
| K7v1 | `data/download.py:669` | `open_us != (close_raw > _US_THRESHOLD)` | solo ve open en µs con close en ms | ATRAPADA | `test_mixed_units_between_open_and_close_fail_the_file_and_are_never_quarantine[open-ms-close-us]` |
| K7v2 | `data/download.py:669` | `open_us != (close_raw > _US_THRESHOLD)` | solo ve open en ms con close en µs | ATRAPADA | `test_a_structural_error_still_fails_the_whole_file[units_us_ms]` (+1) |
| CAv1 | `data/candles.py:288` | `INSERT INTO candle_quarantine ... VALUES (...)` | agrega `ON CONFLICT DO NOTHING` | ATRAPADA | `test_insert_quarantine_duplicate_is_loud_and_keeps_the_first_row` |
| CAv2 | `data/candles.py:288` | `INSERT INTO candle_quarantine ... VALUES (...)` | agrega `ON CONFLICT (clave) DO UPDATE SET quarantined_at_ms = excluded.quarantined_at_ms` (conserva motivo y fila, pisa solo la fecha) | ATRAPADA | `test_insert_quarantine_duplicate_is_loud_and_keeps_the_first_row` |

Lectura por bloqueante:

- **F7:** especificado. Caen el no comparar, el comparar sin borrar, el dejar el zip viejo cuando la bajada falla y la condición invertida.
- **G1/G2/G6:** especificado por propiedad. Caen ensanchar por cualquiera de los dos lados, achicar por cualquiera de los dos, unir tramos separados por un solo minuto y depender del orden de entrada. A cada vecina la atrapan entre 2 y 10 tests, incluidos los casos fijos, no solo el property test de hypothesis.
- **K7:** especificado en las dos direcciones; cada mitad del chequeo tiene su propio caso.
- **CA7b/CA7c:** especificado. Caen las cuatro formas probadas de silenciar o pisar el duplicado, incluida la que solo pisa `quarantined_at_ms`.
- **R7:** `venue` y el par `filename + sha256` están especificados; `filename` por separado, no (R7v2).

---

## Sobreviviente VALE LA PENA

### R7v2. `_reverify` sin `filename` en el `WHERE`: marca verificado todo archivo de la serie con el mismo sha256

- **Mutación** (`download.py:894`): `" WHERE venue = ? AND symbol = ? AND dataset = ? AND filename = ? AND sha256 = ?"` pasa a `" WHERE venue = ? AND symbol = ? AND dataset = ? AND sha256 = ?"`, con los parámetros ajustados. Suite completa: `1237 passed`, código 0.
- **Por qué sobrevive:** en `test_reverification_marks_only_the_file_whose_checksum_appeared` los dos diarios de la serie tienen contenido distinto, así que su sha256 distingue los archivos tan bien como el nombre. El test fija `venue` (R7v3 cae) y fija el par `filename + sha256` (R7 cae), pero no `filename` por separado.
- **Error real:** dos archivos de una misma serie con los mismos bytes, ingeridos sin `.CHECKSUM`; aparece el `.CHECKSUM` de uno. El otro queda marcado verificado sin que nadie haya pedido su `.CHECKSUM`, y no se vuelve a pedir. Necesita que Binance publique el mismo zip bajo dos nombres: un error de empaquetado raro.
- **Demostración ejecutada** (el mismo zip servido como `03-01` y `03-02`, sin `.CHECKSUM`; después se publica el de `03-01`):

```
original: reverified [03-01] unverified [03-02] | ingest_log: [(03-01, 1), (03-02, 0)] | count_unverified: 1
          corrida siguiente: unverified [03-02]
mutante : reverified [03-01] unverified []      | ingest_log: [(03-01, 1), (03-02, 1)] | count_unverified: 0
          corrida siguiente: unverified []
```

(Los nombres completos son `PAXGUSDT-1m-2024-03-01.zip` y `PAXGUSDT-1m-2024-03-02.zip`.)

- **Test que falta:** en el test de R7, un tercer archivo de la misma serie con exactamente los mismos bytes que el que se re-verifica (el mismo zip publicado bajo otro nombre). Afirma que sigue en `checksum_verified = 0` y que la corrida siguiente pide su `.CHECKSUM`.
- **Gravedad: VALE LA PENA, prioridad baja.** No la marco bloqueante: no toca velas ni pisa datos, el archivo que queda mal marcado tiene de verdad el mismo contenido que uno verificado, y el escenario depende de un error de empaquetado de Binance. A mi juicio no frena el merge.
- **Observación al margen (fuera del alcance, no la investigué):** para armar la demostración, `sync_symbol` ingirió sin quejarse un zip llamado `PAXGUSDT-1m-2024-03-02.zip` cuyas velas son del 2024-03-01. No verifiqué si algún chequeo posterior (el reporte de huecos, por ejemplo) lo delata.

---

## Equivalentes

| # | Mutación | Por qué no cambia nada |
|---|---|---|
| R7v1 | `download.py:894`: el `UPDATE` sin `AND sha256 = ?` | `ingest_log` tiene `UNIQUE (venue, symbol, dataset, filename)`: con `filename` en el `WHERE` hay a lo sumo una fila. Su sha256 es `logged_sha` (lo lee `_ingested` con esa misma clave, en la misma conexión, justo antes) y `_reverify` ya lanzó `ChecksumMismatch` en la línea 880 si `expected != logged_sha`. Al llegar al `UPDATE`, la condición de sha es siempre verdadera. Razonado sobre el código y el DDL, no ejecutado. Deja de ser equivalente si otro llamador pasa un `logged_sha` que no sale de esa fila |
| R7v4 | `download.py:894`: el `UPDATE` sin `symbol = ?` | `DumpRef.filename` es `{symbol}-{intervalo}-{periodo}.zip` y el símbolo validado no lleva guion, así que el nombre de archivo ya determina el símbolo. Razonado, no ejecutado. La venue no está en el nombre, y por eso R7v3 sí cae |

Los 5 equivalentes del v0.7 (F14, Z16, X1b, G4, G5) no se volvieron a correr: el encargo pidió solo las sobrevivientes. F14 dependía de que el bloque de F7 siguiera en pie, y ese bloque ahora tiene dos tests propios.

---

## Cómo se corrió

- **Montaje:** worktree en `e8b4dd3`, `PYTHONPATH` al `src` del worktree, verificado antes de empezar y de nuevo por el lanzador y por la demostración. Línea de base: `1237 passed`, código 0. Control C1: atrapado por 6 tests, con `pytest-xdist`, así que los workers también importan del worktree.
- **Cada mutación:** una por vez y en serie, un solo pytest a la vez, con `-p no:cacheprovider -n 4 --dist loadfile`. Primero los archivos de tests del módulo; si pasaban, la suite completa (corrió 5 veces: CL3 y CL6, que caen ahí porque sus tests viven en otro archivo, y R7v1, R7v2 y R7v4, que pasaron). Decisión por código de salida. Revertir con `git checkout` y verificar `git diff --quiet` después de cada una.
- **Desvíos del procedimiento del agente:** (1) las mutaciones las aplicó un script por reemplazo exacto de texto, que falla si el original no aparece exactamente una vez y descarta mutantes que no compilan, no la herramienta Edit; igual que en el v0.7. (2) Los tests del módulo corrieron sin `-x`, para poder contar los "(+N)".
- **Property test:** ninguna mutación quedó atrapada solo por hypothesis. Las de `gaps.py` caen también por casos fijos.
- **Demostración de R7v2:** un script corrido sobre el original y sobre el mutante, sin red (`FakeHttp`), con la base y los zips en una carpeta temporal del scratchpad. La primera versión del script frenó por su propia guarda de importación, que estaba mal escrita (comparaba rutas con barras distintas); la corregí y la volví a correr.
- **No hecho:** no amplié el alcance. No re-corrí las 135 atrapadas ni los 5 equivalentes del v0.7, ni muté nada fuera de las 36 y sus vecinas. No toqué `data/`.

## Cierre

- Worktree `sr-aurum-mutacion-1791165262-1968` borrado; `git worktree list` muestra solo el principal, en `1fb9a92 [Fase_1-Datos]` (el commit de documentación que apareció durante la corrida, ver arriba).
- Árbol del usuario intacto: `git status --porcelain` igual al del inicio. Lo único que agrega esta corrida es este reporte, sin commitear.
- **Confianza: ALTA** en la clasificación atrapada/sobrevive (código de salida, control atrapado, guarda de importación). **MEDIA** en las dos equivalencias (R7v1, R7v4), que están razonadas y no ejecutadas.
