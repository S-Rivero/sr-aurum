# Reporte de seguridad, research exploratorio, paso 2 (datos), v0.2: V1 y N1

> Transcrito por el PM desde la respuesta del agente, textual.

Gate: security-reviewer, pasada acotada. Rama `exploratorio-post_fase_1`,
commit `7577e50` (frente B2 de la tanda 1). Responde a V1 y N1 de la v0.1.

---

## Revisión de seguridad del commit 7577e50 (respuesta a V1 y N1), rama exploratorio-post_fase_1

**No encontré nada que pida REDISEÑO ni nada bloqueante. V1 queda cerrado y N1 también, en el uso real. Santi puede correr el paso 3.**

Lo verifiqué en el código, no en el mensaje del commit. El commit toca solo dos archivos: `src/sr_aurum/data/funding.py` y `tests/test_data_funding.py`.

---

### BLOQUEANTE

Ninguno.

---

### VALE LA PENA

**V1-a. El chequeo de rango deja inalcanzable un `FundingConflict` real desde `sync_funding`. Es correcto, pero conviene dejarlo escrito.**
- **Dónde:** `src/sr_aurum/data/funding.py`, `sync_funding` (líneas 393-396) y `_sync_ranges` (líneas 350-352).
- **Por qué pasa:**
  - El tramo hacia atrás es `[since, min(primero-1, now)]` y el tramo hacia adelante es `[ultimo+1, now]`.
  - Ninguno de los dos se superpone con `[primero, ultimo]` ni con el otro.
  - Con el chequeo nuevo, todo evento traído cae dentro de su tramo y en orden estrictamente creciente.
  - Por lo tanto ningún evento puede chocar con uno ya guardado. El conflicto solo se puede producir llamando a `insert_funding` directamente, y eso ya lo cubren los tests de las líneas 266 y 281.
- **Por qué el test cambió:** forzar el conflicto con monkeypatch no es una trampa del test. Hoy es la única forma de llegar a ese camino.
- **Riesgo:** ninguno hoy. `insert_funding` sigue siendo la defensa (ON CONFLICT DO NOTHING más comparación, sin REPLACE). Si algún día se agrega solapamiento entre tramos o búsqueda de huecos internos, el camino vuelve a ser alcanzable y la defensa sigue en su lugar.
- **Arreglo:** opcional. Una línea en el docstring de `sync_funding` que diga que, con los tramos disjuntos y el chequeo de rango, `FundingConflict` es una defensa en profundidad y no algo esperable.

---

### NO TOCAR (verificado)

- **V1 cerrado.** En `funding.py` 203-208 se valida cada evento contra `[start_ms, end_ms]` antes de `events.extend`.
  - Se compara contra el rango original y no contra el `start` de cada página. Eso es lo correcto.
  - Una mutación que compara contra `start` sobrevive, pero es equivalente: el chequeo entre páginas (197-202) más el orden creciente dentro de la página (`parse_funding_page`) ya garantizan `page[0] >= start`.
  - No queda ningún camino por el que un evento fuera de rango entre: el chequeo se aplica a todas las páginas, se lanza antes de agregar nada, y `sync_funding` no inserta hasta tener los dos tramos.
- **La paginación sigue bien.**
  - Los bordes son inclusivos. Lo cubre `test_fetch_accepts_events_exactly_on_both_bounds`, y con la mutación de bordes estrictos falla `test_pagination_advances_and_stops`.
  - El avance a `ultimo+1` y la condición de corte no cambiaron.
  - Un evento en `end_ms` exacto con página llena hace que `start = end_ms+1` y el loop termina.
- **Atomicidad.** `test_sync_funding_forward_leg_out_of_range_inserts_nothing_even_the_good_backward_leg` muestra que, si falla el tramo hacia adelante, tampoco se guarda el de atrás, y que la corrida siguiente con una API sana se recupera.
- **El escenario exacto de V1 está cubierto.** `test_sync_funding_backward_leg_out_of_range_inserts_nothing` cubre el evento anterior a `since`, sin hueco permanente. El store queda intacto y la corrida sana siguiente rellena los dos bordes.
- **N1 cerrado en la práctica.**
  - Un `fundingTime` absurdo ahora cae fuera de `[since, now]` y sale como `FundingResponseError`, que está en `_SYMBOL_ERRORS`. Ya no es un `sqlite3.IntegrityError` que corta toda la corrida. Lo prueba `test_sync_funding_out_of_range_timestamp_is_a_symbol_error_not_an_integrity_error`.
  - Queda un caso teórico: `UniverseEntry.since` no tiene cota inferior en `manifest.py` 34-53. Un perpetuo con `since` anterior a 2017-07-14 (el CHECK es `>= 1500000000000`) junto con una API que devolviera eventos de esa época volvería a dar `IntegrityError`.
  - Hoy el `since` más viejo de un perpetuo es 2019-09-08 y los perpetuos de Binance no existían antes, así que no hace falta tocarlo.
- **El test de aislamiento adaptado sigue probando el aislamiento de verdad.**
  - El monkeypatch reemplaza `funding_module.insert_funding`, que es el nombre global que `sync_funding` busca al momento de la llamada (línea 396). El parche alcanza.
  - Solo afecta a BTCUSDT. ETHUSDT pasa por el `insert_funding` real.
  - El test exige que ETH esté en los reportes y que BTC falle con el tipo `FundingConflict`.
  - Lo confirmé con una mutación: saqué `FundingConflict` de `_SYMBOL_ERRORS` y el test falla.
  - Los otros dos parámetros (FetchError y FundingResponseError) no cambiaron.
- **Mutaciones sobre el chequeo, todas detectadas.** Sacar el chequeo, dejar solo el borde inferior, dejar solo el superior y usar bordes estrictos: en los cuatro casos algún test falla.
- **No se debilitó ninguna otra defensa.**
  - El parseo estricto, el chequeo de símbolo ajeno, el orden creciente, `_NoRedirect`, `ALLOWED_HOSTS` y `_SYMBOL_ERRORS` no cambiaron.
  - No hay `except` nuevos.
  - El mensaje nuevo solo trae el símbolo y timestamps públicos, sin URL.
  - En el diff no aparecen `apikey`, `secret`, `signature`, `X-MBX`, `/order`, `sapi`, `withdraw` ni `except`.
  - El índice de git no tiene `.db`, `.env`, `.pem` ni claves.
- **Test nuevo para `now < primero`.** `test_sync_funding_asks_only_up_to_now_when_now_precedes_the_first_event` cubre el `min(primero-1, now)` que en el reporte anterior había marcado como sin test.
- **Control de la API key.** Nada en el diff sugiere que falte la IP whitelist ni que los retiros estén habilitados. El diff no toca nada de eso.

---

### Qué corrí

- `git show 7577e50` y lectura del reporte anterior y de `funding.py` (fetch, sync, `_SYMBOL_ERRORS`), del schema y del manifest.
- `tests/test_data_funding.py`: todo verde.
- La suite completa con `-n auto --dist loadfile`: **1429 passed**. No la corrí en serie, como corre el CI.
- Seis mutaciones sobre una copia en `/tmp/claude-0/-home-user-sr-aurum/00c98ec6-a9bc-5983-b06e-08df4bf2800c/scratchpad/gate_security/copy`, sin `.git`. El repo no se modificó.

No corrí nada contra la red: no hay red y no corresponde.

**Confianza: ALTA**
