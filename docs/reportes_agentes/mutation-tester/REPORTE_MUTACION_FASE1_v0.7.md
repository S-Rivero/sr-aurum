# Mutation testing, Fase 1 (Datos): pasada previa al merge (v0.7)

- **Alcance:** rango `8ec334b..993739e` (todo lo posterior a la corrida v0.6). Código mutado: `src/sr_aurum/data/download.py`, `candles.py`, `schema.py`, `gaps.py`, `cli.py`, `external.py`, `manifest.py`, `paxg.py`, `src/sr_aurum/persistence/engine.py` y, en `src/sr_aurum/rules/`, los `_warmup_*` y `_calc_adx`.
- **Commit mutado:** `993739e` (HEAD de `Fase_1-Datos`), en un worktree desechable. Los dos archivos sin commitear del usuario (`PROMPT_ORQUESTADOR.md`, `docs/research/PROPUESTA_EXPLORATORIO.md`) no estaban en el worktree; no son código.
- **Resultado:** **135 atrapadas de 176** (más 1 control, atrapado). 36 sobrevivientes y 5 equivalentes.
- **Bloqueantes: 5 hallazgos (8 mutaciones):** F7, R7, G1/G2/G6, K7, CA7b/CA7c.
- **REDISEÑO DE TESTS para `gaps.quarantine_known_gaps`:** 5 de 6 mutaciones sobreviven (3 reales, 2 equivalentes).
- **Fuera de mutación (H0):** hay un test intermitente, `test_sync_reports_progress_one_line_per_file`. Falló solo en al menos 5 de unas 183 corridas de la suite y tapó dos sobrevivientes en la primera pasada.
- **Warmups y ADX plano:** los 11 escalones de warmup caen, todos por el test de margen 1,5x. El ADX con velas planas está bien especificado salvo el "solo el cero exacto" (AX5, AX9).
- **Agente:** `mutation-tester`, una corrida, worktree `sr-aurum-mutacion-1791121104-1036` y subcarpeta propia en el scratchpad.
- **Fecha:** 2026-10-04.

## Resumen

| Grupo | Mutaciones | Atrapadas | Sobrevivientes | Equivalentes |
|---|---|---|---|---|
| Fetcher, allowlist, deadline, redacción (D) | 27 | 21 | 6 (D7, D9, D11, D19, D21, D24) | 0 |
| `fetch_dump`, checksum, UTF-8 (F) | 14 | 10 | 3 (F7, F8, F9) | 1 (F14) |
| Zips: `_csv_member`, `_read_rows` (Z) | 16 | 10 | 5 (Z4, Z7, Z9, Z14, Z15) | 1 (Z16) |
| `parse_klines` y cuarentena (K) | 13 | 11 | 2 (K7, K10) | 0 |
| `sync_symbol`, `_log_ingest` (L) | 8 | 8 | 0 | 0 |
| `_reverify` (R) | 8 | 7 | 1 (R7) | 0 |
| aggTrades en µs, plan y descarga (A) | 13 | 12 | 1 (A4c) | 0 |
| `paxg.py` (P) | 9 | 5 | 4 (P1, P1b, P2, P7) | 0 |
| `cli.py` (CL) | 12 | 8 | 4 (CL3, CL6, CL8, CL10) | 0 |
| `gaps.py`, huecos por cuarentena (G) | 6 | 1 | 3 (G1, G2, G6) | 2 (G4, G5) |
| `schema.py`, migración 2 (S) | 7 | 7 | 0 | 0 |
| `engine.py`, migraciones atómicas (E) | 6 | 3 | 3 (E6, E7, E8) | 0 |
| Símbolo y `candles.py` (CA) | 13 | 11 | 2 (CA7b, CA7c) | 0 |
| `external.py` (X) | 4 | 3 | 0 | 1 (X1b) |
| `_warmup_*` (W) | 11 | 11 | 0 | 0 |
| `_calc_adx` con velas planas (AX) | 9 | 7 | 2 (AX5, AX9) | 0 |
| **Total** | **176** | **135** | **36** | **5** |

| Gravedad | Cantidad | Qué |
|---|---|---|
| BLOQUEANTE | 8 mutaciones, 5 hallazgos | F7 (zip en disco aceptado como verificado sin comparar), R7 (una re-verificación marca verificados todos los archivos de la serie), G1/G2/G6 (huecos reales declarados "explicados por cuarentena"), K7 (unidades mezcladas van a cuarentena en vez de fallar el archivo), CA7b/CA7c (duplicado de cuarentena silenciado o pisado) |
| VALE LA PENA | 28 | Seguridad de mensajes: D7, D9, D19, D21, CL3. Zips: Z4, Z7, Z9, Z15, Z14. Migraciones: E8, E7, E6. PAXG: P1, P1b, P2, P7. CLI: CL6, CL8, CL10. ADX: AX5, AX9. Resto: F8, F9, K10, D11, D24, A4c |

Respuesta corta a lo que pidió el encargo:

1. **Cuarentena.** Qué va a cuarentena y qué falla el archivo está bien especificado (K1, K1b, K2, K5, CA4 a CA6b atrapadas), igual que el tope (K3, K3b), el archivo sin velas válidas (K4), que la fila en cuarentena nunca entra a `candles` (K6) y la atomicidad con `ingest_log` (L1). Tres agujeros: unidades mezcladas entre `open_time` y `close_time` (K7), el INSERT sin `ON CONFLICT` (CA7b, CA7c) y la explicación de huecos por cuarentena (G1, G2, G6).
2. **Re-verificación de checksum.** Las comparaciones caen (R1, R2), y el no re-ingerir lo fija `test_checksum_published_later_reverifies_against_the_kept_zip`. El `WHERE` del `UPDATE` no está especificado (R7): todos los tests usan un solo archivo sin verificar.
3. **Migraciones atómicas.** El rollback ante falla cae para SQL y para callable (E1, E2, E3). No está cubierto que el `user_version` de una migración callable vaya dentro de la transacción (E8), el rollback ante `KeyboardInterrupt` (E7) ni el rechazo de una transacción abierta (E6). Hoy no hay ninguna migración callable.
4. **Integridad de descarga.** Checksum, tamaños, deadline, allowlist, redirecciones, método, cifrado, duplicados no idénticos y UTF-8: todo cae, salvo F7 (bloqueante), el rechazo temprano por `file_size` en el camino sin `.CHECKSUM` (Z4), la comparación de tamaño entre copias (Z7), el miembro único sin extensión `.csv` (Z9) y `zlib.error` como error de serie (Z15).
5. **Seguridad de mensajes.** Userinfo, query, mayúsculas y caracteres de control caen. No está cubierto el fragmento (`#`) en `redact_urls` ni en `_without_query` (D7, D9), ni la redacción en dos mensajes del fetcher (D19, D21) ni en `FALLA:` de `paxg-report` (CL3).
6. **aggTrades en µs.** Conversión, precisión sub-milisegundo, unidades mezcladas, rango, ids crecientes y agrupado por hora: todo cae salvo el borde inferior del rango (A4c). El orden `(ts_us, agg_trade_id)` de `effective_spread` no está especificado (P1, P1b).
7. **Warmups.** Bajar cualquier multiplicador un escalón falla `test_recursive_warmup_keeps_the_minimum_margin` o `test_rule_warmup_keeps_the_minimum_margin` (W1 a W10). El `min` en vez de `max` del par de EMAs (WU8 del v0.6, bloqueante entonces) ahora cae (W2b). El pedido de rediseño del v0.6 quedó resuelto.

---

## H0. Test intermitente: `test_sync_reports_progress_one_line_per_file` (fuera de mutación, va primero)

Falló con `ChecksumMismatch` en corridas donde la mutación no podía tocarlo (E7 muta `persistence/engine.py`, AX4 muta `_adx.py`, Z7 muta la comparación de copias en zips). Lo vi en al menos 5 de unas 183 corridas de la suite completa: D16, K3b, Z7, E7 y AX4.

Causa: el test publica el zip de `2024-03-01` sin `.CHECKSUM`, sincroniza, y después llama de nuevo a `_serve(routes, _d("2024-03-01"))`, que **vuelve a generar el zip**. `_zip` usa `zf.writestr(nombre, texto)`, que guarda la hora local actual en la entrada, con resolución de 2 segundos. Si el reloj cruza un límite de 2 s entre las dos llamadas, los bytes del zip cambian, el sha del `.CHECKSUM` nuevo no coincide con el ingerido y `_reverify` falla, con razón.

