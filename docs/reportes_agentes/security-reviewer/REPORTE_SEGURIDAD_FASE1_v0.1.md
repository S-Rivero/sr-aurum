# Reporte de seguridad, Fase 1 (Datos), v0.1

Gate: security-reviewer. Rama `Fase_1-Datos`, HEAD `817a60b`, diff `main..HEAD`.
Alcance: todo lo que habla con el exterior o toca config y persistencia
(`data/download.py`, `funding.py`, `external.py`, `cli.py`, `__main__.py`,
`paxg.py`, `schema.py`, `manifest.py`, `persistence/engine.py`, `.gitignore`,
`config/data/*.yaml`, `.github/workflows/tests.yml`, scripts de fixtures).

Formato: BLOQUEANTE / A DECLARAR / VERIFICADO (equivalen a BLOQUEANTE / VALE LA
PENA / NO TOCAR del pedido).

## Control principal (invariante 9)

No hay API keys, firma ni ordenes en este diff: no se puede verificar desde el
codigo que la key tenga retiros deshabilitados e IP whitelist. Es configuracion
del panel de Binance y sigue siendo responsabilidad de Santi antes de la Fase 2.
Nada en el diff sugiere que ese control falte ni lo debilita.

## REDISEÑO

Ninguno. El diseño de verificacion (checksum, escritura atomica, 404 como unica
degradacion) es correcto. Lo que sigue son brechas de implementacion y
preparacion para Fase 2.

---

## BLOQUEANTE

### B1. `sync` ingiere klines sin verificar y no lo dice (antes del paso 17)

- `src/sr_aurum/data/download.py:416-426` (`SyncReport` no tiene campo de no
  verificados), `:502-522` (`ingest`), `src/sr_aurum/data/cli.py:88-96`.
- Que se expone: si Binance no publica el `.CHECKSUM` de un dump de klines
  (404), `fetch_dump` lo guarda con `checksum_verified=False` y `sync_symbol` lo
  inserta en `candles`. La unica huella es la columna `ingest_log.checksum_verified`.
  El CLI no imprime nada y el codigo de salida es 0.
- Por que es bloqueante: el propio diseño (`docs/fases/FASE_1_DISENO.md:1767`)
  usa el primer `sync` del paso 17 para verificar el supuesto "`.CHECKSUM`
  existe para todos los archivos, incluidos los de 2017", con la accion
  "se ingiere con `checksum_verified = 0` y **el reporte lo lista**". El reporte
  no lo lista: el chequeo que el diseño promete no puede detectar lo que dice.
- Agravante: una vez en `ingest_log`, el archivo se saltea para siempre
  (`_is_ingested`, `download.py:505`). Si Binance publica el `.CHECKSUM` despues,
  nunca se re-verifica. `fetch_agg_trades` es mejor en esto: vuelve a pedir el
  `.CHECKSUM` en cada corrida (test
  `test_agg_trades_without_published_checksum_is_listed_unverified`, lineas 937-941).
- Escenario: el `sync` del paso 17 baja 2017-2019 de BTCUSDT; algunos meses
  viejos no tienen `.CHECKSUM`; el operador ve "0 fallas" y el supuesto de la
  seccion 11 queda como cumplido sin haberse medido.
- Arreglo: `SyncReport.unverified: list[str]`, llenado en `ingest()` cuando
  `not got.checksum_verified`; el CLI lo imprime como `sin verificar: <archivo>`
  (igual que `paxg-aggtrades`); y el resumen del `sync` cuenta los
  `checksum_verified = 0` de `ingest_log` en cada corrida (no solo los de esta
  corrida), para que no desaparezcan en la corrida siguiente. Test: sync con un
  `.CHECKSUM` 404 y asercion sobre la salida del CLI.

### Respuesta a la pregunta puntual: aggTrades sin `.CHECKSUM` publicado

Listarlo como "sin verificar" en vez de rechazarlo es **aceptable**, por tres
razones: (1) el `.CHECKSUM` viene del mismo host por el mismo TLS, asi que solo
agrega deteccion de corrupcion o truncado de transporte, que TLS y el CRC-32 que
`zipfile` verifica al leer ya cubren en buena parte; (2) un 404 es la unica
puerta (un 5xx o error de red en el `.CHECKSUM` falla, `download.py:257`), y
eso esta testeado; (3) rechazar haria permanentemente inutilizable un mes que
Binance nunca checksumeo. Condiciones para que siga siendo aceptable: que sea
visible siempre (hoy lo es en `paxg-aggtrades`, no en `sync`: ver B1) y que el
consumidor lo sepa (ver A8). `sync` hace hoy lo mismo que aggTrades (no
rechaza), pero peor: no lo muestra y no lo re-verifica.

---

## A DECLARAR

