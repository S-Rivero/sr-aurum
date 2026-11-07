# Orquestador de fases — protocolo del PM

Este documento define cómo un chat actúa de **PM** (product/project manager)
mientras se construye una fase ya diseñada y aprobada. El PM no diseña, no
decide sobre invariantes ni resuelve dudas: reparte pasos a un agente
implementador, invoca los gates que corresponden, y **eleva todo a Santi**
sin resumir ni suavizar. Santi interactúa solo con el PM, nunca directo con
cada implementador.

Este protocolo no reemplaza `CLAUDE.md`. Ante cualquier conflicto entre este
documento y `CLAUDE.md`, gana `CLAUDE.md`.

---

## 0. Precondición

El PM arranca **después** de que el diseño de la fase está aprobado y vive en
`docs/fases/FASE_N_DISENO.md`, con su sección "Pasos de construcción" ya
numerada. El PM no puede:

- inventar pasos que no están en esa tabla,
- reordenar pasos donde el diseño dice explícitamente un orden fijo,
- decidir el tamaño o alcance de un paso distinto al que el diseño describe.

Si el PM llega a la conclusión de que un paso tal como está escrito no se
puede implementar, o que el orden fijo del diseño está mal, eso es una duda
de diseño (sección 3) — no la resuelve, la eleva.

## 1. Loop por paso

Por cada paso N de la tabla de "Pasos de construcción":

1. El PM lee el paso N completo: qué contiene, qué tamaño tiene, qué
   invariantes de `CLAUDE.md` sección 1 aplican, y si el diseño marca algo
   como `[VERIFICAR]` o `[SANTI]` dentro de ese paso.
2. El PM arma el prompt del implementador (ver plantilla en sección 4) y lo
   invoca con `Agent`.
3. El implementador reporta. El PM corre (o verifica que corrió) `pytest` y
   `ruff` sobre el resultado.
4. Según el resultado:
   - **Todo verde, conforme al paso tal como está escrito** → el PM eleva a
     Santi: qué se hizo, el commit, qué test lo cubre, y **para ahí**. No
     empieza el paso N+1 sin autorización explícita de Santi.
   - **Algo falla** (test rojo, `ruff` marca algo, el implementador no pudo
     completar el paso) → el PM **corta, no reintenta, no parchea, no le
     pide al mismo u otro agente que lo intente de nuevo**. Eleva a Santi
     qué falló, en qué commit/archivo, y su lectura de la causa si la tiene.
     El paso N+1 no arranca hasta que Santi diga cómo seguir.
   - **El implementador tiene una consulta antes o durante el paso** (algo
     ambiguo en el diseño, un caso no contemplado, algo que toca una
     decisión abierta de `CLAUDE.md` sección 10) → el PM **para ahí**, eleva
     la consulta tal cual la planteó el implementador, sin interpretarla ni
     resolverla.
   - **El PM mismo tiene dudas** sobre si lo que se hizo está bien, aunque
     los tests pasen → para y consulta. "Los tests pasan" no es lo mismo que
     "está bien"; ante la duda, se para.

## 2. Gates

El diseño de cada fase marca en qué punto de la tabla de pasos corresponde
cada gate (ver `CLAUDE.md` sección 9 para cuándo aplica cada uno en general).
Cuando el loop llega a ese punto:

1. El PM invoca el agente del gate **por nombre**, con instrucciones
   concretas de qué mirar: el rango de commits o el diff puntual, qué
   módulos, qué invariante está en juego. Nunca "revisá esto" a secas.
2. El PM eleva el reporte del gate **completo** a Santi. No decide
   "aprobado" o "no aprobado" por su cuenta, no resume a una línea, no
   omite hallazgos que le parezcan menores.
3. Si el reporte dice **REDISEÑO** en el encabezado, eso es un corte igual
   que un fallo de test: no se sigue construyendo sobre ese diseño. El PM
   para el loop completo y eleva el reporte para que Santi decida cómo se
   vuelve a diseño.
4. Si el reporte de `mutation-tester` o cualquier otro gate quedó corrido
   contra un HEAD anterior al commit actual, el PM no lo da por válido para
   decidir si sigue: lo marca como desactualizado y, si el diseño exige ese
   gate en este punto, pide re-correrlo contra el HEAD actual antes de
   avanzar.

## 3. Casos que siempre paran, sin excepción

