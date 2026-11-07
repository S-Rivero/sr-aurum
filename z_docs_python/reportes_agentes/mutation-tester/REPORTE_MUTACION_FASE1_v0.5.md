# Mutation testing, Fase 1 (Datos): re-verificación del v0.4 y refactors del design-reviewer

- **Alcance:** rango `4b1f865..2b692ec`. Código mutado: `src/sr_aurum/data/{candles,cli,download,external,funding,gaps,manifest,resample,schema,timeframes}.py`, `src/sr_aurum/data/__main__.py`, `src/sr_aurum/rules/rule_classes.py` (`_align_to_base`) y `config/data/external.yaml`.
- **HEAD:** `0f329a0`, rama `Fase_1-Datos`. `0f329a0` solo agrega docs: `src/` y `tests/` son idénticos a `2b692ec`.
- **Resultado:** **118 atrapadas de 126** (más el control). 7 sobrevivientes, 1 equivalente.
  - Parte A (los 38 sobrevivientes del v0.4): **38/38 atrapadas**.
  - Parte B (mutaciones nuevas): **80/88 atrapadas**, 7 sobrevivientes, 1 equivalente.
- **Bloqueantes: 0.** No hay pedido de REDISEÑO DE TESTS: ningún módulo pierde más de la mitad.
- **Agente:** `mutation-tester`, una corrida, worktree `sr-aurum-mutacion-1790731679-896` y subcarpeta propia en el scratchpad.
- **Fecha:** 2026-09-29.

## Resumen

| Parte | Mutaciones | Atrapadas | Sobrevivientes | Equivalentes |
|---|---|---|---|---|
| A: re-verificación del v0.4 | 38 | 38 | 0 | 0 |
| B: `insert_new_rows` y sus tres llamadores | 13 | 13 | 0 | 0 |
| B: `read_daily`, `available_bars`, `publication_lag_days`, `external.yaml` | 23 | 22 | 1 | 0 |
| B: `resample`, `_align_to_base`, `floor_to_bucket`, `load_frames` | 25 | 22 | 2 | 1 |
| B: `gaps` (summarize/render), `select_perps`, `DumpRef`, `timeframes`, `SeriesFailure` | 27 | 23 | 4 | 0 |
| **Total** | **126** | **118** | **7** | **1** |

| Gravedad | Cantidad | Mutaciones |
|---|---|---|
| BLOQUEANTE | 0 | – |
| VALE LA PENA | 7 | LF6, GP8, GP6, RD6, TF3, FL4, TF4 (en orden de prioridad) |

El salto respecto del v0.4 (34/72) viene de los tests de `f7803e1` y `8315c4a`. Cada sobreviviente del v0.4 cae ahora en un test que lo nombra, o que describe exactamente ese comportamiento. Las invariantes nuevas quedaron bien cubiertas: el look-ahead de las series externas (lag, `[start, end)` sobre la disponibilidad, borde de `now`), el descarte de la cabeza y de la cola en el resampleo, la alineación MTF y "nunca se pisa". Todas sus mutaciones cayeron. Los sobrevivientes son de borde: validación de un argumento, formato del reporte de huecos y metadatos.

## Montaje

- Worktree desechable en HEAD (`git worktree add --detach`). Los cambios sin commitear del usuario (`PROMPT_ORQUESTADOR.md` y `docs/research/PROPUESTA_EXPLORATORIO.md`, los dos sin seguimiento) no estaban en la copia. Son docs y no afectan a la suite.
- Intérprete del `.venv` del repo, con `PYTHONPATH` al `src` del worktree y `PYTHONDONTWRITEBYTECODE=1`. `sr_aurum.__file__` resolvió a `…\sr-aurum-mutacion-1790731679-896\src\sr_aurum\__init__.py`.
- Línea de base: **585 passed**, código de salida 0.
- Control: `ON CONFLICT DO NOTHING` cambiado a `DO UPDATE SET close = excluded.close` en `candles.py:128`. **ATRAPADA** por `test_conflict_rolls_back_the_whole_batch`.
- Un script del scratchpad aplica cada mutación por reemplazo exacto de texto, sola. El reemplazo tiene que ser único; si no, la mutación se marca como no aplicable (no pasó ninguna vez).
  - Corrieron primero los tests del módulo con `-x`. Si pasaban, la suite completa con `-x`.
  - Las mutaciones de `insert_new_rows` corrieron **sin** `-x` sobre los tests de los tres llamadores (`test_data_candles`, `test_data_funding` y `test_data_external`), para ver cuáles la atrapan.
  - El veredicto sale del código de salida de pytest: 0 es sobrevivió, 1 es atrapada. Ninguna dio otro código, así que no hubo mutantes que no importaran.
  - Después de cada una, `git checkout -- <archivo>` y `git diff --quiet` en 0.
- Zona horaria de la máquina: America/Argentina (UTC-3). El CI corre en `ubuntu-latest` (UTC). Una mutación (TF3) se repitió con `TZ=UTC0` por eso.

---

## Parte A: re-verificación de los 38 sobrevivientes del v0.4

Las 38 se pudieron aplicar sobre el código actual. Cuatro se aplicaron sobre su equivalente, porque el código se movió:

- **EXT-M21:** la comparación del conflicto ya no está en `external.py`. Vive en `insert_new_rows` (`candles.py:174`), la copia única que comparten los tres llamadores. La mutación "comparar solo la última columna" se aplicó ahí.
- **EXT-M24:** el índice de `read_daily` ahora es `dates + lag_ms`. La mutación es `dates + lag_ms - DAY_MS`.
- **CLI-M7:** el filtro de perpetuos pasó a `select_perps` (`funding.py:381`).
- **EXT-M19** y **EXT-M22:** la guarda y el rollback siguen en `insert_daily`, en otras líneas.

| # | Archivo:línea (hoy) | Original | Mutado | Resultado | Test que la atrapó |
|---|---|---|---|---|---|
| EXT-M2 | external.py:114 | `len(r) != len(header)` | `len(r) < 5` | ATRAPADA | `test_stooq_format_errors_name_the_problem[fila-con-columna-de-mas]` |
| EXT-M4 | external.py:122 | `any(present) and not all(present)` | `not all(present)` | ATRAPADA | `test_stooq_close_only_row_has_null_ohl` |
| EXT-M7 | external.py:130 | `… h >= c …` | sin `h >= c` | ATRAPADA | `test_stooq_each_ohlc_inequality_is_checked[high<close]` |
| EXT-M8 | external.py:130 | `lo <= o and …` | sin `lo <= o` | ATRAPADA | `test_stooq_each_ohlc_inequality_is_checked[low>open]` |
| EXT-M9 | external.py:160 | `_scaled(value, …)` (FRED) | `int(round(float(value)*1e8))` | ATRAPADA | `test_fred_values_are_exact_never_through_float` |
| EXT-M11 | external.py:163 | `_check_increasing` (FRED) | `pass` | ATRAPADA | `test_fred_format_errors_name_the_problem[desordenadas]` |
| EXT-M12 | external.py:169 | `b.date_ms <= a.date_ms` | `<` | ATRAPADA | `test_stooq_format_errors_name_the_problem[fecha-repetida]` |
| EXT-M17 | external.py:216 | `sha256(payload)` | `sha256(series_id)` | ATRAPADA | `test_fetch_fred_uses_the_csv_url_and_hashes_the_exact_payload` |
| EXT-M18 | external.py:229 | `date_ms < ?` | `date_ms <= ?` | ATRAPADA | `test_read_is_half_open_on_availability` |
| EXT-M19 | external.py:256 | `if conn.in_transaction:` | `if False:` | ATRAPADA | `test_insert_refuses_an_open_transaction_and_keeps_the_callers_work` |
| EXT-M21 | candles.py:174 (`insert_new_rows`) | `stored.get(k) != r` | compara solo la última columna | ATRAPADA | `test_revision_of_any_field_raises_conflict[open]` |
| EXT-M22 | external.py:285 | `conn.rollback()` | `pass` | ATRAPADA | `test_conflict_rolls_back_new_days_and_meta` |
| EXT-M23 | external.py:322 | close `int64` | `float64` | ATRAPADA | `test_read_keeps_integers_above_2_pow_53` |
| EXT-M24 | external.py:324 | índice `dates + lag_ms` | `dates + lag_ms - DAY_MS` | ATRAPADA | `test_read_is_half_open_on_availability` |
| EXT-M25 | external.py:369 | `_SERIES_ERRORS` con `FetchError` | sin `FetchError` | ATRAPADA | `test_sync_external_isolates_each_series_error[404-FetchError]` |
| EXT-M26 | external.py:369 | `_SERIES_ERRORS` con `ExternalConflict` | sin `ExternalConflict` | ATRAPADA | `test_sync_external_isolates_each_series_error[conflicto-ExternalConflict]` |
| EXT-M28 | external.py:399 | `sha256(data)` | `sha256(str(path))` | ATRAPADA | `test_sync_external_ingests_and_records_provenance` |
| EXT-M29 | external.py:402 | `max_gap_days=meta.max_gap_days` | omitido | ATRAPADA | `test_sync_external_honors_max_gap_days_from_the_manifest[3-False]` |
| EXT-M30 | external.py:410 | `fetched_at_ms=now_ms` | `0` | ATRAPADA | `test_sync_external_ingests_and_records_provenance` |
| EXT-M31 | external.py:425 | `last_date = kept[-1]` | `kept[0]` | ATRAPADA | `test_sync_external_ingests_and_records_provenance` |
| CLI-M2 | cli.py:114 | `return 1 if result.failures else 0` (funding) | `return 0` | ATRAPADA | `test_cli_funding_exit_code_on_symbol_failure` |
| CLI-M5 | cli.py:97 | `[s.strip() … if s.strip()]` | `[s for s in …]` | ATRAPADA | `test_cli_funding_symbols_are_trimmed` |
| CLI-M7 | funding.py:381 (`select_perps`) | `e.venue == FUNDING_VENUE` | `!=` | ATRAPADA | `test_cli_funding_prints_intervals` |
| CLI-M8 | cli.py:131 | `timestamp() * 1000` (external) | `timestamp()` | ATRAPADA | `test_cli_external_records_fetched_at_in_milliseconds` |
| CLI-M9 | cli.py:120 | `open_market_db(…, read_only=True)` | sin `read_only` | ATRAPADA | `test_cli_gaps_never_creates_or_modifies_a_database` |
| CLI-M10 | cli.py:36 | `"data/external.db"` | `"data/market.db"` | ATRAPADA | `test_default_databases` |
| CLI-M12 | __main__.py:7 | `sys.exit(main())` | `main()` | ATRAPADA | `test_module_exit_codes_reach_the_shell` |
| CLI-F2 | funding.py:420 | `except _SYMBOL_ERRORS` (fundingInfo) | `except Exception` | ATRAPADA | `test_universe_sync_error_in_funding_info_propagates` |
| CLI-F3 | funding.py:369 | `_SYMBOL_ERRORS` con `FetchError` | sin `FetchError` | ATRAPADA | `test_universe_sync_isolates_each_symbol_error_class[FetchError]` |
| CLI-F4 | funding.py:369 | `_SYMBOL_ERRORS` con `FundingConflict` | sin `FundingConflict` | ATRAPADA | `test_universe_sync_isolates_each_symbol_error_class[FundingConflict]` |
| CLI-F10 | funding.py:417 | `wanted = {r.symbol for r in reports}` | `{e.symbol for e in perps}` | ATRAPADA | `test_universe_sync_does_not_store_info_of_failed_symbols` |
| CLI-X1 | manifest.py:189 | `_ExternalFile(_Strict)` | `(BaseModel)` | ATRAPADA | `test_external_rejects_unknown_keys_in_a_series_and_at_the_root` |
| CLI-X2 | manifest.py:146 | `ExternalSeries(_Strict)` | `(BaseModel)` | ATRAPADA | `test_external_rejects_unknown_keys_in_a_series_and_at_the_root` |
| CLI-X3 | manifest.py:158 | `kind: Literal[…]` | `kind: str` | ATRAPADA | `test_external_kind_and_role_are_validated_on_load[kind-ratio]` |
| CLI-X4 | manifest.py:159 | `role: Literal[…]` | `role: str` | ATRAPADA | `test_external_kind_and_role_are_validated_on_load[role-trading]` |
| CLI-X10 | manifest.py:202 | `sum(e.role == "crossval" …)` | `len(entries)` | ATRAPADA | `test_external_minimum_counts_only_crossval` |
| CLI-S2 | schema.py:127 | `rows_discarded INTEGER NOT NULL` | sin `NOT NULL` | ATRAPADA | `test_data_schema::test_external_meta_rows_discarded_is_required` |
| CLI-S3 | schema.py:127 | `rows_discarded INTEGER NOT NULL` | `NOT NULL DEFAULT 0` | ATRAPADA | `test_data_schema::test_external_meta_rows_discarded_is_required` |