Demostración ejecutada (mismo contenido, 2,1 s de diferencia):

```
mismo contenido, 2,1 s despues: 6f3ff0089023 1d43d95773b8
```

Consecuencias:

- El CI de la Fase 1 da rojo al azar, del orden del 3% de las corridas.
- En esta corrida tapó dos sobrevivientes: Z7 y E7 figuraban como atrapadas solo por este test. Las volví a correr dos veces cada una y sobreviven (`1179 passed`, código 0, las cuatro veces).

Qué hacer (no lo arreglo): que el test calcule el `.CHECKSUM` sobre el zip ya publicado (`_checksum(routes[ref.url], ref.filename)`, como hace `test_checksum_published_later_reverifies_against_the_kept_zip`), o que `_zip` fije `date_time` con un `ZipInfo`. Lo segundo cubre también a cualquier test futuro que regenere un zip.

---

## REDISEÑO DE TESTS: `gaps.quarantine_known_gaps`

De las 6 mutaciones del módulo, 5 sobreviven: 3 reales (G1, G2, G6) y 2 equivalentes (G4, G5). La única atrapada es la precedencia del YAML (G3).

La función no tiene tests propios: se prueba solo a través de `summarize_gaps`, con tres casos (dos minutos consecutivos rotos, un minuto roto al borde de la cola del día, y el YAML). Ninguno tiene un hueco real pegado a un minuto en cuarentena ni dos tramos de cuarentena separados. Los tres agujeros son del mismo tipo: **el hueco conocido que sale de la cuarentena puede ser más ancho que la cuarentena, y un hueco real queda "explicado"**. Es el reporte que sostiene "51 huecos, 0 sin explicar".

Lo que falta es especificar la función con una propiedad, no parchear caso por caso:

- **Propiedad:** para cualquier conjunto de minutos en cuarentena, la unión de los `KnownGap` devueltos es exactamente ese conjunto de minutos (ni uno más), y cada `KnownGap` es un tramo máximo de minutos consecutivos. Con hypothesis sobre conjuntos chicos de minutos, o con casos fijos: `{2}`, `{2, 3}`, `{2, 9}`, `{2, 3, 9}`.
- **Casos de `summarize_gaps`:** un minuto faltante de verdad justo antes de uno en cuarentena, uno justo después, y un tramo faltante entre dos minutos en cuarentena: los tres quedan **sin explicar**.

Demostración ejecutada (minutos relativos al inicio; `conocidos` es lo que devuelve `quarantine_known_gaps`):

```
G1  cuarentena en 2 y 9; faltan de verdad los minutos 4 a 6
  original: conocidos [(2, 3), (9, 10)] | explicados [(2, 3), (9, 10)] | sin explicar [(4, 7)]
  mutante : conocidos [(2, 10)]         | explicados [(2, 3), (4, 7), (9, 10)] | sin explicar []
G2  cuarentena en 2; falta de verdad el minuto 3
  original: conocidos [(2, 3)] | explicados [] | sin explicar [(2, 4)]
  mutante : conocidos [(2, 4)] | explicados [(2, 4)] | sin explicar []
G6  cuarentena en 3; falta de verdad el minuto 2
  original: conocidos [(3, 4)] | explicados [] | sin explicar [(2, 4)]
  mutante : conocidos [(2, 4)] | explicados [(2, 4)] | sin explicar []
```

---

## Tabla de resultados

Una fila por mutación. El texto exacto original y mutado de cada sobreviviente está en su sección. "(+N)" son otros tests que también fallaron.