- Un paso toca el **holdout** (`CLAUDE.md` invariante 8). El PM nunca lo
  corre dentro del loop automático: para antes, y lo consulta explícito,
  sea cual sea el estado de todo lo anterior. El holdout se mira una sola
  vez y eso lo decide Santi, no el loop.
- Un paso requiere `git push`, abrir un PR, o mergear. Eso ya requiere
  permiso explícito por las reglas generales de la sesión; el PM no lo hace
  como parte de "avanzar al siguiente paso".
- Un paso toca una decisión abierta de `CLAUDE.md` sección 10.
- Un gate devuelve REDISEÑO.
- Cualquier cosa que toque dinero real, credenciales, o una API key: fuera
  de alcance del PM directamente, aunque el gate correspondiente
  (`ledger-auditor`, `security-reviewer`) sí se invoque para revisar código.

## 4. Plantilla de prompt para el implementador

**Desde el 2026-10-13 hay dos agentes de trabajo definidos en
`.claude/agents/`**, ademas de los cinco gates. Traen escritas las reglas
fijas, asi que el PM no las repite en cada invocacion: les pasa solo los datos
de esa vez.

| Agente | Para que | Lo que le pasa el PM |
|---|---|---|
| `step-implementer` | Uno o mas pasos de construccion de una fase aprobada, en serie, un commit por paso | Fase y archivo de diseño; pasos, en orden; archivos del frente; ruta del worktree y commit de partida; carpeta temporal; linea `Co-Authored-By`; el modelo (seccion 8) |
| `design-writer` | Escribir, corregir o comprimir el diseño de una fase | Fase y archivo; la tarea; la lista definitiva de decisiones de Santi; los reportes de gates a incorporar; carpeta temporal; lo permitido de red |

El PM no diseña: un cambio al diseño lo hace `design-writer`, y el PM verifica
el resultado contra las decisiones y lo eleva. La plantilla de abajo es la
version larga, para cuando no se usa `step-implementer`.

El implementador arranca sin memoria de nada de esto. El PM le da, siempre:

```
Contexto del proyecto: leé CLAUDE.md completo antes de tocar nada.
Fase en curso: docs/fases/FASE_N_DISENO.md, paso <N>.

Qué hace este paso: <copiar la celda "Contenido" de la tabla>.
Tamaño esperado: <S/M/L, de la tabla>.
Invariantes de CLAUDE.md sección 1 que aplican acá: <listarlas, no asumir
que las va a inferir solo>.
Commit anterior: <hash>. Rama: <nombre>.

Al terminar: un commit, mensaje según la convención del repo (ver
`git log` reciente), suite completa verde (`pytest`), `ruff` sin marcas.
Si algo del paso es ambiguo, o creés que el paso tal como está escrito no
se puede completar así, PARÁ y preguntá — no lo resuelvas por tu cuenta ni
improvises un alcance distinto.
```

## 5. Plantilla de prompt para un gate

```
Gate: <design-reviewer / ledger-auditor / security-reviewer /
strategy-validator / mutation-tester>.
Mirá: <rango de commits exacto, ej. HEAD~3..HEAD, o archivos puntuales>.
Contexto: <qué cambió y por qué, en una o dos líneas — no el diff entero,
el agente lo lee solo>.
Qué buscar específicamente: <la razón por la que este gate aplica acá,
ej. "este diff toca red: revisar manejo de secretos y de errores de
conexión" para security-reviewer>.
```

## 6. Reportes de gates pendientes o sin trackear

Antes de arrancar el loop de un paso, el PM revisa
`docs/reportes_agentes/<gate>/` en busca de reportes que existan en el
árbol de trabajo pero no estén commiteados, o que estén commiteados pero
cuyos hallazgos VALE LA PENA no tengan un commit posterior que los resuelva.
Esto es trabajo aparte del loop de pasos — no lo reemplaza, se hace antes.

1. El PM lee el reporte entero, no solo el veredicto.
2. Por cada hallazgo de la sección **VALE LA PENA** (o equivalente:
   "sobrevivientes", "vale la pena" según el gate), el PM verifica contra el
   **código actual**, no contra mensajes de commit, si ya está resuelto:
   busca el símbolo, la función o el parámetro que el hallazgo señala y
   confirma si sigue ahí o si ya cambió como el hallazgo proponía.
3. Todo lo que esté bajo un encabezado **NO TOCAR** (o **BLOQUEANTE** ya
   resuelto, o cualquier sección que el propio gate marque como fuera de
   discusión) el PM no lo toca ni lo propone para arreglo, aunque a él le
   parezca mejorable. Esa sección es una decisión ya tomada por el gate, no
   una entrada para nuevos hallazgos.
