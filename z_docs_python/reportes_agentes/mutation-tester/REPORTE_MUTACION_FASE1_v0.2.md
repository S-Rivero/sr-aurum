# Mutation testing, Fase 1 (Datos): revisión de sobrevivientes

- **Alcance:** commits `642c2c0..1a32a8a`, rama `Fase_1-Datos`
- **Fecha:** 2026-09-27
- **Agente:** `mutation-tester`, segunda pasada
- **Reemplaza a:** `REPORTE_MUTACION_FASE1.md`. Ver la sección de correcciones.

## Resumen

La primera pasada corrió tres agentes en paralelo con 146 mutaciones: **121 atrapadas, 22 sobrevivientes y 3 equivalentes**.

La segunda pasada re-aplicó las 22 sobrevivientes de forma independiente, cada una con la suite completa y decidiendo por el código de salida. En las 22 la suite queda verde. En las 22 hay además una demostración ejecutada, con una entrada concreta donde el código original y el mutado se comportan distinto. Resultado: **22 agujeros reales**, 0 equivalentes y 0 dudosas.

| Gravedad | Cantidad | Mutaciones |
|---|---|---|
| BLOQUEANTE | 6 | T2, T2b, M36 (look-ahead) · D20 (float en dinero) · F11 (funding contado dos veces) · M34 (hueco tragado) |
| VALE LA PENA | 16 | M5, M6, M7, M8, M11, S2, S2b, S18, S20, N1, T8, F7, F18, D14, M32, M37 |

| Corrida | Módulos | Atrapadas | Sobrevivientes | Equivalentes |
|---|---|---|---|---|
| A | candles, schema, manifest, timeframes | 53 / 68 | 13 | 2 |
| B | download, funding | 33 / 38 | 5 | 0 |
| C | gaps, resample, `_align_to_base`, warmup | 35 / 40 | 4 | 1 |
| **Total** | | **121 / 146** | **22** | **3** |

Ningún módulo perdió más de la mitad de sus mutaciones, así que no hace falta **REDISEÑO DE TESTS**. Las mutaciones de look-ahead aplicadas directamente al resampleo y a la alineación MTF se atraparon todas: `label`, `closed`, `origin`, el descarte del bucket abierto y del parcial inicial, `ffill` y `bfill`, y el desplazamiento por `tf.ms`. Los agujeros de look-ahead están en las **entradas** de esa lógica: el catálogo de timeframes y la validación de grilla.

## Montaje de la segunda pasada

- Se usó un worktree desechable en HEAD `1a32a8a`. El único cambio sin commitear del usuario era `docs/reportes_agentes/`, que no está trackeado y no afecta al código.
- Intérprete: `.venv\Scripts\python.exe`, con `PYTHONPATH` al `src` del worktree. Se verificó que el paquete se importara desde la copia.
- Línea de base verde: 379 tests.
- Control: `ON CONFLICT DO NOTHING` cambiado a `DO UPDATE` en `candles.py`. Salió con código 1 y la atrapó `test_conflict_rolls_back_the_whole_batch`.
- Después de cada mutación se revirtió y se comprobó que `git diff --quiet` quedara limpio. Al final se borró el worktree y el árbol del usuario quedó intacto.

---

## Tabla de sobrevivientes