Los 9 bloqueantes del v0.4 (EXT-M9, EXT-M18, EXT-M21 a EXT-M24, CLI-M2, CLI-M12 y CLI-F2) quedan todos atrapados por tests dedicados. El pedido de REDISEÑO DE TESTS de `external.py` queda **cerrado**: hoy hay una batería por función (parser de FRED, semántica de `read_daily`, transacción de `insert_daily` y procedencia de `sync_external`) y no sobrevive ninguna mutación de las 20 del v0.4 ni de las 17 nuevas sobre ese archivo, salvo RD6 (un metadato en `attrs`).

---

## Parte B: mutaciones nuevas

### `insert_new_rows` (candles.py) y sus tres llamadores

Estas corrieron sin `-x` sobre los tests de los tres llamadores. La columna "Atrapada en" dice qué archivo la ve.

| # | Línea | Original | Mutado | Resultado | Atrapada en |
|---|---|---|---|---|---|
| IN1 | :169 | `if n_new < len(rows):` | `if n_new < 0:` (nunca verifica) | ATRAPADA | candles (6 tests), funding (2), external (7) |
| IN2 | :169 | `n_new < len(rows)` | `n_new == 0` (solo verifica si no entró nada) | ATRAPADA | candles (5), external (`test_conflict_rolls_back_new_days_and_meta`). **Funding: ninguno** |
| IN3 | :171 | `hi = max(...) + 1` | sin `+ 1` | ATRAPADA | candles (5), funding (1), external (3) |
| IN4 | :170 | `lo = min(...)` | `min(...) + 1` | ATRAPADA | candles (6), funding (1), external (4) |
| IN5 | :164 | `if not conn.in_transaction: raise` | `if False:` | ATRAPADA | solo `test_insert_new_rows_requires_the_callers_transaction` (directo) |
| IN6 | :168 | `n_new = total_changes - before` | `n_new = len(rows)` | ATRAPADA | candles (9), funding (2), external (10) |
| IN7 | :175 | `return n_new, RowConflict(...)` | `continue` (conflicto nunca informado) | ATRAPADA | candles (6), funding (2), external (7) |
| FC1 | funding.py:241 | `if conflict is not None: raise FundingConflict` | `if False:` | ATRAPADA | `test_reinsert_is_idempotent_and_conflict_raises` |
| FC2 | funding.py:250 | `skipped_identical=len(events) - n_new` | `0` | ATRAPADA | `test_reinsert_is_idempotent_and_conflict_raises` |
| FC3 | funding.py:248 | `conn.rollback()` | `pass` | ATRAPADA (de rebote) | `test_spot_funding_is_rejected_by_schema` |
| CC1 | candles.py:220 | `skipped += len(batch) - n_new` | `+= 0` | ATRAPADA | `test_reinsert_identical_is_skipped` |
| CC2 | candles.py:210 | `if conflict is not None: raise CandleConflict` | `if False:` | ATRAPADA | `test_conflict_rolls_back_the_whole_batch` |
| EC1 | external.py:264 | `if conflict is not None: raise ExternalConflict` | `if False:` | ATRAPADA | `test_revision_of_any_field_raises_conflict[open]` |