### A1. Redirecciones: solo se controla el esquema, no el host, y urllib reenvia headers

- `download.py:97-105`. `urlopen` sigue redirecciones con el
  `HTTPRedirectHandler` por defecto. Se chequea `https://` en la URL final, pero
  (a) un salto intermedio por `http://` ya mando el request en claro antes del
  chequeo, (b) no se controla el host: una redireccion a `https://otro-host`
  se acepta, y (c) verificado en el Python del venv (3.13.7):
  `redirect_request` copia todos los headers salvo content-length/type al
  nuevo request, sea cual sea el host.
- Hoy no expone nada: son GET publicos sin credenciales, y la integridad de los
  zips la cubre el checksum. En Fase 2, si este fetcher (o el mismo patron) se
  usa con `X-MBX-APIKEY` en un header, una redireccion manda la API key a otro
  host, y potencialmente en claro.
- Arreglo (Fase 2, o ya): opener sin `HTTPRedirectHandler` (una 3xx es
  `FetchError`), y allowlist de host (`data.binance.vision`, `fapi.binance.com`,
  `fred.stlouisfed.org`) validada antes del request y sobre `resp.geturl()`.

### A2. La politica de reintento de `urlopen_fetcher` es incorrecta para escrituras

- `download.py:4-5` (dice que cuando la Fase 2 elija cliente HTTP, reemplazarlo
  es un cambio en un archivo) y `:98-116` (reintenta ante `TimeoutError`,
  errores de conexion y 5xx).
- Para GET publicos esta bien. Para una orden es exactamente lo que prohibe la
  invariante 5: un timeout no significa que la orden no entro; reintentar manda
  otra. Un 5xx de Binance tambien puede haber ejecutado la orden.
- Arreglo: dejar escrito en el docstring que `Fetcher` es solo para GET
  idempotentes y que la capa de ordenes de Fase 2 no lo reusa; la Fase 2 tiene
  que tener su propia politica (clientOrderId deterministico + consulta de
  estado antes de reintentar).

### A3. URLs completas en mensajes de error

- `download.py:104, 110, 116` (los `FetchError` se formatean con la URL
  completa), que terminan en `SeriesFailure.message` y se imprimen en `cli.py:62`.
- Hoy no hay nada sensible en las URLs. En Fase 2 los endpoints firmados llevan
  `timestamp` y `signature` en el query string: el mismo patron imprimiria la
  firma en la salida del cron y en cualquier log que la capture.
- Arreglo: en el fetcher, formatear el error con `scheme://host/path` sin query
  (o con el query redactado). Es una linea y conviene hacerlo antes de que
  exista la firma.

### A4. `DumpRef` no valida `symbol`: path traversal y URL arbitraria si un caller futuro no valida

- `download.py:126-164` y `:206-208`. Probado localmente: un `DumpRef` de spot
  klines 1m con simbolo `../../../x` se construye sin error, `dump_path` da
  `data\raw\binance\spot\..\..\..\x\klines\..\..\..\x-1m-2024-01.zip`
  (escapa de `raw_dir`) y la URL queda con `..`.
- No explotable hoy: los dos caminos que construyen `DumpRef` validan antes
  (`UniverseEntry._symbol`, `manifest.py:40-46`, y la constante `PAXG_USDT`).
- Ademas `manifest.py:44` usa `str.isalnum()`, que acepta alfanumericos Unicode
  (por ejemplo letras de ancho completo): no hay traversal, pero un simbolo asi
  revienta en `http.client` con `UnicodeEncodeError`, fuera de `_SERIES_ERRORS`.
- Arreglo: un regex ASCII `[A-Z0-9]{5,20}` con `re.fullmatch` en
  `DumpRef.__post_init__` (defensa en profundidad donde se construye la ruta) y
  el mismo en `UniverseEntry._symbol`.

### A5. Sin tope de tamaño en respuestas ni en el CSV descomprimido

- `download.py:105` (`resp.read()` sin limite) y `:296-305` (lee el miembro
  entero, lo decodifica y arma la lista completa de filas en memoria).
- Escenario: un zip con un miembro que se descomprime a varios GB (bomba, o un
  dump legitimo pero enorme si alguien apunta la descarga de aggTrades a un par
  liquido) agota la memoria del VPS, que en Fase 5 comparte maquina con el
  bot. El checksum no protege: viene del mismo host.
- Arreglo: rechazar si `zf.getinfo(name).file_size` supera un tope (por ejemplo
  1 GB) antes de leer, y cortar `resp.read()` por `Content-Length` o tope. El
  timeout de 60 s es por operacion de socket, no total: un servidor que gotea
  bytes no lo dispara; un tope de tiempo total tambien vale la pena.

### A6. `BadZipFile` no es error de serie y un zip no verificado roto queda pegado