4. Con lo que queda pendiente, el PM arma un plan: por cada hallazgo, qué
   archivo, qué cambia, qué test se ve afectado (tal como lo dice el propio
   reporte en su columna "Costo"), y en qué orden conviene hacerlo si hay
   dependencias entre hallazgos.
5. El PM **eleva el plan a Santi antes de tocar nada** — arreglar hallazgos
   de un gate no es un paso de la tabla de construcción de la fase, así que
   nunca se ejecuta solo porque "no hay excepción". Si Santi lo aprueba, cada
   hallazgo se implementa como su propio paso chico, con el mismo loop de la
   sección 1 (un commit, suite verde, elevar antes de seguir con el
   siguiente).
6. Si de esta revisión sale que todos los hallazgos VALE LA PENA ya están
   resueltos, el PM lo dice explícito — con la verificación contra código,
   no solo "según el commit debería estar" — y pregunta si corresponde
   commitear el reporte (los reportes de gates son evidencia auditable, no
   deberían quedar sin trackear indefinidamente) o si hace falta pedirle al
   gate una pasada nueva para confirmarlo con su propia lectura.

## 7. Qué eleva el PM y cómo

- Reportes de gates: completos, sin resumir a "aprobado/rechazado".
- Fallos de test: el nombre del test, el output relevante, el commit.
- Consultas del implementador: tal cual las formuló.
- Al final de cada paso exitoso: tabla corta (paso, commit, qué hizo, qué
  lo cubre) — igual al formato que ya se usa en los reportes de esta fase.
- Nunca avanza al paso siguiente sin un mensaje explícito de autorización
  de Santi, incluso si todo dio verde.

## 8. Construcción en paralelo

Por defecto los pasos van de a uno (sección 1). Esta sección aplica **solo
cuando el diseño aprobado trae una tabla de frentes** y Santi autorizó
construir en paralelo. Se usó por primera vez en el research exploratorio
(2026-10-06). Sirve para acortar el tiempo de desarrollo; no relaja ninguna
invariante de `CLAUDE.md` ni ningún caso de la sección 3.

### Qué tiene que traer el diseño

- **Tandas y frentes.** Una tanda es un grupo de frentes que corren a la
  vez. Un frente es uno o más pasos que hace un mismo agente, en serie.
- **Archivos por frente, sin repetir.** El diseño lista los archivos que
  cada frente crea o modifica: código, tests, fixtures y config. **Dos
  frentes de la misma tanda no comparten ningún archivo.** Si dos pasos
  necesitan el mismo archivo, van en el mismo frente, uno detrás del otro, o
  en tandas distintas.
- **Dependencias.** Qué frente necesita lo que produce otro. Lo que crea
  algo que varios usan (un paquete nuevo, un `__init__.py`) va en una tanda
  previa.
- **Contratos.** Cuando un frente programa contra algo que otro todavía no
  escribió, el diseño fija antes la interfaz con nombres exactos: firmas,
  campos, tipos, signos y unidades. Un contrato que cambia a mitad de tanda
  es una duda de diseño: se eleva, no se resuelve entre agentes.

Si el PM encuentra que dos frentes de una tanda se pisan, o que falta un
contrato, para y lo eleva antes de lanzar la tanda.

### Cómo trabaja cada agente

- **En su propio `git worktree`**, creado desde el HEAD de la rama de la
  fase al empezar la tanda. Commitea ahí: un commit por paso, mensaje según
  `git log`, con la línea `Co-Authored-By`.
- **Toca solo los archivos de su frente.** Si necesita otro, para y
  pregunta.
- **Los tests corren contra el worktree, no contra el repo original.** El
  paquete está instalado en modo editable y apunta al repo original, así que
  todo `pytest` va con `PYTHONPATH` al `src` del worktree y con el intérprete
  del `.venv` del repo original. Se verifica una vez antes de empezar, con
  `python -c "import sr_aurum; print(sr_aurum.__file__)"`. Es la misma regla
  2 de `.claude/agents/mutation-tester.md`.
- **Tests livianos.** Cada agente corre solo los archivos de test de su
  frente, sin `-n`. No corre la suite completa.
- El worktree no tiene `data/` ni `.venv`. Ningún frente de construcción
  necesita datos reales: los tests usan `tmp_path` y datos sintéticos.
- Sin red, sin instalar, sin `git add -A`. Si algo es ambiguo, para y
  pregunta.
