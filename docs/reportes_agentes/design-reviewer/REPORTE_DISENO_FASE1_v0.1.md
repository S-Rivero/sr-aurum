# Revisión de diseño: rama `Fase_1-Datos` contra `main`

- **Agente:** `design-reviewer`
- **Fecha:** 2026-09-27
- **Punta de la rama revisada:** `4b1f865` (data: CLI)

## Alcance revisado

**Commits** (`main..Fase_1-Datos`, 18): `642c2c0` (diseño) → `564aa4b`, `c6dbdb1`, `7e084ee`, `6523f88`, `42ee468`, `60bac14`, `3f4e8b8`, `ba4ec30`, `a217274`, `4218e28`, `1a32a8a`, `bcf1c64`, `10d62f2`, `75452c3`, `cbcca9f`, `57ec11a`, `4b1f865` (CLI). Es el paso 10 del plan de construcción, que es justo el punto donde el diseño pide este gate.

**Archivos leídos enteros:**
- `src/sr_aurum/data/`: `__init__.py`, `timeframes.py`, `schema.py`, `candles.py`, `gaps.py`, `resample.py`, `download.py`, `funding.py`, `external.py`, `manifest.py`, `cli.py`.
- Diff fuera del paquete: `src/sr_aurum/rules/rule_classes.py` (`_align_to_base`), `src/sr_aurum/pipeline/warmup.py`, `.gitignore`, `CLAUDE.md`, `tests/conftest.py`.
- Tests de alineación en `tests/test_rules_tree.py:56-146` y el guard `tests/test_data_resample.py:345-399`.
- `docs/fases/FASE_1_DISENO.md`: D12, sección 3, la tabla "Código existente que se toca", la sección 8 punto 4 y el plan de pasos.

No leí entero el resto de `tests/test_data_*.py`, ni `.claude/agents/mutation-tester.md`, ni los reportes de mutación.

**Tests:** corrí la suite completa de la rama tal como está (`.venv`) y dio **verde**. **No corrí nada sobre los cambios que propongo**: son razonados, no probados.

## Veredicto

**No hay REDISEÑO. No hay BLOQUEANTES.** Se puede seguir hacia el paso 11.

- Ninguna lógica de decisión está duplicada entre backtest y live. El cambio a `_align_to_base` va en la dirección contraria: **elimina** una divergencia real entre los dos, y la protege un property test.
- No hay dispatch por strings con fallback silencioso. Los `.get()` que aparecen (`_BOOL.get`, `TIMEFRAMES.get`, `obj.get(...)` en funding) tienen su chequeo explícito de `None` al lado y fallan fuerte.
- Lo que encontré es duplicación de constantes y de un algoritmo de inserción, un parámetro que desactiva la invariante 1, y una responsabilidad que el diseño le pasa a "quien llame en Fase 4". Esa última es la que puede terminar en dos copias, una en backtest y otra en live.

---

## Hallazgos

### BLOQUEANTE

Ninguno.

### VALE LA PENA

#### 1. `drop_open_tail=False` es un interruptor que apaga la invariante 1
- **Dónde:** `src/sr_aurum/data/resample.py:80` (firma) y `:120` (rama).
- **Problema:** es un kwarg público que hace que `resample` entregue la vela superior en formación. El docstring dice que "nunca debe alimentar una decisión", pero nada lo impide. El único que lo usa es `tests/test_data_resample.py:148-150`; ningún módulo de `src/` lo pasa.
- **Propuesta:** sacar el parámetro, de modo que la condición de la línea 120 quede incondicional. El test puede verificar el bucket descartado armando lo esperado con `df.resample(...)` directo, o chequeando que `resample(base[:120])` agrega exactamente la fila que falta.
- **Qué elimina:** una rama (`drop_open_tail and ...`) y la única forma de pedirle al store una vela sin cerrar.
- **Costo:** 1 archivo de `src`, 1 test, 2 líneas del diseño (612 y 625).

