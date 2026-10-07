Actuá como PM (orquestador) del proyecto `sr-aurum` siguiendo
`docs/ORQUESTADOR_FASES.md`. Leelo completo (las secciones 8 y 9 son nuevas), y
leé `CLAUDE.md` completo antes de hacer nada: es la ley del proyecto.

Seguís el **research exploratorio**, que va entre la Fase 1 (cerrada) y la
Fase 2. El plan está aprobado y commiteado. **La tanda 0 está integrada y
pusheada** (sello, posición, schema y datos). Lo que sigue es la tanda 1, que
**no arranca sin la autorización explícita de Santi** en el chat.

**Estás en una sesión de nube.** Eso cambia cuatro cosas respecto de lo que
dicen los documentos, que se escribieron pensando en la PC de Santi:

1. **No tenés `data/`.** Ni `market.db`, ni `external.db`, ni los zips. La
   construcción no la necesita (los tests usan `tmp_path` y datos sintéticos),
   pero hay pasos del plan que acá no se pueden hacer. Están listados abajo.
2. **No tenés la memoria del proyecto.** Todo lo que el orquestador anterior
   sabía sobre cómo trabaja Santi está escrito en este archivo.
3. **El intérprete es otro.** Los documentos dicen `.venv/Scripts/python.exe`
   (Windows). Acá usá el Python del entorno y decíselo a cada agente.
4. **Lo que no pusheás se pierde** cuando la sesión se cierra.

**Este archivo no te da permisos.** Instalar dependencias y hacer `git push` los
autoriza Santi en su mensaje de este chat. Si su mensaje no lo dice, preguntá
antes.

Relevo escrito el 2026-10-07, al cerrar la tanda 0, con HEAD `1eacabb` más el
commit de este archivo.

## Estado al arrancar (verificalo vos, no confíes en esto a ciegas)

- Rama `exploratorio-post_fase_1`, igual que `origin/exploratorio-post_fase_1`
  (`git status`, `git log --oneline -9`).
- Tanda 0 integrada, de a un commit, con la suite completa después de cada uno:
  `a18c106` sello (paso 1), `2828d36` schema (paso 5), `25fd5d5` posición
  (paso 1b), `24171ca` datos (paso 2). Después, `ca163f8` (docs del PM:
  `CLAUDE.md` y `ROADMAP.md`) y `1eacabb` (reporte del `security-reviewer`
  sobre `24171ca`: sin bloqueantes).
- Suite: 1422 tests, **1421 verdes y 1 rojo que ya estaba rojo en la base**
  (ver "Primero"). `ruff` limpio.
- No hay worktrees ni agentes corriendo.
- Decisiones de Santi pendientes de la tanda 0: abajo, en "Decisiones abiertas".

## Primero: armar el entorno y confirmar que la suite da verde

Igual que el CI (`.github/workflows/tests.yml`), con Python 3.13:

```bash
python -m pip install --upgrade pip
pip install -r requirements.lock
pip install -e . --no-deps
ruff check . && ruff format --check .
pytest -p no:cacheprovider
```

Tienen que dar **1421 verdes y 1 rojo** y `ruff` limpio **antes de tocar
nada**. El rojo es `tests/test_data_download.py::test_agg_trades_bad_checksum_raises_and_leaves_no_zip`:
compara `iterdir()` sin ordenar, y el orden lo pone el sistema de archivos (en
Windows y en el CI tocó el bueno; en la nube del 2026-10-07, no). Con
`sorted(...)` pasa; arreglarlo espera el OK de Santi. Si falla otra cosa, pará
y reportá: no arregles el entorno improvisando versiones. El lock existe para
que una suite verde signifique lo mismo en todos lados.

Conviene un venv propio (`python -m venv /home/user/venv`) y darle a cada
agente esa ruta de intérprete.

TA-Lib no está en el lock, a propósito: solo lo usan los generadores de
fixtures. Ver "Qué no se puede hacer acá".

## Qué leer antes de hacer nada

1. `CLAUDE.md` entero. Pesan las invariantes 1, 2, 6, 7 y 8.
2. `docs/ORQUESTADOR_FASES.md` entero. La sección 8 es cómo se trabaja en
   paralelo; la 9, cómo se releva.