| # | Archivo:línea | Mutación | Gravedad | Evidencia (original → mutado) |
|---|---|---|---|---|
| T2b | `timeframes.py:35` | 15m `ms = 5 min` | **BLOQUEANTE** | `_align_to_base` 15m con una señal a las 00:00: la señal pasa de visible desde 00:15 a visible desde 00:05. `resample` 15m con 10 velas base: `[]` → `[(00:00, n_base=10)]`, el bucket abierto. |
| T2 | `timeframes.py:33` | 3m `ms = 5 min` | **BLOQUEANTE** | `resample` 3m con 5 velas base: `[(00:00,3)]` → `[(00:00,3),(00:03,2)]`, un bucket en formación. |
| M36 | `resample.py:70` | sin el chequeo de grilla 1m | **BLOQUEANTE** | Base corrida 30 s, resample a 5m: `ValueError` → una vela 00:05 con el close de la vela de 00:09:30, que cierra a las 00:10:30. |
| D20 | `download.py:350` | `to_scaled(str(float(r[4])))` | **BLOQUEANTE** | close `9007199254.74099312`: `900719925474099312` → `900719925474099300`, sin error. |
| F11 | `funding.py:215` | `funding_time_ms <= ?` | **BLOQUEANTE** | [T0,T1) ∪ [T1,fin) sobre eventos en T0, T0+8h y T0+16h: 3 eventos → 4, y la suma de rate pasa de 30000 a 40000. |
| M34 | `resample.py:184` | `find_gaps` sin rango | **BLOQUEANTE** | Store con los minutos 10–19, `load_frames` sobre [0,30): `GapError` → sin error y con `gaps=[]`, incluso con `on_gap="allow"`. |
| M6 | `candles.py:103` | grilla `% 1000` | VALE LA PENA | `ts = grilla + 1000`: `CandleInvalid` → `IntegrityError` en el insert. |
| M7 | `candles.py:105` | `ts <= _MAX` | VALE LA PENA | `ts = 4102444800000`: `CandleInvalid` → `IntegrityError`. |
| M8 | `candles.py:105` | `_MIN < ts` | VALE LA PENA | `ts = 1500000000000` (válido): se inserta → `CandleInvalid`. Rechaza un valor válido. |
| S2 | `schema.py:38` | CHECK `<=` | VALE LA PENA | INSERT SQL directo con `ts = 4102444800000`: `IntegrityError` → se inserta. |
| S2b | `schema.py:37` | CHECK `>` | VALE LA PENA | INSERT SQL directo con `ts = 1500000000000`: se inserta → `IntegrityError`. |
| M11 | `candles.py:121` | `> volume + 1` | VALE LA PENA | `taker = volume + 1`: `CandleInvalid` → `IntegrityError`. |
| M5 | `candles.py:101` | `isinstance` | VALE LA PENA | `trades=True`: `CandleInvalid` → se inserta. |
| S18 | `schema.py:82` | `rate` nullable | VALE LA PENA | `rate=None`: `IntegrityError` → se inserta, y después `read_funding` falla con `TypeError`. |
| S20 | `schema.py:153` | sin `conn.close()` | VALE LA PENA | Después de `SchemaOutdated`: `os.remove` funciona → `PermissionError` en Windows. |
| N1 | `manifest.py:43` | `4 <= len` | VALE LA PENA | `symbol="ABCD"`: `ValidationError` → se acepta. |
| T8 | `timeframes.py:42` | `"12H"` | VALE LA PENA | `resample(…, "12h")`: 2 velas → `ValueError`. Falla ruidoso, pero recién en runtime. |
| F7 | `funding.py:187` | `start < end_ms` | VALE LA PENA | `fetch_funding_history(T1, T1)`: `[T1]` → `[]`. |
| F18 | `funding.py:343` | `start >= now_ms` | VALE LA PENA | `sync_funding(since=now=T0)` con un evento en T0: inserta 1 → 0. |
| D14 | `download.py:459` | `candles[0].ts_ms` | VALE LA PENA | `ingest_log` con 2 velas: `last_ts_ms` 1700000100000 → 1700000040000. |
| M37 | `resample.py:67` | solo chequeo monotónico | VALE LA PENA | Minuto duplicado, 5m: `ValueError` → `volume=6.0` y `n_base=6`. |
| M32 | `gaps.py:208` | suma solo los huecos sin explicar | VALE LA PENA | La fila de la serie dice 1423 velas faltantes → 1420. |

---

## Bloqueantes: qué pasa y qué test falta

### T2 y T2b: `Timeframe.ms` desincronizado de `pandas_freq`
- **Error real:** un typo en el catálogo deja la duración en milisegundos distinta de la frecuencia de pandas.
- **Mecanismo:** es distinto en cada dirección.
  - `ms` menor que la frecuencia (T2b): `_align_to_base` adelanta la disponibilidad y se leen 10 minutos al futuro. Además `resample` entrega el bucket abierto.
  - `ms` mayor que la frecuencia (T2): la alineación se atrasa, que es conservador. Pero `resample` decide con la `ms` equivocada cuál es el bucket abierto de la cola, y entrega un bucket en formación.
- **Por qué no lo ve nadie:** `test_order_is_by_granularity` solo mira el orden, y el guard de truncamiento no lo detecta.
- **Test que falta:** un test parametrizado sobre todo el catálogo que afirme dos cosas:
  - para cada timeframe con `resample_ok`, `pd.Timedelta(to_offset(pandas_freq)) == ms`;
  - para cada timeframe con `ms`, que `ms` coincida con la duración deducida del `name`.

  El mismo test atrapa T8.