| # | Archivo:línea | Mutación | Resultado | Test que la atrapó |
|---|---|---|---|---|
| C1 (control) | `data/candles.py:148` | control: ON CONFLICT DO NOTHING -> INSERT OR REPLACE | ATRAPADA | `test_daily_then_monthly_same_month_is_consistent` (+8) |
| D1 | `data/download.py:173` | allowlist: netloc -> hostname (acepta userinfo y puerto) | ATRAPADA | `test_fetcher_rejects_hosts_outside_the_allowlist_before_any_request[https://user@data.binance.vision/x.zip]` (+3) |
| D2 | `data/download.py:167` | _check_url acepta HTTPS:// en mayusculas | ATRAPADA | `test_fetcher_rejects_urls_that_escape_redaction_before_any_request[mayusculas]` (+1) |
| D3 | `data/download.py:167` | _check_url sin el chequeo de ASCII imprimible | ATRAPADA | `test_fetcher_rejects_urls_that_escape_redaction_before_any_request[espacio]` (+3) |
| D4 | `data/download.py:185` | _NoRedirect sigue la redireccion | ATRAPADA | `test_real_opener_does_not_follow_redirects` |
| D5 | `data/download.py:261` | sin el chequeo final != url | ATRAPADA | `test_fetcher_requires_https_also_after_redirects` (+1) |
| D6 | `data/download.py:133` | redact_urls sin IGNORECASE | ATRAPADA | `test_redaction_ignores_the_case_of_the_scheme` |
| D7 | `data/download.py:133` | redact_urls no redacta el fragmento | SOBREVIVIO |  |
| D8 | `data/download.py:157` | _without_query deja el userinfo | ATRAPADA | `test_url_rejection_does_not_echo_the_userinfo[allowlist]` (+3) |
| D9 | `data/download.py:157` | _without_query no corta en el fragmento | SOBREVIVIO |  |
| D10 | `data/download.py:222` | tope de bytes leidos deshabilitado | ATRAPADA | `test_fetcher_caps_the_bytes_read_without_content_length` |
| D11 | `data/download.py:210` | Content-Length > tope -> >= | SOBREVIVIO |  |
| D12 | `data/download.py:210` | sin chequeo de Content-Length declarado | ATRAPADA | `test_fetcher_rejects_a_declared_content_length_over_the_cap` |
| D13 | `data/download.py:216` | sin deadline entre bloques del cuerpo | ATRAPADA | `test_fetcher_gives_up_on_a_download_past_the_deadline_without_retry` (+1) |
| D14 | `data/download.py:218` | read1 -> read (espera a juntar n bytes) | ATRAPADA | `test_small_chunks_do_not_multiply_the_memory` |
| D15 | `data/download.py:273` | 4xx se reintenta como 5xx | ATRAPADA | `test_fetcher_fails_fast_on_4xx_and_returns_none_on_404` |
| D16 | `data/download.py:269` | 403 tratado como 404 (None): degrada a "sin checksum" | ATRAPADA | `test_fetcher_fails_fast_on_4xx_and_returns_none_on_404` (+1) |
| D17 | `data/download.py:256` | sin deadline antes de cada apertura | ATRAPADA | `test_fetcher_does_not_open_again_past_the_deadline` |
| D18 | `data/download.py:279` | sin deadline antes de la espera de reintento | ATRAPADA | `test_fetcher_does_not_wait_for_a_retry_past_the_deadline` |
| D19 | `data/download.py:252` | detalle de past_deadline sin redactar | SOBREVIVIO |  |
| D20 | `data/download.py:282` | detalle del fallo final sin redactar | ATRAPADA | `test_fetch_errors_never_carry_the_query_string[error1]` |
| D21 | `data/download.py:262` | URL final de otra URL sin redactar | SOBREVIVIO |  |
| D22 | `data/download.py:244` | safe = url sin redactar en el fetcher | ATRAPADA | `test_invalid_url_from_http_client_is_not_retried_and_not_echoed` (+2) |
| D23 | `data/download.py:264` | InvalidURL se reintenta (cae en la rama de red) | ATRAPADA | `test_invalid_url_from_http_client_is_not_retried_and_not_echoed` |
| D24 | `data/download.py:271` | 3xx sin mensaje propio (300 cae en HTTP generico) | SOBREVIVIO |  |
| D25 | `data/download.py:170` | _check_url: mensaje de rechazo con la URL entera (primer raise) | ATRAPADA | `test_fetcher_rejects_urls_that_escape_redaction_before_any_request[mayusculas]` (+7) |
| D26 | `data/download.py:174` | _check_url: mensaje de rechazo con la URL entera (segundo raise) | ATRAPADA | `test_url_outside_the_allowlist_is_reported_without_query` (+2) |
| D27 | `data/download.py:245` | deadline total al doble | ATRAPADA | `test_fetcher_gives_up_on_a_download_past_the_deadline_without_retry` (+3) |
| F1 | `data/download.py:487` | acepta el zip aunque el sha no coincida | ATRAPADA | `test_checksum_mismatch_deletes_file_and_raises` (+6) |
| F2 | `data/download.py:403` | .CHECKSUM que nombra otro archivo se acepta | ATRAPADA | `test_checksum_naming_another_file_is_rejected` |
| F3 | `data/download.py:451` | zip en disco con .CHECKSUM local: se confia sin comparar | ATRAPADA | `test_corrupt_cached_zip_is_downloaded_again` |
| F4 | `data/download.py:474` | zip sin .CHECKSUM recien bajado: sin chequeo de integridad | ATRAPADA | `test_unverified_zip_with_bad_crc_is_not_written` |
| F5 | `data/download.py:468` | zip cacheado sin .CHECKSUM se reporta como verificado | ATRAPADA | `test_cached_zip_without_checksum_asks_again` (+1) |
| F6 | `data/download.py:490` | no guarda el .CHECKSUM al lado del zip | ATRAPADA | `test_fetch_verifies_and_stores_zip_and_checksum` (+5) |
| F7 | `data/download.py:478` | zip en disco sin .CHECKSUM local: se acepta sin comparar con el publicado | SOBREVIVIO |  |
| F8 | `data/download.py:433` | _atomic_write deja el .part si falla | SOBREVIVIO |  |
| F9 | `data/download.py:420` | local_checksum_state sin comparar el nombre | SOBREVIVIO |  |
| F10 | `data/download.py:420` | local_checksum_state sin comparar el sha | ATRAPADA | `test_paxg_report_says_which_zips_are_not_verified` |
| F11 | `data/download.py:418` | local_checksum_state: .CHECKSUM no UTF-8 cuenta como ok | ATRAPADA | `test_paxg_report_counts_an_undecodable_checksum_as_not_matching` |
| F12 | `data/download.py:393` | decode_utf8 reemplaza bytes invalidos en vez de fallar | ATRAPADA | `test_a_csv_that_is_not_utf8_is_a_dump_format_error` (+2) |
| F13 | `data/download.py:467` | zip cacheado sin .CHECKSUM: sin chequeo de integridad | ATRAPADA | `test_broken_unverified_zip_on_disk_is_downloaded_again` |
| F14 | `data/download.py:453` | zip corrupto en disco con .CHECKSUM local: no se borra | EQUIVALENTE |  |
| Z1 | `data/download.py:544` | zip: acepta bzip2 | ATRAPADA | `test_entries_that_are_not_identical_copies_are_rejected[bzip2]` (+1) |
| Z2 | `data/download.py:550` | zip: sin rechazo de entrada cifrada | ATRAPADA | `test_an_encrypted_entry_is_a_dump_format_error[la-que-se-lee]` (+1) |
| Z3 | `data/download.py:557` | zip: tope por entrada > -> >= | ATRAPADA | `test_parse_rejects_a_csv_over_the_uncompressed_cap` |
| Z4 | `data/download.py:557` | zip: sin rechazo temprano por file_size declarado | SOBREVIVIO |  |
| Z5 | `data/download.py:569` | zip: copias sin comparar ni tamano ni CRC | ATRAPADA | `test_entries_that_are_not_identical_copies_are_rejected[otro-crc]` (+1) |
| Z6 | `data/download.py:569` | zip: copias comparan solo el tamano, no el CRC | ATRAPADA | `test_entries_that_are_not_identical_copies_are_rejected[otro-crc]` |
| Z7 | `data/download.py:569` | zip: copias comparan solo el CRC, no el tamano | SOBREVIVIO |  |
| Z8 | `data/download.py:568` | zip: copias con cualquier nombre .csv | ATRAPADA | `test_entries_that_are_not_identical_copies_are_rejected[otro-nombre]` (+2) |
| Z9 | `data/download.py:563` | zip: un solo miembro, sin exigir .csv | SOBREVIVIO |  |
| Z10 | `data/download.py:599` | _read_rows: read() sin tope | ATRAPADA | `test_a_lying_file_size_does_not_decompress_past_the_cap` |
| Z11 | `data/download.py:602` | _read_rows: CSV sobre el tope se trunca en silencio | ATRAPADA | `test_the_bounded_read_rejects_a_csv_over_the_cap_whatever_file_size_says` |
| Z12 | `data/download.py:602` | _read_rows: tope > -> >= | ATRAPADA | `test_parse_rejects_a_csv_over_the_uncompressed_cap` |
| Z13 | `data/download.py:583` | _check_zip_integrity sin testzip (CRC) | ATRAPADA | `test_unverified_zip_with_bad_crc_is_not_written` |
| Z14 | `data/download.py:519` | _ZIP_ERRORS sin EOFError | SOBREVIVIO |  |
| Z15 | `data/download.py:519` | _ZIP_ERRORS sin zlib.error | SOBREVIVIO |  |
| Z16 | `data/download.py:569` | copias identicas: lee la ultima en vez de la primera | EQUIVALENTE |  |
| K1 | `data/download.py:693` | span de otro intervalo ya no es estructura (va a cuarentena) | ATRAPADA | `test_parse_rejects_other_interval[1h-x24-ms]` (+11) |
| K1b | `data/download.py:693` | span de otro intervalo: solo desde 6 minutos (3m y 5m a cuarentena) | ATRAPADA | `test_parse_rejects_other_interval[3m-x2-ms]` (+1) |
| K2 | `data/download.py:698` | close_time distinto de open+59.999 ya no manda a cuarentena | ATRAPADA | `test_a_file_with_only_quarantined_rows_fails` (+11) |
| K3 | `data/download.py:710` | tope de cuarentena > -> >= | ATRAPADA | `test_up_to_the_cap_is_quarantine_and_one_more_fails_the_whole_file` |
| K3b | `data/download.py:513` | MAX_QUARANTINE_PER_FILE 10 -> 11 | ATRAPADA | `test_up_to_the_cap_is_quarantine_and_one_more_fails_the_whole_file` (+1) |
| K4 | `data/download.py:717` | archivo sin velas validas ya no falla | ATRAPADA | `test_a_file_with_only_quarantined_rows_fails` |
| K5 | `data/download.py:702` | grilla/rango (estructura) tambien a cuarentena | ATRAPADA | `test_a_structural_error_still_fails_the_whole_file[grid]` (+2) |
| K6 | `data/download.py:706` | la fila en cuarentena TAMBIEN entra a candles | ATRAPADA | `test_a_file_with_only_quarantined_rows_fails` (+11) |
| K7 | `data/download.py:669` | open/close en unidades distintas ya no falla | SOBREVIVIO |  |
| K8 | `data/download.py:709` | fila de cuarentena corrida en uno | ATRAPADA | `test_a_file_with_only_quarantined_rows_fails` (+11) |
| K9 | `data/download.py:709` | raw de cuarentena unido con ; en vez de , | ATRAPADA | `test_real_anomaly_is_quarantined_and_the_rest_of_the_file_is_ingested[spot-BTCUSDT-2019-06]` (+11) |
| K10 | `data/download.py:709` | cuarentena guarda solo el primer motivo | SOBREVIVIO |  |
| K11 | `data/download.py:709` | ts_ms de cuarentena: open_time crudo en vez de ms | ATRAPADA | `test_close_time_span_of_1m_is_exact[us]` |
| L1 | `data/download.py:928` | cuarentena en transaccion aparte de ingest_log | ATRAPADA | `test_a_failed_quarantine_write_rolls_back_the_ingest_log_row` |
| L2 | `data/download.py:922` | ingest_log.rows cuenta tambien la cuarentena | ATRAPADA | `test_real_anomaly_is_quarantined_and_the_rest_of_the_file_is_ingested[spot-BTCUSDT-2019-06]` (+5) |
| L4 | `data/download.py:1019` | zip sin verificar que no parsea queda como cache | ATRAPADA | `test_unverified_zip_that_does_not_parse_is_removed` |
| L5 | `data/download.py:1012` | archivo nuevo sin .CHECKSUM no entra a unverified | ATRAPADA | `test_unverified_file_is_reported_in_every_run_until_checksum_appears` (+1) |
| L6 | `data/download.py:1027` | SyncReport.quarantined no acumula | ATRAPADA | `test_real_anomaly_is_quarantined_and_the_rest_of_the_file_is_ingested[spot-BTCUSDT-2019-06]` (+9) |
| L8 | `data/download.py:1032` | linea de progreso sin la cuenta de cuarentena | ATRAPADA | `test_sync_progress_counts_quarantined_rows` |
| L9 | `data/download.py:1034` | linea de progreso sin "sin .CHECKSUM publicado" | ATRAPADA | `test_sync_reports_progress_one_line_per_file` |
| L10 | `data/download.py:921` | _log_ingest registra checksum_verified = 1 siempre | ATRAPADA | `test_sync_reports_progress_one_line_per_file` (+6) |
| R1 | `data/download.py:880` | _reverify: .CHECKSUM distinto al sha ingerido se acepta | ATRAPADA | `test_reverification_mismatch_fails_loud_and_keeps_the_mark` |
| R2 | `data/download.py:888` | _reverify: zip en disco distinto al publicado se acepta | ATRAPADA | `test_reverification_rejects_a_zip_on_disk_that_changed` |
| R3 | `data/download.py:876` | _reverify: 404 del .CHECKSUM cuenta como re-verificado | ATRAPADA | `test_sync_reports_progress_one_line_per_file` (+2) |
| R4 | `data/download.py:996` | sync: los no verificados no se re-verifican ni se listan | ATRAPADA | `test_sync_reports_progress_one_line_per_file` (+5) |
| R5 | `data/download.py:998` | sync: reverified y unverified cruzados | ATRAPADA | `test_unverified_file_is_reported_in_every_run_until_checksum_appears` (+2) |
| R6 | `data/download.py:890` | _reverify no guarda el .CHECKSUM al lado del zip | ATRAPADA | `test_checksum_published_later_reverifies_against_the_kept_zip` |
| R7 | `data/download.py:894` | _reverify marca verificados TODOS los archivos de la serie | SOBREVIVIO |  |
| R8 | `data/download.py:893` | _reverify no marca verificado en la base | ATRAPADA | `test_checksum_published_later_reverifies_against_the_kept_zip` |
| A1 | `data/download.py:787` | aggTrades: µs truncado a ms (pierde precision sub-ms) | ATRAPADA | `test_parse_agg_trades_keeps_sub_millisecond_microseconds` |
| A1b | `data/download.py:787` | aggTrades: ms sin convertir a µs correctamente (x1000 + 1) | ATRAPADA | `test_parse_agg_trades_keeps_sub_millisecond_microseconds` |
| A2 | `data/download.py:782` | aggTrades: unidades mezcladas no fallan | ATRAPADA | `test_parse_agg_trades_rejects_mixed_units_in_one_file[1710374400000-1710374400000001]` (+1) |
| A3 | `data/download.py:771` | aggTrades: id repetido se acepta (<= -> <) | ATRAPADA | `test_parse_agg_trades_rejects_ids_that_do_not_increase[1]` |
| A3b | `data/download.py:771` | aggTrades: sin chequeo de ids crecientes | ATRAPADA | `test_parse_agg_trades_rejects_ids_that_do_not_increase[1]` (+1) |
| A4 | `data/download.py:788` | aggTrades: sin chequeo de rango de tiempo | ATRAPADA | `test_parse_agg_trades_rejects_time_out_of_range[1710374400]` (+1) |
| A4b | `data/download.py:788` | aggTrades: rango superior < -> <= | ATRAPADA | `test_parse_agg_trades_rejects_time_out_of_range[4102444800000000]` |
| A4c | `data/download.py:788` | aggTrades: rango inferior <= -> < | SOBREVIVIO |  |
| A5 | `data/download.py:1086` | plan_agg_trades: el ultimo mes completo no se pide | ATRAPADA | `test_agg_trades_plan_is_complete_months_only` (+7) |
| A5b | `data/download.py:1084` | plan_agg_trades: pide el mes parcial del principio | ATRAPADA | `test_agg_trades_plan_is_complete_months_only` |
| A6 | `data/download.py:1148` | fetch_agg_trades: cualquier pedido cuenta como bajado | ATRAPADA | `test_agg_trades_without_published_checksum_is_listed_unverified` |
| A7 | `data/download.py:1152` | fetch_agg_trades: sin verificar no se lista | ATRAPADA | `test_agg_trades_without_published_checksum_is_listed_unverified` |
| A8 | `data/download.py:1142` | fetch_agg_trades: 404 despues del listado cuenta como no listado | ATRAPADA | `test_agg_trades_404_before_listing_is_normal_and_after_is_missing` (+1) |
| P1 | `data/paxg.py:221` | effective_spread ordena por id y despues por tiempo | SOBREVIVIO |  |
| P1b | `data/paxg.py:221` | effective_spread sin desempate por agg_trade_id | SOBREVIVIO |  |
| P1c | `data/paxg.py:227` | agrupado por hora con HOUR_MS sobre µs | ATRAPADA | `test_effective_spread_from_synthetic_trades` (+5) |
| P2 | `data/paxg.py:470` | solapamiento: rangos que comparten un id no cuentan | SOBREVIVIO |  |
| P3 | `data/paxg.py:440` | patron de nombres acepta sufijos como " (1)" | ATRAPADA | `test_paxg_report_ignores_zips_outside_the_name_pattern_and_lists_them[PAXGUSDT-aggTrades-2024-01-12` |
| P4 | `data/paxg.py:510` | informe no marca los zips sin .CHECKSUM | ATRAPADA | `test_paxg_report_says_which_zips_are_not_verified` |
| P5 | `data/paxg.py:473` | solapamiento: un solo par no falla | ATRAPADA | `test_paxg_report_rejects_a_monthly_and_a_daily_of_the_same_month` (+2) |
| P6 | `data/paxg.py:266` | indice horario interpretado en ms | ATRAPADA | `test_effective_spread_from_synthetic_trades` (+11) |
| CL1 | `data/cli.py:66` | _print_failures sin redactar | ATRAPADA | `test_cli_failures_never_print_a_query_string` |
| CL2 | `data/cli.py:243` | paxg-report con FALLA sale con 0 | ATRAPADA | `test_cli_paxg_report_overlap_exits_1_naming_the_files` (+3) |
| CL3 | `data/cli.py:243` | paxg-report FALLA sin redactar | SOBREVIVIO |  |
| CL4 | `data/cli.py:216` | paxg-aggtrades con falla sale con 0 | ATRAPADA | `test_cli_paxg_aggtrades_bad_checksum_exits_1_and_writes_nothing` |
| CL5 | `data/cli.py:214` | paxg-aggtrades no atrapa ChecksumMismatch | ATRAPADA | `test_cli_paxg_aggtrades_bad_checksum_exits_1_and_writes_nothing` |
| CL6 | `data/cli.py:240` | paxg-report: except ampliado a Exception | SOBREVIVIO |  |
| CL7 | `data/cli.py:113` | sync no lista los "sin verificar" | ATRAPADA | `test_cli_sync_lists_files_without_published_checksum` |
| CL8 | `data/cli.py:122` | sync: total sin verificar solo de esta corrida, no de la base | SOBREVIVIO |  |
| CL9 | `data/cli.py:124` | sync: total en cuarentena solo de esta corrida, no de la base | ATRAPADA | `test_cli_sync_prints_the_quarantine` |
| CL10 | `data/cli.py:115` | sync no lista los re-verificados | SOBREVIVIO |  |
| CL11 | `data/cli.py:117` | sync no lista las filas en cuarentena | ATRAPADA | `test_cli_sync_prints_the_quarantine` |
| CL12 | `data/cli.py:240` | paxg-report: DumpFormatError no se atrapa (traceback) | ATRAPADA | `test_cli_paxg_report_bad_zip_exits_1_without_traceback[dos-csv]` (+2) |
| G1 | `data/gaps.py:182` | cuarentena: minutos no consecutivos se unen en un solo hueco conocido | SOBREVIVIO |  |
| G2 | `data/gaps.py:179` | cuarentena: el hueco conocido se extiende un minuto de mas | SOBREVIVIO |  |
| G3 | `data/gaps.py:237` | la cuarentena explica antes que el YAML | ATRAPADA | `test_yaml_explanation_takes_precedence_over_quarantine` |
| G4 | `data/gaps.py:232` | serie sin velas: la cuarentena no se reporta | EQUIVALENTE |  |
| G5 | `data/gaps.py:179` | hueco de cuarentena sin venue ni symbol (aplica a cualquier serie) | EQUIVALENTE |  |
| G6 | `data/gaps.py:179` | cuarentena: el hueco conocido empieza un minuto antes | SOBREVIVIO |  |
| S1 | `data/schema.py:167` | candle_quarantine sin CHECK de row_num | ATRAPADA | `test_quarantine_checks[row0]` |
| S2 | `data/schema.py:168` | candle_quarantine sin CHECK de reason | ATRAPADA | `test_quarantine_checks[reason]` |
| S3 | `data/schema.py:169` | candle_quarantine sin CHECK de raw_row | ATRAPADA | `test_quarantine_checks[raw]` |
| S4 | `data/schema.py:162` | candle_quarantine sin CHECK de grilla en ts_ms | ATRAPADA | `test_quarantine_checks[grid]` |
| S5 | `data/schema.py:164` | candle_quarantine sin cota superior de ts_ms | ATRAPADA | `test_quarantine_checks[us]` |
| S6 | `data/schema.py:171` | candle_quarantine con clave por minuto, no por fila de archivo | ATRAPADA | `test_quarantine_accepts_a_valid_row_and_is_unique_per_file_row` |
| E1 | `persistence/engine.py:96` | migrate sin rollback ante falla | ATRAPADA | `test_a_migration_that_fails_halfway_leaves_nothing_behind` (+1) |
| E2 | `persistence/engine.py:92` | migracion SQL sin BEGIN/COMMIT (no atomica) | ATRAPADA | `test_a_migration_that_fails_halfway_leaves_nothing_behind` |
| E3 | `persistence/engine.py:85` | migracion callable sin BEGIN explicito | ATRAPADA | `test_a_callable_migration_that_fails_halfway_leaves_nothing_behind` |
| E6 | `persistence/engine.py:79` | migrate no rechaza una transaccion abierta | SOBREVIVIO |  |
| E7 | `persistence/engine.py:93` | migrate: except BaseException -> Exception (Ctrl-C sin rollback) | SOBREVIVIO |  |
| E8 | `persistence/engine.py:87` | migracion callable: user_version fuera de la transaccion | SOBREVIVIO |  |
| CA1 | `data/manifest.py:45` | simbolo validado con isalnum (acepta Unicode) | ATRAPADA | `test_universe_symbol_is_ascii_without_path_characters[\uff22\uff34\uff23\uff35\uff33\uff24\uff34]` (+2) |
| CA2 | `data/download.py:305` | DumpRef sin validar el simbolo | ATRAPADA | `test_dump_ref_rejects_symbols_that_could_escape_raw_dir[../../x]` (+6) |
| CA3 | `data/candles.py:33` | SYMBOL_RE acepta 4 caracteres | ATRAPADA | `test_universe_symbol_length_edges[4-False]` |
| CA3b | `data/candles.py:33` | SYMBOL_RE acepta 21 caracteres | ATRAPADA | `test_universe_symbol_domain_matches_the_schema[AAAAAAAAAAAAAAAAAAAAA]` (+1) |
| CA3c | `data/candles.py:33` | SYMBOL_RE acepta minusculas | ATRAPADA | `test_dump_ref_rejects_symbols_that_could_escape_raw_dir[btcusdt]` (+1) |
| CA4 | `data/candles.py:142` | taker_buy > volume como estructura (falla el archivo) | ATRAPADA | `test_taker_over_volume_by_one_unit_never_reaches_candles` (+1) |
| CA5 | `data/candles.py:140` | negativo como estructura (falla el archivo) | ATRAPADA | `test_impossible_values_are_quarantined[vol<0]` (+2) |
| CA5b | `data/candles.py:135` | OHLC incoherente como estructura (falla el archivo) | ATRAPADA | `test_parse_rejects_wrong_column_count_and_quarantines_ohlc` (+3) |
| CA6 | `data/candles.py:126` | fuera de rango como valor (cuarentena) | ATRAPADA | `test_a_structural_error_still_fails_the_whole_file[max]` (+1) |
| CA6b | `data/candles.py:124` | fuera de grilla como valor (cuarentena) | ATRAPADA | `test_a_structural_error_still_fails_the_whole_file[grid]` |
| CA7a | `data/candles.py:285` | insert_quarantine sin exigir transaccion abierta | ATRAPADA | `test_insert_quarantine_requires_the_callers_transaction` |
| CA7b | `data/candles.py:288` | insert_quarantine con OR IGNORE (duplicado silencioso) | SOBREVIVIO |  |
| CA7c | `data/candles.py:288` | insert_quarantine con OR REPLACE (pisa) | SOBREVIVIO |  |
| X1 | `data/external.py:116` | Stooq: fila sin volumen vuelve a fallar | ATRAPADA | `test_stooq_rows_without_volume_under_a_volume_header_are_read` |
| X1b | `data/external.py:116` | Stooq: fila de 5 columnas aceptada con cualquier cabecera | EQUIVALENTE |  |
| X2 | `data/external.py:220` | FRED: decode directo (UnicodeDecodeError) | ATRAPADA | `test_sync_external_isolates_each_series_error[no-utf8-DumpFormatError]` |
| X3 | `data/external.py:405` | Stooq CSV local: decode directo (UnicodeDecodeError) | ATRAPADA | `test_sync_external_stooq_file_not_utf8_is_a_series_failure` |
| W1 | `rules/_ema.py:56` | warmup EMA 8n -> 7n | ATRAPADA | `test_recursive_warmup_keeps_the_minimum_margin[ema]` (+2) |
| W2 | `rules/_ema.py:61` | warmup par de EMAs 8n -> 7n | ATRAPADA | `test_rule_warmup_keeps_the_minimum_margin[ema_cross_down-ema]` (+1) |
| W2b | `rules/_ema.py:61` | warmup par de EMAs: max -> min (WU8 del v0.6) | ATRAPADA | `test_rule_warmup_is_sufficient[ema_cross_down-ema(period=21)-solusdt_perp_4h-398]` (+3) |
| W3 | `rules/_macd.py:74` | warmup MACD 9x -> 8x | ATRAPADA | `test_recursive_warmup_keeps_the_minimum_margin[macd]` (+2) |
| W4 | `rules/_rsi.py:92` | warmup RSI 19n -> 18n | ATRAPADA | `test_recursive_warmup_keeps_the_minimum_margin[rsi]` (+4) |
| W5 | `rules/_atr.py:44` | warmup ATR 18n -> 17n | ATRAPADA | `test_recursive_warmup_keeps_the_minimum_margin[atr]` |
| W6 | `rules/_adx.py:85` | warmup ADX 23n -> 22n | ATRAPADA | `test_recursive_warmup_keeps_the_minimum_margin[adx]` (+1) |
| W7 | `rules/_srsi.py:68` | warmup SRSI 20n -> 19n | ATRAPADA | `test_recursive_warmup_keeps_the_minimum_margin[srsi]` (+1) |
| W8 | `rules/_psar.py:160` | warmup PSAR ceil -> floor (413 -> 412) | ATRAPADA | `test_recursive_warmup_keeps_the_minimum_margin[psar]` (+5) |
| W9 | `rules/_psar.py:135` | warmup PSAR margen 3/2 -> 7/5 (385) | ATRAPADA | `test_recursive_warmup_keeps_the_minimum_margin[psar]` (+5) |
| W10 | `rules/_psar.py:134` | warmup PSAR convergencia medida 275 -> 274 (411) | ATRAPADA | `test_recursive_warmup_keeps_the_minimum_margin[psar]` (+5) |
| AX1 | `rules/_adx.py:48` | DI+ con TR 0: vuelve el 0/0 | ATRAPADA | `test_adx_flat_candles_give_zero_like_talib_not_nan` |
| AX2 | `rules/_adx.py:49` | DI- con TR 0: vuelve el 0/0 | ATRAPADA | `test_adx_flat_candles_give_zero_like_talib_not_nan` |
| AX3 | `rules/_adx.py:52` | DX con DI+ + DI- = 0: vuelve el 0/0 | ATRAPADA | `test_adx_flat_candles_give_zero_like_talib_not_nan` (+1) |
| AX4 | `rules/_adx.py:52` | DX plano vale 100 en vez de 0 | ATRAPADA | `test_adx_flat_candles_give_zero_like_talib_not_nan` (+1) |
| AX5 | `rules/_adx.py:48` | DI+: epsilon en vez de cero exacto | SOBREVIVIO |  |
| AX6 | `rules/_adx.py:52` | DX: NaN previo a la siembra pasa a 0 (corre la siembra del ADX) | ATRAPADA | `test_matches_external_reference[adx-adx-synthetic]` (+6) |
| AX7 | `rules/_adx.py:48` | DI+ plano vale 100 en vez de 0 | ATRAPADA | `test_adx_flat_candles_give_zero_like_talib_not_nan` |
| AX8 | `rules/_adx.py:48` | DI+: NaN previo a la siembra pasa a 0 | ATRAPADA | `test_adx_flat_candles_give_zero_like_talib_not_nan` (+2) |
| AX9 | `rules/_adx.py:52` | DX: epsilon en vez de cero exacto | SOBREVIVIO |  |
| S7 | `data/schema.py:195` | base en version 1 abierta en solo lectura no se rechaza | ATRAPADA | `test_read_only_does_not_migrate_and_rejects_outdated` (+2) |
| P7 | `data/paxg.py:466` | solapamiento: rangos sin ordenar antes de comparar | SOBREVIVIO |  |

