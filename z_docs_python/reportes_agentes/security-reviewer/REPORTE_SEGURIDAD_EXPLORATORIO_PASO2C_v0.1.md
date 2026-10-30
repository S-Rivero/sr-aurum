# Reporte de seguridad, research exploratorio, paso 2c (`sync --completar-mensuales`), v0.1

Gate: security-reviewer. Rama `exploratorio-post_fase_1`, commit `f5507bc` (`git diff f5507bc~1 f5507bc`). Corre antes de que Santi ejecute `python -m sr_aurum.data sync --completar-mensuales` contra `data/market.db`.

**No hay REDISEÑO ni BLOQUEANTES. Santi puede correr el comando.** Antes conviene que sepa D1: la corrida va a listar 41 "faltantes" que no son huecos.

## Control principal (invariante 9)

El diff no toca claves, firma, órdenes ni hosts. Nada sugiere que falte la IP whitelist o que los retiros estén habilitados. Sigue siendo solo GET público a `data.binance.vision`.

## BLOQUEANTE

Ninguno.

## A DECLARAR

**D1. Con la opción, los días previos al listado dentro del mes de listado se piden y quedan como "faltante".**
- **Dónde:** `src/sr_aurum/data/download.py`, `complete_month` (líneas 1061-1077). El piso es `lo = max(first, since)` y no mira la primera vela de la serie.
- **Qué pasa:** PAXGUSDT tiene `since` 2019-01-01 y primera vela 2020-08-28 12:00; PAXGUSDC, 2025-04-15 08:00 (`docs/research/HUECOS.md`). Sus mensuales de listado están ingeridos, así que la opción pide los diarios de 2020-08-01 a 27 y de 2025-04-01 a 14.
- **Efecto en la corrida de hoy:** 41 líneas `faltante:` falsas y 82 GET en 404, que se repiten en cada corrida con la opción.
- **Cómo lo sé:** lo reproduje con un Fetcher falso (14 días previos: 14 `missing_404` y 28 pedidos por corrida; sin la opción, ninguno). Los 41 días reales los deduje de la documentación; no leí `market.db`.
- **Riesgo:** ninguno de seguridad. No cambia el código de salida ni el reporte de huecos, que arranca en la primera vela. El riesgo es leerlo como incidente.
- **Supuesto:** que Data Vision responda 404 a esos diarios, como hace con los mensuales previos al listado. Si respondiera otro 4xx, las dos series de PAXG saldrían como `FALLA FetchError`, ruidoso y sin daño.
- **Arreglo, unas tres líneas y un test:** subir `lo` al día de la primera vela guardada (`series_bounds`), el mismo criterio del reporte de huecos.

**D2. El límite que dejó anotado el implementador es real, y es chico.**
- **Dónde:** `download.py`, docstring de `sync_symbol` (líneas 978-981) y `complete_month`.
- **Qué se pierde:** un diario de completado ingerido sin `.CHECKSUM` no vuelve a pasar por `_reverify`, y desde la segunda corrida ya no aparece por nombre en `sin verificar:`. Solo queda el total `ingest_log: N archivos sin verificar`.
- **Reproducido:** corrida 2 con `unverified=[]`, cero pedidos y total en 1. Después publiqué un `.CHECKSUM` que no coincide y no saltó nada, con o sin la opción. Un diario del plan en la misma situación sí lanza `ChecksumMismatch`.
- **Qué no se pierde:** la integridad del zip (CRC, un solo CSV, topes), la validación de `parse_klines`, la cuarentena y el `CandleConflict`.
- **Hay un precedente sin la opción:** los diarios de cola sin `.CHECKSUM` dejan de visitarse cuando el mes cierra y el plan pasa al mensual. Ahí el mensual verificado cubre los mismos minutos y una diferencia daría `CandleConflict`. En un día completado no hay otro archivo que lo cubra, así que este caso es algo más débil.
- **Tamaño:** bajo. Hace falta un 404 exacto del `.CHECKSUM` con el zip publicado; un error de red o 5xx no degrada. El diseño dice que los cinco días tienen su `.CHECKSUM`, así que hoy no debería dispararse. Peor caso: 1.440 velas de research por día que no se re-chequean nunca.
- **Para la corrida:** si algún diario de completado sale con "sin .CHECKSUM publicado", anotar el nombre en ese momento. Después se recupera con `SELECT venue, symbol, filename FROM ingest_log WHERE checksum_verified = 0`.
- **Arreglo, en paso propio:** re-verificar desde `ingest_log` y no desde el plan (las filas de la serie con `checksum_verified = 0` no visitadas en la corrida). Cubre también el precedente, pero cambia el comportamiento por defecto. Más barato: que la línea del total nombre los archivos.

**D3. Ningún test fija que un `DumpFormatError` o un `FetchError` en un diario de completado se propague.**
- Una mutación que los traga dentro de `complete_month` sobrevive a los tres archivos de test.
- El comportamiento real es correcto (lo probé, ver VERIFICADO punto 2). Faltan dos tests cortos, al lado de los de checksum y conflicto.

