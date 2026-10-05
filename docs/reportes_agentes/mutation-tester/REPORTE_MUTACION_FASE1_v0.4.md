# Mutation testing, Fase 1 (Datos): series externas y CLI

- **Alcance:** commits `57ec11a` (series externas) y `4b1f865` (CLI), rango `4218e28..4b1f865`. Los commits intermedios de ese rango solo tocan tests, docs y el agente.
- **Código mutado:**
  - corrida EXT: `src/sr_aurum/data/external.py`
  - corrida CLI: `cli.py` y `__main__.py`; en `funding.py`, solo `sync_funding_universe`; en `schema.py`, las columnas nuevas de `external_meta`; en `manifest.py`, `ExternalSeries` y `load_external`
- **HEAD:** `4b1f865`, rama `Fase_1-Datos`.
- **Agente:** `mutation-tester`, dos corridas en paralelo (EXT y CLI) con worktrees y subcarpetas propias.
- **Fecha:** 2026-09-27.

## Resultado: 34/72 atrapadas

| Corrida | Módulos | Atrapadas | Sobrevivientes | Equivalentes |
|---|---|---|---|---|
| EXT | `external.py` | 13 / 33 | 20 | 0 |
| CLI | `cli.py` + `__main__.py` | 7 / 14 | 7 | 0 |
| CLI | `sync_funding_universe` | 8 / 12 | 4 | 0 |
| CLI | `ExternalSeries` / `load_external` | 5 / 10 | 5 | 0 |
| CLI | columnas de `external_meta` | 1 / 3 | 2 | 0 |
| **Total** | | **34 / 72** | **38** | **0** |

Cada sobreviviente tiene una demostración ejecutada: un script ad-hoc, fuera de `tests/`, con una entrada concreta donde el código original y el mutado se comportan distinto. Ninguna resultó equivalente.

| Gravedad | Cantidad | Mutaciones |
|---|---|---|
| BLOQUEANTE | 9 | EXT-M9, EXT-M18, EXT-M21, EXT-M22, EXT-M23, EXT-M24 · CLI-M2, CLI-M12, CLI-F2 |
| VALE LA PENA | 29 | el resto |

### REDISEÑO DE TESTS

- **`external.py`:** sobrevivieron 20 de 33 mutaciones. Los tests cubren el camino feliz y el formato del parser de Stooq. No especifican:
  - la validación del parser de FRED;
  - la semántica de lectura de `read_daily`: rango, tipos e índice;
  - la transacción de `insert_daily` fuera del conflicto en el close;
  - qué persiste `sync_external`: sha, `fetched_at_ms`, `max_gap_days`, `last_date` y el aislamiento de errores.

  Hace falta una batería de tests por función. Parchear de a uno no alcanza.
- **Columnas nuevas de `external_meta`:** sobreviven 2 de 3. La muestra es chica, pero hoy solo se prueba el CHECK `>= 0`, y encima desde `test_data_external.py`. No se prueban el NOT NULL de `rows_discarded` ni la columna `daily_since`.
- **En el límite, sin pasar la mitad:** `manifest.py` (5/10) y `cli.py` + `__main__.py` (7/14).

## Montaje

- Dos worktrees desechables en HEAD (`…-EXT` y `…-CLI`). Scripts en subcarpetas propias del scratchpad.
- Intérprete `.venv`, con `PYTHONDONTWRITEBYTECODE=1` y `PYTHONPATH` al `src` de cada worktree. Se verificó que el import saliera de la copia.
- Línea de base: 502 tests en verde, código de salida 0, en las dos corridas.
- Controles, ambos atrapados:
  - EXT: `ON CONFLICT DO NOTHING` cambiado a `DO UPDATE` en `external.py:229`. Lo atrapó `test_reinsert_is_idempotent`.
  - CLI: la misma mutación en `candles.py:128`. La atrapó `test_conflict_rolls_back_the_whole_batch`.
- Cada mutación se aplicó sola. Primero corrieron los tests del módulo con `-x` y, si pasaban, la suite completa. El resultado se decidió por el código de salida. Después se revirtió y se comprobó `git diff --quiet`.