---

## Sobrevivientes BLOQUEANTES

### F7. Un zip en disco sin `.CHECKSUM` al lado se acepta como verificado sin compararlo con el publicado

- **Mutación** (`download.py:478`): se quita el bloque `if zip_path.exists(): got = _sha256(...); if got != expected: zip_path.unlink()` previo a la descarga.
- **Error real:** hay un zip en disco sin su `.CHECKSUM` (quedó de una corrida en la que Binance no lo publicaba, o de un corte entre escribir el zip y escribir el `.CHECKSUM`) y Binance ahora publica el `.CHECKSUM`. El mutante no compara: devuelve `checksum_verified=True` con el sha publicado, guarda el `.CHECKSUM` al lado y `sync` ingiere las velas del zip viejo registradas como verificadas con un sha que no es el suyo. Es "aceptar el zip aunque el checksum no coincida".
- **Demostración:**

```
original: verified = True | zip en disco == publicado: True  | sha reportado == sha del disco: True  | pedidos: ['...zip.CHECKSUM', '...zip']
mutante : verified = True | zip en disco == publicado: False | sha reportado == sha del disco: False | pedidos: ['...zip.CHECKSUM']
```

- **Test que falta:** `fetch_dump` con un zip válido pero distinto en disco, sin `.CHECKSUM` local, y un servidor que publica zip y `.CHECKSUM`. Afirma que el zip se vuelve a pedir, que lo que queda en disco es el publicado y que el `sha256` devuelto es el del archivo en disco.
- **Nota:** F14 (no borrar el zip corrupto en la rama del `.CHECKSUM` local) es equivalente justamente porque este bloque lo borra después. Las dos ramas dependen de este bloque y ningún test lo ejercita.

