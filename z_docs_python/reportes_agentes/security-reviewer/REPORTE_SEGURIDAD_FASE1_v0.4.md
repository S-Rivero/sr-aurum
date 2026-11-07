# Reporte de seguridad, Fase 1 (Datos), v0.4: ultima pasada, acotada

> Transcrito por el PM desde la respuesta del agente.

Gate: security-reviewer. Rama `Fase_1-Datos`, commit `982c55d`, rango
`4428a68..982c55d`. Responde a la v0.3 (B3, A19, A20, A21, A22). Criterio
fijado por Santi: BLOQUEANTE solo con riesgo practico real antes de una corrida
de descarga de datos publicos; lo de riesgo bajo va a la Fase 2.

**Resultado:** B3 (para el miembro CSV), A19, A20, A21 y A22 cerrados contra el
codigo, cada uno con un test que lo fija (7 mutaciones en copia aislada: mueren
todas). **Sin BLOQUEANTES. Sin REDISEÑO.**

## Control principal (invariante 9)

Sin API keys, firma ni ordenes en el diff. Retiros deshabilitados e IP
whitelist siguen siendo tarea de Santi antes de la Fase 2.

## A DECLARAR (diferidos a la Fase 2, ver `docs/FASES.md`)

- **A23.** B3 cerrado para el CSV, no para el zip entero: `_csv_member` filtra
  las entradas que terminan en `/` y `testzip` abre todas. Una entrada `x/`
  con bzip2 (zip de 444 B) dio un pico de 557 MiB y el zip se acepto. Solo en el
  camino sin `.CHECKSUM`. Arreglo: exigir `len(zf.infolist()) == 1` (los 15 zips
  reales tienen una sola entrada deflate).
- **A24.** Un miembro cifrado sale como `RuntimeError`, que no es error de
  serie: corta todo el `sync` (ruidoso, no silencioso). Arreglo:
  `DumpFormatError` si `flag_bits & 1`.
- **A25.** Lo que queda de A22: un password con `/`, `?` o `#` sin escapar puede
  verse en el mensaje de rechazo. Arreglo para Fase 2: mostrar solo el host.
- **A20 (residuo).** No hay tope externo de proceso hasta la Fase 5; las
  corridas manuales de la Fase 1 se cortan con Ctrl-C. Todo proceso
  desatendido nace con `timeout`/`RuntimeMaxSec=`.

## VERIFICADO

- B3: rechazo de `compress_type` distinto de deflate/stored antes de abrir el
  miembro; test espia `zipfile._get_decompressor`.
- A19: `bytearray` con tope sobre `len(buf)`; test con tracemalloc.
- A20: deadline antes de cada `_urlopen` y de cada `_sleep`; lo no cubierto,
  declarado en el docstring y en `FASE_1_DISENO.md`.
- A21: `__suppress_context__` y traceback sin la firma; deadline por llamada.
- A22: userinfo cortado (cuatro casos).
- El commit no abrio nada nuevo en la superficie de red.
- **Red:** suite completa con guard de DNS/conexiones y proxies hostiles, tres
  corridas: cero DNS, cero conexiones fuera de loopback.
- **Secretos:** `git ls-files` sin `.zip`, `.db`, `.env`, `.CHECKSUM`, `.pem`,
  `.key`; solo `.env.example` con placeholders.

Confianza: ALTA en los cierres y en A23 (medido sobre CPython 3.13.7). Riesgo
practico de A23 a A25: BAJO.