---

## Tabla: `external.py` (corrida EXT)

| # | Línea | Original | Mutado | Resultado | Test que la atrapó |
|---|---|---|---|---|---|
| EXT-M0 | :229 | `ON CONFLICT DO NOTHING` | `DO UPDATE SET o/h/l/c` | ATRAPADA (control) | `test_reinsert_is_idempotent` |
| EXT-M1 | :76 | `(d-_EPOCH).days*_DAY_MS` | `(days-1)*_DAY_MS` | ATRAPADA | `test_stooq_parse_fixture` |
| EXT-M2 | :118 | `len(r) != len(header)` | `len(r) < 5` | SOBREVIVIÓ | – |
| EXT-M3 | :121 | `not any(values.values())` | `not values["close"]` | ATRAPADA | `test_stooq_format_errors[sin-cierre]` |
| EXT-M4 | :126 | `any(present) and not all(present)` | `not all(present)` | SOBREVIVIÓ | – |
| EXT-M5 | :126 | `any(present) and not all(present)` | `False` | ATRAPADA | `test_stooq_format_errors[ohlc-parcial]` |
| EXT-M6 | :133 | `c = _scaled(close)` | `int(float(close)*1e8)` | ATRAPADA (de rebote) | `test_stooq_parse_fixture` |
| EXT-M7 | :134 | `… h >= c …` | sin `h >= c` | SOBREVIVIÓ | – |
| EXT-M8 | :134 | `… lo <= o …` | sin `lo <= o` | SOBREVIVIÓ | – |
| EXT-M9 | :164 | `_scaled(value)` (FRED) | `int(round(float(value)*1e8))` | SOBREVIVIÓ | – |
| EXT-M10 | :160 | `value in ("", ".")` | `value in ("",)` | ATRAPADA | `test_fred_parse_dot_means_absent` |
| EXT-M11 | :167 | `_check_increasing` (FRED) | borrado | SOBREVIVIÓ | – |
| EXT-M12 | :173 | `b.date_ms <= a.date_ms` | `<` | SOBREVIVIÓ | – |
| EXT-M13 | :195 | `date_ms >= cut` | `> cut` | ATRAPADA | `test_gold_daily_series_starts_at_daily_since…` |
| EXT-M14 | :198 | `gap > max_gap_days` | `>=` | ATRAPADA | `test_gap_larger_than_max…` |
| EXT-M15 | :203 | `rows_discarded=len(bars)-len(kept)` | `0` | ATRAPADA | `test_gold_daily_series_starts_at_daily_since…` |
| EXT-M16 | :219 | `raise FetchError` (404) | `return [], ""` | ATRAPADA | `test_fetch_fred_404_is_an_error` |
| EXT-M17 | :220 | `sha256(payload)` | `sha256(series_id)` | SOBREVIVIÓ | – |
| EXT-M18 | :233 | `date_ms < ?` | `date_ms <= ?` | SOBREVIVIÓ | – |
| EXT-M19 | :259 | `if conn.in_transaction:` | `if False:` | SOBREVIVIÓ | – |
| EXT-M20 | :267 | `n_new < len(bars)` | `n_new < 0` | ATRAPADA | `test_revised_value_raises_conflict…` |
| EXT-M21 | :272 | `stored != astuple(b)` | compara solo el close | SOBREVIVIÓ | – |
| EXT-M22 | :292 | `conn.rollback()` | `pass` | SOBREVIVIÓ | – |
| EXT-M23 | :316 | close con dtype `int64` | `float64` | SOBREVIVIÓ | – |
| EXT-M24 | :318 | índice `r[0]` | `r[0]` − 1 día | SOBREVIVIÓ | – |
| EXT-M25 | :357 | `_SERIES_ERRORS` con `FetchError` | sin `FetchError` | SOBREVIVIÓ | – |
| EXT-M26 | :357 | `_SERIES_ERRORS` con `ExternalConflict` | sin `ExternalConflict` | SOBREVIVIÓ | – |
| EXT-M27 | :357 | tupla de 4 clases | `(Exception,)` | ATRAPADA | `test_sync_external_unexpected_error_propagates` |
| EXT-M28 | :387 | `sha256(data)` | `sha256(bytes(path))` | SOBREVIVIÓ | – |
| EXT-M29 | :390 | `max_gap_days=meta.max_gap_days` | omitido (queda 10) | SOBREVIVIÓ | – |
| EXT-M30 | :397 | `fetched_at_ms=now_ms` | `0` | SOBREVIVIÓ | – |
| EXT-M31 | :411 | `last_date = bars[-1]` | `bars[0]` | SOBREVIVIÓ | – |
| EXT-M32 | :269 | `hi = max(...) + 1` | sin `+ 1` | ATRAPADA | `test_reinsert_is_idempotent` |
| EXT-M33 | :294 | `skipped_identical=len-n_new` | `0` | ATRAPADA | `test_reinsert_is_idempotent` |

