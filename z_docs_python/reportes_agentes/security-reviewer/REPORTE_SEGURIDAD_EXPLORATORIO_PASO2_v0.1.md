# Reporte de seguridad, research exploratorio, paso 2 (datos), v0.1

> Transcrito por el PM desde la respuesta del agente, textual.

Gate: security-reviewer. Rama `exploratorio-post_fase_1`, commit `24171ca`
(frente B de la tanda 0: `since` nuevos de SOL y XRP, tres series de control de
FRED y relleno hacia atras del funding). Corre antes del paso 3, que Santi
ejecuta en su PC contra la red (`docs/research/EXPLORATORIO_DISENO.md`, 6.1).

---

## Revisión de seguridad del commit 24171ca (paso 2 del exploratorio), rama exploratorio-post_fase_1

**No hay REDISEÑO ni hallazgos BLOQUEANTES. Santi puede correr el paso 3.** Antes conviene hacer un arreglo chico (V1).

El diseño se sostiene. Llenar el store por los bordes funciona mientras todo lo que se guarda haya caído dentro del rango pedido. Hoy eso lo cumple la API real, pero el código no lo verifica (ver V1). El chequeo que el plan pone más adelante (el runner frena si hay más de 8 h 5 min sin funding, sección 1.3) ataja el caso. Ese runner todavía no está escrito.

---

### BLOQUEANTE

Ninguno.

---

### VALE LA PENA

**V1. `fetch_funding_history` acepta eventos fuera del rango pedido, y con el relleno hacia atrás eso puede dejar un hueco permanente.**
- **Dónde:** `src/sr_aurum/data/funding.py`, líneas 191-198. La página se suma sin mirar si `start_ms <= t <= end_ms`. La consecuencia aparece en `_sync_ranges` (339-352) y `sync_funding` (381-385).
- **Qué queda expuesto:** el pedido pregunta explícitamente si una respuesta rara puede escribir fuera de rango. Puede. Lo probé con una API falsa: el tramo hacia atrás pide `[since, primero-1]` y la respuesta trae un solo evento anterior a `since`. Ese evento se inserta (`inserted=1`) y pasa a ser el nuevo `primero`. En la corrida siguiente `_sync_ranges` ya no pide tramo hacia atrás (la lista de rangos quedó vacía). Desde ahí el tramo entre `since` y el primer evento real no se vuelve a pedir nunca, porque el docstring decide a propósito que los huecos internos no se buscan. Lo mismo pasa hacia adelante con un evento posterior a `now` (eso ya ocurría antes del commit).
- **Qué tan real es:** bajo. Hace falta que `fapi.binance.com`, por TLS y sin redirecciones (`_NoRedirect`), ignore `startTime` o `endTime`. No hay forma de pisar datos: si la respuesta trae eventos ya guardados con otro contenido, salta `FundingConflict` y se hace rollback. También lo probé.
- **Arreglo, unas tres líneas:** en `fetch_funding_history`, si algún evento cae fuera de `[start_ms, end_ms]`, lanzar `FundingResponseError`. Sumar un test con un `FakeFapi` que ignore el rango. Si el rango se valida antes, un evento previo a 2017 también se rechaza ahí (ver N1).

**V2. CPIAUCSL va a chocar con sus propias revisiones en corridas futuras.**
- **Dónde:** `config/data/external.yaml`, entrada CPIAUCSL. El choque lo detecta `insert_daily` de `src/sr_aurum/data/external.py`.
- **Qué pasa:** la serie desestacionalizada se revisa todos los años, en febrero, para los últimos cinco años. Cualquier corrida de `external` después de una revisión va a terminar en `ExternalConflict` para esa serie. El comportamiento es el correcto: no pisa, y el error queda acotado a esa serie (`_SERIES_ERRORS`). La primera ingesta del paso 3 no tiene problema. Conviene dejarlo escrito para que nadie lo tome como un incidente, o decidir de antemano qué se hace (con la fecha fija de S14 quizás no haga falta volver a correrla).

---

### NO TOCAR (verificado o aceptable)

- **La red sigue siendo solo GET público e idempotente.** El diff no agrega endpoints, hosts, headers ni firmas. Se reusan `funding_rate_url` y `fred_url`. `ALLOWED_HOSTS` sigue con los tres hosts de siempre (`download.py:129`). En el commit no aparecen las palabras `apikey`, `secret`, `signature`, `X-MBX`, `/order`, `sapi` ni `withdraw`.
- **Las URLs con los rangos nuevos son correctas.** Probé `_sync_ranges` en los bordes:
  - base vacía con `since > now`: no pide nada;
  - `now < primero`: pide `[since, now]` (el `min(first-1, now)` hace bien su trabajo);
  - `since == primero` o `since > primero`: solo el tramo hacia adelante, y lo guardado antes de `since` no se borra;
  - un solo evento con `since = primero-1`: pide `[99, 99]`, que es correcto.

  Ningún test cubre `now < primero`. Si alguien saca el `min`, no se nota, aunque el único efecto sería pedir más allá de `now`. Es menor.