### M36: `_check_base` sin chequeo de grilla de 1m (subida de VALE LA PENA a BLOQUEANTE)
- **Error real:** una base corrida 30 s mete en la vela de 5m etiquetada 00:05, que cierra a las 00:10, la vela de 1m de las 00:09:30, que cierra a las 00:10:30. Es look-ahead.
- **Alcance:** el CHECK del store impide esto por el camino de `read_candles`. Pero `resample` y `FrameCache` son API pública y aceptan cualquier OHLCV.
- **Test que falta:** con la base corrida 30 s, afirmar `ValueError` que mencione "grilla" en `resample` (incluido `tf="1m"`) y en `FrameCache`.

### D20: el close de las klines puede pasar por `float`
- **Error real:** alguien "simplifica" el parseo a `float`. La pérdida es silenciosa.
- **Precisión:** la pérdida aparece con 10 o más dígitos enteros y 8 decimales. Con 8 o 9 dígitos enteros el valor vuelve exacto. En 200.000 casos aleatorios, 47.098 perdieron precisión y ninguno lanzó error.
- **Exposición hoy:** nula para los close de Binance, porque ningún precio supera 1e9. Se mantiene BLOQUEANTE por la invariante 2.
- **Test que falta:** `parse_klines` con `12345678901.12345678` en todos los campos de OHLCV y en el quote volume, afirmando el entero escalado exacto de cada campo. Lo mismo para el precio y la cantidad de `parse_agg_trades`.

### F11: `read_funding` deja de ser semiabierto
- **Error real:** dos lecturas contiguas cobran dos veces el funding del borde. Es un dato de dinero contado dos veces.
- **Test que falta:** eventos en T0, T0+8h y T0+16h. Afirmar que `[T0, T0+8h)` devuelve solo el de T0, y que la unión de ventanas contiguas contiene cada evento exactamente una vez.

### M34: `load_frames` no le pasa el rango a `find_gaps`
- **Error real:** si el store empieza tarde o termina antes de lo pedido, se devuelve un frame más corto sin error, aunque `on_gap="raise"` sea el valor por defecto. Con `on_gap="allow"` tampoco queda registrado en `cache.gaps`.
- **Test que falta:** pedir un rango más ancho que el store, por la cabeza y por la cola. Afirmar `GapError` con el `start_ms` exacto de cada hueco, y con `allow`, los mismos huecos en `cache.gaps`.

---

## Vale la pena: qué pasa y qué test falta

- **M6, M7 y M11: la validación en Python se relaja y el CHECK del DDL la ataja.**
  - **Efecto:** mayor que "otro tipo de error". Un dump malo pasa de `DumpFormatError` a `sqlite3.IntegrityError`, que no está en `_SERIES_ERRORS` (`download.py:570`). Resultado: `sync_universe` **aborta el universo entero** en vez de anotar la falla de esa serie y seguir con las demás.
  - **Tests que faltan:** `ts = _T0 + 1000` y `_T0 + 30_000` deben lanzar `CandleInvalid`. `taker = volume + 1` debe lanzar `CandleInvalid`, y `taker = volume` debe ser válido. Además, `parse_klines` con una fila así debe lanzar `DumpFormatError`.
- **M7, M8, S2 y S2b: límites del rango de `ts_ms`.**
  - M8 va en la dirección contraria: no acepta un valor malo, rechaza uno válido.
  - S2 y S2b solo se alcanzan por SQL directo.
  - Para que el valor límite entre al store tienen que sobrevivir juntas M7 y S2. Hoy sobreviven las dos.
  - **Test que falta:** aceptar `_MIN` y rechazar `_MIN - 60_000`, aceptar `_MAX - 60_000` y rechazar `_MAX`. Probarlo en `validate_candle` y como INSERT directo contra el CHECK.