## Tabla: CLI, funding, manifest y schema (corrida CLI)

| # | Archivo:línea | Original | Mutado | Resultado | Test que la atrapó |
|---|---|---|---|---|---|
| CLI-C0 | candles.py:128 | `ON CONFLICT DO NOTHING` | `DO UPDATE SET …` | ATRAPADA (control) | `test_conflict_rolls_back_the_whole_batch` |
| CLI-M1 | cli.py:97 (sync) | `return 1 if result.failures else 0` | `return 0` | ATRAPADA | `test_cli_exit_code_on_checksum_failure` |
| CLI-M2 | cli.py:118 (funding) | `return 1 if result.failures else 0` | `return 0` | SOBREVIVIÓ | – |
| CLI-M3 | cli.py:154 (external) | `return 1 if result.failures else 0` | `return 0` | ATRAPADA | `test_cli_external_exit_code_on_series_failure` |
| CLI-M4 | cli.py:104 | `if symbols is not None and not set(symbols) <= perps` | `if False and …` | ATRAPADA | `test_cli_funding_rejects_symbols_outside_the_universe` |
| CLI-M5 | cli.py:102 | `[s.strip() for s in … if s.strip()]` | `[s for s in …]` | SOBREVIVIÓ | – |
| CLI-M6 | cli.py:102 | `None if args.symbols is None` | `[] if …` | ATRAPADA | `test_cli_funding_prints_intervals` |
| CLI-M7 | cli.py:103 | `e.venue == FUNDING_VENUE` | `!=` | SOBREVIVIÓ | – |
| CLI-M8 | cli.py:134 | `int(clock().timestamp() * 1000)` | `int(clock().timestamp())` | SOBREVIVIÓ | – |
| CLI-M9 | cli.py:124 | `open_market_db(args.db, read_only=True)` | `open_market_db(args.db)` | SOBREVIVIÓ | – |
| CLI-M10 | cli.py:36 | `"data/external.db"` | `"data/market.db"` | SOBREVIVIÓ | – |
| CLI-M11 | cli.py:164 | `required=True` | `required=False` | ATRAPADA | `test_subcommand_is_required` |
| CLI-M12 | __main__.py:7 | `sys.exit(main())` | `main()` | SOBREVIVIÓ | – |
| CLI-M13 | cli.py:51 | `if not failures: return` | `if failures: return` | ATRAPADA | `test_cli_exit_code_on_checksum_failure` |
| CLI-M14 | cli.py:92 | `…, args.out, out)` | `…, None, out)` | ATRAPADA | `test_cli_sync_and_gaps_write_the_report_with_out` |
| CLI-F1 | funding.py:406 | `except _SYMBOL_ERRORS` (loop) | `except Exception` | ATRAPADA | `test_universe_sync_unexpected_error_propagates` |
| CLI-F2 | funding.py:415 | `except _SYMBOL_ERRORS` (fundingInfo) | `except Exception` | SOBREVIVIÓ | – |
| CLI-F3 | funding.py:374 | `(…, FundingConflict, FetchError)` | sin `FetchError` | SOBREVIVIÓ | – |
| CLI-F4 | funding.py:374 | `(FundingResponseError, FundingConflict, …)` | sin `FundingConflict` | SOBREVIVIÓ | – |
| CLI-F5 | funding.py:408 | `continue` | `break` | ATRAPADA | `test_universe_sync_isolates_symbol_failures` |
| CLI-F6 | funding.py:405 | `since_ms=_day_ms(e.since)` | `since_ms=0` | ATRAPADA | `test_universe_sync_uses_since_and_stores_info_only_for_universe_symbols` |
| CLI-F7 | funding.py:414 | `[i for i in … if i.symbol in wanted]` | `list(…)` | ATRAPADA | `test_universe_sync_uses_since_and_stores_info_only…` |
| CLI-F8 | funding.py:400 | filtro `if e.symbol in symbols` | borrado | ATRAPADA | `test_universe_sync_symbols_filter_and_unknown_symbol` |
| CLI-F9 | funding.py:398 | `if unknown: raise` | `if False:` | ATRAPADA | `test_universe_sync_symbols_filter_and_unknown_symbol` |
| CLI-F10 | funding.py:412 | `wanted = {r.symbol for r in reports}` | `{e.symbol for e in perps}` | SOBREVIVIÓ | – |
| CLI-F11 | funding.py:418 | `stored = insert_funding_info(...)` | `stored = len(infos)` | ATRAPADA | `test_universe_sync_uses_since_and_stores_info_only…` |
| CLI-F12 | funding.py:395 | `[e for e in universe if e.venue == FUNDING_VENUE]` | `list(universe)` | ATRAPADA | `test_universe_sync_uses_since_and_stores_info_only…` |
| CLI-X1 | manifest.py:178 | `class _ExternalFile(_Strict)` | `(BaseModel)` | SOBREVIVIÓ | – |
| CLI-X2 | manifest.py:145 | `class ExternalSeries(_Strict)` | `(BaseModel)` | SOBREVIVIÓ | – |
| CLI-X3 | manifest.py:155 | `kind: Literal["price","yield","level"]` | `kind: str` | SOBREVIVIÓ | – |
| CLI-X4 | manifest.py:156 | `role: Literal[...]` | `role: str` | SOBREVIVIÓ | – |
| CLI-X5 | manifest.py:192 | `n_crossval < MIN_CROSSVAL` | `<=` | ATRAPADA | `test_external_requires_at_least_15_crossval` |
| CLI-X6 | manifest.py:187 | `key = (e.source, e.symbol)` | `(e.source, e.symbol, e.name)` | ATRAPADA | `test_external_rejects_duplicates` |
| CLI-X7 | manifest.py:173 | `v <= 0` | `v < 0` | ATRAPADA | `test_external_max_gap_days_is_positive_and_defaults_to_10` |
| CLI-X8 | manifest.py:166 | `re.fullmatch` | `re.match` | ATRAPADA | `test_external_symbol_cannot_escape_the_raw_dir[a/b]` |
| CLI-X9 | manifest.py:166 | `… or ".." in v` | borrado | ATRAPADA | `test_external_symbol_cannot_escape_the_raw_dir[a..b]` |
| CLI-X10 | manifest.py:191 | `sum(e.role == "crossval" …)` | `len(entries)` | SOBREVIVIÓ | – |
| CLI-S1 | schema.py:127 | `CHECK (rows_discarded >= 0)` | borrado | ATRAPADA | `test_data_external::test_rows_discarded_is_checked_by_schema` |
| CLI-S2 | schema.py:127 | `rows_discarded INTEGER NOT NULL` | sin `NOT NULL` | SOBREVIVIÓ | – |
| CLI-S3 | schema.py:127 | `rows_discarded INTEGER NOT NULL` | `NOT NULL DEFAULT 0` | SOBREVIVIÓ | – |