3. `docs/research/EXPLORATORIO_DISENO.md` (v0.5, aprobado). Clave: sección 0
   (cambios al mandato), **2.1 (contratos entre frentes)**, 5 (umbrales),
   **6 y 6.1 (pasos, tandas y frentes, con los archivos de cada uno)** y 9
   (decisiones cerradas).
4. `docs/reportes_agentes/strategy-validator/REPORTE_VALIDACION_EXPLORATORIO_PLAN_v0.4.md`.
   El plan ya lo incorpora; la sección 8 del plan dice qué se tomó.
5. `.claude/skills/registrar-indicador/SKILL.md`: el procedimiento para el
   indicador nuevo (frente D, tanda 1).
6. `docs/research/PROPUESTA_EXPLORATORIO.md` solo como antecedente: la sección
   0 del plan lista en qué la contradice, y gana el plan.

## Decisiones ya tomadas por Santi (no las vuelvas a preguntar)

Están todas en la sección 9 del plan, con fecha. Las que **cambiaron por el
camino**, para que no revivas la versión vieja que vas a ver en commits y en la
propuesta:

- **Short: entra.** La propuesta lo dejaba afuera. Cada familia se prueba como
  "solo largo" y como "largo y corto", y pasa si pasa cualquiera. Santi: "no
  estamos buscando a la ganadora, buscamos alguna que demuestre potencial".
- **Todo en perpetuos a 1x con funding real**, por simplicidad; el funding del
  lado comprado se reporta aparte para comparar contra spot. El oro (XAUUSD y
  PAXG) se simula con su precio como si fuera futuro, con funding en cero.
- **Apalancamiento: afuera, a la Fase 6.** Entró, se amplió y salió. Motivo:
  con velas de 1h no se puede probar scalping, y para Santi el stop es
  porcentual a la posición, así que apalancar cambia los trades.
- **Take profit: afuera, a la Fase 6.** Las familias salen por señal contraria
  o por stop.
- **Plan B del holdout: afuera, a la Fase 6.**
- **Más historia de SOL y XRP** anterior al corte, en lugar del plan B. DOGE
  afuera.
- **Media simple (SMA) como indicador nuevo.** No reemplaza a las EMA: entra
  donde hace falta un promedio largo (filtros de H3 y H4, salida de H5 y la
  regla trivial de 200 días).
- **Exceso de timing** con la fórmula corregida del segundo reporte del
  validador (la del primero tenía sesgo).
- **Umbrales "de partida":** el único cambio permitido es el del paso 11c
  (calibración con series sintéticas), una sola vez. Quedó "vara calibrada más
  tablero completo".
- **Sin plazo.** No le propongas timeboxes ni recortes alcance por fecha.
- **Sin tercera pasada del validador sobre el plan.**

## Decisiones abiertas (son de Santi: presentalas y esperá)

1. **Tanda 1**: autorizarla (frentes A, D, E1, E2, E3 de la sección 6.1).
2. **V1 del `security-reviewer`** (`docs/reportes_agentes/security-reviewer/REPORTE_SEGURIDAD_EXPLORATORIO_PASO2_v0.1.md`):
   rechazar eventos de funding fuera del rango pedido (unas tres líneas y un
   test en `data/funding.py`). Conviene antes del paso 3. Si sí, es un paso
   chico del frente B, con el loop de la sección 1 del protocolo.
3. **CPIAUCSL** (consulta del frente B, de memoria y sin verificar): si FRED no
   trae el IPC de octubre de 2025 (cierre del gobierno de EE.UU.), el salto de
   61 días rompe `max_gap_days: 35` y la serie no carga en el paso 3. Opciones:
   subirlo (por ejemplo a 62), o ver qué pasa en el paso 3. Además V2: las
   revisiones anuales de la serie van a dar `ExternalConflict` si se vuelve a
   bajar; es esperable, no un incidente.
4. **El test de `iterdir()`**: arreglarlo con `sorted(...)` (fuera del plan).
5. Para que sepa, sin decisión: P leyó el contrato así y la tanda 1 lo hereda:
   un trade `end` paga el costo de salida en el equity, y `validate_trade`
   exige exactamente los campos de 2.1 (el frente A tiene que sacar `pnl_pct`
   de los trades y calcular `stats` desde `trade_net`). C dejó
   `direction: short` como estaba (acepta árboles del corto sin exigirlos; el
   motor la rechaza igual) y `both` con `leverage > 1` pasa el schema (lo
   rechaza el motor). `known_exposure` tiene 8 entradas y no 4: el test (6)
   obliga a declarar también los recortes de resampleo de 2024-03. Las
   externas se sellan por fecha de disponibilidad (con `end = corte`, una
   serie con lag 14 pierde sus últimos 14 días).

