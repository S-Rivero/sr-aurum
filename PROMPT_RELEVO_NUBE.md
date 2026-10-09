> **DESACTUALIZADO desde el 2026-10-09.** El research exploratorio ya se corrio y esta cerrado:
> resultado en `docs/research/RESULTADO_EXPLORATORIO.md` (GO reducido, con la salvedad del gate) y
> estado vigente en `CLAUDE.md`, seccion 0. No sigas los pasos de este archivo; queda como registro
> de como se construyo. Lo que sigue lo define Santi.

Actuá como PM (orquestador) del proyecto `sr-aurum` siguiendo
`docs/ORQUESTADOR_FASES.md`. Leelo completo (las secciones 8 y 9 son cómo se
trabaja en paralelo y cómo se releva), y leé `CLAUDE.md` completo antes de
hacer nada: es la ley del proyecto.

Seguís el **research exploratorio**, que va entre la Fase 1 (cerrada) y la
Fase 2. **La construcción está terminada**: tandas 0 a 3, los umbrales
confirmados por Santi, la enmienda v0.6 (dos familias nuevas) y los pendientes
D1 a D3, todo integrado. **Lo próximo depende de la PC de Santi**: la descarga
(paso 3), las ventanas de SOL y XRP y las corridas reales, con él presente.

Este archivo sirve para un orquestador de nube o de la PC. **Si estás en la
nube**, cambian cuatro cosas respecto de lo que dicen los documentos:

1. **No tenés `data/`.** Ni `market.db`, ni `external.db`, ni los zips. Hay
   pasos del plan que ahí no se pueden hacer (lista abajo).
2. **No tenés la memoria del proyecto.** Lo que hay que saber de cómo trabaja
   Santi está escrito en este archivo.
3. **El intérprete es otro.** Los documentos dicen `.venv/Scripts/python.exe`
   (Windows). En la nube, un venv propio y su ruta para cada agente.
4. **Lo que no pusheás se pierde** si la sesión se cierra o la máquina se
   recicla, y **un reinicio de la máquina mata los procesos largos** (pasó el
   2026-10-08; ver `.claude/skills/planificar-tramos/SKILL.md`).

**Este archivo no te da permisos.** Instalar dependencias y hacer `git push` los
autoriza Santi en su mensaje del chat. Si su mensaje no lo dice, preguntá antes.

Relevo actualizado el 2026-10-08 desde la PC de Santi, al cerrar la tanda de
la enmienda v0.6 y de D1 a D3. El HEAD es el commit de este archivo.

## Estado al arrancar (verificalo vos, no confíes en esto a ciegas)

- Rama `exploratorio-post_fase_1`, igual que `origin/exploratorio-post_fase_1`
  (`git status`, `git log --oneline -30`). Sin worktrees ni agentes corriendo.
- **Suite: 2055 verdes, sin rojos** (1977 al cerrar la tanda 3). `ruff` limpio (con worktrees en
  `.claude/worktrees`: `ruff check . --exclude .claude/worktrees`).
- Tandas 0 y 1: como en el relevo anterior (`git log` hasta `b3bfd4f`).
- **Paso 9e** (arreglos de la tanda 1, plan `PLAN_ARREGLOS_TANDA1.md`):
  `094a773` (B3), `06fdfd1` (B1), `3b55f43` (mejora a), `865e2a3` (B2 y d),
  `2813aa2` (mejora b), `0114dac` (docs de 2.1). Gate `design-reviewer`:
  **aprobado con pendientes** (`dd700aa`,
  `docs/reportes_agentes/design-reviewer/REPORTE_DISENO_EXPLORATORIO_PASO9E_v0.1.md`).
- **Paso 9f** (los dos pendientes de ese gate, aprobados por Santi):
  `3be45476` (`funding_events_in`), `53d9f2b` (`family_priority`), `e2efc70` (docs).
- **Tanda 2**: `fe5a9be` y `8dad6e1` (extensión de los contratos de 2.1 para
  la tanda 2, escrita por el PM antes de lanzarla), `3c761fd` y `8b81e0b`
  (paso 10, G: pre-registro sin las ventanas de SOL y XRP, y test de
  integración), `0fa197a` y `7156e83` (paso 10b: la validación cruzada opera
  desde la vela del warmup, opción A de Santi), `bfa0b65` (11a, runner),
  `8c6ecb2` (11b, reporte), `6c5eb09` (`DECISIONES_TANDA2.md`).