---

## Bloqueantes: qué pasa y qué test falta

### EXT-M18: `read_daily` cerrado por arriba (`external.py:233`). Look-ahead y rango semiabierto
- **Evidencia:** con barras el 14 y el 15, `read_daily(start=14, end=15)` devuelve 1 fila en el original y 2 en el mutado.
- **Error real:** quien pide `[start, t)` para no ver datos de `t` recibe la barra fechada en `t`.
- **Test que falta:** leer con `end_ms` exactamente igual a la fecha de una barra guardada y afirmar que esa barra no aparece; afirmar también que `start_ms` es inclusivo.

### EXT-M24: índice de `read_daily` corrido un día (`external.py:318`). Invariante 1
- **Evidencia:** la barra del 14 aparece indexada como 2024-03-13.
- **Error real:** el cierre de un día queda disponible un día antes.
- **Test que falta:** afirmar los valores exactos del índice, no solo la zona horaria. Hoy `test_kind_is_persisted` mira solo la zona.

### EXT-M9: FRED parseado por `float` (`external.py:164`). Invariante 2
- **Evidencia:**
  - `0.123456789`: el original falla con "más de 8 decimales" y el mutado lo redondea en silencio a `12345679`.
  - `123456789.12345679`: el original da `12345678912345679` y el mutado `12345678912345680`.