- **La paginación no puede quedar en loop.** Cada página llena hace avanzar `start` en forma estricta, porque el chequeo entre páginas (193-197) exige un orden creciente. La probé con una API que devuelve siempre la misma página de 1000: corta en la segunda llamada con `FundingResponseError`. Hay un caso teórico: una API hostil que avanzara 1 ms por evento podría forzar del orden de 10^7 pedidos sobre un tramo de años. Antes de eso el límite de Binance (500 pedidos cada 5 minutos por IP) devuelve 429, `urlopen_fetcher` lo convierte en `FetchError` sin reintentar (`download.py:273`), y el símbolo falla. No hay ban por amplificación.
- **Volumen real del paso 3.** BTC hacia atrás: una página vacía por corrida (decisión documentada y fijada por `test_sync_funding_empty_backfill_costs_one_call_per_run`). SOL hacia atrás: unas 1.650 entradas, 2 páginas. XRP: unas 2.200, 3 páginas. En total son menos de 20 pedidos por corrida para los 5 perpetuos.
- **Atomicidad.** Los dos tramos se juntan y van a un solo `insert_funding` con BEGIN, commit y rollback ante `BaseException`. Si el tramo hacia atrás falla, no se inserta nada (`test_sync_funding_backfill_failure_inserts_nothing`). Un evento repetido entre tramos se resuelve con `ON CONFLICT DO NOTHING` más la comparación de `insert_new_rows`: idéntico, se saltea; distinto, `FundingConflict`. Nunca hay REPLACE.
- **Respuestas inválidas.** El parseo no cambió y sigue siendo estricto. No hay `.get(...,0)` sobre `fundingRate`. Un número JSON en vez de texto se rechaza, y también un `symbol` ajeno o un orden que no crece. Ningún `except` nuevo se traga errores.
- **Logs y secretos.** Los mensajes de falla pasan por `redact_urls` en el CLI (`cli.py:66`). El mensaje de `FundingConflict` trae valores públicos. El índice de git no tiene `.db`, `.env`, claves ni `.pem`; solo `.env.example`, con campos vacíos, que además recuerda IP whitelist y retiros deshabilitados. Nada en el diff sugiere que ese control falte.
- **Las tres series de FRED.** `role: control` y `kind: yield/level` ya los aceptan el modelo (`manifest.py:159-160`) y el CHECK de `external_meta` (`schema.py:120-121`). Los símbolos pasan el regex de `ExternalSeries._symbol` antes de armar la URL `?id=`. El `"."` de DTB3 se descarta en `parse_fred_csv`.
- **`since` de SOL y XRP en `universe.yaml`.** Solo agrega dumps de Data Vision con checksum y la misma lógica de `ingest_log`. No toca código de red.
- **N1, previo a este commit.** Un `fundingTime` anterior a 2017 o posterior a 2100 viola el CHECK de `funding` (`schema.py:80-81`) y sale como `sqlite3.IntegrityError`. Ese error no está en `_SYMBOL_ERRORS` (`funding.py:409`), así que corta toda la corrida de `funding` con traceback. El rollback está bien y no queda nada a medias. Lo probé. El arreglo de V1 lo convierte en un error del símbolo.

---

### Fuera del diff, a declarar

- **Test que depende del orden del directorio.** `tests/test_data_download.py:2318` (`test_agg_trades_bad_checksum_raises_and_leaves_no_zip`) compara la salida de `iterdir()` sin ordenarla, y el orden lo decide el sistema de archivos. En esta máquina falla siempre, también corrido solo. Viene del commit e8b4dd3, no de este. Arreglo: `sorted(...)`. Sin eso, el CI puede fallar según el sistema de archivos.
- **Huecos nuevos.** No verifiqué si los tramos nuevos de SOL y XRP (2020-2022) traen huecos de spot que `known_gaps.yaml` no explica. No es de seguridad, pero `gaps` podría reportarlos en el paso 3.

---

### Qué corrí

- `git show 24171ca`.
- Los tests de funding, manifest, external y CLI: 203 pasaron.
- La suite completa con `-n auto --dist loadfile`: 1421 pasaron y 1 falló (el de arriba, ajeno al diff). No corrí la suite en serie como el CI.
- Dos scripts de prueba con una API falsa hostil (`.../scratchpad/probe2.py`), para los casos fuera de rango, conflicto, loop y CHECK.

No corrí nada contra la red real: no hay red y no corresponde.

**Confianza: ALTA**