#### 2. Alinear `start_ms` al bucket más grueso queda "para quien llame" en Fase 4
- **Dónde:** `src/sr_aurum/data/resample.py:176-178` (docstring de `load_frames`) y `docs/fases/FASE_1_DISENO.md:655-659` ("el cargador del `TradingLoop` tiene que alinear `start_ms` hacia abajo…").
- **Problema:** hoy no hay duplicación, pero el diseño la deja armada. En Fase 4 hay dos cargadores: el backtest pasa por `load_frames` y el live por la ventana del websocket. Si cada uno alinea el inicio a su manera, el warmup del live y el del backtest pueden diferir en una vela superior, y el guard de truncamiento no lo ve porque trabaja sobre un único `_LIVE_BASE`.
- **Propuesta:** una función pura en `timeframes.py`, `floor_to_bucket(ms: int, timeframes: Iterable[str]) -> int`, que redondee hacia abajo según el `timeframe_ms` más grueso. `load_frames` la aplica internamente a `start_ms`, y el cargador de live la importa. Hay que decidir si `find_gaps` revisa el rango original o el alineado; propongo el alineado, porque es lo que se lee.
- **Qué elimina:** la futura segunda copia de esa regla, en el lugar exacto donde backtest y live se separan.
- **Costo:** `timeframes.py` y `resample.py`, más un test nuevo. Los tests de `load_frames` que arrancan en medio de un bucket cambian lo esperado.

#### 3. `_align_to_base` reimplementa `timeframe_ms`
- **Dónde:** `src/sr_aurum/rules/rule_classes.py:80-87`. El mismo patrón aparece en `src/sr_aurum/data/resample.py:92-94`.
- **Problema:** `TIMEFRAMES.get` más `KeyError` propio más `if tf.ms is None: ValueError` es exactamente lo que ya hace `timeframes.timeframe_ms` (`timeframes.py:61-74`), con otros mensajes. Así hay tres chequeos de "timeframe desconocido" con tres textos distintos.
- **Propuesta:**
  - En `_align_to_base`: `available_at = series.index + pd.Timedelta(milliseconds=timeframe_ms(timeframe))`.
  - En `resample`: reemplazar las líneas 92-94 por un `TIMEFRAMES[tf]` envuelto en el mismo mensaje. Otra opción es exponer `get_timeframe(name) -> Timeframe` en `timeframes.py` y que `timeframe_ms` lo use; eso reemplaza tres copias por una.
- **Qué elimina:** dos ramas en `rule_classes.py` y una en `resample.py`, más dos mensajes de error paralelos.
- **Costo:** 2 o 3 archivos de `src`. Hay que ajustar `test_alignment_rejects_month_timeframe`, que hace match sobre `"duracion es variable"`, al mensaje de `timeframe_ms` (`"no tiene duracion fija"`). Además hay que buscar si algún test de resample hace match sobre `"Timeframe desconocido"`.

#### 4. Constantes de tiempo repetidas: dos nombres para "1m" y cuatro copias de fecha→ms
- **Dónde:**
  - Timeframe base: `candles.py:27` (`BASE_TIMEFRAME = "1m"`) y `timeframes.py:58` (`BASE_TF = "1m"`).
  - Paso de 1 minuto: `candles.py:28` y `gaps.py:28` (`_STEP_MS = 60_000` literal), y `resample.py:37` (`timeframe_ms(BASE_TF)`).
  - Día → ms: `gaps.py:162` (`_day_ms`), `funding.py:377` (`_day_ms`, idéntica), `external.py:70-76` y `:194` (inline con `_EPOCH`/`_DAY_MS`).
  - Formato de ms: `gaps.py:158` (`_fmt`) y `cli.py:45` (`_fmt_ms`), mismo formato.
- **Problema:** es el mismo síntoma que D12 vino a resolver con los timeframes, repetido dentro del paquete nuevo.
- **Propuesta:**
  - `candles.py` importa `BASE_TF` y define `_STEP_MS = timeframe_ms(BASE_TF)`. Se borra `BASE_TIMEFRAME`, y `gaps.py` importa `_STEP_MS` de `candles`.
  - `day_ms(d: date) -> int` y `fmt_ms(ms) -> str` en `timeframes.py`, usados por `gaps`, `funding`, `external` y `cli`.