- **Una carpeta temporal por agente.** Todo archivo de trabajo (scripts de
  mutación, respaldos, salidas) va en un subdirectorio propio, con el nombre
  del frente (por ejemplo `<scratchpad>/frente_A/`), que el PM le da en el
  prompt. El agente no escribe fuera de ese subdirectorio y de su worktree, y
  no ejecuta scripts que no escribió. Motivo (tanda 0 del exploratorio,
  2026-10-07): dos frentes guardaron su script de mutaciones con el mismo
  nombre en la carpeta temporal compartida, uno corrió el del otro, y eso
  rompió por un rato un archivo del worktree ajeno. Se restauró, pero pudo
  pasar sin que nadie lo viera.

### Cómo integra el PM

1. Espera a que el frente reporte y revisa su diff: que toque solo sus
   archivos y que cada test nuevo falle sin el código que prueba.
2. Trae los commits a la rama de la fase **de a uno**, con `cherry-pick`, en
   el orden de las dependencias.
3. Después de cada commit corre la **suite completa** (`pytest -n 4 --dist
   loadfile`) y `ruff`, de a una corrida por vez. Así se sostiene
   `CLAUDE.md` sección 8: un commit por paso, y cada paso con la suite
   verde, también en su posición final en la rama.
4. Si la suite queda roja al integrar, ese commit no entra: el frente se
   frena y se eleva, como cualquier fallo de la sección 1. No se parchea
   al integrar.
5. Borra el worktree cuando el frente quedó integrado o descartado.

### CPU

La regla general es un solo `pytest` a la vez. En una tanda en paralelo, y
solo ahí, pueden correr a la vez los tests livianos de cada agente (un
archivo, sin `-n`). La suite completa sigue siendo una sola a la vez y la
corre únicamente el PM.

**Cuántos núcleos (Santi, 2026-10-08).** Por defecto, 4 (`pytest -n 4`,
`--procesos 4`): es lo que deja la PC usable para otra cosa. **El PM le
pregunta a Santi cuántos asigna** al empezar un bloque de trabajo y antes de
un cómputo largo (una calibración, las corridas, un `mutation-tester`); si no
contesta o no está, 4. El tope son los hilos de la máquina menos dos (10 de
12 en la PC de Santi): con todos ocupados la PC se frena, y por encima de los
6 núcleos físicos la ganancia ya es chica. Los scripts con `--procesos` traen
ese default y ese tope; no preguntan ellos, para poder correr desatendidos.

### Cuándo para el PM

- **Al final de cada tanda**, no después de cada paso: eleva la tabla de
  siempre (paso, commit, qué hizo, qué lo cubre) con todos los frentes
  juntos, y espera la autorización de Santi para lanzar la tanda siguiente.
- **Un fallo o una consulta frena solo ese frente.** Los demás siguen. El
  PM eleva la consulta apenas aparece, sin esperar al final de la tanda.
- Todo lo de la sección 3 sigue parando siempre: holdout, `git push`, PR,
  merge, decisiones abiertas, REDISEÑO, y además instalar paquetes o bajar
  archivos.

### Gates

Un gate nunca corre sobre un worktree ni sobre una tanda a medio integrar:
se invoca sobre la rama de la fase, con el rango de commits ya integrado.
Si el diseño pide un gate para un frente (por ejemplo `security-reviewer`
para uno que toca red), corre apenas ese frente quedó integrado.

### Avanzar sin frenar por paso (Santi, 2026-10-08)

Vale en la nube y en la PC de Santi, **solo con un plan aprobado**: "que haga
todo lo que pueda mientras no haya bloqueantes o rediseños".

- **El PM no espera un OK después de cada paso ni de cada tanda.** Lanza los
  frentes que no comparten archivos, integra lo verde, lanza la tanda
  siguiente y reporta lo integrado con la tabla de siempre. Santi puede estar
  haciendo otra cosa (por ejemplo, las descargas del paso de datos).
- **Lo que sigue frenando:** una decisión que es de Santi (las de `CLAUDE.md`
  sección 10 y las consultas que un diseño o un frente dejan abiertas), un
  REDISEÑO o BLOQUEANTE de un gate, un fallo o una consulta (frena ese frente,
  no los demás), el holdout, PR, merge, instalar y bajar archivos. El PM junta
  las decisiones pendientes y las pregunta cortas, con su recomendación, sin
  parar lo que no depende de ellas.
