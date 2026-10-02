# Reporte de seguridad, Fase 1 (Datos), v0.2

Gate: security-reviewer, segunda pasada. Rama `Fase_1-Datos`, HEAD `836791e`,
rango `f491625..836791e` (6 commits), respuesta a la v0.1 (B1, A1-A6, A8, A12).
A7, A9, A10 y A11 quedaron diferidos a la Fase 2 a proposito; el diff no los
empeora.

## Control principal (invariante 9)

Sigue sin haber API keys, firma ni ordenes en el diff. Los retiros
deshabilitados y la IP whitelist no se pueden verificar desde el codigo y
siguen siendo tarea de Santi antes de la Fase 2. Nada en el diff sugiere que
ese control falte.

## REDISEÑO

Ninguno.

---

## BLOQUEANTE

### B2. A5 no esta cerrado: el tope de CSV no limita la descompresion cuando el header miente

- `src/sr_aurum/data/download.py:420-421` (comentario "file_size es un tope
  duro: zipfile no entrega mas bytes que los declarados") y `:444`
  (`zf.read(...)`).
- Que pasa: `ZipFile.read` llama a `ZipExtFile.read(-1)`, que pide a zlib
  descomprimir con `max_length = MAX_N` (2^31) TODO el comprimido de una vez y
  recien despues recorta a `file_size`. Es verdad que no ENTREGA mas bytes que
  los declarados, pero ya los descomprimio en memoria. El tope no acota la
  memoria, que era el objetivo de A5.
- Medido (probe local, sin red): zip con un CSV real de 200 MiB, comprimido a
  204 KB, con `file_size = 100` parcheado en el central directory y en el
  header local. `parse_klines` termina en `DumpFormatError` (CRC distinto,
  bien), pero con **pico de 437 MiB** segun `tracemalloc`. Escala lineal: el
  deflate llega a ~1000:1, y `MAX_RESPONSE_BYTES` deja entrar 1 GiB
  comprimido, asi que el limite real es la RAM del VPS.
- Alcance: el camino SIN `.CHECKSUM` esta protegido, porque
  `_check_zip_integrity` usa `testzip()`, que lee de a 1 MiB (pico medido:
  2,6 MiB) y falla por CRC antes de escribir. El camino expuesto es el
  VERIFICADO: un zip que coincide con su `.CHECKSUM` y miente en `file_size`.
  Explotarlo requiere que Data Vision sirva el zip (el checksum viene del mismo
  host). La probabilidad practica antes del paso 17 es baja y el riesgo no es
  mayor que antes del arreglo.
- Por que bloquea igual: el arreglo aprobado dice cerrar el escenario
  "bomba", y no lo cierra. El comentario y el diseño
  (`FASE_1_DISENO.md`, "Topes de tamaño (A5)") afirman una garantia falsa, y el
  test `test_parse_rejects_a_csv_over_the_uncompressed_cap` solo prueba un header
  honesto. Es el tipo de confianza sin respaldo que el gate tiene que frenar.
- Arreglo (unas tres lineas): en `_read_rows`, en vez de `zf.read(name)`,
  `with zf.open(name) as f: raw = f.read(cap + 1)` y `DumpFormatError` si
  `len(raw) > cap`. `ZipExtFile.read(n)` pasa `n` como `max_length` a zlib.
  Medido con el mismo zip de 200 MiB y `cap = 64 MiB`: pico de 128 MiB, acotado
  a ~2x el tope. Dejar el chequeo de `file_size` como rechazo temprano y
  corregir el comentario. Test: el zip con `file_size` parcheado, y una
  asercion de que no se descomprime mas de `cap + 1`. Por ejemplo, un
  `MAX_CSV_BYTES` chico por monkeypatch y un CSV real 100 veces mas grande;
  con `tracemalloc`, o envolviendo `zlib.decompressobj` para registrar el
  `max_length`.

---

## A DECLARAR

### A13. `redact_urls` no cubre dos formas de URL que `_check_url` deja pasar

- `download.py:119` (`_QUERY_RE`) y `:131-135` (`_check_url`).
- (a) **Esquema en mayusculas.** `urlsplit` pasa el esquema a minusculas, asi
  que `_check_url("HTTPS://fapi.binance.com/x?signature=...")` acepta, y
  `resp.geturl()` devuelve la misma cadena, asi que el chequeo de URL final
  tambien pasa. Pero `_QUERY_RE` es sensible a mayusculas (`https?://`):
  `redact_urls` deja la URL entera. Verificado: la salida es
  `HTTPS://data.binance.vision/x?signature=dead` sin tocar.
- (b) **Espacio o caracter de control en el query.** La clase del query en
  `_QUERY_RE` (todo menos espacios y comillas) corta en el primer espacio, y lo
  que sigue queda impreso. Ademas `http.client` lanza `InvalidURL` ("URL can
  not contain control characters", texto parafraseado) con el selector SIN
  esquema, que el regex no reconoce. Verificado, mensaje final:
  `FetchError https://fapi.binance.com/fapi/v1/x?<redactado> c&signature=deadbeef:
  ... InvalidURL: ... /fapi/v1/x?a=b c&signature=deadbeef (found at least ...)`.
  La firma sale dos veces. `InvalidURL` es `HTTPException`, asi que encima se
  reintenta 4 veces (30 s) un error determinista.
- Hoy no expone nada: todas las URLs se arman desde constantes en minusculas
  y con `urlencode`. En la Fase 2, cualquier camino que arme la URL firmada a
  mano lo reabre.
- Arreglo: en `_check_url`, exigir `url.startswith("https://")` literal y
  rechazar espacios, controles y no-ASCII (`url.isascii()` y ningun caracter
  de espacio ni de control). Con eso (a) y (b) no llegan al request. Como red
  de seguridad, `_QUERY_RE` con `re.IGNORECASE`. Dos casos de test.

### A14. `resp.read(MAX_RESPONSE_BYTES + 1)` reserva 1 GiB cuando no hay `Content-Length`

- `download.py:164`. En `http.client` (3.13 del venv), si la respuesta no es
  chunked y no trae `Content-Length`, `read(amt)` va directo a
  `BufferedReader.read(amt)`, que reserva `amt` bytes de entrada. Medido: un
  `read` de 1 GiB + 1 sobre un stream de 15 bytes da **pico de 1024 MiB**.
  Con `Content-Length`, `amt` se recorta al largo; con chunked se lee por
  chunk. Las dos cosas valen para Data Vision.
- Escenario: un servidor de la allowlist que responde HTTP/1.0 sin largo,
  o un proxy intermedio (el opener respeta `HTTPS_PROXY`). Cada GET, incluso
  una pagina de funding de pocos KB, pide 1 GiB. En Linux con overcommit
  suele pasar sin tocar paginas; en un VPS chico sin swap puede dar
  `MemoryError`, que no es error de serie y corta la corrida.
- Arreglo: leer en un bucle de bloques de 1 MiB acumulando hasta EOF o hasta
  `MAX + 1`.

### A15. Memoria de aggTrades: el tope de 2 GiB no es el pico

- `download.py:94` y `:441-450`. Aun con B2 arreglado, un CSV de aggTrades
  bajo el tope cuesta: bytes (2 GiB), `str` decodificado (2 GiB), y la lista
  de filas de `csv.reader` (decenas de bytes de overhead por campo; con 9 M
  filas x 7 campos, varios GiB mas), antes del DataFrame. La estimacion del
  comentario (~750 MB de CSV en un mes pico) da un pico de varios GB.
- No es de seguridad en sentido estricto. Importa si `paxg-aggtrades` o
  `paxg-report` corren en el VPS que en la Fase 5 comparte maquina con el bot:
  un OOM kill no elige proceso. Declararlo, o correr esas mediciones fuera del
  VPS, o parsear en streaming.

### A16. A5 pedia tambien un tope de tiempo total, y no esta

- `download.py:170` (`timeout=60.0` es por operacion de socket). Un servidor
  que gotea un byte cada 59 s mantiene viva la descarga sin limite (con el
  tope de 1 GiB, en la practica indefinidamente). En la v0.1 iba como
  "tambien vale la pena", asi que no bloquea, pero sigue abierto: el cron
  diario se puede colgar y superponer con el siguiente. Arreglo: un deadline
  total por request, chequeado en el bucle de lectura de A14.

### A17. El test de A4 en `DumpRef` no distingue `match` de `fullmatch`

- `tests/test_data_download.py`,
  `test_dump_ref_rejects_symbols_that_could_escape_raw_dir`. Mutacion
  `SYMBOL_RE.fullmatch` -> `SYMBOL_RE.match` en `download.py:227`:
  **sobrevive** (toda la suite de datos verde). Los cinco simbolos del test
  fallan tambien con `match`: empiezan con algo que no es `[A-Z0-9]`, o tienen
  menos de 5 caracteres validos al principio. Con `match`,
  `"BTCUSDT/../../../x"` pasaria y escaparia de `raw_dir`. La misma mutacion
  en `manifest.py` si muere (el caso `"BTCUSDT\n"`). El codigo de hoy esta
  bien; falta el test que lo fije. Arreglo: sumar `"BTCUSDT/../../x"` y
  `"BTCUSDT\n"` al parametrize de `DumpRef`.

### A18. El servidor de loopback del test A1 respeta las variables de proxy

- `tests/test_data_download.py`, `test_real_opener_does_not_follow_redirects`.
  El servidor esta bien: `127.0.0.1`, puerto 0, hilo daemon, `shutdown()` y
  `server_close()` en `finally`. No queda escuchando y no se usa fuera del
  test. Pero `dl._urlopen` conserva `ProxyHandler`: si el entorno define
  `HTTP_PROXY` sin `NO_PROXY=127.0.0.1`, el request a loopback va al proxy
  (red real). Hoy no pasa: no hay variables de proxy aca, y en GitHub Actions
  no estan definidas. Arreglo opcional: `monkeypatch.delenv` de
  `HTTP_PROXY`/`http_proxy` en ese test, o
  `monkeypatch.setenv("NO_PROXY", "127.0.0.1")`.

---

## VERIFICADO

Contra el codigo y con mutaciones en una copia aislada (`src/` y `tests/`
copiados a la scratchpad, `PYTHONPATH` apuntado a la copia, suites de datos):
cada mutacion listada MUERE, es decir, al menos un test falla sin el arreglo.

- **B1, cerrado.**
  - `SyncReport.unverified` y `reverified` (`download.py:574-576`), llenados
    en `ingest()` para archivos nuevos y para los ya ingeridos sin verificar
    (`:702-716`).
  - El CLI imprime `sin verificar:` / `re-verificado:` y el total de
    `ingest_log` en cada corrida (`cli.py:101-107`, `count_unverified`).
  - `_reverify` (`:598-631`) compara el `.CHECKSUM` publicado contra el
    `sha256` de `ingest_log` y contra el zip en disco si esta. Nunca llama a
    `parse_klines` ni a `insert_candles`. El `UPDATE` exige ademas
    `sha256 = expected`.
  - El `.CHECKSUM` que se escribe en disco desde la red esta validado: formato
    estricto de 64 hex, nombre igual al del zip, hash igual al de
    `ingest_log` y al del zip en disco. Se escribe con `_atomic_write`.
  - Un mismatch es `ChecksumMismatch`, error de serie: deja la marca en 0 y
    la serie falla en cada corrida hasta que alguien lo mire. Es la
    intencion.
  - Mutaciones que mueren: comparacion contra `ingest_log`, comparacion
    contra disco, listado en re-corrida, listado de nuevos, re-verificacion
    desactivada.
- **A1, cerrado.**
  - Opener con `_NoRedirect`: `redirect_request` devuelve `None` y la 3xx sale
    como `HTTPError`, convertida en `FetchError` sin reintento.
  - Allowlist exacta sobre `netloc`, chequeada antes de cualquier request.
  - La URL final tiene que ser identica a la pedida.
  - Probados sin red (todos rechazados): userinfo (`user@`, `host@evil`,
    `host\@evil`), puerto (`:443`, `:8443`), mayusculas en el host, punto
    final, IDN/punycode, IP literal v4 y v6, `%2e` en el host, subdominio
    `data.binance.vision.example.com`.
  - Casos que pasan pero no llegan a otro host: fragmento `#@evil.com`
    (urllib resuelve `data.binance.vision`); TAB en el host (urllib intenta
    resolver el host con el TAB adentro y falla el DNS); espacio inicial.
  - El borde de redaccion con mayusculas esta en A13.
  - Mutaciones que mueren: opener por defecto, sin allowlist, `hostname` en
    vez de `netloc`, chequeo de URL final, rama 3xx.
- **A2, cerrado.** El docstring del modulo y el de `urlopen_fetcher` dicen
  que son solo para GET idempotentes y que la capa de ordenes de la Fase 2 no
  los reusa (`download.py:7-12, 65, 172-173`). El diseño tambien.
- **A3, cerrado salvo A13.** `safe` redactado en todos los `FetchError`. El
  detalle de la ultima excepcion pasa por `redact_urls`. `_check_url` redacta
  su `ValueError`. El CLI redacta toda `SeriesFailure` (`cli.py:65`), incluido
  el camino de `paxg-aggtrades` (`cli.py:197-199`).
  - Tracebacks: los `FetchError` llevan `from e`. Los `str` encadenados de
    `HTTPError` ("HTTP Error 403: ...") y de `URLError` (motivo del socket) no
    traen la URL. Un traceback de Python no imprime variables locales.
  - Mutaciones que mueren: `safe = url`, detalle sin redactar, CLI sin
    redactar.
- **A4, cerrado en codigo.** `SYMBOL_RE = [A-Z0-9]{5,20}` con `fullmatch` en
  `DumpRef.__post_init__` y en `UniverseEntry._symbol`. Ancho completo,
  tildes, digitos arabes, `../` y salto de linea rechazados. El hueco de test
  esta en A17.
- **A5, parcial.** El `Content-Length` invalido o sobre el tope se rechaza sin
  leer el cuerpo ni reintentar. La lectura esta acotada a `MAX + 1`. Sobre el
  `Content-Length` mentiroso: si declara menos, `http.client` corta la
  lectura en el largo declarado y el zip queda truncado, asi que falla el
  checksum o el CRC. Si declara mas, `read` termina en EOF y el cuerpo corto
  falla igual. Chunked: `_read_chunked(amt)` respeta `amt`. El `file_size`
  falso NO esta acotado: ver B2. La reserva sin `Content-Length` esta en A14.
  Mutaciones que mueren: chequeo de `Content-Length`, tope de lectura, tope
  de CSV.
- **A6, cerrado.**
  - `BadZipFile`, `zlib.error` y `EOFError` se envuelven en `DumpFormatError`
    (`:412`, `:435-436`, `:445-446`), que esta en `_SERIES_ERRORS`.
  - Sin `.CHECKSUM`, el zip pasa `testzip()` antes de escribirse; uno roto en
    disco se borra y se baja de nuevo; uno integro que no parsea se borra en
    `sync_symbol`.
  - No hay `except` amplio nuevo: el unico `except BaseException` sigue
    siendo el de `_atomic_write`, que re-lanza.
  - Mutaciones que mueren: sin CRC, sin borrar el zip roto, `BadZipFile` sin
    envolver, cache rota en `fetch_dump`.
- **A8, cerrado.**
  - Filtro `PAXGUSDT-aggTrades-AAAA-MM[-DD].zip` con `fullmatch`; los
    ignorados se listan.
  - El informe dice "N de M con `.CHECKSUM` que coincide" y nombra cada zip
    sin verificar, con el motivo.
  - Mutaciones que mueren: sin filtro, sin lista de no verificados.
- **A12, cerrado.**
  - `.gitignore` suma `*.zip`, `*.CHECKSUM` y `*.db-journal`.
  - El grep de CI excluye `.env.example` (en cualquier carpeta) y detecta
    `.env` y `.env.*` en cualquier carpeta, mas `.db-wal`, `.db-shm` y
    `.db-journal`. La salida del pipeline la decide el segundo `grep`.
  - `test_data_timeframes.py` extrae los dos patrones del YAML y los prueba
    con `re`. Para estos patrones, ERE y `re` coinciden.
- **Borrados sobre rutas derivadas de entrada.** Los cinco `unlink` de
  `src/` (`download.py:340, 360, 377, 388, 723`) operan sobre `dump_path(ref)`
  o sobre el temporal de `mkstemp`. `dump_path` se arma con el simbolo
  validado por `SYMBOL_RE` y con venue, dataset, periodo y tipo de catalogo
  cerrado, asi que no puede salir de `raw_dir`. No hay `os.remove` ni
  `rmtree`.
- **Ningun test sale a la red.** Corri la suite COMPLETA con un plugin que
  reemplaza `socket.getaddrinfo` y `socket.socket.connect` y hace fallar todo
  lo que no sea loopback: verde, con **cero** intentos de DNS o de conexion
  fuera de loopback. El caso `evil.example` hoy lo rechaza `_check_url`
  antes del request. El unico socket real es el servidor de loopback del
  test A1 (ver A18).
- **Secretos.** El diff no agrega literales tipo clave ni archivos sensibles.
  Las `signature=deadbeef` de los tests son ficticias.

## Que corri y que no

- Corri:
  - Lectura del diff `f491625..836791e` y del codigo citado, y del reporte
    v0.1.
  - Probes locales sin red: bypass de la allowlist con 14 variantes;
    redaccion con esquema en mayusculas; `InvalidURL` con espacio en el
    query.
  - Zip de 200 MiB con `file_size` falso por `parse_klines` y por
    `_check_zip_integrity`, con `tracemalloc`.
  - Reserva de un `BufferedReader.read` de 1 GiB + 1 y lectura acotada con
    `ZipExtFile.read(cap + 1)`.
  - 24 mutaciones en una copia aislada contra las suites de datos.
  - La suite completa con el guard de red.
- No corri: ningun request real a la red; el workflow de CI en GitHub (lo
  verifique por lectura y por el test que extrae sus patrones); nada contra la
  configuracion de la API key (no existe todavia). No medi la memoria de un
  dump real de aggTrades (A15 es estimacion).

Confianza: ALTA en B1, A1, A2, A3, A4, A6, A8 y A12 (verificados contra el
codigo y con mutaciones) y en que ningun test sale a la red. MEDIA en el
resto: B2 y A14 estan medidos localmente, pero el riesgo practico depende de
que Data Vision sirva contenido hostil, y no ejecute nada contra la red real.
B2 es barato y conviene cerrarlo antes del paso 17 para que A5 diga lo que
hace.