- `download.py:296-297` y `:674`. Probado: un archivo no-zip da
  `zipfile.BadZipFile`, que no esta en `_SERIES_ERRORS` ni es `DumpFormatError`.
- Escenario: un `.CHECKSUM` 404 y un zip que llega como pagina HTML con 200, o
  truncado con transferencia chunked: se guarda sin verificar; `parse_klines`
  revienta y corta TODO el `sync` (todas las series) con traceback. En la
  corrida siguiente `fetch_dump` devuelve el mismo zip en disco
  (`download.py:263-264`, cache de no verificados) y vuelve a reventar, hasta
  que alguien lo borre a mano. Es ruidoso, no silencioso, asi que no esconde
  nada; pero en cron es una caida diaria.
- Arreglo: envolver `zipfile.BadZipFile` en `DumpFormatError` dentro de
  `_read_rows`, y no tratar como cache un zip no verificado que no parsea
  (borrarlo, o directamente no cachear zips sin verificar).

### A7. Rate limit y la IP compartida con el bot (Fase 5)

- `funding.py:180-202`: paginacion sin presupuesto de peso ni pausa. Hoy el
  volumen es chico (unas 40 paginas para los 5 perpetuos) y un 429/418 falla
  sin reintentar (`download.py:109-110`), lo cual es correcto: no martilla.
- Lo que hay que declarar: el VPS tiene IPv4 estatica y esa IP sera la de la
  whitelist de la API key. Un ban 418 de `fapi.binance.com` provocado por un
  job de datos deja al bot ciego con posiciones abiertas. Para Fase 2/5: el
  sync de funding comparte el presupuesto de peso del bot (contador por
  `X-MBX-USED-WEIGHT-1M`, respetar `Retry-After`) o corre desde otra IP.

### A8. `paxg-report` consume cualquier zip de la carpeta y no dice cuales no estan verificados

- `paxg.py:469-482` (glob de `*.zip` en la carpeta de aggTrades).
- Toma todo zip del directorio, sin mirar si tiene `.CHECKSUM` al lado ni si
  coincide, y sin chequear que el nombre siga el patron de `DumpRef`. Un zip
  copiado a mano, o uno guardado sin verificar, entra al informe sin que el
  informe lo diga. (El temporal `.part` de `_atomic_write` no matchea el glob:
  bien.)
- Arreglo: en la seccion Fuentes del informe, contar cuantos zips tienen
  `.CHECKSUM` que coincide y listar los que no. Opcional: ignorar archivos cuyo
  nombre no sea `PAXGUSDT-aggTrades-AAAA-MM.zip`.

### A9. URI de SQLite armada con f-string en modo lectura

- `src/sr_aurum/persistence/engine.py:45` (no cambio en este diff, pero
  `paxg-report` y `gaps` lo usan ahora con `--db` y `--market-db` del CLI).
- La URI `file:<ruta>?mode=ro` se arma interpolando la ruta, con `uri=True`: un
  signo de pregunta, numeral o porcentaje en la ruta cambia la URI (por ejemplo
  una ruta terminada en `x.db?mode=rwc` altera el modo). Ademas el modo lectura
  hace `mkdir` del padre (efecto lateral). Solo lo controla el operador: no es
  explotable desde afuera.
- Arreglo: `path.resolve().as_uri()` mas el parametro `mode=ro`, y no crear
  directorios en modo lectura.

### A10. TA-Lib fuera del lock

- `tests/fixtures/reference/generate.py:77` importa `talib`; no esta en
  `pyproject.toml` ni en `requirements.lock`. La version (0.8.1) queda anotada
  en `tests/fixtures/reference/meta.json:177`, pero no el origen ni el hash.
- Es un script de desarrollo, no corre en CI ni en el VPS. Riesgo: se instala a
  mano en la maquina de Santi, que en Fase 2 va a tener el `.env`. Arreglo:
  declararlo como extra de desarrollo pineado con hash, o documentar de donde
  sale la wheel (PyPI `ta-lib`) y su version exacta.

### A11. Procedencia de los CSV manuales de Stooq

- `external.py:231-238`: `external_meta.file_sha256` se pisa en cada corrida
  (upsert). `ExternalConflict` atrapa un valor cambiado en un dia ya guardado,
  pero no hay historial de que archivo produjo cada fila. Datos de validacion,
  no dinero: bajo. Si importa, guardar el sha por corrida en una tabla aparte.

### A12. Detalles de `.gitignore` y del chequeo de CI

- `.gitignore`: `/data/` y `*.db` cubren el caso por defecto (verificado). Pero
  `*.zip`, `*.CHECKSUM` y `*.db-journal` no estan ignorados fuera de `/data/`:
  un `--raw` apuntado a una carpeta del repo deja los zips listos para un
  `git add .`. No son secretos (son datos publicos con licencia de Binance);
  es higiene.