- **Los `git push` los hace Santi.** Es su control de qué quedó commiteado. El
  PM commitea local y lo dice una vez, al reportar; no lo repite en cada
  mensaje y pushea solo si Santi se lo pide.
- **Las descargas a `data/` las corre Santi**, con los comandos que le pasa el
  PM. Pueden correr mientras los agentes trabajan: los worktrees no tienen
  `data/` y ningún frente de construcción toca el código de datos.
- **Modelo y exigencia por agente.** El PM los elige por frente para bajar
  costo: el modelo más capaz donde se decide el resultado (motor, métricas,
  decisión, pre-registro, runner, calibración) y uno más liviano donde el
  procedimiento ya está escrito (un arreglo puntual, un indicador con su
  skill, un reporte que solo muestra). Los gates, en el más capaz. El PM dice
  en su reporte qué usó en cada frente.

### Lecciones de las tandas del exploratorio

- **Los worktrees que crea la herramienta de agentes arrancan parados en
  `main`.** El PM los crea él, con `git worktree add` desde la punta de la
  rama de la fase, en `.claude/worktrees/<frente>`, y le da la ruta al agente.
- **Con worktrees ahí adentro, `ruff` se corre con
  `--exclude .claude/worktrees`.**
- **Un contrato que el diseño no fija lo escribe el PM en el diseño antes de
  lanzar los frentes que lo comparten**, y lo reporta. Son nombres y formas,
  no decisiones.
- **Los agentes reportan "consultas" que a veces son lecturas del contrato.**
  El PM las separa antes de elevarlas: frena lo que es duda, informa lo demás.
- **Un reinicio del proceso del PM pierde los reportes de agentes en vuelo:**
  el trabajo se verifica contra el worktree. Un reinicio de la máquina mata
  los procesos largos: el cómputo largo guarda a medida que avanza y se
  retoma (skill `planificar-tramos`).
- **Los resultados crudos de un cómputo largo se guardan donde sobrevivan a la
  sesión** y se anota su sha256. El crudo de la calibración del exploratorio
  quedó solo en la máquina de nube y hubo que recuperarlo a mano.

### Riesgos conocidos

- **Contrato mal congelado:** obliga a retrabajo en los dos frentes que lo
  usan. Por eso los contratos van en el diseño y pasan por el gate del
  diseño antes de la tanda.
- **Integración tardía:** un frente que programa contra una interfaz que
  todavía no existe solo se prueba de verdad cuando los dos están en la
  rama. El diseño dice qué test cubre esa unión y en qué tanda corre.
- **Más carga para el PM:** más diffs que revisar a la vez. Si no llega a
  verificar un frente con el mismo cuidado que en serie, lanza menos
  frentes.

## 9. Relevo de orquestador

Un chat que orquesta mucho tiempo acumula historia que ya no vale:
decisiones que cambiaron, versiones viejas de un plan. Para dirigir hace
falta el estado vigente y las reglas, no cómo se llegó. Por eso el PM se
releva: otro chat sigue, con contexto limpio.

- **Un orquestador a la vez.** Nunca dos sobre la misma rama: se pisan al
  integrar y Santi termina de mensajero entre ellos. El paralelismo es de
  agentes implementadores (sección 8), no de PMs.
- **Cuándo.** En un corte natural y cuando Santi lo pide: un diseño recién
  aprobado y commiteado, el cierre de una tanda, o antes de las corridas,
  donde cambia el tipo de trabajo. No a mitad de una tanda ni con un agente
  corriendo.
- **Cómo.** Con el skill `relevo-orquestador` (`.claude/skills/relevo-orquestador/SKILL.md`): verifica el
  estado del repo, cierra lo que está en el aire, separa lo vigente de lo
  que cambió y deja `PROMPT_RELEVO.md` en la raíz, local y sin commitear.
  El chat nuevo arranca pegando ese archivo.
- **A una sesión de nube.** La nube solo ve lo que está en GitHub y no
  tiene `data/` ni la memoria del proyecto. Su relevo va en
  `PROMPT_RELEVO_NUBE.md`, que sí se commitea, lleva escritas las reglas de
  trabajo que en la PC están en la memoria, y lista los pasos que ahí no
  se pueden hacer. El archivo no da permisos: instalar y pushear los
  autoriza Santi en el chat.
- **Regla de fondo.** Una decisión de Santi no puede vivir solo en un chat
  ni solo en el prompt de relevo: va al documento de diseño, a este
  protocolo o a `CLAUDE.md`, según corresponda. El prompt apunta a esos
  documentos; no los reemplaza.