- **Qué elimina:** 1 constante con nombre duplicado, 2 literales `60_000`, 3 copias de fecha→ms y 1 copia del formateador.
- **Costo:** 6 archivos de `src`. Todo lo tocado es privado; no espero cambios en los tests salvo que alguno importe `BASE_TIMEFRAME`.

#### 5. El algoritmo de "insertar sin pisar y verificar conflicto" está escrito tres veces
- **Dónde:**
  - `candles.py:137-145` y `:174-186`
  - `funding.py:236-255`
  - `external.py:262-294`
- **Problema:** las tres copias hacen lo mismo: `BEGIN`, `executemany ... ON CONFLICT DO NOTHING`, delta de `total_changes`, releer el rango `[min, max+1)`, comparar tuplas y lanzar su excepción de conflicto. Es la lógica que garantiza "nunca se pisa". Si una copia cambia (un `REPLACE`, un rango mal cerrado), las otras dos no se enteran.
- **Propuesta:** una sola función, sin clases ni callbacks: `_insert_or_find_conflict(conn, insert_sql, select_sql, scope: tuple, rows: Sequence[tuple]) -> tuple[int, str | None]`. Corre **dentro** de la transacción de quien llama y devuelve `(n_new, descripcion_del_primer_conflicto)`. Cada módulo conserva su `BEGIN/commit/rollback`, su excepción y, en external, el upsert de `external_meta` dentro de la misma transacción. Puede vivir en `candles.py` o en `schema.py`; no hace falta un módulo nuevo.
- **Qué elimina:** dos de las tres copias de la comparación contra lo almacenado.
- **Costo:** 3 archivos de `src`. Los tests de conflicto de cada módulo prueban comportamiento, así que no deberían cambiar. Conviene volver a pasar el `mutation-tester` sobre la función nueva, porque hoy los mutantes se matan tres veces y después se van a matar una sola.

#### 6. `gap_report` calcula y además arma markdown
- **Dónde:** `src/sr_aurum/data/gaps.py:166-247`.
- **Problema:** en una sola función consulta la base (`series_bounds`, `gaps_for_series`), clasifica y formatea tablas. Los 6 tests (`test_data_gaps.py:194-248`) verifican el cálculo buscando substrings en el markdown. Tampoco hay forma de que el CLI o un gate posterior pregunten "¿hay huecos sin explicar?" sin parsear texto.
- **Propuesta:** separar en `summarize_gaps(conn, universe, known, *, today) -> list[SeriesGaps]` (un dataclass con `entry`, `first_ms`, `end_ms`, `explained` y `unexplained`) y `render_gap_report(list[SeriesGaps]) -> str`, que sea pura. Qué código de salida corresponde a huecos sin explicar es una decisión que no tomo; la separación deja la puerta abierta sin decidirla.
- **Qué elimina:** el acoplamiento cálculo/presentación, y que los tests de cálculo dependan del formato.
- **Costo:** `gaps.py` y `cli.py` (2 llamadas). Los tests de `gap_report` pasan a verificar estructura, más uno solo de render.

#### 7. `Timeframe.resample_ok` junto a frecuencias de pandas que el propio comentario da por incorrectas
- **Dónde:** `src/sr_aurum/data/timeframes.py:22-25` y `:47-53`, y `src/sr_aurum/data/resample.py:95` y `:109` (`origin="epoch"` fijo).
- **Problema:** `"W-MON"` está documentado como marcador que "no se usa" y que sería incorrecto. Lo único que lo mantiene fuera del camino es un booleano aparte. Quien ponga `resample_ok=True` para 1w activa una frecuencia mala, y encima con `origin="epoch"`, que para semanas tampoco sirve.
- **Propuesta:** `pandas_freq: str | None`, con `None` para 3d, 1w y 1M, y borrar `resample_ok`. `resample` rechaza cuando `spec.pandas_freq is None`. Habilitar un timeframe pasa a exigir escribir la frecuencia verificada (y, para 1w, el origin).
- **Qué elimina:** un campo redundante, dos valores de frecuencia que nadie verificó, y la posibilidad de habilitar algo mal con un solo booleano.
- **Costo:** `timeframes.py` y `resample.py`, y `tests/test_data_timeframes.py` si verifica `resample_ok`.

