Actuá como PM (orquestador) del proyecto `sr-aurum` siguiendo
`docs/ORQUESTADOR_FASES.md`. Leelo completo (las secciones 8 y 9 son nuevas), y
leé `CLAUDE.md` completo antes de hacer nada: es la ley del proyecto.

Seguís el **research exploratorio**, que va entre la Fase 1 (cerrada) y la
Fase 2. El plan está aprobado y commiteado. **Todavía no se escribió código.**
Tu trabajo es la construcción, por tandas en paralelo, empezando por la tanda 0.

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

Relevo escrito el 2026-10-07.

## Estado al arrancar (verificalo vos, no confíes en esto a ciegas)

- Rama `exploratorio-post_fase_1` (`git branch --show-current`). Tiene que
  estar igual que `origin/exploratorio-post_fase_1`.
- `main` tiene la Fase 1 mergeada (`aee52e6`). Encima, en esta rama, hay tres
  commits de documentos (`git log --oneline -5`): la propuesta, el plan v0.1 con
  el primer reporte del validador, y el plan aprobado (v0.5) con el segundo
  reporte, el protocolo y los skills.
- Código: el de la Fase 1, sin cambios. 1237 tests.
- No hay ningún agente corriendo ni trabajo a medias.

## Primero: armar el entorno y confirmar que la suite da verde

Igual que el CI (`.github/workflows/tests.yml`), con Python 3.13:

```bash
python -m pip install --upgrade pip
pip install -r requirements.lock
pip install -e . --no-deps
ruff check . && ruff format --check .
pytest -p no:cacheprovider
```

Tienen que dar **1237 tests verdes** y `ruff` limpio **antes de tocar nada**.
Si no dan, pará y reportá: no arregles el entorno improvisando versiones. El
lock existe para que una suite verde signifique lo mismo en todos lados.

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

## Qué hacer, en orden

1. Armar el entorno y confirmar la suite (arriba).
2. Verificar el estado y decírselo a Santi en pocas líneas.
3. Lanzar la **tanda 0** según la sección 6.1 del plan y la sección 8 del
   protocolo: cuatro frentes en paralelo, cada agente en su worktree.

   | Frente | Paso | Qué es |
   |---|---|---|
   | S. Sello | 1 | Sella el holdout. **Se integra primero** |
   | P. Posición | 1b | La pieza base del simulador: costos, lados, funding, equity |
   | C. Schema | 5 | La configuración acepta largo y corto |
   | B. Datos | 2 | Fechas nuevas de SOL y XRP, series externas nuevas y relleno hacia atrás del funding |

4. Integrar a la rama de a un commit, con `cherry-pick`, suite completa verde y
   `ruff` después de cada uno.
5. `security-reviewer` sobre el commit integrado del frente B (toca código de
   red). Transcribí su reporte, textual, a
   `docs/reportes_agentes/security-reviewer/` y commitealo.
6. Con el permiso de push de Santi: subir la rama.
7. **Frenar.** Reporte de la tanda y esperar a Santi. No sigas con la tanda 1
   salvo que él lo haya autorizado explícitamente en este chat.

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

- **Qué trae este entorno de nube**: versión de Python, si hay red para `pip`,
  si existen ruedas de TA-Lib. Por eso el primer paso es instalar y correr la
  suite.
- Los `since` nuevos de SOL (2021-03-01) y XRP (2020-09-01) salen de fechas de
  listado puestas de memoria. Se confirman al descargar, en la PC.
- Que FRED sirva `SP500`, `DTB3` y `CPIAUCSL`: no había red al planificar.
- Los nombres y firmas de los contratos de la sección 2.1 los propuso el
  planificador. El validador revisó signos y unidades, no la arquitectura: eso
  le toca al `design-reviewer` al cerrar la tanda 1.
- El protocolo de trabajo en paralelo (sección 8) se usa por primera vez en
  esta tanda. Si algo de ahí no funciona como está escrito, anotalo.