- **Test que falta:** `parse_fred_csv` con 9 decimales espera el error, y con un valor grande de 8 decimales espera el entero exacto.

### EXT-M23: close leído como `float64` (`external.py:316`). Invariante 2
- **Evidencia:** un close de `90071992.54740993` se lee como `9007199254740993` en el original y como `9007199254740992.0` en el mutado.
- **Por qué no lo ve el test actual:** su `tolist()` compara iguales un float y un int.
- **Test que falta:** afirmar que `df["close"].dtype == "int64"` y que o/h/l son `Int64`, con un valor mayor que 2^53.

### EXT-M21: el conflicto compara solo el close (`external.py:272`). Error tragado
- **Evidencia:** reinsertar el mismo día con el high cambiado de 12 a 13 lanza `ExternalConflict` en el original. El mutado devuelve `skipped_identical=1`.
- **Error real:** una revisión de open, high o low se declara idéntica y el dato nuevo se descarta en silencio.
- **Test que falta:** parametrizar el test de revisión con cambios en open, high y low por separado, no solo en el close.

### EXT-M22: sin `rollback` después del conflicto (`external.py:292`). Persiste datos de un lote rechazado
- **Evidencia:** un lote trae el día 14 revisado y el día 15 nuevo.
  - Original: después del conflicto queda `in_transaction=False` y el día 15 no está.
  - Mutado: la transacción sigue abierta, el siguiente `insert_daily` lanza `RuntimeError` y, tras un commit posterior, el día 15 queda persistido.
- **Por qué no lo ve el test actual:** su lote no trae días nuevos.
- **Test que falta:** incluir un día nuevo en el lote revisado y afirmar dos cosas: que ese día no está en la base y que `conn.in_transaction` es `False`.

### CLI-M2: `funding` sale con 0 aunque falle un símbolo (`cli.py:118`). Error tragado
- **Evidencia:** con una API que responde con XRPUSDT cuando se pidió BTCUSDT, el original devuelve 1 y el mutado 0.
- **Error real:** un cron de funding con un perpetuo roto termina "bien".
- **Test que falta:** `main(["funding", …])` con un símbolo que devuelve una respuesta inválida. Afirmar código 1 y que la salida muestre "FALLAS (1)" y el símbolo. Hoy `sync` y `external` tienen su test de código de salida; `funding` no.

### CLI-M12: `__main__` descarta el código de salida (`__main__.py:7`)
- **Evidencia:** con `main` reemplazado por una función que devuelve 1, el original sale con 1 y el mutado con 0.
- **Error real:** `python -m sr_aurum.data …`, que es como lo llama el cron, sale siempre con 0. Todos los códigos de salida del CLI dejan de servir.
- **Por qué no lo ve el test actual:** el único test es `--help`, que sale por el `SystemExit` de argparse y no pasa por `sys.exit(main())`.
- **Test que falta:** un subproceso con `python -m sr_aurum.data` y un comando que termine en 1 (o `main` parcheado), afirmando ese código.

