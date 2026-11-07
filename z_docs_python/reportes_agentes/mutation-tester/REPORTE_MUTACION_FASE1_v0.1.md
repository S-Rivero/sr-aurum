# Reporte de mutation testing — Fase 1 (Datos)

- **Alcance:** commits `642c2c0..1a32a8a`, rama `Fase_1-Datos`.
- **Corridas:** tres en paralelo del agente `mutation-tester`, cada una en su propio worktree desechable.
- **Resultado global:** **120 de 146** mutaciones atrapadas. **23** sobrevivieron y **3** son equivalentes.
- **Árbol del usuario:** intacto. `git status` quedó vacío, solo existe el worktree principal y no hay commits nuevos.

| Corrida | Módulos | Atrapadas | Sobrevivieron | Equivalentes |
|---|---|---|---|---|
| A | candles, schema, manifest, timeframes | 53 / 68 | 13 | 2 |
| B | download, funding | 32 / 38 (+ control) | 6 | 0 |
| C | gaps, resample, `_align_to_base`, warmup | 35 / 40 | 4 | 1 |

En ninguna corrida se activó el umbral de **REDISEÑO DE TESTS**, que pide que sobreviva más de la mitad de las mutaciones de un módulo.

Las 16 mutaciones de look-ahead que se aplicaron directamente al resampleo y a la alineación MTF las atrapó algún test: `label` y `closed`, el descarte del bucket abierto y del parcial inicial, `origin`, `ffill` y `bfill`, y el desplazamiento por `tf.ms`. **Sí hay** un agujero de look-ahead en el catálogo de timeframes (T2 y T2b, abajo).

---

## BLOQUEANTES (5)

### 1. T2 y T2b: `Timeframe.ms` puede desincronizarse de `pandas_freq` (`timeframes.py:33` y `:35`). Look-ahead
- **Mutación:** 15m con `ms = 5 min` (o 3m con `ms = 5 min`), dejando `pandas_freq` sin cambios. La suite queda verde.
- **Impacto:** `_align_to_base` calcula cuándo está disponible una vela como `label + tf.ms`. Con esta mutación, una vela de 15m se considera cerrada a los 5 minutos, así que las decisiones leen 10 minutos al futuro. `resample` también usa `ms` para descartar los buckets abiertos. El guard de truncamiento no lo detecta.
- **Test que falta:** un test parametrizado sobre todo el catálogo. Afirma que `pd.Timedelta(to_offset(pandas_freq)) == ms` para cada timeframe con `ms`, y que `ms` coincide con la duración que se deduce del `name`. Así también se atrapa T8.

### 2. M34: `load_frames` no le pasa el rango a `find_gaps` (`resample.py:184`)
- **Impacto:** si el store empieza tarde o termina antes del rango pedido, se devuelve un frame más corto sin ningún error, aunque `on_gap="raise"` sea el valor por defecto. Es un hueco que se traga en silencio.
- **Test que falta:** guardar 120 velas y pedir un rango que empiece 60 minutos antes, y otro que termine 60 minutos después. Afirmar que se lanza `GapError` con el `start_ms` exacto del hueco de cabeza y del de cola. Con `on_gap="allow"`, afirmar que esos huecos aparecen en `cache.gaps`.

### 3. D20: el close de las klines puede pasar por `float` (`download.py:350`). Invariante 2
- **Impacto:** los fixtures tienen pocos dígitos significativos, así que parsear por `float` da el mismo resultado. Con 16 o 17 dígitos se pierde precisión en silencio.
- **Test que falta:** `parse_klines` sobre valores como `12345678901.12345678` en todos los campos de OHLCV y en el quote volume. Afirmar el entero escalado exacto, campo por campo. Lo mismo para el precio y la cantidad de `parse_agg_trades`.

### 4. F11: `read_funding` deja de ser un rango semiabierto (`funding.py:215`). Invariante 3
- **Impacto:** al leer dos ventanas contiguas, el evento del borde se cobra dos veces y la contabilidad no cierra.
- **Test que falta:** eventos en T0, T0+8h y T0+16h. Afirmar que `[T0, T0+8h)` devuelve solo el de T0, y que la unión de las dos ventanas contiene cada evento exactamente una vez.

---

## VALE LA PENA (18)