- **Tanda 3**: `70eb604` (11c, `scripts/exploratorio/calibrate.py` y
  `docs/research/exploratorio/CALIBRACION.md`). La corrida se cortó en 348 de
  400 caminos por un reinicio de la máquina y se completó con `--reanudar`. El
  PM comprobó que es reproducible (un camino corrido dos veces de cero da lo
  mismo que lo guardado).
- **Umbrales confirmados (2026-10-08, en la PC):** `8351889` (subcomando
  `alternativas` de `calibrate.py` y `CALIBRACION_ALTERNATIVAS.md`) y `192e664`
  (meseta del criterio 2 de 0,5 a **0,25**; "eje casi inerte" descartado). **No
  se toca ningún umbral más.**
- **Enmienda v0.6** (`e9252d1`, sección 0.1 del plan): H6 "tendencia con dos
  medias" (1h) y H7 "cruce de medias en cripto" (4h). Pasos 10c (`2ae4d13`) y
  10d (`ff1dd4a`). Son 510 corridas de descubrimiento.
- **D1 a D3** (opción (a) las tres; contratos en la "Extensión de 2.1 para D1 a
  D3"): 9g `833c3f4` (`plateau.counting_neighbors` y mediana parcial), 11d
  `1961570` (`cagr_real` en el runner), 11e `8f836b8`, 11f `0a1356a`
  (subcomando `aprobadas` del reporte), 11g `28e15b6` (columna "CAGR real"),
  11h `385aaf5` (declaraciones de la enmienda junto a la conclusión).
- **IPC:** `960e193`, `max_gap_days` de `CPIAUCSL` de 35 a 62 (FRED no tiene
  octubre de 2025).
- **Protocolo:** `31bd066`, `ORQUESTADOR_FASES.md` sección 8 con el modo de
  trabajo sin frenar por paso y las lecciones de las tandas.
- **Núcleos:** `c1229e5` (`calibrate.py --procesos` de 1 a los hilos menos
  dos, 4 por defecto; la regla del PM, en `ORQUESTADOR_FASES.md`, sección 8).
- **Ventanas de SOL y XRP:** `16b0bf3` (`chicas.inicio`: SOL 2021-03-01, XRP
  2020-09-01). El pre-registro está completo.
- **Paso 2c** (`1bfd873`, `61cd788`, `f5507bc`): `sync --completar-mensuales`
  completa con los diarios los dumps mensuales incompletos (SOL y XRP perp,
  2022-02 y 2022-04). Gate `security-reviewer` sobre `f5507bc`: **sin
  bloqueantes**, con tres pendientes chicos (D1 a D3) que decide Santi
  (`REPORTE_SEGURIDAD_EXPLORATORIO_PASO2C_v0.1.md`). El comando lo corre Santi.
- **Suite: 2055 verdes** al integrar `f5507bc`. Comprobación punta a punta del PM: el camino 7 de
  `edge_10` de la calibración, corrido de cero en la PC con el código de hoy,
  da lo guardado en el crudo de la nube (76 filas del tablero, diferencia
  máxima 4e-15) salvo el umbral del criterio 2, que es la mitad.
- El crudo de la calibración está en `data/calibracion_11c_crudo.json` de la PC
  (fuera de git; sha256 en `CALIBRACION_ALTERNATIVAS.md`).
- `71bbec9`: skill nueva `.claude/skills/planificar-tramos/` (trabajo
  supervisado y desatendido, con tiempos y despertares). Pedido de Santi.
- Verificado por el PM en cada integración: suite completa y `ruff` después de
  cada commit, diffs solo en los archivos del frente, y mutaciones a mano que
  los tests nuevos atrapan. Además, que el reporte (H2) lee el registro y los
  trades que escribe el runner (H1).

## Primero: armar el entorno y confirmar que la suite da verde

Igual que el CI (`.github/workflows/tests.yml`), con Python 3.13:

```bash
python -m pip install --upgrade pip
pip install -r requirements.lock
pip install -e . --no-deps
ruff check . && ruff format --check .
pytest -p no:cacheprovider
```

Tienen que dar **2055 verdes, sin rojos**, y `ruff` limpio **antes de tocar
nada**. Si falla otra cosa, pará
y reportá: no arregles el entorno improvisando versiones. El lock existe para
que una suite verde signifique lo mismo en todos lados.

Conviene un venv propio (`python -m venv /home/user/venv`) y darle a cada
agente esa ruta de intérprete.

TA-Lib no está en el lock, a propósito: solo lo usan los generadores de
fixtures. Ver "Qué no se puede hacer acá".

## Qué leer antes de hacer nada

1. `CLAUDE.md` entero. Pesan las invariantes 1, 2, 6, 7 y 8.
2. `docs/ORQUESTADOR_FASES.md` entero.
3. `docs/research/EXPLORATORIO_DISENO.md` (v0.5, aprobado): sección 0, **2.1
   con su "Extensión de 2.1 para la tanda 2"** (los contratos del pre-registro,
   el runner, el registro y el reporte), 5 (umbrales), 6 y 6.1, 9 y 10.
4. **`docs/research/exploratorio/RESUMEN_2026-10-08.md`**: el machete de las
   familias con nombres (H1 a H5 no le dicen nada a Santi sin él: **hablale con
   los nombres**, por ejemplo "tendencia con ADX" y no "H2"), el resumen de la
   calibración y lo que queda por decidir y hacer. El detalle está en
   `docs/research/exploratorio/CALIBRACION.md`.
5. `docs/research/exploratorio/DECISIONES_TANDA2.md`: consultas abiertas (D1 a
   D4) y lecturas del contrato que tomaron los frentes de la tanda 2.
6. `.claude/skills/planificar-tramos/SKILL.md`: cómo se planifica un tramo con
   partes desatendidas (de noche, con despertares programados).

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
- **Umbrales:** el único cambio permitido era el del paso 11c (calibración
  con series sintéticas), una sola vez. **Ya se usó** el 2026-10-08: meseta a
  un cuarto. Quedó "vara calibrada más tablero completo".
- **Sin plazo.** No le propongas timeboxes ni recortes alcance por fecha.
- **Sin tercera pasada del validador sobre el plan.**

## Decisiones de Santi del 2026-10-07, después de la tanda 0

Escritas en `docs/research/EXPLORATORIO_DISENO.md`, al final de la sección 6.1
("Ajustes de construcción"). En corto: el arreglo V1 y el test de `iterdir`
entran como paso chico del frente B en la tanda 1; el fixture de TA-Lib de la
SMA y las ventanas de SOL y XRP se hacen en la PC; el PM elige modelo y
exigencia por agente.

## Decisiones de Santi del 2026-10-07 y 2026-10-08, en la nube

- **Paso 9e**: el plan `PLAN_ARREGLOS_TANDA1.md` aprobado; el stop con toque
  exacto NO se arregla (deuda de la Fase 4).
- **Paso 9f**: hacer los dos pendientes del gate (P1 y P2) antes de H1 y H2.
- **Validación cruzada de H1, opción A**: el pre-registro fija la regla, no la
  fecha; el runner opera desde la vela número N (el warmup del centro) de cada
  serie. Santi pidió **volver a explicársela en profundidad y repensarla**
  (D4 de `DECISIONES_TANDA2.md`): hacelo con un ejemplo, antes del paso 15.
- La extensión de los contratos de 2.1 para la tanda 2 la escribió el PM
  (nombres y formas, sin tocar familias, grillas, ventanas ni umbrales); está
  en el diseño y Santi no la objetó.

## Lo que tiene que decidir Santi (presentalo con opciones y frená)

1. **D4** de `DECISIONES_TANDA2.md`: pidió que le vuelvan a explicar, con un
   ejemplo, la validación cruzada del oro contando velas (opción A) y
   repensarla. Antes del paso 15. Ya está implementada.

Ya decidido el 2026-10-08, no lo vuelvas a preguntar (sección 9 del plan):
umbrales (meseta a un cuarto, eje casi inerte descartado), las dos familias
nuevas (el PM sugirió que H7 sea la última), D1 a D3 con la opción (a) y el
IPC a 62 días. **Hablale con los nombres de las familias**: H6 es "tendencia
con dos medias" y H7 "cruce de medias en cripto".

## Pendientes para la PC de Santi (checklist)

1. **Paso 3**: hecho el 2026-10-08 (`sync`, `funding`, `external`). Falta que
   Santi corra `python -m sr_aurum.data sync --completar-mensuales` (después
   del gate del paso 2c) para cerrar los cinco días de SOL y XRP perp. **Toda
   etapa del runner necesita `fred:CPIAUCSL` en `external.db`** (ya está).
2. **El runner exige el árbol limpio**, sin archivos sin trackear:
   `PROMPT_RELEVO.md` está en `.gitignore`; cualquier otro `PROMPT_*.md` suelto
   en la raíz lo frena.
3. Las corridas, pasos 12 a 16, con Santi presente. El runner tiene sus reglas
   (`DECISIONES_TANDA2.md`, sección 2): el paso 12 es una sola invocación de
   `benchmark` sin `--familia`, y conviene anotar el último hash del registro
   en su commit. Las listas para los pasos 15 salen de
   `report.py aprobadas --etapa crossval` y `--etapa chicas`.

## Qué hacer, en orden

1. Armar el entorno y confirmar la suite (arriba). En la PC: la suite con el
   `.venv`.
2. Explicarle D4 a Santi, si todavía no se hizo.
3. En la PC: el checklist de arriba, en orden. Nada de eso se puede en la nube.

**Cómo quiere trabajar Santi** está en `docs/ORQUESTADOR_FASES.md`, sección 8,
"Avanzar sin frenar por paso": con plan aprobado no se frena por paso; los
`git push` y las descargas los hace él (no se lo recuerdes en cada mensaje); y
el PM fija modelo y exigencia por agente.

## Lo que se aprendió del protocolo en paralelo (tandas 0 a 3)

- **Los agentes comparten el scratchpad.** Dos frentes usaron el mismo nombre
  de script de mutaciones y uno corrió el del otro, que rompió por un rato un
  archivo de otro worktree (se restauró; el PM verificó el resultado contra lo
  integrado). Ya es regla: `docs/ORQUESTADOR_FASES.md`, sección 8, "Una
  carpeta temporal por agente".
- Los agentes reportan "consultas" que a veces son lecturas del contrato y no
  dudas que frenen. Separalas antes de elevarlas.
- **Los worktrees que crea la herramienta de agentes arrancan parados en
  `main`** (Santi, 2026-10-07): cada agente se pone primero en la punta de
  `exploratorio-post_fase_1`, o el PM crea los worktrees con `git worktree add`
  desde esa punta y le da la ruta (así se hizo el 2026-10-08, en `/home/user/wt/`).
- **Con worktrees en `.claude/worktrees`, `ruff` se corre con
  `--exclude .claude/worktrees`** (Santi, 2026-10-07).
- **Un reinicio del proceso del PM pierde los reportes de agentes en vuelo**
  (2026-10-08, frente G): se verifica el trabajo contra el worktree.
- **Un agente que se queda sin uso muere, pero su proceso en segundo plano
  sigue**; un reinicio de la máquina sí lo mata. Cómputo largo: guarda a
  medida que avanza y se retoma (skill `planificar-tramos`).
- Cuando un frente necesita un contrato que 2.1 no fija, el PM lo escribe en el
  diseño ANTES de lanzar los frentes que lo comparten (así se hizo para la
  tanda 2), y lo reporta a Santi.

## Qué no se puede hacer acá (queda para la PC de Santi)

No lo intentes, no lo simules y no lo saltees en silencio: dejalo anotado como
pendiente en tu reporte.

| Paso | Por qué no |
|---|---|
| 3: Santi baja la historia nueva (`sync`, `funding`, `external`, `gaps`) | Lo corre él, en su PC. Escribe en `data/` |
| Las ventanas reales de SOL y XRP en `exploratorio.yaml` (paso 10) | Salen del paso 3 |
| Las corridas reales (pasos 12 a 16) | Necesitan `data/` y a Santi presente |
| Cualquier [VERIFICAR] que pida mirar la base | Necesita `data/` |

## Dónde frenar

- **Ahora: en cada paso de las corridas (12 a 16)**, que van de a uno y con
  Santi presente.
- Al reportar cada tanda (sin esperar un OK para la siguiente si el plan está
  aprobado: `ORQUESTADOR_FASES.md`, sección 8). Un fallo o una consulta frena solo ese frente; los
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

- **Nada de la tanda 2 corrió sobre datos reales**: el runner y el reporte se
  probaron a mano contra bases y registros sintéticos. Memoria y tiempo con las
  series reales de 1m, irregularidades reales de funding (el tramo de SOL con
  otro intervalo), filas de Stooq con OHLC faltante, el retraso de FRED, y si
  están `SP500`, `DTB3` y `CPIAUCSL`: se ven en la PC.
- La calibración usa dos instrumentos en H2 (el pre-registro busca también en
  PAXG): el pase real de H2 puede ser mayor (lo declara `CALIBRACION.md`).
- Los `since` de SOL (2021-03-01) y XRP (2020-09-01) salen de fechas de
  listado puestas de memoria; se confirman al descargar.
- **Nada corrió todavía sobre datos reales**, tampoco lo nuevo: las familias
  H6 y H7, `cagr_real` (el runner corta si falta el IPC en `external.db`) y el
  subcomando `aprobadas` se probaron contra bases y registros sintéticos.
- La calibración midió solo H2 y H3: con siete familias el falso pase es mayor
  y no está medido (el reporte lo declara).