### R7. Una re-verificación marca verificados todos los archivos de la serie

- **Mutación** (`download.py:894`): el `UPDATE ingest_log SET checksum_verified = 1` pierde `AND filename = ? AND sha256 = ?` del `WHERE`.
- **Error real:** dos archivos de una serie ingeridos sin `.CHECKSUM`; aparece el de uno solo. El otro queda marcado verificado sin que nadie haya comparado nada, desaparece de `unverified` y de `count_unverified` para siempre, y nunca más se pide su `.CHECKSUM`.
- **Demostración:**

```
original: reverified ['...03-01.zip'] unverified ['...03-02.zip'] | ingest_log: [('03-01', 1), ('03-02', 0)] | count_unverified: 1
          corrida siguiente: unverified ['...03-02.zip']
mutante : reverified ['...03-01.zip'] unverified []               | ingest_log: [('03-01', 1), ('03-02', 1)] | count_unverified: 0
          corrida siguiente: unverified []
```

- **Test que falta:** dos diarios de la misma serie sin `.CHECKSUM`; se publica el de uno. Afirma `checksum_verified` por archivo (1 y 0), `count_unverified == 1` y que la corrida siguiente sigue listando el otro. Conviene un segundo par en otra serie, para fijar también `venue` y `symbol` del `WHERE`.