Respuesta a la pregunta del pedido: los mutantes de `insert_new_rows` ya no se matan una sola vez. IN1, IN3, IN4, IN6 e IN7 los ven los **tres** llamadores. Hay dos excepciones:

- **IN2** (verificar solo cuando no entró ninguna fila) no la ve **ningún test de funding**.
  - `test_reinsert_is_idempotent_and_conflict_raises` usa lotes donde todas las filas ya existen, así que `n_new == 0` y la mutación da lo mismo.
  - Demostración ejecutada, con IN2 aplicada: se guarda el evento `(t, rate=10000)` y después se inserta el lote `[(t, rate=99999), (t+8h, rate=10000)]`.
    - Original: `FundingConflict … almacenado=(…, 10000, …) nuevo=(…, 99999, …)`.
    - Mutado: `InsertReport(inserted=1, skipped_identical=1)`. La revisión del rate se descarta en silencio y se cuenta como "idéntica".
  - Hoy lo protege el test directo de `insert_new_rows` (`test_insert_new_rows_reports_the_first_differing_row`), así que la mutación está ATRAPADA. Pero si funding deja de usar la copia única, o la envuelve con otra lógica, nada lo va a ver.
  - **Test que falta (funding):** un lote con un evento nuevo y uno revisado. Afirmar `FundingConflict` y que el evento nuevo **no** quedó guardado, que es el rollback del lote. Es el análogo de `test_conflict_rolls_back_new_days_and_meta` de external y de `test_conflict_rolls_back_the_whole_batch` de candles. El mismo test cubriría FC3, que hoy solo cae de rebote: un `IntegrityError` del CHECK de spot deja la transacción abierta.
- **IN5:** la guarda `in_transaction` solo se ve desde el test directo. Es lo esperable: los tres llamadores siempre hacen `BEGIN` antes, así que desde ellos no es observable.

### Look-ahead en las series externas: `read_daily`, `available_bars`, `publication_lag_days`, `external.yaml`

| # | Archivo:línea | Original | Mutado | Resultado | Test que la atrapó |
|---|---|---|---|---|---|
| RD1 | external.py:312 | `lag_ms = lag_days * DAY_MS` (read) | `lag_ms = 0` | ATRAPADA | `test_read_is_half_open_on_availability` |
| RD2 | external.py:313 | rango `start - lag, end - lag` | `start, end` (rango sobre la fecha de la fuente) | ATRAPADA | `test_read_is_half_open_on_availability` |
| RD3 | external.py:313 | `start_ms - lag_ms` | `start_ms - lag_ms + 1` (start exclusivo) | ATRAPADA | `test_read_is_half_open_on_availability` |
| RD4 | external.py:324 | índice `dates + lag_ms` | `dates` (índice por fecha de la fuente) | ATRAPADA | `test_read_is_half_open_on_availability` |
| RD5 | external.py:318 | columna `date` = `dates` | `dates + lag_ms` | ATRAPADA | `test_read_index_is_availability_and_date_is_the_source_date` |
| RD6 | external.py:327 | `attrs["publication_lag_days"] = lag_days` | `= 1` | **SOBREVIVIÓ** | – |
| RD7 | external.py:313 | `end_ms - lag_ms` | `end_ms - lag_ms + DAY_MS` (un día de adelanto) | ATRAPADA | `test_read_is_half_open_on_availability` |
| AV1 | external.py:339 | `d + lag <= now` | `<` | ATRAPADA | `test_available_bars_boundary` |
| AV2 | external.py:339 | `d + lag <= now` | `<= now + DAY_MS` | ATRAPADA | `test_available_bars_boundary` |
| AV3 | external.py:338 | `lag_ms = lag_days * DAY_MS` (ingesta) | `0` | ATRAPADA | `test_available_bars_boundary` |
| AV4 | external.py:340 | `len(bars) - len(kept)` | `0` | ATRAPADA | `test_available_bars_boundary` |
| AV5 | external.py:404 | `lag_days=meta.publication_lag_days` | `lag_days=1` | ATRAPADA | `test_weekly_series_with_lag_14_keeps_the_last_two_weeks_out` |
| AV6 | external.py:407 | inserta `kept` | inserta `sel.bars` (entra la sesión en curso) | ATRAPADA | `test_session_in_progress_is_not_ingested_and_is_counted` |
| AV7 | external.py:280 | guarda `meta.publication_lag_days` | guarda `1` | ATRAPADA | `test_bar_is_invisible_until_date_plus_lag` |
| AV8 | external.py:339 | `d + lag <= now` | `d + lag - DAY_MS <= now` (lag − 1) | ATRAPADA | `test_available_bars_boundary` |
| LAG-M1 | manifest.py:184 | `if v < 1: raise` | `if v < 0:` (acepta lag 0) | ATRAPADA | `test_publication_lag_defaults_to_one_and_zero_is_look_ahead` |
| LAG-M2 | manifest.py:143 | `DEFAULT_PUBLICATION_LAG_DAYS = 1` | `0` | ATRAPADA | `test_publication_lag_defaults_to_one_and_zero_is_look_ahead` |
| LAG-M3 | manifest.py:143 | `= 1` | `= 2` | ATRAPADA | `test_publication_lag_defaults_to_one_and_zero_is_look_ahead` |
| LAG-S1 | schema.py:130 | `CHECK (publication_lag_days >= 1)` | `>= 0` | ATRAPADA | `test_external_meta_publication_lag_is_required_and_at_least_one` |
| Y1 | external.yaml:28-39 | las 7 semanales con `publication_lag_days: 14` | las 7 con `1` | ATRAPADA | `test_shipped_weekly_series_have_lag_14_and_market_close_series_lag_1` |
| Y2 | external.yaml:36 | DEXUSEU `lag: 14` | sin lag (default 1) | ATRAPADA | ídem |
| Y3 | external.yaml:34 | VIXCLS sin lag | `lag: 14` | ATRAPADA | ídem |
| Y4 | external.yaml:30 | DHHNGSP `lag: 14` | `lag: 1` | ATRAPADA | ídem |

