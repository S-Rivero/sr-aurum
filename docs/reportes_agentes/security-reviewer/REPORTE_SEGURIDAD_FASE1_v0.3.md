# Reporte de seguridad, Fase 1 (Datos), v0.3

> Transcrito por el PM desde la respuesta del agente: el security-reviewer no
> tiene herramienta de escritura en esta pasada. Contenido sin cambios de fondo.

Gate: security-reviewer, tercera pasada (corta). Rama `Fase_1-Datos`, HEAD
`93f2181`, rango `611fc84..93f2181` (`96b1fe4`, `6c275ef`, `93f2181`). Respuesta
a la v0.2 (B2, A13 a A18).

## Control principal (invariante 9)

El diff no tiene API keys, firma ni ordenes. Retiros deshabilitados e IP
whitelist no se verifican desde el codigo; siguen siendo tarea de Santi antes de
la Fase 2. Nada en el diff sugiere que ese control falte.

## REDISEÑO

Ninguno.

## BLOQUEANTE

### B3. B2 quedo cerrado para deflate, pero no para BZIP2 ni LZMA

- **Donde:** `download.py:504` (`raw = f.read(cap + 1)`) y comentario `:498-500`;
  `:468` (`_csv_member` no mira `compress_type`); `:490` (`zf.testzip()`);
  `FASE_1_DISENO.md:605+`.
- **Que pasa:** en `ZipExtFile._read1` (CPython 3.13) solo la rama
  `ZIP_DEFLATED` pasa `n` como `max_length`. `ZIP_BZIP2` y `ZIP_LZMA`
  descomprimen sin limite y recien despues recortan; ademas `_read2(n)` lee
  hasta `cap + 1` = 64 MiB comprimidos de una vez.
- **Medido** (CSV real de 512 MiB, `file_size` falso de 100):

  | Metodo | Zip | `parse_klines` | `_check_zip_integrity` |
  |---|---|---|---|
  | deflate | 1,7 MB | DumpFormatError (CRC), pico 131 MiB | 4 MiB |
  | bzip2 | 137 KB | DumpFormatError (CRC), pico 1070 MiB | 1070 MiB |
  | lzma | 74 KB | DumpFormatError (CRC), pico 1078 MiB | 1078 MiB |

- **Correccion a la v0.2:** `testzip()` tampoco protege el camino sin
  `.CHECKSUM` para bzip2/lzma (se midio solo deflate).
- **Explotacion:** igual que B2; probabilidad practica baja.
- **Arreglo:** en `_csv_member`, `DumpFormatError` si `compress_type` no es
  `ZIP_DEFLATED` ni `ZIP_STORED` (los 15 zips reales de `data/raw/` son
  deflate). Corregir comentario y diseño. Test parametrizado con BZIP2 y LZMA.

## A DECLARAR

### A19. Chunks chicos multiplican la memoria ~60x (preexistente)

- `download.py:203/210/211`: lista de `bytes` por bloque y `b"".join`. Con
  chunks de 2 bytes, 16 MiB de cuerpo dan pico de 1003 MiB. El codigo anterior
  tenia el mismo problema. Arreglo: `bytearray` (`buf += chunk`); medido 8 MiB
  de pico para 4 MiB de chunks de 2 bytes. Test con `tracemalloc`.

### A20. `MAX_DOWNLOAD_SECONDS` acota el cuerpo, no la descarga

- (a) Trailers sin fin despues del chunk final se consumen dentro de un solo
  `read1` (`http.client._read_and_discard_trailer`): cuelga sin tope.
- (b) Handshake TLS, status line, headers y la espera de reintento no pasan por
  el deadline.
- Exige servidor hostil en la allowlist con TLS valido. Arreglo: declararlo en
  el diseño, tope de proceso externo (`timeout` en el cron o `RuntimeMaxSec=`
  en systemd), y mirar el deadline antes de cada `_sleep` y `_urlopen`.

### A21. Dos arreglos sin test que los fije

- `from None` en `download.py:244`: el test asierta `__cause__ is None`, que
  vale igual sin `from None`; sin el, el traceback imprime el selector con la
  firma. Asertar `__suppress_context__ is True` o que el traceback no contenga
  la firma.
- Deadline por intento en vez de por llamada: sobrevive. Falta un test con un
  primer intento que falla cerca del tope y un segundo que corta por deadline.

### A22. `_without_query` conserva el userinfo (menor)

- `download.py:146`: `https://key:secret@fapi.binance.com/...` imprime
  `key:secret` en el `ValueError`. Hoy no aplica. Cortar el userinfo.

## VERIFICADO

- **B2** cerrado para deflate (pico 131 MiB con tope de 64 MiB; el espia sobre
  `zlib.decompressobj` mide lo descomprimido). Mutacion `zf.read`: muere.
- **A13** cerrado: prefijo literal `https://`, `_URL_CHARS_RE` con `fullmatch`,
  `IGNORECASE`, `InvalidURL` sin reintento, mensajes cortados en `?`/`#`. 5
  mutaciones mueren. `from None` no esconde nada util (camino inalcanzable).
- **A14** cerrado para el caso pedido (`read1` en bloques, pico < 4 MiB).
  `read1` existe en todo objeto respuesta alcanzable (https y via
  `HTTPS_PROXY` con `CONNECT`); sin camino alternativo sin tope.
- **A16** cerrado para el cuerpo; un servidor que gotea cuerpo siempre llega al
  tope de bytes o al deadline. Mutacion sin deadline: muere.
- **Sin temporales a medias:** el deadline sale antes de escribir; `_atomic_write`
  borra el `.part` ante cualquier `BaseException`.
- **A15** declarado en `FASE_1_DISENO.md:1014`.
- **A17** cerrado (la mutacion `fullmatch` → `match` ahora muere).
- **A18** cerrado (suite verde con `HTTP_PROXY`/`HTTPS_PROXY` hostiles).
- **Red:** suite completa (1036 passed) con un guard sobre `getaddrinfo` y
  `connect`: cero DNS, cero conexiones fuera de loopback, dos corridas.
- **Secretos:** nada nuevo; `git ls-files` sin `.zip`, `.db`, `.env`, `.CHECKSUM`.

## Que se corrio y que no

Corrio: lectura del diff y de `http.client`/`zipfile` de CPython 3.13.7; probes
de `file_size` falso con deflate/bzip2/lzma; `HTTPResponse` real sobre socket
falso (trailers, chunks de 2 bytes); `compress_type` de los zips reales; 11
mutaciones en copia aislada; suite completa con guard de red y proxies hostiles.
No corrio: red real ni DNS, servidor TLS real, workflow de CI.

Confianza: ALTA en lo verificado y en B3, A19, A20(a) (medidos sobre el stdlib
real). MEDIA en su riesgo practico, que depende de un host de la allowlist
sirviendo contenido hostil detras de TLS.