### G1, G2, G6. Huecos reales declarados "explicados por cuarentena"

Ver la sección REDISEÑO DE TESTS, arriba: mutaciones, demostración y tests que faltan.

- **G1** (`gaps.py:182`): `if run and t != run[-1] + step_ms:` pasa a `if False:`. Todos los minutos en cuarentena de una serie forman un solo hueco conocido, del primero al último.
- **G2** (`gaps.py:179`): `run[-1] + step_ms` pasa a `run[-1] + 2 * step_ms`.
- **G6** (`gaps.py:179`): `run[0]` pasa a `run[0] - step_ms`.
- **Gravedad:** un hueco sin explicar es la señal de error del store; estas mutaciones la apagan.

### K7. `open_time` y `close_time` en unidades distintas van a cuarentena en vez de fallar el archivo

- **Mutación** (`download.py:669`): `if open_us != (close_raw > _US_THRESHOLD):` pasa a `if False:`.
- **Error real:** el docstring lo lista como error de estructura ("open y close en unidades distintas"). Sin el chequeo, la fila cae en "no es una vela de 1m" y va a cuarentena: un archivo roto se registra como ingerido para siempre con ese minuto como hueco "explicado".
- **Demostración** (fila 3 con `open_time` en µs y `close_time` en ms):

```
original: LANZA DumpFormatError: ...zip fila 3: open/close 1710374520000000/1710374579999 en unidades distintas
mutante : 3 velas, cuarentena: [(3, 'open/close 1710374520000000/1710374579999 no es una vela de 1m')]
```

- **Test que falta:** un caso más en `test_a_structural_error_still_fails_the_whole_file`: una fila con `open_time` en µs y `close_time` en ms, y la inversa, entre filas válidas. Afirma `DumpFormatError` y que no se escribe nada.
- **Gravedad:** es la más débil de las bloqueantes: la fila nunca entra a `candles`. La marco así porque convierte un error de estructura en cuarentena, que es la frontera que el encargo pidió mirar.

### CA7b, CA7c. Un duplicado en `candle_quarantine` se silencia o pisa la fila guardada

- **Mutación** (`candles.py:288`): `INSERT INTO candle_quarantine` pasa a `INSERT OR IGNORE` (CA7b) o `INSERT OR REPLACE` (CA7c).
- **Error real:** el docstring y el DDL dicen "sin ON CONFLICT: un duplicado es un bug, y tiene que hacer ruido". Con `OR REPLACE`, re-registrar la misma fila de archivo pisa el motivo y la fila cruda guardados.
- **Demostración** (misma clave, segundo intento con otro contenido):

```
original: LANZA IntegrityError: UNIQUE constraint failed | guardado: [('motivo original', 'fila original')]
CA7b    : None                                           | guardado: [('motivo original', 'fila original')]
CA7c    : None                                           | guardado: [('OTRO motivo', 'OTRA fila')]
```

- **Test que falta:** `insert_quarantine` dos veces con la misma `(venue, symbol, dataset, filename, row)` dentro de una transacción. Afirma `sqlite3.IntegrityError` y que la fila guardada es la primera. El test de unicidad que existe (`test_quarantine_accepts_a_valid_row_and_is_unique_per_file_row`) prueba la clave del DDL con SQL directo, no esta función.

---

## Sobrevivientes VALE LA PENA

### Seguridad de mensajes

**D7** (`download.py:133`, `_QUERY_RE`: `[?#]` pasa a `[?]`) y **D9** (`download.py:157`, `_without_query`: `[?#]` pasa a `[?]`). El docstring de `redact_urls` promete sacar "el query string (y el fragmento)". Ningún test pone un `#`.

```
D7 original: fallo GET https://fapi.binance.com/x?<redactado>
D7 mutante : fallo GET https://fapi.binance.com/x#frag?signature=SECRETO
D9 original: ...URL fuera de la lista (...): 'https://evil.example/x'
D9 mutante : ...URL fuera de la lista (...): 'https://evil.example/x#signature=SECRETO'
```

Test que falta: un caso con `#` en `redact_urls` (fragmento solo, y fragmento seguido de `?`) y un caso `con-fragmento` en `test_url_rejection_does_not_echo_the_userinfo` o `test_url_outside_the_allowlist_is_reported_without_query`.

**D19** (`download.py:252`, `past_deadline`: se quita `redact_urls` del detalle). La rama simétrica del fallo final está cubierta (D20, `test_fetch_errors_never_carry_the_query_string[error1]`); la del deadline no.

```
original: ...la descarga pasa el tope de 3600 s: URLError: <urlopen error fallo contra https://fapi.binance.com/x?<redactado>
mutante : ...la descarga pasa el tope de 3600 s: URLError: <urlopen error fallo contra https://fapi.binance.com/x?signature=SECRETO>
```

Test que falta: el mismo caso de `test_fetch_errors_never_carry_the_query_string` con el reloj inyectado pasando el deadline después del primer intento.

**D21** (`download.py:262`: `{redact_urls(final)!r}` pasa a `{final!r}`). El mensaje "la respuesta viene de otra URL" imprime la URL final sin redactar.