### CLI-F2: el `except` de `fundingInfo` ampliado a `Exception` (`funding.py:415`). Error tragado
- **Evidencia:** con un fetcher que lanza `TypeError` solo en `fundingInfo`, el original propaga el error y el mutado lo registra como `failures=[("fundingInfo", "TypeError")]`, sin traceback.
- **Mitigación:** el código de salida igual queda en 1.
- **Por qué no lo ve el test actual:** el test de propagación falla antes, en el loop, y nunca llega a `fundingInfo`.
- **Test que falta:** fundingRate responde bien, fundingInfo lanza `TypeError`, y el test afirma `pytest.raises(TypeError)`.

---

## Vale la pena: qué pasa y qué test falta

### `external.py`

| # | Error real / evidencia | Test que falta |
|---|---|---|
| EXT-M2 | Una fila con otra cantidad de columnas que la cabecera se acepta: una fila corrida entra con los precios desplazados. | En `test_stooq_format_errors`, una fila con una columna de más y otra con una de menos. |
| EXT-M4 | Una fila con solo close (`2024-03-14,,,,11`) se rechaza, contra el contrato del docstring y del diseño. | Parsear una fila con solo close y esperar o/h/l en `None`. |
| EXT-M7, EXT-M8 | Un OHLC incoherente pasa el parser. El CHECK del DDL lo frena con `IntegrityError`, que no está en `_SERIES_ERRORS`, así que `sync_external` aborta todas las series en vez de aislar la mala. | Parametrizar el caso incoherente con las 5 desigualdades por separado. |
| EXT-M11 | FRED acepta fechas desordenadas o duplicadas. | `parse_fred_csv` con fechas desordenadas y con fechas duplicadas debe lanzar "duplicadas o desordenadas". |
| EXT-M12 | Stooq acepta fechas duplicadas. Con dos filas iguales se traga el duplicado; con valores distintos lanza un `ExternalConflict` engañoso. | En `test_stooq_format_errors`, una fecha repetida. |
| EXT-M17, EXT-M28 | El sha guardado no es el del contenido, así que la procedencia queda inútil para auditar. | Afirmar el sha256 exacto del payload de FRED y del archivo de Stooq, y que cambia con el contenido. |
| EXT-M19 | Sin la guarda de transacción abierta, el rollback de `insert_daily` deshace el trabajo del llamador. | Llamar con una transacción abierta: `RuntimeError`, la transacción sigue abierta y el trabajo del llamador queda intacto. |
| EXT-M25, EXT-M26 | Un 404 de FRED o un conflicto en una serie cortan la corrida en vez de aislar esa serie. | Extender `test_sync_external_isolates_series_failures` con un 404 y con un conflicto; verificar `error_type` y que las otras series entraron. |
| EXT-M29 | Se ignora el `max_gap_days` del manifiesto y queda 10. | `sync_external` con `max_gap_days=3` y un salto de 4 días, en las dos direcciones. |
| EXT-M30 | `fetched_at_ms` se guarda como 0. | Afirmar que la meta guarda el `now_ms` inyectado. |
| EXT-M31 | `last_date` del reporte es la primera fecha. | Afirmar `last_date` además de `first_date`. |

### CLI, funding, manifest y schema