- `.github/workflows/tests.yml` (sin cambios en el diff): el grep de CI solo
  matchea `.env` exacto; `.env.local` o `.env.prod` no los detecta (el
  `.gitignore` si los cubre con `.env.*`). Arreglo: un patron que cubra
  `.env.*` excluyendo `.env.example`, y sumar `.db-wal` y `.db-shm`.

---

## VERIFICADO

- **Secretos en el repo**: `git ls-files` sin `.db`, `.sqlite*`, `.env`, `.key`,
  `.pem`, `.zip` ni nada bajo `data/`; el unico `.env*` versionado es
  `.env.example`, con los campos vacios. Busque literales tipo clave, token,
  signature, `X-MBX` y cadenas largas en el diff (sin CSV): nada.
- **`.gitignore` (D11)**: `git check-ignore` confirma que `data/market.db` y
  `data/raw/*.zip` estan ignorados y que `src/sr_aurum/data/cli.py` no.
- **TLS**: no hay `ssl`, `_create_unverified_context`, `CERT_NONE` ni
  `check_hostname` en `src/`; `urlopen` usa el contexto por defecto, con
  verificacion. Solo `https://` antes del request (`download.py:95`) y en la
  URL final.
- **Reintentos**: acotados (4, esperas 2/4/8/16 s), solo ante errores de red y
  5xx; un 4xx distinto de 404 (incluidos 429 y 418) falla de inmediato.
  User-Agent propio. Timeout de 60 s por operacion.
- **Checksum**: zip escrito solo despues de comparar el SHA-256; nombre dentro
  del `.CHECKSUM` verificado contra el del zip; formato estricto (64 hex);
  escritura atomica con temporal y `os.replace`; zip local que no coincide se
  borra y se vuelve a bajar; error de red o 5xx en el `.CHECKSUM` nunca degrada
  a no verificado. `generate.py:169-186` re-verifica tambien el zip en disco.
- **Zip slip**: no aplica. Ningun camino extrae a disco: `_read_rows` exige un
  unico miembro `.csv` y lo lee en memoria. Probado con un miembro llamado
  `../../evil.csv`: se lee, no se escribe nada fuera.
- **Inyeccion en URLs y rutas desde config y CLI**: simbolos del universo con
  validador alfanumerico (ver A4 para el borde); simbolos externos con
  `[A-Za-z0-9^._-]{1,32}` sin `..` (`manifest.py:170`); query de funding con
  `urlencode`; venue y dataset contra catalogo cerrado; periodo con regex;
  fechas del CLI por `date.fromisoformat`. `--db`, `--raw` y `--out` son rutas
  arbitrarias del operador, que es de confianza (ver A9).
- **Parseo de la API de funding**: sin `.get(..., 0)` sobre dinero; decimales
  como texto (un numero JSON es error, `parse_float` no pasa por float);
  `symbol` ajeno es error; timestamps estrictamente crecientes dentro y entre
  paginas; la paginacion termina (avanza a `ultimo + 1`).
- **FRED y Stooq**: cabecera exacta, 404 de FRED es error, una pagina HTML con
  200 falla en la cabecera. `yaml.safe_load` y modelos con `extra="forbid"`.
- **Excepciones**: todos los `except BaseException` re-lanzan despues de
  rollback o limpieza; no hay `except` amplio que trague errores. Los errores
  por serie son una lista cerrada y el resto corta la corrida.
- **SQL**: parametrizado en todo el diff; la unica interpolacion es
  `PRAGMA user_version = {int(version)}`.
- **Codigos de salida**: 1 con fallas de serie, 2 por argumentos invalidos,
  traceback ante lo inesperado.
- **Superficie**: no hay MCP, endpoints de control, API keys, firma, testnet ni
  mainnet en este diff. Nada habilita retiros.

## Que corri y que no

- Corri: lectura del diff y del codigo citado; `git ls-files`, `git check-ignore`;
  grep de secretos y de `ssl` en `src/`; inspeccion de
  `urllib.request.HTTPRedirectHandler` en el Python del venv (3.13.7); pruebas
  locales sin red (zip invalido da `BadZipFile` fuera de `_SERIES_ERRORS`;
  `DumpRef` con `../` en el simbolo; zip con miembro `../../evil.csv`);
  `pytest` de `test_data_download`, `test_data_cli`, `test_data_funding`,
  `test_data_external`, `test_data_paxg`: verde.
- No corri: la suite completa, ningun request real a la red, ni nada contra la
  configuracion de la API key en Binance (no existe todavia).

Confianza: ALTA en ausencia de secretos y de caminos de escritura al exchange;
MEDIA en el resto, porque no ejecute nada contra la red real. B1 es concreto y
barato de arreglar antes del paso 17.