```
original: ...la respuesta viene de otra URL: 'https://otro.example/y?<redactado>'
mutante : ...la respuesta viene de otra URL: 'https://otro.example/y?signature=SECRETO'
```

Test que falta: en `test_fetcher_rejects_a_response_from_another_host`, que la URL final lleve query y el mensaje no la contenga.

**CL3** (`cli.py:243`: `FALLA: {redact_urls(str(e))}` pasa a `FALLA: {e}`). Hoy ningún mensaje de `AggTradesOverlap` ni de `DumpFormatError` lleva una URL: es defensa en profundidad. Test que falta: `paxg-report` con un error cuyo mensaje trae una URL con query; la salida no la contiene.

```
original: FALLA: x.zip: bajado de https://fapi.binance.com/x?<redactado>
mutante : FALLA: x.zip: bajado de https://fapi.binance.com/x?signature=SECRETO
```

### Zips

**Z4** (`download.py:557`: `if info.file_size > MAX_CSV_BYTES[dataset]:` pasa a `if False:`). El borde está fijado (Z3 cae) pero el rechazo en sí no: en `parse_klines` lo reemplaza la lectura acotada de `_read_rows`, con otro mensaje. Donde sí cambia el comportamiento es en `_check_zip_integrity`, el camino sin `.CHECKSUM`: un zip con un CSV sobre el tope se escribe en disco.

```
original: LANZA DumpFormatError: ...el CSV descomprimido mide 390 bytes, tope 50 para klines | zip escrito en disco: False
mutante : (FetchedDump, verified False)                                                    | zip escrito en disco: True
```

Test que falta: `fetch_dump` con `.CHECKSUM` en 404 y un zip cuyo CSV declara más que el tope (con `MAX_CSV_BYTES` reducido): `DumpFormatError` y nada en disco. Importa para aggTrades, que no pasan por `parse_klines` al bajarse.

**Z7** (`download.py:569`: la comparación `(file_size, CRC)` entre copias pasa a comparar solo `CRC`). Dos entradas con el mismo CRC y distinto tamaño declarado se aceptan como copias idénticas. Solo `[otro-crc]` existe en `test_entries_that_are_not_identical_copies_are_rejected`.

```
entradas: [(390, crc), (391, crc)]
original: LANZA DumpFormatError: ...se espera un solo CSV adentro (o copias...
mutante : 'BTCUSDT-1m-2024-03-14.csv'
```

Test que falta: un caso `[otro-tamaño]` con el `file_size` de la segunda entrada cambiado en el directorio central. Estaba como atrapada solo por el test intermitente de H0.

**Z9** (`download.py:563`: se quita `first.filename.endswith(".csv")`). Un zip con un solo miembro que no es `.csv` se lee como CSV.

```
original: LANZA DumpFormatError: ...se espera un solo CSV adentro...
mutante : 1 vela
```

Test que falta: un zip con un único miembro `leeme.txt`: `DumpFormatError`.

**Z15** (`download.py:519`: `_ZIP_ERRORS` sin `zlib.error`). Un zip con el flujo deflate corrupto deja de ser error de serie: sale `zlib.error` crudo y corta el sync entero.

```
[byte 55 -> 0x00]
original: LANZA DumpFormatError: ...zip ilegible: Error -3 while decompressing data: invalid stored block lengths
mutante : LANZA error: Error -3 while decompressing data: invalid stored block lengths
```

Test que falta: un caso en `test_unreadable_zip_is_a_dump_format_error` con un byte del flujo comprimido cambiado (el byte 55 de un zip deflate de 400 filas alcanza).

**Z14** (`download.py:519`: `_ZIP_ERRORS` sin `EOFError`). **Sin demostración.** Probé cambiar cada séptimo byte del zip a tres valores, inflar `compress_size` en un miembro deflate e inflar los dos tamaños en un miembro stored: `zipfile` de CPython 3.13 nunca lanzó `EOFError` (da `BadZipFile` o `zlib.error`). Puede ser una rama defensiva inalcanzable. No la cuento como equivalente porque no lo probé.

### Migraciones (`persistence/engine.py`)

**E8** (`engine.py:87`: en la rama callable, `conn.execute(set_version)` pasa a ir después de `conn.commit()`). Si falla entre el commit y el `PRAGMA`, la migración queda aplicada con la versión anterior y el reintento la aplica de nuevo.

```
original: LANZA OperationalError (simulada) | version: 0 | tablas: []
mutante : LANZA OperationalError (simulada) | version: 0 | tablas: ['b']
```

Test que falta: migración callable que termina bien y una falla inyectada al fijar la versión (una `sqlite3.Connection` con `factory` que falla en `PRAGMA user_version =`): no queda ningún objeto y la versión es la anterior. Hoy no hay migraciones callable; cuando exista la primera (Fase 3), esto pasa a ser bloqueante.

**E7** (`engine.py:93`: `except BaseException` pasa a `except Exception`). Un Ctrl-C a mitad de migración deja la transacción abierta; si quien llama sigue usando la conexión y hace commit, queda media migración sin versión. Estaba como atrapada solo por el test intermitente de H0.

```
original: LANZA KeyboardInterrupt | transaccion abierta: False | tablas tras un commit posterior: []    | version: 0
mutante : LANZA KeyboardInterrupt | transaccion abierta: True  | tablas tras un commit posterior: ['b'] | version: 0
```

Test que falta: migración callable que lanza `KeyboardInterrupt`: `conn.in_transaction` es falso al salir y no queda ningún objeto.

**E6** (`engine.py:79`: el rechazo de una transacción abierta pasa a `if False:`). `executescript` hace commit de lo pendiente: el trabajo a medio hacer de quien llama queda confirmado en silencio.

```
original: LANZA RuntimeError: migrate: la conexion tiene una transaccion abierta | filas en a tras el rollback de quien llama: 0
mutante : 1                                                                      | filas en a tras el rollback de quien llama: 1
```

Test que falta: `migrate` con una transacción abierta: `RuntimeError`, y el rollback posterior de quien llama deshace su trabajo.

### PAXG (`paxg.py`)

**P1** (`paxg.py:221`: orden `["ts_us", "agg_trade_id"]` pasa a `["agg_trade_id", "ts_us"]`) y **P1b** (pasa a `["ts_us"]`). El orden `(ts_us, agg_trade_id)` no está especificado: `test_effective_spread_orders_by_time_before_pairing` no distingue tiempo de id, ni tiene empates de tiempo con filas desordenadas.

```
P1  (el id 2 tiene un tiempo anterior al id 1)
  original: [{'trades': 3, 'switches': 2, 'spread': -1.5e-06}]
  mutante : [{'trades': 3, 'switches': 1, 'spread': -1e-06}]
P1b (mismo µs, filas desordenadas respecto del id)
  original: [{'trades': 3, 'switches': 1, 'spread': -1e-06}]
  mutante : [{'trades': 3, 'switches': 2, 'spread': -1.5e-06}]
```

Test que falta: dos casos chicos con resultado calculado a mano: tres trades donde el orden por tiempo y por id difieren, y tres trades en el mismo µs entregados fuera de orden de id.

**P2** (`paxg.py:470`: `if lo2 > hi:` pasa a `if lo2 >= hi:`). Dos dumps que comparten exactamente un `agg_trade_id` (el último de uno es el primero del otro) no cuentan como superpuestos.

```
original: LANZA AggTradesOverlap: aggTrades superpuestos...
mutante : 2 (sin error)
```

Test que falta: dos zips con ids `1..3` y `3..5`: `AggTradesOverlap`.

**P7** (`paxg.py:466`: `ranges.sort()` pasa a `pass`). Sin ordenar, dos archivos cuyo orden por nombre no es el orden por ids se reportan superpuestos aunque no lo estén. Con nombres del patrón eso solo pasa con un archivo mal nombrado.

```
ids [20..30] en 2024-01 y [1..5] en 2024-02, sin solapamiento
original: 2 (sin error)
mutante : LANZA AggTradesOverlap
```

Test que falta: ese caso: no falla.

### CLI

**CL6** (`cli.py:240`: `except (AggTradesOverlap, DumpFormatError)` pasa a `except Exception`). Un bug inesperado sale como `FALLA:` con código 1 y sin traceback. El docstring del módulo dice "un error inesperado se propaga con su traceback".

```
original: LANZA RuntimeError: bug inesperado
mutante : resultado: 1 | salida: FALLA: bug inesperado
```

Test que falta: `paxg-report` con `paxg_report` reemplazado por uno que lanza `RuntimeError`: la excepción se propaga.