La mutación central de look-ahead (RD4: indexar por fecha de la fuente) y sus variantes (lag 0, lag − 1, un día de adelanto en el borde de `end` y de `now`) las atrapan tests deterministas. Además está el property test `test_read_is_truncation_invariant` (60 ejemplos), que en estas corridas nunca fue el primero en fallar: ninguna mutación dependió solo de él.

### Resampleo, alineación MTF, `floor_to_bucket` y `load_frames`

| # | Archivo:línea | Original | Mutado | Resultado | Test que la atrapó |
|---|---|---|---|---|---|
| RS1 | resample.py:119 | descarta la cabeza parcial | `if False:` | ATRAPADA | `test_resample_matches_binance_1h_4h_1d[4h…]` |
| RS2 | resample.py:121 | descarta la cola en formación | `if False:` | ATRAPADA | `test_resample_matches_binance_1h_4h_1d[4h…]` |
| RS3 | resample.py:121 | `(last + BASE_STEP_MS) % dur` | `last % dur` | ATRAPADA | `test_resample_matches_binance_1h_4h_1d[1h…]` |
| RS4 | resample.py:120 | `out.iloc[1:]` | `out.iloc[2:]` | ATRAPADA | `test_resample_matches_binance_1h_4h_1d[4h…]` |
| RS5 | resample.py:110 | `label="left"` | `"right"` | ATRAPADA | `test_resample_matches_binance_1h_4h_1d[1h…]` |
| RS6 | resample.py:110 | `closed="left"` | `"right"` | ATRAPADA | `test_resample_matches_binance_1h_4h_1d[1h…]` |
| RS7 | resample.py:113 | filtro `n_base > 0` | borrado | ATRAPADA | `test_empty_bucket_does_not_exist` |
| RS8 | resample.py:110 | `origin="epoch"` | `"start"` | ATRAPADA | `test_resample_matches_binance_1h_4h_1d[4h…]` |
| RS9 | resample.py:119 | `first % dur` | `(first + BASE_STEP_MS) % dur` | ATRAPADA | `test_resample_matches_binance_1h_4h_1d[1h…]` |
| AL1 | rule_classes.py:82 | `index + dur` | `index` (sin sumar la duración) | ATRAPADA | `test_mtf_alignment_no_lookahead` |
| AL2 | rule_classes.py:83 | `method="ffill"` | `"bfill"` | ATRAPADA | `test_mtf_alignment_no_lookahead` |
| AL3 | rule_classes.py:82 | `dur` | `dur - 1m` | ATRAPADA | `test_alignment_equals_previous_semantics_without_gaps[0-1min-5m-5min]` |
| AL4 | rule_classes.py:84 | `fillna(False)` | `fillna(True)` | ATRAPADA | `test_mtf_alignment_no_lookahead` |
| AL5 | rule_classes.py:82 | `dur` | `dur + 1m` | ATRAPADA | `test_mtf_alignment_no_lookahead` |
| FL1 | timeframes.py:117 | `max(timeframe_ms(tf) …)` | `min(…)` (el más fino) | ATRAPADA | `test_floor_to_bucket_uses_the_coarsest_timeframe` |
| FL2 | timeframes.py:118 | `step = max(step, 1m)` | borrado | **EQUIVALENTE** | – |
| FL3 | timeframes.py:119 | `ms - ms % step` | `ms` | ATRAPADA | `test_floor_to_bucket_uses_the_coarsest_timeframe` |
| FL4 | timeframes.py:117 | `default=timeframe_ms("1m")` | `default=timeframe_ms("1d")` | **SOBREVIVIÓ** | – |
| LF1 | resample.py:187 | `start_ms = floor_to_bucket(...)` | borrado (sin alinear) | ATRAPADA | `test_load_frames_aligns_start_down_to_the_coarsest_bucket` |
| LF2 | resample.py:189 | huecos sobre el rango alineado | huecos sobre el `start_ms` original | ATRAPADA | `test_load_frames_aligns_start_down_to_the_coarsest_bucket` |
| LF3 | resample.py:185 | validar timeframes antes de alinear | sin validación previa | ATRAPADA | `test_load_frames_reads_float_and_validates_timeframes` |
| LF4 | resample.py:190 | `on_gap == "raise"` | `on_gap == "allow"` | ATRAPADA | `test_load_frames_raises_on_gap_by_default` |
| LF5 | resample.py:192 | `FrameCache(base, gaps=gaps)` | `gaps=()` | ATRAPADA | `test_allow_returns_gaps` |
| LF6 | resample.py:182 | `if on_gap not in ("raise","allow"): raise` | `if False:` | **SOBREVIVIÓ** | – |
| LF7 | resample.py:188 | `read_candles(…, end_ms)` | `end_ms - 1m` | ATRAPADA | `test_load_frames_raises_on_gap_by_default` |