| # | Dónde | Qué pasa | Test que falta |
|---|---|---|---|
| F7 | `funding.py:187` `start <= end_ms` pasa a `<` | Se pierde el evento que cae justo en `end_ms`, porque `endTime` es inclusivo. | `fetch_funding_history(sym, t, t)` con un evento en `t`: devuelve ese evento y el fetcher se llama una vez. |
| F18 | `funding.py:343` `start > now_ms` pasa a `>=` | Es el mismo borde, del lado de `sync_funding`. | `since_ms == now_ms`, con un evento en `now_ms`: `inserted == 1`. |
| D14 | `download.py:459` `last_ts_ms` | El log de ingesta puede guardar límites equivocados. | Después de `sync_symbol` con N>1 velas, afirmar `rows`, `first_ts_ms` y `last_ts_ms`. |
| M36 | `resample.py:70` chequeo de grilla 1m | `resample` y `FrameCache` aceptan timestamps fuera de la grilla. | Un timestamp corrido 30 s: se lanza `ValueError` con "grilla". |
| M37 | `resample.py:67` duplicados | `is_monotonic_increasing` no es estricto, así que el volumen se cuenta dos veces. | Un índice repetido: se lanza `ValueError` con "duplicados". |
| M32 | `gaps.py:208` | La tabla del reporte cuenta solo las velas faltantes sin explicar. | Un hueco explicado de 10 velas y uno sin explicar de 3: la tabla dice 2 huecos y 13 velas faltantes. |
| T8 | `timeframes.py:42` `"12h"` pasa a `"12H"` | Es un typo en la frecuencia de un timeframe que ningún test resamplea. Revienta recién en runtime. | El mismo test de consistencia del bloqueante 1, o parametrizar el test de resampleo sobre todos los timeframes resampleables. |
| M6 | `candles.py:103` grilla al segundo | Lo ataja el CHECK del DDL, pero con `IntegrityError` en vez de `CandleInvalid`. | `ts_ms = _T0 + 1000` y `_T0 + 30_000`: se lanza `CandleInvalid` con "grilla". |
| M7, M8 | `candles.py:105` límites de `ts_ms` en Python | Off-by-one en los límites del rango de fechas. El comentario promete los mismos límites que el CHECK. | Aceptar el límite inferior y rechazar un paso antes. Aceptar el último paso antes del límite superior y rechazar el límite superior. Probarlo en `validate_candle`. |
| S2, S2b | `schema.py:37-38` los mismos límites en el CHECK del DDL | El mismo off-by-one, del lado del DDL. | El mismo test, como INSERT directo contra el CHECK. |
| M11 | `candles.py:121` | Tolera `taker_buy_volume = volume + 1`. | Una unidad de más: se lanza `CandleInvalid`. Iguales: es válido. |
| M5 | `candles.py:101` `type(...) is int` | Un `bool` pasaría como precio. | `trades=True`: se lanza `CandleInvalid`. |
| S18 | `schema.py:82` `funding.rate` sin NOT NULL | La red de seguridad del DDL no está testeada, y el dato es adyacente a dinero. | INSERT con `rate` NULL: `IntegrityError`. Lo mismo para `close` en `external_daily`. |
| S20 | `schema.py:153` `conn.close()` en el `except` | Si la migración falla o el esquema está desactualizado, la conexión queda abierta. En Windows eso deja el `.db` bloqueado. | Después de `SchemaOutdated`, `path.unlink()` funciona. |
| N1 | `manifest.py:43` largo mínimo del símbolo | El YAML acepta símbolos de 4 caracteres que el DDL rechaza. | Largo 4 se rechaza, 5 y 20 se aceptan, 21 se rechaza. |

## EQUIVALENTES (3)
- **M15** (`candles.py:176`): el guard previo de `in_transaction` y el commit o rollback de cada lote garantizan que nunca hay una transacción abierta en ese punto.
- **T7** (`timeframes.py:39`): `"240min"` es el mismo offset que `"4h"`.
- **M40** (`rule_classes.py:81`): sin el `raise KeyError` igual falla fuerte, con `AttributeError`. Si se quiere fijar el contrato de la excepción, alcanza con un test que afirme `KeyError`.

---

## Notas del montaje
- El `python` del sistema (C:\Python313) no tiene `hypothesis`, `pydantic` ni `yaml`. Las tres corridas usaron `.venv\Scripts\python.exe` con `PYTHONPATH` apuntando al `src` de su worktree. Verificaron que el paquete se importara desde la copia.
- Las tres corridas tuvieron la línea de base verde y su mutación de control atrapada.
- La corrida A detectó que `addopts = "-q"` más un `-q` en la línea de comando da `-qq`, lo que oculta el resumen de pytest. Pasó a decidir por el código de salida antes de medir. **Sugerencia:** actualizar el protocolo de `.claude/agents/mutation-tester.md` para que decida por el código de salida.
- **Incidente:** las corridas en paralelo compartieron el scratchpad, y A pisó un script de B. El chequeo de árbol sucio frenó el script antes de que modificara algo, y B rehízo todas sus mutaciones desde cero. **Sugerencia:** que el protocolo exija una subcarpeta propia por corrida.
- Solo una mutación la atrapó exclusivamente un property test: M2, que parsea por `float` y es atrapada por `test_scaled_roundtrip_is_exact`.