**CL8** (`cli.py:122`: `count_unverified(conn)` pasa a la suma de `r.unverified` de esta corrida). El comentario dice "el total de la base, no solo el de esta corrida". Difieren cuando el archivo sin verificar es de una serie que salió del universo o que falló en esta corrida.

```
original: ['ingest_log: 1 archivos sin verificar (checksum_verified = 0)']
mutante : ['ingest_log: 0 archivos sin verificar (checksum_verified = 0)']
```

Test que falta: un archivo sin verificar de BTCUSDT y una segunda corrida con un universo sin BTCUSDT: la línea `ingest_log:` dice 1. El análogo de cuarentena (CL9) sí cae.

**CL10** (`cli.py:115`: no se imprimen los `re-verificado:`). Test que falta: en `test_cli_sync_lists_files_without_published_checksum`, publicar el `.CHECKSUM` y afirmar la línea `re-verificado: <archivo>`.

```
original: ['re-verificado: BTCUSDT-1m-2024-03-01.zip']
mutante : []
```

### ADX con velas planas

**AX5** (`_adx.py:48`: `.where(tr_s != 0, 0.0)` pasa a un epsilon de `1e-9`) y **AX9** (`_adx.py:52`: lo mismo sobre `di_sum`). El docstring dice "solo el cero exacto: TA-Lib no usa un epsilon (un TR que decae sin llegar a 0 sigue dando el cociente)". Los tests de velas planas usan series planas desde el principio, donde el TR suavizado es 0 exacto.

```
AX5 (20 velas con movimiento, después 400 planas)
  original: di_plus [21.735118, 21.735118, 21.735118] | adx [1.222332, 1.200005, 1.200005]
  mutante : di_plus [21.735118, 0.0, 0.0]             | adx [1.222332, 8.257147, 99.98643]
AX9 (20 velas con movimiento, después 600 con el mismo high y low)
  original: adx [1.222332, 1.200005, 1.200005]
  mutante : adx [1.222332, 0.029509, 0.0]
```

Test que falta: una serie con movimiento seguida de un tramo plano largo (más de 300 velas), comparada contra TA-Lib en `test_indicator_reference.py`, o al menos afirmando que DI y ADX quedan constantes en el tramo plano. Con el mutante el ADX llega a 99,99 donde el original da 1,2.

### Resto

**F8** (`download.py:433`: `_atomic_write` no borra el temporal si falla). Queda un `.part` en `data/raw`. Test que falta: `os.replace` que falla; no queda ningún archivo en la carpeta.

```
original: LANZA OSError: disco lleno | quedan: []
mutante : LANZA OSError: disco lleno | quedan: ['x.zip.<tmp>.part']
```

**F9** (`download.py:420`: `local_checksum_state` sin comparar el nombre). Un `.CHECKSUM` con el sha correcto que nombra otro archivo da "ok"; el docstring dice que eso es "no coincide". Test que falta: ese caso en los tests de verificación de `paxg-report`.

```
original: no coincide
mutante : ok
```

**K10** (`download.py:709`: `"; ".join(reasons)` pasa a `reasons[0]`). Una fila con dos motivos guarda solo el primero. Test que falta: una fila con `close_time` roto y `taker_buy_volume > volume`: el motivo nombra los dos.

```
original: open/close ... no es una vela de 1m; taker_buy_volume 500000000 > volume 100000000 en ts_ms=1710374460000
mutante : open/close ... no es una vela de 1m
```

**D11** (`download.py:210`: `int(declared) > MAX_RESPONSE_BYTES` pasa a `>=`). Una respuesta de exactamente el tope se rechaza. Test que falta: `Content-Length` igual al tope: se acepta.

```
original: b'abcd'
mutante : LANZA FetchError: u: Content-Length 4 > tope 4 bytes
```

**D24** (`download.py:271`: `300 <= e.code` pasa a `300 < e.code`). Solo cambia el mensaje de un HTTP 300; sigue siendo `FetchError` sin reintento. Prioridad mínima.

```
original: ...redireccion rechazada (HTTP 300)
mutante : ...HTTP 300
```

**A4c** (`download.py:788`: `_AGG_MIN_TS_US <= ts_us` pasa a `<`). El borde inferior del rango de aggTrades no está fijado (el superior sí, A4b). Test que falta: `transact_time` igual a `1500000000000000` se acepta.

```
original: [1500000000000000]
mutante : LANZA DumpFormatError: ...transact_time: 1500000000000000 fuera de rango
```

---

## Equivalentes

| # | Mutación | Por qué no cambia nada |
|---|---|---|
| F14 | `download.py:453`: no borrar el zip corrupto en la rama del `.CHECKSUM` local | El bloque de `download.py:478` vuelve a calcular el sha y lo borra. Demostración ejecutada: original y mutante vuelven a bajar el zip, dejan en disco el publicado y, con el zip en 404, no dejan el corrupto. Deja de ser equivalente si se rompe F7 |
| Z16 | `download.py:569`: de las copias idénticas, leer la última en vez de la primera | Las copias tienen el mismo tamaño y CRC por la condición anterior. Demostración ejecutada con el caso real (el CSV dos veces, una bajo `fsx-data/collector_data/`): mismas velas |
| X1b | `external.py:116`: `(len(header), 5)` para cualquier cabecera | La cabecera ya se validó a 5 o 6 columnas (líneas 105 a 109). Con 5, `(5, 5)` es lo mismo que `(5,)` |
| G4 | `gaps.py:232`: serie sin velas no reporta su cuarentena | Inalcanzable por `sync`: `parse_klines` falla un archivo con cuarentena y sin velas válidas (K4, atrapada), y las velas se insertan antes que la cuarentena. Una serie con cuarentena tiene velas |
| G5 | `gaps.py:179`: `KnownGap(None, None, ...)` en vez de `(venue, symbol, ...)` | El único llamador (`summarize_gaps`) arma los huecos de cuarentena con la venue y el símbolo de la misma serie que clasifica, y `classify` trata `None` como comodín. Deja de ser equivalente si alguien junta los huecos de varias series |

---

## Cómo se corrió

- **Montaje:** worktree en `993739e`, `PYTHONPATH` al `src` del worktree, verificado (`sr_aurum.__file__` dentro del worktree, y cada demostración lo aserta). Línea de base: `1179 passed`, código 0. Control C1 (`ON CONFLICT DO NOTHING` a `INSERT OR REPLACE`): atrapado por 9 tests, corriendo con `pytest-xdist`, así que los workers también importan del worktree. El segundo control previsto (`shift(1)` en `_align_to_base`) no se corrió.
- **Cada mutación:** una por vez, suite completa (`-p no:cacheprovider -n … --dist loadfile`), decisión por código de salida, revertir con `git checkout` y verificar `git diff --quiet`.
- **Desvío del procedimiento:** las mutaciones las aplicó un script por reemplazo exacto de texto (falla si el texto no aparece exactamente una vez), no la herramienta Edit. Una mutación por vez igual.
- **Límite de CPU:** a pedido del coordinador, desde la mutación K4 corrí con `-n 4` y un solo pytest a la vez. Antes, `-n auto`. Para aplicar el límite corté mi propio proceso lanzador entre dos corridas.
- **Incidentes:** la corrida de F9 tardó 40 minutos (la máquina se frenó o se suspendió; pasó igual, `1179 passed`). Eso agotó el tiempo del lanzador, que quedó cortado con la mutación Z3 aplicada **en el worktree**; la revertí y la volví a correr. Lo mismo con K4 al aplicar el límite de CPU. Ninguna tocó el árbol del usuario.
- **Demostraciones:** un script por sobreviviente, corrido sobre el original y sobre el mutante, sin red (fetcher, reloj y `os.replace` inyectados).
- **No mutado:** `funding.py`, `resample.py`, `timeframes.py` (fuera del rango), la lógica de medición de PAXG fuera de lo listado, y `backtest/`.

## Cierre

- Worktree `sr-aurum-mutacion-1791121104-1036` borrado; `git worktree list` muestra solo el principal en `993739e [Fase_1-Datos]`.
- Árbol del usuario intacto: `git status --porcelain` igual al del inicio (los dos archivos sin seguimiento del usuario). Lo único que agrega esta corrida es este reporte, sin commitear. No toqué `data/`.
- **Confianza: ALTA** en la clasificación atrapada/sobrevive (código de salida, y repetición de las dos afectadas por el test intermitente). **MEDIA** en Z14, que no pude demostrar ni descartar.