### `gaps`, `select_perps`, `DumpRef`, `timeframes`, `SeriesFailure`

| # | Archivo:línea | Original | Mutado | Resultado | Test que la atrapó |
|---|---|---|---|---|---|
| GP1 | gaps.py:195 | `day_ms(e.until or today)` | `day_ms(today)` | ATRAPADA | `test_until_bounds_the_checked_range` |
| GP3 | gaps.py:199 | `first_ms = bounds[0]` | `bounds[1]` | ATRAPADA | `test_summarize_separates_explained_and_unexplained` |
| GP4 | gaps.py:174 | `n_missing` = explicados + no explicados | solo no explicados | ATRAPADA | `test_series_counts_explained_and_unexplained_gaps` |
| GP5 | gaps.py:170 | `n_gaps` = explicados + no explicados | solo no explicados | ATRAPADA | `test_series_counts_explained_and_unexplained_gaps` |
| GP6 | gaps.py:242 | encabezado `len(unexplained_rows)` | `len(explained_rows)` | **SOBREVIVIÓ** | – |
| GP7 | gaps.py:214 | `no_data` si `first_ms is None` | `is not None` | ATRAPADA | `test_render_orders_sections_and_shows_since_next_to_first_candle` |
| GP8 | gaps.py:218 | `for g in s.unexplained` | `s.unexplained[:1]` | **SOBREVIVIÓ** | – |
| GP9 | gaps.py:201 | `classify(...)` | todo como no explicado | ATRAPADA | `test_summarize_separates_explained_and_unexplained` |
| SP1 | funding.py:386 | `if unknown: raise` | `if False:` | ATRAPADA | `test_select_perps_filters_by_venue_and_symbols` |
| SP2 | funding.py:388 | `[e for e in perps if e.symbol in wanted]` | `perps` | ATRAPADA | `test_select_perps_filters_by_venue_and_symbols` |
| SP3 | funding.py:382 | `if symbols is None:` | `if not symbols:` (`[]` pasa a ser "todos") | ATRAPADA | `test_select_perps_filters_by_venue_and_symbols` |
| SP4 | funding.py:404 | `if spot: raise` (sync_funding_universe) | `if False:` | ATRAPADA | `test_universe_sync_rejects_non_perpetual_entries` |
| DR1 | download.py:141 | `if self.interval != BASE_TF:` | `if self.interval is None:` (klines en 1h pasa) | ATRAPADA | `test_dump_ref_rejects_inconsistent_fields[args2]` |
| DR2 | download.py:144 | aggTrades con intervalo: raise | `if False:` | ATRAPADA | `test_dump_ref_rejects_inconsistent_fields[args3]` |
| TF1 | timeframes.py:93 | `day_ms`: `days * DAY_MS` | `(days + 1) * DAY_MS` | ATRAPADA (solo en la suite completa) | `test_data_cli::test_cli_funding_prints_intervals` |
| TF2 | timeframes.py:98 | `ms_date`: `ms // DAY_MS` | `(ms - 1) // DAY_MS` | ATRAPADA | `test_without_daily_since_the_quarterly_points_fail_loud` |
| TF3 | timeframes.py:103 | `fromtimestamp(ms/1000, tz=UTC)` | sin `tz` (hora local) | **SOBREVIVIÓ en UTC** (atrapada solo en UTC-3) | (`test_render_orders_sections…` solo fuera de UTC) |
| TF4 | timeframes.py:103 | `"-" if ms is None` | `"None"` | **SOBREVIVIÓ** | – |
| TF5 | timeframes.py:66 | `get_timeframe`: KeyError | `TIMEFRAMES.get(name, TIMEFRAMES["1m"])` | ATRAPADA | `test_timeframe_ms_unknown_lists_valid` |
| TF6 | timeframes.py:80 | `if tf.ms is None: raise` | `if False:` | ATRAPADA | `test_timeframe_ms_month_has_no_fixed_duration` |
| TF7 | timeframes.py:50 | 3d `pandas_freq=None` | `"72h"` (habilita sin verificar) | ATRAPADA | `test_calendar_timeframes_are_not_resampleable_yet` |
| TF8 | timeframes.py:47 | 1d `"24h"` | `"1D"` | ATRAPADA | `test_pandas_freq_matches_ms[1d]` |
| SF1 | cli.py:50 | `_print_failures` muestra `{f.symbol}` | sin símbolo | ATRAPADA | `test_cli_external_exit_code_on_series_failure` |
| SF2 | download.py:606 | `SeriesFailure(e.venue, e.symbol, …)` | `(e.symbol, e.venue, …)` | ATRAPADA | `test_series_failure_does_not_stop_the_universe` |
| SF3 | external.py:414 | `error_type = type(exc).__name__` | `"Error"` | ATRAPADA | `test_sync_external_honors_max_gap_days_from_the_manifest[3-False]` |
| SF4 | cli.py:102 | `timestamp() * 1000` (funding) | `timestamp()` | ATRAPADA | `test_cli_funding_prints_intervals` |
| SF5 | download.py:577 | `_SERIES_ERRORS` con `CandleConflict` | sin `CandleConflict` | ATRAPADA | `test_conflict_is_a_series_failure_naming_the_file` |

