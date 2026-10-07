Actuá como PM (orquestador) del proyecto `sr-aurum` siguiendo
`docs/ORQUESTADOR_FASES.md`. Leelo completo (las secciones 8 y 9 son nuevas), y
leé `CLAUDE.md` completo antes de hacer nada: es la ley del proyecto.

Seguís el **research exploratorio**, que va entre la Fase 1 (cerrada) y la
Fase 2. El plan está aprobado y commiteado. **Las tandas 0 y 1 están integradas
y pusheadas.** Lo que sigue es terminar el **paso 9e** (arreglos de la tanda 1),
cuyo plan Santi ya aprobó, y después las tandas 2 y 3. Santi lo autoriza en su
mensaje de este chat.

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

Relevo actualizado el 2026-10-07 desde la PC de Santi, con el plan del 9e
aprobado y el 9e empezado (lo chico). El HEAD es el commit de este archivo.

## Estado al arrancar (verificalo vos, no confíes en esto a ciegas)

- Rama `exploratorio-post_fase_1`, igual que `origin/exploratorio-post_fase_1`
  (`git status`, `git log --oneline -25`).
- Tandas 0 y 1 integradas, un commit por paso, suite completa después de cada
  uno. Tanda 1: `7577e50` (V1), `75b17be` (test de iterdir), `b724a64` (SMA),
  `bb163fd` (9b), `435fa16` (9c, sin `compound_discount_rate`), `1956a6b`,
  `2eb1ad7` y `b483355` (motor, pasos 6, 7 y 8), `f714ba8` (9d), `117582a` (9a,
  sin `deflated_sharpe`). Gates de la tanda 1 commiteados en
  `docs/reportes_agentes/` (security v0.2, design, mutation).
- **La tanda 2 NO arrancó**: el `design-reviewer` dio tres BLOQUEANTES (sin
  REDISEÑO) al cerrar la tanda 1. El arreglo es el paso 9e, y su plan,
  `docs/research/exploratorio/PLAN_ARREGLOS_TANDA1.md`, **está aprobado**
  (`0589219`): las respuestas de Santi están en sus secciones 0 y 6. En corto:
  B1 opción A (catálogo único, con la excepción para tocar
  `tests/helpers_backtest.py`), B2 opción B (`timing_excess` arma la pasiva,
  cambia su firma; "eventos aplicados" son los de la ventana), B3 aprobado,
  mejoras a, b, d, e, f y g. **El stop con toque exacto NO se arregla** (Santi
  cambió esa decisión: es despreciable, deuda para la Fase 4) y la mejora c
  queda para la Fase 4.
- **Hecho del 9e y de los pendientes de la PC** (2026-10-07, en la PC):
  fixture de TA-Lib de la SMA (`0c4b71c`), `deflated_sharpe` (`bca422e`),
  paso 1c (`004ac7b`, resultado en la sección 10 del plan),
  `compound_discount_rate` (`4bbbfc4`) y las mejoras e, f y g (`ff9850e`).
  Cada commit se integró con la suite completa y `ruff`.