**D4. Menores.**
- El recorte `lo <= day < hi` de `complete_month` es inalcanzable: un mensual del plan siempre cae entero en `[since, end)`. Sacarlo no rompe ningún test. Es inofensivo.
- `skipped_cached` suma los diarios de completado que se revisitan (un diario vacío cuyo día sigue sin velas). Es cosmético.
- El diseño dice que los tests van "contra el servidor de loopback"; los nuevos usan `FakeHttp`, como el resto de los de `sync`. Es aceptable porque el commit no agrega código de red.
- Un diario de completado verificado pero con formato roto queda en disco y corta la serie en cada corrida con la opción. Es el comportamiento que ya tenía cualquier archivo verificado.

## VERIFICADO

1. **No se relaja ninguna validación de la descarga.**
   - `complete_month` no llama a `http`: pasa por el mismo `ingest`, y de ahí a `fetch_dump`, `parse_klines`, `insert_candles` y `_log_ingest`.
   - Host, `_check_url`, `_NoRedirect`, topes, deadline y manejo de zips no están en el diff. A23 y A24 siguen cerrados en `_csv_member`.
   - Ningún dato de afuera llega a una URL ni a una ruta. Los días salen de aritmética de calendario; la base solo decide cuáles de esos días se piden. Cada `DumpRef` diario se revalida al construirse.
2. **Errores.** Probé seis casos en un diario de completado por `sync_universe`: formato roto con y sin `.CHECKSUM`, `FetchError` en el zip y en el `.CHECKSUM`, algo que no es zip, y checksum que no coincide.
   - En todos la serie falla con su tipo, el diario no queda en `ingest_log`, su día queda sin velas y el diario anterior queda ingerido.
   - El zip sin verificar no queda en disco.
   - El 404 queda en `missing_404` y se reintenta. `CandleConflict` hace rollback y solo deja el mensual.
3. **`.CHECKSUM` ausente:** ver D2.
4. **Cantidad de pedidos.**
   - Son 2 GET por día entero vacío, en serie. Medí 62 en un mes con 30 días vacíos; la corrida siguiente hizo 0 si se ingirieron y 60 si estaban en 404.
   - Estimación para hoy: unos 100 GET extra (20 de los diez diarios de SOL y XRP, 82 de D1).
   - Techo absurdo, con todos los mensuales vacíos: unos 45.000.
   - No hay bucle sin fin: las listas son finitas y cualquier error que no sea 404 corta la serie sin reintentar en tormenta.
   - En SQLite es una búsqueda de índice por día de cada mensual ingerido: medí 730 para 24 meses, y estimo unas 22.000 en el universo real. No medí el tiempo contra la base real.
5. **SQL de `days_with_candles`** (`candles.py` 345-374): parametrizado. El único valor interpolado es la constante `BASE_TF`, igual que en `_INSERT_SQL`. Usa el índice de la clave primaria.
6. **Salida del CLI:** lo nuevo es un conteo y `completado con diario: <archivo>`. No imprime URLs ni cuerpos. Las fallas siguen pasando por `redact_urls`.
7. **Con la opción apagada, `sync` hace lo de antes.**
   - Corrí el CLI en cuatro escenarios, dos corridas cada uno, contra el árbol de `f5507bc~1` y el de `f5507bc`: pedidos, salida, `ingest_log`, velas y disco salieron idénticos byte a byte.
   - Sin la opción hay cero consultas de día.
   - Los tests previos no se tocaron; el diff de tests solo agrega.
   - Las cuatro mutaciones que encienden la opción por defecto mueren.
8. **Mutaciones** en copia aislada: mueren 9 de 11. Sobreviven la de D3 y la del recorte inalcanzable de D4.
9. **Secretos:** el índice de git solo tiene `.env.example`. `/data/`, `*.db`, `*.zip` y `*.CHECKSUM` siguen ignorados.

## Fuera del diff

- Durante la revisión HEAD pasó a `2d680da` ("docs: relevo antes de las corridas..."); no lo hice yo. Toca `.gitignore` (agrega `/PROMPT_RELEVO.md`, no des-ignora nada), un skill y `PROMPT_RELEVO_NUBE.md`. `src`, `tests` y `config` siguen idénticos a `f5507bc`, así que las sondas corrieron sobre el código revisado.

## Qué corrí

- Los tres archivos de test con el comando indicado: 285 pasaron, sin fallas. El código de salida 0 lo vi en la copia de control, no en esa corrida.
- Sondas con Fetcher falso y bases temporales, la comparación viejo contra nuevo y las 11 mutaciones sobre una copia sin `.git`. Los scripts quedaron en la carpeta temporal de la sesión (`scratchpad/gate_2c/work/`); los temporales los borré.
- No corrí: la suite completa, nada contra la red, nada contra `data/`, ni ruff. No modifiqué ningún archivo del repo.

**Confianza: ALTA** en lo verificado y en D1 a D3 (reproducidos). **MEDIA** en el pronóstico de la corrida real, que sale de la documentación y no de `market.db` ni de Data Vision.

---

Transcripto por el PM el 2026-10-08, textual salvo la ruta completa de la carpeta temporal del gate (abreviada). El "2d680da" de "Fuera del diff" es el commit de relevo del PM.
