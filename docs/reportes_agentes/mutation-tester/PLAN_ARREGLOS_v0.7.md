# Plan de arreglos del mutation-tester v0.7

Estado: **ejecutado el 2026-10-05.** Los tres lotes estan commiteados
(`8e032af` a `e8b4dd3`, 10 commits, solo tests; `src/` sin cambios; 1237 tests).
Los 36 sobrevivientes y H0 quedaron cerrados, ninguno equivalente. Falta la
pasada corta del mutation-tester sobre estos commits (v0.8) y, si no trae
bloqueantes, el permiso de Santi para el push y el PR.
Fuente: `REPORTE_MUTACION_FASE1_v0.7.md` (mismo directorio), contra `993739e`.
Rama `Fase_1-Datos`, sin push.

Todo es trabajo de tests: el codigo de produccion se comporta bien en los 36
sobrevivientes. Si un arreglo exigiera tocar `src/`, el agente para y consulta.

## Reglas para todos los lotes

- Leer `CLAUDE.md` y la seccion del reporte que corresponde al lote (mutacion,
  demostracion y "test que falta" de cada ID).
- Interprete: `.venv/Scripts/python.exe`. **CPU limitada:** `pytest -n 4 --dist
  loadfile` como maximo, un solo pytest a la vez (Santi usa la maquina).
- Sin red, sin instalar nada, sin tocar `data/`.
- Por cada ID: el test nuevo tiene que FALLAR con la mutacion del reporte
  aplicada a mano en `src/` y pasar al revertirla (`git diff --quiet -- src`).
- Un commit por lote (o por grupo si el lote es grande), suite completa verde,
  `ruff check` y `ruff format --check` limpios, mensaje segun `git log` que
  nombre los IDs, con la linea `Co-Authored-By`.
- Stagear solo los archivos propios. Nunca `PROMPT_ORQUESTADOR.md` ni
  `docs/research/PROPUESTA_EXPLORATORIO.md`.
- Los lotes van EN SERIE (comparten archivos de test): 1, despues 2, despues 3.

## Lote 1: test intermitente (H0)

`test_sync_reports_progress_one_line_per_file` falla ~3% de las corridas: regenera
el zip y `writestr` guarda la hora local (resolucion de 2 s), asi que el sha
cambia.

- Que `_zip` (helper de tests) fije `date_time` con un `ZipInfo`, para que todo
  zip de prueba sea determinista; y que ese test calcule el `.CHECKSUM` sobre el
  zip ya publicado.
- Verificacion: generar el mismo zip dos veces con 2,1 s de diferencia da los
  mismos bytes; correr ese test 50 veces seguidas, todas verdes.
- Revisar si otros tests regeneran zips con el mismo problema.

## Lote 2: los 5 bloqueantes

| ID | Test que falta |
|---|---|
| F7 | `fetch_dump` con un zip valido pero distinto en disco, sin `.CHECKSUM` local, y un servidor que publica zip y `.CHECKSUM`: se vuelve a pedir el zip, en disco queda el publicado y el sha devuelto es el del archivo en disco. |
| R7 | Dos diarios de una serie sin `.CHECKSUM`; se publica el de uno. `checksum_verified` por archivo (1 y 0), `count_unverified == 1`, la corrida siguiente sigue listando el otro. Un segundo par en otra serie para fijar `venue` y `symbol` del `WHERE`. |
| G1, G2, G6 | **Rediseño de los tests de `gaps.quarantine_known_gaps`**: tests propios de la funcion, con la propiedad "la union de los `KnownGap` devueltos es exactamente el conjunto de minutos en cuarentena, y cada uno es un tramo maximo de minutos consecutivos" (hypothesis sobre conjuntos chicos, mas casos fijos `{2}`, `{2,3}`, `{2,9}`, `{2,3,9}`). En `summarize_gaps`: un minuto faltante justo antes de uno en cuarentena, uno justo despues, y un tramo faltante entre dos en cuarentena quedan SIN explicar. |
| K7 | En `test_a_structural_error_still_fails_the_whole_file`: fila con `open_time` en µs y `close_time` en ms, y la inversa, entre filas validas: `DumpFormatError` y nada escrito. |
| CA7b, CA7c | `insert_quarantine` dos veces con la misma clave dentro de una transaccion: `sqlite3.IntegrityError` y la fila guardada es la primera. |

Al cerrar el lote: re-correr `python -m sr_aurum.data gaps` (solo lectura) y
confirmar que la base real sigue en 51 explicados y 0 sin explicar.

## Lote 3: los 28 "vale la pena"

Un commit por grupo. El detalle de cada ID esta en la seccion homonima del reporte.

| Grupo | IDs | Archivo de tests principal |
|---|---|---|
| Seguridad de mensajes | D7, D9, D19, D21, CL3 | `test_data_download.py`, `test_data_paxg.py` |
| Zips | Z4, Z7, Z9, Z14, Z15 | `test_data_download.py` |
| Migraciones | E6, E7, E8 | `test_persistence.py` |
| PAXG | P1, P1b, P2, P7 | `test_data_paxg.py` |
| CLI | CL6, CL8, CL10 | `test_data_cli.py`, `test_data_paxg.py` |
| ADX con velas planas | AX5, AX9 | `test_indicator_reference.py` |
| Resto | F8, F9, K10, D11, D24, A4c | `test_data_download.py` |

Si un ID resulta equivalente al mirarlo de cerca, se documenta con su
demostracion en vez de forzar un test.

## Despues de los tres lotes

1. El PM verifica cada commit (suite, ruff, alcance) y re-ejecuta a mano al
   menos una mutacion por lote.
2. Pasada corta del `mutation-tester` solo sobre lo que cambio (los IDs de este
   plan), con `-n 4`.
3. Si no hay bloqueantes: pedir permiso a Santi para el push y el PR de la
   Fase 1 (merge `--no-ff`, sin squash).