#### 8. `plan_dumps(interval=...)` barre un eje que el resto del pipeline no soporta
- **Dónde:** `src/sr_aurum/data/download.py:169` (parámetro) y `:139` (`DumpRef` acepta cualquier intervalo del catálogo).
- **Problema:** `parse_klines` rechaza todo lo que no sea 1m (`:340-343`), el esquema tiene `CHECK (timeframe = '1m')` y `ingest_log.dataset` se arma como `klines-{interval}`. Pedir `interval="1h"` baja los zips y recién falla al parsear. Ningún código de `src/` pasa otro valor.
- **Propuesta:** sacar el parámetro de `plan_dumps` y validar en `DumpRef.__post_init__` que klines usa `interval == BASE_TF`.
- **Qué elimina:** un parámetro muerto y el camino que descarga archivos que no se pueden ingerir.
- **Costo:** `download.py`, más revisar `tests/test_data_download.py:107-120` (los casos de URL con otro intervalo, si los hay).

#### 9. La validación de `--symbols` está dos veces
- **Dónde:** `src/sr_aurum/data/cli.py:102-105` y `src/sr_aurum/data/funding.py:395-400`.
- **Problema:** las dos copias filtran por `FUNDING_VENUE` y verifican el subconjunto. El CLI la repite para poder salir con código 2 vía `parser.error`.
- **Propuesta:** `select_perps(universe, symbols) -> list[UniverseEntry]` en `funding.py`, que lanza `ValueError`. El CLI la llama antes de abrir la base (y traduce el error a `parser.error`) y le pasa la lista a `sync_funding_universe`, que deja de recibir `symbols`.
- **Qué elimina:** una copia de la regla "qué símbolos pagan funding" sobre el eje venue.
- **Costo:** 2 archivos de `src` y los tests de `sync_funding_universe` con `symbols=`.

#### 10. `SyncFailure` y `ExternalFailure` son la misma clase, y `_print_failures` las desarma por posición
- **Dónde:** `src/sr_aurum/data/download.py:553-558`, `src/sr_aurum/data/external.py:340-345` y `src/sr_aurum/data/cli.py:49-55` (`map(astuple, failures)` sobre un `Sequence` sin tipo).
- **Propuesta:** un único `SeriesFailure(where, symbol, error_type, message)` en `download.py`, usado por los tres `sync_*`.
- **Qué elimina:** una clase y el acoplamiento implícito al orden de los campos.
- **Costo:** 3 archivos de `src`, más los tests que lean `.venue` o `.source` de una falla.

#### 11. Funciones sin ningún llamador en `src/`
- **Dónde:** `candles.py:228` (`count_candles`), `candles.py:236` (`delete_series`) y `resample.py:150` (`FrameCache.base_range`). Solo las usan tests; las tres están en el contrato del diseño.
- **Propuesta:**
  - `delete_series` es destructiva y no tiene subcomando: sacarla hasta que exista el caso.
  - `count_candles` puede ir a un helper de tests.
  - `base_range` se puede dejar hasta Fase 4 si el hallazgo 2 la termina usando; si no, sacarla.
- **Costo:** 2 archivos de `src`, más mover el helper a `tests/test_data_candles.py`. Prioridad baja.

---

## NO TOCAR

- **La semántica nueva de `_align_to_base`** (`rule_classes.py:62-90`). Verifiqué que no hay look-ahead:
  - La vela superior etiquetada `L` pasa a estar disponible en `L + dur`, y `reindex(ffill)` solo la proyecta sobre bases con `t >= L + dur`.
  - La decisión de la base `t` se toma a su cierre (`t + dur_base`), así que la vela superior usada siempre está cerrada.
  - Es conservadora en exactamente una vela base: la base que cierra en el mismo instante que la superior no la ve. Pasaba lo mismo con `shift(1)`, y `test_alignment_equals_previous_semantics_without_gaps` fija esa equivalencia. Cambiarlo movería los números del backtest sin necesidad.
  - La razón del cambio es buena: con `drop_open_tail`, `shift(1)` hacía que el live viera una vela superior más atrasado que el backtest. Lo cubren `test_evaluate_tree_on_truncated_frames_matches_full`, que es de hypothesis y además tiene `test_live_guard_is_not_vacuous`.
  - Lo único a limpiar es la búsqueda duplicada del hallazgo 3; la semántica queda como está.