(GP2 no se aplicó: `if first_ms < end_ms else []` es equivalente por construcción, porque `find_gaps` con un rango vacío devuelve `[]`. No se cuenta.)

---

## Sobrevivientes: demostración, test que falta y gravedad

Cada demostración es un script ad-hoc del scratchpad, fuera de `tests/`, que se ejecutó con el código original y con la mutación aplicada en el worktree.

### LF6: `load_frames` acepta cualquier `on_gap` (`resample.py:182`). VALE LA PENA (prioridad alta)
- **Evidencia:** 120 velas de 1m con un hueco en el minuto 50, `load_frames(…, ["1h"], …, on_gap="Raise")`.
  - Original: `ValueError: on_gap invalido: 'Raise'`.
  - Mutado: devuelve el cache con 1 hueco, sin error.
- **Error real:** un `on_gap` mal escrito ("Raise", "strict", "error") apaga en silencio el guard de huecos. El research correría sobre datos con agujeros creyendo que `load_frames` los habría rechazado. El `Literal` del tipo solo protege si alguien corre un chequeador de tipos, y el CI no lo corre.
- **Test que falta:** `load_frames` con `on_gap` inválido, sobre un rango **con** huecos, espera `ValueError`. Tiene que ser con huecos: sin huecos, el mutante devuelve lo mismo que el original para cualquier valor.
- **Por qué no es BLOQUEANTE:** no hace falta un error del código, sino del llamador. Pero el efecto es un guard que no guarda, en la misma familia que "error tragado". Conviene cerrarlo antes de que la Fase 4 escriba el cargador de live.

### GP8: el reporte muestra solo el primer hueco sin explicar de cada serie (`gaps.py:218`). VALE LA PENA (prioridad alta)
- **Evidencia:** un día de BTCUSDT con dos huecos sin explicar (01:40 a 01:42 y 11:40 a 11:41).
  - Original: la sección lista las dos filas.
  - Mutado: lista solo la primera. La tabla de series sigue contando 2, pero la sección de lo no explicado, que es la que se lee primero, esconde un hueco.
- **Por qué no lo ve el test actual:** `test_render_orders_sections_and_shows_since_next_to_first_candle` arma un solo hueco sin explicar por serie.
- **Test que falta:** `render_gap_report` sobre una serie con dos o más huecos sin explicar. Afirmar que aparece una fila por hueco, con sus fechas, y que la cantidad de filas de la sección es igual a la suma de `len(s.unexplained)`.

### GP6: el encabezado "Huecos sin explicar (N)" cuenta los explicados (`gaps.py:242`). VALE LA PENA
- **Evidencia:** dos huecos sin explicar y ninguno explicado.
  - Original: `## Huecos sin explicar (2)`.
  - Mutado: `## Huecos sin explicar (0)`, con las dos filas debajo.
- **Error real:** quien mira el resumen (o lo parsea en un cron) ve "0 sin explicar" y no lee la tabla.
- **Por qué no lo ve el test actual:** su fixture tiene 1 explicado y 1 sin explicar, así que los dos conteos coinciden.
- **Test que falta:** conteos distintos en las dos secciones (por ejemplo, 2 sin explicar y 1 explicado), afirmando cada encabezado.

### RD6: `attrs["publication_lag_days"]` fijo en 1 (`external.py:327`). VALE LA PENA
- **Evidencia:** una serie con lag 14.
  - Original: `attrs lag: 14`.
  - Mutado: `attrs lag: 1`. El índice sigue bien (2024-03-28 para el dato del 14).
- **Error real:** el docstring promete el lag en `attrs` para quien consuma el frame. Un consumidor que lo use para razonar (por ejemplo, para decidir cuánta historia pedir o para auditar) recibe 1 en una serie semanal. No hay look-ahead, porque el índice es correcto, pero el metadato miente.
- **Por qué no lo ve el test actual:** `test_read_index_is_availability_and_date_is_the_source_date` afirma `attrs == 1` con el lag por defecto, que coincide con la mutación.
- **Test que falta:** en `test_bar_is_invisible_until_date_plus_lag` (lag 14), afirmar también `df.attrs["publication_lag_days"] == 14`.