- **Falta del 9e**: B1, B2 y las mejoras a, b y d (frente A'), y B3 (frente
  E'). Ver "Qué hacer, en orden".
- Lecturas del contrato de lo integrado: `compound_discount_rate` da
  `ValueError` con serie vacía, valores no finitos o índice no creciente, y con
  una sola fila devuelve `[1.0]`; `deflated_sharpe` también da `ValueError` si
  el denominador es NaN.
- Suite: **1765 verdes, sin rojos.** `ruff` limpio. Si en la raíz hay una
  carpeta `.claude/worktrees/`, `ruff check .` la recorre: usá
  `--exclude .claude/worktrees` o borrá los worktrees viejos.
- No hay worktrees ni agentes corriendo.

## Primero: armar el entorno y confirmar que la suite da verde

Igual que el CI (`.github/workflows/tests.yml`), con Python 3.13:

```bash
python -m pip install --upgrade pip
pip install -r requirements.lock
pip install -e . --no-deps
ruff check . && ruff format --check .
pytest -p no:cacheprovider
```

Tienen que dar **1765 verdes, sin rojos**, y `ruff` limpio **antes de tocar
nada**. Si falla otra cosa, pará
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

## Decisiones de Santi del 2026-10-07, después de la tanda 0

Escritas en `docs/research/EXPLORATORIO_DISENO.md`, al final de la sección 6.1
("Ajustes de construcción"). En corto: el arreglo V1 y el test de `iterdir`
entran como paso chico del frente B en la tanda 1; el fixture de TA-Lib de la
SMA y las ventanas de SOL y XRP se hacen en la PC; el PM elige modelo y
exigencia por agente.

## Pendientes para la PC de Santi (checklist; no dependen de su memoria)

En orden. El orquestador de la PC los tiene que proponer apenas arranque.

1. `git pull` de `exploratorio-post_fase_1`.
2. ~~**Paso 1c**~~: **hecho el 2026-10-07 en la PC.** Resultado en la sección
   10 del plan: el oro tiene apertura real desde 1975 (hasta 1974 hay días
   planos, se declara), WTI es la única serie con precio no positivo, y una
   carga de BTC perp tarda 22 s con un pico de 1,7 GB (el runner carga los
   instrumentos de a uno).
3. **CPIAUCSL, antes del paso 3**: decidir si `max_gap_days: 35` se sube (por
   ejemplo a 62) por si FRED no trae el IPC de octubre de 2025, o si se ve en
   el paso 3. Dato de memoria del frente B, sin verificar.
4. **Paso 3**: Santi corre `python -m sr_aurum.data sync`, `funding`,
   `external` y `gaps`, con el arreglo V1 ya integrado. Un hueco sin explicar
   en lo nuevo de SOL y XRP se explica antes de seguir. Las revisiones anuales
   del IPC van a dar `ExternalConflict` en una bajada futura: esperable (V2).
5. ~~**Fixture de referencia de la SMA**~~ (paso 4): **hecho el 2026-10-07 en
   la PC** (`0c4b71c`, TA-Lib 0.8.1; solo cambiaron `sma.csv` y la entrada
   `sma` de `meta.json`). Ya no hay rojo aceptado en la suite.
6. **Ventanas de SOL y XRP** (cierre del paso 10): calcularlas con la regla de
   la sección 1.3 del plan sobre lo bajado en el paso 3, y commitearlas en
   `config/research/exploratorio.yaml`.
7. Las corridas, pasos 12 a 16, con Santi presente y después de que él
   confirme los umbrales del paso 11c.

## Para que sepa (lecturas del contrato que hereda la tanda 1)

P: un trade `end` paga el costo de salida en el equity, y `validate_trade`
exige exactamente los campos de 2.1 (el frente A tiene que sacar `pnl_pct` de
los trades y calcular `stats` desde `trade_net`). C dejó `direction: short`
como estaba (acepta árboles del corto sin exigirlos; el motor la rechaza igual)
y `both` con `leverage > 1` pasa el schema (lo rechaza el motor).
`known_exposure` tiene 8 entradas y no 4: el test (6) obliga a declarar también
los recortes de resampleo de 2024-03. Las externas se sellan por fecha de
disponibilidad (con `end = corte`, una serie con lag 14 pierde sus últimos 14
días).

## Qué hacer, en orden

1. Armar el entorno y confirmar la suite (arriba). En la PC: `git pull` y la
   suite con el `.venv`.
2. El plan del 9e ya está aprobado: no vuelvas a preguntar sus seis
   decisiones. Leé `docs/research/exploratorio/PLAN_ARREGLOS_TANDA1.md` entero.
3. Terminar el paso 9e, en dos frentes sin archivos en común, un commit por
   arreglo con la suite completa:
   - **A'** (Opus, alta): B1 (catálogo `REASONS` y `exit_fill_time`), B2
     opción B (`funding_by_candle` y la firma nueva de `timing_excess`), y las
     mejoras a (`trade_marks`), b (`stats` delega en `metrics.py`) y d. Archivos
     en la sección 5 del plan. `deflated_sharpe` ya está.
   - **E'** (Opus, media): B3 (las cuatro funciones de `decision.py`, sección
     1 del plan). `compound_discount_rate`, e, f y g ya están.
   Después, `design-reviewer` acotado sobre el 9e.
4. Sin BLOQUEANTE: tanda 2 (G sin las ventanas de SOL y XRP, H1, H2) y tanda 3
   (calibración 11c, donde se frena siempre). Santi, 2026-10-07: "las tandas 2
   y 3 quedaron bloqueadas por esto que vamos a arreglar", o sea que siguen de
   corrido cuando el 9e cierre sin BLOQUEANTE ni REDISEÑO. Confirmalo con él
   en su primer mensaje.
5. Modelo por agente (decisión de Santi, plan 6.1 "Ajustes de construcción"):
   Opus alta en lo que decide resultados, Sonnet en lo que el procedimiento ya
   resuelve. Costo de la sesión de nube del 2026-10-07 según `/usage`: ~60 USD
   (Opus ~58, Sonnet ~2,6); Santi confirmó que primero consume los créditos de
   nube y después el límite normal.
6. Los pendientes de la PC (checklist de arriba) siguen en pie y son
   independientes del 9e.

## Lo que aprendió la tanda 0 del protocolo en paralelo

- **Los agentes comparten el scratchpad.** Dos frentes usaron el mismo nombre
  de script de mutaciones y uno corrió el del otro, que rompió por un rato un
  archivo de otro worktree (se restauró; el PM verificó el resultado contra lo
  integrado). Ya es regla: `docs/ORQUESTADOR_FASES.md`, sección 8, "Una
  carpeta temporal por agente".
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