- **La dirección de dependencias rules/pipeline → `data.timeframes`.** Es la D12 aprobada. Verifiqué con grep que ningún módulo de `data/` importa `rules`, `pipeline` ni `config`, así que no hay ciclo. Hay un efecto lateral: importar `sr_aurum.rules` ejecuta `data/__init__.py`, que a su vez carga `candles`, `resample`, `schema` y `persistence`. Hoy no molesta (pandas ya está cargado). Si algún día molesta, se mueve `timeframes.py` a `sr_aurum/timeframes.py`: es mover un archivo, no agregar una capa. No vale la pena ahora.
- **`pipeline/warmup.py`.** Ahora hay una sola fuente de verdad (`TIMEFRAME_ORDER`) y ya no queda un catálogo paralelo. Es exactamente lo que había que hacer.
- **`VENUE_PATH` en `download.py:58`.** Es un catálogo, se indexa después de validar la clave y no tiene default.
- **Las ramas `dataset == "klines"` / `"aggTrades"` de `DumpRef`** (`download.py:138-158`). Son cuatro `if` sobre un `Literal` cerrado que se valida en `__post_init__`, todos dentro de la misma clase. Pasarlos a subclases los movería de lugar sin eliminarlos: cada subclase necesita su `filename`, su `url` y su clave. `aggTrades` no es código muerto, lo usa el paso 16 (`paxg.py`).
- **`if meta.source == "fred"` en `sync_external`** (`external.py:379`). Es una sola rama, en un solo lugar, sobre un `Literal` que validan tanto pydantic como el `CHECK` del esquema. Un catálogo de fuentes agregaría una capa sin eliminar nada.
- **`Fetcher` como `Callable`.** No hay jerarquía de clientes HTTP: se inyecta una función y listo.
- **La tabla de handlers del CLI** (`set_defaults(handler=...)`), aunque tenga parámetros sin usar (`parser`, `http`). La firma uniforme es justamente lo que elimina el `if/elif` sobre el subcomando.
- **`validate_candle` y las constantes `_MIN_TS_MS`/`_MAX_TS_MS` que repiten el `CHECK` del DDL.** El DDL de una migración tiene que ser texto congelado: interpolar constantes de Python adentro haría que cambiar una constante reescriba la historia de las migraciones. La duplicación está declarada y está bien.
- **La validación doble por vela en la ingesta** (`parse_klines`, `download.py:357`, y otra vez `insert_candles`, `candles.py:172-173`). Cuesta algo de CPU una sola vez por archivo, porque `ingest_log` evita reprocesar. A cambio, el error de `parse_klines` dice archivo y fila. No es camino de decisión.
- **`Venue` redeclarado en `manifest.py:23`.** Es la restricción dura 2 y está documentada.
- **El loop de Python en `interval_changes`** (`funding.py:326-331`). Son unos 7.000 eventos por símbolo y está fuera del camino por vela. Vectorizarlo sería optimizar por deporte.
- **Las dos salidas, `read_candles` (float) e `iter_candles` (enteros).** Es la invariante 2 aplicada en el borde, así que no son una duplicación.
- **Los tres `sync_*` con el mismo esqueleto try/except.** Los cuerpos son distintos, y un helper genérico de "iterar y juntar fallas" sería indirección pura.
- **`FrameCache` como objeto que se pasa por parámetro**, sin estado global, construido desde un DataFrame y no desde una conexión. Es lo que permite que en Fase 4 el live arme el mismo `FrameCache` desde el websocket: el paquete no ata el `TradingLoop` a SQLite.
- **`market.db` y `external.db` separadas (D3)**, y funding guardado con timestamps reales.

---

**Arquitectura:** sin objeciones. Lo único que le pediría al diseño de Fase 4 es que el `TradingLoop` tenga un solo punto donde se arma la ventana de velas, compartido por los dos relojes (ver hallazgo 2).

**Confianza: ALTA.** Leí todo `src/sr_aurum/data/` y todo el diff fuera del paquete. La suite de la rama pasa, pero no probé ninguno de los cambios propuestos.