### TF3: `fmt_ms` en hora local (`timeframes.py:103`). VALE LA PENA
- **Evidencia:** `fmt_ms(1710460800000)`.
  - Original: `"2024-03-15 00:00"`.
  - Mutado, en UTC-3: `"2024-03-14 21:00"`.
  - Mutado, con `TZ=UTC0`: `"2024-03-15 00:00"`, idéntico al original.
  - La suite completa con la mutación y `TZ=UTC0` da **código de salida 0**.
- **Error real:** en una máquina fuera de UTC, el reporte de huecos y la salida del CLI muestran horas corridas. En la máquina de desarrollo lo atrapa `test_render_orders…` por casualidad de zona horaria. En el CI (`ubuntu-latest`, UTC) y en un VPS en UTC, sobrevive.
- **Test que falta:** un test de `fmt_ms` que fije una zona distinta de UTC (con `monkeypatch.setenv("TZ", …)` y `time.tzset()` donde exista, o mockeando la zona local) y afirme `"2024-03-15 00:00"`.

### FL4: `floor_to_bucket` sin timeframes alinea a 1d (`timeframes.py:117`). VALE LA PENA
- **Evidencia:** `floor_to_bucket(15-mar 03:17:05, [])`.
  - Original: `2024-03-15 03:17:00`.
  - Mutado: `2024-03-15 00:00:00`.
- **Error real:** `load_frames(…, timeframes=[])` leería desde medianoche y buscaría huecos en horas que nadie pidió. Un `GapError` espurio es poco probable, porque hoy nadie llama con la lista vacía.
- **Por qué no lo ve el test actual:** `test_floor_to_bucket_is_at_least_one_minute` usa un `t` que ya está alineado al día (2024-03-15 00:00), así que 1m y 1d dan lo mismo.
- **Test que falta:** el mismo test con un `t` que no esté alineado ni a la hora (por ejemplo, 03:17:05), afirmando 03:17:00.

### TF4: `fmt_ms(None)` devuelve `"None"` (`timeframes.py:103`). VALE LA PENA (prioridad baja)
- **Evidencia:** el original da `"-"` y el mutado `"None"`.
- **Error real:** cosmético. La salida de `sync` muestra "serie None a None" para una serie vacía.
- **Test que falta:** `assert fmt_ms(None) == "-"`, junto al test de `fmt_ms` de TF3.

### FL2: EQUIVALENTE
`step = max(step, timeframe_ms("1m"))` no cambia nada: el menor `ms` del catálogo es 60000 (verificado), y `timeframe_ms` lanza error ante cualquier timeframe desconocido o sin duración fija. Solo dejaría de ser equivalente si se agregara un timeframe de menos de 1m. En ese caso la línea es la que garantiza el "mínimo 1m" del docstring, y convendría un test que lo afirme.

---

## Atrapadas de rebote o solo por la suite completa

- **FC3** (sin rollback en `insert_funding`): la atrapa `test_spot_funding_is_rejected_by_schema`, porque el `IntegrityError` deja la transacción abierta. Ningún test de conflicto de funding verifica que el lote rechazado no deja filas. Es el mismo hueco que IN2 en funding; ver arriba.
- **TF1** (`day_ms` corrido un día): no la ve `test_data_timeframes.py`, que no tiene un test directo de `day_ms`. Cae recién en la suite completa, en un test del CLI de funding. Conviene un test directo de `day_ms` y `ms_date` como inversas, con un par de fechas fijas.
- **SF3** (el `error_type` como constante): la atrapa un test de `max_gap_days` que casualmente afirma `error_type`. Está bien, pero de costado.
- **IN5:** solo el test directo de `insert_new_rows`, como corresponde.
- No hubo mutaciones que atrapara solo un property test.

## Observaciones (no son mutaciones)

1. **Funding es el llamador más flojo de `insert_new_rows`.** Candles y external tienen un test de lote mixto (filas nuevas más una en conflicto) que verifica el rollback. Funding no. Hoy lo cubre el test directo de la función compartida, pero la invariante "nunca se pisa" de funding no está especificada desde su propio módulo.
2. **Dependencia de la zona horaria (TF3).** La suite local corre en UTC-3 y el CI en UTC. Un test que pase en uno y falle en el otro por la zona es un test frágil. Uno que atrape un bug solo fuera de UTC es un guard que el CI no tiene.
3. El pedido de REDISEÑO DE TESTS del v0.4 para `external.py` queda resuelto, y el de "en el límite" para `manifest.py` y `cli.py` también: 0 sobrevivientes en los dos en esta corrida.

## Limpieza

- Worktree `sr-aurum-mutacion-1790731679-896` borrado con `git worktree remove --force` y `git worktree prune`. `git worktree list` muestra solo el principal.
- `git status --porcelain` del árbol del usuario es idéntico al de antes de empezar (`diff` vacío): "arbol del usuario intacto". Este reporte se escribió **después** de esa comparación y es el único archivo nuevo que agregó esta corrida.
- No hubo commits. HEAD sigue en `0f329a0`.

**Confianza: ALTA.**
- Se verificó el montaje (import desde la copia), la línea de base quedó en verde y el control se atrapó.
- Los veredictos salen del código de salida.
- Cada sobreviviente tiene una demostración ejecutada con el original y con la mutación.
- TF3 se confirmó con `TZ=UTC0` sobre la suite completa.