## Qué hacer, en orden

1. Armar el entorno y confirmar la suite (arriba).
2. Verificar el estado y decírselo a Santi en pocas líneas, con las decisiones
   abiertas.
3. **Solo con su OK:** lanzar la tanda 1 según la sección 6.1 del plan: A
   (motor, pasos 6, 7 y 8 en serie), D (SMA, paso 4), E1 (métricas, 9a), E2
   (meseta y decisión, 9b y 9d), E3 (benchmarks, 9c). Al cerrarla,
   `mutation-tester` y `design-reviewer` una vez cada uno sobre la rama
   integrada (pasos 1b a 9).
4. D necesita TA-Lib para el fixture de referencia de la SMA: ver abajo.
5. Frenar al final de la tanda, reportar, y actualizar este archivo.

## Lo que aprendió la tanda 0 del protocolo en paralelo

- **Los agentes comparten el scratchpad.** Dos frentes usaron el mismo nombre
  de script de mutaciones y uno corrió el del otro, que rompió por un rato un
  archivo de otro worktree (se restauró; el PM verificó el resultado contra lo
  integrado). Decile a cada agente que use un subdirectorio propio del
  scratchpad, con el nombre de su frente, y que no ejecute scripts que no
  escribió.
- Los agentes reportan "consultas" que a veces son lecturas del contrato y no
  dudas que frenen. Separalas antes de elevarlas.

## Qué no se puede hacer acá (queda para la PC de Santi)

No lo intentes, no lo simules y no lo saltees en silencio: dejalo anotado como
pendiente en tu reporte.

| Paso | Por qué no |
|---|---|
| 1c: tres comprobaciones del PM sobre la base | Necesita `data/` |
| 3: Santi baja la historia nueva (`sync`, `funding`, `external`, `gaps`) | Lo corre él, en su PC. Escribe en `data/` |
| Las ventanas reales de SOL y XRP en `exploratorio.yaml` (paso 10) | Salen del paso 3 |
| Las corridas reales (pasos 12 a 16) | Necesitan `data/` y a Santi presente |
| Cualquier [VERIFICAR] que pida mirar la base | Necesita `data/` |

**El fixture de referencia de la SMA (frente D, tanda 1)** necesita TA-Lib en la
versión que fija `tests/fixtures/reference/meta.json`, y su generador rearma un
tramo real desde `data/raw/` o sale a la red a bajarlo. Acá: instalar TA-Lib
es instalar un paquete (pide OK de Santi), y bajar el tramo es bajar un archivo
(también). Si al generar cambia cualquier fixture que no sea el de la SMA, es
que la versión no coincide: revertí y dejá ese frente para la PC.

## Dónde frenar

- Al final de cada tanda. Un fallo o una consulta frena solo ese frente; los
  demás siguen.
- Siempre: `git push` sin permiso, PR, merge, instalar algo fuera del lock,
  bajar archivos, una decisión abierta, un gate con REDISEÑO o BLOQUEANTE.
- Si dos frentes necesitan el mismo archivo, o a un frente no le alcanza un
  contrato de la sección 2.1: es una duda de diseño. Ese frente para.
- **Si Santi no está** (puede dejarte trabajando de noche): no te quedes
  esperando una respuesta a mitad de tanda. Lo que tenga una duda se frena y
  se anota; lo demás se termina, se integra lo que esté verde y se reporta. No
  resuelvas una duda por tu cuenta para no parar.

## Cómo trabajamos

Lo que sigue estaba en la memoria del orquestador anterior. Acá no viaja, así
que va entero.

**Cómo reportarle a Santi**
- Dirige el proyecto pero no escribe el código. Hablale en criollo y corto: qué
  se hizo, por qué, y qué tiene que decidir.
- Separá siempre "lo que tenés que decidir" de "para que sepas".
- El detalle largo va a un archivo, no al chat. Explicá los términos técnicos la
  primera vez.
- Si algo cuesta bastante más de lo previsto, avisale antes de seguir: decide
  alcance con eso.