| # | Error real / evidencia | Test que falta |
|---|---|---|
| CLI-F3 | Un `FetchError` (por ejemplo, un 503) en un perpetuo corta la sincronización de todos los demás. | Dos perpetuos, el primero lanza `FetchError`: el segundo aparece en `reports` y la falla tiene `error_type` `"FetchError"`. |
| CLI-F4 | Un `FundingConflict` en un símbolo aborta la corrida entera. | El mismo esquema que F3, con un evento guardado que choca. Idealmente parametrizado sobre las 3 clases de `_SYMBOL_ERRORS`. |
| CLI-F10 | Se guarda `fundingInfo` de símbolos cuyo histórico falló, contra el docstring ("de los símbolos sincronizados"). | Un símbolo falla y la API de info lo lista: no queda fila en `funding_info` para ese símbolo. |
| CLI-M5 | `--symbols "BTCUSDT, ETHUSDT"`, con espacio, se rechaza con exit 2. | `--symbols " BTCUSDT , ETHUSDT,"` sincroniza exactamente esos dos. |
| CLI-M7 | El filtro de `--symbols` compara contra los spot: rechaza un perpetuo válido y acepta un spot. | Camino feliz con `--symbols` válido: código 0 y solo ese símbolo. Un símbolo solo spot: exit 2. |
| CLI-M8 | `fetched_at_ms` de external queda en segundos, una fecha de 1970. | Afirmar que `fetched_at_ms` es igual al reloj inyectado en ms. |
| CLI-M9 | `gaps` abre la base en escritura. Un `--db` mal escrito crea y migra una base vacía, y el reporte dice "falta todo" en vez de fallar. | `gaps` con una base inexistente falla y no crea el archivo; sobre una base existente, no la modifica. |
| CLI-M10 | La base por defecto de `external` apunta a `market.db`. | Afirmar el valor por defecto de `--db` de cada subcomando, como `test_default_raw_dirs` hace con `--raw`. |
| CLI-X1, CLI-X2 | Sin `extra="forbid"`, una clave mal escrita (`max_gap_dias: 30`) se ignora y queda 10. El docstring promete que falla en la carga. | `load_external` rechaza una clave desconocida en una serie y otra en la raíz. |
| CLI-X3, CLI-X4 | `kind: ratio` o `role: trading` pasan la carga y fallan recién en el CHECK de SQLite, en medio del sync. | Parametrizar `kind` y `role` inválidos, como se hace con `source`. |
| CLI-X10 | Un manifiesto con 14 crossval más otras series pasa el mínimo de 15 crossval (F1.9). | 14 crossval más series con otro rol debe rechazarse. |
| CLI-S2, CLI-S3 | `rows_discarded` sin NOT NULL o con DEFAULT 0: un escritor futuro que la omita deja un conteo inventado o desconocido. | Un INSERT sin la columna y otro con NULL dan `IntegrityError`. Ponerlos en `test_data_schema.py`. |

## Atrapadas de rebote o solo por property test

- **EXT-M6** (el close de Stooq por `float`): no la atrapa ninguna aserción de exactitud. Cae porque `42.9·1e8` da `4289999999`, que queda por debajo del high y dispara "OHLC incoherente". Con otros valores en el fixture sobreviviría. Conviene un test de exactitud en el parser de Stooq como el que ya existe para `parse_klines`.
- **EXT-M32 y EXT-M33:** las atrapa el test de idempotencia, no uno dedicado.
- **CLI-S1:** el CHECK de `external_meta` se prueba en `test_data_external.py`, no en `test_data_schema.py`.
- No hay property tests en estos módulos.

## Observaciones de diseño (no son mutaciones)

Las dos son decisiones de diseño y no se resuelven acá.

1. **Disponibilidad de las series diarias (EXT).**
   - Hoy `date_ms` y el índice de `read_daily` fechan la barra a medianoche UTC del **inicio** del día.
   - El cierre recién se conoce al final del día, y en FRED a veces días hábiles después.
   - Si en la Fase 6 se alinean estas series con velas de Binance por timestamp, se lee el cierre con al menos un día de adelanto.
   - El diseño no dice desde cuándo está disponible cada valor. Hay que decidirlo antes de que algo consuma estas series.
2. **Esquema de `external.db` sin migración (CLI).**
   - `57ec11a` agregó `daily_since` y `rows_discarded` a `DDL_EXTERNAL_V1` sin crear una migración nueva.
   - Una `external.db` creada antes (desde `c6dbdb1`) queda en `user_version=1` sin esas columnas, y `sync_external` falla con "no such column".
   - Hoy no hay ninguna `external.db` en el repo, así que es aceptable, siempre que ninguna base de ese tipo haya salido a otra máquina.

## Limpieza

- Los dos worktrees se borraron y se corrió `git worktree prune`. `git worktree list` muestra solo el principal.
- La única diferencia en el árbol del usuario es `?? docs/reportes_agentes/design-reviewer/`, que no crearon estas corridas. Probablemente viene de un design-reviewer en otra sesión.
- No hubo commits. HEAD sigue en `4b1f865`.

**Confianza: ALTA.** El montaje se verificó en las dos corridas, los controles se atraparon, los veredictos salen del código de salida y cada sobreviviente tiene una demostración ejecutada.