- **M5:** un `bool` pasa como entero, y `True` se guardaría como 1e-8. Test que falta: `trades=True` debe lanzar `CandleInvalid` con "no es int".
- **S18: `funding.rate` sin NOT NULL.** La fila entra y el error aparece recién al leer, como `TypeError`. Test que falta: un INSERT con `rate` NULL debe lanzar `IntegrityError`. Lo mismo para `close` en `external_daily`.
- **S20: la conexión queda abierta después de `SchemaOutdated`.**
  - **Efecto:** en Windows el `.db` queda bloqueado.
  - **Condición:** solo se reproduce mientras la excepción sigue referenciada; si no, CPython cierra la conexión por refcount.
  - **Test que falta:** hacer `path.unlink()` dentro del alcance de `pytest.raises`, mientras `excinfo` sigue vivo.
- **N1:** el YAML acepta símbolos que el DDL rechaza (`BETWEEN 5 AND 20`). Test que falta: largo 4 se rechaza, 5 y 20 se aceptan, 21 se rechaza.
- **T8:** con pandas 3.0.2, `"12H"` lanza `ValueError`. Lo cubre el test de consistencia de T2 y T2b.
- **F7:** el caso es más estrecho de lo que se creía. El evento se pierde solo cuando la llamada tiene `start_ms == end_ms`; por paginación no puede pasar, porque los eventos están a una hora o más. Test que falta: `fetch_funding_history(sym, t, t)` con un evento en `t` devuelve ese evento y llama al fetcher una vez.
- **F18:** en producción es transitorio, porque el próximo sync recupera el evento, y que caiga un evento exactamente en `now_ms` es muy improbable. Test que falta: `sync_funding` con `since_ms == now_ms` y un evento en `now_ms` debe dar `inserted == 1`.
- **D14:** solo afecta la auditoría, porque hoy ningún código lee `last_ts_ms`. Test que falta: después de `sync_symbol` con N > 1 velas, afirmar `rows`, `first_ts_ms` y `last_ts_ms`.
- **M37:** `is_monotonic_increasing` no es estricto, así que un duplicado suma el volumen dos veces. Solo se alcanza desde frames que no salen del store, porque la PK impide duplicados. Test que falta: un índice repetido debe lanzar `ValueError` con "duplicados", en `resample` y en `FrameCache`.
- **M32:** la tabla del reporte de huecos subestima las velas faltantes. Test que falta: un hueco explicado de 10 velas y uno sin explicar de 3; la fila de la serie dice 2 huecos y 13 velas faltantes.

## Equivalentes (primera pasada, sin cambios)

- **M15** (`candles.py:176`): el guard de `in_transaction` y el commit o rollback de cada lote garantizan que nunca hay una transacción abierta en ese `BEGIN`.
- **T7** (`timeframes.py:39`): `"240min"` es el mismo offset que `"4h"`.
- **M40** (`rule_classes.py:81`): sin el `raise KeyError` igual falla fuerte, con `AttributeError`.

---

## Correcciones a `REPORTE_MUTACION_FASE1.md`

1. **Conteo.** La corrida B informó "6 sobrevivientes y 32/38", pero su propia tabla tiene 38 filas y solo 5 sobrevivientes: D14, D20, F7, F11 y F18. No falta ninguna mutación: el error fue de suma. Los totales correctos son **121/146 atrapadas y 22 sobrevivientes**, no 120 y 23.
2. **M36 sube a BLOQUEANTE**, porque hay look-ahead demostrado.
3. **T2** se explicaba con el mecanismo de T2b. En realidad el look-ahead de T2 viene solo de `resample`.
4. **D20**: no alcanza con "16 o 17 dígitos significativos". Hacen falta 10 o más dígitos enteros con 8 decimales.
5. **F11** se etiquetaba como "invariante 3". Es doble conteo de un dato de dinero; la gravedad no cambia.
6. **M6, M7 y M11**: el efecto real es que se aborta `sync_universe` completo, no solo "otra clase de excepción".
7. **F7 y F18** estaban razonadas y no ejecutadas. Ahora las dos están demostradas y el alcance de F7 quedó acotado.

## Notas para el protocolo del agente

Todavía no se aplicaron a `.claude/agents/mutation-tester.md`.

- El `python` del sistema no tiene `hypothesis`, `pydantic` ni `yaml`. Hay que usar `.venv\Scripts\python.exe`.
- `addopts = "-q"` más `-q` en la línea de comando da `-qq`, que oculta el resumen de pytest. Hay que decidir por el código de salida.
- Las corridas en paralelo comparten el scratchpad, y en la primera pasada una pisó un script de otra. Hay que exigir una subcarpeta propia por corrida.

**Confianza: ALTA.**