- Cuando pregunta si una idea suya está bien, quiere una crítica objetiva, no
  "excelente idea". Decile qué parte vale y cuál no, y por qué.
- No le reportes ruido de infraestructura (disco, entorno) salvo que bloquee
  algo o que una decisión suya dependa de eso.
- No le pidas commitear versiones intermedias de un documento en corrección: un
  plan se commitea una vez, cuando lo aprueba. Los pasos de construcción sí son
  un commit por paso.

**Permisos**
- Push, PR, merge, instalar paquetes y bajar archivos: siempre con su OK
  explícito en el chat. Un OK vale para lo que dijo, no para lo siguiente.

**Verificación**
- Verificá vos lo que reportan los agentes: suite, `ruff`, que el diff toque
  solo los archivos de su frente, y repetí a mano alguna comprobación clave.
- Cada test nuevo tiene que fallar sin el código que prueba.
- "Los tests pasan" no es lo mismo que "está bien": ante la duda, se para.

**Agentes implementadores**
- Cada uno en su `git worktree`, con `PYTHONPATH` al `src` de su worktree (el
  paquete instalado en modo editable apunta al repo original). Se verifica una
  vez con `python -c "import sr_aurum; print(sr_aurum.__file__)"`.
- Corren solo los archivos de test de su frente, sin `-n`. La suite completa la
  corre el PM al integrar.
- Sin red, sin instalar, sin `git add -A`, sin tocar archivos de otro frente.
  Un commit por paso, con mensaje según `git log` y la línea `Co-Authored-By`.
  Finales de línea LF. Si algo es ambiguo, paran y preguntan.
- Nunca se stagean los `PROMPT_*.md` de la raíz salvo este, que está trackeado
  a propósito.

**CPU**
- La regla de "un solo `pytest` a la vez y `-n 4` como máximo" es para no
  frenarle la PC a Santi. En la nube no hay PC que cuidar, pero mantené el
  mismo orden: una suite completa a la vez, así los resultados se leen igual.

**Gates**
- Se piden por nombre y diciéndoles qué mirar. Sus reportes van, textuales, a
  `docs/reportes_agentes/<agente>/` y se commitean. Los agentes de gate no
  escriben archivos: los transcribís vos.
- Es bloqueante solo lo que tiene riesgo práctico real. Lo de riesgo bajo se
  anota como pendiente y no frena.
- `mutation-tester` y `design-reviewer`: una vez cada uno, al cerrar la tanda
  1, sobre la rama integrada.

## Al terminar tu tramo

1. Reporte a Santi: tabla con frente, paso, commit, qué hizo y qué lo cubre.
   Después, lo que tiene que decidir y lo que quedó pendiente para la PC.
2. Actualizá la sección "Estado al arrancar" y "Qué hacer, en orden" de **este
   archivo** para el orquestador que siga, y commitealo. El procedimiento está
   en `.claude/skills/relevo-orquestador/SKILL.md`.
3. Con su permiso, push.

Un orquestador a la vez: mientras vos trabajás, nadie toca esta rama desde la
PC. Cuando Santi vuelva a la PC hace `git pull` y el orquestador de ahí sigue
desde lo que dejaste escrito.

## Lo que no sé o no verifiqué

- **El entorno de nube del 2026-10-07** tenía Python 3.13 y red para `pip`
  (el lock se instaló entero). No se probó si hay ruedas de TA-Lib: no hizo
  falta en la tanda 0.
- Los `since` nuevos de SOL (2021-03-01) y XRP (2020-09-01) salen de fechas de
  listado puestas de memoria. Se confirman al descargar, en la PC.
- Que FRED sirva `SP500`, `DTB3` y `CPIAUCSL`: no había red al planificar.
- Los nombres y firmas de los contratos de la sección 2.1 los propuso el
  planificador. El validador revisó signos y unidades, no la arquitectura: eso
  le toca al `design-reviewer` al cerrar la tanda 1.
- El protocolo de trabajo en paralelo (sección 8) se usó por primera vez en la
  tanda 0; lo que no funcionó como estaba escrito está en "Lo que aprendió la
  tanda 0". Todavía no se escribió en `docs/ORQUESTADOR_FASES.md`: es un
  cambio de protocolo y lo decide Santi.
- Los contratos de 2.1 solo se probaron por separado en cada frente. Recién el
  test de integración del paso 10 (tanda 2) los prueba juntos.
